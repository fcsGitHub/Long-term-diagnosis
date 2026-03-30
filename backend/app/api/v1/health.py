from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/health", tags=["health"])


@router.get("")
async def health_check():
    return {"status": "ok", "version": "0.1.0"}
