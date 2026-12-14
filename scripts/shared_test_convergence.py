"""Build the scoped shared TEST schema rollback rehearsal; never execute or commit it."""

import json

from scripts.release_evidence import LEDGER, SHA, digest, read_commit_file

MIGRATIONS = (
    (
        "BR-B-SHARED-06",
        "business-radar/bronze/shared/capture_schema_v6.sql",
        "52137951a9c873c22725f2567bbda6772fcba1632959c3655a989f7ab712f75f",
        ("BR-B-SHARED-05",),
    ),
    (
        "BR-B-SHARED-07",
        "business-radar/bronze/shared/capture_schema_v7.sql",
        "49395e90294d2b9584262c589e1ad926ccba62b85bdb2d083474a3d74388e8c5",
        ("BR-B-SHARED-06",),
    ),
    (
        "BR-B-SHARED-08",
        "business-radar/bronze/shared/capture_schema_v8.sql",
        "88f12068ebb67f2c6eec1f04494e2fa1a1e7f2e631ea6e5ba36549e4bc575d84",
        ("BR-B-SHARED-07",),
    ),
    (
        "BR-C-SHARED-11",
        "business-radar/control-plane/audit/execution_schema_v3.sql",
        "1cd2b05e2e69f546ad232fe989cabbfe41676f4b22c352ea5b78c0068b7b281a",
        ("BR-C-SHARED-08",),
    ),
    (
        "BR-C-RETRIEVAL-01",
        "business-radar/control-plane/audit/retrieval_event_schema_v1.sql",
        "2d42e626b04a5096de8106f5e9546a43ff608de193bf460aba54ad71fa9ba73d",
        (
            "BR-B-SHARED-06",
            "BR-C-SHARED-11",
        ),
    ),
    (
        "BR-C-SHARED-14",
        "business-radar/control-plane/audit/execution_schema_v4.sql",
        "0834d04e7e4595a812fe13d4d151b6f39b4f26c90d6b9f685309915389c3ef2a",
        ("BR-C-SHARED-11",),
    ),
    (
        "BR-C-ETFIQ-GUARD-01",
        "business-radar/control-plane/audit/etfiq_terminal_guard_v1.sql",
        "59399e47ce0d76f20b7fa8d078378731bff9a5966b9a80d5d37145135a739257",
        (
            "BR-C-SHARED-14",
            "BR-C-RETRIEVAL-01",
            "BR-B-SHARED-07",
        ),
    ),
    (
        "BR-C-EODHD-GUARD-01",
        "business-radar/control-plane/audit/eodhd_terminal_guard_v1.sql",
        "55798bef2c313597652954797c35b109c11d4eea1320a98642d5af51e8ba35c1",
        (
            "BR-C-SHARED-14",
            "BR-C-RETRIEVAL-01",
            "BR-B-SHARED-08",
        ),
    ),
)
SCHEMA = "investment_os_internal"
CAPTURE = "br_bronze_capture_v1"
EXECUTION = "br_control_execution_v1"
RETRIEVAL = "br_bronze_retrieval_event_v1"
BASELINE = {
    CAPTURE: "ca797ba255dcdcfff82bfcf5e4ffb3ac5961686cf75fe78b22f8afd85be6bab3",
    EXECUTION: "94227031967d152f45172bd81289d87bef46d94edce28213fab00361a32ca603",
    RETRIEVAL: None,
}
TARGET = {
    CAPTURE: "f696ee6dcb832990e1bc60aa6658d7cba3b22631b74b36305efe8b68e596f054",
    EXECUTION: "d92bf11d63767ba20010b4c2a6968ce61771f30471ed79c6b46f7457da4b7488",
    RETRIEVAL: "a2e8297fc2c519f3f581876c9157b89e2ab0e3d842d4afc22fd986df8143b4cb",
}
FINGERPRINT = """CREATE FUNCTION pg_temp.p02_relation_fingerprint(p_relation regclass)
RETURNS text LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $fingerprint$
SELECT encode(sha256(convert_to(jsonb_build_object(
 'owner',c.relowner::regrole::text,'kind',c.relkind,'rls',c.relrowsecurity,'force_rls',c.relforcerowsecurity,
 'acl',coalesce((SELECT jsonb_agg(jsonb_build_array(a.grantor::regrole::text,a.grantee::regrole::text,
 a.privilege_type,a.is_grantable) ORDER BY a.grantor,a.grantee,a.privilege_type,a.is_grantable)
 FROM aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a),'[]'::jsonb),
 'columns',(SELECT jsonb_agg(jsonb_build_array(a.attname,format_type(a.atttypid,a.atttypmod),
 a.attnotnull,a.attgenerated,a.attidentity,pg_get_expr(d.adbin,d.adrelid)) ORDER BY a.attnum)
 FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
 WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped),
 'constraints',(SELECT jsonb_agg(jsonb_build_array(x.conname,x.convalidated,
 regexp_replace(pg_get_constraintdef(x.oid),'(pg_temp(_[0-9]+)?|investment_os_internal)[.]','','g'))
 ORDER BY x.conname) FROM pg_constraint x WHERE x.conrelid=c.oid),
 'indexes',(SELECT jsonb_agg(jsonb_build_array(regexp_replace(pg_get_indexdef(i.indexrelid),
 '(pg_temp(_[0-9]+)?|investment_os_internal)[.]','','g'),i.indisvalid,i.indisready)
 ORDER BY idx.relname) FROM pg_index i JOIN pg_class idx ON idx.oid=i.indexrelid WHERE i.indrelid=c.oid),
 'policies',(SELECT count(*) FROM pg_policy p WHERE p.polrelid=c.oid),
 'triggers',(SELECT coalesce(jsonb_agg(jsonb_build_array(t.tgname,t.tgenabled,
 regexp_replace(pg_get_triggerdef(t.oid),'(pg_temp(_[0-9]+)?|investment_os_internal)[.]','','g'),
 regexp_replace(pg_get_functiondef(t.tgfoid),'(pg_temp(_[0-9]+)?|investment_os_internal)[.]','','g'),
 p.proowner::regrole::text,p.proacl::text) ORDER BY t.tgname),'[]'::jsonb)
 FROM pg_trigger t JOIN pg_proc p ON p.oid=t.tgfoid WHERE t.tgrelid=c.oid AND NOT t.tgisinternal),
 'client_access',(SELECT bool_or(has_table_privilege(r.oid,c.oid,
 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
 OR has_any_column_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,REFERENCES'))
 FROM pg_roles r WHERE r.rolname IN ('anon','authenticated','service_role'))
 )::text,'UTF8')),'hex') FROM pg_class c WHERE c.oid=p_relation
$fingerprint$;
"""


def verified_sources(commit, read=read_commit_file):
    if not SHA.fullmatch(commit):
        raise ValueError("Invalid source commit")
    ledger = json.loads(read(commit, LEDGER))
    if ledger.get("scope") != "PUBLIC_TEST_REHEARSAL_ONLY":
        raise ValueError("Wrong TEST ledger scope")
    result = []
    for identity, path, sha, deps in MIGRATIONS:
        entries = [r for r in ledger["migrations"] if r["id"] == identity]
        raw = read(commit, path)
        if (
            len(entries) != 1
            or entries[0]["path"] != path
            or entries[0]["sha256"] != sha
            or entries[0]["status"] != "TEST_ONLY"
            or entries[0]["depends_on"] != list(deps)
            or digest(raw) != sha
        ):
            raise ValueError("Unqualified shared TEST migration")
        result.append(raw.decode("utf-8"))
    return result


def compare_catalog(expected):
    clauses = []
    for relation, sha in expected.items():
        value = "NULL" if sha is None else f"'{sha}'"
        clauses.append(
            f"pg_temp.p02_relation_fingerprint(to_regclass('{SCHEMA}.{relation}')) "
            f"IS DISTINCT FROM {value}"
        )
    return " OR\n        ".join(clauses)


PRE = f"""BEGIN;
SET LOCAL search_path=pg_catalog,pg_temp;
SET LOCAL statement_timeout='60s';
SET LOCAL lock_timeout='3s';
{FINGERPRINT}
DO $lock$
BEGIN
 IF current_user<>'postgres' OR current_database()<>'postgres'
    OR NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.bronze.release',0))
    OR NOT pg_try_advisory_xact_lock(hashtextextended('br.shared.test.convergence',0))
 THEN RAISE EXCEPTION 'TEST_CONVERGENCE_LOCK_OR_ROLE'; END IF;
END;
$lock$;
LOCK TABLE {SCHEMA}.{CAPTURE}, {SCHEMA}.{EXECUTION} IN ACCESS EXCLUSIVE MODE;
DO $guard$
BEGIN
 IF {compare_catalog(BASELINE)}
    OR EXISTS (SELECT 1 FROM {SCHEMA}.{EXECUTION} WHERE state='REQUESTED')
    OR EXISTS (SELECT 1 FROM {SCHEMA}.{CAPTURE} WHERE body_sha256<>encode(sha256(body),'hex'))
 THEN RAISE EXCEPTION 'TEST_CONVERGENCE_BASELINE'; END IF;
END;
$guard$;
CREATE TEMP TABLE p02_capture_before AS
 SELECT capture_id,encode(sha256(convert_to(to_jsonb(x)::text,'UTF8')),'hex') AS row_digest
 FROM {SCHEMA}.{CAPTURE} x;
CREATE TEMP TABLE p02_execution_before AS
 SELECT execution_id,encode(sha256(convert_to(to_jsonb(x)::text,'UTF8')),'hex') AS row_digest
 FROM {SCHEMA}.{EXECUTION} x;
"""
POST = f"""DO $verify$
BEGIN
 IF {compare_catalog(TARGET)}
 THEN RAISE EXCEPTION 'TEST_CONVERGENCE_CATALOG'; END IF;
 IF EXISTS (SELECT * FROM pg_temp.p02_capture_before EXCEPT
     SELECT capture_id,encode(sha256(convert_to(to_jsonb(x)::text,'UTF8')),'hex')
     FROM {SCHEMA}.{CAPTURE} x)
    OR (SELECT count(*) FROM pg_temp.p02_capture_before)<>(SELECT count(*) FROM {SCHEMA}.{CAPTURE})
 THEN RAISE EXCEPTION 'TEST_CONVERGENCE_CAPTURE_PRESERVATION'; END IF;
 IF EXISTS (SELECT * FROM pg_temp.p02_execution_before EXCEPT
     SELECT execution_id,encode(sha256(convert_to((to_jsonb(x)-ARRAY[
         'occurrence_ids','expected_period','release_reference','etfiq_dispatch_key','etfiq_scope'
     ])::text,'UTF8')),'hex') FROM {SCHEMA}.{EXECUTION} x)
    OR (SELECT count(*) FROM pg_temp.p02_execution_before)<>(SELECT count(*) FROM {SCHEMA}.{EXECUTION})
 THEN RAISE EXCEPTION 'TEST_CONVERGENCE_EXECUTION_PRESERVATION'; END IF;
 IF EXISTS (SELECT 1 FROM {SCHEMA}.{EXECUTION} WHERE occurrence_ids IS NOT NULL
     OR expected_period IS NOT NULL OR release_reference IS NOT NULL
     OR etfiq_dispatch_key IS NOT NULL OR etfiq_scope IS NOT NULL)
    OR EXISTS (SELECT 1 FROM {SCHEMA}.{RETRIEVAL})
 THEN RAISE EXCEPTION 'TEST_CONVERGENCE_INVENTED_EVIDENCE'; END IF;
END;
$verify$;
SELECT 'PASS_SHARED_TEST_CONVERGENCE_ROLLBACK' AS result;
ROLLBACK;
"""


def make_rehearsal(commit, read=read_commit_file):
    """No connection handling, arbitrary paths, commit mode, or release authorization."""
    return PRE + "\n".join(verified_sources(commit, read)) + POST
