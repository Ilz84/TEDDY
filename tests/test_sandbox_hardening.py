"""Тесты ужесточения песочницы Тедди (только stdlib, без сети).

Проверяются hardlink, FIFO и спецфайлы, лимиты чтения/записи/списка/вывода,
а также регрессии нормального поведения: обычный файл и симлинк внутри
корня по-прежнему работают.

Опасные открытия (FIFO) выполняются в отдельном процессе с timeout, чтобы
даже ошибка в песочнице не повесила весь набор тестов.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from teddy.tools import _MAX_RESULT_CHARS, Toolbox

REPO_ROOT = Path(__file__).resolve().parents[1]

SKIP_SYMLINKS = "символические ссылки недоступны на этой платформе"
SKIP_LINKS = "жёсткие ссылки недоступны на этой платформе"
SKIP_FIFO = "FIFO недоступны на этой платформе"
FIFO_TIMEOUT = 10

CYRILLIC = re.compile(r"[А-Яа-яЁё]")


class SandboxHardeningBase(unittest.TestCase):
    """Изоляция: base/project — корень, base/outside — внешний мир."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.root = self.base / "project"
        self.root.mkdir()
        self.outside = self.base / "outside"
        self.outside.mkdir()
        self.toolbox = Toolbox(self.root)

    def assert_russian_error(self, result: str) -> None:
        """Ошибка — строка с префиксом «Ошибка:», кириллицей и без ОС-текста."""
        self.assertIsInstance(result, str)
        self.assertTrue(result.startswith("Ошибка:"), result)
        self.assertRegex(result, CYRILLIC)
        lowered = result.lower()
        self.assertNotIn("errno", lowered)
        self.assertNotIn("embedded null", lowered)

    def run_child(self, code: str, *args: object) -> subprocess.CompletedProcess:
        """Запустить проверку в отдельном процессе с жёстким timeout."""
        try:
            return subprocess.run(
                [sys.executable, "-c", code, *[str(arg) for arg in args]],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=FIFO_TIMEOUT,
                check=False,
            )
        except subprocess.TimeoutExpired:
            self.fail(
                "проверка в отдельном процессе не уложилась в "
                f"{FIFO_TIMEOUT} секунд — похоже, открытие заблокировалось"
            )


class RegularFileTest(SandboxHardeningBase):
    def test_regular_file_roundtrip(self) -> None:
        self.assertTrue(
            self.toolbox.run("write_file", {"path": "note.txt", "text": "привет"})
            .startswith("Записал в ")
        )
        self.assertEqual(
            self.toolbox.run("read_file", {"path": "note.txt"}), "привет"
        )

    def test_regular_file_has_single_link_and_is_allowed(self) -> None:
        self.toolbox.run("write_file", {"path": "one.txt", "text": "данные"})
        self.assertEqual(os.stat(self.root / "one.txt").st_nlink, 1)
        self.assertEqual(
            self.toolbox.read_file("one.txt"), "данные"
        )

    def test_symlink_inside_root_still_reads(self) -> None:
        inner = self.root / "inner.txt"
        inner.write_text("внутри проекта", encoding="utf-8")
        link = self.root / "link.txt"
        try:
            link.symlink_to(inner)
        except (OSError, NotImplementedError) as exc:  # pragma: no cover
            self.skipTest(f"{SKIP_SYMLINKS}: {exc}")

        self.assertEqual(
            self.toolbox.run("read_file", {"path": "link.txt"}), "внутри проекта"
        )

    def test_empty_folder_message_preserved(self) -> None:
        self.assertEqual(self.toolbox.list_files("."), "Папка пуста.")

    def test_empty_write_and_shrinking_rewrite(self) -> None:
        big = "X" * 5000
        self.assertTrue(
            self.toolbox.run("write_file", {"path": "short.txt", "text": big})
            .startswith("Записал в ")
        )
        self.assertTrue(
            self.toolbox.run("write_file", {"path": "short.txt", "text": "коротко"})
            .startswith("Записал в ")
        )
        self.assertEqual(self.toolbox.read_file("short.txt"), "коротко")
        self.assertEqual((self.root / "short.txt").stat().st_size, 14)

        self.assertTrue(
            self.toolbox.run("write_file", {"path": "short.txt", "text": ""})
            .startswith("Записал в ")
        )
        self.assertEqual(self.toolbox.read_file("short.txt"), "")
        self.assertEqual((self.root / "short.txt").stat().st_size, 0)

    def test_search_follows_symlink_inside_root(self) -> None:
        real = self.root / "real.txt"
        real.write_text("секретный текст", encoding="utf-8")
        link = self.root / "link.txt"
        try:
            link.symlink_to(real)
        except (OSError, NotImplementedError) as exc:  # pragma: no cover
            self.skipTest(f"{SKIP_SYMLINKS}: {exc}")

        result = self.toolbox.run("search_files", {"query": "секретный"})
        self.assertIn("link.txt", result)
        self.assertIn("real.txt", result)


class ListSymlinksTest(SandboxHardeningBase):
    """list_files: symlink наружу скрыт, внутренний и обычный файл видны."""

    def _make_symlink(self, link: Path, target: Path) -> None:
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError) as exc:  # pragma: no cover
            self.skipTest(f"{SKIP_SYMLINKS}: {exc}")

    def test_symlink_outside_root_is_hidden(self) -> None:
        (self.outside / "secret.txt").write_text("ВНЕШНИЙ", encoding="utf-8")
        (self.outside / "secret_dir").mkdir()
        self._make_symlink(
            self.root / "outside-file.txt", self.outside / "secret.txt"
        )
        self._make_symlink(
            self.root / "outside-dir", self.outside / "secret_dir"
        )
        (self.root / "note.txt").write_text("рядом", encoding="utf-8")

        result = self.toolbox.list_files(".")
        self.assertNotIn("outside-file.txt", result)
        self.assertNotIn("outside-dir", result)
        self.assertIn("note.txt", result)

    def test_symlink_inside_root_is_visible(self) -> None:
        inner = self.root / "inner.txt"
        inner.write_text("внутри проекта", encoding="utf-8")
        self._make_symlink(self.root / "link.txt", inner)

        result = self.toolbox.list_files(".")
        self.assertIn("link.txt", result)
        self.assertIn("inner.txt", result)
        self.assertNotIn("Папка пуста.", result)

    def test_broken_symlink_is_handled(self) -> None:
        # Битая цель снаружи не раскрывает имя.
        self._make_symlink(
            self.root / "outside-broken.txt", self.outside / "нет-такого.txt"
        )
        self._make_symlink(self.root / "inside-broken.txt", self.root / "nope.txt")
        (self.root / "note.txt").write_text("рядом", encoding="utf-8")

        result = self.toolbox.list_files(".")
        self.assertNotIn("outside-broken.txt", result)
        if os.name == "nt":
            # На Windows resolve() не может разрешить битую ссылку, поэтому
            # строка скрывается. Это безопасно: цель наружу не раскрывается,
            # а обычные файлы рядом по-прежнему видны.
            self.assertNotIn("inside-broken.txt", result)
        else:
            # На POSIX resolve() возвращает путь цели даже для битой ссылки,
            # поэтому внутренняя ссылка видна.
            self.assertIn("inside-broken.txt", result)
        self.assertIn("note.txt", result)

    def test_limit_and_suffix_count_visible_entries(self) -> None:
        # 250 обычных файлов + 3 внешние ссылки: лимит и «и ещё N.» — по видимым.
        many = self.root / "many"
        many.mkdir()
        for index in range(250):
            (many / f"v{index:03d}.txt").write_text("x", encoding="utf-8")
        (self.outside / "secret.txt").write_text("s", encoding="utf-8")
        for index in range(3):
            self._make_symlink(
                many / f"hidden{index}.txt", self.outside / "secret.txt"
            )

        lines = self.toolbox.list_files("many").splitlines()
        self.assertEqual(len(lines), 201)
        self.assertEqual(lines[-1], "… и ещё 50.")
        self.assertIn("v000.txt", lines)
        self.assertNotIn("hidden0.txt", lines)


@unittest.skipUnless(hasattr(os, "link"), SKIP_LINKS)
class HardlinkTest(SandboxHardeningBase):
    def _make_hardlink(self, marker: str = "ВНЕШНИЙ_СЕКРЕТ") -> Path:
        outside_file = self.outside / "secret.txt"
        outside_file.write_text(marker, encoding="utf-8")
        inside_link = self.root / "hard.txt"
        try:
            os.link(outside_file, inside_link)
        except OSError as exc:  # pragma: no cover
            self.skipTest(f"{SKIP_LINKS}: {exc}")
        return outside_file

    def test_read_hardlink_to_outside_rejected(self) -> None:
        outside_file = self._make_hardlink()
        result = self.toolbox.run("read_file", {"path": "hard.txt"})
        self.assert_russian_error(result)
        self.assertIn("двойник", result)
        self.assertNotIn("ВНЕШНИЙ_СЕКРЕТ", result)
        self.assertEqual(
            outside_file.read_text(encoding="utf-8"), "ВНЕШНИЙ_СЕКРЕТ"
        )

    def test_write_hardlink_to_outside_rejected(self) -> None:
        outside_file = self._make_hardlink("НЕ_МЕНЯТЬ")
        result = self.toolbox.run(
            "write_file", {"path": "hard.txt", "text": "ВЗЛОМ"}
        )
        self.assert_russian_error(result)
        self.assertIn("двойник", result)
        self.assertEqual(
            outside_file.read_text(encoding="utf-8"), "НЕ_МЕНЯТЬ"
        )

    def test_search_skips_hardlink(self) -> None:
        self._make_hardlink("ПОИСКОВЫЙ_СЕКРЕТ")
        result = self.toolbox.run("search_files", {"query": "ПОИСКОВЫЙ"})
        self.assertIn("Ничего не нашёл", result)
        self.assertNotIn("hard.txt", result)
        self.assertNotIn("ПОИСКОВЫЙ_СЕКРЕТ", result)


class LimitsTest(SandboxHardeningBase):
    def test_large_read_marked_and_bounded(self) -> None:
        (self.root / "big.txt").write_bytes(b"x" * 250_000)
        result = self.toolbox.read_file("big.txt")
        self.assertIn("Файл большой", result)
        self.assertLessEqual(len(result), 200_100)
        self.assertGreaterEqual(len(result), 200_000)

    def test_large_write_rejected(self) -> None:
        result = self.toolbox.run(
            "write_file", {"path": "huge.txt", "text": "y" * 200_001}
        )
        self.assert_russian_error(result)
        self.assertIn("200 КБ", result)
        self.assertFalse((self.root / "huge.txt").exists())

    def test_large_cyrillic_write_rejected_by_bytes(self) -> None:
        # 100 001 буква «ю» — это 200 002 байта, больше лимита чтения.
        result = self.toolbox.run(
            "write_file", {"path": "huge-ru.txt", "text": "ю" * 100_001}
        )
        self.assert_russian_error(result)
        self.assertFalse((self.root / "huge-ru.txt").exists())

    def test_exact_read_limit_has_no_mark(self) -> None:
        (self.root / "exact.txt").write_bytes(b"x" * 200_000)
        result = self.toolbox.read_file("exact.txt")
        self.assertEqual(len(result), 200_000)
        self.assertNotIn("Файл большой", result)

    def test_multibyte_cut_is_safe(self) -> None:
        # 66 667 «☃» = 200 001 байт; лимит 200 000 режет третий байт символа.
        (self.root / "cut.txt").write_bytes("☃".encode("utf-8") * 66_667)
        result = self.toolbox.read_file("cut.txt")
        self.assertIn("Файл большой", result)
        self.assertIn("\ufffd", result)

    def test_list_files_capped(self) -> None:
        many = self.root / "many"
        many.mkdir()
        for index in range(250):
            (many / f"f{index:03d}.txt").write_text("x", encoding="utf-8")

        lines = self.toolbox.list_files("many").splitlines()
        self.assertEqual(len(lines), 201)
        self.assertEqual(lines[-1], "… и ещё 50.")
        self.assertIn("f000.txt", lines)
        self.assertNotIn("f249.txt", lines)

    def test_run_truncates_long_output(self) -> None:
        result = self.toolbox.run(
            "run_command", {"cmd": "echo " + "z" * 25_000}
        )
        self.assertLessEqual(len(result), _MAX_RESULT_CHARS)
        self.assertIn("Ответ оказался длинным", result)

    def test_run_truncates_large_read_too(self) -> None:
        (self.root / "big.txt").write_bytes(b"x" * 250_000)
        result = self.toolbox.run("read_file", {"path": "big.txt"})
        self.assertLessEqual(len(result), _MAX_RESULT_CHARS)
        self.assertIn("Ответ оказался длинным", result)


@unittest.skipUnless(hasattr(os, "mkfifo"), SKIP_FIFO)
class FifoTest(SandboxHardeningBase):
    """FIFO не открывается, а отказ не блокирует процесс."""

    def setUp(self) -> None:
        super().setUp()
        self.fifo = self.root / "pipe"
        try:
            os.mkfifo(self.fifo)
        except OSError as exc:  # pragma: no cover
            self.skipTest(f"{SKIP_FIFO}: {exc}")

    def test_read_fifo_refused_in_subprocess(self) -> None:
        code = (
            "import sys\n"
            "from pathlib import Path\n"
            "from teddy.tools import Toolbox\n"
            "result = Toolbox(Path(sys.argv[1])).run('read_file', {'path': 'pipe'})\n"
            "print(result)\n"
            "sys.exit(0 if result.startswith('Ошибка:') else 3)\n"
        )
        proc = self.run_child(code, self.root)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Ошибка:", proc.stdout)

    def test_write_fifo_does_not_block_in_subprocess(self) -> None:
        code = (
            "import sys\n"
            "from pathlib import Path\n"
            "from teddy.tools import Toolbox\n"
            "result = Toolbox(Path(sys.argv[1])).run("
            "'write_file', {'path': 'pipe', 'text': 'ЭХО'})\n"
            "print(result)\n"
            "sys.exit(0 if result.startswith('Ошибка:') else 3)\n"
        )
        proc = self.run_child(code, self.root)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Ошибка:", proc.stdout)

    def test_search_fifo_does_not_block_in_subprocess(self) -> None:
        code = (
            "import sys\n"
            "from pathlib import Path\n"
            "from teddy.tools import Toolbox\n"
            "result = Toolbox(Path(sys.argv[1])).run("
            "'search_files', {'query': 'СЕКРЕТ_ИЗ_ТРУБЫ'})\n"
            "print(result)\n"
            "ok = isinstance(result, str) and 'Ничего не нашёл' in result\n"
            "sys.exit(0 if ok else 3)\n"
        )
        proc = self.run_child(code, self.root)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Ничего не нашёл", proc.stdout)


class ErrorTextTest(SandboxHardeningBase):
    def test_missing_file_error_is_russian(self) -> None:
        self.assert_russian_error(
            self.toolbox.run("read_file", {"path": "нет.txt"})
        )

    def test_write_into_folder_error_preserved(self) -> None:
        result = self.toolbox.run("write_file", {"path": ".", "text": "X"})
        self.assert_russian_error(result)
        self.assertIn("нельзя записать текст в папку", result)

    def test_not_a_folder_error_preserved(self) -> None:
        (self.root / "file.txt").write_text("x", encoding="utf-8")
        result = self.toolbox.run("list_files", {"path": "file.txt"})
        self.assert_russian_error(result)
        self.assertIn("это не папка", result)

    def test_unknown_tool_prefix_preserved(self) -> None:
        result = self.toolbox.run("не_инструмент", {})
        self.assert_russian_error(result)
        self.assertIn("Тедди пока не знает инструмент", result)


if __name__ == "__main__":
    unittest.main()
