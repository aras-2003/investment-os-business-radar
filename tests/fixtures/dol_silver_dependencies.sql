-- Synthetic TEST dependencies only. Never install on a real target.
CREATE SCHEMA investment_os_internal;
CREATE SCHEMA radar_runtime;
CREATE SCHEMA dol_test;
CREATE TABLE public.market_indicators (
    indicator_code text PRIMARY KEY, unit text NOT NULL, is_enabled boolean NOT NULL
);
CREATE TABLE public.market_source_candidates (
    indicator_code text, provider text, automation_status text, access_cost_pln numeric,
    PRIMARY KEY (indicator_code, provider)
);
CREATE TABLE public.decision_radar_source_occurrences (
    occurrence_id bigint PRIMARY KEY, source_group text, scope_kind text,
    indicator_code text, source_provider text, source_date date, expected_dates date[],
    expected_release_reference text, ready_after timestamptz, first_slot timestamptz
);
CREATE TABLE public.market_observations (
    observation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    indicator_code text NOT NULL, observation_date date NOT NULL, observed_value numeric NOT NULL,
    source_provider text NOT NULL, source_url text, source_series_code text,
    published_at timestamptz, retrieved_at timestamptz NOT NULL,
    revision_number integer NOT NULL CHECK (revision_number >= 1),
    quality_status text NOT NULL, quality_notes text, metadata jsonb NOT NULL,
    UNIQUE (indicator_code, observation_date, source_provider, revision_number)
);
CREATE TABLE public.decision_radar_ingestion_receipts (
    receipt_id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
    run_key text NOT NULL, indicator_code text NOT NULL, source_provider text NOT NULL,
    source_url text NOT NULL, recorded_at timestamptz NOT NULL,
    observation_ids bigint[] NOT NULL, scoped_fact_ids bigint[] NOT NULL,
    status text NOT NULL, notes jsonb NOT NULL,
    UNIQUE (run_key, indicator_code, source_provider)
);
CREATE TABLE dol_test.captures (
    run_key text PRIMARY KEY, occurrence_id bigint NOT NULL, payload jsonb NOT NULL,
    bind_receipt boolean NOT NULL DEFAULT true
);
CREATE FUNCTION radar_runtime.require_dol_capture_v1(p_run_key text, p_occurrence_id bigint)
RETURNS jsonb LANGUAGE sql STABLE SET search_path = '' AS $$
    SELECT payload FROM dol_test.captures
    WHERE run_key = p_run_key AND occurrence_id = p_occurrence_id;
$$;
CREATE FUNCTION dol_test.bind_receipt()
RETURNS trigger LANGUAGE plpgsql SET search_path = '' AS $$
DECLARE c record;
BEGIN
    SELECT * INTO STRICT c FROM dol_test.captures WHERE run_key = NEW.run_key;
    IF c.bind_receipt THEN
        NEW.notes := NEW.notes || jsonb_build_object(
            'provenance_kind', 'AUTOMATED_WORKER_BOUND',
            'worker_evidence', jsonb_build_object(
                'run_key', NEW.run_key, 'source_group', 'DOL_CLAIMS',
                'registered_scope_ids', jsonb_build_array(c.occurrence_id),
                'dispatch_scope_ids', jsonb_build_array(c.occurrence_id)
            )
        );
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER test_receipt_binding BEFORE INSERT ON public.decision_radar_ingestion_receipts
FOR EACH ROW EXECUTE FUNCTION dol_test.bind_receipt();

CREATE FUNCTION public.decision_radar_global_input_valid_v1(p_id bigint, p_as_of timestamptz)
RETURNS boolean LANGUAGE sql STABLE SET search_path = '' AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.market_observations o
        WHERE o.observation_id = p_id AND o.quality_status = 'VERIFIED'
          AND o.retrieved_at <= p_as_of AND o.published_at <= o.retrieved_at
          AND NOT EXISTS (
              SELECT 1 FROM public.market_observations n
              WHERE n.indicator_code = o.indicator_code AND n.source_provider = o.source_provider
                AND n.observation_date = o.observation_date
                AND n.revision_number > o.revision_number AND n.retrieved_at <= p_as_of
          )
          AND EXISTS (
              SELECT 1 FROM public.decision_radar_ingestion_receipts r
              WHERE r.observation_ids @> ARRAY[o.observation_id]
                AND r.status = 'SAVED_VERIFIED' AND r.recorded_at BETWEEN o.retrieved_at AND p_as_of
          )
    );
$$;
CREATE FUNCTION public.decision_radar_occurrence_queue_v1(p_as_of timestamptz)
RETURNS TABLE(occurrence_id bigint, status text, next_check_at timestamptz, success_receipt_id uuid)
LANGUAGE sql STABLE SET search_path = '' AS $$
    SELECT o.occurrence_id,
           CASE WHEN r.receipt_id IS NOT NULL THEN 'RESOLVED'
                WHEN o.first_slot > p_as_of THEN 'NOT_DUE' ELSE 'DUE' END,
           o.first_slot, r.receipt_id
    FROM public.decision_radar_source_occurrences o
    LEFT JOIN LATERAL (
        SELECT rr.receipt_id FROM public.decision_radar_ingestion_receipts rr
        WHERE rr.indicator_code = o.indicator_code AND rr.source_provider = o.source_provider
          AND rr.recorded_at BETWEEN o.ready_after AND p_as_of
          AND rr.notes->>'release_reference' = o.expected_release_reference
          AND rr.notes->>'provenance_kind' = 'AUTOMATED_WORKER_BOUND'
          AND rr.notes#>'{worker_evidence,dispatch_scope_ids}' @> jsonb_build_array(o.occurrence_id)
          AND (
              SELECT count(DISTINCT m.observation_date) FROM public.market_observations m
              WHERE m.indicator_code = o.indicator_code AND m.source_provider = o.source_provider
                AND m.observation_date = ANY(o.expected_dates)
                AND public.decision_radar_global_input_valid_v1(m.observation_id, rr.recorded_at)
                AND (m.observation_id = ANY(rr.observation_ids)
                     OR rr.notes->'matched_existing_ids' @> jsonb_build_array(m.observation_id))
          ) = cardinality(o.expected_dates)
        ORDER BY rr.recorded_at DESC LIMIT 1
    ) r ON true;
$$;
INSERT INTO public.market_indicators VALUES ('SYNTH_CLAIMS', 'PERSONS', true);
INSERT INTO public.market_source_candidates VALUES ('SYNTH_CLAIMS', 'Synthetic DOL', 'APPROVED', 0);
INSERT INTO public.decision_radar_source_occurrences
SELECT n, 'DOL_CLAIMS', 'GLOBAL', 'SYNTH_CLAIMS', 'Synthetic DOL',
       date '2024-01-18' + (n-1)*7,
       ARRAY[date '2024-01-06' + (n-1)*7, date '2024-01-13' + (n-1)*7],
       'DOL release ' || (date '2024-01-18' + (n-1)*7)::text,
       (date '2024-01-18' + (n-1)*7)::timestamptz,
       (date '2024-01-18' + (n-1)*7)::timestamptz
FROM generate_series(1,4) n;
INSERT INTO dol_test.captures (run_key, occurrence_id, payload, bind_receipt)
SELECT 'AUTO-DOL-SYNTH-' || n, n,
       jsonb_build_object(
           'contract', 'dol_official_release_capture_v1', 'status', 'CAPTURED_NOT_INGESTED',
           'release_date', (date '2024-01-18' + (n-1)*7)::text,
           'capture_method', 'official_release_table', 'source_field', '4-Wk Moving Average (SA)',
           'unit', 'PERSONS', 'source_url',
           'https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/2024000' || n || '.pdf',
           'sha256', repeat(n::text,64), 'bytes', 1234,
           'rows', jsonb_build_array(
               jsonb_build_object('date', date '2024-01-06' + (n-1)*7, 'value', 123000+n*100),
               jsonb_build_object('date', date '2024-01-13' + (n-1)*7, 'value', 124000+n*100)
           )
       ), n <> 3
FROM generate_series(1,4) n;
