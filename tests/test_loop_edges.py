"""Крайние случаи агентного цикла без сети (stdlib unittest).

Фейковый мозг позволяет воспроизвести исчерпание шагов, падение мозга и
пустой ответ. Проверяем дружелюбный текст, отсутствие исключений и
стектрейсов, а также корректное завершение ``Agent.run``.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from teddy import i18n
from teddy.loop import Agent
from teddy.memory import Memory
from teddy.tools import Toolbox


class _FakeBrain:
    """Мозг без сети: отдаёт заранее заданный ответ или бросает ошибку."""

    def __init__(self, reply=None, error: Exception | None = None) -> None:
        self.reply = reply
        self.error = error
        self.calls = 0

    def ask(self, messages, tools=None):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.reply


class LoopEdgesTest(unittest.TestCase):
    def setUp(self) -> None:
        i18n.configure("ru")
        self._tmp = tempfile.TemporaryDirectory(prefix="teddy_loop_edges_")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _agent(self, brain: _FakeBrain, max_steps: int = 6) -> Agent:
        return Agent(
            brain,
            Toolbox(self.root),
            Memory(self.root / "memory.json"),
            max_steps=max_steps,
        )

    def _assert_friendly(self, result: str) -> None:
        self.assertIsInstance(result, str)
        self.assertTrue(result.strip(), "ответ не должен быть пустым")
        self.assertNotIn("Traceback", result)
        self.assertNotIn("Exception", result)

    def test_max_steps_returns_friendly_stop(self) -> None:
        reply = {
            "text": "",
            "tool_calls": [
                {"id": "c1", "name": "calculator", "arguments": {"expr": "2+2"}}
            ],
        }
        brain = _FakeBrain(reply=reply)
        agent = self._agent(brain, max_steps=2)

        result = agent.run("Посчитай 2+2")

        self._assert_friendly(result)
        self.assertEqual(result, i18n.tr("loop.stopped"))
        self.assertEqual(brain.calls, 2, "цикл должен остановиться на max_steps")
        # История завершилась результатом инструмента, а не падением.
        self.assertEqual(agent.memory.history()[-1].get("role"), "tool")

    def test_brain_error_returns_friendly_message(self) -> None:
        brain = _FakeBrain(error=RuntimeError("нет сети"))
        agent = self._agent(brain)

        result = agent.run("Привет")

        self._assert_friendly(result)
        self.assertEqual(result, i18n.tr("loop.brain_error"))
        self.assertIn("Попробуй", result)

    def test_empty_replies_return_friendly_message(self) -> None:
        for reply in ({}, {"text": ""}, {"text": "   \n"}, None):
            with self.subTest(reply=repr(reply)):
                brain = _FakeBrain(reply=reply)
                agent = self._agent(brain)

                result = agent.run("Ты здесь?")

                self._assert_friendly(result)
                self.assertEqual(result, i18n.tr("loop.empty_reply"))
                self.assertEqual(
                    agent.memory.history()[-1].get("role"), "assistant"
                )


if __name__ == "__main__":
    unittest.main()
