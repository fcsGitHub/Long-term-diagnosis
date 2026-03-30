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
from app.schemas.consistency import ConsistencyCheckResponse, ConsistencyItem
from app.schemas.evidence import MergedEvidence, VisitRef
from app.services.consistency_check import ConsistencyCheckService
from app.services.prompt_loader import PromptLoader

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_llm_with_consistency_items():
    service = AsyncMock()
    service.complete.return_value = ConsistencyCheckResponse(
        consistency_items=[
            ConsistencyItem(
                finding="家族史记录",
                status="STABLE",
                previous_value="家族史阴性",
                current_value="家族史阴性",
                drift_evidence=["两次就诊记录一致"],
                affected_visits=["visit-1", "visit-2"],
            ),
            ConsistencyItem(
                finding="起病年龄",
                status="NEEDS_REVIEW",
                previous_value="55岁",
                current_value="48岁",
                drift_evidence=["两次记录的起病年龄不一致，相差7年"],
                affected_visits=["visit-1", "visit-3"],
            ),
            ConsistencyItem(
                finding="运动症状侧别",
                status="SIGNIFICANT_DRIFT",
                previous_value="右侧起病",
                current_value="双侧对称",
                drift_evidence=[
                    "首次就诊为右侧起病",
                    "第三次就诊变为双侧对称，进展过快",
                ],
                affected_visits=["visit-1", "visit-2", "visit-3"],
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


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_merged_evidence(visits):
    """Build two MergedEvidence items referencing the given visits."""
    return [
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
            fact_text="右侧静止性震颤",
            category="体征",
            confidence=0.85,
            source_visits=[
                VisitRef(
                    visit_id=visits[1].id,
                    visit_date=visits[1].visit_date,
                    source_text="右上肢震颤",
                )
            ],
        ),
    ]


async def _create_patient_with_evidence(session: AsyncSession):
    """Helper to create a patient with visits and evidence records."""
    patient = Patient(name="一致性检查患者", gender="男", age=60)
    session.add(patient)
    await session.flush()

    v1 = Visit(
        patient_id=patient.id,
        visit_date=date(2025, 1, 1),
        chief_complaint="右手震颤，起病年龄55岁",
        present_illness="家族史阴性",
        neurological_exam="右侧静止性震颤",
        family_history=None,
        scales=None,
        raw_notes=None,
    )
    v2 = Visit(
        patient_id=patient.id,
        visit_date=date(2025, 6, 1),
        chief_complaint="震颤加重",
        present_illness="双侧动作迟缓",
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
        fact_text="右侧静止性震颤",
        category="体征",
        confidence=0.85,
        source_text="右上肢震颤",
    )
    session.add_all([ev1, ev2])
    await session.flush()
    return patient, [v1, v2], [ev1, ev2]


# ---------------------------------------------------------------------------
# Test 1: check_consistency returns items from LLM
# ---------------------------------------------------------------------------

async def test_check_consistency_returns_items(
    session: AsyncSession, mock_llm_with_consistency_items
):
    """Service returns ConsistencyItem list with 1 STABLE, 1 NEEDS_REVIEW, 1 SIGNIFICANT_DRIFT."""
    patient, visits, _evidences = await _create_patient_with_evidence(session)
    merged = _make_merged_evidence(visits)

    service = ConsistencyCheckService(
        llm_service=mock_llm_with_consistency_items,
        prompt_loader=PromptLoader(),
        session=session,
    )

    items = await service.check_consistency(patient.id, merged)

    assert len(items) == 3
    statuses = {item.status for item in items}
    assert statuses == {"STABLE", "NEEDS_REVIEW", "SIGNIFICANT_DRIFT"}
    assert mock_llm_with_consistency_items.complete.await_count == 1


# ---------------------------------------------------------------------------
# Test 2: single evidence returns empty without calling LLM
# ---------------------------------------------------------------------------

async def test_check_consistency_single_evidence_returns_empty(
    session: AsyncSession, mock_llm_with_consistency_items
):
    """Service short-circuits when fewer than 2 evidence items — returns [] without calling LLM."""
    patient = Patient(name="单证据患者", gender="女", age=50)
    session.add(patient)
    await session.flush()

    single_merged = [
        MergedEvidence(
            fact_text="家族史阴性",
            category="病史",
            confidence=0.9,
            source_visits=[],
        )
    ]

    service = ConsistencyCheckService(
        llm_service=mock_llm_with_consistency_items,
        prompt_loader=PromptLoader(),
        session=session,
    )

    items = await service.check_consistency(patient.id, single_merged)

    assert items == []
    mock_llm_with_consistency_items.complete.assert_not_awaited()


# ---------------------------------------------------------------------------
# Test 3: GET endpoint returns 200 with expected structure
# ---------------------------------------------------------------------------

async def test_get_consistency_endpoint_returns_200(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    """GET /api/v1/patients/{id}/analysis/consistency returns 200 with ai_generated and disclaimer."""
    mock_complete = AsyncMock(
        return_value=ConsistencyCheckResponse(
            consistency_items=[
                ConsistencyItem(
                    finding="家族史记录",
                    status="STABLE",
                    previous_value="家族史阴性",
                    current_value="家族史阴性",
                    drift_evidence=["记录一致"],
                    affected_visits=["visit-1", "visit-2"],
                ),
            ]
        )
    )
    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_complete
    )

    # Create patient
    create_resp = await client.post(
        "/api/v1/patients", json={"name": "一致性API患者", "gender": "男", "age": 62}
    )
    assert create_resp.status_code == 201
    patient_id = create_resp.json()["id"]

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
            "present_illness": "双侧动作迟缓",
            "neurological_exam": "双侧动作迟缓",
        },
    )

    # Inject evidence via extraction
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

    # Switch back to consistency mock
    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_complete
    )
    resp = await client.get(f"/api/v1/patients/{patient_id}/analysis/consistency")
    assert resp.status_code == 200
    body = resp.json()
    assert body["patient_id"] == patient_id
    assert "consistency_items" in body
    assert body["ai_generated"] is True
    assert body["disclaimer"] == "AI辅助建议，仅供参考"


# ---------------------------------------------------------------------------
# Test 4: each item has required fields
# ---------------------------------------------------------------------------

async def test_consistency_items_have_required_fields(
    session: AsyncSession, mock_llm_with_consistency_items
):
    """Each ConsistencyItem has finding, status, previous_value, current_value."""
    patient, visits, _evidences = await _create_patient_with_evidence(session)
    merged = _make_merged_evidence(visits)

    service = ConsistencyCheckService(
        llm_service=mock_llm_with_consistency_items,
        prompt_loader=PromptLoader(),
        session=session,
    )

    items = await service.check_consistency(patient.id, merged)

    for item in items:
        assert hasattr(item, "finding") and item.finding
        assert item.status in {"STABLE", "NEEDS_REVIEW", "SIGNIFICANT_DRIFT"}
        assert hasattr(item, "previous_value")
        assert hasattr(item, "current_value")
        assert isinstance(item.drift_evidence, list)
        assert isinstance(item.affected_visits, list)


# ---------------------------------------------------------------------------
# Test 5: 404 for missing patient
# ---------------------------------------------------------------------------

async def test_get_consistency_returns_404_for_missing_patient(
    client: AsyncClient,
):
    """GET with nonexistent patient UUID returns 404."""
    fake_id = "00000000-0000-0000-0000-000000000999"
    resp = await client.get(f"/api/v1/patients/{fake_id}/analysis/consistency")
    assert resp.status_code == 404
