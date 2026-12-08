"""Регрессионные тесты `doctor --fix` (только stdlib, без сети)."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from teddy.doctor import _apply_fixes


class ApplyFixesTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _run(self) -> int:
        # Печать doctor'а в тестах не нужна — гасим её.
        with contextlib.redirect_stdout(io.StringIO()):
            return _apply_fixes(self.root)

    def test_failed_backup_leaves_file_untouched(self) -> None:
        config = self.root / "config.json"
        state = self.root / "state.json"
        config.write_text("{", encoding="utf-8")
        state.write_text("{", encoding="utf-8")

        # Первый бэкап (config) падает, второй (state) проходит.
        real_replace = Path.replace
        calls = {"n": 0}

        def fake_replace(self_path: Path, target: Path) -> Path:
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError("boom")
            return real_replace(self_path, target)

        with mock.patch.object(Path, "replace", fake_replace):
            fixed = self._run()

        self.assertEqual(fixed, 1)

        # config не тронут: исходное содержимое, никакого .bak.
        self.assertEqual(config.read_text(encoding="utf-8"), "{")
        self.assertFalse((self.root / "config.json.bak").exists())

        # state уехал в .bak и пересоздан валидным словарём.
        self.assertEqual(
            (self.root / "state.json.bak").read_text(encoding="utf-8"), "{"
        )
        self.assertIsInstance(
            json.loads(state.read_text(encoding="utf-8")), dict
        )

    def test_successful_backups_are_counted_and_created(self) -> None:
        config = self.root / "config.json"
        state = self.root / "state.json"
        config.write_text("{", encoding="utf-8")
        state.write_text("{", encoding="utf-8")

        fixed = self._run()

        self.assertEqual(fixed, 2)
        for name in ("config", "state"):
            self.assertTrue((self.root / f"{name}.json.bak").exists())
            self.assertIsInstance(
                json.loads(
                    (self.root / f"{name}.json").read_text(encoding="utf-8")
                ),
                dict,
            )


if __name__ == "__main__":
    unittest.main()
