import json
import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.auto_dream import latest_auto_dream, run_auto_dream


class AutoDreamTest(unittest.TestCase):
    def test_auto_dream_updates_user_memory_and_writes_latest_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            latest = root / "portfolio_reviews" / "latest.json"
            latest.parent.mkdir(parents=True)
            latest.write_text(
                json.dumps(
                    {
                        "review_id": "rev_1",
                        "created_at": "2026-06-26T00:00:00Z",
                        "review_type": "daily",
                        "account_mode": "manual_snapshot",
                        "account_snapshot_id": "snap_1",
                        "positions": [],
                        "risk_checks": [],
                        "suggested_actions": [],
                        "no_action_symbols": [],
                        "information_impacts": [],
                        "status": "completed",
                        "live_trading": "forbidden",
                        "account_summary": {"total_assets": 1000, "cash": 250},
                        "exposure_summary": {
                            "cash_weight": 0.25,
                            "asset_class_weights": {},
                            "theme_weights": {"mega_cap_ai": 0.18},
                        },
                    }
                ),
                encoding="utf-8",
            )

            report = run_auto_dream(root, run_date="2026-06-26")
            loaded = latest_auto_dream(root / "auto_dream")

            self.assertEqual(report["status"], "completed")
            self.assertEqual(report["run_date"], "2026-06-26")
            self.assertEqual(report["live_trading"], "forbidden")
            self.assertEqual(loaded["dream_id"], report["dream_id"])
            self.assertTrue((root / "auto_dream" / "2026-06-26.json").exists())
            self.assertGreaterEqual(report["context_digest"]["user_memory_entries_after"], 1)
            self.assertIn("system_hygiene", report)
            self.assertIn("next_day_worklist", report)
            self.assertIn("proposed_cleanups", report)
            self.assertIn("mutation_scope", report["policy"])

    def test_auto_dream_runs_once_per_date_unless_forced(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)

            first = run_auto_dream(root, run_date="2026-06-26")
            second = run_auto_dream(root, run_date="2026-06-26")
            forced = run_auto_dream(root, run_date="2026-06-26", force=True)

            self.assertEqual(first["status"], "completed")
            self.assertEqual(second["status"], "skipped")
            self.assertEqual(second["reason"], "already_ran_today")
            self.assertEqual(forced["status"], "completed")
            self.assertNotEqual(first["dream_id"], forced["dream_id"])


if __name__ == "__main__":
    unittest.main()
