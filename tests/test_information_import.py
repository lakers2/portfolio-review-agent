import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.information_import import build_information_analysis, write_information_analysis
from portfolio_review_agent.portfolio_review import load_information_analyses


class InformationImportTest(unittest.TestCase):
    def test_write_and_load_manual_information_analysis(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            analysis = build_information_analysis(
                summary="AI demand remains strong.",
                primary_symbol="NVDA",
                related_symbols=["SMH"],
                sector_tags=["semiconductors_ai"],
                impact_direction="supports_thesis",
                confidence="medium",
                source_ref="advisor_note",
            )
            path = write_information_analysis(analysis, tmpdir)
            loaded = load_information_analyses(tmpdir)

            self.assertTrue(Path(path).exists())
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0]["instrument_scope"]["primary_symbol"], "US.NVDA")
            self.assertEqual(loaded[0]["instrument_scope"]["related_symbols"], ["US.SMH"])
            self.assertEqual(loaded[0]["impact_direction"], "supports_thesis")
            self.assertEqual(loaded[0]["impact_classification"]["direction"], "supports_thesis")
            self.assertIn("thesis_support", loaded[0]["impact_classification"]["tags"])
            self.assertIn("growth", loaded[0]["impact_classification"]["tags"])

    def test_information_classification_marks_contradiction_and_risks(self) -> None:
        analysis = build_information_analysis(
            summary="Export restriction may invalidate the thesis and pressure gross margin.",
            primary_symbol="NVDA",
            impact_direction="contradicts_thesis",
            confidence="high",
        )

        classification = analysis["impact_classification"]
        self.assertTrue(classification["contradiction"])
        self.assertEqual(classification["review_priority"], "high")
        self.assertIn("thesis_contradiction", classification["tags"])
        self.assertIn("regulatory_risk", classification["tags"])
        self.assertIn("margin_risk", classification["tags"])


if __name__ == "__main__":
    unittest.main()
