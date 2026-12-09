[РОЛЬ] Ты — Исполнитель (§3 AGENT_TEAM_PROMPT.md). Работаешь над TEDDY
(§§1, 7). Владелец: ilz84, ветка `agent/ilz84/landing-mono-glyphs`,
claim: `landing-mono-glyphs`.

[КОНТЕКСТ] Жалоба владельца: ASCII-анимация питомца на лендинге
(docs/index.html, docs/index.en.html) визуально сдвинута. Диагностика
(strategy.md): моноширинный стек `--mono` есть, но глифы кадров
`◉ U+25C9, ω U+03C9, ▔ U+2594, ▓ U+2593, ▒ U+2592, ▂ U+2582`
отсутствуют в части моно-шрифтов → браузер подставляет их из fallback с
иной шириной. Усилитель: `.pet-pre` центрирует контент через
`display: grid; place-items: center`. Кадры загружены из замороженных
cel-ассетов; менять их нельзя (гейты). План: `agents/wave9-landing-mono/plan.md`.

[ЦЕЛЬ] Колонки ASCII-арта выровнены на всех типовых системах без правки
кадров — только через CSS `.pet-pre` и переменную `--pet-mono`.

[ОГРАНИЧЕНИЯ] §7: ассеты мишки заморожены — кадры/JS не менять; Python
только через `uv run --python 3.11 python …`; пользовательские строки
лендинга не переписывать; песочницу/продакшн-код не трогать. Зона записи:
`docs/index.html`, `docs/index.en.html`, `agents/wave9-landing-mono/*`.

[АРТЕФАКТ] Правки CSS в обоих лендингах:
1) В `:root` добавить:
   `--pet-mono: "Cascadia Mono", "JetBrains Mono", "Fira Mono", Menlo, "DejaVu Sans Mono", "Courier New", monospace;`
2) `.pet-pre` → `font-family: var(--pet-mono);` и добавить:
   `white-space: pre; letter-spacing: 0; font-variant-ligatures: none;
   font-feature-settings: normal; font-synthesis: none; overflow-x: auto;`
3) Удалить из `.pet-pre` `display: grid; place-items: center;`
   (оставить `text-align: left`, `min-height`, `margin: 0`).
Оба файла синхронно (EN-версия — тот же блок CSS). Комментарий в CSS,
почему отдельная переменная (покрытие блок-глифов).

[ПРИЁМКА]
1. `uv run --python 3.11 python tools/build_docs.py --check` → rc 0.
2. `uv run --python 3.11 python -m unittest discover -s tests` → все зелёные.
3. `uv run --python 3.11 python start.py --selftest` → 25/25 PASS.
4. `uv run --python 3.11 python start.py doctor` → без fail.
5. Отметить в journal.md: «требуется визуальная приёмка владельца в
   браузере» (решение за владельцем — review-workflow).

[ИНСТРУМЕНТЫ] Читать, а не угадывать: `docs/index.html` (CSS-блок и
`.pet-pre`), `docs/index.en.html` (синхронная правка), `assets/pets/bear/baby/idle.cel.json`
(список глифов), `tools/build_docs.py` (как проверяется сборка). Правки —
через apply_diff точечными блоками; после записи — ast-проверка не нужна
(HTML), вместо неё `build_docs.py --check` и `test_docs.py`.

[НЕ ДЕЛАТЬ] Не менять кадры, STAGES-массивы JS, тексты и структуру
лендинга; не трогать замороженные ассеты и гейты; не добавлять
веб-шрифты/бинарные файлы; не выходить за зону записи; не править
CHANGELOG.md/PLAN.md.
