"""Full-content Beta qualification tests for Restoration of Grado M11 (#339 / TC-GRADO-M11-001)."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class GradoM11BetaQualificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.verifier = _load_module(
            "grado_verify_m11_slice",
            "examples/restoration-of-grado/m11/verify_m11_slice.py",
        )

    def test_m11_i18n_lqa_full_corpus_and_negative_controls(self) -> None:
        res = self.verifier.check_m11_i18n_lqa(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["contract"], "TEST-I18N-LQA")

        auto = res["automated_lqa_checks"]
        self.assertEqual(auto["status"], "ok")
        self.assertFalse(auto["proves_semantic_or_gameplay_fidelity"])
        self.assertGreaterEqual(auto["segments_checked"], 1003)
        self.assertGreaterEqual(auto["localized_strings_checked"], 3009)
        self.assertEqual(auto["locales_checked"], ["en", "ja", "zh-Hans"])
        self.assertGreaterEqual(auto["canonical_glossary_entries"], 35)
        self.assertGreaterEqual(auto["ui_name_glossary_assertions"], 90)

        acc = res["ai_lqa_acceptance"]
        self.assertEqual(acc["status"], "ai-lqa-accepted")
        self.assertTrue(acc["is_current"])
        self.assertEqual(acc["authorization_issue"], "#534")
        self.assertIn("#534", acc["lqa_authority"])
        self.assertFalse(acc["human_native_review_claimed"])
        self.assertEqual(acc["reviewed_corpus_sha256"], acc["actual_corpus_sha256"])
        self.assertEqual(len(acc["reviewed_corpus_sha256"]), 64)
        self.assertEqual(acc["open_s1_defects"], 0)
        self.assertEqual(acc["open_s2_defects"], 0)

        neg = self.verifier.check_m11_i18n_lqa_negative_controls(REPO_ROOT)
        for key in (
            "english_leakage_in_ja",
            "mismatched_face_id",
            "broken_terminology_zh_cormag",
            "broken_terminology_ja_calque",
            "malformed_control_token",
        ):
            self.assertIn(key, neg)
            self.assertNotIn("stale/review-required", neg[key])
        # Mutating a gameplay reward number preserves automated structural checks while invalidating #534 acceptance!
        rew = neg["mutated_reward_invalidates_ai_acceptance"]
        self.assertEqual(rew["automated_lqa_status"], "ok")
        self.assertEqual(rew["ai_lqa_status"], "stale-review-required")
        self.assertIn("stale/review-required", rew["strict_error"])
        # Non-zero or invalid S1/S2 counts with current digest MUST fail the acceptance predicate!
        for bkey in (
            "open_s1_blocker_rejected",
            "open_s2_blocker_rejected",
            "negative_s2_blocker_rejected",
            "bool_s1_blocker_rejected",
        ):
            self.assertIn("open S1/S2 defects must both be 0", neg[bkey])

        # CLI entry point (check-lqa) negative control: current digest + ai-lqa-accepted with open S1/S2=1 MUST exit non-zero!
        src_rec = json.loads((REPO_ROOT / "examples/restoration-of-grado/m11/lqa_review_record.json").read_text(encoding="utf-8"))
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m11-cli-blocker-", dir=build_dir) as tmp:
            for field in ("open_s1_defects", "open_s2_defects"):
                bad_rec = dict(src_rec)
                bad_rec[field] = 1
                bad_path = pathlib.Path(tmp) / f"bad_{field}.json"
                bad_path.write_text(json.dumps(bad_rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                cp = subprocess.run(
                    [
                        sys.executable,
                        str(REPO_ROOT / "examples/restoration-of-grado/m11/verify_m11_slice.py"),
                        "check-lqa",
                        "--review-record",
                        str(bad_path),
                    ],
                    cwd=REPO_ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(cp.returncode, 0, f"CLI check-lqa unexpectedly succeeded with {field}=1")
                self.assertIn("open S1/S2 defects must both be 0", cp.stderr + cp.stdout)

    def test_m11_cjk_glyphs_huffman_render_probes_and_negative_controls(self) -> None:
        res = self.verifier.check_m11_cjk_glyphs(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["contract"], "TEST-TEXT-CJK-GLYPHS")
        self.assertEqual(res["missing_glyphs"], 0)
        self.assertEqual(res["tofu_or_fallback_count"], 0)
        self.assertGreater(res["cjk_scalars_verified"], 50000)
        self.assertGreater(res["dynamic_ui_strings_verified"], 0)
        # Raw bracketed UI labels ('[テキストなし]', '[缺少文本]') must be glyph-checked, not stripped!
        self.assertGreaterEqual(res["raw_bracketed_ui_scalars_verified"]["ja"], 6)
        self.assertGreaterEqual(res["raw_bracketed_ui_scalars_verified"]["zh-Hans"], 4)
        for loc in ("en", "ja", "zh-Hans"):
            self.assertGreaterEqual(res["huffman_roundtrip"][loc]["segments"], 1003)
        self.assertGreaterEqual(res["native_render_probe"]["probed_records"], 3009)
        self.assertLessEqual(res["native_render_probe"]["max_measured_px"], 240)
        self.assertIn("U+9FFF", res["negative_control_unmapped_scalar"])
        self.assertIn("U+9FFF", res["negative_control_raw_bracketed_ui_unmapped_scalar"])

    def test_m11_native_beta_regressions_skip_save_softlock_ai_mapchange(self) -> None:
        res = self.verifier.check_m11_native(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["skip_safe"]["production_event_handlers_linked"])
        self.assertEqual(res["skip_safe"]["chapters_verified"], 22)
        self.assertEqual(res["skip_safe"]["irreversible_choice_locks_verified"], 10)
        self.assertGreater(res["skip_safe"]["text_boxes_skipped_safely"], 50)
        self.assertGreater(res["skip_safe"]["start_skip_attempts_blocked_during_choices"], 50)
        self.assertGreaterEqual(res["skip_safe"]["held_a_confirmations_rejected"], 22)
        self.assertGreaterEqual(res["skip_safe"]["start_blocked_during_open_menus"], 22)
        self.assertGreaterEqual(res["skip_safe"]["fresh_a_confirmations_accepted"], 21)
        self.assertGreaterEqual(res["skip_safe"]["b_blocked_on_primary_choice"], 1)
        self.assertGreaterEqual(res["skip_safe"]["b_cancelled_on_confirm_loop"], 1)
        self.assertEqual(res["save_compat"]["compiled_epoch"], 256)
        self.assertEqual(res["save_compat"]["schema_version"], 1)
        self.assertEqual(res["save_compat"]["checks_passed"], 7)
        self.assertTrue(res["save_compat"]["exiled_and_abandoned_recovery_no_replay"])
        self.assertTrue(res["save_compat"]["missing_direction_reopen_verified"])
        self.assertTrue(res["softlock_and_difficulty"]["cleared_via_production_victory_triggers"])
        self.assertEqual(res["softlock_and_difficulty"]["adversarial_mandatory_chapters_cleared"], 20)
        self.assertGreaterEqual(res["softlock_and_difficulty"]["blocked_objective_negative_controls_passed"], 20)
        self.assertGreaterEqual(res["softlock_and_difficulty"]["adversarial_ending_cards_rendered"], 1)
        self.assertTrue(res["softlock_and_difficulty"]["three_difficulty_monotonic"])
        self.assertEqual(res["ai_switch"]["transitions_verified"], 6)
        self.assertTrue(res["map_changes"]["production_apply_map_changes_linked"])
        self.assertEqual(res["map_changes"]["chapters_checked"], 22)
        self.assertGreaterEqual(res["map_changes"]["entries_verified"], 36)
        self.assertGreaterEqual(res["map_changes"]["nonzero_tiles_applied"], 38)
        self.assertGreaterEqual(res["map_changes"]["zero_tiles_preserved"], 3)
        self.assertTrue(res["map_changes"]["all_zero_tile_array_rejected"])
        self.assertEqual(res["map_changes"]["negative_controls_passed"], 22)

    def test_m11_negative_controls_missing_artifacts_fail_closed(self) -> None:
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m11-neg-", dir=build_dir) as tmp:
            fake = pathlib.Path(tmp)
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "missing built ROM or ELF"):
                self.verifier.check_m11_profile_parity_and_budgets(
                    REPO_ROOT,
                    profile_overrides={"primary": (fake / "no.gba", fake / "no.elf")},
                )
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "missing built primary ROM or ELF"):
                self.verifier.check_m11_emulator_perf_and_save(
                    REPO_ROOT,
                    primary_rom=fake / "no.gba",
                    primary_elf=fake / "no.elf",
                )

    def test_m11_all_five_profiles_parity_budgets_and_live_locale_selector(self) -> None:
        for prof, spec in self.verifier.PROFILE_ARTIFACT_SPECS.items():
            if not ((REPO_ROOT / spec["rom"]).is_file() and (REPO_ROOT / spec["elf"]).is_file()):
                self.skipTest(f"profile {prof} ROM/ELF not built")

        expected_head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip().lower()

        res = self.verifier.check_m11_profile_parity_and_budgets(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(
            res["profiles_built_and_verified"],
            ["primary", "en-backup", "ja-backup", "zh-Hans-backup", "reference"],
        )
        for prof in ("primary", "en-backup", "ja-backup", "zh-Hans-backup"):
            pr = res["profiles"][prof]
            self.assertEqual(pr["build_commit"], expected_head)
            self.assertTrue(pr["elf_rom_binding_verified"])
            self.assertEqual(pr["rom_bytes"], 32 * 1024 * 1024)
            self.assertEqual(pr["save_compat_epoch"], 256)
            self.assertGreaterEqual(pr["msg_count"], 4417)
            self.assertGreater(pr["ewram_headroom_bytes"], 0)
            self.assertGreaterEqual(pr["iwram_stack_headroom_bytes"], 4096)
            self.assertGreaterEqual(pr["live_boot_clock_delta"], 200)
        self.assertTrue(res["profiles"]["primary"]["runtime_locale_selector_active_on_unset_sram"])
        self.assertTrue(res["profiles"]["ja-backup"]["runtime_locale_selector_active_on_unset_sram"])
        self.assertTrue(res["profiles"]["zh-Hans-backup"]["runtime_locale_selector_active_on_unset_sram"])
        self.assertFalse(res["profiles"]["en-backup"]["runtime_locale_selector_active_on_unset_sram"])
        self.assertEqual(res["profiles"]["en-backup"]["upper_bank_used_bytes"], 0)
        self.assertEqual(res["profiles"]["reference"]["build_commit"], expected_head)
        self.assertTrue(res["profiles"]["reference"]["elf_rom_binding_verified"])
        self.assertEqual(res["profiles"]["reference"]["rom_bytes"], 16 * 1024 * 1024)

    def test_m11_live_emulator_dense_perf_skip_safe_sram_and_negative_controls(self) -> None:
        for prof, spec in self.verifier.PROFILE_ARTIFACT_SPECS.items():
            if not ((REPO_ROOT / spec["rom"]).is_file() and (REPO_ROOT / spec["elf"]).is_file()):
                self.skipTest(f"profile {prof} ROM/ELF not built")

        expected_head = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip().lower()

        res = self.verifier.check_m11_emulator_perf_and_save(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["build_commit"], expected_head)
        self.assertTrue(res["elf_rom_binding_verified"])
        self.assertEqual(
            res["stack_measurement_method"],
            "full-4byte-iwram-canary-0xA55AA55A-plus-per-frame-sp-sampling",
        )
        self.assertEqual(res["main_loop_measurement_method"], "per-frame-gBmSt.prevVCount-sentinel-overwrite")
        self.assertFalse(res["manual_testing_handoff"]["human_native_review_claimed"])
        self.assertFalse(res["manual_testing_handoff"]["physical_hardware_verified_by_agent"])
        for ch_name in ("CH-00", "CH-04", "CH-13", "CH-16", "CH-17", "CH-FINAL"):
            row = res["dense_scene_perf"][ch_name]
            self.assertEqual(row["stalls"], 0)
            self.assertGreaterEqual(row["completed_main_loops"], 220)
            self.assertGreaterEqual(row["canary_words_inspected"], 500)
            self.assertGreater(row["sp_samples"], 1000)
            self.assertGreaterEqual(row["observed_stack_headroom_bytes"], 1024)
        for ch_name in ("CH-04", "CH-13", "CH-16", "CH-17"):
            row = res["dense_scene_perf"][ch_name]
            idle = row["idle_cursor_baseline"]
            heavy = row["heavy_workload_phase"]
            ev = heavy["workload_evidence"]
            self.assertGreaterEqual(idle["completed_main_loops"], 220)
            self.assertLessEqual(idle["max_consecutive_missed_frames"], 2)
            self.assertGreaterEqual(heavy["completed_main_loops"], 2700)
            self.assertGreaterEqual(heavy["observed_stack_headroom_bytes"], 1024)
            self.assertGreater(ev["end_turn"], ev["start_turn"])
            self.assertIn("RED", ev["factions_seen"])
            self.assertGreaterEqual(ev["red_units"]["moved"], 3)
        ch04_ev = res["dense_scene_perf"]["CH-04"]["heavy_workload_phase"]["workload_evidence"]
        self.assertIn("GREEN", ch04_ev["factions_seen"])
        self.assertEqual(ch04_ev["verified_chapter_flags"], [15, 22])
        self.assertGreaterEqual(ch04_ev["red_units"]["spawned"], 1)
        self.assertGreaterEqual(ch04_ev["red_units"]["ai_changed"], 1)
        self.assertGreaterEqual(ch04_ev["green_units"]["moved"], 3)
        ch13_ev = res["dense_scene_perf"]["CH-13"]["heavy_workload_phase"]["workload_evidence"]
        self.assertEqual(ch13_ev["verified_chapter_flags"], [24])
        self.assertGreaterEqual(ch13_ev["red_units"]["spawned"], 1)
        ch16_ev = res["dense_scene_perf"]["CH-16"]["heavy_workload_phase"]["workload_evidence"]
        self.assertEqual(ch16_ev["verified_chapter_flags"], [19])
        self.assertEqual(ch16_ev["tiles_t1"], ["0x0050", "0x0050"])
        self.assertGreaterEqual(ch16_ev["blue_units"]["hp_changed"], 2)
        ch17_ev = res["dense_scene_perf"]["CH-17"]["heavy_workload_phase"]["workload_evidence"]
        self.assertGreaterEqual(ch17_ev["blue_units"]["hp_changed"], 1)
        # Live target-ROM ARM7TDMI TEST-SKIP-SAFE (START blocked + held-A rejected + fresh-A commits!)
        skip = res["live_target_rom_skip_safe"]
        self.assertTrue(skip["start_blocked_on_choice_menu"])
        self.assertTrue(skip["held_a_rejected_on_confirm_menu_160f"])
        self.assertTrue(skip["start_blocked_on_confirm_menu"])
        self.assertTrue(skip["fresh_a_committed_legitimacy_council"])
        self.assertEqual(skip["committed_legitimacy_bits"], 0b010)
        # Live SRAM fail-closed controls
        self.assertTrue(res["live_sram_save_compat"]["out_of_epoch2_fail_closed"]["rejected"])
        self.assertTrue(res["live_sram_save_compat"]["corrupt_multibit_direction_fail_closed"]["rejected"])
        for prof in ("en-backup", "ja-backup", "zh-Hans-backup"):
            self.assertEqual(res["backup_profiles_live_ch00"][prof]["build_commit"], expected_head)
            self.assertTrue(res["backup_profiles_live_ch00"][prof]["elf_rom_binding_verified"])
            self.assertEqual(res["backup_profiles_live_ch00"][prof]["chapter_index"], 0)
        self.assertFalse(res["backup_profiles_live_ch00"]["en-backup"]["multi_locale_catalog_compiled"])

        # Live emulator negative controls: frozen main loop w/ VBlank IRQs running, zero-filled stack frame,
        # same-profile mismatched ROM/ELF pair, AND mutually matching older same-profile ROM/ELF pair!
        neg = self.verifier.check_m11_emulator_negative_controls(REPO_ROOT)
        self.assertIn("completed_main_loops=0", neg["stalled_main_loop_with_vblank_irqs_running"])
        self.assertIn("vblank_clock_delta=240", neg["stalled_main_loop_with_vblank_irqs_running"])
        self.assertIn("IWRAM stack headroom breach", neg["zero_filled_stack_frame_canary_breach"])
        self.assertIn("do not match ELF", neg["mismatched_same_profile_rom_elf_pair"]["profile_parity_error"])
        self.assertIn("do not match ELF", neg["mismatched_same_profile_rom_elf_pair"]["emulator_perf_error"])
        older = neg["older_matching_same_profile_rom_elf_pair"]
        self.assertTrue(older["elf_rom_binding_succeeded"])
        self.assertIn("'build_commit'", older["profile_parity_error"])
        self.assertIn("'build_commit'", older["emulator_perf_error"])

        # Deterministic PNG screenshot & non-instrumented hash handoff helper in build-local temp dir
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m11-handoff-", dir=build_dir) as tmp:
            man = self.verifier.capture_handoff_evidence(pathlib.Path(tmp), REPO_ROOT)
            self.assertEqual(man["case_id"], "TC-GRADO-M11-001")
            self.assertEqual(len(man["positive_artifact_sha256"]), 64)
            self.assertEqual(len(man["control_artifact_sha256"]), 64)
            self.assertEqual(len(man["screenshots"]), 7)
            for shot in man["screenshots"]:
                p = pathlib.Path(shot["file"])
                self.assertTrue(p.is_file())
                self.assertTrue(p.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))


if __name__ == "__main__":
    unittest.main()
