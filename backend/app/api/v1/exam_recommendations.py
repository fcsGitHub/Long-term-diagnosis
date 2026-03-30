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
from app.schemas.exam_recommendation import ExamRecommendationListResponse
from app.services.evidence_merge import EvidenceMergeService
from app.services.exam_recommendation import ExamRecommendationService
from app.services.knowledge_base import KnowledgeBaseService
from app.services.llm_service import LiteLLMAdapter
from app.services.prompt_loader import PromptLoader

router = APIRouter(prefix="/api/v1/patients/{patient_id}", tags=["exam-recommendations"])


async def _get_exam_recommendation_service(
    session: AsyncSession = Depends(get_async_session),
) -> ExamRecommendationService:
    llm_service = LiteLLMAdapter(
        model=settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        cache_enabled=settings.LLM_CACHE_ENABLED,
    )
    return ExamRecommendationService(
        llm_service=llm_service,
        prompt_loader=PromptLoader(),
        knowledge_base=KnowledgeBaseService(),
        session=session,
    )


async def _ensure_patient_exists(session: AsyncSession, patient_id: UUID) -> None:
    patient = await PatientRepository(session).get(patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")


@router.get("/analysis/examinations", response_model=ExamRecommendationListResponse)
async def get_exam_recommendations(
    patient_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    exam_service: ExamRecommendationService = Depends(_get_exam_recommendation_service),
):
    await _ensure_patient_exists(session, patient_id)

    evidence_repo = EvidenceRepository(session)
    evidences = await evidence_repo.get_by_patient(patient_id)
    if not evidences:
        return ExamRecommendationListResponse(
            patient_id=patient_id, recommendations=[]
        )

    visits = await VisitRepository(session).get_by_patient(patient_id)
    visit_date_map = {visit.id: visit.visit_date for visit in visits}
    for evidence in evidences:
        setattr(evidence, "visit_date", visit_date_map.get(evidence.visit_id, date.min))

    merge_service = EvidenceMergeService()
    merged_evidence = merge_service.merge_evidence(evidences)
    if not merged_evidence:
        return ExamRecommendationListResponse(
            patient_id=patient_id, recommendations=[]
        )

    recommendations = await exam_service.get_recommendations(patient_id, merged_evidence)
    return ExamRecommendationListResponse(
        patient_id=patient_id, recommendations=recommendations
    )
