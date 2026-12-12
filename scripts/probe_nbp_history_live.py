"""One bounded read-only public source diagnostic; never log source payloads."""

from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from scripts.nbp_archive_parity import (
    MAX_ARCHIVE_BYTES,
    YEARS,
    archive_shape,
    archive_url,
    decode_archive,
    reconcile,
)
from scripts.nbp_history_candidate import MAX_BYTES, request_plan


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("NBP_REDIRECT_DENIED")


def fetch(url, limit, media):
    opener = build_opener(NoRedirect())
    request = Request(url, headers={"Accept": media, "User-Agent": "BusinessRadar/1.0"})
    with opener.open(request, timeout=20) as response:
        if response.status != 200 or response.geturl() != url:
            raise ValueError("NBP_HTTP_STATUS")
        raw = response.read(limit + 1)
    if not 0 < len(raw) <= limit:
        raise ValueError("NBP_BODY_SIZE")
    return raw, datetime.now(timezone.utc).isoformat()


def main():
    stage = "ARCHIVE_TRANSPORT"
    try:
        # Qualify the failed path first; do not repeat successful API calls if blocked.
        archives = {}
        for year in YEARS:
            stage = f"ARCHIVE_TRANSPORT_{year}"
            archives[year] = fetch(
                archive_url(year), MAX_ARCHIVE_BYTES, "text/csv,application/octet-stream,*/*"
            )[0]
        print(f"PASS: NBP annual archive transport, captures={len(archives)}")
        for year in YEARS:
            stage = f"ARCHIVE_PARSE_{year}"
            print(f"NBP archive structure {year}: {archive_shape(archives[year])}")
            decode_archive(archives[year], year)
        print("PASS: NBP annual archive structure")
        stage = "API_TRANSPORT"
        captures = [fetch(url, MAX_BYTES, "application/json") for _, _, url in request_plan()]
        print(f"PASS: NBP API transport, captures={len(captures)}")
        stage = "PARITY"
        result = reconcile(captures, archives)
        print(
            f"PASS: NBP archive parity, publications={result['publication_count']}, "
            f"observations={len(result['observations'])}, currencies=6"
        )
    except HTTPError as exc:
        print(f"BLOCKED: NBP_HISTORY_{stage} HTTP_STATUS_{exc.code}")
        return 1
    except Exception as exc:
        # Fixed stage and known code only, never provider body or exception URL.
        reason = str(exc)
        safe = reason if isinstance(exc, ValueError) and reason.startswith("NBP_") else ""
        if safe and not safe.replace("_", "").isalnum():
            safe = ""
        print(f"BLOCKED: NBP_HISTORY_{stage} {type(exc).__name__} {safe}".rstrip())
        return 1
    print("DIAGNOSTIC ONLY: no database ingestion or release authorization")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
