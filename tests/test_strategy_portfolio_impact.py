import unittest

from portfolio_review_agent.strategy_portfolio_impact import build_strategy_portfolio_impact


class StrategyPortfolioImpactTest(unittest.TestCase):
    def test_strategy_impact_matches_position_and_risk(self) -> None:
        review = {
            "review_id": "prv_test",
            "created_at": "2026-06-12T00:00:00Z",
            "positions": [
                {
                    "symbol": "US.NVDA",
                    "asset_class": "EQUITY",
                    "quantity": 10,
                    "market_value": 25000,
                    "weight": 0.25,
                    "risk_flags": ["single_position_above_soft_limit"],
                    "theme_tags": ["semiconductors_ai"],
                }
            ],
            "risk_checks": [
                {
                    "name": "single_position_concentration",
                    "status": "WARN",
                    "severity": "medium",
                    "affected_symbol": "US.NVDA",
                    "reason": "Position is concentrated.",
                }
            ],
            "exposure_summary": {"theme_weights": {"semiconductors_ai": 0.42}},
        }
        idea = {"symbol": "NVDA", "strategy_type": "protective_put"}

        impact = build_strategy_portfolio_impact(idea, review)

        self.assertTrue(impact["position_found"])
        self.assertEqual(impact["position"]["weight"], 0.25)
        self.assertEqual(impact["sizing_context"], "concentrated_position")
        self.assertEqual(impact["projected_effect"], "define_downside_for_existing_exposure")
        self.assertEqual(impact["simulation"]["target_weight"], 0.25)
        self.assertFalse(impact["simulation"]["passes"])
        self.assertIn("single_position_concentration", {item["name"] for item in impact["simulation"]["breaches"]})
        self.assertEqual(impact["risk_checks"][0]["name"], "single_position_concentration")
        self.assertIn("Options strategy requires", impact["notes"][-1])
        self.assertEqual(impact["live_trading"], "forbidden")

    def test_strategy_impact_notes_missing_exposure_for_cover(self) -> None:
        impact = build_strategy_portfolio_impact(
            {"symbol": "NVDA", "strategy_type": "covered_call"},
            {"positions": [], "risk_checks": [], "exposure_summary": {}},
        )

        self.assertFalse(impact["position_found"])
        self.assertEqual(impact["projected_effect"], "requires_existing_shares")
        self.assertIn("not currently visible", impact["notes"][0])

    def test_strategy_simulation_uses_target_weight(self) -> None:
        review = {
            "positions": [
                {
                    "symbol": "US.NVDA",
                    "asset_class": "EQUITY",
                    "weight": 0.12,
                    "theme_tags": ["semiconductors_ai"],
                },
                {"symbol": "US.QQQ", "asset_class": "ETF", "weight": 0.30, "theme_tags": ["mega_cap_ai_cloud"]},
            ],
            "risk_checks": [],
            "exposure_summary": {"theme_weights": {"semiconductors_ai": 0.40}},
        }

        impact = build_strategy_portfolio_impact(
            {"symbol": "NVDA", "strategy_type": "buy_stock", "target_weight": 0.22},
            review,
        )

        simulation = impact["simulation"]
        self.assertEqual(simulation["target_source"], "user")
        self.assertEqual(simulation["delta_weight"], 0.1)
        self.assertEqual(simulation["simulated_theme_weights"]["semiconductors_ai"], 0.5)
        self.assertEqual(simulation["simulated_qqq_proxy_weight"], 0.52)
        self.assertIn("theme_concentration", {item["name"] for item in simulation["breaches"]})
        self.assertIn("qqq_proxy_exposure", {item["name"] for item in simulation["breaches"]})


if __name__ == "__main__":
    unittest.main()
