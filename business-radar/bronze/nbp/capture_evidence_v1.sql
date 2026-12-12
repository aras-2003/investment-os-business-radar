-- Completed response evidence; no payload retention or data qualification.
CREATE SCHEMA IF NOT EXISTS investment_os_internal;

CREATE FUNCTION investment_os_internal.br_bronze_nbp_capture_evidence_v1(
    p_transport_status text,
    p_html_request_id bigint,
    p_api_request_id bigint,
    p_dispatched_at timestamptz,
    p_finished_at timestamptz,
    p_html_status integer,
    p_api_status integer,
    p_html_body text,
    p_api_body text
)
RETURNS TABLE (
    transport_status text,
    html_request_id bigint,
    api_request_id bigint,
    dispatched_at timestamptz,
    finished_at timestamptz,
    html_status integer,
    api_status integer,
    html_hash text,
    api_hash text
)
LANGUAGE sql
IMMUTABLE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
    SELECT p_transport_status,
           p_html_request_id,
           p_api_request_id,
           p_dispatched_at,
           p_finished_at,
           p_html_status,
           p_api_status,
           investment_os_internal.br_bronze_nbp_capture_hash_v1(p_html_body),
           investment_os_internal.br_bronze_nbp_capture_hash_v1(p_api_body)
    WHERE p_transport_status IN ('READY', 'SOURCE_UNAVAILABLE')
      AND p_html_request_id > 0
      AND p_api_request_id > 0
      AND p_html_request_id <> p_api_request_id
      AND p_finished_at >= p_dispatched_at
      AND (p_transport_status <> 'READY' OR (p_html_status = 200 AND p_api_status = 200))
$$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_nbp_capture_evidence_v1(
    text, bigint, bigint, timestamptz, timestamptz, integer, integer, text, text
) FROM PUBLIC, anon, authenticated, service_role;
