import unittest

from portfolio_review_agent.models import (
    AccountMode,
    AccountSnapshot,
    PortfolioSnapshot,
    RiskPolicy,
    mask_account_id,
    to_jsonable,
)
from portfolio_review_agent.portfolio_review import build_portfolio_review


class PortfolioReviewModelsTest(unittest.TestCase):
    def test_empty_review_serializes_and_forbids_live_trading(self) -> None:
        snapshot = PortfolioSnapshot(
            account=AccountSnapshot(
                snapshot_id="acct_test",
                broker="moomoo",
                account_id=mask_account_id("123456789"),
                account_mode=AccountMode.REAL_READONLY_MOOMOO,
                currency="USD",
                cash=100,
                buying_power=100,
                total_assets=100,
                market_value=0,
                captured_at="2026-06-12T00:00:00Z",
            ),
            positions=[],
        )

        review = build_portfolio_review(snapshot)
        payload = to_jsonable(review)

        self.assertEqual(payload["live_trading"], "forbidden")
        self.assertEqual(payload["account_mode"], "real_readonly_moomoo")
        self.assertEqual(payload["positions"], [])
        self.assertIn("review_diff", payload)
        self.assertNotIn("123456789", str(payload))

    def test_default_risk_policy_loads(self) -> None:
        policy = RiskPolicy()
        self.assertEqual(policy.max_single_position_weight_warn, 0.20)
        self.assertEqual(policy.option_expiration_days_warn, 14)


if __name__ == "__main__":
    unittest.main()
