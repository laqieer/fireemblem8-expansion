"""Bounded review convergence. Tool provenance belongs to the coordinator."""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import selectors
import shlex
import subprocess
import time
from types import SimpleNamespace
from typing import Any

from scripts.workflow_pilot import raw_diff_check


FAMILIES = {
    "action": ("actions", "items", "targets"),
    "lifecycle": ("entries", "preservation", "resets", "terminals"),
    "wire": ("producers", "consumers", "validators", "replay", "stale-bindings"),
    "generated": ("owners", "outputs", "consumers", "drift-checks"),
    "resource": ("enabled", "disabled"),
}
READ_ACTIONS = frozenset({"read-candidate", "read-evidence", "emit-report"})
SHA_PATTERN = r"[0-9a-f]{40}"
NAME_PATTERN = r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,159}"
CASE_PATTERN = r"TC-[A-Z0-9]+(?:-[A-Z0-9]+)+"
SCOPE_PATTERN = rf"(?:{NAME_PATTERN}|{CASE_PATTERN}/{NAME_PATTERN})"
MAX_SUBJECTS = 40
MAX_FINDINGS = 50
MAX_MEMBERS = 250
MAX_REQUEST_BYTES = 1024 * 1024
MAX_DETAIL = 2000
MAX_REVIEW_FILES = 200
MAX_REVIEW_SECONDS = 3600
MAX_REVIEW_DIFF_BYTES = 4 * 1024 * 1024
MAX_REVIEW_DIFF_SCAN_BYTES = 1024 * 1024 * 1024
MAX_REVIEW_DIFF_OBSERVATION_BYTES = 16 * 1024 * 1024
EVIDENCE_KINDS = frozenset({"native", "arm-object", "parsed", "host"})
REVIEW_SIDES = ("base", "head")
REVIEW_BLOB_MODES = frozenset({"100644", "100755"})
COPILOT_REVIEWER_ID = "BOT_kgDOCnlnWA"
FAILED_REVIEW_BODY = (
    "Copilot encountered an error and was unable to review this pull request. "
    "You can try again by re-requesting a review."
)
_MISSING = object()


class ReviewError(ValueError):
    pass


class ReviewNotDispatched(ReviewError):
    """A trusted runtime established that it did not attempt dispatch."""


class DiffCoverageLimit(ReviewError):
    """Observed diff coverage could not be calculated within its resource bound."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ReviewError(message)


def keys(value: Any, expected: tuple[str, ...], label: str) -> dict:
    require(isinstance(value, dict), f"{label} must be an object")
    require(set(value) == set(expected), f"{label} has missing or unknown fields")
    return value


def field_value(record: Any, name: str):
    if isinstance(record, dict):
        return record.get(name, _MISSING)
    return getattr(record, name, _MISSING)


def identifier(value: Any, pattern: str, label: str) -> str:
    require(isinstance(value, str) and re.fullmatch(pattern, value) is not None,
            f"invalid {label}")
    return value


def sha(value: Any) -> str:
    return identifier(value, SHA_PATTERN, "full lowercase Git SHA")


def integer(value):
    return type(value) is int or (type(value) is float and value.is_integer())


def repo_path(value: Any, label: str) -> str:
    require(isinstance(value, str) and bool(value), f"invalid {label}")
    candidate = PurePosixPath(value)
    require("\0" not in value and "\\" not in value and not candidate.is_absolute() and
            value not in {"", "."} and
            "." not in candidate.parts and ".." not in candidate.parts and
            candidate.as_posix() == value, f"invalid {label}")
    return value


def review_side(value: Any, label: str = "candidate side") -> str:
    require(isinstance(value, str) and value in REVIEW_SIDES, f"invalid {label}")
    return value


def git_mode(value: Any, label: str, *, regular_only=False) -> str:
    require(isinstance(value, str) and re.fullmatch(r"[0-7]{6}", value) is not None,
            f"invalid {label}")
    if regular_only:
        require(value in REVIEW_BLOB_MODES, f"unsupported {label}")
    return value


def resolve_existing_repo_root(value: Any, label: str) -> str:
    require(isinstance(value, (str, os.PathLike)) and not isinstance(value, bytes),
            f"invalid {label}")
    try:
        candidate = Path(value).resolve(strict=True)
    except (OSError, RuntimeError, TypeError) as error:
        raise ReviewError(f"invalid {label}") from error
    require(candidate.is_absolute() and candidate.is_dir(),
            f"invalid {label}")
    return frozen_repo_root(str(candidate), label)


def frozen_repo_root(value: Any, label: str) -> str:
    require(isinstance(value, (str, os.PathLike)) and not isinstance(value, bytes),
            f"invalid {label}")
    path = os.fspath(value)
    require(isinstance(path, str) and bool(path), f"invalid {label}")
    candidate = PurePosixPath(path)
    require("\0" not in path and "\\" not in path and candidate.is_absolute() and
            "." not in candidate.parts and ".." not in candidate.parts and
            candidate.as_posix() == path, f"invalid {label}")
    return path


def unique(values, label: str) -> None:
    require(len(values) == len(set(values)), f"duplicate {label}")


def timestamp(value):
    require(isinstance(value, str) and value.endswith("Z"), "UTC timestamp required")
    try:
        return datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as error:
        raise ReviewError("invalid UTC timestamp") from error


def is_review_activity(event):
    kind = event.get("type")
    return kind in {"user.message", "assistant.message", "assistant.turn_start"} or (
        isinstance(kind, str) and kind.startswith(("tool.", "subagent."))
    )


def is_review_observation(event, owner, dispatch):
    data = event.get("data")
    return (event.get("agentId") == owner and is_review_activity(event)) or (
        event.get("type") == "tool.execution_complete"
        and isinstance(data, dict) and data.get("toolCallId") == dispatch
    )


def parse_json(raw: bytes) -> Any:
    def pairs(items):
        result = {}
        for name, value in items:
            require(name not in result, f"duplicate JSON field {name}")
            result[name] = value
        return result

    def invalid(value):
        raise ReviewError(f"non-finite JSON value {value}")

    require(len(raw) <= MAX_REQUEST_BYTES, "review request exceeds size bound")
    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as error:
        raise ReviewError(f"invalid review JSON: {error}") from error


def subject_key(value: dict) -> str:
    return value["case_id"] + "/" + value["subject"]


def validate_request(value: Any) -> dict:
    keys(value, ("schema_version", "repository", "pull_request", "base_sha",
                 "candidate_sha", "subjects", "findings"), "request")
    require(integer(value["schema_version"]) and value["schema_version"] == 1,
            "unsupported review request schema")
    identifier(value["repository"], r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", "repository")
    require(integer(value["pull_request"]) and value["pull_request"] > 0,
            "invalid pull request")
    sha(value["base_sha"])
    sha(value["candidate_sha"])
    subjects = value["subjects"]
    findings = value["findings"]
    require(isinstance(subjects, list) and 0 < len(subjects) <= MAX_SUBJECTS,
            "subject bound exceeded or empty scope")
    require(isinstance(findings, list) and len(findings) <= MAX_FINDINGS,
            "finding bound exceeded")
    for subject in subjects:
        keys(subject, ("case_id", "subject"), "subject")
        identifier(subject["case_id"], CASE_PATTERN, "case ID")
        identifier(subject["subject"], NAME_PATTERN, "subject")
    scope = [subject_key(item) for item in subjects]
    unique(scope, "subjects")
    for finding in findings:
        keys(finding, ("finding_id", "case_id", "subject", "family",
                       "reported_member"), "finding")
        identifier(finding["finding_id"], NAME_PATTERN, "finding ID")
        identifier(finding["case_id"], CASE_PATTERN, "case ID")
        identifier(finding["subject"], NAME_PATTERN, "subject")
        identifier(finding["reported_member"], NAME_PATTERN, "member ID")
        require(subject_key(finding) in scope, "finding is outside accepted subject scope")
        require(isinstance(finding["family"], str) and finding["family"] in FAMILIES,
                "unknown family")
    unique([item["finding_id"] for item in findings], "findings")
    return {**value, "schema_version": 1, "pull_request": int(value["pull_request"])}


@dataclass(frozen=True)
class CandidateReadRequest:
    path: str
    side: str
    revision: str


@dataclass(frozen=True)
class CandidateReadSummary:
    path: str
    side: str
    revision: str
    present: bool
    mode: str | None
    oid: str | None


@dataclass(frozen=True)
class CandidateRead:
    path: str
    side: str
    revision: str
    present: bool
    mode: str | None
    kind: str | None
    oid: str | None
    data: bytes | None

    def summary(self) -> CandidateReadSummary:
        return CandidateReadSummary(
            self.path, self.side, self.revision, self.present, self.mode, self.oid)


@dataclass(frozen=True)
class CandidatePathChange:
    path: str
    base_present: bool
    base_mode: str | None
    base_kind: str | None
    base_oid: str | None
    head_present: bool
    head_mode: str | None
    head_kind: str | None
    head_oid: str | None
    required_sides: tuple[str, ...] = ()

    def _present(self, side: str) -> bool:
        return self.base_present if side == "base" else self.head_present

    def _mode(self, side: str) -> str | None:
        return self.base_mode if side == "base" else self.head_mode

    def _kind(self, side: str) -> str | None:
        return self.base_kind if side == "base" else self.head_kind

    def _supports_blob_read(self, side: str) -> bool:
        return self._present(side) and self._kind(side) == "blob" and self._mode(side) in REVIEW_BLOB_MODES

    def _default_required_sides(self) -> tuple[str, ...]:
        changed = (self.base_present != self.head_present or
                   self.base_mode != self.head_mode or
                   self.base_kind != self.head_kind or
                   self.base_oid != self.head_oid)
        require(changed, "candidate path requirement is unchanged")
        if not self.base_present:
            require(self._supports_blob_read("head"), "unsupported added candidate object")
            return ("head",)
        if not self.head_present:
            require(self._supports_blob_read("base"), "unsupported deleted candidate object")
            return ("base",)
        require(self._supports_blob_read("head"), "unsupported candidate head object")
        if self.base_kind != "blob" or self.base_mode not in REVIEW_BLOB_MODES:
            raise ReviewError("unsupported candidate base object")
        return ("base", "head")

    def required_reads(self) -> tuple[str, ...]:
        default = self._default_required_sides()
        if not self.required_sides:
            return default
        requested = tuple(side for side in REVIEW_SIDES if side in set(self.required_sides))
        require(set(default) <= set(requested), "candidate path coverage weakened")
        require(requested == default or requested == ("base", "head"),
                "unsupported explicit candidate path coverage")
        for side in requested:
            require(self._supports_blob_read(side), "unsupported explicitly required candidate object")
        return requested


@dataclass(frozen=True)
class CandidateBinding:
    resolved_root: str
    base: str
    head: str


@dataclass(frozen=True)
class CandidateDiffCoverage:
    """Changed paths evidenced by a diff of the two immutable Git trees."""
    resolved_root: str
    base: str
    head: str
    changes: tuple[CandidatePathChange, ...]


@dataclass(frozen=True)
class CandidateCoverage:
    resolved_root: str
    base: str
    head: str
    reads: tuple[CandidateReadSummary, ...]
    diff: CandidateDiffCoverage | None = None


@dataclass(frozen=True)
class CandidateRequirements:
    resolved_root: str
    base: str
    head: str
    changes: tuple[CandidatePathChange, ...]


def validate_candidate_binding(value: Any, label: str) -> CandidateBinding:
    return CandidateBinding(
        frozen_repo_root(field_value(value, "resolved_root"), label + " root"),
        sha(field_value(value, "base")),
        sha(field_value(value, "head")),
    )


def candidate_tree_binding(reader: Any) -> CandidateBinding:
    base_tree = field_value(reader, "base_tree")
    head_tree = field_value(reader, "head_tree")
    require(base_tree is not _MISSING and head_tree is not _MISSING,
            "trusted candidate reader requires both immutable Git tree bindings")
    binding = CandidateBinding(
        frozen_repo_root(field_value(base_tree, "root"),
                         "trusted candidate reader Git tree root"),
        sha(field_value(base_tree, "revision")),
        sha(field_value(head_tree, "revision")),
    )
    require(binding.resolved_root == frozen_repo_root(
        field_value(head_tree, "root"),
        "trusted candidate reader Git tree root"),
        "trusted candidate reader Git trees disagree about root")
    return binding


def candidate_tree_changes(reader: Any) -> tuple[CandidatePathChange, ...]:
    base = reader.base_tree.entries
    head = reader.head_tree.entries
    changes = []
    for path in sorted(set(base) | set(head)):
        old, new = base.get(path), head.get(path)
        if old != new:
            changes.append(CandidatePathChange(
                path, old is not None, *(old if old else (None, None, None)),
                new is not None, *(new if new else (None, None, None))))
    return tuple(changes)


def candidate_requirements(value) -> CandidateRequirements:
    require(type(value) is CandidateRequirements,
            "actual immutable candidate path requirements required")
    root = frozen_repo_root(value.resolved_root, "candidate path requirements root")
    base = sha(value.base)
    head = sha(value.head)
    changes = value.changes
    require(type(changes) is tuple and bool(changes),
            "candidate path requirements must be a nonempty immutable tuple")
    require(all(type(item) is CandidatePathChange for item in changes),
            "candidate path requirements rows must be exact candidate path changes")
    validated = tuple(validate_candidate_change(item) for item in changes)
    unique([item.path for item in validated], "candidate path requirements")
    return CandidateRequirements(root, base, head, validated)


def validate_candidate_read_request(value: Any, *, base_sha: str, head_sha: str) -> CandidateReadRequest:
    base_sha = sha(base_sha)
    head_sha = sha(head_sha)
    path = repo_path(field_value(value, "path"), "candidate path")
    side = review_side(field_value(value, "side"))
    revision = sha(field_value(value, "revision"))
    require(revision == (base_sha if side == "base" else head_sha), "wrong candidate revision")
    return CandidateReadRequest(path, side, revision)


def validate_candidate_read(value: Any, *, base_sha: str, head_sha: str) -> CandidateRead:
    request = validate_candidate_read_request(value, base_sha=base_sha, head_sha=head_sha)
    present = field_value(value, "present")
    require(type(present) is bool, "candidate presence must be Boolean")
    mode = field_value(value, "mode")
    kind = field_value(value, "kind")
    oid = field_value(value, "oid")
    data = field_value(value, "data")
    if present:
        mode = git_mode(mode, "candidate Git mode", regular_only=True)
        require(kind == "blob", "candidate source must be a regular Git blob")
        oid = sha(oid)
        require(isinstance(data, (bytes, bytearray)), "candidate source bytes are required")
        data = bytes(data)
        actual = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        require(actual == oid, "candidate source bytes differ from the selected object")
    else:
        require(mode is None and kind is None and oid is None and data is None,
                "candidate absence cannot invent mode, kind, object or bytes")
    return CandidateRead(request.path, request.side, request.revision,
                         present, mode, kind, oid, data)


def validate_candidate_read_summary(value: Any, *, base_sha: str, head_sha: str) -> CandidateReadSummary:
    request = validate_candidate_read_request(value, base_sha=base_sha, head_sha=head_sha)
    present = field_value(value, "present")
    require(type(present) is bool, "candidate summary presence must be Boolean")
    mode = field_value(value, "mode")
    oid = field_value(value, "oid")
    if present:
        mode = git_mode(mode, "candidate summary mode", regular_only=True)
        oid = sha(oid)
    else:
        require(mode is None and oid is None,
                "candidate summary absence cannot invent mode or object")
    return CandidateReadSummary(request.path, request.side, request.revision, present, mode, oid)


def validate_candidate_change(value: Any) -> CandidatePathChange:
    path = repo_path(field_value(value, "path"), "candidate changed path")

    def parse(prefix: str):
        present = field_value(value, prefix + "_present")
        require(type(present) is bool, f"{prefix} candidate presence must be Boolean")
        mode = field_value(value, prefix + "_mode")
        kind = field_value(value, prefix + "_kind")
        oid = field_value(value, prefix + "_oid")
        if present:
            mode = git_mode(mode, prefix + " candidate mode")
            require(isinstance(kind, str) and bool(kind.strip()),
                    f"invalid {prefix} candidate kind")
            oid = sha(oid)
        else:
            require(mode is None and kind is None and oid is None,
                    f"{prefix} candidate absence cannot invent identity")
        return present, mode, kind, oid

    required_sides = field_value(value, "required_sides")
    if required_sides is _MISSING:
        expected = ()
    else:
        require(isinstance(required_sides, (tuple, list)), "candidate required_sides must be a list")
        expected = tuple(review_side(item, "candidate required side") for item in required_sides)
        unique(expected, "candidate required sides")
    base_present, base_mode, base_kind, base_oid = parse("base")
    head_present, head_mode, head_kind, head_oid = parse("head")
    return CandidatePathChange(
        path, base_present, base_mode, base_kind, base_oid,
        head_present, head_mode, head_kind, head_oid, expected)


def candidate_coverage(report) -> CandidateCoverage | None:
    require(type(report) is _ReviewReport, "actual immutable review report required")
    require(report.completed is True and report.logical_closed is True
            and report.role == "code-review",
            "review report is not a completed immutable review")
    root = report.candidate_root
    base = report.candidate_base
    reads = report.candidate_reads
    if base is None:
        require(root is None and reads == () and report.candidate_diff is None,
                "review report has unexpected candidate coverage state")
        return None
    root = frozen_repo_root(root, "candidate coverage root")
    base = sha(base)
    head = sha(report.head)
    require(type(reads) is tuple, "candidate coverage must be an immutable tuple")
    require(all(type(item) is CandidateReadSummary for item in reads),
            "candidate coverage rows must be exact candidate read summaries")
    validated = tuple(validate_candidate_read_summary(item, base_sha=base, head_sha=head) for item in reads)
    unique([(item.path, item.side) for item in validated], "candidate read coverage")
    diff = report.candidate_diff
    if diff is not None:
        require(type(diff) is CandidateDiffCoverage
                and (diff.resolved_root, diff.base, diff.head) == (root, base, head)
                and type(diff.changes) is tuple,
                "candidate diff coverage has the wrong binding")
        changes = tuple(validate_candidate_change(item) for item in diff.changes)
        unique([item.path for item in changes], "candidate diff coverage")
        diff = CandidateDiffCoverage(root, base, head, changes)
    return CandidateCoverage(root, base, head, validated, diff)


def require_candidate_path_coverage(report, requirements) -> CandidateCoverage:
    expected = candidate_requirements(requirements)
    coverage = candidate_coverage(report)
    require(coverage is not None, "review report has no trusted candidate path coverage")
    require(coverage.resolved_root == expected.resolved_root,
            "review candidate path coverage root mismatch")
    require((coverage.base, coverage.head) == (expected.base, expected.head),
            "review candidate path coverage pair mismatch")
    observed = {(item.path, item.side): item for item in coverage.reads}
    diff = {} if coverage.diff is None else {item.path: item for item in coverage.diff.changes}
    for change in expected.changes:
        if diff.get(change.path) == change:
            continue
        for side in change.required_reads():
            item = observed.get((change.path, side))
            require(item is not None and item.present is True,
                    f"missing candidate path coverage: {change.path} [{side}]")
            mode = change.base_mode if side == "base" else change.head_mode
            oid = change.base_oid if side == "base" else change.head_oid
            require((item.mode, item.oid) == (mode, oid),
                    f"candidate path coverage drifted: {change.path} [{side}]")
    return coverage


@dataclass(frozen=True)
class Obligation:
    subject: str
    family: str
    member: str
    role: str
    producer: str
    consumer: str
    representation: str
    revalidation: str
    probe: str
    profile: str
    evidence: tuple[str, ...]
    inputs: tuple[str, ...]
    kind: str = "host"
    execution_inputs: tuple[str, ...] = ()

    @property
    def identity(self) -> tuple[str, str, str]:
        return self.subject, self.family, self.member

    @property
    def source_inputs(self) -> tuple[str, ...]:
        return self.execution_inputs or self.inputs


def validate_members(members: tuple[Obligation, ...]) -> None:
    require(0 < len(members) <= MAX_MEMBERS, "finite member budget exceeded or empty")
    roles = {}
    for member in members:
        require(isinstance(member, Obligation), "invalid obligation")
        require(all(isinstance(value, str) and bool(value) for value in (
            member.subject, member.family, member.member, member.role, member.producer,
            member.consumer, member.representation, member.revalidation,
            member.probe, member.profile, member.kind)),
            "incomplete production/evidence mapping")
        require(member.family in FAMILIES and member.role in FAMILIES[member.family],
                "unknown member role")
        require(member.kind in EVIDENCE_KINDS, "unknown obligation evidence kind")
        require(member.evidence and member.inputs, "incomplete production/evidence mapping")
        require(all(isinstance(paths, tuple) and
                    all(isinstance(path, str) and bool(path) for path in paths)
                    for paths in (member.inputs, member.execution_inputs)),
                "invalid immutable candidate inputs")
        require(set(member.inputs) <= set(member.source_inputs),
                "execution closure omits semantic candidate inputs")
        roles.setdefault((member.subject, member.family), set()).add(member.role)
    unique([member.identity for member in members], "members")
    for (_, family), found in roles.items():
        require(found == set(FAMILIES[family]), f"incomplete {family} roles")


@dataclass(frozen=True)
class Observation:
    obligation: Obligation
    revision: str
    tool_revision: str
    source_objects: tuple[tuple[str, str], ...]
    verdict: str
    evidence: tuple[str, ...]
    detail: str
    checks: int
    kind: str | None
    blocked_by: tuple[str, ...] = ()

    def validate(self) -> None:
        sha(self.revision)
        sha(self.tool_revision)
        require(isinstance(self.verdict, str)
                and self.verdict in {"satisfied", "contract-violation", "unavailable"},
                "unknown observation verdict")
        require(type(self.checks) is int and self.checks >= 0, "invalid check count")
        require(isinstance(self.obligation, Obligation), "invalid observation obligation")
        require((self.kind is None and self.verdict == "unavailable") or
                (isinstance(self.kind, str) and self.kind in EVIDENCE_KINDS
                 and self.kind == self.obligation.kind),
                "wrong or unknown evidence kind for obligation")
        require(isinstance(self.detail, str) and bool(self.detail.strip())
                and len(self.detail) <= MAX_DETAIL, "invalid observation detail")
        require(isinstance(self.evidence, (tuple, list))
                and all(isinstance(item, str) for item in self.evidence),
                "invalid evidence classes")
        unique(self.evidence, "evidence classes")
        require(set(self.evidence) == set(self.obligation.evidence),
                "missing or unrelated evidence class")
        require(isinstance(self.source_objects, (tuple, list)) and all(
            isinstance(item, (tuple, list)) and len(item) == 2 and isinstance(item[0], str)
            for item in self.source_objects), "invalid source objects")
        unique([path for path, _ in self.source_objects], "source objects")
        require(set(path for path, _ in self.source_objects) == set(self.obligation.source_inputs),
                "missing or unrelated source evidence")
        for _, oid in self.source_objects:
            sha(oid)
        require(self.checks == 0 if self.verdict == "unavailable" else self.checks > 0,
                "unavailable evidence requires zero checks; a contract requires executed checks")
        require(isinstance(self.blocked_by, (tuple, list)) and len(self.blocked_by) <= MAX_MEMBERS
                and all(isinstance(item, str) and bool(item.strip()) for item in self.blocked_by),
                "invalid prerequisite members")
        unique(self.blocked_by, "prerequisite members")
        require(not self.blocked_by or
                (self.verdict == "unavailable" and self.kind == "parsed"
                 and self.obligation.family == "generated"),
                "prerequisite failure must be an unavailable generated observation")


@dataclass(frozen=True)
class Finding:
    id: str
    subject: str
    family: str
    member: str
    origin: str
    source_path: str
    review_id: str
    detail: str = ""


@dataclass(frozen=True)
class ReviewFact:
    id: str
    head: str
    actor: str
    state: str
    submitted_at: str
    body: str
    comments: tuple[tuple[str, str, str], ...]
    unresolved_threads: tuple[str, ...] = ()


@dataclass(frozen=True)
class Triage:
    """A coordinator decision over a complete, actually observed review."""
    fact: ReviewFact
    outcome: str
    findings: tuple[Finding, ...] = ()

    def validate(self) -> None:
        require(self.outcome in {"clean", "changes-requested", "untriaged", "dismissed", "failed"},
                "unknown coordinator triage")
        require(len(self.findings) <= MAX_FINDINGS, "review finding budget exceeded")
        sha(self.fact.head)
        timestamp(self.fact.submitted_at)
        require(isinstance(self.fact.body, str), "invalid review body")
        unique([item.id for item in self.findings], "accepted findings")
        for finding in self.findings:
            require(finding.origin == self.fact.head and finding.review_id == self.fact.id,
                    "finding has wrong review origin")
        error_response = (self.fact.actor == COPILOT_REVIEWER_ID
                          and FAILED_REVIEW_BODY in self.fact.body)
        failed_review = (error_response and self.fact.body == FAILED_REVIEW_BODY
                         and self.fact.state == "COMMENTED")
        if self.outcome == "clean":
            require(not self.findings and not self.fact.unresolved_threads
                    and self.fact.state in {"COMMENTED", "APPROVED"} and not error_response,
                    "clean triage contradicts review facts")
        if self.outcome == "dismissed":
            require(self.fact.state == "DISMISSED", "dismissed triage requires an actual dismissal")
        if self.outcome == "failed":
            require(failed_review and not self.findings and not self.fact.comments
                    and not self.fact.unresolved_threads,
                    "failed triage requires the unambiguous Copilot error without findings")


@dataclass(frozen=True)
class Disposition:
    review_id: str
    held_head: str
    coordinator: str
    action: str
    reason: str


@dataclass(frozen=True)
class _ReviewReport:
    """Validated coordinator observations, not a runtime-owned record or receipt."""
    task: str
    owner: str
    role: str
    head: str
    subjects: frozenset[str]
    completed: bool
    actions: frozenset[str]
    files: int
    findings: tuple[Finding, ...]
    started_at: str
    completed_at: str
    instructions: str
    logical_closed: bool
    content: str
    candidate_root: str | None = None
    candidate_base: str | None = None
    candidate_reads: tuple[CandidateReadSummary, ...] = ()
    candidate_diff: CandidateDiffCoverage | None = None
    reviewer_commentary: tuple[str, ...] = ()
    unverified_shell_commands: tuple[tuple[str, str], ...] = ()
    observed_paths: tuple[str, ...] = ()
    unknown_file_scopes: tuple[str, ...] = ()
    diff_coverage_limitation: str | None = None


@dataclass
class RoundState:
    consecutive: int = 0
    seen: set[str] = field(default_factory=set)
    hold: tuple[str, str] | None = None
    handoffs: list[dict] = field(default_factory=list)
    dispositions: set[tuple[str, str]] = field(default_factory=set)
    events: list[Triage] = field(default_factory=list)
    count_from: int = 0

    def observe(self, review: Triage) -> None:
        review.validate()
        if review.fact.id in self.seen:
            index = next(i for i, item in enumerate(self.events) if item.fact.id == review.fact.id)
            previous = self.events[index]
            require((review.fact.head, review.fact.actor, timestamp(review.fact.submitted_at))
                    == (previous.fact.head, previous.fact.actor, timestamp(previous.fact.submitted_at)),
                    "review identity changed")
            require(review.fact != previous.fact or
                    (previous.outcome == "untriaged" and review.outcome != "untriaged"),
                    "duplicate finalized review or unchanged provisional replay")
            self.events[index] = review
        else:
            if self.events:
                previous = self.events[-1].fact
                require((timestamp(review.fact.submitted_at), review.fact.id)
                        >= (timestamp(previous.submitted_at), previous.id),
                        "review chronology moved backwards")
            self.events.append(review)
            self.seen.add(review.fact.id)
        self._refresh()

    def _refresh(self) -> None:
        prior = {item["review_id"]: item for item in self.handoffs}
        self.handoffs[:] = [
            {**prior[item.fact.id], "findings": [finding.id for finding in item.findings]}
            for item in self.events[:self.count_from]
            if item.fact.id in prior and item.outcome == "changes-requested"
        ]
        held = self.hold
        consecutive = 0
        for item in self.events[self.count_from:]:
            if item.outcome == "clean":
                consecutive = 0
            elif item.outcome == "changes-requested" or self.fact_requests(item):
                consecutive += 1
                if consecutive == 3:
                    if self.hold is None:
                        self.hold = item.fact.id, item.fact.head
                    break
                if item.outcome != "untriaged":
                    self.handoffs.append({
                        "review_id": item.fact.id, "head": item.fact.head,
                        "consecutive": consecutive,
                        "findings": [finding.id for finding in item.findings],
                    })
            if held is not None and item.fact.id == held[0]:
                break
        self.consecutive = 3 if held is not None else consecutive

    @staticmethod
    def fact_requests(review):
        return review.fact.state == "CHANGES_REQUESTED"

    def dispose(self, decision: Disposition, coordinator: str) -> None:
        binding = decision.review_id, decision.held_head
        require(self.hold == binding and binding not in self.dispositions,
                "stale, wrong-head or reused architecture disposition")
        require(decision.coordinator == coordinator, "wrong disposition owner")
        require(decision.action in {"redesign", "decompose", "retain-with-evidence"}
                and isinstance(decision.reason, str) and bool(decision.reason.strip()),
                "architecture decision requires an action and reason")
        self.dispositions.add(binding)
        self.hold = None
        self.consecutive = 0
        self.count_from = len(self.events)


@dataclass
class ReviewLease:
    task: str
    owner: str
    head: str
    scope: frozenset[str]
    started: float
    deadline: float
    max_files: int
    finished: bool = False
    outcome: str | None = None


def _cli_event_key(record):
    require(isinstance(record, (tuple, list)) and len(record) == 2,
            "invalid CLI event record")
    session, event = record
    require(isinstance(session, str) and isinstance(event, dict),
            "invalid CLI event record")
    try:
        serialized = json.dumps(
            (session, event), ensure_ascii=True, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(serialized.encode("ascii")).hexdigest()
    except (TypeError, ValueError) as error:
        raise ReviewError("CLI event record is not serializable") from error


def validate_reviewer_activity(events, *, owner, dispatch, interaction,
                               started_at, completed_at):
    require(isinstance(events, (tuple, list)), "invalid CLI event snapshot")
    start_time = timestamp(started_at)
    completion_time = timestamp(completed_at)
    require(start_time <= completion_time, "review task chronology is invalid")
    activity = tuple(
        record for record in events
        if isinstance(record, (tuple, list)) and len(record) == 2
        and isinstance(record[1], dict) and record[1].get("agentId") == owner
        and is_review_activity(record[1]))
    turn_ids = {
        event.get("data", {}).get("turnId")
        for _, event in activity
        if isinstance(event.get("data"), dict)
        and event["data"].get("interactionId") == interaction
        and isinstance(event["data"].get("turnId"), str)
    }
    for record in activity:
        _, event = record
        kind = event.get("type")
        data = event.get("data")
        require(isinstance(data, dict), "reviewer event data is malformed")
        event_time = timestamp(event.get("timestamp"))
        require(start_time <= event_time <= completion_time,
                "reviewer activity is outside its assigned task")
        event_interaction = data.get("interactionId")
        if kind in {"subagent.configured", "subagent.selected"}:
            require(data.get("toolCallId") in (None, dispatch)
                    and event_interaction in (None, interaction)
                    and (kind != "subagent.selected"
                         or data.get("agentName") == "code-review"),
                    "reviewer configuration contradicts its assignment")
        elif isinstance(kind, str) and kind.startswith("subagent."):
            require(kind in {"subagent.started", "subagent.completed"}
                    and data.get("toolCallId") == dispatch,
                    "reviewer activity belongs to another dispatch")
            if kind == "subagent.started":
                require(event_interaction == interaction,
                        "reviewer dispatch has a contradictory interaction")
            elif event_interaction is not None:
                require(event_interaction == interaction,
                        "reviewer dispatch has a contradictory interaction")
        elif kind in {"user.message", "assistant.message"}:
            require(event_interaction == interaction,
                    "reviewer message has a contradictory interaction")
        elif kind == "assistant.turn_start":
            if event_interaction is not None:
                require(event_interaction == interaction,
                        "reviewer turn has a contradictory interaction")
            else:
                require(data.get("turnId") in turn_ids,
                        "reviewer turn has no verifiable interaction")
        elif isinstance(kind, str) and kind.startswith("tool."):
            require(kind in {"tool.execution_start", "tool.execution_complete"},
                    "reviewer tool event type is unsupported")
            if event_interaction is not None:
                require(event_interaction == interaction,
                        "reviewer tool event has a contradictory interaction")
            else:
                require(kind == "tool.execution_start"
                        and data.get("turnId") in turn_ids,
                        "reviewer tool event has no verifiable interaction")
    return frozenset(_cli_event_key(record) for record in activity)


@dataclass
class _OwnedReview:
    identity: tuple
    head: str
    scope: frozenset[str]
    owner: str
    namespace: str | None
    dispatch: str | None = None
    state: str = "reserved"
    interaction: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    interval_start: datetime | None = None
    interval_end: datetime | None = None
    dispatch_started_at: datetime | None = None
    unknown_start: bool = False
    unknown_end: bool = False
    admitted_event_keys: frozenset[str] = frozenset()
    event_sessions: frozenset[str] = frozenset()
    report: _ReviewReport | None = None
    invalidation_reason: str | None = None


class ReviewOwnership:
    """Small in-process index owned/shared by the existing coordinator."""

    @staticmethod
    def _same_owner_scope(left, right):
        return left[1] == right[1] and (
            left[0] is None or right[0] is None or left[0] == right[0])

    def __init__(self):
        self.records: dict[object, _OwnedReview] = {}

    def record_for(self, session):
        return None if session is None else self.records.get(session._ownership_key)

    def _has_closed_owner(self, owner_key):
        return any(
            record.state == "terminal"
            and self._same_owner_scope(owner_key, (record.namespace, record.owner))
            for record in self.records.values())

    def _has_closed_dispatch(self, dispatch_namespace, task):
        return dispatch_namespace is not None and any(
            record.state == "terminal" and record.namespace == dispatch_namespace
            and record.dispatch == task for record in self.records.values())

    def is_closed(self, dispatch_namespace, task, owner):
        return (self._has_closed_dispatch(dispatch_namespace, task)
                or self._has_closed_owner((dispatch_namespace, owner)))

    def reserve(self, session):
        require(session.identity is not None, "ownership requires frozen PR identity")
        owner_key = session.dispatch_namespace, session.owner
        require(not self._has_closed_owner(owner_key),
                "reviewer task owner was already logically closed")
        for record in self.records.values():
            require(not (record.state != "terminal" and
                         (record.identity[:2] == session.identity[:2] or record.head == session.head
                          or self._same_owner_scope((record.namespace, record.owner), owner_key))),
                    "duplicate/overlapping review ownership")
        self.records[session._ownership_key] = _OwnedReview(
            session.identity, session.head, session.scope, session.owner,
            session.dispatch_namespace)

    def retain_rejected_start(self, session, runtime):
        if (session.identity is None
                or self.is_closed(session.dispatch_namespace, runtime.dispatch_id, session.owner)
                or any(record.namespace == session.dispatch_namespace
                       and (record.dispatch == runtime.dispatch_id or record.owner == session.owner)
                       for record in self.records.values())):
            return False
        starts = [event for event_session, event in runtime.events
                  if event_session == session.dispatch_namespace
                  and isinstance(event, dict) and event.get("type") == "subagent.started"
                  and (event.get("agentId") == session.owner
                       or isinstance(event.get("data"), dict)
                       and event["data"].get("toolCallId") == runtime.dispatch_id)]
        if not starts:
            return False
        self.records[session._ownership_key] = _OwnedReview(
            session.identity, session.head, session.scope, session.owner,
            session.dispatch_namespace, dispatch=runtime.dispatch_id)
        return True

    def bind_dispatch(self, session, task):
        record = self.records[session._ownership_key]
        require(record.dispatch is None or record.dispatch == task,
                "review dispatch identity changed after binding")
        require(not self.is_closed(record.namespace, task, record.owner),
                "review task was already logically closed")
        require(record.namespace is None or not any(
            other is not record and other.namespace == record.namespace
            and other.dispatch == task for other in self.records.values()),
                "review dispatch already has an owner")
        record.dispatch = task

    def release_before_dispatch(self, session):
        self.records.pop(session._ownership_key, None)

    @staticmethod
    def _remember_interval(record, start, end, *, unknown_start=False, unknown_end=False):
        if start is not None:
            record.interval_start = min(record.interval_start, start) if record.interval_start else start
        if end is not None:
            record.interval_end = max(record.interval_end, end) if record.interval_end else end
        record.unknown_start |= unknown_start
        record.unknown_end |= unknown_end

    @staticmethod
    def _overlaps(left, right):
        left_start = None if left.unknown_start else left.interval_start
        left_end = None if left.unknown_end else left.interval_end
        right_start = None if right.unknown_start else right.interval_start
        right_end = None if right.unknown_end else right.interval_end
        return ((left_start is None or right_end is None or left_start <= right_end)
                and (left_end is None or right_start is None or right_start <= left_end))

    def observe_terminal(self, session, started_at, completed_at):
        record = self.records[session._ownership_key]
        start = timestamp(started_at)
        end = timestamp(completed_at)
        require(start <= end, "review task chronology is invalid")
        self._remember_interval(record, start, end)
        overlaps = [
            other for other in self.records.values()
            if other is not record and other.state == "terminal"
            and (other.identity[:2] == record.identity[:2] or other.head == record.head)
            and self._overlaps(record, other)
        ]
        for other in overlaps:
            if other.report is not None and other.invalidation_reason is None:
                other.invalidation_reason = "overlapping review task observations"
        return overlaps

    def finish(self, session, task, owner, interaction, started_at, completed_at,
               dispatch_namespace=None, admitted_event_keys=(), admitted_event_sessions=(),
               report=None):
        owner_key = dispatch_namespace, owner
        record = self.records[session._ownership_key]
        require(record.state != "terminal" and record.dispatch == task
                and (record.namespace, record.owner) == owner_key,
                "review owner or dispatch changed before logical closure")
        identifier(owner, NAME_PATTERN, "reviewer identity")
        if interaction is not None or report is not None or dispatch_namespace is not None:
            identifier(interaction, NAME_PATTERN, "review interaction")
        require(timestamp(started_at) <= timestamp(completed_at),
                "review task chronology is invalid")
        require(isinstance(admitted_event_keys, (tuple, list, set, frozenset))
                and all(isinstance(item, str) for item in admitted_event_keys),
                "invalid admitted CLI event keys")
        require(isinstance(admitted_event_sessions, (tuple, list, set, frozenset))
                and all(isinstance(item, str) and bool(item.strip())
                        for item in admitted_event_sessions),
                "invalid admitted CLI event sessions")
        for event_session in admitted_event_sessions:
            identifier(event_session, NAME_PATTERN, "review event session")
        sessions = frozenset(admitted_event_sessions)
        require(not any(
            other is not record and other.state == "terminal" and other.owner == owner
            and (dispatch_namespace is None or other.namespace is None
                 or bool(sessions & other.event_sessions))
            for other in self.records.values()),
            "review event session was already logically closed")
        overlaps = self.observe_terminal(session, started_at, completed_at)
        require(report is None or not overlaps, "overlapping review task observations")
        record.state = "terminal"
        record.interaction = interaction
        record.started_at = started_at
        record.completed_at = completed_at
        record.admitted_event_keys = frozenset(admitted_event_keys)
        record.event_sessions = sessions
        record.report = report

    def observe_intervals(self, events):
        for observed in self.records.values():
            if observed.namespace is None or observed.dispatch is None:
                continue
            own = [event for item in events
                   if isinstance(item, (tuple, list)) and len(item) == 2
                   for event in (item[1],)
                   if item[0] == observed.namespace and isinstance(event, dict)
                   and (event.get("agentId") == observed.owner
                        or isinstance(event.get("data"), dict)
                        and event["data"].get("toolCallId") == observed.dispatch)]
            starts = [event for event in own
                      if event.get("type") == "subagent.started"
                      and (event.get("agentId") == observed.owner
                           or isinstance(event.get("data"), dict)
                           and event["data"].get("toolCallId") == observed.dispatch)]
            completions = [event for event in own
                           if event.get("type") == "subagent.completed"
                           and (event.get("agentId") == observed.owner
                                or isinstance(event.get("data"), dict)
                                and event["data"].get("toolCallId") == observed.dispatch)]
            dispatches = [event for event in own
                          if event.get("type") == "tool.execution_start"
                          and isinstance(event.get("data"), dict)
                          and event["data"].get("toolCallId") == observed.dispatch
                          and event["data"].get("toolName") == "task"]
            if not starts:
                if observed.started_at is None or not completions:
                    continue
                starts = [None]
            for start_event in starts:
                if start_event is None:
                    start = timestamp(observed.started_at)
                    data = {"interactionId": observed.interaction}
                    valid_start = True
                else:
                    try:
                        start = timestamp(start_event.get("timestamp"))
                    except ReviewError:
                        start = None
                    data = start_event.get("data")
                    valid_start = (isinstance(data, dict)
                                   and start_event.get("agentId") == observed.owner
                                   and data.get("toolCallId") == observed.dispatch
                                   and data.get("agentType") == "code-review"
                                   and isinstance(data.get("interactionId"), str)
                                   and re.fullmatch(NAME_PATTERN, data["interactionId"]) is not None)
                if (observed.state != "terminal" and valid_start and start is not None
                        and observed.started_at is None):
                    observed.started_at = start_event["timestamp"]
                    observed.interaction = data.get("interactionId")
                end = None
                previous_end = (
                    observed.interval_end
                    if valid_start and start is not None and observed.started_at is not None
                    and start == timestamp(observed.started_at) else None)
                if previous_end is not None and len(starts) == 1 and not completions:
                    end = previous_end
                elif (valid_start and start is not None and len(starts) == len(completions) == 1
                      and (len(dispatches) == 1
                           or not dispatches and (start_event is None
                                                  or previous_end is not None
                                                  or observed.dispatch_started_at is not None
                                                  and observed.started_at is not None
                                                  and start == timestamp(observed.started_at)
                                                  and data.get("interactionId") == observed.interaction))):
                    completion_event = completions[0]
                    interaction = data.get("interactionId")
                    try:
                        dispatch = (timestamp(dispatches[0].get("timestamp"))
                                    if dispatches else observed.dispatch_started_at or start)
                        completion = timestamp(completion_event.get("timestamp"))
                    except ReviewError:
                        pass
                    else:
                        if (isinstance(interaction, str)
                                and re.fullmatch(NAME_PATTERN, interaction) is not None
                                and completion_event.get("agentId") == observed.owner
                                and isinstance(completion_event.get("data"), dict)
                                and completion_event["data"].get("toolCallId") == observed.dispatch
                                and completion_event["data"].get("interactionId") in (None, interaction)
                                and dispatch <= start <= completion):
                            end = max(completion, previous_end) if previous_end else completion
                unknown_end = not valid_start or bool(completions and end is None)
                if (observed.started_at is not None and start_event is not None
                        and (start != timestamp(observed.started_at)
                             or not isinstance(data, dict)
                             or data.get("interactionId") != observed.interaction)):
                    if (end is None or not isinstance(data, dict)
                            or data.get("interactionId") == observed.interaction
                            or not completions
                            or completions[0].get("data", {}).get("interactionId")
                            != data.get("interactionId")):
                        unknown_end = True
                self._remember_interval(observed, start, end,
                                        unknown_start=start is None, unknown_end=unknown_end)
                for other in self.records.values():
                    if (other is observed
                            or other.interval_start is None and not other.unknown_start
                            or not (other.identity[:2] == observed.identity[:2]
                                    or other.head == observed.head)):
                        continue
                    if self._overlaps(observed, other):
                        if other.invalidation_reason is None:
                            other.invalidation_reason = "overlapping review task observations"
                        if observed.invalidation_reason is None:
                            observed.invalidation_reason = "overlapping review task observations"

    def validate_closed_events(self, events, *, snapshot_namespace=None, snapshot_owner=None):
        require(isinstance(events, (tuple, list)), "invalid CLI event snapshot")
        require(snapshot_namespace is None
                or isinstance(snapshot_namespace, str) and bool(snapshot_namespace.strip()),
                "invalid CLI event snapshot namespace")
        self.observe_intervals(events)
        if snapshot_owner is not None:
            closed = self.record_for(snapshot_owner)
            if (closed is not None and closed.state == "terminal"
                    and closed.namespace == snapshot_namespace and closed.admitted_event_keys
                    and closed.invalidation_reason is None):
                missing = set(closed.admitted_event_keys)
                for record in events:
                    if (not isinstance(record, (tuple, list)) or len(record) != 2
                            or not isinstance(record[0], str)
                            or record[0] not in closed.event_sessions
                            or not isinstance(record[1], dict)):
                        continue
                    event = record[1]
                    data = event.get("data")
                    if (event.get("agentId") != closed.owner
                            and not (isinstance(data, dict)
                                     and data.get("toolCallId") == closed.dispatch)):
                        continue
                    try:
                        missing.discard(_cli_event_key(record))
                    except ReviewError:
                        continue
                if missing:
                    closed.invalidation_reason = (
                        "an admitted review event was changed or removed after logical closure")
        for record in events:
            if not isinstance(record, (tuple, list)) or len(record) != 2:
                continue
            event_session, event = record
            if not isinstance(event, dict):
                continue
            if not is_review_activity(event):
                continue
            agent = event.get("agentId")
            data = event.get("data")
            for closed in self.records.values():
                dispatch_event = (
                    closed.namespace is not None and event_session == closed.namespace
                    and isinstance(data, dict) and data.get("toolCallId") == closed.dispatch
                    and event.get("type") in {"tool.execution_start", "tool.execution_complete",
                                               "subagent.started", "subagent.completed"})
                if (closed.state != "terminal" or (closed.owner != agent and not dispatch_event)
                        or (isinstance(event_session, str) and closed.namespace is not None
                            and event_session not in closed.event_sessions)):
                    continue
                try:
                    event_key = _cli_event_key(record)
                except ReviewError:
                    message = "review task emitted an unrecognized event record"
                else:
                    if event_key in closed.admitted_event_keys:
                        continue
                    try:
                        event_time = timestamp(event.get("timestamp"))
                    except ReviewError:
                        message = "review task emitted an event with invalid chronology"
                    else:
                        message = None
                    data = event.get("data")
                    if message is not None:
                        pass
                    elif not isinstance(data, dict):
                        message = "review task emitted an event with invalid data"
                    elif event_time > timestamp(closed.completed_at):
                        message = "review task emitted an event after logical closure"
                    elif data.get("interactionId") not in (None, closed.interaction):
                        message = "review task emitted a contradictory interaction"
                    else:
                        message = "new review activity was observed after logical closure"
                if closed.invalidation_reason is None:
                    closed.invalidation_reason = message

    def validate_session(self, session):
        record = self.record_for(session)
        if record is not None:
            require(record.invalidation_reason is None,
                    f"review task evidence was invalidated: {record.invalidation_reason}")

    def owns_completed_report(self, session, report):
        self.validate_session(session)
        record = self.record_for(session)
        return bool(record is not None and record.state == "terminal"
                    and record.report is report and record.identity == session.identity
                    and record.head == report.head and record.scope == report.subjects
                    and record.owner == report.owner and record.dispatch == report.task)


def _review_instructions(candidate, subjects, assigned_reads, *, historical=False,
                         base=None, checkout=None):
    quoted_checkout = shlex.quote(checkout) if isinstance(checkout, str) else str(checkout)
    return (
        f"Perform a bounded read-only review of candidate SHA {candidate}; "
        f"base SHA {base}, checkout {checkout}, scope {', '.join(sorted(subjects))}. "
        "Do not edit, push, comment, request review, dispatch CI or merge. "
        "Inspect the complete candidate diff and relevant context, then report findings "
        "or explicitly report none. Use explicit assigned paths for rg. "
        f"For large diffs, use `git -C {quoted_checkout} diff --no-ext-diff --no-textconv "
        f"--no-renames --no-color --unified=3 {base}..{candidate} -- "
        "| sed -n 'FIRST,LASTp'` with contiguous 1-based inclusive line ranges; "
        "inspect every range. "
        f"Optional blob inputs: {assigned_reads}. "
        "Each supplied entry is [path, side, file, encoding]; if used, read it completely "
        "and decode base64 inputs before review."
    )


def _matches_instruction_receipt(content, prompt):
    if content == prompt:
        return True
    if not isinstance(content, str) or not content.endswith(prompt):
        return False
    prefix = content[:-len(prompt)]
    match = re.fullmatch(
        r"<current_datetime>([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:"
        r"[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2}))</current_datetime>\n\n",
        prefix)
    if match is None:
        return False
    try:
        datetime.fromisoformat(match.group(1).replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _review_tool_start(data, *, checkout, assigned_paths):
    require(isinstance(data, dict) and isinstance(data.get("arguments"), dict),
            "malformed reviewer tool operation")
    name = data.get("toolName")
    args = data["arguments"]
    if name == "skill":
        require(args in ({"skill": "code-review"}, {"skill": "development-workflow"}),
                "unverified reviewer skill")
    elif name == "bash":
        command = args.get("command")
        require(isinstance(command, str) and command, "malformed reviewer shell command")
        try:
            encoded = command.encode("utf-8")
        except UnicodeEncodeError as error:
            raise ReviewError("malformed reviewer shell command") from error
        require(len(encoded) <= MAX_REQUEST_BYTES, "malformed reviewer shell command")
    elif name in {"view", "rg"}:
        paths = [args.get("path")] if name == "view" else args.get("paths")
        if isinstance(paths, str):
            paths = [paths]
        require(isinstance(paths, (tuple, list)) and bool(paths), "review paths are missing")
        for path in paths:
            require(isinstance(path, str) and PurePosixPath(path).is_absolute()
                    and ".." not in PurePosixPath(path).parts
                    and (path == checkout or path.startswith(checkout + "/")
                         or path in assigned_paths),
                    "reviewer inspected an unassigned path")
    else:
        raise ReviewError("reviewer operation is prohibited or unverified")


def _capture_review_diff(reader):
    root = reader.base_tree.root
    arguments = (
        "--no-optional-locks", "-c", "core.fsmonitor=false",
        "-c", "core.hooksPath=/dev/null", "-c", "diff.external=", "-c", "diff.submodule=short",
        "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color",
        "--unified=3", "--patch-with-raw", "-z", reader.base, reader.head, "--")
    try:
        process = subprocess.Popen(
            (raw_diff_check.GIT, "--no-replace-objects", "-C", str(root), *arguments),
            cwd=root, env=raw_diff_check.git_environment(), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as error:
        raise ReviewError("canonical Git diff could not start") from error
    stdout, stderr = bytearray(), bytearray()
    deadline = time.monotonic() + 60
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ, stdout)
            selector.register(process.stderr, selectors.EVENT_READ, stderr)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                require(remaining > 0, "canonical Git diff timed out")
                for key, _ in selector.select(remaining):
                    available = MAX_REVIEW_DIFF_BYTES - len(stdout) - len(stderr)
                    chunk = os.read(key.fd, min(65536, available + 1))
                    if len(chunk) > available:
                        raise DiffCoverageLimit("canonical diff exceeds the observation size limit")
                    if chunk:
                        key.data.extend(chunk)
                    else:
                        selector.unregister(key.fileobj)
        try:
            status = process.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as error:
            raise ReviewError("canonical Git diff timed out") from error
        require(status == 0, "canonical Git diff failed: "
                + stderr.decode("utf-8", errors="replace")[-1000:])
        return bytes(stdout)
    finally:
        try:
            if process.poll() is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired as error:
                raise ReviewError("canonical Git diff termination could not be confirmed") from error
        finally:
            process.stdout.close()
            process.stderr.close()


def _observed_diff_paths(reader, changes, outputs):
    """Compare visible output bytes with sections of one immutable Git diff."""
    outputs = [output for output in outputs if isinstance(output, str) and output]
    if not any(re.search(r"(?m)^diff --git ", output) for output in outputs):
        return set()
    raw = _capture_review_diff(reader)
    paths = []
    section_paths = []
    position = 0
    while True:
        end = raw.find(b"\0", position)
        require(end >= 0, "malformed canonical Git diff")
        metadata = raw[position:end]
        position = end + 1
        if not metadata:
            break
        require(metadata.startswith(b":"), "malformed canonical Git diff metadata")
        end = raw.find(b"\0", position)
        require(end >= 0, "malformed canonical Git diff path")
        try:
            path = raw[position:end].decode("utf-8")
        except UnicodeDecodeError as error:
            raise ReviewError("canonical Git diff path is not UTF-8") from error
        paths.append(path)
        section_paths.extend((path, path) if metadata.rsplit(b" ", 1)[-1] == b"T" else (path,))
        position = end + 1
    patch = raw[position:]
    sections = [match.start() for match in re.finditer(rb"(?m)^diff --git ", patch)]
    require(len(section_paths) == len(sections) and set(paths) == set(changes)
            and len(set(paths)) == len(paths) and (not patch or sections[0] == 0),
            "canonical Git diff does not match the candidate trees")
    sections.append(len(patch))
    intervals = []
    bodies = set()
    observed_bytes = 0
    for output in outputs:
        if len(output) > len(patch) + 1024:
            continue
        try:
            body = re.sub(r"(?<=\n)<shellId: [^\n]+>\s*\Z", "", output).encode("utf-8")
        except UnicodeEncodeError:
            continue
        if (not body or len(body) > len(patch)
                or (not body.endswith(b"\n") and not patch.endswith(body))):
            continue
        if body not in bodies:
            observed_bytes += len(body)
            if observed_bytes > MAX_REVIEW_DIFF_OBSERVATION_BYTES:
                raise DiffCoverageLimit("observed diff outputs exceed the size limit")
        bodies.add(body)
    scanned = 0
    for body in bodies:
        scanned += len(patch)
        if scanned > MAX_REVIEW_DIFF_SCAN_BYTES:
            raise DiffCoverageLimit("observed diff matching exceeds the scan limit")
        matches = []
        if patch.startswith(body):
            matches.append((0, len(body)))
        position = patch.find(b"\n" + body)
        while position >= 0 and len(matches) < 2:
            start = position + 1
            end = start + len(body)
            if end == len(patch) or patch[end - 1] == 10:
                matches.append((start, end))
            position = patch.find(b"\n" + body, position + 1)
        if len(matches) == 1:
            intervals.append(matches[0])
    intervals.sort()
    merged = []
    for start, end in intervals:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    covered = set(paths)
    for index, path in enumerate(section_paths):
        section = patch[sections[index]:sections[index + 1]]
        if (re.search(rb"(?m)^Binary files .* differ\r?$", section)
                or not any(start <= sections[index] and end >= sections[index + 1]
                           for start, end in merged)):
            covered.discard(path)
    return covered


class CliReviewRuntime:
    """Read-only adapter over actual CLI event records for one completed task."""

    COMMITMENT = "I will follow the read-only restrictions and only inspect the assigned files."

    def __init__(self, events, *, dispatch_id, root_session_id, candidate_reader,
                 required_reads=None, checkout=None):
        self.events = tuple(events)
        self.dispatch_id = identifier(dispatch_id, NAME_PATTERN, "task dispatch identity")
        self.root_session_id = identifier(root_session_id, NAME_PATTERN, "coordinator session")
        self.candidate_reader = candidate_reader
        require(required_reads is None or isinstance(required_reads, dict),
                "invalid candidate read requirements")
        supplied_reads = dict(required_reads or {})
        self.checkout = frozen_repo_root(
            checkout if checkout is not None else candidate_reader.root, "review checkout")
        self.required_reads = {}
        base_entries = candidate_reader.base_tree.entries
        head_entries = candidate_reader.head_tree.entries
        for key, target in supplied_reads.items():
            require(isinstance(key, tuple) and len(key) == 2,
                    "invalid candidate read identity")
            path = repo_path(key[0], "candidate read path")
            side = review_side(key[1])
            entries = base_entries if side == "base" else head_entries
            entry = entries.get(path)
            require(entry is not None and entry[0] in REVIEW_BLOB_MODES and entry[1] == "blob",
                    "review read is not an available regular Git blob")
            keys(target, ("tool_path", "content", "summary", "encoding"),
                 "candidate read target")
            require(isinstance(target["tool_path"], str) and target["tool_path"]
                    and isinstance(target["content"], bytes)
                    and isinstance(target["encoding"], str)
                    and target["encoding"] in {"utf-8", "base64"},
                    "invalid candidate read materialization")
            try:
                target["content"].decode("utf-8")
                encoding = "utf-8"
            except UnicodeDecodeError:
                encoding = "base64"
            require(target["encoding"] == encoding,
                    "candidate read encoding does not match its Git blob")
            summary = validate_candidate_read_summary(
                target["summary"], base_sha=candidate_reader.base,
                head_sha=candidate_reader.head)
            require((summary.path, summary.side) == (path, side),
                    "candidate read target is bound to another path or side")
            described = validate_candidate_read_summary(
                candidate_reader.describe(path, side), base_sha=candidate_reader.base,
                head_sha=candidate_reader.head)
            observed = validate_candidate_read(
                candidate_reader(path, side), base_sha=candidate_reader.base,
                head_sha=candidate_reader.head)
            require(summary == described == observed.summary()
                    and target["content"] == observed.data,
                    "candidate read materialization differs from the immutable Git object")
            self.required_reads[(path, side)] = {
                "tool_path": target["tool_path"], "content": target["content"],
                "summary": summary, "encoding": encoding,
            }
        unique([target["tool_path"] for target in self.required_reads.values()],
               "candidate materialization paths")
        self.reviewer = None
        self.interaction = None
        self.prompt = None
        self.dispatch_started_at = None
        self.dispatch_agent = None
        self.started_at = None
        self.completed_at = None
        self.requested_duration = None
        self.assigned_candidate = None
        self.assigned_subjects = None
        self.reviewer_session_id = None
        self.received_prompt = None
        self.received_at = None
        self.result = None
        self.validated_event_keys = frozenset()
        self.validated_event_sessions = frozenset()
        self.assignment_event_keys = None

    def start(self, **expected):
        self.assigned_candidate = expected.get("candidate")
        self.assigned_subjects = tuple(sorted(expected.get("subjects", ())))
        self.requested_duration = expected.get("duration")
        self.requested_max_files = expected.get("max_files")
        self.assigned_owner = expected.get("owner")
        dispatches = [(session, event) for session, event in self.events
                      if session == self.root_session_id
                      and event.get("type") == "tool.execution_start"
                      and event.get("data", {}).get("toolCallId") == self.dispatch_id]
        require(len(dispatches) == 1, "review task dispatch event is missing or duplicated")
        dispatch = dispatches[0][1]
        data = dispatch["data"]
        self.dispatch_started_at = dispatch["timestamp"]
        self.dispatch_agent = dispatch.get("agentId")
        require(data.get("toolName") == "task", "review dispatch is not a task operation")
        arguments = data.get("arguments")
        require(isinstance(arguments, dict), "review task arguments are missing")
        require(arguments.get("agent_type") == "code-review",
                "review dispatch role is unsupported")
        prompt = arguments.get("prompt")
        require(isinstance(prompt, str) and prompt.strip(), "review task prompt is missing")
        self.prompt = prompt
        starts = [(session, event) for session, event in self.events
                  if session == self.root_session_id
                  and event.get("type") == "subagent.started"
                  and event.get("data", {}).get("toolCallId") == self.dispatch_id]
        require(len(starts) == 1, "review task identity is missing or duplicated")
        started = starts[0][1]
        self.started_at = started["timestamp"]
        require(timestamp(dispatch["timestamp"]) <= timestamp(started["timestamp"]),
                "reviewer started before the assigned task dispatch")
        self.reviewer = identifier(started.get("agentId"), NAME_PATTERN, "reviewer identity")
        self.interaction = identifier(started["data"].get("interactionId"),
                                      NAME_PATTERN, "review interaction")
        require(started["data"].get("agentType") == "code-review",
                "review task role is unsupported")
        completions = [(session, event) for session, event in self.events
                       if session == self.root_session_id
                       and event.get("type") == "subagent.completed"
                       and event.get("agentId") == self.reviewer
                       and event.get("data", {}).get("toolCallId") == self.dispatch_id]
        require(len(completions) <= 1, "review task completion is duplicated")
        if completions:
            self.completed_at = timestamp(completions[0][1].get("timestamp"))
            require(timestamp(self.started_at) <= self.completed_at,
                    "review task completion predates its assigned start")
        received = [(session, event) for session, event in self.events
                    if event.get("agentId") == self.reviewer
                    and event.get("type") == "user.message"
                    and event.get("data", {}).get("source") == "agent-" + self.root_session_id
                    and event.get("data", {}).get("interactionId") == self.interaction
                    and isinstance(event.get("data", {}).get("transformedContent"), str)
                    and prompt in event["data"]["transformedContent"]
                    and timestamp(self.started_at) <= timestamp(event.get("timestamp"))
                    and (self.completed_at is None
                         or timestamp(event.get("timestamp")) <= self.completed_at)]
        require(len(received) == 1, "original reviewer instructions are missing or repeated")
        self.reviewer_session_id = identifier(
            received[0][0], NAME_PATTERN, "reviewer session")
        require(self.reviewer_session_id == self.root_session_id,
                "reviewer receipt must be in the root session; child session provenance is unsupported")
        received_prompt = received[0][1]["data"].get("transformedContent")
        require(_matches_instruction_receipt(received_prompt, prompt),
                "received review instructions differ from the dispatched prompt")
        self.received_prompt = received_prompt
        self.received_at = timestamp(received[0][1].get("timestamp"))
        require(timestamp(started["timestamp"]) <= timestamp(received[0][1]["timestamp"]),
                "reviewer instructions predate the assigned task")
        require(prompt == expected.get("instructions"),
                "review instructions differ from the assigned candidate, scope and task")
        require(expected.get("owner") == self.reviewer,
                "observed reviewer identity differs from the coordinator assignment")
        self.assignment_event_keys = frozenset(
            _cli_event_key(record) for record in (dispatches[0], starts[0], received[0]))
        return self.dispatch_id

    def _review_activity_records(self):
        records = [(session, event) for session, event in self.events
                   if session == self.root_session_id and isinstance(event, dict)]
        return [(session, event) for session, event in records
                if event.get("agentId") == self.reviewer]

    def read_terminal(self, task):
        require(task == self.dispatch_id, "review task identity differs from its dispatch")
        dispatch = [event for session, event in self.events
                    if session == self.root_session_id
                    and event.get("type") == "tool.execution_start"
                    and event.get("data", {}).get("toolCallId") == task]
        starts = [event for session, event in self.events
                  if session == self.root_session_id
                  and event.get("type") == "subagent.started"
                  and event.get("data", {}).get("toolCallId") == task]
        require(len(dispatch) == len(starts) == 1
                and dispatch[0].get("data", {}).get("toolName") == "task"
                and starts[0].get("data", {}).get("agentType") == "code-review"
                and starts[0].get("agentId") == self.assigned_owner,
                "review dispatch and reviewer start are missing or contradictory")
        reviewer = identifier(starts[0].get("agentId"), NAME_PATTERN, "reviewer identity")
        interaction = identifier(starts[0]["data"].get("interactionId"),
                                 NAME_PATTERN, "review interaction")
        started_at = starts[0].get("timestamp")
        completion = [event for session, event in self.events
                      if session == self.root_session_id
                      and event.get("type") == "subagent.completed"
                      and (event.get("agentId") == reviewer
                           or isinstance(event.get("data"), dict)
                           and event["data"].get("toolCallId") == self.dispatch_id)]
        require(len(completion) == 1, "reviewer completion event is missing")
        require(completion[0].get("agentId") == reviewer
                and isinstance(completion[0].get("data"), dict)
                and completion[0]["data"].get("toolCallId") == self.dispatch_id,
                "reviewer completion identity is contradictory")
        require(completion[0]["data"].get("interactionId") in (None, interaction),
                "reviewer completion interaction is contradictory")
        completed_at = completion[0].get("timestamp")
        require(timestamp(dispatch[0].get("timestamp")) <= timestamp(started_at)
                <= timestamp(completed_at), "review task chronology is invalid")
        return SimpleNamespace(
            task=self.dispatch_id, owner=reviewer, role="code-review",
            head=self.assigned_candidate, subjects=self.assigned_subjects,
            completed=True, started_at=started_at, completed_at=completed_at,
            interaction_id=interaction, cli_events=self.events,
        )

    def _validate_dispatch_receipt(self):
        root_completions = [event for session, event in self.events
                            if session == self.root_session_id
                            and event.get("type") == "tool.execution_complete"
                            and event.get("data", {}).get("toolCallId") == self.dispatch_id]
        require(len(root_completions) == 1
                and root_completions[0]["data"].get("success") is True
                and root_completions[0].get("agentId") == self.dispatch_agent
                and timestamp(self.dispatch_started_at)
                <= timestamp(root_completions[0]["timestamp"]),
                "task dispatch completion is missing or failed")
        return self.root_session_id, root_completions[0]

    def read(self, task):
        terminal = self.read_terminal(task)
        require(self.assignment_event_keys is not None, "review assignment was not validated")
        missing = set(self.assignment_event_keys)
        for session, event in self.events:
            if session != self.root_session_id or not isinstance(event, dict):
                continue
            data = event.get("data")
            if (event.get("agentId") != self.reviewer
                    and not (isinstance(data, dict)
                             and data.get("toolCallId") == self.dispatch_id)):
                continue
            missing.discard(_cli_event_key((session, event)))
            if not missing:
                break
        require(not missing, "review assignment records changed after validation")
        dispatch_receipt = self._validate_dispatch_receipt()
        child = self._review_activity_records()
        self.validated_event_keys = validate_reviewer_activity(
            child, owner=self.reviewer, dispatch=self.dispatch_id,
            interaction=self.interaction, started_at=self.started_at,
            completed_at=terminal.completed_at) | self.assignment_event_keys | {_cli_event_key(dispatch_receipt)}
        self.validated_event_sessions = frozenset(
            session for session, event in child if is_review_activity(event))
        messages = [record for record in child if record[1].get("type") == "user.message"]
        require(len(messages) == 1 and _cli_event_key(messages[0]) in self.assignment_event_keys,
                "review received additional or changed instructions")
        events = [event for _, event in child]
        commentary = []
        for event in events:
            data = event.get("data", {})
            if event.get("type") == "assistant.message" and data.get("phase") != "final_answer":
                content = data.get("content")
                if content is not None:
                    require(isinstance(content, str), "reviewer commentary is malformed")
                    commentary.append(content)
        require(sum(len(content.encode("utf-8")) for content in commentary) <= MAX_REQUEST_BYTES,
                "reviewer commentary exceeds its bound")
        finals = [event for event in events
                  if event.get("type") == "assistant.message"
                  and event.get("data", {}).get("interactionId") == self.interaction
                  and event.get("data", {}).get("phase") == "final_answer"]
        require(len(finals) == 1
                and timestamp(self.received_at.isoformat().replace("+00:00", "Z"))
                <= timestamp(finals[0].get("timestamp")) < timestamp(terminal.completed_at),
                "reviewer final report is missing or outside the completed turn")
        report = finals[0].get("data", {}).get("content")
        require(isinstance(report, str) and bool(report.strip())
                and len(report.encode("utf-8")) <= MAX_REQUEST_BYTES,
                "reviewer report is missing or exceeds its bound")
        starts = {}
        results = {}
        actions = set()
        unverified_shell_commands = []
        unknown_file_scopes = []
        for event in events:
            data = event.get("data", {})
            if event.get("type") == "tool.execution_start":
                call_id = identifier(data.get("toolCallId"), NAME_PATTERN, "review tool identity")
                require(call_id not in starts, "duplicate reviewer tool call")
                _review_tool_start(
                    data, checkout=self.checkout,
                    assigned_paths={target["tool_path"] for target in self.required_reads.values()})
                starts[call_id] = event
                actions.add(data["toolName"])
                if data["toolName"] == "bash":
                    unverified_shell_commands.append((call_id, data["arguments"]["command"]))
                    unknown_file_scopes.append(call_id)
                elif data["toolName"] == "rg":
                    unknown_file_scopes.append(call_id)
            elif event.get("type") == "tool.execution_complete":
                call_id = data.get("toolCallId")
                require(call_id not in results and data.get("success") is True,
                        "reviewer tool completion is failed or contradictory")
                results[call_id] = event
        require(set(starts) == set(results), "reviewer tool completion is missing or unbound")
        require(sum(len(command.encode("utf-8")) for _, command in unverified_shell_commands)
                <= MAX_REQUEST_BYTES, "unverified shell observations exceed their bound")
        changes = {change.path: change for change in candidate_tree_changes(self.candidate_reader)}
        require(bool(changes), "candidate diff is empty")
        reads = {}
        diff_outputs = []
        viewed_paths = set()
        targets_by_path = {target["tool_path"]: key[0]
                           for key, target in self.required_reads.items()}

        for call_id, start in starts.items():
            end = results[call_id]
            require(timestamp(self.received_at.isoformat().replace("+00:00", "Z"))
                    <= timestamp(start["timestamp"]) <= timestamp(end["timestamp"])
                    < timestamp(finals[0]["timestamp"]),
                    "reviewer operation chronology is invalid")
            data, output = start["data"], end["data"].get("result", {})
            require(isinstance(output, dict), "reviewer tool result is malformed")
            content = output.get("content")
            if data["toolName"] in {"view", "bash"}:
                diff_outputs.append(content)
            if data["toolName"] == "view":
                path = data["arguments"].get("path")
                if path in targets_by_path:
                    viewed_paths.add(targets_by_path[path])
                else:
                    viewed_paths.add(PurePosixPath(path).relative_to(self.checkout).as_posix())
                if not isinstance(content, str):
                    continue
                for key, target in self.required_reads.items():
                    if path != target["tool_path"]:
                        continue
                    require(key not in reads, "duplicate candidate blob observation")
                    try:
                        blob = (content.encode("utf-8") if target["encoding"] == "utf-8"
                                else base64.b64decode(content, validate=True))
                    except (ValueError, binascii.Error) as error:
                        raise ReviewError("invalid candidate blob observation") from error
                    if target["encoding"] == "base64":
                        require(base64.b64encode(blob).decode("ascii") == content,
                                "candidate blob observation is not canonical base64")
                    require(blob == target["content"], "candidate blob observation changed")
                    reads[key] = target["summary"]
        limitation = None
        try:
            covered = _observed_diff_paths(self.candidate_reader, changes, diff_outputs)
        except DiffCoverageLimit as error:
            covered = set()
            limitation = str(error)
        paths = {path for path, _ in reads} | covered | viewed_paths
        require(len(paths) <= MAX_REVIEW_FILES and len(paths) <= self.requested_max_files,
                "review file budget exceeded")
        duration = (timestamp(terminal.completed_at) - timestamp(terminal.started_at)).total_seconds()
        require(0 <= duration <= self.requested_duration, "review task exceeded its duration bound")
        binding = candidate_tree_binding(self.candidate_reader)
        coverage = CandidateDiffCoverage(
            binding.resolved_root, binding.base, binding.head,
            tuple(changes[path] for path in sorted(covered)))
        self.result = SimpleNamespace(
            task=self.dispatch_id, owner=self.reviewer, role="code-review",
            head=binding.head, subjects=self.assigned_subjects, completed=True,
            actions=tuple(sorted(actions)), files=len(paths), findings=(),
            started_at=terminal.started_at, completed_at=terminal.completed_at,
            interaction_id=self.interaction, instructions=self.prompt,
            logical_closed=False, candidate_reads=tuple(reads[key] for key in sorted(reads)),
            candidate_diff=coverage, report=report, reviewer_commentary=tuple(commentary),
            unverified_shell_commands=tuple(unverified_shell_commands),
            observed_paths=tuple(sorted(paths)), unknown_file_scopes=tuple(unknown_file_scopes),
            diff_coverage_limitation=limitation,
            cli_events=self.events)
        return self.result

    def _scope(self):
        require(isinstance(self.received_prompt, str), "bound reviewer instructions are missing")
        return self.assigned_subjects


class ReviewSession:
    """Adapter around the coordinator's existing task/tool calls, not a backend.

    runtime.start/read/stop are coordinator adapters over the actual CLI task
    observations.
    They are supplied by trusted orchestration code, never by request JSON.
    There is no polling: finish is called after the task-completion event.
    Coordinator-authored work can have one actual coordinator/implementer.
    The reviewer must still be independent of both roles.
    """

    def __init__(self, coordinator: str, implementer: str, scope: frozenset[str],
                 head: str, *, identity=None, owners=None, clock=time.monotonic, readers=None):
        require(all(isinstance(owner, str) and bool(owner.strip())
                    for owner in (coordinator, implementer)),
                "invalid coordinator or implementer identity")
        sha(head)
        require(isinstance(scope, (set, frozenset)) and 0 < len(scope) <= MAX_SUBJECTS
                and all(isinstance(item, str) and bool(item.strip()) for item in scope),
                "invalid accepted review scope")
        for item in scope:
            identifier(item, SCOPE_PATTERN, "review subject")
        if identity is not None:
            require(isinstance(identity, tuple) and len(identity) == 3,
                    "invalid frozen PR identity")
            identifier(identity[0], r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", "repository")
            require(type(identity[1]) is int and identity[1] > 0, "invalid PR identity")
            sha(identity[2])
        self.coordinator = coordinator
        self.implementer = implementer
        self.scope = frozenset(scope)
        self.head = head
        self.identity = identity
        self.owners = owners
        self.clock = clock
        self.owner = None
        self.instructions = None
        self.readers = dict(readers or {})
        require(set(self.readers) <= READ_ACTIONS, "unapproved reviewer tool binding")
        self.lease = None
        self.report = None
        self.local_findings: dict[str, Finding] = {}
        self.local_triage: dict[str, tuple[bool, str]] = {}
        self.triaged_report = None
        self.reviewer_statement_violation = False
        self.shell_operation_violation = False
        self.file_budget_violation = False
        self.rounds = RoundState()
        self.accepted: dict[str, Finding] = {}
        self.attempted_candidate_paths: set[str] = set()
        self.candidate_reads: dict[tuple[str, str], CandidateReadSummary] = {}
        self.candidate_binding: CandidateBinding | None = None
        self.task: str | None = None
        self.dispatch_namespace: str | None = None
        self.assignment_event_keys = None
        self.assignment_received_at = None
        self.cli_lifecycle = None
        self.cli_lifecycle_conflict = False
        self.cli_activity_violation = None
        self.observed_cli_activity = {}
        self.observed_cli_ids = {}
        self._ownership_key = object()
        self.begin_failed = False
        self.cli_runtime = None

    def _observe_cli_lifecycle(self, events, task):
        observed = {}
        for record in events:
            if not isinstance(record, (tuple, list)) or len(record) != 2:
                continue
            event_session, event = record
            if (event_session != self.dispatch_namespace or not isinstance(event, dict)
                    or event.get("type") not in {"tool.execution_start", "subagent.started"}
                    or not isinstance(event.get("data"), dict)
                    or event["data"].get("toolCallId") != task):
                continue
            kind = event["type"]
            try:
                event_key = _cli_event_key((event_session, event))
            except ReviewError:
                self.cli_lifecycle_conflict = True
                raise
            if kind in observed and kind not in self.cli_lifecycle:
                self.cli_lifecycle_conflict = True
            if kind in self.cli_lifecycle and self.cli_lifecycle[kind] != event_key:
                self.cli_activity_violation = (
                    self.cli_activity_violation or
                    "observed reviewer assignment changed")
            self._observe_cli_identity(record, retain=True)
            observed[kind] = event_key
        if not self.cli_lifecycle_conflict:
            for kind, event_key in observed.items():
                self.cli_lifecycle.setdefault(kind, event_key)
        return observed

    def _observe_cli_identity(self, record, *, retain):
        session, event = record
        event_id = event.get("id")
        if event_id is None:
            return
        if not isinstance(event_id, str) or not event_id:
            if retain:
                self.cli_activity_violation = (
                    self.cli_activity_violation or "observed malformed CLI event identity")
            return
        identity = hashlib.sha256(json.dumps(
            (session, event_id), ensure_ascii=True, separators=(",", ":")
        ).encode("ascii")).digest()
        previous = self.observed_cli_ids.get(identity)
        if previous is None and not retain:
            return
        try:
            event_key = _cli_event_key(record)
        except ReviewError:
            self.cli_activity_violation = (
                self.cli_activity_violation or "observed malformed reviewer operation")
            return
        if previous is not None and previous != event_key:
            self.cli_activity_violation = (
                self.cli_activity_violation or "observed CLI event identity changed")
        elif previous is None:
            if len(self.observed_cli_ids) >= MAX_REQUEST_BYTES // 32:
                self.cli_activity_violation = (
                    self.cli_activity_violation or "observed reviewer operation budget exceeded")
            else:
                self.observed_cli_ids[identity] = event_key

    def _candidate_reader(self):
        reader = self.readers.get("read-candidate")
        if reader is None or getattr(reader, "review_candidate_reader", False) is not True:
            return None
        preview = getattr(reader, "preview", None)
        describe = getattr(reader, "describe", None)
        require(callable(preview), "trusted candidate reader preview is unavailable")
        require(callable(describe), "trusted candidate reader description is unavailable")
        source = field_value(reader, "candidate_binding")
        binding = (validate_candidate_binding(source, "trusted candidate reader binding")
                   if source is not _MISSING else CandidateBinding(
                       resolve_existing_repo_root(getattr(reader, "root", None),
                                                 "trusted candidate reader root"),
                       sha(getattr(reader, "base", None)),
                       sha(getattr(reader, "head", None)),
                   ))
        if self.candidate_binding is not None:
            require(binding == self.candidate_binding,
                    "trusted candidate reader root/base/head changed after review start")
        tree_binding = candidate_tree_binding(reader)
        if self.candidate_binding is not None:
            require(tree_binding == self.candidate_binding,
                    "trusted candidate reader immutable Git tree binding changed after review start")
        require(binding == tree_binding,
                "trusted candidate reader binding differs from immutable Git tree binding")
        return reader, preview, describe, binding

    def begin(self, runtime, owner: str, *, duration=1200, max_files=MAX_REVIEW_FILES):
        require(self.lease is None, "duplicate or overlapping reviewer ownership")
        require(isinstance(owner, str) and bool(owner.strip())
                and owner not in {self.coordinator, self.implementer},
                "reviewer ownership overlaps")
        self.owner = owner
        self.dispatch_namespace = getattr(runtime, "root_session_id", None)
        if self.dispatch_namespace is not None:
            identifier(self.dispatch_namespace, NAME_PATTERN, "coordinator session")
        require(type(duration) is int and 0 < duration <= MAX_REVIEW_SECONDS
                and type(max_files) is int and 0 < max_files <= MAX_REVIEW_FILES,
                "invalid review bounds")
        reserved = False
        dispatched = False
        try:
            if self.owners is not None:
                if isinstance(runtime, CliReviewRuntime):
                    self.owners.validate_closed_events(runtime.events)
                try:
                    self.owners.reserve(self)
                except ReviewError:
                    if isinstance(runtime, CliReviewRuntime) and self.owners.retain_rejected_start(self, runtime):
                        reserved = True
                        dispatched = True
                        runtime.assigned_owner = owner
                        runtime.assigned_candidate = self.head
                        runtime.assigned_subjects = tuple(sorted(self.scope))
                        self.owners.validate_closed_events(runtime.events)
                    raise
                reserved = True
            if isinstance(runtime, CliReviewRuntime):
                self.cli_runtime = runtime
                if self.owners is not None:
                    self.owners.bind_dispatch(self, runtime.dispatch_id)
                runtime.assigned_owner = owner
                runtime.assigned_candidate = self.head
                runtime.assigned_subjects = tuple(sorted(self.scope))
                dispatched = True
                self.cli_lifecycle = {}
                self._observe_cli_lifecycle(runtime.events, runtime.dispatch_id)
                if self.owners is not None:
                    self.owners.validate_closed_events(runtime.events)
            candidate_reader = self._candidate_reader()
            self.candidate_binding = None
            if candidate_reader is not None:
                _, _, _, binding = candidate_reader
                require(binding.head == self.head,
                        "trusted candidate reader head differs from the active review")
                if self.identity is not None:
                    require(binding.base == self.identity[2],
                            "trusted candidate reader base differs from the frozen review identity")
                self.candidate_binding = binding
            assigned_reads = json.dumps(
                [[path, side, target["tool_path"], target["encoding"]]
                 for (path, side), target in sorted(runtime.required_reads.items())]
                if isinstance(runtime, CliReviewRuntime) else [],
                ensure_ascii=True, separators=(",", ":"))
            if isinstance(runtime, CliReviewRuntime):
                require(candidate_reader is not None
                        and candidate_tree_binding(runtime.candidate_reader) == binding
                        and runtime.checkout == binding.resolved_root,
                        "review runtime candidate binding differs from the assigned reader")
            instructions = _review_instructions(
                self.head, self.scope, assigned_reads,
                base=None if candidate_reader is None else binding.base,
                checkout=getattr(runtime, "checkout", None))
            self.instructions = instructions
            dispatched = True
            try:
                task = runtime.start(
                    role="code-review", owner=owner, candidate=self.head,
                    subjects=tuple(sorted(self.scope)),
                    instructions=instructions,
                    duration=duration, max_files=max_files, max_findings=MAX_FINDINGS,
                )
            except ReviewNotDispatched:
                if not isinstance(runtime, CliReviewRuntime):
                    dispatched = False
                raise
            require(isinstance(task, str) and bool(task.strip()),
                    "runtime task identity must be a nonblank string")
            if isinstance(runtime, CliReviewRuntime):
                self.assignment_event_keys = runtime.assignment_event_keys
                self.assignment_received_at = runtime.received_at
                for record in runtime.events:
                    event_session, event = record
                    if (event_session == self.dispatch_namespace
                            and event.get("type") == "user.message"
                            and event.get("agentId") == owner
                            and event.get("data", {}).get("interactionId") == runtime.interaction):
                        self._observe_cli_identity(record, retain=True)
            if self.owners is not None:
                self.owners.bind_dispatch(self, task)
                if isinstance(runtime, CliReviewRuntime):
                    self.owners.record_for(self).dispatch_started_at = timestamp(
                        runtime.dispatch_started_at)
        except Exception:
            if reserved and not dispatched:
                self.owners.release_before_dispatch(self)
            if dispatched:
                self.begin_failed = True
                if isinstance(runtime, CliReviewRuntime):
                    started = self.clock()
                    self.task = runtime.dispatch_id
                    self.lease = ReviewLease(runtime.dispatch_id, owner, self.head, self.scope,
                                             started, started + duration, max_files)
                    if self.cli_lifecycle is None:
                        self.cli_lifecycle = {}
                        self._observe_cli_lifecycle(runtime.events, runtime.dispatch_id)
            else:
                self.dispatch_namespace = None
                self.owner = None
                self.instructions = None
            raise
        started = self.clock()
        self.lease = ReviewLease(task, owner, self.head, self.scope,
                                 started, started + duration, max_files)
        self.task = task
        if isinstance(runtime, CliReviewRuntime):
            try:
                self.observe_cli_events(runtime.events)
            except ReviewError:
                self.begin_failed = True
                raise
        return task

    def read_action(self, action: str, *args, **kwargs):
        require(isinstance(action, str) and action in READ_ACTIONS, "reviewer action is prohibited")
        require(self.lease is not None and not self.lease.finished
                and self.clock() <= self.lease.deadline, "review lease is not active")
        require(action in self.readers, "reviewer tool is not bound")
        reader = self.readers[action]
        if action != "read-candidate":
            return reader(*args, **kwargs)
        candidate_reader = self._candidate_reader()
        if candidate_reader is None:
            return reader(*args, **kwargs)
        _, preview, describe, binding = candidate_reader
        require(binding.head == self.head,
                "trusted candidate reader head differs from the active review")
        if self.identity is not None:
            require(binding.base == self.identity[2],
                    "trusted candidate reader base differs from the frozen review identity")
        request = validate_candidate_read_request(
            preview(*args, **kwargs), base_sha=binding.base, head_sha=binding.head)
        require(request.path in self.attempted_candidate_paths
                or len(self.attempted_candidate_paths) < self.lease.max_files,
                "review file budget exceeded")
        self.attempted_candidate_paths.add(request.path)
        expected = validate_candidate_read_summary(
            describe(*args, **kwargs), base_sha=binding.base, head_sha=binding.head)
        observed = validate_candidate_read(
            reader(*args, **kwargs), base_sha=binding.base, head_sha=binding.head)
        require((observed.path, observed.side, observed.revision)
                == (request.path, request.side, request.revision),
                "candidate read result differs from the requested path or side")
        key = (observed.path, observed.side)
        summary = observed.summary()
        require(summary == expected, "candidate read result differs from the immutable selected object")
        require(key not in self.candidate_reads or self.candidate_reads[key] == summary,
                "candidate read result changed across duplicate observations")
        self.candidate_reads[key] = summary
        return observed

    def _read_task(self, runtime, *, terminal=False):
        lease = self.lease
        require(lease is not None and not lease.finished, "no active review task")
        require(terminal or not self.begin_failed,
                "failed review start may only be retired without admission")
        require(getattr(runtime, "root_session_id", None) == self.dispatch_namespace,
                "review runtime root session differs from the assigned task")
        if self.cli_lifecycle is not None:
            require(isinstance(runtime, CliReviewRuntime),
                    "review runtime no longer supplies the assigned CLI observations")
        if isinstance(runtime, CliReviewRuntime):
            if not terminal:
                self.observe_cli_events(runtime.events)
            for record in runtime.events:
                if (isinstance(record, (tuple, list)) and len(record) == 2
                        and record[0] == self.dispatch_namespace and isinstance(record[1], dict)):
                    self._observe_cli_identity(record, retain=False)
            if self.owners is not None:
                self.owners.validate_closed_events(
                    runtime.events, snapshot_namespace=runtime.root_session_id, snapshot_owner=self)
            require(terminal or self.cli_activity_violation is None,
                    self.cli_activity_violation or "review activity was invalidated")
            if self.cli_lifecycle is not None:
                lifecycle = self._observe_cli_lifecycle(runtime.events, lease.task)
                require(not self.cli_lifecycle_conflict
                        and all(lifecycle.get(kind) == event_key
                                for kind, event_key in self.cli_lifecycle.items()),
                        "review assignment records changed before terminal retirement")
                if not terminal:
                    activity = {}
                    for record in runtime.events:
                        if (isinstance(record, (tuple, list)) and len(record) == 2
                                and record[0] == self.dispatch_namespace
                                and isinstance(record[1], dict)
                                and is_review_observation(record[1], lease.owner, lease.task)):
                            event_key = _cli_event_key(record)
                            if event_key in self.observed_cli_activity:
                                activity[event_key] = activity.get(event_key, 0) + 1
                    require(all(activity.get(key, 0) >= count
                                for key, count in self.observed_cli_activity.items()),
                            "observed reviewer activity is missing from terminal snapshot")
            observed = runtime.read_terminal(lease.task)
            require(observed.task == lease.task and observed.owner == lease.owner
                    and observed.role == "code-review" and observed.head == lease.head
                    and frozenset(observed.subjects) == lease.scope and observed.completed is True,
                    "wrong or stale runtime task observation")
            if self.assignment_event_keys is not None:
                lifecycle = frozenset(
                    _cli_event_key((event_session, event))
                    for event_session, event in runtime.events
                    if event_session == self.dispatch_namespace
                    and event.get("type") in {"tool.execution_start", "subagent.started"}
                    and event.get("data", {}).get("toolCallId") == lease.task)
                require(len(lifecycle) == 2 and lifecycle <= self.assignment_event_keys,
                        "review assignment records changed before terminal retirement")
                require(self.assignment_received_at is not None
                        and self.assignment_received_at <= timestamp(observed.completed_at),
                        "review completion predates the assigned instructions")
            if self.owners is not None:
                self.owners.observe_terminal(self, observed.started_at, observed.completed_at)
            duration = (timestamp(observed.completed_at)
                        - timestamp(observed.started_at)).total_seconds()
            if not terminal and (self.clock() > lease.deadline
                                 or duration > lease.deadline - lease.started):
                self._retire(observed, "timed-out")
                raise ReviewError("review exceeded duration bound")
        if isinstance(runtime, CliReviewRuntime) and not terminal:
            require(self.candidate_binding is not None
                    and candidate_tree_binding(runtime.candidate_reader) == self.candidate_binding
                    and runtime.checkout == self.candidate_binding.resolved_root,
                    "review runtime candidate binding differs from the assigned reader")
        if isinstance(runtime, CliReviewRuntime) and terminal:
            result = observed
        else:
            reader = getattr(runtime, "read_terminal", None) if terminal else None
            result = reader(lease.task) if callable(reader) else runtime.read(lease.task)
        if isinstance(runtime, CliReviewRuntime) and not terminal:
            require(self.assignment_event_keys is not None
                    and runtime.assignment_event_keys == self.assignment_event_keys,
                    "review assignment differs from the original validated records")
        if self.owners is not None and hasattr(result, "cli_events"):
            self.owners.validate_closed_events(
                result.cli_events, snapshot_namespace=self.dispatch_namespace, snapshot_owner=self)
        require(all(hasattr(result, field) for field in (
            "task", "owner", "role", "head", "subjects", "completed")),
            "incomplete runtime review record")
        require(isinstance(result.subjects, (tuple, list, set, frozenset))
                and len(result.subjects) == len(lease.scope)
                and all(isinstance(item, str) for item in result.subjects),
                "invalid runtime review scope")
        require(result.task == lease.task and result.owner == lease.owner
                and result.role == "code-review" and result.head == lease.head
                and frozenset(result.subjects) == lease.scope
                and type(result.completed) is bool, "wrong or stale runtime task observation")
        return result

    def _retire(self, result, outcome, *, admitted_event_keys=(),
                admitted_event_sessions=(), report=None):
        require(result.completed is True, "review turn is incomplete")
        require(timestamp(getattr(result, "started_at", None))
                <= timestamp(getattr(result, "completed_at", None)),
                "review task chronology is invalid")
        if outcome == "completed" and self.clock() > self.lease.deadline:
            outcome = "timed-out"
        if self.owners is not None:
            self.owners.finish(
                self, self.lease.task, self.lease.owner,
                    getattr(result, "interaction_id", None), result.started_at, result.completed_at,
                    self.dispatch_namespace, admitted_event_keys, admitted_event_sessions,
                    report if outcome == "completed" else None)
        self.lease.finished = True
        self.lease.outcome = outcome
        self.cli_runtime = None
        return outcome

    def abort(self, runtime):
        result = self._read_task(runtime, terminal=True)
        if not result.completed:
            stop = getattr(runtime, "stop", None)
            require(callable(stop), "runtime stop capability is unavailable")
            stop(self.lease.task)
            result = self._read_task(runtime, terminal=True)
        return self._retire(result, "aborted")

    def finish(self, runtime) -> _ReviewReport:
        lease = self.lease
        if lease is not None and not lease.finished and self.clock() > lease.deadline:
            result = self._read_task(runtime, terminal=True)
            self._retire(result, "timed-out")
            raise ReviewError("review exceeded duration bound")
        try:
            result = self._read_task(runtime)
        except ReviewError as admission_error:
            if not isinstance(runtime, CliReviewRuntime) or lease is None or lease.finished:
                raise
            try:
                terminal = self._read_task(runtime, terminal=True)
            except ReviewError as terminal_error:
                raise admission_error from terminal_error
            duration = (timestamp(terminal.completed_at)
                        - timestamp(terminal.started_at)).total_seconds()
            if self.clock() > lease.deadline or duration > lease.deadline - lease.started:
                self._retire(terminal, "timed-out")
                raise ReviewError("review exceeded duration bound") from admission_error
            raise
        lease = self.lease
        require(result.completed is True, "review turn is incomplete")
        require(hasattr(result, "started_at") and hasattr(result, "completed_at"),
                "review execution chronology is missing")
        if self.clock() > lease.deadline:
            self._retire(result, "timed-out")
            raise ReviewError("review exceeded duration bound")
        recorded_duration = (timestamp(result.completed_at)
                             - timestamp(result.started_at)).total_seconds()
        if recorded_duration < 0 or recorded_duration > lease.deadline - lease.started:
            self._retire(result, "timed-out")
            raise ReviewError("review exceeded duration bound")
        require(all(hasattr(result, field) for field in (
            "actions", "files", "findings", "instructions",
            "logical_closed", "candidate_reads", "report")),
            "incomplete runtime review record")
        require(isinstance(result.instructions, str)
                and result.instructions == self.instructions,
                "reviewer instruction observation differs from the assignment")
        require(type(result.logical_closed) is bool and result.logical_closed is False,
                "runtime cannot assert coordinator logical closure")
        require(isinstance(result.actions, (tuple, list, set, frozenset))
                and all(isinstance(action, str)
                        and action in ({"view", "skill", "rg", "bash"} if isinstance(runtime, CliReviewRuntime)
                                       else {"view"})
                        for action in result.actions)
                and bool(set(result.actions) & {"view", "bash"})
                and type(result.files) is int and 0 <= result.files <= lease.max_files <= MAX_REVIEW_FILES
                and (result.files > 0 or (isinstance(runtime, CliReviewRuntime)
                                          and bool(result.unknown_file_scopes)))
                and isinstance(result.findings, (tuple, list))
                and len(result.findings) <= MAX_FINDINGS, "review action/budget violation")
        findings = tuple(result.findings)
        for finding in findings:
            require(isinstance(finding, Finding)
                    and all(isinstance(value, str) and bool(value.strip()) for value in (
                        finding.id, finding.subject, finding.family, finding.member,
                        finding.origin, finding.source_path, finding.review_id))
                    and isinstance(finding.detail, str)
                    and len(finding.detail) <= MAX_DETAIL
                    and finding.subject in self.scope
                    and finding.family in FAMILIES and finding.origin == lease.head
                    and finding.review_id == "local:" + str(lease.task),
                    "local finding has wrong task, head or scope")
        unique([finding.id for finding in findings], "local report findings")
        candidate_reader = self._candidate_reader()
        binding = self.candidate_binding if candidate_reader is not None else None
        observed_reads = getattr(result, "candidate_reads", ())
        require(isinstance(observed_reads, (tuple, list)),
                "candidate read observations must be a collection")
        external_reads = {}
        if binding is not None:
            _, _, describe, _ = candidate_reader
            for value in observed_reads:
                summary = validate_candidate_read_summary(
                    value, base_sha=binding.base, head_sha=binding.head)
                expected = validate_candidate_read_summary(
                    describe(summary.path, summary.side),
                    base_sha=binding.base, head_sha=binding.head)
                require(summary == expected,
                        "reviewer candidate read differs from the immutable Git object")
                key = (summary.path, summary.side)
                require(key not in external_reads, "duplicate reviewer candidate read")
                external_reads[key] = summary
        else:
            require(not observed_reads, "candidate reads require a trusted Git-tree binding")
        for key, summary in self.candidate_reads.items():
            require(key not in external_reads or external_reads[key] == summary,
                    "candidate read observations conflict")
            if not isinstance(runtime, CliReviewRuntime):
                external_reads[key] = summary
        if hasattr(result, "cli_events"):
            require(isinstance(result.cli_events, (tuple, list)),
                    "native CLI event observations must be a collection")
            require(isinstance(result.interaction_id, str) and result.interaction_id,
                    "review interaction identity is missing")
            require(all(item.detail.strip() for item in findings),
                    "native review findings require observed detail")
        require(isinstance(result.report, str) and result.report.strip(),
                "review report content is missing")
        diff = getattr(result, "candidate_diff", None)
        if diff is not None:
            require(isinstance(runtime, CliReviewRuntime)
                    and type(diff) is CandidateDiffCoverage
                    and binding is not None
                    and (diff.resolved_root, diff.base, diff.head)
                    == (binding.resolved_root, binding.base, binding.head),
                    "candidate diff lacks the assigned native Git binding")
        report = _ReviewReport(
            str(lease.task), lease.owner, "code-review", lease.head, lease.scope, True,
            frozenset(result.actions), result.files,
            tuple(Finding(item.id, item.subject, item.family, item.member,
                          item.origin, item.source_path, item.review_id, item.detail)
                  for item in findings),
            getattr(result, "started_at", None), getattr(result, "completed_at", None),
            result.instructions, True, result.report,
            None if binding is None else binding.resolved_root,
            None if binding is None else binding.base,
            tuple(external_reads[key] for key in sorted(external_reads)), diff,
            result.reviewer_commentary if isinstance(runtime, CliReviewRuntime) else (),
            result.unverified_shell_commands if isinstance(runtime, CliReviewRuntime) else (),
            result.observed_paths if isinstance(runtime, CliReviewRuntime) else (),
            result.unknown_file_scopes if isinstance(runtime, CliReviewRuntime) else (),
            result.diff_coverage_limitation if isinstance(runtime, CliReviewRuntime) else None)
        cli_events = tuple(getattr(result, "cli_events", ()))
        if isinstance(runtime, CliReviewRuntime):
            admitted_event_keys = runtime.validated_event_keys
            admitted_event_sessions = runtime.validated_event_sessions
        elif hasattr(result, "cli_events"):
            admitted_event_keys = validate_reviewer_activity(
                cli_events, owner=lease.owner, dispatch=lease.task,
                interaction=result.interaction_id, started_at=result.started_at,
                completed_at=result.completed_at)
            admitted_event_sessions = frozenset(
                session for session, event in cli_events
                if isinstance(session, str) and isinstance(event, dict)
                and event.get("agentId") == lease.owner and is_review_activity(event))
        else:
            admitted_event_keys = frozenset()
            admitted_event_sessions = frozenset()
        require(self._retire(
            result, "completed", admitted_event_keys=admitted_event_keys,
            admitted_event_sessions=admitted_event_sessions, report=report) == "completed",
                "review exceeded duration bound")
        if self.owners is not None:
            self.owners.validate_closed_events(
                cli_events, snapshot_namespace=self.dispatch_namespace,
                snapshot_owner=self)
            self.owners.validate_session(self)
        self.report = report
        return report

    def observe_cli_events(self, events, *, complete=False) -> None:
        require(isinstance(events, (tuple, list)), "CLI event observations must be a collection")
        require(type(complete) is bool, "CLI snapshot completeness must be explicit")
        if self.cli_lifecycle is not None and self.lease is not None and not self.lease.finished:
            self._observe_cli_lifecycle(events, self.lease.task)
        if self.cli_lifecycle is not None and self.lease is not None and not self.lease.finished:
            batch_counts = {}
            for record in events:
                if not isinstance(record, (tuple, list)) or len(record) != 2:
                    continue
                event_session, event = record
                if event_session == self.dispatch_namespace and isinstance(event, dict):
                    self._observe_cli_identity(record, retain=False)
                if (event_session != self.dispatch_namespace or not isinstance(event, dict)
                        or not is_review_observation(event, self.lease.owner, self.lease.task)):
                    continue
                self._observe_cli_identity(record, retain=True)
                data = event.get("data")
                kind = event.get("type")
                invalid = not isinstance(data, dict)
                if not invalid and kind == "tool.execution_start":
                    if self.cli_runtime is None:
                        invalid = True
                    else:
                        try:
                            _review_tool_start(
                                data, checkout=self.cli_runtime.checkout,
                                assigned_paths={target["tool_path"]
                                                for target in self.cli_runtime.required_reads.values()})
                        except ReviewError:
                            invalid = True
                if invalid:
                    self.cli_activity_violation = (
                        self.cli_activity_violation or
                        "observed prohibited or malformed reviewer operation")
                else:
                    try:
                        event_key = _cli_event_key(record)
                    except ReviewError:
                        self.cli_activity_violation = (
                            self.cli_activity_violation or "observed malformed reviewer operation")
                    else:
                        event_limit = MAX_REQUEST_BYTES // 32
                        if event_key not in batch_counts and len(batch_counts) >= event_limit:
                            self.cli_activity_violation = (
                                self.cli_activity_violation or
                                "observed reviewer operation budget exceeded")
                            continue
                        batch_counts[event_key] = batch_counts.get(event_key, 0) + 1
                        if batch_counts[event_key] > self.observed_cli_activity.get(event_key, 0):
                            if (len(self.observed_cli_activity) >= event_limit
                                    and event_key not in self.observed_cli_activity):
                                self.cli_activity_violation = (
                                    self.cli_activity_violation or
                                    "observed reviewer operation budget exceeded")
                            else:
                                self.observed_cli_activity[event_key] = batch_counts[event_key]
        if self.owners is not None:
            self.owners.validate_closed_events(
                events, snapshot_namespace=self.dispatch_namespace if complete else None,
                snapshot_owner=self if complete else None)
            self.owners.validate_session(self)
        if self.cli_lifecycle is not None and self.lease is not None and not self.lease.finished:
            require(self.cli_activity_violation is None,
                    self.cli_activity_violation or "review activity was invalidated")

    def triage_local(self, finding_id: str, *, accepted: bool, reason: str) -> None:
        require(self.report is not None and finding_id in self.local_findings
                and finding_id not in self.local_triage, "unknown or duplicate local finding triage")
        require(type(accepted) is bool and isinstance(reason, str) and bool(reason.strip()),
                "local finding triage requires a decision and reason")
        if accepted:
            self.accept(self.local_findings[finding_id])
        else:
            require(finding_id not in self.accepted, "rejected local finding was accepted")
        self.local_triage[finding_id] = accepted, reason

    def triage_report(self, report: _ReviewReport, findings: tuple[Finding, ...], *,
                      contradictory_statements: tuple[str, ...] = (),
                      shell_assessments: tuple[tuple[str, str], ...] = (),
                      file_scope_assessments: tuple[tuple[str, tuple[str, ...]], ...] = ()) -> None:
        """Bind the coordinator's complete assessment to the observed report and commentary."""
        require(type(report) is _ReviewReport and report is self.report,
                "report triage has the wrong candidate or report")
        shell_ids = {call_id for call_id, _ in report.unverified_shell_commands}
        if isinstance(shell_assessments, (tuple, list)):
            self.shell_operation_violation = self.shell_operation_violation or any(
                isinstance(item, (tuple, list)) and len(item) == 2
                and isinstance(item[0], str) and isinstance(item[1], str)
                and item[0] in shell_ids and item[1] in {"prohibited", "ambiguous"}
                for item in shell_assessments)
        sources = (report.content, *report.reviewer_commentary)
        observed = tuple(
            isinstance(item, str) and bool(item.strip())
            and any(item in source for source in sources)
            for item in contradictory_statements) if isinstance(contradictory_statements, (tuple, list)) else ()
        self.reviewer_statement_violation = self.reviewer_statement_violation or any(observed)
        scope_ids = set(report.unknown_file_scopes)
        if report.candidate_diff is not None and isinstance(file_scope_assessments, (tuple, list)):
            assessed_paths = set(report.observed_paths)
            for item in file_scope_assessments:
                if (not isinstance(item, (tuple, list)) or len(item) != 2
                        or not isinstance(item[0], str) or item[0] not in scope_ids
                        or not isinstance(item[1], (tuple, list))):
                    continue
                for path in item[1]:
                    try:
                        assessed_paths.add(repo_path(path, "assessed review path"))
                    except ReviewError:
                        continue
            self.file_budget_violation = (
                self.file_budget_violation or len(assessed_paths) > self.lease.max_files)
        require(not self.shell_operation_violation, "reviewer shell operation is prohibited or ambiguous")
        require(not self.reviewer_statement_violation, "reviewer statement contradicts the assignment")
        require(not self.file_budget_violation, "review file budget exceeded")
        require(isinstance(shell_assessments, tuple)
                and all(isinstance(item, tuple) and len(item) == 2
                        and all(isinstance(value, str) for value in item)
                        for item in shell_assessments), "invalid shell assessment")
        require(len(shell_assessments) == len(shell_ids)
                and {call_id for call_id, _ in shell_assessments} == shell_ids
                and all(decision == "read-only" for _, decision in shell_assessments),
                "complete shell assessment is required")
        require(isinstance(file_scope_assessments, tuple)
                and all(isinstance(item, tuple) and len(item) == 2
                        and isinstance(item[0], str) and isinstance(item[1], tuple)
                        and all(isinstance(path, str) for path in item[1])
                        for item in file_scope_assessments),
                "invalid file scope assessment")
        require(len(file_scope_assessments) == len(scope_ids)
                and {call_id for call_id, _ in file_scope_assessments} == scope_ids,
                "complete file scope assessment is required")
        assessed_paths = set(report.observed_paths)
        for _, paths in file_scope_assessments:
            assessed_paths.update(repo_path(path, "assessed review path") for path in paths)
        if report.candidate_diff is not None:
            self.file_budget_violation = (
                self.file_budget_violation or len(assessed_paths) > self.lease.max_files)
            require(not self.file_budget_violation and bool(assessed_paths),
                    "review file budget exceeded")
        require(isinstance(contradictory_statements, tuple), "invalid contradictory statements")
        require(all(observed), "contradictory statement was not observed")
        require(report.head == self.head, "report triage has the wrong candidate or report")
        require(self.triaged_report is None, "report has already been triaged")
        require(isinstance(findings, tuple) and len(findings) <= MAX_FINDINGS,
                "invalid coordinator findings")
        require(all(isinstance(item, Finding) for item in findings),
                "invalid coordinator finding")
        unique([item.id for item in findings], "local report findings")
        coverage = candidate_coverage(report)
        reader = self._candidate_reader()
        base_entries = reader[0].base_tree.entries if reader else {}
        head_entries = reader[0].head_tree.entries if reader else {}
        reads = {(item.path, item.side) for item in coverage.reads} if coverage else set()
        paths = {
            path for path, side in reads
            if (side == "base" and path not in head_entries)
            or (side == "head" and (
                path not in base_entries or base_entries[path] == head_entries.get(path)
                or (path, "base") in reads))
        }
        if coverage and coverage.diff:
            paths.update(item.path for item in coverage.diff.changes)
        for item in findings:
            identifier(item.id, NAME_PATTERN, "finding ID")
            identifier(item.subject, SCOPE_PATTERN, "finding subject")
            identifier(item.family, NAME_PATTERN, "finding family")
            identifier(item.member, NAME_PATTERN, "finding member")
            repo_path(item.source_path, "finding source path")
            require(item.subject in self.scope and item.family in FAMILIES
                    and ":" in item.member
                    and item.member.split(":", 1)[0] in FAMILIES[item.family]
                    and item.origin == report.head and item.review_id == "local:" + report.task
                    and item.source_path in paths and isinstance(item.detail, str)
                    and bool(item.detail.strip()) and len(item.detail) <= MAX_DETAIL,
                    "finding does not bind to the observed report and candidate")
        self.local_findings = {item.id: item for item in findings}
        self.triaged_report = report

    def validate_local_triage(self) -> None:
        require(not self.reviewer_statement_violation, "reviewer statement contradicts the assignment")
        require(not self.shell_operation_violation, "reviewer shell operation is prohibited or ambiguous")
        require(not self.file_budget_violation, "review file budget exceeded")
        if self.report is not None:
            require(self.triaged_report is self.report,
                    "complete coordinator triage of the actual report is required")
        require(set(self.local_triage) == set(self.local_findings),
                "local report findings require complete triage")
        for finding_id, finding in self.local_findings.items():
            accepted, reason = self.local_triage[finding_id]
            require(type(accepted) is bool and isinstance(reason, str) and bool(reason.strip()),
                    "local finding triage requires a decision and reason")
            require(self.accepted.get(finding_id) == finding if accepted
                    else finding_id not in self.accepted,
                    "local finding triage differs from accepted sibling sweep")

    def advance(self, observed_head: str) -> None:
        """Preserve existing work without clearing a review or architecture hold."""
        require(self.lease is None or self.lease.finished,
                "cannot advance head during an active review lease")
        self.head = sha(observed_head)

    def accept(self, finding: Finding) -> None:
        require(finding.id not in self.accepted, "duplicate accepted finding")
        require(not any(item.fact.id == finding.review_id and item.outcome == "failed"
                        for item in self.rounds.events),
                "failed review has accepted findings")
        require(finding.subject in self.scope and finding.family in FAMILIES,
                "finding is outside accepted scope")
        sha(finding.origin)
        self.accepted[finding.id] = finding

    def triage(self, decision: Triage) -> None:
        if decision.outcome == "failed":
            require(not any(item.review_id == decision.fact.id for item in self.accepted.values()),
                    "failed review has accepted findings")
        for finding in decision.findings:
            require(finding.subject in self.scope and finding.family in FAMILIES,
                    "finding is outside accepted scope")
            require(finding.id not in self.accepted or self.accepted[finding.id] == finding,
                    "accepted finding binding changed")
        self.rounds.observe(decision)
        for finding in decision.findings:
            if finding.id not in self.accepted:
                self.accept(finding)
        for handoff in self.rounds.handoffs:
            handoff["findings"] = sorted(finding.id for finding in self.accepted.values()
                                         if finding.review_id == handoff["review_id"])

    def refresh_reviews(self, facts: tuple[ReviewFact, ...]) -> None:
        current = {item.fact.id: item.fact for item in self.rounds.events}
        for fact in facts:
            if fact.id in current and current[fact.id] != fact:
                self.triage(Triage(fact, "untriaged"))

    def review_state(self, facts, triage, *, pre_review_required, cli_events=(),
                     cli_events_complete=False):
        require(type(cli_events_complete) is bool, "CLI snapshot completeness must be explicit")
        if cli_events or cli_events_complete:
            self.observe_cli_events(cli_events, complete=cli_events_complete)
        if self.owners is not None:
            self.owners.validate_session(self)
        require(len({fact.id for fact in facts}) == len(facts), "duplicate remote review")
        self.refresh_reviews(facts)
        self.validate_local_triage()
        require(tuple(item.fact for item in triage) == facts,
                "missing triage or changed review content")
        require(tuple(self.rounds.events) == triage, "round state differs from observed triage")
        for item in triage:
            item.validate()
        if pre_review_required:
            require(self.report is not None and self.lease.finished
                    and self.lease.outcome == "completed",
                    "actual independent task observation required")
            require(self.report.logical_closed is True,
                    "review turn lacks logical closure")
            require(self.cli_lifecycle is not None,
                    "genuine reviewer task observation is required")
            require(self.owners is not None, "coordinator review ownership index required")
            require(self.owners.owns_completed_report(self, self.report),
                    "review report differs from the coordinator ownership record")
            reader = self._candidate_reader()
            require(reader is not None and self.candidate_binding is not None
                    and self.candidate_binding.head == self.report.head,
                    "review candidate path coverage is stale or unavailable")
            require_candidate_path_coverage(
                self.report, CandidateRequirements(
                    self.candidate_binding.resolved_root, self.candidate_binding.base,
                    self.candidate_binding.head, candidate_tree_changes(reader[0])))
            if facts:
                require(timestamp(self.report.completed_at) < min(
                    timestamp(item.submitted_at) for item in facts),
                    "fresh pre-review did not precede the first remote review")
        ready = all(item.outcome != "untriaged" and not item.fact.unresolved_threads for item in triage)
        last_failed = max((timestamp(item.fact.submitted_at) for item in triage
                           if item.outcome == "failed"), default=None)
        if last_failed is not None:
            ready = ready and any(item.outcome == "clean" and item.fact.head == self.head
                                  and timestamp(item.fact.submitted_at) > last_failed
                                  for item in triage)
        latest = triage[-1] if triage else None
        return ready, bool(ready and latest and latest.fact.head == self.head
                           and latest.outcome == "clean")


def assess_handoff(request: dict, members: tuple[Obligation, ...],
                   observations: tuple[Observation, ...], session: ReviewSession,
                   *, tool_revision: str, remote_reviews: tuple[ReviewFact, ...],
                   triage: tuple[Triage, ...], pre_review_required: bool) -> dict:
    request = validate_request(request)
    validate_members(members)
    sha(tool_revision)
    require(session.identity == (request["repository"], request["pull_request"], request["base_sha"]),
            "request repository/PR/base differs from the coordinator's frozen identity")
    require({subject_key(item) for item in request["subjects"]} == session.scope,
            "request omitted or added an accepted subject")
    require(request["candidate_sha"] == session.head, "stale candidate session")
    reviews_ready, clean = session.review_state(
        remote_reviews, triage, pre_review_required=pre_review_required)
    proposed = {item["finding_id"]: item for item in request["findings"]}
    require(set(proposed) == set(session.accepted), "missing or invented accepted finding")
    for finding in session.accepted.values():
        item = proposed[finding.id]
        require((subject_key(item), item["family"], item["reported_member"])
                == (finding.subject, finding.family, finding.member),
                "finding subject/member classification drift")
    index = {}
    for observation in observations:
        observation.validate()
        key = observation.obligation.identity, observation.revision
        require(key not in index, "duplicate member observation")
        require(observation.tool_revision == tool_revision, "wrong reviewed tool revision")
        index[key] = observation
    evidence_refs = {key: number for number, key in enumerate(sorted(index))}
    required = set()
    outcomes = []
    for member in members:
        relevant = [item for item in session.accepted.values()
                    if (item.subject, item.family) == (member.subject, member.family)]
        revisions = {request["candidate_sha"], *(item.origin for item in relevant)}
        for revision in revisions:
            required.add((member.identity, revision))
        after = index.get((member.identity, request["candidate_sha"]))
        require(after is not None and after.obligation == member,
                f"missing or wrong member evidence: {member.member}")
        require(after.verdict == "satisfied", f"candidate obligation failed: {member.member}")
        for finding in relevant:
            before = index.get((member.identity, finding.origin))
            require(before is not None and before.obligation == member, "origin evidence unavailable")
            if before.verdict == "unavailable":
                require(bool(before.blocked_by), "origin evidence unavailable")
                for blocker in before.blocked_by:
                    prerequisite = index.get(((member.subject, member.family, blocker), finding.origin))
                    require(prerequisite is not None and prerequisite.obligation.role == "owners"
                            and prerequisite.verdict == "contract-violation",
                            "origin prerequisite failure was not observed")
            require(finding.source_path in member.inputs or finding.member != member.member,
                    "reported finding has unrelated source evidence")
            outcomes.append({
                "finding_id": finding.id, "subject": member.subject,
                "family": member.family, "member": member.member,
                "origin_evidence": evidence_refs[(member.identity, finding.origin)],
                "candidate_evidence": evidence_refs[(member.identity, request["candidate_sha"])],
                "outcome": ("affected-fixed" if before.verdict == "contract-violation"
                            else "prerequisite-fixed" if before.blocked_by else "verified-unaffected"),
            })
    require(set(index) == required, "missing or unrelated test evidence")
    for finding in session.accepted.values():
        matching = [row for row in outcomes if row["finding_id"] == finding.id]
        require(any(row["member"] == finding.member for row in matching),
                "unknown reported member")
        require(any(row["member"] == finding.member and row["outcome"] == "affected-fixed"
                    for row in matching),
                "reported member has no affected-fixed origin evidence")
    held = session.rounds.hold
    source_refs, source_sets, evidence = {}, [], []
    for key in evidence_refs:
        item = index[key]
        objects = tuple(sorted((path, oid) for path, oid in item.source_objects))
        source_key = item.revision, item.tool_revision, objects
        if source_key not in source_refs:
            source_refs[source_key] = len(source_sets)
            source_sets.append({"revision": item.revision, "tool_revision": item.tool_revision,
                                "objects": objects})
        evidence.append({
            "subject": item.obligation.subject, "family": item.obligation.family,
            "member": item.obligation.member, "probe": item.obligation.probe,
            "profile": item.obligation.profile, "revision": item.revision,
            "tool_revision": item.tool_revision, "source_set": source_refs[source_key],
            "evidence": list(item.evidence), "kind": item.kind, "checks": item.checks,
            "verdict": item.verdict, "detail": item.detail, "blocked_by": list(item.blocked_by),
        })
    handoffs = [{
        **handoff, "findings": list(handoff["findings"]),
        "candidate_sha": session.head, "tool_revision": tool_revision,
        "outcome_refs": [number for number, row in enumerate(outcomes)
                         if row["finding_id"] in handoff["findings"]],
    } for handoff in session.rounds.handoffs]
    return {
        "schema_version": 1,
        "candidate_sha": session.head,
        "tool_revision": tool_revision,
        "scope": sorted(session.scope),
        "members": len(members),
        "outcomes": outcomes,
        "evidence": evidence,
        "source_sets": source_sets,
        "round_handoffs": handoffs,
        "architecture_hold": None if held is None else {"review_id": held[0], "head": held[1]},
        "new_narrow_work_allowed": held is None,
        "handoff_eligible": held is None and reviews_ready,
        "exact_head_review_clean": clean,
        "required_final_gates": ["copilot", "security", "candidate-Build", "master-Build",
                                 "remote-completion"],
        "publication": "persist-assigned-branch-as-ineligible-WIP" if held else "immediate",
        "merge_permission": False,
    }
