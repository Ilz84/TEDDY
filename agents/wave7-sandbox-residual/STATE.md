# Волна 7 — состояние для продолжения в новой сессии

**Ветка:** `agent/ilz84/sandbox-residual` (от master `baaed67`)
**Claim:** `sandbox-residual`, owner `ilz84`
**Статус:** код, тесты, L4-документы готовы; врата зелёные; ожидается
независимое ревью, затем squash-merge и release claim.

## Что сделано

- **L1 — лимиты истории** (`teddy/memory.py`, `tests/test_memory.py`):
  200 сообщений, 20 000 символов на сообщение (пометка «… сообщение сокращено.»
  входит в лимит), 400 000 суммарно; лимиты и в `add_message`, и в `load`;
  формат `memory.json` прежний; ведущие `tool`-сообщения после обрезки удаляются.
- **L2 — `list_files`** (`teddy/tools.py`, `tests/test_sandbox_hardening.py`):
  имена symlink с целью вне корня или неразрешимой скрываются; внутренние и
  обычные записи видны; лимит 200 и «… и ещё N.» считаются по видимым.
- **L3 — покрытие** (продакшн не менялся):
  `tests/test_doctor_cli.py` (3), `tests/test_render_states.py` (2),
  `tests/test_loop_edges.py` (3), `tests/test_quests.py` (2).

## Врата (фактические, после всех правок)

```
uv run --python 3 python -m compileall -q start.py teddy tests tools design/tools
uv run --python 3 python start.py --selftest          # 25/25 PASS
uv run --python 3 python -m unittest discover -s tests  # 278 OK (skipped=3)
uv run --python 3 python tools/build_docs.py --check    # код 0
uv run --python 3 python start.py doctor               # exit 0
```

## Что осталось

1. **Независимое ревью** @oracle. Если дневной лимит API всё ещё превышен —
   запросить у владельца явное разрешение на merge под самообзор и записать
   это в журнал (как в волне 6).
2. **Merge:** commit `agent/ilz84/sandbox-residual`, push, `git fetch`,
   проверить origin/master, squash-merge, врата на слитом master, push,
   `uv run --python 3 python tools/claim.py release sandbox-residual --owner ilz84`.

## L4-документы (готово)

- `CHANGELOG.md` [Unreleased]: лимиты истории памяти, скрытие внешних symlink,
  регрессионное покрытие; счётчик тестов 258→**278**.
- `PLAN.md` §16: пункт «Безопасность песочницы» остаётся `[ ]` (TOCTOU
  родителя, гонка hardlink, Windows-флаги не закрыты); аннотация волны 7.
- `ROADMAP.md`: 258→**278**; `AGENT_TEAM_PROMPT.md` §1/§5.3: 258→**278**.
- `docs/sandbox-review-checklist.md`: закрытые пункты перенесены в §8,
  новый остаток — `tool_calls` вне лимита 400 000.
- `agents/wave7-sandbox-residual/journal.md` — стратегия A, L1–L3, отклонение
  `doctor --fix`, врата 278/25, остаточные риски, Python 3.14.

## Незакоммиченные файлы

Нет: всё подготовлено к коммиту в ветке.

## Остаточные риски после волны

- TOCTOU родительского каталога: финальный компонент защищён `O_NOFOLLOW`,
  родитель — нет; на Windows флагов нет.
- Гонка hardlink после `fstat`: файл со `st_nlink == 1` может получить внешнюю
  ссылку между проверкой и записью.
- Windows-пути (UNC, регистр, 8.3) в CI не проверяются.
- Битый внутренний symlink с несуществующей целью остаётся видимым.

## Окружение

Termux: `uv run --python 3.11` недоступен, всё через `uv run --python 3`
(Python 3.14.10). stdlib-only, без force-push, ассеты заморожены.
