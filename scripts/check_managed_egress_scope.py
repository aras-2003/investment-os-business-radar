"""Check scoped managed egress evidence; never authorize deployment."""

import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from scripts.check_managed_egress import assess, string_set

PROFILE = "managed_egress_public_v1"
FAMILIES = {
    "NBP_FX": {
        ("GET", "https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/"),
        ("GET", "https://api.nbp.pl/api/exchangerates/rates/a/usd/?format=json"),
    },
    "BLS_EMP": {("POST", "https://api.bls.gov/publicAPI/v1/timeseries/data/")},
    "US_TREASURY_STATIC": {
        ("GET", "https://home.treasury.gov/sites/default/files/interest-rates/yield.xml"),
    },
}
TREASURY_FAMILY = "US_TREASURY"
TREASURY_URL_PREFIX = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
    "?data=daily_treasury_yield_curve&field_tdr_date_value_month="
)
NBP_DAILY_FAMILY = "NBP_FX_DAILY"
NBP_DAILY_API_PREFIX = "https://api.nbp.pl/api/exchangerates/tables/a/"
NBP_DAILY_HTML = "https://nbp.pl/statystyka-i-sprawozdawczosc/kursy/tabela-a/"
SUPPORTED_FAMILIES = set(FAMILIES) | {TREASURY_FAMILY, NBP_DAILY_FAMILY}
PRIVATE_SCHEMAS = {
    "net",
    "radar_runtime",
    "radar_census_runtime",
    "radar_eodhd_http",
    "investment_os_internal",
}


def scoped_requests(rows):
    if not isinstance(rows, list) or not rows:
        return None
    if not all(
        isinstance(row, dict)
        and set(row) == {"method", "url"}
        and isinstance(row["method"], str)
        and isinstance(row["url"], str)
        for row in rows
    ):
        return None
    result = {(row["method"], row["url"]) for row in rows}
    return result if len(result) == len(rows) else None


def nbp_daily_requests_match(requests, now):
    if now.tzinfo is None or len(requests) != 2 or ("GET", NBP_DAILY_HTML) not in requests:
        return False
    method, url = next(iter(requests - {("GET", NBP_DAILY_HTML)}))
    match = re.fullmatch(
        re.escape(NBP_DAILY_API_PREFIX)
        + r"([0-9]{4}-[0-9]{2}-[0-9]{2})/\1/\?format=json",
        url,
    )
    if method != "GET" or match is None:
        return False
    try:
        day = date.fromisoformat(match[1])
    except ValueError:
        return False
    today = now.astimezone(ZoneInfo("Europe/Warsaw")).date()
    return today - timedelta(days=7) <= day <= today and day.weekday() < 5


def requests_match(family, requests, now):
    """Keep legacy scopes; admit one bounded, equal-date NBP pair for review."""
    if family == NBP_DAILY_FAMILY:
        return nbp_daily_requests_match(requests, now)
    if family != TREASURY_FAMILY:
        return requests == FAMILIES[family]
    if len(requests) != 1:
        return False
    method, url = next(iter(requests))
    match = re.fullmatch(re.escape(TREASURY_URL_PREFIX) + r"([0-9]{4})([0-9]{2})", url)
    if method != "GET" or match is None or now.tzinfo is None:
        return False
    try:
        month = date(int(match[1]), int(match[2]), 1)
    except ValueError:
        return False
    return date(1990, 1, 1) <= month <= now.astimezone(timezone.utc).date().replace(day=1)


def assess_scope(catalog, evidence, *, family, target_ref, commit, now):
    """Require private reviewed evidence bound to one family, target and commit."""
    if family not in SUPPORTED_FAMILIES:
        return "BLOCKED", ["unsupported_source_family"]
    status, reasons = assess(catalog, evidence)
    if not isinstance(evidence, dict):
        return "UNVERIFIED", reasons
    failures = list(reasons) if status == "BLOCKED" else []
    missing = list(reasons) if status == "UNVERIFIED" else []
    identity = {
        "profile": PROFILE,
        "source_group": family,
        "target_ref": target_ref,
        "commit_sha": commit,
    }
    if not target_ref or not re.fullmatch(r"[0-9a-f]{40}", commit):
        failures.append("invalid_expected_identity")
    for key, value in identity.items():
        if key not in evidence:
            missing.append(key)
        elif evidence[key] != value:
            failures.append(f"{key}_mismatch")
    try:
        reviewed = datetime.fromisoformat(evidence["reviewed_at"])
        if reviewed.tzinfo is None or now.tzinfo is None:
            raise ValueError("timezone required")
        if not timedelta(0) <= now - reviewed <= timedelta(hours=24):
            failures.append("stale_or_future_review")
    except (KeyError, TypeError, ValueError):
        missing.append("reviewed_at")
    requests = scoped_requests(evidence.get("requests"))
    if requests is None:
        missing.append("requests")
    elif not requests_match(family, requests, now):
        failures.append("request_scope_mismatch")
    api = evidence.get("api_config")
    if isinstance(api, dict):
        schemas = string_set(api.get("exposed_schemas"))
        if schemas is not None and schemas & PRIVATE_SCHEMAS:
            failures.append("private_schema_exposed")
    if failures:
        return "BLOCKED", failures + missing
    if missing:
        return "UNVERIFIED", missing
    return "READY_FOR_SCOPED_REVIEW", []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=sorted(SUPPORTED_FAMILIES), required=True)
    parser.add_argument("--target-ref", required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    try:
        document = json.load(sys.stdin)
        status, reasons = assess_scope(
            document["catalog"],
            document["evidence"],
            family=args.family,
            target_ref=args.target_ref,
            commit=args.commit,
            now=datetime.now(timezone.utc),
        )
    except (ValueError, KeyError, TypeError):
        status, reasons = "UNVERIFIED", ["invalid input"]
    print(json.dumps({"status": status, "reasons": reasons, "release_authorized": False}))
    return 0 if status == "READY_FOR_SCOPED_REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
