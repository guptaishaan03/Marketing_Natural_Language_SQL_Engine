"""Mechanical compiler (Component C4): Intent IR -> SQL, deterministically.

No LLM anywhere in this file. Given the same Intent and the same semantic
layer, it emits the same SQL every time — which is what makes its failures
debuggable and its successes auditable.

Join paths come from the semantic layer's join graph (breadth-first search
between the measure's table and every other table the intent touches).
Relative time windows anchor to MAX(<time field>) of the data, per the
semantic layer's reference-date rule.
"""
from __future__ import annotations

from collections import deque
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SEM = yaml.safe_load((ROOT / "semantic_layer.yaml").read_text())

ALIAS = {"affiliates": "a", "campaigns": "c", "clicks": "cl", "leads": "l",
         "conversions": "cv", "commissions": "cm", "revenue": "r"}


def _graph() -> dict[str, list[tuple[str, str, str]]]:
    g: dict[str, list[tuple[str, str, str]]] = {}
    for e in SEM["joins"]["edges"]:
        ft, fc = e["from"].split(".")
        tt, tc = e["to"].split(".")
        g.setdefault(ft, []).append((tt, e["from"], e["to"]))
        g.setdefault(tt, []).append((ft, e["from"], e["to"]))
    return g


GRAPH = _graph()


def join_path(src: str, dst: str) -> list[tuple[str, str, str]]:
    """BFS shortest join path; returns [(table, from_ref, to_ref), ...]."""
    if src == dst:
        return []
    seen = {src}
    q = deque([(src, [])])
    while q:
        node, path = q.popleft()
        for nxt, fr, to in GRAPH.get(node, []):
            if nxt in seen:
                continue
            p = path + [(nxt, fr, to)]
            if nxt == dst:
                return p
            seen.add(nxt)
            q.append((nxt, p))
    raise ValueError(f"no join path {src} -> {dst}")


def ref(field: str) -> str:
    t, c = field.split(".")
    return f"{ALIAS[t]}.{c}"


def literal(v) -> str:
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "(" + ", ".join(literal(x) for x in v) + ")"
    return "'" + str(v).replace("'", "''") + "'"


def where_clause(intent: dict) -> list[str]:
    out = []
    for f in intent.get("filters", []):
        r = ref(f["field"])
        if f["op"] == "is_null":
            out.append(f"{r} IS NULL")
        elif f["op"] == "is_not_null":
            out.append(f"{r} IS NOT NULL")
        elif f["op"] == "in":
            v = f["value"] if isinstance(f["value"], list) else [f["value"]]
            out.append(f"{r} IN {literal(v)}")
        else:
            out.append(f"{r} {f['op']} {literal(f['value'])}")
    t = intent.get("time")
    if t and t.get("window"):
        w = t["window"]
        if w["type"] == "relative_last_days":
            tbl = t["field"].split(".")[0]
            out.append(
                f"{ref(t['field'])} >= datetime((SELECT MAX({t['field'].split('.')[1]}) "
                f"FROM {tbl}), '-{w['days']} days')")
    return out


def joins_for(base: str, needed: set[str], left: set[str] | None = None) -> list[str]:
    """Emit JOIN clauses connecting base to every needed table."""
    left = left or set()
    clauses, joined = [], {base}
    for target in sorted(needed):
        if target == base or target in joined:
            continue
        for step_table, fr, to in join_path(base, target):
            if step_table in joined:
                continue
            ft, fc = fr.split(".")
            tt, tc = to.split(".")
            kind = "LEFT JOIN" if step_table in left else "JOIN"
            clauses.append(
                f"{kind} {step_table} {ALIAS[step_table]} "
                f"ON {ALIAS[ft]}.{fc} = {ALIAS[tt]}.{tc}")
            joined.add(step_table)
    return clauses


def tables_touched(intent: dict) -> set[str]:
    tabs = {intent["entity"]}
    m = intent["measure"]
    for key in ("field",):
        if m.get(key):
            tabs.add(m[key].split(".")[0])
    for side in ("numerator", "denominator"):
        if m.get(side, {}).get("field"):
            tabs.add(m[side]["field"].split(".")[0])
        for f in m.get(side, {}).get("filters", []):
            tabs.add(f["field"].split(".")[0])
    for f in intent.get("filters", []):
        tabs.add(f["field"].split(".")[0])
    for d in intent.get("dimensions", []):
        tabs.add(d["field"].split(".")[0])
    for h in intent.get("having", []):
        tabs.add(h["field"].split(".")[0])
    if intent.get("time"):
        tabs.add(intent["time"]["field"].split(".")[0])
    if m.get("kind") == "derived" and m.get("metric_ref") == "margin":
        tabs |= {"revenue", "commissions", "leads"}
    return tabs


def agg_expr(kind: str, field: str, distinct: bool = False) -> str:
    if kind == "count":
        return f"COUNT(DISTINCT {ref(field)})" if distinct else f"COUNT({ref(field)})"
    if kind == "sum":
        return f"SUM({ref(field)})"
    if kind == "avg":
        return f"AVG({ref(field)})"
    raise ValueError(kind)


def maybe_round(expr: str, m: dict) -> str:
    return f"ROUND({expr}, {m['round']})" if m.get("round") is not None else expr


def dim_expr(d: dict) -> str:
    if d.get("grain") == "month":
        return f"strftime('%Y-%m', {ref(d['field'])})"
    return ref(d["field"])


def compile_intent(intent: dict) -> str:  # noqa: C901 - templates are explicit by design
    if intent["status"] != "answerable":
        raise ValueError(f"cannot compile status={intent['status']}")
    m = intent["measure"]
    dims = intent.get("dimensions", [])

    # --- View shortcut: a precomputed view whose definitions already match.
    # The hint is only honoured when the intent's dimension and metric
    # actually map onto the view's columns; otherwise it is ignored and
    # the standard path compiles from base tables (per INTENT_IR.md).
    VIEW_MAP = {
        "v_affiliate_performance": (
            "affiliates", "name",
            {"funded_leads", "total_leads", "total_commission",
             "total_revenue", "cpa", "margin"}),
        "v_funnel_by_campaign": (
            "campaigns", "brand_name",
            {"clicks", "leads", "funded", "click_to_lead_pct",
             "lead_to_funded_pct"}),
    }
    view_spec = VIEW_MAP.get(intent.get("preferred_source") or "")
    if (view_spec and dims and m.get("metric_ref") in view_spec[2]
            and dims[0]["field"].split(".")[0] == view_spec[0]):
        # GUARD (bug found 2026-12-09): the shortcut is only safe when
        # the intent asks for EXACTLY what the view precomputes. The
        # first version silently DROPPED filters the view cannot express
        # (e.g. vertical='fintech') and ignored an ascending order —
        # a silent wrong answer. A filter is allowed only when the view
        # metric's own definition implies it (funded-derived metrics
        # imply leads.status='funded'). Anything else falls through to
        # the standard path, which compiles the same intent correctly
        # from base tables — the view is an optimisation, never a
        # semantic override.
        FUNDED_DERIVED = {"funded_leads", "total_commission",
                          "total_revenue", "cpa", "margin"}
        implied = ([{"field": "leads.status", "op": "=", "value": "funded"}]
                   if m.get("metric_ref") in FUNDED_DERIVED else [])
        filters_ok = all(f in implied for f in intent.get("filters", []))
        order_ok = all(o.get("by") == "measure"
                       and o.get("direction") == "desc"
                       for o in intent.get("order_by", []))
        if not (filters_ok and order_ok and not intent.get("time")
                and not intent.get("having")
                and not m.get("ranking_only")):
            view_spec = None
        else:
            view = intent["preferred_source"]
            dim_name = view_spec[1]
            measure_col = m.get("metric_ref")
            sql = f"SELECT {dim_name}, {measure_col} FROM {view}"
            sql += f" ORDER BY {measure_col} DESC"
            if intent.get("limit"):
                sql += f" LIMIT {intent['limit']}"
            return sql

    needed = tables_touched(intent)
    where = where_clause(intent)
    group = [dim_expr(d) for d in dims]

    # --- Derived metric: margin = revenue - commissions over leads.
    if m.get("kind") == "derived" and m.get("metric_ref") == "margin":
        base = "leads"
        expr = ("COALESCE(SUM(r.amount), 0) - COALESCE(SUM(cm.amount), 0)")
        expr = maybe_round(expr, m)
        sel = [dim_expr(d) for d in dims] + [f"{expr} AS margin"]
        joins = joins_for(base, needed - {"revenue", "commissions"},
                          left=set())
        joins += ["LEFT JOIN revenue r ON r.lead_id = l.lead_id",
                  "LEFT JOIN commissions cm ON cm.lead_id = l.lead_id"]
        sql = f"SELECT {', '.join(sel)} FROM leads l"
        if joins:
            sql += " " + " ".join(joins)
        if where:
            sql += " WHERE " + " AND ".join(where)
        if group:
            sql += " GROUP BY " + ", ".join(group)
        sql += " ORDER BY margin DESC"
        return sql

    # --- Ratios.
    if m.get("kind") == "ratio":
        num, den = m["numerator"], m["denominator"]
        if not dims:
            # Side filters MUST be honoured (holdout H04/H13 caught the
            # first version dropping them). A filter that lives on the
            # counted table goes inside that side's subquery; a filter on
            # another table forces the joined distinct-count form.
            def side_sql(side):
                tbl, col = side["field"].split(".")
                conds = [f"{f['field'].split('.')[1]} {f['op']} {literal(f['value'])}"
                         for f in side.get("filters", [])
                         if f["field"].split(".")[0] == tbl]
                sql = f"SELECT COUNT({col}) FROM {tbl}"
                if conds:
                    sql += " WHERE " + " AND ".join(conds)
                return sql
            all_filters = (num.get("filters", []) + den.get("filters", []))
            cross = any(f["field"].split(".")[0] not in
                        {num["field"].split(".")[0], den["field"].split(".")[0]}
                        or (f in num.get("filters", []) and
                            f["field"].split(".")[0] != num["field"].split(".")[0])
                        or (f in den.get("filters", []) and
                            f["field"].split(".")[0] != den["field"].split(".")[0])
                        for f in all_filters)
            if not cross:
                expr = (f"100.0 * ({side_sql(num)}) / ({side_sql(den)})")
                return (f"SELECT {maybe_round(expr, m)} AS "
                        f"{m.get('metric_ref', 'ratio')}")
            base = den["field"].split(".")[0]
            expr = (f"100.0 * COUNT(DISTINCT {ref(num['field'])}) "
                    f"/ COUNT(DISTINCT {ref(den['field'])})")
            sql = (f"SELECT {maybe_round(expr, m)} AS "
                   f"{m.get('metric_ref', 'ratio')} FROM {base} {ALIAS[base]}")
            j = joins_for(base, needed, left={num["field"].split(".")[0]})
            if j:
                sql += " " + " ".join(j)
            conds = [f"{ref(f['field'])} {f['op']} {literal(f['value'])}"
                     for f in all_filters]
            if conds:
                sql += " WHERE " + " AND ".join(conds)
            return sql
        num_tbl, den_tbl = num["field"].split(".")[0], den["field"].split(".")[0]
        if num_tbl == den_tbl:
            # Conditional-aggregation ratio on one table (e.g. lead->funded).
            base = num_tbl
            cond = " AND ".join(
                f"{ref(f['field'])} {f['op']} {literal(f['value'])}"
                for f in num.get("filters", [])) or "1=1"
            expr = (f"100.0 * SUM(CASE WHEN {cond} THEN 1 ELSE 0 END) "
                    f"/ COUNT({ref(num['field'])})")
            sel = [dim_expr(d) for d in dims] + [
                f"{maybe_round(expr, m)} AS {m.get('metric_ref', 'ratio')}"]
            sql = f"SELECT {', '.join(sel)} FROM {base} {ALIAS[base]}"
            j = joins_for(base, needed)
            if j:
                sql += " " + " ".join(j)
            if where:
                sql += " WHERE " + " AND ".join(where)
            sql += " GROUP BY " + ", ".join(group)
            sql += f" ORDER BY {m.get('metric_ref', 'ratio')} DESC"
            return sql
        # Distinct-count ratio across tables (e.g. click->lead by source):
        # base on the denominator table, LEFT JOIN the numerator side.
        base = den_tbl
        expr = (f"100.0 * COUNT(DISTINCT {ref(num['field'])}) "
                f"/ COUNT(DISTINCT {ref(den['field'])})")
        sel = [dim_expr(d) for d in dims] + [
            f"{maybe_round(expr, m)} AS {m.get('metric_ref', 'ratio')}"]
        sql = f"SELECT {', '.join(sel)} FROM {base} {ALIAS[base]}"
        j = joins_for(base, needed, left={num_tbl})
        if j:
            sql += " " + " ".join(j)
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " GROUP BY " + ", ".join(group)
        sql += f" ORDER BY {m.get('metric_ref', 'ratio')} DESC"
        return sql

    # --- Standard aggregate / list.
    base = (m.get("field") or f"{intent['entity']}.x").split(".")[0]
    if m["kind"] == "list":
        sel = [ref(f) for f in m.get("fields") or [m["field"]]]
        expr = None
    else:
        expr = maybe_round(agg_expr(m["kind"], m["field"],
                                    distinct=bool(m.get("distinct"))), m)
        # ranking_only (IR v1.3): the measure ranks but is not shown —
        # "which affiliate has the most funded leads? show just the name"
        # (holdout_v3 L06 returned an extra count column).
        if m.get("ranking_only") and dims:
            sel = [dim_expr(d) for d in dims]
        else:
            sel = [dim_expr(d) for d in dims] + [f"{expr} AS result"]
    j = joins_for(base, needed)
    # A list joined across a fan-out (one-to-many) duplicates the listed
    # entity (holdout H05); DISTINCT is the correct reading of "which X".
    distinct = "DISTINCT " if (m["kind"] == "list" and j) else ""
    sql = f"SELECT {distinct}{', '.join(sel)} FROM {base} {ALIAS[base]}"
    if j:
        sql += " " + " ".join(j)
    if where:
        sql += " WHERE " + " AND ".join(where)
    if group and m["kind"] != "list":
        sql += " GROUP BY " + ", ".join(group)
    for h in intent.get("having", []):
        agg = {"avg": "AVG", "sum": "SUM", "count": "COUNT"}[h["measure_kind"]]
        if h.get("value_ref"):
            tbl, col = h["field"].split(".")
            rhs = f"(SELECT AVG({col}) FROM {tbl})"
        else:
            rhs = literal(h["value"])
        sql += f" HAVING {agg}({ref(h['field'])}) {h['op']} {rhs}"
    for o in intent.get("order_by", []):
        if o.get("by") == "field" and o.get("field"):
            target = ref(o["field"])
        elif m["kind"] == "list" and o.get("by") != "measure":
            target = ref(m["field"])
        elif o["by"] == "measure" and expr:
            # ranking_only drops the result alias; order by the raw expr.
            target = expr if (m.get("ranking_only") and dims) else "result"
        else:
            target = dim_expr(dims[0]) if dims else "result"
        sql += f" ORDER BY {target} {o['direction'].upper()}"
    if intent.get("limit"):
        sql += f" LIMIT {intent['limit']}"
    return sql
