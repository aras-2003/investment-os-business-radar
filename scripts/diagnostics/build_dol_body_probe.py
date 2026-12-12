"""Build the read-only anonymous DOL parser-body probe for authorized TEST.

No database connection, credentials, or deployment. Run from repository root.
This does not test the installed function identity or ACL.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def build_probe(parser: str, fixture: str) -> str:
    """Reuse the reviewed parser body and fixture cases without persistent DDL."""
    body = parser.split("AS $function$\n", 1)[1].split("\n$function$;", 1)[0]
    body = body.replace(
        "DECLARE\n",
        "DECLARE\n"
        "    p_body text := scenario.xml_body;\n"
        "    p_observed_date date := scenario.observed_date;\n",
        1,
    ).replace("RETURN jsonb_build_object(", "result := jsonb_build_object(", 1)
    init = fixture[fixture.index("    body text :=") : fixture.index("    result jsonb;")]
    expected = fixture.split("IF result IS DISTINCT FROM ", 1)[1].split(
        " THEN RAISE EXCEPTION 'DOL_TEST_POSITIVE_MISMATCH'", 1
    )[0]
    cases = fixture.split("FOR scenario IN SELECT * FROM (VALUES\n", 1)[1].split(
        "\n    ) AS cases", 1
    )[0]
    return f"""DO $probe$
DECLARE
{init}    result jsonb;
    scenario record;
    failure text;
    expected jsonb;
    passed integer := 0;
BEGIN
    PERFORM set_config('search_path', '', true);
    expected := {expected};
    FOR scenario IN SELECT * FROM (VALUES
        (body, DATE '2024-01-18', NULL::text),
        (body, DATE '2024-01-18', NULL::text),
{cases}
    ) AS cases(xml_body, observed_date, expected_error)
    LOOP
        failure := NULL;
        result := NULL;
        BEGIN
{body}
        EXCEPTION WHEN OTHERS THEN
            GET STACKED DIAGNOSTICS failure = MESSAGE_TEXT;
        END;
        IF failure IS DISTINCT FROM scenario.expected_error THEN
            RAISE EXCEPTION 'PROBE_EXPECTED_ERROR: expected %, got %',
                scenario.expected_error, failure;
        END IF;
        IF scenario.expected_error IS NULL AND result IS DISTINCT FROM expected THEN
            RAISE EXCEPTION 'PROBE_POSITIVE_MISMATCH';
        END IF;
        passed := passed + 1;
    END LOOP;
    IF passed <> 17 THEN RAISE EXCEPTION 'PROBE_CASE_COUNT %', passed; END IF;
END;
$probe$;
SELECT 17 AS passed, 'ANONYMOUS_BODY_ONLY_NO_DDL' AS test_scope;"""


if __name__ == "__main__":
    print(
        build_probe(
            (ROOT / "business-radar/bronze/dol/parse_snapshot_v1.sql").read_text(),
            (ROOT / "tests/fixtures/dol_snapshot_parity.sql").read_text(),
        )
    )
