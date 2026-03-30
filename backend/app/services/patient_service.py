from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.patient import Patient
from app.repositories.patient_repository import PatientRepository
from app.schemas.patient import PatientCreate, PatientResponse, PatientList


class PatientService:
    def __init__(self, patient_repo: PatientRepository, session: AsyncSession):
        self._repo = patient_repo
        self._session = session

    async def create_patient(self, data: PatientCreate) -> PatientResponse:
        patient = Patient(
            name=data.name,
            gender=data.gender,
            age=data.age,
        )
        created = await self._repo.create(patient)
        await self._session.commit()
        return PatientResponse.model_validate(created)

    async def get_patient(self, patient_id: UUID) -> PatientResponse:
        patient = await self._repo.get(patient_id)
        if patient is None:
            raise HTTPException(status_code=404, detail="Patient not found")
        return PatientResponse.model_validate(patient)

    async def list_patients(self) -> PatientList:
        patients = await self._repo.get_all()
        return PatientList(
            patients=[PatientResponse.model_validate(p) for p in patients],
            total=len(patients),
        )
