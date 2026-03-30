from fastapi import APIRouter

from app.api.v1.analysis import router as analysis_router
from app.api.v1.consistency import router as consistency_router
from app.api.v1.evidence import router as evidence_router
from app.api.v1.exam_recommendations import router as exam_recommendations_router
from app.api.v1.gaps import router as gaps_router
from app.api.v1.health import router as health_router
from app.api.v1.knowledge import router as knowledge_router
from app.api.v1.patients import router as patients_router
from app.api.v1.questions import router as questions_router
from app.api.v1.seed import router as seed_router
from app.api.v1.visits import router as visits_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(knowledge_router)
api_v1_router.include_router(patients_router)
api_v1_router.include_router(evidence_router)
api_v1_router.include_router(consistency_router)
api_v1_router.include_router(exam_recommendations_router)
api_v1_router.include_router(gaps_router)
api_v1_router.include_router(questions_router)
api_v1_router.include_router(analysis_router)
api_v1_router.include_router(seed_router)
api_v1_router.include_router(visits_router)
