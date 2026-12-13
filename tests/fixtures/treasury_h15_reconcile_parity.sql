-- Exercise actual Silver facts with synthetic H.15 vintages in the same isolated database.
DO $verify$
DECLARE
    e record;
    a timestamptz;
    d date;
    j jsonb;
    exact_summary jsonb;
BEGIN
    SELECT c.capture_id,c.recorded_at INTO STRICT e
    FROM investment_os_internal.br_bronze_capture_v1 c WHERE source_profile='US_TREASURY_STATIC';
    a:=e.recorded_at;
    j:=investment_os_internal.br_silver_treasury_facts_v1(e.capture_id,a);
    d:=(j->'facts'->0->>'observation_date')::date;
    INSERT INTO public.market_observations VALUES
        (1,'DR_RAW_TSY_3M',d,4.25,'Federal Reserve Board H.15 HTML','3M','VERIFIED',a,NULL,1),
        (2,'DR_RAW_TSY_2Y',d,4.01,'Federal Reserve Board H.15 HTML','2Y','VERIFIED',a,NULL,1),
        (3,'DR_RAW_TSY_10Y',d,3.75,'Federal Reserve Board H.15 HTML','10Y','VERIFIED',a,NULL,1),
        (4,'DR_RAW_TSY_10Y',d,3.80,'Federal Reserve Board H.15 HTML','10Y','VERIFIED',a,NULL,1),
        (5,'DR_RAW_TSY_30Y',d,4.5,'Federal Reserve Board H.15 HTML','30Y','VERIFIED',a+interval '1 second',NULL,1),
        (6,'DR_RAW_TSY_2Y',d,4.0,'Federal Reserve Board H.15 HTML','2Y','VERIFIED',a,a+interval '1 second',2),
        (7,'DR_RAW_TSY_3M',d,9.0,'Federal Reserve Board H.15 HTML','2Y','VERIFIED',a,NULL,2),
        (8,'DR_RAW_TSY_3M',d,9.0,'Other provider','3M','VERIFIED',a,NULL,2),
        (9,'DR_RAW_TSY_3M',d,9.0,'Federal Reserve Board H.15 HTML','3M','REJECTED',a,NULL,3);
    j:=investment_os_internal.br_silver_treasury_h15_reconcile_v1(e.capture_id,a);
    exact_summary:=jsonb_build_object('total',4,'exact',1,'missing',1,'conflict',1,
        'mismatch',1,'contract_mismatch',0,'max_absolute_delta_bp',1);
    IF j->'summary' IS DISTINCT FROM exact_summary
        OR j->'canonical_ingest_authorized' IS DISTINCT FROM 'false'::jsonb
        OR j->'point_in_time_certified' IS DISTINCT FROM 'false'::jsonb
        OR NOT EXISTS (SELECT 1 FROM jsonb_array_elements(j->'comparison') z
            WHERE z->>'status'='CONFLICT' AND z->'h15_observation_ids'='[3,4]'::jsonb
                AND z->'h15_value'='null'::jsonb AND z->'delta_bp'='null'::jsonb)
        OR NOT EXISTS (SELECT 1 FROM jsonb_array_elements(j->'comparison') z
            WHERE z->>'status'='MISMATCH' AND (z->>'delta_bp')::numeric=-1)
    THEN RAISE EXCEPTION 'TREASURY_H15_CLASSIFICATION'; END IF;
    PERFORM set_config('TimeZone','America/New_York',true);
    IF j IS DISTINCT FROM investment_os_internal.br_silver_treasury_h15_reconcile_v1(e.capture_id,a)
    THEN RAISE EXCEPTION 'TREASURY_H15_REPLAY'; END IF;
    j:=investment_os_internal.br_silver_treasury_h15_reconcile_v1(e.capture_id,a+interval '1 second');
    IF (j->'summary'->>'exact')::integer<>3 OR (j->'summary'->>'conflict')::integer<>1
    THEN RAISE EXCEPTION 'TREASURY_H15_LATER_VINTAGE'; END IF;
    UPDATE public.market_indicators SET unit='BPS' WHERE indicator_code='DR_RAW_TSY_3M';
    j:=investment_os_internal.br_silver_treasury_h15_reconcile_v1(e.capture_id,a);
    IF (j->'summary'->>'contract_mismatch')::integer<>1
        OR (j->'summary'->>'exact')::integer<>0
    THEN RAISE EXCEPTION 'TREASURY_H15_CONTRACT'; END IF;
    IF EXISTS (SELECT 1 FROM unnest(ARRAY['anon','authenticated','service_role']) r
        WHERE has_function_privilege(r,
            'investment_os_internal.br_silver_treasury_h15_reconcile_v1(uuid,timestamptz)','EXECUTE'))
        OR NOT EXISTS (SELECT 1 FROM pg_proc
            WHERE oid=to_regprocedure('investment_os_internal.br_silver_treasury_h15_reconcile_v1(uuid,timestamptz)')
                AND provolatile='s' AND NOT prosecdef AND proconfig=ARRAY['search_path=""'])
    THEN RAISE EXCEPTION 'TREASURY_H15_ACL'; END IF;
END;
$verify$;
