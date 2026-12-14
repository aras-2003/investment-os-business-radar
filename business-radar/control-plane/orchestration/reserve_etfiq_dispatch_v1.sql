-- Non-admitted dispatch reservation. Install only with the replacement finalizer.
CREATE FUNCTION investment_os_internal.br_control_reserve_etfiq_dispatch_v1()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    pages jsonb;
    n int;
    reserved int;
BEGIN
    IF NEW.mode<>'DUE' THEN RETURN NEW; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended('radar_runtime.etfiq_tick_v1',0));
    IF NEW.status IS DISTINCT FROM 'REQUESTED' OR NEW.original_due_ids IS NOT NULL
        OR NEW.slot_at IS NULL OR NEW.dispatched_at IS NULL
        OR NOT isfinite(NEW.slot_at) OR NOT isfinite(NEW.dispatched_at)
        OR NEW.slot_at>NEW.dispatched_at OR NEW.dispatched_at>clock_timestamp()
        OR (NEW.slot_at AT TIME ZONE 'Europe/Warsaw')::date<>
            (NEW.dispatched_at AT TIME ZONE 'Europe/Warsaw')::date
        OR NEW.run_key IS DISTINCT FROM
            'AUTO-ETFIQ-'||to_char(NEW.slot_at AT TIME ZONE 'Europe/Warsaw','YYYYMMDD-HH24MI')
        OR coalesce(cardinality(NEW.due_ids),0) NOT BETWEEN 1 AND 512
        OR array_ndims(NEW.due_ids) IS DISTINCT FROM 1 OR array_lower(NEW.due_ids,1) IS DISTINCT FROM 1
        OR EXISTS(SELECT 1 FROM unnest(NEW.due_ids) id WHERE id IS NULL OR id<=0)
        OR (SELECT count(DISTINCT id) FROM unnest(NEW.due_ids) id)<>cardinality(NEW.due_ids)
        OR jsonb_typeof(NEW.requests) IS DISTINCT FROM 'array'
    THEN RAISE EXCEPTION 'ETFIQ_DISPATCH_SCOPE'; END IF;
    IF jsonb_array_length(NEW.requests) NOT BETWEEN 1 AND 4
        OR EXISTS(SELECT 1 FROM radar_runtime.etfiq_fetch_log l WHERE l.mode='DUE'
            AND (l.dispatched_at AT TIME ZONE 'Europe/Warsaw')::date=
                (NEW.dispatched_at AT TIME ZONE 'Europe/Warsaw')::date)
    THEN RAISE EXCEPTION 'ETFIQ_DISPATCH_CAP'; END IF;
    IF EXISTS(SELECT 1 FROM jsonb_array_elements(NEW.requests) j
        WHERE jsonb_typeof(j) IS DISTINCT FROM 'object'
            OR j IS DISTINCT FROM jsonb_build_object('kind',j->'kind','url',j->'url','request_id',j->'request_id')
            OR jsonb_typeof(j->'request_id') IS DISTINCT FROM 'number'
            OR coalesce(j->>'request_id','') !~ '^[1-9][0-9]{0,18}$'
            OR (j->>'request_id')::numeric>=9223372036854775807
            OR j->>'kind' IS NULL OR j->>'kind' NOT IN ('SECTOR','VOO','RSP','SPY')
            OR j->>'url' IS DISTINCT FROM (CASE j->>'kind'
                WHEN 'SECTOR' THEN 'https://etfiq.com/markets/sectors/'
                WHEN 'VOO' THEN 'https://etfiq.com/markets/'
                WHEN 'RSP' THEN 'https://etfiq.com/funds/rsp/technical/'
                WHEN 'SPY' THEN 'https://etfiq.com/funds/spy/technical/' END))
        OR (SELECT count(DISTINCT j->>'kind') FROM jsonb_array_elements(NEW.requests) j)
            <>jsonb_array_length(NEW.requests)
        OR (SELECT count(DISTINCT j->>'request_id') FROM jsonb_array_elements(NEW.requests) j)
            <>jsonb_array_length(NEW.requests)
    THEN RAISE EXCEPTION 'ETFIQ_DISPATCH_REQUESTS'; END IF;
    -- The existing tick selects due_ids; recheck every original id against current authority.
    WITH eligible AS (
        SELECT o.occurrence_id,o.indicator_code,o.source_date,c.source_url
        FROM public.decision_radar_source_occurrences o
        JOIN public.decision_radar_occurrence_queue_v1(NEW.dispatched_at) q USING(occurrence_id)
        JOIN public.market_indicators i ON i.indicator_code=o.indicator_code
        JOIN public.market_source_candidates c ON c.indicator_code=o.indicator_code AND c.provider=o.source_provider
        WHERE o.occurrence_id=ANY(NEW.due_ids)
            AND o.source_group='ETFIQ_COMPUTED' AND o.source_provider='ETFIQ computed metrics'
            AND o.expected_dates=ARRAY[o.source_date] AND o.expected_release_reference='ETFIQ '||o.source_date::text
            AND o.scope_kind='GLOBAL' AND greatest(o.registered_at,o.ready_after,o.first_slot)<=NEW.dispatched_at
            AND q.status IN ('DUE','RETRY_DUE') AND q.next_check_at<=NEW.dispatched_at
            AND i.is_enabled AND c.automation_status='APPROVED' AND c.access_cost_pln=0
    ), grouped AS (
        SELECT j->>'kind' kind,(j->>'request_id')::bigint request_id,
            jsonb_agg(jsonb_build_object('occurrence_id',e.occurrence_id,
                'indicator_code',e.indicator_code,'source_date',e.source_date) ORDER BY e.occurrence_id) scope
        FROM eligible e JOIN jsonb_array_elements(NEW.requests) j ON e.source_url=j->>'url'
        GROUP BY 1,2
    )
    SELECT coalesce(jsonb_agg(to_jsonb(g) ORDER BY g.kind),'[]'::jsonb),
        coalesce(sum(jsonb_array_length(g.scope)),0)::int INTO pages,n FROM grouped g;
    IF n<>cardinality(NEW.due_ids) OR jsonb_array_length(pages)<>jsonb_array_length(NEW.requests)
    THEN RAISE EXCEPTION 'ETFIQ_DISPATCH_INCOMPLETE'; END IF;
    INSERT INTO investment_os_internal.br_control_execution_v1(
        process_id,slot_at,request_id,requested_at,expires_at,transport_kind,response_role,
        etfiq_dispatch_key,etfiq_scope)
    SELECT CASE j->>'kind' WHEN 'SECTOR' THEN 'B.ETFIQ.SECTOR.001'
        WHEN 'VOO' THEN 'B.ETFIQ.VOO.001' WHEN 'RSP' THEN 'B.ETFIQ.RSP_IVV.001'
        WHEN 'SPY' THEN 'B.ETFIQ.SPY.001' END,
        NEW.slot_at,(j->>'request_id')::bigint,NEW.dispatched_at,NEW.dispatched_at+interval '10 minutes',
        'DIRECT_ETFIQ_PAGE','PAGE',NEW.run_key,j->'scope'
    FROM jsonb_array_elements(pages) j;
    GET DIAGNOSTICS reserved=ROW_COUNT;
    IF reserved<>jsonb_array_length(NEW.requests)
    THEN RAISE EXCEPTION 'ETFIQ_DISPATCH_RESERVATION'; END IF;
    NEW.original_due_ids:=NEW.due_ids;
    RETURN NEW;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_reserve_etfiq_dispatch_v1()
    FROM PUBLIC, anon, authenticated, service_role;
CREATE TRIGGER br_control_reserve_etfiq_dispatch_v1
BEFORE INSERT ON radar_runtime.etfiq_fetch_log
FOR EACH ROW EXECUTE FUNCTION investment_os_internal.br_control_reserve_etfiq_dispatch_v1();
