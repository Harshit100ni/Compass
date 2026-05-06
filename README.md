# Compass

Conversational HR policy navigator built on LangGraph. Upload Markdown handbooks, ask questions in natural language, get grounded answers with inline citations and a stable conversation across multiple turns.

## Architecture

```mermaid
flowchart LR
    U([User]) --> UI[Streamlit UI<br/>:8501]
    UI -->|REST| A[FastAPI<br/>:8000]
    A --> O{LangGraph<br/>orchestrator}
    O <-->|session memory| R[(Redis)]
    O <-->|search · upsert| W[(Weaviate)]
    O -->|chat · embed| OAI[OpenAI]
    O -->|rerank| C[Cohere]
```

The orchestrator runs four agents per turn — **rewriter** resolves coreferences against memory; **scope guard** refuses non-HR questions; **retriever** is a tool-using ReAct subgraph over hybrid search + Cohere rerank; **answerer** produces the cited answer. Memory is a per-session rolling summary plus a recent-turn buffer in Redis. Full design in [docs/architecture.md](docs/architecture.md).

## Stack

- **Orchestration:** LangGraph state machine with multi-agent subgraphs
- **Retrieval:** Weaviate hybrid search (BM25 + vector) → Cohere cross-encoder rerank
- **Memory:** Redis-backed per-session buffer + rolling summary
- **API:** FastAPI (versioned `/v1/`) + Pydantic schemas + structured logging
- **UI:** Streamlit + httpx
- **LLMs / embeddings:** OpenAI (`text-embedding-3-small`, `gpt-4o-mini`, `gpt-4o`)

## Project layout

```
compass/
├── app/
│   ├── adapters/         # External service clients (OpenAI, Weaviate, Redis, Cohere)
│   ├── agents/           # rewriter, scope_guard, retriever, answerer (per-agent packages)
│   ├── api/              # FastAPI: routes, services, middleware, exception handlers
│   ├── core/             # Config + structured logging
│   ├── ingest/           # Markdown chunking + embedding pipeline
│   ├── memory/           # Session memory manager + rolling summarizer
│   ├── orchestrator/     # Parent LangGraph (state, routing, builder)
│   ├── protocols/        # Interface contracts the orchestrator codes against
│   └── ui/               # Streamlit app + httpx API client
├── data/                 # Sample HR policy Markdown files
├── docs/                 # Architecture, API reference, sample conversations, discovery notes
├── tests/                # 38 unit tests (orchestrator, error envelopes, ingest, memory)
├── docker-compose.yml
├── Makefile
└── pyproject.toml
```

## Setup

### 1. Prerequisites

- Docker + Docker Compose v2
- Python 3.12 and `uv` (only needed for local dev outside compose)
- `make` (for the convenience targets; everything works without it via raw `docker compose` calls)

### 2. Clone and configure

```bash
git clone <repo-url> compass && cd compass
cp .env.example .env
```

Open `.env` and set:

- `OPENAI_API_KEY` — from <https://platform.openai.com/api-keys>
- `COHERE_API_KEY` — from <https://dashboard.cohere.com/api-keys>

The other defaults (host ports, compose-internal URLs, log level) work out of the box.

### 3. Install Python dev dependencies (optional)

Only needed if you want to run tests / linters / the host-side dev loop:

```bash
make install        # runs `uv sync --all-extras`
make hooks          # installs pre-commit git hooks
```

### 4. Start the stack

```bash
make up             # `docker compose up -d` — builds images on first run
```

`make up` is enough for first-time setup. After code changes, use `make rebuild` (force-rebuild + restart). `make build --no-cache` is for clean rebuilds when caches go bad.

### 5. Verify health

```bash
docker compose ps                                       # all 4 services Up / healthy
curl -s http://localhost:8000/ready                     # {"status":"ok","weaviate":"ok","redis":"ok"}
curl -sf http://localhost:8501/_stcore/health           # ok
```

### 6. Ingest the seed corpus

```bash
docker compose exec api python -m app.ingest /app/data
```

You should see ~89 chunks indexed across 6 policy files.

### 7. Open the UI

<http://localhost:8501> — chat in the browser, or use the sidebar to upload more `.md` files at runtime.

## API

| Endpoint           | Method | Description                                                 |
| ------------------ | ------ | ----------------------------------------------------------- |
| `/v1/chat`         | POST   | Send a user message; receive grounded answer with citations |
| `/v1/upload`       | POST   | Multipart upload of `.md` files; chunks → embeds → upserts  |
| `/health`          | GET    | Liveness probe (200 if process is up)                       |
| `/ready`           | GET    | Readiness probe (verifies Weaviate + Redis backends)        |
| `/docs`, `/redoc`  | GET    | Auto-generated OpenAPI Swagger UI / ReDoc                   |

Full reference with request/response bodies and the error envelope shape: [docs/api.md](docs/api.md). Live captured multi-turn examples: [docs/sample_conversations.md](docs/sample_conversations.md).

## Common workflows

| Command            | What it does                                    |
| ------------------ | ----------------------------------------------- |
| `make up`          | Start the stack (builds on first run)           |
| `make down`        | Stop the stack                                  |
| `make rebuild`     | Rebuild images and restart                      |
| `make logs`        | Tail compose logs                               |
| `make ps`          | Show service status                             |
| `make test`        | Run the pytest suite (host-side)                |
| `make check`       | `ruff format` + `ruff check --fix` (host-side)  |

## Ingestion

Two paths share the same chunker / embedder / upsert pipeline:

- **Bulk seed (CLI)** — `python -m app.ingest <dir>` reads every `.md` file in the directory, chunks header-aware + token-budgeted (see [discovery notes](docs/chunking_and_embedding.md)), batches one embedding call, and upserts to Weaviate. Used for the seed corpus in `data/`.
- **Runtime upload (`POST /v1/upload`)** — same pipeline, multipart input, capped at 20 files / 10 MB each. The Streamlit sidebar uses this; so does the curl example in [docs/api.md](docs/api.md).

Re-uploading the same filename deletes its existing chunks first, then re-inserts (stable `uuid5("source#chunk_index")` IDs), so re-ingest is idempotent at the source level. For production-scale ingestion see the next section.

## Future scope & production trade-offs

What's deliberately out of scope for an assessment build, and how each piece would extend for production.

| Area                         | Current (assessment)                                      | Production approach                                                                  |
| ---------------------------- | --------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| Ingestion at scale           | Single-process CLI + sync `/v1/upload`                    | Object storage + LlamaIndex parser + per-file job queue + side-store status tracking |
| Chat responses               | Synchronous JSON                                          | Token streaming via Server-Sent Events                                               |
| Upstream exception mapping   | Catch-all 500 `internal_error`                            | Specific status codes: `429 rate_limited`, `503 dependency_unavailable`, `504 upstream_timeout` |
| Authn / authz                | None (single-user demo)                                   | API keys or OAuth + per-tenant data isolation                                        |
| CORS                         | Permissive (`allow_origins=["*"]`)                        | Origin allowlist                                                                     |
| Retrieval cache              | None                                                      | LRU or Redis-backed cache keyed by `(rewritten_query, top_k)`                        |
| Observability                | structlog with `request_id` correlation                   | OpenTelemetry distributed tracing + Prometheus metrics + Grafana dashboards          |
| Container images             | Single-stage with uv cache mounts                         | Multi-stage builds (~200 MB savings); slim runtime image without build tooling       |
| Rate limiting                | None                                                      | Per-API-key + per-IP token bucket (e.g. `slowapi`, Cloudflare, NGINX)                |

### Ingestion at scale — detailed

For production-grade document handling beyond the seed corpus:

1. **Upload to object storage.** PDFs land in S3/GCS via a presigned-URL upload, not the API process.
2. **Parse to Markdown with LlamaIndex.** Convert PDFs to structured Markdown so the existing chunker pipeline applies unchanged.
3. **Process per file in a background job queue** (Celery, RQ, arq). Each parsed Markdown file becomes one job: chunk → embed → upsert. Decouples upload latency from ingest duration, gives retry semantics, and parallelises across workers.
4. **Track ingest status** in a side store (Postgres/Redis) keyed by source so the UI can show progress and the API can prevent duplicate concurrent ingests of the same source.

## Documentation

- [docs/architecture.md](docs/architecture.md) — system + LangGraph flow diagrams, agent rationale, memory model, citation strategy, trade-offs
- [docs/api.md](docs/api.md) — endpoint reference with `curl` examples and the error envelope shape
- [docs/sample_conversations.md](docs/sample_conversations.md) — captured multi-turn dialogues against the running stack
- [docs/chunking_and_embedding.md](docs/chunking_and_embedding.md) — discovery / research notes on chunk size, overlap, header prepending, and the evidence behind each choice
