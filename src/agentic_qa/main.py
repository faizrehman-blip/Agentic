"""FastAPI HTTP service."""
from __future__ import annotations
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from .schemas import AskRequest, AnswerResponse
from .agent import run_agent, run_agent_streaming
from .tools.base import registry
from .logging_setup import configure_logging, logger
from .config import settings

configure_logging()
app = FastAPI(title="Agentic QA", version="0.1.0")


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "tools": [t.name for t in registry.all()]}


@app.get("/tools")
async def list_tools() -> dict:
    return {"tools": registry.schemas()}


@app.post("/ask", response_model=AnswerResponse)
async def ask(req: AskRequest) -> AnswerResponse:
    if not settings.anthropic_api_key:
        raise HTTPException(500, "ANTHROPIC_API_KEY is not configured")
    logger.info("ask_request", query=req.query, stream=req.stream)
    return await run_agent(req.query)


@app.post("/ask/stream")
async def ask_stream(req: AskRequest) -> StreamingResponse:
    if not settings.anthropic_api_key:
        raise HTTPException(500, "ANTHROPIC_API_KEY is not configured")
    return StreamingResponse(
        run_agent_streaming(req.query),
        media_type="text/event-stream",
    )
