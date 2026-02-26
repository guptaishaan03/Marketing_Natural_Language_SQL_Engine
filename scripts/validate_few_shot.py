#!/usr/bin/env python3
"""
Validate all few-shot examples execute correctly against the DB.
Run after schema/seed changes. Fails if any query errors.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from nl_to_sql.prompt import FEW_SHOT_EXAMPLES
from nl_to_sql.executor import execute

DB_PATH = ROOT / "data" / "affiliati.db"


def main():
    if not DB_PATH.exists():
        print(f"❌ DB not found: {DB_PATH}. Run scripts/seed_data.py first.")
        return 1

    failed = []
    for i, ex in enumerate(FEW_SHOT_EXAMPLES):
        q = ex["question"]
        sql = ex["sql"]
        rows, cols, err = execute(sql, db_path=DB_PATH)
        if err:
            failed.append((i + 1, q, err))
            print(f"❌ {i + 1}. {q[:50]}... → {err}")
        else:
            print(f"✅ {i + 1}. {q[:50]}... → {len(rows)} row(s)")

    if failed:
        print(f"\n❌ {len(failed)}/{len(FEW_SHOT_EXAMPLES)} examples failed")
        return 1
    print(f"\n✅ All {len(FEW_SHOT_EXAMPLES)} examples passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
