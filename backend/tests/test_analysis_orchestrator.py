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
from app.schemas.conflict import ConflictDetectionResponse, ConflictItem
from app.schemas.consistency import ConsistencyCheckResponse, ConsistencyItem
from app.schemas.evidence import (
    EvidenceExtractionResponse,
    EvidenceItem,
)
from app.schemas.exam_recommendation import (
    ExamRationaleResponse,
    ExamRecommendationItem,
)
from app.schemas.missing_info import GapItem, MissingInfoResponse
from app.schemas.question import QuestionGenerationResponse, QuestionItem

pytestmark = pytest.mark.asyncio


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


_EXTRACTION_RESPONSE = EvidenceExtractionResponse(
    evidence_items=[
        EvidenceItem(
            fact="右手震颤",
            category="症状",
            confidence="high",
            source_text="右手静止性震颤3年",
        ),
        EvidenceItem(
            fact="家族史阴性",
            category="病史",
            confidence="high",
            source_text="无家族史",
        ),
    ]
)

_CONFLICT_RESPONSE = ConflictDetectionResponse(
    conflicts=[
        ConflictItem(
            evidence_a="家族史阴性",
            evidence_b="父亲有类似症状",
            conflict_type="FACTUAL",
            severity="high",
            explanation="家族史记录存在矛盾",
            source_visits=["visit-1", "visit-2"],
        ),
    ]
)

_MISSING_INFO_RESPONSE = MissingInfoResponse(
    gaps=[
        GapItem(
            description="缺失嗅觉信息",
            reason="前驱症状有助于鉴别",
            priority="HIGH",
            related_evidence=["右手震颤"],
            suggested_source="病史追问",
        ),
    ]
)

_QUESTION_RESPONSE = QuestionGenerationResponse(
    questions=[
        QuestionItem(
            text="是否存在嗅觉减退？",
            priority=1,
            rationale="嗅觉减退是帕金森前驱症状",
            source_type="gap",
            source_ids=["gap-1"],
            expected_answer_type="boolean",
        ),
    ]
)

_EXAM_RESPONSE = ExamRationaleResponse(
    recommendations=[
        ExamRecommendationItem(
            exam_name="吞咽相关主诉应触发吞咽安全评估",
            priority="high",
            trigger_rationale="评估吞咽安全",
            related_gaps=["all"],
            related_evidence=["右手震颤"],
        ),
    ]
)

_CONSISTENCY_RESPONSE = ConsistencyCheckResponse(
    consistency_items=[
        ConsistencyItem(
            finding="震颤程度变化",
            status="NEEDS_REVIEW",
            previous_value="轻度右手震颤",
            current_value="双侧震颤",
            drift_evidence=["震颤范围扩大"],
            affected_visits=["visit-1", "visit-2"],
        ),
    ]
)


_LLM_CALL_SEQUENCE: list = []


def _make_sequenced_mock(responses: list):
    idx = 0

    async def _mock_complete(*args, **kwargs):
        nonlocal idx
        response_model = kwargs.get("response_model")
        for i in range(idx, len(responses)):
            resp = responses[i]
            if isinstance(resp, response_model):
                idx = i + 1
                return resp
        return responses[-1]

    return _mock_complete


async def _create_patient_with_two_visits(client: AsyncClient) -> str:
    create_resp = await client.post(
        "/api/v1/patients", json={"name": "编排患者", "gender": "男", "age": 62}
    )
    assert create_resp.status_code == 201
    patient_id = create_resp.json()["id"]

    await client.post(
        f"/api/v1/patients/{patient_id}/visits",
        json={
            "visit_date": "2025-01-01",
            "chief_complaint": "右手震颤，家族史阴性",
            "present_illness": "无家族史",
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
    return patient_id


async def _create_patient_with_one_visit(client: AsyncClient) -> str:
    create_resp = await client.post(
        "/api/v1/patients", json={"name": "单次随访患者", "gender": "女", "age": 55}
    )
    assert create_resp.status_code == 201
    patient_id = create_resp.json()["id"]

    await client.post(
        f"/api/v1/patients/{patient_id}/visits",
        json={
            "visit_date": "2025-01-01",
            "chief_complaint": "右手震颤",
            "present_illness": "右手静止性震颤1年",
            "neurological_exam": "右侧轻度震颤",
        },
    )
    return patient_id


async def test_full_analysis_returns_all_sections(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    patient_id = await _create_patient_with_two_visits(client)

    mock_complete = _make_sequenced_mock([
        _EXTRACTION_RESPONSE,
        _EXTRACTION_RESPONSE,
        _CONFLICT_RESPONSE,
        _MISSING_INFO_RESPONSE,
        _QUESTION_RESPONSE,
        _EXAM_RESPONSE,
        _CONSISTENCY_RESPONSE,
    ])
    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_complete
    )

    resp = await client.post(f"/api/v1/patients/{patient_id}/analyze")
    assert resp.status_code == 200

    body = resp.json()
    assert body["patient_id"] == patient_id
    assert "analysis_id" in body
    assert "created_at" in body
    assert isinstance(body["evidence"], list)
    assert isinstance(body["conflicts"], list)
    assert isinstance(body["missing_info"], list)
    assert isinstance(body["questions"], list)
    assert isinstance(body["exam_recommendations"], list)
    assert isinstance(body["consistency"], list)
    assert body["ai_generated"] is True
    assert body["disclaimer"] == "AI辅助建议，仅供参考"


async def test_single_visit_skips_conflict_and_consistency(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    patient_id = await _create_patient_with_one_visit(client)

    mock_complete = _make_sequenced_mock([
        _EXTRACTION_RESPONSE,
        _MISSING_INFO_RESPONSE,
        _QUESTION_RESPONSE,
        _EXAM_RESPONSE,
    ])
    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_complete
    )

    resp = await client.post(f"/api/v1/patients/{patient_id}/analyze")
    assert resp.status_code == 200

    body = resp.json()
    assert body["conflicts"] == []
    assert body["consistency"] == []
    assert isinstance(body["missing_info"], list)


async def test_module_failure_causes_graceful_degradation(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    patient_id = await _create_patient_with_two_visits(client)

    call_count = 0

    async def _mock_complete_with_conflict_failure(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        response_model = kwargs.get("response_model")

        if response_model is EvidenceExtractionResponse:
            return _EXTRACTION_RESPONSE
        if response_model is ConflictDetectionResponse:
            raise RuntimeError("Conflict service simulated failure")
        if response_model is MissingInfoResponse:
            return _MISSING_INFO_RESPONSE
        if response_model is QuestionGenerationResponse:
            return _QUESTION_RESPONSE
        if response_model is ExamRationaleResponse:
            return _EXAM_RESPONSE
        if response_model is ConsistencyCheckResponse:
            return _CONSISTENCY_RESPONSE
        return _EXTRACTION_RESPONSE

    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete",
        _mock_complete_with_conflict_failure,
    )

    resp = await client.post(f"/api/v1/patients/{patient_id}/analyze")
    assert resp.status_code == 200

    body = resp.json()
    assert body["conflicts"] == []
    assert isinstance(body["missing_info"], list)
    assert isinstance(body["evidence"], list)
    assert body["ai_generated"] is True


async def test_get_latest_analysis_returns_stored_result(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
):
    patient_id = await _create_patient_with_two_visits(client)

    mock_complete = _make_sequenced_mock([
        _EXTRACTION_RESPONSE,
        _EXTRACTION_RESPONSE,
        _CONFLICT_RESPONSE,
        _MISSING_INFO_RESPONSE,
        _QUESTION_RESPONSE,
        _EXAM_RESPONSE,
        _CONSISTENCY_RESPONSE,
    ])
    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_complete
    )

    post_resp = await client.post(f"/api/v1/patients/{patient_id}/analyze")
    assert post_resp.status_code == 200
    analysis_id = post_resp.json()["analysis_id"]

    get_resp = await client.get(f"/api/v1/patients/{patient_id}/analysis/latest")
    assert get_resp.status_code == 200
    body = get_resp.json()
    assert body["analysis_id"] == analysis_id
    assert body["patient_id"] == patient_id
    assert body["ai_generated"] is True


async def test_get_latest_analysis_404_when_no_analysis(
    client: AsyncClient,
):
    create_resp = await client.post(
        "/api/v1/patients", json={"name": "无分析患者", "gender": "女", "age": 45}
    )
    assert create_resp.status_code == 201
    patient_id = create_resp.json()["id"]

    resp = await client.get(f"/api/v1/patients/{patient_id}/analysis/latest")
    assert resp.status_code == 404
