-- Synthetic PostgreSQL checks only. The caller opens the transaction.

DO $$
BEGIN
    IF current_setting('server_version_num')::integer / 10000 <> 17 THEN
        RAISE EXCEPTION 'Expected PostgreSQL 17';
    END IF;
    IF public.example_ratio(10, 4) IS DISTINCT FROM 2.5::numeric
        OR public.example_ratio(10, 0) IS NOT NULL
        OR public.example_ratio(NULL, 4) IS NOT NULL
        OR public.example_ratio(10, 4) IS DISTINCT FROM public.example_ratio(10, 4) THEN
        RAISE EXCEPTION 'Synthetic ratio contract failed';
    END IF;
    RAISE NOTICE 'PASS: PostgreSQL major, numeric ratio, null/zero handling, replay';
END
$$;

CREATE SCHEMA ci_example;

CREATE TABLE ci_example.observation (
    entity_id integer NOT NULL,
    observed_on date NOT NULL,
    known_at timestamptz NOT NULL,
    revision integer NOT NULL,
    amount numeric NOT NULL,
    PRIMARY KEY (entity_id, observed_on, revision)
);

INSERT INTO ci_example.observation
    (entity_id, observed_on, known_at, revision, amount)
VALUES
    (1, '2026-01-01', '2026-01-02T00:00:00Z', 1, 100),
    (1, '2026-01-01', '2026-01-10T00:00:00Z', 2, 120),
    (2, '2026-01-01', '2026-01-02T00:00:00Z', 1, 200);

INSERT INTO ci_example.observation
    (entity_id, observed_on, known_at, revision, amount)
VALUES
    (1, '2026-01-01', '2026-01-02T00:00:00Z', 1, 100)
ON CONFLICT DO NOTHING;

DO $$
DECLARE
    selected_amount numeric;
BEGIN
    SELECT amount
    INTO selected_amount
    FROM ci_example.observation
    WHERE entity_id = 1
        AND observed_on = DATE '2026-01-01'
        AND known_at <= TIMESTAMPTZ '2026-01-05T00:00:00Z'
    ORDER BY revision DESC
    LIMIT 1;

    IF selected_amount IS DISTINCT FROM 100::numeric
        OR (SELECT COUNT(*) FROM ci_example.observation) <> 3 THEN
        RAISE EXCEPTION 'Synthetic PIT or idempotency contract failed';
    END IF;

    SELECT amount
    INTO selected_amount
    FROM ci_example.observation
    WHERE entity_id = 1
        AND observed_on = DATE '2026-01-01'
        AND known_at <= TIMESTAMPTZ '2026-01-11T00:00:00Z'
    ORDER BY revision DESC
    LIMIT 1;

    IF selected_amount IS DISTINCT FROM 120::numeric THEN
        RAISE EXCEPTION 'Synthetic revision contract failed';
    END IF;

    RAISE NOTICE 'PASS: PIT, later revision, duplicate insert isolation';
END
$$;

CREATE ROLE ci_example_reader NOLOGIN;
GRANT USAGE ON SCHEMA ci_example TO ci_example_reader;
GRANT SELECT ON ci_example.observation TO ci_example_reader;

ALTER TABLE ci_example.observation ENABLE ROW LEVEL SECURITY;

CREATE POLICY example_read
ON ci_example.observation
FOR SELECT
TO ci_example_reader
USING (entity_id = 1);

SET LOCAL ROLE ci_example_reader;

DO $$
BEGIN
    IF (SELECT COUNT(*) FROM ci_example.observation) <> 2 THEN
        RAISE EXCEPTION 'Synthetic RLS contract failed';
    END IF;

    BEGIN
        DELETE FROM ci_example.observation;
        RAISE EXCEPTION 'Unexpected write permission';
    EXCEPTION
        WHEN insufficient_privilege THEN
            NULL;
    END;

    RAISE NOTICE 'PASS: RLS read filter, denied write';
END
$$;

RESET ROLE;
ROLLBACK;

DO $$
BEGIN
    IF to_regnamespace('ci_example') IS NOT NULL
        OR to_regprocedure('public.example_ratio(numeric,numeric)') IS NOT NULL
        OR EXISTS (
            SELECT 1
            FROM pg_roles
            WHERE rolname = 'ci_example_reader'
        ) THEN
        RAISE EXCEPTION 'Synthetic rollback failed';
    END IF;
    RAISE NOTICE 'PASS: rollback removed schema, function and role';
END
$$;
