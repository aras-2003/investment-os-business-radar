-- Synthetic bytes only; all historical URLs and both media types are exact.
DO $test$
<<probe>>
DECLARE
    body bytea := convert_to('{"synthetic":true}', 'UTF8');
    retrieved timestamptz := TIMESTAMPTZ '2024-01-18 15:00:00+00';
    api_url text := 'https://api.nbp.pl/api/exchangerates/tables/a/2024-12-12/2025-03-14/?format=json';
    csv_url text := 'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2024.csv';
    first_id uuid;
    repeated_id uuid;
    before_rows bigint;
    scenario record;
    rejected boolean;
BEGIN
    IF NOT (SELECT relrowsecurity FROM pg_class
        WHERE oid = 'investment_os_internal.br_bronze_capture_v1'::regclass)
       OR EXISTS (
           SELECT 1 FROM pg_roles WHERE rolname IN ('anon', 'authenticated', 'service_role')
             AND (has_table_privilege(oid, 'investment_os_internal.br_bronze_capture_v1',
                    'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                  OR has_any_column_privilege(oid, 'investment_os_internal.br_bronze_capture_v1',
                    'SELECT,INSERT,UPDATE,REFERENCES'))
       )
    THEN RAISE EXCEPTION 'NBP_BRONZE_ACL'; END IF;
    IF (SELECT count(DISTINCT source_profile) FROM investment_os_internal.br_bronze_capture_v1
        WHERE source_profile IN ('US_TREASURY_STATIC', 'DOL_CLAIMS_PDF', 'BLS_EMP_HISTORY_V1')) <> 3
    THEN RAISE EXCEPTION 'NBP_PRIOR_PROFILES_MISSING'; END IF;
    SELECT count(*) INTO before_rows FROM investment_os_internal.br_bronze_capture_v1;
    FOR scenario IN SELECT * FROM (VALUES
        ('NBP_FX_HISTORY_API_V1', 'https://api.nbp.pl/api/exchangerates/tables/a/2024-12-12/2025-03-14/?format=json',
            'application/json', 1),
        ('NBP_FX_HISTORY_API_V1', 'https://api.nbp.pl/api/exchangerates/tables/a/2025-03-15/2025-06-15/?format=json',
            'application/json', 2),
        ('NBP_FX_HISTORY_API_V1', 'https://api.nbp.pl/api/exchangerates/tables/a/2025-06-16/2025-09-16/?format=json',
            'application/json', 3),
        ('NBP_FX_HISTORY_API_V1', 'https://api.nbp.pl/api/exchangerates/tables/a/2025-09-17/2025-12-18/?format=json',
            'application/json', 4),
        ('NBP_FX_HISTORY_API_V1', 'https://api.nbp.pl/api/exchangerates/tables/a/2025-12-19/2026-03-21/?format=json',
            'application/json', 5),
        ('NBP_FX_HISTORY_API_V1', 'https://api.nbp.pl/api/exchangerates/tables/a/2026-03-22/2026-06-22/?format=json',
            'application/json', 6),
        ('NBP_FX_HISTORY_API_V1', 'https://api.nbp.pl/api/exchangerates/tables/a/2026-06-23/2026-09-23/?format=json',
            'application/json', 7),
        ('NBP_FX_HISTORY_API_V1', 'https://api.nbp.pl/api/exchangerates/tables/a/2026-09-24/2026-12-11/?format=json',
            'application/json', 8),
        ('NBP_FX_HISTORY_CSV_V1', 'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2024.csv',
            'text/csv', 9),
        ('NBP_FX_HISTORY_CSV_V1', 'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2025.csv',
            'text/csv', 10),
        ('NBP_FX_HISTORY_CSV_V1', 'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2026.csv',
            'text/csv', 11)
    ) AS cases(profile, endpoint, media, n)
    LOOP
        INSERT INTO investment_os_internal.br_bronze_capture_v1
            (source_profile, source_url, retrieved_at, media_type, parser_version, body)
        VALUES (scenario.profile, scenario.endpoint, retrieved, scenario.media, '1.0.0',
            convert_to('synthetic-' || scenario.n, 'UTF8'));
    END LOOP;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES ('NBP_FX_HISTORY_API_V1', api_url, retrieved, 'application/json', '1.0.0', body)
    RETURNING capture_id INTO first_id;
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile, source_url, retrieved_at, media_type, parser_version, body)
    VALUES ('NBP_FX_HISTORY_API_V1', api_url, retrieved + interval '1 day',
        'application/json', '1.0.0', body)
    ON CONFLICT (source_profile, body_sha256) DO NOTHING;
    SELECT capture_id INTO STRICT repeated_id FROM investment_os_internal.br_bronze_capture_v1
    WHERE source_profile = 'NBP_FX_HISTORY_API_V1'
      AND body_sha256 = encode(sha256(probe.body), 'hex') AND retrieved_at = retrieved;
    IF repeated_id IS DISTINCT FROM first_id THEN RAISE EXCEPTION 'NBP_BRONZE_REPLAY'; END IF;
    FOR scenario IN SELECT * FROM (VALUES
        ('NBP_FX_HISTORY_API_V1', api_url || '&extra=1', 'application/json', '1.0.0', body),
        ('NBP_FX_HISTORY_API_V1', replace(api_url, '2024-12-12', '2024-12-11'),
            'application/json', '1.0.0', body),
        ('NBP_FX_HISTORY_API_V1', csv_url, 'application/json', '1.0.0', body),
        ('NBP_FX_HISTORY_CSV_V1', csv_url, 'application/json', '1.0.0', body),
        ('NBP_FX_HISTORY_CSV_V1', replace(csv_url, '2024.csv', '2023.csv'), 'text/csv', '1.0.0', body),
        ('NBP_FX_HISTORY_API_V1', api_url, 'application/json', '2.0.0', body),
        ('NBP_FX_HISTORY_API_V1', api_url, 'application/json', '1.0.0', ''::bytea),
        ('NBP_FX_HISTORY_API_V1', api_url, 'application/json', '1.0.0',
            convert_to(repeat('x', 524289), 'UTF8'))
    ) AS cases(profile, endpoint, media, version, bytes)
    LOOP
        rejected := false;
        BEGIN
            INSERT INTO investment_os_internal.br_bronze_capture_v1
                (source_profile, source_url, retrieved_at, media_type, parser_version, body)
            VALUES (scenario.profile, scenario.endpoint, retrieved, scenario.media,
                scenario.version, scenario.bytes);
        EXCEPTION WHEN check_violation THEN rejected := true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'NBP_BRONZE_SCOPE_REJECT'; END IF;
    END LOOP;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1) <> before_rows + 12 THEN
        RAISE EXCEPTION 'NBP_BRONZE_PARTIAL_WRITE';
    END IF;
END;
$test$;
