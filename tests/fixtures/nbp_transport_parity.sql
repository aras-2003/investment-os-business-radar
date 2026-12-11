-- Synthetic combinations of the actual legacy NBP transport predicate.
-- No provider data, network requests or persisted financial observations.

DO $$
DECLARE
    total_cases bigint;
    mismatches bigint;
BEGIN
    WITH cases AS (
        SELECT
            h.received AS html_received,
            a.received AS api_received,
            e.elapsed,
            h.status_code AS html_status,
            a.status_code AS api_status,
            h.timed_out AS html_timeout,
            a.timed_out AS api_timeout,
            h.has_error AS html_error,
            a.has_error AS api_error
        FROM (
            SELECT received, status_code, timed_out, has_error
            FROM unnest(ARRAY[FALSE, TRUE]) AS r(received)
            CROSS JOIN unnest(ARRAY[NULL, 200, 429, 500]::integer[]) AS s(status_code)
            CROSS JOIN unnest(ARRAY[NULL, FALSE, TRUE]::boolean[]) AS t(timed_out)
            CROSS JOIN unnest(ARRAY[FALSE, TRUE]) AS x(has_error)
        ) AS h
        CROSS JOIN (
            SELECT received, status_code, timed_out, has_error
            FROM unnest(ARRAY[FALSE, TRUE]) AS r(received)
            CROSS JOIN unnest(ARRAY[NULL, 200, 429, 500]::integer[]) AS s(status_code)
            CROSS JOIN unnest(ARRAY[NULL, FALSE, TRUE]::boolean[]) AS t(timed_out)
            CROSS JOIN unnest(ARRAY[FALSE, TRUE]) AS x(has_error)
        ) AS a
        CROSS JOIN unnest(ARRAY[0, 599.999, 600, 601]::numeric[]) AS e(elapsed)
    ),
    compared AS (
        SELECT
            CASE
                WHEN (NOT html_received OR NOT api_received) AND elapsed < 600
                    THEN 'PENDING_HTTP'
                WHEN html_status IS DISTINCT FROM 200
                    OR api_status IS DISTINCT FROM 200
                    OR coalesce(html_timeout, FALSE)
                    OR coalesce(api_timeout, FALSE)
                    OR html_error
                    OR api_error
                    THEN 'SOURCE_UNAVAILABLE'
                ELSE 'READY'
            END AS expected,
            investment_os_internal.br_bronze_nbp_transport_status_v1(
                html_received, api_received, elapsed, html_status, api_status,
                html_timeout, api_timeout, html_error, api_error
            ) AS actual
        FROM cases
    )
    SELECT COUNT(*), COUNT(*) FILTER (WHERE actual IS DISTINCT FROM expected)
    INTO total_cases, mismatches
    FROM compared;

    IF total_cases <> 9216 OR mismatches <> 0 THEN
        RAISE EXCEPTION 'Transport parity failure: % cases, % mismatches', total_cases, mismatches;
    END IF;
    RAISE NOTICE 'PASS: NBP legacy transport parity: % cases, % mismatches', total_cases, mismatches;
END
$$;

DO $$
DECLARE
    signature regprocedure := 'investment_os_internal.br_bronze_nbp_transport_status_v1(
        boolean,boolean,numeric,integer,integer,boolean,boolean,boolean,boolean
    )'::regprocedure;
BEGIN
    IF has_function_privilege('anon', signature::oid, 'EXECUTE')
        OR has_function_privilege('authenticated', signature::oid, 'EXECUTE')
        OR has_function_privilege('service_role', signature::oid, 'EXECUTE') THEN
        RAISE EXCEPTION 'Unexpected API role EXECUTE privilege';
    END IF;
    IF NOT EXISTS (
        SELECT 1
        FROM pg_proc
        WHERE oid = signature::oid
            AND provolatile = 'i'
            AND NOT prosecdef
    ) THEN
        RAISE EXCEPTION 'Unexpected volatility or security mode';
    END IF;
    RAISE NOTICE 'PASS: NBP function IMMUTABLE, INVOKER and API role EXECUTE denied';
END
$$;

SELECT
    'PASS' AS status,
    9216 AS parity_cases,
    0 AS mismatches,
    md5(pg_get_functiondef(
        'investment_os_internal.br_bronze_nbp_transport_status_v1(
            boolean,boolean,numeric,integer,integer,boolean,boolean,boolean,boolean
        )'::regprocedure
    )) AS definition_hash;
