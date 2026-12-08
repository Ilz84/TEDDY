#!/usr/bin/env python3
"""Превью и валидатор кадров design/directions. Только stdlib.

Примеры:
    python design/tools/preview.py --dir A --idle            # проиграть idle-полосу
    python design/tools/preview.py --dir B --static          # показать статичные кадры
    python design/tools/preview.py --dir all --check         # валидация всех направлений
    python design/tools/preview.py --dir C --idle --mono     # тест силуэта без цвета
    python design/tools/preview.py --dir A --idle --16       # тир 16 цветов

Цвет: превью красит кадр одним цветом направления (грубая прикидка);
пер-клеточная раскраска приходит из ассетов teddy-cel (asset-format.md).

Тир выбирается автоматически: явный флаг (--truecolor/--256/--16/--mono)
всегда главнее; без флага — truecolor при COLORTERM=truecolor/24bit или
TERM с truecolor; иначе 256 при TERM с 256color; иначе 16 в tty; иначе mono
(пайп/файл). Поэтому --check работает без tty. Для реального показа без tty
используйте --force. TEDDY_ASCII=0 выключает, как в движке.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

DESIGN = Path(__file__).resolve().parent.parent
DIRS = DESIGN / "directions"
MAX_W, MAX_H = 20, 10

# Утверждённый набор символов (asset-format.md §5)
WHITELIST = set(
    " ✦✧˚·˙¸~^–-ω◉◡◦▪▫✕∪⌄"
    "▀▁▂▄▌▐░▒▓█▔▟▙▛▜"
    "─│┌┐└┘┬┴├┤═║╔╗╚╝╦╩╌⌒╱╲"
    "()[]\\/=?.!<>:'`|_"
)

# Грубые цвета направлений: truecolor, 256, 16
TIER_COLOR = {
    "A": ("#E8C79E", 223, 33),
    "B": ("#22D3EE", 45, 36),
    "C": ("#D8CDEB", 189, 35),
}

TIERS = ("truecolor", "256", "16", "mono")


def choose_tier(
    explicit: str | None = None,
    *,
    environ=None,
    is_tty: bool | None = None,
) -> str:
    """Выбрать тир цвета: явный флаг главнее окружения и tty.

    ``environ`` и ``is_tty`` можно подставить в тестах, чтобы не зависеть
    от реального терминала. По умолчанию читаются ``os.environ`` и
    ``sys.stdout.isatty()``.
    """
    if explicit in TIERS:
        return explicit

    env = os.environ if environ is None else environ
    if is_tty is None:
        try:
            is_tty = bool(sys.stdout.isatty())
        except (AttributeError, ValueError):
            is_tty = False

    colorterm = (env.get("COLORTERM") or "").strip().lower()
    term = (env.get("TERM") or "").strip().lower()
    if "truecolor" in colorterm or "24bit" in colorterm or "truecolor" in term:
        return "truecolor"
    if "256color" in term:
        return "256"
    if is_tty:
        return "16"
    return "mono"


def parse_frames(path: Path) -> tuple[str, list[tuple[str, list[str]]]]:
    """Разобрать .txt на заголовок и [(метка, строки кадра)]."""
    header: list[str] = []
    frames: list[tuple[str, list[str]]] = []
    label: str | None = None
    buf: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("===") and line.endswith("==="):
            if label is not None:
                frames.append((label, _trim(buf)))
            elif buf:
                header.extend(_trim(buf))
            label = line.strip("= ").strip()
            buf = []
        else:
            buf.append(line)
    if label is not None:
        frames.append((label, _trim(buf)))
    return "\n".join(header).strip(), frames


def _trim(lines: list[str]) -> list[str]:
    while lines and not lines[-1].strip():
        lines.pop()
    while lines and not lines[0].strip():
        lines.pop(0)
    return lines


def colorize(lines: list[str], direction: str, tier: str) -> str:
    code = ""
    if tier == "truecolor":
        hexcol = TIER_COLOR[direction][0]
        r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
        code = f"\033[38;2;{r};{g};{b}m"
    elif tier == "256":
        code = f"\033[38;5;{TIER_COLOR[direction][1]}m"
    elif tier == "16":
        code = f"\033[{TIER_COLOR[direction][2]}m"
    reset = "\033[0m" if code else ""
    return "\n".join(f"{code}{line}{reset}" for line in lines)


def check_direction(direction: str) -> list[str]:
    """Валидация статичных кадров и idle-полосы направления."""
    problems: list[str] = []
    for name in ("static.txt", "idle.txt"):
        path = DIRS / direction / name
        if not path.exists():
            problems.append(f"{direction}/{name}: файл отсутствует")
            continue
        _, frames = parse_frames(path)
        if not frames:
            problems.append(f"{direction}/{name}: кадры не найдены")
            continue
        if name == "idle.txt" and not (4 <= len(frames) <= 8):
            problems.append(f"{direction}/idle.txt: {len(frames)} кадров (нужно 4–8)")
        if name == "idle.txt":
            # Внутри idle-полосы размеры кадров обязаны совпадать (без дрожания).
            widths, heights = [], []
            for label, lines in frames:
                widths.append(max((len(l) for l in lines), default=0))
                heights.append(len(lines))
            if len(set(widths)) > 1:
                problems.append(f"{direction}/{name}: ширины кадров различаются {widths}")
            if len(set(heights)) > 1:
                problems.append(f"{direction}/{name}: высоты кадров различаются {heights}")
        else:
            # static.txt смешивает стадии и состояния — там размеры законно разные.
            widths, heights = [], []
        for label, lines in frames:
            w = max((len(l) for l in lines), default=0)
            h = len(lines)
            if w > MAX_W:
                problems.append(f"{direction}/{name} [{label}]: ширина {w} > {MAX_W}")
            if h > MAX_H:
                problems.append(f"{direction}/{name} [{label}]: высота {h} > {MAX_H}")
            for li, line in enumerate(lines):
                bad = sorted(set(line) - WHITELIST)
                if bad:
                    problems.append(
                        f"{direction}/{name} [{label}]: строка {li + 1}: "
                        f"неутверждённые символы {' '.join(bad)}"
                    )
    return problems


def enabled() -> bool:
    value = os.environ.get("TEDDY_ASCII")
    if value is not None:
        return value.strip().lower() not in {"0", "off", "false", "no"}
    return True


def play(frames, tier, direction, delay, force) -> None:
    if not force and not sys.stdout.isatty():
        print("(stdout не tty — используйте --force)")
        return
    out = sys.stdout
    try:
        for index, (label, lines) in enumerate(frames):
            body = colorize(lines, direction, tier)
            body_lines = body.split("\n")
            if index:
                out.write(f"\033[{len(frames[index - 1][1])}A")
            for line in body_lines:
                out.write("\033[2K" + line + "\n")
            out.flush()
            time.sleep(delay)
        out.write("\033[0m")
    except (OSError, KeyboardInterrupt):
        pass


def show_static(frames, tier, direction) -> None:
    for label, lines in frames:
        print(f"--- {label} ---")
        print(colorize(lines, direction, tier))


def main() -> int:
    ap = argparse.ArgumentParser(description="Превью ASCII-кадров TEDDY")
    ap.add_argument("--dir", choices=["A", "B", "C", "all"], default="A")
    ap.add_argument("--idle", action="store_true", help="проиграть idle-полосу")
    ap.add_argument("--static", action="store_true", help="показать статичные кадры")
    ap.add_argument("--stage", choices=["baby", "teen", "cryptic"], help="фильтр для --static")
    ap.add_argument("--check", action="store_true", help="валидация кадров")
    tiers = ap.add_mutually_exclusive_group()
    tiers.add_argument(
        "--truecolor",
        dest="tier",
        action="store_const",
        const="truecolor",
        help="24-битный цвет (явно)",
    )
    tiers.add_argument(
        "--256",
        dest="tier",
        action="store_const",
        const="256",
        help="256 цветов (явно)",
    )
    tiers.add_argument(
        "--16",
        dest="tier",
        action="store_const",
        const="16",
        help="16 цветов (явно)",
    )
    tiers.add_argument(
        "--mono",
        dest="tier",
        action="store_const",
        const="mono",
        help="без цвета (тест силуэта, явно)",
    )
    ap.add_argument("--speed", type=float, default=1.0, help="множитель скорости (>1 быстрее)")
    ap.add_argument("--force", action="store_true", help="играть без tty")
    args = ap.parse_args()

    directions = ["A", "B", "C"] if args.dir == "all" else [args.dir]
    exit_code = 0

    if args.check:
        # Валидация не печатает цвет и не требует tty.
        for direction in directions:
            problems = check_direction(direction)
            if problems:
                exit_code = 1
                print(f"[{direction}] проблемы:")
                for p in problems:
                    print(f"  - {p}")
            else:
                print(f"[{direction}] OK: кадры в пределах {MAX_W}×{MAX_H}, набор символов чист")
        return exit_code

    # Явный флаг выигрывает; иначе — автоопределение по окружению и tty.
    tier = choose_tier(args.tier)

    if not enabled():
        print("TEDDY_ASCII=0 — анимация выключена")
        return 0

    for direction in directions:
        if args.static:
            _, frames = parse_frames(DIRS / direction / "static.txt")
            if args.stage:
                frames = [(l, f) for l, f in frames if args.stage in l]
            print(f"### Направление {direction} — статичные кадры")
            show_static(frames, tier, direction)
        else:
            header, frames = parse_frames(DIRS / direction / "idle.txt")
            print(f"### Направление {direction} — idle-полоса\n{header}")
            base = 0.32
            play(frames, tier, direction, base / max(args.speed, 0.1), args.force)

    return 0


if __name__ == "__main__":
    sys.exit(main())
