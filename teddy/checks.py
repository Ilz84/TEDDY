"""Проверки уровней TEDDY."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from . import i18n
from .state import State


def _has_text_file(path: Path) -> bool:
    """Есть ли файл и есть ли в нём хоть какой-то текст."""
    try:
        if not path.is_file():
            return False
        return bool(path.read_text(encoding="utf-8", errors="replace").strip())
    except OSError:
        return False


def _read_code(path: Path) -> str:
    """Прочитать код программы ребёнка. При ошибке — пустая строка."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _run_python(script: Path, stdin_text: str, root: Path, timeout: float = 5.0) -> tuple[bool, str]:
    """Запустить программу ребёнка и вернуть (успех, вывод).

    Запуск ограничен по времени и не выходит за папку проекта.
    """
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    try:
        proc = subprocess.run(
            [sys.executable, str(script)],
            input=stdin_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=str(root),
            env=env,
        )
    except subprocess.TimeoutExpired:
        return False, i18n.tr("checks.run.timeout")
    except OSError as exc:
        return False, i18n.tr("checks.run.start_error", error=str(exc))

    output = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        return False, output.strip() or i18n.tr(
            "checks.run.exit_code", code=proc.returncode
        )
    return True, output


def run_check(level: int, root: Path, state: State) -> tuple[bool, str]:
    """Проверить текущий уровень. Вернуть (получилось ли, сообщение)."""
    root = Path(root)

    if level == 0:
        if state.get("talked") is True:
            return True, i18n.tr("checks.level0.ok")
        return False, i18n.tr("checks.level0.fail")

    if level == 1:
        address = root / "teddy_home" / "address.txt"
        if _has_text_file(address):
            return True, i18n.tr("checks.level1.ok")
        return False, i18n.tr("checks.level1.fail")

    if level == 2:
        diary = root / "teddy_home" / "diary.txt"
        if _has_text_file(diary):
            return True, i18n.tr("checks.level2.ok")
        return False, i18n.tr("checks.level2.fail")

    if level == 3:
        hello = root / "teddy_home" / "hello.py"
        if not hello.is_file():
            return False, i18n.tr("checks.level3.no_file")
        code = _read_code(hello)
        if "print(" not in code or "input(" not in code:
            return False, i18n.tr("checks.level3.no_io")
        ok, output = _run_python(hello, "Тест\nТест\nТест\n", root)
        if not ok:
            return False, i18n.tr("checks.program.run_failed", output=output)
        if not output.strip():
            return False, i18n.tr("checks.level3.no_output")
        return True, i18n.tr("checks.level3.ok")

    if level == 4:
        helper = root / "teddy_home" / "helper.py"
        if not helper.is_file():
            return False, i18n.tr("checks.level4.no_file")
        code = _read_code(helper)
        has_loop = "for " in code or "while " in code
        if "def " not in code or "input(" not in code or not has_loop:
            return False, i18n.tr("checks.level4.no_parts")
        ok, output = _run_python(helper, "3\n", root)
        if not ok:
            return False, i18n.tr("checks.program.run_failed", output=output)
        if "1" not in output or "Поехали" not in output:
            return False, i18n.tr("checks.level4.countdown")
        return True, i18n.tr("checks.level4.ok")

    if level == 5:
        if state.get("brain_tested") is True:
            return True, i18n.tr("checks.level5.ok")
        return False, i18n.tr("checks.level5.fail")

    if level == 6:
        if state.get("used_tool") is True:
            return True, i18n.tr("checks.level6.ok")
        return False, i18n.tr("checks.level6.fail")

    if level == 7:
        if state.get("multi_step") is True:
            return True, i18n.tr("checks.level7.ok")
        return False, i18n.tr("checks.level7.fail")

    if level == 8:
        if state.get("persona_set") is True:
            return True, i18n.tr("checks.level8.ok")
        return False, i18n.tr("checks.level8.fail")

    if level == 9:
        passport = root / "teddy_home" / "passport.txt"
        if state.get("packaged") is True and _has_text_file(passport):
            return True, i18n.tr("checks.level9.ok")
        return False, i18n.tr("checks.level9.fail")

    if level == 10:
        if state.get("remembers") is True:
            return True, i18n.tr("checks.level10.ok")
        return False, i18n.tr("checks.level10.fail")

    if level == 11:
        if state.get("searched") is True:
            return True, i18n.tr("checks.level11.ok")
        return False, i18n.tr("checks.level11.fail")

    if level == 12:
        if state.get("multi_tool") is True:
            return True, i18n.tr("checks.level12.ok")
        return False, i18n.tr("checks.level12.fail")

    return False, i18n.tr("checks.all_done")
