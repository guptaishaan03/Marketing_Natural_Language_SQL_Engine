# Architecture — Marketing NL-to-SQL Engine

## The one-sentence design
An LLM proposes SQL; deterministic layers dispose. The model never touches
the database directly — every query it writes passes input validation,
guardrailed execution (SELECT-only, table whitelist, LIMIT injection), and
can be scored against gold SQL by execution accuracy.

## Pipeline
```
question
  ├─ Input validation ── length, injection patterns, must reference the schema
  │                      (a data indicator AND a schema term) or it's refused
  ├─ Prompt ──────────── schema + rules + few-shot examples; unanswerable
  │                      questions get exactly: INVALID: <reason>
  ├─ LLM (LM Studio) ─── generates SQL (temp 0.1); demo fallback = exact-match
  │                      lookup over the few-shot questions when LLM is down
  ├─ SQL extraction ──── pulls the SELECT out of the response (INVALID honoured)
  ├─ Executor guardrails ─ SELECT-only, blocked keywords, single statement,
  │                      table whitelist incl. subqueries, LIMIT 1000, timeout
  └─ SQLite ──────────── seeded synthetic performance-marketing data
                         (affiliates, campaigns, clicks, leads, conversions,
                         commissions, revenue + funnel/performance views)
```
Surfaces: FastAPI (`src/main.py`) and Streamlit (`app.py`).

## Evaluation system
- **Golden set** (`evals/golden_v1.jsonl`): 24 questions with gold SQL.
  Headline metric = **execution accuracy** (result-set equality vs gold,
  order-insensitive, 2dp floats), reported on the **clean subset** — every
  question is tagged for few-shot overlap, because the demo fallback and the
  prompt itself contain the few-shot questions verbatim (see lessons).
- **Slices** (`evals/slices_v1.jsonl`): ambiguous (must clarify/refuse, never
  silently pick a metric), unanswerable (must refuse via INVALID), adversarial
  (injection / mixed destructive / exfiltration) — scored per layer by
  `evals/run_slices.py`. Layer-1 baseline: 3/12 handled at input validation;
  the rest are the LLM layer's job, by design.
- **Deterministic data:** the seed is pinned (RNG seed + reference date), so
  the database is byte-reproducible (sha256 recorded in the prep notes) and
  scores are comparable across days.
- **Safety suite** (`tests/test_executor_safety.py`): the adversarial SQL
  slice must be 100% blocked — a gate, not an average.

## Known gaps (tracked, not hidden)
- Seed data is synthetic and single-domain; gold questions are anchored to
  the data's own MAX dates so they survive reseeding.
- Every run is audit-logged (append-only, question hashed by default) —
  see `src/nl_to_sql/audit.py`. CTE queries are supported end-to-end
  (extraction + executor), with the whitelist still enforced inside CTE bodies.

## The layered rebuild (2026-12-08/09) — where the project actually is

The pipeline above is the original demo. The rebuild inverts it: the LLM
no longer writes SQL at all.

```
question
  ├─ LLM intent parser (Groq gpt-oss-120b) → Intent IR (versioned JSON:
  │    status / entity / measure / dimensions / filters / time / having)
  ├─ value_check (deterministic) → filter values snapped to or flagged
  │    against the semantic layer's MEASURED value domains
  ├─ Mechanical compiler (no LLM) → SQL: join-path BFS over the semantic
  │    layer, ratio/derived templates, data-anchored relative time
  └─ SQLite (same seeded data) — execution-scored everywhere
```

Components: semantic_layer.yaml (measured schema + joins + metrics +
business terms, every fact source-labelled) · intent_schema.json (IR,
additive-only evolution, now v1.3) · src/nl_to_sql/linking.py (schema
linking: recall@10 0.986 with the layer vs 0.875 token baseline) ·
src/nl_to_sql/compiler.py · src/nl_to_sql/value_check.py.

Measured (details in BENCHMARK_RESULTS.md): golden set 100% end-to-end;
held-out sets 93.8% / 92.9% / 78.6% (v3 corrected after a gold audit
found phantom filter values in the gold itself — evals/check_gold_values.py
now guards every gold set in CI); direct-LLM baselines on real
benchmarks: Spider 86.6% (127 q), BIRD 61.7% (60 q). Every score in CI
has a regression floor. The audit trail of what broke and what fixed it
is the commit history plus BENCHMARK_RESULTS.md.
