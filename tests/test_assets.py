"""Синхронность встроенной палитры и утверждённого ``palette.json``.

Встроенный ``DEFAULT_PALETTE`` — аварийный вариант на случай, если пользователь
удалил или повредил ``assets/pets/bear/palette.json``. Он не должен
расходиться с утверждённым артом: после гейта G5 цвет глаз был осветлён
(#7A5C3E вместо #2B1D14), иначе питомец на тёмном фоне остаётся без глаз.
"""

from __future__ import annotations

import json
import unittest

from teddy import assets
from teddy.render import ANSI16

PALETTE_PATH = assets.PROJECT_ROOT / "assets" / "pets" / "bear" / "palette.json"


def ansi_code(value: object) -> int:
    """``"bright black"``/``"90"``/90 → номер SGR-цвета."""
    if isinstance(value, bool):
        raise TypeError("bool не является цветом")
    if isinstance(value, int):
        return value
    text = str(value).strip().lower()
    if text.isdigit():
        return int(text)
    return ANSI16[text]


class DefaultPaletteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        data = json.loads(PALETTE_PATH.read_text(encoding="utf-8"))
        cls.tokens = data["tokens"]
        cls.stages = assets.STAGES

    def test_same_token_set(self) -> None:
        self.assertEqual(
            set(assets.DEFAULT_PALETTE),
            set(self.tokens),
            "набор токенов встроенной палитры разошёлся с palette.json",
        )

    def test_truecolor_matches(self) -> None:
        for token, spec in assets.DEFAULT_PALETTE.items():
            with self.subTest(token=token):
                self.assertEqual(
                    spec["truecolor"].lower(),
                    self.tokens[token]["truecolor"].lower(),
                    f"{token}: встроенный цвет не совпадает с утверждённым",
                )

    def test_xterm256_matches(self) -> None:
        for token, spec in assets.DEFAULT_PALETTE.items():
            with self.subTest(token=token):
                self.assertEqual(
                    spec["256"],
                    self.tokens[token]["x256"],
                    f"{token}: встроенный 256-цвет не совпадает с утверждённым",
                )

    def test_ansi16_matches(self) -> None:
        for token, spec in assets.DEFAULT_PALETTE.items():
            with self.subTest(token=token):
                self.assertEqual(
                    ansi_code(spec["16"]),
                    ansi_code(self.tokens[token]["ansi16"]),
                    f"{token}: встроенный 16-цвет не совпадает с утверждённым",
                )


class PaletteLoadingTest(unittest.TestCase):
    def test_eye_visible_on_dark_terminal(self) -> None:
        """Регрессия G5: глазницы не сливаются с тёмным фоном."""
        eye = assets.load_palette("bear")["EYE"]
        self.assertEqual(eye["truecolor"].lower(), "#7a5c3e")

    def test_cryptic_stage_override_applied(self) -> None:
        eye = assets.load_palette("bear", stage="cryptic")["EYE"]
        self.assertEqual(eye["truecolor"].lower(), "#5e5286")

    def test_missing_palette_falls_back_to_approved_colors(self) -> None:
        """Без palette.json движок берёт встроенные цвета, а не старые."""
        palette = assets.load_palette("__no_such_pet__")
        self.assertEqual(palette["EYE"], assets.DEFAULT_PALETTE["EYE"])


if __name__ == "__main__":
    unittest.main()
