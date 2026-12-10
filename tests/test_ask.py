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
