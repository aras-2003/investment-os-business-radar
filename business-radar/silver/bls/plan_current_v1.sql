-- Plan exact bound BLS observations without canonical writes.
CREATE FUNCTION investment_os_internal.br_silver_bls_plan_current_v1(p_execution uuid,p_capture uuid)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    e investment_os_internal.br_control_execution_v1%ROWTYPE;
    b investment_os_internal.br_bronze_capture_v1%ROWTYPE;
    ready jsonb;
    rows jsonb;
    x jsonb;
    prior public.market_observations%ROWTYPE;
    release_ready timestamptz;
    action text;
    rev integer;
    prev_id bigint;
    plan jsonb:='[]';
BEGIN
    ready:=investment_os_internal.br_control_read_bls_single_v1(p_execution);
    IF ready->>'status' IS DISTINCT FROM 'READY' THEN RAISE EXCEPTION 'BLS_PLAN_EXECUTION'; END IF;
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1 WHERE execution_id=p_execution;
    SELECT * INTO STRICT b FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=p_capture;
    IF b.source_profile IS DISTINCT FROM 'BLS_EMP_CURRENT_V1'
       OR b.source_url IS DISTINCT FROM 'https://api.bls.gov/publicAPI/v1/timeseries/data/'
       OR b.media_type IS DISTINCT FROM 'application/json' OR b.parser_version IS DISTINCT FROM '1.0.0'
       OR b.body_sha256 IS DISTINCT FROM ready->>'api_sha256'
       OR b.body_sha256 IS DISTINCT FROM encode(sha256(b.body),'hex')
       OR b.retrieved_at NOT BETWEEN e.requested_at AND (ready->>'observed_at')::timestamptz
    THEN RAISE EXCEPTION 'BLS_PLAN_CAPTURE'; END IF;
    rows:=investment_os_internal.br_bronze_bls_parse_current_v1(convert_from(b.body,'UTF8'),e.expected_period);
    IF jsonb_array_length(rows) IS DISTINCT FROM 7
       OR (SELECT count(DISTINCT (x->>'code',x->>'date')) FROM jsonb_array_elements(rows) x)<>7
       OR EXISTS (SELECT 1 FROM jsonb_array_elements(rows) x
           LEFT JOIN public.market_indicators i ON i.indicator_code=x->>'code'
           WHERE i.indicator_code IS NULL OR i.unit IS DISTINCT FROM x->>'unit'
              OR i.source_series_code IS DISTINCT FROM x->>'series')
    THEN RAISE EXCEPTION 'BLS_PLAN_SHAPE'; END IF;
    FOR x IN SELECT value FROM jsonb_array_elements(rows) LOOP
        SELECT ready_after INTO STRICT release_ready FROM public.decision_radar_source_occurrences
        WHERE occurrence_id=ANY(e.occurrence_ids) AND indicator_code=x->>'code';
        SELECT * INTO prior FROM public.market_observations o
        WHERE o.indicator_code=x->>'code' AND o.observation_date=(x->>'date')::date
          AND o.source_provider='BLS Employment Situation HTML'
        ORDER BY o.revision_number DESC LIMIT 1;
        action:='INSERT_FIRST'; rev:=1; prev_id:=NULL;
        IF FOUND THEN
            prev_id:=prior.observation_id;
            IF prior.quality_status IS DISTINCT FROM 'VERIFIED'
               OR prior.source_series_code IS DISTINCT FROM x->>'series'
               OR prior.published_at IS NULL OR prior.published_at>b.retrieved_at
               OR prior.retrieved_at>b.retrieved_at
               OR public.decision_radar_global_input_valid_v1(prev_id,b.retrieved_at) IS DISTINCT FROM true
            THEN RAISE EXCEPTION 'BLS_PLAN_PRIOR'; END IF;
            IF prior.observed_value=(x->>'value')::numeric THEN
                action:='MATCH_EXISTING'; rev:=prior.revision_number;
            ELSE
                IF prior.published_at>=release_ready OR prior.metadata->>'release_reference'=e.release_reference
                   OR prior.revision_number=2147483647 THEN RAISE EXCEPTION 'BLS_PLAN_REVISION'; END IF;
                action:='INSERT_REVISION'; rev:=prior.revision_number+1;
            END IF;
        END IF;
        plan:=plan||jsonb_build_array(x||jsonb_build_object('action',action,'revision_number',rev,
            'previous_observation_id',prev_id));
    END LOOP;
    RETURN jsonb_build_object('execution_id',e.execution_id,'capture_id',b.capture_id,
        'capture_sha256',b.body_sha256,'retrieved_at',b.retrieved_at,'release_reference',e.release_reference,
        'expected_period',e.expected_period,'occurrence_ids',e.occurrence_ids,'append_plan',plan);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_bls_plan_current_v1(uuid,uuid)
    FROM PUBLIC, anon, authenticated, service_role;
