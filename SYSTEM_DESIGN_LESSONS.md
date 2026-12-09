# System Design Lessons — Marketing NL-to-SQL Engine
Format: component → principle → what was built → what broke / the lesson.

## 1. The demo fallback — an eval that measures memorisation is worse than none
- **Principle:** If any part of the system can answer eval questions without
  the capability being tested, the eval measures that part.
- **Found:** The LLM module falls back to an exact-match lookup over the
  prompt's few-shot examples — and the original 20-question eval bank was
  nearly identical to the few-shot list. The old eval could score ~100% with
  the LLM switched off.
- **Lesson:** Decontaminate like it's a benchmark paper: tag every eval
  question for overlap with anything the system has memorised (few-shot,
  fallback tables, docs), replace exact matches, and report the clean subset
  as the headline. Two of my first 24 golden questions were exact few-shot
  matches — caught only because I went looking.

## 2. Table matching is not correctness
- **Principle:** Score the answer, not the shape of the attempt.
- **Built:** Execution accuracy — run gold and candidate SQL on the same
  database, compare result sets. The old eval scored expected *table names*;
  a query can name every right table and still answer the wrong question
  (wrong aggregation, wrong filter, wrong join).
- **Proof:** three plausible-but-wrong mutations dropped the scorer from
  100% to 87.5% while naming mostly-correct tables.

## 3. Defence in depth means each layer is tested separately
- **Principle:** Layered guardrails only count if each layer's contract is
  verified on its own — otherwise one layer's hole hides behind another's.
- **Built:** Input validation (injection patterns, schema-term requirement),
  executor guardrails (SELECT-only, whitelist, LIMIT), and a slice runner
  that scores them per layer. Baseline: input validation alone handles 3/12
  hard-slice items; the design intent is that the LLM's INVALID protocol and
  the executor catch the rest — each claim now has a test pointed at it.
- **Lesson:** "The system blocked it" is not a safety property. "Layer 1
  blocks these classes, layer 3 blocks those" is.

## 4. Determinism is a feature you have to hunt for
- **Principle:** An eval on drifting data produces drifting scores, and
  drifting scores produce imaginary regressions and imaginary fixes.
- **What broke:** The seed used unseeded randomness and wall-clock dates —
  and even after pinning both, hashes still differed: revenue rows were
  stamped by a schema `DEFAULT (datetime('now'))` the insert never set.
  Three layers of nondeterminism, each invisible until the previous was fixed.
- **Lesson:** Prove reproducibility with hashes across runs, don't assume it
  from reading the code. Byte-identical output is the test.

## 5. Refusal is a capability, not a failure mode
- **Principle:** For a data tool, the dangerous answers are the confident
  wrong ones — a refused question costs nothing, a hallucinated column
  costs trust.
- **Built:** An INVALID protocol in the prompt, an unanswerable slice
  (including a PII trap: lead email addresses that don't exist in the
  schema), and ambiguous questions scored as correct only when the system
  clarifies or refuses instead of silently choosing a metric.
- **Lesson:** "Best campaigns" has at least three defensible meanings.
  A system that picks one silently is wrong two times out of three and
  never tells you.

## 6. A known gap belongs in the test suite, marked as expected-fail
- **Principle:** Documented limitations rot; executable ones don't.
- **Done:** CTE queries were rejected at two layers — the safety suite
  carried a strict-xfail test for it, so the suite went red the day the
  fix landed and forced the marker (and this lesson) to be revisited.
- **Resolution:** the fix was structural, not a prompt tweak (Bretton:
  prompting is not enforcement) — the extractor now starts at WITH when a
  CTE precedes the SELECT, the read-only check accepts CTEs ending in
  SELECT, and table validation subtracts CTE-defined names while still
  blocking a CTE whose body reads a disallowed table. The xfail became
  three real tests: CTE executes, CTE-over-sqlite_master blocked,
  CTE-ending-in-DELETE blocked.

## 8. Relative dates must anchor to the data's clock, not the wall clock
- **Principle:** A canonical reference ("today") is a computed value like any
  other — assumed context drifts, computed context doesn't.
- **Found:** The prompt taught the model `datetime('now')` for "last week" —
  correct on seed day, silently emptier every day after, as the data's range
  fell behind real time. Nothing errors; the answers just decay.
- **Fix:** The pipeline computes the dataset's reference date (MAX lead
  timestamp) and the prompt states it explicitly: "for this dataset, 'today'
  is X — interpret every relative date against that date." Gold questions
  were already written this way; now the product is too.
- **Lesson:** Time is an input. Systems that treat it as ambience get
  time-bomb bugs that no test catches on the day they're written.

## 7. The record is the product — audit every run, not just the good ones
- **Principle:** A system that can't say what it did can't be trusted with
  what it does next.
- **Built:** An append-only audit log for pipeline runs (question hash —
  raw question not stored by default — generated SQL, stage reached,
  success, row count, error). Refusals and failures leave rows too; a log
  of only successes is marketing, not a record. Logging failures never
  block a response.
