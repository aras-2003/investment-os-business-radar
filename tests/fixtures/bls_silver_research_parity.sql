-- Executed after the synthetic Bronze replay and Silver install in PostgreSQL CI.
DO $test$
BEGIN
    IF (SELECT count(*) FROM investment_os_internal.br_bls_history_silver_v1) <> 968
       OR (SELECT count(*) FROM investment_os_internal.br_bls_history_silver_v1
            WHERE indicator_code='DR_RAW_PAYROLL_LEVEL') <> 323
       OR (SELECT count(*) FROM investment_os_internal.br_bls_history_silver_v1
            WHERE indicator_code='DR_RAW_PAYROLL_CHANGE') <> 323
       OR (SELECT count(*) FROM investment_os_internal.br_bls_history_silver_v1
            WHERE indicator_code='DR_RAW_UNEMP_RATE') <> 322
       OR EXISTS (SELECT 1 FROM investment_os_internal.br_bls_history_silver_v1
            WHERE indicator_code='DR_RAW_UNEMP_RATE' AND observation_date=DATE '2025-10-31')
       OR EXISTS (SELECT 1 FROM investment_os_internal.br_bls_history_silver_v1
            WHERE published_at IS NOT NULL OR point_in_time_certified OR canonical_ingest_authorized)
    THEN RAISE EXCEPTION 'SILVER_RESEARCH_CONTRACT'; END IF;
END;
$test$;
