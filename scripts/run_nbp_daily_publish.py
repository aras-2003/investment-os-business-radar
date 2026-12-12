"""Synthetic isolated PostgreSQL rehearsal of the exact daily Silver SQL candidate."""

import argparse
import json
import re
import subprocess
from datetime import date
from pathlib import Path

from scripts.nbp_daily_candidate import daily_url
from scripts.nbp_daily_publish_candidate import publish_sql
from scripts.nbp_history_candidate import CURRENCIES

DAY = date(2024, 1, 2)
STAMP = "2024-01-02T12:00:00+01:00"
NUMBER = "001/A/NBP/2024"
API_ID = "00000000-0000-4000-8000-000000000001"
HTML_ID = "00000000-0000-4000-8000-000000000002"
PROVIDER = "NBP official Table A API + HTML daily"
DDL = """
CREATE SCHEMA investment_os_internal;
CREATE TABLE public.market_indicators (
    indicator_code text PRIMARY KEY, unit text NOT NULL, is_enabled boolean NOT NULL
);
CREATE TABLE public.market_source_candidates (
    indicator_code text REFERENCES public.market_indicators, provider text NOT NULL,
    automation_status text NOT NULL, access_cost_pln numeric NOT NULL,
    PRIMARY KEY(indicator_code,provider)
);
CREATE TABLE public.market_observations (
    observation_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    indicator_code text REFERENCES public.market_indicators, observation_date date NOT NULL,
    observed_value numeric NOT NULL, source_provider text NOT NULL, source_url text NOT NULL,
    source_series_code text NOT NULL, published_at timestamptz, retrieved_at timestamptz NOT NULL,
    revision_number integer NOT NULL CHECK (revision_number>=1), quality_status text NOT NULL,
    quality_notes text, metadata jsonb NOT NULL,
    UNIQUE(indicator_code,observation_date,source_provider,revision_number)
);
"""


def captures():
    table = {
        "table": "A",
        "no": NUMBER,
        "effectiveDate": DAY.isoformat(),
        "rates": [{"code": code, "mid": 0.0271 if code == "JPY" else 4.1} for code in CURRENCIES],
    }
    rows = []
    for code in CURRENCIES:
        unit = 100 if code == "JPY" else 1
        value = "2,7100" if code == "JPY" else "4,1000"
        rows.append(f"<tr><td>Name</td><td>{unit} {code}</td><td>{value}</td></tr>")
    html = f"<h1>Tabela nr {NUMBER} z dnia {DAY}</h1><table>{''.join(rows)}</table>"
    return json.dumps([table]).encode(), html.encode()


def run(container):
    db = "nbp_daily_candidate"
    subprocess.run(["docker", "exec", container, "createdb", "-U", "postgres", db], check=True)
    cmd = ["docker", "exec", "-i", container, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1"]
    cmd += ["-U", "postgres", "-d", db]

    def sql(body, expected_error=None):
        result = subprocess.run(cmd, input=body, text=True, capture_output=True, timeout=30)
        if expected_error is not None:
            if result.returncode == 0 or expected_error not in result.stderr:
                raise ValueError(f"Expected rejection: {expected_error}")
        else:
            result.check_returncode()
        return result.stdout.strip()

    api, html = captures()
    forward = publish_sql(DAY, api, html, API_ID, HTML_ID, STAMP, STAMP)
    sql(DDL)
    root = Path(__file__).resolve().parents[1]
    for version in range(1, 5):
        path = root / f"business-radar/bronze/shared/capture_schema_v{version}.sql"
        sql(path.read_text(encoding="utf-8"))
    scope = root / "business-radar/bronze/shared/capture_schema_v5.sql"
    sql(scope.read_text(encoding="utf-8"))
    parser = root / "business-radar/bronze/nbp/parse_daily_pair_v1.sql"
    sql(parser.read_text(encoding="utf-8"))
    capture = root / "business-radar/bronze/nbp/capture_daily_pair_v1.sql"
    sql(capture.read_text(encoding="utf-8"))
    # Rehearse exact two-body persistence independently; leave no fixture rows behind.
    capture_call = f"""
        SELECT investment_os_internal.br_bronze_nbp_capture_daily_pair_v1(
            DATE '{DAY}',convert_from(decode('{api.hex()}','hex'),'UTF8'),
            convert_from(decode('{html.hex()}','hex'),'UTF8'),TIMESTAMPTZ '{STAMP}');
    """
    sql("BEGIN;\n" + capture_call + "\n" + capture_call + "\nROLLBACK;")
    if sql("SELECT count(*) FROM investment_os_internal.br_bronze_capture_v1;") != "0":
        raise ValueError("Capture rehearsal did not roll back")
    sql(f"""
        INSERT INTO investment_os_internal.br_bronze_capture_v1
            (capture_id,source_profile,source_url,retrieved_at,media_type,parser_version,body)
        VALUES ('{API_ID}','NBP_FX_DAILY_API_V1','{daily_url(DAY)}',
                '{STAMP}','application/json','1.0.0',decode('{api.hex()}','hex')),
            ('{HTML_ID}','NBP_FX_DAILY_HTML_V1',
                'https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/',
                '{STAMP}','text/html','1.0.0',decode('{html.hex()}','hex'));
        INSERT INTO public.market_indicators
        SELECT 'DR_RAW_NBP_'||c||'PLN_MID','PLN_PER_'||c,true
        FROM unnest(ARRAY['USD','EUR','GBP','CHF','JPY','CNY']) c;
        INSERT INTO public.market_source_candidates
        SELECT indicator_code,'{PROVIDER}','APPROVED',0
        FROM public.market_indicators WHERE indicator_code<>'DR_RAW_NBP_USDPLN_MID';
    """)
    # A two-date range must never be accepted as one daily capture.
    sql(
        f"""INSERT INTO investment_os_internal.br_bronze_capture_v1
            (source_profile,source_url,retrieved_at,media_type,parser_version,body)
        VALUES ('NBP_FX_DAILY_API_V1','{daily_url(DAY).replace("/2024-01-02/?", "/2024-01-03/?")}',
                '{STAMP}','application/json','1.0.0',decode('7b7d','hex'));""",
        "capture_source_scope",
    )
    parse_call = f"""
        SELECT investment_os_internal.br_nbp_parse_daily_pair_v1(
            convert_from(decode('{api.hex()}','hex'),'UTF8'),
            convert_from(decode('{html.hex()}','hex'),'UTF8'),DATE '{DAY}');
    """
    parsed = json.loads(sql(parse_call))
    if len(parsed["facts"]) != 6 or parsed["table_number"] != NUMBER:
        raise ValueError("Native parser result mismatch")
    sql(
        parse_call.replace(html.hex(), html.replace(b"100 JPY", b"1 JPY").hex()),
        "NBP_DAILY_PAIR_PARITY",
    )
    sql(parse_call.replace(str(DAY), "2024-01-03"), "NBP_DAILY_API_IDENTITY")
    sql("""
        DO $acl$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname IN
                ('anon','authenticated','service_role') AND has_function_privilege(
                oid,'investment_os_internal.br_nbp_parse_daily_pair_v1(text,text,date)','EXECUTE'))
            THEN RAISE EXCEPTION 'NBP_DAILY_PARSER_ACL'; END IF;
        END $acl$;
    """)
    match = re.search(r"decode\('([0-9a-f]+)','hex'\)", forward)
    manifest = json.loads(bytes.fromhex(match[1]))
    manifest["facts"][4]["unit"] = "PLN_PER_100_JPY"
    forged = forward.replace(match[1], json.dumps(manifest).encode().hex())
    sql(forged, "NBP_DAILY_VALUE_BINDING")
    count = "SELECT count(*) FROM public.market_observations;"
    sql(forward, "NBP_DAILY_USD_REQUIRED")
    if sql(count) != "0":
        raise ValueError("Missing canonical USD left partial writes")
    sql(f"""
        INSERT INTO public.market_observations
            (indicator_code,observation_date,observed_value,source_provider,source_url,
            source_series_code,published_at,retrieved_at,revision_number,quality_status,metadata)
        VALUES ('DR_RAW_NBP_USDPLN_MID','{DAY}',4.1,'NBP official Table A HTML manual',
            'https://nbp.pl','TABLE_A_USD_MID','{STAMP}','{STAMP}',1,'VERIFIED',
            jsonb_build_object('release_reference','{NUMBER}'));
        UPDATE public.market_source_candidates SET automation_status='NEEDS_VALIDATION'
            WHERE indicator_code='DR_RAW_NBP_CNYPLN_MID';
    """)
    identity = (
        "SELECT jsonb_agg(to_jsonb(o) ORDER BY observation_id) FROM public.market_observations o;"
    )
    baseline = sql(identity)
    sql(forward, "NBP_DAILY_SOURCE_NOT_APPROVED")
    if sql(identity) != baseline:
        raise ValueError("Revoked authorization left partial writes")
    sql("UPDATE public.market_source_candidates SET automation_status='APPROVED';")
    sql("BEGIN;\n" + forward + "\nROLLBACK;")
    if sql(identity) != baseline:
        raise ValueError("Explicit rollback changed observations")
    sql(forward)
    first = sql(identity)
    if sql(count) != "6" or json.loads(first)[0] != json.loads(baseline)[0]:
        raise ValueError("Incomplete write or USD changed")
    if (
        sql("""
        SELECT count(*) FROM public.market_observations
        WHERE metadata->>'capture_method'='daily_html_api_parity'
            AND metadata->>'point_in_time_certified'='false'
            AND published_at IS NULL
            AND source_series_code='TABLE_A_'||substring(indicator_code FROM 12 FOR 3)||'_MID';
    """)
        != "5"
    ):
        raise ValueError("Lineage or series code mismatch")
    sql(forward)
    if sql(identity) != first:
        raise ValueError("Replay changed existing facts")
    wrong = publish_sql(DAY, api + b" ", html, API_ID, HTML_ID, STAMP, STAMP)
    sql(wrong, "NBP_DAILY_CAPTURE_IDENTITY")
    if sql(identity) != first:
        raise ValueError("Capture mismatch changed facts")
    sql(
        "UPDATE public.market_observations SET observed_value=9 "
        "WHERE indicator_code='DR_RAW_NBP_CHFPLN_MID';"
    )
    conflicting = sql(identity)
    sql(forward, "NBP_DAILY_PRIOR_CONFLICT")
    if sql(identity) != conflicting:
        raise ValueError("Conflicting prior fact overwritten")
    print("PASS: NBP daily Silver candidate atomic append, USD preservation, rollback and replay")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    run(parser.parse_args().container)
