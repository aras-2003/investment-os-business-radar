-- BR-B-NBP-02: classify a proposed dispatch; do not make a request.

CREATE SCHEMA IF NOT EXISTS investment_os_internal;

CREATE FUNCTION investment_os_internal.br_bronze_nbp_dispatch_status_v1(
    p_authorized boolean,
    p_smoke_requested boolean,
    p_smoke_exists boolean,
    p_slot_attempted boolean,
    p_daily_attempts bigint,
    p_due_exists boolean
)
RETURNS text
LANGUAGE sql
IMMUTABLE
STRICT
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
    SELECT CASE
             WHEN p_daily_attempts < 0
               THEN 'INVALID_INPUT'
             WHEN NOT p_authorized
               THEN 'BLOCKED_SOURCE_APPROVAL'
             WHEN p_smoke_requested AND NOT p_smoke_exists
               THEN 'REQUEST_SMOKE'
             WHEN p_slot_attempted
               THEN 'SLOT_ALREADY_ATTEMPTED'
             WHEN p_daily_attempts >= 2
               THEN 'DAILY_REQUEST_CAP'
             WHEN NOT p_due_exists
               THEN 'NOT_DUE'
             ELSE 'REQUEST_DUE'
           END
$$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_nbp_dispatch_status_v1(
    boolean, boolean, boolean, boolean, bigint, boolean
) FROM PUBLIC, anon, authenticated, service_role;
