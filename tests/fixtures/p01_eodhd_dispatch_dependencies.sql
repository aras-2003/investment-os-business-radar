-- Mock network and private Silver boundary. No provider or real scheduler invocation.
CREATE TABLE net.mock_queue (
    id bigint GENERATED ALWAYS AS IDENTITY (START WITH 91000) PRIMARY KEY,
    url text NOT NULL, body jsonb NOT NULL, params jsonb NOT NULL,
    headers jsonb NOT NULL, timeout_ms integer NOT NULL
);
CREATE FUNCTION net.http_post(text,jsonb,jsonb,jsonb,integer)
RETURNS bigint LANGUAGE sql AS $mock$
    INSERT INTO net.mock_queue(url,body,params,headers,timeout_ms)
    VALUES($1,$2,$3,$4,$5) RETURNING id
$mock$;
CREATE TABLE investment_os_internal.br_eodhd_current_result_v1 (
    execution_id uuid PRIMARY KEY, selected jsonb NOT NULL
);
CREATE TABLE investment_os_internal.p01_publish_mode(mode text NOT NULL);
INSERT INTO investment_os_internal.p01_publish_mode VALUES('FAIL');
CREATE FUNCTION investment_os_internal.br_silver_eodhd_publish_event_v1(uuid,jsonb)
RETURNS jsonb LANGUAGE plpgsql AS $mock$
BEGIN
    IF jsonb_array_length($2->'DR_SCOPE_ETF_DAILY_CLOSE_RAW')<>252
        OR jsonb_array_length($2->'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED')<>252
        OR $2->'DR_SCOPE_ETF_DAILY_CLOSE_RAW' IS DISTINCT FROM $2->'DR_SCOPE_ETF_DAILY_CLOSE_ADJUSTED'
        THEN RAISE EXCEPTION 'SYNTHETIC_SELECTED_PAIR'; END IF;
    INSERT INTO investment_os_internal.br_eodhd_current_result_v1 VALUES($1,$2);
    IF (SELECT mode FROM investment_os_internal.p01_publish_mode)='FAIL'
        THEN RAISE EXCEPTION 'SYNTHETIC_PUBLISH_ROLLBACK'; END IF;
    RETURN jsonb_build_object('status','VERIFIED_WRITTEN','execution_id',$1);
END;
$mock$;
CREATE TABLE investment_os_internal.p01_dispatch_mock(process_id text PRIMARY KEY,status text NOT NULL);
INSERT INTO investment_os_internal.p01_dispatch_mock VALUES
    ('B.TREASURY.CAPTURE.001','NOT_DUE'),
    ('B.NBP.CAPTURE.001','NO_DUE_OCCURRENCE'),
    ('B.BLS.CAPTURE.001','NO_DUE_OCCURRENCE');
CREATE FUNCTION investment_os_internal.br_control_dispatch_execution_v1(text)
RETURNS jsonb LANGUAGE sql AS $mock$
    SELECT jsonb_build_object('status',status) FROM investment_os_internal.p01_dispatch_mock
    WHERE process_id=$1
$mock$;
CREATE FUNCTION investment_os_internal.br_control_dispatch_nbp_pair_v1()
RETURNS jsonb LANGUAGE sql AS $mock$
    SELECT jsonb_build_object('status',status) FROM investment_os_internal.p01_dispatch_mock
    WHERE process_id='B.NBP.CAPTURE.001'
$mock$;
CREATE FUNCTION investment_os_internal.br_control_dispatch_bls_single_v1()
RETURNS jsonb LANGUAGE sql AS $mock$
    SELECT jsonb_build_object('status',status) FROM investment_os_internal.p01_dispatch_mock
    WHERE process_id='B.BLS.CAPTURE.001'
$mock$;
CREATE FUNCTION investment_os_internal.br_control_finalize_execution_v3(uuid)
RETURNS jsonb LANGUAGE sql AS $mock$
    SELECT jsonb_build_object('status','MOCK_TREASURY_FINISH','execution_id',$1)
$mock$;
CREATE FUNCTION investment_os_internal.br_control_finish_nbp_pair_v1(uuid)
RETURNS jsonb LANGUAGE sql AS $mock$
    SELECT jsonb_build_object('status','MOCK_NBP_FINISH','execution_id',$1)
$mock$;
CREATE FUNCTION investment_os_internal.br_control_finish_bls_single_v1(uuid)
RETURNS jsonb LANGUAGE sql AS $mock$
    SELECT jsonb_build_object('status','MOCK_BLS_FINISH','execution_id',$1)
$mock$;
