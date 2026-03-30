import uuid
from datetime import date, datetime

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.models import (
    Patient,
    Visit,
    ExaminationResult,
    Evidence,
    Conflict,
    AnalysisResult,
    Question,
)

pytestmark = pytest.mark.asyncio


class TestPatientModel:
    async def test_create_patient(self, session):
        patient = Patient(
            name="张三",
            gender="男",
            age=45,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        session.add(patient)
        await session.flush()

        assert patient.id is not None
        assert isinstance(patient.id, uuid.UUID)
        assert patient.name == "张三"
        assert patient.gender == "男"
        assert patient.age == 45

    async def test_patient_tablename(self):
        assert Patient.__tablename__ == "patients"

    async def test_patient_roundtrip(self, session):
        patient = Patient(
            name="李四",
            gender="女",
            age=30,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        session.add(patient)
        await session.flush()

        result = await session.execute(
            select(Patient).where(Patient.id == patient.id)
        )
        fetched = result.scalar_one()
        assert fetched.name == "李四"
        assert fetched.age == 30


class TestVisitModel:
    async def test_create_visit(self, session):
        patient = Patient(
            name="王五", gender="男", age=60,
            created_at=datetime.now(), updated_at=datetime.now(),
        )
        session.add(patient)
        await session.flush()

        visit = Visit(
            patient_id=patient.id,
            visit_date=date(2026, 3, 15),
            chief_complaint="头痛三天",
            present_illness="三天前无明显诱因出现头痛",
            created_at=datetime.now(),
        )
        session.add(visit)
        await session.flush()

        assert visit.id is not None
        assert visit.patient_id == patient.id
        assert visit.chief_complaint == "头痛三天"

    async def test_visit_optional_fields(self, session):
        patient = Patient(
            name="赵六", gender="女", age=25,
            created_at=datetime.now(), updated_at=datetime.now(),
        )
        session.add(patient)
        await session.flush()

        visit = Visit(
            patient_id=patient.id,
            visit_date=date(2026, 3, 20),
            chief_complaint="头晕",
            created_at=datetime.now(),
        )
        session.add(visit)
        await session.flush()

        assert visit.family_history is None
        assert visit.neurological_exam is None
        assert visit.scales is None
        assert visit.raw_notes is None

    async def test_visit_tablename(self):
        assert Visit.__tablename__ == "visits"

    async def test_visit_scales_json(self, session):
        patient = Patient(
            name="钱七", gender="男", age=55,
            created_at=datetime.now(), updated_at=datetime.now(),
        )
        session.add(patient)
        await session.flush()

        scales_data = {"MMSE": 28, "MoCA": 26}
        visit = Visit(
            patient_id=patient.id,
            visit_date=date(2026, 1, 10),
            chief_complaint="记忆力下降",
            scales=scales_data,
            created_at=datetime.now(),
        )
        session.add(visit)
        await session.flush()

        result = await session.execute(select(Visit).where(Visit.id == visit.id))
        fetched = result.scalar_one()
        assert fetched.scales == {"MMSE": 28, "MoCA": 26}


class TestExaminationResultModel:
    async def test_create_examination_result(self, session):
        patient = Patient(
            name="孙八", gender="男", age=40,
            created_at=datetime.now(), updated_at=datetime.now(),
        )
        session.add(patient)
        await session.flush()

        visit = Visit(
            patient_id=patient.id,
            visit_date=date(2026, 2, 1),
            chief_complaint="肢体无力",
            created_at=datetime.now(),
        )
        session.add(visit)
        await session.flush()

        exam = ExaminationResult(
            visit_id=visit.id,
            exam_type="影像",
            result_text="MRI示右侧基底节区信号异常",
            result_date=date(2026, 2, 2),
        )
        session.add(exam)
        await session.flush()

        assert exam.id is not None
        assert exam.exam_type == "影像"

    async def test_examination_result_tablename(self):
        assert ExaminationResult.__tablename__ == "examination_results"


class TestEvidenceModel:
    async def test_create_evidence(self, session):
        patient = Patient(
            name="周九", gender="女", age=35,
            created_at=datetime.now(), updated_at=datetime.now(),
        )
        session.add(patient)
        await session.flush()

        visit = Visit(
            patient_id=patient.id,
            visit_date=date(2026, 3, 1),
            chief_complaint="视物模糊",
            created_at=datetime.now(),
        )
        session.add(visit)
        await session.flush()

        evidence = Evidence(
            patient_id=patient.id,
            visit_id=visit.id,
            fact_text="双侧视神经炎",
            category="临床表现",
            confidence=0.85,
            source_text="2026-03-01门诊记录",
            created_at=datetime.now(),
        )
        session.add(evidence)
        await session.flush()

        assert evidence.id is not None
        assert evidence.confidence == 0.85

    async def test_evidence_tablename(self):
        assert Evidence.__tablename__ == "evidences"


class TestConflictModel:
    async def test_create_conflict(self, session):
        patient = Patient(
            name="吴十", gender="男", age=50,
            created_at=datetime.now(), updated_at=datetime.now(),
        )
        session.add(patient)
        await session.flush()

        visit = Visit(
            patient_id=patient.id,
            visit_date=date(2026, 3, 5),
            chief_complaint="肌无力",
            created_at=datetime.now(),
        )
        session.add(visit)
        await session.flush()

        ev_a = Evidence(
            patient_id=patient.id, visit_id=visit.id,
            fact_text="肌酶正常", category="实验室",
            confidence=0.9, source_text="血液检查",
            created_at=datetime.now(),
        )
        ev_b = Evidence(
            patient_id=patient.id, visit_id=visit.id,
            fact_text="肌肉活检示肌病改变", category="病理",
            confidence=0.8, source_text="活检报告",
            created_at=datetime.now(),
        )
        session.add_all([ev_a, ev_b])
        await session.flush()

        conflict = Conflict(
            patient_id=patient.id,
            evidence_a_id=ev_a.id,
            evidence_b_id=ev_b.id,
            conflict_type="矛盾",
            explanation="肌酶正常与肌病改变不一致",
            created_at=datetime.now(),
        )
        session.add(conflict)
        await session.flush()

        assert conflict.id is not None
        assert conflict.conflict_type == "矛盾"

    async def test_conflict_tablename(self):
        assert Conflict.__tablename__ == "conflicts"


class TestAnalysisResultModel:
    async def test_create_analysis_result(self, session):
        patient = Patient(
            name="郑十一", gender="女", age=28,
            created_at=datetime.now(), updated_at=datetime.now(),
        )
        session.add(patient)
        await session.flush()

        analysis = AnalysisResult(
            patient_id=patient.id,
            analysis_type="鉴别诊断",
            result_json={"diagnoses": ["NMO", "MS"], "confidence": [0.7, 0.3]},
            llm_provider="openai",
            llm_model="gpt-4",
            prompt_hash="abc123",
            created_at=datetime.now(),
        )
        session.add(analysis)
        await session.flush()

        assert analysis.id is not None
        assert analysis.result_json["diagnoses"] == ["NMO", "MS"]

    async def test_analysis_result_optional_llm_fields(self, session):
        patient = Patient(
            name="冯十二", gender="男", age=70,
            created_at=datetime.now(), updated_at=datetime.now(),
        )
        session.add(patient)
        await session.flush()

        analysis = AnalysisResult(
            patient_id=patient.id,
            analysis_type="证据链",
            result_json={"chain": []},
            created_at=datetime.now(),
        )
        session.add(analysis)
        await session.flush()

        assert analysis.llm_provider is None
        assert analysis.llm_model is None

    async def test_analysis_result_tablename(self):
        assert AnalysisResult.__tablename__ == "analysis_results"


class TestQuestionModel:
    async def test_create_question(self, session):
        patient = Patient(
            name="陈十三", gender="男", age=42,
            created_at=datetime.now(), updated_at=datetime.now(),
        )
        session.add(patient)
        await session.flush()

        analysis = AnalysisResult(
            patient_id=patient.id,
            analysis_type="追问",
            result_json={"questions": []},
            created_at=datetime.now(),
        )
        session.add(analysis)
        await session.flush()

        question = Question(
            patient_id=patient.id,
            analysis_id=analysis.id,
            text="是否有家族中类似症状?",
            priority=1,
            rationale="家族史有助于遗传性疾病鉴别",
            source_type="gap",
            status="pending",
            created_at=datetime.now(),
        )
        session.add(question)
        await session.flush()

        assert question.id is not None
        assert question.priority == 1
        assert question.status == "pending"

    async def test_question_doctor_edit_optional(self, session):
        patient = Patient(
            name="褚十四", gender="女", age=38,
            created_at=datetime.now(), updated_at=datetime.now(),
        )
        session.add(patient)
        await session.flush()

        analysis = AnalysisResult(
            patient_id=patient.id,
            analysis_type="追问",
            result_json={},
            created_at=datetime.now(),
        )
        session.add(analysis)
        await session.flush()

        question = Question(
            patient_id=patient.id,
            analysis_id=analysis.id,
            text="既往用药史?",
            priority=2,
            rationale="排除药物性因素",
            source_type="conflict",
            status="pending",
            created_at=datetime.now(),
        )
        session.add(question)
        await session.flush()

        assert question.doctor_edit is None

    async def test_question_tablename(self):
        assert Question.__tablename__ == "questions"
