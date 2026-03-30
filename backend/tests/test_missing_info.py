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
from app.schemas.missing_info import GapItem, MissingInfoResponse
from app.services.knowledge_base import KnowledgeBaseService
from app.services.missing_info import MissingInfoService
from app.services.prompt_loader import PromptLoader

pytestmark = pytest.mark.asyncio


@pytest.fixture
def mock_llm_with_gaps():
    service = AsyncMock()
    service.complete.return_value = MissingInfoResponse(
        gaps=[
            GapItem(
                description="缺失MDS-UPDRS量表评分",
                reason="量化运动症状严重程度对分期和疗效追踪关键",
                priority="HIGH",
                related_evidence=["右手静止性震颤", "动作迟缓进展"],
                suggested_source="量表评估",
            ),
            GapItem(
                description="缺失嗅觉减退病史追问",
                reason="可辅助判断是否存在PD前驱期特征",
                priority="MEDIUM",
                related_evidence=["震颤起病", "家族史信息不完整"],
                suggested_source="病史追问",
            ),
            GapItem(
                description="缺失睡眠行为异常筛查",
                reason="RBD相关信息可支持神经变性疾病鉴别",
                priority="LOW",
                related_evidence=["夜间翻动增加"],
                suggested_source="病史追问",
            ),
        ]
    )
    return service


@pytest.fixture
def mock_llm_no_gaps():
    service = AsyncMock()
    service.complete.return_value = MissingInfoResponse(gaps=[])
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


async def _create_patient_with_evidence(session: AsyncSession):
    patient = Patient(name="信息缺口患者", gender="男", age=61)
    session.add(patient)
    await session.flush()

    v1 = Visit(
        patient_id=patient.id,
        visit_date=date(2025, 1, 1),
        chief_complaint="右手震颤",
        present_illness="近半年动作迟缓",
        neurological_exam="右侧静止性震颤",
        family_history=None,
        scales=None,
        raw_notes=None,
    )
    v2 = Visit(
        patient_id=patient.id,
        visit_date=date(2025, 6, 1),
        chief_complaint="震颤加重",
        present_illness="步态变慢",
        neurological_exam="双侧动作迟缓",
        family_history=None,
        scales=None,
        raw_notes=None,
    )
    session.add_all([v1, v2])
    await session.flush()

    ev1 = Evidence(
        patient_id=patient.id,
        visit_id=v1.id,
        fact_text="右手静止性震颤",
        category="神经查体",
        confidence=0.9,
        source_text="右侧静止性震颤",
    )
    ev2 = Evidence(
        patient_id=patient.id,
        visit_id=v2.id,
        fact_text="双侧动作迟缓",
        category="神经查体",
        confidence=0.9,
        source_text="双侧动作迟缓",
    )
    session.add_all([ev1, ev2])
    await session.flush()
    return patient, [v1, v2], [ev1, ev2]


async def test_identify_gaps_returns_gap_items(
    session: AsyncSession, mock_llm_with_gaps
):
    patient, visits, _ = await _create_patient_with_evidence(session)

    merged = [
        MergedEvidence(
            fact_text="右手静止性震颤",
            category="神经查体",
            confidence=0.9,
            source_visits=[
                VisitRef(
                    visit_id=visits[0].id,
                    visit_date=visits[0].visit_date,
                    source_text="右侧静止性震颤",
                )
            ],
        ),
        MergedEvidence(
            fact_text="双侧动作迟缓",
            category="神经查体",
            confidence=0.9,
            source_visits=[
                VisitRef(
                    visit_id=visits[1].id,
                    visit_date=visits[1].visit_date,
                    source_text="双侧动作迟缓",
                )
            ],
        ),
    ]

    service = MissingInfoService(
        llm_service=mock_llm_with_gaps,
        prompt_loader=PromptLoader(),
        knowledge_base=KnowledgeBaseService(),
        session=session,
    )

    gaps = await service.identify_gaps(patient.id, merged)

    assert len(gaps) == 3
    assert all(isinstance(item, GapItem) for item in gaps)
    priorities = {item.priority for item in gaps}
    assert priorities == {"HIGH", "MEDIUM", "LOW"}
    assert mock_llm_with_gaps.complete.await_count == 1


async def test_identify_gaps_empty_evidence_returns_empty(
    session: AsyncSession, mock_llm_no_gaps
):
    patient = Patient(name="无证据患者", gender="女", age=52)
    session.add(patient)
    await session.flush()

    service = MissingInfoService(
        llm_service=mock_llm_no_gaps,
        prompt_loader=PromptLoader(),
        knowledge_base=KnowledgeBaseService(),
        session=session,
    )

    gaps = await service.identify_gaps(patient.id, [])

    assert gaps == []
    mock_llm_no_gaps.complete.assert_not_awaited()


async def test_post_gaps_endpoint_returns_ai_metadata(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    mock_gap_complete = AsyncMock(
        return_value=MissingInfoResponse(
            gaps=[
                GapItem(
                    description="缺失MDS-UPDRS量表评分",
                    reason="有助于病程评估",
                    priority="HIGH",
                    related_evidence=["右手静止性震颤"],
                    suggested_source="量表评估",
                )
            ]
        )
    )

    create_patient = await client.post(
        "/api/v1/patients", json={"name": "缺口API患者", "gender": "男", "age": 60}
    )
    assert create_patient.status_code == 201
    patient_id = create_patient.json()["id"]

    await client.post(
        f"/api/v1/patients/{patient_id}/visits",
        json={
            "visit_date": "2025-01-01",
            "chief_complaint": "右手震颤",
            "present_illness": "无家族史",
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
                    fact="右手静止性震颤",
                    category="神经查体",
                    confidence="high",
                    source_text="右侧静止性震颤",
                )
            ]
        )
    )
    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_extract
    )
    await client.post(f"/api/v1/patients/{patient_id}/evidence/extract")

    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_gap_complete
    )
    resp = await client.post(f"/api/v1/patients/{patient_id}/analysis/gaps")
    assert resp.status_code == 200
    body = resp.json()
    assert body["patient_id"] == patient_id
    assert "gaps" in body
    assert body["ai_generated"] is True
    assert body["disclaimer"] == "AI辅助建议，仅供参考"


async def test_get_gaps_endpoint_returns_200(
    client: AsyncClient,
):
    create_patient = await client.post(
        "/api/v1/patients", json={"name": "获取缺口患者", "gender": "女", "age": 58}
    )
    assert create_patient.status_code == 201
    patient_id = create_patient.json()["id"]

    resp = await client.get(f"/api/v1/patients/{patient_id}/gaps")
    assert resp.status_code == 200
    body = resp.json()
    assert body["patient_id"] == patient_id
    assert isinstance(body["gaps"], list)


async def test_post_gaps_returns_404_for_missing_patient(
    client: AsyncClient,
):
    fake_id = "00000000-0000-0000-0000-000000000999"
    resp = await client.post(f"/api/v1/patients/{fake_id}/analysis/gaps")
    assert resp.status_code == 404
