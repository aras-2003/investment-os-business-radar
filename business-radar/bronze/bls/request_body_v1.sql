-- BR-B-BLS-01: fixed credential-free BLS API v1 request body.

CREATE SCHEMA IF NOT EXISTS investment_os_internal;

CREATE FUNCTION investment_os_internal.br_bronze_bls_request_body_v1(
    d date
)
RETURNS jsonb
LANGUAGE sql
IMMUTABLE
STRICT
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
SELECT pg_catalog.jsonb_build_object('seriesid'
                                   , CAST('["LNS14000000","CES0000000001"]' AS jsonb)
                                   , 'startyear'
                                   , CAST(CAST(EXTRACT(YEAR FROM d - CAST('3 months' AS interval)) AS integer) AS text)
                                   , 'endyear'
                                   , CAST(CAST(EXTRACT(YEAR FROM d) AS integer) AS text))
$$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_bls_request_body_v1(date)
FROM PUBLIC, anon, authenticated, service_role;
