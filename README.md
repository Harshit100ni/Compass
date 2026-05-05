# Compass

Conversational HR policy navigator built on LangGraph.

## Stack

- **Orchestration:** LangGraph state machine with multi-agent subgraphs (rewriter, scope guard, retriever, answerer)
- **Retrieval:** Weaviate hybrid search (BM25 + vector) → Cohere cross-encoder rerank
- **Memory:** Redis-backed per-session buffer + rolling summary
- **API:** FastAPI
- **UI:** Streamlit
- **LLM / embeddings:** OpenAI (`text-embedding-3-small` for embeddings)

## Tooling

- `uv` for dependency management (Python 3.12)
- `ruff` for lint and format
- `pre-commit` for git hooks
- `make` for common workflows

## Local development

```bash
cp .env.example .env       # fill in OPENAI_API_KEY and COHERE_API_KEY
make install               # uv sync (creates .venv and installs deps)
make hooks                 # install pre-commit hooks
make up                    # start weaviate + redis + api + ui
```

Common targets: `make lint`, `make format`, `make test`, `make down`, `make logs`.

## Verify infra is healthy

```bash
docker compose ps                                       # all services Up / healthy
curl -sf http://localhost:8080/v1/.well-known/ready     # weaviate ready (exit 0)
docker compose exec -T redis redis-cli ping             # PONG
curl -sf http://localhost:8000/health                   # {"status":"ok"}
```

## Ingest

```bash
docker compose exec api python -m app.ingest /app/data
```

Re-ingest is per-source delete-then-insert: chunks belonging to each uploaded source are wiped and re-inserted, so modified or shorter documents don't leave orphans. Documents removed from the source folder are not cleaned up automatically — drop the collection or delete by source to reclaim them.

## Production ingest path

Compass ships with a single-process ingest CLI sufficient for the seed corpus and assignment scope. For production-grade document handling:

1. **Upload to object storage.** PDFs land in S3/GCS via a presigned-URL upload, not the API process.
2. **Parse to Markdown with LlamaIndex.** Convert PDFs to structured Markdown so the existing chunker pipeline applies unchanged.
3. **Process per file in a background job queue** (Celery, RQ, arq). Each parsed Markdown file becomes one job: chunk → embed → upsert. Decouples upload latency from ingest duration, gives retry semantics, and parallelises across workers.
4. **Track ingest status** in a side store (Postgres/Redis) keyed by source so the UI can show progress and the API can prevent duplicate concurrent ingests of the same source.
