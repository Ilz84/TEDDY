"""Дружелюбный вывод для ребёнка.

Цвета включаются только в настоящем терминале. В файле/пайпе вывод
остаётся простым текстом.
"""

from __future__ import annotations

import sys

_RESET = "\033[0m"
_BOLD = "\033[1m"
_CYAN = "\033[36m"
_GREEN = "\033[32m"
_YELLOW = "\033[33m"
_RED = "\033[31m"


def _colors_enabled() -> bool:
    try:
        return bool(sys.stdout.isatty())
    except (AttributeError, ValueError):
        return False


def _paint(text: str, color: str) -> str:
    if _colors_enabled():
        return color + text + _RESET
    return text


def banner() -> None:
    """Показать большую надпись TEDDY."""
    art = r"""
  _____ _____ ____  ____   __
 |_   _| ____|  _ \|  _ \ / /
   | | |  _| | | | | | | / /
   | | | |___| |_| | |_| / /
   |_| |_____|____/|____/_/
"""
    print(_paint(art.strip("\n"), _CYAN))
    print(_paint("  Твой ИИ-питомец", _BOLD))


def say(text: str, name: str = "Тедди") -> None:
    """Сказать что-то от имени питомца."""
    print(_paint(f"{name}: ", _CYAN) + str(text))


def info(text: str) -> None:
    """Обычная полезная подсказка."""
    print(_paint("• ", _YELLOW) + str(text))


def error(text: str) -> None:
    """Сообщить об ошибке по-русски, без стектрейса."""
    print(_paint("Ой: ", _RED) + str(text))


def ask(prompt: str = "Ты: ") -> str:
    """Спросить у ребёнка строку ввода."""
    return input(_paint(prompt, _GREEN))
