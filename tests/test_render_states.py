"""Инварианты рендера всех состояний питомца (stdlib, без сети).

Не сравниваем кадры с эталонными картинками (арт заморожен отдельно):
проверяем только структурные инварианты — непустой кадр, стабильный размер
в пределах состояния, детерминизм и отсутствие исключений.
"""

from __future__ import annotations

import unittest

from teddy import assets
from teddy.render import Engine

EXPECTED_STATES = ("idle", "think", "tool", "success", "error", "levelup")


def _text(canvas) -> str:
    return "\n".join(canvas.plain_lines())


class RenderStatesTest(unittest.TestCase):
    def test_states_match_assets_contract(self) -> None:
        self.assertEqual(tuple(assets.STATES), EXPECTED_STATES)

    def test_each_state_renders_nonempty_stable_and_deterministic(self) -> None:
        for stage in assets.STAGES:
            for state in EXPECTED_STATES:
                with self.subTest(stage=stage, state=state):
                    engine = Engine("bear", stage, tier="mono")
                    sizes: set[tuple[int, int]] = set()
                    texts: list[str] = []

                    # Несколько шагов анимации: размер не должен «дрожать».
                    for index in range(3):
                        canvas = engine.compose(state, index, advance=False)
                        self.assertGreater(canvas.w, 0)
                        self.assertGreater(canvas.h, 0)
                        sizes.add((canvas.w, canvas.h))
                        text = _text(canvas)
                        self.assertTrue(
                            text.strip(),
                            f"{stage}/{state}[{index}]: пустой кадр",
                        )
                        texts.append(text)

                    self.assertEqual(
                        len(sizes),
                        1,
                        f"{stage}/{state}: размеры скачут: {sorted(sizes)}",
                    )

                    # Повтор на том же движке и на свежем — одинаковый.
                    again = _text(engine.compose(state, 1, advance=False))
                    self.assertEqual(texts[1], again)
                    fresh = Engine("bear", stage, tier="mono")
                    self.assertEqual(
                        texts[1],
                        _text(fresh.compose(state, 1, advance=False)),
                    )


if __name__ == "__main__":
    unittest.main()
