-- Private read-only export. Pass schemas as a JSON array with psql -v.
-- The output contains private function identities and hashes. Never commit it.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;

WITH selected_schemas AS (
    SELECT DISTINCT value AS schema_name
    FROM jsonb_array_elements_text(:'schemas'::jsonb)
),
definitions AS (
    SELECT
        n.nspname AS schema_name,
        p.proname AS function_name,
        pg_get_function_identity_arguments(p.oid) AS identity_args,
        l.lanname AS language,
        encode(sha256(convert_to(pg_get_functiondef(p.oid), 'UTF8')), 'hex') AS definition_sha256
    FROM pg_proc AS p
    JOIN pg_namespace AS n ON n.oid = p.pronamespace
    JOIN pg_language AS l ON l.oid = p.prolang
    JOIN selected_schemas AS s ON s.schema_name = n.nspname
    WHERE p.prokind = 'f'
        AND l.lanname IN ('sql', 'plpgsql')
        AND NOT EXISTS (
            SELECT 1
            FROM pg_depend AS d
            WHERE d.classid = 'pg_proc'::regclass
                AND d.objid = p.oid
                AND d.deptype = 'e'
        )
)
SELECT jsonb_build_object(
    'manifest_version', 1,
    'server_version_num', current_setting('server_version_num')::integer,
    'schemas', (
        SELECT jsonb_agg(schema_name ORDER BY schema_name)
        FROM selected_schemas
    ),
    'functions', coalesce(
        (
            SELECT jsonb_agg(to_jsonb(d) ORDER BY schema_name, function_name, identity_args)
            FROM definitions AS d
        ),
        '[]'::jsonb
    )
);
COMMIT;
