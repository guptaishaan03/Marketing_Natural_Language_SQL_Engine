"""IR v1.3 (distinct, ranking_only) + deterministic value grounding.

Each test is one measured failure from holdout_v3, fixed at the system
level: L13 COUNT(DISTINCT), L06 ranking measure shown as a column,
L05-class ungrounded filter values.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nl_to_sql.compiler import compile_intent
from nl_to_sql.value_check import check_intent

BASE = {"status": "answerable", "entity": "clicks", "dimensions": [],
        "filters": [], "ambiguities": []}


def test_count_distinct():
    it = dict(BASE, measure={"kind": "count", "field": "clicks.geo_country",
                             "distinct": True})
    assert "COUNT(DISTINCT" in compile_intent(it)


def test_count_plain_unchanged():
    it = dict(BASE, measure={"kind": "count", "field": "clicks.click_id"})
    sql = compile_intent(it)
    assert "COUNT(" in sql and "DISTINCT" not in sql


def test_ranking_only_hides_measure_column():
    it = dict(BASE, entity="leads",
              measure={"kind": "count", "field": "leads.lead_id",
                       "ranking_only": True},
              dimensions=[{"field": "affiliates.name"}],
              filters=[{"field": "leads.status", "op": "=", "value": "funded"}],
              order_by=[{"by": "measure", "direction": "desc"}], limit=1)
    sql = compile_intent(it)
    assert "AS result" not in sql
    assert "ORDER BY COUNT(" in sql and "LIMIT 1" in sql


def test_value_snap_repairs_case_and_underscores():
    it = dict(BASE, measure={"kind": "count", "field": "clicks.click_id"},
              filters=[{"field": "clicks.traffic_source", "op": "=",
                        "value": "Paid Media"}])
    out, repairs, flags = check_intent(it)
    assert out["filters"][0]["value"] == "paid_media"
    assert repairs and not flags


def test_value_ungrounded_is_flagged_not_passed():
    it = dict(BASE, measure={"kind": "count", "field": "clicks.click_id"},
              filters=[{"field": "clicks.traffic_source", "op": "=",
                        "value": "organic_social"}])
    out, repairs, flags = check_intent(it)
    assert flags and flags[0]["value"] == "organic_social"
    assert out["filters"][0]["value"] == "organic_social"  # untouched, flagged


def test_value_exact_match_is_quiet():
    it = dict(BASE, measure={"kind": "count", "field": "leads.lead_id"},
              filters=[{"field": "leads.status", "op": "=", "value": "funded"}])
    _, repairs, flags = check_intent(it)
    assert not repairs and not flags
