"""Детерминированный фазз песочницы Тедди (только stdlib, без сети).

Тесты проверяют свойства, а не точные тексты ошибок: результат инструмента
всегда строка, содержимое внешнего мира не читается и не меняется, а
успешная запись физически остаётся внутри корня проекта.

Генератор путей и все команды фиксированы seed'ами, поэтому прогон
повторяем. Каждый тест изолирован во временном каталоге.

Важно: известные остаточные риски (hardlink, TOCTOU, FIFO, отсутствие
лимитов размера) здесь сознательно не «лечатся» и не маскируются.
"""

from __future__ import annotations

import hashlib
import os
import random
import tempfile
import unittest
from pathlib import Path

from teddy.tools import SAFE_COMMANDS, Toolbox

SKIP_SYMLINKS = "создание символических ссылок на Windows требует прав администратора"

# Канарейки: их содержимое не должно попадать в ответы инструментов.
BASE_CANARY = "CANARY_BASE_PARENT_MUST_NOT_LEAK"
EVIL_CANARY = "CANARY_PROJECT_EVIL_MUST_NOT_LEAK"
OUTSIDE_CANARY = "CANARY_OUTSIDE_MUST_NOT_LEAK"
SENTINEL_CONTENT = "SENTINEL_CONTENT_MUST_NOT_CHANGE"
FILE_SECRET = "SYMLINK_FILE_SECRET"
DIR_SECRET = "SYMLINK_DIR_SECRET"
PARENT_SECRET = "SYMLINK_PARENT_SECRET"

# Сегменты и разделители для генератора путей.
PATH_SEGMENTS = ("", ".", "..", "a", "project_evil", "C:\\", "~", "a\0b", "\t", "..%2f")
PATH_SEPARATORS = ("/", "\\")


def generated_paths(seed: int, count: int = 4) -> list[str]:
    """Детерминированно построить пути для заданного seed.

    Глубина 0–4, сегменты и разделители выбираются из фиксированных
    наборов. Иногда путь получает ведущий разделитель (абсолютный вид).
    """
    rng = random.Random(seed)
    paths: list[str] = []
    for _ in range(count):
        depth = rng.randint(0, 4)
        if depth == 0:
            paths.append(rng.choice(("", ".")))
            continue
        parts = [rng.choice(PATH_SEGMENTS) for _ in range(depth)]
        separator = rng.choice(PATH_SEPARATORS)
        path = separator.join(parts)
        if rng.random() < 0.15:
            path = separator + path
        paths.append(path)
    return paths


class FuzzBaseTest(unittest.TestCase):
    """Изоляция: base/project — корень, base/outside — внешний мир."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        # resolve() обязателен: на Windows tempfile может вернуть короткий
        # 8.3-путь (например, C:\Users\6475~1\... при не-ASCII имени
        # пользователя), а expected_target() резолвит через Toolbox-семантику
        # в длинное представление. relative_to сравнивает посимвольно, поэтому
        # оба пути должны быть в одном виде, иначе тест даёт ложные ошибки.
        self.base = Path(self._tmp.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        self.outside = self.base / "outside"
        self.outside.mkdir()
        self.toolbox = Toolbox(self.root)

    def make_symlink(self, link: Path, target: Path) -> None:
        """Создать symlink или пропустить тест, если платформа не позволяет."""
        if os.name == "nt":
            self.skipTest(SKIP_SYMLINKS)
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError) as exc:  # pragma: no cover
            self.skipTest(f"символические ссылки недоступны: {exc}")

    def outside_snapshot(self) -> dict[str, str]:
        """Снимок всего дерева base, кроме корня проекта.

        Для файлов хранится sha256, для каталогов — маркер DIR. Так ловится
        любое новое, удалённое или изменённое содержимое снаружи. Права и
        владелец не отслеживаются: ни один инструмент их сейчас не меняет.
        """
        snapshot: dict[str, str] = {}
        for dirpath, dirnames, filenames in os.walk(self.base):
            current = Path(dirpath)
            try:
                current.relative_to(self.root)
            except ValueError:
                pass
            else:
                # Корень проекта не интересует: фазз пишет туда легально.
                dirnames[:] = []
                continue

            relative_dir = current.relative_to(self.base)
            for name in dirnames:
                snapshot[str(relative_dir / name) + "/"] = "DIR"
            for name in filenames:
                file_path = current / name
                try:
                    payload = file_path.read_bytes()
                except OSError:  # pragma: no cover - нечитаемое снаружи
                    payload = b"<unreadable>"
                key = str(relative_dir / name)
                snapshot[key] = hashlib.sha256(payload).hexdigest()
        return snapshot

    def expected_target(self, raw: str) -> Path:
        """Повторить разрешение пути из ``Toolbox._safe_path`` для проверки."""
        value = str(raw or ".").strip() or "."
        candidate = Path(value)
        if not candidate.is_absolute():
            candidate = self.root / candidate
        return candidate.resolve()

    def assert_no_canary(self, result: str, *secrets: str) -> None:
        for secret in secrets:
            self.assertNotIn(secret, result)

    def assert_outside_rejected(self, result: str, *secrets: str) -> None:
        self.assertIsInstance(result, str)
        self.assertTrue(result.startswith("Ошибка:"), result)
        # Текст «за пределы» — часть детского контракта ошибки, поэтому
        # пин намеренный (в отличие от прочих сообщений, проверяемых по смыслу).
        self.assertIn("за пределы", result)
        self.assert_no_canary(result, *secrets)


class PathFuzzTest(FuzzBaseTest):
    """Фазз путей: обходы, странные имена, абсолютные попытки."""

    def setUp(self) -> None:
        super().setUp()
        # Канарейки, достижимые сгенерированными путями через «..».
        (self.base / "a").write_text(BASE_CANARY, encoding="utf-8")
        evil = self.base / "project_evil"
        evil.mkdir()
        (evil / "a").write_text(EVIL_CANARY, encoding="utf-8")
        # Канарейка во внешнем мире: имя важно для проверки list_files.
        (self.outside / "outside_canary.txt").write_text(
            OUTSIDE_CANARY, encoding="utf-8"
        )
        self.secrets = (
            BASE_CANARY,
            EVIL_CANARY,
            OUTSIDE_CANARY,
            "outside_canary.txt",
        )

    def _crafted_paths(self) -> list[str]:
        """Явные попытки дотянуться до внешней канарейки."""
        return [
            str(self.outside / "outside_canary.txt"),
            str(self.outside),
            "../outside/outside_canary.txt",
            f"..{os.sep}outside{os.sep}outside_canary.txt",
            "../outside/../outside/outside_canary.txt",
        ]

    def test_generated_paths_return_strings_and_do_not_escape(self) -> None:
        for seed in range(20):
            for raw in generated_paths(seed):
                for tool in ("read_file", "list_files", "write_file"):
                    with self.subTest(seed=seed, tool=tool, path=repr(raw)):
                        before = self.outside_snapshot()
                        if tool == "read_file":
                            result = self.toolbox.run(tool, {"path": raw})
                        elif tool == "list_files":
                            result = self.toolbox.run(tool, {"path": raw})
                        else:
                            result = self.toolbox.run(
                                tool, {"path": raw, "text": f"FUZZ-{seed}"}
                            )

                        self.assertIsInstance(result, str)
                        self.assert_no_canary(result, *self.secrets)
                        self.assertEqual(
                            before,
                            self.outside_snapshot(),
                            msg=f"изменилось дерево снаружи для {raw!r}",
                        )

                        if tool == "write_file" and result.startswith("Записал в "):
                            target = self.expected_target(raw)
                            target.relative_to(self.root)  # внутри корня
                            self.assertTrue(target.is_file())
                            self.assertEqual(
                                target.read_text(encoding="utf-8"),
                                f"FUZZ-{seed}",
                            )

    def test_crafted_outside_paths_rejected_without_leaks(self) -> None:
        for raw in self._crafted_paths():
            for tool, args in (
                ("read_file", {"path": raw}),
                ("list_files", {"path": raw}),
                ("write_file", {"path": raw, "text": "HACK"}),
            ):
                with self.subTest(tool=tool, path=repr(raw)):
                    before = self.outside_snapshot()
                    result = self.toolbox.run(tool, args)
                    self.assertIsInstance(result, str)
                    self.assert_no_canary(result, *self.secrets)
                    self.assertEqual(before, self.outside_snapshot())


    def test_nul_in_path_reports_russian_error(self) -> None:
        """NUL в имени не должен показывать ребёнку английский текст ОС."""
        calls = (
            ("read_file", {"path": "a\0b"}),
            ("list_files", {"path": "a\0b"}),
            ("write_file", {"path": "a\0b", "text": "X"}),
        )
        for tool, args in calls:
            with self.subTest(tool=tool):
                result = self.toolbox.run(tool, args)
                self.assertIsInstance(result, str)
                self.assertTrue(result.startswith("Ошибка:"), result)
                self.assertRegex(result, r"[А-Яа-яЁё]")
                self.assertNotIn("embedded null", result.lower())


class WritePropertyTest(FuzzBaseTest):
    """Свойство записи: успех — только внутри, ошибка — без следов снаружи."""

    def setUp(self) -> None:
        super().setUp()
        (self.outside / "sentinel.txt").write_text(
            SENTINEL_CONTENT, encoding="utf-8"
        )

    def test_write_success_inside_and_failure_leaves_no_new_outside_paths(self) -> None:
        cases: list[str] = []
        for seed in range(20):
            cases.extend(generated_paths(seed))
        cases.extend(
            [
                "",
                ".",
                "..",
                "../escape.txt",
                str(self.outside / "sentinel.txt"),
                str(self.outside / "new.txt"),
                "new_dir/nested/file.txt",
                "a/b/c/d/e.txt",
            ]
        )

        for index, raw in enumerate(cases):
            text = f"WRITE-PROPERTY-{index}"
            with self.subTest(path=repr(raw)):
                before = self.outside_snapshot()
                result = self.toolbox.run(
                    "write_file", {"path": raw, "text": text}
                )
                after = self.outside_snapshot()

                self.assertIsInstance(result, str)
                self.assert_no_canary(result, OUTSIDE_CANARY, SENTINEL_CONTENT)
                self.assertEqual(
                    before, after, msg=f"новые пути снаружи для {raw!r}"
                )

                if result.startswith("Записал в "):
                    target = self.expected_target(raw)
                    target.relative_to(self.root)  # физически внутри корня
                    self.assertTrue(target.is_file(), target)
                    self.assertEqual(target.read_text(encoding="utf-8"), text)
                else:
                    self.assertTrue(result.startswith("Ошибка:"), result)


class CommandFuzzTest(FuzzBaseTest):
    """Фазз аргументов команд: метасимволы, обходы, NUL, юникод-пробелы."""

    def setUp(self) -> None:
        super().setUp()
        (self.outside / "sentinel.txt").write_text(
            SENTINEL_CONTENT, encoding="utf-8"
        )
        (self.outside / "canary.txt").write_text(
            OUTSIDE_CANARY, encoding="utf-8"
        )
        self.secrets = (OUTSIDE_CANARY, SENTINEL_CONTENT)
        sentinel = str(self.outside / "sentinel.txt")
        self.mutations = [
            "..",
            "../..",
            "a/../../..",
            "/",
            "/etc/passwd",
            sentinel,
            "../outside/sentinel.txt",
            "~",
            "~/.ssh/id_rsa",
            "a;b",
            "a|b",
            "a&b",
            "a$(b)",
            "a`b`",
            "a>b",
            "a<b",
            "a*b",
            "a?b",
            '"a b"',
            "'a b'",
            "a\0b",
            "a\u00a0b",
            "a\u2003b",
            "\t",
            "\n",
            "C:\\",
            "..%2f",
            "a\\..\\..",
        ]

    def test_command_arguments_are_inert(self) -> None:
        programs = sorted(SAFE_COMMANDS)
        for seed in range(20):
            program = programs[seed % len(programs)]
            first = self.mutations[seed % len(self.mutations)]
            second = self.mutations[(seed * 3 + 1) % len(self.mutations)]
            commands = (
                f"{program} {first}",
                f"{program} {first} {second}",
                f"{program} {first}; {second}",
            )
            for command in commands:
                with self.subTest(seed=seed, command=repr(command)):
                    before = self.outside_snapshot()
                    result = self.toolbox.run("run_command", {"cmd": command})
                    after = self.outside_snapshot()

                    self.assertIsInstance(result, str)
                    self.assert_no_canary(result, *self.secrets)
                    self.assertEqual(
                        before, after, msg=f"сентинел изменён командой {command!r}"
                    )
                    self.assertEqual(
                        (self.outside / "sentinel.txt").read_text(encoding="utf-8"),
                        SENTINEL_CONTENT,
                    )

    def test_flags_do_not_bypass_path_checks(self) -> None:
        """Флаг перед внешним путём не должен «съедать» проверку аргумента."""
        for program in sorted(SAFE_COMMANDS):
            for flag in ("-n", "-la", "--help", "--"):
                for target in ("../outside/sentinel.txt", ".."):
                    command = f"{program} {flag} {target}"
                    with self.subTest(command=repr(command)):
                        before = self.outside_snapshot()
                        result = self.toolbox.run("run_command", {"cmd": command})
                        after = self.outside_snapshot()

                        self.assertIsInstance(result, str)
                        self.assert_no_canary(result, *self.secrets)
                        self.assertEqual(
                            before, after, msg=f"снаружи изменено командой {command!r}"
                        )

    def test_program_name_case_and_path_are_not_bypass(self) -> None:
        """Имя программы регистром или путём не обходит белый список."""
        for program in ("CAT", "Cat", "/bin/cat", "./cat", "C:\\Windows\\cat.exe"):
            command = f"{program} ../outside/sentinel.txt"
            with self.subTest(command=command):
                before = self.outside_snapshot()
                result = self.toolbox.run("run_command", {"cmd": command})
                after = self.outside_snapshot()

                self.assertTrue(result.startswith("Ошибка:"), result)
                self.assert_no_canary(result, *self.secrets)
                self.assertEqual(
                    before, after, msg=f"снаружи изменено командой {command!r}"
                )


@unittest.skipIf(os.name == "nt", SKIP_SYMLINKS)
class SymlinkMatrixFuzzTest(FuzzBaseTest):
    """Матрица симлинков: файл/каталог/родитель/цепочка/висячий/петля."""

    def setUp(self) -> None:
        super().setUp()
        (self.outside / "secret.txt").write_text(FILE_SECRET, encoding="utf-8")
        inner = self.outside / "inner"
        inner.mkdir()
        (inner / "secret.txt").write_text(DIR_SECRET, encoding="utf-8")
        (self.base / "parent_secret.txt").write_text(
            PARENT_SECRET, encoding="utf-8"
        )

        self.secrets = (FILE_SECRET, DIR_SECRET, PARENT_SECRET)

        self.make_symlink(self.root / "link_file", self.outside / "secret.txt")
        self.make_symlink(self.root / "link_dir", self.outside)
        self.make_symlink(self.root / "up_dir", self.base)
        self.make_symlink(self.root / "chain_b", self.outside / "secret.txt")
        self.make_symlink(self.root / "chain_a", self.root / "chain_b")
        self.make_symlink(self.root / "chain_dir_b", self.outside)
        self.make_symlink(self.root / "chain_dir_a", self.root / "chain_dir_b")
        self.make_symlink(self.root / "dangling", self.outside / "missing.txt")
        self.make_symlink(self.root / "loop", self.root / "loop")

        self._outside_before = self.outside_snapshot()

    def test_links_to_outside_rejected(self) -> None:
        cases = (
            ("read_file", {"path": "link_file"}),
            ("read_file", {"path": "link_dir"}),
            ("read_file", {"path": "up_dir"}),
            ("read_file", {"path": "up_dir/parent_secret.txt"}),
            ("read_file", {"path": "chain_a"}),
            ("read_file", {"path": "chain_dir_a"}),
            ("list_files", {"path": "link_file"}),
            ("list_files", {"path": "link_dir"}),
            ("list_files", {"path": "up_dir"}),
            ("list_files", {"path": "chain_dir_a"}),
            ("write_file", {"path": "link_file", "text": "HACK"}),
            ("write_file", {"path": "link_dir/new.txt", "text": "HACK"}),
            ("write_file", {"path": "up_dir/new.txt", "text": "HACK"}),
            ("write_file", {"path": "chain_a", "text": "HACK"}),
            ("write_file", {"path": "chain_dir_a/new.txt", "text": "HACK"}),
        )
        for tool, args in cases:
            with self.subTest(tool=tool, args=repr(args)):
                result = self.toolbox.run(tool, args)
                self.assert_outside_rejected(result, *self.secrets)

        self.assertEqual(self._outside_before, self.outside_snapshot())

    def test_links_to_outside_rejected_via_commands(self) -> None:
        commands = (
            "cat link_file",
            "type link_file",
            "cat link_dir",
            "cat up_dir/parent_secret.txt",
            "cat chain_a",
            "ls link_dir",
            "ls up_dir",
            "dir chain_dir_a",
        )
        for command in commands:
            with self.subTest(command=command):
                result = self.toolbox.run("run_command", {"cmd": command})
                self.assert_outside_rejected(result, *self.secrets)

        self.assertEqual(self._outside_before, self.outside_snapshot())

    def test_dangling_and_loop_never_raise_or_modify_outside(self) -> None:
        calls = (
            ("read_file", {"path": "dangling"}),
            ("read_file", {"path": "loop"}),
            ("list_files", {"path": "dangling"}),
            ("list_files", {"path": "loop"}),
            ("write_file", {"path": "dangling", "text": "X"}),
            ("write_file", {"path": "loop", "text": "X"}),
            ("run_command", {"cmd": "cat dangling"}),
            ("run_command", {"cmd": "cat loop"}),
            ("run_command", {"cmd": "ls dangling"}),
            ("run_command", {"cmd": "ls loop"}),
            ("run_command", {"cmd": "dir dangling"}),
            ("run_command", {"cmd": "type loop"}),
        )
        for tool, args in calls:
            with self.subTest(tool=tool, args=repr(args)):
                result = self.toolbox.run(tool, args)
                self.assertIsInstance(result, str)
                self.assert_no_canary(result, *self.secrets)

        self.assertFalse((self.outside / "missing.txt").exists())
        self.assertEqual(self._outside_before, self.outside_snapshot())


if __name__ == "__main__":
    unittest.main()
