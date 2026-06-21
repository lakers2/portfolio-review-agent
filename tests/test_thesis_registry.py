import json
import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.thesis import load_thesis_registry, mark_thesis_reviewed, upsert_thesis


class ThesisRegistryTest(unittest.TestCase):
    def test_load_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "thesis.json"
            path.write_text(
                json.dumps({"theses": [{"symbol": "NVDA", "thesis_id": "thesis_US_NVDA", "why_hold": "AI"}]}),
                encoding="utf-8",
            )

            registry = load_thesis_registry(path)

            self.assertIn("US.NVDA", registry)
            self.assertEqual(registry["US.NVDA"].why_hold, "AI")

    def test_missing_registry_returns_empty(self) -> None:
        registry = load_thesis_registry("/tmp/not-a-real-thesis-registry.json")
        self.assertEqual(registry, {})

    def test_upsert_and_mark_reviewed(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "thesis.json"

            record = upsert_thesis(
                "NVDA",
                "AI data center growth.",
                path=path,
                role="core",
                base_case=["Data center demand remains strong."],
                bear_case=["Export restrictions worsen."],
                invalidation=["Data center growth slows materially."],
                source_refs=["advisor_2026_06_12"],
            )
            updated = upsert_thesis(
                "NVDA",
                "",
                path=path,
                source_refs=["advisor_2026_06_12", "blog_note"],
            )
            reviewed = mark_thesis_reviewed("US.NVDA", path)
            registry = load_thesis_registry(path)

            self.assertEqual(record.symbol, "US.NVDA")
            self.assertIn("Data center demand remains strong.", updated.base_case)
            self.assertIn("Export restrictions worsen.", updated.bear_case)
            self.assertIn("Data center growth slows materially.", updated.invalidation)
            self.assertEqual(updated.source_refs, ["advisor_2026_06_12", "blog_note"])
            self.assertEqual(registry["US.NVDA"].role, "core")
            self.assertTrue(reviewed.last_reviewed_at)


if __name__ == "__main__":
    unittest.main()
