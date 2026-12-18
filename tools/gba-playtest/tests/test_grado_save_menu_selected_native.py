"""Exercise loading and refusal through the real selected Grado save menu on ARM."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/gba-playtest"))
sys.path.insert(0, str(ROOT / "tools/gba-playtest/tests"))

import gba_playtest
import sram_fixture
import save_format_tool
from host_mode import live_artifact_testcase
from probe_bindings import resolve_elf_symbol, resolve_elf_symbol_address


@live_artifact_testcase("selected Grado save menu")
class GradoSelectedSaveMenuTests(unittest.TestCase):
    def test_conflicting_normal_save_refusal_preserves_menu_entry_sram(self):
        from scripts.localization.game_catalog.tests.runtime.initial_cache_native import _selected_tools

        tools = _selected_tools(os.environ)
        debugger = shutil.which("arm-none-eabi-gdb") or shutil.which("gdb-multiarch")
        self.assertIsNotNone(debugger, "an ARM-capable GDB is required")
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado-save-menu-", dir=ROOT / "build") as directory:
            work = Path(directory)
            build_root = work.relative_to(ROOT) / "rom"
            config = work / "empty-config.mk"
            config.write_text("", encoding="ascii")
            environment = dict(os.environ)
            toolchain_overrides = {
                "MODERN_CC", "MODERN_LD", "MODERN_NM", "MODERN_OBJCOPY",
                "MODERN_OBJDUMP", "MODERN_READELF", "MODERN_SIZE",
                "MODERN_TOOLCHAIN_ROOT", "MODERN_BINUTILS_DIR",
                "MODERN_NEWLIB_INCLUDE", "MODERN_NEWLIB_LIB",
            }
            for name in tuple(environment):
                if (
                    name.startswith(("FE8_", "EXPANSION_"))
                    or name.startswith("MODERN_") and name not in toolchain_overrides
                    or name in {
                        "MAKE", "MAKEFILES", "MAKEFLAGS", "GNUMAKEFLAGS", "MFLAGS",
                        "MAKEOVERRIDES", "MAKELEVEL", "ASSET_MANIFEST",
                    }
                ):
                    del environment[name]
            command = [
                "make", "--no-print-directory", "-f", "Makefile", f"-j{max(1, os.cpu_count() or 1)}",
                f"AUTOTOOLS_CONFIG_MK={config}", "FE8_PROJECT=restoration-of-grado",
                "FE8_PROJECT_PROFILE=reference", "MODERN_CONFIG=debug",
                "MODERN_ABI=aapcs", "MODERN_ROM_SIZE=16M", f"MODERN_BUILD_ROOT={build_root}",
                f"PYTHON={sys.executable}", "expansion-modern-rom",
            ]
            build_log = work / "build.log"
            with build_log.open("w", encoding="utf-8") as output:
                build = subprocess.run(
                    command, cwd=ROOT, env=environment, stdout=output,
                    stderr=subprocess.STDOUT, timeout=1800,
                )
            if build.returncode:
                self.fail(build_log.read_text(encoding="utf-8", errors="replace")[-20000:])
            artifact = work / "rom/projects/restoration-of-grado/reference/debug/aapcs"
            rom, elf = artifact / "fireemblem8.gba", artifact / "fireemblem8.elf"
            image = work / "elf.bin"
            subprocess.run(
                [tools["MODERN_OBJCOPY"], "-O", "binary", elf, image],
                cwd=ROOT, check=True, timeout=90,
            )
            elf_bytes, rom_bytes = image.read_bytes(), rom.read_bytes()
            self.assertTrue(elf_bytes)
            self.assertEqual(len(rom_bytes), 0x01000000)
            self.assertEqual(rom_bytes[:len(elf_bytes)], elf_bytes)
            self.assertTrue(all(value == 0xFF for value in rom_bytes[len(elf_bytes):]))

            layout = subprocess.run([
                debugger, "-q", "-batch", elf,
                "-ex", "p/x &((struct GameSaveBlock *)0)->permanentFlags",
                "-ex", "p/x &((struct GameSaveBlock *)0)->playSt",
                "-ex", "p/x &((struct PlaySt *)0)->chapterIndex",
                "-ex", "p/x &((struct SaveMenu8A20068Proc *)0)->msgId",
                "-ex", "p/x &((struct Proc *)0)->proc_script",
                "-ex", "p sizeof(struct Proc)",
                "-ex", "ptype /o struct PlaySt",
            ], cwd=ROOT, check=True, capture_output=True, text=True, timeout=90)
            values = re.findall(r"^\$\d+ = (0x[0-9a-f]+|[0-9]+)$", layout.stdout, re.MULTILINE)
            self.assertEqual(len(values), 6, layout.stdout + layout.stderr)
            flags_offset, playst_offset, chapter_offset, message_offset, script_offset, proc_size = (
                int(value, 0) for value in values
            )
            bitfield = re.search(
                r"/\*\s*(\d+):\s*(\d+)\s*\|\s*(\d+)\s*\*/"
                r"\s*u8\s+save_menu_type\s*:\s*(\d+)\s*;",
                layout.stdout,
            )
            self.assertIsNotNone(bitfield, layout.stdout + layout.stderr)
            menu_offset, menu_shift, menu_bytes, menu_width = map(int, bitfield.groups())
            self.assertEqual(menu_bytes, 1)
            self.assertEqual(menu_width, 3)
            self.assertLessEqual(menu_shift + menu_width, 8)
            pool, pool_size = resolve_elf_symbol(elf, "sProcArray", tools["MODERN_NM"])
            popup, _ = resolve_elf_symbol(elf, "gProcScr_Savemenu_0", tools["MODERN_NM"])
            flags_live = resolve_elf_symbol_address(elf, "gPermanentFlagBits", tools["MODERN_NM"])
            chapter_live = (
                resolve_elf_symbol_address(elf, "gPlaySt", tools["MODERN_NM"]) + chapter_offset
            )
            save_menu = resolve_elf_symbol_address(elf, "ProcScr_SaveMenu", tools["MODERN_NM"])
            battle_map = resolve_elf_symbol_address(elf, "gProc_BMapMain", tools["MODERN_NM"])
            self.assertGreater(proc_size, message_offset + 3)
            self.assertEqual(pool_size % proc_size, 0)
            count = pool_size // proc_size
            self.assertGreater(count, 0)

            base = bytearray(sram_fixture.build_debug_save_fixture_source_image(ROOT))
            offset = save_format_tool.META_OFFSET
            metadata = save_format_tool.ExpansionSaveMeta.unpack(
                base[offset:offset + save_format_tool.META_SIZE]
            )
            metadata.compat_epoch = 256
            metadata.checksum = metadata.computed_checksum()
            base[offset:offset + save_format_tool.META_SIZE] = metadata.pack()
            self.assertEqual(save_format_tool.classify_image(bytes(base), 256), sram_fixture.STATE_CURRENT)
            suspend = (sram_fixture.DEBUG_SAVE_BLOCK_INFO_OFFSET
                       + 4 * sram_fixture.DEBUG_SAVE_BLOCK_INFO_SIZE)
            base[suspend:suspend + sram_fixture.DEBUG_SAVE_BLOCK_INFO_SIZE] = bytes(
                sram_fixture.DEBUG_SAVE_BLOCK_INFO_SIZE
            )

            scenario = json.loads(
                (ROOT / "tools/gba-playtest/scenarios/savecompat-current.json").read_text()
            )
            scenario["name"] = "grado-selected-normal-save-menu"
            scenario["frames"].extend(
                {"start": frame, "end": frame + 5, "keys": ["A"]}
                for frame in (950, 1100, 1250)
            )
            scenario["checkpoints"] = [
                {
                    "name": f"frame-{frame}", "frame": frame, "framebuffer": False,
                    "probes": [
                        {"address": f"0x{flags_live + 4:08x}", "size": 1},
                        {"address": f"0x{flags_live + 10:08x}", "size": 1},
                        {"address": f"0x{chapter_live:08x}", "size": 1},
                        *(
                            {"address": f"0x{pool + index * proc_size + field:08x}", "size": 4}
                            for index in range(count) for field in (script_offset, message_offset)
                        ),
                    ],
                }
                for frame in (900, 1025, 1175, 1325)
            ]
            baseline = dict(scenario)
            baseline["frames"] = scenario["frames"][:8]
            baseline["checkpoints"] = scenario["checkpoints"][:1]
            baseline = gba_playtest.parse_scenario_data(baseline)
            scenario = gba_playtest.parse_scenario_data(scenario)

            for case, flags in (("valid", (139, 181)), ("conflict", (139, 140, 181))):
                with self.subTest(case=case):
                    save = bytearray(base)
                    flags_start = sram_fixture.DEBUG_SAVE_GAME0_OFFSET + flags_offset
                    for flag in flags:
                        bit = flag - 101
                        save[flags_start + bit // 8] |= 1 << (bit % 8)
                    playst_start = sram_fixture.DEBUG_SAVE_GAME0_OFFSET + playst_offset
                    save[playst_start + chapter_offset] = 2
                    menu_byte = playst_start + menu_offset
                    menu_mask = ((1 << menu_width) - 1) << menu_shift
                    save[menu_byte] = (save[menu_byte] & ~menu_mask) | (2 << menu_shift)
                    sram_fixture._write_debug_save_block_info(
                        save, 0, kind=0, offset=sram_fixture.DEBUG_SAVE_GAME0_OFFSET,
                        size=sram_fixture.DEBUG_SAVE_GAME_SIZE,
                    )
                    source = work / f"{case}.sav"
                    entry = work / f"{case}-entry.sav"
                    after = work / f"{case}-after.sav"
                    source.write_bytes(save)
                    gba_playtest.capture(rom, baseline, sram_image=source, sram_output=entry)
                    result = gba_playtest.capture(rom, scenario, sram_image=source, sram_output=after)
                    observed = []
                    states = []
                    for checkpoint in result["checkpoints"]:
                        probes = {
                            int(probe["address"], 16): int(probe["value"], 16)
                            for probe in checkpoint["probes"]
                        }
                        observed.append([
                            probes[pool + index * proc_size + message_offset]
                            for index in range(count)
                            if probes[pool + index * proc_size + script_offset] == popup
                        ])
                        scripts = [
                            probes[pool + index * proc_size + script_offset]
                            for index in range(count)
                        ]
                        states.append((
                            probes[flags_live + 4] & 0xC0,
                            probes[flags_live + 10] & 0x01,
                            probes[chapter_live],
                            scripts.count(save_menu),
                            scripts.count(battle_map),
                        ))
                    expected = [[], [], [0x0D52], []] if case == "conflict" else [[], [], [], []]
                    self.assertEqual(observed, expected)
                    if case == "conflict":
                        self.assertEqual(len(entry.read_bytes()), 0x8000)
                        self.assertEqual(entry.read_bytes(), after.read_bytes())
                    else:
                        for state in states[:2]:
                            self.assertEqual(state[:2], (0, 0))
                            self.assertGreater(state[3], 0)
                            self.assertEqual(state[4], 0)
                        for state in states[2:]:
                            self.assertEqual(state[:4], (0x40, 1, 2, 0))
                            self.assertGreater(state[4], 0)


if __name__ == "__main__":
    unittest.main()
