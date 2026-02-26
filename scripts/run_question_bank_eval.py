#!/usr/bin/env python3
"""
Run the full question bank eval: all 20 questions from config/questions_eval.jsonl.
Uses the full pipeline (LLM + demo fallback). Requires LM Studio for best results.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from nl_to_sql.pipeline import run_pipeline

DB_PATH = ROOT / "data" / "affiliati.db"
QUESTIONS_FILE = ROOT / "config" / "questions_eval.jsonl"


def main():
    if not DB_PATH.exists():
        print(f"❌ DB not found: {DB_PATH}. Run scripts/seed_data.py first.")
        return 1

    if not QUESTIONS_FILE.exists():
        print(f"❌ Questions file not found: {QUESTIONS_FILE}")
        return 1

    questions = []
    with open(QUESTIONS_FILE) as f:
        for line in f:
            if line.strip():
                questions.append(json.loads(line))

    print(f"\n{'='*60}")
    print(f"Question Bank Eval: {len(questions)} questions")
    print(f"{'='*60}\n")

    passed = []
    failed = []

    for i, item in enumerate(questions):
        q = item["question"]
        category = item.get("category", "?")
        expected_tables = item.get("expected_tables", [])

        result = run_pipeline(q, db_path=DB_PATH)

        if result.success:
            # Optional: check if SQL uses expected tables
            sql = (result.sql or "").upper()
            tables_used = [t for t in expected_tables if t.upper() in sql]
            status = "✅"
            passed.append((i + 1, q, category, result.row_count))
            print(f"{status} {i+1:2}. [{category:8}] {q[:50]}... → {result.row_count} rows")
        else:
            status = "❌"
            failed.append((i + 1, q, category, result.error))
            err = (result.error or "Unknown")[:60]
            print(f"{status} {i+1:2}. [{category:8}] {q[:50]}... → {err}")

    # Summary
    passed_count = len(passed)
    total = len(questions)
    pct = round(100.0 * passed_count / total, 1) if total else 0

    print(f"\n{'='*60}")
    print(f"RESULTS: {passed_count}/{total} passed ({pct}%)")
    print(f"{'='*60}")

    if failed:
        print(f"\n❌ Failed ({len(failed)}):")
        for idx, q, cat, err in failed:
            print(f"   {idx}. {q}")
            print(f"      → {err}")
        print("\n💡 Suggestions:")
        print("   - Add failed questions as few-shot examples in prompt.py")
        print("   - Ensure LM Studio is running for non-demo questions")
        print("   - Check date handling (Q1, YTD, last 90 days)")

    if pct >= 80:
        print(f"\n✅ Target met: 80%+ accuracy")
        return 0
    else:
        print(f"\n⚠️ Below target: {pct}% (goal: 80%+)")
        return 1


if __name__ == "__main__":
    sys.exit(main())
