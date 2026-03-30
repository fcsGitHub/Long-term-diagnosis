from __future__ import annotations

import json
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
from app.repositories.evidence_repository import EvidenceRepository
from app.schemas.conflict import ConflictDetectionResponse, ConflictItem
from app.schemas.evidence import MergedEvidence, VisitRef
from app.services.conflict_detection import ConflictDetectionService
from app.services.knowledge_base import KnowledgeBaseService
from app.services.prompt_loader import PromptLoader

pytestmark = pytest.mark.asyncio


@pytest.fixture
def mock_llm_with_conflicts():
    service = AsyncMock()
    service.complete.return_value = ConflictDetectionResponse(
        conflicts=[
            ConflictItem(
                evidence_a="家族史阴性",
                evidence_b="父亲有类似症状",
                conflict_type="FACTUAL",
                severity="high",
                explanation="患者在第1次随访时否认家族史，但第3次随访提到父亲有类似症状，存在事实矛盾",
                source_visits=["visit-1", "visit-3"],
            ),
            ConflictItem(
                evidence_a="起病年龄55岁",
                evidence_b="起病年龄48岁",
                conflict_type="TEMPORAL",
                severity="medium",
                explanation="两次记录的起病年龄不一致，相差7年",
                source_visits=["visit-1", "visit-2"],
            ),
        ]
    )
    return service


@pytest.fixture
def mock_llm_no_conflicts():
    service = AsyncMock()
    service.complete.return_value = ConflictDetectionResponse(conflicts=[])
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
    """Helper to create a patient with visits and raw evidence records."""
    patient = Patient(name="冲突检测患者", gender="男", age=60)
    session.add(patient)
    await session.flush()

    v1 = Visit(
        patient_id=patient.id,
        visit_date=date(2025, 1, 1),
        chief_complaint="右手震颤，起病年龄55岁，家族史阴性",
        present_illness="无家族史",
        neurological_exam="右侧静止性震颤",
        family_history=None,
        scales=None,
        raw_notes=None,
    )
    v2 = Visit(
        patient_id=patient.id,
        visit_date=date(2025, 6, 1),
        chief_complaint="震颤加重，起病年龄48岁",
        present_illness="父亲有类似症状",
        neurological_exam="双侧轻度动作迟缓",
        family_history=None,
        scales=None,
        raw_notes=None,
    )
    session.add_all([v1, v2])
    await session.flush()

    ev1 = Evidence(
        patient_id=patient.id,
        visit_id=v1.id,
        fact_text="家族史阴性",
        category="病史",
        confidence=0.9,
        source_text="无家族史",
    )
    ev2 = Evidence(
        patient_id=patient.id,
        visit_id=v2.id,
        fact_text="父亲有类似症状",
        category="病史",
        confidence=0.9,
        source_text="父亲有类似症状",
    )
    session.add_all([ev1, ev2])
    await session.flush()
    return patient, [v1, v2], [ev1, ev2]


async def test_detect_conflicts_returns_conflict_objects(
    session: AsyncSession, mock_llm_with_conflicts
):
    """Service returns Conflict ORM objects with expected conflict types and severity."""
    patient, visits, evidences = await _create_patient_with_evidence(session)

    merged = [
        MergedEvidence(
            fact_text="家族史阴性",
            category="病史",
            confidence=0.9,
            source_visits=[
                VisitRef(
                    visit_id=visits[0].id,
                    visit_date=visits[0].visit_date,
                    source_text="无家族史",
                )
            ],
        ),
        MergedEvidence(
            fact_text="父亲有类似症状",
            category="病史",
            confidence=0.9,
            source_visits=[
                VisitRef(
                    visit_id=visits[1].id,
                    visit_date=visits[1].visit_date,
                    source_text="父亲有类似症状",
                )
            ],
        ),
    ]

    service = ConflictDetectionService(
        llm_service=mock_llm_with_conflicts,
        prompt_loader=PromptLoader(),
        knowledge_base=KnowledgeBaseService(),
        session=session,
    )

    conflicts = await service.detect_conflicts(patient.id, merged)

    assert len(conflicts) == 2
    conflict_types = {c.conflict_type for c in conflicts}
    assert "FACTUAL" in conflict_types
    assert "TEMPORAL" in conflict_types
    assert mock_llm_with_conflicts.complete.await_count == 1


async def test_detect_conflicts_empty_evidence_returns_empty(
    session: AsyncSession, mock_llm_no_conflicts
):
    """Service short-circuits when no evidence is provided."""
    patient = Patient(name="无证据患者", gender="女", age=50)
    session.add(patient)
    await session.flush()

    service = ConflictDetectionService(
        llm_service=mock_llm_no_conflicts,
        prompt_loader=PromptLoader(),
        knowledge_base=KnowledgeBaseService(),
        session=session,
    )

    conflicts = await service.detect_conflicts(patient.id, [])

    assert conflicts == []
    # LLM should NOT be called when there's no evidence
    mock_llm_no_conflicts.complete.assert_not_awaited()


async def test_post_conflicts_endpoint_returns_ai_metadata(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    """POST /api/v1/patients/{id}/analysis/conflicts returns ai_generated and disclaimer."""
    mock_complete = AsyncMock(
        return_value=ConflictDetectionResponse(
            conflicts=[
                ConflictItem(
                    evidence_a="家族史阴性",
                    evidence_b="父亲有类似症状",
                    conflict_type="FACTUAL",
                    severity="high",
                    explanation="家族史存在矛盾记录",
                    source_visits=["visit-1", "visit-2"],
                )
            ]
        )
    )
    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_complete
    )

    create_patient = await client.post(
        "/api/v1/patients", json={"name": "冲突API患者", "gender": "男", "age": 62}
    )
    assert create_patient.status_code == 201
    patient_id = create_patient.json()["id"]

    # Create two visits
    await client.post(
        f"/api/v1/patients/{patient_id}/visits",
        json={
            "visit_date": "2025-01-01",
            "chief_complaint": "右手震颤，无家族史",
            "present_illness": "家族史阴性",
            "neurological_exam": "右侧静止性震颤",
        },
    )
    await client.post(
        f"/api/v1/patients/{patient_id}/visits",
        json={
            "visit_date": "2025-06-01",
            "chief_complaint": "震颤加重",
            "present_illness": "父亲有类似症状",
            "neurological_exam": "双侧动作迟缓",
        },
    )

    # Inject evidence via monkeypatched extraction first
    mock_extract = AsyncMock(
        return_value=__import__(
            "app.schemas.evidence", fromlist=["EvidenceExtractionResponse"]
        ).EvidenceExtractionResponse(
            evidence_items=[
                __import__(
                    "app.schemas.evidence", fromlist=["EvidenceItem"]
                ).EvidenceItem(
                    fact="家族史阴性",
                    category="病史",
                    confidence="high",
                    source_text="无家族史",
                )
            ]
        )
    )
    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_extract
    )
    await client.post(f"/api/v1/patients/{patient_id}/evidence/extract")

    # Now test conflict detection
    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_complete
    )
    resp = await client.post(f"/api/v1/patients/{patient_id}/analysis/conflicts")
    assert resp.status_code == 200
    body = resp.json()
    assert body["patient_id"] == patient_id
    assert "conflicts" in body
    assert body["ai_generated"] is True
    assert body["disclaimer"] == "AI辅助建议，仅供参考"


async def test_get_conflicts_endpoint_returns_200(
    client: AsyncClient,
):
    """GET /api/v1/patients/{id}/conflicts returns 200 with conflicts array."""
    create_patient = await client.post(
        "/api/v1/patients", json={"name": "获取冲突患者", "gender": "女", "age": 55}
    )
    assert create_patient.status_code == 201
    patient_id = create_patient.json()["id"]

    resp = await client.get(f"/api/v1/patients/{patient_id}/conflicts")
    assert resp.status_code == 200
    body = resp.json()
    assert body["patient_id"] == patient_id
    assert isinstance(body["conflicts"], list)
    assert body["ai_generated"] is True


async def test_post_conflicts_returns_404_for_missing_patient(
    client: AsyncClient,
):
    """POST with nonexistent patient UUID returns 404."""
    fake_id = "00000000-0000-0000-0000-000000000999"
    resp = await client.post(f"/api/v1/patients/{fake_id}/analysis/conflicts")
    assert resp.status_code == 404
