"""Сборка статического сайта документации TEDDY (только stdlib).

Скрипт копирует лендинги и служебные файлы в ``_site/`` и конвертирует
методичку и чек-лист из Markdown в HTML. Сеть и внешние зависимости не
используются.

Примеры::

    python tools/build_docs.py
    python tools/build_docs.py --out _site
    python tools/build_docs.py --check

Ошибки печатаются по-русски и не показывают стектрейс.
"""

from __future__ import annotations

import argparse
import html
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

OUT_NAME = "_site"

MD_TO_HTML = {
    "teacher-guide.md": "guide.html",
    "school-checklist.md": "checklist.html",
    "field-test.md": "field-test.html",
}

# Порядок фиксирован для детерминированности.
COPY_FILES = (
    ("docs/screenshot.svg", "screenshot.svg"),
    ("docs/teddy-pet-mono.woff2", "teddy-pet-mono.woff2"),
    ("docs/teddy-pet-mono.LICENSE.txt", "teddy-pet-mono.LICENSE.txt"),
    ("LICENSE", "LICENSE"),
    ("LICENSE-CONTENT", "LICENSE-CONTENT"),
)
LANDING_FILES = (
    ("docs/index.html", "index.html"),
    ("docs/index.en.html", "index.en.html"),
)
MARKDOWN_FILES = (
    ("docs/teacher-guide.md", "guide.html"),
    ("docs/school-checklist.md", "checklist.html"),
    ("docs/field-test.md", "field-test.html"),
)


class DocsError(Exception):
    """Понятная пользователю ошибка сборки."""


# --------------------------------------------------------------------------
# Ссылки
# --------------------------------------------------------------------------


def rewrite_url(url: str) -> str:
    """Переписать ссылку для собранного сайта.

    ``*.md`` → ``*.html`` (известные документы — на свои страницы),
    ``../LICENSE*`` → локальные копии в корне сайта.
    """
    path, sep, fragment = url.partition("#")
    if not path:
        return url

    if path.startswith("../"):
        base = path.rsplit("/", 1)[-1]
        if base in ("LICENSE", "LICENSE-CONTENT"):
            path = base

    name = path.rsplit("/", 1)[-1]
    if name in MD_TO_HTML:
        path = MD_TO_HTML[name]
    elif path.lower().endswith(".md"):
        path = path[:-3] + ".html"

    return path + sep + fragment


_HREF_RE = re.compile(r'(href\s*=\s*")([^"]*)(")')


def rewrite_landing(text: str) -> str:
    """Поправить только ссылки в копии лендинга, остальное не трогать."""

    def replace(match: "re.Match[str]") -> str:
        url = match.group(2)
        fixed = rewrite_url(url)
        if fixed == url:
            return match.group(0)
        return match.group(1) + html.escape(fixed, quote=True) + match.group(3)

    return _HREF_RE.sub(replace, text)


# --------------------------------------------------------------------------
# Markdown: заголовки и якоря
# --------------------------------------------------------------------------

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
_SLUG_DROP = re.compile(r"[^\w\s-]", re.UNICODE)


def slugify(text: str) -> str:
    """Якорь по алгоритму GitHub: нижний регистр, пробелы → «-»."""
    text = text.strip().lower()
    text = _SLUG_DROP.sub("", text)
    return text.replace(" ", "-")


def _plain_text(text: str) -> str:
    """Убрать инлайн-разметку, чтобы получить текст заголовка."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = text.replace("`", "")
    return text.replace("**", "").replace("*", "").strip()


def _unique_slug(text: str, seen: dict) -> str:
    base = slugify(_plain_text(text))
    if not base:
        base = "section"
    if base not in seen:
        seen[base] = 1
        return base
    index = seen[base]
    candidate = f"{base}-{index}"
    while candidate in seen:
        index += 1
        candidate = f"{base}-{index}"
    seen[base] = index + 1
    seen[candidate] = 1
    return candidate


# --------------------------------------------------------------------------
# Markdown: инлайн-разметка
# --------------------------------------------------------------------------

_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^()\s]+)(?:\s+\"[^\"]*\")?\)")
_AUTO_RE = re.compile(r"<((?:https?|mailto):[^>\s]+)>")
_CODE_RE = re.compile(r"`([^`]+)`")
_PLACEHOLDER_RE = re.compile(r"\x00(\d+)\x00")


def _inline(text: str) -> str:
    store: list[str] = []

    def token(markup: str) -> str:
        store.append(markup)
        return f"\x00{len(store) - 1}\x00"

    def code_repl(match: "re.Match[str]") -> str:
        code = html.escape(match.group(1), quote=False)
        return token(f"<code>{code}</code>")

    def link_repl(match: "re.Match[str]") -> str:
        href = html.escape(rewrite_url(match.group(2)), quote=True)
        label = _inline(match.group(1))
        return token(f'<a href="{href}">{label}</a>')

    def auto_repl(match: "re.Match[str]") -> str:
        raw = match.group(1)
        href = html.escape(rewrite_url(raw), quote=True)
        return token(f'<a href="{href}">{html.escape(raw, quote=False)}</a>')

    text = _CODE_RE.sub(code_repl, text)
    text = _LINK_RE.sub(link_repl, text)
    text = _AUTO_RE.sub(auto_repl, text)
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text, flags=re.S)
    text = re.sub(r"\*([^*\n]+)\*", r"<em>\1</em>", text)

    def restore(match: "re.Match[str]") -> str:
        return store[int(match.group(1))]

    return _PLACEHOLDER_RE.sub(restore, text)


# --------------------------------------------------------------------------
# Markdown: блоки
# --------------------------------------------------------------------------

_FENCE_RE = re.compile(r"^(\s{0,3})(`{3,}|~{3,})(.*)$")
_HR_RE = re.compile(r"^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$")
_ITEM_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])([ \t]+)(.*)$")
_TASK_RE = re.compile(r"^\[([ xX])\]\s+(.*)$")
_DELIM_CELL_RE = re.compile(r"^:?-{3,}:?$")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _is_ordered(marker: str) -> bool:
    return marker[0].isdigit()


def _split_row(line: str) -> list[str]:
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|"):
        text = text[:-1]
    return [cell.strip() for cell in text.split("|")]


def _table_alignments(line: str):
    if "|" not in line:
        return None
    cells = _split_row(line)
    if not cells:
        return None
    aligns = []
    for cell in cells:
        if not _DELIM_CELL_RE.match(cell):
            return None
        left = cell.startswith(":")
        right = cell.endswith(":")
        if left and right:
            aligns.append("center")
        elif right:
            aligns.append("right")
        elif left:
            aligns.append("left")
        else:
            aligns.append("left")
    return aligns


def _is_table_start(lines: list[str], index: int) -> bool:
    if index + 1 >= len(lines):
        return False
    if "|" not in lines[index]:
        return False
    return _table_alignments(lines[index + 1]) is not None


def _is_block_start(lines: list[str], index: int) -> bool:
    line = lines[index]
    if not line.strip():
        return True
    if _FENCE_RE.match(line):
        return True
    if _HEADING_RE.match(line):
        return True
    if _HR_RE.match(line):
        return True
    if _ITEM_RE.match(line):
        return True
    return _is_table_start(lines, index)


def _strip_indent(line: str, width: int) -> str:
    removed = 0
    while removed < width and line.startswith(" "):
        line = line[1:]
        removed += 1
    return line


def _dedent_lines(lines: list[str]) -> list[str]:
    meaningful = [line for line in lines if line.strip()]
    if not meaningful:
        return []
    cut = min(_indent(line) for line in meaningful)
    return [line[cut:] if line.strip() else "" for line in lines]


def _unwrap_paragraph(blocks: list[str]) -> str:
    if len(blocks) == 1 and blocks[0].startswith("<p>") and blocks[0].endswith("</p>"):
        return blocks[0][3:-4]
    return "\n".join(blocks)


def _render_list(lines: list[str], index: int, state: dict):
    first = _ITEM_RE.match(lines[index])
    assert first is not None
    base = _indent(lines[index])
    ordered = _is_ordered(first.group(2))
    tag = "ol" if ordered else "ul"
    items: list[tuple[list[str], object]] = []
    total = len(lines)

    while index < total:
        line = lines[index]
        if not line.strip():
            break
        match = _ITEM_RE.match(line)
        if (
            match is None
            or _indent(line) != base
            or _is_ordered(match.group(2)) != ordered
        ):
            break

        first_text = match.group(4)
        checked = None
        task = _TASK_RE.match(first_text)
        if task is not None:
            checked = task.group(1).lower() == "x"
            first_text = task.group(2)

        content = [first_text]
        index += 1
        continuation: list[str] = []

        while index < total:
            current = lines[index]
            if not current.strip():
                lookahead = index
                while lookahead < total and not lines[lookahead].strip():
                    lookahead += 1
                if lookahead >= total:
                    break
                following = lines[lookahead]
                next_item = _ITEM_RE.match(following)
                if next_item is not None and _indent(following) == base:
                    break
                if _indent(following) > base:
                    continuation.append("")
                    index += 1
                    continue
                break

            next_item = _ITEM_RE.match(current)
            if next_item is not None:
                if _indent(current) <= base:
                    break
                continuation.append(current)
                index += 1
                continue
            if _indent(current) <= base:
                break
            continuation.append(current)
            index += 1

        content.extend(_dedent_lines(continuation))
        items.append((content, checked))

        if index < total and not lines[index].strip():
            lookahead = index
            while lookahead < total and not lines[lookahead].strip():
                lookahead += 1
            if lookahead < total:
                next_item = _ITEM_RE.match(lines[lookahead])
                if (
                    next_item is not None
                    and _indent(lines[lookahead]) == base
                    and _is_ordered(next_item.group(2)) == ordered
                ):
                    index = lookahead
                else:
                    break
            else:
                break

    rendered = []
    for content, checked in items:
        inner = _unwrap_paragraph(_render_blocks(content, state))
        if checked is None:
            rendered.append(f"<li>{inner}</li>")
        else:
            box = '<input type="checkbox" disabled'
            if checked:
                box += " checked"
            box += ">"
            rendered.append(f'<li class="task">{box} {inner}</li>')

    return f"<{tag}>\n" + "\n".join(rendered) + f"\n</{tag}>", index


def _render_fence(lines: list[str], index: int):
    opening = _FENCE_RE.match(lines[index])
    assert opening is not None
    indent = len(opening.group(1))
    fence = opening.group(2)
    info = opening.group(3).strip()
    language = info.split()[0] if info else ""

    body = []
    index += 1
    while index < len(lines):
        closing = _FENCE_RE.match(lines[index])
        if (
            closing is not None
            and closing.group(2)[0] == fence[0]
            and len(closing.group(2)) >= len(fence)
            and not closing.group(3).strip()
        ):
            index += 1
            break
        body.append(_strip_indent(lines[index], indent))
        index += 1

    text = html.escape("\n".join(body), quote=False)
    attribute = f' class="language-{html.escape(language, quote=True)}"' if language else ""
    return f"<pre><code{attribute}>{text}</code></pre>", index


def _render_table(lines: list[str], index: int):
    aligns = _table_alignments(lines[index + 1])
    assert aligns is not None
    header = _split_row(lines[index])
    columns = len(aligns)

    def fit(cells: list[str]) -> list[str]:
        if len(cells) < columns:
            cells = cells + [""] * (columns - len(cells))
        return cells[:columns]

    def cell(tag: str, text: str, column: int) -> str:
        align = aligns[column]
        style = f' style="text-align: {align}"' if align in ("center", "right") else ""
        return f"<{tag}{style}>{_inline(text)}</{tag}>"

    head_cells = fit(header)
    head = "".join(cell("th", text, number) for number, text in enumerate(head_cells))

    rows = []
    index += 2
    while index < len(lines):
        line = lines[index]
        if not line.strip() or "|" not in line:
            break
        cells = fit(_split_row(line))
        rows.append(
            "<tr>" + "".join(cell("td", text, n) for n, text in enumerate(cells)) + "</tr>"
        )
        index += 1

    body = "\n".join(rows)
    table = (
        '<div class="table-wrap">\n<table>\n'
        f"<thead><tr>{head}</tr></thead>\n"
        f"<tbody>\n{body}\n</tbody>\n"
        "</table>\n</div>"
    )
    return table, index


def _render_heading(line: str, state: dict) -> str:
    match = _HEADING_RE.match(line)
    assert match is not None
    level = len(match.group(1))
    text = re.sub(r"\s+#+\s*$", "", match.group(2))
    anchor = _unique_slug(text, state["slugs"])
    return f'<h{level} id="{html.escape(anchor, quote=True)}">{_inline(text)}</h{level}>'


def _render_blocks(lines: list[str], state: dict) -> list[str]:
    blocks: list[str] = []
    index = 0
    total = len(lines)

    while index < total:
        line = lines[index]
        if not line.strip():
            index += 1
            continue

        if _FENCE_RE.match(line):
            rendered, index = _render_fence(lines, index)
            blocks.append(rendered)
            continue

        if _HEADING_RE.match(line):
            blocks.append(_render_heading(line, state))
            index += 1
            continue

        if _HR_RE.match(line):
            blocks.append("<hr>")
            index += 1
            continue

        if _is_table_start(lines, index):
            rendered, index = _render_table(lines, index)
            blocks.append(rendered)
            continue

        if _ITEM_RE.match(line):
            rendered, index = _render_list(lines, index, state)
            blocks.append(rendered)
            continue

        paragraph = [line.strip()]
        index += 1
        while (
            index < total
            and lines[index].strip()
            and not _is_block_start(lines, index)
        ):
            paragraph.append(lines[index].strip())
            index += 1
        blocks.append(f"<p>{_inline(' '.join(paragraph))}</p>")

    return blocks


def convert_markdown(text: str) -> tuple[str, str]:
    """Вернуть ``(title, html)`` для Markdown-документа."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    state = {"slugs": {}}
    body = "\n".join(_render_blocks(lines, state))

    title = "Документация TEDDY"
    for line in lines:
        match = _HEADING_RE.match(line)
        if match is not None and len(match.group(1)) == 1:
            title = _plain_text(re.sub(r"\s+#+\s*$", "", match.group(2)))
            break
    return title, body


# --------------------------------------------------------------------------
# HTML-страница
# --------------------------------------------------------------------------

_PAGE_CSS = """\
:root {
  --bg: #0f0c09;
  --bg-panel: #17120d;
  --bg-raise: #1e1710;
  --line: #2e2419;
  --fur: #e8c79e;
  --fur-dark: #b98a5e;
  --ink: #6e4a32;
  --accent: #e25b64;
  --aura: #ffe9c9;
  --cyan: #7bd8de;
  --mono: ui-monospace, "Cascadia Mono", "JetBrains Mono", Consolas, "DejaVu Sans Mono", "Courier New", monospace;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  font-family: var(--mono);
  font-size: 17px;
  line-height: 1.65;
  color: var(--fur);
  background-color: var(--bg);
}
a { color: var(--cyan); }
a:hover { color: var(--aura); }
.site-nav {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  align-items: center;
  padding: 16px 22px;
  border-bottom: 1px solid var(--line);
  background: var(--bg-panel);
}
.site-nav a { color: var(--fur-dark); text-decoration: none; }
.site-nav a:hover, .site-nav a[aria-current="page"] { color: var(--accent); }
.site-nav .brand { color: var(--fur); margin-right: auto; font-weight: 700; }
.site-nav .brand .cursor { color: var(--accent); }
main {
  max-width: 900px;
  margin: 0 auto;
  padding: 34px 22px 64px;
}
h1, h2, h3, h4 { color: var(--aura); line-height: 1.25; }
h1 { font-size: 1.9rem; margin: 0 0 0.8em; }
h2 { font-size: 1.35rem; margin: 2em 0 0.6em; border-bottom: 1px solid var(--line); padding-bottom: 0.25em; }
h3 { font-size: 1.1rem; margin: 1.6em 0 0.5em; }
p, ul, ol { margin: 0 0 1em; }
li { margin: 0.25em 0; }
strong { color: var(--aura); }
code {
  font-family: var(--mono);
  font-size: 0.92em;
  color: var(--aura);
  background: var(--bg-raise);
  border: 1px solid var(--line);
  border-radius: 4px;
  padding: 0.05em 0.35em;
}
pre {
  overflow-x: auto;
  margin: 0 0 1em;
  padding: 14px 16px;
  background: var(--bg-panel);
  border: 1px solid var(--line);
  border-radius: 8px;
}
pre code { border: 0; padding: 0; background: none; color: var(--fur); }
hr { border: 0; border-top: 1px solid var(--line); margin: 2em 0; }
.table-wrap {
  overflow-x: auto;
  margin: 0 0 1.2em;
  border: 1px solid var(--line);
  border-radius: 8px;
}
table { border-collapse: collapse; width: 100%; min-width: 520px; }
th, td {
  padding: 9px 12px;
  border-bottom: 1px solid var(--line);
  text-align: left;
  vertical-align: top;
}
th { color: var(--aura); background: var(--bg-raise); font-weight: 700; }
tbody tr:last-child td { border-bottom: 0; }
li.task { list-style: none; margin-left: -1.1em; }
li.task input { margin: 0 0.45em 0 0; accent-color: var(--accent); }
footer {
  border-top: 1px solid var(--line);
  color: var(--fur-dark);
  font-size: 0.86rem;
  padding: 18px 22px 30px;
  text-align: center;
}
@media (max-width: 560px) {
  body { font-size: 16px; }
  main { padding: 24px 14px 48px; }
}
"""

_NAV_ITEMS = (
    ("index.html", "На главную"),
    ("guide.html", "Методичка"),
    ("checklist.html", "Чек-лист школы"),
)


def render_page(title: str, body: str, current: str) -> str:
    links = []
    for href, label in _NAV_ITEMS:
        current_attr = ' aria-current="page"' if href == current else ""
        links.append(f'<a href="{href}"{current_attr}>{label}</a>')

    return (
        "<!DOCTYPE html>\n"
        '<html lang="ru">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{html.escape(title, quote=False)}</title>\n"
        "<style>\n"
        f"{_PAGE_CSS}"
        "</style>\n"
        "</head>\n"
        "<body>\n"
        '<nav class="site-nav" aria-label="Навигация по сайту">\n'
        '<a class="brand" href="index.html">TEDDY<span class="cursor">_</span></a>\n'
        + "\n".join(links)
        + "\n</nav>\n"
        "<main>\n"
        f"{body}\n"
        "</main>\n"
        "<footer>Проект TEDDY · документация собирается локально без сети</footer>\n"
        "</body>\n"
        "</html>\n"
    )


# --------------------------------------------------------------------------
# Сборка
# --------------------------------------------------------------------------


def _read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as error:
        raise DocsError(f"не удалось прочитать {path}: {error}") from error


def _write_bytes(path: Path, data: bytes) -> None:
    try:
        path.write_bytes(data)
    except OSError as error:
        raise DocsError(f"не удалось записать {path}: {error}") from error


def _copy_file(source: Path, target: Path) -> None:
    if not source.is_file():
        raise DocsError(f"не найден источник: {source}")
    try:
        shutil.copyfile(source, target)
    except OSError as error:
        raise DocsError(f"не удалось скопировать {source}: {error}") from error


def _copy_landing(source: Path, target: Path) -> None:
    if not source.is_file():
        raise DocsError(f"не найден источник: {source}")
    text = _read_bytes(source).decode("utf-8")
    _write_bytes(target, rewrite_landing(text).encode("utf-8"))


def _render_markdown_file(source: Path, target: Path) -> None:
    if not source.is_file():
        raise DocsError(f"не найден источник: {source}")
    text = _read_bytes(source).decode("utf-8")
    title, body = convert_markdown(text)
    page = render_page(title, body, target.name)
    _write_bytes(target, page.encode("utf-8"))


def build(root: Path, out: Path) -> None:
    """Собрать сайт из ``root`` в каталог ``out``."""
    try:
        out.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise DocsError(f"не удалось создать каталог {out}: {error}") from error

    for relative, name in LANDING_FILES:
        _copy_landing(root / relative, out / name)

    for relative, name in MARKDOWN_FILES:
        _render_markdown_file(root / relative, out / name)

    for relative, name in COPY_FILES:
        _copy_file(root / relative, out / name)


def _relative_files(directory: Path) -> dict[str, bytes]:
    result: dict[str, bytes] = {}
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            result[path.relative_to(directory).as_posix()] = path.read_bytes()
    return result


def check(root: Path, out: Path) -> int:
    """Сравнить текущую сборку с пересобранной. 0 — совпало, 1 — нет."""
    if not out.is_dir():
        print(
            f"Сборка не найдена: {out}. Запустите: python tools/build_docs.py",
            file=sys.stderr,
        )
        return 1

    with tempfile.TemporaryDirectory(prefix="teddy-docs-") as temp:
        fresh_dir = Path(temp) / "site"
        build(root, fresh_dir)
        fresh = _relative_files(fresh_dir)

    current = _relative_files(out)

    missing = sorted(set(fresh) - set(current))
    extra = sorted(set(current) - set(fresh))
    changed = sorted(
        name for name in set(fresh) & set(current) if fresh[name] != current[name]
    )

    if not (missing or extra or changed):
        print("Сборка актуальна: сайт совпадает с исходниками.")
        return 0

    print("Сборка устарела: сайт расходится с исходниками.", file=sys.stderr)
    for name in missing:
        print(f"  не хватает файла: {name}", file=sys.stderr)
    for name in extra:
        print(f"  лишний файл: {name}", file=sys.stderr)
    for name in changed:
        print(f"  отличается: {name}", file=sys.stderr)
    print("Пересоберите: python tools/build_docs.py", file=sys.stderr)
    return 1


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Собрать статический сайт документации TEDDY.",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="каталог сборки (по умолчанию _site/ рядом с корнем проекта)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="проверить, что сборка совпадает с исходниками",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    out = Path(args.out) if args.out else ROOT / OUT_NAME

    try:
        if args.check:
            return check(ROOT, out)
        build(ROOT, out)
        print(f"Сайт собран: {out}")
        return 0
    except DocsError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Ошибка доступа к файлу: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
