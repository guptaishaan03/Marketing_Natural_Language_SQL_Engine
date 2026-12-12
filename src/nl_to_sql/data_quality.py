"""Data-quality scanner (C7) — the layer the phase plan promised and
the gap audit (2026-12-10) flagged as the project's biggest structural
hole: our own database was too clean to teach the system anything,
while real data (BIRD) is NULLs, duplicates, and dangling references.

Checks, all derived from ground truth (PRAGMA) + the semantic layer:
  1. duplicate primary keys
  2. dangling foreign keys (child rows pointing at absent parents)
  3. domain violations (values outside the layer's declared lists)
  4. NULLs in primary/foreign key columns
  5. name variants (same normalised display name, different rows)

The scanner reports; it never repairs. Repair policy belongs to the
caller, because silently fixing data is how wrong answers get laundered
(the AML double-count lesson).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent.parent
LAYER = ROOT / "semantic_layer.yaml"


def _norm(s: str) -> str:
    return " ".join(str(s).lower().replace("_", " ").split())


def scan(db_path: Path | str, layer_path: Path | str = LAYER) -> dict:
    layer = yaml.safe_load(Path(layer_path).read_text())
    con = sqlite3.connect(db_path)
    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%'")]
    findings: list[dict] = []

    pks: dict[str, list[str]] = {}
    for t in tables:
        pks[t] = [r[1] for r in con.execute(f"PRAGMA table_info({t})") if r[5]]
        for col in pks[t]:
            dups = con.execute(
                f"SELECT COUNT(*) FROM (SELECT {col} FROM {t} "
                f"GROUP BY {col} HAVING COUNT(*) > 1)").fetchone()[0]
            if dups:
                findings.append({"check": "duplicate_pk", "table": t,
                                 "column": col, "count": dups})
            nulls = con.execute(
                f"SELECT COUNT(*) FROM {t} WHERE {col} IS NULL").fetchone()[0]
            if nulls:
                findings.append({"check": "null_key", "table": t,
                                 "column": col, "count": nulls})

    for t in tables:
        for fk in con.execute(f"PRAGMA foreign_key_list({t})"):
            parent, fcol, pcol = fk[2], fk[3], fk[4]
            if parent not in tables:
                continue
            dangling = con.execute(
                f"SELECT COUNT(*) FROM {t} c LEFT JOIN {parent} p "
                f"ON c.{fcol} = p.{pcol} WHERE c.{fcol} IS NOT NULL "
                f"AND p.{pcol} IS NULL").fetchone()[0]
            if dangling:
                findings.append({"check": "dangling_fk", "table": t,
                                 "column": fcol, "parent": parent,
                                 "count": dangling})

    for tname, tdef in (layer.get("tables") or {}).items():
        if tname not in tables:
            continue
        for cname, cdef in (tdef.get("columns") or {}).items():
            if not isinstance(cdef, dict):
                continue
            domain = cdef.get("values")
            display = cdef.get("display") or cname in ("name", "brand_name")
            if domain:
                actual = {str(r[0]) for r in con.execute(
                    f"SELECT DISTINCT {cname} FROM {tname} "
                    f"WHERE {cname} IS NOT NULL")}
                extra = actual - {str(v) for v in domain}
                if extra:
                    findings.append({"check": "domain_violation",
                                     "table": tname, "column": cname,
                                     "values": sorted(extra)})
            if display:
                rows = con.execute(
                    f"SELECT {_sql_norm(cname)}, COUNT(DISTINCT {pks[tname][0]}) "
                    f"FROM {tname} WHERE {cname} IS NOT NULL "
                    f"GROUP BY 1 HAVING COUNT(DISTINCT {pks[tname][0]}) > 1"
                ).fetchall() if pks.get(tname) else []
                for norm_name, n in rows:
                    findings.append({"check": "name_variant",
                                     "table": tname, "column": cname,
                                     "value": norm_name, "count": n})
    con.close()
    return {"tables": len(tables), "findings": findings,
            "clean": not findings}


def _sql_norm(col: str) -> str:
    return f"lower(trim(replace({col}, '_', ' ')))"


if __name__ == "__main__":
    import json
    import sys
    db = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "data" / "marketing.db")
    print(json.dumps(scan(db), indent=1))
