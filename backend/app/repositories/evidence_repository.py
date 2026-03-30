from typing import Type, List
from uuid import UUID

from sqlalchemy import select

from app.models.evidence import Evidence
from app.repositories.base import BaseRepository


class EvidenceRepository(BaseRepository[Evidence]):
    @property
    def _model_class(self) -> Type[Evidence]:
        return Evidence

    async def get_by_patient(self, patient_id: UUID) -> List[Evidence]:
        result = await self._session.execute(
            select(Evidence).where(Evidence.patient_id == patient_id)
        )
        return list(result.scalars().all())
