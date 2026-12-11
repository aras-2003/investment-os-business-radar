-- Disposable qualification schema, not a production migration.
CREATE SCHEMA ci_transport;

CREATE TABLE ci_transport.attempt (
    slot_id bigint PRIMARY KEY,
    day_id integer NOT NULL,
    mode text NOT NULL CHECK (mode IN ('DUE', 'SMOKE'))
);

CREATE TABLE ci_transport.request (
    slot_id bigint NOT NULL REFERENCES ci_transport.attempt(slot_id),
    response_role text NOT NULL CHECK (response_role IN ('HTML', 'API')),
    timeout_ms integer NOT NULL,
    PRIMARY KEY (slot_id, response_role),
    CONSTRAINT transport_timeout CHECK (timeout_ms = 15000)
);

ALTER TABLE ci_transport.attempt ENABLE ROW LEVEL SECURITY;
ALTER TABLE ci_transport.request ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON SCHEMA ci_transport FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON ALL TABLES IN SCHEMA ci_transport FROM PUBLIC, anon, authenticated, service_role;
