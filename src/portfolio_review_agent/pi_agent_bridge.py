from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any


def run_pi_agent_chat(
    question: str,
    context: dict[str, Any],
    *,
    repo_root: str | Path | None = None,
    timeout_seconds: int = 60,
) -> dict[str, Any] | None:
    if os.environ.get("PORTFOLIO_REVIEW_PI_AGENT", "auto").lower() in {"0", "false", "off"}:
        return None
    if not os.environ.get("MOONSHOT_API_KEY"):
        return None

    root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
    agent_root = root / "pi_agent"
    script = agent_root / "src" / "agent.mjs"
    if not script.exists() or not (agent_root / "node_modules").exists():
        return None

    payload = json.dumps({"question": question, "context": context}, ensure_ascii=False)
    try:
        completed = subprocess.run(
            ["node", str(script)],
            input=payload,
            text=True,
            cwd=str(agent_root),
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
            env=os.environ.copy(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None

    if completed.returncode != 0:
        return None
    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return None
    if not isinstance(result, dict) or not result.get("answer"):
        return None
    return result

