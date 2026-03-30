from typing import Generic, TypeVar, Optional, List, Type
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import Base

T = TypeVar("T", bound=Base)


class BaseRepository(Generic[T]):
    def __init__(self, session: AsyncSession):
        self._session = session

    @property
    def _model_class(self) -> Type[T]:
        raise NotImplementedError

    async def get(self, id: UUID) -> Optional[T]:
        return await self._session.get(self._model_class, id)

    async def get_all(self) -> List[T]:
        result = await self._session.execute(select(self._model_class))
        return list(result.scalars().all())

    async def create(self, obj: T) -> T:
        self._session.add(obj)
        await self._session.flush()
        await self._session.refresh(obj)
        return obj

    async def update(self, obj: T) -> T:
        await self._session.flush()
        await self._session.refresh(obj)
        return obj

    async def delete(self, id: UUID) -> bool:
        obj = await self.get(id)
        if obj is None:
            return False
        await self._session.delete(obj)
        await self._session.flush()
        return True
