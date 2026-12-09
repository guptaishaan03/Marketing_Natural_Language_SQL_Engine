# C3 + C4 Results (2026-12-08)

## C3 — Schema linking (`src/nl_to_sql/linking.py`, `evals/run_linking_eval.py`)
Gold = columns required by the annotated intents (not the gold SQL).
Same 24 questions, both strategies:

| strategy | recall@5 | recall@10 | precision@5 |
|---|---|---|---|
| baseline (token overlap) | 0.674 | 0.875 | 0.311 |
| semantic (semantic layer: synonyms, business terms, metric membership, value grounding, structural priors) | 0.938 | 0.986 | 0.425 |

- One remaining top-10 miss: G09 `commissions.amount` ("how much commission
  did each affiliate earn" — the word 'amount' never appears). Recorded, not
  tuned away: a singularisation tweak was tried, made overall recall worse,
  and was reverted. Overfitting the linker to 24 questions would repeat the
  memorisation mistake this project was rebuilt to escape.
- Embeddings/BERT-style linking remains a bake-off strategy (C5); it must
  beat 0.986 recall@10 to earn its complexity.

## C4 — Mechanical compiler (`src/nl_to_sql/compiler.py`)
Intent IR -> SQL with no LLM. Join paths by BFS over the semantic layer's
join graph; ratios as conditional aggregation or distinct-count templates;
derived metrics from the semantic layer; relative time anchored to
MAX(time field); view shortcut only when the view's definitions match.

**Result: execution accuracy 100% (24/24), clean subset 100% (19/19)**
via the existing scorer on `evals/candidates_compiler.jsonl`.
First run was 23/24 — a list-ordering bug (G02), fixed in the compiler's
order-by template, not in the test.

**Honest scope of that number:** the intents were hand-annotated from the
gold SQL, so 100% proves the Intent->SQL layer is correct and complete for
these question shapes. It says nothing yet about NL->Intent, which is
where the approaches in the bake-off (LLM parser, agent, hybrid) compete.
End-to-end accuracy = parser accuracy x this compiler's accuracy, and the
parser is the hard part. That is Phase 3's question, measured, not assumed.

Tests: `tests/test_compiler_linking.py` — 6 passed (determinism, refusal to
compile ambiguous/unanswerable intents, data-anchored time, execution on
the seeded DB, linker sanity). Existing suite still 46 passed.
