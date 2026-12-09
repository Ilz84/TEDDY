# Волна «Уровни 10+» — план (Фаза B)

Горизонт: **S–M**. Критический путь: ядро (state→tools→loop→brain→checks→CLI) →
тесты → доки. Лейны изолированы по зонам; интеграция и коммиты — оркестратор.

## Задача T1 «Ядро уровней 10–12» (критический путь, зона: код)
- `teddy/state.py`: `DEFAULT_STATE += {remembers, searched, multi_tool}`; загрузка
  этих булевых; `BADGES[10..12]`.
- `teddy/tools.py`: инструменты `remember_fact(key,value)` и `search_files(query,path)`;
  схемы в `TOOL_SCHEMAS`; `Toolbox` получает `memory` (для записи фактов) и `state`
  опционально; только `_safe_path`, лимиты.
- `teddy/loop.py`: по именам вызванных инструментов поднять `remembers`,
  `searched`, `multi_tool` (≥2 разных имени за ход).
- `teddy/brain.py`: intents mock-мозга (запомни / найди / посчитай+запиши);
  факты в системном промпте (в `config.build_system_prompt`).
- `teddy/checks.py`: `run_check` для 10, 11, 12 (+ общий «уровня больше нет»).
- `teddy/config.py`: `build_system_prompt(persona, facts=None)`.
- `teddy/report.py`: `NEXT_STEPS[10..12]`, порог «все пройдены» → ≥13.
- `start.py`: `NEXT_STEPS[10..12]`, `HELP_TEXT`, help-список уровней.
- DoD: `run_check` 10–12 работают; старые уровни не задеты.

## Задача T2 «Контент» (зона: quests/)
- `quests/10_memory.md`, `quests/11_library.md`, `quests/12_master.md` по шаблону
  §7 (Цель → Новое понятие → Шаги → Задание → Проверка → Подкормка → Если сломалось),
  тон 11–14, «ты», одна идея.
- DoD: карточки ведут от «что сделать» до `python start.py check`.

## Задача T3 «Тесты» (зона: tests/)
- `tests/test_levels10.py`: инструменты (remember_fact, search_files + песочница),
  `run_check` 10–12 и ≥13, флаги/бейджи state, mock-intents, end-to-end `Agent`,
  `report.NEXT_STEPS`.
- DoD: новые тесты зелёные; регрессии старых — нет.

## Задача T4 «Документы» (зона: PLAN/CHANGELOG + журнал волны)
- Отметить §16 «Уровни 10+» выполненным с DoD-ссылкой; §18 — новый этап.
- `CHANGELOG.md` — запись; `agents/wave-levels10/journal.md`.
- DoD: доки совпадают с кодом.

## Приёмка волны (Фаза D)
1. `uv run --python 3.11 python -m compileall -q start.py teddy tools`
2. `uv run --python 3.11 python start.py --selftest` → 24/24 (или 25/25 при новом чеке)
3. `uv run --python 3.11 python -m unittest discover -s tests -v` → все зелёные
4. `uv run --python 3.11 python start.py doctor` → без fail
5. oracle-ревью изменённых рисков; фикс-коммит по блокерам.

## Зоны записи (один писатель)
- T1/T3: `teddy/`, `start.py`, `tests/` — оркестратор (последовательно, затем прогон).
- T2: `quests/` — контент-лейн.
- T4: `PLAN.md`, `CHANGELOG.md`, `agents/` — оркестратор (горячие файлы).
