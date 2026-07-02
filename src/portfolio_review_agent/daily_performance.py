from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


def build_daily_performance(runs_root: str | Path = "runs", timezone: str = "Asia/Shanghai") -> dict[str, Any]:
    snapshots = load_daily_snapshots(Path(runs_root) / "ledger" / "portfolio_snapshots", timezone)
    days = []
    previous: dict[str, Any] | None = None
    for snapshot in snapshots:
        day = daily_row(snapshot, previous, timezone)
        days.append(day)
        previous = snapshot
    return {
        "timezone": timezone,
        "market_timezone": "America/New_York",
        "day_count": len(days),
        "summary": performance_summary(days),
        "chart_points": [
            {
                "date": day["date"],
                "captured_at": day["captured_at"],
                "snapshot_timing": day["snapshot_timing"],
                "is_baseline": day["is_baseline"],
                "total_assets": day["total_assets"],
                "total_delta": day["total_delta"],
                "total_delta_pct": day["total_delta_pct"],
            }
            for day in days
        ],
        "days": days,
    }


def load_daily_snapshots(root: Path, timezone: str) -> list[dict[str, Any]]:
    if not root.exists():
        return []
    by_day: dict[str, dict[str, Any]] = {}
    for path in root.glob("*.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        account = payload.get("account") or {}
        if not is_usable_snapshot(payload, account):
            continue
        captured_at = str(account.get("captured_at") or payload.get("captured_at") or "")
        date_key = market_date_key(captured_at)
        payload = dict(payload)
        payload["_market_date"] = date_key
        payload["_snapshot_timing"] = market_snapshot_timing(captured_at)
        current = by_day.get(date_key)
        if not current or str((current.get("account") or {}).get("captured_at", "")) < captured_at:
            by_day[date_key] = payload
    rows = list(by_day.values())
    rows.sort(key=lambda item: (str(item.get("_market_date", "")), str((item.get("account") or {}).get("captured_at", ""))))
    return rows


def daily_row(snapshot: dict[str, Any], previous: dict[str, Any] | None, timezone: str) -> dict[str, Any]:
    account = snapshot.get("account") or {}
    prev_account = (previous or {}).get("account") or {}
    current_positions = aggregate_positions(snapshot.get("positions") or [])
    previous_positions = aggregate_positions((previous or {}).get("positions") or [])
    total_assets = number(account.get("total_assets"))
    previous_total_assets = number(prev_account.get("total_assets")) if previous else 0.0
    total_delta = total_assets - previous_total_assets if previous else 0.0
    total_delta_pct = safe_ratio(total_delta, previous_total_assets)
    cash = number(account.get("cash"))
    previous_cash = number(prev_account.get("cash")) if previous else 0.0
    market_value = number(account.get("market_value"))
    previous_market_value = number(prev_account.get("market_value")) if previous else 0.0
    contributions = position_contributions(current_positions, previous_positions, total_delta) if previous else []
    cash_delta = cash - previous_cash if previous else 0.0
    market_value_delta = market_value - previous_market_value if previous else 0.0
    position_delta_sum = sum(item["market_value_delta"] for item in contributions)
    pnl_contribution_sum = sum(item["pnl_contribution"] for item in contributions)
    trade_activity_sum = sum(item["trade_notional_delta"] for item in contributions)
    other_delta = total_delta - cash_delta - pnl_contribution_sum if previous else 0.0
    top_contributors = sorted(
        [item for item in contributions if item["pnl_contribution"] > 0],
        key=lambda row: row["pnl_contribution"],
        reverse=True,
    )
    top_detractors = sorted(
        [item for item in contributions if item["pnl_contribution"] < 0],
        key=lambda row: row["pnl_contribution"],
    )
    trade_activity = sorted(
        [item for item in contributions if abs(item["trade_notional_delta"]) > 1e-9 or item["reason"] in {"new_position", "closed_position"}],
        key=lambda row: abs(row["trade_notional_delta"]),
        reverse=True,
    )
    is_baseline = previous is None
    day = {
        "date": snapshot.get("_market_date") or local_date_key(str(account.get("captured_at", "")), timezone),
        "captured_at": account.get("captured_at", ""),
        "snapshot_timing": snapshot.get("_snapshot_timing", ""),
        "is_baseline": is_baseline,
        "snapshot_id": account.get("snapshot_id", ""),
        "total_assets": round(total_assets, 4),
        "previous_total_assets": round(previous_total_assets, 4),
        "total_delta": round(total_delta, 4),
        "total_delta_pct": round(total_delta_pct, 6),
        "cash": round(cash, 4),
        "cash_delta": round(cash_delta, 4),
        "market_value": round(market_value, 4),
        "market_value_delta": round(market_value_delta, 4),
        "other_delta": round(other_delta, 4),
        "position_count": len(current_positions),
        "position_delta_sum": round(position_delta_sum, 4),
        "pnl_contribution_sum": round(pnl_contribution_sum, 4),
        "trade_activity_sum": round(trade_activity_sum, 4),
        "top_contributors": top_contributors[:5],
        "top_detractors": top_detractors[:5],
        "trade_activity": trade_activity[:8],
        "position_contributions": contributions[:12],
        "reconciliation": {
            "account_delta": round(total_delta, 4),
            "pnl_contribution": round(pnl_contribution_sum, 4),
            "cash_delta": round(cash_delta, 4),
            "unexplained_delta": round(other_delta, 4),
        },
    }
    day["review_note"] = review_note(total_delta, cash_delta, contributions)
    day["ai_summary"] = daily_ai_summary(day)
    return day


def aggregate_positions(positions: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    for position in positions:
        symbol = str(position.get("symbol") or "").strip()
        if not symbol:
            continue
        row = rows.setdefault(
            symbol,
            {
                "symbol": symbol,
                "asset_class": position.get("asset_class", ""),
                "quantity": 0.0,
                "market_value": 0.0,
                "market_price": 0.0,
                "today_pl": 0.0,
            },
        )
        quantity = number(position.get("quantity"))
        market_value = number(position.get("market_value"))
        row["quantity"] += quantity
        row["market_value"] += market_value
        if quantity:
            row["market_price"] = number(position.get("market_price"))
        row["today_pl"] += number((position.get("raw") or {}).get("today_pl_val"))
    return rows


def position_contributions(
    current_positions: dict[str, dict[str, Any]],
    previous_positions: dict[str, dict[str, Any]],
    total_delta: float,
) -> list[dict[str, Any]]:
    rows = []
    for symbol in sorted(set(current_positions) | set(previous_positions)):
        current = current_positions.get(symbol, {})
        previous = previous_positions.get(symbol, {})
        current_value = number(current.get("market_value"))
        previous_value = number(previous.get("market_value"))
        value_delta = current_value - previous_value
        current_qty = number(current.get("quantity"))
        previous_qty = number(previous.get("quantity"))
        current_price = number(current.get("market_price"))
        previous_price = number(previous.get("market_price"))
        price_contribution = infer_price_contribution(previous_qty, previous_price, previous_value, current_price)
        broker_today_pl = number(current.get("today_pl"))
        pnl_contribution = broker_today_pl if abs(broker_today_pl) > 1e-9 else price_contribution
        trade_notional_delta = value_delta - price_contribution
        rows.append(
            {
                "symbol": symbol,
                "asset_class": current.get("asset_class") or previous.get("asset_class") or "",
                "market_value": round(current_value, 4),
                "previous_market_value": round(previous_value, 4),
                "market_value_delta": round(value_delta, 4),
                "contribution_pct_of_assets": round(safe_ratio(pnl_contribution, abs(total_delta)) if total_delta else 0.0, 6),
                "quantity": round(current_qty, 6),
                "previous_quantity": round(previous_qty, 6),
                "quantity_delta": round(current_qty - previous_qty, 6),
                "market_price": round(current_price, 6),
                "previous_market_price": round(previous_price, 6),
                "price_delta": round(current_price - previous_price, 6) if previous and current else 0.0,
                "price_contribution": round(price_contribution, 4),
                "pnl_contribution": round(pnl_contribution, 4),
                "trade_notional_delta": round(trade_notional_delta, 4),
                "quantity_contribution": round(trade_notional_delta, 4),
                "broker_today_pl": round(broker_today_pl, 4),
                "reason": contribution_reason(previous, current, current_qty - previous_qty, current_price - previous_price),
            }
        )
    rows.sort(key=lambda item: max(abs(item["pnl_contribution"]), abs(item["trade_notional_delta"])), reverse=True)
    return rows


def infer_price_contribution(previous_qty: float, previous_price: float, previous_value: float, current_price: float) -> float:
    if not previous_qty or not previous_price or not current_price:
        return 0.0
    multiplier = previous_value / (previous_qty * previous_price)
    if multiplier <= 0:
        return 0.0
    return previous_qty * multiplier * (current_price - previous_price)


def contribution_reason(previous: dict[str, Any], current: dict[str, Any], quantity_delta: float, price_delta: float) -> str:
    if not previous:
        return "new_position"
    if not current:
        return "closed_position"
    quantity_changed = abs(quantity_delta) > 1e-9
    price_changed = abs(price_delta) > 1e-9
    if quantity_changed and price_changed:
        return "size_and_price_changed"
    if quantity_changed:
        return "size_changed"
    if price_changed:
        return "price_move"
    return "unchanged"


def performance_summary(days: list[dict[str, Any]]) -> dict[str, Any]:
    if not days:
        return {"latest_total_assets": 0.0, "latest_delta": 0.0, "latest_delta_pct": 0.0, "period_delta": 0.0}
    first = days[0]
    latest = days[-1]
    return {
        "latest_date": latest["date"],
        "latest_total_assets": latest["total_assets"],
        "latest_delta": latest["total_delta"],
        "latest_delta_pct": latest["total_delta_pct"],
        "period_delta": round(latest["total_assets"] - first["total_assets"], 4),
        "period_delta_pct": round(safe_ratio(latest["total_assets"] - first["total_assets"], first["total_assets"]), 6),
        "best_day": max(days, key=lambda item: item["total_delta"]).get("date"),
        "worst_day": min(days, key=lambda item: item["total_delta"]).get("date"),
    }


def review_note(total_delta: float, cash_delta: float, contributions: list[dict[str, Any]]) -> str:
    if not contributions:
        return "第一条有效账户快照，作为后续复盘基准。"
    if total_delta > 0:
        candidates = [item for item in contributions if item["pnl_contribution"] > 0]
        leader = max(candidates, key=lambda item: item["pnl_contribution"]) if candidates else None
    elif total_delta < 0:
        candidates = [item for item in contributions if item["pnl_contribution"] < 0]
        leader = min(candidates, key=lambda item: item["pnl_contribution"]) if candidates else None
    else:
        leader = None
    direction = "上涨" if total_delta > 0 else "下跌" if total_delta < 0 else "持平"
    if leader:
        note = f"账户{direction}主要观察 {leader['symbol']}，其收益/亏损贡献 {leader['pnl_contribution']:.2f}。"
    else:
        note = f"账户{direction}，但没有明确的持仓收益/亏损贡献；需要重点看现金、买卖和未解释项。"
    if abs(cash_delta) >= max(50.0, abs(total_delta) * 0.15):
        note += f" 现金变化 {cash_delta:.2f}，说明当天可能存在交易、冻结资金或出入金影响。"
    return note


def daily_ai_summary(day: dict[str, Any]) -> str:
    if day.get("is_baseline"):
        return "这是第一条收盘口径账户快照，用作后续每日复盘基准。"
    direction = "上涨" if number(day.get("total_delta")) > 0 else "下跌" if number(day.get("total_delta")) < 0 else "持平"
    winners = ", ".join(
        f"{item['symbol']} {item['pnl_contribution']:+.0f}"
        for item in (day.get("top_contributors") or [])[:3]
    )
    losers = ", ".join(
        f"{item['symbol']} {item['pnl_contribution']:+.0f}"
        for item in (day.get("top_detractors") or [])[:3]
    )
    parts = [f"账户{direction} {number(day.get('total_delta')):+.0f}。"]
    if winners:
        parts.append(f"主要正贡献来自 {winners}。")
    if losers:
        parts.append(f"主要拖累来自 {losers}。")
    reconciliation = day.get("reconciliation") or {}
    unexplained = number(reconciliation.get("unexplained_delta"))
    if abs(unexplained) > 100:
        parts.append(f"账户变动与持仓 P/L 之间还有 {unexplained:+.0f} 的差额，需结合现金、交易、冻结资金或汇率/期权估值口径核对。")
    return "".join(parts)


def is_usable_snapshot(payload: dict[str, Any], account: dict[str, Any]) -> bool:
    if payload.get("status") == "no_data":
        return False
    total_assets = number(account.get("total_assets"))
    return total_assets > 0


def local_date_key(value: str, timezone: str) -> str:
    if not value:
        return ""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo:
            parsed = parsed.astimezone(ZoneInfo(timezone))
        return parsed.date().isoformat()
    except ValueError:
        return value[:10]


def market_date_key(value: str) -> str:
    if not value:
        return ""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo:
            parsed = parsed.astimezone(ZoneInfo("America/New_York"))
        return parsed.date().isoformat()
    except ValueError:
        return value[:10]


def market_snapshot_timing(value: str) -> str:
    if not value:
        return ""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo:
            parsed = parsed.astimezone(ZoneInfo("America/New_York"))
        return "after_close" if (parsed.hour, parsed.minute) >= (16, 0) else "intraday"
    except ValueError:
        return ""


def safe_ratio(numerator: float, denominator: float) -> float:
    if not denominator:
        return 0.0
    return numerator / denominator


def number(value: Any) -> float:
    try:
        if value in ("", "N/A", None):
            return 0.0
        return float(value)
    except (TypeError, ValueError):
        return 0.0
