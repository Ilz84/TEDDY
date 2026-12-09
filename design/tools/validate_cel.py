#!/usr/bin/env python3
"""Валидатор ассетов teddy-cel v1 + превью по тирам палитры.

Проверки — design/asset-format.md §4 (exit 1 при любой ошибке):
  1. format == "teddy-cel", version == 1, stage/state из допустимых наборов.
  2. Все кадры полосы: ширина ≤ 20, высота ≤ 10, размеры равны внутри полосы.
  3. Каждая строка rows[i] имеет длину ровно grid.w.
  4. Символы только из whitelist (§5).
  5. Токены fg-зон существуют в assets/pets/bear/palette.json; зоны внутри сетки.
  6. d в 80–1000 мс; для idle суммарный цикл 1200–2500 мс.
  7. Нет ANSI-последовательностей (\x1b и прочие управляющие) в rows.

Дополнительно (не влияет на exit code): предупреждение по лимитам §7
(кадр ≤ 8 КБ, idle-полоса ≤ 12 КБ).

Запуск:
    python design/tools/validate_cel.py                     # все ассеты bear
    python design/tools/validate_cel.py <путь.cel.json>...  # конкретные файлы
    python design/tools/validate_cel.py --render mono       # тест силуэта
    python design/tools/validate_cel.py --render truecolor  # превью с палитрой
    python design/tools/validate_cel.py --render 256 --stage cryptic
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PETS = ("bear", "cat")
DEFAULT_PET = "bear"


def default_dir(pet: str = DEFAULT_PET) -> Path:
    """Каталог ассетов питомца: assets/pets/<pet>."""
    return ROOT / "assets" / "pets" / pet


def palette_path(pet: str = DEFAULT_PET) -> Path:
    return default_dir(pet) / "palette.json"

STAGES = {"baby", "teen", "cryptic"}
STATES = {"idle", "think", "tool", "success", "error", "levelup"}
MAX_W, MAX_H = 20, 10
D_MIN, D_MAX = 80, 1000
IDLE_MIN, IDLE_MAX = 1200, 2500
MAX_BYTES_FRAME, MAX_BYTES_IDLE = 8192, 12288

# Утверждённый набор символов (asset-format.md §5).
WHITELIST = set(
    " ✦✧˚·˙¸~^–-ω◉◡◦▪▫✕∪⌄"
    "▀▁▂▄▌▐░▒▓█▔▟▙▛▜"
    "─│┌┐└┘┬┴├┤═║╔╗╚╝╦╩╌⌒╱╲"
    "()[]\\/=?.!<>:'`|_"
)


def load_palette(pet: str = DEFAULT_PET) -> dict:
    path = palette_path(pet)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"palette.json недоступна ({path}): {exc}")
    tokens = data.get("tokens")
    if not isinstance(tokens, dict) or not tokens:
        raise SystemExit(f"palette.json: нет непустого словаря tokens")
    return tokens


def detect_pet(path: Path, fallback: str = DEFAULT_PET) -> str:
    """Питомец файла: из поля pet, иначе из пути assets/pets/<pet>/…, иначе fallback.

    Неизвестный ``pet`` не возвращаем — оставляем его проверке check_file,
    чтобы ошибка была внятной; для палитры берём пет-по-умолчанию.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        pet = data.get("pet")
        if pet in PETS:
            return pet
    except (OSError, json.JSONDecodeError):
        pass
    parts = path.resolve().parts
    if "pets" in parts:
        idx = parts.index("pets")
        if idx + 1 < len(parts) and parts[idx + 1] in PETS:
            return parts[idx + 1]
    return fallback


def display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def check_file(path: Path, tokens: dict) -> tuple[list[str], list[str]]:
    """Вернуть (ошибки, предупреждения)."""
    errors: list[str] = []
    warnings: list[str] = []
    rel = display_path(path)

    if not path.is_file():
        return [f"{rel}: файл не найден"], warnings
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{rel}: JSON не читается: {exc}"], warnings

    if data.get("format") != "teddy-cel":
        errors.append(f"{rel}: format={data.get('format')!r}, ожидается \"teddy-cel\"")
    if data.get("version") != 1:
        errors.append(f"{rel}: version={data.get('version')!r}, ожидается 1")
    if data.get("pet") not in PETS:
        errors.append(f"{rel}: pet={data.get('pet')!r}, ожидается один из {sorted(PETS)}")
    if data.get("stage") not in STAGES:
        errors.append(f"{rel}: stage={data.get('stage')!r} вне {sorted(STAGES)}")
    if data.get("state") not in STATES:
        errors.append(f"{rel}: state={data.get('state')!r} вне {sorted(STATES)}")

    grid = data.get("grid")
    if not (isinstance(grid, dict) and isinstance(grid.get("w"), int)
            and isinstance(grid.get("h"), int)):
        errors.append(f"{rel}: grid.w/grid.h не целые числа")
        return errors, warnings
    w, h = grid["w"], grid["h"]
    if not (1 <= w <= MAX_W and 1 <= h <= MAX_H):
        errors.append(f"{rel}: grid {w}×{h} вне лимита {MAX_W}×{MAX_H}")

    frames = data.get("frames")
    if not (isinstance(frames, list) and frames):
        errors.append(f"{rel}: frames пуст или не список")
        return errors, warnings

    for i, frame in enumerate(frames):
        if not isinstance(frame, dict):
            errors.append(f"{rel}: кадр {i} не объект")
            continue
        tag = f"{rel} [кадр {i}]"

        d = frame.get("d")
        if not (isinstance(d, int) and D_MIN <= d <= D_MAX):
            errors.append(f"{tag}: d={d!r} вне диапазона {D_MIN}–{D_MAX} мс")

        rows = frame.get("rows")
        if not (isinstance(rows, list) and all(isinstance(r, str) for r in rows)):
            errors.append(f"{tag}: rows не список строк")
            continue
        if len(rows) != h:
            errors.append(f"{tag}: высота {len(rows)} ≠ grid.h {h} (размеры в полосе равны)")
        for y, row in enumerate(rows):
            if len(row) != w:
                errors.append(f"{tag}: строка {y}: длина {len(row)} ≠ grid.w {w}")
            bad = sorted(set(row) - WHITELIST)
            if bad:
                errors.append(f"{tag}: строка {y}: символы вне whitelist: {' '.join(bad)}")
            if any(ord(ch) < 32 or ch == "\x1b" for ch in row):
                errors.append(f"{tag}: строка {y}: управляющие символы/ANSI-escapes")

        zones = frame.get("fg", [])
        if not isinstance(zones, list):
            errors.append(f"{tag}: fg не список")
            continue
        for z in zones:
            if not (isinstance(z, dict) and all(k in z for k in ("x", "y", "w", "h", "t"))):
                errors.append(f"{tag}: зона без x/y/w/h/t: {z!r}")
                continue
            zx, zy, zw, zh, t = z["x"], z["y"], z["w"], z["h"], z["t"]
            if not all(isinstance(v, int) for v in (zx, zy, zw, zh)):
                errors.append(f"{tag}: зона {z!r}: координаты не целые")
                continue
            if zw < 1 or zh < 1:
                errors.append(f"{tag}: зона {z!r}: w/h должны быть ≥ 1")
            if zx < 0 or zy < 0 or zx + zw > w or zy + zh > h:
                errors.append(f"{tag}: зона {z!r} выходит за сетку {w}×{h}")
            if t not in tokens:
                errors.append(f"{tag}: токен {t!r} отсутствует в palette.json")

    if data.get("state") == "idle":
        total = sum(f.get("d", 0) for f in frames if isinstance(f, dict))
        if not (IDLE_MIN <= total <= IDLE_MAX):
            errors.append(f"{rel}: суммарный idle-цикл {total} мс вне {IDLE_MIN}–{IDLE_MAX}")

    size = path.stat().st_size
    limit = MAX_BYTES_IDLE if data.get("state") == "idle" else MAX_BYTES_FRAME
    if size > limit:
        warnings.append(f"{rel}: {size} байт > лимита §7 {limit} байт")

    return errors, warnings


def effective_spec(tokens: dict, token: str, stage: str) -> dict:
    spec = tokens[token]
    override = spec.get("stage_overrides", {}).get(stage)
    return {**spec, **override} if override else spec


def sgr(spec: dict, tier: str) -> str:
    if tier == "truecolor":
        hexcol = spec["truecolor"]
        r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
        return f"\x1b[38;2;{r};{g};{b}m"
    if tier == "256":
        return f"\x1b[38;5;{spec['x256']}m"
    if tier == "16":
        return f"\x1b[{spec['ansi16']}m"
    return ""


def render(path: Path, tokens: dict, tier: str) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    stage, state = data["stage"], data["state"]
    w, h = data["grid"]["w"], data["grid"]["h"]
    print(f"### {display_path(path)} — {stage}/{state} "
          f"(dir {data['direction']}, {tier}, {w}×{h}, "
          f"{'loop' if data.get('loop') else 'single'})")
    reset = "\x1b[0m" if tier != "mono" else ""
    for i, frame in enumerate(data["frames"]):
        canvas = [[None] * w for _ in range(h)]
        for z in frame.get("fg", []):
            for y in range(z["y"], min(z["y"] + z["h"], h)):
                for x in range(z["x"], min(z["x"] + z["w"], w)):
                    canvas[y][x] = z["t"]
        print(f"--- кадр {i} (d={frame.get('d')} мс) ---")
        for y, row in enumerate(frame["rows"]):
            line, cur = "", None
            for x, ch in enumerate(row):
                token = canvas[y][x] if x < w else None
                if token != cur:
                    line += reset + (sgr(effective_spec(tokens, token, stage), tier)
                                     if token else "")
                    cur = token
                line += ch
            print(line + (reset if cur else ""))
    print()


def main() -> int:
    ap = argparse.ArgumentParser(description="Валидатор teddy-cel v1")
    ap.add_argument("paths", nargs="*", type=Path,
                    help="файлы .cel.json (по умолчанию все в assets/pets/<pet>)")
    ap.add_argument("--render", choices=["mono", "16", "256", "truecolor"],
                    help="после валидации показать превью ассетов")
    ap.add_argument("--stage", choices=sorted(STAGES), help="фильтр превью по стадии")
    ap.add_argument("--pet", choices=sorted(PETS), default=DEFAULT_PET,
                    help="питомец для поиска по умолчанию (файлы определяют сами)")
    args = ap.parse_args()

    if args.paths:
        targets = sorted(p for p in args.paths if p.suffix == ".json")
    else:
        targets = sorted(default_dir(args.pet).rglob("*.cel.json"))
    if not targets:
        print(f"нет .cel.json в {default_dir(args.pet)}")
        return 1

    # Палитры кэшируем по питомцу: файлы могут принадлежать разным питомцам.
    palettes: dict[str, dict] = {}

    def tokens_for(path: Path) -> dict:
        pet = detect_pet(path, args.pet)
        if pet not in palettes:
            palettes[pet] = load_palette(pet)
        return palettes[pet]

    total_errors: list[str] = []
    total_warnings: list[str] = []
    for path in targets:
        errors, warnings = check_file(path, tokens_for(path))
        total_errors.extend(errors)
        total_warnings.extend(warnings)

    for warning in total_warnings:
        print(f"ПРЕДУПРЕЖДЕНИЕ: {warning}")
    if total_errors:
        for error in total_errors:
            print(f"ОШИБКА: {error}")
        print(f"итог: FAIL ({len(total_errors)} ошибок, {len(targets)} файлов)")
        return 1
    print(f"итог: OK ({len(targets)} файлов, {len(total_warnings)} предупреждений)")

    if args.render:
        for path in targets:
            data = json.loads(path.read_text(encoding="utf-8"))
            if args.stage and data.get("stage") != args.stage:
                continue
            render(path, tokens_for(path), args.render)
    return 0


if __name__ == "__main__":
    sys.exit(main())
