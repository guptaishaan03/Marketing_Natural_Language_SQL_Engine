#!/bin/bash
# Run FastAPI from project root
cd "$(dirname "$0")/.."
uvicorn src.main:app --reload --host 127.0.0.1 --port 8000
