from typing import AsyncGenerator

import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models.base import Base
from app.models.examination_result import ExaminationResult
from app.models.patient import Patient
from app.models.visit import Visit
from scripts.seed_data import seed_database


@pytest_asyncio.fixture
async def isolated_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    session_factory = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    try:
        async with session_factory() as session:
            yield session
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()


async def test_seed_data_integrity(isolated_session: AsyncSession):
    result = await seed_database(isolated_session)

    assert result["patients"] == 3
    assert result["total_visits"] == 10

    patient_rows = await isolated_session.execute(select(Patient))
    patients = list(patient_rows.scalars().all())
    assert len(patients) == 3

    code_to_patient = {p.name.split(" ")[0]: p for p in patients}
    assert set(code_to_patient.keys()) == {"SIM-001", "SIM-002", "SIM-003"}

    visits_rows = await isolated_session.execute(select(Visit))
    visits = list(visits_rows.scalars().all())
    assert len(visits) == 10

    visits_by_patient = {
        code: [v for v in visits if v.patient_id == patient.id]
        for code, patient in code_to_patient.items()
    }
    assert len(visits_by_patient["SIM-001"]) == 4
    assert len(visits_by_patient["SIM-002"]) == 3
    assert len(visits_by_patient["SIM-003"]) == 3

    exams_rows = await isolated_session.execute(select(ExaminationResult))
    exams = list(exams_rows.scalars().all())
    assert len(exams) >= 7

    def _visits_sorted(code: str):
        return sorted(visits_by_patient[code], key=lambda x: x.visit_date)

    sim1_v2 = _visits_sorted("SIM-001")[1]
    sim1_v4 = _visits_sorted("SIM-001")[3]
    sim2_v1 = _visits_sorted("SIM-002")[0]
    sim3_v1 = _visits_sorted("SIM-003")[0]

    sim1_v2_exams = [e for e in exams if e.visit_id == sim1_v2.id]
    sim1_v4_exams = [e for e in exams if e.visit_id == sim1_v4.id]
    assert len(sim1_v2_exams) >= 1
    assert len(sim1_v4_exams) >= 1

    sim2_v1_exams = [e for e in exams if e.visit_id == sim2_v1.id]
    assert any("MRI" in e.exam_type or "影像" in e.exam_type for e in sim2_v1_exams)

    sim3_v1_exams = [e for e in exams if e.visit_id == sim3_v1.id]
    assert any("肌电图" in e.exam_type for e in sim3_v1_exams)

    sim2_visits = _visits_sorted("SIM-002")
    assert all(v.family_history is None for v in sim2_visits)

    sim1_v4_mri = [
        e
        for e in sim1_v4_exams
        if "MRI" in e.result_text or "头颅MRI" in e.result_text or "影像" in e.exam_type
    ]
    assert len(sim1_v4_mri) >= 1
    assert any("中脑轻度萎缩" in e.result_text for e in sim1_v4_mri)
