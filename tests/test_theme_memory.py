import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.information_import import build_information_analysis
from portfolio_review_agent.theme_memory import (
    list_theme_summaries,
    list_theme_summary_versions,
    primary_theme_summaries,
    update_theme_summaries_from_analysis,
)


class ThemeMemoryTest(unittest.TestCase):
    def test_theme_summary_versions_are_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            supportive = build_information_analysis(
                summary="AI infrastructure demand remains strong.",
                primary_symbol="NVDA",
                sector_tags=["semiconductors_ai"],
                impact_direction="supports_thesis",
                confidence="medium",
                source_ref="theme_note_1",
            )
            negative = build_information_analysis(
                summary="AI capex growth may slow next year.",
                primary_symbol="NVDA",
                sector_tags=["semiconductors_ai"],
                impact_direction="weakens_thesis",
                confidence="high",
                source_ref="theme_note_2",
            )

            first = update_theme_summaries_from_analysis(supportive, tmpdir)
            second = update_theme_summaries_from_analysis(negative, tmpdir)
            latest = list_theme_summaries(tmpdir)
            versions = list_theme_summary_versions("semiconductors_ai", tmpdir)

            self.assertEqual(first[0]["version"], 1)
            self.assertEqual(second[0]["version"], 2)
            self.assertEqual(second[0]["previous_summary_id"], first[0]["summary_id"])
            self.assertEqual(latest[0]["stance"], "cautious")
            self.assertEqual(len(versions), 2)
            self.assertTrue(Path(tmpdir, "semiconductors_ai", "latest.json").exists())
            self.assertIn("US.NVDA", second[0]["related_symbols"])
            self.assertIn("AI infrastructure demand remains strong.", second[0]["supporting_points"])
            self.assertIn("AI capex growth may slow next year.", second[0]["risk_points"])
            self.assertIn("Theme demand and revenue growth", second[0]["key_variables"])
            self.assertIn("Related company: US.NVDA", second[0]["key_variables"])
            self.assertEqual(second[0]["latest_information"][-1], "AI capex growth may slow next year.")
            self.assertIn("stance changed from constructive to cautious", second[0]["change_explanation"])
            self.assertEqual(second[0]["summary_delta"]["stance_before"], "constructive")
            self.assertEqual(second[0]["summary_delta"]["stance_after"], "cautious")
            self.assertEqual(second[0]["summary_delta"]["source_ref"], "theme_note_2")

    def test_symbol_theme_rule_creates_theme_without_sector_tag(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            analysis = build_information_analysis(
                summary="Cloud demand remains healthy.",
                primary_symbol="MSFT",
                impact_direction="supports_thesis",
            )

            summaries = update_theme_summaries_from_analysis(analysis, tmpdir)

            self.assertEqual(summaries[0]["theme"], "mega_cap_ai_cloud")
            self.assertEqual(summaries[0]["related_symbols"], ["US.MSFT"])

    def test_explicit_sector_tag_prevents_symbol_rule_theme_duplication(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            analysis = build_information_analysis(
                summary="AI infrastructure demand remains broad across compute, memory, networking, and power.",
                primary_symbol="NVDA",
                related_symbols=["MSFT", "AMZN"],
                sector_tags=["AI 产业链"],
                impact_direction="supports_thesis",
                confidence="high",
            )

            summaries = update_theme_summaries_from_analysis(analysis, tmpdir)
            themes = {item["theme"] for item in list_theme_summaries(tmpdir)}

            self.assertEqual([item["theme"] for item in summaries], ["AI 产业链"])
            self.assertEqual(themes, {"AI 产业链"})

    def test_theme_aliases_collapse_to_canonical_theme(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            analysis = build_information_analysis(
                summary="Memory, DRAM, and AI chips sentiment is weakening.",
                primary_symbol="MU",
                sector_tags=["memory", "DRAM", "AI chips", "semiconductors_ai"],
                impact_direction="weakens_thesis",
                confidence="medium",
            )

            summaries = update_theme_summaries_from_analysis(analysis, tmpdir)
            themes = {item["theme"] for item in list_theme_summaries(tmpdir)}

            self.assertEqual([item["theme"] for item in summaries], ["semiconductors_ai"])
            self.assertEqual(themes, {"semiconductors_ai"})

    def test_primary_theme_summaries_prefers_research_theme_over_proxy_tags(self) -> None:
        source_ids = ["pia_same"]
        summaries = [
            {"theme": "mega_cap_ai_cloud", "source_analysis_ids": source_ids, "created_at": "2026-01-01T00:00:00Z"},
            {"theme": "industry", "source_analysis_ids": source_ids, "created_at": "2026-01-01T00:00:00Z"},
            {"theme": "AI 产业链", "source_analysis_ids": source_ids, "created_at": "2026-01-01T00:00:00Z"},
            {"theme": "fintech / brokerage / crypto trading", "source_analysis_ids": ["pia_other"], "created_at": "2026-01-02T00:00:00Z"},
            {"theme": "Robinhood", "source_analysis_ids": ["pia_other"], "created_at": "2026-01-02T00:00:00Z"},
        ]

        primary = primary_theme_summaries(summaries)

        self.assertEqual(
            [item["theme"] for item in primary],
            ["AI 产业链", "fintech / brokerage / crypto trading"],
        )


if __name__ == "__main__":
    unittest.main()
