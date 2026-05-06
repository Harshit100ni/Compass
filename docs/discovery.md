# Discovery — Chunking & embedding

Research notes from the design phase: how Compass turns Markdown HR policy documents into retrievable, rerankable, citable chunks, and the evidence behind each choice. Captured before implementation as a working document; preserved here so the rationale stays auditable independent of the code.

## Stack

| Layer | Choice |
| --- | --- |
| Embeddings | OpenAI `text-embedding-3-small` |
| Tokenizer | `tiktoken` with `cl100k_base` |
| Vector DB | Weaviate (hybrid BM25 + vector) |
| Reranker | Cohere `rerank-english-v3.0` (4096-token context) |

## Decisions

| Decision | Choice | Rationale |
| --- | --- | --- |
| Chunking pipeline | Header-aware split, then recursive token-budget pass for oversize sections | Honor authored section boundaries first; fall back to mechanical splitting only when needed. Semantic (embedding-similarity) chunking rejected: Chroma 2024 found ~0.5pt recall delta over recursive; FloTorch 2026 found recursive beat semantic by 15pt on factual QA. |
| Chunk size | **400 tokens** | Mid-point of the 300–512 cross-corpus consensus (Chroma, Weaviate, FloTorch). HR factual QA biases toward the lower end — answers are paragraph-localized, so smaller chunks give the reranker a sharper precision signal. 400 leaves headroom for prepended header context (~30–60 tokens). |
| Overlap | **50 tokens (~12%)** | Lower bound of Weaviate's 50–100 baseline. Chroma's evidence: smaller chunks with less overlap consistently outperform larger chunks with more overlap on precision. Header-aware boundaries are intentional and shouldn't be bridged; 50 tokens insure only against sentence-level discontinuity inside recursive splits. |
| Header prepending | Prepend `"{doc_title} — {header_path}\n\n"` to chunk text before embedding *and* BM25 indexing | Anthropic's contextual retrieval data: −35% retrieval failures (embeddings), −49% (with BM25). The cheap variant — using existing header text instead of an LLM-generated context — captures most of the lift because policy headers are already informative. |
| Tokenizer | `tiktoken` with `cl100k_base` | Definitive: tiktoken's `model.py` maps `text-embedding-3-small` → `cl100k_base`. `o200k_base` is for GPT-4o chat models, not embeddings. Character heuristics under-count systematically on Markdown (headers, URLs, list bullets tokenize denser than prose). |
| Embed batch size | Cap **100 inputs / 250K tokens per request**, whichever hits first | Inside OpenAI's 2048-input / 300K-token / 8191-per-input limits, with safety margin. Our entire corpus fits in 1–3 requests. |
| Reranker scope | Cohere top-25 → top-5 | 400-token chunks fit ~10× into the 4096-token rerank context — single-pass scoring, no auto-truncation. |

## Metadata schema

| Field | Type | Purpose |
| --- | --- | --- |
| `content` | string | Header-prepended chunk text — what gets embedded and BM25-indexed |
| `source` | string | Filename — canonical citation key and Weaviate UUID input |
| `doc_title` | string | H1 text — citation display |
| `header_path` | string | `"H1 > H2 > H3"` — citation display |
| `section_number` | string | Literal section identifier (e.g. `"2.3"`) — BM25 keyword and citation UI |
| `chunk_index` | integer | Sequential position in source — drives idempotent upsert via deterministic UUID |

Every field has a working consumer. `source` plus `chunk_index` derive a deterministic UUID, so re-ingesting the same file overwrites rather than duplicates. `doc_title`, `header_path`, and `section_number` drive citations.

## Pipeline

1. Read file, capture H1 as `doc_title`.
2. Apply `MarkdownHeaderTextSplitter` over H1/H2/H3; build `header_path` and `section_number` per section.
3. For any section that exceeds the budget, recursively split into chunks of at most 400 tokens with 50-token overlap, using `cl100k_base` for token counting.
4. Prepend the document title and header path (`"{doc_title} — {header_path}"`) to each chunk body.
5. Assign a sequential `chunk_index` per source.
6. Embed in batches of at most 100 inputs / 250K tokens via OpenAI; upsert to Weaviate with a deterministic UUID derived from `source` and `chunk_index`.

## Sources

[Anthropic — Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) ·
[Chroma — Evaluating Chunking](https://www.trychroma.com/research/evaluating-chunking) ·
[Weaviate — Chunking Strategies for RAG](https://weaviate.io/blog/chunking-strategies-for-rag) ·
[LangChain — Markdown splitter](https://docs.langchain.com/oss/python/integrations/splitters/markdown_header_metadata_splitter) ·
[OpenAI — Embeddings guide](https://platform.openai.com/docs/guides/embeddings) ·
[OpenAI Cookbook — Embedding long inputs](https://cookbook.openai.com/examples/embedding_long_inputs) ·
[Cohere — Reranking best practices](https://docs.cohere.com/docs/reranking-best-practices) ·
[openai/tiktoken](https://github.com/openai/tiktoken) ·
[FloTorch — RAG Chunking 2026 Benchmark](https://blog.premai.io/rag-chunking-strategies-the-2026-benchmark-guide/)
