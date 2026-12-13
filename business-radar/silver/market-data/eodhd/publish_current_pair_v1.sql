-- Source-local candidate; only P07-admitted trusted worker may invoke this private atom.
-- Preserve the existing qualification and append contracts; never fetch or reserve quota here.
CREATE FUNCTION investment_os_internal.br_silver_eodhd_publish_current_pair_v1(
    p_capture_id uuid,
    p_symbol text,
    p_from date,
    p_to date,
    p_selected jsonb
)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
SET DateStyle = 'ISO, YMD'
SET TimeZone = 'UTC'
AS $function$
DECLARE
    prepared jsonb;
    receipt jsonb;
    proof jsonb;
    retrieved timestamptz;
BEGIN
    prepared := investment_os_internal.br_silver_eodhd_prepare_current_v1(
        p_capture_id,p_symbol,p_from,p_to,statement_timestamp(),p_selected);
    IF prepared->>'status' IS DISTINCT FROM 'READY_FOR_EXISTING_QUALIFICATION_NOT_PUBLISHED' THEN
        RAISE EXCEPTION 'EODHD_CURRENT_PREPARE_REJECTED';
    END IF;
    retrieved := (prepared->>'retrieved_at')::timestamptz;
    receipt := public.decision_radar_eodhd_ingest_capture_v1(
        p_symbol,p_from,p_to,retrieved,prepared->'series');
    proof := investment_os_internal.br_silver_eodhd_verify_current_v1(
        p_symbol,p_from,p_to,retrieved,clock_timestamp(),prepared,receipt);
    -- Any mixed or unverified vintage pair must roll back both facts and receipts.
    IF proof->>'status' IS NULL OR proof->>'status' NOT IN ('VERIFIED_WRITTEN','VERIFIED_NO_CHANGE') THEN
        RAISE EXCEPTION 'EODHD_CURRENT_PAIR_READBACK_REJECTED';
    END IF;
    RETURN proof;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_eodhd_publish_current_pair_v1(
    uuid,text,date,date,jsonb
) FROM PUBLIC, anon, authenticated, service_role;
