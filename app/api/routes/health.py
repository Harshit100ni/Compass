import structlog
from fastapi import APIRouter

from app.api.dependencies import MemoryStoreDep, VectorStoreDep
from app.api.schemas import LivenessStatus, ReadinessStatus

log = structlog.get_logger("compass.api.health")
router = APIRouter()


@router.get("/health", response_model=LivenessStatus)
async def health() -> LivenessStatus:
    return LivenessStatus(status="ok")


@router.get("/ready", response_model=ReadinessStatus)
async def ready(vector_store: VectorStoreDep, memory_store: MemoryStoreDep) -> ReadinessStatus:
    weaviate_ok = False
    try:
        weaviate_ok = await vector_store.is_ready()
    except Exception as exc:
        log.warning("readiness_probe_failed", target="weaviate", error=str(exc))
    redis_ok = False
    try:
        redis_ok = await memory_store.ping()
    except Exception as exc:
        log.warning("readiness_probe_failed", target="redis", error=str(exc))
    overall = "ok" if (weaviate_ok and redis_ok) else "degraded"
    return ReadinessStatus(
        status=overall,
        weaviate="ok" if weaviate_ok else "down",
        redis="ok" if redis_ok else "down",
    )
