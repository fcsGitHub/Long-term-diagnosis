from __future__ import annotations

import asyncio
import json
import logging
from datetime import date
from typing import List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.analysis_result import AnalysisResult
from app.repositories.visit_repository import VisitRepository
from app.schemas.analysis import FullAnalysisResult
from app.schemas.conflict import ConflictItem
from app.schemas.consistency import ConsistencyItem
from app.schemas.evidence import MergedEvidence
from app.schemas.exam_recommendation import ExamRecommendationItem
from app.schemas.missing_info import GapItem
from app.schemas.question import QuestionResponse
from app.services.conflict_detection import ConflictDetectionService
from app.services.consistency_check import ConsistencyCheckService
from app.services.evidence_extraction import EvidenceExtractionService
from app.services.evidence_merge import EvidenceMergeService
from app.services.exam_recommendation import ExamRecommendationService
from app.services.missing_info import MissingInfoService
from app.services.question_generation import QuestionGenerationService

logger = logging.getLogger(__name__)


class AnalysisOrchestrator:
    def __init__(
        self,
        evidence_extraction: EvidenceExtractionService,
        evidence_merge: EvidenceMergeService,
        conflict_detection: ConflictDetectionService,
        missing_info: MissingInfoService,
        question_generation: QuestionGenerationService,
        exam_recommendation: ExamRecommendationService,
        consistency_check: ConsistencyCheckService,
        session: AsyncSession,
    ):
        self.evidence_extraction = evidence_extraction
        self.evidence_merge = evidence_merge
        self.conflict_detection = conflict_detection
        self.missing_info = missing_info
        self.question_generation = question_generation
        self.exam_recommendation = exam_recommendation
        self.consistency_check = consistency_check
        self.session = session

    async def run_full_analysis(self, patient_id: UUID) -> FullAnalysisResult:
        visit_repo = VisitRepository(self.session)
        visits = await visit_repo.get_by_patient(patient_id)
        is_single_visit = len(visits) <= 1

        evidence_list = await self._safe(
            self.evidence_extraction.extract_all_visits(patient_id, visits),
            default=[],
            step="evidence_extraction",
        )

        visit_date_map = {v.id: v.visit_date for v in visits}
        for ev in evidence_list:
            setattr(ev, "visit_date", visit_date_map.get(ev.visit_id, date.min))

        merged: List[MergedEvidence] = self._safe_sync(
            lambda: self.evidence_merge.merge_evidence(evidence_list),
            default=[],
            step="evidence_merge",
        )

        conflicts_raw, gaps = await self._run_detection(
            patient_id, merged, is_single_visit
        )

        results_4 = await asyncio.gather(
            self._safe(
                self.question_generation.generate_questions(
                    patient_id, gaps, conflicts_raw
                ),
                default=[],
                step="question_generation",
            ),
            self._safe(
                self.exam_recommendation.get_recommendations(patient_id, merged),
                default=[],
                step="exam_recommendation",
            ),
            return_exceptions=False,
        )
        question_orm_list = results_4[0]
        exam_items: List[ExamRecommendationItem] = results_4[1]

        questions: List[QuestionResponse] = [
            QuestionResponse(
                id=q.id,
                patient_id=q.patient_id,
                text=q.text,
                priority=q.priority,
                rationale=q.rationale,
                source_type=q.source_type,
                status=q.status,
                doctor_edit=q.doctor_edit,
            )
            for q in question_orm_list
        ]

        if is_single_visit:
            consistency: List[ConsistencyItem] = []
        else:
            consistency = await self._safe(
                self.consistency_check.check_consistency(patient_id, merged),
                default=[],
                step="consistency_check",
            )

        result_json = {
            "evidence": [e.model_dump(mode="json") for e in merged],
            "conflicts": [c.model_dump(mode="json") for c in conflicts_raw],
            "missing_info": [g.model_dump(mode="json") for g in gaps],
            "questions": [q.model_dump(mode="json") for q in questions],
            "exam_recommendations": [e.model_dump(mode="json") for e in exam_items],
            "consistency": [c.model_dump(mode="json") for c in consistency],
        }

        analysis_record = AnalysisResult(
            patient_id=patient_id,
            analysis_type="full_analysis",
            result_json=result_json,
            llm_provider=settings.LLM_PROVIDER,
            llm_model=settings.LLM_MODEL,
        )
        self.session.add(analysis_record)
        await self.session.flush()
        await self.session.refresh(analysis_record)

        return FullAnalysisResult(
            patient_id=patient_id,
            analysis_id=analysis_record.id,
            created_at=analysis_record.created_at,
            evidence=merged,
            conflicts=conflicts_raw,
            missing_info=gaps,
            questions=questions,
            exam_recommendations=exam_items,
            consistency=consistency,
            llm_provider=settings.LLM_PROVIDER,
            llm_model=settings.LLM_MODEL,
        )

    async def _run_detection(
        self,
        patient_id: UUID,
        merged: List[MergedEvidence],
        is_single_visit: bool,
    ) -> tuple[List[ConflictItem], List[GapItem]]:
        if is_single_visit:
            gaps = await self._safe(
                self.missing_info.identify_gaps(patient_id, merged),
                default=[],
                step="missing_info",
            )
            return [], gaps

        results = await asyncio.gather(
            self._safe(
                self.conflict_detection.detect_conflicts(patient_id, merged),
                default=[],
                step="conflict_detection",
            ),
            self._safe(
                self.missing_info.identify_gaps(patient_id, merged),
                default=[],
                step="missing_info",
            ),
            return_exceptions=False,
        )
        conflict_orm_list = results[0]
        gaps = results[1]

        conflicts_raw: List[ConflictItem] = []
        for c in conflict_orm_list:
            conflicts_raw.append(
                ConflictItem(
                    evidence_a=getattr(c, "evidence_a", "") or "",
                    evidence_b=getattr(c, "evidence_b", "") or "",
                    conflict_type=c.conflict_type,
                    severity=getattr(c, "severity", "medium") or "medium",
                    explanation=self._extract_explanation(c.explanation),
                    source_visits=getattr(c, "source_visits", []) or [],
                )
            )
        return conflicts_raw, gaps

    async def _safe(self, coro, *, default, step: str):
        try:
            return await coro
        except Exception:
            logger.exception("Analysis step '%s' failed", step)
            return default

    def _safe_sync(self, fn, *, default, step: str):
        try:
            return fn()
        except Exception:
            logger.exception("Analysis step '%s' failed", step)
            return default

    @staticmethod
    def _extract_explanation(raw: str) -> str:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return str(parsed.get("explanation", raw))
        except (json.JSONDecodeError, TypeError):
            pass
        return raw
