import json
import unittest
from pathlib import Path

from scripts.check_bounded_append import check_function
from scripts.process_profiles import BOUNDED_APPEND, append_profile_valid

SAMPLE = json.loads(
    (Path(__file__).resolve().parent / "fixtures/bounded_append_profile.json").read_text()
)


class AppendProfileTests(unittest.TestCase):
    def test_sample(self):
        self.assertEqual(check_function(SAMPLE["source"], SAMPLE["contract"]), [])

    def test_calendar_expressions(self):
        source = SAMPLE["source"].replace(
            "RETURN jsonb_build_object('value', p_value);",
            "RETURN jsonb_build_object("
            "'weekday', extract(isodow FROM date '2024-01-13'), "
            "'publication', (date '2024-01-18' + time '08:30') "
            "AT TIME ZONE 'America/New_York');",
        )
        self.assertEqual(check_function(source, SAMPLE["contract"]), [])

    def test_reject_effect_scope(self):
        for changed in (
            SAMPLE["source"].replace("VOLATILE", "IMMUTABLE"),
            SAMPLE["source"].replace("SECURITY INVOKER", "SECURITY DEFINER"),
            SAMPLE["source"].replace("SET search_path = ''", "SET search_path = public"),
            SAMPLE["source"].replace("authenticated, service_role", "authenticated"),
            SAMPLE["source"].replace(
                "INSERT INTO public.market_observations(value) VALUES (p_value);",
                "DELETE FROM public.market_observations;",
            ),
            SAMPLE["source"].replace(
                "public.market_observations(value)", "public.other_table(value)"
            ),
            SAMPLE["source"].replace("VALUES (p_value);", "VALUES (p_value), (p_value + 1);", 1),
            SAMPLE["source"].replace(
                "RETURN jsonb_build_object('value', p_value);", "RETURN net.http_get('x');"
            ),
        ):
            with self.subTest(changed=changed):
                self.assertTrue(check_function(changed, SAMPLE["contract"]))

    def test_contract(self):
        row = {
            "test_profile": BOUNDED_APPEND,
            "layer": "silver",
            "class": "domain",
            "status": "PILOT_NOT_CONNECTED",
            "side_effects": ["append_observations", "append_receipt"],
            "resource_budget": {"relation_reads": 10, "writes": 3, "network_calls": 0},
            "dependency_fixture": "tests/fixtures/example_dependencies.sql",
            "dependency_fixture_sha256": "0" * 64,
        }
        self.assertTrue(append_profile_valid(row))
        for key, value in (
            ("network_calls", 1),
            ("writes", 4),
            ("relation_reads", 31),
        ):
            changed = {**row, "resource_budget": {**row["resource_budget"], key: value}}
            self.assertFalse(append_profile_valid(changed))
        self.assertFalse(append_profile_valid({**row, "status": "PROD"}))
