"""Live ARM7TDMI + libmGBA runtime verification for brand-new custom map tilesets (issue #709, TC-MAPS-CUSTOM-TILESET-001)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
SANCTUM_DIR = ROOT / "graphics/map/custom_tilesets/astral_sanctum"
sys.path.insert(0, str(ROOT / "tools/gba-playtest"))
sys.path.insert(0, str(ROOT / "tools/gba-playtest/tests"))

from host_mode import live_artifact_testcase  # noqa: E402
from probe_bindings import resolve_elf_symbol, resolve_elf_symbol_address  # noqa: E402


PROBE_FMT = "<27I"
PROBE_FIELDS = (
    "phase",
    "unexpectedCalls",
    "width",
    "height",
    "terrainWall",
    "terrainRoof",
    "terrainFloor",
    "terrainMagic",
    "terrainPillar",
    "terrainThrone",
    "terrainChestFull",
    "terrainChestEmpty",
    "terrainDoor",
    "terrainBrace",
    "terrainFence",
    "terrainWater",
    "terrainStairs",
    "vramFirstWord",
    "vramTile1Word",
    "palDayEntry",
    "palFogEntry",
    "customSlot236NonNull",
    "customSlot240Null",
    "waterTileBeforeRefresh",
    "waterTileAfterRefresh",
    "waterTerrainAfterRefresh",
    "vanillaWaterTileAfterRefresh",
)


def _run(cmd, *, cwd=ROOT, timeout=120):
    cp = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False)
    if cp.returncode != 0:
        raise RuntimeError(
            f"command failed ({cp.returncode}): {' '.join(str(c) for c in cmd)}\n"
            f"STDOUT:\n{cp.stdout}\nSTDERR:\n{cp.stderr}"
        )
    return cp


def _expected_pixel_hex(config: bytes, graphics: bytes, palette: bytes, metatile: int, px: int, py: int, *, fog: bool) -> str:
    tile = struct.unpack_from("<H", config, 2 * (metatile * 4 + 2 * (py // 8) + px // 8))[0]
    lx, ly = px % 8, py % 8
    if tile & 0x400:
        lx = 7 - lx
    if tile & 0x800:
        ly = 7 - ly
    packed = graphics[32 * (tile & 0x3FF) + 4 * ly + lx // 2]
    color = (packed >> (4 * (lx % 2))) & 15
    if color == 0:
        return "0x000000"
    pbank = (tile >> 12) + (5 if fog else 0)
    bgr = struct.unpack_from("<H", palette, 32 * pbank + 2 * color)[0]
    channels = (bgr & 31, (bgr >> 5) & 31, (bgr >> 10) & 31)
    return "0x" + "".join(f"{(ch << 3) | (ch >> 2):02x}" for ch in channels)


@live_artifact_testcase("Custom brand-new map tileset ARM7TDMI/libmGBA runtime verification")
class CustomTilesetNativeTests(unittest.TestCase):
    def test_live_arm7tdmi_custom_tileset_vram_palette_terrain_and_default_control(self) -> None:
        from scripts.localization.game_catalog.tests.runtime.initial_cache_native import _selected_tools

        tools = _selected_tools(os.environ)
        paths = {
            name: str((ROOT / os.environ[name]).absolute())
            for name in ("MODERN_BINUTILS_DIR", "MODERN_NEWLIB_INCLUDE", "MODERN_NEWLIB_LIB")
            if os.environ.get(name)
        }
        driver_flags = ["-B" + paths["MODERN_BINUTILS_DIR"] + "/"] if "MODERN_BINUTILS_DIR" in paths else []
        newlib = paths.get(
            "MODERN_NEWLIB_INCLUDE",
            "/usr/include/newlib" if Path("/usr/include/newlib/stdlib.h").is_file() else "",
        )
        library_flags = ["-L" + paths["MODERN_NEWLIB_LIB"]] if "MODERN_NEWLIB_LIB" in paths else []

        gbagfx = os.environ.get("GBAGFX", str(ROOT / "tools/gbagfx/gbagfx"))
        if not Path(gbagfx).is_file():
            _run(["make", "-C", str(ROOT / "tools/gbagfx")])

        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="custom-tileset-native-", dir=ROOT / "build") as td:
            work = Path(td)
            (work / "src/data").mkdir(parents=True)
            (work / "src/data/chapter_settings.h").write_text('#include "chapterdata.h"\n', encoding="ascii")
            (work / "sound").mkdir()

            # Build real GBA hardware binaries for Astral Sanctum via gbagfx + arm-none-eabi-gcc
            obj_4bpp = work / "ObjectTypeAstralSanctum.4bpp"
            obj_lz = work / "ObjectTypeAstralSanctum.4bpp.lz"
            _run([gbagfx, SANCTUM_DIR / "ObjectTypeAstralSanctum.png", obj_4bpp])
            _run([gbagfx, obj_4bpp, obj_lz])
            graphics_bytes = obj_4bpp.read_bytes()

            pal_bin = work / "MapPaletteAstralSanctum.gbapal"
            _run([gbagfx, SANCTUM_DIR / "MapPaletteAstralSanctum.pal", pal_bin])
            palette_bytes = pal_bin.read_bytes()
            self.assertEqual(len(palette_bytes), 320)

            tc_o = work / "tc.o"
            tc_bin = work / "TileConfigurationAstralSanctum.bin"
            tc_lz = work / "TileConfigurationAstralSanctum.bin.lz"
            _run([
                tools["MODERN_CC"], *driver_flags, "-mcpu=arm7tdmi",
                "-I" + str(ROOT), "-c", SANCTUM_DIR / "TileConfigurationAstralSanctum.S", "-o", tc_o,
            ])
            _run([tools["MODERN_OBJCOPY"], "-O", "binary", tc_o, tc_bin])
            config_bytes = tc_bin.read_bytes()
            self.assertEqual(len(config_bytes), 9216)
            _run([gbagfx, tc_bin, tc_lz])

            map_bin = work / "sample_sanctum.bin"
            map_lz = work / "sample_sanctum.bin.lz"
            _run([sys.executable, "-B", ROOT / "scripts/mar_to_map.py", SANCTUM_DIR / "sample_sanctum.mar", map_bin])
            _run([gbagfx, map_bin, map_lz])
            map_bytes = map_bin.read_bytes()

            assets_s = work / "assets.S"
            assets_s.write_text(
                f'.section .rodata.ObjectTypeAstralSanctum, "a", %progbits\n.balign 4\n'
                f'.global ObjectTypeAstralSanctum\nObjectTypeAstralSanctum:\n.incbin {json.dumps(str(obj_lz))}\n'
                f'.section .rodata.MapPaletteAstralSanctum, "a", %progbits\n.balign 4\n'
                f'.global MapPaletteAstralSanctum\nMapPaletteAstralSanctum:\n.incbin {json.dumps(str(pal_bin))}\n'
                f'.section .rodata.TileConfigurationAstralSanctum, "a", %progbits\n.balign 4\n'
                f'.global TileConfigurationAstralSanctum\nTileConfigurationAstralSanctum:\n.incbin {json.dumps(str(tc_lz))}\n'
                f'.section .rodata.SampleSanctumMap, "a", %progbits\n.balign 4\n'
                f'.global SampleSanctumMap\nSampleSanctumMap:\n.incbin {json.dumps(str(map_lz))}\n',
                encoding="ascii",
            )

            # Minimal message table for bmlib/bm dependencies
            (work / "texts.txt").write_text("## MSG_PROBE\nProbe[X]\n", encoding="ascii")
            (work / "textdefs.txt").write_text("[X] = 0\n", encoding="ascii")
            msg_c = work / "msg_data.c"
            _run([
                sys.executable, "-B", ROOT / "scripts/texttools/textprocess.py",
                work / "texts.txt", work / "textdefs.txt", msg_c, work / "native_msg.h", "utf8",
            ])

            c_flags = [
                *driver_flags, "-mcpu=arm7tdmi", "-mthumb", "-mthumb-interwork",
                "-mabi=aapcs", "-std=gnu89", "-ffreestanding", "-fno-builtin",
                "-fno-common", "-fno-pic", "-fno-pie", "-fno-unwind-tables",
                "-fno-asynchronous-unwind-tables", "-ffunction-sections", "-fdata-sections",
                "-O1", "-g3", "-DMODERN=1", "-DNONMATCHING=1",
                "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=1u",
                "-DFE8_EXPANSION_DEFAULT_LOCALE_ID=0",
                "-I" + str(work), "-I" + str(ROOT / "include"), "-I" + str(ROOT),
                *(["-isystem", newlib] if newlib else []),
                "-Werror=implicit-function-declaration", "-Werror=incompatible-pointer-types",
            ]

            shared_dir = work / "shared"
            shared_dir.mkdir()
            for idx, src in enumerate([
                *(ROOT / "src" / n for n in (
                    "bmmap.c", "bmlib.c", "chapterdata.c", "bm.c", "bmio.c", "hardware.c",
                    "proc.c", "expansion_custom_tileset.c",
                )),
                msg_c,
            ]):
                _run([tools["MODERN_CC"], *c_flags, "-c", src, "-o", shared_dir / f"c{idx:02d}_{src.stem}.o"])

            _run([
                tools["MODERN_CC"], *driver_flags, "-mcpu=arm7tdmi", "-mthumb-interwork",
                "-I" + str(ROOT), "-c", ROOT / "sound/music_player_table.s",
                "-o", work / "sound/music_player_table.o",
            ])
            boot_s = ROOT / "scripts/localization/game_catalog/tests/runtime/module_native_boot.S"
            for src, name in (
                (ROOT / "src/rom_header.s", "00_header.o"),
                (boot_s, "01_boot.o"),
                (ROOT / "src/libagbsyscall.s", "02_syscalls.o"),
                (ROOT / "asm/arm.s", "03_arm.o"),
                (ROOT / "asm/arm_call.s", "04_arm_call.o"),
                (assets_s, "05_assets.o"),
            ):
                _run([
                    tools["MODERN_CC"], *driver_flags, "-mcpu=arm7tdmi", "-mthumb-interwork",
                    "-I" + str(ROOT / "include"), "-I" + str(ROOT),
                    "-c", src, "-o", shared_dir / name,
                ])

            (work / "module.ld").write_text(
                f"""
OUTPUT_ARCH(arm)
ENTRY(Init)
MEMORY {{
 ROM(rx): ORIGIN = 0x08000000, LENGTH = 1M
 EWRAM(rwx): ORIGIN = 0x02000000, LENGTH = 256K
 IWRAM(rwx): ORIGIN = 0x03000000, LENGTH = 32K
}}
__hq_mixer_enabled = 0;
SECTIONS {{
 .rom : {{
  KEEP({shared_dir}/00_header.o(.text)) KEEP({shared_dir}/01_boot.o(.text.boot))
  *(.text*) *(.rodata*) . = ALIGN(4);
 }} > ROM
 .data : {{ __data_start = .; *(.data*) . = ALIGN(4); __data_end = .; }} > EWRAM AT> ROM
 __data_load = LOADADDR(.data);
 .ewram (NOLOAD) : {{
  __ewram_start = .;
  *(ewram_data*) *(ewram_overlay*) *(.bss*) *(COMMON) . = ALIGN(4);
  __ewram_end = .;
 }} > EWRAM
 .iwram (NOLOAD) : {{
  __iwram_start = .;
  INCLUDE {ROOT}/linker/iwram.ld
  *(iwram_data*) . = ALIGN(4); __iwram_end = .;
 }} > IWRAM
 /DISCARD/ : {{ *(.comment) *(.note*) }}
}}
ASSERT(SIZEOF(.iwram) < 0x7800, "module IWRAM overlaps stack")
ASSERT(SIZEOF(.data) + SIZEOF(.ewram) < 0x40000, "module EWRAM overflow")
""",
                encoding="ascii",
            )

            def _run_case(name: str, extra_defines: list[str], extra_sources: list[Path], *, check_pixels: bool, fog: bool) -> dict[str, int]:
                cdir = work / name
                cdir.mkdir()
                case_objs = []
                driver_obj = cdir / "driver.o"
                _run([
                    tools["MODERN_CC"], *c_flags, *extra_defines,
                    "-c", ROOT / "tools/gba-playtest/tests/c/custom_tileset_native.c", "-o", driver_obj,
                ])
                case_objs.append(driver_obj)
                for idx, esrc in enumerate(extra_sources):
                    eobj = cdir / f"extra{idx}.o"
                    _run([tools["MODERN_CC"], *c_flags, "-c", esrc, "-o", eobj])
                    case_objs.append(eobj)

                elf, rom = cdir / "module.elf", cdir / "module.gba"
                _run([
                    tools["MODERN_CC"], *driver_flags, *library_flags,
                    "-mcpu=arm7tdmi", "-mthumb", "-mthumb-interwork", "-mabi=aapcs",
                    "-nostartfiles", "-Wl,--gc-sections", "-Wl,--no-undefined",
                    "-Wl,-T," + str(work / "module.ld"),
                    *sorted(shared_dir.glob("*.o")), *case_objs,
                    "-lc", "-lnosys", "-lgcc", "-o", elf,
                ], cwd=work)
                empty_data = (
                    resolve_elf_symbol_address(elf, "__data_start", tools["MODERN_NM"])
                    == resolve_elf_symbol_address(elf, "__data_end", tools["MODERN_NM"])
                )
                _run([
                    tools["MODERN_OBJCOPY"], "-O", "binary", "--gap-fill=0xff",
                    *(["--remove-section=.data"] if empty_data else []), elf, rom,
                ], cwd=cdir)

                _, size = resolve_elf_symbol(elf, "gCustomTilesetProbe", tools["MODERN_NM"])
                self.assertEqual(size, struct.calcsize(PROBE_FMT))

                pixel_probes = []
                if check_pixels:
                    # Probe representative visible cells across all 4 palette banks (y < 10 -> on-screen 240x160 GBA LCD!)
                    for tx, ty in ((0, 0), (1, 1), (1, 2), (3, 2), (6, 2), (7, 2), (4, 3), (2, 4), (5, 5), (1, 8)):
                        raw_tile = struct.unpack_from("<H", map_bytes, 2 + 2 * (ty * 15 + tx))[0]
                        mt = raw_tile >> 2
                        for px, py in ((2, 2), (8, 8), (13, 13)):
                            pixel_probes.append({
                                "x": tx * 16 + px,
                                "y": ty * 16 + py,
                                "expected": _expected_pixel_hex(config_bytes, graphics_bytes, palette_bytes, mt, px, py, fog=fog),
                            })

                scenario = cdir / "scenario.json"
                scenario.write_text(json.dumps({
                    "schema_version": 1,
                    "name": "custom-tileset-" + name,
                    "frames": [],
                    "checkpoints": [{
                        "name": "tileset-probe",
                        "frame": 30,
                        "framebuffer": check_pixels,
                        "probes": [
                            {"address": f"gCustomTilesetProbe+0x{offset:x}", "size": 4}
                            for offset in range(0, size, 4)
                        ],
                        "pixel_probes": pixel_probes,
                    }],
                }), encoding="ascii")

                capture = cdir / "capture.json"
                _run([
                    sys.executable, "-B", ROOT / "tools/gba-playtest/gba_playtest.py", "capture",
                    "--rom", rom, "--elf", elf, "--nm", tools["MODERN_NM"],
                    "--scenario", scenario, "--output", capture,
                ])
                chk = json.loads(capture.read_text(encoding="utf-8"))["checkpoints"][0]
                if check_pixels:
                    self.assertEqual(len(chk["pixel_probes"]), len(pixel_probes))
                    exp_by_xy = {(e["x"], e["y"]): e["expected"] for e in pixel_probes}
                    for pp in chk["pixel_probes"]:
                        got_rgb = pp.get("rgb", pp.get("value"))
                        xy = (pp["x"], pp["y"])
                        self.assertEqual(got_rgb, exp_by_xy[xy], f"pixel mismatch ({name}) at {xy}: {pp}")
                by_addr = {p["address"]: int(p["value"], 16) for p in chk["probes"]}
                raw = b"".join(by_addr[f"gCustomTilesetProbe+0x{offset:x}"].to_bytes(4, "little") for offset in range(0, size, 4))
                res = dict(zip(PROBE_FIELDS, struct.unpack(PROBE_FMT, raw)))
                if check_pixels:
                    res["_framebuffer_hash"] = chk["framebuffer_hash"]
                return res

            # 1. Positive daylight run with real PPU pixel verification
            day = _run_case("daylight", ["-DCUSTOM_TILESET_REGISTER_PROTOTYPE=1"], [], check_pixels=True, fog=False)
            self.assertEqual((day["phase"], day["unexpectedCalls"]), (2, 0))
            self.assertEqual((day["width"], day["height"]), (15, 12))
            self.assertEqual(day["customSlot236NonNull"], 1)
            self.assertEqual(day["customSlot240Null"], 1)
            self.assertEqual(day["terrainRoof"], 0x22)
            self.assertEqual(day["terrainWall"], 0x1A)
            self.assertEqual(day["terrainFloor"], 0x17)
            self.assertEqual(day["terrainMagic"], 0x18)
            self.assertEqual(day["terrainPillar"], 0x1D)
            self.assertEqual(day["terrainThrone"], 0x1F)
            self.assertEqual(day["terrainChestFull"], 0x21)
            self.assertEqual(day["terrainChestEmpty"], 0x20)
            self.assertEqual(day["terrainDoor"], 0x1E)
            self.assertEqual(day["terrainBrace"], 0x3F)
            self.assertEqual(day["terrainFence"], 0x19)
            self.assertEqual(day["terrainWater"], 0x3C)
            self.assertEqual(day["terrainStairs"], 0x2D)
            self.assertEqual(day["vramFirstWord"], struct.unpack_from("<I", graphics_bytes, 0)[0])
            self.assertEqual(day["vramTile1Word"], struct.unpack_from("<I", graphics_bytes, 32)[0])
            self.assertEqual(day["palDayEntry"], struct.unpack_from("<H", palette_bytes, 2)[0])
            self.assertEqual(day["palFogEntry"], struct.unpack_from("<H", palette_bytes, 5 * 32 + 2)[0])
            self.assertNotEqual(day["palDayEntry"], day["palFogEntry"])
            # RefreshChapterMap() preserves custom Astral Sanctum water cell (2,4) while vanilla chapter 1 substitutes 0x358
            self.assertEqual(day["waterTileAfterRefresh"], day["waterTileBeforeRefresh"])
            self.assertNotIn(day["waterTileAfterRefresh"], (0x2D8, 0x2DC, 0x358, 0x35C))
            self.assertEqual(day["waterTerrainAfterRefresh"], 0x3C)
            self.assertEqual(day["vanillaWaterTileAfterRefresh"], 0x358)

            # 2. Positive fog-of-war run with real PPU darkened-palette pixel verification
            fog_res = _run_case(
                "fog",
                ["-DCUSTOM_TILESET_REGISTER_PROTOTYPE=1", "-DCUSTOM_TILESET_FOG_VIEW=1"],
                [],
                check_pixels=True,
                fog=True,
            )
            self.assertEqual((fog_res["phase"], fog_res["unexpectedCalls"]), (2, 0))
            self.assertNotEqual(day["_framebuffer_hash"], fog_res["_framebuffer_hash"])

            # 3. Negative control: default FE8_PROJECT=default empty custom chapter-asset table
            default_res = _run_case(
                "default_control",
                [],
                [ROOT / "src/data/expansion_custom_tileset_data.c"],
                check_pixels=False,
                fog=False,
            )
            self.assertEqual((default_res["phase"], default_res["unexpectedCalls"]), (2, 0))
            self.assertEqual(default_res["customSlot236NonNull"], 0)
            self.assertEqual(default_res["customSlot240Null"], 1)


if __name__ == "__main__":
    unittest.main()
