from __future__ import annotations

import csv
import json
from pathlib import Path

from portfolio_review_agent.models import (
    AccountMode,
    AccountSnapshot,
    AssetClass,
    PortfolioSnapshot,
    Position,
    mask_account_id,
    new_id,
    now_utc,
    normalize_symbol,
)
from portfolio_review_agent.snapshot_sync import write_snapshot
from portfolio_review_agent.themes import classify_asset


def import_manual_snapshot(input_path: str | Path, write_ledger: bool = True, runs_root: str | Path = "runs") -> dict:
    path = Path(input_path)
    if path.suffix.lower() == ".json":
        snapshot = snapshot_from_json(path)
    elif path.suffix.lower() == ".csv":
        snapshot = snapshot_from_csv(path)
    else:
        raise ValueError("manual snapshot input must be .json or .csv")
    paths = write_snapshot(snapshot, runs_root) if write_ledger else {}
    return {"snapshot": snapshot, "paths": paths}


def snapshot_from_json(path: Path) -> PortfolioSnapshot:
    payload = json.loads(path.read_text(encoding="utf-8"))
    account = payload.get("account", {})
    captured_at = str(account.get("captured_at") or now_utc())
    return PortfolioSnapshot(
        account=AccountSnapshot(
            snapshot_id=str(account.get("snapshot_id") or new_id("acct_manual")),
            broker=str(account.get("broker", "manual")),
            account_id=mask_account_id(str(account.get("account_id", "manual"))),
            account_mode=AccountMode.MANUAL_SNAPSHOT,
            currency=str(account.get("currency", "USD")),
            cash=float(account.get("cash", 0.0)),
            buying_power=float(account.get("buying_power", account.get("cash", 0.0))),
            total_assets=float(account.get("total_assets", 0.0)),
            market_value=float(account.get("market_value", 0.0)),
            captured_at=captured_at,
            raw={},
        ),
        positions=[position_from_mapping(item, captured_at) for item in payload.get("positions", [])],
        status="ok",
    )


def snapshot_from_csv(path: Path) -> PortfolioSnapshot:
    captured_at = now_utc()
    positions = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            positions.append(position_from_mapping(row, captured_at))
    market_value = sum(position.market_value for position in positions)
    return PortfolioSnapshot(
        account=AccountSnapshot(
            snapshot_id=new_id("acct_manual"),
            broker="manual",
            account_id="***",
            account_mode=AccountMode.MANUAL_SNAPSHOT,
            currency="USD",
            cash=0.0,
            buying_power=0.0,
            total_assets=market_value,
            market_value=market_value,
            captured_at=captured_at,
        ),
        positions=positions,
        status="ok",
    )


def position_from_mapping(row: dict, captured_at: str) -> Position:
    symbol = normalize_symbol(str(row.get("symbol") or row.get("code") or "UNKNOWN"))
    quantity = float(row.get("quantity") or row.get("qty") or 0.0)
    average_price = float(row.get("average_price") or row.get("average_cost") or row.get("cost_price") or 0.0)
    market_price = float(row.get("market_price") or row.get("nominal_price") or average_price)
    market_value = float(row.get("market_value") or row.get("market_val") or quantity * market_price)
    return Position(
        symbol=symbol,
        asset_class=AssetClass(str(row.get("asset_class"))) if row.get("asset_class") else classify_asset(symbol),
        quantity=quantity,
        average_price=average_price,
        market_price=market_price,
        market_value=market_value,
        unrealized_pnl=float(row.get("unrealized_pnl") or row.get("pl_val") or 0.0),
        position_side=str(row.get("position_side", "LONG")),
        captured_at=captured_at,
        raw={},
    )

