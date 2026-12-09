# Самопромпт: L1 — ядро защиты песочницы

## РОЛЬ
Ты — исполнитель дорожки L1 волны 4 в TEDDY. Пишешь только код и тесты,
не коммитишь.

## КОНТЕКСТ
- Корень: `/data/data/com.termux/files/home/play_ground/OPC_PROJECTS/TEDDY`,
  ветка `agent/ilz84/sandbox-hardening` (от `51f0232`).
- Python на машине — 3.14.10, системного 3.11 нет. Все команды:
  `uv run --python 3 python …`. Рантайм — stdlib-only.
- Песочница: `toolbox.root` — корень проекта; всё, что резолвится наружу,
  запрещено. Ослаблять нельзя, ломать существующие тексты ошибок нельзя.
- Актуальные факты: `teddy/tools.py` — `_safe_path` 270–293 (возвращает
  resolved-путь), `read_file` 297–306, `write_file` 308–317,
  `list_files` 319–337, `run_command` 341–375, `_run_builtin` 377–425,
  `search_files` 494–526, `_iter_text_files` 528–545, `_is_within_root`
  547–557, `_read_text_limited` 559–569. Лимиты поиска 213–217.
- Тексты, которые нельзя менять: «Ошибка: », «за пределы», «не найден»,
  «это не файл», «это не папка», «Папка пуста.», «безопасных», «Нашёл:»,
  «Ничего не нашёл по запросу», «Записал в », «Запомнил: », «без флагов».
- Платформа: `os.O_NOFOLLOW`, `O_NONBLOCK`, `dir_fd` — только POSIX;
  Windows-ветка обязательна по `hasattr`. `os.fstat`, `stat.S_ISREG`,
  `st_nlink` есть везде. `os.link` на Termux отсутствует.

## ЦЕЛЬ
Закрыть hardlink, FIFO/спецфайлы, лимиты размера/вывода и сузить TOCTOU,
не меняя нормальное поведение.

## ОГРАНИЧЕНИЯ
- Правь только `teddy/tools.py` и новый `tests/test_sandbox_hardening.py`.
- Не трогай другие файлы (доки, start.py, память, ассеты).
- Не добавляй зависимостей, не вызывай shell/subprocess из песочницы.
- Сохраняй стиль проекта: русские сообщения, тон 11–14, `from __future__`.
- После каждой записи — `ast.parse`/compileall.

## АРТЕФАКТ (точно)
1. Константы рядом с лимитами поиска:
   `_MAX_READ_BYTES = 200_000`, `_MAX_WRITE_CHARS = 200_000`,
   `_MAX_LIST_ENTRIES = 200`, `_MAX_RESULT_CHARS = 20_000`.
2. Приватный метод `Toolbox._open_regular(self, target: Path, flags: int) -> int`:
   - добавляет `os.O_CLOEXEC`, `os.O_NOFOLLOW`, `os.O_NONBLOCK`, если атрибут есть;
   - `fd = os.open(target, flags, 0o666)`; при `OSError` — закрыть (если открылся)
     и поднять `ValueError` с русским текстом;
   - `st = os.fstat(fd)`;
   - если не `stat.S_ISREG(st.st_mode)` → закрыть, `ValueError`:
     `"«{target.name}» — это не обычный файл. Тедди работает только с текстовыми файлами."`;
   - если `st.st_nlink > 1` → закрыть, `ValueError`:
     `"Тедди не трогает файлы, у которых есть двойник в другом месте. Скопируй нужное внутрь проекта."`;
   - вернуть fd. Импорт `stat` — stdlib.
3. `read_file`: после `_safe_path`/`exists()`/`is_file()` открыть через
   `_open_regular(..., os.O_RDONLY)`, прочитать не больше `_MAX_READ_BYTES`
   (через `os.read` циклом или `os.fdopen(fd, "rb")` + `.read(limit)`),
   декодировать `utf-8`, `errors="replace"`; `fd` закрывается всегда
   (`try/finally` или `with os.fdopen`). Если файл больше лимита — вернуть
   прочитанное + `"\n… Файл большой — показал начало."`. Ошибки `ValueError`
   пусть ловит `run` (он уже переводит их в «Ошибка: …»).
4. `write_file`: `mkdir(parents=True, exist_ok=True)`; отказ, если
   `target == self.root` или `target.is_dir()` (сохранить текущий текст);
   `text = str(text)`; если `len(text) > _MAX_WRITE_CHARS` — вернуть
   текст больше 200 000 байт (200 КБ) отвергается;
   открыть `_open_regular(..., os.O_WRONLY | os.O_CREAT)` — без `O_TRUNC`,
   записать `text.encode("utf-8")` циклом `os.write`, закрыть.
   На POSIX `O_NONBLOCK` + `fstat` до записи не дают заблокироваться на FIFO;
   на Windows флагов нет — просто `os.open`/`fstat`.
5. `list_files`: после сортировки ограничить `_MAX_LIST_ENTRIES`; если
   записей больше — добавить строку `"… и ещё N."` (N — сколько не показали).
   Каталоги по-прежнему с `/`.
6. `search_files` / `_read_text_limited`: до чтения проверять
   `stat.S_ISREG` и `st_nlink == 1` (через `file.stat()` в `try/except OSError`),
   пропускать иначе; лимит `_MAX_FILE_BYTES` оставить. FIFO не должен
   открываться.
7. `Toolbox.run`: после получения `result` (и после обработки
   `UNKNOWN_TOOL_PREFIX`) если это `str` и `len(result) > _MAX_RESULT_CHARS`,
   обрезать до лимита и дописать `"\n… Ответ оказался длинным — показал начало."`.
8. Тесты `tests/test_sandbox_hardening.py` (stdlib, `unittest`, временный корень
   через `tempfile.TemporaryDirectory`, `Toolbox(root)`), не меньше 12:
   - нормальный файл читается и пишется; `st_nlink == 1` не отвергается;
   - hardlink на файл вне корня: чтение и запись отвергаются, внешний файл
     не изменён (`skipUnless(hasattr(os, "link"))`);
   - FIFO: `read_file` отказывает; `write_file` и `search_files` не блокируют
     — вызывать в отдельном процессе `python -c` с `timeout=10`
     (`skipUnless(hasattr(os, "mkfifo"))`), проверять код возврата и русский
     текст; тест не должен вешать весь набор;
   - большой файл (250 000 символов) читается с пометкой и не длиннее
     ~200 100 символов; большой текст на запись отвергается;
   - `list_files` на 250 файлах ограничен и содержит «и ещё»;
   - `echo` с длинной строкой через `run` обрезан и содержит пометку;
   - symlink на файл внутри корня по-прежнему читается (регрессия);
   - ошибки начинаются с «Ошибка:» и содержат кириллицу (без английских
     `embedded null`/`Errno`).
   Windows-специфичные тесты — с `skipUnless`, без падений.

## ПРИЁМКА
- `uv run --python 3 python -m compileall -q teddy/tools.py tests/test_sandbox_hardening.py`
- `uv run --python 3 python -m unittest discover -s tests -p "test_sandbox_hardening.py" -v` — все зелёные.
- `uv run --python 3 python -m unittest discover -s tests -p "test_sandbox*.py"` — зелёные.
- Никаких новых зависимостей, никаких правок вне двух файлов.

## НЕ ДЕЛАТЬ
- Не переписывать `_safe_path`, `SAFE_COMMANDS`, `_PATH_COMMANDS`.
- Не менять тексты существующих ошибок и поведение `cat`/`ls`/`echo`.
- Не лечить Windows-специфику путей (UNC/8.3) — только честно не ломать.
- Не коммитить, не пушить, не обновлять CHANGELOG/PLAN/доки — это L3.

## ВЕРНУТЬ
Список изменений с `файл:строка`, точные команды и результаты, отклонения и
сомнения. Если что-то в контракте не сходится с кодом — скажи, не выдумывай.
