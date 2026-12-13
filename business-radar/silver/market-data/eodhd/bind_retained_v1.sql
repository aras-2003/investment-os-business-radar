-- Historical migration only. No prices copied or legacy receipt timestamps changed.
CREATE FUNCTION investment_os_internal.br_silver_eodhd_bind_retained_v1(
    p_request_id bigint,
    p_capture_id uuid,
    p_as_of timestamptz
)
RETURNS integer
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    b record;
    v record;
    raw_code text;
    adj_code text;
    inserted integer;
    matched integer;
BEGIN
    IF p_request_id IS NULL OR p_capture_id IS NULL OR p_as_of IS NULL
        OR p_as_of > statement_timestamp() THEN
        RAISE EXCEPTION 'EODHD_BIND_INPUT';
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('br_eodhd_retained:' || p_request_id::text, 0));
    SELECT h.symbol,h.payload_sha256,h.retrieved_at,h.captured_rows,c.recorded_at
    INTO STRICT b
    FROM investment_os_internal.eodhd_bonus_backfill_v1 h
    JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=p_capture_id
    WHERE h.request_id=p_request_id AND h.provider_status=200
        AND h.payload_text IS NOT NULL AND h.payload_sha256=c.body_sha256
        AND c.body=convert_to(h.payload_text,'UTF8')
        AND encode(sha256(c.body),'hex')=c.body_sha256
        AND c.source_profile='EODHD_RETAINED_EOD_V1'
        AND c.source_url='https://eodhd.com/api/eod/' || h.symbol || '?from=' || h.from_date::text
            || '&to=' || h.to_date::text || '&period=d&fmt=json'
        AND c.media_type='application/json' AND c.parser_version='1.0.0'
        AND c.retrieved_at=h.retrieved_at AND c.recorded_at>=c.retrieved_at
        AND c.recorded_at<=clock_timestamp();
    SELECT f.instrument_id,f.raw_revision,f.adjusted_revision,f.raw_sha256,f.adjusted_sha256,
        f.available_at,count(*) AS n,count(DISTINCT f.session_date) AS dates
    INTO STRICT v
    FROM investment_os_internal.br_silver_eodhd_retained_pair_reader_v1(p_as_of,ARRAY[b.symbol]) f
    WHERE f.request_id=p_request_id AND f.body_sha256=b.payload_sha256 AND f.retrieved_at=b.retrieved_at
    GROUP BY f.instrument_id,f.raw_revision,f.adjusted_revision,f.raw_sha256,f.adjusted_sha256,f.available_at;
    IF v.n NOT BETWEEN 200 AND 260 OR v.n<>v.dates OR v.n<>b.captured_rows THEN
        RAISE EXCEPTION 'EODHD_BIND_INCOMPLETE';
    END IF;
    IF b.symbol LIKE '%.LSE' THEN
        raw_code := 'DR_SCOPE_ETF_DAILY_CLOSE_RAW';
        adj_code := 'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED';
    ELSIF b.symbol LIKE '%.WAR' THEN
        raw_code := 'DR_SCOPE_PL_PRICE_CLOSE_RAW';
        adj_code := 'DR_SCOPE_PL_PRICE_CLOSE_ADJ';
    ELSE
        RAISE EXCEPTION 'EODHD_BIND_SCOPE';
    END IF;
    INSERT INTO investment_os_internal.br_eodhd_retained_lineage_v1(
        instrument_id,provider_symbol,indicator_code,revision_number,request_id,capture_id,
        body_sha256,receipt_sha256,original_available_at
    )
    VALUES
        (v.instrument_id,b.symbol,raw_code,v.raw_revision,p_request_id,p_capture_id,
            b.payload_sha256,v.raw_sha256,v.available_at),
        (v.instrument_id,b.symbol,adj_code,v.adjusted_revision,p_request_id,p_capture_id,
            b.payload_sha256,v.adjusted_sha256,v.available_at)
    ON CONFLICT DO NOTHING;
    GET DIAGNOSTICS inserted = ROW_COUNT;
    SELECT count(*) INTO matched FROM investment_os_internal.br_eodhd_retained_lineage_v1 l
    WHERE l.instrument_id=v.instrument_id AND l.provider_symbol=b.symbol AND l.request_id=p_request_id
        AND l.capture_id=p_capture_id AND l.body_sha256=b.payload_sha256
        AND l.original_available_at=v.available_at AND l.bound_at>=b.recorded_at
        AND ((l.indicator_code=raw_code AND l.revision_number=v.raw_revision AND l.receipt_sha256=v.raw_sha256)
            OR (l.indicator_code=adj_code AND l.revision_number=v.adjusted_revision
                AND l.receipt_sha256=v.adjusted_sha256));
    IF matched<>2 OR inserted NOT IN (0,2) THEN
        RAISE EXCEPTION 'EODHD_BIND_CONFLICT';
    END IF;
    RETURN inserted;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_eodhd_bind_retained_v1(bigint,uuid,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
