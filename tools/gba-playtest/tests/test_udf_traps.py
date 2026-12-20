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
                " 8090004:\t07f000f0 \tudfeq\t#0",
                " 8090008:\t17f00ff0 \tudfne\t#255",
            ]
        )
        fn_count, traps = run_udf_checks.parse_objdump_for_udf(sample)
        self.assertEqual(fn_count, 3)
        self.assertEqual(len(traps), 4)
        self.assertEqual(traps[0].section, "ROM")
        self.assertEqual(traps[0].function, "BackToAttackMenu_RestartMenu")
        self.assertEqual(traps[0].address, 0x0803C028)
        self.assertEqual(traps[0].encoding, "deff")
        self.assertEqual(traps[1].section, ".arm_text")
        self.assertEqual(traps[1].function, "ArmTrapFunc")
        self.assertEqual(traps[1].address, 0x08090000)
        self.assertEqual(traps[1].encoding, "e7f000f0")
        self.assertEqual(traps[2].instruction, "udfeq #0")
        self.assertEqual(traps[3].instruction, "udfne #255")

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

    def test_arm_conditional_udf_is_detected(self) -> None:
        self._require_arm_tools()
        with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
            tmp_path = Path(tmp)
            asm_src = tmp_path / "arm_cond_udf.s"
            obj = tmp_path / "arm_cond_udf.o"
            asm_src.write_text(
                "\t.arm\n"
                "\t.text\n"
                "\t.global ArmCondUdfSubject\n"
                "ArmCondUdfSubject:\n"
                "\tcmp r0, #0\n"
                "\tudfeq #0\n"
                "\tudfne #255\n"
                "\tbx lr\n",
                encoding="utf-8",
            )
            res = subprocess.run(
                [ARM_CC, "-marm", "-mcpu=arm7tdmi", "-c", str(asm_src), "-o", str(obj)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            _, traps = run_udf_checks.scan_elf_for_udf(obj, objdump=ARM_OBJDUMP)
            self.assertEqual(len(traps), 2)
            self.assertEqual(traps[0].function, "ArmCondUdfSubject")
            self.assertEqual(traps[1].function, "ArmCondUdfSubject")

    def test_loadunit_full_blue_roster_preserves_enemy_index_and_caps(self) -> None:
        """Compile real src/bmunit.c LoadUnit on host and prove full blue roster caps against the enemy itself."""
        cc = shutil.which("cc") or shutil.which("gcc")
        if cc is None:
            self.skipTest("host C compiler not available")
        with tempfile.TemporaryDirectory(dir=_build_scratch()) as tmp:
            tmp_path = Path(tmp)
            exe = tmp_path / "test_real_loadunit"
            bmunit_obj = tmp_path / "bmunit_host.o"
            harness_src = tmp_path / "harness.c"
            res_obj = subprocess.run(
                [
                    cc, "-std=gnu89", "-O2", "-ffunction-sections", "-fdata-sections",
                    "-DFE8_MODERN_BUILD=1",
                    "-I", str(REPO_ROOT / "include"),
                    "-I", str(REPO_ROOT / "include/generated"),
                    "-c", str(REPO_ROOT / "src/bmunit.c"),
                    "-o", str(bmunit_obj),
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(res_obj.returncode, 0, res_obj.stderr)
            harness_src.write_text(
                f'#include "{(REPO_ROOT / "include/global.h").as_posix()}"\n'
                '#include "bmunit.h"\n'
                '#include "bmbattle.h"\n'
                '#include "bmitem.h"\n'
                '#include "bmtrick.h"\n'
                '#include "bmreliance.h"\n'
                '#include "rng.h"\n'
                '#include <assert.h>\n'
                '#include <string.h>\n'
                'struct BmSt gBmSt;\n'
                'struct PlaySt gPlaySt;\n'
                'struct CharacterData gCharacterData[0x100];\n'
                'struct ClassData gClassData[0x80];\n'
                'static struct Unit *sCheckedUnit = NULL;\n'
                'static u8 sObservedBitsDuringLevelUp = 0;\n'
                'int NextRN_100(void) { return 0; }\n'
                'int NextRN_N(int n) { (void)n; return 0; }\n'
                'void CpuSet(const void *s, void *d, u32 c) {\n'
                '    u32 n = (c & 0x1FFFFF) * ((c & (1u << 26)) ? 4u : 2u);\n'
                '    if (c & (1u << 24)) memset(d, *(const u8 *)s, n); else memcpy(d, s, n);\n'
                '}\n'
                'void CpuFastSet(const void *s, void *d, u32 c) {\n'
                '    u32 n = (c & 0x1FFFFF) * 4u;\n'
                '    if (c & (1u << 24)) memset(d, *(const u8 *)s, n); else memcpy(d, s, n);\n'
                '}\n'
                'void InitBattleUnit(struct BattleUnit *bu, struct Unit *u) { memset(bu, 0, sizeof(*bu)); bu->unit = *u; }\n'
                'void CheckBattleUnitLevelUp(struct BattleUnit *bu) {\n'
                '    sObservedBitsDuringLevelUp = gBmSt.gameStateBits;\n'
                '    assert((gBmSt.gameStateBits & 0x40) || ((bu->unit.index & 0xC0) == 0));\n'
                '    sCheckedUnit = GetUnit(bu->unit.index);\n'
                '    bu->unit.level++;\n'
                '    bu->changeHP = 1;\n'
                '    bu->changePow = 1;\n'
                '    if ((sCheckedUnit->maxHP + bu->changeHP) > sCheckedUnit->pClassData->maxHP)\n'
                '        bu->changeHP = sCheckedUnit->pClassData->maxHP - sCheckedUnit->maxHP;\n'
                '    if ((sCheckedUnit->pow + bu->changePow) > sCheckedUnit->pClassData->maxPow)\n'
                '        bu->changePow = sCheckedUnit->pClassData->maxPow - sCheckedUnit->pow;\n'
                '}\n'
                'void UpdateUnitFromBattle(struct Unit *u, struct BattleUnit *bu) {\n'
                '    u->level = bu->unit.level;\n'
                '    u->maxHP += bu->changeHP;\n'
                '    u->pow += bu->changePow;\n'
                '}\n'
                'int MakeNewItem(int item) { return item; }\n'
                'int GetItemType(int item) { (void)item; return 0; }\n'
                'int GetItemAttributes(int item) { (void)item; return 0; }\n'
                'int GetItemRequiredExp(int item) { (void)item; return 0; }\n'
                'int GetItemWeaponEffect(int item) { (void)item; return 0; }\n'
                'int GetItemHpBonus(int item) { (void)item; return 0; }\n'
                'u16 GetUnitEquippedWeapon(struct Unit *u) { (void)u; return 0; }\n'
                's8 CanUnitUseWeapon(struct Unit *u, int item) { (void)u; (void)item; return 0; }\n'
                's8 CanUnitUseStaff(struct Unit *u, int item) { (void)u; (void)item; return 0; }\n'
                'int GetAutoleveledStatIncrease(int g, int lv) { (void)g; (void)lv; return 0; }\n'
                'int GetCurrentPromotedLevelBonus(void) { return 0; }\n'
                'int GetPlayerLeaderPid(void) { return 1; }\n'
                'void UnitHideIfUnderRoof(struct Unit *u) { (void)u; }\n'
                'void GenUnitDefinitionFinalPosition(const struct UnitDefinition *d, s8 *x, s8 *y, s8 m) { *x = d->xPosition; *y = d->yPosition; (void)m; }\n'
                'void CharStoreAI(struct Unit *u, const struct UnitDefinition *d) { (void)u; (void)d; }\n'
                'int GetUnitSupporterInitialExp(struct Unit *u, int n) { (void)u; (void)n; return 0; }\n'
                'int GenerateMonsterClass(int cls) { return cls; }\n'
                'int GenerateMonsterLevel(int lv) { return lv; }\n'
                'void GenerateMonsterItems(int id) { (void)id; }\n'
                'int GetUnitSupporterCount(struct Unit *u) { (void)u; return 0; }\n'
                'int main(void) {\n'
                '    int i;\n'
                '    struct UnitDefinition def;\n'
                '    struct Unit *loaded;\n'
                '    InitUnits();\n'
                '    gClassData[0].number = 1; gClassData[0].baseHP = 20; gClassData[0].basePow = 10;\n'
                '    gClassData[0].maxHP = 20; gClassData[0].maxPow = 10; gClassData[0].maxSkl = 20;\n'
                '    gClassData[0].maxSpd = 20; gClassData[0].maxDef = 20; gClassData[0].maxRes = 20;\n'
                '    gClassData[1].number = 2; gClassData[1].baseHP = 25; gClassData[1].basePow = 12;\n'
                '    gClassData[1].maxHP = 60; gClassData[1].maxPow = 30; gClassData[1].maxSkl = 20;\n'
                '    gClassData[1].maxSpd = 20; gClassData[1].maxDef = 20; gClassData[1].maxRes = 20;\n'
                '    gCharacterData[0].number = 1; gCharacterData[0].baseLevel = 1;\n'
                '    gCharacterData[0x44].number = 0x45; gCharacterData[0x44].baseLevel = 1;\n'
                '    gCharacterData[0x44].attributes = CA_BOSS;\n'
                '    for (i = 1; i < 0x3F; i++) {\n'
                '        struct Unit *b = GetUnit(i);\n'
                '        if (!b) continue;\n'
                '        b->pCharacterData = &gCharacterData[0];\n'
                '        b->pClassData = &gClassData[0];\n'
                '        b->maxHP = 20; b->pow = 10;\n'
                '    }\n'
                '    assert(GetFreeUnit(FACTION_BLUE) == NULL);\n'
                '    memset(&def, 0, sizeof(def));\n'
                '    def.charIndex = 0x45; def.classIndex = 2; def.allegiance = FACTION_ID_RED;\n'
                '    def.level = 5; def.autolevel = 1;\n'
                '    loaded = LoadUnit(&def);\n'
                '    assert(loaded != NULL);\n'
                '    assert((u8)loaded->index == 0x81);\n'
                '    assert(sCheckedUnit == loaded);\n'
                '    assert((sObservedBitsDuringLevelUp & 0x40) != 0);\n'
                '    assert(gBmSt.gameStateBits == 0);\n'
                '    assert(loaded->maxHP == 29);\n'
                '    assert(loaded->pow == 16);\n'
                '    return 0;\n'
                '}\n',
                encoding="utf-8",
            )
            link = subprocess.run(
                [
                    cc, "-std=gnu89", "-O2", "-ffunction-sections", "-fdata-sections",
                    "-DFE8_MODERN_BUILD=1",
                    "-I", str(REPO_ROOT / "include"),
                    "-I", str(REPO_ROOT / "include/generated"),
                    str(harness_src), str(bmunit_obj),
                    "-Wl,--gc-sections",
                    "-o", str(exe),
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(link.returncode, 0, link.stderr)
            run = subprocess.run([str(exe)], capture_output=True, text=True, check=False)
            self.assertEqual(run.returncode, 0, run.stderr)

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
