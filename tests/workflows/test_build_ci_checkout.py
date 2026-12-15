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


def _job_step_span(text, job_name, step_index):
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
    return normalized, job_body, lines, start, end


_YAML_DOUBLE_ESCAPES = {
    "0": "\0",
    "a": "\a",
    "b": "\b",
    "t": "\t",
    "\t": "\t",
    "n": "\n",
    "v": "\v",
    "f": "\f",
    "r": "\r",
    "e": "\x1b",
    " ": " ",
    '"': '"',
    "/": "/",
    "\\": "\\",
    "N": "\u0085",
    "_": "\u00a0",
    "L": "\u2028",
    "P": "\u2029",
}


def _strip_yaml_trailing_comment(rest, step_label):
    if not rest:
        return
    if rest[0] in (" ", "\t"):
        trimmed = rest.lstrip(" \t")
        if not trimmed or trimmed.startswith("#"):
            return
    raise ValueError(f"{step_label} has trailing content after quoted run scalar")


def _decode_inline_yaml_scalar(value, step_label):
    if not value:
        raise ValueError(f"{step_label} uses unsupported run scalar syntax")
    first = value[0]
    if first == "'":
        chars = []
        i = 1
        n = len(value)
        while i < n:
            if value[i] == "'":
                if i + 1 < n and value[i + 1] == "'":
                    chars.append("'")
                    i += 2
                    continue
                _strip_yaml_trailing_comment(value[i + 1 :], step_label)
                return "".join(chars)
            chars.append(value[i])
            i += 1
        raise ValueError(f"{step_label} has an unterminated single-quoted run scalar")
    if first == '"':
        chars = []
        i = 1
        n = len(value)
        while i < n:
            ch = value[i]
            if ch == '"':
                _strip_yaml_trailing_comment(value[i + 1 :], step_label)
                return "".join(chars)
            if ch == "\\":
                i += 1
                if i >= n:
                    raise ValueError(
                        f"{step_label} has a truncated escape in double-quoted run scalar"
                    )
                esc = value[i]
                if esc in _YAML_DOUBLE_ESCAPES:
                    chars.append(_YAML_DOUBLE_ESCAPES[esc])
                    i += 1
                elif esc in ("x", "u", "U"):
                    width = {"x": 2, "u": 4, "U": 8}[esc]
                    hex_part = value[i + 1 : i + 1 + width]
                    if len(hex_part) != width or any(
                        c not in "0123456789abcdefABCDEF" for c in hex_part
                    ):
                        raise ValueError(
                            f"{step_label} has an invalid \\{esc} escape in run scalar"
                        )
                    codepoint = int(hex_part, 16)
                    if codepoint > 0x10FFFF or 0xD800 <= codepoint <= 0xDFFF:
                        raise ValueError(
                            f"{step_label} has an out-of-range \\{esc} escape in run scalar"
                        )
                    chars.append(chr(codepoint))
                    i += 1 + width
                else:
                    raise ValueError(
                        f"{step_label} has an unsupported escape \\{esc} in run scalar"
                    )
                continue
            chars.append(ch)
            i += 1
        raise ValueError(f"{step_label} has an unterminated double-quoted run scalar")
    if first in ("|", ">", "&", "*", "!", "{", "[", "?", "%", "@", "`"):
        raise ValueError(f"{step_label} uses unsupported run scalar syntax")
    comment_match = re.search(r"[ \t]#", value)
    if comment_match is not None:
        value = value[: comment_match.start()].rstrip(" \t")
    if not value:
        raise ValueError(f"{step_label} uses unsupported run scalar syntax")
    return value


def _extract_step_run_script(text, job_name, step_index):
    _, _, lines, start, end = _job_step_span(text, job_name, step_index)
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
        decoded = _decode_inline_yaml_scalar(value, step_label)
        return decoded if decoded.endswith("\n") else decoded + "\n"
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


def _checkout_step_index(job_name):
    return 2 if job_name in verify._METADATA_ADAPTER_JOBS else 0


def _verify_step_index(job_name):
    return _checkout_step_index(job_name) + 1


def _replace_step(text, job_name, step_index, replacement):
    normalized, job_body, lines, start, end = _job_step_span(text, job_name, step_index)
    changed_body = "".join(lines[:start]) + replacement + "".join(lines[end:])
    return normalized.replace(job_body, changed_body, 1)


def _build_verify_step(
    job_name,
    run_block,
    *,
    include_if=None,
    if_expr=FULL_MODE_STEP_IF,
    extra_before_run="",
    extra_after_run="",
):
    if include_if is None:
        include_if = job_name in verify._METADATA_ADAPTER_JOBS
    parts = [f"    - name: {VERIFY_STEP_NAME}\n"]
    if include_if:
        parts.append(f"      if: {if_expr}\n")
    if extra_before_run:
        parts.append(extra_before_run)
    parts.append(run_block)
    if extra_after_run:
        parts.append(extra_after_run)
    parts.append("\n")
    return "".join(parts)


def _run_block(body, header="run: |"):
    return f"      {header}\n" + "".join(
        f"        {line}\n" if line else "\n" for line in body.splitlines()
    )


def _replace_verify_run(text, job_name, run_block, **step_kwargs):
    return _replace_step(
        text,
        job_name,
        _verify_step_index(job_name),
        _build_verify_step(job_name, run_block, **step_kwargs),
    )


def _build_checkout_step(
    job_name,
    *,
    uses=CHECKOUT_PIN,
    include_if=None,
    with_fields=None,
    prefix="",
    uses_suffix="",
):
    if include_if is None:
        include_if = job_name in verify._METADATA_ADAPTER_JOBS
    fields = dict(EXPECTED_CHECKOUT_WITH if with_fields is None else with_fields)
    parts = [prefix, f"    - uses: {uses}{uses_suffix}\n"]
    if include_if:
        parts.append(f"      if: {FULL_MODE_STEP_IF}\n")
    parts.append("      with:\n")
    for key, value in fields.items():
        parts.append(f"        {key}: {value}\n")
    parts.append("\n")
    return "".join(parts)


def _replace_checkout_step(text, job_name, **step_kwargs):
    return _replace_step(
        text,
        job_name,
        _checkout_step_index(job_name),
        _build_checkout_step(job_name, **step_kwargs),
    )


_BASELINE_VERIFY_BODY = (
    'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
    "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
    'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
)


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
        variants = (
            (
                "double-quoted-legacy",
                "legacy",
                'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                'printf "checkout.sha=%s\\n" "$ACTUAL_SHA"\n'
                'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n',
            ),
            (
                "reformatted-legacy",
                "legacy",
                'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                "printf '%s=%s\\n' checkout.sha \"$ACTUAL_SHA\"\n"
                'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n',
            ),
            (
                "braced-var-host",
                "host-tests",
                'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                "printf 'checkout.sha=%s\\n' \"${ACTUAL_SHA}\"\n"
                'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n',
            ),
            (
                "comment-plus-double-quoted-build",
                "build",
                'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                "# Print exact checked-out commit\n"
                'printf "checkout.sha=%s\\n" "$ACTUAL_SHA"\n'
                'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n',
            ),
        )
        for label, job_name, body in variants:
            with self.subTest(variant=label):
                changed = _replace_verify_run(
                    self.workflow_text, job_name, _run_block(body)
                )
                self.assertEqual(_contract_errors(changed, self.fixture), [])

        double_quoted_block = _run_block(
            'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
            'printf "checkout.sha=%s\\n" "$ACTUAL_SHA"\n'
            'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
        )
        all_workers_double_quoted = self.workflow_text
        for job_name in verify._COMBINED_JOBS:
            all_workers_double_quoted = _replace_verify_run(
                all_workers_double_quoted, job_name, double_quoted_block
            )
        self.assertEqual(
            _contract_errors(all_workers_double_quoted, self.fixture), []
        )

        inline_variants = (
            (
                "single-quoted-inline",
                "legacy",
                "      run: 'ACTUAL_SHA=\"$(git rev-parse HEAD)\"; "
                "printf ''checkout.sha=%s\\n'' \"$ACTUAL_SHA\"; "
                "test \"$ACTUAL_SHA\" = \"$EXPECTED_BUILD_SHA\"'  # inline\n",
            ),
            (
                "double-quoted-inline",
                "legacy",
                '      run: "ACTUAL_SHA=\\"$(git rev-parse HEAD)\\"; '
                "printf 'checkout.sha=%s\\\\n' \\\"$ACTUAL_SHA\\\"; "
                'test \\"$ACTUAL_SHA\\" = \\"$EXPECTED_BUILD_SHA\\""\n',
            ),
            (
                "plain-inline",
                "legacy",
                '      run: ACTUAL_SHA="$(git rev-parse HEAD)"; '
                "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"; "
                'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n',
            ),
        )
        for label, job_name, run_line in inline_variants:
            with self.subTest(variant=label):
                changed = _replace_verify_run(self.workflow_text, job_name, run_line)
                self.assertEqual(_contract_errors(changed, self.fixture), [])

        # Malformed or trailing-junk quoted inline scalars must fail closed.
        for label, bad_scalar in (
            ("unterminated-single", "'ACTUAL_SHA=1"),
            ("trailing-after-single", "'ACTUAL_SHA=1' extra"),
            ("unterminated-double", '"ACTUAL_SHA=1'),
            ("invalid-double-escape", '"ACTUAL_SHA=\\q"'),
            ("block-chomp-indicator", "|-"),
        ):
            with self.subTest(malformed_inline=label):
                with self.assertRaises(ValueError):
                    _decode_inline_yaml_scalar(bad_scalar, "job 'legacy' step 1")

    def test_verification_script_shell_semantics_mutations_are_rejected(self):
        # Explicitly prove normalized shlex tokens alone miss single-quoted
        # shell variables while behavioral execution rejects them.
        baseline_legacy = _replace_verify_run(
            self.workflow_text, "legacy", _run_block(_BASELINE_VERIFY_BODY)
        )
        single_quoted_body = (
            'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
            "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
            "test '$ACTUAL_SHA' = '$EXPECTED_BUILD_SHA'\n"
        )
        single_quoted_test = _replace_verify_run(
            self.workflow_text, "legacy", _run_block(single_quoted_body)
        )
        self.assertEqual(
            verify._parse_workflow_structure_text(single_quoted_test),
            verify._parse_workflow_structure_text(baseline_legacy),
        )
        self.assertTrue(_contract_errors(single_quoted_test, self.fixture))

        mutations = (
            ("single-quoted-vars-host", "host-tests", _run_block(single_quoted_body)),
            (
                "single-quoted-cmdsubst",
                "legacy",
                _run_block(
                    "ACTUAL_SHA='$(git rev-parse HEAD)'\n"
                    "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
                    'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
                ),
            ),
            (
                "unquoted-vars",
                "legacy",
                _run_block(
                    'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                    "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
                    "test $ACTUAL_SHA = $EXPECTED_BUILD_SHA\n"
                ),
            ),
            (
                "self-comparison-noop",
                "legacy",
                _run_block(
                    'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                    "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
                    'test "$ACTUAL_SHA" = "$ACTUAL_SHA"\n'
                ),
            ),
            (
                "or-true-bypass",
                "legacy",
                _run_block(
                    'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                    "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
                    'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA" || true\n'
                ),
            ),
            ("inline-true-bypass", "legacy", "      run: true\n"),
            (
                "empty-expected-bypass",
                "legacy",
                _run_block(
                    'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                    "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
                    'test -z "$EXPECTED_BUILD_SHA" || '
                    'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
                ),
            ),
            (
                "hardcoded-commit-a",
                "legacy",
                _run_block(
                    f'ACTUAL_SHA="{self.fixture.commit_a}"\n'
                    "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
                    'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
                ),
            ),
            (
                "copy-expected-sha-bypass",
                "legacy",
                _run_block(
                    'ACTUAL_SHA="$EXPECTED_BUILD_SHA"\n'
                    "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
                    'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
                ),
            ),
            (
                "inverted-comparison",
                "legacy",
                _run_block(
                    'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                    "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
                    'test "$ACTUAL_SHA" != "$EXPECTED_BUILD_SHA"\n'
                ),
            ),
            (
                "single-quoted-printf-var",
                "legacy",
                _run_block(
                    'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                    "printf 'checkout.sha=%s\\n' '$ACTUAL_SHA'\n"
                    'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
                ),
            ),
            (
                "spoofed-printf-expected",
                "legacy",
                _run_block(
                    'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                    "printf 'checkout.sha=%s\\n' \"$EXPECTED_BUILD_SHA\"\n"
                    'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
                ),
            ),
            (
                "git-failure-ignored",
                "legacy",
                _run_block(
                    'ACTUAL_SHA="$(git rev-parse HEAD || true)"\n'
                    "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
                    'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
                ),
            ),
            (
                "github-env-side-effect",
                "legacy",
                _run_block(
                    'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                    "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
                    'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA"\n'
                    'echo "BASH_ENV=build/mask" >> "$GITHUB_ENV"\n'
                ),
            ),
            (
                "pipeline-cat-bypass",
                "legacy",
                _run_block(
                    'ACTUAL_SHA="$(git rev-parse HEAD)"\n'
                    "printf 'checkout.sha=%s\\n' \"$ACTUAL_SHA\"\n"
                    'test "$ACTUAL_SHA" = "$EXPECTED_BUILD_SHA" | cat\n'
                ),
            ),
            (
                "unsupported-block-chomping",
                "legacy",
                _run_block(_BASELINE_VERIFY_BODY, header="run: |-"),
            ),
        )
        for label, job_name, run_block in mutations:
            with self.subTest(mutation=label):
                changed = _replace_verify_run(self.workflow_text, job_name, run_block)
                self.assertTrue(_contract_errors(changed, self.fixture))

    def test_checkout_pin_hidden_in_comment_and_wrong_action_or_parameters_are_rejected(self):
        # Removing a nonfunctional trailing annotation comment must stay green.
        comment_removed = self.workflow_text
        for job_name in verify._COMBINED_JOBS:
            comment_removed = _replace_checkout_step(comment_removed, job_name)
        self.assertEqual(_contract_errors(comment_removed, self.fixture), [])

        mutations = (
            (
                "pin-hidden-in-inline-comment",
                _replace_checkout_step(
                    self.workflow_text,
                    "legacy",
                    uses="actions/checkout@main",
                    uses_suffix=f" # {CHECKOUT_PIN}",
                ),
            ),
            (
                "pin-hidden-in-preceding-comment",
                _replace_checkout_step(
                    self.workflow_text,
                    "legacy",
                    uses="actions/checkout@main",
                    prefix=f"    # - uses: {CHECKOUT_PIN}\n",
                ),
            ),
            (
                "wrong-action-name",
                _replace_checkout_step(
                    self.workflow_text,
                    "build",
                    uses=f"actions/other@{CHECKOUT_PIN.split('@', 1)[1]}",
                ),
            ),
            (
                "wrong-checkout-sha",
                _replace_checkout_step(
                    self.workflow_text,
                    "extended-host-tests",
                    uses="actions/checkout@" + "0" * 40,
                ),
            ),
            (
                "missing-fetch-depth",
                _replace_checkout_step(
                    self.workflow_text,
                    "host-tests",
                    with_fields={k: v for k, v in EXPECTED_CHECKOUT_WITH.items() if k != "fetch-depth"},
                ),
            ),
            (
                "shallow-fetch-depth",
                _replace_checkout_step(
                    self.workflow_text,
                    "ownership-probe-tests",
                    with_fields={**EXPECTED_CHECKOUT_WITH, "fetch-depth": "1"},
                ),
            ),
            (
                "missing-submodules",
                _replace_checkout_step(
                    self.workflow_text,
                    "game-localization-tests",
                    with_fields={k: v for k, v in EXPECTED_CHECKOUT_WITH.items() if k != "submodules"},
                ),
            ),
            (
                "disabled-submodules",
                _replace_checkout_step(
                    self.workflow_text,
                    "workflow-pilot-tests",
                    with_fields={**EXPECTED_CHECKOUT_WITH, "submodules": "false"},
                ),
            ),
            (
                "persist-credentials-true",
                _replace_checkout_step(
                    self.workflow_text,
                    "legacy",
                    with_fields={**EXPECTED_CHECKOUT_WITH, "persist-credentials": "true"},
                ),
            ),
            (
                "checkout-ref-github-sha",
                _replace_checkout_step(
                    self.workflow_text,
                    "legacy",
                    with_fields={**EXPECTED_CHECKOUT_WITH, "ref": "${{ github.sha }}"},
                ),
            ),
        )
        for label, changed in mutations:
            with self.subTest(mutation=label):
                self.assertNotEqual(changed, self.workflow_text)
                self.assertTrue(_contract_errors(changed, self.fixture))

        renamed_job = self.workflow_text.replace("\n  legacy:\n", "\n  legacy-alt:\n", 1)
        self.assertNotEqual(renamed_job, self.workflow_text)
        self.assertTrue(_contract_errors(renamed_job, self.fixture))

    def test_verification_step_absence_condition_skip_and_misordering_are_rejected(self):
        baseline_block = _run_block(_BASELINE_VERIFY_BODY)
        _, _, legacy_lines, ck_start, ck_end = _job_step_span(
            self.workflow_text, "legacy", _checkout_step_index("legacy")
        )
        _, _, _, vf_start, vf_end = _job_step_span(
            self.workflow_text, "legacy", _verify_step_index("legacy")
        )
        legacy_checkout = "".join(legacy_lines[ck_start:ck_end])
        legacy_verify = "".join(legacy_lines[vf_start:vf_end])
        mutations = (
            (
                "absent-legacy-verify",
                _replace_step(self.workflow_text, "legacy", _verify_step_index("legacy"), ""),
            ),
            (
                "absent-host-verify",
                _replace_step(self.workflow_text, "host-tests", _verify_step_index("host-tests"), ""),
            ),
            (
                "if-false-before-run-legacy",
                _replace_verify_run(
                    self.workflow_text, "legacy", baseline_block, include_if=True, if_expr="false"
                ),
            ),
            (
                "if-false-after-run-legacy",
                _replace_verify_run(
                    self.workflow_text, "legacy", baseline_block, extra_after_run="      if: false\n"
                ),
            ),
            (
                "if-false-host-verify",
                _replace_verify_run(
                    self.workflow_text, "host-tests", baseline_block, include_if=True, if_expr="${{ false }}"
                ),
            ),
            (
                "missing-full-mode-if-build-verify",
                _replace_verify_run(
                    self.workflow_text, "build", baseline_block, include_if=False
                ),
            ),
            (
                "missing-full-mode-if-host-checkout",
                _replace_checkout_step(self.workflow_text, "host-tests", include_if=False),
            ),
            (
                "unexpected-full-mode-if-legacy",
                _replace_verify_run(
                    self.workflow_text, "legacy", baseline_block, include_if=True
                ),
            ),
            (
                "continue-on-error-verify",
                _replace_verify_run(
                    self.workflow_text,
                    "legacy",
                    baseline_block,
                    extra_before_run="      continue-on-error: true\n",
                ),
            ),
            (
                "intervening-step-before-verify",
                _replace_step(
                    self.workflow_text,
                    "legacy",
                    _verify_step_index("legacy"),
                    "    - name: Intervening step\n      run: true\n\n" + legacy_verify,
                ),
            ),
            (
                "verify-before-checkout",
                _replace_in_job(
                    self.workflow_text,
                    "legacy",
                    legacy_checkout + legacy_verify,
                    legacy_verify + legacy_checkout,
                ),
            ),
        )
        for label, changed in mutations:
            with self.subTest(mutation=label):
                self.assertNotEqual(changed, self.workflow_text)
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

