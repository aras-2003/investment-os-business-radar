import unittest
from unittest.mock import patch

from scripts.dol_history_release import (
    ARCHIVE_COMMIT,
    CAPTURES,
    PROFILE,
    STAMPS,
    expected_readback,
    render,
    validate_manifest,
    validate_readback,
)


def manifest_fixture():
    captures = []
    for (report, url, size, digest, rows_digest), stamp in zip(CAPTURES, STAMPS, strict=True):
        day = report[0].isoformat()
        captures.append(
            {
                "release_date": day,
                "source_url": url,
                "bytes": size,
                "sha256": digest,
                "rows": 54,
                "rows_sha256": rows_digest,
                "retrieved_at": stamp,
                "published_at": day + "T13:30:00Z",
                "path": f"releases/evidence/dol/history/captures/{day}.pdf.b64",
            }
        )
    return {
        "contract": "DOL_HISTORY_IMMUTABLE_REPLAY_INPUT_V1",
        "archive_commit": ARCHIVE_COMMIT,
        "capture_profile_candidate": PROFILE,
        "scope": "DOL_DATED_HISTORY_RESEARCH_ONLY",
        "canonical_ingest_authorized": False,
        "point_in_time_certified": False,
        "captures": captures,
        "expected": {
            "bytes": 1010283,
            "rows": 108,
            "target_weeks": 103,
            "target_start": "2024-12-14",
            "target_end": "2026-11-28",
        },
    }


class DOLReleaseTests(unittest.TestCase):
    def test_manifest_exact_and_timestamp_drift(self):
        manifest = manifest_fixture()
        validate_manifest(manifest)
        manifest["captures"][0]["retrieved_at"] = STAMPS[1]
        with self.assertRaisesRegex(ValueError, "MANIFEST_CAPTURE"):
            validate_manifest(manifest)

    def test_noncanonical_and_pit(self):
        for flag in ("canonical_ingest_authorized", "point_in_time_certified"):
            manifest = manifest_fixture()
            manifest[flag] = True
            with self.assertRaisesRegex(ValueError, "MANIFEST_IDENTITY"):
                validate_manifest(manifest)

    def test_v6_is_not_a_production_candidate(self):
        with patch("scripts.dol_history_release.scope_version", return_value=6):
            with self.assertRaisesRegex(ValueError, "RELEASE_SCHEMA"):
                render(b"v6", b"silver", [], manifest_fixture(), "a" * 64, "b" * 64, "c" * 64)

    def test_committed_readback_exact(self):
        observed = dict(expected_readback(), catalog="a" * 64)
        validate_readback(observed, "a" * 64)
        observed["etfiq_scope"] = True
        with self.assertRaisesRegex(ValueError, "COMMITTED_READBACK"):
            validate_readback(observed, "a" * 64)

    def test_catalog_drift_is_blocking(self):
        observed = dict(expected_readback(), catalog="a" * 64)
        with self.assertRaisesRegex(ValueError, "COMMITTED_READBACK"):
            validate_readback(observed, "b" * 64)

    def test_correct_edition_values_with_wrong_pdf_lineage_rejected(self):
        observed = dict(expected_readback(), catalog="a" * 64)
        editions = observed["editions"]
        editions[0][1:3], editions[1][1:3] = editions[1][1:3], editions[0][1:3]
        with self.assertRaisesRegex(ValueError, "COMMITTED_READBACK"):
            validate_readback(observed, "a" * 64)
