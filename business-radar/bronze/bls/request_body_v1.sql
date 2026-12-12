-- BR-B-BLS-01: fixed credential-free BLS API v1 request body.

CREATE SCHEMA IF NOT EXISTS investment_os_internal;

CREATE FUNCTION investment_os_internal.br_bronze_bls_request_body_v1(
    p_period date
)
RETURNS jsonb
LANGUAGE sql
IMMUTABLE
STRICT
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
    SELECT '{"seriesid":["LNS14000000","CES0000000001"]}'::jsonb
         || pg_catalog.jsonb_build_object('startyear', (EXTRACT(year FROM p_period - INTERVAL '3 months'))::int::text,
                                          'endyear', (EXTRACT(year FROM p_period))::int::text)
$$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_bls_request_body_v1(date)
FROM PUBLIC, anon, authenticated, service_role;
