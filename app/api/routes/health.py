import structlog
from fastapi import APIRouter

from app.api.dependencies import MemoryStoreDep, VectorStoreDep
from app.api.schemas import HealthStatus

log = structlog.get_logger("compass.api.health")
router = APIRouter()


@router.get("/health", response_model=HealthStatus)
async def health(vector_store: VectorStoreDep, memory_store: MemoryStoreDep) -> HealthStatus:
    weaviate_ok = False
    try:
        weaviate_ok = await vector_store.is_ready()
    except Exception as exc:
        log.warning("health_probe_failed", target="weaviate", error=str(exc))
    redis_ok = False
    try:
        redis_ok = await memory_store.ping()
    except Exception as exc:
        log.warning("health_probe_failed", target="redis", error=str(exc))
    return HealthStatus(
        status="ok",
        weaviate="ok" if weaviate_ok else "down",
        redis="ok" if redis_ok else "down",
    )
