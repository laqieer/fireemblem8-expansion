"""Host-native tests for TC-CORE-CH5X-ISOLATION-001 (issue #562)."""

from __future__ import annotations

import shutil
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
TEST_DIR = Path(__file__).resolve().parent
BUILD_DIR = TEST_DIR / ".ch5x_isolation_host_build"


class Ch5xIsolationNativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if shutil.which("cc") is None:
            raise unittest.SkipTest("no host C compiler available")

    def setUp(self):
        shutil.rmtree(BUILD_DIR, ignore_errors=True)
        BUILD_DIR.mkdir()

    def tearDown(self):
        shutil.rmtree(BUILD_DIR, ignore_errors=True)

    def _run(self, command):
        result = subprocess.run(
            [str(value) for value in command],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout)
        return result

    def _build_and_run(self, mode_name: str, extra_defines: list[str]):
        common = [
            "cc",
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-unused-parameter",
            "-no-pie",
            "-fsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            *extra_defines,
            "-I",
            ROOT / "include",
        ]
        objects = []
        for source in (
            "bmgold.c",
            "bmcontainer.c",
            "convoymenu.c",
            "prep_sallycursor.c",
            "bmdifficulty.c",
        ):
            output = BUILD_DIR / f"{Path(source).stem}.{mode_name}.o"
            self._run(
                common
                + [
                    "-c",
                    ROOT / "src" / source,
                    "-o",
                    output,
                ]
            )
            objects.append(output)

        binary = BUILD_DIR / f"ch5x_isolation_host_test_{mode_name}"
        self._run(
            common
            + [
                TEST_DIR / "ch5x_isolation_host_test.c",
            ]
            + objects
            + [
                "-Wl,--gc-sections",
                "-Wl,--unresolved-symbols=ignore-all",
                "-o",
                binary,
            ]
        )
        result = self._run([binary])
        self.assertEqual(result.stdout.strip(), "ch5x_isolation_host_test: ok")

    def test_modern_ch5x_isolation_positive_and_vanilla_negative_controls(self):
        self._build_and_run("modern", ["-DMODERN=1", "-DNONMATCHING=1"])

    def test_archival_c89_preserves_vanilla_ch5x_isolation(self):
        self._build_and_run("archival", ["-DNONMATCHING=1"])


if __name__ == "__main__":
    unittest.main()
