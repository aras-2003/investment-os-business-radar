-- Plan exact bound BLS observations without canonical writes.
CREATE FUNCTION investment_os_internal.br_silver_bls_plan_current_v1(
    p_capture uuid,p_period date,p_release_reference text,p_occurrence_ids bigint[],p_as_of timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    b investment_os_internal.br_bronze_capture_v1%ROWTYPE;
    rows jsonb;
    x jsonb;
    prior public.market_observations%ROWTYPE;
    release_ready timestamptz;
    action text;
    rev integer;
    prev_id bigint;
    plan jsonb:='[]';
BEGIN
    SELECT * INTO STRICT b FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=p_capture;
    IF b.source_profile IS DISTINCT FROM 'BLS_EMP_CURRENT_V1'
       OR b.source_url IS DISTINCT FROM 'https://api.bls.gov/publicAPI/v1/timeseries/data/'
       OR b.media_type IS DISTINCT FROM 'application/json' OR b.parser_version IS DISTINCT FROM '1.0.0'
       OR b.body_sha256 IS DISTINCT FROM encode(sha256(b.body),'hex')
       OR p_as_of IS NULL OR b.retrieved_at>p_as_of OR p_period IS NULL OR p_release_reference IS NULL
       OR cardinality(p_occurrence_ids) IS DISTINCT FROM 3
       OR (SELECT count(*) FROM public.decision_radar_source_occurrences o
           WHERE o.occurrence_id=ANY(p_occurrence_ids) AND o.source_group='BLS_EMP'
             AND o.expected_dates=ARRAY[p_period] AND o.expected_release_reference=p_release_reference
             AND o.source_provider='BLS Employment Situation HTML')<>3
    THEN RAISE EXCEPTION 'BLS_PLAN_CAPTURE'; END IF;
    rows:=investment_os_internal.br_bronze_bls_parse_current_v1(convert_from(b.body,'UTF8'),p_period);
    IF jsonb_array_length(rows) IS DISTINCT FROM 7
       OR (SELECT count(DISTINCT (j->>'code',j->>'date')) FROM jsonb_array_elements(rows) j)<>7
       OR EXISTS (SELECT 1 FROM jsonb_array_elements(rows) j
           LEFT JOIN public.market_indicators i ON i.indicator_code=j->>'code'
           WHERE i.indicator_code IS NULL OR i.unit IS DISTINCT FROM j->>'unit'
              OR i.source_series_code IS DISTINCT FROM j->>'series')
    THEN RAISE EXCEPTION 'BLS_PLAN_SHAPE'; END IF;
    FOR x IN SELECT value FROM jsonb_array_elements(rows) LOOP
        SELECT ready_after INTO STRICT release_ready FROM public.decision_radar_source_occurrences
        WHERE occurrence_id=ANY(p_occurrence_ids) AND indicator_code=x->>'code';
        SELECT * INTO prior FROM public.market_observations o
        WHERE o.indicator_code=x->>'code' AND o.observation_date=(x->>'date')::date
          AND o.source_provider='BLS Employment Situation HTML'
        ORDER BY o.revision_number DESC LIMIT 1;
        action:='INSERT_FIRST'; rev:=1; prev_id:=prior.observation_id;
        IF prev_id IS NOT NULL AND (
            prior.quality_status IS DISTINCT FROM 'VERIFIED'
            OR prior.source_series_code IS DISTINCT FROM x->>'series'
            OR prior.published_at IS NULL OR prior.published_at>b.retrieved_at
            OR prior.retrieved_at>b.retrieved_at
            OR public.decision_radar_global_input_valid_v1(prev_id,b.retrieved_at) IS DISTINCT FROM true
        ) THEN RAISE EXCEPTION 'BLS_PLAN_PRIOR'; END IF;
        IF prev_id IS NOT NULL AND prior.observed_value IS DISTINCT FROM (x->>'value')::numeric
           AND (prior.published_at>=release_ready OR prior.metadata->>'release_reference'=p_release_reference
                OR prior.revision_number=2147483647)
        THEN RAISE EXCEPTION 'BLS_PLAN_REVISION'; END IF;
        IF prev_id IS NOT NULL THEN
            action:=CASE WHEN prior.observed_value=(x->>'value')::numeric
                THEN 'MATCH_EXISTING' ELSE 'INSERT_REVISION' END;
            rev:=prior.revision_number+CASE WHEN action='INSERT_REVISION' THEN 1 ELSE 0 END;
        END IF;
        plan:=plan||jsonb_build_array(x||jsonb_build_object('action',action,'revision_number',rev,
            'previous_observation_id',prev_id));
    END LOOP;
    RETURN jsonb_build_object('capture_id',b.capture_id,
        'capture_sha256',b.body_sha256,'retrieved_at',b.retrieved_at,'release_reference',p_release_reference,
        'expected_period',p_period,'occurrence_ids',p_occurrence_ids,'append_plan',plan);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_bls_plan_current_v1(
    uuid,date,text,bigint[],timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
