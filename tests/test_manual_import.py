import csv
import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.manual_import import import_manual_snapshot


class ManualImportTest(unittest.TestCase):
    def test_import_csv_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "positions.csv"
            with csv_path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=["symbol", "quantity", "average_price", "market_price"])
                writer.writeheader()
                writer.writerow({"symbol": "NVDA", "quantity": "2", "average_price": "100", "market_price": "120"})

            result = import_manual_snapshot(csv_path, runs_root=tmpdir)

            self.assertEqual(result["snapshot"].account.account_mode, "manual_snapshot")
            self.assertEqual(result["snapshot"].positions[0].symbol, "US.NVDA")
            self.assertTrue(Path(result["paths"]["latest"]).exists())


if __name__ == "__main__":
    unittest.main()

