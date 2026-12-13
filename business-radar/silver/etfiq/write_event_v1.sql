-- Non-admitted bounded writer candidate. Caller is the trusted page finalizer.
-- Requires a source-scoped receipt binder; legacy group_payload trigger is not bypassed.
CREATE FUNCTION investment_os_internal.br_silver_etfiq_write_event_v1(
    p_execution_id uuid,
    p_targets jsonb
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
    bound jsonb;
    stamp timestamptz;
    event_at timestamptz;
    run_id text := 'AUTO-ETFIQ-PAGE-'||p_execution_id;
    v_provider constant text := 'ETFIQ computed metrics';
    n integer;
    prior integer;
    written integer := 0;
    saved integer;
    matched integer;
    failed integer;
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended('decision_radar_ingest_qualified_global_v1:'||v_provider,0));
    PERFORM 1 FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'ETFIQ_WRITE_EXECUTION'; END IF;
    LOCK TABLE public.market_indicators,public.market_source_candidates,
        public.market_observations IN SHARE ROW EXCLUSIVE MODE;
    LOCK TABLE public.decision_radar_source_occurrences IN SHARE MODE;
    stamp:=clock_timestamp();
    SELECT retrieved_at INTO STRICT event_at FROM investment_os_internal.br_bronze_retrieval_event_v1
    WHERE execution_id=p_execution_id;
    bound:=investment_os_internal.br_silver_etfiq_bind_event_v1(p_execution_id,stamp,p_targets);
    n:=jsonb_array_length(bound);
    IF n NOT BETWEEN 1 AND 55 THEN RAISE EXCEPTION 'ETFIQ_WRITE_SCOPE'; END IF;
    SELECT count(*) INTO prior FROM public.decision_radar_ingestion_receipts
    WHERE run_key=run_id AND source_provider=v_provider;
    IF prior NOT IN (0,n) THEN RAISE EXCEPTION 'ETFIQ_WRITE_PARTIAL_REPLAY'; END IF;

    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(bound) j
        WHERE NOT EXISTS (
            SELECT 1 FROM public.decision_radar_source_occurrences o
            JOIN public.market_indicators i USING(indicator_code)
            JOIN public.market_source_candidates c ON c.indicator_code=o.indicator_code
                AND c.provider=o.source_provider
            WHERE o.occurrence_id=(j->>'occurrence_id')::bigint
                AND o.indicator_code=j->>'indicator_code' AND o.source_provider=v_provider
                AND o.source_group='ETFIQ_COMPUTED' AND o.scope_kind='GLOBAL'
                AND o.source_date=(j->>'expected_date')::date AND o.expected_dates=ARRAY[o.source_date]
                AND o.expected_release_reference='ETFIQ '||o.source_date::text
                AND greatest(o.registered_at,o.ready_after,o.first_slot)<=event_at
                AND i.is_enabled AND c.automation_status='APPROVED' AND c.access_cost_pln=0
                AND c.source_url=j#>>'{lineage,source_url}'
                AND (prior>0 OR EXISTS (
                    SELECT 1 FROM public.decision_radar_occurrence_queue_v1(stamp) q
                    WHERE q.occurrence_id=o.occurrence_id AND q.status IN ('DUE','RETRY_DUE')
                        AND q.next_check_at<=stamp
                ))
        )
    ) THEN RAISE EXCEPTION 'ETFIQ_WRITE_AUTHORITY'; END IF;

    IF prior=0 THEN
        IF NOT EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1
            WHERE execution_id=p_execution_id AND state='REQUESTED' AND expires_at>=stamp)
        THEN RAISE EXCEPTION 'ETFIQ_WRITE_TERMINAL'; END IF;
        IF EXISTS (
            SELECT 1 FROM jsonb_array_elements(bound) j
            JOIN LATERAL (
                SELECT o.* FROM public.market_observations o WHERE o.indicator_code=j->>'indicator_code'
                    AND o.observation_date=(j->>'expected_date')::date AND o.source_provider=v_provider
                ORDER BY revision_number DESC LIMIT 1
            ) o ON j->>'status'='EXACT_VINTAGE'
            WHERE NOT investment_os_internal.br_silver_etfiq_fact_matches_v1(
                to_jsonb(o),j->'projection',event_at)
                OR public.decision_radar_global_input_valid_v1(o.observation_id,event_at) IS DISTINCT FROM true
        ) THEN RAISE EXCEPTION 'ETFIQ_WRITE_EXISTING_CONFLICT'; END IF;

        WITH planned AS (
            SELECT j,j->'projection' p FROM jsonb_array_elements(bound) t(j)
        ), new_facts AS (
            INSERT INTO public.market_observations(indicator_code,observation_date,observed_value,
                source_provider,source_url,source_series_code,published_at,retrieved_at,revision_number,
                quality_status,quality_notes,metadata)
            SELECT p->>'indicator_code',(p->>'observation_date')::date,(p->>'observed_value')::numeric,
                v_provider,p->>'source_url',p->>'source_series_code',NULL,event_at,1,'VERIFIED',
                'Automated exact dated ETFIQ computed metric; event-bound source evidence',
                (p->'metadata')||jsonb_build_object('capture_batch',run_id,'capture_method',
                    CASE WHEN p->>'indicator_code' LIKE '%FLOW%' THEN 'automated_etfiq_flow_display_v1'
                    ELSE 'automated_etfiq_display_metric_v1' END)
            FROM planned WHERE j->>'status'='EXACT_VINTAGE' AND NOT EXISTS (
                SELECT 1 FROM public.market_observations o WHERE o.indicator_code=p->>'indicator_code'
                    AND o.observation_date=(p->>'observation_date')::date AND o.source_provider=v_provider
            )
            RETURNING observation_id,indicator_code
        ), receipts AS (
            INSERT INTO public.decision_radar_ingestion_receipts(run_key,indicator_code,source_provider,
                source_url,observation_ids,scoped_fact_ids,status,notes)
            SELECT run_id,j->>'indicator_code',v_provider,j#>>'{lineage,source_url}',
                CASE WHEN f.observation_id IS NOT NULL THEN ARRAY[f.observation_id] ELSE '{}'::bigint[] END,
                '{}'::bigint[],CASE WHEN j->>'status'<>'EXACT_VINTAGE' THEN 'FAILED'
                    WHEN f.observation_id IS NOT NULL THEN 'SAVED_VERIFIED' ELSE 'NO_NEW_DATA' END,
                investment_os_internal.br_silver_etfiq_receipt_notes_v1(
                    p_execution_id,j,CASE WHEN f.observation_id IS NULL THEN old.observation_id END)
            FROM planned LEFT JOIN new_facts f ON f.indicator_code=j->>'indicator_code'
            LEFT JOIN LATERAL (
                SELECT observation_id FROM public.market_observations o
                WHERE o.indicator_code=j->>'indicator_code' AND o.source_provider=v_provider
                    AND o.observation_date=(j->>'expected_date')::date
                ORDER BY revision_number DESC LIMIT 1
            ) old ON j->>'status'='EXACT_VINTAGE'
            RETURNING status
        )
        SELECT count(*) FILTER(WHERE status='SAVED_VERIFIED') INTO written FROM receipts;
    END IF;
    PERFORM investment_os_internal.br_silver_etfiq_verify_receipts_v1(p_execution_id,bound,event_at,clock_timestamp());
    SELECT count(*) FILTER(WHERE status='SAVED_VERIFIED'),count(*) FILTER(WHERE status='NO_NEW_DATA'),
        count(*) FILTER(WHERE status='FAILED') INTO saved,matched,failed
    FROM public.decision_radar_ingestion_receipts WHERE run_key=run_id AND source_provider=v_provider;
    RETURN jsonb_build_object('status',CASE WHEN prior=0 THEN 'RECORDED' ELSE 'ALREADY_RECORDED' END,
        'inserted',written,'receipts',n,'saved',saved,'no_new',matched,'failed',failed);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_etfiq_write_event_v1(uuid,jsonb)
    FROM PUBLIC, anon, authenticated, service_role;
