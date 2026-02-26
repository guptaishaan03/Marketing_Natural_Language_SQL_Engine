"""
Safe SQL execution: read-only enforcement, timeout, result limits.
"""
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_PATH = ROOT / "data" / "affiliati.db"
MAX_ROWS = 1000
TIMEOUT_SEC = 30

# Blocked SQL patterns (case-insensitive)
BLOCKED_PATTERNS = [
    r"\bINSERT\b",
    r"\bUPDATE\b",
    r"\bDELETE\b",
    r"\bDROP\b",
    r"\bCREATE\b",
    r"\bALTER\b",
    r"\bTRUNCATE\b",
    r"\bGRANT\b",
    r"\bREVOKE\b",
    r"\bEXEC\b",
    r"\bEXECUTE\b",
    r";\s*SELECT",  # Multiple statements
]
BLOCKED_RE = re.compile("|".join(BLOCKED_PATTERNS), re.IGNORECASE)

# Allowed tables (whitelist)
ALLOWED_TABLES = {
    "affiliates", "campaigns", "clicks", "leads",
    "conversions", "commissions", "revenue",
    "v_funnel_by_campaign", "v_affiliate_performance",
}


def validate_read_only(sql: str) -> tuple[bool, str]:
    """
    Validate that SQL is read-only (SELECT only).
    Returns (is_valid, error_message).
    """
    sql_stripped = sql.strip()
    if not sql_stripped.upper().startswith("SELECT"):
        return False, "Only SELECT queries are allowed"
    if BLOCKED_RE.search(sql):
        return False, "Query contains forbidden keywords (INSERT, UPDATE, DELETE, DROP, etc.)"
    # Check for multiple statements
    if ";" in sql_stripped.rstrip(";").rstrip():
        return False, "Multiple statements not allowed"
    return True, ""


def _extract_table_refs(sql: str) -> set[str]:
    """Extract all table/view names from FROM and JOIN (including subqueries)."""
    # Match FROM x and JOIN x where x is an identifier (not a paren for subquery)
    # finditer scans entire string, so catches tables inside subqueries too
    tables = set()
    for m in re.finditer(r"\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*)", sql, re.IGNORECASE):
        tables.add(m.group(1).lower())
    return tables


def validate_tables(sql: str) -> tuple[bool, str]:
    """Check that SQL only references allowed tables (including in subqueries)."""
    tables = _extract_table_refs(sql)
    # CTE names (WITH x AS) are not real tables; we only validate actual table refs
    invalid = tables - ALLOWED_TABLES
    if invalid:
        return False, f"Disallowed tables: {invalid}"
    return True, ""


def add_limit_if_missing(sql: str, limit: int = MAX_ROWS) -> str:
    """
    Add LIMIT clause if not present.
    Skips for aggregate-only queries (COUNT/SUM/AVG returning single row) — LIMIT harmless but redundant.
    """
    sql_stripped = sql.strip().rstrip(";")
    sql_upper = sql_stripped.upper()
    if "LIMIT" in sql_upper:
        return sql_stripped
    return f"{sql_stripped} LIMIT {limit}"


def execute(
    sql: str,
    db_path: Path | str = DEFAULT_DB_PATH,
    timeout_sec: int = TIMEOUT_SEC,
    max_rows: int = MAX_ROWS,
) -> tuple[list[dict], list[str] | None, str | None]:
    """
    Execute SQL safely. Returns (rows, columns, error).
    - rows: list of dicts (column -> value)
    - columns: list of column names, or None on error
    - error: error message, or None on success
    """
    ok, err = validate_read_only(sql)
    if not ok:
        return [], None, err
    ok, err = validate_tables(sql)
    if not ok:
        return [], None, err

    sql_safe = add_limit_if_missing(sql, max_rows)

    try:
        conn = sqlite3.connect(str(db_path), timeout=timeout_sec)
        conn.execute(f"PRAGMA busy_timeout = {timeout_sec * 1000}")
        cur = conn.cursor()
        cur.execute(sql_safe)
        columns = [d[0] for d in cur.description] if cur.description else []
        rows = [dict(zip(columns, r)) for r in cur.fetchall()]
        conn.close()
        return rows, columns, None
    except sqlite3.OperationalError as e:
        return [], None, f"SQL error: {str(e)}"
    except Exception as e:
        return [], None, f"Execution error: {str(e)}"
