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
            AND response_role ~ '^[A-Z][A-Z0-9_]{0,31}
CONTROL_PROFILE = "control_execution_schema_v1"
CONTROL_IDENTITY = "investment_os_internal.br_control_execution_v1"
PROFILE = "bronze_capture_schema_v1"
SCOPE_PROFILE = "bronze_capture_schema_scope_v2"
BLS_SCOPE_PROFILE = "bronze_capture_schema_scope_v3"
NBP_SCOPE_PROFILE = "bronze_capture_schema_scope_v4"
CURRENT_SCOPE_PROFILE = "bronze_capture_schema_scope_v5"
EXPECTED_BY_PROFILE = {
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
CONTROL_PROFILE = "control_execution_schema_v1"
CONTROL_IDENTITY = "investment_os_internal.br_control_execution_v1"
PROFILE = "bronze_capture_schema_v1"
SCOPE_PROFILE = "bronze_capture_schema_scope_v2"
BLS_SCOPE_PROFILE = "bronze_capture_schema_scope_v3"
NBP_SCOPE_PROFILE = "bronze_capture_schema_scope_v4"
CURRENT_SCOPE_PROFILE = "bronze_capture_schema_scope_v5"
EXPECTED_BY_PROFILE = {
    PROFILE: EXPECTED,
    SCOPE_PROFILE: EXPECTED_SCOPE,
    BLS_SCOPE_PROFILE: EXPECTED_BLS_SCOPE,
    NBP_SCOPE_PROFILE: EXPECTED_NBP_SCOPE,
    CURRENT_SCOPE_PROFILE: EXPECTED_CURRENT_SCOPE,
    CONTROL_PROFILE: EXPECTED_CONTROL,
    CONTROL_PAIR_PROFILE: EXPECTED_CONTROL_PAIR,
}
IDENTITY = "investment_os_internal.br_bronze_capture_v1"


def schema_profile_valid(row):
    budget = row.get("resource_budget", {})
    if row.get("test_profile") in {CONTROL_PROFILE, CONTROL_PAIR_PROFILE}:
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
EXPECTED_BY_PROFILE = {
    PROFILE: EXPECTED,
    SCOPE_PROFILE: EXPECTED_SCOPE,
    BLS_SCOPE_PROFILE: EXPECTED_BLS_SCOPE,
    NBP_SCOPE_PROFILE: EXPECTED_NBP_SCOPE,
    CURRENT_SCOPE_PROFILE: EXPECTED_CURRENT_SCOPE,
    CONTROL_PROFILE: EXPECTED_CONTROL,
    CONTROL_PAIR_PROFILE: EXPECTED_CONTROL_PAIR,
}
IDENTITY = "investment_os_internal.br_bronze_capture_v1"


def schema_profile_valid(row):
    budget = row.get("resource_budget", {})
    if row.get("test_profile") in {CONTROL_PROFILE, CONTROL_PAIR_PROFILE}:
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
