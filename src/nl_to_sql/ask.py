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
from nl_to_sql.data_quality import scan as dq_scan  # noqa: E402

_DQ_CACHE: dict = {}


def dq_warnings_for(sql: str, db: Path) -> list:
    """Gap-audit item 5, second half: a dirty database should warn,
    not silently answer. Findings are attached when their table is
    one the answer actually reads."""
    key = str(db)
    if key not in _DQ_CACHE:
        try:
            _DQ_CACHE[key] = dq_scan(db)["findings"]
        except Exception:
            _DQ_CACHE[key] = []
    return [f for f in _DQ_CACHE[key]
            if f["table"] and f["table"] in sql]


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
            out["dq_warnings"] = dq_warnings_for(sql, db)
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
    for w in res.get("dq_warnings") or []:
        print(f"  DATA QUALITY: {w['check']} in {w['table']}"
              f"{'.' + w['column'] if w.get('column') else ''} "
              f"(x{w.get('count', '?')}) — this answer reads that table")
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


def reading_choices(intent: dict) -> list:
    """Flatten an ambiguous intent's recorded readings into a
    numbered choice list for the user."""
    choices = []
    for a in intent.get("ambiguity") or intent.get("ambiguities") or []:
        for r in a.get("readings") or []:
            choices.append(r)
    return choices


def augment_question(question: str, reading: str) -> str:
    """The clarification loop (gap-audit item 10): the user's chosen
    reading goes back into the question and the parser re-runs — the
    choice is explicit in the text, never a hidden state flag."""
    return f"{question} (By this I mean: {reading})"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?")
    ap.add_argument("--demo", type=int, help="golden intent index (offline)")
    ap.add_argument("--intent", help="path to an intent JSON file (offline)")
    ap.add_argument("--reading",
                    help="the clarification reading you mean (live mode)")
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
    question = args.question
    if args.reading:
        question = augment_question(question, args.reading)
    for round_ in range(3):  # clarification loop: at most 2 follow-ups
        intent = normalise(extract_json(call_groq(question)))
        print(f"Intent: {json.dumps(intent)[:300]}")
        res = run_intent(intent, question=question)
        _print(res)
        if res["status"] != "ambiguous":
            return 0
        choices = reading_choices(intent)
        if not choices or not sys.stdin.isatty():
            return 0
        for i, c in enumerate(choices, 1):
            print(f"  {i}. {c}")
        pick = input("Which do you mean? (number, blank to stop) ").strip()
        if not pick.isdigit() or not (1 <= int(pick) <= len(choices)):
            return 0
        question = augment_question(args.question, choices[int(pick) - 1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
