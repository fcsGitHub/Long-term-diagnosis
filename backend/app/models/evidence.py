import uuid
from datetime import datetime

from sqlalchemy import String, Text, Float, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, uuid_pk, created_at_col


class Evidence(Base):
    __tablename__ = "evidences"

    id: Mapped[uuid.UUID] = uuid_pk()
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id"))
    visit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("visits.id"))
    fact_text: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(50))
    confidence: Mapped[float] = mapped_column(Float)
    source_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at_col()
