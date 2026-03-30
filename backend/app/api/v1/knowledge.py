from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from app.services.knowledge_base import KnowledgeBaseService

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])

_service_cache: KnowledgeBaseService | None = None


def _default_knowledge_dir() -> Path:
    return Path(__file__).resolve().parents[4] / "knowledge"


def get_knowledge_service() -> KnowledgeBaseService:
    global _service_cache
    if _service_cache is None:
        _service_cache = KnowledgeBaseService(str(_default_knowledge_dir()))
        _service_cache.load()
    return _service_cache


@router.get("/diseases")
async def list_diseases(
    category: str = None,
    service: KnowledgeBaseService = Depends(get_knowledge_service),
):
    diseases = service.get_diseases(category)
    return [disease.to_dict() for disease in diseases]


@router.get("/diseases/{category}")
async def get_diseases_by_category(
    category: str,
    service: KnowledgeBaseService = Depends(get_knowledge_service),
):
    diseases = service.get_diseases(category)
    if not diseases:
        raise HTTPException(status_code=404, detail=f"Unknown category: {category}")
    return [disease.to_dict() for disease in diseases]
