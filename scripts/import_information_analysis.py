from __future__ import annotations

import argparse
import json

from portfolio_review_agent.information_import import build_information_analysis, write_information_analysis


def main() -> int:
    parser = argparse.ArgumentParser(description="Import a manual information analysis for portfolio review.")
    parser.add_argument("--summary", required=True)
    parser.add_argument("--primary-symbol", default="")
    parser.add_argument("--related-symbol", action="append")
    parser.add_argument("--sector-tag", action="append")
    parser.add_argument(
        "--impact-direction",
        default="neutral",
        choices=["supports_thesis", "weakens_thesis", "contradicts_thesis", "neutral"],
    )
    parser.add_argument("--confidence", default="unknown", choices=["high", "medium", "low", "unknown"])
    parser.add_argument("--source-type", default="manual_note")
    parser.add_argument("--source-ref", default="")
    parser.add_argument("--output-root", default="runs/information_analyses")
    args = parser.parse_args()

    analysis = build_information_analysis(
        summary=args.summary,
        primary_symbol=args.primary_symbol,
        related_symbols=args.related_symbol,
        sector_tags=args.sector_tag,
        impact_direction=args.impact_direction,
        confidence=args.confidence,
        source_type=args.source_type,
        source_ref=args.source_ref,
    )
    path = write_information_analysis(analysis, args.output_root)
    print(json.dumps({"analysis": analysis, "path": str(path)}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
