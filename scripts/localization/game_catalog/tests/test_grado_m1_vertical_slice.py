"""Unit and contract tests for Restoration of Grado M1 vertical slice (#329 / TC-GRADO-M1-001)."""

from __future__ import annotations

import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[4]
M1_SCRIPT = ROOT / "examples/restoration-of-grado/m1/verify_m1_slice.py"


def _load_m1():
    spec = importlib.util.spec_from_file_location("grado_m1_verify", M1_SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GradoM1VerticalSliceTests(unittest.TestCase):
    def test_ch00_and_ch02_maps_landmarks_and_unit_spawns_are_walkable(self) -> None:
        mod = _load_m1()
        report = mod.check_map_walkability(ROOT)
        self.assertEqual(report["ch00"]["width"], 16)
        self.assertEqual(report["ch00"]["height"], 12)
        self.assertEqual(report["ch02"]["width"], 16)
        self.assertEqual(report["ch02"]["height"], 12)
        self.assertTrue(report["ch00_altar_throne"])
        self.assertTrue(report["ch02_dais_throne"])
        self.assertGreaterEqual(report["ch00"]["unit_definitions_checked"], 30)
        self.assertGreaterEqual(report["ch02"]["unit_definitions_checked"], 30)

    def test_map_walkability_negative_control_rejects_wall_spawn(self) -> None:
        mod = _load_m1()
        ch00_src = (ROOT / "examples/restoration-of-grado/src/ch00_events.c").read_text(encoding="utf-8")
        # Also exercise reordered yPosition-before-xPosition with hex literals (4929068802)
        # AND clean-checkout TileConfiguration5.S without any built .bin output (4929068671)!
        bad_src, replaced = re.subn(
            r"\.xPosition\s*=\s*2\s*,\s*\.yPosition\s*=\s*5",
            ".yPosition = 0x0, .xPosition = 0x0",
            ch00_src,
            count=1,
        )
        self.assertEqual(replaced, 1)
        with tempfile.TemporaryDirectory(prefix="grado-m1-badmap-") as tmp:
            tmp_root = Path(tmp)
            (tmp_root / "include").symlink_to(ROOT / "include")
            # Expose ONLY committed TileConfiguration5.S and CH00.bin (no generated TileConfiguration5.bin).
            gmap = tmp_root / "graphics/map"
            gmap.mkdir(parents=True)
            (gmap / "TileConfiguration5.S").symlink_to(ROOT / "graphics/map/TileConfiguration5.S")
            (gmap / "layout").symlink_to(ROOT / "graphics/map/layout")
            (tmp_root / "examples/restoration-of-grado/assets").mkdir(parents=True)
            (tmp_root / "examples/restoration-of-grado/assets/maps").symlink_to(
                ROOT / "examples/restoration-of-grado/assets/maps"
            )
            src_dir = tmp_root / "examples/restoration-of-grado/src"
            src_dir.mkdir(parents=True)
            (src_dir / "ch00_events.c").write_text(bad_src, encoding="utf-8")
            (src_dir / "ch02_events.c").symlink_to(ROOT / "examples/restoration-of-grado/src/ch02_events.c")
            with self.assertRaisesRegex(mod.M1VerificationError, "impassable terrain"):
                mod.check_map_walkability(tmp_root)
            # Positive clean-checkout control with unmodified ch00_events.c and ONLY TileConfiguration5.S:
            (src_dir / "ch00_events.c").write_text(ch00_src, encoding="utf-8")
            clean_rep = mod.check_map_walkability(tmp_root)
            self.assertTrue(clean_rep["ch00_altar_throne"])
            self.assertTrue(clean_rep["ch02_dais_throne"])

    def test_roster_matches_generator_and_binds_original_portraits(self) -> None:
        mod = _load_m1()
        report = mod.check_roster_contract(ROOT)
        self.assertEqual(report["characters"], 256)
        self.assertTrue(report["amelia_ca_lord"])
        self.assertEqual(
            report["original_portraits_verified"],
            {
                "CHARACTER_MANSEL": 108,
                "CHARACTER_GILLIAM": 110,
                "CHARACTER_FORDE": 112,
                "CHARACTER_VIGARDE": 113,
            },
        )

    def test_native_c_suite_proves_ch00_and_ch02_contracts_across_all_branches_and_difficulties(self) -> None:
        mod = _load_m1()
        report = mod.check_native_c_suite()
        self.assertEqual(
            report["contracts"],
            [
                "TEST-CH00-MAIN",
                "TEST-CH00-RETREAT",
                "TEST-CH00-STATE",
                "TEST-CH02-MAIN",
                "TEST-CH02-RETREAT",
                "TEST-CH02-STATE",
            ],
        )
        self.assertEqual(report["difficulties"], 3)
        self.assertEqual(report["choice_branches"], 3)

    def test_trilingual_ch00_turn1_baselines_omit_rom_identity_and_have_distinct_framebuffers(self) -> None:
        fp_dir = ROOT / "examples/restoration-of-grado/m1/fingerprints"
        seen_turn1_fbs: set[str] = set()
        for loc_slug, expected_loc_byte in (("en", "0x00"), ("ja", "0x01"), ("zh-hans", "0x02")):
            fp_path = fp_dir / f"grado-m1-ch00-turn1-{loc_slug}.json"
            self.assertTrue(fp_path.is_file(), f"missing M1 Turn-1 baseline: {fp_path}")
            data = json.loads(fp_path.read_text(encoding="utf-8"))
            self.assertNotIn("rom", data, "behavior baselines must omit ROM identity metadata (#29)")
            cps = {cp["name"]: cp for cp in data["checkpoints"]}
            self.assertEqual(set(cps), {"turn1-amelia-focused", "turn1-after-right", "turn1-after-down"})
            p0 = {p["address"]: p["value"] for p in cps["turn1-amelia-focused"]["probes"]}
            p1 = {p["address"]: p["value"] for p in cps["turn1-after-right"]["probes"]}
            p2 = {p["address"]: p["value"] for p in cps["turn1-after-down"]["probes"]}
            self.assertEqual(p0["gExpansionLanguageMenuProbe+0x07"], expected_loc_byte)
            self.assertEqual(p0["gBmMapSize+0x00"], "0x0010")
            self.assertEqual(p0["gBmMapSize+0x02"], "0x000c")
            self.assertEqual(p0["gPlaySt+0x10"], "0x0001")
            self.assertEqual(p0["gBmSt+0x14"], "0x00050002")
            self.assertEqual(p1["gBmSt+0x14"], "0x00050003")
            self.assertEqual(p2["gBmSt+0x14"], "0x00060003")
            seen_turn1_fbs.add(cps["turn1-amelia-focused"]["framebuffer_hash"])
        self.assertEqual(len(seen_turn1_fbs), 3, "en/ja/zh-Hans Turn-1 framebuffers must be distinct")

    def test_m1_providers_remain_isolated_behind_project_mk(self) -> None:
        proj_mk = (ROOT / "examples/restoration-of-grado/project.mk").read_text(encoding="utf-8")
        for expected in (
            "src/chapterdata.c=examples/restoration-of-grado/providers/chapterdata.c",
            "src/bmdifficulty.c=examples/restoration-of-grado/providers/bmdifficulty.c",
            "src/bmmenu.c=examples/restoration-of-grado/providers/bmmenu.c",
            "src/prep_sallycursor.c=examples/restoration-of-grado/providers/prep_sallycursor.c",
            "src/data_event_trigger.c=examples/restoration-of-grado/providers/data_event_trigger.c",
            "src/data_battlequotes.c=examples/restoration-of-grado/providers/data_battlequotes.c",
            "examples/restoration-of-grado/src/ch00_events.c",
            "examples/restoration-of-grado/src/ch02_events.c",
        ):
            self.assertIn(expected, proj_mk)
        # Negative control: default framework Makefile/modern.mk must not hard-code Grado M1 files.
        modern_mk = (ROOT / "modern.mk").read_text(encoding="utf-8")
        self.assertNotIn("ch00_events.c", modern_mk)
        self.assertNotIn("ch02_events.c", modern_mk)


if __name__ == "__main__":
    unittest.main()
