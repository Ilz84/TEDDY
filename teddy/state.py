"""Состояние Тедди: уровень и бейджи.

Хранится в state.json рядом с проектом.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_STATE: dict = {
    "level": 0,
    "badges": [],
    "talked": False,
    "brain_tested": False,
    "used_tool": False,
    "multi_step": False,
    "persona_set": False,
    "packaged": False,
    "onboarded": False,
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
}


class State:
    """Уровень питомца и полученные бейджи."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.data: dict = dict(DEFAULT_STATE)
        self.load()

    def load(self) -> None:
        """Прочитать состояние с диска. При ошибке — значения по умолчанию."""
        self.data = dict(DEFAULT_STATE)
        if not self.path.exists():
            return

        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return

        if not isinstance(loaded, dict):
            return

        level = loaded.get("level")
        if isinstance(level, int) and not isinstance(level, bool) and level >= 0:
            self.data["level"] = level

        badges = loaded.get("badges")
        if isinstance(badges, list):
            self.data["badges"] = [str(item) for item in badges if isinstance(item, str)]

        self.data["talked"] = bool(loaded.get("talked", False))

        for key in ("brain_tested", "used_tool", "multi_step", "persona_set", "packaged", "onboarded"):
            self.data[key] = bool(loaded.get(key, False))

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
