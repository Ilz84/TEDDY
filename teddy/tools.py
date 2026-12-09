"""Инструменты Тедди и безопасная песочница.

Все файловые операции разрешены только внутри папки проекта. Команды
запускаются без shell, по белому списку (subprocess и таймаута в песочнице
нет; таймаут есть у проверок окружения). Ошибки — по-русски, без исключений.
"""

from __future__ import annotations

import ast
import os
import shlex
import stat
from pathlib import Path
from typing import Any

SAFE_COMMANDS = {"echo", "pwd", "ls", "dir", "cat", "type", "whoami"}

# Единый префикс ошибки «незнакомый инструмент». На него опирается Agent
# (loop.py), чтобы не считать выдуманные имена настоящими вызовами.
UNKNOWN_TOOL_PREFIX = "Ошибка: Тедди пока не знает инструмент"

TOOL_SCHEMAS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Прочитать текстовый файл внутри дома Тедди.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Путь к файлу относительно папки проекта.",
                    }
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Записать текст в файл внутри дома Тедди.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Путь к файлу относительно папки проекта.",
                    },
                    "text": {
                        "type": "string",
                        "description": "Текст, который нужно записать.",
                    },
                },
                "required": ["path", "text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "Показать файлы и папки внутри дома Тедди.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "Папка относительно корня проекта. По умолчанию текущая.",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": (
                "Выполнить безопасную команду из белого списка внутри дома Тедди."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "cmd": {
                        "type": "string",
                        "description": "Команда, например: ls или echo привет.",
                    }
                },
                "required": ["cmd"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "Посчитать простое арифметическое выражение.",
            "parameters": {
                "type": "object",
                "properties": {
                    "expr": {
                        "type": "string",
                        "description": "Выражение из чисел и знаков + - * / // % ** и скобок.",
                    }
                },
                "required": ["expr"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "teddy_set_expression",
            "description": (
                "Поменять мимику Тедди: улыбнуться, подмигнуть, пошевелить ушками, "
                "моргнуть. Вызывай, когда ребёнок просит показать эмоцию; не описывай "
                "мимику словами. Не больше 3 вызовов за один ответ."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "enum": ["smile", "wink", "ears", "blink"],
                        "description": "Какое выражение показать.",
                    },
                    "times": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 3,
                        "description": "Сколько раз повторить; для wink — сколько раз подмигнуть.",
                    },
                    "side": {
                        "type": "string",
                        "enum": ["left", "right"],
                        "description": "Какой глаз для wink, по умолчанию right.",
                    },
                },
                "required": ["expression"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remember_fact",
            "description": (
                "Запомнить факт о хозяине надолго (например, имя или любимую тему). "
                "Вызывай, когда ребёнок просит запомнить что-то о нём."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {
                        "type": "string",
                        "description": "Короткое название факта: имя, любимая тема и т. п.",
                    },
                    "value": {
                        "type": "string",
                        "description": "Что именно запомнить.",
                    },
                },
                "required": ["key", "value"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": (
                "Найти слово или фразу в своих текстовых файлах. Возвращает "
                "строки с совпадениями. Вызывай, когда ребёнок просит что-то найти."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Слово или фраза для поиска.",
                    },
                    "path": {
                        "type": "string",
                        "description": (
                            "Папка внутри дома Тедди. По умолчанию вся папка проекта."
                        ),
                    },
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
]

_EXPRESSION_NAMES = ("smile", "wink", "ears", "blink")
_EXPRESSION_DONE = {
    "smile": "Готово: улыбка!",
    "wink": "Готово: подмигиваю!",
    "ears": "Готово: шевелю ушками!",
    "blink": "Готово: моргаю!",
}

_ALLOWED_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
_PATH_COMMANDS = {"cat", "type", "ls", "dir"}

# Лимиты поиска по файлам (уровень 11): чтобы оставаться быстрым и безопасным.
_SEARCH_LIMIT = 20
_MAX_FILE_BYTES = 200_000
_MAX_FILES = 2000
_SKIP_DIRS = {".git", "__pycache__", ".venv", ".dist", "node_modules"}

# Лимиты файлов и вывода (волна 4): большой файл или ответ не должны
# забивать память и диалог. Тексты-пометки — часть детского контракта.
_MAX_READ_BYTES = 200_000
_MAX_WRITE_BYTES = 200_000
_MAX_LIST_ENTRIES = 200
_MAX_RESULT_CHARS = 20_000
_BIG_FILE_SUFFIX = "\n… Файл большой — показал начало."
_LONG_RESULT_SUFFIX = "\n… Ответ оказался длинным — показал начало."


def _friendly_error(message: str) -> str:
    return "Ошибка: " + message


class Toolbox:
    """Набор инструментов, ограниченный папкой проекта."""

    def __init__(self, root: Path, on_expression=None, memory=None):
        self.root = Path(root).resolve()
        self._on_expression = on_expression
        self._expression_calls = 0
        self.memory = memory

    def begin_turn(self) -> None:
        """Сбросить лимит мимики: один ответ — один ход."""
        self._expression_calls = 0

    def run(self, name: str, args: dict) -> str:
        """Выполнить инструмент. Никогда не бросает исключения наружу."""
        try:
            if not isinstance(args, dict):
                args = {}
            if name == "read_file":
                result = self.read_file(args.get("path", ""))
            elif name == "write_file":
                result = self.write_file(args.get("path", ""), args.get("text", ""))
            elif name == "list_files":
                result = self.list_files(args.get("path", "."))
            elif name == "run_command":
                result = self.run_command(args.get("cmd", ""))
            elif name == "calculator":
                result = self.calculator(args.get("expr", ""))
            elif name == "remember_fact":
                result = self.remember_fact(
                    args.get("key", ""), args.get("value", "")
                )
            elif name == "search_files":
                result = self.search_files(
                    args.get("query", ""), args.get("path", ".")
                )
            elif name == "teddy_set_expression":
                result = self.set_expression(
                    args.get("expression", ""),
                    args.get("times", 1),
                    args.get("side"),
                )
            else:
                result = f"{UNKNOWN_TOOL_PREFIX} «{name}»."
        except ValueError as exc:
            result = _friendly_error(str(exc))
        except Exception:
            result = _friendly_error(
                "Тедди не смог выполнить это действие. Попробуй ещё раз."
            )

        if isinstance(result, str) and len(result) > _MAX_RESULT_CHARS:
            keep = _MAX_RESULT_CHARS - len(_LONG_RESULT_SUFFIX)
            result = result[: max(0, keep)] + _LONG_RESULT_SUFFIX
        return result

    # --- Пути ---------------------------------------------------------

    def _safe_path(self, path: Any) -> Path:
        """Разрешить путь и убедиться, что он внутри корня проекта."""
        raw = str(path or ".").strip() or "."
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = self.root / candidate

        try:
            resolved = candidate.resolve()
        except (OSError, RuntimeError, ValueError):
            # NUL в имени, петля symlink, ELOOP: не показываем ребёнку
            # английский текст ОС — только понятную русскую строку.
            raise ValueError(
                "Тедди не может открыть этот путь. "
                "Проверь имя файла или папки."
            ) from None
        try:
            resolved.relative_to(self.root)
        except ValueError:
            raise ValueError(
                "Тедди не умеет выходить за пределы своего дома. "
                "Можно работать только внутри папки проекта."
            )
        return resolved

    # --- Файлы --------------------------------------------------------

    def _open_regular(self, target: Path, flags: int) -> int:
        """Открыть обычный файл с проверкой типа и числа ссылок.

        Финальный компонент открывается с ``O_NOFOLLOW`` (где есть), а тип и
        ``st_nlink`` проверяются уже по открытому дескриптору — так симлинк
        или подменённый файл не проскочат между проверкой и чтением.
        """
        open_flags = flags
        for name in ("O_CLOEXEC", "O_NOFOLLOW", "O_NONBLOCK"):
            value = getattr(os, name, None)
            if value is not None:
                open_flags |= value
        try:
            fd = os.open(target, open_flags, 0o666)
        except OSError:
            raise ValueError(
                f"не получилось открыть файл «{target.name}»."
            ) from None
        try:
            st = os.fstat(fd)
        except OSError:
            os.close(fd)
            raise ValueError(
                f"не получилось открыть файл «{target.name}»."
            ) from None
        if not stat.S_ISREG(st.st_mode):
            os.close(fd)
            raise ValueError(
                f"«{target.name}» — это не обычный файл. "
                "Тедди работает только с текстовыми файлами."
            )
        if st.st_nlink > 1:
            os.close(fd)
            raise ValueError(
                "Тедди не трогает файлы, у которых есть двойник в другом месте. "
                "Скопируй нужное внутрь проекта."
            )
        return fd

    def read_file(self, path: Any) -> str:
        target = self._safe_path(path)
        if not target.exists():
            return _friendly_error(f"файл «{self._display(target)}» не найден.")
        if not target.is_file():
            return _friendly_error(f"«{self._display(target)}» — это не файл.")
        fd = self._open_regular(target, os.O_RDONLY)
        try:
            with os.fdopen(fd, "rb") as handle:
                fd = -1
                raw = handle.read(_MAX_READ_BYTES + 1)
        except OSError:
            return _friendly_error(
                f"не получилось прочитать файл «{self._display(target)}»."
            )
        finally:
            if fd != -1:
                try:
                    os.close(fd)
                except OSError:
                    pass

        too_big = len(raw) > _MAX_READ_BYTES
        if too_big:
            raw = raw[:_MAX_READ_BYTES]
        text = raw.decode("utf-8", errors="replace")
        if too_big:
            text += _BIG_FILE_SUFFIX
        return text

    def write_file(self, path: Any, text: Any) -> str:
        target = self._safe_path(path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return _friendly_error(
                f"не получилось записать файл «{self._display(target)}»."
            )
        if target == self.root or target.is_dir():
            return _friendly_error("нельзя записать текст в папку, нужен файл.")
        text = str(text)
        try:
            data = text.encode("utf-8")
        except UnicodeEncodeError:
            return _friendly_error(
                "в тексте есть символ, который нельзя сохранить. "
                "Убери его и попробуй ещё раз."
            )
        # Лимит в байтах, а не в символах: файл, который записал сам Тедди,
        # должен читаться целиком. Кириллица занимает по 2 байта на букву.
        if len(data) > _MAX_WRITE_BYTES:
            return _friendly_error(
                "слишком большой текст — не больше 200 КБ."
            )
        # O_TRUNC не передаём: он обрезал бы файл ещё до fstat-проверки и мог
        # испортить чужой inode за hardlink. Обрезаем уже проверенный fd.
        fd = self._open_regular(target, os.O_WRONLY | os.O_CREAT)
        try:
            os.ftruncate(fd, 0)
            view = memoryview(data)
            while view:
                written = os.write(fd, view)
                view = view[written:]
        except OSError:
            return _friendly_error(
                f"не получилось записать файл «{self._display(target)}»."
            )
        finally:
            try:
                os.close(fd)
            except OSError:
                pass
        return f"Записал в {self._display(target)}."

    def list_files(self, path: Any = ".") -> str:
        target = self._safe_path(path)
        if not target.exists():
            return _friendly_error(f"папка «{self._display(target)}» не найдена.")
        if not target.is_dir():
            return _friendly_error(f"«{self._display(target)}» — это не папка.")
        try:
            entries = sorted(target.iterdir(), key=lambda item: item.name.lower())
        except OSError:
            return _friendly_error(f"не получилось открыть папку «{self._display(target)}».")

        if not entries:
            return "Папка пуста."

        lines = []
        for entry in entries[:_MAX_LIST_ENTRIES]:
            name = entry.name + ("/" if entry.is_dir() else "")
            lines.append(name)
        hidden = len(entries) - _MAX_LIST_ENTRIES
        if hidden > 0:
            lines.append(f"… и ещё {hidden}.")
        return "\n".join(lines)

    # --- Команды ------------------------------------------------------

    def run_command(self, cmd: Any) -> str:
        raw = str(cmd or "").strip()
        if not raw:
            return _friendly_error("команда пустая. Напиши, что выполнить.")

        # На Windows posix-режим съедал бы обратные слэши в путях.
        try:
            tokens = shlex.split(raw, posix=(os.name != "nt"))
        except ValueError:
            return _friendly_error("не получилось разобрать команду. Проверь кавычки.")

        if not tokens:
            return _friendly_error("команда пустая. Напиши, что выполнить.")

        program = tokens[0].lower()
        if program not in SAFE_COMMANDS:
            return _friendly_error(
                f"команда «{tokens[0]}» не входит в список безопасных. "
                "Тедди умеет: " + ", ".join(sorted(SAFE_COMMANDS)) + "."
            )

        # posix=False на Windows оставляет кавычки в токенах: снимаем их.
        args = [self._strip_quotes(token) for token in tokens[1:]]

        # Не даём читать/показывать файлы за пределами дома.
        if program in _PATH_COMMANDS:
            for token in args:
                if token.startswith("-"):
                    continue
                try:
                    self._safe_path(token)
                except ValueError as exc:
                    return _friendly_error(str(exc))

        return self._run_builtin(program, args)

    def _run_builtin(self, program: str, args: list[str]) -> str:
        """Исполнить безопасную команду внутри песочницы без shell."""
        if program == "echo":
            text = " ".join(args)
            return text if text else "Команда выполнена, вывода нет."

        if program == "pwd":
            return str(self.root)

        if program == "whoami":
            for key in ("USER", "USERNAME", "LOGNAME"):
                value = os.environ.get(key)
                if value and value.strip():
                    return value.strip()
            return "пользователь"

        if program in ("ls", "dir"):
            if any(arg.startswith("-") for arg in args):
                return (
                    "Тедди понимает ls и dir без флагов. "
                    "Напиши: ls или ls папка."
                )
            targets = args if args else ["."]
            blocks: list[str] = []
            for name in targets:
                listing = self.list_files(name)
                if len(targets) > 1:
                    blocks.append(f"{self._display(self._safe_path(name))}:\n{listing}")
                else:
                    blocks.append(listing)
            return "\n\n".join(blocks)

        if program in ("cat", "type"):
            if any(arg.startswith("-") for arg in args):
                return (
                    "Тедди понимает cat и type без флагов. "
                    "Напиши: cat файл или cat файл1 файл2."
                )
            if not args:
                return _friendly_error("укажи файл после команды cat или type.")
            chunks: list[str] = []
            for name in args:
                text = self.read_file(name)
                if text.startswith("Ошибка:"):
                    return text
                chunks.append(text)
            return "\n".join(chunks)

        return _friendly_error(f"команда «{program}» пока не поддерживается.")

    @staticmethod
    def _strip_quotes(token: str) -> str:
        if len(token) >= 2 and token[0] == token[-1] and token[0] in ("'", '"'):
            return token[1:-1]
        return token


    # --- Мимика -------------------------------------------------------

    def set_expression(
        self, expression: Any, times: Any = 1, side: Any = None
    ) -> str:
        """Показать мимику через callback и вернуть ответ ребёнку."""
        name = str(expression if expression is not None else "").strip().lower()
        if name not in _EXPRESSION_NAMES:
            return (
                "Ошибка: Тедди умеет выражения: smile (улыбка), "
                "wink (подмигнуть), ears (ушки), blink (моргнуть)."
            )

        try:
            count = int(times)
        except (TypeError, ValueError):
            count = 1
        count = max(1, min(3, count))

        side_name = str(side).strip().lower() if isinstance(side, str) else None
        if side_name not in ("left", "right"):
            side_name = None
        if name != "wink":
            side_name = None

        if self._expression_calls >= 3:
            return "Ошибка: не больше трёх смен мимики за один ответ."

        try:
            if self._on_expression is not None:
                self._on_expression(name, count, side_name)
        except Exception:
            pass
        else:
            self._expression_calls += 1

        text = _EXPRESSION_DONE[name]
        if count > 1:
            text += f" (×{count})"
        return text

    # --- Память и поиск (уровни 10–11) --------------------------------

    def remember_fact(self, key: Any, value: Any) -> str:
        """Запомнить факт о хозяине в памяти Тедди."""
        name = str(key if key is not None else "").strip()
        content = str(value if value is not None else "").strip()
        if not name:
            return _friendly_error("нужно название заметки: например, имя.")
        if not content:
            return _friendly_error("нечего запоминать. Напиши, что запомнить.")
        if self.memory is None:
            return _friendly_error("память сейчас недоступна.")
        try:
            self.memory.remember(name, content)
            self.memory.save()
        except (OSError, ValueError):
            return _friendly_error("не получилось сохранить заметку.")
        return f"Запомнил: {name} — {content}."

    def search_files(self, query: Any, path: Any = ".") -> str:
        """Найти слово или фразу в текстовых файлах внутри дома Тедди."""
        raw = str(query if query is not None else "").strip()
        if not raw:
            return _friendly_error("что искать? Напиши слово или фразу.")

        target = self._safe_path(path)
        if not target.exists():
            return _friendly_error(f"папка «{self._display(target)}» не найдена.")
        if target.is_file():
            files: list[Path] = [target]
        elif target.is_dir():
            files = self._iter_text_files(target)
        else:
            return _friendly_error("по такому пути искать не получится.")

        needle = raw.lower()
        results: list[str] = []
        for file in files:
            text = self._read_text_limited(file)
            if text is None:
                continue
            for number, line in enumerate(text.splitlines(), 1):
                if needle in line.lower():
                    results.append(f"{self._display(file)}:{number}: {line.strip()}")
                    if len(results) >= _SEARCH_LIMIT:
                        break
            if len(results) >= _SEARCH_LIMIT:
                break

        if not results:
            return f"Ничего не нашёл по запросу «{raw}»."
        return "Нашёл:\n" + "\n".join(results)

    def _iter_text_files(self, base: Path) -> list[Path]:
        """Список текстовых файлов внутри песочницы (без служебных папок).

        Обход идёт ленивым ``os.walk`` (служебные папки подрезаются заранее),
        а каждый кандидат проверяется на выход за корень — в том числе по
        симлинкам, которые ``is_file``/``read_text`` сами по себе раскрывают.
        """
        found: list[Path] = []
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(name for name in dirnames if name not in _SKIP_DIRS)
            for filename in sorted(filenames):
                if len(found) >= _MAX_FILES:
                    return found
                candidate = Path(dirpath) / filename
                if not self._is_within_root(candidate):
                    continue
                found.append(candidate)
        return found

    def _is_within_root(self, path: Path) -> bool:
        """Путь после разрешения симлинков остаётся внутри корня проекта."""
        try:
            resolved = path.resolve()
        except (OSError, RuntimeError, ValueError):
            return False
        try:
            resolved.relative_to(self.root)
        except ValueError:
            return False
        return True

    def _read_text_limited(self, file: Path) -> str | None:
        """Прочитать небольшой текстовый файл. Бинарные и большие — пропустить.

        Открываем через :meth:`_open_regular`: проверка типа и ``st_nlink``
        идёт уже по дескриптору, а ``O_NONBLOCK`` не даёт FIFO заблокировать
        поиск. После открытия размер сверяем с ``fstat``.
        """
        # Симлинк внутри корня должен искаться: _iter_text_files уже проверил
        # разрешённый путь, поэтому открываем именно цель (O_NOFOLLOW дальше
        # страхует финальный компонент).
        try:
            target = file.resolve()
        except (OSError, RuntimeError, ValueError):
            return None
        try:
            target.relative_to(self.root)
        except ValueError:
            return None
        try:
            fd = self._open_regular(target, os.O_RDONLY)
        except (OSError, ValueError):
            return None
        try:
            st = os.fstat(fd)
            if st.st_size > _MAX_FILE_BYTES:
                return None
            with os.fdopen(fd, "rb") as handle:
                fd = -1
                raw = handle.read(_MAX_FILE_BYTES + 1)
        except OSError:
            return None
        finally:
            if fd != -1:
                try:
                    os.close(fd)
                except OSError:
                    pass
        if len(raw) > _MAX_FILE_BYTES:
            return None
        text = raw.decode("utf-8", errors="replace")
        if "\x00" in text:
            return None
        return text

    # --- Калькулятор --------------------------------------------------

    def calculator(self, expr: Any) -> str:
        raw = str(expr or "").strip()
        if not raw:
            return _friendly_error("пустое выражение. Например: 2+2.")

        try:
            tree = ast.parse(raw, mode="eval")
            value = self._eval_math(tree)
        except SyntaxError:
            return _friendly_error("не получилось разобрать выражение. Используй числа и + - * / // % **.")
        except ZeroDivisionError:
            return _friendly_error("делить на ноль нельзя.")
        except OverflowError:
            return _friendly_error("получилось слишком большое число.")
        except ValueError as exc:
            return _friendly_error(str(exc))

        if isinstance(value, float):
            if value != value or value in (float("inf"), float("-inf")):
                return _friendly_error("получилось слишком большое число.")
            if value.is_integer() and abs(value) < 10**16:
                value = int(value)

        return str(value)

    def _eval_math(self, node: ast.AST) -> int | float:
        if isinstance(node, ast.Expression):
            return self._eval_math(node.body)
        if isinstance(node, ast.Constant):
            value = node.value
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("можно использовать только числа.")
            return value
        if isinstance(node, ast.UnaryOp):
            if not isinstance(node.op, (ast.UAdd, ast.USub)):
                raise ValueError("такая операция не разрешена.")
            operand = self._eval_math(node.operand)
            return operand if isinstance(node.op, ast.UAdd) else -operand
        if isinstance(node, ast.BinOp):
            if not isinstance(node.op, _ALLOWED_BINOPS):
                raise ValueError("такая операция не разрешена.")
            left = self._eval_math(node.left)
            right = self._eval_math(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.FloorDiv):
                return left // right
            if isinstance(node.op, ast.Mod):
                return left % right
            if isinstance(node.op, ast.Pow):
                if abs(right) > 1000:
                    raise ValueError("степень слишком большая.")
                result = left ** right
                if isinstance(result, complex):
                    raise ValueError("такая операция не разрешена.")
                return result
        raise ValueError("можно использовать только числа, скобки и + - * / // % **.")

    # --- Вспомогательное ---------------------------------------------

    def _display(self, target: Path) -> str:
        try:
            return str(target.relative_to(self.root))
        except ValueError:
            return target.name
