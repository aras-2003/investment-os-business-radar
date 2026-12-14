-- TEST-only receipt namespace routing using the exact admitted ETFIQ binders.
-- Other worker predicate routing was separately verified in hosted temporary trace TEST.
-- Complementary marker predicates, not success/failure status:
-- an event-bound receipt may itself represent a failed metric.
CREATE OR REPLACE TRIGGER p02_route_success_bind
BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.run_key LIKE 'AUTO-ETFIQ-PAGE-%'
    AND NOT (NEW.notes ? 'transport_failure_target'))
EXECUTE FUNCTION pg_temp.br_etfiq_bind_page_receipt_v1();
CREATE OR REPLACE TRIGGER p02_route_failure_bind
BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.run_key LIKE 'AUTO-ETFIQ-PAGE-%'
    AND NEW.notes ? 'transport_failure_target')
EXECUTE FUNCTION pg_temp.br_etfiq_bind_transport_failure_v1();
INSERT INTO pg_temp.decision_radar_ingestion_receipts
    (run_key,indicator_code,source_provider,source_url,status,notes,observation_ids,scoped_fact_ids)
SELECT run_key,'SYNTHETIC','SYNTHETIC','https://example.invalid/',status,'{}'::jsonb,
    '{}'::bigint[],'{}'::bigint[]
FROM (VALUES ('AUTO-NBP-PAIR-X','FAILED'),('AUTO-NBP-PAIR-Y','SAVED_VERIFIED'),
    ('AUTO-BLS-SINGLE-X','FAILED'),('AUTO-BLS-SINGLE-Y','SAVED_VERIFIED'),
    ('AUTO-ETFIQ-20260101-0800','SAVED_VERIFIED'),('MANUAL-X','FAILED'),
    ('AUTO-OTHER-X','FAILED')) AS x(run_key,status);
DO $test$
DECLARE
    r record;
BEGIN
    IF (SELECT count(*) FROM pg_temp.decision_radar_ingestion_receipts WHERE indicator_code='SYNTHETIC')<>7
        OR EXISTS(SELECT 1 FROM pg_temp.decision_radar_ingestion_receipts
            WHERE indicator_code='SYNTHETIC' AND notes IS DISTINCT FROM '{}'::jsonb)
    THEN RAISE EXCEPTION 'P02_LEGACY_NAMESPACE_TOUCHED'; END IF;
    FOR r IN SELECT * FROM (VALUES
        ('AUTO-ETFIQ-PAGE-malformed','SAVED_VERIFIED','{}'::jsonb),
        ('AUTO-ETFIQ-PAGE-stale','FAILED','{}'::jsonb),
        ('AUTO-ETFIQ-PAGE-failure','FAILED','{"transport_failure_target":7}'::jsonb),
        ('AUTO-ETFIQ-PAGE-forged','SAVED_VERIFIED','{"transport_failure_target":7}'::jsonb),
        ('AUTO-ETFIQ-PAGE-','FAILED','{}'::jsonb)
    ) AS x(run_key,status,notes) LOOP
        BEGIN
            INSERT INTO pg_temp.decision_radar_ingestion_receipts
                (run_key,indicator_code,source_provider,source_url,status,notes,observation_ids,scoped_fact_ids)
            VALUES(r.run_key,'SYNTHETIC','SYNTHETIC','https://example.invalid/',r.status,r.notes,
                '{}'::bigint[],'{}'::bigint[]);
            RAISE EXCEPTION 'P02_BAD_RECEIPT_ACCEPTED';
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM NOT IN ('ETFIQ_PAGE_RECEIPT_SHAPE','ETFIQ_TRANSPORT_FAILURE_RECEIPT')
            THEN RAISE; END IF;
        END;
    END LOOP;
    IF (SELECT count(*) FROM pg_temp.decision_radar_ingestion_receipts WHERE indicator_code='SYNTHETIC')<>7
    THEN RAISE EXCEPTION 'P02_RECEIPT_NAMESPACE_FALLBACK'; END IF;
    RAISE NOTICE 'PASS: receipt namespace isolation, non-ETFIQ unaffected, malformed ETFIQ fail closed';
END;
$test$;
