CREATE FUNCTION investment_os_internal.br_silver_etfiq_receipt_notes_v1(
    p_execution_id uuid,
    p_bound jsonb,
    p_matched_id bigint
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
BEGIN
    RETURN jsonb_build_object(
        'execution_id',p_execution_id,
        'lineage',p_bound->'lineage',
        'release_reference','ETFIQ '||(p_bound->>'expected_date'),
        'target_occurrence_ids',jsonb_build_array((p_bound->>'occurrence_id')::bigint),
        'observed_date',p_bound->>'observed_date',
        'reason',CASE WHEN p_bound->>'status'<>'EXACT_VINTAGE' THEN p_bound->>'status' END,
        'matched_existing_ids',CASE WHEN p_matched_id IS NULL THEN '[]'::jsonb
            ELSE jsonb_build_array(p_matched_id) END,
        'limitation','Verified event-bound ETFIQ computed subset; independent price and flow vintages'
    );
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_etfiq_receipt_notes_v1(uuid,jsonb,bigint)
    FROM PUBLIC, anon, authenticated, service_role;
