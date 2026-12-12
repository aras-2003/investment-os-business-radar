"""Exercise read-only evidence gates on disposable PostgreSQL state only."""

from scripts.run_transport_profile import FIXTURES, execute, require


def read_probe(container, name):
    return execute(container, (FIXTURES / name).read_text()).split("|")


def check_acl(container):
    name = "transport_acl_probe.sql"
    execute(
        container,
        """
        CREATE ROLE authenticator NOLOGIN;
        CREATE ROLE ci_egress_inherited NOLOGIN;
        CREATE TABLE net.http_request_queue (id bigserial PRIMARY KEY);
        CREATE TABLE net._http_response (id bigint PRIMARY KEY);
        REVOKE ALL ON SCHEMA net FROM PUBLIC, anon, authenticated, authenticator, service_role;
        REVOKE ALL ON ALL TABLES IN SCHEMA net
            FROM PUBLIC, anon, authenticated, authenticator, service_role;
        REVOKE ALL ON ALL SEQUENCES IN SCHEMA net
            FROM PUBLIC, anon, authenticated, authenticator, service_role;
        REVOKE ALL ON ALL FUNCTIONS IN SCHEMA net
            FROM PUBLIC, anon, authenticated, authenticator, service_role;
        """,
    )
    require(read_probe(container, name)[:4] == ["PASS", "4", "0", "0"], "Restricted ACL")
    mutations = [
        ("GRANT USAGE ON SCHEMA net TO anon", "REVOKE USAGE ON SCHEMA net FROM anon"),
        (
            "GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA net TO PUBLIC",
            "REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA net FROM PUBLIC",
        ),
        (
            "GRANT INSERT ON net.http_request_queue TO authenticated",
            "REVOKE INSERT ON net.http_request_queue FROM authenticated",
        ),
        (
            "GRANT SELECT (id) ON net._http_response TO service_role",
            "REVOKE SELECT (id) ON net._http_response FROM service_role",
        ),
        (
            "GRANT USAGE ON SEQUENCE net.http_request_queue_id_seq TO authenticator",
            "REVOKE USAGE ON SEQUENCE net.http_request_queue_id_seq FROM authenticator",
        ),
        (
            "GRANT SELECT ON net._http_response TO ci_egress_inherited;"
            "GRANT ci_egress_inherited TO anon WITH INHERIT FALSE, SET TRUE",
            "REVOKE ci_egress_inherited FROM anon;"
            "REVOKE SELECT ON net._http_response FROM ci_egress_inherited",
        ),
    ]
    for grant, revoke in mutations:
        execute(container, grant + ";")
        require(read_probe(container, name)[0] == "BLOCKED", "ACL drift was accepted")
        execute(container, revoke + ";")
        require(read_probe(container, name)[0] == "PASS", "ACL did not return to baseline")
    execute(container, "ALTER TABLE net._http_response RENAME TO ci_missing_response;")
    require(read_probe(container, name)[0] == "UNVERIFIED", "Missing dependency accepted")
    execute(container, "ALTER TABLE net.ci_missing_response RENAME TO _http_response;")
    print("PASS: effective transport ACL, six grant mutations, missing dependency fails closed")


def check_capture(container):
    name = "nbp_capture_evidence_probe.sql"
    execute(
        container,
        """
        TRUNCATE radar_runtime.nbp_fetch_log, net.mock_queue RESTART IDENTITY;
        ALTER TABLE radar_runtime.nbp_fetch_log
            ADD COLUMN html_status integer, ADD COLUMN api_status integer,
            ADD COLUMN html_hash text, ADD COLUMN api_hash text, ADD COLUMN parsed jsonb;
        """,
    )
    require(read_probe(container, name)[0] == "UNVERIFIED", "Empty capture was accepted")
    execute(
        container,
        """
        INSERT INTO radar_runtime.nbp_fetch_log (
            slot_at, mode, html_request_id, api_request_id, dispatched_at, status, finished_at,
            html_status, api_status, html_hash, api_hash, parsed
        ) VALUES (
            '2026-01-02T08:00:00+01:00', 'DUE', 1, 2, '2026-01-02T08:00:00+01:00',
            'VERIFIED', '2026-01-02T08:01:00+01:00', 200, 200, repeat('a',32), repeat('b',32),
            jsonb_build_object(
                'code','DR_RAW_NBP_USDPLN_MID','value',4.01,'date','2026-01-02',
                'release_reference','synthetic',
                'capture_method','automated_nbp_html_api_exact_match_v1',
                'source_url','https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/',
                'secondary_crosscheck','https://api.nbp.pl/api/exchangerates/rates/a/usd/?format=json'
            )
        );
        CREATE TABLE radar_runtime.ci_capture_baseline AS SELECT * FROM radar_runtime.nbp_fetch_log;
        """,
    )
    require(
        read_probe(container, name) == ["PASS", "1", "1", "0", "NOT_PROVEN"],
        "Complete constrained evidence",
    )
    mutations = [
        "html_hash = NULL",
        "api_status = 500",
        "api_request_id = html_request_id",
        "finished_at = dispatched_at - interval '1 second'",
        "parsed = parsed || jsonb_build_object('raw_body','synthetic')",
        "parsed = parsed - 'secondary_crosscheck'",
        "parsed = parsed || jsonb_build_object('value',-1)",
        "parsed = parsed || jsonb_build_object('value','4.01')",
        "parsed = parsed || jsonb_build_object('date','2026-02-30')",
        "parsed = parsed || jsonb_build_object('release_reference','')",
        "parsed = NULL",
        "parsed = 'null'::jsonb",
        "parsed = '42'::jsonb",
        "parsed = '[]'::jsonb",
    ]
    for mutation in mutations:
        execute(container, "UPDATE radar_runtime.nbp_fetch_log SET " + mutation + ";")
        require(read_probe(container, name)[0] == "BLOCKED", "Invalid capture accepted")
        execute(
            container,
            "TRUNCATE radar_runtime.nbp_fetch_log;"
            "INSERT INTO radar_runtime.nbp_fetch_log SELECT * FROM radar_runtime.ci_capture_baseline;",
        )
    require(read_probe(container, name)[0] == "PASS", "Capture baseline not restored")
    print("PASS: constrained capture, fourteen invalid evidence mutations, no raw replay claim")


if __name__ == "__main__":
    check_acl("radar-ci-postgres")
    check_capture("radar-ci-postgres")
