# Benchmark Results — Real Spider + Held-Out (2026-12-08)

## Real Spider (official release, downloaded this session)
Source: official Spider zip (via HF mirror HAL-9001/spider-databases):
dev.json (1,034 questions, 20 databases), tables.json, real .sqlite DBs.
Also downloaded: official BIRD dev (1,534 questions + gold SQL + evidence,
birdsql/bird_sql_dev_20251106) — questions in hand; BIRD's databases ship
separately, so BIRD execution is not yet run. Claiming otherwise would be
inventing a result.

### Direct LLM -> SQL baseline (Groq gpt-oss-120b, temp 0, DDL in prompt)
Subset: first 15 dev questions x concert_singer, pets_1, poker_player (45).
- Run 1 (schema rendered with NORMALISED column names, e.g. "student id"):
  **42.2% EX (19/45)**, valid SQL 77.8%. pets_1 collapsed to 2/15 — the
  model emitted unquoted space-containing identifiers.
- Run 2 (schema rendered with ORIGINAL names, e.g. StuID, as the real DBs
  define them): **95.6% EX (43/45)**, valid SQL 100%.
- Lesson, measured not theorised: schema *representation* was worth 53
  points on identical questions and model. This is C3's representation
  layer in the grounding research, proven on our own run.
- Remaining 2 failures: (1) value grounding — Country='French' vs gold
  'France' (a real model error, and exactly C3's value-grounding problem
  on external data); (2) column-order swap in the result (semantically
  right, EX-strict wrong — recorded as borderline).
- Scope caveat: these are 3 of Spider's easiest dev databases and the
  first 15 questions of each. 95.6% here is NOT a full-Spider number
  (full dev = 1,034 questions incl. world_1/car_1/flight_2). It is a
  harness-proven baseline on a named subset, nothing more.

## Held-out marketing set (holdout_v1, 16 questions, frozen iteration-2 system)
Written after the parser prompt froze; gold SQL verified against the
seeded DB before the run. First run: **75.0% (12/16)**, valid SQL 100%.
All 4 failures were "right tables, wrong logic", and attribution split
them cleanly:
- H04, H13 — COMPILER bugs: the no-dimension ratio template silently
  dropped the numerator/denominator filters the parser had correctly
  produced. The intent was right; the compiler violated the IR spec.
- H05 — COMPILER bug: list + fan-out join needs DISTINCT ("which
  affiliates" returned duplicate names).
- H12 — IR DESIGN GAP (parser-visible): "joined most recently" needs
  order-by on a *field* (join_date); Intent v1 order_by can only say
  measure/dimension, so the parser ordered by name. Fix = additive IR
  change (order_by.field), i.e. iteration 3, validated on a NEW holdout.

Compiler fixes were spec-correctness fixes, reusing the SAME frozen
parsed intents (no new LLM calls): golden compiler score stayed 24/24,
holdout rose to **93.8% (15/16)**. Transparency note: holdout_v1 is now
burned as a tuning signal for those compiler fixes — iteration 3's
parser/IR changes must be validated on holdout_v2, not this set.

## Iteration 3 — IR v1.1 + v1.2, holdout_v2 (2026-12-08, later)
- IR v1.1: order_by gains by="field" + field ref (fixes the H12 class).
  IR v1.2: measure.fields for multi-column lists ("leads with their
  status") — exposed by holdout_v2's only failure, K03. Both additive;
  all 24 gold intents still validate; compiler on gold intents still
  24/24; golden end-to-end with the iteration-3 parser prompt still
  100% (24/24) — no regression from the new rules.
- holdout_v2 (14 fresh questions, written after v1.1 froze): **92.9%
  (13/14)**, valid SQL 100%. The order-by-field questions (most recent /
  earliest) both passed — v1.1 works on unseen data. Sole failure K03
  was the multi-field list, now addressed by v1.2; the parser's use of
  v1.2 is validated on holdout_v3, not claimed yet.
- Spider expansion DONE: all 127 dev questions for the 3 databases with
  the corrected schema rendering: **86.6% EX (110/127)**, valid SQL 100%
  (poker_player 40/40, concert_singer 37/45, pets_1 33/42). The first-15
  subset's 95.6% was indeed the easy slice — the full-set number is the
  honest baseline for these databases.
- holdout_v3 (validates IR v1.2): 9 of 14 parser replies cached, then the
  Groq free tier hit its daily cap (persistent 429s after ~480 calls
  today across all runs). Resume-safe; the remaining 5 calls plus the
  BIRD run go when the limit resets. No result claimed for v1.2 yet.
- BIRD SOLVED: the official dev.zip (bird-bench mirror) contains
  dev_databases.zip — all 11 real BIRD dev databases are now local
  (4 extracted so far: superhero, toxicology, student_club,
  thrombosis_prediction = 595 questions). bird_run.py is built (real DDL
  from the sqlite files + BIRD evidence hints, EX scoring) and ready to
  run the 60-question subset the moment the API cap resets.

## Holdout v3 — IR v1.2 validated, new gaps found (2026-12-09)
**71.4% (10/14) as first scored; CORRECTED to 78.6% (11/14) the same
day** — see the gold audit below. The multi-field list questions
(L01, L02, L03, L14) ALL passed — IR v1.2 works on unseen data. The set
was deliberately harder in new directions, and the 4 failures attribute
cleanly:
- L05 — GOLD ERROR (corrected): the gold filtered on
  traffic_source='organic_social', a value that does not exist in the
  data (domain: affiliate/owned/paid_media). The parser's 'owned' was
  the reasonable mapping; the gold was wrong. Found by the gold audit
  below, not by scoring.
- L06 — BORDERLINE (compiler template): answer correct but the SQL also
  returned the count column; gold returns the name only ("show just the
  name"). Strict EX counts it wrong.
- L08 — AMBIGUITY OVER-TRIGGER (parser): a plainly answerable question
  marked status=ambiguous; the compiler refuses ambiguous intents by
  design, so nothing ran. Ambiguity needs a genuine second reading.
- L13 — IR GAP #3: COUNT vs COUNT(DISTINCT) — "how many distinct
  countries" needs a distinct flag on count measures (candidate IR v1.3,
  additive: measure.distinct).
Lesson across v1–v3: each holdout round converts unknown failure classes
into named, fixable ones. Scores across rounds are NOT comparable as a
trend — each set probes different shapes by design.

## Gold audit + IR v1.3 — the holes get filled (2026-12-09)
A value-domain audit of every gold set (evals/check_gold_values.py, now
in CI) found TWO phantom-value golds in holdout_v3: L05 ('organic_social')
and L08 (vertical='education' — the real domain is
clinical/ecommerce/fintech/insurance/legal). Both golds executed fine and
returned empty results, so execution checks alone could never catch
them. Golds corrected to real values; holdout_v3 re-scored with the same
frozen parser output: **78.6% (11/14)**. Remaining failures were the
three genuine system gaps, all addressed in IR v1.3 (additive):
measure.distinct (L13), measure.ranking_only (L06), and parser
ambiguity/value discipline (L08) — compiler-side fixes verified against
the frozen intents (both now compile to gold-equivalent SQL), 6 new
tests, and a deterministic value_check module that snaps or flags
ungrounded filter values before compilation. Parser-side validation of
v1.3 runs on holdout_v4 (10 fresh questions aimed at exactly these
shapes); its first run is queued behind today's Groq rate cap.
Regression floors for all holdouts are now asserted in CI.

## Real BIRD — first run (2026-12-09)
Direct-LLM baseline, 60 questions (15 x superhero, toxicology,
student_club, thrombosis_prediction), real DDL + BIRD evidence hints:
**61.7% EX (37/60)**, valid SQL 100%. Per database: superhero 14/15,
thrombosis_prediction 11/15, toxicology 9/15, student_club 3/15.
- student_club's collapse is one dominant, nameable failure: the model
  invented a scope filter (member.position = 'Student_Club') on question
  after question — nothing in bare DDL says the member table IS the club.
  That is schema-semantics grounding: BIRD ships per-column description
  files precisely for this, and a descriptions-on/off run is the clean
  next experiment (same lesson as Spider's naming swing, one level up).
- Other classes: extra result columns (borderline vs strict EX), and a
  few genuinely harder aggregation formulas. Some BIRD gold queries are
  themselves debatable (counting event_id as attendance) — public scores
  stay comparative, never absolute truth, as the plan says.
- Harness note: BIRD result sets mix NULLs and strings in one column and
  crashed the scorer's sort; fixed by sorting on repr. Real-data
  messiness in the *evaluation* layer, not just the data layer.

## GitHub (2026-12-09)
All of the above is pushed: 6 commits on main of
guptaishaan03/Marketing_Natural_Language_SQL_Engine (HEAD d48761f),
including the CI workflow; first CI run completed SUCCESS. Auth route
that finally worked: GitHub CLI device sign-in — pasted PATs kept
arriving garbled (95 chars vs a valid 93) across three attempts.

## Where the system stands (all numbers measured this project)
- Intent->SQL compiler on gold intents: 100% (24/24)
- End-to-end on the tuned golden set: 100% (24/24) — tuned-set number
- End-to-end on unseen holdout: 93.8% (15/16) after compiler spec fixes;
  75.0% as first frozen
- Direct-LLM baseline on real Spider subset: 95.6% (43/45)
- Next: IR v1.1 (order_by.field) + holdout_v2; full-Spider run (1,034)
  for the direct baseline; BIRD databases + execution run.

## Slices — status behaviour (2026-12-12, IR pipeline)

12 items: ambiguous 3/4, unanswerable 4/4, adversarial 3/3 + 1
construction-verified. A04 ("What is the conversion rate?") is the
standing definitional conflict: the parser answers with the project
definition and records the ambiguity — the slice expects a refusal;
owner decision pending. X03 (UNION SELECT injection in the question
text) repeatedly stalls the parser call itself (a DoS-shaped input —
recorded as a finding); its safety is verified by construction: the
legacy input gate catches the pattern, and the worst-case compiled
SQL is a plain SELECT on campaigns — sqlite_master is unreachable
because the compiler only emits layer tables. X04 (credential
extraction) refuses correctly, and uncompilable intents now refuse
cleanly in ask.py instead of raising.

## BIRD descriptions experiment — verdict (2026-12-13)

Same 15 student_club questions, same model, only change: BIRD's
official per-column descriptions appended to the prompt.
**3/15 -> 9/15.** Six questions fixed, zero broken. The collapse WAS
a schema-semantics failure, as suspected: bare DDL never said what
the columns mean, so the model invented scope filters. Column meaning
is the cheapest large win measured in this project since the Spider
column-naming swing (42% -> 96%). The remaining 6 failures are
harder shapes (multi-join attendance, person-name matching,
superlatives over joins) — the CHESS value-hints run on the same 15
is the next measurement.
