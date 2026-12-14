-- Test doubles, not deployed queue, parser, clock or Gold validation.
CREATE TABLE public.decision_radar_occurrence_attempts (
    occurrence_id bigint, slot_at timestamptz, run_key text, receipt_id uuid,
    checked_at timestamptz, reason text, recorded_at timestamptz DEFAULT clock_timestamp(),
    archive_run_key text, binding_kind text DEFAULT 'GLOBAL_ARCHIVE',
    PRIMARY KEY (occurrence_id,slot_at),
    FOREIGN KEY (receipt_id,run_key) REFERENCES public.decision_radar_ingestion_receipts(receipt_id,run_key),
    CHECK (binding_kind='BOUND_SOURCE_FAILURE' AND archive_run_key IS NULL)
);
CREATE FUNCTION public.decision_radar_occurrence_queue_v1(p_as_of timestamptz)
RETURNS TABLE (
    occurrence_id bigint, indicator_code text, source_date date, source_group text,
    source_provider text, expected_dates date[], status text, next_check_at timestamptz,
    success_receipt_id uuid
)
LANGUAGE sql STABLE SET search_path='' AS $$
    SELECT o.occurrence_id,o.indicator_code,o.source_date,o.source_group,o.source_provider,
        o.expected_dates,CASE WHEN r.receipt_id IS NULL THEN 'DUE' ELSE 'RESOLVED' END,
        greatest(o.ready_after,o.first_slot),r.receipt_id
    FROM public.decision_radar_source_occurrences o
    LEFT JOIN LATERAL (
        SELECT x.receipt_id FROM public.decision_radar_ingestion_receipts x
        WHERE x.indicator_code=o.indicator_code AND x.source_provider=o.source_provider
            AND x.status IN ('SAVED_VERIFIED','NO_NEW_DATA') AND x.recorded_at<=p_as_of
            AND x.notes->'target_occurrence_ids' @> jsonb_build_array(o.occurrence_id)
        ORDER BY x.recorded_at,x.receipt_id LIMIT 1
    ) r ON true
    WHERE greatest(o.registered_at,o.ready_after,o.first_slot)<=p_as_of
$$;
CREATE FUNCTION public.decision_radar_global_input_valid_v1(p_id bigint,p_as_of timestamptz)
RETURNS boolean LANGUAGE sql STABLE SET search_path='' AS $$
    SELECT EXISTS (
        SELECT 1 FROM public.market_observations o
        JOIN public.decision_radar_ingestion_receipts r ON o.observation_id=ANY(r.observation_ids)
        WHERE o.observation_id=p_id AND o.quality_status='VERIFIED'
            AND o.retrieved_at<=p_as_of AND r.recorded_at<=p_as_of
            AND r.status='SAVED_VERIFIED' AND r.notes->>'provenance_kind'='AUTOMATED_WORKER_BOUND'
    )
$$;
CREATE FUNCTION public.decision_radar_warsaw_slot_v1(p_at timestamptz,p_direction text)
RETURNS timestamptz LANGUAGE sql STABLE SET search_path='' AS $$
    SELECT CASE WHEN p_direction='FLOOR' THEN date_trunc('hour',p_at,'UTC') END
$$;
CREATE FUNCTION radar_runtime.parse_etfiq_returns_v1(p_kind text,p_html text,p_date date)
RETURNS jsonb LANGUAGE plpgsql IMMUTABLE SET search_path='' AS $$
BEGIN
    IF p_kind<>'VOO' OR strpos(p_html,'P02_G2_SYNTHETIC_VOO')=0
    THEN RAISE EXCEPTION 'UNEXPECTED_LOCAL_FIXTURE'; END IF;
    RETURN (SELECT jsonb_agg(jsonb_build_object(
        'code','DR_EQ_VOO_TR'||w,'date',p_date,'value',2.5,
        'source_url','https://etfiq.com/markets/','release_reference','ETFIQ '||p_date::text,
        'capture_method','automated_etfiq_display_metric_v1','window_start',p_date-days))
        FROM (VALUES('1W',7),('1M',30),('3M',90)) s(w,days));
END;
$$;
CREATE FUNCTION radar_runtime.parse_etfiq_flows_v1(p_html text,p_date date)
RETURNS jsonb LANGUAGE plpgsql IMMUTABLE SET search_path='' AS $$
BEGIN
    RAISE EXCEPTION 'UNEXPECTED_LOCAL_FLOW';
END;
$$;
