-- TEST REHEARSAL ONLY. Never apply to shared or production schema.
-- Cumulative v8: preserve v7 and add only eight exact EODHD current listings.
ALTER TABLE p03_pkg_rehearsal.br_bronze_capture_v1
    DROP CONSTRAINT capture_source_scope,
    ADD CONSTRAINT capture_source_scope CHECK (
        (
            source_profile = 'US_TREASURY_STATIC'
            AND source_url = 'https://home.treasury.gov/sites/default/files/interest-rates/yield.xml'
            AND media_type IN ('application/xml', 'text/xml')
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 65536
        )
        OR (
            source_profile = 'DOL_CLAIMS_PDF'
            AND source_url ~ ('^https://www[.]dol[.]gov/sites/dolgov/files/OPA/newsreleases/ui-claims/'
                || '[0-9]{8}[.]pdf$')
            AND media_type = 'application/pdf'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 5 AND 1048576
            AND substring(body FROM 1 FOR 5) = decode('255044462d', 'hex')
        )
        OR (
            source_profile = 'BLS_EMP_HISTORY_V1'
            AND source_url = 'https://api.bls.gov/publicAPI/v1/timeseries/data/'
            AND media_type = 'application/json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 262144
        )
        OR (
            source_profile = 'NBP_FX_HISTORY_API_V1'
            AND source_url IN (
                'https://api.nbp.pl/api/exchangerates/tables/a/2024-12-12/2025-03-14/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2025-03-15/2025-06-15/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2025-06-16/2025-09-16/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2025-09-17/2025-12-18/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2025-12-19/2026-03-21/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2026-03-22/2026-06-22/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2026-06-23/2026-09-23/?format=json',
                'https://api.nbp.pl/api/exchangerates/tables/a/2026-09-24/2026-12-11/?format=json'
            )
            AND media_type = 'application/json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 524288
        )
        OR (
            source_profile = 'NBP_FX_HISTORY_CSV_V1'
            AND source_url IN (
                'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2024.csv',
                'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2025.csv',
                'https://static.nbp.pl/dane/kursy/Archiwum/archiwum_tab_a_2026.csv'
            )
            AND media_type = 'text/csv'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 524288
        )
        OR (
            source_profile = 'BLS_EMP_CURRENT_V1'
            AND source_url = 'https://api.bls.gov/publicAPI/v1/timeseries/data/'
            AND media_type = 'application/json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 100 AND 200000
        )
        OR (
            source_profile = 'NBP_FX_DAILY_API_V1'
            AND source_url ~ '^https://api[.]nbp[.]pl/api/exchangerates/tables/a/[0-9]{4}-[0-9]{2}-[0-9]{2}/'
                '[0-9]{4}-[0-9]{2}-[0-9]{2}/[?]format=json$'
            AND split_part(source_url,'/',8) = split_part(source_url,'/',9)
            AND media_type = 'application/json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 65536
        )
        OR (
            source_profile = 'NBP_FX_DAILY_HTML_V1'
            AND source_url = 'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/'
            AND media_type = 'text/html'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 524288
        )
        OR (
            source_profile = 'ETFIQ_COMPUTED_PAGE_V1'
            AND source_url IN (
                'https://etfiq.com/markets/sectors/',
                'https://etfiq.com/markets/',
                'https://etfiq.com/funds/rsp/technical/',
                'https://etfiq.com/funds/spy/technical/'
            )
            AND media_type = 'application/vnd.br.etfiq-computed+json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 65536
        )
        OR (
            source_profile = 'DOL_CLAIMS_HISTORY_PDF_V1'
            AND media_type = 'application/pdf'
            AND parser_version = '1.0.0'
            AND substring(body FROM 1 FOR 5) = decode('255044462d', 'hex')
            AND (source_url, octet_length(body), encode(sha256(body), 'hex')) IN (
                ('https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20251562.pdf', 472088,
                    '9519c724f07799e457a496a85d187d99d124a85426a58e1f8162781e584bc0b3'),
                ('https://www.dol.gov/sites/dolgov/files/OPA/newsreleases/ui-claims/20261749.pdf', 538195,
                    '53b00b0e889c7db8c832ac4fb0455567d97e142abada1cf2064ce9e7f4e92a3a')
            )
        )
        OR (
            source_profile = 'EODHD_CURRENT_EOD_V1'
            AND source_url ~ ('^https://eodhd[.]com/api/eod/'
                ||'((EIMI|IUIT|IWDA|SMH|WSML|XDWT)[.]LSE|(CLD|DIG)[.]WAR)[?]from=')
            AND source_url = 'https://eodhd.com/api/eod/'||split_part(split_part(source_url,'/api/eod/',2),'?',1)
                ||'?from='||to_char((retrieved_at AT TIME ZONE 'UTC')::date-365,'YYYY-MM-DD')
                ||'&to='||to_char((retrieved_at AT TIME ZONE 'UTC')::date-1,'YYYY-MM-DD')
                ||'&period=d&order=a&fmt=json'
            AND isfinite(retrieved_at) AND isfinite(recorded_at)
            AND media_type = 'application/json'
            AND parser_version = '1.0.0'
            AND octet_length(body) BETWEEN 1 AND 1048576
        )
        OR (
            source_profile = 'SEC_DAILY_INDEX_TEXT_V1'
            AND source_url ~ (
                '^https://www[.]sec[.]gov/Archives/edgar/daily-index/'
                || '[0-9]{4}/QTR[1-4]/master[.][0-9]{8}[.]idx$'
            )
            AND media_type = 'text/plain' AND parser_version = '1.0.0'
            AND isfinite(retrieved_at) AND isfinite(recorded_at)
            AND octet_length(body) BETWEEN 1000 AND 15000000
        )
    );
