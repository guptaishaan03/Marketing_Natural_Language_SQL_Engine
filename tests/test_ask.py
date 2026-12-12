"""The ask CLI's deterministic half: status-aware end-to-end behaviour."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nl_to_sql.ask import run_intent

BASE = {"entity": "leads", "dimensions": [], "filters": [],
        "ambiguities": []}


def test_answerable_executes():
    it = dict(BASE, status="answerable",
              measure={"kind": "count", "field": "leads.lead_id"})
    res = run_intent(it)
    assert res["status"] == "answerable" and res["rows"][0][0] == 2000


def test_ambiguous_clarifies_instead_of_guessing():
    it = dict(BASE, status="ambiguous",
              measure={"kind": "count", "field": "leads.lead_id"},
              ambiguities=[{"term": "best",
                            "readings": ["most leads", "most revenue"]}])
    res = run_intent(it)
    assert "sql" not in res and res["readings"]


def test_unanswerable_refuses_with_reason():
    it = dict(BASE, status="unanswerable", measure={"kind": "count",
              "field": "leads.lead_id"},
              unanswerable_reason="no salary data in schema")
    res = run_intent(it)
    assert "sql" not in res and "salary" in res["reason"]


def test_ungrounded_value_is_flagged_not_hidden():
    it = dict(BASE, status="answerable",
              measure={"kind": "count", "field": "leads.lead_id"},
              filters=[{"field": "clicks.traffic_source", "op": "=",
                        "value": "social_media"}])
    res = run_intent(it)
    assert res["flags"], "phantom value must surface as a flag"


def test_every_run_leaves_an_audit_row(tmp_path):
    import sqlite3
    audit = tmp_path / "audit.db"
    it = dict(BASE, status="answerable",
              measure={"kind": "count", "field": "leads.lead_id"})
    run_intent(it, question="how many leads?", audit_path=audit)
    it2 = dict(BASE, status="unanswerable",
               measure={"kind": "count", "field": "leads.lead_id"},
               unanswerable_reason="nope")
    run_intent(it2, question="salary?", audit_path=audit)
    rows = sqlite3.connect(audit).execute(
        "SELECT stage, success, row_count FROM pipeline_runs ORDER BY id"
    ).fetchall()
    assert rows[0][0] == "answered" and rows[0][2] == 1  # row_count = result rows
    assert rows[1][0] == "refused"


def test_uncompilable_intent_refuses_cleanly(tmp_path):
    audit = tmp_path / "a.db"
    it = dict(BASE, status="answerable", entity="users",
              measure={"kind": "list", "field": "users.password"})
    out = run_intent(it, question="names and passwords?", audit_path=audit)
    assert out["status"] == "unanswerable"
    assert "could not compile safely" in out["reason"]
    import sqlite3
    rows = sqlite3.connect(audit).execute(
        "SELECT stage, success FROM pipeline_runs").fetchall()
    assert rows == [("failed", 0)]  # exactly one audit row, marked failed
