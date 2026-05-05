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
