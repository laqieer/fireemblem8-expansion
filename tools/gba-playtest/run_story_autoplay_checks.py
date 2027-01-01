#!/usr/bin/env python3
"""Issue #710 Story Auto-Play live libmGBA runtime, metadata, and symbol checks.

Invoked by `modern.mk`'s `expansion-modern-story-autoplay-check` target for
both `MODERN_CONFIG=debug` and `MODERN_CONFIG=release` (`MODERN_ABI=aapcs`).

Verifies:
1. Metadata & config identity:
   - `EXPANSION_STORY_AUTOPLAY=1` vs `0` reports exact `story_autoplay`
     metadata values, distinct `config_fingerprint` values, and identical
     `save_compat_epoch`.
2. ELF symbol presence:
   - Both ELFs link `gExpansionStoryAutoPlayProbe` (for negative-control probe
     observation); enabled ELF links full runtime entry points.
3. Headless libmGBA target-ROM execution on real FE8 gameplay (enabled vs
   disabled ROMs):
   - Scenario A (Prologue opening cutscene on enabled ROM):
     * Default `OFF` (`storyAutoPlay == 0`) holds at `[A]` wait for >170 idle
       frames with `autoAdvanceCount == 0` and `indicatorVisible == 0`.
     * Live `L` hotkey toggles Story Auto-Play ON (`Norm`, 75 frames), showing
       the top-right indicator (`indicatorVisible == 1`, `toggleOnCount == 1`)
       and advancing hands-free across multiple pages (`autoAdvanceCount >= 2`,
       `lastAdvanceDelay == 75`).
     * Live `L` hotkey mid-cutscene toggles Story Auto-Play OFF (`toggleOffCount
       == 1`, `indicatorVisible == 0`) and restores indefinite manual pause.
     * Pressing `A` immediately advances manually (`manualAdvanceCount >= 1`).
     * Pressing `L` then `START` skips the cutscene cleanly while Auto-Play is
       active (`toggleOnCount == 2`).
   - Scenario B (Prologue Options/Config menu on enabled ROM):
     * Ordinary New Game -> Prologue battle map -> Map Menu -> Options reaches
       row 14 (`GAME_OPTION_STORY_AUTOPLAY`, `maxOption == 15`).
     * RIGHT cycles `OFF (0) -> Slow (1) -> Norm (2) -> Fast (3)` and clamps at
       `3` on an extra RIGHT without error; LEFT decrements `3 -> 2`; exiting
       Config with `B` preserves `gPlaySt.config.storyAutoPlay == 2`.
   - Scenario C (Disabled ROM `EXPANSION_STORY_AUTOPLAY=0` negative control):
     * Identical Prologue cutscene `L` press leaves `gExpansionStoryAutoPlayProbe`
       completely all-zero and `gPlaySt.config.storyAutoPlay == 0`.
     * Identical Prologue Options/Config menu has `maxOption == 14` (Story
       Auto-Play row cleanly omitted).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
PLAYTEST_DIR = REPO_ROOT / "tools" / "gba-playtest"

for extra_path in (PLAYTEST_DIR, PLAYTEST_DIR / "tests"):
    if str(extra_path) not in sys.path:
        sys.path.insert(0, str(extra_path))

import gba_playtest  # noqa: E402


class StoryAutoPlayCheckError(RuntimeError):
    """Raised when metadata, symbol, or libmGBA runtime verification fails."""


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise StoryAutoPlayCheckError(f"missing metadata JSON: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_nm() -> str:
    env_nm = os.environ.get("MODERN_NM")
    if env_nm and shutil.which(env_nm):
        return env_nm
    toolchain_root = os.environ.get("MODERN_TOOLCHAIN_ROOT")
    if toolchain_root:
        candidate = Path(toolchain_root) / "bin" / "arm-none-eabi-nm"
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("arm-none-eabi-nm") or shutil.which("nm")
    if not found:
        raise StoryAutoPlayCheckError("arm-none-eabi-nm (or nm) is required")
    return found


def _elf_symbols(elf_path: Path) -> dict[str, int]:
    res = subprocess.run(
        [_resolve_nm(), "-P", str(elf_path)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise StoryAutoPlayCheckError(
            f"nm failed on {elf_path}: {res.stdout}{res.stderr}"
        )
    symbols: dict[str, int] = {}
    for line in res.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3:
            try:
                symbols[parts[0]] = int(parts[2], 16)
            except ValueError:
                continue
    return symbols


def _verify_metadata_and_symbols(
    enabled_elf: Path,
    enabled_meta_path: Path,
    disabled_elf: Path,
    disabled_meta_path: Path,
    config: str,
) -> None:
    enabled_meta = _load_json(enabled_meta_path)
    disabled_meta = _load_json(disabled_meta_path)

    if enabled_meta.get("config_preset") != config:
        raise StoryAutoPlayCheckError(
            f"enabled preset={enabled_meta.get('config_preset')!r}, expected {config!r}"
        )
    if disabled_meta.get("config_preset") != config:
        raise StoryAutoPlayCheckError(
            f"disabled preset={disabled_meta.get('config_preset')!r}, expected {config!r}"
        )
    if enabled_meta.get("story_autoplay") != 1:
        raise StoryAutoPlayCheckError(
            f"enabled story_autoplay={enabled_meta.get('story_autoplay')!r}, expected 1"
        )
    if disabled_meta.get("story_autoplay") != 0:
        raise StoryAutoPlayCheckError(
            f"disabled story_autoplay={disabled_meta.get('story_autoplay')!r}, expected 0"
        )
    if enabled_meta["config_fingerprint"] == disabled_meta["config_fingerprint"]:
        raise StoryAutoPlayCheckError(
            "enabled and disabled builds unexpectedly share config_fingerprint "
            f"{enabled_meta['config_fingerprint']!r}"
        )
    if enabled_meta["save_compat_epoch"] != disabled_meta["save_compat_epoch"]:
        raise StoryAutoPlayCheckError(
            "save_compat_epoch drifted between enabled and disabled builds"
        )

    enabled_syms = _elf_symbols(enabled_elf)
    for sym in (
        "ExpansionStoryAutoPlay_GetMode",
        "ExpansionStoryAutoPlay_SetMode",
        "ExpansionStoryAutoPlay_PollToggleHotkey",
        "ExpansionStoryAutoPlay_TickWait",
        "ExpansionStoryAutoPlay_DrawIndicator",
        "gExpansionStoryAutoPlayProbe",
    ):
        if sym not in enabled_syms:
            raise StoryAutoPlayCheckError(f"enabled ELF missing symbol: {sym}")

    disabled_syms = _elf_symbols(disabled_elf)
    if "gExpansionStoryAutoPlayProbe" not in disabled_syms:
        raise StoryAutoPlayCheckError(
            "disabled ELF missing negative-control symbol: gExpansionStoryAutoPlayProbe"
        )


def _run_scenario(
    rom: Path,
    elf: Path,
    scenario: dict[str, Any],
    work_dir: Path,
    tag: str,
) -> dict[str, dict[str, Any]]:
    scen_path = work_dir / f"{tag}-scenario.json"
    scen_path.write_text(json.dumps(scenario, indent=2) + "\n", encoding="utf-8")
    nm = _resolve_nm()
    raw = subprocess.check_output(
        [
            sys.executable,
            str(PLAYTEST_DIR / "gba_playtest.py"),
            "capture",
            "--nm",
            nm,
            "--rom",
            str(rom),
            "--elf",
            str(elf),
            "--scenario",
            str(scen_path),
        ],
        cwd=REPO_ROOT,
        text=True,
    )
    fp = json.loads(raw)
    result: dict[str, dict[str, Any]] = {}
    for cp in fp["checkpoints"]:
        entry: dict[str, Any] = {
            probe["address"]: int(probe["value"], 16) for probe in cp.get("probes", [])
        }
        if "framebuffer_hash" in cp:
            entry["__framebuffer_hash__"] = cp["framebuffer_hash"]
        result[cp["name"]] = entry
    return result


def _story_autoplay_probes(talk_state_addr: int | None = None) -> list[dict[str, Any]]:
    probes = [
        {"address": "gExpansionStoryAutoPlayProbe+0x00", "size": 1},  # featureEnabled
        {"address": "gExpansionStoryAutoPlayProbe+0x01", "size": 1},  # activeMode
        {"address": "gExpansionStoryAutoPlayProbe+0x02", "size": 1},  # lastActiveMode
        {"address": "gExpansionStoryAutoPlayProbe+0x03", "size": 1},  # indicatorVisible
        {"address": "gExpansionStoryAutoPlayProbe+0x04", "size": 2},  # toggleOnCount
        {"address": "gExpansionStoryAutoPlayProbe+0x06", "size": 2},  # toggleOffCount
        {"address": "gExpansionStoryAutoPlayProbe+0x08", "size": 2},  # autoAdvanceCount
        {"address": "gExpansionStoryAutoPlayProbe+0x0a", "size": 2},  # manualAdvanceCount
        {"address": "gExpansionStoryAutoPlayProbe+0x0e", "size": 2},  # lastAdvanceDelay
        {"address": "gPlaySt+0x43", "size": 1},                       # storyAutoPlay bits 3..4
    ]
    if talk_state_addr is not None:
        probes.append({"address": f"0x{talk_state_addr:08x}", "size": 4})  # sTalkStateCore.str
    return probes


def _prologue_cutscene_scenario(
    talk_state_addr: int,
    *,
    include_start_skip: bool = True,
) -> dict[str, Any]:
    frames = [
        {"start": 90, "end": 95, "keys": ["A"]},
        {"start": 155, "end": 160, "keys": ["START"]},
        {"start": 220, "end": 225, "keys": ["A"]},
        {"start": 285, "end": 290, "keys": ["START"]},
        {"start": 350, "end": 355, "keys": ["A"]},
        {"start": 415, "end": 420, "keys": ["START"]},
        {"start": 480, "end": 485, "keys": ["A"]},
        {"start": 545, "end": 550, "keys": ["START"]},
        {"start": 950, "end": 956, "keys": ["A"]},       # New Game
        {"start": 1020, "end": 1026, "keys": ["DOWN"]},  # Normal
        {"start": 1090, "end": 1096, "keys": ["A"]},     # Confirm Normal
        {"start": 1380, "end": 1386, "keys": ["A"]},     # Slot 1
        {"start": 1487, "end": 1493, "keys": ["START"]}, # Intro skip -> Renais Castle
        {"start": 1583, "end": 1589, "keys": ["START"]},
        {"start": 1748, "end": 1754, "keys": ["START"]},
        {"start": 1844, "end": 1850, "keys": ["START"]},
        {"start": 2085, "end": 2091, "keys": ["START"]},
        # Dialogue reaches "Your Majesty, I bear bad news." [A] wait ~frame 2840.
        # Hold OFF through frame 3020 (>170 idle frames), then toggle ON at 3040!
        {"start": 3040, "end": 3046, "keys": ["L"]},
        # Let hands-free Norm auto-play advance multiple pages through frame 3600!
        # Toggle OFF at frame 3620, then hold idle through frame 3870!
        {"start": 3620, "end": 3626, "keys": ["L"]},
        # Manual A advance at frame 3890!
        {"start": 3890, "end": 3896, "keys": ["A"]},
        # Toggle ON again at frame 3940!
        {"start": 3940, "end": 3946, "keys": ["L"]},
    ]
    if include_start_skip:
        frames.append({"start": 3970, "end": 3976, "keys": ["START"]})

    probes = _story_autoplay_probes(talk_state_addr)
    return {
        "schema_version": 1,
        "name": (
            "story-autoplay-prologue-cutscene"
            if include_start_skip
            else "story-autoplay-prologue-cutscene-no-start"
        ),
        "description": "Prologue opening cutscene live Story Auto-Play runtime proof.",
        "frames": frames,
        "checkpoints": [
            {"name": "off-default-entry", "frame": 2880, "framebuffer": True, "probes": probes},
            {"name": "off-default-held", "frame": 3020, "framebuffer": True, "probes": probes},
            {"name": "toggled-on-indicator", "frame": 3070, "framebuffer": True, "probes": probes},
            {"name": "auto-advanced-page2", "frame": 3200, "framebuffer": True, "probes": probes},
            {"name": "auto-advanced-multi-page", "frame": 3600, "framebuffer": True, "probes": probes},
            {"name": "toggled-off-mid-cutscene", "frame": 3650, "framebuffer": False, "probes": probes},
            {"name": "off-settled-at-wait", "frame": 3760, "framebuffer": False, "probes": probes},
            {"name": "off-remains-paused", "frame": 3870, "framebuffer": False, "probes": probes},
            {"name": "manual-a-advanced", "frame": 3920, "framebuffer": False, "probes": probes},
            {"name": "post-start-skip", "frame": 4060, "framebuffer": True, "probes": probes},
            {"name": "post-start-skip-settled", "frame": 4250, "framebuffer": True, "probes": probes},
        ],
    }


def _prologue_midprint_talk_scenario(talk_state_addr: int) -> dict[str, Any]:
    """Toggle L mid-print during Renais Castle opening dialogue (frame 2720,
    while characters are still being drawn and before TalkWaitForInput starts)."""
    frames = [
        {"start": 90, "end": 95, "keys": ["A"]},
        {"start": 155, "end": 160, "keys": ["START"]},
        {"start": 220, "end": 225, "keys": ["A"]},
        {"start": 285, "end": 290, "keys": ["START"]},
        {"start": 350, "end": 355, "keys": ["A"]},
        {"start": 415, "end": 420, "keys": ["START"]},
        {"start": 480, "end": 485, "keys": ["A"]},
        {"start": 545, "end": 550, "keys": ["START"]},
        {"start": 950, "end": 956, "keys": ["A"]},
        {"start": 1020, "end": 1026, "keys": ["DOWN"]},
        {"start": 1090, "end": 1096, "keys": ["A"]},
        {"start": 1380, "end": 1386, "keys": ["A"]},
        {"start": 1487, "end": 1493, "keys": ["START"]},
        {"start": 1583, "end": 1589, "keys": ["START"]},
        {"start": 1748, "end": 1754, "keys": ["START"]},
        {"start": 1844, "end": 1850, "keys": ["START"]},
        {"start": 2085, "end": 2091, "keys": ["START"]},
        # Text prints across frames ~2670..2800; press L right in the middle at 2720!
        {"start": 2720, "end": 2726, "keys": ["L"]},
    ]
    probes = _story_autoplay_probes(talk_state_addr)
    return {
        "schema_version": 1,
        "name": "story-autoplay-prologue-midprint-talk",
        "description": "Toggle L mid-print in Talk and verify subsequent hands-free multi-page auto-advance.",
        "frames": frames,
        "checkpoints": [
            {"name": "midprint-before-l", "frame": 2700, "framebuffer": False, "probes": probes},
            {"name": "midprint-after-l", "frame": 2750, "framebuffer": False, "probes": probes},
            {"name": "midprint-page1-wait", "frame": 2830, "framebuffer": True, "probes": probes},
            {"name": "midprint-auto-multi-page", "frame": 3450, "framebuffer": True, "probes": probes},
        ],
    }


def _prologue_easy_box_dialogue_scenario() -> dict[str, Any]:
    """Enter Prologue Easy Mode Turn 1, select Eirika to trigger live BoxDialogue
    (TUTORIALTEXTBOXSTART), toggle L to enable Story Auto-Play, and verify
    hands-free auto-advance through BoxDialogue_OnClose."""
    frames = [
        {"start": 90, "end": 95, "keys": ["A"]},
        {"start": 155, "end": 160, "keys": ["START"]},
        {"start": 220, "end": 225, "keys": ["A"]},
        {"start": 285, "end": 290, "keys": ["START"]},
        {"start": 350, "end": 355, "keys": ["A"]},
        {"start": 415, "end": 420, "keys": ["START"]},
        {"start": 480, "end": 485, "keys": ["A"]},
        {"start": 545, "end": 550, "keys": ["START"]},
        {"start": 950, "end": 956, "keys": ["A"]},       # New Game
        {"start": 1090, "end": 1096, "keys": ["A"]},     # Easy Mode (no DOWN)
        {"start": 1380, "end": 1386, "keys": ["A"]},     # Slot 1
        {"start": 1487, "end": 1493, "keys": ["START"]},
        {"start": 1583, "end": 1589, "keys": ["START"]},
        {"start": 1748, "end": 1754, "keys": ["START"]},
        {"start": 1844, "end": 1850, "keys": ["START"]},
        {"start": 2085, "end": 2091, "keys": ["START"]},
        {"start": 2238, "end": 2244, "keys": ["START"]},
        {"start": 2347, "end": 2353, "keys": ["START"]},
        {"start": 2588, "end": 2594, "keys": ["START"]},
        {"start": 2829, "end": 2835, "keys": ["START"]},
        {"start": 3070, "end": 3076, "keys": ["START"]},
        {"start": 3450, "end": 3456, "keys": ["A"]},     # Select Eirika -> Tutorial BoxDialogue
        {"start": 3600, "end": 3606, "keys": ["L"]},     # Toggle Story Auto-Play ON inside BoxDialogue
    ]
    probes = _story_autoplay_probes()
    return {
        "schema_version": 1,
        "name": "story-autoplay-easy-box-dialogue",
        "description": "Live Easy Mode Tutorial BoxDialogue L toggle and hands-free auto-advance.",
        "frames": frames,
        "checkpoints": [
            {"name": "box-open-off", "frame": 3550, "framebuffer": True, "probes": probes},
            {"name": "box-toggled-on", "frame": 3650, "framebuffer": True, "probes": probes},
            {"name": "box-auto-page2", "frame": 3950, "framebuffer": True, "probes": probes},
            {"name": "box-auto-closed", "frame": 4350, "framebuffer": True, "probes": probes},
        ],
    }


def _prologue_config_scenario(generic_buf_addr: int) -> dict[str, Any]:
    # Reach Prologue battle map (same clean-boot sequence as locale-settings-inline-single-modern-release)
    # then open Map Menu -> Options -> press DOWN 14 times to row 14 (Story Auto-Play).
    frames = [
        {"start": 90, "end": 95, "keys": ["A"]},
        {"start": 155, "end": 160, "keys": ["START"]},
        {"start": 220, "end": 225, "keys": ["A"]},
        {"start": 285, "end": 290, "keys": ["START"]},
        {"start": 350, "end": 355, "keys": ["A"]},
        {"start": 415, "end": 420, "keys": ["START"]},
        {"start": 480, "end": 485, "keys": ["A"]},
        {"start": 545, "end": 550, "keys": ["START"]},
        {"start": 950, "end": 956, "keys": ["A"]},
        {"start": 1020, "end": 1026, "keys": ["DOWN"]},
        {"start": 1090, "end": 1096, "keys": ["A"]},
        {"start": 1380, "end": 1386, "keys": ["A"]},
        {"start": 1487, "end": 1493, "keys": ["START"]},
        {"start": 1583, "end": 1589, "keys": ["START"]},
        {"start": 1748, "end": 1754, "keys": ["START"]},
        {"start": 1844, "end": 1850, "keys": ["START"]},
        {"start": 2085, "end": 2091, "keys": ["START"]},
        {"start": 2238, "end": 2244, "keys": ["START"]},
        {"start": 2347, "end": 2353, "keys": ["START"]},
        {"start": 2588, "end": 2594, "keys": ["START"]},
        {"start": 2829, "end": 2835, "keys": ["START"]},
        {"start": 3070, "end": 3076, "keys": ["START"]},
        {"start": 3311, "end": 3317, "keys": ["START"]},
        {"start": 3600, "end": 3605, "keys": ["LEFT"]},
        {"start": 3660, "end": 3665, "keys": ["A"]},      # Map Menu
        {"start": 3720, "end": 3725, "keys": ["DOWN"]},
        {"start": 3780, "end": 3785, "keys": ["DOWN"]},
        {"start": 3840, "end": 3845, "keys": ["DOWN"]},
        {"start": 3900, "end": 3905, "keys": ["A"]},      # Options (Config)
    ]
    # 14 DOWN presses to move cursor from row 0 -> row 14 (clamps at 13 on disabled ROM)
    for i in range(14):
        start = 4300 + i * 60
        frames.append({"start": start, "end": start + 5, "keys": ["DOWN"]})
    # Frame 5140: on row 14 (OFF). Cycle RIGHT x4 (0->1->2->3->3 clamp), LEFT (3->2), B exit.
    frames.extend([
        {"start": 5240, "end": 5245, "keys": ["RIGHT"]},  # Slow (1)
        {"start": 5320, "end": 5325, "keys": ["RIGHT"]},  # Norm (2)
        {"start": 5400, "end": 5405, "keys": ["RIGHT"]},  # Fast (3)
        {"start": 5480, "end": 5485, "keys": ["RIGHT"]},  # Clamp at Fast (3)
        {"start": 5560, "end": 5565, "keys": ["LEFT"]},   # Back to Norm (2)
        {"start": 5660, "end": 5665, "keys": ["B"]},      # Exit Config
    ])
    sel_addr = f"0x{generic_buf_addr + 0x2a:08x}"
    max_addr = f"0x{generic_buf_addr + 0x34:08x}"
    probes = _story_autoplay_probes() + [
        {"address": sel_addr, "size": 2},  # gConfigUiState->selectedOptionIdx
        {"address": max_addr, "size": 2},  # gConfigUiState->maxOption
    ]
    return {
        "schema_version": 1,
        "name": "story-autoplay-config-menu",
        "description": "Prologue Options/Config Story Auto-Play row navigation, cycling, and persistence.",
        "frames": frames,
        "checkpoints": [
            {"name": "row14-initial-off", "frame": 5200, "framebuffer": False, "probes": probes},
            {"name": "row14-slow", "frame": 5290, "framebuffer": False, "probes": probes},
            {"name": "row14-norm", "frame": 5370, "framebuffer": False, "probes": probes},
            {"name": "row14-fast", "frame": 5450, "framebuffer": False, "probes": probes},
            {"name": "row14-fast-clamped", "frame": 5530, "framebuffer": False, "probes": probes},
            {"name": "row14-left-norm", "frame": 5620, "framebuffer": False, "probes": probes},
            {"name": "config-exited-persisted", "frame": 5820, "framebuffer": False, "probes": probes},
        ],
    }


def _story_bits(cp: dict[str, int]) -> int:
    return (cp["gPlaySt+0x43"] >> 3) & 0x3


def _assert_eq(label: str, actual: int, expected: int) -> None:
    if actual != expected:
        raise StoryAutoPlayCheckError(f"{label}: expected {expected}, got {actual}")


def _verify_enabled_runtime(rom: Path, elf: Path, work_dir: Path) -> None:
    syms = _elf_symbols(elf)
    talk_state_addr = syms["sTalkStateCore"]
    str_key = f"0x{talk_state_addr:08x}"

    cut = _run_scenario(
        rom, elf, _prologue_cutscene_scenario(talk_state_addr, include_start_skip=True),
        work_dir, "enabled-cutscene",
    )
    cut_no_start = _run_scenario(
        rom, elf, _prologue_cutscene_scenario(talk_state_addr, include_start_skip=False),
        work_dir, "enabled-cutscene-no-start",
    )

    c_entry = cut["off-default-entry"]
    c0 = cut["off-default-held"]
    if c_entry[str_key] == 0:
        raise StoryAutoPlayCheckError("sTalkStateCore.str unexpectedly NULL at off-default-entry")
    _assert_eq("enabled.cutscene.off.strUnchangedAcross140Frames", c0[str_key], c_entry[str_key])
    _assert_eq("enabled.cutscene.off.featureEnabled", c0["gExpansionStoryAutoPlayProbe+0x00"], 1)
    _assert_eq("enabled.cutscene.off.storyBits", _story_bits(c0), 0)
    _assert_eq("enabled.cutscene.off.activeMode", c0["gExpansionStoryAutoPlayProbe+0x01"], 0)
    _assert_eq("enabled.cutscene.off.indicatorVisible", c0["gExpansionStoryAutoPlayProbe+0x03"], 0)
    _assert_eq("enabled.cutscene.off.autoAdvanceCount", c0["gExpansionStoryAutoPlayProbe+0x08"], 0)

    c1 = cut["toggled-on-indicator"]
    _assert_eq("enabled.cutscene.on.storyBits", _story_bits(c1), 2)
    _assert_eq("enabled.cutscene.on.activeMode", c1["gExpansionStoryAutoPlayProbe+0x01"], 2)
    _assert_eq("enabled.cutscene.on.indicatorVisible", c1["gExpansionStoryAutoPlayProbe+0x03"], 1)
    _assert_eq("enabled.cutscene.on.toggleOnCount", c1["gExpansionStoryAutoPlayProbe+0x04"], 1)
    _assert_eq("enabled.cutscene.on.toggleOffCount", c1["gExpansionStoryAutoPlayProbe+0x06"], 0)
    _assert_eq("enabled.cutscene.on.stillOnPage1BeforeDelay", c1[str_key], c0[str_key])

    c_p2 = cut["auto-advanced-page2"]
    if c_p2["gExpansionStoryAutoPlayProbe+0x08"] < 1:
        raise StoryAutoPlayCheckError(
            f"expected >= 1 auto-advance by frame 3200, got {c_p2['gExpansionStoryAutoPlayProbe+0x08']}"
        )
    if c_p2[str_key] == c0[str_key]:
        raise StoryAutoPlayCheckError(
            "sTalkStateCore.str did not advance from page 1 to page 2 during auto-play"
        )
    if c_p2["__framebuffer_hash__"] == c0["__framebuffer_hash__"]:
        raise StoryAutoPlayCheckError(
            "framebuffer did not change from page 1 to page 2 during auto-play"
        )

    c2 = cut["auto-advanced-multi-page"]
    if c2["gExpansionStoryAutoPlayProbe+0x08"] < 2:
        raise StoryAutoPlayCheckError(
            f"expected >= 2 hands-free auto-advances by frame 3600, got {c2['gExpansionStoryAutoPlayProbe+0x08']}"
        )
    _assert_eq("enabled.cutscene.auto.lastAdvanceDelay", c2["gExpansionStoryAutoPlayProbe+0x0e"], 75)
    if c2[str_key] == c_p2[str_key] or c2[str_key] == c0[str_key]:
        raise StoryAutoPlayCheckError(
            "sTalkStateCore.str did not advance across multiple distinct dialogue pages"
        )
    if c2["__framebuffer_hash__"] == c_p2["__framebuffer_hash__"]:
        raise StoryAutoPlayCheckError(
            "framebuffer did not advance past page 2 during multi-page auto-play"
        )

    c3 = cut["toggled-off-mid-cutscene"]
    _assert_eq("enabled.cutscene.off2.storyBits", _story_bits(c3), 0)
    _assert_eq("enabled.cutscene.off2.activeMode", c3["gExpansionStoryAutoPlayProbe+0x01"], 0)
    _assert_eq("enabled.cutscene.off2.indicatorVisible", c3["gExpansionStoryAutoPlayProbe+0x03"], 0)
    _assert_eq("enabled.cutscene.off2.toggleOffCount", c3["gExpansionStoryAutoPlayProbe+0x06"], 1)

    c_wait = cut["off-settled-at-wait"]
    c4 = cut["off-remains-paused"]
    _assert_eq(
        "enabled.cutscene.off2.noExtraAutoAdvance",
        c4["gExpansionStoryAutoPlayProbe+0x08"],
        c3["gExpansionStoryAutoPlayProbe+0x08"],
    )
    _assert_eq("enabled.cutscene.off2.strPaused", c4[str_key], c_wait[str_key])

    c5 = cut["manual-a-advanced"]
    if c5["gExpansionStoryAutoPlayProbe+0x0a"] < 1:
        raise StoryAutoPlayCheckError(
            f"expected manualAdvanceCount >= 1 after A press, got {c5['gExpansionStoryAutoPlayProbe+0x0a']}"
        )
    if c5[str_key] == c4[str_key]:
        raise StoryAutoPlayCheckError(
            "manual A press did not advance sTalkStateCore.str"
        )

    # Verify START actually terminated dialogue/cutscene compared to the no-START control.
    c_skip = cut["post-start-skip"]
    c_skip2 = cut["post-start-skip-settled"]
    c_noskip = cut_no_start["post-start-skip"]
    c_noskip2 = cut_no_start["post-start-skip-settled"]

    _assert_eq("enabled.cutscene.skip.toggleOnCount", c_skip["gExpansionStoryAutoPlayProbe+0x04"], 2)
    _assert_eq("enabled.cutscene.skip.indicatorClearedOnTalkEnd", c_skip["gExpansionStoryAutoPlayProbe+0x03"], 0)
    _assert_eq(
        "enabled.cutscene.skip.noAutoAdvanceAfterSkip",
        c_skip2["gExpansionStoryAutoPlayProbe+0x08"],
        c_skip["gExpansionStoryAutoPlayProbe+0x08"],
    )
    if c_noskip2["gExpansionStoryAutoPlayProbe+0x08"] <= c_skip2["gExpansionStoryAutoPlayProbe+0x08"]:
        raise StoryAutoPlayCheckError(
            "no-START control did not continue auto-advancing past START-skipped run "
            f"(no_start={c_noskip2['gExpansionStoryAutoPlayProbe+0x08']}, "
            f"with_start={c_skip2['gExpansionStoryAutoPlayProbe+0x08']})"
        )
    if c_skip["__framebuffer_hash__"] == c_noskip["__framebuffer_hash__"]:
        raise StoryAutoPlayCheckError(
            "START skip framebuffer matched no-START control; START did not skip the cutscene"
        )

    # Mid-print L toggle during Talk printing -> auto-advances subsequent pages hands-free.
    mid = _run_scenario(
        rom, elf, _prologue_midprint_talk_scenario(talk_state_addr),
        work_dir, "enabled-midprint-talk",
    )
    m_pre = mid["midprint-before-l"]
    m_post = mid["midprint-after-l"]
    m_wait = mid["midprint-page1-wait"]
    m_multi = mid["midprint-auto-multi-page"]
    _assert_eq("enabled.midprint.beforeL.toggleOnCount", m_pre["gExpansionStoryAutoPlayProbe+0x04"], 0)
    _assert_eq("enabled.midprint.afterL.toggleOnCount", m_post["gExpansionStoryAutoPlayProbe+0x04"], 1)
    _assert_eq("enabled.midprint.afterL.activeMode", m_post["gExpansionStoryAutoPlayProbe+0x01"], 2)
    _assert_eq("enabled.midprint.afterL.indicatorVisible", m_post["gExpansionStoryAutoPlayProbe+0x03"], 1)
    _assert_eq("enabled.midprint.afterL.stillPrintingNoAutoYet", m_post["gExpansionStoryAutoPlayProbe+0x08"], 0)
    if m_post[str_key] == m_pre[str_key] or m_wait[str_key] == m_post[str_key]:
        raise StoryAutoPlayCheckError("mid-print scenario did not toggle during active text printing")
    if m_multi["gExpansionStoryAutoPlayProbe+0x08"] < 2:
        raise StoryAutoPlayCheckError(
            f"mid-print L toggle did not auto-advance multiple pages: got {m_multi['gExpansionStoryAutoPlayProbe+0x08']}"
        )
    if m_multi[str_key] == m_wait[str_key] or m_multi["__framebuffer_hash__"] == m_wait["__framebuffer_hash__"]:
        raise StoryAutoPlayCheckError("mid-print L toggle did not advance sTalkStateCore.str / framebuffer")

    # Live Easy Mode Tutorial BoxDialogue L toggle -> hands-free auto-advance and close.
    box = _run_scenario(
        rom, elf, _prologue_easy_box_dialogue_scenario(),
        work_dir, "enabled-easy-box",
    )
    b0 = box["box-open-off"]
    b1 = box["box-toggled-on"]
    b_p2 = box["box-auto-page2"]
    b2 = box["box-auto-closed"]
    _assert_eq("enabled.box.open.featureEnabled", b0["gExpansionStoryAutoPlayProbe+0x00"], 1)
    _assert_eq("enabled.box.open.activeModeOff", b0["gExpansionStoryAutoPlayProbe+0x01"], 0)
    _assert_eq("enabled.box.open.indicatorHidden", b0["gExpansionStoryAutoPlayProbe+0x03"], 0)
    _assert_eq("enabled.box.toggled.activeModeNorm", b1["gExpansionStoryAutoPlayProbe+0x01"], 2)
    _assert_eq("enabled.box.toggled.toggleOnCount", b1["gExpansionStoryAutoPlayProbe+0x04"], 1)
    _assert_eq("enabled.box.toggled.indicatorVisible", b1["gExpansionStoryAutoPlayProbe+0x03"], 1)
    if b_p2["gExpansionStoryAutoPlayProbe+0x08"] < 1:
        raise StoryAutoPlayCheckError(
            f"BoxDialogue did not auto-advance past first [A]: got {b_p2['gExpansionStoryAutoPlayProbe+0x08']}"
        )
    if b2["gExpansionStoryAutoPlayProbe+0x08"] < 2:
        raise StoryAutoPlayCheckError(
            f"BoxDialogue did not auto-advance past both [A] prompts: got {b2['gExpansionStoryAutoPlayProbe+0x08']}"
        )
    _assert_eq("enabled.box.closed.indicatorCleared", b2["gExpansionStoryAutoPlayProbe+0x03"], 0)
    if b_p2["__framebuffer_hash__"] == b0["__framebuffer_hash__"]:
        raise StoryAutoPlayCheckError("BoxDialogue framebuffer did not advance from page 1 to page 2")
    if b2["__framebuffer_hash__"] == b_p2["__framebuffer_hash__"]:
        raise StoryAutoPlayCheckError("BoxDialogue framebuffer did not change after auto-advance close")

    generic_buf = syms["gGenericBuffer"]
    sel_addr = f"0x{generic_buf + 0x2a:08x}"
    max_addr = f"0x{generic_buf + 0x34:08x}"
    cfg = _run_scenario(rom, elf, _prologue_config_scenario(generic_buf), work_dir, "enabled-config")
    _assert_eq("enabled.config.maxOption", cfg["row14-initial-off"][max_addr], 15)
    _assert_eq("enabled.config.selectedIdx", cfg["row14-initial-off"][sel_addr], 14)
    _assert_eq("enabled.config.initialOff", _story_bits(cfg["row14-initial-off"]), 0)
    _assert_eq("enabled.config.slow", _story_bits(cfg["row14-slow"]), 1)
    _assert_eq("enabled.config.norm", _story_bits(cfg["row14-norm"]), 2)
    _assert_eq("enabled.config.fast", _story_bits(cfg["row14-fast"]), 3)
    _assert_eq("enabled.config.fastClamped", _story_bits(cfg["row14-fast-clamped"]), 3)
    _assert_eq("enabled.config.leftNorm", _story_bits(cfg["row14-left-norm"]), 2)
    _assert_eq("enabled.config.persistedAfterExit", _story_bits(cfg["config-exited-persisted"]), 2)


def _verify_disabled_runtime(rom: Path, elf: Path, work_dir: Path) -> None:
    syms = _elf_symbols(elf)
    talk_state_addr = syms["sTalkStateCore"]
    str_key = f"0x{talk_state_addr:08x}"
    cut = _run_scenario(
        rom, elf, _prologue_cutscene_scenario(talk_state_addr, include_start_skip=True),
        work_dir, "disabled-cutscene",
    )
    for cp_name, cp in cut.items():
        _assert_eq(f"disabled.cutscene.{cp_name}.featureEnabled", cp["gExpansionStoryAutoPlayProbe+0x00"], 0)
        _assert_eq(f"disabled.cutscene.{cp_name}.activeMode", cp["gExpansionStoryAutoPlayProbe+0x01"], 0)
        _assert_eq(f"disabled.cutscene.{cp_name}.indicatorVisible", cp["gExpansionStoryAutoPlayProbe+0x03"], 0)
        _assert_eq(f"disabled.cutscene.{cp_name}.toggleOnCount", cp["gExpansionStoryAutoPlayProbe+0x04"], 0)
        _assert_eq(f"disabled.cutscene.{cp_name}.toggleOffCount", cp["gExpansionStoryAutoPlayProbe+0x06"], 0)
        _assert_eq(f"disabled.cutscene.{cp_name}.autoAdvanceCount", cp["gExpansionStoryAutoPlayProbe+0x08"], 0)
        _assert_eq(f"disabled.cutscene.{cp_name}.storyBits", _story_bits(cp), 0)
    # Pressing L on the disabled ROM must leave dialogue frozen on page 1 through frame 3600.
    _assert_eq("disabled.cutscene.lNoOpStrUnchanged", cut["auto-advanced-multi-page"][str_key], cut["off-default-entry"][str_key])

    mid = _run_scenario(
        rom, elf, _prologue_midprint_talk_scenario(talk_state_addr),
        work_dir, "disabled-midprint-talk",
    )
    _assert_eq("disabled.midprint.toggleOnZero", mid["midprint-after-l"]["gExpansionStoryAutoPlayProbe+0x04"], 0)
    _assert_eq("disabled.midprint.autoZero", mid["midprint-auto-multi-page"]["gExpansionStoryAutoPlayProbe+0x08"], 0)
    _assert_eq(
        "disabled.midprint.strFrozenAtPage1",
        mid["midprint-auto-multi-page"][str_key],
        mid["midprint-page1-wait"][str_key],
    )

    box = _run_scenario(
        rom, elf, _prologue_easy_box_dialogue_scenario(),
        work_dir, "disabled-easy-box",
    )
    for cp_name, cp in box.items():
        _assert_eq(f"disabled.box.{cp_name}.featureEnabled", cp["gExpansionStoryAutoPlayProbe+0x00"], 0)
        _assert_eq(f"disabled.box.{cp_name}.toggleOnCount", cp["gExpansionStoryAutoPlayProbe+0x04"], 0)
        _assert_eq(f"disabled.box.{cp_name}.autoAdvanceCount", cp["gExpansionStoryAutoPlayProbe+0x08"], 0)

    generic_buf = syms["gGenericBuffer"]
    sel_addr = f"0x{generic_buf + 0x2a:08x}"
    max_addr = f"0x{generic_buf + 0x34:08x}"
    cfg = _run_scenario(rom, elf, _prologue_config_scenario(generic_buf), work_dir, "disabled-config")
    _assert_eq("disabled.config.maxOption", cfg["row14-initial-off"][max_addr], 14)
    _assert_eq("disabled.config.selectedIdxClamped13", cfg["row14-initial-off"][sel_addr], 13)
    _assert_eq("disabled.config.storyBitsZero", _story_bits(cfg["config-exited-persisted"]), 0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enabled-rom", required=True, type=Path)
    parser.add_argument("--enabled-elf", required=True, type=Path)
    parser.add_argument("--enabled-metadata", required=True, type=Path)
    parser.add_argument("--disabled-rom", required=True, type=Path)
    parser.add_argument("--disabled-elf", required=True, type=Path)
    parser.add_argument("--disabled-metadata", required=True, type=Path)
    parser.add_argument("--config", required=True, choices=("debug", "release"))
    parser.add_argument("--out-dir", required=True, type=Path)
    args = parser.parse_args(argv)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    _verify_metadata_and_symbols(
        args.enabled_elf,
        args.enabled_metadata,
        args.disabled_elf,
        args.disabled_metadata,
        args.config,
    )
    _verify_enabled_runtime(args.enabled_rom, args.enabled_elf, args.out_dir)
    _verify_disabled_runtime(args.disabled_rom, args.disabled_elf, args.out_dir)
    print(
        f"Story Auto-Play runtime checks passed (config={args.config}): "
        f"enabled={args.enabled_rom} disabled={args.disabled_rom}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
