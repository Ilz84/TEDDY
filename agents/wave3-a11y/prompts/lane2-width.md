# Самопромпт L2 — ширина и переносы

## РОЛЬ
Ты — исполнитель дорожки L2 волны 3 в TEDDY. Оркестратор: основной агент.
Верификатор: отдельный агент. Пиши по-русски.

## КОНТЕКСТ
Репозиторий: `/data/data/com.termux/files/home/play_ground/OPC_PROJECTS/TEDDY`,
ветка `agent/ilz84/a11y`. Дорожка L1 уже влита в рабочее дерево: в
`teddy/ui.py` есть проверка `NO_COLOR`/`TEDDY_COLOR`, в `HELP_TEXT` — строка
про `--plain`; не откатывай это.
Окружение Termux: `uv run --python 3 python …` (3.11 нет). После записи —
`ast.parse`/`compileall`.

Сейчас ширина терминала нигде не измеряется: `shutil` не импортируется;
`ui.banner()` — 29 колонок (`teddy/ui.py:32-42`); `cmd_help` печатает
`HELP_TEXT` как есть (`start.py:771-773`), самые длинные строки 85–92
символа; приветствие `start.py:458-466` — 92 символа; `cmd_status`
(`start.py:542-558`) печатает длинные строки. Таблица `teddy/report.py` — вне
этой дорожки.

## ЦЕЛЬ
При терминале 40/60/80 колонок справка, баннер, приветствие и статус
остаются читаемыми и не выходят за ширину; поведение на широком терминале
не меняется.

## ОГРАНИЧЕНИЯ
- Меняй только `teddy/ui.py`, `start.py`, новый `tests/test_ui_width.py`.
- Не трогай `teddy/render.py`, `teddy/report.py`, ассеты, `config.py`,
  CHANGELOG/PLAN/ROADMAP, docs. Не коммить.
- Никаких новых зависимостей; stdlib (`shutil`, `textwrap`).
- Пользовательский текст не переписывать — только переносить.
- Анимация/`Screen` не меняются.

## АРТЕФАКТ (контракт)

1. `teddy/ui.py`:
   - `terminal_width(default: int = 80) -> int`: `shutil.get_terminal_size`
     с fallback `(default, 24)`; вернуть `max(20, columns)`; при
     `OSError/ValueError` — `default`. `COLUMNS` уважается (его читает
     `get_terminal_size`).
   - `wrap_text(text: str, width: int | None = None) -> str`: разбить по
     `\n`, сохранить пустые строки и ведущий отступ; строку короче/равную
     ширине вернуть без изменений; длинную — `textwrap.fill` с
     `initial_indent=отступ`, `subsequent_indent=отступ + "  "`,
     `break_long_words=False`, `break_on_hyphens=False`. `width=None` →
     `terminal_width()`. Минимум 20.
   - `banner()`: если `terminal_width() < 29` — вместо ASCII-арта напечатать
     `_paint("TEDDY — твой ИИ-питомец", _CYAN)` (одна строка ≤ 24 символов,
     без второго print), иначе как сейчас.
2. `start.py`:
   - `cmd_help`: `print(ui.wrap_text(HELP_TEXT))`.
   - `cmd_status`: каждую печатаемую строку (`Питомец:`, `Уровень:`, `Бейджи:`,
     «уже слышал») обернуть `ui.wrap_text(...)`; `pet.show` не трогать.
   - В `cmd_chat` (приветствие, строки 458-466): приветствие и подсказку
     обернуть с учётом префикса: для `ui.say` ширина
     `max(20, ui.terminal_width() - len(pet_name) - 2)`, для `ui.info` —
     `max(20, ui.terminal_width() - 2)`. Сами тексты не менять.
3. `tests/test_ui_width.py` (stdlib unittest):
   - `terminal_width`: `COLUMNS=40` → 40 (через `mock.patch.dict(os.environ)`),
     мусор в `COLUMNS` не роняет (ожидается fallback/разумное значение),
     минимум 20;
   - `wrap_text`: короткая строка возвращается символ в символ; пустые строки
     сохраняются; ведущий отступ сохраняется на первой и последующих строках;
     при `width=40` ни одна строка не длиннее 40 (кроме одиночного слова
     длиннее 40 — оно остаётся целым); явный `\n` не склеивается;
   - `cmd_help`: patch `teddy.ui.terminal_width` → 40, `redirect_stdout`,
     вызвать `start.cmd_help()`; все строки ≤ 40, есть `python start.py check`,
     нет `\x1b[`;
   - `banner`: patch ширины 20 → нет арта (`_____`), есть `TEDDY`, строки ≤ 20;
     ширина 80 → арт на месте;
   - env изолируй `mock.patch.dict(os.environ, ..., clear=False)`.

## ПРИЁМКА
- `uv run --python 3 python -m compileall -q start.py teddy tests` — OK.
- `uv run --python 3 python -m unittest discover -s tests -p "test_ui_width.py" -v`
  — все зелёные.
- `uv run --python 3 python start.py help` при `COLUMNS=40` — ни одной строки
  длиннее 40; при `COLUMNS=120` — как раньше (без лишних переносов коротких
  строк).
- `uv run --python 3 python start.py --plain help` — без ANSI.
- Сообщи: файлы, функции с `файл:строка`, вывод команд, отклонения.

## ИНСТРУМЕНТЫ
`read/edit/grep`, `uv run --python 3 python …`. Полный unittest не запускай.

## НЕ ДЕЛАТЬ
- Не трогать `report.py`, `render.py`, `Engine`, тайминги, ассеты.
- Не менять текст справки/приветствия по смыслу.
- Не коммитить/пушить.
