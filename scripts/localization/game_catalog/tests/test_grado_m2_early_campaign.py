"""Unit and contract tests for Restoration of Grado M2 early campaign (#330 / TC-GRADO-M2-001)."""

from __future__ import annotations

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
VERIFY_M2_PATH = ROOT / "examples/restoration-of-grado/m2/verify_m2_slice.py"


def _load_verify_m2():
    spec = importlib.util.spec_from_file_location("grado_m2_verify", VERIFY_M2_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GradoM2EarlyCampaignTests(unittest.TestCase):
    """Verify M2 maps, 6 authored portraits, roster/desc bindings, and native C suite."""

    def test_m2_maps_dimensions_landmarks_and_clean_artifacts(self) -> None:
        mod = _load_verify_m2()
        report = mod.check_maps(ROOT)
        self.assertEqual(report["ch01"]["width"], 17)
        self.assertEqual(report["ch01"]["height"], 12)
        self.assertEqual(report["ch03"]["width"], 17)
        self.assertEqual(report["ch03"]["height"], 13)
        self.assertEqual(report["ch04"]["width"], 18)
        self.assertEqual(report["ch04"]["height"], 13)
        self.assertEqual(report["stray_bins"], [])

    def test_m2_six_authored_portraits_and_trns_negative_control(self) -> None:
        mod = _load_verify_m2()
        report = mod.check_portraits(ROOT)
        self.assertEqual(
            report["m2_portraits_verified"],
            {
                "reva": 9,
                "rein": 15,
                "garr": 50,
                "hagen": 51,
                "kahn": 52,
                "baldric": 56,
            },
        )
        self.assertGreaterEqual(report["manifest_asset_count"], 19)

        # Negative control: stripping tRNS chunk from a portrait PNG must fail closed.
        with tempfile.TemporaryDirectory(prefix="grado-m2-neg-png-") as td_str:
            td = Path(td_str)
            shutil.copytree(ROOT / "graphics/portraits/grado", td / "graphics/portraits/grado")
            (td / "examples/restoration-of-grado/assets").mkdir(parents=True, exist_ok=True)
            shutil.copy2(
                ROOT / "examples/restoration-of-grado/assets/manifest.json",
                td / "examples/restoration-of-grado/assets/manifest.json",
            )
            reva_png = td / "graphics/portraits/grado/reva/reva.png"
            raw = reva_png.read_bytes()
            # Rewrite tRNS chunk type to tEXt so index-0 transparency is absent.
            bad = raw.replace(b"tRNS", b"tEXt", 1)
            self.assertNotEqual(bad, raw)
            reva_png.write_bytes(bad)
            with self.assertRaisesRegex(mod.M2VerificationError, "tRNS"):
                mod.check_portraits(td)

    def test_m2_roster_portraits_thief_attributes_and_authored_descriptions(self) -> None:
        mod = _load_verify_m2()
        report = mod.check_roster(ROOT)
        self.assertEqual(report["character_count"], 256)
        self.assertEqual(report["rein_attributes"], ["CA_STEAL", "CA_THIEF"])
        self.assertEqual(report["m2_desc_ids_verified"], 9)

    def test_m2_native_c_suite_covers_all_five_contracts(self) -> None:
        mod = _load_verify_m2()
        report = mod.check_native(ROOT)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(
            report["tests"],
            [
                "TEST-CH01-MAIN",
                "TEST-CH03-MAIN",
                "TEST-CH04-MAIN",
                "TEST-RETREAT-ALL",
                "TEST-SOFTLOCK",
            ],
        )

    def test_m2_providers_remain_isolated_behind_project_mk(self) -> None:
        proj_mk = (ROOT / "examples/restoration-of-grado/project.mk").read_text(encoding="utf-8")
        for src_name in ("ch01_events.c", "ch03_events.c", "ch04_events.c"):
            self.assertIn(src_name, proj_mk)
        modern_mk = (ROOT / "modern.mk").read_text(encoding="utf-8")
        for src_name in ("ch01_events.c", "ch03_events.c", "ch04_events.c"):
            self.assertNotIn(src_name, modern_mk)


if __name__ == "__main__":
    unittest.main()
