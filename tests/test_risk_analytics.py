import unittest

from portfolio_review_agent.risk_analytics import build_risk_analytics_from_review


class RiskAnalyticsTest(unittest.TestCase):
    def test_risk_analytics_calculates_concentration_and_overlap(self) -> None:
        review = {
            "review_id": "prv_test",
            "created_at": "2026-06-12T00:00:00Z",
            "positions": [
                {"symbol": "US.NVDA", "asset_class": "EQUITY", "weight": 0.25},
                {"symbol": "US.QQQ", "asset_class": "ETF", "weight": 0.20},
                {"symbol": "US.SPY", "asset_class": "ETF", "weight": 0.20},
                {"symbol": "US.SMH", "asset_class": "ETF", "weight": 0.10},
                {
                    "symbol": "US.NVDA260618P100000",
                    "asset_class": "OPTION",
                    "weight": 0.03,
                    "option": {"underlying": "US.NVDA", "dte": 10},
                },
            ],
        }

        analytics = build_risk_analytics_from_review(review)

        self.assertEqual(analytics["top_positions"][0]["symbol"], "US.NVDA")
        self.assertEqual(analytics["top_3_weight"], 0.65)
        self.assertEqual(analytics["qqq_proxy_weight"], 0.549)
        self.assertEqual(analytics["option_expiration_buckets"]["0_14_days"], 1)
        self.assertGreater(analytics["etf_overlap"]["mega_cap_ai_cloud"], 0)
        self.assertEqual(analytics["etf_exposure"]["proxy_weights"]["qqq_proxy_direct"], 0.25)
        self.assertEqual(analytics["etf_exposure"]["proxy_weights"]["qqq_proxy_etf_implied"], 0.299)
        self.assertEqual(analytics["etf_exposure"]["proxy_weights"]["spy_proxy_total"], 0.53)
        self.assertIn("semiconductors_ai", analytics["etf_exposure"]["combined_theme_weights"])
        duplicate_symbols = {
            (item["etf_symbol"], item["holding_symbol"])
            for item in analytics["etf_exposure"]["duplicate_details"]
        }
        self.assertIn(("US.QQQ", "US.NVDA"), duplicate_symbols)
        self.assertIn(("US.SMH", "US.NVDA"), duplicate_symbols)
        self.assertTrue(analytics["risk_notes"])


if __name__ == "__main__":
    unittest.main()
