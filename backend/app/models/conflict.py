import uuid
from datetime import datetime

from sqlalchemy import String, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, uuid_pk, created_at_col


class Conflict(Base):
    __tablename__ = "conflicts"

    id: Mapped[uuid.UUID] = uuid_pk()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id"))
    evidence_a_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("evidences.id"))
    evidence_b_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("evidences.id"))
    conflict_type: Mapped[str] = mapped_column(String(50))
    explanation: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_col()
