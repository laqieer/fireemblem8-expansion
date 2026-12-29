"""Host & ARM native regression tests for TC-MODERN-VILLAGE-CLOSE-001 (issue #685)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
DRIVER = ROOT / "tools/gba-playtest/tests/c/village_visit_closure_host_test.c"
EVENTINFO_C = ROOT / "src/eventinfo.c"


class VillageVisitClosureNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cc = shutil.which("gcc") or shutil.which("cc")
        if cls.cc is None:
            raise unittest.SkipTest("no host C compiler available")

    def _compile_and_run_host(self, eventinfo_src: Path, workdir: Path) -> subprocess.CompletedProcess[str]:
        common = [
            self.cc,
            "-std=gnu89",
            "-O2",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-unused-parameter",
            "-Wno-sign-compare",
            "-no-pie",
            "-fsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-I",
            str(ROOT / "include"),
        ]
        ev_obj = workdir / "eventinfo.o"
        drv_obj = workdir / "driver.o"
        binary = workdir / "village_visit_closure_host_test"
        for src, obj in ((eventinfo_src, ev_obj), (DRIVER, drv_obj)):
            cp = subprocess.run(
                [*common, "-c", str(src), "-o", str(obj)],
                cwd=ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(cp.returncode, 0, f"compile failed for {src}:\n{cp.stdout}\n{cp.stderr}")
        cp_link = subprocess.run(
            [
                *common,
                str(drv_obj),
                str(ev_obj),
                "-Wl,--gc-sections",
                "-Wl,--unresolved-symbols=ignore-all",
                "-o",
                str(binary),
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(cp_link.returncode, 0, f"link failed:\n{cp_link.stdout}\n{cp_link.stderr}")
        return subprocess.run([str(binary)], cwd=ROOT, text=True, capture_output=True, check=False)

    def test_modern_evcheck06_vill_closes_visited_villages_and_negative_control(self) -> None:
        """Production src/eventinfo.c compiled with -O2 -DMODERN=1 must return 1 on match
        (preserving givenMoney == 3 so StartAvailableTileEvent calls CallTileChangeEvent)
        and 0 on mismatch; reverting EvCheck06_VILL to the pre-fix missing-return body
        must fail closed."""
        with tempfile.TemporaryDirectory(prefix="fe8-vill-close-") as td:
            work = Path(td)
            res = self._compile_and_run_host(EVENTINFO_C, work)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("OK: EvCheck06_VILL", res.stdout)

            # Negative control: revert EvCheck06_VILL to pre-fix body (missing return).
            src_text = EVENTINFO_C.read_text(encoding="utf-8")
            broken_text, n = re.subn(
                r"(int\s+EvCheck06_VILL\s*\(struct EventInfo\s*\*\s*info\)\s*\{)"
                r"\s*#ifdef\s+MODERN\b.*?#endif\s*(\})",
                r"\1\n    EvCheck05_LOCA(info);\n    info->givenMoney = 3;\n\2",
                src_text,
                count=1,
                flags=re.DOTALL,
            )
            self.assertEqual(n, 1, "failed to locate EvCheck06_VILL for negative control")
            broken_c = work / "eventinfo_broken.c"
            broken_c.write_text(broken_text, encoding="utf-8")
            neg_work = work / "neg"
            neg_work.mkdir()
            neg_res = self._compile_and_run_host(broken_c, neg_work)
            self.assertNotEqual(
                neg_res.returncode,
                0,
                "pre-fix missing-return EvCheck06_VILL unexpectedly passed under -O2 -DMODERN=1",
            )
            self.assertIn(
                "FAIL (line ",
                neg_res.stderr,
                f"expected runtime assertion failure in negative control, got:\n{neg_res.stdout}\n{neg_res.stderr}",
            )

    def test_arm_modern_evcheck06_vill_has_no_missing_return_warning(self) -> None:
        """Under modern arm-none-eabi-gcc -O2 -DMODERN=1 -Wreturn-type, EvCheck06_VILL
        must emit zero missing-return warnings and return 0/1 explicitly."""
        prefix = os.environ.get("PREFIX", "arm-none-eabi-")
        arm_cc = os.environ.get("MODERN_CC") or shutil.which(f"{prefix}gcc")
        if not arm_cc or not shutil.which(arm_cc):
            if os.environ.get("FE8_REQUIRE_ARM_CC") == "1":
                self.fail(f"ARM compiler required when FE8_REQUIRE_ARM_CC=1 (got {arm_cc!r})")
            self.skipTest("arm-none-eabi-gcc not available")
        newlib = os.environ.get(
            "MODERN_NEWLIB_INCLUDE",
            "/usr/include/newlib" if Path("/usr/include/newlib/stdlib.h").is_file() else "",
        )
        with tempfile.TemporaryDirectory(prefix="fe8-vill-arm-") as td:
            obj = Path(td) / "eventinfo.o"
            cmd = [
                arm_cc,
                "-std=gnu89",
                "-mcpu=arm7tdmi",
                "-mthumb",
                "-mthumb-interwork",
                "-mabi=aapcs",
                "-O2",
                "-DMODERN=1",
                "-DNONMATCHING=1",
                "-I",
                str(ROOT / "include"),
                "-I",
                str(ROOT),
                *(["-isystem", newlib] if newlib else []),
                "-Wreturn-type",
                "-c",
                str(EVENTINFO_C),
                "-o",
                str(obj),
            ]
            cp = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=False)
            self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
            self.assertNotIn("EvCheck06_VILL", cp.stderr, cp.stderr)


if __name__ == "__main__":
    unittest.main()
