# Interview Notes: NL-to-SQL Project

Use these talking points when discussing the project in interviews.

---

## Step 1: Schema Design & Seed Data — What & Why

### What Is Step 1?

**Step 1 is building the data foundation** for the NL-to-SQL system. It has four parts:

1. **Choose a database** — SQLite for fast prototyping (no server), or PostgreSQL for production
2. **Design and create the schema** — Tables that mirror Affiliati's business (affiliates, campaigns, clicks, leads, conversions, commissions, revenue)
3. **Generate seed data** — 10K+ synthetic rows so the system has realistic data to query
4. **Verify views** — Pre-built views for common metrics (funnel, affiliate performance) work correctly

### Why It Matters (Interview Talking Points)

**"The schema is the foundation everything else depends on."**

- **LLM needs structure** — The model generates SQL by understanding table names, columns, and relationships. A clear, domain-aligned schema improves accuracy.
- **Business alignment** — We modeled real performance marketing concepts: CPA, CPL, funnel (click→lead→funded), affiliate commissions, revenue. This isn't generic — it reflects how Affiliati actually operates.
- **Realistic data** — Synthetic but plausible data (date ranges, statuses, amounts) lets us test queries like "leads last week" or "best CPA by affiliate" and get meaningful results.
- **Views as guardrails** — Pre-defined views (e.g., `v_funnel_by_campaign`) encode correct metric logic. The LLM can use them or compute from base tables — either way, we have a reference for "correct" answers.

### Technical Decisions I Made

| Decision | Rationale |
|----------|-----------|
| **SQLite for v1** | Zero setup, single file, portable. Easy to demo. Can migrate to Postgres later. |
| **7 core tables** | affiliates, campaigns, clicks, leads, conversions, commissions, revenue — covers the full funnel and money flow |
| **Indexes on foreign keys and dates** | Speeds up common filters (by campaign, affiliate, date range) |
| **Views for funnel & affiliate perf** | Encapsulate complex joins; useful for both LLM and manual validation |

### How I'd Explain It in 30 Seconds

> "Step 1 was designing and populating the database. I created a schema that mirrors a performance marketing company's data — affiliates, campaigns, clicks, leads, conversions, commissions, and revenue. I used SQLite for fast setup and generated 10K+ synthetic rows so we have realistic data to query. I also added views for common metrics like funnel conversion and affiliate performance. This gives the LLM a clear structure to generate SQL against, and gives us a baseline to validate that the system returns correct answers."

---

---

## Step 1 Execution Summary

**What was built:**
- `config/schema_sqlite.sql` — SQLite schema (7 tables, indexes, 2 views)
- `scripts/seed_data.py` — Generates 12K clicks, 2K leads, 859 conversions/commissions, 429 revenue
- `data/affiliati.db` — Database file (run `python scripts/seed_data.py` to create)

**To run:** `python scripts/seed_data.py` from project root.

---

## Data Validation (Step 1.5)

**Why:** Synthetic data must reflect real-life logic. Broken relationships or illogical data will produce meaningless results when users ask questions.

**Validation plan:** `docs/DATA_VALIDATION_PLAN.md` — 7 steps covering: referential integrity, cross-table consistency, business logic, domain values, temporal logic, view correctness, sanity checks.

**Script:** `python scripts/validate_data.py` — runs after seed and reports pass/fail.

**Interview talking point:** "I built a validation script that checks referential integrity, ensures lead dates are after click dates, commissions after leads, and conversions after leads. It also validates that views match manual counts. I fixed the seed generator to enforce these temporal and relationship rules so the data is logically consistent."

---

## Key Schema Concepts (Quick Reference)

- **Funnel:** click → lead → funded (conversion)
- **CPA:** commission amount / funded count
- **Traffic sources:** affiliate, paid_media, owned
- **Verticals:** fintech, insurance, clinical, legal, ecommerce
