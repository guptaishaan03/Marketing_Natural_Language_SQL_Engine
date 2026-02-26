# Data Validation Plan: Foundation Layer

**Purpose:** Validate synthetic data for real-life logic, referential integrity, and business rules. Broken relationships or illogical data will produce meaningless results when Affiliati employees ask questions.

---

## Step 1: Referential Integrity (FK Constraints)

| Check | Description | Pass Criteria |
|-------|-------------|---------------|
| 1.1 | Every `clicks.campaign_id` exists in `campaigns` | 0 orphan clicks |
| 1.2 | Every `clicks.affiliate_id` exists in `affiliates` | 0 orphan clicks |
| 1.3 | Every `leads.click_id` exists in `clicks` | 0 orphan leads |
| 1.4 | Every `leads.campaign_id` exists in `campaigns` | 0 orphan leads |
| 1.5 | Every `leads.affiliate_id` exists in `affiliates` | 0 orphan leads |
| 1.6 | Every `conversions.lead_id` exists in `leads` | 0 orphan conversions |
| 1.7 | Every `commissions.lead_id` exists in `leads` | 0 orphan commissions |
| 1.8 | Every `commissions.affiliate_id` exists in `affiliates` | 0 orphan commissions |
| 1.9 | Every `revenue.lead_id` exists in `leads` | 0 orphan revenue |

---

## Step 2: Cross-Table Consistency (Relationship Logic)

| Check | Description | Pass Criteria |
|-------|-------------|---------------|
| 2.1 | Lead's `campaign_id` matches its click's `campaign_id` | 100% match |
| 2.2 | Lead's `affiliate_id` matches its click's `affiliate_id` | 100% match |
| 2.3 | Commission's `affiliate_id` matches its lead's `affiliate_id` | 100% match |
| 2.4 | At most one lead per click (1:1 or 0:1) | No click has >1 lead |
| 2.5 | Commission exists only for funded leads | 0 commissions for non-funded |

---

## Step 3: Business Logic Rules

| Check | Description | Pass Criteria |
|-------|-------------|---------------|
| 3.1 | Conversions exist only for funded leads | 0 conversions for non-funded |
| 3.2 | Revenue exists only for funded leads | 0 revenue for non-funded |
| 3.3 | Lead `created_at` ≥ click `event_ts` (lead after click) | 100% valid |
| 3.4 | Revenue `period_start` ≤ `period_end` | 100% valid |
| 3.5 | Conversion `amount` > 0 | All positive |
| 3.6 | Commission `amount` > 0 | All positive |
| 3.7 | Revenue `amount` > 0 | All positive |

---

## Step 4: Domain Value Validity

| Check | Description | Pass Criteria |
|-------|-------------|---------------|
| 4.1 | `leads.status` in allowed set | submitted, approved, rejected, funded |
| 4.2 | `clicks.traffic_source` in allowed set | affiliate, paid_media, owned |
| 4.3 | `campaigns.vertical` in allowed set | fintech, insurance, clinical, legal, ecommerce |
| 4.4 | `campaigns.pricing_model` in allowed set | CPA, CPL, RevShare |
| 4.5 | `conversions.type` in allowed set | funded, approved, purchased, enrolled |
| 4.6 | `leads.fraud_score` in 0–100 | All in range |
| 4.7 | `leads.time_on_page_sec` ≥ 0 | All non-negative |

---

## Step 5: Temporal Logic (Optional but Important)

| Check | Description | Pass Criteria |
|-------|-------------|---------------|
| 5.1 | Click `event_ts` within campaign active window (start_date ≤ event_ts ≤ end_date or start_date ≤ event_ts if end_date NULL) | High % (or document exception) |
| 5.2 | Commission `paid_at` ≥ lead `created_at` | Commission paid after lead |
| 5.3 | Conversion `created_at` ≥ lead `created_at` | Conversion after lead |

---

## Step 6: View Correctness

| Check | Description | Pass Criteria |
|-------|-------------|---------------|
| 6.1 | `v_funnel_by_campaign`: sum of leads across campaigns ≈ total leads | Within expected join logic |
| 6.2 | `v_affiliate_performance`: funded_leads count matches manual count | Exact match |
| 6.3 | `v_affiliate_performance`: CPA = total_commission / funded_leads | Math checks out |
| 6.4 | `v_affiliate_performance`: margin = revenue - commission | Math checks out |

---

## Step 7: Sanity Checks (Real-World Plausibility)

| Check | Description | Pass Criteria |
|-------|-------------|---------------|
| 7.1 | Click-to-lead rate ~10–25% | Plausible |
| 7.2 | Lead-to-funded rate ~20–50% | Plausible |
| 7.3 | Commission per funded in $20–$200 range | Plausible |

---

## Step 8: NULL / Required Fields

| Check | Description | Pass Criteria |
|-------|-------------|---------------|
| 8.1–8.5 | clicks/leads FK columns NOT NULL | 0 violations |
| 8.6 | leads.created_at NOT NULL | 0 violations |
| 8.7–8.9 | conversions/commissions required fields NOT NULL | 0 violations |

---

## Step 9: Cardinality (1:1)

| Check | Description | Pass Criteria |
|-------|-------------|---------------|
| 9.1 | At most 1 conversion per lead | 0 leads with >1 |
| 9.2 | At most 1 commission per lead | 0 leads with >1 |
| 9.3 | Every funded lead has exactly 1 conversion | conv count = funded count |
| 9.4 | Every funded lead has exactly 1 commission | comm count = funded count |

---

## Step 10: No Future Dates

| Check | Description | Pass Criteria |
|-------|-------------|---------------|
| 10.1–10.4 | clicks.event_ts, leads.created_at, conversions.created_at, commissions.paid_at ≤ now | 0 violations |

---

## Step 11: View Math Correctness

| Check | Description | Pass Criteria |
|-------|-------------|---------------|
| 11.1 | v_funnel click_to_lead_pct, lead_to_funded_pct in 0–100 | 0 violations |
| 11.2 | v_affiliate CPA = commission/funded, margin = revenue - commission | 0 violations |

---

## Step 12: Activity & Coverage

| Check | Description | Pass Criteria |
|-------|-------------|---------------|
| 12.1 | All campaigns have ≥1 click | 100% |
| 12.2 | All affiliates have ≥1 click | 100% |
| 12.3 | No funded lead missing conversion | 0 missing |
| 12.4 | No funded lead missing commission | 0 missing |

---

## Execution Order

1. Run `python scripts/seed_data.py`
2. Run `python scripts/validate_data.py`
3. Fix `scripts/seed_data.py` for any failed checks
4. Re-run seed + validate until all pass
5. Document any intentional exceptions

---

## Validation Results (Latest)

**Status:** ✅ All critical checks passed (as of last run)

**Fixes applied to seed_data.py:**
- Lead `created_at` = click `event_ts` + 0–10 min (lead must happen after click)
- Conversion `created_at` = lead `created_at` + 0–30 days (capped at now)
- Commission `paid_at` = lead `created_at` + 0–14 days (capped at now)
- Clicks generated within campaign `start_date`–`end_date` window

**Extra stability checks (Steps 8–12):** NULL checks, cardinality 1:1, no future dates, view math, activity coverage.
