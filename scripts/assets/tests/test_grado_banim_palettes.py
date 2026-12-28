"""Verification for Restoration of Grado 8 original character battle animation palettes (#679 / TC-GRADO-BANIM-PALETTES-001)."""

from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
GRADO_DIR = ROOT / "examples/restoration-of-grado"
STOCK_PAL_DIR = ROOT / "graphics/banim/character_palette"
GRADO_PAL_DIR = STOCK_PAL_DIR / "grado"
PRIMARY_ROM = ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba"
PRIMARY_ELF = ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf"
GBAGFX = ROOT / "tools/gbagfx/gbagfx"

if str(GRADO_DIR / "assets/static") not in sys.path:
    sys.path.insert(0, str(GRADO_DIR / "assets/static"))
import build_grado_banim_palettes as pal_gen  # noqa: E402
import render_grado_banim_previews as preview_gen  # noqa: E402

# Stock generic class .agbpal stems for distinctness checks across all 23 classes
CLASS_GENERIC_PAL: dict[str, str] = {
    "CLASS_ARMOR_KNIGHT": "banim_armm_sp1",
    "CLASS_GENERAL": "banim_genm_al1",
    "CLASS_GREAT_KNIGHT": "banim_grkm_sw1",
    "CLASS_CAVALIER": "banim_sokm_sp1",
    "CLASS_PALADIN": "banim_pakm_sw1",
    "CLASS_ARCHER_F": "banim_arcf_ar1",
    "CLASS_SNIPER_F": "banim_snif_ar1",
    "CLASS_RANGER_F": "banim_forf_ar1",
    "CLASS_THIEF": "banim_thim_sw1",
    "CLASS_ASSASSIN": "banim_asnm_sw1",
    "CLASS_ROGUE": "banim_rogm_sw1",
    "CLASS_MAGE_F": "banim_magf_mg1",
    "CLASS_SAGE_F": "banim_sagf_mg1",
    "CLASS_MAGE_KNIGHT_F": "banim_mgkf_mg1_2",
    "CLASS_WYVERN_RIDER": "banim_drkm_sp1",
    "CLASS_WYVERN_LORD": "banim_drmm_sp1_2",
    "CLASS_WYVERN_KNIGHT": "banim_wykm_sp1",
    "CLASS_FIGHTER": "banim_figm_ax1",
    "CLASS_HERO": "banim_bram_sw1",
    "CLASS_WARRIOR": "banim_warm_ax1",
    "CLASS_CLERIC": "banim_prif_ro1",
    "CLASS_BISHOP_F": "banim_bisf_mg1",
    "CLASS_VALKYRIE": "banim_valf_mg1_2",
}

EXPECTED_PROVIDERS = {
    "src/banim_pal_chara.c=examples/restoration-of-grado/providers/banim_pal_chara.c",
    "src/classchg-data.c=examples/restoration-of-grado/providers/classchg-data.c",
    "src/data/data_banim_pal.c=examples/restoration-of-grado/providers/data_banim_pal.c",
}


def _parse_enum_constants(header_path: Path, prefix: str) -> dict[str, int]:
    text = header_path.read_text(encoding="utf-8")
    out: dict[str, int] = {}
    for m in re.finditer(rf"\b({prefix}\w+)\s*=\s*(0x[0-9A-Fa-f]+|\d+)", text):
        out[m.group(1)] = int(m.group(2), 0)
    return out


def _eval_make_var(var_name: str, project: str, profile: str | None = None) -> list[str]:
    cmd = [
        "make", "-sf", "project_selection.mk",
        f"--eval=probe:;@printf '%s\\n' '$({var_name})'",
        "probe",
        f"FE8_PROJECT={project}",
    ]
    if profile is not None:
        cmd.append(f"FE8_PROJECT_PROFILE={profile}")
    res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=True, timeout=30)
    return res.stdout.strip().split()


def _lz77_decompress(blob: bytes, offset: int = 0) -> bytes:
    if blob[offset] != 0x10:
        raise ValueError(f"Expected LZ77 magic 0x10 at offset 0x{offset:X}, got 0x{blob[offset]:02X}")
    size = int.from_bytes(blob[offset + 1 : offset + 4], "little")
    out = bytearray()
    pos = offset + 4
    while len(out) < size:
        flags = blob[pos]
        pos += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flags & (0x80 >> bit):
                hi, lo = blob[pos], blob[pos + 1]
                pos += 2
                length = ((hi >> 4) & 0xF) + 3
                disp = (((hi & 0xF) << 8) | lo) + 1
                for _ in range(length):
                    out.append(out[-disp])
            else:
                out.append(blob[pos])
                pos += 1
    return bytes(out)


def _decode_banks(raw: bytes) -> list[list[int]]:
    if len(raw) != 160:
        raise AssertionError(f"Expected 160-byte 5-bank .agbpal, got {len(raw)}")
    return [
        [struct.unpack_from("<H", raw, b * 32 + i * 2)[0] for i in range(16)]
        for b in range(5)
    ]


def _elf_symbols(elf_path: Path) -> dict[str, int]:
    res = subprocess.run(
        ["arm-none-eabi-nm", "-n", "--defined-only", str(elf_path)],
        cwd=ROOT, capture_output=True, text=True, check=True, timeout=30,
    )
    syms: dict[str, int] = {}
    for line in res.stdout.splitlines():
        parts = line.strip().split()
        if len(parts) == 3:
            syms[parts[2]] = int(parts[0], 16)
    return syms


def _read_obj_section(obj_path: Path, section_name: str) -> bytes:
    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as tf:
        tmp = Path(tf.name)
    try:
        subprocess.run(
            ["arm-none-eabi-objcopy", "-O", "binary", "-j", section_name, str(obj_path), str(tmp)],
            cwd=ROOT, capture_output=True, check=True, timeout=30,
        )
        return tmp.read_bytes()
    finally:
        tmp.unlink(missing_ok=True)


def _read_obj_symbols_with_sizes(obj_path: Path) -> dict[str, tuple[int, int]]:
    res = subprocess.run(
        ["arm-none-eabi-nm", "-S", "--defined-only", str(obj_path)],
        cwd=ROOT, capture_output=True, text=True, check=True, timeout=30,
    )
    out: dict[str, tuple[int, int]] = {}
    for line in res.stdout.splitlines():
        parts = line.strip().split()
        if len(parts) == 4:
            out[parts[3]] = (int(parts[0], 16), int(parts[1], 16))
    return out


def _read_banim_pal_table_entries(obj_path: Path) -> list[tuple[bytes, str]]:
    """Extract ordered (12-byte tag, target symbol) entries from compiled .data.banim_pal_ptr_table."""
    tbl_raw = _read_obj_section(obj_path, ".data.banim_pal_ptr_table")
    if len(tbl_raw) % 16 != 0:
        raise AssertionError(f"Unexpected .data.banim_pal_ptr_table size {len(tbl_raw)}")
    res = subprocess.run(
        ["arm-none-eabi-objdump", "-r", "-j", ".data.banim_pal_ptr_table", str(obj_path)],
        cwd=ROOT, capture_output=True, text=True, check=True, timeout=30,
    )
    relocs: dict[int, str] = {}
    for line in res.stdout.splitlines():
        m = re.match(r"^\s*([0-9A-Fa-f]+)\s+R_ARM_ABS32\s+(\S+)\s*$", line)
        if m:
            relocs[int(m.group(1), 16)] = m.group(2)
    entries: list[tuple[bytes, str]] = []
    for idx in range(len(tbl_raw) // 16):
        ent_off = idx * 16
        tag12 = tbl_raw[ent_off : ent_off + 12]
        ptr_off = ent_off + 12
        if ptr_off not in relocs:
            raise AssertionError(f"Missing R_ARM_ABS32 relocation at table index {idx} (offset 0x{ptr_off:X})")
        entries.append((tag12, relocs[ptr_off]))
    return entries


def _compile_arm_obj(arm_gcc: str, src: Path, out_obj: Path) -> None:
    cmd = [
        arm_gcc, "-mcpu=arm7tdmi", "-mthumb", "-mthumb-interwork",
        "-std=gnu11", "-ffreestanding", "-fno-builtin", "-fno-common",
        "-DMODERN=1", "-DNONMATCHING=1", "-DBUGFIX=1",
        "-Iinclude", "-I.", "-O2", "-c", str(src), "-o", str(out_obj),
    ]
    res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        raise AssertionError(f"Failed to compile {src}:\n{res.stderr}")


def _parse_incbin_bindings(src_path: Path) -> dict[str, str]:
    """Parse (symbol -> incbin path) bindings from a data_banim_pal.c translation unit."""
    text = src_path.read_text(encoding="utf-8")
    out: dict[str, str] = {}
    for m in re.finditer(r"\b(banim_pal_\w+)\s*\[\]\s*=\s*INCBIN_U8\(\s*\"([^\"]+)\"\s*\)", text):
        sym, path = m.group(1), m.group(2)
        if sym in out:
            raise AssertionError(f"Duplicate symbol {sym} in {src_path}")
        out[sym] = path
    return out


def _assert_stock_palette_table_preserved(
    stock_entries: list[tuple[bytes, str]],
    candidate_entries: list[tuple[bytes, str]],
) -> None:
    if len(candidate_entries) < len(stock_entries):
        raise AssertionError(
            f"Candidate palette table shrank ({len(candidate_entries)} < {len(stock_entries)})"
        )
    for idx, (stock_tag, stock_sym) in enumerate(stock_entries):
        cand_tag, cand_sym = candidate_entries[idx]
        if cand_tag != stock_tag or cand_sym != stock_sym:
            raise AssertionError(
                f"Stock palette table entry {idx} drifted: "
                f"expected ({stock_tag!r}, {stock_sym!r}), got ({cand_tag!r}, {cand_sym!r})"
            )


class GradoBanimPaletteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.char_ids = _parse_enum_constants(ROOT / "include/constants/characters.h", "CHARACTER_")
        cls.class_ids = _parse_enum_constants(ROOT / "include/constants/classes.h", "CLASS_")

    def test_24_grado_banim_palettes_format_banks_and_determinism(self) -> None:
        """All 24 Grado .agbpal files match the deterministic generator, follow FE8 5-bank rules, and round-trip through gbagfx."""
        self.assertEqual(len(pal_gen.GRADO_BANIM_PALETTE_SPECS), 24)
        self.assertEqual(pal_gen.check_all(), [])

        # Confirm exact coverage of all 8 original playable Grado characters x 3 promotion-tree classes
        by_char: dict[str, list[pal_gen.GradoBanimPaletteSpec]] = {}
        seen_indices: set[int] = set()
        seen_symbols: set[str] = set()
        for spec in pal_gen.GRADO_BANIM_PALETTE_SPECS:
            by_char.setdefault(spec.slug, []).append(spec)
            self.assertNotIn(spec.table_index, seen_indices)
            self.assertNotIn(spec.symbol, seen_symbols)
            seen_indices.add(spec.table_index)
            seen_symbols.add(spec.symbol)

        self.assertEqual(
            set(by_char.keys()),
            {"odo", "perrin", "reva", "rein", "vera", "falk", "halric", "elna"},
        )
        self.assertEqual(seen_indices, set(range(108, 132)))
        for slug, specs in by_char.items():
            self.assertEqual(len(specs), 3, f"{slug} must have base + 2 promoted palettes")
            self.assertEqual([s.config_slot for s in specs], [1, 3, 4])

        # Verify each .agbpal binary structure, 5-bank faction swaps, distinctness, and LZ77 round-trip
        gbagfx_ready = GBAGFX.is_file() and os.access(GBAGFX, os.X_OK)
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-banim-pal-", dir=ROOT / "build") as tmp_dir:
            tmp_path = Path(tmp_dir)
            for spec in pal_gen.GRADO_BANIM_PALETTE_SPECS:
                with self.subTest(symbol=spec.symbol):
                    p = GRADO_PAL_DIR / f"{spec.symbol}.agbpal"
                    self.assertTrue(p.is_file(), f"Missing palette source {p}")
                    raw = p.read_bytes()
                    banks = _decode_banks(raw)
                    # No high-bit flags in any bank
                    for bi, bank in enumerate(banks):
                        for ci, col in enumerate(bank):
                            self.assertEqual(col & 0x8000, 0, f"{spec.symbol} bank {bi}[{ci}] has bit 15 set")
                    # Bank 4 (Independent / ApplyBanimUniquePalette) == Bank 0
                    self.assertEqual(banks[4], banks[0])
                    # Index 0 background & index 15 dark outline stay consistent across all 5 banks
                    for bi in range(5):
                        self.assertEqual(banks[bi][0], banks[0][0])
                        self.assertEqual(pal_gen.bgr555_to_rgb(banks[bi][15]), (40, 40, 40))

                    # Faction banks 1 (Enemy), 2 (NPC), 3 (P4) only modify declared faction_indices
                    fac_set = set(spec.faction_indices)
                    self.assertGreater(len(fac_set), 0)
                    for bi in (1, 2, 3):
                        diff_idxs = {i for i in range(16) if banks[bi][i] != banks[0][i]}
                        self.assertTrue(
                            diff_idxs.issubset(fac_set),
                            f"{spec.symbol} bank {bi} unexpectedly altered non-faction indices {diff_idxs - fac_set}",
                        )
                        self.assertGreater(len(diff_idxs), 0, f"{spec.symbol} bank {bi} must swap faction colors")

                    # Bank 0 must differ from both the inherited vanilla character template and the generic class palette
                    tmpl_banks = _decode_banks((STOCK_PAL_DIR / f"{spec.template}.agbpal").read_bytes())
                    self.assertNotEqual(banks[0], tmpl_banks[0], f"{spec.symbol} still equals vanilla {spec.template}")
                    gen_path = ROOT / "graphics/banim" / f"{CLASS_GENERIC_PAL[spec.class_macro]}.agbpal"
                    gen_raw = gen_path.read_bytes()
                    gen_b0 = [struct.unpack_from("<H", gen_raw, i * 2)[0] for i in range(16)]
                    self.assertNotEqual(banks[0], gen_b0, f"{spec.symbol} still equals generic {spec.class_macro}")

                    if gbagfx_ready:
                        lz_out = tmp_path / f"{spec.symbol}.agbpal.lz"
                        subprocess.run([str(GBAGFX), str(p), str(lz_out)], check=True, capture_output=True, timeout=15)
                        self.assertEqual(_lz77_decompress(lz_out.read_bytes()), raw)

    def test_authored_palettes_reflect_shipped_portraits_and_op_arts(self) -> None:
        """Each original Grado character's Bank 0 palette carries the signature hue families of its shipped portrait/art."""
        def b0_rgb(symbol: str) -> list[tuple[int, int, int]]:
            banks = _decode_banks((GRADO_PAL_DIR / f"{symbol}.agbpal").read_bytes())
            return [pal_gen.bgr555_to_rgb(c) for c in banks[0]]

        # 1. Odo: cobalt-blue primary plate (B > R+40, B > G+20) + imperial gold trim (R>200, G>180, B<140) + crimson General cape
        odo_kn = b0_rgb("banim_pal_grado_odo_kn")
        self.assertGreater(odo_kn[5][2], odo_kn[5][0] + 60)  # cobalt mid blue
        self.assertGreater(odo_kn[9][0], 200)
        self.assertGreater(odo_kn[9][1], 180)
        self.assertLess(odo_kn[9][2], 140)  # gold trim
        odo_gn = b0_rgb("banim_pal_grado_odo_gn")
        self.assertGreater(odo_gn[4][0], odo_gn[4][2] + 80)  # crimson cape
        self.assertGreater(odo_gn[13][2], odo_gn[13][0] + 60)  # cobalt plate

        # 2. Perrin: crimson-red hair & armor (R > G+80, R > B+80) + crisp white mantle/saddle (R,G,B >= 230)
        per_cv = b0_rgb("banim_pal_grado_perrin_cv")
        self.assertGreater(per_cv[6][0], per_cv[6][1] + 100)  # crimson hair
        self.assertGreater(per_cv[9][0], per_cv[9][1] + 100)  # crimson plate
        self.assertTrue(all(ch >= 232 for ch in per_cv[3]))   # white mantle/saddle
        per_pl = b0_rgb("banim_pal_grado_perrin_pl")
        self.assertTrue(all(ch >= 240 for ch in per_pl[6]))   # white Paladin cape

        # 3. Reva: warm chestnut-amber hair (R > G > B) + deep forest-green cloak (G > R and G > B)
        rev_ar = b0_rgb("banim_pal_grado_reva_ar")
        self.assertTrue(rev_ar[6][0] > rev_ar[6][1] > rev_ar[6][2])  # amber hair
        self.assertTrue(rev_ar[12][1] > rev_ar[12][0] and rev_ar[12][1] > rev_ar[12][2])  # forest green

        # 4. Rein: deep indigo-navy hair & cloak (B > R and B > G) + burgundy/wine accent (R > G+60)
        rei_th = b0_rgb("banim_pal_grado_rein_th")
        self.assertTrue(rei_th[6][2] > rei_th[6][0] and rei_th[6][2] > rei_th[6][1])    # indigo hair
        self.assertTrue(rei_th[11][2] > rei_th[11][0] and rei_th[11][2] > rei_th[11][1])  # navy cloak
        self.assertGreater(rei_th[13][0], rei_th[13][1] + 70)  # burgundy trim

        # 5. Vera: royal-purple hair (R>G, B>G) + crimson inner tunic + gold trim + deep cobalt outer robe
        ver_mg = b0_rgb("banim_pal_grado_vera_mg")
        self.assertTrue(ver_mg[6][0] > ver_mg[6][1] + 40 and ver_mg[6][2] > ver_mg[6][1] + 60)  # purple hair
        self.assertGreater(ver_mg[9][0], ver_mg[9][1] + 100)  # crimson inner tunic
        self.assertTrue(ver_mg[11][0] >= 220 and ver_mg[11][1] >= 160 and ver_mg[11][2] <= 96)  # gold trim
        self.assertGreater(ver_mg[13][2], ver_mg[13][0] + 80)  # cobalt outer robe

        # 6. Falk: dark steel-blue armor/wyvern (B > R, low-mid value) + bold crimson trim (R > G+100)
        fal_wr = b0_rgb("banim_pal_grado_falk_wr")
        self.assertGreater(fal_wr[3][0], fal_wr[3][1] + 100)  # crimson trim
        self.assertTrue(fal_wr[12][2] > fal_wr[12][0] and fal_wr[12][2] <= 144)  # dark steel-blue

        # 7. Halric: warm chestnut hair & rust-brown leather (R > G > B) + warm sand-beige Warrior tunic
        hal_fg = b0_rgb("banim_pal_grado_halric_fg")
        self.assertTrue(hal_fg[6][0] > hal_fg[6][1] > hal_fg[6][2])
        self.assertTrue(hal_fg[13][0] > hal_fg[13][1] > hal_fg[13][2])
        hal_wr = b0_rgb("banim_pal_grado_halric_wr")
        self.assertTrue(hal_wr[8][0] >= 220 and hal_wr[8][1] >= 200 and hal_wr[8][2] >= 150)  # sand-beige

        # 8. Elna: warm golden-blonde hair (R >= 220, G >= 150, B <= 96) + pure white robe + crimson trim
        eln_cl = b0_rgb("banim_pal_grado_elna_cl")
        self.assertTrue(eln_cl[5][0] >= 240 and eln_cl[5][1] >= 190 and eln_cl[5][2] <= 104)  # golden blonde
        self.assertTrue(all(ch >= 240 for ch in eln_cl[11]))   # pure white robe
        self.assertGreater(eln_cl[13][0], eln_cl[13][1] + 80)  # crimson trim

    def test_project_profile_selection_and_isolation(self) -> None:
        """All 4 playable Grado profiles wire the 3 palette providers; default and reference profiles exclude them."""
        for prof in ("primary", "en-backup", "ja-backup", "zh-Hans-backup"):
            with self.subTest(profile=prof):
                repls = set(_eval_make_var("FE8_PROJECT_CODE_REPLACEMENTS", "restoration-of-grado", prof))
                self.assertTrue(EXPECTED_PROVIDERS.issubset(repls), f"{prof} missing palette providers")

        default_repls = set(_eval_make_var("FE8_PROJECT_CODE_REPLACEMENTS", "default"))
        ref_repls = set(_eval_make_var("FE8_PROJECT_CODE_REPLACEMENTS", "restoration-of-grado", "reference"))
        self.assertTrue(EXPECTED_PROVIDERS.isdisjoint(default_repls))
        self.assertTrue(EXPECTED_PROVIDERS.isdisjoint(ref_repls))

    def test_arm_compiled_providers_and_stock_negative_control(self) -> None:
        """Compiling Grado providers preserves all 108 stock tags/relocations/bindings and emits all 24 Grado bindings; swapped stock pointers and stock src/ fail."""
        arm_gcc = shutil.which("arm-none-eabi-gcc")
        if arm_gcc is None:
            self.skipTest("arm-none-eabi-gcc not available")

        def resolve_from_classchg_obj(obj_path: Path) -> tuple[bytes, bytes, bytes]:
            syms = _read_obj_symbols_with_sizes(obj_path)
            data = _read_obj_section(obj_path, ".data")
            promo_off, promo_sz = syms["gPromoJidLut"]
            cfg_off, cfg_sz = syms["gAnimCharaPalConfig"]
            it_off, it_sz = syms["gAnimCharaPalIt"]
            self.assertEqual(cfg_sz, 0x100 * 7)
            self.assertEqual(it_sz, 0x100 * 7)
            return (
                data[promo_off : promo_off + promo_sz],
                data[cfg_off : cfg_off + cfg_sz],
                data[it_off : it_off + it_sz],
            )

        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-banim-arm-", dir=ROOT / "build") as tmp_dir:
            td = Path(tmp_dir)
            grado_cc_o = td / "grado_classchg.o"
            stock_cc_o = td / "stock_classchg.o"
            grado_pal_o = td / "grado_banim_pal_chara.o"
            stock_pal_o = td / "stock_banim_pal_chara.o"

            _compile_arm_obj(arm_gcc, GRADO_DIR / "providers/classchg-data.c", grado_cc_o)
            _compile_arm_obj(arm_gcc, ROOT / "src/classchg-data.c", stock_cc_o)
            _compile_arm_obj(arm_gcc, GRADO_DIR / "providers/banim_pal_chara.c", grado_pal_o)
            _compile_arm_obj(arm_gcc, ROOT / "src/banim_pal_chara.c", stock_pal_o)

            # 1. Verify banim_pal_chara.o header count (132), table size (132 * 16 <= 4096),
            #    exact preservation of all 108 stock (tag, relocation target) pairs, and exact 24 Grado entries
            head_raw = _read_obj_section(grado_pal_o, ".data.banim_pal_head")
            tbl_raw = _read_obj_section(grado_pal_o, ".data.banim_pal_ptr_table")
            num_entries, block_size = struct.unpack("<II", head_raw[:8])
            self.assertEqual(num_entries, 132)
            self.assertEqual(len(tbl_raw), 132 * 16)
            self.assertLessEqual(8 + len(tbl_raw), 0x1000)
            self.assertGreater(block_size, 0x32E0)

            stock_entries = _read_banim_pal_table_entries(stock_pal_o)
            grado_entries = _read_banim_pal_table_entries(grado_pal_o)
            self.assertEqual(len(stock_entries), 108)
            self.assertEqual(len(grado_entries), 132)
            _assert_stock_palette_table_preserved(stock_entries, grado_entries)

            # Negative control: swapping any two stock entries must fail preservation verification
            swapped_entries = list(grado_entries)
            swapped_entries[2], swapped_entries[59] = swapped_entries[59], swapped_entries[2]
            with self.assertRaises(AssertionError):
                _assert_stock_palette_table_preserved(stock_entries, swapped_entries)

            # Verify all 24 appended Grado entries (108..131) match exact 12-byte tags and symbols
            for spec in pal_gen.GRADO_BANIM_PALETTE_SPECS:
                tag12, sym = grado_entries[spec.table_index]
                self.assertEqual(tag12, spec.abbr.encode("ascii").ljust(12, b"\x00"))
                self.assertEqual(sym, spec.symbol)

            # Verify providers/data_banim_pal.c preserves all 108 stock symbol->file bindings and adds exact 24 Grado bindings
            stock_incbins = _parse_incbin_bindings(ROOT / "src/data/data_banim_pal.c")
            grado_incbins = _parse_incbin_bindings(GRADO_DIR / "providers/data_banim_pal.c")
            self.assertEqual(len(stock_incbins), 108)
            self.assertEqual(len(grado_incbins), 132)
            for sym, stock_path in stock_incbins.items():
                self.assertEqual(grado_incbins.get(sym), stock_path, f"Stock data_banim_pal binding drifted for {sym}")
            for spec in pal_gen.GRADO_BANIM_PALETTE_SPECS:
                self.assertEqual(
                    grado_incbins.get(spec.symbol),
                    f"graphics/banim/character_palette/grado/{spec.symbol}.agbpal.lz",
                )

            # 2. Verify gPromoJidLut is byte-identical to stock
            g_promo, g_cfg, g_it = resolve_from_classchg_obj(grado_cc_o)
            s_promo, s_cfg, s_it = resolve_from_classchg_obj(stock_cc_o)
            self.assertEqual(g_promo, s_promo)

            # 3. Verify all 24 Grado (character, class) entries resolve to 108..131 (1-based 0x6D..0x84)
            overridden_pids: set[int] = set()
            for spec in pal_gen.GRADO_BANIM_PALETTE_SPECS:
                pid = self.char_ids[spec.character_macro]
                jid = self.class_ids[spec.class_macro]
                overridden_pids.add(pid)
                row_cfg = list(g_cfg[(pid - 1) * 7 : pid * 7])
                row_it = list(g_it[(pid - 1) * 7 : pid * 7])
                self.assertEqual(row_cfg[spec.config_slot], jid, f"{spec.symbol}: class mismatch")
                self.assertEqual(row_it[spec.config_slot], spec.table_index + 1, f"{spec.symbol}: palette index mismatch")

                # Negative control: stock src/classchg-data.c must NOT map any of the 24 to Grado indices 108..131
                s_row_cfg = list(s_cfg[(pid - 1) * 7 : pid * 7])
                s_row_it = list(s_it[(pid - 1) * 7 : pid * 7])
                matched_stock = [s_row_it[i] - 1 for i in range(7) if s_row_cfg[i] == jid and s_row_it[i] > 0]
                self.assertTrue(
                    all(idx < 108 for idx in matched_stock),
                    f"Stock negative control unexpectedly mapped {spec.symbol} to Grado index",
                )

            # 4. Verify all other 248 character rows (including all 18 returning Grado allies) remain byte-identical to stock
            for pid in range(1, 257):
                if pid in overridden_pids:
                    continue
                off = (pid - 1) * 7
                self.assertEqual(g_cfg[off : off + 7], s_cfg[off : off + 7], f"Unexpected gAnimCharaPalConfig drift on pid 0x{pid:02X}")
                self.assertEqual(g_it[off : off + 7], s_it[off : off + 7], f"Unexpected gAnimCharaPalIt drift on pid 0x{pid:02X}")

    def test_built_primary_rom_pinned_layout_and_lz77_payloads(self) -> None:
        """Built Grado primary ROM pins banim_pal_head at 0x08EF8000 (132 entries, exact size), preserves all 108 stock entries byte-for-byte, and embeds all 24 LZ77 Grado palettes."""
        require_live = os.environ.get("GRADO_REQUIRE_LIVE_ROM") == "1"
        if not (PRIMARY_ROM.is_file() and PRIMARY_ELF.is_file()):
            if require_live:
                self.fail(f"GRADO_REQUIRE_LIVE_ROM=1 but missing {PRIMARY_ROM} / {PRIMARY_ELF}")
            self.skipTest("Built Grado primary ROM/ELF not present in host-only mode")

        arm_gcc = shutil.which("arm-none-eabi-gcc")
        self.assertIsNotNone(arm_gcc, "arm-none-eabi-gcc required to verify stock palette table against built ROM")

        syms = _elf_symbols(PRIMARY_ELF)
        rom = PRIMARY_ROM.read_bytes()

        self.assertEqual(syms["_banim_pal_start"], 0x08EF8000)
        self.assertEqual(syms["banim_pal_head"], 0x08EF8000)
        self.assertEqual(syms["character_battle_animation_palette_table"], 0x08EF8008)

        actual_span = syms["_banim_pal_end"] - syms["_banim_pal_start"]
        head_off = syms["banim_pal_head"] - 0x08000000
        num_entries, head_size = struct.unpack_from("<II", rom, head_off)
        self.assertEqual(num_entries, 132)
        self.assertEqual(head_size, actual_span, f"banim_pal_head.size 0x{head_size:X} != linked _banim_pal_size 0x{actual_span:X}")

        tbl_off = syms["character_battle_animation_palette_table"] - 0x08000000
        cfg_off = syms["gAnimCharaPalConfig"] - 0x08000000
        it_off = syms["gAnimCharaPalIt"] - 0x08000000

        # Compile stock src/banim_pal_chara.c to obtain authoritative stock (tag, symbol) table
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-banim-stock-", dir=ROOT / "build") as tmp_dir:
            stock_pal_o = Path(tmp_dir) / "stock_banim_pal_chara.o"
            _compile_arm_obj(arm_gcc, ROOT / "src/banim_pal_chara.c", stock_pal_o)
            stock_entries = _read_banim_pal_table_entries(stock_pal_o)
        stock_incbins = _parse_incbin_bindings(ROOT / "src/data/data_banim_pal.c")
        self.assertEqual(len(stock_entries), 108)

        # Verify every one of the 108 preserved stock entries (0..107): exact 12-byte tag,
        # exact ELF symbol pointer, and exact byte-for-byte LZ77 payload matching stock .agbpal source
        for idx, (exp_tag12, exp_sym) in enumerate(stock_entries):
            ent_off = tbl_off + idx * 16
            rom_tag12 = rom[ent_off : ent_off + 12]
            ptr = struct.unpack_from("<I", rom, ent_off + 12)[0]
            self.assertEqual(rom_tag12, exp_tag12, f"Stock entry {idx} ({exp_sym}) tag mismatch")
            self.assertEqual(ptr, syms[exp_sym], f"Stock entry {idx} ({exp_sym}) pointer mismatch")
            self.assertGreaterEqual(ptr, 0x08EF9000)
            src_agbpal = ROOT / stock_incbins[exp_sym].removesuffix(".lz")
            self.assertEqual(
                _lz77_decompress(rom, ptr - 0x08000000),
                src_agbpal.read_bytes(),
                f"Stock entry {idx} ({exp_sym}) ROM payload bytes differ from {src_agbpal}",
            )

        # Verify every one of the 24 Grado (character, class) entries end-to-end through ROM tables + LZ77
        for spec in pal_gen.GRADO_BANIM_PALETTE_SPECS:
            with self.subTest(symbol=spec.symbol):
                pid = self.char_ids[spec.character_macro]
                jid = self.class_ids[spec.class_macro]
                row_cfg = rom[cfg_off + (pid - 1) * 7 : cfg_off + pid * 7]
                row_it = rom[it_off + (pid - 1) * 7 : it_off + pid * 7]
                matched = [row_it[i] - 1 for i in range(7) if row_cfg[i] == jid]
                self.assertEqual(matched, [spec.table_index])

                ent_off = tbl_off + spec.table_index * 16
                abbr_raw = rom[ent_off : ent_off + 12].split(b"\x00", 1)[0].decode("ascii")
                pal_ptr = struct.unpack_from("<I", rom, ent_off + 12)[0]
                self.assertEqual(abbr_raw, spec.abbr)
                self.assertEqual(pal_ptr, syms[spec.symbol])
                decompressed = _lz77_decompress(rom, pal_ptr - 0x08000000)
                expected = (GRADO_PAL_DIR / f"{spec.symbol}.agbpal").read_bytes()
                self.assertEqual(decompressed, expected)

    def test_live_libmgba_battle_and_promotion_palettes(self) -> None:
        """Live ARM7TDMI libmGBA proves battle (Player Bank 0 + NPC Bank 2) and ClassChgSel promotion previews load exact Grado palettes into GBA OBJ Palette RAM."""
        require_live = os.environ.get("GRADO_REQUIRE_LIVE_ROM") == "1"
        if not (PRIMARY_ROM.is_file() and PRIMARY_ELF.is_file()):
            if require_live:
                self.fail(f"GRADO_REQUIRE_LIVE_ROM=1 but missing {PRIMARY_ROM} / {PRIMARY_ELF}")
            self.skipTest("Built Grado primary ROM/ELF not present in host-only mode")

        playtest_dir = ROOT / "tools/gba-playtest"
        m9_dir = GRADO_DIR / "m9"
        for p in (playtest_dir, m9_dir):
            if str(p) not in sys.path:
                sys.path.insert(0, str(p))
        import gba_playtest  # type: ignore[import-not-found]
        import probe_bindings  # type: ignore[import-not-found]
        import verify_m9_slice as m9  # type: ignore[import-not-found]

        resolver = probe_bindings.ElfSymbolResolver(PRIMARY_ELF)

        # Build a clean epoch-256 Grado suspend SRAM with animationType = 0 (full battle animations ON)
        # and autoEndTurns = 0 (auto end player phase once all blue units wait).
        def build_banim_sram(
            *,
            cx: int,
            cy: int,
            blue: list[bytes],
            red: list[bytes],
            green: list[bytes] = (),
        ) -> bytes:
            sram = bytearray(
                m9._build_grado_m9_sram(
                    ROOT,
                    1,  # CH-01 open plains around (2..9, 2..5)
                    party_gold=2000,
                    suspend_spec={"turn": 1, "cx": cx, "cy": cy, "blue": blue, "red": red},
                )
            )
            # Clear animationType bits (17..18 -> PLAY_ANIMCONF_ON=0) and disableAutoEndTurns bit (14)
            # in both game & suspend PlaySt.config (offset +0x40)
            for base_off in (0x3FC4, 0x00D4):
                cfg = struct.unpack_from("<I", sram, base_off + 0x40)[0]
                cfg &= ~((3 << 17) | (1 << 14))
                struct.pack_into("<I", sram, base_off + 0x40, cfg)
            # Populate greenUnits in suspend block 0 (offset 0x00D4 + 0x153C)
            for i, ud in enumerate(green):
                sram[0x00D4 + 0x153C + i * 0x34 : 0x00D4 + 0x153C + (i + 1) * 0x34] = ud
            # Recompute suspend block 0 & game block 0 checksums
            for rel in ("tools/gba-playtest/tests",):
                if str(ROOT / rel) not in sys.path:
                    sys.path.insert(0, str(ROOT / rel))
            import sram_fixture  # type: ignore[import-not-found]
            sram_fixture._write_debug_save_block_info(sram, 0, kind=0, offset=0x3FC4, size=0x0DC8)
            sram_fixture._write_debug_save_block_info(sram, 3, kind=1, offset=0x00D4, size=0x1F78)
            return bytes(sram)

        def run_probes(
            td: Path,
            name: str,
            sram_bytes: bytes,
            frames: list[dict[str, Any]],
            checkpoints: list[dict[str, Any]],
        ) -> dict[str, dict[str, int]]:
            sram_p = td / f"{name}.sav"
            sram_p.write_bytes(sram_bytes)
            sp = td / f"{name}.json"
            sp.write_text(
                json.dumps({"schema_version": 1, "name": name, "frames": frames, "checkpoints": checkpoints}),
                encoding="utf-8",
            )
            cap = gba_playtest.capture(
                PRIMARY_ROM,
                gba_playtest.load_scenario(sp, symbol_resolver=resolver),
                sram_image=sram_p,
            )
            return {
                cp["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in cp["probes"]}
                for cp in cap["checkpoints"]
            }

        def pal_probes(base_addr: int) -> list[dict[str, Any]]:
            return [{"address": f"0x{base_addr + i * 2:08X}", "size": 2} for i in range(16)]

        def extract_pal(probe_map: dict[str, int], base_addr: int) -> list[int]:
            return [probe_map[f"0x{base_addr + i * 2:08x}"] & 0x7FFF for i in range(16)]

        def expected_bank(symbol: str, bank_idx: int) -> list[int]:
            return _decode_banks((GRADO_PAL_DIR / f"{symbol}.agbpal").read_bytes())[bank_idx]

        ilance = (45 << 8) | 0x14      # ITEM_LANCE_IRON
        iaxe = (45 << 8) | 0x1F        # ITEM_AXE_IRON
        isword = (46 << 8) | 0x01      # ITEM_SWORD_IRON
        ifire = (40 << 8) | 0x38       # ITEM_ANIMA_FIRE
        master_seal = (1 << 8) | 0x88  # ITEM_MASTERSEAL

        boot_resume = m9._emu_boot_frames(resume_suspend=True)

        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-banim-live-", dir=ROOT / "build") as tmp_dir:
            td = Path(tmp_dir)

            # ------------------------------------------------------------------
            # Case A & B: Live Player-Phase Combat (Bank 0) for:
            #   - Odo (CHARACTER_GILLIAM, CLASS_ARMOR_KNIGHT, table idx 108)
            #     [previously inherited vanilla Gilliam's teal palette]
            #   - Vera (CHARACTER_SYRENE, CLASS_MAGE_F, table idx 120)
            #     [previously fell back to generic Mage F palette]
            # ------------------------------------------------------------------
            for cname, pid, jid, wpn, exp_pal_idx, exp_sym in (
                ("odo_battle_bank0", self.char_ids["CHARACTER_GILLIAM"], self.class_ids["CLASS_ARMOR_KNIGHT"], ilance, 108, "banim_pal_grado_odo_kn"),
                ("vera_battle_bank0", self.char_ids["CHARACTER_SYRENE"], self.class_ids["CLASS_MAGE_F"], ifire, 120, "banim_pal_grado_vera_mg"),
            ):
                with self.subTest(live_case=cname):
                    sram_b = build_banim_sram(
                        cx=4, cy=4,
                        blue=[m9._pack_suspend_unit(pid, jid, 5, 4, 4, 30, 30, 12, 10, 10, 12, 8, 5, wpn)],
                        red=[m9._pack_suspend_unit(0x88, 0x3D, 3, 5, 4, 30, 30, 8, 6, 6, 4, 2, 0, iaxe, ai1=3, ai2=3)],
                    )
                    # Select blue unit at (4,4) -> A (action menu: Attack) -> A (Attack) -> A (weapon) -> A (target)
                    frames = boot_resume + [
                        {"start": 1400, "end": 1405, "keys": ["A"]},
                        {"start": 1450, "end": 1455, "keys": ["A"]},
                        {"start": 1500, "end": 1505, "keys": ["A"]},
                        {"start": 1550, "end": 1555, "keys": ["A"]},
                        {"start": 1600, "end": 1605, "keys": ["A"]},
                    ]
                    probes = (
                        [
                            {"address": "gBanimUniquePal+0x00", "size": 2},
                            {"address": "gBanimUniquePal+0x02", "size": 2},
                            {"address": "gBanimFactionPal+0x00", "size": 2},
                            {"address": "gBanimFactionPal+0x02", "size": 2},
                        ]
                        + pal_probes(0x050002E0)  # PAL_OBJ(7) = POS_L unit
                        + pal_probes(0x05000320)  # PAL_OBJ(9) = POS_R unit
                    )
                    cps = run_probes(
                        td, cname, sram_b, frames,
                        [{"name": "mid_battle", "frame": 1720, "framebuffer": False, "probes": probes}],
                    )
                    pm = cps["mid_battle"]
                    pal_l = struct.unpack("<h", struct.pack("<H", pm["gbanimuniquepal+0x00"]))[0]
                    pal_r = struct.unpack("<h", struct.pack("<H", pm["gbanimuniquepal+0x02"]))[0]
                    if pal_l == exp_pal_idx:
                        hw_pal = extract_pal(pm, 0x050002E0)
                    elif pal_r == exp_pal_idx:
                        hw_pal = extract_pal(pm, 0x05000320)
                    else:
                        self.fail(f"{cname}: expected gBanimUniquePal=={exp_pal_idx}, got L={pal_l}, R={pal_r}")
                    exp_b0 = expected_bank(exp_sym, 0)
                    self.assertEqual(hw_pal[1:], exp_b0[1:], f"{cname}: live OBJ Palette RAM mismatch")

            # ------------------------------------------------------------------
            # Case C: Live Enemy-Phase Combat against Green NPC (Bank 2) for:
            #   - Rein (CHARACTER_INNES, CLASS_THIEF, table idx 117)
            # ------------------------------------------------------------------
            with self.subTest(live_case="rein_npc_battle_bank2"):
                sram_npc = build_banim_sram(
                    cx=2, cy=2,
                    blue=[m9._pack_suspend_unit(0x12, 0x47, 5, 2, 2, 30, 30, 10, 10, 10, 8, 6, 8, ilance)],
                    red=[m9._pack_suspend_unit(0x88, 0x3D, 5, 5, 4, 30, 30, 10, 8, 8, 5, 2, 0, iaxe, ai1=0, ai2=0)],
                    green=[m9._pack_suspend_unit(self.char_ids["CHARACTER_INNES"], self.class_ids["CLASS_THIEF"], 5, 4, 4, 30, 30, 8, 8, 12, 5, 2, 5, isword, ai1=3, ai2=3)],
                )
                # Select Amelia at (2,2), press UP (wraps directly to Wait past Supply) -> auto end player phase -> Enemy attacks adjacent Green NPC Rein!
                frames_npc = boot_resume + [
                    {"start": 1400, "end": 1405, "keys": ["A"]},   # select Amelia
                    {"start": 1450, "end": 1455, "keys": ["A"]},   # open unit menu
                    {"start": 1500, "end": 1505, "keys": ["UP"]},  # wrap directly to Wait
                    {"start": 1550, "end": 1555, "keys": ["A"]},   # Wait -> auto end player phase -> Enemy Phase!
                ]
                probes_npc = (
                    [
                        {"address": "gBanimUniquePal+0x00", "size": 2},
                        {"address": "gBanimUniquePal+0x02", "size": 2},
                        {"address": "gBanimFactionPal+0x00", "size": 2},
                        {"address": "gBanimFactionPal+0x02", "size": 2},
                    ]
                    + pal_probes(0x050002E0)
                    + pal_probes(0x05000320)
                )
                cps_npc = run_probes(
                    td, "rein_npc_battle_bank2", sram_npc, frames_npc,
                    [
                        {"name": f"ep_f{f}", "frame": f, "framebuffer": False, "probes": probes_npc}
                        for f in (1760, 1820, 1880, 1940, 2000)
                    ],
                )
                matched_npc = False
                exp_npc_b2 = expected_bank("banim_pal_grado_rein_th", 2)
                for cp_name in ("ep_f1760", "ep_f1820", "ep_f1880", "ep_f1940", "ep_f2000"):
                    pm = cps_npc[cp_name]
                    pal_l = struct.unpack("<h", struct.pack("<H", pm["gbanimuniquepal+0x00"]))[0]
                    pal_r = struct.unpack("<h", struct.pack("<H", pm["gbanimuniquepal+0x02"]))[0]
                    fac_l = pm["gbanimfactionpal+0x00"]
                    fac_r = pm["gbanimfactionpal+0x02"]
                    if pal_l == 117 and fac_l == 2 and extract_pal(pm, 0x050002E0)[1:] == exp_npc_b2[1:]:
                        matched_npc = True
                        break
                    if pal_r == 117 and fac_r == 2 and extract_pal(pm, 0x05000320)[1:] == exp_npc_b2[1:]:
                        matched_npc = True
                        break
                self.assertTrue(matched_npc, f"rein_npc_battle_bank2: Rein NPC Bank 2 palette not observed in {cps_npc}")

            # ------------------------------------------------------------------
            # Case D: Live Promotion Class-Change Preview (ClassChgSel) for:
            #   - Perrin (CHARACTER_FORDE, Lv10 CLASS_CAVALIER + Master Seal)
            #     Option 0: CLASS_PALADIN (charPalId == 112 -> banim_pal_grado_perrin_pl)
            #     Option 1: CLASS_GREAT_KNIGHT (charPalId == 113 -> banim_pal_grado_perrin_gk)
            # ------------------------------------------------------------------
            with self.subTest(live_case="perrin_promo_preview_both_branches"):
                gunk_81_addr = _elf_symbols(PRIMARY_ELF)["gUnk_81"]
                char_pal_addr = f"0x{gunk_81_addr + 0x08:08X}"
                sram_pr = build_banim_sram(
                    cx=2, cy=2,
                    blue=[m9._pack_suspend_unit(self.char_ids["CHARACTER_FORDE"], self.class_ids["CLASS_CAVALIER"], 10, 2, 2, 28, 28, 12, 10, 12, 10, 5, 6, master_seal, ilance)],
                    red=[m9._pack_suspend_unit(0x49, 0x3D, 7, 14, 9, 28, 28, 10, 8, 8, 6, 2, 0, ilance, ai1=3, ai2=3)],
                )
                frames_pr = boot_resume + [
                    {"start": 1400, "end": 1405, "keys": ["A"]},     # select Perrin
                    {"start": 1460, "end": 1465, "keys": ["A"]},     # Unit Action Menu (Item top)
                    {"start": 1520, "end": 1525, "keys": ["A"]},     # enter Item Menu
                    {"start": 1580, "end": 1585, "keys": ["A"]},     # select Master Seal
                    {"start": 1640, "end": 1645, "keys": ["A"]},     # Use -> opens ClassChgSel on Paladin!
                    {"start": 1940, "end": 1945, "keys": ["DOWN"]},  # switch preview to Great Knight!
                ]
                # struct AnimBuffer gUnk_81: offset 0x08 is s16 charPalId; oam2Pal = 0xA -> PAL_OBJ(0xA) = 0x05000340
                probes_pr = [
                    {"address": char_pal_addr, "size": 2},
                ] + pal_probes(0x05000340)
                cps_pr = run_probes(
                    td, "perrin_promo_preview", sram_pr, frames_pr,
                    [
                        {"name": "promo_paladin", "frame": 1900, "framebuffer": False, "probes": probes_pr},
                        {"name": "promo_great_knight", "frame": 2040, "framebuffer": False, "probes": probes_pr},
                    ],
                )
                pl_id = struct.unpack("<h", struct.pack("<H", cps_pr["promo_paladin"][char_pal_addr.lower()]))[0]
                gk_id = struct.unpack("<h", struct.pack("<H", cps_pr["promo_great_knight"][char_pal_addr.lower()]))[0]
                self.assertEqual(pl_id, 112, f"Expected Paladin charPalId=112, got {pl_id}")
                self.assertEqual(gk_id, 113, f"Expected Great Knight charPalId=113, got {gk_id}")
                self.assertEqual(
                    extract_pal(cps_pr["promo_paladin"], 0x05000340)[1:],
                    expected_bank("banim_pal_grado_perrin_pl", 0)[1:],
                )
                self.assertEqual(
                    extract_pal(cps_pr["promo_great_knight"], 0x05000340)[1:],
                    expected_bank("banim_pal_grado_perrin_gk", 0)[1:],
                )

    def test_preview_gif_renderer_emits_animated_four_panel_gifs(self) -> None:
        """render_grado_banim_previews.py composites synchronized rear+front layers, avoids OAM clipping, applies GBA affine matrices, and rejects unknown slugs."""
        if preview_gen.Image is None or preview_gen.np is None:
            self.skipTest("Pillow and NumPy not available")
        np_mod = preview_gen.np

        # 1. Rear-layer compositing regression (Odo Armor Knight frame 7 front + frame 16 rear)
        front_seq, rear_seq, oam_cache = preview_gen.parse_attack_sequence("CLASS_ARMOR_KNIGHT")
        self.assertEqual(len(front_seq), len(rear_seq))
        rear_step = next(
            (f, r) for f, r in zip(front_seq, rear_seq)
            if r[2] == "banim_armm_sp1_oam_frame_16_r"
        )
        f_step, r_step = rear_step
        self.assertGreater(len(oam_cache[r_step[2]].oams), 0)
        with preview_gen.Image.open(ROOT / f"graphics/banim/{f_step[1]}.png") as sh_f:
            sheet_f = np_mod.array(sh_f) & 0xF
        with preview_gen.Image.open(ROOT / f"graphics/banim/{r_step[1]}.png") as sh_r:
            sheet_r = np_mod.array(sh_r) & 0xF
        front_only = np_mod.zeros((256, 256), dtype=np_mod.uint8)
        both_layers = np_mod.zeros((256, 256), dtype=np_mod.uint8)
        preview_gen._draw_oam_layer(front_only, sheet_f, oam_cache[f_step[2]], 128, 128)
        preview_gen._draw_oam_layer(both_layers, sheet_r, oam_cache[r_step[2]], 128, 128)
        preview_gen._draw_oam_layer(both_layers, sheet_f, oam_cache[f_step[2]], 128, 128)
        rear_added_pixels = int(((both_layers > 0) & (front_only == 0)).sum())
        self.assertGreater(rear_added_pixels, 0, "Rear-layer pieces in banim_armm_sp1_oam_frame_16_r were not composited")
        # Confirm front pixels still take priority over rear pixels wherever both are opaque
        self.assertTrue(bool((both_layers[front_only > 0] == front_only[front_only > 0]).all()))

        # 2. Zero-clipping dynamic canvas bounds across tall/wide animations (Wyvern Rider/Lord/Knight, General, Hero)
        for cls_macro in (
            "CLASS_WYVERN_RIDER",
            "CLASS_WYVERN_LORD",
            "CLASS_WYVERN_KNIGHT",
            "CLASS_GENERAL",
            "CLASS_HERO",
        ):
            with self.subTest(unclipped_class=cls_macro):
                idx_frames = preview_gen.render_class_animation_index_frames(cls_macro, n_steps=24)
                self.assertEqual(len(idx_frames), 24)
                # Verify that no non-transparent pixel touches the outer border of the unclipped cropped union
                # (because render_class_animation_index_frames computes exact OAM bounds before padding/cropping,
                # every single pixel from every OAM piece fits strictly inside the pre-crop canvas)
                f_seq, r_seq, cache = preview_gen.parse_attack_sequence(cls_macro)
                ft = [(20, f_seq[0][1], f_seq[0][2])] + f_seq + [(16, f_seq[0][1], f_seq[0][2])]
                rt = [(20, r_seq[0][1], r_seq[0][2])] + r_seq + [(16, r_seq[0][1], r_seq[0][2])] if r_seq else []
                tot = sum(max(1, d) for d, _, _ in ft)
                for step_i, rendered in enumerate(idx_frames):
                    target_t = (step_i * tot) / 24
                    fs = preview_gen._sample_timeline(ft, target_t)
                    rs = preview_gen._sample_timeline(rt, target_t) if rt else None
                    # Render the same step onto an oversized 512x512 reference canvas and assert identical opaque pixel count
                    ref = np_mod.zeros((512, 512), dtype=np_mod.uint8)
                    if rs is not None and rs[2] != fs[2]:
                        with preview_gen.Image.open(ROOT / f"graphics/banim/{rs[1]}.png") as sh:
                            preview_gen._draw_oam_layer(ref, np_mod.array(sh) & 0xF, cache[rs[2]], 256, 256)
                    with preview_gen.Image.open(ROOT / f"graphics/banim/{fs[1]}.png") as sh:
                        preview_gen._draw_oam_layer(ref, np_mod.array(sh) & 0xF, cache[fs[2]], 256, 256)
                    self.assertEqual(
                        int((rendered > 0).sum()),
                        int((ref > 0).sum()),
                        f"{cls_macro} step {step_i} clipped visible sprite pixels",
                    )

        # 3. GBA affine transform regression (Reva Archer F frame 6: banim_frame_affine 221, 127, -127, 221, 1)
        af_front, _, af_cache = preview_gen.parse_attack_sequence("CLASS_ARCHER_F")
        aff_step = next(f for f in af_front if f[2] == "banim_arcf_ar1_oam_frame_6_r")
        aff_data = af_cache[aff_step[2]]
        self.assertEqual(aff_data.affines, ((221, 127, -127, 221),))
        aff_oam = next(o for o in aff_data.oams if o[0] & 0x0100)
        with preview_gen.Image.open(ROOT / f"graphics/banim/{aff_step[1]}.png") as sh_af:
            sheet_af = np_mod.array(sh_af) & 0xF
        affine_canvas = np_mod.zeros((128, 128), dtype=np_mod.uint8)
        plain_canvas = np_mod.zeros((128, 128), dtype=np_mod.uint8)
        preview_gen._draw_oam_layer(
            affine_canvas,
            sheet_af,
            preview_gen.OamFrameData(affines=aff_data.affines, oams=(aff_oam,)),
            64,
            64,
        )
        # Negative control: clearing attr0 affine bit (0x0100) renders an unrotated flipped sprite instead
        plain_oam = (aff_oam[0] & ~0x0100, aff_oam[1], aff_oam[2], aff_oam[3], aff_oam[4])
        preview_gen._draw_oam_layer(
            plain_canvas,
            sheet_af,
            preview_gen.OamFrameData(affines=(), oams=(plain_oam,)),
            64,
            64,
        )
        self.assertGreater(int((affine_canvas > 0).sum()), 0)
        self.assertFalse(
            bool((affine_canvas == plain_canvas).all()),
            "Affine OAM rendered identically to unrotated non-affine sprite",
        )

        # 4. End-to-end 4-panel animated GIF generation + unknown-slug negative control
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-banim-preview-", dir=ROOT / "build") as tmp_dir:
            out_dir = Path(tmp_dir)
            written = preview_gen.render_all_previews(out_dir, characters=["odo", "falk"], n_steps=12)
            self.assertEqual([p.name for p in written], ["grado_banim_odo.gif", "grado_banim_falk.gif"])
            for gif_path in written:
                with self.subTest(gif=gif_path.name):
                    with preview_gen.Image.open(gif_path) as im:
                        self.assertTrue(getattr(im, "is_animated", False))
                        self.assertEqual(im.size, (preview_gen.CANVAS_W, preview_gen.CANVAS_H))
                        self.assertGreaterEqual(im.n_frames, 4)
                        frames = []
                        for i in range(im.n_frames):
                            im.seek(i)
                            frames.append(np_mod.array(im.convert("RGB")))
                    for col_idx in range(4):
                        x0 = preview_gen.PORTRAIT_COL_W + col_idx * preview_gen.SPRITE_COL_W
                        x1 = x0 + preview_gen.SPRITE_COL_W
                        unique_col_frames = len({f[28:, x0:x1].tobytes() for f in frames})
                        self.assertGreater(unique_col_frames, 1, f"{gif_path.name} panel {col_idx} did not animate")

            with self.assertRaises(ValueError):
                preview_gen.render_all_previews(out_dir, characters=["unknown_char"])


if __name__ == "__main__":
    unittest.main()
