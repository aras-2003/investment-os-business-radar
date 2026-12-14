-- Exact fixture; isolated runner substitutes the single artifact marker below.
-- Synthetic stand-ins for the exact upstream relations; no production payloads.
BEGIN;
CREATE SCHEMA investment_os_internal;
DO $roles$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        CREATE ROLE anon NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        CREATE ROLE authenticated NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
        CREATE ROLE service_role NOLOGIN;
    END IF;
END;
$roles$;
CREATE TABLE investment_os_internal.br_bronze_capture_v1 (
    capture_id uuid PRIMARY KEY,
    source_profile text NOT NULL,
    retrieved_at timestamptz NOT NULL,
    body_sha256 text NOT NULL
);
CREATE TABLE investment_os_internal.br_dol_history_silver_v1 (
    capture_id uuid REFERENCES investment_os_internal.br_bronze_capture_v1,
    observation_date date,
    observed_value integer,
    published_at timestamptz,
    indicator_code text DEFAULT 'DR_RAW_CLAIMS_MA4',
    scope text DEFAULT 'DOL_DATED_HISTORY_RESEARCH_ONLY',
    unit text DEFAULT 'PERSONS',
    point_in_time_certified boolean DEFAULT false,
    canonical_ingest_authorized boolean DEFAULT false,
    PRIMARY KEY (capture_id, observation_date)
);
INSERT INTO investment_os_internal.br_bronze_capture_v1 VALUES
    ('00000000-0000-0000-0000-000000000001', 'DOL_CLAIMS_HISTORY_PDF_V1',
     '2026-02-06T00:00:00Z', repeat('a',64)),
    ('00000000-0000-0000-0000-000000000002', 'DOL_CLAIMS_HISTORY_PDF_V1',
     '2026-02-13T00:00:00Z', repeat('b',64)),
    ('00000000-0000-0000-0000-000000000003', 'DOL_CLAIMS_HISTORY_PDF_V1',
     '2026-02-20T00:00:00Z', repeat('c',64));
INSERT INTO investment_os_internal.br_dol_history_silver_v1
    (capture_id, observation_date, observed_value, published_at)
VALUES
    ('00000000-0000-0000-0000-000000000001', '2026-01-03', 100000, '2026-02-05T13:30:00Z'),
    ('00000000-0000-0000-0000-000000000001', '2026-01-10', 100000, '2026-02-05T13:30:00Z'),
    ('00000000-0000-0000-0000-000000000001', '2026-01-24', 100000, '2026-02-05T13:30:00Z'),
    ('00000000-0000-0000-0000-000000000001', '2026-01-31', 125000, '2026-02-05T13:30:00Z'),
    ('00000000-0000-0000-0000-000000000002', '2026-01-03', 125000, '2026-02-12T13:30:00Z'),
    ('00000000-0000-0000-0000-000000000002', '2026-02-07', 150000, '2026-02-12T13:30:00Z'),
    ('00000000-0000-0000-0000-000000000003', '2026-01-03', 126000, '2026-02-12T13:30:00Z');
-- DOL_GOLD_ARTIFACT_INSERTION_POINT
DO $test$
BEGIN
    IF EXISTS (SELECT 1 FROM investment_os_internal.br_gold_dol_history_context_v1('2026-02-05T23:59:59Z'))
        OR EXISTS (SELECT 1 FROM investment_os_internal.br_gold_dol_history_context_v1(NULL))
        OR EXISTS (SELECT 1 FROM investment_os_internal.br_gold_dol_history_context_v1('infinity'))
    THEN RAISE EXCEPTION 'cutoff must fail closed'; END IF;
    IF (SELECT value FROM investment_os_internal.br_gold_dol_history_context_v1('2026-02-06T00:00:00Z')
        WHERE observation_date = '2026-01-31') IS DISTINCT FROM 25::numeric
    THEN RAISE EXCEPTION 'exact comparator parity'; END IF;
    IF (SELECT value FROM investment_os_internal.br_gold_dol_history_context_v1('2026-02-13T00:00:00Z')
        WHERE observation_date = '2026-01-31') IS DISTINCT FROM 0::numeric
    THEN RAISE EXCEPTION 'revision selection'; END IF;
    IF (SELECT lineage->'previous'->>'sha256'
        FROM investment_os_internal.br_gold_dol_history_context_v1('2026-02-13T00:00:00Z')
        WHERE observation_date = '2026-01-31') IS DISTINCT FROM repeat('b',64)
    THEN RAISE EXCEPTION 'revision lineage'; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM investment_os_internal.br_gold_dol_history_context_v1('2026-02-13T00:00:00Z')
        WHERE observation_date = '2026-01-24' AND value IS NULL
            AND status = 'NO_UNIQUE_EXACT_28_DAY_COMPARATOR'
    ) THEN RAISE EXCEPTION 'missing exact week'; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM investment_os_internal.br_gold_dol_history_context_v1('2026-02-20T00:00:00Z')
        WHERE observation_date = '2026-01-31' AND value IS NULL
            AND status = 'NO_UNIQUE_EXACT_28_DAY_COMPARATOR'
    ) THEN RAISE EXCEPTION 'ambiguous comparator must fail closed'; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM investment_os_internal.br_gold_dol_history_context_v1('2026-02-20T00:00:00Z')
        WHERE observation_date = '2026-01-03' AND value IS NULL
            AND status = 'AMBIGUOUS_CURRENT_EDITION'
    ) THEN RAISE EXCEPTION 'ambiguous current edition must be explicit'; END IF;
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.br_gold_dol_history_context_v1('2026-02-13T00:00:00Z')
        WHERE point_in_time_certified OR included_in_mss
    ) THEN RAISE EXCEPTION 'unauthorized canonical promotion'; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_proc p
        WHERE p.oid = 'investment_os_internal.br_gold_dol_history_context_v1(timestamptz)'::regprocedure
            AND NOT p.prosecdef AND p.provolatile = 's'
            AND p.proconfig = ARRAY['search_path=""']
    ) THEN RAISE EXCEPTION 'unexpected function security or volatility'; END IF;
    IF (
        SELECT jsonb_agg(to_jsonb(g) ORDER BY observation_date)
        FROM investment_os_internal.br_gold_dol_history_context_v1('2026-02-13T00:00:00Z') g
    ) IS DISTINCT FROM (
        SELECT jsonb_agg(to_jsonb(g) ORDER BY observation_date)
        FROM investment_os_internal.br_gold_dol_history_context_v1('2026-02-13T00:00:00Z') g
    ) THEN RAISE EXCEPTION 'nondeterministic replay'; END IF;
    IF EXISTS (
        SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) role_name
        WHERE has_function_privilege(role_name,
            'investment_os_internal.br_gold_dol_history_context_v1(timestamptz)', 'EXECUTE')
    ) THEN RAISE EXCEPTION 'unsafe function ACL'; END IF;
END;
$test$;
ROLLBACK;
