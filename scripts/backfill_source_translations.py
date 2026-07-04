from __future__ import annotations

import argparse
import json
from pathlib import Path

from portfolio_review_agent.models import to_jsonable
from portfolio_review_agent.source_translation import attach_zh_translation


def main() -> int:
    parser = argparse.ArgumentParser(description="Backfill zh-CN translations for English source records.")
    parser.add_argument("--source-root", default="runs/sources")
    args = parser.parse_args()

    root = Path(args.source_root)
    updated = 0
    scanned = 0
    for path in sorted(root.glob("*.json")):
        scanned += 1
        try:
            source = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        before = json.dumps(source.get("translations", {}), sort_keys=True, ensure_ascii=False)
        attach_zh_translation(source)
        after = json.dumps(source.get("translations", {}), sort_keys=True, ensure_ascii=False)
        if after != before:
            path.write_text(json.dumps(to_jsonable(source), indent=2, sort_keys=True, ensure_ascii=False), encoding="utf-8")
            updated += 1
    print(json.dumps({"scanned": scanned, "updated": updated}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
