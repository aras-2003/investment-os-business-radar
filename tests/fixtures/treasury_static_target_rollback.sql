-- Private TEST-only rollback probe; never run on production.
-- Synthetic values and exact approved static source; no live data or HTTP calls.
-- Sequence counters are nontransactional and may advance despite rollback.
DO $test$
DECLARE
    t timestamptz := statement_timestamp();
    k text := 'SYNTHETIC-TREASURY-ROLLBACK-' || gen_random_uuid()::text;
    body text;
    c record;
    result jsonb;
    before_count bigint;
    seen int := 0;
    phase int;
BEGIN
    SELECT count(*) INTO before_count
    FROM public.dr_raw_observations
    WHERE metric_code IN ('UST_3M', 'UST_2Y', 'UST_10Y', 'UST_30Y');

    body := '<QR_BC_CM><LIST_G_WEEK_OF_MONTH><G_WEEK_OF_MONTH><LIST_G_NEW_DATE><G_NEW_DATE><BID_CURVE_DATE>' ||
      upper(to_char((t AT TIME ZONE 'UTC')::date - 1, 'DD-MON-YY')) ||
      '</BID_CURVE_DATE><LIST_G_BC_CAT><G_BC_CAT>' ||
      '<BC_3MONTH>1.2345</BC_3MONTH><BC_2YEAR>2.3456</BC_2YEAR>' ||
      '<BC_10YEAR>3.4567</BC_10YEAR><BC_30YEAR>4.5678</BC_30YEAR>' ||
      '</G_BC_CAT></LIST_G_BC_CAT></G_NEW_DATE></LIST_G_NEW_DATE>' ||
      '</G_WEEK_OF_MONTH></LIST_G_WEEK_OF_MONTH></QR_BC_CM>';

    BEGIN
        INSERT INTO public.dr_ingestion_runs(run_id, as_of, calendar_version)
        VALUES (k, t, 'SYNTHETIC-ROLLBACK');

        FOR phase IN 1..2 LOOP
            seen := 0;
            FOR c IN
                SELECT source_contract_id, metric_code
                FROM public.dr_source_contracts
                WHERE provider = 'US Treasury'
                  AND access_method = 'TREASURY_STATIC_XML_GET'
                  AND storage_status = 'APPROVED'
                  AND source_url = 'https://home.treasury.gov/sites/default/files/interest-rates/yield.xml'
                  AND approved_at <= t
                  AND (valid_until IS NULL OR valid_until >= t)
                  AND (metric_code, series_code) IN (
                      ('UST_3M', 'BC_3MONTH'), ('UST_2Y', 'BC_2YEAR'),
                      ('UST_10Y', 'BC_10YEAR'), ('UST_30Y', 'BC_30YEAR')
                  )
                ORDER BY source_contract_id
                FOR UPDATE
            LOOP
                result := public.dr_ingest_treasury_static_v01(k, c.source_contract_id, body, t);
                IF result->>'metric_code' IS DISTINCT FROM c.metric_code
                  OR (result->>'readback_count')::int IS DISTINCT FROM 1
                  OR (result->>'verified_pit')::int IS DISTINCT FROM 0
                  OR (result->>'unknown_publication')::int IS DISTINCT FROM 1
                  OR result->>'sha256' IS DISTINCT FROM encode(sha256(convert_to(body, 'UTF8')), 'hex')
                  OR (phase = 1 AND (result->>'inserted')::int IS DISTINCT FROM 1)
                  OR (phase = 2 AND (result->>'reused')::int IS DISTINCT FROM 1)
                THEN
                    RAISE EXCEPTION 'SYNTHETIC_ASSERT_WRITER';
                END IF;
                seen := seen + 1;
            END LOOP;
            IF seen <> 4 THEN
                RAISE EXCEPTION 'SYNTHETIC_ASSERT_SCOPE';
            END IF;
        END LOOP;

        IF (SELECT count(*) FROM public.dr_raw_observations
            WHERE payload_sha256 = encode(sha256(convert_to(body, 'UTF8')), 'hex')
              AND quality = 'UNVERIFIED' AND published_at IS NULL) <> 4
        THEN
            RAISE EXCEPTION 'SYNTHETIC_ASSERT_READBACK';
        END IF;
        RAISE EXCEPTION USING ERRCODE = 'Z9001', MESSAGE = 'EXPECTED_ROLLBACK';
    EXCEPTION WHEN SQLSTATE 'Z9001' THEN NULL;
    END;

    IF EXISTS (SELECT 1 FROM public.dr_ingestion_runs WHERE run_id = k)
      OR (SELECT count(*) FROM public.dr_raw_observations
          WHERE metric_code IN ('UST_3M', 'UST_2Y', 'UST_10Y', 'UST_30Y')) <> before_count
    THEN
        RAISE EXCEPTION 'SYNTHETIC_ASSERT_ROLLBACK';
    END IF;
END
$test$;
