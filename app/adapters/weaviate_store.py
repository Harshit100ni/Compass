import uuid
from urllib.parse import urlparse

import weaviate
from weaviate.classes.config import Configure, DataType, Property
from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter

from app.core import WeaviateConfig
from app.protocols import Chunk

COLLECTION_NAME = "HandbookChunk"
_NAMESPACE = uuid.NAMESPACE_DNS


def chunk_uuid(source: str, chunk_index: int) -> uuid.UUID:
    return uuid.uuid5(_NAMESPACE, f"{source}#{chunk_index}")


class WeaviateStore:
    def __init__(self, config: WeaviateConfig):
        parsed = urlparse(config.http_url)
        self._client = weaviate.use_async_with_custom(
            http_host=parsed.hostname,
            http_port=parsed.port or 80,
            http_secure=parsed.scheme == "https",
            grpc_host=config.grpc_host,
            grpc_port=config.grpc_port,
            grpc_secure=False,
        )

    async def __aenter__(self) -> "WeaviateStore":
        await self._client.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self._client.close()

    async def ensure_collection(self) -> None:
        if await self._client.collections.exists(COLLECTION_NAME):
            return
        await self._client.collections.create(
            name=COLLECTION_NAME,
            vector_config=Configure.Vectors.self_provided(),
            properties=[
                Property(name="content", data_type=DataType.TEXT),
                Property(name="source", data_type=DataType.TEXT),
                Property(name="doc_title", data_type=DataType.TEXT),
                Property(name="header_path", data_type=DataType.TEXT),
                Property(name="section_number", data_type=DataType.TEXT),
                Property(name="chunk_index", data_type=DataType.INT),
            ],
        )

    async def upsert(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        collection = self._client.collections.get(COLLECTION_NAME)

        for source in {chunk.source for chunk in chunks}:
            await collection.data.delete_many(where=Filter.by_property("source").equal(source))

        objects = [
            DataObject(
                properties={
                    "content": chunk.content,
                    "source": chunk.source,
                    "doc_title": chunk.doc_title,
                    "header_path": chunk.header_path,
                    "section_number": chunk.section_number,
                    "chunk_index": chunk.chunk_index,
                },
                vector=vector,
                uuid=chunk_uuid(chunk.source, chunk.chunk_index),
            )
            for chunk, vector in zip(chunks, embeddings, strict=True)
        ]
        response = await collection.data.insert_many(objects)
        if response.has_errors:
            raise RuntimeError(
                f"Weaviate upsert had {len(response.errors)} failures: {response.errors}"
            )
