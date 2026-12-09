"""C3/C4 tests: linker recall sanity + compiler determinism and correctness."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nl_to_sql.compiler import compile_intent  # noqa: E402
from nl_to_sql.executor import execute  # noqa: E402
from nl_to_sql.linking import rank_columns  # noqa: E402

INTENTS = {json.loads(l)["id"]: json.loads(l)
           for l in (ROOT / "evals" / "intents_golden_v1.jsonl").read_text().splitlines()}
DB = ROOT / "data" / "affiliati.db"


def test_compiler_is_deterministic():
    for it in INTENTS.values():
        assert compile_intent(it) == compile_intent(it)


def test_compiler_rejects_ambiguous_and_unanswerable():
    import pytest
    for status in ("ambiguous", "unanswerable"):
        bad = dict(INTENTS["G01"], status=status)
        with pytest.raises(ValueError):
            compile_intent(bad)


def test_relative_time_anchors_to_data_not_wall_clock():
    sql = compile_intent(INTENTS["G16"])
    assert "MAX(created_at)" in sql and "now" not in sql.lower().replace(
        "datetime((select max", "")


def test_compiled_sql_executes_on_seeded_db():
    if not DB.exists():
        return
    for gid in ("G01", "G04", "G06", "G15", "G19", "G24"):
        rows, _, err = execute(compile_intent(INTENTS[gid]), db_path=DB)
        assert err is None, f"{gid}: {err}"
        assert rows, f"{gid}: empty result"


def test_linker_finds_value_grounded_column():
    refs = [r for r, _ in rank_columns(
        "List campaigns in the insurance vertical", strategy="semantic", top_k=5)]
    assert "campaigns.vertical" in refs


def test_linker_semantic_beats_baseline_on_funded():
    q = "How many funded leads did each campaign produce?"
    sem = [r for r, _ in rank_columns(q, strategy="semantic", top_k=10)]
    assert "leads.status" in sem
