-- Isolated qualification of a shared Bronze capture table; not a deployable migration.
CREATE SCHEMA bronze_evidence_fixture;
CREATE ROLE bronze_fixture_writer NOLOGIN;
REVOKE ALL ON SCHEMA bronze_evidence_fixture FROM PUBLIC, anon, authenticated, service_role;
GRANT USAGE ON SCHEMA bronze_evidence_fixture TO bronze_fixture_writer;

CREATE TABLE bronze_evidence_fixture.capture (
    capture_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_profile text NOT NULL,
    source_url text NOT NULL,
    retrieved_at timestamptz NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    media_type text NOT NULL,
    parser_version text NOT NULL,
    body bytea NOT NULL,
    body_sha256 text GENERATED ALWAYS AS (encode(sha256(body), 'hex')) STORED,
    CONSTRAINT capture_source_scope CHECK (
        source_profile = 'US_TREASURY_STATIC'
        AND source_url = 'https://home.treasury.gov/sites/default/files/interest-rates/yield.xml'
        AND media_type IN ('application/xml', 'text/xml')
        AND parser_version = '1.0.0'
        AND octet_length(body) BETWEEN 1 AND 65536
    ),
    CONSTRAINT capture_time_order CHECK (retrieved_at <= recorded_at),
    CONSTRAINT capture_content_unique UNIQUE (source_profile, body_sha256)
);
ALTER TABLE bronze_evidence_fixture.capture ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON bronze_evidence_fixture.capture FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT ON bronze_evidence_fixture.capture TO bronze_fixture_writer;
GRANT INSERT (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    ON bronze_evidence_fixture.capture TO bronze_fixture_writer;
CREATE POLICY capture_read ON bronze_evidence_fixture.capture FOR SELECT TO bronze_fixture_writer USING (true);
CREATE POLICY capture_append ON bronze_evidence_fixture.capture FOR INSERT TO bronze_fixture_writer WITH CHECK (true);
