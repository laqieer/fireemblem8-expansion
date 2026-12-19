"""Release-candidate packaging and regression tests for Restoration of Grado M12 (#340 / TC-GRADO-M12-001)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from scripts.modernize import bps_patch, patch_release, verify_rom_header as vrh
from scripts.modernize.expansion_config import load_identity

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]


def _require_artifacts_enabled() -> bool:
    return os.environ.get("GRADO_M12_REQUIRE_ARTIFACTS", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GradoM12RcPackagingTests(unittest.TestCase):
    _real_check_all_cache: tuple[int, dict] | None = None

    @classmethod
    def setUpClass(cls) -> None:
        cls.verifier = _load_module(
            "grado_verify_m12_slice",
            "examples/restoration-of-grado/m12/verify_m12_slice.py",
        )

    @classmethod
    def _has_all_built_artifacts(cls) -> bool:
        return all(
            (REPO_ROOT / rel).is_file()
            for rel in (
                cls.verifier.PRIMARY_ROM_REL,
                cls.verifier.PRIMARY_ELF_REL,
                cls.verifier.REFERENCE_ROM_REL,
                cls.verifier.REFERENCE_ELF_REL,
            )
        )

    @classmethod
    def _get_real_check_all_result(cls) -> tuple[int, dict]:
        if cls._real_check_all_cache is None:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cls.verifier.main(["check-all", "--two-fresh-roots"])
            cls._real_check_all_cache = (rc, json.loads(buf.getvalue()))
        return cls._real_check_all_cache

    def _require_or_skip_artifact(self, reason: str) -> None:
        if _require_artifacts_enabled():
            self.fail(f"GRADO_M12_REQUIRE_ARTIFACTS=1 requires built artifacts/libmGBA: {reason}")
        self.skipTest(reason)

    def test_m12_cli_check_all_real_artifacts_integration(self) -> None:
        if not self._has_all_built_artifacts():
            self._require_or_skip_artifact("built primary/reference ROM and ELF required for check-all integration")
        rc, out = self._get_real_check_all_result()
        self.assertEqual(rc, 2)
        self.assertFalse(out["rc_qualified"])
        self.assertFalse(out["manual_criteria_verified"])
        self.assertIn(out["status"], ("pending_real_fe8u_base", "pending_manual_hardware_av_ux"))
        self.assertTrue(out["synthetic_ci_control"]["passed"])
        self.assertTrue(out["synthetic_ci_control"]["roundtrip_byte_exact"])
        self.assertTrue(out["rom_hash_binding"]["all_equal"])
        self.assertEqual(len(out["rom_hash_binding"]["bound_rom_sha256"]), 64)
        if out["status"] == "pending_real_fe8u_base":
            self.assertFalse(out["automated_rc_checks_passed"])
            self.assertIn("missing_clean_fe8u_base_rom", out["hold_reasons"])
        else:
            self.assertTrue(out["automated_rc_checks_passed"])
            self.assertEqual(out["hold_reasons"], ["open_manual_hardware_and_av_ux_criteria"])

    def test_m12_patch_packaging_copyright_and_all_negative_controls(self) -> None:
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        p_elf = REPO_ROOT / self.verifier.PRIMARY_ELF_REL
        has_built = p_rom.is_file() and p_elf.is_file()
        if not has_built and _require_artifacts_enabled():
            self.fail(
                "GRADO_M12_REQUIRE_ARTIFACTS=1 requires built primary ROM and ELF "
                f"({self.verifier.PRIMARY_ROM_REL} / {self.verifier.PRIMARY_ELF_REL})"
            )

        if self._has_all_built_artifacts():
            _, all_out = self._get_real_check_all_result()
            res = all_out["copyright_packaging"]
        else:
            res = self.verifier.check_m12_patch_packaging_and_copyright(
                REPO_ROOT,
                boot_patched_rom=has_built,
                allow_synthetic_target_if_unbuilt=not has_built,
            )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["contract"], "TEST-COPYRIGHT-PACKAGING")
        self.assertEqual(res["patch_producer"], "stdlib-bps-source-target-read-v1")
        self.assertEqual(
            res["package_allowed_files"],
            [
                "NOTICES.md",
                "README.md",
                "SHA256SUMS.txt",
                "manifest.json",
                "restoration-of-grado-primary-trilingual-aapcs.bps",
            ],
        )

        pkg = res["synthetic_base_package"]
        self.assertTrue(pkg["roundtrip_byte_exact"])
        self.assertEqual(pkg["save_compat_epoch"], 256)
        self.assertEqual(pkg["msg_count"], 4417)
        self.assertFalse(pkg["contingency_required"])
        self.assertEqual(len(pkg["patch_sha256"]), 64)
        self.assertEqual(len(pkg["target_rom_sha256"]), 64)
        self.assertEqual(len(pkg["base_rom_sha256"]), 64)

        neg = res["negative_controls"]
        for key in (
            "corrupt_bps_1byte",
            "wrong_base_rom",
            "inject_gba_file",
            "inject_bios_file",
            "inject_secret_token",
            "stale_build_commit_target",
            "manifest_embedded_metadata_cleared",
            "manifest_git_commit_mismatch",
            "readme_empty_tamper",
            "readme_unrelated_tamper",
            "debug_rom_copied_to_manifest",
            "wrong_config_fingerprint_copied_to_manifest",
            "bps_nonempty_metadata",
            "bps_header_oversized_target",
            "bps_header_wrong_source_size",
            "header_revision_mismatch_vs_metadata",
            "manifest_recorded_by_owner_true",
            "manifest_open_manual_criteria_empty",
            "manifest_open_manual_criteria_omitted",
        ):
            self.assertIn(key, neg)
            self.assertTrue(neg[key])

        ag = res["artifact_guard"]
        self.assertEqual(ag["repo_head_findings"], 0)
        self.assertEqual(ag["disposable_git_injection_exit_code"], 1)
        self.assertIn("leaked_rom.gba: prohibited-extension", ag["detected_findings"])
        self.assertIn("leaked_rom.gba: prohibited-magic-gba-header", ag["detected_findings"])
        self.assertIn("leaked_patch.bps: prohibited-extension", ag["detected_findings"])
        self.assertIn("leaked_patch.bps: prohibited-magic-bps-patch", ag["detected_findings"])

        bm = res["beta_manual_criteria_status"]
        self.assertIs(bm["recorded_by_owner"], False)
        self.assertIs(bm["bypassed"], False)
        self.assertIs(bm["human_native_lqa_claimed"], False)
        self.assertIs(bm["physical_hardware_verified_by_agent"], False)
        self.assertEqual(bm["open_manual_criteria"], list(self.verifier.EXPECTED_OPEN_MANUAL_CRITERIA))

        if has_built:
            self.assertTrue(res["using_real_built_primary_rom"])
            boot = res["patched_rom_live_boot"]
            self.assertIsNotNone(boot)
            self.assertTrue(boot["booted_on_libmgba"])
            self.assertGreaterEqual(boot["vblank_clock_delta"], 100)
            self.assertTrue(boot["runtime_locale_selector_active"])

    def test_m12_missing_artifacts_fail_closed(self) -> None:
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-neg-", dir=build_dir) as tmp:
            fake = pathlib.Path(tmp)
            with self.assertRaisesRegex(self.verifier.M12VerificationError, "missing primary build A"):
                self.verifier.check_m12_reproducible_build(
                    REPO_ROOT, rom_a=fake / "a.gba", elf_a=fake / "a.elf", rom_b=fake / "b.gba", elf_b=fake / "b.elf"
                )
            with self.assertRaisesRegex(self.verifier.M12VerificationError, "missing built primary ROM"):
                self.verifier.check_m12_patch_packaging_and_copyright(
                    REPO_ROOT, primary_rom=fake / "no.gba", primary_elf=fake / "no.elf"
                )
            with self.assertRaisesRegex(self.verifier.M12VerificationError, "missing built primary ROM or ELF"):
                self.verifier.check_m12_rom_space_and_save_compat(
                    REPO_ROOT, primary_rom=fake / "no.gba", primary_elf=fake / "no.elf"
                )
            with self.assertRaisesRegex(self.verifier.M12VerificationError, "missing built primary ROM or ELF"):
                self.verifier.check_m12_regression_suite(
                    REPO_ROOT, primary_rom=fake / "no.gba", primary_elf=fake / "no.elf"
                )

    def test_m12_reproducible_build_and_pt_load_binding(self) -> None:
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        p_elf = REPO_ROOT / self.verifier.PRIMARY_ELF_REL
        if not (p_rom.is_file() and p_elf.is_file()):
            self._require_or_skip_artifact("primary ROM/ELF not built")

        if self._has_all_built_artifacts():
            _, all_out = self._get_real_check_all_result()
            res = all_out["reproducible_build"]
            neg = all_out["reproducible_negative_controls"]
        else:
            res = self.verifier.check_m12_reproducible_build(REPO_ROOT, rebuild_two_fresh_roots=True)
            neg = self.verifier.check_m12_reproducible_build_negative_controls(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["mode"], "two-independent-fresh-build-roots")
        self.assertTrue(res["byte_identical"])
        self.assertEqual(res["rom_size_bytes"], 32 * 1024 * 1024)
        self.assertEqual(res["rom_a_sha256"], res["rom_b_sha256"])
        self.assertEqual(res["rom_a_sha256"], patch_release.sha256(p_rom.read_bytes()))
        self.assertEqual(res["save_compat_epoch"], 256)
        self.assertGreaterEqual(res["pt_load_binding_a"]["pt_load_segments_verified"], 1)
        self.assertEqual(
            res["pt_load_binding_a"]["pt_load_rom_bytes_bound"],
            res["pt_load_binding_b"]["pt_load_rom_bytes_bound"],
        )

        self.assertIn("reproducible build mismatch", neg["one_byte_rom_drift"])
        self.assertIn("disagrees with ELF", neg["pt_load_rom_tamper"])
        self.assertIn("disagrees with ELF", neg["unchanged_header_0xb3_tamper"])

    def test_m12_rom_space_and_save_compat(self) -> None:
        for rel in (
            self.verifier.PRIMARY_ROM_REL,
            self.verifier.PRIMARY_ELF_REL,
            self.verifier.REFERENCE_ROM_REL,
            self.verifier.REFERENCE_ELF_REL,
        ):
            if not (REPO_ROOT / rel).is_file():
                self._require_or_skip_artifact(f"required ROM/ELF not built: {rel}")

        _, all_out = self._get_real_check_all_result()
        res = all_out["rom_space_and_save_compat"]
        self.assertEqual(res["status"], "ok")
        self.assertFalse(res["contingency_required"])

        pri = res["primary"]
        self.assertEqual(pri["rom_size_bytes"], 32 * 1024 * 1024)
        self.assertEqual(pri["save_compat_epoch"], 256)
        self.assertEqual(pri["msg_count"], 4417)
        self.assertGreaterEqual(pri["lower_floating_headroom_bytes"], 128 * 1024)
        self.assertGreater(pri["upper_locale_bank_headroom_bytes"], 13 * 1024 * 1024)
        self.assertGreater(pri["ewram_headroom_bytes"], 0)
        self.assertGreaterEqual(pri["iwram_stack_headroom_bytes"], 4096)
        self.assertGreaterEqual(pri["pt_load_binding"]["pt_load_segments_verified"], 1)

        ref = res["reference"]
        self.assertEqual(ref["rom_size_bytes"], 16 * 1024 * 1024)
        self.assertEqual(ref["save_compat_epoch"], 256)
        self.assertEqual(ref["upper_locale_bank_used_bytes"], 0)

        caps = res["saved_unit_and_worldmap_capacities"]
        self.assertGreaterEqual(caps["units"]["blue"]["headroom"], 0)
        self.assertGreaterEqual(caps["units"]["red"]["headroom"], 0)
        self.assertGreaterEqual(caps["units"]["green"]["headroom"], 0)
        self.assertGreaterEqual(caps["worldmap"]["nodes"]["headroom"], 0)
        self.assertGreaterEqual(caps["worldmap"]["paths"]["headroom"], 0)

        self.assertIn("!= expected 256", res["negative_control_mutated_rom_epoch"])

        sram = res["patched_rom_live_sram_compat"]
        valid = sram["valid_epoch256_suspend_resume"]
        self.assertTrue(valid["loaded_cleanly"])
        self.assertEqual(valid["chapter_index"], 17)
        self.assertEqual(valid["turn"], 3)
        self.assertEqual(valid["party_gold"], 32800)
        self.assertTrue(valid["bmap_main_active"])
        self.assertFalse(valid["save_compat_menu_observed"])
        self.assertNotEqual(int(valid["blue_unit_char_ptr"], 16), 0)
        expected_valid_flags = self.verifier._perm_flag_mask((166, 181, 220))
        self.assertEqual(int(valid["perm_flags_hex"], 16) & expected_valid_flags, expected_valid_flags)

        ep2 = sram["out_of_epoch2_fail_closed"]
        self.assertTrue(ep2["rejected"])
        self.assertTrue(ep2["save_compat_menu_observed"])
        self.assertEqual(ep2["save_compat_menu_last_state"], self.verifier.SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE)
        self.assertFalse(ep2["bmap_main_active"])
        self.assertFalse(ep2["save_menu_active"])
        self.assertEqual(ep2["observed_chapter_index"], 0)
        self.assertEqual(ep2["observed_turn"], 0)
        self.assertEqual(ep2["observed_live_gold"], 0)
        self.assertEqual(int(ep2["observed_perm_flags_hex"], 16), 0)
        self.assertEqual(int(ep2["observed_blue_unit_char_ptr"], 16), 0)

        cor = sram["corrupt_multibit_direction_fail_closed"]
        self.assertTrue(cor["rejected"])
        self.assertTrue(cor["save_menu_active"])
        self.assertFalse(cor["bmap_main_active"])
        self.assertFalse(cor["save_compat_menu_observed"])
        self.assertIn(f"0x{self.verifier.MSG_SAVE_COMPAT_UNKNOWN:04X}", cor["refusal_popup_msg_ids"])
        self.assertEqual(cor["observed_chapter_index"], 0)
        self.assertEqual(cor["observed_turn"], 0)
        self.assertEqual(cor["observed_live_gold"], 0)
        self.assertEqual(int(cor["observed_perm_flags_hex"], 16), 0)
        self.assertEqual(int(cor["observed_blue_unit_char_ptr"], 16), 0)

    def test_m12_regression_suite_on_roundtripped_patched_rom(self) -> None:
        for rel in (
            self.verifier.PRIMARY_ROM_REL,
            self.verifier.PRIMARY_ELF_REL,
            self.verifier.REFERENCE_ROM_REL,
            self.verifier.REFERENCE_ELF_REL,
        ):
            if not (REPO_ROOT / rel).is_file():
                self._require_or_skip_artifact(f"required ROM/ELF not built: {rel}")

        _, all_out = self._get_real_check_all_result()
        res = all_out["regression_suite"]
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["contract"], "TEST-REGRESSION-SUITE")

        emu = res["patched_rom_emulator_regression"]
        for loc in ("en", "ja", "zh-Hans"):
            self.assertEqual(emu["ch00_trilingual"][loc]["chapter_index"], 0)
            self.assertEqual(emu["ch00_trilingual"][loc]["turn"], 1)
            self.assertEqual(emu["ch00_trilingual"][loc]["blue_squad_loaded"], 3)

        self.assertTrue(emu["mid_campaign"]["ch08_vendor_and_gold"]["vendor_available"])
        self.assertEqual(emu["mid_campaign"]["ch15_chest_and_gold"]["gold_after"], 32000)
        self.assertEqual(emu["mid_campaign"]["ch16_localized_title"]["decoded_prefix"], "The Sout")
        self.assertEqual(emu["ch18_to_ch18x_choice"]["chapter_after"], 20)
        self.assertEqual(emu["ch18_to_ch18x_choice"]["gold_after"], 40800)

        dirs = emu["four_directions_chfinal_endings"]
        self.assertEqual(set(dirs.keys()), {"CENTRAL", "AUTONOMY", "FOREIGN", "RECKONING"})
        self.assertTrue(dirs["CENTRAL"]["paired_card_active"])
        self.assertEqual(dirs["CENTRAL"]["ending_entry_index"], 0)
        for solo_dir in ("AUTONOMY", "FOREIGN", "RECKONING"):
            self.assertTrue(dirs[solo_dir]["mnc4_complete"])
            self.assertTrue(dirs[solo_dir]["character_endings_active"])
            self.assertFalse(dirs[solo_dir]["paired_card_active"])
            self.assertEqual(dirs[solo_dir]["ending_entry_index"], 44)

        live_sram = emu["live_sram_save_compat"]
        self.assertTrue(live_sram["out_of_epoch2_fail_closed"]["rejected"])
        self.assertTrue(live_sram["out_of_epoch2_fail_closed"]["save_compat_menu_observed"])
        self.assertEqual(
            live_sram["out_of_epoch2_fail_closed"]["save_compat_menu_last_state"],
            self.verifier.SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE,
        )
        self.assertEqual(live_sram["out_of_epoch2_fail_closed"]["observed_chapter_index"], 0)
        self.assertEqual(live_sram["out_of_epoch2_fail_closed"]["observed_turn"], 0)
        self.assertEqual(live_sram["out_of_epoch2_fail_closed"]["observed_live_gold"], 0)
        self.assertEqual(int(live_sram["out_of_epoch2_fail_closed"]["observed_perm_flags_hex"], 16), 0)
        self.assertEqual(int(live_sram["out_of_epoch2_fail_closed"]["observed_blue_unit_char_ptr"], 16), 0)
        self.assertTrue(live_sram["corrupt_multibit_direction_fail_closed"]["rejected"])
        self.assertTrue(live_sram["corrupt_multibit_direction_fail_closed"]["save_menu_active"])
        self.assertIn(
            f"0x{self.verifier.MSG_SAVE_COMPAT_UNKNOWN:04X}",
            live_sram["corrupt_multibit_direction_fail_closed"]["refusal_popup_msg_ids"],
        )
        self.assertEqual(live_sram["corrupt_multibit_direction_fail_closed"]["observed_chapter_index"], 0)
        self.assertEqual(live_sram["corrupt_multibit_direction_fail_closed"]["observed_turn"], 0)
        self.assertEqual(live_sram["corrupt_multibit_direction_fail_closed"]["observed_live_gold"], 0)
        self.assertEqual(int(live_sram["corrupt_multibit_direction_fail_closed"]["observed_perm_flags_hex"], 16), 0)
        self.assertEqual(
            int(live_sram["corrupt_multibit_direction_fail_closed"]["observed_blue_unit_char_ptr"], 16), 0
        )

        perf = res["test_perf"]
        self.assertEqual(perf["status"], "ok")
        self.assertEqual(perf["contract"], "TEST-PERF")
        self.assertEqual(perf["rom_sha256"], res["patched_rom_sha256"])
        self.assertTrue(perf["elf_rom_binding_verified"])
        scenes = perf["dense_scene_perf"]
        for ch_label in ("CH-00", "CH-04", "CH-13", "CH-16", "CH-17", "CH-FINAL"):
            self.assertIn(ch_label, scenes)
            self.assertGreater(scenes[ch_label]["completed_main_loops"], 0)
            self.assertGreaterEqual(scenes[ch_label]["observed_stack_headroom_bytes"], 1024)
            self.assertEqual(scenes[ch_label]["stalls"], 0)
        for heavy_ch in ("CH-04", "CH-13", "CH-16", "CH-17"):
            heavy = scenes[heavy_ch]["heavy_workload_phase"]
            self.assertGreaterEqual(heavy["completed_main_loops"], 2700)
            self.assertGreaterEqual(heavy["observed_stack_headroom_bytes"], 1024)
            self.assertEqual(heavy["stalls"], 0)

        # Retained artifact-dependent milestone regressions executed directly against roundtripped RC ROM
        retained = res["executed_retained_regressions"]
        self.assertEqual(set(retained.keys()), set(self.verifier.REQUIRED_RETAINED_REGRESSION_KEYS))
        self.assertEqual(len(retained), 11)
        for key in self.verifier.REQUIRED_RETAINED_REGRESSION_KEYS:
            row = retained[key]
            self.assertTrue(row["passed"], key)
            self.assertEqual(row["patched_rom_sha256"], res["patched_rom_sha256"], key)
            self.assertGreaterEqual(row["elapsed_seconds"], 0.0, key)
            self.assertTrue(row["function"], key)
            self.assertTrue(row["assertions"], key)

        m1_row = retained["m1_ch00_ch02_progression_prep_choices_retire_suspend_seize"]
        self.assertIn("check_ch02_emulator", m1_row["function"])
        m1_asserts = m1_row["assertions"]
        self.assertEqual(m1_asserts["ch00_clear_to_ch02_prep_gold"], 2000)
        self.assertEqual(m1_asserts["prep_reload_gold"], 2000)
        self.assertTrue(m1_asserts["title_vram_matches_intro_and_savemenu"])
        self.assertEqual(m1_asserts["choice_branches_verified"], ["central", "council", "local"])
        self.assertEqual(m1_asserts["choice_branch_count"], 3)
        self.assertEqual(m1_asserts["retire_suspend_resume"], {"turn": 4, "legitimacy": 1, "natasha_retired": 1})
        self.assertEqual(m1_asserts["seize_ending_next_chapter"], 3)

        m2_row = retained["m2_ch01_ch04_titles_banner_escape_and_provider_binding"]
        self.assertIn("check_m2_emulator", m2_row["function"])
        m2_asserts = m2_row["assertions"]
        self.assertEqual(m2_asserts["ch01"]["map_size"], [17, 12])
        self.assertEqual(m2_asserts["ch03"]["wyvern_kept"], 3)
        self.assertEqual(m2_asserts["ch03"]["baldric_gone"], 1)
        self.assertTrue(m2_asserts["ch03"]["suspend_resume_verified"])
        self.assertEqual(m2_asserts["ch04"]["green_ai_civ01_evacuated"], 1)
        self.assertTrue(m2_asserts["ch04"]["suspend_resume_verified"])
        self.assertEqual(m2_asserts["ch04"]["next_chapter_index"], 5)

        m3_row = retained["m3_ch06_ch08_skip_held_a_cancel_and_choices"]
        self.assertIn("check_m3_emulator", m3_row["function"])
        m3_asserts = m3_row["assertions"]
        self.assertEqual(m3_asserts["choice_chapters_verified"], 2)
        self.assertTrue(m3_asserts["ch06_renais"]["held_a_start_blocked"])
        self.assertTrue(m3_asserts["ch06_renais"]["b_blocked_on_3way"])
        self.assertTrue(m3_asserts["ch06_renais"]["confirm_held_a_blocked"])
        self.assertTrue(m3_asserts["ch06_renais"]["b_cancel_left_unset"])
        self.assertEqual(m3_asserts["ch06_renais"]["confirmed_onehot"], 2)
        self.assertEqual(m3_asserts["ch06_renais"]["next_chapter"], 8)
        self.assertTrue(m3_asserts["ch08_saltroad"]["held_a_start_blocked"])
        self.assertTrue(m3_asserts["ch08_saltroad"]["b_blocked_on_3way"])
        self.assertTrue(m3_asserts["ch08_saltroad"]["confirm_held_a_blocked"])
        self.assertTrue(m3_asserts["ch08_saltroad"]["b_cancel_left_unset"])
        self.assertEqual(m3_asserts["ch08_saltroad"]["confirmed_onehot"], 4)
        self.assertEqual(m3_asserts["ch08_saltroad"]["next_chapter"], 10)
        self.assertEqual(m3_asserts["ch08_saltroad"]["next_map_size"], [16, 12])

        m4_row = retained["m4_ch09_ch12_medical_truth_ration_and_summons"]
        self.assertIn("check_m4_emulator", m4_row["function"])
        m4_asserts = m4_row["assertions"]
        self.assertEqual(m4_asserts["m4_live_scenario_count"], 7)
        self.assertEqual(
            set(m4_asserts["m4_live_scenarios_verified"]),
            set(self.verifier.EXPECTED_M4_LIVE_SCENARIOS),
        )
        self.assertTrue(m4_asserts["ch11_seize_blocked_before_delivery"])
        self.assertEqual(m4_asserts["ch11_choice_ration_cancel_then_confirm"], "FRONTIER")
        self.assertEqual(m4_asserts["ch11_persisted_gold"], 5000)
        self.assertEqual(m4_asserts["ch12_denial_cores_sealed"], 4)
        self.assertEqual(m4_asserts["ch12_denial_cores_knoll_retired"], 3)

        m6_asserts = retained["m6_ch17_ch18_suspend_choice_chfinal_credits"]["assertions"]
        self.assertTrue(m6_asserts["ch18_target_suspend_resume_preserved"])
        self.assertTrue(m6_asserts["ch18_start_skip_and_held_a_blocked"])
        self.assertTrue(m6_asserts["ch18_b_cancel_cleared_pending"])
        self.assertEqual(m6_asserts["ch18_committed_direction"], "RECKONING")
        self.assertEqual(m6_asserts["ch18_mnc2_next_chapter"], 20)
        self.assertTrue(m6_asserts["chfinal_ending_credits_proc_active"])

        m8_asserts = retained["m8_endings_reopen_exiled_and_trilingual"]["assertions"]
        self.assertTrue(m8_asserts["missing_direction_reopen"]["reopened_prompt"])
        self.assertEqual(m8_asserts["missing_direction_reopen"]["committed_direction"], "FOREIGN")
        self.assertFalse(m8_asserts["exiled_no_replay"]["silver_lance_replayed"])

        m9_asserts = retained["m9_difficulty_shops_nogrind_and_promotions"]["assertions"]
        self.assertEqual(m9_asserts["difficulty_chapters_monotonic"], ["CH-00", "CH-13"])
        self.assertEqual(m9_asserts["nogrind_ch07_clear_delta"], 2000)

        m10_asserts = retained["m10_optional_gaiden_transitions_and_profiles"]["assertions"]
        self.assertEqual(m10_asserts["ch05_to_ch05x_mnc2"]["chapter_after"], 6)
        self.assertEqual(m10_asserts["ch18x_to_chfinal_mnc2"]["chapter_after"], 21)
        self.assertTrue(m10_asserts["profiles_and_budgets_verified"])

        chain = res["m0b_to_m11_qualification_chain"]
        self.assertNotIn("milestone_test_suites_present", chain)
        self.assertEqual(chain["m11_lqa"]["open_s1_defects"], 0)
        self.assertEqual(chain["m11_lqa"]["open_s2_defects"], 0)
        self.assertEqual(chain["m11_cjk_glyphs"]["missing_glyphs"], 0)
        self.assertGreaterEqual(chain["m11_cjk_glyphs"]["native_render_probes"], 3009)
        self.assertEqual(chain["m11_native_beta_qa"]["skip_safe_chapters"], 22)
        self.assertEqual(chain["m11_native_beta_qa"]["choice_locks"], 10)
        self.assertEqual(chain["m10_integrated_assets"]["chapter_maps"], 22)
        self.assertEqual(chain["m10_integrated_assets"]["authored_portraits"], 27)
        self.assertEqual(chain["m10_integrated_assets"]["support_chains"], 44)
        self.assertEqual(chain["m10_integrated_assets"]["ending_scenes"], 74)
        self.assertEqual(chain["m9_economy_anchors"]["chapters_audited"], 22)
        self.assertEqual(chain["m9_economy_anchors"]["shops_audited"], 7)
        self.assertEqual(chain["m8_statespace"]["national_combinations_verified"], 78732)

        bm = res["beta_manual_criteria_status"]
        self.assertFalse(bm["bypassed"])
        self.assertFalse(bm["recorded_by_owner"])
        self.assertFalse(bm["human_native_lqa_claimed"])
        self.assertFalse(bm["physical_hardware_verified_by_agent"])

    def test_m12_packaging_rejects_older_build_commit_rom(self) -> None:
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        older_commit = "0" * 40 if head_commit != "0" * 40 else "1" * 40
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        p_elf = REPO_ROOT / self.verifier.PRIMARY_ELF_REL
        base_target = (
            p_rom.read_bytes()
            if p_rom.is_file()
            else self.verifier._make_synthetic_primary_target(REPO_ROOT, head_commit)
        )
        older_target = self.verifier._with_embedded_build_commit(base_target, older_commit)
        unknown_target = self.verifier._with_embedded_build_commit(base_target, "unknown")

        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-older-commit-", dir=build_dir) as tmp:
            td = pathlib.Path(tmp)
            older_rom_path = td / "older_primary.gba"
            older_rom_path.write_bytes(older_target)
            unknown_rom_path = td / "unknown_primary.gba"
            unknown_rom_path.write_bytes(unknown_target)

            with self.assertRaisesRegex(self.verifier.M12VerificationError, "build_commit"):
                self.verifier.check_m12_patch_packaging_and_copyright(
                    REPO_ROOT,
                    primary_rom=older_rom_path,
                    primary_elf=p_elf if p_elf.is_file() else None,
                    boot_patched_rom=p_elf.is_file(),
                )

            with self.assertRaisesRegex(self.verifier.M12VerificationError, "build_commit"):
                self.verifier.check_m12_patch_packaging_and_copyright(
                    REPO_ROOT,
                    primary_rom=unknown_rom_path,
                    primary_elf=p_elf if p_elf.is_file() else None,
                    boot_patched_rom=False,
                )

            syn_base, syn_contract = self.verifier.make_synthetic_fe8u_base()
            pkg_dir = td / "should-not-exist"
            with self.assertRaisesRegex(self.verifier.M12VerificationError, "build_commit"):
                self.verifier.stage_m12_rc_package(
                    syn_base,
                    older_target,
                    pkg_dir,
                    repo_root=REPO_ROOT,
                    contract=syn_contract,
                    base_mode="synthetic-16m-ci-control",
                    commit=head_commit,
                    expected_metadata=None,
                )
            self.assertFalse(pkg_dir.exists())

    def test_m12_package_audit_binds_embedded_metadata_and_git_commit(self) -> None:
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        other_commit = "a" * 40 if head_commit != "a" * 40 else "b" * 40
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        target_bytes = (
            self.verifier._with_embedded_build_commit(p_rom.read_bytes(), head_commit)
            if p_rom.is_file()
            else self.verifier._make_synthetic_primary_target(REPO_ROOT, head_commit)
        )
        syn_base, syn_contract = self.verifier.make_synthetic_fe8u_base()

        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-audit-id-", dir=build_dir) as tmp:
            pkg_dir = pathlib.Path(tmp) / "rc-pkg"
            manifest = self.verifier.stage_m12_rc_package(
                syn_base,
                target_bytes,
                pkg_dir,
                repo_root=REPO_ROOT,
                contract=syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=head_commit,
            )

            # (a) Replacing manifest["embedded_metadata"] with {} + refreshing SHA256SUMS MUST fail audit
            empty_meta_manifest = dict(manifest)
            empty_meta_manifest["embedded_metadata"] = {}
            (pkg_dir / "manifest.json").write_bytes(patch_release.canonical_json(empty_meta_manifest))
            (pkg_dir / "SHA256SUMS.txt").write_bytes(self.verifier._format_sha256sums(pkg_dir))
            with self.assertRaisesRegex(self.verifier.M12VerificationError, r"manifest\.embedded_metadata"):
                self.verifier.verify_m12_rc_package(
                    syn_base, pkg_dir, repo_root=REPO_ROOT, contract=syn_contract
                )

            # (b) Replacing manifest["git_commit"] with an unrelated valid 40-hex SHA + refreshing SHA256SUMS MUST fail audit
            bad_commit_manifest = dict(manifest)
            bad_commit_manifest["git_commit"] = other_commit
            (pkg_dir / "manifest.json").write_bytes(patch_release.canonical_json(bad_commit_manifest))
            (pkg_dir / "SHA256SUMS.txt").write_bytes(self.verifier._format_sha256sums(pkg_dir))
            with self.assertRaisesRegex(self.verifier.M12VerificationError, r"build_commit.*manifest\.git_commit"):
                self.verifier.verify_m12_rc_package(
                    syn_base, pkg_dir, repo_root=REPO_ROOT, contract=syn_contract
                )

            # (c) Replacing BOTH manifest["git_commit"] and manifest["embedded_metadata"]["build_commit"] MUST still fail audit
            both_bad_manifest = dict(manifest)
            both_bad_manifest["git_commit"] = other_commit
            both_bad_manifest["embedded_metadata"] = {
                **manifest["embedded_metadata"],
                "build_commit": other_commit,
            }
            (pkg_dir / "manifest.json").write_bytes(patch_release.canonical_json(both_bad_manifest))
            (pkg_dir / "SHA256SUMS.txt").write_bytes(self.verifier._format_sha256sums(pkg_dir))
            with self.assertRaisesRegex(self.verifier.M12VerificationError, r"manifest\.embedded_metadata"):
                self.verifier.verify_m12_rc_package(
                    syn_base, pkg_dir, repo_root=REPO_ROOT, contract=syn_contract
                )

            # (d) Finding 4980911174: a completely self-consistent RC package staged from an older
            # commit (ROM embedded build_commit == manifest.git_commit == README commit != HEAD)
            # MUST fail verify_m12_rc_package unless that exact expected_commit is explicitly bound.
            older_target = self.verifier._with_embedded_build_commit(target_bytes, other_commit)
            older_pkg_dir = pathlib.Path(tmp) / "rc-pkg-older-commit"
            self.verifier.stage_m12_rc_package(
                syn_base,
                older_target,
                older_pkg_dir,
                repo_root=REPO_ROOT,
                contract=syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=other_commit,
            )
            with self.assertRaisesRegex(
                self.verifier.M12VerificationError,
                r"package git_commit=.*does not match expected candidate HEAD=",
            ):
                self.verifier.verify_m12_rc_package(
                    syn_base, older_pkg_dir, repo_root=REPO_ROOT, contract=syn_contract
                )
            explicit_manifest, _ = self.verifier.verify_m12_rc_package(
                syn_base,
                older_pkg_dir,
                repo_root=REPO_ROOT,
                contract=syn_contract,
                expected_commit=other_commit,
            )
            self.assertEqual(explicit_manifest["git_commit"], other_commit)

    def test_m12_packaging_rejects_missing_elf_when_live_boot_requested(self) -> None:
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL

        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-missing-elf-", dir=build_dir) as tmp:
            td = pathlib.Path(tmp)
            if p_rom.is_file():
                rom_path = p_rom
            else:
                rom_path = td / "primary.gba"
                rom_path.write_bytes(self.verifier._make_synthetic_primary_target(REPO_ROOT, head_commit))
            missing_elf = td / "missing.elf"

            with self.assertRaisesRegex(self.verifier.M12VerificationError, "missing primary ELF"):
                self.verifier.check_m12_patch_packaging_and_copyright(
                    REPO_ROOT,
                    primary_rom=rom_path,
                    primary_elf=missing_elf,
                    boot_patched_rom=True,
                )

            out_buf = io.StringIO()
            err_buf = io.StringIO()
            with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                rc = self.verifier.main(
                    [
                        "check-packaging",
                        "--primary-rom",
                        str(rom_path),
                        "--primary-elf",
                        str(missing_elf),
                    ]
                )
            self.assertEqual(rc, 1)
            self.assertEqual(out_buf.getvalue(), "")
            self.assertRegex(err_buf.getvalue(), r"^ERROR: .*missing primary ELF")
            self.assertNotIn("Traceback", err_buf.getvalue())

    def test_m12_check_all_binds_rom_hashes_to_reproducible_build(self) -> None:
        repro_sha = "1" * 64
        stale_sha = "2" * 64

        def _make_test_perf(sha: str, status: str = "ok") -> dict[str, object]:
            heavy_phase = {
                "completed_main_loops": 2900,
                "observed_stack_headroom_bytes": 3800,
                "stalls": 0,
            }
            idle_phase = {
                "completed_main_loops": 238,
                "observed_stack_headroom_bytes": 4100,
                "stalls": 0,
            }
            scenes: dict[str, object] = {
                "CH-00": dict(idle_phase),
                "CH-FINAL": {
                    "completed_main_loops": 1550,
                    "observed_stack_headroom_bytes": 3600,
                    "stalls": 0,
                },
            }
            for ch_label in ("CH-04", "CH-13", "CH-16", "CH-17"):
                scenes[ch_label] = {
                    **heavy_phase,
                    "idle_cursor_baseline": dict(idle_phase),
                    "heavy_workload_phase": dict(heavy_phase),
                }
            return {
                "status": status,
                "contract": "TEST-PERF",
                "rom_sha256": sha,
                "elf_rom_binding_verified": True,
                "dense_scene_perf": scenes,
            }

        def _make_retained(sha: str, *, passed: bool = True, drop_key: str | None = None) -> dict[str, object]:
            concrete_assertions: dict[str, dict[str, object]] = {
                "m1_ch00_ch02_progression_prep_choices_retire_suspend_seize": {
                    "ch00_clear_to_ch02_prep_gold": 2000,
                    "prep_reload_gold": 2000,
                    "title_vram_matches_intro_and_savemenu": True,
                    "choice_branches_verified": ["central", "council", "local"],
                    "choice_branch_count": 3,
                    "retire_suspend_resume": {"turn": 4, "legitimacy": 1, "natasha_retired": 1},
                    "seize_ending_next_chapter": 3,
                    "sallycursor_provider_binding": {"container": "gProcScr_SALLYCURSOR"},
                },
                "m2_ch01_ch04_titles_banner_escape_and_provider_binding": {
                    "ch01": {"map_size": [17, 12]},
                    "ch03": {"wyvern_kept": 3, "baldric_gone": 1, "suspend_resume_verified": True},
                    "ch04": {"green_ai_civ01_evacuated": 1, "suspend_resume_verified": True, "next_chapter_index": 5},
                    "cp_perform_provider_binding": {"container": "CpPerform_PerformAction"},
                },
                "m3_ch06_ch08_skip_held_a_cancel_and_choices": {
                    "choice_chapters_verified": 2,
                    "ch06_renais": {
                        "held_a_start_blocked": True,
                        "b_blocked_on_3way": True,
                        "confirm_held_a_blocked": True,
                        "b_cancel_left_unset": True,
                        "confirmed_onehot": 2,
                        "next_chapter": 8,
                    },
                    "ch08_saltroad": {
                        "held_a_start_blocked": True,
                        "b_blocked_on_3way": True,
                        "confirm_held_a_blocked": True,
                        "b_cancel_left_unset": True,
                        "confirmed_onehot": 4,
                        "next_chapter": 10,
                    },
                },
                "m4_ch09_ch12_medical_truth_ration_and_summons": {
                    "m4_live_scenarios_verified": list(self.verifier.EXPECTED_M4_LIVE_SCENARIOS),
                    "m4_live_scenario_count": len(self.verifier.EXPECTED_M4_LIVE_SCENARIOS),
                    "ch11_seize_blocked_before_delivery": True,
                    "ch11_choice_ration_cancel_then_confirm": "FRONTIER",
                    "ch11_persisted_gold": 5000,
                    "ch12_denial_cores_sealed": 4,
                    "ch12_denial_cores_knoll_retired": 3,
                },
            }
            out: dict[str, object] = {}
            for k in self.verifier.REQUIRED_RETAINED_REGRESSION_KEYS:
                if k == drop_key:
                    continue
                out[k] = {
                    "milestone": k.split("_", 1)[0].upper(),
                    "function": f"executed::{k}",
                    "patched_rom_sha256": sha,
                    "passed": passed,
                    "elapsed_seconds": 1.25,
                    "assertions": concrete_assertions.get(k, {"ok": True}),
                }
            return out

        repro = {
            "status": "ok",
            "mode": "two-independent-fresh-build-roots",
            "rom_a_sha256": repro_sha,
            "rom_b_sha256": repro_sha,
            "pt_load_binding_a": {"rom_sha256": repro_sha},
            "pt_load_binding_b": {"rom_sha256": repro_sha},
        }
        packaging_ok = {
            "status": "ok",
            "synthetic_base_package": {"target_rom_sha256": repro_sha},
            "real_fe8u_base_package": {"tested": False},
        }
        capacity_ok = {
            "status": "ok",
            "primary": {"rom_sha256": repro_sha, "pt_load_binding": {"rom_sha256": repro_sha}},
        }
        regression_ok = {
            "status": "ok",
            "patched_rom_sha256": repro_sha,
            "test_perf": _make_test_perf(repro_sha),
            "executed_retained_regressions": _make_retained(repro_sha),
        }

        bound = self.verifier.verify_m12_cross_check_rom_hashes(
            repro, packaging_ok, capacity_ok, regression_ok
        )
        self.assertTrue(bound["all_equal"])
        self.assertEqual(bound["bound_rom_sha256"], repro_sha)
        self.assertEqual(bound["regression_suite_test_perf_rom_sha256"], repro_sha)
        self.assertEqual(
            bound["executed_retained_regressions_bound"],
            len(self.verifier.REQUIRED_RETAINED_REGRESSION_KEYS),
        )

        # Retained regressions missing, dropping M1/M3/M4/M6, incomplete M1/M3/M4 sub-scenarios,
        # failing, or bound to stale SHA MUST fail closed!
        with self.assertRaisesRegex(self.verifier.M12VerificationError, "missing executed_retained_regressions"):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                packaging_ok,
                capacity_ok,
                {
                    "status": "ok",
                    "patched_rom_sha256": repro_sha,
                    "test_perf": _make_test_perf(repro_sha),
                },
            )
        for missing_key in (
            "m1_ch00_ch02_progression_prep_choices_retire_suspend_seize",
            "m2_ch01_ch04_titles_banner_escape_and_provider_binding",
            "m3_ch06_ch08_skip_held_a_cancel_and_choices",
            "m4_ch09_ch12_medical_truth_ration_and_summons",
            "m6_ch17_ch18_suspend_choice_chfinal_credits",
        ):
            with self.assertRaisesRegex(self.verifier.M12VerificationError, missing_key):
                self.verifier.verify_m12_cross_check_rom_hashes(
                    repro,
                    packaging_ok,
                    capacity_ok,
                    {
                        "status": "ok",
                        "patched_rom_sha256": repro_sha,
                        "test_perf": _make_test_perf(repro_sha),
                        "executed_retained_regressions": _make_retained(repro_sha, drop_key=missing_key),
                    },
                )
        # Partial M1 (missing choices/retire/seize) or partial M3/M4 assertions MUST fail closed!
        partial_m1 = _make_retained(repro_sha)
        partial_m1["m1_ch00_ch02_progression_prep_choices_retire_suspend_seize"]["assertions"] = {
            "ch00_clear_to_ch02_prep_gold": 2000,
            "prep_reload_gold": 2000,
        }
        with self.assertRaisesRegex(self.verifier.M12VerificationError, "check_ch02_emulator"):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                packaging_ok,
                capacity_ok,
                {
                    "status": "ok",
                    "patched_rom_sha256": repro_sha,
                    "test_perf": _make_test_perf(repro_sha),
                    "executed_retained_regressions": partial_m1,
                },
            )
        partial_m2 = _make_retained(repro_sha)
        partial_m2["m2_ch01_ch04_titles_banner_escape_and_provider_binding"]["assertions"] = {
            "cp_perform_provider_binding": {"container": "CpPerform_PerformAction"},
        }
        with self.assertRaisesRegex(self.verifier.M12VerificationError, "check_m2_emulator"):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                packaging_ok,
                capacity_ok,
                {
                    "status": "ok",
                    "patched_rom_sha256": repro_sha,
                    "test_perf": _make_test_perf(repro_sha),
                    "executed_retained_regressions": partial_m2,
                },
            )
        partial_m3 = _make_retained(repro_sha)
        partial_m3["m3_ch06_ch08_skip_held_a_cancel_and_choices"]["assertions"] = {"choice_chapters_verified": 1}
        with self.assertRaisesRegex(self.verifier.M12VerificationError, "check_m3_emulator"):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                packaging_ok,
                capacity_ok,
                {
                    "status": "ok",
                    "patched_rom_sha256": repro_sha,
                    "test_perf": _make_test_perf(repro_sha),
                    "executed_retained_regressions": partial_m3,
                },
            )
        partial_m4 = _make_retained(repro_sha)
        partial_m4["m4_ch09_ch12_medical_truth_ration_and_summons"]["assertions"] = {
            "m4_live_scenarios_verified": ["CH09"],
            "m4_live_scenario_count": 1,
        }
        with self.assertRaisesRegex(self.verifier.M12VerificationError, "check_m4_emulator"):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                packaging_ok,
                capacity_ok,
                {
                    "status": "ok",
                    "patched_rom_sha256": repro_sha,
                    "test_perf": _make_test_perf(repro_sha),
                    "executed_retained_regressions": partial_m4,
                },
            )
        with self.assertRaisesRegex(self.verifier.M12VerificationError, r"passed=False"):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                packaging_ok,
                capacity_ok,
                {
                    "status": "ok",
                    "patched_rom_sha256": repro_sha,
                    "test_perf": _make_test_perf(repro_sha),
                    "executed_retained_regressions": _make_retained(repro_sha, passed=False),
                },
            )
        with self.assertRaisesRegex(self.verifier.M12VerificationError, r"patched_rom_sha256"):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                packaging_ok,
                capacity_ok,
                {
                    "status": "ok",
                    "patched_rom_sha256": repro_sha,
                    "test_perf": _make_test_perf(repro_sha),
                    "executed_retained_regressions": _make_retained(stale_sha),
                },
            )

        with self.assertRaisesRegex(self.verifier.M12VerificationError, "missing test_perf evidence"):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                packaging_ok,
                capacity_ok,
                {"status": "ok", "patched_rom_sha256": repro_sha},
            )

        with self.assertRaisesRegex(self.verifier.M12VerificationError, r"test_perf\.status"):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                packaging_ok,
                capacity_ok,
                {
                    "status": "ok",
                    "patched_rom_sha256": repro_sha,
                    "test_perf": _make_test_perf(repro_sha, status="failed"),
                },
            )

        with self.assertRaisesRegex(self.verifier.M12VerificationError, r"test_perf\.rom_sha256"):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                packaging_ok,
                capacity_ok,
                {
                    "status": "ok",
                    "patched_rom_sha256": repro_sha,
                    "test_perf": _make_test_perf(stale_sha),
                },
            )

        with self.assertRaisesRegex(self.verifier.M12VerificationError, "copyright_packaging="):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                {
                    "status": "ok",
                    "synthetic_base_package": {"target_rom_sha256": stale_sha},
                    "real_fe8u_base_package": {"tested": False},
                },
                capacity_ok,
                regression_ok,
            )

        with self.assertRaisesRegex(self.verifier.M12VerificationError, "real_fe8u_base_package="):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                {
                    "status": "ok",
                    "synthetic_base_package": {"target_rom_sha256": repro_sha},
                    "real_fe8u_base_package": {"tested": True, "target_rom_sha256": stale_sha},
                },
                capacity_ok,
                regression_ok,
            )

        with self.assertRaisesRegex(self.verifier.M12VerificationError, r"rom_space_and_save_compat\.primary="):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                packaging_ok,
                {"status": "ok", "primary": {"rom_sha256": stale_sha, "pt_load_binding": {"rom_sha256": stale_sha}}},
                regression_ok,
            )

        with self.assertRaisesRegex(self.verifier.M12VerificationError, "regression_suite="):
            self.verifier.verify_m12_cross_check_rom_hashes(
                repro,
                packaging_ok,
                capacity_ok,
                {"status": "ok", "patched_rom_sha256": stale_sha},
            )

        stale_packaging = {
            "status": "ok",
            "synthetic_base_package": {"target_rom_sha256": stale_sha},
            "real_fe8u_base_package": {"tested": False},
        }
        stale_capacity = {
            "status": "ok",
            "primary": {"rom_sha256": stale_sha, "pt_load_binding": {"rom_sha256": stale_sha}},
        }
        stale_regression = {"status": "ok", "patched_rom_sha256": stale_sha}

        with (
            mock.patch.object(self.verifier, "check_m12_reproducible_build", return_value=repro),
            mock.patch.object(self.verifier, "check_m12_reproducible_build_negative_controls", return_value={}),
            mock.patch.object(self.verifier, "check_m12_patch_packaging_and_copyright", return_value=stale_packaging),
            mock.patch.object(self.verifier, "check_m12_rom_space_and_save_compat", return_value=stale_capacity),
            mock.patch.object(self.verifier, "check_m12_regression_suite", return_value=stale_regression),
        ):
            with self.assertRaises(self.verifier.M12VerificationError) as ctx:
                self.verifier.check_m12_all(REPO_ROOT, two_fresh_roots=True)
            msg = str(ctx.exception)
            self.assertIn("copyright_packaging=", msg)
            self.assertIn("rom_space_and_save_compat.primary=", msg)
            self.assertIn("regression_suite=", msg)

        with (
            mock.patch.object(self.verifier, "check_m12_reproducible_build", return_value=repro),
            mock.patch.object(self.verifier, "check_m12_reproducible_build_negative_controls", return_value={}),
            mock.patch.object(self.verifier, "check_m12_patch_packaging_and_copyright", return_value=packaging_ok),
            mock.patch.object(self.verifier, "check_m12_rom_space_and_save_compat", return_value=capacity_ok),
            mock.patch.object(self.verifier, "check_m12_regression_suite", return_value=regression_ok),
        ):
            pending_out = self.verifier.check_m12_all(REPO_ROOT, two_fresh_roots=True)
            self.assertFalse(pending_out["rc_qualified"])
            self.assertFalse(pending_out["automated_rc_checks_passed"])
            self.assertFalse(pending_out["manual_criteria_verified"])
            self.assertEqual(pending_out["status"], "pending_real_fe8u_base")
            self.assertEqual(
                pending_out["hold_reasons"],
                ["missing_clean_fe8u_base_rom", "open_manual_hardware_and_av_ux_criteria"],
            )
            self.assertEqual(
                pending_out["release_qualification_status"],
                self.verifier.RC_PENDING_REAL_BASE_STATUS,
            )
            self.assertTrue(pending_out["synthetic_ci_control"]["passed"])
            self.assertTrue(pending_out["rom_hash_binding"]["all_equal"])
            self.assertEqual(pending_out["rom_hash_binding"]["bound_rom_sha256"], repro_sha)

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc_pending = self.verifier.main(["check-all", "--two-fresh-roots"])
            self.assertEqual(rc_pending, 2)
            cli_pending = json.loads(buf.getvalue())
            self.assertFalse(cli_pending["rc_qualified"])
            self.assertFalse(cli_pending["automated_rc_checks_passed"])
            self.assertEqual(cli_pending["status"], "pending_real_fe8u_base")

            # --allow-pending-holds MUST still exit 2 when automated_rc_checks_passed is False
            # (missing required real FE8U rev-0 base ROM is not a manual-only hold)!
            buf_allow_missing = io.StringIO()
            with contextlib.redirect_stdout(buf_allow_missing):
                rc_allow_missing = self.verifier.main(
                    ["check-all", "--two-fresh-roots", "--allow-pending-holds"]
                )
            self.assertEqual(rc_allow_missing, 2)
            cli_allow_missing = json.loads(buf_allow_missing.getvalue())
            self.assertFalse(cli_allow_missing["automated_rc_checks_passed"])
            self.assertEqual(cli_allow_missing["status"], "pending_real_fe8u_base")

        # Real FE8U tested=True with non-ok status MUST still block RC qualification!
        packaging_real_not_ok = {
            "status": "ok",
            "synthetic_base_package": {"target_rom_sha256": repro_sha, "roundtrip_byte_exact": True},
            "real_fe8u_base_package": {
                "tested": True,
                "status": "error",
                "target_rom_sha256": repro_sha,
            },
        }
        with (
            mock.patch.object(self.verifier, "check_m12_reproducible_build", return_value=repro),
            mock.patch.object(self.verifier, "check_m12_reproducible_build_negative_controls", return_value={}),
            mock.patch.object(
                self.verifier, "check_m12_patch_packaging_and_copyright", return_value=packaging_real_not_ok
            ),
            mock.patch.object(self.verifier, "check_m12_rom_space_and_save_compat", return_value=capacity_ok),
            mock.patch.object(self.verifier, "check_m12_regression_suite", return_value=regression_ok),
        ):
            not_ok_out = self.verifier.check_m12_all(REPO_ROOT, two_fresh_roots=True)
            self.assertFalse(not_ok_out["rc_qualified"])
            self.assertFalse(not_ok_out["automated_rc_checks_passed"])
            self.assertEqual(not_ok_out["status"], "pending_real_fe8u_base")
            self.assertEqual(
                not_ok_out["hold_reasons"],
                ["real_fe8u_base_roundtrip_not_ok", "open_manual_hardware_and_av_ux_criteria"],
            )

        # Even with tested=True AND status=="ok" on a real FE8U base ROM,
        # automated_rc_checks_passed becomes True while rc_qualified stays False
        # with pending_manual_hardware_av_ux hold (and CLI exit 2) until accepted
        # owner-recorded hardware/AV/UX evidence exists for the exact artifact!
        packaging_real_ok = {
            "status": "ok",
            "synthetic_base_package": {"target_rom_sha256": repro_sha, "roundtrip_byte_exact": True},
            "real_fe8u_base_package": {
                "tested": True,
                "status": "ok",
                "target_rom_sha256": repro_sha,
                "target_roundtrip_exact": True,
            },
        }
        with (
            mock.patch.object(self.verifier, "check_m12_reproducible_build", return_value=repro),
            mock.patch.object(self.verifier, "check_m12_reproducible_build_negative_controls", return_value={}),
            mock.patch.object(
                self.verifier, "check_m12_patch_packaging_and_copyright", return_value=packaging_real_ok
            ),
            mock.patch.object(self.verifier, "check_m12_rom_space_and_save_compat", return_value=capacity_ok),
            mock.patch.object(self.verifier, "check_m12_regression_suite", return_value=regression_ok),
        ):
            qual_out = self.verifier.check_m12_all(REPO_ROOT, two_fresh_roots=True)
            self.assertTrue(qual_out["automated_rc_checks_passed"])
            self.assertFalse(qual_out["manual_criteria_verified"])
            self.assertFalse(qual_out["rc_qualified"])
            self.assertEqual(qual_out["status"], "pending_manual_hardware_av_ux")
            self.assertEqual(qual_out["hold_reasons"], ["open_manual_hardware_and_av_ux_criteria"])
            self.assertEqual(
                qual_out["release_qualification_status"],
                self.verifier.RC_RELEASE_QUALIFICATION_STATUS,
            )
            self.assertTrue(qual_out["synthetic_ci_control"]["passed"])

            buf_hold = io.StringIO()
            with contextlib.redirect_stdout(buf_hold):
                rc_hold = self.verifier.main(["check-all", "--two-fresh-roots"])
            self.assertEqual(rc_hold, 2)
            cli_hold = json.loads(buf_hold.getvalue())
            self.assertTrue(cli_hold["automated_rc_checks_passed"])
            self.assertFalse(cli_hold["rc_qualified"])
            self.assertEqual(cli_hold["status"], "pending_manual_hardware_av_ux")

            buf_allow = io.StringIO()
            with contextlib.redirect_stdout(buf_allow):
                rc_allow = self.verifier.main(["check-all", "--two-fresh-roots", "--allow-pending-holds"])
            self.assertEqual(rc_allow, 0)
            cli_allow = json.loads(buf_allow.getvalue())
            self.assertTrue(cli_allow["automated_rc_checks_passed"])
            self.assertFalse(cli_allow["rc_qualified"])
            self.assertEqual(cli_allow["status"], "pending_manual_hardware_av_ux")

    def test_m12_rejects_debug_and_wrong_fingerprint_rom_copied_into_manifest(self) -> None:
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        release_target = (
            self.verifier._with_embedded_build_commit(p_rom.read_bytes(), head_commit)
            if p_rom.is_file()
            else self.verifier._make_synthetic_primary_target(REPO_ROOT, head_commit)
        )
        syn_base, syn_contract = self.verifier.make_synthetic_fe8u_base()
        auth_meta = self.verifier._authoritative_primary_release_metadata(REPO_ROOT, commit=head_commit)
        debug_ident = load_identity(
            REPO_ROOT / "config.mk",
            config_preset="debug",
            abi="aapcs",
            rom_size=None,
            repo_root=REPO_ROOT,
            project="restoration-of-grado",
            project_profile="primary",
        )
        wrong_fp = "0" * 16 if auth_meta["config_fingerprint"] != "0" * 16 else "f" * 16

        cases = (
            (
                "debug_rom",
                self.verifier._with_embedded_metadata_fields(
                    release_target,
                    config_preset="debug",
                    config_fingerprint=debug_ident.config_fingerprint,
                ),
                r"config_preset|config_fingerprint",
            ),
            (
                "wrong_fingerprint_rom",
                self.verifier._with_embedded_metadata_fields(
                    release_target,
                    config_fingerprint=wrong_fp,
                ),
                r"config_fingerprint",
            ),
        )

        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-cfg-id-", dir=build_dir) as tmp:
            td = pathlib.Path(tmp)
            valid_pkg = td / "valid-pkg"
            base_manifest = self.verifier.stage_m12_rc_package(
                syn_base,
                release_target,
                valid_pkg,
                repo_root=REPO_ROOT,
                contract=syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=head_commit,
                expected_metadata=None,
            )

            for label, bad_target, expected_regex in cases:
                with self.subTest(case=label):
                    # 1. Staging with default expected_metadata=None MUST reject independently
                    stage_dir = td / f"stage-{label}"
                    with self.assertRaisesRegex(self.verifier.M12VerificationError, expected_regex):
                        self.verifier.stage_m12_rc_package(
                            syn_base,
                            bad_target,
                            stage_dir,
                            repo_root=REPO_ROOT,
                            contract=syn_contract,
                            base_mode="synthetic-16m-ci-control",
                            commit=head_commit,
                            expected_metadata=None,
                        )
                    self.assertFalse(stage_dir.exists())

                    # 2. Standalone verify_m12_rc_package MUST reject even when metadata is copied verbatim
                    #    into manifest["embedded_metadata"] with matching rendered README and refreshed SHA256SUMS!
                    audit_dir = td / f"audit-{label}"
                    audit_dir.mkdir()
                    bad_patch = bps_patch.create_patch(syn_base, bad_target)
                    bad_patch_sha = patch_release.sha256(bad_patch)
                    bad_target_sha = patch_release.sha256(bad_target)
                    copied_meta = self.verifier._normalize_embedded_metadata(
                        vrh.parse_expansion_metadata(bad_target)
                    )
                    crafted_manifest = {
                        **base_manifest,
                        "patch_size_bytes": len(bad_patch),
                        "patch_sha256": bad_patch_sha,
                        "target_rom_sha256": bad_target_sha,
                        "embedded_metadata": copied_meta,
                    }
                    (audit_dir / self.verifier.RC_PATCH_FILENAME).write_bytes(bad_patch)
                    (audit_dir / "manifest.json").write_bytes(patch_release.canonical_json(crafted_manifest))
                    (audit_dir / "README.md").write_bytes(
                        self.verifier._render_rc_readme(
                            commit=head_commit,
                            base_sha256=patch_release.sha256(syn_base),
                            patch_sha256=bad_patch_sha,
                            target_sha256=bad_target_sha,
                            base_mode="synthetic-16m-ci-control",
                        )
                    )
                    (audit_dir / "NOTICES.md").write_bytes((REPO_ROOT / self.verifier.NOTICES_REL).read_bytes())
                    (audit_dir / "SHA256SUMS.txt").write_bytes(self.verifier._format_sha256sums(audit_dir))

                    with self.assertRaisesRegex(self.verifier.M12VerificationError, expected_regex):
                        self.verifier.verify_m12_rc_package(
                            syn_base, audit_dir, repo_root=REPO_ROOT, contract=syn_contract
                        )

    def test_m12_package_audit_rejects_empty_or_unrelated_readme(self) -> None:
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        target_bytes = (
            self.verifier._with_embedded_build_commit(p_rom.read_bytes(), head_commit)
            if p_rom.is_file()
            else self.verifier._make_synthetic_primary_target(REPO_ROOT, head_commit)
        )
        syn_base, syn_contract = self.verifier.make_synthetic_fe8u_base()

        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-readme-", dir=build_dir) as tmp:
            pkg_dir = pathlib.Path(tmp) / "rc-pkg"
            manifest = self.verifier.stage_m12_rc_package(
                syn_base,
                target_bytes,
                pkg_dir,
                repo_root=REPO_ROOT,
                contract=syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=head_commit,
            )

            # Positive control (Finding 4959232195): packaged README.md MUST include BOTH Option A
            # standalone BPS1 patcher instructions (download-only players, no source checkout) AND
            # Option B explicit fireemblem8-expansion source-checkout prerequisite.
            readme_text = (pkg_dir / "README.md").read_text(encoding="utf-8")
            self.assertIn("Option A", readme_text)
            self.assertIn("no source checkout required", readme_text.lower())
            self.assertIn("Floating IPS / Flips", readme_text)
            self.assertIn("RomPatcher.js", readme_text)
            self.assertIn(manifest["target_rom_sha256"], readme_text)
            self.assertIn("Option B", readme_text)
            self.assertIn("source checkout", readme_text.lower())
            self.assertIn("ModuleNotFoundError", readme_text)
            self.assertIn("scripts/modernize/bps_patch.py apply", readme_text)
            self.assertIn("cd /path/to/fireemblem8-expansion && python3 -m scripts.modernize.bps_patch apply", readme_text)
            self.verifier.verify_m12_rc_package(
                syn_base, pkg_dir, repo_root=REPO_ROOT, contract=syn_contract
            )

            stale_repo_only_readme = (
                "# Restoration of Grado\n"
                "```bash\n"
                "sha256sum -c SHA256SUMS.txt\n"
                "python3 -m scripts.modernize.bps_patch apply \\\n"
                "  --source /path/to/legal-fe8u-rev0.gba \\\n"
                f"  --patch {self.verifier.RC_PATCH_FILENAME} \\\n"
                "  --output /path/to/restoration-of-grado-primary.gba\n"
                "```\n"
            ).encode("utf-8")

            for label, bad_bytes in (
                ("empty", b""),
                ("unrelated", b"# Unrelated Document\nNo patch or source-build instructions here.\n"),
                ("missing_standalone_bps1_instructions", stale_repo_only_readme),
            ):
                with self.subTest(readme=label):
                    (pkg_dir / "README.md").write_bytes(bad_bytes)
                    (pkg_dir / "SHA256SUMS.txt").write_bytes(self.verifier._format_sha256sums(pkg_dir))
                    with self.assertRaisesRegex(
                        self.verifier.M12VerificationError,
                        r"README\.md does not match deterministic RC package README renderer",
                    ):
                        self.verifier.verify_m12_rc_package(
                            syn_base, pkg_dir, repo_root=REPO_ROOT, contract=syn_contract
                        )

    def test_m12_explicit_base_rom_rejects_invalid_inputs_without_fallback(self) -> None:
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-base-neg-", dir=build_dir) as tmp:
            secret_dir = pathlib.Path(tmp) / "private-workstation-secret-dir"
            secret_dir.mkdir()

            missing_path = secret_dir / "missing_fe8u.gba"
            short_corrupt_path = secret_dir / "short_corrupt.gba"
            short_corrupt_path.write_bytes(b"RAW-SECRET-CORRUPT-BYTES" * 16)

            corrupt_16m_bytes = self.verifier.make_synthetic_fe8u_base()[0]
            corrupt_16m_path = secret_dir / "corrupt_16m_rev0.gba"
            corrupt_16m_path.write_bytes(corrupt_16m_bytes)

            wrong_rev_bytes = bytearray(corrupt_16m_bytes)
            wrong_rev_bytes[0xBC] = 1
            wrong_rev_bytes[0xBD] = vrh.compute_checksum(bytes(wrong_rev_bytes))
            wrong_rev_path = secret_dir / "fe8u_rev1.gba"
            wrong_rev_path.write_bytes(bytes(wrong_rev_bytes))

            p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
            if p_rom.is_file():
                rom_arg = p_rom
            else:
                rom_arg = secret_dir / "target.gba"
                rom_arg.write_bytes(self.verifier._make_synthetic_primary_target(REPO_ROOT, head_commit))

            for label, bad_path, expected_regex in (
                ("missing_file", missing_path, r"missing or unreadable"),
                ("wrong_size_corrupt", short_corrupt_path, r"size mismatch"),
                ("corrupt_16m_wrong_sha256", corrupt_16m_path, r"SHA-256/header contract mismatch"),
                ("wrong_revision_16m", wrong_rev_path, r"wrong ROM revision 1"),
            ):
                with self.subTest(case=label):
                    with mock.patch.object(
                        self.verifier,
                        "_discover_optional_real_fe8u_base",
                        side_effect=AssertionError("automatic discovery must never run for explicit --base-rom"),
                    ):
                        with self.assertRaisesRegex(
                            self.verifier.M12VerificationError, expected_regex
                        ) as ctx:
                            self.verifier.check_m12_patch_packaging_and_copyright(
                                REPO_ROOT,
                                primary_rom=rom_arg,
                                explicit_base_rom=bad_path,
                                boot_patched_rom=False,
                            )
                        msg = str(ctx.exception)
                        self.assertIsNone(ctx.exception.__cause__)
                        self.assertNotIn("private-workstation-secret-dir", msg)
                        self.assertNotIn("RAW-SECRET-CORRUPT-BYTES", msg)
                        self.assertNotIn(str(bad_path), msg)

                        with self.assertRaisesRegex(
                            self.verifier.M12VerificationError, expected_regex
                        ):
                            self.verifier.check_m12_all(REPO_ROOT, explicit_base_rom=bad_path)

                        out_buf = io.StringIO()
                        err_buf = io.StringIO()
                        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                            rc = self.verifier.main(
                                [
                                    "check-packaging",
                                    "--primary-rom",
                                    str(rom_arg),
                                    "--base-rom",
                                    str(bad_path),
                                    "--skip-live-boot",
                                ]
                            )
                        self.assertEqual(rc, 1)
                        self.assertEqual(out_buf.getvalue(), "")
                        err_txt = err_buf.getvalue()
                        self.assertRegex(err_txt, r"^ERROR: .*" + expected_regex)
                        self.assertNotIn("Traceback", err_txt)
                        self.assertNotIn("private-workstation-secret-dir", err_txt)
                        self.assertNotIn("RAW-SECRET-CORRUPT-BYTES", err_txt)
                        self.assertNotIn(str(bad_path), err_txt)

    def test_m12_package_audit_rejects_nonempty_bps_metadata(self) -> None:
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        target_bytes = (
            self.verifier._with_embedded_build_commit(p_rom.read_bytes(), head_commit)
            if p_rom.is_file()
            else self.verifier._make_synthetic_primary_target(REPO_ROOT, head_commit)
        )
        syn_base, syn_contract = self.verifier.make_synthetic_fe8u_base()

        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-bps-meta-", dir=build_dir) as tmp:
            pkg_dir = pathlib.Path(tmp) / "rc-pkg"
            manifest = self.verifier.stage_m12_rc_package(
                syn_base,
                target_bytes,
                pkg_dir,
                repo_root=REPO_ROOT,
                contract=syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=head_commit,
            )

            # Craft a valid BPS patch with nonempty metadata whose target bytes are unchanged!
            meta_patch = bps_patch.create_patch(
                syn_base, target_bytes, metadata=b"secret=123 /private/path"
            )
            self.assertEqual(bps_patch.apply_patch(syn_base, meta_patch), target_bytes)

            meta_patch_sha = patch_release.sha256(meta_patch)
            crafted_manifest = {
                **manifest,
                "patch_size_bytes": len(meta_patch),
                "patch_sha256": meta_patch_sha,
            }
            (pkg_dir / self.verifier.RC_PATCH_FILENAME).write_bytes(meta_patch)
            (pkg_dir / "manifest.json").write_bytes(patch_release.canonical_json(crafted_manifest))
            (pkg_dir / "README.md").write_bytes(
                self.verifier._render_rc_readme(
                    commit=head_commit,
                    base_sha256=patch_release.sha256(syn_base),
                    patch_sha256=meta_patch_sha,
                    target_sha256=manifest["target_rom_sha256"],
                    base_mode="synthetic-16m-ci-control",
                )
            )
            (pkg_dir / "SHA256SUMS.txt").write_bytes(self.verifier._format_sha256sums(pkg_dir))

            with self.assertRaisesRegex(
                self.verifier.M12VerificationError, r"nonempty BPS metadata rejected"
            ):
                self.verifier.verify_m12_rc_package(
                    syn_base, pkg_dir, repo_root=REPO_ROOT, contract=syn_contract
                )

    def test_m12_character_ending_pointer_validation_negative_controls(self) -> None:
        table_base = 0x08B50000
        ent_size = self.verifier.CHARACTER_ENDING_ENT_SIZE

        # Exact expected entries pass (0 = Amelia/Duessel paired, 44 = Amelia solo)
        self.assertEqual(
            self.verifier._verify_character_ending_card_pointer(
                table_base + 0 * ent_size, table_base, expected_index=0, direction="CENTRAL"
            ),
            0,
        )
        self.assertEqual(
            self.verifier._verify_character_ending_card_pointer(
                table_base + 44 * ent_size, table_base, expected_index=44, direction="AUTONOMY"
            ),
            44,
        )

        # NULL pointer rejected for both paired and solo directions
        for expected_idx in (0, 44):
            with self.assertRaisesRegex(self.verifier.M12VerificationError, "NULL"):
                self.verifier._verify_character_ending_card_pointer(
                    0, table_base, expected_index=expected_idx, direction="NEG"
                )

        # Misaligned pointers and pointers before table_base rejected
        for bad_ptr in (table_base + 1, table_base + 4, table_base + 44 * ent_size + 2, table_base - ent_size):
            with self.assertRaisesRegex(self.verifier.M12VerificationError, "misaligned"):
                self.verifier._verify_character_ending_card_pointer(
                    bad_ptr, table_base, expected_index=44, direction="NEG"
                )

        # CHARACTER_ENDING_NONE sentinel (index 70) rejected for both paired and solo expectations
        for expected_idx in (0, 44):
            with self.assertRaisesRegex(
                self.verifier.M12VerificationError, "CHARACTER_ENDING_NONE sentinel"
            ):
                self.verifier._verify_character_ending_card_pointer(
                    table_base + 70 * ent_size, table_base, expected_index=expected_idx, direction="NEG"
                )

        # Out-of-bounds index beyond sentinel rejected
        with self.assertRaisesRegex(self.verifier.M12VerificationError, "out of table bounds"):
            self.verifier._verify_character_ending_card_pointer(
                table_base + 71 * ent_size, table_base, expected_index=44, direction="NEG"
            )

        # Wrong card indices rejected
        for got_idx, expected_idx in ((0, 44), (44, 0), (45, 44), (1, 0)):
            with self.assertRaisesRegex(
                self.verifier.M12VerificationError, "unexpected character-ending card index"
            ):
                self.verifier._verify_character_ending_card_pointer(
                    table_base + got_idx * ent_size,
                    table_base,
                    expected_index=expected_idx,
                    direction="NEG",
                )

    def test_m12_cli_base_rom_errors_sanitize_stderr_without_traceback(self) -> None:
        verifier_script = str(REPO_ROOT / "examples/restoration-of-grado/m12/verify_m12_slice.py")
        missing_path = "/tmp/secret-private-dir-4946876406/missing.gba"

        for subcmd in (
            ["check-packaging", "--base-rom", missing_path, "--skip-live-boot"],
            ["check-all", "--base-rom", missing_path],
        ):
            with self.subTest(cmd=subcmd[0], case="missing"):
                cp = subprocess.run(
                    [sys.executable, verifier_script, *subcmd],
                    cwd=REPO_ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(cp.returncode, 1)
                self.assertEqual(cp.stdout, "")
                self.assertTrue(cp.stderr.startswith("ERROR: "), cp.stderr)
                self.assertIn("missing or unreadable", cp.stderr)
                self.assertNotIn("Traceback", cp.stderr)
                self.assertNotIn("secret-private-dir-4946876406", cp.stdout)
                self.assertNotIn("secret-private-dir-4946876406", cp.stderr)

        if hasattr(os, "geteuid") and os.geteuid() != 0:
            build_dir = REPO_ROOT / "build"
            build_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="grado-m12-cli-unreadable-", dir=build_dir) as tmp:
                priv_dir = pathlib.Path(tmp) / "secret-private-dir-4946876406"
                priv_dir.mkdir()
                unreadable_file = priv_dir / "unreadable_fe8u.gba"
                with open(unreadable_file, "wb") as fh:
                    fh.truncate(patch_release.FE8U_REV0.size)
                os.chmod(unreadable_file, 0)
                try:
                    cp = subprocess.run(
                        [
                            sys.executable,
                            verifier_script,
                            "check-packaging",
                            "--base-rom",
                            str(unreadable_file),
                            "--skip-live-boot",
                        ],
                        cwd=REPO_ROOT,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                finally:
                    os.chmod(unreadable_file, 0o600)
                self.assertEqual(cp.returncode, 1)
                self.assertEqual(cp.stdout, "")
                self.assertTrue(cp.stderr.startswith("ERROR: "), cp.stderr)
                self.assertIn("could not be read", cp.stderr)
                self.assertNotIn("Traceback", cp.stderr)
                self.assertNotIn("secret-private-dir-4946876406", cp.stdout)
                self.assertNotIn("secret-private-dir-4946876406", cp.stderr)

    def test_m12_package_audit_rejects_bps_size_mismatch_before_apply(self) -> None:
        """Finding 4947543313: oversized TargetCopy bomb (1 GiB) and wrong source_size MUST be
        rejected in _verify_bps_header instantaneously BEFORE bps_patch.apply_patch runs."""
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        target_bytes = (
            self.verifier._with_embedded_build_commit(p_rom.read_bytes(), head_commit)
            if p_rom.is_file()
            else self.verifier._make_synthetic_primary_target(REPO_ROOT, head_commit)
        )
        syn_base, syn_contract = self.verifier.make_synthetic_fe8u_base()
        base_crc = bps_patch.crc32(syn_base)

        bomb_bps = self.verifier._make_crafted_bps_patch(len(syn_base), 1 << 30, base_crc)
        wrong_src_bps = self.verifier._make_crafted_bps_patch(
            len(syn_base) - 1, self.verifier.RC_ROM_SIZE_BYTES, base_crc
        )
        self.assertLess(len(bomb_bps), 64)
        self.assertLess(len(wrong_src_bps), 64)

        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-bps-bomb-", dir=build_dir) as tmp:
            pkg_dir = pathlib.Path(tmp) / "rc-pkg"
            manifest = self.verifier.stage_m12_rc_package(
                syn_base,
                target_bytes,
                pkg_dir,
                repo_root=REPO_ROOT,
                contract=syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=head_commit,
            )

            for label, bad_bps, expected_regex in (
                ("target_1gib_targetcopy_bomb", bomb_bps, r"BPS header target_size=1073741824"),
                ("wrong_source_size", wrong_src_bps, r"BPS header source_size=16777215"),
            ):
                with self.subTest(case=label):
                    bad_sha = patch_release.sha256(bad_bps)
                    crafted_manifest = {
                        **manifest,
                        "patch_size_bytes": len(bad_bps),
                        "patch_sha256": bad_sha,
                    }
                    (pkg_dir / self.verifier.RC_PATCH_FILENAME).write_bytes(bad_bps)
                    (pkg_dir / "manifest.json").write_bytes(patch_release.canonical_json(crafted_manifest))
                    (pkg_dir / "README.md").write_bytes(
                        self.verifier._render_rc_readme(
                            commit=head_commit,
                            base_sha256=patch_release.sha256(syn_base),
                            patch_sha256=bad_sha,
                            target_sha256=manifest["target_rom_sha256"],
                            base_mode="synthetic-16m-ci-control",
                        )
                    )
                    (pkg_dir / "SHA256SUMS.txt").write_bytes(self.verifier._format_sha256sums(pkg_dir))

                    t0 = time.monotonic()
                    with mock.patch.object(
                        bps_patch,
                        "apply_patch",
                        side_effect=AssertionError("apply_patch must never be called on mismatched BPS header sizes"),
                    ):
                        with self.assertRaisesRegex(self.verifier.M12VerificationError, expected_regex):
                            self.verifier.verify_m12_rc_package(
                                syn_base, pkg_dir, repo_root=REPO_ROOT, contract=syn_contract
                            )
                    self.assertLess(time.monotonic() - t0, 2.0)

    def test_m12_elf_pt_load_binding_rejects_unchanged_header_0xb3_tamper(self) -> None:
        """Finding 4947543423: bytes [0xB2, 0xBC) are never rewritten by finalize_rom_header.py and
        MUST match ELF PT_LOAD verbatim even when the GBA header checksum at 0xBD is recomputed."""
        base_buf = bytes(range(0x100))
        # Bytes rewritten by finalize_rom_header.py ([0xA0, 0xB2) and [0xBC, 0xBE)) may differ from ELF
        finalized_buf = bytearray(base_buf)
        for off in (*range(0xA0, 0xB2), 0xBC, 0xBD):
            finalized_buf[off] ^= 0xFF
        self.assertTrue(
            self.verifier._slices_match_outside_finalized_header(bytes(finalized_buf), base_buf, rom_offset=0)
        )
        # EVERY unchanged byte in [0xB2, 0xBC) MUST fail ELF-to-ROM binding!
        for off in range(0xB2, 0xBC):
            bad_buf = bytearray(finalized_buf)
            bad_buf[off] ^= 0x01
            self.assertFalse(
                self.verifier._slices_match_outside_finalized_header(bytes(bad_buf), base_buf, rom_offset=0),
                f"offset 0x{off:02X} unexpectedly exempted from ELF-to-ROM comparison",
            )

        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        p_elf = REPO_ROOT / self.verifier.PRIMARY_ELF_REL
        if not (p_rom.is_file() and p_elf.is_file()):
            if _require_artifacts_enabled():
                self.fail("GRADO_M12_REQUIRE_ARTIFACTS=1 requires built primary ROM and ELF")
            return

        readelf = shutil.which("arm-none-eabi-readelf") or shutil.which("readelf")
        objcopy = shutil.which("arm-none-eabi-objcopy") or shutil.which("objcopy")
        self.assertIsNotNone(readelf)
        self.assertIsNotNone(objcopy)

        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-hdr-b3-", dir=build_dir) as tmp:
            mut_rom = pathlib.Path(tmp) / "mutated_0xb3.gba"
            data = bytearray(p_rom.read_bytes())
            data[0xB3] ^= 0x01
            data[vrh.HEADER_CHECKSUM_OFFSET] = vrh.compute_checksum(bytes(data))
            mut_rom.write_bytes(bytes(data))

            # verify_rom_header still passes because checksum was recomputed and title/fixed_byte are intact
            vrh.verify_rom_header(
                mut_rom,
                expected_size=self.verifier.RC_ROM_SIZE_BYTES,
                expected_title=self.verifier.RC_ROM_TITLE,
            )
            # ELF PT_LOAD binding MUST reject the 0xB3 drift!
            with self.assertRaisesRegex(self.verifier.M12VerificationError, "disagrees with ELF"):
                self.verifier._verify_elf_pt_load_rom_binding(
                    mut_rom, p_elf, readelf=readelf, objcopy=objcopy, repo_root=REPO_ROOT
                )

    def test_m12_rejects_contradictory_header_revision_vs_embedded_metadata(self) -> None:
        """Finding 4947543506: checksum-valid ROM header revision 1 with embedded metadata
        declaring rom_revision=0 MUST be rejected by staging, package audit, reproducibility,
        and capacity/save checks."""
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        p_elf = REPO_ROOT / self.verifier.PRIMARY_ELF_REL
        r_rom = REPO_ROOT / self.verifier.REFERENCE_ROM_REL
        r_elf = REPO_ROOT / self.verifier.REFERENCE_ELF_REL
        base_target = (
            self.verifier._with_embedded_build_commit(p_rom.read_bytes(), head_commit)
            if p_rom.is_file()
            else self.verifier._make_synthetic_primary_target(REPO_ROOT, head_commit)
        )
        rev1_target = self.verifier._with_rom_header_revision(base_target, 1)
        # Confirm header checksum is valid and embedded metadata still says rom_revision == 0!
        rev1_hdr = patch_release._header(rev1_target)
        self.assertEqual(rev1_hdr["revision"], 1)
        self.assertEqual(rev1_hdr["checksum"], rev1_hdr["computed_checksum"])
        self.assertEqual(vrh.parse_expansion_metadata(rev1_target)["rom_revision"], 0)

        syn_base, syn_contract = self.verifier.make_synthetic_fe8u_base()
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-rev1-", dir=build_dir) as tmp:
            td = pathlib.Path(tmp)

            # 1. stage_m12_rc_package MUST reject it (even with expected_metadata=None)
            stage_dir = td / "stage-rev1"
            with self.assertRaisesRegex(self.verifier.M12VerificationError, "GBA header mismatch"):
                self.verifier.stage_m12_rc_package(
                    syn_base,
                    rev1_target,
                    stage_dir,
                    repo_root=REPO_ROOT,
                    contract=syn_contract,
                    base_mode="synthetic-16m-ci-control",
                    commit=head_commit,
                    expected_metadata=None,
                )
            self.assertFalse(stage_dir.exists())

            # 2. Standalone verify_m12_rc_package MUST reject it even with crafted matching manifest/README/SHA256SUMS
            valid_pkg = td / "valid-pkg"
            base_manifest = self.verifier.stage_m12_rc_package(
                syn_base,
                base_target,
                valid_pkg,
                repo_root=REPO_ROOT,
                contract=syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=head_commit,
            )
            audit_dir = td / "audit-rev1"
            shutil.copytree(valid_pkg, audit_dir)
            rev1_patch = bps_patch.create_patch(syn_base, rev1_target)
            rev1_patch_sha = patch_release.sha256(rev1_patch)
            rev1_target_sha = patch_release.sha256(rev1_target)
            rev1_manifest = {
                **base_manifest,
                "patch_size_bytes": len(rev1_patch),
                "patch_sha256": rev1_patch_sha,
                "target_rom_sha256": rev1_target_sha,
            }
            (audit_dir / self.verifier.RC_PATCH_FILENAME).write_bytes(rev1_patch)
            (audit_dir / "manifest.json").write_bytes(patch_release.canonical_json(rev1_manifest))
            (audit_dir / "README.md").write_bytes(
                self.verifier._render_rc_readme(
                    commit=head_commit,
                    base_sha256=patch_release.sha256(syn_base),
                    patch_sha256=rev1_patch_sha,
                    target_sha256=rev1_target_sha,
                    base_mode="synthetic-16m-ci-control",
                )
            )
            (audit_dir / "SHA256SUMS.txt").write_bytes(self.verifier._format_sha256sums(audit_dir))
            with self.assertRaisesRegex(self.verifier.M12VerificationError, "reconstructed ROM header invalid"):
                self.verifier.verify_m12_rc_package(
                    syn_base, audit_dir, repo_root=REPO_ROOT, contract=syn_contract
                )

            # 3 & 4. Reproducibility check AND capacity/save audit MUST also reject header revision 1!
            if p_rom.is_file() and p_elf.is_file():
                real_rev1 = self.verifier._with_rom_header_revision(p_rom.read_bytes(), 1)
                rev1_a = td / "rev1_a.gba"
                rev1_b = td / "rev1_b.gba"
                rev1_a.write_bytes(real_rev1)
                rev1_b.write_bytes(real_rev1)
                with self.assertRaisesRegex(self.verifier.M12VerificationError, r"ROM revision 1 != expected 0"):
                    self.verifier.check_m12_reproducible_build(
                        REPO_ROOT, rom_a=rev1_a, elf_a=p_elf, rom_b=rev1_b, elf_b=p_elf
                    )
                if r_rom.is_file() and r_elf.is_file():
                    with self.assertRaisesRegex(self.verifier.M12VerificationError, r"ROM revision 1 != expected 0"):
                        self.verifier.check_m12_rom_space_and_save_compat(
                            REPO_ROOT,
                            primary_rom=rev1_a,
                            primary_elf=p_elf,
                            reference_rom=r_rom,
                            reference_elf=r_elf,
                            run_live_sram_on_patched_rom=False,
                        )

    def test_m12_package_audit_rejects_tampered_beta_manual_criteria(self) -> None:
        """Finding 4956937156: verify_m12_rc_package MUST reject manifests tampered to claim
        recorded_by_owner=True, erase/omit open_manual_criteria, coerce non-bool ints, or alter
        manual-boundary metadata even after refreshing SHA256SUMS.txt."""
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        target_bytes = (
            self.verifier._with_embedded_build_commit(p_rom.read_bytes(), head_commit)
            if p_rom.is_file()
            else self.verifier._make_synthetic_primary_target(REPO_ROOT, head_commit)
        )
        syn_base, syn_contract = self.verifier.make_synthetic_fe8u_base()
        expected_criteria = list(self.verifier.EXPECTED_OPEN_MANUAL_CRITERIA)

        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-bm-tamper-", dir=build_dir) as tmp:
            pkg_dir = pathlib.Path(tmp) / "rc-pkg"
            manifest = self.verifier.stage_m12_rc_package(
                syn_base,
                target_bytes,
                pkg_dir,
                repo_root=REPO_ROOT,
                contract=syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=head_commit,
            )

            tamper_cases = (
                ("recorded_by_owner_true", {"recorded_by_owner": True}, r"recorded_by_owner=True != False"),
                ("recorded_by_owner_int_zero", {"recorded_by_owner": 0}, r"recorded_by_owner=0 != False"),
                ("bypassed_int_zero", {"bypassed": 0}, r"bypassed=0 != False"),
                ("open_manual_criteria_empty", {"open_manual_criteria": []}, r"open_manual_criteria"),
                (
                    "open_manual_criteria_omit_av_ux",
                    {"open_manual_criteria": [expected_criteria[0]]},
                    r"open_manual_criteria",
                ),
                (
                    "open_manual_criteria_omit_hardware",
                    {"open_manual_criteria": [expected_criteria[1]]},
                    r"open_manual_criteria",
                ),
                ("lqa_authority_tampered", {"lqa_authority": "human-native-lqa"}, r"lqa_authority"),
                ("waiting_label_cleared", {"waiting_label": ""}, r"waiting_label"),
                ("unexpected_extra_key", {"extra_approval": True}, r"keys mismatch"),
            )

            for label, patch_fields, expected_regex in tamper_cases:
                with self.subTest(case=label):
                    bad_manifest = {
                        **manifest,
                        "beta_manual_criteria_status": {
                            **manifest["beta_manual_criteria_status"],
                            **patch_fields,
                        },
                    }
                    (pkg_dir / "manifest.json").write_bytes(patch_release.canonical_json(bad_manifest))
                    (pkg_dir / "SHA256SUMS.txt").write_bytes(self.verifier._format_sha256sums(pkg_dir))
                    with self.assertRaisesRegex(self.verifier.M12VerificationError, expected_regex):
                        self.verifier.verify_m12_rc_package(
                            syn_base, pkg_dir, repo_root=REPO_ROOT, contract=syn_contract
                        )

            # Restoring the untampered manifest + SHA256SUMS.txt passes audit cleanly
            (pkg_dir / "manifest.json").write_bytes(patch_release.canonical_json(manifest))
            (pkg_dir / "SHA256SUMS.txt").write_bytes(self.verifier._format_sha256sums(pkg_dir))
            verified_manifest, _ = self.verifier.verify_m12_rc_package(
                syn_base, pkg_dir, repo_root=REPO_ROOT, contract=syn_contract
            )
            self.assertIs(verified_manifest["beta_manual_criteria_status"]["recorded_by_owner"], False)
            self.assertEqual(
                verified_manifest["beta_manual_criteria_status"]["open_manual_criteria"],
                expected_criteria,
            )

    def test_m12_regression_suite_requires_default_reference_artifacts(self) -> None:
        """Finding 4956937202: check_m12_regression_suite MUST unconditionally require BOTH
        resolved reference ROM and ELF files even with default arguments (no overrides) so
        standalone check-regression can never silently skip check_m10_profiles_and_budgets."""
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-ref-req-", dir=build_dir) as tmp:
            fake_repo = pathlib.Path(tmp) / "repo"
            p_rom = fake_repo / self.verifier.PRIMARY_ROM_REL
            p_elf = fake_repo / self.verifier.PRIMARY_ELF_REL
            r_rom = fake_repo / self.verifier.REFERENCE_ROM_REL
            r_elf = fake_repo / self.verifier.REFERENCE_ELF_REL

            p_rom.parent.mkdir(parents=True, exist_ok=True)
            p_rom.write_bytes(b"primary-rom-placeholder")
            p_elf.write_bytes(b"primary-elf-placeholder")

            # 1. Both default reference ROM and ELF missing (default arguments)
            with self.assertRaisesRegex(
                self.verifier.M12VerificationError, "missing built reference ROM or ELF for M12 regression"
            ):
                self.verifier.check_m12_regression_suite(fake_repo)

            # 2. Explicit primary overrides + default reference paths still missing
            with self.assertRaisesRegex(
                self.verifier.M12VerificationError, "missing built reference ROM or ELF for M12 regression"
            ):
                self.verifier.check_m12_regression_suite(
                    fake_repo, primary_rom=p_rom, primary_elf=p_elf
                )

            # 3. Only default reference ROM present (reference ELF missing)
            r_rom.parent.mkdir(parents=True, exist_ok=True)
            r_rom.write_bytes(b"ref-rom-placeholder")
            with self.assertRaisesRegex(
                self.verifier.M12VerificationError, "missing built reference ROM or ELF for M12 regression"
            ):
                self.verifier.check_m12_regression_suite(fake_repo)

            # 4. Only default reference ELF present (reference ROM missing)
            r_rom.unlink()
            r_elf.write_bytes(b"ref-elf-placeholder")
            with self.assertRaisesRegex(
                self.verifier.M12VerificationError, "missing built reference ROM or ELF for M12 regression"
            ):
                self.verifier.check_m12_regression_suite(fake_repo)

            # 5. Standalone CLI check-regression against fake_repo fails closed with exit 1
            out_buf = io.StringIO()
            err_buf = io.StringIO()
            with (
                mock.patch.object(self.verifier, "REPO_ROOT", fake_repo),
                contextlib.redirect_stdout(out_buf),
                contextlib.redirect_stderr(err_buf),
            ):
                rc = self.verifier.main(["check-regression"])
            self.assertEqual(rc, 1)
            self.assertEqual(out_buf.getvalue(), "")
            self.assertRegex(err_buf.getvalue(), r"^ERROR: missing built reference ROM or ELF for M12 regression")

    def test_m12_live_sram_rejection_fails_on_partial_load_fixtures(self) -> None:
        """Finding 4957148840: both out_of_epoch2 and corrupt_multibit_direction rejection checks
        MUST fail with M12VerificationError on partial-load fixtures where gold was cleared to 0
        yet chapterIndex, turn, permanent flags, blue units, gameplay proc, or missing/compatible
        engine rejection state leaked."""
        ep2_mask = self.verifier._perm_flag_mask((166, 181))
        cor_mask = self.verifier._perm_flag_mask((166, 167, 181))

        clean_ep2 = {
            "chapter_index": 0,
            "turn": 0,
            "gold": 0,
            "perm_flags": 0,
            "blue_unit_char_ptr": 0,
            "bmap_main_active": False,
            "save_compat_menu_observed": True,
            "save_compat_menu_last_state": self.verifier.SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE,
            "save_menu_active": False,
            "save_menu_ever_active": False,
            "refusal_popup_msg_ids": [],
        }
        clean_cor = {
            "chapter_index": 0,
            "turn": 0,
            "gold": 0,
            "perm_flags": 0,
            "blue_unit_char_ptr": 0,
            "bmap_main_active": False,
            "save_compat_menu_observed": False,
            "save_compat_menu_last_state": self.verifier.SAVE_COMPAT_STATE_EMPTY,
            "save_menu_active": True,
            "save_menu_ever_active": True,
            "refusal_popup_msg_ids": [self.verifier.MSG_SAVE_COMPAT_UNKNOWN],
        }

        # Clean baselines pass
        ok_ep2 = self.verifier._validate_live_sram_rejection(
            clean_ep2,
            label="unit-ep2",
            forbidden_chapter=16,
            forbidden_gold=22222,
            forbidden_turn=4,
            forbidden_perm_flag_mask=ep2_mask,
            expected_compat_state=self.verifier.SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE,
        )
        self.assertTrue(ok_ep2["rejected"])
        ok_cor = self.verifier._validate_live_sram_rejection(
            clean_cor,
            label="unit-cor",
            forbidden_chapter=19,
            forbidden_gold=33333,
            forbidden_turn=5,
            forbidden_perm_flag_mask=cor_mask,
            expected_refusal_popup_msg_id=self.verifier.MSG_SAVE_COMPAT_UNKNOWN,
            require_save_menu_active=True,
        )
        self.assertTrue(ok_cor["rejected"])

        # Partial-load fixtures (gold == 0!) MUST fail out_of_epoch2
        ep2_failures = (
            ("gold0_chapter16_restored", {"chapter_index": 16}, r"chapterIndex was installed"),
            ("gold0_turn4_restored", {"turn": 4}, r"chapterTurnNumber was installed"),
            ("gold0_flag166_installed", {"perm_flags": self.verifier._perm_flag_mask((166,))}, r"permanent flags were installed"),
            ("gold0_flag181_installed", {"perm_flags": self.verifier._perm_flag_mask((181,))}, r"permanent flags were installed"),
            ("gold0_unrelated_flag_installed", {"perm_flags": 1}, r"unexpected permanent flags"),
            ("gold0_blue_unit_installed", {"blue_unit_char_ptr": 0x08994DAC}, r"blue unit was installed"),
            ("gold0_bmap_main_active", {"bmap_main_active": True}, r"gProc_BMapMain became active"),
            ("compat_menu_not_observed", {"save_compat_menu_observed": False}, r"SaveCompatMenu gate was not observed"),
            (
                "compat_state_reported_current",
                {"save_compat_menu_last_state": self.verifier.SAVE_COMPAT_STATE_CURRENT},
                r"SAVE_COMPAT_CURRENT",
            ),
            (
                "compat_state_reported_empty",
                {"save_compat_menu_last_state": self.verifier.SAVE_COMPAT_STATE_EMPTY},
                r"unexpected SaveCompatState",
            ),
            ("save_menu_entered", {"save_menu_active": True}, r"ProcScr_SaveMenu became active"),
            ("save_menu_ever_entered", {"save_menu_ever_active": True}, r"ProcScr_SaveMenu became active"),
            ("gold_leaked", {"gold": 22222}, r"partyGoldAmount was installed"),
        )
        for case_name, patch_fields, expected_regex in ep2_failures:
            with self.subTest(control="out_of_epoch2", case=case_name):
                with self.assertRaisesRegex(self.verifier.M12VerificationError, expected_regex):
                    self.verifier._validate_live_sram_rejection(
                        {**clean_ep2, **patch_fields},
                        label="unit-ep2",
                        forbidden_chapter=16,
                        forbidden_gold=22222,
                        forbidden_turn=4,
                        forbidden_perm_flag_mask=ep2_mask,
                        expected_compat_state=self.verifier.SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE,
                    )

        # Partial-load fixtures (gold == 0!) MUST fail corrupt_multibit_direction
        cor_failures = (
            ("gold0_chapter19_restored", {"chapter_index": 19}, r"chapterIndex was installed"),
            ("gold0_turn5_restored", {"turn": 5}, r"chapterTurnNumber was installed"),
            ("gold0_flag166_installed", {"perm_flags": self.verifier._perm_flag_mask((166,))}, r"permanent flags were installed"),
            ("gold0_flag167_installed", {"perm_flags": self.verifier._perm_flag_mask((167,))}, r"permanent flags were installed"),
            ("gold0_both_dir_flags_installed", {"perm_flags": self.verifier._perm_flag_mask((166, 167))}, r"permanent flags were installed"),
            ("gold0_blue_unit_installed", {"blue_unit_char_ptr": 0x08994DAC}, r"blue unit was installed"),
            ("gold0_bmap_main_active", {"bmap_main_active": True}, r"gProc_BMapMain became active"),
            ("refusal_popup_missing", {"refusal_popup_msg_ids": []}, r"refusal popup"),
            ("refusal_popup_wrong_msgid", {"refusal_popup_msg_ids": [0x0892]}, r"refusal popup"),
            ("save_menu_not_active", {"save_menu_active": False}, r"ProcScr_SaveMenu did not remain active"),
            (
                "compat_state_reported_current",
                {"save_compat_menu_last_state": self.verifier.SAVE_COMPAT_STATE_CURRENT},
                r"SAVE_COMPAT_CURRENT",
            ),
            ("unexpected_compat_gate", {"save_compat_menu_observed": True}, r"unexpected SaveCompatMenu gate"),
            ("gold_leaked", {"gold": 33333}, r"partyGoldAmount was installed"),
        )
        for case_name, patch_fields, expected_regex in cor_failures:
            with self.subTest(control="corrupt_multibit_direction", case=case_name):
                with self.assertRaisesRegex(self.verifier.M12VerificationError, expected_regex):
                    self.verifier._validate_live_sram_rejection(
                        {**clean_cor, **patch_fields},
                        label="unit-cor",
                        forbidden_chapter=19,
                        forbidden_gold=33333,
                        forbidden_turn=5,
                        forbidden_perm_flag_mask=cor_mask,
                        expected_refusal_popup_msg_id=self.verifier.MSG_SAVE_COMPAT_UNKNOWN,
                        require_save_menu_active=True,
                    )

        # End-to-end _run_live_sram_compat_on_rom harness with mocked capture returning partial-load probes
        playtest_dir = REPO_ROOT / "tools/gba-playtest"
        if str(playtest_dir) not in sys.path:
            sys.path.insert(0, str(playtest_dir))
        import gba_playtest  # type: ignore[import-not-found]
        import probe_bindings  # type: ignore[import-not-found]

        proc_size = self.verifier.PROC_STRUCT_SIZE
        proc_count = 4
        perm_base = 0x03005250
        sym_table = {
            "sProcArray": (0x02038314, proc_count * proc_size),
            "gProcScr_SaveCompatMenu": (0x089EDA44, 0xB8),
            "ProcScr_SaveMenu": (0x089EE014, 0x2F0),
            "gProcScr_Savemenu_0": (0x089EDED4, 0x30),
            "gProc_BMapMain": (0x0861A184, 0x248),
        }

        class _FakeResolver:
            def __init__(self, _elf: pathlib.Path) -> None:
                pass

            def __call__(self, sym: str) -> tuple[int, int]:
                return sym_table[sym]

        def _make_cp(
            name: str,
            *,
            compat_active: int = 0,
            compat_last: int = 0,
            gold: int = 0,
            chapter: int = 0,
            turn: int = 0,
            perm_flags_int: int = 0,
            unit0: int = 0,
            scripts: Sequence[int] = (),
            popup_msg_ids: Mapping[int, int] | None = None,
        ) -> dict[str, object]:
            popup_msg_ids = popup_msg_ids or {}
            probes_out: list[dict[str, object]] = [
                {"address": "gSaveCompatMenuActive", "size": 1, "value": f"0x{compat_active:02x}"},
                {"address": "gSaveCompatMenuLastState", "size": 1, "value": f"0x{compat_last:02x}"},
                {"address": "gPlaySt+0x08", "size": 4, "value": f"0x{gold:08x}"},
                {"address": "gPlaySt+0x0E", "size": 1, "value": f"0x{chapter:02x}"},
                {"address": "gPlaySt+0x10", "size": 2, "value": f"0x{turn:04x}"},
                {"address": "gUnitArrayBlue", "size": 4, "value": f"0x{unit0:08x}"},
            ]
            pf_bytes = perm_flags_int.to_bytes(self.verifier.PERMANENT_FLAG_BITS_SIZE, "little")
            for b, bv in enumerate(pf_bytes):
                probes_out.append({"address": f"0x{perm_base + b:08x}", "size": 1, "value": f"0x{bv:02x}"})
            for i in range(proc_count):
                sc = scripts[i] if i < len(scripts) else 0
                probes_out.append({"address": f"sProcArray+0x{i * proc_size:x}", "size": 4, "value": f"0x{sc:08x}"})
                probes_out.append(
                    {
                        "address": f"sProcArray+0x{i * proc_size + self.verifier.SAVEMENU_POPUP_MSG_ID_OFFSET:x}",
                        "size": 4,
                        "value": f"0x{popup_msg_ids.get(i, 0):08x}",
                    }
                )
            return {"name": name, "probes": probes_out}

        def _baseline_captures() -> dict[str, dict[str, object]]:
            return {
                "m12-sram-valid-ch16": {
                    "checkpoints": [
                        _make_cp("gate", scripts=[sym_table["ProcScr_SaveMenu"][0]]),
                        _make_cp(
                            "final",
                            gold=32800,
                            chapter=17,
                            turn=3,
                            perm_flags_int=self.verifier._perm_flag_mask((166, 181, 220)),
                            unit0=0x08994DAC,
                            scripts=[sym_table["gProc_BMapMain"][0]],
                        ),
                    ]
                },
                "m12-sram-neg-epoch2": {
                    "checkpoints": [
                        _make_cp(
                            "gate",
                            compat_active=1,
                            compat_last=self.verifier.SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE,
                            scripts=[sym_table["gProcScr_SaveCompatMenu"][0]],
                        ),
                        _make_cp(
                            "final",
                            compat_active=0,
                            compat_last=self.verifier.SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE,
                        ),
                    ]
                },
                "m12-sram-neg-multibit": {
                    "checkpoints": [
                        _make_cp("gate", scripts=[sym_table["ProcScr_SaveMenu"][0]]),
                        _make_cp(
                            "final",
                            scripts=[sym_table["ProcScr_SaveMenu"][0], sym_table["gProcScr_Savemenu_0"][0]],
                            popup_msg_ids={1: self.verifier.MSG_SAVE_COMPAT_UNKNOWN},
                        ),
                    ]
                },
            }

        def _run_with_captures(captures: dict[str, dict[str, object]]) -> dict[str, object]:
            with (
                mock.patch.object(probe_bindings, "ElfSymbolResolver", _FakeResolver),
                mock.patch.object(probe_bindings, "resolve_elf_symbol_address", return_value=perm_base),
                mock.patch.object(
                    gba_playtest,
                    "load_scenario",
                    side_effect=lambda sp, symbol_resolver=None: json.loads(pathlib.Path(sp).read_text(encoding="utf-8")),
                ),
                mock.patch.object(
                    gba_playtest,
                    "capture",
                    side_effect=lambda _rom, scen, sram_image=None: captures[scen["name"]],
                ),
            ):
                return self.verifier._run_live_sram_compat_on_rom(
                    REPO_ROOT / "fake.gba", REPO_ROOT / "fake.elf", REPO_ROOT
                )

        # Clean baseline passes end-to-end
        res_ok = _run_with_captures(_baseline_captures())
        self.assertTrue(res_ok["valid_epoch256_suspend_resume"]["loaded_cleanly"])
        self.assertTrue(res_ok["out_of_epoch2_fail_closed"]["rejected"])
        self.assertTrue(res_ok["corrupt_multibit_direction_fail_closed"]["rejected"])

        # Partial-load regressions on BOTH negative controls MUST raise M12VerificationError!
        e2e_partial_cases = (
            (
                "epoch2_gold0_chapter16_turn4",
                "m12-sram-neg-epoch2",
                [
                    _make_cp(
                        "gate",
                        compat_active=1,
                        compat_last=self.verifier.SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE,
                        scripts=[sym_table["gProcScr_SaveCompatMenu"][0]],
                    ),
                    _make_cp(
                        "final",
                        compat_last=self.verifier.SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE,
                        gold=0,
                        chapter=16,
                        turn=4,
                    ),
                ],
                r"chapterIndex was installed",
            ),
            (
                "epoch2_gold0_perm_flag166_and_unit",
                "m12-sram-neg-epoch2",
                [
                    _make_cp(
                        "gate",
                        compat_active=1,
                        compat_last=self.verifier.SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE,
                        scripts=[sym_table["gProcScr_SaveCompatMenu"][0]],
                    ),
                    _make_cp(
                        "final",
                        compat_last=self.verifier.SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE,
                        gold=0,
                        perm_flags_int=self.verifier._perm_flag_mask((166,)),
                        unit0=0x08994DAC,
                    ),
                ],
                r"permanent flags were installed",
            ),
            (
                "epoch2_no_rejection_gate_observed",
                "m12-sram-neg-epoch2",
                [_make_cp("gate"), _make_cp("final", gold=0)],
                r"SaveCompatMenu gate was not observed",
            ),
            (
                "multibit_gold0_chapter19_turn5",
                "m12-sram-neg-multibit",
                [
                    _make_cp("gate", scripts=[sym_table["ProcScr_SaveMenu"][0]]),
                    _make_cp(
                        "final",
                        gold=0,
                        chapter=19,
                        turn=5,
                        scripts=[sym_table["ProcScr_SaveMenu"][0], sym_table["gProcScr_Savemenu_0"][0]],
                        popup_msg_ids={1: self.verifier.MSG_SAVE_COMPAT_UNKNOWN},
                    ),
                ],
                r"chapterIndex was installed",
            ),
            (
                "multibit_gold0_blue_unit_installed",
                "m12-sram-neg-multibit",
                [
                    _make_cp("gate", scripts=[sym_table["ProcScr_SaveMenu"][0]]),
                    _make_cp(
                        "final",
                        gold=0,
                        unit0=0x08994DAC,
                        scripts=[sym_table["ProcScr_SaveMenu"][0], sym_table["gProcScr_Savemenu_0"][0]],
                        popup_msg_ids={1: self.verifier.MSG_SAVE_COMPAT_UNKNOWN},
                    ),
                ],
                r"blue unit was installed",
            ),
            (
                "multibit_missing_refusal_popup",
                "m12-sram-neg-multibit",
                [
                    _make_cp("gate", scripts=[sym_table["ProcScr_SaveMenu"][0]]),
                    _make_cp("final", gold=0, scripts=[sym_table["ProcScr_SaveMenu"][0]]),
                ],
                r"refusal popup",
            ),
            (
                "valid_missing_flag220_or_blue_unit",
                "m12-sram-valid-ch16",
                [
                    _make_cp("gate", scripts=[sym_table["ProcScr_SaveMenu"][0]]),
                    _make_cp(
                        "final",
                        gold=32800,
                        chapter=17,
                        turn=3,
                        perm_flags_int=self.verifier._perm_flag_mask((166, 181)),
                        unit0=0x08994DAC,
                        scripts=[sym_table["gProc_BMapMain"][0]],
                    ),
                ],
                r"expected permanent flags not restored",
            ),
        )
        for case_name, target_scen, bad_cps, expected_regex in e2e_partial_cases:
            with self.subTest(e2e_case=case_name):
                caps = _baseline_captures()
                caps[target_scen] = {"checkpoints": bad_cps}
                with self.assertRaisesRegex(self.verifier.M12VerificationError, expected_regex):
                    _run_with_captures(caps)

    def test_m12_package_audit_rejects_extra_manifest_keys_and_urls(self) -> None:
        """Review 6385756235 triage: manifest.json MUST reject prohibited download URLs
        (including JSON BASEROM_URL or https:// fields) and any extra top-level keys, even
        when SHA256SUMS.txt is refreshed."""
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        target_bytes = (
            self.verifier._with_embedded_build_commit(p_rom.read_bytes(), head_commit)
            if p_rom.is_file()
            else self.verifier._make_synthetic_primary_target(REPO_ROOT, head_commit)
        )
        syn_base, syn_contract = self.verifier.make_synthetic_fe8u_base()
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-manifest-url-", dir=build_dir) as tmp:
            td = pathlib.Path(tmp)
            pkg = td / "pkg"
            self.verifier.stage_m12_rc_package(
                syn_base,
                target_bytes,
                pkg,
                repo_root=REPO_ROOT,
                contract=syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=head_commit,
            )
            orig_manifest = json.loads((pkg / "manifest.json").read_text(encoding="utf-8"))
            cases = (
                ("extra_download_url", {**orig_manifest, "download_url": "https://private.example/fe8u.gba"}, r"prohibited download/remote URI"),
                ("baserom_url_json_field", {**orig_manifest, "BASEROM_URL": "https://private.example/fe8u.gba"}, r"baserom_url_json_key|prohibited download/remote URI"),
                ("url_in_rationale", {**orig_manifest, "contingency_rationale": "see https://private.example/fe8u.gba"}, r"prohibited download/remote URI"),
                ("extra_arbitrary_key", {**orig_manifest, "extra_field": "unexpected"}, r"schema key mismatch"),
            )
            for name, bad_manifest, expected_regex in cases:
                with self.subTest(case=name):
                    sub_pkg = td / f"bad-{name}"
                    shutil.copytree(pkg, sub_pkg)
                    (sub_pkg / "manifest.json").write_bytes(patch_release.canonical_json(bad_manifest))
                    (sub_pkg / "SHA256SUMS.txt").write_bytes(self.verifier._format_sha256sums(sub_pkg))
                    with self.assertRaisesRegex(self.verifier.M12VerificationError, expected_regex):
                        self.verifier.verify_m12_rc_package(
                            syn_base, sub_pkg, repo_root=REPO_ROOT, contract=syn_contract
                        )

    def test_m12_packaging_live_boot_verifies_rom_elf_pt_load_binding_before_boot(self) -> None:
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        target_bytes = self.verifier._make_synthetic_primary_target(REPO_ROOT, head_commit)
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-pkg-ptload-", dir=build_dir) as tmp:
            td = pathlib.Path(tmp)
            fake_rom = td / "primary.gba"
            fake_elf = td / "mismatched.elf"
            fake_rom.write_bytes(target_bytes)
            fake_elf.write_bytes(b"\x7fELF" + b"\x00" * 64)
            with (
                mock.patch.object(
                    self.verifier,
                    "_verify_elf_pt_load_rom_binding",
                    side_effect=self.verifier.M12VerificationError("PT_LOAD mismatch between ROM and ELF"),
                ) as mock_ptload,
                mock.patch.object(
                    self.verifier,
                    "_boot_patched_rom_smoke",
                    side_effect=AssertionError("boot must not run before PT_LOAD binding succeeds"),
                ) as mock_boot,
                mock.patch.object(self.verifier, "_discover_optional_real_fe8u_base", return_value=None),
                mock.patch.object(
                    self.verifier,
                    "_load_py",
                    return_value=mock.MagicMock(_read_elf_symbols=lambda *_a, **_kw: {"gMsgTable": (0x08000000, 4417 * 4)}),
                ),
            ):
                with self.assertRaisesRegex(self.verifier.M12VerificationError, "PT_LOAD mismatch"):
                    self.verifier.check_m12_patch_packaging_and_copyright(
                        REPO_ROOT,
                        primary_rom=fake_rom,
                        primary_elf=fake_elf,
                        boot_patched_rom=True,
                    )
                mock_ptload.assert_called_once()
                mock_boot.assert_not_called()

    def test_m12_regression_suite_rejects_older_build_commit_before_emulator(self) -> None:
        head_commit = self.verifier._git_head_sha(REPO_ROOT)
        older_commit = "0" * 40 if head_commit != "0" * 40 else "1" * 40
        older_rom_bytes = self.verifier._make_synthetic_primary_target(REPO_ROOT, older_commit)
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m12-reg-stale-", dir=build_dir) as tmp:
            td = pathlib.Path(tmp)
            p_rom = td / "older_primary.gba"
            p_elf = td / "older_primary.elf"
            r_rom = td / "ref.gba"
            r_elf = td / "ref.elf"
            p_rom.write_bytes(older_rom_bytes)
            p_elf.write_bytes(b"\x7fELF" + b"\x00" * 64)
            r_rom.write_bytes(b"\x00" * 64)
            r_elf.write_bytes(b"\x7fELF" + b"\x00" * 64)
            with self.assertRaisesRegex(
                self.verifier.M12VerificationError,
                r"embedded build_commit=.*does not match expected candidate commit",
            ):
                self.verifier.check_m12_regression_suite(
                    REPO_ROOT,
                    primary_rom=p_rom,
                    primary_elf=p_elf,
                    reference_rom=r_rom,
                    reference_elf=r_elf,
                    expected_commit=head_commit,
                )

    def test_m12_require_artifacts_env_blocks_silent_skips(self) -> None:
        with mock.patch.dict(os.environ, {"GRADO_M12_REQUIRE_ARTIFACTS": "1"}, clear=False):
            self.assertTrue(_require_artifacts_enabled())
            with self.assertRaises(AssertionError):
                self._require_or_skip_artifact("simulated missing ROM")
        with mock.patch.dict(os.environ, {"GRADO_M12_REQUIRE_ARTIFACTS": ""}, clear=False):
            self.assertFalse(_require_artifacts_enabled())
            with self.assertRaises(unittest.SkipTest):
                self._require_or_skip_artifact("simulated missing ROM")


if __name__ == "__main__":
    unittest.main()
