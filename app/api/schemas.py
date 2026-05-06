from pydantic import BaseModel


class HealthStatus(BaseModel):
    status: str
    weaviate: str
    redis: str
