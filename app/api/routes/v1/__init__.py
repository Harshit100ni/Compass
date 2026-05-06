from fastapi import APIRouter

from app.api.metadata import Tags
from app.api.routes.v1.chat import router as chat_router
from app.api.routes.v1.upload import router as upload_router

v1_router = APIRouter()
v1_router.include_router(chat_router, tags=[Tags.chat])
v1_router.include_router(upload_router, tags=[Tags.upload])

__all__ = ["v1_router"]
