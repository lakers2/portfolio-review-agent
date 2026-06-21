from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import PortfolioSnapshot, to_jsonable


class SQLiteStore:
    def __init__(self, path: str | Path = "runs/portfolio_review_agent.db") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS account_snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    broker TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    account_mode TEXT NOT NULL,
                    cash REAL NOT NULL,
                    buying_power REAL NOT NULL,
                    total_assets REAL NOT NULL,
                    market_value REAL NOT NULL,
                    captured_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS positions (
                    snapshot_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    asset_class TEXT NOT NULL,
                    quantity REAL NOT NULL,
                    market_value REAL NOT NULL,
                    payload_json TEXT NOT NULL,
                    PRIMARY KEY (snapshot_id, symbol)
                )
                """
            )
            conn.commit()

    def save_snapshot(self, snapshot: PortfolioSnapshot) -> None:
        payload = to_jsonable(snapshot)
        account = payload["account"]
        with closing(self._connect()) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO account_snapshots
                (snapshot_id, broker, account_id, account_mode, cash, buying_power, total_assets, market_value, captured_at, payload_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    account["snapshot_id"],
                    account["broker"],
                    account["account_id"],
                    account["account_mode"],
                    account["cash"],
                    account["buying_power"],
                    account["total_assets"],
                    account["market_value"],
                    account["captured_at"],
                    json.dumps(account, sort_keys=True),
                ),
            )
            for position in payload.get("positions", []):
                conn.execute(
                    """
                    INSERT OR REPLACE INTO positions
                    (snapshot_id, symbol, asset_class, quantity, market_value, payload_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        account["snapshot_id"],
                        position["symbol"],
                        position["asset_class"],
                        position["quantity"],
                        position["market_value"],
                        json.dumps(position, sort_keys=True),
                    ),
                )
            conn.commit()
