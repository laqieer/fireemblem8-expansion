"""Lifecycle contracts for the issue #62 test-only battle-animation probe."""

from __future__ import annotations

import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
PLAYTEST_DIR = REPO_ROOT / "tools" / "gba-playtest"
for _path in (str(REPO_ROOT), str(PLAYTEST_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from scripts.assets import banim  # noqa: E402
import gba_playtest  # noqa: E402
import run_banim_package_runtime_check as runtime_runner  # noqa: E402

PROBE_STRUCT_FIELDS = (
    "magic",
    "selectionCount",
    "originalIndex",
    "defaultClassId",
    "aliasIndex",
    "modeCount",
    "normalDuration",
    "totalDuration",
    "resourcesReady",
    "battleEntryCount",
    "battleCompleteCount",
    "selectedBattleIndex",
    "runtimeDataConsumeCount",
)


def function_body(source: str, name: str) -> str:
    start = source.index("{}(".format(name))
    opening = source.index("{", start)
    depth = 1
    index = opening + 1
    while depth:
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
        index += 1
    return source[opening + 1:index - 1]


class BanimPackageRuntimeLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.commands = (REPO_ROOT / "src" / "banim-ekrcmd.c").read_text(encoding="utf-8")
        self.intro = (REPO_ROOT / "src" / "banim-ekrbattleintro.c").read_text(encoding="utf-8")
        self.starting = (REPO_ROOT / "src" / "banim-ekrbattlestarting.c").read_text(
            encoding="utf-8"
        )
        self.probe = (REPO_ROOT / "src" / "banim_package_runtime_test.c").read_text(
            encoding="utf-8"
        )
        self.events = (REPO_ROOT / "src" / "eventscr.c").read_text(encoding="utf-8")
        self.main = (REPO_ROOT / "src" / "banim-ekrmain.c").read_text(encoding="utf-8")

    def test_alias_mutation_is_exclusive_to_the_scripted_resolver_path(self):
        self.assertNotIn(
            "BanimPackageRuntimeTest_BeginScriptedBattle",
            function_body(self.commands, "SetBattleScripted"),
        )
        self.assertIn("if (CheckBattleScripted() == true)", self.intro)
        self.assertIn("BanimPackageRuntimeTest_BeginScriptedBattle(", self.intro)
        begin = function_body(self.probe, "BanimPackageRuntimeTest_BeginScriptedBattle")
        self.assertIn("CheckBattleScripted() == false", begin)
        self.assertIn("unitLeft->pClassData->number == CLASS_MOGALL", begin)
        self.assertIn("unitRight->pClassData->number == CLASS_MOGALL", begin)
        self.assertIn(
            "GetBattleAnimationId(unit, BanimPackage_LORM_SP1_PROOF, weapon, &animDefEntry)",
            begin,
        )
        self.assertIn(
            "return gBanimPackageRuntimeTestProbe.selectionCount == 0;",
            function_body(self.probe, "BanimPackageRuntimeTest_ForceFirstScriptedBattle"),
        )
        self.assertIn(
            """#if FE8_BANIM_PACKAGE_RUNTIME_TEST
        if (BanimPackageRuntimeTest_ForceFirstScriptedBattle())""",
            self.events,
        )

    def test_entry_and_completion_use_real_battle_lifecycle_boundaries(self):
        self.assertIn(
            "BanimPackageRuntimeTest_MarkBattleEntry();",
            function_body(self.starting, "BeginAnimsOnBattleAnimations"),
        )
        self.assertNotIn(
            "BanimPackageRuntimeTest_MarkBattleComplete",
            function_body(self.commands, "SetBattleUnscripted"),
        )
        self.assertIn(
            "BanimPackageRuntimeTest_MarkBattleComplete();",
            function_body(self.starting, "EkrMainEndExec"),
        )
        complete = function_body(self.probe, "BanimPackageRuntimeTest_MarkBattleComplete")
        self.assertIn("battleEntryCount == 1", complete)
        self.assertIn(
            "BanimPackageRuntimeTest_MarkRuntimeDataConsumed(",
            function_body(self.main, "UpdateBanimFrame"),
        )

    def test_runtime_runner_has_default_negative_and_scripted_positive_controls(self):
        combat_scenario = gba_playtest.load_scenario(
            PLAYTEST_DIR / "scenarios" / "combat.json"
        )
        default_frame = combat_scenario.checkpoints[0].frame
        self.assertEqual(default_frame, 3285)

        probe_base = 0x0203A000
        alias_index = 251
        original_index = 90
        expected_addresses = [
            probe_base + index * 4 for index in range(len(PROBE_STRUCT_FIELDS))
        ]
        address_to_field = dict(zip(expected_addresses, PROBE_STRUCT_FIELDS))

        build_root = REPO_ROOT / "build"
        build_root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=build_root) as temporary:
            work = Path(temporary)
            staged_root = work / "repo"
            for relative in (
                "assets/banim/lorm_sp1/package.json",
                "assets/banim/lorm_sp1/script.txt",
                "graphics/banim/banim_lorm_sp1_sheet_0.png",
                "tools/gba-playtest/scenarios/combat.json",
            ):
                destination = staged_root / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(REPO_ROOT / relative, destination)

            generated_defs = (
                staged_root
                / "build"
                / "generated"
                / "assets"
                / "banim"
                / "banim_runtime_test_defs.h"
            )
            generated_defs.parent.mkdir(parents=True, exist_ok=True)
            generated_defs.write_text(
                f"#define BANIM_PACKAGE_LORM_SP1_PROOF_INDEX {alias_index}\n",
                encoding="utf-8",
            )

            package = banim.load_package(
                str(staged_root),
                "assets/banim/lorm_sp1/package.json",
                "assets/banim/lorm_sp1/script.txt",
                {
                    "assets/banim/lorm_sp1/package.json",
                    "assets/banim/lorm_sp1/script.txt",
                    "graphics/banim/banim_lorm_sp1_sheet_0.png",
                },
            )
            self.assertEqual(len(package.mode_durations), 5)
            self.assertGreater(package.mode_durations["normal"], 0)

            valid_default = {field: 0 for field in PROBE_STRUCT_FIELDS}
            valid_scripted = {
                "magic": 0x42505431,
                "selectionCount": 1,
                "originalIndex": original_index,
                "defaultClassId": 0x5F,
                "aliasIndex": alias_index,
                "modeCount": len(package.mode_durations),
                "normalDuration": package.mode_durations["normal"],
                "totalDuration": sum(package.mode_durations.values()),
                "resourcesReady": 0x1F,
                "battleEntryCount": 1,
                "battleCompleteCount": 1,
                "selectedBattleIndex": alias_index,
                "runtimeDataConsumeCount": 1,
            }

            fake_rom = work / "fixture.gba"
            fake_elf = work / "fixture.elf"
            out_dir = work / "out"

            def run_with_capture(
                default_probe: dict[str, int],
                scripted_probe: dict[str, int],
            ) -> tuple[int, str, gba_playtest.Scenario]:
                captured_scenarios: list[gba_playtest.Scenario] = []

                def fake_nm(command, *args, **kwargs):
                    self.assertEqual(command, ["arm-none-eabi-nm", "-S", str(fake_elf)])
                    return subprocess.CompletedProcess(
                        command,
                        0,
                        stdout=f"{probe_base:08x} 00000034 B gBanimPackageRuntimeTestProbe\n",
                        stderr="",
                    )

                def fake_capture(rom: Path, scenario: gba_playtest.Scenario, *args, **kwargs):
                    self.assertEqual(rom, fake_rom)
                    captured_scenarios.append(scenario)
                    self.assertEqual(len(scenario.checkpoints), 2)
                    checkpoints = []
                    for checkpoint in scenario.checkpoints:
                        self.assertFalse(checkpoint.framebuffer)
                        if checkpoint.frame == default_frame:
                            probe_values = default_probe
                        elif checkpoint.frame == 4000:
                            probe_values = scripted_probe
                        else:
                            self.fail(f"unexpected checkpoint frame {checkpoint.frame}")
                        self.assertEqual(
                            [probe.address for probe in checkpoint.probes],
                            expected_addresses,
                        )
                        probes = []
                        for probe in checkpoint.probes:
                            self.assertEqual(probe.size, 4)
                            field = address_to_field[probe.address]
                            probes.append(
                                {
                                    "address": probe.binding,
                                    "size": probe.size,
                                    "value": f"0x{probe_values[field]:08x}",
                                }
                            )
                        checkpoints.append(
                            {
                                "frame": checkpoint.frame,
                                "name": checkpoint.name,
                                "probes": probes,
                            }
                        )
                    return {
                        "format_version": gba_playtest.FIXED_FINGERPRINT_FORMAT_VERSION,
                        "scenario": scenario.name,
                        "checkpoints": checkpoints,
                    }

                argv = [
                    "run_banim_package_runtime_check.py",
                    "--rom",
                    str(fake_rom),
                    "--elf",
                    str(fake_elf),
                    "--out-dir",
                    str(out_dir),
                ]
                stdout = io.StringIO()
                with (
                    mock.patch.object(runtime_runner, "REPO_ROOT", staged_root),
                    mock.patch.object(sys, "argv", argv),
                    mock.patch.object(subprocess, "run", side_effect=fake_nm),
                    mock.patch.object(gba_playtest, "capture", side_effect=fake_capture),
                    contextlib.redirect_stdout(stdout),
                ):
                    exit_code = runtime_runner.main()
                self.assertEqual(len(captured_scenarios), 1)
                return exit_code, stdout.getvalue(), captured_scenarios[0]

            exit_code, _output, scenario = run_with_capture(valid_default, valid_scripted)
            self.assertEqual(exit_code, 0)
            self.assertEqual(scenario.inputs, combat_scenario.inputs)
            self.assertEqual(scenario.checkpoints[0].frame, default_frame)
            self.assertEqual(scenario.checkpoints[1].frame, 4000)
            written_scenario = gba_playtest.load_scenario(
                out_dir / "banim-package-runtime.json"
            )
            self.assertEqual(written_scenario, scenario)

            for field in PROBE_STRUCT_FIELDS:
                nonzero_value = 0x42505431 if field == "magic" else 1
                mutated_default = dict(valid_default)
                mutated_default[field] = nonzero_value
                with self.subTest(
                    checkpoint="default-control", field=field, value=nonzero_value
                ):
                    with self.assertRaises(RuntimeError) as raised:
                        run_with_capture(mutated_default, valid_scripted)
                    self.assertIn(field, str(raised.exception))

            invalid_scripted_cases = (
                ("magic", 0),
                ("selectionCount", 0),
                ("selectionCount", 2),
                ("originalIndex", alias_index),
                ("defaultClassId", 0x5E),
                ("aliasIndex", alias_index + 1),
                ("modeCount", len(package.mode_durations) - 1),
                ("normalDuration", package.mode_durations["normal"] + 1),
                ("totalDuration", sum(package.mode_durations.values()) - 1),
                ("resourcesReady", 0x1E),
                ("battleEntryCount", 0),
                ("battleEntryCount", 2),
                ("battleCompleteCount", 0),
                ("battleCompleteCount", 2),
                ("selectedBattleIndex", original_index),
                ("runtimeDataConsumeCount", 0),
                ("runtimeDataConsumeCount", 2),
            )
            for field, bad_value in invalid_scripted_cases:
                mutated_scripted = dict(valid_scripted)
                mutated_scripted[field] = bad_value
                with self.subTest(
                    checkpoint="scripted-battle", field=field, value=bad_value
                ):
                    with self.assertRaises(RuntimeError) as raised:
                        run_with_capture(valid_default, mutated_scripted)
                    self.assertIn(field, str(raised.exception))

    def test_resolve_banim_defs_path_prefers_explicit_then_elf_dir_then_build_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            elf = root / "build" / "banim-package-runtime" / "debug" / "aapcs" / "fireemblem8.elf"
            elf.parent.mkdir(parents=True, exist_ok=True)
            elf.write_bytes(b"\x7fELF")

            # 1. Default project layout: build-root/generated/assets/<slug>/banim/banim_runtime_test_defs.h
            build_root_scoped = (
                root
                / "build"
                / "banim-package-runtime"
                / "generated"
                / "assets"
                / "manifest-slug-custom0-cap0xCD"
                / "banim"
                / "banim_runtime_test_defs.h"
            )
            build_root_scoped.parent.mkdir(parents=True, exist_ok=True)
            build_root_scoped.write_text("#define BANIM_PACKAGE_LORM_SP1_PROOF_INDEX 203\n", encoding="utf-8")

            with mock.patch.object(runtime_runner, "REPO_ROOT", root):
                self.assertEqual(runtime_runner.resolve_banim_defs_path(elf), build_root_scoped)
                self.assertEqual(
                    runtime_runner.generated_define(
                        runtime_runner.resolve_banim_defs_path(elf),
                        "BANIM_PACKAGE_LORM_SP1_PROOF_INDEX",
                    ),
                    203,
                )

                # 2. Multiple retained profiles under build-root fail closed without --banim-defs,
                #    while explicit --banim-defs selects the exact profile unambiguously.
                second_profile = (
                    root
                    / "build"
                    / "banim-package-runtime"
                    / "generated"
                    / "assets"
                    / "manifest-slug-custom1-cap0xCE"
                    / "banim"
                    / "banim_runtime_test_defs.h"
                )
                second_profile.parent.mkdir(parents=True, exist_ok=True)
                second_profile.write_text("#define BANIM_PACKAGE_LORM_SP1_PROOF_INDEX 204\n", encoding="utf-8")
                with self.assertRaises(RuntimeError):
                    runtime_runner.resolve_banim_defs_path(elf)
                self.assertEqual(
                    runtime_runner.resolve_banim_defs_path(elf, explicit=second_profile),
                    second_profile,
                )

                # 3. Selected project layout (assets.mk:30): ELF-directory generated/assets takes precedence
                #    over build-root generated/assets.
                elf_dir_scoped = (
                    elf.parent
                    / "generated"
                    / "assets"
                    / "grado-manifest-custom0-cap0xCD"
                    / "banim"
                    / "banim_runtime_test_defs.h"
                )
                elf_dir_scoped.parent.mkdir(parents=True, exist_ok=True)
                elf_dir_scoped.write_text("#define BANIM_PACKAGE_LORM_SP1_PROOF_INDEX 205\n", encoding="utf-8")
                self.assertEqual(runtime_runner.resolve_banim_defs_path(elf), elf_dir_scoped)


if __name__ == "__main__":
    unittest.main()
