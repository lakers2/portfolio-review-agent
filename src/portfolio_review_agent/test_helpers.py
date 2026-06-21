from __future__ import annotations

from typing import Any

from portfolio_review_agent.models import AccountMode, AccountSnapshot, AssetClass, PortfolioSnapshot, Position


def snapshot_from_payload(payload: dict[str, Any]) -> PortfolioSnapshot:
    account = payload.get("account", {})
    return PortfolioSnapshot(
        account=AccountSnapshot(
            snapshot_id=str(account.get("snapshot_id", "acct_test")),
            broker=str(account.get("broker", "manual")),
            account_id=str(account.get("account_id", "***")),
            account_mode=AccountMode(str(account.get("account_mode", AccountMode.MANUAL_SNAPSHOT.value))),
            currency=str(account.get("currency", "USD")),
            cash=float(account.get("cash", 0.0)),
            buying_power=float(account.get("buying_power", 0.0)),
            total_assets=float(account.get("total_assets", 0.0)),
            market_value=float(account.get("market_value", 0.0)),
            captured_at=str(account.get("captured_at", "")),
            raw=account.get("raw", {}),
        ),
        positions=[
            Position(
                symbol=str(item.get("symbol", "UNKNOWN")),
                asset_class=AssetClass(str(item.get("asset_class", AssetClass.UNKNOWN.value))),
                quantity=float(item.get("quantity", 0.0)),
                average_price=float(item.get("average_price", 0.0)),
                market_price=float(item.get("market_price", 0.0)),
                market_value=float(item.get("market_value", 0.0)),
                unrealized_pnl=float(item.get("unrealized_pnl", 0.0)),
                position_side=str(item.get("position_side", "LONG")),
                captured_at=str(item.get("captured_at", "")),
                raw=item.get("raw", {}),
            )
            for item in payload.get("positions", [])
        ],
        open_orders=payload.get("open_orders", []),
        recent_fills=payload.get("recent_fills", []),
        status=str(payload.get("status", "ok")),
        error=str(payload.get("error", "")),
    )

