import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.company_memory import (
    list_company_summaries,
    list_company_summary_versions,
    update_company_summary_from_analysis,
)
from portfolio_review_agent.information_import import build_information_analysis


class CompanyMemoryTest(unittest.TestCase):
    def test_company_summary_versions_are_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            supportive = build_information_analysis(
                summary="Data center demand remains strong.",
                primary_symbol="NVDA",
                impact_direction="supports_thesis",
                confidence="medium",
                source_ref="note_1",
            )
            negative = build_information_analysis(
                summary="Export restriction risk is rising.",
                primary_symbol="NVDA",
                impact_direction="weakens_thesis",
                confidence="high",
                source_ref="note_2",
            )

            first = update_company_summary_from_analysis(supportive, tmpdir)
            second = update_company_summary_from_analysis(negative, tmpdir)
            latest = list_company_summaries(tmpdir)
            versions = list_company_summary_versions("NVDA", tmpdir)

            self.assertEqual(first.version, 1)
            self.assertEqual(second.version, 2)
            self.assertEqual(second.previous_summary_id, first.summary_id)
            self.assertEqual(latest[0]["stance"], "cautious")
            self.assertEqual(len(versions), 2)
            self.assertTrue(Path(tmpdir, "US_NVDA", "latest.json").exists())
            self.assertIn("Data center demand remains strong.", second.key_bull_points)
            self.assertIn("Export restriction risk is rising.", second.key_bear_points)
            self.assertIn("Demand and revenue growth", second.key_variables)
            self.assertIn("Regulatory and policy risk", second.key_variables)
            self.assertEqual(second.latest_information[-1], "Export restriction risk is rising.")
            self.assertIn("stance changed from constructive to cautious", second.change_explanation)
            self.assertEqual(second.summary_delta["stance_before"], "constructive")
            self.assertEqual(second.summary_delta["stance_after"], "cautious")
            self.assertEqual(second.summary_delta["source_ref"], "note_2")

    def test_company_summary_tracks_valuation_notes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            valuation = build_information_analysis(
                summary="Valuation is expensive but free cash flow remains strong.",
                primary_symbol="MSFT",
                impact_direction="neutral",
                confidence="medium",
                source_ref="valuation_note",
            )

            summary = update_company_summary_from_analysis(valuation, tmpdir)

            self.assertIsNotNone(summary)
            assert summary is not None
            self.assertIn("Valuation and multiple sensitivity", summary.key_variables)
            self.assertIn("Cash flow durability", summary.key_variables)
            self.assertEqual(summary.valuation_notes, ["Valuation is expensive but free cash flow remains strong."])

    def test_analysis_without_symbol_does_not_create_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            analysis = build_information_analysis(summary="Macro note only.")

            summary = update_company_summary_from_analysis(analysis, tmpdir)

            self.assertIsNone(summary)
            self.assertEqual(list_company_summaries(tmpdir), [])


if __name__ == "__main__":
    unittest.main()
