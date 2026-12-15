-- Synthetic only; all cases use exact candidate identity.
DO $test$
DECLARE
    sample text := '{"cik":123456,"facts":{"us-gaap":{"Revenues":{"units":{"USD":[{"val":12000000}]}},'
        || '"OperatingIncomeLoss":{"units":{"USD":[{"val":1000000}]}},"CustomTag":{"units":{}}}}}';
    digest text := encode(sha256(convert_to(sample,'UTF8')),'hex');
    decoded jsonb;
    c record;
    checked integer := 0;
BEGIN
    decoded := investment_os_internal.br_bronze_sec_companyfacts_decode_v1(
        sample,digest,'0000123456');
    IF decoded->>'status' IS DISTINCT FROM 'DECODED_NOT_QUALIFIED'
        OR decoded->>'cik' IS DISTINCT FROM '0000123456'
        OR decoded->>'body_sha256' IS DISTINCT FROM digest
        OR decoded->>'hash_basis' IS DISTINCT FROM 'DECODED_HTTP_TEXT_UTF8'
        OR (decoded->>'body_bytes')::integer IS DISTINCT FROM octet_length(sample)
        OR decoded#>>'{us_gaap,Revenues,units,USD,0,val}' IS DISTINCT FROM '12000000'
        OR decoded#>>'{us_gaap,OperatingIncomeLoss,units,USD,0,val}' IS DISTINCT FROM '1000000'
        OR jsonb_typeof(decoded#>'{us_gaap,NetIncomeLoss}') IS DISTINCT FROM 'null'
        OR (decoded->'us_gaap') ? 'CustomTag'
        OR decoded IS DISTINCT FROM investment_os_internal.br_bronze_sec_companyfacts_decode_v1(
            sample,digest,'0000123456') THEN
        RAISE EXCEPTION 'Valid payload or replay mismatch';
    END IF;
    FOR c IN SELECT * FROM (VALUES
        ('null',NULL::text,'0000123456'),
        ('empty','','0000123456'),
        ('oversize',repeat('x',5242881),'0000123456'),
        ('invalid_json','{"cik":','0000123456'),
        ('root_array','[]','0000123456'),
        ('duplicate_cik','{"cik":123456,"cik":123456,"facts":{"us-gaap":{}}}','0000123456'),
        ('duplicate_nested','{"cik":123456,"facts":{"us-gaap":{"Revenues":{},"Revenues":{}}}}','0000123456'),
        ('wrong_cik',sample,'0000123457'),
        ('unpadded_cik',sample,'123456'),
        ('zero_cik','{"cik":0,"facts":{"us-gaap":{}}}','0000000000'),
        ('string_cik','{"cik":"123456","facts":{"us-gaap":{}}}','0000123456'),
        ('no_gaap','{"cik":123456,"facts":{}}','0000123456'),
        ('bad_gaap','{"cik":123456,"facts":{"us-gaap":[]}}','0000123456')
    ) v(name,body,cik)
    LOOP
        IF investment_os_internal.br_bronze_sec_companyfacts_decode_v1(
            c.body,encode(sha256(convert_to(c.body,'UTF8')),'hex'),c.cik) IS NOT NULL THEN
            RAISE EXCEPTION 'Unexpected acceptance: %',c.name;
        END IF;
        checked := checked + 1;
    END LOOP;
    IF investment_os_internal.br_bronze_sec_companyfacts_decode_v1(
        sample,repeat('0',64),'0000123456') IS NOT NULL
       OR investment_os_internal.br_bronze_sec_companyfacts_decode_v1(
        sample,upper(digest),'0000123456') IS NOT NULL
       OR investment_os_internal.br_bronze_sec_companyfacts_decode_v1(
        sample,NULL,'0000123456') IS NOT NULL THEN
        RAISE EXCEPTION 'Digest rejection mismatch';
    END IF;
    IF checked <> 13 THEN
        RAISE EXCEPTION 'Missing negative case';
    END IF;
END;
$test$;
