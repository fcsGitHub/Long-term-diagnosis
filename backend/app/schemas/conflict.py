from __future__ import annotations

from typing import List, Literal
from uuid import UUID

from pydantic import BaseModel


class ConflictItem(BaseModel):
    evidence_a: str
    evidence_b: str
    conflict_type: Literal["TEMPORAL", "FACTUAL", "EXAM_MISMATCH", "PROGRESSION"]
    severity: Literal["high", "medium", "low"]
    explanation: str
    source_visits: List[str]


class ConflictDetectionResponse(BaseModel):
    conflicts: List[ConflictItem]


class ConflictResponse(ConflictItem):
    id: UUID
    patient_id: UUID


class ConflictListResponse(BaseModel):
    patient_id: UUID
    conflicts: List[ConflictResponse]
    ai_generated: bool = True
    disclaimer: str = "AI辅助建议，仅供参考"
