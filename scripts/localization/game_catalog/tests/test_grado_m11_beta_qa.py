"""Full-content Beta qualification tests for Restoration of Grado M11 (#339 / TC-GRADO-M11-001)."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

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
        self.assertEqual(acc["defects_fixed_in_m11"], 12)
        self.assertEqual(len(self.verifier.LQA_DEFECTS_FIXED), 12)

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
        # Mutating ONLY CHOICE-CH02-LEGITIMACY.CENTRAL.CONFIRM's semantic condition (identical prose!)
        # preserves automated structural checks while invalidating #534 acceptance to review-required!
        cond_neg = neg["mutated_condition_invalidates_ai_acceptance"]
        self.assertEqual(cond_neg["top_level_status"], "review-required")
        self.assertEqual(cond_neg["automated_lqa_status"], "ok")
        self.assertEqual(cond_neg["ai_lqa_status"], "stale-review-required")
        self.assertIn("stale/review-required", cond_neg["strict_error"])
        # Non-zero or invalid S1/S2 counts with current digest MUST fail the acceptance predicate!
        for bkey in (
            "open_s1_blocker_rejected",
            "open_s2_blocker_rejected",
            "negative_s2_blocker_rejected",
            "bool_s1_blocker_rejected",
        ):
            self.assertIn("open S1/S2 defects must both be 0", neg[bkey])
        for pkey in (
            "human_native_claim_rejected",
            "missing_locale_rejected",
        ):
            self.assertIn("stale/review-required", neg[pkey])

        # CLI entry point (check-lqa) negative control: current digest + ai-lqa-accepted with open S1/S2=1 MUST exit non-zero!
        src_rec = json.loads((REPO_ROOT / "examples/restoration-of-grado/m11/lqa_review_record.json").read_text(encoding="utf-8"))
        build_dir = REPO_ROOT / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-m11-cli-blocker-", dir=build_dir) as tmp:
            tmp_p = pathlib.Path(tmp)
            for field in ("open_s1_defects", "open_s2_defects"):
                bad_rec = dict(src_rec)
                bad_rec[field] = 1
                bad_path = tmp_p / f"bad_{field}.json"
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

            # Custom --review-record override test: when the default committed record is stale
            # against the active corpus while a supplied override record matches it, blocker
            # controls MUST seed from the supplied record (not the hardcoded default)!
            alt_tdir = tmp_p / "alt_text"
            alt_tdir.mkdir()
            src_tdir = REPO_ROOT / "examples/restoration-of-grado/text"
            for item in ("bindings.json", "catalog.en.json", "catalog.ja.json", "catalog.zh-Hans.json", "textdefs.txt"):
                shutil.copy2(src_tdir / item, alt_tdir / item)
            en_doc = json.loads((alt_tdir / "catalog.en.json").read_text(encoding="utf-8"))
            en_doc["strings"]["UI-TITLE-CH-00"] = "Funeral of the Empire[X]"
            (alt_tdir / "catalog.en.json").write_text(json.dumps(en_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            alt_bdoc = json.loads((alt_tdir / "bindings.json").read_text(encoding="utf-8"))
            alt_cats = {
                loc: json.loads((alt_tdir / f"catalog.{loc}.json").read_text(encoding="utf-8"))["strings"]
                for loc in ("en", "ja", "zh-Hans")
            }
            alt_sha = self.verifier._compute_lqa_corpus_sha256(alt_bdoc, alt_cats)
            self.assertNotEqual(alt_sha, src_rec["reviewed_corpus_sha256"])
            alt_rec_path = tmp_p / "alt_valid_review_record.json"
            alt_rec = dict(src_rec)
            alt_rec["reviewed_corpus_sha256"] = alt_sha
            alt_rec_path.write_text(json.dumps(alt_rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

            # Without override, stale committed default fails blocker controls (review-required != blocked-open-defects).
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "did not report blocked-open-defects"):
                self.verifier.check_m11_i18n_lqa_negative_controls(
                    REPO_ROOT,
                    text_dir=alt_tdir,
                    review_record_path=None,
                )
            # With custom valid override, all negative + blocker controls seed from alt_rec_path and pass!
            alt_neg = self.verifier.check_m11_i18n_lqa_negative_controls(
                REPO_ROOT,
                text_dir=alt_tdir,
                review_record_path=alt_rec_path,
            )
            self.assertEqual(alt_neg["mutated_condition_invalidates_ai_acceptance"]["top_level_status"], "review-required")
            for bkey in (
                "open_s1_blocker_rejected",
                "open_s2_blocker_rejected",
                "negative_s2_blocker_rejected",
                "bool_s1_blocker_rejected",
            ):
                self.assertIn("open S1/S2 defects must both be 0", alt_neg[bkey])

            # CLI main(["check-lqa", "--review-record", <valid>]) MUST succeed even when default record is stale!
            stale_default = tmp_p / "stale_default_record.json"
            stale_rec = dict(src_rec)
            stale_rec["reviewed_corpus_sha256"] = "0" * 64
            stale_default.write_text(json.dumps(stale_rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            valid_override = tmp_p / "valid_override_record.json"
            valid_override.write_text(json.dumps(src_rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            with mock.patch.object(self.verifier, "DEFAULT_LQA_REVIEW_RECORD_REL", stale_default):
                with self.assertRaisesRegex(self.verifier.M11VerificationError, "stale/review-required"):
                    self.verifier.main(["check-lqa"])
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    rc = self.verifier.main(["check-lqa", "--review-record", str(valid_override)])
                self.assertEqual(rc, 0)
                cli_out = json.loads(buf.getvalue())
                self.assertEqual(cli_out["lqa"]["status"], "ok")
                self.assertIn("open S1/S2 defects must both be 0", cli_out["negative_controls"]["open_s1_blocker_rejected"])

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
        self.assertTrue(res["skip_safe"]["production_event0d_asmcall_linked"])
        self.assertGreaterEqual(res["skip_safe"]["event0d_asmcall_invocations"], 40)
        self.assertEqual(res["skip_safe"]["chapters_verified"], 22)
        self.assertEqual(res["skip_safe"]["irreversible_choice_locks_verified"], 10)
        self.assertGreater(res["skip_safe"]["text_boxes_skipped_safely"], 50)
        self.assertGreater(res["skip_safe"]["start_skip_attempts_blocked_during_choices"], 50)
        self.assertGreaterEqual(res["skip_safe"]["held_a_confirmations_rejected"], 22)
        self.assertGreaterEqual(res["skip_safe"]["start_blocked_during_open_menus"], 22)
        self.assertGreaterEqual(res["skip_safe"]["fresh_a_confirmations_accepted"], 21)
        self.assertGreaterEqual(res["skip_safe"]["b_blocked_on_primary_choice"], 1)
        self.assertGreaterEqual(res["skip_safe"]["b_cancelled_on_confirm_loop"], 1)
        self.assertTrue(res["skip_safe"]["asmc2_skip_negative_control_passed"])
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

    def test_m11_ch00_perf_rejects_title_screen_turn_zero(self) -> None:
        # Positive control: actual CH-00 Turn 1 gameplay with real completed main loops passes.
        self.assertEqual(
            self.verifier._validate_ch00_perf_result(
                {"probes_t1": [0, 0, 1, 0, 0], "completed_main_loops": 240}
            ),
            (0, 1),
        )
        # Negative control: stuck on title/menu (chapterIndex == 0, chapterTurnNumber == 0)
        # while OnMain still updates prevVCount MUST be rejected!
        with self.assertRaisesRegex(
            self.verifier.M11VerificationError,
            r"chapterIndex=0, chapterTurnNumber=0",
        ):
            self.verifier._validate_ch00_perf_result(
                {"probes_t1": [0, 0, 0, 0, 0], "completed_main_loops": 240}
            )
        # Negative control: wrong chapter index or stalled main loops MUST also be rejected.
        with self.assertRaisesRegex(
            self.verifier.M11VerificationError,
            r"chapterIndex=1, chapterTurnNumber=1",
        ):
            self.verifier._validate_ch00_perf_result(
                {"probes_t1": [0, 1, 1, 0, 0], "completed_main_loops": 240}
            )
        with self.assertRaisesRegex(
            self.verifier.M11VerificationError,
            r"completed_main_loops=0",
        ):
            self.verifier._validate_ch00_perf_result(
                {"probes_t1": [0, 0, 1, 0, 0], "completed_main_loops": 0}
            )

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
            # Standalone handoff capture rejects missing, identical-path, and identical-content ROMs fail-closed!
            rom_a = fake / "rom_a.gba"
            rom_b = fake / "rom_b.gba"
            rom_a.write_bytes(b"FAKE-ROM-CONTENT")
            rom_b.write_bytes(b"FAKE-ROM-CONTENT")
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "must not resolve to the same path"):
                self.verifier.capture_handoff_evidence(
                    fake / "out_same", REPO_ROOT, primary_rom=rom_a, reference_rom=rom_a
                )
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "identical content SHA-256"):
                self.verifier.capture_handoff_evidence(
                    fake / "out_copy", REPO_ROOT, primary_rom=rom_a, reference_rom=rom_b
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
        self.assertEqual(res["dense_scene_perf"]["CH-00"]["chapter_index"], 0)
        self.assertEqual(res["dense_scene_perf"]["CH-00"]["turn"], 1)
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
            tmp_p = pathlib.Path(tmp)
            out_ok = tmp_p / "ok"
            man = self.verifier.capture_handoff_evidence(out_ok, REPO_ROOT)
            self.assertEqual(man["case_id"], "TC-GRADO-M11-001")
            self.assertEqual(len(man["positive_artifact_sha256"]), 64)
            self.assertEqual(len(man["control_artifact_sha256"]), 64)
            self.assertNotEqual(man["positive_artifact_sha256"], man["control_artifact_sha256"])
            self.assertEqual(man["positive_artifact_profile"], "primary")
            self.assertEqual(man["positive_artifact_config_preset"], "release")
            self.assertEqual(man["positive_artifact_build_commit"], expected_head)
            self.assertTrue(man["positive_elf_rom_binding_verified"])
            self.assertEqual(man["control_artifact_profile"], "reference")
            self.assertEqual(man["control_artifact_config_preset"], "release")
            self.assertEqual(man["control_artifact_build_commit"], expected_head)
            self.assertTrue(man["control_elf_rom_binding_verified"])
            self.assertEqual(len(man["screenshots"]), 7)
            for shot in man["screenshots"]:
                p = pathlib.Path(shot["file"])
                self.assertTrue(p.is_file())
                self.assertTrue(p.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

            # Standalone handoff capture negative controls against real built ROMs/ELFs:
            # 1) identical resolved path (direct + symlink), 2) identical-content copied ROM,
            # 3) stale-commit ROM (positive & control + CLI), 4) wrong-profile ROM (positive & control),
            # 5) non-release config_preset ROM, 6) mismatched ELF-to-ROM pair!
            p_rom = (REPO_ROOT / self.verifier.PROFILE_ARTIFACT_SPECS["primary"]["rom"]).resolve()
            p_elf = (REPO_ROOT / self.verifier.PROFILE_ARTIFACT_SPECS["primary"]["elf"]).resolve()
            r_rom = (REPO_ROOT / self.verifier.PROFILE_ARTIFACT_SPECS["reference"]["rom"]).resolve()
            r_elf = (REPO_ROOT / self.verifier.PROFILE_ARTIFACT_SPECS["reference"]["elf"]).resolve()
            eb_rom = (REPO_ROOT / self.verifier.PROFILE_ARTIFACT_SPECS["en-backup"]["rom"]).resolve()
            eb_elf = (REPO_ROOT / self.verifier.PROFILE_ARTIFACT_SPECS["en-backup"]["elf"]).resolve()

            # (1) Identical resolved path (direct and via symlink)
            sym_p = tmp_p / "primary_link.gba"
            sym_p.symlink_to(p_rom)
            for bad_out, pos_arg, ctrl_arg in (
                (tmp_p / "neg_same_path", p_rom, p_rom),
                (tmp_p / "neg_symlink_path", p_rom, sym_p),
            ):
                with self.assertRaisesRegex(self.verifier.M11VerificationError, "must not resolve to the same path"):
                    self.verifier.capture_handoff_evidence(
                        bad_out, REPO_ROOT, primary_rom=pos_arg, reference_rom=ctrl_arg
                    )
                self.assertFalse((bad_out / "handoff_manifest.json").exists())

            # (2) Identical-content copied ROM (different path, identical SHA-256)
            copied_p = tmp_p / "copied_primary.gba"
            copied_p.write_bytes(p_rom.read_bytes())
            neg_copy_out = tmp_p / "neg_copied_rom"
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "identical content SHA-256"):
                self.verifier.capture_handoff_evidence(
                    neg_copy_out, REPO_ROOT, primary_rom=p_rom, reference_rom=copied_p
                )
            self.assertFalse((neg_copy_out / "handoff_manifest.json").exists())

            # (3) Stale-commit ROM (both positive primary and control reference, plus standalone CLI!)
            def _make_stale_pair(src_rom: pathlib.Path, src_elf: pathlib.Path, stem: str) -> tuple[pathlib.Path, pathlib.Path]:
                rom_b = src_rom.read_bytes()
                elf_b = src_elf.read_bytes()
                moff = self.verifier.find_expansion_metadata(rom_b)
                meta = self.verifier.parse_expansion_metadata(rom_b, moff)
                msize = self.verifier.EXPANSION_METADATA_STRUCT.size
                mblob = rom_b[moff : moff + msize]
                cur_c = meta["build_commit"]
                stale_c = ("0" if not cur_c.startswith("0") else "1") + ("a" * (len(cur_c) - 1))
                self.assertEqual(mblob.count(cur_c.encode("ascii")), 1)
                stale_blob = mblob.replace(cur_c.encode("ascii"), stale_c.encode("ascii"), 1)
                eoff = elf_b.find(mblob)
                self.assertGreaterEqual(eoff, 0)
                r_ba = bytearray(rom_b)
                r_ba[moff : moff + msize] = stale_blob
                e_ba = bytearray(elf_b)
                e_ba[eoff : eoff + msize] = stale_blob
                out_r = tmp_p / f"{stem}.gba"
                out_e = tmp_p / f"{stem}.elf"
                out_r.write_bytes(bytes(r_ba))
                out_e.write_bytes(bytes(e_ba))
                return out_r, out_e

            stale_p_rom, stale_p_elf = _make_stale_pair(p_rom, p_elf, "stale_primary")
            stale_r_rom, stale_r_elf = _make_stale_pair(r_rom, r_elf, "stale_reference")
            neg_stale_p_out = tmp_p / "neg_stale_p"
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "'build_commit'"):
                self.verifier.capture_handoff_evidence(
                    neg_stale_p_out, REPO_ROOT,
                    primary_rom=stale_p_rom, primary_elf=stale_p_elf,
                    reference_rom=r_rom, reference_elf=r_elf,
                )
            self.assertFalse((neg_stale_p_out / "handoff_manifest.json").exists())

            neg_stale_r_out = tmp_p / "neg_stale_r"
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "'build_commit'"):
                self.verifier.capture_handoff_evidence(
                    neg_stale_r_out, REPO_ROOT,
                    primary_rom=p_rom, primary_elf=p_elf,
                    reference_rom=stale_r_rom, reference_elf=stale_r_elf,
                )
            self.assertFalse((neg_stale_r_out / "handoff_manifest.json").exists())

            # Standalone CLI invocation with stale primary ROM MUST exit non-zero and emit no manifest!
            neg_cli_out = tmp_p / "neg_cli_stale"
            cp_cli = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "examples/restoration-of-grado/m11/verify_m11_slice.py"),
                    "capture-handoff-evidence",
                    "--out-dir", str(neg_cli_out),
                    "--primary-rom", str(stale_p_rom),
                    "--primary-elf", str(stale_p_elf),
                    "--reference-rom", str(r_rom),
                    "--reference-elf", str(r_elf),
                ],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(cp_cli.returncode, 0)
            self.assertIn("'build_commit'", cp_cli.stderr + cp_cli.stdout)
            self.assertFalse((neg_cli_out / "handoff_manifest.json").exists())

            # (4) Wrong-profile ROM (en-backup supplied as primary or as reference)
            neg_wp_pos = tmp_p / "neg_wrong_profile_pos"
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "profile primary: ROM header/metadata check failed"):
                self.verifier.capture_handoff_evidence(
                    neg_wp_pos, REPO_ROOT,
                    primary_rom=eb_rom, primary_elf=eb_elf,
                    reference_rom=r_rom, reference_elf=r_elf,
                )
            self.assertFalse((neg_wp_pos / "handoff_manifest.json").exists())

            neg_wp_ctrl = tmp_p / "neg_wrong_profile_ctrl"
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "profile reference: ROM header/metadata check failed"):
                self.verifier.capture_handoff_evidence(
                    neg_wp_ctrl, REPO_ROOT,
                    primary_rom=p_rom, primary_elf=p_elf,
                    reference_rom=eb_rom, reference_elf=eb_elf,
                )
            self.assertFalse((neg_wp_ctrl / "handoff_manifest.json").exists())

            # (5) Non-release config_preset ROM (with matching ELF so rejection is strictly config_preset)
            p_bytes = p_rom.read_bytes()
            p_elf_bytes = p_elf.read_bytes()
            moff = self.verifier.find_expansion_metadata(p_bytes)
            msize = self.verifier.EXPANSION_METADATA_STRUCT.size
            mblob = p_bytes[moff : moff + msize]
            self.assertEqual(mblob.count(b"release\x00"), 1)
            debug_blob = mblob.replace(b"release\x00", b"debug\x00\x00\x00", 1)
            eoff_dbg = p_elf_bytes.find(mblob)
            self.assertGreaterEqual(eoff_dbg, 0)
            debug_ba = bytearray(p_bytes)
            debug_ba[moff : moff + msize] = debug_blob
            debug_elf_ba = bytearray(p_elf_bytes)
            debug_elf_ba[eoff_dbg : eoff_dbg + msize] = debug_blob
            debug_rom = tmp_p / "debug_primary.gba"
            debug_elf = tmp_p / "debug_primary.elf"
            debug_rom.write_bytes(bytes(debug_ba))
            debug_elf.write_bytes(bytes(debug_elf_ba))
            neg_dbg_out = tmp_p / "neg_debug_cfg"
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "'config_preset'"):
                self.verifier.capture_handoff_evidence(
                    neg_dbg_out, REPO_ROOT,
                    primary_rom=debug_rom, primary_elf=debug_elf,
                    reference_rom=r_rom, reference_elf=r_elf,
                )
            self.assertFalse((neg_dbg_out / "handoff_manifest.json").exists())

            # (6) Mismatched ELF-to-ROM pair (1-byte code mutation passing header check)
            mut_ba = bytearray(p_bytes)
            mut_ba[0x200] ^= 0xFF
            mut_rom = tmp_p / "mutated_primary.gba"
            mut_rom.write_bytes(bytes(mut_ba))
            neg_elf_out = tmp_p / "neg_elf_mismatch"
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "do not match ELF"):
                self.verifier.capture_handoff_evidence(
                    neg_elf_out, REPO_ROOT,
                    primary_rom=mut_rom, primary_elf=p_elf,
                    reference_rom=r_rom, reference_elf=r_elf,
                )
            self.assertFalse((neg_elf_out / "handoff_manifest.json").exists())

            # (7) Overridden primary or reference ROM with NO sibling ELF MUST fail closed
            # (ZERO fallback to header-only validation, even with valid header & metadata!).
            orphan_primary_rom = tmp_p / "orphan_mutated_primary.gba"
            orphan_primary_rom.write_bytes(bytes(mut_ba))
            self.assertFalse(orphan_primary_rom.with_suffix(".elf").exists())
            neg_noelf_pos = tmp_p / "neg_noelf_pos"
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "missing matching ELF"):
                self.verifier.capture_handoff_evidence(
                    neg_noelf_pos, REPO_ROOT,
                    primary_rom=orphan_primary_rom,
                    reference_rom=r_rom, reference_elf=r_elf,
                )
            self.assertFalse((neg_noelf_pos / "handoff_manifest.json").exists())

            orphan_ref_rom = tmp_p / "orphan_reference.gba"
            orphan_ref_rom.write_bytes(r_rom.read_bytes())
            self.assertFalse(orphan_ref_rom.with_suffix(".elf").exists())
            neg_noelf_ctrl = tmp_p / "neg_noelf_ctrl"
            with self.assertRaisesRegex(self.verifier.M11VerificationError, "missing matching ELF"):
                self.verifier.capture_handoff_evidence(
                    neg_noelf_ctrl, REPO_ROOT,
                    primary_rom=p_rom, primary_elf=p_elf,
                    reference_rom=orphan_ref_rom,
                )
            self.assertFalse((neg_noelf_ctrl / "handoff_manifest.json").exists())

            # Standalone CLI MUST also reject overridden ROMs with no sibling ELF!
            neg_cli_noelf = tmp_p / "neg_cli_noelf"
            cp_noelf = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "examples/restoration-of-grado/m11/verify_m11_slice.py"),
                    "capture-handoff-evidence",
                    "--out-dir", str(neg_cli_noelf),
                    "--primary-rom", str(orphan_primary_rom),
                    "--reference-rom", str(r_rom),
                    "--reference-elf", str(r_elf),
                ],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(cp_noelf.returncode, 0)
            self.assertIn("missing matching ELF", cp_noelf.stderr + cp_noelf.stdout)
            self.assertFalse((neg_cli_noelf / "handoff_manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
