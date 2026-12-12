-- Test completed, pending, invalid and failed transport evidence with synthetic bodies.
DO $$
DECLARE
    r record;
    measured record;
    expected boolean;
    actual boolean;
    cases integer := 0;
    accepted integer := 0;
    t constant timestamptz := '2026-01-02T08:00:00+01:00';
BEGIN
    FOR r IN
        SELECT state, html_id, api_id, finished, html_status, api_status, html_body, api_body
        FROM unnest(ARRAY['READY','SOURCE_UNAVAILABLE','PENDING_HTTP','INVALID',NULL]::text[]) state
        CROSS JOIN (
            VALUES (1::bigint,2::bigint),(1,1),(0,2),(NULL,2),(1,NULL)
        ) ids(html_id,api_id)
        CROSS JOIN unnest(ARRAY[t,t+interval '1 second',t-interval '1 second',NULL]) finished
        CROSS JOIN unnest(ARRAY[200,500,NULL]::integer[]) html_status
        CROSS JOIN unnest(ARRAY[200,500,NULL]::integer[]) api_status
        CROSS JOIN unnest(ARRAY['','abc',NULL]::text[]) html_body
        CROSS JOIN unnest(ARRAY['','different',NULL]::text[]) api_body
    LOOP
        expected := FALSE;
        IF r.html_id = 1 AND r.api_id = 2 AND r.finished >= t THEN
            IF r.state = 'SOURCE_UNAVAILABLE' THEN
                expected := TRUE;
            ELSIF r.state = 'READY' AND r.html_status = 200 AND r.api_status = 200 THEN
                expected := TRUE;
            END IF;
        END IF;
        SELECT * INTO measured
        FROM investment_os_internal.br_bronze_nbp_capture_evidence_v1(
            r.state,r.html_id,r.api_id,t,r.finished,r.html_status,r.api_status,r.html_body,r.api_body
        );
        actual := FOUND;
        IF actual IS DISTINCT FROM expected THEN
            RAISE EXCEPTION 'Capture admission mismatch at case %', cases;
        END IF;
        IF actual THEN
            accepted := accepted + 1;
            IF ROW(measured.transport_status,measured.html_request_id,measured.api_request_id,
                   measured.dispatched_at,measured.finished_at,measured.html_status,measured.api_status,
                   measured.html_hash,measured.api_hash)
                IS DISTINCT FROM ROW(r.state,r.html_id,r.api_id,t,r.finished,r.html_status,r.api_status,
                                     md5(r.html_body),md5(r.api_body)) THEN
                RAISE EXCEPTION 'Capture evidence mismatch at case %', cases;
            END IF;
        END IF;
        cases := cases + 1;
    END LOOP;
    IF cases <> 8100 OR accepted <> 180 THEN
        RAISE EXCEPTION 'Unexpected coverage: % cases / % accepted', cases, accepted;
    END IF;
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.br_bronze_nbp_capture_evidence_v1(
            'READY',1,2,NULL,t,200,200,'abc','different'
        )
    ) THEN
        RAISE EXCEPTION 'Missing dispatch timestamp accepted';
    END IF;
    RAISE NOTICE 'PASS: capture evidence % cases, % completed pairs, zero mismatches', cases,accepted;
END
$$;

-- Compose the previously admitted classifier and fingerprint with the new evidence boundary.
DO $$
DECLARE
    t constant timestamptz := '2026-01-02T08:00:00+01:00';
    status text;
    measured record;
BEGIN
    status := investment_os_internal.br_bronze_nbp_transport_status_v1(
        TRUE,FALSE,599,200,NULL,FALSE,NULL,FALSE,FALSE
    );
    IF status IS DISTINCT FROM 'PENDING_HTTP' OR EXISTS (
        SELECT 1 FROM investment_os_internal.br_bronze_nbp_capture_evidence_v1(
            status,1,2,t,t+interval '599 seconds',200,NULL,'abc',NULL
        )
    ) THEN
        RAISE EXCEPTION 'Pending transport must not emit completed capture';
    END IF;

    status := investment_os_internal.br_bronze_nbp_transport_status_v1(
        TRUE,FALSE,600,200,NULL,FALSE,NULL,FALSE,FALSE
    );
    SELECT * INTO STRICT measured
    FROM investment_os_internal.br_bronze_nbp_capture_evidence_v1(
        status,1,2,t,t+interval '600 seconds',200,NULL,'abc',NULL
    );
    IF measured.transport_status IS DISTINCT FROM 'SOURCE_UNAVAILABLE'
        OR measured.html_hash IS DISTINCT FROM md5('abc') OR measured.api_hash IS NOT NULL THEN
        RAISE EXCEPTION 'Timed-out capture evidence mismatch';
    END IF;

    status := investment_os_internal.br_bronze_nbp_transport_status_v1(
        TRUE,TRUE,5,200,200,FALSE,FALSE,FALSE,FALSE
    );
    SELECT * INTO STRICT measured
    FROM investment_os_internal.br_bronze_nbp_capture_evidence_v1(
        status,1,2,t,t+interval '5 seconds',200,200,'abc','different'
    );
    IF measured.transport_status IS DISTINCT FROM 'READY'
        OR measured.html_hash IS DISTINCT FROM md5('abc')
        OR measured.api_hash IS DISTINCT FROM md5('different') THEN
        RAISE EXCEPTION 'Ready capture evidence mismatch';
    END IF;
    RAISE NOTICE 'PASS: composed transport and capture chain, pending, timeout and ready';
END
$$;

DO $$
DECLARE
    signature regprocedure := 'investment_os_internal.br_bronze_nbp_capture_evidence_v1(
        text,bigint,bigint,timestamptz,timestamptz,integer,integer,text,text
    )'::regprocedure;
BEGIN
    IF has_function_privilege('anon',signature::oid,'EXECUTE')
        OR has_function_privilege('authenticated',signature::oid,'EXECUTE')
        OR has_function_privilege('service_role',signature::oid,'EXECUTE')
        OR NOT EXISTS (
            SELECT 1 FROM pg_proc WHERE oid=signature::oid AND provolatile='i' AND NOT prosecdef
        ) THEN
        RAISE EXCEPTION 'Capture evidence ACL or contract mismatch';
    END IF;
END
$$;

SELECT 'PASS' AS status, 8100 AS cases, 180 AS accepted, 0 AS mismatches,
    md5(pg_get_functiondef(
        'investment_os_internal.br_bronze_nbp_capture_evidence_v1(
            text,bigint,bigint,timestamptz,timestamptz,integer,integer,text,text
        )'::regprocedure
    )) AS definition_hash;
