-- Affiliati NL-to-SQL: Performance Marketing Schema
-- Mirrors affiliate marketing, paid media, lead gen business model

-- ============================================
-- CORE TABLES
-- ============================================

CREATE TABLE affiliates (
    affiliate_id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    vertical_focus VARCHAR(50),  -- fintech, insurance, clinical, legal, ecommerce
    status VARCHAR(20) DEFAULT 'active',
    join_date DATE
);

CREATE TABLE campaigns (
    campaign_id SERIAL PRIMARY KEY,
    brand_name VARCHAR(255) NOT NULL,
    vertical VARCHAR(50) NOT NULL,
    pricing_model VARCHAR(20),  -- CPA, CPL, RevShare
    status VARCHAR(20) DEFAULT 'active',
    start_date DATE,
    end_date DATE
);

CREATE TABLE clicks (
    click_id SERIAL PRIMARY KEY,
    campaign_id INT REFERENCES campaigns(campaign_id),
    affiliate_id INT REFERENCES affiliates(affiliate_id),
    traffic_source VARCHAR(50),  -- affiliate, paid_media, owned
    event_ts TIMESTAMP NOT NULL,
    geo_country VARCHAR(2),
    device_type VARCHAR(20)
);

CREATE TABLE leads (
    lead_id SERIAL PRIMARY KEY,
    click_id INT REFERENCES clicks(click_id),
    campaign_id INT REFERENCES campaigns(campaign_id),
    affiliate_id INT REFERENCES affiliates(affiliate_id),
    status VARCHAR(30),  -- submitted, approved, rejected, funded
    created_at TIMESTAMP NOT NULL,
    time_on_page_sec INT,
    fraud_score DECIMAL(5,2)  -- 0-100, higher = more suspicious
);

CREATE TABLE conversions (
    conversion_id SERIAL PRIMARY KEY,
    lead_id INT REFERENCES leads(lead_id),
    type VARCHAR(30),  -- funded, approved, purchased, enrolled
    amount DECIMAL(12,2),
    created_at TIMESTAMP NOT NULL
);

CREATE TABLE commissions (
    commission_id SERIAL PRIMARY KEY,
    lead_id INT REFERENCES leads(lead_id),
    affiliate_id INT REFERENCES affiliates(affiliate_id),
    amount DECIMAL(12,2) NOT NULL,
    status VARCHAR(20) DEFAULT 'paid',
    paid_at TIMESTAMP
);

CREATE TABLE revenue (
    revenue_id SERIAL PRIMARY KEY,
    lead_id INT REFERENCES leads(lead_id),
    amount DECIMAL(12,2) NOT NULL,
    period_start DATE,
    period_end DATE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================
-- INDEXES (for common query patterns)
-- ============================================
CREATE INDEX idx_clicks_campaign ON clicks(campaign_id);
CREATE INDEX idx_clicks_affiliate ON clicks(affiliate_id);
CREATE INDEX idx_clicks_event_ts ON clicks(event_ts);
CREATE INDEX idx_leads_campaign ON leads(campaign_id);
CREATE INDEX idx_leads_affiliate ON leads(affiliate_id);
CREATE INDEX idx_leads_created ON leads(created_at);
CREATE INDEX idx_leads_status ON leads(status);
CREATE INDEX idx_conversions_lead ON conversions(lead_id);
CREATE INDEX idx_conversions_type ON conversions(type);
CREATE INDEX idx_commissions_affiliate ON commissions(affiliate_id);

-- ============================================
-- VIEWS (optional - for common metrics)
-- ============================================

-- Funnel summary by campaign
CREATE OR REPLACE VIEW v_funnel_by_campaign AS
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

-- Affiliate performance summary
CREATE OR REPLACE VIEW v_affiliate_performance AS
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
