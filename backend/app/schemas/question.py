from __future__ import annotations

from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class QuestionItem(BaseModel):
    text: str
    priority: int = Field(ge=1, le=5)
    rationale: str
    source_type: Literal["gap", "conflict", "both"]
    source_ids: List[str]
    expected_answer_type: str


class QuestionGenerationResponse(BaseModel):
    questions: List[QuestionItem]


class QuestionResponse(BaseModel):
    id: UUID
    patient_id: UUID
    text: str
    priority: int
    rationale: str
    source_type: str
    status: str
    doctor_edit: Optional[str] = None


class QuestionListResponse(BaseModel):
    patient_id: UUID
    questions: List[QuestionResponse]
    ai_generated: bool = True
    disclaimer: str = "AI辅助建议，仅供参考"


class QuestionUpdateRequest(BaseModel):
    status: Optional[Literal["pending", "adopted", "ignored", "edited"]] = None
    text: Optional[str] = None
