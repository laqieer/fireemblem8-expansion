"""Release-candidate packaging and regression tests for Restoration of Grado M12 (#340 / TC-GRADO-M12-001)."""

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


class GradoM12RcPackagingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.verifier = _load_module(
            "grado_verify_m12_slice",
            "examples/restoration-of-grado/m12/verify_m12_slice.py",
        )

    def test_m12_patch_packaging_copyright_and_all_negative_controls(self) -> None:
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        p_elf = REPO_ROOT / self.verifier.PRIMARY_ELF_REL
        has_built = p_rom.is_file() and p_elf.is_file()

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
        self.assertFalse(bm["bypassed"])
        self.assertFalse(bm["human_native_lqa_claimed"])
        self.assertFalse(bm["physical_hardware_verified_by_agent"])
        self.assertEqual(len(bm["open_manual_criteria"]), 2)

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
            self.skipTest("primary ROM/ELF not built")

        res = self.verifier.check_m12_reproducible_build(REPO_ROOT, rebuild_second_root=True)
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["byte_identical"])
        self.assertEqual(res["rom_size_bytes"], 32 * 1024 * 1024)
        self.assertEqual(res["rom_a_sha256"], res["rom_b_sha256"])
        self.assertEqual(res["save_compat_epoch"], 256)
        self.assertGreaterEqual(res["pt_load_binding_a"]["pt_load_segments_verified"], 1)
        self.assertEqual(
            res["pt_load_binding_a"]["pt_load_rom_bytes_bound"],
            res["pt_load_binding_b"]["pt_load_rom_bytes_bound"],
        )

        neg = self.verifier.check_m12_reproducible_build_negative_controls(REPO_ROOT)
        self.assertIn("reproducible build mismatch", neg["one_byte_rom_drift"])
        self.assertIn("disagrees with ELF", neg["pt_load_rom_tamper"])

    def test_m12_rom_space_and_save_compat(self) -> None:
        for rel in (
            self.verifier.PRIMARY_ROM_REL,
            self.verifier.PRIMARY_ELF_REL,
            self.verifier.REFERENCE_ROM_REL,
            self.verifier.REFERENCE_ELF_REL,
        ):
            if not (REPO_ROOT / rel).is_file():
                self.skipTest(f"required ROM/ELF not built: {rel}")

        res = self.verifier.check_m12_rom_space_and_save_compat(REPO_ROOT, run_live_sram_on_patched_rom=True)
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
        self.assertTrue(sram["valid_epoch256_suspend_resume"]["loaded_cleanly"])
        self.assertEqual(sram["valid_epoch256_suspend_resume"]["party_gold"], 32800)
        self.assertTrue(sram["out_of_epoch2_fail_closed"]["rejected"])
        self.assertTrue(sram["corrupt_multibit_direction_fail_closed"]["rejected"])

    def test_m12_regression_suite_on_roundtripped_patched_rom(self) -> None:
        p_rom = REPO_ROOT / self.verifier.PRIMARY_ROM_REL
        p_elf = REPO_ROOT / self.verifier.PRIMARY_ELF_REL
        if not (p_rom.is_file() and p_elf.is_file()):
            self.skipTest("primary ROM/ELF not built")

        res = self.verifier.check_m12_regression_suite(REPO_ROOT, include_milestone_chain=True)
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
        for solo_dir in ("AUTONOMY", "FOREIGN", "RECKONING"):
            self.assertTrue(dirs[solo_dir]["mnc4_complete"])
            self.assertTrue(dirs[solo_dir]["character_endings_active"])
            self.assertFalse(dirs[solo_dir]["paired_card_active"])

        self.assertTrue(emu["live_sram_save_compat"]["out_of_epoch2_fail_closed"]["rejected"])
        self.assertTrue(emu["live_sram_save_compat"]["corrupt_multibit_direction_fail_closed"]["rejected"])

        chain = res["m0b_to_m11_qualification_chain"]
        self.assertEqual(chain["milestone_test_suites_present"], 13)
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


if __name__ == "__main__":
    unittest.main()
