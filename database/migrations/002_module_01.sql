BEGIN;

CREATE TABLE IF NOT EXISTS supademo_engine.evidence (
  id text PRIMARY KEY,
  source_url text NOT NULL CHECK (source_url ~ '^https?://'),
  title text NOT NULL CHECK (length(title) > 0),
  excerpt text NOT NULL CHECK (length(excerpt) BETWEEN 1 AND 3000),
  source_type text NOT NULL CHECK (source_type IN ('reddit','review','competitor_site','documentation','community','other')),
  collection_method text NOT NULL,
  provenance text NOT NULL CHECK (provenance IN ('observed','synthetic')),
  published_at timestamptz,
  collected_at timestamptz NOT NULL,
  engagement jsonb NOT NULL DEFAULT '{}'::jsonb,
  competitor text
);
CREATE INDEX IF NOT EXISTS evidence_type_date_idx ON supademo_engine.evidence(source_type, collected_at DESC);
CREATE INDEX IF NOT EXISTS evidence_provenance_idx ON supademo_engine.evidence(provenance);

CREATE TABLE IF NOT EXISTS supademo_engine.analysis (
  evidence_id text PRIMARY KEY REFERENCES supademo_engine.evidence(id) ON DELETE CASCADE,
  intent jsonb NOT NULL,
  voc jsonb NOT NULL,
  opportunity jsonb NOT NULL,
  recommendation jsonb NOT NULL,
  analyzed_at timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS supademo_engine.collection_cache (
  url text PRIMARY KEY,
  checked_at timestamptz NOT NULL,
  status text NOT NULL
);
CREATE TABLE IF NOT EXISTS supademo_engine.pipeline_runs (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  started_at timestamptz NOT NULL,
  imported integer NOT NULL CHECK (imported >= 0),
  errors jsonb NOT NULL DEFAULT '[]'::jsonb
);

REVOKE ALL ON ALL TABLES IN SCHEMA supademo_engine FROM PUBLIC, anon, authenticated;
ALTER TABLE supademo_engine.evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.analysis ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.collection_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE supademo_engine.pipeline_runs ENABLE ROW LEVEL SECURITY;

COMMIT;
