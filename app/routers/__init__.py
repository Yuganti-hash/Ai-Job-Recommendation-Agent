"""FastAPI API routers package."""

from app.routers.ai_analysis import router as ai_analysis_router
from app.routers.database import router as database_router
from app.routers.embeddings import router as embeddings_router
from app.routers.jobs import router as jobs_router
from app.routers.live_jobs import router as live_jobs_router
from app.routers.live_recommendations import router as live_recommendations_router
from app.routers.recommendations import router as recommendations_router
from app.routers.resume import router as resume_router

__all__ = [
    "ai_analysis_router",
    "database_router",
    "embeddings_router",
    "jobs_router",
    "live_jobs_router",
    "live_recommendations_router",
    "recommendations_router",
    "resume_router",
]
