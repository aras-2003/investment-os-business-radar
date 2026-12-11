-- BR-B-NBP-03A: reproduce the legacy response-text fingerprint.

CREATE SCHEMA IF NOT EXISTS investment_os_internal;

CREATE FUNCTION investment_os_internal.br_bronze_nbp_capture_hash_v1(
    p_content text
)
RETURNS text
LANGUAGE sql
IMMUTABLE
STRICT
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
    SELECT pg_catalog.md5(p_content)
$$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_nbp_capture_hash_v1(text)
FROM PUBLIC, anon, authenticated, service_role;
