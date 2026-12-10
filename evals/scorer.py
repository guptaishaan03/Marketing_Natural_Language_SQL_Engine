"""Execution-accuracy scorer for the NL-to-SQL golden set.

The headline metric is execution accuracy (Spider-style EX): a candidate SQL
is correct iff its RESULT SET equals the gold SQL's result set on the same
database — order-insensitive, floats compared at 2dp. Table-name matching
(the old questions_eval.jsonl) is kept only as a diagnostic: a query can name
all the right tables and still answer the wrong question.

Usage:
    python evals/scorer.py --candidates evals/candidates.jsonl [--db data/affiliati.db]
Candidates file: one JSON object per line, {"id": "G01", "sql": "..."}.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nl_to_sql.executor import _extract_table_refs, execute  # noqa: E402


def normalize(rows: list[dict]) -> tuple:
    def cell(v):
        return round(v, 2) if isinstance(v, float) else v
    return tuple(sorted(tuple(cell(v) for v in row.values()) for row in rows))


def score(golden: list[dict], candidates: dict[str, str], db_path) -> dict:
    per, by_cat = [], defaultdict(lambda: [0, 0])
    valid = 0
    for g in golden:
        sql = candidates.get(g["id"])
        gold_rows, _, gold_err = execute(g["gold_sql"], db_path=db_path)
        assert gold_err is None, f"gold SQL failed for {g['id']}: {gold_err}"
        if sql is None:
            per.append({"id": g["id"], "status": "missing"}); by_cat[g["category"]][1] += 1; continue
        rows, _, err = execute(sql, db_path=db_path)
        if err is not None:
            per.append({"id": g["id"], "status": "invalid", "error": err}); by_cat[g["category"]][1] += 1; continue
        valid += 1
        ok = normalize(rows) == normalize(gold_rows)
        entry = {"id": g["id"], "status": "correct" if ok else "wrong_result"}
        if not ok:
            # Diagnostic only: were the right tables at least chosen?
            # Splits wrong answers into wrong-table vs right-tables-wrong-logic.
            cand_t, gold_t = _extract_table_refs(sql), _extract_table_refs(g["gold_sql"])
            entry["tables_match"] = cand_t == gold_t
            entry["candidate_tables"] = sorted(cand_t)
            entry["gold_tables"] = sorted(gold_t)
        per.append(entry)
        cat = g.get("category") or g.get("slice") or "uncategorised"
        by_cat[cat][1] += 1
        by_cat[cat][0] += int(ok)
    correct = sum(1 for p in per if p["status"] == "correct")
    status_by_id = {p["id"]: p["status"] for p in per}
    clean = [g for g in golden if g.get("overlap", "clean") == "clean"]
    clean_correct = sum(1 for g in clean if status_by_id.get(g["id"]) == "correct")
    return {"n": len(golden), "execution_accuracy": correct / len(golden) if golden else 0.0,
            "clean_n": len(clean),
            "clean_execution_accuracy": clean_correct / len(clean) if clean else 0.0,
            "valid_sql_rate": valid / len(golden) if golden else 0.0,
            "by_category": {k: {"correct": v[0], "n": v[1], "accuracy": v[0] / v[1]} for k, v in sorted(by_cat.items())},
            "per_question": per}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", required=True)
    ap.add_argument("--db", default=str(ROOT / "data" / "affiliati.db"))
    ap.add_argument("--golden", default=str(Path(__file__).parent / "golden_v1.jsonl"))
    args = ap.parse_args()
    golden = [json.loads(l) for l in open(args.golden) if l.strip()]
    candidates = {json.loads(l)["id"]: json.loads(l)["sql"] for l in open(args.candidates) if l.strip()}
    r = score(golden, candidates, args.db)
    print(f"execution accuracy  {r['execution_accuracy']:.1%}  ({sum(1 for p in r['per_question'] if p['status'] == 'correct')}/{r['n']})")
    print(f"  clean subset      {r['clean_execution_accuracy']:.1%}  (n={r['clean_n']}, no few-shot overlap — the headline number)")
    print(f"valid SQL rate      {r['valid_sql_rate']:.1%}")
    for cat, s in r["by_category"].items():
        print(f"  {cat:10s} {s['accuracy']:.1%}  ({s['correct']}/{s['n']})")
    wrong = [p for p in r["per_question"] if p["status"] == "wrong_result"]
    if wrong:
        rt = sum(1 for p in wrong if p.get("tables_match"))
        print(f"  wrong results: {len(wrong)} — right tables, wrong logic: {rt}; wrong tables: {len(wrong) - rt}")
    for p in r["per_question"]:
        if p["status"] != "correct":
            print(" ", p["id"], p["status"], p.get("error", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
