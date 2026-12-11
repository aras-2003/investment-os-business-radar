-- Private catalog export: identities and hashes only. Never publish output.
-- Use psql -X -qAt -v ON_ERROR_STOP=1 -v 'schemas=["example"]'.
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL search_path = pg_catalog;

WITH requested AS (
    SELECT value AS name
    FROM jsonb_array_elements_text(:'schemas'::jsonb)
),
namespaces AS (
    SELECT n.*
    FROM pg_namespace AS n
    WHERE n.nspname IN (SELECT name FROM requested)
),
relations AS (
    SELECT c.*, n.nspname AS schema_name
    FROM pg_class AS c
    JOIN namespaces AS n ON n.oid = c.relnamespace
    WHERE c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f')
),
objects(kind, identity, attributes, acl) AS (
    SELECT 'schema', ARRAY[n.nspname::text],
        jsonb_build_object('owner', pg_get_userbyid(n.nspowner)), n.nspacl
    FROM namespaces AS n

    UNION ALL

    SELECT 'relation', ARRAY[r.schema_name::text, r.relname::text],
        jsonb_build_object(
            'kind', r.relkind, 'owner', pg_get_userbyid(r.relowner),
            'persistence', r.relpersistence, 'rls', r.relrowsecurity,
            'force_rls', r.relforcerowsecurity, 'replica_identity', r.relreplident,
            'options', ARRAY(SELECT unnest(r.reloptions) ORDER BY 1),
            'view', CASE WHEN r.relkind IN ('v', 'm') THEN pg_get_viewdef(r.oid, false) END,
            'partition_key', pg_get_partkeydef(r.oid),
            'partition_bound', pg_get_expr(r.relpartbound, r.oid),
            'parents', ARRAY(
                SELECT format('%I.%I', pn.nspname, pc.relname)
                FROM pg_inherits AS i
                JOIN pg_class AS pc ON pc.oid = i.inhparent
                JOIN pg_namespace AS pn ON pn.oid = pc.relnamespace
                WHERE i.inhrelid = r.oid ORDER BY 1
            )
        ), r.relacl
    FROM relations AS r

    UNION ALL

    SELECT 'column', ARRAY[r.schema_name::text, r.relname::text, a.attname::text],
        jsonb_build_object(
            'position', a.attnum, 'type', format_type(a.atttypid, a.atttypmod),
            'not_null', a.attnotnull, 'identity', a.attidentity, 'generated', a.attgenerated,
            'default', pg_get_expr(d.adbin, d.adrelid), 'storage', a.attstorage,
            'compression', a.attcompression,
            'collation', CASE WHEN coll.oid IS NOT NULL THEN
                format('%I.%I', cn.nspname, coll.collname) END
        ), a.attacl
    FROM relations AS r
    JOIN pg_attribute AS a ON a.attrelid = r.oid
    LEFT JOIN pg_attrdef AS d ON d.adrelid = r.oid AND d.adnum = a.attnum
    LEFT JOIN pg_collation AS coll ON coll.oid = a.attcollation
    LEFT JOIN pg_namespace AS cn ON cn.oid = coll.collnamespace
    WHERE a.attnum > 0 AND NOT a.attisdropped

    UNION ALL

    SELECT 'index', ARRAY[r.schema_name::text, r.relname::text, c.relname::text],
        jsonb_build_object(
            'definition', pg_get_indexdef(i.indexrelid),
            'valid', i.indisvalid, 'ready', i.indisready, 'live', i.indislive,
            'clustered', i.indisclustered, 'replica_identity', i.indisreplident
        ), NULL::aclitem[]
    FROM relations AS r
    JOIN pg_index AS i ON i.indrelid = r.oid
    JOIN pg_class AS c ON c.oid = i.indexrelid

    UNION ALL

    SELECT 'constraint', ARRAY[r.schema_name::text, r.relname::text, c.conname::text],
        jsonb_build_object(
            'definition', pg_get_constraintdef(c.oid, false),
            'validated', c.convalidated, 'deferrable', c.condeferrable,
            'deferred', c.condeferred
        ), NULL::aclitem[]
    FROM relations AS r
    JOIN pg_constraint AS c ON c.conrelid = r.oid

    UNION ALL

    SELECT 'policy', ARRAY[r.schema_name::text, r.relname::text, p.polname::text],
        jsonb_build_object(
            'command', p.polcmd, 'permissive', p.polpermissive,
            'roles', ARRAY(
                SELECT CASE WHEN role_id = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(role_id) END
                FROM unnest(p.polroles) AS role_id ORDER BY 1
            ),
            'using', pg_get_expr(p.polqual, p.polrelid),
            'check', pg_get_expr(p.polwithcheck, p.polrelid)
        ), NULL::aclitem[]
    FROM relations AS r
    JOIN pg_policy AS p ON p.polrelid = r.oid

    UNION ALL

    SELECT 'trigger', ARRAY[r.schema_name::text, r.relname::text, t.tgname::text],
        jsonb_build_object(
            'definition', pg_get_triggerdef(t.oid, false), 'enabled', t.tgenabled
        ), NULL::aclitem[]
    FROM relations AS r
    JOIN pg_trigger AS t ON t.tgrelid = r.oid
    WHERE NOT t.tgisinternal

    UNION ALL

    SELECT 'routine', ARRAY[n.nspname::text, p.proname::text,
        pg_get_function_identity_arguments(p.oid)],
        jsonb_build_object(
            'definition', pg_get_functiondef(p.oid), 'owner', pg_get_userbyid(p.proowner)
        ), p.proacl
    FROM namespaces AS n
    JOIN pg_proc AS p ON p.pronamespace = n.oid
    WHERE p.prokind IN ('f', 'p', 'w')

    UNION ALL

    SELECT 'sequence', ARRAY[r.schema_name::text, r.relname::text],
        jsonb_build_object(
            'type', format_type(s.seqtypid, NULL), 'start', s.seqstart,
            'increment', s.seqincrement, 'min', s.seqmin, 'max', s.seqmax,
            'cache', s.seqcache, 'cycle', s.seqcycle
        ), NULL::aclitem[]
    FROM relations AS r
    JOIN pg_sequence AS s ON s.seqrelid = r.oid
),
records AS (
    SELECT kind, identity,
        encode(sha256(convert_to(attributes::text, 'UTF8')), 'hex') AS definition_sha256,
        encode(sha256(convert_to(jsonb_build_object(
            'explicit', acl IS NOT NULL,
            'entries', coalesce((
                SELECT jsonb_agg(jsonb_build_array(
                    pg_get_userbyid(a.grantor),
                    CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,
                    a.privilege_type, a.is_grantable
                ) ORDER BY pg_get_userbyid(a.grantor),
                    CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END,
                    a.privilege_type, a.is_grantable)
                FROM aclexplode(acl) AS a
            ), '[]'::jsonb)
        )::text, 'UTF8')), 'hex') AS acl_sha256
    FROM objects
)
SELECT jsonb_build_object(
    'manifest_version', 1,
    'scope', 'postgres_catalog_v1',
    'server_version_num', current_setting('server_version_num')::integer,
    'schemas', (SELECT jsonb_agg(name ORDER BY name) FROM requested),
    'records', coalesce((
        SELECT jsonb_agg(to_jsonb(r) ORDER BY kind, identity) FROM records AS r
    ), '[]'::jsonb)
);
COMMIT;
