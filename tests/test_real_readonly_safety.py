from pathlib import Path
import unittest

from portfolio_review_agent.api_server import PortfolioReviewApi


class RealReadOnlySafetyTest(unittest.TestCase):
    def test_source_does_not_contain_order_methods_or_unlock(self) -> None:
        root = Path(__file__).resolve().parents[1]
        text = "\n".join(path.read_text(encoding="utf-8") for path in list((root / "src").rglob("*.py")) + list((root / "scripts").rglob("*.py")))

        self.assertNotIn("unlock_trade(", text)
        self.assertNotIn("TrdEnv.REAL", text)
        self.assertNotIn("place_order", text)
        self.assertNotIn("modify_order", text)
        self.assertNotIn("cancel_order", text)
        self.assertNotIn("MoomooPaperExecutionService", text)

    def test_api_does_not_expose_execution_routes(self) -> None:
        api = PortfolioReviewApi()

        forbidden_paths = [
            "/v1/portfolio-review/orders",
            "/v1/portfolio-review/trade",
            "/v1/portfolio-review/execution",
            "/v1/portfolio-review/paper-orders",
        ]

        for path in forbidden_paths:
            get_status, _ = api.get(path)
            post_status, _ = api.post(path, {})
            self.assertEqual(get_status, 404)
            self.assertEqual(post_status, 404)


if __name__ == "__main__":
    unittest.main()
