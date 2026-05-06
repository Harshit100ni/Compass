# API reference

Base URL: `http://localhost:8000` (host) or `http://api:8000` (compose-internal).

Interactive docs: <http://localhost:8000/docs> (Swagger), <http://localhost:8000/redoc> (ReDoc).

No authentication. Permissive CORS for dev.

## Versioning

Stable endpoints are mounted under `/v1/`. Operational endpoints (`/health`, `/ready`) are unversioned.

## Headers

| Header | Direction | Notes |
| --- | --- | --- |
| `X-Request-ID` | request (optional) | If supplied, the API echoes it back. Otherwise a `uuid4().hex` is generated. |
| `X-Request-ID` | response (always) | Correlation id, also included in error envelopes and structured logs. |

## Error envelope

Every 4xx and 5xx response uses the same shape:

```json
{
  "error": {
    "code": "validation_error",
    "message": "session_id: Field required",
    "request_id": "5bb6097b22584c1b88c945ef8b7fe9d1"
  }
}
```

| Status | Code | When |
| --- | --- | --- |
| 400 | `bad_request` | Input validation rejected before processing (filename, size, encoding, ...) |
| 404 | `not_found` | Route not found |
| 405 | `method_not_allowed` | Wrong HTTP method |
| 413 | `payload_too_large` | Request exceeds platform limit |
| 415 | `unsupported_media_type` | Content-Type mismatch |
| 422 | `validation_error` | Pydantic body validation failed |
| 500 | `internal_error` | Unhandled exception (full stack logged server-side; client gets generic message) |

5xx responses never leak stack traces or upstream error text. Server logs carry the full detail keyed by `request_id`.

## Endpoints

### `POST /v1/chat`

Send a user message; receive a grounded answer with citations.

**Request**

```bash
curl -s -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id": "demo-1", "message": "How many vacation days do I get per year?"}'
```

```json
{
  "session_id": "demo-1",
  "message": "How many vacation days do I get per year?"
}
```

| Field | Type | Notes |
| --- | --- | --- |
| `session_id` | string, min 1 char | Conversation key. Memory is keyed by this id; reusing it continues the conversation. |
| `message` | string, min 1 char | Latest user message. |

**Response 200**

```json
{
  "session_id": "demo-1",
  "answer": "Full-time employees receive 24 working days of paid annual leave per calendar year, accrued at 2 days per month [Leave Policy §2.1].",
  "citations": [
    {
      "source": "01_leave_policy.md",
      "doc_title": "Leave Policy",
      "header_path": "Annual Leave > Eligibility",
      "section_number": "2.1"
    }
  ],
  "in_scope": true
}
```

| Field | Type | Notes |
| --- | --- | --- |
| `answer` | string | Markdown. Inline `[Doc §section]` markers reference the structured citations. |
| `citations` | list | Empty for refusal turns or in-scope turns where the retriever returned nothing. |
| `in_scope` | bool | `false` → answer is the canned refusal; `true` → answer is grounded in citations. |

**Refusal example** — `in_scope: false`:

```json
{
  "session_id": "demo-1",
  "answer": "I can only help with HR and employment policy questions. Could you rephrase your question to focus on workplace policies, or ask about something like leave, expenses, conduct, or benefits?",
  "citations": [],
  "in_scope": false
}
```

### `POST /v1/upload`

Multipart upload of one or more `.md` files. Validates filenames + size + UTF-8 before processing, then chunks → embeds → upserts.

**Request**

```bash
curl -s -X POST http://localhost:8000/v1/upload \
  -F "files=@data/01_leave_policy.md" \
  -F "files=@data/02_expenses_policy.md"
```

**Caps**

| Limit | Value |
| --- | --- |
| Max files per request | 20 |
| Max bytes per file | 10 MB |
| Allowed extensions | `.md` only (case-insensitive) |
| Allowed encoding | UTF-8 |

**Response 200**

```json
{
  "files": [
    {"filename": "01_leave_policy.md", "chunks": 16},
    {"filename": "02_expenses_policy.md", "chunks": 14}
  ],
  "chunks_indexed": 30
}
```

**Response 400 (validation)**

```json
{
  "error": {
    "code": "bad_request",
    "message": "only .md files allowed: 'foo.txt'",
    "request_id": "60106e9a853546b7b21b87e477ab3fec"
  }
}
```

**Idempotency**

Re-uploading a file with the same `filename` deletes existing chunks for that source first, then re-inserts. Chunks have stable IDs (`uuid5(NAMESPACE, "{source}#{chunk_index}")`), so re-upload is safe and replaces cleanly.

### `GET /health`

Liveness probe. Always returns 200 if the process is up. Does not touch backends.

```bash
curl -s http://localhost:8000/health
# {"status":"ok"}
```

Use for k8s `livenessProbe`, load-balancer health checks, etc.

### `GET /ready`

Readiness probe. Pings Weaviate (`/v1/.well-known/ready`) and Redis (`PING`).

```bash
curl -s http://localhost:8000/ready
# {"status":"ok","weaviate":"ok","redis":"ok"}
```

| Field | Values |
| --- | --- |
| `status` | `"ok"` if both backends reachable, `"degraded"` otherwise |
| `weaviate` | `"ok"` / `"down"` |
| `redis` | `"ok"` / `"down"` |

Always returns 200 — clients distinguish on the `status` field. Use for k8s `readinessProbe` (route via `status == "ok"`).

## OpenAPI

The full machine-readable spec is at <http://localhost:8000/openapi.json>. Routes are tagged (`chat`, `upload`, `health`) for grouped rendering in `/docs`.
