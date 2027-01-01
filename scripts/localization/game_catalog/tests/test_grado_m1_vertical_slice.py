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
            # Expose ONLY committed TileConfiguration5.S (vanilla + grado) and CH00.mar/json (no generated .bin outputs).
            gmap = tmp_root / "graphics/map"
            gmap.mkdir(parents=True)
            (gmap / "TileConfiguration5.S").symlink_to(ROOT / "graphics/map/TileConfiguration5.S")
            (gmap / "grado").symlink_to(ROOT / "graphics/map/grado")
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
        self.assertTrue(report["inherited_supports_cleared"])
        self.assertEqual(
            report["original_portraits_verified"],
            {
                "CHARACTER_MANSEL": 108,
                "CHARACTER_GILLIAM": 110,
                "CHARACTER_FORDE": 112,
                "CHARACTER_VIGARDE": 113,
            },
        )
        remapped = report["remapped_descriptions_verified"]
        self.assertEqual(
            set(remapped.keys()),
            {
                "CHARACTER_GILLIAM",
                "CHARACTER_FORDE",
                "CHARACTER_ROSS",
                "CHARACTER_VIGARDE",
                "CHARACTER_MANSEL",
                "CHARACTER_ONEILL",
                "CHARACTER_BREGUET",
                "CHARACTER_CITIZEN",
                "CHARACTER_BANDIT_CH5",
                "CHARACTER_0x67",
            },
        )
        self.assertTrue(all(mid >= 3414 for mid in remapped.values()))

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

    def test_ch02_legitimacy_choice_baselines_cover_skip_held_a_cancel_and_all_three_branches(self) -> None:
        fp_dir = ROOT / "examples/restoration-of-grado/m1/fingerprints"
        scen_dir = ROOT / "examples/restoration-of-grado/m1/scenarios"
        for branch_name, exp_onehot, exp_shop, exp_green, exp_red in (
            ("central", 1, 1, 5, 4),
            ("council", 2, 0, 3, 6),
            ("local", 4, 0, 3, 6),
        ):
            sp = scen_dir / f"grado-m1-ch02-choice-{branch_name}.json"
            fp = fp_dir / f"grado-m1-ch02-choice-{branch_name}.json"
            self.assertTrue(sp.is_file(), f"missing CH-02 scenario: {sp}")
            self.assertTrue(fp.is_file(), f"missing CH-02 baseline: {fp}")
            data = json.loads(fp.read_text(encoding="utf-8"))
            self.assertNotIn("rom", data, "behavior baselines must omit ROM identity metadata (#29)")
            by_cp = {
                cp["name"]: {p["address"]: int(p["value"], 0) for p in cp["probes"]}
                for cp in data["checkpoints"]
            }
            self.assertEqual(
                set(by_cp),
                {
                    "ch02_turn1_prep_cursor",
                    "ch02_held_a_no_commit",
                    "ch02_pending_before_cancel",
                    "ch02_after_cancel_back",
                    f"ch02_confirmed_{branch_name}",
                },
            )
            # Prep screen InitPrepScreenCursorPosition focused Amelia at (5,10) on CH-02 Turn 1!
            self.assertEqual(by_cp["ch02_turn1_prep_cursor"]["gPlaySt+0x0E"], 2)
            self.assertEqual(by_cp["ch02_turn1_prep_cursor"]["gBmSt+0x14"], 5)
            self.assertEqual(by_cp["ch02_turn1_prep_cursor"]["gBmSt+0x16"], 10)
            # START-skip + held-A never auto-selects or commits.
            self.assertEqual(by_cp["ch02_held_a_no_commit"]["sGradoCh02PendingLegitimacy+0x00"], 0)
            self.assertEqual((by_cp["ch02_held_a_no_commit"]["0x03005254"] >> 6) & 7, 0)
            # Cancel / No clears pending back to 0 without committing.
            self.assertEqual(by_cp["ch02_pending_before_cancel"]["sGradoCh02PendingLegitimacy+0x00"], 1)
            self.assertEqual(by_cp["ch02_after_cancel_back"]["sGradoCh02PendingLegitimacy+0x00"], 0)
            self.assertEqual((by_cp["ch02_after_cancel_back"]["0x03005254"] >> 6) & 7, 0)
            # Confirmed branch commits exact legitimacy one-hot + immediate shop/faction/AI effects!
            cp_ok = by_cp[f"ch02_confirmed_{branch_name}"]
            self.assertEqual((cp_ok["0x03005254"] >> 6) & 7, exp_onehot)
            self.assertEqual((cp_ok["0x03005252"] >> 3) & 1, exp_shop)
            self.assertEqual((cp_ok["0x03005268"] >> 7) & 1, 1)
            g_cnt = sum(1 for i in range(6) if cp_ok[f"gUnitArrayGreen+0x{i * 0x48 + 0x08:02X}"] != 0)
            r_cnt = sum(1 for i in range(10) if cp_ok[f"gUnitArrayRed+0x{i * 0x48 + 0x08:02X}"] != 0)
            self.assertEqual(g_cnt, exp_green)
            self.assertEqual(r_cnt, exp_red)
            if branch_name == "council":
                self.assertEqual(cp_ok["gUnitArrayRed+0x42"], 3)
                self.assertEqual(cp_ok["gUnitArrayRed+0x8A"], 3)
            elif branch_name == "local":
                self.assertEqual(cp_ok["gUnitArrayRed+0x42"], 0)
                self.assertEqual(cp_ok["gUnitArrayRed+0x8A"], 0)

    def test_m1_end_to_end_progression_title_prep_reload_retire_suspend_and_seize_baselines(self) -> None:
        fp_dir = ROOT / "examples/restoration-of-grado/m1/fingerprints"
        scen_dir = ROOT / "examples/restoration-of-grado/m1/scenarios"
        required = (
            "grado-m1-ch00-clear-to-ch02-prep",
            "grado-m1-ch02-prep-reload-idempotent",
            "grado-m1-ch02-retire-suspend",
            "grado-m1-ch02-retire-resume",
            "grado-m1-ch02-seize-ending-suspend",
            "grado-m1-ch02-seize-ending-resume",
        )
        loaded: dict[str, dict[str, dict[str, int]]] = {}
        for name in required:
            self.assertTrue((scen_dir / f"{name}.json").is_file(), f"missing scenario: {name}")
            fp = fp_dir / f"{name}.json"
            self.assertTrue(fp.is_file(), f"missing baseline: {name}")
            data = json.loads(fp.read_text(encoding="utf-8"))
            self.assertNotIn("rom", data, "behavior baselines must omit ROM identity metadata (#29)")
            loaded[name] = {
                cp["name"]: {p["address"].lower(): int(p["value"], 0) for p in cp["probes"]}
                for cp in data["checkpoints"]
            }

        # 1. CH-00 -> CH-01 (title VRAM + Reva) -> CH-02 Intro Grado title VRAM + CH-02 Prep (2000G + Reva + Omen)
        ch01_intro = loaded["grado-m1-ch00-clear-to-ch02-prep"]["ch01_intro_grado_title"]
        ch01_reva = loaded["grado-m1-ch00-clear-to-ch02-prep"]["ch01_reva_recruited"]
        intro = loaded["grado-m1-ch00-clear-to-ch02-prep"]["ch02_intro_grado_title"]
        prep_ent = loaded["grado-m1-ch00-clear-to-ch02-prep"]["ch02_prep_entered"]
        self.assertEqual(ch01_intro["gplayst+0x0e"], 1)
        self.assertEqual(ch01_intro["gbmmapsize"], (12 << 16) | 17)
        self.assertEqual(ch01_intro["0x06005000"], 0)
        self.assertNotEqual(ch01_intro["0x06005110"], 0)
        self.assertEqual(ch01_reva["gplayst+0x08"], 500)
        self.assertEqual(ch01_reva["gunitarrayblue+0xe0"], 2)
        self.assertEqual(intro["gplayst+0x0e"], 2)
        self.assertEqual(intro["0x0300525c"] & 0x30, 0x30)
        self.assertEqual(intro["0x0300525f"] & 0x04, 0x04)
        self.assertEqual(intro["0x06005000"], 0)
        self.assertNotEqual(intro["0x060050d0"], 0)
        self.assertEqual(prep_ent["gplayst+0x08"], 2000)
        self.assertEqual(prep_ent["gplayst+0x14"] & 0x10, 0x10)
        self.assertEqual(prep_ent["0x0300525c"] & 0x30, 0x30)
        self.assertEqual(prep_ent["0x0300525f"] & 0x04, 0x04)
        self.assertGreaterEqual(prep_ent["gunitarrayblue+0x08"], 1)
        self.assertGreaterEqual(prep_ent["gunitarrayblue+0x50"], 8)
        self.assertGreaterEqual(prep_ent["gunitarrayblue+0x98"], 1)
        self.assertEqual(prep_ent["gunitarrayblue+0xe0"], 2)

        # 2. Cold-boot Prep reload keeps 2000G (no double grant!) & preserves CH00/CH01 clear flags + title VRAM
        sm_vram = loaded["grado-m1-ch02-prep-reload-idempotent"]["savemenu_grado_title_vram"]
        pr_ok = loaded["grado-m1-ch02-prep-reload-idempotent"]["after_prep_reload_no_double_gold"]
        self.assertEqual(sm_vram["0x06016800"], 0)
        self.assertEqual(sm_vram["0x060168d0"], intro["0x060050d0"])
        self.assertEqual(pr_ok["gplayst+0x08"], 2000)
        self.assertEqual(pr_ok["0x0300525c"] & 0x30, 0x30)
        self.assertEqual(pr_ok["0x0300525f"] & 0x04, 0x04)
        self.assertEqual(pr_ok["0x03005270"] & 0x2000, 0x2000)

        # Regression (4933158357): no M1 behavior baseline may pin absolute GBA ROM pointers (0x08000000..0x09FFFFFF).
        for fp in sorted(fp_dir.glob("*.json")):
            fp_data = json.loads(fp.read_text(encoding="utf-8"))
            for cp in fp_data.get("checkpoints", []):
                for pr in cp.get("probes", []):
                    val = int(pr["value"], 0)
                    self.assertFalse(
                        0x08000000 <= val < 0x0A000000,
                        f"{fp.name} checkpoint {cp['name']} probe {pr['address']} pins ROM pointer {pr['value']}",
                    )

        # 3. Live Natasha retirement + choice persists across Target Suspend -> Cold-boot Resume
        rr = loaded["grado-m1-ch02-retire-resume"]["resumed_after_retire_and_choice"]
        self.assertEqual(rr["gplayst+0x0e"], 2)
        self.assertEqual(rr["gplayst+0x10"], 4)
        self.assertEqual((rr["0x03005254"] >> 6) & 3, 1)
        self.assertEqual((rr["0x03005259"] >> 7) & 1, 1)
        self.assertEqual(rr["gunitarrayblue+0x9c"] & 0x4, 0x4)

        # 4. Target Suspend -> Resume -> Drus defeat -> Seize (14,1) -> EventScr_GradoCh02_Ending -> CH-03
        sz = loaded["grado-m1-ch02-seize-ending-resume"]
        self.assertEqual((sz["t8_duessel_on_dais_before_seize"]["gunitarrayred+0x178"] >> 24) & 0xFF, 0)
        sz_ch03_title = sz["ch03_intro_grado_title"]
        self.assertEqual(sz_ch03_title["gplayst+0x0e"], 3)
        self.assertEqual(sz_ch03_title["0x0300525c"] & 0x70, 0x70)
        self.assertEqual(sz_ch03_title["0x06005000"], 0)
        for addr in ("0x06005110", "0x06005130", "0x0600519c"):
            nibs = [(sz_ch03_title[addr] >> (px * 4)) & 0xF for px in range(8)]
            self.assertTrue(all(n in (0, 1, 3, 6) for n in nibs), f"{addr}=0x{sz_ch03_title[addr]:08X}")
            self.assertTrue(any(n in (1, 3, 6) for n in nibs), f"{addr}=0x{sz_ch03_title[addr]:08X}")
        self.assertEqual(sz["ch02_ending_cleared_to_ch03"]["gplayst+0x0e"], 3)
        self.assertEqual(sz["ch02_ending_cleared_to_ch03"]["0x0300525c"] & 0x50, 0x50)

    def test_prep_sallycursor_proc_binds_overridden_cursor_initializer(self) -> None:
        import shutil
        import subprocess

        arm_gcc = shutil.which("arm-none-eabi-gcc")
        arm_readelf = shutil.which("arm-none-eabi-readelf")
        if not arm_gcc or not arm_readelf:
            self.skipTest("arm-none-eabi-gcc / readelf unavailable on host-only runner")
        with tempfile.TemporaryDirectory(prefix="grado-m1-sally-") as tmp:
            obj = Path(tmp) / "prep_sallycursor.o"
            subprocess.check_call(
                [
                    arm_gcc,
                    "-mcpu=arm7tdmi",
                    "-mthumb",
                    "-mthumb-interwork",
                    "-std=gnu11",
                    "-fgnu89-inline",
                    "-ffreestanding",
                    "-DMODERN=1",
                    "-DNONMATCHING=1",
                    "-DBUGFIX=1",
                    "-I",
                    str(ROOT / "include"),
                    "-I",
                    str(ROOT),
                    "-c",
                    str(ROOT / "examples/restoration-of-grado/providers/prep_sallycursor.c"),
                    "-o",
                    str(obj),
                ]
            )
            relocs = subprocess.check_output([arm_readelf, "-rW", str(obj)], text=True)
            self.assertRegex(relocs, r"R_ARM_ABS32\s+[0-9a-fA-F]+\s+InitPrepScreenCursorPosition\b")
            self.assertNotRegex(relocs, r"R_ARM_ABS32\s+[0-9a-fA-F]+\s+GradoNative_InitPrepScreenCursorPosition\b")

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

    def test_retired_duessel_ch02_drus_defeat_positive_and_negative_controls(self) -> None:
        """PR #541 Review 6400325988 (4969258790): retired-Duessel CH-02 base-Strength party
        defeats throne Drus with Odo's/Armory's Heavy Spear, and fails closed without it."""
        mod = _load_m1()
        rep = mod.check_retired_duessel_drus_defeat(ROOT)
        self.assertEqual(rep["drus_hp"], 34)
        self.assertEqual(rep["drus_effective_def"], 17)
        self.assertEqual(rep["drus_throne_heal"], 3)
        self.assertIn("ITEM_LANCE_HEAVYSPEAR", rep["odo_items"])
        self.assertTrue(rep["armory_has_heavy_spear"])
        opts = rep["retired_duessel_defeat_options"]
        self.assertIn("Odo", opts)
        self.assertIn("Perrin", opts)
        self.assertEqual(opts["Odo"]["item"], "ITEM_LANCE_HEAVYSPEAR")
        self.assertEqual(opts["Odo"]["damage_per_hit"], 19)
        self.assertEqual(opts["Odo"]["hits_to_defeat"], 2)
        self.assertEqual(opts["Perrin"]["item"], "ITEM_LANCE_HEAVYSPEAR")
        self.assertEqual(opts["Perrin"]["damage_per_hit"], 18)
        self.assertEqual(opts["Perrin"]["hits_to_defeat"], 2)

        # Negative control: stripping Heavy Spear leaves only Iron/Steel weapons, which cannot
        # overcome Drus's 17 effective defense + 3 HP/turn throne healing at base Strength.
        with self.assertRaisesRegex(
            mod.M1VerificationError,
            "retired-Duessel CH-02 party at base Strength has no guaranteed way to overcome Drus",
        ):
            mod.check_retired_duessel_drus_defeat(
                ROOT,
                available_items_override=[
                    "ITEM_SWORD_IRON",
                    "ITEM_LANCE_IRON",
                    "ITEM_AXE_IRON",
                    "ITEM_BOW_IRON",
                    "ITEM_SWORD_STEEL",
                    "ITEM_LANCE_STEEL",
                    "ITEM_AXE_STEEL",
                ],
            )


if __name__ == "__main__":
    unittest.main()
