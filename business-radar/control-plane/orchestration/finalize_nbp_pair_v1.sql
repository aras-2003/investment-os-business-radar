-- Non-activating success-path candidate. Requires the reviewed disjoint receipt trigger.
CREATE FUNCTION investment_os_internal.br_control_finalize_nbp_pair_v1(p_execution_id uuid)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    ready jsonb;
    e investment_os_internal.br_control_execution_v1%ROWTYPE;
    a text;
    h text;
    captured jsonb;
    f record;
    q record;
    provider_name text;
    source_url text;
    api_url text;
    key_name text;
    obs_id bigint;
    receipt uuid;
    usd_receipt uuid;
    receipt_at timestamptz;
    bound_notes jsonb;
BEGIN
    ready:=investment_os_internal.br_control_read_nbp_pair_v1(p_execution_id);
    IF ready->>'status' IS DISTINCT FROM 'READY' THEN RETURN ready; END IF;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE execution_id=p_execution_id;
    LOCK TABLE public.market_indicators,public.market_source_candidates,
        public.market_observations IN SHARE ROW EXCLUSIVE MODE;
    SELECT * INTO STRICT q FROM public.decision_radar_occurrence_queue_v1(clock_timestamp())
    WHERE occurrence_id=e.occurrence_id AND status IN ('DUE','RETRY_DUE');
    -- Never replace existing facts or pretend a historical row is an observed daily release.
    IF EXISTS (SELECT 1 FROM public.market_observations
        WHERE observation_date=e.expected_date
          AND indicator_code IN ('DR_RAW_NBP_USDPLN_MID','DR_RAW_NBP_EURPLN_MID',
              'DR_RAW_NBP_GBPPLN_MID','DR_RAW_NBP_CHFPLN_MID','DR_RAW_NBP_JPYPLN_MID','DR_RAW_NBP_CNYPLN_MID'))
    THEN RAISE EXCEPTION 'NBP_PAIR_EXISTING_FACT'; END IF;
    SELECT content INTO STRICT a FROM net._http_response WHERE id=e.request_id;
    SELECT content INTO STRICT h FROM net._http_response WHERE id=e.secondary_request_id;
    captured:=investment_os_internal.br_bronze_nbp_capture_daily_pair_v1(
        e.expected_date,a,h,(ready->>'observed_at')::timestamptz);
    IF captured->>'api_sha256' IS DISTINCT FROM ready->>'api_sha256'
       OR captured->>'html_sha256' IS DISTINCT FROM ready->>'html_sha256'
       OR (q.expected_release_reference IS NOT NULL
           AND q.expected_release_reference IS DISTINCT FROM captured->>'table_number')
    THEN RAISE EXCEPTION 'NBP_PAIR_CAPTURE_BINDING'; END IF;
    api_url:='https://api.nbp.pl/api/exchangerates/tables/a/'||e.expected_date||'/'
        ||e.expected_date||'/?format=json';
    key_name:='AUTO-NBP-PAIR-'||e.execution_id;
    -- The registered USD occurrence is resolved last, after all five sibling facts.
    FOR f IN SELECT * FROM jsonb_to_recordset(captured->'facts')
        AS x(indicator_code text,value numeric,unit text)
        ORDER BY (indicator_code='DR_RAW_NBP_USDPLN_MID'),indicator_code
    LOOP
        provider_name:=CASE WHEN f.indicator_code='DR_RAW_NBP_USDPLN_MID'
            THEN 'NBP official Table A HTML manual' ELSE 'NBP official Table A API + HTML daily' END;
        source_url:=CASE WHEN f.indicator_code='DR_RAW_NBP_USDPLN_MID'
            THEN 'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/' ELSE api_url END;
        IF NOT EXISTS (SELECT 1 FROM public.market_indicators i
            JOIN public.market_source_candidates c USING(indicator_code)
            WHERE i.indicator_code=f.indicator_code AND i.unit=f.unit AND i.is_enabled
              AND c.provider=provider_name AND c.automation_status='APPROVED' AND c.access_cost_pln=0)
        THEN RAISE EXCEPTION 'NBP_PAIR_SOURCE_NOT_APPROVED'; END IF;
        INSERT INTO public.market_observations (
            indicator_code,observation_date,observed_value,source_provider,source_url,
            source_series_code,published_at,retrieved_at,revision_number,quality_status,quality_notes,metadata
        ) VALUES (
            f.indicator_code,e.expected_date,f.value,provider_name,source_url,
            'TABLE_A_'||substring(f.indicator_code FROM 12 FOR 3)||'_MID',
            NULL,greatest((captured->>'api_at')::timestamptz,(captured->>'html_at')::timestamptz),
            1,'VERIFIED','Exact Table A pair; publication time unknown',
            jsonb_build_object('unit',f.unit,'release_reference',captured->>'table_number',
                'source_attribution','Narodowy Bank Polski https://www.nbp.pl',
                'secondary_crosscheck',api_url,'capture_method','automated_nbp_table_a_pair_v2',
                'capture_time_basis','FIRST_DATABASE_OBSERVATION','point_in_time_certified',false,
                'pair_execution_id',e.execution_id,
                'api_capture_id',captured->>'api_id','api_sha256',captured->>'api_sha256',
                'html_capture_id',captured->>'html_id','html_sha256',captured->>'html_sha256')
        ) RETURNING observation_id INTO obs_id;
        INSERT INTO public.decision_radar_ingestion_receipts (
            run_key,indicator_code,source_provider,source_url,observation_ids,scoped_fact_ids,status,notes
        ) VALUES (key_name,f.indicator_code,provider_name,source_url,ARRAY[obs_id],
            '{}'::bigint[],'SAVED_VERIFIED',jsonb_build_object(
                'release_reference',captured->>'table_number','api_capture_id',captured->>'api_id',
                'html_capture_id',captured->>'html_id'))
        RETURNING receipt_id,recorded_at,notes INTO receipt,receipt_at,bound_notes;
        IF bound_notes->>'provenance_kind' IS DISTINCT FROM 'AUTOMATED_WORKER_BOUND'
           OR bound_notes#>>'{worker_evidence,execution_id}' IS DISTINCT FROM e.execution_id::text
           OR NOT public.decision_radar_global_input_valid_v1(obs_id,receipt_at)
        THEN RAISE EXCEPTION 'NBP_PAIR_RECEIPT_NOT_BOUND'; END IF;
        IF f.indicator_code='DR_RAW_NBP_USDPLN_MID' THEN usd_receipt:=receipt; END IF;
    END LOOP;
    IF usd_receipt IS NULL OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts
        WHERE run_key=key_name AND status='SAVED_VERIFIED')<>6
       OR NOT EXISTS (SELECT 1 FROM public.decision_radar_occurrence_queue_v1(clock_timestamp())
           WHERE occurrence_id=e.occurrence_id AND status='RESOLVED')
    THEN RAISE EXCEPTION 'NBP_PAIR_NOT_RESOLVED'; END IF;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=usd_receipt
    WHERE execution_id=e.execution_id AND state='REQUESTED';
    IF NOT FOUND THEN RAISE EXCEPTION 'NBP_PAIR_EXECUTION_CHANGED'; END IF;
    RETURN jsonb_build_object('status','SUCCEEDED','result_ref',usd_receipt,'observations',6,'receipts',6);
EXCEPTION WHEN raise_exception OR data_exception OR unique_violation OR check_violation OR no_data_found THEN
    -- All body/fact/receipt/state writes in this invocation roll back together.
    -- Terminal failure receipt and retry accounting are not yet admitted.
    RETURN jsonb_build_object('status','ADAPTER_REJECTED');
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_finalize_nbp_pair_v1(uuid)
    FROM PUBLIC, anon, authenticated, service_role;
