CREATE TRIGGER p02_page_receipt BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NOT (NEW.notes ? 'transport_failure_target'))
EXECUTE FUNCTION pg_temp.br_etfiq_bind_page_receipt_v1();
CREATE TRIGGER p02_failure_receipt BEFORE INSERT ON pg_temp.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.notes ? 'transport_failure_target')
EXECUTE FUNCTION pg_temp.br_etfiq_bind_transport_failure_v1();
CREATE TRIGGER p02_attempt_binding BEFORE INSERT OR UPDATE ON pg_temp.decision_radar_occurrence_attempts
FOR EACH ROW EXECUTE FUNCTION pg_temp.bind_attempt_archive_identity_v1();
