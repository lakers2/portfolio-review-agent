import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.models import (
    AccountMode,
    AccountSnapshot,
    AssetClass,
    PortfolioSnapshot,
    Position,
    ThesisRecord,
)
from portfolio_review_agent.portfolio_review import build_portfolio_review, write_review_artifacts


def account(total_assets: float = 1000, cash: float = 100) -> AccountSnapshot:
    return AccountSnapshot(
        snapshot_id="acct_test",
        broker="moomoo",
        account_id="12***89",
        account_mode=AccountMode.REAL_READONLY_MOOMOO,
        currency="USD",
        cash=cash,
        buying_power=cash,
        total_assets=total_assets,
        market_value=total_assets - cash,
        captured_at="2026-06-12T00:00:00Z",
    )


class PortfolioReviewTest(unittest.TestCase):
    def test_concentrated_position_and_missing_thesis_warn(self) -> None:
        snapshot = PortfolioSnapshot(
            account=account(),
            positions=[
                Position(
                    symbol="US.NVDA",
                    asset_class=AssetClass.EQUITY,
                    quantity=5,
                    average_price=100,
                    market_price=120,
                    market_value=600,
                    unrealized_pnl=100,
                )
            ],
        )

        review = build_portfolio_review(snapshot)
        names = [check.name for check in review.risk_checks]

        self.assertIn("single_position_concentration", names)
        self.assertIn("missing_thesis", names)
        self.assertEqual(review.positions[0].weight, 0.6)
        self.assertIn("semiconductors_ai", review.positions[0].theme_tags)
        self.assertEqual(review.suggested_actions[0].action_type, "update_thesis")

    def test_fresh_thesis_clears_missing_thesis(self) -> None:
        snapshot = PortfolioSnapshot(
            account=account(),
            positions=[
                Position("US.NVDA", AssetClass.EQUITY, 1, 100, 100, 100),
            ],
        )
        review = build_portfolio_review(
            snapshot,
            thesis_registry={
                "US.NVDA": ThesisRecord(
                    thesis_id="thesis_US_NVDA",
                    symbol="US.NVDA",
                    last_reviewed_at="2026-06-12T00:00:00Z",
                    why_hold="AI data center growth.",
                )
            },
        )

        self.assertEqual(review.positions[0].thesis_status, "active")
        self.assertNotIn("missing_thesis", [check.name for check in review.risk_checks])

    def test_information_impact_matches_theme(self) -> None:
        snapshot = PortfolioSnapshot(
            account=account(),
            positions=[Position("US.SMH", AssetClass.ETF, 1, 100, 100, 100)],
        )
        analysis = {
            "analysis_id": "ita_test",
            "instrument_scope": {
                "primary_symbol": "US.NVDA",
                "scope_type": "single_stock_with_theme",
                "sector_tags": ["semiconductors_ai"],
                "related_symbols": ["US.NVDA", "US.SMH"],
            },
            "research_brief": {"summary": "Nvidia AI demand looks strong."},
        }

        review = build_portfolio_review(snapshot, information_analyses=[analysis])

        self.assertEqual(review.information_impacts[0].analysis_id, "ita_test")
        self.assertIn("US.SMH", review.information_impacts[0].affected_symbols)
        self.assertEqual(review.information_impacts[0].impact_direction, "supports_thesis")
        self.assertEqual(review.suggested_actions[0].action_type, "update_thesis")

    def test_contradictory_information_creates_thesis_update_action(self) -> None:
        snapshot = PortfolioSnapshot(
            account=account(),
            positions=[Position("US.NVDA", AssetClass.EQUITY, 1, 100, 100, 180)],
        )
        analysis = {
            "analysis_id": "ita_risk",
            "impact_direction": "contradicts_thesis",
            "confidence": "high",
            "instrument_scope": {"primary_symbol": "US.NVDA", "scope_type": "single_stock"},
            "research_brief": {"summary": "AI demand is slowing and margin pressure may invalidate the base case."},
        }

        review = build_portfolio_review(
            snapshot,
            thesis_registry={
                "US.NVDA": ThesisRecord(
                    thesis_id="thesis_US_NVDA",
                    symbol="US.NVDA",
                    last_reviewed_at="2026-06-12T00:00:00Z",
                    why_hold="AI data center growth.",
                )
            },
            information_analyses=[analysis],
        )

        self.assertEqual(review.information_impacts[0].impact_direction, "contradicts_thesis")
        self.assertEqual(review.information_impacts[0].confidence, "high")
        self.assertEqual(review.suggested_actions[0].action_type, "update_thesis")
        self.assertEqual(review.suggested_actions[0].priority, "high")
        self.assertIn("thesis_update_suggestions", review.suggested_actions[0].details)

    def test_option_position_adds_expiry_review(self) -> None:
        snapshot = PortfolioSnapshot(
            account=account(),
            positions=[
                Position("US.PYPL260618C50000", AssetClass.OPTION, 1, 4.25, 2.5, 250, -175),
            ],
        )

        review = build_portfolio_review(snapshot)
        names = [check.name for check in review.risk_checks]

        self.assertIn("option_position_review_required", names)
        self.assertIn("option_expiration_soon", names)
        self.assertIn("option_premium_exposure", names)
        self.assertEqual(review.positions[0].option["underlying"], "US.PYPL")
        self.assertEqual(review.positions[0].option["option_type"], "CALL")

    def test_artifacts_are_written(self) -> None:
        snapshot = PortfolioSnapshot(account=account(), positions=[])
        review = build_portfolio_review(snapshot)
        with tempfile.TemporaryDirectory() as tmpdir:
            artifacts = write_review_artifacts(review, tmpdir)
            self.assertTrue(Path(artifacts["review"]).exists())
            self.assertTrue(Path(artifacts["report"]).exists())

    def test_position_changes_compare_previous_review(self) -> None:
        previous = {
            "review_id": "prv_previous",
            "account_summary": {
                "total_assets": 1000,
                "cash": 100,
                "market_value": 900,
                "buying_power": 100,
            },
            "exposure_summary": {"cash_weight": 0.1},
            "positions": [
                {
                    "symbol": "US.NVDA",
                    "asset_class": "EQUITY",
                    "quantity": 1,
                    "market_value": 100,
                    "weight": 0.1,
                },
                {
                    "symbol": "US.AAPL",
                    "asset_class": "EQUITY",
                    "quantity": 1,
                    "market_value": 100,
                    "weight": 0.1,
                },
                {
                    "symbol": "US.PYPL260618C50000",
                    "asset_class": "OPTION",
                    "quantity": 1,
                    "market_value": 250,
                    "weight": 0.25,
                    "option": {"underlying": "US.PYPL", "dte": 6},
                },
            ],
        }
        snapshot = PortfolioSnapshot(
            account=account(total_assets=1200, cash=60),
            positions=[
                Position("US.NVDA", AssetClass.EQUITY, 2, 100, 120, 240),
                Position("US.MSFT", AssetClass.EQUITY, 1, 100, 100, 100),
                Position("US.TSLA260618P200000", AssetClass.OPTION, 1, 8, 7, 700),
            ],
        )

        review = build_portfolio_review(
            snapshot,
            previous_review=previous,
            change_reasons=[{"symbol": "NVDA", "reason": "Advisor thesis improved.", "source_refs": ["advisor_note"]}],
        )
        changes = {change.symbol: change for change in review.position_changes}

        self.assertEqual(changes["US.NVDA"].change_type, "increased")
        self.assertEqual(changes["US.NVDA"].user_reason, "Advisor thesis improved.")
        self.assertFalse(changes["US.NVDA"].needs_reason)
        self.assertEqual(changes["US.AAPL"].change_type, "removed")
        self.assertTrue(changes["US.AAPL"].needs_reason)
        self.assertEqual(changes["US.MSFT"].change_type, "added")
        self.assertEqual(review.change_summary["total_changes"], 5)
        self.assertEqual(review.review_diff["account"]["total_assets"]["delta"], 200)
        self.assertEqual(review.review_diff["account"]["cash"]["delta"], -40)
        self.assertEqual(review.review_diff["account"]["cash_weight"]["after"], 0.05)
        self.assertEqual(review.review_diff["positions"]["changes_by_type"]["added"], ["US.MSFT", "US.TSLA260618P200000"])
        self.assertIn("US.AAPL", review.review_diff["positions"]["needs_reason"])
        self.assertEqual(review.review_diff["options"]["contracts_before"], 1)
        self.assertEqual(review.review_diff["options"]["contracts_after"], 1)
        self.assertEqual(review.review_diff["options"]["added_symbols"], ["US.TSLA260618P200000"])
        self.assertEqual(review.review_diff["options"]["removed_symbols"], ["US.PYPL260618C50000"])
        self.assertEqual(review.review_diff["options"]["underlyings_after"], ["US.TSLA"])


if __name__ == "__main__":
    unittest.main()
