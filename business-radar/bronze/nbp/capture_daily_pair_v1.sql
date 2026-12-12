-- Private Bronze candidate: caller binds both response bodies to one execution.
CREATE FUNCTION investment_os_internal.br_bronze_nbp_capture_daily_pair_v1(
    p_day date,
    p_api text,
    p_html text,
    p_observed_at timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
VOLATILE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    parsed jsonb;
    api_bytes bytea;
    html_bytes bytea;
    api_url text;
    api_ref record;
    html_ref record;
    html_url constant text := 'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/';
BEGIN
    IF p_observed_at IS NULL OR p_observed_at>clock_timestamp()
       OR p_day IS NULL OR p_day>(p_observed_at AT TIME ZONE 'Europe/Warsaw')::date
       OR p_day<(p_observed_at AT TIME ZONE 'Europe/Warsaw')::date-7 THEN
        RAISE EXCEPTION 'NBP_DAILY_CAPTURE_TIME';
    END IF;
    parsed:=investment_os_internal.br_nbp_parse_daily_pair_v1(p_api,p_html,p_day);
    api_bytes:=convert_to(p_api,'UTF8');
    html_bytes:=convert_to(p_html,'UTF8');
    api_url:='https://api.nbp.pl/api/exchangerates/tables/a/'||p_day||'/'||p_day||'/?format=json';
    INSERT INTO investment_os_internal.br_bronze_capture_v1
        (source_profile,source_url,retrieved_at,recorded_at,media_type,parser_version,body)
    VALUES
        ('NBP_FX_DAILY_API_V1',api_url,p_observed_at,clock_timestamp(),
            'application/json','1.0.0',api_bytes),
        ('NBP_FX_DAILY_HTML_V1',html_url,p_observed_at,clock_timestamp(),
            'text/html','1.0.0',html_bytes)
    ON CONFLICT (source_profile,body_sha256) DO NOTHING;
    SELECT capture_id,body_sha256,retrieved_at INTO STRICT api_ref
    FROM investment_os_internal.br_bronze_capture_v1
    WHERE source_profile='NBP_FX_DAILY_API_V1' AND source_url=api_url
      AND body_sha256=encode(sha256(api_bytes),'hex') AND body=api_bytes;
    SELECT capture_id,body_sha256,retrieved_at INTO STRICT html_ref
    FROM investment_os_internal.br_bronze_capture_v1
    WHERE source_profile='NBP_FX_DAILY_HTML_V1' AND source_url=html_url
      AND body_sha256=encode(sha256(html_bytes),'hex') AND body=html_bytes;
    IF api_ref.retrieved_at>p_observed_at OR html_ref.retrieved_at>p_observed_at THEN
        RAISE EXCEPTION 'NBP_DAILY_CAPTURE_OUT_OF_ORDER';
    END IF;
    RETURN jsonb_build_object('date',p_day,'table_number',parsed->>'table_number',
        'api_id',api_ref.capture_id,'api_sha256',api_ref.body_sha256,'api_at',api_ref.retrieved_at,
        'html_id',html_ref.capture_id,'html_sha256',html_ref.body_sha256,'html_at',html_ref.retrieved_at,
        'representation','PG_NET_DECODED_UTF8','facts',parsed->'facts');
END;
$function$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_nbp_capture_daily_pair_v1(date,text,text,timestamptz)
    FROM PUBLIC, anon, authenticated, service_role;
