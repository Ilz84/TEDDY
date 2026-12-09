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
_MAX_MESSAGE_CHARS = 20_000
_MAX_TOTAL_CHARS = 400_000
_TRUNCATED_MARK = "… сообщение сокращено."


def _message_length(message: dict) -> int:
    """Длина текста сообщения без учёта служебных полей."""
    content = message.get("content")
    if isinstance(content, str):
        return len(content)
    if content is None:
        return 0
    return len(str(content))


def _truncate_content(content: str) -> str:
    """Обрезать слишком длинный текст и оставить понятную пометку.

    Пометка входит в лимит: после обрезки длина не превышает
    ``_MAX_MESSAGE_CHARS``.
    """
    if len(content) > _MAX_MESSAGE_CHARS:
        keep = _MAX_MESSAGE_CHARS - len(_TRUNCATED_MARK)
        return content[:keep] + _TRUNCATED_MARK
    return content


def _limit_messages(messages: list[dict]) -> list[dict]:
    """Применить лимиты к истории: длина текста, число и общий объём."""
    for message in messages:
        content = message.get("content")
        if isinstance(content, str):
            message["content"] = _truncate_content(content)
        elif content is not None:
            message["content"] = _truncate_content(str(content))

    if len(messages) > _MAX_MESSAGES:
        del messages[:-_MAX_MESSAGES]

    total = sum(_message_length(message) for message in messages)
    while messages and total > _MAX_TOTAL_CHARS:
        total -= _message_length(messages.pop(0))

    # Не оставляем ответ инструмента без вызвавшего его сообщения ассистента:
    # иначе «мозг» получает историю, на которую не может ответить.
    while messages and messages[0].get("role") == "tool":
        messages.pop(0)

    return messages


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
            self.messages = _limit_messages(
                [item for item in messages if isinstance(item, dict)]
            )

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
        message["content"] = _truncate_content(message["content"])
        self.messages.append(message)
        self.messages = _limit_messages(self.messages)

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
