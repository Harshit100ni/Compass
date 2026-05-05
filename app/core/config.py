from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    openai_api_key: SecretStr
    cohere_api_key: SecretStr

    weaviate_http_url: str
    weaviate_grpc_host: str
    weaviate_grpc_port: int
    redis_url: str

    openai_embedding_model: str = "text-embedding-3-small"
    retriever_max_iterations: int = 3

    log_level: str = "INFO"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
