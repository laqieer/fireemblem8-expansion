#!/usr/bin/env python3
"""Issue #558 flashcart-safety runtime, header, and negative-control checks.

Invoked by `modern.mk`'s `expansion-modern-flashcart-check` target for each
MODERN_CONFIG (`debug` and `release`, `MODERN_ABI=aapcs`). Verifies:

1. Header & metadata masking (`TC-FLASHCART-002` + `TC-FLASHCART-003`):
   - `EXPANSION_EZFLASH_OMEGA=1` enables both `disable_autosave=1` and
     `flashcart_safe_header=1`, masks `0xA0..0xAB` to `FE8EXPANSION` and
     `0xAC..0xAF` to `BE8X`, passes `verify_rom_header.py`, and keeps
     `BE8X` absent from `ez-flash/omega-kernel`'s Fire Emblem patch/save
     detection set and non-Classic-NES `'F*'` prefixes.
   - `EXPANSION_EZFLASH_OMEGA=0` preserves `FIREEMBLEM2E` / `BE8E` and
     has a distinct `config_fingerprint` with identical `save_compat_epoch`.
2. Headless `libmGBA` gameplay (`TC-FLASHCART-001` + `TC-FLASHCART-003`):
   - Clean-boot Prologue Normal-mode gameplay (`Turn 1` -> `End Turn` ->
     `Turn 2` -> `End Turn` -> `Turn 3`) executes zero automatic suspend
     SRAM writes on the enabled ROM (`0x0e00009a == 0xff`,
     `0x0e0000aa == 0xff`, and exact whole-0x8000-byte `sram_hash` equality
     between `prologue-turn2-start` and `prologue-turn3-start`), while the
     disabled negative control mutates SRAM at every phase and populates
     both `SAVE_ID_SUSPEND` and `SAVE_ID_SUSPEND_ALT`.
   - Manual Map Menu `Suspend -> Yes` on Turn 3 writes a valid
     `SAVEBLOCK_KIND_SUSPEND` slot (`0x0e0000aa == 0x01`) and changes
     `sram_hash`.
   - Soft reset (`A+B+SELECT+START`) + `Resume Chapter` restores Turn 3 and
     cursor `(4, 6)`, clears `gBmSt.just_resumed` back to `0`, leaves SRAM
     byte-for-byte unchanged relative to `manual-suspend-confirmed` on the
     enabled ROM (whereas the disabled ROM writes SRAM again on resume),
     and keeps map cursor movement responsive.
"""

from __future__ import annotations

import argparse
import json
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

import expansion_config as ec  # noqa: E402
import gba_playtest  # noqa: E402
import save_format_tool as sft  # noqa: E402
import verify_rom_header as vrh  # noqa: E402
from probe_bindings import ElfSymbolResolver  # noqa: E402
from test_save_format_tool import make_header, make_image  # noqa: E402


class FlashcartCheckError(RuntimeError):
    """Raised when header, metadata, or libmGBA runtime verification fails."""


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FlashcartCheckError(f"missing metadata JSON: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _verify_headers_and_metadata(
    enabled_rom: Path,
    enabled_meta_path: Path,
    disabled_rom: Path,
    disabled_meta_path: Path,
    config: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    enabled_meta = _load_json(enabled_meta_path)
    disabled_meta = _load_json(disabled_meta_path)

    for label, path in (("enabled ROM", enabled_rom), ("disabled ROM", disabled_rom)):
        if not path.is_file():
            raise FlashcartCheckError(f"missing {label}: {path}")

    project = str(enabled_meta.get("project", "default"))
    project_profile = str(enabled_meta.get("project_profile", "default"))
    disabled_project = str(disabled_meta.get("project", "default"))
    disabled_profile = str(disabled_meta.get("project_profile", "default"))
    if disabled_project != project or disabled_profile != project_profile:
        raise FlashcartCheckError(
            "enabled and disabled builds must share project selection: "
            f"{project}/{project_profile} vs {disabled_project}/{disabled_profile}"
        )

    selection = ec.load_project_selection(REPO_ROOT, project, project_profile)
    project_settings = selection["settings"]
    expected_enabled_title = project_settings.get(
        "EXPANSION_ROM_TITLE", ec.FLASHCART_SAFE_DEFAULT_ROM_TITLE
    )
    expected_enabled_code = project_settings.get(
        "EXPANSION_ROM_GAME_CODE", ec.FLASHCART_SAFE_DEFAULT_ROM_GAME_CODE
    )
    expected_disabled_title = project_settings.get(
        "EXPANSION_ROM_TITLE", ec.DEFAULT_VANILLA_ROM_TITLE
    )
    expected_disabled_code = project_settings.get(
        "EXPANSION_ROM_GAME_CODE", ec.DEFAULT_VANILLA_ROM_GAME_CODE
    )

    expected_enabled = {
        "config_preset": config,
        "abi": "aapcs",
        "disable_autosave": 1,
        "flashcart_safe_header": 1,
        "ezflash_omega": 1,
        "rom_title": expected_enabled_title,
        "rom_game_code": expected_enabled_code,
    }
    for key, expected in expected_enabled.items():
        if enabled_meta.get(key) != expected:
            raise FlashcartCheckError(
                f"enabled metadata {key!r}={enabled_meta.get(key)!r}, expected {expected!r}"
            )

    expected_disabled = {
        "config_preset": config,
        "abi": "aapcs",
        "disable_autosave": 0,
        "flashcart_safe_header": 0,
        "ezflash_omega": 0,
        "rom_title": expected_disabled_title,
        "rom_game_code": expected_disabled_code,
    }
    for key, expected in expected_disabled.items():
        if disabled_meta.get(key) != expected:
            raise FlashcartCheckError(
                f"disabled metadata {key!r}={disabled_meta.get(key)!r}, expected {expected!r}"
            )

    if enabled_meta["config_fingerprint"] == disabled_meta["config_fingerprint"]:
        raise FlashcartCheckError(
            "enabled and disabled builds unexpectedly share config_fingerprint "
            f"{enabled_meta['config_fingerprint']!r}"
        )
    if enabled_meta["save_compat_epoch"] != disabled_meta["save_compat_epoch"]:
        raise FlashcartCheckError(
            "save_compat_epoch drifted between enabled and disabled builds: "
            f"{enabled_meta['save_compat_epoch']!r} vs {disabled_meta['save_compat_epoch']!r}"
        )

    if enabled_meta["rom_game_code"] in ec.FLASHCART_VANILLA_FE_GAME_CODES:
        raise FlashcartCheckError(
            f"enabled game code {enabled_meta['rom_game_code']!r} matches vanilla FE kernel table"
        )
    if enabled_meta["rom_game_code"].startswith("F"):
        raise FlashcartCheckError(
            f"enabled game code {enabled_meta['rom_game_code']!r} uses Classic NES 'F*' prefix"
        )
    if enabled_meta["rom_title"] in ec.FLASHCART_VANILLA_FE_ROM_TITLES:
        raise FlashcartCheckError(
            f"enabled ROM title {enabled_meta['rom_title']!r} matches vanilla FE title"
        )

    vrh.verify_rom_header(
        enabled_rom,
        expected_size=int(enabled_meta["rom_size_bytes"]),
        expected_title=expected_enabled_title,
        expected_game_code=expected_enabled_code,
        expected_maker_code=str(enabled_meta["rom_maker_code"]),
        expected_revision=int(enabled_meta["rom_revision"]),
        expected_metadata=enabled_meta,
    )
    vrh.verify_rom_header(
        disabled_rom,
        expected_size=int(disabled_meta["rom_size_bytes"]),
        expected_title=expected_disabled_title,
        expected_game_code=expected_disabled_code,
        expected_maker_code=str(disabled_meta["rom_maker_code"]),
        expected_revision=int(disabled_meta["rom_revision"]),
        expected_metadata=disabled_meta,
    )
    return enabled_meta, disabled_meta


def _build_scenario_data(config: str) -> dict[str, Any]:
    base_name = f"starter-danger-overlay-negative-modern-{config}.json"
    base_data = json.loads((SCENARIOS_DIR / base_name).read_text(encoding="utf-8"))

    # Reuse the validated Prologue Normal-mode boot cadence up to Turn 1 map control.
    frames: list[dict[str, Any]] = [
        dict(entry) for entry in base_data["frames"] if entry["start"] < 3450
    ]
    # Turn 1: move LEFT to empty tile (3,5), open Map Menu, select End (UP), confirm.
    frames.extend(
        [
            {"start": 3500, "end": 3506, "keys": ["LEFT"]},
            {"start": 3570, "end": 3576, "keys": ["A"]},
            {"start": 3640, "end": 3646, "keys": ["UP"]},
            {"start": 3710, "end": 3716, "keys": ["A"]},
        ]
    )
    for fr in range(4100, 5600, 150):
        frames.append({"start": fr, "end": fr + 6, "keys": ["START"]})

    # Turn 2: move DOWN to empty tile (4,6), open Map Menu, select End (UP), confirm.
    frames.extend(
        [
            {"start": 5740, "end": 5746, "keys": ["DOWN"]},
            {"start": 5810, "end": 5816, "keys": ["A"]},
            {"start": 5880, "end": 5886, "keys": ["UP"]},
            {"start": 5950, "end": 5956, "keys": ["A"]},
        ]
    )
    for fr in range(6200, 7700, 150):
        frames.append({"start": fr, "end": fr + 6, "keys": ["START"]})

    # Turn 3: move DOWN to empty tile (4,6), open Map Menu, navigate UP to Suspend, Yes -> quit.
    # Debug builds include one-click Clear between Suspend and End, requiring 3 UP presses.
    suspend_up_frames = [
        {"start": 8000, "end": 8006, "keys": ["UP"]},
        {"start": 8070, "end": 8076, "keys": ["UP"]},
    ]
    confirm_base = 8140
    if config == "debug":
        suspend_up_frames.append({"start": 8140, "end": 8146, "keys": ["UP"]})
        confirm_base = 8210
    frames.extend(
        [
            {"start": 7850, "end": 7856, "keys": ["DOWN"]},
            {"start": 7920, "end": 7926, "keys": ["A"]},
            *suspend_up_frames,
            {"start": confirm_base, "end": confirm_base + 6, "keys": ["A"]},
            {"start": confirm_base + 130, "end": confirm_base + 136, "keys": ["A"]},
            {"start": confirm_base + 260, "end": confirm_base + 266, "keys": ["A"]},
            # Soft reset -> Title -> Save Menu -> Resume Chapter.
            {"start": 8700, "end": 8760, "keys": ["A", "B", "SELECT", "START"]},
            {"start": 8850, "end": 8855, "keys": ["A"]},
            {"start": 8915, "end": 8920, "keys": ["START"]},
            {"start": 8980, "end": 8985, "keys": ["A"]},
            {"start": 9045, "end": 9050, "keys": ["START"]},
            {"start": 9110, "end": 9115, "keys": ["A"]},
            {"start": 9175, "end": 9180, "keys": ["START"]},
            {"start": 9240, "end": 9245, "keys": ["A"]},
        ]
    )
    if config == "debug":
        frames.extend(
            [
                {"start": 9305, "end": 9310, "keys": ["START"]},
                {"start": 9380, "end": 9386, "keys": ["A"]},
            ]
        )
    frames.append({"start": 9700, "end": 9706, "keys": ["RIGHT"]})

    common_probes = [
        {"address": "gBoolSramWorking", "size": 1},
        {"address": "gBmMapSize+0x00", "size": 2},
        {"address": "gPlaySt+0x0e", "size": 1},
        {"address": "gPlaySt+0x0f", "size": 1},
        {"address": "gPlaySt+0x10", "size": 2},
        {"address": "gPlaySt+0x42", "size": 1},
        {"address": "gBmSt+0x01", "size": 1},
        {"address": "gBmSt+0x14", "size": 2},
        {"address": "gBmSt+0x16", "size": 2},
        {"address": "gBmSt+0x3c", "size": 1},
        {"address": "0x0e00009a", "size": 1},
        {"address": "0x0e0000aa", "size": 1},
    ]

    checkpoint_specs = (
        ("prologue-turn1-start", 3450),
        ("prologue-turn2-start", 5700),
        ("prologue-turn3-start", 7800),
        ("manual-suspend-confirmed", 8650),
        ("post-soft-reset-boot", 8800),
        ("resumed-turn3", 9620),
        ("after-resume-cursor-move", 9800),
    )

    return {
        "schema_version": 1,
        "name": f"flashcart-safety-{config}",
        "description": (
            f"Issue #558 clean-boot Prologue Normal-mode autosave suppression and "
            f"manual Suspend/Resume verification ({config})."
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


def _assert_common_gameplay(
    label: str,
    checkpoints: dict[str, dict[str, Any]],
) -> None:
    t1 = _probe_map(checkpoints["prologue-turn1-start"])
    t2 = _probe_map(checkpoints["prologue-turn2-start"])
    t3 = _probe_map(checkpoints["prologue-turn3-start"])
    susp = _probe_map(checkpoints["manual-suspend-confirmed"])
    boot = _probe_map(checkpoints["post-soft-reset-boot"])
    resumed = _probe_map(checkpoints["resumed-turn3"])
    moved = _probe_map(checkpoints["after-resume-cursor-move"])

    for name, probes in (("turn1", t1), ("turn2", t2), ("turn3", t3)):
        if probes["gBoolSramWorking"] != 1:
            raise FlashcartCheckError(
                f"{label} {name}: gBoolSramWorking={probes['gBoolSramWorking']} (expected 1)"
            )
    if (
        t1["gPlaySt+0x0e"] != 0
        or t1["gPlaySt+0x0f"] != 0
        or t1["gPlaySt+0x10"] != 1
        or t1["gPlaySt+0x42"] != 0x20
    ):
        raise FlashcartCheckError(f"{label} turn1 unexpected PlaySt state: {t1}")
    if t2["gPlaySt+0x0f"] != 0 or t2["gPlaySt+0x10"] != 2:
        raise FlashcartCheckError(f"{label} turn2 unexpected PlaySt state: {t2}")
    if t3["gPlaySt+0x0f"] != 0 or t3["gPlaySt+0x10"] != 3:
        raise FlashcartCheckError(f"{label} turn3 unexpected PlaySt state: {t3}")
    if susp["gBmSt+0x14"] != 4 or susp["gBmSt+0x16"] != 6:
        raise FlashcartCheckError(f"{label} suspend unexpected cursor: {susp}")
    if boot["gBmMapSize+0x00"] != 0 or boot["gPlaySt+0x10"] != 0:
        raise FlashcartCheckError(f"{label} soft reset did not clear active map: {boot}")
    if (
        resumed["gBmMapSize+0x00"] != 15
        or resumed["gPlaySt+0x0e"] != 0
        or resumed["gPlaySt+0x0f"] != 0
        or resumed["gPlaySt+0x10"] != 3
        or resumed["gBmSt+0x14"] != 4
        or resumed["gBmSt+0x16"] != 6
        or resumed["gBmSt+0x3c"] != 0
    ):
        raise FlashcartCheckError(f"{label} resumed state mismatch: {resumed}")
    if (
        moved["gBmSt+0x01"] != 0
        or moved["gBmSt+0x14"] != 5
        or moved["gBmSt+0x16"] != 6
    ):
        raise FlashcartCheckError(f"{label} post-resume cursor move failed: {moved}")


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
        raise FlashcartCheckError(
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
    project = str(enabled_meta.get("project", "default"))
    if project != "default":
        raise FlashcartCheckError(
            f"run_flashcart_checks.py runtime scenario targets FE8_PROJECT=default's "
            f"15x10 Prologue map (got FE8_PROJECT={project!r}); build custom projects "
            "with expansion-modern-flashcart-enabled-rom and run their project scenarios"
        )
    for label, path in (("enabled ELF", enabled_elf), ("disabled ELF", disabled_elf)):
        if not path.is_file():
            raise FlashcartCheckError(f"missing {label}: {path}")

    backend = out_dir / "gba-playtest-backend"
    gba_playtest.build_backend(backend)

    sram_seed = out_dir / f"flashcart-seed-{config}.sav"
    _write_seed_sram(sram_seed, enabled_meta)

    scenario_data = _build_scenario_data(config)

    enabled_scenario = gba_playtest.parse_scenario_data(
        scenario_data,
        source=f"flashcart-enabled-{config}",
        symbol_resolver=ElfSymbolResolver(enabled_elf),
    )
    enabled_capture = gba_playtest.capture(
        enabled_rom,
        enabled_scenario,
        sram_image=sram_seed,
        backend_path=backend,
        work_dir=out_dir,
    )
    (out_dir / f"flashcart-enabled-{config}.captured.json").write_text(
        gba_playtest.serialize_fingerprint(enabled_capture),
        encoding="utf-8",
    )

    disabled_scenario = gba_playtest.parse_scenario_data(
        scenario_data,
        source=f"flashcart-disabled-{config}",
        symbol_resolver=ElfSymbolResolver(disabled_elf),
    )
    disabled_capture = gba_playtest.capture(
        disabled_rom,
        disabled_scenario,
        sram_image=sram_seed,
        backend_path=backend,
        work_dir=out_dir,
    )
    (out_dir / f"flashcart-disabled-{config}.captured.json").write_text(
        gba_playtest.serialize_fingerprint(disabled_capture),
        encoding="utf-8",
    )

    en_cps = {cp["name"]: cp for cp in enabled_capture["checkpoints"]}
    dis_cps = {cp["name"]: cp for cp in disabled_capture["checkpoints"]}
    _assert_common_gameplay("enabled", en_cps)
    _assert_common_gameplay("disabled", dis_cps)

    # Positive contract (EXPANSION_DISABLE_AUTOSAVE=1 via EXPANSION_EZFLASH_OMEGA=1):
    # - Neither suspend slot is written automatically at Turn 1, Turn 2, or Turn 3.
    # - Whole-SRAM hash is byte-for-byte unchanged across Turn 2 -> Enemy Phase -> Turn 3.
    for cp_name in ("prologue-turn1-start", "prologue-turn2-start", "prologue-turn3-start"):
        probes = _probe_map(en_cps[cp_name])
        if probes["0x0e00009a"] != 0xFF or probes["0x0e0000aa"] != 0xFF:
            raise FlashcartCheckError(
                f"enabled {cp_name}: automatic suspend wrote SaveBlockInfo "
                f"(0x0e00009a=0x{probes['0x0e00009a']:02x}, 0x0e0000aa=0x{probes['0x0e0000aa']:02x})"
            )

    en_t2_hash = en_cps["prologue-turn2-start"]["sram_hash"]
    en_t3_hash = en_cps["prologue-turn3-start"]["sram_hash"]
    if en_t2_hash != en_t3_hash:
        raise FlashcartCheckError(
            f"enabled: SRAM hash mutated across Turn 2 -> Turn 3 ({en_t2_hash} != {en_t3_hash})"
        )

    en_susp_probes = _probe_map(en_cps["manual-suspend-confirmed"])
    if en_susp_probes["0x0e0000aa"] != 0x01:
        raise FlashcartCheckError(
            f"enabled manual suspend did not write SAVEBLOCK_KIND_SUSPEND: {en_susp_probes}"
        )
    en_susp_hash = en_cps["manual-suspend-confirmed"]["sram_hash"]
    if en_susp_hash == en_t3_hash:
        raise FlashcartCheckError("enabled manual suspend did not modify SRAM hash")

    en_resumed_hash = en_cps["resumed-turn3"]["sram_hash"]
    en_moved_hash = en_cps["after-resume-cursor-move"]["sram_hash"]
    if en_resumed_hash != en_susp_hash or en_moved_hash != en_susp_hash:
        raise FlashcartCheckError(
            "enabled resume triggered unexpected SRAM write "
            f"(suspend={en_susp_hash}, resumed={en_resumed_hash}, moved={en_moved_hash})"
        )

    # Negative control (EXPANSION_EZFLASH_OMEGA=0):
    # - Automatic suspend writes occur on Turn 1, Turn 2 -> Turn 3, and Resume.
    dis_t1_probes = _probe_map(dis_cps["prologue-turn1-start"])
    if dis_t1_probes["0x0e00009a"] != 0x01 and dis_t1_probes["0x0e0000aa"] != 0x01:
        raise FlashcartCheckError(
            f"disabled turn1 negative control did not auto-suspend: {dis_t1_probes}"
        )
    dis_t3_probes = _probe_map(dis_cps["prologue-turn3-start"])
    if dis_t3_probes["0x0e00009a"] != 0x01 or dis_t3_probes["0x0e0000aa"] != 0x01:
        raise FlashcartCheckError(
            f"disabled turn3 negative control missing alternating auto-suspend: {dis_t3_probes}"
        )
    if dis_cps["prologue-turn2-start"]["sram_hash"] == dis_cps["prologue-turn3-start"]["sram_hash"]:
        raise FlashcartCheckError("disabled negative control failed to update SRAM across Turn 2 -> Turn 3")
    if dis_cps["manual-suspend-confirmed"]["sram_hash"] == dis_cps["resumed-turn3"]["sram_hash"]:
        raise FlashcartCheckError("disabled negative control failed to auto-suspend on Resume")

    return {
        "enabled_turn2_sram_hash": en_t2_hash,
        "enabled_turn3_sram_hash": en_t3_hash,
        "enabled_manual_suspend_sram_hash": en_susp_hash,
        "enabled_resumed_sram_hash": en_resumed_hash,
        "disabled_turn2_sram_hash": dis_cps["prologue-turn2-start"]["sram_hash"],
        "disabled_turn3_sram_hash": dis_cps["prologue-turn3-start"]["sram_hash"],
        "disabled_manual_suspend_sram_hash": dis_cps["manual-suspend-confirmed"]["sram_hash"],
        "disabled_resumed_sram_hash": dis_cps["resumed-turn3"]["sram_hash"],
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
        enabled_meta, disabled_meta = _verify_headers_and_metadata(
            args.enabled_rom,
            args.enabled_metadata,
            args.disabled_rom,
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
    except (FlashcartCheckError, vrh.RomHeaderError, vrh.ExpansionMetadataError, gba_playtest.PlaytestError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    report = {
        "config": args.config,
        "enabled_title": enabled_meta["rom_title"],
        "enabled_game_code": enabled_meta["rom_game_code"],
        "enabled_fingerprint": enabled_meta["config_fingerprint"],
        "disabled_title": disabled_meta["rom_title"],
        "disabled_game_code": disabled_meta["rom_game_code"],
        "disabled_fingerprint": disabled_meta["config_fingerprint"],
        "save_compat_epoch": enabled_meta["save_compat_epoch"],
        **runtime_summary,
    }
    (args.out_dir / f"flashcart-check-{args.config}.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        f"flashcart check passed ({args.config}): "
        f"enabled={enabled_meta['rom_title']}/{enabled_meta['rom_game_code']} "
        f"(Turn2==Turn3 SRAM {runtime_summary['enabled_turn3_sram_hash']}, "
        f"ManualSuspend==Resume {runtime_summary['enabled_resumed_sram_hash']}) "
        f"vs disabled={disabled_meta['rom_title']}/{disabled_meta['rom_game_code']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
