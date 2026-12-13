"""Isolated route guard regression; no hosted credentials or state."""

import subprocess

from scripts.shared_tick_v3_release import ROUTE_GUARD

FIXTURE = """BEGIN;
CREATE SCHEMA vault;
CREATE TABLE vault.secrets(name text);
CREATE TABLE vault.decrypted_secrets(name text, decrypted_secret text);
SELECT set_config('br.release.project_ref',repeat('x',20),true);
"""
VALID = """INSERT INTO vault.secrets VALUES ('br_control_treasury_route_v1');
INSERT INTO vault.decrypted_secrets
VALUES ('br_control_treasury_route_v1',jsonb_build_object(
    'process_id','B.TREASURY.CAPTURE.001','source_profile','US_TREASURY_STATIC',
    'approved',true,'enabled',false,'due_hour_utc',0,
    'project_url','https://' || repeat('x',20) || '.supabase.co',
    'anon_jwt','e30.' || translate(replace(encode(convert_to(
        jsonb_build_object('role','anon','ref',repeat('x',20),'exp',4102444800)::text,
        'UTF8'),'base64'),chr(10),''),'+/=','-_') || '.synthetic')::text);
"""


def rehearse(cmd):
    def execute(body, reject=False):
        result = subprocess.run(
            cmd,
            input=FIXTURE + body + "ROLLBACK;\n",
            text=True,
            capture_output=True,
            check=False,
            timeout=30,
        )
        if reject:
            if (
                result.returncode == 0
                or "SHARED_TICK_TREASURY_ROUTE_NOT_DISABLED_OR_DRIFT" not in result.stderr
            ):
                raise ValueError("Shared tick route guard accepted invalid route")
        elif result.returncode:
            raise ValueError("Shared tick route guard rejected qualified state")

    execute(ROUTE_GUARD + ROUTE_GUARD)
    execute(VALID + ROUTE_GUARD + ROUTE_GUARD)
    mutations = (
        "UPDATE vault.decrypted_secrets SET decrypted_secret='invalid';",
        "INSERT INTO vault.secrets VALUES ('br_control_treasury_route_v1');",
        "INSERT INTO vault.decrypted_secrets SELECT * FROM vault.decrypted_secrets;",
        "UPDATE vault.decrypted_secrets SET decrypted_secret="
        "jsonb_set(decrypted_secret::jsonb,'{enabled}','true')::text;",
        "UPDATE vault.decrypted_secrets SET decrypted_secret="
        "jsonb_set(decrypted_secret::jsonb,'{approved}','false')::text;",
        "UPDATE vault.decrypted_secrets SET decrypted_secret="
        "jsonb_set(decrypted_secret::jsonb,'{source_profile}','\"OTHER\"')::text;",
        "SELECT set_config('br.release.project_ref',repeat('y',20),true);",
    )
    for mutation in mutations:
        execute(VALID + mutation + ROUTE_GUARD, reject=True)
    execute(
        VALID
        + ROUTE_GUARD
        + "DELETE FROM vault.secrets; DELETE FROM vault.decrypted_secrets;"
        + ROUTE_GUARD,
        reject=True,
    )
    print("PASS: shared tick preserves absent or exact disabled Treasury route; rejects drift")
