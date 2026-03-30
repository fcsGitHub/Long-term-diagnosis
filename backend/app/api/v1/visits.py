from uuid import UUID

from fastapi import APIRouter, Depends

from app.core.dependencies import get_visit_service
from app.schemas.examination import ExaminationResultCreate, ExaminationResultResponse
from app.schemas.visit import PatientTimeline, VisitCreate, VisitDiff, VisitList, VisitResponse
from app.services.visit_service import VisitService

router = APIRouter(prefix="/api/v1/patients/{patient_id}", tags=["visits"])


@router.post("/visits", response_model=VisitResponse, status_code=201)
async def create_visit(
    patient_id: UUID,
    data: VisitCreate,
    service: VisitService = Depends(get_visit_service),
):
    return await service.create_visit(patient_id, data)


@router.get("/visits", response_model=VisitList)
async def list_visits(
    patient_id: UUID,
    service: VisitService = Depends(get_visit_service),
):
    return await service.list_visits(patient_id)


@router.get("/visits/{visit_id}", response_model=VisitResponse)
async def get_visit(
    patient_id: UUID,
    visit_id: UUID,
    service: VisitService = Depends(get_visit_service),
):
    return await service.get_visit(patient_id, visit_id)


@router.get("/timeline", response_model=PatientTimeline)
async def get_timeline(
    patient_id: UUID,
    service: VisitService = Depends(get_visit_service),
):
    return await service.get_timeline(patient_id)


@router.get("/visits/{visit_id}/diff", response_model=VisitDiff)
async def get_visit_diff(
    patient_id: UUID,
    visit_id: UUID,
    service: VisitService = Depends(get_visit_service),
):
    return await service.get_visit_diff(patient_id, visit_id)


@router.post(
    "/visits/{visit_id}/examinations",
    response_model=ExaminationResultResponse,
    status_code=201,
)
async def add_examination(
    patient_id: UUID,
    visit_id: UUID,
    data: ExaminationResultCreate,
    service: VisitService = Depends(get_visit_service),
):
    return await service.add_examination(visit_id, data)
