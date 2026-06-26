from __future__ import annotations

import re
from typing import Any

from portfolio_review_agent.models import normalize_symbol


SYMBOL_ALIASES = {
    "US.NVDA": ["nvidia", "gpu", "cuda", "ai accelerator"],
    "US.MU": ["micron", "memory", "dram", "hbm"],
    "US.DRAM": ["memory", "dram", "hbm", "sk hynix", "samsung memory"],
    "US.TSMU": ["tsmc", "taiwan semiconductor", "semiconductor"],
    "US.GOOGL": ["google", "alphabet", "gemini", "cloud"],
    "US.GOOG": ["google", "alphabet", "gemini", "cloud"],
    "US.LITE": ["lumentum", "optical", "photonics"],
    "US.PDD": ["pdd", "pinduoduo", "temu"],
    "US.PYPL": ["paypal", "venmo"],
}

THEME_KEYWORDS = {
    "semiconductors_ai": ["semiconductor", "chip", "chips", "memory", "dram", "hbm", "sk hynix", "samsung", "ai server"],
    "mega_cap_ai_cloud": ["ai", "cloud", "hyperscaler", "data center", "datacenter", "gpu", "google", "alphabet", "nvidia"],
}


def build_account_information_impact(source: dict[str, Any], review: dict[str, Any]) -> dict[str, Any]:
    text = source_haystack(source)
    positions = [item for item in review.get("positions", []) if isinstance(item, dict)]
    theme_matches = matched_themes(text, positions)
    affected_positions = []
    for position in positions:
        reasons = match_reasons(position, text, theme_matches)
        if reasons:
            affected_positions.append(
                {
                    "symbol": str(position.get("symbol", "")),
                    "asset_class": str(position.get("asset_class", "")),
                    "weight": float(position.get("weight") or 0.0),
                    "market_value": float(position.get("market_value") or 0.0),
                    "theme_tags": [str(item) for item in position.get("theme_tags", []) if str(item)],
                    "match_reasons": reasons,
                }
            )
    affected_positions.sort(key=lambda item: abs(float(item.get("weight") or 0.0)), reverse=True)
    affected_symbols = [str(item["symbol"]) for item in affected_positions if item.get("symbol")]
    total_weight = round(sum(abs(float(item.get("weight") or 0.0)) for item in affected_positions), 6)
    return {
        "review_id": review.get("review_id", ""),
        "review_created_at": review.get("created_at", ""),
        "account_snapshot_id": review.get("account_snapshot_id", ""),
        "primary_symbol": affected_symbols[0] if affected_symbols else "",
        "related_symbols": affected_symbols[1:],
        "matched_themes": sorted(theme_matches),
        "affected_positions": affected_positions,
        "affected_position_count": len(affected_positions),
        "affected_weight": total_weight,
        "summary": account_impact_summary(affected_positions, total_weight),
        "live_trading": "forbidden",
    }


def source_haystack(source: dict[str, Any]) -> str:
    parts = [
        source.get("title", ""),
        source.get("url", ""),
        source.get("canonical_url", ""),
        source.get("content", ""),
        source.get("raw_content", ""),
        " ".join(str(item) for item in source.get("tags", []) if str(item)),
    ]
    return " ".join(str(part) for part in parts if part).lower()


def matched_themes(text: str, positions: list[dict[str, Any]]) -> set[str]:
    known_themes = {str(theme) for position in positions for theme in position.get("theme_tags", []) if str(theme)}
    matched = set()
    for theme in known_themes:
        keywords = THEME_KEYWORDS.get(theme, theme.replace("_", " ").split())
        if any(contains_phrase(text, keyword) for keyword in keywords):
            matched.add(theme)
    return matched


def match_reasons(position: dict[str, Any], text: str, theme_matches: set[str]) -> list[str]:
    symbol = normalize_symbol(str(position.get("symbol", ""))) if position.get("symbol") else ""
    reasons = []
    if symbol and symbol_matches(text, symbol):
        reasons.append(f"mentions {symbol}")
    underlying = normalize_symbol(str((position.get("option") or {}).get("underlying", ""))) if position.get("option") else ""
    if underlying and symbol_matches(text, underlying):
        reasons.append(f"mentions option underlying {underlying}")
    aliases = set(SYMBOL_ALIASES.get(symbol, []))
    if underlying:
        aliases.update(SYMBOL_ALIASES.get(underlying, []))
    alias_hits = [alias for alias in sorted(aliases) if contains_phrase(text, alias)]
    if alias_hits:
        reasons.append("mentions " + ", ".join(alias_hits[:3]))
    position_themes = {str(theme) for theme in position.get("theme_tags", []) if str(theme)}
    matched_position_themes = sorted(position_themes & theme_matches)
    if matched_position_themes:
        reasons.append("matches theme " + ", ".join(matched_position_themes))
    return reasons


def symbol_matches(text: str, symbol: str) -> bool:
    normalized = normalize_symbol(symbol)
    base = normalized.split(".", 1)[-1]
    candidates = {normalized.lower(), f"${base.lower()}"}
    if len(base) >= 3:
        candidates.add(base.lower())
    return any(contains_phrase(text, candidate) for candidate in candidates)


def contains_phrase(text: str, phrase: str) -> bool:
    value = str(phrase or "").strip().lower()
    if not value:
        return False
    if value.startswith("$"):
        return value in text
    return re.search(rf"(?<![a-z0-9]){re.escape(value)}(?![a-z0-9])", text) is not None


def account_impact_summary(affected_positions: list[dict[str, Any]], total_weight: float) -> str:
    if not affected_positions:
        return "No current holding matched this information automatically."
    top = ", ".join(
        f"{item['symbol']} ({float(item.get('weight') or 0.0):.1%})" for item in affected_positions[:5]
    )
    return f"Matched {len(affected_positions)} current holding(s), about {total_weight:.1%} of account weight: {top}."
