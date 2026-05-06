import pytest
from pydantic import ValidationError
from agentic_qa.schemas import (
    AnswerResponse, LatencyBreakdown, TokenUsage, Source,
    PlannerDecision, ToolCall, WebSearchInput, WeatherInput,
)


def test_answer_response_round_trip():
    r = AnswerResponse(
        answer="hi",
        sources=[Source(name="DDG", url="https://duckduckgo.com")],
        latency_ms=LatencyBreakdown(total=10, by_step={"plan_0": 5}),
        tokens=TokenUsage(prompt=1, completion=2),
        tools_used=["web_search"],
    )
    d = r.model_dump()
    assert d["answer"] == "hi"
    assert d["latency_ms"]["total"] == 10
    assert d["tokens"]["prompt"] == 1


def test_planner_decision_caps_tool_calls():
    d = PlannerDecision(
        tool_calls=[ToolCall(tool="x", input={})] * 10,
    )
    assert len(d.tool_calls) == 5


def test_web_search_input_rejects_empty():
    with pytest.raises(ValidationError):
        WebSearchInput(query="")


def test_weather_input_units():
    w = WeatherInput(location="Paris", units="imperial")
    assert w.units == "imperial"
    with pytest.raises(ValidationError):
        WeatherInput(location="Paris", units="kelvin")
