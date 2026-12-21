"""Regression tests for scripts/modernize/cached_cc.py (#577)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
CACHED_CC = REPO_ROOT / "scripts" / "modernize" / "cached_cc.py"
HOST_CC = shutil.which("cc") or shutil.which("gcc")


@unittest.skipUnless(HOST_CC, "host C compiler required")
class CachedCompilerTests(unittest.TestCase):
    def _compile(
        self,
        cache_dir: Path,
        src: Path,
        out: Path,
        dep: Path,
        extra_flags: list[str],
        *,
        cwd: Path,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(CACHED_CC),
                "--cache-dir",
                str(cache_dir),
                "--cc",
                HOST_CC,
                "--",
                *extra_flags,
                "-MMD",
                "-MP",
                "-MF",
                str(dep),
                "-MQ",
                str(out),
                "-c",
                str(src),
                "-o",
                str(out),
            ],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def test_unused_macro_hits_cache_with_identical_object_and_fresh_depfile(self):
        with tempfile.TemporaryDirectory(prefix="cached-cc-hit-") as tmp:
            root = Path(tmp)
            cache = root / "cache"
            hdr = root / "vals.h"
            hdr.write_text("#define BASE_VAL 41\n", encoding="ascii")
            src = root / "unit.c"
            src.write_text(
                '#include "vals.h"\n'
                "int compute(void) { return BASE_VAL + 1; }\n",
                encoding="ascii",
            )
            out1, dep1 = root / "p1" / "unit.o", root / "p1" / "unit.d"
            out2, dep2 = root / "p2" / "unit.o", root / "p2" / "unit.d"
            out1.parent.mkdir()
            out2.parent.mkdir()

            r1 = self._compile(
                cache, src, out1, dep1,
                ["-O2", "-I", str(root), "-DUNUSED_PROFILE_A=1"],
                cwd=root,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr)
            cached_objs = list(cache.rglob("*.o"))
            self.assertEqual(len(cached_objs), 1)

            # Different unused -D macro must hit the exact same cache entry.
            r2 = self._compile(
                cache, src, out2, dep2,
                ["-O2", "-I", str(root), "-DUNUSED_PROFILE_A=0", "-DOTHER_UNUSED=99"],
                cwd=root,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertEqual(len(list(cache.rglob("*.o"))), 1)
            self.assertEqual(out1.read_bytes(), out2.read_bytes())
            self.assertIn(str(out2), dep2.read_text(encoding="utf-8"))
            self.assertIn("vals.h", dep2.read_text(encoding="utf-8"))

    def test_used_macro_header_edit_and_opt_level_invalidate_cache(self):
        with tempfile.TemporaryDirectory(prefix="cached-cc-miss-") as tmp:
            root = Path(tmp)
            cache = root / "cache"
            hdr = root / "cfg.h"
            hdr.write_text("#define HDR_OFFSET 10\n", encoding="ascii")
            src = root / "unit.c"
            src.write_text(
                '#include "cfg.h"\n'
                "#ifndef MODE_VAL\n#define MODE_VAL 1\n#endif\n"
                "int f(int x) { return x + HDR_OFFSET + MODE_VAL; }\n",
                encoding="ascii",
            )
            out_base = root / "base.o"
            out_macro = root / "macro.o"
            out_hdr = root / "hdr.o"
            out_opt = root / "opt.o"

            self.assertEqual(
                self._compile(cache, src, out_base, root / "base.d", ["-O1", "-I", str(root), "-DMODE_VAL=1"], cwd=root).returncode,
                0,
            )
            self.assertEqual(len(list(cache.rglob("*.o"))), 1)

            # 1) Used -D change must miss and produce distinct object bytes.
            self.assertEqual(
                self._compile(cache, src, out_macro, root / "macro.d", ["-O1", "-I", str(root), "-DMODE_VAL=7"], cwd=root).returncode,
                0,
            )
            self.assertEqual(len(list(cache.rglob("*.o"))), 2)
            self.assertNotEqual(out_base.read_bytes(), out_macro.read_bytes())

            # 2) Header change must miss and produce distinct object bytes.
            hdr.write_text("#define HDR_OFFSET 99\n", encoding="ascii")
            self.assertEqual(
                self._compile(cache, src, out_hdr, root / "hdr.d", ["-O1", "-I", str(root), "-DMODE_VAL=1"], cwd=root).returncode,
                0,
            )
            self.assertEqual(len(list(cache.rglob("*.o"))), 3)
            self.assertNotEqual(out_base.read_bytes(), out_hdr.read_bytes())

            # 3) Backend optimization-level change (-O1 -> -O0) must miss cache.
            self.assertEqual(
                self._compile(cache, src, out_opt, root / "opt.d", ["-O0", "-I", str(root), "-DMODE_VAL=1"], cwd=root).returncode,
                0,
            )
            self.assertEqual(len(list(cache.rglob("*.o"))), 4)

    def test_failed_compile_is_not_cached_and_concurrent_writers_stay_clean(self):
        with tempfile.TemporaryDirectory(prefix="cached-cc-err-") as tmp:
            root = Path(tmp)
            cache = root / "cache"
            bad = root / "bad.c"
            # Valid preprocessor input that is a guaranteed backend error on GCC 13/14 without -Werror.
            bad.write_text("int broken(void) { return undeclared_issue_577_symbol; }\n", encoding="ascii")
            res = self._compile(cache, bad, root / "bad.o", root / "bad.d", ["-O2"], cwd=root)
            self.assertNotEqual(res.returncode, 0)
            self.assertEqual(list(cache.rglob("*.o")), [])

            good = root / "good.c"
            good.write_text("int ok(int v) { return v * 3; }\n", encoding="ascii")

            def worker(idx: int) -> bytes:
                sub = root / f"w{idx}"
                sub.mkdir()
                out = sub / "good.o"
                r = self._compile(cache, good, out, sub / "good.d", ["-O2", f"-DUNUSED_{idx}={idx}"], cwd=root)
                self.assertEqual(r.returncode, 0, r.stderr)
                return out.read_bytes()

            with ThreadPoolExecutor(max_workers=4) as pool:
                blobs = list(pool.map(worker, range(4)))
            self.assertEqual(len(set(blobs)), 1)
            self.assertEqual(len(list(cache.rglob("*.o"))), 1)

    def test_modern_mk_enables_cache_only_for_non_dry_run_builds(self):
        # Verify modern_compile_c selects cached_cc.py when MODERN_CC_CACHE_DIR
        # is non-empty and MODERN_DRY_RUN is empty (ordinary build), while
        # bypassing the cache when MODERN_DRY_RUN=1 or under `make -n`.
        with tempfile.TemporaryDirectory(prefix="cached-cc-mk-") as tmp:
            root = Path(tmp)
            probe_mk = root / "probe.mk"
            probe_mk.write_text(
                "include modern.mk\n"
                "show-compile-recipe:\n"
                "\t$(info $(modern_compile_c))\n"
                "\t@:\n",
                encoding="ascii",
            )
            # 1) Ordinary build: MODERN_DRY_RUN empty, MODERN_CC_CACHE_DIR set -> uses cached_cc.py
            normal = subprocess.run(
                [
                    "make", "--no-print-directory", "-f", str(probe_mk),
                    "show-compile-recipe",
                    f"MODERN_CC_CACHE_DIR={root / 'cache'}",
                    "MODERN_DRY_RUN=",
                ],
                cwd=REPO_ROOT, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(normal.returncode, 0, normal.stdout + normal.stderr)
            self.assertIn("scripts/modernize/cached_cc.py", normal.stdout)

            # 2) Context capture (MODERN_DRY_RUN=1): must bypass cache
            dry = subprocess.run(
                [
                    "make", "--no-print-directory", "-f", str(probe_mk),
                    "show-compile-recipe",
                    f"MODERN_CC_CACHE_DIR={root / 'cache'}",
                    "MODERN_DRY_RUN=1",
                ],
                cwd=REPO_ROOT, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
            self.assertNotIn("scripts/modernize/cached_cc.py", dry.stdout)

            # 3) `make -n`: must bypass cache
            dry_n = subprocess.run(
                [
                    "make", "--no-print-directory", "-n", "-f", str(probe_mk),
                    "show-compile-recipe",
                    f"MODERN_CC_CACHE_DIR={root / 'cache'}",
                    "MODERN_DRY_RUN=",
                ],
                cwd=REPO_ROOT, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(dry_n.returncode, 0, dry_n.stdout + dry_n.stderr)
            self.assertNotIn("scripts/modernize/cached_cc.py", dry_n.stdout)


if __name__ == "__main__":
    unittest.main()
