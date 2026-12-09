"""Проверки уровней TEDDY."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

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
        return False, "программа работала слишком долго и была остановлена"
    except OSError as exc:
        return False, f"не удалось запустить программу: {exc}"

    output = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        return False, output.strip() or f"код выхода {proc.returncode}"
    return True, output


def run_check(level: int, root: Path, state: State) -> tuple[bool, str]:
    """Проверить текущий уровень. Вернуть (получилось ли, сообщение)."""
    root = Path(root)

    if level == 0:
        if state.get("talked") is True:
            return True, "Уровень 0 пройден! Тедди проснулся."
        return (
            False,
            "Пока не готово: сначала поговори с Тедди в чате. "
            "Запусти python start.py и напиши ему пару слов.",
        )

    if level == 1:
        address = root / "teddy_home" / "address.txt"
        if _has_text_file(address):
            return True, "Уровень 1 пройден! У Тедди появился дом."
        return (
            False,
            "Пока не готово: создай папку teddy_home и файл address.txt "
            "с адресом дома Тедди. Файл не должен быть пустым.",
        )

    if level == 2:
        diary = root / "teddy_home" / "diary.txt"
        if _has_text_file(diary):
            return True, "Уровень 2 пройден! Тедди ведёт дневник."
        return (
            False,
            "Пока не готово: создай файл teddy_home/diary.txt "
            "и запиши в него первую запись дневника Тедди.",
        )

    if level == 3:
        hello = root / "teddy_home" / "hello.py"
        if not hello.is_file():
            return (
                False,
                "Пока не готово: создай файл teddy_home/hello.py "
                "с первой программой Тедди.",
            )
        code = _read_code(hello)
        if "print(" not in code or "input(" not in code:
            return (
                False,
                "Пока не готово: в hello.py нужны и input(...), и print(...). "
                "Пусть Тедди спросит имя и поздоровается.",
            )
        ok, output = _run_python(hello, "Тест\nТест\nТест\n", root)
        if not ok:
            return False, "Программа не запустилась. Проверь ошибку: " + output
        if not output.strip():
            return False, "Программа ничего не вывела. Добавь print(...)."
        return True, "Уровень 3 пройден! Тедди ожил и умеет говорить."

    if level == 4:
        helper = root / "teddy_home" / "helper.py"
        if not helper.is_file():
            return (
                False,
                "Пока не готово: создай файл teddy_home/helper.py "
                "с обратным отсчётом.",
            )
        code = _read_code(helper)
        has_loop = "for " in code or "while " in code
        if "def " not in code or "input(" not in code or not has_loop:
            return (
                False,
                "Пока не готово: в helper.py нужны функция def, input(...) "
                "и цикл for или while.",
            )
        ok, output = _run_python(helper, "3\n", root)
        if not ok:
            return False, "Программа не запустилась. Проверь ошибку: " + output
        if "1" not in output or "Поехали" not in output:
            return (
                False,
                "Пока не готово: при вводе 3 программа должна отсчитать до 1 "
                "и напечатать «Поехали!».",
            )
        return True, "Уровень 4 пройден! Тедди стал настоящим помощником."

    if level == 5:
        if state.get("brain_tested") is True:
            return True, "Уровень 5 пройден! У Тедди появился настоящий мозг."
        return (
            False,
            "Пока не готово: подключи мозг командой «python start.py brain», "
            "затем проверь снова.",
        )

    if level == 6:
        if state.get("used_tool") is True:
            return True, "Уровень 6 пройден! Тедди научился пользоваться инструментами."
        return (
            False,
            "Пока не готово: попроси Тедди посчитать, например: посчитай 2+2. "
            "Затем проверь снова.",
        )

    if level == 7:
        if state.get("multi_step") is True:
            return True, "Уровень 7 пройден! Тедди думает и действует в несколько шагов."
        return (
            False,
            "Пока не готово: попроси Тедди решить задачу в два шага, "
            "например: посчитай 2+2 и 3+3.",
        )

    if level == 8:
        if state.get("persona_set") is True:
            return True, "Уровень 8 пройден! У Тедди появился характер."
        return (
            False,
            "Пока не готово: настрой имя и характер Тедди командой "
            "«python start.py character», затем проверь снова.",
        )

    if level == 9:
        passport = root / "teddy_home" / "passport.txt"
        if state.get("packaged") is True and _has_text_file(passport):
            return True, "Уровень 9 пройден! У Тедди есть свой дом и паспорт."
        return (
            False,
            "Пока не готово: создай паспорт питомца командой "
            "«python start.py passport», затем проверь снова.",
        )

    if level == 10:
        if state.get("remembers") is True:
            return True, "Уровень 10 пройден! Тедди помнит, что ты рассказал."
        return (
            False,
            "Пока не готово: расскажи Тедди о себе и попроси запомнить, "
            "например: «запомни, что меня зовут …». Затем проверь снова.",
        )

    if level == 11:
        if state.get("searched") is True:
            return True, "Уровень 11 пройден! Тедди умеет искать в своих файлах."
        return (
            False,
            "Пока не готово: попроси Тедди что-нибудь найти, "
            "например: «найди космос». Затем проверь снова.",
        )

    if level == 12:
        if state.get("multi_tool") is True:
            return True, "Уровень 12 пройден! Тедди пользуется несколькими инструментами сразу."
        return (
            False,
            "Пока не готово: дай Тедди задачу с двумя инструментами, например: "
            "«посчитай 2+2 и запиши в файл». Затем проверь снова.",
        )

    return False, "Все уровни закваски пройдены! Учи Тедди новому и расти дальше."
