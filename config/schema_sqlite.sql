-- Affiliati NL-to-SQL: Performance Marketing Schema (SQLite)
-- Mirrors affiliate marketing, paid media, lead gen business model

-- ============================================
-- CORE TABLES
-- ============================================

CREATE TABLE IF NOT EXISTS affiliates (
    affiliate_id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    vertical_focus TEXT,
    status TEXT DEFAULT 'active',
    join_date DATE
);

CREATE TABLE IF NOT EXISTS campaigns (
    campaign_id INTEGER PRIMARY KEY AUTOINCREMENT,
    brand_name TEXT NOT NULL,
    vertical TEXT NOT NULL,
    pricing_model TEXT,
    status TEXT DEFAULT 'active',
    start_date DATE,
    end_date DATE
);

CREATE TABLE IF NOT EXISTS clicks (
    click_id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER REFERENCES campaigns(campaign_id),
    affiliate_id INTEGER REFERENCES affiliates(affiliate_id),
    traffic_source TEXT,
    event_ts TEXT NOT NULL,
    geo_country TEXT,
    device_type TEXT
);

CREATE TABLE IF NOT EXISTS leads (
    lead_id INTEGER PRIMARY KEY AUTOINCREMENT,
    click_id INTEGER REFERENCES clicks(click_id),
    campaign_id INTEGER REFERENCES campaigns(campaign_id),
    affiliate_id INTEGER REFERENCES affiliates(affiliate_id),
    status TEXT,
    created_at TEXT NOT NULL,
    time_on_page_sec INTEGER,
    fraud_score REAL
);

CREATE TABLE IF NOT EXISTS conversions (
    conversion_id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER REFERENCES leads(lead_id),
    type TEXT,
    amount REAL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS commissions (
    commission_id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER REFERENCES leads(lead_id),
    affiliate_id INTEGER REFERENCES affiliates(affiliate_id),
    amount REAL NOT NULL,
    status TEXT DEFAULT 'paid',
    paid_at TEXT
);

CREATE TABLE IF NOT EXISTS revenue (
    revenue_id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER REFERENCES leads(lead_id),
    amount REAL NOT NULL,
    period_start DATE,
    period_end DATE,
    created_at TEXT DEFAULT (datetime('now'))
);

-- ============================================
-- INDEXES
-- ============================================
CREATE INDEX IF NOT EXISTS idx_clicks_campaign ON clicks(campaign_id);
CREATE INDEX IF NOT EXISTS idx_clicks_affiliate ON clicks(affiliate_id);
CREATE INDEX IF NOT EXISTS idx_clicks_event_ts ON clicks(event_ts);
CREATE INDEX IF NOT EXISTS idx_leads_campaign ON leads(campaign_id);
CREATE INDEX IF NOT EXISTS idx_leads_affiliate ON leads(affiliate_id);
CREATE INDEX IF NOT EXISTS idx_leads_created ON leads(created_at);
CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
CREATE INDEX IF NOT EXISTS idx_conversions_lead ON conversions(lead_id);
CREATE INDEX IF NOT EXISTS idx_conversions_type ON conversions(type);
CREATE INDEX IF NOT EXISTS idx_commissions_affiliate ON commissions(affiliate_id);

-- ============================================
-- VIEWS
-- ============================================
DROP VIEW IF EXISTS v_funnel_by_campaign;
CREATE VIEW v_funnel_by_campaign AS
SELECT 
    c.campaign_id,
    c.brand_name,
    c.vertical,
    COUNT(DISTINCT cl.click_id) AS clicks,
    COUNT(DISTINCT l.lead_id) AS leads,
    COUNT(DISTINCT CASE WHEN l.status = 'funded' THEN l.lead_id END) AS funded,
    ROUND(100.0 * COUNT(DISTINCT l.lead_id) / NULLIF(COUNT(DISTINCT cl.click_id), 0), 2) AS click_to_lead_pct,
    ROUND(100.0 * COUNT(DISTINCT CASE WHEN l.status = 'funded' THEN l.lead_id END) / NULLIF(COUNT(DISTINCT l.lead_id), 0), 2) AS lead_to_funded_pct
FROM campaigns c
LEFT JOIN clicks cl ON c.campaign_id = cl.campaign_id
LEFT JOIN leads l ON cl.click_id = l.click_id
GROUP BY c.campaign_id, c.brand_name, c.vertical;

DROP VIEW IF EXISTS v_affiliate_performance;
CREATE VIEW v_affiliate_performance AS
SELECT 
    a.affiliate_id,
    a.name,
    a.vertical_focus,
    COUNT(DISTINCT l.lead_id) AS total_leads,
    COUNT(DISTINCT CASE WHEN l.status = 'funded' THEN l.lead_id END) AS funded_leads,
    COALESCE(SUM(cm.amount), 0) AS total_commission,
    COALESCE(SUM(r.amount), 0) AS total_revenue,
    ROUND(COALESCE(SUM(cm.amount), 0) / NULLIF(COUNT(DISTINCT CASE WHEN l.status = 'funded' THEN l.lead_id END), 0), 2) AS cpa,
    ROUND(COALESCE(SUM(r.amount), 0) - COALESCE(SUM(cm.amount), 0), 2) AS margin
FROM affiliates a
LEFT JOIN leads l ON a.affiliate_id = l.affiliate_id
LEFT JOIN commissions cm ON l.lead_id = cm.lead_id
LEFT JOIN revenue r ON l.lead_id = r.lead_id
GROUP BY a.affiliate_id, a.name, a.vertical_focus;
