"""Live ARM7TDMI + libmGBA runtime verification for custom terrains (issue #708, TC-MAPS-CUSTOM-TERRAIN-001)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/gba-playtest"))
sys.path.insert(0, str(ROOT / "tools/gba-playtest/tests"))

from host_mode import live_artifact_testcase  # noqa: E402
from probe_bindings import resolve_elf_symbol, resolve_elf_symbol_address  # noqa: E402


PROBE_STRUCT_FMT = "<14I6i8I"
PROBE_FIELDS = (
    "phase",
    "unexpectedCalls",
    "width",
    "height",
    "terrainBookshelf",
    "terrainDesk",
    "terrainFloor",
    "terrainPillar",
    "movCommonBookshelf",
    "movCommonDesk",
    "movHorseBookshelf",
    "movHorseDesk",
    "movFlyBookshelf",
    "movFlyDesk",
    "avoCommonDesk",
    "defCommonDesk",
    "resCommonDesk",
    "avoFlyDesk",
    "defFlyDesk",
    "resFlyDesk",
    "nameMsgBookshelf",
    "nameMsgDesk",
    "banimFallbackBookshelf",
    "banimFallbackDesk",
    "healAmountCustom2",
    "healsStatusCustom2",
    "healRecoveredHp",
    "iwramGuardIntact",
)


def _run(cmd, *, cwd=ROOT, timeout=120):
    cp = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False)
    if cp.returncode != 0:
        raise RuntimeError(
            f"command failed ({cp.returncode}): {' '.join(str(c) for c in cmd)}\n"
            f"STDOUT:\n{cp.stdout}\nSTDERR:\n{cp.stderr}"
        )
    return cp


@live_artifact_testcase("Custom terrain ARM7TDMI/libmGBA runtime verification")
class CustomTerrainNativeTests(unittest.TestCase):
    def _build_and_run_case(
        self,
        work: Path,
        tools: dict[str, str],
        driver_flags: list[str],
        library_flags: list[str],
        c_flags: list[str],
        *,
        case_name: str,
        data_src: Path,
    ) -> dict[str, int]:
        case_dir = work / case_name
        case_dir.mkdir(parents=True, exist_ok=True)

        data_obj = case_dir / "custom_terrain_data.o"
        _run([tools["MODERN_CC"], *c_flags, "-c", data_src, "-o", data_obj])

        elf = case_dir / "module.elf"
        rom = case_dir / "module.gba"
        shared_objs = sorted((work / "shared_objs").glob("*.o"))
        _run([
            tools["MODERN_CC"], *driver_flags, *library_flags,
            "-mcpu=arm7tdmi", "-mthumb", "-mthumb-interwork", "-mabi=aapcs",
            "-nostartfiles", "-Wl,--gc-sections", "-Wl,--no-undefined",
            "-Wl,-T," + str(work / "module.ld"),
            *shared_objs, data_obj,
            "-lc", "-lnosys", "-lgcc", "-o", elf,
        ], cwd=work)

        empty_data = (
            resolve_elf_symbol_address(elf, "__data_start", tools["MODERN_NM"])
            == resolve_elf_symbol_address(elf, "__data_end", tools["MODERN_NM"])
        )
        _run([
            tools["MODERN_OBJCOPY"], "-O", "binary", "--gap-fill=0xff",
            *(["--remove-section=.data"] if empty_data else []), elf, rom,
        ], cwd=case_dir)

        _, size = resolve_elf_symbol(elf, "gCustomTerrainProbe", tools["MODERN_NM"])
        self.assertEqual(size, struct.calcsize(PROBE_STRUCT_FMT))

        scenario = case_dir / "scenario.json"
        scenario.write_text(json.dumps({
            "schema_version": 1,
            "name": "custom-terrain-" + case_name,
            "frames": [],
            "checkpoints": [{
                "name": "custom-terrain-probe",
                "frame": 30,
                "framebuffer": False,
                "probes": [
                    {"address": f"gCustomTerrainProbe+0x{offset:x}", "size": 4}
                    for offset in range(0, size, 4)
                ],
                "pixel_probes": [],
            }],
        }), encoding="ascii")

        capture = case_dir / "capture.json"
        _run([
            sys.executable, "-B", ROOT / "tools/gba-playtest/gba_playtest.py", "capture",
            "--rom", rom, "--elf", elf, "--nm", tools["MODERN_NM"],
            "--scenario", scenario, "--output", capture,
        ])
        probes = json.loads(capture.read_text(encoding="utf-8"))["checkpoints"][0]["probes"]
        by_addr = {p["address"]: int(p["value"], 16) for p in probes}
        raw = b"".join(by_addr[f"gCustomTerrainProbe+0x{offset:x}"].to_bytes(4, "little") for offset in range(0, size, 4))
        return dict(zip(PROBE_FIELDS, struct.unpack(PROBE_STRUCT_FMT, raw)))

    def test_live_arm7tdmi_custom_terrain_movement_combat_and_default_control(self) -> None:
        from scripts.localization.game_catalog.tests.runtime.initial_cache_native import _selected_tools

        tools = _selected_tools(os.environ)
        paths = {
            name: str((ROOT / os.environ[name]).absolute())
            for name in ("MODERN_BINUTILS_DIR", "MODERN_NEWLIB_INCLUDE", "MODERN_NEWLIB_LIB")
            if os.environ.get(name)
        }
        driver_flags = (
            ["-B" + paths["MODERN_BINUTILS_DIR"] + "/"]
            if "MODERN_BINUTILS_DIR" in paths else []
        )
        newlib = paths.get(
            "MODERN_NEWLIB_INCLUDE",
            "/usr/include/newlib" if Path("/usr/include/newlib/stdlib.h").is_file() else "",
        )
        library_flags = ["-L" + paths["MODERN_NEWLIB_LIB"]] if "MODERN_NEWLIB_LIB" in paths else []

        gbagfx = os.environ.get("GBAGFX", str(ROOT / "tools/gbagfx/gbagfx"))
        if not Path(gbagfx).is_file():
            _run(["make", "-C", str(ROOT / "tools/gbagfx")])

        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="custom-terrain-native-", dir=ROOT / "build") as td:
            work = Path(td)
            inc_dir = work / "inc"
            (inc_dir / "constants").mkdir(parents=True)
            (work / "src/data").mkdir(parents=True)
            (work / "src/data/chapter_settings.h").write_text('#include "chapterdata.h"\n', encoding="ascii")

            # Generate Grado msg.h for GRADO_MSG_UI_NAME_TERRAIN_* constants
            msg_h = inc_dir / "constants/msg.h"
            msg_c = work / "msg_data.c"
            _run([
                sys.executable, "-B", ROOT / "scripts/texttools/textprocess.py",
                ROOT / "examples/restoration-of-grado/text/release_texts.txt",
                ROOT / "examples/restoration-of-grado/text/textdefs.txt",
                msg_c, msg_h, "utf8",
            ])
            msg_h_txt = msg_h.read_text(encoding="utf-8")
            m_book = re.search(r"#define\s+GRADO_MSG_UI_NAME_TERRAIN_BOOKSHELF\s+(0x[0-9A-Fa-f]+|\d+)", msg_h_txt)
            m_desk = re.search(r"#define\s+GRADO_MSG_UI_NAME_TERRAIN_STUDY_DESK\s+(0x[0-9A-Fa-f]+|\d+)", msg_h_txt)
            self.assertIsNotNone(m_book)
            self.assertIsNotNone(m_desk)
            expected_book_msg = int(m_book.group(1), 0)
            expected_desk_msg = int(m_desk.group(1), 0)

            # Generate real data_movecost.c & data_terrainstats.c
            gen_dir = work / "gen"
            gen_dir.mkdir()
            for tbl in ("movecost", "terrainstats"):
                _run([
                    sys.executable, "-m", "scripts.generated_data", "generate",
                    "--table", tbl, "--out-dir", gen_dir,
                ])

            # Build LZ77-compressed CH05 map and Grado TileConfiguration10 from committed sources
            ch05_bin = work / "CH05.bin"
            ch05_lz = work / "CH05.bin.lz"
            _run([
                sys.executable, "-B", ROOT / "scripts/mar_to_map.py",
                ROOT / "graphics/map/layout/grado/CH05.mar", ch05_bin,
            ])
            _run([gbagfx, ch05_bin, ch05_lz])

            tc10_o = work / "tc10.o"
            tc10_bin = work / "tc10.bin"
            tc10_lz = work / "tc10.bin.lz"
            _run([
                tools["MODERN_CC"], *driver_flags, "-mcpu=arm7tdmi",
                "-I" + str(ROOT), "-c", ROOT / "graphics/map/grado/TileConfiguration10.S", "-o", tc10_o,
            ])
            _run([tools["MODERN_OBJCOPY"], "-O", "binary", tc10_o, tc10_bin])
            self.assertEqual(len(tc10_bin.read_bytes()), 9216)
            _run([gbagfx, tc10_bin, tc10_lz])

            assets_s = work / "assets.S"
            assets_s.write_text(
                f'.section .rodata.CustomTerrainMapCH05, "a", %progbits\n.balign 4\n'
                f'.global CustomTerrainMapCH05\nCustomTerrainMapCH05:\n.incbin {json.dumps(str(ch05_lz))}\n'
                f'.section .rodata.CustomTerrainTileConfig10, "a", %progbits\n.balign 4\n'
                f'.global CustomTerrainTileConfig10\nCustomTerrainTileConfig10:\n.incbin {json.dumps(str(tc10_lz))}\n',
                encoding="ascii",
            )

            c_flags = [
                *driver_flags, "-mcpu=arm7tdmi", "-mthumb", "-mthumb-interwork",
                "-mabi=aapcs", "-std=gnu89", "-ffreestanding", "-fno-builtin",
                "-fno-common", "-fno-pic", "-fno-pie", "-fno-unwind-tables",
                "-fno-asynchronous-unwind-tables", "-ffunction-sections", "-fdata-sections",
                "-O1", "-g3", "-DMODERN=1", "-DNONMATCHING=1",
                "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=1u",
                "-DFE8_EXPANSION_DEFAULT_LOCALE_ID=0",
                "-I" + str(inc_dir), "-I" + str(work), "-I" + str(ROOT / "include"), "-I" + str(ROOT),
                *(["-isystem", newlib] if newlib else []),
                "-Werror=implicit-function-declaration", "-Werror=incompatible-pointer-types",
            ]

            shared_dir = work / "shared_objs"
            shared_dir.mkdir()
            c_sources = [
                *(ROOT / "src" / name for name in (
                    "bmmap.c", "bmlib.c", "chapterdata.c", "bm.c", "bmio.c", "hardware.c",
                    "proc.c", "bmidoten.c", "ramfunc.c", "data_terrains.c", "expansion_custom_terrain.c",
                )),
                gen_dir / "data_movecost.c",
                gen_dir / "data_terrainstats.c",
                ROOT / "tools/gba-playtest/tests/c/custom_terrain_native.c",
                msg_c,
            ]
            for idx, src in enumerate(c_sources):
                _run([tools["MODERN_CC"], *c_flags, "-c", src, "-o", shared_dir / f"c{idx:02d}_{src.stem}.o"])

            (work / "sound").mkdir(exist_ok=True)
            _run([
                tools["MODERN_CC"], *driver_flags, "-mcpu=arm7tdmi", "-mthumb-interwork",
                "-I" + str(ROOT), "-c", ROOT / "sound/music_player_table.s",
                "-o", work / "sound/music_player_table.o",
            ])

            boot_s = ROOT / "scripts/localization/game_catalog/tests/runtime/module_native_boot.S"
            asm_sources = [
                (ROOT / "src/rom_header.s", "00_header.o"),
                (boot_s, "01_boot.o"),
                (ROOT / "src/libagbsyscall.s", "02_syscalls.o"),
                (ROOT / "asm/arm.s", "03_arm.o"),
                (ROOT / "asm/arm_call.s", "04_arm_call.o"),
                (assets_s, "06_assets.o"),
            ]
            for src, name in asm_sources:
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
 ROM(rx): ORIGIN = 0x08000000, LENGTH = 2M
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

            # 1. Positive control: Restoration of Grado custom terrain provider on real ARM7TDMI hardware
            grado_res = self._build_and_run_case(
                work, tools, driver_flags, library_flags, c_flags,
                case_name="grado",
                data_src=ROOT / "examples/restoration-of-grado/providers/expansion_custom_terrain_data.c",
            )
            self.assertEqual(grado_res["phase"], 2, f"Grado ARM probe did not finish: {grado_res}")
            self.assertEqual(grado_res["unexpectedCalls"], 0)
            self.assertEqual((grado_res["width"], grado_res["height"]), (17, 12))
            self.assertEqual(grado_res["terrainBookshelf"], 0x41)
            self.assertEqual(grado_res["terrainDesk"], 0x42)
            self.assertEqual(grado_res["terrainFloor"], 0x17)
            self.assertEqual(grado_res["terrainPillar"], 0x1D)
            # Real asm/arm.s MapFloodCoreStep distances from (2,4):
            self.assertEqual(grado_res["movCommonBookshelf"], 0xFF)
            self.assertEqual(grado_res["movCommonDesk"], 1)
            self.assertEqual(grado_res["movHorseBookshelf"], 0xFF)
            self.assertEqual(grado_res["movHorseDesk"], 2)
            self.assertEqual(grado_res["movFlyBookshelf"], 0xFF)
            self.assertEqual(grado_res["movFlyDesk"], 1)
            # Combat bonuses: Common (+10 Avo / +1 Def / +2 Res) vs Fly (0/0/0)
            self.assertEqual((grado_res["avoCommonDesk"], grado_res["defCommonDesk"], grado_res["resCommonDesk"]), (10, 1, 2))
            self.assertEqual((grado_res["avoFlyDesk"], grado_res["defFlyDesk"], grado_res["resFlyDesk"]), (0, 0, 0))
            self.assertEqual(grado_res["nameMsgBookshelf"], expected_book_msg)
            self.assertEqual(grado_res["nameMsgDesk"], expected_desk_msg)
            self.assertEqual(grado_res["banimFallbackBookshelf"], 0x1A)
            self.assertEqual(grado_res["banimFallbackDesk"], 0x17)
            self.assertEqual((grado_res["healAmountCustom2"], grado_res["healsStatusCustom2"], grado_res["healRecoveredHp"]), (0, 0, 25))
            self.assertEqual(grado_res["iwramGuardIntact"], 1)

            # 2. Active nonzero custom-terrain healing fixture through real linked src/bmmap.c on ARM7TDMI
            heal_data = work / "healing_custom_terrain_data.c"
            heal_data.write_text(
                '#include "global.h"\n'
                '#include "expansion_custom_terrain.h"\n'
                'const struct ExpansionCustomTerrainDef '
                'gExpansionCustomTerrainTable[EXPANSION_TERRAIN_CUSTOM_SLOTS] = {\n'
                '    [2] = {\n'
                '        .active = 1,\n'
                '        .banimFallbackTerrain = TERRAIN_FORT,\n'
                '        .nameMsgId = 0x01CE,\n'
                '        .healAmount = 15,\n'
                '        .healsStatus = 1,\n'
                '        .defaultMoveCost = 1,\n'
                '    },\n'
                '};\n',
                encoding="ascii",
            )
            heal_res = self._build_and_run_case(
                work, tools, driver_flags, library_flags, c_flags,
                case_name="healing",
                data_src=heal_data,
            )
            self.assertEqual(heal_res["phase"], 2, f"Healing ARM probe did not finish: {heal_res}")
            self.assertEqual(heal_res["unexpectedCalls"], 0)
            self.assertEqual(heal_res["healAmountCustom2"], 15)
            self.assertEqual(heal_res["healsStatusCustom2"], 1)
            self.assertEqual(heal_res["healRecoveredHp"], 31)
            self.assertEqual(heal_res["iwramGuardIntact"], 1)

            # 3. Negative control: FE8_PROJECT=default empty custom terrain table on real ARM7TDMI hardware
            default_res = self._build_and_run_case(
                work, tools, driver_flags, library_flags, c_flags,
                case_name="default",
                data_src=ROOT / "src/data/expansion_custom_terrain_data.c",
            )
            self.assertEqual(default_res["phase"], 2, f"Default ARM probe did not finish: {default_res}")
            self.assertEqual(default_res["unexpectedCalls"], 0)
            self.assertEqual(default_res["movCommonBookshelf"], 0xFF)
            self.assertEqual(default_res["movCommonDesk"], 0xFF)
            self.assertEqual(default_res["movHorseDesk"], 0xFF)
            self.assertEqual(default_res["movFlyDesk"], 0xFF)
            self.assertEqual((default_res["avoCommonDesk"], default_res["defCommonDesk"], default_res["resCommonDesk"]), (0, 0, 0))
            self.assertEqual(default_res["nameMsgBookshelf"], 0x01C4)
            self.assertEqual(default_res["nameMsgDesk"], 0x01C4)
            self.assertEqual(default_res["banimFallbackBookshelf"], 0x00)
            self.assertEqual(default_res["banimFallbackDesk"], 0x00)
            self.assertEqual((default_res["healAmountCustom2"], default_res["healsStatusCustom2"], default_res["healRecoveredHp"]), (0, 0, 25))
            self.assertEqual(default_res["iwramGuardIntact"], 1)


if __name__ == "__main__":
    unittest.main()
