"""Тесты перевода видимого хрома TEDDY (checks, doctor, report, loop, tools, Pet).

Только stdlib. Переменная ``TEDDY_LANG`` изолируется, после каждого теста
язык возвращается к русскому.
"""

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
from teddy import ascii as pet_ascii
from teddy import i18n
from teddy.checks import run_check
from teddy.doctor import run_doctor
from teddy.report import build_report, render_text
from teddy.state import badge_label
from teddy.tools import TOOL_SCHEMAS, UNKNOWN_TOOL_PREFIX, Toolbox

LOCALES = Path(__file__).resolve().parents[1] / "teddy" / "locales"
CYRILLIC = re.compile(r"[А-Яа-яЁё]")
PLACEHOLDER = re.compile(r"\{([a-z_][a-z0-9_]*)\}")
ERROR_MARKER = "Ошибка: "


def _load_json(lang: str) -> dict[str, str]:
    return json.loads((LOCALES / f"{lang}.json").read_text(encoding="utf-8"))


class _State:
    """Мини-двойник State: run_check читает только ``get``."""

    def __init__(self, **values: bool) -> None:
        self.values = values

    def get(self, key: str, default=None):
        return self.values.get(key, default)


class _Memory:
    """Двойник памяти для remember_fact."""

    def __init__(self) -> None:
        self.facts: dict[str, str] = {}
        self.saved = False

    def remember(self, key: str, value: str) -> None:
        self.facts[key] = value

    def save(self) -> None:
        self.saved = True


def _write_progress(
    folder: Path,
    name: str,
    level: int,
    badges: list[str] | None = None,
) -> Path:
    path = folder / name / "progress.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format": "teddy-progress",
        "schema_version": 2,
        "state": {"level": level, "badges": list(badges or [])},
        "pet": {"kind": "bear", "name": "X"},
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


class _LangIsolation(unittest.TestCase):
    """Убрать TEDDY_LANG и вернуть русский язык после теста."""

    def setUp(self) -> None:
        self._saved = os.environ.pop("TEDDY_LANG", None)
        i18n.configure("ru")

    def tearDown(self) -> None:
        if self._saved is None:
            os.environ.pop("TEDDY_LANG", None)
        else:
            os.environ["TEDDY_LANG"] = self._saved
        i18n.configure("ru")

    def _capture(self, func, *args, **kwargs) -> str:
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            func(*args, **kwargs)
        return buffer.getvalue()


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

    def test_english_catalog_has_no_cyrillic(self) -> None:
        for key, value in _load_json("en").items():
            self.assertIsNone(CYRILLIC.search(value), key)


class ChecksTranslationTest(_LangIsolation):
    def _ready_root(self, root: Path) -> None:
        home = root / "teddy_home"
        home.mkdir()
        (home / "address.txt").write_text("дом", encoding="utf-8")
        (home / "diary.txt").write_text("запись", encoding="utf-8")
        (home / "hello.py").write_text(
            "name = input()\nprint(name)\n", encoding="utf-8"
        )
        (home / "helper.py").write_text(
            "def go():\n"
            "    for i in range(3, 0, -1):\n"
            "        print(i)\n"
            "print(input())\n"
            "go()\n"
            "print('Поехали!')\n",
            encoding="utf-8",
        )
        (home / "passport.txt").write_text("паспорт", encoding="utf-8")

    def test_english_checks_have_no_cyrillic(self) -> None:
        i18n.configure("en")
        flags = {
            "talked": True,
            "brain_tested": True,
            "used_tool": True,
            "multi_step": True,
            "persona_set": True,
            "packaged": True,
            "remembers": True,
            "searched": True,
            "multi_tool": True,
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._ready_root(root)
            state = _State(**flags)
            for level in range(13):
                passed, message = run_check(level, root, state)
                self.assertTrue(passed, f"level {level}: {message}")
                self.assertNotRegex(message, CYRILLIC, f"level {level}")

    def test_english_check_failures_have_no_cyrillic(self) -> None:
        i18n.configure("en")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for level in range(13):
                passed, message = run_check(level, root, _State())
                self.assertFalse(passed, f"level {level}")
                self.assertNotRegex(message, CYRILLIC, f"level {level}")

    def test_russian_checks_are_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(
                run_check(0, root, _State(talked=True))[1],
                "Уровень 0 пройден! Тедди проснулся.",
            )
            self.assertEqual(
                run_check(13, root, _State())[1],
                "Все уровни закваски пройдены! Учи Тедди новому и расти дальше.",
            )
            self.assertEqual(
                run_check(1, root, _State())[1],
                "Пока не готово: создай папку teddy_home и файл address.txt "
                "с адресом дома Тедди. Файл не должен быть пустым.",
            )


class DoctorTranslationTest(_LangIsolation):
    def test_english_doctor_has_no_cyrillic_and_no_ansi(self) -> None:
        i18n.configure("en")
        with tempfile.TemporaryDirectory() as temp:
            output = self._capture(run_doctor, Path(temp))
        self.assertNotRegex(output, CYRILLIC)
        self.assertNotIn("\x1b[", output)
        self.assertIn("TEDDY diagnostics", output)
        self.assertIn("Result:", output)

    def test_russian_doctor_is_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            output = self._capture(run_doctor, Path(temp))
        self.assertIn("Диагностика TEDDY", output)
        self.assertIn("Итог:", output)
        self.assertRegex(output, CYRILLIC)


class ReportTranslationTest(_LangIsolation):
    def test_english_report_has_no_cyrillic(self) -> None:
        i18n.configure("en")
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            path = _write_progress(folder, "Ann", 2)
            report = build_report([path], base=folder)
            text = render_text(report)
        self.assertNotRegex(text, CYRILLIC)
        self.assertIn("Students: 1", text)
        self.assertIn("Levels:", text)
        self.assertIn("Stage", text)
        self.assertIn("baby", text)

    def test_russian_report_is_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            path = _write_progress(folder, "Аня", 2)
            report = build_report([path], base=folder)
            text = render_text(report)
        self.assertIn("Учеников: 1", text)
        self.assertIn("Уровни:", text)
        self.assertIn("Отстают:", text)
        self.assertIn("детёныш", text)

    def test_english_report_translates_badges_but_keeps_data(self) -> None:
        i18n.configure("en")
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            path = _write_progress(folder, "Ann", 4, ["Пробуждение"])
            report = build_report([path], base=folder)
            text = render_text(report)
        self.assertEqual(report["students"][0]["badges"], ["Пробуждение"])
        self.assertEqual(report["students"][0]["stage"], "подросток")
        self.assertRegex(report["students"][0]["next_step"], CYRILLIC)
        self.assertIn("Awakening", text)
        self.assertNotRegex(text, CYRILLIC)


class ToolsTranslationTest(_LangIsolation):
    def test_english_tool_replies_and_errors_are_translated(self) -> None:
        i18n.configure("en")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            box = Toolbox(root, memory=_Memory())
            self.assertEqual(box.run("list_files", {}), "The folder is empty.")
            self.assertEqual(
                box.run("write_file", {"path": "note.txt", "text": "hi"}),
                "Saved to note.txt.",
            )
            self.assertEqual(box.run("calculator", {"expr": "2+2"}), "4")
            self.assertEqual(
                box.run("teddy_set_expression", {"expression": "smile"}),
                "Done: smile!",
            )
            self.assertNotRegex(
                box.run_command("ls -la"), CYRILLIC
            )
            self.assertNotRegex(box.search_files("space"), CYRILLIC)
            bad = box.run("read_file", {"path": "../secret.txt"})
            self.assertTrue(bad.startswith(ERROR_MARKER), bad)
            self.assertNotRegex(bad[len(ERROR_MARKER):], CYRILLIC)
            zero = box.run("calculator", {"expr": "2/0"})
            self.assertTrue(zero.startswith(ERROR_MARKER), zero)
            self.assertNotRegex(zero[len(ERROR_MARKER):], CYRILLIC)

    def test_machine_markers_survive_both_languages(self) -> None:
        for lang in ("ru", "en"):
            with self.subTest(lang=lang):
                i18n.configure(lang)
                with tempfile.TemporaryDirectory() as temp:
                    root = Path(temp)
                    (root / "note.txt").write_text("space here", encoding="utf-8")
                    box = Toolbox(root, memory=_Memory())
                    self.assertTrue(
                        box.run("read_file", {"path": "../secret.txt"}).startswith(
                            ERROR_MARKER
                        )
                    )
                    self.assertTrue(
                        box.run("remember_fact", {"key": "name", "value": "Ann"})
                        .startswith("Запомнил:")
                    )
                    self.assertTrue(
                        box.run("search_files", {"query": "space"}).startswith(
                            "Нашёл"
                        )
                    )
                    self.assertTrue(
                        box.run("no_such_tool", {}).startswith(UNKNOWN_TOOL_PREFIX)
                    )


class BadgesAndToolsTest(_LangIsolation):
    def test_badge_label_and_english_status(self) -> None:
        i18n.configure("en")
        self.assertEqual(badge_label("Пробуждение"), "Awakening")
        self.assertEqual(badge_label("Мастер"), "Master")
        self.assertEqual(badge_label("wake"), "Awakening")
        self.assertEqual(badge_label("Свой"), "Свой")

        config = {"pet_kind": "bear", "persona": {"name": "Teddy"}}
        state = _State(
            level=0,
            badges=["Пробуждение", "Дом"],
            talked=False,
        )
        output = self._capture(start.cmd_status, config, state)
        self.assertNotRegex(output, CYRILLIC)
        self.assertIn("Awakening", output)
        self.assertIn("Home", output)

        i18n.configure("ru")
        self.assertEqual(badge_label("Пробуждение"), "Пробуждение")
        output_ru = self._capture(start.cmd_status, config, state)
        self.assertIn("«Пробуждение»", output_ru)
        self.assertIn("«Дом»", output_ru)

    def test_english_tools_listing_has_no_cyrillic(self) -> None:
        i18n.configure("en")
        output = self._capture(start.cmd_tools)
        self.assertNotRegex(output, CYRILLIC)
        for schema in TOOL_SCHEMAS:
            name = schema["function"]["name"]
            self.assertIn(name, output)
        self.assertIn("Read a text file inside Teddy's home.", output)

    def test_russian_tools_listing_is_unchanged(self) -> None:
        i18n.configure("ru")
        output = self._capture(start.cmd_tools)
        for schema in TOOL_SCHEMAS:
            self.assertIn(schema["function"]["description"], output)


class PetLabelTest(_LangIsolation):
    def test_english_pet_label(self) -> None:
        i18n.configure("en")
        self.assertEqual(
            pet_ascii.Pet("bear", "Teddy", level=0).label(),
            "bear Teddy (baby)",
        )
        self.assertEqual(
            pet_ascii.Pet("bear", "Teddy", level=3).label(),
            "bear Teddy (teen)",
        )
        self.assertEqual(
            pet_ascii.Pet("bear", "Teddy", level=6).label(),
            "bear Teddy (cryptic)",
        )

    def test_russian_pet_label_is_unchanged(self) -> None:
        self.assertEqual(
            pet_ascii.Pet("bear", "Teddy", level=0).label(),
            "мишка Teddy (детёныш)",
        )


class BrokenCatalogTest(_LangIsolation):
    def test_broken_english_catalog_falls_back_without_crash(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "ru.json").write_text(
                json.dumps(
                    {
                        "checks.level0.ok": "Русский ответ",
                        "pet.kind.bear": "мишка",
                        "pet.stage.baby": "детёныш",
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            (folder / "en.json").write_text("{ битый json", encoding="utf-8")
            with mock.patch.object(i18n, "_LOCALES_DIR", folder):
                i18n.configure("en")
                self.assertEqual(
                    run_check(0, folder, _State(talked=True))[1],
                    "Русский ответ",
                )

    def test_missing_catalogs_do_not_raise(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "en.json").write_text("{ битый json", encoding="utf-8")
            with mock.patch.object(i18n, "_LOCALES_DIR", folder):
                i18n.configure("en")
                self.assertEqual(
                    run_check(0, folder, _State(talked=True))[1],
                    "checks.level0.ok",
                )
                self.assertEqual(
                    pet_ascii.Pet("bear", "Teddy", level=0).label(),
                    "мишка Teddy (детёныш)",
                )
                empty = folder / "empty"
                empty.mkdir()
                box = Toolbox(folder)
                self.assertEqual(
                    box.run("list_files", {"path": "empty"}),
                    "tools.list.empty",
                )


if __name__ == "__main__":
    unittest.main()
