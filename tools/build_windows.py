#!/usr/bin/env python3
"""Сборка портативной Windows-версии TEDDY (zip для «чистой» Windows).

Что делает:
    1. Скачивает embeddable Python 3.11.9 в кэш проекта (``.cache/build``).
    2. Распаковывает его в ``.dist/teddy/python`` и настраивает
       ``python311._pth``: embeddable-питон живёт в изолированном режиме,
       поэтому в путь приходится явно добавлять корень сборки (``..``) и
       включать ``site``.
    3. Собирает дерево ``.dist/teddy``: python/, start.py, teddy/, assets/,
       start.bat, README.txt.
    4. Пакует ``.dist/teddy-portable-win64.zip`` и пишет рядом ``.sha256``.
    5. Прогоняет смоук-тесты: selftest в собранном дереве, selftest и doctor
       в копии по пути с кириллицей.

Запуск:
    python tools/build_windows.py                (нужен любой Python 3.10+)
    python tools/build_windows.py --check        (только тесты)
    python tools/build_windows.py --no-smoke     (только сборка)
    Для разработчика: то же через uv run --python 3.11 python ...

Зависимости: только стандартная библиотека.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DIST_DIR = ROOT / ".dist"
APP_DIR = DIST_DIR / "teddy"
ZIP_PATH = DIST_DIR / "teddy-portable-win64.zip"
SHA_PATH = DIST_DIR / "teddy-portable-win64.zip.sha256"
CACHE_DIR = ROOT / ".cache" / "build"
CACHE_ZIP = CACHE_DIR / "python-3.11.9-embed-amd64.zip"

PYTHON_URL = "https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip"
PYTHON_VERSION = "3.11.9"

SELFTEST_TOTAL = 25
SELFTEST_TIMEOUT = 300

APP_TREE = ("start.py", "teddy", "assets")

START_BAT = r"""@echo off
chcp 65001 >nul
setlocal
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
"%~dp0python\python.exe" "%~dp0start.py" %*
set "CODE=%ERRORLEVEL%"
if not "%CODE%"=="0" (
    echo.
    echo Ой: Тедди споткнулся. Код ошибки: %CODE%
    echo Покажи это взрослому.
    pause
)
exit /b %CODE%
"""

README_TXT = r"""TEDDY — твой ИИ-питомец (портативная версия для Windows)

КАК ЗАПУСТИТЬ
1. Распакуй архив в папку. Лучше выбрать путь без пробелов,
   например: C:\TEDDY
2. Открой папку teddy и дважды щёлкни start.bat.
3. Если Windows спросит про защиту — см. ниже.
   Всё готово, когда появится надпись TEDDY и Тедди поздоровается.

ВНИМАНИЕ: SMARTSCREEN
Windows может показать синее окно «Windows защитила ваш компьютер».
Это нормально для новых программ из интернета. Нажми
«Подробнее» → «Выполнить в любом случае».

Если этого окна нет, а файл «не открывается», сделай так:
правый клик по скачанному zip → Свойства → внизу отметь
«Разблокировать» → ОК, и распакуй заново.

ЧТО ВНУТРИ
  python\   — свой Python, устанавливать ничего не нужно
  teddy\    — программа Тедди
  assets\   — картинки питомца
  start.py  — точка входа
  start.bat — запуск двойным кликом

БЕЗ ИНТЕРНЕТА
По умолчанию Тедди работает в демо-режиме: считает примеры и
поддерживает разговор без сети. Интернет для игры не нужен.

КАК ИГРАТЬ
Пиши Тедди сообщения в окошке. Чтобы выйти, напиши «выход» или «exit».
Подсказка по уровням: запусти start.bat и набери help.
Проверить, что всё в порядке: двойной клик по start.bat и команда doctor —
или запусти: start.bat doctor

ЧЕСТНО
Это учебный проект. Тедди не заменяет учителя и не выходит в интернет
без твоего разрешения (облачный мозг выключается в настройках).
"""


class BuildError(RuntimeError):
    """Ошибка сборки с понятным русским текстом."""


def log(message: str) -> None:
    print("== " + message, flush=True)


def remove_tree(path: Path, attempts: int = 6) -> None:
    """Удалить папку, переживая блокировки Windows (антивирус, индексатор).

    На Windows файл может исчезнуть прямо во время обхода, а папку может
    держать сканер — поэтому повторяем и не считаем «файла уже нет» ошибкой.
    """
    if not path.exists():
        return
    for attempt in range(attempts):
        try:
            shutil.rmtree(path)
            return
        except FileNotFoundError:
            if not path.exists():
                return
        except OSError as exc:
            if attempt == attempts - 1:
                raise BuildError(
                    f"Не получилось очистить {path}: {exc}\n"
                    "Закрой окна Тедди, отключи предпросмотр папки и попробуй снова."
                ) from exc
        time.sleep(0.4 * (attempt + 1))
    if path.exists():
        raise BuildError(f"Папка {path} не удаляется — возможно, её держит другая программа.")


# --- Скачивание ---------------------------------------------------------


def download_python() -> Path:
    """Скачать embeddable Python в кэш (или взять готовый из кэша)."""
    if CACHE_ZIP.exists() and CACHE_ZIP.stat().st_size > 1_000_000:
        log(f"Кэш Python найден: {CACHE_ZIP.name}")
        if _zip_is_valid(CACHE_ZIP):
            return CACHE_ZIP
        log("Кэш повреждён — скачиваю заново")
        CACHE_ZIP.unlink(missing_ok=True)

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    log(f"Скачиваю Python {PYTHON_VERSION}: {PYTHON_URL}")
    request = urllib.request.Request(
        PYTHON_URL,
        headers={"User-Agent": "teddy-build/1.0 para portable builder"},
    )
    tmp = CACHE_ZIP.with_suffix(".part")
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            with tmp.open("wb") as handle:
                while True:
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    done += len(chunk)
                    if total:
                        print(
                            f"\r   {done * 100 // total}% "
                            f"({done // 1024} из {total // 1024} КБ)",
                            end="",
                            flush=True,
                        )
        print()
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
        tmp.unlink(missing_ok=True)
        raise BuildError(
            "Не получилось скачать Python для сборки. Нужен интернет хотя бы "
            "один раз (потом архив останется в кэше).\n"
            f"Ссылка: {PYTHON_URL}\n"
            f"Причина: {exc}"
        ) from exc

    if not _zip_is_valid(tmp):
        tmp.unlink(missing_ok=True)
        raise BuildError(
            "Скачанный архив Python повреждён или не открывается. "
            "Проверь интернет и попробуй ещё раз."
        )
    tmp.replace(CACHE_ZIP)
    log(f"Python скачан: {CACHE_ZIP.stat().st_size // 1024} КБ")
    return CACHE_ZIP


def _zip_is_valid(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as archive:
            return archive.testzip() is None
    except (OSError, zipfile.BadZipFile):
        return False


# --- Распаковка и настройка embeddable Python ---------------------------


def unpack_python(source: Path, target: Path) -> None:
    """Распаковать embeddable Python в target (папка python/ сборки)."""
    remove_tree(target)
    target.mkdir(parents=True)
    with zipfile.ZipFile(source) as archive:
        archive.extractall(target)
    log(f"Python распакован в {target}")


def configure_pth(py_dir: Path) -> Path:
    """Настроить ``python311._pth``: добавить корень сборки и включить site.

    В embeddable-дистрибутиве действует изолированный режим: ``sys.path``
    берётся ТОЛЬКО из ``._pth``, текущая папка не добавляется. Поэтому
    ``..`` (корень ``.dist/teddy``) прописывается явно — иначе пакет
    ``teddy`` не виден при запуске из любой папки.
    """
    candidates = sorted(py_dir.glob("python3*._pth"))
    if not candidates:
        raise BuildError(
            f"В {py_dir} нет файла python3xx._pth — это не embeddable-сборка Python."
        )
    pth = candidates[0]

    stdlib_zip = [
        line.strip()
        for line in pth.read_text(encoding="utf-8").splitlines()
        if line.strip().lower().endswith(".zip")
    ]
    if not stdlib_zip:
        raise BuildError(f"В {pth.name} не нашлась строка со стандартной библиотекой.")

    entries = stdlib_zip + [".", "..", "import site"]
    # newline="" — не даём Python превратить \r\n в \r\r\n.
    pth.write_text("\r\n".join(entries) + "\r\n", encoding="utf-8", newline="")
    log(f"{pth.name}: {', '.join(entries)}")
    return pth


# --- Сборка дерева ------------------------------------------------------


def _ignore_pycache(directory: str, names: list[str]) -> set[str]:
    return {name for name in names if name == "__pycache__" or name.endswith(".pyc")}


def copy_app_tree() -> None:
    """Скопировать start.py, teddy/ и assets/ в дерево сборки."""
    for name in APP_TREE:
        source = ROOT / name
        if not source.exists():
            raise BuildError(f"Нет обязательной папки/файла проекта: {source}")
        target = APP_DIR / name
        if source.is_dir():
            shutil.copytree(source, target, ignore=_ignore_pycache)
        else:
            shutil.copy2(source, target)
        log(f"Скопировано: {name}")


def write_launchers() -> None:
    (APP_DIR / "start.bat").write_text(START_BAT, encoding="utf-8", newline="\r\n")
    (APP_DIR / "README.txt").write_text(README_TXT, encoding="utf-8", newline="\r\n")
    log("Записаны start.bat и README.txt")


def build_tree() -> None:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    remove_tree(APP_DIR)
    APP_DIR.mkdir(parents=True)

    archive = download_python()
    unpack_python(archive, APP_DIR / "python")
    configure_pth(APP_DIR / "python")
    copy_app_tree()
    write_launchers()


# --- Упаковка -----------------------------------------------------------


def make_zip() -> tuple[Path, str]:
    """Запаковать дерево сборки в zip и вернуть путь + sha256."""
    if ZIP_PATH.exists():
        ZIP_PATH.unlink(missing_ok=True)

    files = sorted(path for path in APP_DIR.rglob("*") if path.is_file())
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            relative = Path("teddy") / path.relative_to(APP_DIR)
            info = zipfile.ZipInfo(str(relative).replace(os.sep, "/"))
            info.compress_type = zipfile.ZIP_DEFLATED
            # Фиксированное время: повторная сборка даёт тот же zip.
            info.date_time = (2024, 1, 1, 0, 0, 0)
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes())

    digest = hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()
    SHA_PATH.write_text(
        f"{digest}  {ZIP_PATH.name}\n", encoding="utf-8", newline="\r\n"
    )
    log(f"Архив: {ZIP_PATH} ({ZIP_PATH.stat().st_size // 1024} КБ)")
    log(f"SHA256: {digest}")
    return ZIP_PATH, digest


# --- Смоук-тесты --------------------------------------------------------


def _run_python(app_root: Path, args: list[str], label: str) -> tuple[int, str]:
    """Запустить python сборки с аргументами; вернуть код и вывод."""
    python_exe = app_root / "python" / "python.exe"
    if not python_exe.exists():
        raise BuildError(f"Нет собственного Python: {python_exe}")

    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("TEDDY_ASCII", None)

    try:
        result = subprocess.run(
            [str(python_exe), *args],
            cwd=str(app_root),
            env=env,
            capture_output=True,
            timeout=SELFTEST_TIMEOUT,
        )
    except subprocess.TimeoutExpired as exc:
        raise BuildError(f"{label}: не уложился в {SELFTEST_TIMEOUT} с") from exc
    except OSError as exc:
        raise BuildError(f"{label}: не удалось запустить python ({exc})") from exc

    output = (result.stdout or b"").decode("utf-8", errors="replace")
    errors = (result.stderr or b"").decode("utf-8", errors="replace")
    return result.returncode, output + errors


def _expect(condition: bool, message: str) -> None:
    if not condition:
        raise BuildError(message)


def smoke_selftest(app_root: Path, label: str) -> None:
    code, output = _run_python(app_root, ["start.py", "--selftest"], label)
    marker = f"{SELFTEST_TOTAL}/{SELFTEST_TOTAL} PASS"
    _expect(code == 0, f"{label}: exit {code}, ожидался 0.\n{_tail(output)}")
    _expect(marker in output, f"{label}: нет строки «{marker}».\n{_tail(output)}")
    print(f"   PASS {label}: selftest {marker}, exit 0")


def smoke_doctor(app_root: Path, label: str) -> None:
    code, output = _run_python(app_root, ["start.py", "doctor"], label)
    _expect(code == 0, f"{label}: exit {code}, ожидался 0.\n{_tail(output)}")
    print(f"   PASS {label}: doctor, exit 0")


def _tail(text: str, limit: int = 2500) -> str:
    text = text.strip()
    return text if len(text) <= limit else "…" + text[-limit:]


def check_zip_contents() -> None:
    """В архиве нет мусора из репозитория (личные файлы, кэш байткода)."""
    with zipfile.ZipFile(ZIP_PATH) as archive:
        names = archive.namelist()
    _expect(names, "Архив пустой")
    for name in names:
        _expect(not name.startswith("teddy/teddy_home/"), f"Лишний файл: {name}")
        _expect("__pycache__" not in name, f"Кэш байткода в архиве: {name}")
        _expect(not name.endswith(".pyc"), f"Байткод в архиве: {name}")
    required = {
        "teddy/python/python.exe",
        "teddy/start.py",
        "teddy/start.bat",
        "teddy/README.txt",
        "teddy/teddy/__init__.py",
        "teddy/assets/pets/bear/meta.json",
    }
    missing = sorted(required - set(names))
    _expect(not missing, "В архиве нет: " + ", ".join(missing))
    print(f"   PASS содержимое zip: {len(names)} файлов, обязательные на месте")


def run_smoke_tests() -> None:
    if not (APP_DIR / "start.py").exists():
        raise BuildError("Нет дерева сборки. Сначала запусти сборку без --check.")

    log("Смоук-тест 1/3: selftest в .dist/teddy")
    smoke_selftest(APP_DIR, "сборка")

    log("Смоук-тест 2/3: копия в путь с кириллицей")
    base = Path(tempfile.gettempdir()) / "Тедди-тест"
    shutil.rmtree(base, ignore_errors=True)
    base.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(APP_DIR, base)
    try:
        smoke_selftest(base, "копия «Тедди-тест»")
        log("Смоук-тест 3/3: doctor в копии")
        smoke_doctor(base, "копия «Тедди-тест»")
    finally:
        shutil.rmtree(base, ignore_errors=True)


def run_bat_smoke() -> None:
    """Дополнительно: start.bat запускается и возвращает 0."""
    bat = APP_DIR / "start.bat"
    if not bat.exists():
        return
    try:
        result = subprocess.run(
            ["cmd", "/c", str(bat), "--selftest"],
            cwd=str(APP_DIR),
            capture_output=True,
            timeout=SELFTEST_TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BuildError(f"start.bat не запустился: {exc}") from exc
    output = (result.stdout or b"").decode("utf-8", errors="replace")
    _expect(
        result.returncode == 0 and f"{SELFTEST_TOTAL}/{SELFTEST_TOTAL} PASS" in output,
        f"start.bat: exit {result.returncode}.\n{_tail(output)}",
    )
    print("   PASS start.bat: selftest через bat, exit 0")


# --- Точка входа --------------------------------------------------------


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description="Собрать портативный TEDDY для Windows (zip)."
    )
    parser.add_argument("--check", action="store_true", help="только смоук-тесты готовой сборки")
    parser.add_argument("--no-smoke", action="store_true", help="собрать без смоук-тестов")
    options = parser.parse_args(argv)

    started = time.time()
    try:
        if options.check:
            run_smoke_tests()
        else:
            build_tree()
            make_zip()
            check_zip_contents()
            if not options.no_smoke:
                run_smoke_tests()
                run_bat_smoke()
    except BuildError as exc:
        print()
        print("Ой: сборка не удалась.")
        print(str(exc))
        return 1
    except OSError as exc:
        print()
        print("Ой: сборка не удалась — файл занят другой программой.")
        print(f"Причина: {exc}")
        return 1

    print()
    print(f"Готово за {time.time() - started:.1f} с.")
    print(f"Архив: {ZIP_PATH} ({ZIP_PATH.stat().st_size // 1024} КБ)")
    print(f"Сумма: {SHA_PATH.name}")
    print("Отдай ребёнку zip: распаковать, открыть папку teddy и дважды щёлкнуть start.bat.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
