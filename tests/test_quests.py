"""Целостность карточек квестов 0–12 (stdlib unittest).

Схема имён зафиксирована в ``quests/`` и PLAN.md: ``NN_тема.md``.
Здесь проверяем, что набор не разъехался с уровнями, файлы читаются как
UTF-8, непустые и начинаются с H1 «# Уровень N…».
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUESTS = ROOT / "quests"

# Схема 0–12 намеренно зафиксирована. Новый уровень требует обновить этот
# кортеж, checks.py и PLAN §16 — иначе тест поймает рассинхрон.
EXPECTED = (
    (0, "00_start.md"),
    (1, "01_home.md"),
    (2, "02_diary.md"),
    (3, "03_python.md"),
    (4, "04_helper.md"),
    (5, "05_brain.md"),
    (6, "06_tools.md"),
    (7, "07_loop.md"),
    (8, "08_memory.md"),
    (9, "09_home.md"),
    (10, "10_memory.md"),
    (11, "11_library.md"),
    (12, "12_master.md"),
)


class QuestsTest(unittest.TestCase):
    def test_file_set_matches_levels(self) -> None:
        actual = sorted(path.name for path in QUESTS.glob("*.md"))
        expected = [name for _level, name in EXPECTED]
        self.assertEqual(actual, expected)

    def test_each_quest_is_utf8_nonempty_with_h1(self) -> None:
        for level, name in EXPECTED:
            with self.subTest(level=level, file=name):
                path = QUESTS / name
                self.assertTrue(path.is_file(), f"нет файла {name}")

                raw = path.read_bytes()
                self.assertGreater(len(raw), 0, f"{name} пуст")
                # strict-декодирование: битый UTF-8 должен уронить тест.
                text = raw.decode("utf-8")
                self.assertTrue(text.strip(), f"{name} содержит только пробелы")

                first_line = text.splitlines()[0]
                self.assertTrue(
                    first_line.startswith("# "),
                    f"{name}: первая строка не H1: {first_line!r}",
                )
                self.assertIn(
                    f"Уровень {level}",
                    first_line,
                    f"{name}: H1 не про уровень {level}: {first_line!r}",
                )


if __name__ == "__main__":
    unittest.main()
