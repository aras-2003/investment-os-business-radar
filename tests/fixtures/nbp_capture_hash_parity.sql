-- Synthetic test vectors with independently calculated UTF8 MD5 expectations.
-- No source payloads, network access or persistence.

DO $$
DECLARE
    cases bigint;
    mismatches bigint;
    vector_failures bigint;
BEGIN
    IF current_setting('server_encoding') <> 'UTF8' THEN
        RAISE EXCEPTION 'Capture fingerprint requires UTF8 database';
    END IF;

    WITH vectors(content, expected) AS (
        VALUES
            (NULL::text, NULL::text),
            ('', 'd41d8cd98f00b204e9800998ecf8427e'),
            ('abc', '900150983cd24fb0d6963f7d28e17f72'),
            ('abc ', '28a53e303da9f5742476fd6b62434540'),
            (E'abc\n', '0bee89b07a248e27c83fc3d5951213c1'),
            (E'abc\r\n', 'c13b6afecf97ea6b38d21a8f5167fa1e'),
            ('<synthetic>1</synthetic>', '2fa439a2f025ce0637496f6b4d8e7fa5'),
            ('{"example":1}', 'df2dbcbfeae702d07c17aae879247083'),
            (U&'\017C\00F3\0142\0107', 'c48d1fc5c77638bda0e045b39e973e13'),
            (U&'\00E9', '66ddcd97cfdeabb2f6fb8a999b4bc76f'),
            (U&'e\0301', '5526861fbb1e71a1bda6ac364310a807'),
            (repeat('x', 65536), '598bf98d5c865461aef3eaa8d95a0fd9')
    ),
    measured AS (
        SELECT
            content,
            expected,
            md5(content) AS legacy_hash,
            investment_os_internal.br_bronze_nbp_capture_hash_v1(content) AS actual
        FROM vectors
    ),
    paired AS (
        SELECT
            h.actual IS DISTINCT FROM h.legacy_hash
                OR a.actual IS DISTINCT FROM a.legacy_hash AS mismatch
        FROM measured AS h
        CROSS JOIN measured AS a
    )
    SELECT
        (SELECT COUNT(*) FROM paired),
        (SELECT COUNT(*) FROM paired WHERE mismatch),
        (SELECT COUNT(*) FROM measured WHERE actual IS DISTINCT FROM expected)
    INTO cases, mismatches, vector_failures;

    IF cases <> 144 OR mismatches <> 0 OR vector_failures <> 0 THEN
        RAISE EXCEPTION 'Capture parity failed: %, %, %', cases, mismatches, vector_failures;
    END IF;
    RAISE NOTICE 'PASS: capture legacy parity 144 pairs, 12 known vectors, zero mismatches';
END
$$;

DO $$
DECLARE
    signature regprocedure := 'investment_os_internal.br_bronze_nbp_capture_hash_v1(text)'::regprocedure;
BEGIN
    IF has_function_privilege('anon', signature::oid, 'EXECUTE')
        OR has_function_privilege('authenticated', signature::oid, 'EXECUTE')
        OR has_function_privilege('service_role', signature::oid, 'EXECUTE') THEN
        RAISE EXCEPTION 'Unexpected API role EXECUTE privilege';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_proc
        WHERE oid = signature::oid AND provolatile = 'i' AND NOT prosecdef AND proisstrict
    ) THEN
        RAISE EXCEPTION 'Unexpected function contract';
    END IF;
    RAISE NOTICE 'PASS: capture function immutable strict invoker, ACL';
END
$$;

SELECT
    'PASS' AS status,
    144 AS parity_pairs,
    12 AS known_vectors,
    0 AS mismatches,
    md5(pg_get_functiondef(
        'investment_os_internal.br_bronze_nbp_capture_hash_v1(text)'::regprocedure
    )) AS definition_hash;
