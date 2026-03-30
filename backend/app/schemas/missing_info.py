from __future__ import annotations

from typing import List, Literal
from uuid import UUID

from pydantic import BaseModel


class GapItem(BaseModel):
    description: str
    reason: str
    priority: Literal["HIGH", "MEDIUM", "LOW"]
    related_evidence: List[str]
    suggested_source: str


class MissingInfoResponse(BaseModel):
    gaps: List[GapItem]


class GapListResponse(BaseModel):
    patient_id: UUID
    gaps: List[GapItem]
    ai_generated: bool = True
    disclaimer: str = "AI辅助建议，仅供参考"
