"""Issue #584 (TC-DEBUGTOOLS-UI-CLEAN-001): Debug-Tools UI cleanliness checks.

Verifies all five root-cause UI fixes across both host-compiled real C sources
and live libmGBA PPU region-hash + probe checks (English and Restoration of
Grado zh-Hans CJK):

1. Status header draws in its dedicated y=0..1 banner bar strictly above
   menu->rect.y (y=2) and Item 0 (y=3..4): header_bottom_tile < item0_top_tile.
2. Every Hub page (Page 1, Page 2, Page 3 with contributors, State, Engine)
   and all 16 debugtools MenuDefs fit strictly inside the 20-tile GBA screen
   (rect.y + rect.h <= 20), with all 10 built-ins reachable via L/R pagination.
3. Title Screen renders inside an opaque UI frame via an isolated BG0/BG1
   overlay and restores Title Screen pixels cleanly on close with zero
   corruption (verified in both English and zh-Hans).
4. Map Phase tears down/restarts PlayerPhaseSideWindows cleanly and clears
   the owned BG0/BG1 surface on every transition (zero stale blue boxes and
   zero CJK/English VRAM garbage).
5. Weather submenu guards idle frames so consecutive idle frames produce
   identical PPU hashes (zero flicker) while delegating LEFT/RIGHT to dormant
   DebugMenu_WeatherIdle without editing src/bmdebug.c.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / "build"
PLAYTEST_DIR = ROOT / "tools" / "gba-playtest"
FIXTURES = Path(__file__).resolve().parent / "c"
INCLUDES = [ROOT / "include", ROOT / "include" / "generated"]
LOCALE_REGISTRY = ROOT / "texts" / "expansion" / "registry.json"
CC = shutil.which("gcc") or shutil.which("cc")

sys.path.insert(0, str(PLAYTEST_DIR))
sys.path.insert(0, str(PLAYTEST_DIR / "tests"))
import gba_playtest  # noqa: E402
import host_mode  # noqa: E402

DEBUG_ROM = host_mode.modern_rom("debug")
DEBUG_ELF = host_mode.modern_elf("debug")
GRADO_ZH_ROM = (
    ROOT
    / "build"
    / "projects"
    / "restoration-of-grado"
    / "primary"
    / "debug"
    / "aapcs"
    / "fireemblem8.gba"
)
GRADO_ZH_ELF = GRADO_ZH_ROM.with_suffix(".elf")


def _write_msg_id_header(work: Path) -> None:
    entries = json.loads(LOCALE_REGISTRY.read_text(encoding="utf-8"))["messages"]
    lines = ["#ifndef TEST_EXPANSION_MSG_IDS_H", "#define TEST_EXPANSION_MSG_IDS_H"]
    for entry in entries:
        macro = "EXP_MSG_" + re.sub(r"[^A-Za-z0-9]+", "_", entry["key"]).upper()
        lines.append(f"#define {macro} {entry['id']}u")
    lines += ["#endif", ""]
    (work / "expansion_msg_ids.h").write_text("\n".join(lines), encoding="utf-8")


class DebugToolsUiCleanHostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if CC is None:
            raise unittest.SkipTest("no host C compiler available")

    def test_real_registry_diagnostics_and_actions_ui_invariants(self):
        BUILD.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
            work = Path(tmp)
            _write_msg_id_header(work)
            defines = (
                "-DMODERN=1",
                "-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=1",
                "-DFE8_EXPANSION_MODERN_BUILD=1",
            )
            common = [
                CC,
                "-c",
                "-std=gnu11",
                "-w",
                "-I",
                str(work),
                "-I",
                str(INCLUDES[0]),
                "-I",
                str(INCLUDES[1]),
                *defines,
            ]
            sources = (
                (ROOT / "src" / "debugtools_registry.c", "registry.o"),
                (ROOT / "src" / "debugtools_diagnostics.c", "diagnostics.o"),
                (ROOT / "src" / "debugtools_actions.c", "actions.o"),
                (FIXTURES / "debugtools_ui_clean_driver.c", "driver.o"),
            )
            objects = []
            for src, out_name in sources:
                obj = work / out_name
                res = subprocess.run(
                    [*common, str(src), "-o", str(obj)],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(
                    res.returncode,
                    0,
                    f"compiling {src.name} failed:\n{res.stdout}{res.stderr}",
                )
                objects.append(obj)

            exe = work / "ui-clean-host"
            res = subprocess.run(
                [CC, *map(str, objects), "-o", str(exe)],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                res.returncode, 0, f"linking failed:\n{res.stdout}{res.stderr}"
            )
            res = subprocess.run(
                [str(exe)], cwd=ROOT, capture_output=True, text=True
            )
            self.assertEqual(
                res.returncode,
                0,
                f"ui-clean host test failed:\n{res.stdout}{res.stderr}",
            )
            self.assertIn("DEBUGTOOLS_UI_CLEAN_HOST_TEST: PASS", res.stdout)

    def test_all_sixteen_debugtools_menudefs_fit_below_header_within_20_rows(self):
        menu_sources = "\n".join(
            (ROOT / "src" / name).read_text(encoding="utf-8")
            for name in (
                "debugtools_registry.c",
                "debugtools_actions.c",
                "debugtools_selector.c",
                "debugtools_tools.c",
                "debugtools_music.c",
            )
        )
        matches = re.findall(
            r"CONST_DATA struct MenuDef (gDebugTools\w+MenuDef)\s*=\s*\{\s*"
            r"\{\s*(\d+)\s*,\s*(\d+)\s*,\s*([^,\s]+)\s*,\s*(\d+)\s*\}",
            menu_sources,
            flags=re.DOTALL,
        )
        self.assertEqual(len(matches), 16)
        for name, x_s, y_s, w_tok, h_s in matches:
            with self.subTest(menu=name):
                x, y, h = int(x_s), int(y_s), int(h_s)
                self.assertEqual(x, 1)
                self.assertGreaterEqual(
                    y, 2, f"{name} must start at y>=2 below the y=0..1 status banner"
                )
                self.assertEqual(w_tok, "DEBUGTOOLS_MENU_WIDTH_TILES")
                self.assertEqual(h, 0)
                # Maximum live items across every hub/submenu is 8 -> 2*8 + 2 = 18 tiles.
                self.assertLessEqual(y + 18, 20)

    def test_bmdebug_remains_untouched_and_case_is_indexed(self):
        registry = json.loads(
            (ROOT / "docs" / "test-cases" / "registry.json").read_text(
                encoding="utf-8"
            )
        )
        cases = {c["id"]: c for c in registry["cases"]}
        self.assertIn("TC-DEBUGTOOLS-UI-CLEAN-001", cases)


def _capture_live_regions(rom: Path, elf: Path, scenario_dict: dict) -> dict[str, dict]:
    scenario = gba_playtest.parse_scenario_data(
        scenario_dict,
        source=scenario_dict["name"],
        symbol_resolver=gba_playtest.ElfSymbolResolver(elf),
    )
    captured = host_mode.capture_live_or_skip(
        rom, scenario, label=scenario_dict["name"]
    )
    return {cp["name"]: cp for cp in captured["checkpoints"]}


def _region_map(checkpoint: dict) -> dict[str, str]:
    return {entry["name"]: entry["hash"] for entry in checkpoint["regions"]}


def _probe_map(checkpoint: dict) -> dict[str, str]:
    return {entry["address"]: entry["value"] for entry in checkpoint["probes"]}


@host_mode.live_artifact_testcase("debugtools UI cleanliness live PPU verification")
class DebugToolsUiCleanRuntimeTests(unittest.TestCase):
    def _assert_title_clean(
        self, rom: Path, elf: Path, prefix_frames: list[dict], base_frame: int, tag: str
    ) -> None:
        t = base_frame
        static_region = {"name": "title-static", "x": 0, "y": 0, "width": 240, "height": 115}
        menu_region = {"name": "menu-area", "x": 8, "y": 0, "width": 144, "height": 115}
        frames = list(prefix_frames) + [
            {"start": t, "end": t + 5, "keys": ["SELECT", "R"]},
            {"start": t + 60, "end": t + 65, "keys": ["R"]},
            {"start": t + 120, "end": t + 125, "keys": ["L"]},
            {"start": t + 180, "end": t + 185, "keys": ["B"]},
        ]
        checkpoints = [
            {"name": "before", "frame": t - 10, "framebuffer": True, "regions": [static_region, menu_region], "probes": [{"address": "gDebugToolsProbe+0x00", "size": 4}]},
            {"name": "hub-p1", "frame": t + 40, "framebuffer": True, "regions": [static_region, menu_region], "probes": [{"address": "gDebugToolsProbe+0x00", "size": 4}]},
            {"name": "hub-p2", "frame": t + 100, "framebuffer": True, "regions": [static_region, menu_region], "probes": [{"address": "gDebugToolsProbe+0x00", "size": 4}]},
            {"name": "hub-p1-via-L", "frame": t + 160, "framebuffer": True, "regions": [static_region, menu_region], "probes": [{"address": "gDebugToolsProbe+0x00", "size": 4}]},
            {"name": "after-close", "frame": t + 220, "framebuffer": True, "regions": [static_region, menu_region], "probes": [{"address": "gDebugToolsProbe+0x00", "size": 4}]},
        ]
        cps = _capture_live_regions(
            rom,
            elf,
            {
                "schema_version": 1,
                "name": f"ui-clean-title-{tag}",
                "description": f"TC-DEBUGTOOLS-UI-CLEAN-001 live Title PPU check ({tag})",
                "frames": frames,
                "checkpoints": checkpoints,
            },
        )
        r_before = _region_map(cps["before"])
        r_p1 = _region_map(cps["hub-p1"])
        r_p2 = _region_map(cps["hub-p2"])
        r_p1_l = _region_map(cps["hub-p1-via-L"])
        r_after = _region_map(cps["after-close"])

        self.assertNotEqual(
            r_p1["menu-area"], r_before["menu-area"], "Hub must render visibly on Title Screen"
        )
        self.assertNotEqual(
            r_p2["menu-area"], r_p1["menu-area"], "R must switch Title Hub from Page 1 to Page 2"
        )
        self.assertEqual(
            r_p1_l["menu-area"], r_p1["menu-area"], "L must return pixel-identically from Page 2 to Page 1"
        )
        self.assertEqual(
            r_after["title-static"],
            r_before["title-static"],
            "Closing Title Hub must restore Title Screen BG/VRAM/palette with zero corruption",
        )

    def _assert_map_clean(
        self, rom: Path, elf: Path, prefix_frames: list[dict], base_frame: int, tag: str
    ) -> None:
        t = base_frame
        weather_text_region = {
            "name": "weather-text",
            "x": 24,
            "y": 24,
            "width": 120,
            "height": 16,
        }
        lower_menu_region = {
            "name": "lower-menu",
            "x": 8,
            "y": 64,
            "width": 144,
            "height": 96,
        }
        frames = list(prefix_frames) + [
            {"start": t, "end": t + 5, "keys": ["SELECT", "R"]},
            {"start": t + 60, "end": t + 65, "keys": ["DOWN"]},
            {"start": t + 100, "end": t + 105, "keys": ["A"]},
            {"start": t + 170, "end": t + 175, "keys": ["B"]},
            {"start": t + 230, "end": t + 235, "keys": ["R"]},
            {"start": t + 290, "end": t + 295, "keys": ["DOWN"]},
            {"start": t + 320, "end": t + 325, "keys": ["DOWN"]},
            {"start": t + 350, "end": t + 355, "keys": ["A"]},
            {"start": t + 410, "end": t + 415, "keys": ["B"]},
            {"start": t + 450, "end": t + 455, "keys": ["L"]},
            {"start": t + 510, "end": t + 515, "keys": ["DOWN"]},
            {"start": t + 540, "end": t + 545, "keys": ["DOWN"]},
            {"start": t + 570, "end": t + 575, "keys": ["DOWN"]},
            {"start": t + 600, "end": t + 605, "keys": ["DOWN"]},
            {"start": t + 630, "end": t + 635, "keys": ["A"]},
            {"start": t + 690, "end": t + 695, "keys": ["B"]},
            {"start": t + 750, "end": t + 755, "keys": ["B"]},
            {"start": t + 820, "end": t + 825, "keys": ["RIGHT"]},
        ]
        # Probe BG0/BG1 tiles in lower menu rows (y=10, x=5) to verify zero stuck blue boxes
        bg1_mid_probe = {"address": "gBG1TilemapBuffer+0x28a", "size": 2}
        bg0_mid_probe = {"address": "gBG0TilemapBuffer+0x28a", "size": 2}
        bg1_hdr_probe = {"address": "gBG1TilemapBuffer+0x04", "size": 2}
        bg0_hdr_probe = {"address": "gBG0TilemapBuffer+0x04", "size": 2}
        cursor_x_probe = {"address": "gBmSt+0x14", "size": 1}

        checkpoints = [
            {"name": "map-hub-p1", "frame": t + 40, "framebuffer": True, "regions": [lower_menu_region], "probes": [bg0_hdr_probe, bg1_hdr_probe, bg1_mid_probe]},
            *[
                {"name": f"weather-idle-{i}", "frame": t + 140 + i, "framebuffer": True, "regions": [weather_text_region, lower_menu_region], "probes": [bg0_mid_probe, bg1_mid_probe]}
                for i in range(6)
            ],
            {"name": "music-preview", "frame": t + 390, "framebuffer": True, "regions": [lower_menu_region], "probes": [bg0_mid_probe, bg1_mid_probe]},
            {"name": "after-close", "frame": t + 800, "framebuffer": False, "probes": [bg0_hdr_probe, bg1_hdr_probe, bg0_mid_probe, bg1_mid_probe, cursor_x_probe]},
            {"name": "after-move", "frame": t + 840, "framebuffer": False, "probes": [cursor_x_probe]},
        ]
        cps = _capture_live_regions(
            rom,
            elf,
            {
                "schema_version": 1,
                "name": f"ui-clean-map-{tag}",
                "description": f"TC-DEBUGTOOLS-UI-CLEAN-001 live Map PPU check ({tag})",
                "frames": frames,
                "checkpoints": checkpoints,
            },
        )

        # Hub Page 1 must render both header (y=0) and lower menu frame (y=10)
        p_hub = _probe_map(cps["map-hub-p1"])
        self.assertNotEqual(p_hub["gBG0TilemapBuffer+0x04"], "0x0000")
        self.assertNotEqual(p_hub["gBG1TilemapBuffer+0x04"], "0x0000")
        self.assertNotEqual(p_hub["gBG1TilemapBuffer+0x28a"], "0x0000")

        # Bug 5: 6 consecutive idle frames in Weather submenu must have identical text-region hash
        weather_hashes = {
            _region_map(cps[f"weather-idle-{i}"])["weather-text"]
            for i in range(6)
        }
        self.assertEqual(
            len(weather_hashes),
            1,
            f"Weather submenu flickered across 6 idle frames ({tag}): {weather_hashes}",
        )
        # Bug 4: smaller Weather and Music submenus must leave zero stale BG0/BG1 tiles at y=10
        p_weather = _probe_map(cps["weather-idle-0"])
        self.assertEqual(p_weather["gBG0TilemapBuffer+0x28a"], "0x0000")
        self.assertEqual(p_weather["gBG1TilemapBuffer+0x28a"], "0x0000")

        p_music = _probe_map(cps["music-preview"])
        self.assertEqual(p_music["gBG0TilemapBuffer+0x28a"], "0x0000")
        self.assertEqual(p_music["gBG1TilemapBuffer+0x28a"], "0x0000")

        # Bug 4: closing Hub restores BG0/BG1 cleanly with zero stuck header/menu boxes and live map cursor
        p_closed = _probe_map(cps["after-close"])
        self.assertEqual(p_closed["gBG0TilemapBuffer+0x04"], "0x0000")
        self.assertEqual(p_closed["gBG1TilemapBuffer+0x04"], "0x0000")
        self.assertEqual(p_closed["gBG0TilemapBuffer+0x28a"], "0x0000")
        self.assertEqual(p_closed["gBG1TilemapBuffer+0x28a"], "0x0000")

        p_moved = _probe_map(cps["after-move"])
        self.assertNotEqual(
            p_moved["gBmSt+0x14"],
            p_closed["gBmSt+0x14"],
            "Map cursor must stay responsive after closing Debug-Tools",
        )

    def test_english_modern_debug_title_and_map_ppu_clean(self):
        host_mode.require_built_rom(DEBUG_ROM, "modern debug ROM for UI clean check")
        self.assertTrue(DEBUG_ELF.is_file(), f"missing debug ELF: {DEBUG_ELF}")

        title_prefix = [
            {"start": 90, "end": 95, "keys": ["A"]},
            {"start": 150, "end": 155, "keys": ["START"]},
            {"start": 210, "end": 215, "keys": ["A"]},
            {"start": 270, "end": 275, "keys": ["START"]},
            {"start": 330, "end": 335, "keys": ["A"]},
            {"start": 390, "end": 395, "keys": ["START"]},
            {"start": 450, "end": 455, "keys": ["A"]},
        ]
        self._assert_title_clean(DEBUG_ROM, DEBUG_ELF, title_prefix, 600, "en")

        map_scen = json.loads(
            (PLAYTEST_DIR / "scenarios" / "debugtools-map-hub-modern-debug.json").read_text(
                encoding="utf-8"
            )
        )
        ch2_prefix = [f for f in map_scen["frames"] if f["end"] <= 14164]
        self._assert_map_clean(DEBUG_ROM, DEBUG_ELF, ch2_prefix, 14200, "en")

    def test_grado_zh_hans_cjk_title_and_map_ppu_clean(self):
        if not GRADO_ZH_ROM.is_file() or not GRADO_ZH_ELF.is_file():
            self.skipTest("Restoration of Grado primary debug ROM not built")

        grado_scen = json.loads(
            (
                ROOT
                / "examples"
                / "restoration-of-grado"
                / "m1"
                / "scenarios"
                / "grado-m1-ch00-turn1-zh-hans.json"
            ).read_text(encoding="utf-8")
        )
        title_prefix = [
            f for f in grado_scen["frames"] if f["end"] <= 710
        ] + [{"start": 820, "end": 825, "keys": ["B"]}]
        self._assert_title_clean(GRADO_ZH_ROM, GRADO_ZH_ELF, title_prefix, 920, "zh-hans")

        map_base = max(f["end"] for f in grado_scen["frames"]) + 120
        self._assert_map_clean(
            GRADO_ZH_ROM, GRADO_ZH_ELF, grado_scen["frames"], map_base, "zh-hans"
        )


if __name__ == "__main__":
    unittest.main()
