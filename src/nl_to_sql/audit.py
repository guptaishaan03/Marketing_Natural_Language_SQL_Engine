"""Append-only audit log for pipeline runs.

Bretton's rule, applied to a data tool: the record is the product. Every run —
answered, refused, or failed — leaves one immutable row: the question's hash
(never the raw question by default), the SQL the system produced, which stage
it reached, and the outcome. No update or delete API exists on purpose; when
someone asks "what did the system do on Tuesday?", this table is the answer.

Logging failures never block a response (same contract as the AML agent's
audit log): the caller wraps log_run in try/except.
"""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_AUDIT_PATH = ROOT / "data" / "audit.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS pipeline_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    question_hash TEXT NOT NULL,
    question TEXT,
    sql TEXT,
    stage TEXT NOT NULL,
    success INTEGER NOT NULL,
    row_count INTEGER,
    error TEXT
)
"""


def log_run(*, question: str, sql: str | None, stage: str, success: bool,
            row_count: int = 0, error: str | None = None,
            keep_question: bool = False,
            audit_path: Path | str = DEFAULT_AUDIT_PATH) -> None:
    audit_path = Path(audit_path)
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(audit_path))
    try:
        conn.execute(_SCHEMA)
        conn.execute(
            "INSERT INTO pipeline_runs (ts, question_hash, question, sql, stage, success, row_count, error)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc).isoformat(),
             hashlib.sha256(question.encode()).hexdigest(),
             question if keep_question else None,
             sql, stage, int(success), row_count, error))
        conn.commit()
    finally:
        conn.close()
