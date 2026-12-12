-- BR-B-DOL-01: registered pure PL/pgSQL TEST migration candidate.
-- Decode an already acquired national claims XML snapshot. No I/O or persistence.
CREATE FUNCTION investment_os_internal.br_bronze_dol_parse_snapshot_v1(
    p_body text,
    p_observed_date date
)
RETURNS jsonb
LANGUAGE plpgsql
IMMUTABLE
SECURITY INVOKER
SET search_path = ''
AS $function$
DECLARE
    doc xml;
    root record;
    week record;
    parts text[];
    run_date date;
    week_date date;
    previous_date date;
    latest_date date;
    avg_text text;
    sa_text text;
    nsa_text text;
    rows jsonb := '[]'::jsonb;
    empty_weeks integer := 0;
    populated_weeks integer := 0;
BEGIN
    IF p_body IS NULL OR length(p_body) NOT BETWEEN 100 AND 1000000
       OR p_observed_date IS NULL THEN
        RAISE EXCEPTION 'DOL_BODY_SIZE_OR_DATE';
    END IF;
    IF p_body ~* 'SQLDriverConnect|SQLSTATE|Unable to connect!|Informix ODBC' THEN
        RAISE EXCEPTION 'DOL_PROVIDER_BACKEND_ERROR';
    END IF;
    IF p_body ~* '<!(DOCTYPE|ENTITY)' THEN
        RAISE EXCEPTION 'DOL_XML_UNSAFE_DECLARATION';
    END IF;
    IF NOT xml_is_well_formed_document(p_body) THEN
        RAISE EXCEPTION 'DOL_XML_INVALID';
    END IF;
    doc := xmlparse(document p_body);
    SELECT * INTO root FROM xmltable('/r539cyNational' PASSING doc COLUMNS
        run_text text PATH '@rundate',
        child_count integer PATH 'count(*)',
        week_count integer PATH 'count(week)') AS t;
    IF NOT FOUND OR root.week_count <> root.child_count
       OR root.week_count NOT BETWEEN 2 AND 120 THEN
        RAISE EXCEPTION 'DOL_NATIONAL_ROOT_OR_SCOPE';
    END IF;
    parts := regexp_match(root.run_text, '^([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})$');
    IF parts IS NULL THEN
        RAISE EXCEPTION 'DOL_RUN_DATE';
    END IF;
    run_date := make_date(parts[3]::integer, parts[1]::integer, parts[2]::integer);
    IF run_date > p_observed_date THEN
        RAISE EXCEPTION 'DOL_FUTURE_RUN_DATE';
    END IF;

    FOR week IN
        SELECT * FROM xmltable('/r539cyNational/week' PASSING doc COLUMNS
            ord FOR ORDINALITY,
            week_text text PATH 'weekEnded[1]',
            date_count integer PATH 'count(weekEnded)',
            initial_count integer PATH 'count(InitialClaims)',
            avg_count integer PATH 'count(InitialClaims/SA4WK)',
            sa_count integer PATH 'count(InitialClaims/SA)',
            nsa_count integer PATH 'count(InitialClaims/NSA)',
            avg_text text PATH '(InitialClaims/SA4WK)[1]',
            sa_text text PATH '(InitialClaims/SA)[1]',
            nsa_text text PATH '(InitialClaims/NSA)[1]') AS t
        ORDER BY ord
    LOOP
        IF week.date_count <> 1 OR week.initial_count > 1 OR week.avg_count > 1
           OR week.sa_count > 1 OR week.nsa_count > 1 THEN
            RAISE EXCEPTION 'DOL_DUPLICATE_OR_MISSING_FIELD';
        END IF;
        parts := regexp_match(week.week_text, '^([0-9]{2})/([0-9]{2})/([0-9]{4})$');
        IF parts IS NULL THEN
            RAISE EXCEPTION 'DOL_WEEK_DATE';
        END IF;
        week_date := make_date(parts[3]::integer, parts[1]::integer, parts[2]::integer);
        IF extract(isodow FROM week_date) <> 6
           OR (previous_date IS NOT NULL AND week_date - previous_date <> 7) THEN
            RAISE EXCEPTION 'DOL_WEEK_SEQUENCE';
        END IF;
        previous_date := week_date;
        avg_text := btrim(coalesce(week.avg_text, ''));
        sa_text := btrim(coalesce(week.sa_text, ''));
        nsa_text := btrim(coalesce(week.nsa_text, ''));
        IF avg_text = '' AND sa_text = '' AND nsa_text = '' THEN
            empty_weeks := empty_weeks + 1;
            CONTINUE;
        END IF;
        IF empty_weeks > 0 THEN
            RAISE EXCEPTION 'DOL_POPULATED_AFTER_EMPTY_WEEK';
        END IF;
        IF week_date > run_date THEN
            RAISE EXCEPTION 'DOL_FUTURE_POPULATED_WEEK';
        END IF;
        IF week.initial_count <> 1 OR week.avg_count <> 1
           OR week.sa_count <> 1 OR week.nsa_count <> 1 THEN
            RAISE EXCEPTION 'DOL_MISSING_POPULATED_FIELD';
        END IF;
        IF avg_text !~ '^([0-9]+|[0-9]{1,3}(,[0-9]{3})+)$'
           OR sa_text !~ '^([0-9]+|[0-9]{1,3}(,[0-9]{3})+)$'
           OR nsa_text !~ '^([0-9]+|[0-9]{1,3}(,[0-9]{3})+)$' THEN
            RAISE EXCEPTION 'DOL_INVALID_CLAIMS_VALUE';
        END IF;
        IF replace(avg_text, ',', '')::numeric NOT BETWEEN 1 AND 20000000
           OR replace(sa_text, ',', '')::numeric NOT BETWEEN 1 AND 20000000
           OR replace(nsa_text, ',', '')::numeric NOT BETWEEN 1 AND 20000000 THEN
            RAISE EXCEPTION 'DOL_CLAIMS_RANGE';
        END IF;
        latest_date := week_date;
        populated_weeks := populated_weeks + 1;
        rows := rows || jsonb_build_array(jsonb_build_object(
            'date', week_date,
            'value', replace(avg_text, ',', '')::numeric,
            'unit', 'PERSONS',
            'series', 'INITIAL_CLAIMS_SA_MA4',
            'source_field', 'InitialClaims/SA4WK'
        ));
    END LOOP;
    IF populated_weeks < 2 THEN
        RAISE EXCEPTION 'DOL_INSUFFICIENT_POPULATED_WEEKS';
    END IF;
    RETURN jsonb_build_object(
        'contract', 'dol_bronze_snapshot_v1',
        'run_date', run_date,
        'populated_weeks', populated_weeks,
        'empty_trailing_weeks', empty_weeks,
        'total_weeks', root.week_count,
        'latest_populated_week', latest_date,
        'rows', rows,
        'timestamp_basis', 'CURRENT_SNAPSHOT_RUN_DATE_NOT_RELEASE_VINTAGE'
    );
END;
$function$;

REVOKE ALL ON FUNCTION investment_os_internal.br_bronze_dol_parse_snapshot_v1(text, date)
    FROM PUBLIC, anon, authenticated;
