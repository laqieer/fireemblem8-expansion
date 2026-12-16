"""Integrated Alpha qualification tests for Restoration of Grado M10 (#338 / TC-GRADO-M10-001)."""

from __future__ import annotations

import importlib.util
import pathlib
import shutil
import struct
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

    def test_m10_negative_control_impassable_deploy_tiles_rejected(self) -> None:
        """Finding 3 negative controls: placing a foot unit on nonzero cliff metatile
        0x0050 (TERRAIN_CLIFF in TileConfiguration1.S) or an impassable wall tile in
        CH02.tmx (TERRAIN_WALL_REGULAR in TileConfiguration5.S) must fail closed."""
        with self.verifier._m10_tempdir(REPO_ROOT, "grado-m10-walk-neg-") as tmp_str:
            tmp = pathlib.Path(tmp_str)

            # (a) Mutate CH01.mar deploy slot (2, 2) (Amelia / CLASS_RECRUIT) to cliff 0x0050 (MAR 0x0280).
            layout_copy = tmp / "layout"
            shutil.copytree(REPO_ROOT / "graphics/map/layout/grado", layout_copy)
            ch01_mar = layout_copy / "CH01.mar"
            mar_bytes = bytearray(ch01_mar.read_bytes())
            # CH01 width = 17, Amelia deploy slot = (2, 2); base_tile 0x0050 << 3 = 0x0280.
            struct.pack_into("<H", mar_bytes, (2 * 17 + 2) * 2, 0x0050 << 3)
            ch01_mar.write_bytes(bytes(mar_bytes))
            with self.assertRaisesRegex(self.verifier.M10VerificationError, "TERRAIN_CLIFF"):
                self.verifier.check_m10_integrated_assets_and_catalog(
                    REPO_ROOT,
                    layout_dir=layout_copy,
                )

            # (b) Mutate CH02.tmx deploy slot (7, 10) (Amelia / CLASS_RECRUIT) to TileConfiguration5
            #     metatile 385 (base_tile 0x0604, TMX GID 1541 -> TERRAIN_WALL_REGULAR, movecost -1).
            tmx_src = (REPO_ROOT / "examples/restoration-of-grado/assets/maps/CH02.tmx").read_text(encoding="utf-8")
            import xml.etree.ElementTree as ET
            root = ET.fromstring(tmx_src)
            data_el = root.find("layer/data")
            assert data_el is not None and data_el.text is not None
            cells = [tok.strip() for tok in data_el.text.strip().split(",")]
            cells[10 * 16 + 7] = "1541"
            rows = [",".join(cells[r * 16 : (r + 1) * 16]) for r in range(12)]
            data_el.text = "\n" + ",\n".join(rows) + "\n  "
            mut_tmx = tmp / "CH02.tmx"
            mut_tmx.write_bytes(
                b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8") + b"\n"
            )
            with self.assertRaisesRegex(self.verifier.M10VerificationError, "TERRAIN_WALL_REGULAR"):
                self.verifier.check_m10_integrated_assets_and_catalog(
                    REPO_ROOT,
                    tmx_ch02=mut_tmx,
                )

    def test_m10_native_continuous_22_chapter_alpha_paths_and_defect_regressions(self) -> None:
        res = self.verifier.check_m10_native(REPO_ROOT)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["release_qualification_status"], "alpha-only-not-distributable")
        self.assertEqual(res["open_alpha_blockers"], 0)
        self.assertGreaterEqual(len(res["integration_defects_resolved"]), 4)
        self.assertIn("M11_Beta_QA_and_LQA (#339)", res["remaining_for_beta_rc_publish"])
        self.assertIn("M12_Release_Candidate (#340)", res["remaining_for_beta_rc_publish"])
        self.assertIn("M13_Release_and_Packaging (#341)", res["remaining_for_beta_rc_publish"])

        # Finding 1: verify all 50 chapter clears went through real production event triggers
        # with unmet-condition negative controls and engine-driven MNC2 transitions.
        self.assertEqual(res["production_trigger_clears"], 50)
        self.assertGreaterEqual(res["trigger_negative_controls_passed"], 55)

        pa = res["path_a_full_22_chapters"]
        self.assertEqual(pa["chapters_cleared"], 22)
        self.assertEqual(pa["optional_chapters_cleared"], ["CH-05X", "CH-18X"])
        self.assertEqual(pa["playable_roster_recruited"], 26)
        self.assertEqual(pa["ch18_gold"], 40800)
        self.assertEqual(pa["final_gold"], 42300)
        self.assertEqual(pa["shops_verified"], 7)
        self.assertEqual(pa["scripted_chests_verified"], 19)
        self.assertEqual(pa["villages_closed_via_event"], 12)
        self.assertGreaterEqual(pa["village_closure_neg_controls_passed"], 5)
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
        self.assertTrue(pb["bwl_sram_roundtrip_verified"])
        self.assertTrue(pb["bwl_sram_zero_neg_control"])
        self.assertTrue(pb["amelia_gameover_neg_control"])
        self.assertTrue(pb["amelia_gameover_via_defeat_talk"])
        self.assertTrue(pb["defeat_talk_non_lord_neg_control"])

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

    def test_m10_negative_control_character_ending_pointer_bounds(self) -> None:
        """Finding 5 negative controls: validate_character_ending_pointer must reject
        NULL, misaligned pointers, paired indices (0..43) when expecting solo, the
        CHARACTER_ENDING_NONE sentinel at index 70, and below/above-table pointers."""
        base = 0x089A065C
        stride = self.verifier.CHAR_ENDING_ENT_STRIDE
        self.assertEqual(stride, 8)

        # Valid boundaries
        self.assertEqual(
            self.verifier.validate_character_ending_pointer(base + 0 * stride, base, expect_kind="paired"),
            0,
        )
        self.assertEqual(
            self.verifier.validate_character_ending_pointer(base + 43 * stride, base, expect_kind="paired"),
            43,
        )
        self.assertEqual(
            self.verifier.validate_character_ending_pointer(base + 44 * stride, base, expect_kind="solo"),
            44,
        )
        self.assertEqual(
            self.verifier.validate_character_ending_pointer(base + 69 * stride, base, expect_kind="solo"),
            69,
        )

        # NULL pointer rejected
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "NULL"):
            self.verifier.validate_character_ending_pointer(0, base, expect_kind="solo")

        # Paired indices (0..43) rejected when solo expected
        for paired_idx in (0, 21, 43):
            with self.assertRaisesRegex(self.verifier.M10VerificationError, "expected solo ending index in 44..69"):
                self.verifier.validate_character_ending_pointer(base + paired_idx * stride, base, expect_kind="solo")

        # Solo index rejected when paired expected
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "expected paired ending index in 0..43"):
            self.verifier.validate_character_ending_pointer(base + 44 * stride, base, expect_kind="paired")

        # Misaligned pointers rejected
        for mis in (1, 2, 4, 7):
            with self.assertRaisesRegex(self.verifier.M10VerificationError, "misaligned"):
                self.verifier.validate_character_ending_pointer(base + 44 * stride + mis, base, expect_kind="solo")

        # CHARACTER_ENDING_NONE sentinel at index 70 rejected
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "CHARACTER_ENDING_NONE sentinel"):
            self.verifier.validate_character_ending_pointer(base + 70 * stride, base, expect_kind="solo")
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "CHARACTER_ENDING_NONE sentinel"):
            self.verifier.validate_character_ending_pointer(base + 70 * stride, base, expect_kind="any")

        # Below-table and out-of-table pointers rejected
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "below table base"):
            self.verifier.validate_character_ending_pointer(base - stride, base, expect_kind="solo")
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "out of table bounds"):
            self.verifier.validate_character_ending_pointer(base + 71 * stride, base, expect_kind="solo")
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "out of table bounds"):
            self.verifier.validate_character_ending_pointer(base + 500 * stride, base, expect_kind="solo")

    def test_m10_negative_controls_missing_artifacts_fail_closed(self) -> None:
        with self.verifier._m10_tempdir(REPO_ROOT, "grado-m10-neg-") as tmp:
            fake = pathlib.Path(tmp)
            with self.assertRaisesRegex(self.verifier.M10VerificationError, "missing built primary ROM or ELF"):
                self.verifier.check_m10_emulator(fake / "nope.gba", fake / "nope.elf", repo_root=REPO_ROOT)
            with self.assertRaisesRegex(self.verifier.M10VerificationError, "missing built ROM or ELF"):
                self.verifier.check_m10_profiles_and_budgets(
                    REPO_ROOT,
                    primary_rom=fake / "missing.gba",
                    primary_elf=fake / "missing.elf",
                )

    def test_m10_negative_control_compiled_save_epoch_strict(self) -> None:
        """Finding 2 negative controls: missing/wrong-size/OOB gGradoCompiledSaveCompatEpoch
        and a ROM/ELF pair with mutated compiled epoch (255 != 256) must raise M10VerificationError
        instead of falling back to expect_epoch."""
        dummy_rom = b"\x00" * 0x100
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "missing required gGradoCompiledSaveCompatEpoch"):
            self.verifier._read_compiled_save_compat_epoch(
                dummy_rom, {}, expect_epoch=256, rom_path=pathlib.Path("fake.gba"), elf_path=pathlib.Path("fake.elf")
            )
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "unexpected size 4"):
            self.verifier._read_compiled_save_compat_epoch(
                dummy_rom,
                {"gGradoCompiledSaveCompatEpoch": (0x08000010, 4)},
                expect_epoch=256,
                rom_path=pathlib.Path("fake.gba"),
                elf_path=pathlib.Path("fake.elf"),
            )
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "out of ROM bounds"):
            self.verifier._read_compiled_save_compat_epoch(
                dummy_rom,
                {"gGradoCompiledSaveCompatEpoch": (0x08000200, 2)},
                expect_epoch=256,
                rom_path=pathlib.Path("fake.gba"),
                elf_path=pathlib.Path("fake.elf"),
            )

        p_rom = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ROM
        p_elf = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ELF
        r_rom = REPO_ROOT / self.verifier.DEFAULT_REFERENCE_ROM
        r_elf = REPO_ROOT / self.verifier.DEFAULT_REFERENCE_ELF
        if not (p_rom.is_file() and p_elf.is_file() and r_rom.is_file() and r_elf.is_file()):
            self.skipTest("primary and/or reference release ROM/ELF not built")

        # End-to-end negative control: mutate gGradoCompiledSaveCompatEpoch (256 -> 255)
        # in BOTH a temp ROM copy and temp ELF copy so ELF-to-ROM binding passes and ONLY
        # the real ROM epoch check catches the mismatch!
        m0b = self.verifier._load_py("grado_m0b_neg_epoch", "examples/restoration-of-grado/m0b/qualify_m0b.py", REPO_ROOT)
        readelf = shutil.which("arm-none-eabi-readelf") or "arm-none-eabi-readelf"
        nm = shutil.which("arm-none-eabi-nm") or "arm-none-eabi-nm"
        secs = m0b._read_elf_sections(r_elf, readelf)
        syms = m0b._read_elf_symbols(r_elf, nm, repo_root=REPO_ROOT)
        epoch_addr, epoch_size = syms["gGradoCompiledSaveCompatEpoch"]
        self.assertEqual(epoch_size, 2)
        rom_off = epoch_addr - 0x08000000
        elf_off = None
        for sec in secs:
            if sec["addr"] <= epoch_addr < sec["addr"] + sec["size"] and sec["type"] != "NOBITS":
                elf_off = sec["offset"] + (epoch_addr - sec["addr"])
                break
        assert elf_off is not None

        with self.verifier._m10_tempdir(REPO_ROOT, "grado-m10-epoch-neg-") as tmp_str:
            tmp = pathlib.Path(tmp_str)
            mut_rom = tmp / "ref_bad_epoch.gba"
            mut_elf = tmp / "ref_bad_epoch.elf"
            rb = bytearray(r_rom.read_bytes())
            eb = bytearray(r_elf.read_bytes())
            self.assertEqual(struct.unpack_from("<H", rb, rom_off)[0], 256)
            self.assertEqual(struct.unpack_from("<H", eb, elf_off)[0], 256)
            struct.pack_into("<H", rb, rom_off, 255)
            struct.pack_into("<H", eb, elf_off, 255)
            mut_rom.write_bytes(bytes(rb))
            mut_elf.write_bytes(bytes(eb))
            with self.assertRaisesRegex(
                self.verifier.M10VerificationError,
                "compiled save compat epoch 255 != expected 256",
            ):
                self.verifier.check_m10_profiles_and_budgets(
                    REPO_ROOT,
                    primary_rom=p_rom,
                    primary_elf=p_elf,
                    reference_rom=mut_rom,
                    reference_elf=mut_elf,
                )

    def test_m10_negative_control_mismatched_rom_elf_pair_rejected(self) -> None:
        """Finding 4 negative controls: a ROM paired with a different or stale ELF
        (or a mutated PT_LOAD ROM byte) must be rejected by ELF-to-ROM byte binding."""
        p_rom = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ROM
        p_elf = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ELF
        r_rom = REPO_ROOT / self.verifier.DEFAULT_REFERENCE_ROM
        r_elf = REPO_ROOT / self.verifier.DEFAULT_REFERENCE_ELF
        if not (p_rom.is_file() and p_elf.is_file() and r_rom.is_file() and r_elf.is_file()):
            self.skipTest("primary and/or reference release ROM/ELF not built")

        # (a) Cross-profile mismatch: primary ROM paired with reference ELF.
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "ROM bytes do not match ELF"):
            self.verifier.check_m10_profiles_and_budgets(
                REPO_ROOT,
                primary_rom=p_rom,
                primary_elf=r_elf,
                reference_rom=r_rom,
                reference_elf=r_elf,
            )

        # (b) Same-profile stale pair: flip 1 byte inside a PT_LOAD ROM segment (outside 0xA0..0xBD header).
        with self.verifier._m10_tempdir(REPO_ROOT, "grado-m10-pair-neg-") as tmp_str:
            mut_rom = pathlib.Path(tmp_str) / "ref_mutated.gba"
            rb = bytearray(r_rom.read_bytes())
            rb[0x1000] ^= 0x01
            mut_rom.write_bytes(bytes(rb))
            with self.assertRaisesRegex(self.verifier.M10VerificationError, "ROM bytes do not match ELF"):
                self.verifier.check_m10_profiles_and_budgets(
                    REPO_ROOT,
                    primary_rom=p_rom,
                    primary_elf=p_elf,
                    reference_rom=mut_rom,
                    reference_elf=r_elf,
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
        self.assertTrue(pb["elf_rom_bound"])
        self.assertEqual(pb["save_compat_epoch"], 256)
        self.assertGreaterEqual(pb["msg_count"], 4417)
        self.assertGreater(pb["floating_rom_headroom_bytes"], 128 * 1024)
        self.assertGreater(pb["upper_bank_headroom_bytes"], 6 * 1024 * 1024)
        self.assertGreater(pb["ewram_headroom_bytes"], 0)
        self.assertGreaterEqual(pb["iwram_stack_headroom_bytes"], 4096)

        rb = res["reference_budget"]
        self.assertEqual(rb["rom_bytes"], 16 * 1024 * 1024)
        self.assertTrue(rb["elf_rom_bound"])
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

        # Stage 2: Carried-forward SRAM CH-05 -> CH-05X -> CH-06, shop, chest MapChange, CH-16 title fix
        s2 = res["stage2_mid_campaign_checkpoints"]
        self.assertEqual(s2["ch05_to_ch05x_mnc2"]["chapter_after"], 6)
        self.assertEqual(s2["ch05_to_ch05x_mnc2"]["gold_persisted"], 9500)
        self.assertEqual(s2["ch05_to_ch05x_mnc2"]["sram_saved_chapter"], 6)
        self.assertTrue(s2["ch05x_to_ch06_carried_sram"]["carried_from_sram"])
        self.assertEqual(s2["ch05x_to_ch06_carried_sram"]["chapter_after"], 7)
        self.assertEqual(s2["ch05x_to_ch06_carried_sram"]["sram_saved_chapter"], 7)
        self.assertEqual(s2["ch08_vendor_and_state"]["vendor_availability"], 1)
        self.assertEqual(s2["ch15_chest_and_gold"]["chest_command_availability"], 1)
        self.assertEqual(s2["ch15_chest_and_gold"]["gold_after"], 32000)
        self.assertTrue(s2["ch16_localized_title_fix"]["vanilla_narube_river_bug_eliminated"])

        # Stage 3: Carried-forward SRAM CH-18 -> CH-18X -> CH-FINAL -> MNC4 -> CharacterEndings
        #          PLUS optional-skipped carried-forward SRAM CH-18 -> CH-FINAL -> MNC4 -> solo fallback!
        s3t = res["stage3_endgame_transitions"]
        self.assertEqual(s3t["ch18_to_ch18x"]["chapter_after"], 20)
        self.assertEqual(s3t["ch18_to_ch18x"]["gold_after"], 40800)
        self.assertEqual(s3t["ch18_to_ch18x"]["sram_saved_chapter"], 20)
        self.assertTrue(s3t["ch18x_to_chfinal"]["carried_from_sram"])
        self.assertEqual(s3t["ch18x_to_chfinal"]["chapter_after"], 21)
        self.assertEqual(s3t["ch18x_to_chfinal"]["gold_persisted"], 40800)
        self.assertEqual(s3t["ch18x_to_chfinal"]["sram_saved_chapter"], 21)
        self.assertTrue(s3t["ch18_skip_to_chfinal"]["optional_ch18x_skipped"])
        self.assertEqual(s3t["ch18_skip_to_chfinal"]["chapter_after"], 21)
        self.assertEqual(s3t["ch18_skip_to_chfinal"]["gold_after"], 39800)
        self.assertEqual(s3t["ch18_skip_to_chfinal"]["sram_saved_chapter"], 21)

        s3d = res["stage3_endgame_directions_and_supports"]
        self.assertTrue(s3d["CENTRAL"]["carried_from_sram"])
        self.assertTrue(s3d["CENTRAL"]["ch18x_clear_carried"])
        self.assertTrue(s3d["CENTRAL"]["mnc4_complete"])
        self.assertTrue(s3d["CENTRAL"]["paired_card_active"])
        self.assertTrue(s3d["RECKONING"]["carried_from_sram"])
        self.assertFalse(s3d["RECKONING"]["ch18x_clear_carried"])
        self.assertTrue(s3d["RECKONING"]["mnc4_complete"])
        self.assertFalse(s3d["RECKONING"]["paired_card_active"])
        self.assertGreaterEqual(s3d["RECKONING"]["ending_entry_index"], 44)
        self.assertLessEqual(s3d["RECKONING"]["ending_entry_index"], 69)
        for loc in ("en", "ja", "zh-Hans"):
            self.assertTrue(res["stage3_endgame_trilingual"][loc]["box_dialogue_active"])
            self.assertTrue(res["stage3_endgame_trilingual"][loc]["mnc4_complete"])
            self.assertTrue(res["stage3_endgame_trilingual"][loc]["credits_active"])

        # Stage 4: True continuous single-session live ARM7TDMI target-ROM campaign chains
        s4 = res["stage4_continuous_target_rom_campaigns"]
        pa_live = s4["path_a_22ch"]
        self.assertTrue(pa_live["single_continuous_session"])
        self.assertEqual(pa_live["chapter_index_overwrites"], 0)
        self.assertEqual(pa_live["chapters_cleared"], 22)
        self.assertEqual(pa_live["chapter_sequence"], list(range(22)))
        self.assertTrue(pa_live["sram_continuity_verified"])
        self.assertTrue(pa_live["mnc4_complete"])
        self.assertTrue(pa_live["credits_seen"])
        self.assertTrue(pa_live["character_endings_active"])
        self.assertGreaterEqual(pa_live["ending_entry_index"], 44)
        self.assertLessEqual(pa_live["ending_entry_index"], 69)
        self.assertEqual(pa_live["flags"]["ch05x_open"], 1)
        self.assertEqual(pa_live["flags"]["ch05x_clear"], 1)
        self.assertEqual(pa_live["flags"]["ch18x_open"], 1)
        self.assertEqual(pa_live["flags"]["ch18x_clear"], 1)
        self.assertEqual(pa_live["flags"]["final_sealed"], 1)
        self.assertEqual(pa_live["flags"]["direction_onehot"], 0x1)

        pb_live = s4["path_b_20ch"]
        self.assertTrue(pb_live["single_continuous_session"])
        self.assertEqual(pb_live["chapter_index_overwrites"], 0)
        self.assertEqual(pb_live["chapters_cleared"], 20)
        self.assertEqual(
            pb_live["chapter_sequence"],
            [0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21],
        )
        self.assertTrue(pb_live["sram_continuity_verified"])
        self.assertTrue(pb_live["mnc4_complete"])
        self.assertTrue(pb_live["credits_seen"])
        self.assertTrue(pb_live["character_endings_active"])
        self.assertGreaterEqual(pb_live["ending_entry_index"], 44)
        self.assertLessEqual(pb_live["ending_entry_index"], 69)
        self.assertEqual(pb_live["flags"]["ch05x_open"], 0)
        self.assertEqual(pb_live["flags"]["ch05x_clear"], 0)
        self.assertEqual(pb_live["flags"]["ch18x_open"], 0)
        self.assertEqual(pb_live["flags"]["ch18x_clear"], 0)
        self.assertEqual(pb_live["flags"]["final_sealed"], 1)
        self.assertEqual(pb_live["flags"]["direction_onehot"], 0x8)


if __name__ == "__main__":
    unittest.main()
