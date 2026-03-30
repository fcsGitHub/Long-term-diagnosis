from __future__ import annotations

from typing import List, Literal
from uuid import UUID

from pydantic import BaseModel


class ConsistencyItem(BaseModel):
    finding: str
    status: Literal["STABLE", "NEEDS_REVIEW", "SIGNIFICANT_DRIFT"]
    previous_value: str
    current_value: str
    drift_evidence: List[str]
    affected_visits: List[str]


class ConsistencyCheckResponse(BaseModel):
    consistency_items: List[ConsistencyItem]


class ConsistencyListResponse(BaseModel):
    patient_id: UUID
    consistency_items: List[ConsistencyItem]
    ai_generated: bool = True
    disclaimer: str = "AI辅助建议，仅供参考"
