-- Synthetic source body; no actual source capture is modified.
DO $test$
DECLARE
    t timestamptz := statement_timestamp()-interval '1 minute';
    label text := upper(to_char((t AT TIME ZONE 'UTC')::date,'DD-MON-YY'));
    xml text;
    data bytea;
    cid uuid;
    signature text := 'investment_os_internal.br_bronze_treasury_capture_snapshot_v1(bytea,text,timestamptz)';
BEGIN
    xml := '<QR_BC_CM><LIST_G_WEEK_OF_MONTH><G_WEEK_OF_MONTH><LIST_G_NEW_DATE>'
        || '<G_NEW_DATE><BID_CURVE_DATE>' || label || '</BID_CURVE_DATE>'
        || '<LIST_G_BC_CAT><G_BC_CAT><BC_3MONTH>4.25</BC_3MONTH><BC_2YEAR>4.0</BC_2YEAR>'
        || '<BC_10YEAR>3.75</BC_10YEAR><BC_30YEAR>4.5</BC_30YEAR>'
        || '</G_BC_CAT></LIST_G_BC_CAT></G_NEW_DATE>'
        || '</LIST_G_NEW_DATE></G_WEEK_OF_MONTH></LIST_G_WEEK_OF_MONTH></QR_BC_CM>';
    data := convert_to(xml,'UTF8');
    cid := investment_os_internal.br_bronze_treasury_capture_snapshot_v1(data,'application/xml',t);
    IF cid IS NULL OR investment_os_internal.br_bronze_treasury_capture_snapshot_v1(
        data,'application/xml',t+interval '1 second') IS DISTINCT FROM cid
       OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_capture_v1
           WHERE capture_id=cid AND retrieved_at=t AND body_sha256=encode(sha256(data),'hex'))
    THEN RAISE EXCEPTION 'CAPTURE_REPLAY'; END IF;
    BEGIN
        PERFORM investment_os_internal.br_bronze_treasury_capture_snapshot_v1(data,'text/html',t);
        RAISE EXCEPTION USING ERRCODE='Z9011',MESSAGE='CAPTURE_INVALID_ACCEPTED';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM <> 'TREASURY_CAPTURE_INPUT' THEN RAISE; END IF;
    END;
    IF has_function_privilege('anon',signature,'EXECUTE')
       OR has_function_privilege('authenticated',signature,'EXECUTE')
       OR has_function_privilege('service_role',signature,'EXECUTE')
    THEN RAISE EXCEPTION 'CAPTURE_ACL'; END IF;
    DELETE FROM investment_os_internal.br_bronze_capture_v1 WHERE capture_id=cid;
END;
$test$;
