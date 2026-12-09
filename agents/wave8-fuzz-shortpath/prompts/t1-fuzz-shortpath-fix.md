[РОЛЬ] Ты — Исполнитель (§3 AGENT_TEAM_PROMPT.md). Работаешь над TEDDY
(см. AGENT_TEAM_PROMPT.md §§1, 7). Владелец задачи: ilz84, ветка
`agent/ilz84/fuzz-shortpath-fix`, claim: `fuzz-shortpath-fix`.

[КОНТЕКСТ] На Windows 11 с кириллическим профилем (`C:\Users\Прохор`)
`tempfile.TemporaryDirectory()` возвращает короткий 8.3-путь
(`C:\Users\6475~1\...`). В `tests/test_sandbox_fuzz.py` метод
`FuzzBaseTest.expected_target()` резолвит путь (`Path.resolve()` → длинное
представление), а `self.base` остаётся коротким. `Path.relative_to`
сравнивает посимвольно → `ValueError` → 28 ложных ошибок в
`PathFuzzTest` и `WritePropertyTest`. Продакшн-код песочницы корректен.
Selftest 25/25 и doctor зелёные. Стратегия и план волны:
`agents/wave8-fuzz-shortpath/{strategy.md,plan.md}` (выбран вариант 1).

[ЦЕЛЬ] Сделать `uv run --python 3.11 python -m unittest discover -s tests`
полностью зелёным на Windows с кириллическим профилем, не ослабив ни одной
проверки фазза.

[ОГРАНИЧЕНИЯ] Инварианты §7: Python только через
`uv run --python 3.11 python …`; песочницу не ослаблять; продакшн-код
(`teddy/`, `start.py`), ассеты и другие тесты не трогать. Проверки свойств
фазза (канарейки, снимок снаружи, `relative_to` корня) должны остаться
строгими — правка только выравнивает представления путей.

[АРТЕФАКТ] Изменение одного файла `tests/test_sandbox_fuzz.py`:
в `FuzzBaseTest.setUp` — `self.base = Path(self._tmp.name).resolve()`
и комментарий с объяснением (8.3-имена Windows при не-ASCII профиле).

[ПРИЁМКА]
1. `uv run --python 3.11 python -m compileall -q start.py teddy tools` → rc 0.
2. `uv run --python 3.11 python start.py --selftest` → `25/25 PASS`.
3. `uv run --python 3.11 python -m unittest discover -s tests -v` → все
   зелёные, 0 errors/0 failures (skip'ы symlink на Windows — норма).
4. `uv run --python 3.11 python start.py doctor` → без fail.
Каждая команда — с фактическим выводом в `journal.md` волны.

[ИНСТРУМЕНТЫ] Читать, а не угадывать: `tests/test_sandbox_fuzz.py`
(целиком), `teddy/tools.py` (`_safe_path`) — для сверки семантики.
Правка через apply_diff, не переписывать файл целиком. После записи —
проверка, что файл синтаксически валиден
(`ast.parse`), затем приёмка §[ПРИЁМКА].

[НЕ ДЕЛАТЬ] Не менять `teddy/tools.py` и любой продакшн-код; не ослаблять
assert'ы теста; не добавлять skip-условия для кириллицы; не трогать
CHANGELOG.md/PLAN.md (горячие файлы — Оркестратор); не выходить за зону
записи `tests/test_sandbox_fuzz.py` + журнал волны.
