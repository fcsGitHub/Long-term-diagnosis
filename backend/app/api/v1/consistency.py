from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import get_async_session
from app.repositories.evidence_repository import EvidenceRepository
from app.repositories.patient_repository import PatientRepository
from app.repositories.visit_repository import VisitRepository
from app.schemas.consistency import ConsistencyListResponse
from app.services.consistency_check import ConsistencyCheckService
from app.services.evidence_merge import EvidenceMergeService
from app.services.llm_service import LiteLLMAdapter
from app.services.prompt_loader import PromptLoader

router = APIRouter(prefix="/api/v1/patients/{patient_id}", tags=["consistency"])


async def get_consistency_check_service(
    session: AsyncSession = Depends(get_async_session),
) -> ConsistencyCheckService:
    llm_service = LiteLLMAdapter(
        model=settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        cache_enabled=settings.LLM_CACHE_ENABLED,
    )
    return ConsistencyCheckService(
        llm_service=llm_service,
        prompt_loader=PromptLoader(),
        session=session,
    )


def get_evidence_merge_service() -> EvidenceMergeService:
    return EvidenceMergeService()


async def _ensure_patient_exists(session: AsyncSession, patient_id: UUID) -> None:
    patient = await PatientRepository(session).get(patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")


@router.get("/analysis/consistency", response_model=ConsistencyListResponse)
async def get_consistency(
    patient_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    consistency_service: ConsistencyCheckService = Depends(get_consistency_check_service),
    merge_service: EvidenceMergeService = Depends(get_evidence_merge_service),
):
    await _ensure_patient_exists(session, patient_id)

    evidence_repo = EvidenceRepository(session)
    evidences = await evidence_repo.get_by_patient(patient_id)
    if not evidences:
        return ConsistencyListResponse(patient_id=patient_id, consistency_items=[])

    visits = await VisitRepository(session).get_by_patient(patient_id)
    visit_date_map = {visit.id: visit.visit_date for visit in visits}
    for evidence in evidences:
        setattr(evidence, "visit_date", visit_date_map.get(evidence.visit_id, date.min))

    merged_evidence = merge_service.merge_evidence(evidences)
    if not merged_evidence:
        return ConsistencyListResponse(patient_id=patient_id, consistency_items=[])

    consistency_items = await consistency_service.check_consistency(
        patient_id, merged_evidence
    )
    return ConsistencyListResponse(
        patient_id=patient_id, consistency_items=consistency_items
    )
