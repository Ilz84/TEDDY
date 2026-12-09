"""«Мозг» Тедди: mock, локальный Ollama и облако.

Единый интерфейс Brain.ask(messages, tools) возвращает словарь:

    {"text": "...", "tool_calls": [{"name": "...", "arguments": {...}}]}

MockBrain работает полностью оффлайн и детерминированно — это режим по
умолчанию для школы, телефона и демо.
"""

from __future__ import annotations

import ast
import json
import re
import urllib.error
import urllib.request

from typing import Any

Message = dict
ToolCall = dict


class Brain:
    """Базовый интерфейс «мозга»."""

    def ask(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        """Ответить на историю сообщений. Возвращает text и tool_calls."""
        raise NotImplementedError


def _allowed_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _expression_is_valid(expr: str) -> bool:
    """Проверить, что строка — простое арифметическое выражение."""
    if not expr or not any(ch.isdigit() for ch in expr):
        return False
    if not any(ch in "+-*/%" for ch in expr):
        return False

    try:
        tree = ast.parse(expr, mode="eval")
    except (SyntaxError, ValueError):
        return False

    allowed_binops = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)

    def check(node: ast.AST) -> bool:
        if isinstance(node, ast.Expression):
            return check(node.body)
        if isinstance(node, ast.Constant):
            return _allowed_number(node.value)
        if isinstance(node, ast.UnaryOp):
            return isinstance(node.op, (ast.UAdd, ast.USub)) and check(node.operand)
        if isinstance(node, ast.BinOp):
            return isinstance(node.op, allowed_binops) and check(node.left) and check(node.right)
        return False

    return check(tree)


def _extract_expressions(text: str) -> list[str]:
    """Найти в тексте все простые арифметические выражения."""
    found: list[str] = []

    for match in re.finditer(r"[0-9+\-*/().%\s]+", text):
        candidate = match.group(0).strip()
        candidate = candidate.strip(" \t\r\n,;:")

        while candidate and not _expression_is_valid(candidate):
            candidate = candidate[:-1].rstrip()
        while candidate and not _expression_is_valid(candidate):
            candidate = candidate[1:].lstrip()

        if candidate and _expression_is_valid(candidate) and candidate not in found:
            found.append(candidate)

    return found


def _extract_expression(text: str) -> str | None:
    """Найти в тексте пользователя первое арифметическое выражение."""
    expressions = _extract_expressions(text)
    return expressions[0] if expressions else None


def _expression_times(lowered: str) -> int:
    """Понять, просят повторить мимику дважды."""
    if any(marker in lowered for marker in ("дважд", "два раза", "2 раза", "две")):
        return 2
    return 1


def _expression_side(lowered: str) -> str | None:
    """Определить сторону для подмигивания по словам ребёнка."""
    if any(marker in lowered for marker in ("левым", "левый", "левую")):
        return "left"
    if any(marker in lowered for marker in ("правым", "правый", "правую")):
        return "right"
    return None


def _expression_intent(text: str) -> dict | None:
    """Распознать просьбу показать мимику. Порядок: wink, blink, ears, smile."""
    lowered = text.lower()

    if any(marker in lowered for marker in ("подмигни", "подмигнуть", "подмигива", "подмигн")):
        arguments: dict = {"expression": "wink", "times": _expression_times(lowered)}
        side = _expression_side(lowered)
        if side is not None:
            arguments["side"] = side
        return arguments

    if any(marker in lowered for marker in ("моргни", "мигни", "поморгай", "закрой глаз")):
        return {"expression": "blink", "times": _expression_times(lowered)}

    has_ear = any(marker in lowered for marker in ("ух", "ушам", "ушкам", "ушами"))
    has_ear_action = any(
        marker in lowered
        for marker in ("помаши", "пошевел", "подвигай", "двигай", "шевел")
    )
    if has_ear and has_ear_action:
        return {"expression": "ears", "times": _expression_times(lowered)}

    if any(
        marker in lowered
        for marker in ("улыбнись", "улыбни", "улыбка", "улыбочку")
    ):
        return {"expression": "smile", "times": _expression_times(lowered)}

    return None


def _asks_about_expressions(lowered: str) -> bool:
    """Спрашивают ли, какие выражения умеет Тедди."""
    return any(
        marker in lowered
        for marker in ("какие выражения", "что ты умеешь показывать", "мимик")
    )


_REMEMBER_WORD = "запомни"
# Только повелительное «запомни». «запомнил», «запомнишь», «запомнит», «запомните»,
# «запомнить», «запомним», «запомнится» — не команда (иначе ловится «что ты запомнил»).
_REMEMBER_RE = re.compile(r"(?<![а-яё])запомни(?!л|ть|шь|т|м|те|ся)")
_SEARCH_TRIGGERS = ("найди", "найти", "поищи", "поискать", "поиск", "отыщи")
_WRITE_MARKERS = ("запиши", "записать", "сохрани", "в файл")
_RECALL_MARKERS = (
    "что ты помнишь",
    "что помнишь",
    "что ты запомнил",
    "что запомнил",
    "что ты обо мне знаешь",
    "что ты знаешь обо мне",
)


def _remember_intent(text: str) -> dict | None:
    """Распознать просьбу запомнить факт (уровень 10)."""
    lowered = text.lower()
    match = _REMEMBER_RE.search(lowered)
    if match is None:
        return None

    key = "заметка"
    if "меня зовут" in lowered:
        key = "имя"
        start = lowered.find("меня зовут") + len("меня зовут")
    elif "моё имя" in lowered or "мое имя" in lowered:
        key = "имя"
        marker = "моё имя" if "моё имя" in lowered else "мое имя"
        start = lowered.find(marker) + len(marker)
    else:
        start = match.start() + len(_REMEMBER_WORD)

    value = text[start:].lstrip(" .,:;")
    for lead in ("что ", "чтобы ", "как "):
        if value.lower().startswith(lead):
            value = value[len(lead):]
    value = value.strip(" .,:;!?")
    if not value:
        return None
    return {"key": key, "value": value}


def _search_intent(text: str) -> dict | None:
    """Распознать просьбу поискать в файлах (уровень 11)."""
    lowered = text.lower()
    trigger = next((item for item in _SEARCH_TRIGGERS if item in lowered), None)
    if trigger is None:
        return None

    query = text[lowered.find(trigger) + len(trigger):].strip(" .,:;!?")
    for lead in (
        "слово ",
        "слова ",
        "фразу ",
        "в моих файлах ",
        "в файлах ",
        "в файле ",
        "по файлам ",
        "по файлу ",
    ):
        if query.lower().startswith(lead):
            query = query[len(lead):].strip(" .,:;!?")
    if not query:
        return None
    return {"query": query}


def _wants_write(lowered: str) -> bool:
    """Просят ли записать результат в файл (уровень 12)."""
    return any(marker in lowered for marker in _WRITE_MARKERS)


def _target_file(text: str) -> str:
    """Имя файла из фразы «… в файл <имя>» или путь по умолчанию."""
    match = re.search(r"в файл\s+(.+)$", text, re.IGNORECASE)
    if match:
        candidate = match.group(1).strip().strip("\"'").rstrip(" .,:;!?")
        if candidate:
            return candidate
    return "teddy_home/answer.txt"


def _remembered_phrases(messages: list[dict]) -> list[str]:
    """Найти в истории подтверждения «Запомнил: …» из инструмента памяти."""
    phrases: list[str] = []
    for message in messages:
        if message.get("role") != "tool":
            continue
        content = str(message.get("content") or "")
        if content.startswith("Запомнил:"):
            phrases.append(content)
    return phrases


class MockBrain(Brain):
    """Детерминированный оффлайн-мозг без сети."""

    def ask(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        user_text = ""
        for message in reversed(messages):
            if message.get("role") == "user":
                user_text = str(message.get("content") or "")
                break
        if not user_text and messages:
            user_text = str(messages[-1].get("content") or "")

        expressions = _extract_expressions(user_text)
        wants_calculation = "посчитай" in user_text.lower()
        last = messages[-1] if messages else {}

        # Имя из системного промпта, чтобы даже демо-мозг звался так, как задал ребёнок.
        persona_name = "Тедди"
        for message in messages:
            if message.get("role") == "system":
                match = re.search(r"Тебя зовут ([^.]+)\.", str(message.get("content") or ""))
                if match:
                    persona_name = match.group(1).strip() or persona_name
                break

        # Считаем только результаты инструментов текущего хода, а не всей истории:
        # иначе при повторном разговоре смешаются ответы прошлых сообщений.
        last_user_index = 0
        for index in range(len(messages) - 1, -1, -1):
            if messages[index].get("role") == "user":
                last_user_index = index
                break

        if last.get("role") != "tool" and tools:
            if any(marker in user_text.lower() for marker in _RECALL_MARKERS):
                remembered = _remembered_phrases(messages)
                if remembered:
                    listed = "; ".join(
                        phrase[len("Запомнил:"):].strip() for phrase in remembered
                    )
                    return {"text": "Я помню: " + listed, "tool_calls": []}
                return {
                    "text": "Я пока ничего не запомнил. Скажи: «запомни, что …».",
                    "tool_calls": [],
                }

            remember = _remember_intent(user_text)
            if remember is not None:
                return {
                    "text": "",
                    "tool_calls": [
                        {"name": "remember_fact", "arguments": remember}
                    ],
                }

            # Пример важнее поиска: «найди 2+2» — это счёт, а не поиск по файлам.
            # Но мимика («помаши ушками 2 раза») остаётся в приоритете.
            if tools and expressions and _expression_intent(user_text) is None:
                return {
                    "text": "",
                    "tool_calls": [
                        {"name": "calculator", "arguments": {"expr": expressions[0]}}
                    ],
                }

            search = _search_intent(user_text)
            if search is not None:
                return {
                    "text": "",
                    "tool_calls": [
                        {"name": "search_files", "arguments": search}
                    ],
                }

            intent = _expression_intent(user_text)
            if intent is not None:
                return {
                    "text": "",
                    "tool_calls": [
                        {"name": "teddy_set_expression", "arguments": intent}
                    ],
                }
            if _asks_about_expressions(user_text.lower()):
                return {
                    "text": (
                        "Я умею: улыбнуться, подмигнуть, пошевелить ушками и "
                        "моргнуть. Попроси меня!"
                    ),
                    "tool_calls": [],
                }

        if last.get("role") == "tool":
            tool_results = [
                str(message.get("content") or "")
                for message in messages[last_user_index + 1 :]
                if message.get("role") == "tool"
            ]
            lowered = user_text.lower()
            wrote = any(result.startswith("Записал") for result in tool_results)

            # Ошибка инструмента — честно сообщаем и не повторяем бессмысленно.
            if tool_results and tool_results[-1].startswith("Ошибка:"):
                return {"text": tool_results[-1], "tool_calls": []}

            if expressions and len(tool_results) < len(expressions):
                expression = expressions[len(tool_results)]
                return {
                    "text": "",
                    "tool_calls": [
                        {"name": "calculator", "arguments": {"expr": expression}}
                    ],
                }

            # Уровень 12: посчитали — теперь запишем результат в файл.
            if _wants_write(lowered) and not wrote and tool_results:
                return {
                    "text": "",
                    "tool_calls": [
                        {
                            "name": "write_file",
                            "arguments": {
                                "path": _target_file(user_text),
                                "text": tool_results[-1],
                            },
                        }
                    ],
                }

            if wrote:
                return {"text": "Готово! Записал результат в файл.", "tool_calls": []}

            if len(tool_results) > 1:
                return {
                    "text": "Готово! Результаты: " + ", ".join(tool_results),
                    "tool_calls": [],
                }

            if tool_results:
                result = tool_results[-1]
                # Результаты поиска и памяти звучат понятно сами по себе.
                if result.startswith(("Нашёл", "Ничего", "Запомнил")):
                    return {"text": result, "tool_calls": []}
                # Инструменты мимики сами возвращают фразу с «Готово»;
                # не дублируем префикс.
                text = result if result.startswith("Готово") else "Готово: " + result
                return {"text": text, "tool_calls": []}

            return {"text": "Готово.", "tool_calls": []}

        if tools and expressions:
            return {
                "text": "",
                "tool_calls": [
                    {"name": "calculator", "arguments": {"expr": expressions[0]}}
                ],
            }

        if tools and wants_calculation:
            return {
                "text": "Напиши пример, который нужно посчитать, например: 2+2.",
                "tool_calls": [],
            }

        return {
            "text": f"Привет! Я {persona_name}, твой питомец. Я пока маленький, но учусь.",
            "tool_calls": [],
        }


def _normalize_arguments(raw: Any) -> dict:
    """Привести аргументы вызова инструмента к словарю."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except (TypeError, ValueError):
            return {}
        if isinstance(parsed, dict):
            return parsed
    return {}


def _normalize_tool_calls(raw_calls: Any) -> list[dict]:
    """Привести tool_calls Ollama/OpenAI к общему формату."""
    result: list[dict] = []
    if not isinstance(raw_calls, list):
        return result

    for call in raw_calls:
        if not isinstance(call, dict):
            continue
        function = call.get("function")
        if isinstance(function, dict):
            name = function.get("name")
            arguments = function.get("arguments")
        else:
            name = call.get("name")
            arguments = call.get("arguments")

        if not name:
            continue

        result.append(
            {
                "id": str(call.get("id") or ""),
                "name": str(name),
                "arguments": _normalize_arguments(arguments),
            }
        )

    return result


def _openai_messages(messages: list[dict]) -> list[dict]:
    """Превратить внутреннюю историю в формат OpenAI /chat/completions."""
    result: list[dict] = []
    for message in messages:
        role = message.get("role")
        if role == "assistant" and message.get("tool_calls"):
            calls = []
            for call in message.get("tool_calls") or []:
                if not isinstance(call, dict):
                    continue
                calls.append(
                    {
                        "id": str(call.get("id") or ""),
                        "type": "function",
                        "function": {
                            "name": str(call.get("name") or ""),
                            "arguments": json.dumps(
                                call.get("arguments") or {}, ensure_ascii=False
                            ),
                        },
                    }
                )
            result.append(
                {
                    "role": "assistant",
                    "content": message.get("content") or None,
                    "tool_calls": calls,
                }
            )
        elif role == "tool":
            result.append(
                {
                    "role": "tool",
                    "tool_call_id": str(message.get("tool_call_id") or ""),
                    "content": str(message.get("content") or ""),
                }
            )
        else:
            result.append(
                {"role": role, "content": message.get("content", "")}
            )
    return result


def _ollama_messages(messages: list[dict]) -> list[dict]:
    """Превратить внутреннюю историю в формат Ollama /api/chat."""
    result: list[dict] = []
    for message in messages:
        role = message.get("role")
        if role == "assistant" and message.get("tool_calls"):
            calls = []
            for call in message.get("tool_calls") or []:
                if not isinstance(call, dict):
                    continue
                calls.append(
                    {
                        "function": {
                            "name": str(call.get("name") or ""),
                            "arguments": call.get("arguments") or {},
                        }
                    }
                )
            result.append(
                {
                    "role": "assistant",
                    "content": message.get("content") or "",
                    "tool_calls": calls,
                }
            )
        elif role == "tool":
            result.append(
                {"role": "tool", "content": str(message.get("content") or "")}
            )
        else:
            result.append(
                {"role": role, "content": message.get("content", "")}
            )
    return result


def _post_json(url: str, payload: dict, headers: dict | None = None) -> dict:
    """Отправить JSON POST-запрос и вернуть разобранный ответ."""
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request_headers = {"Content-Type": "application/json"}
    if headers:
        request_headers.update(headers)

    request = urllib.request.Request(url, data=body, headers=request_headers, method="POST")
    with urllib.request.urlopen(request, timeout=60) as response:
        raw = response.read().decode("utf-8", errors="replace")

    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Ответ мозга имеет неожиданный формат.")
    return data


class OllamaBrain(Brain):
    """Локальный мозг через Ollama (http://localhost:11434)."""

    def __init__(self, config: dict):
        self.url = str(config.get("ollama_url") or "http://localhost:11434").rstrip("/")
        self.model = str(config.get("model") or "qwen3.5:4b")

    def ask(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        payload = {
            "model": self.model,
            "messages": _ollama_messages(messages),
            "tools": tools or [],
            "stream": False,
        }

        try:
            data = _post_json(self.url + "/api/chat", payload)
        except urllib.error.HTTPError as exc:
            return {
                "text": (
                    "Локальный мозг Ollama ответил ошибкой "
                    f"({exc.code}). Проверь, что модель «{self.model}» загружена."
                ),
                "tool_calls": [],
            }
        except (urllib.error.URLError, TimeoutError, OSError):
            return {
                "text": (
                    "Не получилось связаться с локальным мозгом Ollama. "
                    "Проверь, что Ollama запущен, или включи mock-режим "
                    "в config.json (backend: mock)."
                ),
                "tool_calls": [],
            }
        except ValueError:
            return {
                "text": "Ollama прислал непонятный ответ. Попробуй ещё раз.",
                "tool_calls": [],
            }

        message = data.get("message") if isinstance(data.get("message"), dict) else {}
        text = message.get("content") or ""
        if not isinstance(text, str):
            text = str(text)

        return {
            "text": text,
            "tool_calls": _normalize_tool_calls(message.get("tool_calls")),
        }


class CloudBrain(Brain):
    """Облачный мозг через OpenAI-совместимый /chat/completions."""

    def __init__(self, config: dict):
        self.base_url = str(
            config.get("cloud_base_url") or "https://openrouter.ai/api/v1"
        ).rstrip("/")
        self.model = str(config.get("cloud_model") or "")
        self.api_key = str(config.get("cloud_api_key") or "")

    def ask(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        if not self.api_key:
            return {
                "text": (
                    "Для облачного мозга нужен ключ. Открой config.json и заполни "
                    "cloud_api_key (ключ берётся у взрослого). Или включи "
                    "backend: mock."
                ),
                "tool_calls": [],
            }

        if not self.model:
            return {
                "text": (
                    "Для облачного мозга не выбрана модель. Заполни cloud_model "
                    "в config.json или включи backend: mock."
                ),
                "tool_calls": [],
            }

        payload = {
            "model": self.model,
            "messages": _openai_messages(messages),
            "tools": tools or [],
            "stream": False,
        }
        headers = {"Authorization": "Bearer " + self.api_key}

        try:
            data = _post_json(self.base_url + "/chat/completions", payload, headers)
        except urllib.error.HTTPError as exc:
            return {
                "text": (
                    "Облачный мозг ответил ошибкой "
                    f"({exc.code}). Проверь ключ, модель и интернет."
                ),
                "tool_calls": [],
            }
        except (urllib.error.URLError, TimeoutError, OSError):
            return {
                "text": (
                    "Не получилось связаться с облачным мозгом. Проверь интернет "
                    "или включи mock-режим в config.json (backend: mock)."
                ),
                "tool_calls": [],
            }
        except ValueError:
            return {
                "text": "Облачный мозг прислал непонятный ответ. Попробуй ещё раз.",
                "tool_calls": [],
            }

        choices = data.get("choices")
        message: dict = {}
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            candidate = choices[0].get("message")
            if isinstance(candidate, dict):
                message = candidate

        text = message.get("content") or ""
        if not isinstance(text, str):
            text = str(text)

        return {
            "text": text,
            "tool_calls": _normalize_tool_calls(message.get("tool_calls")),
        }


def make_brain(config: dict) -> Brain:
    """Создать мозг по настройке backend. Неизвестное значение — mock."""
    backend = str(config.get("backend") or "mock").strip().lower()
    if backend == "ollama":
        return OllamaBrain(config)
    if backend == "cloud":
        return CloudBrain(config)
    return MockBrain()
