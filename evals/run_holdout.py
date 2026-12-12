#!/usr/bin/env python3
"""Held-out run: the FROZEN iteration-2 intent parser + C4 compiler vs
evals/holdout_v1.jsonl — 16 questions written after the parser prompt was
frozen, never used for tuning. No prompt changes are permitted as a
result of this run without declaring a new iteration and a new holdout.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "evals"))
from run_intent_parser import call_groq, extract_json, normalise, latency_summary  # noqa: E402
from nl_to_sql.compiler import compile_intent  # noqa: E402

TAG = sys.argv[1] if len(sys.argv) > 1 else "v1"
CACHE = ROOT / "evals" / "results" / f"holdout_{TAG}_llm_raw.jsonl"


def main() -> int:
    holdout = [json.loads(l) for l in (ROOT / "evals" / f"holdout_{TAG}.jsonl").read_text().splitlines() if l.strip()]
    cache = {}
    if CACHE.exists():
        for l in CACHE.read_text().splitlines():
            if l.strip():
                d = json.loads(l)
                cache[d["id"]] = d["raw"]
    candidates = []
    for h in holdout:
        if h["id"] not in cache:
            print(f"{h['id']}: calling Groq...", flush=True)
            cache[h["id"]] = call_groq(h["question"])
            with open(CACHE, "a") as f:
                f.write(json.dumps({"id": h["id"], "raw": cache[h["id"]]}) + "\n")
            time.sleep(2.2)
        try:
            it = normalise(extract_json(cache[h["id"]]))
            from nl_to_sql.value_check import check_intent
            it, repairs, flags = check_intent(it)
            for r in repairs:
                print(f"  {h['id']}: value snapped {r['field']} "
                      f"{r['from']!r} -> {r['to']!r}")
            for f in flags:
                print(f"  {h['id']}: UNGROUNDED value {f['value']!r} "
                      f"for {f['field']} (domain: {f['domain']})")
            candidates.append({"id": h["id"], "sql": compile_intent(it)})
            (ROOT / "evals" / "results" / f"holdout_{TAG}_intents.jsonl").open("a").write(
                json.dumps({"id": h["id"], **it}) + "\n")
        except Exception as e:
            print(f"{h['id']}: failed: {e}")
    out = ROOT / "evals" / f"candidates_holdout_{TAG}.jsonl"
    with open(out, "w") as f:
        for c in candidates:
            f.write(json.dumps(c) + "\n")
    print(f"compiled {len(candidates)}/{len(holdout)}")
    print(f"parser latency: {latency_summary()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
