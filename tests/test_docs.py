"""Тесты сборщика сайта документации (только stdlib, без сети)."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILDER_PATH = ROOT / "tools" / "build_docs.py"

_spec = importlib.util.spec_from_file_location("teddy_build_docs", BUILDER_PATH)
assert _spec is not None and _spec.loader is not None
docs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(docs)

EXPECTED_FILES = {
    "index.html",
    "index.en.html",
    "guide.html",
    "checklist.html",
    "field-test.html",
    "screenshot.svg",
    "teddy-pet-mono.woff2",
    "teddy-pet-mono.LICENSE.txt",
    "LICENSE",
    "LICENSE-CONTENT",
}

ANCHOR = "доступность-маленький-экран-крупный-шрифт-слабый-пк"


class DocsBuildTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.out = Path(self._tmp.name) / "site"
        self.assertEqual(docs.build(ROOT, self.out), None)

    def read(self, name: str) -> str:
        return (self.out / name).read_text(encoding="utf-8")

    def test_all_expected_files_exist(self) -> None:
        self.assertEqual(
            {path.name for path in self.out.iterdir() if path.is_file()},
            EXPECTED_FILES,
        )

    def test_guide_keeps_tables_code_tasks_and_ids(self) -> None:
        guide = self.read("guide.html")
        self.assertIn("<table>", guide)
        self.assertIn('class="language-python"', guide)
        self.assertIn('class="language-json"', guide)
        self.assertIn('type="checkbox"', guide)
        self.assertIn("<ol>", guide)
        self.assertRegex(guide, r'<h1 id="[^"]+">')
        self.assertRegex(guide, r'<h2 id="[^"]+">')
        self.assertRegex(guide, r'<h3 id="[^"]+">')
        self.assertIn("<strong>", guide)
        self.assertIn("<code>", guide)

    def test_cyrillic_anchor_matches_github(self) -> None:
        guide = self.read("guide.html")
        self.assertIn(f'id="{ANCHOR}"', guide)

        checklist = self.read("checklist.html")
        self.assertIn(f'href="guide.html#{ANCHOR}"', checklist)

    def test_task_lists_render_checkboxes(self) -> None:
        checklist = self.read("checklist.html")
        self.assertIn('<input type="checkbox" disabled checked>', checklist)
        self.assertIn('<input type="checkbox" disabled>', checklist)

    def test_no_markdown_or_parent_license_links(self) -> None:
        for name in (
            "index.html",
            "index.en.html",
            "guide.html",
            "checklist.html",
            "field-test.html",
        ):
            text = self.read(name)
            self.assertNotIn("../LICENSE", text)
            for href in re.findall(r'href="([^"]+)"', text):
                path = href.partition("#")[0]
                self.assertFalse(
                    path.lower().endswith(".md"),
                    f"в {name} осталась .md-ссылка: {href}",
                )

    def test_landing_links_point_to_local_files(self) -> None:
        for name in ("index.html", "index.en.html"):
            text = self.read(name)
            self.assertIn('href="guide.html"', text)
            self.assertIn('href="LICENSE"', text)
            self.assertIn('href="LICENSE-CONTENT"', text)

    def test_license_and_screenshot_are_byte_copies(self) -> None:
        sources = {
            "screenshot.svg": ROOT / "docs" / "screenshot.svg",
            "teddy-pet-mono.woff2": ROOT / "docs" / "teddy-pet-mono.woff2",
            "teddy-pet-mono.LICENSE.txt": ROOT / "docs" / "teddy-pet-mono.LICENSE.txt",
            "LICENSE": ROOT / "LICENSE",
            "LICENSE-CONTENT": ROOT / "LICENSE-CONTENT",
        }
        for name, source in sources.items():
            self.assertEqual((self.out / name).read_bytes(), source.read_bytes(), name)

    def test_pet_art_fits_fixed_canvas(self) -> None:
        """Кадры арта — 11 символов в ширину и не выше 7 строк."""
        for name in ("index.html", "index.en.html"):
            text = (ROOT / "docs" / name).read_text(encoding="utf-8")
            self.assertIn('font-family: "TEDDY Pet Mono"', text, name)
            self.assertIn('url("teddy-pet-mono.woff2")', text, name)
            self.assertIn("width: 11ch", text, name)
            self.assertIn("height: 8.75em", text, name)
            self.assertIn("overflow: hidden", text, name)

            match = re.search(r"var STAGES = \[(.*?)\n  \];", text, re.S)
            self.assertIsNotNone(match, name)
            frames = [
                frame
                for frame in re.findall(r'"((?:[^"\\]|\\.)*)"', match.group(1))
                if "\\n" in frame
            ]
            self.assertGreaterEqual(len(frames), 3, name)
            for frame in frames:
                lines = frame.replace("\\n", "\n").split("\n")
                self.assertLessEqual(len(lines), 7, name)
                for line in lines:
                    self.assertEqual(len(line), 11, f"{name}: {line!r}")

    def test_repeat_build_is_byte_identical(self) -> None:
        with tempfile.TemporaryDirectory() as second_tmp:
            second = Path(second_tmp) / "site"
            docs.build(ROOT, second)
            first_files = docs._relative_files(self.out)
            second_files = docs._relative_files(second)
            self.assertEqual(set(first_files), set(second_files))
            for name in first_files:
                self.assertEqual(first_files[name], second_files[name], name)

    def test_source_html_is_escaped(self) -> None:
        title, body = docs.convert_markdown(
            "# Заголовок <b>X</b>\n\n"
            "Текст <script>alert(1)</script> & 5 < 10.\n\n"
            "- [x] готово\n\n"
            "```\nprint(\"<x>\")\n```\n"
        )
        self.assertEqual(title, "Заголовок <b>X</b>")
        self.assertIn("&lt;script&gt;", body)
        self.assertIn("&amp;", body)
        self.assertIn("&lt;x&gt;", body)
        self.assertNotIn("<script>", body)
        self.assertIn('<input type="checkbox" disabled checked>', body)

    def test_check_returns_zero_then_one(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(docs.main(["--out", str(self.out)]), 0)

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(docs.main(["--check", "--out", str(self.out)]), 0)

        (self.out / "guide.html").write_text("испорчено", encoding="utf-8")
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            self.assertEqual(docs.main(["--check", "--out", str(self.out)]), 1)
        self.assertIn("устарела", errors.getvalue())

        missing = Path(self._tmp.name) / "missing"
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            self.assertEqual(docs.main(["--check", "--out", str(missing)]), 1)
        self.assertIn("не найдена", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
