# Prompt & Guardrails: How They Work, Where They Break

---

## 1. Schema DDL (Tables + Views)

### How It Was Developed

The Schema DDL in `prompt.py` is a **simplified, hand-written summary** of `config/schema_sqlite.sql`:

1. **Source of truth:** `config/schema_sqlite.sql` (actual DB schema)
2. **Process:** Manually extracted table names, column names, and view definitions
3. **Format:** `table_name (col1, col2, ...)` — no types, no constraints
4. **Purpose:** Give the LLM enough structure to generate valid SQL without overwhelming the prompt

### Is It Full-Proof? **No.**

| Risk | Description |
|------|-------------|
| **Drift** | If you change `schema_sqlite.sql` (add column, rename table) but forget to update `prompt.py`, the DDL becomes wrong and the LLM will generate invalid SQL |
| **Missing columns** | We only list column names. If a column is nullable or has a default, the LLM doesn't know |
| **No types** | LLM doesn't know `event_ts` is TEXT (datetime) vs DATE — can cause wrong date functions |
| **Subqueries/CTEs** | DDL doesn't describe how to join tables; LLM infers from relationships line |
| **Views** | We list view columns but not the underlying logic — LLM might misuse them |

### Where It Can Break

1. **Schema changes** — Add/remove/rename table or column → prompt DDL stale → wrong SQL
2. **Ambiguous questions** — "Last month" could mean calendar month or rolling 30 days; DDL doesn't specify
3. **Complex metrics** — CPA can be computed at lead level, affiliate level, or campaign level; DDL doesn't say which
4. **Date handling** — SQLite uses `datetime('now', '-7 days')` vs `date('now', 'start of month', '-1 month')`; no guidance in DDL

### Mitigation (Implemented)

- **Date types added:** `event_ts`, `created_at`, `paid_at` now explicitly marked as DATETIME in prompt
- **Date handling section:** SQLite date functions documented (last 7 days, last month, this month, YTD)
- **Relationship clarity:** Lead-after-click, funded-only for conversions/commissions
- **Schema sync check:** `scripts/check_schema_sync.py` — validates prompt whitelist vs schema file

---

## 2. Business Definitions — Correctness Check

| Definition | Current | Correct? | Notes |
|------------|---------|----------|-------|
| **CPA** | total_commission / funded_leads | ✅ | Standard: cost per acquired customer |
| **Conversion rate** | leads / clicks | ✅ | Click-to-lead; standard |
| **Lead-to-funded rate** | funded / leads | ✅ | funded = leads with status='funded' |
| **Margin** | total_revenue - total_commission | ✅ | Profit after paying affiliates |
| **Traffic sources** | affiliate, paid_media, owned | ✅ | Matches schema |
| **Verticals** | fintech, insurance, clinical, legal, ecommerce | ✅ | Matches schema |
| **Lead status** | submitted, approved, rejected, funded | ✅ | Matches schema |

### Additions (Implemented)

- **LTV:** `SUM(revenue.amount) per lead/customer over time`
- **Fraud rate:** `AVG(leads.fraud_score)` or `COUNT(WHERE fraud_score > 70) / total_leads`
- **Funnel:** `submitted -> approved -> funded` (lead.status)

---

## 3. Few-Shot Examples — Validation

All 7 queries **execute successfully** against the DB. Semantic review:

| # | Question | SQL | Status | Issue |
|---|----------|-----|--------|------|
| 1 | How many leads last week? | `WHERE created_at >= datetime('now', '-7 days')` | ✅ | Correct |
| 2 | How many active affiliates? | `WHERE status = 'active'` | ✅ | Correct |
| 3 | Total commissions this month | `strftime('%Y-%m', paid_at) = strftime('%Y-%m', 'now')` | ✅ | Correct |
| 4 | List fintech campaigns | `WHERE vertical = 'fintech'` | ✅ | Correct |
| 5 | Click-to-lead conversion last month | JOIN has `l.created_at >= date(...)` in condition | ⚠️ | **Bug:** Filters leads by created_at. Should only filter clicks by event_ts. A click on Jan 31 with lead created Feb 2 would be excluded. Fix: remove lead date filter from JOIN; filter only clicks. |
| 6 | Top 5 affiliates by leads | `LEFT JOIN ... GROUP BY ... ORDER BY ... LIMIT 5` | ✅ | Correct |
| 7 | Leads per day last 7 days | `GROUP BY date(created_at)` | ✅ | Correct |

### Fix for Example 5

**Current (flawed):**
```sql
LEFT JOIN leads l ON c.click_id = l.click_id AND l.created_at >= date('now', 'start of month', '-1 month')
WHERE c.event_ts >= date('now', 'start of month', '-1 month')
```

**Corrected:** Count leads that came from last month's clicks (lead can be created in current month):
```sql
LEFT JOIN leads l ON c.click_id = l.click_id
WHERE c.event_ts >= date('now', 'start of month', '-1 month') 
  AND c.event_ts < date('now', 'start of month')
```

---

## 4. Table Whitelist — What Is It?

**Definition:** A fixed set of table/view names that queries are **allowed** to use.

**In our code:** `ALLOWED_TABLES = {"affiliates", "campaigns", "clicks", "leads", "conversions", "commissions", "revenue", "v_funnel_by_campaign", "v_affiliate_performance"}`

**Why:** Security. If the LLM (or a malicious user) generates SQL that references `sqlite_master`, `users`, `passwords`, or any table we didn't design, we **block** it.

**How it works:** `validate_tables()` uses regex to find `FROM x` and `JOIN x`, then checks `x` is in `ALLOWED_TABLES`.

**Improvements (implemented):**
- **Subqueries:** `_extract_table_refs()` uses regex over full SQL — finds tables inside subqueries
- **Aliases:** `FROM affiliates a` — extracts `affiliates`, fine
- **CTEs:** `WITH x AS (SELECT ... FROM leads)` — extracts `leads` from inner query; CTE name `x` not a table, so we'd get `leads` only. If query is `SELECT * FROM x`, we'd get `x` — not in whitelist. For now, CTEs that reference only allowed tables may fail if outer SELECT uses CTE name. Consider allowing CTE aliases or recursing into WITH clause.

---

## 5. LIMIT 1000 — What Is It?

**Definition:** We automatically append `LIMIT 1000` to every SELECT if it doesn't already have a LIMIT.

**Why:**
1. **Performance** — Prevents a query like `SELECT * FROM clicks` from returning 12K+ rows and slowing the app
2. **Memory** — Avoids loading huge result sets
3. **UX** — Users typically want a sample or summary, not millions of rows

**How it works:** `add_limit_if_missing()` checks if `LIMIT` is in the query; if not, appends ` LIMIT 1000`.

**Where it can fail:**
- **Queries that need exact counts:** `SELECT COUNT(*) FROM leads` — adding `LIMIT 1000` changes semantics! COUNT returns 1 row; LIMIT 1000 doesn't change that. So we're OK for aggregates.
- **Queries that need all rows:** "Show me every lead" — user gets max 1000. For analytics that's usually fine; for exports it's a problem.
- **Subqueries:** `SELECT * FROM (SELECT ... LIMIT 5) t` — we'd add another LIMIT 1000 at the end. The inner LIMIT 5 would run first; outer LIMIT 1000 would cap at 5. Usually fine.
- **ORDER BY + LIMIT:** `SELECT ... ORDER BY x LIMIT 10` — we don't add LIMIT (already present). Good.

**Edge case:** A query with `LIMIT` in a subquery but not at top level: `SELECT * FROM (SELECT * FROM leads LIMIT 5)` — our check looks for "LIMIT" anywhere, so we wouldn't add. Good.
