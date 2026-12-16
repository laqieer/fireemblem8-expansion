"""Integrated Alpha qualification tests for Restoration of Grado M10 (#338 / TC-GRADO-M10-001)."""

from __future__ import annotations

import importlib.util
import pathlib
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GradoM10PlayableAlphaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.verifier = _load_module(
            "grado_verify_m10_slice",
            "examples/restoration-of-grado/m10/verify_m10_slice.py",
        )

    def test_m10_integrated_assets_portraits_supports_endings_and_trilingual_catalog(self) -> None:
        res = self.verifier.check_m10_integrated_assets_and_catalog(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["release_qualification_status"], "alpha-only-not-distributable")
        self.assertEqual(res["chapter_maps_verified"], 22)
        self.assertGreaterEqual(res["deploy_slots_verified"], 180)
        self.assertGreaterEqual(res["authored_portraits_verified"], 27)
        self.assertGreaterEqual(res["narrative_segments_verified"], 1003)
        self.assertEqual(res["locales_verified"], ["en", "ja", "zh-Hans"])
        self.assertEqual(res["untranslated_leakage_count"], 0)
        self.assertEqual(res["missing_cjk_glyphs"], 0)
        self.assertEqual(res["support_owners"], 26)
        self.assertEqual(res["support_chains_reciprocal"], 44)
        self.assertEqual(res["support_conversations"], 132)
        self.assertEqual(len(res["reserved_support_ids_absent"]), 7)
        self.assertEqual(res["ending_scenes_total"], 74)
        self.assertGreaterEqual(res["render_probe"]["probed_records"], 3009)
        self.assertLessEqual(res["render_probe"]["max_measured_px"], 240)

    def test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions(self) -> None:
        res = self.verifier.check_m10_native(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["release_qualification_status"], "alpha-only-not-distributable")
        self.assertEqual(res["open_alpha_blockers"], 0)
        self.assertGreaterEqual(len(res["integration_defects_resolved"]), 3)
        self.assertIn("M11_Beta_QA_and_LQA (#339)", res["remaining_for_beta_rc_publish"])
        self.assertIn("M12_Release_Candidate (#340)", res["remaining_for_beta_rc_publish"])
        self.assertIn("M13_Release_and_Packaging (#341)", res["remaining_for_beta_rc_publish"])

        pa = res["path_a_full_22_chapters"]
        self.assertEqual(pa["chapters_cleared"], 22)
        self.assertEqual(pa["optional_chapters_cleared"], ["CH-05X", "CH-18X"])
        self.assertEqual(pa["playable_roster_recruited"], 26)
        self.assertEqual(pa["ch18_gold"], 40800)
        self.assertEqual(pa["final_gold"], 42300)
        self.assertEqual(pa["shops_verified"], 7)
        self.assertEqual(pa["scripted_chests_verified"], 19)
        self.assertEqual(pa["paired_ending_cards"], 2)
        self.assertEqual(pa["solo_ending_cards"], 22)

        pb = res["path_b_20_chapters_retreat_matrix"]
        self.assertEqual(pb["chapters_cleared"], 20)
        self.assertEqual(pb["optional_chapters_skipped"], ["CH-05X", "CH-18X"])
        self.assertEqual(pb["final_gold"], 39800)
        self.assertEqual(pb["core_axes_retired"], 4)
        self.assertTrue(pb["falk_cleanly_skipped_without_cormag"])
        self.assertTrue(pb["ch15_natasha_knoll_absent_verified"])
        self.assertEqual(pb["retreat_overlays_emitted"], 4)
        self.assertTrue(pb["paired_card_disqualified_on_death"])
        self.assertEqual(pb["ordinary_permadeath_epitaphs_verified"], 3)
        self.assertTrue(pb["amelia_gameover_neg_control"])

        pc = res["path_c_four_directions"]
        self.assertEqual(pc["directions_verified"], 4)
        self.assertTrue(pc["no_fifth_ending_verified"])
        self.assertEqual(res["support_chains_verified"], 44)
        self.assertEqual(res["support_conversations_verified"], 132)
        self.assertEqual(res["ending_scenes_total"], 74)

        chapters = res["chapters"]
        self.assertEqual(len(chapters), 22)
        for idx, row in enumerate(chapters):
            self.assertEqual(row["chapter_index"], idx)
            self.assertTrue(row["main"])
            self.assertTrue(row["retreat"])
            self.assertTrue(row["state"])
            self.assertTrue(row["save_load_valid"])
            self.assertEqual(row["title_wm_id"], idx)
            self.assertTrue(row["map_changes_valid"])
            self.assertTrue(row["internal_name"].startswith("GRADO_CH"))

        for tid in ("TEST-CH00-MAIN", "TEST-CHFINAL-MAIN", "TEST-SUPPORT-ALL", "TEST-END-ALL", "TEST-ECONOMY"):
            self.assertIn(tid, res["tests"])

    def test_m10_negative_controls_missing_artifacts_fail_closed(self) -> None:
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m10-neg-", dir=build_dir) as tmp:
            fake = pathlib.Path(tmp)
            with self.assertRaisesRegex(self.verifier.M10VerificationError, "missing built primary ROM or ELF"):
                self.verifier.check_m10_emulator(fake / "nope.gba", fake / "nope.elf", repo_root=REPO_ROOT)
            with self.assertRaisesRegex(self.verifier.M10VerificationError, "missing built ROM or ELF"):
                self.verifier.check_m10_profiles_and_budgets(
                    REPO_ROOT,
                    primary_rom=fake / "missing.gba",
                    primary_elf=fake / "missing.elf",
                )

    def test_m10_profiles_and_built_rom_elf_budgets(self) -> None:
        p_rom = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ROM
        p_elf = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ELF
        r_rom = REPO_ROOT / self.verifier.DEFAULT_REFERENCE_ROM
        r_elf = REPO_ROOT / self.verifier.DEFAULT_REFERENCE_ELF
        if not (p_rom.is_file() and p_elf.is_file() and r_rom.is_file() and r_elf.is_file()):
            self.skipTest("primary and/or reference release ROM/ELF not built")

        res = self.verifier.check_m10_profiles_and_budgets(
            REPO_ROOT,
            primary_rom=p_rom,
            primary_elf=p_elf,
            reference_rom=r_rom,
            reference_elf=r_elf,
        )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["release_qualification_status"], "alpha-only-not-distributable")
        for prof in ("primary", "en-backup", "ja-backup", "zh-Hans-backup"):
            self.assertEqual(res["profiles_evaluated"][prof]["rom_size"], "32M")
            self.assertEqual(res["profiles_evaluated"][prof]["save_compat_epoch"], 256)
            self.assertEqual(res["profiles_evaluated"][prof]["chapter_event_sources"], 22)
        for iso in ("reference", "default"):
            self.assertTrue(res["profiles_evaluated"][iso]["gameplay_isolated"])
            self.assertEqual(res["profiles_evaluated"][iso]["chapter_event_sources"], 0)

        pb = res["primary_budget"]
        self.assertEqual(pb["rom_bytes"], 32 * 1024 * 1024)
        self.assertEqual(pb["save_compat_epoch"], 256)
        self.assertGreaterEqual(pb["msg_count"], 4417)
        self.assertGreater(pb["floating_rom_headroom_bytes"], 128 * 1024)
        self.assertGreater(pb["upper_bank_headroom_bytes"], 6 * 1024 * 1024)
        self.assertGreater(pb["ewram_headroom_bytes"], 0)
        self.assertGreaterEqual(pb["iwram_stack_headroom_bytes"], 4096)

        rb = res["reference_budget"]
        self.assertEqual(rb["rom_bytes"], 16 * 1024 * 1024)
        self.assertEqual(rb["save_compat_epoch"], 256)
        self.assertEqual(rb["upper_bank_used_bytes"], 0)

    def test_m10_target_rom_live_emulator_alpha_qualification(self) -> None:
        rom_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ROM
        elf_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ELF
        if not rom_path.is_file() or not elf_path.is_file():
            self.skipTest(f"primary release ROM not built at {rom_path}")

        res = self.verifier.check_m10_emulator(rom_path, elf_path, repo_root=REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["release_qualification_status"], "alpha-only-not-distributable")

        # Stage 1: TEST-CH00-MAIN trilingual New Game
        for loc in ("en", "ja", "zh-Hans"):
            s1 = res["stage1_ch00_new_game_trilingual"][loc]
            self.assertEqual(s1["chapter_index"], 0)
            self.assertEqual(s1["starting_gold"], 0)
            self.assertEqual(s1["active_blue_squad_loaded"], 3)

        # Stage 2: Mid-campaign MNC2, shop, chest MapChange, and CH-16 localized title fix
        s2 = res["stage2_mid_campaign_checkpoints"]
        self.assertEqual(s2["ch05_to_ch05x_mnc2"]["chapter_after"], 6)
        self.assertEqual(s2["ch05_to_ch05x_mnc2"]["gold_persisted"], 9500)
        self.assertEqual(s2["ch08_vendor_and_state"]["vendor_availability"], 1)
        self.assertEqual(s2["ch15_chest_and_gold"]["chest_command_availability"], 1)
        self.assertEqual(s2["ch15_chest_and_gold"]["gold_after"], 32000)
        self.assertTrue(s2["ch16_localized_title_fix"]["vanilla_narube_river_bug_eliminated"])

        # Stage 3: Live CH-18 -> CH-18X -> CH-FINAL -> MNC4 -> CharacterEndings + trilingual
        s3t = res["stage3_endgame_transitions"]
        self.assertEqual(s3t["ch18_to_ch18x"]["chapter_after"], 20)
        self.assertEqual(s3t["ch18_to_ch18x"]["gold_after"], 40800)
        self.assertEqual(s3t["ch18x_to_chfinal"]["chapter_after"], 21)
        self.assertEqual(s3t["ch18x_to_chfinal"]["gold_persisted"], 42300)

        s3d = res["stage3_endgame_directions_and_supports"]
        self.assertTrue(s3d["CENTRAL"]["mnc4_complete"])
        self.assertTrue(s3d["CENTRAL"]["paired_card_active"])
        self.assertTrue(s3d["RECKONING"]["mnc4_complete"])
        self.assertFalse(s3d["RECKONING"]["paired_card_active"])
        for loc in ("en", "ja", "zh-Hans"):
            self.assertTrue(res["stage3_endgame_trilingual"][loc]["box_dialogue_active"])
            self.assertTrue(res["stage3_endgame_trilingual"][loc]["mnc4_complete"])
            self.assertTrue(res["stage3_endgame_trilingual"][loc]["credits_active"])


if __name__ == "__main__":
    unittest.main()
