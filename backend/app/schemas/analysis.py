from __future__ import annotations

from datetime import datetime
from typing import List
from uuid import UUID

from pydantic import BaseModel

from app.schemas.conflict import ConflictItem
from app.schemas.consistency import ConsistencyItem
from app.schemas.evidence import MergedEvidence
from app.schemas.exam_recommendation import ExamRecommendationItem
from app.schemas.missing_info import GapItem
from app.schemas.question import QuestionResponse


class FullAnalysisResult(BaseModel):
    patient_id: UUID
    analysis_id: UUID
    created_at: datetime
    evidence: List[MergedEvidence]
    conflicts: List[ConflictItem]
    missing_info: List[GapItem]
    questions: List[QuestionResponse]
    exam_recommendations: List[ExamRecommendationItem]
    consistency: List[ConsistencyItem]
    llm_provider: str = ""
    llm_model: str = ""
    ai_generated: bool = True
    disclaimer: str = "AI辅助建议，仅供参考"
