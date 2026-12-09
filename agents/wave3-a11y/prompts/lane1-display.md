# Самопромпт L1 — режим доступности (display)

## РОЛЬ
Ты — исполнитель дорожки L1 волны 3 в TEDDY. Оркестратор: основной агент.
Верификатор: отдельный агент (не ты). Пиши по-русски, код и имена — как в проекте.

## КОНТЕКСТ
Репозиторий: `/data/data/com.termux/files/home/play_ground/OPC_PROJECTS/TEDDY`,
ветка `agent/ilz84/a11y`. Только эта дорожка; не коммить и не пушить.
Окружение Termux: команды запускай `uv run --python 3 python …` (Python 3.11
недоступен). После каждой записи файла — `ast.parse` (или `compileall`).

Сейчас:
- `teddy/ui.py:19-23` включает цвет только по `isatty`; `NO_COLOR` не знает.
- `teddy/render.py:284-318` — `detect_tier`, уже понимает `TEDDY_COLOR`.
- `teddy/config.py:14-27` — `DEFAULT_CONFIG` без настроек вывода; `load_config`
  (30-60) сливает `persona` по ключам, остальные ключи — целиком.
- `start.py:1398-1420` — `main`: `--no-anim` вырезается до загрузки конфига,
  `ensure_files` грузит config на 1417-1420; команды идут ниже.
- `config.example.json` — пример без `display`.
- `--plain`/`--no-color` и `NO_COLOR` в проекте отсутствуют.

## ЦЕЛЬ
Сделать один предсказуемый «плоский» режим и настройки вывода, переживающие
перезапуск, не меняя поведение по умолчанию.

## ОГРАНИЧЕНИЯ
- Меняй только: `teddy/config.py`, `teddy/ui.py`, `teddy/render.py`, `start.py`,
  `config.example.json`, новый `tests/test_display.py`.
- **Не трогай** `CHANGELOG.md`, `PLAN.md`, `ROADMAP.md`, `AGENT_TEAM_PROMPT.md`,
  `teddy/ascii.py`, `teddy/assets.py`, ассеты, песочницу (`teddy/tools.py`),
  `docs/`, `.github/`.
- Никаких новых зависимостей; только stdlib. Сеть не добавлять.
- Пользовательские строки — по-русски, тон 11–14, без стектрейсов.
- Значения по умолчанию обязаны сохранять текущее поведение (auto/auto/auto).

## АРТЕФАКТ (контракт)

1. `teddy/config.py`:
   - `DEFAULT_CONFIG["display"] = {"color": "auto", "animation": "auto", "glyphs": "auto"}`.
   - `load_config`: если в файле есть `display` (dict) — слить по ключам с
     дефолтом так же, как `persona`; частичный блок не теряет остальные ключи.
     Неизвестные ключи внутри `display` не тащить.
   - Публичная `normalize_display(value) -> dict`: приводит к
     `{"color": auto|mono|16|256|truecolor, "animation": auto|off,
     "glyphs": auto|ascii}`; неизвестное/нестроковое → `auto`; значение
     приводится к нижнему регистру и strip. Не бросает исключений.
2. `start.py`:
   - `_apply_display(config: dict, argv: list[str]) -> list[str]`:
     вырезает ВСЕ вхождения `--plain` из argv и возвращает новый список;
     применяет настройки через `os.environ` **до** первого `Pet`/`ui`-вывода.
     Приоритет: `--plain` → env (`TEDDY_COLOR/TEDDY_ASCII/TEDDY_FALLBACK`)
     → конфиг `display` (только если соответствующая env не задана).
     `--plain` принудительно ставит `TEDDY_COLOR=mono`, `TEDDY_ASCII=0`,
     `TEDDY_FALLBACK=1` (перекрывает env).
     Конфиг: `color != auto` → `TEDDY_COLOR`; `animation == off` →
     `TEDDY_ASCII=0`; `glyphs == ascii` → `TEDDY_FALLBACK=1`.
     `animation: auto`/`glyphs: auto` ничего не выставляют.
   - В `main` после загрузки config (после `ensure_files`, до выбора команды)
     вызвать `args = _apply_display(config, args)`. Существующий `--no-anim`
     оставить рабочим (не ломать его приоритет; он по-прежнему ставит
     `TEDDY_ASCII=0`).
   - `HELP_TEXT` (start.py:94-131): добавить строку
     `python start.py --plain   без цвета и анимации, простые символы`
     и короткую подсказку, что это же можно включить в `config.json`
     (`"display": {"color": "mono", "animation": "off", "glyphs": "ascii"}`).
3. `teddy/ui.py`:
   - `_colors_enabled()`: `False`, если в env есть `NO_COLOR` (по факту
     присутствия, даже пустой) или `TEDDY_COLOR` равен
     `mono|plain|none|off`; иначе прежний `isatty`.
   - Комментарий в докстринге модуля про приоритет.
4. `teddy/render.py::detect_tier`:
   - `TEDDY_COLOR` остаётся сильнее всего (как сейчас).
   - Если `TEDDY_COLOR` не задан, а `NO_COLOR` присутствует → `mono`
     (до проверки tty/COLORTERM/TERM).
   - Остальной порядок не менять.
5. `config.example.json`: добавить блок `display` с дефолтными значениями
   (JSON без комментариев; `_comment` уже есть — можно расширить его одной
   фразой про display).
6. `tests/test_display.py` (stdlib unittest, без сети):
   - дефолты: `DEFAULT_CONFIG["display"]` == auto/auto/auto;
   - `load_config` на временном `config.json` с частичным `display`
     (например, только `color: mono`) сохраняет animation/glyphs = auto;
     битый/неизвестный цвет нормализуется в auto;
   - `normalize_display` на мусоре (строки, числа, None) → auto;
   - `_apply_display`: `--plain` убирается из argv, остальные аргументы целы,
     env выставлен принудительно даже если был `TEDDY_COLOR=truecolor`;
     конфиг применяется только когда env пуст; env сильнее конфига;
     `animation: auto` не ставит `TEDDY_ASCII`;
   - `ui._colors_enabled` при замоканном `isatty=True`: обычный tty → True,
     `NO_COLOR` → False, `TEDDY_COLOR=mono` → False;
   - `detect_tier`: `NO_COLOR` при tty → mono; `TEDDY_COLOR=256` + `NO_COLOR`
     → 256 (явный override сильнее).
   - Все тесты изолируют env через `mock.patch.dict(os.environ, ..., clear=False)`
     и не оставляют за собой изменений; `sys.stdout.isatty` — через `mock.patch`.
   - Не полагайся на реальный tty в CI.

## ПРИЁМКА
- `uv run --python 3 python -m compileall -q start.py teddy tests` — без ошибок.
- `uv run --python 3 python -m unittest tests.test_display -v` — все зелёные.
- `uv run --python 3 python -m unittest discover -s tests -p "test_display.py" -v`
  — то же.
- Ручная проверка: `uv run --python 3 python start.py --plain help` не содержит
  `\x1b[`; `uv run --python 3 python start.py help` (в tty) — как раньше.
- Сообщи: изменённые файлы, новые функции с `файл:строка`, вывод тестов,
  любые отклонения от контракта.

## ИНСТРУМЕНТЫ
`uv run --python 3 python …`, `ast.parse`, `grep`/`read` по указанным файлам.
Не запускай полный `unittest discover` (это делает Оркестратор) и не трогай
`config.json` в корне (он в `.gitignore`, но не коммить его).

## НЕ ДЕЛАТЬ
- Не проектировать ширину/переносы (это L2) и не менять `ui.banner`/`cmd_help`
  сверх строки `--plain` в `HELP_TEXT`.
- Не менять тайминги и `Engine.play`/`Screen`.
- Не добавлять настройки в `state.json`/`memory.json`.
- Не коммитить, не пушить, не делать merge.
