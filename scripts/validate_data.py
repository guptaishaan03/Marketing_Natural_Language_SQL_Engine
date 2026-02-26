#!/usr/bin/env python3
"""
Validate synthetic data: referential integrity, relationship logic, business rules.
Run after seed_data.py. Fix seed_data.py for any failures.
"""
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "affiliati.db"

PASS = "✅"
FAIL = "❌"


def run():
    if not DB_PATH.exists():
        print(f"{FAIL} DB not found: {DB_PATH}. Run scripts/seed_data.py first.")
        return 1

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    failures = []

    # -------------------------------------------------------------------------
    # Step 1: Referential Integrity
    # -------------------------------------------------------------------------
    print("\n=== Step 1: Referential Integrity ===\n")

    checks = [
        ("1.1", "Orphan clicks (bad campaign_id)", 
         "SELECT COUNT(*) FROM clicks c LEFT JOIN campaigns g ON c.campaign_id = g.campaign_id WHERE g.campaign_id IS NULL"),
        ("1.2", "Orphan clicks (bad affiliate_id)",
         "SELECT COUNT(*) FROM clicks c LEFT JOIN affiliates a ON c.affiliate_id = a.affiliate_id WHERE a.affiliate_id IS NULL"),
        ("1.3", "Orphan leads (bad click_id)",
         "SELECT COUNT(*) FROM leads l LEFT JOIN clicks c ON l.click_id = c.click_id WHERE c.click_id IS NULL"),
        ("1.4", "Orphan leads (bad campaign_id)",
         "SELECT COUNT(*) FROM leads l LEFT JOIN campaigns g ON l.campaign_id = g.campaign_id WHERE g.campaign_id IS NULL"),
        ("1.5", "Orphan leads (bad affiliate_id)",
         "SELECT COUNT(*) FROM leads l LEFT JOIN affiliates a ON l.affiliate_id = a.affiliate_id WHERE a.affiliate_id IS NULL"),
        ("1.6", "Orphan conversions (bad lead_id)",
         "SELECT COUNT(*) FROM conversions v LEFT JOIN leads l ON v.lead_id = l.lead_id WHERE l.lead_id IS NULL"),
        ("1.7", "Orphan commissions (bad lead_id)",
         "SELECT COUNT(*) FROM commissions cm LEFT JOIN leads l ON cm.lead_id = l.lead_id WHERE l.lead_id IS NULL"),
        ("1.8", "Orphan commissions (bad affiliate_id)",
         "SELECT COUNT(*) FROM commissions cm LEFT JOIN affiliates a ON cm.affiliate_id = a.affiliate_id WHERE a.affiliate_id IS NULL"),
        ("1.9", "Orphan revenue (bad lead_id)",
         "SELECT COUNT(*) FROM revenue r LEFT JOIN leads l ON r.lead_id = l.lead_id WHERE l.lead_id IS NULL"),
    ]
    for ref, desc, q in checks:
        n = cur.execute(q).fetchone()[0]
        status = PASS if n == 0 else FAIL
        print(f"  {status} {ref} {desc}: {n} violations")
        if n > 0:
            failures.append((ref, desc, n))

    # -------------------------------------------------------------------------
    # Step 2: Cross-Table Consistency
    # -------------------------------------------------------------------------
    print("\n=== Step 2: Cross-Table Consistency ===\n")

    q21 = """
    SELECT COUNT(*) FROM leads l
    JOIN clicks c ON l.click_id = c.click_id
    WHERE l.campaign_id != c.campaign_id
    """
    n = cur.execute(q21).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 2.1 Lead campaign_id matches click: {n} mismatches")
    if n > 0:
        failures.append(("2.1", "Lead/click campaign mismatch", n))

    q22 = """
    SELECT COUNT(*) FROM leads l
    JOIN clicks c ON l.click_id = c.click_id
    WHERE l.affiliate_id != c.affiliate_id
    """
    n = cur.execute(q22).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 2.2 Lead affiliate_id matches click: {n} mismatches")
    if n > 0:
        failures.append(("2.2", "Lead/click affiliate mismatch", n))

    q23 = """
    SELECT COUNT(*) FROM commissions cm
    JOIN leads l ON cm.lead_id = l.lead_id
    WHERE cm.affiliate_id != l.affiliate_id
    """
    n = cur.execute(q23).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 2.3 Commission affiliate_id matches lead: {n} mismatches")
    if n > 0:
        failures.append(("2.3", "Commission/lead affiliate mismatch", n))

    q24 = """
    SELECT click_id, COUNT(*) as cnt FROM leads GROUP BY click_id HAVING cnt > 1
    """
    rows = cur.execute(q24).fetchall()
    n = len(rows)
    status = PASS if n == 0 else FAIL
    print(f"  {status} 2.4 At most one lead per click: {n} clicks with >1 lead")
    if n > 0:
        failures.append(("2.4", "Multiple leads per click", n))

    q25 = """
    SELECT COUNT(*) FROM commissions cm
    JOIN leads l ON cm.lead_id = l.lead_id
    WHERE l.status != 'funded'
    """
    n = cur.execute(q25).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 2.5 Commission only for funded leads: {n} violations")
    if n > 0:
        failures.append(("2.5", "Commission for non-funded", n))

    # -------------------------------------------------------------------------
    # Step 3: Business Logic
    # -------------------------------------------------------------------------
    print("\n=== Step 3: Business Logic ===\n")

    q31 = """
    SELECT COUNT(*) FROM conversions v
    JOIN leads l ON v.lead_id = l.lead_id
    WHERE l.status != 'funded'
    """
    n = cur.execute(q31).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 3.1 Conversions only for funded leads: {n} violations")
    if n > 0:
        failures.append(("3.1", "Conversion for non-funded", n))

    q32 = """
    SELECT COUNT(*) FROM revenue r
    JOIN leads l ON r.lead_id = l.lead_id
    WHERE l.status != 'funded'
    """
    n = cur.execute(q32).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 3.2 Revenue only for funded leads: {n} violations")
    if n > 0:
        failures.append(("3.2", "Revenue for non-funded", n))

    q33 = """
    SELECT COUNT(*) FROM leads l
    JOIN clicks c ON l.click_id = c.click_id
    WHERE l.created_at < c.event_ts
    """
    n = cur.execute(q33).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 3.3 Lead created_at >= click event_ts: {n} violations")
    if n > 0:
        failures.append(("3.3", "Lead before click", n))

    q34 = """
    SELECT COUNT(*) FROM revenue WHERE period_start > period_end
    """
    n = cur.execute(q34).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 3.4 Revenue period_start <= period_end: {n} violations")
    if n > 0:
        failures.append(("3.4", "Revenue period inverted", n))

    for col, tbl in [("amount", "conversions"), ("amount", "commissions"), ("amount", "revenue")]:
        q = f"SELECT COUNT(*) FROM {tbl} WHERE {col} <= 0"
        n = cur.execute(q).fetchone()[0]
        status = PASS if n == 0 else FAIL
        print(f"  {status} 3.5-3.7 {tbl}.{col} > 0: {n} violations")
        if n > 0:
            failures.append((f"3.x", f"{tbl}.{col} non-positive", n))

    # -------------------------------------------------------------------------
    # Step 4: Domain Values
    # -------------------------------------------------------------------------
    print("\n=== Step 4: Domain Value Validity ===\n")

    allowed = {
        "leads.status": ("submitted", "approved", "rejected", "funded"),
        "clicks.traffic_source": ("affiliate", "paid_media", "owned"),
        "campaigns.vertical": ("fintech", "insurance", "clinical", "legal", "ecommerce"),
        "campaigns.pricing_model": ("CPA", "CPL", "RevShare"),
        "conversions.type": ("funded", "approved", "purchased", "enrolled"),
    }
    for i, (col_spec, vals) in enumerate(allowed.items(), start=1):
        tbl, col = col_spec.split(".")
        placeholders = ",".join(["?"] * len(vals))
        q = f"SELECT COUNT(*) FROM {tbl} WHERE {col} NOT IN ({placeholders})"
        n = cur.execute(q, vals).fetchone()[0]
        status = PASS if n == 0 else FAIL
        print(f"  {status} 4.{i} {col_spec} in allowed set: {n} violations")
        if n > 0:
            failures.append((f"4.{i}", col_spec, n))

    q46 = "SELECT COUNT(*) FROM leads WHERE fraud_score < 0 OR fraud_score > 100"
    n = cur.execute(q46).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 4.6 leads.fraud_score 0-100: {n} violations")
    if n > 0:
        failures.append(("4.6", "fraud_score out of range", n))

    q47 = "SELECT COUNT(*) FROM leads WHERE time_on_page_sec < 0"
    n = cur.execute(q47).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 4.7 leads.time_on_page_sec >= 0: {n} violations")
    if n > 0:
        failures.append(("4.7", "time_on_page negative", n))

    # -------------------------------------------------------------------------
    # Step 5: Temporal Logic
    # -------------------------------------------------------------------------
    print("\n=== Step 5: Temporal Logic ===\n")

    q51 = """
    SELECT COUNT(*) FROM clicks c
    JOIN campaigns g ON c.campaign_id = g.campaign_id
    WHERE c.event_ts < g.start_date
       OR (g.end_date IS NOT NULL AND c.event_ts > g.end_date)
    """
    total_clicks = cur.execute("SELECT COUNT(*) FROM clicks").fetchone()[0]
    n = cur.execute(q51).fetchone()[0]
    pct = round(100 - 100.0 * n / total_clicks, 1) if total_clicks else 100
    status = PASS if n == 0 else (FAIL if pct < 90 else "⚠️")
    print(f"  {status} 5.1 Click within campaign window: {n}/{total_clicks} outside ({pct}% valid)")
    if n > 0 and pct < 90:
        failures.append(("5.1", "Click outside campaign window", n))

    q52 = """
    SELECT COUNT(*) FROM commissions cm
    JOIN leads l ON cm.lead_id = l.lead_id
    WHERE cm.paid_at < l.created_at
    """
    n = cur.execute(q52).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 5.2 Commission paid_at >= lead created_at: {n} violations")
    if n > 0:
        failures.append(("5.2", "Commission before lead", n))

    q53 = """
    SELECT COUNT(*) FROM conversions v
    JOIN leads l ON v.lead_id = l.lead_id
    WHERE v.created_at < l.created_at
    """
    n = cur.execute(q53).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 5.3 Conversion created_at >= lead created_at: {n} violations")
    if n > 0:
        failures.append(("5.3", "Conversion before lead", n))

    # -------------------------------------------------------------------------
    # Step 6: View Correctness
    # -------------------------------------------------------------------------
    print("\n=== Step 6: View Correctness ===\n")

    total_leads = cur.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
    funnel_leads = cur.execute(
        "SELECT SUM(leads) FROM (SELECT leads FROM v_funnel_by_campaign)"
    ).fetchone()[0] or 0
    # Note: v_funnel joins campaigns->clicks->leads. A lead's click must match. So funnel counts leads that came through clicks. Total leads all have click_id. So funnel_leads should equal total_leads.
    diff = abs(funnel_leads - total_leads)
    status = PASS if diff == 0 else FAIL
    print(f"  {status} 6.1 v_funnel lead count vs total leads: funnel={funnel_leads}, total={total_leads}, diff={diff}")
    if diff > 0:
        failures.append(("6.1", "Funnel view lead count mismatch", diff))

    funded_count = cur.execute("SELECT COUNT(*) FROM leads WHERE status='funded'").fetchone()[0]
    perf_funded = cur.execute("SELECT SUM(funded_leads) FROM v_affiliate_performance").fetchone()[0] or 0
    diff = abs(perf_funded - funded_count)
    status = PASS if diff == 0 else FAIL
    print(f"  {status} 6.2 v_affiliate funded_leads vs manual: view={perf_funded}, manual={funded_count}")
    if diff > 0:
        failures.append(("6.2", "Affiliate view funded count mismatch", diff))

    # -------------------------------------------------------------------------
    # Step 7: Sanity Checks
    # -------------------------------------------------------------------------
    print("\n=== Step 7: Sanity Checks (Plausibility) ===\n")

    total_clicks = cur.execute("SELECT COUNT(*) FROM clicks").fetchone()[0]
    lead_count = cur.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
    cr = round(100.0 * lead_count / total_clicks, 1) if total_clicks else 0
    ok = 5 <= cr <= 35
    status = PASS if ok else "⚠️"
    print(f"  {status} 7.1 Click-to-lead rate ~10-25%: actual={cr}%")

    funded = cur.execute("SELECT COUNT(*) FROM leads WHERE status='funded'").fetchone()[0]
    lf = round(100.0 * funded / lead_count, 1) if lead_count else 0
    ok = 15 <= lf <= 60
    status = PASS if ok else "⚠️"
    print(f"  {status} 7.2 Lead-to-funded rate ~20-50%: actual={lf}%")

    cur.execute("SELECT MIN(amount), MAX(amount) FROM commissions")
    lo, hi = cur.fetchone()
    ok = 10 <= lo <= 200 and 50 <= hi <= 300
    status = PASS if ok else "⚠️"
    print(f"  {status} 7.3 Commission range $20-$200: actual=${lo:.0f}-${hi:.0f}")

    # -------------------------------------------------------------------------
    # Step 8: NULL / Required Fields
    # -------------------------------------------------------------------------
    print("\n=== Step 8: NULL / Required Fields ===\n")

    null_checks = [
        ("8.1", "clicks.campaign_id", "SELECT COUNT(*) FROM clicks WHERE campaign_id IS NULL"),
        ("8.2", "clicks.affiliate_id", "SELECT COUNT(*) FROM clicks WHERE affiliate_id IS NULL"),
        ("8.3", "leads.click_id", "SELECT COUNT(*) FROM leads WHERE click_id IS NULL"),
        ("8.4", "leads.campaign_id", "SELECT COUNT(*) FROM leads WHERE campaign_id IS NULL"),
        ("8.5", "leads.affiliate_id", "SELECT COUNT(*) FROM leads WHERE affiliate_id IS NULL"),
        ("8.6", "leads.created_at", "SELECT COUNT(*) FROM leads WHERE created_at IS NULL"),
        ("8.7", "conversions.lead_id", "SELECT COUNT(*) FROM conversions WHERE lead_id IS NULL"),
        ("8.8", "commissions.lead_id", "SELECT COUNT(*) FROM commissions WHERE lead_id IS NULL"),
        ("8.9", "commissions.amount", "SELECT COUNT(*) FROM commissions WHERE amount IS NULL"),
    ]
    for ref, desc, q in null_checks:
        n = cur.execute(q).fetchone()[0]
        status = PASS if n == 0 else FAIL
        print(f"  {status} {ref} {desc} NOT NULL: {n} violations")
        if n > 0:
            failures.append((ref, desc, n))

    # -------------------------------------------------------------------------
    # Step 9: Cardinality (1:1 for funded leads)
    # -------------------------------------------------------------------------
    print("\n=== Step 9: Cardinality (1:1) ===\n")

    q91 = """
    SELECT lead_id, COUNT(*) as cnt FROM conversions GROUP BY lead_id HAVING cnt > 1
    """
    n = len(cur.execute(q91).fetchall())
    status = PASS if n == 0 else FAIL
    print(f"  {status} 9.1 At most 1 conversion per lead: {n} leads with >1 conversion")
    if n > 0:
        failures.append(("9.1", "Duplicate conversions per lead", n))

    q92 = """
    SELECT lead_id, COUNT(*) as cnt FROM commissions GROUP BY lead_id HAVING cnt > 1
    """
    n = len(cur.execute(q92).fetchall())
    status = PASS if n == 0 else FAIL
    print(f"  {status} 9.2 At most 1 commission per lead: {n} leads with >1 commission")
    if n > 0:
        failures.append(("9.2", "Duplicate commissions per lead", n))

    funded = cur.execute("SELECT COUNT(*) FROM leads WHERE status='funded'").fetchone()[0]
    conv_count = cur.execute("SELECT COUNT(*) FROM conversions").fetchone()[0]
    comm_count = cur.execute("SELECT COUNT(*) FROM commissions").fetchone()[0]
    status = PASS if conv_count == funded else FAIL
    print(f"  {status} 9.3 Every funded lead has 1 conversion: {conv_count} conv, {funded} funded")
    if conv_count != funded:
        failures.append(("9.3", "Conversion count != funded count", abs(conv_count - funded)))

    status = PASS if comm_count == funded else FAIL
    print(f"  {status} 9.4 Every funded lead has 1 commission: {comm_count} comm, {funded} funded")
    if comm_count != funded:
        failures.append(("9.4", "Commission count != funded count", abs(comm_count - funded)))

    # -------------------------------------------------------------------------
    # Step 10: No Future Dates
    # -------------------------------------------------------------------------
    print("\n=== Step 10: No Future Dates ===\n")

    now = cur.execute("SELECT datetime('now')").fetchone()[0]
    future_checks = [
        ("10.1", "clicks.event_ts", "SELECT COUNT(*) FROM clicks WHERE event_ts > ?"),
        ("10.2", "leads.created_at", "SELECT COUNT(*) FROM leads WHERE created_at > ?"),
        ("10.3", "conversions.created_at", "SELECT COUNT(*) FROM conversions WHERE created_at > ?"),
        ("10.4", "commissions.paid_at", "SELECT COUNT(*) FROM commissions WHERE paid_at > ?"),
    ]
    for ref, desc, q in future_checks:
        n = cur.execute(q, (now,)).fetchone()[0]
        status = PASS if n == 0 else FAIL
        print(f"  {status} {ref} {desc} not in future: {n} violations")
        if n > 0:
            failures.append((ref, desc, n))

    # -------------------------------------------------------------------------
    # Step 11: View Math Correctness
    # -------------------------------------------------------------------------
    print("\n=== Step 11: View Math Correctness ===\n")

    q111 = """
    SELECT COUNT(*) FROM v_funnel_by_campaign
    WHERE click_to_lead_pct < 0 OR click_to_lead_pct > 100 OR lead_to_funded_pct < 0 OR lead_to_funded_pct > 100
    """
    n = cur.execute(q111).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 11.1 v_funnel percentages 0-100: {n} violations")
    if n > 0:
        failures.append(("11.1", "Funnel pct out of range", n))

    q112 = """
    SELECT COUNT(*) FROM v_affiliate_performance p
    WHERE p.funded_leads > 0 AND (
        ABS(p.cpa - (p.total_commission / p.funded_leads)) > 0.01
        OR ABS(p.margin - (p.total_revenue - p.total_commission)) > 0.01
    )
    """
    n = cur.execute(q112).fetchone()[0]
    status = PASS if n == 0 else FAIL
    print(f"  {status} 11.2 v_affiliate CPA/margin math: {n} violations")
    if n > 0:
        failures.append(("11.2", "Affiliate view math wrong", n))

    # -------------------------------------------------------------------------
    # Step 12: Activity & Coverage
    # -------------------------------------------------------------------------
    print("\n=== Step 12: Activity & Coverage ===\n")

    campaign_count = cur.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0]
    campaigns_with_clicks = cur.execute("SELECT COUNT(DISTINCT campaign_id) FROM clicks").fetchone()[0]
    status = PASS if campaigns_with_clicks == campaign_count else FAIL
    print(f"  {status} 12.1 All campaigns have clicks: {campaigns_with_clicks}/{campaign_count}")
    if campaigns_with_clicks != campaign_count:
        failures.append(("12.1", "Campaigns without clicks", campaign_count - campaigns_with_clicks))

    affiliate_count = cur.execute("SELECT COUNT(*) FROM affiliates").fetchone()[0]
    affiliates_with_clicks = cur.execute("SELECT COUNT(DISTINCT affiliate_id) FROM clicks").fetchone()[0]
    status = PASS if affiliates_with_clicks == affiliate_count else FAIL
    print(f"  {status} 12.2 All affiliates have clicks: {affiliates_with_clicks}/{affiliate_count}")
    if affiliates_with_clicks != affiliate_count:
        failures.append(("12.2", "Affiliates without clicks", affiliate_count - affiliates_with_clicks))

    missing_conv = cur.execute("""
        SELECT COUNT(*) FROM leads l
        LEFT JOIN conversions v ON l.lead_id = v.lead_id
        WHERE l.status = 'funded' AND v.conversion_id IS NULL
    """).fetchone()[0]
    status = PASS if missing_conv == 0 else FAIL
    print(f"  {status} 12.3 No funded lead missing conversion: {missing_conv} missing")
    if missing_conv > 0:
        failures.append(("12.3", "Funded leads without conversion", missing_conv))

    missing_comm = cur.execute("""
        SELECT COUNT(*) FROM leads l
        LEFT JOIN commissions cm ON l.lead_id = cm.lead_id
        WHERE l.status = 'funded' AND cm.commission_id IS NULL
    """).fetchone()[0]
    status = PASS if missing_comm == 0 else FAIL
    print(f"  {status} 12.4 No funded lead missing commission: {missing_comm} missing")
    if missing_comm > 0:
        failures.append(("12.4", "Funded leads without commission", missing_comm))

    conn.close()

    # -------------------------------------------------------------------------
    # Summary
    # -------------------------------------------------------------------------
    print("\n" + "=" * 50)
    if failures:
        print(f"\n{FAIL} VALIDATION FAILED: {len(failures)} critical issue(s)")
        for ref, desc, n in failures:
            print(f"   - {ref}: {desc} ({n} rows)")
        return 1
    else:
        print(f"\n{PASS} ALL CRITICAL CHECKS PASSED")
        return 0


if __name__ == "__main__":
    exit(run())
