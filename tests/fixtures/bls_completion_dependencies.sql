-- Offline-only relations; never install in production.
CREATE TABLE bls_fixture.attempt (
    run_key text PRIMARY KEY, release_date date NOT NULL, period_end date NOT NULL,
    request_id bigint UNIQUE NOT NULL, dispatched_at timestamptz NOT NULL,
    status text NOT NULL DEFAULT 'REQUESTED', response_hash text, reason text
);
CREATE TABLE bls_fixture.response (
    request_id bigint PRIMARY KEY, received_at timestamptz NOT NULL,
    http_status int, timed_out boolean, error_msg text, body text
);
CREATE TABLE bls_fixture.occurrence (
    release_date date NOT NULL,
    code text NOT NULL CHECK (code IN ('PAYROLL_LEVEL', 'PAYROLL_CHANGE', 'UNEMP_RATE')),
    approved boolean NOT NULL DEFAULT true, status text NOT NULL DEFAULT 'DUE',
    PRIMARY KEY (release_date, code)
);
CREATE TABLE bls_fixture.fact (
    release_date date NOT NULL, code text NOT NULL, period_end date NOT NULL,
    value numeric NOT NULL, first_observed_at timestamptz NOT NULL, evidence_hash text NOT NULL,
    PRIMARY KEY (release_date, code, period_end)
);
CREATE TABLE bls_fixture.receipt (
    run_key text NOT NULL REFERENCES bls_fixture.attempt,
    code text NOT NULL, status text NOT NULL, row_count int NOT NULL,
    PRIMARY KEY (run_key, code)
);
ALTER TABLE bls_fixture.attempt ENABLE ROW LEVEL SECURITY;
ALTER TABLE bls_fixture.response ENABLE ROW LEVEL SECURITY;
ALTER TABLE bls_fixture.occurrence ENABLE ROW LEVEL SECURITY;
ALTER TABLE bls_fixture.fact ENABLE ROW LEVEL SECURITY;
ALTER TABLE bls_fixture.receipt ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON ALL TABLES IN SCHEMA bls_fixture FROM PUBLIC, anon, authenticated, service_role;
