#!/usr/bin/env bash
set -euo pipefail
if [ ! -f .env ]; then cp .env.example .env; fi
python -m venv .venv 2>/dev/null || true
source .venv/bin/activate
pip install -q -r requirements.txt
pip install -q -e .
uvicorn agentic_qa.main:app --reload --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}"
