"""Тесты i18n-каркаса TEDDY (stdlib, без сети и без зависимостей)."""

from __future__ import annotations

import io
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import start
from teddy import i18n, ui

LOCALES = Path(__file__).resolve().parents[1] / "teddy" / "locales"
CYRILLIC = re.compile(r"[А-Яа-яЁё]")
# Только простые плейсхолдеры {name}. Фигурные скобки JSON в справке не считаем.
PLACEHOLDER = re.compile(r"\{([a-z_][a-z0-9_]*)\}")


def _load_json(lang: str) -> dict[str, str]:
    return json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))


class _LangIsolation(unittest.TestCase):
    """Изолировать TEDDY_LANG и вернуть русский язык после каждого теста."""

    def setUp(self) -> None:
        self._saved = os.environ.pop("TEDDY_LANG", None)
        i18n.configure("ru")

    def tearDown(self) -> None:
        if self._saved is None:
            os.environ.pop("TEDDY_LANG", None)
        else:
            os.environ["TEDDY_LANG"] = self._saved
        i18n.configure("ru")


class LanguageResolutionTest(_LangIsolation):
    def test_env_wins_over_config(self) -> None:
        self.assertEqual(
            i18n.resolve_lang({"TEDDY_LANG": "en"}, {"lang": "ru"}), "en"
        )

    def test_config_used_without_env(self) -> None:
        self.assertEqual(i18n.resolve_lang({}, {"lang": "en"}), "en")

    def test_default_is_russian(self) -> None:
        self.assertEqual(i18n.resolve_lang({}, {}), "ru")

    def test_unknown_env_falls_to_russian(self) -> None:
        self.assertEqual(
            i18n.resolve_lang({"TEDDY_LANG": "de"}, {"lang": "en"}), "ru"
        )

    def test_unknown_config_falls_to_russian(self) -> None:
        self.assertEqual(i18n.resolve_lang({}, {"lang": "de"}), "ru")

    def test_empty_env_falls_to_russian(self) -> None:
        self.assertEqual(
            i18n.resolve_lang({"TEDDY_LANG": ""}, {"lang": "en"}), "ru"
        )

    def test_case_insensitive(self) -> None:
        self.assertEqual(i18n.resolve_lang({"TEDDY_LANG": " EN "}, {}), "en")

    def test_available_langs_include_ru_and_en(self) -> None:
        langs = i18n.available_langs()
        self.assertIn("ru", langs)
        self.assertIn("en", langs)


class TranslateTest(_LangIsolation):
    def test_configure_switches_language(self) -> None:
        i18n.configure("en")
        self.assertEqual(i18n.current_lang(), "en")
        self.assertEqual(i18n.tr("ui.default_name"), "Teddy")

        i18n.configure("ru")
        self.assertEqual(i18n.current_lang(), "ru")
        self.assertEqual(i18n.tr("ui.default_name"), "Тедди")

    def test_configure_is_idempotent(self) -> None:
        self.assertEqual(i18n.configure("en"), "en")
        self.assertEqual(i18n.configure("en"), "en")
        self.assertEqual(i18n.current_lang(), "en")

    def test_configure_unknown_language_falls_to_russian(self) -> None:
        i18n.configure("xx")
        self.assertEqual(i18n.current_lang(), "ru")

    def test_missing_key_returns_key(self) -> None:
        self.assertEqual(i18n.tr("no.such.key"), "no.such.key")

    def test_fallback_from_en_to_ru(self) -> None:
        def fake_load(lang: str) -> dict[str, str]:
            return {"only.ru": "Русский текст"} if lang == "ru" else {}

        with mock.patch.object(i18n, "_load", side_effect=fake_load):
            i18n.configure("en")
            self.assertEqual(i18n.tr("only.ru"), "Русский текст")

    def test_placeholder_substitution(self) -> None:
        i18n.configure("ru")
        self.assertEqual(
            i18n.tr("start.chat.bye", name="Тедди"),
            "Пока-пока! Тедди будет скучать.",
        )
        i18n.configure("en")
        self.assertEqual(i18n.tr("start.chat.bye", name="Teddy"), "Bye-bye! Teddy will miss you.")

    def test_missing_placeholder_does_not_raise(self) -> None:
        i18n.configure("ru")
        template = i18n.tr("start.chat.bye")
        self.assertIn("{name}", template)
        # Лишний аргумент не подходит к шаблону: вернуть шаблон, не упасть.
        self.assertEqual(i18n.tr("start.chat.bye", who="Тедди"), template)

    def test_help_braces_are_not_broken(self) -> None:
        i18n.configure("ru")
        text = i18n.tr("start.help")
        self.assertIn('"display": {"color": "mono"', text)


class CatalogParityTest(unittest.TestCase):
    def test_key_sets_match(self) -> None:
        self.assertEqual(set(_load_json("ru")), set(_load_json("en")))

    def test_placeholders_match(self) -> None:
        ru = _load_json("ru")
        en = _load_json("en")
        for key in ru:
            self.assertEqual(
                set(PLACEHOLDER.findall(ru[key])),
                set(PLACEHOLDER.findall(en[key])),
                key,
            )

    def test_values_are_non_empty_strings(self) -> None:
        for lang in ("ru", "en"):
            for key, value in _load_json(lang).items():
                self.assertIsInstance(value, str, key)
                self.assertTrue(value.strip(), key)

    def test_english_catalog_has_no_cyrillic(self) -> None:
        for key, value in _load_json("en").items():
            self.assertIsNone(CYRILLIC.search(value), key)


class BrokenCatalogTest(_LangIsolation):
    def test_broken_json_falls_back_to_russian(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "ru.json").write_text(
                json.dumps({"hello": "Привет"}, ensure_ascii=False), encoding="utf-8"
            )
            (folder / "en.json").write_text("{ битый json", encoding="utf-8")
            with mock.patch.object(i18n, "_LOCALES_DIR", folder):
                i18n.configure("en")
                self.assertEqual(i18n.current_lang(), "en")
                self.assertEqual(i18n.tr("hello"), "Привет")
                self.assertEqual(i18n.tr("absent"), "absent")

    def test_missing_catalog_falls_to_russian(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "ru.json").write_text(
                json.dumps({"hello": "Привет"}, ensure_ascii=False), encoding="utf-8"
            )
            with mock.patch.object(i18n, "_LOCALES_DIR", folder):
                self.assertEqual(i18n.resolve_lang({"TEDDY_LANG": "en"}, {}), "ru")
                i18n.configure("en")
                self.assertEqual(i18n.current_lang(), "ru")


class EnglishSmokeTest(_LangIsolation):
    def _capture(self, func) -> str:
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            func()
        return buffer.getvalue()

    def setUp(self) -> None:
        super().setUp()
        i18n.configure("en")

    def test_help_has_no_cyrillic_and_no_ansi(self) -> None:
        output = self._capture(start.cmd_help)
        self.assertNotRegex(output, CYRILLIC)
        self.assertNotIn("\x1b[", output)
        self.assertIn("python start.py check", output)

    def test_help_text_is_english(self) -> None:
        self.assertNotRegex(start.help_text(), CYRILLIC)
        self.assertIn("Commands:", start.help_text())

    def test_ui_helpers_are_english(self) -> None:
        def emit() -> None:
            ui.say("Hello there")
            ui.info("A small hint")
            ui.error("A small problem")

        output = self._capture(emit)
        self.assertNotRegex(output, CYRILLIC)
        self.assertNotIn("\x1b[", output)
        self.assertIn("Teddy:", output)
        self.assertIn("Oops:", output)


class RussianDefaultTest(_LangIsolation):
    def test_default_help_is_russian(self) -> None:
        self.assertEqual(i18n.resolve_lang({}, {}), "ru")
        i18n.configure(i18n.resolve_lang({}, {}))
        self.assertRegex(start.help_text(), CYRILLIC)
        self.assertIn("Команды:", start.help_text())

    def test_catalog_number_of_keys_is_reported(self) -> None:
        # Каталоги должны оставаться содержательными, а не пустыми.
        self.assertGreater(len(_load_json("ru")), 50)


if __name__ == "__main__":
    unittest.main()
