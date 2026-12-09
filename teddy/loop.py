"""Агентный цикл Тедди: модель → инструмент → результат → ответ."""

from __future__ import annotations

import json

from .brain import Brain
from .config import facts_line
from .memory import Memory
from .state import State
from .tools import TOOL_SCHEMAS, UNKNOWN_TOOL_PREFIX, Toolbox


class Agent:
    """Минимальный агент: думает, вызывает инструменты, отвечает."""

    def __init__(
        self,
        brain: Brain,
        toolbox: Toolbox,
        memory: Memory,
        state: State | None = None,
        max_steps: int = 6,
        system_prompt: str = "",
    ):
        self.brain = brain
        self.toolbox = toolbox
        self.memory = memory
        self.state = state
        self.max_steps = max_steps
        self.system_prompt = system_prompt

    def _system_prompt(self) -> str:
        """Системный промпт с актуальными фактами памяти (уровень 10)."""
        base = self.system_prompt or ""
        facts = self.memory.recall() if self.memory is not None else {}
        line = facts_line(facts)
        if line:
            return (base + " " + line).strip()
        return base

    def run(self, user_text: str) -> str:
        """Ответить на сообщение пользователя, при необходимости вызвав инструменты."""
        begin_turn = getattr(self.toolbox, "begin_turn", None)
        if callable(begin_turn):
            begin_turn()
        self.memory.add_message("user", str(user_text))
        tools_used = 0
        names_used: set[str] = set()

        for step in range(self.max_steps):
            messages = self.memory.history()
            system = self._system_prompt()
            if system:
                messages = [{"role": "system", "content": system}] + messages
            try:
                reply = self.brain.ask(messages, TOOL_SCHEMAS)
            except Exception:
                return "Ой! Я задумался и запутался. Попробуй написать ещё раз."

            if not isinstance(reply, dict):
                reply = {}

            tool_calls = reply.get("tool_calls")
            if isinstance(tool_calls, list) and tool_calls:
                prepared: list[tuple[str, str, dict]] = []
                stored_calls: list[dict] = []

                for index, call in enumerate(tool_calls):
                    if not isinstance(call, dict):
                        continue
                    name = str(call.get("name") or "")
                    arguments = call.get("arguments")
                    if not isinstance(arguments, dict):
                        if isinstance(arguments, str):
                            try:
                                parsed = json.loads(arguments)
                            except (TypeError, ValueError):
                                parsed = {}
                            arguments = parsed if isinstance(parsed, dict) else {}
                        else:
                            arguments = {}
                    call_id = str(call.get("id") or f"call_{step}_{index}")
                    prepared.append((call_id, name, arguments))
                    stored_calls.append(
                        {"id": call_id, "name": name, "arguments": arguments}
                    )

                if not prepared:
                    text = "Я попробовал позвать инструмент, но не понял как."
                    self.memory.add_message("assistant", text)
                    return text

                # Сначала сообщение ассистента с вызовами, затем их результаты.
                self.memory.add_message(
                    "assistant", str(reply.get("text") or ""), tool_calls=stored_calls
                )
                for call_id, name, arguments in prepared:
                    result = self.toolbox.run(name, arguments)
                    # Незнакомый инструмент не считается «настоящим» вызовом,
                    # иначе два разных опечатанных имени включили бы multi_tool.
                    if not result.startswith(UNKNOWN_TOOL_PREFIX):
                        names_used.add(name)
                    self.memory.add_message("tool", result, tool_call_id=call_id)

                tools_used += len(prepared)
                if self.state is not None:
                    self.state.set("used_tool", True)
                    if tools_used >= 2:
                        self.state.set("multi_step", True)
                    if len(names_used) >= 2:
                        self.state.set("multi_tool", True)
                    if "remember_fact" in names_used:
                        self.state.set("remembers", True)
                    if "search_files" in names_used:
                        self.state.set("searched", True)
                continue

            text = reply.get("text")
            if not isinstance(text, str) or not text.strip():
                text = "Я тут! Но не придумал, что сказать. Спроси меня ещё раз."

            self.memory.add_message("assistant", text)
            if self.state is not None:
                self.state.set("talked", True)
            return text

        return "(Тедди задумался и остановился.)"
