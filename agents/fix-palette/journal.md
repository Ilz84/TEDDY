# Журнал: fix/palette-default-and-docs-sync

## Задача
Синхронизировать встроенную палитру `DEFAULT_PALETTE` с утверждённым
`palette.json` (G5) и актуализировать устаревшую документацию. Ветка
`fix/palette-default-and-docs-sync` от `master` (`d916956`).

## Стратегия (выбор из 3)
1. **Правка дефолта + регрессионный тест + docs sync** — выбрано. Малый
   обратимый пакет, не касается замороженных ассетов, закрывает класс
   дефекта (расхождение кода и утверждённого арта).
2. Только правка `EYE` без теста — отклонено: расхождение вернётся молча.
3. Генерация `DEFAULT_PALETTE` из `palette.json` в рантайме — отклонено:
   циклическая зависимость и потеря fallback-смысла дефолта.

## План
1. `EYE`: `#2B1D14`/234/black → `#7A5C3E`/95/bright black.
2. `INK`: 16-цвет `bright black` → `yellow` (как в файле, SGR 33).
3. `tests/test_assets.py`: набор токенов, truecolor, x256, ansi16,
   cryptic-override, fallback без файла.
4. `design/README.md`: статус G0–G6, заморозка, индекс инструментов.
5. `AGENT_TEAM_PROMPT.md`, `ROADMAP.md`, `CHANGELOG.md`: счётчик 103.

## Проверка
- `uv run --python 3 python -m compileall -q start.py teddy tests design/tools tools` → OK.
- `uv run --python 3 python start.py --selftest` → `Итог: 24/24 PASS`.
- `uv run --python 3 python -m unittest discover -s tests` → `Ran 103 tests … OK`.
- `uv run --python 3 python start.py doctor` → «всё готово к игре».
- Тест ловит регрессию: при возврате старого `EYE #2B1D14`/234/black падают
  3 проверки (`test_truecolor_matches`, `test_xterm256_matches`,
  `test_ansi16_matches`); на новом дефолте — зелено.

## Отклонения
- `uv run --python 3.11` недоступен в Termux/aarch64; использован
  `uv run --python 3` (Python 3.14.10, проект требует 3.10+).
