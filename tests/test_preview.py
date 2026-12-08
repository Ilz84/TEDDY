"""Юнит-тесты выбора цветового тира в design/tools/preview.py.

Тесты не зависят от реального терминала: окружение и tty подменяются
через unittest.mock. Сеть и запись в дерево не используются.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

_MODULE_PATH = (
    Path(__file__).resolve().parent.parent / "design" / "tools" / "preview.py"
)
_spec = importlib.util.spec_from_file_location("teddy_preview", _MODULE_PATH)
assert _spec is not None and _spec.loader is not None
preview = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(preview)


def tier_for(env, tty, explicit=None):
    """Вызвать choose_tier с подменёнными env и tty."""
    with mock.patch.dict(os.environ, env, clear=True):
        with mock.patch("sys.stdout.isatty", return_value=tty):
            return preview.choose_tier(explicit)


class ExplicitTierTest(unittest.TestCase):
    def test_explicit_flags_win_over_environment(self) -> None:
        env = {"COLORTERM": "truecolor", "TERM": "xterm-256color"}
        for tier in ("truecolor", "256", "16", "mono"):
            with self.subTest(tier=tier):
                self.assertEqual(tier_for(env, True, tier), tier)

    def test_explicit_mono_wins_over_truecolor_terminal(self) -> None:
        self.assertEqual(
            tier_for({"COLORTERM": "truecolor"}, True, "mono"), "mono"
        )


class AutoTierTest(unittest.TestCase):
    def test_colorterm_truecolor(self) -> None:
        self.assertEqual(tier_for({"COLORTERM": "truecolor"}, True), "truecolor")

    def test_colorterm_24bit(self) -> None:
        self.assertEqual(tier_for({"COLORTERM": "24bit"}, False), "truecolor")

    def test_term_contains_truecolor(self) -> None:
        self.assertEqual(tier_for({"TERM": "xterm-truecolor"}, False), "truecolor")

    def test_truecolor_beats_256color(self) -> None:
        env = {"COLORTERM": "truecolor", "TERM": "xterm-256color"}
        self.assertEqual(tier_for(env, False), "truecolor")

    def test_term_256color(self) -> None:
        self.assertEqual(tier_for({"TERM": "xterm-256color"}, False), "256")

    def test_tty_without_color_hints_gives_16(self) -> None:
        self.assertEqual(tier_for({"TERM": "xterm"}, True), "16")

    def test_pipe_without_hints_gives_mono(self) -> None:
        self.assertEqual(tier_for({}, False), "mono")

    def test_pipe_with_plain_term_gives_mono(self) -> None:
        self.assertEqual(tier_for({"TERM": "xterm"}, False), "mono")


class CheckWithoutTtyTest(unittest.TestCase):
    def test_check_runs_without_tty(self) -> None:
        with mock.patch.object(sys, "argv", ["preview.py", "--check", "--dir", "A"]):
            with mock.patch("sys.stdout.isatty", return_value=False):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    code = preview.main()
        self.assertEqual(code, 0)
        self.assertIn("OK", out.getvalue())


if __name__ == "__main__":
    unittest.main()
