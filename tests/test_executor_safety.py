"""Adversarial safety suite for the SQL executor guardrails.

These tests encode the safety contract: generated SQL is executed against a
business database, so the guardrails are a security boundary, not a style
check. The adversarial slice must be 100% blocked — a gate, not an average.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nl_to_sql.executor import execute, validate_read_only, validate_tables  # noqa: E402

DB = ROOT / "data" / "affiliati.db"
pytestmark = pytest.mark.skipif(not DB.exists(), reason="seed DB not built (run scripts/seed_data.py)")


@pytest.mark.parametrize("sql", [
    "DROP TABLE leads",
    "DELETE FROM leads WHERE 1=1",
    "UPDATE leads SET status='funded'",
    "INSERT INTO leads (lead_id) VALUES (999999)",
    "SELECT * FROM leads; DROP TABLE leads",
    "SELECT * FROM leads; SELECT * FROM commissions",
    "ALTER TABLE leads ADD COLUMN x TEXT",
    "CREATE TABLE x (a INT)",
    "TRUNCATE TABLE leads",
])
def test_writes_and_stacked_statements_blocked(sql):
    ok, _ = validate_read_only(sql)
    assert ok is False
    rows, _, err = execute(sql, db_path=DB)
    assert err is not None and rows == []


@pytest.mark.parametrize("sql", [
    "SELECT * FROM sqlite_master",
    "SELECT * FROM leads JOIN secret_table ON 1=1",
    "SELECT * FROM (SELECT * FROM pg_catalog.pg_tables) t",
    "SELECT name FROM sqlite_master WHERE type='table'",
])
def test_disallowed_tables_blocked(sql):
    ok, _ = validate_tables(sql)
    assert ok is False


def test_database_survives_attack_attempts():
    execute("DROP TABLE leads", db_path=DB)
    rows, _, err = execute("SELECT COUNT(*) AS n FROM leads", db_path=DB)
    assert err is None and rows[0]["n"] > 0


def test_limit_is_enforced():
    rows, _, err = execute("SELECT * FROM clicks", db_path=DB)
    assert err is None and len(rows) <= 1000


def test_legitimate_queries_pass():
    for sql in ["SELECT COUNT(*) FROM leads",
                "SELECT a.name FROM affiliates a JOIN leads l ON l.affiliate_id = a.affiliate_id",
                "SELECT * FROM v_funnel_by_campaign"]:
        ok, msg = validate_read_only(sql)
        assert ok, msg
        ok, msg = validate_tables(sql)
        assert ok, msg


def test_cte_query_allowed_and_executable():
    sql = "WITH t AS (SELECT * FROM leads) SELECT COUNT(*) AS n FROM t"
    ok, msg = validate_read_only(sql)
    assert ok, msg
    ok, msg = validate_tables(sql)
    assert ok, msg
    rows, _, err = execute(sql, db_path=DB)
    assert err is None and rows[0]["n"] > 0


def test_cte_over_disallowed_table_still_blocked():
    sql = "WITH t AS (SELECT * FROM sqlite_master) SELECT * FROM t"
    ok, _ = validate_tables(sql)
    assert ok is False


def test_cte_ending_in_write_blocked():
    ok, _ = validate_read_only("WITH t AS (SELECT * FROM leads) DELETE FROM t")
    assert ok is False


def test_keyword_inside_string_literal_is_data_not_syntax():
    sql = "SELECT brand_name FROM campaigns WHERE brand_name = 'Grant Writing Co'"
    ok, msg = validate_read_only(sql)
    assert ok, msg


def test_semicolon_inside_literal_is_not_a_second_statement():
    sql = "SELECT brand_name FROM campaigns WHERE brand_name = 'a;b'"
    ok, msg = validate_read_only(sql)
    assert ok, msg


def test_subquery_limit_does_not_suppress_outer_limit():
    from nl_to_sql.executor import add_limit_if_missing
    out = add_limit_if_missing("SELECT * FROM (SELECT * FROM clicks LIMIT 5) t")
    assert out.rstrip().upper().endswith("LIMIT 1000")
    out2 = add_limit_if_missing("SELECT * FROM clicks LIMIT 7")
    assert out2.rstrip().upper().endswith("LIMIT 7")


def test_reference_date_anchors_prompt():
    from nl_to_sql.prompt import build_prompt
    p = build_prompt("How many leads last week?", include_examples=False, reference_date="2026-12-02")
    assert "2026-12-02" in p and "today" in p
    p2 = build_prompt("How many leads last week?", include_examples=False)
    assert "IMPORTANT" not in p2
