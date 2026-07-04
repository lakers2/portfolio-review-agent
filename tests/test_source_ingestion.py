import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from portfolio_review_agent.source_ingestion import (
    build_source_item,
    build_url_source_item,
    extract_html_text,
    fetch_url_content,
    list_source_items,
    source_to_information_analysis,
    write_source_item,
)


class SourceIngestionTest(unittest.TestCase):
    def test_source_is_preserved_and_can_become_information(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            source = build_source_item(
                source_type="advisor_note",
                title="NVDA risk note",
                content="Export restriction risk is rising.",
                tags=["semiconductors_ai"],
            )
            path = write_source_item(source, tmpdir)
            rows = list_source_items(tmpdir)
            analysis = source_to_information_analysis(
                source,
                primary_symbol="NVDA",
                impact_direction="weakens_thesis",
                confidence="high",
            )

            self.assertTrue(Path(path).exists())
            self.assertEqual(rows[0]["immutable_raw"], True)
            self.assertEqual(rows[0]["dedupe_status"], "unique")
            self.assertTrue(rows[0]["content_hash"])
            self.assertEqual(analysis["source_ref"], source["source_id"])
            self.assertEqual(analysis["instrument_scope"]["primary_symbol"], "US.NVDA")
            self.assertEqual(analysis["impact_direction"], "weakens_thesis")
            self.assertIn("thesis_warning", analysis["impact_classification"]["tags"])

    def test_english_source_gets_chinese_translation_field(self) -> None:
        source = build_source_item(
            source_type="web_page",
            title="Valuation risk note",
            content="Watch valuation risk before adding to crowded AI winners.",
        )

        self.assertIn("zh-CN", source["translations"])
        self.assertIn("估值风险", source["translations"]["zh-CN"]["content"])

    def test_duplicate_source_reuses_existing_record_by_content_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            first = build_source_item(source_type="advisor_note", content="Same advisor note.")
            second = build_source_item(source_type="advisor_note", content="Same   advisor note.")

            first_path = write_source_item(first, tmpdir)
            second_path = write_source_item(second, tmpdir)
            rows = list_source_items(tmpdir)

            self.assertEqual(first_path, second_path)
            self.assertEqual(second["source_id"], first["source_id"])
            self.assertEqual(second["dedupe_status"], "duplicate_reused")
            self.assertEqual(len(rows), 1)

    def test_duplicate_source_reuses_existing_record_by_canonical_url(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            first = build_source_item(source_type="web_page", url="HTTPS://Example.com/path/")
            second = build_source_item(source_type="web_page", url="https://example.com/path")

            first_path = write_source_item(first, tmpdir)
            second_path = write_source_item(second, tmpdir)

            self.assertEqual(first["canonical_url"], "https://example.com/path")
            self.assertEqual(second_path, first_path)
            self.assertEqual(second["duplicate_of"], first["source_id"])

    def test_extract_html_text_ignores_scripts_and_keeps_title(self) -> None:
        extracted = extract_html_text(
            """
            <html><head><title>NVDA Update</title><script>ignore me</script></head>
            <body><article><h1>AI Demand</h1><p>Data center demand remains strong.</p></article></body></html>
            """
        )

        self.assertEqual(extracted["title"], "NVDA Update")
        self.assertIn("AI Demand", extracted["text"])
        self.assertIn("Data center demand remains strong.", extracted["text"])
        self.assertNotIn("ignore me", extracted["text"])

    def test_build_url_source_item_fetches_local_page(self) -> None:
        server = LocalHtmlServer("<html><head><title>Theme Note</title></head><body><p>AI capex remains resilient.</p></body></html>")
        try:
            source = build_url_source_item(
                server.url,
                source_type="web_page",
                tags=["semiconductors_ai"],
                timeout=2,
            )
            analysis = source_to_information_analysis(
                source,
                primary_symbol="NVDA",
                sector_tags=["semiconductors_ai"],
                impact_direction="supports_thesis",
            )

            self.assertEqual(source["title"], "Theme Note")
            self.assertIn("AI capex remains resilient.", source["content"])
            self.assertTrue(source["raw_content"].startswith("<html>"))
            self.assertTrue(source["content_hash"])
            self.assertEqual(source["fetch_metadata"]["http_status"], 200)
            self.assertEqual(analysis["research_brief"]["summary"], source["content"])
        finally:
            server.close()

    def test_fetch_url_content_rejects_unsupported_scheme(self) -> None:
        fetched = fetch_url_content("file:///tmp/example.html")

        self.assertIn("Only http and https", fetched["fetch_error"])


class LocalHtmlServer:
    def __init__(self, html: str) -> None:
        self.html = html
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                body = outer.html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *args) -> None:
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address
        self.url = f"http://{host}:{port}/note"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
