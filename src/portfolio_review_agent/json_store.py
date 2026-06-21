from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from portfolio_review_agent.models import to_jsonable


class JsonStore:
    def __init__(self, root: str | Path = "runs") -> None:
        self.root = Path(root)

    def write_json(self, relative_path: str, payload: Any) -> Path:
        path = self.root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(to_jsonable(payload), indent=2, sort_keys=True), encoding="utf-8")
        return path

    def read_json(self, relative_path: str) -> dict[str, Any]:
        path = self.root / relative_path
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

