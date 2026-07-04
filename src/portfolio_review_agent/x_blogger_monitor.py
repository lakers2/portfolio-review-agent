from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from portfolio_review_agent.evidence_queue import upsert_evidence_item
from portfolio_review_agent.information_import import write_information_analysis
from portfolio_review_agent.information_inbox import build_account_information_impact
from portfolio_review_agent.investment_suggestions import suggestion_from_information_analysis, write_investment_suggestion
from portfolio_review_agent.json_store import JsonStore
from portfolio_review_agent.models import new_id, now_utc, to_jsonable
from portfolio_review_agent.research_tasks import build_research_task, write_research_task
from portfolio_review_agent.source_ingestion import build_source_item, collapse_whitespace, source_to_information_analysis, write_source_item
from portfolio_review_agent.strategy_portfolio_impact import load_latest_review_payload
from portfolio_review_agent.themes import normalize_theme_tags


DEFAULT_BLOGGER = "https://x.com/aleabitoreddit"
DEFAULT_LIMIT = 20
DEFAULT_X_BACKEND = "x-mcp"
DEFAULT_X_MCP_URL = "https://api.x.com/mcp"
DEFAULT_XURL_COMMAND = "xurl"

Fetcher = Callable[[str, int], dict[str, Any]]


def run_x_blogger_monitor(
    bloggers: list[str] | None = None,
    limit: int = DEFAULT_LIMIT,
    runs_root: str | Path = "runs",
    command: str = "twitter",
    x_backend: str = DEFAULT_X_BACKEND,
    xurl_command: str = DEFAULT_XURL_COMMAND,
    fetcher: Fetcher | None = None,
    create_research_task: bool = True,
) -> dict[str, Any]:
    run = {
        "run_id": new_id("xmon"),
        "created_at": now_utc(),
        "bloggers": [],
        "status": "completed",
        "live_trading": "forbidden",
    }
    root = Path(runs_root)
    fetch = fetcher or (
        lambda handle, count: fetch_x_blogger_posts(
            handle,
            count,
            backend=x_backend,
            twitter_command=command,
            xurl_command=xurl_command,
        )
    )
    for blogger in bloggers or [DEFAULT_BLOGGER]:
        result = process_blogger(
            blogger,
            limit=limit,
            runs_root=root,
            fetcher=fetch,
            create_research_task=create_research_task,
        )
        run["bloggers"].append(result)
        if result["status"] == "failed":
            run["status"] = "degraded" if run["status"] == "completed" else run["status"]
    path = JsonStore(root).write_json(f"x_blogger_monitor/{run['run_id']}.json", run)
    JsonStore(root).write_json("x_blogger_monitor/latest.json", run)
    run["path"] = str(path)
    return to_jsonable(run)


def process_blogger(
    blogger: str,
    limit: int,
    runs_root: Path,
    fetcher: Fetcher,
    create_research_task: bool,
) -> dict[str, Any]:
    handle = normalize_blogger_handle(blogger)
    result = {
        "blogger": blogger,
        "handle": handle,
        "status": "completed",
        "fetched_posts": 0,
        "new_posts": 0,
        "duplicate_posts": 0,
        "source_paths": [],
        "analysis_path": "",
        "evidence_id": "",
        "investment_suggestion_path": "",
        "research_task_path": "",
        "error": "",
        "fetch_backend": "",
    }
    if not handle:
        result["status"] = "failed"
        result["error"] = f"Invalid X blogger: {blogger}"
        return result

    fetched = fetcher(handle, limit)
    if not fetched.get("ok", True):
        result["status"] = "failed"
        result["fetch_backend"] = str(fetched.get("backend", ""))
        result["error"] = str(fetched.get("error", "X fetch failed."))
        return result

    result["fetch_backend"] = str(fetched.get("backend", ""))
    posts = [normalize_twitter_post(post, handle) for post in fetched.get("posts", [])]
    posts = [post for post in posts if post.get("text") or post.get("url")]
    result["fetched_posts"] = len(posts)
    new_sources: list[dict[str, Any]] = []
    for post in posts:
        source = build_x_post_source(post, handle)
        source_path = write_source_item(source, runs_root / "sources")
        result["source_paths"].append(str(source_path))
        if source.get("dedupe_status") == "duplicate_reused":
            result["duplicate_posts"] += 1
            continue
        result["new_posts"] += 1
        new_sources.append(source)

    if not new_sources:
        result["status"] = "no_new_posts"
        return result

    digest = build_blogger_digest_source(handle, new_sources)
    digest_path = write_source_item(digest, runs_root / "sources")
    result["digest_source_path"] = str(digest_path)

    latest_review = load_latest_review_payload(runs_root) or load_plain_latest_review_payload(runs_root)
    account_impact = build_account_information_impact(digest, latest_review)
    sector_tags = normalize_theme_tags(list(account_impact.get("matched_themes", [])))
    analysis = source_to_information_analysis(
        digest,
        primary_symbol=str(account_impact.get("primary_symbol", "")),
        related_symbols=list(account_impact.get("related_symbols", [])),
        sector_tags=sector_tags,
        impact_direction="neutral",
        confidence="unknown",
    )
    analysis["account_impact"] = account_impact
    analysis["tracked_blogger"] = {"handle": handle, "url": f"https://x.com/{handle}"}
    analysis["post_source_ids"] = [str(source.get("source_id", "")) for source in new_sources if source.get("source_id")]
    analysis["viewpoint_summary"] = summarize_blogger_viewpoints(handle, new_sources)
    analysis_path = write_information_analysis(analysis, runs_root / "information_analyses")
    evidence = upsert_evidence_item(analysis, runs_root / "evidence_queue")

    suggestion = suggestion_from_information_analysis(analysis, evidence=evidence)
    suggestion["source_origin"] = "x_blogger_monitor"
    suggestion["rationale"] = with_account_impact(str(suggestion.get("rationale", "")), account_impact)
    if create_research_task:
        task = build_follow_up_research_task(handle, analysis, account_impact)
        task_path = write_research_task(task, runs_root / "research_tasks")
        suggestion["research_task_ids"] = [str(task["task_id"])]
        result["research_task_path"] = str(task_path)

    suggestion_path = write_investment_suggestion(suggestion, runs_root / "investment_suggestions")
    result["analysis_path"] = str(analysis_path)
    result["evidence_id"] = str(evidence.get("evidence_id", ""))
    result["investment_suggestion_path"] = str(suggestion_path)
    result["account_impact"] = account_impact
    return result


def fetch_x_blogger_posts(
    handle: str,
    limit: int = DEFAULT_LIMIT,
    backend: str = DEFAULT_X_BACKEND,
    twitter_command: str = "twitter",
    xurl_command: str = DEFAULT_XURL_COMMAND,
) -> dict[str, Any]:
    normalized_backend = str(backend or DEFAULT_X_BACKEND).strip().lower()
    if normalized_backend in {"x-mcp", "mcp", "official-mcp", "official"}:
        return fetch_x_mcp_user_posts(handle, limit=limit, command=xurl_command)
    if normalized_backend in {"twitter", "twitter-cli", "cli"}:
        return fetch_twitter_user_posts(handle, limit=limit, command=twitter_command)
    if normalized_backend in {"auto", "fallback"}:
        mcp = fetch_x_mcp_user_posts(handle, limit=limit, command=xurl_command)
        if mcp.get("ok"):
            return mcp
        cli = fetch_twitter_user_posts(handle, limit=limit, command=twitter_command)
        if cli.get("ok"):
            cli["fallback_error"] = mcp.get("error", "")
        return cli
    return {"ok": False, "posts": [], "backend": normalized_backend, "error": f"Unknown X backend: {backend}"}


def fetch_x_mcp_user_posts(
    handle: str,
    limit: int = DEFAULT_LIMIT,
    command: str = DEFAULT_XURL_COMMAND,
    timeout: float = 60.0,
    mcp_url: str = DEFAULT_X_MCP_URL,
) -> dict[str, Any]:
    resolved = resolve_xurl_command(command)
    if not resolved:
        return {"ok": False, "posts": [], "backend": "x-mcp", "error": f"xurl command not found: {command}"}
    normalized_handle = normalize_blogger_handle(handle)
    request_count = max(5, min(int(limit), 100))
    messages = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "portfolio-review-agent", "version": "0.1"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "get_users_by_username",
                "arguments": {
                    "username": normalized_handle,
                    "user.fields": "created_at,description,public_metrics,verified,verified_type",
                },
            },
        },
    ]
    user_response = run_x_mcp_messages(resolved, messages, timeout=timeout, mcp_url=mcp_url)
    if not user_response.get("ok"):
        return user_response
    user_payload = x_mcp_tool_payload(user_response["responses"].get(2, {}))
    user_id = str((user_payload.get("data") or {}).get("id") or "")
    if not user_id:
        return {"ok": False, "posts": [], "backend": "x-mcp", "error": f"X MCP did not return a user id for @{normalized_handle}."}

    post_messages = messages + [
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "get_users_posts",
                "arguments": {
                    "id": user_id,
                    "max_results": request_count,
                    "post.fields": "created_at,public_metrics,referenced_tweets,entities,conversation_id",
                    "expansions": "referenced_tweets.id",
                },
            },
        }
    ]
    post_response = run_x_mcp_messages(resolved, post_messages, timeout=timeout, mcp_url=mcp_url)
    if not post_response.get("ok"):
        return post_response
    post_payload = x_mcp_tool_payload(post_response["responses"].get(3, {}))
    return {
        "ok": True,
        "posts": extract_post_list(post_payload)[:limit],
        "raw": post_payload,
        "backend": "x-mcp",
        "command": [resolved, "mcp", mcp_url],
        "user_id": user_id,
    }


def run_x_mcp_messages(command: str, messages: list[dict[str, Any]], timeout: float, mcp_url: str = DEFAULT_X_MCP_URL) -> dict[str, Any]:
    stdin = "\n".join(json.dumps(message, separators=(",", ":")) for message in messages) + "\n"
    try:
        completed = subprocess.run(
            [command, "mcp", mcp_url],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "posts": [], "backend": "x-mcp", "error": str(exc), "command": [command, "mcp", mcp_url]}
    if completed.returncode != 0:
        return {
            "ok": False,
            "posts": [],
            "backend": "x-mcp",
            "error": completed.stderr.strip() or completed.stdout.strip(),
            "command": [command, "mcp", mcp_url],
        }
    responses: dict[int, dict[str, Any]] = {}
    for line in completed.stdout.splitlines():
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError:
            continue
        response_id = payload.get("id")
        if isinstance(response_id, int):
            responses[response_id] = payload
    return {"ok": True, "responses": responses, "stderr": completed.stderr, "backend": "x-mcp"}


def x_mcp_tool_payload(response: dict[str, Any]) -> dict[str, Any]:
    if response.get("error"):
        return {}
    result = response.get("result") if isinstance(response.get("result"), dict) else {}
    if result.get("isError"):
        return {}
    content = result.get("content")
    if not isinstance(content, list):
        return {}
    for item in content:
        if not isinstance(item, dict):
            continue
        text = item.get("text")
        if not text:
            continue
        try:
            payload = json.loads(str(text))
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    return {}


def resolve_xurl_command(command: str) -> str:
    candidates = [command, os.path.expanduser("~/.local/bin/xurl")]
    for candidate in candidates:
        if not candidate:
            continue
        if Path(candidate).exists():
            return candidate
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    return ""


def fetch_twitter_user_posts(handle: str, limit: int = DEFAULT_LIMIT, command: str = "twitter", timeout: float = 60.0) -> dict[str, Any]:
    args = [command, "user-posts", f"@{normalize_blogger_handle(handle)}", "-n", str(limit), "--json"]
    try:
        completed = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "posts": [], "backend": "twitter-cli", "error": str(exc), "command": args}
    if completed.returncode != 0:
        return {"ok": False, "posts": [], "backend": "twitter-cli", "error": completed.stderr.strip() or completed.stdout.strip(), "command": args}
    return {"ok": True, "posts": parse_twitter_posts(completed.stdout), "raw": completed.stdout, "backend": "twitter-cli", "command": args}


def parse_twitter_posts(raw: str) -> list[dict[str, Any]]:
    text = str(raw or "").strip()
    if not text:
        return []
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return parse_text_posts(text)
    return extract_post_list(payload)


def extract_post_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("posts", "tweets", "data", "items", "results"):
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
        if isinstance(value, dict):
            nested = extract_post_list(value)
            if nested:
                return nested
    return [payload] if any(key in payload for key in ("text", "full_text", "content", "id", "tweet_id")) else []


def parse_text_posts(text: str) -> list[dict[str, Any]]:
    rows = []
    for block in [item.strip() for item in text.split("\n\n") if item.strip()]:
        rows.append({"text": collapse_whitespace(block)})
    return rows


def normalize_twitter_post(post: dict[str, Any], handle: str) -> dict[str, Any]:
    text = first_text(post, ["text", "full_text", "content", "body", "note_tweet_text"])
    post_id = first_text(post, ["id", "tweet_id", "rest_id", "status_id"])
    url = first_text(post, ["url", "permalink", "link"])
    if not url and post_id:
        url = f"https://x.com/{handle}/status/{post_id}"
    created_at = first_text(post, ["created_at", "createdAt", "published_at", "date"])
    return {
        "post_id": post_id,
        "url": url,
        "text": collapse_whitespace(text),
        "created_at": created_at,
        "author": f"@{handle}",
        "raw": post,
    }


def first_text(payload: dict[str, Any], keys: list[str]) -> str:
    for key in keys:
        value = payload.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def build_x_post_source(post: dict[str, Any], handle: str) -> dict[str, Any]:
    text = str(post.get("text", ""))
    title = f"X post by @{handle}"
    if text:
        title = f"{title}: {text[:90]}".rstrip()
    return build_source_item(
        source_type="x_post",
        title=title,
        url=str(post.get("url", "")),
        content=text,
        author=f"@{handle}",
        published_at=str(post.get("created_at", "")),
        tags=["x_blogger", f"x:{handle}"],
        raw_content=json.dumps(to_jsonable(post.get("raw", post)), ensure_ascii=True, sort_keys=True),
        fetch_metadata={"channel": "x_blogger_monitor", "post_id": str(post.get("post_id", ""))},
    )


def build_blogger_digest_source(handle: str, sources: list[dict[str, Any]]) -> dict[str, Any]:
    summary = summarize_blogger_viewpoints(handle, sources)
    digest_key = digest_content_key(sources)
    return build_source_item(
        source_type="x_blogger_daily_digest",
        title=f"X blogger @{handle} daily viewpoint digest",
        url=f"https://x.com/{handle}",
        content=summary,
        author=f"@{handle}",
        tags=["x_blogger", f"x:{handle}", "blogger_digest"],
        raw_content=json.dumps({"source_ids": [source.get("source_id", "") for source in sources], "digest_key": digest_key}, sort_keys=True),
        fetch_metadata={"post_count": len(sources), "digest_key": digest_key},
    )


def summarize_blogger_viewpoints(handle: str, sources: list[dict[str, Any]]) -> str:
    bullets = []
    for source in sources[:8]:
        text = collapse_whitespace(str(source.get("content") or source.get("title") or ""))
        if text:
            bullets.append(f"- {text[:280]}")
    body = "\n".join(bullets) if bullets else "- No readable post text was captured."
    return f"Viewpoint summary for @{handle} from {len(sources)} new X post(s):\n{body}"


def build_follow_up_research_task(handle: str, analysis: dict[str, Any], account_impact: dict[str, Any]) -> dict[str, Any]:
    scope = analysis.get("instrument_scope") or {}
    primary_symbol = str(scope.get("primary_symbol", ""))
    related_symbols = [str(symbol) for symbol in scope.get("related_symbols", []) if str(symbol)]
    sector_tags = [str(tag) for tag in scope.get("sector_tags", []) if str(tag)]
    target_type = "company" if primary_symbol else "sector" if sector_tags else "portfolio"
    question = f"Verify @{handle}'s latest X posts and decide whether they change the portfolio view."
    brief = "\n\n".join(
        item
        for item in [
            str(analysis.get("viewpoint_summary", "")),
            str(account_impact.get("summary", "")),
            "Check primary sources, recent filings/news, valuation expectations, and thesis-breaking evidence before any action.",
        ]
        if item
    )
    return build_research_task(
        question=question,
        target_type=target_type,
        symbol=primary_symbol,
        sector=sector_tags[0] if sector_tags else "",
        priority="medium",
        related_symbols=related_symbols,
        research_mode="deep_research",
        deep_research_brief=brief,
    )


def with_account_impact(rationale: str, account_impact: dict[str, Any]) -> str:
    summary = str(account_impact.get("summary", ""))
    if not summary:
        return rationale
    return f"{rationale}\n\nAccount impact: {summary}".strip()


def load_plain_latest_review_payload(runs_root: str | Path) -> dict[str, Any]:
    path = Path(runs_root) / "portfolio_reviews" / "latest.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def digest_content_key(sources: list[dict[str, Any]]) -> str:
    text = "|".join(str(source.get("source_id") or source.get("content_hash") or source.get("content", "")) for source in sources)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_blogger_handle(value: str) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if text.startswith(("http://", "https://")):
        parsed = urlparse(text)
        path = parsed.path.strip("/").split("/")
        text = path[0] if path else ""
    text = text.lstrip("@").strip()
    if not text or text.lower() in {"home", "i"}:
        return ""
    return "".join(ch for ch in text if ch.isalnum() or ch == "_")
