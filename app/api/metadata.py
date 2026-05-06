API_TITLE = "Compass API"
API_VERSION = "0.1.0"
API_DESCRIPTION = (
    "Conversational HR policy navigator. Endpoints for grounded chat with citations, "
    "Markdown document ingestion, and operational liveness/readiness probes."
)


class Tags:
    chat = "chat"
    upload = "upload"
    health = "health"


OPENAPI_TAGS = [
    {"name": Tags.chat, "description": "Conversational chat with grounded citations."},
    {"name": Tags.upload, "description": "Markdown document ingestion."},
    {"name": Tags.health, "description": "Liveness and readiness probes."},
]
