"""Read-only evidence comparison for M34-M36; never authorizes or writes a release."""

import re
from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

WARSAW = ZoneInfo("Europe/Warsaw")
MODELS = frozenset(f"DR{i:02}" for i in range(1, 11))
IDENTITY = ("report_id", "archive_run_key", "archive_as_of", "archive_sha256")
MODEL_FIELDS = ("status", "strict_score", "coverage")
HEX = re.compile(r"[0-9a-f]{64}")
TERMINAL_DISPOSITIONS = frozenset(
    {"RESOLVED", "FAILED", "BLOCKED", "RETRY_WAIT", "STILL_DUE", "WEEKLY_REVIEW_WAIT"}
)


def instant(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("timezone required")
    return result


def normalized_models(rows: list[dict[str, Any]]) -> dict[str, tuple]:
    """The adapter supplies canonical status and display-precision numeric strings."""
    result = {}
    for row in rows:
        code = row["code"]
        if code in result:
            raise ValueError("duplicate model")
        values = tuple(row[field] for field in MODEL_FIELDS)
        if not isinstance(values[0], str) or not values[0]:
            raise ValueError("missing model status")
        if any(value is not None and not isinstance(value, str) for value in values[1:]):
            raise ValueError("numeric fields must be normalized strings or null")
        result[code] = values
    if result.keys() != MODELS:
        raise ValueError("wrong model set")
    return result


def artifact_state(expected: dict, observed: dict | None) -> str:
    if observed is None:
        return "UNVERIFIED"
    try:
        if any(expected[k] != observed[k] for k in IDENTITY if k != "archive_as_of"):
            return "IDENTITY_MISMATCH"
        if instant(expected["archive_as_of"]) != instant(observed["archive_as_of"]):
            return "IDENTITY_MISMATCH"
        if not HEX.fullmatch(expected["archive_sha256"]):
            return "INVALID_EVIDENCE"
        if normalized_models(expected["models"]) != normalized_models(observed["models"]):
            return "MODEL_MISMATCH"
        return "MATCH"
    except (KeyError, TypeError, ValueError):
        return "INVALID_EVIDENCE"


def automation_state(day: date, archive: dict, run: dict | None) -> str:
    """Correlate independently retrieved run metadata, not ledger self-attestation."""
    if run is None:
        return "UNVERIFIED"
    try:
        scheduled = instant(run["scheduled_for"])
        started = instant(run["started_at"])
        completed = instant(run["completed_at"])
        archived = instant(archive["archived_at"])
        if (
            scheduled.astimezone(WARSAW).date() != day
            or started.astimezone(WARSAW).date() != day
            or completed.astimezone(WARSAW).date() != day
        ):
            return "WRONG_DAY"
        if scheduled.astimezone(WARSAW).time() != time(8, 30):
            return "WRONG_NOMINAL_SCHEDULE"
        if not run["run_id"] or run["run_id"] != run["artifact_run_id"]:
            return "RUN_ID_MISMATCH"
        if run["recorded_status"] != "completed":
            return "NOT_COMPLETED"
        if run["artifact_truncated"] is not False:
            return "UNVERIFIED"
        if (
            not started <= completed
            or not instant(archive["archive_as_of"]) <= archived <= completed
        ):
            return "TIME_ORDER_MISMATCH"
        return "CORRELATED"
    except (KeyError, TypeError, ValueError):
        return "INVALID_EVIDENCE"


def ledger_state(day: date, archive: dict, notion: dict | None, ledger: dict | None) -> str:
    if ledger is None:
        return "MISSING"
    try:
        if ledger["phase"] != "READBACK_VERIFIED":
            return "READBACK_OPEN"
        if notion is None:
            return "NOTION_UNVERIFIED"
        if (
            ledger["report_id"] != f"BRIEF-{day:%Y%m%d}"
            or ledger["archive_run_key"] != archive["archive_run_key"]
            or instant(ledger["archive_as_of"]) != instant(archive["archive_as_of"])
            or not ledger["notion_page_id"]
            or ledger["notion_page_id"] != notion["page_id"]
        ):
            return "IDENTITY_MISMATCH"
        if instant(ledger["readback_at"]) < instant(archive["archived_at"]):
            return "TIME_ORDER_MISMATCH"
        return "READBACK_VERIFIED"
    except (KeyError, TypeError, ValueError):
        return "INVALID_EVIDENCE"


def compare_delivery(
    day: date,
    archive: dict,
    notion: dict | None,
    chat: dict | None,
    run: dict | None,
    ledger: dict | None,
) -> dict:
    """No receipt for user delivery can be inferred from these inputs."""
    notion_status = artifact_state(archive, notion)
    chat_status = artifact_state(archive, chat)
    auto_status = automation_state(day, archive, run)
    ledger_status = ledger_state(day, archive, notion, ledger)
    if archive.get("report_id") != f"BRIEF-{day:%Y%m%d}":
        notion_status = chat_status = "IDENTITY_MISMATCH"
    content_match = (
        notion_status == chat_status == "MATCH"
        and auto_status == "CORRELATED"
        and ledger_status == "READBACK_VERIFIED"
    )
    return {
        "notion": notion_status,
        "chat_artifact": chat_status,
        "automation": auto_status,
        "ledger": ledger_status,
        "content_correlation": "MATCH" if content_match else "INCOMPLETE",
        "chat_receipt": "UNVERIFIED",
        "end_to_end_verified": False,
    }


def id_set(rows: list[dict]) -> set[int]:
    ids = set()
    for row in rows:
        value = row["occurrence_id"]
        if type(value) is not int or value <= 0 or value in ids:
            raise ValueError("invalid or duplicate occurrence")
        ids.add(value)
    return ids


def compare_manifest(snapshot: dict | None, outcomes: list[dict]) -> dict:
    """Check exact-set settlement only. Trust and receipt lineage remain upstream."""
    result = {
        "scope_state": "UNVERIFIED",
        "missing": [],
        "unexpected": [],
        "unresolved": [],
        "full_due_cycle_verified": False,
    }
    if snapshot is None:
        return result | {"scope_state": "NO_CONTEMPORANEOUS_CAPTURE"}
    if not isinstance(snapshot, dict):
        return result | {"scope_state": "INVALID_EVIDENCE"}
    if snapshot.get("capture_mode") != "PRE_DISPATCH":
        return result | {"scope_state": "NO_CONTEMPORANEOUS_CAPTURE"}
    try:
        if not (
            instant(snapshot["slot_at"])
            <= instant(snapshot["captured_at"])
            <= instant(snapshot["dispatch_at"])
            <= instant(snapshot["cutoff_at"])
        ):
            raise ValueError("time order")
        if not HEX.fullmatch(snapshot["payload_sha256"]):
            raise ValueError("digest")
        expected = id_set(snapshot["scope"])
        actual = id_set(outcomes)
        if not expected and not HEX.fullmatch(snapshot.get("empty_scope_evidence_hash", "")):
            raise ValueError("unevidenced empty scope")
        if any(row["status"] not in TERMINAL_DISPOSITIONS for row in outcomes):
            raise ValueError("unknown disposition")
        missing, extra = sorted(expected - actual), sorted(actual - expected)
        unresolved = sorted(row["occurrence_id"] for row in outcomes if row["status"] != "RESOLVED")
        state = (
            "SCOPE_MISMATCH"
            if missing or extra
            else ("ACCOUNTED_WITH_GAPS" if unresolved else "STRUCTURAL_MATCH")
        )
        return result | {
            "scope_state": state,
            "missing": missing,
            "unexpected": extra,
            "unresolved": unresolved,
        }
    except (KeyError, TypeError, ValueError):
        return result | {"scope_state": "INVALID_EVIDENCE"}
