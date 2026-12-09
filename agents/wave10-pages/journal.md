# Волна 10 — публичный сайт, автодеплой и выравнивание анимации

## Задача

Пользователь сообщил о трёх проблемах после включения GitHub Pages:

1. сайт не деплоится автоматически по пушу в `master`;
2. ASCII-анимация на лендинге отображается со сдвигами;
3. на главной странице репозитория и в README нет ссылки на сайт-визитку.

Дополнительно выяснилось, что Windows-джоба `TEDDY CI` красная с волны 2:
падает `tests.test_sandbox_hardening.ListSymlinksTest.test_broken_symlink_is_handled`
(на Windows `Path.resolve()` не разрешает битую ссылку, поэтому внутренняя
битая ссылка скрывается — тест ожидал её видимой).

## Что сделано

- `.github/workflows/pages.yml`: добавлен `push` в `master` с `paths`
  (`docs/**`, `tools/build_docs.py`, `LICENSE`, `LICENSE-CONTENT`, сам
  workflow); `workflow_dispatch` сохранён.
- `README.md` / `README.en.md`: публичная ссылка на сайт в шапке, строка
  «Сайт проекта», картинка-ссылка ведёт на публичный лендинг; убрана
  оговорка о закрытом репозитории.
- `ROADMAP.md`, `PLAN.md` §16, `CHANGELOG.md`: сайт отмечен как работающий,
  автодеплой описан, остаток (квесты/FAQ/«как помочь» на сайт) сохранён.
- `docs/index.html` и `docs/index.en.html`: фиксированный холст
  `11ch × 8.75em` (реальная геометрия кадра 11×7), `display:grid` +
  `place-items:center`, `white-space:pre`, `text-align:left`,
  `margin:0 auto`, `overflow-x:auto`; в `--pet-mono` возвращён `Consolas`.
  Арт и JS не менялись.
- `tests/test_sandbox_hardening.py`: тест битой ссылки учитывает разницу
  POSIX/Windows; на Windows проверяется безопасное скрытие, на POSIX —
  видимость. Внешняя битая ссылка скрывается на обеих платформах.
- `docs/sandbox-review-checklist.md` §8: зафиксировано поведение битой
  ссылки на Windows.

## Проверки

- Локально (Termux, Python 3.14): `compileall` — 0; `start.py --selftest` —
  25/25; `unittest discover -s tests` — 280 OK (skipped=3); `build_docs.py
  --check` — 0; `start.py doctor` — 0.
- Временный workflow `Windows probe` на `windows-latest` / Python 3.11:
  полный прогон до исправления — единственный FAIL
  `test_broken_symlink_is_handled`; после исправления полный прогон —
  **success** (Python 3.11, `windows-latest`), без FAIL/ERROR.
- Публичный сайт до правок: `https://ilz84.github.io/TEDDY/` — 200,
  `index.en.html` — 200, `guide.html` — 200.
- YAML `pages.yml` проверен через `PyYAML` (структура валидна; ключ `on`
  PyYAML читает как `True`, это особенность YAML 1.1, GitHub понимает).

## Отклонения

- Бриф дизайнеру предполагал холст `31ch`; замер реальных кадров дал
  максимум 11 символов. Оставлено `11ch`, иначе питомец «прыгал» бы по
  горизонтали внутри слишком широкого холста.
- Поле Website в GitHub About не заполнено: в окружении нет `gh` и
  `GITHUB_TOKEN`. Владельцу: Settings → General → Website =
  `https://ilz84.github.io/TEDDY/`.
- GitHub Pages source переключён владельцем на GitHub Actions вручную;
  из кода это не проверить.

## Остаточные риски

- Визуальная проверка анимации в реальном браузере не выполнялась (нет
  headless-браузера). Логика холста и ширины проверена по данным кадров и
  CSS; после деплоя нужен взгляд владельца.
- Автодеплой сработает только после merge в `master`; на topic-ветке
  workflow с `push: branches: [master]` не запускается.
- Windows junction по-прежнему видим (`is_symlink()` = False) — открытый
  пункт чек-листа §9, не решался в этой волне.
- `TEDDY CI` на GitHub не запускается для push в topic-ветку (только
  `master`/PR); Windows-проверка выполнена временным workflow и будет
  удалена.
