"""Evaluate a proposed managed boundary, not a production release authorization."""

import json
import sys

COUNTS = (
    "client_roles_checked",
    "client_login_count",
    "client_privileged_role_count",
    "client_writable_schema_count",
    "sync_http_reachable_roles",
)
REVIEWS = (
    "direct_database_credentials",
    "indirect_rpc_and_egress_paths",
    "request_secret_and_response_handling",
    "platform_upgrade_and_grant_drift",
    "worker_dependency_and_regression",
)


def string_set(value):
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() == item and item for item in value
    ):
        return None
    if len(set(value)) != len(value):
        return None
    return set(value)


def assess(catalog, evidence):
    """Known violations take precedence over missing evidence; never authorize release."""
    failures = []
    missing = []
    if not isinstance(catalog, dict) or not isinstance(evidence, dict):
        return "UNVERIFIED", ["invalid evidence structure"]
    for key in COUNTS:
        value = catalog.get(key)
        if type(value) is not int or value < 0:
            missing.append(key)
        elif key == "client_roles_checked":
            if value != 3:
                missing.append(key)
        elif value:
            failures.append(key)
    if catalog.get("net_dependencies_present") is not True:
        missing.append("net_dependencies_present")
    transports = string_set(catalog.get("transport_schemas"))
    logins = string_set(catalog.get("login_roles"))
    if transports is None or "net" not in transports:
        missing.append("transport_schemas")
    if not logins:
        missing.append("login_roles")
    api = evidence.get("api_config")
    if not isinstance(api, dict):
        missing.append("api_config")
    else:
        schemas = string_set(api.get("exposed_schemas"))
        source = api.get("source")
        reference = api.get("evidence_ref")
        if (
            schemas is None
            or source not in ("MANAGEMENT_API", "DASHBOARD")
            or not isinstance(reference, str)
            or not reference.strip()
        ):
            missing.append("api_config")
        if schemas is not None and transports is not None and schemas & transports:
            failures.append("transport_schema_exposed")
    approved = string_set(evidence.get("reviewed_login_roles"))
    if approved is None or logins is None:
        missing.append("reviewed_login_roles")
    elif approved != logins:
        failures.append("login_role_inventory_mismatch")
    reviews = evidence.get("reviews", {})
    if not isinstance(reviews, dict):
        reviews = {}
    for key in REVIEWS:
        row = reviews.get(key)
        if not isinstance(row, dict):
            missing.append(key)
            continue
        if row.get("status") == "FAIL":
            failures.append(key)
        elif (
            row.get("status") != "PASS"
            or not isinstance(row.get("evidence_ref"), str)
            or not row["evidence_ref"].strip()
        ):
            missing.append(key)
    if failures:
        return "BLOCKED", failures + missing
    if missing:
        return "UNVERIFIED", missing
    return "READY_FOR_OWNER_REVIEW", []


def main():
    # Input is private evidence, never a public CI artifact or credential.
    try:
        document = json.load(sys.stdin)
        status, reasons = assess(document["catalog"], document["evidence"])
    except (ValueError, KeyError, TypeError):
        status, reasons = "UNVERIFIED", ["invalid input"]
    print(json.dumps({"status": status, "reasons": reasons, "release_authorized": False}))
    return 0 if status == "READY_FOR_OWNER_REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
