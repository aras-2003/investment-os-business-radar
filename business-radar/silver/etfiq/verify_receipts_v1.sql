-- Verify that the source-scoped trigger actually bound every written receipt.
CREATE FUNCTION investment_os_internal.br_silver_etfiq_verify_receipts_v1(
    p_execution_id uuid,
    p_bound jsonb,
    p_event_at timestamptz,
    p_as_of timestamptz
)
RETURNS void
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = ''
SET DateStyle = 'ISO, YMD'
SET TimeZone = 'UTC'
AS $function$
DECLARE
    run_id text := 'AUTO-ETFIQ-PAGE-'||p_execution_id;
    provider constant text := 'ETFIQ computed metrics';
    n integer;
BEGIN
    IF p_execution_id IS NULL OR p_event_at IS NULL OR p_as_of IS NULL
        OR NOT isfinite(p_event_at) OR NOT isfinite(p_as_of) OR p_as_of<p_event_at
        OR jsonb_typeof(p_bound) IS DISTINCT FROM 'array'
    THEN RAISE EXCEPTION 'ETFIQ_RECEIPT_INPUT'; END IF;
    n:=jsonb_array_length(p_bound);
    IF n NOT BETWEEN 1 AND 55 OR octet_length(p_bound::text)>262144
    THEN RAISE EXCEPTION 'ETFIQ_RECEIPT_COUNT'; END IF;
    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(p_bound) j
        WHERE jsonb_typeof(j) IS DISTINCT FROM 'object'
            OR coalesce(j->>'indicator_code','')=''
            OR coalesce(j->>'occurrence_id','') !~ '^[1-9][0-9]{0,18}$'
            OR coalesce(j->>'status','') NOT IN
                ('EXACT_VINTAGE','STALE_VINTAGE','PERCENT_NOT_PUBLISHED','INVALID_SCHEMA')
            OR jsonb_typeof(j->'lineage') IS DISTINCT FROM 'object'
            OR coalesce(j#>>'{lineage,capture_id}','') !~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
            OR coalesce(j#>>'{lineage,request_id}','') !~ '^[1-9][0-9]{0,18}$'
            OR coalesce(j#>>'{lineage,response_sha256}','') !~ '^[0-9a-f]{64}$'
            OR coalesce(j#>>'{lineage,source_url}','')=''
            OR (j->>'status'='EXACT_VINTAGE' AND jsonb_typeof(j->'projection') IS DISTINCT FROM 'object')
            OR (j->>'status'<>'EXACT_VINTAGE' AND j->'projection' IS DISTINCT FROM 'null'::jsonb)
    ) THEN RAISE EXCEPTION 'ETFIQ_RECEIPT_TARGET'; END IF;
    IF (SELECT count(DISTINCT j->>'indicator_code') FROM jsonb_array_elements(p_bound) j)<>n
        OR (SELECT count(DISTINCT (j->>'occurrence_id')::bigint) FROM jsonb_array_elements(p_bound) j)<>n
    THEN RAISE EXCEPTION 'ETFIQ_RECEIPT_TARGET'; END IF;
    IF (
        SELECT count(*) FROM public.decision_radar_ingestion_receipts
        WHERE run_key=run_id AND source_provider=provider
    )<>n THEN RAISE EXCEPTION 'ETFIQ_RECEIPT_COUNT'; END IF;
    IF EXISTS (
        SELECT 1 FROM jsonb_array_elements(p_bound) j
        LEFT JOIN public.decision_radar_ingestion_receipts r
            ON r.run_key=run_id AND r.source_provider=provider AND r.indicator_code=j->>'indicator_code'
        WHERE r.receipt_id IS NULL OR r.source_url IS DISTINCT FROM j#>>'{lineage,source_url}'
            OR r.recorded_at<p_event_at OR r.recorded_at>p_as_of
            OR cardinality(r.scoped_fact_ids)<>0 OR r.notes ? 'group_payload'
            OR r.notes->>'provenance_kind' IS DISTINCT FROM 'AUTOMATED_WORKER_BOUND'
            OR r.notes#>>'{worker_evidence,execution_id}' IS DISTINCT FROM p_execution_id::text
            OR r.notes#>'{worker_evidence,registered_scope_ids}' IS DISTINCT FROM
                jsonb_build_array((j->>'occurrence_id')::bigint)
            OR r.notes#>>'{worker_evidence,capture_id}' IS DISTINCT FROM j#>>'{lineage,capture_id}'
            OR r.notes#>>'{worker_evidence,request_id}' IS DISTINCT FROM j#>>'{lineage,request_id}'
            OR r.notes#>>'{worker_evidence,response_sha256}' IS DISTINCT FROM j#>>'{lineage,response_sha256}'
            OR (r.notes-ARRAY['provenance_kind','worker_evidence']) IS DISTINCT FROM
                investment_os_internal.br_silver_etfiq_receipt_notes_v1(p_execution_id,j,
                    (r.notes#>>'{matched_existing_ids,0}')::bigint)
            OR NOT (CASE WHEN j->>'status'='EXACT_VINTAGE' THEN
                (r.status='SAVED_VERIFIED' AND cardinality(r.observation_ids)=1
                    AND r.notes->'matched_existing_ids'='[]'::jsonb)
                OR (r.status='NO_NEW_DATA' AND cardinality(r.observation_ids)=0
                    AND jsonb_array_length(r.notes->'matched_existing_ids')=1)
                ELSE r.status='FAILED' AND cardinality(r.observation_ids)=0
                    AND r.notes->'matched_existing_ids'='[]'::jsonb END)
            OR (j->>'status'='EXACT_VINTAGE' AND NOT EXISTS (
                SELECT 1 FROM public.market_observations o WHERE o.observation_id=
                    coalesce(r.observation_ids[1],(r.notes#>>'{matched_existing_ids,0}')::bigint)
                    AND investment_os_internal.br_silver_etfiq_fact_matches_v1(to_jsonb(o),j->'projection',p_event_at)
                    AND (r.status<>'SAVED_VERIFIED' OR o.retrieved_at=p_event_at)
                    AND public.decision_radar_global_input_valid_v1(o.observation_id,r.recorded_at)
            ))
    ) THEN RAISE EXCEPTION 'ETFIQ_RECEIPT_BINDING'; END IF;
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_etfiq_verify_receipts_v1(uuid,jsonb,timestamptz,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
