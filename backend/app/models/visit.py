import uuid
from datetime import date, datetime
from typing import Optional

from sqlalchemy import String, Text, ForeignKey, Date, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, uuid_pk, created_at_col


class Visit(Base):
    __tablename__ = "visits"

    id: Mapped[uuid.UUID] = uuid_pk()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id"))
    visit_date: Mapped[date] = mapped_column(Date)
    chief_complaint: Mapped[str] = mapped_column(Text)
    present_illness: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    family_history: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    neurological_exam: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    scales: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    raw_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = created_at_col()
