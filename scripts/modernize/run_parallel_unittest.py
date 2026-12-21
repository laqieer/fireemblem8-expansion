#!/usr/bin/env python3
"""Run isolated unittest targets or discovered modules in parallel subprocesses.

Used by modern.mk's debug native-check recipe so independent TemporaryDirectory-
isolated unittest targets saturate multi-core CI runners instead of executing
serially while other cores sit idle. Preserves fail-closed semantics: any
import error, zero-test discovery, or non-zero worker exit fails the run.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import unittest


def default_workers() -> int:
    env_override = os.environ.get("MODERN_PARALLEL_TEST_WORKERS")
    if env_override is not None and env_override.strip() != "":
        try:
            parsed = int(env_override)
        except ValueError as exc:
            raise ValueError(
                f"MODERN_PARALLEL_TEST_WORKERS must be a positive integer, got {env_override!r}"
            ) from exc
        if parsed < 1:
            raise ValueError(
                f"MODERN_PARALLEL_TEST_WORKERS must be >= 1, got {parsed}"
            )
        return parsed
    return max(1, min(4, os.cpu_count() or 1))


def _iter_test_cases(suite: unittest.TestSuite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_test_cases(item)
        else:
            yield item


def discover_modules(
    start_dir: str,
    pattern: str,
    top_level_dir: str | None = None,
) -> tuple[list[str], list[str]]:
    """Discover unittest module names under start_dir, preserving discovery owners.

    Records each module passed to TestLoader.loadTestsFromModule (rather than
    inspecting each TestCase's __module__), so a discovery module with custom
    load_tests() returning cases imported from helper modules is scheduled as
    the discovery-owning module itself.
    """
    start_path = Path(start_dir)
    if not start_path.is_dir():
        raise RuntimeError(f"unittest discovery start directory does not exist: {start_dir}")

    discovered_owners: list[str] = []
    seen_owners: set[str] = set()

    class _RecordingTestLoader(unittest.TestLoader):
        def loadTestsFromModule(self, module, *args, **kwargs):
            mod_suite = super().loadTestsFromModule(module, *args, **kwargs)
            has_cases = False
            for case in _iter_test_cases(mod_suite):
                cls_name = type(case).__name__
                if cls_name != "_FailedTest" and type(case).__module__ != "unittest.loader":
                    has_cases = True
                    break
            if has_cases and module.__name__ not in seen_owners:
                seen_owners.add(module.__name__)
                discovered_owners.append(module.__name__)
            return mod_suite

    loader = _RecordingTestLoader()
    suite = loader.discover(
        start_dir=str(start_path),
        pattern=pattern,
        top_level_dir=top_level_dir,
    )
    errors: list[str] = []
    for case in _iter_test_cases(suite):
        cls_name = type(case).__name__
        if cls_name == "_FailedTest" or type(case).__module__ == "unittest.loader":
            exc = getattr(case, "_exception", None)
            errors.append(f"{case.id()}: {exc}" if exc else case.id())
    return sorted(discovered_owners), errors


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run isolated unittest targets or discovered modules in parallel.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Maximum concurrent unittest worker processes (default: min(4, cpu_count)).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Pass -v to each unittest worker process.",
    )
    parser.add_argument(
        "args",
        nargs="+",
        help="Either explicit unittest targets, or: discover -s <dir> -p <pattern> [-t <top>].",
    )
    # Handle flags appearing after 'discover' or target names (matching python3 -m unittest).
    known_workers: int | None = None
    verbose = False
    rest: list[str] = []
    idx = 0
    while idx < len(argv):
        tok = argv[idx]
        if tok in ("-v", "--verbose"):
            verbose = True
            idx += 1
        elif tok == "--workers":
            if idx + 1 >= len(argv):
                parser.error("--workers requires an integer argument")
            try:
                known_workers = int(argv[idx + 1])
            except ValueError:
                parser.error(f"--workers must be an integer, got {argv[idx + 1]!r}")
            idx += 2
        elif tok.startswith("--workers="):
            raw = tok.split("=", 1)[1]
            try:
                known_workers = int(raw)
            except ValueError:
                parser.error(f"--workers must be an integer, got {raw!r}")
            idx += 1
        else:
            rest.append(tok)
            idx += 1

    if not rest:
        parser.error("at least one unittest target or 'discover' subcommand is required")

    workers = default_workers() if known_workers is None else known_workers
    if workers < 1:
        parser.error(f"--workers must be >= 1, got {workers}")

    if rest[0] == "discover":
        disc_parser = argparse.ArgumentParser(prog="run_parallel_unittest.py discover")
        disc_parser.add_argument("-s", "--start-directory", default=".")
        disc_parser.add_argument("-p", "--pattern", default="test*.py")
        disc_parser.add_argument("-t", "--top-level-directory", default=None)
        disc_ns = disc_parser.parse_args(rest[1:])
        return argparse.Namespace(
            mode="discover",
            workers=workers,
            verbose=verbose,
            start_dir=disc_ns.start_directory,
            pattern=disc_ns.pattern,
            top_level_dir=disc_ns.top_level_directory,
            targets=[],
        )

    return argparse.Namespace(
        mode="targets",
        workers=workers,
        verbose=verbose,
        start_dir=None,
        pattern=None,
        top_level_dir=None,
        targets=rest,
    )


def _worker_env(extra_pythonpaths: list[str]) -> dict[str, str]:
    env = dict(os.environ)
    if extra_pythonpaths:
        existing = env.get("PYTHONPATH", "")
        parts = [p for p in extra_pythonpaths if p]
        if existing:
            parts.append(existing)
        env["PYTHONPATH"] = os.pathsep.join(parts)
    return env


def _run_discovered_module_worker(module_name: str, pattern: str, verbose: bool) -> int:
    loader = unittest.TestLoader()
    module = importlib.import_module(module_name)
    suite = loader.loadTestsFromModule(module, pattern=pattern)
    runner = unittest.TextTestRunner(verbosity=2 if verbose else 1)
    result = runner.run(suite)
    if result.testsRun == 0:
        return 5
    return 0 if result.wasSuccessful() else 1


def _run_one(
    target: str,
    *,
    verbose: bool,
    env: dict[str, str],
    cwd: str,
    discover_pattern: str | None = None,
) -> tuple[str, int, float, str, str]:
    if discover_pattern is not None:
        cmd = [
            sys.executable,
            os.path.abspath(__file__),
            "--worker-module",
            target,
            "--worker-pattern",
            discover_pattern,
        ]
        if verbose:
            cmd.append("-v")
    else:
        cmd = [sys.executable, "-m", "unittest"]
        if verbose:
            cmd.append("-v")
        cmd.append(target)
    started = time.monotonic()
    completed = subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    elapsed = time.monotonic() - started
    rc = completed.returncode
    err = completed.stderr
    summary_match = re.search(r"^Ran (\d+) tests? in ", err, re.MULTILINE)
    ran_count = int(summary_match.group(1)) if summary_match else None
    has_ok_footer = bool(re.search(r"^OK(?:\s*\(.*\))?$", err, re.MULTILINE))
    if ran_count == 0:
        if rc == 0:
            rc = 1
        err = (err + "\n" if err and not err.endswith("\n") else err) + (
            f"ERROR: unittest target {target!r} executed 0 tests (fail-closed)\n"
        )
    elif rc == 0 and (ran_count is None or ran_count < 1 or not has_ok_footer):
        rc = 1
        err = (err + "\n" if err and not err.endswith("\n") else err) + (
            f"ERROR: unittest target {target!r} exited 0 without a positive unittest "
            "completion summary (fail-closed)\n"
        )
    return target, rc, elapsed, completed.stdout, err


def main(argv: list[str] | None = None) -> int:
    raw_argv = sys.argv[1:] if argv is None else argv
    if "--worker-module" in raw_argv:
        wp = argparse.ArgumentParser(prog="run_parallel_unittest.py --worker-module")
        wp.add_argument("--worker-module", required=True)
        wp.add_argument("--worker-pattern", required=True)
        wp.add_argument("-v", "--verbose", action="store_true")
        wns = wp.parse_args(raw_argv)
        return _run_discovered_module_worker(
            wns.worker_module, wns.worker_pattern, wns.verbose
        )

    ns = parse_args(raw_argv)
    cwd = os.getcwd()
    extra_pythonpaths: list[str] = []

    if ns.mode == "discover":
        extra_pythonpaths = [
            os.path.abspath(ns.top_level_dir or ns.start_dir),
            os.path.abspath(cwd),
        ]
        # Ensure discovery itself sees the same import roots as the workers.
        added_paths: list[str] = []
        for path in reversed(extra_pythonpaths):
            if path not in sys.path:
                sys.path.insert(0, path)
                added_paths.append(path)
        try:
            targets, errors = discover_modules(
                ns.start_dir, ns.pattern, ns.top_level_dir
            )
        finally:
            for path in added_paths:
                if path in sys.path:
                    sys.path.remove(path)
        if errors:
            for err in errors:
                print(f"ERROR discovering tests: {err}", file=sys.stderr)
            return 1
        if not targets:
            print(
                f"ERROR: unittest discovery found 0 test modules under {ns.start_dir!r} "
                f"matching {ns.pattern!r}",
                file=sys.stderr,
            )
            return 1
    else:
        targets = list(ns.targets)

    worker_count = min(ns.workers, len(targets))
    env = _worker_env(extra_pythonpaths)
    lock = threading.Lock()
    results: list[tuple[str, int, float, str, str]] = []
    wall_start = time.monotonic()

    print(
        f"run_parallel_unittest: executing {len(targets)} target(s) across "
        f"{worker_count} worker(s)",
        flush=True,
    )

    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        futures = {
            pool.submit(
                _run_one,
                target,
                verbose=ns.verbose,
                env=env,
                cwd=cwd,
                discover_pattern=ns.pattern if ns.mode == "discover" else None,
            ): target
            for target in targets
        }
        for future in as_completed(futures):
            target, rc, elapsed, out, err = future.result()
            results.append((target, rc, elapsed, out, err))
            status = "OK" if rc == 0 else f"FAILED(rc={rc})"
            with lock:
                print(f"=== [{status}] {target} ({elapsed:.1f}s) ===", flush=True)
                if out:
                    sys.stdout.write(out)
                    if not out.endswith("\n"):
                        sys.stdout.write("\n")
                    sys.stdout.flush()
                if err:
                    sys.stderr.write(err)
                    if not err.endswith("\n"):
                        sys.stderr.write("\n")
                    sys.stderr.flush()

    wall_elapsed = time.monotonic() - wall_start
    cpu_sum = sum(item[2] for item in results)
    failures = [item for item in results if item[1] != 0]

    print(
        f"run_parallel_unittest: {len(results) - len(failures)}/{len(results)} target(s) passed "
        f"in {wall_elapsed:.1f}s wall ({cpu_sum:.1f}s cumulative across {worker_count} workers)",
        flush=True,
    )
    if failures:
        print("Failed targets:", file=sys.stderr)
        for target, rc, elapsed, _, _ in sorted(failures):
            print(f"  - {target} (rc={rc}, {elapsed:.1f}s)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
