import uuid
from datetime import date, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Patient, Visit, Evidence, Question, AnalysisResult
from app.repositories.patient_repository import PatientRepository
from app.repositories.visit_repository import VisitRepository
from app.repositories.evidence_repository import EvidenceRepository
from app.repositories.question_repository import QuestionRepository

pytestmark = pytest.mark.asyncio


def _make_patient(**overrides) -> Patient:
    defaults = dict(
        name="测试患者",
        gender="男",
        age=50,
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )
    defaults.update(overrides)
    return Patient(**defaults)


class TestPatientRepository:
    async def test_create(self, session: AsyncSession):
        repo = PatientRepository(session)
        patient = _make_patient()
        created = await repo.create(patient)

        assert created.id is not None
        assert created.name == "测试患者"

    async def test_get(self, session: AsyncSession):
        repo = PatientRepository(session)
        patient = _make_patient(name="获取测试")
        created = await repo.create(patient)

        fetched = await repo.get(created.id)
        assert fetched is not None
        assert fetched.name == "获取测试"

    async def test_get_nonexistent(self, session: AsyncSession):
        repo = PatientRepository(session)
        result = await repo.get(uuid.uuid4())
        assert result is None

    async def test_get_all(self, session: AsyncSession):
        repo = PatientRepository(session)
        await repo.create(_make_patient(name="列表A"))
        await repo.create(_make_patient(name="列表B"))

        all_patients = await repo.get_all()
        names = {p.name for p in all_patients}
        assert "列表A" in names
        assert "列表B" in names

    async def test_update(self, session: AsyncSession):
        repo = PatientRepository(session)
        patient = _make_patient(name="更新前")
        created = await repo.create(patient)

        created.name = "更新后"
        updated = await repo.update(created)
        assert updated.name == "更新后"

    async def test_delete(self, session: AsyncSession):
        repo = PatientRepository(session)
        patient = _make_patient(name="删除测试")
        created = await repo.create(patient)
        pid = created.id

        result = await repo.delete(pid)
        assert result is True

        fetched = await repo.get(pid)
        assert fetched is None

    async def test_delete_nonexistent(self, session: AsyncSession):
        repo = PatientRepository(session)
        result = await repo.delete(uuid.uuid4())
        assert result is False


class TestVisitRepository:
    async def test_create_and_get(self, session: AsyncSession):
        p_repo = PatientRepository(session)
        patient = await p_repo.create(_make_patient())

        v_repo = VisitRepository(session)
        visit = Visit(
            patient_id=patient.id,
            visit_date=date(2026, 3, 20),
            chief_complaint="头痛",
            created_at=datetime.now(),
        )
        created = await v_repo.create(visit)
        assert created.id is not None

        fetched = await v_repo.get(created.id)
        assert fetched is not None
        assert fetched.chief_complaint == "头痛"

    async def test_get_by_patient(self, session: AsyncSession):
        p_repo = PatientRepository(session)
        patient = await p_repo.create(_make_patient(name="多次就诊"))

        v_repo = VisitRepository(session)
        for i in range(3):
            await v_repo.create(Visit(
                patient_id=patient.id,
                visit_date=date(2026, 1, i + 1),
                chief_complaint=f"主诉{i}",
                created_at=datetime.now(),
            ))

        visits = await v_repo.get_by_patient(patient.id)
        assert len(visits) == 3


class TestEvidenceRepository:
    async def test_create_and_get_by_patient(self, session: AsyncSession):
        p_repo = PatientRepository(session)
        patient = await p_repo.create(_make_patient(name="证据患者"))

        v_repo = VisitRepository(session)
        visit = await v_repo.create(Visit(
            patient_id=patient.id,
            visit_date=date(2026, 3, 1),
            chief_complaint="肌无力",
            created_at=datetime.now(),
        ))

        e_repo = EvidenceRepository(session)
        ev = Evidence(
            patient_id=patient.id,
            visit_id=visit.id,
            fact_text="CK升高",
            category="实验室",
            confidence=0.9,
            source_text="血液检查",
            created_at=datetime.now(),
        )
        created = await e_repo.create(ev)
        assert created.id is not None

        evidences = await e_repo.get_by_patient(patient.id)
        assert len(evidences) >= 1
        assert evidences[0].fact_text == "CK升高"


class TestQuestionRepository:
    async def test_create_and_get_by_patient(self, session: AsyncSession):
        p_repo = PatientRepository(session)
        patient = await p_repo.create(_make_patient(name="追问患者"))

        analysis = AnalysisResult(
            patient_id=patient.id,
            analysis_type="追问",
            result_json={},
            created_at=datetime.now(),
        )
        session.add(analysis)
        await session.flush()

        q_repo = QuestionRepository(session)
        question = Question(
            patient_id=patient.id,
            analysis_id=analysis.id,
            text="是否有家族史?",
            priority=1,
            rationale="遗传性鉴别",
            source_type="gap",
            status="pending",
            created_at=datetime.now(),
        )
        created = await q_repo.create(question)
        assert created.id is not None

        questions = await q_repo.get_by_patient(patient.id)
        assert len(questions) >= 1

    async def test_get_pending(self, session: AsyncSession):
        p_repo = PatientRepository(session)
        patient = await p_repo.create(_make_patient(name="待处理追问"))

        analysis = AnalysisResult(
            patient_id=patient.id,
            analysis_type="追问",
            result_json={},
            created_at=datetime.now(),
        )
        session.add(analysis)
        await session.flush()

        q_repo = QuestionRepository(session)
        for status in ["pending", "adopted", "pending"]:
            await q_repo.create(Question(
                patient_id=patient.id,
                analysis_id=analysis.id,
                text=f"问题-{status}",
                priority=1,
                rationale="测试",
                source_type="gap",
                status=status,
                created_at=datetime.now(),
            ))

        pending = await q_repo.get_pending(patient.id)
        assert all(q.status == "pending" for q in pending)
        assert len(pending) >= 2
