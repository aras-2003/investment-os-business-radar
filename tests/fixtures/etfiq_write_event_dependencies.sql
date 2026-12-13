-- Test-only dependency model. Canonical keys match actual PostgreSQL catalog.
-- Synthetic queue snapshot and synthetic receipt binder do NOT confer runtime authority.
CREATE TEMP TABLE market_indicators (
    indicator_code text PRIMARY KEY, is_enabled boolean NOT NULL, unit text NOT NULL
) ON COMMIT DROP;
CREATE TEMP TABLE market_source_candidates (
    indicator_code text NOT NULL, provider text NOT NULL, source_url text NOT NULL,
    automation_status text NOT NULL, access_cost_pln numeric NOT NULL,
    PRIMARY KEY(indicator_code,provider)
) ON COMMIT DROP;
CREATE TEMP TABLE decision_radar_source_occurrences (
    occurrence_id bigint PRIMARY KEY, source_group text, indicator_code text,
    source_provider text, source_date date, expected_dates date[],
    expected_release_reference text, scope_kind text, registered_at timestamptz,
    ready_after timestamptz, first_slot timestamptz
) ON COMMIT DROP;
CREATE TEMP TABLE etfiq_test_queue (
    occurrence_id bigint PRIMARY KEY, status text, next_check_at timestamptz
) ON COMMIT DROP;
CREATE FUNCTION pg_temp.decision_radar_occurrence_queue_v1(p_as_of timestamptz)
RETURNS TABLE(occurrence_id bigint,status text,next_check_at timestamptz)
LANGUAGE sql STABLE AS $$
    SELECT q.occurrence_id,q.status,q.next_check_at FROM pg_temp.etfiq_test_queue q
    WHERE q.next_check_at<=p_as_of
$$;
CREATE TEMP TABLE market_observations (
    observation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    indicator_code text NOT NULL REFERENCES market_indicators(indicator_code),
    observation_date date NOT NULL, observed_value numeric NOT NULL, source_provider text NOT NULL,
    source_url text, source_series_code text, published_at timestamptz, retrieved_at timestamptz NOT NULL,
    revision_number integer NOT NULL CHECK(revision_number>=1), quality_status text NOT NULL
        CHECK(quality_status IN ('UNVERIFIED','VERIFIED','CONFLICTED','REJECTED')),
    quality_notes text, metadata jsonb NOT NULL,
    UNIQUE(indicator_code,observation_date,source_provider,revision_number)
) ON COMMIT DROP;
CREATE TEMP TABLE decision_radar_ingestion_receipts (
    receipt_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), run_key text NOT NULL,
    indicator_code text NOT NULL REFERENCES market_indicators(indicator_code),
    source_provider text NOT NULL, source_url text NOT NULL, recorded_at timestamptz NOT NULL DEFAULT now(),
    observation_ids bigint[] NOT NULL, scoped_fact_ids bigint[] NOT NULL DEFAULT '{}',
    status text NOT NULL CHECK(status IN ('SAVED_VERIFIED','NO_NEW_DATA','BLOCKED','FAILED')),
    notes jsonb NOT NULL DEFAULT '{}', UNIQUE(run_key,indicator_code,source_provider), UNIQUE(receipt_id,run_key)
) ON COMMIT DROP;
CREATE TEMP TABLE decision_radar_global_unit_evidence (
    observation_id bigint, receipt_id uuid, checked_at timestamptz, unit text, indicator_code text,
    source_provider text, source_series_code text, observation_date date, observed_value numeric,
    original_metadata jsonb
) ON COMMIT DROP;
CREATE TEMP TABLE etfiq_test_fault (reject_code text, omit_binding boolean NOT NULL DEFAULT false)
ON COMMIT DROP;
INSERT INTO etfiq_test_fault VALUES(NULL,false);

-- Deliberately test-only: emulates the output contract of an admitted receipt trigger.
-- Checks event/capture identity but does NOT prove HTTP, dispatch authorization or actual parser.
CREATE FUNCTION pg_temp.etfiq_test_bind_receipt()
RETURNS trigger LANGUAGE plpgsql SET search_path='' AS $$
DECLARE
    e record;
    fault record;
BEGIN
    SELECT * INTO STRICT fault FROM pg_temp.etfiq_test_fault;
    IF NEW.indicator_code=fault.reject_code THEN RAISE EXCEPTION 'TEST_RECEIPT_FAILURE'; END IF;
    IF fault.omit_binding THEN RETURN NEW; END IF;
    SELECT r.* INTO STRICT e FROM pg_temp.br_bronze_retrieval_event_v1 r
    WHERE r.execution_id=(NEW.notes->>'execution_id')::uuid;
    IF NEW.run_key<>'AUTO-ETFIQ-PAGE-'||e.execution_id
        OR NEW.notes#>>'{lineage,capture_id}' IS DISTINCT FROM e.capture_id::text
        OR NEW.notes#>>'{lineage,request_id}' IS DISTINCT FROM e.control_request_id::text
        OR NEW.notes#>>'{lineage,response_sha256}' IS DISTINCT FROM e.response_sha256
    THEN RAISE EXCEPTION 'TEST_RECEIPT_IDENTITY'; END IF;
    NEW.recorded_at:=clock_timestamp();
    NEW.notes:=NEW.notes||jsonb_build_object('provenance_kind','AUTOMATED_WORKER_BOUND',
        'worker_evidence',jsonb_build_object('execution_id',e.execution_id,
            'registered_scope_ids',NEW.notes->'target_occurrence_ids','capture_id',e.capture_id,
            'request_id',e.control_request_id,'response_sha256',e.response_sha256));
    RETURN NEW;
END;
$$;
CREATE TRIGGER etfiq_test_bind_receipt BEFORE INSERT ON decision_radar_ingestion_receipts
FOR EACH ROW EXECUTE FUNCTION pg_temp.etfiq_test_bind_receipt();
