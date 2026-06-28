import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.api_server import PortfolioReviewApi
from portfolio_review_agent.ask_agent import AskRuntime, ask_chat, list_ask_audit, list_ask_sessions
from portfolio_review_agent.ask_app import render_ask_app
from portfolio_review_agent.models import AccountMode, AccountSnapshot, AssetClass, PortfolioSnapshot, Position
from portfolio_review_agent.portfolio_review import build_portfolio_review, write_review_artifacts


class AskAgentTest(unittest.TestCase):
    def test_render_ask_app(self) -> None:
        html = render_ask_app()

        self.assertIn("Ask Agent", html)
        self.assertIn("/v1/portfolio-review/ask/chat", html)
        self.assertIn("Live trading is forbidden", html)

    def test_ask_chat_uses_latest_review_and_persists_session_and_audit(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot = PortfolioSnapshot(
                account=AccountSnapshot(
                    snapshot_id="ask_snapshot",
                    broker="moomoo",
                    account_id="12***89",
                    account_mode=AccountMode.REAL_READONLY_MOOMOO,
                    currency="USD",
                    cash=1000,
                    buying_power=1000,
                    total_assets=10000,
                    market_value=9000,
                    captured_at="2026-06-27T00:00:00Z",
                ),
                positions=[Position("US.NVDA", AssetClass.EQUITY, 10, 100, 250, 2500)],
            )
            review = build_portfolio_review(snapshot)
            write_review_artifacts(review, Path(tmpdir) / "portfolio_reviews")
            runtime = AskRuntime(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            result = ask_chat(
                "NVDA 如果加仓，需要满足哪些条件？请生成交易计划和组合风险审查。",
                runtime=runtime,
                mode="agent",
                permission_mode="yolo",
            )

            self.assertEqual(result["live_trading"], "forbidden")
            self.assertIn("## 结论", result["answer"])
            self.assertIn("live trading", result["answer"])
            self.assertTrue(any(item["tool"] == "generate_trade_plan" for item in result["tool_results"]))
            self.assertGreaterEqual(len(list_ask_sessions(tmpdir)), 1)
            self.assertGreaterEqual(len(list_ask_audit(tmpdir)), 1)

    def test_confirm_mode_returns_approvals_without_running_tools(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            runtime = AskRuntime(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            result = ask_chat(
                "请读取组合风险，每个工具都问我。",
                runtime=runtime,
                mode="agent",
                permission_mode="confirm",
            )

            self.assertGreaterEqual(len(result["approvals"]), 1)
            self.assertEqual(result["tool_results"], [])
            self.assertEqual(result["live_trading"], "forbidden")

    def test_api_routes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            api = PortfolioReviewApi(runs_root=tmpdir, thesis_registry_path=f"{tmpdir}/thesis.json")

            status, payload = api.post("/v1/portfolio-review/ask/chat", {"message": "组合现在有什么风险？"})
            sessions_status, sessions = api.get("/v1/portfolio-review/ask/sessions")
            audit_status, audit = api.get("/v1/portfolio-review/ask/audit")

            self.assertEqual(status, 200)
            self.assertEqual(payload["live_trading"], "forbidden")
            self.assertEqual(sessions_status, 200)
            self.assertEqual(len(sessions["sessions"]), 1)
            self.assertEqual(audit_status, 200)
            self.assertGreaterEqual(len(audit["audit"]), 1)


if __name__ == "__main__":
    unittest.main()
