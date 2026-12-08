"""Память Тедди: история разговора и факты о хозяине.

Хранится в memory.json рядом с проектом в простом виде:

    {"messages": [...], "facts": {...}}
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

_MAX_MESSAGES = 200


class Memory:
    """Долговременная память на JSON-файле."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.messages: list[dict] = []
        self.facts: dict[str, Any] = {}
        self.load()

    def load(self) -> None:
        """Прочитать память с диска. При ошибке начать с пустой памяти."""
        self.messages = []
        self.facts = {}

        if not self.path.exists():
            return

        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return

        if not isinstance(data, dict):
            return

        messages = data.get("messages")
        if isinstance(messages, list):
            self.messages = [item for item in messages if isinstance(item, dict)]

        facts = data.get("facts")
        if isinstance(facts, dict):
            self.facts = dict(facts)

    def save(self) -> None:
        """Записать память на диск. Ошибки записи не ломают разговор."""
        data = {"messages": self.messages, "facts": self.facts}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def add_message(self, role: str, content: str, **extra: Any) -> None:
        """Добавить сообщение в историю.

        extra — служебные поля (например, tool_calls или tool_call_id),
        которые нужны для обмена с «мозгом».
        """
        message: dict[str, Any] = {"role": str(role), "content": str(content)}
        for key, value in extra.items():
            message[str(key)] = value
        self.messages.append(message)
        if len(self.messages) > _MAX_MESSAGES:
            self.messages = self.messages[-_MAX_MESSAGES:]

    def history(self) -> list[dict]:
        """Вернуть копию истории сообщений."""
        return copy.deepcopy(self.messages)

    def remember(self, key: str, value: Any) -> None:
        """Запомнить факт о хозяине."""
        self.facts[str(key)] = value

    def recall(self, key: str | None = None) -> Any:
        """Вспомнить факт. Без ключа — вернуть все факты."""
        if key is None:
            return dict(self.facts)
        return self.facts.get(str(key))

    def clear(self) -> None:
        """Забыть всё."""
        self.messages = []
        self.facts = {}
        self.save()
