import contextlib
import inspect
import io
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts.upstream_port import cli, verify as verify_mod
from scripts.workflow_pilot import metadata_event
from tests.workflows import test_build_ci_topology as topology_tests

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BUILD_WORKFLOW_PATH = os.path.join(REPO_ROOT, ".github", "workflows", "build.yml")
UPSTREAM_PORTING_PATH = os.path.join(REPO_ROOT, "docs", "upstream-porting.md")

# Issues #7/#17 remediation: the documentation step is a genuine required
# workflow gate, but it is the sole correctness step deliberately excluded
# from verify.gates(). Its exact commands and position are asserted separately
# below; localization remains part of the complete candidate mirror.
_DOCS_GOVERNANCE_STEP_NAME = "Check documentation (issues #7/#17)"
_CODEQL_ALERTS_STEP_NAME = "Run CodeQL alert regression suite (issue #84)"
_LOCALIZATION_HOST_STEP_NAME = "Run localization host test suite (issue #18)"
_GAME_LOCALIZATION_WIDTH_STEP_NAME = "Run full-game localization width contract (issue #18)"
_WORKFLOW_CONTRACT_STEP_NAME = "Run workflow contract test suite"
_WORKFLOW_PILOT_TEST_STEP_NAME = verify_mod._WORKFLOW_PILOT_TEST_STEP_NAME
_WORKFLOW_PILOT_BASELINE_STEP_NAME = (
    verify_mod._WORKFLOW_PILOT_BASELINE_STEP_NAME
)


def _parse_workflow_gate_commands(path=BUILD_WORKFLOW_PATH):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    return _parse_workflow_gate_commands_text(text)


def _parse_workflow_gate_commands_text(text):
    return [
        (step_name, list(argv))
        for _, step_name, argv in verify_mod._parse_workflow_gate_contract_text(
            text
        )
    ]


class VerifyGatesMirrorWorkflowTests(unittest.TestCase):
    """Assert verify.gates() is a literal, argv-identical, order-preserving
    mirror of the gate steps in .github/workflows/build.yml -- parsed from
    the live workflow file, not a hardcoded copy -- excluding only the
    separately tested standalone documentation-governance step."""

    def test_gate_argv_matches_workflow_commands_in_order(self):
        workflow_commands = [
            (step_name, argv)
            for step_name, argv in _parse_workflow_gate_commands()
            if step_name != _DOCS_GOVERNANCE_STEP_NAME
        ]
        gate_commands = [g.command for g in verify_mod.gates(jobs=2)]

        self.assertEqual(
            len(gate_commands),
            len(workflow_commands),
            f"verify.gates() has {len(gate_commands)} gate(s) but build.yml "
            f"has {len(workflow_commands)} mirrored gate command(s): "
            f"{[c for _, c in workflow_commands]!r}",
        )
        for gate_command, (step_name, workflow_argv) in zip(gate_commands, workflow_commands):
            self.assertEqual(
                gate_command,
                workflow_argv,
                f"gate command {gate_command!r} does not literally match "
                f"build.yml step {step_name!r} command {workflow_argv!r}",
            )

    def test_reporter_and_full_game_checks_have_independent_worker_owners(self):
        with open(BUILD_WORKFLOW_PATH, encoding="utf-8") as stream:
            _, _, jobs = verify_mod._parse_workflow_structure_text(stream.read())
        contract = [
            (job, name, command)
            for job, _, steps in jobs
            for _, name, fields in steps
            for command in verify_mod._semantic_run_commands(fields)
        ]
        gates = verify_mod.gates(jobs=2)
        reporter = next(gate for gate in gates if gate.name == "workflow-pilot-reporter-tests")
        reporter_owners = [job for job, _, argv in contract if list(argv) == reporter.command]
        self.assertEqual(reporter_owners, ["workflow-pilot-tests"])
        for gate in gates:
            if not gate.name.startswith("game-localization-"):
                continue
            with self.subTest(gate=gate.name):
                owners = [job for job, _, argv in contract if list(argv) == gate.command]
                self.assertEqual(owners, ["game-localization-tests"])
                self.assertNotEqual(owners[0], reporter_owners[0])

    def test_setup_cannot_duplicate_mirrored_gate_commands(self):
        with open(BUILD_WORKFLOW_PATH, encoding="utf-8") as stream:
            original = stream.read()
        prefix, legacy = original.split("  legacy:\n", 1)
        for _, name, command in verify_mod._parse_workflow_gate_contract_text(original):
            with self.subTest(gate=name, command=command):
                changed = prefix + "  legacy:\n" + legacy.replace(
                    "      run: ./build_tools.sh\n",
                    "      run: |\n        ./build_tools.sh\n        "
                    + shlex.join(command) + "\n",
                    1,
                )
                self.assertNotEqual(changed, original)
                with self.assertRaisesRegex(ValueError, "exactly once"):
                    verify_mod._parse_workflow_gate_contract_text(changed)

    def test_setup_helper_cannot_duplicate_mirrored_gate_commands(self):
        with open(BUILD_WORKFLOW_PATH, encoding="utf-8") as stream:
            workflow = stream.read()
        relative = os.path.join("scripts", "ci", "install_archival_compilers.sh")
        with open(os.path.join(REPO_ROOT, relative), encoding="utf-8") as stream:
            original = stream.read()
        with tempfile.TemporaryDirectory() as target:
            helper = os.path.join(target, relative)
            os.makedirs(os.path.dirname(helper))
            for _, name, command in verify_mod._parse_workflow_gate_contract_text(workflow):
                with self.subTest(gate=name, command=command):
                    with open(helper, "w", encoding="utf-8") as stream:
                        stream.write(original + "\n" + shlex.join(command) + "\n")
                    with self.assertRaisesRegex(ValueError, "exactly once"):
                        verify_mod._parse_workflow_structure_text(workflow, target)

    def test_all_locales_gate_mirrors_required_presentation_target(self):
        gate = next(
            gate
            for gate in verify_mod.gates(jobs=2)
            if gate.name == "modern-all-locales-all-features-profile"
        )
        self.assertEqual(
            gate.command,
            ["make", "expansion-modern-map-menu-presentation-check", "-j1"],
        )
        workflow_commands = dict(_parse_workflow_gate_commands())
        self.assertEqual(
            workflow_commands[
                "Build and verify all-locales/all-features map menu (issues #49/#168)"
            ],
            gate.command,
        )
        self.assertNotIn(
            ["make", "expansion-modern-all-locales-all-features-check", "-j1"],
            [command for _, command in _parse_workflow_gate_commands()],
        )

    def test_patch_release_workflow_imports_without_yaml_dependency(self):
        script = inspect.cleandoc(
            """
            import importlib.abc
            import sys

            repo_root = sys.argv[1]

            class BlockYaml(importlib.abc.MetaPathFinder):
                def find_spec(self, fullname, path=None, target=None):
                    if fullname == "yaml" or fullname.startswith("yaml."):
                        raise ModuleNotFoundError("yaml dependency blocked")
                    return None

            sys.modules.pop("yaml", None)
            sys.meta_path.insert(0, BlockYaml())
            sys.path = [repo_root] + [entry for entry in sys.path if entry]

            import tests.upstream_port.test_verify  # noqa: F401
            import tests.workflows.test_patch_release_workflow  # noqa: F401

            print("IMPORT_OK")
            """
        )
        completed = subprocess.run(
            ["python3", "-I", "-S", "-c", script, REPO_ROOT],
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout, "IMPORT_OK\n")

    def test_checkout_verification_is_not_counted_as_a_mirrored_gate(self):
        parsed = _parse_workflow_gate_commands()
        self.assertNotIn(
            "Verify checked-out revision",
            {step_name for step_name, _ in parsed},
        )
        self.assertFalse(
            any(argv and argv[0].startswith("ACTUAL_SHA=") for _, argv in parsed),
        )

    def test_ci_authority_hydration_is_setup_not_a_local_network_gate(self):
        parsed_names = {
            step_name for step_name, _ in _parse_workflow_gate_commands()
        }
        self.assertNotIn("Hydrate workflow-pilot Git authority", parsed_names)
        self.assertFalse(
            any(
                gate.command[:2] == ["git", "fetch"]
                for gate in verify_mod.gates()
            )
        )

    def test_issue_7_17_docs_governance_is_a_standalone_workflow_step_not_a_verify_gate(self):
        """Docs governance stays outside the complete candidate mirror
        while remaining required, argv-identical, and immediately after the
        artifact guard in build.yml."""
        names = [g.name for g in verify_mod.gates()]
        self.assertNotIn("docs-check-tests", names)
        self.assertNotIn("docs-check", names)

        all_workflow_commands = _parse_workflow_gate_commands()
        docs_commands = [
            argv
            for step_name, argv in all_workflow_commands
            if step_name == _DOCS_GOVERNANCE_STEP_NAME
        ]
        self.assertEqual(
            docs_commands,
            [
                [
                    "python3",
                    "-m",
                    "unittest",
                    "discover",
                    "-s",
                    "scripts/docs_check_tests",
                    "-v",
                ],
                ["python3", "scripts/check_docs.py", "--check", "--check-examples"],
            ],
            "build.yml standalone docs-governance step must still run both "
            "commands, argv-identical, even though verify.gates() no longer "
            "mirrors them",
        )

        ordered_unique_steps = []
        for step_name, _ in all_workflow_commands:
            if not ordered_unique_steps or ordered_unique_steps[-1] != step_name:
                ordered_unique_steps.append(step_name)
        docs_index = ordered_unique_steps.index(_DOCS_GOVERNANCE_STEP_NAME)
        self.assertEqual(
            ordered_unique_steps[docs_index - 1],
            "Check tracked artifacts",
            "docs-governance step must immediately follow the artifact-guard step",
        )
        self.assertEqual(
            ordered_unique_steps[docs_index + 1],
            _CODEQL_ALERTS_STEP_NAME,
            "docs-governance step must immediately precede the #84 alert gate",
        )
        codeql_index = ordered_unique_steps.index(_CODEQL_ALERTS_STEP_NAME)
        self.assertEqual(
            ordered_unique_steps[codeql_index + 1],
            "Check default build lane and quickstart legacy glue (issue #15)",
            "the #84 alert gate must immediately precede the #15 default-lane step",
        )

    def test_issue_18_localization_host_suite_is_in_mirrored_gate_set(self):
        """The current-master localization host suite is mirrored exactly."""
        names = [g.name for g in verify_mod.gates()]
        self.assertIn("localization-host-suite", names)

        all_workflow_commands = _parse_workflow_gate_commands()
        localization_commands = [
            argv
            for step_name, argv in all_workflow_commands
            if step_name == _LOCALIZATION_HOST_STEP_NAME
        ]
        self.assertEqual(
            localization_commands,
            [[
                "python3", "-m", "unittest", "discover", "-s",
                "scripts/localization/tests", "-p", "test_*.py",
            ]],
        )

        ordered_unique_steps = []
        for step_name, _ in all_workflow_commands:
            if not ordered_unique_steps or ordered_unique_steps[-1] != step_name:
                ordered_unique_steps.append(step_name)
        localization_index = ordered_unique_steps.index(_LOCALIZATION_HOST_STEP_NAME)
        self.assertEqual(
            ordered_unique_steps[localization_index - 1],
            _WORKFLOW_PILOT_BASELINE_STEP_NAME,
        )

    def test_issue_18_full_game_width_contract_is_in_mirrored_gate_set(self):
        names = [g.name for g in verify_mod.gates()]
        self.assertIn("game-localization-width-contract", names)
        commands = [
            argv
            for step_name, argv in _parse_workflow_gate_commands()
            if step_name == _GAME_LOCALIZATION_WIDTH_STEP_NAME
        ]
        expected_commands = [
            ["make", "game-localization-test"],
            ["python3", "-m", "scripts.localization.game_locales", "check"],
            ["python3", "-m", "scripts.localization.game_locales", "check-crosswalk"],
            ["python3", "-m", "scripts.localization.game_locales", "check-raw-closure"],
        ]
        self.assertEqual(commands, expected_commands)
        by_name = {gate.name: gate for gate in verify_mod.gates()}
        self.assertEqual(
            [
                by_name["game-localization-width-contract"].command,
                by_name["game-localization-catalog-check"].command,
                by_name["game-localization-crosswalk-check"].command,
                by_name["game-localization-raw-closure-check"].command,
            ],
            expected_commands,
        )

    def test_workflow_contract_suite_is_fast_and_mirrored_exactly(self):
        names = [g.name for g in verify_mod.gates()]
        self.assertIn("workflow-contract-tests", names)

        commands = [
            argv
            for step_name, argv in _parse_workflow_gate_commands()
            if step_name == _WORKFLOW_CONTRACT_STEP_NAME
        ]
        self.assertEqual(
            commands,
            [
                [
                    "python3", "-m", "unittest", "discover", "-s",
                    "tests/workflows", "-p", "test_*.py", "-v",
                ],
            ],
        )
        gates = {g.name: g for g in verify_mod.gates()}
        self.assertEqual(gates["workflow-contract-tests"].command, commands[0])
        self.assertNotIn("make", commands[0])

    def test_workflow_pilot_commands_are_mirrored_exactly_in_order(self):
        workflow_commands = _parse_workflow_gate_commands()
        pilot_commands = [
            (step_name, argv)
            for step_name, argv in workflow_commands
            if step_name
            in {
                _WORKFLOW_PILOT_TEST_STEP_NAME,
                _WORKFLOW_PILOT_BASELINE_STEP_NAME,
            }
        ]
        self.assertEqual(
            pilot_commands,
            [
                (
                    _WORKFLOW_PILOT_BASELINE_STEP_NAME,
                    [
                        "/usr/bin/python3", "-I",
                        "scripts/workflow_pilot/isolated_launcher.py",
                        "baseline",
                        "--repository-root", "$GITHUB_WORKSPACE",
                        "--fixture",
                        "scripts/workflow_pilot/tests/fixtures/baseline.json",
                        "--decisions", ".github/workflow-pilot-decisions.json",
                        "--expected",
                        "scripts/workflow_pilot/tests/fixtures/baseline_expected.json",
                        ">", "/dev/null",
                    ],
                ),
                (
                    _WORKFLOW_PILOT_TEST_STEP_NAME,
                    [
                        "$GITHUB_WORKSPACE/build/host-python/bin/python3",
                        "-I", "-c",
                        'import sys, unittest; sys.path.insert(0, "."); unittest.main(module=None)',
                        "scripts.workflow_pilot.tests.test_host_python.ReporterExecutionTests."
                        "test_real_discovery_includes_complete_handoff_modules",
                        "-v",
                    ],
                ),
                (
                    _WORKFLOW_PILOT_TEST_STEP_NAME,
                    [
                        "$GITHUB_WORKSPACE/build/host-python/bin/python3", "-I",
                        "scripts/workflow_pilot/isolated_launcher.py",
                        "reporter-tests",
                    ],
                ),
            ],
        )
        by_name = {gate.name: gate.command for gate in verify_mod.gates()}
        self.assertEqual(
            [
                by_name["workflow-pilot-baseline"],
                by_name["workflow-pilot-discovery-coverage"],
                by_name["workflow-pilot-reporter-tests"],
            ],
            [argv for _, argv in pilot_commands],
        )
        ordered_steps = [step_name for step_name, _ in workflow_commands]
        self.assertLess(
            ordered_steps.index(_WORKFLOW_CONTRACT_STEP_NAME),
            ordered_steps.index(_WORKFLOW_PILOT_TEST_STEP_NAME),
        )
        self.assertLess(
            ordered_steps.index(_WORKFLOW_PILOT_BASELINE_STEP_NAME),
            ordered_steps.index(_LOCALIZATION_HOST_STEP_NAME),
        )

    def test_host_python_workspace_expansion_is_exact_and_argument_safe(self):
        root = "/owned/source checkout"
        arguments = [
            "$GITHUB_WORKSPACE/build/host-python/bin/python3",
            "-I",
            "scripts/workflow_pilot/isolated_launcher.py",
            "reporter-tests",
        ]
        self.assertEqual(
            verify_mod._expand_workspace(arguments, root),
            [root + "/build/host-python/bin/python3", *arguments[1:]],
        )
        self.assertEqual(
            verify_mod._expand_workspace(
                ["$GITHUB_WORKSPACE", "$GITHUB_WORKSPACE/../other", "$(command)", "$HOME"], root
            ),
            [root, "$GITHUB_WORKSPACE/../other", "$(command)", "$HOME"],
        )

    def test_workflow_parser_is_linear_on_long_environment_adversary(self):
        with open(BUILD_WORKFLOW_PATH, "r", encoding="utf-8") as handle:
            workflow = handle.read()
        self.assertTrue(_parse_workflow_gate_commands_text(workflow))
        adversarial = workflow.replace(
            "    - name: Run workflow-pilot reporter regression suite (issue #176)\n"
            "      env:\n"
            "        BASH_ENV: ''\n",
            "    - name: Run workflow-pilot reporter regression suite (issue #176)\n"
            "      env:\n"
            + ("        a\n" * 50000)
            + "        BASH_ENV: ''\n",
            1,
        )
        self.assertNotEqual(adversarial, workflow)
        with self.assertRaisesRegex(
            ValueError,
            "unsupported mapping-key syntax|reviewed scrubbed environment",
        ):
            _parse_workflow_gate_commands_text(adversarial)

    def test_every_mirrored_gate_rejects_unmodeled_execution_fields(self):
        with open(BUILD_WORKFLOW_PATH, "r", encoding="utf-8") as handle:
            workflow = handle.read()
        mirrored_steps = []
        for step_name, _ in _parse_workflow_gate_commands():
            if (
                step_name != _DOCS_GOVERNANCE_STEP_NAME
                and step_name not in mirrored_steps
            ):
                mirrored_steps.append(step_name)

        variants = (
            "continue-on-error: true",
            "if: ${{ false }}",
            "shell: bash {0} || true",
            "working-directory: scripts",
            "working-directory : scripts",
            '"working-directory": scripts',
            "'working-directory' : scripts",
            '"working-\\u0064irectory": scripts',
            "? working-directory\n      : scripts",
            "!!str working-directory: scripts",
            "{working-directory: scripts}",
        )
        for step_name in mirrored_steps:
            marker = f"    - name: {step_name}\n"
            for variant in variants:
                with self.subTest(step=step_name, variant=variant):
                    changed = workflow.replace(
                        marker,
                        marker + f"      {variant}\n",
                        1,
                    )
                    self.assertNotEqual(changed, workflow)
                    with self.assertRaisesRegex(
                        ValueError,
                        "unsupported direct mapping|unsupported direct fields|"
                        "must contain exactly|duplicate direct fields",
                    ):
                        _parse_workflow_gate_commands_text(changed)

    def test_issue_15_default_lane_and_quickstart_gates_present(self):
        names = [g.name for g in verify_mod.gates()]
        self.assertIn("default-lane-check", names)
        self.assertIn("archival-dependencies-check", names)
        self.assertIn("quickstart-legacy-check", names)

        by_name = {g.name: g for g in verify_mod.gates()}
        self.assertEqual(
            by_name["default-lane-check"].command,
            [
                "python3",
                "-m",
                "unittest",
                "discover",
                "-s",
                "scripts/modernize/tests",
                "-p",
                "test_build_default_lane.py",
                "-v",
            ],
        )
        self.assertEqual(
            by_name["archival-dependencies-check"].command,
            [
                "python3",
                "-m",
                "unittest",
                "scripts.modernize.tests.test_archival_dependencies",
                "-v",
            ],
        )
        self.assertEqual(
            by_name["quickstart-legacy-check"].command,
            [
                "python3",
                "-m",
                "unittest",
                "discover",
                "-s",
                "scripts/modernize/tests",
                "-p",
                "test_quickstart.py",
                "-v",
            ],
        )

    def test_gate_names_are_unique_and_host_checks_run_first(self):
        # All current candidate Build gates remain; docs governance is
        # deliberately absent and asserted as a standalone workflow step.
        names = [g.name for g in verify_mod.gates()]
        self.assertTrue(all(names))
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(
            names,
            [
                "gba-playtest-host-suite",
                "upstream-port-tests",
                "workflow-contract-tests",
                "workflow-pilot-baseline",
                "localization-host-suite",
                "workflow-pilot-discovery-coverage",
                "workflow-pilot-reporter-tests",
                "artifact-guard-tests",
                "artifact-guard",
                "codeql-alerts-test",
                "default-lane-check",
                "archival-dependencies-check",
                "quickstart-legacy-check",
                "generated-data-test",
                "generated-data-check",
                "modern-linker-check-debug",
                "modern-linker-check-release",
                "portrait-generated-mouth-runtime",
                "modern-itemexpansion-check-debug",
                "modern-itemexpansion-check-release",
                "modern-all-locales-all-features-profile",
                "cjk-font-gates",
                "multilang-codec-gates",
                "textprocess-publication-tests",
                "expansion-config-gates",
                "linker-budget-gates",
                "ownership-probe-process-suite",
                "game-localization-width-contract",
                "game-localization-catalog-check",
                "game-localization-crosswalk-check",
                "game-localization-raw-closure-check",
                "modern-review-arm-check-debug",
                "modern-review-arm-check-release",
                "legacy-build",
                "legacy-payload-identity",
            ],
        )
        # The merged CI runs the fast `host-tests` lane textually before the
        # ROM `build` job, so the host-only gates are first. The first six
        # remain pure Python/native checks. Full-game host checks use their
        # independent worker, separate from archival toolchain setup.
        for g in verify_mod.gates()[:6]:
            self.assertNotIn("make", g.command)
            self.assertNotIn("expansion-modern-linker-check", g.command)

    def test_target_gate_equivalence_rejects_portrait_gate_drift(self):
        gates = verify_mod.gates(jobs=2)
        index = next(
            i for i, gate in enumerate(gates)
            if gate.name == "portrait-generated-mouth-runtime"
        )
        missing = gates[:index] + gates[index + 1:]
        duplicated = gates[:index] + [gates[index]] + gates[index:]
        reordered = gates.copy()
        reordered[index - 1], reordered[index] = reordered[index], reordered[index - 1]

        verify_mod._require_target_gate_equivalence(REPO_ROOT)
        for label, changed in (
            ("missing", missing),
            ("duplicated", duplicated),
            ("reordered", reordered),
        ):
            with self.subTest(drift=label), mock.patch.object(
                verify_mod, "gates", return_value=changed
            ):
                with self.assertRaisesRegex(ValueError, "source Build workflow gate contract"):
                    verify_mod._require_target_gate_equivalence(REPO_ROOT)

    def test_upstream_porting_documents_parallel_ci_and_local_legacy_prerequisite(self):
        with open(UPSTREAM_PORTING_PATH, "r", encoding="utf-8") as f:
            text = " ".join(f.read().split())

        for clause in (
            "seven combined workers run in parallel",
            "event identity validator, event router, and mode-specific "
            "classifier check precede the seven",
            "`summary` is their fail-closed join",
            "install both the supported modern toolchain",
            "explicit archival `make legacy` prerequisites",
            "`verify` has no safe subset switch",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, text)

    def test_artifact_guard_command(self):
        g = next(gate for gate in verify_mod.gates() if gate.name == "artifact-guard")
        self.assertEqual(g.command, ["python3", "scripts/artifact_guard.py", "--revision", "HEAD"])

    def test_debug_and_release_configs_differ(self):
        by_name = {g.name: g for g in verify_mod.gates()}
        debug_gate = by_name["modern-linker-check-debug"]
        release_gate = by_name["modern-linker-check-release"]
        self.assertIn("MODERN_CONFIG=debug", debug_gate.command)
        self.assertIn("MODERN_CONFIG=release", release_gate.command)

    def test_dry_run_never_executes_gate_commands(self):
        with (
            mock.patch.object(
                verify_mod, "_git_top_level", return_value=os.path.realpath(REPO_ROOT)
            ),
            mock.patch.object(
                verify_mod.subprocess,
                "Popen",
                side_effect=AssertionError("dry run launched a subprocess"),
            ),
        ):
            results = verify_mod.run_gates(REPO_ROOT, dry_run=True)
            for arguments in ([], ["--repo", REPO_ROOT]):
                with self.subTest(arguments=arguments):
                    output = io.StringIO()
                    with contextlib.redirect_stdout(output):
                        self.assertEqual(cli.main([*arguments, "verify", "--dry-run"]), 0)
                    self.assertEqual(
                        output.getvalue().count("[SKIPPED(dry-run)]"),
                        len(verify_mod.gates()),
                    )
        self.assertEqual(len(results), len(verify_mod.gates()))
        self.assertTrue(all(r.ran is False for r in results))
        self.assertTrue(all(r.passed is False for r in results))  # not-ran != passed

    def test_dry_run_lists_full_ordered_gate_set_never_a_subset(self):
        """`--dry-run` (verify_mod.run_gates(dry_run=True)) must always list
        every gate the (non-dry-run) real run would perform, in the exact
        same order -- never a partial/filtered preview."""
        dry = [r.gate.name for r in verify_mod.run_gates(REPO_ROOT, dry_run=True)]
        real_names = [g.name for g in verify_mod.gates()]
        self.assertEqual(dry, real_names)
        self.assertEqual(len(dry), len(real_names))


class VerifyGateSelectionRemovedTests(unittest.TestCase):
    """Adversarial coverage for the closure-integrity fix: `verify` (both the
    internal `run_gates` API and the public CLI) must have NO gate
    subset/selection capability at all -- an unknown gate name, a real gate
    name used to select a subset, an empty selection, or a duplicated one
    must all be impossible to express, not merely rejected at runtime. A
    partial/unknown/zero-gate "success" must never be produced."""

    def test_run_gates_has_no_selected_or_gates_parameter(self):
        sig = inspect.signature(verify_mod.run_gates)
        self.assertNotIn("selected", sig.parameters)
        self.assertNotIn("gates", sig.parameters)
        self.assertEqual(
            set(sig.parameters),
            {"repository_root", "jobs", "dry_run"},
        )

    def test_run_gates_rejects_unexpected_selection_kwarg(self):
        with self.assertRaises(TypeError):
            verify_mod.run_gates(  # type: ignore[call-arg]
                REPO_ROOT,
                dry_run=True,
                selected=["artifact-guard"],
            )

    def test_cli_verify_has_no_gate_flag_at_all(self):
        parser = cli.build_parser()
        # argparse doesn't expose a clean "does this option exist" query,
        # so introspect the verify subparser's registered actions directly.
        verify_subparser = parser._subparsers._group_actions[0].choices["verify"]
        option_strings = set()
        for action in verify_subparser._actions:
            option_strings.update(action.option_strings)
        self.assertNotIn("--gate", option_strings)
        self.assertNotIn("--gates", option_strings)

    def test_cli_verify_gate_flag_is_a_parser_error_not_silently_ignored(self):
        for bad_argv in (
            ["verify", "--gate", "artifact-guard"],
            ["verify", "--gate", "unknown-gate-name"],
            ["verify", "--gate", "artifact-guard", "--gate", "artifact-guard"],
            ["verify", "--gate", ""],
        ):
            with self.subTest(argv=bad_argv):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    with self.assertRaises(SystemExit) as ctx:
                        cli.main(bad_argv)
                # argparse convention: exit code 2 for a CLI usage error.
                self.assertEqual(ctx.exception.code, 2)
                self.assertIn("unrecognized arguments", err.getvalue())

    def test_cli_verify_dry_run_lists_full_ordered_gate_set(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["verify", "--dry-run"])
        self.assertEqual(code, 0)
        printed = out.getvalue()
        for name in [g.name for g in verify_mod.gates()]:
            self.assertIn(name, printed)
        # Every line for a dry-run gate is explicitly marked SKIPPED(dry-run)
        # -- never silently omitted, never marked PASS/FAIL without running.
        self.assertEqual(printed.count("[SKIPPED(dry-run)]"), len(verify_mod.gates()))


class HostOnlyEnvGateMirrorTests(unittest.TestCase):
    def test_repository_discovery_ignores_ambient_git_redirection(self):
        hostile = {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "alias.rev-parse",
            "GIT_CONFIG_VALUE_0": "!printf redirected",
            "GIT_DIR": os.path.join(REPO_ROOT, "build", "redirected.git"),
            "GIT_OBJECT_DIRECTORY": os.path.join(
                REPO_ROOT,
                "build",
                "redirected-objects",
            ),
            "GIT_WORK_TREE": os.path.join(
                REPO_ROOT,
                "build",
                "redirected-tree",
            ),
        }
        with mock.patch.dict(os.environ, hostile, clear=False):
            self.assertEqual(
                verify_mod._git_top_level(REPO_ROOT),
                REPO_ROOT,
            )
    """Issue #10/#13 harness fix: the host lane runs the tools/gba-playtest
    suite in explicit host-only mode (GBA_PLAYTEST_HOST_ONLY=1), so its
    result is decided by mode, never by whether a git-ignored ROM happens to
    exist in the worktree while the later ROM gates rebuild it. That env
    assignment must be a literal part of the mirrored gate argv, must be
    applied to that one child process only, and must never reach the ROM
    build gates (which own the live/runtime coverage)."""

    HOST_ONLY_ENV = "GBA_PLAYTEST_HOST_ONLY"

    def test_host_suite_gate_carries_the_literal_env_assignment(self):
        gate = verify_mod.gates()[0]
        self.assertEqual(gate.name, "gba-playtest-host-suite")
        self.assertEqual(
            gate.command,
            [
                "GBA_PLAYTEST_HOST_ONLY=1",
                "python3",
                "-m",
                "unittest",
                "discover",
                "-s",
                "tools/gba-playtest/tests",
                "-v",
            ],
        )

    def test_env_prefix_splits_into_child_env_and_unchanged_argv(self):
        env_overrides, argv = verify_mod._split_env_prefix(verify_mod.gates()[0].command)
        self.assertEqual(env_overrides, {self.HOST_ONLY_ENV: "1"})
        self.assertEqual(argv[0], "python3")
        self.assertNotIn(self.HOST_ONLY_ENV, " ".join(argv))

    def test_no_other_gate_requests_host_only_mode(self):
        for gate in verify_mod.gates()[1:]:
            with self.subTest(gate=gate.name):
                overrides, _ = verify_mod._split_env_prefix(gate.command)
                self.assertNotEqual(overrides.get(self.HOST_ONLY_ENV), "1")
                if gate.name == "portrait-generated-mouth-runtime":
                    self.assertEqual(overrides.get(self.HOST_ONLY_ENV), "0")

    def test_portrait_case_catalog_uses_live_runtime_gate(self):
        catalog = pathlib.Path(REPO_ROOT) / "docs/test-cases/registry.json"
        data = json.loads(catalog.read_text(encoding="utf-8"))
        case = next(case for case in data["cases"]
                    if case["id"] == "TC-PORTRAIT-GENERATED-MOUTH-001")
        command = next(item["command"] for item in case["automation"]
                       if item["evidence"].endswith("test_portrait_generated_mouth_runtime.py"))
        gate = next(gate for gate in verify_mod.gates()
                    if gate.name == "portrait-generated-mouth-runtime")
        self.assertEqual(verify_mod._split_env_prefix(shlex.split(command)),
                         verify_mod._split_env_prefix(gate.command))

    def test_workflow_sets_host_only_in_the_host_job_only(self):
        with open(BUILD_WORKFLOW_PATH, "r", encoding="utf-8") as handle:
            workflow = handle.read()
        host_job_start = workflow.index("\n  host-tests:\n")
        build_job_start = workflow.index("\n  build:\n")
        self.assertLess(host_job_start, build_job_start)
        host_job = workflow[host_job_start:build_job_start]
        build_job = workflow[build_job_start:]
        self.assertIn(
            "run: GBA_PLAYTEST_HOST_ONLY=1 python3 -m unittest discover "
            "-s tools/gba-playtest/tests -v",
            host_job,
        )
        self.assertNotIn(
            self.HOST_ONLY_ENV + "=1",
            build_job,
            "the ROM build job must never inherit host-only mode, or its "
            "runtime scenarios would skip",
        )

    def test_run_gates_injects_host_only_into_that_child_only(self):
        """Concurrency/isolation: with --jobs 2 the host gate and the later
        `make -j2` ROM gates run against the same worktree, so the host-only
        switch must live in exactly one child environment and must not leak
        into any later gate or into this process."""
        seen = []

        def fake_run(argv, cwd=None, env=None, **kwargs):
            seen.append((tuple(argv), None if env is None else dict(env)))
            return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

        parent_env = {key: value for key, value in os.environ.items()}
        parent_env.pop(self.HOST_ONLY_ENV, None)
        with mock.patch.dict(os.environ, parent_env, clear=True):
            with (
                mock.patch.object(
                    verify_mod.subprocess,
                    "run",
                    side_effect=fake_run,
                ),
                mock.patch.object(
                    verify_mod,
                    "_resolve_repository_root",
                    return_value=REPO_ROOT,
                ),
            ):
                results = verify_mod.run_gates(REPO_ROOT, jobs=2)
            self.assertNotIn(
                self.HOST_ONLY_ENV,
                os.environ,
                "run_gates must not mutate the parent environment",
            )

        self.assertEqual(len(results), len(verify_mod.gates()))
        self.assertTrue(all(result.passed for result in results))
        self.assertEqual(len(seen), len(verify_mod.gates()))

        host_argv, host_env = seen[0]
        self.assertEqual(host_argv[0], "python3")
        self.assertIsNotNone(host_env)
        self.assertEqual(host_env[self.HOST_ONLY_ENV], "1")

        for gate, (argv, env) in zip(verify_mod.gates(jobs=2)[1:], seen[1:]):
            with self.subTest(gate=gate.name):
                value = ({} if env is None else env).get(self.HOST_ONLY_ENV)
                self.assertEqual(
                    value, "0" if gate.name == "portrait-generated-mouth-runtime" else None,
                    f"host-only mode leaked into {gate.name}",
                )

    def test_pilot_gates_receive_the_workflow_scrubbed_environment(self):
        with open(BUILD_WORKFLOW_PATH, encoding="utf-8") as stream:
            _, _, jobs = verify_mod._parse_workflow_structure_text(stream.read())
        workflow_envs = {
            name: dict(dict(fields)["env"])
            for _, _, steps in jobs
            for _, name, fields in steps
            if name in {_WORKFLOW_PILOT_TEST_STEP_NAME, _WORKFLOW_PILOT_BASELINE_STEP_NAME}
        }
        expected = {}
        for gate_name, step_name in (
            ("workflow-pilot-discovery-coverage", _WORKFLOW_PILOT_TEST_STEP_NAME),
            ("workflow-pilot-reporter-tests", _WORKFLOW_PILOT_TEST_STEP_NAME),
            ("workflow-pilot-baseline", _WORKFLOW_PILOT_BASELINE_STEP_NAME),
        ):
            expected[gate_name] = {
                name: value[1:-1] if value.startswith("'") and value.endswith("'") else value
                for name, value in workflow_envs[step_name].items()
            }
        targets = {}
        for gate in verify_mod.gates():
            if gate.name in expected:
                _, argv = verify_mod._split_env_prefix(gate.command)
                argv, _ = verify_mod._split_stdout_redirect(argv)
                targets[tuple(verify_mod._expand_workspace(argv, REPO_ROOT))] = gate.name
        actual_run = subprocess.run
        observed = {}
        keys = sorted({key for values in expected.values() for key in values})
        keys.append("VERIFIER_TEST_SENTINEL")
        probe = (
            "import json, os; "
            f"print(json.dumps({{key: os.environ.get(key) for key in {keys!r}}}))"
        )

        def run_with_environment_probe(argv, **kwargs):
            gate_name = targets.get(tuple(argv))
            if gate_name:
                child = actual_run(
                    [sys.executable, "-I", "-c", probe],
                    cwd=kwargs["cwd"],
                    env=kwargs["env"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                self.assertEqual(child.returncode, 0, child.stderr)
                observed[gate_name] = json.loads(child.stdout)
                return child
            return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

        hostile = {
            "PATH": "/not-the-runner-path",
            "GIT_DIR": "/not-the-repository",
            "GIT_CONFIG_COUNT": "2",
            "GIT_CONFIG_GLOBAL": "/not-the-global-config",
            "PYTHONPATH": "/not-the-python-path",
            "BASH_ENV": "/not-the-shell-startup",
            "VERIFIER_TEST_SENTINEL": "preserved",
        }
        with (
            mock.patch.dict(os.environ, hostile, clear=False),
            mock.patch.object(verify_mod.subprocess, "run", side_effect=run_with_environment_probe),
            mock.patch.object(verify_mod, "_resolve_repository_root", return_value=REPO_ROOT),
        ):
            results = verify_mod.run_gates(REPO_ROOT)
            self.assertEqual({name: os.environ[name] for name in hostile}, hostile)

        self.assertTrue(all(result.passed for result in results))
        self.assertEqual(
            observed,
            {
                name: {**values, "VERIFIER_TEST_SENTINEL": "preserved"}
                for name, values in expected.items()
            },
        )

    def test_scrubbed_gate_command_assignments_override_step_environment(self):
        probe = (
            "import json, os; "
            "print(json.dumps({key: os.environ.get(key) for key in "
            "('PATH', 'GIT_DIR', 'PYTHONPATH', 'VERIFIER_TEST_SENTINEL')}))"
        )
        gate = verify_mod.Gate(
            name="inline-environment-probe",
            command=[
                "PATH=/command/bin",
                "GIT_DIR=/command/repository",
                sys.executable,
                "-I",
                "-c",
                probe,
            ],
            applicable_note="test inline environment precedence",
            scrubbed_pilot_environment=True,
        )
        actual_run = subprocess.run

        def capture_child(argv, **kwargs):
            kwargs["stdout"] = subprocess.PIPE
            return actual_run(argv, **kwargs)

        hostile = {
            "PATH": "/ambient/bin",
            "GIT_DIR": "/ambient/repository",
            "PYTHONPATH": "/ambient/python",
            "VERIFIER_TEST_SENTINEL": "preserved",
        }
        with (
            mock.patch.dict(os.environ, hostile, clear=False),
            mock.patch.object(verify_mod, "gates", return_value=[gate]),
            mock.patch.object(verify_mod, "_require_target_gate_equivalence"),
            mock.patch.object(verify_mod, "_resolve_repository_root", return_value=REPO_ROOT),
            mock.patch.object(verify_mod.subprocess, "run", side_effect=capture_child),
        ):
            results = verify_mod.run_gates(REPO_ROOT)
            self.assertEqual({name: os.environ[name] for name in hostile}, hostile)

        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].passed)
        self.assertEqual(
            json.loads(results[0].stdout),
            {
                "PATH": "/command/bin",
                "GIT_DIR": "/command/repository",
                "PYTHONPATH": "",
                "VERIFIER_TEST_SENTINEL": "preserved",
            },
        )

    def test_portrait_runtime_overrides_inherited_host_only_mode(self):
        seen = []

        def fake_run(argv, cwd=None, env=None, **kwargs):
            seen.append((tuple(argv), None if env is None else dict(env)))
            return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

        with (
            mock.patch.dict(os.environ, {self.HOST_ONLY_ENV: "1"}),
            mock.patch.object(verify_mod.subprocess, "run", side_effect=fake_run),
            mock.patch.object(verify_mod, "_resolve_repository_root", return_value=REPO_ROOT),
        ):
            results = verify_mod.run_gates(REPO_ROOT, jobs=2)
            self.assertEqual(os.environ[self.HOST_ONLY_ENV], "1")
        index = [gate.name for gate in verify_mod.gates()].index(
            "portrait-generated-mouth-runtime"
        )
        self.assertTrue(results[index].passed)
        self.assertEqual(seen[index][1][self.HOST_ONLY_ENV], "0")

    def test_run_gates_preserves_argv_order_at_target_repository_root(self):
        seen = []

        def fake_run(argv, **kwargs):
            seen.append((list(argv), kwargs))
            return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

        with (
            mock.patch.dict(os.environ, {}, clear=True),
            mock.patch.object(verify_mod.subprocess, "run", side_effect=fake_run),
            mock.patch.object(
                verify_mod,
                "_resolve_repository_root",
                return_value=REPO_ROOT,
            ),
        ):
            results = verify_mod.run_gates(REPO_ROOT, jobs=2)

        expected_argv = []
        expected_stdout = []
        for gate in verify_mod.gates(jobs=2):
            _, argv = verify_mod._split_env_prefix(gate.command)
            argv, stdout = verify_mod._split_stdout_redirect(argv)
            expected_argv.append(verify_mod._expand_workspace(argv, REPO_ROOT))
            expected_stdout.append(stdout)

        self.assertEqual([argv for argv, _ in seen], expected_argv)
        self.assertEqual(
            [kwargs["cwd"] for _, kwargs in seen],
            [REPO_ROOT] * len(verify_mod.gates()),
        )
        baseline_argv = seen[
            [gate.name for gate in verify_mod.gates()].index(
                "workflow-pilot-baseline"
            )
        ][0]
        self.assertEqual(
            baseline_argv[baseline_argv.index("--repository-root") + 1],
            REPO_ROOT,
        )
        self.assertEqual([kwargs["stdout"] for _, kwargs in seen], expected_stdout)
        self.assertEqual(
            [result.gate.name for result in results],
            [gate.name for gate in verify_mod.gates(jobs=2)],
        )

    def test_target_repository_root_is_both_authority_and_execution_root(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(
                verify_mod._resolve_repository_root(REPO_ROOT),
                REPO_ROOT,
            )
        with mock.patch.dict(
            os.environ,
            {"GITHUB_WORKSPACE": REPO_ROOT},
            clear=True,
        ):
            self.assertEqual(
                verify_mod._resolve_repository_root(REPO_ROOT),
                REPO_ROOT,
            )
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "exact Git top level"):
                verify_mod._resolve_repository_root(
                    os.path.join(REPO_ROOT, "tests")
                )

    def test_ambient_workspace_does_not_override_explicit_target(self):
        with (
            mock.patch.dict(
                os.environ,
                {"GITHUB_WORKSPACE": "/different/repository"},
                clear=True,
            ),
            mock.patch.object(
                verify_mod,
                "_git_top_level",
                return_value=REPO_ROOT,
            ),
        ):
            self.assertEqual(
                verify_mod._resolve_repository_root(REPO_ROOT),
                REPO_ROOT,
            )

    def test_baseline_gate_expands_workspace_and_redirects_without_a_shell(self):
        seen = []

        def fake_run(argv, **kwargs):
            seen.append((tuple(argv), kwargs))
            return subprocess.CompletedProcess(argv, 0, stdout=None, stderr="")

        with mock.patch.dict(os.environ, {}, clear=True):
            with (
                mock.patch.object(
                    verify_mod.subprocess,
                    "run",
                    side_effect=fake_run,
                ),
                mock.patch.object(
                    verify_mod,
                    "_resolve_repository_root",
                    return_value=REPO_ROOT,
                ),
            ):
                results = verify_mod.run_gates(REPO_ROOT, jobs=2)

        index = [gate.name for gate in verify_mod.gates()].index(
            "workflow-pilot-baseline"
        )
        argv, kwargs = seen[index]
        self.assertNotIn(">", argv)
        self.assertNotIn("/dev/null", argv)
        self.assertNotIn("$GITHUB_WORKSPACE", argv)
        self.assertEqual(argv[argv.index("--repository-root") + 1], REPO_ROOT)
        self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
        self.assertEqual(results[index].stdout, "")


class VerifyCliCwdTests(unittest.TestCase):
    def clone_target(self, parent, name="target"):
        target = os.path.join(parent, name)
        subprocess.run(
            [
                verify_mod._trusted_git_executable(),
                "--no-replace-objects",
                "-C",
                parent,
                "clone",
                "-q",
                "--no-hardlinks",
                REPO_ROOT,
                target,
            ],
            env=verify_mod._git_environment(),
            check=True,
            capture_output=True,
        )
        target_workflow = os.path.join(
            target,
            ".github",
            "workflows",
            "build.yml",
        )
        with open(BUILD_WORKFLOW_PATH, "rb") as source:
            workflow_bytes = source.read()
        with open(target_workflow, "wb") as destination:
            destination.write(workflow_bytes)
        helper = os.path.join("scripts", "ci", "install_archival_compilers.sh")
        os.makedirs(os.path.dirname(os.path.join(target, helper)), exist_ok=True)
        shutil.copy2(os.path.join(REPO_ROOT, helper), os.path.join(target, helper))
        return target

    def test_archival_helper_is_part_of_the_target_gate_contract(self):
        with tempfile.TemporaryDirectory() as parent:
            target = self.clone_target(parent)
            helper = os.path.join(target, "scripts", "ci", "install_archival_compilers.sh")
            verify_mod._require_target_gate_equivalence(target)
            with open(helper, encoding="utf-8") as source:
                original = source.read()
            with open(helper, "w", encoding="utf-8") as destination:
                destination.write("# harmless formatting change\n" + original)
            verify_mod._require_target_gate_equivalence(target)
            with open(helper, "w", encoding="utf-8") as destination:
                destination.write("exit 0\n")
            with self.assertRaisesRegex(ValueError, "differs"):
                verify_mod._require_target_gate_equivalence(target)

    def test_missing_symlinked_or_oversized_archival_helper_refuses(self):
        with tempfile.TemporaryDirectory() as parent:
            target = self.clone_target(parent)
            helper = os.path.join(target, "scripts", "ci", "install_archival_compilers.sh")
            os.unlink(helper)
            with self.assertRaisesRegex(ValueError, "regular checkout file"):
                verify_mod._require_target_gate_equivalence(target)
            os.symlink(os.path.join(REPO_ROOT, "scripts", "ci", "install_archival_compilers.sh"), helper)
            with self.assertRaisesRegex(ValueError, "regular checkout file"):
                verify_mod._require_target_gate_equivalence(target)
            os.unlink(helper)
            with open(helper, "w", encoding="utf-8") as destination:
                destination.write("#" * 16385)
            with self.assertRaisesRegex(ValueError, "exceeds 16 KiB"):
                verify_mod._require_target_gate_equivalence(target)

    def test_archival_helper_refuses_every_symlinked_parent_component(self):
        for relative in ("scripts", os.path.join("scripts", "ci")):
            with self.subTest(relative=relative), tempfile.TemporaryDirectory() as parent:
                target = self.clone_target(parent)
                directory = os.path.join(target, relative)
                alternate = os.path.join(target, "redirected-helper-directory")
                os.rename(directory, alternate)
                os.symlink(alternate, directory)
                with self.assertRaisesRegex(ValueError, "regular checkout file"):
                    verify_mod._require_target_gate_equivalence(target)

    def test_helper_parser_preserves_actual_bash_line_boundaries(self):
        with tempfile.TemporaryDirectory() as parent:
            target = self.clone_target(parent)
            helper = os.path.join(target, "scripts", "ci", "install_archival_compilers.sh")
            with open(helper, "rb") as source:
                original = source.read()
            for separator in ("\r\n", "\r", "\v", "\f", "\x1c", "\x1d", "\x1e",
                              "\x85", "\u2028", "\u2029"):
                with self.subTest(separator=repr(separator)):
                    changed = original.decode("utf-8").replace("\n", separator)
                    with open(helper, "wb") as destination:
                        destination.write(changed.encode("utf-8"))
                    with self.assertRaises(ValueError):
                        verify_mod._require_target_gate_equivalence(target)
            with open(helper, "wb") as destination:
                destination.write(original.replace(b"\n", b"\r\n"))
            actual = subprocess.run(
                ["bash", helper], cwd=target,
                env={"PATH": os.environ["PATH"]},
                text=True, capture_output=True,
            )
            self.assertNotEqual(actual.returncode, 0)
            self.assertIn("invalid option", actual.stderr)
            for whitespace in ("\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"):
                with self.subTest(whitespace=repr(whitespace)):
                    with open(helper, "wb") as destination:
                        destination.write(whitespace.encode("utf-8") + b"\n" + original)
                    with self.assertRaises(ValueError):
                        verify_mod._require_target_gate_equivalence(target)
            with open(helper, "wb") as destination:
                destination.write("# neutral Unicode comment \u2028 data\n".encode("utf-8") + original)
            verify_mod._require_target_gate_equivalence(target)

    def test_raw_helper_quoting_is_part_of_target_equivalence(self):
        with tempfile.TemporaryDirectory() as parent:
            target = self.clone_target(parent)
            helper = os.path.join(target, "scripts", "ci", "install_archival_compilers.sh")
            with open(helper, encoding="utf-8") as source:
                original = source.read()
            for quoted in (
                '"$RUNNER_TEMP/mgfembp-agbcc-ci"',
                '"$AGBCC_COMMIT"',
                '"$MGFEMBP_AGBCC_COMMIT"',
                '"$GITHUB_WORKSPACE"',
                '"$GITHUB_WORKSPACE/mgfembp"',
                '"$(git -C .deps/agbcc-ci rev-parse HEAD)"',
            ):
                for replacement in (quoted[1:-1], "'" + quoted[1:-1] + "'"):
                    with self.subTest(quoted=quoted, replacement=replacement):
                        changed = original.replace(quoted, replacement)
                        self.assertNotEqual(changed, original)
                        with open(helper, "w", encoding="utf-8") as destination:
                            destination.write(changed)
                        with self.assertRaisesRegex(ValueError, "differs"):
                            verify_mod._require_target_gate_equivalence(target)
            with open(helper, "w", encoding="utf-8") as destination:
                destination.write("# neutral comment\n" + original)
            verify_mod._require_target_gate_equivalence(target)

    def test_raw_helper_argument_adjacency_is_part_of_target_equivalence(self):
        with tempfile.TemporaryDirectory() as parent:
            target = self.clone_target(parent)
            helper = os.path.join(target, "scripts", "ci", "install_archival_compilers.sh")
            with open(helper, encoding="utf-8") as source:
                original = source.read()
            boundaries = (
                '"$(git -C .deps/agbcc-ci rev-parse HEAD)" =',
                '"$RUNNER_TEMP/mgfembp-agbcc-ci" remote',
                '"$RUNNER_TEMP/mgfembp-agbcc-ci" fetch',
                '"$RUNNER_TEMP/mgfembp-agbcc-ci" checkout',
            )
            for boundary in boundaries:
                with self.subTest(boundary=boundary):
                    changed = original.replace(boundary, boundary.replace('" ', '"', 1))
                    self.assertNotEqual(changed, original)
                    with open(helper, "w", encoding="utf-8") as destination:
                        destination.write(changed)
                    with self.assertRaisesRegex(ValueError, "differs"):
                        verify_mod._require_target_gate_equivalence(target)
            with open(helper, "w", encoding="utf-8") as destination:
                destination.write(original.replace("test ", "test  "))
            verify_mod._require_target_gate_equivalence(target)

    def job_bounds(self, workflow, job_name):
        start = workflow.index(f"\n  {job_name}:\n") + 1
        body_start = workflow.index("\n", start) + 1
        next_job = re.search(
            r"^  [A-Za-z_][A-Za-z0-9_-]*:",
            workflow[body_start:],
            re.M,
        )
        end = (
            len(workflow)
            if next_job is None
            else body_start + next_job.start()
        )
        return start, end

    def job_body(self, workflow, job_name):
        start, end = self.job_bounds(workflow, job_name)
        return workflow[start:end]

    def append_job_steps(self, workflow, job_name, steps):
        _, end = self.job_bounds(workflow, job_name)
        return workflow[:end] + steps + "\n" + workflow[end:]

    def replace_in_job(self, workflow, job_name, old, new):
        start, end = self.job_bounds(workflow, job_name)
        body = workflow[start:end]
        self.assertIn(old, body)
        return workflow[:start] + body.replace(old, new, 1) + workflow[end:]

    def assert_only_job_changed(self, original, changed, job_name):
        self.assertNotEqual(
            self.job_body(original, job_name),
            self.job_body(changed, job_name),
        )
        for other in verify_mod._EXPECTED_JOBS:
            if other != job_name:
                self.assertEqual(
                    self.job_body(original, other),
                    self.job_body(changed, other),
                )

    def test_normal_cli_executes_all_gates_at_selected_target_root(self):
        artifact_root = os.path.join(REPO_ROOT, "build", "test-artifacts")
        os.makedirs(artifact_root, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="verify-target-checkout-",
            dir=artifact_root,
        ) as temporary:
            target_root = self.clone_target(temporary)
            for arguments, expected_root in (
                (["verify"], REPO_ROOT),
                (["--repo", target_root, "verify"], target_root),
            ):
                with self.subTest(arguments=arguments):
                    seen = []
                    real_run = subprocess.run

                    def fake_run(argv, **kwargs):
                        if argv[0] == verify_mod._trusted_git_executable():
                            return real_run(argv, **kwargs)
                        seen.append((list(argv), kwargs))
                        return subprocess.CompletedProcess(
                            argv,
                            0,
                            stdout="",
                            stderr="",
                        )

                    with (
                        contextlib.chdir(REPO_ROOT),
                        mock.patch.dict(os.environ, {}, clear=True),
                        mock.patch.object(
                            verify_mod.subprocess,
                            "run",
                            side_effect=fake_run,
                        ),
                        contextlib.redirect_stdout(io.StringIO()),
                    ):
                        self.assertEqual(cli.main(arguments), 0)

                    self.assertEqual(len(seen), len(verify_mod.gates()))
                    self.assertEqual(
                        [kwargs["cwd"] for _, kwargs in seen],
                        [expected_root] * len(verify_mod.gates()),
                    )
                    baseline = seen[
                        [gate.name for gate in verify_mod.gates()].index(
                            "workflow-pilot-baseline"
                        )
                    ][0]
                    self.assertEqual(
                        baseline[baseline.index("--repository-root") + 1],
                        expected_root,
                    )

    def test_cross_checkout_requires_exact_target_gate_equivalence(self):
        artifact_root = os.path.join(REPO_ROOT, "build", "test-artifacts")
        os.makedirs(artifact_root, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="verify-target-equivalence-",
            dir=artifact_root,
        ) as temporary:
            target_root = self.clone_target(temporary)
            workflow_path = os.path.join(
                target_root,
                ".github",
                "workflows",
                "build.yml",
            )
            with open(workflow_path, "r", encoding="utf-8") as handle:
                original = handle.read()
            self.assertEqual(
                len(verify_mod.run_gates(target_root, dry_run=True)),
                len(verify_mod.gates()),
            )

            upstream_step = (
                "    - name: Run upstream-port tooling test suite\n"
                "      if: ${{ needs.event-classifier.result == 'failure' || "
                "needs.event-classifier.outputs.classification == 'full' }}\n"
                "      run: python3 -m unittest discover "
                "-s tests/upstream_port -v\n"
            )
            workflow_step = (
                "    - name: Run workflow contract test suite\n"
                "      if: ${{ needs.event-classifier.result == 'failure' || "
                "needs.event-classifier.outputs.classification == 'full' }}\n"
                '      run: python3 -m unittest discover -s tests/workflows '
                '-p "test_*.py" -v\n'
            )
            self.assertEqual(original.count(upstream_step), 1)
            self.assertEqual(original.count(workflow_step), 1)
            mutations = {
                "newer-added": original.replace(
                    upstream_step,
                    "    - name: Run target-only newer gate\n"
                    "      run: python3 -c pass\n\n"
                    + upstream_step,
                    1,
                ),
                "older-removed": original.replace(upstream_step, "", 1),
                "mutated-argv": original.replace(
                    "tests/upstream_port -v",
                    "tests/upstream_port-new -v",
                    1,
                ),
                "reordered": original.replace(
                    upstream_step,
                    "__UPSTREAM_STEP__",
                    1,
                ).replace(
                    workflow_step,
                    upstream_step,
                    1,
                ).replace(
                    "__UPSTREAM_STEP__",
                    workflow_step,
                    1,
                ),
                "altered-action": original.replace(
                    verify_mod._CHECKOUT_USES,
                    "actions/checkout@" + "0" * 40,
                    1,
                ),
                "altered-with": original.replace(
                    "        fetch-depth: 0",
                    "        fetch-depth: 1",
                    1,
                ),
                "altered-env": original.replace(
                    "        BASH_ENV: ''",
                    "        BASH_ENV: build/mask",
                    1,
                ),
                "altered-setup": original.replace(
                    "      run: ./build_tools.sh",
                    "      run: exit 1",
                    1,
                ),
                "extra-job": original
                + "\n  target-only:\n"
                + "    runs-on: ubuntu-24.04\n"
                + "    steps:\n"
                + "    - run: exit 1\n",
            }
            self.assertEqual(mutations["reordered"].count(upstream_step), 1)
            self.assertEqual(mutations["reordered"].count(workflow_step), 1)
            self.assertLess(
                mutations["reordered"].index(workflow_step),
                mutations["reordered"].index(upstream_step),
            )
            for name, changed in mutations.items():
                with self.subTest(name=name):
                    with open(workflow_path, "w", encoding="utf-8") as handle:
                        handle.write(changed)
                    with self.assertRaisesRegex(
                        ValueError,
                        "target Build workflow gate contract differs|"
                        "authority checkout differs|"
                        "classifier mapping differs|"
                        "unreviewed unnamed step|reviewed scrubbed environment|"
                        "workflow job order|step roles and order",
                    ):
                        verify_mod.run_gates(target_root, dry_run=True)

            os.unlink(workflow_path)
            with self.assertRaisesRegex(
                ValueError,
                "target Build workflow",
            ):
                verify_mod.run_gates(target_root, dry_run=True)

    def test_event_setup_router_and_mode_are_closed_but_not_local_gates(self):
        with open(BUILD_WORKFLOW_PATH, "r", encoding="utf-8") as handle:
            original = handle.read()
        structure = verify_mod._parse_workflow_structure_text(original)
        self.assertEqual(
            structure[1],
            (
                "event-identity",
                "event-router",
                "event-classifier",
                "host-tests",
                "workflow-pilot-tests",
                "build",
                "extended-host-tests",
                "ownership-probe-tests",
                "game-localization-tests",
                "legacy",
                "summary",
            ),
        )
        self.assertEqual(
            len(verify_mod.gates()),
            sum(
                name != _DOCS_GOVERNANCE_STEP_NAME
                for _, name, _ in verify_mod._workflow_gate_contract(structure)
            ),
        )
        gate_jobs = {
            job_name
            for job_name, _, _ in verify_mod._workflow_gate_contract(
                structure
            )
        }
        self.assertTrue(
            {"event-identity", "event-router", "event-classifier"}.isdisjoint(
                gate_jobs
            )
        )

        mutations = (
            original.replace(
                '[[ "$1" =~ ^[0-9a-f]{40}$ && "$2" = "\\"$1\\"" ]]',
                '[[ -n "$1" ]]',
                1,
            ),
            original.replace(
                '"$EVENT_REF" = "refs/pull/$PR_NUMBER/merge"',
                '-n "$EVENT_REF"',
                1,
            ),
            original.replace(
                '[[ "$1" =~ ^[1-9][0-9]*$ && "$2" = "$1" ]]',
                '[[ -n "$1" ]]',
                1,
            ),
            original.replace(
                "      expected_head: ${{ steps.classify.outputs.expected_head }}",
                "      expected_head: attacker",
                1,
            ),
            original.replace(
                "      CLASSIFIER_REF: ${{ "
                "needs.event-identity.outputs.classifier_ref }}",
                "      CLASSIFIER_REF: ${{ github.sha }}",
                1,
            ),
            original.replace(
                "      identity_valid: ${{ steps.classify.outputs.identity_valid }}",
                "      identity_valid: true",
                1,
            ),
            original.replace(
                "        fetch-depth: 1",
                "        fetch-depth: 0",
                1,
            ),
            original.replace(
                "    - name: Verify classifier authority revision",
                "    - name: Skip classifier authority verification",
                1,
            ),
            original.replace(
                "      id: classify",
                "      id: attacker",
                1,
            ),
            original.replace(
                "/usr/bin/python3 -I scripts/workflow_pilot/isolated_launcher.py "
                "classify-event",
                "python3 scripts/workflow_pilot/event_classifier.py",
                1,
            ),
            original.replace(
                '            echo "run_expensive=true"',
                '            echo "run_expensive=false"',
                1,
            ),
            original.replace(
                '/usr/bin/git check-ref-format "refs/heads/$PR_BASE_REF"',
                'test -n "$PR_BASE_REF"',
                1,
            ),
        )
        for changed in mutations:
            with self.subTest(mutation=changed[:180]):
                self.assertNotEqual(changed, original)
                try:
                    changed_structure = verify_mod._parse_workflow_structure_text(
                        changed
                    )
                except ValueError:
                    continue
                self.assertNotEqual(changed_structure, structure)

    def test_metadata_event_setup_is_closed_and_not_a_local_gate(self):
        with open(BUILD_WORKFLOW_PATH, "r", encoding="utf-8") as handle:
            original = handle.read()
        structure = verify_mod._parse_workflow_structure_text(original)
        jobs = {name: (dict(context), steps) for name, context, steps in structure[2]}
        router, router_steps = jobs["event-router"]
        marker_steps = jobs["event-classifier"][1]
        marker_name = metadata_event.STEP_PREFIX + "${{ needs.event-router.outputs.metadata_event_digest }}"
        marker_step = next(step for step in marker_steps if step[1] == marker_name)
        self.assertEqual(
            dict(router["outputs"])["metadata_event_digest"],
            "${{ steps.metadata-event.outputs.digest }}",
        )
        self.assertEqual(router_steps[-1][:2], ("setup", "Bind immutable metadata event"))
        self.assertEqual(marker_step[0], "setup")
        self.assertEqual(
            dict(marker_step[2])["env"],
            (("METADATA_EVENT_DIGEST", "${{ needs.event-router.outputs.metadata_event_digest }}"),),
        )
        gate_jobs = {job for job, _, _ in verify_mod._workflow_gate_contract(structure)}
        self.assertTrue({"event-router", "event-classifier"}.isdisjoint(gate_jobs))
        self.assertEqual(
            len(verify_mod.run_gates(REPO_ROOT, dry_run=True)),
            len(verify_mod.gates()),
        )

        blocks = topology_tests._job_blocks(original)
        producer = topology_tests._step_blocks(blocks["event-router"])[-1]
        marker = next(
            step for step in topology_tests._step_blocks(blocks["event-classifier"])
            if topology_tests._step_name(step) == marker_name
        )
        mutations = {
            "wrong-output": original.replace(
                "steps.metadata-event.outputs.digest", "steps.classify.outputs.expected_head"
            ),
            "missing-producer": original.replace(producer, "", 1),
            "duplicate-producer": original.replace(producer, producer + producer, 1),
            "missing-marker": original.replace(marker, "", 1),
            "duplicate-marker": original.replace(marker, marker + marker, 1),
        }
        for label, old, new in (
            ("producer-id", "id: metadata-event", "id: replacement"),
            ("producer-condition", "${{ steps.classify.outputs.classification == 'metadata-only' }}",
             "always()"),
            ("mutable-event", '"$GITHUB_EVENT_PATH"', '"cached-event.json"'),
            ("wrong-repository", '"$GITHUB_REPOSITORY"', '"$OTHER_REPOSITORY"'),
            ("wrong-run", '"$GITHUB_RUN_ID"', '"$GITHUB_RUN_NUMBER"'),
            ("wrong-number", '"$GITHUB_RUN_NUMBER"', '"$GITHUB_RUN_ID"'),
            ("fixed-attempt", '"$GITHUB_RUN_ATTEMPT"', '"1"'),
            ("unisolated-producer", "/usr/bin/python3 -I", "/usr/bin/python3"),
            ("unsafe-path", "PATH: /usr/bin:/bin", "PATH: candidate/bin:/usr/bin:/bin"),
            ("startup-hook", "BASH_ENV: ''", "BASH_ENV: candidate/hook"),
            ("forged-error-proof",
             'echo "Metadata event attribution unavailable; reconciliation must hold." >&2',
             'echo digest=forged >> "$GITHUB_OUTPUT"'),
            ("forged-bootstrap-proof",
             'echo "Trusted base lacks metadata event attribution; reconciliation must hold."',
             'echo digest=forged >> "$GITHUB_OUTPUT"'),
            ("extra-producer-command", "\n        fi\n",
             '\n        fi\n        echo digest=forged >> "$GITHUB_OUTPUT"\n'),
        ):
            changed = producer.replace(old, new, 1)
            self.assertNotEqual(changed, producer, label)
            mutations[label] = original.replace(producer, changed, 1)
        for label, old, new in (
            ("wrong-marker-protocol", "workflow-pilot-metadata-event:v1:", "other-event:v1:"),
            ("wrong-marker-source", "needs.event-router.outputs.metadata_event_digest",
             "github.event.pull_request.title"),
            ("empty-marker-executes",
             " && needs.event-router.outputs.metadata_event_digest != ''", ""),
            ("marker-env-source",
             "METADATA_EVENT_DIGEST: ${{ needs.event-router.outputs.metadata_event_digest }}",
             "METADATA_EVENT_DIGEST: ${{ github.sha }}"),
            ("weak-digest-shape", "^[0-9a-f]{64}$", ".+"),
            ("extra-marker-command", '[[ "$METADATA_EVENT_DIGEST" =~ ^[0-9a-f]{64}$ ]]',
             '[[ "$METADATA_EVENT_DIGEST" =~ ^[0-9a-f]{64}$ ]]\n        echo unreviewed'),
        ):
            changed = marker.replace(old, new, 1)
            self.assertNotEqual(changed, marker, label)
            mutations[label] = original.replace(marker, changed, 1)
        for job in ("event-router", "event-classifier"):
            extra = "\n    - name: Unreviewed setup\n      run: true\n"
            mutations[f"extra-{job}-step"] = original.replace(
                blocks[job], blocks[job] + extra, 1
            )
        for label, changed in mutations.items():
            with self.subTest(mutation=label):
                self.assertNotEqual(changed, original)
                with self.assertRaises(ValueError):
                    verify_mod._parse_workflow_structure_text(changed)

        equivalent = producer.replace("/usr/bin/python3 -I", "/usr/bin/python3  -I")
        equivalent = equivalent.replace(
            "        BASH_ENV: ''\n        ENV: ''",
            "        ENV: ''\n        BASH_ENV: ''",
        )
        self.assertEqual(
            verify_mod._parse_workflow_structure_text(
                original.replace(producer, equivalent, 1)
            ),
            structure,
        )




    def test_every_combined_worker_requires_the_fail_closed_classifier_edge(self):
        with open(BUILD_WORKFLOW_PATH, "r", encoding="utf-8") as handle:
            original = handle.read()
        for job_name in verify_mod._COMBINED_JOBS:
            expected_if = (
                verify_mod._HOST_BUILD_CONDITION
                if job_name in verify_mod._METADATA_ADAPTER_JOBS
                else verify_mod._WORKER_CONDITION
            )
            for old, new in (
                (
                    "    needs: [event-identity, event-classifier]",
                    "    needs: [event-classifier]",
                ),
                (
                    f"    if: {expected_if}",
                    "    if: ${{ needs.event-classifier.outputs."
                    "run_expensive == 'true' }}",
                ),
            ):
                with self.subTest(job=job_name, field=old):
                    changed = self.replace_in_job(
                        original,
                        job_name,
                        old,
                        new,
                    )
                    self.assert_only_job_changed(
                        original,
                        changed,
                        job_name,
                    )
                    with self.assertRaises(ValueError):
                        verify_mod._parse_workflow_structure_text(changed)

    def test_unnamed_and_duplicate_setup_steps_reject_in_every_worker(self):
        artifact_root = os.path.join(REPO_ROOT, "build", "test-artifacts")
        os.makedirs(artifact_root, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="verify-invisible-step-",
            dir=artifact_root,
        ) as temporary:
            target_root = self.clone_target(temporary)
            workflow_path = os.path.join(
                target_root,
                ".github",
                "workflows",
                "build.yml",
            )
            with open(workflow_path, "r", encoding="utf-8") as handle:
                original = handle.read()
            for job_name in verify_mod._COMBINED_JOBS:
                with self.subTest(job=job_name, mutation="unnamed"):
                    changed = self.append_job_steps(
                        original,
                        job_name,
                        "    - run: exit 1\n",
                    )
                    self.assert_only_job_changed(original, changed, job_name)
                    with open(workflow_path, "w", encoding="utf-8") as handle:
                        handle.write(changed)
                    with self.assertRaisesRegex(
                        ValueError,
                        "unreviewed unnamed step",
                    ):
                        verify_mod.run_gates(target_root, dry_run=True)
                with self.subTest(job=job_name, mutation="duplicate-setup"):
                    changed = self.append_job_steps(
                        original,
                        job_name,
                        "    - name: Build tools\n"
                        "      run: exit 1\n\n"
                        "    - name: Build tools\n"
                        "      run: exit 1\n",
                    )
                    self.assert_only_job_changed(original, changed, job_name)
                    with open(workflow_path, "w", encoding="utf-8") as handle:
                        handle.write(changed)
                    with self.assertRaisesRegex(
                        ValueError,
                        "duplicate step names|must contain exactly",
                    ):
                        verify_mod.run_gates(target_root, dry_run=True)

    def test_metadata_adapter_parsed_contract_rejects_extra_shell_and_python_behavior(self):
        artifact_root = os.path.join(REPO_ROOT, "build", "test-artifacts")
        os.makedirs(artifact_root, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="verify-metadata-adapter-",
            dir=artifact_root,
        ) as temporary:
            target_root = self.clone_target(temporary)
            workflow_path = os.path.join(
                target_root,
                ".github",
                "workflows",
                "build.yml",
            )
            with open(workflow_path, "r", encoding="utf-8") as handle:
                original = handle.read()
            host_adapter = next(
                step for step in topology_tests._step_blocks(
                    topology_tests._job_blocks(original)["host-tests"]
                )
                if topology_tests._step_name(step) ==
                "Attest metadata-only branch-protection continuity"
            )
            equivalent_crlf = self.replace_in_job(
                original,
                "host-tests",
                "        /usr/bin/python3 -I - <<'PY'\n",
                "        /usr/bin/python3 -I - <<'PY'\r\n",
            )
            self.assertEqual(
                verify_mod._parse_workflow_structure_text(equivalent_crlf),
                verify_mod._parse_workflow_structure_text(original),
            )
            expected = verify_mod.run_gates(target_root, dry_run=True)
            with open(workflow_path, "w", encoding="utf-8", newline="") as handle:
                handle.write(equivalent_crlf)
            self.assertEqual(verify_mod.run_gates(target_root, dry_run=True), expected)
            mutations = {
                "extra-python-command": self.replace_in_job(
                    original,
                    "host-tests",
                    '        PY\n',
                    '        PY\n        /usr/bin/python3 -c "pass"\n',
                ),
                "extra-touch-command": self.replace_in_job(
                    original,
                    "host-tests",
                    '        fi\n        /usr/bin/python3 -I - <<\'PY\'\n',
                    '        fi\n        /usr/bin/touch "$GITHUB_EVENT_PATH"\n'
                    "        /usr/bin/python3 -I - <<'PY'\n",
                ),
                "extra-python-import": self.replace_in_job(
                    original,
                    "host-tests",
                    "        import sys\n",
                    "        import sys\n        import socket\n",
                ),
                "extra-python-dead-branch": self.replace_in_job(
                    original,
                    "host-tests",
                    "        payload = load_event_payload()\n",
                    "        payload = load_event_payload()\n"
                    "        if False:\n"
                    "            json.dumps({})\n",
                ),
                "raw-trailing-space-drift": self.replace_in_job(
                    original,
                    "host-tests",
                    "        fi\n",
                    "        fi   \n",
                ),
                "raw-comment-drift": self.replace_in_job(
                    original,
                    "host-tests",
                    "        import sys\n",
                    "        import sys\n        # lexical drift\n",
                ),
                "unquoted-heredoc-introducer": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    "        /usr/bin/python3 -I - <<PY\n",
                ),
                "double-quoted-heredoc-introducer": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    '        /usr/bin/python3 -I - <<"PY"\n',
                ),
                "escaped-heredoc-introducer": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    "        /usr/bin/python3 -I - <<\\PY\n",
                ),
                "dash-heredoc-introducer": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    "        /usr/bin/python3 -I - <<-'PY'\n",
                ),
                "backslash-space": self.replace_in_job(
                    original,
                    "host-tests",
                    '        if [ "$CLASSIFIER_RESULT" != "success" ] || \\\n',
                    '        if [ "$CLASSIFIER_RESULT" != "success" ] || \\ \n',
                ),
                "backslash-tab": self.replace_in_job(
                    original,
                    "host-tests",
                    '           [ "$FALLBACK_IDENTITY_RESULT" != "success" ] || \\\n',
                    '           [ "$FALLBACK_IDENTITY_RESULT" != "success" ] || \\\t\n',
                ),
                "backslash-trailing-spaces": self.replace_in_job(
                    original,
                    "host-tests",
                    '           [ "$GITHUB_EVENT_NAME" != "pull_request" ] || \\\n',
                    '           [ "$GITHUB_EVENT_NAME" != "pull_request" ] || \\  \n',
                ),
                "uniform-python-heredoc-indent": self.replace_in_job(
                    original,
                    "host-tests",
                    host_adapter,
                    topology_tests._indent_metadata_adapter_heredoc_in_step(host_adapter),
                ),
                "nbsp": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    "        /usr/bin/python3 -I - <<'PY'\u00a0\n",
                ),
                "em-space": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    "        /usr/bin/python3 -I - <<'PY'\u2003\n",
                ),
                "en-space": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    "        /usr/bin/python3 -I - <<'PY'\u2002\n",
                ),
                "thin-space": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    "        /usr/bin/python3 -I - <<'PY'\u2009\n",
                ),
                "ideographic-space": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    "        /usr/bin/python3 -I - <<'PY'\u3000\n",
                ),
                "zero-width-space": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    "        /usr/bin/python3 -I - <<'PY'\u200b\n",
                ),
                "bom": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    "\ufeff        /usr/bin/python3 -I - <<'PY'\n",
                ),
                "line-separator": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    "        /usr/bin/python3 -I - <<'PY'\u2028\n",
                ),
                "paragraph-separator": self.replace_in_job(
                    original,
                    "host-tests",
                    "        /usr/bin/python3 -I - <<'PY'\n",
                    "        /usr/bin/python3 -I - <<'PY'\u2029\n",
                ),
                "ascii-tab": self.replace_in_job(
                    original,
                    "host-tests",
                    "        import sys\n",
                    "\t        import sys\n",
                ),
                "ascii-escape": self.replace_in_job(
                    original,
                    "host-tests",
                    "        import sys\n",
                    "        import sys\x1b\n",
                ),
                "ascii-nul": self.replace_in_job(
                    original,
                    "host-tests",
                    "        import sys\n",
                    "        import sys\x00\n",
                ),
            }
            for name, changed in mutations.items():
                with self.subTest(mutation=name):
                    self.assert_only_job_changed(original, changed, "host-tests")
                    with open(workflow_path, "w", encoding="utf-8") as handle:
                        handle.write(changed)
                    with self.assertRaisesRegex(
                        ValueError,
                        "metadata adapter script differs|workflow has content after the jobs mapping",
                    ):
                        verify_mod.run_gates(target_root, dry_run=True)

    def test_target_execution_context_is_closed_before_dry_run(self):
        artifact_root = os.path.join(REPO_ROOT, "build", "test-artifacts")
        os.makedirs(artifact_root, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="verify-execution-context-",
            dir=artifact_root,
        ) as temporary:
            target_root = self.clone_target(temporary)
            workflow_path = os.path.join(
                target_root,
                ".github",
                "workflows",
                "build.yml",
            )
            with open(workflow_path, "r", encoding="utf-8") as handle:
                original = handle.read()
            self.assertEqual(
                len(verify_mod.run_gates(target_root, dry_run=True)),
                len(verify_mod.gates()),
            )

            for job_name in verify_mod._COMBINED_JOBS:
                timeout = "60" if job_name == "legacy" else "90"
                job = topology_tests._job_blocks(original)[job_name]
                reordered = original.replace(
                    job, topology_tests._reorder_job_field(job, "steps"), 1
                )
                self.assertNotEqual(reordered, original)
                with open(workflow_path, "w", encoding="utf-8") as handle:
                    handle.write(reordered)
                with self.subTest(job=job_name, mutation="reordered-steps-block"):
                    self.assertEqual(
                        len(verify_mod.run_gates(target_root, dry_run=True)),
                        len(verify_mod.gates()),
                    )
                job_mutations = {
                    "self-hosted": self.replace_in_job(
                        original,
                        job_name,
                        "    runs-on: ubuntu-24.04",
                        "    runs-on: self-hosted",
                    ),
                    "container": self.replace_in_job(
                        original,
                        job_name,
                        f"    timeout-minutes: {timeout}",
                        f"    timeout-minutes: {timeout}\n"
                        "    container: ubuntu:latest",
                    ),
                    "timeout": self.replace_in_job(
                        original,
                        job_name,
                        f"    timeout-minutes: {timeout}",
                        "    timeout-minutes: 1",
                    ),
                    "job-env": self.replace_in_job(
                        original,
                        job_name,
                        "    env:\n",
                        "    env:\n      BASH_ENV: build/mask\n",
                    ),
                    "defaults-shell": self.replace_in_job(
                        original,
                        job_name,
                        "    steps:\n",
                        "    defaults:\n"
                        "      run:\n"
                        "        shell: bash\n"
                        "    steps:\n",
                    ),
                    "services": self.replace_in_job(
                        original,
                        job_name,
                        "    steps:\n",
                        "    services:\n"
                        "      db:\n"
                        "        image: postgres\n"
                        "    steps:\n",
                    ),
                    "strategy": self.replace_in_job(
                        original,
                        job_name,
                        "    steps:\n",
                        "    strategy: {matrix: {runner: [self-hosted]}}\n"
                        "    steps:\n",
                    ),
                    "complex-key": self.replace_in_job(
                        original,
                        job_name,
                        "    runs-on: ubuntu-24.04",
                        '    "runs-on": ubuntu-24.04',
                    ),
                    "duplicate-key": self.replace_in_job(
                        original,
                        job_name,
                        f"    timeout-minutes: {timeout}",
                        f"    timeout-minutes: {timeout}\n"
                        f"    timeout-minutes: {timeout}",
                    ),
                }
                for mutation, changed in job_mutations.items():
                    with self.subTest(job=job_name, mutation=mutation):
                        with open(
                            workflow_path,
                            "w",
                            encoding="utf-8",
                        ) as handle:
                            handle.write(changed)
                        with self.assertRaises(ValueError):
                            verify_mod.run_gates(target_root, dry_run=True)

    def test_worker_order_regressions_accept_reordered_workflow(self):
        with open(BUILD_WORKFLOW_PATH, encoding="utf-8") as handle:
            original = handle.read()
        baseline = verify_mod._parse_workflow_structure_text(original)
        cases = (
            (
                topology_tests, "WORKFLOW",
                topology_tests.ConsolidatedBuildTopologyTests,
                "test_worker_blocks_can_precede_other_job_fields",
            ),
            (
                sys.modules[__name__], "BUILD_WORKFLOW_PATH", VerifyCliCwdTests,
                "test_worker_mapping_order_preserves_target_gate_equivalence",
            ),
        )
        with tempfile.TemporaryDirectory(prefix="worker-order-regression-") as directory:
            path = os.path.join(directory, "build.yml")
            for job_name in verify_mod._COMBINED_JOBS:
                job = topology_tests._job_blocks(original)[job_name]
                matches = list(
                    re.finditer(r"^    ([A-Za-z_][A-Za-z0-9_-]*):", job, re.MULTILINE)
                )
                blocks = [
                    (
                        match.group(1),
                        job[
                            match.start():matches[index + 1].start()
                            if index + 1 < len(matches) else len(job)
                        ],
                    )
                    for index, match in enumerate(matches)
                ]
                for field in ("steps", "env"):
                    self.assertEqual(sum(name == field for name, _ in blocks), 1)
                    selected = next(
                        index for index, (name, _) in enumerate(blocks) if name == field
                    )
                    if selected == 0:
                        rearranged = blocks[1:] + blocks[:1]
                    else:
                        rearranged = (
                            blocks[selected : selected + 1]
                            + blocks[:selected]
                            + blocks[selected + 1 :]
                        )
                    reordered = job[:matches[0].start()] + "".join(
                        block for _, block in rearranged
                    )
                    changed = original.replace(job, reordered, 1)
                    self.assertNotEqual(changed, original)
                    self.assertEqual(topology_tests._errors(changed, False), [])
                    self.assertEqual(
                        verify_mod._parse_workflow_structure_text(changed), baseline
                    )
                    with open(path, "w", encoding="utf-8") as handle:
                        handle.write(changed)
                    for module, attribute, test_class, name in cases:
                        with self.subTest(job=job_name, field=field, case=name):
                            result = unittest.TestResult()
                            value = pathlib.Path(path) if attribute == "WORKFLOW" else path
                            with mock.patch.object(module, attribute, value):
                                test_class(name).run(result)
                            self.assertTrue(result.wasSuccessful(), result.failures + result.errors)

    def test_worker_mapping_order_preserves_target_gate_equivalence(self):
        with open(BUILD_WORKFLOW_PATH, encoding="utf-8") as handle:
            original = handle.read()
        baseline = verify_mod._parse_workflow_structure_text(original)
        for job_name in verify_mod._COMBINED_JOBS:
            job = topology_tests._job_blocks(original)[job_name]
            reordered = topology_tests._reorder_job_field(job, "steps")
            with self.subTest(job=job_name):
                changed = original.replace(job, reordered, 1)
                self.assertNotEqual(changed, original)
                self.assertEqual(
                    verify_mod._parse_workflow_structure_text(changed), baseline
                )
                for replacement in (
                    "    runs-on: self-hosted\n",
                    "    runs-on: ubuntu-24.04\n    permissions: write-all\n",
                    "    runs-on: ubuntu-24.04\n    - run: echo stray\n",
                ):
                    with self.subTest(replacement=replacement):
                        mutated_job = reordered.replace(
                            "    runs-on: ubuntu-24.04\n", replacement, 1
                        )
                        self.assertNotEqual(mutated_job, reordered)
                        mutation = changed.replace(reordered, mutated_job, 1)
                        self.assertNotEqual(mutation, changed)
                        with self.assertRaises(ValueError):
                            verify_mod._parse_workflow_structure_text(mutation)

    def test_target_literal_blocks_reject_shallow_tabs(self):
        artifact_root = os.path.join(REPO_ROOT, "build", "test-artifacts")
        os.makedirs(artifact_root, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="verify-literal-indent-", dir=artifact_root,
        ) as temporary:
            target_root = self.clone_target(temporary)
            workflow_path = os.path.join(target_root, ".github", "workflows", "build.yml")
            with open(workflow_path, encoding="utf-8") as handle:
                original = handle.read()
            command = (
                "        python3 -m unittest discover -s scripts/linker_report/tests "
                "-p 'test_*.py' -v\n"
            )
            self.assertEqual(original.count(command), 1)
            expected = verify_mod.run_gates(target_root, dry_run=True)
            for line, valid in (
                ("", True), ("    ", True), ("        ", True), ("        \t", True),
                ("\t", False), (" \t", False), ("    \t", False), ("       \t", False),
            ):
                with self.subTest(line=repr(line)):
                    changed = original.replace(command, line + "\n" + command, 1)
                    with open(workflow_path, "w", encoding="utf-8") as handle:
                        handle.write(changed)
                    if valid:
                        self.assertEqual(verify_mod.run_gates(target_root, dry_run=True), expected)
                    else:
                        with self.assertRaises(ValueError):
                            verify_mod.run_gates(target_root, dry_run=True)

            first = (
                "        python3 -m unittest discover -s scripts/modernize/tests "
                "-p 'test_expansion_config.py' -v\n"
            )
            self.assertEqual(original.count(first), 1)
            for spaces, valid in ((6, False), (7, True), (8, True)):
                with self.subTest(first_content_tab_indent=spaces):
                    changed = original.replace(first, " " * spaces + "\t\n" + first, 1)
                    with open(workflow_path, "w", encoding="utf-8") as handle:
                        handle.write(changed)
                    if valid:
                        self.assertEqual(verify_mod.run_gates(target_root, dry_run=True), expected)
                    else:
                        with self.assertRaises(ValueError):
                            verify_mod.run_gates(target_root, dry_run=True)

            seven_space = original.replace(first, first[1:], 1).replace(
                command, command[1:], 1,
            )
            for prefix in ("", "       \t\n"):
                with self.subTest(content_indent=7, initial_tab=bool(prefix)):
                    changed = seven_space.replace(first[1:], prefix + first[1:], 1)
                    with open(workflow_path, "w", encoding="utf-8") as handle:
                        handle.write(changed)
                    self.assertEqual(verify_mod.run_gates(target_root, dry_run=True), expected)

            for spaces, valid in ((0, True), (4, True), (7, True), (8, False)):
                with self.subTest(content_indent=7, leading_blank_indent=spaces):
                    changed = seven_space.replace(first[1:], " " * spaces + "\n" + first[1:], 1)
                    with open(workflow_path, "w", encoding="utf-8") as handle:
                        handle.write(changed)
                    if valid:
                        self.assertEqual(verify_mod.run_gates(target_root, dry_run=True), expected)
                    else:
                        with self.assertRaises(ValueError):
                            verify_mod.run_gates(target_root, dry_run=True)

            for extra, valid in (("", True), ("        exit 73\n", False)):
                with self.subTest(crlf_blank=True, extra_command=bool(extra)):
                    changed = original.replace(command, command + "    \r\n" + extra, 1)
                    with open(workflow_path, "w", encoding="utf-8", newline="") as handle:
                        handle.write(changed)
                    if valid:
                        self.assertEqual(verify_mod.run_gates(target_root, dry_run=True), expected)
                    else:
                        with self.assertRaises(ValueError):
                            verify_mod.run_gates(target_root, dry_run=True)

            for separator in ("    \u00a0\n", "    \r\r\n"):
                with self.subTest(separator=repr(separator)):
                    changed = original.replace(
                        command, command + separator + "        exit 73\n", 1,
                    )
                    with open(workflow_path, "w", encoding="utf-8", newline="") as handle:
                        handle.write(changed)
                    with self.assertRaises(ValueError):
                        verify_mod.run_gates(target_root, dry_run=True)

            inline = (
                "      run: python3 -m unittest discover -s scripts/texttools/tests "
                "-p 'test_multilang_codec*.py' -v\n"
            )
            self.assertEqual(original.count(inline), 1)
            changed = original.replace(inline, inline + "       echo unexpected\n", 1)
            with open(workflow_path, "w", encoding="utf-8") as handle:
                handle.write(changed)
            with self.assertRaises(ValueError):
                verify_mod.run_gates(target_root, dry_run=True)

            deeper = original.replace(first, "  " + first, 1).replace(
                command, "  " + command, 1,
            )
            for spaces, valid in ((8, False), (9, False), (10, True)):
                with self.subTest(content_indent=10, tab_indent=spaces):
                    changed = deeper.replace(
                        "  " + command, " " * spaces + "\t\n  " + command, 1,
                    )
                    with open(workflow_path, "w", encoding="utf-8") as handle:
                        handle.write(changed)
                    if valid:
                        self.assertEqual(verify_mod.run_gates(target_root, dry_run=True), expected)
                    else:
                        with self.assertRaises(ValueError):
                            verify_mod.run_gates(target_root, dry_run=True)

            for spaces in (6, 7, 8, 9):
                with self.subTest(content_indent=10, comment_indent=spaces):
                    changed = deeper.replace(
                        "  " + command,
                        "  " + command + " " * spaces + "# trailing comment\n",
                        1,
                    )
                    with open(workflow_path, "w", encoding="utf-8") as handle:
                        handle.write(changed)
                    self.assertEqual(verify_mod.run_gates(target_root, dry_run=True), expected)

                    changed = deeper.replace(
                        "  " + command,
                        " " * spaces + "# trailing comment\n  " + command,
                        1,
                    )
                    with open(workflow_path, "w", encoding="utf-8") as handle:
                        handle.write(changed)
                    with self.assertRaises(ValueError):
                        verify_mod.run_gates(target_root, dry_run=True)

                    for content_spaces in (7, 10):
                        with self.subTest(resumed_indent=content_spaces):
                            changed = deeper.replace(
                                "  " + command,
                                "  " + command + " " * spaces + "# trailing comment\n"
                                + " " * content_spaces + "echo unexpected\n",
                                1,
                            )
                            with open(workflow_path, "w", encoding="utf-8") as handle:
                                handle.write(changed)
                            with self.assertRaises(ValueError):
                                verify_mod.run_gates(target_root, dry_run=True)

    def test_target_rejects_misindented_job_fields_at_each_boundary(self):
        artifact_root = os.path.join(REPO_ROOT, "build", "test-artifacts")
        os.makedirs(artifact_root, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="verify-job-boundaries-", dir=artifact_root,
        ) as temporary:
            target_root = self.clone_target(temporary)
            workflow_path = os.path.join(target_root, ".github", "workflows", "build.yml")
            with open(workflow_path, encoding="utf-8") as handle:
                original = handle.read()
            self.assertEqual(len(verify_mod.run_gates(target_root, dry_run=True)),
                             len(verify_mod.gates()))
            for job_name in verify_mod._EXPECTED_JOBS:
                start, end = self.job_bounds(original, job_name)
                job = original[start:end]
                header = f"  {job_name}:\n"
                self.assertTrue(job.startswith(header))
                self.assertEqual(job.count("    steps:\n"), 1)
                for position in ("after-header", "before-steps", "after-steps"):
                    for indent in (1, 2, 3, 4):
                        field = " " * indent + "permissions: write-all\n"
                        if position == "after-header":
                            changed_job = job.replace(header, header + field, 1)
                        elif position == "before-steps":
                            changed_job = job.replace("    steps:\n", field + "    steps:\n", 1)
                        else:
                            changed_job = job + field
                        with self.subTest(job=job_name, position=position, indent=indent):
                            with open(workflow_path, "w", encoding="utf-8") as handle:
                                handle.write(original[:start] + changed_job + original[end:])
                            with self.assertRaises(ValueError):
                                verify_mod.run_gates(target_root, dry_run=True)

    def test_publisher_and_summary_contexts_are_closed_before_dry_run(self):
        artifact_root = os.path.join(REPO_ROOT, "build", "test-artifacts")
        os.makedirs(artifact_root, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix="verify-terminal-jobs-",
            dir=artifact_root,
        ) as temporary:
            target_root = self.clone_target(temporary)
            workflow_path = os.path.join(
                target_root,
                ".github",
                "workflows",
                "build.yml",
            )
            with open(workflow_path, "r", encoding="utf-8") as handle:
                original = handle.read()
            mutations = []
            for job_name in ("build", "summary"):
                for label, old, new in (
                        (
                            "runner",
                            "    runs-on: ubuntu-24.04",
                            "    runs-on: self-hosted",
                        ),
                        (
                            "permissions",
                            "    runs-on: ubuntu-24.04",
                            "    permissions: write-all\n"
                            "    runs-on: ubuntu-24.04",
                        ),
                        (
                            "container",
                            "    runs-on: ubuntu-24.04",
                            "    container: ubuntu:latest\n"
                            "    runs-on: ubuntu-24.04",
                        ),
                        (
                            "defaults",
                            "    runs-on: ubuntu-24.04",
                            "    defaults: {run: {shell: bash}}\n"
                            "    runs-on: ubuntu-24.04",
                        ),
                        (
                            "unknown",
                            "    runs-on: ubuntu-24.04",
                            "    mystery: true\n"
                            "    runs-on: ubuntu-24.04",
                        ),
                ):
                        mutations.append(
                            (
                                job_name,
                                label,
                                self.replace_in_job(
                                    original,
                                    job_name,
                                    old,
                                    new,
                                ),
                            )
                        )
            for job_name, label, old, new in (
                (
                        "summary",
                        "if",
                        "    if: always()",
                        "    if: false",
                ),
                (
                        "summary",
                        "needs",
                        "    needs: [event-identity, event-classifier, "
                        "host-tests, workflow-pilot-tests, build, "
                        "extended-host-tests, ownership-probe-tests, "
                        "game-localization-tests, legacy]",
                        "    needs: [build, host-tests, legacy]",
                ),
                (
                        "summary",
                        "env",
                        "      HOST_TESTS_RESULT: ${{ needs.host-tests.result }}",
                        "      HOST_TESTS_RESULT: success",
                ),
                (
                        "summary",
                        "command",
                        '            exit 1',
                        '            exit 0',
                ),
                (
                        "summary",
                        "action",
                        "    - name: Render fail-closed combined Build summary",
                        "    - uses: actions/checkout@" + "0" * 40,
                ),
            ):
                mutations.append(
                        (
                            job_name,
                            label,
                            self.replace_in_job(original, job_name, old, new),
                        )
                )
            for job_name, label, changed in mutations:
                with self.subTest(job=job_name, mutation=label):
                        self.assert_only_job_changed(original, changed, job_name)
                        with open(workflow_path, "w", encoding="utf-8") as handle:
                            handle.write(changed)
                        with self.assertRaises(ValueError):
                            verify_mod.run_gates(target_root, dry_run=True)

            workflow_mutations = {
                "env": original.replace(
                    "permissions:\n",
                    "env:\n  BASH_ENV: build/mask\n\npermissions:\n",
                    1,
                ),
                "defaults": original.replace(
                    "permissions:\n",
                    "defaults:\n  run:\n    shell: bash\n\npermissions:\n",
                    1,
                ),
                "permissions": original.replace(
                    "  contents: read",
                    "  contents: write",
                    1,
                ),
                "concurrency": original.replace(
                    "permissions:\n",
                    "concurrency: target-controlled\n\npermissions:\n",
                    1,
                ),
            }
            for mutation, changed in workflow_mutations.items():
                with self.subTest(workflow=mutation):
                    with open(
                        workflow_path,
                        "w",
                        encoding="utf-8",
                    ) as handle:
                        handle.write(changed)
                    with self.assertRaises(ValueError):
                        verify_mod.run_gates(target_root, dry_run=True)

    def test_source_root_gate_equivalence_remains_supported(self):
        self.assertEqual(
            len(verify_mod.run_gates(REPO_ROOT, dry_run=True)),
            len(verify_mod.gates()),
        )

    def test_dry_run_and_normal_cli_select_the_same_target_root(self):
        for common, expected_root in (
            ([], REPO_ROOT),
            (["--repo", REPO_ROOT], REPO_ROOT),
        ):
            with self.subTest(arguments=common):
                with (
                    contextlib.chdir(REPO_ROOT),
                    mock.patch.object(
                        verify_mod,
                        "run_gates",
                        return_value=[],
                    ) as run_gates,
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    self.assertEqual(cli.main([*common, "verify"]), 0)
                    self.assertEqual(
                        cli.main([*common, "verify", "--dry-run"]),
                        0,
                    )
                self.assertEqual(
                    run_gates.call_args_list,
                    [
                        mock.call(expected_root, jobs=2, dry_run=False),
                        mock.call(expected_root, jobs=2, dry_run=True),
                    ],
                )

    def test_documented_source_root_module_dry_run_is_real(self):
        for arguments in ([], ["--repo", REPO_ROOT]):
            with self.subTest(arguments=arguments):
                completed = subprocess.run(
                    [
                        "python3",
                        "-m",
                        "scripts.upstream_port",
                        *arguments,
                        "verify",
                        "--dry-run",
                    ],
                    cwd=REPO_ROOT,
                    check=False,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                skipped_names = [
                    line.removeprefix("[SKIPPED(dry-run)] ").partition(": ")[0]
                    for line in completed.stdout.splitlines()
                    if line.startswith("[SKIPPED(dry-run)] ")
                ]
                self.assertCountEqual(
                    skipped_names, [gate.name for gate in verify_mod.gates()]
                )

    def test_invalid_explicit_repo_is_a_normal_cli_error(self):
        cases = (
            os.path.join(REPO_ROOT, "build", "does-not-exist"),
            os.path.join(REPO_ROOT, "tests"),
            os.path.join(REPO_ROOT, "scripts", "upstream_port", "cli.py"),
        )
        for target in cases:
            with self.subTest(target=target):
                stderr = io.StringIO()
                with (
                    contextlib.chdir(REPO_ROOT),
                    mock.patch.dict(os.environ, {}, clear=True),
                    contextlib.redirect_stderr(stderr),
                ):
                    self.assertEqual(
                        cli.main(["--repo", target, "verify", "--dry-run"]),
                        1,
                    )
                self.assertTrue(stderr.getvalue().startswith("error: "))
                self.assertNotIn("Traceback", stderr.getvalue())

    def test_implicit_repo_is_the_exact_source_root(self):
        self.assertEqual(cli._repo_root(None), REPO_ROOT)
        stderr = io.StringIO()
        with (
            mock.patch.object(cli, "SOURCE_ROOT", os.path.join(REPO_ROOT, "tests")),
            mock.patch.dict(os.environ, {}, clear=True),
            contextlib.redirect_stderr(stderr),
        ):
            self.assertEqual(cli.main(["verify", "--dry-run"]), 1)
        self.assertIn("exact Git top level", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
