# design/ — арт-система ASCII-питомца TEDDY

Проектные документы для «супер-качественной» анимированной ASCII-графики.
Здесь описан контракт арт-системы: сетка, палитра, формат `teddy-cel`, гейты
приёмки и журнал решений. Движок-потребитель — `teddy/assets.py` (загрузка
ассетов и mono-fallback) и `teddy/render.py` (послойный рендер fg/bg и
выражений); сам арт лежит в `assets/pets/bear/`.

## Индекс

| Файл | Что это |
|---|---|
| [art-bible.md](art-bible.md) | арт-направление, сетка (≤20×10), fps, принципы движения, стадии, язык эффектов, палитра, 12+ |
| [asset-format.md](asset-format.md) | формат ассетов `teddy-cel` (символ+fg+bg), Durdraw/веб-редактор, конвертер, валидатор, fallback |
| [trail-shadow-spec.md](trail-shadow-spec.md) | шлейф-аура (затухание плотностью/цветом/дизером) и тени («дыхание», смещение) |
| [review-workflow.md](review-workflow.md) | гейты приёмки G0–G6, формат решений, чек-лист. Финальное слово — у арт-директора (пользователя) |
| [gate-log.md](gate-log.md) | журнал решений арт-директора: APPROVE/REJECT/HOLD по каждому гейту |
| [tools/preview.py](tools/preview.py) | превью и валидатор кадров в терминале (только stdlib) |
| [tools/txt2cel.py](tools/txt2cel.py) | конвертер txt-кадров в `teddy-cel` (зоны fg, палитра) |
| [tools/validate_cel.py](tools/validate_cel.py) | проверка `teddy-cel`-файлов и палитры |
| [directions/A/](directions/A/) | направление A — «Плюш»: cozy, мех из блоков, шарф, шов на cryptic |
| [directions/B/](directions/B/) | направление B — «Техно-неон»: медведь-гаджет, LED, сканлайны |
| [directions/C/](directions/C/) | направление C — «Cursed-cute»: зефирный дух, третий глаз, оторванная тень |

В каждом направлении:

- `style.md` — концепция, палитра (truecolor/256/16/mono), арка стадий, риски;
- `static.txt` — статичные кадры baby/teen/cryptic × 6 состояний;
- `idle.txt` — idle-полоса из 6 кадров (все кадры равного размера).

## Быстрый старт

```bash
python design/tools/preview.py --dir all --check   # валидация
python design/tools/preview.py --dir A --idle --force   # смотреть полосу A
python design/tools/preview.py --dir C --static --stage cryptic --mono
```

## Статус

- Все направления проходят валидатор: кадры ≤ 20×10, символы утверждены.
- **Гейты G0–G6 закрыты, ассеты мишки заморожены** (2026-12-08, см.
  `gate-log.md`). Итог G0: baby/teen — направление A «Плюш», cryptic —
  C «Cursed-cute», эффекты — B «Техно-неон». На G5 цвет глаз осветлён до
  `#7A5C3E` (cryptic `#5E5286`), иначе они сливались с тёмным фоном.
- На G6 приняты «Живые выражения» (Pass 5): процедурные оверлеи smile/wink/
  ears/blink в fx-слое; сами cel-файлы не менялись.
- Любая правка утверждённого арта — только через PROPOSAL, показ
  арт-директору и запись решения в `gate-log.md`; гейт-цикл начинается с G2.

## Итог выбора направления

Рекомендация дизайнера на G0 (A + cryptic от C + эффекты от B) принята
арт-директором как решение G0 — см. запись «APPROVE G0 гибрид» в
`gate-log.md` и `assets/pets/bear/meta.json` (`hybrid.decision`).

Окончательное слово по любой арт-правке остаётся за арт-директором.
