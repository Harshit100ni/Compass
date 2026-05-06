# Architecture

How Compass is built, why each piece exists, and the trade-offs taken.

## System overview

```mermaid
flowchart LR
    subgraph Client
      Browser[Browser]
    end

    subgraph Compose["docker compose"]
      direction LR
      UI[Streamlit UI<br/>:8501]
      API[FastAPI<br/>:8000]
      Weaviate[(Weaviate<br/>:8080 / :50051)]
      Redis[(Redis<br/>:6379)]
    end

    subgraph External["Managed services"]
      OpenAI[OpenAI API]
      Cohere[Cohere API]
    end

    Browser -->|HTTPS chat / upload| UI
    UI -->|REST| API
    API -->|hybrid search<br/>upsert chunks| Weaviate
    API -->|session memory<br/>summary + buffer| Redis
    API -->|chat completions<br/>embeddings| OpenAI
    API -->|rerank| Cohere
```

The four containers are independent; only the API talks to backends. The UI is a thin chat shell that hits the API and renders citations. Backends (Weaviate, Redis) persist via Docker volumes.

## Conversation orchestrator

The orchestrator is a LangGraph state machine that runs once per turn. Memory is read at the start, the four agents fire in sequence (with a refusal short-circuit), and memory is written at the end. Both the in-scope and refusal paths flow through `persist_turn`, so even refused turns are recorded for memory continuity.

```mermaid
flowchart TD
    Start([START]) --> LoadMemory[load_memory<br/><i>read summary + buffer</i>]
    LoadMemory --> Rewriter[rewriter<br/><i>resolve pronouns / coref</i>]
    Rewriter --> ScopeGuard[scope_guard<br/><i>HR or refuse?</i>]
    ScopeGuard -->|in_scope = false| Refusal[refusal<br/><i>canned message</i>]
    ScopeGuard -->|in_scope = true| Retriever[retriever subgraph]
    Retriever --> Answerer[answerer<br/><i>cited answer</i>]
    Refusal --> Persist[persist_turn<br/><i>append + maybe summarize</i>]
    Answerer --> Persist
    Persist --> End([END])
```

`TurnState` is a flat TypedDict — `session_id`, `user_message`, `summary`, `recent_turns`, `rewritten_query`, `in_scope`, `retrieved`, `answer`, `citations`. No nested sub-state; the four agents read what they need and write what they produce.

## Retriever subgraph

The retriever is a tool-using ReAct loop. The agent node decides whether to do a hybrid search, rerank current candidates, or finalize. Hard cap at 3 iterations to bound latency.

```mermaid
flowchart TD
    Start([START]) --> Agent[agent<br/><i>plan next action</i>]
    Agent -->|action = hybrid_search| Search[hybrid_search<br/><i>BM25 + vector</i>]
    Agent -->|action = rerank| Rerank[rerank<br/><i>Cohere top-25 → 5</i>]
    Agent -->|action = done| Finalize[finalize<br/><i>rerank if not done</i>]
    Search -->|iter &lt; 3| Agent
    Search -->|iter ≥ 3| Finalize
    Rerank -->|iter &lt; 3| Agent
    Rerank -->|iter ≥ 3| Finalize
    Finalize --> End([END])
```

The agent node returns a JSON action via OpenAI's `response_format=json_object` — guaranteed parseable. The router functions (`route_from_agent`, `route_after_tool`) are pure and unit-tested independently.

## Why four agents

| Agent | Why it exists | What happens without it |
| --- | --- | --- |
| **Rewriter** | Standalone-query rewriting for retrieval. Resolves pronouns (`"can I carry them forward?"` → `"can I carry vacation days forward?"`) using summary + recent turns. | Retrieval misses on follow-up questions; embeddings of "them" carry no document signal. |
| **Scope guard** | Refuse non-HR questions before any retrieval cost. Strict yes/no LLM call (no hallucinated routing logic). | Retriever spins up for "weather in Tokyo?", returns weak matches, answerer either refuses awkwardly or fabricates. |
| **Retriever** | Tool-using subgraph that decides when to search vs. rerank vs. stop. ReAct over a fixed two-tool inventory: `hybrid_search` and `rerank`. | A single fixed pipeline (`search → rerank → done`) works but can't adapt to weak first-pass results or re-query with refined terms. |
| **Answerer** | Generative quality + citation contract. Returns inline `[Doc §section]` markers in the answer text plus a structured citation list for the API. | Citation discipline drifts — the LLM either fabricates source labels or omits them entirely. |

Three of the four agents (rewriter, scope guard, retriever) use `gpt-4o-mini` — the only generative-quality-sensitive call is the answerer (`gpt-4o`). Cost is dominated by the answerer; the others are cheap classification/routing.

## Memory model

Per-session in Redis, keyed `session:{id}:summary` and `session:{id}:buffer`:

- **Buffer**: list of the last N turns (default 6) as `{user, assistant}` JSON objects.
- **Summary**: rolling text summary of older turns, regenerated when the buffer overflows.

```mermaid
flowchart LR
    NewTurn[New turn] --> Append[append to buffer]
    Append --> Check{buffer ≥<br/>threshold?}
    Check -->|no| Done([done])
    Check -->|yes| Overflow[summarize oldest N<br/>into summary]
    Overflow --> Trim[keep tail in buffer]
    Trim --> Done
```

Both keys carry a sliding TTL refreshed on every read (`get`) or write (`append_turn` / `replace_summary`). Inactive sessions are evicted automatically; active ones live as long as the user is chatting.

The rewriter sees `summary + recent_turns` to resolve coreferences against the full conversation context, even after older turns have rolled into the summary.

## Citation strategy

The answerer produces both:

1. **Inline markers** in the answer text: `... 24 working days of paid annual leave [Leave Policy §2.1] ...`. Easy for users to scan; flow with the prose.
2. **Structured citation list** (`source`, `doc_title`, `header_path`, `section_number`) returned alongside the answer. Lets the UI render an expandable "Sources" panel and lets clients build linked citations without parsing the answer text.

Both come from the same chunks the retriever surfaced. Header paths and section numbers come from the chunker's header-aware split (see [chunking_and_embedding.md](chunking_and_embedding.md)).

## Error handling at the boundary

The agent and orchestrator code has **zero `try/except`** — exceptions propagate to the FastAPI boundary, where three exception handlers translate them into the error envelope:

```json
{ "error": { "code": "...", "message": "...", "request_id": "..." } }
```

- `HTTPException` → status preserved, code mapped from a status table (`400 → bad_request`, `404 → not_found`, ...).
- Pydantic `RequestValidationError` → 422 with first-loc:msg as message.
- Catch-all `Exception` → 500, full stack logged via structlog with request_id correlation, generic `"internal server error"` returned to client (no leak).

Every response carries an `X-Request-ID` header (accepted from the client or auto-generated UUID4), bound to structlog contextvars for the request lifetime so every log line during the request is correlated.

## Component layout

| Package | Purpose |
| --- | --- |
| `app/orchestrator/` | Parent LangGraph: `state` (TypedDict), `routing` (pure routers), `refusal` (canned message), `builder` (compiled graph). |
| `app/agents/{rewriter,scope_guard,answerer}/` | Each: `agent.py` + co-located `prompt.py`, re-exported via `__init__.py`. |
| `app/agents/retriever/` | Subgraph: `state.py`, `routing.py`, `builder.py`, `prompt.py`. |
| `app/api/` | FastAPI app: `main.py` (assembly), `lifespan.py`, `metadata.py`, `dependencies.py`, `schemas.py`, `exception_handlers.py`, `routes/`, `services/`, `middleware/`. |
| `app/adapters/` | Concrete clients: OpenAI chat, OpenAI embed, Weaviate, Cohere rerank, Redis memory. |
| `app/protocols/` | Interface contracts the orchestrator and agents code against (LLM, Embedder, VectorStore, Reranker, MemoryStore). |
| `app/memory/` | Memory manager (buffer + summary mechanics) and Summarizer (rolling-summary LLM call). |
| `app/ingest/` | Markdown chunker (header-aware + recursive token-budget) and pipeline (`ingest_documents` CLI, `ingest_chunks` API helper). |
| `app/ui/` | Streamlit app + thin httpx API client. |

## Trade-offs taken

- **Synchronous `/v1/chat`** — no streaming. Simpler API; UI shows a spinner. A demo-scale assumption; production would stream tokens via SSE.
- **Synchronous `/v1/upload`** — request blocks while indexing. Capped at 20 files / 10 MB each. Production path documented in the README.
- **Catch-all 500 for upstream failures** — OpenAI rate limit, Weaviate outage, etc. all map to `internal_error` 500. Specific status mapping (429 / 503 / 504) was deliberately skipped for assessment scope; would be ~30 LOC per handler.
- **Permissive CORS** — `allow_origins=["*"]` for dev. Tighten in prod.
- **No auth** — single-user demo.
- **Single-process retrieval** — no caching layer between retrieval and rerank. For a small corpus and demo-scale traffic, this is fine; large corpora would benefit from a query cache.
