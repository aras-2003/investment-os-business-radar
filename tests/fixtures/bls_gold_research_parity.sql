-- Offline Gold contract: the missing October 2025 is not skipped or imputed.
DO $test$
BEGIN
    IF (SELECT count(*) FROM investment_os_internal.br_bls_history_gold_v1) <> 1292
       OR (SELECT count(value) FROM investment_os_internal.br_bls_history_gold_v1) <> 1250
       OR EXISTS (
           SELECT 1 FROM investment_os_internal.br_bls_history_gold_v1
           WHERE metric_code='sahm_research'
             AND observation_date BETWEEN DATE '2025-10-31' AND DATE '2026-11-30'
             AND (value IS NOT NULL OR status <> 'MISSING_MONTHS'
                 OR NOT DATE '2025-10-31'=ANY(missing_months) OR sahm_threshold_reached IS NOT NULL)
       )
       OR EXISTS (
           SELECT 1 FROM investment_os_internal.br_bls_history_gold_v1
           WHERE point_in_time_certified OR included_in_mss
       )
    THEN RAISE EXCEPTION 'GOLD_RESEARCH_CONTRACT'; END IF;
END;
$test$;
