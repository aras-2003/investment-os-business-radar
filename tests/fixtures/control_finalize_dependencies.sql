-- Dependency fixture for the existing managed response relation; isolated CI only.
CREATE TABLE net._http_response (
    id bigint PRIMARY KEY,
    status_code int,
    timed_out boolean,
    error_msg text,
    created timestamptz NOT NULL,
    content text
);
