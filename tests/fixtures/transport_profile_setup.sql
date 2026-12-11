-- Disposable qualification schema, not a production migration.
CREATE SCHEMA ci_transport;

CREATE TABLE ci_transport.request (
    request_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slot_id bigint NOT NULL,
    response_role text NOT NULL CHECK (response_role IN ('HTML', 'API')),
    timeout_ms integer NOT NULL,
    UNIQUE (slot_id, response_role),
    CONSTRAINT transport_timeout CHECK (timeout_ms = 15000)
);

CREATE TABLE ci_transport.attempt (
    slot_id bigint PRIMARY KEY,
    day_id integer NOT NULL,
    mode text NOT NULL,
    html_request_id bigint NOT NULL REFERENCES ci_transport.request(request_id),
    api_request_id bigint NOT NULL REFERENCES ci_transport.request(request_id),
    CONSTRAINT transport_mode CHECK (mode IN ('DUE', 'SMOKE')),
    CHECK (html_request_id <> api_request_id)
);

ALTER TABLE ci_transport.request
ADD FOREIGN KEY (slot_id) REFERENCES ci_transport.attempt(slot_id)
DEFERRABLE INITIALLY DEFERRED;

ALTER TABLE ci_transport.attempt ENABLE ROW LEVEL SECURITY;
ALTER TABLE ci_transport.request ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON SCHEMA ci_transport FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON ALL TABLES IN SCHEMA ci_transport FROM PUBLIC, anon, authenticated, service_role;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA ci_transport FROM PUBLIC, anon, authenticated, service_role;
