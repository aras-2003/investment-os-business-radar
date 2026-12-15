-- Synthetic disposable PostgreSQL only. No real transport, calendar or authority.
CREATE SCHEMA net;
CREATE TABLE net._http_response(
    id bigint PRIMARY KEY, created timestamptz NOT NULL, status_code int,
    timed_out boolean, error_msg text, content text
);
DELETE FROM vault.decrypted_secrets WHERE name<>'br_control_eodhd_route_iuit_v1';
CREATE FUNCTION investment_os_internal.eodhd_expected_sessions_v1(
    p_symbol text,p_start date,p_end date
)
RETURNS date[] LANGUAGE sql STABLE SECURITY INVOKER SET search_path=''
AS $fixture$
    SELECT array_agg(p_start+i ORDER BY i)
    FROM (SELECT i FROM generate_series(0,p_end-p_start) i
        WHERE extract(isodow FROM p_start+i) BETWEEN 1 AND 5
        ORDER BY i LIMIT 252) s
    WHERE p_symbol='IUIT.LSE' AND p_end-p_start=364
$fixture$;
