-- Select the complete currently authorized BLS employment release; no writes or network.
CREATE FUNCTION investment_os_internal.br_control_select_bls_scope_v1(
    p_as_of timestamptz, p_registered_by timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    rd date;
    ids bigint[];
    periods date[];
    refs text[];
    authorized integer;
    due integer;
BEGIN
    IF p_as_of IS NULL OR p_registered_by IS NULL OR p_registered_by>p_as_of THEN
        RETURN jsonb_build_object('status','BLOCKED_OCCURRENCE');
    END IF;
    SELECT max(source_date) INTO rd FROM public.decision_radar_source_occurrences
    WHERE source_group='BLS_EMP' AND ready_after<=p_as_of;
    IF rd IS NULL THEN RETURN jsonb_build_object('status','NO_DUE_OCCURRENCE'); END IF;
    SELECT count(*) INTO due FROM public.decision_radar_occurrence_queue_v1(p_as_of) q
    WHERE q.source_group='BLS_EMP' AND q.source_date=rd
      AND q.status IN ('DUE','RETRY_DUE') AND q.next_check_at<=p_as_of;
    IF due=0 THEN RETURN jsonb_build_object('status','NO_DUE_OCCURRENCE'); END IF;
    IF (p_as_of AT TIME ZONE 'America/New_York')::date-rd NOT BETWEEN 0 AND 7
       OR due<>3 THEN RETURN jsonb_build_object('status','BLOCKED_OCCURRENCE'); END IF;
    SELECT array_agg(o.occurrence_id ORDER BY o.occurrence_id),
        array_agg(DISTINCT o.expected_dates[1]),array_agg(DISTINCT o.expected_release_reference),
        count(*) FILTER (WHERE
            o.indicator_code IN ('DR_RAW_PAYROLL_LEVEL','DR_RAW_PAYROLL_CHANGE','DR_RAW_UNEMP_RATE')
            AND o.source_provider='BLS Employment Situation HTML'
            AND cardinality(o.expected_dates)=1 AND o.expected_dates[1] IS NOT NULL
            AND o.expected_release_reference IS NOT NULL
            AND o.scope_kind='GLOBAL' AND o.timing_basis='OFFICIAL_SCHEDULE'
            AND greatest(o.ready_after,o.first_slot,o.registered_at)<=p_registered_by
            AND i.is_enabled AND c.automation_status='APPROVED' AND c.access_cost_pln=0
            AND c.restriction_note LIKE '%BLS_API_V1_AUTO_20261205%')
    INTO ids,periods,refs,authorized
    FROM public.decision_radar_source_occurrences o
    JOIN public.market_indicators i USING(indicator_code)
    JOIN public.market_source_candidates c
        ON c.indicator_code=o.indicator_code AND c.provider=o.source_provider
    WHERE o.source_group='BLS_EMP' AND o.source_date=rd;
    IF cardinality(ids) IS DISTINCT FROM 3 OR authorized<>3
       OR cardinality(periods) IS DISTINCT FROM 1 OR cardinality(refs) IS DISTINCT FROM 1
       OR periods[1] IS NULL OR periods[1]>=rd OR refs[1] IS NULL
       OR periods[1]<>(date_trunc('month',periods[1])+interval '1 month'-interval '1 day')::date
       OR length(refs[1]) NOT BETWEEN 1 AND 256 OR btrim(refs[1])<>refs[1]
       OR (SELECT count(DISTINCT indicator_code) FROM public.decision_radar_source_occurrences
           WHERE occurrence_id=ANY(ids))<>3
       OR (SELECT array_agg(q.occurrence_id ORDER BY q.occurrence_id)
           FROM public.decision_radar_occurrence_queue_v1(p_as_of) q
           WHERE q.source_group='BLS_EMP' AND q.source_date=rd
             AND q.status IN ('DUE','RETRY_DUE') AND q.next_check_at<=p_as_of) IS DISTINCT FROM ids
    THEN RETURN jsonb_build_object('status','BLOCKED_OCCURRENCE'); END IF;
    RETURN jsonb_build_object('status','DUE','release_date',rd,'expected_period',periods[1],
        'release_reference',refs[1],'occurrence_ids',ids);
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_control_select_bls_scope_v1(timestamptz,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
