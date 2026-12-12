-- Candidate only: not admitted until bounded persistence and worker binding qualify.
CREATE FUNCTION investment_os_internal.br_silver_dol_publish_v1(
    p_run_key text,
    p_occurrence_id bigint
)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    o record;
    q record;
    prior record;
    r record;
    item jsonb;
    capture jsonb;
    url text;
    sha text;
    pub timestamptz;
    ts timestamptz;
    d date;
    v numeric;
    next_revision integer;
    new_id bigint;
    inserted bigint[] := '{}';
    matched bigint[] := '{}';
    all_ids bigint[];
    receipt_status text;
BEGIN
    IF p_run_key IS NULL OR p_run_key !~ '^AUTO-DOL-[A-Za-z0-9_-]{1,120}$'
       OR p_occurrence_id IS NULL THEN
        RAISE EXCEPTION 'DOL_PUBLISH_IDENTITY';
    END IF;
    SELECT * INTO STRICT o FROM public.decision_radar_source_occurrences
        WHERE occurrence_id = p_occurrence_id AND source_group = 'DOL_CLAIMS'
          AND scope_kind = 'GLOBAL';
    IF cardinality(o.expected_dates) IS DISTINCT FROM 2
       OR o.expected_dates[1] IS NULL OR o.expected_dates[2] IS NULL
       OR o.expected_dates[2] - o.expected_dates[1] <> 7
       OR extract(isodow FROM o.expected_dates[2]) <> 6
       OR o.source_date - o.expected_dates[2] NOT BETWEEN 1 AND 10
       OR o.expected_release_reference IS DISTINCT FROM 'DOL release ' || o.source_date::text THEN
        RAISE EXCEPTION 'DOL_PUBLISH_OCCURRENCE';
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended(
        'br_silver_dol_publish:' || o.indicator_code || ':' || o.source_provider, 0));
    ts := clock_timestamp();
    pub := (o.source_date + time '08:30') AT TIME ZONE 'America/New_York';
    IF ts < greatest(o.ready_after, o.first_slot, pub) OR NOT EXISTS (
        SELECT 1 FROM public.market_source_candidates c
        JOIN public.market_indicators i USING (indicator_code)
        WHERE c.indicator_code = o.indicator_code AND c.provider = o.source_provider
          AND c.automation_status = 'APPROVED' AND c.access_cost_pln = 0
          AND i.is_enabled AND upper(i.unit) = 'PERSONS'
    ) THEN
        RAISE EXCEPTION 'DOL_PUBLISH_NOT_AUTHORIZED';
    END IF;
    -- This dependency MUST re-read and validate trusted dispatch/capture evidence.
    -- No client-supplied payload or claim of automated provenance is accepted here.
    capture := radar_runtime.require_dol_capture_v1(p_run_key, p_occurrence_id);
    url := capture->>'source_url';
    sha := capture->>'sha256';
    IF capture->>'contract' IS DISTINCT FROM 'dol_official_release_capture_v1'
       OR capture->>'status' IS DISTINCT FROM 'CAPTURED_NOT_INGESTED'
       OR capture->>'release_date' IS DISTINCT FROM o.source_date::text
       OR capture->>'capture_method' IS DISTINCT FROM 'official_release_table'
       OR capture->>'source_field' IS DISTINCT FROM '4-Wk Moving Average (SA)'
       OR capture->>'unit' IS DISTINCT FROM 'PERSONS'
       OR url IS NULL OR url !~ '^https://www[.]dol[.]gov/sites/dolgov/files/OPA/newsreleases/ui-claims/[0-9]{8}[.]pdf$'
       OR sha IS NULL OR sha !~ '^[a-f0-9]{64}$'
       OR jsonb_typeof(capture->'bytes') IS DISTINCT FROM 'number'
       OR (capture->>'bytes')::numeric NOT BETWEEN 1 AND 4194304
       OR jsonb_typeof(capture->'rows') IS DISTINCT FROM 'array' THEN
        RAISE EXCEPTION 'DOL_PUBLISH_CAPTURE';
    END IF;
    IF jsonb_array_length(capture->'rows') <> 2
       OR capture#>>'{rows,0,date}' IS DISTINCT FROM o.expected_dates[1]::text
       OR capture#>>'{rows,1,date}' IS DISTINCT FROM o.expected_dates[2]::text
       OR EXISTS (
           SELECT 1 FROM jsonb_array_elements(capture->'rows') x
           WHERE jsonb_typeof(x->'value') IS DISTINCT FROM 'number'
              OR (x->>'value')::numeric NOT BETWEEN 1 AND 20000000
              OR trunc((x->>'value')::numeric) <> (x->>'value')::numeric
       ) THEN
        RAISE EXCEPTION 'DOL_PUBLISH_PAIR';
    END IF;

    SELECT * INTO r FROM public.decision_radar_ingestion_receipts
        WHERE run_key = p_run_key AND indicator_code = o.indicator_code
          AND source_provider = o.source_provider;
    IF FOUND THEN
        IF r.notes->>'capture_sha256' IS DISTINCT FROM sha
           OR r.source_url IS DISTINCT FROM url
           OR r.notes->>'release_reference' IS DISTINCT FROM o.expected_release_reference
           OR r.notes->'group_payload' IS DISTINCT FROM capture->'rows'
           OR r.notes->>'provenance_kind' IS DISTINCT FROM 'AUTOMATED_WORKER_BOUND'
           OR r.status NOT IN ('SAVED_VERIFIED', 'NO_NEW_DATA')
           OR r.notes#>>'{worker_evidence,run_key}' IS DISTINCT FROM p_run_key
           OR r.notes#>>'{worker_evidence,source_group}' IS DISTINCT FROM 'DOL_CLAIMS'
           OR NOT coalesce(r.notes#>'{worker_evidence,registered_scope_ids}', '[]')
                  @> jsonb_build_array(p_occurrence_id)
           OR NOT coalesce(r.notes#>'{worker_evidence,dispatch_scope_ids}', '[]')
                  @> jsonb_build_array(p_occurrence_id) THEN
            RAISE EXCEPTION 'DOL_PUBLISH_REPLAY_CONFLICT';
        END IF;
        RETURN jsonb_build_object('status', 'ALREADY_RECORDED', 'receipt_id', r.receipt_id);
    END IF;
    SELECT * INTO STRICT q FROM public.decision_radar_occurrence_queue_v1(ts)
        WHERE occurrence_id = p_occurrence_id;
    IF q.status IS NULL OR q.status NOT IN ('DUE', 'RETRY_DUE', 'WEEKLY_REVIEW_DUE')
       OR q.next_check_at IS NULL OR q.next_check_at > ts THEN
        RAISE EXCEPTION 'DOL_PUBLISH_NOT_DUE';
    END IF;

    FOR item IN SELECT x FROM jsonb_array_elements(capture->'rows') x LOOP
        d := (item->>'date')::date;
        v := (item->>'value')::numeric;
        SELECT * INTO prior FROM public.market_observations
            WHERE indicator_code = o.indicator_code AND source_provider = o.source_provider
              AND observation_date = d ORDER BY revision_number DESC LIMIT 1;
        next_revision := 1;
        IF FOUND THEN
            IF prior.published_at IS NULL OR prior.published_at > pub
               OR prior.quality_status <> 'VERIFIED'
               OR public.decision_radar_global_input_valid_v1(prior.observation_id, ts) IS DISTINCT FROM true THEN
                RAISE EXCEPTION 'DOL_PUBLISH_PRIOR_CONFLICT';
            END IF;
            IF prior.published_at = pub THEN
                IF prior.observed_value IS DISTINCT FROM v OR prior.source_url IS DISTINCT FROM url
                   OR prior.metadata->>'capture_method' IS DISTINCT FROM 'official_release_table'
                   OR prior.metadata->>'unit' IS DISTINCT FROM 'PERSONS'
                   OR (prior.metadata ? 'capture_sha256'
                       AND prior.metadata->>'capture_sha256' IS DISTINCT FROM sha) THEN
                    RAISE EXCEPTION 'DOL_PUBLISH_VINTAGE_CONFLICT';
                END IF;
                matched := array_append(matched, prior.observation_id);
                CONTINUE;
            END IF;
            next_revision := prior.revision_number + 1;
        END IF;
        INSERT INTO public.market_observations(
            indicator_code, observation_date, observed_value, source_provider, source_url,
            source_series_code, published_at, retrieved_at, revision_number,
            quality_status, quality_notes, metadata
        ) VALUES (
            o.indicator_code, d, v, o.source_provider, url, 'INITIAL_CLAIMS_SA_MA4',
            pub, clock_timestamp(), next_revision, 'VERIFIED', 'Dated official release table',
            jsonb_build_object(
                'unit', 'PERSONS', 'capture_method', 'official_release_table',
                'capture_batch', p_run_key, 'capture_sha256', sha,
                'release_vintage', o.source_date, 'timestamp_basis', 'OFFICIAL_RELEASE_TIME')
        ) RETURNING observation_id INTO new_id;
        inserted := array_append(inserted, new_id);
    END LOOP;
    all_ids := inserted || matched;
    receipt_status := CASE WHEN cardinality(inserted) = 0 THEN 'NO_NEW_DATA' ELSE 'SAVED_VERIFIED' END;
    INSERT INTO public.decision_radar_ingestion_receipts(
        run_key, indicator_code, source_provider, source_url, recorded_at,
        observation_ids, scoped_fact_ids, status, notes
    ) VALUES (
        p_run_key, o.indicator_code, o.source_provider, url, clock_timestamp(),
        inserted, '{}', receipt_status, jsonb_build_object(
            'release_reference', o.expected_release_reference, 'capture_sha256', sha,
            'capture_method', 'official_release_table', 'group_payload', capture->'rows',
            'matched_existing_ids', matched)
    ) RETURNING * INTO r;
    -- The trusted receipt trigger must supply this binding, never this adapter.
    IF r.notes->>'provenance_kind' IS DISTINCT FROM 'AUTOMATED_WORKER_BOUND'
       OR r.notes#>>'{worker_evidence,run_key}' IS DISTINCT FROM p_run_key
       OR r.notes#>>'{worker_evidence,source_group}' IS DISTINCT FROM 'DOL_CLAIMS'
       OR NOT coalesce(r.notes#>'{worker_evidence,registered_scope_ids}', '[]')
              @> jsonb_build_array(p_occurrence_id)
       OR NOT coalesce(r.notes#>'{worker_evidence,dispatch_scope_ids}', '[]')
              @> jsonb_build_array(p_occurrence_id)
       OR EXISTS (
           SELECT 1 FROM unnest(all_ids) id
           WHERE public.decision_radar_global_input_valid_v1(id, r.recorded_at) IS DISTINCT FROM true
       ) OR NOT EXISTS (
           SELECT 1 FROM public.decision_radar_occurrence_queue_v1(clock_timestamp())
           WHERE occurrence_id = p_occurrence_id AND status = 'RESOLVED'
             AND success_receipt_id = r.receipt_id
       ) THEN
        RAISE EXCEPTION 'DOL_PUBLISH_RECEIPT_OR_QUEUE';
    END IF;
    RETURN jsonb_build_object('status', receipt_status, 'receipt_id', r.receipt_id,
        'inserted', cardinality(inserted), 'matched', cardinality(matched));
END;
$function$;

REVOKE ALL ON FUNCTION investment_os_internal.br_silver_dol_publish_v1(text,bigint)
    FROM PUBLIC, anon, authenticated, service_role;
