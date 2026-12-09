"""Загрузка ассетов ``teddy-cel`` v1 и встроенный mono-fallback.

Ассеты живут в ``assets/pets/<kind>/`` (для совместимости читается и старый
вариант ``assets/<kind>/``):

    meta.json
    palette.json
    <stage>/<state>.cel.json

Если файлов нет, битые или не проходят минимальную проверку — движок берёт
встроенные mono-кадры. Это позволяет подключать финальный арт постепенно, не
ломая текущий запуск.

Модуль не знает про ANSI: он только читает JSON и отдаёт :class:`Frame`.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

STAGES = ("baby", "teen", "cryptic")
STATES = ("idle", "think", "tool", "success", "error", "levelup")

MAX_W = 20
MAX_H = 10

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Дефолт направления A «Плюш» (design/directions/A/style.md). Если
# palette.json отсутствует, этих значений достаточно для цветного рендера.
# Значения обязаны совпадать с assets/pets/bear/palette.json (после G5
# EYE осветлён, чтобы глаза не сливались с тёмным фоном). Синхронность
# проверяет tests/test_assets.py.
DEFAULT_PALETTE: dict[str, dict[str, Any]] = {
    "FUR": {"truecolor": "#E8C79E", "256": 223, "16": "yellow"},
    "FUR_DARK": {"truecolor": "#B98A5E", "256": 137, "16": "yellow"},
    "INK": {"truecolor": "#6E4A32", "256": 95, "16": "yellow"},
    "EYE": {"truecolor": "#7A5C3E", "256": 95, "16": "bright black"},
    "ACCENT": {"truecolor": "#E25B64", "256": 167, "16": "red"},
    "AURA": {"truecolor": "#FFE9C9", "256": 229, "16": "white"},
    "SHADOW": {"truecolor": "#8C8C8C", "256": 245, "16": "bright black"},
}

# Длительности по art-bible §3 (секунды). Потолок 10 fps — не быстрее 90 мс.
TIMINGS: dict[str, float] = {
    "idle": 0.300,
    "think": 0.210,
    "tool": 0.150,
    "success": 0.300,
    "error": 0.100,
    "levelup": 0.120,
}

MIN_DELAY = 0.090


@dataclass(frozen=True)
class Frame:
    """Один кадр тела: сетка символов + зоны fg/bg."""

    w: int
    h: int
    rows: tuple[str, ...]
    fg: tuple[tuple[int, int, int, int, str, str | None], ...] = ()
    duration: int = 300
    source: str = "fallback"
    baked_fx: bool = False

    def text(self) -> str:
        return "\n".join(self.rows)


# --- Встроенные кадры (прежний вид teddy/ascii.py) ----------------------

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


def _normalize(texts: list[str]) -> list[tuple[int, int, tuple[str, ...]]]:
    """Выровнять кадры полосы по ширине/высоте (без дрожания)."""
    cleaned = [text.strip("\n") for text in texts]
    if not cleaned:
        return []

    raw = [text.split("\n") for text in cleaned]
    height = max(len(row) for row in raw)
    width = max((len(line) for row in raw for line in row), default=0)

    frames: list[tuple[int, int, tuple[str, ...]]] = []
    for row in raw:
        padded = [line.ljust(width) for line in row]
        padded.extend(" " * width for _ in range(height - len(padded)))
        frames.append((width, height, tuple(padded)))
    return frames


def fallback_frames(stage: str, state: str) -> list[Frame]:
    """Встроенные mono-кадры, если ассетов ещё нет."""
    stage_data = _STAGE_FRAMES.get(stage) or _STAGE_FRAMES["baby"]
    raw = stage_data.get(state) or stage_data["idle"]
    aligned = _normalize(raw)
    result: list[Frame] = []
    for width, height, rows in aligned:
        result.append(
            Frame(
                w=min(width, MAX_W),
                h=min(height, MAX_H),
                rows=rows[:MAX_H],
                duration=int(TIMINGS.get(state, 0.300) * 1000),
                source="fallback",
                baked_fx=True,
            )
        )
    return result


# --- Пути и JSON --------------------------------------------------------


def assets_root() -> Path:
    """Корень ассетов; ``TEDDY_ASSETS_DIR`` удобен для превью/тестов."""
    override = os.environ.get("TEDDY_ASSETS_DIR")
    if override:
        return Path(override).expanduser()
    return PROJECT_ROOT / "assets"


def pet_dir(kind: str, root: Path | None = None) -> Path:
    """Каталог питомца: сначала ``assets/pets/<kind>``, затем ``assets/<kind>``."""
    base = Path(root) if root is not None else assets_root()
    for candidate in (base / "pets" / kind, base / kind):
        if candidate.exists():
            return candidate
    return base / "pets" / kind


def _read_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError, TypeError):
        return None


def load_meta(kind: str, root: Path | None = None) -> dict:
    """meta.json питомца. Всегда безопасный словарь."""
    data = _read_json(pet_dir(kind, root) / "meta.json")
    return data if isinstance(data, dict) else {}


def load_palette(
    kind: str,
    root: Path | None = None,
    stage: str | None = None,
) -> dict[str, Any]:
    """palette.json питомца с дефолтами поверх. Битый файл не ломает запуск.

    Если в токене есть ``stage_overrides``, для запрошенной стадии они
    накладываются поверх базового цвета (например, cryptic берёт палитру C).
    """
    palette: dict[str, Any] = {}
    for token, spec in DEFAULT_PALETTE.items():
        palette[token] = dict(spec) if isinstance(spec, dict) else spec

    data = _read_json(pet_dir(kind, root) / "palette.json")
    if isinstance(data, dict):
        tokens: Any = None
        for wrapper in ("tokens", "colors", "palette"):
            if isinstance(data.get(wrapper), dict):
                tokens = data[wrapper]
                break

        if tokens is None:
            # Вариант «по тирам»: {"truecolor": {...}, "256": {...}, "16": {...}}
            tier_aliases = {
                "truecolor": "truecolor",
                "256": "256",
                "xterm256": "256",
                "ansi256": "256",
                "16": "16",
                "ansi16": "16",
                "ansi": "16",
            }
            merged: dict[str, dict[str, Any]] = {}
            for key, value in data.items():
                tier = tier_aliases.get(str(key).strip().lower())
                if not tier or not isinstance(value, dict):
                    continue
                for token, spec in value.items():
                    if isinstance(token, str) and token.strip():
                        merged.setdefault(token.strip().upper(), {})[tier] = spec
            tokens = merged or data

        if isinstance(tokens, dict):
            for token, spec in tokens.items():
                if not (isinstance(token, str) and token.strip()):
                    continue
                if isinstance(spec, dict):
                    merged = dict(spec)
                    overrides = spec.get("stage_overrides")
                    if (
                        stage
                        and isinstance(overrides, dict)
                        and isinstance(overrides.get(stage), dict)
                    ):
                        for key, value in overrides[stage].items():
                            merged[key] = value
                    palette[token.strip().upper()] = merged
                else:
                    palette[token.strip().upper()] = spec
    return palette


# --- Валидация teddy-cel ------------------------------------------------


def validate_cel(data: Any) -> list[str]:
    """Минимальная проверка контракта. Пустой список — всё хорошо."""
    problems: list[str] = []
    if not isinstance(data, dict):
        return ["ассет не является объектом JSON"]

    if data.get("format") != "teddy-cel":
        problems.append("format != teddy-cel")
    if data.get("version") != 1:
        problems.append("version != 1")
    stage = data.get("stage")
    if stage is not None and stage not in STAGES:
        problems.append(f"неизвестная стадия: {stage!r}")
    state = data.get("state")
    if state is not None and state not in STATES:
        problems.append(f"неизвестное состояние: {state!r}")

    grid = data.get("grid")
    if not isinstance(grid, dict):
        problems.append("нет grid")
        return problems

    try:
        grid_w = int(grid.get("w"))
        grid_h = int(grid.get("h"))
    except (TypeError, ValueError):
        problems.append("grid.w/grid.h не числа")
        return problems

    if not (1 <= grid_w <= MAX_W and 1 <= grid_h <= MAX_H):
        problems.append(f"сетка {grid_w}x{grid_h} вне 1..{MAX_W}x{MAX_H}")

    frames = data.get("frames")
    if not isinstance(frames, list) or not frames:
        problems.append("нет frames")
        return problems

    for index, frame in enumerate(frames):
        if not isinstance(frame, dict):
            problems.append(f"кадр {index}: не объект")
            continue
        rows = frame.get("rows")
        if not isinstance(rows, list):
            problems.append(f"кадр {index}: rows не массив")
            continue
        if len(rows) > MAX_H:
            problems.append(f"кадр {index}: строк больше {MAX_H}")
        for line in rows:
            if not isinstance(line, str):
                problems.append(f"кадр {index}: строка не строка")
                continue
            if "\x1b" in line:
                problems.append(f"кадр {index}: ANSI в rows")
            if len(line) > grid_w:
                problems.append(f"кадр {index}: строка шире grid.w")
        try:
            duration = int(frame.get("d", 300))
        except (TypeError, ValueError):
            duration = -1
        if not (80 <= duration <= 1000):
            problems.append(f"кадр {index}: d вне 80..1000")
    return problems


def _frame_from_cel(data: dict, state: str) -> list[Frame]:
    """Превратить проверенный JSON в кадры. Ошибки => пустой список."""
    problems = validate_cel(data)
    if problems:
        return []

    grid = data["grid"]
    width = int(grid["w"])
    height = int(grid["h"])
    state_name = data.get("state") or state

    frames: list[Frame] = []
    for raw in data["frames"]:
        rows = tuple(str(line)[:width].ljust(width) for line in raw["rows"])
        rows = tuple(rows[:height]) + tuple(" " * width for _ in range(height - len(rows)))
        try:
            duration = int(raw.get("d", TIMINGS.get(state_name, 0.300) * 1000))
        except (TypeError, ValueError):
            duration = int(TIMINGS.get(state_name, 0.300) * 1000)
        duration = max(80, min(1000, duration))

        zones: list[tuple[int, int, int, int, str, str | None]] = []
        for zone in raw.get("fg", []) if isinstance(raw.get("fg"), list) else []:
            if not isinstance(zone, dict):
                continue
            token = zone.get("t")
            if not isinstance(token, str) or not token.strip():
                continue
            try:
                x = int(zone.get("x", 0))
                y = int(zone.get("y", 0))
                zw = int(zone.get("w", 0))
                zh = int(zone.get("h", 0))
            except (TypeError, ValueError):
                continue
            if zw <= 0 or zh <= 0:
                continue
            if x < 0 or y < 0 or x + zw > width or y + zh > height:
                continue
            bg = zone.get("bg")
            zones.append(
                (x, y, zw, zh, token.strip().upper(), str(bg).strip().upper() if bg else None)
            )

        frames.append(
            Frame(
                w=width,
                h=height,
                rows=rows,
                fg=tuple(zones),
                duration=duration,
                source="asset",
                baked_fx=False,
            )
        )
    return frames


def frames_for(kind: str, stage: str, state: str, root: Path | None = None) -> list[Frame]:
    """Кадры состояния: ассет, иначе встроенный fallback."""
    stage = stage if stage in STAGES else "baby"
    state = state if state in STATES else "idle"

    path = pet_dir(kind, root) / stage / f"{state}.cel.json"
    data = _read_json(path)
    if isinstance(data, dict):
        frames = _frame_from_cel(data, state)
        if frames:
            return frames
    return fallback_frames(stage, state)
