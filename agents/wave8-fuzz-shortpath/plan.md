# План волны 8: fuzz-shortpath-fix

Горизонт: **S** (1–2 часа работы). Ветка: `agent/ilz84/fuzz-shortpath-fix`
(squash-merge в `master` после приёмки). Задача: `fuzz-shortpath-fix`
(claim-реестр, owner ilz84). Стратегия: `strategy.md` (вариант 1 — резолв
базового пути в `setUp`).

## Задача T1. Исправить ложные ошибки фазза на Windows/кириллица

- **Вход:** 28 ошибок `test_sandbox_fuzz.py` (8.3-путь temp vs резолвнутый
  путь в `expected_target`), база `master` c81aa36 зелёная по selftest/doctor.
- **Шаги:**
  1. В `FuzzBaseTest.setUp` (`tests/test_sandbox_fuzz.py`) заменить
     `self.base = Path(self._tmp.name)` на
     `self.base = Path(self._tmp.name).resolve()` — все производные
     (`self.root`, `self.outside`) и `expected_target()` окажутся в одном
     представлении пути.
  2. Комментарий в `setUp`, почему resolve обязателен (8.3-имена Windows
     при не-ASCII профиле).
- **Контракт:** меняется только тестовая инфраструктура; продуктовый код,
  песочница, ассеты — не тронуты.
- **Зона записи:** `tests/test_sandbox_fuzz.py` (один писатель: ilz84).
- **Тесты:** полный прогон `unittest discover` — все зелёные; отдельный
  прогон `tests.test_sandbox_fuzz` — 10/10 (3 skip symlink на Windows).
- **DoD:**
  - `uv run --python 3.11 python -m compileall -q start.py teddy tools` → 0;
  - `uv run --python 3.11 python start.py --selftest` → 25/25;
  - `uv run --python 3.11 python -m unittest discover -s tests -v` → все
    зелёные, 0 errors;
  - `uv run --python 3.11 python start.py doctor` → без fail.
- **Зависимости:** нет.
- **Риски и обратимость:** риск регрессии минимален (тест-инфра);
  обратимость — revert одного файла.

## Верификация (независимый прогон после T1)

Тот же набор команд §DoD + просмотр вывода на предмет skip/ошибок; запись
в `journal.md`.

## Вне зоны (этой волной не делается)

- CHANGELOG/PLAN — горячие файлы, правит Оркестратор при merge.
- Дополнительные лимиты песочницы (TOCTOU/hardlink) — отдельные задачи
  из PLAN §16.
