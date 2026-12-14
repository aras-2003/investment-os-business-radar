CREATE TRIGGER decision_radar_bind_auto_worker_receipt_v1
BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts FOR EACH ROW
WHEN (NEW.run_key NOT LIKE 'AUTO-NBP-PAIR-%' AND NEW.run_key NOT LIKE 'AUTO-BLS-SINGLE-%'
    AND NEW.run_key NOT LIKE 'AUTO-ETFIQ-PAGE-%') EXECUTE FUNCTION pg_temp.bind_worker_receipt_v1();
CREATE TRIGGER p02_page_receipt BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.run_key LIKE 'AUTO-ETFIQ-PAGE-%' AND NOT (NEW.notes ? 'transport_failure_target'))
EXECUTE FUNCTION pg_temp.br_etfiq_bind_page_receipt_v1();
CREATE TRIGGER p02_failure_receipt BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.run_key LIKE 'AUTO-ETFIQ-PAGE-%' AND (NEW.notes ? 'transport_failure_target'))
EXECUTE FUNCTION pg_temp.br_etfiq_bind_transport_failure_v1();
CREATE TRIGGER p02_attempt_binding BEFORE INSERT ON pg_temp.decision_radar_occurrence_attempts
FOR EACH ROW EXECUTE FUNCTION pg_temp.bind_attempt_archive_identity_v1();
