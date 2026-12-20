"""Generate the IUIT-only handover derivative; no production release authority."""

from scripts.release_evidence import digest

LEGACY_SHA = "79120b7cf948058ca55dd767b0450f5ac25d94f07b2041c6bf2d5fbe3770b71b"
PLAN_SHA = "1c4188c3ed5dbd0e1e9ea896c0593caaebded8da429cf80471ad8754e7cede8d"
LEGACY_ANCHOR = "where x->>'state'='DUE'"
LEGACY_EXCLUSION = LEGACY_ANCHOR + " and x->>'ticker' IS DISTINCT FROM 'IUIT'"
PLAN_ANCHOR = "    IF EXISTS (SELECT 1 FROM investment_os_internal.br_control_execution_v1"
TICKET_GUARD = """    -- A legacy or direct ticket already issued today spends this instrument's attempt.
    IF EXISTS (
        SELECT 1 FROM investment_os_internal.eodhd_capture_transport_tickets_v1
        WHERE ticker='IUIT' AND (issued_at AT TIME ZONE 'UTC')::date=
            (p_time AT TIME ZONE 'UTC')::date
    ) THEN RETURN jsonb_build_object('status','SLOT_USED'); END IF;
"""


def replace_unique(value, old, new):
    if value.count(old) != 1:
        raise ValueError("Cutover anchor drift")
    return value.replace(old, new, 1)


def legacy_successor(definition):
    """Only alter the selection predicate; preserve old function metadata and backlog."""
    if digest(definition.encode()) != LEGACY_SHA:
        raise ValueError("Legacy production definition drift")
    return replace_unique(definition, LEGACY_ANCHOR, LEGACY_EXCLUSION)


def plan_successor(sql):
    """Fail closed on any same-day IUIT ticket, even if its capture failed."""
    if digest(sql.encode()) != PLAN_SHA:
        raise ValueError("Direct plan source drift")
    sql = replace_unique(sql, "CREATE FUNCTION ", "CREATE OR REPLACE FUNCTION ")
    pending_anchor = (
        PLAN_ANCHOR + "\n        WHERE process_id='B.EODHD.IUIT.001' AND state='REQUESTED')"
    )
    return replace_unique(sql, pending_anchor, TICKET_GUARD + pending_anchor)
