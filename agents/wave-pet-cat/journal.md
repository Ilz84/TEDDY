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

- **G2 (2026-12-27) APPROVE.** idle-полосы: baby/teen cat-A, cryptic cat-C
  (`idle-cryptic.txt`, 6 кадров, 1800 мс).
- **G3 (2026-12-27) APPROVE.** Все состояния на трёх стадиях; эмоции
  различимы, `--mono` зелёный.
- **G4 (2026-12-27) APPROVE.** fallback 16/mono/ascii; EYE исправлен
  (`#7A5C3E`, cryptic `#5E5286`, ANSI 90), глаза cat-A с `bg=ACCENT`.
  Чекпоинт `cd04a24`.
- **G5 (2026-12-27) APPROVE.** Подпись арт-директора: 18 cel, diff bear
  пуст, все тиры и живой idle движком — без ошибок. Ассеты заморожены.
  Чекпоинт `a7db70a`. Дальше: merge master → интеграция кота.

## Merge и интеграция

- **Merge master (2026-12-27).** `origin/master` (`7e9f883`, лиса + волны
  4–11) влит в ветку: `17d9f8a`. Конфликты только в `design/gate-log.md`
  (сохранены обе истории: bear → fox → cat) и `design/tools/validate_cel.py`
  (объединены `PETS = bear/cat/fox`, per-file палитра, `--pet`, `--fallback`,
  рендер `bg`, приём каталога). Врата после merge: selftest 25/25,
  unittest 281 OK, doctor OK, cel всех питомцев 18/18.
- **Интеграция (2026-12-27).** `PET_KINDS["cat"] = "кот"`; онбординг:
  выбор «2» сохраняет `pet_kind = "cat"`, «3» (лиса) пока честно отвечает
  «скоро» и оставляет мишку; i18n ru/en (`ask_kind`, `not_ready`,
  `pet.kind.cat`); README/README.en, PLAN, AGENT_TEAM_PROMPT обновлены.
  Новый `tests/test_cat_pet.py`: 18 cel, палитра, fallback, рендер cryptic,
  doctor 18/18, онбординг. Врата: selftest 25/25, unittest **289 OK**
  (18 skipped), doctor OK.

## Завершение

- **Squash-merge в master (2026-12-27).** `8be264c` «второй питомец «кот» —
  арт G0–G5 и онбординг»; ветка `agent/pc1/pet-cat` удалена (remote и
  локально), claim `pet-cat` освобождён. Запись в CHANGELOG — отдельным
  docs-шагом. Итог: кот доступен новым профилям при онбординге (выбор 2).
