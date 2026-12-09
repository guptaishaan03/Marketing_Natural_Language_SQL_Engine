"""
End-to-end NL-to-SQL pipeline: input → validation → LLM → guardrails → execution.
Orchestrates all steps with graceful fallbacks at each stage.
"""
from dataclasses import dataclass
from pathlib import Path

from .input_validation import validate_input, extract_entities
from .prompt import build_prompt
from .llm import generate_sql
from .executor import execute, validate_read_only, validate_tables, DEFAULT_DB_PATH
from .audit import log_run

ROOT = Path(__file__).resolve().parent.parent.parent


@dataclass
class PipelineResult:
    success: bool
    question: str
    sql: str | None
    results: list[dict]
    columns: list[str] | None
    error: str | None
    row_count: int
    stage: str  # input_validated | sql_generated | sql_validated | executed | failed
    entities: dict  # extracted from question (time_range, top_n, verticals)


def run_pipeline(
    question: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> PipelineResult:
    """Public entry: run the pipeline and append one audit row per run.

    The audit log is the system's record of itself (answered, refused, or
    failed — every run leaves a row). Logging failures never block a response.
    """
    result = _run_pipeline(question, db_path)
    try:
        log_run(question=question, sql=result.sql, stage=result.stage,
                success=result.success, row_count=result.row_count, error=result.error)
    except Exception:
        pass
    return result


def _run_pipeline(
    question: str,
    db_path: Path | str = DEFAULT_DB_PATH,
) -> PipelineResult:
    """
    Run the full NL-to-SQL pipeline with fallbacks at each stage.
    Returns PipelineResult with success flag, data, and error info.
    """
    db_path = Path(db_path) if db_path else DEFAULT_DB_PATH

    # -------------------------------------------------------------------------
    # Stage 1: Input validation
    # -------------------------------------------------------------------------
    validation = validate_input(question)
    if not validation.valid:
        return PipelineResult(
            success=False,
            question=question,
            sql=None,
            results=[],
            columns=None,
            error=validation.error,
            row_count=0,
            stage="input_validated",
            entities={},
        )
    question = validation.sanitized
    entities = extract_entities(question)

    # -------------------------------------------------------------------------
    # Stage 2: Generate SQL (LLM → demo fallback)
    # -------------------------------------------------------------------------
    # Anchor relative dates to the data's own clock (MAX lead timestamp),
    # never the wall clock — see prompt.build_prompt's reference_date.
    reference_date = None
    if db_path.exists():
        try:
            import sqlite3 as _sqlite3
            _conn = _sqlite3.connect(str(db_path))
            _row = _conn.execute("SELECT MAX(created_at) FROM leads").fetchone()
            _conn.close()
            if _row and _row[0]:
                reference_date = str(_row[0])[:10]
        except Exception:
            reference_date = None
    sql, sql_error = generate_sql(question, reference_date=reference_date)
    if sql is None:
        error_msg = (
            sql_error
            if sql_error
            else "Could not generate SQL. Ensure LM Studio is running with the model loaded, or try rephrasing. Known questions work in demo mode."
        )
        return PipelineResult(
            success=False,
            question=question,
            sql=None,
            results=[],
            columns=None,
            error=error_msg,
            row_count=0,
            stage="sql_generated",
            entities=entities,
        )

    # Normalize: strip whitespace, ensure single statement
    sql = sql.strip().rstrip(";")

    # -------------------------------------------------------------------------
    # Stage 3: Guardrails (read-only, table whitelist)
    # -------------------------------------------------------------------------
    ok, err = validate_read_only(sql)
    if not ok:
        return PipelineResult(
            success=False,
            question=question,
            sql=sql,
            results=[],
            columns=None,
            error=f"Generated query rejected: {err}",
            row_count=0,
            stage="sql_validated",
            entities=entities,
        )
    ok, err = validate_tables(sql)
    if not ok:
        return PipelineResult(
            success=False,
            question=question,
            sql=sql,
            results=[],
            columns=None,
            error=f"Generated query rejected: {err}",
            row_count=0,
            stage="sql_validated",
            entities=entities,
        )

    # -------------------------------------------------------------------------
    # Stage 4: Database check
    # -------------------------------------------------------------------------
    if not db_path.exists():
        return PipelineResult(
            success=False,
            question=question,
            sql=sql,
            results=[],
            columns=None,
            error="Database not found. Run: python scripts/seed_data.py",
            row_count=0,
            stage="executed",
            entities=entities,
        )

    # -------------------------------------------------------------------------
    # Stage 5: Execute
    # -------------------------------------------------------------------------
    try:
        rows, columns, err = execute(sql, db_path=db_path)
    except Exception as e:
        return PipelineResult(
            success=False,
            question=question,
            sql=sql,
            results=[],
            columns=None,
            error=f"Execution failed: {str(e)}",
            row_count=0,
            stage="executed",
            entities=entities,
        )

    if err:
        return PipelineResult(
            success=False,
            question=question,
            sql=sql,
            results=[],
            columns=None,
            error=err,
            row_count=0,
            stage="executed",
            entities=entities,
        )

    return PipelineResult(
        success=True,
        question=question,
        sql=sql,
        results=rows,
        columns=columns or [],
        error=None,
        row_count=len(rows),
        stage="executed",
        entities=entities,
    )
