# Affiliati NL-to-SQL: Conversational Analytics Platform

Turn plain-English business questions into accurate SQL insights for performance marketing teams.

---

## Mindset: Ship v1, Then Iterate

**v1 = deployable prototype for presentation.** Must have: good performance, guardrails, production-style code, and fallbacks. Complete v1 → validate → present → then add features from the roadmap. Avoid scope creep.

## What This Does

- **Sales & Ops** ask: *"Which affiliates had the best CPA for fintech last month?"*
- **System** returns: Generated SQL + results + optional natural language summary
- **Trust** through: Transparent SQL, guardrails, read-only access

## Project Structure

```
NLtoSQL/
├── PROJECT_PLAN.md       # Full 12-week plan, architecture, guardrails
├── config/
│   ├── schema.sql       # Affiliati-oriented DDL + views
│   └── questions_eval.jsonl  # 20-question eval set
├── src/                 # (To be built)
└── README.md
```

## Quick Start

```bash
# 1. Schema + seed data
python scripts/seed_data.py
python scripts/validate_data.py
python scripts/validate_few_shot.py

# 2. Install deps
pip install -r requirements.txt

# 3. LM Studio: Start the server and load Qwen2.5-VL-3B-Instruct (Q4_K_M)

# 4. (Optional) Copy .env.example to .env and set LM_STUDIO_API_KEY

# 5. Run API (terminal 1)
uvicorn src.main:app --reload

# 6. Run UI (terminal 2)
streamlit run app.py
```

Ask any question in plain English — it will use LM Studio when available, else demo fallback.

## Key Design Principles

1. **Business-aligned** — Schema and questions match Affiliati's affiliate/paid/owned model
2. **Grounded** — Schema-aware prompting, few-shot examples, validation
3. **Transparent** — Always show SQL; users can verify
4. **Production-ready** — Guardrails, monitoring, latency/cost optimization

## Run Tests

```bash
pip install pytest
pytest tests/test_queries.py -v
```

## Next Steps

See [PROJECT_PLAN.md](./PROJECT_PLAN.md) for the full phased implementation plan.
