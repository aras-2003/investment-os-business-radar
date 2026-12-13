-- Synthetic shared execution and Bronze dependencies for isolated event tests only.
CREATE SCHEMA IF NOT EXISTS investment_os_internal;
CREATE TABLE investment_os_internal.br_control_execution_v1(
    execution_id uuid PRIMARY KEY,state text,transport_kind text,claimed_at timestamptz,
    expires_at timestamptz,finished_at timestamptz,result_ref uuid,reason text,
    request_id bigint,requested_at timestamptz,process_id text
);
CREATE TABLE investment_os_internal.br_bronze_capture_v1(
    capture_id uuid PRIMARY KEY,source_profile text,source_url text,retrieved_at timestamptz,
    recorded_at timestamptz,media_type text,parser_version text,body bytea,body_sha256 text,
    UNIQUE(source_profile,body_sha256)
);
CREATE TABLE investment_os_internal.eodhd_event_test_gate(allowed boolean);
INSERT INTO investment_os_internal.eodhd_event_test_gate VALUES(true);
CREATE FUNCTION public.decision_radar_eodhd_ingestion_plan_v1(p_symbol text)
RETURNS jsonb LANGUAGE sql STABLE SET search_path=''
AS $fixture$
    SELECT jsonb_build_object('status',CASE WHEN allowed AND p_symbol='SYNTH.LSE'
        THEN 'READY_FOR_CAPTURE' ELSE 'BLOCKED' END,'eligible_series',
        jsonb_build_array('DR_SCOPE_ETF_DAILY_CLOSE_RAW','DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED'))
    FROM investment_os_internal.eodhd_event_test_gate
$fixture$;
CREATE FUNCTION investment_os_internal.eodhd_expected_sessions_v1(p_symbol text,p_from date,p_to date)
RETURNS date[] LANGUAGE sql IMMUTABLE SET search_path=''
AS $fixture$
    SELECT array_agg(p_from+i ORDER BY i) FROM generate_series(0,199) i
    WHERE p_symbol='SYNTH.LSE' AND p_to-p_from=364
$fixture$;
INSERT INTO investment_os_internal.br_bronze_capture_v1
SELECT '00000000-0000-0000-0000-000000000001','EODHD_CURRENT_EOD_V1',
    'https://eodhd.com/api/eod/SYNTH.LSE?from=2025-01-01&to=2025-12-31&period=d&order=a&fmt=json',
    TIMESTAMPTZ '2026-01-01 08:00+00',TIMESTAMPTZ '2026-01-01 08:01+00',
    'application/json','1.0.0',body,encode(sha256(body),'hex')
FROM (
    SELECT convert_to(jsonb_agg(jsonb_build_object('date',DATE '2025-01-01'+i,'open',10,
        'high',12,'low',9,'close',11,'adjusted_close',10,'volume',100) ORDER BY i)::text,'UTF8') body
    FROM generate_series(0,199) i
) s;
INSERT INTO investment_os_internal.br_control_execution_v1 VALUES
    ('00000000-0000-0000-0000-000000000010','SUCCEEDED','EDGE_CLAIM',
        '2026-01-01 07:59+00','2026-01-01 08:03+00','2026-01-01 08:02+00',
        '00000000-0000-0000-0000-000000000001',NULL,
        1,'2026-01-01 07:58+00','B.SYNTH.CAPTURE.001'),
    ('00000000-0000-0000-0000-000000000011','SUCCEEDED','EDGE_CLAIM',
        '2026-01-01 09:59+00','2026-01-01 10:03+00','2026-01-01 10:02+00',
        '00000000-0000-0000-0000-000000000001',NULL,
        2,'2026-01-01 09:58+00','B.SYNTH.CAPTURE.001');
