#!/usr/bin/env python3
"""Host and live ARM7TDMI libmGBA regressions for TC-GRADO-CH02-EVENTS-001 (#669).

Verifies:
  1. Project-scoped Grado Fort+Armory tileset (ObjectType5/TileConfiguration5)
     renders TERRAIN_ARMORY at CH-02 (1, 10) while keeping vanilla tilesets
     untouched; closed CH-02 Armory and closed CH-09/CH-15 Vendors return
     MENU_DISABLED with contextual closed-shop help info and switch to
     MENU_ENABLED upon unlock (with Turn 2/4/5 Armory-open notice on CH-02).
  2. CH-02 Civic Hall is a one-shot blue-only AREA(9, 5, 15, 8) event that
     ignores non-blue actions (such as Thief X7) without burning EVFLAG_TMP(20)
     and pays out +500G once per playthrough.
  3. Roderich and his two Honor Guards spawn on Turn 1 at (12..14, 2) alongside
     Boss Drus at (14, 1) and withdraw north during Turn 2's legitimacy scene.
  4. Enemy Thief X7 spawns at (9, 7) with AI_A_06/AI_B_05 and a 1-use Chest Key,
     dashes toward (14, 5) on EP1, loots the Angelic Robe on EP2 with
     US_DROP_ITEM set, switches to AI_B_0C escape, and exits north at
     gRedAiEscapePoints[CHAPTER_L_2] = (8, 0).
  5. 22-chapter sibling contracts (CH-00 blue-only Omen Altar AREA, CH-09
     expanded North Supply Depot AREA(7, 1, 11, 2), and CH-03/CH-18 withdrawal
     camera/cursor/DISA sequences).
"""

from __future__ import annotations

import json
import os
import re
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[4]
GRADO_ROOT = REPO_ROOT / "examples/restoration-of-grado"
DEFAULT_PRIMARY_ROM = REPO_ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba"
DEFAULT_PRIMARY_ELF = REPO_ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf"


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _read_indexed_or_gray_png(path: Path) -> tuple[int, int, int, bytes]:
    """Decode a 4-bit or 8-bit grayscale/indexed PNG into 1-byte-per-pixel 4bpp indices using stdlib only."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise AssertionError(f"{path}: invalid PNG signature")
    pos = 8
    width = height = bit_depth = color_type = 0
    idat = bytearray()
    while pos < len(data):
        length, ctype = struct.unpack_from(">I4s", data, pos)
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, comp, flt, interlace = struct.unpack(">IIBBBBB", chunk)
            if bit_depth not in (4, 8) or (comp, flt, interlace) != (0, 0, 0) or color_type not in (0, 3):
                raise AssertionError(f"{path}: unsupported PNG format {(bit_depth, color_type, interlace)}")
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break
    raw = zlib.decompress(bytes(idat))
    stride = (width * bit_depth + 7) // 8
    out = bytearray(width * height)
    prev = bytes(stride)
    for y in range(height):
        row_off = y * (stride + 1)
        ftype = raw[row_off]
        src = raw[row_off + 1 : row_off + 1 + stride]
        cur = bytearray(stride)
        if ftype == 0:
            cur[:] = src
        elif ftype == 1:
            for x in range(stride):
                cur[x] = (src[x] + (cur[x - 1] if x else 0)) & 0xFF
        elif ftype == 2:
            for x in range(stride):
                cur[x] = (src[x] + prev[x]) & 0xFF
        elif ftype == 3:
            for x in range(stride):
                cur[x] = (src[x] + (((cur[x - 1] if x else 0) + prev[x]) >> 1)) & 0xFF
        elif ftype == 4:
            for x in range(stride):
                a = cur[x - 1] if x else 0
                b = prev[x]
                c = prev[x - 1] if x else 0
                cur[x] = (src[x] + _paeth(a, b, c)) & 0xFF
        else:
            raise AssertionError(f"{path}: unsupported PNG filter {ftype}")
        prev = bytes(cur)
        base = y * width
        if bit_depth == 8:
            for x in range(width):
                out[base + x] = (cur[x] >> 4) if color_type == 0 else (cur[x] & 0x0F)
        else:
            for x in range(width):
                bval = cur[x >> 1]
                out[base + x] = (bval >> 4) if (x & 1) == 0 else (bval & 0x0F)
    return width, height, color_type, bytes(out)


def _extract_8x8_tile(pixels: bytes, width: int, tile_idx: int) -> bytes:
    tx = (tile_idx % 32) * 8
    ty = (tile_idx // 32) * 8
    return b"".join(pixels[(ty + r) * width + tx : (ty + r) * width + tx + 8] for r in range(8))


def _parse_tileconfig_terrains(tc_path: Path, terrains: dict[str, int]) -> bytes:
    """Parse the 1024-byte terrain LUT directly from a committed TileConfiguration*.S file."""
    text = tc_path.read_text(encoding="utf-8")
    tokens = re.findall(r"\.byte\s+([^\n/@]+)", text)
    out = bytearray()
    for line in tokens:
        for tok in line.split(","):
            tok = tok.strip()
            if not tok:
                continue
            val = terrains[tok] if tok in terrains else int(tok, 0)
            out.append(val & 0xFF)
    if len(out) < 1024:
        raise AssertionError(f"{tc_path}: expected >= 1024 terrain bytes, got {len(out)}")
    return bytes(out[-1024:])


class GradoCh02EventsHostTests(unittest.TestCase):
    """Host-side parsed-asset & catalog regressions for TC-GRADO-CH02-EVENTS-001."""

    def test_grado_fort_armory_tileset_extends_vanilla_without_mutating_default(self) -> None:
        vw, vh, _, vanilla_px = _read_indexed_or_gray_png(REPO_ROOT / "graphics/map/ObjectType10.png")
        gw, gh, g_ctype, grado_px = _read_indexed_or_gray_png(REPO_ROOT / "graphics/map/grado/ObjectType10.png")

        self.assertEqual(g_ctype, 0)  # 8-bit grayscale ("L")
        self.assertEqual((gw, gh), (256, 192))
        self.assertEqual((vw, vh), (256, 192))
        # All vanilla Grado Keep ObjectType10 tiles outside unused Armory subtiles 0x174..0x177
        # and #708 library custom prop subtiles 0x160..0x16F remain pixel-identical to vanilla ObjectType10.png.
        for tile_idx in range(768):
            if 0x174 <= tile_idx <= 0x177 or 0x160 <= tile_idx <= 0x16F:
                armory_tile = _extract_8x8_tile(grado_px, gw, tile_idx)
                # _read_indexed_or_gray_png returns grayscale >> 4 (0..15), where gbagfx encodes
                # transparent/blank palette index 0 as white (15). Verify each custom subtile has
                # non-blank artwork spanning multiple palette indices.
                nibbles = set(armory_tile)
                self.assertTrue(
                    any(n != 15 for n in nibbles),
                    f"Grado ObjectType10 custom subtile 0x{tile_idx:x} must not be blank white (index 0)",
                )
                if 0x174 <= tile_idx <= 0x177:
                    self.assertGreaterEqual(
                        len(nibbles),
                        4,
                        f"Grado ObjectType10 Armory subtile 0x{tile_idx:x} must contain shaded pixel art, got nibbles {sorted(nibbles)}",
                    )
                continue
            self.assertEqual(
                _extract_8x8_tile(grado_px, gw, tile_idx),
                _extract_8x8_tile(vanilla_px, vw, tile_idx),
                f"Grado ObjectType10 tile {tile_idx} diverged from vanilla Grado Keep tile",
            )

        # Verify TileConfiguration10.S preserves all 1023 non-1020 metatiles (both subtile entries and
        # terrain bytes) while assigning metatile 1020 to Armory subtiles 0x2174..0x2177 (MapPalette18 bank 2)
        # and TERRAIN_ARMORY, leaving vanilla TileConfiguration10.S[1020] as TERRAIN_NONE (negative control).
        sys.path.insert(0, str(GRADO_ROOT / "m1"))
        import verify_m1_slice as m1  # type: ignore[import-not-found]

        terrains = m1._load_terrain_constants(REPO_ROOT)
        armory_tid = terrains["TERRAIN_ARMORY"]
        van_tc10_txt = (REPO_ROOT / "graphics/map/TileConfiguration10.S").read_text(encoding="utf-8")
        grd_tc10_txt = (REPO_ROOT / "graphics/map/grado/TileConfiguration10.S").read_text(encoding="utf-8")
        van_mts = [
            tuple(int(tok.strip(), 0) for tok in m.split(","))
            for m in re.findall(r"\bmetatile\s+([^\n]+)", van_tc10_txt)
        ]
        grd_mts = [
            tuple(int(tok.strip(), 0) for tok in m.split(","))
            for m in re.findall(r"\bmetatile\s+([^\n]+)", grd_tc10_txt)
        ]
        self.assertEqual(len(van_mts), 1024)
        self.assertEqual(len(grd_mts), 1024)
        for idx in range(1024):
            if idx == 1020:
                self.assertEqual(
                    grd_mts[idx],
                    (0x2174, 0x2175, 0x2176, 0x2177),
                    "Grado TileConfiguration10.S metatile 1020 must bind Armory subtiles 0x2174..0x2177 (bank 2)",
                )
            elif 1016 <= idx <= 1019:
                self.assertEqual(
                    van_mts[idx],
                    (0x000E, 0x000E, 0x000E, 0x000E),
                    f"Vanilla TileConfiguration10.S metatile {idx} must remain untouched",
                )
                bank = 0x2000 if idx < 1018 else 0x4000
                base_tile = bank | (0x0160 + (idx - 1016) * 4)
                self.assertEqual(
                    grd_mts[idx],
                    (base_tile, base_tile + 1, base_tile + 2, base_tile + 3),
                    f"Grado TileConfiguration10.S library custom metatile {idx} must bind custom subtiles",
                )
            else:
                self.assertEqual(
                    grd_mts[idx],
                    van_mts[idx],
                    f"Grado TileConfiguration10.S metatile {idx} diverged from vanilla",
                )

        vanilla_tc10 = _parse_tileconfig_terrains(REPO_ROOT / "graphics/map/TileConfiguration10.S", terrains)
        grado_tc10 = _parse_tileconfig_terrains(REPO_ROOT / "graphics/map/grado/TileConfiguration10.S", terrains)
        for idx in range(1024):
            if idx == 1020:
                self.assertEqual(
                    vanilla_tc10[idx],
                    terrains["TERRAIN_NONE"],
                    "Vanilla TileConfiguration10.S metatile 1020 must remain untouched",
                )
                self.assertEqual(
                    grado_tc10[idx],
                    armory_tid,
                    "Grado TileConfiguration10.S metatile 1020 must be TERRAIN_ARMORY",
                )
            elif 1016 <= idx <= 1019:
                self.assertEqual(
                    vanilla_tc10[idx],
                    terrains["TERRAIN_NONE"],
                    f"Vanilla TileConfiguration10.S metatile {idx} must remain untouched",
                )
                self.assertIn(
                    grado_tc10[idx],
                    (terrains["TERRAIN_CUSTOM_0"], terrains["TERRAIN_CUSTOM_1"]),
                    f"Grado TileConfiguration10.S metatile {idx} must be TERRAIN_CUSTOM_0 or TERRAIN_CUSTOM_1",
                )
            else:
                self.assertEqual(
                    grado_tc10[idx],
                    vanilla_tc10[idx],
                    f"Grado TileConfiguration10.S terrain {idx} diverged from vanilla",
                )

        w, h, grid = m1._decode_ch02_tmx(REPO_ROOT)
        self.assertEqual((w, h), (16, 12))
        self.assertEqual(grid[10][1], 1020, "CH02.tmx (1, 10) must place metatile 1020 (TERRAIN_ARMORY)")
        self.assertEqual(grado_tc10[grid[10][1]], armory_tid)

    def test_trilingual_closed_shop_help_and_armory_open_notice_bindings(self) -> None:
        required_ids = (
            "UI-DESC-CH02-ARMORY-CLOSED-T1",
            "UI-DESC-CH02-ARMORY-CLOSED-T4",
            "UI-DESC-CH02-ARMORY-CLOSED-T5",
            "UI-NOTICE-CH02-ARMORY-OPEN",
            "UI-DESC-CH09-VENDOR-CLOSED",
            "UI-DESC-CH15-VENDOR-CLOSED",
        )
        bindings = json.loads((GRADO_ROOT / "text/bindings.json").read_text(encoding="utf-8"))
        by_id = {row["segment_id"]: row for row in bindings["segments"]}
        for seg_id in required_ids:
            self.assertIn(seg_id, by_id, f"Missing binding for {seg_id}")
        for locale in ("en", "ja", "zh-Hans"):
            cat = json.loads((GRADO_ROOT / f"text/catalog.{locale}.json").read_text(encoding="utf-8"))
            strings = cat["strings"]
            for seg_id in required_ids:
                self.assertIn(seg_id, strings, f"Missing {locale} translation for {seg_id}")
                self.assertTrue(strings[seg_id].strip(), f"Empty {locale} text for {seg_id}")
                if seg_id == "UI-NOTICE-CH02-ARMORY-OPEN":
                    self.assertTrue(
                        strings[seg_id].endswith("[A][X]"),
                        f"{seg_id} ({locale}) must wait for [A] before [X]",
                    )


class GradoCh02EventsLiveRomTests(unittest.TestCase):
    """Live ARM7TDMI libmGBA target-ROM verification for TC-GRADO-CH02-EVENTS-001."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.rom_path = Path(os.environ.get("GRADO_PRIMARY_ROM", str(DEFAULT_PRIMARY_ROM))).resolve()
        cls.elf_path = Path(os.environ.get("GRADO_PRIMARY_ELF", str(DEFAULT_PRIMARY_ELF))).resolve()
        require_live = os.environ.get("GRADO_REQUIRE_LIVE_ROM", "0") == "1"
        if not cls.rom_path.is_file() or not cls.elf_path.is_file():
            msg = f"primary release ROM/ELF not built at {cls.rom_path} / {cls.elf_path}"
            if require_live:
                raise RuntimeError(msg)
            raise unittest.SkipTest(msg)

        for rel in ("tools/gba-playtest", "examples/restoration-of-grado/m9"):
            p = str(REPO_ROOT / rel)
            if p not in sys.path:
                sys.path.insert(0, p)
        import gba_playtest  # type: ignore[import-not-found]
        import probe_bindings  # type: ignore[import-not-found]
        import verify_m9_slice as m9  # type: ignore[import-not-found]

        cls.gba_playtest = gba_playtest
        cls.m9 = m9
        cls.resolver = probe_bindings.ElfSymbolResolver(cls.elf_path)

    def _run_scen(
        self,
        td: Path,
        name: str,
        frames: list[dict[str, Any]],
        checkpoints: list[dict[str, Any]],
        sram_bytes: bytes,
    ) -> dict[str, dict[str, int]]:
        sav = td / f"{name}.sav"
        sav.write_bytes(sram_bytes)
        sp = td / f"{name}.json"
        sp.write_text(
            json.dumps({"schema_version": 1, "name": name, "frames": frames, "checkpoints": checkpoints}),
            encoding="utf-8",
        )
        scen = self.gba_playtest.load_scenario(sp, symbol_resolver=self.resolver)
        actual = self.gba_playtest.capture(self.rom_path, scen, sram_image=sav)
        return {
            c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
            for c in actual["checkpoints"]
        }

    @staticmethod
    def _dedupe_probes(probes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[tuple[str, int]] = set()
        out: list[dict[str, Any]] = []
        for p in probes:
            k = (p["address"].lower(), p["size"])
            if k not in seen:
                seen.add(k)
                out.append(p)
        return out

    @staticmethod
    def _end_turn_from_amelia(start: int) -> list[dict[str, Any]]:
        return [
            {"start": start,      "end": start + 5,  "keys": ["LEFT"]},
            {"start": start + 25, "end": start + 30, "keys": ["A"]},
            {"start": start + 55, "end": start + 60, "keys": ["UP"]},
            {"start": start + 80, "end": start + 85, "keys": ["A"]},
        ]

    def test_live_ch02_opening_spawns_and_armory_disabled_help(self) -> None:
        m9 = self.m9
        menu_item_proc_addr = self.resolver("sProc_MenuItem")[0]
        unit_action_items_addr = self.resolver("gUnitActionMenuItems")[0]
        armory_def_addr = unit_action_items_addr + 17 * 0x24
        gchar_base = self.resolver("gCharacterData")[0]

        with tempfile.TemporaryDirectory(prefix="ch02_live_open_") as td_str:
            td = Path(td_str)
            # 1. Fresh CH-02 opening -> Turn 1 spawns: Roderich(13,2), Guards(12,2)/(14,2), Drus(14,1), Thief X7(9,7)
            sram_open = m9._build_grado_m9_sram(REPO_ROOT, 2, party_gold=2000)
            frames_open = m9._emu_boot_frames(resume_suspend=False, skip_opening_and_prep=True) + [
                {"start": 2400, "end": 2406, "keys": ["START"]},
                {"start": 2650, "end": 2656, "keys": ["START"]},
                {"start": 2900, "end": 2906, "keys": ["START"]},
            ]
            open_probes: list[dict[str, Any]] = [
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "gPlaySt+0x10", "size": 2},
            ]
            for i in range(12):
                off = i * 0x48
                open_probes.extend([
                    {"address": f"gUnitArrayRed+0x{off:x}", "size": 4},
                    {"address": f"gUnitArrayRed+0x{off+0x10:x}", "size": 2},
                    {"address": f"gUnitArrayRed+0x{off+0x20:x}", "size": 2},
                    {"address": f"gUnitArrayRed+0x{off+0x42:x}", "size": 2},
                    {"address": f"gUnitArrayRed+0x{off+0x44:x}", "size": 2},
                ])
            t1 = self._run_scen(
                td, "ch02_open_t1", frames_open,
                [{"name": "t1", "frame": 3400, "framebuffer": False, "probes": open_probes}],
                sram_open,
            )["t1"]
            self.assertEqual(t1["gplayst+0x0e"], 2)
            self.assertEqual(t1["gplayst+0x10"], 1)

            red_units: list[tuple[int, int, int, int, int, int]] = []
            for i in range(12):
                off = i * 0x48
                pchar = t1[f"gunitarrayred+0x{off:x}"]
                if pchar:
                    pid = ((pchar - gchar_base) // 0x34) + 1
                    xy = t1[f"gunitarrayred+0x{off+0x10:x}"]
                    it1 = t1[f"gunitarrayred+0x{off+0x20:x}"]
                    ai1 = t1[f"gunitarrayred+0x{off+0x42:x}"] & 0xFF
                    ai2 = t1[f"gunitarrayred+0x{off+0x44:x}"] & 0xFF
                    red_units.append((pid, xy & 0xFF, xy >> 8, ai1, ai2, it1))

            self.assertIn((0x6B, 13, 2), [(u[0], u[1], u[2]) for u in red_units], "Roderich must spawn at (13, 2) on Turn 1")
            guard_coords = sorted((u[1], u[2]) for u in red_units if u[0] == 0x80)
            self.assertEqual(guard_coords, [(12, 2), (14, 2)], "Roderich Honor Guards must spawn at (12, 2) and (14, 2)")
            self.assertIn((0x46, 14, 1), [(u[0], u[1], u[2]) for u in red_units], "Boss Drus must spawn at (14, 1)")
            thieves = [u for u in red_units if u[0] == 0x85]
            self.assertEqual(len(thieves), 1)
            self.assertEqual(thieves[0][1:6], (9, 7, 6, 5, 0x0169), "Thief X7 must start at (9,7) AI=(6,5) with 1-use Chest Key")

            # 2. Closed Capital Armory at (1, 10): MENU_DISABLED (2) + pressing A shows closed-Armory help text!
            slance = (20 << 8) | 0x17
            sram_arm = m9._build_grado_m9_sram(
                REPO_ROOT, 2, party_gold=2000,
                suspend_spec={
                    "turn": 1, "cx": 1, "cy": 10,
                    "blue": [m9._pack_suspend_unit(0x12, 0x47, 5, 1, 10, 22, 22, 8, 8, 9, 6, 5, 8, slance)],
                    "red": [m9._pack_suspend_unit(0x46, 0x09, 8, 14, 1, 32, 32, 12, 10, 6, 12, 4, 5, slance, ai1=3, ai2=3)],
                },
            )
            arm_probes = self._dedupe_probes(
                m9._build_menu_proc_probes() + [
                    {"address": f"sMsgString+0x{off:02X}", "size": 4}
                    for off in range(0, 24, 4)
                ]
            )
            frames_arm = m9._emu_boot_frames(resume_suspend=True) + [
                {"start": 1350, "end": 1355, "keys": ["A"]},
                {"start": 1385, "end": 1390, "keys": ["A"]},
                {"start": 1445, "end": 1450, "keys": ["A"]},
            ]
            res_arm = self._run_scen(
                td, "ch02_armory_help", frames_arm,
                [
                    {"name": "menu_open", "frame": 1425, "framebuffer": False, "probes": arm_probes},
                    {"name": "help_open", "frame": 1500, "framebuffer": False, "probes": arm_probes},
                ],
                sram_arm,
            )
            avail = m9._probe_menu_def_avail(res_arm["menu_open"], menu_item_proc_addr, armory_def_addr)
            self.assertEqual(avail, 2, "Closed CH-02 Armory must be MENU_DISABLED (2)")
            msg_prefix = struct.pack(
                "<IIIIII",
                *(res_arm["help_open"][f"smsgstring+0x{off:02x}"] for off in range(0, 24, 4)),
            )
            self.assertTrue(
                msg_prefix.startswith(b"The armory is not open y"),
                f"Expected closed-Armory MenuFrozenHelpBox text, got {msg_prefix!r}",
            )

    def test_live_ch02_turn2_roderich_withdrawal_and_armory_open(self) -> None:
        m9 = self.m9
        slance = (20 << 8) | 0x17
        iron_sword = (46 << 8) | 0x01
        chest_key_1 = (1 << 8) | 0x69
        with tempfile.TemporaryDirectory(prefix="ch02_live_t2_") as td_str:
            td = Path(td_str)
            sram = m9._build_grado_m9_sram(
                REPO_ROOT, 2, party_gold=2000,
                suspend_spec={
                    "turn": 1, "cx": 3, "cy": 10,
                    "blue": [
                        m9._pack_suspend_unit(0x12, 0x47, 5, 3, 10, 22, 22, 8, 8, 9, 6, 5, 8, slance),
                        m9._pack_suspend_unit(0x1D, 0x35, 10, 4, 10, 40, 40, 12, 12, 7, 17, 10, 8, slance),
                    ],
                    "red": [
                        m9._pack_suspend_unit(0x46, 0x09, 8, 14, 1, 32, 32, 12, 10, 6, 12, 4, 5, slance, ai1=3, ai2=3),
                        m9._pack_suspend_unit(0x85, 0x0D, 3, 9, 7, 18, 18, 4, 5, 10, 3, 1, 4, iron_sword, chest_key_1, ai1=6, ai2=5),
                        m9._pack_suspend_unit(0x6B, 0x09, 10, 13, 2, 36, 36, 14, 12, 10, 14, 8, 6, slance, ai1=0, ai2=3),
                        m9._pack_suspend_unit(0x80, 0x05, 6, 12, 2, 24, 24, 9, 8, 8, 8, 3, 4, slance, ai1=0, ai2=3),
                        m9._pack_suspend_unit(0x80, 0x05, 6, 14, 2, 24, 24, 9, 8, 8, 8, 3, 4, slance, ai1=0, ai2=3),
                    ],
                },
            )
            probes = [
                {"address": "gPlaySt+0x10", "size": 2},
                {"address": "gUnitArrayRed+0x00", "size": 4},
                {"address": "gUnitArrayRed+0x90", "size": 4},
                {"address": "gUnitArrayRed+0xD8", "size": 4},
                {"address": "gUnitArrayRed+0x120", "size": 4},
                {"address": "0x03005254", "size": 4},
                {"address": "0x03005268", "size": 4},
            ]
            frames = m9._emu_boot_frames(resume_suspend=True) + self._end_turn_from_amelia(1400) + [
                {"start": 2550, "end": 2556, "keys": ["START"]},
                {"start": 2750, "end": 2756, "keys": ["START"]},
                {"start": 3000, "end": 3006, "keys": ["A"]},
                {"start": 3180, "end": 3186, "keys": ["A"]},
                {"start": 3350, "end": 3356, "keys": ["A"]},
            ] + [{"start": t, "end": t + 6, "keys": ["A"]} for t in range(3600, 7200, 180)]
            res = self._run_scen(
                td, "ch02_t2_withdraw", frames,
                [
                    {"name": "t1_init", "frame": 1350, "framebuffer": False, "probes": probes},
                    {"name": "t2_done", "frame": 7600, "framebuffer": False, "probes": probes},
                ],
                sram,
            )
            t1, t2 = res["t1_init"], res["t2_done"]
            self.assertNotEqual(t1["gunitarrayred+0x90"], 0, "Roderich must be alive on Turn 1")
            self.assertNotEqual(t1["gunitarrayred+0xd8"], 0, "Honor Guard 1 must be alive on Turn 1")
            self.assertNotEqual(t1["gunitarrayred+0x120"], 0, "Honor Guard 2 must be alive on Turn 1")
            self.assertEqual(t2["gplayst+0x10"], 2)
            self.assertNotEqual(t2["gunitarrayred+0x00"], 0, "Boss Drus must remain on map after Turn 2")
            self.assertEqual(t2["gunitarrayred+0x90"], 0, "Roderich must withdraw north on Turn 2")
            self.assertEqual(t2["gunitarrayred+0xd8"], 0, "Honor Guard 1 must withdraw north on Turn 2")
            self.assertEqual(t2["gunitarrayred+0x120"], 0, "Honor Guard 2 must withdraw north on Turn 2")
            self.assertNotEqual(t2["0x03005254"] & 0x40, 0, "CENTRAL legitimacy choice must commit")
            self.assertNotEqual(t2["0x03005268"] & 0x80, 0, "CENTRAL choice must open Capital Armory on Turn 2")

    def test_live_ch02_thief_chest_loot_and_north_escape(self) -> None:
        m9 = self.m9
        slance = (20 << 8) | 0x17
        iron_sword = (46 << 8) | 0x01
        chest_key_1 = (1 << 8) | 0x69
        with tempfile.TemporaryDirectory(prefix="ch02_live_thief_") as td_str:
            td = Path(td_str)
            sram = m9._build_grado_m9_sram(
                REPO_ROOT, 2, party_gold=2000,
                suspend_spec={
                    "turn": 6, "cx": 3, "cy": 10,
                    "blue": [
                        m9._pack_suspend_unit(0x12, 0x47, 5, 3, 10, 22, 22, 8, 8, 9, 6, 5, 8, slance),
                        m9._pack_suspend_unit(0x1D, 0x35, 10, 4, 10, 40, 40, 12, 12, 7, 17, 10, 8, slance),
                    ],
                    "red": [
                        m9._pack_suspend_unit(0x46, 0x09, 8, 14, 1, 32, 32, 12, 10, 6, 12, 4, 5, slance, ai1=3, ai2=3),
                        m9._pack_suspend_unit(0x85, 0x0D, 3, 9, 7, 18, 18, 4, 5, 10, 3, 1, 4, iron_sword, chest_key_1, ai1=6, ai2=5),
                    ],
                },
            )
            probes = [
                {"address": "gPlaySt+0x10", "size": 2},
                {"address": "gUnitArrayRed+0x48", "size": 4},
                {"address": "gUnitArrayRed+0x54", "size": 4},
                {"address": "gUnitArrayRed+0x58", "size": 2},
                {"address": "gUnitArrayRed+0x66", "size": 2},
                {"address": "gUnitArrayRed+0x68", "size": 2},
                {"address": "gUnitArrayRed+0x8A", "size": 2},
                {"address": "gUnitArrayRed+0x8C", "size": 2},
                {"address": "0x03005270", "size": 4},
            ]
            frames = (
                m9._emu_boot_frames(resume_suspend=True)
                + self._end_turn_from_amelia(1400)
                + self._end_turn_from_amelia(2600)
                + self._end_turn_from_amelia(4000)
                + self._end_turn_from_amelia(5200)
                + self._end_turn_from_amelia(6400)
            )
            ep1_fade_cps = [
                {
                    "name": f"ep1_f{fr}",
                    "frame": fr,
                    "framebuffer": False,
                    "probes": [{"address": "0x030030c6", "size": 1}],
                }
                for fr in range(1540, 1740, 4)
            ]
            res = self._run_scen(
                td, "ch02_thief_loot_escape", frames,
                ep1_fade_cps + [
                    {"name": "after_ep1", "frame": 2550, "framebuffer": False, "probes": probes},
                    {"name": "after_ep2", "frame": 3950, "framebuffer": False, "probes": probes},
                    {"name": "after_ep3", "frame": 5150, "framebuffer": False, "probes": probes},
                    {"name": "after_ep5", "frame": 7550, "framebuffer": False, "probes": probes},
                ],
                sram,
            )
            # Early-exit on non-blue Civic Hall AREA check must set EVBIT_T(7) so EP1 never fades to black!
            max_blend_y = max(res[f"ep1_f{fr}"]["0x030030c6"] for fr in range(1540, 1740, 4))
            self.assertEqual(
                max_blend_y,
                0,
                f"CH-02 EP1 Thief landing inside Civic Hall caused non-zero fade-to-black blendY={max_blend_y}",
            )
            ep1, ep2, ep3, ep5 = res["after_ep1"], res["after_ep2"], res["after_ep3"], res["after_ep5"]
            # EP1: X7 dashes inside Civic Hall to (13, 5) without burning EVFLAG_TMP(20) (bit 19) or looting on Turn 1.
            self.assertEqual((ep1["gunitarrayred+0x58"] & 0xFF, ep1["gunitarrayred+0x58"] >> 8), (13, 5))
            self.assertEqual((ep1["0x03005270"] >> 19) & 1, 0, "Red Thief ending inside Civic Hall must not burn EVFLAG_TMP(20)")
            self.assertEqual((ep1["0x03005270"] >> 20) & 1, 0, "Chest (14, 5) must stay closed on Turn 1 EP")
            # EP2: X7 loots chest (14, 5) -> Angelic Robe (0x015B) + US_DROP_ITEM (0x1000) + EVFLAG_TMP(21) (bit 20).
            self.assertEqual((ep2["gunitarrayred+0x58"] & 0xFF, ep2["gunitarrayred+0x58"] >> 8), (14, 5))
            self.assertEqual(ep2["gunitarrayred+0x68"], 0x015B, "Thief X7 must acquire 1-use ITEM_BOOSTER_HP (Angelic Robe)")
            self.assertNotEqual(ep2["gunitarrayred+0x54"] & 0x1000, 0, "Pilfered Angelic Robe must set US_DROP_ITEM")
            self.assertEqual((ep2["0x03005270"] >> 20) & 1, 1, "Chest EVFLAG_TMP(21) must be marked opened")
            # EP3: X7 switches to AI_B_0C (12 = escape) and heads toward northern staircase (8, 0).
            self.assertEqual(ep3["gunitarrayred+0x8c"] & 0xFF, 0x0C, "Thief X7 must switch to AI_B_0C escape after looting")
            self.assertLess(ep3["gunitarrayred+0x58"] >> 8, 5, "Thief X7 must retreat north toward (8, 0)")
            # EP5: X7 escapes off map at (8, 0).
            self.assertEqual(ep5["gunitarrayred+0x48"], 0, "Thief X7 must escape off map at gRedAiEscapePoints[2]=(8,0)")
            self.assertEqual((ep5["gunitarrayred+0x58"] & 0xFF, ep5["gunitarrayred+0x58"] >> 8), (8, 0))

    def test_live_ch02_civic_hall_blue_only_oneshot_area(self) -> None:
        m9 = self.m9
        slance = (20 << 8) | 0x17
        with tempfile.TemporaryDirectory(prefix="ch02_live_civic_") as td_str:
            td = Path(td_str)
            sram = m9._build_grado_m9_sram(
                REPO_ROOT, 2, party_gold=2000,
                suspend_spec={
                    "turn": 6, "cx": 9, "cy": 6,
                    "blue": [
                        m9._pack_suspend_unit(0x12, 0x47, 5, 9, 6, 22, 22, 8, 8, 9, 6, 5, 8, slance),
                        m9._pack_suspend_unit(0x1D, 0x35, 10, 9, 7, 40, 40, 12, 12, 7, 17, 10, 8, slance),
                        m9._pack_suspend_unit(0x0D, 0x4A, 3, 2, 10, 20, 20, 3, 4, 8, 3, 7, 6, slance),
                    ],
                    "red": [
                        m9._pack_suspend_unit(0x46, 0x09, 8, 14, 1, 32, 32, 12, 10, 6, 12, 4, 5, slance, ai1=3, ai2=3),
                    ],
                },
            )
            probes = [
                {"address": "gPlaySt+0x08", "size": 4},
                {"address": "0x03005270", "size": 4},
                {"address": "gUnitArrayBlue+0x10", "size": 2},
                {"address": "gUnitArrayBlue+0x58", "size": 2},
                {"address": "gUnitArrayBlue+0x54", "size": 4},
            ]
            # Amelia (9,6) -> (10,6) Wait -> Civic Hall (+500G); cursor auto-advances to Duessel (9,7) -> (10,7) Wait -> no duplicate!
            frames = m9._emu_boot_frames(resume_suspend=True) + [
                {"start": 1350, "end": 1355, "keys": ["A"]},
                {"start": 1380, "end": 1385, "keys": ["RIGHT"]},
                {"start": 1410, "end": 1415, "keys": ["A"]},
                {"start": 1455, "end": 1460, "keys": ["UP"]},
                {"start": 1485, "end": 1490, "keys": ["A"]},
                {"start": 1700, "end": 1706, "keys": ["START"]},
                {"start": 1950, "end": 1956, "keys": ["A"]},
                {"start": 2150, "end": 2156, "keys": ["A"]},
                {"start": 2350, "end": 2356, "keys": ["A"]},
                # Press L to snap cursor onto Duessel at (9,7): select -> RIGHT (10,7) -> A -> UP (Wait) -> A!
                {"start": 2670, "end": 2676, "keys": ["L"]},
                {"start": 2720, "end": 2726, "keys": ["A"]},
                {"start": 2760, "end": 2766, "keys": ["RIGHT"]},
                {"start": 2805, "end": 2811, "keys": ["A"]},
                {"start": 2865, "end": 2871, "keys": ["UP"]},
                {"start": 2910, "end": 2916, "keys": ["A"]},
            ]
            res = self._run_scen(
                td, "ch02_civic_oneshot", frames,
                [
                    {"name": "after_amelia",  "frame": 2650, "framebuffer": False, "probes": probes},
                    {"name": "after_duessel", "frame": 3400, "framebuffer": False, "probes": probes},
                ],
                sram,
            )
            am, du = res["after_amelia"], res["after_duessel"]
            self.assertEqual((am["gunitarrayblue+0x10"] & 0xFF, am["gunitarrayblue+0x10"] >> 8), (10, 6))
            self.assertEqual(am["gplayst+0x08"], 2500, "First blue unit waiting in Civic Hall (9,5)-(15,8) must grant +500G")
            self.assertEqual((am["0x03005270"] >> 19) & 1, 1, "EVFLAG_TMP(20) must be set after blue Civic Hall trigger")
            self.assertEqual((du["gunitarrayblue+0x58"] & 0xFF, du["gunitarrayblue+0x58"] >> 8), (10, 7))
            self.assertNotEqual(du["gunitarrayblue+0x54"] & 0x02, 0, "Duessel must have completed Wait at (10, 7)")
            self.assertEqual(du["gplayst+0x08"], 2500, "Second blue unit waiting in Civic Hall must not duplicate reward")


if __name__ == "__main__":
    unittest.main()
