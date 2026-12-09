#!/usr/bin/env python3
"""TEDDY — вырасти своего ИИ-питомца.

Запуск:
    python start.py            поговорить с Тедди
    python start.py check      проверить текущий уровень
    python start.py status     уровень и бейджи
    python start.py help       справка
    python start.py --selftest самопроверка
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from teddy.brain import (  # noqa: E402
    MockBrain,
    _ollama_messages,
    _openai_messages,
    make_brain,
)
from teddy.checks import run_check  # noqa: E402
from teddy.config import (  # noqa: E402
    DEFAULT_CONFIG,
    build_system_prompt,
    load_config,
    normalize_display,
)
from teddy.loop import Agent  # noqa: E402
from teddy.memory import Memory  # noqa: E402
from teddy.state import BADGES, SCHEMA_VERSION, State  # noqa: E402
from teddy.tools import TOOL_SCHEMAS, Toolbox  # noqa: E402
from teddy.ascii import PET_KINDS, STAGE_NAMES, Pet, stage_for_level  # noqa: E402
from teddy import ui  # noqa: E402
from teddy.doctor import run_doctor  # noqa: E402
from teddy.report import (  # noqa: E402
    REPORT_FORMAT,
    REPORT_SCHEMA_VERSION,
    ProgressError,
    build_report,
    find_progress_files,
    render_text,
)

NEXT_STEPS: dict[int, str] = {
    0: "Напиши Тедди что-нибудь в чате, а потом выполни: python start.py check",
    1: (
        "Создай папку teddy_home и файл address.txt с адресом дома Тедди. "
        "Потом выполни: python start.py check"
    ),
    2: (
        "Создай файл teddy_home/diary.txt и запиши туда первую запись. "
        "Потом выполни: python start.py check"
    ),
    3: (
        "Создай teddy_home/hello.py: пусть Тедди спросит имя и поздоровается. "
        "Потом выполни: python start.py check"
    ),
    4: (
        "Создай teddy_home/helper.py: обратный отсчёт с функцией и циклом. "
        "Потом выполни: python start.py check"
    ),
    5: (
        "Подключи мозг: python start.py brain (можно начать с демо-режима). "
        "Потом выполни: python start.py check"
    ),
    6: (
        "Поговори с Тедди и попроси: посчитай 2+2. "
        "Потом выполни: python start.py check"
    ),
    7: (
        "Попроси Тедди решить задачу в два шага: посчитай 2+2 и 3+3. "
        "Потом выполни: python start.py check"
    ),
    8: (
        "Настрой имя и характер Тедди: python start.py character. "
        "Потом выполни: python start.py check"
    ),
    9: (
        "Создай паспорт питомца: python start.py passport. "
        "Потом выполни: python start.py check"
    ),
    10: (
        "Расскажи Тедди о себе и попроси запомнить: «запомни, что меня зовут …». "
        "Потом выполни: python start.py check"
    ),
    11: (
        "Попроси Тедди найти слово в файлах: «найди космос». "
        "Потом выполни: python start.py check"
    ),
    12: (
        "Дай Тедди задачу с двумя инструментами: «посчитай 2+2 и запиши в файл». "
        "Потом выполни: python start.py check"
    ),
}

DOCTOR_INTRO = (
    "Проверяю твоего Тедди: окружение, файлы и мозг. "
    "Если что-то сломано — подскажу, как починить."
)

HELP_TEXT = """TEDDY — твой ИИ-питомец.

Команды:
  python start.py             поговорить с Тедди
  python start.py check       проверить текущий уровень
  python start.py status      показать уровень, бейджи и подсказку
  python start.py brain       подключить мозг (демо / Ollama / облако)
  python start.py tools       показать инструменты Тедди
  python start.py character   настроить имя и характер Тедди
  python start.py passport    создать паспорт питомца
  python start.py pet         показать и переименовать питомца
  python start.py expressions  показать мимику (улыбка, подмигивание, ушки, моргание)
  python start.py migrate     обновить формат state.json до новой версии
  python start.py reset       сбросить прогресс (сохранит state.json.bak)
  python start.py export      сохранить прогресс и паспорт в файл
  python start.py report [папка]  статистика класса для учителя (файл в teddy_home/)
  python start.py doctor      проверить, что всё готово к игре
  python start.py --no-anim   без анимации (или TEDDY_ASCII=0)
  python start.py --plain   без цвета и анимации, простые символы
  python start.py help        эта справка
  python start.py --selftest  самопроверка проекта

То же самое можно включить навсегда в config.json:
  "display": {"color": "mono", "animation": "off", "glyphs": "ascii"}

Если что-то не работает: python start.py doctor (чинит файлы: doctor --fix).

Можно запускать и одним кликом: start.bat (Windows) или start.sh (Termux/Linux).

Уровни:
  0 «Пробуждение» — поговори с Тедди.
  1 «Дом»         — создай teddy_home/address.txt с адресом.
  2 «Дневник»     — создай teddy_home/diary.txt с первой записью.
  3 «Искра»       — создай teddy_home/hello.py (первая программа).
  4 «Помощник»    — создай teddy_home/helper.py (функция, if, цикл).
  5 «Ум»          — подключи мозг: python start.py brain.
  6 «Умелец»      — попроси Тедди посчитать: посчитай 2+2.
  7 «Пилот»       — задача в два шага: посчитай 2+2 и 3+3.
  8 «Характер»    — настрой имя и характер: python start.py character.
  9 «Хозяин»      — создай паспорт питомца: python start.py passport.

Продолжение (необязательное):
  10 «Память»        — попроси запомнить: «запомни, что меня зовут …».
  11 «Библиотекарь»  — попроси найти: «найди космос».
  12 «Мастер»        — две задачи сразу: «посчитай 2+2 и запиши в файл».

В чате напиши «выход» или «exit», чтобы закончить."""


# --- Подготовка файлов -------------------------------------------------


def ensure_files(root: Path) -> dict:
    """Создать config.json, memory.json и state.json при первом запуске."""
    config_path = root / "config.json"
    if not config_path.exists():
        config_path.write_text(
            json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    config = load_config(root)

    memory = Memory(root / "memory.json")
    if not (root / "memory.json").exists():
        memory.save()

    state = State(root / "state.json")
    if not (root / "state.json").exists():
        state.save()

    return {"config": config, "memory": memory, "state": state}


def _hint(level: int) -> str:
    return NEXT_STEPS.get(level, "Все уровни закваски пройдены! Учи Тедди новому.")


# --- Питомец -----------------------------------------------------------


def _persona(config: dict) -> dict:
    persona = config.get("persona")
    return persona if isinstance(persona, dict) else {}


def _make_pet(config: dict, state: State) -> Pet:
    """Собрать питомца под текущий уровень."""
    persona = _persona(config)
    return Pet(
        kind=str(config.get("pet_kind") or "bear"),
        name=str(persona.get("name") or "Тедди"),
        level=int(state.get("level", 0)),
    )


def _ensure_pet_identity(root: Path, config: dict) -> dict:
    """Первый запуск: спросить имя и вид питомца, сохранить в config.json."""
    persona = _persona(config)
    changed = False

    if not str(persona.get("name") or "").strip():
        try:
            name = ui.ask("Как зовут твоего питомца? [Тедди]: ").strip()
        except (EOFError, KeyboardInterrupt):
            name = ""
        persona["name"] = name or "Тедди"
        config["persona"] = persona
        changed = True

    if not str(config.get("pet_kind") or "").strip():
        print(ui.wrap_text(
            "Кого вырастим? 1 — мишка (готов), 2 — кот (скоро), 3 — лиса (скоро)"
        ))
        try:
            choice = ui.ask("Выбери 1/2/3 [1]: ").strip() or "1"
        except (EOFError, KeyboardInterrupt):
            choice = "1"
        if choice != "1":
            ui.info("Этот питомец ещё спит. Начнём с мишки — он уже готов!")
        config["pet_kind"] = "bear"
        changed = True

    if changed:
        _save_config(root, config)
    return config


# --- Мозг --------------------------------------------------------------

_BRAIN_ERROR_MARKERS = (
    "Не получилось",
    "ошибкой",
    "непонятный ответ",
    "нужен ключ",
    "не выбрана модель",
    "Проверь ключ",
    "Проверь, что",
)

# Сколько секунд ждать локальный Ollama при онбординге: ребёнок не должен
# смотреть в зависший терминал.
_ONBOARD_PROBE_TIMEOUT = 1.5


def probe_ollama(config: dict, timeout: float = _ONBOARD_PROBE_TIMEOUT) -> bool:
    """Живой ли локальный Ollama из config (быстрая проверка /api/tags)."""
    url = str(config.get("ollama_url") or "http://localhost:11434").rstrip("/")
    try:
        import urllib.request

        with urllib.request.urlopen(url + "/api/tags", timeout=timeout):
            return True
    except Exception:
        return False


def onboard_brain(root: Path, config: dict) -> dict:
    """Онбординг «один шаг»: сам выбираем лучший доступный мозг.

    Ollama отвечает → ollama; иначе демо-режим (mock). Ничего не спрашиваем,
    решение записываем в config.json и объясняем ребёнку.
    """
    backend = str(config.get("backend") or "").strip().lower()
    if backend in ("ollama", "cloud"):
        return config  # мозг уже выбран (в т.ч. вручную) — не трогаем

    if probe_ollama(config):
        config["backend"] = "ollama"
        _save_config(root, config)
        ui.info("Нашёл локальный мозг Ollama — включаю его!")
    else:
        config["backend"] = "mock"
        _save_config(root, config)
        ui.info("Я работаю в учебном режиме: понимаю команды и примеры даже без интернета.")
        ui.info("Когда захочешь настоящий ИИ-мозг — набери: python start.py brain")
    return config


def _save_config(root: Path, config: dict) -> None:
    """Записать config.json. Ошибки не ломают игру."""
    try:
        (root / "config.json").write_text(
            json.dumps(config, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError:
        pass


def _probe_brain(config: dict) -> tuple[bool, str]:
    """Проверить, что выбранный мозг отвечает."""
    try:
        brain = make_brain(config)
        reply = brain.ask(
            [{"role": "user", "content": "Поздоровайся одним коротким словом."}]
        )
    except Exception:
        return False, "Мозг не ответил. Попробуй ещё раз или включи демо-режим."

    text = reply.get("text", "") if isinstance(reply, dict) else ""
    text = str(text).strip()
    if not text:
        return False, "Мозг промолчал. Проверь настройки."
    if any(marker in text for marker in _BRAIN_ERROR_MARKERS):
        return False, text
    return True, text


def cmd_brain(root: Path, config: dict, state: State) -> int:
    print("Текущий мозг: " + str(config.get("backend", "mock")))
    print("  1 — учебный режим (mock): без интернета, для тренировки")
    print("  2 — локальный (Ollama): модель на твоём компьютере")
    print("  3 — облачный (cloud): нужен ключ и интернет, ключ даёт взрослый")
    try:
        choice = ui.ask("Выбери 1/2/3 [1]: ").strip() or "1"
    except (EOFError, KeyboardInterrupt):
        choice = "1"

    if choice == "2":
        config["backend"] = "ollama"
        try:
            url = ui.ask("Адрес Ollama [http://localhost:11434]: ").strip()
            model = ui.ask("Модель [qwen3.5:4b]: ").strip()
        except (EOFError, KeyboardInterrupt):
            url = model = ""
        config["ollama_url"] = url or "http://localhost:11434"
        config["model"] = model or "qwen3.5:4b"
    elif choice == "3":
        config["backend"] = "cloud"
        try:
            base = ui.ask("Адрес API [https://openrouter.ai/api/v1]: ").strip()
            model = ui.ask("Модель облака: ").strip()
            key = ui.ask("Ключ API (вводит взрослый): ").strip()
        except (EOFError, KeyboardInterrupt):
            base = model = key = ""
        config["cloud_base_url"] = base or "https://openrouter.ai/api/v1"
        config["cloud_model"] = model
        config["cloud_api_key"] = key
    else:
        config["backend"] = "mock"

    _save_config(root, config)

    ui.info("Проверяю мозг…")
    ok, text = _probe_brain(config)
    if ok:
        state.set("brain_tested", True)
        state.save()
        ui.say(text[:200], str(_persona(config).get("name") or "Тедди"))
        ui.info("Мозг работает! Выполни: python start.py check")
    else:
        ui.error(text)
        ui.info("Можно вернуться в демо-режим: python start.py brain → выбери 1.")
    return 0


def cmd_tools() -> int:
    print("Инструменты Тедди:")
    for schema in TOOL_SCHEMAS:
        function = schema.get("function", {}) if isinstance(schema, dict) else {}
        print(
            "  • "
            + str(function.get("name"))
            + " — "
            + str(function.get("description"))
        )
    return 0


def cmd_character(root: Path, config: dict, state: State) -> int:
    persona = config.get("persona")
    if not isinstance(persona, dict):
        persona = {}

    current_name = str(persona.get("name") or "Тедди")
    try:
        name = ui.ask(f"Как зовут Тедди? [{current_name}]: ").strip()
        print("Характер: 1 — дружелюбный, 2 — шутник, 3 — спокойный")
        choice = ui.ask("Выбери 1/2/3 [1]: ").strip() or "1"
        favorite = ui.ask("Любимая тема (например, космос): ").strip()
    except (EOFError, KeyboardInterrupt):
        name = choice = favorite = ""

    characters = {"1": "дружелюбный", "2": "шутник", "3": "спокойный"}
    persona["name"] = name or current_name
    persona["character"] = characters.get(choice) or str(
        persona.get("character") or "дружелюбный"
    )
    if favorite:
        persona["favorite"] = favorite

    config["persona"] = persona
    _save_config(root, config)
    state.set("persona_set", True)
    state.save()

    ui.say(
        f"Готово! Теперь меня зовут {persona['name']}, "
        f"характер — {persona['character']}.",
        persona["name"],
    )
    ui.info("Поговори со мной: python start.py. Потом проверь: python start.py check")
    return 0


def _write_passport(root: Path, config: dict, state: State) -> Path:
    persona = config.get("persona")
    if not isinstance(persona, dict):
        persona = {}

    name = str(persona.get("name") or "Тедди")
    character = str(persona.get("character") or "дружелюбный")
    favorite = str(persona.get("favorite") or "—")
    pet_kind = PET_KINDS.get(str(config.get("pet_kind") or "bear"), "питомец")
    stage = STAGE_NAMES.get(stage_for_level(int(state.get("level", 0))), "")
    badges = state.get("badges", [])
    badge_text = (
        ", ".join("«" + str(item) + "»" for item in badges) if badges else "пока нет"
    )

    lines = [
        "Паспорт питомца TEDDY",
        "Имя: " + name,
        "Питомец: " + pet_kind,
        "Стадия: " + stage,
        "Характер: " + character,
        "Любимая тема: " + favorite,
        "Уровень: " + str(state.get("level", 0)),
        "Бейджи: " + badge_text,
    ]

    path = root / "teddy_home" / "passport.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def cmd_passport(root: Path, config: dict, state: State) -> int:
    try:
        path = _write_passport(root, config, state)
    except OSError:
        ui.error("Не получилось сохранить паспорт. Проверь, что папка проекта доступна.")
        return 1

    state.set("packaged", True)
    state.save()
    ui.say("Паспорт готов!", config.get("persona", {}).get("name") or "Тедди")
    ui.info("Файл: " + str(path))
    ui.info("Проверь уровень: python start.py check")
    return 0


# --- Команды -----------------------------------------------------------


def cmd_chat(root: Path, config: dict, memory: Memory, state: State) -> int:
    config = _ensure_pet_identity(root, config)
    if not state.get("onboarded"):
        config = onboard_brain(root, config)
        state.set("onboarded", True)
        state.save()
    pet = _make_pet(config, state)
    pet_name = pet.name

    brain = make_brain(config)
    toolbox = Toolbox(root, on_expression=pet.play_expression, memory=memory)
    agent = Agent(
        brain,
        toolbox,
        memory,
        state=state,
        system_prompt=build_system_prompt(config.get("persona")),
    )

    ui.banner()
    pet.play("idle", cycles=1, delay=0.1)
    # say/info сами переносят по ширине с учётом префикса — не оборачиваем дважды.
    ui.say(
        f"Привет! Я {pet_name}, твой питомец. "
        "Напиши мне «привет» — я отвечу!",
        pet_name,
    )
    ui.info(
        "Я живу на уровне " + str(state.get("level", 0))
        + ". Подсказка: " + _hint(state.get("level", 0))
    )
    ui.info("Чтобы закончить, напиши «выход» или «exit».")
    print()

    while True:
        try:
            text = ui.ask()
        except (EOFError, KeyboardInterrupt):
            print()
            ui.info(f"Пока-пока! {pet_name} будет скучать.")
            break

        if not text.strip():
            continue

        if text.strip().lower() in {"выход", "exit", "quit", "q"}:
            ui.info(f"Пока-пока! {pet_name} будет скучать.")
            break

        pet.play("think", cycles=1, delay=0.08)
        reply = agent.run(text)
        ui.say(reply, pet_name)
        pet.play("idle", cycles=1, delay=0.08)

        memory.save()
        state.save()

    return 0


def cmd_expressions(root: Path, config: dict, state: State) -> int:
    """Показать все выражения питомца по очереди."""
    pet = _make_pet(config, state)
    print(pet.label())

    steps = [
        ("Улыбка", "smile", 1, None),
        ("Подмигиваю правым глазом", "wink", 1, "right"),
        ("Подмигиваю дважды", "wink", 2, "right"),
        ("Шевелю ушками", "ears", 1, None),
        ("Моргаю", "blink", 1, None),
    ]
    for title, name, times, side in steps:
        ui.info(title + "…")
        pet.play_expression(name, times=times, side=side)

    if not sys.stdout.isatty():
        ui.info("Мимика видна в настоящем терминале (не в пайпе).")
    return 0


def cmd_check(root: Path, config: dict, state: State) -> int:
    level = int(state.get("level", 0))
    pet_before = _make_pet(config, state)
    ui.info(f"Проверяю уровень {level}…")
    passed, message = run_check(level, root, state)

    if not passed:
        # За последним уровнем не «ошибка», а поздравление: закваска пройдена.
        pet_before.play("success" if level >= 13 else "error", cycles=1, delay=0.1)
        ui.info(message)
        return 0

    pet_before.play("success", cycles=1, delay=0.1)
    ui.info(message)
    badge = BADGES.get(level)
    state.advance()
    state.save()

    pet_after = _make_pet(config, state)
    if pet_after.stage != pet_before.stage:
        pet_after.play("levelup", cycles=2, delay=0.12)

    if badge:
        ui.say(f"Новый бейдж: «{badge}»!", pet_after.name)
    new_level = int(state.get("level", 0))
    ui.info("Дальше: " + _hint(new_level))
    return 0


def cmd_status(config: dict, state: State) -> int:
    level = int(state.get("level", 0))
    badges = state.get("badges", [])
    pet = _make_pet(config, state)

    print(ui.wrap_text("Питомец: " + pet.label()))
    print(ui.wrap_text("Уровень: " + str(level)))
    if badges:
        print(ui.wrap_text("Бейджи: " + ", ".join("«" + str(item) + "»" for item in badges)))
    else:
        print(ui.wrap_text("Бейджи: пока нет"))

    if state.get("talked"):
        print(ui.wrap_text("Твой питомец уже слышал твой голос."))

    pet.show("idle")
    ui.info("Подсказка: " + _hint(level))
    return 0


def cmd_pet(root: Path, config: dict, state: State) -> int:
    """Показать питомца и дать ему новое имя."""
    pet = _make_pet(config, state)
    ui.info("Твой питомец: " + pet.label())
    pet.play("idle", cycles=2, delay=0.12)

    try:
        name = ui.ask(f"Новое имя питомца [{pet.name}]: ").strip()
    except (EOFError, KeyboardInterrupt):
        name = ""

    if name and name != pet.name:
        persona = _persona(config)
        persona["name"] = name
        config["persona"] = persona
        _save_config(root, config)
        ui.say(f"Теперь меня зовут {name}!", name)
    else:
        ui.info("Имя не менял.")
    return 0


def cmd_migrate(root: Path, state: State) -> int:
    """Обновить state.json до текущей версии схемы (с бэкапом)."""
    try:
        old, new = state.migrate()
    except ValueError as exc:
        ui.error(str(exc))
        return 1
    except OSError as exc:
        ui.error(
            "не получилось обновить state.json: "
            f"{exc.__class__.__name__}. Проверь папку проекта."
        )
        return 1

    if new > old:
        print(f"state.json: версия {old} → {new} (бэкап state.json.bak)")
    else:
        print(f"state.json уже актуален (версия {new})")
    return 0


def cmd_reset(root: Path, state: State, assume_yes: bool) -> int:
    """Сбросить прогресс, сохранив старый state.json в state.json.bak."""
    if not assume_yes:
        interactive = False
        try:
            interactive = bool(sys.stdin.isatty())
        except (AttributeError, ValueError):
            interactive = False
        if not interactive:
            ui.error(
                "для сброса в неинтерактивном режиме нужно подтверждение."
            )
            ui.info("Запусти: python start.py reset --yes")
            return 1

        try:
            answer = ui.ask(
                "Сбросить прогресс? Старое состояние сохранится в state.json.bak. "
                "Напиши «да»: "
            )
        except (EOFError, KeyboardInterrupt):
            answer = ""

        if answer.strip().lower() != "да":
            print("Отмена, ничего не меняю")
            return 0

    path = state.path
    if path.exists():
        try:
            path.replace(path.with_name(path.name + ".bak"))
        except OSError as exc:
            ui.error(
                "не получилось сохранить бэкап state.json: "
                f"{exc.__class__.__name__}."
            )
            return 1

    state.reset()
    print("Готово: прогресс сброшен, начинаем с уровня 0.")
    return 0


def cmd_export(
    root: Path, config: dict, state: State, out: str | None
) -> int:
    """Сохранить прогресс (JSON) и паспорт питомца в папку проекта."""
    root_resolved = Path(root).resolve()
    if out:
        target = Path(out)
        if not target.is_absolute():
            target = root_resolved / target
    else:
        target = root_resolved / "teddy_home" / "progress.json"

    try:
        target = target.resolve()
        target.relative_to(root_resolved)
    except (OSError, ValueError):
        ui.error("можно сохранять только внутри папки проекта")
        return 1

    persona = _persona(config)
    payload = {
        "format": "teddy-progress",
        "schema_version": SCHEMA_VERSION,
        "state": state.data,
        "pet": {
            "kind": config.get("pet_kind"),
            "name": persona.get("name"),
        },
        "persona": persona,
    }

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        passport = _write_passport(root, config, state)
    except OSError:
        ui.error(
            "не получилось сохранить экспорт. Проверь, что папка проекта доступна."
        )
        return 1

    print("Экспорт прогресса: " + str(target))
    print("Паспорт питомца: " + str(passport))
    return 0


def cmd_report(
    root: Path, source: str | None, out: str | None, as_json: bool
) -> int:
    """Собрать статистику класса по экспортированным progress.json."""
    root_resolved = Path(root).resolve()

    if source:
        source_path = Path(source)
        if not source_path.is_absolute():
            source_path = root_resolved / source_path
    else:
        source_path = root_resolved
    source_path = source_path.resolve()

    files = find_progress_files([source_path])
    if not files:
        ui.info("не нашёл progress.json.")
        print(
            "Положи progress.json учеников в папку или укажи файл: "
            "python start.py export"
        )
        return 1

    base = source_path if source_path.is_dir() else source_path.parent
    try:
        report = build_report(files, base=base)
    except ProgressError as exc:
        print("Ошибка: " + str(exc))
        return 1

    if out:
        target = Path(out)
        if not target.is_absolute():
            target = root_resolved / target
    else:
        name = "class-report.json" if as_json else "class-report.txt"
        target = root_resolved / "teddy_home" / name

    try:
        target = target.resolve()
        target.relative_to(root_resolved)
    except (OSError, ValueError):
        ui.error("можно сохранять только внутри папки проекта")
        return 1

    if as_json:
        payload = {
            "format": REPORT_FORMAT,
            "schema_version": REPORT_SCHEMA_VERSION,
            **report,
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        text = render_text(report)

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text + "\n", encoding="utf-8")
    except OSError:
        ui.error(
            "не получилось сохранить отчёт. Проверь, что папка проекта доступна."
        )
        return 1

    if as_json:
        print(f"Отчёт: {target} (учеников: {report['total']})")
    else:
        print(text)
        print()
        print("Отчёт: " + str(target))
    return 0


def cmd_help() -> int:
    print(ui.wrap_text(HELP_TEXT))
    return 0


def cmd_doctor(root: Path, fix: bool = False) -> int:
    """Диагностика окружения; с --fix чинит повреждённые файлы."""
    ui.info(DOCTOR_INTRO)
    if run_doctor(root, fix=fix):
        return 1
    ui.info("Готов играть: python start.py")
    return 0


# --- Самопроверка ------------------------------------------------------


def _selftest() -> int:
    ui.banner()
    print("Самопроверка TEDDY")
    print("------------------")

    results: list[tuple[str, bool, str]] = []

    def check(name: str, func) -> None:
        try:
            ok, note = func()
        except Exception as exc:  # показываем понятное сообщение, без стектрейса
            ok, note = False, f"неожиданная ошибка: {exc}"
        results.append((name, bool(ok), str(note)))
        print(("PASS" if ok else "FAIL") + " — " + name + (f" ({note})" if note else ""))

    with tempfile.TemporaryDirectory(prefix="teddy_selftest_") as temp:
        temp_root = Path(temp)

        def test_mock_text() -> tuple[bool, str]:
            reply = MockBrain().ask([{"role": "user", "content": "привет"}])
            text = reply.get("text") if isinstance(reply, dict) else ""
            return bool(isinstance(text, str) and text.strip()), ""

        def test_calculator() -> tuple[bool, str]:
            result = Toolbox(temp_root).run("calculator", {"expr": "2+2"})
            return result == "4", f"получено: {result}"

        def test_sandbox() -> tuple[bool, str]:
            result = Toolbox(temp_root).run(
                "read_file", {"path": "../../etc/passwd"}
            )
            refused = isinstance(result, str) and (
                "не умеет выходить" in result or "Ошибка" in result
            )
            return refused, ""

        def test_memory() -> tuple[bool, str]:
            path = temp_root / "memory.json"
            first = Memory(path)
            first.remember("name", "Тедди")
            first.save()

            second = Memory(path)
            second.load()
            return second.recall("name") == "Тедди", ""

        def test_agent() -> tuple[bool, str]:
            agent = Agent(
                MockBrain(),
                Toolbox(temp_root),
                Memory(temp_root / "agent_memory.json"),
            )
            answer = agent.run("посчитай 2+2")
            return isinstance(answer, str) and "4" in answer, f"ответ: {answer}"

        def test_state() -> tuple[bool, str]:
            state = State(temp_root / "state.json")
            state.advance()
            return (
                state.get("level") == 1 and "Пробуждение" in state.get("badges", []),
                "",
            )

        def test_check_level3() -> tuple[bool, str]:
            quest_root = temp_root / "lvl3"
            home = quest_root / "teddy_home"
            home.mkdir(parents=True)
            (home / "hello.py").write_text(
                'name = input("Как тебя зовут? ")\n'
                'print("Привет, " + name + "!")\n',
                encoding="utf-8",
            )
            state = State(quest_root / "state.json")
            ok, _ = run_check(3, quest_root, state)
            return ok, ""

        def test_check_level4() -> tuple[bool, str]:
            quest_root = temp_root / "lvl4"
            home = quest_root / "teddy_home"
            home.mkdir(parents=True)
            (home / "helper.py").write_text(
                'def countdown(n):\n'
                '    if n < 1:\n'
                '        print("Мало")\n'
                '        return\n'
                '    for i in range(n, 0, -1):\n'
                '        print(i)\n'
                '    print("Поехали!")\n\n'
                'number = int(input("С какого числа? "))\n'
                'countdown(number)\n',
                encoding="utf-8",
            )
            state = State(quest_root / "state.json")
            ok, _ = run_check(4, quest_root, state)
            return ok, ""

        def test_openai_format() -> tuple[bool, str]:
            messages = [
                {"role": "user", "content": "2+2"},
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {"id": "c1", "name": "calculator", "arguments": {"expr": "2+2"}}
                    ],
                },
                {"role": "tool", "tool_call_id": "c1", "content": "4"},
            ]
            formatted = _openai_messages(messages)
            call = formatted[1].get("tool_calls", [{}])[0]
            ok = (
                call.get("id") == "c1"
                and call.get("function", {}).get("name") == "calculator"
                and isinstance(call.get("function", {}).get("arguments"), str)
                and formatted[2].get("tool_call_id") == "c1"
            )
            return ok, ""

        def test_ollama_format() -> tuple[bool, str]:
            messages = [
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {"id": "c1", "name": "calculator", "arguments": {"expr": "2+2"}}
                    ],
                },
                {"role": "tool", "tool_call_id": "c1", "content": "4"},
            ]
            formatted = _ollama_messages(messages)
            call = formatted[0].get("tool_calls", [{}])[0]
            return (
                call.get("function", {}).get("name") == "calculator"
                and formatted[1].get("role") == "tool"
                and "tool_call_id" not in formatted[1],
                "",
            )

        def test_multistep() -> tuple[bool, str]:
            state = State(temp_root / "multi_state.json")
            agent = Agent(
                MockBrain(),
                Toolbox(temp_root),
                Memory(temp_root / "multi_memory.json"),
                state=state,
            )
            answer = agent.run("посчитай 2+2 и 3+3")
            return (
                state.get("multi_step") is True
                and state.get("used_tool") is True
                and "Готово" in answer,
                f"ответ: {answer}",
            )

        def test_persona_prompt() -> tuple[bool, str]:
            prompt = build_system_prompt(
                {"name": "Барсик", "character": "шутник", "favorite": "космос"}
            )
            formatted = _openai_messages(
                [{"role": "system", "content": prompt}, {"role": "user", "content": "привет"}]
            )
            return (
                "Барсик" in prompt
                and "космос" in prompt
                and formatted[0].get("role") == "system",
                "",
            )

        def test_passport() -> tuple[bool, str]:
            quest_root = temp_root / "lvl9"
            state = State(quest_root / "state.json")
            path = _write_passport(quest_root, DEFAULT_CONFIG, state)
            text = path.read_text(encoding="utf-8") if path.exists() else ""
            return ("Паспорт" in text and "Имя:" in text), ""

        def test_ascii() -> tuple[bool, str]:
            from teddy.ascii import Pet, stage_for_level

            stages_ok = (
                stage_for_level(0) == "baby"
                and stage_for_level(3) == "teen"
                and stage_for_level(6) == "cryptic"
            )
            render_ok = True
            for level in (0, 3, 6):
                pet = Pet("bear", "Тест", level=level)
                if not pet.render("success").strip():
                    render_ok = False
                if not pet.render("idle").strip():
                    render_ok = False

            old = os.environ.get("TEDDY_ASCII")
            os.environ["TEDDY_ASCII"] = "0"
            try:
                Pet("bear", "Тест", level=6).play("idle")
            finally:
                if old is None:
                    os.environ.pop("TEDDY_ASCII", None)
                else:
                    os.environ["TEDDY_ASCII"] = old

            return stages_ok and render_ok, ""

        def test_render_engine() -> tuple[bool, str]:
            from teddy import assets
            from teddy.render import Canvas, Engine, Trail

            ok = True
            problems: list[str] = []

            for stage in assets.STAGES:
                engine = Engine("bear", stage, tier="mono")
                frame = engine.frame("idle", 0)
                if frame.source not in {"asset", "fallback"} or not frame.rows:
                    ok = False
                    problems.append(f"{stage}: нет кадра")

                for state in assets.STATES:
                    try:
                        canvas = engine.compose(state, 0)
                        lines = engine.render_lines(canvas, tier="mono")
                        if not any(line.strip() for line in lines):
                            ok = False
                            problems.append(f"{stage}/{state}: пусто")
                    except Exception as exc:
                        ok = False
                        problems.append(f"{stage}/{state}: {exc}")

                trail = Trail(stage, "mono")
                trail.update({(1, 1), (2, 1), (3, 1)}, "idle", 0)
                trail.update({(1, 1), (2, 1)}, "tool", 1)
                if not trail.cells:
                    ok = False
                    problems.append(f"{stage}: шлейф не родился")
                canvas = Canvas(10, 5)
                trail.draw(canvas)
                if not any(cell.char != " " for row in canvas.grid for cell in row):
                    ok = False
                    problems.append(f"{stage}: шлейф не рисуется")

            if any(value < assets.MIN_DELAY for value in assets.TIMINGS.values()):
                ok = False
                problems.append("задержка быстрее 90 мс")

            old = os.environ.get("TEDDY_ASCII")
            os.environ["TEDDY_ASCII"] = "0"
            try:
                Pet("bear", "Тест", level=6).play("levelup")
            finally:
                if old is None:
                    os.environ.pop("TEDDY_ASCII", None)
                else:
                    os.environ["TEDDY_ASCII"] = old

            return ok, "; ".join(problems)

        def test_doctor() -> tuple[bool, str]:
            from teddy.doctor import run_doctor

            quest_root = temp_root / "doctor"
            quest_root.mkdir()
            code = run_doctor(quest_root)
            # config/state/memory отсутствуют — это норма, врач должен быть доволен.
            broken = quest_root / "state.json"
            broken.write_text("{сломанный json", encoding="utf-8")
            # Здоровый config с настройкой ребёнка: --fix не имеет права его трогать.
            healthy = quest_root / "config.json"
            healthy.write_text(
                json.dumps({**DEFAULT_CONFIG, "cloud_api_key": "ключ-ребёнка"}),
                encoding="utf-8",
            )
            # Валидный JSON, но не объект: doctor ругался, но --fix пропускал.
            notdict = quest_root / "memory.json"
            notdict.write_text("[]", encoding="utf-8")
            code_broken = run_doctor(quest_root, fix=True)
            healed = False
            try:
                json.loads(broken.read_text(encoding="utf-8"))
                healed = (quest_root / "state.json.bak").exists()
            except (OSError, ValueError):
                healed = False
            healthy_kept = json.loads(healthy.read_text(encoding="utf-8")).get(
                "cloud_api_key"
            ) == "ключ-ребёнка"
            notdict_healed = isinstance(
                json.loads(notdict.read_text(encoding="utf-8")), dict
            ) and (quest_root / "memory.json.bak").exists()
            return (
                code == 0
                and code_broken == 0
                and healed
                and healthy_kept
                and notdict_healed
            ), f"fix={healed}, здоровый цел={healthy_kept}, не-dict={notdict_healed}"

        def test_onboarding() -> tuple[bool, str]:
            quest_root = temp_root / "onboard"
            quest_root.mkdir()
            # Заведомо мёртвый адрес: тест не зависит от того, есть ли
            # Ollama на машине разработчика.
            config = dict(DEFAULT_CONFIG)
            config["ollama_url"] = "http://127.0.0.1:9"  # discard-порт, всегда пусто
            config = onboard_brain(quest_root, config)
            saved = json.loads(
                (quest_root / "config.json").read_text(encoding="utf-8")
            )
            return (
                config.get("backend") == "mock"
                and saved.get("backend") == "mock"
            ), f"backend: {config.get('backend')}"

        def test_onboarding_cloud() -> tuple[bool, str]:
            quest_root = temp_root / "onboard-cloud"
            quest_root.mkdir()
            # Настройка cloud не должна молча стираться онбордингом.
            config = dict(DEFAULT_CONFIG)
            config["backend"] = "cloud"
            config["cloud_api_key"] = "ключ"
            config["cloud_model"] = "модель"
            config = onboard_brain(quest_root, config)
            saved = json.loads(
                (quest_root / "config.json").read_text(encoding="utf-8")
            ) if (quest_root / "config.json").exists() else {}
            return (
                config.get("backend") == "cloud"
                and not (quest_root / "config.json").exists()
            ), f"backend: {config.get('backend')}, записей: {bool(saved)}"

        def test_expression_tool() -> tuple[bool, str]:
            schema = None
            for item in TOOL_SCHEMAS:
                function = item.get("function") if isinstance(item, dict) else None
                if isinstance(function, dict) and function.get("name") == "teddy_set_expression":
                    schema = function
                    break
            enum = (
                schema.get("parameters", {})
                .get("properties", {})
                .get("expression", {})
                .get("enum", [])
                if isinstance(schema, dict)
                else []
            )
            schema_ok = set(enum) == {"smile", "wink", "ears", "blink"}

            seen: list[tuple] = []

            def cb(*args) -> None:
                seen.append(tuple(args))

            box = Toolbox(temp_root, on_expression=cb)
            first = box.run("teddy_set_expression", {"expression": "smile"})
            callback_ok = (
                "Готово" in first and bool(seen) and seen[-1] == ("smile", 1, None)
            )

            second = box.run(
                "teddy_set_expression",
                {"expression": "wink", "times": 9, "side": "left"},
            )
            clamp_ok = (
                "Готово" in second
                and bool(seen)
                and seen[-1] == ("wink", 3, "left")
            )

            bad = box.run("teddy_set_expression", {"expression": "dance"})
            bad_ok = "Ошибка" in bad

            box.begin_turn()
            for _ in range(3):
                box.run("teddy_set_expression", {"expression": "ears"})
            blocked = box.run("teddy_set_expression", {"expression": "ears"})
            limit_ok = "не больше трёх" in blocked

            box.begin_turn()
            reset = box.run("teddy_set_expression", {"expression": "blink"})
            reset_ok = "Готово" in reset

            return (
                schema_ok
                and callback_ok
                and clamp_ok
                and bad_ok
                and limit_ok
                and reset_ok,
                f"схема={schema_ok}, callback={callback_ok}, clamp={clamp_ok}, "
                f"ошибка={bad_ok}, лимит={limit_ok}, сброс={reset_ok}",
            )

        def test_expression_brain() -> tuple[bool, str]:
            brain = MockBrain()
            smile_reply = brain.ask(
                [{"role": "user", "content": "улыбнись"}], TOOL_SCHEMAS
            )
            smile_calls = smile_reply.get("tool_calls") or []
            smile_args = (
                smile_calls[0].get("arguments", {}) if smile_calls else {}
            )
            smile_ok = (
                bool(smile_calls)
                and smile_calls[0].get("name") == "teddy_set_expression"
                and smile_args.get("expression") == "smile"
            )

            wink_reply = brain.ask(
                [{"role": "user", "content": "подмигни дважды правым глазом"}],
                TOOL_SCHEMAS,
            )
            wink_calls = wink_reply.get("tool_calls") or []
            wink_args = wink_calls[0].get("arguments", {}) if wink_calls else {}
            wink_ok = (
                bool(wink_calls)
                and wink_args.get("expression") == "wink"
                and wink_args.get("times") == 2
                and wink_args.get("side") == "right"
            )

            seen: list[tuple] = []

            def cb(*args) -> None:
                seen.append(tuple(args))

            agent = Agent(
                MockBrain(),
                Toolbox(temp_root, on_expression=cb),
                Memory(temp_root / "expression_memory.json"),
            )
            answer = agent.run("улыбнись")
            agent_ok = "Готово" in answer and bool(seen)

            return (
                smile_ok and wink_ok and agent_ok,
                f"smile={smile_ok}, wink={wink_ok}, агент={agent_ok}",
            )

        def test_expression_render() -> tuple[bool, str]:
            import hashlib

            from teddy.render import Engine

            pet_root = ROOT / "assets" / "pets" / "bear"

            def snapshot() -> dict[str, str]:
                result: dict[str, str] = {}
                for path in sorted(pet_root.rglob("*.json")):
                    digest = hashlib.sha256(path.read_bytes()).hexdigest()
                    result[str(path.relative_to(pet_root))] = digest
                return result

            before = snapshot()
            engine = Engine(
                "bear",
                "baby",
                tier="mono",
                use_trail=False,
                use_shadow=False,
            )
            base = engine.compose("idle", 0).plain_lines()

            engine.set_expression("blink")
            blink_lines = engine.compose("idle", 0).plain_lines()
            blink_ok = "◡" in "\n".join(blink_lines) and blink_lines != base

            engine.clear_expression()
            clear_ok = engine.compose("idle", 0).plain_lines() == base

            engine.set_expression("smile")
            smile_lines = engine.compose("idle", 0).plain_lines()
            smile_ok = "✧" in "\n".join(smile_lines)

            after = snapshot()
            assets_ok = bool(before) and before == after

            return (
                blink_ok and clear_ok and smile_ok and assets_ok,
                f"blink={blink_ok}, clear={clear_ok}, smile={smile_ok}, "
                f"ассеты={assets_ok}",
            )

        def test_command_builtins() -> tuple[bool, str]:
            box = Toolbox(temp_root)
            home = temp_root / "builtins"
            home.mkdir()
            (home / "note.txt").write_text("привет из файла", encoding="utf-8")

            echo = box.run("run_command", {"cmd": "echo привет"})
            pwd = box.run("run_command", {"cmd": "pwd"})
            whoami = box.run("run_command", {"cmd": "whoami"})
            listing_dir = box.run("run_command", {"cmd": "dir builtins"})
            listing_ls = box.run("run_command", {"cmd": "ls builtins"})
            cat = box.run("run_command", {"cmd": "cat builtins/note.txt"})
            typ = box.run("run_command", {"cmd": "type builtins/note.txt"})
            unknown = box.run("run_command", {"cmd": "rm -rf /"})

            ok = (
                echo.strip() == "привет"
                and bool(pwd.strip())
                and bool(whoami.strip())
                and "note.txt" in listing_dir
                and "note.txt" in listing_ls
                and "привет из файла" in cat
                and "привет из файла" in typ
                and "не входит" in unknown
            )
            return (
                ok,
                f"echo={echo!r}, pwd={bool(pwd)}, whoami={bool(whoami)}, "
                f"dir={listing_dir == listing_ls}, cat={cat == typ}, "
                f"чужое={unknown}",
            )

        def test_command_sandbox() -> tuple[bool, str]:
            box = Toolbox(temp_root)
            home = temp_root / "sandbox_home"
            home.mkdir()
            (home / "inside.txt").write_text("внутри дома", encoding="utf-8")

            inside_cat = box.run(
                "run_command", {"cmd": "cat sandbox_home/inside.txt"}
            )
            inside_type = box.run(
                "run_command", {"cmd": "type sandbox_home/inside.txt"}
            )
            escape = box.run("run_command", {"cmd": "cat ../outside.txt"})

            outside = temp_root.parent / "teddy_outside_secret.txt"
            absolute = box.run("run_command", {"cmd": f'cat "{outside}"'})

            ok = (
                "внутри дома" in inside_cat
                and "внутри дома" in inside_type
                and "не умеет выходить" in escape
                and "не умеет выходить" in absolute
            )
            note = f"внутри={inside_cat == inside_type}, ../={escape!r}, abs={absolute!r}"

            # На Linux обратный слэш — обычный символ, проверяем только Windows.
            if os.name == "nt":
                backslash = box.run(
                    "run_command", {"cmd": r"cat ..\outside.txt"}
                )
                ok = ok and "не умеет выходить" in backslash
                note += f", backslash={backslash!r}"
            else:
                note += ", backslash=skip"

            return ok, note

        def test_command_unicode_paths() -> tuple[bool, str]:
            box = Toolbox(temp_root)
            rel = "папка с пробелами/файл привет.txt"
            content = "Привет, Тедди! Кириллица и пробелы."

            wrote = box.run("write_file", {"path": rel, "text": content})
            cat = box.run("run_command", {"cmd": f'cat "{rel}"'})
            typ = box.run("run_command", {"cmd": f'type "{rel}"'})
            echo = box.run("run_command", {"cmd": "echo Привет, кириллица!"})

            ok = (
                "Записал" in wrote
                and content in cat
                and content in typ
                and "Привет, кириллица!" in echo
            )
            return (
                ok,
                f"запись={'Записал' in wrote}, cat={content in cat}, "
                f"type={content in typ}, echo={'Привет, кириллица!' in echo}",
            )

        def test_levels_10_plus() -> tuple[bool, str]:
            quest_root = temp_root / "lvl_10plus"
            home = quest_root / "teddy_home"
            home.mkdir(parents=True)
            (home / "notes.txt").write_text("Тедди любит космос", encoding="utf-8")

            mem = Memory(quest_root / "memory.json")
            st = State(quest_root / "state.json")
            ag = Agent(MockBrain(), Toolbox(quest_root, memory=mem), mem, state=st)

            ag.run("запомни, что меня зовут Аня")
            ag.run("найди космос")
            ag.run("посчитай 2+2 и запиши в файл")

            remember_ok = st.get("remembers") is True and mem.recall("имя") == "Аня"
            search_ok = st.get("searched") is True
            multi_ok = st.get("multi_tool") is True
            checks_ok = (
                run_check(10, quest_root, st)[0]
                and run_check(11, quest_root, st)[0]
                and run_check(12, quest_root, st)[0]
            )
            return (
                remember_ok and search_ok and multi_ok and checks_ok,
                f"память={remember_ok}, поиск={search_ok}, "
                f"два инструмента={multi_ok}, проверки={checks_ok}",
            )

        check("1. MockBrain отвечает без сети", test_mock_text)
        check("2. Калькулятор считает 2+2", test_calculator)
        check("3. Песочница не пускает за пределы дома", test_sandbox)
        check("4. Память сохраняется и загружается", test_memory)
        check("5. Агент решает задачу с инструментом", test_agent)
        check("6. Уровень растёт и бейдж выдаётся", test_state)
        check("7. Проверка уровня 3 принимает рабочую программу", test_check_level3)
        check("8. Проверка уровня 4 принимает рабочий помощник", test_check_level4)
        check("9. Облачный формат вызовов корректен", test_openai_format)
        check("10. Формат Ollama корректен", test_ollama_format)
        check("11. Агент делает несколько шагов", test_multistep)
        check("12. Характер превращается в системный промпт", test_persona_prompt)
        check("13. Паспорт питомца создаётся", test_passport)
        check("14. ASCII-питомец рисуется и растёт", test_ascii)
        check("15. Движок, слои и fallback работают", test_render_engine)
        check("16. Doctor проверяет и чинит файлы", test_doctor)
        check("17. Онбординг сам выбирает мозг и сохраняет выбор", test_onboarding)
        check("18. Онбординг не стирает настройку cloud", test_onboarding_cloud)
        check("19. Tool мимики: схема, callback и лимит", test_expression_tool)
        check("20. Mock-мозг понимает просьбы о мимике", test_expression_brain)
        check("21. Мимика рисуется и не меняет ассеты", test_expression_render)
        check("22. Команды echo/pwd/whoami и алиасы работают", test_command_builtins)
        check("23. Команды не выходят за пределы песочницы", test_command_sandbox)
        check("24. Команды дружат с пробелами и кириллицей", test_command_unicode_paths)
        check("25. Уровни 10+ (память, поиск, два инструмента)", test_levels_10_plus)

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print("------------------")
    if passed == total:
        print(f"Итог: {passed}/{total} PASS. Всё работает!")
        return 0

    print(f"Итог: {passed}/{total} PASS. Что-то сломалось, смотри FAIL выше.")
    return 1


# --- Точка входа -------------------------------------------------------


def _apply_display(config: dict, argv: list[str]) -> list[str]:
    """Применить настройки вывода: --plain → env → config.json.

    Возвращает argv без всех ``--plain``. Значения из окружения сильнее
    config.json, а ``--plain`` сильнее окружения.
    """
    args = [item for item in argv if item != "--plain"]
    plain = len(args) != len(argv)

    display = normalize_display(
        config.get("display") if isinstance(config, dict) else None
    )

    if plain:
        os.environ["TEDDY_COLOR"] = "mono"
        os.environ["TEDDY_ASCII"] = "0"
        os.environ["TEDDY_FALLBACK"] = "1"
        return args

    # Настройка из файла не сильнее NO_COLOR: иначе явный --plain/NO_COLOR
    # обходился бы конфигом (порядок: --plain → env → NO_COLOR → config).
    if (
        "TEDDY_COLOR" not in os.environ
        and display["color"] != "auto"
        and "NO_COLOR" not in os.environ
    ):
        os.environ["TEDDY_COLOR"] = display["color"]
    if "TEDDY_ASCII" not in os.environ and display["animation"] == "off":
        os.environ["TEDDY_ASCII"] = "0"
    if "TEDDY_FALLBACK" not in os.environ and display["glyphs"] == "ascii":
        os.environ["TEDDY_FALLBACK"] = "1"
    return args


def main(argv: list[str]) -> int:
    # В старых консолях Windows (cp1251/cp866) галочки ✓/✗ не кодируются:
    # вместо падения вывода заменяем непечатаемое на «?».
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            try:
                reconfigure(errors="replace")
            except (OSError, ValueError):
                pass

    args = list(argv)
    if "--no-anim" in args:
        os.environ["TEDDY_ASCII"] = "0"
        args = [item for item in args if item != "--no-anim"]

    if "--selftest" in args:
        return _selftest()

    data = ensure_files(ROOT)
    config = data["config"]
    memory = data["memory"]
    state = data["state"]

    args = _apply_display(config, args)

    command = args[1].strip().lower() if len(args) > 1 else ""
    assume_yes = "--yes" in args or "-y" in args

    if command in ("check", "проверка", "проверить"):
        return cmd_check(ROOT, config, state)
    if command in ("status", "статус"):
        return cmd_status(config, state)
    if command in ("brain", "мозг"):
        return cmd_brain(ROOT, config, state)
    if command in ("tools", "инструменты"):
        return cmd_tools()
    if command in ("character", "персонаж", "характер"):
        return cmd_character(ROOT, config, state)
    if command in ("passport", "паспорт"):
        return cmd_passport(ROOT, config, state)
    if command in ("pet", "питомец"):
        return cmd_pet(ROOT, config, state)
    if command in ("expressions", "expression", "мимика"):
        return cmd_expressions(ROOT, config, state)
    if command in ("migrate", "миграция"):
        return cmd_migrate(ROOT, state)
    if command in ("reset", "сброс"):
        return cmd_reset(ROOT, state, assume_yes)
    if command in ("export", "экспорт"):
        out = args[2] if len(args) > 2 and not args[2].startswith("-") else None
        return cmd_export(ROOT, config, state, out)
    if command in ("report", "отчёт", "отчет", "статистика"):
        source = None
        out = None
        as_json = False
        rest = args[2:]
        index = 0
        while index < len(rest):
            item = rest[index]
            if item in ("--out", "-o"):
                if index + 1 >= len(rest):
                    ui.error("после --out нужен путь к файлу")
                    return 1
                out = rest[index + 1]
                index += 2
                continue
            if item == "--json":
                as_json = True
            elif not item.startswith("-") and source is None:
                source = item
            index += 1
        return cmd_report(ROOT, source, out, as_json)
    if command in ("doctor", "доктор", "диагностика"):
        return cmd_doctor(ROOT, fix="--fix" in args)
    if command in ("help", "справка", "-h", "--help"):
        return cmd_help()
    if command in ("", "chat", "чат"):
        return cmd_chat(ROOT, config, memory, state)

    ui.error(f"я не знаю команду «{args[1]}».")
    print()
    return cmd_help()


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except KeyboardInterrupt:
        print()
        ui.info("Пока-пока!")
        sys.exit(0)
    except Exception:
        ui.error(
            "что-то пошло не так. Попробуй запустить ещё раз, "
            "а если не получится — покажи это взрослому."
        )
        sys.exit(1)
