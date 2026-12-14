-- P03 candidate: pure scoped projection of decoded daily index rows.
CREATE FUNCTION investment_os_internal.br_silver_sec_daily_index_project_v1(
    p_decoded jsonb, p_date date, p_scope text[]
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    total integer;
    scoped integer;
    other_dates integer;
    target_wrong_date integer;
    target_count integer;
    unique_targets integer;
    invalid_rows integer;
    candidates jsonb;
BEGIN
    IF p_date IS NULL OR NOT isfinite(p_date) OR p_scope IS NULL
        OR cardinality(p_scope) NOT BETWEEN 1 AND 10000
        OR EXISTS (
            SELECT 1 FROM unnest(p_scope) AS x(cik)
            WHERE cik IS NULL OR cik !~ '^[0-9]{10}$' OR cik = '0000000000'
        ) OR jsonb_typeof(p_decoded->'rows') IS DISTINCT FROM 'array'
        OR jsonb_typeof(p_decoded->'source_rows') IS DISTINCT FROM 'number'
        OR p_decoded->'source_rows' IS DISTINCT FROM p_decoded->'parsed_rows' THEN
        RAISE EXCEPTION 'Invalid SEC projection input';
    END IF;
    total := jsonb_array_length(p_decoded->'rows');
    IF total = 0 OR p_decoded->'source_rows' <> to_jsonb(total) THEN
        RAISE EXCEPTION 'Incomplete SEC decoded rows';
    END IF;
    WITH rows AS MATERIALIZED (
        SELECT r, r->>'issuer_cik' AS cik, r->>'accession' AS accession,
            r->>'form' AS form, r->>'filing_date' AS filed
        FROM jsonb_array_elements(p_decoded->'rows') r
    ), relevant AS MATERIALIZED (
        SELECT * FROM rows WHERE cik = ANY(p_scope)
    ), targets AS MATERIALIZED (
        SELECT * FROM relevant
        WHERE form IN ('8-K','8-K/A','10-Q','10-Q/A','10-K','10-K/A','6-K','6-K/A',
            '20-F','20-F/A','40-F','40-F/A','425','NT 10-Q','NT 10-Q/A','NT 10-K','NT 10-K/A')
    )
    SELECT
        (SELECT count(*) FROM rows WHERE coalesce(cik,'') !~ '^[0-9]{10}$'
            OR cik = '0000000000' OR coalesce(accession,'') !~ '^[0-9]{18}$'
            OR coalesce(btrim(form),'') = '' OR coalesce(btrim(r->>'company_name'),'') = ''
            OR coalesce(filed,'') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
            OR filed::date > p_date),
        (SELECT count(*) FROM relevant),
        (SELECT count(*) FROM rows WHERE filed <> to_char(p_date,'YYYY-MM-DD')),
        count(*) FILTER (WHERE filed <> to_char(p_date,'YYYY-MM-DD')),
        count(*), count(DISTINCT (cik,accession)),
        coalesce(jsonb_agg(jsonb_build_object('issuer_cik',cik,'accession',accession,
            'form',form,'filing_date',filed,'company_name',r->>'company_name',
            'index_url','https://www.sec.gov/Archives/edgar/data/'||cik::bigint::text||'/'
            ||accession||'/'||left(accession,10)||'-'||substring(accession,11,2)||'-'
            ||right(accession,6)||'-index.htm') ORDER BY cik,accession),'[]'::jsonb)
    INTO invalid_rows, scoped, other_dates, target_wrong_date,
        target_count, unique_targets, candidates
    FROM targets;
    IF invalid_rows <> 0 OR target_wrong_date <> 0 OR target_count <> unique_targets THEN
        RAISE EXCEPTION 'SEC projection requires review';
    END IF;
    RETURN jsonb_build_object('source_rows',total,'parsed_rows',total,
        'all_scope_rows',scoped,'other_date_rows',other_dates,'candidates',candidates);
END;
$$;
REVOKE ALL ON FUNCTION investment_os_internal.br_silver_sec_daily_index_project_v1(jsonb,date,text[])
FROM PUBLIC, anon, authenticated, service_role;
