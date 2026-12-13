-- Synthetic event-only contract rehearsal. No source authorization or HTTP.
DO $test$
DECLARE
    t timestamptz := clock_timestamp()-interval '2 minutes';
    etf uuid;
    eod uuid;
    id1 uuid := gen_random_uuid();
    id2 uuid := gen_random_uuid();
    id3 uuid := gen_random_uuid();
    id4 uuid := gen_random_uuid();
    id5 uuid := gen_random_uuid();
    id6 uuid := gen_random_uuid();
    hash text;
    first_stamp timestamptz;
    scenario record;
    rejected boolean;
BEGIN
    INSERT INTO investment_os_internal.br_bronze_capture_v1(
        source_profile,source_url,retrieved_at,recorded_at,media_type,parser_version,body
    ) VALUES('ETFIQ_COMPUTED_PAGE_V1','https://etfiq.com/funds/spy/technical/',t,
        clock_timestamp(),'application/vnd.br.etfiq-computed+json','1.0.0',convert_to('{}','UTF8'))
    RETURNING capture_id INTO etf;
    INSERT INTO investment_os_internal.br_bronze_capture_v1(
        source_profile,source_url,retrieved_at,recorded_at,media_type,parser_version,body
    ) VALUES('EODHD_CURRENT_EOD_V1','https://eodhd.com/api/eod/IUIT.LSE',t,
        clock_timestamp(),'application/json','1.0.0',convert_to('[]','UTF8'))
    RETURNING capture_id,body_sha256 INTO eod,hash;
    INSERT INTO investment_os_internal.br_control_execution_v1(
        execution_id,request_id,transport_kind,state,requested_at,expires_at,claimed_at,finished_at,result_ref
    ) VALUES
        (id1,101,'DIRECT_ETFIQ_PAGE','REQUESTED',t-interval '1 second',t+interval '10 minutes',NULL,NULL,NULL),
        (id2,102,'DIRECT_ETFIQ_PAGE','REQUESTED',t-interval '1 second',t+interval '10 minutes',NULL,NULL,NULL),
        (id3,103,'EDGE_CLAIM','SUCCEEDED',t-interval '2 seconds',t+interval '10 minutes',
            t-interval '1 second',clock_timestamp(),eod),
        (id4,104,'EDGE_CLAIM','SUCCEEDED',t-interval '2 seconds',t+interval '10 minutes',
            t-interval '1 second',clock_timestamp(),eod),
        (id5,105,'DIRECT_ETFIQ_PAGE','REQUESTED',t-interval '1 second',t+interval '10 minutes',NULL,NULL,NULL),
        (id6,106,'DIRECT_ETFIQ_PAGE','SUCCEEDED',t-interval '1 second',t+interval '10 minutes',
            NULL,clock_timestamp(),gen_random_uuid());
    IF investment_os_internal.br_bronze_record_retrieval_event_v1(id1,101,etf,repeat('a',64),t)<>1
        OR investment_os_internal.br_bronze_record_retrieval_event_v1(
            id2,102,etf,repeat('b',64),t+interval '1 second')<>1
        OR investment_os_internal.br_bronze_record_retrieval_event_v1(id3,103,eod,hash,t)<>1
        OR investment_os_internal.br_bronze_record_retrieval_event_v1(
            id4,104,eod,hash,t+interval '1 second')<>1
    THEN RAISE EXCEPTION 'EVENT_FIRST_INSERT'; END IF;
    SELECT recorded_at INTO STRICT first_stamp FROM investment_os_internal.br_bronze_retrieval_event_v1
    WHERE execution_id=id1;
    UPDATE investment_os_internal.br_control_execution_v1
    SET state='SUCCEEDED',finished_at=clock_timestamp(),result_ref=gen_random_uuid() WHERE execution_id=id1;
    IF investment_os_internal.br_bronze_record_retrieval_event_v1(id1,101,etf,repeat('a',64),t)<>0
        OR investment_os_internal.br_bronze_record_retrieval_event_v1(id3,103,eod,hash,t)<>0
        OR first_stamp IS DISTINCT FROM (
            SELECT recorded_at FROM investment_os_internal.br_bronze_retrieval_event_v1 WHERE execution_id=id1)
    THEN RAISE EXCEPTION 'EVENT_REPLAY'; END IF;
    FOR scenario IN SELECT * FROM (VALUES
        (id1,101::bigint,etf,repeat('c',64),t),
        (id2,101::bigint,etf,repeat('b',64),t+interval '1 second'),
        (id3,103::bigint,eod,repeat('f',64),t),
        (id5,105::bigint,eod,hash,t),
        (id5,105::bigint,etf,repeat('a',64),t-interval '1 minute'),
        (id5,105::bigint,etf,repeat('a',64),clock_timestamp()+interval '1 minute'),
        (id6,106::bigint,etf,repeat('a',64),t)
    ) AS q(id,req,cap,digest,stamp)
    LOOP
        rejected:=false;
        BEGIN
            PERFORM investment_os_internal.br_bronze_record_retrieval_event_v1(
                scenario.id,scenario.req,scenario.cap,scenario.digest,scenario.stamp);
        EXCEPTION WHEN raise_exception THEN rejected:=true;
        END;
        IF NOT rejected THEN RAISE EXCEPTION 'EVENT_INVALID_ACCEPTED'; END IF;
    END LOOP;
    BEGIN
        PERFORM investment_os_internal.br_bronze_record_retrieval_event_v1(id5,105,etf,repeat('a',64),t);
        RAISE EXCEPTION 'EVENT_ROLLBACK';
    EXCEPTION WHEN raise_exception THEN
        IF SQLERRM<>'EVENT_ROLLBACK' THEN RAISE; END IF;
    END;
    IF (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>4
        OR (SELECT count(DISTINCT capture_id) FROM investment_os_internal.br_bronze_retrieval_event_v1)<>2
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1
            WHERE response_hash_basis='DECODED_HTTP_TEXT_UTF8')<>2
        OR (SELECT count(*) FROM investment_os_internal.br_bronze_retrieval_event_v1
            WHERE response_hash_basis='ORIGINAL_HTTP_BYTES')<>2
        OR has_table_privilege('anon','investment_os_internal.br_bronze_retrieval_event_v1','SELECT')
        OR has_table_privilege('authenticated','investment_os_internal.br_bronze_retrieval_event_v1','INSERT')
        OR has_table_privilege('service_role','investment_os_internal.br_bronze_retrieval_event_v1','INSERT')
        OR has_function_privilege('service_role',
            'investment_os_internal.br_bronze_record_retrieval_event_v1(uuid,bigint,uuid,text,timestamptz)','EXECUTE')
    THEN RAISE EXCEPTION 'EVENT_SCOPE_OR_ACL'; END IF;
END;
$test$;
