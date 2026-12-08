"""Юнит-тесты рендера питомца: кадры и живые выражения (только stdlib)."""

from __future__ import annotations

import unittest

from teddy.ascii import Pet
from teddy.render import Engine

STAGES = ("baby", "teen", "cryptic")


def text_of(engine: Engine, index: int) -> str:
    """Mono-текст кадра idle с наложенным выражением (без ANSI)."""
    canvas = engine.compose("idle", index, advance=False)
    return "\n".join(canvas.plain_lines())


class IdleFramesTest(unittest.TestCase):
    def test_idle_frames_nonempty_and_stable_width(self) -> None:
        for stage in STAGES:
            with self.subTest(stage=stage):
                frames = Pet(stage=stage).frames("idle")
                self.assertTrue(frames, "idle-кадры не должны быть пустыми")
                widths = []
                for frame in frames:
                    self.assertTrue(
                        any(line.strip() for line in frame.splitlines()),
                        "кадр не должен быть полностью пустым",
                    )
                    widths.append(
                        max((len(line) for line in frame.splitlines()), default=0)
                    )
                self.assertGreater(widths[0], 0)
                self.assertEqual(
                    len(set(widths)), 1, f"ширина кадров скачет: {widths}"
                )


class ExpressionTest(unittest.TestCase):
    def test_smile_adds_star_marks(self) -> None:
        for stage in STAGES:
            with self.subTest(stage=stage):
                engine = Engine("bear", stage, tier="mono")
                engine.set_expression("smile")
                body = text_of(engine, 0) + text_of(engine, 1)
                self.assertIn("✧", body)
                self.assertIn("✦", body)

    def test_blink_closes_eyes_in_two_of_three_steps(self) -> None:
        for stage in STAGES:
            with self.subTest(stage=stage):
                engine = Engine("bear", stage, tier="mono")
                engine.set_expression("blink")
                steps = [text_of(engine, index) for index in range(3)]
                closed = [step for step in steps if "◡" in step]
                self.assertEqual(
                    len(closed), 2, "глаза должны быть закрыты 2 шага из 3"
                )

    def test_wink_closes_one_eye_and_adds_spark(self) -> None:
        for stage in STAGES:
            with self.subTest(stage=stage):
                engine = Engine("bear", stage, tier="mono")
                engine.set_expression("wink")
                body = text_of(engine, 0)
                self.assertEqual(body.count("◡"), 1, "закрыт должен быть один глаз")
                self.assertIn("✧", body)

    def test_unknown_expression_does_not_break_render(self) -> None:
        engine = Engine("bear", "baby", tier="mono")
        before = text_of(engine, 0)
        engine.set_expression("не-выражение")
        self.assertIsNone(engine.expression)
        after = text_of(engine, 0)
        self.assertEqual(before, after)
        self.assertTrue(after.strip())

    def test_pet_expressions_returns_four_names(self) -> None:
        expressions = Pet().expressions()
        self.assertEqual(len(expressions), 4)
        self.assertEqual(
            set(expressions), {"smile", "wink", "ears", "blink"}
        )


if __name__ == "__main__":
    unittest.main()
