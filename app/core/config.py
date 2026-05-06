from functools import lru_cache

from pydantic import BaseModel, ConfigDict, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class _ConfigSlice(BaseModel):
    model_config = ConfigDict(frozen=True)


class OpenAIConfig(_ConfigSlice):
    api_key: SecretStr
    embedding_model: str
    chat_model: str


class CohereConfig(_ConfigSlice):
    api_key: SecretStr


class WeaviateConfig(_ConfigSlice):
    http_url: str
    grpc_host: str
    grpc_port: int


class RedisConfig(_ConfigSlice):
    url: str


class RetrieverConfig(_ConfigSlice):
    max_iterations: int
    hybrid_alpha: float
    top_k_retrieve: int
    top_k_rerank: int


class MemoryConfig(_ConfigSlice):
    buffer_threshold: int
    overflow_batch: int
    ttl_seconds: int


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
    openai_chat_model: str = "gpt-4o-mini"
    retriever_max_iterations: int = 3
    retriever_hybrid_alpha: float = 0.6
    retriever_top_k_retrieve: int = 25
    retriever_top_k_rerank: int = 5
    memory_buffer_threshold: int = 6
    memory_overflow_batch: int = 3
    memory_ttl_seconds: int = 86400

    log_level: str = "INFO"

    @property
    def openai(self) -> OpenAIConfig:
        return OpenAIConfig(
            api_key=self.openai_api_key,
            embedding_model=self.openai_embedding_model,
            chat_model=self.openai_chat_model,
        )

    @property
    def cohere(self) -> CohereConfig:
        return CohereConfig(api_key=self.cohere_api_key)

    @property
    def weaviate(self) -> WeaviateConfig:
        return WeaviateConfig(
            http_url=self.weaviate_http_url,
            grpc_host=self.weaviate_grpc_host,
            grpc_port=self.weaviate_grpc_port,
        )

    @property
    def redis(self) -> RedisConfig:
        return RedisConfig(url=self.redis_url)

    @property
    def retriever(self) -> RetrieverConfig:
        return RetrieverConfig(
            max_iterations=self.retriever_max_iterations,
            hybrid_alpha=self.retriever_hybrid_alpha,
            top_k_retrieve=self.retriever_top_k_retrieve,
            top_k_rerank=self.retriever_top_k_rerank,
        )

    @property
    def memory(self) -> MemoryConfig:
        return MemoryConfig(
            buffer_threshold=self.memory_buffer_threshold,
            overflow_batch=self.memory_overflow_batch,
            ttl_seconds=self.memory_ttl_seconds,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
