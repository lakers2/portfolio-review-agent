import unittest

from portfolio_review_agent.deep_research_runs import build_deep_research_run, build_operator_prompt
from portfolio_review_agent.research_workflow import build_research_memo
from portfolio_review_agent.research_tasks import build_research_task


class ResearchWorkflowTest(unittest.TestCase):
    def test_deep_research_company_template_is_generated(self) -> None:
        task = build_research_task(
            question="Review NVDA after export-control news.",
            target_type="company",
            symbol="NVDA",
            research_mode="deep_research",
            deep_research_brief="Check demand, margins, valuation, and export restrictions.",
        )

        package = task["deep_research_package"]
        template = package["research_template"]

        self.assertEqual(package["output_language"], "zh-CN")
        self.assertTrue(any("简体中文" in item for item in package["language_instructions"]))
        self.assertEqual(package["template_type"], "company")
        self.assertEqual(template["template_type"], "company")
        self.assertIn("1_narrative", template["analysis_sections"])
        self.assertIn("11_moat", template["analysis_sections"])
        self.assertIn("13_Disagreement.md", template["artifact_plan"])
        self.assertTrue(any("question" in rule.lower() and "repeat" in rule.lower() for rule in template["context_controls"]))
        self.assertIn("valuation_notes", template["output_requirements"])
        self.assertIn("report_markdown", " ".join(template["output_requirements"]))
        contract = package["structured_output_contract"]
        self.assertEqual(contract["strictness"], "required")
        self.assertEqual(contract["required_sections"][0]["key"], "business_story")
        self.assertIn("portfolio_action_review", {item["key"] for item in contract["required_sections"]})
        self.assertIn("structured_analysis.sections", " ".join(contract["final_json_required_fields"]))
        self.assertIn("report_markdown", " ".join(contract["final_json_required_fields"]))
        self.assertTrue(any("China, export-control" in rule for rule in package["dynamic_expansion_rules"]))
        self.assertIn("company filings", " ".join(package["source_targets"]))

    def test_deep_research_industry_template_is_generated(self) -> None:
        task = build_research_task(
            question="Review AI infrastructure theme.",
            target_type="sector",
            sector="ai_infrastructure",
            related_symbols=["NVDA", "VRT"],
            research_mode="deep_research",
            deep_research_brief="Compare demand, power bottlenecks, capex, and valuation crowding.",
        )

        package = task["deep_research_package"]
        template = package["research_template"]

        self.assertEqual(package["template_type"], "industry")
        self.assertEqual(package["target"], "ai_infrastructure")
        self.assertEqual(template["template_type"], "industry")
        self.assertIn("value_chain_and_profit_pools", template["analysis_sections"])
        self.assertIn("10_Disagreement.md", template["artifact_plan"])
        self.assertTrue(any("Tag evidence" in rule for rule in template["context_controls"]))
        self.assertIn("related_companies_or_etfs", template["output_requirements"])
        self.assertIn("report_markdown", " ".join(template["output_requirements"]))
        contract = package["structured_output_contract"]
        self.assertEqual(contract["strictness"], "required")
        self.assertEqual(contract["required_sections"][0]["key"], "industry_boundary")
        self.assertIn("value_chain_profit_pools", {item["key"] for item in contract["required_sections"]})
        self.assertIn("structured_analysis.related_companies_or_etfs", " ".join(contract["final_json_required_fields"]))
        self.assertIn("report_markdown", " ".join(contract["final_json_required_fields"]))
        self.assertTrue(any("representative leaders" in rule for rule in package["dynamic_expansion_rules"]))
        self.assertIn("ETF holdings", " ".join(package["source_targets"]))

    def test_deep_research_operator_prompt_includes_template_and_expansion_rules(self) -> None:
        task = build_research_task(
            question="Review AI infrastructure theme.",
            target_type="sector",
            sector="ai_infrastructure",
            research_mode="deep_research",
        )
        run = build_deep_research_run(task)

        prompt = build_operator_prompt(run)

        self.assertEqual(run["output_language"], "zh-CN")
        self.assertIn("## 输出语言 / Output Language", prompt)
        self.assertIn("简体中文", prompt)
        self.assertIn("## Web GPT Mode / 网页 GPT 模式", prompt)
        self.assertIn("switch the web GPT mode/model to Pro", prompt)
        self.assertIn("## Research Template: industry", prompt)
        self.assertIn("### Agent Behavior", prompt)
        self.assertIn("### Artifact Plan", prompt)
        self.assertIn("### Context Controls", prompt)
        self.assertIn("## Required Structured Output / 强约束输出模板", prompt)
        self.assertIn("structured_analysis", prompt)
        self.assertIn("industry_boundary", prompt)
        self.assertIn("## Dynamic Expansion Rules", prompt)
        self.assertIn("Do not place, prepare, simulate, modify, or cancel broker orders.", prompt)

        result_template = run["result_payload_template"]
        self.assertIn("report_markdown", result_template)
        structured = result_template["structured_analysis"]
        self.assertEqual(structured["template_type"], "industry")
        self.assertIn("industry_boundary", structured["sections"])
        self.assertIn("source_summaries", structured)

    def test_build_research_memo_from_evidence(self) -> None:
        task = {
            "task_id": "rtask_test",
            "target_type": "company",
            "symbol": "US.NVDA",
            "question": "Review export restriction risk.",
        }
        evidence = [
            {
                "evidence_id": "ev1",
                "symbol": "US.NVDA",
                "impact_direction": "contradicts_thesis",
                "summary": "Export restriction risk is rising.",
                "confidence": "high",
                "source_type": "web_page",
                "source_ref": "src1",
            },
            {
                "evidence_id": "ev2",
                "symbol": "US.NVDA",
                "impact_direction": "supports_thesis",
                "summary": "Data center demand remains strong.",
                "confidence": "medium",
                "source_type": "advisor_note",
                "source_ref": "src2",
            },
        ]

        memo = build_research_memo(task, evidence)

        self.assertEqual(memo["stance"], "at_risk")
        self.assertIn("Export restriction risk is rising.", memo["bear_case"])
        self.assertEqual(memo["hypothesis_check"]["assessment"], "mixed")
        self.assertEqual(memo["hypothesis_check"]["independent_evidence_ids"], ["ev1", "ev2"])
        self.assertEqual(memo["evidence_quality"]["evidence_count"], 2)
        self.assertTrue(memo["evidence_quality"]["has_high_confidence_challenge"])
        self.assertIn("Base case is impaired", memo["base_case"])
        self.assertEqual(memo["citations"][0]["source_ref"], "src1")
        self.assertTrue(memo["strategy_implications"])
        self.assertEqual(memo["source_evidence_ids"], ["ev1", "ev2"])
        self.assertEqual(memo["strategy_ideas"][0]["strategy_type"], "trim_stock")

    def test_build_sector_research_memo_uses_theme_memory(self) -> None:
        task = {
            "task_id": "rtask_theme",
            "target_type": "sector",
            "sector": "semiconductors_ai",
            "question": "Review AI semiconductor theme.",
        }
        theme_summary = {
            "summary_id": "tsum_test",
            "theme": "semiconductors_ai",
            "stance": "constructive",
            "theme_view": "AI semiconductor demand remains supported.",
        }

        memo = build_research_memo(task, [], theme_summary=theme_summary)

        self.assertEqual(memo["stance"], "constructive")
        self.assertEqual(memo["theme_summary_id"], "tsum_test")
        self.assertEqual(memo["theme_view"], "AI semiconductor demand remains supported.")
        self.assertEqual(memo["hypothesis_check"]["assessment"], "insufficient_evidence")
        self.assertEqual(memo["portfolio_impact"], "semiconductors_ai evidence is supportive; consider whether current sizing fits risk limits.")

    def test_peer_group_research_matches_multiple_symbols(self) -> None:
        task = {
            "task_id": "rtask_peers",
            "target_type": "peer_group",
            "symbol": "US.NVDA",
            "symbols": ["US.NVDA", "US.AMD", "US.AVGO"],
            "question": "Review AI accelerator peer group.",
        }
        evidence = [
            {"evidence_id": "ev_nvda", "symbol": "US.NVDA", "impact_direction": "supports_thesis", "summary": "NVDA demand remains strong."},
            {"evidence_id": "ev_amd", "symbol": "US.AMD", "impact_direction": "weakens_thesis", "summary": "AMD margin pressure is rising."},
            {"evidence_id": "ev_msft", "symbol": "US.MSFT", "impact_direction": "supports_thesis", "summary": "Cloud demand remains healthy."},
        ]

        memo = build_research_memo(task, evidence)

        self.assertEqual(memo["symbols"], ["US.NVDA", "US.AMD", "US.AVGO"])
        self.assertEqual(memo["source_evidence_ids"], ["ev_nvda", "ev_amd"])
        self.assertIn("AMD margin pressure is rising.", memo["bear_case"])


if __name__ == "__main__":
    unittest.main()
