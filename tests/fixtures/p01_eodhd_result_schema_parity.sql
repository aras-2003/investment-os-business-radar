-- Run after the successful synthetic publisher regression; all data is disposable.
DO $test$
DECLARE
    result_row investment_os_internal.br_eodhd_current_result_v1%ROWTYPE;
    bad text;
    rejected boolean;
BEGIN
    SELECT * INTO STRICT result_row FROM investment_os_internal.br_eodhd_current_result_v1
        WHERE status='VERIFIED_WRITTEN';
    FOREACH bad IN ARRAY ARRAY['revision','clock','counts','code','missing_vintage'] LOOP
        rejected := false;
        BEGIN
            UPDATE investment_os_internal.br_eodhd_current_result_v1
            SET raw_revision=CASE WHEN bad='revision' THEN 0
                    WHEN bad='missing_vintage' THEN 999 ELSE raw_revision END,
                recorded_at=CASE WHEN bad='clock' THEN 'infinity'::timestamptz ELSE recorded_at END,
                facts_written=CASE WHEN bad='counts' THEN 1 ELSE facts_written END,
                raw_code=CASE WHEN bad='code' THEN adjusted_code ELSE raw_code END
            WHERE execution_id=result_row.execution_id;
        EXCEPTION WHEN check_violation OR foreign_key_violation THEN
            rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'result schema accepted invalid %',bad; END IF;
    END LOOP;
    IF EXISTS(
        SELECT 1 FROM investment_os_internal.br_eodhd_current_result_v1 r
        JOIN investment_os_internal.br_bronze_retrieval_event_v1 e USING(execution_id)
        WHERE r.recorded_at<e.recorded_at OR NOT isfinite(r.recorded_at)
    ) OR EXISTS(
        SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) role_name
        CROSS JOIN unnest(ARRAY['SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER']) priv
        WHERE has_table_privilege(role_name,'investment_os_internal.br_eodhd_current_result_v1',priv)
    ) OR NOT EXISTS(
        SELECT 1 FROM pg_class WHERE oid='investment_os_internal.br_eodhd_current_result_v1'::regclass
            AND relrowsecurity
    ) THEN RAISE EXCEPTION 'result schema ACL, RLS or lineage'; END IF;
END;
$test$;
