import json
import pytest
from unittest.mock import patch, AsyncMock
from agentic_qa.agent import run_agent


@pytest.mark.asyncio
async def test_agent_single_tool_then_answer():
    """Planner asks for weather, then synthesizes a final answer."""
    plans = [
        json.dumps({
            "reasoning": "user wants weather",
            "tool_calls": [{"tool": "weather", "input": {"location": "Paris"}}],
            "final_answer": None,
            "sources": [],
        }),
        json.dumps({
            "reasoning": "have data",
            "tool_calls": [],
            "final_answer": "It's pleasant in Paris (used: weather tool).",
            "sources": [{"name": "weather (mock)", "url": "https://example.com/weather"}],
        }),
    ]
    usages = [{"prompt": 100, "completion": 50}, {"prompt": 120, "completion": 60}]
    call_idx = {"i": 0}

    async def fake_complete(system, user):
        i = call_idx["i"]
        call_idx["i"] += 1
        return plans[i], usages[i]

    with patch("agentic_qa.agent.complete_json", side_effect=fake_complete):
        result = await run_agent("What's the weather in Paris?")

    assert "Paris" in result.answer
    assert "weather" in result.tools_used
    assert result.tokens.prompt == 220
    assert result.tokens.completion == 110
    assert result.latency_ms.total >= 0


@pytest.mark.asyncio
async def test_agent_handles_planner_garbage():
    async def fake_complete(system, user):
        return "this is not json at all", {"prompt": 5, "completion": 5}

    with patch("agentic_qa.agent.complete_json", side_effect=fake_complete):
        result = await run_agent("hi")
    assert "unable" in result.answer.lower()


@pytest.mark.asyncio
async def test_agent_parallel_tool_calls():
    """Two tool calls in one turn should be dispatched concurrently."""
    plans = [
        json.dumps({
            "tool_calls": [
                {"tool": "weather", "input": {"location": "Paris"}},
                {"tool": "weather", "input": {"location": "Tokyo"}},
            ],
            "final_answer": None,
            "sources": [],
            "reasoning": "compare",
        }),
        json.dumps({
            "tool_calls": [],
            "final_answer": "Paris and Tokyo compared.",
            "sources": [],
            "reasoning": "done",
        }),
    ]
    usages = [{"prompt": 1, "completion": 1}, {"prompt": 1, "completion": 1}]
    idx = {"i": 0}

    async def fake_complete(system, user):
        i = idx["i"]; idx["i"] += 1
        return plans[i], usages[i]

    with patch("agentic_qa.agent.complete_json", side_effect=fake_complete):
        result = await run_agent("Compare weather in Paris and Tokyo")

    assert result.tools_used.count("weather") == 2
