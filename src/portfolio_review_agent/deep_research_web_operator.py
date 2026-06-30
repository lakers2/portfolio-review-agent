from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Any


def run_web_gpt_deep_research_operator(
    api_base: str = "http://127.0.0.1:8090",
    *,
    dry_run: bool = False,
    wait_for_result: bool = False,
    timeout_seconds: int = 180,
    chrome_plugin_root: str = "",
) -> dict[str, Any]:
    root = Path(__file__).resolve().parents[2]
    script = root / "scripts" / "web_gpt_deep_research_operator.mjs"
    args = ["node", str(script), "--api-base", str(api_base)]
    if dry_run:
        args.append("--dry-run")
    if wait_for_result:
        args.append("--wait")
    if chrome_plugin_root:
        args.extend(["--chrome-plugin-root", chrome_plugin_root])
    try:
        completed = subprocess.run(
            args,
            cwd=str(root),
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {
            "submitted": False,
            "status": "failed",
            "error": str(exc),
            "live_trading": "forbidden",
        }
    if completed.returncode != 0:
        return {
            "submitted": False,
            "status": "failed",
            "error": (completed.stderr or completed.stdout or "").strip()[-2000:],
            "live_trading": "forbidden",
        }
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return {
            "submitted": False,
            "status": "failed",
            "error": completed.stdout.strip()[-2000:],
            "live_trading": "forbidden",
        }
    if isinstance(payload, dict):
        payload.setdefault("live_trading", "forbidden")
        payload.setdefault("status", "submitted" if payload.get("submitted") else "not_submitted")
        return payload
    return {
        "submitted": False,
        "status": "failed",
        "error": "operator returned non-object JSON",
        "live_trading": "forbidden",
    }
