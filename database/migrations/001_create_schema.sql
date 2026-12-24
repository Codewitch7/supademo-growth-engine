BEGIN;

CREATE SCHEMA supademo_engine;

REVOKE ALL ON SCHEMA supademo_engine
FROM PUBLIC, anon, authenticated;

COMMIT;
