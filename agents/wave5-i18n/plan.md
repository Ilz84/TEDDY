# Волна 5 — план работ

## DoD волны

1. `TEDDY_LANG=en python start.py --plain help` и `--plain status` дают
   английский текст, без ANSI и без русских букв в хроме; без переменной —
   прежний русский.
2. Пользовательские строки хрома (`ui`, `start`, `checks`, `doctor`, `report`,
   `loop`, видимые ответы/ошибки `tools`) берутся из `teddy/locales/*.json`;
   машинные маркеры, промпты модели, `BADGES`/`STAGE_NAMES`, selftest и контент
   квестов остаются как есть и перечислены в журнале.
3. Наборы ключей `ru.json` и `en.json` совпадают; плейсхолдеры работают;
   битый/отсутствующий каталог не роняет игру; неизвестный язык → `ru`.
4. `README.en.md` и `docs/index.en.html` — полноценные английские версии с
   переключателем языка, рабочими ссылками и атрибуцией CC BY-SA 4.0.
5. Тесты: `tests/test_i18n.py` (модуль, паритет, fallback, EN smoke) зелёные;
   полный набор, selftest 25/25, doctor — зелёные.
6. Документы репозитория обновлены: CHANGELOG, PLAN §16, ROADMAP,
   AGENT_TEAM_PROMPT, CONTRIBUTING (правила перевода), журнал волны.
7. Независимый верификатор @oracle — APPROVE.

## Дорожки

### L1 — инфраструктура и хром `ui`/`start` (fixer)

Зона записи: `teddy/i18n.py` (новый), `teddy/locales/ru.json`, `en.json`
(новые), `teddy/config.py`, `config.example.json`, `teddy/ui.py`, `start.py`,
`tests/test_i18n.py` (новый).

- `resolve_lang`/`configure`/`tr`/`current_lang`; кэш; fallback; безопасный
  `format`.
- `lang` в конфиге и примере; `configure` в `main` после `ensure_files`.
- Извлечь хром `ui.py` и `start.py` (help, next steps, doctor intro, status,
  приветствие, подсказки, пользовательские ошибки), **кроме** selftest и
  машинных маркеров.
- Тесты: приоритет языка, паритет ключей, fallback, битый JSON, плейсхолдеры,
  EN smoke для `help`/`status`/`ui.say/info/error`, RU по умолчанию.
- Не трогать `checks.py`, `doctor.py`, `report.py`, `loop.py`, `tools.py`.

### L2 — остальной хром (fixer, после L1)

Зона записи: `teddy/checks.py`, `teddy/doctor.py`, `teddy/report.py`,
`teddy/loop.py`, `teddy/tools.py` (только видимые ребёнку ответы/ошибки),
`teddy/locales/ru.json`, `en.json`, `tests/test_i18n_chrome.py` (новый).

- Дополнить каталоги; сохранить точные русские строки (тесты).
- Не переводить маркеры, `TOOL_SCHEMAS`, промпты, `BADGES`/`STAGE_NAMES`.
- Тесты: паритет, ключевые сообщения на EN, русские регрессии.

### L3 — English README и лендинг (fixer, параллельно L1)

Зона записи: `README.md`, `README.en.md` (новый), `docs/index.html`,
`docs/index.en.html` (новый), `CONTRIBUTING.md`.

- Полный перевод README и лендинга, команды/пути/код не переводить.
- Переключатель языка в обоих README и обоих лендингах; `lang="en"`,
  `hreflang`.
- Ссылки: английские версии ссылаются на русскую методичку с пометкой
  «Russian»; никаких битых ссылок.
- Атрибуция: автор, ссылка на оригинал, CC BY-SA 4.0 для контента, MIT для кода.
- Тон простой, для учителя; без новых обещаний.

### L4 — интеграция (Оркестратор)

CHANGELOG/PLAN/ROADMAP/AGENT_TEAM_PROMPT, журнал, счётчики, врата, @oracle,
squash-merge, release claim.

## Порядок и проверки

1. L1 → `tests/test_i18n.py`, `compileall`.
2. L3 параллельно (docs не пересекаются).
3. L2 после L1 → `tests/test_i18n_chrome.py`.
4. L4: полный `unittest discover`, selftest 25/25, doctor; ручной EN/RU smoke;
   @oracle; merge.

## Остаточные риски (в журнал)

- Контент (квесты, методичка) и персистентные `BADGES`/`STAGE_NAMES` не
  переведены — отдельная волна со стабильными ID.
- Английский текст требует вычитки носителем; в волне — аккуратный простой
  язык, не «машинный» перевод.
- Каталоги могут разойтись при будущих правках — тест паритета обязателен.
- Windows-кодировка: вывод уже через `errors="replace"`, каталоги UTF-8.
