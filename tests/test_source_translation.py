import unittest

from portfolio_review_agent.source_translation import draft_translate_to_zh


class SourceTranslationTest(unittest.TestCase):
    def test_x_blogger_digest_gets_chinese_paraphrase(self) -> None:
        text = """Viewpoint summary for @aleabitoreddit from 3 new X post(s):
- Robotics is next. Both deal count and investment amounts are skyrocketing per pitchbook March data (source: a16z)
- Kinda nutty OpenAI’s is launching its heavyweight 5.6 Sol frontier model on $CBRS. At up to 750 tokens/sec.
- $SPCX / Elon Musk acquires Mesh, an optical networking startup. Which is working on 1.6T OSFP (pluggable)."""

        translated = draft_translate_to_zh(text)

        self.assertIn("@aleabitoreddit 新 X 帖观点摘要（3 条）", translated)
        self.assertIn("机器人/人形机器人可能成为下一条投资主线", translated)
        self.assertIn("$CBRS/Cerebras", translated)
        self.assertIn("Mesh 方向是 1.6T OSFP", translated)
        self.assertNotIn("Viewpoint summary", translated)


if __name__ == "__main__":
    unittest.main()
