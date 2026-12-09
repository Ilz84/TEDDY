# Журнал волны 9: landing-mono-glyphs

Дата: 2026-12-09. Владелец: ilz84. Ветка: `agent/ilz84/landing-mono-glyphs`.
Claim: `landing-mono-glyphs` (TTL 3600).

## Что и зачем

**Проблема (от владельца):** ASCII-анимация питомца на странице-визитке
визуально сдвинута — колонки глаз/морды «едут».

**Диагностика:** моноширинный шрифт на лендинге был задан (`--mono`), но
кадры содержат глифы `◉ U+25C9, ω U+03C9, ▔ U+2594, ▓ U+2593, ▒ U+2592,
▂ U+2582`, которых нет в части моно-шрифтов (Consolas/Cascadia на части
систем, ui-monospace Safari). Браузер подставляет недостающие глифы из
fallback-шрифта с другой шириной → колонки ломаются. Усилитель проблемы —
центрирование `.pet-pre` через `display: grid; place-items: center`,
маскирующее разную ширину строк.

**Решение (вариант 3 из strategy.md):** только CSS, кадры не тронуты
(ассеты заморожены, гейты не требуются):
- новая переменная `--pet-mono` со стеком шрифтов, имеющих полное покрытие
  блок-глифов (Cascadia Mono → JetBrains Mono → Fira Mono → Menlo →
  DejaVu Sans Mono → Courier New → monospace);
- `.pet-pre`: `white-space: pre` (запрет переноса), `letter-spacing: 0`,
  `font-variant-ligatures: none`, `font-feature-settings: normal`,
  `font-synthesis: none`, `overflow-x: auto` (узкие экраны — скролл);
- убрано grid-центрирование, выравнивание строго слева.

Изменены только `docs/index.html` и `docs/index.en.html` (синхронно).

## Как проверено

| Команда | Результат |
|---|---|
| `uv run --python 3.11 python tools/build_docs.py` | «сборка … сайт … проверка воспроизводимости: файлы идентичны» |
| `uv run --python 3.11 python tools/build_docs.py --check` | rc 0 (`BUILD_CHECK_OK`) |
| `uv run --python 3.11 python -m unittest discover -s tests` | `Ran 280 tests — OK (skipped=18)` |
| `uv run --python 3.11 python start.py --selftest` | `25/25 PASS` |
| `uv run --python 3.11 python start.py doctor` | rc 0 (`DOCTOR_OK`) |

## Влияние на ассеты

Нет. Кадры в разметке и STAGES-массивы JS не изменялись; побайтовая сверка
кадров с `Pet.frames("idle")` (волна 6) остаётся валидной — это покрывает
`tests/test_docs.py` (воспроизводимость сборки) и ручную сверку волны 6.

## Риск регрессии и обратимость

- Только визуальные изменения лендинга; обратимость — revert двух файлов.
- **Требуется визуальная приёмка владельца в браузере** (review-workflow:
  решение за владельцем): колонки ◉/ω выровнены на его системе (Windows:
  Cascadia Mono/Consolas), желательно и во втором браузере.
- Остаточный риск (strategy.md §4): система вообще без шрифтов с покрытием
  блок-глифов — тогда эскалация к варианту 2 (self-hosted woff2, решение
  владельца).

## Отклонённые варианты

- Замена глифов кадров на ASCII — ассеты заморожены, нужны гейты G2–G5.
- Self-hosted веб-шрифт — избыточно для первой итерации (бинарный файл,
  лицензия); резерв при остаточном сдвиге.

## Артефакты волны

- `agents/wave9-landing-mono/strategy.md`
- `agents/wave9-landing-mono/plan.md`
- `agents/wave9-landing-mono/prompts/t1-landing-mono-glyphs.md`
- Изменённые файлы: `docs/index.html`, `docs/index.en.html`
