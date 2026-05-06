# Architecture

How Compass is built, why each piece exists, and the trade-offs taken.

## System overview

```mermaid
flowchart LR
    Browser([Browser])

    subgraph Compose["docker compose"]
        UI[Streamlit UI]
        API[FastAPI]
        Weaviate[(Weaviate)]
        Redis[(Redis)]
    end

    subgraph SaaS["External providers"]
        OpenAI[OpenAI]
        Cohere[Cohere]
    end

    Browser -->|HTTP| UI
    UI -->|/v1/chat<br/>/v1/upload| API
    API -->|hybrid search · upsert| Weaviate
    API -->|read · write memory| Redis
    API -->|chat · embed| OpenAI
    API -->|rerank| Cohere
```

Four containers run in compose: UI, API, Weaviate, Redis. Only the API talks to backends — the UI is a thin chat shell that hits the API and renders citations. Backends persist via named Docker volumes. OpenAI and Cohere are the only external network calls.

## Conversation orchestrator

The orchestrator is a LangGraph state machine that runs once per user turn. Memory is **read at step 1**, the four agents fire in sequence (with a refusal short-circuit), and memory is **written at step 6**. Both the in-scope and refusal paths flow through `persist_turn`, so even refused turns are recorded for memory continuity.

```mermaid
flowchart TD
    Start([Turn arrives])
    Start --> Memory[<b>1.</b> load_memory<br/>read summary + buffer]
    Memory --> Rewriter[<b>2.</b> rewriter<br/>resolve coreferences]
    Rewriter --> Scope{<b>3.</b> scope_guard<br/>HR question?}
    Scope -->|no| Refusal[refusal<br/>canned message]
    Scope -->|yes| Retriever[<b>4.</b> retriever subgraph]
    Retriever --> Answerer[<b>5.</b> answerer<br/>cited answer]
    Refusal --> Persist[<b>6.</b> persist_turn<br/>append + maybe summarize]
    Answerer --> Persist
    Persist --> End([Turn complete])
```

Steps 1 and 6 are the only nodes that touch Redis. The agent steps (2, 3, 4, 5) call OpenAI; step 4 also calls Weaviate and Cohere. `TurnState` is a flat TypedDict — `session_id`, `user_message`, `summary`, `recent_turns`, `rewritten_query`, `in_scope`, `retrieved`, `answer`, `citations`. No nested sub-state; agents read what they need and write what they produce.

## Retriever subgraph

The retriever is a tool-using ReAct loop. The agent node decides whether to do a hybrid search, rerank current candidates, or stop. A single iteration-cap check sits between every tool call and the next agent decision — hard cap at 3 iterations bounds latency and cost.

```mermaid
flowchart TD
    Start([START]) --> Agent[agent<br/>decide next action]
    Agent -->|hybrid_search| Search[hybrid_search<br/>BM25 + vector]
    Agent -->|rerank| Rerank[rerank<br/>Cohere top-25 → 5]
    Agent -->|done| Finalize[finalize<br/>rerank if not done]
    Search --> Cap{iterations<br/>under cap?}
    Rerank --> Cap
    Cap -->|yes| Agent
    Cap -->|no| Finalize
    Finalize --> End([END])
```

The agent returns a JSON action via OpenAI's `response_format=json_object` — guaranteed parseable. The router functions (`route_from_agent`, `route_after_tool`) are pure and unit-tested independently of the LLM.

## Why four agents

| Agent           | Why it exists                                                                                                                                       | What happens without it                                                                                  |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| **Rewriter**    | Standalone-query rewriting for retrieval. Resolves pronouns (`"can I carry them forward?"` → `"can I carry vacation days forward?"`) using summary + recent turns. | Retrieval misses on follow-up questions; embeddings of "them" carry no document signal.                  |
| **Scope guard** | Refuse non-HR questions before any retrieval cost. Strict yes/no LLM call (no hallucinated routing logic).                                          | Retriever spins up for "weather in Tokyo?", returns weak matches, answerer either refuses awkwardly or fabricates. |
| **Retriever**   | Tool-using subgraph that decides when to search, rerank, or stop. ReAct over a fixed two-tool inventory: `hybrid_search` and `rerank`.              | A fixed `search → rerank → done` pipeline works but can't adapt to weak first-pass results or re-query with refined terms. |
| **Answerer**    | Generative quality + citation contract. Returns inline `[Doc §section]` markers in the answer text plus a structured citation list for the API.    | Citation discipline drifts — the LLM either fabricates source labels or omits them entirely.            |

Three of the four agents (rewriter, scope guard, retriever) use `gpt-4o-mini`. The only generative-quality-sensitive call is the answerer (`gpt-4o`). Cost is dominated by the answerer; the others are cheap classification/routing.

## Memory model

Per-session in Redis, two keys: `session:{id}:summary` and `session:{id}:buffer`.

- **Buffer** — list of the last N turns (default 6) as `{user, assistant}` JSON objects.
- **Summary** — rolling text summary of older turns, regenerated when the buffer overflows.

```mermaid
flowchart LR
    NewTurn[append turn<br/>to buffer] --> Check{buffer ≥<br/>threshold?}
    Check -->|no| Done([done])
    Check -->|yes| Summarize[summarize oldest N<br/>into rolling summary]
    Summarize --> Trim[trim buffer to tail]
    Trim --> Done
```

Both keys carry a sliding TTL refreshed on every read (`get`) or write (`append_turn` / `replace_summary`). Inactive sessions evict automatically; active ones live as long as the user is chatting.

The rewriter sees `summary + recent_turns` together, so coreference resolution still works even after older turns have rolled into the summary.

## Citation strategy

The answerer produces both:

1. **Inline markers** in the answer text: `... 24 working days of paid annual leave [Leave Policy §2.1] ...`. Easy to scan; flow with the prose.
2. **Structured citation list** (`source`, `doc_title`, `header_path`, `section_number`) returned alongside the answer. The UI renders it as an expandable "Sources" panel; programmatic clients can build linked citations without parsing the answer text.

Both come from the same chunks the retriever surfaced. Header paths and section numbers are produced by the chunker's header-aware split (see [chunking_and_embedding.md](chunking_and_embedding.md)).

## Error handling at the boundary

Agent and orchestrator code has **zero `try/except`** — exceptions propagate to the FastAPI boundary, where three handlers translate them into the error envelope:

```json
{ "error": { "code": "...", "message": "...", "request_id": "..." } }
```

- `HTTPException` → status preserved, code mapped from a status table (`400 → bad_request`, `404 → not_found`, ...).
- Pydantic `RequestValidationError` → 422 with `loc: msg` as the message.
- Catch-all `Exception` → 500. Full stack logged via structlog with `request_id` correlation; client gets generic `"internal server error"` (no leak).

Every response carries an `X-Request-ID` header (accepted from the client or auto-generated UUID4), bound to structlog contextvars so every log line during the request is correlated.

## Component layout

| Package                                       | Purpose                                                                                                                                                |
| --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `app/orchestrator/`                           | Parent LangGraph: `state` (TypedDict), `routing` (pure routers), `refusal` (canned message), `builder` (compiled graph).                               |
| `app/agents/{rewriter,scope_guard,answerer}/` | Each: `agent.py` + co-located `prompt.py`, re-exported via `__init__.py`.                                                                              |
| `app/agents/retriever/`                       | Subgraph: `state.py`, `routing.py`, `builder.py`, `prompt.py`.                                                                                         |
| `app/api/`                                    | FastAPI app: `main.py` (assembly), `lifespan.py`, `metadata.py`, `dependencies.py`, `schemas.py`, `exception_handlers.py`, `routes/`, `services/`, `middleware/`. |
| `app/adapters/`                               | Concrete clients: OpenAI chat, OpenAI embed, Weaviate, Cohere rerank, Redis memory.                                                                    |
| `app/protocols/`                              | Interface contracts the orchestrator and agents code against (LLM, Embedder, VectorStore, Reranker, MemoryStore).                                      |
| `app/memory/`                                 | Memory manager (buffer + summary mechanics) and Summarizer (rolling-summary LLM call).                                                                 |
| `app/ingest/`                                 | Markdown chunker (header-aware + recursive token-budget) and pipeline (`ingest_documents` CLI, `ingest_chunks` API helper).                            |
| `app/ui/`                                     | Streamlit app + thin httpx API client.                                                                                                                 |

## Architectural trade-offs

These are deliberate decisions inside the architecture itself; broader product/scale trade-offs are in the [README's future-scope section](../README.md#future-scope--production-trade-offs).

- **`TurnState` is flat, not nested.** Sub-states per agent felt clean on paper but added serialization overhead and made the conditional edge harder to reason about. Flat state means each agent reads what it needs and ignores the rest.
- **Agent code has no error handling.** Exceptions propagate; the FastAPI boundary maps them. Avoids defensive `try/except` ceremony in nodes and keeps error mapping centralized.
- **One graph instance per process.** Compiled once at startup in the lifespan; reused across requests. Shaving graph-build latency off every `/v1/chat`.
- **Retriever is a *separate* subgraph, not inlined nodes.** It nests as a single node in the parent graph (`retriever_subgraph.ainvoke(...)`). Lets the retriever evolve independently; lets the parent graph treat retrieval as one logical step.
