"""Юнит-тесты продвинутых уровней 10+ (память, поиск, два инструмента)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from teddy.brain import MockBrain, _remember_intent, _target_file
from teddy.checks import run_check
from teddy.config import build_system_prompt, facts_line
from teddy.loop import Agent
from teddy.memory import Memory
from teddy.report import NEXT_STEPS, _next_step
from teddy.state import BADGES, State
from teddy.tools import Toolbox


class TempCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)


class RememberToolTest(TempCase):
    def test_without_memory_is_friendly_error(self) -> None:
        result = Toolbox(self.root).run(
            "remember_fact", {"key": "имя", "value": "Аня"}
        )
        self.assertTrue(result.startswith("Ошибка:"))

    def test_empty_key_or_value_rejected(self) -> None:
        memory = Memory(self.root / "memory.json")
        box = Toolbox(self.root, memory=memory)
        self.assertTrue(box.run("remember_fact", {"key": "", "value": "X"}).startswith("Ошибка:"))
        self.assertTrue(box.run("remember_fact", {"key": "имя", "value": ""}).startswith("Ошибка:"))
        self.assertEqual(memory.recall(), {})

    def test_remembers_and_persists(self) -> None:
        memory = Memory(self.root / "memory.json")
        box = Toolbox(self.root, memory=memory)
        result = box.run("remember_fact", {"key": "имя", "value": "Аня"})
        self.assertIn("Запомнил", result)
        self.assertEqual(memory.recall("имя"), "Аня")

        reloaded = Memory(self.root / "memory.json")
        self.assertEqual(reloaded.recall("имя"), "Аня")


class SearchToolTest(TempCase):
    def setUp(self) -> None:
        super().setUp()
        self.home = self.root / "teddy_home"
        self.home.mkdir()
        (self.home / "notes.txt").write_text(
            "Тедди любит космос\nвторая строка", encoding="utf-8"
        )
        self.box = Toolbox(self.root)

    def test_finds_case_insensitive_with_location(self) -> None:
        result = self.box.run("search_files", {"query": "КОСМОС"})
        self.assertIn("Нашёл", result)
        self.assertIn("notes.txt", result)
        self.assertIn(":1:", result)
        self.assertIn("космос", result)

    def test_no_match_message(self) -> None:
        result = self.box.run("search_files", {"query": "нетакогослова"})
        self.assertIn("Ничего не нашёл", result)

    def test_empty_query_rejected(self) -> None:
        self.assertTrue(
            self.box.run("search_files", {"query": "  "}).startswith("Ошибка:")
        )

    def test_sandbox_rejects_parent(self) -> None:
        result = self.box.run("search_files", {"query": "x", "path": "../"})
        self.assertTrue(result.startswith("Ошибка:"))

    def test_skips_binary_files(self) -> None:
        (self.home / "bin.dat").write_bytes(b"\x00\x01" + "космос".encode("utf-8") + b"\x00")
        result = self.box.run("search_files", {"query": "космос"})
        self.assertNotIn("bin.dat", result)


class CheckLevelsTest(TempCase):
    def _state(self, **flags: bool) -> State:
        state = State(self.root / "state.json")
        for key, value in flags.items():
            state.set(key, value)
        return state

    def test_level_10_requires_remembers(self) -> None:
        self.assertFalse(run_check(10, self.root, self._state())[0])
        self.assertTrue(run_check(10, self.root, self._state(remembers=True))[0])

    def test_level_11_requires_searched(self) -> None:
        self.assertFalse(run_check(11, self.root, self._state())[0])
        self.assertTrue(run_check(11, self.root, self._state(searched=True))[0])

    def test_level_12_requires_multi_tool(self) -> None:
        self.assertFalse(run_check(12, self.root, self._state())[0])
        self.assertTrue(run_check(12, self.root, self._state(multi_tool=True))[0])

    def test_beyond_last_level_is_completion(self) -> None:
        ok, message = run_check(13, self.root, self._state())
        self.assertFalse(ok)
        self.assertIn("пройдены", message)


class StateLevelsTest(TempCase):
    def test_new_flags_default_false_and_roundtrip(self) -> None:
        state = State(self.root / "state.json")
        for key in ("remembers", "searched", "multi_tool"):
            self.assertFalse(state.get(key))
        state.set("remembers", True)
        state.set("multi_tool", True)
        state.save()

        reloaded = State(self.root / "state.json")
        self.assertTrue(reloaded.get("remembers"))
        self.assertTrue(reloaded.get("multi_tool"))
        self.assertFalse(reloaded.get("searched"))

    def test_badges_for_new_levels(self) -> None:
        self.assertEqual(BADGES.get(10), "Память")
        self.assertEqual(BADGES.get(11), "Библиотекарь")
        self.assertEqual(BADGES.get(12), "Мастер")

    def test_advance_from_twelve_awards_master(self) -> None:
        state = State(self.root / "state.json")
        state.set("level", 12)
        state.advance()
        self.assertEqual(state.get("level"), 13)
        self.assertIn("Мастер", state.get("badges"))


class MockBrainLevelsTest(TempCase):
    def _agent(self) -> tuple[Agent, Memory, State, Path]:
        home = self.root / "teddy_home"
        home.mkdir()
        (home / "notes.txt").write_text("Тедди любит космос", encoding="utf-8")
        memory = Memory(self.root / "memory.json")
        state = State(self.root / "state.json")
        agent = Agent(
            MockBrain(),
            Toolbox(self.root, memory=memory),
            memory,
            state=state,
            system_prompt=build_system_prompt({"name": "Тедди"}),
        )
        return agent, memory, state, home

    def test_remember_then_recall(self) -> None:
        agent, memory, state, _ = self._agent()
        agent.run("запомни, что меня зовут Аня")
        self.assertEqual(memory.recall("имя"), "Аня")
        self.assertTrue(state.get("remembers"))
        self.assertIn("Аня", agent.run("что ты помнишь"))

    def test_search_sets_flag_and_answers(self) -> None:
        agent, _, state, _ = self._agent()
        answer = agent.run("найди космос")
        self.assertTrue(state.get("searched"))
        self.assertIn("космос", answer)

    def test_two_tools_in_one_task(self) -> None:
        agent, _, state, home = self._agent()
        agent.run("посчитай 2+2 и запиши в файл teddy_home/out.txt")
        self.assertTrue(state.get("multi_tool"))
        out = home / "out.txt"
        self.assertTrue(out.exists())
        self.assertEqual(out.read_text(encoding="utf-8"), "4")

    def test_recall_phrase_is_not_a_remember_command(self) -> None:
        # «что ты запомнил?» — вопрос, а не команда; память не должна засоряться.
        agent, memory, state, _ = self._agent()
        answer = agent.run("что ты запомнил?")
        self.assertIn("не запомнил", answer)
        self.assertEqual(memory.recall(), {})
        self.assertFalse(state.get("remembers"))

    def test_calculation_not_shadowed_by_search(self) -> None:
        agent, _, _, _ = self._agent()
        self.assertIn("4", agent.run("найди 2+2"))

    def test_mimic_still_wins_over_calculation(self) -> None:
        agent, _, _, _ = self._agent()
        # Число рядом с мимикой — это повтор, а не пример для счёта.
        self.assertIn("ушкам", agent.run("помаши ушками 2 раза"))

    def test_tool_error_stops_the_loop(self) -> None:
        agent, _, _, _ = self._agent()
        answer = agent.run("посчитай 5+5 и запиши в файл ../evil.txt")
        self.assertTrue(answer.startswith("Ошибка:"))


class IntentParsingTest(unittest.TestCase):
    def test_remember_requires_imperative(self) -> None:
        self.assertIsNone(_remember_intent("что ты запомнил?"))
        self.assertIsNone(_remember_intent("запомнил"))
        self.assertIsNone(_remember_intent("запомнишь завтра"))
        self.assertEqual(
            _remember_intent("запомни, что меня зовут Аня"),
            {"key": "имя", "value": "Аня"},
        )

    def test_target_file_keeps_spaces_and_default(self) -> None:
        self.assertEqual(_target_file("запиши в файл мои ответы.txt"), "мои ответы.txt")
        self.assertEqual(_target_file("запиши в файл out.txt."), "out.txt")
        self.assertEqual(
            _target_file("посчитай 2+2 и запиши в файл"), "teddy_home/answer.txt"
        )


class SearchSandboxSymlinkTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.proj = self.tmp / "proj"
        self.proj.mkdir()
        self.secret = self.tmp / "secret.txt"
        self.secret.write_text("СЕКРЕТНОЕСЛОВО", encoding="utf-8")
        self.link = self.proj / "link.txt"
        try:
            self.link.symlink_to(self.secret)
        except (OSError, NotImplementedError):
            self.skipTest("симлинки недоступны на этой платформе")

    def test_symlink_outside_root_is_not_read(self) -> None:
        # Запрос короче секрета: сообщение «ничего не нашёл» эхом содержит
        # запрос, поэтому проверяем, что наружу не утекло полное содержимое.
        result = Toolbox(self.proj).run("search_files", {"query": "СЕКРЕТ"})
        self.assertIn("Ничего не нашёл", result)
        self.assertNotIn("СЕКРЕТНОЕСЛОВО", result)


class PromptAndReportTest(TempCase):
    def test_facts_line_and_prompt(self) -> None:
        self.assertEqual(facts_line({}), "")
        self.assertIn("имя — Аня", facts_line({"имя": "Аня"}))
        prompt = build_system_prompt({"name": "Тедди"}, {"имя": "Аня"})
        self.assertIn("Ты помнишь о хозяине", prompt)
        self.assertIn("Аня", prompt)

    def test_report_next_steps_cover_new_levels(self) -> None:
        for level in (10, 11, 12):
            self.assertIn(level, NEXT_STEPS)
        self.assertNotEqual(_next_step(12), "все уровни пройдены")
        self.assertEqual(_next_step(13), "все уровни пройдены")


if __name__ == "__main__":
    unittest.main()
