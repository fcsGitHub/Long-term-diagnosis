from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.dependencies import get_async_session
from app.main import create_app
from app.models.evidence import Evidence
from app.models.patient import Patient
from app.models.visit import Visit
from app.schemas.evidence import MergedEvidence, VisitRef
from app.schemas.exam_recommendation import (
    ExamRationaleResponse,
    ExamRecommendationItem,
)
from app.services.exam_recommendation import ExamRecommendationService
from app.services.knowledge_base import KnowledgeBaseService
from app.services.prompt_loader import PromptLoader

pytestmark = pytest.mark.asyncio


@pytest.fixture
def mock_llm_with_recommendations():
    service = AsyncMock()
    service.complete.return_value = ExamRationaleResponse(
        recommendations=[
            ExamRecommendationItem(
                exam_name="吞咽相关主诉应触发吞咽安全评估",
                priority="high",
                trigger_rationale="患者存在神经退行性疾病证据，吞咽功能评估有助于早期发现误吸风险",
                related_gaps=["all"],
                related_evidence=["右手震颤"],
            ),
            ExamRecommendationItem(
                exam_name="神经系统慢病随访建议记录体重与营养状态",
                priority="high",
                trigger_rationale="长期神经系统疾病患者营养状态监测对预后管理至关重要",
                related_gaps=["all"],
                related_evidence=["右手震颤"],
            ),
            ExamRecommendationItem(
                exam_name="初诊神经退行性疾病建议完善头颅MRI",
                priority="medium",
                trigger_rationale="头颅MRI有助于排除继发性病因并评估脑萎缩程度",
                related_gaps=["帕金森病", "多系统萎缩"],
                related_evidence=["右手震颤"],
            ),
        ]
    )
    return service


@pytest.fixture
def mock_llm_empty():
    service = AsyncMock()
    service.complete.return_value = ExamRationaleResponse(recommendations=[])
    return service


@pytest.fixture
def app(async_engine):
    application = create_app()
    session_factory = async_sessionmaker(
        async_engine, class_=AsyncSession, expire_on_commit=False
    )

    async def _override_session():
        async with session_factory() as session:
            yield session

    application.dependency_overrides[get_async_session] = _override_session
    return application


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def _sample_merged_evidence(visit_id, visit_date):
    return [
        MergedEvidence(
            fact_text="右手震颤",
            category="症状",
            confidence=0.9,
            source_visits=[
                VisitRef(
                    visit_id=visit_id,
                    visit_date=visit_date,
                    source_text="右手震颤3年",
                )
            ],
        ),
    ]


async def test_get_recommendations_returns_items(
    session: AsyncSession, mock_llm_with_recommendations
):
    patient = Patient(name="检查建议患者", gender="男", age=65)
    session.add(patient)
    await session.flush()

    v1 = Visit(
        patient_id=patient.id,
        visit_date=date(2025, 1, 1),
        chief_complaint="右手震颤",
        present_illness="右手静止性震颤3年",
        neurological_exam="右侧静止性震颤",
        family_history=None,
        scales=None,
        raw_notes=None,
    )
    session.add(v1)
    await session.flush()

    merged = _sample_merged_evidence(v1.id, v1.visit_date)

    service = ExamRecommendationService(
        llm_service=mock_llm_with_recommendations,
        prompt_loader=PromptLoader(),
        knowledge_base=KnowledgeBaseService(),
        session=session,
    )

    recommendations = await service.get_recommendations(patient.id, merged)

    assert len(recommendations) > 0
    for item in recommendations:
        assert item.exam_name
        assert item.priority in ("high", "medium", "low")
        assert item.trigger_rationale
    assert mock_llm_with_recommendations.complete.await_count == 1


async def test_get_recommendations_empty_evidence(
    session: AsyncSession, mock_llm_empty
):
    patient = Patient(name="无证据患者", gender="女", age=50)
    session.add(patient)
    await session.flush()

    service = ExamRecommendationService(
        llm_service=mock_llm_empty,
        prompt_loader=PromptLoader(),
        knowledge_base=KnowledgeBaseService(),
        session=session,
    )

    recommendations = await service.get_recommendations(patient.id, [])

    assert recommendations == []
    mock_llm_empty.complete.assert_not_awaited()


async def test_recommendations_sorted_by_priority(
    session: AsyncSession,
):
    mock_llm = AsyncMock()
    mock_llm.complete.return_value = ExamRationaleResponse(
        recommendations=[
            ExamRecommendationItem(
                exam_name="初诊神经退行性疾病建议完善头颅MRI",
                priority="medium",
                trigger_rationale="排除结构性病因",
                related_gaps=["帕金森病"],
                related_evidence=[],
            ),
            ExamRecommendationItem(
                exam_name="吞咽相关主诉应触发吞咽安全评估",
                priority="high",
                trigger_rationale="吞咽安全评估",
                related_gaps=["all"],
                related_evidence=[],
            ),
            ExamRecommendationItem(
                exam_name="疑似NMOSD应优先完成AQP4-IgG检测",
                priority="low",
                trigger_rationale="免疫学排查",
                related_gaps=["视神经脊髓炎谱系疾病"],
                related_evidence=[],
            ),
        ]
    )

    patient = Patient(name="排序测试患者", gender="男", age=55)
    session.add(patient)
    await session.flush()

    v1 = Visit(
        patient_id=patient.id,
        visit_date=date(2025, 3, 1),
        chief_complaint="肢体无力",
        present_illness="进行性肢体无力",
        neurological_exam="四肢肌力下降",
        family_history=None,
        scales=None,
        raw_notes=None,
    )
    session.add(v1)
    await session.flush()

    merged = _sample_merged_evidence(v1.id, v1.visit_date)

    service = ExamRecommendationService(
        llm_service=mock_llm,
        prompt_loader=PromptLoader(),
        knowledge_base=KnowledgeBaseService(),
        session=session,
    )

    recommendations = await service.get_recommendations(patient.id, merged)

    priorities = [r.priority for r in recommendations]
    expected_order = sorted(priorities, key=lambda p: {"high": 0, "medium": 1, "low": 2}[p])
    assert priorities == expected_order


async def test_get_examinations_endpoint_returns_200(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    mock_complete = AsyncMock(
        return_value=ExamRationaleResponse(
            recommendations=[
                ExamRecommendationItem(
                    exam_name="初诊神经退行性疾病建议完善头颅MRI",
                    priority="medium",
                    trigger_rationale="头颅MRI有助于排除继发性病因",
                    related_gaps=["帕金森病"],
                    related_evidence=["右手震颤"],
                ),
            ]
        )
    )

    create_patient = await client.post(
        "/api/v1/patients", json={"name": "检查API患者", "gender": "男", "age": 62}
    )
    assert create_patient.status_code == 201
    patient_id = create_patient.json()["id"]

    await client.post(
        f"/api/v1/patients/{patient_id}/visits",
        json={
            "visit_date": "2025-01-01",
            "chief_complaint": "右手震颤",
            "present_illness": "右手静止性震颤3年",
            "neurological_exam": "右侧静止性震颤",
        },
    )

    mock_extract = AsyncMock(
        return_value=__import__(
            "app.schemas.evidence", fromlist=["EvidenceExtractionResponse"]
        ).EvidenceExtractionResponse(
            evidence_items=[
                __import__(
                    "app.schemas.evidence", fromlist=["EvidenceItem"]
                ).EvidenceItem(
                    fact="右手震颤",
                    category="症状",
                    confidence="high",
                    source_text="右手静止性震颤3年",
                )
            ]
        )
    )
    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_extract
    )
    await client.post(f"/api/v1/patients/{patient_id}/evidence/extract")

    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_complete
    )
    resp = await client.get(f"/api/v1/patients/{patient_id}/analysis/examinations")
    assert resp.status_code == 200
    body = resp.json()
    assert body["patient_id"] == patient_id
    assert isinstance(body["recommendations"], list)
    assert body["ai_generated"] is True
    assert body["disclaimer"] == "AI辅助建议，仅供参考"


async def test_get_examinations_returns_404_for_missing_patient(
    client: AsyncClient,
):
    fake_id = "00000000-0000-0000-0000-000000000999"
    resp = await client.get(f"/api/v1/patients/{fake_id}/analysis/examinations")
    assert resp.status_code == 404
