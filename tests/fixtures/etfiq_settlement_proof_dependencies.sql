-- Synthetic additions to exact read-proof fixture. Never install on shared environments.
ALTER TABLE public.decision_radar_ingestion_receipts ADD COLUMN indicator_code text,
    ADD COLUMN source_provider text;
CREATE TABLE public.decision_radar_source_occurrences(
    occurrence_id bigint PRIMARY KEY,indicator_code text,source_date date,source_group text,
    source_provider text,expected_dates date[],expected_release_reference text,scope_kind text,
    registered_at timestamptz,ready_after timestamptz,first_slot timestamptz
);
CREATE TABLE public.market_indicators(indicator_code text PRIMARY KEY,is_enabled boolean);
CREATE TABLE public.market_source_candidates(
    indicator_code text,provider text,automation_status text,access_cost_pln numeric,source_url text,
    PRIMARY KEY(indicator_code,provider)
);
CREATE TABLE radar_runtime.etfiq_settlement_queue_fixture(
    occurrence_id bigint PRIMARY KEY,status text,next_check_at timestamptz,success_receipt_id uuid
);
-- Synthetic queue output only; not an actual queue qualification.
CREATE FUNCTION public.decision_radar_occurrence_queue_v1(p_as_of timestamptz)
RETURNS TABLE(occurrence_id bigint,status text,next_check_at timestamptz,success_receipt_id uuid)
LANGUAGE sql STABLE SET search_path='' AS $fixture$
    SELECT q.occurrence_id,q.status,q.next_check_at,q.success_receipt_id
    FROM radar_runtime.etfiq_settlement_queue_fixture q WHERE q.next_check_at<=p_as_of
$fixture$;
