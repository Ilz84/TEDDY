# Волна «Питомец кот» — план (Фаза B)

Ветка: `agent/pc1/pet-cat`. Задача реестра: `pet-cat`. Арт-регламент:
`design/review-workflow.md`. Источник: `PLAN.md` §16 «Питомцы и кастомизация».

## Цель волны

Играбельный второй питомец **кот** по тому же арт-конвейеру, что мишка:
новый набор `assets/pets/cat/**`, подключённый в движок; ассеты мишки
**не трогаем** (diff bear пуст). Решение о направлении — за арт-директором
на G0.

## Горизонт и гейты

| Гейт | Артефакт | Кто решает | Команда показа |
|---|---|---|---|
| **G0** направление | `design/directions/cat-{A,B,C}/{style.md,static.txt,idle.txt}` | арт-директор | `preview.py --dir cat-A --static --stage baby` |
| **G1** статика | static baby/teen/cryptic | арт-директор | `preview.py --dir cat-<X> --static` |
| **G2** idle + mono | idle-полосы | арт-директор | `preview.py --dir cat-<X> --idle --mono` |
| **G3** состояния | think/tool/success/error/levelup | арт-директор | `preview.py --dir cat-<X> --static --stage <s>` |
| **G4** fallback | `--16`, `--mono`, ascii | арт-директор | `preview.py --dir cat-<X> --idle --16` |
| **G5** релиз | 18 `assets/pets/cat/**` + подпись | арт-директор | `validate_cel.py` + полный прогон |
| **G6** мимика | живой демо в чате | арт-директор | `python start.py expressions` |

## Полосы (одна волна = параллельные ленты, непересекающиеся зоны)

- **Lane F (fixer) — pet-aware арт-инструменты.** Зона:
  `design/tools/{preview,validate_cel,txt2cel}.py`.
  - `preview.py`: принять `--dir cat-A|cat-B|cat-C` (extend choices + `TIER_COLOR`); поведение A/B/C не менять.
  - `validate_cel.py`: снять хардкод `pet != "bear"` → допускать `{bear,cat}`; палитру/`DEFAULT_DIR` брать pet-aware (по пути файла или `--pet`).
  - `txt2cel.py`: `--pet` (default bear) → параметризовать `OUT`, `"pet"`, `HYBRID`.
  - DoD: команды выше исполняются, ошибок нет; поведение bear идентично.
- **Lane D (designer) — 3 направления кота (арт).** Зона:
  `design/directions/cat-{A,B,C}/**`.
  - `style.md`: концепция, таблица палитры (truecolor/256/16/mono),
    арка baby/teen/cryptic, язык движения, риски.
  - `static.txt`: секции `=== baby · <state> ===` (6 состояний) — витрина G0.
  - `idle.txt`: 4–8 кадров, шапка `delay 300 мс`, равные W×H, сумма 1200–2500 мс.
  - Ограничения: сетка ≤20×10; символы только из whitelist; токены
    `FUR/FUR_DARK/INK/EYE/ACCENT/AURA/SHADOW`; узнаваемый силуэт кота на всех
    стадиях; тон 11–14.
  - DoD: файлы структурно корректны (равные W×H в полосе, whitelist), три
    направления **различимы** (не вариации одного).

## Следующие фазы (после G0)

- Designer: полный static (teen/cryptic) выбранного направления; idle-полосы; 
  все 6 состояний (G1–G3).
- Fixer: сборка `assets/pets/cat/{meta.json,palette.json,<stage>/*.cel.json}`
  через `txt2cel --pet cat` (+ правка bg вручную, где нужно); позже —
  `PET_KINDS += "cat"`, онбординг choice 2 → `pet_kind="cat"`, правки доков.
- Oracle: ревью против DoD (инварианты: bear не тронут, валидаторы зелёные,
  sandbox/движок не ослаблены).

## Приёмка (машинная часть)

`compileall` + `start.py --selftest` (25/25) + `unittest discover` + `doctor`
остаются зелёными на каждом шаге; после подключения кота — `doctor` с
`pet_kind="cat"` требует все 18 кадров.

## Риски

| Риск | Снижение |
|---|---|
| Правка tools задевает мишку | поведение A/B/C — регресс-проверка на bear |
| Кот «квадратит» / не читается в mono | `--mono`/`--16` на G2/G4 |
| Арт-объём 54 кадра | постадийно: G0 → baby + idle, далее по гейтам |
| Смешение зон writer'ов | designer: только `design/directions/cat-*`; fixer: только `design/tools/*.py` |
