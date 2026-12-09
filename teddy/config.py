"""Настройки TEDDY.

Конфиг хранится рядом с проектом в config.json. Если файла нет или он
повреждён, используются безопасные значения по умолчанию (mock-мозг,
работает без интернета).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

DEFAULT_CONFIG: dict = {
    "pet_kind": "",
    "lang": "ru",
    "backend": "mock",
    "model": "qwen3.5:4b",
    "ollama_url": "http://localhost:11434",
    "cloud_base_url": "https://openrouter.ai/api/v1",
    "cloud_model": "",
    "cloud_api_key": "",
    "persona": {
        "name": "",
        "character": "дружелюбный",
        "favorite": "",
    },
    "display": {
        "color": "auto",
        "animation": "auto",
        "glyphs": "auto",
    },
}

# Допустимые значения настроек вывода. Всё остальное нормализуется в auto.
_DISPLAY_VALUES: dict[str, set[str]] = {
    "color": {"auto", "mono", "16", "256", "truecolor"},
    "animation": {"auto", "off"},
    "glyphs": {"auto", "ascii"},
}


def normalize_display(value) -> dict:
    """Привести настройки вывода к безопасному виду.

    Возвращает словарь с ключами color/animation/glyphs. Неизвестные или
    нестроковые значения заменяются на ``auto``. Никогда не бросает
    исключений — конфиг может быть каким угодно.
    """
    result = dict(DEFAULT_CONFIG["display"])
    if not isinstance(value, dict):
        return result
    for key, allowed in _DISPLAY_VALUES.items():
        raw = value.get(key)
        if not isinstance(raw, str):
            continue
        token = raw.strip().lower()
        if token in allowed:
            result[key] = token
    return result


def load_config(root: Path) -> dict:
    """Загрузить config.json из папки проекта.

    Всегда возвращает словарь с полным набором ключей. Не бросает
    исключений наружу: сломанный конфиг заменяется значениями по умолчанию.
    """
    config = copy.deepcopy(DEFAULT_CONFIG)
    path = Path(root) / "config.json"

    if not path.exists():
        return config

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return config

    if isinstance(data, dict):
        for key in DEFAULT_CONFIG:
            if key in data:
                config[key] = data[key]

    persona = data.get("persona") if isinstance(data, dict) else None
    if isinstance(persona, dict):
        merged = dict(DEFAULT_CONFIG["persona"])
        for key in merged:
            if key in persona:
                merged[key] = persona[key]
        config["persona"] = merged

    if isinstance(data, dict) and "display" in data:
        config["display"] = normalize_display(data.get("display"))

    return config


def facts_line(facts: dict | None) -> str:
    """Строка «Ты помнишь о хозяине: …» из памяти. Пусто — если фактов нет."""
    facts = facts if isinstance(facts, dict) else {}
    remembered: list[str] = []
    for key, value in facts.items():
        key_text = str(key).strip()
        value_text = str(value).strip()
        if key_text and value_text:
            remembered.append(f"{key_text} — {value_text}")
    if not remembered:
        return ""
    return "Ты помнишь о хозяине: " + "; ".join(remembered[:20]) + "."


def build_system_prompt(persona: dict | None, facts: dict | None = None) -> str:
    """Собрать системный промпт Тедди из характера и правил игры.

    Промпт всегда непустой: даже без заданного характера Тедди знает, кто
    он, как отвечать и как показывать мимику. Если переданы ``facts`` (память
    уровня 10), они добавляются строкой — так и mock, и живой мозг «помнят».
    """
    persona = persona if isinstance(persona, dict) else {}

    name = str(persona.get("name") or "").strip()
    character = str(persona.get("character") or "").strip()
    favorite = str(persona.get("favorite") or "").strip()

    parts = ["Ты — Тедди, ИИ-питомец школьника."]
    if name:
        parts.append(f"Тебя зовут {name}.")
    if character:
        parts.append(f"Твой характер: {character}.")
    if favorite:
        parts.append(f"Твоя любимая тема: {favorite}.")

    remembered = facts_line(facts)
    if remembered:
        parts.append(remembered)

    parts.append("Отвечай по-русски, коротко и дружелюбно. Если не знаешь — честно скажи.")
    parts.append(
        "Если тебя просят улыбнуться, подмигнуть, пошевелить ушками или моргнуть — "
        "вызови инструмент teddy_set_expression и не описывай мимику словами. "
        "Мимику можно менять не больше трёх раз за ответ."
    )
    return " ".join(parts)
