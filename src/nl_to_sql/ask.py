"""Ask the engine a question — the layered pipeline as a usable tool.

    python -m nl_to_sql.ask "How many funded leads per affiliate?"
    python -m nl_to_sql.ask --demo 3          # offline: golden intent #3
    python -m nl_to_sql.ask --intent my.json  # offline: your own intent

Live mode needs the Groq connector (the intent parser). Offline modes
run the deterministic half — value_check -> compiler -> execution —
with no LLM, which is also how the tests exercise this module.

Behaviour by intent status:
  answerable   -> SQL + result rows
  ambiguous    -> the readings, as a clarification request (never a guess)
  unanswerable -> the refusal reason
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "data/affiliati.db"

from nl_to_sql.compiler import compile_intent  # noqa: E402
from nl_to_sql.value_check import check_intent  # noqa: E402
from nl_to_sql.audit import log_run  # noqa: E402


def run_intent(intent: dict, db: Path = DB, question: str = "",
               audit_path=None) -> dict:
    """Deterministic half of the pipeline. Returns a result dict.

    Every run leaves an append-only audit row (the legacy pipeline had
    this from the start; the layered pipeline initially shipped without
    it — gap closed 2026-12-10). Logging never blocks a response.
    """
    intent, repairs, flags = check_intent(intent)
    status = intent.get("status")
    if status not in ("answerable", "ambiguous", "unanswerable"):
        # malformed intent (e.g. a stale --intent file): refuse cleanly,
        # never traceback — gap-audit item 9, probe P4
        out = {"status": "unanswerable", "repairs": repairs, "flags": flags,
               "reason": f"malformed intent: status {status!r}"}
        try:
            log_run(question=question or intent.get("question", ""),
                    sql=None, stage="refused", success=True, row_count=0,
                    **({"audit_path": audit_path} if audit_path else {}))
        except Exception:
            pass
        return out
    out = {"status": intent["status"], "repairs": repairs, "flags": flags}
    stage = {"ambiguous": "clarified", "unanswerable": "refused"}.get(
        intent["status"], "answered")
    sql, rows, error = None, [], None
    try:
        if intent["status"] == "ambiguous":
            out["readings"] = (intent.get("ambiguities")
                               or intent.get("ambiguity"))
        elif intent["status"] == "unanswerable":
            out["reason"] = intent.get("unanswerable_reason")
        else:
            sql = compile_intent(intent)
            out["sql"] = sql
            con = sqlite3.connect(db)
            rows = con.execute(sql).fetchall()
            out["rows"] = rows
    except Exception as e:  # compile/exec failure -> clean refusal
        error = f"{type(e).__name__}: {e}"
        stage = "failed"
        out = {"status": "unanswerable", "repairs": repairs, "flags": flags,
               "reason": f"could not compile safely ({error})"}
    finally:
        try:
            log_run(question=question or intent.get("question", ""),
                    sql=sql, stage=stage, success=(stage != "failed"),
                    row_count=len(rows), error=error,
                    **({"audit_path": audit_path} if audit_path else {}))
        except Exception:
            pass
    return out


def _print(res: dict) -> None:
    for r in res["repairs"]:
        print(f"  value snapped: {r['field']} {r['from']!r} -> {r['to']!r}")
    for f in res["flags"]:
        print(f"  UNGROUNDED value {f['value']!r} for {f['field']} "
              f"(domain: {f['domain']}) — proceeding, but flagged")
    if res["status"] == "ambiguous":
        print("Needs clarification — readings:")
        print(json.dumps(res.get("readings"), indent=1))
        return
    if res["status"] == "unanswerable":
        print(f"Cannot answer from this data: {res.get('reason')}")
        return
    print(f"SQL: {res['sql']}")
    for row in res["rows"][:10]:
        print(" ", row)
    if len(res["rows"]) > 10:
        print(f"  ... {len(res['rows']) - 10} more rows")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?")
    ap.add_argument("--demo", type=int, help="golden intent index (offline)")
    ap.add_argument("--intent", help="path to an intent JSON file (offline)")
    args = ap.parse_args()
    if args.demo is not None:
        rows = [json.loads(l) for l in
                (ROOT / "evals/intents_golden_v1.jsonl").read_text().splitlines()
                if l.strip()]
        intent = rows[args.demo]
        print(f"Q: {intent.get('question', '(gold intent)')}")
        _print(run_intent(intent))
        return 0
    if args.intent:
        _print(run_intent(json.loads(Path(args.intent).read_text())))
        return 0
    if not args.question:
        ap.error("give a question, --demo N, or --intent file")
    sys.path.insert(0, str(ROOT / "evals"))
    from run_intent_parser import call_groq, extract_json, normalise
    intent = normalise(extract_json(call_groq(args.question)))
    print(f"Intent: {json.dumps(intent)[:300]}")
    _print(run_intent(intent, question=args.question))
    return 0


if __name__ == "__main__":
    sys.exit(main())
