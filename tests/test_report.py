"""Тесты локальной статистики класса (teddy.report)."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import start
from teddy.report import (
    ProgressError,
    build_report,
    find_progress_files,
    read_progress,
    render_text,
)
from teddy.state import SCHEMA_VERSION


def make_payload(
    level: int = 0,
    badges: list[str] | None = None,
    *,
    schema: int = 2,
    persona_name: str = "ТайноеИмя",
    pet_name: str = "ТайныйПитомец",
    fmt: str = "teddy-progress",
) -> dict:
    return {
        "format": fmt,
        "schema_version": schema,
        "state": {"level": level, "badges": list(badges or [])},
        "pet": {"kind": "bear", "name": pet_name},
        "persona": {"name": persona_name},
    }


class ReadProgressTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _write(self, payload, name: str = "progress.json") -> Path:
        path = self.root / name
        if isinstance(payload, str):
            path.write_text(payload, encoding="utf-8")
        else:
            path.write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )
        return path

    def test_reads_schema_2_and_returns_only_safe_fields(self) -> None:
        path = self._write(make_payload(4, ["Искра", "Помощник"]))

        data = read_progress(path)

        self.assertEqual(data["level"], 4)
        self.assertEqual(data["badges"], ["Искра", "Помощник"])
        self.assertEqual(data["pet_kind"], "bear")
        self.assertEqual(set(data), {"level", "badges", "pet_kind"})

    def test_reads_legacy_schema_1(self) -> None:
        path = self._write(make_payload(3, schema=1))

        data = read_progress(path)

        self.assertEqual(data["level"], 3)
        self.assertEqual(data["badges"], [])

    def test_broken_json_reports_file(self) -> None:
        path = self._write("{ не json")

        with self.assertRaises(ProgressError) as ctx:
            read_progress(path)
        self.assertIn(str(path), str(ctx.exception))
        self.assertIn("JSON", str(ctx.exception))

    def test_wrong_format_is_rejected(self) -> None:
        path = self._write(make_payload(fmt="other"))

        with self.assertRaises(ProgressError):
            read_progress(path)

    def test_state_not_dict_is_rejected(self) -> None:
        payload = make_payload()
        payload["state"] = ["нет"]
        path = self._write(payload)

        with self.assertRaises(ProgressError):
            read_progress(path)

    def test_future_schema_is_rejected_with_russian_error(self) -> None:
        path = self._write(make_payload(schema=SCHEMA_VERSION + 1))

        with self.assertRaises(ProgressError) as ctx:
            read_progress(path)
        message = str(ctx.exception)
        self.assertIn("формат новее", message)
        self.assertIn(str(path), message)

    def test_non_dict_payload_is_rejected(self) -> None:
        path = self._write([1, 2, 3])

        with self.assertRaises(ProgressError):
            read_progress(path)


class FindProgressFilesTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _make(self, relative: str, level: int = 0) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(make_payload(level), ensure_ascii=False), encoding="utf-8"
        )
        return path

    def test_recursive_search_dedup_and_ignore_state_json(self) -> None:
        first = self._make("class/Аня/progress.json", 2)
        second = self._make("class/Боря/progress.json", 4)
        self._make("class/state.json", 9)

        files = find_progress_files([self.root])
        self.assertEqual(len(files), 2)
        self.assertIn(first.resolve(), {item.resolve() for item in files})
        self.assertIn(second.resolve(), {item.resolve() for item in files})

        deduped = find_progress_files(
            [self.root, first, first, first.parent]
        )
        self.assertEqual(len(deduped), 2)

    def test_file_path_is_accepted_as_is(self) -> None:
        path = self._make("Аня/progress.json", 1)

        files = find_progress_files([path])

        self.assertEqual(files, [path])

    def test_missing_path_gives_empty_list(self) -> None:
        self.assertEqual(find_progress_files([self.root / "нет"]), [])


class BuildReportTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _make(self, relative: str, level: int, badges: list[str] | None = None) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                make_payload(level, badges, persona_name="Секрет"),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return path

    def test_levels_stages_badges_sorting_and_stuck(self) -> None:
        self._make("class/Аня/progress.json", 4, ["Помощник"])
        self._make("class/Боря/progress.json", 2, ["Дневник"])
        self._make("class/Вера/progress.json", 2)

        report = build_report(
            find_progress_files([self.root]), base=self.root / "class"
        )

        labels = [student["label"] for student in report["students"]]
        self.assertEqual(labels, ["Боря", "Вера", "Аня"])
        self.assertEqual(report["total"], 3)
        self.assertEqual(report["levels"], {"2": 2, "4": 1})
        self.assertEqual(report["stages"], {"детёныш": 2, "подросток": 1})
        self.assertEqual(report["stuck"], ["Боря", "Вера"])

        anya = report["students"][2]
        self.assertEqual(anya["stage"], "подросток")
        self.assertEqual(anya["badges"], ["Помощник"])
        self.assertNotIn("check", anya["next_step"])
        self.assertIn("helper.py", anya["next_step"])

    def test_label_is_relative_path_without_progress_json(self) -> None:
        self._make("школа/класс/Аня/progress.json", 1)

        report = build_report(
            find_progress_files([self.root / "школа"]),
            base=self.root / "школа",
        )

        self.assertEqual(report["students"][0]["label"], "класс/Аня")

    def test_high_level_has_completion_hint(self) -> None:
        self._make("class/Аня/progress.json", 13)

        report = build_report(find_progress_files([self.root]), base=self.root)

        self.assertEqual(report["students"][0]["next_step"], "все уровни пройдены")


class PrivacyTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_render_and_json_do_not_leak_persona_or_pet_names(self) -> None:
        path = self.root / "class" / "Аня" / "progress.json"
        path.parent.mkdir(parents=True)
        path.write_text(
            json.dumps(
                make_payload(
                    4,
                    ["Помощник"],
                    persona_name="Иван-Секрет",
                    pet_name="Барсик-Секрет",
                ),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        report = build_report([path], base=self.root / "class")
        rendered = render_text(report)
        packed = json.dumps(report, ensure_ascii=False)

        for secret in ("Иван-Секрет", "Барсик-Секрет"):
            self.assertNotIn(secret, rendered)
            self.assertNotIn(secret, packed)

    def test_cmd_report_json_file_has_no_names(self) -> None:
        path = self.root / "class" / "Аня" / "progress.json"
        path.parent.mkdir(parents=True)
        path.write_text(
            json.dumps(
                make_payload(
                    5,
                    ["Ум"],
                    persona_name="Иван-Секрет",
                    pet_name="Барсик-Секрет",
                ),
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = start.cmd_report(self.root, None, None, True)

        self.assertEqual(code, 0)
        target = self.root / "teddy_home" / "class-report.json"
        content = target.read_text(encoding="utf-8")
        self.assertNotIn("Иван-Секрет", content)
        self.assertNotIn("Барсик-Секрет", content)


class CmdReportTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        for name, level in (("Аня", 2), ("Боря", 4)):
            path = self.root / "class" / name / "progress.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(
                    make_payload(level, persona_name="Иван-Секрет"),
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

    def _run(self, source=None, out=None, as_json=False) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = start.cmd_report(self.root, source, out, as_json)
        return code, buffer.getvalue()

    def test_default_text_report_is_created(self) -> None:
        code, output = self._run()

        self.assertEqual(code, 0)
        target = self.root / "teddy_home" / "class-report.txt"
        self.assertTrue(target.exists())
        text = target.read_text(encoding="utf-8")
        self.assertIn("Учеников: 2", text)
        self.assertIn("Уровни:", text)
        self.assertIn("Отстают: class/Аня", text)
        self.assertIn("Учеников: 2", output)
        self.assertNotIn("Иван-Секрет", text)

    def test_json_report_is_valid(self) -> None:
        code, output = self._run(as_json=True)

        self.assertEqual(code, 0)
        target = self.root / "teddy_home" / "class-report.json"
        payload = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(payload["format"], "teddy-class-report")
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(payload["total"], 2)
        self.assertIn("Отчёт:", output)

    def test_out_outside_root_is_rejected(self) -> None:
        outside = self.root.parent / "teddy_report_outside.txt"
        if outside.exists():
            outside.unlink()

        code, _ = self._run(out="../teddy_report_outside.txt")

        self.assertEqual(code, 1)
        self.assertFalse(outside.exists())

    def test_custom_out_inside_root(self) -> None:
        code, _ = self._run(out="отчёты/класс.txt")

        self.assertEqual(code, 0)
        self.assertTrue((self.root / "отчёты" / "класс.txt").exists())

    def test_empty_folder_returns_hint(self) -> None:
        empty = self.root / "пусто"
        empty.mkdir()

        code, output = self._run(source=str(empty))

        self.assertEqual(code, 1)
        self.assertIn("python start.py export", output)

    def test_broken_file_is_reported_and_no_report_written(self) -> None:
        broken = self.root / "class" / "Сломанный" / "progress.json"
        broken.parent.mkdir(parents=True)
        broken.write_text("{ битый", encoding="utf-8")

        code, output = self._run()

        self.assertEqual(code, 1)
        self.assertIn("Ошибка:", output)
        self.assertIn("progress.json", output)
        self.assertFalse((self.root / "teddy_home" / "class-report.txt").exists())


if __name__ == "__main__":
    unittest.main()
