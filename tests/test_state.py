"""Тесты версии схемы state.json, миграции, сброса и экспорта."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import start
from teddy.config import DEFAULT_CONFIG
from teddy.state import DEFAULT_STATE, SCHEMA_VERSION, State


class StateSchemaTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _write_state(self, data: dict) -> Path:
        path = self.root / "state.json"
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return path

    def _read_state(self) -> dict:
        return json.loads((self.root / "state.json").read_text(encoding="utf-8"))

    def test_legacy_state_needs_migration_and_keeps_progress(self) -> None:
        self._write_state(
            {"level": 3, "badges": ["Дом", "Дневник"], "talked": True}
        )

        state = State(self.root / "state.json")
        self.assertTrue(state.load_ok)
        self.assertEqual(state.loaded_version, 1)
        self.assertTrue(state.needs_migration)

        old, new = state.migrate()
        self.assertEqual((old, new), (1, SCHEMA_VERSION))

        saved = self._read_state()
        self.assertEqual(saved["schema_version"], SCHEMA_VERSION)
        self.assertEqual(saved["level"], 3)
        self.assertEqual(saved["badges"], ["Дом", "Дневник"])

        backup = self.root / "state.json.bak"
        self.assertTrue(backup.exists())
        self.assertNotIn("schema_version", json.loads(backup.read_text(encoding="utf-8")))

    def test_current_state_does_not_need_migration_or_backup(self) -> None:
        self._write_state(
            {"schema_version": SCHEMA_VERSION, "level": 2, "badges": []}
        )

        state = State(self.root / "state.json")
        self.assertTrue(state.load_ok)
        self.assertEqual(state.loaded_version, SCHEMA_VERSION)
        self.assertFalse(state.needs_migration)

        self.assertEqual(state.migrate(), (SCHEMA_VERSION, SCHEMA_VERSION))
        self.assertFalse((self.root / "state.json.bak").exists())

    def test_unknown_keys_survive_load_and_migrate(self) -> None:
        self._write_state(
            {"level": 1, "future_field": {"x": 1}, "other": [1, 2, 3]}
        )

        state = State(self.root / "state.json")
        self.assertEqual(state.get("future_field"), {"x": 1})
        self.assertEqual(state.get("other"), [1, 2, 3])

        state.migrate()
        saved = self._read_state()
        self.assertEqual(saved["future_field"], {"x": 1})
        self.assertEqual(saved["other"], [1, 2, 3])

    def test_broken_json_is_not_overwritten(self) -> None:
        path = self.root / "state.json"
        path.write_text("{сломанный json", encoding="utf-8")

        state = State(path)
        self.assertFalse(state.load_ok)
        self.assertFalse(state.needs_migration)

        with self.assertRaises(ValueError):
            state.migrate()

        self.assertEqual(path.read_text(encoding="utf-8"), "{сломанный json")
        self.assertFalse((self.root / "state.json.bak").exists())

    def test_non_dict_json_is_not_overwritten(self) -> None:
        path = self.root / "state.json"
        path.write_text("[]", encoding="utf-8")

        state = State(path)
        self.assertFalse(state.load_ok)
        with self.assertRaises(ValueError):
            state.migrate()
        self.assertEqual(path.read_text(encoding="utf-8"), "[]")

    def test_reset_returns_defaults_and_saves(self) -> None:
        self._write_state(
            {
                "schema_version": SCHEMA_VERSION,
                "level": 5,
                "badges": ["Дом", "Дневник"],
                "talked": True,
            }
        )
        state = State(self.root / "state.json")

        state.reset()

        self.assertEqual(state.get("level"), 0)
        self.assertEqual(state.get("badges"), [])
        self.assertEqual(state.get("schema_version"), SCHEMA_VERSION)

        saved = self._read_state()
        self.assertEqual(saved["level"], 0)
        self.assertEqual(saved["badges"], [])
        self.assertEqual(saved["schema_version"], SCHEMA_VERSION)
        self.assertEqual(
            set(saved), set(DEFAULT_STATE), "reset не должен добавлять лишние ключи"
        )

    def test_missing_file_is_tolerated(self) -> None:
        state = State(self.root / "state.json")
        self.assertFalse(state.load_ok)
        self.assertFalse(state.needs_migration)
        self.assertEqual(state.get("schema_version"), SCHEMA_VERSION)
        # load() не должен создавать файл.
        self.assertFalse((self.root / "state.json").exists())


class ExportTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.state = State(self.root / "state.json")
        self.state.set("level", 4)
        self.state.save()

    def _export(self, out: str | None) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = start.cmd_export(self.root, DEFAULT_CONFIG, self.state, out)
        return code, buffer.getvalue()

    def test_export_default_path_has_expected_keys(self) -> None:
        code, _ = self._export(None)
        self.assertEqual(code, 0)

        progress = self.root / "teddy_home" / "progress.json"
        self.assertTrue(progress.exists())
        payload = json.loads(progress.read_text(encoding="utf-8"))
        for key in ("format", "schema_version", "state", "pet", "persona"):
            self.assertIn(key, payload)
        self.assertEqual(payload["format"], "teddy-progress")
        self.assertEqual(payload["schema_version"], SCHEMA_VERSION)
        self.assertEqual(payload["state"]["level"], 4)
        self.assertTrue((self.root / "teddy_home" / "passport.txt").exists())

    def test_export_rejects_path_outside_root(self) -> None:
        outside = self.root.parent / "teddy_outside_progress.json"
        if outside.exists():
            outside.unlink()

        code, _ = self._export("../teddy_outside_progress.json")

        self.assertEqual(code, 1)
        self.assertFalse(outside.exists())

    def test_export_accepts_custom_path_inside_root(self) -> None:
        code, _ = self._export("backup/progress.json")
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "backup" / "progress.json").exists())


class ResetCommandTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_reset_with_yes_backs_up_and_clears(self) -> None:
        path = self.root / "state.json"
        path.write_text(
            json.dumps(
                {"schema_version": SCHEMA_VERSION, "level": 7, "talked": True},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        state = State(path)

        with contextlib.redirect_stdout(io.StringIO()):
            code = start.cmd_reset(self.root, state, assume_yes=True)

        self.assertEqual(code, 0)
        self.assertTrue((self.root / "state.json.bak").exists())
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["level"], 0)
        self.assertEqual(saved["badges"], [])
        self.assertEqual(saved["schema_version"], SCHEMA_VERSION)


if __name__ == "__main__":
    unittest.main()
