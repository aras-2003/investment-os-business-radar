"""Validate the read-only managed boundary catalog on disposable state."""

import json

from scripts.run_transport_profile import FIXTURES, execute, require


def read_catalog(container):
    sql = (FIXTURES / "managed_egress_catalog.sql").read_text()
    return json.loads(execute(container, sql))


def run(container):
    baseline = read_catalog(container)
    require(baseline["client_roles_checked"] == 3, "Missing client roles")
    require(baseline["net_dependencies_present"], "Missing mock transport")
    require("net" in baseline["transport_schemas"], "Transport discovery")
    require(baseline["client_login_count"] == 0, "Client LOGIN baseline")
    execute(container, "ALTER ROLE anon LOGIN;")
    require(read_catalog(container)["client_login_count"] == 1, "Client LOGIN drift")
    execute(container, "ALTER ROLE anon NOLOGIN;")
    execute(
        container, "CREATE SCHEMA ci_egress_write; GRANT CREATE ON SCHEMA ci_egress_write TO anon;"
    )
    require(
        read_catalog(container)["client_writable_schema_count"]
        > baseline["client_writable_schema_count"],
        "Client CREATE drift",
    )
    execute(container, "DROP SCHEMA ci_egress_write;")
    execute(container, "ALTER TABLE net._http_response RENAME TO ci_missing_response;")
    require(not read_catalog(container)["net_dependencies_present"], "Missing dependency")
    execute(container, "ALTER TABLE net.ci_missing_response RENAME TO _http_response;")
    require(read_catalog(container) == baseline, "Catalog baseline not restored")
    print("PASS: managed egress catalog discovery, LOGIN/CREATE drift and missing dependency")


if __name__ == "__main__":
    run("radar-ci-postgres")
