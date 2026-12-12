"""Break-pass 2026-12-12: probes P1-P4 from the push loop.

P1 numeric value vs text domain silently passed value_check.
P2 scalar IN produced `IN 'funded'` — invalid SQL.
P3 (!= phantom) was already flagged correctly — kept as a guard.
P4 malformed intent (no status) crashed run_intent with KeyError.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))

from nl_to_sql.ask import run_intent  # noqa: E402
from nl_to_sql.compiler import compile_intent  # noqa: E402
from nl_to_sql.value_check import check_intent  # noqa: E402

BASE = {"status": "answerable", "entity": "leads",
        "measure": {"kind": "count", "field": "leads.lead_id"}}


def test_p1_numeric_against_domain_is_flagged():
    _, _, flags = check_intent(dict(
        BASE, filters=[{"field": "leads.status", "op": "=", "value": 42}]))
    assert flags and flags[0]["value"] == 42


def test_p2_scalar_in_compiles_to_valid_sql():
    sql = compile_intent(dict(
        BASE, filters=[{"field": "leads.status", "op": "in",
                        "value": "funded"}]))
    assert "IN ('funded')" in sql


def test_p2_normalise_coerces_scalar_in():
    from run_intent_parser import normalise
    it = normalise({"filters": [{"field": "leads.status", "op": "in",
                                 "value": "funded"}]})
    assert it["filters"][0]["value"] == ["funded"]


def test_p4_malformed_intent_refuses_cleanly(tmp_path):
    out = run_intent({"entity": "leads",
                      "measure": {"kind": "count", "field": "leads.lead_id"}},
                     audit_path=tmp_path / "a.db")
    assert out["status"] == "unanswerable"
    assert "malformed" in out["reason"]
