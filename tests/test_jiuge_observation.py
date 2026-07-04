import tempfile
import unittest
from pathlib import Path

from portfolio_review_agent.jiuge_observation import (
    discover_markdown_notes,
    parse_markdown_note,
    run_jiuge_observation_import,
)
from portfolio_review_agent.source_ingestion import list_source_items


NOTE = """# 亚盘技术面观察

> Source: WeChat mini program `一起投啊` -> `随心笔记`
> Captured: 2026-06-30
> Note: Transcribed from screenshots.

## Source Screenshots

- [page-01.png](screenshots/page-01.png)

## Text

【合规声明】以下为公开市场技术面观测记录。

半导体设备：继续沿 5 日线向上。
"""


class JiugeObservationTest(unittest.TestCase):
    def test_parse_markdown_note_extracts_body_and_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "asia-market-technical-view-2026-06-30.md"
            path.write_text(NOTE, encoding="utf-8")

            note = parse_markdown_note(path)

            self.assertEqual(note.title, "亚盘技术面观察")
            self.assertEqual(note.captured_at, "2026-06-30")
            self.assertEqual(note.screenshots, ["screenshots/page-01.png"])
            self.assertIn("半导体设备", note.content)
            self.assertNotIn("Source Screenshots", note.content)

    def test_imports_new_note_once_and_skips_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            capture_root = Path(tmpdir) / "captures"
            runs_root = Path(tmpdir) / "runs"
            capture_root.mkdir()
            (capture_root / "asia-market-technical-view-2026-06-30.md").write_text(NOTE, encoding="utf-8")
            (capture_root / "asia-market-technical-view-2026-06-30-ocr.md").write_text(NOTE, encoding="utf-8")

            first = run_jiuge_observation_import(capture_root, runs_root)
            second = run_jiuge_observation_import(capture_root, runs_root)
            sources = list_source_items(runs_root / "sources")

            self.assertEqual(len(discover_markdown_notes(capture_root)), 1)
            self.assertEqual(first["imported"], 1)
            self.assertEqual(first["skipped"], 0)
            self.assertEqual(second["imported"], 0)
            self.assertEqual(second["skipped"], 1)
            self.assertEqual(len(sources), 1)
            self.assertEqual(sources[0]["source_type"], "jiuge_observation")
            self.assertEqual(sources[0]["dedupe_status"], "unique")
            self.assertTrue((runs_root / "information_analyses").exists())
            self.assertTrue((runs_root / "evidence_queue").exists())
            self.assertTrue((runs_root / "investment_suggestions").exists())


if __name__ == "__main__":
    unittest.main()
