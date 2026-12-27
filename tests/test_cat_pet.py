"""Контракт второго готового питомца — кота: ассеты G5 и онбординг.

Арт заморожен (design/gate-log.md, G0–G5), поэтому проверяем не картинки,
а структурные инварианты: 18 cel-файлов, палитру, fallback и то, что выбор
«2 — кот» действительно сохраняется в config.json.
"""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import start
from teddy import assets
from teddy.ascii import PET_KINDS, Pet
from teddy.doctor import _check_assets
from teddy.render import Engine

CAT_ROOT = assets.PROJECT_ROOT / "assets" / "pets" / "cat"


class CatAssetsTest(unittest.TestCase):
    def test_pet_kind_registered(self) -> None:
        self.assertEqual(PET_KINDS.get("cat"), "кот")
        self.assertIn("кот", Pet(kind="cat", name="Мур", level=0).label())

    def test_all_eighteen_cels_exist_and_validate(self) -> None:
        for stage in assets.STAGES:
            for state in assets.STATES:
                with self.subTest(stage=stage, state=state):
                    path = CAT_ROOT / stage / f"{state}.cel.json"
                    self.assertTrue(path.exists(), f"нет ассета {path}")
                    data = json.loads(path.read_text(encoding="utf-8"))
                    self.assertEqual(assets.validate_cel(data), [])
                    self.assertTrue(assets.frames_for("cat", stage, state))

    def test_palette_keeps_eyes_visible(self) -> None:
        self.assertEqual(
            assets.load_palette("cat")["EYE"]["truecolor"].lower(), "#7a5c3e"
        )
        self.assertEqual(
            assets.load_palette("cat", stage="cryptic")["EYE"]["truecolor"].lower(),
            "#5e5286",
        )

    def test_ascii_fallback_covers_signature_glyphs(self) -> None:
        fallback = assets.load_meta("cat")["fallback"]["map"]
        self.assertEqual(fallback["◉"], "0")
        self.assertEqual(fallback["⌒"], "~")

    def test_cryptic_stage_renders(self) -> None:
        engine = Engine("cat", "cryptic", tier="mono")
        canvas = engine.compose("idle", 0, advance=False)
        self.assertGreater(canvas.w, 0)
        self.assertTrue("\n".join(canvas.plain_lines()).strip())

    def test_doctor_sees_all_cat_assets(self) -> None:
        ok, _name, note = _check_assets({"pet_kind": "cat"})
        self.assertTrue(ok)
        self.assertIn("18/18", note)


class CatOnboardingTest(unittest.TestCase):
    def _choose(self, choice: str):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = {"persona": {"name": "Тедди"}}
            ask = mock.patch.object(start.ui, "ask", return_value=choice)
            info = mock.patch.object(start.ui, "info")
            with ask, info as info_mock, redirect_stdout(io.StringIO()):
                result = start._ensure_pet_identity(root, config)
            saved = json.loads((root / "config.json").read_text(encoding="utf-8"))
        return result, saved, info_mock

    def test_choice_two_saves_cat(self) -> None:
        result, saved, info = self._choose("2")
        self.assertEqual(result["pet_kind"], "cat")
        self.assertEqual(saved["pet_kind"], "cat")
        info.assert_not_called()

    def test_unready_choice_falls_back_to_bear(self) -> None:
        result, saved, info = self._choose("3")
        self.assertEqual(result["pet_kind"], "bear")
        self.assertEqual(saved["pet_kind"], "bear")
        info.assert_called_once()


if __name__ == "__main__":
    unittest.main()
