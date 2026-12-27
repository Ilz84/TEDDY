#!/usr/bin/env python3
"""Конвертер кадров design/directions → ассеты teddy-cel v1 (assets/pets/bear).

Гибрид TEDDY: baby/teen — направление A «Плюш», cryptic — C «Cursed-cute»
(art-дирекшн принят арт-директором). Источники:
  static:  design/directions/<X>/static.txt, секции `=== stage · state ===`
  idle:    design/directions/<X>/idle-<stage>.txt, иначе idle.txt (вся полоса)

Тело-ассет не содержит тень и fx (asset-format.md §2): строки-тени
(только ░ и пробелы) и fx-символы (✦ ✧ ˚ · ? ╱ \\ / [ ] = ! *) вырезаются —
тень/шлейф/испы рисует движок. Исключение: у кота (cat-*) ``╱`` — это левое
ухо (``╱▔╲``), поэтому для направлений cat-* ``╱`` НЕ вырезается.

fg-зоны: эвристика «символ → токен» + прогон одинаковых токенов в строке
слипается в прямоугольники {x, y, w, h, t}. Особые правила:
  - ряд с ▛/▜ — шарф целиком ACCENT (направление A, teen);
  - ─ в «глазном» ряду (есть ◉ – ^ ∪ ✕ ▪) — закрытый глаз EYE, иначе рот INK;
  - C/cryptic: глазной символ в центральной колонке — третий глаз ACCENT.

Конвертер детерминирован (стабильный обход, фиксированный порядок полей),
повторный запуск даёт побайтово тот же результат.

Запуск:
    python design/tools/txt2cel.py                 # собрать все 18 ассетов
    python design/tools/txt2cel.py --stage teen    # только одна стадия
    python design/tools/txt2cel.py --dry-run       # план без записи файлов
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIRS = ROOT / "design" / "directions"
PET_DEFAULT = "bear"
PETS = ("bear", "cat")

STAGES = ("baby", "teen", "cryptic")
STATES = ("idle", "think", "tool", "success", "error", "levelup")
# Гибрид по питомцу: baby/teen — «Плюш», cryptic — «Cursed-cute».
# У кота свои каталоги направлений: cat-A / cat-C.
HYBRID = {
    "bear": {"baby": "A", "teen": "A", "cryptic": "C"},
    "cat": {"baby": "cat-A", "teen": "cat-A", "cryptic": "cat-C"},
}


def style_of(direction: str) -> str:
    """Стиль направления без префикса питомца: «cat-A» → «A»."""
    return direction.rsplit("-", 1)[-1]


def out_dir(pet: str = PET_DEFAULT) -> Path:
    return ROOT / "assets" / "pets" / pet

# Задержки одиночных (статичных) кадров — art-bible §3.
STATE_DELAY = {"think": 200, "tool": 150, "success": 300, "error": 100, "levelup": 120}
IDLE_DELAY_FALLBACK = {"A": 300, "C": 320}  # если в шапке нет «delay N мс»

# fx-слой движка: из тела вырезается.
FX_CHARS = set("✦✧˚·?╱\\/[=]!*")
SHADOW_ONLY = set(" ░")


def fx_chars(direction: str) -> set[str]:
    """Набор вырезаемых fx-символов для направления.

    Для мишки — прежний набор. Для кота (направления ``cat-*``) тот же набор,
    НО без ``╱`` и ``╲``: у кота это уши (``╱▔╲`` / ``╱╲``), а не fx; иначе
    силуэт теряет одно ухо. ASCII-слэши ``/`` и ``\\`` остаются fx.
    """
    if direction.startswith("cat"):
        return FX_CHARS - {"╱", "╲"}
    return set(FX_CHARS)

EYE_CHARS = set("◉–^∪✕▪▫◡◦")

# Общая карта «символ → токен» (A и C).
BASE_TOKENS = {
    "(": "INK", ")": "INK", "'": "INK", "¸": "INK", ".": "INK",
    "ω": "INK", "˙": "INK", "˚": "INK",
    "▓": "FUR_DARK", "▒": "FUR_DARK", "░": "FUR_DARK",
    "▄": "FUR_DARK", "▙": "FUR_DARK", "▟": "FUR_DARK", "⌒": "FUR_DARK",
    "█": "FUR", "▀": "FUR", "▌": "FUR", "▐": "FUR", "▔": "FUR",
}
A_EXTRA = {"~": "FUR", "▂": "FUR_DARK"}  # прижатое ухо; подбородок-пушок


def parse_sections(text: str) -> tuple[str, list[tuple[str, list[str]]]]:
    """Разобрать .txt: шапка + секции `=== label ===` (как в preview.py)."""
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


def strip_body(lines: list[str], fx: set[str]) -> list[str]:
    """Вырезать fx-символы (набор зависит от направления) и строки-тени;
    убрать пустые крайние строки."""
    out: list[str] = []
    for line in lines:
        cleaned = "".join(ch for ch in line if ch not in fx).rstrip()
        if cleaned and set(cleaned) <= SHADOW_ONLY:
            continue  # строка-тень — слой движка
        out.append(cleaned)
    return trim(out)


def char_token(ch: str, eye_row: bool, direction: str, stage: str,
               col: int, width: int) -> str | None:
    style = style_of(direction)
    if ch == "─":
        return "EYE" if eye_row else "INK"
    if ch in EYE_CHARS:
        if style == "C" and stage == "cryptic":
            # У мишки все три глаза ◉ и третий — центральный по сетке.
            # У кота боковые глаза ◦, а третий — единственный ◉: его и красим,
            # не завися от ширины кадра (иначе ACCENT уезжает при 19 колонках).
            third = ch == "◉" if direction.startswith("cat") else col == width // 2
            if third:
                return "ACCENT"  # третий глаз — единственное яркое пятно
        return "EYE"
    table = dict(BASE_TOKENS)
    if style == "A":
        table.update(A_EXTRA)
    return table.get(ch)


def rows_to_zones(rows: list[str], direction: str, stage: str) -> list[dict]:
    """Прогон одинаковых токенов в строке → прямоугольные fg-зоны."""
    zones: list[dict] = []
    width = max((len(r) for r in rows), default=0)
    for y, row in enumerate(rows):
        scarf_row = "▛" in row or "▜" in row  # шарф teen — целиком ACCENT
        eye_row = any(ch in EYE_CHARS for ch in row)
        tokens: list[str | None] = []
        for x, ch in enumerate(row):
            if ch == " ":
                tokens.append(None)
            elif scarf_row:
                tokens.append("ACCENT")
            else:
                tokens.append(char_token(ch, eye_row, direction, stage, x, width))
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


# Глаза cat-A получают bg-зону (приём мишки с G5: иначе EYE-точка
# пропадает на тёмном фоне). У cryptic bg НЕТ: там EYE уже светлее фона,
# а третий глаз ACCENT должен оставаться единственным ярким пятном.
CAT_EYE_BG = {"baby": "ACCENT", "teen": "ACCENT"}


def add_cat_eye_bg(zones: list[dict], rows: list[str], stage: str) -> None:
    bg = CAT_EYE_BG.get(stage)
    if not bg:
        return
    for zone in zones:
        if zone["t"] != "EYE":
            continue
        row = rows[zone["y"]]
        if "(" not in row:  # пуговка на животе — не глаз, bg ей не нужен
            continue
        zone["bg"] = bg


def build_asset(pet: str, direction: str, stage: str, state: str, loop: bool,
                frames_rows: list[list[str]], delays: list[int]) -> dict:
    w, h, padded = pad_strip(frames_rows)
    frames = []
    for d, rows in zip(delays, padded):
        zones = rows_to_zones(rows, direction, stage)
        if pet == "cat":
            add_cat_eye_bg(zones, rows, stage)
        frames.append({"d": d, "rows": rows, "fg": zones})
    return {
        "format": "teddy-cel",
        "version": 1,
        "pet": pet,
        "direction": direction,
        "stage": stage,
        "state": state,
        "grid": {"w": w, "h": h},
        "loop": loop,
        "frames": frames,
    }


def idle_delay(header: str, direction: str) -> int:
    match = re.search(r"delay\s+(\d+)\s*мс", header)
    return int(match.group(1)) if match else IDLE_DELAY_FALLBACK[style_of(direction)]


def idle_source(direction: str, stage: str) -> Path:
    staged = DIRS / direction / f"idle-{stage}.txt"
    return staged if staged.exists() else DIRS / direction / "idle.txt"


def _missing_source(pet: str, direction: str, path: Path) -> str:
    """Понятное сообщение, если кадров-источника ещё нет (например, кот не нарисован)."""
    try:
        rel = path.relative_to(ROOT)
    except ValueError:
        rel = path
    pet_label = "мишки" if pet == "bear" else "кота"
    return (f"не нашёл кадры {pet_label}: {rel}. "
            f"Похоже, направление «{direction}» ещё не нарисовано — "
            f"сначала создай файлы в design/directions/{direction}/.")


def collect(pet: str, stage: str, state: str) -> dict:
    direction = HYBRID[pet][stage]
    fx = fx_chars(direction)
    if state == "idle":
        path = idle_source(direction, stage)
        if not path.is_file():
            raise SystemExit(_missing_source(pet, direction, path))
        header, sections = parse_sections(path.read_text(encoding="utf-8"))
        frames_rows = [strip_body(lines, fx) for _, lines in sections]
        if not frames_rows or any(not f for f in frames_rows):
            raise SystemExit(f"{path}: полоса idle пуста после вычитания fx/тени")
        delay = idle_delay(header, direction)
        return build_asset(pet, direction, stage, state, True, frames_rows,
                           [delay] * len(frames_rows))
    path = DIRS / direction / "static.txt"
    if not path.is_file():
        raise SystemExit(_missing_source(pet, direction, path))
    _, sections = parse_sections(path.read_text(encoding="utf-8"))
    wanted = f"{stage} · {state}"
    for label, lines in sections:
        if label == wanted:
            body = strip_body(lines, fx)
            if not body:
                raise SystemExit(f"{path} [{label}]: кадр пуст после вычитания fx/тени")
            return build_asset(pet, direction, stage, state, False, [body],
                               [STATE_DELAY[state]])
    raise SystemExit(f"{path}: секция «{wanted}» не найдена")


def main() -> int:
    ap = argparse.ArgumentParser(description="txt → teddy-cel для гибрида TEDDY")
    ap.add_argument("--pet", choices=PETS, default=PET_DEFAULT,
                    help="питомец: bear (мишка) или cat (кот)")
    ap.add_argument("--stage", choices=STAGES, help="собрать только одну стадию")
    ap.add_argument("--state", choices=STATES, help="собрать только одно состояние")
    ap.add_argument("--dry-run", action="store_true", help="не писать файлы")
    args = ap.parse_args()

    out = out_dir(args.pet)
    stages = [args.stage] if args.stage else list(STAGES)
    states = [args.state] if args.state else list(STATES)

    written = 0
    for stage in stages:
        for state in states:
            asset = collect(args.pet, stage, state)
            grid = asset["grid"]
            payload = json.dumps(asset, ensure_ascii=False,
                                 separators=(",", ":")) + "\n"
            target = out / stage / f"{state}.cel.json"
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
