#!/usr/bin/env python3
"""Deterministic headless libmGBA target-ROM verification for Transporter Tent & Wagon (#716).

Verifies on a built modern banim-package-runtime ROM that spawning an unarmed
CLASS_TENT (0x79) or CLASS_TRANSPORTER_WAGON (0x77) in Chapter 4's scripted
battle actually enters, executes, and exits the full-screen battle animation
engine (not map-combat fallback):

  1. ENTRY    : gBanimIdx[0] == 0xC9/0xCA, live AIS gAnims[0] != 0,
                gEkrBattleEndFlag == 0, and full-screen HP gauge gEkrGaugeHp[0] == 15.
  2. DEPLETED : while still inside the battle animation (gAnims[0] != 0,
                gEkrBattleEndFlag == 0), gEkrGaugeHp[0] drains to 0 (proving
                hit + C01 HP depletion ran).
  3. EXIT     : gEkrBattleEndFlag == 1 (EkrBattle exited cleanly),
                gBanimIdx_bak[0] == 0xC9/0xCA, and target unit cleanly cleared.
  4. NEGATIVE : when run against a non-forced ROM where START@3250 falls back
                to map combat, neither ENTRY (gAnims[0] != 0 & gEkrGaugeHp[0] == 15)
                nor gEkrBattleEndFlag == 1 is ever reached.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools" / "gba-playtest"))

import gba_playtest  # noqa: E402


def _resolve_symbols(elf: Path) -> dict[str, int]:
    nm = subprocess.check_output(["arm-none-eabi-nm", str(elf)], text=True)
    syms: dict[str, int] = {}
    for line in nm.splitlines():
        parts = line.split()
        if len(parts) == 3:
            syms[parts[2]] = int(parts[0], 16)
    return syms


def _patch_ch4_unit(rom: Path, target_off: int, class_id: int, out_path: Path) -> None:
    rom_bytes = bytearray(rom.read_bytes())
    if rom_bytes[target_off + 1] != 0x5F:
        raise RuntimeError(
            f"{rom}: unexpected UnitDef_Ch4Enemy_0[0].classIndex 0x{rom_bytes[target_off + 1]:02X} (expected 0x5F)"
        )
    rom_bytes[target_off + 1] = class_id
    rom_bytes[target_off + 12 : target_off + 16] = b"\x00\x00\x00\x00"
    out_path.write_bytes(rom_bytes)


def _run_condition(
    tmp: Path,
    rom: Path,
    frames: list[dict],
    name: str,
    max_frames: int,
    conditions: list[dict],
    probes: list[dict],
) -> tuple[bool, str | None, dict]:
    reason = gba_playtest.TERMINAL_CONDITION_REASONS[0]
    sc = {
        "schema_version": gba_playtest.RUN_UNTIL_SCENARIO_SCHEMA_VERSION,
        "name": name,
        "frames": frames,
        "run_until": {
            "max_frames": max_frames,
            "terminal_conditions": [{"reason": reason, "all": conditions}],
            "checkpoint": {
                "name": name,
                "framebuffer": False,
                "probes": probes,
            },
        },
    }
    sc_path = tmp / f"{name}.json"
    sc_path.write_text(json.dumps(sc), encoding="utf-8")
    res = gba_playtest.capture(rom, gba_playtest.load_scenario(sc_path))
    cp = res["checkpoints"][0]
    term_reason = res.get("terminal", {}).get("reason")
    return term_reason == reason, term_reason, cp


def verify_transporter_runtime(
    rom: Path,
    elf: Path,
    map_combat_rom: Path | None = None,
    map_combat_elf: Path | None = None,
) -> None:
    if (map_combat_rom is None) != (map_combat_elf is None):
        raise ValueError("--map-combat-rom and --map-combat-elf must be provided together")
    syms = _resolve_symbols(elf)
    for req in (
        "gUnitArrayRed",
        "gBanimIdx",
        "gBanimIdx_bak",
        "gAnims",
        "gEkrGaugeHp",
        "gEkrBattleEndFlag",
        "UnitDef_Ch4Enemy_0",
    ):
        if req not in syms:
            raise RuntimeError(f"missing required ELF symbol {req}")

    gUnitArrayRed = syms["gUnitArrayRed"]
    gBanimIdx = syms["gBanimIdx"]
    gBanimIdx_bak = syms["gBanimIdx_bak"]
    gAnims = syms["gAnims"]
    gEkrGaugeHp = syms["gEkrGaugeHp"]
    gEkrBattleEndFlag = syms["gEkrBattleEndFlag"]
    target_off = syms["UnitDef_Ch4Enemy_0"] - 0x08000000

    base = json.loads((REPO_ROOT / "tools/gba-playtest/scenarios/combat.json").read_text(encoding="utf-8"))
    frames = base["frames"]
    common_probes = [
        {"address": f"0x{gBanimIdx:08x}", "size": 2},
        {"address": f"0x{gBanimIdx_bak:08x}", "size": 2},
        {"address": f"0x{gAnims:08x}", "size": 4},
        {"address": f"0x{gEkrGaugeHp:08x}", "size": 2},
        {"address": f"0x{gEkrBattleEndFlag:08x}", "size": 4},
        {"address": f"0x{gUnitArrayRed:08x}", "size": 4},
        {"address": f"0x{gUnitArrayRed + 0x13:08x}", "size": 1},
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for label, class_id, expected_banim in (
            ("CLASS_TENT", 0x79, 0xC9),
            ("CLASS_TRANSPORTER_WAGON", 0x77, 0xCA),
        ):
            patched_rom = tmp / f"transporter_{label.lower()}.gba"
            _patch_ch4_unit(rom, target_off, class_id, patched_rom)

            # 1. ENTRY: real full-screen animation started (gBanimIdx, live gAnims[0] != 0, full-screen HP gauge == 15)
            ok_entry, reason_entry, cp_entry = _run_condition(
                tmp,
                patched_rom,
                frames,
                f"entry-{label.lower()}",
                4000,
                [
                    {"address": f"0x{gBanimIdx:08x}", "size": 2, "operator": "eq", "value": f"0x{expected_banim:04x}"},
                    {"address": f"0x{gAnims:08x}", "size": 4, "operator": "ne", "value": "0x00000000"},
                    {"address": f"0x{gEkrGaugeHp:08x}", "size": 2, "operator": "eq", "value": "0x000f"},
                    {"address": f"0x{gEkrBattleEndFlag:08x}", "size": 4, "operator": "eq", "value": "0x00000000"},
                ],
                common_probes,
            )
            if not ok_entry or not (3200 < cp_entry["frame"] < 3999):
                raise RuntimeError(
                    f"{label}: full-screen battle animation ENTRY failed "
                    f"(reason={reason_entry}, frame={cp_entry['frame']}, probes={cp_entry['probes']})"
                )

            # 2. DEPLETED: while still inside full-screen animation (gAnims[0] != 0, endFlag == 0), HP gauge drains to 0
            ok_dep, reason_dep, cp_dep = _run_condition(
                tmp,
                patched_rom,
                frames,
                f"depleted-{label.lower()}",
                4100,
                [
                    {"address": f"0x{gBanimIdx:08x}", "size": 2, "operator": "eq", "value": f"0x{expected_banim:04x}"},
                    {"address": f"0x{gAnims:08x}", "size": 4, "operator": "ne", "value": "0x00000000"},
                    {"address": f"0x{gEkrGaugeHp:08x}", "size": 2, "operator": "eq", "value": "0x0000"},
                    {"address": f"0x{gEkrBattleEndFlag:08x}", "size": 4, "operator": "eq", "value": "0x00000000"},
                ],
                common_probes,
            )
            if not ok_dep or not (cp_entry["frame"] < cp_dep["frame"] < 4099):
                raise RuntimeError(
                    f"{label}: full-screen animation HP depletion failed "
                    f"(reason={reason_dep}, entry={cp_entry['frame']}, dep={cp_dep['frame']}, probes={cp_dep['probes']})"
                )

            # 3. EXIT: EkrBattle signaled clean completion (gEkrBattleEndFlag == 1) and unit cleared
            ok_exit, reason_exit, cp_exit = _run_condition(
                tmp,
                patched_rom,
                frames,
                f"exit-{label.lower()}",
                4200,
                [
                    {"address": f"0x{gBanimIdx_bak:08x}", "size": 2, "operator": "eq", "value": f"0x{expected_banim:04x}"},
                    {"address": f"0x{gEkrBattleEndFlag:08x}", "size": 4, "operator": "eq", "value": "0x00000001"},
                    {"address": f"0x{gUnitArrayRed:08x}", "size": 4, "operator": "eq", "value": "0x00000000"},
                    {"address": f"0x{gUnitArrayRed + 0x13:08x}", "size": 1, "operator": "eq", "value": "0x00"},
                ],
                common_probes,
            )
            if not ok_exit or not (cp_dep["frame"] < cp_exit["frame"] < 4199):
                raise RuntimeError(
                    f"{label}: battle animation EXIT failed "
                    f"(reason={reason_exit}, dep={cp_dep['frame']}, exit={cp_exit['frame']}, probes={cp_exit['probes']})"
                )

            print(
                f"PASS {label} (0x{class_id:02X}): ENTRY frame={cp_entry['frame']} (banim=0x{expected_banim:02X}, gAnims[0]!=0, gaugeHP=15, endFlag=0) "
                f"-> DEPLETED frame={cp_dep['frame']} (gAnims[0]!=0, gaugeHP=0, endFlag=0) -> EXIT frame={cp_exit['frame']} (endFlag=1)"
            )

        # 4. NEGATIVE CONTROL: map-combat fallback (non-forced ROM where START@3250 skips animations)
        #    MUST resolve the real Ch4 map-combat hit (15/15 -> 15/0 -> removed) AND MUST NOT trigger animated ENTRY!
        if map_combat_rom is not None and map_combat_elf is not None:
            mc_syms = _resolve_symbols(map_combat_elf)
            for req in ("UnitDef_Ch4Enemy_0", "gBanimIdx", "gAnims", "gEkrGaugeHp", "gUnitArrayRed"):
                if req not in mc_syms:
                    raise RuntimeError(f"missing required map-combat ELF symbol {req}")
            mc_off = mc_syms["UnitDef_Ch4Enemy_0"] - 0x08000000
            mc_banim = mc_syms["gBanimIdx"]
            mc_anims = mc_syms["gAnims"]
            mc_gauge = mc_syms["gEkrGaugeHp"]
            mc_red = mc_syms["gUnitArrayRed"]
            mc_max_hp = mc_red + 0x12
            mc_cur_hp = mc_red + 0x13
            mc_probes = [
                {"address": f"0x{mc_banim:08x}", "size": 2},
                {"address": f"0x{mc_anims:08x}", "size": 4},
                {"address": f"0x{mc_gauge:08x}", "size": 2},
                {"address": f"0x{mc_red:08x}", "size": 4},
                {"address": f"0x{mc_max_hp:08x}", "size": 1},
                {"address": f"0x{mc_cur_hp:08x}", "size": 1},
            ]
            for label, class_id, expected_banim in (
                ("CLASS_TENT", 0x79, 0xC9),
                ("CLASS_TRANSPORTER_WAGON", 0x77, 0xCA),
            ):
                mc_patched = tmp / f"mapcombat_{label.lower()}.gba"
                _patch_ch4_unit(map_combat_rom, mc_off, class_id, mc_patched)
                ok_neg, reason_neg, cp_neg = _run_condition(
                    tmp,
                    mc_patched,
                    frames,
                    f"neg-mapcombat-{label.lower()}",
                    3500,
                    [
                        {"address": f"0x{mc_banim:08x}", "size": 2, "operator": "eq", "value": f"0x{expected_banim:04x}"},
                        {"address": f"0x{mc_anims:08x}", "size": 4, "operator": "ne", "value": "0x00000000"},
                        {"address": f"0x{mc_gauge:08x}", "size": 2, "operator": "eq", "value": "0x000f"},
                    ],
                    mc_probes,
                )
                if ok_neg:
                    raise RuntimeError(
                        f"Negative control failed: map-combat {label} falsely satisfied animated ENTRY at frame {cp_neg['frame']}"
                    )
                if reason_neg != "max_frames":
                    raise RuntimeError(
                        f"Negative control failed: map-combat {label} ended abnormally with reason={reason_neg} at frame {cp_neg['frame']}"
                    )

                combat_sc = {
                    "schema_version": 1,
                    "name": f"neg-mapcombat-hit-{label.lower()}",
                    "frames": frames,
                    "checkpoints": [
                        {
                            "name": "enemy-alive-before-fight",
                            "frame": 3285,
                            "framebuffer": False,
                            "probes": [
                                {"address": f"0x{mc_red:08x}", "size": 4},
                                {"address": f"0x{mc_max_hp:08x}", "size": 1},
                                {"address": f"0x{mc_cur_hp:08x}", "size": 1},
                            ],
                        },
                        {
                            "name": "artur-scripted-fight-lethal-hit",
                            "frame": 3296,
                            "framebuffer": False,
                            "probes": [
                                {"address": f"0x{mc_max_hp:08x}", "size": 1},
                                {"address": f"0x{mc_cur_hp:08x}", "size": 1},
                            ],
                        },
                        {
                            "name": "enemy-dead-removed-by-kill",
                            "frame": 3305,
                            "framebuffer": False,
                            "probes": [
                                {"address": f"0x{mc_red:08x}", "size": 4},
                                {"address": f"0x{mc_cur_hp:08x}", "size": 1},
                            ],
                        },
                    ],
                }
                combat_sc_path = tmp / f"neg-mapcombat-hit-{label.lower()}.json"
                combat_sc_path.write_text(json.dumps(combat_sc), encoding="utf-8")
                combat_res = gba_playtest.capture(mc_patched, gba_playtest.load_scenario(combat_sc_path))
                cps_by_name = {cp["name"]: cp for cp in combat_res["checkpoints"]}

                def _probe_map(cp_name: str) -> dict[str, int]:
                    if cp_name not in cps_by_name:
                        raise RuntimeError(f"Negative control stalled: missing checkpoint {cp_name} for {label}")
                    return {p["address"].lower(): int(p["value"], 16) for p in cps_by_name[cp_name]["probes"]}

                alive = _probe_map("enemy-alive-before-fight")
                hit = _probe_map("artur-scripted-fight-lethal-hit")
                killed = _probe_map("enemy-dead-removed-by-kill")
                if (
                    alive.get(f"0x{mc_red:08x}", 0) == 0
                    or alive.get(f"0x{mc_max_hp:08x}") != 0x0F
                    or alive.get(f"0x{mc_cur_hp:08x}") != 0x0F
                    or hit.get(f"0x{mc_max_hp:08x}") != 0x0F
                    or hit.get(f"0x{mc_cur_hp:08x}") != 0x00
                    or killed.get(f"0x{mc_red:08x}") != 0
                    or killed.get(f"0x{mc_cur_hp:08x}") != 0x00
                ):
                    raise RuntimeError(
                        f"Negative control failed for {label}: map-combat hit/kill did not resolve "
                        f"(alive={alive}, hit={hit}, killed={killed})"
                    )
                print(
                    f"PASS NEGATIVE CONTROL {label} (map-combat fallback): Ch4 combat resolved (HP 15->0 + removed) "
                    f"and animated ENTRY never triggered through frame {cp_neg['frame']}"
                )


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Transporter Tent & Wagon live animated battles in libmGBA")
    parser.add_argument(
        "--rom",
        type=Path,
        default=REPO_ROOT / "build/banim-package-runtime/debug/aapcs/fireemblem8.gba",
    )
    parser.add_argument(
        "--elf",
        type=Path,
        default=REPO_ROOT / "build/banim-package-runtime/debug/aapcs/fireemblem8.elf",
    )
    parser.add_argument(
        "--map-combat-rom",
        type=Path,
        default=None,
        help="Optional non-forced ROM to verify map-combat fallback fails the animated ENTRY gate",
    )
    parser.add_argument(
        "--map-combat-elf",
        type=Path,
        default=None,
        help="ELF matching --map-combat-rom",
    )
    args = parser.parse_args()
    if (args.map_combat_rom is None) != (args.map_combat_elf is None):
        parser.error("--map-combat-rom and --map-combat-elf must be provided together")
    verify_transporter_runtime(args.rom, args.elf, args.map_combat_rom, args.map_combat_elf)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
