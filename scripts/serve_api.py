from __future__ import annotations

import argparse

from portfolio_review_agent.api_server import run


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve Portfolio Review Agent API and UI.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args()
    run(args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

