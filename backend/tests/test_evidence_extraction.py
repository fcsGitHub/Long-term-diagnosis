from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.dependencies import get_async_session
from app.main import create_app
from app.models.patient import Patient
from app.models.visit import Visit
from app.repositories.evidence_repository import EvidenceRepository
from app.schemas.evidence import EvidenceExtractionResponse, EvidenceItem
from app.services.evidence_extraction import EvidenceExtractionService
from app.services.prompt_loader import PromptLoader

pytestmark = pytest.mark.asyncio


@pytest.fixture
def mock_llm_service():
    service = AsyncMock()
    service.complete.return_value = EvidenceExtractionResponse(
        evidence_items=[
            EvidenceItem(
                fact="右手静止性震颤",
                category="症状",
                confidence="high",
                source_text="右手不自主颤抖",
            ),
            EvidenceItem(
                fact="步态迟缓",
                category="体征",
                confidence="high",
                source_text="行走变慢",
            ),
            EvidenceItem(
                fact="齿轮样肌张力增高",
                category="体征",
                confidence="medium",
                source_text="右侧肌张力轻度齿轮样增高",
            ),
        ]
    )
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


async def _create_patient_and_visit(session: AsyncSession):
    patient = Patient(name="证据抽取患者", gender="男", age=63)
    session.add(patient)
    await session.flush()

    visit = Visit(
        patient_id=patient.id,
        visit_date=date(2026, 3, 1),
        chief_complaint="右手抖动半年",
        present_illness="近3个月出现走路变慢",
        neurological_exam="右上肢肌张力增高",
        family_history=None,
        scales=None,
        raw_notes=None,
    )
    session.add(visit)
    await session.flush()
    return patient, visit


async def test_extract_from_single_visit_returns_evidence_objects(
    session: AsyncSession, mock_llm_service
):
    patient, visit = await _create_patient_and_visit(session)
    service = EvidenceExtractionService(
        llm_service=mock_llm_service,
        prompt_loader=PromptLoader(),
        evidence_repo=EvidenceRepository(session),
        session=session,
    )

    evidences = await service.extract_from_visit(patient.id, visit)

    assert len(evidences) == 3
    assert all(item.patient_id == patient.id for item in evidences)
    assert all(item.visit_id == visit.id for item in evidences)
    assert evidences[0].fact_text == "右手静止性震颤"
    assert evidences[0].category == "症状"
    assert evidences[0].source_text == "右手不自主颤抖"
    assert evidences[0].confidence == 0.9


async def test_extract_all_visits_returns_total_count(
    session: AsyncSession, mock_llm_service
):
    patient = Patient(name="多次随访患者", gender="女", age=58)
    session.add(patient)
    await session.flush()

    v1 = Visit(
        patient_id=patient.id,
        visit_date=date(2026, 1, 1),
        chief_complaint="首诊",
        present_illness="右手震颤",
        neurological_exam="轻度动作迟缓",
        family_history=None,
        scales=None,
        raw_notes=None,
    )
    v2 = Visit(
        patient_id=patient.id,
        visit_date=date(2026, 3, 1),
        chief_complaint="复诊",
        present_illness="震颤加重",
        neurological_exam="步态变慢",
        family_history=None,
        scales=None,
        raw_notes=None,
    )
    session.add_all([v1, v2])
    await session.flush()

    service = EvidenceExtractionService(
        llm_service=mock_llm_service,
        prompt_loader=PromptLoader(),
        evidence_repo=EvidenceRepository(session),
        session=session,
    )

    evidences = await service.extract_all_visits(patient.id, [v1, v2])
    assert len(evidences) == 6


async def test_post_extract_endpoint_returns_ai_metadata(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    mock_complete = AsyncMock(
        return_value=EvidenceExtractionResponse(
            evidence_items=[
                EvidenceItem(
                    fact="右手静止性震颤",
                    category="症状",
                    confidence="high",
                    source_text="右手不自主颤抖",
                )
            ]
        )
    )
    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_complete
    )

    create_patient = await client.post(
        "/api/v1/patients", json={"name": "API抽取患者", "gender": "男", "age": 66}
    )
    patient_id = create_patient.json()["id"]

    await client.post(
        f"/api/v1/patients/{patient_id}/visits",
        json={
            "visit_date": "2026-03-01",
            "chief_complaint": "右手震颤",
            "present_illness": "近半年",
            "neurological_exam": "动作迟缓",
        },
    )

    resp = await client.post(f"/api/v1/patients/{patient_id}/evidence/extract")
    assert resp.status_code == 200
    body = resp.json()
    assert body["patient_id"] == patient_id
    assert body["extracted_count"] == 1
    assert body["ai_generated"] is True
    assert body["disclaimer"] == "AI辅助建议，仅供参考"
    assert mock_complete.await_count == 1
