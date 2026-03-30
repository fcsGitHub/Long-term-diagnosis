from __future__ import annotations

import json
from datetime import date
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import get_async_session
from app.models.conflict import Conflict
from app.models.evidence import Evidence
from app.repositories.evidence_repository import EvidenceRepository
from app.repositories.patient_repository import PatientRepository
from app.repositories.visit_repository import VisitRepository
from app.schemas.conflict import ConflictListResponse, ConflictResponse
from app.services.conflict_detection import ConflictDetectionService
from app.services.evidence_merge import EvidenceMergeService
from app.services.knowledge_base import KnowledgeBaseService
from app.services.llm_service import LiteLLMAdapter
from app.services.prompt_loader import PromptLoader

router = APIRouter(prefix="/api/v1/patients/{patient_id}", tags=["analysis"])

CONFLICT_TYPE_MAP = {
    "时间矛盾": "TEMPORAL",
    "症状矛盾": "FACTUAL",
    "检查矛盾": "EXAM_MISMATCH",
    "诊断矛盾": "PROGRESSION",
}


async def get_conflict_detection_service(
    session: AsyncSession = Depends(get_async_session),
) -> ConflictDetectionService:
    llm_service = LiteLLMAdapter(
        model=settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        cache_enabled=settings.LLM_CACHE_ENABLED,
    )
    return ConflictDetectionService(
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


def _normalize_conflict_type(raw_value: str) -> str:
    normalized = CONFLICT_TYPE_MAP.get(raw_value, raw_value)
    if normalized in {"TEMPORAL", "FACTUAL", "EXAM_MISMATCH", "PROGRESSION"}:
        return normalized
    return "FACTUAL"


def _normalize_severity(raw_value: str) -> str:
    if raw_value in {"high", "medium", "low"}:
        return raw_value
    return "medium"


def _parse_explanation(payload: str) -> dict[str, Any]:
    try:
        parsed = json.loads(payload)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    return {"explanation": payload}


async def _build_conflict_response(
    session: AsyncSession,
    patient_id: UUID,
    conflicts: list[Conflict],
) -> ConflictListResponse:
    evidence_ids = {
        conflict.evidence_a_id for conflict in conflicts
    } | {conflict.evidence_b_id for conflict in conflicts}
    evidence_map: dict[UUID, Evidence] = {}
    if evidence_ids:
        result = await session.execute(select(Evidence).where(Evidence.id.in_(evidence_ids)))
        evidence_map = {item.id: item for item in result.scalars().all()}

    response_items: list[ConflictResponse] = []
    for conflict in conflicts:
        parsed = _parse_explanation(conflict.explanation)
        evidence_a = str(parsed.get("evidence_a") or "")
        evidence_b = str(parsed.get("evidence_b") or "")
        if not evidence_a:
            evidence_a_obj = evidence_map.get(conflict.evidence_a_id)
            evidence_a = evidence_a_obj.fact_text if evidence_a_obj is not None else ""
        if not evidence_b:
            evidence_b_obj = evidence_map.get(conflict.evidence_b_id)
            evidence_b = evidence_b_obj.fact_text if evidence_b_obj is not None else ""

        source_visits_raw = parsed.get("source_visits") or []
        source_visits = [str(value) for value in source_visits_raw]

        response_items.append(
            ConflictResponse(
                id=conflict.id,
                patient_id=patient_id,
                evidence_a=evidence_a,
                evidence_b=evidence_b,
                conflict_type=_normalize_conflict_type(conflict.conflict_type),
                severity=_normalize_severity(str(parsed.get("severity", "medium"))),
                explanation=str(parsed.get("explanation", conflict.explanation)),
                source_visits=source_visits,
            )
        )

    return ConflictListResponse(patient_id=patient_id, conflicts=response_items)


@router.post("/analysis/conflicts", response_model=ConflictListResponse)
async def detect_conflicts(
    patient_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    conflict_service: ConflictDetectionService = Depends(get_conflict_detection_service),
    merge_service: EvidenceMergeService = Depends(get_evidence_merge_service),
):
    await _ensure_patient_exists(session, patient_id)

    evidence_repo = EvidenceRepository(session)
    evidences = await evidence_repo.get_by_patient(patient_id)
    if not evidences:
        return ConflictListResponse(patient_id=patient_id, conflicts=[])

    visits = await VisitRepository(session).get_by_patient(patient_id)
    visit_date_map = {visit.id: visit.visit_date for visit in visits}
    for evidence in evidences:
        setattr(evidence, "visit_date", visit_date_map.get(evidence.visit_id, date.min))

    merged_evidence = merge_service.merge_evidence(evidences)
    if not merged_evidence:
        return ConflictListResponse(patient_id=patient_id, conflicts=[])

    conflicts = await conflict_service.detect_conflicts(patient_id, merged_evidence)
    await session.commit()
    return await _build_conflict_response(session, patient_id, conflicts)


@router.get("/conflicts", response_model=ConflictListResponse)
async def get_conflicts(
    patient_id: UUID,
    session: AsyncSession = Depends(get_async_session),
):
    await _ensure_patient_exists(session, patient_id)

    result = await session.execute(
        select(Conflict)
        .where(Conflict.patient_id == patient_id)
        .order_by(Conflict.created_at.asc())
    )
    conflicts = list(result.scalars().all())
    return await _build_conflict_response(session, patient_id, conflicts)


from app.models.analysis_result import AnalysisResult
from app.schemas.analysis import FullAnalysisResult
from app.services.analysis_orchestrator import AnalysisOrchestrator
from app.services.evidence_extraction import EvidenceExtractionService
from app.services.missing_info import MissingInfoService
from app.services.question_generation import QuestionGenerationService
from app.services.exam_recommendation import ExamRecommendationService
from app.services.consistency_check import ConsistencyCheckService
from app.repositories.question_repository import QuestionRepository


@router.post("/analyze", response_model=FullAnalysisResult)
async def run_full_analysis(
    patient_id: UUID,
    session: AsyncSession = Depends(get_async_session),
):
    await _ensure_patient_exists(session, patient_id)

    llm_service = LiteLLMAdapter(
        model=settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        cache_enabled=settings.LLM_CACHE_ENABLED,
    )
    prompt_loader = PromptLoader()
    knowledge_base = KnowledgeBaseService()
    evidence_repo = EvidenceRepository(session)
    question_repo = QuestionRepository(session)

    orchestrator = AnalysisOrchestrator(
        evidence_extraction=EvidenceExtractionService(
            llm_service=llm_service,
            prompt_loader=prompt_loader,
            evidence_repo=evidence_repo,
            session=session,
        ),
        evidence_merge=EvidenceMergeService(),
        conflict_detection=ConflictDetectionService(
            llm_service=llm_service,
            prompt_loader=prompt_loader,
            knowledge_base=knowledge_base,
            session=session,
        ),
        missing_info=MissingInfoService(
            llm_service=llm_service,
            prompt_loader=prompt_loader,
            knowledge_base=knowledge_base,
            session=session,
        ),
        question_generation=QuestionGenerationService(
            llm_service=llm_service,
            prompt_loader=prompt_loader,
            question_repo=question_repo,
            session=session,
        ),
        exam_recommendation=ExamRecommendationService(
            llm_service=llm_service,
            prompt_loader=prompt_loader,
            knowledge_base=knowledge_base,
            session=session,
        ),
        consistency_check=ConsistencyCheckService(
            llm_service=llm_service,
            prompt_loader=prompt_loader,
            session=session,
        ),
        session=session,
    )

    result = await orchestrator.run_full_analysis(patient_id)
    await session.commit()
    return result


@router.get("/analysis/latest", response_model=FullAnalysisResult)
async def get_latest_analysis(
    patient_id: UUID,
    session: AsyncSession = Depends(get_async_session),
):
    await _ensure_patient_exists(session, patient_id)

    result = await session.execute(
        select(AnalysisResult)
        .where(
            AnalysisResult.patient_id == patient_id,
            AnalysisResult.analysis_type == "full_analysis",
        )
        .order_by(AnalysisResult.created_at.desc())
        .limit(1)
    )
    record = result.scalars().first()
    if record is None:
        raise HTTPException(status_code=404, detail="No analysis found for this patient")

    return _build_full_analysis_from_record(record)


@router.get("/analysis/results/{analysis_id}", response_model=FullAnalysisResult)
async def get_analysis_by_id(
    patient_id: UUID,
    analysis_id: UUID,
    session: AsyncSession = Depends(get_async_session),
):
    await _ensure_patient_exists(session, patient_id)

    result = await session.execute(
        select(AnalysisResult).where(
            AnalysisResult.id == analysis_id,
            AnalysisResult.patient_id == patient_id,
        )
    )
    record = result.scalars().first()
    if record is None:
        raise HTTPException(status_code=404, detail="Analysis not found")

    return _build_full_analysis_from_record(record)


def _build_full_analysis_from_record(record: AnalysisResult) -> FullAnalysisResult:
    data = record.result_json or {}
    return FullAnalysisResult(
        patient_id=record.patient_id,
        analysis_id=record.id,
        created_at=record.created_at,
        evidence=data.get("evidence", []),
        conflicts=data.get("conflicts", []),
        missing_info=data.get("missing_info", []),
        questions=data.get("questions", []),
        exam_recommendations=data.get("exam_recommendations", []),
        consistency=data.get("consistency", []),
        llm_provider=record.llm_provider or "",
        llm_model=record.llm_model or "",
    )
