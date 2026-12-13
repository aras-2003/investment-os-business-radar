-- Candidate routing: existing binding remains authoritative for every legacy run.
DO $guard$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_trigger
        WHERE tgrelid='public.decision_radar_ingestion_receipts'::regclass
          AND tgname='decision_radar_bind_auto_worker_receipt_v1' AND tgenabled='O'
          AND pg_get_triggerdef(oid) =
              ('CREATE TRIGGER decision_radar_bind_auto_worker_receipt_v1 BEFORE INSERT '
               ||'ON public.decision_radar_ingestion_receipts FOR EACH ROW '
               ||'EXECUTE FUNCTION radar_runtime.bind_worker_receipt_v1()')
    ) OR EXISTS (
        SELECT 1 FROM public.decision_radar_ingestion_receipts
        WHERE run_key LIKE 'AUTO-NBP-PAIR-%'
    ) THEN RAISE EXCEPTION 'NBP_PAIR_TRIGGER_BASELINE'; END IF;
END
$guard$;
CREATE OR REPLACE TRIGGER decision_radar_bind_auto_worker_receipt_v1
BEFORE INSERT ON public.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.run_key NOT LIKE 'AUTO-NBP-PAIR-%')
EXECUTE FUNCTION radar_runtime.bind_worker_receipt_v1();
CREATE TRIGGER br_nbp_bind_pair_success_v1
BEFORE INSERT ON public.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.run_key LIKE 'AUTO-NBP-PAIR-%' AND NEW.status<>'FAILED')
EXECUTE FUNCTION investment_os_internal.br_nbp_bind_pair_receipt_v1();
CREATE TRIGGER br_nbp_bind_pair_failure_v1
BEFORE INSERT ON public.decision_radar_ingestion_receipts
FOR EACH ROW WHEN (NEW.run_key LIKE 'AUTO-NBP-PAIR-%' AND NEW.status='FAILED')
EXECUTE FUNCTION investment_os_internal.br_nbp_bind_pair_failure_v1();
