"""CLI entry point: `python -m agentic_qa.cli "your question"`."""
from __future__ import annotations
import asyncio
import json
import sys
from .agent import run_agent
from .logging_setup import configure_logging


async def _main(query: str) -> None:
    configure_logging()
    result = await run_agent(query)
    print(json.dumps(result.model_dump(), indent=2))


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python -m agentic_qa.cli \"your question\"", file=sys.stderr)
        sys.exit(2)
    asyncio.run(_main(" ".join(sys.argv[1:])))


if __name__ == "__main__":
    main()
