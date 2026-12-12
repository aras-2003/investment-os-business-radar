-- Deterministic parser proof with no transport or relation effects.
DO $test$
DECLARE
    d date := DATE '2024-01-02';
    ref text := '001/A/NBP/2024';
    api text;
    html text;
    rates jsonb;
    rows text;
    result jsonb;
    scenario record;
    rejected boolean;
BEGIN
    SELECT jsonb_agg(jsonb_build_object('code',c,'mid',CASE WHEN c='JPY' THEN 0.0271 ELSE 4.1 END)),
        string_agg('<tr><td>Name</td><td>'||CASE WHEN c='JPY' THEN '100 ' ELSE '1 ' END||c
            ||'</td><td>'||CASE WHEN c='JPY' THEN '2,7100' ELSE '4,1000' END||'</td></tr>','')
    INTO rates,rows FROM unnest(ARRAY['USD','EUR','GBP','CHF','JPY','CNY']) c;
    api:=jsonb_build_array(jsonb_build_object('table','A','no',ref,'effectiveDate',d,'rates',rates))::text;
    html:='<h1>Tabela nr '||ref||' z dnia '||d||'</h1><table>'||rows||'</table>';
    result:=investment_os_internal.br_nbp_parse_daily_pair_v1(api,html,d);
    IF result IS DISTINCT FROM investment_os_internal.br_nbp_parse_daily_pair_v1(api,html,d)
       OR jsonb_array_length(result->'facts')<>6 OR result->>'table_number'<>ref
       OR (SELECT count(*) FROM jsonb_to_recordset(result->'facts') x(indicator_code text,value numeric,unit text)
           WHERE unit='PLN_PER_'||substring(indicator_code FROM 12 FOR 3)
             AND value=CASE WHEN indicator_code='DR_RAW_NBP_JPYPLN_MID' THEN 0.0271 ELSE 4.1 END)<>6
    THEN RAISE EXCEPTION 'NBP_DAILY_PARSER_RESULT'; END IF;
    FOR scenario IN SELECT * FROM (VALUES
        (api,html,d+1),
        (api,replace(html,'100 JPY','1 JPY'),d),
        (api,replace(html,'2,7100','2,7200'),d),
        (api,replace(html,ref,'002/A/NBP/2024'),d),
        (jsonb_set(api::jsonb,'{0,rates}',rates||jsonb_build_array(rates->0))::text,html,d),
        (jsonb_set(api::jsonb,'{0,rates}',rates-0)::text,html,d),
        ('[{"table":"A","table":"A"}]',html,d)
    ) AS cases(a,h,day)
    LOOP
        rejected:=false;
        BEGIN
            PERFORM investment_os_internal.br_nbp_parse_daily_pair_v1(scenario.a,scenario.h,scenario.day);
        EXCEPTION WHEN raise_exception THEN
            IF SQLERRM NOT LIKE 'NBP_DAILY_%' THEN RAISE; END IF;
            rejected:=true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'NBP_DAILY_PARSER_NEGATIVE'; END IF;
    END LOOP;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
        AND has_function_privilege(oid,'investment_os_internal.br_nbp_parse_daily_pair_v1(text,text,date)','EXECUTE'))
    THEN RAISE EXCEPTION 'NBP_DAILY_PARSER_ACL'; END IF;
END
$test$;
