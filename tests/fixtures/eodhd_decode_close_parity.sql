DO $test$
DECLARE
    days date[];
    body bytea;
    changed bytea;
    digest text;
    decoded jsonb;
    rows jsonb;
    raw_rows jsonb;
    name text := 'investment_os_internal.br_silver_eodhd_decode_close_v1(bytea,text,date[])';
BEGIN
    SELECT array_agg(d ORDER BY d),jsonb_agg(jsonb_build_object(
        'date',d,'open',10,'high',12,'low',9,'close',11,'adjusted_close',10,'volume',100
    ) ORDER BY d),jsonb_agg(jsonb_build_object('date',d,'value',11) ORDER BY d)
    INTO days,rows,raw_rows
    FROM (SELECT DATE '2025-01-01'+i AS d FROM generate_series(0,199) i) s;
    body := convert_to(rows::text,'UTF8');
    digest := encode(sha256(body),'hex');
    decoded := investment_os_internal.br_silver_eodhd_decode_close_v1(body,digest,days);
    IF decoded->>'status' IS DISTINCT FROM 'DECODED_NOT_QUALIFIED'
        OR decoded->'raw_rows' IS DISTINCT FROM raw_rows
        OR decoded->>'raw_sha256' IS DISTINCT FROM encode(sha256(convert_to(raw_rows::text,'UTF8')),'hex')
        OR decoded ? 'volume_rows' THEN RAISE EXCEPTION 'positive parity or rights'; END IF;
    IF investment_os_internal.br_silver_eodhd_decode_close_v1(body,repeat('a',64),days) IS NOT NULL
        OR investment_os_internal.br_silver_eodhd_decode_close_v1(body,digest,days[1:199]) IS NOT NULL
        OR investment_os_internal.br_silver_eodhd_decode_close_v1(body,digest,NULL) IS NOT NULL
        THEN RAISE EXCEPTION 'hash or calendar'; END IF;
    FOREACH changed IN ARRAY ARRAY[
        convert_to(jsonb_set(rows,'{0,close}','"11"')::text,'UTF8'),
        convert_to(jsonb_set(rows,'{0,high}','8')::text,'UTF8'),
        convert_to(jsonb_set(rows,'{0,volume}','-1')::text,'UTF8'),
        convert_to(jsonb_set(rows,'{0,volume}','9007199254740992')::text,'UTF8'),
        convert_to(jsonb_set(rows,'{0,date}','"2025-02-30"')::text,'UTF8'),
        convert_to(jsonb_set(rows,'{0,date}','"2025-01-02"')::text,'UTF8'),
        convert_to('not json','UTF8'),decode('ff','hex')
    ] LOOP
        IF investment_os_internal.br_silver_eodhd_decode_close_v1(
            changed,encode(sha256(changed),'hex'),days
        ) IS NOT NULL THEN RAISE EXCEPTION 'bad payload accepted'; END IF;
    END LOOP;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_function_privilege(r,name,'EXECUTE')) THEN RAISE EXCEPTION 'ACL'; END IF;
END;
$test$;
