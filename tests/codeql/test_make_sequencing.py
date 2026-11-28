"""Exercise the CodeQL target with real GCC and disposable fixture sources."""

from __future__ import annotations

import os
import select
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
HARNESSES = (
    "sio_protocol_host_test",
    "runtime_bounds_host_test",
    "png_bounds_host_test",
)
SOURCES = {
    HARNESSES[0]: ("src/sio_core.c",),
    HARNESSES[1]: ("src/bmtrick.c", "src/event.c", "src/eventscr.c"),
    HARNESSES[2]: ("tools/gbagfx/convert_png.c",),
}
ANALYZED = ("src/sio_core.c", "src/event.c", "tools/gbagfx/convert_png.c")
COMPILER_OBSERVER = (
    "#!/usr/bin/env python3\nimport os, re, signal, subprocess, sys\n"
    "pid = os.getpid()\n"
    "with open(os.environ['PROBE_LOG'], 'a') as f: f.write(f'compiler {pid}\\n')\n"
    "child = None\n"
    "pending = []\n"
    "def forward(signum, frame):\n"
    "    if child is None: pending.append(signum)\n"
    "    else:\n"
    "        try: child.send_signal(signum)\n"
    "        except ProcessLookupError: pass\n"
    "for sig in (signal.SIGINT, signal.SIGTERM): signal.signal(sig, forward)\n"
    "child = subprocess.Popen([os.environ['PROBE_CC'], *sys.argv[1:]], "
    "stderr=subprocess.PIPE)\n"
    "for sig in pending: forward(sig, None)\n"
    "_, stderr = child.communicate()\n"
    "pattern = (r'(?m)^(.+):\\d+:\\d+: (warning|error): .* ' "
    "r'\\[-W((?:error=)?analyzer-[^]]+)\\]$')\n"
    "for match in re.finditer(pattern, stderr.decode('utf-8', errors='replace')):\n"
    "    actual = os.path.realpath(match.group(1))\n"
    f"    for path in {ANALYZED!r}:\n"
    "        if actual == os.path.realpath(os.path.join(os.environ['PROBE_ROOT'], path)):\n"
    "            with open(os.environ['PROBE_LOG'], 'a') as f: "
    "f.write(f'analyzer {pid} {path} {match.group(2)} {match.group(3)}\\n')\n"
    "sys.stderr.buffer.write(stderr)\n"
    "raise SystemExit(child.returncode if child.returncode >= 0 else "
    "128 - child.returncode)\n"
)


def overlay(source, destination, excluded):
    destination.mkdir()
    for path in source.iterdir():
        if path.name not in excluded:
            (destination / path.name).symlink_to(path, target_is_directory=path.is_dir())


def marker(path):
    return "probe_" + path.replace("/", "_").replace(".", "_")


class CodeqlMakeSequencingTests(unittest.TestCase):
    def run_target(self, *, failing="", defective="", diagnose_all=False,
                   analyzer_alias=False, early_probe=False):
        compiler = shutil.which("gcc")
        make = shutil.which("make")
        self.assertIsNotNone(compiler, "GCC is required by the CodeQL analyzer lane")
        self.assertIsNotNone(make, "GNU Make is required")
        if not os.path.isabs(make):
            make = os.getcwd() + "/" + make

        with tempfile.TemporaryDirectory(prefix="codeql-sequencing-") as directory:
            root = Path(directory)
            work = root / "work"
            excluded = {".dep", "src", "tests", "tools", "build",
                        "GNUmakefile", "config.autotools.mk"}
            if analyzer_alias or early_probe:
                excluded.add("Makefile")
            overlay(ROOT, work, excluded)
            if analyzer_alias or early_probe:
                makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
                if analyzer_alias:
                    makefile += "\n.PHONY: analyzer-alias\nanalyzer-alias: codeql-fanalyzer-test\n"
                if early_probe:
                    makefile += (
                        "\n.PHONY: early-analyzer-probe\n"
                        "codeql-alerts-test: early-analyzer-probe\n"
                        "early-analyzer-probe:\n"
                        "\t$(HOST_CC) $(CODEQL_ANALYZER_PROBE_FLAGS) "
                        "-x c -c /dev/null -o /dev/null\n"
                    )
                (work / "Makefile").write_text(makefile, encoding="utf-8")
            (work / "build").mkdir()
            overlay(ROOT / "src", work / "src",
                    {"sio_core.c", "bmtrick.c", "event.c", "eventscr.c"})
            overlay(ROOT / "tests", work / "tests", {"codeql"})
            (work / "tests" / "codeql").mkdir()
            (work / "tools").mkdir()
            for path in (ROOT / "tools").iterdir():
                if path.is_dir():
                    tool = work / "tools" / path.name
                    tool.mkdir()
                    (tool / "Makefile").write_text("all:\n\t@:\n%:\n\t@:\n", encoding="utf-8")

            for path in {source for sources in SOURCES.values() for source in sources}:
                body = f"int {marker(path)}(void) {{ return 1; }}\n"
                if diagnose_all and path in ANALYZED:
                    body += ('#pragma GCC diagnostic warning "-Wanalyzer-double-free"\n'
                             '#pragma GCC diagnostic warning "-Wanalyzer-use-of-uninitialized-value"\n'
                             '#pragma GCC diagnostic warning "-Wanalyzer-malloc-leak"\n')
                if path == defective or (diagnose_all and path in ANALYZED):
                    if path == "src/event.c":
                        body += "int sentinel(int x) { int i; if (x) i = 1; return i; }\n"
                    else:
                        body += ('#pragma GCC diagnostic ignored "-Wuse-after-free"\n'
                                 "#include <stdlib.h>\n"
                                 "void sentinel(int x) { void *p = malloc(4); (void) x; "
                                 "free(p); free(p); }\n")
                (work / path).write_text(body, encoding="utf-8")

            for name, sources in SOURCES.items():
                declarations = "".join(f"int {marker(path)}(void);\n" for path in sources)
                calls = " + ".join(f"{marker(path)}()" for path in sources)
                body = (
                    "#include <stdio.h>\n#include <stdlib.h>\n"
                    "#include <string.h>\n" + declarations +
                    "int main(int argc, char **argv) {\n"
                    "  const char *path = getenv(\"PROBE_LOG\");\n"
                    "  const char *failure = getenv(\"PROBE_FAIL\");\n"
                    f"  if ({calls} != {len(sources)}) return 6;\n"
                    "  FILE *out = fopen(path, \"a\"); (void) argc; (void) argv;\n"
                    "  if (!out) return 3;\n"
                    f"  fprintf(out, \"harness\\t{name}\\t%s\\t%s\\n\", "
                    "getenv(\"ASAN_OPTIONS\"), getenv(\"UBSAN_OPTIONS\"));\n"
                    "  if (fclose(out)) return 4;\n"
                    f"  return failure && strcmp(failure, \"{name}\") == 0 ? 17 : 0;\n"
                    "}\n"
                )
                (work / "tests" / "codeql" / (name + ".c")).write_text(
                    body, encoding="utf-8"
                )

            bindir = root / "bin"
            bindir.mkdir()
            pkg = bindir / "pkg-config"
            pkg.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            pkg.chmod(0o755)
            observed_cc = bindir / "gcc-observer"
            observed_cc.write_text(COMPILER_OBSERVER, encoding="utf-8")
            observed_cc.chmod(0o755)
            submake = make
            if analyzer_alias:
                wrapper = bindir / "submake"
                wrapper.write_text(
                    "#!/usr/bin/env python3\nimport os, sys\n"
                    "args = ['analyzer-alias' if a == 'codeql-fanalyzer-test' else a "
                    "for a in sys.argv[1:]]\n"
                    "if args != sys.argv[1:]:\n"
                    "    with open(os.environ['PROBE_LOG'], 'a') as f: f.write('alias\\n')\n"
                    "os.execv(os.environ['PROBE_MAKE'], [os.environ['PROBE_MAKE'], *args])\n",
                    encoding="utf-8",
                )
                wrapper.chmod(0o755)
                submake = "submake"
            python = bindir / "python"
            python.write_text(
                "#!/usr/bin/env python3\nimport os, sys\n"
                "if sys.argv[1:3] == ['-m', 'unittest']: raise SystemExit(0)\n"
                f"os.execv({sys.executable!r}, [{sys.executable!r}, *sys.argv[1:]])\n",
                encoding="utf-8",
            )
            python.chmod(0o755)

            log = root / "events"
            environment = dict(os.environ, PATH=str(bindir) + os.pathsep + os.environ["PATH"],
                               PROBE_LOG=str(log), PROBE_FAIL=failing, PROBE_MAKE=make,
                               PROBE_CC=compiler, PROBE_ROOT=str(work), LC_ALL="C")
            for name in ("MAKEFLAGS", "MFLAGS", "GNUMAKEFLAGS", "MAKEFILES", "MAKELEVEL"):
                environment.pop(name, None)
            result = subprocess.run(
                [make, "--no-print-directory", "codeql-alerts-test",
                 "HOST_CC=gcc-observer", "CODEQL_TEST_DIR=build/codeql-fixture",
                 "CODEQL_REQUIRE_FANALYZER=1",
                 "ASSET_MAINTENANCE_GOALS=codeql-alerts-test codeql-fanalyzer-test",
                 "AUTOTOOLS_CONFIG_MK=config.autotools.mk",
                 "MAKE_RESTARTS=1", f"MAKE={submake}", "PYTHON=python"],
                cwd=work, env=environment, text=True, capture_output=True, timeout=60,
            )
            events = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
            return result, events

    def test_all_harnesses_run_before_real_analyzer(self):
        result, events = self.run_target(diagnose_all=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_harnesses_before_analyzer(events)
        for path in ANALYZED:
            with self.subTest(source=path):
                diagnostic = "use-of-uninitialized-value" if path == "src/event.c" else "double-free"
                self.assertTrue(any(
                    event.startswith("analyzer ")
                    and event.split(maxsplit=4)[2:] == [path, "warning", f"analyzer-{diagnostic}"]
                    for event in events
                ), events)

    def assert_harnesses_before_analyzer(self, events):
        harnesses = [(index, event.split("\t")) for index, event in enumerate(events)
                     if event.startswith("harness\t")]
        self.assertEqual(len(harnesses), len(HARNESSES), events)
        self.assertEqual(
            {(fields[1], fields[2], fields[3]) for _, fields in harnesses},
            {(name, "detect_leaks=0", "halt_on_error=1") for name in HARNESSES},
        )
        starts = {event.split()[1]: index for index, event in enumerate(events)
                  if event.startswith("compiler ")}
        analyzed = [event.split(maxsplit=4) for event in events
                    if event.startswith("analyzer ")]
        self.assertEqual({fields[2] for fields in analyzed}, set(ANALYZED), events)
        last_harness = max(index for index, _ in harnesses)
        for _, process, _, _, _ in analyzed:
            self.assertIn(process, starts, events)
            self.assertGreater(starts[process], last_harness, events)

    def test_equivalent_analyzer_alias_runs_after_harnesses(self):
        result, events = self.run_target(analyzer_alias=True, diagnose_all=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_harnesses_before_analyzer([event for event in events if event != "alias"])
        if "alias" not in events:
            self.skipTest("the recipe does not invoke the recursive analyzer goal")
        self.assertEqual(events.count("alias"), 1, events)
        self.assertLess(events.index("alias"),
                        next(index for index, event in enumerate(events)
                             if event.startswith("analyzer ")))

    def test_early_capability_probe_is_not_source_analysis(self):
        result, events = self.run_target(early_probe=True, diagnose_all=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_harnesses_before_analyzer(events)

    def test_temporary_parent_with_spaces(self):
        with tempfile.TemporaryDirectory(prefix="codeql-parent-") as directory:
            parent = Path(directory) / "path with spaces"
            parent.mkdir()
            with mock.patch.object(tempfile, "tempdir", str(parent)):
                result, events = self.run_target(diagnose_all=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_harnesses_before_analyzer(events)

    def test_compiler_observer_forwards_termination(self):
        with tempfile.TemporaryDirectory(prefix="codeql-signal-") as directory:
            root = Path(directory)
            observer = root / "observer"
            observer.write_text(COMPILER_OBSERVER, encoding="utf-8")
            observer.chmod(0o755)
            compiler = root / "compiler"
            compiler.write_text(
                "#!/usr/bin/env python3\nimport signal, sys\n"
                "def stop(signum, frame):\n"
                "    print('stopped', flush=True)\n"
                "    sys.exit(143)\n"
                "signal.signal(signal.SIGTERM, stop)\n"
                "signal.alarm(15)\n"
                "print('ready', flush=True)\n"
                "signal.pause()\n",
                encoding="utf-8",
            )
            compiler.chmod(0o755)
            environment = dict(os.environ, PROBE_CC=str(compiler), PROBE_ROOT=str(root),
                               PROBE_LOG=str(root / "events"))
            process = subprocess.Popen([str(observer)], stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True, env=environment)
            try:
                ready, _, _ = select.select([process.stdout], [], [], 10)
                self.assertTrue(ready, "compiler did not become ready")
                self.assertEqual(process.stdout.readline(), "ready\n")
                process.terminate()
                stdout, stderr = process.communicate(timeout=10)
                self.assertEqual(process.returncode, 143, stderr)
                self.assertEqual(stdout, "stopped\n")
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate(timeout=15)

    def test_compiler_observer_forwards_termination_during_startup(self):
        with tempfile.TemporaryDirectory(prefix="codeql-signal-start-") as directory:
            root = Path(directory)
            observer = root / "observer"
            observer.write_text(COMPILER_OBSERVER.replace(
                "child = subprocess.Popen(",
                "os.kill(os.getpid(), signal.SIGTERM)\nchild = subprocess.Popen(",
            ), encoding="utf-8")
            observer.chmod(0o755)
            environment = dict(os.environ, PROBE_CC="/bin/sleep", PROBE_ROOT=str(root),
                               PROBE_LOG=str(root / "events"))
            result = subprocess.run([str(observer), "2"], env=environment,
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 143, result.stderr)

    def test_configured_source_uses_fixture_makefile(self):
        with tempfile.TemporaryDirectory(prefix="codeql-configured-source-") as directory:
            source = Path(directory) / "source"
            overlay(ROOT, source, {".dep", "GNUmakefile", "config.autotools.mk"})
            (source / "GNUmakefile").write_text(
                "%:\n\t$(MAKE) -C nonexistent $@\n", encoding="utf-8"
            )
            (source / "config.autotools.mk").write_text(
                "$(error configured-source fragment reached the fixture)\n", encoding="utf-8"
            )
            dependency = source / ".dep" / "src" / "sio_core.d"
            dependency.parent.mkdir(parents=True)
            sentinel = "# checkout sentinel\nsrc/sio_core.o: src/sio_core.c\n"
            dependency.write_text(sentinel, encoding="utf-8")
            os.utime(dependency, (1, 1))
            with mock.patch.dict(globals(), ROOT=source):
                result, events = self.run_target(diagnose_all=True, analyzer_alias=True)
            self.assertEqual(dependency.read_text(encoding="utf-8"), sentinel)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_harnesses_before_analyzer(events)

    def test_each_harness_failure_stops_before_analyzer(self):
        for name in HARNESSES:
            with self.subTest(harness=name):
                result, events = self.run_target(failing=name, diagnose_all=True)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertTrue(any(event.startswith(f"harness\t{name}\t") for event in events))
                self.assertFalse(any(event.startswith("analyzer ") for event in events), events)

    def test_each_required_analyzer_source_is_really_analyzed(self):
        for path in ANALYZED:
            with self.subTest(source=path):
                result, events = self.run_target(defective=path)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                diagnostic = "use-of-uninitialized-value" if path == "src/event.c" else "double-free"
                self.assertTrue(any(
                    event.startswith("analyzer ")
                    and event.split(maxsplit=4)[2:] == [path, "error", f"error=analyzer-{diagnostic}"]
                    for event in events
                ), events)


if __name__ == "__main__":
    unittest.main()
