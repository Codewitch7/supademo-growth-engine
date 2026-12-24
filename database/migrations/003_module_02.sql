BEGIN;

CREATE TABLE IF NOT EXISTS supademo_engine.evidence_reviews (
  evidence_id text PRIMARY KEY REFERENCES supademo_engine.evidence(id) ON DELETE CASCADE,
  payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);
CREATE TABLE IF NOT EXISTS supademo_engine.search_opportunities (
  id text PRIMARY KEY, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);
CREATE TABLE IF NOT EXISTS supademo_engine.ai_visibility_observations (
  id text PRIMARY KEY, provenance text NOT NULL CHECK (provenance IN ('observed','synthetic')),
  observed_at timestamptz NOT NULL, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);
CREATE INDEX IF NOT EXISTS ai_visibility_date_idx ON supademo_engine.ai_visibility_observations(observed_at DESC);
CREATE TABLE IF NOT EXISTS supademo_engine.seo_audits (
  page_url text PRIMARY KEY, provenance text NOT NULL, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);
CREATE TABLE IF NOT EXISTS supademo_engine.aeo_audits (
  page_url text PRIMARY KEY, provenance text NOT NULL, payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);
CREATE TABLE IF NOT EXISTS supademo_engine.content_briefs (
  id text PRIMARY KEY, status text NOT NULL DEFAULT 'draft_human_review',
  payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);
CREATE TABLE IF NOT EXISTS supademo_engine.editorial_queue (
  brief_id text PRIMARY KEY REFERENCES supademo_engine.content_briefs(id) ON DELETE CASCADE,
  target_date date NOT NULL, status text NOT NULL DEFAULT 'draft_human_review',
  payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object')
);

REVOKE ALL ON ALL TABLES IN SCHEMA supademo_engine FROM PUBLIC, anon, authenticated;
ALTER TABLE supademo_engine.evidence_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.search_opportunities ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.ai_visibility_observations ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.seo_audits ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.aeo_audits ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.content_briefs ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.editorial_queue ENABLE ROW LEVEL SECURITY;

COMMIT;
