import plistlib
import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.launchd import (
    build_auto_dream_launchd_plan,
    build_launchd_plan,
    build_launchd_plist,
    write_launchd_plist,
)


class LaunchdPlanTest(unittest.TestCase):
    def test_launchd_plan_is_real_account_readonly(self) -> None:
        plan = build_launchd_plan("/tmp/portfolio-review-agent", hour=8, minute=15)
        plist = build_launchd_plist(plan)

        self.assertEqual(plan["live_trading"], "forbidden")
        self.assertEqual(plist["StartCalendarInterval"], {"Hour": 8, "Minute": 15})
        self.assertIn("run_daily_cycle.py", " ".join(plist["ProgramArguments"]))
        self.assertIn("real_readonly_moomoo", plist["ProgramArguments"])

    def test_write_launchd_plist(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            plan = build_launchd_plan(tmpdir)
            path = write_launchd_plist(plan)

            self.assertTrue(Path(path).exists())
            loaded = plistlib.loads(Path(path).read_bytes())
            self.assertEqual(loaded["Label"], "com.portfolio-review-agent.daily")
            self.assertFalse(loaded["RunAtLoad"])

    def test_auto_dream_launchd_plan_runs_at_three(self) -> None:
        plan = build_auto_dream_launchd_plan("/tmp/portfolio-review-agent")
        plist = build_launchd_plist(plan)

        self.assertEqual(plan["live_trading"], "forbidden")
        self.assertEqual(plan["schedule"], {"hour": 3, "minute": 0})
        self.assertEqual(plist["StartCalendarInterval"], {"Hour": 3, "Minute": 0})
        self.assertIn("run_auto_dream.py", " ".join(plist["ProgramArguments"]))
        self.assertEqual(plist["Label"], "com.portfolio-review-agent.auto-dream")


if __name__ == "__main__":
    unittest.main()
