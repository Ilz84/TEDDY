# L1 — i18n-инфраструктура и хром ui/start

## РОЛЬ

Ты — исполнитель дорожки L1 волны 5 в TEDDY. Работай аккуратно, по-русски в
интерфейсе по умолчанию, без новых зависимостей. Не коммить и не пушить.

## КОНТЕКСТ

- Проект: `/data/data/com.termux/files/home/play_ground/OPC_PROJECTS/TEDDY`,
  ветка `agent/ilz84/i18n-en`.
- Прочитай: `agents/wave5-i18n/strategy.md`, `agents/wave5-i18n/plan.md`,
  `AGENT_TEAM_PROMPT.md` §5.1, `PLAN.md` §16 (English README и i18n-каркас).
- Python 3.11 на Termux нет: все команды через `uv run --python 3 python …`
  (фактически 3.14.10). Это отклонение фиксируется в журнале.
- После каждой записи файла проверяй `ast.parse` (инструмент `write` иногда
  портит файлы).

## ЦЕЛЬ

Сделать работающий i18n-каркас и вынести в каталоги хром `teddy/ui.py` и
`start.py`, сохранив русский язык по умолчанию и все текущие тесты.

## ГРАНИЦЫ ЗАПИСИ

Разрешено менять только:

- `teddy/i18n.py` (новый);
- `teddy/locales/ru.json`, `teddy/locales/en.json` (новые);
- `teddy/config.py`, `config.example.json`;
- `teddy/ui.py`, `start.py`;
- `tests/test_i18n.py` (новый).

Запрещено: `teddy/checks.py`, `doctor.py`, `report.py`, `loop.py`, `tools.py`,
`brain.py`, `state.py`, `ascii.py`, ассеты, `config.json`, `state.json`,
`memory.json`, docs (это другие дорожки).

## КОНТРАКТ

1. `teddy/i18n.py`:
   - `available_langs() -> tuple[str, ...]` — из файлов каталогов;
   - `resolve_lang(environ=None, config=None) -> str`: `TEDDY_LANG` →
     `config["lang"]` → `"ru"`; неизвестное/пустое → `"ru"`; без автоопределения
     локали ОС;
   - `configure(lang)` — выбрать язык, сбросить кэш; идемпотентно;
   - `current_lang() -> str`;
   - `tr(key, **kwargs) -> str` — искать в текущем каталоге, затем в `ru`, затем
     вернуть `key`; при ошибке `format` (лишние/неизвестные плейсхолдеры) —
     вернуть шаблон без исключения;
   - каталоги: `teddy/locales/<lang>.json`, UTF-8, плоский dict строка→строка;
     битый/отсутствующий файл → `{}`, игра не падает;
   - кэш каталогов в памяти; `configure` его сбрасывает.
2. `teddy/config.py`: `DEFAULT_CONFIG["lang"] = "ru"`.
   `config.example.json` — `"lang": "ru"` и пояснение в `_comment`.
3. `start.py::main`: после `ensure_files` и до разбора команды вызвать
   `i18n.configure(i18n.resolve_lang(os.environ, config))`. `--selftest`
   продолжает работать и **не** зависит от языка (можно принудительно `ru`).
4. Извлечь в каталоги:
   - `teddy/ui.py`: приглашения/префиксы (`Ты:`, `Тедди:`, `•`, ошибки),
     компактный баннер, тексты `say/info/error`, вопрос о питомце и т.п.;
   - `start.py`: `HELP_TEXT`, `NEXT_STEPS`, `DOCTOR_INTRO`, `cmd_status`,
     приветствие чата, подсказки уровня 0, пользовательские ошибки ввода,
     сообщения об учебном режиме.
5. **Ленивость:** нельзя вычислять `tr(...)` на уровне модуля — язык
   переключается после импорта. Константы, которые печатаются, заменить на
   функции (`help_text()`, `next_steps()` и т.п.) или вычислять в месте
   использования. Если тесты/код ссылаются на `HELP_TEXT`, обнови вызовы
   (внешний API `start.py` — CLI, не константы).
6. **Не переводить и не менять:** `"Ошибка:"` в `teddy/tools.py`,
   `UNKNOWN_TOOL_PREFIX`, `"Запомнил:"`, `"Нашёл"`, NLU-триггеры,
   `TOOL_SCHEMAS`, `build_system_prompt`, `BADGES`, `STAGE_NAMES`, вывод
   `--selftest`, внутренние логи. Русские строки в `ru.json` — дословно
   текущие (тесты на них завязаны).
7. Английский текст: простой, тон 11–14, «you», короткие фразы; без машинного
   перевода и без новых обещаний.

## ТЕСТЫ `tests/test_i18n.py` (stdlib, изолировать env)

- приоритет `TEDDY_LANG` над конфигом, конфиг над дефолтом, неизвестный → `ru`;
- `configure`/`tr`: en и ru дают разные строки; fallback en→ru; отсутствующий
  ключ → сам ключ;
- плейсхолдеры: `tr("...{name}...", name="Тедди")`; лишний плейсхолдер не
  бросает исключение;
- паритет: наборы ключей `ru.json`/`en.json` совпадают, наборы плейсхолдеров у
  каждого ключа совпадают;
- битый JSON (временно подменить каталог) не роняет `configure/tr`;
- EN smoke: после `configure("en")` в `help_text()`, `ui.say/info/error`
  (перехват stdout) нет `[А-Яа-яЁё]` и нет `\x1b[`;
- RU по умолчанию: без env/конфига `help_text()` содержит кириллицу.

## ПРИЁМКА

- `uv run --python 3 python -m compileall -q teddy start.py tests` — OK.
- `uv run --python 3 python -m unittest discover -s tests -p "test_i18n.py" -v` — OK.
- `TEDDY_LANG=en uv run --python 3 python start.py --plain help` — английский
  текст, без ANSI; `uv run --python 3 python start.py --plain help` — прежний
  русский.
- Полный набор не запускай (его прогонит Оркестратор), но не ломай импорты.

## ОТЧЁТ

Верни: список файлов и что изменено с `файл:строка`; ключи/сколько; точные
команды и результаты; что осталось на L2; отклонения и сомнения.
