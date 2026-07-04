from __future__ import annotations

import plistlib
from pathlib import Path
from typing import Any

from portfolio_review_agent.jiuge_observation import DEFAULT_JIUGE_SCHEDULE


def build_daily_cycle_command(project_root: str | Path) -> list[str]:
    project = Path(project_root)
    return [
        str(project / ".venv" / "bin" / "python"),
        str(project / "scripts" / "run_daily_cycle.py"),
        "--account-mode",
        "real_readonly_moomoo",
    ]


def build_auto_dream_command(project_root: str | Path) -> list[str]:
    project = Path(project_root)
    return [
        str(project / ".venv" / "bin" / "python"),
        str(project / "scripts" / "run_auto_dream.py"),
    ]


def build_jiuge_observation_command(project_root: str | Path) -> list[str]:
    project = Path(project_root)
    return [
        str(project / ".venv" / "bin" / "python"),
        str(project / "scripts" / "run_jiuge_observation_capture.py"),
    ]


def build_api_server_command(project_root: str | Path, host: str = "127.0.0.1", port: int = 8090) -> list[str]:
    project = Path(project_root)
    return [
        str(project / ".venv" / "bin" / "python"),
        str(project / "scripts" / "serve_api.py"),
        "--host",
        host,
        "--port",
        str(port),
    ]


def build_x_blogger_monitor_command(
    project_root: str | Path,
    blogger: str = "https://x.com/aleabitoreddit",
    twitter_command: str = "twitter",
    x_backend: str = "x-mcp",
    xurl_command: str = "xurl",
) -> list[str]:
    project = Path(project_root)
    return [
        str(project / ".venv" / "bin" / "python"),
        str(project / "scripts" / "run_x_blogger_monitor.py"),
        "--blogger",
        blogger,
        "--x-backend",
        x_backend,
        "--xurl-command",
        xurl_command,
        "--twitter-command",
        twitter_command,
    ]


def build_launchd_plan(project_root: str | Path, hour: int = 7, minute: int = 30) -> dict[str, Any]:
    project = Path(project_root)
    return {
        "label": "com.portfolio-review-agent.daily",
        "project_root": str(project),
        "command": build_daily_cycle_command(project),
        "schedule": {"hour": hour, "minute": minute},
        "requires_user_install": True,
        "live_trading": "forbidden",
        "note": "Default behavior is plan-only. Use --write-plist to create an auditable plist file.",
    }


def build_auto_dream_launchd_plan(project_root: str | Path, hour: int = 3, minute: int = 0) -> dict[str, Any]:
    project = Path(project_root)
    return {
        "label": "com.portfolio-review-agent.auto-dream",
        "project_root": str(project),
        "command": build_auto_dream_command(project),
        "schedule": {"hour": hour, "minute": minute},
        "requires_user_install": True,
        "live_trading": "forbidden",
        "note": "AutoDream is a once-daily system organizer. Default schedule is 03:00 local time.",
    }


def build_jiuge_observation_launchd_plan(
    project_root: str | Path,
    schedule: list[dict[str, int]] | None = None,
) -> dict[str, Any]:
    project = Path(project_root)
    return {
        "label": "com.portfolio-review-agent.jiuge-observation",
        "project_root": str(project),
        "command": build_jiuge_observation_command(project),
        "schedule": schedule or DEFAULT_JIUGE_SCHEDULE,
        "requires_user_install": True,
        "live_trading": "forbidden",
        "note": "Imports new Jiuge long-screenshot observations and skips duplicates by content hash.",
    }


def build_api_server_launchd_plan(
    project_root: str | Path,
    host: str = "127.0.0.1",
    port: int = 8090,
) -> dict[str, Any]:
    project = Path(project_root)
    return {
        "label": "com.portfolio-review-agent.api-server",
        "project_root": str(project),
        "command": build_api_server_command(project, host=host, port=port),
        "schedule": {"hour": 0, "minute": 0},
        "requires_user_install": True,
        "live_trading": "forbidden",
        "note": "Runs the local Portfolio Review Agent API and dashboard. Loaded launchd jobs use RunAtLoad.",
        "run_at_load": True,
    }


def build_x_blogger_monitor_launchd_plan(
    project_root: str | Path,
    hour: int = 7,
    minute: int = 0,
    blogger: str = "https://x.com/aleabitoreddit",
    twitter_command: str = "twitter",
    x_backend: str = "x-mcp",
    xurl_command: str = "xurl",
) -> dict[str, Any]:
    project = Path(project_root)
    return {
        "label": "com.portfolio-review-agent.x-blogger-monitor",
        "project_root": str(project),
        "command": build_x_blogger_monitor_command(project, blogger, twitter_command, x_backend, xurl_command),
        "schedule": {"hour": hour, "minute": minute},
        "requires_user_install": True,
        "live_trading": "forbidden",
        "note": "Fetches tracked X blogger posts with official X MCP by default. twitter-cli remains a compatibility fallback when selected.",
    }


def build_launchd_plist(plan: dict[str, Any]) -> dict[str, Any]:
    project = Path(str(plan["project_root"]))
    logs = project / "runs" / "logs"
    label_tail = str(plan["label"]).split(".")[-1]
    return {
        "Label": str(plan["label"]),
        "ProgramArguments": [str(item) for item in plan["command"]],
        "StartCalendarInterval": build_start_calendar_interval(plan["schedule"]),
        "WorkingDirectory": str(project),
        "StandardOutPath": str(logs / f"{label_tail}.out.log"),
        "StandardErrorPath": str(logs / f"{label_tail}.err.log"),
        "RunAtLoad": bool(plan.get("run_at_load", False)),
    }


def build_start_calendar_interval(schedule: Any) -> dict[str, int] | list[dict[str, int]]:
    if isinstance(schedule, list):
        return [{"Hour": int(item["hour"]), "Minute": int(item["minute"])} for item in schedule]
    return {"Hour": int(schedule["hour"]), "Minute": int(schedule["minute"])}


def write_launchd_plist(plan: dict[str, Any], output: str | Path | None = None) -> Path:
    project = Path(str(plan["project_root"]))
    path = Path(output) if output else project / "runs" / "launchd" / f"{plan['label']}.plist"
    path.parent.mkdir(parents=True, exist_ok=True)
    plist = build_launchd_plist(plan)
    path.write_bytes(plistlib.dumps(plist, sort_keys=True))
    return path
