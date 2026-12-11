-- Synthetic catalog only, no business data.
CREATE SCHEMA example_drift;
CREATE ROLE example_reader NOLOGIN;
CREATE TABLE example_drift.sample (
    id integer PRIMARY KEY,
    value numeric DEFAULT 0,
    CONSTRAINT nonnegative CHECK (value >= 0)
);
CREATE INDEX sample_value_idx ON example_drift.sample (value);
CREATE VIEW example_drift.sample_view AS SELECT id FROM example_drift.sample;
CREATE SEQUENCE example_drift.sample_seq;
ALTER TABLE example_drift.sample ENABLE ROW LEVEL SECURITY;
CREATE POLICY sample_policy ON example_drift.sample FOR SELECT TO example_reader USING (id > 0);
CREATE TRIGGER sample_trigger BEFORE UPDATE ON example_drift.sample
    FOR EACH ROW EXECUTE FUNCTION pg_catalog.suppress_redundant_updates_trigger();
CREATE FUNCTION example_drift.identity_value(x integer)
RETURNS integer LANGUAGE sql IMMUTABLE SECURITY INVOKER
AS $$ SELECT x $$;
