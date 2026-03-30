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
from app.schemas.evidence import MergedEvidence
from app.schemas.missing_info import GapListResponse
from app.services.evidence_merge import EvidenceMergeService
from app.services.knowledge_base import KnowledgeBaseService
from app.services.llm_service import LiteLLMAdapter
from app.services.missing_info import MissingInfoService
from app.services.prompt_loader import PromptLoader

router = APIRouter(prefix="/api/v1/patients/{patient_id}", tags=["gaps"])


async def get_missing_info_service(
    session: AsyncSession = Depends(get_async_session),
) -> MissingInfoService:
    llm_service = LiteLLMAdapter(
        model=settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        cache_enabled=settings.LLM_CACHE_ENABLED,
    )
    return MissingInfoService(
        llm_service=llm_service,
        prompt_loader=PromptLoader(),
        knowledge_base=KnowledgeBaseService(),
        session=session,
    )


def get_evidence_merge_service() -> EvidenceMergeService:
    return EvidenceMergeService()


async def _ensure_patient_exists(session: AsyncSession, patient_id: UUID) -> None:
    patient = await PatientRepository(session).get(patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")


async def _get_merged_evidence(
    session: AsyncSession,
    patient_id: UUID,
    merge_service: EvidenceMergeService,
) -> list[MergedEvidence]:
    evidence_repo = EvidenceRepository(session)
    evidences = await evidence_repo.get_by_patient(patient_id)
    if not evidences:
        return []

    visits = await VisitRepository(session).get_by_patient(patient_id)
    visit_date_map = {visit.id: visit.visit_date for visit in visits}
    for evidence in evidences:
        setattr(evidence, "visit_date", visit_date_map.get(evidence.visit_id, date.min))

    return merge_service.merge_evidence(evidences)


@router.post("/analysis/gaps", response_model=GapListResponse)
async def analyze_gaps(
    patient_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    missing_info_service: MissingInfoService = Depends(get_missing_info_service),
    merge_service: EvidenceMergeService = Depends(get_evidence_merge_service),
):
    await _ensure_patient_exists(session, patient_id)
    merged_evidence = await _get_merged_evidence(session, patient_id, merge_service)
    if not merged_evidence:
        return GapListResponse(patient_id=patient_id, gaps=[])

    gaps = await missing_info_service.identify_gaps(patient_id, merged_evidence)
    return GapListResponse(patient_id=patient_id, gaps=gaps)


@router.get("/gaps", response_model=GapListResponse)
async def get_gaps(
    patient_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    missing_info_service: MissingInfoService = Depends(get_missing_info_service),
    merge_service: EvidenceMergeService = Depends(get_evidence_merge_service),
):
    await _ensure_patient_exists(session, patient_id)
    merged_evidence = await _get_merged_evidence(session, patient_id, merge_service)
    if not merged_evidence:
        return GapListResponse(patient_id=patient_id, gaps=[])

    gaps = await missing_info_service.identify_gaps(patient_id, merged_evidence)
    return GapListResponse(patient_id=patient_id, gaps=gaps)
