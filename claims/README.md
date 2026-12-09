# Реестр задач команды агентов (`claims`)

Механизм координации нескольких агентов, работающих с одного репозитория
**с разных ПК**: гарантирует, что одну задачу берёт **ровно один** агент, что
прогресс не теряется при передаче задачи и что упавший агент не блокирует
очередь. Основа — отдельная git-ветка `claims` и атомарный claim через push
(**compare-and-swap**, без брокеров и без `gh`).

Полное описание политики — `AGENT_TEAM_PROMPT.md` §6.7.

## Модель

- **Ветка `claims`** (orphan) — единственный источник правды.
- Задача = файл `claims/<task-id>.json` в этой ветке.
- Схема записи:

  ```json
  {
    "task_id": "wave2-docs-qwen-bakeoff",
    "owner": "pc1",
    "pc_id": "pc1",
    "branch": "agent/pc1/wave2-docs-qwen-bakeoff",
    "started_at": "2026-12-09T10:00:00Z",
    "heartbeat_at": "2026-12-09T10:05:00Z",
    "ttl_seconds": 1800,
    "head": "9f1c...40hex...",
    "head_branch": "agent/pc1/wave2-docs-qwen-bakeoff",
    "progress": "собран корпус, идёт слепой bake-off",
    "prev_owners": ["pc0"],
    "note": ""
  }
  ```

- `ttl_seconds` — срок лизы. Пока `heartbeat_at` свежее `ttl`, задача занята.
  Просроченную лизу можно перехватить.
- `head` / `head_branch` — **checkpoint**: последний зафиксированный коммит
  ветки исполнителя. Именно здесь принимающий продолжит.
- `progress` — короткая заметка «что уже сделано».
- `prev_owners` — история передачи задачи между агентами.

## Почему это атомарно

Взятие задачи — это `git push origin claims`. Если между чтением и push'ем
ветку сдвинул другой агент, git отклонит push (non-fast-forward). Это и есть
compare-and-swap: победитель ровно один. `tools/claim.py` при отказе
перечитывает ветку и повторяет (до 5 раз), а при стабильном конфликте сообщает
`held_by_other`.

## Защита от потери прогресса (handover)

- Пока агент работает, он **регулярно пушит свою ветку** и вызывает
  `heartbeat` — так `head` и `progress` в реестре отражают реальный чекпоинт.
  Работа всегда лежит **на remote**, а не только локально: падение ПК прогресс
  не теряет.
- Задача, чья лиза истекла, может быть **перехвачена**: `claim` берёт её
  заново, **сохраняя** `prev_owners`, `head` и `progress` предшественника.
- Явная передача — `takeover`: требует, чтобы лиза истекла (или `--force`),
  переносит историю и печатает инструкцию `RESUME` — как принять ветку
  предшественника и продолжить с его чекпоинта.

## Команды

Из корня репозитория (через uv, как принято в проекте):

```bash
# один раз: создать ветку claims
uv run --python 3.11 python tools/claim.py init

# взять задачу
uv run --python 3.11 python tools/claim.py claim <task-id> \
    --owner pc1 --branch-name agent/pc1/<task-id>-<topic> --ttl 1800

# держать лизу живой и фиксировать чекпоинт (периодически, пока работаешь)
uv run --python 3.11 python tools/claim.py heartbeat <task-id> --owner pc1 \
    --progress "сделал X, дальше Y"

# перехватить просроченную задачу с сохранением прогресса
uv run --python 3.11 python tools/claim.py takeover <task-id> --owner pc2
uv run --python 3.11 python tools/claim.py takeover <task-id> --owner pc2 --force  # даже активную

# посмотреть реестр
uv run --python 3.11 python tools/claim.py list
uv run --python 3.11 python tools/claim.py status <task-id>

# освободить после merge
uv run --python 3.11 python tools/claim.py release <task-id> --owner pc1

# снять просроченные лизы
uv run --python 3.11 python tools/claim.py reap
```

## Коды возврата

| Код | Значение |
|---|---|
| `0` | успех (задача взята/освобождена/обновлена) |
| `2` | `held_by_other` — задача занята другим агентом, **не брать** |
| `1` | ошибка (нет git, нет ветки, не владелец и т.п.) |

## Автоснятие просроченных лиз

`.github/workflows/claims-reap.yml` запускает `reap` **раз в 4 часа**
(`cron: '0 */4 * * *'`) и вручную (`workflow_dispatch`). Нужен включённый
GitHub Actions и право `contents: write`. Если Actions недоступны — повесьте
свой планировщик (cron / Планировщик задач Windows) на ту же команду раз в 4 ч.
*Планировщик GitHub отключается после ~60 дней без активности в репозитории.*

## Переменные окружения (необязательно)

- `TEDDY_CLAIMS_REMOTE` — имя remote (по умолчанию `origin`).
- `TEDDY_CLAIMS_BRANCH` — имя ветки-реестра (по умолчанию `claims`).
- `TEDDY_CLAIMS_DIR` — подпапка внутри ветки (по умолчанию `claims`).
- `TEDDY_AGENT_NAME` / `TEDDY_AGENT_EMAIL` — идентичность коммитов реестра.

## Ограничения и правила

- Реестр не заменяет зоны записи: **один писатель на зону** всё равно обязателен
  (`AGENT_TEAM_PROMPT.md` §6.1), иначе merge-конфликты неизбежны.
- Горячие файлы (`CHANGELOG.md`, `PLAN.md`) правит только Оркестратор.
- Локальные часы ПК не источник правды: время берётся в момент push, задним
  числом чужие лизы не переписываются.
- `claims/README.md` и `claims/_template.json` — заготовки в `master`; сами
  claim-файлы живут **только** на ветке `claims`.
