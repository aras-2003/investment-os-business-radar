"""Generate a TEST-only direct receipt candidate from the exact v1 atom.

No database connection, grants to anonymous callers, or release registration.
"""

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "10d6875082cb3c128dd83a6a28fc9ce3052fa8f2c922fa15d13db98830bade5d"
SOURCE = ROOT / "business-radar/control-plane/orchestration/eodhd_finalize_receipt_v1.sql"
OLD = "investment_os_internal.br_eodhd_finalize_receipt_v1"
NEW = "investment_os_internal.br_eodhd_finalize_direct_v1"


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Direct receipt marker drift")
    return source.replace(old, new)


def direct(source):
    if hashlib.sha256(source.encode()).hexdigest() != BASE:
        raise ValueError("Receipt baseline drift")
    source = once(
        source,
        "-- Finalize exactly one reserved pg_net response; no caller-provided bytes or authority.",
        "-- TEST candidate: direct authenticated receipt; queue response is never authority.",
    )
    source = once(
        source,
        f"{OLD}(p_execution_id uuid)",
        f"{NEW}(p_execution_id uuid,p_token text,p_receipt jsonb)",
    )
    source = once(source, f"{OLD}(uuid)", f"{NEW}(uuid,text,jsonb)")
    source = once(
        source,
        "    r net._http_response%ROWTYPE;",
        "    received_at timestamptz := clock_timestamp();",
    )
    source = once(
        source,
        "    route := investment_os_internal.br_eodhd_approved_route_v1(a.process_id);",
        """    IF (p_receipt IS NULL AND p_token IS NOT NULL)
        OR (p_receipt IS NOT NULL AND (p_token IS NULL OR p_token !~ '^[0-9a-f]{64}$'
            OR a.claim_sha256 IS DISTINCT FROM encode(sha256(convert_to(p_token,'UTF8')),'hex')))
    THEN RETURN jsonb_build_object('status','CLAIM_REJECTED'); END IF;
    route := investment_os_internal.br_eodhd_approved_route_v1(a.process_id);""",
    )
    source = once(
        source,
        "    IF a.state='SUCCEEDED' THEN",
        """    IF a.state='SUCCEEDED' THEN
        IF p_receipt IS NOT NULL AND (
            p_receipt->>'contract' IS DISTINCT FROM 'BR_EODHD_CLAIMED_RECEIPT_V1'
            OR p_receipt->>'execution_id' IS DISTINCT FROM a.execution_id::text
            OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_capture_v1
                WHERE capture_id=a.result_ref AND body_sha256=p_receipt->>'body_sha256'))
        THEN RETURN jsonb_build_object('status','CLAIM_REJECTED'); END IF;""",
    )
    start = source.index("        SELECT * INTO r FROM net._http_response")
    end = source.index("    IF failure IS NULL THEN\n        BEGIN", start)
    source = (
        source[:start]
        + """        IF p_receipt IS NULL THEN
            IF clock_timestamp()<a.expires_at THEN RETURN jsonb_build_object('status','PENDING'); END IF;
            failure := 'RESPONSE_EXPIRED';
        ELSIF a.claimed_at IS NULL OR received_at NOT BETWEEN a.claimed_at AND a.expires_at
            OR clock_timestamp()>=a.expires_at OR octet_length(p_receipt::text) NOT BETWEEN 100 AND 1600000 THEN
            failure := 'RESPONSE_INVALID';
        END IF;
    END IF;
"""
        + source[end:]
    )
    source = once(source, "receipt := r.content::jsonb;", "receipt := p_receipt;")
    source = once(source, "acquired-r.created", "acquired-received_at")
    if "net." in source or "r.content" in source:
        raise ValueError("Queue authority retained")
    return source


BRIDGE = """-- Dedicated direct submission only. NULL receipt is reserved for the private expiry path.
CREATE FUNCTION br_worker_private.submit_eodhd_receipt_v1(p_execution_id uuid,p_token text,p_receipt jsonb)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path=''
AS $function$
BEGIN
    IF current_setting('role',true) IS DISTINCT FROM 'service_role'
        OR p_execution_id IS NULL OR p_token IS NULL OR p_token !~ '^[0-9a-f]{64}$'
        OR p_receipt IS NULL OR jsonb_typeof(p_receipt) IS DISTINCT FROM 'object'
        OR octet_length(p_receipt::text)>1600000 THEN
        RETURN jsonb_build_object('status','CLAIM_REJECTED');
    END IF;
    BEGIN
        IF (current_setting('request.jwt.claims',true)::jsonb)->>'role'
            IS DISTINCT FROM 'service_role' THEN
            RETURN jsonb_build_object('status','CLAIM_REJECTED');
        END IF;
    EXCEPTION WHEN data_exception THEN
        RETURN jsonb_build_object('status','CLAIM_REJECTED');
    END;
    RETURN investment_os_internal.br_eodhd_finalize_direct_v1(p_execution_id,p_token,p_receipt);
END;
$function$;
REVOKE ALL ON FUNCTION br_worker_private.submit_eodhd_receipt_v1(uuid,text,jsonb)
    FROM PUBLIC, anon, authenticated, service_role;
CREATE FUNCTION public.br_worker_submit_eodhd_receipt_v1(p_execution_id uuid,p_token text,p_receipt jsonb)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path=''
AS $function$
BEGIN
    IF current_user<>'service_role' THEN RETURN jsonb_build_object('status','CLAIM_REJECTED'); END IF;
    RETURN br_worker_private.submit_eodhd_receipt_v1(p_execution_id,p_token,p_receipt);
END;
$function$;
REVOKE ALL ON FUNCTION public.br_worker_submit_eodhd_receipt_v1(uuid,text,jsonb)
    FROM PUBLIC, anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION br_worker_private.submit_eodhd_receipt_v1(uuid,text,jsonb) TO service_role;
GRANT EXECUTE ON FUNCTION public.br_worker_submit_eodhd_receipt_v1(uuid,text,jsonb) TO service_role;
"""


if __name__ == "__main__":
    print(direct(SOURCE.read_text()) + BRIDGE)
