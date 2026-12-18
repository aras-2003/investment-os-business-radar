"""Generate a guarded P01-only inverse for synthetic committed-stage qualification.

No connection, no automatic deployment, no cascading drops, no data deletion.
"""

import base64

from scripts.eodhd_stage_candidate import HEX
from scripts.eodhd_stage_release import CRON, EXECUTION, FUNCTIONS, SCHEMA, TABLE, digest
from scripts.eodhd_stage_scope import EXPRESSION
from scripts.eodhd_stage_scope import TABLE as BRONZE

# Compare exact installed function definitions, privileges, the result-table catalog,
# trigger, and additive scope. No object OIDs are included in this fingerprint.
SIGNATURES = ", ".join(f"('{SCHEMA}.{fn}')" for fn in FUNCTIONS)
STAGE_FINGERPRINT = f"""
SELECT encode(sha256(convert_to(jsonb_build_array(
 (SELECT jsonb_agg(jsonb_build_array(s.sig,pg_get_functiondef(p.oid),
         pg_get_userbyid(p.proowner),p.proacl::text,p.prosecdef) ORDER BY s.sig)
  FROM (VALUES {SIGNATURES}) s(sig)
  LEFT JOIN pg_proc p ON p.oid=to_regprocedure(s.sig)),
 (SELECT jsonb_build_array(pg_get_userbyid(c.relowner),c.relrowsecurity,
         c.relforcerowsecurity,c.relacl::text,c.relkind,c.reloptions)
  FROM pg_class c WHERE c.oid=to_regclass('{TABLE}')),
 (SELECT jsonb_agg(jsonb_build_array(a.attname,format_type(a.atttypid,a.atttypmod),
         a.attnotnull,a.attacl::text,a.attidentity,a.attgenerated,pg_get_expr(d.adbin,d.adrelid)) ORDER BY a.attnum)
  FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
  WHERE a.attrelid=to_regclass('{TABLE}') AND a.attnum>0 AND NOT a.attisdropped),
 (SELECT jsonb_agg(jsonb_build_array(conname,pg_get_constraintdef(oid),convalidated,condeferrable,condeferred) ORDER BY conname)
  FROM pg_constraint WHERE conrelid=to_regclass('{TABLE}')),
 (SELECT jsonb_agg(jsonb_build_array(pg_get_indexdef(i.indexrelid),i.indisvalid,i.indisready)
          ORDER BY pg_get_indexdef(i.indexrelid)) FROM pg_index i
  WHERE i.indrelid=to_regclass('{TABLE}')),
 (SELECT jsonb_agg(jsonb_build_array(p.polname,p.polcmd,p.polpermissive,
         pg_get_expr(p.polqual,p.polrelid),pg_get_expr(p.polwithcheck,p.polrelid),
         ARRAY(SELECT pg_get_userbyid(r) FROM unnest(p.polroles) r ORDER BY pg_get_userbyid(r)))
         ORDER BY p.polname) FROM pg_policy p WHERE p.polrelid=to_regclass('{TABLE}')),
 (SELECT jsonb_agg(jsonb_build_array(tgname,pg_get_triggerdef(oid),tgenabled) ORDER BY tgname)
  FROM pg_trigger WHERE tgrelid=to_regclass('{TABLE}') AND NOT tgisinternal),
 (SELECT jsonb_agg(jsonb_build_array(tgname,pg_get_triggerdef(oid),tgenabled) ORDER BY tgname)
  FROM pg_trigger WHERE tgrelid=to_regclass('{EXECUTION}')
  AND tgname='br_control_guard_eodhd_v1'),
 ({EXPRESSION})
)::text,'UTF8')),'hex')
"""


def prepare_corrective(prior, baseline, installed):
    """Rollback-only inverse rehearsal; commit of inverse is exercised only by synthetic CI."""
    if not HEX.fullmatch(baseline) or not HEX.fullmatch(installed):
        raise ValueError("Exact baseline and installed stage fingerprints required")
    if digest(prior.encode()) != baseline or len(prior) > 65536:
        raise ValueError("Original Bronze scope fingerprint mismatch")
    if "SEC_DAILY_INDEX_TEXT_V1" not in prior or "EODHD_CURRENT_EOD_V1" in prior:
        raise ValueError("Not the qualified SEC baseline")
    encoded = base64.b64encode(prior.encode()).decode()
    drops = "\n".join(f"DROP FUNCTION {SCHEMA}.{fn} RESTRICT;" for fn in reversed(FUNCTIONS))
    return f"""BEGIN;
SET LOCAL lock_timeout='3s';
SET LOCAL statement_timeout='30s';
LOCK TABLE {BRONZE}, {EXECUTION}, {TABLE} IN ACCESS EXCLUSIVE MODE;
DO $p01_corrective_pre$
BEGIN
 IF ({STAGE_FINGERPRINT}) IS DISTINCT FROM '{installed}' THEN
    RAISE EXCEPTION 'P01_CORRECTIVE_STAGE_DRIFT';
 END IF;
 IF EXISTS (SELECT 1 FROM {TABLE})
    OR EXISTS (SELECT 1 FROM {BRONZE} WHERE source_profile='EODHD_CURRENT_EOD_V1')
    OR EXISTS (SELECT 1 FROM {EXECUTION} WHERE process_id LIKE 'B.EODHD.%')
    OR to_regprocedure('public.br_worker_claim_eodhd_v1(uuid,text)') IS NOT NULL
    OR to_regprocedure('br_worker_private.claim_eodhd_v1(uuid,text)') IS NOT NULL THEN
    RAISE EXCEPTION 'P01_CORRECTIVE_NOT_INACTIVE';
 END IF;
 PERFORM set_config('br.p01.corrective.cron', ({CRON}), true);
END $p01_corrective_pre$;
DROP TRIGGER br_control_guard_eodhd_v1 ON {EXECUTION} RESTRICT;
{drops}
DROP TABLE {TABLE} RESTRICT;
DO $p01_restore_scope$
DECLARE prior text := convert_from(decode('{encoded}','base64'),'UTF8');
BEGIN
 IF encode(sha256(convert_to(prior,'UTF8')),'hex') <> '{baseline}' THEN
    RAISE EXCEPTION 'P01_CORRECTIVE_BASELINE_DRIFT';
 END IF;
 EXECUTE format('ALTER TABLE {BRONZE} DROP CONSTRAINT capture_source_scope, '
  'ADD CONSTRAINT capture_source_scope CHECK (%s)', prior);
 IF encode(sha256(convert_to(({EXPRESSION}),'UTF8')),'hex')
    IS DISTINCT FROM '{baseline}' THEN
    RAISE EXCEPTION 'P01_CORRECTIVE_SCOPE_READBACK';
 END IF;
 IF ({CRON}) IS DISTINCT FROM current_setting('br.p01.corrective.cron',true) THEN
    RAISE EXCEPTION 'P01_CORRECTIVE_CRON_DRIFT';
 END IF;
END $p01_restore_scope$;
ROLLBACK;
"""
