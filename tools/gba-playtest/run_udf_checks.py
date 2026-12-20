#!/usr/bin/env python3
"""Issue #561 compiler-trap (udf) ELF audit and Battle Forecast B-cancel runtime check.

Invoked by `modern.mk`'s `expansion-modern-udf-check` target for each
MODERN_CONFIG (`debug` and `release`, `MODERN_ABI=aapcs`). Verifies:

1. ELF disassembly structural audit (`TC-CORE-UDF-002`):
   - Disassembles the linked modern ELF with `arm-none-eabi-objdump -d` and
     verifies zero `udf` trap instructions appear anywhere in executable code.
   - Prevents regressions where GCC `-O2` (`-fisolate-erroneous-paths-dereference`)
     compiles NULL dereferences or missing switch defaults into `udf #255`
     (`0xdeff`), which traps the GBA CPU.

2. Headless `libmGBA` Battle Forecast `B`-cancel regression (`TC-CORE-UDF-001`):
   - Clean-boot Prologue Normal-mode gameplay: selects Seth at `(4, 4)`, moves
     to `(8, 5)` adjacent to the enemy Fighter at `(8, 6)`, opens Unit Action
     Menu -> `Attack` -> Weapon Select Menu -> Battle Forecast (`TargetSelection`
     + `BKSEL`), then presses `B` to invoke `AttackMapSelect_Cancel()` ->
     `gProcScr_Bmmenu_0` -> `BackToAttackMenu_RestartMenu()` ->
     `UnitActionMenu_Attack(NULL, NULL)`.
   - Verifies `gProcScr_Bmmenu_0` completes cleanly without trapping, Weapon
     Select Menu (`sProc_Menu` + `gProcCmd_MenuItemPanel`) reopens, further `B`
     presses unwind back to map phase (`gBmSt.lock == 0`), map cursor responds
     to `LEFT` (`(4, 4) -> (3, 4)`), and `gGameClock` advances continuously.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
PLAYTEST_DIR = REPO_ROOT / "tools" / "gba-playtest"
SCENARIOS_DIR = PLAYTEST_DIR / "scenarios"

if str(PLAYTEST_DIR) not in sys.path:
    sys.path.insert(0, str(PLAYTEST_DIR))

import gba_playtest  # noqa: E402
from probe_bindings import ElfSymbolResolver  # noqa: E402

_SECTION_RE = re.compile(r"^Disassembly of section ([^:]+):$")
_FUNCTION_RE = re.compile(r"^[0-9a-fA-F]+ <([^>]+)>:$")
_INSTRUCTION_RE = re.compile(
    r"^\s*([0-9a-fA-F]+):\s+"
    r"([0-9a-fA-F]{4}(?:\s+[0-9a-fA-F]{4})?|[0-9a-fA-F]{8})\s+"
    r"([A-Za-z.][A-Za-z0-9.]*)(?:\s+(.*))?$"
)
_UDF_MNEMONIC_RE = re.compile(
    r"^udf(?:eq|ne|cs|hs|cc|lo|mi|pl|vs|vc|hi|ls|ge|lt|gt|le|al)?$",
    re.IGNORECASE,
)
_UNDEFINED_INSTR_RE = re.compile(
    r"^\s*([0-9a-fA-F]+):\s+"
    r"([0-9a-fA-F]{4}(?:\s+[0-9a-fA-F]{4})?|[0-9a-fA-F]{8})\s+"
    r".*?<UNDEFINED>\s+instruction:\s*(0x[0-9a-fA-F]+)",
    re.IGNORECASE,
)

PROC_SLOT_COUNT = 64
PROC_STRUCT_SIZE = 0x6C

_REQUIRED_RUNTIME_SYMBOLS = (
    "gGameClock",
    "sProcArray",
    "sProc_Menu",
    "sProc_MenuItem",
    "gProcCmd_MenuItemPanel",
    "gProcScr_TargetSelection",
    "gProcScr_BKSEL",
    "gProcScr_Bmmenu_0",
    "sProcScr_MoveLimitView",
)


class UdfCheckError(RuntimeError):
    """Raised when an ELF contains a `udf` trap or runtime cancel check fails."""


@dataclasses.dataclass(frozen=True)
class UdfTrap:
    section: str
    function: str
    address: int
    encoding: str
    instruction: str


def _resolve_tool(explicit: str | None, env_vars: tuple[str, ...], default: str) -> str:
    if explicit:
        return explicit
    for var in env_vars:
        value = os.environ.get(var)
        if value:
            return value
    return default


def parse_objdump_for_udf(disassembly: str) -> tuple[int, list[UdfTrap]]:
    """Parse `objdump -d` output and return `(function_count, udf_traps)`."""
    section = "<unknown>"
    function = "<none>"
    function_count = 0
    traps: list[UdfTrap] = []

    for line in disassembly.splitlines():
        sec_match = _SECTION_RE.match(line)
        if sec_match:
            section = sec_match.group(1)
            continue

        fn_match = _FUNCTION_RE.match(line)
        if fn_match:
            function = fn_match.group(1)
            function_count += 1
            continue

        ins_match = _INSTRUCTION_RE.match(line)
        if not ins_match:
            undef_match = _UNDEFINED_INSTR_RE.match(line)
            if undef_match:
                word = int(undef_match.group(3), 16)
                if (word & 0x0FF000F0) == 0x07F000F0 and (word >> 28) != 0xF:
                    traps.append(
                        UdfTrap(
                            section=section,
                            function=function,
                            address=int(undef_match.group(1), 16),
                            encoding=undef_match.group(2).strip(),
                            instruction=f"<UNDEFINED> instruction: {undef_match.group(3)}",
                        )
                    )
            continue

        address = int(ins_match.group(1), 16)
        encoding = ins_match.group(2).strip()
        mnemonic = ins_match.group(3)
        operands = (ins_match.group(4) or "").strip()

        base_mnemonic = mnemonic.split(".", 1)[0].lower()
        if _UDF_MNEMONIC_RE.match(base_mnemonic):
            instruction = f"{mnemonic} {operands}".strip()
            traps.append(
                UdfTrap(
                    section=section,
                    function=function,
                    address=address,
                    encoding=encoding,
                    instruction=instruction,
                )
            )

    return function_count, traps


def scan_elf_for_udf(
    elf_path: Path,
    *,
    objdump: str | None = None,
) -> tuple[int, list[UdfTrap]]:
    """Disassemble an ARM/Thumb ELF or object file and return all `udf` traps."""
    if not elf_path.is_file():
        raise UdfCheckError(f"missing ELF/object file: {elf_path}")

    tool = _resolve_tool(objdump, ("MODERN_OBJDUMP", "OBJDUMP"), "arm-none-eabi-objdump")
    proc = subprocess.run(
        [tool, "-d", str(elf_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise UdfCheckError(
            f"{tool} -d {elf_path} failed (exit {proc.returncode}): "
            f"{(proc.stderr or proc.stdout).strip()}"
        )

    function_count, traps = parse_objdump_for_udf(proc.stdout)
    if function_count == 0:
        raise UdfCheckError(
            f"{tool} -d {elf_path} produced 0 disassembled functions; "
            "cannot validate absence of udf traps"
        )
    return function_count, traps


def verify_elf_no_udf(
    elf_path: Path,
    *,
    objdump: str | None = None,
) -> int:
    """Assert zero `udf` trap instructions exist in the disassembled ELF."""
    function_count, traps = scan_elf_for_udf(elf_path, objdump=objdump)
    if traps:
        details = "\n".join(
            f"  - {trap.function} @ 0x{trap.address:08x} ({trap.encoding}): {trap.instruction}"
            for trap in traps
        )
        raise UdfCheckError(
            f"found {len(traps)} udf trap instruction(s) in {elf_path}:\n{details}"
        )
    return function_count


def _read_elf_symbols(elf_path: Path, nm: str | None = None) -> dict[str, int]:
    if not elf_path.is_file():
        raise UdfCheckError(f"missing ELF file: {elf_path}")

    tool = _resolve_tool(nm, ("MODERN_NM", "NM"), "arm-none-eabi-nm")
    proc = subprocess.run(
        [tool, "-n", str(elf_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise UdfCheckError(
            f"{tool} -n {elf_path} failed (exit {proc.returncode}): "
            f"{(proc.stderr or proc.stdout).strip()}"
        )

    symbols: dict[str, int] = {}
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) == 3:
            try:
                symbols[parts[2]] = int(parts[0], 16)
            except ValueError:
                continue

    missing = [name for name in _REQUIRED_RUNTIME_SYMBOLS if name not in symbols]
    if missing:
        raise UdfCheckError(
            f"missing required runtime symbols in {elf_path}: {', '.join(missing)}"
        )
    return symbols


def build_battle_forecast_cancel_scenario(
    config: str,
    symbols: dict[str, int],
) -> dict[str, Any]:
    """Build the deterministic Prologue Turn 1 Battle Forecast B-cancel scenario."""
    base_name = f"starter-danger-overlay-negative-modern-{config}.json"
    base_path = SCENARIOS_DIR / base_name
    if not base_path.is_file():
        raise UdfCheckError(f"missing base Prologue scenario: {base_path}")
    base_data = json.loads(base_path.read_text(encoding="utf-8"))

    # Reuse the validated clean-boot Prologue Normal-mode cadence up to Turn 1 control.
    frames: list[dict[str, Any]] = [
        dict(entry) for entry in base_data["frames"] if entry["start"] < 3450
    ]

    # Turn 1: cursor starts on Eirika (4, 5). Select Seth at (4, 4), move to (8, 5)
    # adjacent to enemy Fighter at (8, 6), enter Attack -> Weapon Select -> Battle
    # Forecast, press B to cancel back to Weapon Select, then unwind all menus to
    # map control and move cursor LEFT from (4, 4) to (3, 4).
    inputs = (
        (3480, "UP"),
        (3510, "A"),
        (3545, "DOWN"),
        (3560, "RIGHT"),
        (3575, "RIGHT"),
        (3590, "RIGHT"),
        (3605, "RIGHT"),
        (3625, "A"),
        (3710, "A"),
        (3765, "A"),
        (3820, "B"),
        (3900, "B"),
        (3960, "B"),
        (4010, "B"),
        (4060, "LEFT"),
    )
    for start_frame, key in inputs:
        frames.append({"start": start_frame, "end": start_frame + 4, "keys": [key]})

    clock_addr = f"0x{symbols['gGameClock']:08x}"
    sproc_base = symbols["sProcArray"]

    common_probes: list[dict[str, Any]] = [
        {"address": clock_addr, "size": 4},
        {"address": "gBmSt+0x01", "size": 1},
        {"address": "gBmSt+0x14", "size": 2},
        {"address": "gBmSt+0x16", "size": 2},
        {"address": "gPlaySt+0x0e", "size": 1},
        {"address": "gPlaySt+0x0f", "size": 1},
        {"address": "gPlaySt+0x10", "size": 2},
    ]
    for slot in range(PROC_SLOT_COUNT):
        common_probes.append(
            {"address": f"0x{sproc_base + slot * PROC_STRUCT_SIZE:08x}", "size": 4}
        )

    checkpoint_specs = (
        ("turn1-start", 3450),
        ("unit-action-menu", 3700),
        ("weapon-select-menu", 3755),
        ("battle-forecast", 3810),
        ("after-forecast-cancel", 3890),
        ("after-weapon-cancel", 3950),
        ("after-action-cancel", 4000),
        ("after-full-cancel-move", 4100),
    )

    return {
        "schema_version": 1,
        "name": f"battle-forecast-cancel-{config}",
        "description": (
            f"Issue #561 clean-boot Prologue Turn 1 Battle Forecast B-cancel "
            f"regression check ({config})."
        ),
        "frames": frames,
        "checkpoints": [
            {
                "name": name,
                "frame": frame,
                "framebuffer": False,
                "probes": common_probes,
            }
            for name, frame in checkpoint_specs
        ],
    }


def _active_proc_names(
    probes: dict[str, int],
    sproc_base: int,
    inv_symbols: dict[int, str],
) -> list[str]:
    names: list[str] = []
    for slot in range(PROC_SLOT_COUNT):
        ptr = probes[f"0x{sproc_base + slot * PROC_STRUCT_SIZE:08x}"]
        if ptr:
            names.append(inv_symbols.get(ptr, f"0x{ptr:08x}"))
    return names


def verify_battle_forecast_cancel(
    rom_path: Path,
    elf_path: Path,
    config: str,
    out_dir: Path,
    *,
    nm: str | None = None,
) -> dict[str, Any]:
    """Run live libmGBA Battle Forecast B-cancel regression and assert semantic state."""
    if not rom_path.is_file():
        raise UdfCheckError(f"missing ROM file: {rom_path}")
    if not elf_path.is_file():
        raise UdfCheckError(f"missing ELF file: {elf_path}")

    symbols = _read_elf_symbols(elf_path, nm=nm)
    inv_symbols = {addr: name for name, addr in symbols.items()}
    sproc_base = symbols["sProcArray"]
    clock_key = f"0x{symbols['gGameClock']:08x}"

    out_dir.mkdir(parents=True, exist_ok=True)
    backend = out_dir / "gba-playtest-backend"
    gba_playtest.build_backend(backend)

    scenario_data = build_battle_forecast_cancel_scenario(config, symbols)
    nm_tool = _resolve_tool(nm, ("MODERN_NM", "NM"), "arm-none-eabi-nm")
    scenario = gba_playtest.parse_scenario_data(
        scenario_data,
        source=f"battle-forecast-cancel-{config}",
        symbol_resolver=ElfSymbolResolver(elf_path, nm=nm_tool),
    )
    capture = gba_playtest.capture(
        rom_path,
        scenario,
        backend_path=backend,
        work_dir=out_dir,
    )
    (out_dir / f"battle-forecast-cancel-{config}.captured.json").write_text(
        gba_playtest.serialize_fingerprint(capture),
        encoding="utf-8",
    )

    by_name = {
        cp["name"]: {probe["address"]: int(probe["value"], 16) for probe in cp["probes"]}
        for cp in capture["checkpoints"]
    }

    def procs_at(name: str) -> list[str]:
        return _active_proc_names(by_name[name], sproc_base, inv_symbols)

    t1 = by_name["turn1-start"]
    if (
        t1["gPlaySt+0x0e"] != 0
        or t1["gPlaySt+0x0f"] != 0
        or t1["gPlaySt+0x10"] != 1
        or t1["gBmSt+0x01"] != 0
        or t1["gBmSt+0x14"] != 4
        or t1["gBmSt+0x16"] != 5
    ):
        raise UdfCheckError(f"{config} turn1-start unexpected state: {t1}")

    action_procs = procs_at("unit-action-menu")
    if "sProc_Menu" not in action_procs or "gProcCmd_MenuItemPanel" in action_procs:
        raise UdfCheckError(
            f"{config} unit-action-menu did not open expected Unit Action Menu: {action_procs}"
        )

    weapon_procs = procs_at("weapon-select-menu")
    if (
        "sProc_Menu" not in weapon_procs
        or "gProcCmd_MenuItemPanel" not in weapon_procs
        or "gProcScr_BKSEL" in weapon_procs
    ):
        raise UdfCheckError(
            f"{config} weapon-select-menu did not open Weapon Select Menu: {weapon_procs}"
        )

    forecast = by_name["battle-forecast"]
    forecast_procs = procs_at("battle-forecast")
    if (
        "gProcScr_TargetSelection" not in forecast_procs
        or "gProcScr_BKSEL" not in forecast_procs
        or "sProc_Menu" in forecast_procs
    ):
        raise UdfCheckError(
            f"{config} battle-forecast did not enter Battle Forecast screen: {forecast_procs}"
        )

    after_b = by_name["after-forecast-cancel"]
    after_b_procs = procs_at("after-forecast-cancel")
    if "gProcScr_Bmmenu_0" in after_b_procs:
        raise UdfCheckError(
            f"{config} after-forecast-cancel hung inside gProcScr_Bmmenu_0 "
            f"(BackToAttackMenu_RestartMenu trap): {after_b_procs}"
        )
    if (
        "gProcScr_TargetSelection" in after_b_procs
        or "gProcScr_BKSEL" in after_b_procs
    ):
        raise UdfCheckError(
            f"{config} after-forecast-cancel did not exit Battle Forecast: {after_b_procs}"
        )
    if (
        "sProc_Menu" not in after_b_procs
        or "gProcCmd_MenuItemPanel" not in after_b_procs
    ):
        raise UdfCheckError(
            f"{config} after-forecast-cancel did not reopen Weapon Select Menu: {after_b_procs}"
        )
    if after_b[clock_key] <= forecast[clock_key]:
        raise UdfCheckError(
            f"{config} gGameClock did not advance after B-cancel: "
            f"0x{forecast[clock_key]:x} -> 0x{after_b[clock_key]:x}"
        )

    weapon_cancel_procs = procs_at("after-weapon-cancel")
    if (
        "sProc_Menu" not in weapon_cancel_procs
        or "gProcCmd_MenuItemPanel" in weapon_cancel_procs
    ):
        raise UdfCheckError(
            f"{config} after-weapon-cancel did not return to Unit Action Menu: {weapon_cancel_procs}"
        )

    action_cancel = by_name["after-action-cancel"]
    action_cancel_procs = procs_at("after-action-cancel")
    if (
        action_cancel["gBmSt+0x01"] != 0
        or "sProc_Menu" in action_cancel_procs
        or "sProcScr_MoveLimitView" not in action_cancel_procs
    ):
        raise UdfCheckError(
            f"{config} after-action-cancel did not unlock back to movement selection: "
            f"lock={action_cancel['gBmSt+0x01']} procs={action_cancel_procs}"
        )

    full_cancel = by_name["after-full-cancel-move"]
    full_cancel_procs = procs_at("after-full-cancel-move")
    if (
        full_cancel["gBmSt+0x01"] != 0
        or full_cancel["gBmSt+0x14"] != 3
        or full_cancel["gBmSt+0x16"] != 4
        or full_cancel[clock_key] <= after_b[clock_key]
        or any(
            name in full_cancel_procs
            for name in (
                "gProcScr_Bmmenu_0",
                "gProcScr_TargetSelection",
                "gProcScr_BKSEL",
                "sProc_Menu",
            )
        )
    ):
        raise UdfCheckError(
            f"{config} after-full-cancel-move map control did not recover cleanly: "
            f"lock={full_cancel['gBmSt+0x01']} "
            f"cursor=({full_cancel['gBmSt+0x14']},{full_cancel['gBmSt+0x16']}) "
            f"clock=0x{full_cancel[clock_key]:x} procs={full_cancel_procs}"
        )

    return {
        "config": config,
        "forecast_clock": forecast[clock_key],
        "after_cancel_clock": after_b[clock_key],
        "final_clock": full_cancel[clock_key],
        "final_cursor": [full_cancel["gBmSt+0x14"], full_cancel["gBmSt+0x16"]],
        "final_lock": full_cancel["gBmSt+0x01"],
    }


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Audit compiled modern ELF for zero `udf` trap instructions and verify "
            "live libmGBA Battle Forecast B-cancel responsiveness."
        )
    )
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=False)
    parser.add_argument("--config", choices=("debug", "release"), required=True)
    parser.add_argument("--out-dir", type=Path, required=False)
    parser.add_argument("--objdump", default=None)
    parser.add_argument("--nm", default=None)
    parser.add_argument("--skip-runtime", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)

    function_count = verify_elf_no_udf(args.elf, objdump=args.objdump)
    summary: dict[str, Any] = {
        "elf": str(args.elf),
        "config": args.config,
        "disassembled_functions": function_count,
        "udf_traps": 0,
    }

    if not args.skip_runtime:
        if args.rom is None or args.out_dir is None:
            raise UdfCheckError("--rom and --out-dir are required unless --skip-runtime is set")
        summary["runtime"] = verify_battle_forecast_cancel(
            args.rom,
            args.elf,
            args.config,
            args.out_dir,
            nm=args.nm,
        )

    print(
        f"PASS: issue #561 udf-free ELF and Battle Forecast B-cancel check ({args.config}): "
        + json.dumps(summary, sort_keys=True)
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except UdfCheckError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
