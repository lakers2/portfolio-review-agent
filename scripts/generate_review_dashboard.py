from __future__ import annotations

import argparse
from pathlib import Path

from portfolio_review_agent.review_app import render_review_app


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate static Portfolio Review Agent dashboard shell.")
    parser.add_argument("--out", default="runs/review_dashboard.html")
    args = parser.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_review_app(), encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

