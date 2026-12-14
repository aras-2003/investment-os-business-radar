-- Synthetic reference only; not an admitted application process.
-- Run with ON_ERROR_STOP in an isolated TEST session. No provider I/O.
BEGIN;
SET LOCAL statement_timeout = '15s';
CREATE TEMP TABLE p03_response_fixture_init(dummy boolean);
CREATE FUNCTION pg_temp.p03_sec_response_evidence_reference(
    p_date date, p_url text, p_reserved_request bigint, p_response_request bigint,
    p_http_status integer, p_dispatched timestamptz, p_retrieved timestamptz,
    p_as_of timestamptz, p_content text, p_timed_out boolean, p_has_error boolean
)
RETURNS jsonb
LANGUAGE plpgsql IMMUTABLE SECURITY INVOKER SET search_path = ''
AS $function$
DECLARE
    expected_url text;
    dispatched_et timestamp;
BEGIN
    IF p_date IS NULL OR NOT isfinite(p_date)
        OR p_dispatched IS NULL OR NOT isfinite(p_dispatched)
        OR p_retrieved IS NULL OR NOT isfinite(p_retrieved)
        OR p_as_of IS NULL OR NOT isfinite(p_as_of) THEN
        RAISE EXCEPTION 'Invalid SEC evidence date or clock';
    END IF;
    dispatched_et := p_dispatched AT TIME ZONE 'America/New_York';
    expected_url := 'https://www.sec.gov/Archives/edgar/daily-index/'
        || extract(year FROM p_date)::int || '/QTR' || extract(quarter FROM p_date)::int
        || '/master.' || to_char(p_date,'YYYYMMDD') || '.idx';
    IF p_date NOT BETWEEN dispatched_et::date-7 AND dispatched_et::date-1
        OR extract(isodow FROM p_date)>5 OR dispatched_et::time<time '04:00'
        OR p_url IS DISTINCT FROM expected_url
        OR p_reserved_request IS NULL OR p_reserved_request<=0
        OR p_response_request IS DISTINCT FROM p_reserved_request
        OR p_http_status IS DISTINCT FROM 200
        OR p_timed_out IS DISTINCT FROM false OR p_has_error IS DISTINCT FROM false
        OR p_retrieved < p_dispatched OR p_retrieved > p_as_of
        OR p_content IS NULL OR octet_length(convert_to(p_content,'UTF8'))
            NOT BETWEEN 1000 AND 15000000 THEN
        RAISE EXCEPTION 'Invalid SEC response evidence';
    END IF;
    RETURN jsonb_build_object(
        'index_date',to_char(p_date,'YYYY-MM-DD'),'source_url',expected_url,
        'request_id',p_reserved_request,'http_status',p_http_status,
        'dispatched_at_utc',p_dispatched AT TIME ZONE 'UTC',
        'retrieved_at_utc',p_retrieved AT TIME ZONE 'UTC',
        'response_sha256',encode(sha256(convert_to(p_content,'UTF8')),'hex'),
        'response_hash_basis','DECODED_HTTP_TEXT_UTF8',
        'body_retained',false);
END;
$function$;
DO $test$
DECLARE
    d date := DATE '2026-12-11';
    url text := 'https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/master.20261211.idx';
    dispatched timestamptz := TIMESTAMPTZ '2026-12-14 09:00:00+00';
    retrieved timestamptz := dispatched+interval '2 seconds';
    cutoff timestamptz := dispatched+interval '3 seconds';
    body text := repeat('Synthetic index response.',100);
    actual jsonb;
    scenario int;
    rejected boolean;
BEGIN
    actual := pg_temp.p03_sec_response_evidence_reference(
        d,url,101,101,200,dispatched,retrieved,cutoff,body,false,false);
    IF actual->>'response_sha256' IS DISTINCT FROM encode(sha256(convert_to(body,'UTF8')),'hex')
        OR actual->>'response_hash_basis' <> 'DECODED_HTTP_TEXT_UTF8'
        OR actual->>'body_retained'<>'false' OR actual->>'request_id'<>'101'
        OR actual->>'index_date'<>'2026-12-11' THEN
        RAISE EXCEPTION 'Response evidence positive assertion failed';
    END IF;
    PERFORM set_config('TimeZone','Pacific/Auckland',true);
    PERFORM set_config('DateStyle','SQL, DMY',true);
    IF actual IS DISTINCT FROM pg_temp.p03_sec_response_evidence_reference(
        d,url,101,101,200,dispatched,retrieved,cutoff,body,false,false) THEN
        RAISE EXCEPTION 'Timezone or DateStyle changed evidence';
    END IF;
    IF actual->>'response_sha256' =
        pg_temp.p03_sec_response_evidence_reference(
            d,url,101,101,200,dispatched,retrieved,cutoff,body||'x',false,false)->>'response_sha256' THEN
        RAISE EXCEPTION 'Digest failed to distinguish changed content';
    END IF;
    FOR scenario IN 1..16 LOOP
        rejected := false;
        BEGIN
            PERFORM pg_temp.p03_sec_response_evidence_reference(
                CASE scenario WHEN 1 THEN d+3 WHEN 2 THEN d-7
                    WHEN 3 THEN d+1 ELSE d END,
                CASE scenario WHEN 4 THEN url||'?other=1' WHEN 5 THEN NULL ELSE url END,
                CASE WHEN scenario=6 THEN 0 ELSE 101 END,
                CASE WHEN scenario=7 THEN 102 ELSE 101 END,
                CASE WHEN scenario=8 THEN 403 ELSE 200 END,
                CASE WHEN scenario=9 THEN dispatched-interval '1 second' ELSE dispatched END,
                CASE WHEN scenario=10 THEN dispatched-interval '1 second'
                    WHEN scenario=11 THEN cutoff+interval '1 second' ELSE retrieved END,
                CASE WHEN scenario=12 THEN 'infinity'::timestamptz ELSE cutoff END,
                CASE WHEN scenario=13 THEN 'short' WHEN scenario=14 THEN NULL ELSE body END,
                CASE WHEN scenario=15 THEN true ELSE false END,
                CASE WHEN scenario=16 THEN true ELSE false END);
        EXCEPTION WHEN raise_exception THEN rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'Negative evidence scenario % accepted',scenario; END IF;
    END LOOP;
END;
$test$;
ROLLBACK;
SELECT 'PASS_P03_RESPONSE_EVIDENCE_REFERENCE' AS outcome,
    to_regclass('pg_temp.p03_response_fixture_init') IS NULL AS fixture_removed;
