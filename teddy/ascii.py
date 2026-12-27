"""ASCII-питомец TEDDY.

Питомец растёт вместе с уровнем:

* ``baby``    — уровни 0–2, детёныш;
* ``teen``    — уровни 3–5, подросток;
* ``cryptic`` — уровни 6+, странная финальная форма.

Публичный API модуля сохранён: ``STAGES``, ``STAGE_NAMES``, ``PET_KINDS``,
``STATES``, :func:`stage_for_level`, :func:`enabled` и класс :class:`Pet`
с методами ``label()``, ``frames()``, ``render()``, ``show()``, ``play()``.

Рисование вынесено в :mod:`teddy.render` (слои shadow → trail → body → fx),
а ассеты/fallback — в :mod:`teddy.assets`. ``render()`` всегда отдаёт простой
mono-текст без ANSI: он нужен для status, паспорта и тестов.

Управление анимацией:

* ``TEDDY_ASCII=0`` (или ``off``/``false``/``no``) — выключить;
* ``TEDDY_ASCII=1`` (или ``on``/``true``)  — разрешить в tty;
* вне tty ``play()`` молчит всегда, чтобы не сыпать ANSI в пайпы и CI.

Ширина рисунка не превышает 20 символов, высота — 10 строк.
"""

from __future__ import annotations

import os
import sys
from typing import Iterable

from . import assets, i18n
from .render import Engine, _enable_ansi

STAGES = assets.STAGES

STAGE_NAMES = {
    "baby": "детёныш",
    "teen": "подросток",
    "cryptic": "странный",
}

PET_KINDS = {
    "bear": "мишка",
    "cat": "кот",
    "fox": "лиса",
}

STATES = assets.STATES


def stage_for_level(level: int) -> str:
    """Определить стадию питомца по уровню."""
    try:
        value = int(level)
    except (TypeError, ValueError):
        value = 0
    if value >= 6:
        return "cryptic"
    if value >= 3:
        return "teen"
    return "baby"


def enabled() -> bool:
    """Показывать ли анимацию (учитывает ``TEDDY_ASCII`` и tty)."""
    value = os.environ.get("TEDDY_ASCII")
    if value is not None:
        normalized = value.strip().lower()
        if normalized in {"0", "false", "off", "no"}:
            return False
        if normalized in {"1", "true", "on", "yes"}:
            return True
    try:
        return bool(sys.stdout.isatty())
    except (AttributeError, ValueError):
        return False


def _can_play() -> bool:
    """Анимация реально возможна: включена и есть настоящий терминал."""
    if not enabled():
        return False
    try:
        return bool(sys.stdout.isatty())
    except (AttributeError, ValueError):
        return False


def _normalize(frames: Iterable[str]) -> list[str]:
    """Старое поведение выравнивания (оставлено для совместимости)."""
    texts = [text.strip("\n") for text in frames]
    if not texts:
        return []

    rows = [text.split("\n") for text in texts]
    height = max(len(row) for row in rows)
    width = max((len(line) for row in rows for line in row), default=0)

    aligned: list[str] = []
    for row in rows:
        padded = [line.ljust(width) for line in row]
        padded.extend(" " * width for _ in range(height - len(padded)))
        aligned.append("\n".join(padded))
    return aligned


class Pet:
    """Питомец: кадры, стадии и анимация."""

    def __init__(
        self,
        kind: str = "bear",
        name: str = "Тедди",
        level: int = 0,
        stage: str | None = None,
    ) -> None:
        self.kind = kind if kind in PET_KINDS else "bear"
        self.name = (name or "Тедди").strip() or "Тедди"
        self.level = int(level)
        self.stage = stage if stage in STAGES else stage_for_level(self.level)
        self._engine_cache: Engine | None = None

    @property
    def engine(self) -> Engine:
        """Движок для текущей стадии (создаётся лениво)."""
        if self._engine_cache is None:
            self._engine_cache = Engine(self.kind, self.stage)
        return self._engine_cache

    def label(self) -> str:
        """Человеческое описание питомца."""
        kind_key = f"pet.kind.{self.kind}"
        kind_name = i18n.tr(kind_key)
        if kind_name == kind_key:
            kind_name = PET_KINDS.get(self.kind, i18n.tr("pet.kind.default"))
        stage_key = f"pet.stage.{self.stage}"
        stage_name = i18n.tr(stage_key)
        if stage_name == stage_key:
            stage_name = STAGE_NAMES.get(self.stage, self.stage)
        return f"{kind_name} {self.name} ({stage_name})"

    def frames(self, state: str = "idle") -> list[str]:
        """Готовые mono-кадры тела для состояния (без ANSI)."""
        state = state if state in STATES else "idle"
        return [frame.text() for frame in self.engine.frames(state)]

    def render(self, state: str = "idle", frame: int = 0) -> str:
        """Один статичный mono-кадр без ANSI (для status/паспорта/тестов)."""
        frames = self.frames(state)
        if not frames:
            return ""
        return frames[frame % len(frames)]

    def show(self, state: str = "idle") -> None:
        """Напечатать один кадр (даже без tty)."""
        frame = self.render(state)
        if frame:
            print(frame)

    def play(
        self,
        state: str = "idle",
        cycles: int = 1,
        delay: float = 0.12,
    ) -> None:
        """Проиграть цветную анимацию. Вне tty — молчит.

        ``delay`` оставлен для совместимости со старыми вызовами; актуальные
        задержки берутся из art-bible §3 (и ``d`` кадра ассета), но не быстрее
        90 мс. Одноразовые состояния (think/tool/success/error/levelup)
        проигрываются процедурным fx-таймлайном и завершаются idle-кадром.
        """
        if not _can_play():
            return

        try:
            _enable_ansi()
            self.engine.play(state, cycles=cycles, stream=sys.stdout)
        except (OSError, ValueError):
            return

    def play_expression(
        self,
        name: str,
        times: int = 1,
        side: str | None = None,
    ) -> None:
        """Проиграть мимику (smile/wink/ears/blink). Вне tty — молчит."""
        if not _can_play():
            return
        try:
            _enable_ansi()
            self.engine.play_expression(
                name, times=times, side=side, stream=sys.stdout
            )
        except (OSError, ValueError):
            return

    def expressions(self) -> tuple[str, ...]:
        """Перечень поддерживаемых выражений (для CLI/тестов)."""
        return Engine.EXPRESSIONS
