#!/usr/bin/env python3
"""
Check that prompt.py SCHEMA_DDL stays in sync with config/schema_sqlite.sql.
Extracts table names from schema file and warns if prompt references unknown tables.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_FILE = ROOT / "config" / "schema_sqlite.sql"

# Tables/views we expect from schema
EXPECTED_TABLES = {
    "affiliates", "campaigns", "clicks", "leads",
    "conversions", "commissions", "revenue",
    "v_funnel_by_campaign", "v_affiliate_performance",
}


def extract_tables_from_schema(content: str) -> set[str]:
    """Extract table/view names from CREATE TABLE/VIEW statements."""
    tables = set()
    for m in re.finditer(r"CREATE\s+(?:TABLE|VIEW)\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)", content, re.IGNORECASE):
        tables.add(m.group(1).lower())
    return tables


def main():
    if not SCHEMA_FILE.exists():
        print(f"❌ Schema file not found: {SCHEMA_FILE}")
        return 1

    content = SCHEMA_FILE.read_text()
    schema_tables = extract_tables_from_schema(content)

    missing = EXPECTED_TABLES - schema_tables
    extra = schema_tables - EXPECTED_TABLES

    if missing:
        print(f"⚠️ Tables in prompt but not in schema: {missing}")
    if extra:
        print(f"⚠️ Tables in schema but not in prompt whitelist: {extra}")

    if not missing and not extra:
        print("✅ Schema and prompt whitelist in sync")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
