"""Bounded concurrency for tool execution."""
import asyncio
from .config import settings

tool_semaphore = asyncio.Semaphore(settings.tool_concurrency_limit)
