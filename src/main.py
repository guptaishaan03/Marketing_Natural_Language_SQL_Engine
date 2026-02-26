"""
FastAPI app for NL-to-SQL conversational analytics.
"""
import json
import logging
import sys
import time
from pathlib import Path

# Ensure src/ is on path for nl_to_sql imports
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Load .env if present
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from nl_to_sql.pipeline import run_pipeline

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "affiliati.db"
FEEDBACK_FILE = ROOT / "data" / "feedback.jsonl"
LOG = logging.getLogger("nl2sql")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

app = FastAPI(
    title="Affiliati NL-to-SQL",
    description="Turn plain-English questions into SQL insights",
    version="0.1.0",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"])


class QueryRequest(BaseModel):
    question: str


class FeedbackRequest(BaseModel):
    question: str
    sql: str | None
    positive: bool


class QueryResponse(BaseModel):
    question: str
    sql: str | None
    results: list[dict]
    columns: list[str] | None
    error: str | None
    row_count: int
    success: bool


@app.get("/")
def root():
    return {"status": "ok", "message": "POST /query with {\"question\": \"...\"}"}


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest):
    """
    Full pipeline: validate input → generate SQL → guardrails → execute.
    Graceful fallbacks at each stage. Never raises; returns error in response.
    """
    start = time.perf_counter()
    try:
        result = run_pipeline(req.question or "", db_path=DB_PATH)
        elapsed = round((time.perf_counter() - start) * 1000)
        LOG.info(
            "query|question=%r|success=%s|rows=%s|ms=%s|error=%s",
            (req.question or "")[:80],
            result.success,
            result.row_count,
            elapsed,
            result.error or "",
        )
        return QueryResponse(
            question=result.question,
            sql=result.sql,
            results=result.results,
            columns=result.columns,
            error=result.error,
            row_count=result.row_count,
            success=result.success,
        )
    except Exception as e:
        elapsed = round((time.perf_counter() - start) * 1000)
        LOG.exception("query|error=%s|ms=%s", str(e), elapsed)
        return QueryResponse(
            question=req.question or "",
            sql=None,
            results=[],
            columns=None,
            error=f"Unexpected error: {str(e)}",
            row_count=0,
            success=False,
        )


@app.post("/feedback")
def feedback(req: FeedbackRequest):
    """Store user feedback for prompt tuning."""
    try:
        FEEDBACK_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(FEEDBACK_FILE, "a") as f:
            f.write(json.dumps({
                "question": req.question,
                "sql": req.sql,
                "positive": req.positive,
            }) + "\n")
        return {"status": "ok"}
    except Exception as e:
        LOG.warning("feedback|error=%s", str(e))
        return {"status": "error", "message": str(e)}


@app.get("/prompt")
def get_prompt(question: str):
    """Debug: see the prompt that would be sent to the LLM."""
    from nl_to_sql.prompt import build_prompt
    return {"prompt": build_prompt(question or "How many leads?")}


@app.get("/health")
def health():
    return {"status": "ok", "db_exists": DB_PATH.exists()}
