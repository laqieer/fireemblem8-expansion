"""Host C and negative-control tests for the DebugTools Full Face Viewer (issue #635)."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HOST_CC = shutil.which("gcc") or shutil.which("cc")
HOST_NM = shutil.which("nm")

FACE_SRC = ROOT / "src" / "debugtools_face.c"
FACE_DRIVER = ROOT / "tools" / "gba-playtest" / "tests" / "c" / "debugtools_face_driver.c"


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("MAKEFLAGS", None)
    return subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True, check=False)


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


class DebugToolsFaceViewerHostTests(unittest.TestCase):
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
            *(f"-D{d}" for d in defines),
            str(source),
            "-o",
            str(obj),
        ]
        res = _run(cmd)
        self.assertEqual(res.returncode, 0, f"compile failed for {source}:\n{res.stdout}{res.stderr}")
        return obj

    def test_real_face_viewer_controls_lifecycle_and_restoration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            defines = [
                "MODERN=1",
                "FE8_EXPANSION_MODERN_BUILD=1",
                "FE8_EXPANSION_DEBUG=1",
                "FE8_EXPANSION_DEBUGTOOLS_ENABLED=1",
            ]
            face_obj = self._compile(work, FACE_SRC, "debugtools_face.o", defines)
            driver_obj = self._compile(work, FACE_DRIVER, "debugtools_face_driver.o", defines)
            exe = work / "debugtools_face_test"
            link_res = _run([HOST_CC, "-no-pie", str(face_obj), str(driver_obj), "-o", str(exe)])
            self.assertEqual(link_res.returncode, 0, link_res.stdout + link_res.stderr)
            run_res = _run([str(exe)])
            self.assertEqual(run_res.returncode, 0, run_res.stdout + run_res.stderr)
            self.assertIn("DEBUGTOOLS_FACE_HOST_TEST: PASS", run_res.stdout)

    def test_disabled_release_build_omits_face_viewer_state_and_helpers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            obj = self._compile(
                work,
                FACE_SRC,
                "debugtools_face_disabled.o",
                defines=[
                    "MODERN=1",
                    "FE8_EXPANSION_MODERN_BUILD=1",
                    "FE8_EXPANSION_DEBUG=0",
                    "FE8_EXPANSION_DEBUGTOOLS_ENABLED=0",
                ],
            )
            syms = _defined_symbols(obj)
            self.assertNotIn("gDebugToolsFaceViewerProbe", syms)
            self.assertEqual(
                syms,
                {"DebugTools_RegisterFaceViewerAction", "DebugTools_CleanupFaceViewer"},
                f"release build must emit only empty no-op stubs, got: {sorted(syms)}",
            )

    def test_archival_build_emits_zero_symbols(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            obj = self._compile(
                work,
                FACE_SRC,
                "debugtools_face_archival.o",
                defines=["FE8_ARCHIVAL_BUILD=1"],
            )
            self.assertEqual(_defined_symbols(obj), set())


if __name__ == "__main__":
    unittest.main()
