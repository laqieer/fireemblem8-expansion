"""Full-content Beta qualification tests for Restoration of Grado M11 (#339 / TC-GRADO-M11-001)."""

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
        self.assertIn("#534", res["lqa_authority"])
        self.assertFalse(res["human_native_review_claimed"])
        self.assertGreaterEqual(res["segments_audited"], 1003)
        self.assertGreaterEqual(res["localized_strings_audited"], 3009)
        self.assertEqual(res["locales_audited"], ["en", "ja", "zh-Hans"])
        self.assertGreaterEqual(res["canonical_glossary_entries"], 35)
        self.assertGreaterEqual(res["ui_name_glossary_assertions"], 90)
        self.assertEqual(res["open_s1_defects"], 0)
        self.assertEqual(res["open_s2_defects"], 0)

        neg = self.verifier.check_m11_i18n_lqa_negative_controls(REPO_ROOT)
        self.assertIn("english_leakage_in_ja", neg)
        self.assertIn("mismatched_face_id", neg)
        self.assertIn("broken_terminology_zh_cormag", neg)
        self.assertIn("broken_terminology_ja_calque", neg)

    def test_m11_cjk_glyphs_huffman_render_probes_and_negative_control(self) -> None:
        res = self.verifier.check_m11_cjk_glyphs(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["contract"], "TEST-TEXT-CJK-GLYPHS")
        self.assertEqual(res["missing_glyphs"], 0)
        self.assertEqual(res["tofu_or_fallback_count"], 0)
        self.assertGreater(res["cjk_scalars_verified"], 50000)
        self.assertGreater(res["dynamic_ui_strings_verified"], 0)
        for loc in ("en", "ja", "zh-Hans"):
            self.assertGreaterEqual(res["huffman_roundtrip"][loc]["segments"], 1003)
        self.assertGreaterEqual(res["native_render_probe"]["probed_records"], 3009)
        self.assertLessEqual(res["native_render_probe"]["max_measured_px"], 240)
        self.assertIn("U+9FFF", res["negative_control_unmapped_scalar"])

    def test_m11_native_beta_regressions_skip_save_softlock_ai_mapchange(self) -> None:
        res = self.verifier.check_m11_native(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["skip_safe"]["chapters_verified"], 22)
        self.assertEqual(res["skip_safe"]["irreversible_choice_locks_verified"], 10)
        self.assertGreater(res["skip_safe"]["text_boxes_skipped_safely"], 50)
        self.assertGreater(res["skip_safe"]["start_skip_attempts_blocked_during_choices"], 50)
        self.assertEqual(res["save_compat"]["compiled_epoch"], 256)
        self.assertEqual(res["save_compat"]["schema_version"], 1)
        self.assertEqual(res["save_compat"]["checks_passed"], 7)
        self.assertTrue(res["save_compat"]["exiled_and_abandoned_recovery_no_replay"])
        self.assertTrue(res["save_compat"]["missing_direction_reopen_verified"])
        self.assertEqual(res["softlock_and_difficulty"]["adversarial_mandatory_chapters_cleared"], 20)
        self.assertGreaterEqual(res["softlock_and_difficulty"]["adversarial_ending_cards_rendered"], 1)
        self.assertTrue(res["softlock_and_difficulty"]["three_difficulty_monotonic"])
        self.assertEqual(res["ai_switch"]["transitions_verified"], 6)
        self.assertEqual(res["map_changes"]["chapters_checked"], 22)
        self.assertGreaterEqual(res["map_changes"]["entries_verified"], 36)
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

        res = self.verifier.check_m11_profile_parity_and_budgets(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(
            res["profiles_built_and_verified"],
            ["primary", "en-backup", "ja-backup", "zh-Hans-backup", "reference"],
        )
        for prof in ("primary", "en-backup", "ja-backup", "zh-Hans-backup"):
            pr = res["profiles"][prof]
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
        self.assertEqual(res["profiles"]["reference"]["rom_bytes"], 16 * 1024 * 1024)

    def test_m11_live_emulator_dense_perf_sram_compat_and_handoff_capture(self) -> None:
        for prof, spec in self.verifier.PROFILE_ARTIFACT_SPECS.items():
            if not ((REPO_ROOT / spec["rom"]).is_file() and (REPO_ROOT / spec["elf"]).is_file()):
                self.skipTest(f"profile {prof} ROM/ELF not built")

        res = self.verifier.check_m11_emulator_perf_and_save(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertFalse(res["manual_testing_handoff"]["human_native_review_claimed"])
        self.assertFalse(res["manual_testing_handoff"]["physical_hardware_verified_by_agent"])
        for ch_name in ("CH-00", "CH-04", "CH-13", "CH-16", "CH-17", "CH-FINAL"):
            row = res["dense_scene_perf"][ch_name]
            self.assertEqual(row["stalls"], 0)
            self.assertGreaterEqual(row["observed_stack_headroom_bytes"], 1024)
        self.assertTrue(res["live_sram_save_compat"]["out_of_epoch2_fail_closed"]["rejected"])
        self.assertTrue(res["live_sram_save_compat"]["corrupt_multibit_direction_fail_closed"]["rejected"])
        for prof in ("en-backup", "ja-backup", "zh-Hans-backup"):
            self.assertEqual(res["backup_profiles_live_ch00"][prof]["chapter_index"], 0)
        self.assertFalse(res["backup_profiles_live_ch00"]["en-backup"]["multi_locale_catalog_compiled"])

        # Also exercise deterministic PNG screenshot & non-instrumented hash handoff helper in build-local temp dir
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
