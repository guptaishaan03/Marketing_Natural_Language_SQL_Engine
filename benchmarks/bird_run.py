#!/usr/bin/env python3
"""Real BIRD benchmark run — direct-LLM baseline.

Data: official BIRD dev release dev_20240627 (downloaded 2026-12-08 from
the official bird-bench mirror): dev.json (1,534 questions with evidence
and gold SQL) + the real dev_databases. Subset run 1: first 15 questions
each for superhero, toxicology, student_club, thrombosis_prediction (60).

Approach: direct LLM -> SQL (Groq gpt-oss-120b, temp 0). Prompt = real
DDL read from the sqlite file itself + the question + BIRD's own
`evidence` hint (standard in BIRD evaluation — the benchmark supplies it
as external knowledge for the question).

Scoring: execution accuracy vs gold SQL on the real database,
order-insensitive, floats at 2dp (same normalisation as elsewhere here).

Resume-safe raw cache: results_bird_direct_raw.jsonl
"""
import json
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

BENCH = Path.home() / "workspace/nlsql-prep/benchmarks"
DEV = BENCH / "dev_20240627"
GROQ = Path.home() / "workspace/custom-connectors/custom.groq/bin/groq_chat.py"
MODEL = "openai/gpt-oss-120b"
import os
DESC = os.environ.get("BIRD_DESC") == "1"
CACHE = BENCH / ("results_bird_desc_raw.jsonl" if DESC else "results_bird_direct_raw.jsonl")
import os as _os
DBS = _os.environ.get("BIRD_DBS", "superhero,toxicology,student_club,thrombosis_prediction").split(",")
PER_DB = 15


def descriptions_for(db_id: str) -> str:
    """BIRD's official per-column descriptions for one database."""
    import csv as _csv
    folder = DEV / "dev_databases" / db_id / "database_description"
    lines = []
    if folder.exists():
        for f in sorted(folder.glob("*.csv")):
            with open(f, newline="", encoding="utf-8", errors="replace") as fh:
                for row in _csv.DictReader(fh):
                    desc = (row.get("column_description") or "").strip()
                    if desc:
                        lines.append(f"{f.stem}.{row['original_column_name']}: {desc}")
    return "\n".join(lines)


def ddl_for(db_path: Path) -> str:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL"
        ).fetchall()
        return "\n".join(r[0] + ";" for r in rows)
    finally:
        con.close()


def call_groq(prompt: str) -> str:
    last = None
    for wait in (0, 30, 60, 120, 240, 240):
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
        return con.execute(sql).fetchmany(5000), None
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
    dev = json.loads((DEV / "dev.json").read_text())
    picked, seen = [], {}
    for d in dev:
        if d["db_id"] in DBS and seen.get(d["db_id"], 0) < PER_DB:
            picked.append(d)
            seen[d["db_id"]] = seen.get(d["db_id"], 0) + 1
    ddls = {db: ddl_for(DEV / "dev_databases" / db / f"{db}.sqlite") for db in DBS}
    cache = {}
    if CACHE.exists():
        for l in CACHE.read_text().splitlines():
            if l.strip():
                x = json.loads(l)
                cache[x["key"]] = x["raw"]
    results = []
    for i, d in enumerate(picked):
        key = f"{d['db_id']}|{d['question_id']}"
        if key not in cache:
            ev = f"\nEvidence: {d['evidence']}" if d.get("evidence") else ""
            desc = ""
            if DESC:
                desc = f"\n\nColumn descriptions:\n{descriptions_for(d['db_id'])}"
            prompt = (f"Write ONE SQLite SELECT query for this question. "
                      f"Output ONLY the SQL, no explanation.\n\nSchema:\n"
                      f"{ddls[d['db_id']]}{desc}\n\nQuestion: {d['question']}{ev}")
            print(f"{i+1}/{len(picked)} {d['db_id']}: calling...", flush=True)
            cache[key] = call_groq(prompt)
            with open(CACHE, "a") as f:
                f.write(json.dumps({"key": key, "raw": cache[key]}) + "\n")
            time.sleep(6.0 if DESC else 2.2)
        sql = extract_sql(cache[key])
        db = DEV / "dev_databases" / d["db_id"] / f"{d['db_id']}.sqlite"
        gold_rows, gold_err = run_sql(db, d["SQL"])
        cand_rows, cand_err = run_sql(db, sql)
        ok = (cand_err is None and gold_err is None
              and norm(cand_rows) == norm(gold_rows))
        results.append({"db": d["db_id"], "qid": d["question_id"], "q": d["question"],
                        "difficulty": d.get("difficulty"), "ok": ok,
                        "cand_err": cand_err, "sql": sql})
    n = len(results)
    correct = sum(r["ok"] for r in results)
    valid = sum(r["cand_err"] is None for r in results)
    print(f"\nBIRD subset (direct LLM->SQL, {MODEL}):")
    print(f"  execution accuracy  {100*correct/n:.1f}%  ({correct}/{n})")
    print(f"  valid SQL rate      {100*valid/n:.1f}%")
    for db in DBS:
        rs = [r for r in results if r["db"] == db]
        if rs:
            print(f"  {db:24s} {sum(r['ok'] for r in rs)}/{len(rs)}")
    (BENCH / ("results_bird_desc.json" if DESC else "results_bird_direct.json")).write_text(json.dumps(results, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
