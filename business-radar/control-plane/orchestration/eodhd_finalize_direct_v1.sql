CREATE FUNCTION investment_os_internal.br_eodhd_finalize_direct_v1 (p_execution_id uuid, p_token text, p_receipt jsonb)
    RETURNS jsonb
    LANGUAGE plpgsql
    VOLATILE
    SECURITY INVOKER
    SET search_path = ''
    SET DateStyle = 'ISO, YMD'
    SET TimeZone = 'UTC'
    AS $function$
DECLARE
    a investment_os_internal.br_control_execution_v1%ROWTYPE;
    received_at timestamptz := clock_timestamp();
    route jsonb;
    bytes bytea;
    acquired timestamptz;
    saved_id uuid;
    sym text;
    target date;
    url text;
    failure text;
BEGIN
    SELECT
        *
    INTO
        a
    FROM
        investment_os_internal.br_control_execution_v1
    WHERE
        execution_id = p_execution_id
    FOR UPDATE;
    IF NOT FOUND THEN
        RETURN jsonb_build_object('status', 'UNKNOWN_EXECUTION');
    END IF;
    IF (p_receipt IS NULL AND p_token IS NOT NULL) OR (p_receipt IS NOT NULL AND (p_token IS NULL OR p_token !~ '^[0-9a-f]{64}$' OR a.claim_sha256 IS DISTINCT FROM encode(sha256 (convert_to(p_token, 'UTF8')), 'hex'))) THEN
        RETURN jsonb_build_object('status', 'CLAIM_REJECTED');
    END IF;
    route := investment_os_internal.br_eodhd_approved_route_v1 (a.process_id);
    IF route IS NULL OR a.transport_kind <> 'EDGE_CLAIM' OR a.response_role <> 'RECEIPT' THEN
        RETURN jsonb_build_object('status', 'UNKNOWN_PROCESS');
    END IF;
    sym := route ->> 'symbol';
    target := (a.slot_at AT TIME ZONE 'UTC')::date - 1;
    url := 'https://eodhd.com/api/eod/' || sym || '?from=' || (target - 364)::text || '&to=' || target::text || '&period=d&order=a&fmt=json';
    IF a.state = 'SUCCEEDED' THEN
        IF p_receipt IS NOT NULL AND (p_receipt ->> 'contract' IS DISTINCT FROM 'BR_EODHD_CLAIMED_RECEIPT_V1' OR p_receipt ->> 'execution_id' IS DISTINCT FROM a.execution_id::text OR NOT EXISTS (
            SELECT
                1
            FROM
                investment_os_internal.br_bronze_capture_v1
            WHERE
                capture_id = a.result_ref AND body_sha256 = p_receipt ->> 'body_sha256')) THEN
            RETURN jsonb_build_object('status', 'CLAIM_REJECTED');
        END IF;
        IF NOT investment_os_internal.br_eodhd_terminal_proof_v1 (a, sym, target) THEN
            RAISE EXCEPTION 'EODHD_TERMINAL_EVIDENCE_CONFLICT';
        END IF;
        RETURN jsonb_build_object('status', 'ALREADY_RECORDED', 'execution_id', a.execution_id, 'result_ref', a.result_ref, 'freshness_claim', FALSE);
    END IF;
    IF a.state <> 'REQUESTED' THEN
        RETURN jsonb_build_object('status', a.state, 'reason', a.reason);
    END IF;
    IF route -> 'authorized' IS DISTINCT FROM 'true'::jsonb THEN
        failure := 'AUTHORIZATION_REVOKED';
    END IF;
    IF failure IS NULL THEN
        IF p_receipt IS NULL THEN
            IF clock_timestamp() < a.expires_at THEN
                RETURN jsonb_build_object('status', 'PENDING');
            END IF;
            failure := 'RESPONSE_EXPIRED';
        ELSIF a.claimed_at IS NULL
                OR received_at NOT BETWEEN a.claimed_at AND a.expires_at
                OR clock_timestamp() >= a.expires_at
                OR octet_length(p_receipt::text)
                NOT BETWEEN 100 AND 1600000 THEN
                failure := 'RESPONSE_INVALID';
        END IF;
    END IF;
    IF failure IS NULL THEN
        BEGIN
            SELECT
                proof_body,
                proof_acquired
            INTO
                STRICT bytes,
                acquired
            FROM
                investment_os_internal.br_eodhd_validate_direct_v1 (a, route, p_receipt, received_at);
        EXCEPTION
            WHEN data_exception
                OR raise_exception
                OR no_data_found
                OR too_many_rows THEN
                failure := 'RESPONSE_INVALID';
        END;
    END IF;
    IF failure IS NULL THEN
        BEGIN
            INSERT INTO investment_os_internal.br_bronze_capture_v1 (source_profile, source_url, retrieved_at, recorded_at, media_type, parser_version, body)
                VALUES ('EODHD_CURRENT_EOD_V1', url, acquired, clock_timestamp(), 'application/json', '1.0.0', bytes)
            ON CONFLICT (source_profile, body_sha256)
                DO NOTHING;
                -- The content row keeps its original URL; the execution binds the new request window.
                SELECT
                    b.capture_id
                INTO
                    STRICT saved_id
                FROM
                    investment_os_internal.br_bronze_capture_v1 b
                WHERE
                    b.source_profile = 'EODHD_CURRENT_EOD_V1'
                    AND b.source_url = 'https://eodhd.com/api/eod/' || sym || '?from=' || to_char((b.retrieved_at AT TIME ZONE 'UTC')::date - 365, 'YYYY-MM-DD') || '&to=' || to_char((b.retrieved_at AT TIME ZONE 'UTC')::date - 1, 'YYYY-MM-DD') || '&period=d&order=a&fmt=json'
                    AND b.body_sha256 = encode(sha256 (bytes), 'hex')
                    AND b.body = bytes
                    AND b.media_type = 'application/json'
                    AND b.parser_version = '1.0.0'
                    AND b.retrieved_at <= acquired;
            INSERT INTO investment_os_internal.br_bronze_retrieval_event_v1 (execution_id, control_request_id, capture_id, response_sha256, response_hash_basis, retrieved_at)
                VALUES (a.execution_id, a.request_id, saved_id, encode(sha256 (bytes), 'hex'), 'ORIGINAL_HTTP_BYTES', acquired);
                UPDATE
                    investment_os_internal.br_control_execution_v1
                SET
                    state = 'SUCCEEDED',
                    finished_at = clock_timestamp(),
                    result_ref = saved_id
                WHERE
                    execution_id = a.execution_id;
        EXCEPTION
            WHEN data_exception
                OR integrity_constraint_violation
                OR no_data_found
                OR raise_exception THEN
                failure := 'ADAPTER_REJECTED';
        END;
END IF;
IF failure IS NOT NULL THEN
    UPDATE
        investment_os_internal.br_control_execution_v1
    SET
        state = 'FAILED',
        finished_at = clock_timestamp(),
        reason = failure
    WHERE
        execution_id = a.execution_id;
        RETURN jsonb_build_object('status', 'FAILED', 'reason', failure);
    END IF;
    RETURN jsonb_build_object('status', 'SUCCEEDED', 'execution_id', a.execution_id, 'result_ref', saved_id);
END;

$function$;

REVOKE ALL ON FUNCTION investment_os_internal.br_eodhd_finalize_direct_v1 (uuid, text, jsonb) FROM PUBLIC, anon, authenticated, service_role;
