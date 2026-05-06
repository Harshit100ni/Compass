# Compass

Conversational HR policy navigator built on LangGraph. Upload Markdown handbooks, ask questions in natural language, get grounded answers with inline citations and a stable conversation across multiple turns.

## Architecture

```mermaid
flowchart LR
    User([User]) --> UI[Streamlit UI]
    UI -->|REST| API[FastAPI]
    API --> Graph[LangGraph<br/>orchestrator]
    Graph --> Redis[(Redis<br/>session memory)]
    Graph --> Weaviate[(Weaviate<br/>hybrid search)]
    Graph --> Cohere[Cohere<br/>rerank]
    Graph --> OpenAI[OpenAI<br/>chat + embeddings]
```

The orchestrator is a LangGraph state machine that runs four agents per turn — rewriter (resolve pronouns / coreferences against memory), scope guard (HR or refuse), retriever (a tool-using ReAct subgraph that calls hybrid search + rerank), and answerer (cited final response). Memory is a per-session rolling summary plus a recent-turn buffer in Redis. See [docs/architecture.md](docs/architecture.md) for the deep dive.

## Demo

Demo video: _coming soon._

To play with the running stack interactively: `make up`, then open <http://localhost:8501>.

## Stack

- **Orchestration:** LangGraph state machine with multi-agent subgraphs (rewriter, scope guard, retriever, answerer)
- **Retrieval:** Weaviate hybrid search (BM25 + vector) → Cohere cross-encoder rerank
- **Memory:** Redis-backed per-session buffer + rolling summary
- **API:** FastAPI
- **UI:** Streamlit
- **LLM / embeddings:** OpenAI (`text-embedding-3-small` for embeddings, `gpt-4o-mini` / `gpt-4o` for agents)

## Project layout

```
compass/
├── app/
│   ├── adapters/         # External services (OpenAI, Weaviate, Redis, Cohere)
│   ├── agents/           # rewriter, scope_guard, retriever, answerer (per-agent packages)
│   ├── api/              # FastAPI: routes, services, middleware, exception handlers
│   ├── core/             # Config + structured logging
│   ├── ingest/           # Markdown chunking + embedding pipeline
│   ├── memory/           # Session memory manager + rolling summarizer
│   ├── orchestrator/     # Parent LangGraph state machine (state, routing, builder)
│   ├── protocols/        # Interface contracts (LLM, Embedder, VectorStore, MemoryStore, Reranker)
│   └── ui/               # Streamlit app + httpx API client
├── data/                 # Sample HR policy Markdown files
├── docs/                 # Architecture, API reference, sample conversations
├── tests/                # Unit tests (orchestrator routing, error envelopes, ingest, memory)
├── docker-compose.yml
├── Makefile
└── pyproject.toml
```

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

Common targets: `make lint`, `make format`, `make test`, `make down`, `make logs`, `make rebuild`.

## API

| Endpoint           | Method | Description                                                  |
| ------------------ | ------ | ------------------------------------------------------------ |
| `/v1/chat`         | POST   | Send a user message; receive grounded answer with citations. |
| `/v1/upload`       | POST   | Multipart upload of `.md` files; chunks → embeds → upserts.  |
| `/health`          | GET    | Liveness probe (always 200 if process is up).                |
| `/ready`           | GET    | Readiness probe (verifies Weaviate + Redis backends).        |
| `/docs`, `/redoc`  | GET    | OpenAPI Swagger UI / ReDoc.                                  |

Full reference with `curl` examples: [docs/api.md](docs/api.md).

## Verify infra is healthy

```bash
docker compose ps                                       # all services Up / healthy
curl -sf http://localhost:8080/v1/.well-known/ready     # weaviate ready (exit 0)
docker compose exec -T redis redis-cli ping             # PONG
curl -s   http://localhost:8000/ready                   # {"status":"ok","weaviate":"ok","redis":"ok"}
```

## Ingest

Two paths — pick whichever fits the situation:

```bash
# Bulk-ingest the seed corpus from data/ via the CLI:
docker compose exec api python -m app.ingest /app/data

# Or upload Markdown files via the API / UI sidebar at runtime:
curl -X POST http://localhost:8000/v1/upload \
  -F "files=@data/01_leave_policy.md" -F "files=@data/02_expenses_policy.md"
```

Re-ingest is per-source delete-then-insert: chunks belonging to each uploaded source are wiped and re-inserted, so modified or shorter documents don't leave orphans. Documents removed from the source folder are not cleaned up automatically — drop the collection or delete by source to reclaim them.

## Production ingest path

Compass ships with a single-process ingest CLI plus a synchronous `/v1/upload` endpoint, sufficient for the seed corpus and assessment scope. For production-grade document handling:

1. **Upload to object storage.** PDFs land in S3/GCS via a presigned-URL upload, not the API process.
2. **Parse to Markdown with LlamaIndex.** Convert PDFs to structured Markdown so the existing chunker pipeline applies unchanged.
3. **Process per file in a background job queue** (Celery, RQ, arq). Each parsed Markdown file becomes one job: chunk → embed → upsert. Decouples upload latency from ingest duration, gives retry semantics, and parallelises across workers.
4. **Track ingest status** in a side store (Postgres/Redis) keyed by source so the UI can show progress and the API can prevent duplicate concurrent ingests of the same source.

## Documentation

- [docs/architecture.md](docs/architecture.md) — system design, LangGraph flow, agent rationale, memory model, citation strategy.
- [docs/api.md](docs/api.md) — endpoint reference with `curl` examples and the error envelope shape.
- [docs/sample_conversations.md](docs/sample_conversations.md) — captured multi-turn dialogues against the running stack.
- [docs/chunking_and_embedding.md](docs/chunking_and_embedding.md) — chunking pipeline, embedding choices, and the evidence behind each decision.
