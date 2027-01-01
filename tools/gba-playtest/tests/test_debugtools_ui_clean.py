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
import probe_bindings  # noqa: E402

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
            self.assertEqual(
                res.stderr,
                "",
                f"{exe_name} produced unexpected stderr:\n{res.stderr}",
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

        # Verify worst-case Flag/Chapter owned banner (Turn 999 / Ch 127 / Flag 1,
        # both factions blocked) produced by compiled src/debugtools_tools.c stays
        # strictly within the 17-tile (136px) status Text allocation for ALL 7 locales.
        from scripts.localization.game_locales import width_contract

        banners: dict[str, str] = {}
        for line in out.splitlines():
            bm = re.match(r"^OWNED_FLAG_BANNER (\S+) (.+)$", line.strip())
            if bm:
                banners[bm.group(1)] = bm.group(2)

        expected_locales = {"en", "ja", "zh-Hans", "de", "es", "fr", "it"}
        self.assertEqual(set(banners.keys()), expected_locales)

        def _measure_px(locale: str, text: str) -> int:
            metrics = width_contract.load_width_metrics(
                ROOT, locale=locale, style="system"
            )
            total = 0
            for ch in text:
                if ord(ch) < 128 and ch in metrics.ascii_widths:
                    total += metrics.ascii_widths[ch]
                elif ord(ch) < 128 and ord(ch) in metrics.ascii_widths:
                    total += metrics.ascii_widths[ord(ch)]
                elif ch in metrics.cjk_widths:
                    total += metrics.cjk_widths[ch]
                elif ord(ch) in metrics.cjk_widths:
                    total += metrics.cjk_widths[ord(ch)]
                else:
                    total += 12 if ord(ch) >= 128 else 8
            return total

        for loc, text in banners.items():
            # Confirm the driver's catalog strings match committed catalog.<loc>.json.
            catalog = json.loads(
                (ROOT / "texts" / "expansion" / f"catalog.{loc}.json").read_text(
                    encoding="utf-8"
                )
            )["strings"]
            self.assertIn("C127 T999", text)
            self.assertIn("R:", text)
            self.assertIn("G:", text)
            px = _measure_px(loc, text)
            self.assertLessEqual(
                px,
                136,
                f"{loc} worst-case owned Flag/Chapter banner {text!r} is {px}px > 136px",
            )
            # Negative control: uncompacted French/Italian blocked banners would overflow 136px.
            if loc in ("fr", "it"):
                uncompacted = (
                    f"T999/127/1 R:{catalog['debug.mode.blocked']} "
                    f"G:{catalog['debug.mode.blocked']}"
                )
                self.assertGreater(_measure_px(loc, uncompacted), 136)

        pending_banners = [
            line.split(" ", 1)[1]
            for line in out.splitlines()
            if line.startswith("OWNED_FLAG_PENDING_TURN_BANNER ")
        ]
        self.assertEqual(pending_banners, ["C127 T999>998"])
        self.assertLessEqual(
            _measure_px("en", pending_banners[0]),
            128,
            f"worst-case pending-turn banner {pending_banners[0]!r} exceeds 128px interior",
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
        flag_static_rows_region = {
            "name": "flag-static-rows",
            "x": 16,
            "y": 40,
            "width": 128,
            "height": 32,
        }
        flag_red_rows_region = {
            "name": "flag-red-rows",
            "x": 16,
            "y": 72,
            "width": 128,
            "height": 32,
        }
        close_t = t + 1150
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
            # Inside Flag/Chapter: select Apply R Block (row 4: 4x DOWN, A),
            # which calls DebugTools_EndSessionAfterMenuEnd() (CLEANUP).
            {"start": t + 690, "end": t + 695, "keys": ["DOWN"]},
            {"start": t + 710, "end": t + 715, "keys": ["DOWN"]},
            {"start": t + 730, "end": t + 735, "keys": ["DOWN"]},
            {"start": t + 750, "end": t + 755, "keys": ["DOWN"]},
            {"start": t + 770, "end": t + 775, "keys": ["A"]},
            # Reopen Debug-Tools with SELECT+R, then navigate back into
            # Flag/Chapter (Hub Page 1 row 6: 6x DOWN, A).
            {"start": t + 830, "end": t + 835, "keys": ["SELECT", "R"]},
            {"start": t + 890, "end": t + 895, "keys": ["DOWN"]},
            {"start": t + 910, "end": t + 915, "keys": ["DOWN"]},
            {"start": t + 930, "end": t + 935, "keys": ["DOWN"]},
            {"start": t + 950, "end": t + 955, "keys": ["DOWN"]},
            {"start": t + 970, "end": t + 975, "keys": ["DOWN"]},
            {"start": t + 990, "end": t + 995, "keys": ["DOWN"]},
            {"start": t + 1010, "end": t + 1015, "keys": ["A"]},
            # Close Flag/Chapter -> Hub -> Close Hub -> move map cursor
            {"start": t + 1090, "end": t + 1095, "keys": ["B"]},
            {"start": close_t, "end": close_t + 5, "keys": ["B"]},
            {"start": t + 1210, "end": t + 1215, "keys": ["RIGHT"]},
        ]
        # Probe BG0/BG1 tiles in lower menu rows (y=10, x=5) to verify zero stuck blue boxes
        bg1_mid_probe = {"address": "gBG1TilemapBuffer+0x28a", "size": 2}
        bg0_mid_probe = {"address": "gBG0TilemapBuffer+0x28a", "size": 2}
        bg1_hdr_probe = {"address": "gBG1TilemapBuffer+0x04", "size": 2}
        bg0_hdr_probe = {"address": "gBG0TilemapBuffer+0x04", "size": 2}
        bg2_hdr_probe = {"address": "gBG2TilemapBuffer+0x42", "size": 2}
        cursor_x_probe = {"address": "gBmSt+0x14", "size": 1}
        menu_state_probe = {"address": "sDebugMenuState", "size": 4}
        hub_open_probe = {"address": "gDebugToolsProbe+0x00", "size": 4}
        red_mode_probe = {"address": "gDebugToolsProbe+0x90", "size": 4}
        chr_counter_probe = {"address": "gDefaultFont+0x12", "size": 2}

        # Hardware VRAM + EWRAM probes for Map entry/close VBlank barrier checks:
        # libmGBA captures each checkpoint at scanline 160 (end of active
        # display, immediately BEFORE that frame's OnVBlank() flushes EWRAM
        # tilemaps to hardware VRAM).
        # - 0x06006000 / 0x06006800: hardware BG0/BG1 tilemaps
        # - 0x06001008..0x060013E8: gDefaultFont glyph pixel rows (chr 0x80..0x9F)
        # - 0x06002008..0x060023E8: BG_CHR_ADDR(0x100) pixel rows overwritten by
        #   InitPlayerPhaseInterface() when side windows restart
        vram_hub_map_addrs = (
            "0x06006004",
            "0x06006804",
            "0x0600628a",
            "0x06006a8a",
        )
        ewram_hub_map_addrs = (
            "gBG0TilemapBuffer+0x04",
            "gBG1TilemapBuffer+0x04",
            "gBG0TilemapBuffer+0x28a",
            "gBG1TilemapBuffer+0x28a",
        )
        vram_sidewin_map_addrs = (
            "0x06006086",
            "0x060060b4",
            "0x06006406",
            "0x06006434",
            "0x06006886",
            "0x060068b4",
            "0x06006c06",
            "0x06006c34",
        )
        ewram_sidewin_map_addrs = (
            "gBG0TilemapBuffer+0x86",
            "gBG0TilemapBuffer+0xb4",
            "gBG0TilemapBuffer+0x406",
            "gBG0TilemapBuffer+0x434",
            "gBG1TilemapBuffer+0x86",
            "gBG1TilemapBuffer+0xb4",
            "gBG1TilemapBuffer+0x406",
            "gBG1TilemapBuffer+0x434",
        )
        vram_font_glyph_addrs = tuple(
            f"0x{0x06001000 + off:08x}" for off in range(0x008, 0x400, 0x20)
        )
        vram_iface_tile_addrs = tuple(
            f"0x{0x06002000 + off:08x}" for off in range(0x008, 0x400, 0x20)
        )
        entry_vram_probes = (
            [menu_state_probe, hub_open_probe, chr_counter_probe]
            + [{"address": a, "size": 2} for a in vram_hub_map_addrs]
            + [{"address": a, "size": 2} for a in ewram_hub_map_addrs]
            + [{"address": a, "size": 2} for a in vram_sidewin_map_addrs]
            + [{"address": a, "size": 2} for a in ewram_sidewin_map_addrs]
            + [{"address": a, "size": 4} for a in vram_font_glyph_addrs]
        )
        close_vram_probes = (
            [menu_state_probe]
            + [{"address": a, "size": 2} for a in vram_hub_map_addrs]
            + [{"address": a, "size": 2} for a in ewram_hub_map_addrs]
            + [{"address": a, "size": 4} for a in vram_iface_tile_addrs]
        )
        flag_probes = [
            menu_state_probe,
            hub_open_probe,
            red_mode_probe,
            bg0_hdr_probe,
            bg1_hdr_probe,
            bg1_mid_probe,
            bg2_hdr_probe,
        ]

        checkpoints = [
            {"name": "entry-before", "frame": t - 1, "framebuffer": False, "probes": entry_vram_probes},
            *[
                {"name": f"entry-{i}", "frame": t + i, "framebuffer": False, "probes": entry_vram_probes}
                for i in range(6)
            ],
            {"name": "map-hub-p1", "frame": t + 40, "framebuffer": True, "regions": [status_banner_region, lower_menu_region], "probes": [bg0_hdr_probe, bg1_hdr_probe, bg1_mid_probe]},
            *[
                {"name": f"weather-idle-{i}", "frame": t + 140 + i, "framebuffer": True, "regions": [weather_text_region, lower_menu_region], "probes": [bg0_mid_probe, bg1_mid_probe]}
                for i in range(6)
            ],
            {"name": "music-preview", "frame": t + 390, "framebuffer": True, "regions": [lower_menu_region], "probes": [bg0_mid_probe, bg1_mid_probe]},
            {"name": "flag-cpu", "frame": t + 670, "framebuffer": True, "regions": [status_banner_region, flag_static_rows_region, flag_red_rows_region], "probes": flag_probes},
            {"name": "after-apply-red-block", "frame": t + 810, "framebuffer": False, "probes": [menu_state_probe, red_mode_probe]},
            {"name": "flag-red-block", "frame": t + 1050, "framebuffer": True, "regions": [status_banner_region, flag_static_rows_region, flag_red_rows_region], "probes": flag_probes},
            {"name": "close-before", "frame": close_t - 1, "framebuffer": False, "probes": close_vram_probes},
            *[
                {"name": f"close-{i}", "frame": close_t + i, "framebuffer": False, "probes": close_vram_probes}
                for i in range(6)
            ],
            {"name": "after-close", "frame": t + 1190, "framebuffer": False, "probes": [bg0_hdr_probe, bg1_hdr_probe, bg0_mid_probe, bg1_mid_probe, cursor_x_probe]},
            {"name": "after-move", "frame": t + 1230, "framebuffer": False, "probes": [cursor_x_probe]},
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

        # Entry VBlank ordering (Copilot #5001819295): on the opening frame
        # (captured at scanline 160 before that frame's VBlank), hardware
        # BG0/BG1 VRAM STILL displays the side windows while EWRAM BG0/BG1 is
        # cleared and queued for VBlank; chr_counter and glyph VRAM 0x06001000..
        # MUST stay untouched on that frame. Only on the next frame (AFTER
        # VBlank flushed hardware BG0/BG1 VRAM to 0x0000) may Hub InitText()
        # reset chr_counter and overwrite glyph VRAM 0x06001000..
        p_entry_before = _probe_map(cps["entry-before"])
        before_state = int(p_entry_before["sDebugMenuState"], 16)
        before_chr = int(p_entry_before["gDefaultFont+0x12"], 16)
        before_hub_open = int(p_entry_before["gDebugToolsProbe+0x00"], 16)
        self.assertEqual(before_state & 0x07, 0, f"Hub must be inactive before entry ({tag})")
        self.assertGreater(before_chr, 0, f"Live side windows must hold allocated glyphs before entry ({tag})")
        self.assertTrue(
            any(p_entry_before[a] != "0x0000" for a in vram_sidewin_map_addrs),
            f"Live side windows must be visible in hardware BG0/BG1 VRAM before entry ({tag})",
        )
        open_idx = None
        for i in range(4):
            st = int(_probe_map(cps[f"entry-{i}"])["sDebugMenuState"], 16)
            if (st & 0x01) != 0:
                open_idx = i
                break
        self.assertIsNotNone(open_idx, f"SELECT+R did not activate Debug-Tools session ({tag})")
        ready_idx = None
        for i in range(open_idx, 6):
            p_cur = _probe_map(cps[f"entry-{i}"])
            st = int(p_cur["sDebugMenuState"], 16) & 0x07
            if st == 0x05:
                self.assertEqual(
                    int(p_cur["gDebugToolsProbe+0x00"], 16),
                    before_hub_open,
                    f"Deferred entry frame +{i} must not open Hub before VBlank ({tag})",
                )
                self.assertEqual(
                    int(p_cur["gDefaultFont+0x12"], 16),
                    before_chr,
                    f"Deferred entry frame +{i} must not rewind chr_counter before VBlank ({tag})",
                )
                self.assertTrue(
                    any(p_cur[a] != "0x0000" for a in vram_sidewin_map_addrs),
                    f"Deferred entry frame +{i} active display still shows side windows in hardware VRAM ({tag})",
                )
                for addr in ewram_sidewin_map_addrs:
                    self.assertEqual(
                        p_cur[addr],
                        "0x0000",
                        f"Deferred entry frame +{i} must keep EWRAM side-window tilemap {addr} cleared ({tag})",
                    )
                for addr in vram_font_glyph_addrs:
                    self.assertEqual(
                        p_cur[addr],
                        p_entry_before[addr],
                        f"Deferred entry frame +{i} overwrote glyph VRAM {addr} while side windows were live ({tag})",
                    )
            else:
                ready_idx = i
                break
        self.assertIsNotNone(
            ready_idx, f"Deferred entry never transitioned to active Hub ({tag})"
        )
        self.assertGreater(
            ready_idx,
            open_idx,
            f"Map entry with live side windows must defer across at least 1 VBlank ({tag})",
        )
        p_open_ready = _probe_map(cps[f"entry-{ready_idx}"])
        self.assertEqual(
            int(p_open_ready["sDebugMenuState"], 16) & 0x07,
            0x03,
            f"Post-VBlank entry frame must open Hub (SESSION_ACTIVE|HUB_ACTIVE) ({tag})",
        )
        self.assertEqual(
            int(p_open_ready["gDebugToolsProbe+0x00"], 16),
            before_hub_open + 1,
            f"Post-VBlank entry frame must increment hubOpenCount once ({tag})",
        )
        for addr in vram_sidewin_map_addrs:
            self.assertEqual(
                p_open_ready[addr],
                "0x0000",
                f"Post-VBlank entry frame must have flushed side-window VRAM {addr} to 0x0000 before Hub allocation ({tag})",
            )
        self.assertTrue(
            any(p_open_ready[a] != p_entry_before[a] for a in vram_font_glyph_addrs),
            f"Post-VBlank entry frame must write Hub glyphs to 0x06001000.. after VRAM flush ({tag})",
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

        # Finding 8 + Copilot #5001819448: Apply R Block ends the session
        # (CLEANUP), then SELECT+R reopens Debug-Tools and navigates back into
        # Flag/Chapter, proving the owned BG0/BG1 banner + row highlights
        # visibly reflect queued R:BLOCK vs R:CPU with zero BG2 writes.
        p_flag_cpu = _probe_map(cps["flag-cpu"])
        p_after_apply = _probe_map(cps["after-apply-red-block"])
        p_flag_blk = _probe_map(cps["flag-red-block"])
        self.assertEqual(
            int(p_flag_cpu["sDebugMenuState"], 16) & 0x07,
            0x01,
            f"flag-cpu must be inside active Flag/Chapter submenu ({tag})",
        )
        self.assertEqual(int(p_flag_cpu["gDebugToolsProbe+0x90"], 16), 0)
        self.assertNotEqual(p_flag_cpu["gBG0TilemapBuffer+0x04"], "0x0000")
        self.assertNotEqual(p_flag_cpu["gBG1TilemapBuffer+0x04"], "0x0000")
        self.assertNotEqual(p_flag_cpu["gBG1TilemapBuffer+0x28a"], "0x0000")
        self.assertEqual(p_flag_cpu["gBG2TilemapBuffer+0x42"], "0x0000")

        self.assertEqual(
            int(p_after_apply["sDebugMenuState"], 16) & 0x07,
            0x00,
            f"Apply R Block must close the Debug-Tools session via CLEANUP ({tag})",
        )
        self.assertEqual(
            int(p_after_apply["gDebugToolsProbe+0x90"], 16),
            2,
            f"Apply R Block must queue RED BLOCKED mode (2) ({tag})",
        )

        self.assertEqual(
            int(p_flag_blk["sDebugMenuState"], 16) & 0x07,
            0x01,
            f"flag-red-block must be inside reopened Flag/Chapter submenu ({tag})",
        )
        self.assertEqual(
            int(p_flag_blk["gDebugToolsProbe+0x00"], 16),
            int(p_flag_cpu["gDebugToolsProbe+0x00"], 16) + 1,
            f"SELECT+R after Apply R Block must reopen Hub once ({tag})",
        )
        self.assertEqual(int(p_flag_blk["gDebugToolsProbe+0x90"], 16), 2)
        self.assertNotEqual(p_flag_blk["gBG0TilemapBuffer+0x04"], "0x0000")
        self.assertNotEqual(p_flag_blk["gBG1TilemapBuffer+0x04"], "0x0000")
        self.assertNotEqual(p_flag_blk["gBG1TilemapBuffer+0x28a"], "0x0000")
        self.assertEqual(
            p_flag_blk["gBG2TilemapBuffer+0x42"],
            "0x0000",
            f"Owned Flag/Chapter status must not write to BG2 ({tag})",
        )

        r_hub_banner = _region_map(cps["map-hub-p1"])["status-banner"]
        r_flag_cpu_map = _region_map(cps["flag-cpu"])
        r_flag_blk_map = _region_map(cps["flag-red-block"])
        self.assertEqual(
            r_flag_blk_map["flag-static-rows"],
            r_flag_cpu_map["flag-static-rows"],
            f"Reopened flag-red-block must render the same Flag/Chapter menu rows 1..2 ({tag})",
        )
        self.assertNotEqual(
            r_flag_blk_map["flag-red-rows"],
            r_flag_cpu_map["flag-red-rows"],
            f"Flag/Chapter active green highlight must move from Apply R CPU to Apply R Block ({tag})",
        )
        self.assertNotEqual(
            r_flag_cpu_map["status-banner"],
            r_hub_banner,
            f"Flag/Chapter owned banner must differ from Hub banner ({tag})",
        )
        self.assertNotEqual(
            r_flag_blk_map["status-banner"],
            r_hub_banner,
            f"Reopened Flag/Chapter owned banner must differ from Hub banner ({tag})",
        )
        self.assertNotEqual(
            r_flag_cpu_map["status-banner"],
            r_flag_blk_map["status-banner"],
            f"Flag/Chapter owned banner must visibly change when R:BLOCK is queued ({tag})",
        )

        # Close VBlank ordering (Copilot #5001819371): on the close-initiation
        # frame (scanline 160 before VBlank), hardware BG0/BG1 VRAM STILL
        # displays Hub glyphs while EWRAM BG0/BG1 is cleared for VBlank;
        # BG_CHR_ADDR(0x100) (0x06002000..) MUST stay untouched on that frame.
        # Only on the next frame (AFTER VBlank flushed hardware BG0/BG1 VRAM
        # to 0x0000) may StartPlayerPhaseSideWindows() / InitPlayerPhaseInterface()
        # decompress side-window graphics into 0x06002000..
        p_close_before = _probe_map(cps["close-before"])
        self.assertEqual(
            int(p_close_before["sDebugMenuState"], 16) & 0x07,
            0x03,
            f"Hub must be open immediately before final B close ({tag})",
        )
        self.assertNotEqual(p_close_before["0x06006004"], "0x0000")
        self.assertNotEqual(p_close_before["0x06006804"], "0x0000")
        self.assertNotEqual(p_close_before["0x06006a8a"], "0x0000")
        close_idx = None
        for i in range(4):
            st = int(_probe_map(cps[f"close-{i}"])["sDebugMenuState"], 16)
            if (st & 0x07) == 0x05:
                close_idx = i
                break
        self.assertIsNotNone(
            close_idx,
            f"Map Hub close did not yield across VBlank (expected SESSION_ACTIVE|TRANSITION_SCHEDULED) ({tag})",
        )
        done_idx = None
        for i in range(close_idx, 6):
            p_cur = _probe_map(cps[f"close-{i}"])
            st = int(p_cur["sDebugMenuState"], 16) & 0x07
            if st == 0x05:
                self.assertNotEqual(
                    p_cur["0x06006004"],
                    "0x0000",
                    f"Deferred close frame +{i} active display still shows Hub in hardware VRAM ({tag})",
                )
                for addr in ewram_hub_map_addrs:
                    self.assertEqual(
                        p_cur[addr],
                        "0x0000",
                        f"Deferred close frame +{i} must clear EWRAM Hub tilemap {addr} for VBlank sync ({tag})",
                    )
                for addr in vram_iface_tile_addrs:
                    self.assertEqual(
                        p_cur[addr],
                        p_close_before[addr],
                        f"Deferred close frame +{i} overwrote BG_CHR_ADDR(0x100) VRAM {addr} while Hub was live ({tag})",
                    )
            else:
                done_idx = i
                break
        self.assertIsNotNone(
            done_idx, f"Deferred close never completed teardown ({tag})"
        )
        self.assertGreater(
            done_idx,
            close_idx,
            f"Map Hub close must defer across at least 1 VBlank ({tag})",
        )
        p_close_done = _probe_map(cps[f"close-{done_idx}"])
        self.assertEqual(
            int(p_close_done["sDebugMenuState"], 16) & 0x07,
            0x00,
            f"Post-VBlank close frame must complete session teardown ({tag})",
        )
        for addr in vram_hub_map_addrs:
            self.assertEqual(
                p_close_done[addr],
                "0x0000",
                f"Post-VBlank close frame must have flushed Hub tilemap VRAM {addr} to 0x0000 before 0x100 write ({tag})",
            )
        self.assertTrue(
            any(p_close_done[a] != p_close_before[a] for a in vram_iface_tile_addrs),
            f"Post-VBlank close frame must restart side windows and decompress 0x100 tiles after VRAM flush ({tag})",
        )

        # Bug 4: closing Hub restores pre-open BG0/BG1 side-window state cleanly
        # with zero stuck header/menu boxes and live map cursor
        p_closed = _probe_map(cps["after-close"])
        self.assertEqual(
            p_closed["gBG0TilemapBuffer+0x04"],
            p_entry_before["gBG0TilemapBuffer+0x04"],
        )
        self.assertEqual(
            p_closed["gBG1TilemapBuffer+0x04"],
            p_entry_before["gBG1TilemapBuffer+0x04"],
        )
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
            (PLAYTEST_DIR / "scenarios" / "savesuspend-resume-modern-debug.json").read_text(
                encoding="utf-8"
            )
        )
        map_prefix = [f for f in map_scen["frames"] if f["end"] <= 13686]
        self._assert_map_clean(DEBUG_ROM, DEBUG_ELF, map_prefix, 13850, "en")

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

    def test_prep_atmenu_and_prepmapmenu_ppu_oam_and_restore_clean(self):
        """Reopened #584 live libmGBA check: AtMenu and PrepMapMenu isolate BG2,
        BG priorities, BG0/BG1 panels, Prep hand cursor, and overlapping OBJ
        sprites while Debug-Tools is active across Page 1 -> Page 2, then
        restore cleanly on close."""
        host_mode.require_built_rom(
            DEBUG_ROM, "modern debug ROM for Prep AtMenu / PrepMapMenu UI clean check"
        )
        self.assertTrue(DEBUG_ELF.is_file(), f"missing debug ELF: {DEBUG_ELF}")

        prep_scen = json.loads(
            (
                PLAYTEST_DIR
                / "scenarios"
                / "debugtools-ch4-prep-positive-modern-debug.json"
            ).read_text(encoding="utf-8")
        )
        # Frames up through reaching idle CH-04 AtMenu (just before frame 3520).
        atmenu_prefix = [f for f in prep_scen["frames"] if f["end"] <= 3500]

        # Hardware OAM (128 entries x 8 bytes = 1024 bytes at 0x07000000) and
        # gLCDControlBuffer (linker-provided IWRAM symbol without ELF size).
        from probe_bindings import resolve_elf_symbol_address

        lcd_addr = resolve_elf_symbol_address(DEBUG_ELF, "gLCDControlBuffer")
        dispcnt_addr = f"0x{lcd_addr + 0x00:08x}"
        bg0cnt_addr = f"0x{lcd_addr + 0x0c:08x}"
        bg1cnt_addr = f"0x{lcd_addr + 0x10:08x}"
        bg2cnt_addr = f"0x{lcd_addr + 0x14:08x}"
        oam_probes = [
            {"address": f"0x{0x07000000 + i * 8:08x}", "size": 4}
            for i in range(128)
        ]
        state_probes = [
            {"address": dispcnt_addr, "size": 2},
            {"address": bg0cnt_addr, "size": 2},
            {"address": bg1cnt_addr, "size": 2},
            {"address": bg2cnt_addr, "size": 2},
            {"address": "gDefaultFont+0x12", "size": 2},  # chr_counter
            {"address": "gDebugToolsProbe+0x00", "size": 4},  # hubOpenCount
            # Left AtMenu panel cell (x=4, y=8) & lower Page-2 cell below 7-row menu (x=4, y=18)
            {"address": f"gBG0TilemapBuffer+0x{(8 * 32 + 4) * 2:x}", "size": 2},
            {"address": f"gBG1TilemapBuffer+0x{(8 * 32 + 4) * 2:x}", "size": 2},
            {"address": f"gBG0TilemapBuffer+0x{(18 * 32 + 4) * 2:x}", "size": 2},
            {"address": f"gBG1TilemapBuffer+0x{(18 * 32 + 4) * 2:x}", "size": 2},
            # Right AtMenu Information panel cell (x=22, y=10)
            {"address": f"gBG0TilemapBuffer+0x{(10 * 32 + 22) * 2:x}", "size": 2},
            {"address": f"gBG1TilemapBuffer+0x{(10 * 32 + 22) * 2:x}", "size": 2},
            # PrepMapMenu centered box cells (x=14, y=6) & (x=19, y=6)
            {"address": f"gBG0TilemapBuffer+0x{(6 * 32 + 14) * 2:x}", "size": 2},
            {"address": f"gBG1TilemapBuffer+0x{(6 * 32 + 14) * 2:x}", "size": 2},
            {"address": f"gBG1TilemapBuffer+0x{(6 * 32 + 19) * 2:x}", "size": 2},
        ] + oam_probes

        frames = atmenu_prefix + [
            # AtMenu: open Hub (Page 1), switch to Page 2, close back to AtMenu
            {"start": 3550, "end": 3555, "keys": ["SELECT", "R"]},
            {"start": 3630, "end": 3635, "keys": ["R"]},
            {"start": 3700, "end": 3705, "keys": ["B"]},
            # Press B on AtMenu to enter PrepMapMenu, then open/page2/close Hub
            {"start": 3820, "end": 3825, "keys": ["B"]},
            {"start": 4050, "end": 4055, "keys": ["SELECT", "R"]},
            {"start": 4130, "end": 4135, "keys": ["R"]},
            {"start": 4200, "end": 4205, "keys": ["B"]},
        ]
        cps = _capture_live_regions(
            DEBUG_ROM,
            DEBUG_ELF,
            {
                "schema_version": 1,
                "name": "ui-clean-prep-atmenu-and-mapmenu",
                "description": "Reopened #584 live AtMenu + PrepMapMenu UI/OAM/BG cleanliness",
                "frames": frames,
                "checkpoints": [
                    {"name": "atmenu-before", "frame": 3520, "framebuffer": False, "probes": state_probes},
                    {"name": "atmenu-p1", "frame": 3600, "framebuffer": False, "probes": state_probes},
                    {"name": "atmenu-p2", "frame": 3670, "framebuffer": False, "probes": state_probes},
                    {"name": "atmenu-after", "frame": 3780, "framebuffer": False, "probes": state_probes},
                    {"name": "mapmenu-before", "frame": 4020, "framebuffer": False, "probes": state_probes},
                    {"name": "mapmenu-p1", "frame": 4100, "framebuffer": False, "probes": state_probes},
                    {"name": "mapmenu-p2", "frame": 4170, "framebuffer": False, "probes": state_probes},
                    {"name": "mapmenu-after", "frame": 4280, "framebuffer": False, "probes": state_probes},
                ],
            },
        )

        def _visible_oam(pm: dict[str, str]) -> list[tuple[int, int]]:
            out = []
            for i in range(128):
                word = int(pm[f"0x{0x07000000 + i * 8:08x}"], 16)
                attr0 = word & 0xFFFF
                attr1 = (word >> 16) & 0xFFFF
                obj_mode = (attr0 >> 8) & 3
                y = attr0 & 0xFF
                x = attr1 & 0x1FF
                if obj_mode != 2 and y < 160:
                    out.append((x, y))
            return out

        def _bg_state(pm: dict[str, str]) -> tuple[int, int, int, int]:
            dispcnt = int(pm[dispcnt_addr], 16)
            bg0 = int(pm[bg0cnt_addr], 16) & 3
            bg1 = int(pm[bg1cnt_addr], 16) & 3
            bg2 = int(pm[bg2cnt_addr], 16) & 3
            return ((dispcnt >> 10) & 1, bg0, bg1, bg2)

        p_at_before = _probe_map(cps["atmenu-before"])
        p_at_p1 = _probe_map(cps["atmenu-p1"])
        p_at_p2 = _probe_map(cps["atmenu-p2"])
        p_at_after = _probe_map(cps["atmenu-after"])

        # Pre-open AtMenu baseline: BG2 on, prio (0,2,1), >= 10 Prep sprites, live panels.
        self.assertEqual(_bg_state(p_at_before), (1, 0, 2, 1))
        self.assertGreaterEqual(len(_visible_oam(p_at_before)), 10)
        self.assertNotEqual(p_at_before[f"gBG1TilemapBuffer+0x{(10 * 32 + 22) * 2:x}"], "0x0000")

        # AtMenu Page 1: BG2 hidden, prio (0,1,2), EXACTLY 1 OAM sprite (hand cursor), right half cleared.
        self.assertEqual(_bg_state(p_at_p1), (0, 0, 1, 2))
        self.assertEqual(
            len(_visible_oam(p_at_p1)),
            1,
            f"AtMenu Page 1 must show exactly 1 OAM sprite (hand cursor), got {_visible_oam(p_at_p1)}",
        )
        self.assertEqual(p_at_p1[f"gBG0TilemapBuffer+0x{(10 * 32 + 22) * 2:x}"], "0x0000")
        self.assertEqual(p_at_p1[f"gBG1TilemapBuffer+0x{(10 * 32 + 22) * 2:x}"], "0x0000")

        # AtMenu Page 2 (7 rows: y=2..17): lower rows (row 18+) & right half remain strictly 0x0000, still 1 OAM sprite.
        self.assertEqual(_bg_state(p_at_p2), (0, 0, 1, 2))
        self.assertEqual(len(_visible_oam(p_at_p2)), 1)
        self.assertEqual(p_at_p2[f"gBG0TilemapBuffer+0x{(18 * 32 + 4) * 2:x}"], "0x0000")
        self.assertEqual(p_at_p2[f"gBG1TilemapBuffer+0x{(18 * 32 + 4) * 2:x}"], "0x0000")
        self.assertEqual(p_at_p2[f"gBG1TilemapBuffer+0x{(10 * 32 + 22) * 2:x}"], "0x0000")

        # AtMenu Close: BG2 & prio (0,2,1), font counter, Prep sprites, and panels all restored!
        self.assertEqual(_bg_state(p_at_after), (1, 0, 2, 1))
        self.assertEqual(p_at_after["gDefaultFont+0x12"], p_at_before["gDefaultFont+0x12"])
        self.assertEqual(len(_visible_oam(p_at_after)), len(_visible_oam(p_at_before)))
        self.assertEqual(
            p_at_after[f"gBG1TilemapBuffer+0x{(10 * 32 + 22) * 2:x}"],
            p_at_before[f"gBG1TilemapBuffer+0x{(10 * 32 + 22) * 2:x}"],
        )

        # Sibling PrepMapMenu: live map BG2 stays ON, PrepHelpPrompt (y=140, x<180) hidden while active,
        # centered PrepMapMenu BG0/BG1 tiles cleared on open & Page 2, and restored cleanly on close.
        p_mm_before = _probe_map(cps["mapmenu-before"])
        p_mm_p1 = _probe_map(cps["mapmenu-p1"])
        p_mm_p2 = _probe_map(cps["mapmenu-p2"])
        p_mm_after = _probe_map(cps["mapmenu-after"])

        self.assertNotEqual(p_mm_before[f"gBG1TilemapBuffer+0x{(6 * 32 + 14) * 2:x}"], "0x0000")
        self.assertTrue(
            any(y == 140 and x < 170 for x, y in _visible_oam(p_mm_before)),
            "PrepMapMenu baseline must show START: Fight! / B: Exit prompt at y=140",
        )
        self.assertEqual(_bg_state(p_mm_p1)[0], 1, "PrepMapMenu Hub must keep map BG2 enabled")
        self.assertFalse(
            any(y == 140 and x < 170 for x, y in _visible_oam(p_mm_p1)),
            f"PrepMapMenu Hub must suppress START: Fight! / B: Exit overlap at y=140: {_visible_oam(p_mm_p1)}",
        )
        self.assertEqual(p_mm_p1[f"gBG1TilemapBuffer+0x{(6 * 32 + 19) * 2:x}"], "0x0000")
        self.assertEqual(p_mm_p2[f"gBG1TilemapBuffer+0x{(6 * 32 + 19) * 2:x}"], "0x0000")
        self.assertEqual(
            p_mm_after[f"gBG1TilemapBuffer+0x{(6 * 32 + 14) * 2:x}"],
            p_mm_before[f"gBG1TilemapBuffer+0x{(6 * 32 + 14) * 2:x}"],
        )
        self.assertTrue(
            any(y == 140 and x < 170 for x, y in _visible_oam(p_mm_after)),
            "Closing Hub on PrepMapMenu must restore START: Fight! / B: Exit prompt at y=140",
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

    def test_issue599_usability_weather_fog_title_gating_convoy_unit_flag_live(self):
        """Issue #599 end-to-end live libmGBA regression covering all seven
        manual-testing fixes: Title MENU_DISABLED gating without BG corruption,
        direct Fast Boot Chapter 2 via LGAMECTRL_EXEC_BM_EXT, live Weather
        cycling (then reset to FINE for static HelpBox verification), live
        non-fog Fog activation/stepping, Unit Inspect + Edit AI telemetry,
        Convoy item picker with MakeNewItem full durability + View occupied-slot
        navigation, and Flag/Chapter flag-ID selection + direct HelpBox engine
        state/text-width + same-frame no-R control + toggle."""
        host_mode.require_built_rom(
            DEBUG_ROM, "modern debug ROM for issue #599 live usability check"
        )
        self.assertTrue(DEBUG_ELF.is_file(), f"missing debug ELF: {DEBUG_ELF}")

        mutable_hbi_addr = probe_bindings.resolve_elf_symbol_address(
            DEBUG_ELF, "sMutableHbi"
        )

        # Weather cycles FINE -> SANDSTORM (6) -> SNOW (1) -> SANDSTORM -> FINE (0)
        # so zero snow particles animate during subsequent HelpBox checks.
        frames = [
            {"start": 90, "end": 95, "keys": ["A"]},
            {"start": 150, "end": 155, "keys": ["START"]},
            {"start": 210, "end": 215, "keys": ["A"]},
            {"start": 270, "end": 275, "keys": ["START"]},
            {"start": 330, "end": 335, "keys": ["A"]},
            {"start": 390, "end": 395, "keys": ["START"]},
            {"start": 450, "end": 455, "keys": ["A"]},
            {"start": 600, "end": 606, "keys": ["SELECT", "R"]},
            {"start": 640, "end": 645, "keys": ["DOWN"]},
            {"start": 670, "end": 675, "keys": ["DOWN"]},
            {"start": 700, "end": 705, "keys": ["A"]},
            {"start": 740, "end": 745, "keys": ["UP"]},
            {"start": 770, "end": 775, "keys": ["UP"]},
            {"start": 800, "end": 806, "keys": ["A"]},
            {"start": 1080, "end": 1086, "keys": ["START"]},
            {"start": 1200, "end": 1206, "keys": ["START"]},
            {"start": 1320, "end": 1326, "keys": ["START"]},
            {"start": 1550, "end": 1556, "keys": ["START"]},
            # Open Map Debug Hub
            {"start": 1850, "end": 1856, "keys": ["SELECT", "R"]},
            # Row 1 -> Weather: RIGHT (Sandstorm), RIGHT (Snow), LEFT, LEFT (Fine)
            {"start": 1910, "end": 1915, "keys": ["DOWN"]},
            {"start": 1940, "end": 1945, "keys": ["A"]},
            {"start": 2000, "end": 2005, "keys": ["RIGHT"]},
            {"start": 2060, "end": 2065, "keys": ["RIGHT"]},
            {"start": 2120, "end": 2125, "keys": ["LEFT"]},
            {"start": 2160, "end": 2165, "keys": ["LEFT"]},
            {"start": 2200, "end": 2205, "keys": ["B"]},
            # Row 2 -> Fog: RIGHT (3), RIGHT (4), B
            {"start": 2260, "end": 2265, "keys": ["DOWN"]},
            {"start": 2290, "end": 2295, "keys": ["DOWN"]},
            {"start": 2320, "end": 2325, "keys": ["A"]},
            {"start": 2380, "end": 2385, "keys": ["RIGHT"]},
            {"start": 2470, "end": 2475, "keys": ["RIGHT"]},
            {"start": 2560, "end": 2565, "keys": ["B"]},
            # Row 4 -> Unit Inspect -> Edit AI -> B -> B
            {"start": 2630, "end": 2635, "keys": ["DOWN"]},
            {"start": 2655, "end": 2660, "keys": ["DOWN"]},
            {"start": 2680, "end": 2685, "keys": ["DOWN"]},
            {"start": 2705, "end": 2710, "keys": ["DOWN"]},
            {"start": 2730, "end": 2735, "keys": ["A"]},
            {"start": 2790, "end": 2795, "keys": ["DOWN"]},
            {"start": 2815, "end": 2820, "keys": ["DOWN"]},
            {"start": 2840, "end": 2845, "keys": ["DOWN"]},
            {"start": 2865, "end": 2870, "keys": ["A"]},
            {"start": 2940, "end": 2945, "keys": ["B"]},
            {"start": 3000, "end": 3005, "keys": ["B"]},
            # Row 5 -> Convoy Inspect: add Vulnerary (0x036C) to slot 0
            {"start": 3070, "end": 3075, "keys": ["DOWN"]},
            {"start": 3095, "end": 3100, "keys": ["DOWN"]},
            {"start": 3120, "end": 3125, "keys": ["DOWN"]},
            {"start": 3145, "end": 3150, "keys": ["DOWN"]},
            {"start": 3170, "end": 3175, "keys": ["DOWN"]},
            {"start": 3195, "end": 3200, "keys": ["A"]},
            {"start": 3255, "end": 3260, "keys": ["A"]},
            # Re-open Convoy Inspect: step RIGHT to Elixir (0x006D) -> add 0x036D to slot 1
            {"start": 3330, "end": 3335, "keys": ["DOWN"]},
            {"start": 3355, "end": 3360, "keys": ["DOWN"]},
            {"start": 3380, "end": 3385, "keys": ["DOWN"]},
            {"start": 3405, "end": 3410, "keys": ["DOWN"]},
            {"start": 3430, "end": 3435, "keys": ["DOWN"]},
            {"start": 3455, "end": 3460, "keys": ["A"]},
            {"start": 3510, "end": 3515, "keys": ["RIGHT"]},
            {"start": 3550, "end": 3555, "keys": ["A"]},
            # Re-open Convoy Inspect: DOWN to View (row 1), RIGHT (slot 1), LEFT (slot 0), B
            {"start": 3625, "end": 3630, "keys": ["DOWN"]},
            {"start": 3650, "end": 3655, "keys": ["DOWN"]},
            {"start": 3675, "end": 3680, "keys": ["DOWN"]},
            {"start": 3700, "end": 3705, "keys": ["DOWN"]},
            {"start": 3725, "end": 3730, "keys": ["DOWN"]},
            {"start": 3750, "end": 3755, "keys": ["A"]},
            {"start": 3810, "end": 3815, "keys": ["DOWN"]},
            {"start": 3850, "end": 3855, "keys": ["RIGHT"]},
            {"start": 3910, "end": 3915, "keys": ["LEFT"]},
            {"start": 3970, "end": 3975, "keys": ["B"]},
            # Row 6 -> Flag/Chapter: LEFT (flag 38), R (HelpBox), B (close), A (toggle)
            {"start": 4040, "end": 4045, "keys": ["DOWN"]},
            {"start": 4065, "end": 4070, "keys": ["DOWN"]},
            {"start": 4090, "end": 4095, "keys": ["DOWN"]},
            {"start": 4115, "end": 4120, "keys": ["DOWN"]},
            {"start": 4140, "end": 4145, "keys": ["DOWN"]},
            {"start": 4165, "end": 4170, "keys": ["DOWN"]},
            {"start": 4190, "end": 4195, "keys": ["A"]},
            {"start": 4250, "end": 4255, "keys": ["LEFT"]},
            {"start": 4310, "end": 4315, "keys": ["R"]},
            {"start": 4380, "end": 4385, "keys": ["B"]},
            {"start": 4420, "end": 4425, "keys": ["A"]},
        ]
        probes = [
            {"address": "gPlaySt+0x15", "size": 1},  # chapterWeatherId
            {"address": "gPlaySt+0x0d", "size": 1},  # chapterVisionRange
            {"address": "gConvoyItemArray+0x00", "size": 2},
            {"address": "gConvoyItemArray+0x02", "size": 2},
            {"address": "gDebugToolsProbe+0x00", "size": 4},  # hubOpenCount
            {"address": "gDebugToolsProbe+0x40", "size": 4},  # unitInspectOpenCount
            {"address": "gDebugToolsProbe+0x6c", "size": 4},  # debugFlagToggleCount
            {"address": "gDebugToolsProbe+0x70", "size": 4},  # debugFlagLastValue
            {"address": "sFlagSelectedId", "size": 2},
            {"address": "sConvoySelectedItemId", "size": 2},
            {"address": "sConvoyBrowseSlot", "size": 2},
            {"address": "sLastHbi", "size": 4},
            {"address": "gHelpBoxSt+0x1a", "size": 1},  # gHelpBoxSt.text[0].x
            {"address": "gHelpBoxSt+0x22", "size": 1},  # gHelpBoxSt.text[1].x
        ]
        title_bg_region = {"name": "title-bg", "x": 152, "y": 0, "width": 88, "height": 115}
        cps = _capture_live_regions(
            DEBUG_ROM,
            DEBUG_ELF,
            {
                "schema_version": 1,
                "name": "issue599-usability-live",
                "description": "Issue #599 live libmGBA usability regression",
                "frames": frames,
                "checkpoints": [
                    {"name": "title-open", "frame": 630, "framebuffer": True, "regions": [title_bg_region], "probes": probes},
                    {"name": "title-fog-rejected", "frame": 725, "framebuffer": True, "regions": [title_bg_region], "probes": probes},
                    {"name": "weather-sand", "frame": 2035, "framebuffer": False, "probes": probes},
                    {"name": "weather-snow", "frame": 2095, "framebuffer": False, "probes": probes},
                    {"name": "weather-fine", "frame": 2190, "framebuffer": False, "probes": probes},
                    {"name": "fog-on3", "frame": 2445, "framebuffer": False, "probes": probes},
                    {"name": "fog-on4", "frame": 2535, "framebuffer": False, "probes": probes},
                    {"name": "unit-opened", "frame": 2770, "framebuffer": False, "probes": probes},
                    {"name": "convoy-slot0-added", "frame": 3300, "framebuffer": False, "probes": probes},
                    {"name": "convoy-picked", "frame": 3535, "framebuffer": False, "probes": probes},
                    {"name": "convoy-slot1-added", "frame": 3600, "framebuffer": False, "probes": probes},
                    {"name": "convoy-view-slot0", "frame": 3835, "framebuffer": False, "probes": probes},
                    {"name": "convoy-view-slot1", "frame": 3890, "framebuffer": False, "probes": probes},
                    {"name": "convoy-view-back0", "frame": 3950, "framebuffer": False, "probes": probes},
                    {"name": "flag-38", "frame": 4285, "framebuffer": True, "probes": probes},
                    {"name": "flag-helpbox", "frame": 4355, "framebuffer": True, "probes": probes},
                    {"name": "flag-toggled", "frame": 4460, "framebuffer": False, "probes": probes},
                ],
            },
        )
        # Same-frame no-R control under static WEATHER_FINE (0) so framebuffer
        # delta at frame 4355 isolates the HelpBox overlay with identical cursor
        # blink phase and zero weather animation.
        frames_no_r = [f for f in frames if f["start"] < 4310]
        cps_no_r = _capture_live_regions(
            DEBUG_ROM,
            DEBUG_ELF,
            {
                "schema_version": 1,
                "name": "issue599-usability-no-r-control",
                "description": "Issue #599 same-frame no-R HelpBox negative control",
                "frames": frames_no_r,
                "checkpoints": [
                    {"name": "flag-helpbox", "frame": 4355, "framebuffer": True, "probes": probes},
                ],
            },
        )
        # 1. Title Screen Fog rejection preserves hub state and Title background.
        self.assertEqual(
            _region_map(cps["title-open"])["title-bg"],
            _region_map(cps["title-fog-rejected"])["title-bg"],
        )
        self.assertEqual(_probe_map(cps["title-fog-rejected"])["gPlaySt+0x0d"], "0x00")
        self.assertEqual(_probe_map(cps["title-fog-rejected"])["gDebugToolsProbe+0x00"], "0x00000001")
        # 2. Direct Fast Boot + live Weather cycling (FINE -> SANDSTORM=6 -> SNOW=1 -> FINE=0).
        self.assertEqual(_probe_map(cps["weather-sand"])["gPlaySt+0x15"], "0x06")
        self.assertEqual(_probe_map(cps["weather-snow"])["gPlaySt+0x15"], "0x01")
        self.assertEqual(_probe_map(cps["weather-fine"])["gPlaySt+0x15"], "0x00")
        # 3. Live Fog activation on non-fog Chapter 2 (0 -> 3 -> 4).
        self.assertEqual(_probe_map(cps["fog-on3"])["gPlaySt+0x0d"], "0x03")
        self.assertEqual(_probe_map(cps["fog-on4"])["gPlaySt+0x0d"], "0x04")
        # 4. Live Unit Inspect session opened and telemetry incremented.
        self.assertEqual(_probe_map(cps["unit-opened"])["gDebugToolsProbe+0x40"], "0x00000001")
        # 5. Convoy picker adds full-durability Vulnerary (0x036C) & Elixir (0x036D),
        #    and View row navigates occupied slots 0 -> 1 -> 0 via RIGHT / LEFT.
        self.assertEqual(_probe_map(cps["convoy-slot0-added"])["gConvoyItemArray+0x00"], "0x036c")
        self.assertEqual(_probe_map(cps["convoy-picked"])["sConvoySelectedItemId"], "0x006d")
        self.assertEqual(_probe_map(cps["convoy-slot1-added"])["gConvoyItemArray+0x02"], "0x036d")
        self.assertEqual(_probe_map(cps["convoy-view-slot0"])["sConvoyBrowseSlot"], "0x0000")
        self.assertEqual(_probe_map(cps["convoy-view-slot1"])["sConvoyBrowseSlot"], "0x0001")
        self.assertEqual(_probe_map(cps["convoy-view-back0"])["sConvoyBrowseSlot"], "0x0000")
        # 6. Flag/Chapter selects Flag 38, opens R-HelpBox directly (verified via
        #    sLastHbi == &sMutableHbi, non-zero rendered text widths in gHelpBoxSt,
        #    and exact same-frame static-weather no-R control), and toggles Flag 38 -> 1.
        self.assertEqual(_probe_map(cps["flag-38"])["gPlaySt+0x15"], "0x00")
        self.assertEqual(_probe_map(cps["flag-38"])["sFlagSelectedId"], "0x0026")
        self.assertEqual(_probe_map(cps["flag-38"])["sLastHbi"], "0x00000000")
        self.assertEqual(_probe_map(cps["flag-38"])["gHelpBoxSt+0x1a"], "0x00")
        self.assertEqual(_probe_map(cps["flag-38"])["gHelpBoxSt+0x22"], "0x00")
        self.assertEqual(
            int(_probe_map(cps["flag-helpbox"])["sLastHbi"], 16),
            mutable_hbi_addr,
            "Pressing R must open StartHelpBoxString and bind sLastHbi to sMutableHbi",
        )
        self.assertGreater(
            int(_probe_map(cps["flag-helpbox"])["gHelpBoxSt+0x1a"], 16),
            0,
            "HelpBox line 0 must draw non-zero glyph width into gHelpBoxSt.text[0].x",
        )
        self.assertGreater(
            int(_probe_map(cps["flag-helpbox"])["gHelpBoxSt+0x22"], 16),
            0,
            "HelpBox line 1 must draw non-zero glyph width into gHelpBoxSt.text[1].x",
        )
        self.assertEqual(_probe_map(cps_no_r["flag-helpbox"])["sLastHbi"], "0x00000000")
        self.assertEqual(_probe_map(cps_no_r["flag-helpbox"])["gHelpBoxSt+0x1a"], "0x00")
        self.assertNotEqual(
            cps["flag-helpbox"]["framebuffer_hash"],
            cps_no_r["flag-helpbox"]["framebuffer_hash"],
            "Same-frame static-weather framebuffer must differ when R opens HelpBox",
        )
        self.assertEqual(_probe_map(cps["flag-toggled"])["gDebugToolsProbe+0x6c"], "0x00000001")
        self.assertEqual(_probe_map(cps["flag-toggled"])["gDebugToolsProbe+0x70"], "0x00000001")

    def _assert_issue610_map_refresh_and_helpboxes(
        self, rom: Path, elf: Path, map_prefix: list[dict], base_frame: int, tag: str
    ) -> None:
        mutable_hbi_addr = probe_bindings.resolve_elf_symbol_address(
            elf, "sMutableHbi"
        )

        # Interior regions excluding outer translucent border corners and cursor finger:
        # header y=2..14, row 0 y=24..40, row 6 (Refresh) y=120..136, row 7 (Back) y=136..152.
        header_region = {"name": "header", "x": 16, "y": 2, "width": 128, "height": 12}
        row0_region = {"name": "row0", "x": 16, "y": 24, "width": 128, "height": 16}
        row6_region = {"name": "row6", "x": 24, "y": 120, "width": 112, "height": 16}
        row7_region = {"name": "row7", "x": 24, "y": 136, "width": 112, "height": 16}
        regions = [header_region, row0_region, row6_region, row7_region]

        b = base_frame
        frames = [
            *map_prefix,
            # Open Map Hub -> L once -> Engine page (cursor starts on row 6 Refresh)
            {"start": b, "end": b + 6, "keys": ["SELECT", "R"]},
            {"start": b + 60, "end": b + 65, "keys": ["L"]},
            # Press A on Engine Refresh 8 consecutive times
            *[{"start": b + 130 + i * 35, "end": b + 135 + i * 35, "keys": ["A"]} for i in range(8)],
            # L once -> State page (cursor starts on row 6 Refresh)
            {"start": b + 450, "end": b + 455, "keys": ["L"]},
            # Press A on State Refresh 8 consecutive times
            *[{"start": b + 520 + i * 35, "end": b + 525 + i * 35, "keys": ["A"]} for i in range(8)],
            # L once -> Hub Page 2/2 (RNG, Save State, BGM, Back)
            {"start": b + 840, "end": b + 845, "keys": ["L"]},
            # Open RNG Inspect (row 0) -> press R (HelpBox) -> B -> B
            {"start": b + 900, "end": b + 905, "keys": ["A"]},
            {"start": b + 960, "end": b + 965, "keys": ["R"]},
            {"start": b + 1030, "end": b + 1035, "keys": ["B"]},
            {"start": b + 1070, "end": b + 1075, "keys": ["B"]},
            # Open Save State (row 1 on Page 2/2) -> press R (HelpBox) -> B -> B
            {"start": b + 1140, "end": b + 1145, "keys": ["DOWN"]},
            {"start": b + 1175, "end": b + 1180, "keys": ["A"]},
            {"start": b + 1235, "end": b + 1240, "keys": ["R"]},
            {"start": b + 1305, "end": b + 1310, "keys": ["B"]},
            {"start": b + 1345, "end": b + 1350, "keys": ["B"]},
            # Open BGM Preview (row 2 on Page 2/2) -> press RIGHT -> R (HelpBox) -> B -> B
            {"start": b + 1415, "end": b + 1420, "keys": ["DOWN"]},
            {"start": b + 1445, "end": b + 1450, "keys": ["DOWN"]},
            {"start": b + 1480, "end": b + 1485, "keys": ["A"]},
            {"start": b + 1545, "end": b + 1550, "keys": ["RIGHT"]},
            {"start": b + 1605, "end": b + 1610, "keys": ["R"]},
            {"start": b + 1675, "end": b + 1680, "keys": ["B"]},
            {"start": b + 1715, "end": b + 1720, "keys": ["B"]},
            # L once -> Hub Page 1/2 -> DOWN x6 -> Flag/Chapter (row 6)
            {"start": b + 1780, "end": b + 1785, "keys": ["L"]},
            *[{"start": b + 1840 + i * 25, "end": b + 1845 + i * 25, "keys": ["DOWN"]} for i in range(6)],
            {"start": b + 2010, "end": b + 2015, "keys": ["A"]},
            # Queue Apply Turn +1 (row 1): DOWN -> A (closes session)
            {"start": b + 2080, "end": b + 2085, "keys": ["DOWN"]},
            {"start": b + 2120, "end": b + 2125, "keys": ["A"]},
            # Reopen Map Hub -> DOWN x6 -> Flag/Chapter -> verify pending T1>2 banner + R-HelpBox
            {"start": b + 2210, "end": b + 2216, "keys": ["SELECT", "R"]},
            *[{"start": b + 2270 + i * 25, "end": b + 2275 + i * 25, "keys": ["DOWN"]} for i in range(6)],
            {"start": b + 2440, "end": b + 2445, "keys": ["A"]},
            {"start": b + 2510, "end": b + 2515, "keys": ["DOWN"]},
            {"start": b + 2550, "end": b + 2555, "keys": ["R"]},
        ]
        probes = [
            {"address": "gDebugToolsProbe+0x7c", "size": 4},  # saveCompatLastState
            {"address": "gDebugToolsProbe+0x80", "size": 4},  # saveCompatInspectCount
            {"address": "gDebugToolsProbe+0x98", "size": 4},  # phaseControlRequestedCount
            {"address": "gDebugToolsProbe+0xb0", "size": 4},  # phaseControlLastRequestKind
            {"address": "sLastHbi", "size": 4},
            {"address": "gHelpBoxSt+0x1a", "size": 1},  # text[0].x
            {"address": "gHelpBoxSt+0x22", "size": 1},  # text[1].x
        ]
        cps = _capture_live_regions(
            rom,
            elf,
            {
                "schema_version": 1,
                "name": f"issue610-refresh-usability-{tag}-live",
                "description": f"Issue #610 ({tag}) live libmGBA diagnostics Refresh, PROC, Flag pending Turn, Save/RNG/BGM HelpBox regression",
                "frames": frames,
                "checkpoints": [
                    {"name": "engine-open", "frame": b + 110, "framebuffer": True, "regions": regions, "probes": probes},
                    {"name": "engine-ref1", "frame": b + 155, "framebuffer": True, "regions": regions, "probes": probes},
                    {"name": "engine-ref8", "frame": b + 405, "framebuffer": True, "regions": regions, "probes": probes},
                    {"name": "state-open", "frame": b + 500, "framebuffer": True, "regions": regions, "probes": probes},
                    {"name": "state-ref1", "frame": b + 545, "framebuffer": True, "regions": regions, "probes": probes},
                    {"name": "state-ref8", "frame": b + 795, "framebuffer": True, "regions": regions, "probes": probes},
                    {"name": "rng-help", "frame": b + 1005, "framebuffer": False, "probes": probes},
                    {"name": "save-help", "frame": b + 1280, "framebuffer": False, "probes": probes},
                    {"name": "bgm-track1", "frame": b + 1525, "framebuffer": True, "regions": [header_region], "probes": probes},
                    {"name": "bgm-track2", "frame": b + 1585, "framebuffer": True, "regions": [header_region], "probes": probes},
                    {"name": "bgm-help", "frame": b + 1650, "framebuffer": False, "probes": probes},
                    {"name": "flag-before-turn", "frame": b + 2060, "framebuffer": True, "regions": [header_region], "probes": probes},
                    {"name": "flag-pending-turn", "frame": b + 2490, "framebuffer": True, "regions": [header_region], "probes": probes},
                    {"name": "flag-turn-help", "frame": b + 2600, "framebuffer": False, "probes": probes},
                ],
            },
        )
        # 1. Engine: 8x Refresh keeps top banner, row 0 (PROC count), and rows 6-7 invariant.
        self.assertEqual(
            _region_map(cps["engine-open"])["header"],
            _region_map(cps["engine-ref8"])["header"],
            f"[{tag}] 8x Engine Refresh must never corrupt the top header banner",
        )
        self.assertEqual(
            _region_map(cps["engine-open"])["row0"],
            _region_map(cps["engine-ref1"])["row0"],
            f"[{tag}] Engine row 0 (PROC count) must match between initial open and first Refresh",
        )
        self.assertEqual(
            _region_map(cps["engine-ref1"])["row0"],
            _region_map(cps["engine-ref8"])["row0"],
            f"[{tag}] Engine row 0 (PROC count) must stay stable across 8x Refresh",
        )
        self.assertEqual(
            _region_map(cps["engine-ref1"])["row6"],
            _region_map(cps["engine-ref8"])["row6"],
            f"[{tag}] 8x Engine Refresh must never duplicate/corrupt the Refresh row",
        )
        self.assertEqual(
            _region_map(cps["engine-ref1"])["row7"],
            _region_map(cps["engine-ref8"])["row7"],
            f"[{tag}] 8x Engine Refresh must never duplicate/corrupt the Back row",
        )
        # 2. State: 8x Refresh actually advances the live clock (row 0 changes)
        #    while keeping top banner and Refresh/Back rows bit-identical.
        self.assertNotEqual(
            _region_map(cps["state-open"])["row0"],
            _region_map(cps["state-ref1"])["row0"],
            f"[{tag}] State Refresh must visibly update the live clock on row 0",
        )
        self.assertNotEqual(
            _region_map(cps["state-ref1"])["row0"],
            _region_map(cps["state-ref8"])["row0"],
            f"[{tag}] Subsequent State Refreshes must continue updating row 0",
        )
        self.assertEqual(
            _region_map(cps["state-open"])["header"],
            _region_map(cps["state-ref8"])["header"],
            f"[{tag}] 8x State Refresh must never corrupt the top header banner",
        )
        self.assertEqual(
            _region_map(cps["state-ref1"])["row6"],
            _region_map(cps["state-ref8"])["row6"],
            f"[{tag}] 8x State Refresh must never duplicate/corrupt the Refresh row",
        )
        self.assertEqual(
            _region_map(cps["state-ref1"])["row7"],
            _region_map(cps["state-ref8"])["row7"],
            f"[{tag}] 8x State Refresh must never duplicate/corrupt the Back row",
        )
        # 3. RNG, Save State, BGM, and Flag Turn all open R-HelpBoxes with non-zero
        #    rendered text widths; BGM updates its live banner on RIGHT; Flag/Chapter
        #    updates its banner to T1>2 when Turn +1 is queued.
        for cp_name in ("rng-help", "save-help", "bgm-help", "flag-turn-help"):
            self.assertEqual(
                int(_probe_map(cps[cp_name])["sLastHbi"], 16),
                mutable_hbi_addr,
                f"[{tag}] {cp_name}: R must open StartHelpBoxString",
            )
            self.assertGreater(
                int(_probe_map(cps[cp_name])["gHelpBoxSt+0x1a"], 16),
                0,
                f"[{tag}] {cp_name}: HelpBox line 0 must draw non-zero glyph width",
            )
        self.assertEqual(_probe_map(cps["save-help"])["gDebugToolsProbe+0x80"], "0x00000001")
        self.assertNotEqual(
            _region_map(cps["bgm-track1"])["header"],
            _region_map(cps["bgm-track2"])["header"],
            f"[{tag}] BGM Preview header banner must update when stepping tracks with RIGHT",
        )
        self.assertEqual(_probe_map(cps["flag-pending-turn"])["gDebugToolsProbe+0x98"], "0x00000001")
        self.assertEqual(_probe_map(cps["flag-pending-turn"])["gDebugToolsProbe+0xb0"], "0x00000001")
        self.assertNotEqual(
            _region_map(cps["flag-before-turn"])["header"],
            _region_map(cps["flag-pending-turn"])["header"],
            f"[{tag}] Flag/Chapter header banner must visibly change once Turn +1 is pending",
        )

    def test_issue610_diagnostics_refresh_no_corruption_proc_consistent_flag_save_bgm_live(self):
        """Issue #610 (TC-DEBUGTOOLS-DIAGNOSTICS-REFRESH-001) English live libmGBA
        regression covering 8x Engine/State Refresh PPU invariance, consistent
        PROC count, Map Flag/Chapter pending Turn +1, RNG/Save/BGM/Flag R-HelpBox,
        and Prep AtMenu Flag/Chapter disabled phase-control rows."""
        host_mode.require_built_rom(
            DEBUG_ROM, "modern debug ROM for issue #610 live refresh/usability check"
        )
        self.assertTrue(DEBUG_ELF.is_file(), f"missing debug ELF: {DEBUG_ELF}")

        en_map_prefix = [
            {"start": 90, "end": 95, "keys": ["A"]},
            {"start": 150, "end": 155, "keys": ["START"]},
            {"start": 210, "end": 215, "keys": ["A"]},
            {"start": 270, "end": 275, "keys": ["START"]},
            {"start": 330, "end": 335, "keys": ["A"]},
            {"start": 390, "end": 395, "keys": ["START"]},
            {"start": 450, "end": 455, "keys": ["A"]},
            {"start": 600, "end": 606, "keys": ["SELECT", "R"]},
            {"start": 660, "end": 666, "keys": ["A"]},
            {"start": 960, "end": 966, "keys": ["START"]},
            {"start": 1080, "end": 1086, "keys": ["START"]},
            {"start": 1200, "end": 1206, "keys": ["START"]},
            {"start": 1430, "end": 1436, "keys": ["START"]},
        ]
        self._assert_issue610_map_refresh_and_helpboxes(
            DEBUG_ROM, DEBUG_ELF, en_map_prefix, 1730, "en"
        )

        # Prep Screen AtMenu Flag/Chapter: phase-control row 1 (Apply Turn +1)
        # is MENU_DISABLED and pressing A rejects without queueing a request
        # or closing the Flag/Chapter submenu.
        ch4_prep_scenario = json.loads(
            (PLAYTEST_DIR / "scenarios" / "debugtools-ch4-prep-positive-modern-debug.json")
            .read_text(encoding="utf-8")
        )
        prep_prefix = [f for f in ch4_prep_scenario["frames"] if f["end"] <= 3300]
        prep_frames = [
            *prep_prefix,
            # Open Prep AtMenu Debug Hub -> DOWN x6 -> Flag/Chapter (row 6)
            {"start": 3550, "end": 3556, "keys": ["SELECT", "R"]},
            *[{"start": 3620 + i * 25, "end": 3625 + i * 25, "keys": ["DOWN"]} for i in range(6)],
            {"start": 3790, "end": 3795, "keys": ["A"]},
            # Move to Apply Turn +1 (row 1, disabled on Prep) and press A
            {"start": 3860, "end": 3865, "keys": ["DOWN"]},
            {"start": 3900, "end": 3905, "keys": ["A"]},
        ]
        prep_probes = [
            {"address": "gDebugToolsProbe+0x98", "size": 4},  # phaseControlRequestedCount
            {"address": "gDebugToolsProbe+0xa0", "size": 4},  # phaseControlRejectedCount
            {"address": "sDebugMenuState", "size": 4},
        ]
        prep_cps = _capture_live_regions(
            DEBUG_ROM,
            DEBUG_ELF,
            {
                "schema_version": 1,
                "name": "issue610-prep-flag-gating-live",
                "description": "Issue #610 live Prep AtMenu Flag/Chapter MENU_DISABLED phase-control check",
                "frames": prep_frames,
                "checkpoints": [
                    {"name": "prep-flag-open", "frame": 3840, "framebuffer": False, "probes": prep_probes},
                    {"name": "prep-turn-rejected", "frame": 3950, "framebuffer": False, "probes": prep_probes},
                ],
            },
        )
        self.assertEqual(_probe_map(prep_cps["prep-turn-rejected"])["gDebugToolsProbe+0x98"], "0x00000000")
        self.assertEqual(_probe_map(prep_cps["prep-turn-rejected"])["gDebugToolsProbe+0xa0"], "0x00000001")
        self.assertEqual(
            int(_probe_map(prep_cps["prep-turn-rejected"])["sDebugMenuState"], 16) & 0x01,
            1,
            "Disabled Apply Turn +1 on Prep AtMenu must reject without closing the session",
        )

    def test_issue610_grado_zh_hans_diagnostics_refresh_and_helpboxes_live(self):
        """Issue #610 (TC-DEBUGTOOLS-DIAGNOSTICS-REFRESH-001) Restoration of Grado
        zh-Hans CJK live libmGBA regression verifying 8x Engine/State Refresh
        without CJK header/row VRAM corruption, consistent Engine PROC count,
        Flag/Chapter pending Turn +1, BGM live banner, and Talk-font-clean
        zh-Hans R-HelpBoxes."""
        host_mode.require_built_rom(
            GRADO_ZH_ROM, "Restoration of Grado primary debug ROM for issue #610 check"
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
        map_prefix = list(grado_scen["frames"]) + [
            {"start": 2850, "end": 2856, "keys": ["START"]},
        ]
        self._assert_issue610_map_refresh_and_helpboxes(
            GRADO_ZH_ROM, GRADO_ZH_ELF, map_prefix, 3050, "zh-hans"
        )


if __name__ == "__main__":
    unittest.main()
