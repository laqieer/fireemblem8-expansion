"""Host, configuration, preprocessor, and compiled-C tests for issue #578 map unit stat debug menu."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "modernize"))
sys.path.insert(0, str(ROOT / "tools" / "gba-playtest" / "tests"))

import expansion_config as ec  # noqa: E402

HOST_CC = shutil.which("gcc") or shutil.which("cc")
HOST_NM = shutil.which("nm")
ARM_CC = shutil.which(os.environ.get("MODERN_CC") or "arm-none-eabi-gcc")

UNIT_STAT_SRC = ROOT / "src" / "expansion_unit_stat_debug_menu.c"
BMUNIT_SRC = ROOT / "src" / "bmunit.c"
DRIVER_SRC = ROOT / "tools" / "gba-playtest" / "tests" / "c" / "unit_stat_debug_menu_driver.c"


def _run(cmd: list[str], cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("MAKEFLAGS", None)
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)


def _defined_symbols(obj_path: Path) -> set[str]:
    if HOST_NM is None:
        raise unittest.SkipTest("host nm is required")
    res = _run([HOST_NM, "-P", str(obj_path)])
    if res.returncode != 0:
        raise AssertionError(res.stdout + res.stderr)
    defined: set[str] = set()
    for line in res.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].upper() != "U":
            defined.add(parts[0])
    return defined


def _preprocess_header(header: str, *defines: str) -> subprocess.CompletedProcess[str]:
    compiler = ARM_CC or HOST_CC
    if compiler is None:
        raise unittest.SkipTest("no C compiler available")
    cmd = [
        compiler,
        "-std=gnu11",
        "-fsyntax-only",
        "-I",
        str(ROOT / "include"),
        "-I",
        str(ROOT),
        *(f"-D{item}" for item in defines),
        "-x",
        "c",
        "-",
    ]
    return subprocess.run(
        cmd,
        cwd=ROOT,
        input=f'#include "{header}"\ntypedef int UnitStatDebugMenuCheckUnit;\n',
        capture_output=True,
        text=True,
        check=False,
    )


class UnitStatDebugMenuConfigTests(unittest.TestCase):
    def test_defaults_and_fingerprint_participation_across_debug_and_release(self) -> None:
        # Unified debug build (#634) enables unit_stat_debug_menu by default in
        # MODERN_CONFIG=debug while keeping MODERN_CONFIG=release default-off (0).
        debug_default = ec.load_identity(
            ROOT / "config.mk", "debug", "aapcs", "16M", repo_root=ROOT
        )
        debug_implicit_zero = ec.load_identity(
            ROOT / "config.mk",
            "debug",
            "aapcs",
            "16M",
            repo_root=ROOT,
            unit_stat_debug_menu="0",
            explicit_unit_stat_debug_menu="0",
        )
        release_default = ec.load_identity(
            ROOT / "config.mk", "release", "aapcs", "16M", repo_root=ROOT
        )
        self.assertEqual(debug_default.unit_stat_debug_menu, 1)
        self.assertEqual(debug_implicit_zero.unit_stat_debug_menu, 1)
        self.assertEqual(release_default.unit_stat_debug_menu, 0)

        for preset in ("debug", "release"):
            with self.subTest(preset=preset):
                disabled = ec.load_identity(
                    ROOT / "config.mk",
                    preset,
                    "aapcs",
                    "16M",
                    repo_root=ROOT,
                    unit_stat_debug_menu=0,
                    explicit_unit_stat_debug_menu=1,
                )
                enabled = ec.load_identity(
                    ROOT / "config.mk",
                    preset,
                    "aapcs",
                    "16M",
                    repo_root=ROOT,
                    unit_stat_debug_menu=1,
                    explicit_unit_stat_debug_menu=1,
                )
                self.assertEqual(disabled.unit_stat_debug_menu, 0)
                self.assertEqual(enabled.unit_stat_debug_menu, 1)
                self.assertNotEqual(
                    disabled.config_fingerprint,
                    enabled.config_fingerprint,
                )
                self.assertEqual(
                    disabled.save_compat_epoch,
                    enabled.save_compat_epoch,
                )
                self.assertEqual(disabled.to_dict()["unit_stat_debug_menu"], 0)
                self.assertEqual(enabled.to_dict()["unit_stat_debug_menu"], 1)

    def test_invalid_flag_values_rejected(self) -> None:
        for bad in ("-1", "2", "yes", "true"):
            with self.subTest(bad=bad):
                with self.assertRaises(ec.ConfigError):
                    ec.load_identity(
                        ROOT / "config.mk",
                        "release",
                        "aapcs",
                        "16M",
                        repo_root=ROOT,
                        unit_stat_debug_menu=bad,
                    )

    def test_configure_script_persists_enable_and_disable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            enabled = _run([str(ROOT / "configure"), "--enable-unit-stat-debug-menu"], cwd=work)
            self.assertEqual(enabled.returncode, 0, enabled.stdout + enabled.stderr)
            cfg_text = (work / "config.autotools.mk").read_text(encoding="utf-8")
            self.assertIn("EXPANSION_UNIT_STAT_DEBUG_MENU := 1", cfg_text)
            self.assertIn("FE8_AUTOTOOLS_UNIT_STAT_DEBUG_MENU_EXPLICIT := 1", cfg_text)

            disabled = _run([str(ROOT / "configure"), "--disable-unit-stat-debug-menu"], cwd=work)
            self.assertEqual(disabled.returncode, 0, disabled.stdout + disabled.stderr)
            cfg_text = (work / "config.autotools.mk").read_text(encoding="utf-8")
            self.assertIn("EXPANSION_UNIT_STAT_DEBUG_MENU := 0", cfg_text)
            self.assertIn("FE8_AUTOTOOLS_UNIT_STAT_DEBUG_MENU_EXPLICIT := 1", cfg_text)

            invalid = _run([str(ROOT / "configure"), "--enable-unit-stat-debug-menu=maybe"], cwd=work)
            self.assertNotEqual(invalid.returncode, 0)
            self.assertIn("accepts only yes or no", invalid.stderr)

    def test_archival_lane_rejects_unit_stat_debug_menu(self) -> None:
        res = _run(["make", "-n", "legacy", "EXPANSION_UNIT_STAT_DEBUG_MENU=1"])
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("EXPANSION_UNIT_STAT_DEBUG_MENU=1 is unsupported by the archival lane", res.stderr)


class UnitStatDebugMenuPreprocessorTests(unittest.TestCase):
    def test_feature_macro_bounds_and_modern_requirement(self) -> None:
        ok_default = _preprocess_header("expansion_config.h", "FE8_EXPANSION_MODERN_BUILD=1")
        self.assertEqual(ok_default.returncode, 0, ok_default.stderr)

        ok_enabled = _preprocess_header(
            "expansion_config.h",
            "FE8_EXPANSION_MODERN_BUILD=1",
            "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU=1",
        )
        self.assertEqual(ok_enabled.returncode, 0, ok_enabled.stderr)

        for bad in ("-1", "2", "BOGUS"):
            with self.subTest(bad=bad):
                res = _preprocess_header(
                    "expansion_config.h",
                    "FE8_EXPANSION_MODERN_BUILD=1",
                    f"FE8_EXPANSION_UNIT_STAT_DEBUG_MENU={bad}",
                )
                self.assertNotEqual(res.returncode, 0)

        non_modern = _preprocess_header(
            "expansion_config.h",
            "FE8_EXPANSION_MODERN_BUILD=0",
            "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU=1",
        )
        self.assertNotEqual(non_modern.returncode, 0)
        self.assertIn("requires the modern expansion build", non_modern.stderr)

    def test_hotkey_collision_guards(self) -> None:
        ok_default = _preprocess_header(
            "expansion_unit_stat_debug_menu.h",
            "MODERN=1",
            "FE8_EXPANSION_MODERN_BUILD=1",
            "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU=1",
        )
        self.assertEqual(ok_default.returncode, 0, ok_default.stderr)

        ok_custom = _preprocess_header(
            "expansion_unit_stat_debug_menu.h",
            "MODERN=1",
            "FE8_EXPANSION_MODERN_BUILD=1",
            "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU=1",
            "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK=(SELECT_BUTTON|DPAD_UP)",
        )
        self.assertEqual(ok_custom.returncode, 0, ok_custom.stderr)

        bad_masks = (
            "0",
            "(L_BUTTON|R_BUTTON|A_BUTTON|B_BUTTON)",
            "(L_BUTTON|R_BUTTON|A_BUTTON|B_BUTTON|SELECT_BUTTON)",
            "(A_BUTTON|B_BUTTON|SELECT_BUTTON|START_BUTTON)",
            "(A_BUTTON|B_BUTTON|SELECT_BUTTON|START_BUTTON|R_BUTTON)",
            "A_BUTTON",
            "B_BUTTON",
            "L_BUTTON",
            "R_BUTTON",
            "START_BUTTON",
            "SELECT_BUTTON",
            "(SELECT_BUTTON|R_BUTTON)",
            "(SELECT_BUTTON|A_BUTTON|R_BUTTON)",
        )
        for mask in bad_masks:
            with self.subTest(mask=mask):
                res = _preprocess_header(
                    "expansion_unit_stat_debug_menu.h",
                    "MODERN=1",
                    "FE8_EXPANSION_MODERN_BUILD=1",
                    "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU=0",
                    f"FE8_EXPANSION_UNIT_STAT_DEBUG_MENU_HOTKEY_MASK={mask}",
                )
                self.assertNotEqual(res.returncode, 0, f"mask {mask} must fail compile")


class UnitStatDebugMenuHostExecutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if HOST_CC is None:
            raise unittest.SkipTest("host C compiler is required")

    def _compile(
        self,
        work: Path,
        source: Path,
        output: str,
        defines: list[str],
        extra_flags: list[str] | None = None,
    ) -> Path:
        obj = work / output
        cmd = [
            HOST_CC,
            "-c",
            "-std=gnu11",
            "-fgnu89-inline",
            "-fno-pic",
            "-fno-pie",
            "-w",
            "-I",
            str(ROOT / "include"),
            "-I",
            str(ROOT),
            *(f"-D{item}" for item in defines),
            *(extra_flags or ()),
            str(source),
            "-o",
            str(obj),
        ]
        res = _run(cmd)
        self.assertEqual(res.returncode, 0, f"compile failed for {source}:\n{res.stdout}{res.stderr}")
        return obj

    def test_disabled_build_omits_all_symbols(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            obj = self._compile(
                work,
                UNIT_STAT_SRC,
                "unit_stat_disabled.o",
                defines=[
                    "MODERN=1",
                    "FE8_EXPANSION_MODERN_BUILD=1",
                    "FE8_EXPANSION_DEBUG=0",
                    "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU=0",
                ],
            )
            self.assertEqual(
                _defined_symbols(obj),
                set(),
                "disabled build must physically emit zero symbols from expansion_unit_stat_debug_menu.c",
            )

    def test_debugtools_map_hotkey_respects_active_unit_stat_menu_and_omits_when_disabled(self) -> None:
        if HOST_NM is None:
            raise unittest.SkipTest("host nm is required")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            reg_src = ROOT / "src" / "debugtools_registry.c"

            disabled_obj = self._compile(
                work,
                reg_src,
                "registry_unit_stat_off.o",
                defines=[
                    "FE8_EXPANSION_MODERN_BUILD=1",
                    "FE8_EXPANSION_DEBUG=1",
                    "FE8_EXPANSION_DEBUGTOOLS_ENABLED=1",
                    "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU=0",
                ],
            )
            nm_off = _run([HOST_NM, "-P", str(disabled_obj)])
            self.assertEqual(nm_off.returncode, 0, nm_off.stdout + nm_off.stderr)
            self.assertNotIn(
                "ExpansionUnitStatDebugMenu",
                nm_off.stdout,
                "debugtools_registry.o must have zero references to unit stat menu when gate=0",
            )

            enabled_obj = self._compile(
                work,
                reg_src,
                "registry_unit_stat_on.o",
                defines=[
                    "FE8_EXPANSION_MODERN_BUILD=1",
                    "FE8_EXPANSION_DEBUG=1",
                    "FE8_EXPANSION_DEBUGTOOLS_ENABLED=1",
                    "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU=1",
                ],
            )
            nm_on = _run([HOST_NM, "-P", str(enabled_obj)])
            self.assertEqual(nm_on.returncode, 0, nm_on.stdout + nm_on.stderr)
            self.assertIn(
                "ExpansionUnitStatDebugMenu_IsActive",
                nm_on.stdout,
                "debugtools_registry.o must guard DebugTools_MapHotkeyCheck against active unit stat menu when gate=1",
            )

    def test_real_module_and_bmunit_all_four_factions_and_all_twelve_stats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            section_flags = ["-ffunction-sections", "-fdata-sections"]
            defines = [
                "MODERN=1",
                "FE8_EXPANSION_MODERN_BUILD=1",
                "FE8_EXPANSION_DEBUG=0",
                "FE8_EXPANSION_UNIT_STAT_DEBUG_MENU=1",
            ]
            unit_stat_obj = self._compile(
                work, UNIT_STAT_SRC, "unit_stat.o", defines, section_flags
            )
            bmunit_obj = self._compile(
                work, BMUNIT_SRC, "bmunit.o", defines, section_flags
            )
            driver_obj = self._compile(
                work, DRIVER_SRC, "driver.o", defines, section_flags
            )
            exe = work / "unit_stat_debug_menu_test"
            link_res = _run(
                [
                    HOST_CC,
                    "-no-pie",
                    "-Wl,--gc-sections",
                    str(unit_stat_obj),
                    str(bmunit_obj),
                    str(driver_obj),
                    "-o",
                    str(exe),
                ]
            )
            self.assertEqual(
                link_res.returncode,
                0,
                f"link failed:\n{link_res.stdout}{link_res.stderr}",
            )
            run_res = _run([str(exe)])
            self.assertEqual(
                run_res.returncode,
                0,
                f"host test failed:\n{run_res.stdout}{run_res.stderr}",
            )
            self.assertIn("UNIT_STAT_DEBUG_MENU_HOST_TEST: PASS", run_res.stdout)

    def test_hub_to_unit_stat_editor_handoff_and_context_gating(self) -> None:
        c_dir = ROOT / "tools" / "gba-playtest" / "tests" / "c"
        handoff_driver = c_dir / "unit_stat_debug_menu_hub_handoff_driver.c"
        for feature_flag, expected_banner in (
            ("1", "UNIT_STAT_HUB_HANDOFF_HOST_TEST (ENABLED): PASS"),
            ("0", "UNIT_STAT_HUB_HANDOFF_HOST_TEST (DISABLED): PASS"),
        ):
            with self.subTest(feature_flag=feature_flag):
                with tempfile.TemporaryDirectory() as tmp:
                    work = Path(tmp)
                    defines = [
                        "FE8_EXPANSION_MODERN_BUILD=1",
                        "FE8_EXPANSION_DEBUG=1",
                        "FE8_EXPANSION_DEBUGTOOLS_ENABLED=1",
                        f"FE8_EXPANSION_UNIT_STAT_DEBUG_MENU={feature_flag}",
                    ]
                    objs = [
                        self._compile(work, ROOT / "src" / "debugtools_registry.c", "registry.o", defines),
                        self._compile(work, ROOT / "src" / "debugtools_tools.c", "tools.o", defines),
                        self._compile(work, ROOT / "src" / "debugtools_diag.c", "diag.o", defines),
                        self._compile(work, c_dir / "debugtools_tools_host_stubs.c", "tools_stubs.o", defines),
                        self._compile(work, c_dir / "debugtools_registry_support_stubs.c", "support_stubs.o", defines),
                        self._compile(work, handoff_driver, "handoff_driver.o", defines),
                    ]
                    exe = work / f"unit_stat_hub_handoff_{feature_flag}"
                    link_res = _run([HOST_CC, "-no-pie", *[str(o) for o in objs], "-o", str(exe)])
                    self.assertEqual(link_res.returncode, 0, link_res.stdout + link_res.stderr)
                    run_res = _run([str(exe)])
                    self.assertEqual(run_res.returncode, 0, run_res.stdout + run_res.stderr)
                    self.assertIn(expected_banner, run_res.stdout)


if __name__ == "__main__":
    unittest.main()
