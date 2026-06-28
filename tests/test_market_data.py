import unittest

from portfolio_review_agent.market_data import MoomooMarketDataAdapter, UnconfiguredMarketDataAdapter, build_market_data_status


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

    def test_moomoo_adapter_normalizes_option_chain(self) -> None:
        adapter = MoomooMarketDataAdapter(sdk=FakeMoomooSdk())

        option_chain = adapter.get_option_chain("NVDA", expiry="2026-09-18", option_type="CALL")

        self.assertEqual(option_chain["status"], "ok")
        self.assertEqual(option_chain["provider"], "moomoo")
        self.assertEqual(option_chain["symbol"], "US.NVDA")
        self.assertEqual(option_chain["option_type"], "CALL")
        self.assertEqual(option_chain["contract_count"], 1)
        self.assertEqual(option_chain["contracts"][0]["code"], "US.NVDA260918C150000")
        self.assertEqual(option_chain["contracts"][0]["expiry"], "2026-09-18")
        self.assertEqual(option_chain["contracts"][0]["strike"], 150.0)
        self.assertEqual(option_chain["contracts"][0]["last_price"], 12.31)
        self.assertEqual(option_chain["contracts"][0]["bid"], 12.2)
        self.assertEqual(option_chain["contracts"][0]["ask"], 12.4)
        self.assertEqual(option_chain["contracts"][0]["volume"], 100)
        self.assertEqual(option_chain["contracts"][0]["iv"], 0.42)
        self.assertEqual(option_chain["expiration_dates"][0]["strike_time"], "2026-09-18")


class FakeSecurityFirm:
    NONE = "NONE"


class FakeOptionType:
    ALL = "ALL"
    CALL = "CALL"
    PUT = "PUT"


class FakeMoomooSdk:
    RET_OK = "OK"
    SecurityFirm = FakeSecurityFirm
    OptionType = FakeOptionType

    def OpenQuoteContext(self, **kwargs):
        return FakeQuoteContext()


class FakeQuoteContext:
    def close(self) -> None:
        pass

    def get_market_snapshot(self, code_list):
        return "OK", [
            {
                "code": code,
                "last_price": 12.31,
                "bid_price": 12.2,
                "ask_price": 12.4,
                "volume": 100,
                "open_interest": 200,
            }
            for code in code_list
        ]

    def get_option_expiration_date(self, code):
        return "OK", [{"strike_time": "2026-09-18", "option_expiry_date_distance": 82, "expiration_cycle": "monthly"}]

    def get_option_chain(self, code, start=None, end=None, option_type="ALL"):
        return "OK", [
            {
                "code": "US.NVDA260918C150000",
                "option_type": option_type,
                "stock_owner": code,
                "strike_time": start,
                "strike_price": 150.0,
                "price": 12.3,
                "bid1": 12.2,
                "ask1": 12.4,
                "volume": 100,
                "open_interest": 200,
                "implied_volatility": 0.42,
                "delta": 0.55,
                "gamma": 0.03,
                "theta": -0.08,
                "vega": 0.21,
            }
        ]


if __name__ == "__main__":
    unittest.main()
