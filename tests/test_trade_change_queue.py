import unittest
import tempfile
from pathlib import Path

from portfolio_review_agent.models import PositionChange
from portfolio_review_agent.trade_change_queue import (
    list_trade_change_backlog,
    mark_trade_change_journaled,
    upsert_trade_change_backlog,
)


class TradeChangeQueueTest(unittest.TestCase):
    def test_backlog_persists_until_journaled(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            change = PositionChange(
                symbol="US.NVDA",
                change_type="increased",
                quantity_before=1,
                quantity_after=2,
                quantity_delta=1,
                weight_before=0.1,
                weight_after=0.2,
                system_reason="US.NVDA quantity increased from 1 to 2.",
                needs_reason=True,
            )

            first = upsert_trade_change_backlog([change], "review_1", root)
            second = upsert_trade_change_backlog([], "review_2", root)

            self.assertEqual(len(first), 1)
            self.assertEqual(len(second), 1)
            self.assertEqual(second[0]["latest_review_id"], "review_1")
            self.assertEqual(second[0]["status"], "pending_journal")

            mark_trade_change_journaled(second[0]["change_id"], "tj_1", root)
            self.assertEqual(list_trade_change_backlog(root), [])
            closed = list_trade_change_backlog(root, include_closed=True)
            self.assertEqual(closed[0]["status"], "journaled")
            self.assertEqual(closed[0]["journal_id"], "tj_1")


if __name__ == "__main__":
    unittest.main()
