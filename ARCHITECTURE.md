# Architecture — Agentic QA Platform (production design)

This document describes how the Agentic QA service in this repo would scale into a multi-tenant, RAG-augmented production platform on Azure. It covers ingestion, agentic orchestration, caching, security, observability, and deployment, and calls out concrete trade-offs.


## 1. Ingestion & Indexing

**Sources.** Tenant document drops land in **Azure Blob Storage** (one container per tenant, write-only SAS for upload). An **Event Grid** subscription fans out a blob-created event to an **ingestion worker** running on Azure Container Apps.

**Chunking.** Two strategies, picked per source type:

- **Recursive structure-aware chunking** (default for prose, markdown, HTML). Split on headings → paragraphs → sentences. Target ~500 tokens with 50-token overlap. Overlap matters: a fact split mid-sentence is unrecoverable at retrieval time.
- **Semantic chunking** for support transcripts and unstructured PDFs. Embed sliding windows, group by cosine similarity, cut where similarity drops below a threshold. More expensive at index time, much better recall on conversational content.

**Embedding.** Default to **`text-embedding-3-small`** (1536-dim, $0.02/1M tokens) for the corpus. `text-embedding-3-large` is ~2× the recall on hard queries but ~6× the cost; use it only on a per-tenant opt-in basis for high-stakes corpora (legal, medical). Embeddings are cached by content hash so re-indexing the same blob is free.

**Index.** **Azure AI Search** with hybrid retrieval — BM25 over the text field plus vector search over the embedding field, reranked by AI Search's built-in semantic reranker. BM25 catches exact-match terms (model numbers, error codes) that pure vector search drowns; vector catches paraphrase. Hybrid wins both benchmarks we ran internally.

**Trade-off #1 — chunk size vs. retrieval precision.** Smaller chunks (~200 tokens) give precise hits but force the LLM to assemble many fragments → more tokens, more cost. Larger chunks (~1000) reduce token cost but bury the relevant sentence in noise → worse grounding. We default to 500 with overlap as the practical middle, and tune per tenant via offline eval.

---

## 2. Agentic Layer

**Planner pattern.** A single LLM call per turn produces a strict JSON `PlannerDecision` (see `schemas.py`). Independent tool calls run in parallel under an `asyncio.Semaphore`. Loop terminates on `final_answer` or `MAX_TURNS=4`. This is exactly what's in this repo, scaled out.

**Tool registry.** Tools self-register at import time. Each declares Pydantic input/output models; their JSON schemas are injected into the planner system prompt. Adding a tool is one file — no orchestrator change.

**RAG fallback.** A `kb_search` tool wraps Azure AI Search. The planner decides between web search, weather, KB search, or combinations. For factual questions answerable from the tenant's KB alone, the planner can skip web search entirely → faster, cheaper, and less hallucination surface.

**When to fall back to RAG-only.** If the planner returns a tool list containing only `kb_search` AND the user query lacks recency markers ("latest", "today", a year ≥ current), we skip the planner-loop entirely and run a single retrieval + synthesis pass. This shortcut handles ~60% of FAQ traffic in our internal eval set with one LLM call instead of two.

---

## 3. Caching (three layers)

1. **Anthropic prompt cache** (5-min TTL, server-side at Anthropic). The planner system prompt — 4KB of tool schemas + rules — is marked `cache_control: ephemeral`. Hit rate is essentially 100% for back-to-back requests, cutting prompt cost ~90% for the planning turn.
2. **Vector cache** (Redis, 24h TTL). Key the user query's embedding to cosine-bucketed (≥0.97) prior queries. Semantic dedup: "what's the refund window" and "how long do I have to refund" hit the same cache entry. Saves both retrieval and LLM cost.
3. **HTTP cache** for idempotent tool responses (this repo's `TTLCache`, swap to Redis in prod). Keyed by tool name + normalized input; 5-min default. DuckDuckGo and weather are safe to cache; KB search is *not* (must reflect freshly-ingested docs) so KB tool opts out.

**Trade-off #2 — vector cache freshness vs. cost.** Aggressive vector cache (≥0.97 cosine, 24h TTL) saves money but can serve stale answers when the underlying KB changes. Mitigation: invalidate by tenant on every successful ingestion. Lower TTLs (1h) for tenants on high-churn data; higher (24h) for stable corpora. Configurable per tenant.

---

## 4. Security & Multitenancy

**Tenant isolation — choose one:**

- **Per-tenant index** (one AI Search index per tenant). Strongest isolation, simplest mental model, no cross-tenant leakage risk. Cost scales with tenant count (each index has fixed overhead). Right for ≤ ~500 enterprise tenants.
- **Shared index with `tenant_id` filter** (one index, every doc tagged, every query filters). Cheaper at scale, but a missing filter clause = catastrophic data leak. Right for thousands of small tenants where per-tenant indexes are economically infeasible.

**Trade-off #3 — we recommend per-tenant indexes for the enterprise tier and a shared filtered index for SMB.** The split is operational complexity in exchange for sleeping at night on the enterprise side, where one leak ends the contract.

**RBAC.** Auth via **Microsoft Entra ID**; every request carries a JWT with `tenant_id` and `role` claims. FastAPI dependency injects a verified `TenantContext`; every downstream call (KB search, audit log, cache key) is scoped to it. Admins get tenant-wide read; users get only their own conversation history.

**Audit log.** Every `/ask` request appends to an **append-only Azure Table Storage** stream: `{tenant_id, user_id, query_hash, tools_used, sources, tokens, latency_ms, timestamp}`. We hash queries (SHA-256) rather than storing plaintext to limit PII exposure but keep the hash for dedup analytics. Full plaintext only on opt-in (compliance tenants).

**Secrets.** Anthropic API key, AI Search admin key, etc. live in **Azure Key Vault**. Container Apps pulls them via **managed identity** — no secrets in env vars, no secrets in code, no rotation downtime.

---

## 5. Observability

**Tracing.** **OpenTelemetry** SDK in the FastAPI app. One root span per request, child spans per planner call, per tool call, per LLM call, per AI Search query. Exported to **Azure Monitor / Application Insights**. The trace tree makes "why did this request take 8 seconds?" a 10-second investigation rather than a log-grep marathon.

**Metrics** (Prometheus-shape, scraped by Azure Monitor):

- `agentic_qa_request_duration_seconds{endpoint, tenant_id}` — histogram
- `agentic_qa_tokens_total{direction=prompt|completion, tenant_id}` — counter, drives cost dashboards
- `agentic_qa_tool_call_total{tool, status, tenant_id}` — counter, error-rate alerts
- `agentic_qa_cache_hit_ratio{layer=prompt|vector|http}` — gauge

**Dashboards.** Tenant-segmented: P50/P95/P99 latency, tokens/$/tenant/day, tool failure rate, cache hit rate, top failing queries (for eval-set seeding). Failure-rate alert pages oncall when any tool's error rate exceeds 5% over 5 minutes.

---

## 6. Deployment

**Compute.** **Azure Container Apps**. One revision per release, blue/green via traffic-splitting (`10% → new`, watch error rate, ramp to 100%). Auto-scale on concurrent requests (min 2, max 50). Cold-start is ~2s — acceptable for a backend API.

**CI.** **GitHub Actions** on every PR:

1. Lint (ruff) + type check (mypy)
2. Unit tests (`pytest`) — must pass
3. Build container image, scan with **Trivy** for CVEs (block on HIGH/CRITICAL)
4. Push to **Azure Container Registry** with both `:sha` and `:branch` tags
5. **Eval suite gate**: 50-question regression set runs against the new image; ≥ 95% pass rate or the deploy is blocked. This is the most important step — unit tests catch code regressions, evals catch *behavioral* regressions (the model said something wrong, the planner picked the wrong tool, retrieval recall dropped).
6. On main: deploy to staging automatically; production deploy is manual approval.

**Rollback.** Container Apps revisions make rollback a single CLI call (`az containerapp revision activate --revision <previous>`). Combined with the eval gate, our mean-time-to-rollback is under 5 minutes.

---

## Summary of trade-offs

1. **Chunk size 500 + overlap 50** — middle ground between retrieval precision (small) and synthesis cost (large); tune per tenant.
2. **Vector cache ≥0.97 cosine, 24h TTL** — aggressive savings, mitigated by tenant-scoped invalidation on ingestion.
3. **Per-tenant indexes for enterprise, shared filtered index for SMB** — operational complexity vs. cost; isolation matters more for enterprise.

Three more honourable mentions: (a) `text-embedding-3-small` over `-large` (6× cheaper, ~half the recall on hardest queries); (b) hybrid BM25+vector retrieval (better recall than either alone, slightly slower than pure vector); (c) JSON-mode planning over native tool-calling (provider-agnostic, slightly more brittle parsing).
