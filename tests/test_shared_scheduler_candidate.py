import unittest

from pglast.parser import parse_sql_json

from scripts.shared_scheduler_candidate import (
    CADENCE,
    COMMAND,
    EXTENSION,
    JOB,
    REGISTER_DISABLED,
    SMOKE_START,
    SMOKE_STOP,
)


class SharedSchedulerCandidateTests(unittest.TestCase):
    def test_exact_binding(self):
        self.assertEqual(JOB, "business-radar-control-plane")
        self.assertEqual(CADENCE, "*/5 * * * *")
        self.assertEqual(COMMAND, "SELECT investment_os_internal.br_control_tick_v1();")
        self.assertIn("cron.schedule(", REGISTER_DISABLED)
        self.assertIn("active=>false", REGISTER_DISABLED)
        self.assertIn("SCHEDULER_IDENTITY_EXISTS", REGISTER_DISABLED)
        self.assertIn("pg_try_advisory_xact_lock", REGISTER_DISABLED)
        self.assertNotIn("LOCK TABLE cron.job", REGISTER_DISABLED)

    def test_smoke_is_disabled_route_only_and_restore_is_exact(self):
        self.assertIn("SCHEDULER_SMOKE_ROUTE_NOT_DISABLED", SMOKE_START)
        self.assertIn("state='REQUESTED'", SMOKE_START)
        self.assertIn("schedule=>'10 seconds',active=>true", SMOKE_START)
        self.assertIn("schedule=>'*/5 * * * *',active=>false", SMOKE_STOP)
        self.assertIn("SCHEDULER_STOP_POSTCONDITION", SMOKE_STOP)

    def test_sql_parses_and_no_direct_catalog_writes(self):
        for sql in (EXTENSION, REGISTER_DISABLED, SMOKE_START, SMOKE_STOP):
            self.assertTrue(parse_sql_json(sql))
            self.assertNotIn("UPDATE cron.job", sql)
            self.assertNotIn("DELETE FROM cron.job", sql)
            self.assertNotIn("DROP EXTENSION", sql)
            self.assertNotIn("GRANT ", sql)
