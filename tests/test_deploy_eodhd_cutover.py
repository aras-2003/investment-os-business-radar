"""Adapter boundary checks for draft protected package admission."""

import base64
import io
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from scripts import deploy_eodhd_cutover as adapter
from scripts import eodhd_cutover_release_candidate as release
from scripts.eodhd_all_atomic_cutover_candidate import Cutover
from scripts.release_packages import PACKAGES


def evidence():
    ref = "tywxkbbrgjpiqzgzqqoy"
    claims = {"ref": ref, "role": "anon", "exp": int(datetime.now(timezone.utc).timestamp()) + 600}
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return {
        "project_ref": ref,
        "test_project_ref": "b" * 20,
        "cutover_input": json.dumps(
            {
                "project_url": f"https://{ref}.supabase.co",
                "anon_jwt": f"header.{payload}.signature",
                "retention": {ticker.lower(): "a" * 64 for ticker in adapter.TICKERS},
            }
        ),
        "prod_account_window_attested": True,
    }


class Response(io.BytesIO):
    status = 200


class AdapterTest(unittest.TestCase):
    def test_registered_package_still_requires_private_evidence(self):
        self.assertEqual(PACKAGES[adapter.PACKAGE], release.SCOPE)
        env = {
            "BR_RELEASE_PACKAGE": adapter.PACKAGE,
            "GITHUB_SHA": "a" * 40,
            "CANDIDATE_SHA256": "b" * 64,
            "BR_RELEASE_EVIDENCE": "{}",
        }
        with patch.dict(os.environ, env), patch.object(adapter, "psql") as sql:
            self.assertEqual(adapter.main(), 1)
            sql.assert_not_called()

    def test_protected_registration_and_exact_owner_comment(self):
        from scripts.release_packages import execute_package, verify_artifact
        from scripts.resolve_package_release import resolve

        with patch.object(release, "verify", return_value="b" * 64):
            self.assertEqual(
                verify_artifact(adapter.PACKAGE, "owner/repo", "a" * 40, "1"), "b" * 64
            )
        with patch.object(adapter, "main", return_value=0):
            self.assertEqual(execute_package(adapter.PACKAGE), 0)
        with (
            patch("scripts.resolve_package_release.resolve_ci_run", return_value="1"),
            patch.object(release, "candidate_digest", return_value="b" * 64),
        ):
            self.assertEqual(
                resolve("owner/repo", "a" * 40, adapter.PACKAGE), ("1", "", "b" * 64, "")
            )
        identity = "c" * 64
        approval = {
            "state": "approved",
            "user": {"login": "owner"},
            "environments": [{"name": "production"}],
            "comment": f"{adapter.PACKAGE} {identity}",
        }
        env = {"GITHUB_REPOSITORY": "owner/repo", "GITHUB_RUN_ID": "1"}
        with patch.dict(os.environ, env), patch.object(adapter, "protection_main", return_value=0):
            for row, expected in ((approval, True), (approval | {"comment": ""}, False)):
                with patch.object(adapter, "api", return_value=json.dumps([row]).encode()):
                    self.assertEqual(adapter.owner_approved(identity), expected)
        with patch.object(adapter, "protection_main", return_value=1):
            self.assertFalse(adapter.owner_approved(identity))

    def test_approval_binds_evidence_and_sql(self):
        plan = Cutover("BEGIN;", "SELECT 1;")
        original = evidence()
        identity = adapter.approval_id(original, plan)
        self.assertNotEqual(identity, adapter.approval_id(original | {"action": "HOLD"}, plan))
        self.assertNotEqual(identity, adapter.approval_id(original, Cutover("BEGIN;", "SELECT 2;")))

    def test_private_stage_is_pinned_and_inside_transaction(self):
        claims = (
            base64.urlsafe_b64encode(
                json.dumps(
                    {"ref": "tywxkbbrgjpiqzgzqqoy", "role": "anon", "exp": 4102444800}
                ).encode()
            )
            .decode()
            .rstrip("=")
        )
        raw = json.dumps(
            {
                "project_url": "https://tywxkbbrgjpiqzgzqqoy.supabase.co",
                "anon_jwt": f"synthetic.{claims}.synthetic",
                "retention": {ticker.lower(): "a" * 64 for ticker in adapter.TICKERS},
            }
        )
        pin = adapter.digest(raw.encode())
        gateway = adapter.route_config(pin)
        plan = Cutover("BEGIN;\n-- LOCKS\n" + gateway + "-- VERIFY\n", "-- INVERSE")
        staged = adapter.stage_input(plan, raw, pin)
        self.assertNotIn(raw, staged.forward)
        self.assertIn(
            "COPY pg_temp.p01_cutover_input(raw_hex) FROM STDIN;\n"
            + raw.encode().hex()
            + "\n\\.\n",
            staged.forward,
        )
        self.assertLess(staged.forward.index("-- LOCKS"), staged.forward.index("COPY"))
        self.assertLess(staged.forward.index("TRUNCATE"), staged.forward.index(gateway))
        self.assertIn(
            "DELETE FROM vault.secrets WHERE name='br_p01_eodhd_cutover_input_v1';", staged.forward
        )
        self.assertEqual(staged.inverse, plan.inverse)
        with self.assertRaises(ValueError):
            adapter.stage_input(plan, raw + " ", pin)

    def test_copy_payload_excludes_provider_token_and_private_retention_text(self):
        from scripts.check_eodhd_copy_staging import synthetic_input

        raw = synthetic_input()
        adapter.validate_stage_payload(raw)
        value = json.loads(raw)
        with self.assertRaises(ValueError):
            adapter.validate_stage_payload(json.dumps(value | {"EODHD_API_KEY": "synthetic"}))
        value["retention"]["iuit"] = "private document text"
        with self.assertRaises(ValueError):
            adapter.validate_stage_payload(json.dumps(value))

    def test_prod_probe_exact_host(self):
        item = evidence()
        nonce = "c" * 48
        req = adapter.probe_request(item, nonce)
        self.assertEqual(
            req.full_url,
            f"https://{item['project_ref']}.supabase.co/functions/v1/{adapter.SLUG}",
        )
        self.assertEqual(req.method, "POST")
        with self.assertRaises(ValueError):
            adapter.probe_request(item | {"test_project_ref": item["project_ref"]}, nonce)
        with self.assertRaises(ValueError):
            adapter.probe_request(item | {"prod_account_window_attested": False}, nonce)
        with self.assertRaises(ValueError):
            adapter.probe_request(item | {"project_ref": item["test_project_ref"]}, nonce)
        with self.assertRaises(ValueError):
            adapter.probe_request(item, "invalid")
        with self.assertRaises(ValueError):
            adapter.NoRedirect().redirect_request(None, None, None, None, None, None)

    def test_fresh_prod_quota_blocks_after_16_used(self):
        now = datetime.now(timezone.utc)
        data = {
            "status": "ACCOUNT_QUOTA_OBSERVED",
            "observed_at": now.isoformat(),
            "counter_day": now.date().isoformat(),
            "used": 16,
            "limit": 20,
            "remaining": 4,
            "provider_data_requests": 0,
        }
        for used in (16, 0):
            with self.subTest(used=used):
                data["used"] = used
                data["remaining"] = 20 - used
                quota = adapter.read_quota(
                    evidence(),
                    {},
                    "c" * 48,
                    open_request=lambda *_a, **_kw: Response(json.dumps(data).encode()),
                    run=lambda _env, _sql: "0",
                )
                if used:
                    with self.assertRaises(ValueError):
                        release.validate_live_quota(quota, now + timedelta(seconds=1))
                else:
                    release.validate_live_quota(quota, now + timedelta(seconds=1))
        data["provider_data_requests"] = 1
        with self.assertRaises(ValueError):
            adapter.read_quota(
                evidence(),
                {},
                "c" * 48,
                open_request=lambda *_a, **_kw: Response(json.dumps(data).encode()),
                run=lambda _env, _sql: "0",
            )

    def test_legacy_recovery_remains_blocked(self):
        item = {
            "action": "RETURN_LEGACY",
            "legacy_def": "",
            "cron": "",
            "legacy_operational_status": "READY_FOR_LEGACY_RETURN",
        }
        with self.assertRaisesRegex(ValueError, "scheduler qualification"):
            adapter.build_plan(item, "a" * 40, read=lambda *_a: b"mock")

    def test_corrective_rehearsal_and_readback(self):
        calls = []
        markers = []

        def run(sql):
            calls.append(sql)
            return "a" * 64

        result = adapter.execute_corrective(
            "BEGIN;\n",
            authorize=lambda: True,
            run=run,
            before_commit=lambda: markers.append("commit"),
        )
        self.assertEqual(result, "a" * 64)
        self.assertEqual(markers, ["commit"])
        self.assertIn("ROLLBACK;", calls[0])
        self.assertIn("COMMIT;", calls[1])
        self.assertIn("READ ONLY", calls[2])
