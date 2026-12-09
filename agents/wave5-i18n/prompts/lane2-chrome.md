# L2 — i18n: диагностика, отчёты, диалог и инструменты

## РОЛЬ
Ты — Исполнитель дорожки L2 волны 5 (i18n). Работаешь после L1: инфраструктура
`teddy/i18n.py` и каталоги `teddy/locales/{ru,en}.json` уже существуют.

## КОНТЕКСТ
- Репозиторий: TEDDY, детский оффлайн-питомец. Русский — язык по умолчанию.
- L1 перевёл хром `teddy/ui.py` и `start.py`, добавил `tr()` и каталоги.
- Твоя зона — остальной видимый текст: `teddy/checks.py`, `teddy/doctor.py`,
  `teddy/report.py`, `teddy/loop.py`, видимые ответы/ошибки `teddy/tools.py`, `teddy/ascii.py`
  (только `Pet.label()` — локализованные названия вида/стадии).
- Планы: `agents/wave5-i18n/plan.md`, `strategy.md`. Контракт L1:
  `prompts/lane1-i18n-core.md` — прочитай, чтобы использовать тот же API.

## ЦЕЛЬ
Вынести видимые пользователю строки перечисленных модулей в каталоги и
перевести на английский так, чтобы `TEDDY_LANG=en` давал понятный английский
вывод, а русский по умолчанию не изменился ни на символ.

## ОГРАНИЧЕНИЯ
- Границы записи: `teddy/checks.py`, `teddy/doctor.py`, `teddy/report.py`,
  `teddy/loop.py`, `teddy/tools.py`, `teddy/ascii.py`, `teddy/locales/ru.json`,
  `teddy/locales/en.json`, новый `tests/test_i18n_chrome.py`.
  НЕ трогай `teddy/i18n.py`, `teddy/ui.py`, `start.py`, `teddy/config.py`,
  README/docs/CONTRIBUTING, ассеты, `PLAN.md`/`CHANGELOG.md`.
- Никаких `tr()` на уровне модуля: только внутри функций/методов.
- **Не переводить машинные маркеры и контракты:**
  `"Ошибка:"`, `"Запомнил:"`, `"Нашёл"`, `UNKNOWN_TOOL_PREFIX`
  (`teddy/tools.py:21`), NLU-триггеры, `TOOL_SCHEMAS`, `build_system_prompt`
  (`teddy/config.py`), `BADGES`/`STAGE_NAMES`, selftest, логи, JSON-ключи,
  имена инструментов и параметров.
- Русские тексты в `ru.json` — дословно текущие; менять формулировки нельзя
  (тесты и тон уже выверены).
- Плейсхолдеры — `{name}`-стиль; набор плейсхолдеров в ru/en обязан совпадать.
- В английском: тон 11–14, «you», короткие фразы, без сленга и стектрейсов.
- Битый каталог не должен ронять игру (fallback уже в `tr`).
- `PET_KINDS`/`STAGE_NAMES` — внутренние стабильные id; переводи только их
  отображение (`pet.kind.bear`, `pet.stage.baby|teen|cryptic`), персистентные
  значения в `state.json`/`config.json` не меняй. Русский дефолт `Pet.label()`
  обязан остаться дословно прежним.

## АРТЕФАКТ
1. Строки в коде заменены на `tr("checks.…")`, `tr("doctor.…")`,
   `tr("report.…")`, `tr("loop.…")`, `tr("tools.…")`.
2. Ключи добавлены **парами** в `ru.json` и `en.json` (одинаковый набор).
3. `tests/test_i18n_chrome.py`: паритет ключей/плейсхолдеров, smoke
   `TEDDY_LANG=en` для `doctor`/`check`/`report`/`tools help`/`status`
   (нет кириллицы и ANSI в переведённом хроме, кроме неизбежных имён),
   русский дефолт не изменился (несколько ключевых строк), машинные маркеры
   остались при любом языке.
4. Отчёт: `файл:строка`, число добавленных ключей, команды и результаты.

## ПРИЁМКА
- `uv run --python 3 python -m compileall -q teddy tests` — OK.
- `uv run --python 3 python -m unittest discover -s tests -p "test_i18n*.py" -v`
  — все зелёные (включая тесты L1: паритет не сломан).
- `TEDDY_LANG=en uv run --python 3 python start.py --plain doctor` и
  `… --plain check` — английский текст, без ESC.
- `TEDDY_LANG=ru` — прежний русский вывод.
- Полный набор тестов не запускай: его прогонит Оркестратор.

## ИНСТРУМЕНТЫ
`uv run --python 3 python …` (Python 3.11 в Termux нет). После каждой записи
проверяй `ast.parse`/`json.load` — инструмент записи иногда портит файлы.

## НЕ ДЕЛАТЬ
- Не менять поведение, тайминги, песочницу, формат отчётов, структуру JSON.
- Не переводить квесты, методичку, README, `BADGES`/`STAGE_NAMES`.
- Не коммитить и не пушить.
