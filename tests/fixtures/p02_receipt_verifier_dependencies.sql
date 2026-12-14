-- Isolated synthetic dependency contract. No authorization or real source traffic.
CREATE TEMP TABLE decision_radar_ingestion_receipts(
    receipt_id uuid PRIMARY KEY, run_key text NOT NULL, indicator_code text NOT NULL,
    source_provider text NOT NULL, source_url text NOT NULL, recorded_at timestamptz NOT NULL,
    scoped_fact_ids bigint[] NOT NULL, observation_ids bigint[] NOT NULL,
    status text NOT NULL CHECK(status IN ('SAVED_VERIFIED','NO_NEW_DATA','FAILED','BLOCKED')),
    notes jsonb NOT NULL, UNIQUE(run_key,indicator_code,source_provider)
) ON COMMIT DROP;
CREATE TEMP TABLE market_observations(
    observation_id bigint PRIMARY KEY, indicator_code text NOT NULL, observation_date date NOT NULL,
    observed_value numeric NOT NULL, source_provider text NOT NULL, source_url text NOT NULL,
    source_series_code text NOT NULL, published_at timestamptz, retrieved_at timestamptz NOT NULL,
    quality_status text NOT NULL, metadata jsonb NOT NULL
) ON COMMIT DROP;
CREATE TEMP TABLE p02_valid_input(observation_id bigint PRIMARY KEY, valid_since timestamptz NOT NULL)
ON COMMIT DROP;
CREATE FUNCTION pg_temp.decision_radar_global_input_valid_v1(p_id bigint,p_as_of timestamptz)
RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT EXISTS(SELECT 1 FROM pg_temp.p02_valid_input WHERE observation_id=p_id AND valid_since<=p_as_of)
$$;
