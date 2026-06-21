import unittest

from portfolio_review_agent.strategy_ideas import (
    build_strategy_idea,
    decision_needed_queue,
    detect_strategy_conflicts,
    evaluate_strategy_lifecycle,
    with_lifecycle,
)


class StrategyLifecycleTest(unittest.TestCase):
    def test_expired_strategy_lifecycle(self) -> None:
        idea = {
            "strategy_id": "strat_expired",
            "created_at": "2026-01-01T00:00:00Z",
            "status": "draft",
            "symbol": "US.NVDA",
            "strategy_type": "protective_put",
            "expires_at": "2026-02-01T00:00:00Z",
        }

        lifecycle = evaluate_strategy_lifecycle(idea, now="2026-03-01T00:00:00Z")

        self.assertEqual(lifecycle["state"], "expired")
        self.assertEqual(lifecycle["age_days"], 59)

    def test_stale_strategy_lifecycle(self) -> None:
        idea = {
            "strategy_id": "strat_stale",
            "created_at": "2026-01-01T00:00:00Z",
            "status": "deferred",
            "symbol": "US.NVDA",
            "strategy_type": "watch_only",
        }

        lifecycle = evaluate_strategy_lifecycle(idea, stale_days=10, now="2026-01-20T00:00:00Z")

        self.assertEqual(lifecycle["state"], "stale")
        self.assertIn("more than 10 days", lifecycle["reason"])

    def test_closed_strategy_lifecycle(self) -> None:
        idea = {
            "strategy_id": "strat_rejected",
            "created_at": "2026-01-01T00:00:00Z",
            "status": "rejected",
            "symbol": "US.NVDA",
            "strategy_type": "buy_stock",
        }

        lifecycle = evaluate_strategy_lifecycle(idea, now="2026-01-02T00:00:00Z")

        self.assertEqual(lifecycle["state"], "closed")
        self.assertFalse(lifecycle["review_required"])

    def test_superseded_strategy_lifecycle(self) -> None:
        ideas = with_lifecycle(
            [
                {
                    "strategy_id": "strat_old",
                    "created_at": "2026-12-01T00:00:00Z",
                    "status": "draft",
                    "symbol": "US.NVDA",
                    "strategy_type": "buy_stock",
                },
                {
                    "strategy_id": "strat_new",
                    "created_at": "2026-12-10T00:00:00Z",
                    "status": "draft",
                    "symbol": "US.NVDA",
                    "strategy_type": "buy_stock",
                },
            ]
        )

        old = next(item for item in ideas if item["strategy_id"] == "strat_old")
        new = next(item for item in ideas if item["strategy_id"] == "strat_new")
        self.assertEqual(old["lifecycle"]["state"], "superseded")
        self.assertEqual(new["lifecycle"]["state"], "active")

    def test_detect_strategy_conflicts_and_decision_queue(self) -> None:
        ideas = [
            {
                "strategy_id": "strat_buy",
                "created_at": "2026-01-01T00:00:00Z",
                "status": "draft",
                "symbol": "US.NVDA",
                "strategy_type": "buy_stock",
                "priority": 10,
                "thesis": "Add exposure.",
            },
            {
                "strategy_id": "strat_trim",
                "created_at": "2026-01-02T00:00:00Z",
                "status": "reviewing",
                "symbol": "US.NVDA",
                "strategy_type": "trim_stock",
                "priority": 5,
                "thesis": "Reduce exposure.",
            },
            {
                "strategy_id": "strat_closed",
                "created_at": "2026-01-03T00:00:00Z",
                "status": "rejected",
                "symbol": "US.NVDA",
                "strategy_type": "hedge",
                "priority": 1,
                "thesis": "Closed hedge.",
            },
        ]

        conflicts = detect_strategy_conflicts(ideas)
        queue = decision_needed_queue(ideas)

        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["conflict_type"], "buy_more_vs_trim")
        self.assertEqual(conflicts[0]["symbol"], "US.NVDA")
        self.assertEqual([item["strategy_id"] for item in queue], ["strat_trim", "strat_buy"])

    def test_strategy_checklist_is_type_specific_and_keeps_target_date(self) -> None:
        buy = build_strategy_idea(
            symbol="NVDA",
            strategy_type="buy_stock",
            thesis="Add on thesis confirmation.",
            target_date="2026-09-30",
        )
        put = build_strategy_idea(
            symbol="NVDA",
            strategy_type="protective_put",
            thesis="Define downside.",
        )

        self.assertEqual(buy["target_date"], "2026-09-30")
        self.assertIn("valuation_reviewed", buy["checklist"])
        self.assertIn("add_trigger_defined", buy["checklist"])
        self.assertIn("expiry_strike_premium_reviewed", put["checklist"])
        self.assertIn("iv_reviewed", put["checklist"])


if __name__ == "__main__":
    unittest.main()
