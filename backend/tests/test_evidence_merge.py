from __future__ import annotations

import uuid
from datetime import date

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.dependencies import get_async_session
from app.main import create_app
from app.models.evidence import Evidence
from app.services.evidence_merge import EvidenceMergeService


def _mk_evidence(
    patient_id: uuid.UUID,
    visit_id: uuid.UUID,
    fact_text: str,
    category: str,
    confidence: float,
    source_text: str,
    visit_date: date,
) -> Evidence:
    evidence = Evidence(
        patient_id=patient_id,
        visit_id=visit_id,
        fact_text=fact_text,
        category=category,
        confidence=confidence,
        source_text=source_text,
    )
    evidence.visit_date = visit_date
    return evidence


def test_merge_identical_items_from_same_visit_kept_separate():
    service = EvidenceMergeService()
    patient_id = uuid.uuid4()
    visit_id = uuid.uuid4()

    evidences = [
        _mk_evidence(
            patient_id,
            visit_id,
            "右手静止性震颤",
            "症状",
            0.9,
            "右手不自主颤抖",
            date(2026, 1, 1),
        ),
        _mk_evidence(
            patient_id,
            visit_id,
            "右手静止性震颤",
            "症状",
            0.8,
            "坐位时右手抖动",
            date(2026, 1, 1),
        ),
    ]

    merged = service.merge_evidence(evidences)
    assert len(merged) == 2


def test_merge_same_symptom_across_two_visits_into_one_item():
    service = EvidenceMergeService()
    patient_id = uuid.uuid4()

    evidences = [
        _mk_evidence(
            patient_id,
            uuid.uuid4(),
            "右手静止性震颤",
            "症状",
            0.6,
            "右手偶发抖动",
            date(2026, 1, 1),
        ),
        _mk_evidence(
            patient_id,
            uuid.uuid4(),
            "右手静止性震颤明显",
            "症状",
            0.9,
            "右手持续抖动",
            date(2026, 3, 1),
        ),
    ]

    merged = service.merge_evidence(evidences)
    assert len(merged) == 1
    assert merged[0].confidence == 0.9
    assert len(merged[0].source_visits) == 2


def test_merge_sets_evolution_note_when_fact_changes_over_time():
    service = EvidenceMergeService()
    patient_id = uuid.uuid4()

    evidences = [
        _mk_evidence(
            patient_id,
            uuid.uuid4(),
            "右手静止性震颤",
            "症状",
            0.7,
            "右手抖动",
            date(2026, 1, 1),
        ),
        _mk_evidence(
            patient_id,
            uuid.uuid4(),
            "双手静止性震颤",
            "症状",
            0.8,
            "双手均抖动",
            date(2026, 6, 1),
        ),
    ]

    merged = service.merge_evidence(evidences)
    assert len(merged) == 1
    assert merged[0].evolution_note is not None
    assert "右手" in merged[0].evolution_note
    assert "双手" in merged[0].evolution_note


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


@pytest.fixture
def session_factory(async_engine):
    return async_sessionmaker(
        async_engine, class_=AsyncSession, expire_on_commit=False
    )


@pytest.mark.asyncio
async def test_get_evidence_returns_ai_metadata(
    client: AsyncClient,
    session_factory,
):
    create_patient = await client.post(
        "/api/v1/patients", json={"name": "证据查询患者", "gender": "女", "age": 59}
    )
    patient_id = create_patient.json()["id"]

    v1_resp = await client.post(
        f"/api/v1/patients/{patient_id}/visits",
        json={
            "visit_date": "2026-01-01",
            "chief_complaint": "右手抖动",
            "present_illness": "近半年",
            "neurological_exam": "动作迟缓",
        },
    )
    v2_resp = await client.post(
        f"/api/v1/patients/{patient_id}/visits",
        json={
            "visit_date": "2026-03-01",
            "chief_complaint": "双手抖动",
            "present_illness": "较前加重",
            "neurological_exam": "步态缓慢",
        },
    )

    visit_1_id = v1_resp.json()["id"]
    visit_2_id = v2_resp.json()["id"]

    async with session_factory() as session:
        session.add_all(
            [
                Evidence(
                    patient_id=uuid.UUID(patient_id),
                    visit_id=uuid.UUID(visit_1_id),
                    fact_text="右手静止性震颤",
                    category="症状",
                    confidence=0.8,
                    source_text="右手抖动",
                ),
                Evidence(
                    patient_id=uuid.UUID(patient_id),
                    visit_id=uuid.UUID(visit_2_id),
                    fact_text="双手静止性震颤",
                    category="症状",
                    confidence=0.9,
                    source_text="双手抖动",
                ),
            ]
        )
        await session.commit()

    resp = await client.get(f"/api/v1/patients/{patient_id}/evidence")
    assert resp.status_code == 200
    body = resp.json()
    assert body["patient_id"] == patient_id
    assert body["ai_generated"] is True
    assert body["disclaimer"] == "AI辅助建议，仅供参考"
    assert len(body["evidence_items"]) == 1
    assert body["evidence_items"][0]["ai_generated"] is True


@pytest.mark.asyncio
async def test_get_evidence_404_for_missing_patient(client: AsyncClient):
    resp = await client.get(f"/api/v1/patients/{uuid.uuid4()}/evidence")
    assert resp.status_code == 404
