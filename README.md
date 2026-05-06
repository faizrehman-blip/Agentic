# Agentic QA Service

A production-minded Python service that answers user questions by **planning, calling live tools, and synthesizing a grounded, cited answer**. Built for the AI Engineer take-home assessment.

## What it does

```
User query
   ↓
LLM Planner (Claude)  →  decides which tool(s) to call
   ↓
Tool Registry         →  parallel dispatch under semaphore
   ├── web_search     →  DuckDuckGo Instant Answer API
   └── weather        →  Mock weather data (deterministic)
   ↓
LLM Synthesizer       →  grounds answer + cites sources
   ↓
Strict JSON response  →  matches assessment schema exactly
```

## Quick start

```bash
cp .env.example .env
# Put your real key into ANTHROPIC_API_KEY
chmod +x run.sh && ./run.sh
```

Then:

```bash
curl -X POST http://localhost:8000/ask \
  -H 'Content-Type: application/json' \
  -d '{"query":"What is the weather in Lahore and who founded DuckDuckGo?"}'
```

Or via CLI:

```bash
python -m agentic_qa.cli "What is the weather in Tokyo?"
```

Or via Docker:

```bash
docker compose up --build
```

## Response shape

Matches the assessment specification exactly:

```json
{
  "answer": "string",
  "sources": [{"name": "string", "url": "string"}],
  "latency_ms": {"total": 123, "by_step": {"plan_0": 45, "tools_0": 60, "plan_1": 18}},
  "tokens": {"prompt": 0, "completion": 0},
  "tools_used": ["weather", "web_search"]
}
```

## Endpoints

| Method | Path           | Purpose                                  |
|-------:|----------------|------------------------------------------|
| GET    | `/health`      | liveness + registered tools              |
| GET    | `/tools`       | JSON Schema for every tool's I/O         |
| POST   | `/ask`         | run agent, return final structured JSON  |
| POST   | `/ask/stream`  | SSE stream of the final answer           |

## Tests

```bash
pytest
```

Tests cover schema validation, the TTL cache, the policy layer, both tools (with HTTP mocked via `respx`), the agent loop (with the LLM mocked), and the FastAPI endpoints.

## Design decisions & trade-offs

**Why a hand-written agent loop instead of LangChain.** The assessment explicitly says we may use LangChain or Semantic Kernel but must show our own loop. A 150-line custom loop is easier to read, easier to test, and exposes exactly which decisions are ours versus the framework's. For a take-home, transparency beats abstraction.

**Why JSON-mode planning over native tool-calling.** Anthropic's tool-use API is excellent, but JSON-mode planning makes the agent provider-agnostic — swapping in OpenAI or a local model only changes `llm.py`. The planner contract (`PlannerDecision`) is enforced by Pydantic, so a malformed LLM response fails loudly rather than producing a malformed tool call.

**Parallelism.** Tool calls within a single turn run via `asyncio.gather` under a global `Semaphore` (default 4). The planner can request up to 5 calls per turn (capped in `PlannerDecision`), so a comparison query like "weather in Paris vs Tokyo" issues both in parallel.

**Caching.** A simple in-memory `TTLCache` keyed by tool name + normalized input. DuckDuckGo's API is idempotent and rate-limited, so a 5-minute TTL drastically reduces redundant work during testing and demos. For production, swap in Redis (drop-in interface).

**Retries & timeouts.** `tenacity` with exponential backoff for transient HTTP failures (3 attempts, 0.5–4s). Timeouts come from `settings.http_timeout` so they're tunable without code changes.

**Policy layer.** `policy.check_url()` enforces the configured allow/blocklist on every outbound call. Tools call it before issuing the request, so a misconfigured tool can't bypass it.

**Observability.** `structlog` emits one JSON event per: planner call, tool call, tool error, cache hit, policy block. In production you'd ship these to OpenTelemetry / Datadog; for the assessment, stdout JSON is sufficient and grep-friendly.

**Schema-first design.** Every tool declares Pydantic input and output models. `Tool.schema()` generates JSON Schema dynamically and feeds it into the planner system prompt — the LLM sees the same contract the code enforces. Adding a new tool is one file.

## What I'd improve with more time

- **True streaming planner.** Right now `/ask/stream` streams the *final* answer; a production version would stream tool-call decisions and partial results too.
- **Persistent cache.** Replace `TTLCache` with Redis so cache survives restarts and is shared across replicas.
- **Conversation memory.** The agent is stateless per request; for multi-turn chat you'd persist `history` keyed by session.
- **Eval harness.** A small offline eval set with ground-truth tool sequences and answers, run in CI as a quality gate. This is the single biggest production lever — tests catch regressions in code, evals catch regressions in *behavior*.
- **Token budget guardrails.** Hard cap on cumulative prompt+completion tokens per request, with early termination.
- **Tracing.** OpenTelemetry spans per turn and per tool call, exported to Tempo/Jaeger.
- **Per-tenant rate limiting.** Token bucket per `tenant_id` header.
- **More tools.** Currency conversion, calculator, internal vector search over a tenant's documents (the RAG side of the architecture doc).

## Bonus features implemented

- JSON Schema validation on all tool I/O (Pydantic `model_validate` + auto-generated `model_json_schema`)
- Domain blocklist policy layer (configurable via env)
- Dockerfile + docker-compose one-liner (`docker compose up --build`)
- Concurrency limit via `asyncio.Semaphore`
- Streaming endpoint (`/ask/stream`)
- Retries with exponential backoff (`tenacity`)
- TTL cache for tool outputs
- Structured JSON logging (`structlog`)
- Both HTTP API and CLI entry points
