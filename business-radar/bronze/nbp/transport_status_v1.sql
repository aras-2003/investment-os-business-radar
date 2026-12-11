-- BR-B-NBP-01: isolated transport decision extracted from the existing NBP worker.
-- No network, data access, writes, wall-clock lookup or business calculation.

CREATE SCHEMA IF NOT EXISTS investment_os_internal;

CREATE FUNCTION investment_os_internal.br_bronze_nbp_transport_status_v1(
    p_html_received boolean,
    p_api_received boolean,
    p_elapsed_seconds numeric,
    p_html_status integer,
    p_api_status integer,
    p_html_timeout boolean,
    p_api_timeout boolean,
    p_html_error boolean,
    p_api_error boolean
)
RETURNS text
LANGUAGE sql
IMMUTABLE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
    SELECT CASE
               WHEN (NOT p_html_received OR NOT p_api_received) AND p_elapsed_seconds < 600
                   THEN 'PENDING_HTTP'
               WHEN p_html_status IS DISTINCT FROM 200
                   OR p_api_status IS DISTINCT FROM 200
                   OR COALESCE(p_html_timeout, FALSE)
                   OR COALESCE(p_api_timeout, FALSE)
                   OR p_html_error
                   OR p_api_error
                   THEN 'SOURCE_UNAVAILABLE'
               ELSE 'READY'
           END
$$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_nbp_transport_status_v1(
    boolean, boolean, numeric, integer, integer, boolean, boolean, boolean, boolean
) FROM PUBLIC, anon, authenticated, service_role;
