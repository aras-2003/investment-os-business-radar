-- Execute after Treasury Gold and H15 are installed in isolated PostgreSQL.
DO $verify$
DECLARE
    e record;
    before_cutoff jsonb;
    at_cutoff jsonb;
    later jsonb;
BEGIN
    SELECT execution_id,result_ref,finished_at INTO STRICT e
    FROM investment_os_internal.br_control_execution_v1
    WHERE process_id='B.TREASURY.CAPTURE.001' AND state='SUCCEEDED';
    before_cutoff:=investment_os_internal.br_control_treasury_report_context_v1(
        e.finished_at-interval '1 microsecond');
    IF before_cutoff->>'status' IS DISTINCT FROM 'NO_ELIGIBLE_CAPTURE'
        OR before_cutoff->'context' IS DISTINCT FROM 'null'::jsonb
        OR before_cutoff->'execution_bound' IS DISTINCT FROM 'false'::jsonb
    THEN RAISE EXCEPTION 'TREASURY_REPORT_CUTOFF'; END IF;
    at_cutoff:=investment_os_internal.br_control_treasury_report_context_v1(e.finished_at);
    IF at_cutoff->>'status' IS DISTINCT FROM 'AVAILABLE_NONCANONICAL'
        OR at_cutoff->>'execution_id' IS DISTINCT FROM e.execution_id::text
        OR at_cutoff#>>'{context,capture_id}' IS DISTINCT FROM e.result_ref::text
        OR (at_cutoff->>'available_at')::timestamptz IS DISTINCT FROM e.finished_at
        OR at_cutoff->'execution_bound' IS DISTINCT FROM 'true'::jsonb
        OR at_cutoff->'included_in_mss' IS DISTINCT FROM 'false'::jsonb
        OR at_cutoff->'context' IS DISTINCT FROM
            investment_os_internal.br_gold_treasury_curve_context_v1(e.result_ref,e.finished_at)
    THEN RAISE EXCEPTION 'TREASURY_REPORT_BINDING'; END IF;
    PERFORM set_config('TimeZone','Asia/Tokyo',true);
    IF at_cutoff IS DISTINCT FROM
        investment_os_internal.br_control_treasury_report_context_v1(e.finished_at)
    THEN RAISE EXCEPTION 'TREASURY_REPORT_REPLAY'; END IF;
    later:=investment_os_internal.br_control_treasury_report_context_v1(e.finished_at+interval '7 days');
    IF EXISTS (SELECT 1 FROM jsonb_array_elements(later#>'{context,metrics}') z
        WHERE z->>'status' IS DISTINCT FROM 'STALE')
    THEN RAISE EXCEPTION 'TREASURY_REPORT_STALE'; END IF;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_function_privilege(r,
            'investment_os_internal.br_control_treasury_report_context_v1(timestamptz)','EXECUTE'))
    THEN RAISE EXCEPTION 'TREASURY_REPORT_ACL'; END IF;
    BEGIN
        PERFORM investment_os_internal.br_control_treasury_report_context_v1(NULL);
        RAISE EXCEPTION 'TREASURY_REPORT_NULL_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'TREASURY_REPORT_CONTEXT_INPUT' THEN RAISE; END IF;
    END;
END;
$verify$;
