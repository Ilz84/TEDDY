#!/usr/bin/env python3
"""Конвертер кадров design/directions/fox → ассеты teddy-cel v1 (assets/pets/fox).

«Лиса-молния» (APPROVE fox·G0 пересмотр, 2026-12-09): все стадии —
направление B «Техно-неон» (после REJECT гибрида A+C на fox·G1).
Источники (каталог design/directions/fox/):
  baby:    baby-static.txt (секции `=== stage · state ===`), baby-idle.txt (полоса)
  teen:    teen-static.txt, teen-idle.txt
  cryptic: cryptic-static.txt, cryptic-idle.txt

Тело-ассет не содержит тень и fx (asset-format.md §2): строки-тени (только ░
и пробелы) и fx-символы (✦ ✧ ˚ · ? ╱ \\ / [ ] = ! *) вырезаются — тень,
шлейф и искры рисует движок.

fg-зоны: эвристика «символ → токен» + прогон одинаковых токенов в строке.
Особые правила (унаследованы и адаптированы):
  - ряд с ▛/▜ — хвост целиком ACCENT (белый кончик хвоста);
  - ◉/–/^/∪/✕ — глаза EYE; в cryptic ◉ в строке хвоста (после ▙▄▄▟) — третий
    глаз ACCENT (единственное яркое пятно);
  - ~ — белая грудка/кончик хвоста ACCENT.

Конвертер детерминирован: повторный запуск даёт тот же результат.

Запуск:
    python design/tools/txt2cel_fox.py                 # собрать все 18 ассетов
    python design/tools/txt2cel_fox.py --stage teen    # только одна стадия
    python design/tools/txt2cel_fox.py --dry-run       # план без записи файлов
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIRS = ROOT / "design" / "directions" / "fox"
OUT = ROOT / "assets" / "pets" / "fox"

STAGES = ("baby", "teen", "cryptic")
STATES = ("idle", "think", "tool", "success", "error", "levelup")
HYBRID = {"baby": "B", "teen": "B", "cryptic": "B"}

# Задержки одиночных (статичных) кадров — art-bible §3.
STATE_DELAY = {"think": 200, "tool": 150, "success": 300, "error": 100, "levelup": 120}
IDLE_DELAY_FALLBACK = {"A": 300, "C": 320}  # если в шапке нет «delay N мс»

# fx-слой движка: из тела вырезается.
# У лисы ╱ — часть LED-молнии на панели (тело), fx-слой использует ╱ отдельно
# только в txt рядом с «?»; молния внутри рамок не вырезается, поэтому ╱
# исключён из FX_CHARS, но строки с «? ╱» чистятся по позиции «?» ниже.
FX_CHARS = set("✦✧˚·?\\/[=]!*")
SHADOW_ONLY = set(" ░")

EYE_CHARS = set("◉–^∪✕▪▫◡◦")
# Молния LED-панели: ╱ ╲ вокруг индикатора — ACCENT (вшитый зигзаг)
BOLT_CHARS = set("╱╲")

# Общая карта «символ → токен» (направление B).
BASE_TOKENS = {
    "(": "FUR", ")": "FUR", "'": "INK", ".": "INK", "˙": "INK",
    "▽": "EYE", "⌄": "EYE", "╳": "EYE",
    "┌": "FUR", "┐": "FUR", "└": "FUR", "┘": "FUR", "│": "FUR",
    "┬": "FUR", "┴": "FUR", "├": "FUR", "┤": "FUR",
    "─": "FUR", "╌": "FUR_DARK",
    "╔": "FUR", "╗": "FUR", "╚": "FUR", "╝": "FUR", "║": "FUR", "═": "FUR",
    "▓": "FUR_DARK", "▒": "FUR_DARK", "░": "FUR_DARK",
    "▄": "FUR_DARK", "▙": "FUR_DARK", "▟": "FUR_DARK", "⌒": "FUR_DARK",
    "█": "FUR", "▀": "FUR", "▌": "FUR", "▐": "FUR", "▔": "FUR",
}
A_EXTRA = {"▂": "FUR_DARK"}
C_EXTRA: dict[str, str] = {}
# B_EXTRA: рамки-панели — FUR (уже в BASE), ╱╲ молнии — ACCENT (в char_token)
B_EXTRA: dict[str, str] = {}


def parse_sections(text: str) -> tuple[str, list[tuple[str, list[str]]]]:
    """Разобрать .txt: шапка + секции `=== label ===` (как в txt2cel.py)."""
    header: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    label: str | None = None
    buf: list[str] = []
    for line in text.splitlines():
        if line.startswith("===") and line.endswith("==="):
            if label is None:
                header.extend(buf)
            else:
                sections.append((label, trim(buf)))
            label = line.strip("= ").strip()
            buf = []
        else:
            buf.append(line)
    if label is not None:
        sections.append((label, trim(buf)))
    return "\n".join(header).strip(), sections


def trim(lines: list[str]) -> list[str]:
    while lines and not lines[-1].strip():
        lines.pop()
    while lines and not lines[0].strip():
        lines.pop(0)
    return lines


def strip_body(lines: list[str]) -> list[str]:
    """Вырезать fx-символы и строки-тени; убрать пустые крайние строки.

    «?» — fx-слой движка. ╱ на строке с «?» или сразу под ней — хвост
    вопроса (fx, вырезается). ╱ внутри рамок-панелей (строка имеет ╔/║/╚)
    — LED-молния, тело, сохраняется.
    """
    out: list[str] = []
    question_above = False
    for line in lines:
        inside_panel = any(ch in line for ch in "╔║╚╗╝═")
        drop_slash = ("?" in line or question_above) and not inside_panel
        cleaned = "".join(
            ch for ch in line
            if ch not in FX_CHARS and not (drop_slash and ch == "╱")
        ).rstrip()
        question_above = "?" in line
        if cleaned and set(cleaned) <= SHADOW_ONLY:
            continue  # строка-тень — слой движка
        out.append(cleaned)
    return trim(out)


def char_token(ch: str, eye_row: bool, direction: str, stage: str,
               col: int, width: int, tail_row: bool) -> str | None:
    if ch in BOLT_CHARS:
        return "ACCENT"  # LED-молния панели
    if ch == "─":
        return "EYE" if eye_row else "FUR"
    if ch in EYE_CHARS:
        return "EYE"
    table = dict(BASE_TOKENS)
    if direction == "A":
        table.update(A_EXTRA)
    else:
        table.update(B_EXTRA)
    return table.get(ch)


def rows_to_zones(rows: list[str], direction: str, stage: str) -> list[dict]:
    """Прогон одинаковых токенов в строке → прямоугольные fg-зоны."""
    zones: list[dict] = []
    width = max((len(r) for r in rows), default=0)
    for y, row in enumerate(rows):
        tail_row = False
        scarf_row = False
        eye_row = any(ch in EYE_CHARS for ch in row)
        tokens: list[str | None] = []
        for x, ch in enumerate(row):
            if ch == " ":
                tokens.append(None)
            elif scarf_row:
                tokens.append("ACCENT")
            else:
                tokens.append(char_token(ch, eye_row, direction, stage, x, width, tail_row))
        x = 0
        while x < len(tokens):
            token = tokens[x]
            if token is None:
                x += 1
                continue
            x0 = x
            while x < len(tokens) and tokens[x] == token:
                x += 1
            zones.append({"x": x0, "y": y, "w": x - x0, "h": 1, "t": token})
    return zones


def pad_strip(frames: list[list[str]]) -> tuple[int, int, list[list[str]]]:
    """Выровнять полосу: общая ширина (pad справа) и высота (pad снизу)."""
    w = max(max((len(r) for r in f), default=0) for f in frames)
    h = max(len(f) for f in frames)
    padded = [[r.ljust(w) for r in f] + [" " * w] * (h - len(f)) for f in frames]
    return w, h, padded


def build_asset(direction: str, stage: str, state: str, loop: bool,
                frames_rows: list[list[str]], delays: list[int]) -> dict:
    w, h, padded = pad_strip(frames_rows)
    frames = [
        {"d": d, "rows": rows, "fg": rows_to_zones(rows, direction, stage)}
        for d, rows in zip(delays, padded)
    ]
    return {
        "format": "teddy-cel",
        "version": 1,
        "pet": "fox",
        "direction": direction,
        "stage": stage,
        "state": state,
        "grid": {"w": w, "h": h},
        "loop": loop,
        "frames": frames,
    }


def idle_delay(header: str, direction: str) -> int:
    match = re.search(r"delay\s+(\d+)\s*мс", header)
    return int(match.group(1)) if match else IDLE_DELAY_FALLBACK[direction]


def idle_source(direction: str, stage: str) -> Path:
    return DIRS / f"{stage}-idle.txt"


def static_source(stage: str) -> Path:
    return DIRS / f"{stage}-static.txt"


def collect(stage: str, state: str) -> dict:
    direction = HYBRID[stage]
    if state == "idle":
        path = idle_source(direction, stage)
        header, sections = parse_sections(path.read_text(encoding="utf-8"))
        frames_rows = [strip_body(lines) for _, lines in sections]
        if not frames_rows or any(not f for f in frames_rows):
            raise SystemExit(f"{path}: полоса idle пуста после вычитания fx/тени")
        delay = idle_delay(header, direction)
        return build_asset(direction, stage, state, True, frames_rows,
                           [delay] * len(frames_rows))
    path = static_source(stage)
    _, sections = parse_sections(path.read_text(encoding="utf-8"))
    wanted = f"{stage} · {state}"
    for label, lines in sections:
        if label == wanted:
            body = strip_body(lines)
            if not body:
                raise SystemExit(f"{path} [{label}]: кадр пуст после вычитания fx/тени")
            return build_asset(direction, stage, state, False, [body],
                               [STATE_DELAY[state]])
    raise SystemExit(f"{path}: секция «{wanted}» не найдена")


def main() -> int:
    ap = argparse.ArgumentParser(description="txt → teddy-cel для лисы TEDDY")
    ap.add_argument("--stage", choices=STAGES, help="собрать только одну стадию")
    ap.add_argument("--state", choices=STATES, help="собрать только одно состояние")
    ap.add_argument("--dry-run", action="store_true", help="не писать файлы")
    args = ap.parse_args()

    stages = [args.stage] if args.stage else list(STAGES)
    states = [args.state] if args.state else list(STATES)

    written = 0
    for stage in stages:
        for state in states:
            asset = collect(stage, state)
            grid = asset["grid"]
            payload = json.dumps(asset, ensure_ascii=False,
                                 separators=(",", ":")) + "\n"
            target = OUT / stage / f"{state}.cel.json"
            if args.dry_run:
                print(f"plan: {target.relative_to(ROOT)} "
                      f"({len(asset['frames'])} кадр(ов), {grid['w']}×{grid['h']}, "
                      f"{len(payload)} байт)")
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(payload, encoding="utf-8")
                print(f"ok: {target.relative_to(ROOT)} "
                      f"({len(asset['frames'])} кадр(ов), {grid['w']}×{grid['h']}, "
                      f"{len(payload)} байт)")
            written += 1
    print(f"итого: {written} ассет(ов){' (dry-run)' if args.dry_run else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
