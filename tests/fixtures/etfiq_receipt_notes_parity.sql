-- Pure receipt metadata construction, never writes or grants authority.
DO $test$
DECLARE
    e uuid:='00000000-0000-4000-8000-000000000001';
    b jsonb:='{"status":"EXACT_VINTAGE","occurrence_id":21,
        "expected_date":"2026-01-02","observed_date":"2026-01-02",
        "lineage":{"capture_id":"00000000-0000-4000-8000-000000000002","request_id":101}}';
    expected jsonb;
    actual jsonb;
    failed jsonb;
BEGIN
    expected:=jsonb_build_object('execution_id',e,'lineage',b->'lineage',
        'release_reference','ETFIQ 2026-01-02','target_occurrence_ids','[21]'::jsonb,
        'observed_date','2026-01-02','reason',NULL,'matched_existing_ids','[]'::jsonb,
        'limitation','Verified event-bound ETFIQ computed subset; independent price and flow vintages');
    actual:=investment_os_internal.br_silver_etfiq_receipt_notes_v1(e,b,NULL);
    IF actual IS DISTINCT FROM expected OR
        investment_os_internal.br_silver_etfiq_receipt_notes_v1(e,b,NULL) IS DISTINCT FROM actual
    THEN RAISE EXCEPTION 'ETFIQ_NOTES_EXACT'; END IF;
    IF investment_os_internal.br_silver_etfiq_receipt_notes_v1(e,b,42)
        IS DISTINCT FROM jsonb_set(expected,'{matched_existing_ids}','[42]')
    THEN RAISE EXCEPTION 'ETFIQ_NOTES_MATCHED'; END IF;
    failed:=b||'{"status":"INVALID_SCHEMA","observed_date":null}'::jsonb;
    IF investment_os_internal.br_silver_etfiq_receipt_notes_v1(e,failed,NULL)
        IS DISTINCT FROM (expected||'{"reason":"INVALID_SCHEMA","observed_date":null}'::jsonb)
    THEN RAISE EXCEPTION 'ETFIQ_NOTES_FAILED'; END IF;
    IF has_function_privilege('service_role',
        'investment_os_internal.br_silver_etfiq_receipt_notes_v1(uuid,jsonb,bigint)','EXECUTE')
        OR has_function_privilege('anon',
        'investment_os_internal.br_silver_etfiq_receipt_notes_v1(uuid,jsonb,bigint)','EXECUTE')
        OR has_function_privilege('authenticated',
        'investment_os_internal.br_silver_etfiq_receipt_notes_v1(uuid,jsonb,bigint)','EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_NOTES_ACL'; END IF;
END;
$test$;
