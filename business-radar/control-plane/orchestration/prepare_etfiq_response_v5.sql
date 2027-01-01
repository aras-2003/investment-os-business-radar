-- Non-admitted source-specific transport adapter for trusted finalizer.
-- No caller-supplied response, parsed rows, retrieval time or dispatch scope.
CREATE OR REPLACE FUNCTION investment_os_internal.br_bronze_etfiq_prepare_response_v1(
    p_run_key text,
    p_request_id bigint
)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
SET DateStyle = 'ISO, YMD'
SET TimeZone = 'UTC'
AS $function$
DECLARE
    l record;
    response record;
    req jsonb;
    page_kind text;
    url text;
    stamp timestamptz;
    price_date date;
    flow_date date;
    rows jsonb := '[]'::jsonb;
    flow_rows jsonb;
    targets jsonb;
    evidence jsonb;
    envelope jsonb;
    errors jsonb := '{}'::jsonb;
BEGIN
    IF p_run_key IS NULL OR p_run_key !~ '^AUTO-ETFIQ-[0-9]{8}-[0-9]{4}$'
        OR p_request_id IS NULL OR p_request_id<=0
    THEN RAISE EXCEPTION 'ETFIQ_TRANSPORT_INPUT'; END IF;
    SELECT * INTO STRICT l FROM radar_runtime.etfiq_fetch_log
    WHERE run_key=p_run_key AND mode='DUE' AND status='REQUESTED' FOR UPDATE;
    stamp:=clock_timestamp();
    req:=investment_os_internal.br_etfiq_validate_request_manifest_v1(
        l.dispatched_at,l.slot_at,stamp,l.requests,l.due_ids,l.original_due_ids,p_request_id);
    page_kind:=req->>'kind'; url:=req->>'url';
    IF stamp>=l.dispatched_at+interval '9 minutes' THEN
        RETURN jsonb_build_object('status','RESPONSE_EXPIRED','request_id',p_request_id);
    END IF;
    BEGIN
        SELECT * INTO STRICT response FROM net._http_response WHERE id=p_request_id;
    EXCEPTION WHEN no_data_found THEN
        RETURN jsonb_build_object('status',(ARRAY['PENDING','RESPONSE_EXPIRED'])
            [1+(clock_timestamp()>=l.dispatched_at+interval '4 minutes')::int],'request_id',p_request_id);
    END;
    stamp:=clock_timestamp();
    IF stamp>=l.dispatched_at+interval '9 minutes' THEN
        RETURN jsonb_build_object('status','RESPONSE_EXPIRED','request_id',p_request_id);
    END IF;
    IF response.status_code IS DISTINCT FROM 200 OR response.timed_out IS TRUE
        OR response.error_msg IS NOT NULL OR response.created IS NULL OR response.created>stamp
        OR response.created<l.dispatched_at-interval '60 seconds'
        OR coalesce(char_length(response.content),0) NOT BETWEEN 10000 AND 3000000
    THEN RETURN jsonb_build_object('status','RESPONSE_INVALID','request_id',p_request_id); END IF;

    SELECT coalesce(jsonb_agg(jsonb_build_object(
        'occurrence_id',o.occurrence_id,'indicator_code',o.indicator_code,'source_date',o.source_date,
        'source_group',o.source_group,'source_provider',o.source_provider,'expected_dates',o.expected_dates,
        'status',q.status,'next_check_at',q.next_check_at) ORDER BY o.occurrence_id),'[]'::jsonb)
    INTO targets
    FROM public.decision_radar_source_occurrences o
    JOIN public.decision_radar_occurrence_queue_v1(stamp) q USING(occurrence_id)
    JOIN public.market_indicators i ON i.indicator_code=o.indicator_code
    JOIN public.market_source_candidates c ON c.indicator_code=o.indicator_code AND c.provider=o.source_provider
    WHERE o.occurrence_id=ANY(l.due_ids)
        AND o.source_group='ETFIQ_COMPUTED' AND o.source_provider='ETFIQ computed metrics'
        AND o.expected_dates=ARRAY[o.source_date] AND o.expected_release_reference='ETFIQ '||o.source_date::text
        AND o.scope_kind='GLOBAL' AND greatest(o.registered_at,o.ready_after,o.first_slot)<=l.dispatched_at
        AND q.status IN ('DUE','RETRY_DUE') AND q.next_check_at<=stamp
        AND i.is_enabled AND c.automation_status='APPROVED' AND c.access_cost_pln=0 AND c.source_url=url;
    IF jsonb_array_length(targets)=0 THEN
        RETURN jsonb_build_object('status',(ARRAY['NO_ELIGIBLE_TARGETS','RESPONSE_EXPIRED'])
            [1+(clock_timestamp()>=l.dispatched_at+interval '4 minutes')::int],'request_id',p_request_id);
    END IF;

    BEGIN
        price_date:=(SELECT min(m[1])::date
            FROM regexp_matches(response.content,(ARRAY['"dateModified":"([0-9]{4}-[0-9]{2}-[0-9]{2})"',
                'data-markets-asof="([0-9]{4}-[0-9]{2}-[0-9]{2})"'])
                [1+(page_kind IN ('SECTOR','VOO'))::int],'g') m
            HAVING count(DISTINCT m[1])=1);
        IF price_date IS NULL OR price_date>(stamp AT TIME ZONE 'America/New_York')::date
            OR price_date<(stamp AT TIME ZONE 'America/New_York')::date-10
        THEN RAISE EXCEPTION 'ETFIQ_PRICE_DATE'; END IF;
        rows:=radar_runtime.parse_etfiq_returns_v1(page_kind,response.content,price_date);
        PERFORM investment_os_internal.br_silver_etfiq_project_v1(rows,(stamp AT TIME ZONE 'America/New_York')::date);
    EXCEPTION WHEN data_exception OR raise_exception THEN
        rows:='[]'::jsonb;
        errors:=jsonb_build_object('PRICE',(ARRAY['INVALID_SCHEMA','STALE_VINTAGE'])
            [1+coalesce((price_date<(stamp AT TIME ZONE 'America/New_York')::date-10)::int,0)]);
    END;
    IF page_kind='SECTOR' THEN
        BEGIN
            flow_date:=(SELECT min(m[1])::date
                FROM regexp_matches(response.content,'data-flows-asof-date="([0-9]{4}-[0-9]{2}-[0-9]{2})"','g') m
                HAVING count(DISTINCT m[1])=1);
            IF flow_date IS NULL OR flow_date>(stamp AT TIME ZONE 'America/New_York')::date
                OR flow_date<(stamp AT TIME ZONE 'America/New_York')::date-10
            THEN RAISE EXCEPTION 'ETFIQ_FLOW_DATE'; END IF;
            flow_rows:=radar_runtime.parse_etfiq_flows_v1(response.content,flow_date);
            PERFORM investment_os_internal.br_silver_etfiq_project_v1(
                flow_rows,(stamp AT TIME ZONE 'America/New_York')::date);
            rows:=rows||flow_rows;
        EXCEPTION WHEN data_exception OR raise_exception THEN
            errors:=errors||jsonb_build_object('FLOW',(ARRAY['INVALID_SCHEMA','STALE_VINTAGE'])
                [1+coalesce((flow_date<(stamp AT TIME ZONE 'America/New_York')::date-10)::int,0)]);
        END;
    END IF;
    IF jsonb_array_length(rows)=0 THEN
        RETURN jsonb_build_object('status','ADAPTER_REJECTED','request_id',p_request_id,'errors',errors);
    END IF;
    evidence:=investment_os_internal.br_bronze_etfiq_response_evidence_v1(
        url,p_request_id,response.status_code,l.dispatched_at,stamp,response.content);
    envelope:=investment_os_internal.br_bronze_etfiq_computed_capture_v1(
        url,evidence->>'decoded_utf8_sha256',rows);
    PERFORM investment_os_internal.br_silver_etfiq_project_v1(
        envelope->'rows',(stamp AT TIME ZONE 'America/New_York')::date);
    RETURN jsonb_build_object('status','PREPARED','run_key',p_run_key,'request_id',p_request_id,
        'retrieved_at',stamp,'evidence',evidence,'envelope',envelope,'targets',targets,'errors',errors);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_etfiq_prepare_response_v1(text,bigint)
    FROM PUBLIC, anon, authenticated, service_role;
