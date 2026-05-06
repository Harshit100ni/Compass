# Sample conversations

Real interactions captured against the running stack with the seed corpus loaded (`make up && docker compose exec api python -m app.ingest /app/data` — 89 chunks across 6 policy files). Session ids are real but redacted to short forms.

Each example shows the user message, the API response, and a brief note on what the orchestrator did.

---

## 1. Multi-turn coreference resolution

**Session:** `demo-vacation-…`. Same `session_id` carries memory across both turns; the second turn says "them" and the orchestrator's rewriter uses memory to resolve it.

### Turn 1

```bash
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo-vacation","message":"How many vacation days do I get per year?"}'
```

**Response**

```json
{
  "session_id": "demo-vacation",
  "answer": "Full-time employees receive 24 working days of paid annual leave per calendar year, accruing at a rate of 2 days per month [Leave Policy §2.1]. Part-time employees accrue leave on a pro-rata basis according to their contracted hours.",
  "citations": [
    {
      "source": "01_leave_policy.md",
      "doc_title": "Leave Policy",
      "header_path": "2. Annual leave (vacation) > 2.1 Entitlement",
      "section_number": "2.1"
    },
    {
      "source": "01_leave_policy.md",
      "doc_title": "Leave Policy",
      "header_path": "2. Annual leave (vacation) > 2.3 Carry-forward",
      "section_number": "2.3"
    }
  ],
  "in_scope": true
}
```

(Trimmed to top 2 citations; the response includes 5.)

### Turn 2 — same session

```bash
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo-vacation","message":"Can I carry them forward to next year?"}'
```

**Response**

```json
{
  "session_id": "demo-vacation",
  "answer": "Yes, you can carry forward up to 5 unused annual leave days into the following calendar year. However, these carried-forward days must be used by March 31, or they will be forfeited and not paid out [Leave Policy §2.3].",
  "citations": [
    {
      "source": "01_leave_policy.md",
      "doc_title": "Leave Policy",
      "header_path": "2. Annual leave (vacation) > 2.3 Carry-forward",
      "section_number": "2.3"
    }
  ],
  "in_scope": true
}
```

**What happened:**
- The rewriter saw the prior turn in memory and rewrote `"Can I carry them forward to next year?"` into a self-contained query about *vacation days*. Without memory, "them" carries no document signal and retrieval misses.
- The retriever's hybrid search returned candidates centered on §2.3 ("Carry-forward"); the answerer cited that section directly.
- A different session id would have produced a different (and worse) response — no memory of what "them" referred to.

---

## 2. Out-of-scope refusal

**Session:** `demo-scope-…`. The scope guard short-circuits before any retrieval cost.

```bash
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo-scope","message":"What'\''s the weather in Tokyo today?"}'
```

**Response**

```json
{
  "session_id": "demo-scope",
  "answer": "I can only help with HR and employment policy questions. Could you rephrase your question to focus on workplace policies, or ask about something like leave, expenses, conduct, or benefits?",
  "citations": [],
  "in_scope": false
}
```

**What happened:**
- Rewriter ran (cheap), produced a standalone version of the query.
- Scope guard returned `false` → orchestrator routed to the `refusal` node.
- Retriever and answerer were skipped entirely. No Weaviate or Cohere calls.
- The refused turn still flows through `persist_turn`, so the next message in this session has correct memory continuity.

---

## 3. Cross-document grounding

**Session:** `demo-cross-…`. The retriever finds relevant chunks across multiple policy documents and the answerer synthesises a single answer with citations from each.

```bash
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"demo-cross","message":"Can I expense home office equipment while working remotely?"}'
```

**Response**

```json
{
  "session_id": "demo-cross",
  "answer": "Yes, full-time remote employees can expense home office equipment using a one-time home office stipend of $1,000 within the first 90 days of employment. This stipend can be used for purchasing a desk, chair, monitor, and other reasonable home office equipment. Hybrid employees working remotely at least 3 days per week are entitled to a $500 stipend under the same terms [Expense and Reimbursement Policy §4].",
  "citations": [
    {
      "source": "02_expenses_policy.md",
      "doc_title": "Expense and Reimbursement Policy",
      "header_path": "4. Home office",
      "section_number": "4"
    },
    {
      "source": "03_remote_work_policy.md",
      "doc_title": "Remote Work Policy",
      "header_path": "6. Equipment and security",
      "section_number": "6"
    },
    {
      "source": "02_expenses_policy.md",
      "doc_title": "Expense and Reimbursement Policy",
      "header_path": "10. Related policies",
      "section_number": "10"
    }
  ],
  "in_scope": true
}
```

(Trimmed to top 3 citations; the response includes 5 across 3 source documents.)

**What happened:**
- Hybrid search surfaced chunks from `02_expenses_policy.md` (§4 "Home office") and `03_remote_work_policy.md` (§6 "Equipment and security") — both highly relevant.
- Cohere reranker promoted the most pertinent chunks to the top.
- Answerer pulled the dollar amounts and timing constraints from the expenses policy and produced a single coherent answer that cites the primary source. The structured citation list contains *all* the chunks the retriever surfaced, including from related-policy cross-references.

---

## Reproducing these

The stack must be running and the corpus indexed:

```bash
make up
docker compose exec api python -m app.ingest /app/data
```

Then either run the `curl` commands above, or open the Streamlit UI at <http://localhost:8501> and chat in the browser. Outputs will vary slightly run-to-run because of LLM non-determinism, but the document grounding (cited sections) is stable as long as the corpus is unchanged.
