-- Shared Bronze capture storage. No source authorization or runtime grants.
CREATE TABLE investment_os_internal.br_bronze_capture_v1 (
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
ALTER TABLE investment_os_internal.br_bronze_capture_v1 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON investment_os_internal.br_bronze_capture_v1 FROM PUBLIC, anon, authenticated, service_role;
