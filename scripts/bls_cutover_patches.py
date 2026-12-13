"""Narrow BLS cutover patches; private definitions remain in their database."""

from scripts.nbp_activation_monitoring import replace_once

PATCHES = {
    "macro_html_tick_v1": (
        (
            "where y.source_group in ('BEA_GDP','BEA_PCE','FED_G17','FED_SLOOS','BLS_EMP')",
            "where y.source_group in ('BEA_GDP','BEA_PCE','FED_G17','FED_SLOOS') /* "
            "BLS_SHARED_ROUTE_V1 */",
        ),
    ),
    "bind_attempt_archive_identity_v1": (
        (
            "^AUTO-(DOL|NBP|MACRO|H15|H41|CENSUS|ETFIQ)-",
            "^AUTO-(DOL|NBP|MACRO|H15|H41|CENSUS|ETFIQ|BLS-SINGLE)-",
        ),
    ),
    "runtime_health_v1": (
        (
            "('MACRO_HTML','business-radar-macro-html-autonomous',array['BEA_GDP','"
            "BEA_PCE','FED_G17','FED_SLOOS','BLS_EMP'])",
            "('MACRO_HTML','business-radar-macro-html-autonomous',array['BEA_GDP','"
            "BEA_PCE','FED_G17','FED_SLOOS']), "
            "('BLS_EMP','business-radar-control-plane',array['BLS_EMP'])",
        ),
        (
            "union all select 'MACRO_HTML',dispatched_at,finished_at,case when "
            "status='DISCOVERY_REQUESTED' then 'REQUESTED' else status "
            "end,mode,archive_error,archived_at,receipt_finalized_at,run_key,period"
            "_end from radar_runtime.macro_html_fetch_log where "
            "source_group<>'DOL_CLAIMS'",
            "union all select case when source_group='BLS_EMP' then 'BLS_EMP' else "
            "'MACRO_HTML' end,\n   dispatched_at,finished_at,case when "
            "status='DISCOVERY_REQUESTED' then 'REQUESTED' else status end,\n   "
            "mode,archive_error,archived_at,receipt_finalized_at,run_key,period_end"
            "\n from radar_runtime.macro_html_fetch_log where "
            "source_group<>'DOL_CLAIMS'\n union all select "
            "'BLS_EMP',e.requested_at,e.finished_at,\n   case when "
            "e.state='SUCCEEDED' then 'VERIFIED' else e.state "
            "end,'DUE',null::text,\n   null::timestamptz,case when "
            "e.state='SUCCEEDED' then e.finished_at else null::timestamptz end,\n   "
            "'AUTO-BLS-SINGLE-'||e.execution_id,e.expected_period\n from "
            "investment_os_internal.br_control_execution_v1 e\n where "
            "e.process_id='B.BLS.CAPTURE.001' and e.transport_kind='DIRECT_SINGLE'",
        ),
        (
            "when 'MACRO_HTML' then 'AUTO-MACRO-%' when 'DOL_CLAIMS'",
            "when 'MACRO_HTML' then 'AUTO-MACRO-%' when 'BLS_EMP' then "
            "'AUTO-BLS-SINGLE-%' when 'DOL_CLAIMS'",
        ),
        (
            "end and r.status='SAVED_VERIFIED') new_observation_receipts",
            "end and r.status='SAVED_VERIFIED'\n   and (s.code<>'MACRO_HTML' or "
            "r.indicator_code not in\n       "
            "('DR_RAW_PAYROLL_LEVEL','DR_RAW_PAYROLL_CHANGE','DR_RAW_UNEMP_RATE'))) "
            "new_observation_receipts",
        ),
        (
            "when code='SEC_INDEX' and not exists(select 1 from "
            "radar_runtime.sec_runtime_config where enabled) then 'BLOCKED_CONFIG'",
            "when code='SEC_INDEX' and not exists(select 1 from "
            "radar_runtime.sec_runtime_config where enabled) then 'BLOCKED_CONFIG'\n "
            "when code='BLS_EMP' and not exists(\n   select 1 from "
            "vault.decrypted_secrets v\n   cross join lateral (select case when "
            "v.decrypted_secret IS JSON OBJECT WITH UNIQUE KEYS\n     then "
            "v.decrypted_secret::jsonb else '{}'::jsonb end cfg) p\n   where "
            "v.name='br_control_bls_current_route_v1'\n     and "
            "p.cfg->>'process_id'='B.BLS.CAPTURE.001' and "
            "p.cfg->>'transport_kind'='DIRECT_SINGLE'\n     and "
            "p.cfg->'approved'='true'::jsonb and p.cfg->'enabled'='true'::jsonb\n ) "
            "then 'BLOCKED_CONFIG'",
        ),
        (
            "(select max(l.finished_at) from radar_runtime.macro_html_fetch_log l "
            "where l.source_group=g.code and l.status in ('SMOKE_PASS','VERIFIED'))",
            "greatest((select max(l.finished_at) from "
            "radar_runtime.macro_html_fetch_log l where l.source_group=g.code and "
            "l.status in ('SMOKE_PASS','VERIFIED')),\n (select max(e.finished_at) "
            "from investment_os_internal.br_control_execution_v1 e\n  where "
            "g.code='BLS_EMP' and e.process_id='B.BLS.CAPTURE.001'\n    and "
            "e.transport_kind='DIRECT_SINGLE' and e.state='SUCCEEDED'))",
        ),
    ),
}


def patch_definition(name, definition):
    if name not in PATCHES or not definition.startswith(
        f"CREATE OR REPLACE FUNCTION radar_runtime.{name}()\n"
    ):
        raise ValueError("Unexpected BLS cutover function identity")
    if "SECURITY DEFINER" in definition.split("AS $function$", 1)[0].upper():
        raise ValueError("Unexpected cutover privilege mode")
    for anchor, replacement in PATCHES[name]:
        definition = replace_once(definition, anchor, replacement)
    return definition
