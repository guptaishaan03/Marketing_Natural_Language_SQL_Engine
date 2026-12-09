"""
Schema-aware prompt builder for NL-to-SQL.
Provides DDL, business definitions, date guidance, and validated few-shot examples.
Source of truth: config/schema_sqlite.sql — keep in sync.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

# Schema DDL — include date types to avoid wrong date functions
SCHEMA_DDL = """
Tables (date columns are TEXT in SQLite, use datetime()/date()/strftime()):
- affiliates (affiliate_id, name, vertical_focus, status, join_date DATE)
- campaigns (campaign_id, brand_name, vertical, pricing_model, status, start_date DATE, end_date DATE)
- clicks (click_id, campaign_id, affiliate_id, traffic_source, event_ts DATETIME, geo_country, device_type)
- leads (lead_id, click_id, campaign_id, affiliate_id, status, created_at DATETIME, time_on_page_sec, fraud_score 0-100)
- conversions (conversion_id, lead_id, type, amount, created_at DATETIME)
- commissions (commission_id, lead_id, affiliate_id, amount, status, paid_at DATETIME)
- revenue (revenue_id, lead_id, amount, period_start DATE, period_end DATE, created_at DATETIME)

Views (use for pre-computed metrics):
- v_funnel_by_campaign (campaign_id, brand_name, vertical, clicks, leads, funded, click_to_lead_pct, lead_to_funded_pct)
- v_affiliate_performance (affiliate_id, name, vertical_focus, total_leads, funded_leads, total_commission, total_revenue, cpa, margin)

Relationships:
- clicks.event_ts = when user clicked; leads.created_at = when form submitted (lead.created_at >= click.event_ts)
- leads.click_id -> clicks.click_id (one lead per click)
- leads.campaign_id, leads.affiliate_id must match the click's campaign_id, affiliate_id
- conversions/commissions/revenue: only for leads with status='funded'
"""

BUSINESS_DEFINITIONS = """
Business definitions:
- CPA = total_commission / funded_leads (Cost Per Acquisition)
- Conversion rate = leads / clicks (click-to-lead)
- Lead-to-funded rate = funded / leads (funded = status='funded')
- Margin = total_revenue - total_commission
- LTV = SUM(revenue.amount) per lead/customer over time
- Fraud rate = AVG(leads.fraud_score) or COUNT(WHERE fraud_score > 70) / total_leads
- Funnel: submitted -> approved -> funded (lead.status)
- Traffic sources: affiliate, paid_media, owned
- Verticals: fintech, insurance, clinical, legal, ecommerce
- Lead status: submitted, approved, rejected, funded
"""

DATE_HANDLING = """
SQLite date functions (use these):
- Last 7 days: datetime('now', '-7 days') or date('now', '-7 days')
- Last month (calendar): date('now', 'start of month', '-1 month') to date('now', 'start of month')
- This month: strftime('%Y-%m', column) = strftime('%Y-%m', 'now')
- This quarter: strftime('%Y', column) = strftime('%Y', 'now') AND CAST(strftime('%m', column) AS INT) BETWEEN 1 AND 3
- YTD: date(column) >= date('now', 'start of year')
- For time-window metrics: filter by the EVENT time (clicks.event_ts for clicks, leads.created_at for leads)
"""

FEW_SHOT_EXAMPLES = [
    {
        "question": "How many leads did we get last week?",
        "sql": "SELECT COUNT(*) AS lead_count FROM leads WHERE created_at >= datetime('now', '-7 days')",
    },
    {
        "question": "How many active affiliates do we have?",
        "sql": "SELECT COUNT(*) AS active_affiliates FROM affiliates WHERE status = 'active'",
    },
    {
        "question": "Total commissions paid this month",
        "sql": "SELECT COALESCE(SUM(amount), 0) AS total_commissions FROM commissions WHERE strftime('%Y-%m', paid_at) = strftime('%Y-%m', 'now')",
    },
    {
        "question": "List all campaigns in the fintech vertical",
        "sql": "SELECT campaign_id, brand_name, vertical, status FROM campaigns WHERE vertical = 'fintech'",
    },
    {
        "question": "What was our click-to-lead conversion rate last month?",
        "sql": """SELECT 
  ROUND(100.0 * COUNT(DISTINCT l.lead_id) / NULLIF(COUNT(DISTINCT c.click_id), 0), 2) AS click_to_lead_pct
FROM clicks c
LEFT JOIN leads l ON c.click_id = l.click_id
WHERE c.event_ts >= date('now', 'start of month', '-1 month')
  AND c.event_ts < date('now', 'start of month')""",
    },
    {
        "question": "Top 5 affiliates by total leads",
        "sql": """SELECT a.name, COUNT(l.lead_id) AS total_leads
FROM affiliates a
LEFT JOIN leads l ON a.affiliate_id = l.affiliate_id
GROUP BY a.affiliate_id
ORDER BY total_leads DESC
LIMIT 5""",
    },
    {
        "question": "Leads per day for the last 7 days",
        "sql": """SELECT date(created_at) AS day, COUNT(*) AS leads
FROM leads
WHERE created_at >= datetime('now', '-7 days')
GROUP BY date(created_at)
ORDER BY day""",
    },
    {
        "question": "Average fraud score by affiliate",
        "sql": """SELECT a.name, ROUND(AVG(l.fraud_score), 2) AS avg_fraud_score
FROM affiliates a
JOIN leads l ON a.affiliate_id = l.affiliate_id
GROUP BY a.affiliate_id
ORDER BY avg_fraud_score DESC""",
    },
    {
        "question": "Total revenue by vertical this year",
        "sql": """SELECT c.vertical, COALESCE(SUM(r.amount), 0) AS total_revenue
FROM campaigns c
JOIN leads l ON c.campaign_id = l.campaign_id
LEFT JOIN revenue r ON l.lead_id = r.lead_id AND r.period_start >= date('now', 'start of year')
GROUP BY c.vertical""",
    },
    # Question bank additions
    {
        "question": "Show me lead-to-funded rate by campaign for this quarter",
        "sql": """SELECT c.campaign_id, c.brand_name, c.vertical,
  COUNT(l.lead_id) AS leads,
  COUNT(CASE WHEN l.status = 'funded' THEN 1 END) AS funded,
  ROUND(100.0 * COUNT(CASE WHEN l.status = 'funded' THEN 1 END) / NULLIF(COUNT(l.lead_id), 0), 2) AS lead_to_funded_pct
FROM campaigns c
LEFT JOIN leads l ON c.campaign_id = l.campaign_id
  AND strftime('%Y', l.created_at) = strftime('%Y', 'now')
  AND CAST(strftime('%m', l.created_at) AS INT) BETWEEN 1 AND 3
GROUP BY c.campaign_id""",
    },
    {
        "question": "How many funded accounts did we get from affiliate 5 this week?",
        "sql": "SELECT COUNT(*) AS funded_count FROM leads WHERE affiliate_id = 5 AND status = 'funded' AND created_at >= datetime('now', '-7 days')",
    },
    {
        "question": "Which affiliates had the best CPA for fintech last month?",
        "sql": """SELECT a.name, ROUND(SUM(cm.amount) / NULLIF(COUNT(DISTINCT CASE WHEN l.status = 'funded' THEN l.lead_id END), 0), 2) AS cpa
FROM affiliates a
JOIN leads l ON a.affiliate_id = l.affiliate_id
JOIN campaigns c ON l.campaign_id = c.campaign_id AND c.vertical = 'fintech'
LEFT JOIN commissions cm ON l.lead_id = cm.lead_id
WHERE l.created_at >= date('now', 'start of month', '-1 month') AND l.created_at < date('now', 'start of month')
GROUP BY a.affiliate_id
ORDER BY cpa ASC
LIMIT 10""",
    },
    {
        "question": "Top 10 affiliates by revenue in the last 90 days",
        "sql": """SELECT a.name, COALESCE(SUM(r.amount), 0) AS total_revenue
FROM affiliates a
LEFT JOIN leads l ON a.affiliate_id = l.affiliate_id
LEFT JOIN revenue r ON l.lead_id = r.lead_id AND r.period_start >= date('now', '-90 days')
GROUP BY a.affiliate_id
ORDER BY total_revenue DESC
LIMIT 10""",
    },
    {
        "question": "Which affiliates have above-average fraud rates?",
        "sql": """SELECT a.name, ROUND(AVG(l.fraud_score), 2) AS avg_fraud_score
FROM affiliates a
JOIN leads l ON a.affiliate_id = l.affiliate_id
GROUP BY a.affiliate_id
HAVING AVG(l.fraud_score) > (SELECT AVG(fraud_score) FROM leads)""",
    },
    {
        "question": "Compare affiliate 1 vs affiliate 2 on conversion rate and total leads",
        "sql": """SELECT a.affiliate_id, a.name,
  COUNT(l.lead_id) AS total_leads,
  COUNT(CASE WHEN l.status = 'funded' THEN 1 END) AS funded,
  ROUND(100.0 * COUNT(CASE WHEN l.status = 'funded' THEN 1 END) / NULLIF(COUNT(l.lead_id), 0), 2) AS conversion_rate_pct
FROM affiliates a
LEFT JOIN leads l ON a.affiliate_id = l.affiliate_id
WHERE a.affiliate_id IN (1, 2)
GROUP BY a.affiliate_id""",
    },
    {
        "question": "What's our average fraud score by traffic source?",
        "sql": """SELECT c.traffic_source, ROUND(AVG(l.fraud_score), 2) AS avg_fraud_score
FROM clicks c
JOIN leads l ON c.click_id = l.click_id
GROUP BY c.traffic_source""",
    },
    {
        "question": "Which verticals have the highest number of leads?",
        "sql": """SELECT c.vertical, COUNT(l.lead_id) AS lead_count
FROM campaigns c
JOIN leads l ON c.campaign_id = l.campaign_id
GROUP BY c.vertical
ORDER BY lead_count DESC""",
    },
    {
        "question": "Show me campaigns with fraud rate above 5%",
        "sql": """SELECT c.campaign_id, c.brand_name, ROUND(AVG(l.fraud_score), 2) AS avg_fraud_score
FROM campaigns c
JOIN leads l ON c.campaign_id = l.campaign_id
GROUP BY c.campaign_id
HAVING AVG(l.fraud_score) > 5""",
    },
    {
        "question": "Total margin by vertical for this quarter",
        "sql": """SELECT c.vertical,
  COALESCE(SUM(r.amount), 0) - COALESCE(SUM(cm.amount), 0) AS margin
FROM campaigns c
JOIN leads l ON c.campaign_id = l.campaign_id
LEFT JOIN revenue r ON l.lead_id = r.lead_id
  AND strftime('%Y', r.period_start) = strftime('%Y', 'now')
  AND CAST(strftime('%m', r.period_start) AS INT) BETWEEN 1 AND 3
LEFT JOIN commissions cm ON l.lead_id = cm.lead_id
GROUP BY c.vertical""",
    },
    {
        "question": "Revenue vs commission cost by affiliate for insurance campaigns",
        "sql": """SELECT a.name, COALESCE(SUM(r.amount), 0) AS revenue, COALESCE(SUM(cm.amount), 0) AS commission_cost
FROM affiliates a
JOIN leads l ON a.affiliate_id = l.affiliate_id
JOIN campaigns c ON l.campaign_id = c.campaign_id AND c.vertical = 'insurance'
LEFT JOIN revenue r ON l.lead_id = r.lead_id
LEFT JOIN commissions cm ON l.lead_id = cm.lead_id
GROUP BY a.affiliate_id""",
    },
    {
        "question": "What's our blended CPA across all fintech campaigns?",
        "sql": """SELECT ROUND(SUM(cm.amount) / NULLIF(COUNT(DISTINCT CASE WHEN l.status = 'funded' THEN l.lead_id END), 0), 2) AS blended_cpa
FROM campaigns c
JOIN leads l ON c.campaign_id = l.campaign_id AND c.vertical = 'fintech'
LEFT JOIN commissions cm ON l.lead_id = cm.lead_id""",
    },
    {
        "question": "Month-over-month growth in funded accounts",
        "sql": """SELECT
  (SELECT COUNT(*) FROM leads WHERE status = 'funded' AND created_at >= date('now', 'start of month')) AS this_month,
  (SELECT COUNT(*) FROM leads WHERE status = 'funded' AND created_at >= date('now', 'start of month', '-1 month') AND created_at < date('now', 'start of month')) AS last_month,
  ROUND(100.0 * ((SELECT COUNT(*) FROM leads WHERE status = 'funded' AND created_at >= date('now', 'start of month')) - (SELECT COUNT(*) FROM leads WHERE status = 'funded' AND created_at >= date('now', 'start of month', '-1 month') AND created_at < date('now', 'start of month'))) / NULLIF((SELECT COUNT(*) FROM leads WHERE status = 'funded' AND created_at >= date('now', 'start of month', '-1 month') AND created_at < date('now', 'start of month')), 0), 2) AS mom_growth_pct""",
    },
    {
        "question": "YTD revenue by campaign",
        "sql": """SELECT c.campaign_id, c.brand_name, COALESCE(SUM(r.amount), 0) AS ytd_revenue
FROM campaigns c
JOIN leads l ON c.campaign_id = l.campaign_id
LEFT JOIN revenue r ON l.lead_id = r.lead_id AND r.period_start >= date('now', 'start of year')
GROUP BY c.campaign_id
ORDER BY ytd_revenue DESC""",
    },
]


def build_prompt(question: str, include_examples: bool = True,
                 reference_date: str | None = None) -> str:
    """Build the full prompt for the LLM.

    reference_date anchors relative dates ("last week") to the DATA, not the
    wall clock: the seeded dataset's clock is its own MAX timestamp, and as
    real time passes, 'now' drifts away from the data until every relative
    question silently returns empty. When provided, it is stated explicitly
    and overrides the 'now' guidance below.
    """
    parts = [
        "You are a SQL expert for a performance marketing company (Affiliati).",
        "Generate READ-ONLY SQL (SELECT only) for SQLite.",
        "Return ONLY the SQL query, no explanation.",
        "If the question cannot be answered with the schema (e.g. references non-existent entities like 'pig', 'dog', or unrelated topics), respond with exactly: INVALID: <brief reason>",
        "",
        "Schema:",
        SCHEMA_DDL.strip(),
        "",
        BUSINESS_DEFINITIONS.strip(),
        "",
        "Date handling:",
        DATE_HANDLING.strip(),
    ]
    if reference_date:
        parts.append(f"IMPORTANT: for this dataset, 'today' is {reference_date}. "
                     "Interpret every relative date against that date, not the real current date.")
    if include_examples:
        parts.append("")
        parts.append("Examples:")
        for ex in FEW_SHOT_EXAMPLES:
            parts.append(f"Q: {ex['question']}")
            parts.append(f"SQL: {ex['sql']}")
            parts.append("")
        parts.append("")
    parts.append(f"Q: {question}")
    parts.append("SQL:")
    return "\n".join(parts)


def get_schema_ddl() -> str:
    """Return schema DDL for reference."""
    return SCHEMA_DDL


def get_few_shot_examples() -> list[dict]:
    """Return few-shot examples."""
    return FEW_SHOT_EXAMPLES.copy()
