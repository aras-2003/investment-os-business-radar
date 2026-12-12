-- Compare the exact BLS payload with the legacy expression at month ends.
DO $$
DECLARE
    cases bigint;
    mismatches bigint;
    signature regprocedure := 'investment_os_internal.br_bronze_bls_request_body_v1(date)'::regprocedure;
BEGIN
    WITH months AS (
        SELECT (d + interval '1 month - 1 day')::date AS pd
        FROM generate_series(timestamp '1999-01-01', timestamp '2031-12-01', interval '1 month') d
    ), measured AS (
        SELECT investment_os_internal.br_bronze_bls_request_body_v1(pd) AS actual,
            jsonb_build_object('seriesid',jsonb_build_array('LNS14000000','CES0000000001'),
                'startyear',extract(year from (pd-interval '3 months'))::int::text,
                'endyear',extract(year from pd)::int::text) AS legacy
        FROM months
    )
    SELECT count(*), count(*) FILTER (WHERE actual IS DISTINCT FROM legacy)
    INTO cases, mismatches FROM measured;
    IF cases <> 396 OR mismatches <> 0 THEN
        RAISE EXCEPTION 'BLS request parity mismatch: %, %', cases, mismatches;
    END IF;
    IF investment_os_internal.br_bronze_bls_request_body_v1(date '2027-01-31')
        IS DISTINCT FROM '{"seriesid":["LNS14000000","CES0000000001"],"startyear":"2026","endyear":"2027"}'::jsonb
        OR investment_os_internal.br_bronze_bls_request_body_v1(date '2027-04-30')
        IS DISTINCT FROM '{"seriesid":["LNS14000000","CES0000000001"],"startyear":"2027","endyear":"2027"}'::jsonb
        OR investment_os_internal.br_bronze_bls_request_body_v1(NULL) IS NOT NULL THEN
        RAISE EXCEPTION 'BLS year boundary or null mismatch';
    END IF;
    IF has_function_privilege('anon',signature::oid,'EXECUTE')
        OR has_function_privilege('authenticated',signature::oid,'EXECUTE')
        OR has_function_privilege('service_role',signature::oid,'EXECUTE')
        OR NOT EXISTS (SELECT 1 FROM pg_proc WHERE oid=signature::oid
            AND provolatile='i' AND NOT prosecdef AND proisstrict) THEN
        RAISE EXCEPTION 'BLS request function ACL or contract mismatch';
    END IF;
    RAISE NOTICE 'PASS: 396 BLS month-end payloads, zero mismatches; year boundaries, null and ACL';
END
$$;
