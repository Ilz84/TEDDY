#!/usr/bin/env python3
"""Проигрыватель idle-полос teddy-cel-ассетов любого питомца. Только stdlib.

Примеры (из корня репозитория):
    python design/tools/play_cel.py fox                     # idle baby, авто-тир
    python design/tools/play_cel.py fox teen                # idle teen
    python design/tools/play_cel.py fox cryptic --mono      # тест силуэта
    python design/tools/play_cel.py fox --truecolor --speed 2
    python design/tools/play_cel.py fox baby --static       # все статичные кадры стадии

Управление: Ctrl+C — выход. Тир цвета: явный флаг главнее, иначе авто
(COLORTERM/TERM/tty), как в движке. Шлейф/тень/искры — слои движка, здесь
не показываются: плеер рисует ровно то, что лежит в cel-файлах.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATES = ("idle", "think", "tool", "success", "error", "levelup")
STAGES = ("baby", "teen", "cryptic")


def load_palette(kind: str, stage: str) -> dict[str, str]:
    """Токен → SGR-код (truecolor → 256 → 16 → нет), с учётом stage_overrides."""
    path = ROOT / "assets" / "pets" / kind / "palette.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    tokens = data.get("tokens", {})
    sgr: dict[str, str] = {}
    for token, spec in tokens.items():
        if not isinstance(spec, dict):
            continue
        merged = dict(spec)
        override = merged.get("stage_overrides", {}).get(stage)
        if isinstance(override, dict):
            merged = {**merged, **override}
        if merged.get("truecolor") and os.environ.get("TEDDY_FORCE_TC") == "1":
            pass
        code = None
        tc = merged.get("truecolor")
        x256 = merged.get("x256")
        a16 = merged.get("ansi16")
        if tc:
            try:
                r, g, b = (int(tc[i:i + 2], 16) for i in (1, 3, 5))
                code = f"\x1b[38;2;{r};{g};{b}m"
            except (ValueError, KeyError):
                code = None
        if code is None and x256:
            code = f"\x1b[38;5;{x256}m"
        if code is None and a16:
            code = f"\x1b[{a16}m"
        sgr[token] = code or ""
    return sgr


def render_frame(frame: dict, w: int, h: int, sgr: dict[str, str], reset: str) -> str:
    """Кадр → строка с ANSI-цветами по fg-зонам."""
    canvas: list[list[str | None]] = [[None] * w for _ in range(h)]
    for z in frame.get("fg", []):
        for y in range(z["y"], min(z["y"] + z["h"], h)):
            for x in range(z["x"], min(z["x"] + z["w"], w)):
                canvas[y][x] = z["t"]
    out: list[str] = []
    for y, row in enumerate(frame["rows"]):
        line, cur = "", None
        for x, ch in enumerate(row):
            token = canvas[y][x]
            if token != cur:
                line += reset
                if token and sgr.get(token):
                    line += sgr[token]
                cur = token
            line += ch
        out.append(line + (reset if cur else ""))
    return "\n".join(out)


def play(kind: str, stage: str, tier: str, speed: float, force: bool) -> None:
    path = ROOT / "assets" / "pets" / kind / stage / "idle.cel.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    w, h = data["grid"]["w"], data["grid"]["h"]
    reset = "" if tier == "mono" else "\x1b[0m"
    sgr: dict[str, str] = {}
    if tier != "mono":
        sgr = load_palette(kind, stage)
    delay = (data["frames"][0].get("d", 300) / 1000.0) / max(speed, 0.1)

    if not force and not sys.stdout.isatty():
        print("(stdout не tty — используйте --force)")
        return
    out = sys.stdout
    print(f"{kind}/{stage} idle — {len(data['frames'])} кадров, {w}×{h}, "
          f"{tier}, {int(delay * 1000)} мс (Ctrl+C — выход)")
    try:
        while True:
            for i, frame in enumerate(data["frames"]):
                body = render_frame(frame, w, h, sgr, reset)
                lines = body.split("\n")
                if i == 0:
                    out.write("\n")
                else:
                    # вернуться в начало предыдущего кадра: на строку выше
                    # приходится подниматься (len строк) + 1 (перевод строки
                    # после последней строки предыдущего кадра)
                    out.write(f"\x1b[{len(lines)}A\x1b[{len(lines) + 1}D\x1b[0J")
                for line in lines:
                    out.write("\x1b[2K" + line + "\n")
                out.flush()
                time.sleep(delay)
    except KeyboardInterrupt:
        out.write("\x1b[0m\n")


def show_static(kind: str, stage: str, tier: str) -> None:
    reset = "" if tier == "mono" else "\x1b[0m"
    sgr: dict[str, str] = load_palette(kind, stage) if tier != "mono" else {}
    for state in STATES:
        path = ROOT / "assets" / "pets" / kind / stage / f"{state}.cel.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        frame = data["frames"][0]
        print(f"--- {stage}/{state} (dir {data.get('direction')}, "
              f"{data['grid']['w']}×{data['grid']['h']}) ---")
        print(render_frame(frame, data["grid"]["w"], data["grid"]["h"], sgr, reset))
        print()


def choose_tier(explicit: str | None) -> str:
    if explicit:
        return explicit
    colorterm = (os.environ.get("COLORTERM") or "").lower()
    term = (os.environ.get("TERM") or "").lower()
    if "truecolor" in colorterm or "24bit" in colorterm or "truecolor" in term:
        return "truecolor"
    if "256color" in term:
        return "256"
    try:
        if sys.stdout.isatty():
            return "16"
    except (AttributeError, ValueError):
        pass
    return "mono"


def main() -> int:
    ap = argparse.ArgumentParser(description="Проигрыватель teddy-cel ассетов")
    ap.add_argument("kind", help="вид питомца: fox, bear, ...")
    ap.add_argument("stage", nargs="?", default="baby", choices=STAGES,
                    help="стадия (по умолчанию baby)")
    ap.add_argument("--static", action="store_true",
                    help="показать все статичные кадры стадии и выйти")
    tiers = ap.add_mutually_exclusive_group()
    for name in ("truecolor", "256", "16", "mono"):
        tiers.add_argument(f"--{name}", dest="tier", action="store_const",
                           const=name, help=f"тир цвета {name} (явно)")
    ap.add_argument("--speed", type=float, default=1.0,
                    help="множитель скорости (>1 быстрее)")
    ap.add_argument("--force", action="store_true", help="играть без tty")
    args = ap.parse_args()

    kind = args.kind.strip().lower()
    root = ROOT / "assets" / "pets" / kind
    if not (root / "meta.json").exists():
        print(f"питомец {kind!r} не найден в assets/pets/")
        return 1
    tier = choose_tier(args.tier)
    if args.static:
        show_static(kind, args.stage, tier)
    else:
        play(kind, args.stage, tier, args.speed, args.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
