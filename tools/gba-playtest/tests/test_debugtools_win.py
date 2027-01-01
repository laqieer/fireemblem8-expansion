"""Host tests for issue #714 one-click Clear Chapter debug victory trigger."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / "build"
INCLUDES = ["-I", str(ROOT / "include"), "-I", str(ROOT / "include" / "generated")]
WIN_SRC = ROOT / "src" / "debugtools_win.c"
BMMENU_SRC = ROOT / "src" / "bmmenu.c"
MENU_DEF_SRC = ROOT / "src" / "menu_def.c"
DRIVER_SRC = Path(__file__).resolve().parent / "c" / "debugtools_win_driver.c"
CC = shutil.which("gcc") or shutil.which("cc")
NM = shutil.which("nm")


def _run(cmd):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)


def _write_message_header(directory: Path) -> None:
    (directory / "expansion_msg_ids.h").write_text(
        "#define EXP_MSG_RAW_SURFACE_UNIT_ACTION_SUMMON 33u\n"
        "#define EXP_MSG_RAW_SURFACE_UNIT_ACTION_CALL_MONSTER 34u\n"
        "#define EXP_MSG_AUTOPLAY_CHARGE_LABEL 80u\n"
        "#define EXP_MSG_AUTOPLAY_CHARGE_HELP 81u\n"
        "#define EXP_MSG_DANGER_OVERLAY_LABEL 144u\n"
        "#define EXP_MSG_DANGER_OVERLAY_HELP 145u\n"
        "#define EXP_MSG_DEBUG_ACTION_CLEAR_CHAPTER 175u\n"
        "#define EXP_MSG_DEBUG_MAP_MENU_CLEAR_CHAPTER_LABEL 176u\n"
        "#define EXP_MSG_DEBUG_MAP_MENU_CLEAR_CHAPTER_HELP 177u\n",
        encoding="utf-8",
    )


def _defined_symbols(obj_path: Path) -> set[str]:
    proc = _run([NM, "-P", str(obj_path)])
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    syms = set()
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].upper() != "U":
            syms.add(parts[0])
    return syms


class DebugToolsWinChapterHostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if CC is None:
            raise unittest.SkipTest("no host C compiler available")
        BUILD.mkdir(exist_ok=True)

    def _run_driver(self, extra_defines=()):
        with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
            work = Path(tmp)
            _write_message_header(work)
            exe = work / "debugtools-win-driver"
            cmd = [
                CC,
                "-std=gnu89",
                "-O2",
                "-w",
                "-ffunction-sections",
                "-fdata-sections",
                "-Werror=implicit-function-declaration",
                "-I",
                str(work),
                *INCLUDES,
                "-DMODERN=1",
                "-DFE8_EXPANSION_MODERN_BUILD=1",
                "-DFE8_EXPANSION_DANGER_OVERLAY_MENU=1",
                "-DFE8_EXPANSION_BLUE_PHASE_DELEGATE=1",
                *extra_defines,
                str(WIN_SRC),
                str(BMMENU_SRC),
                str(DRIVER_SRC),
                "-Wl,--gc-sections",
                "-o",
                str(exe),
            ]
            compiled = _run(cmd)
            self.assertEqual(
                compiled.returncode,
                0,
                compiled.stdout + compiled.stderr,
            )
            executed = _run([str(exe)])
            self.assertEqual(
                executed.returncode,
                0,
                executed.stdout + executed.stderr,
            )
            self.assertIn("DEBUGTOOLS_WIN_HOST_TEST: PASS", executed.stdout)

    def test_default_weak_hook_and_map_menu_bounds(self):
        self._run_driver()

    def test_strong_project_prepare_hook_override(self):
        self._run_driver(extra_defines=["-DTEST_STRONG_PREPARE_HOOK=1"])

    def test_release_build_physically_omits_all_win_chapter_symbols(self):
        if NM is None:
            self.skipTest("nm not available")
        with tempfile.TemporaryDirectory(dir=BUILD) as tmp:
            work = Path(tmp)
            _write_message_header(work)
            for name, src in (
                ("win_rel.o", WIN_SRC),
                ("bmmenu_rel.o", BMMENU_SRC),
                ("menu_def_rel.o", MENU_DEF_SRC),
            ):
                obj = work / name
                cmd = [
                    CC,
                    "-std=gnu89",
                    "-c",
                    "-w",
                    "-DNDEBUG",
                    "-DMODERN=1",
                    "-DFE8_EXPANSION_MODERN_BUILD=1",
                    "-I",
                    str(work),
                    *INCLUDES,
                    str(src),
                    "-o",
                    str(obj),
                ]
                proc = _run(cmd)
                self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                syms = _defined_symbols(obj)
                forbidden = sorted(
                    s for s in syms
                    if "WinChapter" in s or "ChapterVictory" in s
                )
                self.assertEqual(
                    forbidden,
                    [],
                    f"release object {name} must omit debug victory symbols: {forbidden}",
                )


if __name__ == "__main__":
    unittest.main()
