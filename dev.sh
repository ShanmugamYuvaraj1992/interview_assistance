#!/usr/bin/env bash
# Start backend + frontend in one terminal. Ctrl+C stops both.
cd "$(dirname "$0")"
source .venv/bin/activate 2>/dev/null || true
exec python run_dev.py
