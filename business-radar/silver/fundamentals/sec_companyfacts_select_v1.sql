-- P04: exact source-context selection; candidate only, never canonical admission.
CREATE FUNCTION investment_os_internal.br_silver_sec_companyfacts_select_v1(
    p_body text, p_sha256 text, p_cik text, p_indicator text, p_tag text,
    p_accession text, p_start text, p_end text, p_filed text, p_form text,
    p_retrieved_at timestamptz, p_as_of timestamptz
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    decoded jsonb;
    native_unit text;
    scale numeric;
    source_rows jsonb;
    matched_count bigint;
    invalid_count bigint;
    values_found jsonb;
    native_value numeric;
BEGIN
    IF p_accession IS NULL OR p_accession !~ '^[0-9]{10}-[0-9]{2}-[0-9]{6}$'
        OR p_start IS NULL OR p_start !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
        OR p_end IS NULL OR p_end !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
        OR p_filed IS NULL OR p_filed !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
        OR p_form IS NULL OR p_form NOT IN ('10-Q','10-K','10-Q/A','10-K/A')
        OR p_retrieved_at IS NULL OR NOT isfinite(p_retrieved_at)
        OR p_as_of IS NULL OR NOT isfinite(p_as_of) THEN
        RETURN jsonb_build_object('status','INVALID_CONTEXT');
    END IF;
    IF p_start::date > p_end::date OR p_end::date > p_filed::date
        OR p_filed::date > timezone('UTC',p_retrieved_at)::date THEN
        RETURN jsonb_build_object('status','INVALID_CONTEXT');
    END IF;
    IF p_retrieved_at > p_as_of THEN
        RETURN jsonb_build_object('status','NOT_AVAILABLE_AS_OF');
    END IF;
    native_unit := CASE WHEN p_indicator='DR_SCOPE_EPS_DILUTED' THEN 'USD/shares' ELSE 'USD' END;
    scale := CASE WHEN p_indicator='DR_SCOPE_EPS_DILUTED' THEN 1
        WHEN p_indicator='DR_SCOPE_CAPEX_CASH_SIGNED' THEN -0.000001 ELSE 0.000001 END;
    IF NOT coalesce(CASE p_indicator
        WHEN 'DR_SCOPE_REVENUE' THEN p_tag IN ('Revenues','RevenueFromContractWithCustomerExcludingAssessedTax')
        WHEN 'DR_SCOPE_EBIT' THEN p_tag='OperatingIncomeLoss'
        WHEN 'DR_SCOPE_NET_INCOME' THEN p_tag='NetIncomeLoss'
        WHEN 'DR_SCOPE_OCF' THEN p_tag='NetCashProvidedByUsedInOperatingActivities'
        WHEN 'DR_SCOPE_CAPEX_CASH_SIGNED' THEN p_tag='PaymentsToAcquirePropertyPlantAndEquipment'
        WHEN 'DR_SCOPE_EPS_DILUTED' THEN p_tag='EarningsPerShareDiluted'
        ELSE false END,false) THEN
        RETURN jsonb_build_object('status','UNAPPROVED_MAPPING');
    END IF;
    decoded := investment_os_internal.br_bronze_sec_companyfacts_decode_v1(p_body,p_sha256,p_cik);
    IF decoded IS NULL THEN
        RETURN jsonb_build_object('status','INVALID_BODY');
    END IF;
    source_rows := decoded->'us_gaap'->p_tag->'units'->native_unit;
    IF source_rows IS NULL THEN
        RETURN jsonb_build_object('status','MISSING');
    END IF;
    IF jsonb_typeof(source_rows) IS DISTINCT FROM 'array' THEN
        RETURN jsonb_build_object('status','INVALID_SHAPE');
    END IF;
    IF jsonb_array_length(source_rows)>10000 THEN
        RETURN jsonb_build_object('status','ROW_LIMIT');
    END IF;
    SELECT count(*),
        count(*) FILTER (WHERE jsonb_typeof(row_value->'val') IS DISTINCT FROM 'number'),
        jsonb_agg(DISTINCT row_value->'val')
    INTO matched_count, invalid_count, values_found
    FROM jsonb_array_elements(source_rows) AS rows(row_value)
    WHERE row_value->>'accn'=p_accession AND row_value->>'start'=p_start
        AND row_value->>'end'=p_end AND row_value->>'filed'=p_filed
        AND row_value->>'form'=p_form;
    IF matched_count=0 THEN
        RETURN jsonb_build_object('status','MISSING');
    END IF;
    IF invalid_count>0 THEN
        RETURN jsonb_build_object('status','INVALID_VALUE');
    END IF;
    IF jsonb_array_length(values_found)<>1 THEN
        RETURN jsonb_build_object('status','CONFLICT');
    END IF;
    native_value := (values_found->>0)::numeric;
    IF p_indicator='DR_SCOPE_CAPEX_CASH_SIGNED' AND native_value<0 THEN
        RETURN jsonb_build_object('status','INVALID_VALUE');
    END IF;
    RETURN jsonb_build_object(
        'status','MATCHED_NOT_ADMITTED','cik',p_cik,'body_sha256',p_sha256,
        'indicator',p_indicator,'taxonomy','us-gaap','tag',p_tag,'accession',p_accession,
        'period_start',p_start,'period_end',p_end,'filed',p_filed,'form',p_form,
        'native_unit',native_unit,'native_value',native_value,
        'unit',CASE WHEN native_unit='USD/shares' THEN 'USD_PER_SHARE' ELSE 'USD_MILLION' END,
        'value',native_value*scale,'retrieved_at_utc',timezone('UTC',p_retrieved_at),
        'availability_basis','FIRST_OBSERVED','matched_rows',matched_count
    );
END;
$$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_sec_companyfacts_select_v1(
    text,text,text,text,text,text,text,text,text,text,timestamptz,timestamptz
) FROM PUBLIC, anon, authenticated, service_role;
