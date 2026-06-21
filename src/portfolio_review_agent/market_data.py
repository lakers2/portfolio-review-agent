from __future__ import annotations

from typing import Any, Protocol

from portfolio_review_agent.models import normalize_symbol, now_utc


class MarketDataAdapter(Protocol):
    provider: str

    def get_quote(self, symbol: str) -> dict[str, Any]:
        ...

    def get_option_chain(self, symbol: str, expiry: str = "") -> dict[str, Any]:
        ...


class UnconfiguredMarketDataAdapter:
    provider = "unconfigured"

    def get_quote(self, symbol: str) -> dict[str, Any]:
        return unavailable_payload("quote", symbol=symbol, provider=self.provider)

    def get_option_chain(self, symbol: str, expiry: str = "") -> dict[str, Any]:
        payload = unavailable_payload("option_chain", symbol=symbol, provider=self.provider)
        payload["expiry"] = expiry
        payload["missing_fields"] = ["strike", "expiry", "premium", "iv", "delta", "gamma", "theta", "vega"]
        return payload


def unavailable_payload(data_type: str, symbol: str = "", provider: str = "unconfigured") -> dict[str, Any]:
    return {
        "status": "data_unavailable",
        "data_type": data_type,
        "provider": provider,
        "symbol": normalize_symbol(symbol) if symbol else "",
        "reason": "No market data provider is configured for this read-only portfolio review project.",
        "live_trading": "forbidden",
        "checked_at": now_utc(),
    }


def build_market_data_status(adapter: MarketDataAdapter | None = None) -> dict[str, Any]:
    active = adapter or UnconfiguredMarketDataAdapter()
    return {
        "status": "data_unavailable",
        "provider": active.provider,
        "quotes": "data_unavailable",
        "options": "data_unavailable",
        "live_trading": "forbidden",
        "reason": "Market data adapters are optional and no provider is configured.",
        "checked_at": now_utc(),
    }
