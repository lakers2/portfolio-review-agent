import plistlib
import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.json_store import JsonStore
from portfolio_review_agent.investment_suggestions import (
    build_investment_suggestion,
    list_investment_suggestions,
    write_investment_suggestion,
)
from portfolio_review_agent.launchd import build_launchd_plist, build_x_blogger_monitor_launchd_plan
from portfolio_review_agent.x_blogger_tracking import build_x_blogger_tracking
from portfolio_review_agent.x_blogger_monitor import (
    build_x_post_source,
    fetch_x_blogger_posts,
    normalize_blogger_handle,
    parse_twitter_posts,
    run_x_blogger_monitor,
    x_mcp_tool_payload,
)


class XBloggerMonitorTest(unittest.TestCase):
    def test_normalizes_x_url_to_handle(self) -> None:
        self.assertEqual(normalize_blogger_handle("https://x.com/aleabitoreddit"), "aleabitoreddit")
        self.assertEqual(normalize_blogger_handle("@aleabitoreddit"), "aleabitoreddit")

    def test_parse_twitter_posts_accepts_common_json_shapes(self) -> None:
        rows = parse_twitter_posts('{"posts":[{"id":"1","text":"NVDA demand update"}]}')

        self.assertEqual(rows[0]["id"], "1")
        self.assertEqual(rows[0]["text"], "NVDA demand update")

    def test_x_mcp_tool_payload_extracts_text_json(self) -> None:
        payload = x_mcp_tool_payload(
            {
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": '{"data":[{"id":"1","text":"Photonics update"}]}',
                        }
                    ],
                    "isError": False,
                }
            }
        )

        self.assertEqual(payload["data"][0]["text"], "Photonics update")

    def test_unknown_x_backend_fails_cleanly(self) -> None:
        result = fetch_x_blogger_posts("@aleabitoreddit", backend="unknown")

        self.assertFalse(result["ok"])
        self.assertIn("Unknown X backend", result["error"])

    def test_x_post_source_keeps_chinese_translation_for_english_text(self) -> None:
        source = build_x_post_source(
            {
                "post_id": "100",
                "text": "Watch valuation risk before adding to crowded AI winners.",
                "url": "https://x.com/aleabitoreddit/status/100",
                "raw": {"id": "100", "text": "Watch valuation risk before adding to crowded AI winners."},
            },
            "aleabitoreddit",
        )

        translation = source["translations"]["zh-CN"]
        self.assertEqual(translation["source_language"], "en")
        self.assertIn("中文翻译", translation["content"])
        self.assertIn("估值风险", translation["content"])

    def test_monitor_routes_new_posts_into_review_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            JsonStore(tmpdir).write_json(
                "portfolio_reviews/latest.json",
                {
                    "review_id": "review_test",
                    "created_at": "2026-06-28T00:00:00Z",
                    "account_snapshot_id": "snap_test",
                    "positions": [
                        {
                            "symbol": "US.NVDA",
                            "asset_class": "EQUITY",
                            "weight": 0.25,
                            "market_value": 25000,
                            "theme_tags": ["semiconductors_ai"],
                        }
                    ],
                },
            )

            result = run_x_blogger_monitor(
                bloggers=["https://x.com/aleabitoreddit"],
                runs_root=tmpdir,
                fetcher=fake_fetcher,
            )

            blogger = result["bloggers"][0]
            self.assertEqual(result["status"], "completed")
            self.assertEqual(blogger["handle"], "aleabitoreddit")
            self.assertEqual(blogger["fetch_backend"], "")
            self.assertEqual(blogger["new_posts"], 2)
            self.assertTrue(Path(blogger["analysis_path"]).exists())
            self.assertTrue(Path(blogger["investment_suggestion_path"]).exists())
            self.assertTrue(Path(blogger["research_task_path"]).exists())
            self.assertEqual(blogger["account_impact"]["primary_symbol"], "US.NVDA")

            suggestion = JsonStore(tmpdir).read_json(
                Path(blogger["investment_suggestion_path"]).relative_to(tmpdir).as_posix()
            )
            self.assertEqual(suggestion["source_origin"], "x_blogger_monitor")
            self.assertEqual(len(suggestion["research_task_ids"]), 1)
            self.assertIn("Account impact:", suggestion["rationale"])

            source_paths = [Path(path) for path in blogger["source_paths"]]
            first_source = JsonStore(tmpdir).read_json(source_paths[0].relative_to(tmpdir).as_posix())
            self.assertIn("zh-CN", first_source["translations"])

    def test_monitor_skips_duplicate_posts_on_next_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            first = run_x_blogger_monitor(bloggers=["@aleabitoreddit"], runs_root=tmpdir, fetcher=fake_fetcher)
            second = run_x_blogger_monitor(bloggers=["@aleabitoreddit"], runs_root=tmpdir, fetcher=fake_fetcher)

            self.assertEqual(first["bloggers"][0]["new_posts"], 2)
            self.assertEqual(second["bloggers"][0]["status"], "no_new_posts")
            self.assertEqual(second["bloggers"][0]["duplicate_posts"], 2)

    def test_x_blogger_tracking_lists_configured_blogger_with_latest_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            plist_path = root / "launchd" / "com.portfolio-review-agent.x-blogger-monitor.plist"
            plist_path.parent.mkdir(parents=True)
            plan = build_x_blogger_monitor_launchd_plan(tmpdir, blogger="https://x.com/aleabitoreddit")
            plist_path.write_bytes(plistlib.dumps(build_launchd_plist(plan), sort_keys=True))
            JsonStore(tmpdir).write_json(
                "x_blogger_monitor/latest.json",
                {
                    "run_id": "xmon_test",
                    "created_at": "2026-06-29T07:00:00Z",
                    "status": "completed",
                    "bloggers": [
                        {
                            "handle": "aleabitoreddit",
                            "status": "completed",
                            "fetched_posts": 20,
                            "new_posts": 2,
                            "duplicate_posts": 18,
                        }
                    ],
                },
            )

            payload = build_x_blogger_tracking(tmpdir)

            self.assertEqual(payload["count"], 1)
            self.assertEqual(payload["last_run_id"], "xmon_test")
            self.assertEqual(payload["bloggers"][0]["handle"], "aleabitoreddit")
            self.assertEqual(payload["bloggers"][0]["new_posts"], 2)
            self.assertEqual(payload["schedule"]["hour"], 7)

    def test_x_blogger_suggestions_dedupe_by_digest_source(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "investment_suggestions"
            old = build_investment_suggestion(
                suggestion_type="research_more",
                recommendation="Research portfolio further; current information is not enough for a trade decision.",
                rationale="Same X digest.",
                source_refs=["src_digest"],
                source_origin="x_blogger_monitor",
            )
            old["created_at"] = "2026-06-28T05:00:00Z"
            latest = build_investment_suggestion(
                suggestion_type="research_more",
                recommendation="Research US.MU further; current information is not enough for a trade decision.",
                rationale="Same X digest with account match.",
                affected_symbols=["US.MU"],
                source_refs=["src_digest"],
                source_origin="x_blogger_monitor",
            )
            latest["created_at"] = "2026-06-28T23:00:00Z"
            write_investment_suggestion(old, root)
            write_investment_suggestion(latest, root)

            rows = list_investment_suggestions(root)
            by_id = {row["suggestion_id"]: row for row in rows}

            self.assertFalse(by_id[latest["suggestion_id"]]["is_duplicate"])
            self.assertTrue(by_id[old["suggestion_id"]]["is_duplicate"])
            self.assertEqual(by_id[old["suggestion_id"]]["duplicate_of"], latest["suggestion_id"])


def fake_fetcher(handle: str, limit: int) -> dict:
    return {
        "ok": True,
        "posts": [
            {
                "id": "100",
                "text": "NVDA and AI semiconductor capex remain the main market question.",
                "created_at": "2026-06-28T01:00:00Z",
            },
            {
                "id": "101",
                "text": "Watch valuation risk before adding to crowded AI winners.",
                "created_at": "2026-06-28T02:00:00Z",
            },
        ][:limit],
    }


if __name__ == "__main__":
    unittest.main()
