"""Render a bounded Silver candidate from two trusted Bronze captures; no I/O to DB."""

import hashlib
import json
from pathlib import Path
from uuid import UUID

from scripts.nbp_daily_candidate import daily_url, normalize_daily_pair

TEMPLATE = Path(__file__).with_name("templates") / "nbp_daily_publish.sql.in"


def publish_sql(day, api, html, api_id, html_id, api_at, html_at):
    # The outer runtime must provide capture IDs, actual retrieval times and approved occurrence.
    if UUID(str(api_id)) == UUID(str(html_id)):
        raise ValueError("Distinct capture identities required")
    result = normalize_daily_pair(api, html, day, api_at, daily_url(day))
    # Validate the HTML timestamp separately through the same date boundary.
    normalize_daily_pair(api, html, day, html_at, daily_url(day))
    facts = result["observations"]
    manifest = {
        "date": day.isoformat(),
        "table_number": facts[0]["table_number"],
        "api_id": str(UUID(str(api_id))),
        "html_id": str(UUID(str(html_id))),
        "api_sha256": hashlib.sha256(api).hexdigest(),
        "html_sha256": hashlib.sha256(html).hexdigest(),
        "api_at": api_at,
        "html_at": html_at,
        "facts": [
            {
                "indicator_code": fact["indicator_code"],
                "value": fact["value"],
                "unit": fact["unit"].replace("PLN per 1 ", "PLN_PER_"),
            }
            for fact in facts
        ],
    }
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("__MANIFEST_HEX__") != 1:
        raise ValueError("Daily SQL template identity")
    return template.replace("__MANIFEST_HEX__", json.dumps(manifest).encode().hex())
