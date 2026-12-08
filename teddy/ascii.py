"""ASCII-питомец TEDDY.

Питомец растёт вместе с уровнем:

* ``baby``    — уровни 0–2, детёныш;
* ``teen``    — уровни 3–5, подросток;
* ``cryptic`` — уровни 6+, странная финальная форма.

Модуль без внешних зависимостей. Анимация включается только в настоящем
терминале; в пайпе/CI она молчит. Управление:

* ``TEDDY_ASCII=0`` (или ``off``/``false``) — выключить анимацию;
* ``TEDDY_ASCII=1`` (или ``on``/``true``)  — включить принудительно.

Ширина рисунка не превышает 20 символов, чтобы не ломаться на узком
терминале и на телефоне.
"""

from __future__ import annotations

import os
import sys
import time
from typing import Iterable

STAGES = ("baby", "teen", "cryptic")

STAGE_NAMES = {
    "baby": "детёныш",
    "teen": "подросток",
    "cryptic": "странный",
}

PET_KINDS = {
    "bear": "мишка",
}

STATES = ("idle", "think", "tool", "success", "error", "levelup")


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


# --- Кадры -------------------------------------------------------------
# Каждый кадр — многострочная строка. Внутри одного состояния кадры
# выравниваются автоматически, поэтому ширина/высота могут отличаться.

_STAGE_FRAMES: dict[str, dict[str, list[str]]] = {
    "baby": {
        "idle": [
            r"""
    ___
   /o o\
   \ ^ /
    \_/
""",
            r"""
    ___
   /- -\
   \ ^ /
    \_/
""",
        ],
        "think": [
            r"""
    ___
   /o o\    ?
   \ ^ /   /
    \_/
""",
        ],
        "tool": [
            r"""
    ___
   /o o\   [=]
   \ ^ /
    \_/
""",
        ],
        "success": [
            r"""
    ___
   /^ ^\   *
   \ v /
    \_/
""",
        ],
        "error": [
            r"""
    ___
   /o o\   ?
   \ . /
    \_/
""",
        ],
        "levelup": [
            r"""
   \o/
    ___
   /^ ^\
   \ v /
    \_/
""",
        ],
    },
    "teen": {
        "idle": [
            r"""
    ___
   /o o\
   \ ^ /
   /| |\
    | |
    \_/
""",
            r"""
    ___
   /- -\
   \ ^ /
   /| |\
    | |
    \_/
""",
        ],
        "think": [
            r"""
    ___
   /o o\    ?
   \ ^ /   /
   /| |\
    | |
    \_/
""",
        ],
        "tool": [
            r"""
    ___
   /o o\   [=]
   \ ^ /
   /| |\
    | |
    \_/
""",
        ],
        "success": [
            r"""
    ___
   /^ ^\   *
   \ v /
   /| |\
    | |
    \_/
""",
        ],
        "error": [
            r"""
    ___
   /o o\   ?
   \ . /
   /| |\
    | |
    \_/
""",
        ],
        "levelup": [
            r"""
   \o/   *
    ___
   /^ ^\
   \ v /
   /| |\
    | |
    \_/
""",
        ],
    },
    "cryptic": {
        "idle": [
            r"""
   .-   -.
  /o o o\
  \  ^  /
  /| | |\
 ~ | | | ~
   \___/
""",
            r"""
   .-   -.
  /o - o\
  \  ^  /
  /| | |\
 ~ | | | ~
   \___/
""",
        ],
        "think": [
            r"""
   .-   -.
  /o o o\    ?
  \  ^  /   /
  /| | |\
 ~ | | | ~
   \___/
""",
        ],
        "tool": [
            r"""
   .-   -.
  /o o o\   [=]
  \  ^  /
  /| | |\
 ~ | | | ~
   \___/
""",
        ],
        "success": [
            r"""
   .-   -.
  /^ ^ ^\   *
  \  v  /
  /| | |\
 ~ | | | ~
   \___/
""",
        ],
        "error": [
            r"""
   .-   -.
  /o o o\   ?
  \  .  /
  /| | |\
 ~ | | | ~
   \___/
""",
        ],
        "levelup": [
            r"""
  \o/  .-   -.  *
   /o o o\
   \  ^  /
   /| | |\
  ~ | | | ~
    \___/
""",
        ],
    },
}


def _normalize(frames: Iterable[str]) -> list[str]:
    """Выровнять кадры по ширине и высоте, чтобы перерисовка не мерцала."""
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


def enabled() -> bool:
    """Показывать ли анимацию."""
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


_ANSI_READY = False


def _enable_ansi() -> None:
    """Включить ANSI-последовательности в консоли Windows."""
    global _ANSI_READY
    if _ANSI_READY:
        return
    _ANSI_READY = True
    if os.name != "nt":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        pass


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

    def label(self) -> str:
        """Человеческое описание питомца."""
        kind_name = PET_KINDS.get(self.kind, "питомец")
        stage_name = STAGE_NAMES.get(self.stage, self.stage)
        return f"{kind_name} {self.name} ({stage_name})"

    def frames(self, state: str = "idle") -> list[str]:
        """Готовые кадры для состояния."""
        stage_data = _STAGE_FRAMES.get(self.stage) or _STAGE_FRAMES["baby"]
        raw = stage_data.get(state) or stage_data["idle"]
        return _normalize(raw)

    def render(self, state: str = "idle", frame: int = 0) -> str:
        """Один статичный кадр."""
        frames = self.frames(state)
        if not frames:
            return ""
        return frames[frame % len(frames)]

    def show(self, state: str = "idle") -> None:
        """Напечатать один кадр (даже без tty)."""
        frame = self.render(state)
        if frame:
            print(frame)

    def play(self, state: str = "idle", cycles: int = 1, delay: float = 0.12) -> None:
        """Проиграть анимацию состояния. Вне терминала — молчит."""
        if not enabled():
            return

        frames = self.frames(state)
        if not frames:
            return

        _enable_ansi()
        height = frames[0].count("\n") + 1
        try:
            delay = max(0.0, float(delay))
        except (TypeError, ValueError):
            delay = 0.12

        try:
            for cycle in range(max(1, int(cycles))):
                for index, frame in enumerate(frames):
                    if index or cycle:
                        sys.stdout.write(f"\033[{height}A")
                    for line in frame.split("\n"):
                        sys.stdout.write("\033[2K" + line + "\n")
                    sys.stdout.flush()
                    time.sleep(delay)
        except (OSError, ValueError):
            return
