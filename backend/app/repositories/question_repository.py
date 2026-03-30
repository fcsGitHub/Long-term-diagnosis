from typing import Type, List
from uuid import UUID

from sqlalchemy import select

from app.models.question import Question
from app.repositories.base import BaseRepository


class QuestionRepository(BaseRepository[Question]):
    @property
    def _model_class(self) -> Type[Question]:
        return Question

    async def get_by_patient(self, patient_id: UUID) -> List[Question]:
        result = await self._session.execute(
            select(Question).where(Question.patient_id == patient_id)
        )
        return list(result.scalars().all())

    async def get_pending(self, patient_id: UUID) -> List[Question]:
        result = await self._session.execute(
            select(Question).where(
                Question.patient_id == patient_id,
                Question.status == "pending",
            )
        )
        return list(result.scalars().all())
