import plistlib
import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.launchd import (
    build_api_server_launchd_plan,
    build_auto_dream_launchd_plan,
    build_jiuge_observation_launchd_plan,
    build_launchd_plan,
    build_launchd_plist,
    build_x_blogger_monitor_launchd_plan,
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

    def test_jiuge_observation_launchd_plan_runs_five_times(self) -> None:
        plan = build_jiuge_observation_launchd_plan("/tmp/portfolio-review-agent")
        plist = build_launchd_plist(plan)

        self.assertEqual(plan["live_trading"], "forbidden")
        self.assertEqual(
            plist["StartCalendarInterval"],
            [
                {"Hour": 9, "Minute": 30},
                {"Hour": 11, "Minute": 0},
                {"Hour": 14, "Minute": 30},
                {"Hour": 21, "Minute": 30},
                {"Hour": 23, "Minute": 0},
            ],
        )
        self.assertIn("run_jiuge_observation_capture.py", " ".join(plist["ProgramArguments"]))
        self.assertEqual(plist["Label"], "com.portfolio-review-agent.jiuge-observation")

    def test_x_blogger_monitor_launchd_plan_tracks_default_blogger(self) -> None:
        plan = build_x_blogger_monitor_launchd_plan("/tmp/portfolio-review-agent")
        plist = build_launchd_plist(plan)

        self.assertEqual(plan["live_trading"], "forbidden")
        self.assertEqual(plan["schedule"], {"hour": 7, "minute": 0})
        self.assertIn("run_x_blogger_monitor.py", " ".join(plist["ProgramArguments"]))
        self.assertIn("https://x.com/aleabitoreddit", plist["ProgramArguments"])
        self.assertIn("--x-backend", plist["ProgramArguments"])
        self.assertIn("x-mcp", plist["ProgramArguments"])
        self.assertIn("--xurl-command", plist["ProgramArguments"])
        self.assertIn("--twitter-command", plist["ProgramArguments"])
        self.assertEqual(plist["Label"], "com.portfolio-review-agent.x-blogger-monitor")

    def test_api_server_launchd_plan_runs_at_load(self) -> None:
        plan = build_api_server_launchd_plan("/tmp/portfolio-review-agent", port=8090)
        plist = build_launchd_plist(plan)

        self.assertEqual(plan["live_trading"], "forbidden")
        self.assertIn("serve_api.py", " ".join(plist["ProgramArguments"]))
        self.assertIn("8090", plist["ProgramArguments"])
        self.assertTrue(plist["RunAtLoad"])
        self.assertEqual(plist["Label"], "com.portfolio-review-agent.api-server")


if __name__ == "__main__":
    unittest.main()
