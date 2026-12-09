# План волны 9: landing-mono-glyphs

Горизонт: **S** (1–2 часа). Стратегия: `strategy.md` (вариант 3 — CSS-стек
и контейнер; ассеты не трогаются, гейты не нужны).

## Задача T1. Устранить сдвиг ASCII-анимации на лендинге

- **Вход:** жалоба владельца на сдвиг анимации; факты из strategy.md §1
  (fallback-глифы ◉ ω ▔▓▒▂ разной ширины; центрирование `.pet-pre`).
- **Зона записи:** `docs/index.html`, `docs/index.en.html`, артефакты волны
  `agents/wave9-landing-mono/`. Один писатель: ilz84.
- **Шаги:**
  1. Оба лендинга: добавить `--pet-mono` (стек с полным покрытием
     блок-глифов) и применить к `.pet-pre` вместе с
     `white-space: pre`, `letter-spacing: 0`, `font-variant-ligatures: none`,
     `font-feature-settings: normal`, `font-synthesis: none`,
     `overflow-x: auto`.
  2. Убрать `display: grid; place-items: center` из `.pet-pre` —
     выравнивание строго слева; центрирование окна — через `.term-body`
     (уже центрируется контейнером страницы).
  3. Кадры в разметке и JS-анимация **не изменяются** (побайтовая сверка
     с `Pet.frames("idle")` была на волне 6 и должна остаться валидной).
- **Тесты/приёмка (DoD):**
  1. `uv run --python 3.11 python tools/build_docs.py --check` → rc 0.
  2. `uv run --python 3.11 python -m unittest discover -s tests` → все
     зелёные.
  3. `uv run --python 3.11 python start.py --selftest` → 25/25.
  4. `start.py doctor` → без fail.
  5. Владелец смотрит страницу в браузере: колонки глаз/рта выровнены на
     Windows (Cascadia/Consolas) и хотя бы одном альтернативном браузере.
- **Риски:** только визуальные; обратимость — revert двух файлов.
- **Эскалация:** если на системе владельца сдвиг остаётся (система без
  шрифтов с покрытием блок-глифов) — вариант 2 из strategy.md
  (self-hosted woff2) по явному решению владельца.

## Вне зоны

- Ассеты (`assets/`), гейты G0–G6 — не трогаются.
- CHANGELOG.md / PLAN.md — правит Оркестратор при merge.
- Терминальный рендер (`teddy/render.py`, `teddy/ascii.py`) не меняется:
  в терминале шрифт моноширинный всегда.
