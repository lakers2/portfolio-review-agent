import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.models import AccountMode
from portfolio_review_agent.snapshot_sync import sync_portfolio_snapshot


class PortfolioSnapshotSyncTest(unittest.TestCase):
    def test_sync_failure_writes_degraded_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            result = sync_portfolio_snapshot(
                broker="unsupported",
                account_mode=AccountMode.REAL_READONLY_MOOMOO,
                host="127.0.0.1",
                port=1,
                write_ledger=True,
                runs_root=tmpdir,
            )

            snapshot = result["snapshot"]
            self.assertEqual(snapshot.status, "degraded")
            self.assertEqual(snapshot.account.account_mode, AccountMode.REAL_READONLY_MOOMOO)
            self.assertTrue(Path(result["paths"]["latest"]).exists())
            self.assertIn("real_readonly_moomoo", result["paths"]["latest"])


if __name__ == "__main__":
    unittest.main()
