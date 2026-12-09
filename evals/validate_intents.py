#!/usr/bin/env python3
"""Validate Intent IR files against intent_schema.json + semantic_layer.yaml.

Checks beyond JSON Schema (which only checks shape):
- every field ref is table.column and exists in the semantic layer
- entity is a real table; metric_ref is a real metric
- ratio measures carry numerator + denominator; derived carries metric_ref
- relative time windows are anchored to data_reference (never wall-clock)
- ambiguous status carries at least one ambiguity entry; unanswerable
  carries a reason
Usage: python evals/validate_intents.py [intents.jsonl]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    import yaml
    from jsonschema import Draft202012Validator
except ImportError as e:  # pragma: no cover
    print(f"missing dependency: {e.name} (pip install pyyaml jsonschema)")
    sys.exit(2)


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "evals" / "intents_golden_v1.jsonl"
    schema = json.loads((ROOT / "intent_schema.json").read_text())
    sem = yaml.safe_load((ROOT / "semantic_layer.yaml").read_text())
    tables = {t: set(c) for t, c in
              ((t, d.get("columns", {})) for t, d in sem["tables"].items())}
    metrics = set(sem["metrics"].keys()) | {"funded_leads", "total_leads"}
    views = set(sem["views"].keys())

    validator = Draft202012Validator(schema)
    errors = []

    def check_ref(ref, where):
        if "." not in ref:
            errors.append(f"{where}: '{ref}' is not a table.column ref")
            return
        t, c = ref.split(".", 1)
        if t not in tables:
            errors.append(f"{where}: unknown table '{t}'")
        elif c not in tables[t]:
            errors.append(f"{where}: '{ref}' — column not in semantic layer")

    n = 0
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        n += 1
        it = json.loads(line)
        where = it.get("id", f"line {n}")
        for err in validator.iter_errors(it):
            errors.append(f"{where}: schema: {err.message} at {list(err.path)}")
        if it.get("entity") not in tables:
            errors.append(f"{where}: entity '{it.get('entity')}' not a table")
        m = it.get("measure", {})
        if m.get("field"):
            check_ref(m["field"], where)
        for f in m.get("fields", []):
            check_ref(f, where)
        if m.get("kind") == "ratio" and not (m.get("numerator") and m.get("denominator")):
            errors.append(f"{where}: ratio needs numerator + denominator")
        if m.get("kind") == "derived" and not m.get("metric_ref"):
            errors.append(f"{where}: derived needs metric_ref")
        if m.get("metric_ref") and m["metric_ref"] not in metrics:
            errors.append(f"{where}: unknown metric_ref '{m['metric_ref']}'")
        for f in it.get("filters", []):
            check_ref(f["field"], where)
        for d in it.get("dimensions", []):
            check_ref(d["field"], where)
        for h in it.get("having", []):
            check_ref(h["field"], where)
        for o in it.get("order_by", []):
            if o.get("by") == "field":
                if not o.get("field"):
                    errors.append(f"{where}: order_by by=field but no field given")
                else:
                    check_ref(o["field"], where)
        t = it.get("time")
        if t:
            check_ref(t["field"], where)
            w = t.get("window") or {}
            if w.get("type") == "relative_last_days" and w.get("anchor") != "data_reference":
                errors.append(f"{where}: relative window not anchored to data_reference")
        if it.get("status") == "ambiguous" and not it.get("ambiguity"):
            errors.append(f"{where}: status ambiguous but no ambiguity entry")
        if it.get("status") == "unanswerable" and not it.get("unanswerable_reason"):
            errors.append(f"{where}: status unanswerable but no reason")
        if it.get("preferred_source") and it["preferred_source"] not in views:
            errors.append(f"{where}: unknown view '{it['preferred_source']}'")

    if errors:
        print(f"FAIL ({len(errors)} errors in {n} intents):")
        for e in errors:
            print(" -", e)
        return 1
    print(f"OK: {n} intents valid against Intent IR v1 + semantic layer")
    return 0


if __name__ == "__main__":
    sys.exit(main())
