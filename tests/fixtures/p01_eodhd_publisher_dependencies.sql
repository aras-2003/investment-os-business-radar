-- Disposable CI substitute for the private canonical writer and reader, not the real methodology.
-- Install only after the actual committed Bronze/finalizer baseline in an isolated database.
CREATE TABLE investment_os_internal.eodhd_vintage_receipts(
    instrument_id uuid NOT NULL, provider_symbol text NOT NULL, indicator_code text NOT NULL,
    revision_number int NOT NULL, window_start date NOT NULL, window_end date NOT NULL,
    session_count int NOT NULL, content_sha256 text NOT NULL, retrieved_at timestamptz NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(), currency text NOT NULL, rows jsonb NOT NULL,
    PRIMARY KEY(instrument_id,provider_symbol,indicator_code,revision_number)
);
CREATE TABLE public.decision_radar_scoped_raw_facts(
    instrument_id uuid NOT NULL, indicator_code text NOT NULL, period_end date NOT NULL,
    observed_value numeric NOT NULL, retrieved_at timestamptz NOT NULL,
    PRIMARY KEY(instrument_id,indicator_code,period_end)
);
CREATE TABLE public.decision_radar_ingestion_receipts(
    instrument_id uuid NOT NULL, indicator_code text NOT NULL,
    PRIMARY KEY(instrument_id,indicator_code)
);
CREATE FUNCTION public.decision_radar_eodhd_read_vintage_v1(
    p_symbol text,p_indicator text,p_as_of timestamptz
)
RETURNS jsonb LANGUAGE sql STABLE SET search_path=''
AS $fixture$
    SELECT jsonb_build_object('status','QUALIFIED_VINTAGE','symbol',provider_symbol,
        'indicator_code',indicator_code,'revision',revision_number,'currency',currency,
        'window_start',window_start,'window_end',window_end,'session_count',session_count,
        'sha256',content_sha256,'retrieved_at',retrieved_at,'recorded_at',recorded_at,'rows',rows)
    FROM investment_os_internal.eodhd_vintage_receipts
    WHERE provider_symbol=p_symbol AND indicator_code=p_indicator
        AND recorded_at<=p_as_of AND retrieved_at<=p_as_of
    ORDER BY revision_number DESC LIMIT 1
$fixture$;
-- Deliberately only supports the single same-window, same-payload synthetic regression.
-- No claim of parity with the real private writer, its checks, or its revision algorithm.
CREATE FUNCTION public.decision_radar_eodhd_ingest_capture_v1(
    p_symbol text,p_from date,p_to date,p_retrieved_at timestamptz,p_series jsonb
)
RETURNS jsonb LANGUAGE plpgsql VOLATILE SECURITY INVOKER SET search_path=''
AS $fixture$
DECLARE
    code text;
    pair_rows jsonb;
    digest text;
    g record;
    n int;
    prior record;
    written int;
    total int := 0;
    proof jsonb := '{}'::jsonb;
BEGIN
    IF p_symbol<>'IUIT.LSE' OR jsonb_typeof(p_series) IS DISTINCT FROM 'object'
    THEN RAISE EXCEPTION 'fixture scope'; END IF;
    FOR code,pair_rows IN SELECT key,value FROM jsonb_each(p_series) LOOP
        SELECT instrument_id,currency INTO STRICT g FROM investment_os_internal.eodhd_series_gate
            WHERE provider_symbol=p_symbol AND indicator_code=code AND status='APPROVED';
        n := jsonb_array_length(pair_rows);
        digest := encode(sha256(convert_to(pair_rows::text,'UTF8')),'hex');
        SELECT * INTO prior FROM investment_os_internal.eodhd_vintage_receipts
            WHERE instrument_id=g.instrument_id AND provider_symbol=p_symbol AND indicator_code=code;
        IF FOUND THEN
            IF prior.rows IS DISTINCT FROM pair_rows OR prior.window_start<>p_from OR prior.window_end<>p_to
            THEN RAISE EXCEPTION 'fixture only supports same-window replay'; END IF;
            written := 0;
        ELSE
            INSERT INTO investment_os_internal.eodhd_vintage_receipts
                (instrument_id,provider_symbol,indicator_code,revision_number,window_start,window_end,
                    session_count,content_sha256,retrieved_at,currency,rows)
            VALUES(g.instrument_id,p_symbol,code,1,p_from,p_to,n,digest,p_retrieved_at,g.currency,pair_rows);
            INSERT INTO public.decision_radar_scoped_raw_facts
            SELECT g.instrument_id,code,(x->>'date')::date,(x->>'value')::numeric,p_retrieved_at
            FROM jsonb_array_elements(pair_rows) x;
            INSERT INTO public.decision_radar_ingestion_receipts VALUES(g.instrument_id,code);
            written := n;
        END IF;
        total := total+written;
        proof := proof||jsonb_build_object(code,jsonb_build_object('revision',1,'sha256',digest,
            'status',CASE WHEN written=0 THEN 'NO_CHANGE' ELSE 'WRITTEN' END,'written',written));
    END LOOP;
    RETURN jsonb_build_object('status',CASE WHEN total=0 THEN 'NO_CHANGE' ELSE 'WRITTEN' END,
        'written',total,'capture_retrieved_at',p_retrieved_at,'independent_anchors_matched',1,
        'full_adjustment_ratio_checked',true,'series',proof);
END;
$fixture$;
