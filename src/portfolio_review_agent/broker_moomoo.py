from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from portfolio_review_agent.models import (
    AccountMode,
    AccountSnapshot,
    PortfolioSnapshot,
    Position,
    mask_account_id,
    new_id,
    now_utc,
    normalize_symbol,
)
from portfolio_review_agent.themes import classify_asset


@dataclass(frozen=True)
class MoomooReadOnlyConfig:
    host: str = "127.0.0.1"
    port: int = 11111
    market: str = "US"
    security_firm: str = "NONE"
    account_mode: AccountMode = AccountMode.REAL_READONLY_MOOMOO
    account_id: str = ""


class MoomooReadOnlyAdapter:
    """Read-only Moomoo adapter.

    This class intentionally has no broker order submission, modification, or trade unlock methods.
    """

    def __init__(self, config: MoomooReadOnlyConfig = MoomooReadOnlyConfig()) -> None:
        self.config = config
        self._sdk = None

    def get_portfolio_snapshot(self) -> PortfolioSnapshot:
        sdk = self._load_sdk()
        account = self._selected_account(sdk)
        account_id = str(account.get("acc_id") or self.config.account_id)
        captured_at = now_utc()
        ctx = self._trade_context(sdk)
        try:
            env = self._trade_env(sdk)
            ret, funds = ctx.accinfo_query(
                trd_env=env,
                acc_id=int(account_id),
                currency=sdk.Currency.USD,
            )
            if ret != sdk.RET_OK:
                raise RuntimeError(f"accinfo_query failed: {funds}")
            ret, positions = ctx.position_list_query(
                code="",
                position_market=sdk.TrdMarket.US,
                trd_env=env,
                acc_id=int(account_id),
                currency=sdk.Currency.USD,
                show_option_strategy_view=True,
            )
            if ret != sdk.RET_OK:
                raise RuntimeError(f"position_list_query failed: {positions}")
        finally:
            ctx.close()
        fund_record = first_record(funds)
        account_snapshot = AccountSnapshot(
            snapshot_id=f"acct_{captured_at}",
            broker="moomoo",
            account_id=mask_account_id(account_id),
            account_mode=self.config.account_mode,
            currency="USD",
            cash=floatish(first_present(fund_record, ["cash", "cash_power", "available_funds"], 0.0)),
            buying_power=floatish(first_present(fund_record, ["power", "max_power_short", "buying_power"], 0.0)),
            total_assets=floatish(first_present(fund_record, ["total_assets", "net_cash_power", "nav"], 0.0)),
            market_value=floatish(first_present(fund_record, ["market_val", "securities_assets"], 0.0)),
            captured_at=captured_at,
            raw=sanitize_record(fund_record),
        )
        return PortfolioSnapshot(
            account=account_snapshot,
            positions=[
                map_position(row, captured_at)
                for row in dataframe_records(positions)
                if abs(floatish(first_present(row, ["qty", "can_sell_qty"], 0.0))) > 0
            ],
            open_orders=[],
            recent_fills=[],
            status="ok",
        )

    def _selected_account(self, sdk: Any) -> dict[str, Any]:
        if self.config.account_id:
            return {"acc_id": self.config.account_id}
        accounts = self._raw_accounts()
        if self.config.account_mode == AccountMode.PAPER_MOOMOO:
            for account in accounts:
                if "SIMULATE" in str(account.get("trd_env")) and "US" in str(account.get("trdmarket_auth")):
                    return account
            raise RuntimeError("No US paper account found.")
        for account in accounts:
            env_text = str(account.get("trd_env", "")).upper()
            auth = str(account.get("trdmarket_auth", "")).upper()
            if "SIMULATE" not in env_text and "US" in auth:
                return account
        raise RuntimeError("No US real account found for read-only review.")

    def list_accounts(self) -> list[dict[str, Any]]:
        return [sanitize_record(row) for row in self._raw_accounts()]

    def _raw_accounts(self) -> list[dict[str, Any]]:
        sdk = self._load_sdk()
        ctx = self._trade_context(sdk)
        try:
            ret, data = ctx.get_acc_list()
            if ret != sdk.RET_OK:
                raise RuntimeError(f"get_acc_list failed: {data}")
            return dataframe_records(data)
        finally:
            ctx.close()

    def _trade_env(self, sdk: Any) -> Any:
        if self.config.account_mode == AccountMode.PAPER_MOOMOO:
            return getattr(sdk.TrdEnv, "SIMULATE")
        return getattr(sdk.TrdEnv, "REAL")

    def _trade_context(self, sdk: Any) -> Any:
        return sdk.OpenSecTradeContext(
            filter_trdmarket=getattr(sdk.TrdMarket, self.config.market),
            host=self.config.host,
            port=self.config.port,
            security_firm=getattr(sdk.SecurityFirm, self.config.security_firm),
        )

    def _load_sdk(self) -> Any:
        if self._sdk is None:
            import moomoo

            self._sdk = moomoo
        return self._sdk


def no_data_snapshot(account_mode: AccountMode, error: str, broker: str = "moomoo") -> PortfolioSnapshot:
    captured_at = now_utc()
    return PortfolioSnapshot(
        account=AccountSnapshot(
            snapshot_id=f"acct_no_data_{new_id('sync')}",
            broker=broker,
            account_id="***",
            account_mode=account_mode,
            currency="USD",
            cash=0.0,
            buying_power=0.0,
            total_assets=0.0,
            market_value=0.0,
            captured_at=captured_at,
            raw={},
        ),
        positions=[],
        status="degraded",
        error=error,
    )


def dataframe_records(data: Any) -> list[dict[str, Any]]:
    if hasattr(data, "to_dict"):
        return data.to_dict(orient="records")
    if isinstance(data, list):
        return [normalize_record(item) for item in data]
    if isinstance(data, dict):
        return [normalize_record(data)]
    return []


def first_record(data: Any) -> dict[str, Any]:
    records = dataframe_records(data)
    return records[0] if records else {}


def normalize_record(record: Any) -> dict[str, Any]:
    if isinstance(record, dict):
        return {str(key): value for key, value in record.items()}
    return {"value": record}


def sanitize_record(record: dict[str, Any]) -> dict[str, Any]:
    sensitive = {"acc_id", "card_num", "uni_card_num"}
    return {
        key: mask_account_id(str(value)) if key in sensitive else jsonish(value)
        for key, value in record.items()
    }


def jsonish(value: Any) -> Any:
    if hasattr(value, "item"):
        return value.item()
    return value


def first_present(record: dict[str, Any], names: list[str], default: Any) -> Any:
    for name in names:
        if name in record and record[name] not in ("N/A", None, ""):
            return record[name]
    return default


def floatish(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def map_position(record: dict[str, Any], captured_at: str) -> Position:
    code = normalize_symbol(str(first_present(record, ["code", "stock_code"], "UNKNOWN")))
    qty = floatish(first_present(record, ["qty", "can_sell_qty"], 0.0))
    average_price = floatish(first_present(record, ["cost_price", "average_price"], 0.0))
    market_price = floatish(first_present(record, ["nominal_price", "market_price"], average_price))
    return Position(
        symbol=code,
        asset_class=classify_asset(code, str(record.get("sec_type", ""))),
        quantity=qty,
        average_price=average_price,
        market_price=market_price,
        market_value=floatish(first_present(record, ["market_val", "market_value"], qty * market_price)),
        unrealized_pnl=floatish(first_present(record, ["pl_val", "unrealized_pnl"], 0.0)),
        captured_at=captured_at,
        raw=sanitize_record(record),
    )
