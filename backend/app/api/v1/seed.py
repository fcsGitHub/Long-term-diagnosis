from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import get_async_session
from scripts.seed_data import seed_database

router = APIRouter(prefix="/api/v1/seed", tags=["seed"])


@router.post("", status_code=201)
async def seed_database_endpoint(
    session: AsyncSession = Depends(get_async_session),
):
    if not settings.DEBUG:
        raise HTTPException(status_code=403, detail="Seed endpoint is development-only")
    return await seed_database(session)
