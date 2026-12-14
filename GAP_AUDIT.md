# Gap audit — where this project is lacking (2026-12-10)

Meticulous pass over the whole project: evaluation, data, system,
research alignment. Severity = how much the gap can mislead or limit.
Status after this pass in brackets.

## Evaluation coverage
1. **Linking eval is n=24.** recall@10 0.986 rests on the golden set
   only — a handful of questions per table. A linking regression on
   other shapes would be invisible. [OPEN — needs a larger annotated
   set; Spider/BIRD linking could be derived from gold SQL at scale.]
2. **Benchmark breadth.** Spider = 3 of 20 dev databases (the easier
   ones); BIRD = 60 of 1,534 dev questions; Spider 2.0 untouched.
   Scores are comparative evidence, not coverage claims — the docs
   say so, but the gap stands. [PARTLY OPEN — harder Spider DBs and
   the CHESS/MAC-SQL adoptions are queued measurements.]
3. **Slices were designed Dec 8, first run Dec 10.** Status behaviour
   (ambiguous/unanswerable/adversarial) went unmeasured for two days
   while SQL accuracy got five rounds. [CLOSED — run_slices_ir.py.]
4. **No latency or cost numbers anywhere.** DMLS basics: a system
   whose only cost is an LLM call should report per-question latency
   and token spend. The runners don't even time calls. [CLOSED
   2026-12-12 — both runners now report live-call count, mean, p95
   and total seconds alongside every score.]

## Data realism
5. **Own database is too clean.** No NULLs in measured columns, no
   duplicate ids, no name variants, no drift — while the project's own
   data-quality rule (and BIRD's NULL/string crash of our scorer)
   says real data is the opposite. The C7 data-quality layer from the
   phase plan was never built. [SCANNER BUILT 2026-12-12 —
   src/nl_to_sql/data_quality.py checks duplicate PKs, dangling FKs,
   domain violations, NULL keys, name variants; clean on the seeded
   DB and proven against planted corruption (tests). Ask-time
   wiring CLOSED 2026-12-13: answers now carry data-quality
   warnings for any finding on a table the answer reads.]
6. **Single domain.** Everything is performance marketing. Spider and
   BIRD partially cover generality; the IR's metric machinery
   (ratios, funded-gateway) is domain-shaped by design and would need
   re-grounding elsewhere. [KNOWN LIMITATION — documented, accepted.]

## System completeness
7. **Audit log not wired into the layered pipeline.** The legacy
   pipeline logged every run append-only; ask.py shipped without it.
   [CLOSED this pass — run_intent now logs answered/clarified/
   refused/failed with a regression test.]
8. **C5 bake-off never formally run.** Embeddings/BERT linking was
   always "a C5 strategy"; the layer linker (0.986) has never faced
   it head-to-head. [OPEN — needs a local embedding model; deferred
   until it can be measured honestly, not vibes.]
9. **Repair loop exists only in the baseline runner.** MAC-SQL's
   refiner is worth ~4.6 points where an LLM writes SQL; our compiler
   path doesn't need it, but the ask.py live path has no recovery if
   the parser emits an uncompilable intent beyond a raw exception.
   [PARTLY CLOSED 2026-12-12 — malformed intents (missing/invalid
   status) now refuse cleanly in ask.py instead of KeyError; scalar
   IN values are coerced at normalise AND compiler level (they
   produced invalid `IN 'funded'` SQL); numeric values against text
   domains are flagged. A parse-retry loop for live mode is still
   not built.]
10. **Clarification is one-way.** ask.py prints readings for an
    ambiguous question but cannot accept the user's choice and
    continue. C8's loop is half-built. [CLOSED 2026-12-13 — live
    mode now offers the readings, takes the user's pick (or a
    --reading flag), appends it to the question in plain text, and
    re-parses, at most 2 rounds; helpers unit-tested.]

## Parser / model
11. **Fixed 3-shot prompting.** DAIL-SQL and successors show
    similarity-selected examples beat fixed ones; our few-shot is
    static. [OPEN — mechanism is small; needs a fresh holdout to
    validate without contaminating existing sets.]
12. **Single sample, no self-consistency.** One intent per question;
    a second sample + agreement check is the standard cheap win for
    the direct baselines. [OPEN — queued with the BIRD mode runs.]
13. **Entity field is ill-defined for ratio/derived questions**
    (75% label score at 100% execution in Phase 3). Documented as a
    hint, but the schema still invites parsers to waste effort on it.
    [KNOWN — recorded in INTENT_IR.md lineage.]

## Process
14. **Groq free tier is a shared, rate-capped dependency** across the
    owner's projects; Dec 9 runs died repeatedly. Mitigations now:
    long backoff ladders, resume-safe caches, supervisors. The real
    fix is a paid tier or a local model — an owner decision, flagged
    not solved. [MITIGATED.]
15. **Three semantic-layer questions still open with the owner**
    (revenue time field, `enrolled` reality, pricing-model
    expansions). The compiler is now good enough that these answers
    get baked in — they matter more each round. [OWNER.]

## What this audit changed today
- holdout_v4 completed: **100% (10/10)** — IR v1.3 validated end-to-end
  (with the standing caveat: v4 aimed at v1.3's shapes; it proves those
  classes closed, not that NL-to-SQL is solved).
- Slices runner built and running (gap 3).
- Audit logging wired into the layered pipeline + test (gap 7).
- CHESS value-retrieval and MAC-SQL refiner measurements running
  (gap 2, partly).
- C7 data-quality scanner built + planted-corruption tests (gap 5,
  partly); latency instrumentation in both runners (gap 4).
