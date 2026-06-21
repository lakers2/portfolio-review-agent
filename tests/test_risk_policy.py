import json
import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.models import AccountMode, AccountSnapshot, AssetClass, PortfolioSnapshot, Position
from portfolio_review_agent.portfolio_review import build_portfolio_review
from portfolio_review_agent.risk_policy import load_risk_policy, risk_policy_from_mapping


class RiskPolicyConfigTest(unittest.TestCase):
    def test_missing_policy_file_uses_defaults(self) -> None:
        policy = load_risk_policy("/tmp/portfolio-review-agent-missing-policy.json")

        self.assertEqual(policy.max_single_position_weight_warn, 0.20)
        self.assertTrue(policy.missing_thesis_warn)

    def test_policy_file_overrides_thresholds(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "risk_policy.json"
            path.write_text(
                json.dumps(
                    {
                        "risk_policy": {
                            "max_single_position_weight_warn": 0.5,
                            "missing_thesis_warn": False,
                        }
                    }
                ),
                encoding="utf-8",
            )

            policy = load_risk_policy(path)

            self.assertEqual(policy.max_single_position_weight_warn, 0.5)
            self.assertFalse(policy.missing_thesis_warn)

    def test_unknown_policy_field_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            risk_policy_from_mapping({"max_single_position_weight_warn": 0.3, "allow_live_trading": True})

    def test_custom_policy_changes_review_risk_checks(self) -> None:
        snapshot = PortfolioSnapshot(
            account=AccountSnapshot(
                snapshot_id="acct_test",
                broker="moomoo",
                account_id="12***89",
                account_mode=AccountMode.REAL_READONLY_MOOMOO,
                currency="USD",
                cash=100,
                buying_power=100,
                total_assets=1000,
                market_value=900,
                captured_at="2026-06-12T00:00:00Z",
            ),
            positions=[Position("US.NVDA", AssetClass.EQUITY, 1, 100, 300, 300)],
        )

        review = build_portfolio_review(
            snapshot,
            risk_policy=risk_policy_from_mapping(
                {
                    "max_single_position_weight_warn": 0.5,
                    "missing_thesis_warn": False,
                }
            ),
        )

        names = {check.name for check in review.risk_checks}
        self.assertNotIn("single_position_concentration", names)
        self.assertNotIn("missing_thesis", names)


if __name__ == "__main__":
    unittest.main()
