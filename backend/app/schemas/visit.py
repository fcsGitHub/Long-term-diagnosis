from datetime import date, datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class VisitCreate(BaseModel):
    visit_date: date
    chief_complaint: str
    present_illness: Optional[str] = None
    family_history: Optional[str] = None
    neurological_exam: Optional[str] = None
    scales: Optional[dict] = None
    raw_notes: Optional[str] = None


class VisitResponse(BaseModel):
    id: UUID
    patient_id: UUID
    visit_date: date
    chief_complaint: str
    present_illness: Optional[str]
    family_history: Optional[str]
    neurological_exam: Optional[str]
    scales: Optional[dict]
    raw_notes: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class VisitList(BaseModel):
    visits: List[VisitResponse]
    total: int


class FieldChange(BaseModel):
    field_name: str
    previous_value: Optional[str]
    current_value: Optional[str]


class VisitDiff(BaseModel):
    visit_id: UUID
    previous_visit_id: Optional[UUID]
    changed_fields: List[FieldChange]
    new_fields: List[str]


class TimelineEntry(BaseModel):
    visit_id: UUID
    visit_date: date
    chief_complaint: str
    summary: str
    examination_count: int


class PatientTimeline(BaseModel):
    patient_id: UUID
    patient_name: str
    visits: List[TimelineEntry]
    total_visits: int
