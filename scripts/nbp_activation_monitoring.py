"""Build the narrow NBP health/report compatibility patch from reviewed private definitions.

No database access, deployment or permissions changes. Exact baseline and target
digests must be bound to the protected release outside this pure builder.
"""

SOURCE_ANCHOR = """ ('NBP_FX','business-radar-nbp-autonomous',array['NBP_FX']),"""
SOURCE_PATCH = """ ('NBP_FX',case when not exists(
   select 1 from cron.job where jobname='business-radar-nbp-autonomous' and active)
   and exists(select 1 from vault.decrypted_secrets v
     cross join lateral (select case when v.decrypted_secret IS JSON OBJECT WITH UNIQUE KEYS
       then v.decrypted_secret::jsonb else '{}'::jsonb end cfg) p
     where v.name='br_control_nbp_daily_route_v1'
       and p.cfg->>'process_id'='B.NBP.CAPTURE.001'
       and p.cfg->>'transport_kind'='DIRECT_PAIR'
       and p.cfg->'approved'='true'::jsonb and p.cfg->'enabled'='true'::jsonb)
   then 'business-radar-control-plane' else 'business-radar-nbp-autonomous' end,array['NBP_FX']),"""
FETCH_ANCHOR = (
    " union all select 'NBP_FX',dispatched_at,finished_at,status,mode,archive_error,"
    "archived_at,run_key,(parsed->>'date')::date from radar_runtime.nbp_fetch_log"
)
FETCH_PATCH = (
    FETCH_ANCHOR
    + """
 union all select 'NBP_FX',e.requested_at,e.finished_at,
   case when e.state='SUCCEEDED' then 'VERIFIED' else e.state end,'DUE',null::text,
   null::timestamptz,'AUTO-NBP-PAIR-'||e.execution_id,e.expected_date
 from investment_os_internal.br_control_execution_v1 e
 where e.process_id='B.NBP.CAPTURE.001' and e.transport_kind='DIRECT_PAIR'"""
)
PENDING_ANCHOR = " (select count(*) from radar_runtime.nbp_fetch_log where status='REQUESTED')+"
PENDING_PATCH = (
    PENDING_ANCHOR
    + """
 (select count(*) from investment_os_internal.br_control_execution_v1 where state='REQUESTED')+"""
)


def replace_once(definition, anchor, replacement):
    if definition.count(anchor) != 1:
        raise ValueError("Monitoring patch anchor missing or ambiguous")
    return definition.replace(anchor, replacement, 1)


def patch_monitoring(health, report):
    expected = (
        (health, "radar_runtime.runtime_health_v1"),
        (report, "radar_runtime.record_report_slot_v1"),
    )
    for definition, name in expected:
        if not definition.startswith(f"CREATE OR REPLACE FUNCTION {name}()\n"):
            raise ValueError("Unexpected monitoring function identity")
        if "SECURITY DEFINER" in definition.split("AS $function$", 1)[0].upper():
            raise ValueError("Unexpected monitoring privilege mode")
    if FETCH_PATCH in health or SOURCE_PATCH in health or PENDING_PATCH in report:
        raise ValueError("Monitoring patch already installed")
    return (
        replace_once(replace_once(health, SOURCE_ANCHOR, SOURCE_PATCH), FETCH_ANCHOR, FETCH_PATCH),
        replace_once(report, PENDING_ANCHOR, PENDING_PATCH),
    )
