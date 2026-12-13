-- Isolated paired append, exact bytes and stable replay; no live source calls.
DO $test$
DECLARE
    d date := DATE '2024-01-02';
    stamp timestamptz := TIMESTAMPTZ '2024-01-02 12:00:00+01';
    ref text := '001/A/NBP/2024';
    api text;
    html text;
    rates jsonb;
    rows text;
    first jsonb;
    second jsonb;
    before_rows bigint;
    rejected boolean:=false;
BEGIN
    SELECT jsonb_agg(jsonb_build_object('code',c,'mid',CASE WHEN c='JPY' THEN 0.0271 ELSE 4.1 END)),
        string_agg('<tr><td>Name</td><td>'||CASE WHEN c='JPY' THEN '100 ' ELSE '1 ' END||c
            ||'</td><td>'||CASE WHEN c='JPY' THEN '2,7100' ELSE '4,1000' END||'</td></tr>','')
    INTO rates,rows FROM unnest(ARRAY['USD','EUR','GBP','CHF','JPY','CNY']) c;
    api:=jsonb_build_array(jsonb_build_object('table','A','no',ref,'effectiveDate',d,'rates',rates))::text;
    html:='<h1>Tabela nr '||ref||' z dnia '||d||'</h1><table>'||rows||'</table>';
    SELECT count(*) INTO before_rows FROM investment_os_internal.br_bronze_capture_v1;
    first:=investment_os_internal.br_bronze_nbp_capture_daily_pair_v1(d,api,html,stamp);
    second:=investment_os_internal.br_bronze_nbp_capture_daily_pair_v1(d,api,html,stamp+interval '1 minute');
    IF first IS DISTINCT FROM second OR jsonb_array_length(first->'facts')<>6
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>before_rows+2
       OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_capture_v1
           WHERE capture_id=(first->>'api_id')::uuid AND body=convert_to(api,'UTF8')
             AND body_sha256=first->>'api_sha256')
       OR NOT EXISTS (SELECT 1 FROM investment_os_internal.br_bronze_capture_v1
           WHERE capture_id=(first->>'html_id')::uuid AND body=convert_to(html,'UTF8')
             AND body_sha256=first->>'html_sha256')
    THEN RAISE EXCEPTION 'NBP_DAILY_CAPTURE_RESULT'; END IF;
    BEGIN
        PERFORM investment_os_internal.br_bronze_nbp_capture_daily_pair_v1(
            d,api,replace(html,'100 JPY','1 JPY'),stamp);
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM NOT LIKE 'NBP_DAILY_%' THEN RAISE; END IF;
        rejected:=true;
    END;
    IF NOT rejected OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>before_rows+2
       OR EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN ('anon','authenticated','service_role')
           AND has_function_privilege(oid,
               'investment_os_internal.br_bronze_nbp_capture_daily_pair_v1(date,text,text,timestamptz)',
               'EXECUTE'))
    THEN RAISE EXCEPTION 'NBP_DAILY_CAPTURE_ATOMICITY'; END IF;
END
$test$;
