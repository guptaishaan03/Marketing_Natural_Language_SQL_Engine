"""Deterministic value grounding for parsed intents (C6 validation).

The LLM parser proposes filter values; this module checks every value
against the semantic layer's measured domains BEFORE the compiler runs:

- exact match            -> ok
- case/space-normalised  -> snapped to the canonical value (repair logged)
- no match               -> flagged UNGROUNDED (never silently passed)

Motivation, all measured: Spider's 'French' vs 'France'; holdout_v3's
gold auditing found the same class on the gold side. Values are data,
not prose — the layer is the contract (DDIA Ch. 2: derive from the
source of truth, don't let each consumer invent its own copy).

Returns (intent, repairs, flags); the input intent is not mutated.
"""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
_LAYER = None


def _domains() -> dict:
    global _LAYER
    if _LAYER is None:
        sem = yaml.safe_load((ROOT / "semantic_layer.yaml").read_text())
        out = {}
        for t, spec in sem["tables"].items():
            for c, cs in spec.get("columns", {}).items():
                vals = cs.get("values") or cs.get("values_measured")
                if vals:
                    out[f"{t}.{c}"] = [str(v) for v in vals]
        _LAYER = out
    return _LAYER


def _norm(s: str) -> str:
    return " ".join(str(s).strip().lower().replace("_", " ").split())


def check_intent(intent: dict) -> tuple[dict, list, list]:
    doms = _domains()
    out = copy.deepcopy(intent)
    repairs, flags = [], []

    def visit(filters, where):
        for f in filters or []:
            ref = f.get("field", "")
            if ref not in doms:
                continue
            domain = doms[ref]
            values = f["value"] if isinstance(f.get("value"), list) else [f.get("value")]
            if not all(isinstance(v, str) for v in values):
                # a number can never match a text domain — flag it
                # instead of silently passing it through (probe P1)
                for v in values:
                    if not isinstance(v, str):
                        flags.append({"where": where, "field": ref,
                                      "value": v, "domain": domain})
                continue
            snapped = []
            for v in values:
                if v in domain:
                    snapped.append(v)
                    continue
                snap = next((d for d in domain if _norm(d) == _norm(v)), None)
                if snap is not None:
                    repairs.append({"where": where, "field": ref,
                                    "from": v, "to": snap})
                    snapped.append(snap)
                else:
                    flags.append({"where": where, "field": ref, "value": v,
                                  "domain": domain})
                    snapped.append(v)
            f["value"] = snapped if isinstance(f.get("value"), list) else snapped[0]

    visit(out.get("filters"), "filters")
    m = out.get("measure") or {}
    for side in ("numerator", "denominator"):
        if isinstance(m.get(side), dict):
            visit(m[side].get("filters"), f"measure.{side}")
    for h in out.get("having") or []:
        pass  # having compares numbers, not domain values
    return out, repairs, flags
