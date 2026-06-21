from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def build_review_trends(out_root: str | Path = "runs/portfolio_reviews") -> list[dict[str, Any]]:
    root = Path(out_root)
    rows = []
    if not root.exists():
        return []
    for review_path in root.glob("*/review.json"):
        try:
            review = json.loads(review_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        account = review.get("account_summary") or {}
        exposure = review.get("exposure_summary") or {}
        risk_checks = review.get("risk_checks") or []
        rows.append(
            {
                "review_id": review.get("review_id"),
                "created_at": review.get("created_at"),
                "total_assets": account.get("total_assets"),
                "cash": account.get("cash"),
                "cash_weight": exposure.get("cash_weight"),
                "positions": len(review.get("positions") or []),
                "suggested_actions": len(review.get("suggested_actions") or []),
                "risk_warnings": len([item for item in risk_checks if item.get("status") == "WARN"]),
                "risk_failures": len([item for item in risk_checks if item.get("status") == "FAIL"]),
                "theme_weights": exposure.get("theme_weights") or {},
                "asset_class_weights": exposure.get("asset_class_weights") or {},
            }
        )
    rows.sort(key=lambda item: str(item.get("created_at", "")))
    return rows
