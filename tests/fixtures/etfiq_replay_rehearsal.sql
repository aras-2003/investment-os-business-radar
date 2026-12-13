-- TEST harness only, never a migration or production writer.
-- Reproduce the actual canonical observation and receipt unique keys in temp tables.
CREATE TEMP TABLE etfiq_rehearsal_observations (
    observation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    indicator_code text NOT NULL,
    observation_date date NOT NULL,
    source_provider text NOT NULL,
    revision_number integer NOT NULL CHECK (revision_number >= 1),
    retrieved_at timestamptz NOT NULL,
    projection jsonb NOT NULL,
    UNIQUE (indicator_code, observation_date, source_provider, revision_number)
) ON COMMIT DROP;

CREATE TEMP TABLE etfiq_rehearsal_receipts (
    run_key text NOT NULL,
    indicator_code text NOT NULL,
    source_provider text NOT NULL,
    observation_id bigint NOT NULL REFERENCES etfiq_rehearsal_observations(observation_id),
    occurrence_id bigint NOT NULL,
    status text NOT NULL CHECK (status IN ('SAVED_VERIFIED', 'NO_NEW_DATA')),
    UNIQUE (run_key, indicator_code, source_provider)
) ON COMMIT DROP;

CREATE FUNCTION pg_temp.etfiq_rehearse_batch(
    p_run text,
    p_rows jsonb,
    p_targets jsonb,
    p_retrieved_at timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
SET search_path = ''
AS $function$
DECLARE
    batch_count integer;
    existing_receipts integer;
    inserted_count integer;
    prior_codes text[];
BEGIN
    IF p_run IS NULL OR p_run = '' OR p_retrieved_at IS NULL
        OR jsonb_typeof(p_rows) IS DISTINCT FROM 'array'
        OR jsonb_typeof(p_targets) IS DISTINCT FROM 'array'
    THEN RAISE EXCEPTION 'ETFIQ_REHEARSAL_INPUT'; END IF;
    batch_count := jsonb_array_length(p_rows);
    IF batch_count NOT BETWEEN 1 AND 61 OR jsonb_array_length(p_targets) <> batch_count
        OR (SELECT count(DISTINCT j->>'indicator_code') FROM jsonb_array_elements(p_rows) t(j))
            <> batch_count
        OR (SELECT count(DISTINCT j->>'occurrence_id') FROM jsonb_array_elements(p_targets) t(j))
            <> batch_count
    THEN RAISE EXCEPTION 'ETFIQ_REHEARSAL_SCOPE'; END IF;

    IF EXISTS (
        SELECT 1
        FROM jsonb_array_elements(p_rows) t(j)
        WHERE j->>'status' IS DISTINCT FROM 'PROJECTED'
            OR jsonb_typeof(j->'observed_value') IS DISTINCT FROM 'number'
            OR j->>'source_provider' IS DISTINCT FROM 'ETFIQ computed metrics'
            OR (j->>'observation_date')::date > (p_retrieved_at AT TIME ZONE 'America/New_York')::date
            OR NOT EXISTS (
                SELECT 1
                FROM jsonb_array_elements(p_targets) u(k)
                WHERE k->>'indicator_code' = j->>'indicator_code'
                    AND k->>'observation_date' = j->>'observation_date'
                    AND (k->>'occurrence_id')::bigint > 0
            )
    ) THEN RAISE EXCEPTION 'ETFIQ_REHEARSAL_EXACT_TARGET'; END IF;

    IF EXISTS (
        SELECT 1
        FROM jsonb_array_elements(p_rows) t(j)
        JOIN pg_temp.etfiq_rehearsal_observations o
            ON o.indicator_code = j->>'indicator_code'
            AND o.observation_date = (j->>'observation_date')::date
            AND o.source_provider = j->>'source_provider'
        WHERE o.revision_number <> 1 OR o.projection IS DISTINCT FROM j
    ) THEN RAISE EXCEPTION 'ETFIQ_REHEARSAL_VALUE_CONFLICT'; END IF;

    SELECT count(*) INTO existing_receipts
    FROM pg_temp.etfiq_rehearsal_receipts
    WHERE run_key = p_run;
    IF existing_receipts > 0 THEN
        IF existing_receipts <> batch_count OR EXISTS (
            SELECT 1
            FROM jsonb_array_elements(p_rows) t(j)
            JOIN jsonb_array_elements(p_targets) u(k)
                ON k->>'indicator_code' = j->>'indicator_code'
                AND k->>'observation_date' = j->>'observation_date'
            WHERE NOT EXISTS (
                SELECT 1
                FROM pg_temp.etfiq_rehearsal_receipts r
                JOIN pg_temp.etfiq_rehearsal_observations o USING (observation_id)
                WHERE r.run_key = p_run AND r.indicator_code = j->>'indicator_code'
                    AND r.source_provider = j->>'source_provider'
                    AND r.occurrence_id = (k->>'occurrence_id')::bigint
                    AND o.projection = j
            )
        ) THEN RAISE EXCEPTION 'ETFIQ_REHEARSAL_RUN_CONFLICT'; END IF;
        RETURN jsonb_build_object('inserted', 0, 'receipts', 0, 'status', 'ALREADY_RECORDED');
    END IF;

    SELECT coalesce(array_agg(o.indicator_code), ARRAY[]::text[]) INTO prior_codes
    FROM jsonb_array_elements(p_rows) t(j)
    JOIN pg_temp.etfiq_rehearsal_observations o
        ON o.indicator_code = j->>'indicator_code'
        AND o.observation_date = (j->>'observation_date')::date
        AND o.source_provider = j->>'source_provider'
        AND o.revision_number = 1;

    INSERT INTO pg_temp.etfiq_rehearsal_observations (
        indicator_code, observation_date, source_provider, revision_number, retrieved_at, projection
    )
    SELECT j->>'indicator_code', (j->>'observation_date')::date, j->>'source_provider',
        1, p_retrieved_at, j
    FROM jsonb_array_elements(p_rows) t(j)
    WHERE NOT (j->>'indicator_code' = ANY(prior_codes))
    ORDER BY j->>'indicator_code';
    GET DIAGNOSTICS inserted_count = ROW_COUNT;

    INSERT INTO pg_temp.etfiq_rehearsal_receipts (
        run_key, indicator_code, source_provider, observation_id, occurrence_id, status
    )
    SELECT p_run, o.indicator_code, o.source_provider, o.observation_id,
        (k->>'occurrence_id')::bigint,
        CASE WHEN o.indicator_code = ANY(prior_codes) THEN 'NO_NEW_DATA' ELSE 'SAVED_VERIFIED' END
    FROM jsonb_array_elements(p_rows) t(j)
    JOIN pg_temp.etfiq_rehearsal_observations o
        ON o.indicator_code = j->>'indicator_code'
        AND o.observation_date = (j->>'observation_date')::date
        AND o.source_provider = j->>'source_provider'
        AND o.revision_number = 1
    JOIN jsonb_array_elements(p_targets) u(k)
        ON k->>'indicator_code' = o.indicator_code
        AND k->>'observation_date' = o.observation_date::text;

    RETURN jsonb_build_object('inserted', inserted_count, 'receipts', batch_count, 'status', 'RECORDED');
END;
$function$;
