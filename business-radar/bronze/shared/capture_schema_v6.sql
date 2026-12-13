-- Cumulative scope v6: preserve v5 and add only computed ETFIQ page storage.
ALTER TABLE investment_os_internal.br_bronze_capture_v1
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
    );
