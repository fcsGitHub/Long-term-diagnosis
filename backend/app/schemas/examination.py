from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ExaminationResultCreate(BaseModel):
    exam_type: str
    result_text: str
    result_date: date


class ExaminationResultResponse(BaseModel):
    id: UUID
    visit_id: UUID
    exam_type: str
    result_text: str
    result_date: date

    model_config = ConfigDict(from_attributes=True)
