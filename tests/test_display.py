"""Юнит-тесты режима доступности display (stdlib, без сети)."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from start import _apply_display
from teddy import ui
from teddy.config import DEFAULT_CONFIG, load_config, normalize_display
from teddy.render import detect_tier

DISPLAY_KEYS = ("TEDDY_COLOR", "TEDDY_ASCII", "TEDDY_FALLBACK")


class _Tty:
    """Поток, который всегда считает себя терминалом."""

    def isatty(self) -> bool:
        return True


def _clean_env(extra: dict | None = None):
    """Изолировать окружение и убрать переменные вывода."""
    return mock.patch.dict(os.environ, extra or {}, clear=False)


class DefaultsTest(unittest.TestCase):
    def test_display_defaults(self) -> None:
        self.assertEqual(
            DEFAULT_CONFIG["display"],
            {"color": "auto", "animation": "auto", "glyphs": "auto"},
        )


class LoadConfigDisplayTest(unittest.TestCase):
    def _load(self, payload: dict) -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "config.json").write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )
            return load_config(Path(tmp))

    def test_partial_display_keeps_other_defaults(self) -> None:
        config = self._load({"display": {"color": "mono"}})
        self.assertEqual(config["display"]["color"], "mono")
        self.assertEqual(config["display"]["animation"], "auto")
        self.assertEqual(config["display"]["glyphs"], "auto")

    def test_broken_color_becomes_auto(self) -> None:
        config = self._load({"display": {"color": "rainbow"}})
        self.assertEqual(config["display"]["color"], "auto")

    def test_unknown_display_key_is_dropped(self) -> None:
        config = self._load({"display": {"color": "256", "mystery": "yes"}})
        self.assertNotIn("mystery", config["display"])


class NormalizeDisplayTest(unittest.TestCase):
    def test_garbage_becomes_auto(self) -> None:
        for value in ("mono", 42, None, [], {"color": 16}, {"animation": ["off"]}):
            with self.subTest(value=value):
                self.assertEqual(
                    normalize_display(value),
                    {"color": "auto", "animation": "auto", "glyphs": "auto"},
                )

    def test_strip_and_lowercase(self) -> None:
        result = normalize_display(
            {"color": "  TrueColor ", "animation": " OFF ", "glyphs": "Ascii"}
        )
        self.assertEqual(
            result,
            {"color": "truecolor", "animation": "off", "glyphs": "ascii"},
        )

    def test_never_raises(self) -> None:
        self.assertEqual(normalize_display(object())["color"], "auto")


class ApplyDisplayTest(unittest.TestCase):
    def test_plain_removed_and_other_args_kept(self) -> None:
        with _clean_env():
            for key in DISPLAY_KEYS:
                os.environ.pop(key, None)
            args = _apply_display({}, ["start.py", "--plain", "help", "--plain"])
        self.assertEqual(args, ["start.py", "help"])

    def test_plain_overrides_env(self) -> None:
        with _clean_env({"TEDDY_COLOR": "truecolor", "TEDDY_ASCII": "1"}):
            _apply_display({"display": {"color": "16"}}, ["start.py", "--plain"])
            self.assertEqual(os.environ["TEDDY_COLOR"], "mono")
            self.assertEqual(os.environ["TEDDY_ASCII"], "0")
            self.assertEqual(os.environ["TEDDY_FALLBACK"], "1")

    def test_config_applied_when_env_absent(self) -> None:
        with _clean_env():
            for key in DISPLAY_KEYS:
                os.environ.pop(key, None)
            _apply_display(
                {"display": {"color": "256", "animation": "off", "glyphs": "ascii"}},
                ["start.py"],
            )
            self.assertEqual(os.environ["TEDDY_COLOR"], "256")
            self.assertEqual(os.environ["TEDDY_ASCII"], "0")
            self.assertEqual(os.environ["TEDDY_FALLBACK"], "1")

    def test_env_beats_config(self) -> None:
        with _clean_env({"TEDDY_COLOR": "truecolor", "TEDDY_ASCII": "1"}):
            for key in ("TEDDY_FALLBACK",):
                os.environ.pop(key, None)
            _apply_display(
                {"display": {"color": "mono", "animation": "off", "glyphs": "ascii"}},
                ["start.py"],
            )
            self.assertEqual(os.environ["TEDDY_COLOR"], "truecolor")
            self.assertEqual(os.environ["TEDDY_ASCII"], "1")
            self.assertEqual(os.environ["TEDDY_FALLBACK"], "1")

    def test_config_color_does_not_beat_no_color(self) -> None:
        with _clean_env({"NO_COLOR": "1"}):
            os.environ.pop("TEDDY_COLOR", None)
            _apply_display({"display": {"color": "256"}}, ["start.py", "help"])
            forced = os.environ.get("TEDDY_COLOR", "")
        self.assertNotIn(forced, {"16", "256", "truecolor"})
        with _clean_env({"NO_COLOR": "1"}):
            os.environ.pop("TEDDY_COLOR", None)
            _apply_display({"display": {"color": "256"}}, ["start.py", "help"])
            with mock.patch("sys.stdout", new=_Tty()):
                self.assertFalse(ui._colors_enabled())
            self.assertEqual(detect_tier(stream=_Tty()), "mono")

    def test_auto_does_not_set_ascii(self) -> None:
        with _clean_env():
            for key in DISPLAY_KEYS:
                os.environ.pop(key, None)
            _apply_display(
                {"display": {"color": "auto", "animation": "auto", "glyphs": "auto"}},
                ["start.py", "help"],
            )
            self.assertNotIn("TEDDY_COLOR", os.environ)
            self.assertNotIn("TEDDY_ASCII", os.environ)
            self.assertNotIn("TEDDY_FALLBACK", os.environ)


class ColorsEnabledTest(unittest.TestCase):
    def test_tty_enables_color(self) -> None:
        with _clean_env():
            for key in ("NO_COLOR", "TEDDY_COLOR"):
                os.environ.pop(key, None)
            with mock.patch("sys.stdout", new=_Tty()):
                self.assertTrue(ui._colors_enabled())

    def test_no_color_disables(self) -> None:
        with _clean_env({"NO_COLOR": ""}):
            with mock.patch("sys.stdout", new=_Tty()):
                self.assertFalse(ui._colors_enabled())

    def test_teddy_color_mono_disables(self) -> None:
        with _clean_env({"TEDDY_COLOR": "mono"}):
            os.environ.pop("NO_COLOR", None)
            with mock.patch("sys.stdout", new=_Tty()):
                self.assertFalse(ui._colors_enabled())

    def test_explicit_override_beats_no_color(self) -> None:
        with _clean_env({"NO_COLOR": "1", "TEDDY_COLOR": "256"}):
            with mock.patch("sys.stdout", new=_Tty()):
                self.assertTrue(ui._colors_enabled())

    def test_no_color_without_override_disables(self) -> None:
        with _clean_env({"NO_COLOR": "1"}):
            os.environ.pop("TEDDY_COLOR", None)
            with mock.patch("sys.stdout", new=_Tty()):
                self.assertFalse(ui._colors_enabled())


class DetectTierTest(unittest.TestCase):
    def test_no_color_tty_is_mono(self) -> None:
        with _clean_env({"NO_COLOR": "1"}):
            os.environ.pop("TEDDY_COLOR", None)
            self.assertEqual(detect_tier(stream=_Tty()), "mono")

    def test_explicit_override_beats_no_color(self) -> None:
        with _clean_env({"NO_COLOR": "1", "TEDDY_COLOR": "256"}):
            self.assertEqual(detect_tier(stream=_Tty()), "256")

    def test_off_alias_is_mono_everywhere(self) -> None:
        for value in ("mono", "plain", "none", "off"):
            with self.subTest(value=value):
                with _clean_env({"TEDDY_COLOR": value}):
                    os.environ.pop("NO_COLOR", None)
                    self.assertEqual(detect_tier(stream=_Tty()), "mono")
                    with mock.patch("sys.stdout", new=_Tty()):
                        self.assertFalse(ui._colors_enabled())

    def test_plain_tty_falls_back_to_16(self) -> None:
        with _clean_env({"TERM": "xterm"}):
            for key in ("NO_COLOR", "TEDDY_COLOR", "COLORTERM"):
                os.environ.pop(key, None)
            self.assertEqual(detect_tier(stream=_Tty()), "16")


if __name__ == "__main__":
    unittest.main()
