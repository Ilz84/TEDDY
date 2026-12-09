"""Регрессии CLI `python start.py doctor` и `doctor --fix` (stdlib, без сети).

Тесты запускают настоящий ``start.py`` в изолированной временной копии
проекта: без ``.git``, ``config.json``, ``state.json``, ``memory.json`` и
``teddy_home``. Так проверяется именно поведение CLI, а не внутренностей
``teddy.doctor`` (для них есть ``tests/test_doctor.py``).
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from teddy.config import DEFAULT_CONFIG

ROOT = Path(__file__).resolve().parent.parent
FORBIDDEN = (
    ".git",
    "config.json",
    "state.json",
    "memory.json",
    "teddy_home",
)
TIMEOUT = 30


class DoctorCliTest(unittest.TestCase):
    def _copy_project(self) -> Path:
        """Копия проекта без состояния, чтобы первый запуск был «чистым»."""
        temp = tempfile.TemporaryDirectory(prefix="teddy_doctor_cli_")
        self.addCleanup(temp.cleanup)
        project = Path(temp.name) / "project"

        # .git/_site/кэш не нужны, а пользовательские файлы должны
        # отсутствовать: doctor проверяет их отсутствие как «первый запуск».
        shutil.copytree(
            ROOT,
            project,
            ignore=shutil.ignore_patterns(
                ".git",
                "__pycache__",
                "*.pyc",
                "_site",
                "config.json",
                "state.json",
                "memory.json",
                "teddy_home",
            ),
        )
        return project

    def _env(self) -> dict[str, str]:
        env = os.environ.copy()
        # Не даём окружению разработчика влиять на язык/цвет/кодировку.
        for key in (
            "TEDDY_LANG",
            "TEDDY_COLOR",
            "TEDDY_ASCII",
            "TEDDY_FALLBACK",
            "TEDDY_ASSETS_DIR",
            "NO_COLOR",
            "PYTHONPATH",
        ):
            env.pop(key, None)
        env.update(
            {
                "PYTHONIOENCODING": "utf-8",
                "PYTHONUTF8": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "TEDDY_LANG": "ru",
                "TEDDY_COLOR": "mono",
            }
        )
        return env

    def _run(self, project: Path, *args: str) -> subprocess.CompletedProcess:
        command = [sys.executable, str(project / "start.py"), *args]
        try:
            return subprocess.run(
                command,
                cwd=str(project),
                env=self._env(),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT,
                check=False,
            )
        except subprocess.TimeoutExpired:
            self.fail(f"doctor не уложился в {TIMEOUT} c: {' '.join(command)}")

    def _output(self, proc: subprocess.CompletedProcess) -> str:
        return (proc.stdout or "") + (proc.stderr or "")

    def _assert_clean(self, project: Path) -> None:
        for name in FORBIDDEN:
            self.assertFalse(
                (project / name).exists(),
                f"в копии не должно быть {name} до запуска",
            )

    def _assert_json_files(self, project: Path) -> None:
        for name in ("config.json", "state.json", "memory.json"):
            path = project / name
            with self.subTest(file=name):
                self.assertTrue(path.is_file(), f"{name} не создан")
                self.assertGreater(path.stat().st_size, 0, f"{name} пуст")
                self.assertIsInstance(
                    json.loads(path.read_text(encoding="utf-8")), dict
                )

    def test_doctor_on_clean_copy_exits_zero_in_russian(self) -> None:
        project = self._copy_project()
        self._assert_clean(project)

        proc = self._run(project, "doctor")
        output = self._output(proc)

        self.assertEqual(proc.returncode, 0, msg=output[-2000:])
        self.assertIn("Диагностика TEDDY", proc.stdout)
        self.assertNotIn("Traceback", output)
        # Первый запуск создаёт файлы прогресса, но не ломает проверку.
        self._assert_json_files(project)

    def test_doctor_fix_creates_missing_files(self) -> None:
        project = self._copy_project()
        self._assert_clean(project)

        proc = self._run(project, "doctor", "--fix")
        output = self._output(proc)

        self.assertEqual(proc.returncode, 0, msg=output[-2000:])
        self.assertNotIn("Traceback", output)
        self._assert_json_files(project)
        self.assertFalse((project / "config.json.bak").exists())
        self.assertFalse((project / "state.json.bak").exists())
        self.assertFalse((project / "memory.json.bak").exists())

    def test_doctor_fix_keeps_display_and_lang(self) -> None:
        project = self._copy_project()
        self._assert_clean(project)

        config = copy.deepcopy(DEFAULT_CONFIG)
        config["lang"] = "ru"
        config["display"] = {"color": "mono", "animation": "off", "glyphs": "ascii"}
        config["persona"]["name"] = "Аня"
        (project / "config.json").write_text(
            json.dumps(config, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        proc = self._run(project, "doctor", "--fix")
        output = self._output(proc)

        self.assertEqual(proc.returncode, 0, msg=output[-2000:])
        self.assertNotIn("Traceback", output)

        saved = json.loads(
            (project / "config.json").read_text(encoding="utf-8")
        )
        self.assertEqual(saved.get("display"), config["display"])
        self.assertEqual(saved.get("lang"), "ru")
        self.assertEqual(saved.get("persona", {}).get("name"), "Аня")
        self.assertFalse((project / "config.json.bak").exists())
        # Остальные недостающие файлы всё равно появляются.
        for name in ("state.json", "memory.json"):
            self.assertTrue((project / name).is_file(), f"{name} не создан")


if __name__ == "__main__":
    unittest.main()
