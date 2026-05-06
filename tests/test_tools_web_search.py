import pytest
import respx
import httpx
from agentic_qa.tools.web_search import WebSearchTool, DDG_ENDPOINT
from agentic_qa.cache import tool_cache


@pytest.fixture(autouse=True)
def _clear_cache():
    tool_cache.clear()
    yield
    tool_cache.clear()


@pytest.mark.asyncio
@respx.mock
async def test_web_search_parses_results():
    respx.get(DDG_ENDPOINT).mock(return_value=httpx.Response(
        200,
        json={
            "AbstractText": "Python is a programming language.",
            "AbstractSource": "Wikipedia",
            "AbstractURL": "https://en.wikipedia.org/wiki/Python",
            "RelatedTopics": [
                {"Text": "Python (language) - high-level lang", "FirstURL": "https://duckduckgo.com/Python"},
            ],
        },
    ))
    t = WebSearchTool()
    out = await t.run({"query": "python language"})
    assert out.abstract.startswith("Python")
    assert len(out.results) >= 1


@pytest.mark.asyncio
@respx.mock
async def test_web_search_handles_failure_gracefully():
    respx.get(DDG_ENDPOINT).mock(return_value=httpx.Response(500))
    t = WebSearchTool()
    out = await t.run({"query": "anything"})
    assert out.results == []


@pytest.mark.asyncio
@respx.mock
async def test_web_search_caches():
    route = respx.get(DDG_ENDPOINT).mock(return_value=httpx.Response(
        200, json={"RelatedTopics": [], "AbstractText": "x"}
    ))
    t = WebSearchTool()
    await t.run({"query": "cache test"})
    await t.run({"query": "cache test"})
    assert route.call_count == 1  # second call hit cache
