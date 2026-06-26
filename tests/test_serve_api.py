import tempfile
import unittest
from pathlib import Path

from scripts.serve_api import iter_watch_files, watch_signature


class ServeApiReloadTest(unittest.TestCase):
    def test_iter_watch_files_only_python_sources(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            src = root / "src"
            cache = src / "__pycache__"
            src.mkdir()
            cache.mkdir()
            app = src / "app.py"
            note = src / "note.txt"
            cached = cache / "app.py"
            app.write_text("print('ok')\n")
            note.write_text("ignore\n")
            cached.write_text("ignore\n")

            files = iter_watch_files([str(src), str(note)])

            self.assertEqual(files, [app])

    def test_watch_signature_changes_when_file_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            source = Path(tmpdir) / "server.py"
            source.write_text("value = 1\n")

            before = watch_signature([str(source)])
            source.write_text("value = 2\n")
            after = watch_signature([str(source)])

            self.assertNotEqual(before, after)


if __name__ == "__main__":
    unittest.main()
