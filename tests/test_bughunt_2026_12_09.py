"""Bug-hunt regressions, 2026-12-09 second pass.

Bug 1 (silent wrong answer): the compiler's view shortcut dropped any
filter the view cannot express and ignored ascending order. The guard
now only takes the shortcut when the intent is exactly what the view
precomputes; everything else compiles from base tables.
Bug 2: value_check skipped IN-list values entirely — a phantom value
inside an IN list passed unchecked.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nl_to_sql.compiler import compile_intent
from nl_to_sql.value_check import check_intent

VIEW_INTENT = {"status": "answerable", "entity": "affiliates",
               "measure": {"kind": "count", "field": "leads.lead_id",
                           "metric_ref": "funded_leads"},
               "dimensions": [{"field": "affiliates.name"}],
               "preferred_source": "v_affiliate_performance", "limit": 5}


def test_view_shortcut_never_drops_a_filter():
    it = dict(VIEW_INTENT,
              filters=[{"field": "campaigns.vertical", "op": "=",
                        "value": "fintech"}],
              order_by=[{"by": "measure", "direction": "desc"}])
    sql = compile_intent(it)
    assert "fintech" in sql, f"filter silently dropped: {sql}"


def test_view_shortcut_respects_ascending_order():
    it = dict(VIEW_INTENT,
              filters=[{"field": "leads.status", "op": "=",
                        "value": "funded"}],
              order_by=[{"by": "measure", "direction": "asc"}])
    sql = compile_intent(it)
    assert "ASC" in sql, f"ascending order ignored: {sql}"


def test_view_shortcut_still_used_for_exact_match():
    it = dict(VIEW_INTENT,
              filters=[{"field": "leads.status", "op": "=",
                        "value": "funded"}],
              order_by=[{"by": "measure", "direction": "desc"}])
    sql = compile_intent(it)
    assert "v_affiliate_performance" in sql


def test_value_check_in_list_flags_phantom():
    it = {"status": "answerable", "entity": "leads",
          "measure": {"kind": "count", "field": "leads.lead_id"},
          "filters": [{"field": "leads.status", "op": "IN",
                       "value": ["funded", "banana"]}]}
    _, repairs, flags = check_intent(it)
    assert any(f["value"] == "banana" for f in flags)


def test_value_check_in_list_snaps_variants():
    it = {"status": "answerable", "entity": "leads",
          "measure": {"kind": "count", "field": "leads.lead_id"},
          "filters": [{"field": "leads.status", "op": "IN",
                       "value": ["Funded", "APPROVED"]}]}
    out, repairs, flags = check_intent(it)
    assert out["filters"][0]["value"] == ["funded", "approved"]
    assert len(repairs) == 2 and not flags


def test_view_hint_without_metric_ref_never_uses_view():
    # Bug found on holdout_v4 M04 (2026-12-09): a preferred_source HINT
    # plus a plain measure (no metric_ref) hijacked compilation into
    # the view with a None column. The hint is honoured only when the
    # measure actually names a view metric.
    it = {"status": "answerable", "entity": "affiliates",
          "measure": {"kind": "sum", "field": "commissions.amount",
                      "ranking_only": True},
          "dimensions": [{"field": "affiliates.name"}],
          "filters": [],
          "preferred_source": "v_affiliate_performance",
          "order_by": [{"by": "measure", "direction": "desc"}], "limit": 1}
    sql = compile_intent(it)
    assert "v_affiliate_performance" not in sql and "None" not in sql
    assert sql.startswith("SELECT a.name FROM")
