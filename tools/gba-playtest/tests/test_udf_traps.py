"""Issue #561 regression tests for compiler-emitted `udf` traps and Battle Forecast B-cancel.

Covers:
  - TC-CORE-UDF-002: ELF/object disassembly structural audit ensuring modern
    `arm-none-eabi-gcc -O2` builds emit zero `udf` trap instructions, including
    real compiler negative controls (unfixed NULL deref and ARM `__builtin_trap`)
    and direct `-O2` + C89 compilation checks for all 7 fixed repository C files.
  - TC-CORE-UDF-001: Live `libmGBA` Battle Forecast (`Attack` target selection)
    `B`-cancel runtime verification on built modern debug and release ROMs.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
PLAYTEST_DIR = REPO_ROOT / "tools" / "gba-playtest"
TESTS_DIR = Path(__file__).resolve().parent

for _extra in (str(PLAYTEST_DIR), str(TESTS_DIR)):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import gba_playtest  # noqa: E402
import host_mode  # noqa: E402
import run_udf_checks  # noqa: E402

ARM_CC = shutil.which(os.environ.get("MODERN_CC") or "arm-none-eabi-gcc")
ARM_OBJDUMP = shutil.which(os.environ.get("MODERN_OBJDUMP") or "arm-none-eabi-objdump")
ARM_NM = shutil.which(os.environ.get("MODERN_NM") or "arm-none-eabi-nm")

FIXED_C_SOURCES = (
    "src/bmarena.c",
    "src/bmmenu.c",
    "src/bmunit.c",
    "src/cp_0803E2F4.c",
    "src/mu.c",
    "src/playerphase.c",
    "src/sysutil.c",
)

DEBUG_ROM = host_mode.modern_rom("debug")
DEBUG_ELF = host_mode.modern_elf("debug")
RELEASE_ROM = host_mode.modern_rom("release")
RELEASE_ELF = host_mode.modern_elf("release")


def _build_scratch() -> Path:
    path = REPO_ROOT / "build" / "test-tmp"
    path.mkdir(parents=True, exist_ok=True)
    return path


class UdfScannerTests(unittest.TestCase):
    """Category A (host-only safe): parser and scenario-builder contracts."""

    def test_parse_objdump_detects_thumb_and_arm_udf_and_ignores_symbols(self) -> None:
        sample = "\n".join(
            [
                "Disassembly of section ROM:",
                "",
                "08001000 <udf_named_helper>:",
                " 8001000:\t2000      \tmovs\tr0, #0\t@ comment mentioning udf",
                " 8001002:\t4770      \tbx\tlr",
                "",
                "0803c024 <BackToAttackMenu_RestartMenu>:",
                " 803c024:\t233d      \tmovs\tr3, #61\t@ 0x3d",
                " 803c026:\t781b      \tldrb\tr3, [r3, #0]",
                " 803c028:\tdeff      \tudf\t#255\t@ 0xff",
                "",
                "Disassembly of section .arm_text:",
                "",
                "08090000 <ArmTrapFunc>:",
                " 8090000:\te7f000f0 \tudf\t#0",
            ]
        )
        fn_count, traps = run_udf_checks.parse_objdump_for_udf(sample)
        self.assertEqual(fn_count, 3)
        self.assertEqual(len(traps), 2)
        self.assertEqual(traps[0].section, "ROM")
        self.assertEqual(traps[0].function, "BackToAttackMenu_RestartMenu")
        self.assertEqual(traps[0].address, 0x0803C028)
        self.assertEqual(traps[0].encoding, "deff")
        self.assertEqual(traps[1].section, ".arm_text")
        self.assertEqual(traps[1].function, "ArmTrapFunc")
        self.assertEqual(traps[1].address, 0x08090000)
        self.assertEqual(traps[1].encoding, "e7f000f0")

    def test_parse_objdump_clean_disassembly_returns_zero_traps(self) -> None:
        sample = "\n".join(
            [
                "Disassembly of section ROM:",
                "0803c03c <BackToAttackMenu_RestartMenu>:",
                " 803c03c:\tb510      \tpush\t{r4, lr}",
                " 803c03e:\tf039 fa23 \tbl\t8075488 <ResetIconGraphics>",
                " 803c042:\tbc10      \tpop\t{r4}",
                " 803c044:\tbc01      \tpop\t{r0}",
                " 803c046:\t4700      \tbx\tr0",
            ]
        )
        fn_count, traps = run_udf_checks.parse_objdump_for_udf(sample)
        self.assertEqual(fn_count, 1)
        self.assertEqual(traps, [])

    def test_scenario_builder_uses_semantic_non_framebuffer_checkpoints(self) -> None:
        fake_symbols = {
            "gGameClock": 0x03000014,
            "sProcArray": 0x02024E68,
            "sProc_Menu": 0x085B64D0,
            "sProc_MenuItem": 0x085B64E0,
            "gProcCmd_MenuItemPanel": 0x085B64F0,
            "gProcScr_TargetSelection": 0x085B6500,
            "gProcScr_BKSEL": 0x085A0434,
            "gProcScr_Bmmenu_0": 0x0859D100,
            "sProcScr_MoveLimitView": 0x0859AD00,
        }
        for config in ("debug", "release"):
            with self.subTest(config=config):
                scenario = run_udf_checks.build_battle_forecast_cancel_scenario(
                    config, fake_symbols
                )
                names = [cp["name"] for cp in scenario["checkpoints"]]
                self.assertEqual(
                    names,
                    [
                        "turn1-start",
                        "unit-action-menu",
                        "weapon-select-menu",
                        "battle-forecast",
                        "after-forecast-cancel",
                        "after-weapon-cancel",
                        "after-action-cancel",
                        "after-full-cancel-move",
                    ],
                )
                for cp in scenario["checkpoints"]:
                    self.assertFalse(cp["framebuffer"])
                    self.assertTrue(cp["probes"])


class CompilerUdfRegressionTests(unittest.TestCase):
    """Category A (host-only safe): real arm-none-eabi-gcc -O2 + objdump checks."""

    def _require_arm_tools(self) -> None:
        if ARM_CC is None or ARM_OBJDUMP is None:
            raise unittest.SkipTest("arm-none-eabi-gcc/objdump not available")

    def test_unfixed_null_deref_emits_udf_and_fixed_guard_eliminates_it(self) -> None:
        self._require_arm_tools()
        with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
            tmp_path = Path(tmp)
            common = (
                "struct MenuItem { unsigned char pad[61]; unsigned char availability; };\n"
                "extern void MenuFrozenHelpBox(void *menu, int msg);\n"
                "extern unsigned char StartWeaponSelect(void *menu, struct MenuItem *item);\n"
            )
            unfixed_src = tmp_path / "unfixed.c"
            unfixed_obj = tmp_path / "unfixed.o"
            unfixed_src.write_text(
                common
                + "static unsigned char Attack(void *menu, struct MenuItem *item) {\n"
                + "    if (item->availability == 2) { MenuFrozenHelpBox(menu, 0x858); return 1; }\n"
                + "    return StartWeaponSelect(menu, item);\n"
                + "}\n"
                + "void BackToAttackMenu_RestartMenu(void) { Attack((void *)0, (struct MenuItem *)0); }\n",
                encoding="utf-8",
            )
            res = subprocess.run(
                [
                    ARM_CC,
                    "-mthumb",
                    "-mcpu=arm7tdmi",
                    "-mabi=aapcs",
                    "-std=gnu89",
                    "-O2",
                    "-c",
                    str(unfixed_src),
                    "-o",
                    str(unfixed_obj),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            with self.assertRaises(run_udf_checks.UdfCheckError) as ctx:
                run_udf_checks.verify_elf_no_udf(unfixed_obj, objdump=ARM_OBJDUMP)
            self.assertIn("BackToAttackMenu_RestartMenu", str(ctx.exception))

            fixed_src = tmp_path / "fixed.c"
            fixed_obj = tmp_path / "fixed.o"
            fixed_src.write_text(
                common
                + "static unsigned char Attack(void *menu, struct MenuItem *item) {\n"
                + "    if (item != (struct MenuItem *)0 && item->availability == 2) {\n"
                + "        MenuFrozenHelpBox(menu, 0x858); return 1;\n"
                + "    }\n"
                + "    return StartWeaponSelect(menu, item);\n"
                + "}\n"
                + "void BackToAttackMenu_RestartMenu(void) { Attack((void *)0, (struct MenuItem *)0); }\n",
                encoding="utf-8",
            )
            res_fixed = subprocess.run(
                [
                    ARM_CC,
                    "-mthumb",
                    "-mcpu=arm7tdmi",
                    "-mabi=aapcs",
                    "-std=gnu89",
                    "-O2",
                    "-c",
                    str(fixed_src),
                    "-o",
                    str(fixed_obj),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_fixed.returncode, 0, res_fixed.stdout + res_fixed.stderr)
            self.assertGreaterEqual(
                run_udf_checks.verify_elf_no_udf(fixed_obj, objdump=ARM_OBJDUMP), 1
            )

    def test_arm_mode_builtin_trap_is_detected(self) -> None:
        self._require_arm_tools()
        with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "arm_trap.c"
            obj = tmp_path / "arm_trap.o"
            src.write_text("void ArmTrapSubject(void) { __builtin_trap(); }\n", encoding="utf-8")
            res = subprocess.run(
                [
                    ARM_CC,
                    "-marm",
                    "-mcpu=arm7tdmi",
                    "-mabi=aapcs",
                    "-O2",
                    "-c",
                    str(src),
                    "-o",
                    str(obj),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            _, traps = run_udf_checks.scan_elf_for_udf(obj, objdump=ARM_OBJDUMP)
            self.assertEqual(len(traps), 1)
            self.assertEqual(traps[0].function, "ArmTrapSubject")

    def test_all_seven_fixed_repo_sources_compile_at_o2_with_zero_udf_and_c89_order(self) -> None:
        self._require_arm_tools()
        include_flags = [
            "-I",
            str(REPO_ROOT / "include"),
            "-I",
            str(REPO_ROOT / "include" / "generated"),
        ]
        with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
            tmp_path = Path(tmp)
            for rel_source in FIXED_C_SOURCES:
                source = REPO_ROOT / rel_source
                obj = tmp_path / (source.stem + ".o")
                with self.subTest(source=rel_source):
                    cmd = [
                        ARM_CC,
                        "-mthumb",
                        "-mcpu=arm7tdmi",
                        "-mthumb-interwork",
                        "-mabi=aapcs",
                        "-std=gnu89",
                        "-O2",
                        "-DFE8_MODERN_BUILD=1",
                        "-Wdeclaration-after-statement",
                        "-Werror=declaration-after-statement",
                        "-Werror=implicit-function-declaration",
                        "-Werror=incompatible-pointer-types",
                        "-c",
                        *include_flags,
                        str(source),
                        "-o",
                        str(obj),
                    ]
                    compiled = subprocess.run(
                        cmd,
                        cwd=str(REPO_ROOT),
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(
                        compiled.returncode,
                        0,
                        f"{rel_source} failed -O2/C89 compile:\n{compiled.stdout}{compiled.stderr}",
                    )
                    fn_count = run_udf_checks.verify_elf_no_udf(obj, objdump=ARM_OBJDUMP)
                    self.assertGreater(fn_count, 0)


@host_mode.live_artifact_testcase("issue #561 modern ELF udf audit and Battle Forecast B-cancel runtime")
class UdfLiveArtifactTests(unittest.TestCase):
    """Category B (tests/host_mode.py): skipped in host-only mode before touching artifacts."""

    def _run_elf_audit(self, elf: Path, label: str) -> None:
        if ARM_OBJDUMP is None:
            raise unittest.SkipTest("arm-none-eabi-objdump not available")
        host_mode.require_built_rom(elf, label)
        fn_count = run_udf_checks.verify_elf_no_udf(elf, objdump=ARM_OBJDUMP)
        self.assertGreater(fn_count, 0)

    def _run_forecast_cancel(self, rom: Path, elf: Path, config: str) -> None:
        if ARM_NM is None:
            raise unittest.SkipTest("arm-none-eabi-nm not available")
        host_mode.require_built_rom(rom, f"modern {config} ROM")
        host_mode.require_built_rom(elf, f"modern {config} ELF")
        with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
            try:
                result = run_udf_checks.verify_battle_forecast_cancel(
                    rom,
                    elf,
                    config,
                    Path(tmp),
                    nm=ARM_NM,
                )
            except gba_playtest.PlaytestError as exc:
                message = str(exc)
                if any(marker in message for marker in host_mode.BACKEND_UNAVAILABLE_MARKERS):
                    raise unittest.SkipTest(
                        f"libmGBA integration skipped explicitly ({config}): {message}"
                    )
                raise
        self.assertEqual(result["final_cursor"], [3, 4])
        self.assertEqual(result["final_lock"], 0)
        self.assertGreater(result["after_cancel_clock"], result["forecast_clock"])

    def test_release_elf_has_zero_udf_traps(self) -> None:
        self._run_elf_audit(RELEASE_ELF, "modern release ELF")

    def test_debug_elf_has_zero_udf_traps(self) -> None:
        self._run_elf_audit(DEBUG_ELF, "modern debug ELF")

    def test_release_battle_forecast_b_cancel_recovers_cleanly(self) -> None:
        self._run_forecast_cancel(RELEASE_ROM, RELEASE_ELF, "release")

    def test_debug_battle_forecast_b_cancel_recovers_cleanly(self) -> None:
        self._run_forecast_cancel(DEBUG_ROM, DEBUG_ELF, "debug")


if __name__ == "__main__":
    unittest.main()
