-- Synthetic quota and ticket boundary, only in disposable PostgreSQL.
-- The actual private quota function must be qualified separately.
CREATE TABLE investment_os_internal.eodhd_capture_transport_tickets_v1(
    token_hash text PRIMARY KEY CHECK(token_hash ~ '^[0-9a-f]{64}$'),
    ticker text NOT NULL, issued_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL, claimed_at timestamptz,
    CHECK(expires_at>issued_at AND expires_at<=issued_at+interval '3 minutes')
);
CREATE TABLE investment_os_internal.eodhd_quota_daily(
    quota_date date PRIMARY KEY,reserved_calls int NOT NULL CHECK(reserved_calls BETWEEN 0 AND 20)
);
CREATE TABLE public.p01_quota_mode(mode text NOT NULL);
INSERT INTO public.p01_quota_mode VALUES('NORMAL');
CREATE FUNCTION public.decision_radar_eodhd_reserve_quota_v1(p_calls int)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path=''
AS $fixture$
DECLARE
    day date := (clock_timestamp() AT TIME ZONE 'UTC')::date;
    mode text;
    n int;
BEGIN
    SELECT m.mode INTO STRICT mode FROM public.p01_quota_mode m;
    IF p_calls<>2 THEN RAISE EXCEPTION 'fixture expected two calls'; END IF;
    INSERT INTO investment_os_internal.eodhd_quota_daily VALUES(day,0)
    ON CONFLICT(quota_date) DO NOTHING;
    UPDATE investment_os_internal.eodhd_quota_daily SET reserved_calls=reserved_calls+p_calls
    WHERE quota_date=day AND reserved_calls+p_calls<=20 RETURNING reserved_calls INTO n;
    IF NOT FOUND THEN RETURN jsonb_build_object('allowed',false); END IF;
    IF mode='DELAY' THEN PERFORM pg_sleep(2); END IF;
    IF mode='WRONG_DAY' THEN day:=day-1; END IF;
    RETURN jsonb_build_object('allowed',mode<>'REFUSE_AFTER_WRITE','quota_date',day);
END;
$fixture$;
