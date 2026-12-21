"""Regression tests for scripts/modernize/run_parallel_unittest.py (#577)."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
RUNNER = REPO_ROOT / "scripts" / "modernize" / "run_parallel_unittest.py"


class ParallelUnittestRunnerTests(unittest.TestCase):
    def _run_runner(self, args: list[str], *, cwd: Path, env: dict[str, str] | None = None):
        return subprocess.run(
            [sys.executable, str(RUNNER), *args],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def test_parallel_targets_run_concurrently_and_pass(self):
        with tempfile.TemporaryDirectory(prefix="parallel-ut-pass-") as tmp:
            root = Path(tmp)
            for idx in range(4):
                (root / f"test_mod_{idx}.py").write_text(
                    "import time, unittest\n"
                    f"class Mod{idx}Tests(unittest.TestCase):\n"
                    "    def test_sleep(self):\n"
                    "        time.sleep(0.35)\n"
                    f"        self.assertEqual({idx} + 1, {idx + 1})\n",
                    encoding="utf-8",
                )
            started = time.monotonic()
            res = self._run_runner(
                [
                    "--workers", "4",
                    "test_mod_0", "test_mod_1", "test_mod_2", "test_mod_3", "-v",
                ],
                cwd=root,
            )
            elapsed = time.monotonic() - started
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("4/4 target(s) passed", res.stdout)
            # 4 x 0.35s = 1.40s serial; 4 workers must complete well below serial sum.
            self.assertLess(elapsed, 1.2, f"expected parallel execution, took {elapsed:.2f}s")

    def test_failing_target_fails_closed(self):
        with tempfile.TemporaryDirectory(prefix="parallel-ut-fail-") as tmp:
            root = Path(tmp)
            (root / "test_good.py").write_text(
                "import unittest\n"
                "class GoodTests(unittest.TestCase):\n"
                "    def test_ok(self):\n"
                "        self.assertTrue(True)\n",
                encoding="utf-8",
            )
            (root / "test_bad.py").write_text(
                "import unittest\n"
                "class BadTests(unittest.TestCase):\n"
                "    def test_boom(self):\n"
                "        self.fail('deliberate negative control')\n",
                encoding="utf-8",
            )
            res = self._run_runner(
                ["--workers", "2", "test_good", "test_bad", "-v"],
                cwd=root,
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("1/2 target(s) passed", res.stdout)
            self.assertIn("test_bad", res.stderr)
            self.assertIn("deliberate negative control", res.stderr)

    def test_discover_mode_runs_matching_modules_and_fails_on_empty_or_import_error(self):
        with tempfile.TemporaryDirectory(prefix="parallel-ut-disc-") as tmp:
            root = Path(tmp)
            suite_dir = root / "suite"
            suite_dir.mkdir()
            (suite_dir / "test_alpha_native.py").write_text(
                "import unittest\n"
                "class AlphaTests(unittest.TestCase):\n"
                "    def test_a(self):\n"
                "        self.assertEqual(2 * 2, 4)\n",
                encoding="utf-8",
            )
            (suite_dir / "test_beta_native.py").write_text(
                "import unittest\n"
                "class BetaTests(unittest.TestCase):\n"
                "    def test_b(self):\n"
                "        self.assertEqual(3 * 3, 9)\n",
                encoding="utf-8",
            )
            (suite_dir / "test_ignored.py").write_text(
                "import unittest\n"
                "class IgnoredTests(unittest.TestCase):\n"
                "    def test_fail_if_selected(self):\n"
                "        self.fail('must not match pattern')\n",
                encoding="utf-8",
            )

            ok = self._run_runner(
                ["discover", "-s", "suite", "-p", "test_*_native.py", "-v", "--workers", "2"],
                cwd=root,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertIn("2/2 target(s) passed", ok.stdout)
            self.assertIn("test_alpha_native", ok.stdout)
            self.assertIn("test_beta_native", ok.stdout)

            # Negative control 1: zero discovered modules must fail closed.
            empty = self._run_runner(
                ["discover", "-s", "suite", "-p", "test_nonexistent_*.py"],
                cwd=root,
            )
            self.assertNotEqual(empty.returncode, 0)
            self.assertIn("found 0 test modules", empty.stderr)

            # Negative control 2: broken module import must fail closed.
            (suite_dir / "test_broken_native.py").write_text(
                "import nonexistent_module_for_issue_577_negative_control\n",
                encoding="utf-8",
            )
            broken = self._run_runner(
                ["discover", "-s", "suite", "-p", "test_*_native.py"],
                cwd=root,
            )
            self.assertNotEqual(broken.returncode, 0)
            self.assertIn("ERROR discovering tests", broken.stderr)

    def test_invalid_workers_rejected(self):
        with tempfile.TemporaryDirectory(prefix="parallel-ut-workers-") as tmp:
            res = self._run_runner(["--workers", "0", "dummy"], cwd=Path(tmp))
            self.assertNotEqual(res.returncode, 0)

    def test_zero_tests_target_fails_closed(self):
        with tempfile.TemporaryDirectory(prefix="parallel-ut-empty-") as tmp:
            root = Path(tmp)
            (root / "test_empty.py").write_text("# no test cases\n", encoding="utf-8")
            res = self._run_runner(["--workers", "1", "test_empty", "-v"], cwd=root)
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("executed 0 tests", res.stderr)


if __name__ == "__main__":
    unittest.main()
