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
from app.schemas.evidence import EvidenceListResponse, ExtractionResultResponse
from app.services.evidence_extraction import EvidenceExtractionService
from app.services.evidence_merge import EvidenceMergeService
from app.services.llm_service import LiteLLMAdapter
from app.services.prompt_loader import PromptLoader

router = APIRouter(prefix="/api/v1/patients/{patient_id}", tags=["evidence"])


async def get_evidence_extraction_service(
    session: AsyncSession = Depends(get_async_session),
) -> EvidenceExtractionService:
    llm_service = LiteLLMAdapter(
        model=settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        cache_enabled=settings.LLM_CACHE_ENABLED,
    )
    prompt_loader = PromptLoader()
    evidence_repo = EvidenceRepository(session)
    return EvidenceExtractionService(
        llm_service=llm_service,
        prompt_loader=prompt_loader,
        evidence_repo=evidence_repo,
        session=session,
    )


def get_evidence_merge_service() -> EvidenceMergeService:
    return EvidenceMergeService()


async def _ensure_patient_exists(session: AsyncSession, patient_id: UUID) -> None:
    patient = await PatientRepository(session).get(patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")


@router.post("/evidence/extract", response_model=ExtractionResultResponse)
async def extract_evidence(
    patient_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    extraction_service: EvidenceExtractionService = Depends(
        get_evidence_extraction_service
    ),
):
    await _ensure_patient_exists(session, patient_id)
    visits = await VisitRepository(session).get_by_patient(patient_id)
    visits = sorted(visits, key=lambda v: v.visit_date)

    extracted = await extraction_service.extract_all_visits(patient_id, visits)
    await session.commit()
    return ExtractionResultResponse(
        patient_id=patient_id,
        extracted_count=len(extracted),
        ai_generated=True,
        disclaimer="AI辅助建议，仅供参考",
    )


@router.get("/evidence", response_model=EvidenceListResponse)
async def get_evidence(
    patient_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    merge_service: EvidenceMergeService = Depends(get_evidence_merge_service),
):
    await _ensure_patient_exists(session, patient_id)

    evidence_repo = EvidenceRepository(session)
    evidences = await evidence_repo.get_by_patient(patient_id)

    visits = await VisitRepository(session).get_by_patient(patient_id)
    visit_date_map = {visit.id: visit.visit_date for visit in visits}
    for evidence in evidences:
        setattr(evidence, "visit_date", visit_date_map.get(evidence.visit_id, date.min))

    merged = merge_service.merge_evidence(evidences)
    return EvidenceListResponse(
        patient_id=patient_id,
        evidence_items=merged,
        ai_generated=True,
        disclaimer="AI辅助建议，仅供参考",
    )
