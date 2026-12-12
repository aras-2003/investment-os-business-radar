-- Disposable fixture for the existing pg_net response contract, not production schema.
CREATE SCHEMA net;
CREATE TABLE net._http_response (
    id bigint PRIMARY KEY,
    status_code int,
    timed_out boolean,
    error_msg text,
    created timestamptz NOT NULL,
    content text
);
