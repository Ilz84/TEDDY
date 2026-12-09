# Волна 11 — моноширинный ASCII-арт на лендинге

## Задача

Убрать «съезжающие» строки и полосы прокрутки в окне `> привет` на
<https://ilz84.github.io/TEDDY/>: арт должен быть ровным, моноширинным и
целиком помещаться в холсте при смене стадии.

## Причина

Системные шрифты из `--pet-mono` (`Cascadia Mono`, `Consolas`, …) не покрывают
часть блок-глифов (`◉`, `▔`, `▛`, `⌒`, `˙`). Браузер подставлял для них другой
шрифт с иным advance — колонки ехали, а строка становилась шире `11ch`,
поэтому появлялся горизонтальный, а за ним и вертикальный скроллбар.

## Что сделано

- Собран subset DejaVu Sans Mono (лицензия Bitstream Vera / DejaVu) только из
  нужных 115 символов: `docs/teddy-pet-mono.woff2` (6740 байт). У всех глифов
  один advance — 1233/2048 em; проверено `fontTools`.
- Лицензия положена рядом: `docs/teddy-pet-mono.LICENSE.txt`.
- В `docs/index.html` и `docs/index.en.html` добавлен `@font-face`
  `TEDDY Pet Mono`, он первым в `--pet-mono`. Fallback-стек оставлен на случай
  сбоя загрузки шрифта.
- `.pet-pre`: холст `11ch × 8.75em` (11×7), `display: flex`,
  `align-items: flex-end` (кадры растут вверх, лапы на месте),
  `justify-content: center`, `overflow: hidden` вместо `overflow-x: auto`.
- `tools/build_docs.py`: шрифт и лицензия добавлены в `COPY_FILES`, поэтому
  попадают в `_site/` при сборке и на GitHub Pages.
- `tests/test_docs.py`: новый `test_pet_art_fits_fixed_canvas` — проверяет
  подключение шрифта, `11ch`/`8.75em`, отсутствие `overflow-x: auto` у арта,
  ширину 11 символов и высоту ≤ 7 строк у всех 18 кадров; байтовые копии
  шрифта и лицензии проверяются вместе с остальными файлами.

## Проверки

- `uv run --python 3 python tools/build_docs.py --check` — rc 0.
- `uv run --python 3 python -m unittest discover -s tests` — 281 OK (skipped=3).
- `uv run --with fonttools --with brotli --python 3 python` — все 27
  используемых символов есть в subset, widths = `[1233]`, upem 2048.
- Локальные врата: compileall, selftest 25/25, doctor — см. итоговый прогон
  перед merge.

## Отклонения

- Вместо правки системного стека шрифтов подключён собственный subset: только
  так можно гарантировать одинаковый advance для блок-глифов на Windows,
  macOS и Android.
- Арт (кадры и JS) не менялся — это требование заморозки ассетов.

## Остаточные риски

- Визуально в браузере не проверялось: в окружении нет headless-браузера.
  Геометрия и покрытие глифов проверены программно; после деплоя нужен
  визуальный взгляд владельца.
- `font-display: block`: до загрузки 6,7 КБ шрифта арт невидим (доли секунды
  на Pages). Это сознательно: `swap` показал бы прыжок раскладки.
- Если браузер запретит загрузку шрифта, сработает старый fallback-стек —
  тогда возможны прежние сдвиги; это диагностируется в devtools (Network →
  `teddy-pet-mono.woff2`).

## Верификация

- [ ] compileall rc 0
- [ ] selftest 25/25
- [ ] unittest 281 OK (skipped=3)
- [ ] build_docs --check rc 0
- [ ] doctor rc 0
- [ ] squash-merge в master, push
- [ ] TEDDY Docs success, живой сайт отдаёт шрифт и новый CSS
