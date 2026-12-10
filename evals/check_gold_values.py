#!/usr/bin/env python3
"""Gold-set value audit: every string literal a gold query compares
against a value-domained column must actually exist in the data.

Written after holdout_v3 L05 was found to filter on
traffic_source='organic_social' — a value that does not exist in the
database (real domain: affiliate / owned / paid_media). The gold SQL
executed fine (returned 0), so execution checks alone missed it; the
parser's 'owned' was blamed for a gold error. Gold sets are code: they
get audited like code.

Checks golden_v1 + holdout_v1..v3 by default. Exit 1 on any phantom.
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


def domains() -> dict:
    import yaml
    sem = yaml.safe_load((ROOT / "semantic_layer.yaml").read_text())
    out = {}
    for t, spec in sem["tables"].items():
        for c, cs in spec.get("columns", {}).items():
            vals = cs.get("values") or cs.get("values_measured")
            if vals:
                out[f"{t}.{c}"] = {str(v) for v in vals}
    return out


def main() -> int:
    doms = domains()
    con = sqlite3.connect(ROOT / "data/affiliati.db")
    live = {}
    for ref in doms:
        t, c = ref.split(".")
        live[ref] = {str(r[0]) for r in con.execute(f"SELECT DISTINCT {c} FROM {t}")}
    files = sys.argv[1:] or ["evals/golden_v1.jsonl", "evals/holdout_v1.jsonl",
                             "evals/holdout_v2.jsonl", "evals/holdout_v3.jsonl"]
    # alias -> canonical ref, from the SQL's FROM/JOIN clauses
    problems = 0
    for fn in files:
        for line in (ROOT / fn).read_text().splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            sql = d["gold_sql"]
            alias = {}
            for tbl, a in re.findall(r"(?:FROM|JOIN)\s+(\w+)(?:\s+(?:AS\s+)?(\w+))?", sql, re.I):
                alias[a or tbl] = tbl
            for a, col, lit in re.findall(r"(\w+)\.(\w+)\s*=\s*'([^']+)'", sql):
                ref = f"{alias.get(a, a)}.{col}"
                if ref in doms and lit not in doms[ref]:
                    print(f"{d['id']}: PHANTOM {ref} = '{lit}' (layer domain: {sorted(doms[ref])})")
                    problems += 1
                if ref in live and lit not in live[ref]:
                    print(f"{d['id']}: NOT-IN-DATA {ref} = '{lit}'")
                    problems += 1
            for a, col, lits in re.findall(r"(\w+)\.(\w+)\s+IN\s*\(([^)]+)\)", sql, re.I):
                ref = f"{alias.get(a, a)}.{col}"
                for lit in re.findall(r"'([^']+)'", lits):
                    if ref in doms and lit not in doms[ref]:
                        print(f"{d['id']}: PHANTOM {ref} IN '{lit}'")
                        problems += 1
    print(f"gold value audit: {problems} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
