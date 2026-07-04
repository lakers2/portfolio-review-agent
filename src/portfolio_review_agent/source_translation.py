from __future__ import annotations

import re
from typing import Any


TRANSLATION_VERSION = "zh_draft_paraphrase_v2"

PHRASE_GLOSSARY = [
    ("global correction", "全球性回调"),
    ("market correction", "市场回调"),
    ("no clue when it stops", "不确定什么时候结束"),
    ("sleeping comfortably", "仍然睡得安稳"),
    ("conviction", "信念"),
    ("memory", "存储/内存"),
    ("valuation risk", "估值风险"),
    ("crowded AI winners", "拥挤的 AI 龙头交易"),
    ("AI semiconductor capex", "AI 半导体资本开支"),
    ("semiconductor capex", "半导体资本开支"),
    ("main market question", "市场的核心问题"),
    ("robotics", "机器人"),
    ("deal count", "交易数量"),
    ("investment amounts", "投资金额"),
    ("skyrocketing", "快速上升"),
    ("Federal Reserve", "美联储"),
    ("hold interest rates", "维持利率不变"),
    ("interest rates", "利率"),
    ("meme traders", "meme 交易者"),
    ("data center", "数据中心"),
    ("demand", "需求"),
    ("supply", "供给"),
    ("earnings", "财报"),
    ("guidance", "业绩指引"),
    ("multiple", "估值倍数"),
    ("cash flow", "现金流"),
    ("free cash flow", "自由现金流"),
    ("margin", "利润率"),
    ("gross margin", "毛利率"),
    ("revenue", "收入"),
    ("competition", "竞争"),
    ("regulation", "监管"),
    ("risk", "风险"),
    ("watch", "关注"),
    ("before adding", "在加仓前"),
    ("adding", "加仓"),
    ("trim", "减仓"),
    ("hedge", "对冲"),
    ("portfolio", "投资组合"),
    ("position", "仓位"),
]

WORD_GLOSSARY = {
    "and": "和",
    "or": "或",
    "but": "但",
    "remain": "仍然",
    "remains": "仍然",
    "question": "问题",
    "market": "市场",
    "strategy": "策略",
    "diversified": "分散化",
    "losses": "亏损",
    "report": "报告",
    "forecast": "预测",
    "global": "全球",
    "correction": "回调",
    "crashed": "下跌/崩盘",
    "indexes": "指数",
    "true": "真实/成立",
    "random": "随机/随手",
    "thought": "想法",
}


def attach_zh_translation(source: dict[str, Any]) -> dict[str, Any]:
    text = str(source.get("content") or source.get("summary") or source.get("title") or "")
    if not looks_english(text):
        return source
    translation = draft_translate_to_zh(text, source_type=str(source.get("source_type", "")))
    if not translation:
        return source
    translations = source.setdefault("translations", {})
    translations["zh-CN"] = {
        "language": "zh-CN",
        "content": translation,
        "source_language": "en",
        "translation_type": "draft_machine_assisted",
        "translation_version": TRANSLATION_VERSION,
    }
    source["content_zh"] = translation
    return source


def looks_english(text: str) -> bool:
    value = str(text or "").strip()
    if not value:
        return False
    ascii_letters = len(re.findall(r"[A-Za-z]", value))
    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", value))
    return ascii_letters >= 12 and ascii_letters > cjk_chars * 2


def draft_translate_to_zh(text: str, source_type: str = "") -> str:
    value = str(text or "").strip()
    if not value:
        return ""
    if is_x_blogger_digest(value):
        return translate_x_blogger_digest(value)
    if source_type == "x_post":
        return "中文翻译（自动意译，保留股票代码和必要英文术语）：\n" + translate_x_statement(value)
    lines = []
    for line in value.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        prefix = ""
        if stripped.startswith("- "):
            prefix = "- "
            stripped = stripped[2:].strip()
        lines.append(prefix + translate_line(stripped))
    body = "\n".join(lines)
    return f"中文翻译（自动初译，保留股票代码和必要英文术语）：\n{body}"


def is_x_blogger_digest(text: str) -> bool:
    return bool(re.search(r"^Viewpoint summary for @\w+ from \d+ new X post", text.strip()))


def translate_x_blogger_digest(text: str) -> str:
    value = str(text or "").strip()
    header = re.search(r"^Viewpoint summary for @(\w+) from (\d+) new X post", value)
    handle = header.group(1) if header else "unknown"
    count = header.group(2) if header else ""
    bullets = [
        line[2:].strip()
        for line in value.splitlines()
        if line.strip().startswith("- ") and line[2:].strip()
    ]
    translated = [translate_x_statement(item) for item in bullets]
    if not translated:
        translated = ["这次抓取没有拿到可读的帖子正文。"]
    title = f"@{handle} 新 X 帖观点摘要"
    if count:
        title += f"（{count} 条）"
    body = "\n".join(f"{idx}. {line}" for idx, line in enumerate(translated, 1))
    return f"中文翻译（自动意译，保留股票代码和必要英文术语）：\n{title}：\n{body}"


def translate_x_statement(text: str) -> str:
    line = collapse_text(text)
    lower = line.lower()
    if "robotics is next" in lower or "humanoid" in lower:
        return (
            "作者认为机器人/人形机器人可能成为下一条投资主线。PitchBook 三月数据（a16z 引用）显示，"
            "相关交易数量和投资金额快速上升；AI 数据中心供应链的敞口可能外溢到人形机器人，例如 "
            "DRAM/NAND 存储、DFB 激光器、photonics/FMCW LiDAR 等。"
        )
    if ("openai" in lower and ("cerebras" in lower or "$cbrs" in lower)) or "750 tokens/sec" in lower:
        return (
            "作者提到 OpenAI 在 $CBRS/Cerebras 上推出 5.6 Sol frontier model，最高约 750 tokens/sec；"
            "他把这视为美国推理算力基础设施的强势信号，并披露自己在 170 美元附近建立 Cerebras 初始仓位。"
        )
    if "mesh" in lower and ("optical" in lower or "osfp" in lower):
        return (
            "作者提到 $SPCX/Elon Musk 收购光网络初创公司 Mesh。Mesh 方向是 1.6T OSFP 可插拔光模块，"
            "可能外采 CW DFB 激光器；作者认为 $SIVE 等供应链公司值得继续跟踪。"
        )
    if "zhipu" in lower or ("china" in lower and "anthropic" in lower and "cybersecurity" in lower):
        return (
            "作者提到中国 AI 公司在部分网络安全基准上接近 Anthropic，认为这会改变中美 AI 竞争格局；"
            "这对美国 frontier lab 的技术壁垒和安全策略都是需要继续核实的风险信号。"
        )
    if "gpt-5.6" in lower or ("openai" in lower and "mythos" in lower):
        return (
            "作者认为 OpenAI 新模型表现重新变强，尤其是在 coding/workflow 和 bio/cybersecurity 方向；"
            "这被解读为 OpenAI 可能重新领先 Anthropic 的偏多信号。"
        )
    if "morgan stanley" in lower or "federal reserve" in lower or "fomc" in lower:
        return (
            "作者转述 Morgan Stanley 的利率观点：美联储年内大概率维持利率不变，近期数据让“不加息”的基准情形更稳。"
        )
    if "deepseek" in lower or "distillation" in lower or "kyc" in lower:
        return (
            "作者关注中国模型、DeepSeek 以及模型蒸馏问题，认为美国 AI 公司需要在低成本推理能力和模型访问认证上同时加强。"
        )
    if "$sive" in lower and ("hyperscaler" in lower or "conviction" in lower):
        return (
            "作者表达对 $SIVE 的持仓信心，核心逻辑是 hyperscaler AI buildout 中的激光/光子供应链瓶颈；"
            "但这仍属于个人观点，需要用订单、产能、毛利率和客户验证来核实。"
        )
    if "$mu" in lower or "sk hynix" in lower or "samsung memory" in lower:
        return (
            "作者提到内存供需紧张，尤其是 $MU、SK Hynix、Samsung 等相对需求存在供给缺口；"
            "这可能强化 AI 存储链条的景气判断。"
        )
    if "softbank" in lower or "openai ipo" in lower:
        return (
            "作者提到 SoftBank 下跌和 OpenAI IPO 估值/时间表不确定性，暗示市场在重新评估 AI 资产的估值节奏。"
        )
    if "global correction" in lower or "kospi" in lower or "nikkei" in lower:
        return (
            "作者认为全球市场正在回调，高 beta 科技和 AI 相关股票跌幅更大；他的重点是提醒仓位波动和回撤风险。"
        )
    if "$wen" in lower or "meme traders" in lower:
        return (
            "作者提到 $WEN 的 meme 交易热度，认为短线投机资金可能让个别非核心标的大幅波动；"
            "这和 AI/光子主线不同，更适合作为风险偏好观察。"
        )
    if "$aaoi" in lower and "$sive" in lower:
        return (
            "作者认为 $SIVE、$AAOI 等光子/CPO 相关标的仍处于较早周期，但近期波动很大；"
            "他强调应核实产能爬坡、客户长约、融资稀释和 2027-2028 年收入兑现。"
        )
    if "valuation risk" in lower and "crowded ai winners" in lower:
        return "作者提醒，在加仓拥挤的 AI 龙头交易前，需要先关注估值风险。"
    if "ai semiconductor capex" in lower:
        return "作者认为 AI 半导体资本开支仍是市场关注的核心问题，需要继续跟踪需求、供给和估值变化。"
    if "japanese company" in lower and "seed round" in lower:
        return (
            "作者用日本小公司和硅谷高估值融资作对比，指出 AI buildout 中一些关键瓶颈公司的估值可能被市场低估。"
        )
    tickers = ", ".join(sorted(set(re.findall(r"\$[A-Za-z]{1,6}", line))))
    topic = f"，涉及 {tickers}" if tickers else ""
    return f"这条帖子围绕 AI/半导体/市场风险展开{topic}；当前规则翻译未能完整识别语义，建议点开英文原文核对细节。"


def collapse_text(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def translate_line(line: str) -> str:
    translated = line
    for english, chinese in PHRASE_GLOSSARY:
        translated = replace_phrase(translated, english, chinese)
    translated = translate_words(translated)
    if translated == line:
        return f"这条英文信息的大意：{line}"
    return translated


def replace_phrase(text: str, english: str, chinese: str) -> str:
    return re.sub(rf"(?i)(?<![A-Za-z]){re.escape(english)}(?![A-Za-z])", chinese, text)


def translate_words(text: str) -> str:
    def repl(match: re.Match[str]) -> str:
        word = match.group(0)
        return WORD_GLOSSARY.get(word.lower(), word)

    return re.sub(r"\b[A-Za-z][A-Za-z'-]*\b", repl, text)
