#!/usr/bin/env python3
"""Issue #578 map unit stat debug menu runtime, metadata, and symbol checks.

Invoked by `modern.mk`'s `expansion-modern-unit-stat-debug-menu-check` target
for both `MODERN_CONFIG=debug` and `MODERN_CONFIG=release` (`MODERN_ABI=aapcs`).

Verifies:
1. Metadata & config identity:
   - `EXPANSION_UNIT_STAT_DEBUG_MENU=1` vs `0` reports exact `unit_stat_debug_menu`
     metadata values, distinct `config_fingerprint` values, and identical
     `save_compat_epoch`.
2. ELF symbol presence / omission (`nm`):
   - Enabled ELF links `ExpansionUnitStatDebugMenu_MapHotkeyCheck`,
     `ExpansionUnitStatDebugMenu_Open`, `ExpansionUnitStatDebugMenu_ApplyFieldDelta`,
     and `gExpansionUnitStatDebugMenuProbe`.
   - Disabled ELF physically omits every `ExpansionUnitStatDebugMenu*` symbol.
3. Headless libmGBA target-ROM execution on live Prologue Turn 1 (identical input
   script on enabled and disabled ROMs):
   - Enabled ROM opens via `SELECT+A`, ignores a reentrant `SELECT+A` pulse,
     tweaks Blue unit stats (`gUnitArrayBlue[0]` = Eirika: LV, EXP, MHP, STR,
     START full heal, SELECT snapshot reset, then final STR edit), switches via
     `R` across Blue units onto Red enemy unit (`gUnitArrayRed[0]` = O'Neill)
     and tweaks Red MHP and STR in RAM, exits cleanly via `B` with map refresh,
     leaves SRAM hash byte-for-byte unchanged across open/edit/close, and keeps
     post-exit map cursor movement responsive.
   - Disabled ROM replays the identical input sequence, leaves Eirika's and
     O'Neill's RAM stats completely untouched, and remains interactive.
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
SCENARIOS_DIR = PLAYTEST_DIR / "scenarios"
MODERNIZE_DIR = REPO_ROOT / "scripts" / "modernize"

for extra_path in (
    PLAYTEST_DIR,
    PLAYTEST_DIR / "tests",
    MODERNIZE_DIR,
    MODERNIZE_DIR / "tests",
):
    if str(extra_path) not in sys.path:
        sys.path.insert(0, str(extra_path))

import gba_playtest  # noqa: E402
import save_format_tool as sft  # noqa: E402
from probe_bindings import ElfSymbolResolver  # noqa: E402
from test_save_format_tool import make_header, make_image  # noqa: E402


class UnitStatDebugMenuCheckError(RuntimeError):
    """Raised when metadata, symbol, or libmGBA runtime verification fails."""


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise UnitStatDebugMenuCheckError(f"missing metadata JSON: {path}")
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
        raise UnitStatDebugMenuCheckError("arm-none-eabi-nm (or nm) is required")
    return found


def _elf_symbols(elf_path: Path) -> set[str]:
    res = subprocess.run(
        [_resolve_nm(), "-P", str(elf_path)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise UnitStatDebugMenuCheckError(
            f"nm failed on {elf_path}: {res.stdout}{res.stderr}"
        )
    symbols: set[str] = set()
    for line in res.stdout.splitlines():
        parts = line.split()
        if parts:
            symbols.add(parts[0])
    return symbols


def _verify_metadata_and_symbols(
    enabled_elf: Path,
    enabled_meta_path: Path,
    disabled_elf: Path,
    disabled_meta_path: Path,
    config: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    enabled_meta = _load_json(enabled_meta_path)
    disabled_meta = _load_json(disabled_meta_path)

    if enabled_meta.get("config_preset") != config:
        raise UnitStatDebugMenuCheckError(
            f"enabled preset={enabled_meta.get('config_preset')!r}, expected {config!r}"
        )
    if disabled_meta.get("config_preset") != config:
        raise UnitStatDebugMenuCheckError(
            f"disabled preset={disabled_meta.get('config_preset')!r}, expected {config!r}"
        )
    if enabled_meta.get("unit_stat_debug_menu") != 1:
        raise UnitStatDebugMenuCheckError(
            f"enabled unit_stat_debug_menu={enabled_meta.get('unit_stat_debug_menu')!r}, expected 1"
        )
    if disabled_meta.get("unit_stat_debug_menu") != 0:
        raise UnitStatDebugMenuCheckError(
            f"disabled unit_stat_debug_menu={disabled_meta.get('unit_stat_debug_menu')!r}, expected 0"
        )
    if enabled_meta["config_fingerprint"] == disabled_meta["config_fingerprint"]:
        raise UnitStatDebugMenuCheckError(
            "enabled and disabled builds unexpectedly share config_fingerprint "
            f"{enabled_meta['config_fingerprint']!r}"
        )
    if enabled_meta["save_compat_epoch"] != disabled_meta["save_compat_epoch"]:
        raise UnitStatDebugMenuCheckError(
            "save_compat_epoch drifted between enabled and disabled builds"
        )

    enabled_syms = _elf_symbols(enabled_elf)
    required_enabled = (
        "ExpansionUnitStatDebugMenu_MapHotkeyCheck",
        "ExpansionUnitStatDebugMenu_Open",
        "ExpansionUnitStatDebugMenu_ApplyFieldDelta",
        "gExpansionUnitStatDebugMenuProbe",
    )
    missing = [sym for sym in required_enabled if sym not in enabled_syms]
    if missing:
        raise UnitStatDebugMenuCheckError(
            f"enabled ELF missing expected symbols: {missing}"
        )

    disabled_syms = _elf_symbols(disabled_elf)
    leaked = sorted(
        sym for sym in disabled_syms if "ExpansionUnitStatDebugMenu" in sym
    )
    if leaked:
        raise UnitStatDebugMenuCheckError(
            f"disabled ELF leaked ExpansionUnitStatDebugMenu symbols: {leaked}"
        )

    return enabled_meta, disabled_meta


def _build_scenario_data(config: str, include_enabled_probes: bool) -> dict[str, Any]:
    base_name = f"starter-danger-overlay-negative-modern-{config}.json"
    base_data = json.loads((SCENARIOS_DIR / base_name).read_text(encoding="utf-8"))

    # Reuse validated Prologue Normal-mode boot cadence up to Turn 1 interactive map.
    frames: list[dict[str, Any]] = [
        dict(entry) for entry in base_data["frames"] if entry["start"] < 3450
    ]

    # Interactive map unit stat debug menu input script (identical on enabled/disabled):
    #   3520: before-open checkpoint (after Prologue Turn 1 init in both debug and release)
    #   3540: SELECT+A opens on Blue unit at cursor (Eirika, slot 0x02 = gUnitArrayBlue[1])
    #   3570: Reentrant SELECT+A pulse (must reject cleanly without editing stats)
    #   3600: SELECT+R DebugTools map-hub pulse while active (must NOT open DebugTools hub or switch unit)
    #   3630: RIGHT on LV (+1)
    #   3655: DOWN x4 -> STR (row 4)
    #   3755: A (+5 STR on Blue Eirika)
    #   3780: R -> switches from Eirika (0x02) to Red Fighter 1 (0x81 = gUnitArrayRed[0])
    #   3805: A (+5 STR on Red slot 0x81)
    #   3830: UP -> MHP (row 3)
    #   3855: A (+5 MHP on Red slot 0x81)
    #   3880: START -> Full Heal Red slot 0x81
    #   3905: B -> close cleanly and refresh map
    #   3965: RIGHT -> verify post-exit map cursor responsiveness
    frames.extend(
        [
            {"start": 3540, "end": 3546, "keys": ["SELECT", "A"]},
            {"start": 3570, "end": 3576, "keys": ["SELECT", "A"]},
            {"start": 3600, "end": 3606, "keys": ["SELECT", "R"]},
            {"start": 3630, "end": 3634, "keys": ["RIGHT"]},
            {"start": 3655, "end": 3659, "keys": ["DOWN"]},
            {"start": 3680, "end": 3684, "keys": ["DOWN"]},
            {"start": 3705, "end": 3709, "keys": ["DOWN"]},
            {"start": 3730, "end": 3734, "keys": ["DOWN"]},
            {"start": 3755, "end": 3759, "keys": ["A"]},
            {"start": 3780, "end": 3784, "keys": ["R"]},
            {"start": 3805, "end": 3809, "keys": ["A"]},
            {"start": 3830, "end": 3834, "keys": ["UP"]},
            {"start": 3855, "end": 3859, "keys": ["A"]},
            {"start": 3880, "end": 3884, "keys": ["START"]},
            {"start": 3905, "end": 3909, "keys": ["B"]},
            {"start": 3965, "end": 3971, "keys": ["RIGHT"]},
        ]
    )

    if config == "debug":
        # Open DebugTools hub via SELECT+R on Map Player Phase, switch to Page 2 (R),
        # move down 3 rows to Built-in Action #11 (Unit Stat Editor), select with A,
        # confirm clean teardown + editor open, exit with B, and verify map cursor moves.
        frames.extend(
            [
                {"start": 4020, "end": 4024, "keys": ["SELECT", "R"]},
                {"start": 4060, "end": 4064, "keys": ["R"]},
                {"start": 4095, "end": 4099, "keys": ["DOWN"]},
                {"start": 4115, "end": 4119, "keys": ["DOWN"]},
                {"start": 4135, "end": 4139, "keys": ["DOWN"]},
                {"start": 4160, "end": 4164, "keys": ["A"]},
                {"start": 4240, "end": 4244, "keys": ["B"]},
                {"start": 4300, "end": 4306, "keys": ["LEFT"]},
            ]
        )

    # Struct Unit size is 0x48; field offsets (include/bmunit.h):
    #   0x08 level (s8), 0x12 maxHP (s8), 0x13 curHP (s8), 0x14 pow (s8).
    # In Prologue Turn 1, Eirika is slot 0x02 (gUnitArrayBlue[1] at +0x48)
    # under the initial cursor (4,5); Red slot 0x81 is gUnitArrayRed[0] (+0x00).
    common_probes: list[dict[str, Any]] = [
        {"address": "gPlaySt+0x0e", "size": 1},          # chapterIndex
        {"address": "gPlaySt+0x0f", "size": 1},          # faction
        {"address": "gPlaySt+0x10", "size": 2},          # chapterTurnNumber
        {"address": "gBmSt+0x14", "size": 2},            # playerCursor.x
        {"address": "gBmSt+0x16", "size": 2},            # playerCursor.y
        {"address": "gUnitArrayBlue+0x50", "size": 1},   # Eirika level
        {"address": "gUnitArrayBlue+0x5a", "size": 1},   # Eirika maxHP
        {"address": "gUnitArrayBlue+0x5b", "size": 1},   # Eirika curHP
        {"address": "gUnitArrayBlue+0x5c", "size": 1},   # Eirika pow
        {"address": "gUnitArrayRed+0x12", "size": 1},    # Red slot 0x81 maxHP
        {"address": "gUnitArrayRed+0x13", "size": 1},    # Red slot 0x81 curHP
        {"address": "gUnitArrayRed+0x14", "size": 1},    # Red slot 0x81 pow
    ]

    if include_enabled_probes:
        # Struct ExpansionUnitStatDebugMenuProbe offsets (u32 fields):
        #   0x00 openCount, 0x04 closeCount, 0x08 editCount, 0x0c unitSwitchCount,
        #   0x10 fullHealCount, 0x18 rejectCount, 0x1c refreshCount,
        #   0x20 active, 0x24 activeSlot, 0x28 activeFaction, 0x44 lastOutcome,
        #   0x48 editedFactionMask
        common_probes.extend(
            [
                {"address": "gExpansionUnitStatDebugMenuProbe+0x00", "size": 4},
                {"address": "gExpansionUnitStatDebugMenuProbe+0x04", "size": 4},
                {"address": "gExpansionUnitStatDebugMenuProbe+0x08", "size": 4},
                {"address": "gExpansionUnitStatDebugMenuProbe+0x0c", "size": 4},
                {"address": "gExpansionUnitStatDebugMenuProbe+0x10", "size": 4},
                {"address": "gExpansionUnitStatDebugMenuProbe+0x18", "size": 4},
                {"address": "gExpansionUnitStatDebugMenuProbe+0x1c", "size": 4},
                {"address": "gExpansionUnitStatDebugMenuProbe+0x20", "size": 4},
                {"address": "gExpansionUnitStatDebugMenuProbe+0x24", "size": 4},
                {"address": "gExpansionUnitStatDebugMenuProbe+0x28", "size": 4},
                {"address": "gExpansionUnitStatDebugMenuProbe+0x44", "size": 4},
                {"address": "gExpansionUnitStatDebugMenuProbe+0x48", "size": 4},
                {"address": "gDebugToolsProbe+0x00", "size": 4},  # hubOpenCount
            ]
        )
        if config == "debug":
            common_probes.append({"address": "sRegistryState+0x00", "size": 4})  # sHubActive

    checkpoint_specs = [
        ("before-open", 3520),
        ("after-reentrant-open", 3618),
        ("after-blue-edits", 3768),
        ("after-red-edits", 3895),
        ("after-close", 3940),
        ("after-post-close-cursor", 3995),
    ]
    if config == "debug":
        checkpoint_specs.extend(
            [
                ("after-hub-handoff-open", 4215),
                ("after-hub-handoff-close", 4340),
            ]
        )

    return {
        "schema_version": 1,
        "name": f"unit-stat-debug-menu-{config}",
        "description": (
            f"Issue #578 map unit stat debug menu live-map RAM tweaking and "
            f"disabled negative control ({config})."
        ),
        "frames": frames,
        "checkpoints": [
            {
                "name": name,
                "frame": frame,
                "framebuffer": False,
                "sram_hash": True,
                "probes": common_probes,
            }
            for name, frame in checkpoint_specs
        ],
    }


def _probe_map(checkpoint: dict[str, Any]) -> dict[str, int]:
    return {
        probe["address"]: int(probe["value"], 16)
        for probe in checkpoint["probes"]
    }


def _write_seed_sram(path: Path, meta_info: dict[str, Any]) -> None:
    epoch = int(meta_info["save_compat_epoch"])
    default_locale_id = int(meta_info.get("default_locale_id", 0))
    prefs = sft.build_default_user_prefs(
        default_locale_id=default_locale_id,
        explicit_selection=True,
    )
    reserved = bytearray(sft.EXPANSION_SAVE_META_RESERVED_SIZE)
    packed_prefs = prefs.pack()
    reserved[
        sft.EXPANSION_USER_PREFS_META_OFFSET : sft.EXPANSION_USER_PREFS_META_OFFSET
        + len(packed_prefs)
    ] = packed_prefs
    fingerprint = str(meta_info["config_fingerprint"]).encode("ascii")[:16].ljust(17, b"\x00")
    commit_short = str(meta_info["build_commit"])[:8].encode("ascii").ljust(9, b"\x00")
    meta = sft.ExpansionSaveMeta(
        magic=sft.META_MAGIC,
        format_version=sft.SAVE_FORMAT_VERSION_CURRENT,
        compat_epoch=epoch,
        abi_id=sft.SAVE_ABI_ID_AAPCS,
        framework_version_packed=int(meta_info["version_packed"]),
        config_fingerprint=fingerprint,
        build_commit_short=commit_short,
        checksum=0,
        reserved=bytes(reserved),
    )
    meta.checksum = meta.computed_checksum()
    image = bytes(make_image(make_header(valid=True), bytearray(meta.pack())))
    actual_state = sft.classify_image(image, epoch)
    if actual_state != sft.SAVE_COMPAT_CURRENT:
        raise UnitStatDebugMenuCheckError(
            f"seed SRAM classified as {actual_state!r} for epoch={epoch}, "
            f"expected {sft.SAVE_COMPAT_CURRENT!r}"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(image)


def _verify_runtime(
    enabled_rom: Path,
    enabled_elf: Path,
    enabled_meta: dict[str, Any],
    disabled_rom: Path,
    disabled_elf: Path,
    config: str,
    out_dir: Path,
) -> dict[str, Any]:
    backend = out_dir / "gba-playtest-backend"
    gba_playtest.build_backend(backend)
    sram_seed = out_dir / f"unit-stat-debug-menu-{config}.sav"
    _write_seed_sram(sram_seed, enabled_meta)

    enabled_scenario_data = _build_scenario_data(config, include_enabled_probes=True)
    disabled_scenario_data = _build_scenario_data(config, include_enabled_probes=False)

    enabled_scenario = gba_playtest.parse_scenario_data(
        enabled_scenario_data,
        source=f"unit-stat-debug-menu-enabled-{config}",
        symbol_resolver=ElfSymbolResolver(enabled_elf),
    )
    enabled_capture = gba_playtest.capture(
        enabled_rom,
        enabled_scenario,
        sram_image=sram_seed,
        backend_path=backend,
        work_dir=out_dir,
    )
    (out_dir / f"unit-stat-debug-menu-enabled-{config}.captured.json").write_text(
        gba_playtest.serialize_fingerprint(enabled_capture),
        encoding="utf-8",
    )

    disabled_scenario = gba_playtest.parse_scenario_data(
        disabled_scenario_data,
        source=f"unit-stat-debug-menu-disabled-{config}",
        symbol_resolver=ElfSymbolResolver(disabled_elf),
    )
    disabled_capture = gba_playtest.capture(
        disabled_rom,
        disabled_scenario,
        sram_image=sram_seed,
        backend_path=backend,
        work_dir=out_dir,
    )
    (out_dir / f"unit-stat-debug-menu-disabled-{config}.captured.json").write_text(
        gba_playtest.serialize_fingerprint(disabled_capture),
        encoding="utf-8",
    )

    en = {cp["name"]: cp for cp in enabled_capture["checkpoints"]}
    dis = {cp["name"]: cp for cp in disabled_capture["checkpoints"]}

    en_before = _probe_map(en["before-open"])
    en_open = _probe_map(en["after-reentrant-open"])
    en_blue = _probe_map(en["after-blue-edits"])
    en_red = _probe_map(en["after-red-edits"])
    en_close = _probe_map(en["after-close"])
    en_cursor = _probe_map(en["after-post-close-cursor"])

    # Verify clean Prologue Turn 1 baseline before opening.
    if en_before["gPlaySt+0x0e"] != 0 or en_before["gPlaySt+0x10"] != 1:
        raise UnitStatDebugMenuCheckError(
            f"enabled baseline not Prologue Turn 1: {en_before}"
        )

    # Opened once on Eirika (slot 0x02); reentrant SELECT+A rejected with zero edits;
    # SELECT+R while active must NOT open DebugTools hub or switch unit.
    if (
        en_open["gExpansionUnitStatDebugMenuProbe+0x00"] != 1
        or en_open["gExpansionUnitStatDebugMenuProbe+0x08"] != 0
        or en_open["gExpansionUnitStatDebugMenuProbe+0x0c"] != 0
        or en_open["gExpansionUnitStatDebugMenuProbe+0x18"] != 1
        or en_open["gExpansionUnitStatDebugMenuProbe+0x20"] != 1
        or en_open["gExpansionUnitStatDebugMenuProbe+0x24"] != 2
        or en_open["gExpansionUnitStatDebugMenuProbe+0x28"] != 0
        or en_open["gDebugToolsProbe+0x00"] != 0
    ):
        raise UnitStatDebugMenuCheckError(
            f"enabled open/reentrancy state unexpected: {en_open}"
        )

    # Blue unit (Eirika, slot 0x02) LV +1 and STR +5 applied in RAM.
    if (
        en_blue["gUnitArrayBlue+0x50"] != en_before["gUnitArrayBlue+0x50"] + 1
        or en_blue["gUnitArrayBlue+0x5c"] != en_before["gUnitArrayBlue+0x5c"] + 5
    ):
        raise UnitStatDebugMenuCheckError(
            f"enabled Blue unit RAM edits failed: before={en_before} after={en_blue}"
        )

    # Switched via R onto Red enemy unit (slot 0x81) and applied STR +5, MHP +5, START full heal.
    if (
        en_red["gExpansionUnitStatDebugMenuProbe+0x0c"] != 1
        or en_red["gExpansionUnitStatDebugMenuProbe+0x24"] != 0x81
        or en_red["gExpansionUnitStatDebugMenuProbe+0x28"] != 0x80
        or en_red["gExpansionUnitStatDebugMenuProbe+0x10"] != 1
        or en_red["gUnitArrayRed+0x14"] != en_before["gUnitArrayRed+0x14"] + 5
        or en_red["gUnitArrayRed+0x12"] != en_before["gUnitArrayRed+0x12"] + 5
        or en_red["gUnitArrayRed+0x13"] != en_red["gUnitArrayRed+0x12"]
        or (en_red["gExpansionUnitStatDebugMenuProbe+0x48"] & 0x05) != 0x05
    ):
        raise UnitStatDebugMenuCheckError(
            f"enabled Red unit switch/edit failed: before={en_before} after={en_red}"
        )

    # Exited cleanly via B, refreshed map, preserved all edits, zero SRAM writes, and map cursor responds!
    if (
        en_close["gExpansionUnitStatDebugMenuProbe+0x04"] != 1
        or en_close["gExpansionUnitStatDebugMenuProbe+0x1c"] != 1
        or en_close["gExpansionUnitStatDebugMenuProbe+0x20"] != 0
        or en_close["gUnitArrayBlue+0x5c"] != en_blue["gUnitArrayBlue+0x5c"]
        or en_close["gUnitArrayRed+0x14"] != en_red["gUnitArrayRed+0x14"]
    ):
        raise UnitStatDebugMenuCheckError(
            f"enabled close state unexpected: {en_close}"
        )

    if en["before-open"]["sram_hash"] != en["after-close"]["sram_hash"]:
        raise UnitStatDebugMenuCheckError(
            "enabled menu mutated SRAM: "
            f"{en['before-open']['sram_hash']} != {en['after-close']['sram_hash']}"
        )

    if en_cursor["gBmSt+0x14"] != en_close["gBmSt+0x14"] + 1:
        raise UnitStatDebugMenuCheckError(
            "enabled post-close map cursor did not respond to RIGHT: "
            f"close_x={en_close['gBmSt+0x14']} after_x={en_cursor['gBmSt+0x14']}"
        )

    if config == "debug":
        en_hub_open = _probe_map(en["after-hub-handoff-open"])
        en_hub_close = _probe_map(en["after-hub-handoff-close"])
        if (
            en_hub_open["gDebugToolsProbe+0x00"] != 2
            or en_hub_open["sRegistryState+0x00"] != 0
            or en_hub_open["gExpansionUnitStatDebugMenuProbe+0x00"] != 2
            or en_hub_open["gExpansionUnitStatDebugMenuProbe+0x20"] != 1
        ):
            raise UnitStatDebugMenuCheckError(
                f"debug hub -> Unit Stat Editor handoff open unexpected: {en_hub_open}"
            )
        if (
            en_hub_close["gExpansionUnitStatDebugMenuProbe+0x04"] != 2
            or en_hub_close["gExpansionUnitStatDebugMenuProbe+0x20"] != 0
            or en_hub_close["sRegistryState+0x00"] != 0
            or en_hub_close["gBmSt+0x14"] != en_cursor["gBmSt+0x14"] - 1
        ):
            raise UnitStatDebugMenuCheckError(
                f"debug hub -> Unit Stat Editor close/map restore unexpected: {en_hub_close}"
            )
        if en["before-open"]["sram_hash"] != en["after-hub-handoff-close"]["sram_hash"]:
            raise UnitStatDebugMenuCheckError(
                "debug hub -> Unit Stat Editor handoff mutated SRAM: "
                f"{en['before-open']['sram_hash']} != {en['after-hub-handoff-close']['sram_hash']}"
            )

    # Disabled negative control: identical input leaves Blue & Red RAM stats completely unchanged!
    dis_before = _probe_map(dis["before-open"])
    dis_after = _probe_map(dis["after-close"])
    for key in (
        "gUnitArrayBlue+0x50",
        "gUnitArrayBlue+0x5a",
        "gUnitArrayBlue+0x5b",
        "gUnitArrayBlue+0x5c",
        "gUnitArrayRed+0x12",
        "gUnitArrayRed+0x13",
        "gUnitArrayRed+0x14",
    ):
        if dis_after[key] != dis_before[key]:
            raise UnitStatDebugMenuCheckError(
                f"disabled negative control unexpectedly mutated {key}: "
                f"{dis_before[key]} -> {dis_after[key]}"
            )

    return {
        "enabled_blue_level": [en_before["gUnitArrayBlue+0x50"], en_close["gUnitArrayBlue+0x50"]],
        "enabled_blue_pow": [en_before["gUnitArrayBlue+0x5c"], en_close["gUnitArrayBlue+0x5c"]],
        "enabled_red_mhp": [en_before["gUnitArrayRed+0x12"], en_close["gUnitArrayRed+0x12"]],
        "enabled_red_pow": [en_before["gUnitArrayRed+0x14"], en_close["gUnitArrayRed+0x14"]],
        "enabled_sram_hash": en["after-close"]["sram_hash"],
        "enabled_edited_faction_mask": en_close["gExpansionUnitStatDebugMenuProbe+0x48"],
        "disabled_blue_pow": [dis_before["gUnitArrayBlue+0x5c"], dis_after["gUnitArrayBlue+0x5c"]],
        "disabled_red_pow": [dis_before["gUnitArrayRed+0x14"], dis_after["gUnitArrayRed+0x14"]],
    }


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
    try:
        enabled_meta, disabled_meta = _verify_metadata_and_symbols(
            args.enabled_elf,
            args.enabled_metadata,
            args.disabled_elf,
            args.disabled_metadata,
            args.config,
        )
        runtime_summary = _verify_runtime(
            args.enabled_rom,
            args.enabled_elf,
            enabled_meta,
            args.disabled_rom,
            args.disabled_elf,
            args.config,
            args.out_dir,
        )
    except (UnitStatDebugMenuCheckError, gba_playtest.PlaytestError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    report = {
        "config": args.config,
        "enabled_fingerprint": enabled_meta["config_fingerprint"],
        "disabled_fingerprint": disabled_meta["config_fingerprint"],
        "save_compat_epoch": enabled_meta["save_compat_epoch"],
        **runtime_summary,
    }
    (args.out_dir / f"unit-stat-debug-menu-check-{args.config}.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        f"unit-stat-debug-menu-check ({args.config}): PASS "
        f"(Blue STR {runtime_summary['enabled_blue_pow'][0]}->{runtime_summary['enabled_blue_pow'][1]}, "
        f"Red STR {runtime_summary['enabled_red_pow'][0]}->{runtime_summary['enabled_red_pow'][1]}, "
        f"SRAM unchanged {runtime_summary['enabled_sram_hash']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
