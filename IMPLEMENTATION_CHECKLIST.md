# Implementation Checklist

Use this to track progress. Check off items as you complete them.

---

## Mindset: Ship v1 First

**Goal:** Deploy a presentation-ready prototype. v1 must have: performance, guardrails, production style, fallbacks. Complete v1 → validate → present → then add roadmap features. No scope creep.

---

## Phase 1: Foundation (Weeks 1–3) — v1 Target

### Schema & Data
- [x] Set up PostgreSQL or SQLite
- [x] Run `config/schema_sqlite.sql`
- [x] Generate seed data (10K+ rows across tables)
- [x] Verify views `v_funnel_by_campaign`, `v_affiliate_performance` work
- [x] Data validation (referential integrity, relationships, business logic) — `scripts/validate_data.py`

### NL-to-SQL Core
- [x] Create `src/nl_to_sql/prompt.py` — build schema-aware prompt
- [x] Create `src/nl_to_sql/llm.py` — LM Studio client (Qwen2.5-VL-3B), demo fallback
- [x] Add 5–10 few-shot (question, SQL) examples to prompt
- [x] Create `src/nl_to_sql/executor.py` — execute query, return results
- [x] Add read-only check (reject INSERT/UPDATE/DELETE/DROP)

### Basic UI
- [x] FastAPI endpoint: `POST /query` — accepts `{"question": "..."}`
- [x] Returns: `{ "sql": "...", "results": [...], "error": null }`
- [x] Simple Streamlit UI (`app.py`)

### Milestone
- [x] **Demo:** "How many leads did we get last week?" → correct SQL + results

---

## Phase 2: Business Alignment (Weeks 4–6)

### Question Bank
- [x] Run all 20 questions from `config/questions_eval.jsonl`
- [x] Add failed questions as few-shot examples
- [x] Target: 80%+ correct (achieved 100%)

### Robustness
- [ ] Date parsing: "last month", "Q1", "YTD", "last 7 days"
- [ ] Metric definitions in prompt: CPA, CR, lead-to-funded, margin
- [ ] Handle "top N", "above average", "by vertical"

### Evaluation
- [x] Create `tests/test_queries.py` — automated eval script (pytest)
- [x] Report: pass/fail per question, overall accuracy

### Milestone
- [x] **Demo:** 15+ diverse questions work correctly (20 questions)

---

## Phase 3: Guardrails (Weeks 7–9)

### Input
- [ ] Max input length (500 chars)
- [ ] Intent check: reject non-data questions
- [ ] Block obvious SQL/prompt injection patterns

### Output (SQL)
- [ ] Whitelist tables: only schema tables
- [ ] Enforce SELECT only
- [ ] Add LIMIT 1000 if missing
- [ ] Syntax validation before execution

### Execution
- [ ] Query timeout (30s)
- [ ] EXPLAIN/dry-run option
- [ ] Never log raw PII

### Explainability
- [ ] Always return generated SQL in response
- [ ] Optional: NL summary of results
- [ ] Fallback message for out-of-scope

### Milestone
- [ ] **Demo:** Unsafe query blocked; user sees SQL + friendly error

---

## Phase 4: Production (Weeks 10–12)

### Performance
- [ ] Connection pooling
- [ ] Cache for identical/similar questions (optional)
- [ ] Target: p95 < 3s

### Cost
- [ ] Token limits per request
- [ ] Consider smaller model for simple intents

### Monitoring
- [ ] Log: question, SQL, latency, row count, errors
- [ ] Basic dashboard or log aggregation
- [ ] Alerts: error rate > 5%, latency > 5s

### Feedback
- [ ] Thumbs up/down or "query was wrong" button
- [ ] Store for future prompt tuning

### Deployment
- [x] Environment variables (.env)
- [ ] Auth (if multi-tenant)

### Milestone
- [ ] **Demo:** 5+ users, daily use, <3s latency

---

## Optional Enhancements

- [ ] Slack/Teams bot integration
- [ ] Role-based access (e.g., restrict by vertical)
- [ ] Export results to CSV
- [ ] Suggested follow-up questions
- [ ] Multi-turn conversation (context from previous Q)
