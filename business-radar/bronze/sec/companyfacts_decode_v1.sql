-- P04: validate a captured decoded UTF-8 Company Facts entity, not transport authority.
CREATE FUNCTION investment_os_internal.br_bronze_sec_companyfacts_decode_v1(
    p_body text, p_sha256 text, p_expected_cik text
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    body_bytes bytea;
    doc jsonb;
    gaap jsonb;
BEGIN
    IF p_body IS NULL OR octet_length(p_body) NOT BETWEEN 1 AND 5242880
        OR p_sha256 IS NULL OR p_sha256 !~ '^[0-9a-f]{64}$'
        OR p_expected_cik IS NULL OR p_expected_cik !~ '^[0-9]{10}$'
        OR p_expected_cik = '0000000000' THEN
        RETURN NULL;
    END IF;
    body_bytes := convert_to(p_body, 'UTF8');
    IF octet_length(body_bytes) NOT BETWEEN 1 AND 5242880
        OR encode(sha256(body_bytes), 'hex') IS DISTINCT FROM p_sha256
        OR p_body IS NOT JSON OBJECT WITH UNIQUE KEYS THEN
        RETURN NULL;
    END IF;
    doc := p_body::jsonb;
    IF jsonb_typeof(doc->'cik') IS DISTINCT FROM 'number'
        OR doc->>'cik' IS DISTINCT FROM regexp_replace(p_expected_cik, '^0+', '')
        OR jsonb_typeof(doc->'facts'->'us-gaap') IS DISTINCT FROM 'object' THEN
        RETURN NULL;
    END IF;
    gaap := doc->'facts'->'us-gaap';
    RETURN jsonb_build_object(
        'status', 'DECODED_NOT_QUALIFIED',
        'cik', p_expected_cik,
        'body_sha256', p_sha256,
        'body_bytes', octet_length(body_bytes),
        'hash_basis', 'DECODED_HTTP_TEXT_UTF8',
        'us_gaap', jsonb_build_object(
            'Revenues', gaap->'Revenues',
            'RevenueFromContractWithCustomerExcludingAssessedTax',
                gaap->'RevenueFromContractWithCustomerExcludingAssessedTax',
            'OperatingIncomeLoss', gaap->'OperatingIncomeLoss',
            'NetIncomeLoss', gaap->'NetIncomeLoss',
            'EarningsPerShareDiluted', gaap->'EarningsPerShareDiluted',
            'NetCashProvidedByUsedInOperatingActivities',
                gaap->'NetCashProvidedByUsedInOperatingActivities',
            'PaymentsToAcquirePropertyPlantAndEquipment',
                gaap->'PaymentsToAcquirePropertyPlantAndEquipment'
        )
    );
END;
$$;
REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_sec_companyfacts_decode_v1(text,text,text)
FROM PUBLIC, anon, authenticated, service_role;
