from fastapi import APIRouter

from app.api.v1.knowledge import router as knowledge_router

api_router = APIRouter()
api_router.include_router(knowledge_router, prefix="/knowledge")

__all__ = ["api_router"]
