-- Synthetic deterministic byte decoding; no provider data or transport authority.
DO $test$
DECLARE
    dates date[];
    payload jsonb;
    raw_rows jsonb;
    adjusted_rows jsonb;
    body bytea;
    h text;
    proof jsonb;
    bad jsonb;
    bad_body bytea;
    variant int;
BEGIN
    SELECT array_agg(d ORDER BY d),
        jsonb_agg(jsonb_build_object('date',d,'open',10,'high',12,'low',9,
            'close',11.00,'adjusted_close',10.2500,'volume',100) ORDER BY d),
        jsonb_agg(jsonb_build_object('date',d,'value',11) ORDER BY d),
        jsonb_agg(jsonb_build_object('date',d,'value',10.25) ORDER BY d)
    INTO dates,payload,raw_rows,adjusted_rows
    FROM (SELECT date '2025-01-01'+i AS d FROM generate_series(0,199) i) s;
    body:=convert_to(payload::text,'UTF8');
    h:=encode(sha256(body),'hex');
    proof:=investment_os_internal.br_bronze_eodhd_decode_close_v1(body,h,dates);
    IF proof->>'status' IS DISTINCT FROM 'DECODED_NOT_QUALIFIED'
        OR (proof->>'session_count')::int IS DISTINCT FROM 200
        OR proof->>'body_sha256' IS DISTINCT FROM h
        OR proof->'raw_rows' IS DISTINCT FROM raw_rows
        OR proof->'adjusted_rows' IS DISTINCT FROM adjusted_rows
        OR proof->>'raw_sha256' IS DISTINCT FROM encode(sha256(convert_to(raw_rows::text,'UTF8')),'hex')
        OR proof->>'adjusted_sha256' IS DISTINCT FROM
            encode(sha256(convert_to(adjusted_rows::text,'UTF8')),'hex')
    THEN RAISE EXCEPTION 'EODHD decoder exact normalized proof'; END IF;
    PERFORM set_config('DateStyle','SQL, DMY',true);
    IF proof IS DISTINCT FROM investment_os_internal.br_bronze_eodhd_decode_close_v1(body,h,dates)
    THEN RAISE EXCEPTION 'EODHD decoder session-independent replay'; END IF;
    PERFORM set_config('DateStyle','ISO, YMD',true);
    FOR variant IN 1..10 LOOP
        bad:=CASE variant
            WHEN 1 THEN payload-0
            WHEN 2 THEN jsonb_set(payload,'{0,date}',to_jsonb(dates[2]))
            WHEN 3 THEN jsonb_set(payload,'{0,date}','"2025-02-30"')
            WHEN 4 THEN jsonb_set(payload,'{0,close}','0')
            WHEN 5 THEN jsonb_set(payload,'{0,high}','1')
            WHEN 6 THEN jsonb_set(payload,'{0,volume}','9007199254740992')
            WHEN 7 THEN jsonb_set(payload,'{0,volume}','1.5')
            WHEN 8 THEN jsonb_set(payload,'{0,close}','"11"')
            WHEN 9 THEN jsonb_set(payload,'{0}',payload->1)
            WHEN 10 THEN '{}'::jsonb END;
        bad_body:=convert_to(bad::text,'UTF8');
        IF investment_os_internal.br_bronze_eodhd_decode_close_v1(bad_body,
            encode(sha256(bad_body),'hex'),dates) IS NOT NULL
        THEN RAISE EXCEPTION 'EODHD invalid payload case %',variant; END IF;
    END LOOP;
    IF investment_os_internal.br_bronze_eodhd_decode_close_v1(body,repeat('0',64),dates) IS NOT NULL
        OR investment_os_internal.br_bronze_eodhd_decode_close_v1(body,h,dates[1:199]) IS NOT NULL
        OR investment_os_internal.br_bronze_eodhd_decode_close_v1(body,h,array_append(dates,NULL::date)) IS NOT NULL
        OR investment_os_internal.br_bronze_eodhd_decode_close_v1(body,h,array_append(dates,dates[200])) IS NOT NULL
        OR investment_os_internal.br_bronze_eodhd_decode_close_v1(body,h,NULL) IS NOT NULL
    THEN RAISE EXCEPTION 'EODHD invalid input shape'; END IF;
    bad_body:=decode('ff','hex');
    IF investment_os_internal.br_bronze_eodhd_decode_close_v1(bad_body,
        encode(sha256(bad_body),'hex'),dates) IS NOT NULL
    THEN RAISE EXCEPTION 'EODHD invalid UTF8'; END IF;
    bad_body:=convert_to(repeat('x',1048577),'UTF8');
    IF investment_os_internal.br_bronze_eodhd_decode_close_v1(bad_body,
        encode(sha256(bad_body),'hex'),dates) IS NOT NULL
    THEN RAISE EXCEPTION 'EODHD oversized body'; END IF;
    IF EXISTS(SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_function_privilege(r,
            'investment_os_internal.br_bronze_eodhd_decode_close_v1(bytea,text,date[])','EXECUTE'))
        OR NOT EXISTS(SELECT 1 FROM pg_proc WHERE oid=
            'investment_os_internal.br_bronze_eodhd_decode_close_v1(bytea,text,date[])'::regprocedure
            AND provolatile='i' AND NOT prosecdef)
    THEN RAISE EXCEPTION 'EODHD decoder ACL/volatility'; END IF;
END;
$test$;
