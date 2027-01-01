"""Focused behavioral and asset-contract tests for ported Transporter Tent & Wagon classes (#716)."""

from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def _read_indexed_png(path: Path) -> tuple[int, int, int, list[list[int]], list[tuple[int, int, int]]]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise AssertionError(f"{path} is not a PNG")
    pos = 8
    width = height = depth = color_type = 0
    palette: list[tuple[int, int, int]] = []
    idat = bytearray()
    while pos < len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        tag = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if tag == b"IHDR":
            width, height, depth, color_type = struct.unpack_from(">IIBB", payload, 0)
        elif tag == b"PLTE":
            palette = [
                (payload[i], payload[i + 1], payload[i + 2])
                for i in range(0, len(payload), 3)
            ]
        elif tag == b"IDAT":
            idat.extend(payload)
    if depth != 4 or color_type != 3:
        raise AssertionError(f"{path} must be 4bpp indexed PNG (got depth={depth}, color_type={color_type})")
    raw = zlib.decompress(bytes(idat))
    row_bytes = (width + 1) // 2
    expected_len = height * (1 + row_bytes)
    if len(raw) != expected_len:
        raise AssertionError(f"{path}: decompressed IDAT len {len(raw)} != {expected_len}")

    # Properly unfilter all 5 PNG scanline filters (0..4) before decoding 4bpp palette indices.
    pixels: list[list[int]] = []
    prev = bytearray(row_bytes)
    off = 0
    for _ in range(height):
        ftype = raw[off]
        off += 1
        row = bytearray(raw[off : off + row_bytes])
        off += row_bytes
        if ftype == 0:
            pass
        elif ftype == 1:
            for i in range(1, row_bytes):
                row[i] = (row[i] + row[i - 1]) & 0xFF
        elif ftype == 2:
            for i in range(row_bytes):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(row_bytes):
                left = row[i - 1] if i > 0 else 0
                row[i] = (row[i] + ((left + prev[i]) // 2)) & 0xFF
        elif ftype == 4:
            for i in range(row_bytes):
                a = row[i - 1] if i > 0 else 0
                b = prev[i]
                c = prev[i - 1] if i > 0 else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pred) & 0xFF
        else:
            raise AssertionError(f"{path}: unsupported PNG filter type {ftype}")
        prev = row
        decoded_row: list[int] = []
        for byte in row:
            decoded_row.append((byte >> 4) & 0xF)
            if len(decoded_row) < width:
                decoded_row.append(byte & 0xF)
        pixels.append(decoded_row)
    return width, height, depth, pixels, palette


def _extract_c_function(source: str, signature_prefix: str) -> str:
    start = source.index(signature_prefix)
    brace = source.index("{", start)
    depth = 0
    for idx in range(brace, len(source)):
        ch = source[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start : idx + 1]
    raise AssertionError(f"unterminated C function {signature_prefix!r}")


class TransporterClassesTests(unittest.TestCase):
    def test_host_c_class_data_save_promotion_banim_and_rescue_behavior(self):
        """Compile real FE8 production functions (GetBattleAnimationId, IsItemDisplayedInBattle,
        GetUnitAid, CanUnitRescue) and real tables (gItemData, AnimConf_101/102, gPromoJidLut,
        GameSavePackedUnit) with host cc and exercise positive and negative contracts."""
        classes_doc = json.loads((REPO_ROOT / "src/data/classes.json").read_text(encoding="utf-8"))
        by_class = {row["class"]: row for row in classes_doc["classes"]}
        grado_chars = json.loads(
            (REPO_ROOT / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8")
        )
        ch11_wagon_char = next(r for r in grado_chars["characters"] if r.get("characterId") == 0x9C)
        ch11_con_delta = int(ch11_wagon_char.get("base", {}).get("con", 0))

        tent_row = by_class["CLASS_TENT"]
        wagon_row = by_class["CLASS_TRANSPORTER_WAGON"]

        ekrcmd_src = (REPO_ROOT / "src/banim-ekrcmd.c").read_text(encoding="utf-8")
        bmunit_src = (REPO_ROOT / "src/bmunit.c").read_text(encoding="utf-8")
        bmitem_src = (REPO_ROOT / "src/bmitem.c").read_text(encoding="utf-8")

        prod_get_banim = _extract_c_function(ekrcmd_src, "u16 GetBattleAnimationId(")
        prod_is_disp = _extract_c_function(ekrcmd_src, "u16 IsItemDisplayedInBattle(")
        prod_get_aid = _extract_c_function(bmunit_src, "int GetUnitAid(")
        prod_can_rescue = _extract_c_function(bmunit_src, "s8 CanUnitRescue(")
        prod_get_item_index = _extract_c_function(bmitem_src, "inline int GetItemIndex(")
        prod_get_item_data = _extract_c_function(bmitem_src, "inline const struct ItemData* GetItemData(")
        prod_get_item_type = _extract_c_function(bmitem_src, "inline int GetItemType(")

        driver = f"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "global.h"
#include "bmunit.h"
#include "bmitem.h"
#include "bmsave.h"
#include "ekrbattle.h"
#include "constants/classes.h"
#include "constants/items.h"

/* Pull in real production tables (zero stubbed item/effectiveness tables) */
#include "src/data_itemuse.c"
#include "src/data_itembonus.c"
#include "src/data_items.c"
#include "src/data_banimconf.c"
#include "src/classchg-data.c"

/* Real production functions extracted verbatim from src/bmitem.c, src/banim-ekrcmd.c, src/bmunit.c */
{prod_get_item_index.replace("inline ", "")}
{prod_get_item_data.replace("inline ", "")}
{prod_get_item_type.replace("inline ", "")}
{prod_is_disp}
{prod_get_banim}
{prod_get_aid}
{prod_can_rescue}

static int fail(const char * msg) {{
    fprintf(stderr, "FAIL: %s\\n", msg);
    return 1;
}}

int main(void) {{
    struct GameSavePackedUnit packed;
    struct Unit dummyUnit;
    u32 animEntry = 0;

    memset(&dummyUnit, 0, sizeof(dummyUnit));

    /* 1. Enum values & aliases within 7-bit GameSavePackedUnit.jid cap */
    if (CLASS_TRANSPORTER_WAGON != 0x77) return fail("CLASS_TRANSPORTER_WAGON != 0x77");
    if (CLASS_TENT != 0x79) return fail("CLASS_TENT != 0x79");
    if (CLASS_TRANSPORTER_TENT != CLASS_TENT) return fail("CLASS_TRANSPORTER_TENT alias mismatch");
    if (CLASS_UNK77 != CLASS_TRANSPORTER_WAGON) return fail("CLASS_UNK77 alias mismatch");

    /* 2. Real GameSavePackedUnit 7-bit jid round-trip + negative control (0x80 truncates) */
    memset(&packed, 0, sizeof(packed));
    packed.jid = CLASS_TENT;
    if (packed.jid != CLASS_TENT) return fail("CLASS_TENT truncated in GameSavePackedUnit.jid");
    packed.jid = CLASS_TRANSPORTER_WAGON;
    if (packed.jid != CLASS_TRANSPORTER_WAGON) return fail("CLASS_TRANSPORTER_WAGON truncated in GameSavePackedUnit.jid");
    packed.jid = 0x80;
    if (packed.jid != 0) return fail("Negative control failed: 0x80 did not truncate in 7-bit jid");

    /* 3. Real promotion table: Tent -> Wagon, Wagon has no further promotion */
    if (gPromoJidLut[CLASS_TENT][0] != CLASS_TRANSPORTER_WAGON) return fail("gPromoJidLut[CLASS_TENT][0] != CLASS_TRANSPORTER_WAGON");
    if (gPromoJidLut[CLASS_TENT][1] != CLASS_NONE) return fail("gPromoJidLut[CLASS_TENT][1] != CLASS_NONE");
    if (gPromoJidLut[CLASS_TRANSPORTER_WAGON][0] != CLASS_NONE) return fail("Wagon unexpectedly promotes");

    /* 4. Real production GetBattleAnimationId with real items (ITEM_NONE, ITEM_SWORD_IRON, ITEM_VULNERARY) */
    if (GetBattleAnimationId(&dummyUnit, AnimConf_101, ITEM_NONE, &animEntry) != 0x00C9)
        return fail("Production GetBattleAnimationId(AnimConf_101, ITEM_NONE) != 0xC9");
    if (GetBattleAnimationId(&dummyUnit, AnimConf_102, ITEM_NONE, &animEntry) != 0x00CA)
        return fail("Production GetBattleAnimationId(AnimConf_102, ITEM_NONE) != 0xCA");
    if (GetBattleAnimationId(&dummyUnit, AnimConf_101, ITEM_SWORD_IRON, &animEntry) != (u16)-1)
        return fail("Negative control: GetBattleAnimationId(AnimConf_101, ITEM_SWORD_IRON) != -1");
    if (GetBattleAnimationId(&dummyUnit, AnimConf_102, ITEM_SWORD_IRON, &animEntry) != (u16)-1)
        return fail("Negative control: GetBattleAnimationId(AnimConf_102, ITEM_SWORD_IRON) != -1");
    if (GetBattleAnimationId(&dummyUnit, AnimConf_101, ITEM_VULNERARY, &animEntry) != (u16)-1)
        return fail("Negative control: GetBattleAnimationId(AnimConf_101, ITEM_VULNERARY) != -1");
    if (GetBattleAnimationId(&dummyUnit, NULL, ITEM_NONE, &animEntry) != (u16)-1)
        return fail("Negative control: GetBattleAnimationId(NULL, ITEM_NONE) != -1");

    /* 5. Real production GetUnitAid + CanUnitRescue: stock Wagon (Con=25) unrescuable; Grado CH-11 Wagon (Con=10) rescuable */
    {{
        struct CharacterData stockChar = {{ 0 }};
        struct CharacterData ch11Char = {{ 0 }};
        struct ClassData tentCls = {{ 0 }};
        struct ClassData wagonCls = {{ 0 }};
        struct ClassData duesselCls = {{ 0 }};
        struct ClassData franzCls = {{ 0 }};
        struct ClassData vanessaCls = {{ 0 }};
        struct ClassData natashaCls = {{ 0 }};
        struct CharacterData actorChar = {{ 0 }};
        struct Unit stockWagon = {{ 0 }}, stockTent = {{ 0 }}, ch11Wagon = {{ 0 }};
        struct Unit duessel = {{ 0 }}, franz = {{ 0 }}, vanessa = {{ 0 }}, natasha = {{ 0 }};

        tentCls.baseCon = {int(tent_row["base"]["con"])};
        wagonCls.baseCon = {int(wagon_row["base"]["con"])};
        ch11Char.baseCon = {ch11_con_delta};

        duesselCls.baseCon = 15; duesselCls.attributes = CA_MOUNTEDAID | CA_MOUNTED;
        franzCls.baseCon = 9;    franzCls.attributes = CA_MOUNTEDAID | CA_MOUNTED;
        vanessaCls.baseCon = 5;  vanessaCls.attributes = CA_MOUNTEDAID | CA_FEMALE;
        natashaCls.baseCon = 4;  natashaCls.attributes = CA_FEMALE;

        stockWagon.pCharacterData = &stockChar; stockWagon.pClassData = &wagonCls;
        stockTent.pCharacterData = &stockChar;  stockTent.pClassData = &tentCls;
        ch11Wagon.pCharacterData = &ch11Char;   ch11Wagon.pClassData = &wagonCls;
        duessel.pCharacterData = &actorChar;    duessel.pClassData = &duesselCls;
        franz.pCharacterData = &actorChar;      franz.pClassData = &franzCls;
        vanessa.pCharacterData = &actorChar;    vanessa.pClassData = &vanessaCls;
        natasha.pCharacterData = &actorChar;    natasha.pClassData = &natashaCls;

        if (CanUnitRescue(&franz, &stockWagon)) return fail("Stock Wagon (Con=25) should not be rescuable by Cavalier");
        if (CanUnitRescue(&franz, &stockTent))  return fail("Stock Tent (Con=25) should not be rescuable by Cavalier");
        if (!CanUnitRescue(&duessel, &ch11Wagon)) return fail("Duessel (Aid=10) must rescue Grado CH-11 Wagon (Con=10)");
        if (!CanUnitRescue(&franz, &ch11Wagon))   return fail("Franz (Aid=16) must rescue Grado CH-11 Wagon (Con=10)");
        if (!CanUnitRescue(&vanessa, &ch11Wagon)) return fail("Vanessa (Aid=15) must rescue Grado CH-11 Wagon (Con=10)");
        if (CanUnitRescue(&natasha, &ch11Wagon))  return fail("Negative control: Natasha (Aid=3) must not rescue CH-11 Wagon");
    }}

    return 0;
}}
"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "driver.c"
            exe = Path(tmp) / "driver"
            banim_defs = Path(tmp) / "banim_defs.inc"
            banim_defs.write_text("/* empty test stub */\n", encoding="utf-8")
            src.write_text(driver, encoding="utf-8")
            proc = subprocess.run(
                [
                    "cc",
                    "-std=gnu99",
                    "-Wall",
                    "-Wextra",
                    "-Wno-unused-parameter",
                    "-Wno-unused-variable",
                    "-Wno-missing-field-initializers",
                    f"-I{REPO_ROOT}",
                    f"-I{REPO_ROOT / 'include'}",
                    f"-I{tmp}",
                    str(src),
                    "-o",
                    str(exe),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=f"compile failed:\n{proc.stderr}")
            run = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, msg=f"driver failed:\n{run.stderr}")

    def test_class_records_and_asset_tables_match_fe7_fe6_contract(self):
        classes_doc = json.loads((REPO_ROOT / "src/data/classes.json").read_text(encoding="utf-8"))
        by_class = {row["class"]: row for row in classes_doc["classes"]}
        self.assertEqual(len(classes_doc["classes"]), 127)
        self.assertNotIn("CLASS_UNK77", by_class)

        tent = by_class["CLASS_TENT"]
        wagon = by_class["CLASS_TRANSPORTER_WAGON"]

        self.assertEqual(tent["nameTextId"], 0x308)
        self.assertEqual(tent["descTextId"], 0x6D5)
        self.assertEqual(tent["promotion"], "CLASS_TRANSPORTER_WAGON")
        self.assertEqual(tent["smsId"], 104)
        self.assertEqual(tent["defaultPortraitId"], 173)
        self.assertEqual(tent["battleAnim"], "AnimConf_101")
        self.assertEqual(tent["base"]["mov"], 0)
        self.assertEqual(set(tent["attributes"]), {"CA_SUPPLY", "CA_UNSELECTABLE"})

        self.assertEqual(wagon["nameTextId"], 0x308)
        self.assertEqual(wagon["descTextId"], 0x6D5)
        self.assertEqual(wagon["promotion"], "CLASS_TENT")
        self.assertEqual(wagon["smsId"], 107)
        self.assertEqual(wagon["defaultPortraitId"], 174)
        self.assertEqual(wagon["battleAnim"], "AnimConf_102")
        self.assertEqual(wagon["base"]["mov"], 5)
        self.assertEqual(
            set(wagon["attributes"]),
            {"CA_MOUNTEDAID", "CA_CANTO", "CA_SUPPLY", "CA_MOUNTED"},
        )

        # Standing & moving map sprite PNGs + palette parity (decoded 4bpp pixels, not raw filtered IDAT)
        w_w, h_w, _, px_w, pal_w = _read_indexed_png(
            REPO_ROOT / "graphics/unit_icon/wait/unit_icon_wait_Wagon_sheet.png"
        )
        self.assertEqual((w_w, h_w), (16, 96))
        self.assertEqual(len(pal_w), 16)
        self.assertTrue(any(p != 0 for row in px_w for p in row))

        _, _, _, _, pal_tent = _read_indexed_png(
            REPO_ROOT / "graphics/unit_icon/wait/unit_icon_wait_Tent_sheet.png"
        )
        self.assertEqual(pal_w, pal_tent)

        w_m, h_m, _, px_m, pal_m = _read_indexed_png(
            REPO_ROOT / "graphics/unit_icon/move/unit_icon_move_Wagon_sheet.png"
        )
        self.assertEqual((w_m, h_m), (32, 480))
        self.assertEqual(pal_m, pal_tent)
        self.assertTrue(any(p != 0 for row in px_m for p in row))

        # Battle animation sheet + 4-faction palettes (Blue/Red/Green/Purple must all differ!)
        w_b, h_b, _, px_b, pal_b = _read_indexed_png(
            REPO_ROOT / "graphics/banim/banim_yuso_no1_sheet_0.png"
        )
        self.assertEqual((w_b, h_b), (256, 64))
        self.assertEqual(len(pal_b), 16)
        self.assertTrue(any(p != 0 for row in px_b for p in row))

        for pal_name in ("banim_yuso_no1_tent.agbpal", "banim_yuso_no1_wagon.agbpal"):
            pal_bytes = (REPO_ROOT / "graphics/banim" / pal_name).read_bytes()
            self.assertEqual(len(pal_bytes), 128)
            rows = [pal_bytes[i * 32 : (i + 1) * 32] for i in range(4)]
            self.assertEqual(len(set(rows)), 4, f"{pal_name} must have 4 distinct faction palettes")

        # Class cards (80x72 4bpp + 32-byte .agbpal) + portrait_registry bindings
        reg = json.loads((REPO_ROOT / "assets/portrait_registry.json").read_text(encoding="utf-8"))
        by_pid = {e["id"]: e for e in reg["entries"]}
        self.assertEqual(by_pid[173]["imgCard"], "portrait_Tent_card")
        self.assertEqual(by_pid[173]["pal"], "portrait_Tent_palette")
        self.assertEqual(by_pid[174]["imgCard"], "portrait_Wagon_card")
        self.assertEqual(by_pid[174]["pal"], "portrait_Wagon_palette")
        for card_stem in ("Tent", "Wagon"):
            cw, ch, _, cpx, cpal = _read_indexed_png(
                REPO_ROOT / f"graphics/portrait/portrait_{card_stem}_card.png"
            )
            self.assertEqual((cw, ch), (80, 72))
            self.assertEqual(len(cpal), 16)
            self.assertTrue(any(p != 0 for row in cpx for p in row))
            self.assertEqual(
                len((REPO_ROOT / f"graphics/portrait/portrait_{card_stem}_palette.agbpal").read_bytes()),
                32,
            )

    def test_banim_motion_assembly_builds_valid_modes_oam_and_c01_blocking(self):
        """Assemble Tent and Wagon banim motion .s files with arm-none-eabi-as and verify
        aligned/in-bounds mode offsets (without assuming storage order), OAM terminators,
        and per-mode bytecode sequence ordering (frame -> C01 wait_hp_deplete -> end_mode)."""
        arm_as = shutil.which("arm-none-eabi-as")
        arm_objcopy = shutil.which("arm-none-eabi-objcopy")
        if arm_as is None or arm_objcopy is None:
            self.skipTest("arm-none-eabi binutils not available")

        with tempfile.TemporaryDirectory() as tmp:
            for stem in ("banim_yuso_no1_tent", "banim_yuso_no1_wagon"):
                src = REPO_ROOT / "banim" / f"{stem}_motion.s"
                obj = Path(tmp) / f"{stem}.o"
                res = subprocess.run(
                    [arm_as, "-mcpu=arm7tdmi", "-I", str(REPO_ROOT / "banim"), str(src), "-o", str(obj)],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(res.returncode, 0, msg=res.stderr)

                sections: dict[str, bytes] = {}
                for sec in (".data.modes", ".data.oam_l", ".data.oam_r", ".data.script"):
                    out_bin = Path(tmp) / f"{stem}_{sec.lstrip('.')}.bin"
                    oc = subprocess.run(
                        [arm_objcopy, "-O", "binary", "-j", sec, str(obj), str(out_bin)],
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(oc.returncode, 0, msg=oc.stderr)
                    sections[sec] = out_bin.read_bytes()

                modes_blob = sections[".data.modes"]
                script_blob = sections[".data.script"]
                self.assertEqual(len(modes_blob), 96)
                self.assertEqual(len(script_blob) % 4, 0)
                offsets = struct.unpack("<24I", modes_blob)
                self.assertEqual(offsets[12:], (0,) * 12)

                for oam_sec in (".data.oam_l", ".data.oam_r"):
                    oam_blob = sections[oam_sec]
                    self.assertGreaterEqual(len(oam_blob), 24)
                    self.assertEqual(len(oam_blob) % 12, 0)
                    self.assertEqual(struct.unpack_from("<3I", oam_blob, len(oam_blob) - 12), (1, 0, 0))

                script_words = struct.unpack(f"<{len(script_blob) // 4}I", script_blob)
                standing_modes = {8, 9, 10}

                # Parse each mode independently starting at offsets[mode] (allows shared or reordered scripts).
                for mode_idx in range(12):
                    byte_off = offsets[mode_idx]
                    self.assertEqual(byte_off % 4, 0, f"{stem} mode {mode_idx} offset {byte_off} unaligned")
                    self.assertLess(byte_off, len(script_blob), f"{stem} mode {mode_idx} offset out of bounds")
                    pos = byte_off // 4
                    ops: list[int] = []
                    while pos < len(script_words):
                        word = script_words[pos]
                        if (word >> 24) == 0x86:
                            self.assertLess(pos + 2, len(script_words), f"{stem} mode {mode_idx} truncated 0x86 frame")
                            ops.append(0x86000000)
                            pos += 3
                        else:
                            ops.append(word)
                            pos += 1
                            if word == 0x80000000:
                                break
                    self.assertTrue(ops and ops[-1] == 0x80000000, f"{stem} mode {mode_idx} missing end_mode terminator")
                    if mode_idx in standing_modes:
                        # Standing modes: frame -> C01 wait_hp_deplete (0x85000001) -> end_mode (0x80000000)
                        self.assertEqual(ops, [0x86000000, 0x85000001, 0x80000000], f"{stem} mode {mode_idx}: {ops}")
                    else:
                        # Dodge/unarmed modes: dodge_to_back -> frame -> start_dodge -> frame -> C01 -> frame -> end_dodge -> end_mode
                        self.assertEqual(
                            ops,
                            [0x85000002, 0x86000000, 0x8500000E, 0x86000000, 0x85000001, 0x86000000, 0x8500000D, 0x80000000],
                            f"{stem} mode {mode_idx}: {ops}",
                        )

    def test_localized_texts_preserved_and_grado_wagons_wired(self):
        # Verify FE8U base text count untouched (0x0D56 == 3414) and 0x0308 / 0x06D5 verified in target map
        msg_h = (REPO_ROOT / "include/constants/msg.h").read_text(encoding="utf-8")
        m = re.search(r"#define\s+MSG_COUNT\s+(0x[0-9A-Fa-f]+|\d+)", msg_h)
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1), 0), 3414)

        target_map = json.loads(
            (REPO_ROOT / "texts/locales/mapping/fe8u_target_map.json").read_text(encoding="utf-8")
        )
        by_tid = {row["target_id"]: row for row in target_map["rows"]}
        self.assertEqual(by_tid["0x0308"]["state"], "verified")
        self.assertEqual(by_tid["0x06D5"]["state"], "verified")

        # Verify Restoration of Grado CH-08 & CH-11 wagons use CLASS_TRANSPORTER_WAGON, while CH-09 Doctors stay civilians
        grado_chars = json.loads(
            (REPO_ROOT / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8")
        )
        by_cid = {r["characterId"]: r for r in grado_chars["characters"] if "characterId" in r}
        self.assertEqual(by_cid[0x97]["defaultClass"], "CLASS_TRANSPORTER_WAGON")
        self.assertEqual(by_cid[0x9C]["defaultClass"], "CLASS_TRANSPORTER_WAGON")
        self.assertEqual(by_cid[0x9C].get("base", {}).get("con"), -15)
        self.assertEqual(by_cid[0x98]["defaultClass"], "CLASS_CIVILIAN_M1")

        # Verify through Restoration of Grado's structured chapter unit loader (not raw regex)
        import sys
        wiki_dir = str(REPO_ROOT / "examples/restoration-of-grado/wiki")
        if wiki_dir not in sys.path:
            sys.path.insert(0, wiki_dir)
        import data_loader

        game_data = data_loader.load_game_data(REPO_ROOT)
        ch_by_key = {ch.key: ch for ch in game_data.chapters}
        ch08_convoy = [
            u for u in ch_by_key["CH08"].npc_units if u.char_index == "GRADO_CHAR_CH08_CONVOY_WAGON"
        ]
        self.assertEqual([u.class_index for u in ch08_convoy], ["CLASS_TRANSPORTER_WAGON"])
        ch11_wagons = [
            u for u in ch_by_key["CH11"].npc_units if u.char_index == "GRADO_CHAR_CH11_GRAIN_WAGON"
        ]
        self.assertEqual(
            [u.class_index for u in ch11_wagons],
            ["CLASS_TRANSPORTER_WAGON", "CLASS_TRANSPORTER_WAGON"],
        )
        ch09_docs = [
            u for u in ch_by_key["CH09"].npc_units if u.char_index == "GRADO_CHAR_CH09_DOCTOR"
        ]
        self.assertEqual(
            sorted(u.class_index for u in ch09_docs),
            ["CLASS_CIVILIAN_F1", "CLASS_CIVILIAN_M1"],
        )

        # Verify Restoration of Grado provider promotion table mirrors core Tent -> Wagon promotion via real C compile
        grado_promo_driver = """
#include <stdio.h>
#include "global.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "examples/restoration-of-grado/providers/classchg-data.c"
int main(void) {
    if (gPromoJidLut[CLASS_TENT][0] != CLASS_TRANSPORTER_WAGON) return 1;
    if (gPromoJidLut[CLASS_TENT][1] != CLASS_NONE) return 2;
    if (gPromoJidLut[CLASS_TRANSPORTER_WAGON][0] != CLASS_NONE) return 3;
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as gtmp:
            gsrc = Path(gtmp) / "grado_promo.c"
            gexe = Path(gtmp) / "grado_promo"
            gsrc.write_text(grado_promo_driver, encoding="utf-8")
            gc = subprocess.run(
                ["cc", "-std=gnu99", f"-I{REPO_ROOT}", f"-I{REPO_ROOT / 'include'}", str(gsrc), "-o", str(gexe)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(gc.returncode, 0, msg=gc.stderr)
            gr = subprocess.run([str(gexe)], capture_output=True, text=True)
            self.assertEqual(gr.returncode, 0, msg=f"Grado gPromoJidLut check failed (rc={gr.returncode})")

    def test_production_map_sprite_ap_motion_banim_and_portrait_table_bindings(self):
        """Exercise real production GetMuImg/GetMuAnimForJid (src/mu.c), real AP_LoadDefinition/
        AP_SwitchAnimation/AP_ExecFrame (src/ap.c) over assembled unit_icon_move_{Wagon,Tent}_motion
        across all 4 movement directions + idle (with Unk77 negative control), plus real
        unit_icon_wait_data.c, banim_data.c, and generated portrait_data[] bindings."""
        move_s = (REPO_ROOT / "src/data/unit_icon/const_data_unit_icon_move.s").read_text(encoding="utf-8")

        def extract_motion_asm(name: str) -> str:
            marker = f"\t.global unit_icon_move_{name}_motion\n"
            start = move_s.index(marker)
            end = move_s.index("\t.align 2, 0", start) + len("\t.align 2, 0\n")
            return move_s[start:end]

        motion_names = ("Wagon", "Tent", "Unk77")
        raw_motion_blocks = {name: extract_motion_asm(name) for name in motion_names}

        # Convert ARM '@' comments and ARM power-of-two '.align 2, 0' to portable '.balign 4, 0' for host GAS,
        # and cross-check byte-for-byte parity with arm-none-eabi-as when available.
        host_asm_lines = ["\t.section .rodata\n", "\t.balign 4, 0\n"]
        for name in motion_names:
            for line in raw_motion_blocks[name].splitlines():
                cleaned = re.sub(r"\s+@.*$", "", line)
                cleaned = re.sub(r"\.align\s+2,\s*0", ".balign 4, 0", cleaned)
                host_asm_lines.append(cleaned + "\n")
        host_asm_src = "".join(host_asm_lines)

        # Build unique sentinel definitions for every extern pointer in unit_icon_pointer.h and banim_pointer.h
        # except the 3 real assembled motion symbols above.
        unit_icon_h = (REPO_ROOT / "include/unit_icon_pointer.h").read_text(encoding="utf-8")
        real_syms = {f"unit_icon_move_{name}_motion" for name in motion_names}
        unit_icon_syms = re.findall(r"extern\s+char\s+([A-Za-z0-9_]+)\s*\[\s*\]\s*;", unit_icon_h)
        sentinel_lines = [f"char {sym}[1];" for sym in sorted(set(unit_icon_syms)) if sym not in real_syms]

        banim_h = (REPO_ROOT / "include/banim_pointer.h").read_text(encoding="utf-8")
        for ctype, sym in re.findall(r"extern\s+(int|char)\s+([A-Za-z0-9_]+)\s*;", banim_h):
            sentinel_lines.append(f"{ctype} {sym};")

        mu_src = (REPO_ROOT / "src/mu.c").read_text(encoding="utf-8")
        ap_src = (REPO_ROOT / "src/ap.c").read_text(encoding="utf-8")
        prod_get_mu_img = _extract_c_function(mu_src, "const void * GetMuImg(")
        prod_get_mu_anim = _extract_c_function(mu_src, "const void * GetMuAnimForJid(")
        prod_ap_load = _extract_c_function(ap_src, "void AP_LoadDefinition(")
        prod_ap_exec = _extract_c_function(ap_src, "s8 AP_ExecFrame(")
        prod_ap_dummy = _extract_c_function(ap_src, "void AP_ExecDummyFrame(")
        prod_ap_switch = _extract_c_function(ap_src, "void AP_SwitchAnimation(")

        driver = f"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "global.h"
#include "ap.h"
#include "mu.h"
#include "unit_icon_data.h"
#include "banim_data.h"
#include "constants/classes.h"

void AP_Delete(struct APHandle * handle) {{
    (void)handle;
}}

/* Real production lookup & AP frame-stepper functions extracted verbatim from src/mu.c & src/ap.c */
{prod_get_mu_img}
{prod_get_mu_anim}
{prod_ap_load}
{prod_ap_exec}
{prod_ap_dummy}
{prod_ap_switch}

extern UnitIconWait unit_icon_wait_table[];
extern struct BattleAnim banim_data[];

/* Unique link-time sentinels for referenced graphics/banim symbols */
{os.linesep.join(sentinel_lines)}

static int fail(const char * msg) {{
    fprintf(stderr, "FAIL: %s\\n", msg);
    return 1;
}}

static int check_mu_binding(u16 jid, const void * expected_sheet, const void * expected_motion) {{
    struct MuProc proc;
    memset(&proc, 0, sizeof(proc));
    proc.jid = jid;
    if (GetMuImg(&proc) != expected_sheet) return 1;
    if (GetMuAnimForJid(jid) != expected_motion) return 2;
    return 0;
}}

static int dump_ap_animations(const char * label, u16 jid) {{
    const u16 * def = (const u16 *)GetMuAnimForJid(jid);
    for (int anim = 0; anim < 5; ++anim) {{
        struct APHandle ap;
        memset(&ap, 0, sizeof(ap));
        AP_LoadDefinition(&ap, def);
        ap.frameInterval = 0x100;
        AP_SwitchAnimation(&ap, anim);

        int steps = 0;
        while (steps < 16) {{
            u16 duration = ap.pAnimDataCurrent[0];
            const u16 * obj = ap.pCurrentObjData;
            u16 oam_count = obj[0];
            u16 attr0 = obj[1];
            u16 attr1 = obj[2];
            u16 tile = obj[1 + oam_count * 3] & 0x3FF;
            printf("AP %s %d %d %u %u 0x%04x 0x%04x 0x%03x\\n",
                   label, anim, steps, duration, oam_count, attr0, attr1, tile);
            steps++;

            /* Advance timer until AP_ExecFrame loads the next frame or loops to start */
            ap.frameTimer = 1;
            if (!AP_ExecFrame(&ap)) {{
                fprintf(stderr, "FAIL: %s anim %d terminated instead of looping\\n", label, anim);
                return 1;
            }}
            if (ap.pAnimDataCurrent == ap.pAnimDataStart) {{
                break;
            }}
        }}
        if (steps < 4 || steps >= 16) {{
            fprintf(stderr, "FAIL: %s anim %d unexpected cycle length %d\\n", label, anim, steps);
            return 1;
        }}
    }}
    return 0;
}}

int main(void) {{
    /* 1. Production GetMuImg / GetMuAnimForJid positive bindings */
    if (check_mu_binding(CLASS_TRANSPORTER_WAGON, unit_icon_move_Wagon_sheet, unit_icon_move_Wagon_motion) != 0)
        return fail("CLASS_TRANSPORTER_WAGON GetMuImg/GetMuAnimForJid mismatch");
    if (check_mu_binding(CLASS_TENT, unit_icon_move_Tent_sheet, unit_icon_move_Tent_motion) != 0)
        return fail("CLASS_TENT GetMuImg/GetMuAnimForJid mismatch");

    /* 2. Negative control: restoring slot 0x77 back to Unk77 sprites must fail closed */
    struct MuInfo saved_wagon = unit_icon_move_table[CLASS_TRANSPORTER_WAGON - 1];
    unit_icon_move_table[CLASS_TRANSPORTER_WAGON - 1].img = unit_icon_move_Unk77_sheet;
    unit_icon_move_table[CLASS_TRANSPORTER_WAGON - 1].anim = unit_icon_move_Unk77_motion;
    if (check_mu_binding(CLASS_TRANSPORTER_WAGON, unit_icon_move_Wagon_sheet, unit_icon_move_Wagon_motion) == 0)
        return fail("Negative control failed: Unk77 fallback passed Wagon MU check");
    unit_icon_move_table[CLASS_TRANSPORTER_WAGON - 1] = saved_wagon;

    /* 3. Execute real AP frame stepper for all 4 movement directions + idle */
    if (dump_ap_animations("WAGON", CLASS_TRANSPORTER_WAGON) != 0) return 1;
    if (dump_ap_animations("TENT", CLASS_TENT) != 0) return 1;

    /* 4. Production standing map sprite table bindings (unit_icon_wait_table) */
    if (unit_icon_wait_table[104].size != UNIT_ICON_SIZE_16x32 ||
        unit_icon_wait_table[104].sheet != unit_icon_wait_Tent_sheet)
        return fail("unit_icon_wait_table[104] Tent standing sprite binding mismatch");
    if (unit_icon_wait_table[107].size != UNIT_ICON_SIZE_16x32 ||
        unit_icon_wait_table[107].sheet != unit_icon_wait_Wagon_sheet)
        return fail("unit_icon_wait_table[107] Wagon standing sprite binding mismatch");
    if (unit_icon_wait_table[107].sheet == unit_icon_wait_Blank_sheet)
        return fail("Negative control: Wagon standing sprite points to Blank sheet");

    /* 5. Production battle animation table bindings (0-based banim_data[0xC9], banim_data[0xCA]) */
    if (strcmp(banim_data[0xC9].abbr, "yuso_no1") != 0 ||
        banim_data[0xC9].modes != &banim_yuso_no1_tent_modes_bin ||
        banim_data[0xC9].script != &banim_yuso_no1_tent_motion_o ||
        banim_data[0xC9].oam_r != &banim_yuso_no1_tent_oam_r_bin ||
        banim_data[0xC9].oam_l != &banim_yuso_no1_tent_oam_l_bin ||
        banim_data[0xC9].pal != &banim_yuso_no1_tent_agbpal)
        return fail("banim_data[0xC9] Tent binding mismatch");
    if (strcmp(banim_data[0xCA].abbr, "yuso_no1") != 0 ||
        banim_data[0xCA].modes != &banim_yuso_no1_wagon_modes_bin ||
        banim_data[0xCA].script != &banim_yuso_no1_wagon_motion_o ||
        banim_data[0xCA].oam_r != &banim_yuso_no1_wagon_oam_r_bin ||
        banim_data[0xCA].oam_l != &banim_yuso_no1_wagon_oam_l_bin ||
        banim_data[0xCA].pal != &banim_yuso_no1_wagon_agbpal)
        return fail("banim_data[0xCA] Wagon binding mismatch");

    return 0;
}}
"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            asm_file = tmp_path / "motions.s"
            asm_obj = tmp_path / "motions.o"
            src_file = tmp_path / "table_driver.c"
            exe_file = tmp_path / "table_driver"
            (tmp_path / "banim_runtime_symbols.h").write_text("/* empty stub */\n", encoding="utf-8")
            (tmp_path / "banim_data_entries.inc").write_text("/* empty stub */\n", encoding="utf-8")
            asm_file.write_text(host_asm_src, encoding="utf-8")
            src_file.write_text(driver, encoding="utf-8")

            as_res = subprocess.run(["cc", "-c", str(asm_file), "-o", str(asm_obj)], capture_output=True, text=True)
            self.assertEqual(as_res.returncode, 0, msg=f"host motion assemble failed:\n{as_res.stderr}")

            # When arm-none-eabi binutils are present, verify exact byte parity of assembled motion data
            arm_as = shutil.which("arm-none-eabi-as")
            arm_objcopy = shutil.which("arm-none-eabi-objcopy")
            host_objcopy = shutil.which("objcopy")
            if arm_as and arm_objcopy and host_objcopy:
                arm_asm = tmp_path / "motions_arm.s"
                arm_obj = tmp_path / "motions_arm.o"
                arm_bin = tmp_path / "motions_arm.bin"
                host_bin = tmp_path / "motions_host.bin"
                arm_asm.write_text(
                    "\t.section .rodata\n\t.align 2\n" + "".join(raw_motion_blocks[n] for n in motion_names),
                    encoding="utf-8",
                )
                r1 = subprocess.run([arm_as, "-mcpu=arm7tdmi", str(arm_asm), "-o", str(arm_obj)], capture_output=True, text=True)
                self.assertEqual(r1.returncode, 0, msg=r1.stderr)
                r2 = subprocess.run([arm_objcopy, "-O", "binary", "-j", ".rodata", str(arm_obj), str(arm_bin)], capture_output=True, text=True)
                self.assertEqual(r2.returncode, 0, msg=r2.stderr)
                r3 = subprocess.run([host_objcopy, "-O", "binary", "-j", ".rodata", str(asm_obj), str(host_bin)], capture_output=True, text=True)
                self.assertEqual(r3.returncode, 0, msg=r3.stderr)
                self.assertEqual(host_bin.read_bytes(), arm_bin.read_bytes())

            cc_res = subprocess.run(
                [
                    "cc",
                    "-std=gnu99",
                    "-Wall",
                    "-Wextra",
                    "-Wno-unused-parameter",
                    "-Wno-unused-variable",
                    "-Wno-missing-field-initializers",
                    f"-I{REPO_ROOT}",
                    f"-I{REPO_ROOT / 'include'}",
                    f"-I{tmp_path}",
                    str(src_file),
                    str(REPO_ROOT / "src/unit_icon_move_data.c"),
                    str(REPO_ROOT / "src/unit_icon_wait_data.c"),
                    str(REPO_ROOT / "src/banim_data.c"),
                    str(asm_obj),
                    "-o",
                    str(exe_file),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(cc_res.returncode, 0, msg=f"table driver compile failed:\n{cc_res.stderr}")

            run = subprocess.run([str(exe_file)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, msg=f"table driver failed:\n{run.stderr}")

            # Decode both moving sheets and verify every AP frame referenced across all 4 directions + idle
            # lands in bounds and contains non-transparent sprite pixels.
            sheets = {}
            for label, png_rel in (
                ("WAGON", "graphics/unit_icon/move/unit_icon_move_Wagon_sheet.png"),
                ("TENT", "graphics/unit_icon/move/unit_icon_move_Tent_sheet.png"),
            ):
                sw, sh, _, spx, _ = _read_indexed_png(REPO_ROOT / png_rel)
                self.assertEqual((sw, sh), (32, 480))
                sheets[label] = spx

            observed: dict[tuple[str, int], list[tuple[int, int, int, int, int]]] = {}
            for line in run.stdout.splitlines():
                if not line.startswith("AP "):
                    continue
                _, label, anim_s, _step_s, dur_s, oam_s, attr0_s, attr1_s, tile_s = line.split()
                observed.setdefault((label, int(anim_s)), []).append(
                    (int(dur_s), int(oam_s), int(attr0_s, 16), int(attr1_s, 16), int(tile_s, 16))
                )

            expected_tiles = {
                0: [0x00, 0x10, 0x20, 0x30],  # Left
                1: [0x00, 0x10, 0x20, 0x30],  # Right (H-flipped)
                2: [0x40, 0x50, 0x60, 0x70],  # Down
                3: [0x80, 0x90, 0xA0, 0xB0],  # Up
                4: [0xE0, 0xD0, 0xC0, 0xD0],  # Selected / Idle
            }
            for label in ("WAGON", "TENT"):
                spx = sheets[label]
                for anim in range(5):
                    frames = observed.get((label, anim), [])
                    self.assertEqual(len(frames), 4, f"{label} anim {anim} expected 4 frames, got {frames}")
                    tiles_seen = []
                    for dur, oam_count, attr0, attr1, tile in frames:
                        self.assertGreater(dur, 0)
                        self.assertEqual(oam_count, 1)
                        # 32x32 square OAM: shape=0 (attr0 bits 14-15), size=2 (attr1 bits 14-15)
                        self.assertEqual(attr0 & 0xC000, 0x0000)
                        self.assertEqual(attr1 & 0xC000, 0x8000)
                        if anim == 1:
                            self.assertNotEqual(attr1 & 0x1000, 0, f"{label} right-facing anim must set H-flip")
                        else:
                            self.assertEqual(attr1 & 0x1000, 0, f"{label} anim {anim} must not set H-flip")
                        self.assertEqual(tile % 16, 0)
                        self.assertLessEqual(tile + 16, 240)
                        frame_y = (tile // 16) * 32
                        frame_pixels = [p for row in spx[frame_y : frame_y + 32] for p in row]
                        self.assertTrue(
                            any(p != 0 for p in frame_pixels),
                            f"{label} anim {anim} tile 0x{tile:02x} (y={frame_y}..{frame_y + 32}) has no visible pixels",
                        )
                        tiles_seen.append(tile)
                    self.assertEqual(tiles_seen, expected_tiles[anim], f"{label} anim {anim} tiles mismatch")

            # Verify all 3 standing 16x32 frames have visible pixels for both Tent and Wagon
            for png_rel in (
                "graphics/unit_icon/wait/unit_icon_wait_Tent_sheet.png",
                "graphics/unit_icon/wait/unit_icon_wait_Wagon_sheet.png",
            ):
                ww, wh, _, wpx, _ = _read_indexed_png(REPO_ROOT / png_rel)
                self.assertEqual((ww, wh), (16, 96))
                for frame_idx in range(3):
                    fy = frame_idx * 32
                    self.assertTrue(
                        any(p != 0 for row in wpx[fy : fy + 32] for p in row),
                        f"{png_rel} standing frame {frame_idx} has no visible pixels",
                    )

            # Compile the generated portrait_data[] table and exercise real production GetPortraitData()
            # (src/face.c:281) for 1-based IDs 173 & 174, plus a swapped-entry negative control.
            from scripts.assets import manifest as asset_manifest

            records = asset_manifest.load_and_validate(str(REPO_ROOT / "assets/manifest.json"))
            rendered_portrait_c = asset_manifest.render_portrait_data(records)
            portrait_gen_c = tmp_path / "generated_portrait_data.c"
            portrait_gen_c.write_text(rendered_portrait_c, encoding="utf-8")
            (tmp_path / "portrait_components.h").write_text("/* empty stub */\n", encoding="utf-8")

            portrait_h = (REPO_ROOT / "include/portrait_pointer.h").read_text(encoding="utf-8")
            portrait_sentinels = [
                f"unsigned {ctype} {sym}[1];"
                for ctype, sym in sorted(
                    set(re.findall(r"extern\s+unsigned\s+(short|char)\s+([A-Za-z0-9_]+)\s*\[\s*\]\s*;", portrait_h))
                )
            ]
            face_src = (REPO_ROOT / "src/face.c").read_text(encoding="utf-8")
            prod_get_portrait = _extract_c_function(face_src, "const struct FaceData* GetPortraitData(")

            portrait_driver = f"""
#include <stdio.h>
#include "global.h"
#include "face.h"
#include "portrait_pointer.h"

{os.linesep.join(portrait_sentinels)}

{prod_get_portrait}

static int check_portrait_card(int fid, const void * expected_card, const void * expected_pal) {{
    const struct FaceData * fd = GetPortraitData(fid);
    if (fd->imgCard != expected_card) return 1;
    if (fd->pal != expected_pal) return 2;
    if (fd->img != NULL || fd->imgChibi != NULL || fd->imgMouth != NULL) return 3;
    return 0;
}}

int main(void) {{
    if (check_portrait_card(173, portrait_Tent_card, portrait_Tent_palette) != 0) {{
        fprintf(stderr, "FAIL: GetPortraitData(173) did not resolve to portrait_Tent_card/palette\\n");
        return 1;
    }}
    if (check_portrait_card(174, portrait_Wagon_card, portrait_Wagon_palette) != 0) {{
        fprintf(stderr, "FAIL: GetPortraitData(174) did not resolve to portrait_Wagon_card/palette\\n");
        return 1;
    }}
    return 0;
}}
"""
            p_src = tmp_path / "portrait_driver.c"
            p_exe = tmp_path / "portrait_driver"
            p_src.write_text(portrait_driver, encoding="utf-8")
            cc_base = [
                "cc",
                "-std=gnu99",
                "-Wall",
                "-Wextra",
                "-Wno-unused-parameter",
                f"-I{REPO_ROOT}",
                f"-I{REPO_ROOT / 'include'}",
                f"-I{tmp_path}",
                str(p_src),
            ]
            p_cc = subprocess.run(cc_base + [str(portrait_gen_c), "-o", str(p_exe)], capture_output=True, text=True)
            self.assertEqual(p_cc.returncode, 0, msg=f"portrait driver compile failed:\n{p_cc.stderr}")
            p_run = subprocess.run([str(p_exe)], capture_output=True, text=True)
            self.assertEqual(p_run.returncode, 0, msg=f"portrait driver failed:\n{p_run.stderr}")

            # Negative control: swapping the Tent & Wagon initializers while keeping // 172 and // 173 comments
            # must fail closed when compiled and queried through production GetPortraitData(173/174).
            swapped_lines = []
            for line in rendered_portrait_c.splitlines(keepends=True):
                if "portrait_Tent_card" in line:
                    swapped_lines.append(
                        line.replace("portrait_Tent_palette", "portrait_Wagon_palette").replace(
                            "portrait_Tent_card", "portrait_Wagon_card"
                        )
                    )
                elif "portrait_Wagon_card" in line:
                    swapped_lines.append(
                        line.replace("portrait_Wagon_palette", "portrait_Tent_palette").replace(
                            "portrait_Wagon_card", "portrait_Tent_card"
                        )
                    )
                else:
                    swapped_lines.append(line)
            swapped_c = tmp_path / "swapped_portrait_data.c"
            swapped_exe = tmp_path / "swapped_portrait_driver"
            swapped_c.write_text("".join(swapped_lines), encoding="utf-8")
            s_cc = subprocess.run(cc_base + [str(swapped_c), "-o", str(swapped_exe)], capture_output=True, text=True)
            self.assertEqual(s_cc.returncode, 0, msg=f"swapped portrait driver compile failed:\n{s_cc.stderr}")
            s_run = subprocess.run([str(swapped_exe)], capture_output=True, text=True)
            self.assertNotEqual(s_run.returncode, 0, msg="Negative control failed: swapped portrait_data[172/173] passed")

    def test_transporter_runtime_cli_rejects_unpaired_map_combat_control_args(self):
        script = REPO_ROOT / "tools/gba-playtest/run_transporter_runtime_checks.py"
        for extra in (
            ["--map-combat-rom", "/nonexistent/rom.gba"],
            ["--map-combat-elf", "/nonexistent/rom.elf"],
        ):
            res = subprocess.run(
                ["python3", str(script), "--rom", "/nonexistent/p.gba", "--elf", "/nonexistent/p.elf"] + extra,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res.returncode, 0, msg=f"unpaired {extra} unexpectedly succeeded")
            self.assertIn("--map-combat-rom and --map-combat-elf must be provided together", res.stderr)

    def test_transporter_runtime_negative_control_rejects_stalled_rom(self):
        """A map-combat control ROM stalled on the title screen (animated ENTRY absent AND
        Ch4 enemy alive/hit/kill never observed) must fail closed."""
        import importlib.util
        from unittest import mock

        runner_path = REPO_ROOT / "tools/gba-playtest/run_transporter_runtime_checks.py"
        spec = importlib.util.spec_from_file_location("run_transporter_runtime_checks", runner_path)
        assert spec is not None and spec.loader is not None
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)

        fake_syms = {
            "gUnitArrayRed": 0x0202EB94,
            "gBanimIdx": 0x02020FE0,
            "gBanimIdx_bak": 0x02020FDC,
            "gAnims": 0x02000524,
            "gEkrGaugeHp": 0x02021000,
            "gEkrBattleEndFlag": 0x0203E124,
            "UnitDef_Ch4Enemy_0": 0x08000000,
        }

        def fake_capture(_rom, scenario):
            if scenario.name.startswith("entry-"):
                return {"terminal": {"reason": "success"}, "checkpoints": [{"name": f"{scenario.name}-end", "frame": 3330, "probes": []}]}
            if scenario.name.startswith("depleted-"):
                return {"terminal": {"reason": "success"}, "checkpoints": [{"name": f"{scenario.name}-end", "frame": 3761, "probes": []}]}
            if scenario.name.startswith("exit-"):
                return {"terminal": {"reason": "success"}, "checkpoints": [{"name": f"{scenario.name}-end", "frame": 3943, "probes": []}]}
            if scenario.name.startswith("neg-mapcombat-hit-"):
                return {
                    "checkpoints": [
                        {
                            "name": "enemy-alive-before-fight",
                            "frame": 3285,
                            "probes": [
                                {"address": "0x0202eb94", "size": 4, "value": "0x00000000"},
                                {"address": "0x0202eba6", "size": 1, "value": "0x00"},
                                {"address": "0x0202eba7", "size": 1, "value": "0x00"},
                            ],
                        },
                        {
                            "name": "artur-scripted-fight-lethal-hit",
                            "frame": 3296,
                            "probes": [
                                {"address": "0x0202eba6", "size": 1, "value": "0x00"},
                                {"address": "0x0202eba7", "size": 1, "value": "0x00"},
                            ],
                        },
                        {
                            "name": "enemy-dead-removed-by-kill",
                            "frame": 3305,
                            "probes": [
                                {"address": "0x0202eb94", "size": 4, "value": "0x00000000"},
                                {"address": "0x0202eba7", "size": 1, "value": "0x00"},
                            ],
                        },
                    ],
                }
            # Simulate stalled title screen on neg-mapcombat-<class> stop_condition run
            return {
                "terminal": {"reason": "max_frames"},
                "checkpoints": [{"name": f"{scenario.name}-end", "frame": 3499, "probes": []}],
            }

        with tempfile.TemporaryDirectory() as tmp:
            rom = Path(tmp) / "fake.gba"
            elf = Path(tmp) / "fake.elf"
            # Minimal fake ROM containing 0x5F at offset 1 (Mogall class byte at UnitDef_Ch4Enemy_0 + 1)
            rom.write_bytes(b"\x00\x5f" + b"\x00" * 62)
            elf.write_bytes(b"\x7fELF")
            with (
                mock.patch.object(runner, "_resolve_symbols", return_value=fake_syms),
                mock.patch.object(runner.gba_playtest, "capture", side_effect=fake_capture),
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    runner.verify_transporter_runtime(rom, elf, rom, elf)
                self.assertIn("map-combat hit/kill did not resolve", str(ctx.exception))

            # Early non-success terminal reasons (e.g., engine_stall at frame 3330) must NEVER be
            # treated as a positive ENTRY match even though frame < max_frames - 1.
            def fake_early_stall(_rom, scenario):
                return {
                    "terminal": {"reason": "engine_stall"},
                    "checkpoints": [{"name": f"{scenario.name}-end", "frame": 3330, "probes": []}],
                }

            with (
                mock.patch.object(runner, "_resolve_symbols", return_value=fake_syms),
                mock.patch.object(runner.gba_playtest, "capture", side_effect=fake_early_stall),
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    runner.verify_transporter_runtime(rom, elf)
                self.assertIn("reason=engine_stall", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
