"""Дружелюбный вывод для ребёнка.

Цвета включаются только в настоящем терминале. В файле/пайпе вывод
остаётся простым текстом.

Приоритет отключения цвета: ``TEDDY_COLOR=mono|plain|none|off`` выключает
цвет всегда, даже в tty. Если ``TEDDY_COLOR`` не задан, цвет выключает
``NO_COLOR`` (достаточно самого факта, даже пустого значения). Явный ``TEDDY_COLOR=16|256|truecolor``
сильнее ``NO_COLOR`` и оставляет цвет включённым по tty — так же решает
``render.detect_tier``, чтобы надписи и питомец не расходились.
"""

from __future__ import annotations

import os
import shutil
import sys
import textwrap

from . import i18n

_RESET = "\033[0m"
_BOLD = "\033[1m"
_CYAN = "\033[36m"
_GREEN = "\033[32m"
_YELLOW = "\033[33m"
_RED = "\033[31m"

_NO_COLOR_VALUES = {"mono", "plain", "none", "off"}
_COLOR_VALUES = {"16", "256", "truecolor", "24bit", "24-bit", "true"}


def _colors_enabled() -> bool:
    forced = (os.environ.get("TEDDY_COLOR") or "").strip().lower()
    if forced in _NO_COLOR_VALUES:
        return False
    # Явный выбор цвета сильнее NO_COLOR; иначе NO_COLOR отключает цвет.
    if "NO_COLOR" in os.environ and forced not in _COLOR_VALUES:
        return False
    try:
        return bool(sys.stdout.isatty())
    except (AttributeError, ValueError):
        return False


def _paint(text: str, color: str) -> str:
    if _colors_enabled():
        return color + text + _RESET
    return text


def terminal_width(default: int = 80) -> int:
    """Ширина терминала в колонках, но не меньше 20."""
    try:
        columns = shutil.get_terminal_size((default, 24)).columns
    except (OSError, ValueError):
        return default
    return max(20, int(columns))


def wrap_text(
    text: str, width: int | None = None, subsequent_indent: str = ""
) -> str:
    """Перенести текст по словам, сохранив отступы и пустые строки."""
    if width is None:
        width = terminal_width()
    width = max(20, int(width))

    result: list[str] = []
    for line in str(text).split("\n"):
        if not line.strip():
            result.append("")
            continue
        content = line.lstrip()
        indent = line[: len(line) - len(content)]
        if len(line) <= width:
            result.append(line)
            continue
        wrapped = textwrap.fill(
            content,
            width=width,
            initial_indent=indent,
            subsequent_indent=indent + "  " + subsequent_indent,
            break_long_words=False,
            break_on_hyphens=False,
            replace_whitespace=False,
        )
        result.extend(wrapped.split("\n"))
    return "\n".join(result)


def banner() -> None:
    """Показать большую надпись TEDDY или компактную строку на узком экране."""
    width = terminal_width()
    if width < 29:
        for line in wrap_text(i18n.tr("ui.banner.compact"), width).split("\n"):
            print(_paint(line, _CYAN))
        return
    art = r"""
  _____ _____ ____  ____   __
 |_   _| ____|  _ \|  _ \ / /
   | | |  _| | | | | | | / /
   | | | |___| |_| | |_| / /
   |_| |_____|____/|____/_/
"""
    print(_paint(art.strip("\n"), _CYAN))
    print(_paint("  " + i18n.tr("ui.banner.subtitle"), _BOLD))


def say(text: str, name: str | None = None) -> None:
    """Сказать что-то от имени питомца, перенося длинные строки."""
    if name is None:
        name = i18n.tr("ui.default_name")
    prefix = f"{name}: "
    wrapped = wrap_text(str(text), max(20, terminal_width() - len(prefix)))
    print(_paint(prefix, _CYAN) + wrapped)


def info(text: str) -> None:
    """Обычная полезная подсказка, переносится по ширине терминала."""
    wrapped = wrap_text(str(text), max(20, terminal_width() - 2))
    print(_paint("• ", _YELLOW) + wrapped)


def error(text: str) -> None:
    """Сообщить об ошибке по-русски, без стектрейса."""
    wrapped = wrap_text(str(text), max(20, terminal_width() - 4))
    print(_paint(i18n.tr("ui.error_prefix"), _RED) + wrapped)


def ask(prompt: str | None = None) -> str:
    """Спросить у ребёнка строку ввода."""
    if prompt is None:
        prompt = i18n.tr("ui.ask_prompt")
    return input(_paint(prompt, _GREEN))
