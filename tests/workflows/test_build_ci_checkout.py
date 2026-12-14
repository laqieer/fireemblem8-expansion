"""Build CI must execute the exact event-derived revision it reports."""

import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.upstream_port import verify

WORKFLOW = ROOT / ".github" / "workflows" / "build.yml"
ARTIFACT_ROOT = ROOT / "build" / "test-artifacts"
CHECKOUT_PIN = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
EXPECTED_SHA = (
    "${{ (needs.event-classifier.result == 'success' && "
    "needs.event-classifier.outputs.expected_head) || "
    "(needs.event-classifier.result == 'failure' && "
    "needs.event-identity.outputs.fallback_sha) || '' }}"
)
FULL_MODE_STEP_IF = (
    "${{ needs.event-classifier.result == 'failure' || "
    "needs.event-classifier.outputs.classification == 'full' }}"
)
CLASSIFIER_CHECKOUT_REF = "${{ needs.event-identity.outputs.classifier_ref }}"
VERIFY_STEP_NAME = "Verify checked-out revision"
EXPECTED_CHECKOUT_WITH = {
    "ref": EXPECTED_SHA,
    "fetch-depth": "0",
    "submodules": "recursive",
    "persist-credentials": "false",
}
MERGE_SHA_FALLBACK = (
    "github.event_name == 'pull_request' && "
    "github.event.pull_request.head.sha || github.sha"
)


class _IsolatedGitCheckoutFixture:
    """Two-commit real temporary Git checkout for verification-script behavior."""

    def __init__(self):
        ARTIFACT_ROOT.mkdir(parents=True, exist_ok=True)
        self.root = Path(
            tempfile.mkdtemp(prefix="build-ci-checkout-", dir=ARTIFACT_ROOT)
        )
        self.checkout_a = self.root / "checkout-a"
        self.checkout_b = self.root / "checkout-b"
        self.non_git = self.root / "non-git"
        self.github_env = self.root / "github_env"
        self.github_path = self.root / "github_path"
        self.git = verify._trusted_git_executable()
        self.base_env = {
            **verify._git_environment(),
            "BASH_ENV": "",
            "ENV": "",
            "GIT_CEILING_DIRECTORIES": str(self.root),
        }
        try:
            self.non_git.mkdir()
            seed = self.root / "seed"
            seed.mkdir()
            self._git(seed, "init", "-q", "-b", "master")
            self._git(seed, "config", "user.name", "Checkout Test")
            self._git(seed, "config", "user.email", "checkout@example.invalid")
            self._git(seed, "config", "commit.gpgsign", "false")
            (seed / "marker.txt").write_text("first\n", encoding="utf-8")
            self._git(seed, "add", "marker.txt")
            self._git(seed, "commit", "-q", "-m", "first")
            self.commit_a = self._git(seed, "rev-parse", "HEAD").strip()

            (seed / "marker.txt").write_text("second\n", encoding="utf-8")
            self._git(seed, "add", "marker.txt")
            self._git(seed, "commit", "-q", "-m", "second")
            self.commit_b = self._git(seed, "rev-parse", "HEAD").strip()
            assert self.commit_a != self.commit_b

            for dest, commit in (
                (self.checkout_a, self.commit_a),
                (self.checkout_b, self.commit_b),
            ):
                self._git(self.root, "clone", "-q", str(seed), str(dest))
                self._git(dest, "checkout", "-q", "--detach", commit)
        except Exception:
            self.cleanup()
            raise

    def _git(self, cwd, *args):
        completed = subprocess.run(
            [self.git, *args],
            cwd=cwd,
            env=self.base_env,
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        return completed.stdout

    def run_script(self, script, *, cwd, expected_sha):
        self.github_env.write_text("", encoding="utf-8")
        self.github_path.write_text("", encoding="utf-8")
        env = {
            **self.base_env,
            "EXPECTED_BUILD_SHA": expected_sha,
            "GITHUB_ENV": str(self.github_env),
            "GITHUB_PATH": str(self.github_path),
        }
        completed = subprocess.run(
            [
                "/bin/bash",
                "--noprofile",
                "--norc",
                "-e",
                "-o",
                "pipefail",
                "-c",
                script,
            ],
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        env_written = self.github_env.read_text(encoding="utf-8")
        path_written = self.github_path.read_text(encoding="utf-8")
        return completed, env_written, path_written

    def is_clean(self, cwd):
        return self._git(cwd, "status", "--porcelain").strip() == ""

    def cleanup(self):
        shutil.rmtree(self.root, ignore_errors=True)


def _extract_step_run_script(text, job_name, step_index):
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    job_body = dict(verify._workflow_job_entries(normalized))[job_name]
    lines = job_body.splitlines(keepends=True)
    steps_lines = [
        index
        for index, line in enumerate(lines)
        if line.rstrip("\r\n") == "    steps:"
    ]
    if len(steps_lines) != 1:
        raise ValueError(f"job {job_name!r} must have exactly one steps sequence")
    step_headers = [
        index
        for index, line in enumerate(lines)
        if re.match(r"^    -(?:[ \t]|\r?\n?\Z)", line)
    ]
    steps_end = next(
        (
            index
            for index in range(steps_lines[0] + 1, len(lines))
            if lines[index].strip()
            and not lines[index].lstrip().startswith("#")
            and len(lines[index]) - len(lines[index].lstrip(" ")) <= 4
            and not lines[index].startswith("    -")
        ),
        len(lines),
    )
    start = step_headers[step_index]
    end = (
        step_headers[step_index + 1]
        if step_index + 1 < len(step_headers)
        else steps_end
    )
    block_lines = "".join(lines[start:end]).split("\n")
    step_label = f"job {job_name!r} step {step_index}"
    first_index = next(
        (
            line_index
            for line_index, line in enumerate(block_lines)
            if line.strip() and not line.lstrip().startswith("#")
        ),
        None,
    )
    if first_index is None:
        raise ValueError(f"{step_label} is empty")
    first = re.fullmatch(
        r"    -[ \t]+([A-Za-z_][A-Za-z0-9_-]*):[ \t]*(.*)",
        block_lines[first_index],
    )
    if first is None:
        raise ValueError(f"{step_label} uses unsupported sequence-key syntax")
    direct = [(first.group(1), first.group(2), first_index)]
    for line_index in range(first_index + 1, len(block_lines)):
        line = block_lines[line_index]
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 6:
            match = re.fullmatch(
                r"      ([A-Za-z_][A-Za-z0-9_-]*):[ \t]*(.*)",
                line,
            )
            if match is None:
                raise ValueError(
                    f"{step_label} uses unsupported direct mapping-key syntax"
                )
            direct.append((match.group(1), match.group(2), line_index))
    for field_index, (field_name, raw_value, line_index) in enumerate(direct):
        if field_name != "run":
            continue
        field_end = (
            direct[field_index + 1][2]
            if field_index + 1 < len(direct)
            else len(block_lines)
        )
        value = raw_value.strip()
        if value == "|":
            return verify._literal_run_script(
                block_lines, line_index + 1, field_end, value, step_label
            )
        nested = [
            line
            for line in block_lines[line_index + 1 : field_end]
            if line.strip() and not line.lstrip().startswith("#")
        ]
        if nested or not value:
            raise ValueError(f"{step_label} uses unsupported run scalar syntax")
        return value + "\n"
    raise ValueError(f"{step_label} lacks a run field")


def _verify_script_behavior(script, fixture):
    errors = []
    checks = (
        ("match-a", fixture.checkout_a, fixture.commit_a, fixture.commit_a, True),
        ("mismatch-a", fixture.checkout_a, fixture.commit_a, fixture.commit_b, False),
        ("empty-expected", fixture.checkout_a, fixture.commit_a, "", False),
        (
            "word-split-mismatch",
            fixture.checkout_a,
            fixture.commit_a,
            f"{fixture.commit_b} -o 1 = 1",
            False,
        ),
        ("match-b", fixture.checkout_b, fixture.commit_b, fixture.commit_b, True),
        ("mismatch-b", fixture.checkout_b, fixture.commit_b, fixture.commit_a, False),
        ("non-git-empty", fixture.non_git, None, "", False),
    )
    for label, cwd, actual_sha, expected_sha, should_pass in checks:
        completed, env_written, path_written = fixture.run_script(
            script, cwd=cwd, expected_sha=expected_sha
        )
        if env_written or path_written:
            errors.append(
                f"verification script wrote to GITHUB_ENV/GITHUB_PATH in {label}"
            )
        if should_pass:
            expected_stdout = f"checkout.sha={actual_sha}\n"
            if completed.returncode != 0:
                errors.append(
                    f"verification script failed matching checkout in {label}: "
                    f"rc={completed.returncode} stderr={completed.stderr!r}"
                )
            elif completed.stdout != expected_stdout or completed.stderr:
                errors.append(
                    f"verification script emitted unexpected output in {label}: "
                    f"stdout={completed.stdout!r} stderr={completed.stderr!r}"
                )
        else:
            if completed.returncode == 0:
                errors.append(
                    f"verification script accepted invalid revision in {label}"
                )
            elif actual_sha is not None and completed.stdout not in (
                "",
                f"checkout.sha={actual_sha}\n",
            ):
                errors.append(
                    f"verification script reported false checkout sha in {label}: "
                    f"stdout={completed.stdout!r}"
                )
    for checkout in (fixture.checkout_a, fixture.checkout_b):
        if not fixture.is_clean(checkout):
            errors.append(
                f"verification script dirtied isolated checkout {checkout.name}"
            )
    return errors


def _contract_errors(text, fixture):
    try:
        _, _, parsed_jobs = verify._parse_workflow_structure_text(text)
    except ValueError as error:
        return [str(error)]

    jobs_by_name = {
        job_name: (dict(job_context), steps)
        for job_name, job_context, steps in parsed_jobs
    }
    errors = []
    verified_scripts = {}
    for name in verify._COMBINED_JOBS:
        if name not in jobs_by_name:
            errors.append(f"missing {name} job")
            continue
        job_context, steps = jobs_by_name[name]
        job_env = dict(job_context.get("env", ()))
        if job_env.get("EXPECTED_BUILD_SHA") != EXPECTED_SHA:
            errors.append(
                f"{name} does not derive EXPECTED_BUILD_SHA from classified exact identity"
            )
        checkout_indices = [
            index
            for index, (_, _, fields) in enumerate(steps)
            if str(dict(fields).get("uses", "")).startswith("actions/checkout")
        ]
        expected_checkout_index = (
            2 if name in verify._METADATA_ADAPTER_JOBS else 0
        )
        if checkout_indices != [expected_checkout_index]:
            errors.append(
                f"{name} checkout must appear once at step {expected_checkout_index}"
            )
            continue
        checkout_fields = dict(steps[expected_checkout_index][2])
        expected_checkout_keys = (
            {"uses", "if", "with"}
            if name in verify._METADATA_ADAPTER_JOBS
            else {"uses", "with"}
        )
        if (
            set(checkout_fields) != expected_checkout_keys
            or checkout_fields.get("uses") != CHECKOUT_PIN
            or dict(checkout_fields.get("with", ())) != EXPECTED_CHECKOUT_WITH
            or (
                name in verify._METADATA_ADAPTER_JOBS
                and checkout_fields.get("if") != FULL_MODE_STEP_IF
            )
        ):
            errors.append(
                f"{name} checkout must pin action, ref, fetch-depth, submodules, "
                "credentials, and full-mode condition"
            )
            continue

        verify_index = expected_checkout_index + 1
        if verify_index >= len(steps):
            errors.append(f"{name} must immediately verify the checkout")
            continue
        verify_role, verify_name, verify_raw_fields = steps[verify_index]
        verify_fields = dict(verify_raw_fields)
        expected_verify_keys = (
            {"name", "if", "run"}
            if name in verify._METADATA_ADAPTER_JOBS
            else {"name", "run"}
        )
        if (
            verify_role != "setup"
            or verify_name != VERIFY_STEP_NAME
            or set(verify_fields) != expected_verify_keys
            or (
                name in verify._METADATA_ADAPTER_JOBS
                and verify_fields.get("if") != FULL_MODE_STEP_IF
            )
        ):
            errors.append(
                f"{name} must immediately verify the checkout with its exact step condition"
            )
            continue

        try:
            script = _extract_step_run_script(text, name, verify_index)
        except ValueError as error:
            errors.append(str(error))
            continue
        if script not in verified_scripts:
            verified_scripts[script] = _verify_script_behavior(script, fixture)
        errors.extend(f"{name}: {msg}" for msg in verified_scripts[script])
    return errors


def _replace_in_job(text, job_name, old, new, count=1):
    jobs = dict(verify._workflow_job_entries(text))
    body = jobs[job_name]
    changed_body = body.replace(old, new, count)
    if changed_body == body:
        raise AssertionError(f"mutation did not alter job {job_name!r}: {old!r}")
    return text.replace(body, changed_body, 1)


class BuildCiCheckoutContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = _IsolatedGitCheckoutFixture()
        cls.workflow_text = WORKFLOW.read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.fixture.cleanup()

    def test_real_workflow_binds_all_combined_workers_to_the_event_head(self):
        self.assertEqual(
            verify._COMBINED_JOBS,
            (
                "host-tests",
                "workflow-pilot-tests",
                "build",
                "extended-host-tests",
                "ownership-probe-tests",
                "game-localization-tests",
                "legacy",
            ),
        )
        self.assertEqual(_contract_errors(self.workflow_text, self.fixture), [])

    def test_equivalent_printf_refactor_passes(self):
        original_printf = "        printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
        variants = (
            ("double-quoted-legacy", "legacy", '        printf "checkout.sha=%s\\n" "$ACTUAL_SHA"\n'),
            ("reformatted-legacy", "legacy", "        printf '%s=%s\\n' checkout.sha \"$ACTUAL_SHA\"\n"),
            ("braced-var-host", "host-tests", "        printf 'checkout.sha=%s\\n' \"${ACTUAL_SHA}\"\n"),
            (
                "comment-plus-double-quoted-build",
                "build",
                '        # Print exact checked-out commit\n'
                '        printf "checkout.sha=%s\\n" "$ACTUAL_SHA"\n',
            ),
        )
        for label, job_name, replacement in variants:
            with self.subTest(variant=label):
                changed = _replace_in_job(
                    self.workflow_text, job_name, original_printf, replacement
                )
                self.assertEqual(_contract_errors(changed, self.fixture), [])

        all_workers_double_quoted = self.workflow_text.replace(
            original_printf, '        printf "checkout.sha=%s\\n" "$ACTUAL_SHA"\n'
        )
        self.assertNotEqual(all_workers_double_quoted, self.workflow_text)
        self.assertEqual(
            _contract_errors(all_workers_double_quoted, self.fixture), []
        )

    def test_verification_script_shell_semantics_mutations_are_rejected(self):
        original_test = '        test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
        original_assign = '        ACTUAL_SHA="$(git rev-parse HEAD)"\n'
        original_printf = "        printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
        original_block = (
            "      run: |\n"
            + original_assign
            + original_printf
            + original_test
        )

        # Explicitly prove normalized shlex tokens alone miss single-quoted
        # shell variables while behavioral execution rejects them.
        single_quoted_test = _replace_in_job(
            self.workflow_text,
            "legacy",
            original_test,
            "        test '$ACTUAL_SHA' = '$EXPECTED_BUILD_SHA'\n",
        )
        self.assertEqual(
            verify._parse_workflow_structure_text(single_quoted_test),
            verify._parse_workflow_structure_text(self.workflow_text),
        )
        self.assertTrue(_contract_errors(single_quoted_test, self.fixture))

        mutations = (
            ("single-quoted-vars-host", "host-tests", original_test,
             "        test '$ACTUAL_SHA' = '$EXPECTED_BUILD_SHA'\n"),
            ("single-quoted-cmdsubst", "legacy", original_assign,
             "        ACTUAL_SHA='$(git rev-parse HEAD)'\n"),
            ("unquoted-vars", "legacy", original_test,
             "        test $ACTUAL_SHA = $EXPECTED_BUILD_SHA\n"),
            ("self-comparison-noop", "legacy", original_test,
             '        test "$ACTUAL_SHA" = "$ACTUAL_SHA"\n'),
            ("or-true-bypass", "legacy", original_test,
             '        test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA" || true\n'),
            ("inline-true-bypass", "legacy", original_block, "      run: true\n"),
            ("empty-expected-bypass", "legacy", original_test,
             '        test -z "$EXPECTED_BUILD_SHA" || '
             'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'),
            ("hardcoded-commit-a", "legacy", original_assign,
             f'        ACTUAL_SHA="{self.fixture.commit_a}"\n'),
            ("copy-expected-sha-bypass", "legacy", original_assign,
             '        ACTUAL_SHA="$EXPECTED_BUILD_SHA"\n'),
            ("inverted-comparison", "legacy", original_test,
             '        test "$ACTUAL_SHA" != "$EXPECTED_BUILD_SHA"\n'),
            ("single-quoted-printf-var", "legacy", original_printf,
             "        printf 'checkout.sha=%s\\n' '$ACTUAL_SHA'\n"),
            ("spoofed-printf-expected", "legacy", original_printf,
             "        printf 'checkout.sha=%s\\n' \"$EXPECTED_BUILD_SHA\"\n"),
            ("git-failure-ignored", "legacy", original_assign,
             '        ACTUAL_SHA="$(git rev-parse HEAD || true)"\n'),
            ("github-env-side-effect", "legacy", original_test,
             '        test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
             '        echo "BASH_ENV=build/mask" >> "$GITHUB_ENV"\n'),
            ("unsupported-block-chomping", "legacy", "      run: |\n", "      run: |-\n"),
        )
        for label, job_name, old, new in mutations:
            with self.subTest(mutation=label):
                changed = _replace_in_job(self.workflow_text, job_name, old, new)
                self.assertTrue(_contract_errors(changed, self.fixture))

    def test_checkout_pin_hidden_in_comment_and_wrong_action_or_parameters_are_rejected(self):
        pinned_uses = f"    - uses: {CHECKOUT_PIN} # v7.0.1\n"
        mutations = (
            ("pin-hidden-in-inline-comment", "legacy", pinned_uses,
             f"    - uses: actions/checkout@main # {CHECKOUT_PIN}\n"),
            ("pin-hidden-in-preceding-comment", "legacy", pinned_uses,
             f"    # - uses: {CHECKOUT_PIN}\n    - uses: actions/checkout@main\n"),
            ("wrong-action-name", "build", pinned_uses,
             f"    - uses: actions/other@{CHECKOUT_PIN.split('@', 1)[1]}\n"),
            ("wrong-checkout-sha", "extended-host-tests", pinned_uses,
             "    - uses: actions/checkout@" + "0" * 40 + "\n"),
            ("missing-fetch-depth", "host-tests", "        fetch-depth: 0\n", ""),
            ("shallow-fetch-depth", "ownership-probe-tests",
             "        fetch-depth: 0\n", "        fetch-depth: 1\n"),
            ("missing-submodules", "game-localization-tests", "        submodules: recursive\n", ""),
            ("disabled-submodules", "workflow-pilot-tests",
             "        submodules: recursive\n", "        submodules: false\n"),
            ("persist-credentials-true", "legacy",
             "        persist-credentials: false\n", "        persist-credentials: true\n"),
            ("checkout-ref-github-sha", "legacy",
             f"        ref: {EXPECTED_SHA}\n", "        ref: ${{ github.sha }}\n"),
        )
        for label, job_name, old, new in mutations:
            with self.subTest(mutation=label):
                changed = _replace_in_job(self.workflow_text, job_name, old, new)
                self.assertTrue(_contract_errors(changed, self.fixture))

        renamed_job = self.workflow_text.replace("\n  legacy:\n", "\n  legacy-alt:\n", 1)
        self.assertNotEqual(renamed_job, self.workflow_text)
        self.assertTrue(_contract_errors(renamed_job, self.fixture))

    def test_verification_step_absence_condition_skip_and_misordering_are_rejected(self):
        legacy_verify = (
            "    - name: Verify checked-out revision\n"
            "      run: |\n"
            '        ACTUAL_SHA="$(git rev-parse HEAD)"\n'
            "        printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
            '        test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
        )
        host_verify = (
            "    - name: Verify checked-out revision\n"
            f"      if: {FULL_MODE_STEP_IF}\n"
            "      run: |\n"
            '        ACTUAL_SHA="$(git rev-parse HEAD)"\n'
            "        printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
            '        test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
        )
        legacy_checkout = (
            f"    - uses: {CHECKOUT_PIN} # v7.0.1\n"
            "      with:\n"
            f"        ref: {EXPECTED_SHA}\n"
            "        fetch-depth: 0\n"
            "        submodules: recursive\n"
            "        persist-credentials: false\n"
        )
        verify_header = "    - name: Verify checked-out revision\n"
        mutations = (
            ("absent-legacy-verify", "legacy", legacy_verify, ""),
            ("absent-host-verify", "host-tests", host_verify, ""),
            ("if-false-before-run-legacy", "legacy", verify_header + "      run: |\n",
             verify_header + "      if: false\n      run: |\n"),
            ("if-false-after-run-legacy", "legacy", legacy_verify,
             legacy_verify + "      if: false\n"),
            ("if-false-host-verify", "host-tests",
             f"{verify_header}      if: {FULL_MODE_STEP_IF}\n",
             f"{verify_header}      if: ${{{{ false }}}}\n"),
            ("missing-full-mode-if-build-verify", "build",
             f"{verify_header}      if: {FULL_MODE_STEP_IF}\n", verify_header),
            ("missing-full-mode-if-host-checkout", "host-tests",
             f"    - uses: {CHECKOUT_PIN} # v7.0.1\n      if: {FULL_MODE_STEP_IF}\n",
             f"    - uses: {CHECKOUT_PIN} # v7.0.1\n"),
            ("unexpected-full-mode-if-legacy", "legacy", verify_header + "      run: |\n",
             f"{verify_header}      if: {FULL_MODE_STEP_IF}\n      run: |\n"),
            ("continue-on-error-verify", "legacy", verify_header + "      run: |\n",
             verify_header + "      continue-on-error: true\n      run: |\n"),
            ("intervening-step-before-verify", "legacy", legacy_verify,
             "    - name: Intervening step\n      run: true\n\n" + legacy_verify),
            ("verify-before-checkout", "legacy", legacy_checkout + "\n" + legacy_verify,
             legacy_verify + "\n" + legacy_checkout),
        )
        for label, job_name, old, new in mutations:
            with self.subTest(mutation=label):
                changed = _replace_in_job(self.workflow_text, job_name, old, new)
                self.assertTrue(_contract_errors(changed, self.fixture))

    def test_merge_ref_fallback_and_wrong_expected_sha_are_rejected(self):
        self.assertNotIn(MERGE_SHA_FALLBACK, self.workflow_text)
        self.assertNotIn(
            "needs.event-classifier.result == 'failure' && "
            "github.event.pull_request.head.sha",
            EXPECTED_SHA,
        )
        for job_name, replacement in (
            ("host-tests", "${{ github.sha }}"),
            ("legacy", "${{ github.event.pull_request.head.sha }}"),
            ("build", "${{ needs.event-identity.outputs.classifier_ref }}"),
        ):
            with self.subTest(job=job_name, replacement=replacement):
                changed = _replace_in_job(
                    self.workflow_text,
                    job_name,
                    f"      EXPECTED_BUILD_SHA: {EXPECTED_SHA}\n",
                    f"      EXPECTED_BUILD_SHA: {replacement}\n",
                )
                self.assertTrue(_contract_errors(changed, self.fixture))

    def test_fallback_checkouts_never_consume_raw_event_refs(self):
        _, _, jobs = verify._parse_workflow_structure_text(self.workflow_text)
        checkouts = {
            name: dict(dict(fields)["with"])["ref"]
            for name, _, steps in jobs
            for _, _, fields in steps
            if dict(fields).get("uses") == CHECKOUT_PIN
        }
        self.assertIn("needs.event-identity.outputs.fallback_sha", EXPECTED_SHA)
        self.assertEqual(
            checkouts,
            {
                "event-router": CLASSIFIER_CHECKOUT_REF,
                **{name: EXPECTED_SHA for name in verify._COMBINED_JOBS},
            },
        )
        for raw_ref in (
            "${{ github.sha }}",
            "${{ github.event.after }}",
            "${{ github.event.pull_request.head.sha }}",
        ):
            with self.subTest(raw_ref=raw_ref):
                changed = self.workflow_text.replace(
                    f"ref: {EXPECTED_SHA}", f"ref: {raw_ref}", 1
                )
                self.assertNotEqual(changed, self.workflow_text)
                with self.assertRaises(ValueError):
                    verify._parse_workflow_structure_text(changed)
                self.assertTrue(_contract_errors(changed, self.fixture))


if __name__ == "__main__":
    unittest.main()

