from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.dependencies import get_patient_service
from app.schemas.patient import PatientCreate, PatientList, PatientResponse
from app.services.patient_service import PatientService

router = APIRouter(prefix="/api/v1/patients", tags=["patients"])


@router.post("", response_model=PatientResponse, status_code=201)
async def create_patient(
    data: PatientCreate,
    service: PatientService = Depends(get_patient_service),
):
    return await service.create_patient(data)


@router.get("", response_model=PatientList)
async def list_patients(
    service: PatientService = Depends(get_patient_service),
):
    return await service.list_patients()


@router.get("/{patient_id}", response_model=PatientResponse)
async def get_patient(
    patient_id: UUID,
    service: PatientService = Depends(get_patient_service),
):
    return await service.get_patient(patient_id)
