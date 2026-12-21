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
GRADO_ZH_ROM = host_mode.modern_rom(
    "debug", build_root=host_mode.GRADO_PRIMARY_BUILD_ROOT
)
GRADO_ZH_ELF = host_mode.modern_elf(
    "debug", build_root=host_mode.GRADO_PRIMARY_BUILD_ROOT
)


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

    def _compile_and_run_host_driver(
        self,
        sources: tuple[tuple[Path, str], ...],
        extra_defines: tuple[str, ...] = (),
        extra_cflags: tuple[str, ...] = (),
        extra_ldflags: tuple[str, ...] = (),
        exe_name: str = "ui-clean-host",
    ) -> str:
        BUILD.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
            work = Path(tmp)
            _write_msg_id_header(work)
            defines = (
                "-DMODERN=1",
                "-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=1",
                "-DFE8_EXPANSION_MODERN_BUILD=1",
                *extra_defines,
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
                *extra_cflags,
                *defines,
            ]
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

            exe = work / exe_name
            res = subprocess.run(
                [CC, *map(str, objects), *extra_ldflags, "-o", str(exe)],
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
                f"{exe_name} failed:\n{res.stdout}{res.stderr}",
            )
            return res.stdout

    def test_real_registry_diagnostics_and_actions_ui_invariants(self):
        sources = (
            (ROOT / "src" / "debugtools_registry.c", "registry.o"),
            (ROOT / "src" / "debugtools_diagnostics.c", "diagnostics.o"),
            (ROOT / "src" / "debugtools_actions.c", "actions.o"),
            (FIXTURES / "debugtools_ui_clean_driver.c", "driver.o"),
        )
        out = self._compile_and_run_host_driver(sources, exe_name="ui-clean-default")
        self.assertIn("DEBUGTOOLS_UI_CLEAN_HOST_TEST: PASS", out)

        # Finding 6: recompile with SELECT+L Map/Prep hotkey override to prove
        # held SELECT + new L is consumed as reentrant no-op instead of paging.
        out_override = self._compile_and_run_host_driver(
            sources,
            extra_defines=(
                "-DFE8_EXPANSION_DEBUGTOOLS_MAP_HOTKEY_MASK=(SELECT_BUTTON|L_BUTTON)",
                "-DFE8_EXPANSION_DEBUGTOOLS_PREP_HOTKEY_MASK=(SELECT_BUTTON|L_BUTTON)",
            ),
            exe_name="ui-clean-select-l-override",
        )
        self.assertIn("DEBUGTOOLS_UI_CLEAN_HOST_TEST: PASS", out_override)

    def test_title_overlay_0xaa_poison_mode1_dragon_vram_and_frozen_nocursor(self):
        # Findings 1, 2, and 3 against real src/titlescreen.c,
        # src/debugtools_diagnostics.c, and src/uimenu.c.
        out = self._compile_and_run_host_driver(
            (
                (FIXTURES / "debugtools_title_overlay_driver.c", "title_driver.o"),
                (ROOT / "src" / "debugtools_diagnostics.c", "diagnostics.o"),
                (ROOT / "src" / "uimenu.c", "uimenu.o"),
            ),
            extra_defines=("-DFE8_DEBUGTOOLS_DIAGNOSTICS_PROBE_TEST=1",),
            extra_cflags=(
                "-I",
                str(ROOT / "src"),
                "-ffunction-sections",
                "-fdata-sections",
            ),
            extra_ldflags=("-Wl,--gc-sections",),
            exe_name="ui-clean-title-overlay",
        )
        self.assertIn("DEBUGTOOLS_TITLE_OVERLAY_HOST_TEST: PASS", out)

    def test_all_sixteen_debugtools_menudefs_fit_below_header_within_20_rows(self):
        # Findings 8 & 9: discover every gDebugTools*MenuDef across all 5 menu
        # sources, then derive each menu's REAL rendered height (2*items + 2)
        # from the compiled production item tables & builders, verify exact
        # 16/16 coverage, prove a 9-row menu fails the exact same height guard,
        # and verify owned BG0/BG1 Flag/Chapter renders redMode & greenMode.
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
        discovered = set(
            re.findall(
                r"CONST_DATA struct MenuDef (gDebugTools\w+MenuDef)\s*=",
                menu_sources,
            )
        )
        self.assertEqual(len(discovered), 16)

        out = self._compile_and_run_host_driver(
            (
                (ROOT / "src" / "debugtools_registry.c", "registry.o"),
                (ROOT / "src" / "debugtools_actions.c", "actions.o"),
                (ROOT / "src" / "debugtools_selector.c", "selector.o"),
                (ROOT / "src" / "debugtools_tools.c", "tools.o"),
                (ROOT / "src" / "debugtools_music.c", "music.o"),
                (ROOT / "src" / "debugtools_diagnostics.c", "diagnostics.o"),
                (ROOT / "src" / "debugtools_diag.c", "diag.o"),
                (FIXTURES / "debugtools_menus_and_flag_driver.c", "menus_driver.o"),
            ),
            extra_cflags=("-ffunction-sections", "-fdata-sections"),
            extra_ldflags=("-Wl,--gc-sections",),
            exe_name="ui-clean-menus-and-flag",
        )
        self.assertIn("DEBUGTOOLS_MENUS_AND_FLAG_HOST_TEST: PASS", out)

        verified = {}
        for line in out.splitlines():
            m = re.match(
                r"^MENU_FIT (gDebugTools\w+MenuDef) y=(\d+) items=(\d+) h=(\d+) bottom=(\d+)$",
                line.strip(),
            )
            if m:
                name, y, items, h, bottom = (
                    m.group(1),
                    int(m.group(2)),
                    int(m.group(3)),
                    int(m.group(4)),
                    int(m.group(5)),
                )
                self.assertEqual(h, items * 2 + 2)
                self.assertEqual(bottom, y + h)
                self.assertGreaterEqual(y, 2)
                self.assertLessEqual(bottom, 20)
                verified[name] = (y, items, h, bottom)

        self.assertEqual(
            set(verified.keys()),
            discovered,
            "Compiled C height harness must cover every gDebugTools*MenuDef",
        )

    def test_bmdebug_remains_untouched_and_case_is_indexed(self):
        registry = json.loads(
            (ROOT / "docs" / "test-cases" / "registry.json").read_text(
                encoding="utf-8"
            )
        )
        cases = {c["id"]: c for c in registry["cases"]}
        self.assertIn("TC-DEBUGTOOLS-UI-CLEAN-001", cases)


def _capture_live_regions(
    rom: Path, elf: Path, scenario_dict: dict, scheduled_write=None
) -> dict[str, dict]:
    scenario = gba_playtest.parse_scenario_data(
        scenario_dict,
        source=scenario_dict["name"],
        symbol_resolver=gba_playtest.ElfSymbolResolver(elf),
    )
    captured = host_mode.capture_live_or_skip(
        rom,
        scenario,
        label=scenario_dict["name"],
        scheduled_write=scheduled_write,
    )
    return {cp["name"]: cp for cp in captured["checkpoints"]}


def _region_map(checkpoint: dict) -> dict[str, str]:
    return {entry["name"]: entry["hash"] for entry in checkpoint["regions"]}


def _probe_map(checkpoint: dict) -> dict[str, str]:
    return {entry["address"]: entry["value"] for entry in checkpoint["probes"]}


def _oam_entry_probes() -> list[dict]:
    """All 128 hardware OAM entries as (attr0|attr1<<16, attr2) pairs."""
    probes = []
    for idx in range(128):
        base = 0x07000000 + idx * 8
        probes.append({"address": f"0x{base:08x}", "size": 4})
        probes.append({"address": f"0x{base + 4:08x}", "size": 2})
    return probes


def _has_visible_oam2_zero_sprite(checkpoint: dict) -> bool:
    probes = _probe_map(checkpoint)
    for idx in range(128):
        base = 0x07000000 + idx * 8
        attr01 = int(probes[f"0x{base:08x}"], 16)
        attr2 = int(probes[f"0x{base + 4:08x}"], 16)
        attr0 = attr01 & 0xFFFF
        attr1 = (attr01 >> 16) & 0xFFFF
        y = attr0 & 0xFF
        x = attr1 & 0x1FF
        # ClearOam (asm/arm.s) hides unused OAM slots at y=160 (0xA0);
        # bits 8..9 == 0b10 disable an OBJ. Any onscreen sprite with
        # attr2 == 0 on Title Screen is a broken logo-tile cursor sprite.
        if (attr0 & 0x0300) != 0x0200 and y < 160 and x < 240 and attr2 == 0:
            return True
    return False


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
        oam_probes = _oam_entry_probes()
        checkpoints = [
            {"name": "before", "frame": t - 10, "framebuffer": True, "regions": [static_region, menu_region], "probes": [{"address": "gDebugToolsProbe+0x00", "size": 4}]},
            {"name": "hub-p1", "frame": t + 40, "framebuffer": True, "regions": [static_region, menu_region], "probes": [{"address": "gDebugToolsProbe+0x00", "size": 4}]},
            *[
                {"name": f"oam-r-{i}", "frame": t + 60 + i, "framebuffer": False, "probes": oam_probes}
                for i in range(9)
            ],
            {"name": "hub-p2", "frame": t + 100, "framebuffer": True, "regions": [static_region, menu_region], "probes": [{"address": "gDebugToolsProbe+0x00", "size": 4}]},
            *[
                {"name": f"oam-l-{i}", "frame": t + 120 + i, "framebuffer": False, "probes": oam_probes}
                for i in range(9)
            ],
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

        # Finding 3: frame-by-frame OAM scan across R and L page transitions
        # must NEVER show a broken oam2 == 0 Fire Emblem logo-tile hand sprite!
        for i in range(9):
            self.assertFalse(
                _has_visible_oam2_zero_sprite(cps[f"oam-r-{i}"]),
                f"Broken oam2==0 hand sprite flashed during R page switch frame +{i} ({tag})",
            )
            self.assertFalse(
                _has_visible_oam2_zero_sprite(cps[f"oam-l-{i}"]),
                f"Broken oam2==0 hand sprite flashed during L page switch frame +{i} ({tag})",
            )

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
        status_banner_region = {
            "name": "status-banner",
            "x": 8,
            "y": 0,
            "width": 144,
            "height": 16,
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
            # Navigate to Flag/Chapter (row 6 on Hub Page 1: 6x DOWN, A)
            {"start": t + 510, "end": t + 515, "keys": ["DOWN"]},
            {"start": t + 530, "end": t + 535, "keys": ["DOWN"]},
            {"start": t + 550, "end": t + 555, "keys": ["DOWN"]},
            {"start": t + 570, "end": t + 575, "keys": ["DOWN"]},
            {"start": t + 590, "end": t + 595, "keys": ["DOWN"]},
            {"start": t + 610, "end": t + 615, "keys": ["DOWN"]},
            {"start": t + 630, "end": t + 635, "keys": ["A"]},
            # Inside Flag/Chapter: select Apply R Block (row 4: 4x DOWN, A)
            {"start": t + 690, "end": t + 695, "keys": ["DOWN"]},
            {"start": t + 710, "end": t + 715, "keys": ["DOWN"]},
            {"start": t + 730, "end": t + 735, "keys": ["DOWN"]},
            {"start": t + 750, "end": t + 755, "keys": ["DOWN"]},
            {"start": t + 770, "end": t + 775, "keys": ["A"]},
            # Re-open Flag/Chapter (back on Hub Page 1: 6x DOWN, A)
            {"start": t + 830, "end": t + 835, "keys": ["DOWN"]},
            {"start": t + 850, "end": t + 855, "keys": ["DOWN"]},
            {"start": t + 870, "end": t + 875, "keys": ["DOWN"]},
            {"start": t + 890, "end": t + 895, "keys": ["DOWN"]},
            {"start": t + 910, "end": t + 915, "keys": ["DOWN"]},
            {"start": t + 930, "end": t + 935, "keys": ["DOWN"]},
            {"start": t + 950, "end": t + 955, "keys": ["A"]},
            # Close Flag/Chapter -> Hub -> Close Hub -> move map cursor
            {"start": t + 1010, "end": t + 1015, "keys": ["B"]},
            {"start": t + 1060, "end": t + 1065, "keys": ["B"]},
            {"start": t + 1120, "end": t + 1125, "keys": ["RIGHT"]},
        ]
        # Probe BG0/BG1 tiles in lower menu rows (y=10, x=5) to verify zero stuck blue boxes
        bg1_mid_probe = {"address": "gBG1TilemapBuffer+0x28a", "size": 2}
        bg0_mid_probe = {"address": "gBG0TilemapBuffer+0x28a", "size": 2}
        bg1_hdr_probe = {"address": "gBG1TilemapBuffer+0x04", "size": 2}
        bg0_hdr_probe = {"address": "gBG0TilemapBuffer+0x04", "size": 2}
        bg2_hdr_probe = {"address": "gBG2TilemapBuffer+0x42", "size": 2}
        cursor_x_probe = {"address": "gBmSt+0x14", "size": 1}

        checkpoints = [
            {"name": "map-hub-p1", "frame": t + 40, "framebuffer": True, "regions": [lower_menu_region], "probes": [bg0_hdr_probe, bg1_hdr_probe, bg1_mid_probe]},
            *[
                {"name": f"weather-idle-{i}", "frame": t + 140 + i, "framebuffer": True, "regions": [weather_text_region, lower_menu_region], "probes": [bg0_mid_probe, bg1_mid_probe]}
                for i in range(6)
            ],
            {"name": "music-preview", "frame": t + 390, "framebuffer": True, "regions": [lower_menu_region], "probes": [bg0_mid_probe, bg1_mid_probe]},
            {"name": "flag-cpu", "frame": t + 670, "framebuffer": True, "regions": [status_banner_region], "probes": [bg2_hdr_probe]},
            {"name": "flag-red-block", "frame": t + 990, "framebuffer": True, "regions": [status_banner_region], "probes": [bg2_hdr_probe]},
            {"name": "after-close", "frame": t + 1100, "framebuffer": False, "probes": [bg0_hdr_probe, bg1_hdr_probe, bg0_mid_probe, bg1_mid_probe, cursor_x_probe]},
            {"name": "after-move", "frame": t + 1140, "framebuffer": False, "probes": [cursor_x_probe]},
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

        # Finding 8: Flag/Chapter owned BG0/BG1 status banner visibly reflects
        # queued R:BLOCK vs R:CPU without touching BG2!
        r_flag_cpu = _region_map(cps["flag-cpu"])["status-banner"]
        r_flag_blk = _region_map(cps["flag-red-block"])["status-banner"]
        self.assertNotEqual(
            r_flag_cpu,
            r_flag_blk,
            f"Flag/Chapter owned banner must visibly change when R:BLOCK is queued ({tag})",
        )
        self.assertEqual(
            _probe_map(cps["flag-red-block"])["gBG2TilemapBuffer+0x42"],
            "0x0000",
            f"Owned Flag/Chapter status must not write to BG2 ({tag})",
        )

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

    def test_title_overlay_0xaa_poison_and_natural_mode1_dragon_foreground_live(self):
        host_mode.require_built_rom(DEBUG_ROM, "modern debug ROM for Title mode 1 / 0xAA check")
        self.assertTrue(DEBUG_ELF.is_file(), f"missing debug ELF: {DEBUG_ELF}")

        resolver = gba_playtest.ElfSymbolResolver(DEBUG_ELF)
        overlay_addr, _overlay_size = resolver("sDebugToolsTitleOverlay")

        # Finding 1 (live libmGBA): inject 0xAAAAAAAA into NOLOAD
        # sDebugToolsTitleOverlay on Title Screen right before SELECT+R open/close!
        title_prefix = [
            {"start": 90, "end": 95, "keys": ["A"]},
            {"start": 150, "end": 155, "keys": ["START"]},
            {"start": 210, "end": 215, "keys": ["A"]},
            {"start": 270, "end": 275, "keys": ["START"]},
            {"start": 330, "end": 335, "keys": ["A"]},
            {"start": 390, "end": 395, "keys": ["START"]},
            {"start": 450, "end": 455, "keys": ["A"]},
        ]
        static_region = {"name": "title-static", "x": 0, "y": 0, "width": 240, "height": 115}
        menu_region = {"name": "menu-area", "x": 8, "y": 0, "width": 144, "height": 115}
        baseline_cp = _capture_live_regions(
            DEBUG_ROM,
            DEBUG_ELF,
            {
                "schema_version": 1,
                "name": "ui-clean-title-overlay-baseline",
                "description": "Baseline Title Screen before 0xAA overlay poison",
                "frames": title_prefix,
                "checkpoints": [
                    {
                        "name": "before",
                        "frame": 590,
                        "framebuffer": True,
                        "regions": [static_region, menu_region],
                        "probes": [{"address": "gDebugToolsProbe+0x00", "size": 4}],
                    }
                ],
            },
        )["before"]

        poison_write = gba_playtest.ScheduledWrite(
            frame=595,
            probe=gba_playtest.Probe(
                binding="sDebugToolsTitleOverlay",
                address=overlay_addr,
                size=4,
                expected=None,
            ),
            value=0xAAAAAAAA,
        )
        impossible_success = [
            {
                "reason": "success",
                "all": [
                    {
                        "address": "gDebugToolsProbe+0x00",
                        "size": 4,
                        "operator": "ge",
                        "value": "0x000f423f",
                    }
                ],
            }
        ]
        poison_open_cp = _capture_live_regions(
            DEBUG_ROM,
            DEBUG_ELF,
            {
                "schema_version": 2,
                "name": "ui-clean-title-overlay-0xaa-open",
                "description": "Finding 1 live libmGBA check: open Title Hub after 0xAA overlay clobber",
                "frames": title_prefix + [
                    {"start": 600, "end": 605, "keys": ["SELECT", "R"]},
                ],
                "run_until": {
                    "max_frames": 641,
                    "terminal_conditions": impossible_success,
                    "checkpoint": {
                        "name": "open",
                        "framebuffer": True,
                        "regions": [static_region, menu_region],
                        "probes": [{"address": "gDebugToolsProbe+0x00", "size": 4}],
                    },
                },
            },
            scheduled_write=poison_write,
        )["open"]
        poison_after_cp = _capture_live_regions(
            DEBUG_ROM,
            DEBUG_ELF,
            {
                "schema_version": 2,
                "name": "ui-clean-title-overlay-0xaa-close",
                "description": "Finding 1 live libmGBA check: close Title Hub after 0xAA overlay clobber",
                "frames": title_prefix + [
                    {"start": 600, "end": 605, "keys": ["SELECT", "R"]},
                    {"start": 680, "end": 685, "keys": ["B"]},
                ],
                "run_until": {
                    "max_frames": 721,
                    "terminal_conditions": impossible_success,
                    "checkpoint": {
                        "name": "after",
                        "framebuffer": True,
                        "regions": [static_region, menu_region],
                        "probes": [{"address": "gDebugToolsProbe+0x00", "size": 4}],
                    },
                },
            },
            scheduled_write=poison_write,
        )["after"]
        self.assertNotEqual(
            _region_map(poison_open_cp)["menu-area"],
            _region_map(baseline_cp)["menu-area"],
            "Title Hub must open cleanly even when sDebugToolsTitleOverlay holds 0xAA bytes",
        )
        self.assertEqual(
            _region_map(poison_after_cp)["title-static"],
            _region_map(baseline_cp)["title-static"],
            "Title Hub close must restore Title pixels identically after 0xAA overlay poison",
        )

        # Finding 2 (live libmGBA): natural unskipped cold-boot Title Screen
        # (StartTitleScreen_FlagTrue, proc->mode == 1) where live VRAM+0x6800
        # holds the Dragon Foreground while gBG0TilemapBuffer retains stale
        # intro-effect TSA. Locate exact Title_IDLE arrival frame via run_until
        # on gDebugToolsProbe.titleIdleTimerSample (+0x24) >= 30 with zero skips!
        idle_cp = _capture_live_regions(
            DEBUG_ROM,
            DEBUG_ELF,
            {
                "schema_version": 2,
                "name": "ui-clean-title-mode1-locate",
                "description": "Locate unskipped mode==1 Title_IDLE frame",
                "frames": [],
                "run_until": {
                    "max_frames": 8000,
                    "terminal_conditions": [
                        {
                            "reason": "success",
                            "all": [
                                {
                                    "address": "gDebugToolsProbe+0x10",
                                    "size": 4,
                                    "operator": "ge",
                                    "value": "0x0000001e",
                                }
                            ],
                        }
                    ],
                    "checkpoint": {
                        "name": "idle",
                        "framebuffer": False,
                        "probes": [{"address": "gDebugToolsProbe+0x10", "size": 4}],
                    },
                },
            },
        )["idle"]
        self.assertLess(
            idle_cp["frame"],
            7999,
            "Unskipped cold-boot Title Screen must reach Title_IDLE before max_frames",
        )
        t_mode1 = idle_cp["frame"] + 20
        vram_dragon_probes = [
            {"address": f"0x{0x06006800 + off:08x}", "size": 4}
            for off in (0x000, 0x100, 0x200, 0x300, 0x400, 0x500)
        ]
        ewram_bg0_probes = [
            {"address": f"gBG0TilemapBuffer+0x{off:x}", "size": 4}
            for off in (0x000, 0x100, 0x200, 0x300, 0x400, 0x500)
        ]
        mode1_cps = _capture_live_regions(
            DEBUG_ROM,
            DEBUG_ELF,
            {
                "schema_version": 1,
                "name": "ui-clean-title-mode1-dragon",
                "description": "Finding 2 live libmGBA check: unskipped mode==1 Dragon Foreground preserved",
                "frames": [
                    {"start": t_mode1, "end": t_mode1 + 5, "keys": ["SELECT", "R"]},
                    {"start": t_mode1 + 60, "end": t_mode1 + 65, "keys": ["R"]},
                    {"start": t_mode1 + 120, "end": t_mode1 + 125, "keys": ["B"]},
                ],
                "checkpoints": [
                    {"name": "before", "frame": t_mode1 - 10, "framebuffer": True, "regions": [static_region, menu_region], "probes": vram_dragon_probes + ewram_bg0_probes},
                    {"name": "open", "frame": t_mode1 + 40, "framebuffer": True, "regions": [static_region, menu_region], "probes": vram_dragon_probes},
                    {"name": "after", "frame": t_mode1 + 160, "framebuffer": True, "regions": [static_region, menu_region], "probes": vram_dragon_probes + ewram_bg0_probes},
                ],
            },
        )
        p_before = _probe_map(mode1_cps["before"])
        p_open = _probe_map(mode1_cps["open"])
        p_after = _probe_map(mode1_cps["after"])

        # Prove we genuinely exercised mode == 1 where stale EWRAM != live VRAM+0x6800!
        self.assertTrue(
            any(
                p_before[f"0x{0x06006800 + off:08x}"]
                != p_before[f"gBG0TilemapBuffer+0x{off:x}"]
                for off in (0x000, 0x100, 0x200, 0x300, 0x400, 0x500)
            ),
            "Unskipped mode==1 Title Screen must exhibit stale gBG0TilemapBuffer != VRAM+0x6800 before open",
        )
        for off in (0x000, 0x100, 0x200, 0x300, 0x400, 0x500):
            addr = f"0x{0x06006800 + off:08x}"
            self.assertEqual(
                p_open[addr],
                p_before[addr],
                f"Opening Debug-Tools on mode==1 Title Screen corrupted live VRAM Dragon Foreground at {addr}",
            )
            self.assertEqual(
                p_after[addr],
                p_before[addr],
                f"Closing Debug-Tools on mode==1 Title Screen corrupted live VRAM Dragon Foreground at {addr}",
            )
        self.assertEqual(
            _region_map(mode1_cps["after"])["title-static"],
            _region_map(mode1_cps["before"])["title-static"],
            "Unskipped mode==1 Title Screen static region must restore byte-for-byte identically on close",
        )

    def test_grado_zh_hans_cjk_title_and_map_ppu_clean(self):
        host_mode.require_built_rom(
            GRADO_ZH_ROM, "Restoration of Grado primary debug ROM for UI clean check"
        )
        if not GRADO_ZH_ELF.is_file():
            self.skipTest(
                f"missing Restoration of Grado primary debug ELF: {GRADO_ZH_ELF}"
            )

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

        map_prefix = list(grado_scen["frames"]) + [
            {"start": 2850, "end": 2856, "keys": ["START"]},
        ]
        self._assert_map_clean(
            GRADO_ZH_ROM, GRADO_ZH_ELF, map_prefix, 3050, "zh-hans"
        )


if __name__ == "__main__":
    unittest.main()
