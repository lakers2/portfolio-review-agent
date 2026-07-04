import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from portfolio_review_agent.daily_cycle import run_daily_cycle
from portfolio_review_agent.models import AccountMode, AccountSnapshot, AssetClass, PortfolioSnapshot, Position


class DailyCyclePortfolioReviewTest(unittest.TestCase):
    def test_daily_cycle_writes_review_even_when_broker_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            result = run_daily_cycle(
                broker="unsupported",
                runs_root=tmpdir,
                host="127.0.0.1",
                port=1,
                include_information_trades=False,
            )

            self.assertIn(result["status"], {"completed", "degraded"})
            self.assertIn("review_id", result)
            self.assertTrue(Path(result["path"]).exists())
            review_step = [step for step in result["steps"] if step["name"] == "portfolio_review"][0]
            self.assertTrue(Path(review_step["artifacts"]["review"]).exists())
            self.assertEqual(result["live_trading"], "forbidden")

    def test_daily_cycle_does_not_run_auto_dream_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = PortfolioSnapshot(
                account=AccountSnapshot(
                    snapshot_id="snap_daily",
                    broker="moomoo",
                    account_id="12***89",
                    account_mode=AccountMode.MANUAL_SNAPSHOT,
                    currency="USD",
                    cash=2500,
                    buying_power=2500,
                    total_assets=10000,
                    market_value=7500,
                    captured_at="2026-06-26T00:00:00Z",
                ),
                positions=[Position("US.NVDA", AssetClass.EQUITY, 10, 100, 250, 2500)],
            )

            with patch(
                "portfolio_review_agent.daily_cycle.sync_portfolio_snapshot",
                return_value={"snapshot": snapshot, "paths": {}},
            ):
                result = run_daily_cycle(
                    account_mode=AccountMode.MANUAL_SNAPSHOT,
                    runs_root=tmpdir,
                    include_information_trades=False,
                )

            self.assertEqual(result["status"], "completed")
            self.assertNotIn("auto_dream", [step["name"] for step in result["steps"]])
            self.assertFalse((Path(tmpdir) / "auto_dream" / "latest.json").exists())

    def test_daily_cycle_can_run_auto_dream_when_explicitly_requested(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = PortfolioSnapshot(
                account=AccountSnapshot(
                    snapshot_id="snap_daily",
                    broker="moomoo",
                    account_id="12***89",
                    account_mode=AccountMode.MANUAL_SNAPSHOT,
                    currency="USD",
                    cash=2500,
                    buying_power=2500,
                    total_assets=10000,
                    market_value=7500,
                    captured_at="2026-06-26T00:00:00Z",
                ),
                positions=[Position("US.NVDA", AssetClass.EQUITY, 10, 100, 250, 2500)],
            )

            with patch(
                "portfolio_review_agent.daily_cycle.sync_portfolio_snapshot",
                return_value={"snapshot": snapshot, "paths": {}},
            ):
                result = run_daily_cycle(
                    account_mode=AccountMode.MANUAL_SNAPSHOT,
                    runs_root=tmpdir,
                    include_information_trades=False,
                    include_auto_dream=True,
                )

            self.assertEqual(result["status"], "completed")
            self.assertIn("auto_dream", [step["name"] for step in result["steps"]])
            self.assertTrue((Path(tmpdir) / "auto_dream" / "latest.json").exists())

    def test_daily_cycle_can_run_x_blogger_monitor_when_explicitly_requested(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = PortfolioSnapshot(
                account=AccountSnapshot(
                    snapshot_id="snap_daily",
                    broker="moomoo",
                    account_id="12***89",
                    account_mode=AccountMode.MANUAL_SNAPSHOT,
                    currency="USD",
                    cash=2500,
                    buying_power=2500,
                    total_assets=10000,
                    market_value=7500,
                    captured_at="2026-06-26T00:00:00Z",
                ),
                positions=[Position("US.NVDA", AssetClass.EQUITY, 10, 100, 250, 2500)],
            )

            with patch(
                "portfolio_review_agent.daily_cycle.sync_portfolio_snapshot",
                return_value={"snapshot": snapshot, "paths": {}},
            ), patch(
                "portfolio_review_agent.x_blogger_monitor.run_x_blogger_monitor",
                return_value={"status": "completed", "run_id": "xmon_test"},
            ):
                result = run_daily_cycle(
                    account_mode=AccountMode.MANUAL_SNAPSHOT,
                    runs_root=tmpdir,
                    include_information_trades=False,
                    include_x_blogger_monitor=True,
                    x_bloggers=["https://x.com/aleabitoreddit"],
                )

            step = [item for item in result["steps"] if item["name"] == "x_blogger_monitor"][0]
            self.assertEqual(result["status"], "completed")
            self.assertEqual(step["run_id"], "xmon_test")


if __name__ == "__main__":
    unittest.main()
