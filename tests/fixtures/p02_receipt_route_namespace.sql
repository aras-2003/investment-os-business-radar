-- TEST-only receipt namespace routing on the composed route's temporary tables.
-- The exact admitted ETFIQ binders are already loaded; other workers use a trace double.
CREATE TEMP TABLE p02_receipt_route_trace(run_key text, route text) ON COMMIT DROP;
CREATE FUNCTION pg_temp.p02_receipt_route_trace_v1()
RETURNS trigger LANGUAGE plpgsql SET search_path='' AS $fixture$
BEGIN
    INSERT INTO pg_temp.p02_receipt_route_trace VALUES(NEW.run_key,TG_NAME);
    RETURN NULL;
END;
$fixture$;
CREATE TRIGGER p02_legacy BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.run_key NOT LIKE 'AUTO-NBP-PAIR-%'
    AND NEW.run_key NOT LIKE 'AUTO-BLS-SINGLE-%'
    AND NEW.run_key NOT LIKE 'AUTO-ETFIQ-PAGE-%')
EXECUTE FUNCTION pg_temp.p02_receipt_route_trace_v1();
CREATE TRIGGER p02_nbp_success BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.run_key LIKE 'AUTO-NBP-PAIR-%' AND NEW.status<>'FAILED')
EXECUTE FUNCTION pg_temp.p02_receipt_route_trace_v1();
CREATE TRIGGER p02_nbp_failure BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.run_key LIKE 'AUTO-NBP-PAIR-%' AND NEW.status='FAILED')
EXECUTE FUNCTION pg_temp.p02_receipt_route_trace_v1();
CREATE TRIGGER p02_bls_success BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.run_key LIKE 'AUTO-BLS-SINGLE-%' AND NEW.status<>'FAILED')
EXECUTE FUNCTION pg_temp.p02_receipt_route_trace_v1();
CREATE TRIGGER p02_bls_failure BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.run_key LIKE 'AUTO-BLS-SINGLE-%' AND NEW.status='FAILED')
EXECUTE FUNCTION pg_temp.p02_receipt_route_trace_v1();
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
    IF (SELECT count(*) FROM pg_temp.p02_receipt_route_trace)<>7
        OR EXISTS(SELECT 1 FROM pg_temp.p02_receipt_route_trace GROUP BY run_key HAVING count(*)<>1)
        OR EXISTS(SELECT 1 FROM pg_temp.p02_receipt_route_trace WHERE route IS DISTINCT FROM
            CASE run_key WHEN 'AUTO-NBP-PAIR-X' THEN 'p02_nbp_failure'
            WHEN 'AUTO-NBP-PAIR-Y' THEN 'p02_nbp_success'
            WHEN 'AUTO-BLS-SINGLE-X' THEN 'p02_bls_failure'
            WHEN 'AUTO-BLS-SINGLE-Y' THEN 'p02_bls_success' ELSE 'p02_legacy' END)
    THEN RAISE EXCEPTION 'P02_LEGACY_ROUTE_DRIFT'; END IF;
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
    IF (SELECT count(*) FROM pg_temp.p02_receipt_route_trace)<>7
        OR EXISTS(SELECT 1 FROM pg_temp.decision_radar_ingestion_receipts WHERE indicator_code='SYNTHETIC')
    THEN RAISE EXCEPTION 'P02_RECEIPT_NAMESPACE_FALLBACK'; END IF;
    RAISE NOTICE 'PASS: receipt namespace isolation, legacy routes and malformed ETFIQ fail closed';
END;
$test$;
