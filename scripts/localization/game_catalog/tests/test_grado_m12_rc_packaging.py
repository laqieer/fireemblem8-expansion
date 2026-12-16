"""Release-candidate packaging and regression tests for Restoration of Grado M12 (#340 / TC-GRADO-M12-001)."""

from __future__ import annotations

import importlib.util
import pathlib
import tempfile
import unittest
from unittest import mock

from scripts.modernize import patch_release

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
            "stale_build_commit_target",
            "manifest_embedded_metadata_cleared",
            "manifest_git_commit_mismatch",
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

            with self.assertRaisesRegex(self.verifier.M12VerificationError, "missing primary ELF"):
                self.verifier.main(
                    [
                        "check-packaging",
                        "--primary-rom",
                        str(rom_path),
                        "--primary-elf",
                        str(missing_elf),
                    ]
                )

    def test_m12_check_all_binds_rom_hashes_to_reproducible_build(self) -> None:
        repro_sha = "1" * 64
        stale_sha = "2" * 64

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
        }

        bound = self.verifier.verify_m12_cross_check_rom_hashes(
            repro, packaging_ok, capacity_ok, regression_ok
        )
        self.assertTrue(bound["all_equal"])
        self.assertEqual(bound["bound_rom_sha256"], repro_sha)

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
            ok_out = self.verifier.check_m12_all(REPO_ROOT, two_fresh_roots=True)
            self.assertEqual(ok_out["status"], "ok")
            self.assertTrue(ok_out["rom_hash_binding"]["all_equal"])
            self.assertEqual(ok_out["rom_hash_binding"]["bound_rom_sha256"], repro_sha)


if __name__ == "__main__":
    unittest.main()
