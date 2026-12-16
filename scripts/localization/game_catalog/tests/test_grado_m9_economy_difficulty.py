"""Regression & qualification tests for Restoration of Grado M9 (#337 / TC-GRADO-M9-001)."""

from __future__ import annotations

import importlib.util
import pathlib
import subprocess
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _eval_project_make_var(var_name: str, project: str, profile: str = "") -> list[str]:
    cmd = [
        "make", "--no-print-directory", "-s", "NODEP=1",
        f"FE8_PROJECT={project}",
        "--eval", f"print-grado-m9-var:; @echo $({var_name})",
        "print-grado-m9-var",
    ]
    if profile:
        cmd.append(f"FE8_PROJECT_PROFILE={profile}")
    cp = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=True)
    return cp.stdout.strip().split()


class GradoM9EconomyDifficultyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.verifier = _load_module(
            "grado_verify_m9_slice",
            "examples/restoration-of-grado/m9/verify_m9_slice.py",
        )

    def test_m9_static_anchors_shops_promotions_and_tradeoffs(self) -> None:
        res = self.verifier.check_m9_economy_and_anchors(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["chapters_audited"], 22)
        self.assertEqual(res["easy_malus_range"], [2, 2])
        self.assertEqual(res["hard_bonus_range"], [2, 3])
        self.assertEqual(res["shops_audited"], 7)
        self.assertGreaterEqual(res["shop_items_total"], 50)
        self.assertEqual(len(res["promotion_item_types_present"]), 7)
        self.assertEqual(res["playable_roster_joined"], 26)
        self.assertEqual(res["tradeoff_families_audited"], 9)
        self.assertEqual(res["deploy_slots"]["CH-18"], 12)
        self.assertEqual(res["deploy_slots"]["CH-FINAL"], 12)
        self.assertIn("subjective", res["subjective_playtest_boundary"].lower())

    def test_m9_native_c_economy_difficulty_nogrind_shops_and_promotions(self) -> None:
        res = self.verifier.check_native(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["anchors_verified"], 8)
        self.assertGreaterEqual(res["min_anchor_hit_pct"], 75)
        self.assertGreater(res["min_anchor_dmg"], 0)
        self.assertGreaterEqual(res["boss_dream_non_legendary_min_hit"], 75)
        self.assertGreater(res["boss_dream_non_legendary_min_dmg"], 0)
        self.assertEqual(res["difficulty_chapter_runs"], 66)
        self.assertEqual(res["reinforcement_spawners_verified"], 11)
        self.assertEqual(res["story_map_chapters_verified"], 22)
        self.assertEqual(res["linear_transitions_verified"], 22)
        self.assertGreaterEqual(res["no_grind_exp_budget"], 9000)
        self.assertEqual(res["neutral_ch18_gold"], 40800)
        self.assertEqual(res["neutral_final_gold"], 42300)
        self.assertEqual(res["mandatory_only_final_gold"], 39800)
        self.assertGreater(res["high_choice_final_gold"], res["neutral_final_gold"])
        self.assertGreater(res["neutral_final_gold"], res["low_choice_final_gold"])
        self.assertEqual(res["tradeoff_choices_verified"], 9)
        self.assertEqual(res["shops_verified"], 7)
        self.assertGreaterEqual(res["shop_items_verified"], 50)
        self.assertEqual(res["promotable_roster_verified"], 20)
        self.assertGreaterEqual(res["promotion_neg_controls_verified"], 46)
        self.assertEqual(res["free_promotion_items"], 9)
        for tid in (
            "TEST-DIFFICULTY-ANCHORS",
            "TEST-DIFF-CLEARABLE",
            "TEST-DIFF-NOGRIND",
            "TEST-ECONOMY",
            "TEST-SHOP",
            "TEST-PROMOTION",
        ):
            self.assertIn(tid, res["tests"])

    def test_m9_evaluated_make_profile_isolation(self) -> None:
        grado_ch00 = "examples/restoration-of-grado/src/ch00_events.c"
        grado_wm = "src/worldmap_path.c=examples/restoration-of-grado/providers/worldmap_path.c"
        grado_bm = "src/bmmenu.c=examples/restoration-of-grado/providers/bmmenu.c"

        self.assertNotIn(grado_ch00, _eval_project_make_var("FE8_PROJECT_C_SOURCES", "default"))
        self.assertNotIn(grado_ch00, _eval_project_make_var("FE8_PROJECT_C_SOURCES", "restoration-of-grado", "reference"))
        self.assertIn(grado_ch00, _eval_project_make_var("FE8_PROJECT_C_SOURCES", "restoration-of-grado", "primary"))

        for prof_args in (("default",), ("restoration-of-grado", "reference")):
            repls = set(_eval_project_make_var("FE8_PROJECT_CODE_REPLACEMENTS", *prof_args))
            self.assertNotIn(grado_wm, repls)
            self.assertNotIn(grado_bm, repls)
        primary_repls = set(_eval_project_make_var("FE8_PROJECT_CODE_REPLACEMENTS", "restoration-of-grado", "primary"))
        self.assertIn(grado_wm, primary_repls)
        self.assertIn(grado_bm, primary_repls)

    def test_m9_negative_controls_missing_rom_fails_closed(self) -> None:
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m9-missing-rom-", dir=build_dir) as tmp:
            fake = pathlib.Path(tmp)
            with self.assertRaisesRegex(self.verifier.M9VerificationError, "missing built primary ROM or ELF"):
                self.verifier.check_m9_emulator(fake / "nope.gba", fake / "nope.elf", repo_root=REPO_ROOT)

    def test_m9_target_rom_emulator_difficulty_shops_nogrind_and_promotions(self) -> None:
        rom_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ROM
        elf_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ELF
        if not rom_path.is_file() or not elf_path.is_file():
            self.skipTest(f"primary release ROM not built at {rom_path}")
        res = self.verifier.check_m9_emulator(rom_path, elf_path, repo_root=REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        for ch_name in ("CH-00", "CH-13"):
            sc = res["difficulty_scaling"][ch_name]
            self.assertLess(sc["Easy"]["stat_sum"], sc["Normal"]["stat_sum"])
            self.assertLess(sc["Normal"]["stat_sum"], sc["Hard"]["stat_sum"])
        self.assertIsNone(res["shop_gating"]["ch02_armory_closed"]["armory_availability"])
        self.assertEqual(res["shop_gating"]["ch02_armory_open_central"]["armory_availability"], 1)
        self.assertIsNone(res["shop_gating"]["ch09_vendor_unlock"]["pre_visit_vendor"])
        self.assertEqual(res["shop_gating"]["ch09_vendor_unlock"]["post_visit_gold"], 2500)
        self.assertEqual(res["shop_gating"]["ch09_vendor_unlock"]["post_visit_vendor"], 1)
        self.assertEqual(res["shop_gating"]["ch15_vendor_med_full_open"]["vendor_availability"], 1)
        self.assertIsNone(res["shop_gating"]["ch15_vendor_med_refuse_closed"]["vendor_availability"])
        self.assertEqual(res["nogrind_story_and_gold"]["chapter_after"], 9)
        self.assertEqual(res["nogrind_story_and_gold"]["clear_delta"], 2000)
        self.assertTrue(res["promotion_usability"]["amelia_lv10_recruit_master_seal"]["promo_proc_active"])
        self.assertTrue(res["promotion_usability"]["amelia_lv10_cav_f_knight_crest"]["promo_proc_active"])
        self.assertTrue(res["promotion_usability"]["amelia_lv9_recruit_neg_control"]["rejected"])
        self.assertTrue(res["promotion_usability"]["tethys_lv20_dancer_neg_control"]["rejected"])


if __name__ == "__main__":
    unittest.main()
