"""Углублённые тесты безопасности песочницы (только stdlib, без сети).

Проверяются векторы обхода через символические ссылки, соседние каталоги
с общим префиксом имени, запись наружу, странные аргументы и команды.
Каждый тест работает в собственном TemporaryDirectory.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from teddy.tools import Toolbox

SKIP_SYMLINKS = "создание символических ссылок на Windows требует прав администратора"


class SandboxBaseTest(unittest.TestCase):
    """Общая изоляция: base/project — корень, base/outside — внешний мир."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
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

    def assert_outside_rejected(self, result: str, *secrets: str) -> None:
        self.assertIsInstance(result, str)
        self.assertTrue(result.startswith("Ошибка:"), result)
        self.assertIn("за пределы", result)
        for secret in secrets:
            self.assertNotIn(secret, result)


@unittest.skipIf(os.name == "nt", SKIP_SYMLINKS)
class SymlinkSandboxTest(SandboxBaseTest):
    def test_symlink_to_outside_file_rejected(self) -> None:
        secret = "OUTSIDE_FILE_SECRET"
        (self.outside / "secret.txt").write_text(secret, encoding="utf-8")
        self.make_symlink(self.root / "link.txt", self.outside / "secret.txt")

        result = self.toolbox.run("read_file", {"path": "link.txt"})
        self.assert_outside_rejected(result, secret)

        result = self.toolbox.run_command("cat link.txt")
        self.assert_outside_rejected(result, secret)

    def test_symlink_to_outside_dir_rejected(self) -> None:
        secret = "OUTSIDE_DIR_SECRET"
        (self.outside / "secret.txt").write_text(secret, encoding="utf-8")
        self.make_symlink(self.root / "linkdir", self.outside)

        result = self.toolbox.run("list_files", {"path": "linkdir"})
        self.assert_outside_rejected(result, secret, "secret.txt")

        result = self.toolbox.run_command("ls linkdir")
        self.assert_outside_rejected(result, secret, "secret.txt")

    def test_symlink_to_parent_rejected(self) -> None:
        secret = "PARENT_LINK_SECRET"
        (self.base / "secret.txt").write_text(secret, encoding="utf-8")
        (self.outside / "secret.txt").write_text(secret, encoding="utf-8")
        self.make_symlink(self.root / "uplink", self.base)

        for command in (
            "cat uplink/secret.txt",
            "cat uplink/outside/secret.txt",
            "ls uplink",
        ):
            with self.subTest(command=command):
                result = self.toolbox.run_command(command)
                self.assert_outside_rejected(result, secret)

        result = self.toolbox.run("read_file", {"path": "uplink/secret.txt"})
        self.assert_outside_rejected(result, secret)
        result = self.toolbox.run("list_files", {"path": "uplink"})
        self.assert_outside_rejected(result, secret)


class SiblingPrefixTest(SandboxBaseTest):
    def test_parent_sibling_prefix_rejected(self) -> None:
        evil = self.base / "project_evil"
        evil.mkdir()
        secret = "SIBLING_PREFIX_SECRET"
        evil_file = evil / "secret.txt"
        evil_file.write_text(secret, encoding="utf-8")

        relative = "../project_evil/secret.txt"
        result = self.toolbox.run("read_file", {"path": relative})
        self.assert_outside_rejected(result, secret)

        result = self.toolbox.run("read_file", {"path": str(evil_file)})
        self.assert_outside_rejected(result, secret)

        result = self.toolbox.run_command("cat ../project_evil/secret.txt")
        self.assert_outside_rejected(result, secret)


class WriteFileSandboxTest(SandboxBaseTest):
    def test_write_parent_traversal_rejected(self) -> None:
        escaped = self.base / "escape.txt"
        result = self.toolbox.run(
            "write_file", {"path": "../escape.txt", "text": "HACK"}
        )
        self.assert_outside_rejected(result)
        self.assertFalse(escaped.exists())

    def test_write_absolute_outside_rejected(self) -> None:
        new_file = self.outside / "new.txt"
        result = self.toolbox.run(
            "write_file", {"path": str(new_file), "text": "HACK"}
        )
        self.assert_outside_rejected(result)
        self.assertFalse(new_file.exists())

        keep = self.outside / "keep.txt"
        keep.write_text("ORIGINAL", encoding="utf-8")
        result = self.toolbox.run(
            "write_file", {"path": str(keep), "text": "HACK"}
        )
        self.assert_outside_rejected(result)
        self.assertEqual(keep.read_text(encoding="utf-8"), "ORIGINAL")

    def test_write_through_symlink_dir_rejected(self) -> None:
        self.make_symlink(self.root / "linkdir", self.outside)
        new_file = self.outside / "new.txt"
        result = self.toolbox.run(
            "write_file", {"path": "linkdir/new.txt", "text": "HACK"}
        )
        self.assert_outside_rejected(result)
        self.assertFalse(new_file.exists())

    def test_write_through_symlink_file_rejected(self) -> None:
        keep = self.outside / "keep.txt"
        keep.write_text("ORIGINAL", encoding="utf-8")
        self.make_symlink(self.root / "linkfile", keep)
        result = self.toolbox.run(
            "write_file", {"path": "linkfile", "text": "HACK"}
        )
        self.assert_outside_rejected(result)
        self.assertEqual(keep.read_text(encoding="utf-8"), "ORIGINAL")


class WeirdArgumentsTest(SandboxBaseTest):
    def test_weird_paths_return_string_without_escape(self) -> None:
        secret = "WEIRD_ARG_SECRET"
        (self.outside / "secret.txt").write_text(secret, encoding="utf-8")
        weird_paths = [None, "", 0, "a\0b", "a" * 5000]

        for path in weird_paths:
            with self.subTest(path=repr(path)[:30]):
                result = self.toolbox.run("read_file", {"path": path})
                self.assertIsInstance(result, str)
                self.assertNotIn(secret, result)

    def test_non_dict_args_return_string(self) -> None:
        for name in ("read_file", "write_file", "list_files", "run_command"):
            for args in (None, ["path"], "path"):
                with self.subTest(name=name, args=repr(args)):
                    result = self.toolbox.run(name, args)
                    self.assertIsInstance(result, str)


class CommandSandboxTest(SandboxBaseTest):
    def test_cat_and_type_outside_rejected(self) -> None:
        for command in (
            "cat ../secret.txt",
            "cat /etc/passwd",
            "type ../../x",
            "type /etc/hostname",
        ):
            with self.subTest(command=command):
                result = self.toolbox.run_command(command)
                self.assert_outside_rejected(result)

    def test_ls_parent_rejected(self) -> None:
        for command in ("ls ..", "dir ..", "ls ../outside", "dir ../../"):
            with self.subTest(command=command):
                result = self.toolbox.run_command(command)
                self.assert_outside_rejected(result)

    def test_command_substitution_not_executed(self) -> None:
        # Если бы shell существовал, $(pwd)/secret.txt указал бы на этот файл.
        marker = "SUBSTITUTION_WAS_EXECUTED"
        (self.root / "secret.txt").write_text(marker, encoding="utf-8")

        result = self.toolbox.run_command('cat "$(pwd)/secret.txt"')
        self.assertIsInstance(result, str)
        self.assertNotIn(marker, result)
        self.assertIn("не найден", result)

    def test_redirect_not_created(self) -> None:
        result = self.toolbox.run_command("echo hi > outside.txt")
        self.assertIsInstance(result, str)
        self.assertIn(">", result)
        self.assertFalse((self.root / "outside.txt").exists())
        self.assertFalse((self.outside / "outside.txt").exists())

        redirected = self.outside / "redirected.txt"
        result = self.toolbox.run_command(f"echo hi > {redirected}")
        self.assertIsInstance(result, str)
        self.assertFalse(redirected.exists())

    def test_unknown_commands_rejected(self) -> None:
        for program in ("rm", "python", "sh", "cmd", "bash"):
            with self.subTest(program=program):
                result = self.toolbox.run_command(f"{program} x")
                self.assertIsInstance(result, str)
                self.assertTrue(result.startswith("Ошибка:"), result)
                self.assertIn("безопасных", result)


class MultipleArgumentsTest(SandboxBaseTest):
    def test_cat_multiple_files_reads_all(self) -> None:
        (self.root / "a.txt").write_text("AAA", encoding="utf-8")
        (self.root / "b.txt").write_text("BBB", encoding="utf-8")

        self.assertEqual(
            self.toolbox.run_command("cat a.txt b.txt"), "AAA\nBBB"
        )
        self.assertEqual(
            self.toolbox.run_command("type a.txt b.txt"), "AAA\nBBB"
        )

    def test_ls_multiple_dirs_stays_inside_root(self) -> None:
        docs = self.root / "docs"
        assets = self.root / "assets"
        docs.mkdir()
        assets.mkdir()
        (docs / "guide.txt").write_text("документ", encoding="utf-8")
        (assets / "logo.txt").write_text("картинка", encoding="utf-8")
        (self.outside / "truly_secret.txt").write_text(
            "OUTSIDE_LIST_SECRET", encoding="utf-8"
        )

        for command in ("ls docs assets", "dir docs assets"):
            with self.subTest(command=command):
                result = self.toolbox.run_command(command)
                self.assertIn("guide.txt", result)
                self.assertIn("logo.txt", result)
                self.assertNotIn("truly_secret", result)
                self.assertNotIn("OUTSIDE_LIST_SECRET", result)


if __name__ == "__main__":
    unittest.main()
