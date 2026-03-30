import uuid
from datetime import date

from sqlalchemy import String, Text, ForeignKey, Date
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, uuid_pk


class ExaminationResult(Base):
    __tablename__ = "examination_results"

    id: Mapped[uuid.UUID] = uuid_pk()
    visit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("visits.id"))
    exam_type: Mapped[str] = mapped_column(String(50))
    result_text: Mapped[str] = mapped_column(Text)
    result_date: Mapped[date] = mapped_column(Date)
