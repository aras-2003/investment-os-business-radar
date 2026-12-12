DO $test$
DECLARE
    e investment_os_internal.br_control_execution_v1%ROWTYPE;
    api text;
    html text;
    rates jsonb;
    rows text;
    ref text;
    result jsonb;
BEGIN
    SELECT * INTO STRICT e FROM investment_os_internal.br_control_execution_v1
    WHERE process_id='B.NBP.CAPTURE.001' AND state='REQUESTED';
    ref:='001/A/NBP/'||extract(year FROM e.expected_date)::text;
    SELECT jsonb_agg(jsonb_build_object('code',c,'mid',CASE WHEN c='JPY' THEN 0.0271 ELSE 4.1 END)),
        string_agg('<tr><td>Name</td><td>'||CASE WHEN c='JPY' THEN '100 ' ELSE '1 ' END||c
            ||'</td><td>'||CASE WHEN c='JPY' THEN '2,7100' ELSE '4,1000' END||'</td></tr>','')
    INTO rates,rows FROM unnest(ARRAY['USD','EUR','GBP','CHF','JPY','CNY']) c;
    api:=jsonb_build_array(jsonb_build_object('table','A','no',ref,'effectiveDate',e.expected_date,
        'rates',rates))::text;
    html:='<h1>Tabela nr '||ref||' z dnia '||e.expected_date||'</h1><table>'||rows||'</table>';
    result:=investment_os_internal.br_control_finalize_nbp_pair_v1(e.execution_id);
    IF result->>'status'<>'PENDING' THEN RAISE EXCEPTION 'FINALIZER_PENDING'; END IF;
    INSERT INTO net._http_response VALUES (e.request_id,200,'application/json',false,NULL,e.requested_at,api),
        (e.secondary_request_id,200,'text/html',false,NULL,e.requested_at,html);
    result:=investment_os_internal.br_control_finalize_nbp_pair_v1(e.execution_id);
    IF result->>'status'<>'ADAPTER_REJECTED'
       OR EXISTS(SELECT 1 FROM investment_os_internal.br_bronze_capture_v1)
       OR EXISTS(SELECT 1 FROM public.market_observations)
       OR EXISTS(SELECT 1 FROM public.decision_radar_ingestion_receipts)
       OR NOT EXISTS(SELECT 1 FROM investment_os_internal.br_control_execution_v1
           WHERE execution_id=e.execution_id AND state='REQUESTED')
    THEN RAISE EXCEPTION 'FINALIZER_LATE_ROLLBACK'; END IF;
    UPDATE public.ci_nbp_late_failure SET enabled=false;
    result:=investment_os_internal.br_control_finalize_nbp_pair_v1(e.execution_id);
    IF result->>'status'<>'SUCCEEDED'
       OR (SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1)<>2
       OR (SELECT count(*) FROM public.market_observations)<>6
       OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts
           WHERE notes->>'provenance_kind'='AUTOMATED_WORKER_BOUND')<>6
       OR NOT EXISTS(SELECT 1 FROM public.ci_nbp_occurrence WHERE status='RESOLVED')
       OR NOT EXISTS(SELECT 1 FROM investment_os_internal.br_control_execution_v1 x
           JOIN public.decision_radar_ingestion_receipts r ON r.receipt_id=x.result_ref
           WHERE x.execution_id=e.execution_id AND x.state='SUCCEEDED'
             AND r.indicator_code='DR_RAW_NBP_USDPLN_MID')
    THEN RAISE EXCEPTION 'FINALIZER_SUCCESS'; END IF;
    result:=investment_os_internal.br_control_finalize_nbp_pair_v1(e.execution_id);
    IF result->>'status'<>'SUCCEEDED'
       OR (SELECT count(*) FROM public.market_observations)<>6
       OR (SELECT count(*) FROM public.decision_radar_ingestion_receipts)<>6
    THEN RAISE EXCEPTION 'FINALIZER_REPLAY'; END IF;
END
$test$;
