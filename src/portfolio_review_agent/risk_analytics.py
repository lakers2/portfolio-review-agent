from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.themes import tag_symbol


QQQ_PROXY_SYMBOLS = {
    "US.AAPL",
    "US.MSFT",
    "US.NVDA",
    "US.AMZN",
    "US.META",
    "US.GOOGL",
    "US.GOOG",
    "US.AVGO",
    "US.TSLA",
    "US.COST",
    "US.QQQ",
    "US.XLK",
}

BROAD_MARKET_PROXY_SYMBOLS = QQQ_PROXY_SYMBOLS | {
    "US.SPY",
    "US.JPM",
    "US.BAC",
    "US.XOM",
    "US.CVX",
    "US.XLF",
    "US.XLE",
}

ETF_PROFILES = {
    "US.QQQ": {
        "theme_ratios": {"mega_cap_ai_cloud": 0.55, "semiconductors_ai": 0.18},
        "qqq_proxy_ratio": 1.00,
        "spy_proxy_ratio": 0.35,
        "representative_holdings": {
            "US.AAPL": 0.08,
            "US.MSFT": 0.08,
            "US.NVDA": 0.07,
            "US.AMZN": 0.05,
            "US.META": 0.04,
            "US.GOOGL": 0.04,
            "US.GOOG": 0.04,
            "US.AVGO": 0.04,
            "US.TSLA": 0.03,
        },
    },
    "US.SPY": {
        "theme_ratios": {"mega_cap_ai_cloud": 0.28, "semiconductors_ai": 0.08, "banks_financials": 0.12, "energy": 0.04},
        "qqq_proxy_ratio": 0.32,
        "spy_proxy_ratio": 1.00,
        "representative_holdings": {
            "US.AAPL": 0.07,
            "US.MSFT": 0.07,
            "US.NVDA": 0.06,
            "US.AMZN": 0.04,
            "US.META": 0.03,
            "US.GOOGL": 0.02,
            "US.GOOG": 0.02,
            "US.AVGO": 0.02,
            "US.JPM": 0.015,
            "US.XOM": 0.012,
        },
    },
    "US.SMH": {
        "theme_ratios": {"semiconductors_ai": 0.85, "mega_cap_ai_cloud": 0.20},
        "qqq_proxy_ratio": 0.35,
        "spy_proxy_ratio": 0.10,
        "representative_holdings": {"US.NVDA": 0.20, "US.TSM": 0.12, "US.AVGO": 0.08, "US.AMD": 0.05, "US.ASML": 0.05},
    },
    "US.SOXX": {
        "theme_ratios": {"semiconductors_ai": 0.80, "mega_cap_ai_cloud": 0.18},
        "qqq_proxy_ratio": 0.30,
        "spy_proxy_ratio": 0.10,
        "representative_holdings": {"US.NVDA": 0.10, "US.AVGO": 0.08, "US.AMD": 0.07, "US.QCOM": 0.06, "US.MU": 0.04},
    },
    "US.XLK": {
        "theme_ratios": {"mega_cap_ai_cloud": 0.65, "semiconductors_ai": 0.22},
        "qqq_proxy_ratio": 0.75,
        "spy_proxy_ratio": 0.25,
        "representative_holdings": {"US.AAPL": 0.20, "US.MSFT": 0.20, "US.NVDA": 0.12, "US.AVGO": 0.05},
    },
    "US.XLF": {
        "theme_ratios": {"banks_financials": 0.85},
        "qqq_proxy_ratio": 0.0,
        "spy_proxy_ratio": 0.12,
        "representative_holdings": {"US.JPM": 0.10, "US.BAC": 0.05, "US.WFC": 0.04, "US.GS": 0.03, "US.MS": 0.03},
    },
    "US.KBE": {
        "theme_ratios": {"banks_financials": 0.90},
        "qqq_proxy_ratio": 0.0,
        "spy_proxy_ratio": 0.05,
        "representative_holdings": {"US.JPM": 0.04, "US.BAC": 0.04, "US.WFC": 0.04, "US.C": 0.03},
    },
    "US.XLE": {
        "theme_ratios": {"energy": 0.90},
        "qqq_proxy_ratio": 0.0,
        "spy_proxy_ratio": 0.08,
        "representative_holdings": {"US.XOM": 0.22, "US.CVX": 0.18, "US.COP": 0.05, "US.SLB": 0.04, "US.EOG": 0.04},
    },
    "US.XOP": {
        "theme_ratios": {"energy": 0.90},
        "qqq_proxy_ratio": 0.0,
        "spy_proxy_ratio": 0.04,
        "representative_holdings": {"US.XOM": 0.03, "US.CVX": 0.03, "US.COP": 0.03, "US.SLB": 0.03, "US.EOG": 0.03},
    },
}

ETF_OVERLAP = {symbol: dict(profile["theme_ratios"]) for symbol, profile in ETF_PROFILES.items()}


def build_risk_analytics_from_review(review: dict[str, Any]) -> dict[str, Any]:
    positions = review.get("positions") or []
    total_weight = sum(abs(float(item.get("weight") or 0.0)) for item in positions)
    concentration = sorted(
        [
            {
                "symbol": item.get("symbol"),
                "weight": float(item.get("weight") or 0.0),
                "asset_class": item.get("asset_class"),
            }
            for item in positions
        ],
        key=lambda item: abs(item["weight"]),
        reverse=True,
    )
    option_positions = [item for item in positions if item.get("asset_class") == "OPTION"]
    etf_exposure = build_etf_exposure(positions)
    qqq_proxy_weight = etf_exposure["proxy_weights"]["qqq_proxy_total"]
    return {
        "review_id": review.get("review_id"),
        "created_at": review.get("created_at"),
        "position_count": len(positions),
        "gross_position_weight": round(total_weight, 6),
        "top_positions": concentration[:10],
        "top_3_weight": round(sum(abs(item["weight"]) for item in concentration[:3]), 6),
        "top_5_weight": round(sum(abs(item["weight"]) for item in concentration[:5]), 6),
        "qqq_proxy_weight": qqq_proxy_weight,
        "option_contracts": len(option_positions),
        "option_underlyings": sorted({(item.get("option") or {}).get("underlying", "") for item in option_positions if item.get("option")}),
        "option_expiration_buckets": option_expiration_buckets(option_positions),
        "etf_overlap": etf_exposure["implied_theme_weights"],
        "etf_exposure": etf_exposure,
        "risk_notes": risk_notes(concentration, qqq_proxy_weight, option_positions, etf_exposure),
    }


def build_etf_overlap(positions: list[dict[str, Any]]) -> dict[str, float]:
    return build_etf_exposure(positions)["implied_theme_weights"]


def build_etf_exposure(positions: list[dict[str, Any]]) -> dict[str, Any]:
    direct_theme_weights: dict[str, float] = {}
    implied_theme_weights: dict[str, float] = {}
    direct_by_symbol = {str(position.get("symbol")): float(position.get("weight") or 0.0) for position in positions}
    etf_details = []
    duplicate_details = []
    qqq_direct = 0.0
    spy_direct = 0.0
    qqq_implied = 0.0
    spy_implied = 0.0
    for position in positions:
        symbol = str(position.get("symbol"))
        weight = float(position.get("weight") or 0.0)
        profile = ETF_PROFILES.get(symbol)
        themes = position.get("theme_tags") or tag_symbol(symbol)
        for theme in themes:
            direct_theme_weights[theme] = direct_theme_weights.get(theme, 0.0) + weight
        if symbol in QQQ_PROXY_SYMBOLS and not profile:
            qqq_direct += weight
        if symbol in BROAD_MARKET_PROXY_SYMBOLS and not profile:
            spy_direct += weight
        if not profile:
            continue
        qqq_contribution = weight * float(profile.get("qqq_proxy_ratio", 0.0))
        spy_contribution = weight * float(profile.get("spy_proxy_ratio", 0.0))
        qqq_implied += qqq_contribution
        spy_implied += spy_contribution
        theme_contributions = {}
        for theme, ratio in (profile.get("theme_ratios") or {}).items():
            contribution = weight * float(ratio)
            implied_theme_weights[theme] = implied_theme_weights.get(theme, 0.0) + contribution
            theme_contributions[theme] = round(contribution, 6)
        etf_details.append(
            {
                "symbol": symbol,
                "weight": round(weight, 6),
                "qqq_proxy_contribution": round(qqq_contribution, 6),
                "spy_proxy_contribution": round(spy_contribution, 6),
                "theme_contributions": theme_contributions,
            }
        )
        for holding_symbol, holding_ratio in (profile.get("representative_holdings") or {}).items():
            direct_weight = direct_by_symbol.get(holding_symbol, 0.0)
            if direct_weight == 0:
                continue
            implied_weight = weight * float(holding_ratio)
            duplicate_details.append(
                {
                    "etf_symbol": symbol,
                    "holding_symbol": holding_symbol,
                    "direct_weight": round(direct_weight, 6),
                    "etf_weight": round(weight, 6),
                    "holding_ratio": round(float(holding_ratio), 6),
                    "implied_weight": round(implied_weight, 6),
                    "combined_symbol_weight": round(direct_weight + implied_weight, 6),
                }
            )
    combined_theme_weights = {
        theme: direct_theme_weights.get(theme, 0.0) + implied_theme_weights.get(theme, 0.0)
        for theme in set(direct_theme_weights) | set(implied_theme_weights)
    }
    duplicate_details.sort(key=lambda item: abs(float(item["implied_weight"])), reverse=True)
    return {
        "direct_theme_weights": rounded_dict(direct_theme_weights),
        "implied_theme_weights": rounded_dict(implied_theme_weights),
        "combined_theme_weights": rounded_dict(combined_theme_weights),
        "etf_details": etf_details,
        "duplicate_details": duplicate_details,
        "proxy_weights": {
            "qqq_proxy_direct": round(qqq_direct, 6),
            "qqq_proxy_etf_implied": round(qqq_implied, 6),
            "qqq_proxy_total": round(qqq_direct + qqq_implied, 6),
            "spy_proxy_direct": round(spy_direct, 6),
            "spy_proxy_etf_implied": round(spy_implied, 6),
            "spy_proxy_total": round(spy_direct + spy_implied, 6),
        },
    }


def rounded_dict(values: dict[str, float]) -> dict[str, float]:
    return {key: round(value, 6) for key, value in sorted(values.items())}


def option_expiration_buckets(option_positions: list[dict[str, Any]]) -> dict[str, int]:
    buckets = {"expired_or_unknown": 0, "0_14_days": 0, "15_45_days": 0, "46_90_days": 0, "90_plus_days": 0}
    for position in option_positions:
        dte = (position.get("option") or {}).get("dte")
        if dte is None:
            buckets["expired_or_unknown"] += 1
        elif dte <= 14:
            buckets["0_14_days"] += 1
        elif dte <= 45:
            buckets["15_45_days"] += 1
        elif dte <= 90:
            buckets["46_90_days"] += 1
        else:
            buckets["90_plus_days"] += 1
    return buckets


def risk_notes(
    concentration: list[dict[str, Any]],
    qqq_proxy_weight: float,
    option_positions: list[dict[str, Any]],
    etf_exposure: dict[str, Any],
) -> list[str]:
    notes = []
    if concentration and abs(concentration[0]["weight"]) >= 0.20:
        notes.append("Top position is above 20% of portfolio assets.")
    if sum(abs(item["weight"]) for item in concentration[:5]) >= 0.60:
        notes.append("Top five positions represent at least 60% of portfolio assets.")
    if qqq_proxy_weight >= 0.35:
        notes.append("QQQ proxy exposure is elevated through mega-cap or Nasdaq-like holdings.")
    if option_positions:
        notes.append("Options require review for premium exposure, DTE, and thesis fit.")
    if (etf_exposure.get("proxy_weights") or {}).get("spy_proxy_total", 0.0) >= 0.50:
        notes.append("SPY-like broad market exposure is elevated through ETFs and large-cap holdings.")
    if any(value >= 0.25 for value in (etf_exposure.get("implied_theme_weights") or {}).values()):
        notes.append("ETF overlap creates additional theme exposure beyond direct holdings.")
    if etf_exposure.get("duplicate_details"):
        notes.append("Some ETF holdings overlap with directly held stocks; review combined exposure.")
    return notes


def latest_review_path(out_root: str | Path = "runs/portfolio_reviews") -> Path | None:
    root = Path(out_root)
    rows = []
    for path in root.glob("*/review.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        rows.append((str(payload.get("created_at", "")), path))
    if not rows:
        return None
    rows.sort(reverse=True)
    return rows[0][1]


def build_latest_risk_analytics(out_root: str | Path = "runs/portfolio_reviews") -> dict[str, Any]:
    path = latest_review_path(out_root)
    if not path:
        return {"note": "No review is available yet.", "risk_notes": []}
    review = json.loads(path.read_text(encoding="utf-8"))
    return build_risk_analytics_from_review(review)
