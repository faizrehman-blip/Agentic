"""DuckDuckGo Instant Answer web search tool."""
from __future__ import annotations
from typing import Any
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from .base import Tool, registry
from ..schemas import WebSearchInput, WebSearchOutput, WebSearchResult
from ..config import settings
from ..cache import tool_cache
from ..policy import check_url, PolicyError
from ..logging_setup import logger


DDG_ENDPOINT = "https://api.duckduckgo.com/"


class WebSearchTool(Tool):
    name = "web_search"
    description = (
        "Search the public web for factual information, news, definitions, or any "
        "topic the user is asking about. Use whenever the user wants information "
        "that requires up-to-date or general knowledge from the internet."
    )
    input_model = WebSearchInput
    output_model = WebSearchOutput

    @retry(
        stop=stop_after_attempt(settings.http_max_retries),
        wait=wait_exponential(multiplier=0.5, min=0.5, max=4.0),
        retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
        reraise=True,
    )
    async def _fetch(self, client: httpx.AsyncClient, query: str) -> dict[str, Any]:
        check_url(DDG_ENDPOINT)  # enforce policy on outbound endpoint
        resp = await client.get(
            DDG_ENDPOINT,
            params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"},
            timeout=settings.http_timeout,
        )
        resp.raise_for_status()
        return resp.json()

    async def run(self, payload: dict[str, Any]) -> WebSearchOutput:
        params = WebSearchInput.model_validate(payload)
        cache_key = f"websearch:{params.query.lower().strip()}"

        cached = tool_cache.get(cache_key)
        if cached is not None:
            logger.info("web_search_cache_hit", query=params.query)
            return WebSearchOutput.model_validate(cached)

        try:
            async with httpx.AsyncClient() as client:
                data = await self._fetch(client, params.query)
        except PolicyError as e:
            logger.warning("web_search_policy_block", error=str(e))
            return WebSearchOutput(query=params.query, results=[])
        except Exception as e:
            logger.error("web_search_failed", error=str(e), query=params.query)
            return WebSearchOutput(query=params.query, results=[])

        results: list[WebSearchResult] = []
        for topic in (data.get("RelatedTopics") or [])[:8]:
            # Some entries are category buckets {"Name":..., "Topics":[...]}
            if "Topics" in topic:
                for sub in topic["Topics"][:3]:
                    if sub.get("FirstURL") and sub.get("Text"):
                        results.append(WebSearchResult(
                            title=sub.get("Text", "").split(" - ")[0][:120],
                            snippet=sub.get("Text", "")[:400],
                            url=sub.get("FirstURL", ""),
                        ))
            elif topic.get("FirstURL") and topic.get("Text"):
                results.append(WebSearchResult(
                    title=topic.get("Text", "").split(" - ")[0][:120],
                    snippet=topic.get("Text", "")[:400],
                    url=topic.get("FirstURL", ""),
                ))

        out = WebSearchOutput(
            query=params.query,
            results=results[:5],
            abstract=data.get("AbstractText", "") or "",
            abstract_source=data.get("AbstractSource", "") or "",
            abstract_url=data.get("AbstractURL", "") or "",
        )
        tool_cache.set(cache_key, out.model_dump())
        logger.info("web_search_ok", query=params.query, n_results=len(out.results))
        return out


registry.register(WebSearchTool())
