BEGIN;
CREATE TABLE IF NOT EXISTS supademo_engine.revenue_opportunities (
  id text PRIMARY KEY, lead_id text NOT NULL REFERENCES supademo_engine.leads(id),
  account_id text, campaign_id text REFERENCES supademo_engine.campaigns(id),
  amount numeric(18,2) NOT NULL CHECK (amount >= 0),
  stage text NOT NULL CHECK (stage IN ('open','closed_won','closed_lost')),
  provenance text NOT NULL CHECK (provenance IN ('actual_local','synthetic_demo','synthetic_lifecycle')),
  created_at timestamptz NOT NULL, payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object')
);
CREATE TABLE IF NOT EXISTS supademo_engine.attribution_allocations (
  opportunity_id text NOT NULL REFERENCES supademo_engine.revenue_opportunities(id),
  model text NOT NULL CHECK (model IN ('first_touch','last_touch','linear')),
  campaign_key text NOT NULL, amount numeric(18,2) NOT NULL CHECK (amount >= 0),
  provenance text NOT NULL, calculated_at timestamptz NOT NULL,
  PRIMARY KEY (opportunity_id,model,campaign_key)
);
CREATE TABLE IF NOT EXISTS supademo_engine.experiment_backlog (
  id text PRIMARY KEY, status text NOT NULL, ice_score numeric(5,2) NOT NULL,
  payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object')
);
CREATE TABLE IF NOT EXISTS supademo_engine.integration_audit (
  id text PRIMARY KEY, system text NOT NULL, status text NOT NULL,
  occurred_at timestamptz NOT NULL, payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object')
);
REVOKE ALL ON ALL TABLES IN SCHEMA supademo_engine FROM PUBLIC, anon, authenticated;
ALTER TABLE supademo_engine.revenue_opportunities ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.attribution_allocations ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.experiment_backlog ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.integration_audit ENABLE ROW LEVEL SECURITY;
COMMIT;
