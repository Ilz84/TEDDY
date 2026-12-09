"""Тесты ширины терминала и переносов (stdlib, без сети)."""

from __future__ import annotations

import io
import os
import unittest
from contextlib import contextmanager, redirect_stdout
from unittest import mock

import start
from teddy import ui


@contextmanager
def _narrow_env(columns: str):
    """Задать COLUMNS и заставить shutil брать ширину из окружения."""
    with mock.patch.dict(os.environ, {"COLUMNS": columns}, clear=False):
        # Не даём реальному tty перебить COLUMNS.
        with mock.patch("os.get_terminal_size", side_effect=OSError):
            yield


class TerminalWidthTest(unittest.TestCase):
    def test_columns_are_respected(self) -> None:
        for columns in ("40", "60", "80"):
            with self.subTest(columns=columns):
                with _narrow_env(columns):
                    self.assertEqual(ui.terminal_width(), int(columns))

    def test_garbage_columns_does_not_crash(self) -> None:
        with _narrow_env("не число"):
            self.assertIsInstance(ui.terminal_width(), int)

    def test_minimum_width_is_twenty(self) -> None:
        with _narrow_env("10"):
            self.assertEqual(ui.terminal_width(), 20)


class WrapTextTest(unittest.TestCase):
    def test_short_line_is_unchanged(self) -> None:
        text = "Привет, Тедди!"
        self.assertEqual(ui.wrap_text(text, 40), text)

    def test_empty_lines_are_preserved(self) -> None:
        text = "Первая\n\nВторая\n"
        self.assertEqual(ui.wrap_text(text, 40), text)

    def test_leading_indent_is_preserved(self) -> None:
        text = "    " + "длинный текст " * 6
        wrapped = ui.wrap_text(text, 40)
        lines = wrapped.split("\n")
        self.assertTrue(lines[0].startswith("    "))
        for line in lines[1:]:
            self.assertTrue(line.startswith("      "), line)

    def test_no_line_longer_than_width(self) -> None:
        text = "Тедди помогает учиться и не бросает друга в беде. " * 4
        for width in (40, 60, 80):
            with self.subTest(width=width):
                wrapped = ui.wrap_text(text, width)
                self.assertTrue(all(len(line) <= width for line in wrapped.split("\n")))

    def test_long_word_is_not_cut(self) -> None:
        word = "супердлинноесловобезпробелов" + "х" * 20
        wrapped = ui.wrap_text("до " + word + " после", 20)
        self.assertTrue(any(word in line for line in wrapped.split("\n")), wrapped)

    def test_explicit_newline_is_not_merged(self) -> None:
        wrapped = ui.wrap_text("первая\nвторая", 40)
        self.assertEqual(wrapped.split("\n"), ["первая", "вторая"])


class PrefixedWrapTest(unittest.TestCase):
    def _capture(self, func, *args) -> list[str]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            func(*args)
        return buf.getvalue().splitlines()

    def test_say_lines_fit_width(self) -> None:
        with _narrow_env("40"):
            lines = self._capture(ui.say, "Тедди объясняет длинное правило " * 5, "Тедди")
        self.assertTrue(lines)
        for line in lines:
            self.assertLessEqual(len(line), 40, line)

    def test_info_lines_fit_width(self) -> None:
        with _narrow_env("40"):
            lines = self._capture(ui.info, "Подсказка про то, как играть дальше " * 5)
        for line in lines:
            self.assertLessEqual(len(line), 40, line)

    def test_error_lines_fit_width(self) -> None:
        with _narrow_env("40"):
            lines = self._capture(ui.error, "Что-то пошло не так, попробуй ещё раз " * 5)
        for line in lines:
            self.assertLessEqual(len(line), 40, line)


class BannerTest(unittest.TestCase):
    def _run(self, width: int) -> list[str]:
        buffer = io.StringIO()
        with mock.patch.object(ui, "terminal_width", return_value=width):
            with mock.patch.dict(os.environ, {"NO_COLOR": "1"}, clear=False):
                with redirect_stdout(buffer):
                    ui.banner()
        return buffer.getvalue().rstrip("\n").split("\n")

    def test_compact_banner_on_narrow_screen(self) -> None:
        lines = self._run(20)
        text = "\n".join(lines)
        self.assertNotIn("_____", text)
        self.assertIn("TEDDY", text)
        self.assertTrue(all(len(line) <= 20 for line in lines))

    def test_full_banner_on_wide_screen(self) -> None:
        lines = self._run(80)
        self.assertIn("_____", "\n".join(lines))


class HelpWidthTest(unittest.TestCase):
    def test_help_fits_forty_columns_without_ansi(self) -> None:
        buffer = io.StringIO()
        with mock.patch.object(ui, "terminal_width", return_value=40):
            with mock.patch.dict(os.environ, {"NO_COLOR": "1"}, clear=False):
                with redirect_stdout(buffer):
                    start.cmd_help()
        output = buffer.getvalue()
        lines = output.split("\n")
        self.assertTrue(all(len(line) <= 40 for line in lines), output)
        self.assertIn("python start.py check", output)
        self.assertNotIn("\x1b[", output)


if __name__ == "__main__":
    unittest.main()
