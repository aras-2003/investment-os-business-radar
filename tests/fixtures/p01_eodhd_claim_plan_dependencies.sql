-- Synthetic plan projection for the disposable CI database. Not a deployed private routine.
-- Restore all eight synthetic routes removed by the single-route finalizer fixture.
INSERT INTO vault.decrypted_secrets
SELECT 'br_control_eodhd_route_'||lower(ticker)||'_v1',
    jsonb_build_object('process_id',process_id,'ticker',ticker,'symbol',symbol,'currency',currency,
        'source_profile','EODHD_CURRENT_EOD_V1','receipt_contract','BR_EODHD_CLAIMED_RECEIPT_V1',
        'approved',true,'raw_retention_approved',true,'retention_evidence','SYNTHETIC_TEST_ONLY')::text
FROM public.p01_route_fixture WHERE ticker<>'IUIT';
CREATE OR REPLACE FUNCTION public.decision_radar_eodhd_ingestion_plan_v1(p_symbol text)
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path=''
AS $fixture$
    SELECT jsonb_build_object('symbol',p_symbol,'status','READY_FOR_CAPTURE',
        'eligible_series',coalesce(jsonb_agg(indicator_code ORDER BY indicator_code)
            FILTER (WHERE status='APPROVED'),'[]'::jsonb),
        'series',coalesce(jsonb_agg(jsonb_build_object('indicator_code',indicator_code,
            'eligible',status='APPROVED',
            'reviewed_large_move_events',coalesce(evidence->'reviewed_large_move_events','[]'::jsonb),
            'reviewed_adjustment_events',coalesce(evidence->'reviewed_adjustment_events','[]'::jsonb))
            ORDER BY indicator_code),'[]'::jsonb))
    FROM investment_os_internal.eodhd_series_gate WHERE provider_symbol=p_symbol
$fixture$;
REVOKE ALL ON FUNCTION public.decision_radar_eodhd_ingestion_plan_v1(text)
    FROM PUBLIC,anon,authenticated,service_role;
