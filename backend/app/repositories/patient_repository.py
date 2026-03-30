from typing import Type

from app.models.patient import Patient
from app.repositories.base import BaseRepository


class PatientRepository(BaseRepository[Patient]):
    @property
    def _model_class(self) -> Type[Patient]:
        return Patient
