from __future__ import annotations

import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import ProxyHandler, Request, build_opener, urlopen

from portfolio_review_agent.information_import import build_information_analysis
from portfolio_review_agent.models import new_id, now_utc, to_jsonable
from portfolio_review_agent.source_translation import attach_zh_translation


MAX_FETCH_BYTES = 1_000_000
MAX_EXTRACTED_CHARS = 40_000


def build_source_item(
    source_type: str,
    title: str = "",
    url: str = "",
    content: str = "",
    author: str = "",
    published_at: str = "",
    tags: list[str] | None = None,
    raw_content: str = "",
    fetch_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    normalized_url = canonical_url(url)
    normalized_content = collapse_whitespace(raw_content or content or title)
    content_hash = sha256_text(normalized_content) if normalized_content else ""
    dedupe_key = f"url:{normalized_url}" if normalized_url else f"content:{content_hash}" if content_hash else ""
    item = {
        "source_id": new_id("src"),
        "created_at": now_utc(),
        "source_type": source_type,
        "title": title,
        "url": url,
        "canonical_url": normalized_url,
        "content": content,
        "raw_content": raw_content or content,
        "content_hash": content_hash,
        "dedupe_key": dedupe_key,
        "dedupe_status": "unique",
        "duplicate_of": "",
        "author": author,
        "published_at": published_at,
        "tags": [str(tag) for tag in tags or []],
        "fetch_metadata": fetch_metadata or {},
        "immutable_raw": True,
    }
    return attach_zh_translation(item)


def build_url_source_item(
    url: str,
    source_type: str = "web_page",
    title: str = "",
    author: str = "",
    published_at: str = "",
    tags: list[str] | None = None,
    timeout: float = 10.0,
) -> dict[str, Any]:
    fetched = fetch_url_content(url, timeout=timeout)
    extracted = extract_html_text(fetched.get("raw_content", ""))
    final_title = title or extracted.get("title", "") or fetched.get("title", "")
    return build_source_item(
        source_type=source_type,
        title=final_title,
        url=url,
        content=extracted.get("text", ""),
        author=author,
        published_at=published_at,
        tags=tags,
        raw_content=fetched.get("raw_content", ""),
        fetch_metadata={
            "fetched_at": now_utc(),
            "http_status": fetched.get("http_status"),
            "content_type": fetched.get("content_type", ""),
            "content_length": fetched.get("content_length", 0),
            "fetch_error": fetched.get("fetch_error", ""),
            "extraction": extracted.get("extraction", {}),
        },
    )


def fetch_url_content(url: str, timeout: float = 10.0, max_bytes: int = MAX_FETCH_BYTES) -> dict[str, Any]:
    parsed = urlparse(str(url or ""))
    if parsed.scheme not in {"http", "https"}:
        return {"raw_content": "", "fetch_error": "Only http and https URLs are supported."}
    request = Request(
        url,
        headers={
            "User-Agent": "PortfolioReviewAgent/0.1 (+local-readonly-research)",
            "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5",
        },
    )
    try:
        opener = build_opener(ProxyHandler({})) if parsed.hostname in {"127.0.0.1", "localhost", "::1"} else None
        open_url = opener.open if opener else urlopen
        with open_url(request, timeout=timeout) as response:
            body = response.read(max_bytes + 1)
            truncated = len(body) > max_bytes
            if truncated:
                body = body[:max_bytes]
            content_type = response.headers.get("Content-Type", "")
            encoding = response.headers.get_content_charset() or "utf-8"
            text = body.decode(encoding, errors="replace")
            return {
                "raw_content": text,
                "http_status": getattr(response, "status", None),
                "content_type": content_type,
                "content_length": len(body),
                "truncated": truncated,
                "fetch_error": "",
            }
    except HTTPError as exc:
        return {"raw_content": "", "http_status": exc.code, "fetch_error": f"HTTP {exc.code}: {exc.reason}"}
    except (OSError, URLError, TimeoutError) as exc:
        return {"raw_content": "", "fetch_error": str(exc)}


def extract_html_text(raw_content: str, max_chars: int = MAX_EXTRACTED_CHARS) -> dict[str, Any]:
    parser = ReadableHtmlParser()
    parser.feed(str(raw_content or ""))
    parser.close()
    text = collapse_whitespace(" ".join(parser.text_parts))
    if len(text) > max_chars:
        text = text[:max_chars].rstrip()
    return {
        "title": collapse_whitespace(parser.title),
        "text": text,
        "extraction": {
            "parser": "stdlib_html_parser",
            "text_chars": len(text),
            "truncated": len(collapse_whitespace(" ".join(parser.text_parts))) > max_chars,
        },
    }


class ReadableHtmlParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text_parts: list[str] = []
        self.title = ""
        self._skip_depth = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        name = tag.lower()
        if name in {"script", "style", "noscript", "svg"}:
            self._skip_depth += 1
        if name == "title":
            self._in_title = True
        if name in {"p", "br", "div", "section", "article", "li", "tr", "h1", "h2", "h3", "h4"}:
            self.text_parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        name = tag.lower()
        if name in {"script", "style", "noscript", "svg"} and self._skip_depth:
            self._skip_depth -= 1
        if name == "title":
            self._in_title = False
        if name in {"p", "div", "section", "article", "li", "tr", "h1", "h2", "h3", "h4"}:
            self.text_parts.append(" ")

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        text = collapse_whitespace(data)
        if not text:
            return
        if self._in_title:
            self.title = f"{self.title} {text}".strip()
        else:
            self.text_parts.append(text)


def collapse_whitespace(text: str) -> str:
    return " ".join(str(text or "").split())


def canonical_url(url: str) -> str:
    parsed = urlparse(str(url or "").strip())
    if not parsed.scheme or not parsed.netloc:
        return ""
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{scheme}://{netloc}{path}{query}"


def sha256_text(text: str) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()


def write_source_item(item: dict[str, Any], root: str | Path = "runs/sources") -> Path:
    source_id = str(item.get("source_id", ""))
    if not source_id:
        raise ValueError("source_id is required")
    path = Path(root) / f"{source_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    duplicate = find_duplicate_source(item, path.parent)
    if duplicate:
        item.clear()
        item.update(duplicate["item"])
        item["dedupe_status"] = "duplicate_reused"
        item["duplicate_of"] = str(duplicate["item"].get("source_id", ""))
        return duplicate["path"]
    path.write_text(json.dumps(to_jsonable(item), indent=2, sort_keys=True), encoding="utf-8")
    return path


def find_duplicate_source(item: dict[str, Any], root: Path) -> dict[str, Any] | None:
    dedupe_key = str(item.get("dedupe_key", ""))
    if not dedupe_key:
        return None
    source_id = str(item.get("source_id", ""))
    for source_path in root.glob("*.json"):
        try:
            existing = json.loads(source_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if str(existing.get("source_id", "")) == source_id:
            continue
        if str(existing.get("dedupe_key", "")) == dedupe_key:
            return {"item": existing, "path": source_path}
    return None


def list_source_items(root: str | Path = "runs/sources") -> list[dict[str, Any]]:
    path = Path(root)
    if not path.exists():
        return []
    rows = []
    for source_path in path.glob("*.json"):
        try:
            rows.append(json.loads(source_path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    rows.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    return rows


def source_to_information_analysis(
    source: dict[str, Any],
    primary_symbol: str = "",
    related_symbols: list[str] | None = None,
    sector_tags: list[str] | None = None,
    impact_direction: str = "neutral",
    confidence: str = "unknown",
) -> dict[str, Any]:
    summary = str(source.get("content") or source.get("title") or "").strip()
    return build_information_analysis(
        summary=summary,
        primary_symbol=primary_symbol,
        related_symbols=related_symbols,
        sector_tags=sector_tags,
        impact_direction=impact_direction,
        confidence=confidence,
        source_type=str(source.get("source_type", "source")),
        source_ref=str(source.get("source_id", "")),
    )
