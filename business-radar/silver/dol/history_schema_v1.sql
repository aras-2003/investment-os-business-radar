-- Dated research only: no canonical publication or certified PIT.
CREATE TABLE investment_os_internal.br_dol_history_silver_v1 (
    capture_id uuid NOT NULL REFERENCES investment_os_internal.br_bronze_capture_v1(capture_id),
    observation_date date NOT NULL CHECK (extract(isodow FROM observation_date)=6),
    observed_value integer NOT NULL CHECK (
        observed_value BETWEEN 1 AND 20000000 AND observed_value%250=0),
    release_date date NOT NULL CHECK (release_date>=observation_date),
    published_at timestamptz NOT NULL,
    indicator_code text NOT NULL DEFAULT 'DR_RAW_CLAIMS_MA4'
        CHECK (indicator_code='DR_RAW_CLAIMS_MA4'),
    unit text NOT NULL DEFAULT 'PERSONS' CHECK (unit='PERSONS'),
    scope text NOT NULL DEFAULT 'DOL_DATED_HISTORY_RESEARCH_ONLY'
        CHECK (scope='DOL_DATED_HISTORY_RESEARCH_ONLY'),
    point_in_time_certified boolean NOT NULL DEFAULT false CHECK (NOT point_in_time_certified),
    canonical_ingest_authorized boolean NOT NULL DEFAULT false CHECK (NOT canonical_ingest_authorized),
    parser_commit text NOT NULL CHECK (parser_commit='264ab52443435cd90295f759c1c607147af664e3'),
    CHECK (published_at=(release_date+time '08:30') AT TIME ZONE 'America/New_York'),
    PRIMARY KEY (capture_id,observation_date)
);
ALTER TABLE investment_os_internal.br_dol_history_silver_v1 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON investment_os_internal.br_dol_history_silver_v1
    FROM PUBLIC, anon, authenticated, service_role;
