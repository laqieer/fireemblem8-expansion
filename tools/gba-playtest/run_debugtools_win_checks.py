#!/usr/bin/env python3
"""Live libmGBA target-ROM verification for one-click Clear Chapter (issue #714).

Proves on real ARM7TDMI GBA execution:
1. Map Menu entry ("Clear" / "过关"): on live Chapter 2 Player Phase, opening the
   Map Menu on an empty tile exposes Clear right above End, opens its localized R
   Help Box cleanly, and pressing A immediately sets EVFLAG_WIN, triggers the real
   EventScr_Ch2_EndingScene via CallEndEvent(), records DEBUGTOOLS_WIN_ORIGIN_MAP_MENU,
   and exits the Chapter 2 battle map cleanly.
2. Debug Tools Hub Action #13 ("Clear Chapter" / "直接过关"): rejected (disabled) on
   Title Screen; from live Chapter 2 Player Phase via SELECT+R -> Page 2 -> row 5,
   closes the hub cleanly, sets EVFLAG_WIN, triggers EventScr_Ch2_EndingScene with
   DEBUGTOOLS_WIN_ORIGIN_HUB, and exits Chapter 2 cleanly.
3. Negative control: MODERN_CONFIG=release ELF omits all WinChapter/ChapterVictory
   symbols and keeps gMapMenuItems at vanilla size (324 bytes).
"""

from __future__ import annotations

import argparse
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

PLAYTEST_DIR = Path(__file__).resolve().parent
ROOT = PLAYTEST_DIR.parents[1]
sys.path.insert(0, str(PLAYTEST_DIR))

import gba_playtest  # noqa: E402
from probe_bindings import ElfSymbolResolver  # noqa: E402


class WinChapterCheckError(RuntimeError):
    """Raised when live Clear Chapter runtime or symbol checks fail."""


def _nm_symbols_with_sizes(elf_path: Path, nm_path: str) -> dict[str, int]:
    proc = subprocess.run(
        [nm_path, "-S", "-P", str(elf_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise WinChapterCheckError(f"nm failed on {elf_path}: {proc.stderr}")
    syms: dict[str, int] = {}
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1].upper() != "U":
            size = int(parts[3], 16) if len(parts) >= 4 else 0
            syms[parts[0]] = size
    return syms


def _verify_symbols(elf_path: Path, config: str, nm_path: str) -> None:
    syms = _nm_symbols_with_sizes(elf_path, nm_path)
    win_syms = sorted(
        s for s in syms
        if "WinChapter" in s or "ChapterVictory" in s
    )
    if config == "debug":
        required = {
            "gDebugToolsWinChapterProbe",
            "DebugTools_CanTriggerChapterVictory",
            "DebugTools_PrepareChapterVictory",
            "DebugTools_TriggerChapterVictory",
            "DebugTools_TriggerChapterVictoryFromOrigin",
            "DebugTools_RegisterWinChapterAction",
            "DebugTools_QueueChapterVictory",
            "DebugTools_IsChapterVictoryPending",
            "MapMenu_IsDebugWinChapterAvailable",
            "MapMenu_DebugWinChapterCommand",
        }
        missing = sorted(required - set(syms))
        if missing:
            raise WinChapterCheckError(
                f"debug ELF {elf_path} missing Clear Chapter symbols: {missing}"
            )
    else:
        if win_syms:
            raise WinChapterCheckError(
                f"release ELF {elf_path} must omit all Clear Chapter symbols, found: {win_syms}"
            )
        expected_entries = 9  # 8 vanilla Map Menu entries + MenuItemsEnd terminator
        if "ExpansionDangerOverlay_MenuSelect" in syms:
            expected_entries += 1
        if "ExpansionBluePhaseDelegate_MenuSelect" in syms:
            expected_entries += 1
        expected_size = expected_entries * 36
        if syms.get("gMapMenuItems") != expected_size:
            raise WinChapterCheckError(
                f"release ELF {elf_path} expected gMapMenuItems size {expected_size} "
                f"({expected_entries} entries), got {syms.get('gMapMenuItems')}"
            )


def _ch2_prefix_frames() -> list[dict[str, Any]]:
    base = json.loads(
        (PLAYTEST_DIR / "scenarios" / "savesuspend-resume-modern-debug.json").read_text(
            encoding="utf-8"
        )
    )
    return [
        copy.deepcopy(frame)
        for frame in base["frames"]
        if frame["end"] <= 13686
    ]


def _nm_symbol_addr(elf_path: Path, nm_path: str, symbol: str) -> int:
    proc = subprocess.run(
        [nm_path, "-P", str(elf_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise WinChapterCheckError(f"nm failed on {elf_path}: {proc.stderr}")
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == symbol and parts[1].upper() != "U":
            return int(parts[2], 16)
    raise WinChapterCheckError(f"symbol {symbol!r} not found in {elf_path}")


def _win_probes(chapter_flags_addr: int) -> list[dict[str, Any]]:
    return [
        {"address": "gPlaySt+0x0e", "size": 1},
        {"address": "gPlaySt+0x0f", "size": 1},
        {"address": "gPlaySt+0x4a", "size": 1},
        {"address": f"0x{chapter_flags_addr:08x}", "size": 1},
        {"address": "gDebugToolsWinChapterProbe+0x00", "size": 4},
        {"address": "gDebugToolsWinChapterProbe+0x04", "size": 4},
        {"address": "gDebugToolsWinChapterProbe+0x08", "size": 4},
        {"address": "gDebugToolsWinChapterProbe+0x0c", "size": 4},
        {"address": "gDebugToolsWinChapterProbe+0x10", "size": 4},
        {"address": "gDebugToolsWinChapterProbe+0x14", "size": 4},
    ]


def _probe_map(checkpoint: dict[str, Any]) -> dict[str, int]:
    return {
        p["address"]: int(p["value"], 16)
        for p in checkpoint["probes"]
    }


def _run_scenario(
    rom_path: Path,
    elf_path: Path,
    scenario: dict[str, Any],
    out_dir: Path,
) -> dict[str, Any]:
    backend = out_dir / "gba-playtest-backend"
    gba_playtest.build_backend(backend)
    parsed = gba_playtest.parse_scenario_data(
        scenario,
        source=f"debugtools-win:{scenario['name']}",
        symbol_resolver=ElfSymbolResolver(elf_path),
    )
    work_dir = out_dir / scenario["name"]
    work_dir.mkdir(parents=True, exist_ok=True)
    return gba_playtest.capture(
        rom_path,
        parsed,
        backend_path=backend,
        work_dir=work_dir,
    )


def _run_map_menu_check(
    rom_path: Path,
    elf_path: Path,
    nm_path: str,
    out_dir: Path,
) -> None:
    flags_addr = _nm_symbol_addr(elf_path, nm_path, "gChapterFlagBits")
    flags_key = f"0x{flags_addr:08x}"
    prefix = _ch2_prefix_frames()
    frames = [
        *prefix,
        # Move right onto an empty Peak tile and open the Map Menu.
        {"start": 13850, "end": 13856, "keys": ["RIGHT"]},
        {"start": 14000, "end": 14006, "keys": ["A"]},
        # On Chapter 2 Turn 1 tutorial, EventScr_Ch2_3 runs DISABLEOPTIONS(0x4000)
        # hiding End, so Clear (immediately above End) is always the final visible
        # row regardless of whether optional Danger/Charge rows are present at top.
        # One UP press wraps directly from row 0 onto Clear.
        {"start": 14100, "end": 14106, "keys": ["UP"]},
        # Open localized R Help Box on Clear, then close it.
        {"start": 14200, "end": 14206, "keys": ["R"]},
        {"start": 14300, "end": 14306, "keys": ["B"]},
        # Select Clear -> triggers EVFLAG_WIN + EventScr_Ch2_EndingScene (MNCH 0x3).
        {"start": 14400, "end": 14406, "keys": ["A"]},
        # Skip through the real Chapter 2 ending cutscene into post-chapter transition.
        *[
            {"start": frame, "end": frame + 6, "keys": ["START"]}
            for frame in range(14600, 17500, 90)
        ],
    ]
    scenario = {
        "schema_version": 1,
        "name": "debugtools-win-map-menu-modern-debug",
        "description": "TC-DEBUGTOOLS-WIN-CHAPTER-001 Map Menu positive check.",
        "frames": frames,
        "checkpoints": [
            {
                "name": "ch2-before-map-menu",
                "frame": 13920,
                "framebuffer": False,
                "probes": _win_probes(flags_addr),
            },
            {
                "name": "map-menu-clear-highlighted",
                "frame": 14160,
                "framebuffer": True,
                "probes": _win_probes(flags_addr),
            },
            {
                "name": "map-menu-clear-helpbox",
                "frame": 14260,
                "framebuffer": True,
                "probes": _win_probes(flags_addr),
            },
            {
                "name": "ch2-victory-triggered",
                "frame": 14500,
                "framebuffer": True,
                "probes": _win_probes(flags_addr),
            },
            {
                "name": "ch2-post-ending-transition",
                "frame": 17800,
                "framebuffer": False,
                "probes": _win_probes(flags_addr),
            },
        ],
    }

    capture = _run_scenario(rom_path, elf_path, scenario, out_dir)
    by_name = {cp["name"]: cp for cp in capture["checkpoints"]}

    before = _probe_map(by_name["ch2-before-map-menu"])
    if before["gPlaySt+0x0e"] != 0x02 or before["gDebugToolsWinChapterProbe+0x00"] != 0:
        raise WinChapterCheckError(f"Map Menu pre-state invalid: {before}")
    before_save_menu_type = (before["gPlaySt+0x4a"] >> 1) & 0x7
    if before_save_menu_type == 1:
        raise WinChapterCheckError(
            f"Expected save_menu_type != 1 before Ch2 ending, got {before_save_menu_type}"
        )
    if (before[flags_key] & (1 << 2)) != 0:
        raise WinChapterCheckError("EVFLAG_WIN unexpectedly set before Clear selection")

    menu_fb = by_name["map-menu-clear-highlighted"]["framebuffer_hash"]
    help_fb = by_name["map-menu-clear-helpbox"]["framebuffer_hash"]
    if menu_fb == help_fb:
        raise WinChapterCheckError("R Help Box on Map Menu Clear produced identical framebuffer")

    triggered = _probe_map(by_name["ch2-victory-triggered"])
    if triggered["gDebugToolsWinChapterProbe+0x00"] != 1:
        raise WinChapterCheckError(f"Expected triggerCount == 1, got {triggered}")
    if triggered["gDebugToolsWinChapterProbe+0x04"] != 0:
        raise WinChapterCheckError(f"Expected rejectCount == 0, got {triggered}")
    if triggered["gDebugToolsWinChapterProbe+0x08"] != 0x02:
        raise WinChapterCheckError(f"Expected lastChapterIndex == 2, got {triggered}")
    if triggered["gDebugToolsWinChapterProbe+0x0c"] != 0:
        raise WinChapterCheckError(f"Expected lastBattleMapKind == STORY(0), got {triggered}")
    if triggered["gDebugToolsWinChapterProbe+0x10"] != 1:
        raise WinChapterCheckError(f"Expected lastTriggerOrigin == MAP_MENU(1), got {triggered}")
    if (triggered[flags_key] & (1 << 2)) == 0:
        raise WinChapterCheckError("EVFLAG_WIN bit not set after Map Menu Clear selection")

    post = _probe_map(by_name["ch2-post-ending-transition"])
    post_save_menu_type = (post["gPlaySt+0x4a"] >> 1) & 0x7
    if post_save_menu_type != 1 and post["gPlaySt+0x0e"] == 0x02:
        raise WinChapterCheckError(
            f"EndingScene MNCH(0x3) did not commit post-chapter save_menu_type==1 or advance chapter: "
            f"save_menu_type={post_save_menu_type} chapter={post['gPlaySt+0x0e']} probes={post}"
        )


def _disabled_hub_probes(chapter_flags_addr: int) -> list[dict[str, Any]]:
    row5_off = 5 * 0x24
    return [
        *_win_probes(chapter_flags_addr),
        {"address": "gPlaySt+0x14", "size": 1},
        {"address": "sRegistryState+0x00", "size": 4},
        {"address": "sHubPage+0x00", "size": 4},
        {"address": "sDiagnosticsState+0x04", "size": 1},
        {"address": f"gDebugToolsMenuItemDefs+0x{row5_off + 0x06:x}", "size": 2},
        {"address": f"gDebugToolsMenuItemDefs+0x{row5_off + 0x0c:x}", "size": 4},
        {"address": f"gDebugToolsMenuItemDefs+0x{row5_off + 0x14:x}", "size": 4},
    ]


def _assert_disabled_clear_row(
    before: dict[str, int],
    after: dict[str, int],
    *,
    label: str,
    expected_context: int,
    expected_reject_before: int,
    flags_key: str,
    menu_disabled_fn: int,
    win_action_fn: int,
    require_prepscreen: bool = False,
) -> None:
    row5_off = 5 * 0x24
    help_key = f"gDebugToolsMenuItemDefs+0x{row5_off + 0x06:x}"
    avail_key = f"gDebugToolsMenuItemDefs+0x{row5_off + 0x0c:x}"
    sel_key = f"gDebugToolsMenuItemDefs+0x{row5_off + 0x14:x}"

    for tag, snap in (("before-A", before), ("after-A", after)):
        if snap["sRegistryState+0x00"] != 1:
            raise WinChapterCheckError(
                f"{label} ({tag}): expected hubActive == 1, got {snap['sRegistryState+0x00']}"
            )
        if snap["sHubPage+0x00"] != 1:
            raise WinChapterCheckError(
                f"{label} ({tag}): expected sHubPage == 1 (Page 2), got {snap['sHubPage+0x00']}"
            )
        if snap["sDiagnosticsState+0x04"] != expected_context:
            raise WinChapterCheckError(
                f"{label} ({tag}): expected context == {expected_context}, "
                f"got {snap['sDiagnosticsState+0x04']}"
            )
        if require_prepscreen and (snap["gPlaySt+0x14"] & 0x10) == 0:
            raise WinChapterCheckError(
                f"{label} ({tag}): expected PLAY_FLAG_PREPSCREEN set in gPlaySt+0x14, "
                f"got 0x{snap['gPlaySt+0x14']:02x}"
            )
        if snap[help_key] != 175:
            raise WinChapterCheckError(
                f"{label} ({tag}): expected row 5 helpMsgId == 175 (EXP_MSG_DEBUG_ACTION_CLEAR_CHAPTER), "
                f"got {snap[help_key]}"
            )
        if (snap[avail_key] & ~1) != (menu_disabled_fn & ~1):
            raise WinChapterCheckError(
                f"{label} ({tag}): expected row 5 isAvailable == MenuAlwaysDisabled "
                f"(0x{menu_disabled_fn:08x}), got 0x{snap[avail_key]:08x}"
            )
        if (snap[sel_key] & ~1) != (win_action_fn & ~1):
            raise WinChapterCheckError(
                f"{label} ({tag}): expected row 5 onSelected == DebugToolsWin_ActionSelected "
                f"(0x{win_action_fn:08x}), got 0x{snap[sel_key]:08x}"
            )
        if snap["gDebugToolsWinChapterProbe+0x00"] != 0:
            raise WinChapterCheckError(
                f"{label} ({tag}): Clear Chapter unexpectedly triggered: {snap}"
            )
        if (snap[flags_key] & (1 << 2)) != 0:
            raise WinChapterCheckError(
                f"{label} ({tag}): EVFLAG_WIN unexpectedly set"
            )

    if before["gDebugToolsWinChapterProbe+0x04"] != expected_reject_before:
        raise WinChapterCheckError(
            f"{label} (before-A): expected rejectCount == {expected_reject_before}, "
            f"got {before['gDebugToolsWinChapterProbe+0x04']}"
        )
    if after["gDebugToolsWinChapterProbe+0x04"] != expected_reject_before + 1:
        raise WinChapterCheckError(
            f"{label} (after-A): pressing A on highlighted Clear Chapter did not increment "
            f"rejectCount ({expected_reject_before} -> {expected_reject_before + 1}), "
            f"got {after['gDebugToolsWinChapterProbe+0x04']} (wrong row selected?)"
        )


def _run_prep_disabled_check(
    rom_path: Path,
    elf_path: Path,
    nm_path: str,
    out_dir: Path,
) -> None:
    flags_addr = _nm_symbol_addr(elf_path, nm_path, "gChapterFlagBits")
    flags_key = f"0x{flags_addr:08x}"
    menu_disabled_fn = _nm_symbol_addr(elf_path, nm_path, "MenuAlwaysDisabled")
    win_action_fn = _nm_symbol_addr(elf_path, nm_path, "DebugToolsWin_ActionSelected")
    probes = _disabled_hub_probes(flags_addr)

    prep_base = json.loads(
        (PLAYTEST_DIR / "scenarios" / "debugtools-ch4-prep-positive-modern-debug.json").read_text(
            encoding="utf-8"
        )
    )
    prefix = [copy.deepcopy(f) for f in prep_base["frames"] if f["start"] < 3520]
    frames = [
        *prefix,
        # Part 1: Prep AtMenu -> SELECT+R -> Page 2 -> 5x DOWN onto row 5 (#13 Clear Chapter) -> A.
        {"start": 3550, "end": 3556, "keys": ["SELECT", "R"]},
        {"start": 3620, "end": 3626, "keys": ["R"]},
        {"start": 3690, "end": 3695, "keys": ["DOWN"]},
        {"start": 3730, "end": 3735, "keys": ["DOWN"]},
        {"start": 3770, "end": 3775, "keys": ["DOWN"]},
        {"start": 3810, "end": 3815, "keys": ["DOWN"]},
        {"start": 3850, "end": 3855, "keys": ["DOWN"]},
        {"start": 3930, "end": 3936, "keys": ["A"]},
        # Close Hub on AtMenu, exit AtMenu via B -> enter Prep View-Map via A.
        {"start": 4010, "end": 4016, "keys": ["B"]},
        {"start": 4130, "end": 4136, "keys": ["B"]},
        {"start": 4950, "end": 4952, "keys": ["A"]},
        # Part 2: Prep View-Map -> SELECT+R -> Page 2 -> 5x DOWN onto row 5 (#13 Clear Chapter) -> A.
        {"start": 5150, "end": 5156, "keys": ["SELECT", "R"]},
        {"start": 5220, "end": 5226, "keys": ["R"]},
        {"start": 5290, "end": 5295, "keys": ["DOWN"]},
        {"start": 5330, "end": 5335, "keys": ["DOWN"]},
        {"start": 5370, "end": 5375, "keys": ["DOWN"]},
        {"start": 5410, "end": 5415, "keys": ["DOWN"]},
        {"start": 5450, "end": 5455, "keys": ["DOWN"]},
        {"start": 5530, "end": 5536, "keys": ["A"]},
    ]
    scenario = {
        "schema_version": 1,
        "name": "debugtools-win-prep-negative-modern-debug",
        "description": "TC-DEBUGTOOLS-WIN-CHAPTER-001 Prep AtMenu and View-Map disabled controls.",
        "frames": frames,
        "checkpoints": [
            {"name": "prep-atmenu-before-a", "frame": 3890, "framebuffer": False, "probes": probes},
            {"name": "prep-atmenu-after-a", "frame": 3980, "framebuffer": False, "probes": probes},
            {"name": "prep-viewmap-before-a", "frame": 5490, "framebuffer": False, "probes": probes},
            {"name": "prep-viewmap-after-a", "frame": 5590, "framebuffer": False, "probes": probes},
        ],
    }
    cap = _run_scenario(rom_path, elf_path, scenario, out_dir)
    by_name = {cp["name"]: _probe_map(cp) for cp in cap["checkpoints"]}
    _assert_disabled_clear_row(
        by_name["prep-atmenu-before-a"],
        by_name["prep-atmenu-after-a"],
        label="Prep AtMenu Clear Chapter",
        expected_context=3,  # DEBUGTOOLS_DIAG_CONTEXT_PREP
        expected_reject_before=0,
        flags_key=flags_key,
        menu_disabled_fn=menu_disabled_fn,
        win_action_fn=win_action_fn,
        require_prepscreen=True,
    )
    _assert_disabled_clear_row(
        by_name["prep-viewmap-before-a"],
        by_name["prep-viewmap-after-a"],
        label="Prep View-Map Clear Chapter",
        expected_context=3,  # DEBUGTOOLS_DIAG_CONTEXT_PREP
        expected_reject_before=1,
        flags_key=flags_key,
        menu_disabled_fn=menu_disabled_fn,
        win_action_fn=win_action_fn,
        require_prepscreen=True,
    )


def _run_hub_check(
    rom_path: Path,
    elf_path: Path,
    nm_path: str,
    out_dir: Path,
) -> None:
    flags_addr = _nm_symbol_addr(elf_path, nm_path, "gChapterFlagBits")
    flags_key = f"0x{flags_addr:08x}"
    menu_disabled_fn = _nm_symbol_addr(elf_path, nm_path, "MenuAlwaysDisabled")
    win_action_fn = _nm_symbol_addr(elf_path, nm_path, "DebugToolsWin_ActionSelected")
    disabled_probes = _disabled_hub_probes(flags_addr)
    prefix = _ch2_prefix_frames()
    # First test Title Screen negative control (action #13 highlighted & disabled on Page 2)
    # before verifying Prep Screen disabled controls and live Map Player Phase Hub Action #13.
    title_only_frames = [
        {"start": 90, "end": 95, "keys": ["A"]},
        {"start": 150, "end": 155, "keys": ["START"]},
        {"start": 210, "end": 215, "keys": ["A"]},
        {"start": 270, "end": 275, "keys": ["START"]},
        {"start": 330, "end": 335, "keys": ["A"]},
        {"start": 390, "end": 395, "keys": ["START"]},
        {"start": 450, "end": 455, "keys": ["A"]},
        {"start": 600, "end": 606, "keys": ["SELECT", "R"]},
        {"start": 660, "end": 666, "keys": ["R"]},
        # Step DOWN 5 times past RNG(0), Save(1), Music(2), UnitStat(3), Face(4) -> Clear Chapter(5).
        {"start": 720, "end": 725, "keys": ["DOWN"]},
        {"start": 760, "end": 765, "keys": ["DOWN"]},
        {"start": 800, "end": 805, "keys": ["DOWN"]},
        {"start": 840, "end": 845, "keys": ["DOWN"]},
        {"start": 880, "end": 885, "keys": ["DOWN"]},
        # Attempt to select disabled Clear Chapter on Title Screen -> must reject and keep hub open.
        {"start": 960, "end": 966, "keys": ["A"]},
    ]
    title_scenario = {
        "schema_version": 1,
        "name": "debugtools-win-title-negative-modern-debug",
        "description": "TC-DEBUGTOOLS-WIN-CHAPTER-001 Title Screen disabled control.",
        "frames": title_only_frames,
        "checkpoints": [
            {
                "name": "title-clear-before-a",
                "frame": 920,
                "framebuffer": False,
                "probes": disabled_probes,
            },
            {
                "name": "title-clear-after-a",
                "frame": 1020,
                "framebuffer": False,
                "probes": disabled_probes,
            },
        ],
    }
    title_cap = _run_scenario(rom_path, elf_path, title_scenario, out_dir)
    title_by_name = {cp["name"]: _probe_map(cp) for cp in title_cap["checkpoints"]}
    _assert_disabled_clear_row(
        title_by_name["title-clear-before-a"],
        title_by_name["title-clear-after-a"],
        label="Title Screen Clear Chapter",
        expected_context=1,  # DEBUGTOOLS_DIAG_CONTEXT_TITLE
        expected_reject_before=0,
        flags_key=flags_key,
        menu_disabled_fn=menu_disabled_fn,
        win_action_fn=win_action_fn,
    )

    _run_prep_disabled_check(rom_path, elf_path, nm_path, out_dir)

    hub_frames = [
        *prefix,
        # Open Debug Hub on Chapter 2 map Player Phase.
        {"start": 13900, "end": 13906, "keys": ["SELECT", "R"]},
        # Switch to Page 2 (actions 8..13 + Back).
        {"start": 14000, "end": 14006, "keys": ["R"]},
        # Step DOWN 5 times past RNG(0), Save(1), Music(2), UnitStat(3), Face(4) -> Clear Chapter(5).
        {"start": 14100, "end": 14106, "keys": ["DOWN"]},
        {"start": 14160, "end": 14166, "keys": ["DOWN"]},
        {"start": 14220, "end": 14226, "keys": ["DOWN"]},
        {"start": 14280, "end": 14286, "keys": ["DOWN"]},
        {"start": 14340, "end": 14346, "keys": ["DOWN"]},
        # Trigger Clear Chapter from Hub.
        {"start": 14420, "end": 14426, "keys": ["A"]},
        *[
            {"start": frame, "end": frame + 6, "keys": ["START"]}
            for frame in range(14650, 17500, 90)
        ],
    ]
    hub_scenario = {
        "schema_version": 1,
        "name": "debugtools-win-hub-modern-debug",
        "description": "TC-DEBUGTOOLS-WIN-CHAPTER-001 Debug Hub Action #13 positive check.",
        "frames": hub_frames,
        "checkpoints": [
            {
                "name": "hub-victory-triggered",
                "frame": 14560,
                "framebuffer": False,
                "probes": _win_probes(flags_addr),
            },
            {
                "name": "hub-post-ending-transition",
                "frame": 17800,
                "framebuffer": False,
                "probes": _win_probes(flags_addr),
            },
        ],
    }
    hub_cap = _run_scenario(rom_path, elf_path, hub_scenario, out_dir)
    hub_by_name = {cp["name"]: cp for cp in hub_cap["checkpoints"]}
    triggered = _probe_map(hub_by_name["hub-victory-triggered"])
    if triggered["gDebugToolsWinChapterProbe+0x00"] != 1:
        raise WinChapterCheckError(f"Hub Clear Chapter expected triggerCount == 1, got {triggered}")
    if triggered["gDebugToolsWinChapterProbe+0x08"] != 0x02:
        raise WinChapterCheckError(f"Hub Clear Chapter expected chapter 2, got {triggered}")
    if triggered["gDebugToolsWinChapterProbe+0x10"] != 2:
        raise WinChapterCheckError(f"Hub Clear Chapter expected origin == HUB(2), got {triggered}")
    if (triggered[flags_key] & (1 << 2)) == 0:
        raise WinChapterCheckError("EVFLAG_WIN bit not set after Hub Clear Chapter")

    post = _probe_map(hub_by_name["hub-post-ending-transition"])
    post_save_menu_type = (post["gPlaySt+0x4a"] >> 1) & 0x7
    if post_save_menu_type != 1 and post["gPlaySt+0x0e"] == 0x02:
        raise WinChapterCheckError(
            f"Hub Clear Chapter ending MNCH(0x3) did not commit save_menu_type==1 or advance chapter: "
            f"save_menu_type={post_save_menu_type} chapter={post['gPlaySt+0x0e']} probes={post}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", required=True, type=Path)
    parser.add_argument("--elf", required=True, type=Path)
    parser.add_argument("--nm", default="arm-none-eabi-nm")
    parser.add_argument("--config", required=True, choices=("debug", "release"))
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args(argv)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    nm_path = shutil.which(args.nm) or args.nm
    _verify_symbols(args.elf, args.config, nm_path)

    if args.config == "debug":
        _run_map_menu_check(args.rom, args.elf, nm_path, args.out_dir)
        _run_hub_check(args.rom, args.elf, nm_path, args.out_dir)

    print(
        f"debugtools-win-check: PASS (config={args.config}, rom={args.rom})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
