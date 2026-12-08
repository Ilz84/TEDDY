"""Диагностика TEDDY: `python start.py doctor`.

Проверяет окружение ребёнка и объясняет по-русски, что не так и как
это чинить. Doctor никогда не роняет игру: каждая проверка ловит свои
ошибки и превращает их в понятный вердикт.
"""

from __future__ import annotations

import codecs
import json
import locale
import os
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from teddy import assets
from teddy.config import DEFAULT_CONFIG, load_config
from teddy.memory import Memory
from teddy.state import State

# Мягкий таймаут: диагностика не должна «висеть» на недоступном Ollama.
_PROBE_TIMEOUT = 2.0

# Файлы, которые умеет чинить `doctor --fix`.
_FIXABLE = ("config", "state", "memory")


def _ok(name: str, note: str = "") -> tuple[bool, str, str]:
    return True, name, note


def _fail(name: str, note: str) -> tuple[bool, str, str]:
    return False, name, note


def _warn(name: str, note: str) -> tuple[bool, str, str]:
    # Предупреждение не блокирует игру — итоговый вердикт остаётся зелёным.
    return True, name, "ВНИМАНИЕ: " + note


def _check_python() -> tuple[bool, str, str]:
    version = "{}.{}.{}".format(*sys.version_info[:3])
    if sys.version_info < (3, 10):
        return _fail(
            "Python 3.10+",
            f"у тебя {version}. Попроси взрослого установить Python 3.10 или "
            "новее с python.org (галочка \"Add to PATH\" обязательна!).",
        )
    return _ok(f"Python {version}")


def _check_terminal() -> tuple[bool, str, str]:
    try:
        interactive = sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):
        interactive = False
    if interactive:
        return _ok("Терминал", "интерактивный, цвета и анимация доступны")
    return _warn(
        "Терминал",
        "вывод ушёл в файл/пайп — анимация отключится сама, это нормально",
    )


def _normalize_encoding(name: str | None) -> str:
    """Привести имя кодировки к каноническому виду (``utf-8``, ``cp1251``...)."""
    if not name:
        return ""
    try:
        return codecs.lookup(name).name
    except LookupError:
        return str(name).strip().lower()


def _check_encoding() -> tuple[bool, str, str]:
    """Кодировка вывода: не UTF-8 — предупреждаем, но играть можно."""
    stdout_enc = getattr(sys.stdout, "encoding", None) or ""
    try:
        locale_enc = locale.getpreferredencoding(False)
    except (AttributeError, ValueError, LookupError):
        locale_enc = ""

    stdout_norm = _normalize_encoding(stdout_enc)
    locale_norm = _normalize_encoding(locale_enc)
    if stdout_norm == "utf-8" and locale_norm in ("utf-8", "utf8"):
        return _ok("Кодировка", "UTF-8")

    shown = stdout_enc or locale_enc or "неизвестно"
    if sys.platform.startswith("win"):
        hint = "set PYTHONUTF8=1"
    else:
        hint = "export PYTHONUTF8=1"
    return _warn(
        "Кодировка",
        f"вывод в {shown}, а не UTF-8 — русские буквы могут ломаться. "
        f"Включи UTF-8: {hint} (на Windows ещё помогает chcp 65001).",
    )


def _check_write(root: Path) -> tuple[bool, str, str]:
    """Может ли Тедди сохранять прогресс: временный файл в папке проекта."""
    temp_path: Path | None = None
    try:
        handle, name = tempfile.mkstemp(prefix=".doctor-", dir=str(root))
        temp_path = Path(name)
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write("ok")
    except OSError as exc:
        return _fail(
            "Права записи",
            f"папка проекта только для чтения ({exc.__class__.__name__}). "
            "Распакуй TEDDY в другую папку (например, в свою домашнюю) или "
            "запусти игру из своей папки — тогда прогресс сохранится.",
        )
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink()
            except OSError:
                pass
    return _ok("Права записи", "временный файл создан и удалён")


def _check_json(path: Path, what: str) -> tuple[bool, str, str]:
    """Файл отсутствует — нормально: создастся при первом запуске."""
    if not path.exists():
        return _ok(what, "появится при первом запуске")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return _fail(
            what,
            f"файл {path.name} повреждён ({exc}). Чинит: python start.py doctor --fix",
        )
    if not isinstance(value, dict):
        return _fail(
            what,
            f"в {path.name} не объект JSON. Чинит: python start.py doctor --fix",
        )
    return _ok(what, path.name)


def _check_assets(config: dict) -> tuple[bool, str, str]:
    # Ассеты — часть проекта (лежат рядом с пакетом teddy), а не рядом с
    # config.json: doctor должен находить их и из временной папки.
    # Пути и списки стадий/состояний берём из SSOT teddy.assets.
    kind = str(config.get("pet_kind") or "").strip() or "bear"
    pet_root = assets.pet_dir(kind)
    total = len(assets.STAGES) * len(assets.STATES)

    missing: list[str] = []
    if not (pet_root / "meta.json").exists():
        missing.append("meta.json")
    if not (pet_root / "palette.json").exists():
        missing.append("palette.json")
    present = 0
    for stage in assets.STAGES:
        for state in assets.STATES:
            if (pet_root / stage / f"{state}.cel.json").exists():
                present += 1
            else:
                missing.append(f"{stage}/{state}.cel.json")

    if missing:
        shown = ", ".join(missing[:6])
        if len(missing) > 6:
            shown += f" и ещё {len(missing) - 6}"
        return _fail(
            "Ассеты питомца",
            f"{kind}: на месте {present}/{total} кадров. Нет: {shown}. "
            "Проверь папку assets/ или перекачай проект.",
        )
    return _ok(
        "Ассеты питомца",
        f"{kind}: кадров {present}/{total}, meta.json и palette.json на месте",
    )


def _check_brain(config: dict) -> tuple[bool, str, str]:
    backend = str(config.get("backend") or "mock").strip().lower()

    if backend == "mock":
        return _ok("Мозг", "демо-режим, работает без интернета")

    if backend == "ollama":
        url = str(config.get("ollama_url") or "http://localhost:11434").rstrip("/")
        model = str(config.get("model") or "")
        try:
            with urllib.request.urlopen(url + "/api/tags", timeout=_PROBE_TIMEOUT) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
        except (OSError, ValueError) as exc:
            return _warn(
                "Мозг (ollama)",
                f"Ollama не отвечает ({exc.__class__.__name__}). Запусти Ollama "
                "или включи демо: python start.py brain → 1",
            )
        models = [
            str(item.get("name"))
            for item in data.get("models", [])
            if isinstance(item, dict)
        ]
        if model and not any(name == model or name.startswith(model + ":") for name in models):
            return _warn(
                "Мозг (ollama)",
                f"модель «{model}» не найдена. Установи: ollama pull {model} "
                "или выбери другую: python start.py brain",
            )
        return _ok("Мозг (ollama)", "Ollama отвечает" + (f", модель «{model}» найдена" if model else ""))

    if backend == "cloud":
        key = str(config.get("cloud_api_key") or "")
        model = str(config.get("cloud_model") or "")
        if not key:
            return _warn(
                "Мозг (cloud)",
                "нет ключа API. Заполни cloud_api_key в config.json (ключ даёт "
                "взрослый) или включи демо: python start.py brain → 1",
            )
        if not model:
            return _warn(
                "Мозг (cloud)",
                "не выбрана модель: заполни cloud_model в config.json "
                "или python start.py brain",
            )
        base = str(config.get("cloud_base_url") or "").strip().rstrip("/")
        if not base:
            return _warn(
                "Мозг (cloud)",
                "ключ и модель есть, но не заполнен cloud_base_url в config.json",
            )
        # Быстрая проба сети: GET базового URL без ключа (ключ не отправляем
        # и никогда не печатаем). Недоступность — предупреждение, не fail.
        try:
            request = urllib.request.Request(
                base, method="GET", headers={"User-Agent": "teddy-doctor"}
            )
            with urllib.request.urlopen(request, timeout=_PROBE_TIMEOUT) as resp:
                resp.read(1)
        except urllib.error.HTTPError as exc:
            # Сервер ответил (например, 403 без ключа) — значит сеть и адрес
            # живые; для диагностики этого достаточно, ключ не отправляем.
            return _ok(
                "Мозг (cloud)",
                f"ключ и модель указаны ({model}), сервер отвечает (HTTP {exc.code})",
            )
        except (OSError, ValueError) as exc:
            return _warn(
                "Мозг (cloud)",
                f"сервер облака не отвечает ({exc.__class__.__name__}). Проверь "
                "интернет или включи демо: python start.py brain → 1",
            )
        return _ok(
            "Мозг (cloud)",
            f"ключ и модель указаны ({model}), сервер облака отвечает",
        )

    return _warn("Мозг", f"в настройках мозга записано что-то незнакомое («{backend}») — пока включу учебный режим")


def _check_teddy_home(root: Path) -> tuple[bool, str, str]:
    home = root / "teddy_home"
    if not home.exists():
        return _ok("teddy_home", "появится во время квестов")
    if not home.is_dir():
        return _fail("teddy_home", "это не папка! Переименуй файл teddy_home")
    return _ok("teddy_home", "папка квестов на месте")


def _apply_fixes(root: Path) -> int:
    """Починить повреждённые json: бэкап .bak + пересоздание. Сколько починили."""
    broken: list[str] = []
    for name in _FIXABLE:
        path = root / f"{name}.json"
        if not path.exists():
            continue
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(value, dict):
                continue  # файл в порядке
        except (OSError, ValueError):
            pass
        broken.append(name)

    fixed: list[str] = []
    for name in tuple(broken):
        path = root / f"{name}.json"
        try:
            backup = path.with_suffix(".json.bak")
            path.replace(backup)
            print(f"FIXED — {name}.json уехал в {backup.name}, создам заново")
        except OSError as exc:
            print(f"Ой: не получилось забэкапить {name}.json ({exc})")
            continue  # файл не тронут — не пересоздаём его без бэкапа
        fixed.append(name)

    if fixed:
        _recreate_defaults(root, fixed)
    return len(fixed)


def _recreate_defaults(root: Path, names: list[str]) -> None:
    """Пересоздать перечисленные файлы (config/state/memory) как при первом запуске."""
    try:
        if "config" in names:
            (root / "config.json").write_text(
                json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        if "state" in names:
            State(root / "state.json").save()
        if "memory" in names:
            Memory(root / "memory.json").save()
        print("FIXED — файлы пересозданы с настройками по умолчанию")
    except OSError as exc:
        print(f"Ой: не получилось пересоздать файлы ({exc})")


def run_doctor(root: Path, fix: bool = False) -> int:
    """Прогнать все проверки и вернуть exit-код (0 — всё готово к игре)."""
    print("Диагностика TEDDY")
    print("------------------")

    results: list[tuple[bool, str, str]] = []
    total_fail = 0
    total_warn = 0

    def add(result: tuple[bool, str, str]) -> None:
        nonlocal total_fail, total_warn
        ok, name, note = result
        if not ok:
            total_fail += 1
        if note.startswith("ВНИМАНИЕ"):
            total_warn += 1
        results.append(result)
        print(("✓ готово" if ok else "✗ проблема") + " — " + name + (f" ({note})" if note else ""))

    config = load_config(root)

    add(_check_python())
    add(_check_terminal())
    add(_check_encoding())
    add(_check_json(root / "config.json", "Конфиг"))
    add(_check_json(root / "state.json", "Состояние"))
    add(_check_json(root / "memory.json", "Память"))
    add(_check_write(root))
    add(_check_assets(config))
    add(_check_brain(config))
    add(_check_teddy_home(root))

    if fix:
        total_fail = max(0, total_fail - _apply_fixes(root))

    print("------------------")
    if total_fail == 0:
        verdict = "всё готово к игре!"
        if total_warn:
            verdict += " (есть замечания, но они не мешают)"
        print("Итог: " + verdict)
        return 0

    print(
        f"Итог: нашёл {total_fail} проблем(ы). Сначала попробуй: "
        "python start.py doctor --fix — он починит файлы сам. "
        "Если не помогло — покажи взрослому этот текст целиком."
    )
    return 1
