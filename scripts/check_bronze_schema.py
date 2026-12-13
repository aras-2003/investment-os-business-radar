"""Exact narrow Bronze schema DDL admission for isolated TEST only."""

# Reviewed shape: no roles, grants, existing-object changes or runtime activation.
EXPECTED = """-- Shared Bronze capture storage. No source authorization or runtime grants.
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
"""
EXPECTED_SCOPE = """-- Extend only the source scope; preserve Treasury, RLS, ACL and existing captures.
ALTER TABLE investment_os_internal.br_bronze_capture_v1
    DROP CONSTRAINT capture_source_scope,
    ADD CONSTRAINT capture_source_scope CHECK (
        (
            source_profile = 'US_TREASURY_STATIC'
            AND source_url = 'https://home.treasury.gov/sites/default/files/interest-rates/yield.xml'
            AND media_type IN ('application/xml', 'text/xml')
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 65536
        )
        OR (
            source_profile = 'DOL_CLAIMS_PDF'
            AND source_url ~ ('^https://www[.]dol[.]gov/sites/dolgov/files/OPA/newsreleases/ui-claims/'
                || '[0-9]{8}[.]pdf$')
            AND media_type = 'application/pdf'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 5 AND 1048576
            AND substring(body FROM 1 FOR 5) = decode('255044462d', 'hex')
        )
    );
"""
EXPECTED_BLS_SCOPE = """-- Admit bounded BLS historical JSON; preserve Treasury, DOL, RLS and ACL.
ALTER TABLE investment_os_internal.br_bronze_capture_v1
    DROP CONSTRAINT capture_source_scope,
    ADD CONSTRAINT capture_source_scope CHECK (
        (
            source_profile = 'US_TREASURY_STATIC'
            AND source_url = 'https://home.treasury.gov/sites/default/files/interest-rates/yield.xml'
            AND media_type IN ('application/xml', 'text/xml')
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 65536
        )
        OR (
            source_profile = 'DOL_CLAIMS_PDF'
            AND source_url ~ ('^https://www[.]dol[.]gov/sites/dolgov/files/OPA/newsreleases/ui-claims/'
                || '[0-9]{8}[.]pdf$')
            AND media_type = 'application/pdf'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 5 AND 1048576
            AND substring(body FROM 1 FOR 5) = decode('255044462d', 'hex')
        )
        OR (
            source_profile = 'BLS_EMP_HISTORY_V1'
            AND source_url = 'https://api.bls.gov/publicAPI/v1/timeseries/data/'
            AND media_type = 'application/json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 262144
        )
    );
"""
EXPECTED_NBP_SCOPE = """-- Admit only the fixed NBP history sources; preserve existing profiles and ACL.
ALTER TABLE investment_os_internal.br_bronze_capture_v1
    DROP CONSTRAINT capture_source_scope,
    ADD CONSTRAINT capture_source_scope CHECK (
        (
            source_profile = 'US_TREASURY_STATIC'
            AND source_url = 'https://home.treasury.gov/sites/default/files/interest-rates/yield.xml'
            AND media_type IN ('application/xml', 'text/xml')
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 65536
        )
        OR (
            source_profile = 'DOL_CLAIMS_PDF'
            AND source_url ~ ('^https://www[.]dol[.]gov/sites/dolgov/files/OPA/newsreleases/ui-claims/'
                || '[0-9]{8}[.]pdf$')
            AND media_type = 'application/pdf'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 5 AND 1048576
            AND substring(body FROM 1 FOR 5) = decode('255044462d', 'hex')
        )
        OR (
            source_profile = 'BLS_EMP_HISTORY_V1'
            AND source_url = 'https://api.bls.gov/publicAPI/v1/timeseries/data/'
            AND media_type = 'application/json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 262144
        )
        OR (
            source_profile = 'NBP_FX_HISTORY_API_V1'
            AND source_url IN (
                'https://api.nbp.pl/api/exchangerates/tables/a/2024-12-12/2025-03-14/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2025-03-15/2025-06-15/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2025-06-16/2025-09-16/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2025-09-17/2025-12-18/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2025-12-19/2026-03-21/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2026-03-22/2026-06-22/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2026-06-23/2026-09-23/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2026-09-24/2026-12-11/?format=json'
            )
            AND media_type = 'application/json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 524288
        )
        OR (
            source_profile = 'NBP_FX_HISTORY_CSV_V1'
            AND source_url IN (
                'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2024.csv',
                'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2025.csv',
                'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2026.csv'
            )
            AND media_type = 'text/csv'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 524288
        )
    );
"""
EXPECTED_CURRENT_SCOPE = """-- Cumulative scope v5: preserve v4 and add only BLS current and NBP daily profiles.
ALTER TABLE investment_os_internal.br_bronze_capture_v1
    DROP CONSTRAINT capture_source_scope,
    ADD CONSTRAINT capture_source_scope CHECK (
        (
            source_profile = 'US_TREASURY_STATIC'
            AND source_url = 'https://home.treasury.gov/sites/default/files/interest-rates/yield.xml'
            AND media_type IN ('application/xml', 'text/xml')
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 65536
        )
        OR (
            source_profile = 'DOL_CLAIMS_PDF'
            AND source_url ~ ('^https://www[.]dol[.]gov/sites/dolgov/files/OPA/newsreleases/ui-claims/'
                || '[0-9]{8}[.]pdf$')
            AND media_type = 'application/pdf'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 5 AND 1048576
            AND substring(body FROM 1 FOR 5) = decode('255044462d', 'hex')
        )
        OR (
            source_profile = 'BLS_EMP_HISTORY_V1'
            AND source_url = 'https://api.bls.gov/publicAPI/v1/timeseries/data/'
            AND media_type = 'application/json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 262144
        )
        OR (
            source_profile = 'NBP_FX_HISTORY_API_V1'
            AND source_url IN (
                'https://api.nbp.pl/api/exchangerates/tables/a/2024-12-12/2025-03-14/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2025-03-15/2025-06-15/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2025-06-16/2025-09-16/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2025-09-17/2025-12-18/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2025-12-19/2026-03-21/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2026-03-22/2026-06-22/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2026-06-23/2026-09-23/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2026-09-24/2026-12-11/?format=json'
            )
            AND media_type = 'application/json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 524288
        )
        OR (
            source_profile = 'NBP_FX_HISTORY_CSV_V1'
            AND source_url IN (
                'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2024.csv',
                'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2025.csv',
                'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2026.csv'
            )
            AND media_type = 'text/csv'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 524288
        )
        OR (
            source_profile = 'BLS_EMP_CURRENT_V1'
            AND source_url = 'https://api.bls.gov/publicAPI/v1/timeseries/data/'
            AND media_type = 'application/json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 100 AND 200000
        )
        OR (
            source_profile = 'NBP_FX_DAILY_API_V1'
            AND source_url ~ '^https://api[.]nbp[.]pl/api/exchangerates/tables/a/[0-9]{4}-[0-9]{2}-[0-9]{2}/'
                '[0-9]{4}-[0-9]{2}-[0-9]{2}/[?]format=json$'
            AND split_part(source_url,'/',8) = split_part(source_url,'/',9)
            AND media_type = 'application/json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 65536
        )
        OR (
            source_profile = 'NBP_FX_DAILY_HTML_V1'
            AND source_url = 'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/'
            AND media_type = 'text/html'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 524288
        )
    );
"""
EXPECTED_CONTROL = """-- Shared execution metadata only; no source payloads, grants or active scheduler.
CREATE TABLE investment_os_internal.br_control_execution_v1 (
    execution_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    process_id text NOT NULL CHECK (process_id ~ '^[BSG][.][A-Z0-9_]+[.][A-Z0-9_]+[.][0-9]+$'),
    slot_at timestamptz NOT NULL,
    request_id bigint NOT NULL UNIQUE CHECK (request_id > 0),
    claim_sha256 text NOT NULL UNIQUE CHECK (claim_sha256 ~ '^[0-9a-f]{64}$'),
    requested_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    expires_at timestamptz NOT NULL,
    claimed_at timestamptz,
    finished_at timestamptz,
    state text NOT NULL DEFAULT 'REQUESTED',
    result_ref uuid,
    reason text,
    UNIQUE (process_id, slot_at),
    CHECK (slot_at <= requested_at AND expires_at > requested_at
        AND expires_at <= requested_at + interval '15 minutes'),
    CHECK (claimed_at IS NULL OR claimed_at BETWEEN requested_at AND expires_at),
    CHECK (finished_at IS NULL OR finished_at >= greatest(requested_at, claimed_at)),
    CHECK (
        (state = 'REQUESTED' AND finished_at IS NULL AND result_ref IS NULL AND reason IS NULL)
        OR (state = 'SUCCEEDED' AND claimed_at IS NOT NULL AND finished_at IS NOT NULL
            AND result_ref IS NOT NULL AND reason IS NULL)
        OR (state = 'FAILED' AND finished_at IS NOT NULL AND result_ref IS NULL
            AND reason IS NOT NULL
            AND reason IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED','AUTHORIZATION_REVOKED'))
    )
);
ALTER TABLE investment_os_internal.br_control_execution_v1 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON investment_os_internal.br_control_execution_v1 FROM PUBLIC, anon, authenticated, service_role;
"""
EXPECTED_CONTROL_PAIR = """-- TEST-only candidate: extend one existing shared execution, not a second queue.
ALTER TABLE investment_os_internal.br_control_execution_v1
    ADD COLUMN transport_kind text NOT NULL DEFAULT 'EDGE_CLAIM',
    ADD COLUMN response_role text NOT NULL DEFAULT 'RECEIPT',
    ADD COLUMN secondary_request_id bigint,
    ADD COLUMN secondary_response_role text,
    ADD COLUMN expected_date date,
    ADD COLUMN occurrence_id bigint,
    ALTER COLUMN claim_sha256 DROP NOT NULL,
    DROP CONSTRAINT br_control_execution_v1_check3,
    ADD CONSTRAINT control_execution_transport CHECK (
        (
            transport_kind='EDGE_CLAIM'
            AND response_role='RECEIPT'
            AND secondary_request_id IS NULL
            AND secondary_response_role IS NULL
            AND expected_date IS NULL
            AND occurrence_id IS NULL
            AND claim_sha256 IS NOT NULL
        )
        OR (
            transport_kind='DIRECT_PAIR'
            AND expected_date IS NOT NULL
            AND occurrence_id IS NOT NULL
            AND occurrence_id > 0
            AND secondary_request_id IS NOT NULL
            AND secondary_request_id BETWEEN 1 AND 9223372036854775806
            AND secondary_request_id<>request_id
            AND response_role ~ '^[A-Z][A-Z0-9_]{0,31}$'
            AND secondary_response_role IS NOT NULL
            AND secondary_response_role ~ '^[A-Z][A-Z0-9_]{0,31}$'
            AND response_role<>secondary_response_role
            AND claim_sha256 IS NULL AND claimed_at IS NULL
        )
    ),
    ADD CONSTRAINT control_execution_request_bound CHECK (request_id<9223372036854775807),
    ADD CONSTRAINT control_execution_terminal CHECK (
        (state='REQUESTED' AND finished_at IS NULL AND result_ref IS NULL AND reason IS NULL)
        OR (
            state='SUCCEEDED' AND finished_at IS NOT NULL AND result_ref IS NOT NULL AND reason IS NULL
            AND (transport_kind='DIRECT_PAIR' OR claimed_at IS NOT NULL)
        )
        OR (
            state='FAILED' AND finished_at IS NOT NULL AND result_ref IS NULL
            AND reason IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED','AUTHORIZATION_REVOKED')
            AND reason IS NOT NULL
        )
    ),
    ADD CONSTRAINT control_execution_request_disjoint EXCLUDE USING gist (
        (CASE WHEN secondary_request_id IS NULL
            THEN int8multirange(int8range(request_id,request_id,'[]'))
            ELSE int8multirange(
                int8range(request_id,request_id,'[]'),
                int8range(secondary_request_id,secondary_request_id,'[]')
            )
        END) WITH &&
    );
"""
EXPECTED_CONTROL_SINGLE = """-- Add only the bounded BLS single-response transport; preserve existing routes and global request uniqueness.
ALTER TABLE investment_os_internal.br_control_execution_v1
    ADD COLUMN occurrence_ids bigint[],
    ADD COLUMN expected_period date,
    ADD COLUMN release_reference text,
    DROP CONSTRAINT control_execution_transport,
    DROP CONSTRAINT control_execution_terminal,
    ADD CONSTRAINT control_execution_transport CHECK (
        (
            transport_kind='EDGE_CLAIM'
            AND response_role='RECEIPT'
            AND secondary_request_id IS NULL
            AND secondary_response_role IS NULL
            AND expected_date IS NULL
            AND occurrence_id IS NULL
            AND claim_sha256 IS NOT NULL
        )
        OR (
            transport_kind='DIRECT_PAIR'
            AND expected_date IS NOT NULL
            AND occurrence_id IS NOT NULL
            AND occurrence_id > 0
            AND secondary_request_id IS NOT NULL
            AND secondary_request_id BETWEEN 1 AND 9223372036854775806
            AND secondary_request_id<>request_id
            AND response_role ~ '^[A-Z][A-Z0-9_]{0,31}$'
            AND secondary_response_role IS NOT NULL
            AND secondary_response_role ~ '^[A-Z][A-Z0-9_]{0,31}$'
            AND response_role<>secondary_response_role
            AND claim_sha256 IS NULL AND claimed_at IS NULL
        )
        OR (
            transport_kind='DIRECT_SINGLE' AND process_id='B.BLS.CAPTURE.001'
            AND response_role='API' AND expected_date IS NOT NULL
            AND occurrence_id IS NULL AND secondary_request_id IS NULL
            AND secondary_response_role IS NULL AND claim_sha256 IS NULL AND claimed_at IS NULL
        )
    ),
    ADD CONSTRAINT control_execution_terminal CHECK (
        (state='REQUESTED' AND finished_at IS NULL AND result_ref IS NULL AND reason IS NULL)
        OR (
            state='SUCCEEDED' AND finished_at IS NOT NULL AND result_ref IS NOT NULL AND reason IS NULL
            AND (transport_kind IN ('DIRECT_PAIR','DIRECT_SINGLE') OR claimed_at IS NOT NULL)
        )
        OR (
            state='FAILED' AND finished_at IS NOT NULL AND result_ref IS NULL
            AND reason IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED','AUTHORIZATION_REVOKED')
            AND reason IS NOT NULL
        )
    ),
    ADD CONSTRAINT control_execution_bls_scope CHECK (
        (
            transport_kind<>'DIRECT_SINGLE'
            AND occurrence_ids IS NULL AND expected_period IS NULL AND release_reference IS NULL
        )
        OR (
            transport_kind='DIRECT_SINGLE' AND occurrence_ids IS NOT NULL
            AND array_ndims(occurrence_ids)=1 AND array_lower(occurrence_ids,1)=1
            AND cardinality(occurrence_ids)=3 AND array_position(occurrence_ids,NULL) IS NULL
            AND occurrence_ids[1]>0 AND occurrence_ids[1]<occurrence_ids[2]
            AND occurrence_ids[2]<occurrence_ids[3]
            AND expected_period IS NOT NULL AND expected_period<expected_date
            AND expected_period=(date_trunc('month',expected_period)+interval '1 month'-interval '1 day')::date
            AND release_reference IS NOT NULL AND length(release_reference) BETWEEN 1 AND 256
            AND btrim(release_reference)=release_reference
        )
    );

CREATE FUNCTION investment_os_internal.br_control_guard_bls_scope_v1()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=''
AS $function$
BEGIN
    IF (OLD.transport_kind='DIRECT_SINGLE' OR NEW.transport_kind='DIRECT_SINGLE')
       AND ROW(OLD.execution_id,OLD.process_id,OLD.slot_at,OLD.request_id,OLD.requested_at,
           OLD.expires_at,OLD.transport_kind,OLD.response_role,OLD.expected_date,
           OLD.occurrence_ids,OLD.expected_period,OLD.release_reference)
       IS DISTINCT FROM ROW(NEW.execution_id,NEW.process_id,NEW.slot_at,NEW.request_id,NEW.requested_at,
           NEW.expires_at,NEW.transport_kind,NEW.response_role,NEW.expected_date,
           NEW.occurrence_ids,NEW.expected_period,NEW.release_reference)
    THEN RAISE EXCEPTION 'BLS_EXECUTION_SCOPE_IMMUTABLE'; END IF;
    RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_guard_bls_scope_v1()
    FROM PUBLIC, anon, authenticated, service_role;
CREATE TRIGGER br_control_guard_bls_scope_v1
BEFORE UPDATE ON investment_os_internal.br_control_execution_v1
FOR EACH ROW EXECUTE FUNCTION investment_os_internal.br_control_guard_bls_scope_v1();
"""
CONTROL_SINGLE_PROFILE = "control_execution_schema_v3"
CONTROL_PAIR_PROFILE = "control_execution_schema_v2"
CONTROL_PROFILE = "control_execution_schema_v1"
CONTROL_IDENTITY = "investment_os_internal.br_control_execution_v1"
PROFILE = "bronze_capture_schema_v1"
SCOPE_PROFILE = "bronze_capture_schema_scope_v2"
BLS_SCOPE_PROFILE = "bronze_capture_schema_scope_v3"
NBP_SCOPE_PROFILE = "bronze_capture_schema_scope_v4"
CURRENT_SCOPE_PROFILE = "bronze_capture_schema_scope_v5"
# Exact source-scope successor; preserve the entire reviewed v5 predicate.
EXPECTED_ETFIQ_SCOPE = (
    EXPECTED_CURRENT_SCOPE.removesuffix("    );\n").replace(
        "-- Cumulative scope v5: preserve v4 and add only BLS current and NBP daily profiles.",
        "-- Cumulative scope v6: preserve v5 and add only computed ETFIQ page storage.",
        1,
    )
    + """        OR (
            source_profile = 'ETFIQ_COMPUTED_PAGE_V1'
            AND source_url IN (
                'https://etfiq.com/markets/sectors/',
                'https://etfiq.com/markets/',
                'https://etfiq.com/funds/rsp/technical/',
                'https://etfiq.com/funds/spy/technical/'
            )
            AND media_type = 'application/vnd.br.etfiq-computed+json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 65536
        )
    );
"""
)
EXPECTED_RETRIEVAL_EVENT = """-- Shared single-response retrieval metadata. No payload, source authority or grants.
CREATE TABLE investment_os_internal.br_bronze_retrieval_event_v1 (
    execution_id uuid PRIMARY KEY
        REFERENCES investment_os_internal.br_control_execution_v1(execution_id),
    control_request_id bigint NOT NULL UNIQUE CHECK (control_request_id > 0),
    capture_id uuid NOT NULL
        REFERENCES investment_os_internal.br_bronze_capture_v1(capture_id),
    response_sha256 text NOT NULL CHECK (response_sha256 ~ '^[a-f0-9]{64}$'),
    response_hash_basis text NOT NULL CHECK (
        response_hash_basis IN ('ORIGINAL_HTTP_BYTES','DECODED_HTTP_TEXT_UTF8')
    ),
    retrieved_at timestamptz NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (isfinite(retrieved_at) AND isfinite(recorded_at) AND retrieved_at <= recorded_at)
);
ALTER TABLE investment_os_internal.br_bronze_retrieval_event_v1 ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE investment_os_internal.br_bronze_retrieval_event_v1
    FROM PUBLIC, anon, authenticated, service_role;
"""
ETFIQ_SCOPE_PROFILE = "bronze_capture_schema_scope_v6"
RETRIEVAL_EVENT_PROFILE = "shared_retrieval_event_schema_v1"
RETRIEVAL_EVENT_IDENTITY = "investment_os_internal.br_bronze_retrieval_event_v1"

# Exact DOL history successor: no broader PDF pattern or network authority.
EXPECTED_DOL_HISTORY_SCOPE = (
    EXPECTED_ETFIQ_SCOPE.removesuffix("    );\n").replace(
        "-- Cumulative scope v6: preserve v5 and add only computed ETFIQ page storage.",
        "-- Cumulative v7: preserve v6 and add only two exact dated DOL history PDFs.",
        1,
    )
    + """        OR (
            source_profile = 'DOL_CLAIMS_HISTORY_PDF_V1'
            AND media_type = 'application/pdf'
            AND parser_version = '1.0.0'
            AND substring(body FROM 1 FOR 5) = decode('255044462d', 'hex')
            AND (source_url, octet_length(body), encode(sha256(body), 'hex')) IN (
                ('https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20251562.pdf', 472088,
                    '9519c724f07799e457a496a85d187d99d124a85426a58e1f8162781e584bc0b3'),
                ('https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261749.pdf', 538195,
                    '53b00b0e889c7db8c832ac4fb0455567d97e142abada1cf2064ce9e7f4e92a3a')
            )
        )
    );
"""
)
EXPECTED_DOL_HISTORY_SILVER = """-- Dated research only: no canonical publication or certified PIT.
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
"""
DOL_HISTORY_SCOPE_PROFILE = "bronze_capture_schema_scope_v7"
DOL_HISTORY_SILVER_PROFILE = "dol_history_silver_schema_v1"
DOL_HISTORY_SILVER_IDENTITY = "investment_os_internal.br_dol_history_silver_v1"

CONTROL_ETFIQ_PROFILE = "control_execution_schema_v4"
ETFIQ_TERMINAL_GUARD_PROFILE = "etfiq_terminal_guard_schema_v1"
ETFIQ_TERMINAL_GUARD_IDENTITY = "investment_os_internal.br_control_guard_etfiq_scope_v1"
EXPECTED_CONTROL_ETFIQ = """-- TEST-only execution schema v4; preserve v3 and reserve only four ETFIQ pages.
ALTER TABLE investment_os_internal.br_control_execution_v1
    ADD COLUMN etfiq_dispatch_key text,
    ADD COLUMN etfiq_scope jsonb,
    DROP CONSTRAINT control_execution_transport,
    DROP CONSTRAINT control_execution_terminal,
    ADD CONSTRAINT control_execution_transport CHECK (
        (
            transport_kind='EDGE_CLAIM'
            AND response_role='RECEIPT'
            AND secondary_request_id IS NULL
            AND secondary_response_role IS NULL
            AND expected_date IS NULL
            AND occurrence_id IS NULL
            AND claim_sha256 IS NOT NULL
        )
        OR (
            transport_kind='DIRECT_PAIR'
            AND expected_date IS NOT NULL
            AND occurrence_id IS NOT NULL
            AND occurrence_id > 0
            AND secondary_request_id IS NOT NULL
            AND secondary_request_id BETWEEN 1 AND 9223372036854775806
            AND secondary_request_id<>request_id
            AND response_role ~ '^[A-Z][A-Z0-9_]{0,31}
    DOL_HISTORY_SCOPE_PROFILE: EXPECTED_DOL_HISTORY_SCOPE,
    DOL_HISTORY_SILVER_PROFILE: EXPECTED_DOL_HISTORY_SILVER,
    ETFIQ_SCOPE_PROFILE: EXPECTED_ETFIQ_SCOPE,
    RETRIEVAL_EVENT_PROFILE: EXPECTED_RETRIEVAL_EVENT,
    PROFILE: EXPECTED,
    SCOPE_PROFILE: EXPECTED_SCOPE,
    BLS_SCOPE_PROFILE: EXPECTED_BLS_SCOPE,
    NBP_SCOPE_PROFILE: EXPECTED_NBP_SCOPE,
    CURRENT_SCOPE_PROFILE: EXPECTED_CURRENT_SCOPE,
    CONTROL_PROFILE: EXPECTED_CONTROL,
    CONTROL_PAIR_PROFILE: EXPECTED_CONTROL_PAIR,
    CONTROL_SINGLE_PROFILE: EXPECTED_CONTROL_SINGLE,
}
IDENTITY = "investment_os_internal.br_bronze_capture_v1"


def schema_profile_valid(row):
    budget = row.get("resource_budget", {})
    if row.get("test_profile") == ETFIQ_TERMINAL_GUARD_PROFILE:
        return (
            row.get("id") == "C.ETFIQ.GUARD.001"
            and row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == ETFIQ_TERMINAL_GUARD_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on")
            == ["C.SHARED.EXECUTION.001", "C.SHARED.RETRIEVAL.001", "B.SHARED.CAPTURE.001"]
            and row.get("side_effects") == ["create_etfiq_terminal_guard"]
            and budget
            == {"max_formatted_loc": 100, "relation_reads": 2, "writes": 0, "network_calls": 0}
        )
    if row.get("test_profile") == CONTROL_ETFIQ_PROFILE:
        return (
            row.get("id") == "C.SHARED.EXECUTION.001"
            and row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == CONTROL_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects") == ["extend_execution_scope"]
            and budget
            == {"max_formatted_loc": 100, "relation_reads": 0, "writes": 0, "network_calls": 0}
        )
    if row.get("test_profile") == DOL_HISTORY_SCOPE_PROFILE:
        # Cumulative source-domain constraint exceeds the atomic LOC ceiling.
        return (
            row.get("layer") == "bronze"
            and row.get("class") == "domain"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects") == ["extend_capture_scope"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 102 <= budget["max_formatted_loc"] <= 200
        )
    if row.get("test_profile") == DOL_HISTORY_SILVER_PROFILE:
        return (
            row.get("layer") == "silver"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == DOL_HISTORY_SILVER_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001"]
            and row.get("side_effects") == ["create_dol_history_research_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 23 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") == RETRIEVAL_EVENT_PROFILE:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == RETRIEVAL_EVENT_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001", "C.SHARED.EXECUTION.001"]
            and row.get("side_effects") == ["create_retrieval_event_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 18 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") in {CONTROL_PROFILE, CONTROL_PAIR_PROFILE, CONTROL_SINGLE_PROFILE}:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == CONTROL_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects")
            == (
                ["create_execution_table"]
                if row["test_profile"] == CONTROL_PROFILE
                else ["extend_execution_scope"]
            )
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 28 <= budget["max_formatted_loc"] <= 100
        )
    return (
        row.get("test_profile") in EXPECTED_BY_PROFILE
        and row.get("layer") == "bronze"
        and row.get("class") == "atomic"
        and row.get("type") == "SCHEMA"
        and row.get("implementation") == IDENTITY
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("depends_on") == []
        and row.get("side_effects")
        == (
            ["create_capture_table"] if row["test_profile"] == PROFILE else ["extend_capture_scope"]
        )
        and isinstance(budget, dict)
        and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
        and type(budget.get("max_formatted_loc")) is int
        and (26 if row["test_profile"] == PROFILE else 1) <= budget["max_formatted_loc"] <= 100
    )


def schema_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") in EXPECTED_BY_PROFILE
    }


def check_schema(sql, contract):
    from pglast import parse_sql

    if not schema_profile_valid(contract):
        return ["Unqualified Bronze schema contract"]
    actual = [node.stmt for node in parse_sql(sql)]
    expected = [node.stmt for node in parse_sql(EXPECTED_BY_PROFILE[contract["test_profile"]])]
    if actual != expected:
        return ["Schema DDL differs from reviewed exact shape"]
    loc = sum(bool(line.strip()) for line in sql.splitlines())
    if loc > contract["resource_budget"]["max_formatted_loc"]:
        return ["Bronze schema LOC exceeds budget"]
    return []

            AND secondary_response_role IS NOT NULL
            AND secondary_response_role ~ '^[A-Z][A-Z0-9_]{0,31}
    DOL_HISTORY_SCOPE_PROFILE: EXPECTED_DOL_HISTORY_SCOPE,
    DOL_HISTORY_SILVER_PROFILE: EXPECTED_DOL_HISTORY_SILVER,
    ETFIQ_SCOPE_PROFILE: EXPECTED_ETFIQ_SCOPE,
    RETRIEVAL_EVENT_PROFILE: EXPECTED_RETRIEVAL_EVENT,
    PROFILE: EXPECTED,
    SCOPE_PROFILE: EXPECTED_SCOPE,
    BLS_SCOPE_PROFILE: EXPECTED_BLS_SCOPE,
    NBP_SCOPE_PROFILE: EXPECTED_NBP_SCOPE,
    CURRENT_SCOPE_PROFILE: EXPECTED_CURRENT_SCOPE,
    CONTROL_PROFILE: EXPECTED_CONTROL,
    CONTROL_PAIR_PROFILE: EXPECTED_CONTROL_PAIR,
    CONTROL_SINGLE_PROFILE: EXPECTED_CONTROL_SINGLE,
}
IDENTITY = "investment_os_internal.br_bronze_capture_v1"


def schema_profile_valid(row):
    budget = row.get("resource_budget", {})
    if row.get("test_profile") == DOL_HISTORY_SCOPE_PROFILE:
        # Cumulative source-domain constraint exceeds the atomic LOC ceiling.
        return (
            row.get("layer") == "bronze"
            and row.get("class") == "domain"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects") == ["extend_capture_scope"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 102 <= budget["max_formatted_loc"] <= 200
        )
    if row.get("test_profile") == DOL_HISTORY_SILVER_PROFILE:
        return (
            row.get("layer") == "silver"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == DOL_HISTORY_SILVER_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001"]
            and row.get("side_effects") == ["create_dol_history_research_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 23 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") == RETRIEVAL_EVENT_PROFILE:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == RETRIEVAL_EVENT_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001", "C.SHARED.EXECUTION.001"]
            and row.get("side_effects") == ["create_retrieval_event_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 18 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") in {CONTROL_PROFILE, CONTROL_PAIR_PROFILE, CONTROL_SINGLE_PROFILE}:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == CONTROL_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects")
            == (
                ["create_execution_table"]
                if row["test_profile"] == CONTROL_PROFILE
                else ["extend_execution_scope"]
            )
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 28 <= budget["max_formatted_loc"] <= 100
        )
    return (
        row.get("test_profile") in EXPECTED_BY_PROFILE
        and row.get("layer") == "bronze"
        and row.get("class") == "atomic"
        and row.get("type") == "SCHEMA"
        and row.get("implementation") == IDENTITY
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("depends_on") == []
        and row.get("side_effects")
        == (
            ["create_capture_table"] if row["test_profile"] == PROFILE else ["extend_capture_scope"]
        )
        and isinstance(budget, dict)
        and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
        and type(budget.get("max_formatted_loc")) is int
        and (26 if row["test_profile"] == PROFILE else 1) <= budget["max_formatted_loc"] <= 100
    )


def schema_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") in EXPECTED_BY_PROFILE
    }


def check_schema(sql, contract):
    from pglast import parse_sql

    if not schema_profile_valid(contract):
        return ["Unqualified Bronze schema contract"]
    actual = [node.stmt for node in parse_sql(sql)]
    expected = [node.stmt for node in parse_sql(EXPECTED_BY_PROFILE[contract["test_profile"]])]
    if actual != expected:
        return ["Schema DDL differs from reviewed exact shape"]
    loc = sum(bool(line.strip()) for line in sql.splitlines())
    if loc > contract["resource_budget"]["max_formatted_loc"]:
        return ["Bronze schema LOC exceeds budget"]
    return []

            AND response_role<>secondary_response_role
            AND claim_sha256 IS NULL AND claimed_at IS NULL
        )
        OR (
            transport_kind='DIRECT_SINGLE' AND process_id='B.BLS.CAPTURE.001'
            AND response_role='API' AND expected_date IS NOT NULL
            AND occurrence_id IS NULL AND secondary_request_id IS NULL
            AND secondary_response_role IS NULL AND claim_sha256 IS NULL AND claimed_at IS NULL
        )
        OR (
            transport_kind='DIRECT_ETFIQ_PAGE'
            AND process_id IN ('B.ETFIQ.SECTOR.001','B.ETFIQ.VOO.001',
                'B.ETFIQ.RSP_IVV.001','B.ETFIQ.SPY.001')
            AND response_role='PAGE' AND expected_date IS NULL AND occurrence_id IS NULL
            AND secondary_request_id IS NULL AND secondary_response_role IS NULL
            AND claim_sha256 IS NULL AND claimed_at IS NULL
        )
    ),
    ADD CONSTRAINT control_execution_terminal CHECK (
        (state='REQUESTED' AND finished_at IS NULL AND result_ref IS NULL AND reason IS NULL)
        OR (
            state='SUCCEEDED' AND finished_at IS NOT NULL AND result_ref IS NOT NULL AND reason IS NULL
            AND (transport_kind IN ('DIRECT_PAIR','DIRECT_SINGLE','DIRECT_ETFIQ_PAGE') OR claimed_at IS NOT NULL)
        )
        OR (
            state='FAILED' AND finished_at IS NOT NULL AND result_ref IS NULL
            AND reason IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED','AUTHORIZATION_REVOKED')
            AND reason IS NOT NULL
        )
    );
ALTER TABLE investment_os_internal.br_control_execution_v1
    ADD CONSTRAINT control_execution_etfiq_scope CHECK (
        (
            transport_kind<>'DIRECT_ETFIQ_PAGE'
            AND etfiq_dispatch_key IS NULL AND etfiq_scope IS NULL
        )
        OR (
            transport_kind='DIRECT_ETFIQ_PAGE'
            AND etfiq_dispatch_key IS NOT NULL
            AND etfiq_dispatch_key='AUTO-ETFIQ-'||to_char(slot_at AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI')
            AND etfiq_scope IS NOT NULL AND jsonb_typeof(etfiq_scope)='array'
            AND octet_length(etfiq_scope::text)<=262144
            AND CASE WHEN jsonb_typeof(etfiq_scope)='array'
                THEN jsonb_array_length(etfiq_scope) BETWEEN 1 AND 512 ELSE false END
        )
    );
"""
EXPECTED_ETFIQ_TERMINAL_GUARD = """-- TEST-only immutable ETFIQ scope and terminal capture/event identity guard.
CREATE FUNCTION investment_os_internal.br_control_guard_etfiq_scope_v1()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    code_pattern text;
    total int;
    unique_ids int;
    unique_targets int;
    valid int;
    ordered jsonb;
BEGIN
    IF TG_OP='UPDATE' THEN
        IF (OLD.transport_kind='DIRECT_ETFIQ_PAGE' OR NEW.transport_kind='DIRECT_ETFIQ_PAGE')
            AND (ROW(OLD.execution_id,OLD.process_id,OLD.slot_at,OLD.request_id,OLD.requested_at,
                OLD.expires_at,OLD.transport_kind,OLD.response_role,OLD.etfiq_dispatch_key,OLD.etfiq_scope)
            IS DISTINCT FROM ROW(NEW.execution_id,NEW.process_id,NEW.slot_at,NEW.request_id,NEW.requested_at,
                NEW.expires_at,NEW.transport_kind,NEW.response_role,NEW.etfiq_dispatch_key,NEW.etfiq_scope)
                OR (OLD.state<>'REQUESTED' AND to_jsonb(OLD) IS DISTINCT FROM to_jsonb(NEW)))
        THEN RAISE EXCEPTION 'ETFIQ_EXECUTION_SCOPE_IMMUTABLE'; END IF;
        IF OLD.transport_kind='DIRECT_ETFIQ_PAGE' AND OLD.state='REQUESTED'
            AND NEW.state='SUCCEEDED' AND NOT EXISTS (
                SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 r
                JOIN investment_os_internal.br_bronze_capture_v1 c USING(capture_id)
                WHERE r.execution_id=NEW.execution_id AND r.control_request_id=NEW.request_id
                    AND r.capture_id=NEW.result_ref AND r.response_hash_basis='DECODED_HTTP_TEXT_UTF8'
                    AND r.retrieved_at BETWEEN NEW.requested_at AND NEW.expires_at
                    AND r.recorded_at<=NEW.finished_at AND NEW.finished_at<=clock_timestamp()
                    AND c.source_profile='ETFIQ_COMPUTED_PAGE_V1'
                    AND c.media_type='application/vnd.br.etfiq-computed+json' AND c.parser_version='1.0.0'
                    AND c.retrieved_at<=r.retrieved_at AND c.recorded_at<=r.recorded_at
                    AND c.source_url=CASE NEW.process_id
                        WHEN 'B.ETFIQ.SECTOR.001' THEN 'https://etfiq.com/markets/sectors/'
                        WHEN 'B.ETFIQ.VOO.001' THEN 'https://etfiq.com/markets/'
                        WHEN 'B.ETFIQ.RSP_IVV.001' THEN 'https://etfiq.com/funds/rsp/technical/'
                        WHEN 'B.ETFIQ.SPY.001' THEN 'https://etfiq.com/funds/spy/technical/' END
            )
        THEN RAISE EXCEPTION 'ETFIQ_EXECUTION_TERMINAL_EVENT'; END IF;
        IF OLD.transport_kind='DIRECT_ETFIQ_PAGE' AND OLD.state='REQUESTED'
            AND NEW.state='FAILED' AND EXISTS (
                SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1 r
                WHERE r.execution_id=NEW.execution_id
            )
        THEN RAISE EXCEPTION 'ETFIQ_EXECUTION_FAILURE_EVENT'; END IF;
        RETURN NEW;
    END IF;
    IF NEW.transport_kind<>'DIRECT_ETFIQ_PAGE' THEN RETURN NEW; END IF;
    IF NEW.state<>'REQUESTED' OR NOT isfinite(NEW.slot_at)
        OR NOT isfinite(NEW.requested_at) OR NOT isfinite(NEW.expires_at)
        OR jsonb_typeof(NEW.etfiq_scope) IS DISTINCT FROM 'array'
        OR octet_length(NEW.etfiq_scope::text)>262144
        OR jsonb_array_length(NEW.etfiq_scope) NOT BETWEEN 1 AND 512
    THEN RAISE EXCEPTION 'ETFIQ_EXECUTION_SCOPE_SHAPE'; END IF;
    code_pattern:=CASE NEW.process_id
        WHEN 'B.ETFIQ.SECTOR.001' THEN '^DR_EQ_SECTOR_(COMMUNICATIONS|CONSUMER_CYCLICAL|CONSUMER_DEFENSIVE|ENERGY|'
            ||
    'FINANCIALS|HEALTH_CARE|INDUSTRIALS|MATERIALS|REAL_ESTATE|TECHNOLOGY|UTILITIES)_(TR1W|TR1M|TR3M|FLOW1M|FLOW3M)
    DOL_HISTORY_SCOPE_PROFILE: EXPECTED_DOL_HISTORY_SCOPE,
    DOL_HISTORY_SILVER_PROFILE: EXPECTED_DOL_HISTORY_SILVER,
    ETFIQ_SCOPE_PROFILE: EXPECTED_ETFIQ_SCOPE,
    RETRIEVAL_EVENT_PROFILE: EXPECTED_RETRIEVAL_EVENT,
    PROFILE: EXPECTED,
    SCOPE_PROFILE: EXPECTED_SCOPE,
    BLS_SCOPE_PROFILE: EXPECTED_BLS_SCOPE,
    NBP_SCOPE_PROFILE: EXPECTED_NBP_SCOPE,
    CURRENT_SCOPE_PROFILE: EXPECTED_CURRENT_SCOPE,
    CONTROL_PROFILE: EXPECTED_CONTROL,
    CONTROL_PAIR_PROFILE: EXPECTED_CONTROL_PAIR,
    CONTROL_SINGLE_PROFILE: EXPECTED_CONTROL_SINGLE,
}
IDENTITY = "investment_os_internal.br_bronze_capture_v1"


def schema_profile_valid(row):
    budget = row.get("resource_budget", {})
    if row.get("test_profile") == DOL_HISTORY_SCOPE_PROFILE:
        # Cumulative source-domain constraint exceeds the atomic LOC ceiling.
        return (
            row.get("layer") == "bronze"
            and row.get("class") == "domain"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects") == ["extend_capture_scope"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 102 <= budget["max_formatted_loc"] <= 200
        )
    if row.get("test_profile") == DOL_HISTORY_SILVER_PROFILE:
        return (
            row.get("layer") == "silver"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == DOL_HISTORY_SILVER_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001"]
            and row.get("side_effects") == ["create_dol_history_research_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 23 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") == RETRIEVAL_EVENT_PROFILE:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == RETRIEVAL_EVENT_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001", "C.SHARED.EXECUTION.001"]
            and row.get("side_effects") == ["create_retrieval_event_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 18 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") in {CONTROL_PROFILE, CONTROL_PAIR_PROFILE, CONTROL_SINGLE_PROFILE}:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == CONTROL_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects")
            == (
                ["create_execution_table"]
                if row["test_profile"] == CONTROL_PROFILE
                else ["extend_execution_scope"]
            )
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 28 <= budget["max_formatted_loc"] <= 100
        )
    return (
        row.get("test_profile") in EXPECTED_BY_PROFILE
        and row.get("layer") == "bronze"
        and row.get("class") == "atomic"
        and row.get("type") == "SCHEMA"
        and row.get("implementation") == IDENTITY
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("depends_on") == []
        and row.get("side_effects")
        == (
            ["create_capture_table"] if row["test_profile"] == PROFILE else ["extend_capture_scope"]
        )
        and isinstance(budget, dict)
        and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
        and type(budget.get("max_formatted_loc")) is int
        and (26 if row["test_profile"] == PROFILE else 1) <= budget["max_formatted_loc"] <= 100
    )


def schema_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") in EXPECTED_BY_PROFILE
    }


def check_schema(sql, contract):
    from pglast import parse_sql

    if not schema_profile_valid(contract):
        return ["Unqualified Bronze schema contract"]
    actual = [node.stmt for node in parse_sql(sql)]
    expected = [node.stmt for node in parse_sql(EXPECTED_BY_PROFILE[contract["test_profile"]])]
    if actual != expected:
        return ["Schema DDL differs from reviewed exact shape"]
    loc = sum(bool(line.strip()) for line in sql.splitlines())
    if loc > contract["resource_budget"]["max_formatted_loc"]:
        return ["Bronze schema LOC exceeds budget"]
    return []

        WHEN 'B.ETFIQ.VOO.001' THEN '^DR_EQ_VOO_TR(1W|1M|3M)
    DOL_HISTORY_SCOPE_PROFILE: EXPECTED_DOL_HISTORY_SCOPE,
    DOL_HISTORY_SILVER_PROFILE: EXPECTED_DOL_HISTORY_SILVER,
    ETFIQ_SCOPE_PROFILE: EXPECTED_ETFIQ_SCOPE,
    RETRIEVAL_EVENT_PROFILE: EXPECTED_RETRIEVAL_EVENT,
    PROFILE: EXPECTED,
    SCOPE_PROFILE: EXPECTED_SCOPE,
    BLS_SCOPE_PROFILE: EXPECTED_BLS_SCOPE,
    NBP_SCOPE_PROFILE: EXPECTED_NBP_SCOPE,
    CURRENT_SCOPE_PROFILE: EXPECTED_CURRENT_SCOPE,
    CONTROL_PROFILE: EXPECTED_CONTROL,
    CONTROL_PAIR_PROFILE: EXPECTED_CONTROL_PAIR,
    CONTROL_SINGLE_PROFILE: EXPECTED_CONTROL_SINGLE,
}
IDENTITY = "investment_os_internal.br_bronze_capture_v1"


def schema_profile_valid(row):
    budget = row.get("resource_budget", {})
    if row.get("test_profile") == DOL_HISTORY_SCOPE_PROFILE:
        # Cumulative source-domain constraint exceeds the atomic LOC ceiling.
        return (
            row.get("layer") == "bronze"
            and row.get("class") == "domain"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects") == ["extend_capture_scope"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 102 <= budget["max_formatted_loc"] <= 200
        )
    if row.get("test_profile") == DOL_HISTORY_SILVER_PROFILE:
        return (
            row.get("layer") == "silver"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == DOL_HISTORY_SILVER_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001"]
            and row.get("side_effects") == ["create_dol_history_research_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 23 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") == RETRIEVAL_EVENT_PROFILE:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == RETRIEVAL_EVENT_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001", "C.SHARED.EXECUTION.001"]
            and row.get("side_effects") == ["create_retrieval_event_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 18 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") in {CONTROL_PROFILE, CONTROL_PAIR_PROFILE, CONTROL_SINGLE_PROFILE}:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == CONTROL_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects")
            == (
                ["create_execution_table"]
                if row["test_profile"] == CONTROL_PROFILE
                else ["extend_execution_scope"]
            )
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 28 <= budget["max_formatted_loc"] <= 100
        )
    return (
        row.get("test_profile") in EXPECTED_BY_PROFILE
        and row.get("layer") == "bronze"
        and row.get("class") == "atomic"
        and row.get("type") == "SCHEMA"
        and row.get("implementation") == IDENTITY
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("depends_on") == []
        and row.get("side_effects")
        == (
            ["create_capture_table"] if row["test_profile"] == PROFILE else ["extend_capture_scope"]
        )
        and isinstance(budget, dict)
        and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
        and type(budget.get("max_formatted_loc")) is int
        and (26 if row["test_profile"] == PROFILE else 1) <= budget["max_formatted_loc"] <= 100
    )


def schema_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") in EXPECTED_BY_PROFILE
    }


def check_schema(sql, contract):
    from pglast import parse_sql

    if not schema_profile_valid(contract):
        return ["Unqualified Bronze schema contract"]
    actual = [node.stmt for node in parse_sql(sql)]
    expected = [node.stmt for node in parse_sql(EXPECTED_BY_PROFILE[contract["test_profile"]])]
    if actual != expected:
        return ["Schema DDL differs from reviewed exact shape"]
    loc = sum(bool(line.strip()) for line in sql.splitlines())
    if loc > contract["resource_budget"]["max_formatted_loc"]:
        return ["Bronze schema LOC exceeds budget"]
    return []

        WHEN 'B.ETFIQ.RSP_IVV.001' THEN '^DR_EQ_(RSP|IVV)_TR3M
    DOL_HISTORY_SCOPE_PROFILE: EXPECTED_DOL_HISTORY_SCOPE,
    DOL_HISTORY_SILVER_PROFILE: EXPECTED_DOL_HISTORY_SILVER,
    ETFIQ_SCOPE_PROFILE: EXPECTED_ETFIQ_SCOPE,
    RETRIEVAL_EVENT_PROFILE: EXPECTED_RETRIEVAL_EVENT,
    PROFILE: EXPECTED,
    SCOPE_PROFILE: EXPECTED_SCOPE,
    BLS_SCOPE_PROFILE: EXPECTED_BLS_SCOPE,
    NBP_SCOPE_PROFILE: EXPECTED_NBP_SCOPE,
    CURRENT_SCOPE_PROFILE: EXPECTED_CURRENT_SCOPE,
    CONTROL_PROFILE: EXPECTED_CONTROL,
    CONTROL_PAIR_PROFILE: EXPECTED_CONTROL_PAIR,
    CONTROL_SINGLE_PROFILE: EXPECTED_CONTROL_SINGLE,
}
IDENTITY = "investment_os_internal.br_bronze_capture_v1"


def schema_profile_valid(row):
    budget = row.get("resource_budget", {})
    if row.get("test_profile") == DOL_HISTORY_SCOPE_PROFILE:
        # Cumulative source-domain constraint exceeds the atomic LOC ceiling.
        return (
            row.get("layer") == "bronze"
            and row.get("class") == "domain"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects") == ["extend_capture_scope"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 102 <= budget["max_formatted_loc"] <= 200
        )
    if row.get("test_profile") == DOL_HISTORY_SILVER_PROFILE:
        return (
            row.get("layer") == "silver"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == DOL_HISTORY_SILVER_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001"]
            and row.get("side_effects") == ["create_dol_history_research_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 23 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") == RETRIEVAL_EVENT_PROFILE:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == RETRIEVAL_EVENT_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001", "C.SHARED.EXECUTION.001"]
            and row.get("side_effects") == ["create_retrieval_event_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 18 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") in {CONTROL_PROFILE, CONTROL_PAIR_PROFILE, CONTROL_SINGLE_PROFILE}:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == CONTROL_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects")
            == (
                ["create_execution_table"]
                if row["test_profile"] == CONTROL_PROFILE
                else ["extend_execution_scope"]
            )
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 28 <= budget["max_formatted_loc"] <= 100
        )
    return (
        row.get("test_profile") in EXPECTED_BY_PROFILE
        and row.get("layer") == "bronze"
        and row.get("class") == "atomic"
        and row.get("type") == "SCHEMA"
        and row.get("implementation") == IDENTITY
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("depends_on") == []
        and row.get("side_effects")
        == (
            ["create_capture_table"] if row["test_profile"] == PROFILE else ["extend_capture_scope"]
        )
        and isinstance(budget, dict)
        and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
        and type(budget.get("max_formatted_loc")) is int
        and (26 if row["test_profile"] == PROFILE else 1) <= budget["max_formatted_loc"] <= 100
    )


def schema_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") in EXPECTED_BY_PROFILE
    }


def check_schema(sql, contract):
    from pglast import parse_sql

    if not schema_profile_valid(contract):
        return ["Unqualified Bronze schema contract"]
    actual = [node.stmt for node in parse_sql(sql)]
    expected = [node.stmt for node in parse_sql(EXPECTED_BY_PROFILE[contract["test_profile"]])]
    if actual != expected:
        return ["Schema DDL differs from reviewed exact shape"]
    loc = sum(bool(line.strip()) for line in sql.splitlines())
    if loc > contract["resource_budget"]["max_formatted_loc"]:
        return ["Bronze schema LOC exceeds budget"]
    return []

        WHEN 'B.ETFIQ.SPY.001' THEN '^DR_EQ_SPY_MA200_DISTANCE
    DOL_HISTORY_SCOPE_PROFILE: EXPECTED_DOL_HISTORY_SCOPE,
    DOL_HISTORY_SILVER_PROFILE: EXPECTED_DOL_HISTORY_SILVER,
    ETFIQ_SCOPE_PROFILE: EXPECTED_ETFIQ_SCOPE,
    RETRIEVAL_EVENT_PROFILE: EXPECTED_RETRIEVAL_EVENT,
    PROFILE: EXPECTED,
    SCOPE_PROFILE: EXPECTED_SCOPE,
    BLS_SCOPE_PROFILE: EXPECTED_BLS_SCOPE,
    NBP_SCOPE_PROFILE: EXPECTED_NBP_SCOPE,
    CURRENT_SCOPE_PROFILE: EXPECTED_CURRENT_SCOPE,
    CONTROL_PROFILE: EXPECTED_CONTROL,
    CONTROL_PAIR_PROFILE: EXPECTED_CONTROL_PAIR,
    CONTROL_SINGLE_PROFILE: EXPECTED_CONTROL_SINGLE,
}
IDENTITY = "investment_os_internal.br_bronze_capture_v1"


def schema_profile_valid(row):
    budget = row.get("resource_budget", {})
    if row.get("test_profile") == DOL_HISTORY_SCOPE_PROFILE:
        # Cumulative source-domain constraint exceeds the atomic LOC ceiling.
        return (
            row.get("layer") == "bronze"
            and row.get("class") == "domain"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects") == ["extend_capture_scope"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 102 <= budget["max_formatted_loc"] <= 200
        )
    if row.get("test_profile") == DOL_HISTORY_SILVER_PROFILE:
        return (
            row.get("layer") == "silver"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == DOL_HISTORY_SILVER_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001"]
            and row.get("side_effects") == ["create_dol_history_research_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 23 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") == RETRIEVAL_EVENT_PROFILE:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == RETRIEVAL_EVENT_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001", "C.SHARED.EXECUTION.001"]
            and row.get("side_effects") == ["create_retrieval_event_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 18 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") in {CONTROL_PROFILE, CONTROL_PAIR_PROFILE, CONTROL_SINGLE_PROFILE}:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == CONTROL_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects")
            == (
                ["create_execution_table"]
                if row["test_profile"] == CONTROL_PROFILE
                else ["extend_execution_scope"]
            )
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 28 <= budget["max_formatted_loc"] <= 100
        )
    return (
        row.get("test_profile") in EXPECTED_BY_PROFILE
        and row.get("layer") == "bronze"
        and row.get("class") == "atomic"
        and row.get("type") == "SCHEMA"
        and row.get("implementation") == IDENTITY
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("depends_on") == []
        and row.get("side_effects")
        == (
            ["create_capture_table"] if row["test_profile"] == PROFILE else ["extend_capture_scope"]
        )
        and isinstance(budget, dict)
        and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
        and type(budget.get("max_formatted_loc")) is int
        and (26 if row["test_profile"] == PROFILE else 1) <= budget["max_formatted_loc"] <= 100
    )


def schema_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") in EXPECTED_BY_PROFILE
    }


def check_schema(sql, contract):
    from pglast import parse_sql

    if not schema_profile_valid(contract):
        return ["Unqualified Bronze schema contract"]
    actual = [node.stmt for node in parse_sql(sql)]
    expected = [node.stmt for node in parse_sql(EXPECTED_BY_PROFILE[contract["test_profile"]])]
    if actual != expected:
        return ["Schema DDL differs from reviewed exact shape"]
    loc = sum(bool(line.strip()) for line in sql.splitlines())
    if loc > contract["resource_budget"]["max_formatted_loc"]:
        return ["Bronze schema LOC exceeds budget"]
    return []

        ELSE NULL END;
    SELECT count(*),count(DISTINCT r->>'occurrence_id'),
        count(DISTINCT (r->>'indicator_code',r->>'source_date')),
        count(*) FILTER (WHERE jsonb_typeof(r)='object'
            AND r=jsonb_build_object('occurrence_id',r->'occurrence_id',
                'indicator_code',r->'indicator_code','source_date',r->'source_date')
            AND jsonb_typeof(r->'occurrence_id')='number'
            AND (r->>'occurrence_id')~'^[1-9][0-9]{0,18}
    DOL_HISTORY_SCOPE_PROFILE: EXPECTED_DOL_HISTORY_SCOPE,
    DOL_HISTORY_SILVER_PROFILE: EXPECTED_DOL_HISTORY_SILVER,
    ETFIQ_SCOPE_PROFILE: EXPECTED_ETFIQ_SCOPE,
    RETRIEVAL_EVENT_PROFILE: EXPECTED_RETRIEVAL_EVENT,
    PROFILE: EXPECTED,
    SCOPE_PROFILE: EXPECTED_SCOPE,
    BLS_SCOPE_PROFILE: EXPECTED_BLS_SCOPE,
    NBP_SCOPE_PROFILE: EXPECTED_NBP_SCOPE,
    CURRENT_SCOPE_PROFILE: EXPECTED_CURRENT_SCOPE,
    CONTROL_PROFILE: EXPECTED_CONTROL,
    CONTROL_PAIR_PROFILE: EXPECTED_CONTROL_PAIR,
    CONTROL_SINGLE_PROFILE: EXPECTED_CONTROL_SINGLE,
}
IDENTITY = "investment_os_internal.br_bronze_capture_v1"


def schema_profile_valid(row):
    budget = row.get("resource_budget", {})
    if row.get("test_profile") == DOL_HISTORY_SCOPE_PROFILE:
        # Cumulative source-domain constraint exceeds the atomic LOC ceiling.
        return (
            row.get("layer") == "bronze"
            and row.get("class") == "domain"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects") == ["extend_capture_scope"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 102 <= budget["max_formatted_loc"] <= 200
        )
    if row.get("test_profile") == DOL_HISTORY_SILVER_PROFILE:
        return (
            row.get("layer") == "silver"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == DOL_HISTORY_SILVER_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001"]
            and row.get("side_effects") == ["create_dol_history_research_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 23 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") == RETRIEVAL_EVENT_PROFILE:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == RETRIEVAL_EVENT_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001", "C.SHARED.EXECUTION.001"]
            and row.get("side_effects") == ["create_retrieval_event_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 18 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") in {CONTROL_PROFILE, CONTROL_PAIR_PROFILE, CONTROL_SINGLE_PROFILE}:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == CONTROL_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects")
            == (
                ["create_execution_table"]
                if row["test_profile"] == CONTROL_PROFILE
                else ["extend_execution_scope"]
            )
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 28 <= budget["max_formatted_loc"] <= 100
        )
    return (
        row.get("test_profile") in EXPECTED_BY_PROFILE
        and row.get("layer") == "bronze"
        and row.get("class") == "atomic"
        and row.get("type") == "SCHEMA"
        and row.get("implementation") == IDENTITY
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("depends_on") == []
        and row.get("side_effects")
        == (
            ["create_capture_table"] if row["test_profile"] == PROFILE else ["extend_capture_scope"]
        )
        and isinstance(budget, dict)
        and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
        and type(budget.get("max_formatted_loc")) is int
        and (26 if row["test_profile"] == PROFILE else 1) <= budget["max_formatted_loc"] <= 100
    )


def schema_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") in EXPECTED_BY_PROFILE
    }


def check_schema(sql, contract):
    from pglast import parse_sql

    if not schema_profile_valid(contract):
        return ["Unqualified Bronze schema contract"]
    actual = [node.stmt for node in parse_sql(sql)]
    expected = [node.stmt for node in parse_sql(EXPECTED_BY_PROFILE[contract["test_profile"]])]
    if actual != expected:
        return ["Schema DDL differs from reviewed exact shape"]
    loc = sum(bool(line.strip()) for line in sql.splitlines())
    if loc > contract["resource_budget"]["max_formatted_loc"]:
        return ["Bronze schema LOC exceeds budget"]
    return []

            AND (r->>'occurrence_id')::numeric<=9223372036854775807
            AND jsonb_typeof(r->'indicator_code')='string' AND (r->>'indicator_code')~code_pattern
            AND jsonb_typeof(r->'source_date')='string' AND (r->>'source_date')~'^[0-9]{4}-[0-9]{2}-[0-9]{2}
    DOL_HISTORY_SCOPE_PROFILE: EXPECTED_DOL_HISTORY_SCOPE,
    DOL_HISTORY_SILVER_PROFILE: EXPECTED_DOL_HISTORY_SILVER,
    ETFIQ_SCOPE_PROFILE: EXPECTED_ETFIQ_SCOPE,
    RETRIEVAL_EVENT_PROFILE: EXPECTED_RETRIEVAL_EVENT,
    PROFILE: EXPECTED,
    SCOPE_PROFILE: EXPECTED_SCOPE,
    BLS_SCOPE_PROFILE: EXPECTED_BLS_SCOPE,
    NBP_SCOPE_PROFILE: EXPECTED_NBP_SCOPE,
    CURRENT_SCOPE_PROFILE: EXPECTED_CURRENT_SCOPE,
    CONTROL_PROFILE: EXPECTED_CONTROL,
    CONTROL_PAIR_PROFILE: EXPECTED_CONTROL_PAIR,
    CONTROL_SINGLE_PROFILE: EXPECTED_CONTROL_SINGLE,
}
IDENTITY = "investment_os_internal.br_bronze_capture_v1"


def schema_profile_valid(row):
    budget = row.get("resource_budget", {})
    if row.get("test_profile") == DOL_HISTORY_SCOPE_PROFILE:
        # Cumulative source-domain constraint exceeds the atomic LOC ceiling.
        return (
            row.get("layer") == "bronze"
            and row.get("class") == "domain"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects") == ["extend_capture_scope"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 102 <= budget["max_formatted_loc"] <= 200
        )
    if row.get("test_profile") == DOL_HISTORY_SILVER_PROFILE:
        return (
            row.get("layer") == "silver"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == DOL_HISTORY_SILVER_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001"]
            and row.get("side_effects") == ["create_dol_history_research_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 23 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") == RETRIEVAL_EVENT_PROFILE:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == RETRIEVAL_EVENT_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001", "C.SHARED.EXECUTION.001"]
            and row.get("side_effects") == ["create_retrieval_event_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 18 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") in {CONTROL_PROFILE, CONTROL_PAIR_PROFILE, CONTROL_SINGLE_PROFILE}:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == CONTROL_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects")
            == (
                ["create_execution_table"]
                if row["test_profile"] == CONTROL_PROFILE
                else ["extend_execution_scope"]
            )
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 28 <= budget["max_formatted_loc"] <= 100
        )
    return (
        row.get("test_profile") in EXPECTED_BY_PROFILE
        and row.get("layer") == "bronze"
        and row.get("class") == "atomic"
        and row.get("type") == "SCHEMA"
        and row.get("implementation") == IDENTITY
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("depends_on") == []
        and row.get("side_effects")
        == (
            ["create_capture_table"] if row["test_profile"] == PROFILE else ["extend_capture_scope"]
        )
        and isinstance(budget, dict)
        and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
        and type(budget.get("max_formatted_loc")) is int
        and (26 if row["test_profile"] == PROFILE else 1) <= budget["max_formatted_loc"] <= 100
    )


def schema_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") in EXPECTED_BY_PROFILE
    }


def check_schema(sql, contract):
    from pglast import parse_sql

    if not schema_profile_valid(contract):
        return ["Unqualified Bronze schema contract"]
    actual = [node.stmt for node in parse_sql(sql)]
    expected = [node.stmt for node in parse_sql(EXPECTED_BY_PROFILE[contract["test_profile"]])]
    if actual != expected:
        return ["Schema DDL differs from reviewed exact shape"]
    loc = sum(bool(line.strip()) for line in sql.splitlines())
    if loc > contract["resource_budget"]["max_formatted_loc"]:
        return ["Bronze schema LOC exceeds budget"]
    return []

            AND (r->>'source_date')=(r->>'source_date')::date::text
            AND (r->>'source_date')::date<=(NEW.requested_at AT TIME ZONE 'America/New_York')::date),
        jsonb_agg(r ORDER BY (r->>'occurrence_id')::numeric)
    INTO total,unique_ids,unique_targets,valid,ordered FROM jsonb_array_elements(NEW.etfiq_scope) t(r);
    IF total<>unique_ids OR total<>unique_targets OR total<>valid OR ordered IS DISTINCT FROM NEW.etfiq_scope
    THEN RAISE EXCEPTION 'ETFIQ_EXECUTION_SCOPE_INVALID'; END IF;
    RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_guard_etfiq_scope_v1()
    FROM PUBLIC, anon, authenticated, service_role;
CREATE TRIGGER br_control_guard_etfiq_scope_v1
BEFORE INSERT OR UPDATE ON investment_os_internal.br_control_execution_v1
FOR EACH ROW EXECUTE FUNCTION investment_os_internal.br_control_guard_etfiq_scope_v1();
"""

EXPECTED_BY_PROFILE = {
    CONTROL_ETFIQ_PROFILE: EXPECTED_CONTROL_ETFIQ,
    ETFIQ_TERMINAL_GUARD_PROFILE: EXPECTED_ETFIQ_TERMINAL_GUARD,
    DOL_HISTORY_SCOPE_PROFILE: EXPECTED_DOL_HISTORY_SCOPE,
    DOL_HISTORY_SILVER_PROFILE: EXPECTED_DOL_HISTORY_SILVER,
    ETFIQ_SCOPE_PROFILE: EXPECTED_ETFIQ_SCOPE,
    RETRIEVAL_EVENT_PROFILE: EXPECTED_RETRIEVAL_EVENT,
    PROFILE: EXPECTED,
    SCOPE_PROFILE: EXPECTED_SCOPE,
    BLS_SCOPE_PROFILE: EXPECTED_BLS_SCOPE,
    NBP_SCOPE_PROFILE: EXPECTED_NBP_SCOPE,
    CURRENT_SCOPE_PROFILE: EXPECTED_CURRENT_SCOPE,
    CONTROL_PROFILE: EXPECTED_CONTROL,
    CONTROL_PAIR_PROFILE: EXPECTED_CONTROL_PAIR,
    CONTROL_SINGLE_PROFILE: EXPECTED_CONTROL_SINGLE,
}
IDENTITY = "investment_os_internal.br_bronze_capture_v1"


def schema_profile_valid(row):
    budget = row.get("resource_budget", {})
    if row.get("test_profile") == DOL_HISTORY_SCOPE_PROFILE:
        # Cumulative source-domain constraint exceeds the atomic LOC ceiling.
        return (
            row.get("layer") == "bronze"
            and row.get("class") == "domain"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects") == ["extend_capture_scope"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 102 <= budget["max_formatted_loc"] <= 200
        )
    if row.get("test_profile") == DOL_HISTORY_SILVER_PROFILE:
        return (
            row.get("layer") == "silver"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == DOL_HISTORY_SILVER_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001"]
            and row.get("side_effects") == ["create_dol_history_research_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 23 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") == RETRIEVAL_EVENT_PROFILE:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == RETRIEVAL_EVENT_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == ["B.SHARED.CAPTURE.001", "C.SHARED.EXECUTION.001"]
            and row.get("side_effects") == ["create_retrieval_event_table"]
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 18 <= budget["max_formatted_loc"] <= 100
        )
    if row.get("test_profile") in {CONTROL_PROFILE, CONTROL_PAIR_PROFILE, CONTROL_SINGLE_PROFILE}:
        return (
            row.get("layer") == "control-plane"
            and row.get("class") == "atomic"
            and row.get("type") == "SCHEMA"
            and row.get("implementation") == CONTROL_IDENTITY
            and row.get("status") == "PILOT_NOT_CONNECTED"
            and row.get("depends_on") == []
            and row.get("side_effects")
            == (
                ["create_execution_table"]
                if row["test_profile"] == CONTROL_PROFILE
                else ["extend_execution_scope"]
            )
            and isinstance(budget, dict)
            and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
            and type(budget.get("max_formatted_loc")) is int
            and 28 <= budget["max_formatted_loc"] <= 100
        )
    return (
        row.get("test_profile") in EXPECTED_BY_PROFILE
        and row.get("layer") == "bronze"
        and row.get("class") == "atomic"
        and row.get("type") == "SCHEMA"
        and row.get("implementation") == IDENTITY
        and row.get("status") == "PILOT_NOT_CONNECTED"
        and row.get("depends_on") == []
        and row.get("side_effects")
        == (
            ["create_capture_table"] if row["test_profile"] == PROFILE else ["extend_capture_scope"]
        )
        and isinstance(budget, dict)
        and all(budget.get(k) == 0 for k in ("relation_reads", "writes", "network_calls"))
        and type(budget.get("max_formatted_loc")) is int
        and (26 if row["test_profile"] == PROFILE else 1) <= budget["max_formatted_loc"] <= 100
    )


def schema_paths(ledger):
    return {
        entry["path"]: entry["contract"]
        for entry in ledger["migrations"]
        if entry["contract"].get("test_profile") in EXPECTED_BY_PROFILE
    }


def check_schema(sql, contract):
    from pglast import parse_sql

    if not schema_profile_valid(contract):
        return ["Unqualified Bronze schema contract"]
    actual = [node.stmt for node in parse_sql(sql)]
    expected = [node.stmt for node in parse_sql(EXPECTED_BY_PROFILE[contract["test_profile"]])]
    if actual != expected:
        return ["Schema DDL differs from reviewed exact shape"]
    loc = sum(bool(line.strip()) for line in sql.splitlines())
    if loc > contract["resource_budget"]["max_formatted_loc"]:
        return ["Bronze schema LOC exceeds budget"]
    return []
