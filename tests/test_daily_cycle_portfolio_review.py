import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.daily_cycle import run_daily_cycle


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


if __name__ == "__main__":
    unittest.main()
