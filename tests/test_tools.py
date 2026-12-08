"""Юнит-тесты инструментов и песочницы (только stdlib, без сети)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from teddy.tools import Toolbox


class SandboxTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.toolbox = Toolbox(self.root)

    def test_reads_inside_root(self) -> None:
        target = self.root / "note.txt"
        target.write_text("привет, Тедди", encoding="utf-8")
        self.assertEqual(
            self.toolbox.run("read_file", {"path": "note.txt"}),
            "привет, Тедди",
        )

    def test_parent_traversal_is_rejected(self) -> None:
        result = self.toolbox.run("read_file", {"path": "../secret.txt"})
        self.assertTrue(result.startswith("Ошибка:"))
        self.assertIn("пределы", result)

    def test_absolute_path_outside_root_is_rejected(self) -> None:
        outside = self.root.parent / "secret.txt"
        result = self.toolbox.run("read_file", {"path": str(outside)})
        self.assertTrue(result.startswith("Ошибка:"))
        self.assertIn("пределы", result)


class CommandAliasesTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.toolbox = Toolbox(self.root)
        (self.root / "a.txt").write_text("содержимое", encoding="utf-8")

    def test_echo(self) -> None:
        self.assertEqual(self.toolbox.run_command("echo привет мир"), "привет мир")

    def test_pwd(self) -> None:
        self.assertEqual(
            self.toolbox.run_command("pwd"), str(self.root.resolve())
        )

    def test_ls_and_dir(self) -> None:
        for command in ("ls", "dir"):
            with self.subTest(command=command):
                self.assertEqual(self.toolbox.run_command(command), "a.txt")

    def test_cat_and_type(self) -> None:
        for command in ("cat", "type"):
            with self.subTest(command=command):
                self.assertEqual(
                    self.toolbox.run_command(f"{command} a.txt"), "содержимое"
                )

    def test_ls_and_dir_with_multiple_folders(self) -> None:
        docs = self.root / "docs"
        assets = self.root / "assets"
        docs.mkdir()
        assets.mkdir()
        (docs / "guide.txt").write_text("документ", encoding="utf-8")
        (assets / "logo.txt").write_text("картинка", encoding="utf-8")

        for command in ("ls", "dir"):
            with self.subTest(command=command):
                result = self.toolbox.run_command(f"{command} docs assets")
                self.assertIn("guide.txt", result)
                self.assertIn("logo.txt", result)
                self.assertIn("docs:", result)
                self.assertIn("assets:", result)

    def test_ls_and_dir_flags_show_hint(self) -> None:
        for command in ("ls -la", "dir -a", "ls -l"):
            with self.subTest(command=command):
                result = self.toolbox.run_command(command)
                self.assertIn("без флагов", result)
                self.assertFalse(result.startswith("Ошибка:"))

    def test_cat_and_type_flags_show_hint(self) -> None:
        for command in ("cat -n a.txt", "type -n a.txt"):
            with self.subTest(command=command):
                result = self.toolbox.run_command(command)
                self.assertIn("без флагов", result)
                self.assertFalse(result.startswith("Ошибка:"))

    def test_path_with_spaces_and_cyrillic(self) -> None:
        folder = self.root / "папка с пробелами"
        folder.mkdir()
        target = folder / "файл.txt"
        target.write_text("кириллица", encoding="utf-8")

        rel = "папка с пробелами/файл.txt"
        self.assertEqual(
            self.toolbox.run("read_file", {"path": rel}), "кириллица"
        )
        self.assertEqual(self.toolbox.run_command(f'cat "{rel}"'), "кириллица")
        self.assertIn("файл.txt", self.toolbox.list_files("папка с пробелами"))


if __name__ == "__main__":
    unittest.main()
