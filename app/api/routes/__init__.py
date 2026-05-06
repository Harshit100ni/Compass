from fastapi import APIRouter

from app.api.metadata import Tags
from app.api.routes.chat import router as chat_router
from app.api.routes.health import router as health_router
from app.api.routes.upload import router as upload_router

api_router = APIRouter()
api_router.include_router(chat_router, prefix="/v1", tags=[Tags.chat])
api_router.include_router(upload_router, prefix="/v1", tags=[Tags.upload])
api_router.include_router(health_router, tags=[Tags.health])

__all__ = ["api_router"]
