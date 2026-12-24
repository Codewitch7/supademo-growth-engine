BEGIN;

CREATE TABLE IF NOT EXISTS supademo_engine.campaigns (
  id text PRIMARY KEY, opportunity_id text, motion text NOT NULL CHECK (motion IN ('creation','capture')),
  objective text NOT NULL, status text NOT NULL, payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object')
);
CREATE TABLE IF NOT EXISTS supademo_engine.assets (
  id text PRIMARY KEY, campaign_id text NOT NULL REFERENCES supademo_engine.campaigns(id),
  asset_type text NOT NULL, approval_status text NOT NULL, payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object')
);
CREATE INDEX IF NOT EXISTS assets_campaign_idx ON supademo_engine.assets(campaign_id);
CREATE TABLE IF NOT EXISTS supademo_engine.companies (
  id text PRIMARY KEY, name_normalized text NOT NULL UNIQUE, display_name text NOT NULL
);
CREATE TABLE IF NOT EXISTS supademo_engine.leads (
  id text PRIMARY KEY, email_normalized text NOT NULL UNIQUE, company_id text REFERENCES supademo_engine.companies(id),
  marketing_consent boolean NOT NULL DEFAULT false, consent_at timestamptz,
  payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object')
);
CREATE TABLE IF NOT EXISTS supademo_engine.growth_events (
  event_id text PRIMARY KEY, occurred_at timestamptz NOT NULL, anonymous_visitor_id text NOT NULL,
  session_id text NOT NULL, lead_id text, account_id text, campaign_id text, asset_id text,
  event_type text NOT NULL, consent_state text NOT NULL, provenance text NOT NULL,
  utm jsonb NOT NULL DEFAULT '{}'::jsonb, payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object')
);
CREATE INDEX IF NOT EXISTS growth_events_visitor_idx ON supademo_engine.growth_events(anonymous_visitor_id,occurred_at);
CREATE INDEX IF NOT EXISTS growth_events_campaign_idx ON supademo_engine.growth_events(campaign_id,occurred_at);
CREATE TABLE IF NOT EXISTS supademo_engine.product_milestones (
  event_id text PRIMARY KEY, account_id text NOT NULL, event_type text NOT NULL,
  occurred_at timestamptz NOT NULL, provenance text NOT NULL, payload jsonb NOT NULL,
  UNIQUE(account_id,event_type)
);
CREATE TABLE IF NOT EXISTS supademo_engine.crm_staging (
  lead_id text PRIMARY KEY REFERENCES supademo_engine.leads(id), status text NOT NULL,
  payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object')
);
CREATE TABLE IF NOT EXISTS supademo_engine.nurture_sequences (
  id text PRIMARY KEY, segment text NOT NULL, trigger_event text NOT NULL,
  payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object')
);
CREATE TABLE IF NOT EXISTS supademo_engine.nurture_enrollments (
  id text PRIMARY KEY, lead_id text NOT NULL REFERENCES supademo_engine.leads(id),
  sequence_id text NOT NULL REFERENCES supademo_engine.nurture_sequences(id),
  step_index integer NOT NULL CHECK (step_index >= 0), next_due timestamptz NOT NULL,
  UNIQUE(lead_id,sequence_id)
);
CREATE TABLE IF NOT EXISTS supademo_engine.nurture_outbox (
  id text PRIMARY KEY, enrollment_id text NOT NULL REFERENCES supademo_engine.nurture_enrollments(id),
  step_index integer NOT NULL, status text NOT NULL, payload jsonb NOT NULL,
  UNIQUE(enrollment_id,step_index)
);
CREATE TABLE IF NOT EXISTS supademo_engine.paid_plans (
  id text PRIMARY KEY, campaign_id text NOT NULL REFERENCES supademo_engine.campaigns(id),
  status text NOT NULL, payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object')
);

REVOKE ALL ON ALL TABLES IN SCHEMA supademo_engine FROM PUBLIC, anon, authenticated;
ALTER TABLE supademo_engine.campaigns ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.assets ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.companies ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.leads ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.growth_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.product_milestones ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.crm_staging ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.nurture_sequences ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.nurture_enrollments ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.nurture_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.paid_plans ENABLE ROW LEVEL SECURITY;

COMMIT;
