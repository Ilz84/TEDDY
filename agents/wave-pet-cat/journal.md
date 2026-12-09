# Журнал волны «Питомец кот» (pet-cat)

Ветка: `agent/pc1/pet-cat`. Задача реестра: `pet-cat`. Дата старта: 2026-12-09.

## Фаза A — стратегия

Выбрана S1: новый набор `assets/pets/cat/**` по арт-гейтам G0–G6, движок уже
параметризован по виду питомца. Ассеты мишки заморожены и не трогаются
(diff bear должен остаться пустым). Детали — `strategy.md`.

## Фаза B — план

Гейты G0–G6, зоны записи, DoD. Детали — `plan.md`.

## Инструментальные предусловия (сделано)

- `design/tools/{preview,txt2cel,validate_cel}.py` сделаны pet-aware:
  preview знает `cat-A/cat-B/cat-C`; validate_cel принимает `pet ∈ {bear,cat}`
  и сам определяет питомца по файлу/пути; txt2cel получил `--pet` и гибрид
  кота. Все правки аддитивны, вывод для bear байт-в-байт идентичен.
- Созданы `design/directions/cat-{A,B,C}/{style.md,static.txt,idle.txt}`
  (baby: 6 состояний + idle-полоса). `preview.py --check` зелёный у всех трёх.

## Гейты

- **G0 (2026-12-09) APPROVE — гибрид cat-A + cat-C.** Тело baby/teen —
  cat-A «Плюш», cryptic — cat-C «Cursed-cute». См. `design/gate-log.md`.
- **G1 (2026-12-09) APPROVE.** Статика всех трёх стадий (baby/teen cat-A,
  cryptic cat-C), сетка 20×8, `--dir all --check` зелёный.

## Инженерные финдинги

- **`╱` = ухо, а конвертер считал его fx.** `design/tools/txt2cel.py`
  `FX_CHARS` вырезал `╱`; у кота `╱` — левый скат уха (`╱▔╲`), поэтому при
  сборке ассетов левое ухо отрезалось бы (асимметрия с `╲`). Решение: набор
  вырезаемых fx-символов сделан pet-aware (для cat `╱` сохраняется; bear —
  без изменений, вывод байт-в-байт).
- **`preview.py --idle` не умел staged-полосы.** Добавлено: `--idle --stage`
  читает `idle-<stage>.txt` (иначе `idle.txt`); `--check` валидирует и
  staged-полосы, если они есть.

## Текущее

G2: idle-полосы teen (cat-A) и cryptic (cat-C) — в работе.
