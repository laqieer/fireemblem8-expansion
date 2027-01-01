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


def _read_indexed_png(path: Path) -> tuple[int, int, int, bytes, list[tuple[int, int, int]]]:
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
    return width, height, depth, raw, palette


class TransporterClassesTests(unittest.TestCase):
    def test_host_c_class_data_save_promotion_banim_and_rescue_behavior(self):
        """Compile real FE8 headers/tables with host cc and exercise 7-bit save packing,
        promotion lookup, unarmed battle animation selection, and rescue Con/Aid math."""
        classes_doc = json.loads((REPO_ROOT / "src/data/classes.json").read_text(encoding="utf-8"))
        by_class = {row["class"]: row for row in classes_doc["classes"]}
        grado_chars = json.loads(
            (REPO_ROOT / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8")
        )
        ch11_wagon_char = next(r for r in grado_chars["characters"] if r.get("characterId") == 0x9C)
        ch11_con_delta = int(ch11_wagon_char.get("base", {}).get("con", 0))

        tent_row = by_class["CLASS_TENT"]
        wagon_row = by_class["CLASS_TRANSPORTER_WAGON"]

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

/* Pull in real production tables */
#include "src/data_banimconf.c"
#include "src/classchg-data.c"

static int fail(const char * msg) {{
    fprintf(stderr, "FAIL: %s\\n", msg);
    return 1;
}}

static int resolve_banim_id(const struct BattleAnimDef * anim_def, int wpn_type) {{
    int i, j;
    if (!anim_def) return -1;
    for (i = 0; i < 2; i++) {{
        const struct BattleAnimDef * src = anim_def;
        for (j = 0; src->wtype; j++, src++) {{
            if ((i || src->wtype < 0x100)
                && (i != 1 || src->wtype >= 0x100)
                && ((src->wtype - 0x100) == wpn_type)) {{
                return src->index - 1;
            }}
        }}
    }}
    return -1;
}}

static int calc_aid(int con, u32 attrs) {{
    if (attrs & CA_MOUNTEDAID) {{
        if (attrs & CA_FEMALE)
            return 20 - con;
        return 25 - con;
    }}
    return con - 1;
}}

int main(void) {{
    struct GameSavePackedUnit packed;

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

    /* 4. Real BattleAnimDef lookup: unarmed (ITYPE_ITEM) -> 0xC9 Tent / 0xCA Wagon; sword negative control -> -1 */
    if (resolve_banim_id(AnimConf_101, ITYPE_ITEM) != 0xC9) return fail("AnimConf_101 unarmed != 0xC9");
    if (resolve_banim_id(AnimConf_102, ITYPE_ITEM) != 0xCA) return fail("AnimConf_102 unarmed != 0xCA");
    if (resolve_banim_id(AnimConf_101, ITYPE_SWORD) != -1) return fail("AnimConf_101 sword negative control failed");
    if (resolve_banim_id(AnimConf_102, ITYPE_SWORD) != -1) return fail("AnimConf_102 sword negative control failed");

    /* 5. Rescue Aid/Con contract: stock Wagon (Con=25) is unrescuable; Grado CH-11 Wagon (Con=10) is rescuable by mounted/flying allies */
    {{
        int stockWagonCon = {int(wagon_row["base"]["con"])};
        int tentCon = {int(tent_row["base"]["con"])};
        int ch11WagonCon = stockWagonCon + ({ch11_con_delta});
        int duesselAid = calc_aid(15, CA_MOUNTEDAID | CA_MOUNTED); /* 10 */
        int franzAid = calc_aid(9, CA_MOUNTEDAID | CA_MOUNTED);    /* 16 */
        int vanessaAid = calc_aid(5, CA_MOUNTEDAID | CA_FEMALE);   /* 15 */
        int natashaAid = calc_aid(4, CA_FEMALE);                   /* 3 */

        if (stockWagonCon != 25 || tentCon != 25) return fail("Stock Tent/Wagon baseCon != 25");
        if (stockWagonCon <= franzAid) return fail("Stock Wagon should not be rescuable by Cavalier");
        if (tentCon <= franzAid) return fail("Stock Tent should not be rescuable by Cavalier");
        if (ch11WagonCon != 10) return fail("Grado CH-11 Wagon Con != 10");
        if (!(ch11WagonCon <= duesselAid && ch11WagonCon <= franzAid && ch11WagonCon <= vanessaAid))
            return fail("Grado CH-11 Wagon must be rescuable by Duessel/Franz/Vanessa");
        if (ch11WagonCon <= natashaAid)
            return fail("Negative control: low-Aid Natasha should not rescue CH-11 Wagon");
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

        # Standing & moving map sprite PNGs + palette parity
        w_w, h_w, _, raw_w, pal_w = _read_indexed_png(
            REPO_ROOT / "graphics/unit_icon/wait/unit_icon_wait_Wagon_sheet.png"
        )
        self.assertEqual((w_w, h_w), (16, 96))
        self.assertEqual(len(pal_w), 16)
        self.assertTrue(any(b != 0 for b in raw_w))

        _, _, _, _, pal_tent = _read_indexed_png(
            REPO_ROOT / "graphics/unit_icon/wait/unit_icon_wait_Tent_sheet.png"
        )
        self.assertEqual(pal_w, pal_tent)

        w_m, h_m, _, raw_m, pal_m = _read_indexed_png(
            REPO_ROOT / "graphics/unit_icon/move/unit_icon_move_Wagon_sheet.png"
        )
        self.assertEqual((w_m, h_m), (32, 480))
        self.assertEqual(pal_m, pal_tent)
        self.assertTrue(any(b != 0 for b in raw_m))

        # Battle animation sheet + 4-faction palettes (Blue/Red/Green/Purple must all differ!)
        w_b, h_b, _, raw_b, pal_b = _read_indexed_png(
            REPO_ROOT / "graphics/banim/banim_yuso_no1_sheet_0.png"
        )
        self.assertEqual((w_b, h_b), (256, 64))
        self.assertEqual(len(pal_b), 16)
        self.assertTrue(any(b != 0 for b in raw_b))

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
            cw, ch, _, craw, cpal = _read_indexed_png(
                REPO_ROOT / f"graphics/portrait/portrait_{card_stem}_card.png"
            )
            self.assertEqual((cw, ch), (80, 72))
            self.assertEqual(len(cpal), 16)
            self.assertTrue(any(b != 0 for b in craw))
            self.assertEqual(
                len((REPO_ROOT / f"graphics/portrait/portrait_{card_stem}_palette.agbpal").read_bytes()),
                32,
            )

    def test_banim_motion_assembly_builds_valid_modes_oam_and_c01_blocking(self):
        """Assemble Tent and Wagon banim motion .s files with arm-none-eabi-as and verify
        12 valid mode offsets, non-empty OAM_R/OAM_L tables, and C01 blocking opcodes."""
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

                for sec in (".data.modes", ".data.oam_l", ".data.oam_r", ".data.script"):
                    out_bin = Path(tmp) / f"{stem}_{sec.lstrip('.')}.bin"
                    oc = subprocess.run(
                        [arm_objcopy, "-O", "binary", "-j", sec, str(obj), str(out_bin)],
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(oc.returncode, 0, msg=oc.stderr)
                    blob = out_bin.read_bytes()
                    if sec == ".data.modes":
                        self.assertEqual(len(blob), 96)
                        offsets = struct.unpack("<24I", blob)
                        # First 12 mode offsets strictly increasing; trailing 12 unused words zero
                        self.assertEqual(offsets[0], 0)
                        for a, b in zip(offsets[:11], offsets[1:12]):
                            self.assertLess(a, b)
                        self.assertEqual(offsets[12:], (0,) * 12)
                    elif sec in (".data.oam_l", ".data.oam_r"):
                        self.assertGreaterEqual(len(blob), 24)
                        self.assertEqual(len(blob) % 12, 0)
                        # Final 12-byte entry must be banim_frame_end (1, 0, 0)
                        self.assertEqual(struct.unpack_from("<3I", blob, len(blob) - 12), (1, 0, 0))
                    elif sec == ".data.script":
                        words = struct.unpack(f"<{len(blob) // 4}I", blob)
                        # Must include C01 wait_hp_deplete (0x85000001) and end_mode (0x80000000)
                        self.assertGreaterEqual(words.count(0x85000001), 12)
                        self.assertEqual(words.count(0x80000000), 12)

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
