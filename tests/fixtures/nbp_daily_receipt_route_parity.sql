-- Execute the exact registered routing DDL first. Synthetic legacy trigger double only.
DO $test$
DECLARE
    receipt uuid;
    rejected boolean:=false;
BEGIN
    INSERT INTO public.decision_radar_ingestion_receipts (
        run_key,indicator_code,source_provider,source_url,observation_ids,scoped_fact_ids,status,notes
    ) VALUES ('AUTO-LEGACY-CI','DR_RAW_NBP_USDPLN_MID','NBP official Table A HTML manual',
        'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/',
        '{}'::bigint[],'{}'::bigint[],'FAILED','{}'::jsonb) RETURNING receipt_id INTO receipt;
    IF NOT EXISTS (SELECT 1 FROM public.decision_radar_ingestion_receipts
        WHERE receipt_id=receipt AND notes->>'ci_legacy_binding'='true')
    THEN RAISE EXCEPTION 'LEGACY_ROUTE_NOT_PRESERVED'; END IF;
    DELETE FROM public.decision_radar_ingestion_receipts WHERE receipt_id=receipt;
    BEGIN
        INSERT INTO public.decision_radar_ingestion_receipts (
            run_key,indicator_code,source_provider,source_url,observation_ids,scoped_fact_ids,status,notes
        ) VALUES ('AUTO-NBP-PAIR-invalid','DR_RAW_NBP_USDPLN_MID','NBP official Table A HTML manual',
            'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/',
            '{}'::bigint[],'{}'::bigint[],'FAILED','{}'::jsonb);
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'NBP_PAIR_FAILURE_SHAPE' THEN RAISE; END IF;
        rejected:=true;
    END;
    IF NOT rejected OR EXISTS(SELECT 1 FROM public.decision_radar_ingestion_receipts)
       OR (SELECT count(*) FROM pg_trigger
           WHERE tgrelid='public.decision_radar_ingestion_receipts'::regclass
             AND tgname IN ('decision_radar_bind_auto_worker_receipt_v1',
                 'br_nbp_bind_pair_success_v1','br_nbp_bind_pair_failure_v1') AND tgenabled='O')<>3
    THEN RAISE EXCEPTION 'NBP_PAIR_ROUTE_SCOPE'; END IF;
END
$test$;
