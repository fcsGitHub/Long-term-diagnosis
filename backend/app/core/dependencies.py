from typing import AsyncGenerator

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=False)
async_session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        yield session


async def get_patient_service(
    session: AsyncSession = Depends(get_async_session),
):
    from app.repositories.patient_repository import PatientRepository
    from app.services.patient_service import PatientService

    repo = PatientRepository(session)
    return PatientService(repo, session)


async def get_visit_service(
    session: AsyncSession = Depends(get_async_session),
):
    from app.repositories.patient_repository import PatientRepository
    from app.repositories.visit_repository import VisitRepository
    from app.services.visit_service import VisitService

    visit_repo = VisitRepository(session)
    patient_repo = PatientRepository(session)
    return VisitService(visit_repo, patient_repo, session)
