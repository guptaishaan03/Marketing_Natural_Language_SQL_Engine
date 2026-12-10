# Intent IR v1 — Component C2

The Intent is what a question *asks*, written in the semantic layer's
vocabulary, before any SQL exists. Every approach in the bake-off (compiler,
graph, agent, direct LLM) either produces this form or is scored against it.

Files:
- `intent_schema.json` — the formal schema (JSON Schema, version `intent/1`)
- `evals/intents_golden_v1.jsonl` — all 24 golden questions annotated by hand
  from their gold SQL; the ground truth C2 parsers are scored against
- `evals/validate_intents.py` — validator: shape + every field ref must exist
  in `semantic_layer.yaml`, ratios need numerator+denominator, relative time
  must anchor to the data reference date. Status: 24/24 valid.

## Shape (plain words)
- **status** — answerable / ambiguous / unanswerable. First-class outcomes:
  an ambiguous question is *flagged*, never silently guessed.
- **entity** — the main thing counted or measured (a semantic-layer table).
- **measure** — count / sum / avg / ratio / list / derived (a named metric
  from the semantic layer, e.g. margin). Ratios carry an explicit numerator
  and denominator, so "conversion rate" can never hide which ratio it is.
- **dimensions** — group-bys as `table.column`; a time dimension carries a
  grain (month/quarter/year).
- **filters** — `table.column`, operator, value. `is_null` is an operator,
  so "active with no end date" is expressible.
- **time** — the event-time column (from the semantic layer, not guessed)
  plus a window. Relative windows are always `anchor: data_reference`.
- **having** — post-aggregation conditions, incl. `value_ref` for
  "above average" style comparisons against a global aggregate.
- **order_by / limit** — by measure or dimension.
- **ambiguity** — for every contested term: the readings, which was chosen,
  and *why* (project definition / stated in the question / user clarification).
- **preferred_source** — optional hint that a precomputed view's definitions
  already match; the compiler may ignore it when they don't.

## Worked examples
- G04 "overall click-to-lead conversion rate" → ratio with numerator
  COUNT(leads), denominator COUNT(clicks), metric_ref click_to_lead_pct, and
  an ambiguity entry recording the three readings of "conversion rate" and
  the project definition as the basis for the choice.
- G12 "high-fraud (above 80)" → filter fraud_score > 80, with an ambiguity
  entry noting the project's >70 convention was *overridden by the question
  itself*. Explicit beats convention; the record shows both.
- G16 "last 30 days" → time window anchored to MAX(leads.created_at),
  never wall-clock now.

## Design decisions and their books
- **A declarative middle form between language and execution** — Kleppmann,
  *Designing Data-Intensive Applications*, Ch. 2 (Data Models and Query
  Languages): SQL itself is declarative over the relational model; the Intent
  is the same move one level up, so understanding can be checked without
  executing anything, and many compilers/approaches can target one form.
- **Versioned, evolution-safe format** — Kleppmann, DDIA Ch. 4 (Encoding and
  Evolution): `version: intent/1` from day one; changes must be additive so
  old annotated eval files keep validating (backward/forward compatibility).
- **Evaluate the layer, not just the system** — Chip Huyen, *Designing
  Machine Learning Systems*, Ch. 6 (Model Development and Offline
  Evaluation): scoring Intent field-by-field offline tells us *which layer*
  failed (understanding vs linking vs compiling) instead of one end-to-end
  number that hides the cause. This is also why the IR records the counted
  entity explicitly — it catches the "right number, wrong table" failure
  that execution accuracy alone missed in C1.

## What C2 deliberately does NOT do
- No SQL, no join paths, no dialect — that is C4 (compiler) and C3 (linking).
- No free-text reasoning in the form — if it isn't a field, it doesn't exist.
  New needs arrive as additive schema changes, not side channels.
- Slices (ambiguous/unanswerable/adversarial) annotate into this form next;
  adversarial is a safety-layer outcome (C6), not an intent status.

## Amendment v1.1 (2026-12-08, additive)
- `order_by` may now be `by: "field"` with a `field` ref — exposed by
  holdout H12 ("joined most recently" must order by join_date, not name).
  Old intents validate unchanged (DDIA Ch. 4 additive evolution, as designed).
- Recorded lesson from Phase 3: for ratio/derived measures, `entity` is a
  hint, not ground truth — numerator/denominator (or the metric) carry the
  semantics. Field-level scoring weights it accordingly from now on.
## Amendment v1.2 (2026-12-08, additive)
- `measure.fields` (array of refs) for kind=list — exposed by holdout_v2
  K03 ("leads with their status" needs two columns; v1 lists carried one).
  Parser use of it is validated on holdout_v3, not before.
## Amendment v1.3 (2026-12-09, additive)
- `measure.distinct` (boolean) — "how many distinct countries" needs
  COUNT(DISTINCT field); exposed by holdout_v3 L13.
- `measure.ranking_only` (boolean) — the measure ranks but is not a
  result column ("show just the name"); exposed by holdout_v3 L06.
- Parser discipline rules (not schema): ambiguity requires two readings
  that produce genuinely different SQL (L08 over-trigger); filter values
  copied exactly from layer domains, no synonym substitution, unmatched
  phrase -> ambiguous with candidate values (value-grounding class).
- Deterministic backstop: src/nl_to_sql/value_check.py snaps
  case/underscore variants to canonical domain values and flags
  ungrounded values before compilation.
- Gold-side lesson of the same day: holdout_v3's L05/L08 golds filtered
  on values that do not exist in the data ('organic_social',
  vertical='education'). Gold sets are now audited by
  evals/check_gold_values.py, wired into CI.
