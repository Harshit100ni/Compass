# Compass

Conversational HR policy navigator built on LangGraph. Upload Markdown handbooks, ask questions in natural language, get grounded answers with inline citations and a stable conversation across multiple turns.

## Architecture

```mermaid
flowchart LR
    U([User]) --> UI[Streamlit UI]
    UI -->|REST| A[FastAPI]
    A --> O[LangGraph orchestrator]
    O --> R[(Redis)]
    O --> W[(Weaviate)]
    O --> OAI[OpenAI]
    O --> C[Cohere]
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
│   ├── api/              # FastAPI: routes/v1, services, middleware, exception handlers
│   ├── core/             # Config + structured logging
│   ├── ingest/           # Markdown chunking + embedding pipeline
│   ├── memory/           # Session memory manager + rolling summarizer
│   ├── orchestrator/     # Parent LangGraph (state, routing, builder)
│   ├── protocols/        # Interface contracts the orchestrator codes against
│   └── ui/               # Streamlit app + httpx API client
├── data/                 # Sample HR policy Markdown files (demo corpus)
├── docs/                 # Architecture, API reference, sample conversations, discovery notes
├── tests/                # 38 unit tests
├── docker-compose.yml
├── Makefile
└── pyproject.toml
```

## Setup

Five steps to a running stack. After this section, see **[Using Compass](#using-compass)** for how to ingest documents and chat.

### 1. Prerequisites

- **Docker** + **Docker Compose v2** — required (everything runs in containers)
- **`make`** — for the convenience targets (everything still works without it via raw `docker compose` calls)
- Python 3.12 + `uv` — only needed if you want to run tests / linters from the host

### 2. Clone and configure

```bash
git clone <repo-url> compass && cd compass
cp .env.example .env
```

Open `.env` and set two required keys:

| Variable           | Where to get it                                       |
| ------------------ | ----------------------------------------------------- |
| `OPENAI_API_KEY`   | <https://platform.openai.com/api-keys>                |
| `COHERE_API_KEY`   | <https://dashboard.cohere.com/api-keys>               |

The other defaults (host ports, compose-internal URLs, log level) work as shipped.

### 3. Install Python dev dependencies *(optional)*

Skip this step if you only want to run the stack. Install only if you plan to run tests or lint host-side:

```bash
make install        # uv sync --all-extras
make hooks          # install pre-commit git hooks (optional)
```

### 4. Start the stack

```bash
make up
```

This builds the API and UI images on first run (~3-4 min) and starts all four containers (`weaviate`, `redis`, `api`, `ui`). After code changes, use `make rebuild` to force-rebuild and restart. `make build` does a `--no-cache` rebuild for when caches go bad.

### 5. Verify everything is healthy

```bash
docker compose ps                              # all 4 services should show "Up" and "(healthy)"
curl -s http://localhost:8000/ready            # {"status":"ok","weaviate":"ok","redis":"ok"}
curl -sf http://localhost:8501/_stcore/health  # ok
```

If any service is unhealthy, check `make logs` for the failing one. Common causes: missing API keys in `.env`, ports already in use.

---

## Using Compass

Two steps once the stack is healthy.

### Step 1 — Upload policy documents

Compass needs at least one HR policy Markdown file indexed before chat produces useful answers. Pick the path that fits — the chunker / embedder / Weaviate upsert pipeline is identical for both.

**Option A — bulk-load the demo corpus *(recommended for first run)*:**

```bash
docker compose exec api python -m app.ingest /app/data
```

Indexes the six sample policies shipped in `data/` (~89 chunks: leave, expenses, remote work, information security, performance reviews, code of conduct). You'll see `embedded_chunks` and `upserted_chunks` log lines on success.

**Option B — upload your own `.md` files via the UI:**

1. Open <http://localhost:8501>
2. In the left sidebar, drag your `.md` file(s) into the **Documents** uploader (multi-select supported, up to 20 files / 10 MB each)
3. Click **Index N file(s)** — wait for the green success banner

> **Format note:** Compass accepts Markdown only. PDFs, Word docs, and HTML aren't supported in this build — convert them to `.md` first, or upload one of the demo files in [`data/`](data/) to try the system. PDF support is on the [future-scope roadmap](#future-scope--production-trade-offs).

### Step 2 — Chat

1. Open <http://localhost:8501> if you haven't already
2. The sidebar shows a **🟢 Healthy** badge and an auto-generated session id
3. Type a question in the chat input at the bottom: *"How many vacation days do I get per year?"*
4. The orchestrator runs end-to-end (~3-5 seconds): rewrite → scope check → retrieve → rerank → answer
5. The answer comes back with inline citations like `[Leave Policy §2.1]`. Expand **Sources (N)** below the answer to see the structured citation list (doc title, header path, section number, source filename)
6. Follow-up questions reuse memory automatically: *"Can I carry them forward?"* — the rewriter resolves "them" → "vacation days" using the prior turn
7. Click **New session** in the sidebar to start a fresh conversation

For three real captured multi-turn examples (multi-turn coreference, refusal, cross-document grounding) see [docs/sample_conversations.md](docs/sample_conversations.md).

---

## API

| Endpoint           | Method | Description                                                 |
| ------------------ | ------ | ----------------------------------------------------------- |
| `/v1/chat`         | POST   | Send a user message; receive grounded answer with citations |
| `/v1/upload`       | POST   | Multipart upload of `.md` files; chunks → embeds → upserts  |
| `/health`          | GET    | Liveness probe (200 if process is up)                       |
| `/ready`           | GET    | Readiness probe (verifies Weaviate + Redis backends)        |
| `/docs`, `/redoc`  | GET    | Auto-generated OpenAPI Swagger UI / ReDoc                   |

Full reference with request/response bodies and the error envelope shape: [docs/api.md](docs/api.md).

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

## Future scope & production trade-offs

What's deliberately out of scope for an assessment build, and how each piece would extend for production.

| Area                         | Current (assessment)                                      | Production approach                                                                                  |
| ---------------------------- | --------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| Document formats             | `.md` only                                                | **PDFs and other formats parsed to Markdown via LlamaIndex + LlamaParse**, then routed through the same chunker → embedder → upsert pipeline (no chunker change needed) |
| Ingestion at scale           | Single-process CLI + sync `/v1/upload`                    | Object storage + LlamaParse + per-file job queue + side-store status tracking                        |
| Chat responses               | Synchronous JSON                                          | Token streaming via Server-Sent Events                                                               |
| Upstream exception mapping   | Catch-all 500 `internal_error`                            | Specific status codes: `429 rate_limited`, `503 dependency_unavailable`, `504 upstream_timeout`      |
| Authn / authz                | None (single-user demo)                                   | API keys or OAuth + per-tenant data isolation                                                        |
| CORS                         | Permissive (`allow_origins=["*"]`)                        | Origin allowlist                                                                                     |
| Retrieval cache              | None                                                      | LRU or Redis-backed cache keyed by `(rewritten_query, top_k)`                                        |
| Observability                | structlog with `request_id` correlation                   | OpenTelemetry distributed tracing + Prometheus metrics + Grafana dashboards                          |
| Container images             | Single-stage with uv cache mounts                         | Multi-stage builds (~200 MB savings); slim runtime image without build tooling                       |
| Rate limiting                | None                                                      | Per-API-key + per-IP token bucket (e.g. `slowapi`, Cloudflare, NGINX)                                |

### Document ingestion at scale — detailed

The assessment build accepts only `.md` files via a synchronous endpoint. For production-grade document handling:

1. **Upload to object storage.** Source files (PDFs, Word docs, HTML, scanned images) land in S3/GCS via a presigned-URL upload, not the API process.
2. **Parse to Markdown with LlamaIndex / LlamaParse.** LlamaParse handles complex PDFs (tables, multi-column, scanned text) and produces structured Markdown that the existing chunker pipeline consumes unchanged. A single transformation step at the front of the pipeline unifies file formats.
3. **Process per file in a background job queue** (Celery, RQ, arq). Each parsed Markdown file becomes one job: chunk → embed → upsert. Decouples upload latency from ingest duration, gives retry semantics, and parallelises across workers.
4. **Track ingest status** in a side store (Postgres/Redis) keyed by source so the UI can show progress and the API can prevent duplicate concurrent ingests of the same source.

## Documentation

- [docs/architecture.md](docs/architecture.md) — system + LangGraph flow diagrams, agent rationale, memory model, citation strategy, trade-offs
- [docs/api.md](docs/api.md) — endpoint reference with `curl` examples and the error envelope shape
- [docs/sample_conversations.md](docs/sample_conversations.md) — captured multi-turn dialogues against the running stack
- [docs/chunking_and_embedding.md](docs/chunking_and_embedding.md) — discovery / research notes on chunk size, overlap, header prepending, and the evidence behind each choice
