from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from portfolio_review_agent.models import normalize_symbol, now_utc


class MarketDataAdapter(Protocol):
    provider: str

    def get_quote(self, symbol: str) -> dict[str, Any]:
        ...

    def get_option_chain(self, symbol: str, expiry: str = "", option_type: str = "ALL") -> dict[str, Any]:
        ...


class UnconfiguredMarketDataAdapter:
    provider = "unconfigured"

    def get_quote(self, symbol: str) -> dict[str, Any]:
        return unavailable_payload("quote", symbol=symbol, provider=self.provider)

    def get_option_chain(self, symbol: str, expiry: str = "", option_type: str = "ALL") -> dict[str, Any]:
        payload = unavailable_payload("option_chain", symbol=symbol, provider=self.provider)
        payload["expiry"] = expiry
        payload["missing_fields"] = ["strike", "expiry", "premium", "iv", "delta", "gamma", "theta", "vega"]
        return payload


@dataclass(frozen=True)
class MoomooMarketDataConfig:
    host: str = "127.0.0.1"
    port: int = 11111
    security_firm: str = "NONE"


class MoomooMarketDataAdapter:
    provider = "moomoo"

    def __init__(self, config: MoomooMarketDataConfig = MoomooMarketDataConfig(), sdk: Any = None) -> None:
        self.config = config
        self._sdk = sdk

    def get_quote(self, symbol: str) -> dict[str, Any]:
        code = normalize_symbol(symbol)
        try:
            ctx = self._quote_context()
            try:
                ret, data = ctx.get_market_snapshot([code])
            finally:
                ctx.close()
            if ret != self._load_sdk().RET_OK:
                return unavailable_payload("quote", symbol=code, provider=self.provider, reason=str(data))
            records = dataframe_records(data)
            return {
                "status": "ok",
                "data_type": "quote",
                "provider": self.provider,
                "symbol": code,
                "quote": records[0] if records else {},
                "live_trading": "forbidden",
                "checked_at": now_utc(),
            }
        except Exception as exc:  # pragma: no cover - depends on local OpenD availability.
            return unavailable_payload("quote", symbol=code, provider=self.provider, reason=str(exc))

    def get_option_chain(self, symbol: str, expiry: str = "", option_type: str = "ALL") -> dict[str, Any]:
        code = normalize_symbol(symbol)
        option_type = normalize_option_type(option_type)
        try:
            sdk = self._load_sdk()
            ctx = self._quote_context()
            try:
                expiration_dates = self._expiration_dates(ctx, sdk, code)
                start, end = option_chain_window(expiry)
                ret, data = ctx.get_option_chain(
                    code,
                    start=start,
                    end=end,
                    option_type=getattr(sdk.OptionType, option_type),
                )
            finally:
                ctx.close()
            if ret != sdk.RET_OK:
                payload = unavailable_payload("option_chain", symbol=code, provider=self.provider, reason=str(data))
                payload["expiry"] = expiry
                payload["missing_fields"] = OPTION_CHAIN_DETAIL_FIELDS
                return payload
            contracts = [normalize_option_contract(row) for row in dataframe_records(data)]
            snapshot_ctx = self._quote_context()
            try:
                snapshot_summary = merge_market_snapshots(snapshot_ctx, sdk, contracts)
            finally:
                snapshot_ctx.close()
            return {
                "status": "ok",
                "data_type": "option_chain",
                "provider": self.provider,
                "symbol": code,
                "expiry": expiry,
                "start": start,
                "end": end,
                "option_type": option_type,
                "expiration_dates": expiration_dates,
                "contract_count": len(contracts),
                "contracts": contracts,
                "snapshot_summary": snapshot_summary,
                "missing_fields": missing_option_fields(contracts),
                "live_trading": "forbidden",
                "checked_at": now_utc(),
            }
        except Exception as exc:  # pragma: no cover - depends on local OpenD availability.
            payload = unavailable_payload("option_chain", symbol=code, provider=self.provider, reason=str(exc))
            payload["expiry"] = expiry
            payload["missing_fields"] = OPTION_CHAIN_DETAIL_FIELDS
            return payload

    def _expiration_dates(self, ctx: Any, sdk: Any, code: str) -> list[dict[str, Any]]:
        ret, data = ctx.get_option_expiration_date(code)
        if ret != sdk.RET_OK:
            return []
        return dataframe_records(data)

    def _quote_context(self) -> Any:
        sdk = self._load_sdk()
        return sdk.OpenQuoteContext(
            host=self.config.host,
            port=self.config.port,
            security_firm=getattr(sdk.SecurityFirm, self.config.security_firm),
        )

    def _load_sdk(self) -> Any:
        if self._sdk is None:
            import moomoo

            self._sdk = moomoo
        return self._sdk


OPTION_CHAIN_DETAIL_FIELDS = ["bid", "ask", "last_price", "volume", "open_interest", "iv", "delta", "gamma", "theta", "vega"]


def option_chain_window(expiry: str = "") -> tuple[str, str]:
    if expiry:
        datetime.fromisoformat(expiry)
        return expiry, expiry
    start = datetime.now(UTC).date()
    end = start + timedelta(days=29)
    return start.isoformat(), end.isoformat()


def normalize_option_type(option_type: str = "ALL") -> str:
    upper = str(option_type or "ALL").strip().upper()
    if upper in {"CALL", "PUT"}:
        return upper
    return "ALL"


def normalize_option_contract(row: dict[str, Any]) -> dict[str, Any]:
    aliases = {
        "last_price": ["last_price", "price", "cur_price"],
        "bid": ["bid", "bid1", "bid_price"],
        "ask": ["ask", "ask1", "ask_price"],
        "iv": ["iv", "implied_volatility"],
        "expiry": ["expiry", "strike_time"],
        "strike": ["strike", "strike_price"],
        "underlying": ["underlying", "stock_owner"],
    }
    normalized = dict(row)
    for target, names in aliases.items():
        normalized[target] = first_present(row, names, "")
    return normalized


def merge_market_snapshots(ctx: Any, sdk: Any, contracts: list[dict[str, Any]]) -> dict[str, Any]:
    by_code = {str(item.get("code", "")): item for item in contracts if item.get("code")}
    enriched = 0
    errors = []
    for codes in chunks(list(by_code), 200):
        ret, data = ctx.get_market_snapshot(codes)
        if ret != sdk.RET_OK:
            errors.append(str(data))
            continue
        for snapshot in dataframe_records(data):
            code = str(snapshot.get("code", ""))
            if code in by_code:
                by_code[code].update(normalize_option_contract(by_code[code] | snapshot))
                if by_code[code].get("last_price") not in ("", None, "N/A"):
                    enriched += 1
    return {"requested": len(by_code), "enriched": enriched, "errors": errors[:5]}


def chunks(items: list[str], size: int) -> list[list[str]]:
    return [items[index : index + size] for index in range(0, len(items), size)]


def missing_option_fields(contracts: list[dict[str, Any]]) -> list[str]:
    if not contracts:
        return OPTION_CHAIN_DETAIL_FIELDS
    missing = []
    for field in OPTION_CHAIN_DETAIL_FIELDS:
        if all(item.get(field) in ("", None, "N/A") for item in contracts):
            missing.append(field)
    return missing


def dataframe_records(data: Any) -> list[dict[str, Any]]:
    if hasattr(data, "to_dict"):
        return [normalize_record(item) for item in data.to_dict(orient="records")]
    if isinstance(data, list):
        return [normalize_record(item) for item in data]
    if isinstance(data, dict):
        return [normalize_record(data)]
    return []


def normalize_record(record: Any) -> dict[str, Any]:
    if isinstance(record, dict):
        return {str(key): jsonish(value) for key, value in record.items()}
    return {"value": jsonish(record)}


def jsonish(value: Any) -> Any:
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and value != value:
        return None
    return value


def first_present(record: dict[str, Any], names: list[str], default: Any) -> Any:
    for name in names:
        if name in record and record[name] not in ("N/A", None, ""):
            return record[name]
    return default


def unavailable_payload(data_type: str, symbol: str = "", provider: str = "unconfigured", reason: str = "") -> dict[str, Any]:
    return {
        "status": "data_unavailable",
        "data_type": data_type,
        "provider": provider,
        "symbol": normalize_symbol(symbol) if symbol else "",
        "reason": reason or "No market data provider is configured for this read-only portfolio review project.",
        "live_trading": "forbidden",
        "checked_at": now_utc(),
    }


def build_market_data_status(adapter: MarketDataAdapter | None = None) -> dict[str, Any]:
    active = adapter or UnconfiguredMarketDataAdapter()
    options_status = "configured" if isinstance(active, MoomooMarketDataAdapter) else "data_unavailable"
    return {
        "status": "configured" if isinstance(active, MoomooMarketDataAdapter) else "data_unavailable",
        "provider": active.provider,
        "quotes": "data_unavailable",
        "options": options_status,
        "live_trading": "forbidden",
        "reason": "Moomoo OpenD quote adapter configured." if isinstance(active, MoomooMarketDataAdapter) else "Market data adapters are optional and no provider is configured.",
        "checked_at": now_utc(),
    }
