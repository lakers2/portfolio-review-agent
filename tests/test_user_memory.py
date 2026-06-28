import json
import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.user_memory import (
    build_memory_entry,
    load_user_memory,
    refresh_user_memory_from_system,
    upsert_memory_entries,
)


class UserMemoryTest(unittest.TestCase):
    def test_upsert_reinforces_existing_memory_and_builds_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            entry = build_memory_entry(
                "trading_style",
                "User prefers thesis-first decisions.",
                "manual",
                confidence="medium",
            )
            upsert_memory_entries([entry], root)
            upsert_memory_entries([build_memory_entry("trading_style", entry["text"], "manual", confidence="high")], root)

            memory = load_user_memory(root)
            self.assertEqual(len(memory["memory_entries"]), 1)
            self.assertEqual(memory["memory_entries"][0]["observations"], 2)
            self.assertEqual(memory["memory_entries"][0]["confidence"], "high")
            self.assertIn("thesis-first", memory["profile"]["summary"])

    def test_refresh_user_memory_infers_preferences_from_review(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            latest = root / "portfolio_reviews" / "latest.json"
            latest.parent.mkdir(parents=True)
            latest.write_text(
                json.dumps(
                    {
                        "review_id": "rev_1",
                        "exposure_summary": {
                            "cash_weight": 0.22,
                            "asset_class_weights": {"OPTION": 0.04},
                            "theme_weights": {"semiconductors_ai": 0.31},
                        },
                        "risk_checks": [
                            {
                                "name": "theme_concentration",
                                "status": "WARN",
                                "severity": "medium",
                                "affected_theme": "semiconductors_ai",
                                "reason": "Theme weight is above preferred limit.",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            memory = refresh_user_memory_from_system(root)
            texts = "\n".join(entry["text"] for entry in memory["memory_entries"])
            self.assertIn("cash liquidity", texts)
            self.assertIn("options", texts)
            self.assertIn("semiconductors_ai", texts)
            self.assertIn("theme_concentration", texts)


if __name__ == "__main__":
    unittest.main()
