from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import get_async_session
from app.models.conflict import Conflict
from app.models.question import Question
from app.repositories.patient_repository import PatientRepository
from app.repositories.question_repository import QuestionRepository
from app.schemas.conflict import ConflictItem
from app.schemas.question import (
    QuestionListResponse,
    QuestionResponse,
    QuestionUpdateRequest,
)
from app.services.llm_service import LiteLLMAdapter
from app.services.prompt_loader import PromptLoader
from app.services.question_generation import QuestionGenerationService

router = APIRouter(prefix="/api/v1/patients/{patient_id}", tags=["questions"])


async def get_question_generation_service(
    session: AsyncSession = Depends(get_async_session),
) -> QuestionGenerationService:
    llm_service = LiteLLMAdapter(
        model=settings.LLM_MODEL,
        api_key=settings.LLM_API_KEY,
        cache_enabled=settings.LLM_CACHE_ENABLED,
    )
    return QuestionGenerationService(
        llm_service=llm_service,
        prompt_loader=PromptLoader(),
        question_repo=QuestionRepository(session),
        session=session,
    )


async def _ensure_patient_exists(session: AsyncSession, patient_id: UUID) -> None:
    patient = await PatientRepository(session).get(patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")


def _parse_conflict_explanation(payload: str) -> dict[str, Any]:
    try:
        parsed = json.loads(payload)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass
    return {}


def _normalize_conflicts(conflicts: list[Conflict]) -> list[ConflictItem]:
    normalized: list[ConflictItem] = []
    for conflict in conflicts:
        parsed = _parse_conflict_explanation(conflict.explanation)
        severity = str(parsed.get("severity", "medium")).lower()
        if severity not in {"high", "medium", "low"}:
            severity = "medium"

        source_visits_raw = parsed.get("source_visits") or []
        if not isinstance(source_visits_raw, list):
            source_visits_raw = []

        conflict_type = conflict.conflict_type
        if conflict_type not in {"TEMPORAL", "FACTUAL", "EXAM_MISMATCH", "PROGRESSION"}:
            conflict_type = "FACTUAL"

        normalized.append(
            ConflictItem(
                evidence_a=str(parsed.get("evidence_a", "")),
                evidence_b=str(parsed.get("evidence_b", "")),
                conflict_type=conflict_type,
                severity=severity,
                explanation=str(parsed.get("explanation", conflict.explanation)),
                source_visits=[str(item) for item in source_visits_raw],
            )
        )
    return normalized


def _to_question_response(question: Question) -> QuestionResponse:
    return QuestionResponse(
        id=question.id,
        patient_id=question.patient_id,
        text=question.text,
        priority=question.priority,
        rationale=question.rationale,
        source_type=question.source_type,
        status=question.status,
        doctor_edit=question.doctor_edit,
    )


@router.post("/questions/generate", response_model=QuestionListResponse)
async def generate_questions(
    patient_id: UUID,
    session: AsyncSession = Depends(get_async_session),
    question_service: QuestionGenerationService = Depends(
        get_question_generation_service
    ),
):
    await _ensure_patient_exists(session, patient_id)

    conflicts_result = await session.execute(
        select(Conflict)
        .where(Conflict.patient_id == patient_id)
        .order_by(Conflict.created_at.asc())
    )
    conflicts = list(conflicts_result.scalars().all())
    conflict_items = _normalize_conflicts(conflicts)

    created_questions = await question_service.generate_questions(
        patient_id=patient_id,
        gaps=[],
        conflicts=conflict_items,
    )
    await session.commit()

    return QuestionListResponse(
        patient_id=patient_id,
        questions=[_to_question_response(item) for item in created_questions],
    )


@router.get("/questions", response_model=QuestionListResponse)
async def get_questions(
    patient_id: UUID,
    session: AsyncSession = Depends(get_async_session),
):
    await _ensure_patient_exists(session, patient_id)
    question_repo = QuestionRepository(session)
    questions = await question_repo.get_by_patient(patient_id)
    ordered = sorted(questions, key=lambda item: (item.priority, item.created_at))
    return QuestionListResponse(
        patient_id=patient_id,
        questions=[_to_question_response(item) for item in ordered],
    )


@router.patch("/questions/{question_id}", response_model=QuestionResponse)
async def update_question(
    patient_id: UUID,
    question_id: UUID,
    payload: QuestionUpdateRequest,
    session: AsyncSession = Depends(get_async_session),
):
    await _ensure_patient_exists(session, patient_id)

    question_repo = QuestionRepository(session)
    question = await question_repo.get(question_id)
    if question is None or question.patient_id != patient_id:
        raise HTTPException(status_code=404, detail="Question not found")

    if payload.status is not None:
        question.status = payload.status
    if payload.text is not None:
        question.doctor_edit = payload.text
        if payload.status is None:
            question.status = "edited"

    await question_repo.update(question)
    await session.commit()
    return _to_question_response(question)
