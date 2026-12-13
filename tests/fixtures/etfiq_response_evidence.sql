-- Synthetic response only; no provider content.
DO $test$
DECLARE
    body text := '<html>synthetic</html>';
    url text := 'https://etfiq.com/markets/sectors/';
    started timestamptz := '2024-01-13 07:00:00+00';
    finished timestamptz := '2024-01-13 07:00:01+00';
    result jsonb;
    scenario record;
    rejected boolean;
BEGIN
    result := investment_os_internal.br_bronze_etfiq_response_evidence_v1(
        url, 1, 200, started, finished, body);
    IF result->>'decoded_utf8_sha256' IS DISTINCT FROM
        encode(sha256(convert_to(body, 'UTF8')), 'hex')
        OR result->>'body_retained' IS DISTINCT FROM 'false'
        OR result->>'request_id' IS DISTINCT FROM '1'
        OR result->>'hash_basis' IS DISTINCT FROM 'DECODED_HTTP_TEXT_UTF8'
        OR result::text LIKE '%synthetic%'
    THEN RAISE EXCEPTION 'ETFIQ_EVIDENCE_TEST_HASH'; END IF;
    IF result IS DISTINCT FROM investment_os_internal.br_bronze_etfiq_response_evidence_v1(
        url, 1, 200, started, finished, body)
    THEN RAISE EXCEPTION 'ETFIQ_EVIDENCE_TEST_REPLAY'; END IF;
    FOR scenario IN SELECT * FROM (VALUES
        (url, 0::bigint, 200, started, finished, body),
        (url, 1::bigint, 503, started, finished, body),
        (url, 1::bigint, 200, finished, started, body),
        (url, 1::bigint, 200, started, finished, NULL::text),
        (url, 1::bigint, 200, started, finished, repeat('x', 3000001)),
        ('https://example.invalid', 1::bigint, 200, started, finished, body)
    ) AS cases(url, request_id, status, started, finished, body)
    LOOP
        rejected := false;
        BEGIN
            PERFORM investment_os_internal.br_bronze_etfiq_response_evidence_v1(
                scenario.url, scenario.request_id, scenario.status,
                scenario.started, scenario.finished, scenario.body);
        EXCEPTION WHEN raise_exception THEN
            rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'ETFIQ_EVIDENCE_TEST_INVALID_ACCEPTED'; END IF;
    END LOOP;
    IF has_function_privilege('anon',
        'investment_os_internal.br_bronze_etfiq_response_evidence_v1' ||
        '(text,bigint,integer,timestamptz,timestamptz,text)', 'EXECUTE')
       OR has_function_privilege('authenticated',
        'investment_os_internal.br_bronze_etfiq_response_evidence_v1' ||
        '(text,bigint,integer,timestamptz,timestamptz,text)', 'EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_EVIDENCE_TEST_ACL'; END IF;
END;
$test$;
