from __future__ import annotations

import plistlib
from pathlib import Path
from typing import Any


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


def build_launchd_plist(plan: dict[str, Any]) -> dict[str, Any]:
    project = Path(str(plan["project_root"]))
    logs = project / "runs" / "logs"
    label_tail = str(plan["label"]).split(".")[-1]
    return {
        "Label": str(plan["label"]),
        "ProgramArguments": [str(item) for item in plan["command"]],
        "StartCalendarInterval": {
            "Hour": int(plan["schedule"]["hour"]),
            "Minute": int(plan["schedule"]["minute"]),
        },
        "WorkingDirectory": str(project),
        "StandardOutPath": str(logs / f"{label_tail}.out.log"),
        "StandardErrorPath": str(logs / f"{label_tail}.err.log"),
        "RunAtLoad": False,
    }


def write_launchd_plist(plan: dict[str, Any], output: str | Path | None = None) -> Path:
    project = Path(str(plan["project_root"]))
    path = Path(output) if output else project / "runs" / "launchd" / f"{plan['label']}.plist"
    path.parent.mkdir(parents=True, exist_ok=True)
    plist = build_launchd_plist(plan)
    path.write_bytes(plistlib.dumps(plist, sort_keys=True))
    return path
