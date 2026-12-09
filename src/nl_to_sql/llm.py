"""
LLM client for text-to-SQL. Supports LM Studio (OpenAI-compatible API).
Falls back to demo exact-match when LLM unavailable or fails.
"""
import os
import re
from .prompt import build_prompt, FEW_SHOT_EXAMPLES

# LM Studio config (set via env or defaults)
LM_STUDIO_BASE_URL = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234/v1")
LM_STUDIO_API_KEY = os.getenv("LM_STUDIO_API_KEY", "lm-studio")  # LM Studio accepts any key when local
LM_STUDIO_MODEL = os.getenv("LM_STUDIO_MODEL", "qwen2.5-vl-3b-instruct")

# Use LLM when base URL is set and reachable; else demo fallback
LLM_ENABLED = os.getenv("LLM_ENABLED", "true").lower() in ("true", "1", "yes")

DEMO_QUESTIONS = {ex["question"].lower().strip(): ex["sql"] for ex in FEW_SHOT_EXAMPLES}


def _check_invalid(text: str) -> str | None:
    """If LLM responded with INVALID:, return the reason; else None."""
    if not text or not isinstance(text, str):
        return None
    text = text.strip()
    if text.upper().startswith("INVALID:"):
        reason = text[8:].strip()
        return reason or "Question cannot be answered with our schema."
    return None


def _extract_sql(text: str) -> str | None:
    """Extract SQL from LLM response. Handles ```sql blocks and plain SQL."""
    if not text or not isinstance(text, str):
        return None
    text = text.strip()
    if text.upper().startswith("INVALID:"):
        return None  # Don't treat INVALID as SQL
    # Try ```sql ... ``` block first
    match = re.search(r"```(?:sql)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if match:
        sql = match.group(1).strip()
    elif "SELECT" in text.upper():
        upper = text.upper()
        # Start at WITH when a CTE precedes the SELECT, else at the SELECT.
        starts = [i for i in (upper.find("WITH"), upper.index("SELECT")) if i >= 0]
        sql = text[min(starts):].strip()
    else:
        sql = text if text.upper().startswith(("SELECT", "WITH")) else None
    # Must be a SELECT or a CTE ending in SELECT (executor enforces the rest)
    if sql and sql.upper().strip().startswith(("SELECT", "WITH")):
        return sql
    return None


def _call_lm_studio(question: str, reference_date: str | None = None) -> str | None:
    """Call LM Studio API, return extracted SQL or None on failure."""
    try:
        from openai import OpenAI

        client = OpenAI(
            base_url=LM_STUDIO_BASE_URL,
            api_key=LM_STUDIO_API_KEY,
        )
        prompt = build_prompt(question, reference_date=reference_date)
        response = client.chat.completions.create(
            model=LM_STUDIO_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=512,
            temperature=0.1,
        )
        content = response.choices[0].message.content
        if not content:
            return None
        return _extract_sql(content)
    except Exception:
        return None


def _demo_fallback(question: str) -> str | None:
    """Return SQL for known questions (exact match)."""
    q = question.lower().strip()
    return DEMO_QUESTIONS.get(q)


def generate_sql(question: str, reference_date: str | None = None) -> tuple[str | None, str | None]:
    """
    Generate SQL from natural language question.
    Returns (sql, error). If error is set, sql is None and error explains why.
    Uses LM Studio when enabled; falls back to demo exact-match on failure.
    """
    if LLM_ENABLED:
        try:
            from openai import OpenAI
            client = OpenAI(base_url=LM_STUDIO_BASE_URL, api_key=LM_STUDIO_API_KEY)
            prompt = build_prompt(question, reference_date=reference_date)
            response = client.chat.completions.create(
                model=LM_STUDIO_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=512,
                temperature=0.1,
            )
            content = response.choices[0].message.content
            if content:
                invalid_reason = _check_invalid(content)
                if invalid_reason:
                    return None, f"Invalid question: {invalid_reason}. Please refer to the suggestions below for valid question ideas."
                sql = _extract_sql(content)
                if sql:
                    return sql, None
        except Exception:
            pass
        sql = _demo_fallback(question)
        return (sql, None) if sql else (None, None)
    sql = _demo_fallback(question)
    return (sql, None) if sql else (None, None)


def get_prompt_for_question(question: str) -> str:
    """Return the prompt that would be sent to the LLM."""
    return build_prompt(question)
