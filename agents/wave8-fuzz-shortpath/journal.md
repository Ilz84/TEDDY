# Журнал волны 8: fuzz-shortpath-fix

Дата: 2026-12-09. Владелец: ilz84. Ветка: `agent/ilz84/fuzz-shortpath-fix`.
Claim: `fuzz-shortpath-fix` (реестр `claims`, TTL 3600).

## Что и зачем

**Проблема:** на Windows 11 с кириллическим профилем пользователя
(`C:\Users\Прохор`) полный прогон юнит-тестов давал `FAILED (errors=28)` —
все 28 в `tests/test_sandbox_fuzz.py`. Причина: `tempfile.TemporaryDirectory()`
возвращает короткий 8.3-путь (`C:\Users\6475~1\...`), а
`FuzzBaseTest.expected_target()` резолвит путь в длинное представление;
`Path.relative_to` сравнивает посимвольно → ложный `ValueError`.
Продакшн-код песочницы (`teddy/tools.py`) корректен и не менялся.

**Влияние:** врата приёмки §6.3 («все unittest зелёные») были невыполнимы
на основном ПК — это блокер для любой волны. Продукт не задет
(selftest 25/25, doctor без fail и до правки).

**Решение:** вариант 1 из `strategy.md` — `self.base = Path(self._tmp.name).resolve()`
в `FuzzBaseTest.setUp` + поясняющий комментарий. Все проверки свойств
фазза (канарейки, снимок внешнего дерева, `relative_to` корня, NUL-ошибки)
остались строгими — ослабления нет.

## Как проверено (команды + вывод)

| Команда | Результат |
|---|---|
| `uv run --python 3.11 python -c "import ast; ast.parse(open('tests/test_sandbox_fuzz.py', encoding='utf-8').read())"` | `AST OK` |
| `uv run --python 3.11 python -m unittest tests.test_sandbox_fuzz -v` | `Ran 10 tests` — все `ok` |
| `uv run --python 3.11 python -m compileall -q start.py teddy tools` | rc 0 (`COMPILE_OK`) |
| `uv run --python 3.11 python -m unittest discover -s tests` | `Ran 280 tests — OK (skipped=18)` |
| `uv run --python 3.11 python start.py --selftest` | `25/25 PASS` |
| `uv run --python 3.11 python start.py doctor` | без fail (все «?») |

18 skip'ов — symlink-тесты на Windows (требуют прав администратора), это
дизайн тестов, не регрессия.

## Влияние на ассеты

Нет. Ассеты мишки не тронуты; гейты G0–G6 не затрагиваются.

## Риск регрессии и обратимость

- Изменение только в тестовой инфраструктуре (один файл, `setUp`).
- Обратимость: revert одного файла/коммита.
- Остаточный риск: на машинах, где `resolve()` меняет путь иначе (сетевые
  диски), тест мог бы дать иные представления — но `_safe_path` в продакшн
  резолвит так же, поэтому представления совпадают по построению.

## Отклонённые варианты

- Обёртка `relative_to` в try/except — запутывает проверку (strategy.md §3.2).
- Skip на кириллических профилях — маскирует проблему, слепое пятно (§3.3).
- Правка `teddy/tools.py` — продакшн-код корректен (§3.4).

## Артефакты волны

- `agents/wave8-fuzz-shortpath/strategy.md`
- `agents/wave8-fuzz-shortpath/plan.md`
- `agents/wave8-fuzz-shortpath/prompts/t1-fuzz-shortpath-fix.md`
- Изменённый файл: `tests/test_sandbox_fuzz.py`
