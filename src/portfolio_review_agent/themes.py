from __future__ import annotations

from portfolio_review_agent.models import AssetClass, normalize_symbol


ETF_ROOTS = {
    "QQQ",
    "SPY",
    "DIA",
    "IWM",
    "SMH",
    "SOXX",
    "XLK",
    "XLF",
    "XLE",
    "XOP",
    "KBE",
    "CARZ",
    "TLT",
    "GLD",
    "DRAM",
    "TSMU",
}

THEME_RULES = {
    "semiconductors_ai": {"US.NVDA", "US.AMD", "US.AVGO", "US.TSM", "US.ASML", "US.QCOM", "US.MU", "US.INTC", "US.SMH", "US.SOXX"},
    "mega_cap_ai_cloud": {"US.NVDA", "US.MSFT", "US.GOOGL", "US.AMZN", "US.META", "US.AAPL", "US.AVGO", "US.QQQ", "US.XLK"},
    "electric_vehicles": {"US.TSLA", "US.RIVN", "US.LI", "US.NIO", "US.XPEV", "US.CARZ"},
    "banks_financials": {"US.JPM", "US.BAC", "US.WFC", "US.C", "US.GS", "US.MS", "US.XLF", "US.KBE"},
    "energy": {"US.XOM", "US.CVX", "US.COP", "US.SLB", "US.EOG", "US.XLE", "US.XOP"},
}

THEME_ALIASES = {
    "ai chips": "semiconductors_ai",
    "chips": "semiconductors_ai",
    "dram": "semiconductors_ai",
    "hbm": "semiconductors_ai",
    "memory": "semiconductors_ai",
    "semiconductor": "semiconductors_ai",
    "semiconductors": "semiconductors_ai",
    "sk hynix": "semiconductors_ai",
    "samsung memory": "semiconductors_ai",
    "ai cloud": "mega_cap_ai_cloud",
    "cloud ai": "mega_cap_ai_cloud",
    "hyperscalers": "mega_cap_ai_cloud",
    "mega cap ai": "mega_cap_ai_cloud",
    "ev": "electric_vehicles",
    "evs": "electric_vehicles",
    "electric vehicle": "electric_vehicles",
    "electric vehicles": "electric_vehicles",
    "banks": "banks_financials",
    "financials": "banks_financials",
    "oil": "energy",
    "oil gas": "energy",
}


def classify_asset(symbol: str, sec_type: str = "") -> AssetClass:
    text = str(symbol or "").upper()
    suffix = text.rsplit(".", 1)[-1]
    combined = f"{text} {sec_type}".upper()
    if "OPTION" in combined or looks_like_option_code(text):
        return AssetClass.OPTION
    if suffix in ETF_ROOTS:
        return AssetClass.ETF
    if suffix in {"USD", "CASH"}:
        return AssetClass.CASH
    return AssetClass.EQUITY


def tag_symbol(symbol: str) -> list[str]:
    normalized = normalize_symbol(symbol)
    return [tag for tag, members in THEME_RULES.items() if normalized in members]


def normalize_theme_tag(theme: str) -> str:
    text = str(theme or "").strip()
    if not text:
        return ""
    if text in THEME_RULES:
        return text
    key = " ".join(text.replace("_", " ").replace("/", " ").split()).lower()
    return THEME_ALIASES.get(key, text)


def normalize_theme_tags(themes: list[str] | None) -> list[str]:
    normalized = []
    for theme in themes or []:
        tag = normalize_theme_tag(str(theme))
        if tag and tag not in normalized:
            normalized.append(tag)
    return normalized


def looks_like_option_code(symbol: str) -> bool:
    suffix = symbol.rsplit(".", 1)[-1]
    for index in range(0, max(0, len(suffix) - 6)):
        date_part = suffix[index : index + 6]
        if date_part.isdigit() and index + 6 < len(suffix) and suffix[index + 6] in {"C", "P"}:
            return True
    return False


def parse_option_symbol(symbol: str) -> dict:
    suffix = str(symbol or "").upper().rsplit(".", 1)[-1]
    for index in range(0, max(0, len(suffix) - 6)):
        date_part = suffix[index : index + 6]
        if not date_part.isdigit() or index + 6 >= len(suffix):
            continue
        option_flag = suffix[index + 6]
        if option_flag not in {"C", "P"}:
            continue
        root = suffix[:index]
        strike_raw = suffix[index + 7 :]
        strike = None
        if strike_raw.isdigit():
            raw_value = int(strike_raw)
            strike = raw_value / 1000 if raw_value >= 1000 else float(raw_value)
        expiration = f"20{date_part[:2]}-{date_part[2:4]}-{date_part[4:6]}"
        return {
            "underlying": f"US.{root}",
            "expiration": expiration,
            "option_type": "CALL" if option_flag == "C" else "PUT",
            "strike": strike,
        }
    return {}
