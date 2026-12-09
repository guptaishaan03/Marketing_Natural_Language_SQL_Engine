#!/usr/bin/env python3
"""Linking eval (C3): can the linker find the columns a question actually needs?

Gold needed-columns come from the annotated intents (measure, filters,
dimensions, time, having) — NOT from the gold SQL, so this scores the
linker, not the parser. Reports recall@k and mean precision@k for the
baseline and semantic strategies on the same 24 questions.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from nl_to_sql.linking import rank_columns  # noqa: E402


def needed(intent: dict) -> set[str]:
    refs = set()
    m = intent["measure"]
    if m.get("field"):
        refs.add(m["field"])
    for side in ("numerator", "denominator"):
        if m.get(side, {}).get("field"):
            refs.add(m[side]["field"])
        for f in m.get(side, {}).get("filters", []):
            refs.add(f["field"])
    for f in intent.get("filters", []):
        refs.add(f["field"])
    for d in intent.get("dimensions", []):
        refs.add(d["field"])
    for h in intent.get("having", []):
        refs.add(h["field"])
    if intent.get("time"):
        refs.add(intent["time"]["field"])
    return refs


def main() -> int:
    intents = [json.loads(l) for l in
               (ROOT / "evals" / "intents_golden_v1.jsonl").read_text().splitlines() if l.strip()]
    for strategy in ("baseline", "semantic"):
        for k in (5, 10):
            rec, prec = [], []
            for it in intents:
                gold = needed(it)
                got = [r for r, _ in rank_columns(it["question"], strategy=strategy, top_k=k)]
                hit = len(gold & set(got))
                rec.append(hit / len(gold) if gold else 1.0)
                prec.append(hit / len(got) if got else 0.0)
            print(f"{strategy:9s} top-{k:<2d}  recall {sum(rec)/len(rec):.3f}   precision {sum(prec)/len(prec):.3f}")
    # Per-question misses for the semantic strategy at top-10, for the record.
    print("\nsemantic top-10 misses:")
    any_miss = False
    for it in intents:
        gold = needed(it)
        got = {r for r, _ in rank_columns(it["question"], strategy="semantic", top_k=10)}
        miss = gold - got
        if miss:
            any_miss = True
            print(f"  {it['id']}: missed {sorted(miss)}")
    if not any_miss:
        print("  none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
