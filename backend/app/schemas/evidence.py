from __future__ import annotations

from datetime import date
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel


class EvidenceItem(BaseModel):
    fact: str
    category: str
    confidence: Literal["high", "medium", "low"]
    source_text: str


class EvidenceExtractionResponse(BaseModel):
    evidence_items: List[EvidenceItem]


class VisitRef(BaseModel):
    visit_id: UUID
    visit_date: date
    source_text: str


class MergedEvidence(BaseModel):
    fact_text: str
    category: str
    confidence: float
    source_visits: List[VisitRef]
    evolution_note: Optional[str] = None
    ai_generated: bool = True


class ExtractionResultResponse(BaseModel):
    patient_id: UUID
    extracted_count: int
    ai_generated: bool = True
    disclaimer: str = "AI辅助建议，仅供参考"


class EvidenceListResponse(BaseModel):
    patient_id: UUID
    evidence_items: List[MergedEvidence]
    ai_generated: bool = True
    disclaimer: str = "AI辅助建议，仅供参考"
