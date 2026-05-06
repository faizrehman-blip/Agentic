import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch
from agentic_qa.main import app
from agentic_qa.schemas import AnswerResponse, LatencyBreakdown, TokenUsage


client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "weather" in body["tools"]
    assert "web_search" in body["tools"]


def test_tools_endpoint():
    r = client.get("/tools")
    assert r.status_code == 200
    names = [t["name"] for t in r.json()["tools"]]
    assert set(names) == {"weather", "web_search"}


@pytest.mark.asyncio
async def test_ask_endpoint():
    fake = AnswerResponse(
        answer="ok",
        sources=[],
        latency_ms=LatencyBreakdown(total=1, by_step={}),
        tokens=TokenUsage(),
        tools_used=[],
    )
    with patch("agentic_qa.main.run_agent", return_value=fake):
        r = client.post("/ask", json={"query": "hi"})
    assert r.status_code == 200
    assert r.json()["answer"] == "ok"
