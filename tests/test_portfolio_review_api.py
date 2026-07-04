import json
import plistlib
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote
from unittest.mock import patch

from portfolio_review_agent.api_server import (
    PortfolioReviewApi,
    normalize_discussion_url,
    open_discussion_context_in_chrome,
)
from portfolio_review_agent.deep_research_inbox import process_deep_research_results_inbox
from portfolio_review_agent.launchd import build_launchd_plist, build_x_blogger_monitor_launchd_plan
from portfolio_review_agent.market_data import UnconfiguredMarketDataAdapter
from portfolio_review_agent.models import AccountMode, AccountSnapshot, AssetClass, PortfolioSnapshot, Position
from portfolio_review_agent.portfolio_review import build_portfolio_review, write_review_artifacts


class PortfolioReviewApiTest(unittest.TestCase):
    def test_health_and_empty_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir)

            status, health = api.get("/v1/portfolio-review/health")
            self.assertEqual(status, 200)
            self.assertEqual(health["live_trading"], "forbidden")

            status, summary = api.get("/v1/portfolio-review/reviews/summary")
            self.assertEqual(status, 200)
            self.assertEqual(summary["reviews"], 0)

    def test_daily_performance_summarizes_account_curve_and_contributors(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "ledger" / "portfolio_snapshots"
            root.mkdir(parents=True)
            write_snapshot(
                root / "acct_2026-06-11T15:00:00Z.json",
                "2026-06-11T15:00:00Z",
                total_assets=10000,
                cash=1000,
                positions=[
                    snapshot_position("US.NVDA", 10, 100, 1000),
                    snapshot_position("US.AAPL", 20, 100, 2000),
                ],
            )
            write_snapshot(
                root / "acct_2026-06-12T14:00:00Z.json",
                "2026-06-12T14:00:00Z",
                total_assets=15600,
                cash=-4100,
                positions=[
                    snapshot_position("US.NVDA", 10, 120, 1200, today_pl=200),
                    snapshot_position("US.AAPL", 10, 90, 900, today_pl=-100),
                    snapshot_position("US.TSLA", 50, 100, 5000, today_pl=0),
                ],
            )
            write_snapshot(
                root / "acct_no_data_sync.json",
                "2026-06-12T15:00:00Z",
                total_assets=0,
                cash=0,
                positions=[],
                status="no_data",
            )
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, payload = api.get("/v1/portfolio-review/daily-performance")

            daily = payload["daily_performance"]
            latest = daily["days"][-1]
            self.assertEqual(status, 200)
            self.assertEqual(daily["market_timezone"], "America/New_York")
            self.assertEqual(daily["day_count"], 2)
            self.assertTrue(daily["days"][0]["is_baseline"])
            self.assertEqual(daily["chart_points"][0]["snapshot_timing"], "intraday")
            self.assertEqual(daily["summary"]["latest_total_assets"], 15600)
            self.assertEqual(latest["total_delta"], 5600)
            self.assertEqual(latest["cash_delta"], -5100)
            self.assertEqual(latest["reconciliation"]["account_delta"], 5600)
            self.assertIn("US.NVDA", latest["ai_summary"])
            self.assertIn("基准", daily["days"][0]["ai_summary"])
            self.assertEqual(latest["top_contributors"][0]["symbol"], "US.NVDA")
            self.assertEqual(latest["top_contributors"][0]["pnl_contribution"], 200)
            self.assertEqual(latest["top_detractors"][0]["symbol"], "US.AAPL")
            self.assertEqual(latest["top_detractors"][0]["pnl_contribution"], -100)
            self.assertEqual(latest["top_detractors"][0]["reason"], "size_and_price_changed")
            self.assertNotIn("US.TSLA", [item["symbol"] for item in latest["top_contributors"]])
            self.assertEqual(latest["trade_activity"][0]["symbol"], "US.TSLA")
            self.assertEqual(latest["trade_activity"][0]["trade_notional_delta"], 5000)
            self.assertIn("现金变化", latest["review_note"])

    def test_user_memory_and_auto_dream_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir)

            status_create, created = api.post(
                "/v1/portfolio-review/user-memory",
                {
                    "category": "guardrail",
                    "text": "Do not frame recommendations as day-trading instructions.",
                    "source_type": "manual",
                    "confidence": "high",
                },
            )
            status_memory, memory = api.get("/v1/portfolio-review/user-memory")
            status_dream, dream = api.post("/v1/portfolio-review/auto-dream/run", {})
            status_latest, latest = api.get("/v1/portfolio-review/auto-dream")

            self.assertEqual(status_create, 200)
            self.assertEqual(created["user_memory"]["profile"]["profile_confidence"], "low")
            self.assertEqual(status_memory, 200)
            self.assertEqual(memory["user_memory"]["memory_entries"][0]["category"], "guardrail")
            self.assertEqual(status_dream, 200)
            self.assertEqual(dream["auto_dream"]["live_trading"], "forbidden")
            self.assertEqual(status_latest, 200)
            self.assertEqual(latest["auto_dream"]["dream_id"], dream["auto_dream"]["dream_id"])

    def test_x_blogger_tracking_endpoint_lists_configured_bloggers(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            plist_path = root / "launchd" / "com.portfolio-review-agent.x-blogger-monitor.plist"
            plist_path.parent.mkdir(parents=True)
            plan = build_x_blogger_monitor_launchd_plan(tmpdir, blogger="https://x.com/aleabitoreddit")
            plist_path.write_bytes(plistlib.dumps(build_launchd_plist(plan), sort_keys=True))
            (root / "x_blogger_monitor").mkdir()
            (root / "x_blogger_monitor" / "latest.json").write_text(
                json.dumps(
                    {
                        "run_id": "xmon_test",
                        "created_at": "2026-06-29T07:00:00Z",
                        "status": "completed",
                        "bloggers": [{"handle": "aleabitoreddit", "status": "completed", "new_posts": 2}],
                    }
                ),
                encoding="utf-8",
            )
            api = PortfolioReviewApi(runs_root=tmpdir)

            status, payload = api.get("/v1/portfolio-review/x-bloggers")

            self.assertEqual(status, 200)
            tracking = payload["x_blogger_tracking"]
            self.assertEqual(tracking["count"], 1)
            self.assertEqual(tracking["bloggers"][0]["handle"], "aleabitoreddit")
            self.assertEqual(tracking["bloggers"][0]["new_posts"], 2)

    def test_discussion_context_helper_copies_and_opens_chrome(self) -> None:
        calls = []

        def fake_run(args, **kwargs):
            calls.append((args, kwargs))

        with patch("portfolio_review_agent.api_server.sys.platform", "darwin"):
            result = open_discussion_context_in_chrome("discussion context", run_command=fake_run)

        self.assertTrue(result["copied_to_clipboard"])
        self.assertTrue(result["opened_in_chrome"])
        self.assertEqual(result["live_trading"], "forbidden")
        self.assertEqual(calls[0][0], ["pbcopy"])
        self.assertEqual(calls[0][1]["input"], b"discussion context")
        self.assertIn("Google Chrome", calls[1][0])
        self.assertIn("https://chatgpt.com/", calls[1][0])

    def test_discussion_context_endpoint_requires_prompt(self) -> None:
        api = PortfolioReviewApi()

        status, payload = api.post("/v1/portfolio-review/discussion/open-chrome", {"prompt": ""})

        self.assertEqual(status, 400)
        self.assertEqual(payload["error"]["code"], "INVALID_DISCUSSION_PROMPT")

    def test_discussion_url_is_limited_to_chatgpt(self) -> None:
        self.assertEqual(normalize_discussion_url("javascript:alert(1)"), "https://chatgpt.com/")
        self.assertEqual(normalize_discussion_url("https://chatgpt.com/c/123"), "https://chatgpt.com/c/123")

    def test_run_review_writes_degraded_artifact_when_broker_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir)

            status, payload = api.post(
                "/v1/portfolio-review/reviews/run",
                {"broker": "unsupported", "host": "127.0.0.1", "port": 1, "account_mode": "real_readonly_moomoo"},
            )

            self.assertEqual(status, 200)
            self.assertEqual(payload["review"]["live_trading"], "forbidden")
            self.assertEqual(payload["review"]["status"], "no_data")
            self.assertIn("review", payload["artifacts"])

    def test_run_review_routes_suggested_actions_to_investment_suggestions(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            thesis_path = Path(tmpdir) / "thesis.json"
            thesis_path.write_text(
                json.dumps(
                    {
                        "theses": [
                            {
                                "symbol": "US.NVDA",
                                "why_hold": "AI data center growth.",
                                "last_reviewed_at": "2026-06-12T00:00:00Z",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            snapshot = PortfolioSnapshot(
                account=AccountSnapshot(
                    snapshot_id="acct_review_suggestion",
                    broker="moomoo",
                    account_id="12***89",
                    account_mode=AccountMode.REAL_READONLY_MOOMOO,
                    currency="USD",
                    cash=1000,
                    buying_power=1000,
                    total_assets=10000,
                    market_value=9000,
                    captured_at="2026-06-12T00:00:00Z",
                ),
                positions=[Position("US.NVDA", AssetClass.EQUITY, 10, 100, 250, 2500)],
            )
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            with patch(
                "portfolio_review_agent.api_server.sync_portfolio_snapshot",
                return_value={"snapshot": snapshot, "paths": {}},
            ):
                status, payload = api.post(
                    "/v1/portfolio-review/reviews/run",
                    {"broker": "moomoo", "account_mode": "real_readonly_moomoo"},
                )
            status_suggestions, suggestions = api.get("/v1/portfolio-review/investment-suggestions")

            self.assertEqual(status, 200)
            self.assertGreater(len(payload["review"]["suggested_actions"]), 0)
            self.assertEqual(len(payload["investment_suggestion_paths"]), len(payload["review"]["suggested_actions"]))
            self.assertEqual(status_suggestions, 200)
            self.assertEqual(suggestions["investment_suggestions"][0]["source_origin"], "account_review")
            self.assertEqual(suggestions["investment_suggestions"][0]["account_scope"], "account_review")
            self.assertEqual(suggestions["investment_suggestions"][0]["live_trading"], "forbidden")
            self.assertNotEqual(suggestions["investment_suggestions"][0]["suggestion_type"], "update_thesis")

    def test_trade_change_backlog_survives_repeated_refresh_until_journaled(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            previous_snapshot = PortfolioSnapshot(
                account=AccountSnapshot(
                    snapshot_id="snap_previous",
                    broker="moomoo",
                    account_id="12***89",
                    account_mode=AccountMode.REAL_READONLY_MOOMOO,
                    currency="USD",
                    cash=1000,
                    buying_power=1000,
                    total_assets=10000,
                    market_value=9000,
                    captured_at="2026-06-12T00:00:00Z",
                ),
                positions=[Position("US.NVDA", AssetClass.EQUITY, 1, 100, 250, 250)],
            )
            current_snapshot = PortfolioSnapshot(
                account=previous_snapshot.account,
                positions=[Position("US.NVDA", AssetClass.EQUITY, 2, 100, 250, 500)],
            )
            previous_review = build_portfolio_review(previous_snapshot)
            write_review_artifacts(previous_review, Path(tmpdir) / "portfolio_reviews")
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            with patch(
                "portfolio_review_agent.api_server.sync_portfolio_snapshot",
                return_value={"snapshot": current_snapshot, "paths": {}},
            ):
                status_first, first = api.post(
                    "/v1/portfolio-review/reviews/run",
                    {"broker": "moomoo", "account_mode": "real_readonly_moomoo"},
                )
                status_second, second = api.post(
                    "/v1/portfolio-review/reviews/run",
                    {"broker": "moomoo", "account_mode": "real_readonly_moomoo"},
                )

            status_backlog, backlog = api.get("/v1/portfolio-review/trade-change-backlog")
            change = backlog["trade_change_backlog"][0]
            status_journal, journal = api.post(
                "/v1/portfolio-review/trade-journal",
                {
                    "symbol": "NVDA",
                    "action": "add",
                    "user_rationale": "Added because thesis still looks intact.",
                    "source_ref": change["change_id"],
                    "status": "recorded",
                },
            )
            status_after, after = api.get("/v1/portfolio-review/trade-change-backlog")

            self.assertEqual(status_first, 200)
            self.assertEqual(first["trade_change_backlog"][0]["change_type"], "increased")
            self.assertEqual(status_second, 200)
            self.assertEqual(second["review"]["position_changes"], [])
            self.assertEqual(status_backlog, 200)
            self.assertEqual(len(backlog["trade_change_backlog"]), 1)
            self.assertEqual(status_journal, 200)
            self.assertEqual(journal["trade_journal_entry"]["source_refs"], [change["change_id"]])
            self.assertEqual(status_after, 200)
            self.assertEqual(after["trade_change_backlog"], [])

    def test_run_review_does_not_route_missing_thesis_backlog_to_investment_suggestions(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = PortfolioSnapshot(
                account=AccountSnapshot(
                    snapshot_id="acct_review_missing_thesis",
                    broker="moomoo",
                    account_id="12***89",
                    account_mode=AccountMode.REAL_READONLY_MOOMOO,
                    currency="USD",
                    cash=1000,
                    buying_power=1000,
                    total_assets=10000,
                    market_value=9000,
                    captured_at="2026-06-12T00:00:00Z",
                ),
                positions=[Position("US.NVDA", AssetClass.EQUITY, 1, 100, 100, 100)],
            )
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            with patch(
                "portfolio_review_agent.api_server.sync_portfolio_snapshot",
                return_value={"snapshot": snapshot, "paths": {}},
            ):
                status, payload = api.post(
                    "/v1/portfolio-review/reviews/run",
                    {"broker": "moomoo", "account_mode": "real_readonly_moomoo"},
                )
            status_suggestions, suggestions = api.get("/v1/portfolio-review/investment-suggestions")

            self.assertEqual(status, 200)
            self.assertTrue(any(action["action_type"] == "update_thesis" for action in payload["review"]["suggested_actions"]))
            self.assertEqual(payload["investment_suggestion_paths"], [])
            self.assertEqual(status_suggestions, 200)
            self.assertEqual(suggestions["investment_suggestions"], [])

    def test_review_complete_records_decision(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = PortfolioSnapshot(
                account=AccountSnapshot(
                    snapshot_id="acct_test",
                    broker="moomoo",
                    account_id="12***89",
                    account_mode=AccountMode.REAL_READONLY_MOOMOO,
                    currency="USD",
                    cash=1000,
                    buying_power=1000,
                    total_assets=10000,
                    market_value=9000,
                    captured_at="2026-06-12T00:00:00Z",
                ),
                positions=[Position("US.NVDA", AssetClass.EQUITY, 10, 100, 250, 2500)],
            )
            review = build_portfolio_review(snapshot)
            write_review_artifacts(review, Path(tmpdir) / "portfolio_reviews")
            api = PortfolioReviewApi(runs_root=tmpdir)

            status, completed = api.post(
                "/v1/portfolio-review/reviews/complete",
                {"review_id": review.review_id, "note": "Reviewed concentration warning."},
            )
            status_list, completions = api.get("/v1/portfolio-review/review-completions")
            status_decisions, decisions = api.get("/v1/portfolio-review/decision-log")

            self.assertEqual(status, 200)
            self.assertEqual(completed["review_completion"]["entity_type"], "portfolio_review")
            self.assertEqual(completed["review_completion"]["decision"], "completed")
            self.assertEqual(status_list, 200)
            self.assertEqual(completions["review_completions"][0]["entity_id"], review.review_id)
            self.assertEqual(status_decisions, 200)
            self.assertEqual(decisions["decision_log"][0]["note"], "Reviewed concentration warning.")

    def test_ai_chat_answers_with_portfolio_and_recent_information_context(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = PortfolioSnapshot(
                account=AccountSnapshot(
                    snapshot_id="acct_ai_chat",
                    broker="moomoo",
                    account_id="12***89",
                    account_mode=AccountMode.REAL_READONLY_MOOMOO,
                    currency="USD",
                    cash=1000,
                    buying_power=1000,
                    total_assets=10000,
                    market_value=9000,
                    captured_at="2026-06-12T00:00:00Z",
                ),
                positions=[Position("US.NVDA", AssetClass.EQUITY, 10, 100, 250, 2500)],
            )
            review = build_portfolio_review(snapshot)
            write_review_artifacts(review, Path(tmpdir) / "portfolio_reviews")
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            api.post(
                "/v1/portfolio-review/information",
                {
                    "summary": "AI accelerator demand remains strong.",
                    "primary_symbol": "NVDA",
                    "sector_tag": "semiconductors_ai",
                    "impact_direction": "supports_thesis",
                    "confidence": "medium",
                },
            )

            missing_status, missing = api.post("/v1/portfolio-review/ai-chat", {})
            status, payload = api.post("/v1/portfolio-review/ai-chat", {"question": "NVDA 最近信息和风险怎么看？"})

            chat = payload["ai_chat"]
            self.assertEqual(missing_status, 400)
            self.assertEqual(missing["error"]["code"], "INVALID_AI_CHAT")
            self.assertEqual(status, 200)
            self.assertEqual(chat["live_trading"], "forbidden")
            self.assertIn("US.NVDA", chat["context"]["matched_symbols"])
            self.assertIn("AI accelerator demand remains strong.", chat["answer"])
            self.assertIn("当前复盘", chat["answer"])

    def test_thesis_upsert_and_show(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, created = api.post(
                "/v1/portfolio-review/thesis",
                {
                    "symbol": "NVDA",
                    "why_hold": "AI data center growth.",
                    "role": "core",
                    "base_case": ["Demand remains resilient."],
                    "bear_case": "Export controls tighten.",
                    "invalidation": ["Gross margin trend breaks."],
                    "source_ref": "advisor_note",
                },
            )
            status_show, shown = api.get("/v1/portfolio-review/thesis/NVDA")

            self.assertEqual(status, 200)
            self.assertEqual(created["symbol"], "US.NVDA")
            self.assertEqual(created["base_case"], ["Demand remains resilient."])
            self.assertEqual(created["bear_case"], ["Export controls tighten."])
            self.assertEqual(created["source_refs"], ["advisor_note"])
            self.assertEqual(status_show, 200)
            self.assertEqual(shown["role"], "core")

    def test_information_import_and_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, created = api.post(
                "/v1/portfolio-review/information",
                {
                    "summary": "AI demand remains strong.",
                    "primary_symbol": "NVDA",
                    "related_symbol": "SMH",
                    "sector_tag": "semiconductors_ai",
                    "impact_direction": "supports_thesis",
                    "confidence": "medium",
                },
            )
            status_list, listed = api.get("/v1/portfolio-review/information")

            self.assertEqual(status, 200)
            self.assertEqual(created["analysis"]["instrument_scope"]["primary_symbol"], "US.NVDA")
            self.assertEqual(created["evidence"]["symbol"], "US.NVDA")
            self.assertEqual(created["evidence"]["status"], "new")
            self.assertIn("thesis_support", created["evidence"]["classification_tags"])
            self.assertEqual(created["company_summary"]["symbol"], "US.NVDA")
            self.assertEqual(created["company_summary"]["version"], 1)
            self.assertIn("Demand and revenue growth", created["company_summary"]["key_variables"])
            self.assertEqual(created["company_summary"]["latest_information"], ["AI demand remains strong."])
            self.assertEqual(created["theme_summaries"][0]["theme"], "semiconductors_ai")
            self.assertEqual(created["theme_summaries"][0]["version"], 1)
            self.assertIn("Theme demand and revenue growth", created["theme_summaries"][0]["key_variables"])
            self.assertEqual(created["investment_suggestion"]["suggestion_type"], "add")
            self.assertEqual(created["investment_suggestion"]["source_origin"], "direct_user_information")
            self.assertEqual(created["investment_suggestion"]["affected_symbols"], ["US.NVDA", "US.SMH"])
            self.assertEqual(
                created["investment_suggestion"]["linked_company_summary_ids"],
                [created["company_summary"]["summary_id"]],
            )
            self.assertIn(created["evidence"]["evidence_id"], created["investment_suggestion"]["evidence_ids"])
            self.assertEqual(status_list, 200)
            self.assertEqual(len(listed["analyses"]), 1)
            self.assertEqual(listed["analyses"][0]["impact_direction"], "supports_thesis")

            status_companies, companies = api.get("/v1/portfolio-review/company-summaries")
            status_company, company = api.get("/v1/portfolio-review/company-summaries/NVDA")

            self.assertEqual(status_companies, 200)
            self.assertEqual(companies["company_summaries"][0]["symbol"], "US.NVDA")
            self.assertEqual(status_company, 200)
            self.assertEqual(company["latest"]["symbol"], "US.NVDA")
            self.assertEqual(len(company["versions"]), 1)

            status_suggestions, suggestions = api.get("/v1/portfolio-review/investment-suggestions")
            suggestion_id = suggestions["investment_suggestions"][0]["suggestion_id"]
            status_detail, detail = api.get(f"/v1/portfolio-review/investment-suggestions/{suggestion_id}")

            self.assertEqual(status_suggestions, 200)
            self.assertEqual(len(suggestions["investment_suggestions"]), 1)
            self.assertEqual(suggestions["investment_suggestions"][0]["source_origin"], "direct_user_information")
            self.assertEqual(status_detail, 200)
            self.assertEqual(detail["investment_suggestion"]["suggestion_id"], suggestion_id)
            self.assertEqual(detail["trace"]["route_steps"][0]["step"], "original_information")
            self.assertEqual(detail["trace"]["route_steps"][1]["status"], "found")
            self.assertEqual(detail["trace"]["route_steps"][4]["step"], "ai_suggestion")
            self.assertEqual(detail["trace"]["route_steps"][-1]["status"], "not_recorded")
            self.assertEqual(detail["trace"]["evidence"][0]["evidence_id"], created["evidence"]["evidence_id"])

            status_themes, themes = api.get("/v1/portfolio-review/themes")
            status_theme, theme = api.get("/v1/portfolio-review/themes/semiconductors_ai")

            self.assertEqual(status_themes, 200)
            self.assertIn("semiconductors_ai", {item["theme"] for item in themes["theme_summaries"]})
            self.assertIn("semiconductors_ai", {item["theme"] for item in themes["primary_theme_summaries"]})
            self.assertEqual(status_theme, 200)
            self.assertEqual(theme["latest"]["stance"], "constructive")
            self.assertEqual(len(theme["versions"]), 1)

            status_evidence, evidence = api.get("/v1/portfolio-review/evidence")
            status_update, updated = api.post(
                "/v1/portfolio-review/evidence/status",
                {
                    "evidence_id": created["evidence"]["evidence_id"],
                    "status": "accepted",
                    "note": "Useful support for thesis.",
                },
            )

            self.assertEqual(status_evidence, 200)
            self.assertEqual(len(evidence["evidence"]), 1)
            self.assertIn("thesis_support", evidence["evidence"][0]["classification_tags"])
            self.assertEqual(status_update, 200)
            self.assertEqual(updated["evidence"]["status"], "accepted")
            self.assertEqual(updated["evidence"]["decision_note"], "Useful support for thesis.")

    def test_company_and_theme_dossiers_include_change_timeline(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            api.post(
                "/v1/portfolio-review/information",
                {
                    "summary": "AI demand remains strong.",
                    "primary_symbol": "NVDA",
                    "sector_tag": "semiconductors_ai",
                    "impact_direction": "supports_thesis",
                    "confidence": "medium",
                },
            )
            api.post(
                "/v1/portfolio-review/information",
                {
                    "summary": "Export restriction risk is rising.",
                    "primary_symbol": "NVDA",
                    "sector_tag": "semiconductors_ai",
                    "impact_direction": "weakens_thesis",
                    "confidence": "high",
                },
            )

            status_company, company = api.get("/v1/portfolio-review/dossiers/company/NVDA")
            status_theme, theme = api.get("/v1/portfolio-review/dossiers/theme/semiconductors_ai")

            company_timeline = company["dossier"]["change_timeline"]
            theme_timeline = theme["dossier"]["change_timeline"]
            self.assertEqual(status_company, 200)
            self.assertEqual(status_theme, 200)
            self.assertEqual(len(company_timeline), 2)
            self.assertEqual(company_timeline[0]["stance_after"], "cautious")
            self.assertEqual(company_timeline[0]["direction"], "weakens_thesis")
            self.assertIn("Export restriction risk is rising.", company_timeline[0]["evidence_added"])
            self.assertEqual(len(theme_timeline), 2)
            self.assertEqual(theme_timeline[0]["stance_after"], "cautious")
            self.assertIn("Theme demand and revenue growth", theme_timeline[1]["key_variables"])

    def test_dossier_timeline_resolves_source_titles(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            api.post(
                "/v1/portfolio-review/sources",
                {
                    "source_type": "advisor_note",
                    "title": "Advisor AI Infrastructure Note",
                    "content": "AI demand remains strong and valuation risk should be monitored.",
                    "primary_symbol": "NVDA",
                    "sector_tag": "semiconductors_ai",
                    "impact_direction": "supports_thesis",
                    "confidence": "medium",
                    "create_information": True,
                },
            )

            status_company, company = api.get("/v1/portfolio-review/dossiers/company/NVDA")
            timeline = company["dossier"]["change_timeline"]

            self.assertEqual(status_company, 200)
            self.assertEqual(timeline[0]["source_title"], "Advisor AI Infrastructure Note")
            self.assertTrue(timeline[0]["source_ref"].startswith("src_"))

    def test_change_reason_import_and_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, created = api.post(
                "/v1/portfolio-review/change-reasons",
                {"symbol": "NVDA", "reason": "Added after advisor update.", "source_ref": "advisor_note"},
            )
            status_list, listed = api.get("/v1/portfolio-review/change-reasons")

            self.assertEqual(status, 200)
            self.assertEqual(created["change_reason"]["symbol"], "US.NVDA")
            self.assertEqual(created["change_reason"]["source_refs"], ["advisor_note"])
            self.assertEqual(status_list, 200)
            self.assertEqual(len(listed["change_reasons"]), 1)

    def test_action_status_update_and_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, updated = api.post(
                "/v1/portfolio-review/action-statuses",
                {"action_id": "act_test", "symbol": "NVDA", "status": "deferred", "note": "Wait for earnings."},
            )
            status_list, listed = api.get("/v1/portfolio-review/action-statuses")

            self.assertEqual(status, 200)
            self.assertEqual(updated["action_status"]["symbol"], "US.NVDA")
            self.assertEqual(updated["action_status"]["status"], "deferred")
            self.assertEqual(status_list, 200)
            self.assertEqual(listed["action_statuses"]["act_test"]["note"], "Wait for earnings.")

    def test_research_task_create_update_and_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, created = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Review NVDA export restriction risk.",
                    "target_type": "company",
                    "symbol": "NVDA",
                    "priority": "high",
                },
            )
            task_id = created["research_task"]["task_id"]
            status_update, updated = api.post(
                "/v1/portfolio-review/research-tasks/status",
                {
                    "task_id": task_id,
                    "status": "completed",
                    "memo": {
                        "key_findings": ["Risk is rising."],
                        "strategy_ideas": [
                            {
                                "symbol": "NVDA",
                                "strategy_type": "watch_only",
                                "thesis": "Wait for clearer export restriction evidence.",
                            }
                        ],
                    },
                },
            )
            status_list, listed = api.get("/v1/portfolio-review/research-tasks")
            status_strategies, strategies = api.get("/v1/portfolio-review/strategy-ideas")
            status_suggestions, suggestions = api.get("/v1/portfolio-review/investment-suggestions")
            status_decisions, decisions = api.get("/v1/portfolio-review/decision-log")

            self.assertEqual(status, 200)
            self.assertEqual(created["research_task"]["symbol"], "US.NVDA")
            self.assertEqual(created["research_task"]["symbols"], ["US.NVDA"])
            self.assertEqual(status_update, 200)
            self.assertEqual(updated["research_task"]["status"], "completed")
            self.assertEqual(len(updated["strategy_paths"]), 1)
            self.assertEqual(status_list, 200)
            self.assertEqual(listed["research_tasks"][0]["memo"]["key_findings"], ["Risk is rising."])
            self.assertEqual(status_strategies, 200)
            self.assertEqual(strategies["strategy_ideas"][0]["strategy_type"], "watch_only")
            self.assertEqual(status_suggestions, 200)
            self.assertEqual(suggestions["investment_suggestions"][0]["suggestion_type"], "watch")
            self.assertEqual(suggestions["investment_suggestions"][0]["live_trading"], "forbidden")
            self.assertEqual(status_decisions, 200)
            self.assertEqual(decisions["decision_log"][0]["entity_type"], "research_task")

    def test_peer_group_research_task_preserves_symbols(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, created = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Review AI accelerator peers.",
                    "target_type": "peer_group",
                    "symbol": "NVDA",
                    "related_symbols": ["AMD", "AVGO"],
                    "priority": "high",
                },
            )

            self.assertEqual(status, 200)
            self.assertEqual(created["research_task"]["target_type"], "peer_group")
            self.assertEqual(created["research_task"]["symbol"], "US.NVDA")
            self.assertEqual(created["research_task"]["symbols"], ["US.NVDA", "US.AMD", "US.AVGO"])

    def test_deep_research_task_records_requested_mode_and_tools(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, created = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Deep review AI infrastructure theme.",
                    "target_type": "sector",
                    "sector": "ai_infrastructure",
                    "research_mode": "deep_research",
                    "deep_research_brief": "Compare demand, supply chain, and valuation risk.",
                },
            )
            invalid_status, invalid = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Invalid mode.",
                    "research_mode": "autonomous_browser",
                },
            )

            task = created["research_task"]
            task_id = task["task_id"]
            status_dossier, dossier = api.get(f"/v1/portfolio-review/dossiers/research-task/{task_id}")
            package = task["deep_research_package"]
            self.assertEqual(status, 200)
            self.assertEqual(task["research_mode"], "deep_research")
            self.assertEqual(task["requested_tools"], ["computer_use", "gpt_deep_research"])
            self.assertEqual(task["deep_research_brief"], "Compare demand, supply chain, and valuation risk.")
            self.assertEqual(package["status"], "external_research_required")
            self.assertEqual(package["target"], "ai_infrastructure")
            self.assertIn("valuation", " ".join(package["search_queries"]).lower())
            self.assertIn("turn the conclusion into an Investment Suggestion", " ".join(package["evaluation_checklist"]))
            self.assertEqual(status_dossier, 200)
            self.assertEqual(dossier["dossier"]["research_task"]["deep_research_package"]["live_trading"], "forbidden")
            self.assertEqual(invalid_status, 400)
            self.assertEqual(invalid["error"]["code"], "INVALID_RESEARCH_TASK")

    def test_strategy_idea_create_status_and_decision_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, created = api.post(
                "/v1/portfolio-review/strategy-ideas",
                {
                    "symbol": "NVDA",
                    "strategy_type": "protective_put",
                    "thesis": "Protect core position around event risk.",
                    "risk_notes": "Options premium may decay.",
                    "target_date": "2026-09-30",
                },
            )
            strategy_id = created["strategy_idea"]["strategy_id"]
            status_update, updated = api.post(
                "/v1/portfolio-review/strategy-ideas/status",
                {"strategy_id": strategy_id, "status": "deferred", "note": "Wait for IV data."},
            )
            status_decisions, decisions = api.get("/v1/portfolio-review/decision-log")
            status_suggestions, suggestions = api.get("/v1/portfolio-review/investment-suggestions")

            self.assertEqual(status, 200)
            self.assertEqual(created["strategy_idea"]["live_trading"], "forbidden")
            self.assertEqual(created["investment_suggestion"]["suggestion_type"], "protective_put")
            self.assertEqual(created["investment_suggestion"]["strategy_idea_ids"], [strategy_id])
            self.assertEqual(created["investment_suggestion"]["live_trading"], "forbidden")
            self.assertEqual(created["strategy_idea"]["target_date"], "2026-09-30")
            self.assertIn("expiry_strike_premium_reviewed", created["strategy_idea"]["checklist"])
            self.assertEqual(status_update, 200)
            self.assertEqual(updated["strategy_idea"]["status"], "deferred")
            self.assertEqual(status_suggestions, 200)
            self.assertEqual(suggestions["investment_suggestions"][0]["affected_symbols"], ["US.NVDA"])
            self.assertEqual(status_decisions, 200)
            self.assertEqual(decisions["decision_log"][0]["entity_type"], "strategy_idea")

    def test_investment_suggestion_status_and_trade_journal_conversion(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, created = api.post(
                "/v1/portfolio-review/investment-suggestions",
                {
                    "suggestion_type": "buy",
                    "recommendation": "Add NVDA if pullback confirms.",
                    "rationale": "Advisor thesis still constructive.",
                    "risk": "Valuation compression.",
                    "symbol": "NVDA",
                    "theme": "semiconductors_ai",
                    "source_ref": "advisor_note",
                },
            )
            suggestion_id = created["investment_suggestion"]["suggestion_id"]
            status_update, updated = api.post(
                "/v1/portfolio-review/investment-suggestions/status",
                {"suggestion_id": suggestion_id, "status": "accepted", "note": "Fits portfolio thesis."},
            )
            status_convert, converted = api.post(
                "/v1/portfolio-review/investment-suggestions/convert-to-trade-journal",
                {"suggestion_id": suggestion_id, "user_rationale": "My reason: scale in slowly."},
            )
            journal_id = converted["trade_journal_entry"]["journal_id"]
            status_journal, journal = api.get(f"/v1/portfolio-review/trade-journal/{journal_id}")
            status_decisions, decisions = api.get("/v1/portfolio-review/decision-log")

            self.assertEqual(status, 200)
            self.assertEqual(created["investment_suggestion"]["affected_symbols"], ["US.NVDA"])
            self.assertEqual(created["investment_suggestion"]["live_trading"], "forbidden")
            self.assertEqual(status_update, 200)
            self.assertEqual(updated["investment_suggestion"]["status"], "accepted")
            self.assertEqual(status_convert, 200)
            self.assertEqual(converted["investment_suggestion"]["status"], "converted_to_trade_journal")
            self.assertEqual(converted["investment_suggestion"]["converted_trade_journal_id"], journal_id)
            self.assertEqual(converted["trade_journal_entry"]["source_suggestion_id"], suggestion_id)
            self.assertEqual(converted["trade_journal_entry"]["user_rationale"], "My reason: scale in slowly.")
            self.assertEqual(converted["trade_journal_entry"]["live_trading"], "forbidden")
            self.assertEqual(status_journal, 200)
            self.assertEqual(journal["trade_journal_entry"]["symbol"], "US.NVDA")
            self.assertEqual(status_decisions, 200)
            self.assertIn("investment_suggestion", {item["entity_type"] for item in decisions["decision_log"]})

    def test_investment_suggestions_are_ranked_and_duplicates_are_marked(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            api.post(
                "/v1/portfolio-review/investment-suggestions",
                {
                    "suggestion_type": "watch",
                    "recommendation": "Watch NVDA after earnings.",
                    "rationale": "Need confirmation.",
                    "symbol": "NVDA",
                    "priority": "low",
                },
            )
            api.post(
                "/v1/portfolio-review/investment-suggestions",
                {
                    "suggestion_type": "buy",
                    "recommendation": "Add NVDA on pullback.",
                    "rationale": "Higher conviction.",
                    "symbol": "NVDA",
                    "priority": "high",
                },
            )
            api.post(
                "/v1/portfolio-review/investment-suggestions",
                {
                    "suggestion_type": "buy",
                    "recommendation": "Add NVDA on pullback.",
                    "rationale": "Duplicate from another source.",
                    "symbol": "NVDA",
                    "priority": "high",
                },
            )

            status, listed = api.get("/v1/portfolio-review/investment-suggestions")

            suggestions = listed["investment_suggestions"]
            self.assertEqual(status, 200)
            self.assertEqual(suggestions[0]["suggestion_type"], "buy")
            self.assertGreater(suggestions[0]["rank_score"], suggestions[-1]["rank_score"])
            self.assertTrue(any(item["is_duplicate"] for item in suggestions))
            self.assertTrue(all("dedupe_key" in item for item in suggestions))

    def test_investment_suggestions_are_grouped_and_review_flagged(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            snapshot = PortfolioSnapshot(
                account=AccountSnapshot(
                    snapshot_id="acct_group",
                    broker="moomoo",
                    account_id="12***89",
                    account_mode=AccountMode.REAL_READONLY_MOOMOO,
                    currency="USD",
                    cash=1000,
                    buying_power=1000,
                    total_assets=10000,
                    market_value=9000,
                    captured_at="2026-06-12T00:00:00Z",
                ),
                positions=[Position("US.NVDA", AssetClass.EQUITY, 10, 100, 250, 2500)],
            )
            review = build_portfolio_review(snapshot)
            write_review_artifacts(review, Path(tmpdir) / "portfolio_reviews")

            status_buy, buy = api.post(
                "/v1/portfolio-review/investment-suggestions",
                {
                    "suggestion_type": "buy",
                    "recommendation": "Add NVDA on pullback.",
                    "rationale": "AI demand remains strong.",
                    "symbol": "NVDA",
                    "priority": "high",
                },
            )
            status_trim, trim = api.post(
                "/v1/portfolio-review/investment-suggestions",
                {
                    "suggestion_type": "trim",
                    "recommendation": "Trim NVDA if valuation risk rises.",
                    "rationale": "Multiple compression risk.",
                    "symbol": "NVDA",
                    "priority": "high",
                },
            )
            path = Path(buy["path"])
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["created_at"] = "2026-01-01T00:00:00Z"
            payload["updated_at"] = "2026-01-01T00:00:00Z"
            path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")

            status, listed = api.get("/v1/portfolio-review/investment-suggestions")

            suggestions = listed["investment_suggestions"]
            groups = listed["suggestion_groups"]
            self.assertEqual(status_buy, 200)
            self.assertEqual(status_trim, 200)
            self.assertEqual(status, 200)
            self.assertTrue(any("conflicting_advice" in item["review_flags"] for item in suggestions))
            self.assertTrue(any(item["is_stale"] for item in suggestions))
            self.assertTrue(any(item["review_bucket"] == "resolve_conflict" for item in suggestions))
            self.assertEqual(groups[0]["group_key"], "symbol:US.NVDA")
            self.assertEqual(groups[0]["holding_status"], "held")
            self.assertGreater(groups[0]["position_weight"], 0)
            self.assertEqual(groups[0]["conflict_count"], 2)
            self.assertGreaterEqual(groups[0]["stale_count"], 1)
            self.assertIn("Trim NVDA if valuation risk rises.", groups[0]["top_recommendations"])

    def test_trade_journal_create_status_and_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, created = api.post(
                "/v1/portfolio-review/trade-journal",
                {
                    "symbol": "QQQ",
                    "action": "buy",
                    "user_rationale": "Long-term Nasdaq exposure after review.",
                    "price": 480.5,
                    "quantity": 2,
                    "risk": "Index drawdown.",
                },
            )
            journal_id = created["trade_journal_entry"]["journal_id"]
            status_update, updated = api.post(
                "/v1/portfolio-review/trade-journal/status",
                {"journal_id": journal_id, "status": "reviewed", "post_trade_review": "Still aligned."},
            )
            status_list, listed = api.get("/v1/portfolio-review/trade-journal")
            status_decisions, decisions = api.get("/v1/portfolio-review/decision-log")

            self.assertEqual(status, 200)
            self.assertEqual(created["trade_journal_entry"]["symbol"], "US.QQQ")
            self.assertEqual(created["trade_journal_entry"]["live_trading"], "forbidden")
            self.assertEqual(status_update, 200)
            self.assertEqual(updated["trade_journal_entry"]["status"], "reviewed")
            self.assertEqual(updated["trade_journal_entry"]["post_trade_review"], "Still aligned.")
            self.assertEqual(status_list, 200)
            self.assertEqual(listed["trade_journal"][0]["journal_id"], journal_id)
            self.assertEqual(status_decisions, 200)
            self.assertEqual(decisions["decision_log"][0]["entity_type"], "trade_journal")

    def test_strategy_idea_lifecycle_is_listed_and_in_dossier(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, created = api.post(
                "/v1/portfolio-review/strategy-ideas",
                {
                    "symbol": "NVDA",
                    "strategy_type": "protective_put",
                    "thesis": "Protect core position around event risk.",
                    "expires_at": "2020-01-01T00:00:00Z",
                },
            )
            strategy_id = created["strategy_idea"]["strategy_id"]
            status_list, strategies = api.get("/v1/portfolio-review/strategy-ideas")
            status_dossier, dossier = api.get(f"/v1/portfolio-review/dossiers/strategy-idea/{strategy_id}")

            self.assertEqual(status, 200)
            self.assertEqual(status_list, 200)
            self.assertEqual(strategies["strategy_ideas"][0]["lifecycle"]["state"], "expired")
            self.assertEqual(status_dossier, 200)
            self.assertEqual(dossier["dossier"]["strategy_idea"]["lifecycle"]["state"], "expired")
            self.assertEqual(dossier["dossier"]["live_trading"], "forbidden")

    def test_strategy_idea_includes_latest_portfolio_impact(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = PortfolioSnapshot(
                account=AccountSnapshot(
                    snapshot_id="acct_test",
                    broker="moomoo",
                    account_id="12***89",
                    account_mode=AccountMode.REAL_READONLY_MOOMOO,
                    currency="USD",
                    cash=1000,
                    buying_power=1000,
                    total_assets=10000,
                    market_value=9000,
                    captured_at="2026-06-12T00:00:00Z",
                ),
                positions=[Position("US.NVDA", AssetClass.EQUITY, 10, 100, 250, 2500)],
            )
            review = build_portfolio_review(snapshot)
            write_review_artifacts(review, Path(tmpdir) / "portfolio_reviews")
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            _, created = api.post(
                "/v1/portfolio-review/strategy-ideas",
                {
                    "symbol": "NVDA",
                    "strategy_type": "protective_put",
                    "thesis": "Protect concentrated NVDA position.",
                    "target_weight": 0.25,
                },
            )
            strategy_id = created["strategy_idea"]["strategy_id"]

            status_list, strategies = api.get("/v1/portfolio-review/strategy-ideas")
            status_dossier, dossier = api.get(f"/v1/portfolio-review/dossiers/strategy-idea/{strategy_id}")

            impact = strategies["strategy_ideas"][0]["portfolio_impact"]
            self.assertEqual(status_list, 200)
            self.assertTrue(impact["position_found"])
            self.assertEqual(impact["sizing_context"], "concentrated_position")
            self.assertEqual(impact["projected_effect"], "define_downside_for_existing_exposure")
            self.assertEqual(impact["simulation"]["target_weight"], 0.25)
            self.assertFalse(impact["simulation"]["passes"])
            self.assertEqual(status_dossier, 200)
            self.assertEqual(dossier["dossier"]["strategy_idea"]["portfolio_impact"]["position"]["symbol"], "US.NVDA")

    def test_strategy_conflicts_and_decision_needed_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            api.post(
                "/v1/portfolio-review/strategy-ideas",
                {"symbol": "NVDA", "strategy_type": "buy_stock", "thesis": "Add NVDA exposure.", "target_weight": 0.2},
            )
            api.post(
                "/v1/portfolio-review/strategy-ideas",
                {"symbol": "NVDA", "strategy_type": "trim_stock", "thesis": "Reduce NVDA exposure."},
            )

            status_list, strategies = api.get("/v1/portfolio-review/strategy-ideas")
            status_conflicts, conflicts = api.get("/v1/portfolio-review/strategy-conflicts")
            status_queue, queue = api.get("/v1/portfolio-review/decision-needed")

            self.assertEqual(status_list, 200)
            self.assertEqual(strategies["conflicts"][0]["conflict_type"], "buy_more_vs_trim")
            self.assertEqual(status_conflicts, 200)
            self.assertEqual(conflicts["conflicts"][0]["symbol"], "US.NVDA")
            self.assertEqual(status_queue, 200)
            self.assertEqual(len(queue["decision_needed"]), 2)

    def test_empty_trends_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, trends = api.get("/v1/portfolio-review/trends")

            self.assertEqual(status, 200)
            self.assertEqual(trends["trends"], [])

    def test_source_ingestion_can_create_information(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, payload = api.post(
                "/v1/portfolio-review/sources",
                {
                    "source_type": "advisor_note",
                    "title": "NVDA risk note",
                    "content": "Export restriction risk is rising.",
                    "primary_symbol": "NVDA",
                    "impact_direction": "weakens_thesis",
                    "confidence": "high",
                    "create_information": True,
                },
            )
            status_sources, sources = api.get("/v1/portfolio-review/sources")
            status_evidence, evidence = api.get("/v1/portfolio-review/evidence")

            self.assertEqual(status, 200)
            self.assertTrue(payload["source"]["immutable_raw"])
            self.assertEqual(payload["information"]["analysis"]["source_ref"], payload["source"]["source_id"])
            self.assertEqual(status_sources, 200)
            self.assertEqual(len(sources["sources"]), 1)
            self.assertEqual(status_evidence, 200)
            self.assertEqual(evidence["evidence"][0]["impact_direction"], "weakens_thesis")

    def test_source_url_fetch_can_create_information(self) -> None:
        server = LocalHtmlServer("<html><head><title>NVDA Web Note</title></head><body><p>AI demand remains strong.</p></body></html>")
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

                status, payload = api.post(
                    "/v1/portfolio-review/sources",
                    {
                        "source_type": "web_page",
                        "url": server.url,
                        "fetch_url": True,
                        "primary_symbol": "NVDA",
                        "sector_tag": "semiconductors_ai",
                        "impact_direction": "supports_thesis",
                        "confidence": "medium",
                        "create_information": True,
                    },
                )
                status_evidence, evidence = api.get("/v1/portfolio-review/evidence")

                self.assertEqual(status, 200)
                self.assertEqual(payload["source"]["title"], "NVDA Web Note")
                self.assertIn("AI demand remains strong.", payload["source"]["content"])
                self.assertEqual(payload["source"]["fetch_metadata"]["http_status"], 200)
                self.assertEqual(payload["information"]["analysis"]["research_brief"]["summary"], payload["source"]["content"])
                self.assertEqual(status_evidence, 200)
                self.assertEqual(evidence["evidence"][0]["symbol"], "US.NVDA")
                self.assertIn("thesis_support", evidence["evidence"][0]["classification_tags"])
        finally:
            server.close()

    def test_information_inbox_matches_latest_account_positions(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = PortfolioSnapshot(
                account=AccountSnapshot(
                    snapshot_id="acct_inbox",
                    broker="moomoo",
                    account_id="12***89",
                    account_mode=AccountMode.REAL_READONLY_MOOMOO,
                    currency="USD",
                    cash=2000,
                    buying_power=2000,
                    total_assets=10000,
                    market_value=8000,
                    captured_at="2026-06-23T00:00:00Z",
                ),
                positions=[
                    Position("US.MU", AssetClass.EQUITY, 10, 100, 250, 2500),
                    Position("US.NVDA", AssetClass.EQUITY, 5, 100, 400, 2000),
                    Position("US.DRAM", AssetClass.ETF, 10, 100, 100, 1000),
                    Position("US.GOOGL", AssetClass.EQUITY, 5, 100, 500, 2500),
                ],
            )
            review = build_portfolio_review(snapshot)
            write_review_artifacts(review, Path(tmpdir) / "portfolio_reviews")
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, payload = api.post(
                "/v1/portfolio-review/information/inbox",
                {
                    "source_type": "tweet",
                    "url": "https://x.com/example/status/1",
                    "content": "Korean leveraged traders are flushing SK Hynix, Samsung memory names, $MU and DRAM sentiment.",
                    "impact_direction": "weakens_thesis",
                    "confidence": "medium",
                },
            )

            self.assertEqual(status, 200)
            self.assertEqual(payload["source"]["source_type"], "tweet")
            self.assertEqual(payload["analysis"]["source_ref"], payload["source"]["source_id"])
            self.assertEqual(payload["analysis"]["instrument_scope"]["primary_symbol"], "US.MU")
            self.assertIn("US.NVDA", payload["analysis"]["instrument_scope"]["related_symbols"])
            self.assertIn("US.DRAM", payload["analysis"]["instrument_scope"]["related_symbols"])
            self.assertIn("semiconductors_ai", payload["account_impact"]["matched_themes"])
            self.assertGreaterEqual(payload["account_impact"]["affected_position_count"], 3)
            self.assertEqual(payload["investment_suggestion"]["source_origin"], "direct_user_information")
            self.assertEqual(payload["investment_suggestion"]["live_trading"], "forbidden")
            self.assertIn("Account impact:", payload["investment_suggestion"]["rationale"])
            self.assertEqual(payload["analysis"]["memory_policy"]["memory_status"], "not_promoted")
            self.assertFalse(payload["analysis"]["memory_policy"]["promote_to_company_memory"])
            self.assertFalse(payload["analysis"]["memory_policy"]["promote_to_theme_memory"])
            self.assertIsNone(payload["company_summary"])
            self.assertEqual(payload["theme_summaries"], [])
            self.assertFalse((Path(tmpdir) / "company_memory").exists())
            self.assertFalse((Path(tmpdir) / "theme_memory").exists())

            promote_status, promoted = api.post(
                "/v1/portfolio-review/evidence/promote",
                {"evidence_id": payload["evidence"]["evidence_id"], "note": "Confirmed for memory."},
            )

            self.assertEqual(promote_status, 200)
            self.assertEqual(promoted["evidence"]["status"], "accepted")
            self.assertEqual(promoted["analysis"]["memory_policy"]["memory_status"], "promoted")
            self.assertEqual(promoted["company_summary"]["symbol"], "US.MU")
            self.assertEqual(promoted["theme_summaries"][0]["theme"], "semiconductors_ai")

    def test_company_dossier_aggregates_research_strategy_and_decisions(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            source_status, source_payload = api.post(
                "/v1/portfolio-review/sources",
                {
                    "source_type": "advisor_note",
                    "title": "NVDA support note",
                    "content": "Data center demand remains strong.",
                    "primary_symbol": "NVDA",
                    "sector_tag": "semiconductors_ai",
                    "impact_direction": "supports_thesis",
                    "confidence": "high",
                    "create_information": True,
                },
            )
            _, task_payload = api.post(
                "/v1/portfolio-review/research-tasks",
                {"question": "Review NVDA demand.", "target_type": "company", "symbol": "NVDA"},
            )
            api.post(
                "/v1/portfolio-review/research-tasks/run-local",
                {"task_id": task_payload["research_task"]["task_id"]},
            )
            _, strategies = api.get("/v1/portfolio-review/strategy-ideas")
            strategy_id = strategies["strategy_ideas"][0]["strategy_id"]
            api.post(
                "/v1/portfolio-review/strategy-ideas/status",
                {"strategy_id": strategy_id, "status": "reviewing", "note": "Check sizing first."},
            )

            status, payload = api.get("/v1/portfolio-review/dossiers/company/NVDA")

            dossier = payload["dossier"]
            self.assertEqual(source_status, 200)
            self.assertEqual(status, 200)
            self.assertEqual(dossier["symbol"], "US.NVDA")
            self.assertEqual(dossier["live_trading"], "forbidden")
            self.assertEqual(dossier["counts"]["sources"], 1)
            self.assertEqual(dossier["sources"][0]["source_id"], source_payload["source"]["source_id"])
            self.assertEqual(dossier["counts"]["evidence"], 1)
            self.assertEqual(dossier["counts"]["research_tasks"], 1)
            self.assertGreaterEqual(dossier["counts"]["strategy_ideas"], 1)
            self.assertIn("strategy_idea", {item["entity_type"] for item in dossier["decisions"]})

    def test_theme_dossier_aggregates_sector_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            api.post(
                "/v1/portfolio-review/information",
                {
                    "summary": "AI infrastructure demand remains strong.",
                    "primary_symbol": "NVDA",
                    "sector_tag": "semiconductors_ai",
                    "impact_direction": "supports_thesis",
                    "confidence": "medium",
                },
            )
            api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Review semiconductor AI theme.",
                    "target_type": "sector",
                    "sector": "semiconductors_ai",
                },
            )

            status, payload = api.get("/v1/portfolio-review/dossiers/theme/semiconductors_ai")

            dossier = payload["dossier"]
            self.assertEqual(status, 200)
            self.assertEqual(dossier["theme"], "semiconductors_ai")
            self.assertEqual(dossier["latest"]["stance"], "constructive")
            self.assertEqual(dossier["counts"]["evidence"], 1)
            self.assertEqual(dossier["counts"]["research_tasks"], 1)

    def test_theme_endpoints_decode_encoded_chinese_theme_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            api.post(
                "/v1/portfolio-review/information",
                {
                    "summary": "AI capex is expanding across compute, HBM, networking, packaging, and power.",
                    "primary_symbol": "NVDA",
                    "related_symbols": ["MSFT", "AMZN"],
                    "sector_tag": "AI 产业链",
                    "impact_direction": "supports_thesis",
                    "confidence": "high",
                },
            )
            encoded = quote("AI 产业链")

            status_theme, theme = api.get(f"/v1/portfolio-review/themes/{encoded}")
            status_dossier, dossier = api.get(f"/v1/portfolio-review/dossiers/theme/{encoded}")
            status_themes, themes = api.get("/v1/portfolio-review/themes")

            self.assertEqual(status_theme, 200)
            self.assertEqual(theme["latest"]["theme"], "AI 产业链")
            self.assertEqual(status_dossier, 200)
            self.assertEqual(dossier["dossier"]["theme"], "AI 产业链")
            self.assertEqual(status_themes, 200)
            self.assertEqual([item["theme"] for item in themes["primary_theme_summaries"]], ["AI 产业链"])

    def test_company_research_sector_tag_does_not_drive_industry_homepage(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            _, company_task = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Deep review Robinhood business quality.",
                    "target_type": "company",
                    "symbol": "HOOD",
                    "sector": "fintech / brokerage / crypto trading",
                    "research_mode": "deep_research",
                    "deep_research_brief": "Check growth, margin, regulation, and valuation.",
                },
            )
            api.post(
                "/v1/portfolio-review/research-tasks/add-sources",
                {
                    "task_id": company_task["research_task"]["task_id"],
                    "source_type": "deep_research_summary",
                    "title": "Robinhood deep research",
                    "content": "Robinhood has stronger product breadth, but this is a company-specific update.",
                    "impact_direction": "supports_thesis",
                    "confidence": "medium",
                },
            )
            for analysis_path in Path(tmpdir, "information_analyses").glob("*/analysis.json"):
                analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
                if analysis.get("research_task_id") == company_task["research_task"]["task_id"]:
                    analysis.pop("target_type", None)
                    analysis_path.write_text(json.dumps(analysis, indent=2, sort_keys=True), encoding="utf-8")
            _, sector_task = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Review the AI infrastructure chain.",
                    "target_type": "sector",
                    "sector": "AI 产业链",
                    "research_mode": "deep_research",
                    "deep_research_brief": "Check capex, supply bottlenecks, margins, and valuation.",
                },
            )
            api.post(
                "/v1/portfolio-review/research-tasks/add-sources",
                {
                    "task_id": sector_task["research_task"]["task_id"],
                    "source_type": "deep_research_summary",
                    "title": "AI industry deep research",
                    "content": "AI infrastructure demand remains broad across compute, memory, networking, and power.",
                    "impact_direction": "supports_thesis",
                    "confidence": "high",
                },
            )

            status, themes = api.get("/v1/portfolio-review/themes")

            self.assertEqual(status, 200)
            self.assertIn("fintech / brokerage / crypto trading", {item["theme"] for item in themes["theme_summaries"]})
            self.assertEqual([item["theme"] for item in themes["primary_theme_summaries"]], ["AI 产业链"])

    def test_local_research_run_generates_memo_and_strategy(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            api.post(
                "/v1/portfolio-review/information",
                {
                    "summary": "Export restriction risk is rising.",
                    "primary_symbol": "NVDA",
                    "impact_direction": "contradicts_thesis",
                    "confidence": "high",
                },
            )
            _, created = api.post(
                "/v1/portfolio-review/research-tasks",
                {"question": "Review NVDA risk.", "target_type": "company", "symbol": "NVDA"},
            )

            status, result = api.post(
                "/v1/portfolio-review/research-tasks/run-local",
                {"task_id": created["research_task"]["task_id"]},
            )
            status_strategies, strategies = api.get("/v1/portfolio-review/strategy-ideas")

            self.assertEqual(status, 200)
            self.assertEqual(result["research_task"]["memo"]["stance"], "at_risk")
            self.assertTrue(result["strategy_paths"])
            self.assertEqual(status_strategies, 200)
            self.assertEqual(strategies["strategy_ideas"][0]["strategy_type"], "trim_stock")

    def test_research_task_and_strategy_dossiers(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            api.post(
                "/v1/portfolio-review/sources",
                {
                    "source_type": "advisor_note",
                    "title": "NVDA risk note",
                    "content": "Export restriction risk is rising.",
                    "primary_symbol": "NVDA",
                    "impact_direction": "contradicts_thesis",
                    "confidence": "high",
                    "create_information": True,
                },
            )
            _, created = api.post(
                "/v1/portfolio-review/research-tasks",
                {"question": "Review NVDA export risk.", "target_type": "company", "symbol": "NVDA"},
            )
            task_id = created["research_task"]["task_id"]
            api.post("/v1/portfolio-review/research-tasks/run-local", {"task_id": task_id})
            _, strategies = api.get("/v1/portfolio-review/strategy-ideas")
            strategy_id = strategies["strategy_ideas"][0]["strategy_id"]
            api.post(
                "/v1/portfolio-review/strategy-ideas/status",
                {"strategy_id": strategy_id, "status": "reviewing", "note": "Review before action."},
            )

            status_task, task_payload = api.get(f"/v1/portfolio-review/dossiers/research-task/{task_id}")
            status_strategy, strategy_payload = api.get(f"/v1/portfolio-review/dossiers/strategy-idea/{strategy_id}")

            task_dossier = task_payload["dossier"]
            strategy_dossier = strategy_payload["dossier"]
            self.assertEqual(status_task, 200)
            self.assertEqual(task_dossier["research_task"]["task_id"], task_id)
            self.assertEqual(task_dossier["live_trading"], "forbidden")
            self.assertEqual(task_dossier["counts"]["evidence"], 1)
            self.assertGreaterEqual(task_dossier["counts"]["strategy_ideas"], 1)
            self.assertEqual(status_strategy, 200)
            self.assertEqual(strategy_dossier["strategy_idea"]["strategy_id"], strategy_id)
            self.assertEqual(strategy_dossier["research_task"]["task_id"], task_id)
            self.assertEqual(strategy_dossier["counts"]["decisions"], 1)
            self.assertEqual(strategy_dossier["live_trading"], "forbidden")

    def test_local_sector_research_uses_theme_memory(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            api.post(
                "/v1/portfolio-review/information",
                {
                    "summary": "AI infrastructure demand remains strong.",
                    "primary_symbol": "NVDA",
                    "sector_tag": "semiconductors_ai",
                    "impact_direction": "supports_thesis",
                    "confidence": "medium",
                },
            )
            _, created = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Review semiconductor AI theme.",
                    "target_type": "sector",
                    "sector": "semiconductors_ai",
                },
            )

            status, result = api.post(
                "/v1/portfolio-review/research-tasks/run-local",
                {"task_id": created["research_task"]["task_id"]},
            )

            memo = result["research_task"]["memo"]
            self.assertEqual(status, 200)
            self.assertEqual(memo["sector"], "semiconductors_ai")
            self.assertTrue(memo["theme_summary_id"])
            self.assertIn("semiconductors_ai remains supported", memo["theme_view"])

    def test_research_task_add_sources_fetches_updates_memory_and_memo(self) -> None:
        server = LocalHtmlServer(
            "<html><head><title>NVDA Demand Check</title></head>"
            "<body><p>Data center demand growth remains strong.</p></body></html>"
        )
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
                _, created = api.post(
                    "/v1/portfolio-review/research-tasks",
                    {
                        "question": "Check whether NVDA demand thesis is still intact.",
                        "target_type": "company",
                        "symbol": "NVDA",
                        "sector": "semiconductors_ai",
                    },
                )
                task_id = created["research_task"]["task_id"]

                status, payload = api.post(
                    "/v1/portfolio-review/research-tasks/add-sources",
                    {
                        "task_id": task_id,
                        "source_type": "web_page",
                        "url": server.url,
                        "impact_direction": "supports_thesis",
                        "confidence": "high",
                    },
                )
                status_dossier, dossier_payload = api.get(f"/v1/portfolio-review/dossiers/research-task/{task_id}")
                status_sources, sources = api.get("/v1/portfolio-review/sources")
                status_evidence, evidence = api.get("/v1/portfolio-review/evidence")

                source_result = payload["source_results"][0]
                self.assertEqual(status, 200)
                self.assertEqual(payload["research_task"]["status"], "completed")
                self.assertEqual(payload["research_task"]["memo"]["stance"], "constructive")
                self.assertEqual(payload["research_task"]["memo"]["hypothesis_check"]["assessment"], "supported")
                self.assertEqual(payload["research_task"]["memo"]["evidence_quality"]["evidence_count"], 1)
                self.assertEqual(payload["research_task"]["memo"]["citations"][0]["source_ref"], source_result["source"]["source_id"])
                self.assertTrue(payload["research_task"]["memo"]["strategy_implications"])
                self.assertIn(source_result["evidence"]["evidence_id"], payload["research_task"]["memo"]["source_evidence_ids"])
                self.assertEqual(source_result["analysis"]["research_task_id"], task_id)
                self.assertEqual(source_result["evidence"]["symbol"], "US.NVDA")
                self.assertIn("semiconductors_ai", source_result["evidence"]["sector_tags"])
                self.assertTrue(source_result["company_summary"])
                self.assertEqual(status_sources, 200)
                self.assertEqual(sources["sources"][0]["title"], "NVDA Demand Check")
                self.assertEqual(status_evidence, 200)
                self.assertIn("thesis_support", evidence["evidence"][0]["classification_tags"])
                self.assertEqual(status_dossier, 200)
                self.assertEqual(dossier_payload["dossier"]["counts"]["sources"], 1)
        finally:
            server.close()

    def test_deep_research_results_ingest_updates_memory_and_suggestions(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            _, created = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Deep review NVDA demand and valuation risk.",
                    "target_type": "company",
                    "symbol": "NVDA",
                    "sector": "semiconductors_ai",
                    "research_mode": "deep_research",
                    "deep_research_brief": "Check demand, margins, valuation, and export restrictions.",
                },
            )
            task_id = created["research_task"]["task_id"]
            run_status, run_payload = api.post(
                "/v1/portfolio-review/research-tasks/deep-research-runs",
                {"task_id": task_id},
            )
            run_id = run_payload["deep_research_run"]["run_id"]
            status_show_run, shown_run = api.get(f"/v1/portfolio-review/deep-research-runs/{run_id}")
            status_running, running_payload = api.post(
                "/v1/portfolio-review/deep-research-runs/status",
                {"run_id": run_id, "status": "external_running", "note": "Started outside the app."},
            )

            status, payload = api.post(
                "/v1/portfolio-review/research-tasks/deep-research-results",
                {
                    "task_id": task_id,
                    "run_id": run_id,
                    "title": "Deep Research NVDA Thesis Update",
                    "summary": "Demand remains strong, but valuation is expensive and export restriction risk is rising.",
                    "report_markdown": "# NVDA Deep Research\n\nDemand remains strong, but export restriction risk is rising.",
                    "impact_direction": "weakens_thesis",
                    "confidence": "high",
                    "structured_analysis": {
                        "template_type": "company",
                        "current_stance": "cautious",
                        "confidence": "high",
                        "one_sentence_decision": "更新 thesis，等待估值和出口限制证据更清楚。",
                        "sections": {
                            "business_story": {
                                "title": "业务故事与当前争议",
                                "conclusion": "需求强但风险上升。",
                                "source_refs": [],
                                "impact_direction": "weakens_thesis",
                                "confidence": "high",
                            }
                        },
                        "watch_variables": ["export restrictions", "valuation"],
                        "source_summaries": [],
                    },
                    "sources": [
                        {
                            "source_type": "deep_research_report",
                            "title": "Export restriction full report",
                            "content": "Export restriction risk is rising for high-end AI chips.",
                            "impact_direction": "weakens_thesis",
                            "confidence": "high",
                        }
                    ],
                },
            )
            status_suggestions, suggestions = api.get("/v1/portfolio-review/investment-suggestions")
            status_company, company = api.get("/v1/portfolio-review/dossiers/company/NVDA")
            status_runs, runs = api.get("/v1/portfolio-review/deep-research-runs")

            self.assertEqual(run_status, 200)
            self.assertEqual(run_payload["deep_research_run"]["task_id"], task_id)
            self.assertEqual(run_payload["deep_research_run"]["status"], "instructions_ready")
            self.assertEqual(run_payload["deep_research_run"]["result_endpoint"], "/v1/portfolio-review/research-tasks/deep-research-results")
            self.assertEqual(run_payload["deep_research_run"]["live_trading"], "forbidden")
            self.assertIn("execution_instructions", run_payload["deep_research_run"])
            self.assertIn("operator_package_paths", run_payload)
            self.assertTrue(Path(run_payload["operator_package_paths"]["prompt"]).exists())
            self.assertTrue(Path(run_payload["operator_package_paths"]["result_payload_template"]).exists())
            self.assertTrue(Path(run_payload["operator_package_paths"]["package"]).exists())
            self.assertEqual(status_show_run, 200)
            self.assertEqual(shown_run["operator_package"]["run_id"], run_id)
            self.assertIn("prompt_markdown", shown_run["operator_package"])
            self.assertEqual(shown_run["operator_package"]["live_trading"], "forbidden")
            self.assertEqual(status_running, 200)
            self.assertEqual(running_payload["deep_research_run"]["status"], "external_running")
            self.assertEqual(running_payload["deep_research_run"]["notes"], "Started outside the app.")
            self.assertEqual(status, 200)
            self.assertEqual(payload["research_task"]["status"], "completed")
            self.assertEqual(payload["research_task"]["deep_research_package"]["status"], "results_ingested")
            self.assertEqual(payload["research_task"]["deep_research_package"]["result_source_count"], 3)
            self.assertEqual(payload["deep_research_run"]["status"], "results_ingested")
            self.assertEqual(payload["deep_research_run"]["result_source_count"], 3)
            self.assertEqual(payload["deep_research_run"]["result_suggestion_count"], 1)
            self.assertEqual(len(payload["source_results"]), 3)
            self.assertEqual(payload["source_results"][0]["source"]["source_type"], "deep_research_summary")
            self.assertEqual(payload["source_results"][0]["investment_suggestion"]["source_origin"], "direct_user_information")
            self.assertEqual(
                payload["source_results"][0]["source"]["structured_analysis"]["current_stance"],
                "cautious",
            )
            self.assertEqual(
                payload["source_results"][0]["analysis"]["structured_analysis"]["sections"]["business_story"]["conclusion"],
                "需求强但风险上升。",
            )
            self.assertEqual(payload["source_results"][1]["source"]["source_type"], "deep_research_full_report")
            self.assertIn("NVDA Deep Research", payload["source_results"][1]["source"]["content"])
            self.assertEqual(payload["source_results"][1]["investment_suggestion"], {})
            self.assertEqual(payload["source_results"][2]["source"]["source_type"], "deep_research_report")
            self.assertEqual(payload["source_results"][2]["investment_suggestion"], {})
            self.assertEqual(status_runs, 200)
            self.assertEqual(runs["deep_research_runs"][0]["run_id"], run_id)
            self.assertEqual(runs["deep_research_runs"][0]["status"], "results_ingested")
            self.assertEqual(status_suggestions, 200)
            self.assertTrue(any(item["suggestion_type"] == "update_thesis" for item in suggestions["investment_suggestions"]))
            self.assertEqual(status_company, 200)
            self.assertEqual(company["dossier"]["latest"]["stance"], "cautious")
            self.assertIn("Valuation and multiple sensitivity", company["dossier"]["latest"]["key_variables"])

    def test_deep_research_run_requires_deep_research_task(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            _, created = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Local review NVDA.",
                    "target_type": "company",
                    "symbol": "NVDA",
                    "research_mode": "local",
                },
            )

            status, payload = api.post(
                "/v1/portfolio-review/research-tasks/deep-research-runs",
                {"task_id": created["research_task"]["task_id"]},
            )

            self.assertEqual(status, 400)
            self.assertEqual(payload["error"]["code"], "INVALID_DEEP_RESEARCH_RUN")

    def test_deep_research_results_inbox_processes_result_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            _, created = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Deep review AI infrastructure theme.",
                    "target_type": "sector",
                    "sector": "ai_infrastructure",
                    "research_mode": "deep_research",
                    "deep_research_brief": "Check demand, capex, power, margins, and valuation risk.",
                },
            )
            task_id = created["research_task"]["task_id"]
            _, run_payload = api.post(
                "/v1/portfolio-review/research-tasks/deep-research-runs",
                {"task_id": task_id},
            )
            run_id = run_payload["deep_research_run"]["run_id"]
            inbox = Path(tmpdir) / "deep_research_results_inbox"
            inbox.mkdir()
            result_file = inbox / "ai_infrastructure_result.json"
            result_file.write_text(
                json.dumps(
                    {
                        "run_id": run_id,
                        "title": "AI infrastructure deep research",
                        "summary": "Power constraints may slow deployment, but long-term demand remains constructive.",
                        "impact_direction": "weakens_thesis",
                        "confidence": "medium",
                    }
                ),
                encoding="utf-8",
            )

            result = process_deep_research_results_inbox(
                inbox_root=inbox,
                runs_root=tmpdir,
                thesis_registry_path=f"{tmpdir}/thesis.json",
            )
            status_runs, runs = api.get("/v1/portfolio-review/deep-research-runs")
            status_suggestions, suggestions = api.get("/v1/portfolio-review/investment-suggestions")

            self.assertEqual(result["processed_count"], 1)
            self.assertEqual(result["failed_count"], 0)
            self.assertFalse(result_file.exists())
            self.assertTrue((inbox / "processed").exists())
            self.assertEqual(status_runs, 200)
            self.assertEqual(runs["deep_research_runs"][0]["status"], "results_ingested")
            self.assertEqual(status_suggestions, 200)
            self.assertEqual(suggestions["investment_suggestions"][0]["source_origin"], "direct_user_information")

    def test_deep_research_automation_run_once_creates_missing_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            _, created = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Deep review robotics theme.",
                    "target_type": "sector",
                    "sector": "robotics",
                    "research_mode": "deep_research",
                    "deep_research_brief": "Check demand, margin, competition, and valuation.",
                },
            )
            task_id = created["research_task"]["task_id"]

            status, payload = api.post("/v1/portfolio-review/deep-research-automation/run-once", {})
            status_runs, runs = api.get("/v1/portfolio-review/deep-research-runs")

            self.assertEqual(status, 200)
            cycle = payload["deep_research_automation"]
            self.assertEqual(cycle["created_run_count"], 1)
            self.assertEqual(cycle["created_runs"][0]["deep_research_run"]["task_id"], task_id)
            self.assertTrue(Path(cycle["created_runs"][0]["operator_package_paths"]["prompt"]).exists())
            self.assertEqual(cycle["inbox"]["processed_count"], 0)
            self.assertEqual(cycle["live_trading"], "forbidden")
            self.assertEqual(status_runs, 200)
            self.assertEqual(runs["deep_research_runs"][0]["task_id"], task_id)

            status_again, payload_again = api.post("/v1/portfolio-review/deep-research-automation/run-once", {})

            self.assertEqual(status_again, 200)
            self.assertEqual(payload_again["deep_research_automation"]["created_run_count"], 0)

    def test_deep_research_operator_claim_next_creates_and_claims_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            _, created = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Deep review quantum computing theme.",
                    "target_type": "sector",
                    "sector": "quantum_computing",
                    "research_mode": "deep_research",
                    "deep_research_brief": "Check commercialization, funding, and valuation risk.",
                },
            )
            task_id = created["research_task"]["task_id"]

            status, payload = api.post("/v1/portfolio-review/deep-research-automation/claim-next", {})
            status_runs, runs = api.get("/v1/portfolio-review/deep-research-runs")

            self.assertEqual(status, 200)
            claim = payload["deep_research_operator_claim"]
            self.assertTrue(claim["claimed"])
            self.assertEqual(claim["created_run_count"], 1)
            self.assertEqual(claim["deep_research_run"]["task_id"], task_id)
            self.assertEqual(claim["deep_research_run"]["status"], "external_running")
            self.assertEqual(claim["operator_package"]["task_id"], task_id)
            self.assertTrue(Path(claim["operator_package_paths"]["package"]).exists())
            self.assertTrue(Path(claim["operator_package_paths"]["computer_use_handoff"]).exists())
            self.assertEqual(claim["live_trading"], "forbidden")
            self.assertEqual(status_runs, 200)
            self.assertEqual(runs["deep_research_runs"][0]["status"], "external_running")

            status_state, state_payload = api.get("/v1/portfolio-review/deep-research-automation/operator-state")
            operator_state = state_payload["deep_research_operator_state"]

            status_again, payload_again = api.post("/v1/portfolio-review/deep-research-automation/claim-next", {})

            self.assertEqual(status_state, 200)
            self.assertEqual(operator_state["running_count"], 1)
            self.assertEqual(operator_state["ready_count"], 0)
            self.assertEqual(operator_state["package_count"], 1)
            self.assertEqual(
                operator_state["operator_contract"],
                "claim-next -> ChatGPT Deep Research web submit -> result inbox/API -> Investment Suggestions",
            )
            self.assertEqual(operator_state["live_trading"], "forbidden")
            self.assertEqual(status_again, 200)
            self.assertFalse(payload_again["deep_research_operator_claim"]["claimed"])

    def test_deep_research_web_submission_status_records_chatgpt_url(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")
            _, created = api.post(
                "/v1/portfolio-review/research-tasks",
                {
                    "question": "Deep review QQQ public ETF context.",
                    "target_type": "etf",
                    "symbol": "QQQ",
                    "research_mode": "deep_research",
                    "deep_research_brief": "Check public ETF structure and risk drivers.",
                },
            )
            _, run_payload = api.post(
                "/v1/portfolio-review/research-tasks/deep-research-runs",
                {"task_id": created["research_task"]["task_id"]},
            )
            run_id = run_payload["deep_research_run"]["run_id"]

            status, payload = api.post(
                "/v1/portfolio-review/deep-research-runs/status",
                {
                    "run_id": run_id,
                    "status": "web_submitted",
                    "note": "Submitted to ChatGPT Deep Research.",
                    "conversation_url": "https://chatgpt.com/c/test-run",
                    "submitted_at": "2026-06-14T00:00:00Z",
                    "browser_operator": "chrome_web_gpt_deep_research",
                    "prompt_sha256": "abc123",
                },
            )
            status_state, state_payload = api.get("/v1/portfolio-review/deep-research-automation/operator-state")

            self.assertEqual(status, 200)
            self.assertEqual(payload["deep_research_run"]["status"], "web_submitted")
            self.assertEqual(payload["deep_research_run"]["web_submission"]["conversation_url"], "https://chatgpt.com/c/test-run")
            self.assertEqual(payload["deep_research_run"]["web_submission"]["browser_operator"], "chrome_web_gpt_deep_research")
            self.assertEqual(status_state, 200)
            self.assertEqual(state_payload["deep_research_operator_state"]["web_submitted_count"], 1)
            self.assertEqual(state_payload["deep_research_operator_state"]["status"], "running")

    def test_empty_risk_analytics_endpoint(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, payload = api.get("/v1/portfolio-review/risk-analytics")

            self.assertEqual(status, 200)
            self.assertIn("risk_analytics", payload)

    def test_market_data_endpoints_degrade_when_unconfigured(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(
                runs_root=tmpdir,
                thesis_registry_path=f"{tmpdir}/thesis.json",
                market_data_adapter=UnconfiguredMarketDataAdapter(),
            )

            status, payload = api.get("/v1/portfolio-review/market-data/status")
            quote_status, quote = api.post("/v1/portfolio-review/market-data/quote", {"symbol": "NVDA"})
            options_status, options = api.post(
                "/v1/portfolio-review/market-data/options",
                {"symbol": "NVDA", "expiry": "2026-09-18"},
            )

            self.assertEqual(status, 200)
            self.assertEqual(payload["market_data"]["status"], "data_unavailable")
            self.assertEqual(quote_status, 200)
            self.assertEqual(quote["quote"]["symbol"], "US.NVDA")
            self.assertEqual(options_status, 200)
            self.assertIn("iv", options["option_chain"]["missing_fields"])

    def test_market_data_options_endpoint_uses_configured_adapter(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            adapter = FakeMarketDataAdapter()
            api = PortfolioReviewApi(
                runs_root=tmpdir,
                thesis_registry_path=f"{tmpdir}/thesis.json",
                market_data_adapter=adapter,
            )

            options_status, options = api.post(
                "/v1/portfolio-review/market-data/options",
                {"symbol": "NVDA", "expiry": "2026-09-18", "option_type": "CALL"},
            )

            self.assertEqual(options_status, 200)
            self.assertEqual(adapter.option_request, ("NVDA", "2026-09-18", "CALL"))
            self.assertEqual(options["option_chain"]["status"], "ok")
            self.assertEqual(options["option_chain"]["contracts"][0]["code"], "US.NVDA260918C150000")


def write_snapshot(
    path: Path,
    captured_at: str,
    *,
    total_assets: float,
    cash: float,
    positions: list[dict],
    status: str = "ok",
) -> None:
    path.write_text(
        json.dumps(
            {
                "status": status,
                "account": {
                    "snapshot_id": path.stem,
                    "captured_at": captured_at,
                    "total_assets": total_assets,
                    "cash": cash,
                    "market_value": sum(float(item["market_value"]) for item in positions),
                },
                "positions": positions,
            }
        ),
        encoding="utf-8",
    )


def snapshot_position(symbol: str, quantity: float, price: float, market_value: float, today_pl: float = 0.0) -> dict:
    return {
        "symbol": symbol,
        "asset_class": "EQUITY",
        "quantity": quantity,
        "market_price": price,
        "market_value": market_value,
        "raw": {"today_pl_val": today_pl},
    }


class FakeMarketDataAdapter:
    provider = "fake"

    def __init__(self) -> None:
        self.option_request = None

    def get_quote(self, symbol: str) -> dict:
        return {"status": "ok", "symbol": symbol}

    def get_option_chain(self, symbol: str, expiry: str = "", option_type: str = "ALL") -> dict:
        self.option_request = (symbol, expiry, option_type)
        return {
            "status": "ok",
            "symbol": "US.NVDA",
            "contracts": [{"code": "US.NVDA260918C150000"}],
        }


class LocalHtmlServer:
    def __init__(self, html: str) -> None:
        self.html = html
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                body = outer.html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address
        self.url = f"http://{host}:{port}/note"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
