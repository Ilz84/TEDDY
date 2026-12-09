"""Послойный ASCII-рендер TEDDY (stdlib, без внешних зависимостей).

Композит строится строго снизу вверх::

    shadow → trail → body → fx

Движок умеет:

* определять тир терминала (truecolor / 256 / 16 / mono);
* переводить семантические токены палитры в ANSI;
* читать ``teddy-cel`` v1 из :mod:`teddy.assets`;
* перерисовывать только изменившиеся строки (diff, без мерцания);
* рисовать шлейф-ауру, «дышащую» тень и эффекты art-bible §6.

Цвета никогда не попадают в ``render_plain``: этот путь нужен для status,
паспорта и тестов.
"""

from __future__ import annotations

import math
import os
import sys
import time
from dataclasses import dataclass
from typing import Any, Iterable, TextIO

from . import assets

RESET = "\033[0m"

# Публичные алиасы для удобства тестов/превью.
STAGES = assets.STAGES
STATES = assets.STATES
TIMINGS = assets.TIMINGS
MIN_DELAY = assets.MIN_DELAY

# Имена 16 цветов -> ANSI SGR (fg). bg получается +10.
ANSI16: dict[str, int] = {
    "black": 30,
    "red": 31,
    "green": 32,
    "yellow": 33,
    "brown": 33,
    "blue": 34,
    "magenta": 35,
    "purple": 35,
    "cyan": 36,
    "white": 37,
    "bright black": 90,
    "bright_black": 90,
    "gray": 90,
    "grey": 90,
    "bright red": 91,
    "bright_red": 91,
    "bright green": 92,
    "bright_green": 92,
    "bright yellow": 93,
    "bright_yellow": 93,
    "bright blue": 94,
    "bright_blue": 94,
    "bright magenta": 95,
    "bright_magenta": 95,
    "bright cyan": 96,
    "bright_cyan": 96,
    "bright white": 97,
    "bright_white": 97,
}

# RGB-приближения стандартных 16 цветов (для nearest-редукции).
ANSI16_RGB: dict[int, tuple[int, int, int]] = {
    30: (0, 0, 0),
    31: (205, 49, 49),
    32: (13, 188, 121),
    33: (229, 229, 16),
    34: (36, 114, 200),
    35: (188, 63, 188),
    36: (17, 168, 205),
    37: (229, 229, 229),
    90: (102, 102, 102),
    91: (241, 76, 76),
    92: (35, 209, 139),
    93: (245, 245, 67),
    94: (59, 142, 234),
    95: (214, 112, 214),
    96: (41, 184, 219),
    97: (255, 255, 255),
}


# --- Цвет ---------------------------------------------------------------


def _clamp(value: float, low: int = 0, high: int = 255) -> int:
    return max(low, min(high, int(round(value))))


def _hex_to_rgb(value: str) -> tuple[int, int, int] | None:
    text = value.strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in text):
        return None
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def rgb_to_xterm(rgb: tuple[int, int, int]) -> int:
    """Ближайший индекс xterm-256 для RGB (куб 6×6×6)."""
    r, g, b = rgb
    levels = (0, 95, 135, 175, 215, 255)
    ri = min(range(6), key=lambda i: abs(levels[i] - r))
    gi = min(range(6), key=lambda i: abs(levels[i] - g))
    bi = min(range(6), key=lambda i: abs(levels[i] - b))
    return 16 + 36 * ri + 6 * gi + bi


def xterm_to_rgb(index: int) -> tuple[int, int, int]:
    """RGB для индекса xterm-256 (для редукции 256 → 16)."""
    index = max(0, min(255, int(index)))
    if index < 16:
        order = [30, 31, 32, 33, 34, 35, 36, 37, 90, 91, 92, 93, 94, 95, 96, 97]
        return ANSI16_RGB[order[index]]
    if index < 232:
        value = index - 16
        r, g, b = value // 36, (value % 36) // 6, value % 6
        levels = (0, 95, 135, 175, 215, 255)
        return levels[r], levels[g], levels[b]
    gray = 8 + (index - 232) * 10
    return gray, gray, gray


def rgb_to_ansi(rgb: tuple[int, int, int]) -> int:
    """Ближайший стандартный ANSI-цвет (код fg)."""
    r, g, b = rgb
    return min(
        ANSI16_RGB,
        key=lambda code: (ANSI16_RGB[code][0] - r) ** 2
        + (ANSI16_RGB[code][1] - g) ** 2
        + (ANSI16_RGB[code][2] - b) ** 2,
    )


def _ansi_from_name(name: str) -> int | None:
    key = " ".join(name.strip().lower().replace("_", " ").split())
    if key.isdigit():
        value = int(key)
        # Уже готовый SGR-код (30–37 / 90–97) или индекс 0–15.
        if 30 <= value <= 37 or 90 <= value <= 97:
            return value
        if 0 <= value <= 7:
            return 30 + value
        if 8 <= value <= 15:
            return 90 + (value - 8)
    return ANSI16.get(key)


def normalize_color(value: Any) -> dict[str, Any]:
    """Привести цвет из палитры к ``{rgb, xterm, ansi}``.

    Поддерживаются hex-строки, индексы 0–255, ANSI-имена и словари с
    ключами ``truecolor``/``hex``/``rgb``, ``256``/``xterm``, ``16``/``ansi``.
    Неизвестное значение = цвет не задан (дефолт терминала).
    """
    spec: dict[str, Any] = {"rgb": None, "xterm": None, "ansi": None}

    def take_rgb(raw: Any) -> None:
        if isinstance(raw, (list, tuple)) and len(raw) >= 3:
            try:
                spec["rgb"] = (
                    _clamp(raw[0]),
                    _clamp(raw[1]),
                    _clamp(raw[2]),
                )
            except (TypeError, ValueError):
                pass
        elif isinstance(raw, str):
            spec["rgb"] = _hex_to_rgb(raw)

    def take_xterm(raw: Any) -> None:
        try:
            number = int(raw)
        except (TypeError, ValueError):
            return
        if 0 <= number <= 255:
            spec["xterm"] = number

    def take_ansi(raw: Any) -> None:
        if isinstance(raw, int):
            if 30 <= raw <= 37 or 90 <= raw <= 97:
                spec["ansi"] = raw
            elif 0 <= raw <= 7:
                spec["ansi"] = 30 + raw
            elif 8 <= raw <= 15:
                spec["ansi"] = 90 + (raw - 8)
            elif raw in ANSI16_RGB:
                spec["ansi"] = raw
        elif isinstance(raw, str):
            spec["ansi"] = _ansi_from_name(raw)

    if isinstance(value, dict):
        lowered = {str(key).lower(): item for key, item in value.items()}
        for key in ("truecolor", "hex", "rgb", "rgb24", "color"):
            if key in lowered:
                take_rgb(lowered[key])
                if spec["rgb"]:
                    break
        for key in ("256", "x256", "xterm", "xterm256", "ansi256"):
            if key in lowered:
                take_xterm(lowered[key])
                break
        for key in ("16", "ansi16", "ansi", "name"):
            if key in lowered:
                take_ansi(lowered[key])
                break
    elif isinstance(value, (list, tuple)):
        if (
            value
            and isinstance(value[0], str)
            and value[0].strip().startswith("#")
            and len(value) >= 2
        ):
            # Формат [truecolor, 256, 16] из таблиц направлений.
            take_rgb(value[0])
            take_xterm(value[1])
            if len(value) >= 3:
                take_ansi(value[2])
        else:
            take_rgb(value)
    elif isinstance(value, int):
        take_xterm(value)
    elif isinstance(value, str):
        text = value.strip()
        if text.startswith("#"):
            take_rgb(text)
        elif len(text) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in text):
            take_rgb(text)
        elif text.isdigit():
            take_xterm(text)
        else:
            take_ansi(text)

    rgb = spec["rgb"]
    if rgb is not None:
        if spec["xterm"] is None:
            spec["xterm"] = rgb_to_xterm(rgb)
        if spec["ansi"] is None:
            spec["ansi"] = rgb_to_ansi(rgb)
    elif spec["xterm"] is not None:
        spec["rgb"] = xterm_to_rgb(spec["xterm"])
        if spec["ansi"] is None:
            spec["ansi"] = rgb_to_ansi(spec["rgb"])
    elif spec["ansi"] is not None:
        spec["rgb"] = ANSI16_RGB.get(spec["ansi"])
    return spec


def normalize_palette(raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
    palette: dict[str, dict[str, Any]] = {}
    if not isinstance(raw, dict):
        return palette
    for token, value in raw.items():
        if isinstance(token, str):
            palette[token.strip().upper()] = normalize_color(value)
    return palette


def _sgr(spec: dict[str, Any] | None, tier: str, bg: bool = False) -> str:
    if not spec or tier == "mono":
        return ""
    base = 48 if bg else 38
    if tier == "truecolor" and spec.get("rgb"):
        r, g, b = spec["rgb"]
        return f"\033[{base};2;{r};{g};{b}m"
    if tier in ("truecolor", "256") and spec.get("xterm") is not None:
        return f"\033[{base};5;{spec['xterm']}m"
    code = spec.get("ansi")
    if code is None and spec.get("rgb"):
        code = rgb_to_ansi(spec["rgb"])
    if code is None:
        return ""
    return f"\033[{int(code) + (10 if bg else 0)}m"


def detect_tier(stream: TextIO | None = None) -> str:
    """Определить тир терминала по переменным окружения и tty.

    Переопределение для отладки/превью: ``TEDDY_COLOR=mono|16|256|truecolor``;
    ``plain|none|off`` — синонимы ``mono``. Если ``TEDDY_COLOR`` не задан,
    наличие ``NO_COLOR`` даёт ``mono``.
    """
    override = (os.environ.get("TEDDY_COLOR") or "").strip().lower()
    if override:
        aliases = {
            "24bit": "truecolor",
            "24-bit": "truecolor",
            "true": "truecolor",
            "none": "mono",
            "plain": "mono",
            "off": "mono",
        }
        override = aliases.get(override, override)
        if override in {"truecolor", "256", "16", "mono"}:
            return override

    # NO_COLOR отключает цвет, если явного TEDDY_COLOR не было.
    if "NO_COLOR" in os.environ:
        return "mono"

    out = stream if stream is not None else sys.stdout
    try:
        is_tty = bool(out.isatty())
    except (AttributeError, ValueError):
        is_tty = False
    if not is_tty:
        return "mono"

    colorterm = (os.environ.get("COLORTERM") or "").strip().lower()
    if "truecolor" in colorterm or "24bit" in colorterm:
        return "truecolor"
    term = (os.environ.get("TERM") or "").strip().lower()
    if term == "dumb" and not colorterm:
        return "mono"
    if "256color" in term:
        return "256"
    return "16"


# --- Сетка --------------------------------------------------------------


@dataclass
class Cell:
    char: str = " "
    fg: str | None = None
    bg: str | None = None


class Canvas:
    """Сетка ячеек (символ + fg-токен + bg-токен)."""

    def __init__(self, width: int, height: int) -> None:
        self.w = max(1, int(width))
        self.h = max(1, int(height))
        self.grid = [[Cell() for _ in range(self.w)] for _ in range(self.h)]

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.w and 0 <= y < self.h

    def is_blank(self, x: int, y: int) -> bool:
        return self.in_bounds(x, y) and self.grid[y][x].char == " "

    def set(
        self,
        x: int,
        y: int,
        char: str,
        fg: str | None = None,
        bg: str | None = None,
    ) -> None:
        if not char or not self.in_bounds(x, y):
            return
        self.grid[y][x] = Cell(str(char)[0], fg, bg)

    def set_if_blank(
        self,
        x: int,
        y: int,
        char: str,
        fg: str | None = None,
        bg: str | None = None,
    ) -> bool:
        if self.is_blank(x, y):
            self.set(x, y, char, fg, bg)
            return True
        return False

    def draw_text(
        self,
        x: int,
        y: int,
        text: str,
        fg: str | None = None,
        bg: str | None = None,
    ) -> None:
        for offset, char in enumerate(text):
            if char != " ":
                self.set(x + offset, y, char, fg, bg)

    def draw_rows(
        self,
        rows: Iterable[str],
        zones: Iterable[tuple[int, int, int, int, str, str | None]] = (),
        width: int | None = None,
        height: int | None = None,
        y_offset: int = 0,
    ) -> None:
        """Нарисовать тело и раскрасить прямоугольные зоны fg/bg."""
        width = self.w if width is None else min(width, self.w)
        height = self.h if height is None else min(height, self.h)
        fg_map: dict[tuple[int, int], tuple[str, str | None]] = {}
        for x, y, zw, zh, token, bg in zones:
            for yy in range(y, y + zh):
                for xx in range(x, x + zw):
                    fg_map[(xx, yy + y_offset)] = (token, bg)

        for y, row in enumerate(list(rows)[:height]):
            yy = y + y_offset
            if yy >= self.h:
                break
            for x, char in enumerate(str(row)[:width]):
                if char == " ":
                    continue
                token, bg = fg_map.get((x, yy), (None, None))
                self.set(x, yy, char, token, bg)

    def body_cells(self) -> set[tuple[int, int]]:
        return {
            (x, y)
            for y, row in enumerate(self.grid)
            for x, cell in enumerate(row)
            if cell.char != " "
        }

    def bbox(self) -> tuple[int, int, int, int] | None:
        xs: list[int] = []
        ys: list[int] = []
        for y, row in enumerate(self.grid):
            for x, cell in enumerate(row):
                if cell.char != " ":
                    xs.append(x)
                    ys.append(y)
        if not xs:
            return None
        return min(xs), min(ys), max(xs), max(ys)

    def plain_lines(self, rstrip: bool = True) -> list[str]:
        lines = ["".join(cell.char for cell in row) for row in self.grid]
        return [line.rstrip() for line in lines] if rstrip else lines

    def ansi_lines(
        self,
        palette: dict[str, dict[str, Any]],
        tier: str,
    ) -> list[str]:
        if tier == "mono":
            return self.plain_lines()

        lines: list[str] = []
        for row in self.grid:
            chunks: list[str] = []
            active: tuple[str, str] | None = None
            for cell in row:
                fg = _sgr(palette.get(cell.fg or ""), tier, bg=False)
                bg = _sgr(palette.get(cell.bg or ""), tier, bg=True)
                if (fg, bg) != active:
                    if active is not None:
                        chunks.append(RESET)
                    chunks.append(fg)
                    chunks.append(bg)
                    active = (fg, bg)
                chunks.append(cell.char)
            if active is not None:
                chunks.append(RESET)
            lines.append("".join(chunks))
        return lines


# --- Шлейф --------------------------------------------------------------


class Trail:
    """Ring buffer освобождённых ячеек тела (trail-shadow-spec §1)."""

    def __init__(
        self,
        stage: str = "baby",
        tier: str = "mono",
        meta: dict | None = None,
    ) -> None:
        cfg = meta.get("trail") if isinstance(meta, dict) else None
        cfg = cfg if isinstance(cfg, dict) else {}

        self.life = max(1, _as_int(cfg.get("life"), 6))
        default_stride = 1 if stage == "baby" else 2
        self.stride = max(
            1,
            _as_int(_stage_value(cfg.get("spawn_stride"), stage, default_stride), default_stride),
        )
        self.max_cells = max(1, _as_int(cfg.get("max_cells"), 64))
        mode = cfg.get("mode")
        if mode not in {"density", "color", "dither", "both"}:
            mode = "dither" if tier in {"16", "mono"} else "density"
        self.mode = mode
        self.cells: dict[tuple[int, int], int] = {}
        self.prev_body: set[tuple[int, int]] | None = None
        self.last_state: str | None = None
        self.tick = 0

    def clear(self) -> None:
        self.cells.clear()

    def update(
        self,
        body: set[tuple[int, int]],
        state: str,
        tick: int = 0,
        seed: Iterable[tuple[int, int]] | None = None,
        spawn_born: bool = True,
    ) -> None:
        self.tick = tick
        if state == "error":
            self.clear()
            self.prev_body = set(body)
            self.last_state = state
            return

        if state == "success":
            # Не тащим облако из tool/levelup: успех — короткий выдох.
            self.clear()

        state_changed = self.last_state is not None and state != self.last_state
        should_spawn = (
            spawn_born
            and self.prev_body is not None
            and state not in {"idle", "error"}
            and (state in {"tool", "levelup"} or state_changed)
        )

        if should_spawn:
            born = self.prev_body - set(body) if self.prev_body else set()
            if state == "success":
                # «выдох» у ног: не облако, максимум 3 клетки в нижней части.
                born = set(sorted(born, key=lambda point: (-point[1], point[0]))[:3])
            ordered = sorted(born)[:: self.stride]
            for point in ordered:
                if len(self.cells) >= self.max_cells:
                    break
                self.cells[point] = 0

        # Контролируемый «столб» под прыжком levelup: без диффузного шума.
        for point in seed or ():
            if len(self.cells) >= self.max_cells:
                break
            self.cells[point] = 0

        for point in list(self.cells):
            self.cells[point] += 1
            if self.cells[point] >= self.life:
                del self.cells[point]

        # success — короткий «выдох» у ног, а не облако от прошлой анимации.
        limit = 3 if state == "success" else self.max_cells
        while len(self.cells) > limit:
            oldest = max(self.cells, key=lambda point: self.cells[point])
            del self.cells[oldest]

        self.prev_body = set(body)
        self.last_state = state

    def draw(self, canvas: Canvas, blocked: set[tuple[int, int]] | None = None) -> None:
        blocked = blocked or set()
        for (x, y), age in self.cells.items():
            if (x, y) in blocked or not canvas.in_bounds(x, y):
                continue

            if self.mode == "dither":
                if age <= 1:
                    char, token = "▒", "AURA"
                elif age <= 3:
                    if (x + y + self.tick) % 2:
                        continue
                    char, token = "░", "SHADOW"
                elif age <= 5:
                    if (x + y) % 2:
                        continue
                    char, token = "·", "SHADOW"
                else:
                    continue
            elif self.mode == "color":
                char = "░"
                token = "ACCENT" if age <= 1 else ("AURA" if age <= 3 else "SHADOW")
            else:
                if age <= 1:
                    char, token = "▓", "ACCENT"
                elif age <= 3:
                    char, token = "▒", "AURA"
                elif age <= 5:
                    char, token = "░", "SHADOW"
                else:
                    continue
            # trail рисуется поверх shadow (порядок композита), но не поверх body:
            # координаты занятого тела уже отфильтрованы через blocked.
            canvas.set(x, y, char, token)


# --- Движок -------------------------------------------------------------


def _as_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _stage_value(value: Any, stage: str, default: Any) -> Any:
    if value is None:
        return default
    if isinstance(value, dict):
        return value.get(stage, default)
    return value


class Engine:
    """Полный движок: ассеты, палитра, слои, diff-вывод."""

    WIDTH_BY_STAGE = {"baby": 5, "teen": 7, "cryptic": 9}
    AMP_BY_STAGE = {"baby": 0, "teen": 1, "cryptic": 2}
    PERIOD_BY_STAGE = {"teen": 1.6, "cryptic": 2.6}
    PHASE_BY_STAGE = {"teen": 0.0, "cryptic": math.pi / 2}

    def __init__(
        self,
        kind: str = "bear",
        stage: str = "baby",
        tier: str | None = None,
        root: Any = None,
        use_trail: bool = True,
        use_shadow: bool = True,
        use_fx: bool = True,
    ) -> None:
        self.kind = kind
        self.stage = stage if stage in assets.STAGES else "baby"
        self.root = root
        self.tier = tier if tier in {"truecolor", "256", "16", "mono"} else detect_tier()
        self.meta = assets.load_meta(self.kind, self.root)
        self.palette = normalize_palette(
            assets.load_palette(self.kind, self.root, self.stage)
        )

        self.use_trail = use_trail
        self.use_shadow = use_shadow
        self.use_fx = use_fx

        self.fx_rules = self._extract_fx_rules()
        self._merge_fx_palette()
        self.fallback_map = self._extract_fallback_map()
        self.use_ascii_fallback = (os.environ.get("TEDDY_FALLBACK") or "").strip().lower() in {
            "1",
            "true",
            "on",
            "yes",
            "ascii",
        }

        self.trail = Trail(self.stage, self.tier, {"trail": self._trail_cfg()})
        self.screen = Screen()
        self.tick = 0
        self.elapsed = 0.0
        self.expression: dict | None = None
        self._frames: dict[str, list[assets.Frame]] = {}

    # -- параметры из meta.json -----------------------------------------

    def _extract_fx_rules(self) -> dict:
        fx = self.meta.get("fx") if isinstance(self.meta, dict) else None
        if isinstance(fx, dict) and isinstance(fx.get("rules"), dict):
            return fx["rules"]
        return {}

    def _merge_fx_palette(self) -> None:
        fx = self.meta.get("fx") if isinstance(self.meta, dict) else None
        palette = fx.get("palette") if isinstance(fx, dict) else None
        if isinstance(palette, dict):
            for name, spec in palette.items():
                if isinstance(name, str) and name.strip():
                    self.palette[name.strip().upper()] = normalize_color(spec)

    def _extract_fallback_map(self) -> dict[str, str]:
        fallback = self.meta.get("fallback") if isinstance(self.meta, dict) else None
        mapping = fallback.get("map") if isinstance(fallback, dict) else None
        if not isinstance(mapping, dict):
            return {}
        result: dict[str, str] = {}
        for source, target in mapping.items():
            if isinstance(source, str) and source and isinstance(target, str) and target:
                result[source] = target
        return result

    def _trail_cfg(self) -> dict:
        cfg = self.meta.get("trail") if isinstance(self.meta, dict) else None
        if isinstance(cfg, dict):
            return cfg
        cfg = self.fx_rules.get("trail")
        return cfg if isinstance(cfg, dict) else {}

    def _shadow_cfg(self) -> dict:
        cfg = self.meta.get("shadow") if isinstance(self.meta, dict) else None
        if isinstance(cfg, dict):
            return cfg
        cfg = self.fx_rules.get("shadow")
        return cfg if isinstance(cfg, dict) else {}

    @staticmethod
    def _normalize_fx_cfg(state: str, raw: dict) -> dict:
        cfg = dict(raw)
        chars = cfg.get("chars")
        if isinstance(chars, list):
            values = [str(item) for item in chars if isinstance(item, str) and item]
            if state == "think":
                if values:
                    cfg.setdefault("question", values[0])
                cfg.setdefault("tail", values[1] if len(values) > 1 else "╱")
            elif state == "tool":
                if values:
                    cfg.setdefault("bracket", values[0])
                cfg.setdefault("spark", values[1] if len(values) > 1 else "✦")
            elif state == "success":
                if values:
                    cfg.setdefault("star", values[0])
                cfg.setdefault("small", values[1] if len(values) > 1 else "✧")
            elif state == "error":
                if values:
                    cfg.setdefault("question", values[0])
                cfg.setdefault("exclamation", values[1] if len(values) > 1 else "!")
                if len(values) > 2:
                    cfg.setdefault("noise", values[2:])
            elif state == "levelup":
                if values:
                    cfg.setdefault("slash", values[0])
                cfg.setdefault("star", values[1] if len(values) > 1 else "✦")
                cfg.setdefault("right_slash", values[2] if len(values) > 2 else "/")
                cfg.setdefault("small", values[3] if len(values) > 3 else "✧")

        check = cfg.get("check")
        if isinstance(check, dict):
            if isinstance(check.get("char"), str) and check["char"]:
                cfg["check"] = check["char"]
            if isinstance(check.get("token"), str) and check["token"]:
                cfg.setdefault("check_token", check["token"])
        return cfg

    # -- кадры ----------------------------------------------------------

    def frames(self, state: str) -> list[assets.Frame]:
        state = state if state in assets.STATES else "idle"
        if state not in self._frames:
            self._frames[state] = assets.frames_for(
                self.kind, self.stage, state, self.root
            )
        return self._frames[state]

    def frame(self, state: str = "idle", index: int = 0) -> assets.Frame:
        frames = self.frames(state)
        if not frames:
            frames = assets.fallback_frames(self.stage, state)
            self._frames[state] = frames
        return frames[index % len(frames)]

    def delay_for(self, state: str, frame: assets.Frame | None = None) -> float:
        timings = self.meta.get("timings") if isinstance(self.meta, dict) else None
        override = timings.get(state) if isinstance(timings, dict) else None
        if isinstance(override, (int, float)):
            delay = float(override)
            if delay > 10:  # допускаем как миллисекунды, так и секунды
                delay /= 1000.0
        elif frame is not None:
            delay = frame.duration / 1000.0
        else:
            delay = assets.TIMINGS.get(state, 0.300)
        return max(assets.MIN_DELAY, float(delay))

    # -- композит -------------------------------------------------------

    def _shadow_gap(self) -> int:
        """Зазор между телом и тенью (cryptic отрывается, направление C)."""
        cfg = self._shadow_cfg()
        gap = cfg.get("gap")
        if gap is None:
            gap = _stage_value(cfg.get("offset_y"), self.stage, None)
        if gap is None:
            gap = 1 if self.stage == "cryptic" else 0
        return max(0, _as_int(gap, 0))

    def _canvas_size(self, frame: assets.Frame) -> tuple[int, int, int | None]:
        """Ширина, высота без верхнего паддинга и относительная строка тени.

        Body-ассеты занимают все строки кадра. Тень получает отдельную строку
        ПОД телом; для cryptic между телом и тенью остаётся зазор.
        """
        width = min(frame.w, assets.MAX_W)
        body_h = min(frame.h, assets.MAX_H)

        # Ассеты могут быть плотно обрезаны по телу. Даём слою fx немного
        # места справа (в пределах безопасной зоны 20 колонок), иначе
        # вопросы/искры/звёзды просто некуда нарисовать.
        if self.use_fx and not frame.baked_fx:
            used_right = max(
                (
                    x
                    for row in frame.rows[:body_h]
                    for x, char in enumerate(str(row)[:width])
                    if char != " "
                ),
                default=width - 1,
            )
            width = min(assets.MAX_W, max(width, used_right + 7))

        if not self.use_shadow:
            return width, body_h, None

        content_bottom = -1
        for y, row in enumerate(frame.rows[:body_h]):
            if any(char != " " for char in str(row)[:width]):
                content_bottom = y
        if content_bottom < 0:
            content_bottom = body_h - 1

        shadow_row = content_bottom + self._shadow_gap() + 1
        if shadow_row >= assets.MAX_H:
            return width, body_h, None
        return width, max(body_h, shadow_row + 1), shadow_row

    def _levelup_bob(self, state: str, index: int) -> int:
        if state != "levelup":
            return 0
        # присед → прыжок на 2 строки → приземление
        return (0, 0, -1, -2, -1, 0)[index % 6]

    def compose(
        self,
        state: str = "idle",
        index: int = 0,
        advance: bool = True,
    ) -> Canvas:
        frame = self.frame(state, index)
        width, base_height, shadow_row = self._canvas_size(frame)
        animated = not frame.baked_fx

        # Верхний паддинг — место для `?`, звёзд и короны levelup. Levelup
        # может занять до 10 строк целиком (полноэкранный момент).
        top_pad = 0
        if animated and self.use_fx:
            stage_max = {"baby": 6, "teen": 8, "cryptic": 10}.get(
                self.stage, assets.MAX_H
            )
            limit = assets.MAX_H if state == "levelup" else stage_max
            wanted = 2 if state == "levelup" else 0
            room = min(limit, assets.MAX_H) - base_height
            top_pad = max(0, min(wanted, room))

        bob = self._levelup_bob(state, index) if animated and self.use_fx else 0
        body_y = max(0, top_pad + bob)
        height = top_pad + base_height
        canvas = Canvas(width, height)

        body_cells = {
            (x, y + body_y)
            for y, row in enumerate(frame.rows[: frame.h])
            for x, char in enumerate(row[:width])
            if char != " "
        }
        # В fallback эффекты нарисованы прямо в кадре. Для центра тени их
        # игнорируем, иначе звезда справа уводит тень от тела.
        shadow_cells = body_cells
        if frame.baked_fx:
            fx_chars = set("?*![]=✦✧╱")
            shadow_cells = {
                (x, y + body_y)
                for y, row in enumerate(frame.rows[: frame.h])
                for x, char in enumerate(row[:width])
                if char != " " and char not in fx_chars
            }
        bbox = self._bbox_from_cells(shadow_cells or body_cells, width, height)

        if self.use_shadow and shadow_row is not None:
            self._draw_shadow(
                canvas,
                body_cells,
                bbox,
                state,
                index,
                y=top_pad + shadow_row,
            )

        if self.use_trail:
            seed: set[tuple[int, int]] = set()
            if state == "levelup":
                center = max(0, min(width - 1, (bbox[0] + bbox[2]) // 2))
                body_bottom = max((point[1] for point in body_cells), default=0)
                limit_y = (
                    top_pad + shadow_row
                    if shadow_row is not None
                    else canvas.h - 1
                )
                for yy in range(body_bottom + 1, min(limit_y, body_bottom + 3)):
                    seed.add((center, yy))
                if not seed:
                    seed.add((center, min(canvas.h - 1, body_bottom + 1)))
            self.trail.update(
                body_cells,
                state,
                self.tick,
                seed=seed,
                spawn_born=state != "levelup",
            )
            # Не пускаем «фантом» в дырки силуэта: аура живёт вокруг тела,
            # а не на лице. Это же даёт чистый столб шлейфа под прыжком.
            trail_blocked = set(body_cells)
            left, top, right, bottom = bbox
            for yy in range(max(0, top), min(canvas.h, bottom + 1)):
                for xx in range(max(0, left), min(canvas.w, right + 1)):
                    trail_blocked.add((xx, yy))
            self.trail.draw(canvas, blocked=trail_blocked)

        canvas.draw_rows(
            frame.rows,
            frame.fg,
            width=width,
            height=min(frame.h, max(0, height - body_y)),
            y_offset=body_y,
        )

        if self.use_fx and not frame.baked_fx:
            self._draw_fx(canvas, body_cells, bbox, state, index)

        if self.use_fx and self.expression:
            self._draw_expression(canvas, frame, body_cells, bbox, index, body_y)

        if self.use_ascii_fallback and self.fallback_map:
            for row in canvas.grid:
                for cell in row:
                    cell.char = self.fallback_map.get(cell.char, cell.char)

        if advance:
            self.tick += 1
            self.elapsed += self.delay_for(state, frame)

        return canvas

    @staticmethod
    def _bbox_from_cells(
        cells: set[tuple[int, int]], width: int, height: int
    ) -> tuple[int, int, int, int]:
        if not cells:
            return width // 2, height // 2, width // 2, height // 2
        xs = [point[0] for point in cells]
        ys = [point[1] for point in cells]
        return min(xs), min(ys), max(xs), max(ys)

    # -- тень -----------------------------------------------------------

    def _draw_shadow(
        self,
        canvas: Canvas,
        body: set[tuple[int, int]],
        bbox: tuple[int, int, int, int],
        state: str,
        index: int,
        y: int,
    ) -> None:
        cfg = self._shadow_cfg()
        base = _as_int(
            _stage_value(
                cfg.get("widths", cfg.get("width")),
                self.stage,
                self.WIDTH_BY_STAGE.get(self.stage, 5),
            ),
            self.WIDTH_BY_STAGE.get(self.stage, 5),
        )
        dx = _as_int(_stage_value(cfg.get("dx"), self.stage, 1), 1)

        amp = _as_int(
            _stage_value(
                cfg.get("amplitude"),
                self.stage,
                self.AMP_BY_STAGE.get(self.stage, 0),
            ),
            self.AMP_BY_STAGE.get(self.stage, 0),
        )
        period = _as_float(
            _stage_value(
                cfg.get("period"),
                self.stage,
                self.PERIOD_BY_STAGE.get(self.stage, 0.0),
            ),
            self.PERIOD_BY_STAGE.get(self.stage, 0.0),
        )
        phase = self.PHASE_BY_STAGE.get(self.stage, 0.0)
        if period > 0 and amp:
            width = base + amp * math.sin(2 * math.pi * self.elapsed / period + phase)
        else:
            width = float(base)
        shadow_width = max(1, min(canvas.w, int(round(width))))

        char = str(cfg.get("char") or "░")
        token = str(cfg.get("token") or "SHADOW").strip().upper() or "SHADOW"
        if state == "levelup":
            shadow_width = max(1, shadow_width - 2)
            if self.tier != "mono":
                char = "·"

        center = (bbox[0] + bbox[2]) // 2
        x0 = center + dx - shadow_width // 2
        x0 = max(0, min(canvas.w - shadow_width, x0))

        ripple = (
            self.stage == "cryptic"
            and period > 0
            and (self.tick // 3) % 2 == 1
        )
        step = 2 if ripple else 1
        for x in range(x0, x0 + shadow_width, step):
            if 0 <= y < canvas.h and 0 <= x < canvas.w:
                canvas.set_if_blank(x, y, char, token)

    # -- эффекты --------------------------------------------------------

    def _fx_cfg(self, state: str) -> dict:
        fx = self.meta.get("fx") if isinstance(self.meta, dict) else None
        if not isinstance(fx, dict):
            fx = self.meta.get("effects") if isinstance(self.meta, dict) else None
        if isinstance(fx, dict):
            cfg = fx.get(state)
            if isinstance(cfg, dict):
                return self._normalize_fx_cfg(state, cfg)
            rules = fx.get("rules")
            if isinstance(rules, dict) and isinstance(rules.get(state), dict):
                return self._normalize_fx_cfg(state, rules[state])

        states = self.meta.get("states") if isinstance(self.meta, dict) else None
        if isinstance(states, dict) and isinstance(states.get(state), dict):
            cfg = states[state].get("fx")
            if isinstance(cfg, dict):
                return self._normalize_fx_cfg(state, cfg)

        stages = self.meta.get("stages") if isinstance(self.meta, dict) else None
        if isinstance(stages, dict) and isinstance(stages.get(self.stage), dict):
            cfg = stages[self.stage].get("fx")
            if isinstance(cfg, dict):
                return self._normalize_fx_cfg(state, cfg)
        return {}

    def _draw_fx(
        self,
        canvas: Canvas,
        body: set[tuple[int, int]],
        bbox: tuple[int, int, int, int],
        state: str,
        index: int,
    ) -> None:
        left, top, right, _bottom = bbox
        cfg = self._fx_cfg(state)

        def glyph(key: str, default: str) -> str:
            value = cfg.get(key)
            return str(value) if isinstance(value, str) and value else default

        def token(key: str, default: str) -> str:
            value = cfg.get(key)
            if isinstance(value, str):
                candidate = value.strip().upper()
                if candidate in self.palette:
                    return candidate
            return default

        has_meta_token = isinstance(cfg.get("token"), str)
        main_token = token("token", "AURA")
        tail_token = token("tail_token", main_token if has_meta_token else "ACCENT")
        bracket_token = token("bracket_token", main_token if has_meta_token else "ACCENT")
        spark_token = token("spark_token", main_token if has_meta_token else "AURA")
        check_token = token("check_token", main_token if has_meta_token else "ACCENT")
        noise_token = token("noise_token", main_token if has_meta_token else "SHADOW")
        garland_token = token("garland_token", main_token if has_meta_token else "AURA")

        def free(x: int, y: int, value: str) -> bool:
            for offset, char in enumerate(value):
                if char == " ":
                    continue
                xx = x + offset
                if not canvas.in_bounds(xx, y):
                    return False
                if (xx, y) in body or not canvas.is_blank(xx, y):
                    return False
                # Не рисуем эффект в «дырках» внутри силуэта: только снаружи
                # bbox, чтобы искра не оказалась на лице.
                if left <= xx <= right and top <= y <= _bottom:
                    return False
            return True

        def place(
            value: str,
            candidates: Iterable[tuple[int, int]],
            token: str = "AURA",
        ) -> tuple[int, int] | None:
            for x, y in candidates:
                if free(x, y, value):
                    canvas.draw_text(x, y, value, token)
                    return x, y
            return None

        if state == "think":
            question = glyph("question", "?")
            tail = glyph("tail", "╱")
            life = max(1, _as_int(cfg.get("life"), 3))
            rise = max(1, _as_int(cfg.get("rise"), 1))
            # Всплываем по правому полю кадра; если сверху есть паддинг,
            # поднимаемся ещё на клетку.
            start_y = max(0, min(canvas.h - 1, top + 2))
            y = max(0, start_y - (index % life) * rise)
            spot = place(
                question,
                (
                    (right + 2, y),
                    (right + 1, y),
                    (left - 2, y),
                    (right + 2, top),
                    (left - 2, top),
                ),
                main_token,
            )
            if spot:
                qx, qy = spot
                place(tail, ((qx - 1, qy + 1), (qx + 1, qy + 1), (qx, qy + 1)), tail_token)

        elif state == "tool":
            bracket = glyph("bracket", "[=]")
            spark = glyph("spark", "✦")
            spot = place(
                bracket,
                (
                    (right + 2, top),
                    (right + 1, top),
                    (left - len(bracket) - 1, top),
                    (0, top),
                    (canvas.w - len(bracket), top),
                    (right + 2, top + 1),
                ),
                bracket_token,
            )
            if index % 3 == 0:
                offsets = [(-1, -1), (1, -1), (-2, 0), (2, 0), (1, 1)]
                start = (self.tick + left) % len(offsets)
                ordered = offsets[start:] + offsets[:start]
                candidates = [(right + ox, top + oy) for ox, oy in ordered]
                candidates += [(left + ox, top + oy) for ox, oy in ordered]
                place(spark, candidates, spark_token)

        elif state == "success":
            if index >= 2:
                return
            star = glyph("star", "✦")
            small = glyph("small", "✧")
            check = glyph("check", "*")
            place(
                star,
                (
                    (left - 1, top - 1),
                    (right + 1, top - 1),
                    (left, top - 1),
                    (left - 1, top),
                    (right + 1, top),
                    (0, top),
                    (canvas.w - 1, top),
                ),
                main_token,
            )
            place(
                small,
                ((right + 1, top - 1), (left - 1, top - 1), (right + 1, top)),
                main_token,
            )
            if index >= 1:
                place(
                    check,
                    ((right + 2, top), (right + 1, top), (left - 2, top)),
                    check_token,
                )

        elif state == "error":
            question = glyph("question", "?")
            exclaim = glyph("exclamation", "!")
            mark = question if index == 0 else exclaim
            jitter = ((self.tick + index) % 3) - 1
            place(
                mark,
                (
                    (right + 2 + jitter, top),
                    (right + 1 + jitter, top),
                    (left - 2 + jitter, top),
                    (right + 2 + jitter, top + 1),
                ),
                main_token,
            )
            if index == 0:
                noise = cfg.get("noise")
                if not isinstance(noise, list) or not noise:
                    noise = ["░", "▒", "░"]
                for (ox, oy), char in zip(((-2, 1), (2, 1), (1, 2)), noise[:3]):
                    place(char, ((right + ox, top + oy),), noise_token)

        elif state == "levelup":
            slash = glyph("slash", "\\")
            star = glyph("star", "✦")
            small = glyph("small", "✧")
            right_slash = glyph("right_slash", "/")
            center = (left + right) // 2
            crown = f"{slash} {star} {right_slash}"
            y = top - 1
            spot = place(
                crown,
                (
                    (center - 2, y),
                    (right + 2, top),
                    (left - len(crown) - 1, top),
                    (0, top),
                ),
                main_token,
            )
            if spot:
                place(
                    small,
                    ((spot[0] + 2, spot[1] - 1), (center, y - 1)),
                    main_token,
                )
            column_x = right + 2
            if column_x >= canvas.w:
                column_x = left - 2
            garland = cfg.get("garland")
            if not isinstance(garland, list) or not garland:
                garland = [star]
            for step in range(min(index + 1, 5)):
                char = garland[step % len(garland)]
                if not isinstance(char, str) or not char:
                    char = star
                place(
                    char,
                    (
                        (column_x, canvas.h - 1 - step),
                        (column_x + 1, canvas.h - 1 - step),
                        (0, canvas.h - 1 - step),
                        (canvas.w - 1, canvas.h - 1 - step),
                    ),
                    garland_token,
                )

    # -- вывод ----------------------------------------------------------

    def render_lines(self, canvas: Canvas, tier: str | None = None) -> list[str]:
        return canvas.ansi_lines(self.palette, tier or self.tier)

    def play(
        self,
        state: str = "idle",
        cycles: int = 1,
        stream: TextIO | None = None,
    ) -> None:
        """Проиграть состояние с diff-перерисовкой. Требует tty/force."""
        frames = self.frames(state)
        if not frames:
            return
        out = stream if stream is not None else sys.stdout
        _enable_ansi()
        # Каждый вызов play — отдельный блок вывода: не двигаем курсор
        # вверх за пределы собственной анимации (там может быть текст).
        self.screen.reset()
        shot_steps = {
            "think": 3,
            "tool": 6,
            "success": 3,
            "error": 3,
            "levelup": 6,
        }
        one_shot = state != "idle"
        steps = shot_steps.get(state, max(1, len(frames))) if one_shot else len(frames)

        try:
            for _cycle in range(max(1, int(cycles))):
                for step in range(steps):
                    frame = frames[0] if one_shot else frames[step % len(frames)]
                    # У статических состояний один ассет-кадр; прогресс fx
                    # задаётся процедурным шагом, а не номером кадра.
                    canvas = self.compose(state, step, advance=True)
                    self.screen.draw(self.render_lines(canvas), out)
                    time.sleep(self.delay_for(state, frame))

            if one_shot:
                idle_frames = self.frames("idle")
                if idle_frames:
                    canvas = self.compose("idle", 0, advance=True)
                    self.screen.draw(self.render_lines(canvas), out)
                    time.sleep(self.delay_for("idle", idle_frames[0]))
        except (OSError, ValueError):
            return
        finally:
            try:
                out.write(RESET)
                out.flush()
            except (OSError, ValueError):
                pass

    # -- живые выражения (Pass 5) ----------------------------------------

    EXPRESSIONS = ("smile", "wink", "ears", "blink")
    # шагов анимации за один цикл каждого выражения
    _EXPR_STEPS_PER_CYCLE = {"smile": 2, "wink": 2, "blink": 3, "ears": 2}
    # закрытый глаз: ◡ — тот же класс ширины, что и ◉, не ломает сетку
    # (◉ U+25C9 / ◡ U+25E1 оба Ambiguous East Asian Width), в fallback_map
    # уже есть "◡" -> "v".
    _EYE_CLOSED = "◡"
    # внешние марки — только символы, уже используемые в арте (art-bible)
    _SMILE_PHASES = ("✧", "✦")
    _EARS_PHASES = ("⌒", "˙")
    _WINK_SPARK = "✧"
    _EXPR_TOKEN = "SPARK"

    def set_expression(
        self,
        name: str,
        times: int = 1,
        side: str | None = None,
    ) -> None:
        """Запомнить выражение-оверлей; неизвестное имя сбрасывает его."""
        if name not in self.EXPRESSIONS:
            self.expression = None
            return
        try:
            times = int(times)
        except (TypeError, ValueError):
            times = 1
        self.expression = {
            "name": name,
            "times": max(1, min(3, times)),
            "side": side if side in ("left", "right") else None,
        }

    def clear_expression(self) -> None:
        """Убрать выражение-оверлей."""
        self.expression = None

    def _eye_cells(
        self,
        canvas: Canvas,
        frame: assets.Frame,
        body_y: int,
    ) -> list[tuple[int, int]]:
        """EYE-клетки кадра в координатах canvas, слева направо."""
        seen: set[tuple[int, int]] = set()
        cells: list[tuple[int, int]] = []
        for x, y, zw, zh, token, _bg in frame.fg:
            if token != "EYE":
                continue
            for yy in range(y, y + zh):
                for xx in range(x, x + zw):
                    cx, cy = xx, yy + body_y
                    if (cx, cy) in seen or not canvas.in_bounds(cx, cy):
                        continue
                    if canvas.grid[cy][cx].char == " ":
                        continue
                    seen.add((cx, cy))
                    cells.append((cx, cy))
        cells.sort()
        return cells

    def _close_eye(self, canvas: Canvas, x: int, y: int) -> None:
        """Перерисовать EYE-клетку закрытым глазом, сохранив token/bg."""
        cell = canvas.grid[y][x]
        canvas.set(x, y, self._EYE_CLOSED, "EYE", cell.bg)

    def _draw_expression(
        self,
        canvas: Canvas,
        frame: assets.Frame,
        body_cells: set[tuple[int, int]],
        bbox: tuple[int, int, int, int],
        index: int,
        body_y: int,
    ) -> None:
        """Runtime-оверлей мимики поверх утверждённых ассетов.

        Внешние марки — только на пустых клетках вне bbox тела; перезапись
        разрешена только для EYE-клеток (blink/wink) с сохранением token/bg.
        Размеры кадра не меняются.
        """
        expr = self.expression
        if not expr:
            return
        name = expr["name"]
        left, top, right, _bottom = bbox
        token = self._EXPR_TOKEN if self._EXPR_TOKEN in self.palette else "ACCENT"
        phase = index % 2

        if name in ("smile", "ears"):
            char = (self._SMILE_PHASES if name == "smile" else self._EARS_PHASES)[phase]
            for x in (left - 1, right + 1):
                canvas.set_if_blank(x, top, char, token)
            return

        eyes = self._eye_cells(canvas, frame, body_y)
        if not eyes:
            return

        if name == "blink":
            if index % 3 < 2:  # закрыты 2 кадра из 3
                for x, y in eyes:
                    self._close_eye(canvas, x, y)
            return

        # wink: один глаз закрыт (по умолчанию правый), рядом искра
        side = expr.get("side")
        if side == "left" or (side is None and len(eyes) == 1):
            ex, ey = eyes[0]
        else:
            ex, ey = eyes[-1]
        if index % 2 == 0:  # фаза «закрыл»
            self._close_eye(canvas, ex, ey)
            for sx, sy in (
                (ex + 1, ey),
                (ex - 1, ey),
                (ex, ey - 1),
                (ex + 1, ey - 1),
                (ex - 1, ey - 1),
            ):
                if canvas.is_blank(sx, sy) and (sx, sy) not in body_cells:
                    canvas.set(sx, sy, self._WINK_SPARK, token)
                    break

    def play_expression(
        self,
        name: str,
        times: int = 1,
        side: str | None = None,
        stream: TextIO | None = None,
    ) -> None:
        """Проиграть мимику одним блоком: шаги выражения + финальный idle."""
        frames = self.frames("idle")
        if not frames:
            return
        self.set_expression(name, times, side)
        expr = self.expression
        if expr is None:
            return
        per_cycle = self._EXPR_STEPS_PER_CYCLE.get(expr["name"], 2)
        steps = per_cycle * expr["times"]

        out = stream if stream is not None else sys.stdout
        _enable_ansi()
        self.screen.reset()
        try:
            for step in range(steps):
                canvas = self.compose("idle", step, advance=True)
                self.screen.draw(self.render_lines(canvas), out)
                time.sleep(self.delay_for("idle", self.frame("idle", step)))
            self.clear_expression()
            canvas = self.compose("idle", 0, advance=True)
            self.screen.draw(self.render_lines(canvas), out)
            time.sleep(self.delay_for("idle", frames[0]))
        except (OSError, ValueError):
            return
        finally:
            self.clear_expression()
            try:
                out.write(RESET)
                out.flush()
            except (OSError, ValueError):
                pass


class Screen:
    """Diff по строкам: чистим и переписываем только изменившееся."""

    def __init__(self) -> None:
        self.prev: list[str] | None = None

    def reset(self) -> None:
        self.prev = None

    def draw(self, lines: list[str], stream: TextIO) -> None:
        lines = list(lines)
        if self.prev is None:
            for line in lines:
                stream.write("\033[2K" + line + "\n")
            stream.flush()
            self.prev = lines
            return

        height = max(len(self.prev), len(lines))
        stream.write(f"\033[{len(self.prev)}A")
        for index in range(height):
            if index < len(lines):
                line = lines[index]
                if index >= len(self.prev) or line != self.prev[index]:
                    stream.write("\033[2K" + line + "\n")
                else:
                    stream.write("\n")
            else:
                stream.write("\033[2K\n")
        stream.flush()
        self.prev = lines + [""] * (height - len(lines))


# --- ANSI для Windows ---------------------------------------------------


_ANSI_READY = False


def _enable_ansi() -> None:
    """Включить ANSI-последовательности в консоли Windows (ctypes)."""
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


__all__ = [
    "ANSI16",
    "Canvas",
    "Cell",
    "Engine",
    "MIN_DELAY",
    "STAGES",
    "STATES",
    "Screen",
    "TIMINGS",
    "Trail",
    "detect_tier",
    "normalize_color",
    "normalize_palette",
    "xterm_to_rgb",
    "rgb_to_xterm",
    "rgb_to_ansi",
]
