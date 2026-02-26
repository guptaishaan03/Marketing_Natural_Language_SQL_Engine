"""
Input validation for natural language questions.
Validates, sanitizes, and checks intent before passing to LLM.
"""
import re
from dataclasses import dataclass

MAX_LENGTH = 500
MIN_LENGTH = 2

# Block only obvious SQL injection, not benign phrases
SQL_INJECTION_PATTERNS = [
    r";\s*(?:DROP|DELETE|INSERT|UPDATE|TRUNCATE)",
    r"'\s*;\s*",
    r"--\s*$",
    r"/\*.*\*/",
    r"UNION\s+SELECT",
    r"0x[0-9a-f]+",
]
SQL_INJECTION_RE = re.compile("|".join(SQL_INJECTION_PATTERNS), re.IGNORECASE)

# Minimal data-question indicators (reject if none match)
DATA_QUESTION_INDICATORS = [
    r"\b(how many|what|which|show|list|total|count|sum|average|top|best|worst)\b",
    r"\b(leads?|clicks?|affiliates?|campaigns?|revenue|commission|conversion)\b",
    r"\b(last week|last month|this month|yesterday|today)\b",
]
DATA_QUESTION_RE = re.compile("|".join(DATA_QUESTION_INDICATORS), re.IGNORECASE)

# Schema terms — question must reference at least one (reject "who is a pig", etc.)
SCHEMA_TERMS = [
    "affiliate", "affiliates", "campaign", "campaigns", "lead", "leads", "click", "clicks",
    "conversion", "conversions", "commission", "commissions", "revenue", "revenues",
    "fraud", "vertical", "verticals", "brand", "traffic", "funded", "cpa", "margin", "ltv",
    "fintech", "insurance", "clinical", "legal", "ecommerce",
]
SCHEMA_TERMS_RE = re.compile("|".join(rf"\b{re.escape(t)}\b" for t in SCHEMA_TERMS), re.IGNORECASE)

INVALID_QUESTION_ERROR = (
    "This question doesn't relate to our data. We have information about affiliates, "
    "campaigns, leads, clicks, revenue, commissions, and conversions. "
    "Please refer to the suggestions below for valid question ideas."
)


@dataclass
class ValidationResult:
    valid: bool
    error: str | None
    sanitized: str


def validate_input(question: str) -> ValidationResult:
    """
    Validate and sanitize user input.
    Returns ValidationResult with valid flag, error message, and sanitized text.
    """
    if not question or not isinstance(question, str):
        return ValidationResult(False, "Question cannot be empty", "")

    sanitized = question.strip()
    if len(sanitized) < MIN_LENGTH:
        return ValidationResult(False, "Question too short", sanitized)
    if len(sanitized) > MAX_LENGTH:
        return ValidationResult(
            False,
            f"Question too long (max {MAX_LENGTH} chars). Please shorten.",
            sanitized[:MAX_LENGTH],
        )

    # Check for SQL injection attempts
    if SQL_INJECTION_RE.search(sanitized):
        return ValidationResult(
            False,
            "Invalid input detected. Please ask a business question in plain English.",
            sanitized,
        )

    # Reject questions that don't reference any schema entity (e.g. "who is a pig?")
    if not SCHEMA_TERMS_RE.search(sanitized):
        return ValidationResult(
            False,
            INVALID_QUESTION_ERROR,
            sanitized,
        )

    return ValidationResult(True, None, sanitized)


def extract_entities(question: str) -> dict:
    """
    Extract simple entities from question (for logging/future use).
    Returns dict with time_range, top_n, verticals, etc.
    """
    q = question.lower()
    entities = {}
    if re.search(r"\blast\s+(?:7\s+)?days?\b", q):
        entities["time_range"] = "last_7_days"
    elif re.search(r"\blast\s+week\b", q):
        entities["time_range"] = "last_week"
    elif re.search(r"\blast\s+month\b", q):
        entities["time_range"] = "last_month"
    elif re.search(r"\bthis\s+month\b", q):
        entities["time_range"] = "this_month"
    elif re.search(r"\bthis\s+year\b|\bytd\b", q):
        entities["time_range"] = "ytd"
    top = re.search(r"\btop\s+(\d+)\b", q)
    if top:
        entities["top_n"] = int(top.group(1))
    for v in ["fintech", "insurance", "clinical", "legal", "ecommerce"]:
        if v in q:
            entities.setdefault("verticals", []).append(v)
            break
    return entities
