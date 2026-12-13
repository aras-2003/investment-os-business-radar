-- Extends eodhd_publish_current_storage.sql; synthetic isolated shared execution shape.
CREATE TABLE investment_os_internal.br_control_execution_v1(
    execution_id uuid PRIMARY KEY,state text,transport_kind text,claimed_at timestamptz,
    expires_at timestamptz,finished_at timestamptz,result_ref uuid,reason text,
    request_id bigint,requested_at timestamptz,process_id text
);
