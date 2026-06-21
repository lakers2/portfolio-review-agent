from __future__ import annotations

from pathlib import Path

from portfolio_review_agent.broker_moomoo import MoomooReadOnlyAdapter, MoomooReadOnlyConfig, no_data_snapshot
from portfolio_review_agent.json_store import JsonStore
from portfolio_review_agent.models import AccountMode, PortfolioSnapshot
from portfolio_review_agent.sqlite_store import SQLiteStore


def sync_portfolio_snapshot(
    broker: str = "moomoo",
    account_mode: AccountMode = AccountMode.REAL_READONLY_MOOMOO,
    host: str = "127.0.0.1",
    port: int = 11111,
    security_firm: str = "NONE",
    account_id: str = "",
    write_ledger: bool = False,
    runs_root: str | Path = "runs",
) -> dict:
    if broker != "moomoo":
        snapshot = no_data_snapshot(account_mode, f"Unsupported broker: {broker}", broker=broker)
    else:
        try:
            snapshot = MoomooReadOnlyAdapter(
                MoomooReadOnlyConfig(
                    host=host,
                    port=port,
                    security_firm=security_firm,
                    account_mode=account_mode,
                    account_id=account_id,
                )
            ).get_portfolio_snapshot()
        except Exception as exc:
            snapshot = no_data_snapshot(account_mode, str(exc), broker=broker)

    paths = write_snapshot(snapshot, runs_root) if write_ledger else {}
    return {"snapshot": snapshot, "paths": paths}


def write_snapshot(snapshot: PortfolioSnapshot, runs_root: str | Path = "runs") -> dict[str, str]:
    store = JsonStore(runs_root)
    account_mode = snapshot.account.account_mode.value
    paths = {
        "latest": str(store.write_json(f"ledger/moomoo/{account_mode}/portfolio_snapshot.json", snapshot)),
        "snapshot": str(store.write_json(f"ledger/portfolio_snapshots/{snapshot.account.snapshot_id}.json", snapshot)),
    }
    SQLiteStore(Path(runs_root) / "portfolio_review_agent.db").save_snapshot(snapshot)
    return paths

