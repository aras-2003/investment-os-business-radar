"""Generate isolated PostgreSQL COPY/Vault-interface smoke SQL (synthetic only)."""

import base64
import json

from scripts.deploy_eodhd_cutover import stage_input
from scripts.eodhd_all_atomic_cutover_candidate import TICKERS, Cutover, route_config
from scripts.release_evidence import digest

ASSERT_STAGED = """DO $test$ BEGIN
IF (SELECT count(*) FROM vault.secrets WHERE name LIKE 'br_control_eodhd_route_%')<>8
 OR (SELECT count(*) FROM vault.secrets WHERE name LIKE 'br_control_eodhd_wake_%')<>8
 OR EXISTS(SELECT 1 FROM vault.secrets WHERE name='br_p01_eodhd_cutover_input_v1')
 OR EXISTS(SELECT 1 FROM pg_temp.p01_cutover_input)
 THEN RAISE EXCEPTION 'SYNTHETIC_STAGE_INCOMPLETE'; END IF;
END $test$;
"""


def synthetic_input():
    # A fake, nonworking anon JWT; no credential and no real retention document.
    claims = (
        base64.urlsafe_b64encode(
            json.dumps({"ref": "tywxkbbrgjpiqzgzqqoy", "role": "anon", "exp": 4102444800}).encode()
        )
        .decode()
        .rstrip("=")
    )
    return json.dumps(
        {
            "project_url": "https://tywxkbbrgjpiqzgzqqoy.supabase.co",
            "anon_jwt": f"synthetic.{claims}.synthetic",
            "retention": {
                ticker.lower(): digest(("synthetic:" + ticker).encode()) for ticker in TICKERS
            },
        }
    )


def stage_sql():
    raw = synthetic_input()
    pin = digest(raw.encode())
    return stage_input(Cutover("BEGIN;\n" + route_config(pin), ""), raw, pin).forward


def main():
    print("""CREATE SCHEMA vault;
CREATE TABLE vault.secrets(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),name text UNIQUE,secret text);
CREATE VIEW vault.decrypted_secrets AS SELECT id,name,secret AS decrypted_secret FROM vault.secrets;
CREATE FUNCTION vault.create_secret(p_secret text,p_name text) RETURNS uuid LANGUAGE sql
AS $$ INSERT INTO vault.secrets(name,secret) VALUES(p_name,p_secret) RETURNING id; $$;
SET log_statement='ddl';
SET log_parameter_max_length_on_error=0;
SET log_min_duration_statement=-1;
""")
    print(stage_sql() + ASSERT_STAGED + "ROLLBACK;")
    print("""DO $test$ BEGIN
IF EXISTS(SELECT 1 FROM vault.secrets) OR to_regclass('pg_temp.p01_cutover_input') IS NOT NULL
 THEN RAISE EXCEPTION 'P01_COPY_ROLLBACK_DRIFT'; END IF;
END $test$;""")
    print(stage_sql() + ASSERT_STAGED + "COMMIT;")
    print("""DO $test$ BEGIN
IF (SELECT count(*) FROM vault.secrets)<>16
 OR EXISTS(SELECT 1 FROM vault.secrets WHERE name='br_p01_eodhd_cutover_input_v1')
 OR to_regclass('pg_temp.p01_cutover_input') IS NOT NULL
 THEN RAISE EXCEPTION 'P01_COPY_COMMIT_DRIFT'; END IF;
END $test$;
SELECT 'P01_COPY_PROTOCOL_PASS';""")


if __name__ == "__main__":
    main()
