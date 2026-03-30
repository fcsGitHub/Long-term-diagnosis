from __future__ import annotations

import json
from datetime import date
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.dependencies import get_async_session
from app.main import create_app
from app.models.analysis_result import AnalysisResult
from app.models.conflict import Conflict
from app.models.evidence import Evidence
from app.models.patient import Patient
from app.models.question import Question
from app.models.visit import Visit
from app.repositories.question_repository import QuestionRepository
from app.schemas.conflict import ConflictItem
from app.schemas.missing_info import GapItem
from app.schemas.question import QuestionGenerationResponse, QuestionItem
from app.services.prompt_loader import PromptLoader
from app.services.question_generation import QuestionGenerationService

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


def _build_question_item(idx: int) -> QuestionItem:
    return QuestionItem(
        text=f"追问问题-{idx}",
        priority=(idx % 5) + 1,
        rationale=f"临床目的-{idx}",
        source_type="conflict",
        source_ids=[f"source-{idx}"],
        expected_answer_type="text",
    )


async def _create_patient_with_conflict_records(session: AsyncSession) -> Patient:
    patient = Patient(name="追问患者", gender="男", age=63)
    session.add(patient)
    await session.flush()

    visit = Visit(
        patient_id=patient.id,
        visit_date=date(2025, 1, 1),
        chief_complaint="震颤",
        present_illness="病程进展",
        neurological_exam="轻度动作迟缓",
        family_history=None,
        scales=None,
        raw_notes=None,
    )
    session.add(visit)
    await session.flush()

    evidence_a = Evidence(
        patient_id=patient.id,
        visit_id=visit.id,
        fact_text="家族史阴性",
        category="病史",
        confidence=0.8,
        source_text="家族史阴性",
    )
    evidence_b = Evidence(
        patient_id=patient.id,
        visit_id=visit.id,
        fact_text="父亲有类似症状",
        category="病史",
        confidence=0.8,
        source_text="父亲有类似症状",
    )
    session.add_all([evidence_a, evidence_b])
    await session.flush()

    conflict = Conflict(
        patient_id=patient.id,
        evidence_a_id=evidence_a.id,
        evidence_b_id=evidence_b.id,
        conflict_type="FACTUAL",
        explanation=json.dumps(
            {
                "evidence_a": "家族史阴性",
                "evidence_b": "父亲有类似症状",
                "severity": "high",
                "explanation": "家族史记录存在矛盾",
                "source_visits": ["visit-1"],
            },
            ensure_ascii=False,
        ),
    )
    session.add(conflict)
    await session.flush()
    return patient


async def test_generate_questions_returns_question_objects(session: AsyncSession):
    patient = Patient(name="服务患者", gender="女", age=56)
    session.add(patient)
    await session.flush()

    mock_llm = AsyncMock()
    mock_llm.complete = AsyncMock(
        return_value=QuestionGenerationResponse(
            questions=[
                QuestionItem(
                    text="是否存在嗅觉减退？",
                    priority=2,
                    rationale="辅助帕金森病前驱症状评估",
                    source_type="gap",
                    source_ids=["gap-1"],
                    expected_answer_type="boolean",
                ),
                QuestionItem(
                    text="家族中是否有人出现类似震颤？",
                    priority=1,
                    rationale="澄清家族史冲突",
                    source_type="conflict",
                    source_ids=["conflict-1"],
                    expected_answer_type="text",
                ),
                QuestionItem(
                    text="症状是否在近半年明显加重？",
                    priority=3,
                    rationale="判断病程进展",
                    source_type="both",
                    source_ids=["gap-2", "conflict-2"],
                    expected_answer_type="scale",
                ),
            ]
        )
    )

    service = QuestionGenerationService(
        llm_service=mock_llm,
        prompt_loader=PromptLoader(),
        question_repo=QuestionRepository(session),
        session=session,
    )
    gaps = [
        GapItem(
            description="缺失嗅觉信息",
            reason="前驱症状有助于鉴别",
            priority="HIGH",
            related_evidence=["震颤"],
            suggested_source="病史追问",
        )
    ]
    conflicts = [
        ConflictItem(
            evidence_a="家族史阴性",
            evidence_b="父亲有类似症状",
            conflict_type="FACTUAL",
            severity="high",
            explanation="家族史冲突",
            source_visits=["visit-1", "visit-2"],
        )
    ]

    result = await service.generate_questions(
        patient.id,
        gaps=gaps,
        conflicts=conflicts,
    )

    assert len(result) == 3
    assert all(isinstance(item, Question) for item in result)
    assert [item.priority for item in result] == [1, 2, 3]
    assert result[0].text == "家族中是否有人出现类似震颤？"
    assert result[0].source_type == "conflict"


async def test_generate_questions_empty_input_returns_empty(session: AsyncSession):
    patient = Patient(name="空输入患者", gender="男", age=49)
    session.add(patient)
    await session.flush()

    mock_llm = AsyncMock()
    mock_llm.complete = AsyncMock()

    service = QuestionGenerationService(
        llm_service=mock_llm,
        prompt_loader=PromptLoader(),
        question_repo=QuestionRepository(session),
        session=session,
    )

    result = await service.generate_questions(patient.id, gaps=[], conflicts=[])

    assert result == []
    mock_llm.complete.assert_not_awaited()


async def test_generate_questions_respects_15_limit(session: AsyncSession):
    patient = Patient(name="限额患者", gender="女", age=58)
    session.add(patient)
    await session.flush()

    questions = [_build_question_item(idx) for idx in range(20)]
    mock_llm = AsyncMock()
    mock_llm.complete = AsyncMock(
        return_value=QuestionGenerationResponse(questions=questions)
    )

    service = QuestionGenerationService(
        llm_service=mock_llm,
        prompt_loader=PromptLoader(),
        question_repo=QuestionRepository(session),
        session=session,
    )
    conflicts = [
        ConflictItem(
            evidence_a="a",
            evidence_b="b",
            conflict_type="FACTUAL",
            severity="medium",
            explanation="冲突",
            source_visits=["visit-1"],
        )
    ]

    result = await service.generate_questions(patient.id, gaps=[], conflicts=conflicts)

    assert len(result) == 15
    priorities = [item.priority for item in result]
    assert priorities == sorted(priorities)


async def test_post_generate_endpoint_returns_ai_metadata(
    client: AsyncClient,
    session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    patient = await _create_patient_with_conflict_records(session)

    mock_complete = AsyncMock(
        return_value=QuestionGenerationResponse(
            questions=[
                QuestionItem(
                    text="请再次确认家族史情况？",
                    priority=1,
                    rationale="家族史冲突澄清",
                    source_type="conflict",
                    source_ids=["c-1"],
                    expected_answer_type="text",
                )
            ]
        )
    )
    monkeypatch.setattr(
        "app.services.llm_service.LiteLLMAdapter.complete", mock_complete
    )

    resp = await client.post(f"/api/v1/patients/{patient.id}/questions/generate")
    assert resp.status_code == 200
    body = resp.json()
    assert body["patient_id"] == str(patient.id)
    assert isinstance(body["questions"], list)
    assert body["ai_generated"] is True
    assert body["disclaimer"] == "AI辅助建议，仅供参考"


async def test_get_questions_endpoint_returns_200(
    client: AsyncClient,
    session: AsyncSession,
):
    patient = Patient(name="获取问题患者", gender="女", age=54)
    session.add(patient)
    await session.flush()

    analysis = AnalysisResult(
        patient_id=patient.id,
        analysis_type="question_generation",
        result_json={"seed": True},
    )
    session.add(analysis)
    await session.flush()

    question = Question(
        patient_id=patient.id,
        analysis_id=analysis.id,
        text="是否出现跌倒？",
        priority=2,
        rationale="评估病情进展",
        source_type="gap",
        status="pending",
    )
    session.add(question)
    await session.commit()

    resp = await client.get(f"/api/v1/patients/{patient.id}/questions")
    assert resp.status_code == 200
    body = resp.json()
    assert body["patient_id"] == str(patient.id)
    assert isinstance(body["questions"], list)


async def test_patch_question_status_update(client: AsyncClient, session: AsyncSession):
    patient = Patient(name="更新问题患者", gender="男", age=60)
    session.add(patient)
    await session.flush()

    analysis = AnalysisResult(
        patient_id=patient.id,
        analysis_type="question_generation",
        result_json={"seed": True},
    )
    session.add(analysis)
    await session.flush()

    question = Question(
        patient_id=patient.id,
        analysis_id=analysis.id,
        text="是否存在便秘？",
        priority=3,
        rationale="非运动症状筛查",
        source_type="gap",
        status="pending",
    )
    session.add(question)
    await session.commit()

    resp = await client.patch(
        f"/api/v1/patients/{patient.id}/questions/{question.id}",
        json={"status": "adopted"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == str(question.id)
    assert body["status"] == "adopted"
