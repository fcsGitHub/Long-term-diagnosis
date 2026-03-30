from datetime import datetime
from typing import List
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class PatientCreate(BaseModel):
    name: str
    gender: str
    age: int


class PatientResponse(BaseModel):
    id: UUID
    name: str
    gender: str
    age: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PatientList(BaseModel):
    patients: List[PatientResponse]
    total: int
