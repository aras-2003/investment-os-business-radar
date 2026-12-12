-- Read-only metadata; run against a private reviewed target, never fetch a URL.
WITH clients AS (
    SELECT oid, rolname, rolcanlogin
    FROM pg_roles
    WHERE rolname IN ('anon', 'authenticated', 'service_role')
),
reachable AS (
    SELECT c.oid AS origin, r.oid AS effective_role
    FROM clients c CROSS JOIN pg_roles r
    WHERE c.oid = r.oid OR pg_has_role(c.oid, r.oid, 'SET')
),
http_routines AS (
    SELECT DISTINCT p.oid, p.pronamespace
    FROM pg_proc p
    JOIN pg_depend d ON d.classid = 'pg_proc'::regclass AND d.objid = p.oid
        AND d.refclassid = 'pg_extension'::regclass AND d.deptype = 'e'
    JOIN pg_extension e ON e.oid = d.refobjid AND e.extname = 'http'
),
transport_schemas AS (
    SELECT nspname::text AS name FROM pg_namespace WHERE nspname = 'net'
    UNION
    SELECT n.nspname::text FROM http_routines h JOIN pg_namespace n ON n.oid = h.pronamespace
),
summary AS (
    SELECT
        (SELECT COUNT(*) FROM clients) AS client_roles_checked,
        (SELECT COUNT(*) FROM clients WHERE rolcanlogin) AS client_login_count,
        (SELECT COUNT(DISTINCT r.origin) FROM reachable r JOIN pg_roles p ON p.oid = r.effective_role
            WHERE p.rolsuper OR p.rolcreaterole OR p.rolname IN ('postgres', 'supabase_admin'))
            AS client_privileged_role_count,
        (SELECT COUNT(DISTINCT n.oid) FROM reachable r CROSS JOIN pg_namespace n
            WHERE has_schema_privilege(r.effective_role, n.oid, 'CREATE'))
            AS client_writable_schema_count,
        (SELECT COUNT(DISTINCT r.origin) FROM reachable r CROSS JOIN http_routines h
            WHERE has_schema_privilege(r.effective_role, h.pronamespace, 'USAGE')
                AND has_function_privilege(r.effective_role, h.oid, 'EXECUTE'))
            AS sync_http_reachable_roles,
        (SELECT COALESCE(jsonb_agg(rolname ORDER BY rolname), '[]'::jsonb)
            FROM pg_roles WHERE rolcanlogin) AS login_roles,
        (SELECT COALESCE(jsonb_agg(name ORDER BY name), '[]'::jsonb)
            FROM transport_schemas) AS transport_schemas,
        to_regprocedure('net.http_get(text,jsonb,jsonb,integer)') IS NOT NULL
            AND to_regclass('net.http_request_queue') IS NOT NULL
            AND to_regclass('net._http_response') IS NOT NULL AS net_dependencies_present
)
SELECT to_jsonb(summary) AS catalog
FROM summary;
