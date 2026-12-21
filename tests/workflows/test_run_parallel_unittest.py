"""Regression tests for scripts/modernize/run_parallel_unittest.py (#577)."""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile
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
            rendezvous = root / "rendezvous"
            rendezvous.mkdir()
            # Deterministic cross-process barrier: each of 4 workers announces
            # startup and waits until all 4 workers are concurrently alive.
            # This cannot succeed under serial execution and does not depend on
            # machine speed or shared-runner scheduling jitter.
            for idx in range(4):
                (root / f"test_mod_{idx}.py").write_text(
                    "import pathlib, time, unittest\n"
                    f"RENDEZVOUS = pathlib.Path({str(rendezvous)!r})\n"
                    f"class Mod{idx}Tests(unittest.TestCase):\n"
                    "    def test_barrier(self):\n"
                    f"        (RENDEZVOUS / 'ready_{idx}').write_text('1', encoding='ascii')\n"
                    "        deadline = time.monotonic() + 15.0\n"
                    "        while time.monotonic() < deadline:\n"
                    "            if len(list(RENDEZVOUS.glob('ready_*'))) == 4:\n"
                    "                return\n"
                    "            time.sleep(0.02)\n"
                    "        self.fail('workers did not overlap concurrently at rendezvous')\n",
                    encoding="utf-8",
                )
            res = self._run_runner(
                [
                    "--workers", "4",
                    "test_mod_0", "test_mod_1", "test_mod_2", "test_mod_3", "-v",
                ],
                cwd=root,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("4/4 target(s) passed", res.stdout)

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

    def test_silent_sys_exit_zero_during_import_fails_closed(self):
        with tempfile.TemporaryDirectory(prefix="parallel-ut-sysexit-") as tmp:
            root = Path(tmp)
            (root / "test_early_exit.py").write_text(
                "import sys\n"
                "sys.exit(0)\n",
                encoding="utf-8",
            )
            res = self._run_runner(["--workers", "1", "test_early_exit", "-v"], cwd=root)
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("without a positive unittest completion summary", res.stderr)

    def test_discover_preserves_load_tests_owning_module(self):
        with tempfile.TemporaryDirectory(prefix="parallel-ut-loadtests-") as tmp:
            root = Path(tmp)
            suite_dir = root / "suite"
            suite_dir.mkdir()
            (suite_dir / "support.py").write_text(
                "import unittest\n"
                "class ConfigurableCase(unittest.TestCase):\n"
                "    def __init__(self, methodName='runTest', should_fail=False):\n"
                "        super().__init__(methodName)\n"
                "        self.should_fail = should_fail\n"
                "    def test_configured(self):\n"
                "        if self.should_fail:\n"
                "            self.fail('configured failure from load_tests')\n",
                encoding="utf-8",
            )
            (suite_dir / "test_selected_native.py").write_text(
                "import unittest\n"
                "from support import ConfigurableCase\n"
                "def load_tests(loader, tests, pattern):\n"
                "    return unittest.TestSuite([ConfigurableCase('test_configured', should_fail=True)])\n",
                encoding="utf-8",
            )
            res = self._run_runner(
                ["discover", "-s", "suite", "-p", "test_*_native.py", "-v", "--workers", "2"],
                cwd=root,
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("test_selected_native", res.stderr)
            self.assertIn("configured failure from load_tests", res.stderr)

    def test_discover_preserves_pattern_argument_to_load_tests(self):
        with tempfile.TemporaryDirectory(prefix="parallel-ut-pattern-") as tmp:
            root = Path(tmp)
            suite_dir = root / "suite"
            suite_dir.mkdir()
            (suite_dir / "support_pat.py").write_text(
                "import unittest\n"
                "class PatternCase(unittest.TestCase):\n"
                "    def __init__(self, methodName='runTest', observed_pattern=None):\n"
                "        super().__init__(methodName)\n"
                "        self.observed_pattern = observed_pattern\n"
                "    def test_check(self):\n"
                "        if self.observed_pattern == 'test_*_native.py':\n"
                "            self.fail('pattern-selected failure from load_tests')\n",
                encoding="utf-8",
            )
            (suite_dir / "test_pattern_native.py").write_text(
                "import unittest\n"
                "from support_pat import PatternCase\n"
                "def load_tests(loader, tests, pattern):\n"
                "    return unittest.TestSuite([PatternCase('test_check', observed_pattern=pattern)])\n",
                encoding="utf-8",
            )
            res = self._run_runner(
                ["discover", "-s", "suite", "-p", "test_*_native.py", "-v", "--workers", "2"],
                cwd=root,
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("test_pattern_native", res.stderr)
            self.assertIn("pattern-selected failure from load_tests", res.stderr)


if __name__ == "__main__":
    unittest.main()
