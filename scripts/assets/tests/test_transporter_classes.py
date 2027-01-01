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


if __name__ == "__main__":
    unittest.main()
