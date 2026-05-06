"""Pydantic schemas for tool I/O and the final response contract."""
from __future__ import annotations
from typing import Any, Literal
from pydantic import BaseModel, Field, HttpUrl, field_validator


# ---------- Final response contract (matches assessment spec) ----------

class Source(BaseModel):
    name: str
    url: str  # str rather than HttpUrl to allow local/synthetic sources

class TokenUsage(BaseModel):
    prompt: int = 0
    completion: int = 0

class LatencyBreakdown(BaseModel):
    total: int = 0
    by_step: dict[str, int] = Field(default_factory=dict)

class AnswerResponse(BaseModel):
    answer: str
    sources: list[Source] = Field(default_factory=list)
    latency_ms: LatencyBreakdown
    tokens: TokenUsage
    tools_used: list[str] = Field(default_factory=list)  # extra: which tools fired


# ---------- Tool input schemas ----------

class WebSearchInput(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)

class WeatherInput(BaseModel):
    location: str = Field(..., min_length=1, max_length=100)
    units: Literal["metric", "imperial"] = "metric"


# ---------- Tool output schemas ----------

class WebSearchResult(BaseModel):
    title: str
    snippet: str
    url: str

class WebSearchOutput(BaseModel):
    query: str
    results: list[WebSearchResult]
    abstract: str = ""
    abstract_source: str = ""
    abstract_url: str = ""

class WeatherOutput(BaseModel):
    location: str
    temperature: float
    units: str
    condition: str
    humidity: int
    wind_kph: float


# ---------- Planner contract ----------

class ToolCall(BaseModel):
    """Single tool invocation requested by the planner."""
    tool: str
    input: dict[str, Any]

class PlannerDecision(BaseModel):
    """The LLM planner returns this JSON object on each turn."""
    reasoning: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    final_answer: str | None = None  # set when planner is done
    sources: list[Source] = Field(default_factory=list)

    @field_validator("tool_calls")
    @classmethod
    def cap_tool_calls(cls, v: list[ToolCall]) -> list[ToolCall]:
        # Prevent the LLM from spamming dozens of calls in one turn.
        return v[:5]


# ---------- API request ----------

class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    stream: bool = False
