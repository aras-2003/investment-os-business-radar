-- Offline-only test double. No extension, credentials, or network access.
CREATE SCHEMA net;
CREATE SCHEMA radar_runtime;

CREATE TABLE net.mock_queue (
    request_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    url text NOT NULL,
    timeout_ms integer NOT NULL,
    CONSTRAINT adapter_timeout CHECK (timeout_ms = 15000)
);

CREATE TABLE radar_runtime.nbp_fetch_log (
    slot_at timestamptz PRIMARY KEY,
    mode text NOT NULL CHECK (mode IN ('SMOKE', 'DUE')),
    html_request_id bigint NOT NULL UNIQUE,
    api_request_id bigint NOT NULL UNIQUE,
    dispatched_at timestamptz NOT NULL DEFAULT current_setting('ci_adapter.as_of')::timestamptz,
    status text NOT NULL CHECK (status = 'REQUESTED'),
    occurrence_id bigint,
    run_key text UNIQUE,
    CONSTRAINT adapter_log_failure CHECK (occurrence_id IS DISTINCT FROM 999)
);

CREATE FUNCTION net.http_get(
    url text,
    params jsonb DEFAULT '{}'::jsonb,
    headers jsonb DEFAULT '{}'::jsonb,
    timeout_milliseconds integer DEFAULT 2000
)
RETURNS bigint
LANGUAGE sql
VOLATILE
SECURITY INVOKER
SET search_path = pg_catalog
AS $$
    INSERT INTO net.mock_queue (url, timeout_ms)
    VALUES (
        $1,
        CASE
            WHEN $1 LIKE 'https://api.nbp.pl/%'
                AND current_setting('ci_adapter.fail_second', TRUE) = 'true'
                THEN 0
            ELSE $4
        END
    )
    RETURNING request_id
$$;

ALTER TABLE net.mock_queue ENABLE ROW LEVEL SECURITY;
ALTER TABLE radar_runtime.nbp_fetch_log ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON SCHEMA net, radar_runtime FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON ALL TABLES IN SCHEMA net, radar_runtime FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA net FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON FUNCTION net.http_get(text, jsonb, jsonb, integer)
FROM PUBLIC, anon, authenticated, service_role;
