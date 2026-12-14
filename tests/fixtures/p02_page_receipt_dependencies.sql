-- Synthetic application-side relations; real execution/capture/event are loaded by CI.
SET LOCAL TIME ZONE 'UTC';
SET LOCAL DateStyle TO 'ISO, YMD';
CREATE TEMP TABLE market_indicators (
    indicator_code text PRIMARY KEY, is_enabled boolean NOT NULL
) ON COMMIT DROP;
CREATE TEMP TABLE market_source_candidates (
    indicator_code text, provider text, source_url text, automation_status text, access_cost_pln numeric,
    PRIMARY KEY (indicator_code,provider)
) ON COMMIT DROP;
CREATE TEMP TABLE decision_radar_source_occurrences (
    occurrence_id bigint PRIMARY KEY, indicator_code text, source_provider text, source_group text,
    source_date date, expected_dates date[], expected_release_reference text, scope_kind text,
    registered_at timestamptz, ready_after timestamptz, first_slot timestamptz
) ON COMMIT DROP;
CREATE TEMP TABLE p02_receipt_queue (
    occurrence_id bigint PRIMARY KEY, status text, next_check_at timestamptz
) ON COMMIT DROP;
CREATE FUNCTION pg_temp.decision_radar_occurrence_queue_v1(p_as_of timestamptz)
RETURNS TABLE(occurrence_id bigint,status text,next_check_at timestamptz)
LANGUAGE sql STABLE SET search_path='' AS $$
    SELECT q.occurrence_id,q.status,q.next_check_at FROM pg_temp.p02_receipt_queue q
    WHERE q.next_check_at<=p_as_of
$$;
CREATE TEMP TABLE market_observations (
    observation_id bigint PRIMARY KEY, indicator_code text, observation_date date, observed_value numeric,
    source_provider text, source_url text, source_series_code text, published_at timestamptz,
    retrieved_at timestamptz, quality_status text, metadata jsonb
) ON COMMIT DROP;
CREATE TEMP TABLE p02_valid_prior (observation_id bigint PRIMARY KEY, valid_since timestamptz)
ON COMMIT DROP;
CREATE FUNCTION pg_temp.decision_radar_global_input_valid_v1(p_id bigint,p_as_of timestamptz)
RETURNS boolean LANGUAGE sql STABLE SET search_path='' AS $$
    SELECT EXISTS(SELECT 1 FROM pg_temp.p02_valid_prior WHERE observation_id=p_id AND valid_since<=p_as_of)
$$;
CREATE TEMP TABLE etfiq_fetch_log (
    run_key text PRIMARY KEY, slot_at timestamptz, dispatched_at timestamptz, mode text, status text,
    original_due_ids bigint[], due_ids bigint[], requests jsonb
) ON COMMIT DROP;
CREATE TEMP TABLE decision_radar_ingestion_receipts (
    receipt_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), run_key text NOT NULL,
    indicator_code text NOT NULL, source_provider text NOT NULL, source_url text NOT NULL,
    status text NOT NULL, scoped_fact_ids bigint[] NOT NULL, observation_ids bigint[] NOT NULL,
    notes jsonb NOT NULL, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE(run_key,indicator_code,source_provider)
) ON COMMIT DROP;
