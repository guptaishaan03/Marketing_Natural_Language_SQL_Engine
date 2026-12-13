# Marketing NL-to-SQL Engine

Built under the owner's project ideology — own it end to end,
adoption is the bar, honest measured numbers with the method
attached: [docs/PROJECT_IDEOLOGY.md](docs/PROJECT_IDEOLOGY.md).

[![CI](https://github.com/guptaishaan03/Marketing_Natural_Language_SQL_Engine/actions/workflows/ci.yml/badge.svg)](https://github.com/guptaishaan03/Marketing_Natural_Language_SQL_Engine/actions/workflows/ci.yml)

Natural-language questions over a performance-marketing database
(affiliates, campaigns, clicks, leads, conversions, commissions,
revenue), answered with SQL you can inspect — built twice: first as a
demo, then rebuilt as a layered system after an audit showed the demo's
evaluation was measuring memorisation.

## The rebuild (current architecture)

The LLM never writes SQL. It writes a structured **Intent**, and
deterministic code does the rest:

```
question
  -> LLM intent parser (Groq gpt-oss-120b) -> Intent IR (versioned JSON)
  -> value_check: filter values snapped/flagged against MEASURED domains
  -> mechanical compiler (no LLM): join-path search over a semantic layer
  -> SQLite, execution-scored against gold SQL everywhere
```

Key pieces: `semantic_layer.yaml` (measured schema, joins, metric
definitions, business terms — every fact labelled by source),
`intent_schema.json` (the IR; additive-only evolution, v1.3),
`src/nl_to_sql/linking.py` (schema linking), `src/nl_to_sql/compiler.py`,
`src/nl_to_sql/value_check.py`. Design write-up: `ARCHITECTURE.md`.

## Measured results (all reproducible from this repo)

| Evaluation | Score |
|---|---|
| Golden set (24 q, decontaminated), end-to-end | **100%** |
| Held-out sets written after each prompt freeze | 93.8% · 92.9% · 78.6% |
| Schema linking recall@10 (semantic layer vs token baseline) | 0.986 vs 0.875 |
| Spider (real benchmark, 127 q, direct-LLM baseline) | 86.6% execution accuracy |
| BIRD (real benchmark, 60 q, direct-LLM baseline) | 61.7% execution accuracy |

The held-out sets exist because the first 100% was meaningless: the
original eval overlapped the demo's few-shot examples almost exactly.
Each holdout round since has converted unknown failure classes into
named, fixed ones — including two errors found in the *gold answers
themselves* (filter values that don't exist in the data), now guarded
by `evals/check_gold_values.py` in CI. Full evidence and failure
attribution: `BENCHMARK_RESULTS.md`. Public benchmark scores are
comparative, never absolute truth — some published gold queries are
themselves debatable.

## Run it

```bash
pip install -r requirements.txt pytest pyyaml jsonschema
python scripts/seed_data.py            # deterministic seeded DB (sha-verified)
python -m pytest -q                    # 64 tests
python evals/scorer.py --candidates evals/candidates_compiler.jsonl
python evals/check_gold_values.py      # audit gold sets for phantom values
```

CI runs all of the above plus score-regression floors for every
held-out set on every push.

## Legacy demo

The original pipeline (LLM writes SQL directly, LM Studio, guardrailed
executor, FastAPI/Streamlit surfaces) is still in `src/nl_to_sql/`
(`pipeline.py`, `llm.py`, `executor.py`) and described in
`ARCHITECTURE.md`. It works — it just isn't the part worth trusting,
which is what the rebuild is about.
