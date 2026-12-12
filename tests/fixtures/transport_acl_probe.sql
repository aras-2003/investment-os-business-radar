-- Read-only catalog evidence. Never execute an HTTP function or output payloads.
WITH denied AS (
    SELECT oid, rolname
    FROM pg_roles
    WHERE rolname IN ('anon', 'authenticated', 'authenticator', 'service_role')
),
reachable AS (
    SELECT DISTINCT d.oid AS origin, r.oid AS effective_role
    FROM denied d
    CROSS JOIN pg_roles r
    WHERE d.oid = r.oid OR pg_has_role(d.oid, r.oid, 'SET')
),
net_schema AS (
    SELECT oid FROM pg_namespace WHERE nspname = 'net'
),
net_relations AS (
    SELECT c.oid, c.relkind
    FROM pg_class c JOIN net_schema n ON c.relnamespace = n.oid
    WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
),
net_routines AS (
    SELECT p.oid FROM pg_proc p JOIN net_schema n ON p.pronamespace = n.oid
),
http_routines AS (
    SELECT DISTINCT p.oid
    FROM pg_proc p
    JOIN pg_depend d ON d.classid = 'pg_proc'::regclass AND d.objid = p.oid
        AND d.refclassid = 'pg_extension'::regclass AND d.deptype = 'e'
    JOIN pg_extension e ON e.oid = d.refobjid AND e.extname = 'http'
),
violations AS (
    SELECT r.origin FROM reachable r CROSS JOIN net_schema n
    WHERE has_schema_privilege(r.effective_role, n.oid, 'USAGE,CREATE')
    UNION
    SELECT r.origin FROM reachable r CROSS JOIN net_routines p
    WHERE has_function_privilege(r.effective_role, p.oid, 'EXECUTE')
    UNION
    SELECT r.origin FROM reachable r CROSS JOIN net_relations c
    WHERE CASE WHEN c.relkind = 'S' THEN
        has_sequence_privilege(r.effective_role, c.oid, 'USAGE,SELECT,UPDATE')
        ELSE has_table_privilege(
            r.effective_role, c.oid, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER,MAINTAIN'
        ) OR has_any_column_privilege(r.effective_role, c.oid, 'SELECT,INSERT,UPDATE,REFERENCES')
        END
    UNION
    SELECT r.origin FROM reachable r CROSS JOIN pg_roles p
    WHERE p.oid = r.effective_role AND (p.rolsuper OR p.rolname IN ('postgres', 'supabase_admin'))
),
http_violations AS (
    SELECT DISTINCT r.origin
    FROM reachable r CROSS JOIN http_routines p
    WHERE has_function_privilege(r.effective_role, p.oid, 'EXECUTE')
),
objects AS (
    SELECT to_regnamespace('net') AS schema_id,
        to_regprocedure('net.http_get(text,jsonb,jsonb,integer)') AS get_id,
        to_regclass('net.http_request_queue') AS queue_id,
        to_regclass('net._http_response') AS response_id,
        to_regclass('net.http_request_queue_id_seq') AS sequence_id
),
summary AS (
    SELECT
        (SELECT COUNT(*) FROM denied) AS roles_checked,
        (SELECT COUNT(*) FROM violations) AS net_roles_with_access,
        (SELECT COUNT(*) FROM http_violations) AS http_roles_with_access,
        (SELECT COUNT(*) FROM http_routines) AS http_routines_checked,
        COALESCE(
            has_schema_privilege('postgres', schema_id, 'USAGE')
            AND has_function_privilege('postgres', get_id, 'EXECUTE')
            AND has_table_privilege('postgres', queue_id, 'INSERT')
            AND has_table_privilege('postgres', response_id, 'SELECT')
            AND has_sequence_privilege('postgres', sequence_id, 'USAGE'),
            FALSE
        ) AS worker_minimum_access,
        schema_id IS NOT NULL AND get_id IS NOT NULL AND queue_id IS NOT NULL
            AND response_id IS NOT NULL AND sequence_id IS NOT NULL AS dependencies_present
    FROM objects
)
SELECT CASE
        WHEN roles_checked <> 4 OR NOT dependencies_present THEN 'UNVERIFIED'
        WHEN NOT worker_minimum_access OR net_roles_with_access <> 0 OR http_roles_with_access <> 0
            THEN 'BLOCKED'
        ELSE 'PASS'
    END AS status,
    roles_checked, net_roles_with_access, http_roles_with_access,
    http_routines_checked, worker_minimum_access, dependencies_present
FROM summary;
