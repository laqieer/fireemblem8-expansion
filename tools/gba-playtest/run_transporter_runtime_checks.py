#!/usr/bin/env python3
"""Deterministic headless libmGBA target-ROM verification for Transporter Tent & Wagon (#716).

Verifies on a built modern banim-package-runtime ROM that spawning an unarmed
CLASS_TENT (0x79) or CLASS_TRANSPORTER_WAGON (0x77) in Chapter 4's scripted
battle selects banim_data[0xC9] / banim_data[0xCA] via GetBattleAnimationId(),
renders and executes the full animated battle (standing -> hit -> HP depletion),
and finishes cleanly without hanging or crashing.

Usage:
    make expansion-modern-banim-package-runtime-check
    python3 tools/gba-playtest/run_transporter_runtime_checks.py \
        --rom build/banim-package-runtime/debug/aapcs/fireemblem8.gba \
        --elf build/banim-package-runtime/debug/aapcs/fireemblem8.elf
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


def verify_transporter_runtime(rom: Path, elf: Path) -> None:
    syms = _resolve_symbols(elf)
    for req in ("gUnitArrayRed", "gBanimIdx", "gBanimIdx_bak", "UnitDef_Ch4Enemy_0"):
        if req not in syms:
            raise RuntimeError(f"missing required ELF symbol {req}")

    gUnitArrayRed = syms["gUnitArrayRed"]
    gBanimIdx = syms["gBanimIdx"]
    gBanimIdx_bak = syms["gBanimIdx_bak"]
    target_off = syms["UnitDef_Ch4Enemy_0"] - 0x08000000

    rom_bytes = bytearray(rom.read_bytes())
    if rom_bytes[target_off + 1] != 0x5F:
        raise RuntimeError(
            f"unexpected UnitDef_Ch4Enemy_0[0].classIndex 0x{rom_bytes[target_off + 1]:02X} (expected CLASS_MOGALL 0x5F)"
        )

    base = json.loads((REPO_ROOT / "tools/gba-playtest/scenarios/combat.json").read_text(encoding="utf-8"))
    reason = gba_playtest.TERMINAL_CONDITION_REASONS[0]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for label, class_id, expected_banim in (
            ("CLASS_TENT", 0x79, 0xC9),
            ("CLASS_TRANSPORTER_WAGON", 0x77, 0xCA),
        ):
            patched = bytearray(rom_bytes)
            patched[target_off + 1] = class_id
            patched[target_off + 12 : target_off + 16] = b"\x00\x00\x00\x00"
            patched_rom = tmp / f"transporter_{label.lower()}.gba"
            patched_rom.write_bytes(patched)

            sc_select = {
                "schema_version": gba_playtest.RUN_UNTIL_SCENARIO_SCHEMA_VERSION,
                "name": f"transporter-{label.lower()}-select",
                "frames": base["frames"],
                "run_until": {
                    "max_frames": 4000,
                    "terminal_conditions": [
                        {
                            "reason": reason,
                            "all": [
                                {
                                    "address": f"0x{gBanimIdx:08x}",
                                    "size": 2,
                                    "operator": "eq",
                                    "value": f"0x{expected_banim:04x}",
                                },
                            ],
                        }
                    ],
                    "checkpoint": {
                        "name": "banim-selected",
                        "framebuffer": False,
                        "probes": [
                            {"address": f"0x{gBanimIdx:08x}", "size": 2},
                            {"address": f"0x{gBanimIdx + 2:08x}", "size": 2},
                            {"address": f"0x{gUnitArrayRed + 0x13:08x}", "size": 1},
                        ],
                    },
                },
            }
            p_sel = tmp / f"sc_select_{label.lower()}.json"
            p_sel.write_text(json.dumps(sc_select), encoding="utf-8")
            res_sel = gba_playtest.capture(patched_rom, gba_playtest.load_scenario(p_sel))
            cp_sel = res_sel["checkpoints"][0]

            sc_done = {
                "schema_version": gba_playtest.RUN_UNTIL_SCENARIO_SCHEMA_VERSION,
                "name": f"transporter-{label.lower()}-complete",
                "frames": base["frames"],
                "run_until": {
                    "max_frames": 4200,
                    "terminal_conditions": [
                        {
                            "reason": reason,
                            "all": [
                                {
                                    "address": f"0x{gBanimIdx_bak:08x}",
                                    "size": 2,
                                    "operator": "eq",
                                    "value": f"0x{expected_banim:04x}",
                                },
                                {
                                    "address": f"0x{gUnitArrayRed:08x}",
                                    "size": 4,
                                    "operator": "eq",
                                    "value": "0x00000000",
                                },
                                {
                                    "address": f"0x{gUnitArrayRed + 0x13:08x}",
                                    "size": 1,
                                    "operator": "eq",
                                    "value": "0x00",
                                },
                            ],
                        }
                    ],
                    "checkpoint": {
                        "name": "banim-complete",
                        "framebuffer": False,
                        "probes": [
                            {"address": f"0x{gBanimIdx_bak:08x}", "size": 2},
                            {"address": f"0x{gUnitArrayRed:08x}", "size": 4},
                            {"address": f"0x{gUnitArrayRed + 0x13:08x}", "size": 1},
                        ],
                    },
                },
            }
            p_done = tmp / f"sc_done_{label.lower()}.json"
            p_done.write_text(json.dumps(sc_done), encoding="utf-8")
            res_done = gba_playtest.capture(patched_rom, gba_playtest.load_scenario(p_done))
            cp_done = res_done["checkpoints"][0]

            if not (3200 < cp_sel["frame"] < 3999):
                raise RuntimeError(
                    f"{label}: expected banim 0x{expected_banim:04X} not selected (stopped at frame {cp_sel['frame']})"
                )
            if not (cp_sel["frame"] < cp_done["frame"] < 4199):
                raise RuntimeError(
                    f"{label}: animated battle did not complete cleanly (select={cp_sel['frame']}, done={cp_done['frame']})"
                )
            print(
                f"PASS {label} (0x{class_id:02X}): selected banim 0x{expected_banim:02X} at frame {cp_sel['frame']}, "
                f"completed full animated battle cleanly at frame {cp_done['frame']}"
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
    args = parser.parse_args()
    verify_transporter_runtime(args.rom, args.elf)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
