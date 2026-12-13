# Project-building ideology — binding on this repo

Adopted by the owner (Dec 13, 2026) from Yuheng Qi's LinkedIn post
about his TikTok intern Lingxiao Han
(https://lnkd.in/p/gXM_ketb), who independently built a multi-agent
dev system engineers adopted, then self-taught algo trading and made
$10,493 in 11 days. Full text lives in the owner's skill library
(`project_building_ideology`); this file makes it part of the build.

## The five rules

1. **Own it end to end** — design and build the whole system; don't
   wait to be assigned pieces.
2. **Adoption is the bar** — real people using it to ship real work;
   a demo nobody adopts is not done.
3. **Teach yourself the unfamiliar domain** — learn it fast, then
   ship inside it; not knowing is the starting condition.
4. **Prove real-world value with honest measured numbers** — every
   claim carries its measurement method; a claim without its method
   is unfinished.
5. **Operate a level above your own** — design doc, measure before
   claiming, handle failure cases, leave the repo senior-grade.

## What it means concretely for THIS project

- Rule 2 is why `ask.py` exists and why its clarification loop
  (GAP_AUDIT item 10) is the top product gap: a pipeline nobody can
  sit down and use is a demo, however good its holdout scores are.
- Rule 4 is this repo's existing discipline, now named: held-out
  sets with frozen prompts, gold audits that caught our own wrong
  golds, targeted sets labelled as targeted. It does not bend.
- Rule 3 is how the Spider/BIRD work started (benchmarks first,
  opinions after) and how each research adoption (CHESS, MAC-SQL)
  must earn its place: measured against the recorded baseline.
- Rule 5 is the push loop: audit, break with probes, fix at the
  right layer, test everything, commit each verified step.
