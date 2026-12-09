"""Schema linking (Component C3): map a question to the schema elements it needs.

Two strategies, deliberately kept side by side so the bake-off (C5) can
measure the difference instead of assuming it:

- baseline: token overlap between the question and table/column names and
  their semantic-layer meanings (the classic string-match linker).
- semantic: baseline + the semantic layer's synonyms and business terms +
  value grounding (if the question mentions a value that lives in a
  column's domain — 'insurance', 'funded', 'paused' — that column is
  almost certainly involved) + metric membership (a named metric pulls in
  the columns its formula uses).

Output is a ranked list of table.column refs. The compiler (C4) and any
LLM approach consume the top of this ranking as their schema context.
Per Ishaan's innovation rule, embeddings/BERT-style linking is strategy
three in the bake-off; this module's interface (rank_columns(question))
is what it must beat.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SEM = yaml.safe_load((ROOT / "semantic_layer.yaml").read_text())

# Words that carry no linking signal.
STOP = {
    "how", "many", "much", "what", "is", "the", "a", "an", "our", "we", "did",
    "get", "got", "by", "each", "per", "for", "from", "in", "on", "of", "to",
    "all", "are", "have", "has", "with", "no", "versus", "vs", "which", "who",
    "currently", "total", "overall", "average", "most", "highest", "above",
    "last", "days", "day", "month", "months", "did", "show", "list", "give",
}

# Value aliases a user might say that are not the stored value.
VALUE_ALIASES = {
    "america": ("clicks", "geo_country", "US"),
    "american": ("clicks", "geo_country", "US"),
    "britain": ("clicks", "geo_country", "UK"),
    "british": ("clicks", "geo_country", "UK"),
}


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9_]+", text.lower()) if t not in STOP}


def _column_text(table: str, col: str, spec: dict) -> str:
    parts = [table, col, col.replace("_", " ")]
    if isinstance(spec, dict):
        parts.append(str(spec.get("meaning", "")))
    return " ".join(parts)


def _all_columns() -> list[tuple[str, str, dict]]:
    out = []
    for table, tspec in SEM["tables"].items():
        for col, cspec in tspec.get("columns", {}).items():
            out.append((table, col, cspec if isinstance(cspec, dict) else {}))
    return out


def _distinct_values(db_path: Path) -> dict[tuple[str, str], set[str]]:
    """Value domains for low-cardinality TEXT columns, from the real DB."""
    cache: dict[tuple[str, str], set[str]] = {}
    if not db_path.exists():
        return cache
    con = sqlite3.connect(db_path)
    try:
        for table, col, cspec in _all_columns():
            if str(cspec.get("type", "")).startswith("TEXT"):
                try:
                    rows = con.execute(
                        f"SELECT DISTINCT {col} FROM {table}").fetchall()
                except sqlite3.Error:
                    continue
                vals = {str(r[0]).lower() for r in rows if r[0] is not None}
                if 0 < len(vals) <= 40:
                    cache[(table, col)] = vals
    finally:
        con.close()
    return cache


def rank_columns(question: str, strategy: str = "semantic",
                 db_path: Path | None = None, top_k: int | None = None
                 ) -> list[tuple[str, float]]:
    """Return [(table.column, score)] ranked best-first."""
    q_tokens = _tokens(question)
    q_lower = question.lower()
    scores: dict[str, float] = {}

    def add(ref: str, s: float):
        scores[ref] = scores.get(ref, 0.0) + s

    for table, col, cspec in _all_columns():
        ref = f"{table}.{col}"
        overlap = len(q_tokens & _tokens(_column_text(table, col, cspec)))
        if overlap:
            add(ref, float(overlap))
        # Table name mentioned (singular/plural-insensitive).
        if table.rstrip("s") in q_lower or table in q_lower:
            add(ref, 0.5)

    if strategy == "semantic":
        # Synonyms + business terms from the semantic layer.
        for table, tspec in SEM["tables"].items():
            for syn in tspec.get("synonyms", []) or []:
                if syn.lower() in q_lower:
                    for col in tspec.get("columns", {}):
                        add(f"{table}.{col}", 0.4)
        for term, tspec in SEM.get("business_terms", {}).items():
            if term.replace("_", " ") in q_lower:
                for ref in tspec.get("lives_in", []) or []:
                    add(ref, 1.5)
        # Metric membership: naming a metric pulls in its formula's columns.
        metric_words = {
            "cpa": "cpa", "cost per acquisition": "cpa",
            "margin": "margin", "conversion rate": "click_to_lead_pct",
            "click-to-lead": "click_to_lead_pct", "click to lead": "click_to_lead_pct",
            "fraud rate": "fraud_rate",
        }
        formula_cols = {
            "cpa": ["commissions.amount", "leads.lead_id", "leads.status"],
            "margin": ["revenue.amount", "commissions.amount"],
            "click_to_lead_pct": ["leads.lead_id", "clicks.click_id"],
            "fraud_rate": ["leads.fraud_score"],
        }
        for phrase, metric in metric_words.items():
            if phrase in q_lower:
                for ref in formula_cols.get(metric, []):
                    add(ref, 1.5)
        # Value grounding: a mentioned domain value implicates its column.
        domains = _distinct_values(db_path or ROOT / "data" / "affiliati.db")
        for (table, col), vals in domains.items():
            for v in vals:
                if re.search(rf"\b{re.escape(v)}\b", q_lower):
                    add(f"{table}.{col}", 2.0)
        for alias, (table, col, _val) in VALUE_ALIASES.items():
            if alias in q_lower:
                add(f"{table}.{col}", 2.0)
        # Structural priors: a table in play implicates its primary key
        # (the default count target) and its display-name column (the
        # default grouping/listing target). Generic schema facts, not
        # per-question tuning.
        tables_in_play = {r.split(".")[0] for r in list(scores)}
        for table in tables_in_play:
            cols = SEM["tables"][table].get("columns", {})
            for col in cols:
                if col.endswith("_id") and col.startswith(table.rstrip("s")):
                    add(f"{table}.{col}", 1.0)
                if col in ("name", "brand_name"):
                    add(f"{table}.{col}", 1.0)

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    ranked = [(r, s) for r, s in ranked if s > 0]
    return ranked[:top_k] if top_k else ranked
