# L3 — English README и английский лендинг

## РОЛЬ

Ты — исполнитель дорожки L3 волны 5 в TEDDY. Задача — полноценная английская
документация для иностранного учителя, без машинного перевода. Не коммить и не
пушить.

## КОНТЕКСТ

- Проект: `/data/data/com.termux/files/home/play_ground/OPC_PROJECTS/TEDDY`,
  ветка `agent/ilz84/i18n-en`.
- Прочитай: `agents/wave5-i18n/strategy.md`, `plan.md`, `README.md`,
  `docs/index.html`, `CONTRIBUTING.md`, `NOTICE`, `LICENSE-CONTENT`,
  `CITATION.cff`, `PRIVACY.md`.
- Python 3.11 на Termux нет: команды через `uv run --python 3 python …`.
- Ассеты (`docs/screenshot.svg`, палитра лендинга) не трогать.

## ГРАНИЦЫ ЗАПИСИ

Разрешено менять только:

- `README.md` — добавить переключатель языка в начало, остальной русский текст
  не переписывать;
- `README.en.md` (новый) — полный английский перевод;
- `docs/index.html` — добавить переключатель языка и `hreflang`, русский текст
  не переписывать;
- `docs/index.en.html` (новый) — полный английский перевод лендинга;
- `CONTRIBUTING.md` — короткий раздел о переводах.

Запрещено: код, `teddy/`, тесты, `CHANGELOG.md`, `PLAN.md`, `ROADMAP.md`,
`AGENT_TEAM_PROMPT.md`, ассеты, лицензионные файлы (только ссылки на них).

## ТРЕБОВАНИЯ

### README.en.md

- Перевести весь `README.md`: заголовок, быстрый старт (Windows/Termux/Linux/
  macOS/portable/zip), команды (таблица), «Если что-то не работает», уровни,
  питомец, для учителей, мозг, приватность, лицензии.
- Команды, пути, имена файлов, код, названия уровней-команд — **не переводить**
  (`python start.py`, `--plain`, `TEDDY_LANG`, `docs/...`).
- Ссылки: `docs/index.en.html`, `docs/teacher-guide.md` (пометить «in Russian»),
  `docs/school-checklist.md` (пометить), `LICENSE`, `NOTICE`,
  `LICENSE-CONTENT`, `PRIVACY.md`.
- Тон: простой английский для учителя/ребёнка 11–14, «you», короткие фразы.
- В начале — `English | [Русский](README.md)`, в русском README —
  `[English](README.en.md) | Русский`.
- Раздел «License and attribution»: код MIT (`LICENSE`), контент CC BY-SA 4.0
  (`LICENSE-CONTENT`), атрибуция автору и ссылка на русский оригинал
  (`README.md`); перевод — производная, та же лицензия.

### docs/index.en.html

- Полный перевод видимого текста `docs/index.html`: `title`, `meta
  description`, заголовки, абзацы, подписи, `alt`, `aria-label`, футер.
- Сохранить структуру, CSS, классы, разметку, анимацию и ассеты; `<html
  lang="en">`; переключатель `Русский` → `index.html`; в русском лендинге —
  ссылка `English` → `index.en.html`; в обоих `<link rel="alternate"
  hreflang="ru|en">`.
- Не добавлять внешние ресурсы и новые обещания; числа уровней/команд — как в
  оригинале.

### CONTRIBUTING.md

Добавить раздел «Переводы» (по-русски, для контрибьюторов): каталоги
`teddy/locales/*.json`, `TEDDY_LANG`, ключи плоские, плейсхолдеры, паритет
ru/en, машинные маркеры не переводить, контент — CC BY-SA с атрибуцией.
Ссылку на `agents/wave5-i18n/plan.md` не добавлять (это рабочий артефакт).

## ПРОВЕРКА

- `uv run --python 3 python - <<` скрипт: оба HTML парсятся `html.parser`,
  в `index.en.html` есть `lang="en"` и ссылка на `index.html`, в `index.html` —
  ссылка на `index.en.html`; все относительные ссылки из README.en существуют
  (проверить пути).
- В `README.en.md` и `index.en.html` нет кириллицы (кроме, если необходимо,
  названия русского оригинала в ссылке — лучше без).
- `git diff --stat` — только разрешённые файлы.

## ОТЧЁТ

Верни: файлы и объём, что переведено/добавлено, результаты проверок, ссылки,
которые могут быть спорными, и сомнения по тону.
