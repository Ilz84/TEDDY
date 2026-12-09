"""Состояние Тедди: уровень и бейджи.

Хранится в state.json рядом с проектом.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from . import i18n

SCHEMA_VERSION = 2

DEFAULT_STATE: dict = {
    "schema_version": SCHEMA_VERSION,
    "level": 0,
    "badges": [],
    "talked": False,
    "brain_tested": False,
    "used_tool": False,
    "multi_step": False,
    "persona_set": False,
    "packaged": False,
    "onboarded": False,
    # Продвинутые уровни 10+ (необязательное продолжение закваски).
    "remembers": False,
    "searched": False,
    "multi_tool": False,
}

BADGES: dict[int, str] = {
    0: "Пробуждение",
    1: "Дом",
    2: "Дневник",
    3: "Искра",
    4: "Помощник",
    5: "Ум",
    6: "Умелец",
    7: "Пилот",
    8: "Характер",
    9: "Хозяин",
    10: "Память",
    11: "Библиотекарь",
    12: "Мастер",
}

# Стабильные id бейджей для переводов. Хранимые значения в state.json —
# по-прежнему русские названия из BADGES; меняем только отображение.
BADGE_KEYS: dict[int, str] = {
    0: "wake",
    1: "home",
    2: "diary",
    3: "spark",
    4: "helper",
    5: "mind",
    6: "craft",
    7: "pilot",
    8: "temper",
    9: "host",
    10: "memory",
    11: "librarian",
    12: "master",
}

_BADGE_IDS = {name: BADGE_KEYS[level] for level, name in BADGES.items()}


def badge_label(value: Any) -> str:
    """Перевести бейдж по русскому названию или стабильному id.

    Неизвестное значение возвращается как есть: бейджи в state.json —
    пользовательские данные, их нельзя терять.
    """
    text = str(value)
    badge_id = _BADGE_IDS.get(text)
    if badge_id is None and text in BADGE_KEYS.values():
        badge_id = text
    if badge_id is None:
        return text
    return i18n.tr(f"badge.{badge_id}")


class State:
    """Уровень питомца и полученные бейджи."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.data: dict = copy.deepcopy(DEFAULT_STATE)
        self.loaded_version: int | None = None
        self.load_ok: bool = False
        self.needs_migration: bool = False
        self.load()

    def load(self) -> None:
        """Прочитать состояние с диска. При ошибке — значения по умолчанию."""
        self.data = copy.deepcopy(DEFAULT_STATE)
        self.loaded_version = None
        self.load_ok = False
        self.needs_migration = False

        if not self.path.exists():
            return

        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return

        if not isinstance(loaded, dict):
            return

        self.load_ok = True

        raw_version = loaded.get("schema_version", 1)
        if (
            isinstance(raw_version, int)
            and not isinstance(raw_version, bool)
            and raw_version >= 1
        ):
            version = raw_version
        else:
            version = 1
        self.loaded_version = version

        # Неизвестные ключи сохраняем: новые версии игры могут добавлять поля,
        # и старая версия не должна их терять.
        for key, value in loaded.items():
            if key not in DEFAULT_STATE:
                self.data[key] = value

        level = loaded.get("level")
        if isinstance(level, int) and not isinstance(level, bool) and level >= 0:
            self.data["level"] = level

        badges = loaded.get("badges")
        if isinstance(badges, list):
            self.data["badges"] = [str(item) for item in badges if isinstance(item, str)]

        self.data["talked"] = bool(loaded.get("talked", False))

        for key in (
            "brain_tested",
            "used_tool",
            "multi_step",
            "persona_set",
            "packaged",
            "onboarded",
            "remembers",
            "searched",
            "multi_tool",
        ):
            self.data[key] = bool(loaded.get(key, False))

        self.data["schema_version"] = version
        self.needs_migration = version < SCHEMA_VERSION

    def migrate(self) -> tuple[int, int]:
        """Обновить формат state.json до SCHEMA_VERSION.

        Возвращает ``(старая_версия, новая_версия)``. Битый файл не трогаем:
        поднимаем ValueError, чтобы CLI показал понятную ошибку.
        """
        if not self.load_ok:
            raise ValueError(
                "state.json не читается: файл повреждён или это не объект JSON. "
                "Почини его: python start.py doctor --fix"
            )

        if not self.needs_migration:
            return (SCHEMA_VERSION, SCHEMA_VERSION)

        old_version = self.loaded_version if self.loaded_version is not None else 1

        if self.path.exists():
            backup = self.path.with_name(self.path.name + ".bak")
            self.path.replace(backup)

        self.data["schema_version"] = SCHEMA_VERSION
        self.loaded_version = SCHEMA_VERSION
        self.needs_migration = False
        self.save()
        return (old_version, SCHEMA_VERSION)

    def reset(self) -> None:
        """Вернуть состояние к значениям по умолчанию и сохранить.

        Бэкап старого state.json делает CLI перед вызовом.
        """
        self.data = copy.deepcopy(DEFAULT_STATE)
        self.loaded_version = SCHEMA_VERSION
        self.load_ok = True
        self.needs_migration = False
        self.save()

    def save(self) -> None:
        """Записать состояние на диск. Ошибки записи не ломают игру."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

    def advance(self) -> None:
        """Выдать бейдж текущего уровня и перейти на следующий."""
        level = self.get("level", 0)
        badge = BADGES.get(level)
        if badge:
            badges = self.data.setdefault("badges", [])
            if badge not in badges:
                badges.append(badge)
        self.data["level"] = level + 1
