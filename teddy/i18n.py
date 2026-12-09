"""Переводы интерфейса TEDDY.

Каталоги лежат рядом в ``teddy/locales/<lang>.json``: плоский словарь
строка → строка, UTF-8. Язык по умолчанию — русский; английский включается
переменной ``TEDDY_LANG=en`` или полем ``lang`` в ``config.json``.

Модуль намеренно не вычисляет переводы при импорте: игра выбирает язык уже
после чтения конфига. Поэтому строки берутся через :func:`tr` в момент
показа, а не сохраняются в константы на уровне модуля.

Битый или отсутствующий каталог не роняет игру: строки просто остаются
ключом. Ошибка подстановки в ``str.format`` тоже безопасна — вернётся
шаблон без исключения.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Mapping

_LOCALES_DIR = Path(__file__).resolve().parent / "locales"
_DEFAULT_LANG = "ru"

_current: str = _DEFAULT_LANG
_cache: dict[str, dict[str, str]] = {}


def _normalize(value) -> str:
    """Привести значение языка к нижнему регистру без лишних пробелов."""
    if isinstance(value, str):
        return value.strip().lower()
    return ""


def available_langs() -> tuple[str, ...]:
    """Языки, для которых есть файл каталога (по алфавиту)."""
    try:
        names = [
            path.stem
            for path in _LOCALES_DIR.glob("*.json")
            if path.is_file()
        ]
    except OSError:
        return ()
    return tuple(sorted(names))


def _pick(lang) -> str:
    """Вернуть известный язык или пустую строку."""
    token = _normalize(lang)
    if token and token in available_langs():
        return token
    return ""


def resolve_lang(
    environ: Mapping[str, str] | None = None,
    config: Mapping[str, object] | None = None,
) -> str:
    """Выбрать язык: ``TEDDY_LANG`` → ``config["lang"]`` → ``ru``.

    Неизвестный или пустой язык даёт ``ru``. Локаль операционной системы
    намеренно не учитывается: по умолчанию игра всегда русская.
    """
    env = os.environ if environ is None else environ
    try:
        env_value = env.get("TEDDY_LANG")
    except AttributeError:
        env_value = None
    if env_value is not None:
        return _pick(env_value) or _DEFAULT_LANG

    cfg = config if isinstance(config, Mapping) else {}
    return _pick(cfg.get("lang")) or _DEFAULT_LANG


def _load(lang: str) -> dict[str, str]:
    """Загрузить каталог с кэшем. Ошибки чтения дают пустой словарь."""
    cached = _cache.get(lang)
    if cached is not None:
        return cached

    data: dict[str, str] = {}
    try:
        raw = (_LOCALES_DIR / f"{lang}.json").read_text(encoding="utf-8")
        parsed = json.loads(raw)
    except (OSError, ValueError):
        parsed = None
    if isinstance(parsed, dict):
        data = {
            str(key): str(value)
            for key, value in parsed.items()
            if isinstance(key, str) and isinstance(value, str)
        }
    _cache[lang] = data
    return data


def configure(lang) -> str:
    """Выбрать язык и сбросить кэш каталогов. Идемпотентно."""
    global _current
    _cache.clear()
    _current = _pick(lang) or _DEFAULT_LANG
    return _current


def current_lang() -> str:
    """Текущий язык интерфейса."""
    return _current


def _translate(lang: str, key: str, kwargs: dict) -> str:
    """Перевести ключ в заданном языке: каталог → ``ru`` → ключ."""
    template = _load(lang).get(key)
    if template is None:
        template = _load(_DEFAULT_LANG).get(key, key)
    if not kwargs:
        return template
    try:
        return template.format(**kwargs)
    except (KeyError, IndexError, ValueError):
        return template


def tr(key: str, **kwargs) -> str:
    """Перевести ключ: текущий каталог → ``ru`` → сам ключ."""
    return _translate(_current, key, kwargs)


def tr_in(lang: str, key: str, **kwargs) -> str:
    """Перевести ключ на заданном языке, не меняя текущий.

    Нужен для стабильных данных (JSON-отчёт): они остаются русскими,
    даже если интерфейс переключён на английский.
    """
    return _translate(_pick(lang) or _DEFAULT_LANG, key, kwargs)
