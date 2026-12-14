DO $test$
DECLARE
    d date := DATE '2026-12-11';
    row1 jsonb := '{"issuer_cik":"0000000001","accession":"000000000126000001",
        "form":"10-K","filing_date":"2026-12-11","company_name":"Example One"}';
    row2 jsonb;
    payload jsonb;
    actual jsonb;
    bad jsonb;
    rejected boolean;
BEGIN
    row2 := row1 || '{"issuer_cik":"0000000002","form":"10-K/A","company_name":"Example Two"}';
    payload := jsonb_build_object('source_rows',2,'parsed_rows',2,'rows',jsonb_build_array(row1,row2));
    actual := investment_os_internal.br_silver_sec_daily_index_project_v1(
        payload,d,ARRAY['0000000001','0000000002']);
    IF actual->>'all_scope_rows' <> '2' OR jsonb_array_length(actual->'candidates') <> 2
        OR actual#>>'{candidates,1,issuer_cik}' <> '0000000002'
        OR actual#>>'{candidates,1,index_url}' <>
            'https://www.sec.gov/Archives/edgar/data/2/000000000126000001/0000000001-26-000001-index.htm'
        THEN RAISE EXCEPTION 'Positive projection failed';
    END IF;
    IF actual IS DISTINCT FROM investment_os_internal.br_silver_sec_daily_index_project_v1(
        jsonb_set(payload,'{rows}',jsonb_build_array(row2,row1)),d,
        ARRAY['0000000002','0000000001']) THEN
        RAISE EXCEPTION 'Replay ordering failed';
    END IF;
    IF jsonb_array_length(investment_os_internal.br_silver_sec_daily_index_project_v1(
        payload,d,ARRAY['0000000001'])->'candidates') <> 1 THEN
        RAISE EXCEPTION 'Scope filter failed';
    END IF;
    IF jsonb_array_length(investment_os_internal.br_silver_sec_daily_index_project_v1(
        payload,d,ARRAY['0000000003'])->'candidates') <> 0 THEN
        RAISE EXCEPTION 'Empty scoped result failed';
    END IF;
    PERFORM set_config('DateStyle','SQL, DMY',true);
    IF actual IS DISTINCT FROM investment_os_internal.br_silver_sec_daily_index_project_v1(
        payload,d,ARRAY['0000000001','0000000002']) THEN
        RAISE EXCEPTION 'DateStyle parity failed';
    END IF;
    FOREACH bad IN ARRAY ARRAY[
        jsonb_set(payload,'{rows}',jsonb_build_array(row1,row1)),
        jsonb_set(payload,'{rows,0,filing_date}','"2026-12-10"'),
        jsonb_set(payload,'{rows,0,filing_date}','"2026-12-12"'),
        jsonb_set(payload,'{rows,0,filing_date}','"2026-02-30"'),
        jsonb_set(payload,'{rows,0,accession}','"bad"'),
        jsonb_set(payload,'{rows,0,issuer_cik}','"0000000000"'),
        jsonb_set(payload,'{rows,0,company_name}','null'),
        jsonb_set(payload,'{source_rows}','3'),
        jsonb_set(payload,'{parsed_rows}','3'),
        jsonb_set(payload,'{rows}','[]')
    ] LOOP
        rejected := false;
        BEGIN
            PERFORM investment_os_internal.br_silver_sec_daily_index_project_v1(
                bad,d,ARRAY['0000000001','0000000002']);
        EXCEPTION WHEN OTHERS THEN
            rejected := true;
        END;
        IF NOT rejected THEN
            RAISE EXCEPTION 'Negative projection fixture accepted';
        END IF;
    END LOOP;
    IF has_function_privilege('anon',
        'investment_os_internal.br_silver_sec_daily_index_project_v1(jsonb,date,text[])','EXECUTE')
        OR has_function_privilege('authenticated',
        'investment_os_internal.br_silver_sec_daily_index_project_v1(jsonb,date,text[])','EXECUTE')
        OR has_function_privilege('service_role',
        'investment_os_internal.br_silver_sec_daily_index_project_v1(jsonb,date,text[])','EXECUTE') THEN
        RAISE EXCEPTION 'Unexpected client ACL';
    END IF;
END
$test$;
