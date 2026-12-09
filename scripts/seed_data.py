#!/usr/bin/env python3
"""
Generate synthetic seed data for Affiliati NL-to-SQL prototype.
Creates 10K+ rows across affiliates, campaigns, clicks, leads, conversions, commissions, revenue.
"""
import os
import sqlite3
import random
from datetime import datetime, timedelta
from pathlib import Path

# Determinism (hardening step 0): a pinned RNG seed and a fixed reference
# "now" make the seeded database byte-reproducible, so eval scores are
# comparable across runs and days. Override the reference date only via
# SEED_NOW (ISO format) when intentionally re-baselining the dataset.
random.seed(20261202)
REFERENCE_NOW = (datetime.fromisoformat(os.environ["SEED_NOW"])
                 if os.environ.get("SEED_NOW") else datetime(2026, 12, 2, 12, 0, 0))

# Paths
ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "affiliati.db"
SCHEMA_PATH = ROOT / "config" / "schema_sqlite.sql"

# Constants
VERTICALS = ["fintech", "insurance", "clinical", "legal", "ecommerce"]
TRAFFIC_SOURCES = ["affiliate", "paid_media", "owned"]
LEAD_STATUSES = ["submitted", "approved", "rejected", "funded"]
CONVERSION_TYPES = ["funded", "approved", "purchased", "enrolled"]
PRICING_MODELS = ["CPA", "CPL", "RevShare"]
COUNTRIES = ["US", "UK", "CA", "AU", "DE"]
DEVICE_TYPES = ["mobile", "desktop", "tablet"]

# Brand name components for campaigns
BRAND_PREFIXES = ["Swift", "Prime", "Clear", "Secure", "Smart", "Fast", "Trust", "Elite"]
BRAND_SUFFIXES = ["Finance", "Loans", "Insurance", "Legal", "Health", "Shop", "Pay"]


def generate_affiliates(n: int = 30) -> list[tuple]:
    """Generate affiliate records."""
    affiliates = []
    for i in range(1, n + 1):
        name = f"Affiliate_{i}" if i <= 10 else f"Partner_{i}"
        vertical = random.choice(VERTICALS)
        status = "active" if random.random() > 0.1 else "paused"
        join_date = (REFERENCE_NOW - timedelta(days=random.randint(90, 730))).strftime("%Y-%m-%d")
        affiliates.append((name, vertical, status, join_date))
    return affiliates


def generate_campaigns(n: int = 25) -> list[tuple]:
    """Generate campaign records."""
    campaigns = []
    for i in range(1, n + 1):
        brand = f"{random.choice(BRAND_PREFIXES)}{random.choice(BRAND_SUFFIXES)}_{i}"
        vertical = random.choice(VERTICALS)
        pricing = random.choice(PRICING_MODELS)
        status = "active" if random.random() > 0.15 else "paused"
        start = (REFERENCE_NOW - timedelta(days=random.randint(60, 365))).strftime("%Y-%m-%d")
        end = None if status == "active" else (REFERENCE_NOW - timedelta(days=random.randint(1, 30))).strftime("%Y-%m-%d")
        campaigns.append((brand, vertical, pricing, status, start, end))
    return campaigns


def generate_clicks(n: int, affiliate_ids: list[int], campaign_windows: list[tuple]) -> list[tuple]:
    """Generate click events. Each click must fall within its campaign's active window."""
    clicks = []
    for i in range(n):
        campaign_id, start_str, end_str = random.choice(campaign_windows)
        start = datetime.strptime(start_str, "%Y-%m-%d")
        end = datetime.strptime(end_str, "%Y-%m-%d") if end_str else REFERENCE_NOW
        span_sec = max(0, int((end - start).total_seconds()))
        event_ts = start + timedelta(seconds=random.randint(0, span_sec) if span_sec > 0 else 0)
        event_ts_str = event_ts.strftime("%Y-%m-%d %H:%M:%S")
        affiliate_id = random.choice(affiliate_ids)
        traffic = random.choice(TRAFFIC_SOURCES)
        geo = random.choice(COUNTRIES)
        device = random.choice(DEVICE_TYPES)
        clicks.append((campaign_id, affiliate_id, traffic, event_ts_str, geo, device))
    return clicks


def generate_leads(clicks: list[tuple], affiliate_ids: list[int], campaign_ids: list[int]) -> list[tuple]:
    """Generate leads from ~15% of clicks."""
    leads = []
    lead_click_ids = set()
    for click in clicks:
        if random.random() < 0.15:  # ~15% conversion to lead
            click_id = click[0]  # We need click_id - clicks are (campaign_id, affiliate_id, ...)
            lead_click_ids.add(click_id)
    # Rebuild with click_id - clicks from DB will have click_id as first col after insert
    # Actually we're building before insert. Let me change: we'll pass (click_id, campaign_id, affiliate_id, ...)
    # Simpler: generate leads with indices. We'll insert clicks first, then use click_id.
    return None  # Will be generated after clicks are inserted


def run():
    """Create DB, run schema, insert seed data."""
    (ROOT / "data").mkdir(exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()  # Fresh DB for reproducibility

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # Run schema
    cur.executescript(SCHEMA_PATH.read_text())
    conn.commit()

    # 1. Affiliates
    affiliates = generate_affiliates(30)
    cur.executemany(
        "INSERT INTO affiliates (name, vertical_focus, status, join_date) VALUES (?, ?, ?, ?)",
        affiliates,
    )
    affiliate_ids = list(range(1, len(affiliates) + 1))

    # 2. Campaigns
    campaigns = generate_campaigns(25)
    cur.executemany(
        "INSERT INTO campaigns (brand_name, vertical, pricing_model, status, start_date, end_date) VALUES (?, ?, ?, ?, ?, ?)",
        campaigns,
    )
    campaign_windows = [(i + 1, c[4], c[5]) for i, c in enumerate(campaigns)]  # (id, start, end)

    # 3. Clicks (12K) - each click within campaign's active window
    clicks = generate_clicks(12_000, affiliate_ids, campaign_windows)
    cur.executemany(
        "INSERT INTO clicks (campaign_id, affiliate_id, traffic_source, event_ts, geo_country, device_type) VALUES (?, ?, ?, ?, ?, ?)",
        clicks,
    )
    conn.commit()
    click_count = cur.execute("SELECT COUNT(*) FROM clicks").fetchone()[0]
    click_ids_with_lead = random.sample(
        range(1, click_count + 1),
        k=min(2000, click_count),  # ~2K leads
    )

    # 4. Leads (created_at must be >= click event_ts)
    for i, click_id in enumerate(click_ids_with_lead):
        cur.execute("SELECT campaign_id, affiliate_id, event_ts FROM clicks WHERE click_id = ?", (click_id,))
        row = cur.fetchone()
        campaign_id, affiliate_id, click_ts_str = row[0], row[1], row[2]
        click_ts = datetime.strptime(click_ts_str, "%Y-%m-%d %H:%M:%S")
        # Lead happens after click: +0 to 10 minutes
        created = (click_ts + timedelta(seconds=random.randint(0, 600))).strftime("%Y-%m-%d %H:%M:%S")
        status = random.choices(LEAD_STATUSES, weights=[20, 25, 15, 40])[0]  # More funded
        time_on_page = random.randint(5, 300) if random.random() > 0.1 else random.randint(1, 4)  # Some fast = suspicious
        fraud_score = round(random.uniform(0, 100), 2)
        cur.execute(
            "INSERT INTO leads (click_id, campaign_id, affiliate_id, status, created_at, time_on_page_sec, fraud_score) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (click_id, campaign_id, affiliate_id, status, created, time_on_page, fraud_score),
        )
    conn.commit()

    # 5. Conversions (for funded leads; created_at must be >= lead created_at, <= now)
    now = REFERENCE_NOW
    cur.execute("SELECT lead_id, created_at FROM leads WHERE status = 'funded'")
    funded_leads = cur.fetchall()
    for lead_id, lead_created_str in funded_leads:
        lead_created = datetime.strptime(lead_created_str, "%Y-%m-%d %H:%M:%S")
        conv_type = random.choice(["funded", "approved", "purchased"])
        amount = round(random.uniform(50, 500), 2)
        # Conversion after lead, but not in future
        max_days = min(30, (now - lead_created).days)
        created = (lead_created + timedelta(days=random.randint(0, max(0, max_days)))).strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            "INSERT INTO conversions (lead_id, type, amount, created_at) VALUES (?, ?, ?, ?)",
            (lead_id, conv_type, amount, created),
        )
    conn.commit()

    # 6. Commissions (for funded leads; paid_at must be >= lead created_at, <= now)
    now = REFERENCE_NOW
    cur.execute("SELECT lead_id, affiliate_id, created_at FROM leads WHERE status = 'funded'")
    for lead_id, affiliate_id, lead_created_str in cur.fetchall():
        lead_created = datetime.strptime(lead_created_str, "%Y-%m-%d %H:%M:%S")
        amount = round(random.uniform(20, 150), 2)
        # Commission paid after lead, but not in future
        max_days = min(14, (now - lead_created).days)
        paid_at = (lead_created + timedelta(days=random.randint(0, max(0, max_days)))).strftime("%Y-%m-%d %H:%M:%S")
        cur.execute(
            "INSERT INTO commissions (lead_id, affiliate_id, amount, status, paid_at) VALUES (?, ?, ?, 'paid', ?)",
            (lead_id, affiliate_id, amount, paid_at),
        )
    conn.commit()

    # 7. Revenue (for subset of funded leads)
    cur.execute("SELECT lead_id FROM leads WHERE status = 'funded'")
    funded = [r[0] for r in cur.fetchall()]
    revenue_leads = random.sample(funded, k=min(len(funded), len(funded) // 2))
    for lead_id in revenue_leads:
        amount = round(random.uniform(100, 800), 2)
        start = (REFERENCE_NOW - timedelta(days=random.randint(30, 90))).strftime("%Y-%m-%d")
        end = (REFERENCE_NOW - timedelta(days=random.randint(0, 30))).strftime("%Y-%m-%d")
        cur.execute(
            "INSERT INTO revenue (lead_id, amount, period_start, period_end, created_at) VALUES (?, ?, ?, ?, ?)",
            (lead_id, amount, start, end, REFERENCE_NOW.strftime("%Y-%m-%d %H:%M:%S")),
        )
    conn.commit()

    # Verify
    counts = {}
    for table in ["affiliates", "campaigns", "clicks", "leads", "conversions", "commissions", "revenue"]:
        counts[table] = cur.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    # Test views
    funnel_rows = cur.execute("SELECT COUNT(*) FROM v_funnel_by_campaign").fetchone()[0]
    perf_rows = cur.execute("SELECT COUNT(*) FROM v_affiliate_performance").fetchone()[0]

    conn.close()

    print("✅ Step 1 complete: Schema + seed data")
    print(f"   Rows: {counts}")
    print(f"   Views: v_funnel_by_campaign={funnel_rows} rows, v_affiliate_performance={perf_rows} rows")
    print(f"   DB: {DB_PATH}")


if __name__ == "__main__":
    run()
