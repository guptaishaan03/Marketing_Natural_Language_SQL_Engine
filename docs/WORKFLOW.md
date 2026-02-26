# NL-to-SQL Pipeline Workflow

End-to-end flow from user input to results. Each stage has validation and fallbacks.

```
User Input (plain English)
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 1. INPUT VALIDATION                                          │
│    • Non-empty, 2–500 chars                                  │
│    • SQL injection check (block DROP, DELETE, UNION, etc.)    │
│    • Sanitize whitespace                                     │
│    FALLBACK: Return error, stop gracefully                   │
└─────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. SCHEMA + PROMPT                                           │
│    • Load schema DDL, business definitions, date handling    │
│    • Add few-shot examples                                   │
│    • Build prompt for LLM                                    │
│    (No fallback — always succeeds)                            │
└─────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. SQL GENERATION (LLM)                                      │
│    • Call LM Studio API                                      │
│    • Parse response (```sql blocks, plain SELECT)            │
│    • Validate extracted SQL starts with SELECT               │
│    FALLBACK: Try demo exact-match for known questions        │
│    FALLBACK: Return "Could not generate SQL" if both fail    │
└─────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. GUARDRAILS (SQL validation)                               │
│    • Read-only: only SELECT allowed                          │
│    • Table whitelist: only schema tables/views               │
│    • No multiple statements                                  │
│    FALLBACK: Return "Generated query rejected" + reason      │
└─────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. EXECUTION                                                 │
│    • Check DB exists                                         │
│    • Add LIMIT 1000 if missing                               │
│    • Execute with 30s timeout                               │
│    FALLBACK: Return "Database not found" or SQL error        │
└─────────────────────────────────────────────────────────────┘
        │
        ▼
Response: { question, sql, results, columns, error, row_count, success }
```

## Error Scenarios & Fallbacks

| Scenario | Fallback |
|----------|----------|
| Empty input | Return error, no API call |
| Too long | Return error |
| SQL injection attempt | Return "Invalid input" |
| LLM unavailable | Demo exact-match |
| LLM returns garbage | Demo exact-match |
| LLM returns non-SELECT | Demo exact-match |
| Generated SQL fails guardrails | Return rejection reason |
| DB not found | Return "Run seed_data.py" |
| SQL execution error | Return error message |
| Unexpected exception | Catch in main, return "Unexpected error" |

## Entity Extraction

After input validation, we extract entities (time_range, top_n, verticals) for logging and future use:
- `last week` → time_range: last_week
- `top 5` → top_n: 5
- `fintech` → verticals: [fintech]

## Files

- `input_validation.py` — Stage 1 + entity extraction
- `prompt.py` — Stage 2 (schema, definitions, few-shot)
- `llm.py` — Stage 3 (LM Studio + demo fallback)
- `executor.py` — Stages 4 & 5 (guardrails + execution)
- `pipeline.py` — Orchestrator (glues all stages)
