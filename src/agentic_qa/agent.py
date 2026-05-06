"""Core agent: planner loop + tool dispatcher."""
from __future__ import annotations
import asyncio
import json
import time
from typing import AsyncIterator
from .schemas import (
    AnswerResponse, LatencyBreakdown, TokenUsage, Source,
    PlannerDecision, ToolCall,
)
from .tools.base import registry
from .llm import complete_json, stream_text, extract_json
from .concurrency import tool_semaphore
from .logging_setup import logger
from .config import settings


MAX_TURNS = 4


def _build_system_prompt() -> str:
    schemas = registry.schemas()
    tool_block = json.dumps(schemas, indent=2)
    return f"""You are a careful agentic QA assistant. You answer user questions by selecting and calling tools, then synthesizing a grounded, cited answer.

You have access to these tools:
{tool_block}

On every turn you MUST respond with a single JSON object matching this schema:
{{
  "reasoning": "brief explanation of your plan",
  "tool_calls": [{{"tool": "<tool_name>", "input": {{...}}}}],
  "final_answer": null,
  "sources": []
}}

Rules:
1. If you need information, populate "tool_calls" and leave "final_answer" null.
2. You may request up to 5 tool calls per turn; independent calls run in parallel.
3. Once you have enough information, set "final_answer" to a concise grounded answer that cites which tools you used, and populate "sources" with {{"name", "url"}} entries from tool outputs.
4. If a tool returns no results, do not retry it with the same input — try a different tool or answer with what you have.
5. Respond with ONLY the JSON object, no prose, no markdown fences.
6. NEVER fabricate URLs. Only cite URLs that appeared in tool outputs."""


def _build_user_message(query: str, history: list[dict]) -> str:
    if not history:
        return f"User question: {query}\n\nProduce your first planning JSON."
    transcript = "\n\n".join(
        f"[Turn {i+1}] tool={h['tool']} input={json.dumps(h['input'])}\nresult={json.dumps(h['result'])[:1500]}"
        for i, h in enumerate(history)
    )
    return f"""User question: {query}

Tool results so far:
{transcript}

Decide the next step. Either request more tool_calls, or provide your final_answer with sources."""


async def _run_one_tool(call: ToolCall) -> dict:
    """Execute a single tool call under the global semaphore."""
    tool = registry.get(call.tool)
    if tool is None:
        return {"error": f"unknown tool '{call.tool}'"}
    async with tool_semaphore:
        try:
            t0 = time.perf_counter()
            result = await tool.run(call.input)
            elapsed = int((time.perf_counter() - t0) * 1000)
            logger.info("tool_ok", tool=call.tool, elapsed_ms=elapsed)
            return result.model_dump()
        except Exception as e:
            logger.error("tool_error", tool=call.tool, error=str(e))
            return {"error": str(e)}


async def run_agent(query: str) -> AnswerResponse:
    """Full non-streaming agent loop."""
    t_total = time.perf_counter()
    by_step: dict[str, int] = {}
    tokens = TokenUsage()
    tools_used: list[str] = []
    sources: list[Source] = []
    history: list[dict] = []
    system = _build_system_prompt()
    final_text = ""

    for turn in range(MAX_TURNS):
        # ---- Plan ----
        t0 = time.perf_counter()
        user_msg = _build_user_message(query, history)
        try:
            raw, usage = await complete_json(system, user_msg)
            decision = PlannerDecision.model_validate(extract_json(raw))
        except Exception as e:
            logger.error("planner_failed", turn=turn, error=str(e))
            final_text = f"I was unable to produce a valid plan: {e}"
            break
        by_step[f"plan_{turn}"] = int((time.perf_counter() - t0) * 1000)
        tokens.prompt += usage["prompt"]
        tokens.completion += usage["completion"]

        # ---- Done? ----
        if decision.final_answer:
            final_text = decision.final_answer
            sources = decision.sources
            break

        if not decision.tool_calls:
            final_text = "I could not determine which tools to use to answer."
            break

        # ---- Execute tools in parallel ----
        t0 = time.perf_counter()
        results = await asyncio.gather(
            *[_run_one_tool(c) for c in decision.tool_calls], return_exceptions=False
        )
        by_step[f"tools_{turn}"] = int((time.perf_counter() - t0) * 1000)

        for call, res in zip(decision.tool_calls, results):
            tools_used.append(call.tool)
            history.append({"tool": call.tool, "input": call.input, "result": res})

    else:
        # for/else: ran out of turns
        final_text = final_text or "I was unable to converge on an answer within the allowed turns."

    total_ms = int((time.perf_counter() - t_total) * 1000)
    return AnswerResponse(
        answer=final_text,
        sources=sources,
        latency_ms=LatencyBreakdown(total=total_ms, by_step=by_step),
        tokens=tokens,
        tools_used=tools_used,
    )


async def run_agent_streaming(query: str) -> AsyncIterator[str]:
    """Stream the final-synthesis stage as SSE-friendly text chunks.

    Tool-calling phase happens non-streamed (we need parsed JSON), then we
    stream a final natural-language synthesis pass.
    """
    full = await run_agent(query)
    # Yield a metadata frame first
    meta = {
        "tools_used": full.tools_used,
        "sources": [s.model_dump() for s in full.sources],
        "latency_ms": full.latency_ms.model_dump(),
        "tokens": full.tokens.model_dump(),
    }
    yield f"data: {json.dumps({'type': 'meta', 'data': meta})}\n\n"
    # Then stream the answer character-batched (we already have it; chunk for UX)
    answer = full.answer
    chunk_size = 32
    for i in range(0, len(answer), chunk_size):
        yield f"data: {json.dumps({'type': 'token', 'data': answer[i:i+chunk_size]})}\n\n"
        await asyncio.sleep(0.01)
    yield "data: [DONE]\n\n"
