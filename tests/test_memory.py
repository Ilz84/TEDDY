"""Тесты лимитов истории памяти: длина, число и объём сообщений."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from teddy.memory import Memory

MAX_MESSAGES = 200
MAX_MESSAGE_CHARS = 20_000
MAX_TOTAL_CHARS = 400_000
TRUNCATED_MARK = "… сообщение сокращено."


class MemoryLimitsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "memory.json"

    def _write_raw(self, data: object) -> None:
        if isinstance(data, str):
            self.path.write_text(data, encoding="utf-8")
        else:
            self.path.write_text(
                json.dumps(data, ensure_ascii=False), encoding="utf-8"
            )

    def test_add_message_keeps_last_200(self) -> None:
        memory = Memory(self.path)
        for i in range(250):
            memory.add_message("user", f"сообщение {i}")

        history = memory.history()
        self.assertEqual(len(history), MAX_MESSAGES)
        self.assertEqual(history[0]["content"], "сообщение 50")
        self.assertEqual(history[-1]["content"], "сообщение 249")

    def test_long_message_truncated_with_note(self) -> None:
        memory = Memory(self.path)
        memory.add_message("user", "а" * 30_000)

        content = memory.history()[0]["content"]
        self.assertEqual(len(content), MAX_MESSAGE_CHARS)
        self.assertTrue(content.endswith(TRUNCATED_MARK))
        self.assertTrue(content.startswith("а"))

    def test_total_limit_drops_oldest_on_add(self) -> None:
        memory = Memory(self.path)
        for i in range(100):
            memory.add_message("user", f"{i:04d}-" + "x" * 5000)

        history = memory.history()
        self.assertEqual(len(history), 79)
        self.assertEqual(history[0]["content"], f"{21:04d}-" + "x" * 5000)
        self.assertEqual(history[-1]["content"], f"{99:04d}-" + "x" * 5000)
        self.assertLessEqual(
            sum(len(message["content"]) for message in history),
            MAX_TOTAL_CHARS,
        )

    def test_load_trims_oversized_file(self) -> None:
        messages = [
            {"role": "user", "content": f"{i:04d}-" + "x" * 5000}
            for i in range(250)
        ]
        self._write_raw({"messages": messages, "facts": {"имя": "Аня"}})

        memory = Memory(self.path)
        history = memory.history()
        self.assertEqual(len(history), 79)
        self.assertEqual(history[0]["content"], f"{171:04d}-" + "x" * 5000)
        self.assertEqual(history[-1]["content"], f"{249:04d}-" + "x" * 5000)
        self.assertLessEqual(
            sum(len(message["content"]) for message in history),
            MAX_TOTAL_CHARS,
        )
        self.assertEqual(memory.recall("имя"), "Аня")

    def test_load_truncates_long_message(self) -> None:
        self._write_raw(
            {
                "messages": [
                    {"role": "user", "content": "короткое"},
                    {"role": "assistant", "content": "а" * 30_000},
                ],
                "facts": {},
            }
        )

        memory = Memory(self.path)
        history = memory.history()
        self.assertEqual(history[0]["content"], "короткое")
        self.assertEqual(len(history[1]["content"]), MAX_MESSAGE_CHARS)
        self.assertTrue(history[1]["content"].endswith(TRUNCATED_MARK))

    def test_leading_tool_message_is_dropped_with_trimmed_call(self) -> None:
        call = {
            "id": "call-1",
            "type": "function",
            "function": {"name": "list_files", "arguments": "{}"},
        }
        messages = [
            {"role": "assistant", "content": "ок", "tool_calls": [call]},
            {"role": "tool", "content": "т" * 20_000, "tool_call_id": "call-1"},
        ] + [
            {"role": "user", "content": "у" * 20_000} for _ in range(19)
        ]
        self._write_raw({"messages": messages, "facts": {}})

        memory = Memory(self.path)
        history = memory.history()
        self.assertEqual(len(history), 19)
        self.assertNotEqual(history[0]["role"], "tool")
        self.assertFalse(any(message.get("role") == "tool" for message in history))

    def test_broken_json_starts_empty(self) -> None:
        self._write_raw("{ это не json")

        memory = Memory(self.path)
        self.assertEqual(memory.history(), [])
        self.assertEqual(memory.recall(), {})

    def test_save_keeps_json_shape(self) -> None:
        memory = Memory(self.path)
        memory.add_message("user", "привет")
        memory.remember("имя", "Аня")
        memory.save()

        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(set(data), {"messages", "facts"})
        self.assertEqual(data["facts"], {"имя": "Аня"})
        self.assertEqual(data["messages"][0]["role"], "user")
        self.assertEqual(data["messages"][0]["content"], "привет")


if __name__ == "__main__":
    unittest.main()
