import asyncio
import json
import os
import sys
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.config import settings
from app.models.base import Base
from app.models.patient import Patient
from app.repositories.patient_repository import PatientRepository
from app.repositories.visit_repository import VisitRepository
from app.schemas.examination import ExaminationResultCreate
from app.schemas.patient import PatientCreate
from app.schemas.visit import VisitCreate
from app.services.patient_service import PatientService
from app.services.visit_service import VisitService


def _default_seed_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "seed_data"


def _load_seed_files(seed_dir: Path) -> list[dict]:
    files = sorted(seed_dir.glob("sim_*.json"))
    return [json.loads(path.read_text(encoding="utf-8")) for path in files]


def _to_date(value: str) -> date:
    return date.fromisoformat(value)


def _normalize_database_url(url: str) -> str:
    split = urlsplit(url)
    if not split.query:
        return url
    query_params = parse_qsl(split.query, keep_blank_values=True)
    params = [(k, v) for k, v in query_params if k != "client_encoding"]
    if len(params) == len(query_params):
        return url
    return urlunsplit(
        (split.scheme, split.netloc, split.path, urlencode(params), split.fragment)
    )


async def seed_database(session: AsyncSession, seed_dir: Path | None = None) -> dict:
    data_dir = seed_dir or _default_seed_dir()
    payloads = _load_seed_files(data_dir)

    patient_repo = PatientRepository(session)
    visit_repo = VisitRepository(session)
    patient_service = PatientService(patient_repo, session)
    visit_service = VisitService(visit_repo, patient_repo, session)

    created_patients = 0
    created_visits = 0

    for payload in payloads:
        full_name = f"{payload['patient_code']} {payload['name']}"
        existing = await session.execute(
            select(Patient).where(Patient.name == full_name)
        )
        patient = existing.scalar_one_or_none()

        if patient is None:
            patient_resp = await patient_service.create_patient(
                PatientCreate(
                    name=full_name,
                    gender=payload["gender"],
                    age=payload["age"],
                )
            )
            patient_id = patient_resp.id
            created_patients += 1
        else:
            patient_id = patient.id

        for visit_data in payload["visits"]:
            visit_resp = await visit_service.create_visit(
                patient_id,
                VisitCreate(
                    visit_date=_to_date(visit_data["visit_date"]),
                    chief_complaint=visit_data["chief_complaint"],
                    present_illness=visit_data.get("present_illness"),
                    family_history=visit_data.get("family_history"),
                    neurological_exam=visit_data.get("neurological_exam"),
                    scales=visit_data.get("scales"),
                    raw_notes=visit_data.get("raw_notes"),
                ),
            )
            created_visits += 1

            for exam in visit_data.get("examinations", []):
                await visit_service.add_examination(
                    visit_resp.id,
                    ExaminationResultCreate(
                        exam_type=exam["exam_type"],
                        result_text=exam["result_text"],
                        result_date=_to_date(exam["result_date"]),
                    ),
                )

    return {
        "message": "种子数据已播种",
        "patients": created_patients,
        "total_visits": created_visits,
        "seed_files": len(payloads),
    }


async def seed() -> dict:
    env_db_url = os.getenv("SEED_DATABASE_URL") or os.getenv("DATABASE_URL")
    primary_url = _normalize_database_url(env_db_url or settings.DATABASE_URL)
    fallback_url = "sqlite+aiosqlite:///./backend/seed_data.db"

    async def _run_with_url(database_url: str) -> dict:
        engine = create_async_engine(database_url)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with session_factory() as session:
                return await seed_database(session)
        finally:
            await engine.dispose()

    try:
        return await _run_with_url(primary_url)
    except Exception:
        if env_db_url is not None:
            raise
        return await _run_with_url(fallback_url)


if __name__ == "__main__":
    seed_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if seed_dir:
        async def _run():
            env_db_url = os.getenv("SEED_DATABASE_URL") or os.getenv("DATABASE_URL")
            primary_url = _normalize_database_url(env_db_url or settings.DATABASE_URL)
            engine = create_async_engine(primary_url)
            session_factory = async_sessionmaker(engine, expire_on_commit=False)
            try:
                async with engine.begin() as conn:
                    await conn.run_sync(Base.metadata.create_all)
                async with session_factory() as session:
                    return await seed_database(session, seed_dir)
            finally:
                await engine.dispose()
        print(asyncio.run(_run()))
    else:
        print(asyncio.run(seed()))
