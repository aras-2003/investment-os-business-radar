-- Read-only acceptance for one exact execution. Bind br_p01.* session-local settings
-- from independently verified private finalizer evidence; missing settings fail closed.
-- PASS_DB_READBACK does not authenticate transport, quota binding or protected release.
WITH params AS MATERIALIZED (
    SELECT nullif(current_setting('br_p01.execution_id',true),'')::uuid execution_id,
        nullif(current_setting('br_p01.process_id',true),'')::text process_id,
        nullif(current_setting('br_p01.request_id',true),'')::bigint request_id,
        nullif(current_setting('br_p01.symbol',true),'')::text symbol,
        nullif(current_setting('br_p01.body_sha256',true),'')::text body_sha256,
        nullif(current_setting('br_p01.retrieved_at',true),'')::timestamptz retrieved_at,
        nullif(current_setting('br_p01.expected_status',true),'')::text expected_status,
        nullif(current_setting('br_p01.as_of',true),'')::timestamptz as_of
), event_scope AS (
    SELECT a.execution_id,a.control_request_id,a.capture_id,a.response_sha256 AS body_sha256,
        a.retrieved_at,a.recorded_at,
        split_part(split_part(c.source_url,'/api/eod/',2),'?',1) AS provider_symbol,
        (a.retrieved_at AT TIME ZONE 'UTC')::date-365 AS window_start,
        (a.retrieved_at AT TIME ZONE 'UTC')::date-1 AS window_end
    FROM params p JOIN investment_os_internal.br_bronze_retrieval_event_v1 a ON a.execution_id=p.execution_id
    JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=a.capture_id
    WHERE a.response_hash_basis='ORIGINAL_HTTP_BYTES'
), bound AS (
    SELECT r.*,s.instrument_id,s.raw_code,s.adjusted_code,s.raw_revision,s.adjusted_revision,
        s.status,s.session_count,s.facts_written,s.recorded_at result_at,c.body,p.as_of
    FROM params p
    JOIN event_scope r ON r.execution_id=p.execution_id
    JOIN investment_os_internal.br_eodhd_current_result_v1 s ON s.execution_id=r.execution_id
        AND s.provider_symbol=r.provider_symbol
    JOIN investment_os_internal.br_control_execution_v1 x ON x.execution_id=r.execution_id
        AND x.result_ref=r.capture_id AND x.request_id=r.control_request_id
    JOIN investment_os_internal.br_bronze_capture_v1 c ON c.capture_id=r.capture_id
    CROSS JOIN LATERAL (SELECT investment_os_internal.br_eodhd_approved_route_v1(x.process_id) route) auth
    WHERE isfinite(p.as_of) AND p.as_of<=clock_timestamp() AND auth.route->'authorized'='true'::jsonb
        AND x.process_id=p.process_id AND x.request_id=p.request_id
        AND x.state='SUCCEEDED' AND x.transport_kind='EDGE_CLAIM' AND x.response_role='RECEIPT'
        AND x.claimed_at IS NOT NULL AND x.reason IS NULL AND isfinite(x.slot_at)
        AND r.provider_symbol=p.symbol AND r.provider_symbol=auth.route->>'symbol'
        AND s.raw_code=auth.route#>>'{codes,0}' AND s.adjusted_code=auth.route#>>'{codes,1}'
        AND (r.retrieved_at AT TIME ZONE 'UTC')::date=(x.slot_at AT TIME ZONE 'UTC')::date
        AND r.body_sha256=p.body_sha256
        AND r.retrieved_at=p.retrieved_at AND s.status=p.expected_status
        AND r.retrieved_at BETWEEN x.claimed_at AND least(x.finished_at,x.expires_at)
        AND c.retrieved_at<=r.retrieved_at AND c.recorded_at<=r.recorded_at
        AND r.recorded_at<=x.finished_at AND x.finished_at<=s.recorded_at AND s.recorded_at<=p.as_of
        AND c.source_profile='EODHD_CURRENT_EOD_V1'
        AND c.source_url='https://eodhd.com/api/eod/'||r.provider_symbol
            ||'?from='||to_char((c.retrieved_at AT TIME ZONE 'UTC')::date-365,'YYYY-MM-DD')
            ||'&to='||to_char((c.retrieved_at AT TIME ZONE 'UTC')::date-1,'YYYY-MM-DD')
            ||'&period=d&order=a&fmt=json'
        AND c.media_type='application/json' AND c.parser_version='1.0.0'
        AND octet_length(c.body) BETWEEN 1 AND 1048576 AND c.body_sha256=r.body_sha256
        AND encode(sha256(c.body),'hex')=r.body_sha256
        AND r.window_end-r.window_start=364
        AND r.window_end=(r.retrieved_at AT TIME ZONE 'UTC')::date-1
        AND ((s.status='VERIFIED_WRITTEN' AND s.facts_written=2*s.session_count)
            OR (s.status='VERIFIED_NO_CHANGE' AND s.facts_written=0))
), decoded AS (
    SELECT b.*,investment_os_internal.br_silver_eodhd_decode_close_v1(
        b.body,b.body_sha256,investment_os_internal.eodhd_expected_sessions_v1(
            b.provider_symbol,b.window_start,b.window_end)) data
    FROM bound b
), series AS (
    SELECT d.*,k.code,k.revision,k.expected_rows,k.expected_sha
    FROM decoded d
    CROSS JOIN LATERAL (VALUES
        (d.raw_code,d.raw_revision,d.data->'raw_rows',d.data->>'raw_sha256'),
        (d.adjusted_code,d.adjusted_revision,d.data->'adjusted_rows',d.data->>'adjusted_sha256')
    ) k(code,revision,expected_rows,expected_sha)
    WHERE d.data->>'status'='DECODED_NOT_QUALIFIED' AND (d.data->>'session_count')::int=d.session_count
), checked AS (
    SELECT k.*,v.retrieved_at original_retrieved,g.currency,f.n,f.rows,f.fields_ok,
        public.decision_radar_eodhd_read_vintage_v1(k.provider_symbol,k.code,k.as_of) reader,
        EXISTS (
            SELECT 1 FROM public.decision_radar_ingestion_receipts r
            WHERE r.run_key='EODHD-VINTAGE-'||k.provider_symbol||'-R'||k.revision::text
                AND r.indicator_code=k.code AND r.source_provider=c.provider
                AND r.source_url=c.source_url AND r.status='SAVED_VERIFIED' AND r.scoped_fact_ids=f.ids
                AND r.notes->>'vintage_sha256'=v.content_sha256
                AND (r.notes->>'original_retrieved_at')::timestamptz=v.retrieved_at
                AND (r.notes->>'original_vintage_recorded_at')::timestamptz=v.recorded_at
                AND r.recorded_at<=k.result_at
        ) projected_ok
    FROM series k
    JOIN investment_os_internal.eodhd_vintage_receipts v
        ON v.instrument_id=k.instrument_id AND v.provider_symbol=k.provider_symbol
        AND v.indicator_code=k.code AND v.revision_number=k.revision
        AND v.window_start=k.window_start AND v.window_end=k.window_end
        AND v.session_count=k.session_count AND v.content_sha256=k.expected_sha
        AND v.retrieved_at<=v.recorded_at AND v.recorded_at<=k.result_at AND v.retrieved_at<=k.retrieved_at
        AND (k.status<>'VERIFIED_WRITTEN' OR v.retrieved_at=k.retrieved_at)
    JOIN investment_os_internal.eodhd_series_gate g ON g.instrument_id=k.instrument_id
        AND g.provider_symbol=k.provider_symbol AND g.indicator_code=k.code AND g.status='APPROVED'
        AND g.evidence @> '{"production_approved":true}'
    JOIN public.market_source_candidates c ON c.candidate_id=g.candidate_id AND c.indicator_code=g.indicator_code
        AND c.automation_status='APPROVED' AND c.access_cost_pln=0
    JOIN public.market_indicators i ON i.indicator_code=g.indicator_code AND i.is_enabled
    CROSS JOIN LATERAL (
        SELECT count(*) n,array_agg(f.fact_id ORDER BY f.period_end) ids,
            jsonb_agg(jsonb_build_object('date',f.period_end,'value',trim_scale(f.observed_value))
                ORDER BY f.period_end) rows,
            bool_and((
                f.period_type='SESSION' AND f.period_start=f.period_end AND f.currency=g.currency
                AND f.unit=i.unit AND f.source_url=c.source_url AND f.quality_status='VERIFIED'
                AND f.basis=CASE WHEN k.code=k.raw_code THEN 'RAW_CLOSE' ELSE 'DIVIDEND_SPLIT_ADJUSTED_CLOSE' END
                AND f.retrieved_at=v.retrieved_at AND f.published_at IS NULL
                AND f.metadata->>'vintage_sha256'=v.content_sha256
                AND f.metadata->>'window_start'=v.window_start::text
                AND f.metadata->>'window_end'=v.window_end::text
                AND f.metadata->>'vintage_revision'=v.revision_number::text
                AND f.metadata->>'ingestion_contract'='eodhd_full_vintage_v1'
            ) IS TRUE) fields_ok
        FROM public.decision_radar_scoped_raw_facts f
        WHERE f.instrument_id=k.instrument_id AND f.indicator_code=k.code
            AND f.source_series_code=k.provider_symbol AND f.source_provider=c.provider
            AND f.revision_number=k.revision
    ) f
), pass AS (
    SELECT *, (n=session_count AND fields_ok AND rows=expected_rows AND projected_ok
        AND encode(sha256(convert_to(rows::text,'UTF8')),'hex')=expected_sha
        AND reader->>'status'='QUALIFIED_VINTAGE' AND reader->>'revision'=revision::text
        AND reader->>'sha256'=expected_sha AND reader->>'currency'=currency
        AND reader->'rows'=expected_rows) IS TRUE ok
    FROM checked
)
SELECT jsonb_build_object(
    'status',CASE WHEN (SELECT count(*) FROM bound)=1 AND count(*)=2
        AND count(*) FILTER(WHERE ok)=2 AND count(DISTINCT original_retrieved)=1
        AND count(DISTINCT currency)=1 THEN 'PASS_DB_READBACK' ELSE 'BLOCKED_DB_READBACK' END,
    'bound_events',(SELECT count(*) FROM bound),'series_checked',count(*),
    'series_passed',count(*) FILTER(WHERE ok),'values_checked',coalesce(sum(n),0),
    'values_passed',coalesce(sum(n) FILTER(WHERE ok),0),
    'scope','DB readback only; trusted transport, quotas and protected release must be separately verified'
) acceptance
FROM pass;
