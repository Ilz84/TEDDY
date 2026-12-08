"""Инструменты Тедди и безопасная песочница.

Все файловые операции разрешены только внутри папки проекта. Команды
запускаются без shell, по белому списку и с таймаутом. Любая ошибка
возвращается строкой по-русски, наружу исключения не выходят.
"""

from __future__ import annotations

import ast
import shlex
import subprocess
from pathlib import Path
from typing import Any

SAFE_COMMANDS = {"echo", "pwd", "ls", "dir", "cat", "type", "whoami"}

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
]

_ALLOWED_BINOPS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
_PATH_COMMANDS = {"cat", "type", "ls", "dir"}


def _friendly_error(message: str) -> str:
    return "Ошибка: " + message


class Toolbox:
    """Набор инструментов, ограниченный папкой проекта."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()

    def run(self, name: str, args: dict) -> str:
        """Выполнить инструмент. Никогда не бросает исключения наружу."""
        try:
            if not isinstance(args, dict):
                args = {}
            if name == "read_file":
                return self.read_file(args.get("path", ""))
            if name == "write_file":
                return self.write_file(args.get("path", ""), args.get("text", ""))
            if name == "list_files":
                return self.list_files(args.get("path", "."))
            if name == "run_command":
                return self.run_command(args.get("cmd", ""))
            if name == "calculator":
                return self.calculator(args.get("expr", ""))
            return _friendly_error(f"Тедди пока не знает инструмент «{name}».")
        except ValueError as exc:
            return _friendly_error(str(exc))
        except subprocess.TimeoutExpired:
            return _friendly_error("команда выполнялась слишком долго. Попробуй проще.")
        except Exception:
            return _friendly_error("Тедди не смог выполнить это действие. Попробуй ещё раз.")

    # --- Пути ---------------------------------------------------------

    def _safe_path(self, path: Any) -> Path:
        """Разрешить путь и убедиться, что он внутри корня проекта."""
        raw = str(path or ".").strip() or "."
        candidate = Path(raw)
        if not candidate.is_absolute():
            candidate = self.root / candidate

        resolved = candidate.resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError:
            raise ValueError(
                "Тедди не умеет выходить за пределы своего дома. "
                "Можно работать только внутри папки проекта."
            )
        return resolved

    # --- Файлы --------------------------------------------------------

    def read_file(self, path: Any) -> str:
        target = self._safe_path(path)
        if not target.exists():
            return _friendly_error(f"файл «{self._display(target)}» не найден.")
        if not target.is_file():
            return _friendly_error(f"«{self._display(target)}» — это не файл.")
        try:
            return target.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return _friendly_error(f"не получилось прочитать файл «{self._display(target)}».")

    def write_file(self, path: Any, text: Any) -> str:
        target = self._safe_path(path)
        if target == self.root or target.is_dir():
            return _friendly_error("нельзя записать текст в папку, нужен файл.")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(str(text), encoding="utf-8")
        except OSError:
            return _friendly_error(f"не получилось записать файл «{self._display(target)}».")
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
        for entry in entries:
            name = entry.name + ("/" if entry.is_dir() else "")
            lines.append(name)
        return "\n".join(lines)

    # --- Команды ------------------------------------------------------

    def run_command(self, cmd: Any) -> str:
        raw = str(cmd or "").strip()
        if not raw:
            return _friendly_error("команда пустая. Напиши, что выполнить.")

        try:
            tokens = shlex.split(raw)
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

        # Не даём читать/показывать файлы за пределами дома.
        if program in _PATH_COMMANDS:
            for token in tokens[1:]:
                if token.startswith("-"):
                    continue
                try:
                    self._safe_path(token)
                except ValueError as exc:
                    return _friendly_error(str(exc))

        try:
            completed = subprocess.run(
                tokens,
                cwd=str(self.root),
                shell=False,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=5,
                stdin=subprocess.DEVNULL,
            )
        except FileNotFoundError:
            return _friendly_error(
                f"команда «{tokens[0]}» не найдена в этой системе."
            )
        except subprocess.TimeoutExpired:
            return _friendly_error("команда выполнялась слишком долго. Попробуй проще.")
        except OSError:
            return _friendly_error("не получилось запустить команду.")

        output = (completed.stdout or "") + (completed.stderr or "")
        output = output.strip()
        if not output and completed.returncode == 0:
            return "Команда выполнена, вывода нет."

        if completed.returncode != 0 and output:
            return _friendly_error("команда завершилась с ошибкой:\n" + output)
        return output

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
