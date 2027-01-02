"""Integrated Alpha qualification tests for Restoration of Grado M10 (#338 / TC-GRADO-M10-001)."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import shutil
import struct
import subprocess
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
        self.assertEqual(pa["ch18_gold"], 42300)
        self.assertEqual(pa["final_gold"], 43800)
        self.assertEqual(pa["shops_verified"], 8)
        self.assertEqual(pa["scripted_chests_verified"], 19)
        self.assertEqual(pa["villages_closed_via_event"], 12)
        self.assertGreaterEqual(pa["village_closure_neg_controls_passed"], 5)
        self.assertEqual(pa["paired_ending_cards"], 2)
        self.assertEqual(pa["solo_ending_cards"], 22)

        pb = res["path_b_20_chapters_retreat_matrix"]
        self.assertEqual(pb["chapters_cleared"], 20)
        self.assertEqual(pb["optional_chapters_skipped"], ["CH-05X", "CH-18X"])
        self.assertEqual(pb["final_gold"], 41300)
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
        self.assertTrue(res["armory_shop_plan_verified"])
        self.assertEqual(res["armory_zero_owned_final_elixirs"], 2)
        self.assertEqual(res["armory_one_owned_final_elixirs"], 2)
        self.assertEqual(res["chapter_destpos_markers_verified"], 22)
        self.assertTrue(res["chapter_destpos_neg_control_passed"])
        self.assertEqual(res["defeat_talk_playable_matrix_verified"], 26 * 22)
        self.assertEqual(res["defeat_talk_named_officers_verified"], 2)
        self.assertTrue(res["defeat_talk_neg_control_passed"])
        self.assertEqual(res["returning_join_chapters_verified"], 6)
        self.assertEqual(res["returning_join_skip_chapters_verified"], 6)
        self.assertEqual(res["returning_join_allies_verified"], 13)
        self.assertEqual(res["returning_join_neg_controls_passed"], 3)
        self.assertEqual(res["reinforce_warn_checks_verified"], 35)
        self.assertEqual(res["reinforce_warn_neg_controls_verified"], 12)
        self.assertEqual(res["opening_map_sprites_chapters_verified"], 22)
        self.assertEqual(res["visible_cursor_sites_verified"], 16)
        self.assertEqual(res["visible_cursor_neg_controls_verified"], 8)
        self.assertEqual(res["recruit_join_bgm_scripts_verified"], 18)
        self.assertEqual(res["recruit_join_bgm_allies_verified"], 23)
        self.assertEqual(res["recruit_join_bgm_neg_controls_verified"], 15)
        self.assertEqual(res["hidden_treasure_opening_hints_verified"], 1)
        self.assertEqual(res["hidden_treasure_opening_hint_neg_controls_verified"], 2)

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

    def test_m10_negative_control_en_backup_rejected_as_primary(self) -> None:
        """Finding 1 (4946772873) negative control: a mutually matching English-only en-backup
        ROM/ELF pair (same 32 MiB size, title GRADO RESTOR, epoch 256, message count, and exact
        PT_LOAD ELF-to-ROM binding) MUST be rejected when inspecting for trilingual primary!
        Also verifies ABI and default_locale mismatches are rejected."""
        p_rom = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ROM
        p_elf = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ELF
        r_rom = REPO_ROOT / self.verifier.DEFAULT_REFERENCE_ROM
        r_elf = REPO_ROOT / self.verifier.DEFAULT_REFERENCE_ELF
        if not (p_rom.is_file() and p_elf.is_file() and r_rom.is_file() and r_elf.is_file()):
            self.skipTest("primary and/or reference release ROM/ELF not built")

        from scripts.modernize.expansion_config import load_identity
        from scripts.modernize.verify_rom_header import (
            EXPANSION_METADATA_FIELDS,
            EXPANSION_METADATA_STRUCT,
            find_expansion_metadata,
        )

        m0b = self.verifier._load_py("grado_m0b_neg_meta", "examples/restoration-of-grado/m0b/qualify_m0b.py", REPO_ROOT)
        readelf = shutil.which("arm-none-eabi-readelf") or "arm-none-eabi-readelf"
        secs = m0b._read_elf_sections(p_elf, readelf)

        orig_rom = p_rom.read_bytes()
        orig_elf = p_elf.read_bytes()
        meta_rom_off = find_expansion_metadata(orig_rom)
        meta_vaddr = 0x08000000 + meta_rom_off
        meta_elf_off = None
        for sec in secs:
            if sec["addr"] <= meta_vaddr < sec["addr"] + sec["size"] and sec["type"] != "NOBITS":
                meta_elf_off = sec["offset"] + (meta_vaddr - sec["addr"])
                break
        assert meta_elf_off is not None
        meta_size = EXPANSION_METADATA_STRUCT.size
        orig_meta_raw = orig_rom[meta_rom_off : meta_rom_off + meta_size]
        self.assertEqual(orig_elf[meta_elf_off : meta_elf_off + meta_size], orig_meta_raw)
        orig_vals = list(EXPANSION_METADATA_STRUCT.unpack(orig_meta_raw))
        field_idx = {name: i for i, name in enumerate(EXPANSION_METADATA_FIELDS)}

        en_ident = load_identity(
            REPO_ROOT / "config.mk",
            config_preset="release",
            abi="aapcs",
            rom_size=None,
            project="restoration-of-grado",
            project_profile="en-backup",
            repo_root=REPO_ROOT,
        )

        def _make_mutated_pair(td: pathlib.Path, tag: str, overrides: dict[str, object]) -> tuple[pathlib.Path, pathlib.Path]:
            vals = list(orig_vals)
            for k, v in overrides.items():
                vals[field_idx[k]] = v
            patched = EXPANSION_METADATA_STRUCT.pack(*vals)
            rb = bytearray(orig_rom)
            eb = bytearray(orig_elf)
            rb[meta_rom_off : meta_rom_off + meta_size] = patched
            eb[meta_elf_off : meta_elf_off + meta_size] = patched
            mp_rom = td / f"{tag}.gba"
            mp_elf = td / f"{tag}.elf"
            mp_rom.write_bytes(bytes(rb))
            mp_elf.write_bytes(bytes(eb))
            # Prove the pair is mutually ELF-to-ROM bound!
            m0b.verify_elf_rom_binding(mp_rom, mp_elf, label=tag, work_dir=td)
            return mp_rom, mp_elf

        with self.verifier._m10_tempdir(REPO_ROOT, "grado-m10-enbackup-neg-") as tmp_str:
            td = pathlib.Path(tmp_str)

            # (a) Mutually matching en-backup ROM/ELF pair (enabled_locale_mask=0x01, en-backup fingerprint)
            en_rom, en_elf = _make_mutated_pair(
                td,
                "en_backup_match",
                {
                    "config_fingerprint": en_ident.config_fingerprint.encode("ascii").ljust(17, b"\x00"),
                    "enabled_locale_mask": en_ident.enabled_locale_mask,
                    "default_locale_id": en_ident.default_locale_id,
                },
            )
            with self.assertRaisesRegex(
                self.verifier.M10VerificationError,
                "header/metadata verification failed.*(config_fingerprint|enabled_locale_mask)",
            ):
                self.verifier.check_m10_profiles_and_budgets(
                    REPO_ROOT,
                    primary_rom=en_rom,
                    primary_elf=en_elf,
                    reference_rom=r_rom,
                    reference_elf=r_elf,
                )

            # (b) Same fingerprint/mask except ABI mutated to apcs-gnu
            abi_rom, abi_elf = _make_mutated_pair(
                td,
                "abi_mismatch",
                {"abi": b"apcs-gnu".ljust(12, b"\x00")},
            )
            with self.assertRaisesRegex(
                self.verifier.M10VerificationError,
                "header/metadata verification failed.*abi",
            ):
                self.verifier._inspect_built_artifact(
                    abi_rom,
                    abi_elf,
                    expect_profile="primary",
                    expect_rom_bytes=32 * 1024 * 1024,
                    expect_epoch=256,
                    expect_title="GRADO RESTOR",
                    expect_locale_bank=True,
                    repo_root=REPO_ROOT,
                )

            # (c) Default locale mutated to ja (1) instead of en (0)
            loc_rom, loc_elf = _make_mutated_pair(
                td,
                "default_locale_mismatch",
                {"default_locale_id": 1},
            )
            with self.assertRaisesRegex(
                self.verifier.M10VerificationError,
                "header/metadata verification failed.*default_locale_id",
            ):
                self.verifier._inspect_built_artifact(
                    loc_rom,
                    loc_elf,
                    expect_profile="primary",
                    expect_rom_bytes=32 * 1024 * 1024,
                    expect_epoch=256,
                    expect_title="GRADO RESTOR",
                    expect_locale_bank=True,
                    repo_root=REPO_ROOT,
                )

    def test_m10_driver_terrain_passability_matches_production_movecost(self) -> None:
        """Finding 2 (4946772940): live campaign driver derives terrain passability from the
        moved unit's live pClassData->pMovCostTable[0] (27/30/34 impassable; 32/36/62 passable)."""
        rom_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ROM
        elf_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ELF
        if not rom_path.is_file() or not elf_path.is_file():
            self.skipTest(f"primary release ROM not built at {rom_path}")

        res = self.verifier.check_m10_driver_terrain_passability(rom_path, elf_path, repo_root=REPO_ROOT)
        self.assertTrue(res["all_passed"])
        self.assertEqual(res["ram_mutations"], 0)
        by_id = {t["id"]: t for t in res["terrains"]}
        for imp_id in (27, 30, 34):
            self.assertFalse(by_id[imp_id]["passable"])
            self.assertEqual(by_id[imp_id]["mov_cost"], -1)
        for pass_id in (32, 36, 62):
            self.assertTrue(by_id[pass_id]["passable"])
            self.assertEqual(by_id[pass_id]["mov_cost"], 1)

    def test_m10_negative_control_sram_cold_reload_catches_state_loss(self) -> None:
        """Finding 3 (4946773020) negative controls: corrupting unit_support, perm_flag,
        unit_pid, gold (even while preserving chapterIndex and recomputing checksum32), or
        raw_checksum in SRAM before cold reboot MUST fail the reload continuity verifier."""
        rom_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ROM
        elf_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ELF
        if not rom_path.is_file() or not elf_path.is_file():
            self.skipTest(f"primary release ROM not built at {rom_path}")

        res = self.verifier.check_m10_sram_cold_reload_corruption_neg_controls(
            rom_path, elf_path, repo_root=REPO_ROOT
        )
        self.assertEqual(
            set(res.keys()),
            {"unit_support", "perm_flag", "unit_pid", "gold", "raw_checksum"},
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
        self.assertEqual(pb["profile"], "primary")
        self.assertEqual(pb["abi"], "aapcs")
        self.assertEqual(pb["config_preset"], "release")
        self.assertEqual(pb["enabled_locales"], ["en", "ja", "zh-Hans"])
        self.assertEqual(pb["default_locale"], "en")
        self.assertEqual(pb["enabled_locale_mask"], 0x07)
        self.assertTrue(pb["metadata_bound"])
        self.assertEqual(pb["rom_bytes"], 32 * 1024 * 1024)
        self.assertTrue(pb["elf_rom_bound"])
        self.assertEqual(pb["save_compat_epoch"], 256)
        self.assertGreaterEqual(pb["msg_count"], 4417)
        self.assertGreater(pb["floating_rom_headroom_bytes"], 128 * 1024)
        self.assertGreater(pb["upper_bank_headroom_bytes"], 6 * 1024 * 1024)
        self.assertGreater(pb["ewram_headroom_bytes"], 0)
        self.assertGreaterEqual(pb["iwram_stack_headroom_bytes"], 4096)

        rb = res["reference_budget"]
        self.assertEqual(rb["profile"], "reference")
        self.assertEqual(rb["abi"], "aapcs")
        self.assertEqual(rb["config_preset"], "release")
        self.assertEqual(rb["enabled_locales"], ["en"])
        self.assertEqual(rb["default_locale"], "en")
        self.assertEqual(rb["enabled_locale_mask"], 0x01)
        self.assertTrue(rb["metadata_bound"])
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
            self.assertEqual(s1["starting_gold"], 1500)
            self.assertEqual(s1["active_blue_squad_loaded"], 3)

        # Stage 2: Carried-forward SRAM CH-05 -> CH-05X -> CH-06, shop, chest MapChange, CH-16 title fix
        s2 = res["stage2_mid_campaign_checkpoints"]
        self.assertEqual(s2["ch05_to_ch05x_mnc2"]["chapter_after"], 6)
        self.assertEqual(s2["ch05_to_ch05x_mnc2"]["gold_persisted"], 9500)
        self.assertEqual(s2["ch05_to_ch05x_mnc2"]["sram_saved_chapter"], 6)
        self.assertTrue(s2["ch05x_to_ch06_carried_sram"]["carried_from_sram"])
        self.assertEqual(s2["ch05x_to_ch06_carried_sram"]["chapter_after"], 7)
        self.assertEqual(s2["ch05x_to_ch06_carried_sram"]["sram_saved_chapter"], 7)
        self.assertEqual(s2["ch08_armory_and_state"]["armory_availability"], 1)
        self.assertIsNone(s2["ch08_armory_and_state"]["vendor_availability"])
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

        # Stage 4a: Production terrain passability self-test (Finding 2)
        t_res = res["stage4_terrain_passability_self_test"]
        self.assertTrue(t_res["all_passed"])
        self.assertEqual(t_res["ram_mutations"], 0)

        # Stage 4b: RAM-assisted transition_smoke chains WITH true cold-reboot SRAM reloads (Findings 3 & 4)
        s4_smoke = res["stage4_transition_smoke"]
        pa_live = s4_smoke["smoke_path_a_22ch"]
        self.assertEqual(pa_live["run_kind"], "transition_smoke")
        self.assertTrue(pa_live["ram_assisted_transition_smoke"])
        self.assertFalse(pa_live["proves_legal_playability"])
        self.assertGreater(pa_live["ram_mutations"], 0)
        self.assertEqual(pa_live["chapter_index_overwrites"], 0)
        self.assertEqual(pa_live["chapters_cleared"], 22)
        self.assertEqual(pa_live["chapter_sequence"], list(range(22)))
        self.assertEqual(pa_live["cold_sram_reloads"], 21)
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

        pb_live = s4_smoke["smoke_path_b_20ch"]
        self.assertEqual(pb_live["run_kind"], "transition_smoke")
        self.assertTrue(pb_live["ram_assisted_transition_smoke"])
        self.assertFalse(pb_live["proves_legal_playability"])
        self.assertGreater(pb_live["ram_mutations"], 0)
        self.assertEqual(pb_live["chapter_index_overwrites"], 0)
        self.assertEqual(pb_live["chapters_cleared"], 20)
        self.assertEqual(
            pb_live["chapter_sequence"],
            [0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21],
        )
        self.assertEqual(pb_live["cold_sram_reloads"], 19)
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

        # Stage 4c: TRUE ZERO-CHEAT legal GBA-keypad gameplay campaigns — BOTH 22-ch full AND 20-ch main!
        self.assertTrue(res["legal_playable_alpha_verified"])
        self.assertEqual(res["remaining_alpha_criteria"], [])

        s4_legal = res["stage4_legal_gameplay_campaigns"]

        lf = s4_legal["legal_full_22ch"]
        self.assertEqual(lf["run_kind"], "legal_gameplay_campaign")
        self.assertEqual(lf["mode"], "legal_full")
        self.assertFalse(lf["ram_assisted_transition_smoke"])
        self.assertEqual(lf["ram_mutations"], 0)
        self.assertEqual(lf["chapter_index_overwrites"], 0)
        self.assertTrue(lf["options_set_via_keypad"])
        self.assertTrue(lf["legal_playable_alpha_verified"])
        self.assertTrue(lf["sequence_matches_mode"])
        self.assertEqual(lf["stop_reason"], "completed")
        self.assertEqual(lf["failed_chapter"], -1)
        self.assertEqual(lf["chapters_cleared"], 22)
        self.assertEqual(lf["chapter_sequence"], list(range(22)))
        self.assertEqual(lf["cold_sram_reloads"], 21)
        self.assertTrue(lf["sram_continuity_verified"])
        self.assertTrue(lf["mnc4_complete"])
        self.assertTrue(lf["credits_seen"])
        self.assertTrue(lf["character_endings_active"])
        self.assertGreaterEqual(lf["ending_entry_index"], 44)
        self.assertLessEqual(lf["ending_entry_index"], 69)
        self.assertEqual(lf["flags"]["ch05x_open"], 1)
        self.assertEqual(lf["flags"]["ch05x_clear"], 1)
        self.assertEqual(lf["flags"]["ch18x_open"], 1)
        self.assertEqual(lf["flags"]["ch18x_clear"], 1)
        self.assertEqual(lf["flags"]["final_sealed"], 1)
        self.assertEqual(lf["flags"]["direction_onehot"], 0x1)

        lm = s4_legal["legal_main_20ch"]
        self.assertEqual(lm["run_kind"], "legal_gameplay_campaign")
        self.assertEqual(lm["mode"], "legal_main")
        self.assertFalse(lm["ram_assisted_transition_smoke"])
        self.assertEqual(lm["ram_mutations"], 0)
        self.assertEqual(lm["chapter_index_overwrites"], 0)
        self.assertTrue(lm["options_set_via_keypad"])
        self.assertTrue(lm["legal_playable_alpha_verified"])
        self.assertTrue(lm["sequence_matches_mode"])
        self.assertEqual(lm["stop_reason"], "completed")
        self.assertEqual(lm["failed_chapter"], -1)
        self.assertEqual(lm["chapters_cleared"], 20)
        self.assertEqual(
            lm["chapter_sequence"],
            [0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21],
        )
        self.assertEqual(lm["cold_sram_reloads"], 19)
        self.assertTrue(lm["sram_continuity_verified"])
        self.assertTrue(lm["mnc4_complete"])
        self.assertTrue(lm["credits_seen"])
        self.assertTrue(lm["character_endings_active"])
        self.assertGreaterEqual(lm["ending_entry_index"], 44)
        self.assertLessEqual(lm["ending_entry_index"], 69)
        self.assertEqual(lm["flags"]["ch05x_open"], 0)
        self.assertEqual(lm["flags"]["ch05x_clear"], 0)
        self.assertEqual(lm["flags"]["ch18x_open"], 0)
        self.assertEqual(lm["flags"]["ch18x_clear"], 0)
        self.assertEqual(lm["flags"]["final_sealed"], 1)
        self.assertEqual(lm["flags"]["direction_onehot"], 0x8)

    def test_m10_negative_control_incomplete_or_wrong_mode_legal_campaign_rejected(self) -> None:
        """Findings 4957729774 & 4957729817 negative controls:
          1. A partial defeated run (e.g. 17 chapters ending in game_over_lord_defeated)
             MUST fail M10 legal qualification.
          2. A 20-chapter main-only sequence passed as legal_full (even with
             legal_playable_alpha_verified spoofed True) MUST fail M10 qualification.
          3. A 22-chapter full sequence passed as legal_main, or non-zero ram_mutations,
             MUST fail M10 qualification.
          4. Executing the live C driver binary in --mode legal_full with --max-chapters 1
             MUST exit non-zero and emit legal_playable_alpha_verified=false and
             sequence_matches_mode=false with ram_mutations=0."""
        base = 0x089A065C
        valid_solo_ptr = f"0x{base + 44 * 8:08x}"

        def _make_rec(seq: list[int], mode: str, flags: dict[str, int]) -> dict[str, object]:
            return {
                "run_kind": "legal_gameplay_campaign",
                "mode": mode,
                "ram_assisted_transition_smoke": False,
                "ram_mutations": 0,
                "chapter_index_overwrites": 0,
                "options_set_via_keypad": True,
                "chapters_cleared": len(seq),
                "chapter_sequence": list(seq),
                "sequence_matches_mode": True,
                "cold_sram_reloads": max(0, len(seq) - 1),
                "sram_continuity_verified": True,
                "mnc4_complete": True,
                "credits_seen": True,
                "character_endings_active": True,
                "ending_entry_ptr": valid_solo_ptr,
                "flags": dict(flags),
                "legal_playable_alpha_verified": True,
                "stop_reason": "completed",
                "failed_chapter": -1,
                "chapters": [
                    {
                        "chapter_index": ch,
                        "cold_reloaded": (i >= 1),
                        "sram_state_verified": (i >= 1),
                        "verified_blue_units": (5 if i >= 1 else 0),
                    }
                    for i, ch in enumerate(seq)
                ],
            }

        seq_full = self.verifier.EXPECTED_CONTINUOUS_PATH_A_SEQ
        seq_main = self.verifier.EXPECTED_CONTINUOUS_PATH_B_SEQ
        flags_full = self.verifier.EXPECTED_LEGAL_PATH_A_FLAGS
        flags_main = self.verifier.EXPECTED_LEGAL_PATH_B_FLAGS

        # (a) Partial 17-chapter run ending in game_over_lord_defeated MUST fail.
        partial_17 = _make_rec(seq_main[:17], "legal_main", {**flags_main, "final_sealed": 0})
        partial_17["legal_playable_alpha_verified"] = False
        partial_17["sequence_matches_mode"] = False
        partial_17["mnc4_complete"] = False
        partial_17["credits_seen"] = False
        partial_17["character_endings_active"] = False
        partial_17["ending_entry_ptr"] = "0x00000000"
        partial_17["stop_reason"] = "game_over_lord_defeated"
        partial_17["failed_chapter"] = 18
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "incomplete legal campaign"):
            self.verifier.validate_legal_gameplay_campaign_record(
                partial_17,
                expected_mode="legal_main",
                expected_seq=seq_main,
                expected_flags=flags_main,
                char_endings_table_addr=base,
            )

        # (b) 20-chapter main-only sequence submitted as legal_full (even with spoofed True!) MUST fail.
        main_as_full = _make_rec(seq_main, "legal_full", flags_full)
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "chapter sequence mismatch"):
            self.verifier.validate_legal_gameplay_campaign_record(
                main_as_full,
                expected_mode="legal_full",
                expected_seq=seq_full,
                expected_flags=flags_full,
                char_endings_table_addr=base,
            )

        # (c) 22-chapter sequence submitted as legal_main MUST fail.
        full_as_main = _make_rec(seq_full, "legal_main", flags_main)
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "chapter sequence mismatch"):
            self.verifier.validate_legal_gameplay_campaign_record(
                full_as_main,
                expected_mode="legal_main",
                expected_seq=seq_main,
                expected_flags=flags_main,
                char_endings_table_addr=base,
            )

        # (d) Non-zero ram_mutations MUST fail.
        cheated = _make_rec(seq_full, "legal_full", flags_full)
        cheated["ram_mutations"] = 1
        with self.assertRaisesRegex(self.verifier.M10VerificationError, "ram_mutations=1 != 0"):
            self.verifier.validate_legal_gameplay_campaign_record(
                cheated,
                expected_mode="legal_full",
                expected_seq=seq_full,
                expected_flags=flags_full,
                char_endings_table_addr=base,
            )

        # (e) Live C driver binary negative control: truncated --mode legal_full --max-chapters 1
        #     MUST exit non-zero, keep ram_mutations == 0, and fail validation.
        rom_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ROM
        elf_path = REPO_ROOT / self.verifier.DEFAULT_PRIMARY_ELF
        if rom_path.is_file() and elf_path.is_file():
            with self.verifier._m10_tempdir(REPO_ROOT, "grado-m10-legal-neg-") as td_str:
                td = pathlib.Path(td_str)
                drv, syms, blank, ce_tbl = self.verifier._compile_m10_driver_and_syms(
                    td, elf_path, repo_root=REPO_ROOT
                )
                cp = subprocess.run(
                    [
                        str(drv),
                        "--rom", str(rom_path),
                        "--mode", "legal_full",
                        "--difficulty", "easy",
                        "--max-chapters", "1",
                        "--max-wall-sec", "60",
                        "--sram-in", str(blank),
                        "--sram-work", str(td / "work.sav"),
                        "--syms", str(syms),
                    ],
                    cwd=REPO_ROOT,
                    capture_output=True,
                    text=True,
                    timeout=90,
                    check=False,
                )
                self.assertNotEqual(cp.returncode, 0)
                rec = json.loads(cp.stdout.strip())
                self.assertEqual(rec["ram_mutations"], 0)
                self.assertFalse(rec["legal_playable_alpha_verified"])
                self.assertFalse(rec["sequence_matches_mode"])
                self.assertEqual(rec["chapters_cleared"], 1)
                with self.assertRaisesRegex(self.verifier.M10VerificationError, "incomplete legal campaign"):
                    self.verifier.validate_legal_gameplay_campaign_record(
                        rec,
                        expected_mode="legal_full",
                        expected_seq=seq_full,
                        expected_flags=flags_full,
                        char_endings_table_addr=ce_tbl,
                    )


if __name__ == "__main__":
    unittest.main()
