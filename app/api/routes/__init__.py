from fastapi import APIRouter

from app.api.metadata import Tags
from app.api.routes.health import router as health_router
from app.api.routes.v1 import v1_router

api_router = APIRouter()
api_router.include_router(v1_router, prefix="/v1")
api_router.include_router(health_router, tags=[Tags.health])

__all__ = ["api_router"]
