#!/usr/bin/env python3
"""Real Spider benchmark run (subset) — direct-LLM baseline.

Data: the official Spider release (dev.json + tables.json + real sqlite
databases), downloaded 2026-12-08 into ~/workspace/nlsql-prep/benchmarks/.
Subset run 1: first 15 dev questions each for concert_singer, pets_1,
poker_player (45 questions, 3 unseen databases).

Approach under test: direct LLM -> SQL (Groq gpt-oss-120b, temperature 0,
schema as DDL in the prompt, no few-shot from Spider itself). This is the
honest external baseline every fancier approach must beat on real data.

Scoring: Spider-style execution accuracy — candidate and gold SQL are both
executed on the real database and their result sets compared
order-insensitively, floats at 2dp (same normalisation as evals/scorer.py).

Resume-safe raw cache: benchmarks/results_spider_direct_raw.jsonl
Pacing + 429 backoff for the Groq free tier.
"""
import json
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

BENCH = Path.home() / "workspace/nlsql-prep/benchmarks"
GROQ = Path.home() / "workspace/custom-connectors/custom.groq/bin/groq_chat.py"
MODEL = "openai/gpt-oss-120b"
CACHE = BENCH / "results_spider_direct_raw.jsonl"
PER_DB = 999


def ddl_for(db_id: str, tmap: dict) -> str:
    t = tmap[db_id]
    # Use the ORIGINAL names (StuID, LName, ...) — the normalised
    # column_names ("student id") misled run 1's model into emitting
    # unquoted space-containing identifiers. A fair baseline gets the
    # schema exactly as the real databases define it.
    cols = t["column_names_original"]  # [table_idx, col_name]
    types = t["column_types"]
    tables = t["table_names_original"] if "table_names_original" in t else t["table_names"]
    lines = []
    for ti, tname in enumerate(tables):
        cs = [f"{c[1]} {ty}" for c, ty in zip(cols, types) if c[0] == ti and c[1] != "*"]
        lines.append(f"CREATE TABLE \"{tname}\" ({', '.join(cs)});")
    fk = []
    for a, b in t.get("foreign_keys", []):
        ta, ca = cols[a]
        tb, cb = cols[b]
        fk.append(f"{tables[ta]}.{ca} -> {tables[tb]}.{cb}")
    if fk:
        lines.append("Foreign keys: " + "; ".join(fk))
    return "\n".join(lines)


def call_groq(prompt: str) -> str:
    last = None
    for wait in (0, 20, 40, 70):
        if wait:
            time.sleep(wait)
        out = subprocess.run(["python3", str(GROQ), "--model", MODEL,
                              "--temperature", "0", "--prompt", prompt],
                             capture_output=True, text=True, timeout=180)
        if out.returncode == 0:
            return out.stdout.strip()
        last = out.stderr[-300:]
        if "429" not in out.stderr:
            break
    raise RuntimeError(last)


def extract_sql(text: str) -> str:
    text = re.sub(r"^```(sql)?|```$", "", text.strip(), flags=re.M)
    i = min([j for j in [text.upper().find("SELECT"), text.upper().find("WITH")] if j >= 0] or [0])
    return text[i:].split(";")[0].strip()


def run_sql(db: Path, sql: str):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        con.execute("PRAGMA query_only=ON")
        rows = con.execute(sql).fetchall()
        return rows, None
    except Exception as e:
        return None, str(e)
    finally:
        con.close()


def norm(rows):
    def cell(v):
        return round(v, 2) if isinstance(v, float) else v
    # BIRD results mix NULLs and strings in one column; sort by repr
    # so comparison never crashes on real-data messiness.
    return sorted((tuple(cell(v) for v in r) for r in rows), key=repr)


def main() -> int:
    dev = json.loads((BENCH / "spider_subset.json").read_text())
    tmap = json.loads((BENCH / "spider_subset_tables.json").read_text())
    picked, seen = [], {}
    for d in dev:
        if seen.get(d["db_id"], 0) < PER_DB:
            picked.append(d)
            seen[d["db_id"]] = seen.get(d["db_id"], 0) + 1
    cache = {}
    if CACHE.exists():
        for l in CACHE.read_text().splitlines():
            if l.strip():
                x = json.loads(l)
                cache[x["key"]] = x["raw"]
    results = []
    for i, d in enumerate(picked):
        key = f"{d['db_id']}|{d['question']}"
        if key not in cache:
            prompt = (f"Write ONE SQLite SELECT query for this question. "
                      f"Output ONLY the SQL, no explanation.\n\nSchema:\n"
                      f"{ddl_for(d['db_id'], tmap)}\n\nQuestion: {d['question']}")
            print(f"{i+1}/{len(picked)} {d['db_id']}: calling...", flush=True)
            cache[key] = call_groq(prompt)
            with open(CACHE, "a") as f:
                f.write(json.dumps({"key": key, "raw": cache[key]}) + "\n")
            time.sleep(2.2)
        sql = extract_sql(cache[key])
        db = BENCH / "spider_data/database" / d["db_id"] / f"{d['db_id']}.sqlite"
        gold_rows, gold_err = run_sql(db, d["query"])
        cand_rows, cand_err = run_sql(db, sql)
        ok = (cand_err is None and gold_err is None
              and norm(cand_rows) == norm(gold_rows))
        results.append({"db": d["db_id"], "q": d["question"], "ok": ok,
                        "cand_err": cand_err, "sql": sql})
    n = len(results)
    correct = sum(r["ok"] for r in results)
    valid = sum(r["cand_err"] is None for r in results)
    print(f"\nSpider subset (direct LLM->SQL, {MODEL}):")
    print(f"  execution accuracy  {100*correct/n:.1f}%  ({correct}/{n})")
    print(f"  valid SQL rate      {100*valid/n:.1f}%")
    for db in sorted({r['db'] for r in results}):
        rs = [r for r in results if r["db"] == db]
        print(f"  {db:16s} {sum(r['ok'] for r in rs)}/{len(rs)}")
    print("\nfailures:")
    for r in results:
        if not r["ok"]:
            print(f"  [{r['db']}] {r['q'][:80]}  err={r['cand_err']}")
    (BENCH / "results_spider_direct.json").write_text(json.dumps(results, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
