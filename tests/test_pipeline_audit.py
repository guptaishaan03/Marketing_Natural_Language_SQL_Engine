"""Audit log: every pipeline run — answered or refused — leaves one row."""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import nl_to_sql.llm as llm  # noqa: E402
import nl_to_sql.pipeline as pipeline  # noqa: E402
from nl_to_sql.audit import log_run  # noqa: E402

DB = ROOT / "data" / "affiliati.db"


def _rows(db):
    conn = sqlite3.connect(str(db))
    out = conn.execute("SELECT question_hash, question, sql, stage, success, row_count, error"
                       " FROM pipeline_runs ORDER BY id").fetchall()
    conn.close()
    return out


def test_audit_appends_and_never_stores_question_by_default(tmp_path):
    audit = tmp_path / "audit.db"
    log_run(question="How many leads?", sql="SELECT 1", stage="executed", success=True,
            row_count=3, audit_path=audit)
    log_run(question="How many leads?", sql=None, stage="input_validated", success=False,
            error="no schema term", audit_path=audit)
    rows = _rows(audit)
    assert len(rows) == 2
    assert rows[0][1] is None and rows[0][3] == "executed" and rows[0][4] == 1
    assert rows[1][4] == 0 and rows[1][6] == "no schema term"
    assert rows[0][0] == rows[1][0]  # same question, same hash


def test_pipeline_run_is_audited(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "LLM_ENABLED", False)  # demo fallback: deterministic, no LM Studio
    monkeypatch.setattr(pipeline, "log_run",
                        lambda **kw: log_run(**kw, audit_path=tmp_path / "audit.db"))
    r = pipeline.run_pipeline("How many active affiliates do we have?", db_path=DB)
    assert r.success is True
    rows = _rows(tmp_path / "audit.db")
    assert len(rows) == 1 and rows[0][4] == 1 and rows[0][3] == "executed" and rows[0][2]
