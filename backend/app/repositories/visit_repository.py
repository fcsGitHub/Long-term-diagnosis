from typing import Type, List
from uuid import UUID

from sqlalchemy import select

from app.models.visit import Visit
from app.repositories.base import BaseRepository


class VisitRepository(BaseRepository[Visit]):
    @property
    def _model_class(self) -> Type[Visit]:
        return Visit

    async def get_by_patient(self, patient_id: UUID) -> List[Visit]:
        result = await self._session.execute(
            select(Visit).where(Visit.patient_id == patient_id)
        )
        return list(result.scalars().all())
