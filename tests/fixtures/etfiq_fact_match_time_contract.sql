-- Synthetic contract: exact fact identity, explicit finite retrieval and cutoff.
DO $test$
DECLARE
    p jsonb:='{"indicator_code":"DR_EQ_VOO_TR1W","observation_date":"2026-01-01",
        "observed_value":1.25,"source_provider":"ETFIQ computed metrics",
        "source_url":"https://etfiq.com/markets/","source_series_code":"VOO","metadata":{"x":1}}';
    t timestamptz:='2026-01-01 10:00:00+00';
    f jsonb;
    v text;
    zone text;
    count_ok int:=0;
BEGIN
    FOREACH zone IN ARRAY ARRAY['UTC','America/New_York','Europe/Warsaw'] LOOP
        PERFORM set_config('TimeZone',zone,true);
        f:=p||jsonb_build_object('published_at',NULL,'quality_status','VERIFIED',
            'retrieved_at',t,'metadata','{"x":1,"capture_batch":"synthetic","capture_method":"test"}'::jsonb);
        IF investment_os_internal.br_silver_etfiq_fact_matches_v1(f,p,t) IS DISTINCT FROM true
            OR investment_os_internal.br_silver_etfiq_fact_matches_v1(f,p,t-interval '1 microsecond')
                IS DISTINCT FROM false
            OR investment_os_internal.br_silver_etfiq_fact_matches_v1(f,p,t+interval '1 microsecond')
                IS DISTINCT FROM true
        THEN RAISE EXCEPTION 'ETFIQ_FACT_TYPED_CUTOFF'; END IF;
        count_ok:=count_ok+3;
        FOREACH v IN ARRAY ARRAY['2026-01-01 10:00:00','now','today','-infinity','infinity','',NULL] LOOP
            IF investment_os_internal.br_silver_etfiq_fact_matches_v1(
                jsonb_set(f,'{retrieved_at}',coalesce(to_jsonb(v),'null'::jsonb)),p,t) IS DISTINCT FROM false
            THEN RAISE EXCEPTION 'ETFIQ_FACT_IMPLICIT_TIME %',v; END IF;
            count_ok:=count_ok+1;
        END LOOP;
        FOREACH v IN ARRAY ARRAY['2026-01-01T10:00:00Z','2026-01-01 11:00:00+01',
            '2026-01-01T05:00:00-05:00','2026-01-01T10:00:00.000000+00:00'] LOOP
            IF investment_os_internal.br_silver_etfiq_fact_matches_v1(jsonb_set(f,'{retrieved_at}',to_jsonb(v)),p,t)
                IS DISTINCT FROM true THEN RAISE EXCEPTION 'ETFIQ_FACT_EXPLICIT_TIME %',v; END IF;
            count_ok:=count_ok+1;
        END LOOP;
        IF investment_os_internal.br_silver_etfiq_fact_matches_v1(f,p,'infinity') IS DISTINCT FROM false
            OR investment_os_internal.br_silver_etfiq_fact_matches_v1(f,p,'-infinity') IS DISTINCT FROM false
            OR investment_os_internal.br_silver_etfiq_fact_matches_v1(f,p,NULL) IS DISTINCT FROM false
            OR investment_os_internal.br_silver_etfiq_fact_matches_v1(f-'retrieved_at',p,t) IS DISTINCT FROM false
            OR investment_os_internal.br_silver_etfiq_fact_matches_v1(jsonb_set(f,'{observed_value}','99'),p,t)
                IS DISTINCT FROM false
        THEN RAISE EXCEPTION 'ETFIQ_FACT_INVALID_IDENTITY'; END IF;
        count_ok:=count_ok+5;
        BEGIN
            PERFORM investment_os_internal.br_silver_etfiq_fact_matches_v1(
                jsonb_set(f,'{retrieved_at}','"2026-02-30T10:00:00+00:00"'),p,t);
            RAISE EXCEPTION 'ETFIQ_FACT_INVALID_DATE_ACCEPTED';
        EXCEPTION WHEN data_exception THEN NULL;
        END;
        count_ok:=count_ok+1;
    END LOOP;
    IF count_ok<>60 THEN RAISE EXCEPTION 'ETFIQ_FACT_COUNT'; END IF;
    IF has_function_privilege('service_role',
        'investment_os_internal.br_silver_etfiq_fact_matches_v1(jsonb,jsonb,timestamptz)',
        'EXECUTE') OR has_function_privilege('anon',
        'investment_os_internal.br_silver_etfiq_fact_matches_v1(jsonb,jsonb,timestamptz)','EXECUTE')
    THEN RAISE EXCEPTION 'ETFIQ_FACT_ACL'; END IF;
END;
$test$;
