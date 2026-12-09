# Phase 3 — First Bake-off Result (2026-12-08)

Approach A5+A1 hybrid: **Groq gpt-oss-120b writes the Intent; the C4
mechanical compiler writes the SQL.** Runner: `evals/run_intent_parser.py`
(resume-safe, raw replies cached; few-shot = 3 questions NOT in the golden
set; the parser sees the semantic layer, never the gold intents/SQL).

## Iteration 1 — 70.8% end-to-end (17/24), clean subset 73.7%
Field-level intent accuracy: filters/time/limit/measure-kind 100%,
entity 83.3%, dimensions 75.0%.
Error attribution: 6 of 7 failures were ONE habit — grouping/listing by
ID columns (campaign_id, affiliate_id) instead of display names
(brand_name, name). The 7th was a rounding convention (avg
time_on_page: model 2dp vs gold 1dp).

## Fix (system-level, not per-question)
- `display_column` added to the semantic layer (affiliates.name,
  campaigns.brand_name) + a parser rule: group/list/rank by the display
  column, never the ID, unless IDs are asked for.
- Rounding conventions stated in the parser rules (2dp generally,
  time_on_page_sec averages 1dp).
- Also fixed en route: the Groq free tier 429'd on the full 12k-char
  semantic layer repeated per call — the parser prompt now carries a
  compact rendering (all tables/columns/value domains/metric formulas +
  the answer-changing rules). The full layer remains the contract for
  the local layers (C3/C4). And the compiler's view shortcut now ignores
  a preferred_source hint whose dimension/metric don't map onto the view
  (a real robustness bug the model's G05 output exposed).

## Iteration 2 — 100.0% end-to-end (24/24), clean subset 100% (19/19)
Field-level: dimensions/filters/time/limit/measure-kind/measure-field
all 100%. Entity "accuracy" fell to 75% while execution rose to 100% —
inspection shows the entity label is genuinely ill-defined for ratio and
derived questions (G04: is the entity leads or clicks? The numerator and
denominator carry the semantics, and both were right). Lesson recorded:
entity should be treated as a hint, not scored ground truth, for
ratio/derived measures. INTENT_IR.md should be amended when the schema
next revs (additive change only, per the evolution rule).

## The honest caveat (read before quoting 100%)
Iteration 2's prompt was improved using iteration 1's failures **on these
same 24 questions**. The display-column rule is general, but 24/24 on a
set the system was tuned against is not proof of generalisation — it is
the same trap as the original memorisation eval, one level up.
**Required next validation before any general claim:** a held-out set of
unseen questions (new hand-written questions + a Spider/BIRD subset
adapted to this schema family), run with the frozen iteration-2 prompt.
Artifacts kept for both iterations under evals/results/ (*_v1, *_v2).
