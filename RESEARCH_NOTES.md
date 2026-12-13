# Research notes — what the literature changed in this project

Kept per the project's two-book rule (Kleppmann DDIA for data
decisions, Chip Huyen DMLS for system-around-model decisions), extended
to the text-to-SQL literature itself. Every adoption names the measured
gap it answers; nothing is adopted on authority alone.

## CHESS (Talaei et al., 2024, arXiv:2405.16755)
Four agents: Information Retriever, Schema Selector, Candidate
Generator, Unit Tester. Ablations: retrieval tools worth ~4.8 EX
points, table selection ~6.1, column selection ~5.4 on BIRD.
- ADOPTED (simplified): value retrieval. CHESS matches question
  keywords against real database values (LSH + edit distance +
  embeddings at their scale). Our databases are small, so
  benchmarks/bird_run.py `BIRD_VALUES=1` does a direct scan with
  token-overlap + difflib similarity and puts the surviving real
  values in the prompt. Targets our measured failure classes: Spider's
  'French' vs 'France' and BIRD student_club's invented filters.
  Measurement queued behind the Groq rate cap (Dec 9, 2026).
- ALREADY ALIGNED: their Schema Selector is our C3 linking + compact
  prompt rendering (recall@10 0.986 measured); their catalog retrieval
  is our semantic layer. MEASURED (2026-12-13): BIRD's official
  column descriptions alone took student_club 3/15 -> 9/15, zero
  regressions — catalog semantics is a first-class input, not garnish.
- DEFERRED: LLM unit-test candidate selection — our compiler is
  deterministic, so candidate selection matters for the direct-LLM
  baseline only; self-consistency is the cheaper first step there.

## MAC-SQL (Wang et al., COLING 2025)
Selector / Decomposer / Refiner. The Refiner — execute the SQL, feed
the verbatim error back, repair — is the largest single ablation
contributor (removing it costs 4.63 EX points on BIRD dev, more than
the Selector's 2.11 or the Decomposer's 3.85).
- ADOPTED: benchmarks/bird_run.py `BIRD_REPAIR=1` — one error-feedback
  retry for the direct baseline, repairs counted separately.
- NOT APPLICABLE to the main pipeline: the mechanical compiler's SQL
  is valid by construction (100% valid rate on every holdout); repair
  loops earn their keep only where an LLM writes raw SQL.
- ALREADY ALIGNED: their Selector = our linking layer; their
  Decomposer's sub-question chain ≈ our Intent IR as the explicit
  intermediate (DDIA Ch. 2: a declarative middle form pays for itself).

## Standing lessons the papers confirm in our own numbers
- Schema REPRESENTATION dominates model choice at this scale: original
  vs normalised Spider column names swung execution accuracy 42% ->
  96% on identical questions with an identical model.
- Schema LINKING errors are the largest error class in the literature
  (57.1% of vanilla GPT-4's BIRD errors per CHESS) — consistent with
  our linking-first architecture and the student_club collapse, which
  was a semantics/linking failure, not a syntax failure (valid SQL
  rate was 100% while accuracy was 3/15 on that database).
