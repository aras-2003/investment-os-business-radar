-- Independent procedural oracle for the original dispatch branch.
-- All combinations are synthetic. No network, provider payload or production state.

DO $$
DECLARE
    r record;
    expected text;
    actual text;
    cases integer := 0;
BEGIN
    FOR r IN
        SELECT approved, smoke, smoke_exists, attempted, attempts, due_exists
        FROM unnest(ARRAY[FALSE, TRUE]) AS a(approved)
        CROSS JOIN unnest(ARRAY[FALSE, TRUE]) AS b(smoke)
        CROSS JOIN unnest(ARRAY[FALSE, TRUE]) AS c(smoke_exists)
        CROSS JOIN unnest(ARRAY[FALSE, TRUE]) AS d(attempted)
        CROSS JOIN unnest(ARRAY[0, 1, 2, 3]::bigint[]) AS e(attempts)
        CROSS JOIN unnest(ARRAY[FALSE, TRUE]) AS f(due_exists)
    LOOP
        IF NOT r.approved THEN
            expected := 'BLOCKED_SOURCE_APPROVAL';
        ELSIF r.smoke AND NOT r.smoke_exists THEN
            expected := 'REQUEST_SMOKE';
        ELSIF r.attempted THEN
            expected := 'SLOT_ALREADY_ATTEMPTED';
        ELSIF r.attempts >= 2 THEN
            expected := 'DAILY_REQUEST_CAP';
        ELSIF NOT r.due_exists THEN
            expected := 'NOT_DUE';
        ELSE
            expected := 'REQUEST_DUE';
        END IF;
        actual := investment_os_internal.br_bronze_nbp_dispatch_status_v1(
            r.approved, r.smoke, r.smoke_exists, r.attempted, r.attempts, r.due_exists
        );
        IF actual IS DISTINCT FROM expected THEN
            RAISE EXCEPTION 'Dispatch parity mismatch at case %', cases;
        END IF;
        cases := cases + 1;
    END LOOP;
    IF cases <> 128 THEN
        RAISE EXCEPTION 'Unexpected parity coverage: %', cases;
    END IF;
    RAISE NOTICE 'PASS: NBP dispatch parity: % cases, 0 mismatches', cases;
END
$$;

DO $$
DECLARE
    signature regprocedure := 'investment_os_internal.br_bronze_nbp_dispatch_status_v1(
        boolean,boolean,boolean,boolean,bigint,boolean
    )'::regprocedure;
BEGIN
    IF investment_os_internal.br_bronze_nbp_dispatch_status_v1(
        TRUE, FALSE, FALSE, FALSE, -1, TRUE
    ) IS DISTINCT FROM 'INVALID_INPUT' THEN
        RAISE EXCEPTION 'Negative attempt count was accepted';
    END IF;
    IF EXISTS (
        SELECT 1
        FROM (
            VALUES
                (NULL, FALSE, FALSE, FALSE, 0::bigint, TRUE),
                (TRUE, NULL, FALSE, FALSE, 0::bigint, TRUE),
                (TRUE, FALSE, NULL, FALSE, 0::bigint, TRUE),
                (TRUE, FALSE, FALSE, NULL, 0::bigint, TRUE),
                (TRUE, FALSE, FALSE, FALSE, NULL::bigint, TRUE),
                (TRUE, FALSE, FALSE, FALSE, 0::bigint, NULL)
        ) AS bad(a, b, c, d, e, f)
        WHERE investment_os_internal.br_bronze_nbp_dispatch_status_v1(a, b, c, d, e, f)
            IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'Missing input was accepted';
    END IF;
    IF has_function_privilege('anon', signature::oid, 'EXECUTE')
        OR has_function_privilege('authenticated', signature::oid, 'EXECUTE')
        OR has_function_privilege('service_role', signature::oid, 'EXECUTE') THEN
        RAISE EXCEPTION 'Unexpected API role EXECUTE privilege';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_proc
        WHERE oid = signature::oid AND provolatile = 'i' AND NOT prosecdef AND proisstrict
    ) THEN
        RAISE EXCEPTION 'Unexpected function contract';
    END IF;
    RAISE NOTICE 'PASS: negative count, 6 missing inputs, immutable strict invoker, ACL';
END
$$;

SELECT
    'PASS' AS status,
    128 AS parity_cases,
    0 AS mismatches,
    7 AS invalid_input_cases,
    md5(pg_get_functiondef(
        'investment_os_internal.br_bronze_nbp_dispatch_status_v1(
            boolean,boolean,boolean,boolean,bigint,boolean
        )'::regprocedure
    )) AS definition_hash;
