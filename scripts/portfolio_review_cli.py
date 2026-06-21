from __future__ import annotations

import argparse
import json
from pathlib import Path

from portfolio_review_agent.deep_research_automation import (
    build_deep_research_operator_state,
    claim_next_deep_research_operator_package,
)
from portfolio_review_agent.deep_research_runs import (
    build_operator_package,
    list_deep_research_runs,
    load_deep_research_run,
    write_operator_package,
)
from portfolio_review_agent.models import to_jsonable
from portfolio_review_agent.api_server import PortfolioReviewApi
from portfolio_review_agent.portfolio_review import summarize_reviews
from portfolio_review_agent.thesis import load_thesis_registry, mark_thesis_reviewed, upsert_thesis


def main() -> int:
    parser = argparse.ArgumentParser(description="Portfolio Review Agent CLI.")
    sub = parser.add_subparsers(dest="command", required=True)
    review = sub.add_parser("review")
    review.add_argument("action", choices=["summary"])
    thesis = sub.add_parser("thesis")
    thesis.add_argument("action", choices=["list", "show", "upsert", "review"])
    thesis.add_argument("symbol", nargs="?")
    thesis.add_argument("--registry", default="data/thesis_registry.json")
    thesis.add_argument("--why-hold", default="")
    thesis.add_argument("--role", default="unspecified")
    thesis.add_argument("--time-horizon", default="")
    thesis.add_argument("--business-story", default="")
    thesis.add_argument("--status", default="active")
    thesis.add_argument("--base-case", action="append")
    thesis.add_argument("--bear-case", action="append")
    thesis.add_argument("--invalidation", action="append")
    thesis.add_argument("--review-frequency", default="")
    thesis.add_argument("--source-ref", action="append")
    deep = sub.add_parser("deep-research")
    deep.add_argument("action", choices=["list", "show", "export-package", "ingest-result", "claim-next", "operator-state"])
    deep.add_argument("run_id", nargs="?")
    deep.add_argument("--runs-root", default="runs")
    deep.add_argument("--api-base", default="http://127.0.0.1:8090")
    deep.add_argument("--result-json", default="")
    deep.add_argument("--thesis-registry", default="data/thesis_registry.json")
    args = parser.parse_args()

    if args.command == "review":
        print(json.dumps(summarize_reviews(), indent=2, sort_keys=True))
        return 0
    if args.command == "thesis":
        registry = load_thesis_registry(args.registry)
        if args.action == "list":
            print(json.dumps({"theses": [to_jsonable(item) for item in registry.values()]}, indent=2, sort_keys=True))
            return 0
        if not args.symbol:
            print(json.dumps({"error": "SYMBOL_REQUIRED"}, indent=2))
            return 1
        symbol = args.symbol.upper()
        normalized = symbol if symbol.startswith("US.") else f"US.{symbol}"
        if args.action == "upsert":
            if not args.why_hold:
                print(json.dumps({"error": "WHY_HOLD_REQUIRED"}, indent=2))
                return 1
            record = upsert_thesis(
                normalized,
                why_hold=args.why_hold,
                path=args.registry,
                role=args.role,
                time_horizon=args.time_horizon,
                business_story=args.business_story,
                status=args.status,
                base_case=args.base_case,
                bear_case=args.bear_case,
                invalidation=args.invalidation,
                review_frequency=args.review_frequency,
                source_refs=args.source_ref,
            )
            print(json.dumps(to_jsonable(record), indent=2, sort_keys=True))
            return 0
        if args.action == "review":
            try:
                record = mark_thesis_reviewed(normalized, args.registry)
            except KeyError:
                print(json.dumps({"error": "THESIS_NOT_FOUND", "symbol": normalized}, indent=2))
                return 1
            print(json.dumps(to_jsonable(record), indent=2, sort_keys=True))
            return 0
        record = registry.get(normalized)
        if not record:
            print(json.dumps({"error": "THESIS_NOT_FOUND", "symbol": normalized}, indent=2))
            return 1
        print(json.dumps(to_jsonable(record), indent=2, sort_keys=True))
        return 0
    if args.command == "deep-research":
        runs_root = Path(args.runs_root)
        if args.action == "list":
            print(
                json.dumps(
                    {"deep_research_runs": list_deep_research_runs(runs_root / "deep_research_runs")},
                    indent=2,
                    sort_keys=True,
                )
            )
            return 0
        if args.action == "claim-next":
            print(
                json.dumps(
                    claim_next_deep_research_operator_package(
                        runs_root=runs_root,
                        api_base=args.api_base,
                    ),
                    indent=2,
                    sort_keys=True,
                )
            )
            return 0
        if args.action == "operator-state":
            print(
                json.dumps(
                    {"deep_research_operator_state": build_deep_research_operator_state(runs_root)},
                    indent=2,
                    sort_keys=True,
                )
            )
            return 0
        if not args.run_id:
            print(json.dumps({"error": "RUN_ID_REQUIRED"}, indent=2))
            return 1
        run = load_deep_research_run(args.run_id, runs_root / "deep_research_runs")
        if not run:
            print(json.dumps({"error": "DEEP_RESEARCH_RUN_NOT_FOUND", "run_id": args.run_id}, indent=2))
            return 1
        if args.action == "show":
            print(
                json.dumps(
                    {"deep_research_run": run, "operator_package": build_operator_package(run, api_base=args.api_base)},
                    indent=2,
                    sort_keys=True,
                )
            )
            return 0
        if args.action == "ingest-result":
            if not args.result_json:
                print(json.dumps({"error": "RESULT_JSON_REQUIRED"}, indent=2))
                return 1
            result_path = Path(args.result_json)
            if not result_path.exists():
                print(json.dumps({"error": "RESULT_JSON_NOT_FOUND", "path": str(result_path)}, indent=2))
                return 1
            payload = json.loads(result_path.read_text(encoding="utf-8"))
            payload["run_id"] = str(run.get("run_id", ""))
            payload["task_id"] = str(run.get("task_id", ""))
            api = PortfolioReviewApi(runs_root=str(runs_root), thesis_registry_path=args.thesis_registry)
            status, result = api.post("/v1/portfolio-review/research-tasks/deep-research-results", payload)
            print(json.dumps({"status": status, "result": result}, indent=2, sort_keys=True))
            return 0 if status == 200 else 1
        paths = write_operator_package(
            run,
            runs_root / "deep_research_operator_packages",
            api_base=args.api_base,
        )
        print(json.dumps({"deep_research_run": run, "operator_package_paths": paths}, indent=2, sort_keys=True))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
