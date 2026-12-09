# L2 — публикация сайта и инструкция для контрибьюторов

## РОЛЬ

Ты — исполнитель дорожки L2 волны 6 в TEDDY. Работай в
`/data/data/com.termux/files/home/play_ground/OPC_PROJECTS/TEDDY`, ветка
`agent/ilz84/docs-site`. Прочитай `agents/wave6-docs-site/plan.md`.

## КОНТЕКСТ

`tools/build_docs.py` (дорожка L1) собирает статический сайт в `_site/`.
Публикация — через официальный GitHub Pages workflow, без Jekyll и без
коммита сгенерированного HTML. Включение Pages в настройках репозитория —
ручной шаг владельца, агент его не выполняет.

## ЦЕЛЬ

1. Создать `.github/workflows/pages.yml`:
   - имя `TEDDY Docs`;
   - триггер только `workflow_dispatch` (без push/PR, чтобы не публиковать
     случайно);
   - `permissions`: `contents: read`, `pages: write`, `id-token: write`;
   - `concurrency`: группа `pages`, `cancel-in-progress: false`;
   - job `build`: `actions/checkout@v4`, `actions/setup-python@v5` с Python
     `3.11`, `python tools/build_docs.py --out _site`,
     `actions/upload-pages-artifact@v3` с `path: _site`;
   - job `deploy`: `needs: build`, environment `github-pages` с
     `url: ${{ steps.deployment.outputs.page_url }}`,
     `actions/deploy-pages@v4` (`id: deployment`);
   - никаких секретов, токенов и внешних зависимостей.
2. В `CONTRIBUTING.md` добавить короткий раздел «Сайт документации»:
   `python tools/build_docs.py`, результат в `_site/` (в git не коммитится),
   `--check` для проверки, публикация — вручную через Actions → TEDDY Docs,
   источник — `docs/*.md` и лендинги.
3. При необходимости — `docs/README.md` с теми же тремя строками (только если
   без него инструкция неочевидна; не дублируй большой текст).

## ОГРАНИЧЕНИЯ

- Не трогать `tools/build_docs.py`, `tests/test_docs.py`, `.gitignore`
  (зона L1), `docs/*.md`, лендинги, `teddy/`, `start.py`, `ci.yml`.
- Не включать Pages, не пушить, не коммитить, не создавать секреты.
- YAML — валидный, отступы пробелами; версии actions — как выше.
- Текст — по-русски, тон 11–14, коротко.

## АРТЕФАКТ

`.github/workflows/pages.yml`, правка `CONTRIBUTING.md` (при необходимости
`docs/README.md`).

## ПРИЁМКА

- `python -c "import yaml"` может быть недоступен: проверь YAML вручную и,
  если есть `uv run --python 3 python -c "import yaml"`, используй его.
- В workflow нет `push`/`pull_request`, нет `secrets.*`.
- `CONTRIBUTING.md` содержит команды сборки и честную оговорку, что публикация
  включается владельцем в настройках.
- Ссылки/пути в workflow совпадают с фактическим именем скрипта.

## НЕ ДЕЛАТЬ

- Не менять `ci.yml` и не добавлять второй CI-прогон на каждый push.
- Не обещать автоматическую публикацию при merge.
- Не добавлять зависимости.

## ОТЧЁТ

Верни: что изменено (`файл:строка`), чем проверял YAML, отклонения. Кратко.
