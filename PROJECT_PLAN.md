# Affiliati NL-to-SQL: Conversational Analytics Platform
## Project Plan — Production-Ready Natural Language to SQL for Performance Marketing

---

## Executive Summary

Build a **conversational analytics layer** that lets sales, operations, and marketing teams at Affiliati ask business questions in plain English and receive accurate, explainable insights from SQL data. The system will be grounded in Affiliati's real business model (affiliate marketing, paid media, lead generation) and optimized for production use.

---

## Mindset Note: Ship v1 First, Then Iterate

> **Prioritize shipping a deployable prototype for presentation.** Version 1 must be complete, polished, and presentation-ready — not a half-built feature set.
>
> **v1 must include:**
> - **Good performance** — Responsive, acceptable latency
> - **Guardrails** — Read-only SQL, validation, safe execution
> - **Production style** — Clean code, error handling, logging
> - **Fallbacks** — Graceful handling when the system can't answer
>
> **Process:** Build v1 → validate it works end-to-end → present it → then add more features from the roadmap based on feedback and priorities.
>
> Avoid scope creep. A working, trustworthy v1 beats an ambitious but unfinished v2.

**v1 scope (minimum for presentation):** End-to-end NL→SQL flow, schema + seed data, basic guardrails (read-only, validation), fallback for failures, simple UI, deployable (e.g. Docker or single-command run).

---

## 1. Business Context & Goals

### 1.1 Affiliati's Business Model (Recap)
- **Channels:** Affiliate network, in-house paid media, owned websites
- **Verticals:** Fintech, Insurance, Clinical Research, eCommerce, Legal
- **Pricing:** CPA, CPL, RevShare
- **Core need:** Only get paid on performance → data-driven decisions are existential

### 1.2 Target Users
| Persona | Example Questions |
|---------|-------------------|
| **Sales / Account Managers** | "Which affiliates drove the most funded accounts last month?" |
| **Operations** | "What's our lead-to-funded conversion rate by campaign this quarter?" |
| **Media Buyers** | "Which traffic sources have the lowest CPA for fintech?" |
| **Compliance** | "Show me affiliates with above-average fraud rates" |
| **Leadership** | "What's our total margin by vertical for Q1?" |

### 1.3 Success Criteria
- **Accuracy:** SQL queries return correct results for 95%+ of in-scope questions
- **Trust:** Users see the generated SQL and can verify logic
- **Speed:** < 3 sec end-to-end latency for typical queries
- **Adoption:** Non-technical teams use it daily without SQL knowledge

---

## 2. System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           USER INTERFACE (Web / Slack)                       │
│  "Which affiliates had the best CPA for fintech last month?"                 │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         GUARDRAILS & SAFETY LAYER                            │
│  • Input validation  • Intent classification  • PII detection  • Rate limits │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         NL-TO-SQL ENGINE (LLM)                              │
│  • Schema-aware prompting  • Few-shot examples  • Query decomposition       │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         QUERY VALIDATION & EXECUTION                         │
│  • Read-only enforcement  • Dry-run / explain  • Result limits  • Timeout     │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         RESULTS & EXPLANATION LAYER                          │
│  • Formatted tables  • Natural language summary  • SQL shown for audit      │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Data Model (Affiliati-Oriented Schema)

Design a **synthetic but realistic** schema that mirrors Affiliati's domain. This becomes the "system of record" the LLM learns.

### 3.1 Core Tables

```sql
-- Affiliates (external partners)
affiliates (affiliate_id, name, vertical_focus, status, join_date)

-- Campaigns (brand offers)
campaigns (campaign_id, brand_name, vertical, pricing_model, status, start_date)

-- Traffic events (clicks)
clicks (click_id, campaign_id, affiliate_id, traffic_source, event_ts, ip_hash, device_id, geo_country)

-- Leads (form submissions)
leads (lead_id, click_id, campaign_id, affiliate_id, status, created_at, time_on_page_sec, fraud_score)

-- Conversions (funded, approved, purchased)
conversions (conversion_id, lead_id, type, amount, created_at)

-- Commissions (payments to affiliates)
commissions (commission_id, lead_id, affiliate_id, amount, status, paid_at)

-- Revenue (downstream value)
revenue (revenue_id, customer_id, amount, period_start, period_end)
```

### 3.2 Key Relationships
- `clicks` → `leads` (click_id)
- `leads` → `conversions` (lead_id)
- `leads` → `commissions` (lead_id)
- `affiliates` ↔ `leads`, `clicks`, `commissions`
- `campaigns` ↔ `clicks`, `leads`

### 3.3 Business Metrics (Derived)
- **CPA** = total commissions / funded count
- **Conversion rate** = leads / clicks
- **Lead-to-funded** = funded / leads
- **LTV** = sum(revenue) per customer
- **Margin** = revenue - commissions

---

## 4. Phased Implementation Plan

### Phase 1: Foundation (Weeks 1–3)
**Goal:** End-to-end prototype with core NL-to-SQL working

| Task | Deliverable |
|------|-------------|
| 1.1 Schema design & seed data | PostgreSQL/SQLite schema + 10K+ synthetic rows |
| 1.2 LLM integration | OpenAI/Anthropic API for text-to-SQL |
| 1.3 Schema-aware prompting | DDL + table descriptions in system prompt |
| 1.4 Basic UI | Simple web form: question in → SQL + results out |
| 1.5 Read-only enforcement | Block INSERT/UPDATE/DELETE/DROP |

**Exit criteria:** User can ask "How many leads did we get last week?" and get correct results.

---

### Phase 2: Business Alignment (Weeks 4–6)
**Goal:** Handle Affiliati's real question patterns

| Task | Deliverable |
|------|-------------|
| 2.1 Curated question bank | 50+ questions covering: funnel, affiliate perf, fraud, cohorts, revenue |
| 2.2 Few-shot examples | 10–15 (question, SQL) pairs in prompt for consistency |
| 2.3 Metric definitions | Explicit definitions for CPA, CR, LTV, margin in prompt |
| 2.4 Date handling | Robust parsing of "last month", "Q1", "YTD" |
| 2.5 Vertical/campaign filters | Correct use of vertical, campaign_id in WHERE |

**Exit criteria:** 80%+ accuracy on curated question bank.

---

### Phase 3: Guardrails & Trust (Weeks 7–9)
**Goal:** Safe, transparent, production-ready behavior

| Task | Deliverable |
|------|-------------|
| 3.1 Intent classification | Detect out-of-scope, ambiguous, or unsafe questions |
| 3.2 PII/sensitive data checks | Block queries that could expose raw PII |
| 3.3 Query validation | Syntax check, table/column whitelist, EXPLAIN before run |
| 3.4 Result limits | Max rows (e.g., 1000), query timeout (e.g., 30s) |
| 3.5 Explainability | Always show generated SQL + optional NL summary |
| 3.6 Fallback behavior | "I can't answer that" with suggested rephrasing |

**Exit criteria:** No unsafe queries execute; users always see SQL.

---

### Phase 4: Production & Scale (Weeks 10–12)
**Goal:** Deploy for daily use by non-technical teams

| Task | Deliverable |
|------|-------------|
| 4.1 Latency optimization | Caching for repeated questions, connection pooling |
| 4.2 Cost control | Token limits, model choice (e.g., smaller model for simple queries) |
| 4.3 Monitoring | Log questions, SQL, latency, errors; basic dashboard |
| 4.4 Feedback loop | Thumbs up/down, "query was wrong" flag for retraining |
| 4.5 Slack/Teams integration (optional) | Ask questions from chat |
| 4.6 Auth & access control | Role-based access to campaigns/verticals if needed |

**Exit criteria:** System used by 5+ users daily with <3s p95 latency.

---

## 5. Affiliati-Specific Question Bank (Training & Eval)

### 5.1 Funnel & Conversion
- "What was our click-to-lead conversion rate last month?"
- "Show me lead-to-funded rate by campaign for Q1"
- "Where do users drop off most in the funnel?"
- "How many funded accounts did we get from affiliate X this week?"

### 5.2 Affiliate Performance
- "Which affiliates had the best CPA for fintech last month?"
- "Top 10 affiliates by revenue in the last 90 days"
- "Which affiliates have above-average fraud rates?"
- "Compare affiliate A vs B on conversion rate and LTV"

### 5.3 Traffic Quality
- "What's our average LTV by traffic source?"
- "Which verticals have the highest lead-to-sale ratio?"
- "Show me campaigns with fraud rate above 5%"

### 5.4 Revenue & Margin
- "Total margin by vertical for this quarter"
- "Revenue vs cost by affiliate for insurance campaigns"
- "What's our blended CPA across all fintech campaigns?"

### 5.5 Time-Based
- "Leads per day for the last 7 days"
- "Month-over-month growth in funded accounts"
- "YTD revenue by campaign"

### 5.6 Clinical / Compliance (if applicable)
- "Trial enrollment rate by recruitment source"
- "Compliance flags by affiliate this month"

---

## 6. Technical Stack Recommendation

| Component | Option A (Fast) | Option B (Flexible) |
|-----------|-----------------|---------------------|
| **Database** | SQLite | PostgreSQL |
| **LLM** | OpenAI GPT-4o / gpt-4o-mini | Anthropic Claude |
| **Backend** | FastAPI (Python) | FastAPI |
| **Frontend** | Streamlit | React + Tailwind |
| **Deployment** | Docker + local/Vercel | AWS/GCP (RDS + ECS/Cloud Run) |

**Recommendation:** Start with SQLite + FastAPI + Streamlit for speed; migrate to PostgreSQL when scaling.

---

## 7. Guardrails Design (Detail)

### 7.1 Input Guardrails
- **Max input length:** 500 chars
- **Blocked patterns:** SQL injection attempts, prompt injection
- **Intent check:** "Is this a data question?" → reject "Write me a poem"

### 7.2 Output Guardrails
- **Read-only:** Only SELECT allowed
- **Table whitelist:** Only `affiliates`, `campaigns`, `clicks`, `leads`, `conversions`, `commissions`, `revenue`
- **No raw PII:** Block SELECT on `ip_address`, `email` if exposed
- **Limit clause:** Always add `LIMIT 1000` if not present

### 7.3 Execution Guardrails
- **Timeout:** 30 seconds max
- **Connection:** Read replica if available (no writes)
- **Explain first:** Run EXPLAIN (or equivalent) before execution to catch bad plans

---

## 8. Monitoring & Observability

| Metric | Target | Alert |
|--------|--------|-------|
| Latency (p95) | < 3s | > 5s |
| Error rate | < 2% | > 5% |
| SQL correctness (eval set) | > 95% | < 90% |
| Token cost per query | < $0.05 | Spike |
| User feedback (negative) | < 10% | > 20% |

**Log:** question, generated SQL, execution time, row count, user_id, timestamp.

---

## 9. Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| Hallucinated SQL | Schema + few-shot + validation + dry-run |
| Slow/expensive LLM calls | Cache, smaller model for simple intents |
| Users lose trust | Always show SQL, allow export |
| Scope creep | Strict question bank; reject out-of-scope |
| Data leakage | Read-only, no PII in logs |

---

## 10. Success Metrics (6 Months)

- **Adoption:** 20+ weekly active users from sales/ops
- **Accuracy:** 95%+ on held-out eval set
- **Latency:** p95 < 3s
- **Trust:** 80%+ of users report "I understand the answer"
- **Impact:** Measurable reduction in ad-hoc SQL requests to data team

---

## 11. Next Steps (Immediate)

1. **Confirm schema** with Affiliati (or use synthetic schema as proxy)
2. **Set up repo:** Python, FastAPI, SQLite/Postgres, requirements.txt
3. **Implement Phase 1.1–1.4** (schema, LLM, basic UI)
4. **Build question bank** and eval script
5. **Iterate** on prompts and few-shot examples

---

## Appendix A: Sample Prompt Structure

```
You are a SQL expert for a performance marketing company (Affiliati).
You generate READ-ONLY SQL (SELECT only) for PostgreSQL.

Schema:
[DDL here]

Business definitions:
- CPA = total commission amount / count of funded conversions
- Conversion rate = leads / clicks
- Lead-to-funded = funded conversions / leads

Example questions and SQL:
[5-10 few-shot examples]

User question: {user_input}

Generate a single SQL query. No explanation, just the query.
```

---

## Appendix B: File Structure (Proposed)

```
NLtoSQL/
├── README.md
├── PROJECT_PLAN.md          # This document
├── requirements.txt
├── .env.example
├── config/
│   └── schema.sql           # DDL + seed data
├── src/
│   ├── main.py              # FastAPI app
│   ├── nl_to_sql/
│   │   ├── prompt.py        # Prompt construction
│   │   ├── llm.py           # LLM client
│   │   ├── validator.py     # Query validation
│   │   └── executor.py      # Safe execution
│   ├── guardrails/
│   │   ├── input.py         # Input validation
│   │   └── output.py       # SQL validation
│   └── questions/
│       └── eval_set.jsonl   # Question bank for eval
├── frontend/                # Streamlit or React
├── tests/
│   └── test_queries.py      # Eval harness
└── docker-compose.yml       # Optional
```

---

*Document version: 1.0 | Created for Affiliati NL-to-SQL project*
