from __future__ import annotations

from typing import List, Literal
from uuid import UUID

from pydantic import BaseModel


class ExamRecommendationItem(BaseModel):
    exam_name: str
    priority: Literal["high", "medium", "low"]
    trigger_rationale: str
    related_gaps: List[str] = []
    related_evidence: List[str] = []


class ExamRationaleResponse(BaseModel):
    recommendations: List[ExamRecommendationItem]


class ExamRecommendationListResponse(BaseModel):
    patient_id: UUID
    recommendations: List[ExamRecommendationItem]
    ai_generated: bool = True
    disclaimer: str = "AI辅助建议，仅供参考"
