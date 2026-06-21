import unittest

from portfolio_review_agent.market_data import UnconfiguredMarketDataAdapter, build_market_data_status


class MarketDataTest(unittest.TestCase):
    def test_unconfigured_adapter_degrades_without_blocking(self) -> None:
        adapter = UnconfiguredMarketDataAdapter()

        quote = adapter.get_quote("NVDA")
        option_chain = adapter.get_option_chain("NVDA", expiry="2026-09-18")
        status = build_market_data_status(adapter)

        self.assertEqual(quote["status"], "data_unavailable")
        self.assertEqual(quote["symbol"], "US.NVDA")
        self.assertEqual(option_chain["status"], "data_unavailable")
        self.assertIn("iv", option_chain["missing_fields"])
        self.assertEqual(status["provider"], "unconfigured")
        self.assertEqual(status["live_trading"], "forbidden")


if __name__ == "__main__":
    unittest.main()
