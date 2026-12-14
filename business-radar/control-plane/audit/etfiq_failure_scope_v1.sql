-- Source-local TEST candidate: terminal failure disposition, no receipt writes.
-- Trusted finalizer owns execution transition and the authorization snapshot.
CREATE FUNCTION investment_os_internal.br_etfiq_failure_scope_v1(
    p_execution_id uuid, p_as_of timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql STABLE SECURITY INVOKER SET search_path=''
SET DateStyle='ISO, YMD' SET TimeZone='UTC'
AS $function$
DECLARE
    e record;
    l record;
    u text;
    result jsonb;
BEGIN
    IF p_as_of IS NULL OR NOT isfinite(p_as_of) THEN RAISE EXCEPTION 'ETFIQ_FAILURE_CUTOFF'; END IF;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id AND transport_kind='DIRECT_ETFIQ_PAGE'
        AND state='FAILED' AND reason IN ('RESPONSE_EXPIRED','RESPONSE_INVALID','ADAPTER_REJECTED')
        AND finished_at<=p_as_of AND finished_at>=requested_at;
    IF EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_retrieval_event_v1
            WHERE execution_id=p_execution_id)
        OR jsonb_typeof(e.etfiq_scope) IS DISTINCT FROM 'array'
        OR jsonb_array_length(e.etfiq_scope) NOT BETWEEN 1 AND 512
    THEN RAISE EXCEPTION 'ETFIQ_FAILURE_EXECUTION'; END IF;
    SELECT * INTO STRICT l FROM radar_runtime.etfiq_fetch_log
    WHERE run_key=e.etfiq_dispatch_key AND mode='DUE' AND status='REQUESTED'
        AND slot_at=e.slot_at AND dispatched_at=e.requested_at
        AND due_ids=original_due_ids;
    SELECT j->>'url' INTO STRICT u FROM jsonb_array_elements(l.requests) j
    WHERE (j->>'request_id')::bigint=e.request_id;
    IF u IS DISTINCT FROM (CASE e.process_id
        WHEN 'B.ETFIQ.SECTOR.001' THEN 'https://etfiq.com/markets/sectors/'
        WHEN 'B.ETFIQ.VOO.001' THEN 'https://etfiq.com/markets/'
        WHEN 'B.ETFIQ.RSP_IVV.001' THEN 'https://etfiq.com/funds/rsp/technical/'
        WHEN 'B.ETFIQ.SPY.001' THEN 'https://etfiq.com/funds/spy/technical/' END)
        OR u IS NULL OR (SELECT count(DISTINCT s->>'occurrence_id') FROM jsonb_array_elements(e.etfiq_scope) s)
            <>jsonb_array_length(e.etfiq_scope)
        OR EXISTS(SELECT 1 FROM jsonb_array_elements(e.etfiq_scope) s
            LEFT JOIN public.decision_radar_source_occurrences o ON o.occurrence_id=(s->>'occurrence_id')::bigint
            WHERE o.occurrence_id IS NULL OR NOT o.occurrence_id=ANY(l.original_due_ids)
                OR o.indicator_code IS DISTINCT FROM s->>'indicator_code'
                OR o.source_date IS DISTINCT FROM (s->>'source_date')::date
                OR o.source_group IS DISTINCT FROM 'ETFIQ_COMPUTED'
                OR o.source_provider IS DISTINCT FROM 'ETFIQ computed metrics'
                OR o.scope_kind IS DISTINCT FROM 'GLOBAL'
                OR o.expected_dates IS DISTINCT FROM ARRAY[o.source_date]
                OR o.expected_release_reference IS DISTINCT FROM 'ETFIQ '||o.source_date::text
                OR greatest(o.registered_at,o.ready_after,o.first_slot)>e.requested_at)
    THEN RAISE EXCEPTION 'ETFIQ_FAILURE_SCOPE'; END IF;
    WITH scope AS (
        SELECT o.occurrence_id,o.indicator_code,o.source_date,
            CASE WHEN i.is_enabled IS NOT TRUE OR c.automation_status IS DISTINCT FROM 'APPROVED'
                OR c.access_cost_pln IS DISTINCT FROM 0::numeric OR c.source_url IS DISTINCT FROM u
                THEN 'AUTHORIZATION_UNAVAILABLE'
                WHEN q.status IN ('DUE','RETRY_DUE') AND q.next_check_at<=p_as_of THEN 'ELIGIBLE'
                ELSE 'NOT_CURRENTLY_DUE' END AS eligibility
        FROM jsonb_array_elements(e.etfiq_scope) s
        JOIN public.decision_radar_source_occurrences o ON o.occurrence_id=(s->>'occurrence_id')::bigint
        LEFT JOIN public.market_indicators i USING(indicator_code)
        LEFT JOIN public.market_source_candidates c ON c.indicator_code=o.indicator_code AND
            c.provider=o.source_provider
        LEFT JOIN public.decision_radar_occurrence_queue_v1(p_as_of) q USING(occurrence_id)
    ), selected AS (
        SELECT DISTINCT ON (indicator_code) occurrence_id FROM scope
        WHERE eligibility='ELIGIBLE' ORDER BY indicator_code,source_date DESC,occurrence_id
    )
    SELECT jsonb_agg(jsonb_build_object('occurrence_id',s.occurrence_id,
        'indicator_code',s.indicator_code,'source_date',s.source_date,
        'disposition',CASE WHEN x.occurrence_id IS NOT NULL THEN 'SELECTED_FAILURE'
            WHEN s.eligibility='ELIGIBLE' THEN 'DEFERRED_OTHER_VINTAGE' ELSE s.eligibility END,
        'reason',CASE WHEN x.occurrence_id IS NOT NULL THEN
            CASE WHEN e.reason='ADAPTER_REJECTED' THEN 'INVALID_SCHEMA' ELSE 'SOURCE_UNAVAILABLE' END END
    ) ORDER BY s.occurrence_id) INTO result FROM scope s LEFT JOIN selected x USING(occurrence_id);
    IF jsonb_array_length(result) IS DISTINCT FROM jsonb_array_length(e.etfiq_scope)
    THEN RAISE EXCEPTION 'ETFIQ_FAILURE_SCOPE_COUNT'; END IF;
    RETURN result;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_etfiq_failure_scope_v1(uuid,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
