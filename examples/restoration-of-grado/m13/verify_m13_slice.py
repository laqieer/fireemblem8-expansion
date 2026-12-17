#!/usr/bin/env python3
"""M13 (#341 / TC-GRADO-M13-001) Release Publication & Completion-Evidence Verifier.

Reuses the repository's existing release, doc, artifact, worktree, and manual-handoff
engines (`verify_m12_rc_package`, `scripts/artifact_guard.py`, `scripts/check_docs.py`,
`scripts/workflow_pilot/worktree_cleanup.py`, `.github/manual-testing-handoff.json`)
to verify:
  1. Release manifest, M12 package audit, target-ROM binding, and `artifact_guard`.
  2. Registry (`M0A`..`M13`), doc inventory, 5 Grado profiles, font/portrait provenance,
     and 1-for-1 documentation of all 32 dependent issues (`#312`–`#340`, `#369`, `#374`, `#375`).
  3. Read-only `worktree_cleanup` planning and authoritative all-registered reconciliation
     (binding any `"removed"` claim strictly to a live `worktree_cleanup --apply` observation).
  4. Authoritative delivery (`origin/master`, GitHub master ref, exact push Build CI run,
     `make remote-completion-check`, all 32 closed dependent issues), complete
     `.github/manual-testing-handoff.json` activation/completion + chronological timeline
     reconciliation, and an observed non-draft published Grado GitHub Release matching the
     verified package's manifest and patch SHA-256 identities.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.util
import inspect
import json
import os
import posixpath
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import quote

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import check_docs
from scripts.modernize import bps_patch, patch_release, verify_rom_header as vrh
from scripts.modernize.expansion_config import load_identity
from scripts.release_rehearsal import source_guard
from scripts.workflow_pilot import worktree_cleanup

M13_ISSUE = "#341"
M13_ISSUE_NUMBER = int(M13_ISSUE.lstrip("#"))
M13_CASE_ID = "TC-GRADO-M13-001"
M13_FEATURE_ID = "grado-m13-publish"
M13_DOC_REL = Path("examples/restoration-of-grado/m13/README.md")
NOTICES_REL = Path("examples/restoration-of-grado/NOTICES.md")
GRADO_README_REL = Path("examples/restoration-of-grado/README.md")
FONT_MANIFEST_REL = Path("graphics/fonts/grado/manifest.json")
ASSET_MANIFEST_REL = Path("examples/restoration-of-grado/assets/manifest.json")
REGISTRY_REL = Path("docs/test-cases/registry.json")
INVENTORY_REL = Path("docs/documentation-inventory.md")
MANUAL_HANDOFF_CONTRACT_REL = Path(".github/manual-testing-handoff.json")

SAVE_COMPAT_EPOCH = 256
PRIMARY_ROM_SIZE_BYTES = 32 * 1024 * 1024
MIN_PRIMARY_MSG_COUNT = 4417

GRADO_PATCH_FILENAME = "restoration-of-grado-primary-trilingual-aapcs.bps"
GRADO_RELEASE_REQUIRED_FILES = frozenset(
    {GRADO_PATCH_FILENAME, "manifest.json", "SHA256SUMS.txt", "NOTICES.md", "README.md"}
)
FORBIDDEN_RELEASE_ASSET_EXTENSIONS = (
    frozenset(source_guard.PROHIBITED_EXTENSIONS)
    | {".bios", ".rom", ".bin", ".key", ".pem", ".env", ".p12", ".pfx", ".secret"}
) - {".bps"}
FRAMEWORK_CI_PUBLISHER_NOTE = (
    "scripts/modernize/package_ci_patch.sh targets the framework ROM "
    "(build/expansion-modern-all-locales-all-features/release/aapcs/fireemblem8.gba), "
    "not Restoration of Grado"
)

SUPPORTED_PROFILE_CONTRACTS: dict[str, dict[str, Any]] = {
    "primary": {"rom_size_bytes": PRIMARY_ROM_SIZE_BYTES, "enabled_locales": ["en", "ja", "zh-Hans"], "default_locale_id": 0, "save_compat_epoch": SAVE_COMPAT_EPOCH, "rom_title": "GRADO RESTOR"},
    "en-backup": {"rom_size_bytes": PRIMARY_ROM_SIZE_BYTES, "enabled_locales": ["en"], "default_locale_id": 0, "save_compat_epoch": SAVE_COMPAT_EPOCH, "rom_title": "GRADO RESTOR"},
    "ja-backup": {"rom_size_bytes": PRIMARY_ROM_SIZE_BYTES, "enabled_locales": ["en", "ja"], "default_locale_id": 1, "save_compat_epoch": SAVE_COMPAT_EPOCH, "rom_title": "GRADO RESTOR"},
    "zh-Hans-backup": {"rom_size_bytes": PRIMARY_ROM_SIZE_BYTES, "enabled_locales": ["en", "zh-Hans"], "default_locale_id": 2, "save_compat_epoch": SAVE_COMPAT_EPOCH, "rom_title": "GRADO RESTOR"},
    "reference": {"rom_size_bytes": 16 * 1024 * 1024, "enabled_locales": ["en"], "default_locale_id": 0, "save_compat_epoch": SAVE_COMPAT_EPOCH, "rom_title": "FIREEMBLEM2E"},
}

EXPECTED_GRADO_CASE_SEQUENCE: tuple[str, ...] = (
    "TC-GRADO-ALLOCATION-001", "TC-GRADO-GUIDE-001", "TC-GRADO-STATE-VALUES-001",
    "TC-GRADO-SAVE-COMPAT-001", "TC-GRADO-SAVE-FLAGS-001", "TC-GRADO-SAVE-PATHS-001",
    "TC-GRADO-CHOICE-CHECKPOINTS-001", "TC-GRADO-NARRATIVE-001", "TC-GRADO-NATIVE-VISUALS-001",
    "TC-GRADO-CJK-FONTS-001",
    *(f"TC-GRADO-M{m}-001" for m in ("0B", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13")),
)

EXPECTED_GRADO_DOC_PATHS: tuple[str, ...] = (
    "examples/restoration-of-grado/README.md",
    "examples/restoration-of-grado/NOTICES.md",
    "examples/restoration-of-grado/assets/README.md",
    "examples/restoration-of-grado/fonts/README.md",
    "examples/restoration-of-grado/text/README.md",
    *(f"examples/restoration-of-grado/m{m}/README.md" for m in ("0b", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13")),
)

REQUIRED_EARLY_ORIGINAL_PORTRAITS: tuple[tuple[str, str], ...] = (
    ("GRADO_ODO_PORTRAIT", "CHAR-ODO"),
    ("GRADO_PERRIN_PORTRAIT", "CHAR-PERRIN"),
    ("GRADO_RODERICH_PORTRAIT", "CHAR-RODERICH"),
    ("GRADO_INGRID_PORTRAIT", "CHAR-INGRID"),
)

# Complete Restoration of Grado dependency set from the M0A-M12 delivery map (32 issues).
REQUIRED_DEPENDENT_ISSUES: tuple[str, ...] = (
    *(f"#{n}" for n in range(312, 341)),
    "#369", "#374", "#375",
)
DESIGN_REPO_NAME = "laqieer/Restoration_of_Grado-Design"
DESIGN_REPO_DEPENDENT_ISSUES: frozenset[str] = frozenset(
    f"#{n}" for n in (312, 317, 318, 319, 320, 321, 322, 323, 324, 369)
)
IMPLEMENTATION_REPO_DEPENDENT_ISSUES: frozenset[str] = frozenset(
    i for i in REQUIRED_DEPENDENT_ISSUES if i not in DESIGN_REPO_DEPENDENT_ISSUES
)
_API_REPO_PREFIX = "https://api.github.com/repos/"
_PR_API_URL_RE = re.compile(r"^https://api\.github\.com/repos/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pulls/([1-9][0-9]*)$")
_PR_HTML_URL_RE = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)$")
VERIFIED_IMPL_DELIVERY_RELATIONSHIPS = frozenset({"graphql_closed_by", "timeline_connected", "pr_closing_keyword"})
VERIFIED_DESIGN_DELIVERY_RELATIONSHIPS = frozenset(
    {"graphql_closed_by", "timeline_connected", "pr_closing_keyword", "owner_closing_comment"}
)
_GRAPHQL_CLOSED_BY_QUERY = (
    "query($owner: String!, $name: String!, $number: Int!) { "
    "repository(owner: $owner, name: $name) { "
    "issue(number: $number) { "
    "closedByPullRequestsReferences(first: 25) { "
    "nodes { number merged repository { nameWithOwner } } } } } }"
)

TERMINAL_ISSUE_STATUSES = frozenset({"closed", "merged"})
PRE_MERGE_ALLOWED_ISSUE_STATUSES = frozenset({"open", "closed", "merged", "in_progress", "pending_merge"})
REQUIRED_RETROSPECTIVE_SECTIONS: tuple[str, ...] = ("what_went_well", "what_caused_friction", "lessons_and_followups")
PLACEHOLDER_TEXT_VALUES = frozenset({"", "n/a", "none", "tbd", "todo", "placeholder", "pending", "unknown", "pass", "ok"})
FORBIDDEN_FREED_BYTE_KEYS = frozenset(
    {"freed_bytes", "total_freed_bytes", "estimated_freed_bytes", "reclaimed_bytes", "bytes_freed", "disk_freed_bytes", "freed_mib", "freed_mb"}
)
REQUIRED_MANUAL_CRITERIA: tuple[str, ...] = ("physical_gba_hardware", "human_visual_audio_ux")
PACKAGE_QUALIFICATION_MODES = frozenset({"production_package", "synthetic_fixture", "metadata_only", "none"})

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
_PLACEHOLDER_COMMIT_RE = re.compile(r"^([0-9a-f])\1{39}$")
_SYNTHETIC_TARGET_MARKER_OFFSET = 0x01000000
_SYNTHETIC_TARGET_MARKER = b"GRADO-M12-SYNTH!"
_FABRICATED_POST_MERGE_DOC_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("fabricated_master_commit", re.compile(r"\bmaster_commit\s*[:=]\s*[\"']?[0-9a-f]{40}[\"']?")),
    ("fabricated_master_run_id", re.compile(r"\bmaster_build_run_id\s*[:=]\s*[1-9][0-9]{4,}\b")),
)

DEFAULT_DELIVERY_RETROSPECTIVE: dict[str, list[str]] = {
    "what_went_well": [
        "Strict opt-in FE8_PROJECT isolation kept FE8_PROJECT=default and archival builds untouched across M0A through M13.",
        "Single-source grado_campaign_state.def and fail-closed EXPANSION_SAVE_COMPAT_EPOCH=256 preserved save integrity across 78,732 ending states.",
        "Reusing scripts/modernize/bps_patch.py, patch_release.py, artifact_guard.py, check_docs.py, and worktree_cleanup.py avoided duplicate release tooling.",
        "FEHRR-first CJK glyph sourcing (99.71% reuse, 0 missing glyphs) kept 14,179,792 B (13.52 MiB) upper .locale_data headroom so contingency_required=false.",
    ],
    "what_caused_friction": [
        "System-font premeasurement gaps (U+7B46) and unwrapped CJK choice confirmation boxes appeared only when real compiled catalogs ran through the native render probe.",
        "Full-corpus trilingual integration exposed 11 S2 glossary, calque, and pause-spacing defects (M11-LQA-001..M11-LQA-011) requiring a coordinated Beta catalog pass.",
        "Stacked multi-milestone branches accumulated linked worktrees requiring conservative read-only audit via worktree_cleanup.py.",
    ],
    "lessons_and_followups": [
        "Run native C width/render probes and glossary parity checks continuously on every newly authored text slice.",
        "Keep machine-readable font and portrait manifests cross-checked against NOTICES.md and release documentation.",
        "Preserve explicit non-bypass fields for post-merge master CI, published Grado release assets, and physical GBA hardware / human AV/UX manual handoff criteria.",
    ],
}

GITHUB_EVIDENCE_URL_PATTERNS: dict[str, re.Pattern[str]] = {
    "repository_issue_comment": re.compile(r"^https://github\.com/laqieer/fireemblem8-expansion/issues/[1-9][0-9]*#issuecomment-[1-9][0-9]*$"),
    "repository_pull_comment": re.compile(r"^https://github\.com/laqieer/fireemblem8-expansion/pull/[1-9][0-9]*#issuecomment-[1-9][0-9]*$"),
    "repository_pull_review": re.compile(r"^https://github\.com/laqieer/fireemblem8-expansion/pull/[1-9][0-9]*#discussion_r[1-9][0-9]*$"),
    "repository_actions_run": re.compile(r"^https://github\.com/laqieer/fireemblem8-expansion/actions/runs/[1-9][0-9]*$"),
    "repository_actions_artifact": re.compile(r"^https://github\.com/laqieer/fireemblem8-expansion/actions/runs/[1-9][0-9]*/artifacts/[1-9][0-9]*$"),
    "repository_blob_at_commit": re.compile(r"^https://github\.com/laqieer/fireemblem8-expansion/blob/[0-9a-f]{40}/[^?#\s]+$"),
    "github_user_attachment": re.compile(r"^https://github\.com/user-attachments/assets/[0-9A-Za-z-]+$"),
}

M13_MANUAL_TESTING_BOUNDARY: dict[str, Any] = {
    "handoff_schema": ".github/manual-testing-handoff.json",
    "waiting_label": "waiting-for-manual-testing",
    "recorded_by_owner": False,
    "bypassed": False,
    "human_native_lqa_claimed": False,
    "physical_hardware_verified_by_agent": False,
    "lqa_authority": (
        "ai-lqa-accepted (#534-authorized independent autonomous full-corpus AI linguistic "
        "acceptance; explicitly distinct from human native-speaker review)"
    ),
    "open_manual_criteria": [
        "Physical GBA hardware / flashcart boot, 32 MiB address-space execution, SRAM battery persistence, and real-hardware timing",
        "Subjective human visual, portrait, audio/BGM mixing, pacing, and UX judgment (visual/audio/ux eligibility)",
    ],
    "criteria": {
        name: {
            "case_id": M13_CASE_ID, "bypassed": False, "recorded_by_owner": False,
            "commit": None, "actual_result": "", "evidence_url": None, "outcome": None,
        }
        for name in REQUIRED_MANUAL_CRITERIA
    },
}

_GITHUB_COMMENT_URL_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/(issues|pull)/([1-9][0-9]*)#(issuecomment-|discussion_r)([1-9][0-9]*)$"
)
_COMMENT_KV_RE = re.compile(
    r"^\s*(?:[-*+]\s+)?"
    r"(?:(?P<wrap>\*\*|__|`)(?P<k1>[a-z][a-z0-9_]*)(?::(?P=wrap)\s+|(?P=wrap)\s*[:=]\s*)"
    r"|(?P<k2>[a-z][a-z0-9_]*)\s*[:=]\s*)"
    r"(?P<val>.+?)\s*$"
)
_STEPS_HEADER_RE = re.compile(
    r"^\s*(?:[-*+]\s+|#{1,6}\s+)?"
    r"(?:(?P<wrap>\*\*|__|`)steps(?::(?P=wrap)(?:\s+|$)|(?P=wrap)\s*[:=]\s*)"
    r"|steps\s*[:=]\s*)"
    r"(?P<trailing>.*?)\s*$"
)
_NUMBERED_STEP_RE = re.compile(r"^\s*([1-9][0-9]*)\.\s+(.+?)\s*$")
_HANDOFF_COMMENT_KEYS = frozenset({
    "case_id", "commit", "outcome", "actual_result", "evidence_url", "merge_hold",
    "closure_hold", "mention", "positive_artifact_path", "positive_artifact_sha256",
    "control_artifact_path", "control_artifact_sha256", "environment", "clean_state",
    "steps", "expected", "requested_judgment", "manual_criterion", "manual_criteria",
    "other_ownership", "ownership_reason",
})
_REQUIRED_MANUAL_CRITERIA_SET = frozenset(REQUIRED_MANUAL_CRITERIA)
_BT_FENCE_OPEN_RE = re.compile(r"^(`{3,})([^`]*)$")
_TILDE_FENCE_OPEN_RE = re.compile(r"^(~{3,})(.*)$")
_LIST_MARKER_RE = re.compile(r"^([-*+]|[0-9]{1,9}[.)])(?=[ \t]|$)")
_LIST_ITEM_PREFIX_RE = re.compile(r"^(?:[-*+]|[0-9]{1,9}[.)])(?:[ \t]+|$)")
_THEMATIC_BREAK_RE = re.compile(r"^(?:\*(?:[ \t]*\*){2,}|-(?:[ \t]*-){2,}|_(?:[ \t]*_){2,})[ \t]*$")
_ATX_HEADING_RE = re.compile(r"^#{1,6}(?:[ \t]|$)")
_SETEXT_UNDERLINE_RE = re.compile(r"^(?:=+|-+)[ \t]*$")
_LIST_INTERRUPT_RE = re.compile(r"^(?:[-*+]|0{0,8}1[.)])[ \t]+\S")
_HTML_BLOCK_INTERRUPT_RE = re.compile(
    r"^(?:<(?:pre|script|style|textarea)(?:[ \t>]|$)|<!--|<\?|<!\[CDATA\[|<![A-Za-z]|"
    r"</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|"
    r"dd|details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|"
    r"h[1-6]|head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|"
    r"optgroup|option|p|param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|"
    r"track|ul)(?:[ \t/>]|$))",
    re.IGNORECASE,
)
_HTML_CODE_TAGS = frozenset({"pre", "code", "textarea", "script", "style"})
_HTML_NESTABLE_CODE_TAGS = frozenset({"code"})
_HTML_TAG_START_RE = re.compile(r"<(pre|code|textarea|script|style)(?=(?:[\s/>]|$))", re.IGNORECASE)
_HTML_CLOSE_TAG_PATS: dict[str, re.Pattern[str]] = {
    tag: re.compile(rf"</{tag}[ \t]*>", re.IGNORECASE)
    for tag in _HTML_CODE_TAGS
}
_HTML_OPEN_TAG_PATS: dict[str, re.Pattern[str]] = {
    tag: re.compile(rf"<{tag}(?=(?:[\s/>]|$))", re.IGNORECASE)
    for tag in _HTML_NESTABLE_CODE_TAGS
}


class M13VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M13 publication or completion-evidence check fails."""


def _is_strict_int(value: Any) -> bool:
    return type(value) is int


def _is_valid_sha256_str(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA256_RE.fullmatch(value)) and len(set(value)) > 1


def _is_valid_commit_str(value: Any) -> bool:
    return isinstance(value, str) and bool(_SHA1_RE.fullmatch(value)) and _PLACEHOLDER_COMMIT_RE.fullmatch(value) is None


def _is_placeholder_text(value: Any) -> bool:
    return not isinstance(value, str) or value.strip().casefold() in PLACEHOLDER_TEXT_VALUES


def _validate_sha256(value: Any, *, field: str) -> str:
    if not _is_valid_sha256_str(value):
        raise M13VerificationError(f"invalid SHA-256 for {field}: {value!r}")
    return value


def _validate_commit_sha(value: Any, *, field: str) -> str:
    if not _is_valid_commit_str(value):
        raise M13VerificationError(f"invalid 40-hex commit SHA for {field}: {value!r}")
    return value


def _parse_iso_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None
    return dt.astimezone(timezone.utc)


def _load_m12_verifier(repo_root: Path):
    rel = "examples/restoration-of-grado/m12/verify_m12_slice.py"
    spec = importlib.util.spec_from_file_location("grado_verify_m12_for_m13", repo_root / rel)
    if spec is None or spec.loader is None:
        raise M13VerificationError(f"failed to load M12 verifier at {rel}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _normalize_embedded_metadata(embedded: Mapping[str, Any]) -> dict[str, Any]:
    return {k: (v.hex() if isinstance(v, (bytes, bytearray)) else v) for k, v in embedded.items()}


def _is_synthetic_target_rom(rom_bytes: bytes) -> bool:
    end = _SYNTHETIC_TARGET_MARKER_OFFSET + len(_SYNTHETIC_TARGET_MARKER)
    return len(rom_bytes) >= end and rom_bytes[_SYNTHETIC_TARGET_MARKER_OFFSET:end] == _SYNTHETIC_TARGET_MARKER


def _git_head_sha(repo_root: Path) -> str:
    cp = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo_root, capture_output=True, text=True, check=False)
    if cp.returncode != 0:
        raise M13VerificationError(f"git rev-parse HEAD failed in {repo_root}: {cp.stderr.strip()}")
    return _validate_commit_sha(cp.stdout.strip(), field="HEAD")


# =============================================================================
# 1. Tracked-Artifact Guard & Release Manifest / Package Verification
# =============================================================================
def check_m13_artifact_guard(
    repo_root: Path = REPO_ROOT,
    *,
    revision: str = "HEAD",
    guard_script_root: Path | None = None,
) -> dict[str, Any]:
    """Run scripts/artifact_guard.py --revision <rev> and fail closed on any finding."""
    repo_root = repo_root.resolve()
    guard_script = (guard_script_root if guard_script_root is not None else REPO_ROOT).resolve() / "scripts/artifact_guard.py"
    if not guard_script.is_file():
        raise M13VerificationError(f"missing artifact guard script: {guard_script}")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    cp = subprocess.run(
        [sys.executable, str(guard_script), "--revision", revision],
        cwd=repo_root, env=env, capture_output=True, text=True, check=False,
    )
    findings = [line.strip() for line in cp.stdout.splitlines() if line.strip()]
    if cp.returncode != 0:
        detail = "; ".join(findings[:10]) or cp.stderr.strip() or f"exit {cp.returncode}"
        raise M13VerificationError(
            f"TEST-COPYRIGHT-PACKAGING: scripts/artifact_guard.py --revision {revision} failed (exit {cp.returncode}): {detail}"
        )
    return {"status": "ok", "revision": revision, "exit_code": cp.returncode, "findings_count": len(findings)}


def verify_m13_release_manifest(
    manifest: Mapping[str, Any],
    *,
    base_bytes: bytes | None = None,
    patch_bytes: bytes | None = None,
    expected_target_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Validate M12/patch-release manifest fields, epoch 256, contingency_required=False,
    honest manual boundary, and optional bit-for-bit BPS roundtrip + metadata binding."""
    if not isinstance(manifest, Mapping):
        raise M13VerificationError("release manifest must be a JSON object")
    for field, expected in (
        ("project", "restoration-of-grado"), ("profile", "primary"), ("locales", ["en", "ja", "zh-Hans"]),
        ("default_locale", "en"), ("contingency_required", False), ("patch_producer", bps_patch.IDENTITY),
    ):
        if manifest.get(field) != expected:
            raise M13VerificationError(f"manifest.{field} mismatch: got {manifest.get(field)!r}, expected {expected!r}")

    if not _is_strict_int(manifest.get("rom_size_bytes")) or manifest["rom_size_bytes"] != PRIMARY_ROM_SIZE_BYTES:
        raise M13VerificationError(f"manifest.rom_size_bytes must equal {PRIMARY_ROM_SIZE_BYTES}, got {manifest.get('rom_size_bytes')!r}")
    epoch = manifest.get("save_compat_epoch")
    if not _is_strict_int(epoch) or epoch != SAVE_COMPAT_EPOCH:
        raise M13VerificationError(f"manifest.save_compat_epoch must equal {SAVE_COMPAT_EPOCH}, got {epoch!r}")
    msg_count = manifest.get("msg_count")
    if not _is_strict_int(msg_count) or msg_count < MIN_PRIMARY_MSG_COUNT:
        raise M13VerificationError(f"manifest.msg_count must be >= {MIN_PRIMARY_MSG_COUNT}, got {msg_count!r}")

    patch_filename = manifest.get("patch_filename")
    if not isinstance(patch_filename, str) or not patch_filename.strip() or not patch_filename.endswith(".bps"):
        raise M13VerificationError(f"manifest.patch_filename invalid: {patch_filename!r}")
    patch_size = manifest.get("patch_size_bytes")
    if not _is_strict_int(patch_size) or patch_size <= 0:
        raise M13VerificationError(f"manifest.patch_size_bytes must be a positive int, got {patch_size!r}")

    patch_sha = _validate_sha256(manifest.get("patch_sha256"), field="manifest.patch_sha256")
    target_sha = _validate_sha256(manifest.get("target_rom_sha256"), field="manifest.target_rom_sha256")
    base_sha = _validate_sha256(manifest.get("base_rom_sha256"), field="manifest.base_rom_sha256")
    git_commit = _validate_commit_sha(manifest.get("git_commit"), field="manifest.git_commit")

    base_rec = manifest.get("base")
    if not isinstance(base_rec, Mapping) or base_rec.get("sha256") != base_sha or base_rec.get("size") != patch_release.BASE_ROM_SIZE:
        raise M13VerificationError("manifest.base record missing or disagrees with base contract")
    _validate_commit_sha(base_rec.get("sha1"), field="manifest.base.sha1")

    allowed_files = manifest.get("allowed_files")
    if not isinstance(allowed_files, list) or len(allowed_files) != 5 or patch_filename not in allowed_files:
        raise M13VerificationError(f"manifest.allowed_files invalid: {allowed_files!r}")
    for fname in allowed_files:
        if not isinstance(fname, str) or Path(fname).suffix.lower() in FORBIDDEN_RELEASE_ASSET_EXTENSIONS:
            raise M13VerificationError(f"manifest.allowed_files contains forbidden entry: {fname!r}")

    _validate_manual_testing_boundary(manifest.get("beta_manual_criteria_status"), label="manifest.beta_manual_criteria_status")

    roundtrip_verified = False
    embedded_build_commit: str | None = None
    if (base_bytes is None) != (patch_bytes is None):
        raise M13VerificationError("base_bytes and patch_bytes must be supplied together for BPS roundtrip")
    if base_bytes is not None and patch_bytes is not None:
        if patch_release.sha256(base_bytes) != base_sha:
            raise M13VerificationError("supplied base_bytes SHA-256 disagrees with manifest.base_rom_sha256")
        if len(patch_bytes) != patch_size or patch_release.sha256(patch_bytes) != patch_sha:
            raise M13VerificationError("supplied patch_bytes digest or size disagrees with manifest")
        try:
            reconstructed = bps_patch.apply_patch(base_bytes, patch_bytes)
        except bps_patch.BpsError as err:
            raise M13VerificationError(f"BPS patch roundtrip failed: {err}") from err
        if len(reconstructed) != PRIMARY_ROM_SIZE_BYTES:
            raise M13VerificationError(f"reconstructed ROM size {len(reconstructed)} != {PRIMARY_ROM_SIZE_BYTES}")
        if patch_release.sha256(reconstructed) != target_sha:
            raise M13VerificationError(f"reconstructed ROM SHA-256 != manifest.target_rom_sha256 {target_sha}")
        if expected_target_bytes is not None and reconstructed != expected_target_bytes:
            raise M13VerificationError("reconstructed ROM bytes differ from expected_target_bytes")
        try:
            reconstructed_meta = _normalize_embedded_metadata(vrh.parse_expansion_metadata(reconstructed))
        except vrh.ExpansionMetadataError as err:
            raise M13VerificationError(f"reconstructed ROM embedded metadata invalid: {err}") from err
        if not isinstance(manifest.get("embedded_metadata"), Mapping) or dict(manifest["embedded_metadata"]) != reconstructed_meta:
            raise M13VerificationError("manifest.embedded_metadata missing or disagrees with reconstructed ROM")
        embedded_build_commit = reconstructed_meta.get("build_commit")
        if embedded_build_commit != git_commit:
            raise M13VerificationError(f"reconstructed ROM embedded build_commit={embedded_build_commit!r} != manifest.git_commit={git_commit!r}")
        roundtrip_verified = True

    return {
        "status": "ok", "profile": "primary", "save_compat_epoch": epoch, "msg_count": msg_count,
        "contingency_required": False, "patch_filename": patch_filename, "patch_size_bytes": patch_size,
        "patch_sha256": patch_sha, "target_rom_sha256": target_sha, "base_rom_sha256": base_sha,
        "git_commit": git_commit, "embedded_build_commit": embedded_build_commit, "roundtrip_byte_exact": roundtrip_verified,
    }


def _resolve_package_base_contract(
    base_bytes: bytes, m12: Any, *, explicit_contract: patch_release.BaseContract | None = None
) -> tuple[patch_release.BaseContract, bool]:
    prod = patch_release.FE8U_REV0
    if explicit_contract is not None:
        return explicit_contract, explicit_contract == prod
    base_sha = patch_release.sha256(base_bytes)
    if base_sha == prod.sha256:
        return prod, True
    syn_base, syn_contract = m12.make_synthetic_fe8u_base()
    if base_sha == syn_contract.sha256 and base_bytes == syn_base:
        return syn_contract, False
    return prod, False


def _read_regular_file(path: Path, *, flag: str) -> bytes:
    p = Path(path)
    if p.is_symlink() or not p.is_file():
        raise M13VerificationError(f"TEST-COPYRIGHT-PACKAGING: {flag} must be an existing regular file: {path}")
    return p.read_bytes()


def _manifest_check_result(
    *, source_mode: str, pkg_mode: str, qual_status: str, prod_base: bool,
    target_bound: bool, target_sha: str | None, target_commit: str | None,
    package_audit_eligible: bool, release_qualified: bool, audit_passed: bool,
    file_identities: dict[str, Any] | None,
    verified: dict[str, Any], art_guard: dict[str, Any], extra: Mapping[str, Any] = (),
) -> dict[str, Any]:
    out = {
        "status": "ok", "contract": "TEST-COPYRIGHT-PACKAGING", "source_mode": source_mode,
        "package_qualification_mode": pkg_mode, "qualification_status": qual_status,
        "production_base_verified": prod_base, "expected_target_bound": target_bound,
        "expected_target_sha256": target_sha, "expected_target_build_commit": target_commit,
        "package_audit_eligible": package_audit_eligible,
        "release_qualified": release_qualified, "m12_package_audit_passed": audit_passed,
        "package_file_identities": file_identities, "manifest_verification": verified,
        "artifact_guard": art_guard,
    }
    if extra:
        out.update(extra)
    return out


def check_m13_release_manifest(
    repo_root: Path = REPO_ROOT,
    *,
    manifest_path: Path | None = None,
    package_dir: Path | None = None,
    base_rom_path: Path | None = None,
    expected_target_rom_path: Path | None = None,
    expected_target_bytes: bytes | None = None,
    base_contract: patch_release.BaseContract | None = None,
    revision: str = "HEAD",
    allow_synthetic_if_unbuilt: bool = True,
) -> dict[str, Any]:
    """Verify release manifest, M12 package audit + BPS roundtrip, expected-target-ROM binding,
    per-file package identities, and tracked artifact_guard."""
    repo_root = repo_root.resolve()
    if package_dir is not None and manifest_path is not None:
        raise M13VerificationError("cannot specify both --package-dir and --manifest")
    if expected_target_rom_path is not None and expected_target_bytes is not None:
        raise M13VerificationError("cannot specify both expected_target_rom_path and expected_target_bytes")

    resolved_target = (
        _read_regular_file(expected_target_rom_path, flag="--expected-target-rom")
        if expected_target_rom_path is not None
        else (bytes(expected_target_bytes) if expected_target_bytes is not None else None)
    )
    art_guard = check_m13_artifact_guard(repo_root, revision=revision)

    if package_dir is not None:
        if base_rom_path is None:
            raise M13VerificationError("TEST-COPYRIGHT-PACKAGING: --base-rom is required when verifying --package-dir")
        base_bytes = _read_regular_file(base_rom_path, flag="--base-rom")
        if resolved_target is not None and len(resolved_target) != PRIMARY_ROM_SIZE_BYTES:
            raise M13VerificationError(f"TEST-COPYRIGHT-PACKAGING: --expected-target-rom size {len(resolved_target)} != {PRIMARY_ROM_SIZE_BYTES}")
        m12 = _load_m12_verifier(repo_root)
        contract, is_prod_base = _resolve_package_base_contract(base_bytes, m12, explicit_contract=base_contract)
        pkg_path = Path(package_dir)
        try:
            manifest, reconstructed = m12.verify_m12_rc_package(
                base_bytes, pkg_path, repo_root=repo_root, contract=contract, expected_target_bytes=resolved_target
            )
        except m12.M12VerificationError as err:
            raise M13VerificationError(str(err)) from err

        primary_ident = load_identity(
            repo_root / "config.mk", config_preset="release", abi="aapcs", rom_size=None,
            repo_root=repo_root, project="restoration-of-grado", project_profile="primary",
        ).to_dict()
        primary_ident.pop("build_commit", None)
        try:
            vrh.verify_expansion_metadata(reconstructed, primary_ident)
        except vrh.ExpansionMetadataError as err:
            raise M13VerificationError(f"TEST-COPYRIGHT-PACKAGING: reconstructed ROM failed ExpansionMetadata check: {err}") from err

        reconstructed_meta = _normalize_embedded_metadata(vrh.parse_expansion_metadata(reconstructed))
        verified = verify_m13_release_manifest(manifest)
        verified.update(roundtrip_byte_exact=True, embedded_build_commit=reconstructed_meta["build_commit"])
        file_identities = {
            fname: {"size": (pkg_path / fname).stat().st_size, "sha256": patch_release.sha256((pkg_path / fname).read_bytes())}
            for fname in sorted(GRADO_RELEASE_REQUIRED_FILES)
        }
        is_prod_pkg = is_prod_base and manifest.get("base_mode") == "fe8u-rev0" and not _is_synthetic_target_rom(reconstructed)
        target_bound = resolved_target is not None
        pkg_audit_eligible = is_prod_pkg and target_bound
        qual_status = (
            "package_audit_passed_pending_release_gates"
            if pkg_audit_eligible
            else ("pending_qualified_target_binding" if is_prod_pkg else "non_release_fixture")
        )
        return _manifest_check_result(
            source_mode="staged-package-dir",
            pkg_mode="production_package" if is_prod_pkg else "synthetic_fixture",
            qual_status=qual_status, prod_base=is_prod_base, target_bound=target_bound,
            target_sha=patch_release.sha256(resolved_target) if target_bound else None,
            target_commit=reconstructed_meta["build_commit"] if target_bound else None,
            package_audit_eligible=pkg_audit_eligible,
            release_qualified=False, audit_passed=True, file_identities=file_identities,
            verified=verified, art_guard=art_guard, extra={"reconstructed_metadata": reconstructed_meta},
        )

    if resolved_target is not None:
        raise M13VerificationError("TEST-COPYRIGHT-PACKAGING: --expected-target-rom requires --package-dir")

    if manifest_path is not None:
        m_path = manifest_path.resolve()
        if not m_path.is_file():
            raise M13VerificationError(f"missing release manifest: {m_path}")
        try:
            manifest = json.loads(m_path.read_text(encoding="utf-8"))
        except ValueError as err:
            raise M13VerificationError(f"malformed release manifest {m_path}: {err}") from err
        return _manifest_check_result(
            source_mode="manifest-json", pkg_mode="metadata_only", qual_status="non_release_fixture",
            prod_base=False, target_bound=False, target_sha=None, target_commit=None,
            package_audit_eligible=False, release_qualified=False, audit_passed=False, file_identities=None,
            verified=verify_m13_release_manifest(manifest), art_guard=art_guard,
        )

    m12 = _load_m12_verifier(repo_root)
    p_rom = repo_root / m12.PRIMARY_ROM_REL
    commit = _git_head_sha(repo_root)
    using_real_rom = p_rom.is_file()
    if using_real_rom:
        target_bytes, source_mode = p_rom.read_bytes(), "live-built-primary-rom"
    else:
        if not allow_synthetic_if_unbuilt:
            raise M13VerificationError(f"missing built primary ROM: {p_rom}")
        target_bytes, source_mode = m12._make_synthetic_primary_target(repo_root, commit), "live-synthetic-primary-fixture"

    if base_rom_path is not None:
        base_bytes = _read_regular_file(base_rom_path, flag="--base-rom")
        contract, is_prod_base = _resolve_package_base_contract(base_bytes, m12, explicit_contract=base_contract)
        base_mode = "fe8u-rev0" if is_prod_base else "synthetic-16m-ci-control"
    else:
        base_bytes, contract = m12.make_synthetic_fe8u_base()
        is_prod_base, base_mode = False, "synthetic-16m-ci-control"

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grado_m13_manifest_", dir=build_dir) as td_str:
        pkg_dir = Path(td_str) / "rc-package"
        try:
            manifest = m12.stage_m12_rc_package(
                base_bytes, target_bytes, pkg_dir, repo_root=repo_root, contract=contract, base_mode=base_mode, commit=commit
            )
        except m12.M12VerificationError as err:
            raise M13VerificationError(str(err)) from err
        verified = verify_m13_release_manifest(
            manifest, base_bytes=base_bytes, patch_bytes=(pkg_dir / manifest["patch_filename"]).read_bytes(), expected_target_bytes=target_bytes
        )

    pkg_mode = "none" if (using_real_rom and is_prod_base and not _is_synthetic_target_rom(target_bytes)) else "synthetic_fixture"
    return _manifest_check_result(
        source_mode=source_mode, pkg_mode=pkg_mode, qual_status="non_release_fixture", prod_base=is_prod_base,
        target_bound=False, target_sha=None, target_commit=None, package_audit_eligible=False,
        release_qualified=False, audit_passed=True,
        file_identities=None, verified=verified, art_guard=art_guard, extra={"using_real_built_primary_rom": using_real_rom},
    )


# =============================================================================
# 2. Player / Source-Build / Notices / Registry Structural Verification
# =============================================================================
_DOC_COUNT_WORDS: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}


def _parse_doc_count_token(token: str) -> int | None:
    cleaned = token.strip().strip("`").replace(",", "").lower()
    if cleaned in _DOC_COUNT_WORDS:
        return _DOC_COUNT_WORDS[cleaned]
    return int(cleaned) if cleaned.isdigit() else None


def _verify_documented_provenance_counts(
    doc_label: str,
    raw_text: str,
    *,
    total_glyphs: int,
    total_fehrr: int,
    total_fallback: int,
    aligned_font_bytes: int,
    slot_glyph_counts: Mapping[str, int],
    slot_fallback_counts: Mapping[str, int],
    total_portraits: int,
    generated_portraits: int,
    aliased_portraits: int,
    alias_symbols: frozenset[str],
    early_325_portraits: Sequence[tuple[str, str, int, str]],
) -> None:
    """Cross-check every manifest-computed font and portrait provenance breakdown documented in
    NOTICES.md and m13/README.md, failing closed on any drift or missing attribution."""
    def _check_int_pattern(
        label: str, pattern: str, expected: int, *, required: bool = True
    ) -> None:
        matches = re.findall(pattern, raw_text)
        if required and not matches:
            raise M13VerificationError(f"{doc_label} missing documented {label} (expected {expected:,})")
        for tok in matches:
            got = _parse_doc_count_token(tok)
            if got != expected:
                raise M13VerificationError(
                    f"{doc_label} {label} drifted from manifests: documented {tok!r} (parsed {got!r}), expected {expected:,}"
                )

    _check_int_pattern("total aligned glyph count", r"(?<![#\d,])`?(?<!#)(\d[\d,]*)`?\s+(?:total\s+)?aligned\s+glyphs\b", total_glyphs)
    _check_int_pattern("aligned font byte count", r"(?<![#\d,])`?(?<!#)(\d[\d,]*)`?\s+aligned\s+bytes\b", aligned_font_bytes)

    for slot, exp_count in slot_glyph_counts.items():
        _check_int_pattern(f"font slot {slot} glyph count", rf"`{re.escape(slot)}`\s+`?(?<!#)(\d[\d,]*)`?(?![\d,])", exp_count)
    for slot, exp_fb in slot_fallback_counts.items():
        _check_int_pattern(
            f"font slot {slot} FEBuilderGBA fallback count", rf"(?<![#\d,])`?(?<!#)(\d[\d,]*)`?\s+`{re.escape(slot)}`", exp_fb
        )

    expected_fehrr_pct = f"{(total_fehrr * 100.0) / total_glyphs:.2f}"
    fehrr_ratio_matches = (
        re.findall(
            r"`laqieer/FEHRR`\s*\(\s*`?(?<!#)(\d[\d,]*)\s*/\s*(\d[\d,]*)`?\s+aligned\s+slots,\s*`?(\d+(?:\.\d+)?)%`?\s*\)",
            raw_text,
        )
        + re.findall(
            r"(?<![#\d,])`?(?<!#)(\d[\d,]*)\s*/\s*(\d[\d,]*)`?\s*\(\s*`?(\d+(?:\.\d+)?)%`?\s*\)\**\s+from\s+`laqieer/FEHRR`",
            raw_text,
        )
    )
    if not fehrr_ratio_matches:
        raise M13VerificationError(
            f"{doc_label} missing documented FEHRR glyph breakdown "
            f"(expected {total_fehrr:,} / {total_glyphs:,}, {expected_fehrr_pct}%)"
        )
    for num_s, den_s, pct_s in fehrr_ratio_matches:
        if (
            _parse_doc_count_token(num_s) != total_fehrr
            or _parse_doc_count_token(den_s) != total_glyphs
            or pct_s != expected_fehrr_pct
        ):
            raise M13VerificationError(
                f"{doc_label} FEHRR glyph breakdown drifted from {FONT_MANIFEST_REL}: "
                f"documented {num_s}/{den_s} ({pct_s}%), expected {total_fehrr:,}/{total_glyphs:,} ({expected_fehrr_pct}%)"
            )
    _check_int_pattern(
        "FEHRR glyph count",
        r"(?<![#\d,])`?(?<!#)(\d[\d,]*)`?\s+(?:`?laqieer/)?FEHRR(?:\s+glyphs?)?\b",
        total_fehrr,
        required=False,
    )
    for pct_s in re.findall(r"FEHRR-first\s+CJK\s+fonts\s*\(\s*`?(\d+(?:\.\d+)?)%`?\s+reuse", raw_text):
        if pct_s != expected_fehrr_pct:
            raise M13VerificationError(
                f"{doc_label} FEHRR reuse percentage drifted from {FONT_MANIFEST_REL}: "
                f"documented {pct_s}%, expected {expected_fehrr_pct}%"
            )

    expected_fb_pct = f"{(total_fallback * 100.0) / total_glyphs:.2f}"
    fb_ratio_matches = (
        re.findall(
            r"`laqieer/FEBuilderGBA`\s*\([^)]*?,\s*`?(?<!#)(\d[\d,]*)\s*/\s*(\d[\d,]*)`?\s+aligned\s+slots,\s*`?(\d+(?:\.\d+)?)%`?\s*\)",
            raw_text,
        )
        + re.findall(
            r"(?<![#\d,])`?(?<!#)(\d[\d,]*)\s*/\s*(\d[\d,]*)`?\s*\(\s*`?(\d+(?:\.\d+)?)%`?\s*\)\**\s+fallback\s+glyphs\b",
            raw_text,
        )
    )
    if not fb_ratio_matches:
        raise M13VerificationError(
            f"{doc_label} missing documented FEBuilderGBA fallback glyph breakdown "
            f"(expected {total_fallback:,} / {total_glyphs:,}, {expected_fb_pct}%)"
        )
    for num_s, den_s, pct_s in fb_ratio_matches:
        if (
            _parse_doc_count_token(num_s) != total_fallback
            or _parse_doc_count_token(den_s) != total_glyphs
            or pct_s != expected_fb_pct
        ):
            raise M13VerificationError(
                f"{doc_label} FEBuilderGBA fallback breakdown drifted from {FONT_MANIFEST_REL}: "
                f"documented {num_s}/{den_s} ({pct_s}%), expected {total_fallback:,}/{total_glyphs:,} ({expected_fb_pct}%)"
            )
    _check_int_pattern(
        "FEBuilderGBA fallback glyph count",
        r"(?<![#\d,])`?(?<!#)(\d[\d,]*)`?\s+FEBuilderGBA\s+fallback\b",
        total_fallback,
        required=False,
    )
    for tot_s, fehrr_s, fb_s in re.findall(
        r"font\s*\(\s*`?(?<!#)(\d[\d,]*)`?\s+glyphs:\s*`?(?<!#)(\d[\d,]*)`?\s+FEHRR\s*\+\s*`?(?<!#)(\d[\d,]*)`?\s+FEBuilderGBA\s+fallback\s*\)",
        raw_text,
    ):
        if (
            _parse_doc_count_token(tot_s) != total_glyphs
            or _parse_doc_count_token(fehrr_s) != total_fehrr
            or _parse_doc_count_token(fb_s) != total_fallback
        ):
            raise M13VerificationError(
                f"{doc_label} font summary drifted from {FONT_MANIFEST_REL}: "
                f"documented ({tot_s}, {fehrr_s}, {fb_s}), expected ({total_glyphs:,}, {total_fehrr:,}, {total_fallback:,})"
            )

    _check_int_pattern(
        "total portrait package count",
        r"(?<![#\d,])`?(?<!#)(\d[\d,]*)`?\s+(?:total\s+packages|portrait\s+packages)\s+in\s+`examples/restoration-of-grado/assets/manifest\.json`",
        total_portraits,
    )
    _check_int_pattern("generated original portrait count", r"(?<![#\d,])`?(?<!#)(\d[\d,]*)`?\s+newly\s+created\b", generated_portraits)
    _check_int_pattern(
        "generated portrait count phrase",
        r"(?<![#\d,])`?(?<!#)(\d[\d,]*)`?\s+generated\s+portraits?\b",
        generated_portraits,
        required=False,
    )
    alias_matches = (
        re.findall(
            r"(?<![#\d,])`?(?<!#)(\d[\d,]*)`?\s+returning\s+FE8\s+characters\s*\(([^)]+)\)\s+use\s+`existing-components`\s+aliases",
            raw_text,
        )
        + re.findall(
            r"(?<![#\d,])`?(?<!#)(\d[\d,]*)`?\s+`existing-components`\s+FE8\s+aliases\s*\(([^)]+)\)",
            raw_text,
        )
    )
    if not alias_matches:
        raise M13VerificationError(
            f"{doc_label} missing documented existing-components portrait alias breakdown "
            f"(expected {aliased_portraits}: {sorted(alias_symbols)})"
        )
    for cnt_s, names_s in alias_matches:
        doc_syms = frozenset(re.findall(r"`([^`]+)`", names_s))
        if _parse_doc_count_token(cnt_s) != aliased_portraits or doc_syms != alias_symbols:
            raise M13VerificationError(
                f"{doc_label} existing-components portrait alias breakdown drifted from {ASSET_MANIFEST_REL}: "
                f"documented count={cnt_s!r} symbols={sorted(doc_syms)}, "
                f"expected count={aliased_portraits} symbols={sorted(alias_symbols)}"
            )
    for tot_s, alias_s, gen_s in re.findall(
        r"portrait\s*\(\s*`?(\d[\d,]*)`?\s+packages:\s*`?(\d[\d,]*)`?\s+aliases\s*\+\s*`?(\d[\d,]*)`?\s+generated\b",
        raw_text,
    ):
        if (
            _parse_doc_count_token(tot_s) != total_portraits
            or _parse_doc_count_token(alias_s) != aliased_portraits
            or _parse_doc_count_token(gen_s) != generated_portraits
        ):
            raise M13VerificationError(
                f"{doc_label} portrait summary drifted from {ASSET_MANIFEST_REL}: "
                f"documented ({tot_s}, {alias_s}, {gen_s}), expected ({total_portraits}, {aliased_portraits}, {generated_portraits})"
            )

    _check_int_pattern(
        "#325 early original portrait count",
        r"\bthe\s+(one|two|three|four|five|six|seven|eight|nine|ten|`?\d[\d,]*`?)\s+`#325`\s+early\s+CH00/CH02\s+portrait",
        len(early_325_portraits),
    )
    for _pid, char_code, portrait_id, symbol in early_325_portraits:
        entry_pat = (
            rf"\*\*`{re.escape(char_code)}`\*\*\s*\(\s*`0x{portrait_id:X}`\s*/\s*`{portrait_id}`,\s*"
            rf"`{re.escape(symbol)}`\s*\)"
        )
        if not re.search(entry_pat, raw_text):
            raise M13VerificationError(
                f"{doc_label} missing or mismatched #325 portrait entry for {char_code} "
                f"(expected 0x{portrait_id:X}/{portrait_id}, {symbol})"
            )
    _check_int_pattern(
        "remaining original Grado cast portrait count",
        r"\bremaining\s+`?(\d[\d,]*)`?\s+original\s+Grado\s+cast\s+portraits\b",
        generated_portraits - len(early_325_portraits),
        required=False,
    )


def check_m13_release_docs_and_registry(
    repo_root: Path = REPO_ROOT,
    *,
    notices_path: Path | None = None,
    m13_doc_path: Path | None = None,
) -> dict[str, Any]:
    """Validate registry.json, documentation-inventory.md, 5 Grado profiles, font & portrait
    provenance manifests, complete 32-issue dependency documentation, and NOTICES/README."""
    repo_root = repo_root.resolve()
    resolved_notices_path = notices_path.resolve() if notices_path is not None else (repo_root / NOTICES_REL)
    resolved_m13_doc_path = m13_doc_path.resolve() if m13_doc_path is not None else (repo_root / M13_DOC_REL)

    reg_findings = check_docs.check_test_case_registry(str(repo_root))
    if reg_findings:
        raise M13VerificationError(f"docs/test-cases/registry.json failed check_docs: {reg_findings[0]}")

    reg_data = json.loads((repo_root / REGISTRY_REL).read_text(encoding="utf-8"))
    if M13_FEATURE_ID not in reg_data.get("coverage", {}).get("expected_feature_ids", []):
        raise M13VerificationError(f"{M13_FEATURE_ID!r} missing from coverage.expected_feature_ids")
    m13_feat = {f["id"]: f for f in reg_data.get("features", [])}.get(M13_FEATURE_ID)
    if not isinstance(m13_feat, Mapping) or m13_feat.get("reference") != M13_DOC_REL.as_posix() or M13_CASE_ID not in m13_feat.get("required_cases", []):
        raise M13VerificationError(f"missing or malformed {M13_FEATURE_ID} feature entry: {m13_feat}")

    cases_by_id = {c["id"]: c for c in reg_data.get("cases", [])}
    missing_cases = [cid for cid in EXPECTED_GRADO_CASE_SEQUENCE if cid not in cases_by_id]
    if missing_cases:
        raise M13VerificationError(f"missing Grado milestone cases in registry.json: {missing_cases}")
    for cid in EXPECTED_GRADO_CASE_SEQUENCE:
        if not (repo_root / cases_by_id[cid]["document"]).is_file():
            raise M13VerificationError(f"case {cid} points to missing document {cases_by_id[cid]['document']}")

    m13_case = cases_by_id[M13_CASE_ID]
    m13_text = resolved_m13_doc_path.read_text(encoding="utf-8")
    m13_slugs = check_docs.compute_heading_slugs(check_docs.strip_fenced_blocks(m13_text))
    if m13_case.get("document") != M13_DOC_REL.as_posix() or m13_case.get("anchor") not in m13_slugs:
        raise M13VerificationError(f"{M13_CASE_ID} document or anchor mismatch in {REGISTRY_REL}")

    inv_entries, inv_errors = check_docs.parse_inventory(str(repo_root))
    if inv_errors:
        raise M13VerificationError(f"documentation-inventory.md parse errors: {inv_errors}")
    missing_docs = [p for p in EXPECTED_GRADO_DOC_PATHS if p not in inv_entries]
    if missing_docs:
        raise M13VerificationError(f"Grado docs missing from documentation-inventory.md: {missing_docs}")
    non_current = [p for p in EXPECTED_GRADO_DOC_PATHS if inv_entries[p].status != "current"]
    if non_current:
        raise M13VerificationError(f"Grado docs with non-current status in inventory: {non_current}")

    resolved_profiles: dict[str, dict[str, Any]] = {}
    for prof, expected in SUPPORTED_PROFILE_CONTRACTS.items():
        ident = load_identity(
            repo_root / "config.mk", config_preset="release", abi="aapcs", rom_size=None,
            repo_root=repo_root, project="restoration-of-grado", project_profile=prof,
        ).to_dict()
        for key, exp_val in expected.items():
            if ident.get(key) != exp_val:
                raise M13VerificationError(f"profile {prof} mismatch for {key}: got {ident.get(key)!r}, expected {exp_val!r}")
        fp = ident.get("config_fingerprint")
        if not isinstance(fp, str) or len(fp) != 16:
            raise M13VerificationError(f"profile {prof} missing 16-char config_fingerprint")
        resolved_profiles[prof] = {k: ident[k] for k in ("rom_size_bytes", "enabled_locales", "default_locale_id", "save_compat_epoch", "config_fingerprint")}

    font_manifest = json.loads((repo_root / FONT_MANIFEST_REL).read_text(encoding="utf-8"))
    font_assets = font_manifest.get("assets", {})
    total_glyphs = total_fehrr = total_fallback = 0
    slot_glyph_counts: dict[str, int] = {}
    slot_fallback_counts: dict[str, int] = {}
    for slot in ("ja.system", "ja.talk", "zh-Hans.system", "zh-Hans.talk"):
        entry = font_assets.get(slot)
        if not isinstance(entry, dict) or entry["source_priority"]["fehrr_glyph_count"] + entry["source_priority"]["febuilder_fallback_glyph_count"] != entry["glyph_count"]:
            raise M13VerificationError(f"invalid font slot {slot!r} in {FONT_MANIFEST_REL}")
        slot_glyph_counts[slot] = entry["glyph_count"]
        slot_fallback_counts[slot] = entry["source_priority"]["febuilder_fallback_glyph_count"]
        total_glyphs += entry["glyph_count"]
        total_fehrr += entry["source_priority"]["fehrr_glyph_count"]
        total_fallback += entry["source_priority"]["febuilder_fallback_glyph_count"]
    aligned_font_bytes = font_manifest.get("rom_budget", {}).get("total_aligned_bytes")
    if not _is_strict_int(aligned_font_bytes) or aligned_font_bytes <= 0:
        raise M13VerificationError(f"invalid total_aligned_bytes in {FONT_MANIFEST_REL}")

    asset_manifest = json.loads((repo_root / ASSET_MANIFEST_REL).read_text(encoding="utf-8"))
    portrait_assets = {a["id"]: a for a in asset_manifest.get("assets", []) if isinstance(a, dict) and a.get("kind") == "formatted-portrait-package"}
    generated_portraits = aliased_portraits = 0
    alias_symbols: set[str] = set()
    for pid, asset in portrait_assets.items():
        meta_rel = next((s for s in asset.get("sources", []) if s.endswith("metadata.json")), None)
        if meta_rel is None or not (repo_root / meta_rel).is_file():
            raise M13VerificationError(f"portrait {pid} missing metadata.json")
        mode = json.loads((repo_root / meta_rel).read_text(encoding="utf-8")).get("alias", {}).get("mode", "generated")
        if mode == "existing-components":
            aliased_portraits += 1
            sym = asset.get("ownership", {}).get("symbol")
            if not isinstance(sym, str) or not sym.strip():
                raise M13VerificationError(f"aliased portrait {pid} missing ownership.symbol")
            alias_symbols.add(sym.strip())
        elif mode == "generated":
            generated_portraits += 1
        else:
            raise M13VerificationError(f"unexpected portrait alias mode {mode!r} for {pid}")
    early_325_portraits: list[tuple[str, str, int, str]] = []
    for pid, char_code in REQUIRED_EARLY_ORIGINAL_PORTRAITS:
        asset = portrait_assets.get(pid) or {}
        origin = asset.get("provenance", {}).get("origin", "")
        ownership = asset.get("ownership") or {}
        portrait_id = ownership.get("portraitId")
        symbol = ownership.get("symbol")
        if (
            pid not in portrait_assets
            or "#534" not in origin
            or char_code not in origin
            or not _is_strict_int(portrait_id)
            or not isinstance(symbol, str)
            or not symbol.strip()
        ):
            raise M13VerificationError(f"portrait {pid} missing or lacks #534/{char_code} attribution")
        early_325_portraits.append((pid, char_code, portrait_id, symbol.strip()))

    notices_text = resolved_notices_path.read_text(encoding="utf-8")
    notices_slugs = check_docs.compute_heading_slugs(check_docs.strip_fenced_blocks(notices_text))
    if len(notices_slugs) < 5:
        raise M13VerificationError(f"{NOTICES_REL} missing required notice sections (found {len(notices_slugs)})")

    formatted_glyphs = f"{total_glyphs:,}"
    for doc_label, raw_text in ((NOTICES_REL.as_posix(), notices_text), (M13_DOC_REL.as_posix(), m13_text)):
        for rule_name, pat in _FABRICATED_POST_MERGE_DOC_PATTERNS:
            if pat.search(raw_text):
                raise M13VerificationError(f"pre-merge doc {doc_label} contains fabricated value ({rule_name})")
        if formatted_glyphs not in raw_text:
            raise M13VerificationError(f"{doc_label} glyph count drifted from {FONT_MANIFEST_REL} ({formatted_glyphs})")
        for _, char_code in REQUIRED_EARLY_ORIGINAL_PORTRAITS:
            if char_code not in raw_text:
                raise M13VerificationError(f"{doc_label} missing #325 portrait attribution for {char_code}")
        for required_ref in ("FEHRR", "FEBuilderGBA", "Noto CJK", "#534", "waiting-for-manual-testing"):
            if required_ref not in raw_text:
                raise M13VerificationError(f"{doc_label} missing required reference {required_ref!r}")
        _verify_documented_provenance_counts(
            doc_label,
            raw_text,
            total_glyphs=total_glyphs,
            total_fehrr=total_fehrr,
            total_fallback=total_fallback,
            aligned_font_bytes=aligned_font_bytes,
            slot_glyph_counts=slot_glyph_counts,
            slot_fallback_counts=slot_fallback_counts,
            total_portraits=len(portrait_assets),
            generated_portraits=generated_portraits,
            aliased_portraits=aliased_portraits,
            alias_symbols=frozenset(alias_symbols),
            early_325_portraits=early_325_portraits,
        )

    for prof in SUPPORTED_PROFILE_CONTRACTS:
        if prof not in m13_text:
            raise M13VerificationError(f"{M13_DOC_REL} missing supported profile {prof!r}")
    missing_doc_deps = [issue for issue in REQUIRED_DEPENDENT_ISSUES if issue not in m13_text]
    if missing_doc_deps:
        raise M13VerificationError(f"{M13_DOC_REL} missing documented dependent issues: {missing_doc_deps}")

    return {
        "status": "ok",
        "registry_cases_verified": len(EXPECTED_GRADO_CASE_SEQUENCE),
        "inventory_docs_verified": len(EXPECTED_GRADO_DOC_PATHS),
        "profiles_verified": resolved_profiles,
        "font_provenance": {"total_glyphs": total_glyphs, "fehrr_glyphs": total_fehrr, "febuilder_fallback_glyphs": total_fallback, "total_aligned_bytes": aligned_font_bytes},
        "portrait_provenance": {"total_packages": len(portrait_assets), "generated_original_packages": generated_portraits, "existing_components_aliases": aliased_portraits, "early_325_portraits": [c for _, c in REQUIRED_EARLY_ORIGINAL_PORTRAITS]},
        "m13_doc_headings": len(m13_slugs),
        "notices_headings": len(notices_slugs),
    }


# =============================================================================
# 3. Completed-Worktree Cleanup Planner Integration & Reconciliation
# =============================================================================
def _reject_fabricated_freed_bytes(obj: Any, *, path_label: str) -> None:
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            if isinstance(key, str) and key.lower() in FORBIDDEN_FREED_BYTE_KEYS:
                raise M13VerificationError(f"fabricated freed-byte field {key!r} is forbidden in {path_label}")
            _reject_fabricated_freed_bytes(value, path_label=f"{path_label}.{key}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _reject_fabricated_freed_bytes(item, path_label=f"{path_label}[{idx}]")


def validate_worktree_cleanup_plan(
    report: Mapping[str, Any],
    *,
    active_paths: Sequence[str | Path] = (),
    dirty_or_ambiguous_paths: Sequence[str | Path] = (),
    allow_apply_mode: bool = False,
) -> dict[str, Any]:
    """Validate a scripts/workflow_pilot/worktree_cleanup.py report."""
    if not isinstance(report, Mapping):
        raise M13VerificationError("worktree cleanup report must be an object")
    _reject_fabricated_freed_bytes(report, path_label="worktree_cleanup")

    mode = report.get("mode")
    allowed_modes = {"dry-run", "apply"} if allow_apply_mode else {"dry-run"}
    if mode not in allowed_modes:
        raise M13VerificationError(f"worktree cleanup mode {mode!r} not permitted (expected {sorted(allowed_modes)})")

    results = report.get("results")
    if not isinstance(results, list) or not results:
        raise M13VerificationError("worktree cleanup report must include non-empty results list")

    protected = {str(Path(p).resolve()) for p in (*active_paths, *dirty_or_ambiguous_paths)}
    allowed_decisions = {"retained", "removed"} if mode == "apply" else {"retained", "eligible"}
    retained = eligible = removed = 0
    unapplied_eligible: list[str] = []
    seen: set[str] = set()

    for idx, row in enumerate(results):
        if not isinstance(row, Mapping):
            raise M13VerificationError(f"worktree cleanup results[{idx}] must be an object")
        wpath = row.get("path")
        if not isinstance(wpath, str) or not wpath or not Path(wpath).is_absolute():
            raise M13VerificationError(f"worktree cleanup results[{idx}] has non-absolute path: {wpath!r}")
        if wpath in seen:
            raise M13VerificationError(f"duplicate worktree path in cleanup plan: {wpath}")
        seen.add(wpath)

        decision = row.get("decision")
        if decision not in allowed_decisions:
            raise M13VerificationError(f"worktree cleanup results[{idx}] ({wpath}) has disallowed decision {decision!r} in mode {mode!r}")
        reasons = row.get("reasons")
        if not isinstance(reasons, list) or not all(isinstance(r, str) and r.strip() for r in reasons):
            raise M13VerificationError(f"worktree cleanup results[{idx}] ({wpath}) has malformed reasons: {reasons!r}")
        alloc = row.get("allocated_bytes")
        if alloc is not None and (not _is_strict_int(alloc) or alloc < 0):
            raise M13VerificationError(f"worktree cleanup results[{idx}] ({wpath}) has invalid allocated_bytes: {alloc!r}")

        canon = str(Path(wpath).resolve()) if Path(wpath).exists() else wpath
        if (canon in protected or wpath in protected) and decision != "retained":
            raise M13VerificationError(f"protected active/dirty/ambiguous worktree {wpath} was marked {decision!r} instead of 'retained'")

        if decision == "retained":
            if not reasons:
                raise M13VerificationError(f"retained worktree {wpath} missing non-empty retention reasons")
            retained += 1
        elif decision == "eligible":
            if not _is_strict_int(alloc) or alloc < 0:
                raise M13VerificationError(f"eligible worktree {wpath} missing observed non-negative allocated_bytes")
            eligible += 1
            unapplied_eligible.append(wpath)
        else:
            if not _is_strict_int(alloc) or alloc < 0:
                raise M13VerificationError(f"removed worktree {wpath} missing observed non-negative allocated_bytes")
            removed += 1

    return {
        "status": "ok", "mode": mode, "repository": report.get("repository"), "total_assessed": len(results),
        "retained_count": retained, "eligible_count": eligible, "removed_count": removed,
        "unapplied_eligible_paths": unapplied_eligible, "fabricated_freed_bytes_present": False,
        "results": [{"path": r["path"], "decision": r["decision"], "reasons": list(r["reasons"]), "allocated_bytes": r["allocated_bytes"]} for r in results],
    }


def check_m13_worktree_cleanup_plan(
    repo_root: Path = REPO_ROOT,
    *,
    targets: Sequence[str | Path] | None = None,
    preserve: Sequence[str | Path] = (),
    dirty_or_ambiguous_paths: Sequence[str | Path] = (),
    github_adapter: worktree_cleanup.GitHub | None = None,
    all_registered: bool = False,
) -> dict[str, Any]:
    """Run scripts/workflow_pilot/worktree_cleanup.py strictly in read-only dry-run mode."""
    repo_root = repo_root.resolve()
    preserve_paths = list(dict.fromkeys([repo_root, *(Path(item).resolve() for item in preserve)]))
    try:
        repo = worktree_cleanup.Repository(repo_root, preserve_paths)
        all_inventory = worktree_cleanup.inventory(repo.root)
        if targets is not None:
            selected = [str(Path(t).resolve()) for t in targets]
        elif all_registered:
            selected = []
        else:
            selected = list(dict.fromkeys([str(repo.root), *(p for p, r in all_inventory.items() if r.get("branch") == "refs/heads/master")]))
        api = github_adapter if github_adapter is not None else worktree_cleanup.GitHub(repo.root)
        raw_report = worktree_cleanup.cleanup(repo, api, targets=selected, apply=False)
    except (worktree_cleanup.Retain, OSError) as err:
        raise M13VerificationError(f"worktree_cleanup read-only planner failed: {err}") from err

    active_list = list(preserve_paths) + [Path(p) for p, r in all_inventory.items() if r.get("branch") == "refs/heads/master"]
    validated = validate_worktree_cleanup_plan(
        raw_report, active_paths=active_list, dirty_or_ambiguous_paths=dirty_or_ambiguous_paths, allow_apply_mode=False
    )
    validated["registered_worktree_count"] = len(all_inventory)
    return validated


def _execute_worktree_cleanup_apply_cli(
    repo_root: Path,
    targets: Sequence[str],
    preserve_paths: Sequence[Path],
) -> dict[str, Any]:
    """Invoke the repository's real scripts/workflow_pilot/worktree_cleanup.py --apply helper."""
    if not targets:
        raise M13VerificationError("worktree_cleanup --apply requires at least one explicit --target")
    if not preserve_paths:
        raise M13VerificationError("worktree_cleanup --apply requires explicit --preserve paths")
    cmd = [
        sys.executable, "-m", "scripts.workflow_pilot.worktree_cleanup",
        "--repository-root", str(repo_root), "--apply",
    ]
    for p in preserve_paths:
        cmd.extend(["--preserve", str(p)])
    for t in targets:
        cmd.extend(["--target", str(t)])
    clean_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    try:
        cp = subprocess.run(cmd, cwd=REPO_ROOT, env=clean_env, capture_output=True, text=True, timeout=180, check=False)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise M13VerificationError(f"worktree_cleanup --apply failed to execute: {err}") from err
    if cp.returncode not in (0, 1):
        detail = (cp.stderr.strip() or cp.stdout.strip() or f"exit {cp.returncode}")[:400]
        raise M13VerificationError(f"worktree_cleanup --apply exited {cp.returncode}: {detail}")
    try:
        parsed = json.loads(cp.stdout)
    except ValueError as err:
        raise M13VerificationError(f"worktree_cleanup --apply produced invalid JSON: {err}") from err
    if not isinstance(parsed, Mapping) or parsed.get("mode") != "apply":
        raise M13VerificationError("worktree_cleanup --apply did not return an apply-mode report")
    return dict(parsed)


def _reconcile_authoritative_worktree_cleanup(
    submitted_plan: Mapping[str, Any],
    wt_observation: Any,
    *,
    active_paths: Sequence[str | Path] = (),
    dirty_or_ambiguous_paths: Sequence[str | Path] = (),
) -> dict[str, Any]:
    """Reconcile submitted worktree_cleanup report against all currently registered worktrees and
    never accept unobserved caller 'removed' claims without a live --apply helper observation."""
    blockers: list[str] = []
    missing_from_report: list[str] = []
    live_eligible: list[str] = []
    still_reg_removed: list[str] = []
    unreg_retained: list[str] = []
    unverified_removals: list[str] = []
    applied_eligible: list[str] = []
    registered_sorted: list[str] = []
    validated_live: dict[str, Any] | None = None
    validated_apply: dict[str, Any] | None = None
    observed_removed: dict[str, Mapping[str, Any]] = {}
    reg_set: set[str] = set()
    apply_skipped = False
    apply_skip_reasons: list[str] = []

    if not isinstance(wt_observation, Mapping):
        blockers.append("authoritative all-registered worktree_cleanup observation missing")
    else:
        if wt_observation.get("apply_skipped_due_to_completion_gate_failure") is True:
            apply_skipped = True
            raw_skip = wt_observation.get("apply_skip_reasons")
            if isinstance(raw_skip, list):
                apply_skip_reasons = [str(r).strip() for r in raw_skip if isinstance(r, str) and r.strip()]
            blockers.append(
                "opt-in worktree_cleanup --apply skipped because coordinator completion gates failed"
                + (": " + "; ".join(apply_skip_reasons[:4]) if apply_skip_reasons else "")
            )
        if isinstance(wt_observation.get("error"), str) and wt_observation["error"].strip():
            blockers.append(f"authoritative worktree_cleanup observation failed: {wt_observation['error'].strip()}")

        raw_reg = wt_observation.get("registered_worktrees")
        if not isinstance(raw_reg, list) or not raw_reg or not all(isinstance(p, str) and p and Path(p).is_absolute() for p in raw_reg) or len(set(raw_reg)) != len(raw_reg):
            blockers.append("authoritative registered_worktrees list missing or malformed")
        else:
            reg_set = set(raw_reg)
            registered_sorted = sorted(reg_set)

        if not isinstance(wt_observation.get("live_plan"), Mapping):
            blockers.append("authoritative live all-registered worktree_cleanup plan missing")
        else:
            try:
                validated_live = validate_worktree_cleanup_plan(
                    wt_observation["live_plan"], active_paths=active_paths, dirty_or_ambiguous_paths=dirty_or_ambiguous_paths, allow_apply_mode=False
                )
            except M13VerificationError as err:
                blockers.append(f"authoritative live worktree_cleanup plan invalid: {err}")

        if wt_observation.get("observed_apply_report") is not None:
            try:
                v_apply = validate_worktree_cleanup_plan(
                    wt_observation["observed_apply_report"], active_paths=active_paths, dirty_or_ambiguous_paths=dirty_or_ambiguous_paths, allow_apply_mode=True
                )
                if v_apply["mode"] != "apply":
                    blockers.append("observed_apply_report must have mode == 'apply'")
                elif validated_live and v_apply.get("repository") and validated_live.get("repository") and v_apply["repository"] != validated_live["repository"]:
                    blockers.append("observed_apply_report repository mismatches live worktree observation")
                else:
                    validated_apply = v_apply
                    observed_removed = {r["path"]: r for r in v_apply["results"] if r["decision"] == "removed"}
            except M13VerificationError as err:
                blockers.append(f"authoritative observed_apply_report invalid: {err}")

        if validated_live is not None and reg_set:
            live_by_path = {r["path"]: r for r in validated_live["results"]}
            if unassessed := sorted(reg_set - set(live_by_path)):
                blockers.append("live planner omitted registered worktree(s): " + ", ".join(unassessed))
            if extra_live := sorted(set(live_by_path) - reg_set):
                blockers.append("live planner included unregistered path(s): " + ", ".join(extra_live))

            for wpath in sorted(observed_removed):
                if wpath in reg_set:
                    still_reg_removed.append(wpath)
                    blockers.append(f"worktree {wpath} reported 'removed' by worktree_cleanup --apply is still registered in Git")

            for wpath in registered_sorted:
                lrow = live_by_path.get(wpath)
                if lrow and lrow["decision"] == "eligible":
                    live_eligible.append(wpath)
                    blockers.append(f"live registered worktree {wpath} is freshly assessed as 'eligible' (cleanup unapplied)")
                elif lrow and lrow["decision"] != "retained":
                    blockers.append(f"live registered worktree {wpath} has unexpected disposition {lrow['decision']!r}")

            sub_by_path = {r["path"]: r for r in submitted_plan["results"]}
            for wpath in registered_sorted:
                srow = sub_by_path.get(wpath)
                if srow is None:
                    missing_from_report.append(wpath)
                    blockers.append(f"registered worktree {wpath} is missing from submitted worktree_cleanup report")
                elif srow["decision"] == "removed":
                    if wpath not in still_reg_removed:
                        still_reg_removed.append(wpath)
                    blockers.append(f"worktree {wpath} marked 'removed' in submitted report is still registered in Git")
                elif srow["decision"] != "retained":
                    blockers.append(f"registered worktree {wpath} has non-retained submitted decision {srow['decision']!r}")

            for wpath, srow in sorted(sub_by_path.items()):
                if wpath in reg_set:
                    continue
                if srow["decision"] == "retained":
                    unreg_retained.append(wpath)
                    blockers.append(f"submitted 'retained' worktree {wpath} is not currently registered in Git")
                elif srow["decision"] == "removed":
                    obs_rem = observed_removed.get(wpath)
                    if obs_rem is None or srow["allocated_bytes"] != obs_rem["allocated_bytes"] or srow["reasons"] != obs_rem["reasons"]:
                        unverified_removals.append(wpath)
                        detail = (
                            "has no live worktree_cleanup --apply observation"
                            if obs_rem is None
                            else f"allocated_bytes={srow['allocated_bytes']} mismatches observed --apply allocated_bytes={obs_rem['allocated_bytes']}"
                        )
                        blockers.append(f"unverified_historical_removal: worktree {wpath} claimed 'removed' {detail}")
                elif srow["decision"] == "eligible":
                    obs_rem = observed_removed.get(wpath)
                    if obs_rem is not None and srow["allocated_bytes"] == obs_rem["allocated_bytes"]:
                        applied_eligible.append(wpath)

    remaining_unapplied_eligible: list[str] = []
    for sub_elig in submitted_plan.get("unapplied_eligible_paths", ()):
        if sub_elig in applied_eligible:
            continue
        remaining_unapplied_eligible.append(sub_elig)
        if sub_elig not in live_eligible:
            live_eligible.append(sub_elig)
        blockers.append(f"submitted worktree_cleanup report has unapplied 'eligible' target {sub_elig}")

    return {
        "verified": len(blockers) == 0, "mode": "authoritative_all_registered", "registered_worktrees": registered_sorted,
        "live_plan": validated_live, "observed_apply_report": validated_apply,
        "verified_applied_removals": sorted(observed_removed.keys()),
        "apply_skipped_due_to_completion_gate_failure": apply_skipped,
        "apply_skip_reasons": apply_skip_reasons,
        "missing_from_report": missing_from_report, "live_eligible_worktrees": live_eligible,
        "remaining_unapplied_eligible_worktrees": remaining_unapplied_eligible,
        "still_registered_removed_worktrees": still_reg_removed, "unregistered_retained_worktrees": unreg_retained,
        "unverified_historical_removals": unverified_removals, "blockers": blockers,
    }


# =============================================================================
# 4. Data-Driven Manual-Testing Handoff Validator & Timeline Reconciler
# =============================================================================
def _load_manual_handoff_contract(repo_root: Path) -> dict[str, Any]:
    path = repo_root / MANUAL_HANDOFF_CONTRACT_REL
    if not path.is_file():
        raise M13VerificationError(f"missing manual-testing handoff contract: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, Mapping) or raw.get("schema") != "fe8.manual-testing-handoff.v1":
            raise M13VerificationError(f"unexpected schema in {MANUAL_HANDOFF_CONTRACT_REL}")
        act, comp_section = raw["activation"], raw["completion"]
        comp = comp_section["comment"]
        open_pr_val = comp_section.get("open_pr_head_validation")
        if not isinstance(open_pr_val, Mapping) or open_pr_val.get("must_equal_activation_commit") is not True or open_pr_val.get("changed_head_requires_fresh_handoff") is not True:
            raise M13VerificationError(f"{MANUAL_HANDOFF_CONTRACT_REL} missing required completion.open_pr_head_validation contract")
        own_exc = comp_section.get("ownership_exception")
        if (
            not isinstance(own_exc, Mapping)
            or not isinstance(own_exc.get("flag"), str)
            or not own_exc["flag"].strip()
            or not isinstance(own_exc.get("reason_field"), str)
            or not own_exc["reason_field"].strip()
            or own_exc.get("required_when_true") is not True
            or own_exc.get("forbidden_when_false") is not True
        ):
            raise M13VerificationError(f"{MANUAL_HANDOFF_CONTRACT_REL} missing required completion.ownership_exception contract")
        remove_label = comp_section.get("remove_label")
        remove_temp_assignee = comp_section.get("remove_temporary_assignee")
        if not isinstance(remove_label, str) or remove_label != act["label"]:
            raise M13VerificationError(f"{MANUAL_HANDOFF_CONTRACT_REL} completion.remove_label mismatch: {remove_label!r}")
        if not isinstance(remove_temp_assignee, str) or not remove_temp_assignee.strip():
            raise M13VerificationError(f"{MANUAL_HANDOFF_CONTRACT_REL} missing completion.remove_temporary_assignee")
        queue = raw.get("queue")
        if not isinstance(queue, Mapping):
            raise M13VerificationError(f"{MANUAL_HANDOFF_CONTRACT_REL} missing required queue contract")
        contract = {
            "schema": raw["schema"], "waiting_label": act["label"], "owner_login": act["assignee"].strip(),
            "activation_targets": tuple(act.get("targets") or ()),
            "activation_required_per_target": act["comment"].get("required_per_target") is True,
            "activation_mention": act["comment"]["mention"].strip(), "activation_fields": dict(act["comment"]["fields"]),
            "completion_fields": dict(comp["fields"]),
            "completion_required_per_cleanup_target": comp.get("required_per_cleanup_target") is True,
            "bind_to_activation_fields": tuple(comp["bind_to_activation_fields"]),
            "accepted_shapes": tuple(comp["fields"]["evidence_url"]["accepted_shapes"]),
            "allowed_outcomes": frozenset(comp["fields"]["outcome"]["enum"]), "accepted_outcome": comp["cleanup_allowed_outcome"],
            "open_pr_head_validation": dict(open_pr_val),
            "remove_label": remove_label,
            "remove_label_from": tuple(comp_section.get("remove_label_from") or ()),
            "remove_temporary_assignee": remove_temp_assignee.strip(),
            "remove_temporary_assignee_from": tuple(comp_section.get("remove_temporary_assignee_from") or ()),
            "unless_other_ownership": comp_section.get("unless_other_ownership") is True,
            "ownership_exception": {
                "flag": own_exc["flag"].strip(),
                "reason_field": own_exc["reason_field"].strip(),
                "required_when_true": own_exc["required_when_true"] is True,
                "forbidden_when_false": own_exc["forbidden_when_false"] is True,
            },
            "issue_only_when_no_open_implementation_pr": queue.get("issue_only_when_no_open_implementation_pr") is True,
            "require_every_linked_open_implementation_pr": queue.get("require_every_linked_open_implementation_pr") is True,
            "exclude_closed_implementation_prs": queue.get("exclude_closed_implementation_prs") is True,
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
        raise M13VerificationError(f"malformed {MANUAL_HANDOFF_CONTRACT_REL}: {err}") from err
    if not contract["owner_login"] or not contract["activation_mention"] or not {"case_id", "commit"}.issubset(contract["bind_to_activation_fields"]):
        raise M13VerificationError(f"{MANUAL_HANDOFF_CONTRACT_REL} missing required owner/mention/binding fields")
    if not {"originating_issue", "each_open_implementation_pr"}.issubset(contract["activation_targets"]):
        raise M13VerificationError(f"{MANUAL_HANDOFF_CONTRACT_REL} missing required activation.targets")
    if not contract["activation_required_per_target"] or not contract["completion_required_per_cleanup_target"] or not contract["require_every_linked_open_implementation_pr"]:
        raise M13VerificationError(f"{MANUAL_HANDOFF_CONTRACT_REL} missing required per-target/open-PR/cleanup contract flags")
    if unknown := [s for s in contract["accepted_shapes"] if s not in GITHUB_EVIDENCE_URL_PATTERNS]:
        raise M13VerificationError(f"{MANUAL_HANDOFF_CONTRACT_REL} declares unsupported shapes: {unknown}")
    return contract


def _match_github_evidence_url(value: Any, accepted_shapes: Sequence[str]) -> str | None:
    if not isinstance(value, str):
        return None
    for shape in accepted_shapes:
        if (pat := GITHUB_EVIDENCE_URL_PATTERNS.get(shape)) and pat.fullmatch(value):
            return shape
    return None


def _parse_github_comment_url(url: Any, *, expected_repo: str) -> dict[str, Any] | None:
    if not isinstance(url, str):
        return None
    m = _GITHUB_COMMENT_URL_RE.fullmatch(url)
    if m is None:
        return None
    repo_name, target_type, num_s, frag, cid_s = m.groups()
    if repo_name != expected_repo or (frag == "discussion_r" and target_type != "pull"):
        return None
    t_num, cid = int(num_s), int(cid_s)
    is_review = frag == "discussion_r"
    return {
        "kind": "pull_review_comment" if is_review else "issue_comment", "repo": repo_name,
        "target_type": target_type, "target_number": t_num, "comment_id": cid,
        "endpoint": f"repos/{repo_name}/{'pulls' if is_review else 'issues'}/comments/{cid}",
        "timeline_comments_endpoint": f"repos/{repo_name}/issues/{t_num}/comments",
    }


def _strip_md_scalar(raw: str) -> str:
    val = raw.strip()
    changed = True
    while changed and len(val) >= 2:
        changed = False
        for left, right in (("**", "**"), ("__", "__"), ("`", "`"), ('"', '"'), ("'", "'"), ("<", ">")):
            if val.startswith(left) and val.endswith(right) and len(val) > len(left) + len(right):
                inner = val[len(left) : len(val) - len(right)]
                if left not in inner and right not in inner:
                    val, changed = inner.strip(), True
                    break
    return val


def _advance_ws_columns(line: str, idx: int, col: int) -> tuple[int, int]:
    """Advance past spaces/tabs starting at (idx, col) and return (new_col, new_idx)
    using CommonMark §2.2 4-column tab stops."""
    while idx < len(line):
        ch = line[idx]
        if ch == " ":
            col += 1
            idx += 1
        elif ch == "\t":
            col += 4 - (col % 4)
            idx += 1
        else:
            break
    return col, idx


def _leading_indent_columns(line: str) -> tuple[int, int]:
    """Return (indent_columns, first_non_ws_index) expanding tabs to 4-column stops (CommonMark §2.2)."""
    return _advance_ws_columns(line, 0, 0)


def _parse_manual_criteria_value(raw_val: Any, *, allow_multiple: bool) -> tuple[frozenset[str] | None, list[str]]:
    """Parse and strictly validate manual_criterion (single) or manual_criteria (list/CSV)."""
    field_name = "manual_criteria" if allow_multiple else "manual_criterion"
    if not allow_multiple:
        if not isinstance(raw_val, str):
            return None, [f"{field_name}: expected string in {list(REQUIRED_MANUAL_CRITERIA)!r}, got {type(raw_val).__name__}"]
        val = _strip_md_scalar(raw_val)
        if val not in _REQUIRED_MANUAL_CRITERIA_SET:
            return None, [f"{field_name}={val!r} not in allowed manual criteria {list(REQUIRED_MANUAL_CRITERIA)!r}"]
        return frozenset({val}), []

    items: list[Any]
    if isinstance(raw_val, list):
        items = raw_val
    elif isinstance(raw_val, str):
        s = _strip_md_scalar(raw_val)
        if not s:
            return None, [f"{field_name}: must list at least one criterion from {list(REQUIRED_MANUAL_CRITERIA)!r}"]
        if s.startswith("[") or s.endswith("]"):
            if not (s.startswith("[") and s.endswith("]")):
                return None, [f"{field_name}={raw_val!r}: unbalanced brackets"]
            try:
                decoded = json.loads(s)
            except ValueError:
                inner = s[1:-1].strip()
                if not inner:
                    return None, [f"{field_name}: must list at least one criterion from {list(REQUIRED_MANUAL_CRITERIA)!r}"]
                items = [part.strip() for part in inner.split(",")]
            else:
                if not isinstance(decoded, list):
                    return None, [f"{field_name}: expected list of manual criteria"]
                items = decoded
        else:
            items = [part.strip() for part in s.split(",")]
    else:
        return None, [f"{field_name}: expected string or list of criteria, got {type(raw_val).__name__}"]

    if not items:
        return None, [f"{field_name}: must list at least one criterion from {list(REQUIRED_MANUAL_CRITERIA)!r}"]

    parsed: set[str] = set()
    errs: list[str] = []
    for item in items:
        if not isinstance(item, str):
            errs.append(f"{field_name}: invalid non-string criterion {item!r}")
            continue
        tok = _strip_md_scalar(item)
        if tok not in _REQUIRED_MANUAL_CRITERIA_SET:
            errs.append(f"{field_name}: unknown or invalid manual criterion {tok!r} (allowed: {list(REQUIRED_MANUAL_CRITERIA)!r})")
            continue
        if tok in parsed:
            errs.append(f"{field_name}: duplicate manual criterion {tok!r}")
            continue
        parsed.add(tok)
    if errs:
        return None, errs
    return frozenset(parsed), []


def _extract_declared_manual_criteria(
    fields: Mapping[str, Any], *, required: bool = True
) -> tuple[frozenset[str] | None, list[str]]:
    """Extract and cross-check declared manual_criterion / manual_criteria from parsed handoff fields."""
    has_single = "manual_criterion" in fields and fields["manual_criterion"] is not None
    has_multi = "manual_criteria" in fields and fields["manual_criteria"] is not None
    if not has_single and not has_multi:
        if required:
            return None, [
                "missing required manual_criterion/manual_criteria declaration "
                f"(must cover {list(REQUIRED_MANUAL_CRITERIA)!r})"
            ]
        return None, []
    errs: list[str] = []
    single_set: frozenset[str] | None = None
    multi_set: frozenset[str] | None = None
    if has_single:
        single_set, s_errs = _parse_manual_criteria_value(fields["manual_criterion"], allow_multiple=False)
        errs.extend(s_errs)
    if has_multi:
        multi_set, m_errs = _parse_manual_criteria_value(fields["manual_criteria"], allow_multiple=True)
        errs.extend(m_errs)
    if errs:
        return None, errs
    if single_set is not None and multi_set is not None and single_set != multi_set:
        return None, [
            f"conflicting manual_criterion={sorted(single_set)!r} and manual_criteria={sorted(multi_set)!r} declarations"
        ]
    return (single_set if single_set is not None else multi_set), []


def _normalize_comment_field(key: str, raw_val: Any) -> Any:
    if key in ("merge_hold", "closure_hold", "other_ownership"):
        if type(raw_val) is bool:
            return raw_val
        if isinstance(raw_val, str) and (low := _strip_md_scalar(raw_val).lower()) in ("true", "false"):
            return low == "true"
        return raw_val
    if key == "steps" and isinstance(raw_val, list):
        return [_strip_md_scalar(x) if isinstance(x, str) else x for x in raw_val]
    if key == "manual_criteria":
        parsed, errs = _parse_manual_criteria_value(raw_val, allow_multiple=True)
        if not errs and parsed is not None:
            return [c for c in REQUIRED_MANUAL_CRITERIA if c in parsed]
        return raw_val
    return _strip_md_scalar(raw_val) if isinstance(raw_val, str) else raw_val


_ASCII_PUNCT = frozenset(r"""!"#$%&'()*+,-./:;<=>?@[\]^_`{|}~""")
_ASCII_ALPHA = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
_ASCII_ALNUM = _ASCII_ALPHA | frozenset("0123456789")
_AUTOLINK_RE = re.compile(r"<[A-Za-z][A-Za-z0-9+.-]{1,31}:[^\s<>]*>")
_HTML_BLOCK_T1_T2_START_RE = re.compile(
    r"^(?:<(?:pre|script|style|textarea)(?:[\s/>]|$)|<!--|<\?|<!\[CDATA\[|<![A-Za-z])",
    re.IGNORECASE,
)


def _normalize_link_label(label: str) -> str:
    """Normalize a CommonMark §4.7 link label (trim, collapse whitespace runs, casefold)."""
    return re.sub(r"[ \t\n]+", " ", label.strip()).casefold()


def _list_marker_can_interrupt_paragraph(rest: str) -> bool:
    """CommonMark §5.2: an empty list item cannot interrupt a paragraph, and an ordered list
    marker can interrupt a paragraph ONLY when its start number is 1 (`1.`, `1)`, `01.`, ...)."""
    return _THEMATIC_BREAK_RE.match(rest) is None and _LIST_INTERRUPT_RE.match(rest) is not None


def _line_interrupts_paragraph(indent: int, rest: str) -> bool:
    """Return True iff a line at (indent, rest) interrupts a CommonMark paragraph."""
    if not rest:
        return True
    if indent > 3:
        return False
    return (
        rest.startswith(">")
        or _THEMATIC_BREAK_RE.match(rest) is not None
        or _ATX_HEADING_RE.match(rest) is not None
        or _BT_FENCE_OPEN_RE.match(rest) is not None
        or _TILDE_FENCE_OPEN_RE.match(rest) is not None
        or _list_marker_can_interrupt_paragraph(rest)
        or _HTML_BLOCK_INTERRUPT_RE.match(rest) is not None
    )


def _strip_blockquote_prefix(line: str, *, start_col: int = 0) -> tuple[bool, str]:
    """Strip an optional <=3-space-indented '>' marker and optional single following space
    (expanding a following tab to 4-column stops per CommonMark §2.2/§5.1)."""
    col_after_ws, idx = _advance_ws_columns(line, 0, start_col)
    if col_after_ws - start_col > 3 or idx >= len(line) or line[idx] != ">":
        return False, line
    col = col_after_ws + 1
    nxt = idx + 1
    if nxt < len(line):
        if line[nxt] == " ":
            return True, line[nxt + 1 :]
        if line[nxt] == "\t":
            rem = (4 - (col % 4)) - 1
            return True, (" " * rem) + line[nxt + 1 :]
    return True, line[nxt:]


def _advance_blockquote_state(
    inner: str,
    *,
    was_in_para: bool,
    bq_fence_char: str | None,
    bq_fence_len: int,
) -> tuple[bool, str | None, int]:
    """Inspect the text after the outermost '>' of a blockquote line (unwrapping nested '>' and
    list-item prefixes) and return (in_blockquote_para, bq_fence_char, bq_fence_len)."""
    cur = inner
    while True:
        stripped, nxt = _strip_blockquote_prefix(cur)
        if not stripped:
            break
        cur = nxt

    in_indent, in_idx = _leading_indent_columns(cur)
    in_rest = cur[in_idx:]

    if bq_fence_char is not None:
        if (
            in_indent <= 3
            and in_rest.startswith(bq_fence_char * bq_fence_len)
            and not in_rest.lstrip(bq_fence_char).strip(" \t")
        ):
            return False, None, 0
        return False, bq_fence_char, bq_fence_len

    if not in_rest:
        return False, None, 0
    if in_indent <= 3 and _THEMATIC_BREAK_RE.match(in_rest) is not None:
        return False, None, 0

    while in_indent <= 3 and (m_list := _LIST_ITEM_PREFIX_RE.match(in_rest)) is not None:
        cur = in_rest[len(m_list.group(0)) :]
        while True:
            stripped, nxt = _strip_blockquote_prefix(cur)
            if not stripped:
                break
            cur = nxt
        in_indent, in_idx = _leading_indent_columns(cur)
        in_rest = cur[in_idx:]
        if in_indent <= 3 and _THEMATIC_BREAK_RE.match(in_rest) is not None:
            return False, None, 0

    if not in_rest:
        return False, None, 0
    if in_indent <= 3:
        if (m_bt := _BT_FENCE_OPEN_RE.match(in_rest)) is not None:
            return False, "`", len(m_bt.group(1))
        if (m_ti := _TILDE_FENCE_OPEN_RE.match(in_rest)) is not None:
            return False, "~", len(m_ti.group(1))
        if (
            _THEMATIC_BREAK_RE.match(in_rest) is not None
            or _ATX_HEADING_RE.match(in_rest) is not None
            or _HTML_BLOCK_INTERRUPT_RE.match(in_rest) is not None
            or (was_in_para and _SETEXT_UNDERLINE_RE.match(in_rest) is not None)
        ):
            return False, None, 0
        return True, None, 0
    return was_in_para, None, 0


def _consume_html_open_tag_end(
    text: str, start: int, quote: str | None = None
) -> tuple[int, bool, str | None]:
    """Advance past an HTML opening tag's attributes and closing `>` on `text`, preserving
    unfinished opening-tag and quoted-attribute state across line breaks.
    Returns `(new_index, still_in_open_tag, open_quote)`."""
    i = start
    n = len(text)
    while i < n:
        ch = text[i]
        if quote is not None:
            if ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
        elif ch == ">":
            return i + 1, False, None
        i += 1
    return n, True, quote


def _match_cm_html_open_tag(text: str, start: int) -> int | None:
    """Linear O(n) CommonMark §6.6 HTML open-tag matcher (`<tagname [attrs] [/]>`).
    Uses strictly ASCII tag/attribute character classes per CommonMark §6.6.
    Returns the index immediately after `>`, or None if unclosed or syntactically invalid."""
    n = len(text)
    if start + 2 > n or text[start] != "<" or text[start + 1] not in _ASCII_ALPHA:
        return None
    i = start + 2
    while i < n and (text[i] in _ASCII_ALNUM or text[i] == "-"):
        i += 1
    while i < n:
        ws_start = i
        nl_run = 0
        while i < n and text[i] in (" ", "\t", "\n"):
            if text[i] == "\n":
                nl_run += 1
                if nl_run >= 2:
                    return None
            i += 1
        if i >= n:
            return None
        if text[i] == ">":
            return i + 1
        if text[i] == "/" and i + 1 < n and text[i + 1] == ">":
            return i + 2
        if i == ws_start:
            return None
        ch = text[i]
        if not (ch in _ASCII_ALPHA or ch in ("_", ":")):
            return None
        i += 1
        while i < n and (text[i] in _ASCII_ALNUM or text[i] in ("_", ".", ":", "-")):
            i += 1
        # Optional `= value` attribute specification.
        eq_scan = i
        nl_run = 0
        while eq_scan < n and text[eq_scan] in (" ", "\t", "\n"):
            if text[eq_scan] == "\n":
                nl_run += 1
                if nl_run >= 2:
                    return None
            eq_scan += 1
        if eq_scan < n and text[eq_scan] == "=":
            i = eq_scan + 1
            nl_run = 0
            while i < n and text[i] in (" ", "\t", "\n"):
                if text[i] == "\n":
                    nl_run += 1
                    if nl_run >= 2:
                        return None
                i += 1
            if i >= n:
                return None
            if text[i] in ('"', "'"):
                q = text[i]
                i += 1
                blank_run = 0
                while i < n and text[i] != q:
                    if text[i] == "\n":
                        blank_run += 1
                        if blank_run >= 2:
                            return None
                    elif text[i] not in (" ", "\t"):
                        blank_run = 0
                    i += 1
                if i >= n:
                    return None
                i += 1
            else:
                val_start = i
                while i < n and text[i] not in (" ", "\t", "\n", '"', "'", "=", "<", ">", "`"):
                    i += 1
                if i == val_start:
                    return None
    return None


def _match_cm_html_close_tag(text: str, start: int) -> int | None:
    """Linear O(n) CommonMark §6.6 HTML closing-tag matcher (`</tagname[ws]>`)."""
    n = len(text)
    if start + 3 > n or text[start : start + 2] != "</" or text[start + 2] not in _ASCII_ALPHA:
        return None
    i = start + 3
    while i < n and (text[i] in _ASCII_ALNUM or text[i] == "-"):
        i += 1
    nl_run = 0
    while i < n and text[i] in (" ", "\t", "\n"):
        if text[i] == "\n":
            nl_run += 1
            if nl_run >= 2:
                return None
        i += 1
    return i + 1 if i < n and text[i] == ">" else None


def _consume_markdown_link_parens(
    text: str, open_paren: int, *, allow_newlines: bool = False
) -> int | None:
    """If `text[open_paren:]` is a valid CommonMark §6.3 inline link `(dest [title])`,
    return the index immediately after its closing `)`, else None."""
    n = len(text)
    if open_paren >= n or text[open_paren] != "(":
        return None
    ws_chars = (" ", "\t", "\n") if allow_newlines else (" ", "\t")

    def _skip_ws(pos: int) -> int | None:
        nl_run = 0
        while pos < n and text[pos] in ws_chars:
            if text[pos] == "\n":
                nl_run += 1
                if nl_run >= 2:
                    return None
            pos += 1
        return pos

    j = _skip_ws(open_paren + 1)
    if j is None or j >= n:
        return None
    if text[j] == ")":
        return j + 1
    if text[j] == "<":
        j += 1
        while j < n and text[j] != ">":
            if text[j] == "\n":
                return None
            if text[j] == "\\" and j + 1 < n and text[j + 1] != "\n":
                j += 2
                continue
            if text[j] == "<":
                return None
            j += 1
        if j >= n or text[j] != ">":
            return None
        j += 1
    else:
        pdepth = 0
        while j < n and text[j] not in (" ", "\t", "\n"):
            ch = text[j]
            if ch == "\\" and j + 1 < n and text[j + 1] != "\n":
                j += 2
                continue
            if ch == "(":
                pdepth += 1
            elif ch == ")":
                if pdepth == 0:
                    return j + 1
                pdepth -= 1
            j += 1
        if pdepth != 0:
            return None
    had_ws_after_dest = j < n and text[j] in ws_chars
    j = _skip_ws(j)
    if j is None or j >= n:
        return None
    if text[j] == ")":
        return j + 1
    if had_ws_after_dest and text[j] in ('"', "'", "("):
        close_ch = ")" if text[j] == "(" else text[j]
        j += 1
        blank_run = 0
        while j < n and text[j] != close_ch:
            if text[j] == "\n":
                if not allow_newlines:
                    return None
                blank_run += 1
                if blank_run >= 2:
                    return None
                j += 1
                continue
            if text[j] not in (" ", "\t"):
                blank_run = 0
            if text[j] == "\\" and j + 1 < n and text[j + 1] != "\n":
                j += 2
                continue
            if close_ch == ")" and text[j] == "(":
                return None
            j += 1
        if j >= n or text[j] != close_ch:
            return None
        j += 1
    j = _skip_ws(j)
    if j is not None and j < n and text[j] == ")":
        return j + 1
    return None


def _consume_ref_label_brackets(text: str, open_bracket: int) -> tuple[int, str] | None:
    """If `text[open_bracket:]` is a CommonMark link label `[...]` (max 999 chars, no unescaped
    `[` or `]`, no blank lines), return `(index_after_close_bracket, normalized_label)`, else None."""
    n = len(text)
    if open_bracket >= n or text[open_bracket] != "[":
        return None
    j = open_bracket + 1
    limit = min(n, j + 1000)
    blank_run = 0
    while j < limit:
        ch = text[j]
        if ch == "\n":
            blank_run += 1
            if blank_run >= 2:
                return None
            j += 1
            continue
        if ch not in (" ", "\t"):
            blank_run = 0
        if ch == "\\" and j + 1 < limit:
            j += 2
            continue
        if ch == "[":
            return None
        if ch == "]":
            return j + 1, _normalize_link_label(text[open_bracket + 1 : j])
        j += 1
    return None


def _consume_markdown_link_ref_def(text: str, start: int) -> tuple[int, str] | None:
    """If `text[start:]` begins a CommonMark §4.7 link reference definition
    `[label]: dest [title]` (possibly spanning lines with no blank lines), return
    `(end_index, normalized_label)`, else None."""
    n = len(text)
    p0 = start
    spaces = 0
    while p0 < n and text[p0] == " " and spaces < 3:
        p0 += 1
        spaces += 1
    lbl_res = _consume_ref_label_brackets(text, p0)
    if lbl_res is None:
        return None
    after_lbl, norm_label = lbl_res
    if not norm_label or after_lbl >= n or text[after_lbl] != ":":
        return None
    j = after_lbl + 1
    while j < n and text[j] in (" ", "\t"):
        j += 1
    if j < n and text[j] == "\n":
        j += 1
        while j < n and text[j] in (" ", "\t"):
            j += 1
    if j >= n or text[j] == "\n":
        return None
    if text[j] == "<":
        j += 1
        while j < n and text[j] != ">":
            if text[j] == "\n":
                return None
            if text[j] == "\\" and j + 1 < n and text[j + 1] != "\n":
                j += 2
                continue
            if text[j] == "<":
                return None
            j += 1
        if j >= n or text[j] != ">":
            return None
        j += 1
    else:
        dest_start = j
        while j < n and text[j] not in (" ", "\t", "\n"):
            j += 1
        if j == dest_start:
            return None
    after_dest = j
    k = j
    while k < n and text[k] in (" ", "\t"):
        k += 1
    dest_line_end = k if (k >= n or text[k] == "\n") else None
    tpos = k
    on_next_line = False
    if tpos < n and text[tpos] == "\n":
        on_next_line = True
        tpos += 1
        while tpos < n and text[tpos] in (" ", "\t"):
            tpos += 1
    if (tpos > after_dest) and tpos < n and text[tpos] in ('"', "'", "("):
        close_ch = ")" if text[tpos] == "(" else text[tpos]
        p = tpos + 1
        blank_run = 0
        valid_title = True
        while p < n and text[p] != close_ch:
            if text[p] == "\n":
                blank_run += 1
                if blank_run >= 2:
                    valid_title = False
                    break
                p += 1
                continue
            if text[p] not in (" ", "\t"):
                blank_run = 0
            if text[p] == "\\" and p + 1 < n and text[p + 1] != "\n":
                p += 2
                continue
            if close_ch == ")" and text[p] == "(":
                valid_title = False
                break
            p += 1
        if valid_title and p < n and text[p] == close_ch:
            p += 1
            while p < n and text[p] in (" ", "\t"):
                p += 1
            if p >= n or text[p] == "\n":
                return p, norm_label
        if on_next_line and dest_line_end is not None:
            return dest_line_end, norm_label
        return None
    return (dest_line_end, norm_label) if dest_line_end is not None else None


def _advance_open_html_on_line(
    line: str,
    html_mode: str,
    html_depth: int,
    html_open_tag: bool,
    html_attr_quote: str | None,
) -> tuple[str, str | None, int, bool, str | None]:
    """Advance an already-open multi-paragraph HTML comment, processing instruction, declaration,
    CDATA section, or code/raw-text block across `line`.
    Returns `(remaining_tail_after_close, new_mode, new_depth, new_open_tag, new_attr_quote)`."""
    simple_terminators = {"comment": "-->", "pi": "?>", "cdata": "]]>", "decl": ">"}
    if html_mode in simple_terminators:
        term = simple_terminators[html_mode]
        end = line.find(term)
        if end == -1:
            return "", html_mode, html_depth, False, None
        return line[end + len(term) :], None, 0, False, None

    i = 0
    if html_open_tag:
        i, html_open_tag, html_attr_quote = _consume_html_open_tag_end(line, 0, html_attr_quote)
        if html_open_tag:
            return "", html_mode, html_depth, True, html_attr_quote

    close_pat = _HTML_CLOSE_TAG_PATS[html_mode]
    open_pat = _HTML_OPEN_TAG_PATS.get(html_mode)
    n = len(line)
    while i < n:
        m_close = close_pat.search(line, i)
        if open_pat is not None:
            m_open = open_pat.search(line, i)
            if m_open is not None and (m_close is None or m_open.start() < m_close.start()):
                html_depth += 1
                i, html_open_tag, html_attr_quote = _consume_html_open_tag_end(
                    line, m_open.end(), None
                )
                if html_open_tag:
                    return "", html_mode, html_depth, True, html_attr_quote
                continue
        if m_close is None:
            return "", html_mode, html_depth, False, None
        i = m_close.end()
        html_depth -= 1
        if html_depth <= 0:
            return line[i:], None, 0, False, None
    return "", html_mode, html_depth, False, None


def _strip_indent_columns(line: str, max_cols: int) -> str:
    """Remove up to `max_cols` leading indentation columns from `line` (expanding tabs to 4-col stops)."""
    col = 0
    idx = 0
    n = len(line)
    while idx < n and col < max_cols:
        ch = line[idx]
        if ch == " ":
            col += 1
            idx += 1
        elif ch == "\t":
            tab_stop = 4 - (col % 4)
            if col + tab_stop <= max_cols:
                col += tab_stop
                idx += 1
            else:
                rem = (col + tab_stop) - max_cols
                return (" " * rem) + line[idx + 1 :]
        else:
            break
    return line[idx:]


def _collect_document_ref_defs(text: str, _depth: int = 0) -> frozenset[str]:
    """Collect all CommonMark §4.7 link reference definition labels across top-level paragraphs
    and nested containers (blockquotes and list items) while excluding fenced code blocks,
    indented code blocks, and HTML blocks."""
    if _depth > 32 or "[" not in text or ":" not in text:
        return frozenset()
    defs: set[str] = set()
    lines = text.splitlines()
    n_lines = len(lines)
    idx = 0
    para_lines: list[str] = []

    def _flush_defs() -> None:
        if not para_lines:
            return
        para_text = "\n".join(para_lines)
        para_lines.clear()
        pos = 0
        n_p = len(para_text)
        while pos < n_p:
            res = _consume_markdown_link_ref_def(para_text, pos)
            if res is None:
                break
            ref_end, norm_label = res
            defs.add(norm_label)
            pos = ref_end
            if pos < n_p and para_text[pos] == "\n":
                pos += 1

    while idx < n_lines:
        raw_line = lines[idx]
        indent, first_non_ws = _leading_indent_columns(raw_line)
        rest = raw_line[first_non_ws:]
        if not rest:
            _flush_defs()
            idx += 1
            continue

        # Indented code block (only when not interrupting an open paragraph).
        if indent >= 4:
            if para_lines:
                para_lines.append(raw_line)
            idx += 1
            continue

        # Fenced code block.
        m_bt = _BT_FENCE_OPEN_RE.match(rest)
        m_ti = _TILDE_FENCE_OPEN_RE.match(rest) if m_bt is None else None
        if m_bt is not None or m_ti is not None:
            _flush_defs()
            f_ch = "`" if m_bt is not None else "~"
            f_len = len((m_bt or m_ti).group(1))  # type: ignore[union-attr]
            idx += 1
            while idx < n_lines:
                ci, cf = _leading_indent_columns(lines[idx])
                cr = lines[idx][cf:]
                idx += 1
                if ci <= 3 and cr.startswith(f_ch * f_len) and not cr.lstrip(f_ch).strip(" \t"):
                    break
            continue

        # CommonMark §4.6 Type 1 & 2 HTML blocks (`<pre>`, `<script>`, `<style>`, `<textarea>`, `<!--`).
        if _HTML_BLOCK_T1_T2_START_RE.match(rest) is not None:
            _flush_defs()
            _, unclosed = _strip_paragraph_inlines(
                raw_line, multiline_code_only=True, strip_leading_link_defs=False
            )
            idx += 1
            if unclosed is not None:
                h_mode, h_depth, h_open, h_quote = unclosed
                while idx < n_lines and h_mode is not None:
                    _, h_mode, h_depth, h_open, h_quote = _advance_open_html_on_line(
                        lines[idx], h_mode, h_depth, h_open, h_quote
                    )
                    idx += 1
            continue

        # Setext underline / ATX heading / thematic break / Type 6 HTML block boundary.
        if (
            (para_lines and _SETEXT_UNDERLINE_RE.match(rest) is not None)
            or _THEMATIC_BREAK_RE.match(rest) is not None
            or _ATX_HEADING_RE.match(rest) is not None
        ):
            _flush_defs()
            idx += 1
            continue
        if para_lines and _HTML_BLOCK_INTERRUPT_RE.match(rest) is not None:
            _flush_defs()

        # Blockquote container (`>` + lazy continuations): peel `>` and recurse.
        if rest.startswith(">"):
            _flush_defs()
            bq_lines: list[str] = []
            in_bq_para = False
            bq_fc: str | None = None
            bq_fl = 0
            while idx < n_lines:
                bi, bf = _leading_indent_columns(lines[idx])
                br = lines[idx][bf:]
                if bi <= 3 and br.startswith(">"):
                    _, inner = _strip_blockquote_prefix(lines[idx][bf:], start_col=bi)
                    bq_lines.append(inner)
                    in_bq_para, bq_fc, bq_fl = _advance_blockquote_state(
                        inner, was_in_para=in_bq_para, bq_fence_char=bq_fc, bq_fence_len=bq_fl
                    )
                    idx += 1
                    continue
                if in_bq_para and not _line_interrupts_paragraph(bi, br):
                    bq_lines.append(lines[idx])
                    idx += 1
                    continue
                break
            defs.update(_collect_document_ref_defs("\n".join(bq_lines), _depth + 1))
            continue

        # List item container: peel marker + content_col indent and recurse.
        if _THEMATIC_BREAK_RE.match(rest) is None and (m_lm := _LIST_MARKER_RE.match(rest)) is not None:
            if not para_lines or _list_marker_can_interrupt_paragraph(rest):
                _flush_defs()
                marker = m_lm.group(1)
                after_idx = first_non_ws + len(marker)
                after_col = indent + len(marker)
                next_col, next_idx = _advance_ws_columns(raw_line, after_idx, after_col)
                spaces_after = next_col - after_col
                if next_idx >= len(raw_line):
                    content_col = after_col + 1
                    item_lines = [""]
                elif spaces_after >= 5:
                    content_col = after_col + 1
                    item_lines = [(" " * (next_col - content_col)) + raw_line[next_idx:]]
                else:
                    content_col = next_col
                    item_lines = [raw_line[next_idx:]]
                idx += 1
                while idx < n_lines:
                    li, lf = _leading_indent_columns(lines[idx])
                    lr = lines[idx][lf:]
                    if not lr:
                        item_lines.append("")
                        idx += 1
                        continue
                    if li >= content_col:
                        item_lines.append(_strip_indent_columns(lines[idx], content_col))
                        idx += 1
                        continue
                    break
                defs.update(_collect_document_ref_defs("\n".join(item_lines), _depth + 1))
                continue

        para_lines.append(raw_line)
        idx += 1

    _flush_defs()
    return frozenset(defs)


def _match_markdown_image(para: str, start: int, ref_defs: frozenset[str]) -> int | None:
    """If `para[start:]` begins a valid CommonMark inline or reference image
    (`![alt](dest [title])`, `![alt][ref]`, `![alt][]`, or `![alt]`), return the index
    immediately after the image without letting HTML tokens inside the alt label leak
    HTML-stripping state."""
    n = len(para)
    if start + 2 > n or para[start : start + 2] != "![":
        return None
    j = start + 2
    depth = 0
    while j < n:
        ch = para[j]
        if ch == "\\" and j + 1 < n and para[j + 1] in _ASCII_PUNCT:
            j += 2
            continue
        if ch == "`":
            run_end = j
            while run_end < n and para[run_end] == "`":
                run_end += 1
            tick_len = run_end - j
            k = run_end
            close_end = -1
            while k < n:
                if para[k] != "`":
                    k += 1
                    continue
                ce = k
                while ce < n and para[ce] == "`":
                    ce += 1
                if ce - k == tick_len:
                    close_end = ce
                    break
                k = ce
            j = close_end if close_end != -1 else run_end
            continue
        if ch == "<":
            m_auto = _AUTOLINK_RE.match(para, j)
            if m_auto is not None:
                j = m_auto.end()
                continue
            if para.startswith("<!--", j):
                if para.startswith("<!-->", j):
                    j += 5
                    continue
                if para.startswith("<!--->", j):
                    j += 6
                    continue
                cend = para.find("-->", j + 4)
                if cend != -1:
                    j = cend + 3
                    continue
                j += 1
                continue
            if para.startswith("<?", j):
                pend = para.find("?>", j + 2)
                j = (pend + 2) if pend != -1 else (j + 1)
                continue
            if para.startswith("<![CDATA[", j):
                cdend = para.find("]]>", j + 9)
                j = (cdend + 3) if cdend != -1 else (j + 1)
                continue
            if para.startswith("<!", j) and j + 2 < n and para[j + 2] in _ASCII_ALPHA:
                dend = para.find(">", j + 3)
                j = (dend + 1) if dend != -1 else (j + 1)
                continue
            end_tag = _match_cm_html_open_tag(para, j)
            if end_tag is not None:
                j = end_tag
                continue
            end_cls = _match_cm_html_close_tag(para, j)
            if end_cls is not None:
                j = end_cls
                continue
            j += 1
            continue
        if ch == "[":
            depth += 1
            j += 1
            continue
        if ch == "]":
            if depth > 0:
                depth -= 1
                j += 1
                continue
            # Found the matching `]` closing `![` at index `j`.
            if j + 1 < n and para[j + 1] == "(":
                return _consume_markdown_link_parens(para, j + 1, allow_newlines=True)
            if ref_defs:
                if j + 1 < n and para[j + 1] == "[":
                    ref_br = _consume_ref_label_brackets(para, j + 1)
                    if ref_br is not None:
                        ref_end, ref_key = ref_br
                        if ref_key == "":
                            norm_lbl = _normalize_link_label(para[start + 2 : j])
                            if norm_lbl and norm_lbl in ref_defs:
                                return ref_end
                        elif ref_key in ref_defs:
                            return ref_end
                else:
                    norm_lbl = _normalize_link_label(para[start + 2 : j])
                    if norm_lbl and norm_lbl in ref_defs:
                        return j + 1
            return None
        j += 1
    return None


def _strip_paragraph_inlines(
    para: str,
    *,
    multiline_code_only: bool,
    strip_leading_link_defs: bool = True,
    ref_defs: frozenset[str] = frozenset(),
) -> tuple[str, tuple[str, int, bool, str | None] | None]:
    """Single-pass CommonMark §6 inline scanner for one complete paragraph or leaf block.

    - Strips leading CommonMark §4.7 link reference definitions (`[label]: dest [title]`).
    - Strips backtick code spans (all lengths; preserving single-line spans when
      `multiline_code_only=True` and replacing multiline spans with `\\x00`-marked lines).
    - Strips inline and reference images (`![alt](dest)`, `![alt][ref]`, `![alt][]`, `![alt]`)
      atomically so HTML tokens inside image alt text never leak HTML-stripping state and
      image alt attributes never count as prose evidence.
    - Strips HTML comments (`<!-- ... -->`, including short `<!-->` / `<!--->`) and HTML
      code/raw-text blocks (`<pre>`, `<code>`, `<textarea>`, `<script>`, `<style>`), returning
      any unclosed multi-paragraph HTML state so the block scanner skips across blank lines.
    - Strips ordinary CommonMark §6.6 HTML open/close tags AND their attributes from the
      evidence stream while preserving their parser-state shielding.
    - Recognizes inline and reference links (`[label](dest [title])`, `[label][ref]`,
      `[label][]`, `[label]`) ONLY after a valid matched opening bracket (respecting escapes,
      code spans, HTML tags, and no-nested-links rules), excluding destinations/titles."""
    n = len(para)
    out: list[str] = []
    i = 0

    if strip_leading_link_defs:
        while i < n:
            ref_res = _consume_markdown_link_ref_def(para, i)
            if ref_res is None:
                break
            ref_end, _ = ref_res
            nl_count = para[i:ref_end].count("\n")
            if nl_count:
                out.append("\n" * nl_count)
            i = ref_end
            if i < n and para[i] == "\n":
                out.append("\n")
                i += 1

    # Stack of active link bracket openers: [out_index, "link", active, label_raw_start].
    open_brackets: list[list[Any]] = []

    def _placeholder(span: str) -> str:
        nl = span.count("\n")
        return ("\n" * nl) if nl else " "

    while i < n:
        ch = para[i]
        if ch == "\\" and i + 1 < n and para[i + 1] in _ASCII_PUNCT:
            out.append(para[i : i + 2])
            i += 2
            continue

        if ch == "`":
            run_end = i
            while run_end < n and para[run_end] == "`":
                run_end += 1
            tick_len = run_end - i
            j = run_end
            close_end = -1
            while j < n:
                if para[j] != "`":
                    j += 1
                    continue
                cand_end = j
                while cand_end < n and para[cand_end] == "`":
                    cand_end += 1
                if cand_end - j == tick_len:
                    close_end = cand_end
                    break
                j = cand_end
            if close_end != -1:
                span = para[i:close_end]
                nl_count = span.count("\n")
                if multiline_code_only:
                    if nl_count > 0:
                        out.append("\x00" + ("\n\x00" * nl_count))
                    else:
                        out.append(span)
                else:
                    out.append(("\n" * nl_count) + " \x00 " if nl_count else " \x00 ")
                i = close_end
            else:
                out.append(para[i:run_end])
                i = run_end
            continue

        if ch == "<":
            if para.startswith("<!--", i):
                if para.startswith("<!-->", i):
                    out.append(" ")
                    i += 5
                    continue
                if para.startswith("<!--->", i):
                    out.append(" ")
                    i += 6
                    continue
                end_idx = para.find("-->", i + 4)
                if end_idx != -1:
                    out.append(_placeholder(para[i : end_idx + 3]))
                    i = end_idx + 3
                    continue
                out.append(_placeholder(para[i:]))
                return "".join(out), ("comment", 1, False, None)

            if para.startswith("<?", i):
                end_idx = para.find("?>", i + 2)
                if end_idx != -1:
                    out.append(_placeholder(para[i : end_idx + 2]))
                    i = end_idx + 2
                    continue
                out.append(_placeholder(para[i:]))
                return "".join(out), ("pi", 1, False, None)

            if para.startswith("<![CDATA[", i):
                end_idx = para.find("]]>", i + 9)
                if end_idx != -1:
                    out.append(_placeholder(para[i : end_idx + 3]))
                    i = end_idx + 3
                    continue
                out.append(_placeholder(para[i:]))
                return "".join(out), ("cdata", 1, False, None)

            if para.startswith("<!", i) and i + 2 < n and para[i + 2] in _ASCII_ALPHA:
                end_idx = para.find(">", i + 3)
                if end_idx != -1:
                    out.append(_placeholder(para[i : end_idx + 1]))
                    i = end_idx + 1
                    continue
                out.append(_placeholder(para[i:]))
                return "".join(out), ("decl", 1, False, None)

            m_tag = _HTML_TAG_START_RE.match(para, i)
            if m_tag is not None:
                tag = m_tag.group(1).lower()
                j, still_open, attr_quote = _consume_html_open_tag_end(para, m_tag.end(), None)
                if still_open:
                    out.append(_placeholder(para[i:]))
                    return "".join(out), (tag, 1, True, attr_quote)
                depth = 1
                close_pat = _HTML_CLOSE_TAG_PATS[tag]
                open_pat = _HTML_OPEN_TAG_PATS.get(tag)
                closed_at: int | None = None
                nested_open = False
                nested_quote: str | None = None
                while j < n:
                    m_close = close_pat.search(para, j)
                    if open_pat is not None:
                        m_open = open_pat.search(para, j)
                        if m_open is not None and (m_close is None or m_open.start() < m_close.start()):
                            depth += 1
                            j, nested_open, nested_quote = _consume_html_open_tag_end(
                                para, m_open.end(), None
                            )
                            if nested_open:
                                break
                            continue
                    if m_close is None:
                        break
                    j = m_close.end()
                    depth -= 1
                    if depth <= 0:
                        closed_at = j
                        break
                if closed_at is not None:
                    out.append(_placeholder(para[i:closed_at]))
                    i = closed_at
                    continue
                out.append(_placeholder(para[i:]))
                return "".join(out), (tag, depth, nested_open, nested_quote)

            m_auto = _AUTOLINK_RE.match(para, i)
            if m_auto is not None:
                out.append(para[i : m_auto.end()])
                i = m_auto.end()
                continue

            end_ord = _match_cm_html_open_tag(para, i)
            if end_ord is not None:
                out.append(_placeholder(para[i:end_ord]))
                i = end_ord
                continue

            end_cls = _match_cm_html_close_tag(para, i)
            if end_cls is not None:
                out.append(_placeholder(para[i:end_cls]))
                i = end_cls
                continue

            out.append("<")
            i += 1
            continue

        if ch == "!" and i + 1 < n and para[i + 1] == "[":
            img_end = _match_markdown_image(para, i, ref_defs)
            if img_end is not None:
                out.append(_placeholder(para[i:img_end]))
                i = img_end
                continue
            out.append("![")
            i += 2
            continue

        if ch == "[":
            open_brackets.append([len(out), "link", True, i + 1])
            out.append("[")
            i += 1
            continue

        if ch == "]":
            if open_brackets:
                entry = open_brackets.pop()
                matched_end: int | None = None
                if entry[2]:
                    if i + 1 < n and para[i + 1] == "(":
                        matched_end = _consume_markdown_link_parens(para, i + 1, allow_newlines=True)
                    elif ref_defs:
                        if i + 1 < n and para[i + 1] == "[":
                            ref_br = _consume_ref_label_brackets(para, i + 1)
                            if ref_br is not None:
                                ref_end, ref_key = ref_br
                                if ref_key == "":
                                    norm_lbl = _normalize_link_label(para[entry[3] : i])
                                    if norm_lbl and norm_lbl in ref_defs:
                                        matched_end = ref_end
                                elif ref_key in ref_defs:
                                    matched_end = ref_end
                        else:
                            norm_lbl = _normalize_link_label(para[entry[3] : i])
                            if norm_lbl and norm_lbl in ref_defs:
                                matched_end = i + 1
                if matched_end is not None:
                    for earlier in open_brackets:
                        earlier[2] = False
                    out[entry[0]] = ""
                    nl_tail = para[i:matched_end].count("\n")
                    if nl_tail:
                        out.append("\n" * nl_tail)
                    i = matched_end
                    continue
            out.append("]")
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out), None


def _scan_markdown_outside_quotes_and_fences(
    text: str, *, strip_indented_code: bool, multiline_code_only: bool = True
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Two-phase CommonMark §3 scanner excluding complete blockquote paragraphs (both `>` lines
    and lazy continuations), fenced code blocks (3+ backtick or tilde fences, top-level or nested
    inside list items), indented code blocks (4+ columns when not interrupting an open paragraph),
    HTML comments/code/raw-text blocks, ordinary HTML tags/attributes, link reference definitions,
    inline and reference link destinations/titles and image alt attributes, and code spans.

    Returns `(events, top_level_fenced_blocks)` where events are `('line', cleaned_line)`,
    `('blank', '')`, `('block_sep', '')`, or `('skipped', '')`."""
    frozen_refs = _collect_document_ref_defs(text)
    events: list[tuple[str, str]] = []
    fenced_blocks: list[tuple[str, str]] = []
    fence_char: str | None = None
    fence_len = 0
    fence_max_close_indent = 3
    fence_container_indent = 0
    fence_info = ""
    fence_top_level = False
    fence_lines: list[str] = []
    html_mode: str | None = None
    html_depth = 0
    html_open_tag = False
    html_attr_quote: str | None = None
    in_blockquote_para = False
    bq_fence_char: str | None = None
    bq_fence_len = 0
    # Stack of active list-item containers as (content_col, has_content).
    list_indents: list[tuple[int, bool]] = []
    in_list_para = False
    para_lines: list[str] = []

    def _flush_para(*, emit_sep: bool = False) -> None:
        nonlocal html_mode, html_depth, html_open_tag, html_attr_quote
        if not para_lines:
            if emit_sep:
                events.append(("block_sep", ""))
            return
        para_text = "\n".join(para_lines)
        para_lines.clear()
        cleaned, unclosed = _strip_paragraph_inlines(
            para_text,
            multiline_code_only=multiline_code_only,
            strip_leading_link_defs=True,
            ref_defs=frozen_refs,
        )
        for ln in cleaned.split("\n"):
            events.append(("skipped", "") if not ln.strip() else ("line", ln))
        if unclosed is not None:
            html_mode, html_depth, html_open_tag, html_attr_quote = unclosed
        if emit_sep:
            events.append(("block_sep", ""))

    def _emit_leaf(raw_line: str) -> None:
        nonlocal html_mode, html_depth, html_open_tag, html_attr_quote
        cleaned, unclosed = _strip_paragraph_inlines(
            raw_line,
            multiline_code_only=multiline_code_only,
            strip_leading_link_defs=False,
            ref_defs=frozen_refs,
        )
        events.append(("skipped", "") if not cleaned.strip() else ("line", cleaned))
        events.append(("block_sep", ""))
        if unclosed is not None:
            html_mode, html_depth, html_open_tag, html_attr_quote = unclosed

    for raw_line in text.splitlines():
        if html_mode is not None:
            tail, html_mode, html_depth, html_open_tag, html_attr_quote = (
                _advance_open_html_on_line(
                    raw_line, html_mode, html_depth, html_open_tag, html_attr_quote
                )
            )
            if html_mode is not None or not tail.strip():
                in_list_para = False
                events.append(("skipped", ""))
                continue
            raw_line = tail.lstrip(" \t")

        indent, first_non_ws = _leading_indent_columns(raw_line)
        rest = raw_line[first_non_ws:]

        if fence_char is not None:
            if rest and fence_container_indent > 0 and indent < fence_container_indent:
                fence_char, fence_len, fence_max_close_indent, fence_container_indent = None, 0, 3, 0
                fence_info, fence_top_level, fence_lines = "", False, []
            else:
                if (
                    rest
                    and indent <= fence_max_close_indent
                    and rest.startswith(fence_char * fence_len)
                    and not rest.lstrip(fence_char).strip(" \t")
                ):
                    if fence_top_level:
                        fenced_blocks.append((fence_info, "\n".join(fence_lines)))
                    fence_char, fence_len, fence_max_close_indent, fence_container_indent = None, 0, 3, 0
                    fence_info, fence_top_level, fence_lines = "", False, []
                elif fence_top_level:
                    fence_lines.append(raw_line)
                continue

        if not rest:
            _flush_para()
            in_blockquote_para = False
            bq_fence_char, bq_fence_len = None, 0
            in_list_para = False
            while list_indents and not list_indents[-1][1]:
                list_indents.pop()
            events.append(("blank", ""))
            continue

        cand_depth = len(list_indents)
        while cand_depth > 0 and indent < list_indents[cand_depth - 1][0]:
            cand_depth -= 1
        eff_base = list_indents[cand_depth - 1][0] if cand_depth > 0 else 0
        eff_rel_indent = indent - eff_base

        if eff_rel_indent <= 3 and rest.startswith(">"):
            _flush_para()
            if html_mode is not None:
                tail, html_mode, html_depth, html_open_tag, html_attr_quote = (
                    _advance_open_html_on_line(
                        raw_line, html_mode, html_depth, html_open_tag, html_attr_quote
                    )
                )
                in_list_para = False
                events.append(("skipped", ""))
                if html_mode is not None or not tail.strip():
                    continue
                raw_line = tail.lstrip(" \t")
                indent, first_non_ws = _leading_indent_columns(raw_line)
                rest = raw_line[first_non_ws:]
            else:
                exited_inner_list = cand_depth < len(list_indents)
                del list_indents[cand_depth:]
                if list_indents:
                    list_indents[-1] = (list_indents[-1][0], True)
                in_list_para = False
                _, inner = _strip_blockquote_prefix(raw_line[first_non_ws:], start_col=indent)
                in_blockquote_para, bq_fence_char, bq_fence_len = _advance_blockquote_state(
                    inner,
                    was_in_para=(False if exited_inner_list else in_blockquote_para),
                    bq_fence_char=(None if exited_inner_list else bq_fence_char),
                    bq_fence_len=(0 if exited_inner_list else bq_fence_len),
                )
                events.append(("skipped", ""))
                continue

        bq_fence_char, bq_fence_len = None, 0
        if in_blockquote_para:
            if not _line_interrupts_paragraph(eff_rel_indent, rest):
                events.append(("skipped", ""))
                continue
            in_blockquote_para = False

        if cand_depth < len(list_indents):
            is_sibling_list_marker = (
                eff_rel_indent <= 3
                and _THEMATIC_BREAK_RE.match(rest) is None
                and _LIST_MARKER_RE.match(rest) is not None
            )
            if (
                in_list_para
                and not is_sibling_list_marker
                and not _line_interrupts_paragraph(eff_rel_indent, rest)
            ):
                para_lines.append(raw_line)
                continue
            _flush_para(emit_sep=True)
            if html_mode is not None:
                tail, html_mode, html_depth, html_open_tag, html_attr_quote = (
                    _advance_open_html_on_line(
                        raw_line, html_mode, html_depth, html_open_tag, html_attr_quote
                    )
                )
                in_list_para = False
                events.append(("skipped", ""))
                if html_mode is not None or not tail.strip():
                    continue
                raw_line = tail.lstrip(" \t")
                indent, first_non_ws = _leading_indent_columns(raw_line)
                rest = raw_line[first_non_ws:]
                cand_depth = len(list_indents)
                while cand_depth > 0 and indent < list_indents[cand_depth - 1][0]:
                    cand_depth -= 1
            del list_indents[cand_depth:]
            in_list_para = False

        base_col = list_indents[-1][0] if list_indents else 0
        cur_col = indent
        cur_idx = first_non_ws
        cur_rest = rest
        rel_indent = cur_col - base_col

        if rel_indent >= 4:
            if para_lines:
                # CommonMark §4.4: an indented code block cannot interrupt a paragraph.
                para_lines.append(raw_line)
                continue
            if list_indents:
                list_indents[-1] = (list_indents[-1][0], True)
            in_list_para = False
            if strip_indented_code:
                events.append(("skipped", ""))
                continue
            para_lines.append(raw_line)
            continue

        # Setext heading underline closes an open paragraph (CommonMark §4.3).
        if para_lines and rel_indent <= 3 and _SETEXT_UNDERLINE_RE.match(cur_rest) is not None:
            _flush_para(emit_sep=True)
            in_list_para = False
            if html_mode is not None:
                tail, html_mode, html_depth, html_open_tag, html_attr_quote = (
                    _advance_open_html_on_line(
                        raw_line, html_mode, html_depth, html_open_tag, html_attr_quote
                    )
                )
                events.append(("skipped", ""))
                if html_mode is not None or not tail.strip():
                    continue
                raw_line = tail.lstrip(" \t")
                para_lines.append(raw_line)
                continue
            events.append(("skipped", ""))
            continue

        # CommonMark §4.6 HTML blocks (Types 1 & 2: `<pre>`, `<script>`, `<style>`,
        # `<textarea>`, `<!--`; and Type 6 block HTML tags) interrupt an open paragraph before
        # inline scanning so literal backticks before and after an HTML block cannot pair.
        if rel_indent <= 3 and cur_rest and _HTML_BLOCK_T1_T2_START_RE.match(cur_rest) is not None:
            if para_lines:
                _flush_para(emit_sep=True)
                if html_mode is not None:
                    tail, html_mode, html_depth, html_open_tag, html_attr_quote = (
                        _advance_open_html_on_line(
                            raw_line, html_mode, html_depth, html_open_tag, html_attr_quote
                        )
                    )
                    in_list_para = False
                    events.append(("skipped", ""))
                    if html_mode is not None or not tail.strip():
                        continue
                    para_lines.append(tail.lstrip(" \t"))
                    continue
            if list_indents:
                list_indents[-1] = (list_indents[-1][0], True)
            in_list_para = False
            _emit_leaf(raw_line)
            continue

        if para_lines and rel_indent <= 3 and cur_rest and _HTML_BLOCK_INTERRUPT_RE.match(cur_rest) is not None:
            _flush_para(emit_sep=True)
            if html_mode is not None:
                tail, html_mode, html_depth, html_open_tag, html_attr_quote = (
                    _advance_open_html_on_line(
                        raw_line, html_mode, html_depth, html_open_tag, html_attr_quote
                    )
                )
                in_list_para = False
                events.append(("skipped", ""))
                if html_mode is not None or not tail.strip():
                    continue
                para_lines.append(tail.lstrip(" \t"))
                continue

        # Check whether this line starts a new list item (CommonMark §5.2: interrupting an
        # open paragraph requires a non-empty bullet or ordered marker starting at 1).
        def _can_start_list(r_ind: int, r_text: str, *, interrupting: bool) -> re.Match[str] | None:
            if r_ind > 3 or not r_text or _THEMATIC_BREAK_RE.match(r_text) is not None:
                return None
            if interrupting and not _list_marker_can_interrupt_paragraph(r_text):
                return None
            return _LIST_MARKER_RE.match(r_text)

        consumed_list_marker = False
        first_marker = _can_start_list(rel_indent, cur_rest, interrupting=bool(para_lines))
        if first_marker is not None:
            _flush_para(emit_sep=True)
            if html_mode is not None:
                tail, html_mode, html_depth, html_open_tag, html_attr_quote = (
                    _advance_open_html_on_line(
                        raw_line, html_mode, html_depth, html_open_tag, html_attr_quote
                    )
                )
                in_list_para = False
                events.append(("skipped", ""))
                if html_mode is not None or not tail.strip():
                    continue
                raw_line = tail.lstrip(" \t")
                indent, first_non_ws = _leading_indent_columns(raw_line)
                cur_col, cur_idx, cur_rest = indent, first_non_ws, raw_line[first_non_ws:]
                rel_indent = cur_col - base_col
                first_marker = _can_start_list(rel_indent, cur_rest, interrupting=False)

        m_marker = first_marker
        while m_marker is not None:
            consumed_list_marker = True
            if list_indents:
                list_indents[-1] = (list_indents[-1][0], True)
            marker = m_marker.group(1)
            after_marker_idx = cur_idx + len(marker)
            after_marker_col = cur_col + len(marker)
            next_col, next_idx = _advance_ws_columns(raw_line, after_marker_idx, after_marker_col)
            spaces_after = next_col - after_marker_col
            if next_idx >= len(raw_line):
                content_col = after_marker_col + 1
                list_indents.append((content_col, False))
                base_col = content_col
                cur_col, cur_idx, cur_rest = next_col, next_idx, ""
                rel_indent = 0
                break
            if spaces_after >= 5:
                content_col = after_marker_col + 1
                list_indents.append((content_col, True))
                base_col = content_col
                cur_col, cur_idx, cur_rest = next_col, next_idx, raw_line[next_idx:]
                rel_indent = cur_col - base_col
                break
            content_col = next_col
            list_indents.append((content_col, True))
            base_col = content_col
            cur_col, cur_idx, cur_rest = next_col, next_idx, raw_line[next_idx:]
            rel_indent = 0
            m_marker = _can_start_list(rel_indent, cur_rest, interrupting=False)

        if consumed_list_marker and rel_indent >= 4:
            in_list_para = False
            if strip_indented_code:
                events.append(("skipped", ""))
                continue
            para_lines.append(raw_line)
            continue

        if consumed_list_marker and rel_indent <= 3 and cur_rest.startswith(">"):
            in_list_para = False
            _, inner = _strip_blockquote_prefix(cur_rest, start_col=cur_col)
            in_blockquote_para, bq_fence_char, bq_fence_len = _advance_blockquote_state(
                inner, was_in_para=False, bq_fence_char=None, bq_fence_len=0
            )
            events.append(("skipped", ""))
            continue

        if rel_indent <= 3 and cur_rest:
            m_bt = _BT_FENCE_OPEN_RE.match(cur_rest)
            m_ti = _TILDE_FENCE_OPEN_RE.match(cur_rest) if m_bt is None else None
            if m_bt is not None or m_ti is not None:
                _flush_para()
                if html_mode is not None:
                    tail, html_mode, html_depth, html_open_tag, html_attr_quote = (
                        _advance_open_html_on_line(
                            raw_line, html_mode, html_depth, html_open_tag, html_attr_quote
                        )
                    )
                    in_list_para = False
                    events.append(("skipped", ""))
                    if html_mode is not None or not tail.strip():
                        continue
                    para_lines.append(tail.lstrip(" \t"))
                    continue
                if list_indents:
                    list_indents[-1] = (list_indents[-1][0], True)
                in_list_para = False
                is_top_level = not list_indents
                if m_bt is not None:
                    fence_char, fence_len = "`", len(m_bt.group(1))
                    fence_info = m_bt.group(2).strip() if is_top_level else ""
                else:
                    assert m_ti is not None
                    fence_char, fence_len = "~", len(m_ti.group(1))
                    fence_info = m_ti.group(2).strip() if is_top_level else ""
                fence_container_indent = base_col
                fence_max_close_indent = base_col + 3
                fence_top_level = is_top_level
                fence_lines = []
                events.append(("skipped", ""))
                continue

        is_leaf_block = bool(
            cur_rest
            and rel_indent <= 3
            and (
                _THEMATIC_BREAK_RE.match(cur_rest) is not None
                or _ATX_HEADING_RE.match(cur_rest) is not None
            )
        )
        if is_leaf_block:
            _flush_para(emit_sep=True)
            if html_mode is not None:
                tail, html_mode, html_depth, html_open_tag, html_attr_quote = (
                    _advance_open_html_on_line(
                        raw_line, html_mode, html_depth, html_open_tag, html_attr_quote
                    )
                )
                in_list_para = False
                events.append(("skipped", ""))
                if html_mode is not None or not tail.strip():
                    continue
                para_lines.append(tail.lstrip(" \t"))
                continue
            if list_indents:
                list_indents[-1] = (list_indents[-1][0], True)
            in_list_para = False
            _emit_leaf(raw_line)
            continue

        if list_indents:
            if cur_rest:
                list_indents[-1] = (list_indents[-1][0], True)
            in_list_para = bool(cur_rest and _HTML_BLOCK_INTERRUPT_RE.match(cur_rest) is None)
        else:
            in_list_para = False
        if cur_rest or consumed_list_marker:
            para_lines.append(raw_line)

    _flush_para()
    return events, fenced_blocks


def _loads_json_reject_duplicate_keys(text: str) -> tuple[Any, list[str]]:
    """Parse JSON strictly using object_pairs_hook, recording a conflict error for ANY duplicate
    key in any JSON object (exact duplicates on any key, or case-normalized duplicates on handoff
    keys) while preserving first-seen values so later duplicates cannot silently override earlier
    declarations."""
    dup_errors: list[str] = []

    def _object_pairs_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        seen_folded_handoff: dict[str, str] = {}
        for k, v in pairs:
            k_norm = k.strip().lower()
            is_handoff = k_norm in _HANDOFF_COMMENT_KEYS
            if k in out:
                dup_errors.append(
                    f"conflicting duplicate JSON key {(k_norm if is_handoff else k)!r} in comment body"
                )
                continue
            if is_handoff and k_norm in seen_folded_handoff:
                dup_errors.append(
                    f"conflicting duplicate JSON key {k_norm!r} in comment body"
                )
                continue
            out[k] = v
            if is_handoff:
                seen_folded_handoff[k_norm] = k
        return out

    obj = json.loads(text, object_pairs_hook=_object_pairs_hook)
    return obj, dup_errors


def _parse_handoff_comment_body(body: Any, *, mention: str = "@laqieer") -> tuple[dict[str, Any], list[str]]:
    """Parse raw JSON, top-level fenced JSON, or Markdown key:value + numbered `steps:` while
    excluding complete CommonMark blockquote paragraphs (including lazy continuations), code fences,
    indented code blocks, HTML comments/code/tags, link titles/reference definitions, and multiline
    backtick code spans (preserving single-line scalar values)."""
    if not isinstance(body, str) or not body.strip():
        return {}, ["comment body is empty"]

    parsed: dict[str, Any] = {}
    errors: list[str] = []

    def _record(key: str, raw_val: Any) -> None:
        if key not in _HANDOFF_COMMENT_KEYS:
            return
        val = _normalize_comment_field(key, raw_val)
        if key in parsed and parsed[key] != val:
            errors.append(f"conflicting duplicate field {key!r} in comment body")
        else:
            parsed[key] = val

    def _ingest_json(text: str) -> None:
        try:
            obj, dup_errs = _loads_json_reject_duplicate_keys(text)
        except ValueError:
            return
        if isinstance(obj, Mapping) and any(
            isinstance(k, str) and k.strip().lower() in _HANDOFF_COMMENT_KEYS for k in obj
        ):
            errors.extend(dup_errs)
            for k, v in obj.items():
                if isinstance(k, str):
                    _record(k, v)

    first_nonblank = next((ln for ln in body.splitlines() if ln.strip()), None)
    first_indent = _leading_indent_columns(first_nonblank)[0] if first_nonblank is not None else 0
    stripped = body.strip()
    if first_indent < 4 and stripped.startswith("{") and stripped.endswith("}"):
        _ingest_json(stripped)

    events, fenced_blocks = _scan_markdown_outside_quotes_and_fences(
        body, strip_indented_code=True, multiline_code_only=True
    )
    for info, blk_raw in fenced_blocks:
        if info.lower() in ("", "json") and (blk := blk_raw.strip()).startswith("{") and blk.endswith("}"):
            _ingest_json(blk)

    processed_events = [ev for ev in events if ev[0] != "block_sep"]

    collecting_steps = False
    collected_steps: list[str] = []
    expected_num = 1
    non_quote_lines: list[str] = []

    def _flush_steps() -> None:
        nonlocal collecting_steps, collected_steps, expected_num
        if collecting_steps and collected_steps:
            _record("steps", list(collected_steps))
        collecting_steps, collected_steps, expected_num = False, [], 1

    for ev_kind, raw_line in processed_events:
        if ev_kind == "skipped":
            _flush_steps()
            continue
        if ev_kind == "blank":
            if collecting_steps and collected_steps:
                _flush_steps()
            continue
        if "\x00" in raw_line:
            _flush_steps()
            non_quote_lines.append(raw_line.replace("\x00", " "))
            continue
        non_quote_lines.append(raw_line)
        if collecting_steps:
            if (m_step := _NUMBERED_STEP_RE.match(raw_line)) is not None:
                step_num = int(m_step.group(1))
                if step_num != expected_num:
                    errors.append(f"steps numbered list out of sequence: expected {expected_num}, got {step_num}")
                collected_steps.append(_strip_md_scalar(m_step.group(2)))
                expected_num = step_num + 1
                continue
            _flush_steps()
        if (m_sh := _STEPS_HEADER_RE.match(raw_line)) is not None:
            trailing = m_sh.group("trailing").strip()
            if not trailing:
                collecting_steps, collected_steps, expected_num = True, [], 1
            elif (m_in := _NUMBERED_STEP_RE.match(trailing)) is not None and int(m_in.group(1)) == 1:
                collecting_steps, collected_steps, expected_num = True, [_strip_md_scalar(m_in.group(2))], 2
            else:
                errors.append("steps must be formatted as a numbered list (1. ...)")
            continue
        if (m_kv := _COMMENT_KV_RE.match(raw_line)) is not None:
            _record(m_kv.group("k1") or m_kv.group("k2"), m_kv.group("val"))
    _flush_steps()

    mention_pat = re.compile(rf"(?:^|[^A-Za-z0-9_-]){re.escape(mention)}(?=$|[^A-Za-z0-9_-])")
    parsed["_mention_present"] = parsed.get("mention") == mention or mention_pat.search("\n".join(non_quote_lines)) is not None
    return parsed, errors


def _validate_handoff_field(name: str, value: Any, spec: Mapping[str, Any]) -> list[str]:
    """Validate one value directly against its schema entry in .github/manual-testing-handoff.json."""
    etype = spec.get("type")
    out: list[str] = []
    if etype == "string":
        if not isinstance(value, str):
            return [f"{name}: expected string, got {type(value).__name__}"]
        if spec.get("min_length") and (not value.strip() or _is_placeholder_text(value)):
            out.append(f"{name}: must be nonblank observation/specification text")
        if (pat := spec.get("pattern")) and re.fullmatch(pat, value) is None:
            out.append(f"{name}={value!r} does not match contract pattern")
        if "enum" in spec and value not in spec["enum"]:
            out.append(f"{name}={value!r} not in allowed enum {spec['enum']!r}")
        fmt = spec.get("format")
        if fmt == "git_sha40_lowercase" and not _is_valid_commit_str(value):
            out.append(f"{name}={value!r} is not a valid 40-hex commit SHA")
        elif fmt == "sha256_lowercase" and not _is_valid_sha256_str(value):
            out.append(f"{name}={value!r} is not a valid 64-hex lowercase SHA-256")
        elif fmt == "nonempty_path" and (not value.strip() or _is_placeholder_text(value)):
            out.append(f"{name}: expected nonempty artifact path")
        elif fmt == "github_evidence_url" and _match_github_evidence_url(value, spec.get("accepted_shapes", ())) is None:
            out.append(f"{name}={value!r} does not match any accepted GitHub evidence URL shape in {MANUAL_HANDOFF_CONTRACT_REL}")
    elif etype == "array":
        if not isinstance(value, list):
            return [f"{name}: expected numbered list array"]
        if len(value) < int(spec.get("min_items", 1)):
            out.append(f"{name}: requires at least {spec.get('min_items', 1)} item(s)")
        if spec.get("items") == "nonempty_string" and any(not isinstance(it, str) or not it.strip() or _is_placeholder_text(it) for it in value):
            out.append(f"{name}: every step must be a nonempty string")
    elif etype == "boolean":
        if type(value) is not bool:
            return [f"{name}: expected boolean"]
        if "const" in spec and value is not spec["const"]:
            out.append(f"{name} must be {spec['const']!r}")
    else:
        out.append(f"{name}: unsupported contract field type {etype!r}")
    return out


def _validate_manual_testing_boundary(boundary: Any, *, label: str) -> None:
    if not isinstance(boundary, Mapping):
        raise M13VerificationError(f"{label} must be an object")
    for flag in ("bypassed", "physical_hardware_verified_by_agent", "human_native_lqa_claimed"):
        if boundary.get(flag) is not False:
            raise M13VerificationError(f"{label}.{flag} must be False")
    if type(boundary.get("recorded_by_owner")) is not bool:
        raise M13VerificationError(f"{label}.recorded_by_owner must be a boolean")
    if boundary.get("handoff_schema") != MANUAL_HANDOFF_CONTRACT_REL.as_posix():
        raise M13VerificationError(f"{label}.handoff_schema mismatch: {boundary.get('handoff_schema')!r}")
    if not boundary["recorded_by_owner"]:
        oc = boundary.get("open_manual_criteria")
        if not isinstance(oc, list) or len(oc) < 2 or not all(isinstance(i, str) and i.strip() for i in oc):
            raise M13VerificationError(f"{label}.open_manual_criteria must explicitly list open hardware and visual/audio/UX criteria")
    if (criteria := boundary.get("criteria")) is not None:
        if not isinstance(criteria, Mapping):
            raise M13VerificationError(f"{label}.criteria must be an object when provided")
        for cname, centry in criteria.items():
            if not isinstance(centry, Mapping) or centry.get("bypassed") is True:
                raise M13VerificationError(f"{label}.criteria.{cname} invalid or bypassed")


def _comment_timestamps(comment: Mapping[str, Any]) -> tuple[datetime, datetime | None] | None:
    """Parse (created_at, updated_at) for a comment. Fails closed if created_at is
    missing/unparseable or if updated_at is present (not None) and unparseable."""
    created_ts = _parse_iso_timestamp(comment.get("created_at"))
    if created_ts is None:
        return None
    raw_updated = comment.get("updated_at")
    if raw_updated is None:
        return created_ts, None
    updated_ts = _parse_iso_timestamp(raw_updated)
    if updated_ts is None:
        return None
    return created_ts, updated_ts


def _comment_sort_key(
    comment: Mapping[str, Any], *, use_updated_at: bool = False
) -> tuple[datetime, int, bool] | None:
    """Return (effective_timestamp, comment_id, edited_after_creation) or None if invalid.
    Always validates updated_at when present so malformed timestamps fail closed.
    When use_updated_at=True (activations and owner rejections), effective_timestamp is
    max(created_at, updated_at) and edited_after_creation marks post-creation edits whose
    effective time is unrelated to creation-time comment IDs."""
    ts_pair, cid = _comment_timestamps(comment), comment.get("id")
    if ts_pair is None or not _is_strict_int(cid) or cid <= 0:
        return None
    created_ts, updated_ts = ts_pair
    if use_updated_at and updated_ts is not None and updated_ts > created_ts:
        return updated_ts, cid, True
    return created_ts, cid, False


def _resolve_registered_m13_case_id(repo_root: Path) -> str:
    """Resolve and verify M13_CASE_ID ('TC-GRADO-M13-001') from docs/test-cases/registry.json."""
    reg_path = repo_root / REGISTRY_REL
    if not reg_path.is_file():
        raise M13VerificationError(f"missing test-case registry: {reg_path}")
    try:
        reg_data = json.loads(reg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise M13VerificationError(f"malformed {REGISTRY_REL}: {err}") from err
    feat = next(
        (f for f in reg_data.get("features", []) if isinstance(f, Mapping) and f.get("id") == M13_FEATURE_ID),
        None,
    )
    if not isinstance(feat, Mapping) or M13_CASE_ID not in (feat.get("required_cases") or ()):
        raise M13VerificationError(f"{M13_CASE_ID!r} is not registered under {M13_FEATURE_ID!r} in {REGISTRY_REL}")
    case = next(
        (c for c in reg_data.get("cases", []) if isinstance(c, Mapping) and c.get("id") == M13_CASE_ID),
        None,
    )
    if not isinstance(case, Mapping) or case.get("document") != M13_DOC_REL.as_posix():
        raise M13VerificationError(f"{M13_CASE_ID!r} case entry missing or misconfigured in {REGISTRY_REL}")
    return M13_CASE_ID


def _extract_assignee_logins(meta: Mapping[str, Any]) -> list[str]:
    logins: list[str] = []
    seen: set[str] = set()
    raw_list = meta.get("assignees")
    items: list[Any] = list(raw_list) if isinstance(raw_list, list) else []
    if meta.get("assignee") is not None:
        items.append(meta["assignee"])
    for entry in items:
        login = entry.get("login") if isinstance(entry, Mapping) else (entry if isinstance(entry, str) else None)
        if isinstance(login, str) and (clean := login.strip()):
            low = clean.lower()
            if low not in seen:
                seen.add(low)
                logins.append(clean)
    return logins


def _validate_ownership_exception(
    fields: Mapping[str, Any], *, contract: Mapping[str, Any], prefix: str = ""
) -> tuple[bool, str | None, list[str]]:
    """Validate optional independent-ownership exception (other_ownership / ownership_reason)
    directly against .github/manual-testing-handoff.json completion.ownership_exception."""
    spec = contract["ownership_exception"]
    flag = spec["flag"]
    reason_field = spec["reason_field"]
    errs: list[str] = []

    has_flag = flag in fields
    raw_flag = fields.get(flag)
    has_reason_key = reason_field in fields
    raw_reason = fields.get(reason_field)

    flag_val: bool | None = None
    if has_flag:
        if type(raw_flag) is not bool:
            errs.append(f"{prefix}{flag}: expected boolean, got {type(raw_flag).__name__}")
        else:
            flag_val = raw_flag

    if flag_val is True:
        if (
            not has_reason_key
            or not isinstance(raw_reason, str)
            or not (clean_reason := raw_reason.strip())
            or clean_reason in ('""', "''", "``")
            or _is_placeholder_text(clean_reason)
        ):
            errs.append(
                f"{prefix}missing_ownership_reason: {reason_field!r} must be a nonblank string when "
                f"{flag!r} is true per {MANUAL_HANDOFF_CONTRACT_REL} (ownership_exception.required_when_true)"
            )
            return False, None, errs
        return True, clean_reason, errs

    if flag_val is False or not has_flag:
        if has_reason_key and spec["forbidden_when_false"]:
            errs.append(
                f"{prefix}forbidden_ownership_reason: {reason_field!r} is forbidden when "
                f"{flag!r} is false or absent per {MANUAL_HANDOFF_CONTRACT_REL} (ownership_exception.forbidden_when_false)"
            )
    return False, None, errs


def _validate_completion_fields(
    fields: Mapping[str, Any], *, expected_case_id: str | None, master_commit: str | None, contract: Mapping[str, Any], prefix: str = ""
) -> list[str]:
    """Validate EVERY required completion field from .github/manual-testing-handoff.json, ALWAYS requiring evidence_url."""
    reasons: list[str] = []
    for fname, fspec in contract["completion_fields"].items():
        if fname not in fields or fields[fname] is None:
            reasons.append(f"{prefix}missing required field {fname!r}")
        else:
            reasons.extend(f"{prefix}{v}" for v in _validate_handoff_field(fname, fields[fname], fspec))
    if isinstance(expected_case_id, str) and isinstance(fields.get("case_id"), str) and fields["case_id"] != expected_case_id:
        reasons.append(f"{prefix}case_id={fields['case_id']!r} != required M13 case_id={expected_case_id!r}")
    commit_val = fields.get("commit")
    if master_commit is None:
        reasons.append(f"{prefix}master_commit is not yet established")
    elif isinstance(commit_val, str) and _is_valid_commit_str(commit_val) and commit_val != master_commit:
        reasons.append(f"{prefix}commit {commit_val!r} does not match master_commit {master_commit!r} (changed head requires fresh handoff)")
    if (outcome := fields.get("outcome")) != contract["accepted_outcome"] and outcome is not None:
        msg = f"outcome is {outcome!r} (closure hold retained until 'accepted')" if outcome in contract["allowed_outcomes"] else f"outcome is {outcome!r} (expected {contract['accepted_outcome']!r})"
        reasons.append(f"{prefix}{msg}")
    ev_url = fields.get("evidence_url")
    if _match_github_evidence_url(ev_url, contract["accepted_shapes"]) == "repository_blob_at_commit" and isinstance(commit_val, str) and f"/blob/{commit_val}/" not in ev_url:
        reasons.append(f"{prefix}blob evidence_url commit does not match criterion commit")
    _, _, own_errs = _validate_ownership_exception(fields, contract=contract, prefix=prefix)
    reasons.extend(own_errs)
    return reasons


def _comment_kind(comment: Mapping[str, Any]) -> str:
    kind = comment.get("kind")
    if kind in ("issue_comment", "pull_review_comment"):
        return kind
    url_s = str(comment.get("html_url") or comment.get("url") or "")
    return "pull_review_comment" if "#discussion_r" in url_s else "issue_comment"


def _comment_strictly_after(
    a_key: tuple[datetime, int, bool], a_kind: str, b_key: tuple[datetime, int, bool], b_kind: str
) -> bool:
    """Return True iff comment A is provably strictly newer than comment B (same-second ties across
    distinct GitHub comment ID spaces OR involving a post-creation edit, where comment IDs reflect
    creation time rather than edit time, are incomparable and therefore fail closed)."""
    if a_key[0] > b_key[0]:
        return True
    if a_key[0] < b_key[0]:
        return False
    if a_key[2] or b_key[2]:
        return False
    return a_kind == b_kind and a_key[1] > b_key[1]


def _validate_activation_comment(
    act: Any, *, comp_id: int, comp_target: int, comp_key: tuple[datetime, int, bool] | None,
    comp_fields: Mapping[str, Any], master_commit: str, contract: Mapping[str, Any],
    comp_kind: str = "issue_comment", check_precedes_completion: bool = True,
    expected_case_id: str | None = M13_CASE_ID,
    expected_criterion: str | None = None,
    expected_positive_artifact_sha256: str | None = None,
) -> tuple[bool, tuple[datetime, int, bool] | None, list[str]]:
    """Validate the COMPLETE .github/manual-testing-handoff.json activation contract including
    distinct positive & control artifact paths and SHA-256 digests, required M13 case_id binding,
    manual criterion coverage binding, and optional audited target_rom_sha256 binding."""
    if not isinstance(act, Mapping) or not _is_strict_int(act.get("id")) or act["id"] <= 0:
        return False, None, ["activation comment record malformed or missing valid id"]
    act_kind = _comment_kind(act)
    if (act_kind, act["id"]) == (comp_kind, comp_id):
        return False, None, ["activation comment cannot be the same comment as completion comment"]
    if act.get("target_number") != comp_target:
        return False, None, [f"activation comment target #{act.get('target_number')!r} != completion target #{comp_target}"]

    act_fields, parse_errors = _parse_handoff_comment_body(act.get("body"), mention=contract["activation_mention"])
    is_act_shaped = act_fields.get("_mention_present") is True and act_fields.get("merge_hold") is True and act_fields.get("closure_hold") is True
    reasons = [f"activation comment parse error: {e}" for e in parse_errors]
    if act_fields.get("_mention_present") is not True:
        reasons.append(f"activation comment missing required mention {contract['activation_mention']!r}")
    for fname, fspec in contract["activation_fields"].items():
        if fname not in act_fields or act_fields[fname] is None:
            reasons.append(f"activation comment missing required field {fname!r}")
        else:
            reasons.extend(f"activation comment {v}" for v in _validate_handoff_field(fname, act_fields[fname], fspec))

    if isinstance(expected_case_id, str) and isinstance(act_fields.get("case_id"), str) and act_fields["case_id"] != expected_case_id:
        reasons.append(f"activation comment case_id={act_fields['case_id']!r} != required M13 case_id={expected_case_id!r}")

    act_criteria, act_crit_errs = _extract_declared_manual_criteria(
        act_fields, required=expected_criterion is not None
    )
    if act_crit_errs:
        reasons.extend(f"activation comment {e}" for e in act_crit_errs)
    elif expected_criterion is not None and (act_criteria is None or expected_criterion not in act_criteria):
        reasons.append(
            f"cross_criterion_replay: activation comment manual_criteria={sorted(act_criteria or ())!r} "
            f"does not cover required criterion {expected_criterion!r}"
        )

    pos_p, ctrl_p = act_fields.get("positive_artifact_path"), act_fields.get("control_artifact_path")
    pos_h, ctrl_h = act_fields.get("positive_artifact_sha256"), act_fields.get("control_artifact_sha256")
    if isinstance(pos_p, str) and isinstance(ctrl_p, str) and posixpath.normpath(pos_p.strip().replace("\\", "/")) == posixpath.normpath(ctrl_p.strip().replace("\\", "/")):
        reasons.append("activation comment positive_artifact_path and control_artifact_path must be distinct")
    if isinstance(pos_h, str) and isinstance(ctrl_h, str) and pos_h == ctrl_h:
        reasons.append("activation comment positive_artifact_sha256 and control_artifact_sha256 must be distinct")

    if expected_positive_artifact_sha256 is not None:
        if not _is_valid_sha256_str(expected_positive_artifact_sha256):
            reasons.append(f"audited target_rom_sha256 invalid: {expected_positive_artifact_sha256!r}")
        else:
            if isinstance(pos_h, str) and pos_h != expected_positive_artifact_sha256:
                reasons.append(
                    f"positive_artifact_sha256_mismatch: activation comment positive_artifact_sha256={pos_h!r} "
                    f"!= audited target_rom_sha256={expected_positive_artifact_sha256!r}"
                )
            if isinstance(ctrl_h, str) and ctrl_h == expected_positive_artifact_sha256:
                reasons.append(
                    f"activation comment control_artifact_sha256={ctrl_h!r} must differ from audited target_rom_sha256"
                )

    act_key = _comment_sort_key(act, use_updated_at=True)
    if act_key is None:
        reasons.append("activation comment missing valid created_at/updated_at timestamp")
    elif check_precedes_completion and comp_key is not None and not _comment_strictly_after(comp_key, comp_kind, act_key, act_kind):
        if act_key[2]:
            reasons.append(
                "activation_edited_after_completion: activation comment was edited at or after completion comment; "
                "fresh owner acceptance required"
            )
        else:
            reasons.append("activation comment post-dates completion comment")

    for bf in contract["bind_to_activation_fields"]:
        av, cv = act_fields.get(bf), comp_fields.get(bf)
        if isinstance(av, str) and av != cv:
            reasons.append(f"activation comment {bf}={av!r} mismatches completion {bf}={cv!r}")
        if bf == "commit" and isinstance(av, str) and av != master_commit:
            reasons.append(f"activation comment commit={av!r} mismatches master_commit={master_commit!r}")
    return is_act_shaped, act_key, reasons


def _reconcile_criterion_timeline(
    comp: Mapping[str, Any], explicit_act: Any, timeline_comments: Any, *,
    comp_fields: Mapping[str, Any], master_commit: str, contract: Mapping[str, Any],
    expected_case_id: str = M13_CASE_ID,
    expected_criterion: str | None = None,
    expected_positive_artifact_sha256: str | None = None,
    require_positive_artifact_binding: bool = True,
) -> tuple[int | None, str | None, frozenset[str] | None, list[str], list[str]]:
    """Chronologically reconcile ALL matching activations and ALL owner completion results on the
    target issue/PR for the evaluated manual criterion so any later owner rejection (including an
    edited rejection), incomparable same-second cross-stream or edited latest activation, edited
    activation after acceptance (`updated_at >= completion.created_at`), or renewed activation
    (with different artifact bytes on the same case/commit) overrides earlier acceptance in both
    auto-discovery and explicit-URL paths, and bind the accepted activation's
    positive_artifact_sha256 to the audited target ROM SHA-256."""
    blockers: list[str] = []
    target_blockers: list[str] = []
    comp_id, comp_target, comp_key = comp["id"], comp["target_number"], _comment_sort_key(comp, use_updated_at=False)
    comp_kind = _comment_kind(comp)
    comp_ident = (comp_kind, comp_id)
    if comp_key is None:
        return None, None, None, ["observed completion comment missing valid created_at/updated_at timestamp"], target_blockers
    if not isinstance(timeline_comments, list):
        return None, None, None, [f"missing issue/PR #{comp_target} timeline comments required to reconcile activations and owner rejections"], target_blockers

    by_ident: dict[tuple[str, int], Mapping[str, Any]] = {}
    extra_items: tuple[Any, ...] = (explicit_act,) if isinstance(explicit_act, Mapping) else ()
    for raw_c in (*timeline_comments, comp, *extra_items):
        if isinstance(raw_c, Mapping) and raw_c.get("target_number") in (None, comp_target) and _is_strict_int(raw_c.get("id")) and raw_c["id"] > 0:
            by_ident.setdefault((_comment_kind(raw_c), raw_c["id"]), raw_c)

    owner_low = contract["owner_login"].lower()
    owner_results: list[tuple[tuple[datetime, int, bool], str, int, str]] = []
    for (ckind, cid), item in by_ident.items():
        if not isinstance(item.get("author"), str) or item["author"].strip().lower() != owner_low:
            continue
        cf, c_errs = _parse_handoff_comment_body(item.get("body"), mention=contract["activation_mention"])
        if cf.get("case_id") == expected_case_id and cf.get("commit") == master_commit:
            declared_crit, crit_errs = _extract_declared_manual_criteria(cf, required=False)
            has_crit_parse_err = any("manual_criteri" in e for e in c_errs)
            # Fail-closed criterion scoping:
            # - Rejections and conflicting outcome comments apply to expected_criterion whenever
            #   expected_criterion is covered OR criterion declaration is omitted/ambiguous/conflicting.
            # - Acceptances apply to expected_criterion ONLY when validly declaring expected_criterion.
            applies_fail_closed = (
                expected_criterion is None
                or has_crit_parse_err
                or bool(crit_errs)
                or declared_crit is None
                or expected_criterion in declared_crit
            )
            applies_as_acceptance = (
                expected_criterion is None
                or (not has_crit_parse_err and not crit_errs and declared_crit is not None and expected_criterion in declared_crit)
            )
            if any("outcome" in e for e in c_errs):
                if applies_fail_closed:
                    blockers.append(f"owner comment #{cid} on issue/PR #{comp_target} has conflicting outcome declarations")
                continue
            outcome_val = cf.get("outcome")
            if outcome_val in contract["allowed_outcomes"]:
                if outcome_val == "rejected" and not applies_fail_closed:
                    continue
                if outcome_val == contract["accepted_outcome"] and not applies_as_acceptance:
                    continue
                if (ck := _comment_sort_key(item, use_updated_at=(outcome_val == "rejected"))) is None:
                    if outcome_val == "rejected":
                        blockers.append(f"owner rejection comment #{cid} on issue/PR #{comp_target} missing valid created_at/updated_at")
                else:
                    owner_results.append((ck, ckind, cid, outcome_val))

    owner_results.sort(key=lambda r: (r[0][0], r[0][1], r[1]))
    if owner_results:
        max_res_ts = owner_results[-1][0][0]
        latest_at_max = [row for row in owner_results if row[0][0] == max_res_ts]
        latest_per_stream: dict[str, tuple[tuple[datetime, int, bool], str, int, str]] = {}
        for row in latest_at_max:
            prev = latest_per_stream.get(row[1])
            if prev is None or (not prev[0][2] and not row[0][2] and row[0][1] > prev[0][1]):
                latest_per_stream[row[1]] = row
        has_edited_tie = len(latest_at_max) > 1 and any(row[0][2] for row in latest_at_max)
        non_accepted_at_max = [
            (row[1], row[2], row[3])
            for row in latest_at_max
            if row[3] != contract["accepted_outcome"]
        ]
        non_accepted_latest = [
            (kind, cid, out)
            for kind, (_k, _kind, cid, out) in sorted(latest_per_stream.items())
            if out != contract["accepted_outcome"]
        ]
        if len(latest_per_stream) == 1 and not has_edited_tie:
            if non_accepted_latest:
                _, latest_cid, latest_out = non_accepted_latest[0]
                blockers.append(
                    f"latest owner manual-testing result on issue/PR #{comp_target} is {latest_out!r} (comment #{latest_cid}); hold retained"
                )
        elif non_accepted_at_max:
            desc = [f"{kind}#{cid} ({out})" for kind, cid, out in non_accepted_at_max]
            blockers.append(
                f"ambiguous_same_second_owner_outcome: latest owner manual-testing results on issue/PR #{comp_target} "
                f"at {max_res_ts.isoformat()} are incomparable with non-accepted outcome(s) {desc}; hold retained"
            )
        if later_rej := [
            cid for k, kind, cid, out in owner_results
            if out == "rejected" and (kind, cid) != comp_ident and not _comment_strictly_after(comp_key, comp_kind, k, kind)
        ]:
            blockers.append(f"selected acceptance comment #{comp_id} superseded by subsequent owner rejection comment(s) {later_rej}")

    # Scan ALL matching contract-valid activations for (expected_case_id, master_commit, expected_criterion)
    # on the full timeline regardless of artifact SHA-256 so any renewed or post-acceptance edited
    # activation supersedes earlier acceptances.
    all_valid_acts: list[tuple[tuple[datetime, int, bool], str, int, Mapping[str, Any]]] = []
    near_misses: list[str] = []
    for ident, cand in by_ident.items():
        if ident == comp_ident:
            continue
        cand_kind, cid = ident
        is_act, ak, creasons = _validate_activation_comment(
            cand, comp_id=comp_id, comp_target=comp_target, comp_key=comp_key,
            comp_fields=comp_fields, master_commit=master_commit, contract=contract,
            comp_kind=comp_kind, check_precedes_completion=False,
            expected_case_id=expected_case_id,
            expected_criterion=expected_criterion,
            expected_positive_artifact_sha256=None,
        )
        if not creasons and ak is not None:
            all_valid_acts.append((ak, cand_kind, cid, cand))
        elif is_act:
            cf_act, act_parse_errs = _parse_handoff_comment_body(cand.get("body"), mention=contract["activation_mention"])
            act_crit, act_crit_errs = _extract_declared_manual_criteria(cf_act, required=False)
            has_act_crit_err = any("manual_criteri" in e for e in act_parse_errs)
            covers_or_unscoped = (
                expected_criterion is None
                or has_act_crit_err
                or bool(act_crit_errs)
                or act_crit is None
                or expected_criterion in act_crit
            )
            if (
                cf_act.get("case_id") == expected_case_id
                and (cf_act.get("commit") == master_commit or cf_act.get("commit") is None)
                and covers_or_unscoped
            ):
                if ak is None:
                    blockers.append(
                        f"matching activation comment #{cid} on issue/PR #{comp_target} missing valid created_at/updated_at"
                    )
                elif not _comment_strictly_after(comp_key, comp_kind, ak, cand_kind):
                    blockers.append(
                        f"incomplete_renewal_activation: matching activation-shaped comment #{cid} on issue/PR #{comp_target} "
                        f"post-dates or ties acceptance comment #{comp_id} with schema errors ({'; '.join(creasons)}); hold retained"
                    )
            near_misses.extend(creasons)
    all_valid_acts.sort(key=lambda r: (r[0][0], r[0][1], r[1]))

    edited_after_or_tie_acts = [
        cid for ak, akind, cid, _cand in all_valid_acts
        if ak[2] and not _comment_strictly_after(comp_key, comp_kind, ak, akind)
    ]
    unedited_later_or_tie_acts = [
        cid for ak, akind, cid, _cand in all_valid_acts
        if not ak[2] and not _comment_strictly_after(comp_key, comp_kind, ak, akind)
    ]
    later_or_tie_acts = edited_after_or_tie_acts + unedited_later_or_tie_acts

    obs_act_id: int | None = None
    selected_act: Mapping[str, Any] | None = None
    if explicit_act is not None:
        _, act_key, act_reasons = _validate_activation_comment(
            explicit_act, comp_id=comp_id, comp_target=comp_target, comp_key=comp_key,
            comp_fields=comp_fields, master_commit=master_commit, contract=contract,
            comp_kind=comp_kind, check_precedes_completion=False,
            expected_case_id=expected_case_id,
            expected_criterion=expected_criterion,
            expected_positive_artifact_sha256=None,
        )
        if act_reasons:
            blockers.extend(act_reasons)
        else:
            exp_kind, exp_id = _comment_kind(explicit_act), explicit_act["id"]
            exp_ident = (exp_kind, exp_id)
            assert act_key is not None
            superseded_by = [
                cid for ak, akind, cid, _cand in all_valid_acts
                if (akind, cid) != exp_ident and not _comment_strictly_after(act_key, exp_kind, ak, akind)
            ]
            if superseded_by:
                blockers.append(
                    f"superseded_activation: explicit activation #{exp_id} on issue/PR #{comp_target} "
                    f"is superseded by newer/concurrent matching activation comment(s) {superseded_by}"
                )
            if not _comment_strictly_after(comp_key, comp_kind, act_key, exp_kind):
                if act_key[2]:
                    blockers.append(
                        f"activation_edited_after_completion: explicit activation #{exp_id} on issue/PR #{comp_target} "
                        f"was edited at or after completion comment #{comp_id}; fresh owner acceptance required"
                    )
                else:
                    blockers.append(f"explicit activation #{exp_id} post-dates or ties completion comment #{comp_id}")
            if edited_after_or_tie_acts:
                blockers.append(
                    f"activation_edited_after_completion: acceptance comment #{comp_id} on issue/PR #{comp_target} "
                    f"precedes or ties edited activation comment(s) {edited_after_or_tie_acts}; fresh owner acceptance required"
                )
            if unedited_later_or_tie_acts:
                blockers.append(
                    f"superseded_activation: acceptance comment #{comp_id} on issue/PR #{comp_target} does not "
                    f"strictly follow latest matching activation comment(s) {unedited_later_or_tie_acts}; fresh retest required"
                )
            if not superseded_by and not later_or_tie_acts and _comment_strictly_after(
                comp_key, comp_kind, act_key, exp_kind
            ):
                obs_act_id = exp_id
                selected_act = explicit_act
    else:
        if not all_valid_acts:
            if near_misses:
                blockers.append(f"no valid activation comment on issue/PR #{comp_target}: " + "; ".join(near_misses[:6]))
            else:
                blockers.append(
                    f"no matching activation comment on issue/PR #{comp_target} for "
                    f"({expected_case_id!r}, {master_commit!r}, {expected_criterion!r})"
                )
        else:
            max_act_ts = all_valid_acts[-1][0][0]
            latest_ts_acts = [r for r in all_valid_acts if r[0][0] == max_act_ts]
            latest_ts_kinds = {r[1] for r in latest_ts_acts}
            is_ambiguous_latest = len(latest_ts_kinds) > 1 or (
                len(latest_ts_acts) > 1 and any(r[0][2] for r in latest_ts_acts)
            )
            latest_act_key, latest_act_kind, latest_act_id, latest_act_obj = all_valid_acts[-1]
            if is_ambiguous_latest:
                ambiguous_desc = [f"{akind}#{cid}" for _ak, akind, cid, _cand in latest_ts_acts]
                blockers.append(
                    f"ambiguous_same_second_latest_activation: issue/PR #{comp_target} has incomparable "
                    f"same-second latest activations at {max_act_ts.isoformat()}: "
                    f"{ambiguous_desc}; fresh unambiguous activation required"
                )
            if edited_after_or_tie_acts:
                blockers.append(
                    f"activation_edited_after_completion: acceptance comment #{comp_id} on issue/PR #{comp_target} "
                    f"precedes or ties edited activation comment(s) {edited_after_or_tie_acts}; fresh owner acceptance required"
                )
            if unedited_later_or_tie_acts:
                blockers.append(
                    f"superseded_activation: acceptance comment #{comp_id} on issue/PR #{comp_target} does not "
                    f"strictly follow latest matching activation comment(s) {unedited_later_or_tie_acts}; fresh retest required"
                )
            elif not edited_after_or_tie_acts and not is_ambiguous_latest:
                obs_act_id = latest_act_id
                selected_act = latest_act_obj

    obs_pos_sha: str | None = None
    obs_act_criteria: frozenset[str] | None = None
    if selected_act is not None:
        sel_fields, _ = _parse_handoff_comment_body(selected_act.get("body"), mention=contract["activation_mention"])
        raw_pos = sel_fields.get("positive_artifact_sha256")
        obs_pos_sha = raw_pos if _is_valid_sha256_str(raw_pos) else None
        obs_act_criteria, _ = _extract_declared_manual_criteria(sel_fields, required=False)
        if require_positive_artifact_binding:
            if expected_positive_artifact_sha256 is None:
                target_blockers.append(
                    "audited target_rom_sha256 required to bind manual-handoff activation positive_artifact_sha256"
                )
            else:
                _, _, bind_reasons = _validate_activation_comment(
                    selected_act, comp_id=comp_id, comp_target=comp_target, comp_key=comp_key,
                    comp_fields=comp_fields, master_commit=master_commit, contract=contract,
                    comp_kind=comp_kind, check_precedes_completion=False,
                    expected_case_id=expected_case_id,
                    expected_criterion=expected_criterion,
                    expected_positive_artifact_sha256=expected_positive_artifact_sha256,
                )
                target_blockers.extend(bind_reasons)
    elif require_positive_artifact_binding and expected_positive_artifact_sha256 is None:
        target_blockers.append(
            "audited target_rom_sha256 required to bind manual-handoff activation positive_artifact_sha256"
        )
    return obs_act_id, obs_pos_sha, obs_act_criteria, blockers, target_blockers


def _evaluate_observed_criterion(
    entry: Mapping[str, Any], obs_entry: Any, *, master_commit: str | None, contract: Mapping[str, Any],
    expected_case_id: str = M13_CASE_ID,
    expected_criterion: str | None = None,
    expected_positive_artifact_sha256: str | None = None,
    all_observations: Mapping[str, Any] | None = None,
) -> tuple[int | None, str | None, int | None, str | None, frozenset[str] | None, frozenset[str] | None, list[str], list[str]]:
    if not isinstance(obs_entry, Mapping):
        return None, None, None, None, None, None, ["missing authoritative GitHub comment observation for criterion"], []
    blockers: list[str] = []
    target_blockers: list[str] = []
    if isinstance(obs_entry.get("error"), str) and obs_entry["error"].strip():
        blockers.append(obs_entry["error"].strip())
    comp = obs_entry.get("completion_comment")
    if not isinstance(comp, Mapping):
        return None, None, None, None, None, None, blockers or ["observed GitHub completion comment missing or could not be fetched"], target_blockers

    comp_id, comp_target = comp.get("id"), comp.get("target_number")
    obs_comp_id = comp_id if _is_strict_int(comp_id) else None
    if not _is_strict_int(comp_id) or comp_id <= 0:
        blockers.append("observed completion comment missing valid id")
    if not _is_strict_int(comp_target) or comp_target <= 0:
        blockers.append("observed completion comment missing valid issue/PR target_number")

    comp_url = entry.get("completion_comment_url")
    exp = _parse_github_comment_url(comp_url or entry.get("evidence_url"), expected_repo=str(comp.get("repo") or "laqieer/fireemblem8-expansion"))
    if exp:
        if comp_id != exp["comment_id"]:
            blockers.append(f"observed completion comment id={comp_id!r} != URL id={exp['comment_id']}")
        if comp_target != exp["target_number"]:
            blockers.append(f"observed completion target #{comp_target!r} != URL target #{exp['target_number']}")
        if _comment_kind(comp) != exp["kind"]:
            blockers.append(f"observed completion comment kind={_comment_kind(comp)!r} != URL kind={exp['kind']!r}")

    author = comp.get("author")
    if not isinstance(author, str) or author.strip().lower() != contract["owner_login"].lower():
        blockers.append(f"observed completion comment authored by {author!r} (must be repository owner {contract['owner_login']!r})")

    comp_fields, parse_errs = _parse_handoff_comment_body(comp.get("body"), mention=contract["activation_mention"])
    blockers.extend(f"observed completion comment parse error: {e}" for e in parse_errs)
    blockers.extend(
        _validate_completion_fields(
            comp_fields, expected_case_id=expected_case_id, master_commit=master_commit,
            contract=contract, prefix="observed completion comment ",
        )
    )
    comp_criteria, comp_crit_errs = _extract_declared_manual_criteria(
        comp_fields, required=expected_criterion is not None
    )
    if comp_crit_errs:
        blockers.extend(f"observed completion comment {e}" for e in comp_crit_errs)
    elif expected_criterion is not None and (comp_criteria is None or expected_criterion not in comp_criteria):
        blockers.append(
            f"cross_criterion_replay: observed completion comment manual_criteria={sorted(comp_criteria or ())!r} "
            f"does not cover required criterion {expected_criterion!r}"
        )
    if comp_url is not None and comp_url != entry.get("evidence_url") and comp_fields.get("evidence_url") != entry.get("evidence_url"):
        blockers.append(f"observed completion comment evidence_url={comp_fields.get('evidence_url')!r} != criterion evidence_url={entry.get('evidence_url')!r}")

    for ek in ("activation_error", "timeline_error", "target_pr_error"):
        if isinstance(obs_entry.get(ek), str) and obs_entry[ek].strip():
            blockers.append(obs_entry[ek].strip())

    # Honor .github/manual-testing-handoff.json completion.open_pr_head_validation on all PR targets
    # (both direct /pull/<num> URLs and /issues/<num> PR aliases).
    target_pr = obs_entry.get("target_pr")
    looks_like_pr = (
        (exp is not None and (exp["target_type"] == "pull" or exp["kind"] == "pull_review_comment"))
        or _comment_kind(comp) == "pull_review_comment"
        or f"/pull/{comp_target}#" in str(comp.get("html_url") or "")
    )
    if not obs_entry.get("target_pr_error"):
        if not isinstance(target_pr, Mapping) or type(target_pr.get("is_pr")) is not bool:
            blockers.append(
                f"missing authoritative live issue/PR #{comp_target} state/head metadata "
                f"(open_pr_head_validation required per {MANUAL_HANDOFF_CONTRACT_REL})"
            )
        elif target_pr.get("number") not in (None, comp_target):
            blockers.append(f"observed target_pr number={target_pr.get('number')!r} != target #{comp_target}")
        elif looks_like_pr and target_pr["is_pr"] is not True:
            blockers.append(f"contradictory target_pr metadata: PR #{comp_target} reported as is_pr=False")
        elif target_pr["is_pr"] is True:
            pr_state = str(target_pr.get("state") or "").strip().lower()
            head_sha = target_pr.get("head_sha")
            if pr_state not in ("open", "closed"):
                blockers.append(f"observed PR #{comp_target} has invalid state {target_pr.get('state')!r}")
            elif pr_state == "open":
                expected_commits = {
                    c for c in (master_commit, comp_fields.get("commit"), entry.get("commit"))
                    if isinstance(c, str) and _is_valid_commit_str(c)
                }
                if not _is_valid_commit_str(head_sha):
                    blockers.append(f"open_pr_head_changed: open PR #{comp_target} missing valid current head_sha")
                elif not expected_commits or any(head_sha != c for c in expected_commits):
                    blockers.append(
                        f"open_pr_head_changed: open PR #{comp_target} current head_sha={head_sha!r} != "
                        f"handoff commit {sorted(expected_commits)!r}; fresh handoff required after head change"
                    )
            elif target_pr.get("merged") is False:
                blockers.append(f"closed unmerged PR #{comp_target} cannot clear manual-testing hold")

        if isinstance(target_pr, Mapping) and target_pr.get("number") in (None, comp_target):
            waiting_label = contract["waiting_label"]
            temp_assignee = contract["remove_temporary_assignee"]
            t_has_waiting = bool(target_pr.get("has_waiting_label")) or _has_label(target_pr.get("labels"), waiting_label)
            t_assignees = _extract_assignee_logins(target_pr)
            t_has_temp_assignee = (
                bool(target_pr.get("has_temporary_assignee"))
                or any(a.lower() == temp_assignee.lower() for a in t_assignees)
            )
            own_flag = contract["ownership_exception"]["flag"]
            own_reason_field = contract["ownership_exception"]["reason_field"]
            if t_has_waiting:
                blockers.append(
                    f"manual_handoff_label_not_removed: target #{comp_target} still carries label "
                    f"{waiting_label!r} (must be removed per {MANUAL_HANDOFF_CONTRACT_REL} completion.remove_label)"
                )
            matched_target_obs: Mapping[str, Any] | None = None
            if isinstance(all_observations, Mapping) and _is_strict_int(comp_target):
                exp_kind = "pr" if target_pr.get("is_pr") is True else "issue"
                cand_targets: list[Any] = []
                if isinstance(orig_t := all_observations.get("originating_issue"), Mapping):
                    cand_targets.append(orig_t)
                for list_key in ("linked_open_implementation_prs", "labeled_cleanup_targets"):
                    if isinstance(t_list := all_observations.get(list_key), list):
                        cand_targets.extend(t_list)
                for ct in cand_targets:
                    if isinstance(ct, Mapping) and ct.get("kind") == exp_kind and ct.get("number") == comp_target:
                        if own_flag in ct or own_reason_field in ct:
                            matched_target_obs = ct
                            break

            if own_flag in target_pr or own_reason_field in target_pr:
                t_own, t_reason, t_own_errs = _validate_ownership_exception(
                    target_pr, contract=contract, prefix=f"target #{comp_target} "
                )
                blockers.extend(t_own_errs)
            elif matched_target_obs is not None:
                t_own, t_reason, _ = _validate_ownership_exception(matched_target_obs, contract=contract)
            elif own_flag in comp_fields or own_reason_field in comp_fields:
                t_own, t_reason, _ = _validate_ownership_exception(comp_fields, contract=contract)
            else:
                t_own, t_reason = False, None
                if t_has_temp_assignee and isinstance(obs_entry.get("issue_comments"), list):
                    owner_low = contract["owner_login"].lower()
                    declared_tl: list[tuple[tuple[datetime, int, bool], str, bool, str | None]] = []
                    for item in obs_entry["issue_comments"]:
                        if not isinstance(item, Mapping):
                            continue
                        if not (isinstance(item.get("author"), str) and item["author"].strip().lower() == owner_low):
                            continue
                        if item.get("target_number") not in (None, comp_target):
                            continue
                        cf, ce = _parse_handoff_comment_body(item.get("body"), mention=contract["activation_mention"])
                        if ce or cf.get("outcome") != contract["accepted_outcome"]:
                            continue
                        if _validate_completion_fields(cf, expected_case_id=expected_case_id, master_commit=master_commit, contract=contract):
                            continue
                        if own_flag in cf or own_reason_field in cf:
                            ck = _comment_sort_key(item, use_updated_at=False)
                            co, cr, cerrs = _validate_ownership_exception(cf, contract=contract)
                            if ck is not None and not cerrs:
                                declared_tl.append((ck, _comment_kind(item), co, cr))
                    if declared_tl:
                        declared_tl.sort(key=lambda r: (r[0][0], r[0][1], r[1]))
                        t_own, t_reason = declared_tl[-1][2], declared_tl[-1][3]
            if t_has_temp_assignee and not (contract["unless_other_ownership"] and t_own and t_reason):
                blockers.append(
                    f"temporary_assignee_not_removed: target #{comp_target} still assigns temporary assignee "
                    f"{temp_assignee!r} without valid {own_flag}=true and nonblank {own_reason_field} "
                    f"per {MANUAL_HANDOFF_CONTRACT_REL} (completion.remove_temporary_assignee)"
                )

    obs_act_id: int | None = None
    obs_pos_sha: str | None = None
    obs_act_criteria: frozenset[str] | None = None
    if _is_strict_int(comp_id) and _is_strict_int(comp_target) and master_commit is not None and not obs_entry.get("activation_error") and not obs_entry.get("timeline_error"):
        obs_act_id, obs_pos_sha, obs_act_criteria, tl_blockers, t_blockers = _reconcile_criterion_timeline(
            comp, obs_entry.get("activation_comment"), obs_entry.get("issue_comments"),
            comp_fields=comp_fields, master_commit=master_commit, contract=contract,
            expected_case_id=expected_case_id,
            expected_criterion=expected_criterion,
            expected_positive_artifact_sha256=expected_positive_artifact_sha256,
        )
        blockers.extend(tl_blockers)
        target_blockers.extend(t_blockers)
    return (
        obs_comp_id,
        (author if isinstance(author, str) else None),
        obs_act_id,
        obs_pos_sha,
        comp_criteria,
        obs_act_criteria,
        blockers,
        target_blockers,
    )


def _has_label(labels: Any, label_name: str) -> bool:
    if not isinstance(labels, list):
        return False
    for lb in labels:
        if isinstance(lb, Mapping) and lb.get("name") == label_name:
            return True
        if isinstance(lb, str) and lb == label_name:
            return True
    return False


def _reconcile_handoff_target(
    target_obs: Any,
    *,
    role: str,
    master_commit: str | None,
    contract: Mapping[str, Any],
    expected_case_id: str,
    expected_positive_artifact_sha256: str | None,
    expected_issue_number: int | None = None,
) -> tuple[dict[str, Any], list[str], list[str]]:
    """Reconcile one discovered .github/manual-testing-handoff.json target (originating issue,
    linked open implementation PR, or labeled cleanup target) across its full chronological
    comment timeline and applicable current PR head."""
    tl_blockers: list[str] = []
    art_blockers: list[str] = []
    if not isinstance(target_obs, Mapping):
        msg = f"{role}: missing or malformed target observation"
        return {"role": role, "verified": False, "blockers": [msg]}, [msg], []

    t_num = target_obs.get("number")
    t_kind = target_obs.get("kind")
    t_state = str(target_obs.get("state") or "").strip().lower()
    t_head = target_obs.get("head_sha")
    t_label = f"{'PR' if t_kind == 'pr' else 'issue'} #{t_num}"

    if not _is_strict_int(t_num) or t_num <= 0:
        tl_blockers.append(f"{role}: missing valid target number {t_num!r}")
    elif expected_issue_number is not None and t_num != expected_issue_number:
        tl_blockers.append(f"{role}: target number #{t_num} != expected #{expected_issue_number}")

    if role == "originating_issue" and t_kind != "issue":
        tl_blockers.append(f"{role}: expected kind='issue', got {t_kind!r}")
    elif role == "linked_open_implementation_pr" and t_kind != "pr":
        tl_blockers.append(f"{role}: expected kind='pr', got {t_kind!r}")
    elif role == "labeled_cleanup_target" and t_kind not in ("pr", "issue"):
        tl_blockers.append(f"{role}: expected kind in ('pr', 'issue'), got {t_kind!r}")

    if isinstance(target_obs.get("error"), str) and target_obs["error"].strip():
        tl_blockers.append(f"{role} {t_label}: {target_obs['error'].strip()}")
        return {
            "role": role, "number": t_num, "kind": t_kind, "state": t_state or None,
            "head_sha": t_head, "has_waiting_label": bool(target_obs.get("has_waiting_label")),
            "verified": False, "criteria": {}, "blockers": list(tl_blockers),
        }, tl_blockers, art_blockers

    comments = target_obs.get("issue_comments")
    if not isinstance(comments, list):
        tl_blockers.append(f"{role} {t_label}: missing chronological comment timeline")
        return {
            "role": role, "number": t_num, "kind": t_kind, "state": t_state or None,
            "head_sha": t_head, "has_waiting_label": bool(target_obs.get("has_waiting_label")),
            "verified": False, "criteria": {}, "blockers": list(tl_blockers),
        }, tl_blockers, art_blockers

    if master_commit is None:
        tl_blockers.append(f"{role} {t_label}: master_commit is not yet established")
        return {
            "role": role, "number": t_num, "kind": t_kind, "state": t_state or None,
            "head_sha": t_head, "has_waiting_label": bool(target_obs.get("has_waiting_label")),
            "verified": False, "criteria": {}, "blockers": list(tl_blockers),
        }, tl_blockers, art_blockers

    is_open_pr = (t_kind == "pr") and (role == "linked_open_implementation_pr" or t_state == "open")
    if role == "linked_open_implementation_pr" and t_state != "open":
        tl_blockers.append(f"{role} {t_label}: expected open PR state, got {target_obs.get('state')!r}")
    if is_open_pr:
        if not _is_valid_commit_str(t_head):
            tl_blockers.append(f"open_pr_head_changed: {role} {t_label} missing valid current head_sha")
        elif t_head != master_commit:
            tl_blockers.append(
                f"open_pr_head_changed: {role} {t_label} current head_sha={t_head!r} != "
                f"handoff commit {master_commit!r}; fresh handoff required after head change"
            )

    by_ident: dict[tuple[str, int], dict[str, Any]] = {}
    for raw_c in comments:
        if not isinstance(raw_c, Mapping) or not _is_strict_int(raw_c.get("id")) or raw_c["id"] <= 0:
            continue
        if _is_strict_int(t_num) and raw_c.get("target_number") not in (None, t_num):
            continue
        c_copy = dict(raw_c)
        if c_copy.get("target_number") is None and _is_strict_int(t_num):
            c_copy["target_number"] = t_num
        by_ident.setdefault((_comment_kind(c_copy), c_copy["id"]), c_copy)
    norm_comments = list(by_ident.values())

    owner_low = contract["owner_login"].lower()
    is_current_target = (
        role in ("originating_issue", "linked_open_implementation_pr")
        or is_open_pr
        or (t_kind == "issue" and t_num == M13_ISSUE_NUMBER)
    )
    reconciled_criteria: dict[str, dict[str, Any]] = {}
    reconciled_comp_records: dict[tuple[str, int], tuple[tuple[datetime, int, bool], str, int, Mapping[str, Any]]] = {}

    if is_current_target:
        # Originating issue (#341) and every linked open implementation PR require ALL mandatory
        # release criteria (physical_gba_hardware + human_visual_audio_ux) bound strictly to
        # (expected_case_id, master_commit, expected_positive_artifact_sha256).
        valid_acceptances: list[tuple[tuple[datetime, int, bool], str, int, Mapping[str, Any], dict[str, Any], frozenset[str]]] = []
        invalid_acc_reasons: list[str] = []
        owner_rejections: list[tuple[tuple[datetime, int, bool], str, int, frozenset[str] | None]] = []
        valid_acts_by_crit: dict[str, list[tuple[tuple[datetime, int, bool], str, int, Mapping[str, Any]]]] = {
            c: [] for c in REQUIRED_MANUAL_CRITERIA
        }
        act_missing_ts_seen: set[tuple[str, int]] = set()

        if _is_strict_int(t_num) and t_num > 0:
            for (ckind, cid), item in by_ident.items():
                cf, c_errs = _parse_handoff_comment_body(item.get("body"), mention=contract["activation_mention"])
                if (
                    isinstance(item.get("author"), str)
                    and item["author"].strip().lower() == owner_low
                    and cf.get("case_id") == expected_case_id
                    and cf.get("commit") == master_commit
                ):
                    if any("outcome" in e for e in c_errs):
                        tl_blockers.append(f"{role} {t_label}: owner comment #{cid} has conflicting outcome declarations")
                    else:
                        out_val = cf.get("outcome")
                        if out_val == "rejected":
                            rk = _comment_sort_key(item, use_updated_at=True)
                            rcrit, rcrit_errs = _extract_declared_manual_criteria(cf, required=False)
                            has_rcrit_err = any("manual_criteri" in e for e in c_errs)
                            scoped_crit = rcrit if (not has_rcrit_err and not rcrit_errs) else None
                            if rk is None:
                                tl_blockers.append(f"{role} {t_label}: owner rejection comment #{cid} missing valid created_at/updated_at")
                            else:
                                owner_rejections.append((rk, ckind, cid, scoped_crit))
                        elif out_val == contract["accepted_outcome"]:
                            v_errs = [f"parse error: {e}" for e in c_errs]
                            v_errs.extend(
                                _validate_completion_fields(
                                    cf, expected_case_id=expected_case_id, master_commit=master_commit, contract=contract
                                )
                            )
                            acrit, acrit_errs = _extract_declared_manual_criteria(cf, required=True)
                            v_errs.extend(acrit_errs)
                            ck = _comment_sort_key(item, use_updated_at=False)
                            if ck is None:
                                v_errs.append("missing valid created_at/updated_at timestamp")
                            if not v_errs and ck is not None and acrit is not None:
                                valid_acceptances.append((ck, ckind, cid, item, cf, acrit))
                            else:
                                invalid_acc_reasons.append(f"comment #{cid}: " + "; ".join(v_errs[:3]))

                for cname in REQUIRED_MANUAL_CRITERIA:
                    is_act, ak, act_reasons = _validate_activation_comment(
                        item, comp_id=-1, comp_target=t_num, comp_key=None,
                        comp_fields={"case_id": expected_case_id, "commit": master_commit},
                        master_commit=master_commit, contract=contract, comp_kind="issue_comment",
                        check_precedes_completion=False, expected_case_id=expected_case_id,
                        expected_criterion=cname, expected_positive_artifact_sha256=None,
                    )
                    if not act_reasons and ak is not None:
                        valid_acts_by_crit[cname].append((ak, ckind, cid, item))
                    elif (
                        is_act
                        and ak is None
                        and (ckind, cid) not in act_missing_ts_seen
                        and cf.get("case_id") == expected_case_id
                        and cf.get("commit") == master_commit
                    ):
                        act_missing_ts_seen.add((ckind, cid))
                        tl_blockers.append(f"{role} {t_label}: matching activation comment #{cid} missing valid created_at/updated_at")

        valid_acceptances.sort(key=lambda r: (r[0][0], r[0][1], r[1]))
        for rk, rkind, rcid, rcrit in owner_rejections:
            affected = rcrit if rcrit is not None else _REQUIRED_MANUAL_CRITERIA_SET
            for cname in sorted(affected):
                later_accs = [
                    a for a in valid_acceptances
                    if cname in a[5] and _comment_strictly_after(a[0], a[1], rk, rkind)
                ]
                if not later_accs:
                    tl_blockers.append(f"{role} {t_label}: unaddressed owner rejection comment #{rcid} for {cname!r}; hold retained")

        detail = f" (near-misses: {'; '.join(invalid_acc_reasons[:3])})" if invalid_acc_reasons else ""
        for cname in REQUIRED_MANUAL_CRITERIA:
            has_act = bool(valid_acts_by_crit[cname])
            matching_accs = [a for a in valid_acceptances if cname in a[5]]
            if not has_act:
                tl_blockers.append(
                    f"{role} {t_label} ({cname}): missing valid activation comment for "
                    f"({expected_case_id!r}, {master_commit!r}) per {MANUAL_HANDOFF_CONTRACT_REL} "
                    f"(activation.comment.required_per_target)"
                )
            if not matching_accs:
                tl_blockers.append(
                    f"{role} {t_label} ({cname}): missing valid owner-authored accepted completion comment "
                    f"for ({expected_case_id!r}, {master_commit!r}){detail}"
                )
            if not has_act or not matching_accs:
                continue
            latest_ck, latest_ckind, latest_acc_id, latest_acc_item, latest_acc_fields, _ = matching_accs[-1]
            reconciled_comp_records[(latest_ckind, latest_acc_id)] = (
                latest_ck, latest_ckind, latest_acc_id, latest_acc_fields
            )
            obs_aid, obs_pos, _, rec_tl_b, rec_art_b = _reconcile_criterion_timeline(
                latest_acc_item, None, norm_comments, comp_fields=latest_acc_fields,
                master_commit=master_commit, contract=contract,
                expected_case_id=expected_case_id, expected_criterion=cname,
                expected_positive_artifact_sha256=expected_positive_artifact_sha256,
            )
            tl_blockers.extend(f"{role} {t_label} ({cname}): {b}" for b in rec_tl_b)
            art_blockers.extend(f"{role} {t_label} ({cname}): {b}" for b in rec_art_b)
            reconciled_criteria[cname] = {
                "activation_comment_id": obs_aid,
                "completion_comment_id": latest_acc_id,
                "positive_artifact_sha256": obs_pos,
            }
    else:
        # Historical closed/superseded labeled cleanup target: reconcile its completion comment
        # against its OWN latest activation's (case_id, commit) per workflow-governance.md:3065-3069
        # (falling back to (expected_case_id, master_commit) only when zero activations exist).
        hist_valid_acts: list[tuple[tuple[datetime, int, bool], str, int, Mapping[str, Any], str, str, frozenset[str] | None]] = []
        hist_malformed_acts: list[tuple[tuple[datetime, int, bool] | None, str, int, str, str, list[str]]] = []
        if _is_strict_int(t_num) and t_num > 0:
            for (ckind, cid), item in by_ident.items():
                cf, _ = _parse_handoff_comment_body(item.get("body"), mention=contract["activation_mention"])
                cand_case_id = cf.get("case_id") if isinstance(cf.get("case_id"), str) else ""
                cand_commit = cf.get("commit") if isinstance(cf.get("commit"), str) else ""
                is_act, ak, act_reasons = _validate_activation_comment(
                    item, comp_id=-1, comp_target=t_num, comp_key=None,
                    comp_fields={"case_id": cand_case_id, "commit": cand_commit},
                    master_commit=cand_commit, contract=contract, comp_kind="issue_comment",
                    check_precedes_completion=False, expected_case_id=None,
                    expected_criterion=None, expected_positive_artifact_sha256=None,
                )
                if not act_reasons and ak is not None:
                    act_crit, _ = _extract_declared_manual_criteria(cf, required=False)
                    hist_valid_acts.append((ak, ckind, cid, item, cand_case_id, cand_commit, act_crit))
                elif is_act:
                    if ak is None:
                        tl_blockers.append(f"{role} {t_label}: matching activation comment #{cid} missing valid created_at/updated_at")
                    hist_malformed_acts.append((ak, ckind, cid, cand_case_id, cand_commit, list(act_reasons)))

        hist_valid_acts.sort(key=lambda r: (r[0][0], r[0][1], r[1]))
        if hist_valid_acts:
            max_act_ts = hist_valid_acts[-1][0][0]
            latest_ts_acts = [r for r in hist_valid_acts if r[0][0] == max_act_ts]
            latest_ts_kinds = {r[1] for r in latest_ts_acts}
            if len(latest_ts_kinds) > 1 or (len(latest_ts_acts) > 1 and any(r[0][2] for r in latest_ts_acts)):
                ambiguous_desc = [f"{akind}#{cid}" for _ak, akind, cid, *_rest in latest_ts_acts]
                tl_blockers.append(
                    f"ambiguous_same_second_latest_activation: {role} {t_label} has incomparable "
                    f"same-second latest activations at {max_act_ts.isoformat()}: "
                    f"{ambiguous_desc}; fresh unambiguous activation required"
                )
            latest_ak, latest_ckind, latest_cid, _, bind_case_id, bind_commit, _ = hist_valid_acts[-1]
            for mak, mkind, mcid, mcase, mcommit, mreasons in hist_malformed_acts:
                if mak is not None and not _comment_strictly_after(latest_ak, latest_ckind, mak, mkind):
                    m_ctx = f"({mcase!r}, {mcommit!r})" if (mcase or mcommit) else "(incomplete identity)"
                    tl_blockers.append(
                        f"incomplete_renewal_activation: {role} {t_label}: malformed activation comment #{mcid} "
                        f"{m_ctx} post-dates or ties latest valid activation #{latest_cid} "
                        f"({'; '.join(mreasons[:3])}); hold retained"
                    )
            latest_identity_acts = [r for r in hist_valid_acts if r[4] == bind_case_id and r[5] == bind_commit]
            activated_hist_criteria = sorted({c for r in latest_identity_acts if r[6] is not None for c in r[6]})
            has_unscoped_hist_act = any(r[6] is None for r in latest_identity_acts)
            require_declared_criteria = bool(activated_hist_criteria) and not has_unscoped_hist_act
        else:
            if hist_malformed_acts:
                malformed_desc = [f"comment #{mcid}: " + "; ".join(mreasons[:3]) for _, _, mcid, _, _, mreasons in hist_malformed_acts[:3]]
                tl_blockers.append(
                    f"{role} {t_label}: malformed activation comment(s) without valid activation: "
                    + "; ".join(malformed_desc)
                )
            bind_case_id = expected_case_id
            bind_commit = master_commit
            activated_hist_criteria = []
            has_unscoped_hist_act = False
            require_declared_criteria = False

        hist_valid_acceptances: list[tuple[tuple[datetime, int, bool], str, int, Mapping[str, Any], dict[str, Any], frozenset[str] | None]] = []
        hist_invalid_acc_reasons: list[str] = []
        hist_owner_rejections: list[tuple[tuple[datetime, int, bool], str, int, frozenset[str] | None]] = []
        if _is_strict_int(t_num) and t_num > 0:
            for (ckind, cid), item in by_ident.items():
                cf, c_errs = _parse_handoff_comment_body(item.get("body"), mention=contract["activation_mention"])
                if not (isinstance(item.get("author"), str) and item["author"].strip().lower() == owner_low):
                    continue
                if cf.get("case_id") == bind_case_id and cf.get("commit") == bind_commit:
                    if any("outcome" in e for e in c_errs):
                        tl_blockers.append(f"{role} {t_label}: owner comment #{cid} has conflicting outcome declarations")
                    else:
                        out_val = cf.get("outcome")
                        if out_val == "rejected":
                            rk = _comment_sort_key(item, use_updated_at=True)
                            rcrit, rcrit_errs = _extract_declared_manual_criteria(cf, required=False)
                            has_rcrit_err = any("manual_criteri" in e for e in c_errs)
                            scoped_crit = rcrit if (not has_rcrit_err and not rcrit_errs) else None
                            if rk is None:
                                tl_blockers.append(f"{role} {t_label}: owner rejection comment #{cid} missing valid created_at/updated_at")
                            else:
                                hist_owner_rejections.append((rk, ckind, cid, scoped_crit))
                        elif out_val == contract["accepted_outcome"]:
                            v_errs = [f"parse error: {e}" for e in c_errs]
                            v_errs.extend(
                                _validate_completion_fields(
                                    cf, expected_case_id=bind_case_id, master_commit=bind_commit, contract=contract
                                )
                            )
                            acrit, acrit_errs = _extract_declared_manual_criteria(
                                cf, required=require_declared_criteria
                            )
                            v_errs.extend(acrit_errs)
                            ck = _comment_sort_key(item, use_updated_at=False)
                            if ck is None:
                                v_errs.append("missing valid created_at/updated_at timestamp")
                            if not v_errs and ck is not None:
                                hist_valid_acceptances.append((ck, ckind, cid, item, cf, acrit))
                            else:
                                hist_invalid_acc_reasons.append(f"comment #{cid}: " + "; ".join(v_errs[:3]))
                elif cf.get("outcome") in contract["allowed_outcomes"] and hist_valid_acts:
                    hist_invalid_acc_reasons.append(
                        f"comment #{cid}: completion ({cf.get('case_id')!r}, {cf.get('commit')!r}) "
                        f"mismatches activation ({bind_case_id!r}, {bind_commit!r})"
                    )

        hist_valid_acceptances.sort(key=lambda r: (r[0][0], r[0][1], r[1]))
        for rk, rkind, rcid, rcrit in hist_owner_rejections:
            if rcrit is not None and activated_hist_criteria:
                for cname in sorted(rcrit):
                    later_accs = [
                        a for a in hist_valid_acceptances
                        if (a[5] is None or cname in a[5]) and _comment_strictly_after(a[0], a[1], rk, rkind)
                    ]
                    if not later_accs:
                        tl_blockers.append(
                            f"{role} {t_label}: unaddressed owner rejection comment #{rcid} for {cname!r}; hold retained"
                        )
            else:
                later_accs = [
                    a for a in hist_valid_acceptances
                    if _comment_strictly_after(a[0], a[1], rk, rkind)
                ]
                if not later_accs:
                    tl_blockers.append(f"{role} {t_label}: unaddressed owner rejection comment #{rcid}; hold retained")

        detail = f" (near-misses: {'; '.join(hist_invalid_acc_reasons[:3])})" if hist_invalid_acc_reasons else ""
        if not hist_valid_acceptances:
            tl_blockers.append(
                f"labeled_cleanup_target {t_label}: missing required typed owner-authored accepted completion comment "
                f"for ({bind_case_id!r}, {bind_commit!r}) per {MANUAL_HANDOFF_CONTRACT_REL} "
                f"(completion.comment.required_per_cleanup_target){detail}"
            )
        elif hist_valid_acts:
            reconcile_slots: list[tuple[str, str | None]] = [(cname, cname) for cname in activated_hist_criteria]
            if has_unscoped_hist_act:
                reconcile_slots.append(("historical_activation", None))
            for slot_key, exp_crit in reconcile_slots:
                matching_accs = (
                    list(hist_valid_acceptances)
                    if exp_crit is None
                    else [a for a in hist_valid_acceptances if a[5] is not None and exp_crit in a[5]]
                )
                if not matching_accs:
                    tl_blockers.append(
                        f"{role} {t_label}: activation for {slot_key!r} at ({bind_case_id!r}, {bind_commit!r}) "
                        f"has no valid owner-authored acceptance{detail}"
                    )
                    continue
                latest_ck, latest_ckind, latest_acc_id, latest_acc_item, latest_acc_fields, _ = matching_accs[-1]
                reconciled_comp_records[(latest_ckind, latest_acc_id)] = (
                    latest_ck, latest_ckind, latest_acc_id, latest_acc_fields
                )
                obs_aid, obs_pos, _, rec_tl_b, rec_art_b = _reconcile_criterion_timeline(
                    latest_acc_item, None, norm_comments, comp_fields=latest_acc_fields,
                    master_commit=bind_commit, contract=contract,
                    expected_case_id=bind_case_id, expected_criterion=exp_crit,
                    expected_positive_artifact_sha256=None,
                    require_positive_artifact_binding=False,
                )
                tl_blockers.extend(f"{role} {t_label} ({slot_key}): {b}" for b in rec_tl_b)
                art_blockers.extend(f"{role} {t_label} ({slot_key}): {b}" for b in rec_art_b)
                reconciled_criteria[slot_key] = {
                    "activation_comment_id": obs_aid,
                    "completion_comment_id": latest_acc_id,
                    "positive_artifact_sha256": obs_pos,
                    "case_id": bind_case_id,
                    "commit": bind_commit,
                }
        else:
            latest_ck, latest_ckind, latest_acc_id, _, latest_acc_fields, _ = hist_valid_acceptances[-1]
            reconciled_comp_records[(latest_ckind, latest_acc_id)] = (
                latest_ck, latest_ckind, latest_acc_id, latest_acc_fields
            )
            reconciled_criteria["historical_cleanup_completion"] = {
                "activation_comment_id": None,
                "completion_comment_id": latest_acc_id,
                "positive_artifact_sha256": None,
                "case_id": bind_case_id,
                "commit": bind_commit,
            }

    # Reconcile .github/manual-testing-handoff.json completion label removal & temporary-assignee
    # cleanup (including independent-ownership exception) on EVERY target before clearing handoff.
    waiting_label = contract["waiting_label"]
    temp_assignee = contract["remove_temporary_assignee"]
    has_waiting_label = bool(target_obs.get("has_waiting_label")) or _has_label(target_obs.get("labels"), waiting_label)
    obs_assignees = _extract_assignee_logins(target_obs)
    has_temporary_assignee = (
        bool(target_obs.get("has_temporary_assignee"))
        or any(a.lower() == temp_assignee.lower() for a in obs_assignees)
    )

    own_flag = contract["ownership_exception"]["flag"]
    own_reason_field = contract["ownership_exception"]["reason_field"]
    effective_other_ownership = False
    effective_ownership_reason: str | None = None

    if own_flag in target_obs or own_reason_field in target_obs:
        obs_own, obs_reason, obs_own_errs = _validate_ownership_exception(
            target_obs, contract=contract, prefix=f"{role} {t_label}: "
        )
        tl_blockers.extend(obs_own_errs)
        if not obs_own_errs and obs_own and obs_reason:
            effective_other_ownership = True
            effective_ownership_reason = obs_reason
    else:
        declared_from_comments: list[tuple[bool, str | None]] = []
        for _ck, _ckind, _cid, cfields in sorted(
            reconciled_comp_records.values(), key=lambda r: (r[0][0], r[0][1], r[1])
        ):
            if own_flag in cfields or own_reason_field in cfields:
                c_own, c_reason, c_errs = _validate_ownership_exception(
                    cfields, contract=contract, prefix=f"{role} {t_label}: "
                )
                if c_errs:
                    tl_blockers.extend(c_errs)
                else:
                    declared_from_comments.append((c_own, c_reason))
        if declared_from_comments:
            last_own, last_reason = declared_from_comments[-1]
            if last_own and last_reason:
                effective_other_ownership = True
                effective_ownership_reason = last_reason

    if has_waiting_label:
        tl_blockers.append(
            f"manual_handoff_label_not_removed: {role} {t_label} still carries label "
            f"{waiting_label!r} (must be removed per {MANUAL_HANDOFF_CONTRACT_REL} completion.remove_label)"
        )

    if has_temporary_assignee and not (
        contract["unless_other_ownership"] and effective_other_ownership and effective_ownership_reason
    ):
        tl_blockers.append(
            f"temporary_assignee_not_removed: {role} {t_label} still assigns temporary assignee "
            f"{temp_assignee!r} without valid {own_flag}=true and nonblank {own_reason_field} "
            f"per {MANUAL_HANDOFF_CONTRACT_REL} (completion.remove_temporary_assignee)"
        )

    if is_current_target:
        target_verified = (
            len(tl_blockers) == 0
            and len(art_blockers) == 0
            and all(c in reconciled_criteria for c in REQUIRED_MANUAL_CRITERIA)
        )
    else:
        target_verified = len(tl_blockers) == 0 and len(art_blockers) == 0

    summary = {
        "role": role,
        "number": t_num,
        "kind": t_kind,
        "state": t_state or None,
        "head_sha": t_head,
        "has_waiting_label": has_waiting_label,
        "assignees": obs_assignees,
        "has_temporary_assignee": has_temporary_assignee,
        "other_ownership": effective_other_ownership,
        "ownership_reason": effective_ownership_reason,
        "verified": target_verified,
        "criteria": reconciled_criteria,
        "blockers": tl_blockers + art_blockers,
    }
    return summary, tl_blockers, art_blockers


def _evaluate_manual_handoff(
    boundary: Mapping[str, Any], *, master_commit: str | None, repo_root: Path = REPO_ROOT,
    label: str = "manual_testing_boundary", authoritative_observations: Mapping[str, Any] | None = None,
    require_authoritative: bool = False,
    expected_positive_artifact_sha256: str | None = None,
) -> dict[str, Any]:
    _validate_manual_testing_boundary(boundary, label=label)
    contract = _load_manual_handoff_contract(repo_root)
    registered_case_id = _resolve_registered_m13_case_id(repo_root)
    if boundary.get("waiting_label") not in (None, contract["waiting_label"]):
        raise M13VerificationError(f"{label}.waiting_label={boundary.get('waiting_label')!r} != {contract['waiting_label']!r}")

    schema_blockers: list[str] = [] if boundary["recorded_by_owner"] else ["recorded_by_owner is False (manual hardware and visual/audio/UX handoff still open)"]
    timeline_auth_blockers: list[str] = []
    target_auth_blockers: list[str] = []
    criteria_summary: dict[str, dict[str, Any]] = {}
    criteria_map = boundary.get("criteria")
    comment_shapes = ("repository_issue_comment", "repository_pull_comment", "repository_pull_review")

    for cname in REQUIRED_MANUAL_CRITERIA:
        entry = criteria_map.get(cname) if isinstance(criteria_map, Mapping) else None
        if not isinstance(entry, Mapping):
            criteria_summary[cname] = {
                "schema_valid": False, "timeline_verified": False, "target_artifact_bound": False,
                "authoritatively_verified": False, "verified": False, "recorded_by_owner": False,
                "outcome": None, "evidence_url_shape": None, "observed_positive_artifact_sha256": None,
                "observed_completion_criteria": None, "observed_activation_criteria": None,
                "blockers": ["missing criterion entry"],
            }
            schema_blockers.append(f"{cname}: missing criterion entry")
            continue

        csb: list[str] = []
        if entry.get("bypassed") is not False:
            csb.append("bypassed must be explicitly False")
        if entry.get("recorded_by_owner") is not True:
            csb.append("recorded_by_owner is not True")
        csb.extend(
            _validate_completion_fields(
                entry, expected_case_id=registered_case_id, master_commit=master_commit, contract=contract
            )
        )
        entry_criteria, entry_crit_errs = _extract_declared_manual_criteria(entry, required=False)
        if entry_crit_errs:
            csb.extend(entry_crit_errs)
        elif entry_criteria is not None and cname not in entry_criteria:
            csb.append(
                f"cross_criterion_replay: criterion entry manual_criteria={sorted(entry_criteria)!r} "
                f"does not cover {cname!r}"
            )
        for url_field in ("completion_comment_url", "activation_comment_url"):
            if entry.get(url_field) is not None and _match_github_evidence_url(entry[url_field], comment_shapes) is None:
                csb.append(f"{url_field} {entry[url_field]!r} is not an accepted comment URL")

        obs_cid = obs_auth = obs_aid = obs_pos_sha = None
        obs_comp_criteria: frozenset[str] | None = None
        obs_act_criteria: frozenset[str] | None = None
        cab_timeline: list[str] = []
        cab_target: list[str] = []
        if not require_authoritative:
            cab_timeline = ["owner-authored completion and activation GitHub comments not authoritatively observed"]
        elif not isinstance(authoritative_observations, Mapping):
            cab_timeline = ["authoritative GitHub manual-handoff comment observations missing"]
        else:
            (
                obs_cid, obs_auth, obs_aid, obs_pos_sha, obs_comp_criteria, obs_act_criteria,
                cab_timeline, cab_target,
            ) = _evaluate_observed_criterion(
                entry, authoritative_observations.get(cname), master_commit=master_commit, contract=contract,
                expected_case_id=registered_case_id,
                expected_criterion=cname,
                expected_positive_artifact_sha256=expected_positive_artifact_sha256,
                all_observations=authoritative_observations,
            )

        c_schema_ok = len(csb) == 0 and boundary["recorded_by_owner"]
        c_timeline_ok = require_authoritative and c_schema_ok and len(cab_timeline) == 0
        c_target_ok = c_timeline_ok and _is_valid_sha256_str(expected_positive_artifact_sha256) and len(cab_target) == 0
        c_auth_ok = c_timeline_ok and c_target_ok
        criteria_summary[cname] = {
            "schema_valid": c_schema_ok, "timeline_verified": c_timeline_ok, "target_artifact_bound": c_target_ok,
            "authoritatively_verified": c_auth_ok, "verified": c_auth_ok,
            "recorded_by_owner": entry.get("recorded_by_owner") is True, "outcome": entry.get("outcome"),
            "commit": entry.get("commit"), "evidence_url_shape": _match_github_evidence_url(entry.get("evidence_url"), contract["accepted_shapes"]),
            "observed_completion_comment_id": obs_cid, "observed_completion_author": obs_auth,
            "observed_activation_comment_id": obs_aid, "observed_positive_artifact_sha256": obs_pos_sha,
            "observed_completion_criteria": sorted(obs_comp_criteria) if obs_comp_criteria is not None else None,
            "observed_activation_criteria": sorted(obs_act_criteria) if obs_act_criteria is not None else None,
            "blockers": csb + cab_timeline + cab_target,
        }
        schema_blockers.extend(f"{cname}: {m}" for m in csb)
        timeline_auth_blockers.extend(f"{cname}: {m}" for m in cab_timeline)
        target_auth_blockers.extend(f"{cname}: {m}" for m in cab_target)

    target_set_tl_blockers: list[str] = []
    target_set_art_blockers: list[str] = []
    orig_summary: dict[str, Any] | None = None
    open_pr_summaries: list[dict[str, Any]] = []
    cleanup_summaries: list[dict[str, Any]] = []

    if require_authoritative and isinstance(authoritative_observations, Mapping):
        if isinstance(disc_err := authoritative_observations.get("target_discovery_error"), str) and disc_err.strip():
            target_set_tl_blockers.append(f"target_discovery_error: {disc_err.strip()}")

        evaluated_targets: dict[tuple[str, int], tuple[Mapping[str, Any], dict[str, Any]]] = {}

        if "originating_issue" not in authoritative_observations or authoritative_observations.get("originating_issue") is None:
            target_set_tl_blockers.append(
                f"missing authoritative originating_issue (#{M13_ISSUE_NUMBER}) observation required by {MANUAL_HANDOFF_CONTRACT_REL}"
            )
        else:
            orig_raw = authoritative_observations["originating_issue"]
            orig_summary, orig_tl, orig_art = _reconcile_handoff_target(
                orig_raw, role="originating_issue", master_commit=master_commit, contract=contract,
                expected_case_id=registered_case_id,
                expected_positive_artifact_sha256=expected_positive_artifact_sha256,
                expected_issue_number=M13_ISSUE_NUMBER,
            )
            target_set_tl_blockers.extend(orig_tl)
            target_set_art_blockers.extend(orig_art)
            if isinstance(orig_raw, Mapping) and orig_raw.get("kind") == "issue" and _is_strict_int(orig_raw.get("number")):
                evaluated_targets[("issue", orig_raw["number"])] = (orig_raw, orig_summary)

        raw_open_prs = authoritative_observations.get("linked_open_implementation_prs")
        if not isinstance(raw_open_prs, list):
            target_set_tl_blockers.append(
                f"missing authoritative linked_open_implementation_prs discovery list for issue #{M13_ISSUE_NUMBER} "
                f"(required by {MANUAL_HANDOFF_CONTRACT_REL} queue.require_every_linked_open_implementation_pr)"
            )
        else:
            for open_pr_raw in raw_open_prs:
                pr_sum, pr_tl, pr_art = _reconcile_handoff_target(
                    open_pr_raw, role="linked_open_implementation_pr", master_commit=master_commit, contract=contract,
                    expected_case_id=registered_case_id,
                    expected_positive_artifact_sha256=expected_positive_artifact_sha256,
                )
                open_pr_summaries.append(pr_sum)
                target_set_tl_blockers.extend(pr_tl)
                target_set_art_blockers.extend(pr_art)
                if isinstance(open_pr_raw, Mapping) and open_pr_raw.get("kind") == "pr" and _is_strict_int(open_pr_raw.get("number")):
                    evaluated_targets[("pr", open_pr_raw["number"])] = (open_pr_raw, pr_sum)

        raw_cleanup = authoritative_observations.get("labeled_cleanup_targets")
        if not isinstance(raw_cleanup, list):
            target_set_tl_blockers.append(
                f"missing authoritative labeled_cleanup_targets discovery list for issue #{M13_ISSUE_NUMBER} "
                f"(required by {MANUAL_HANDOFF_CONTRACT_REL} completion.comment.required_per_cleanup_target)"
            )
        else:
            for ct_raw in raw_cleanup:
                if (
                    isinstance(ct_raw, Mapping)
                    and ct_raw.get("kind") in ("pr", "issue")
                    and _is_strict_int(ct_raw.get("number"))
                    and not (isinstance(ct_raw.get("error"), str) and ct_raw["error"].strip())
                    and (ct_key := (ct_raw["kind"], ct_raw["number"])) in evaluated_targets
                ):
                    prev_raw, prev_sum = evaluated_targets[ct_key]
                    if (
                        prev_raw.get("state") == ct_raw.get("state")
                        and prev_raw.get("head_sha") == ct_raw.get("head_sha")
                        and prev_raw.get("has_waiting_label") == ct_raw.get("has_waiting_label")
                        and prev_raw.get("labels") == ct_raw.get("labels")
                        and prev_raw.get("has_temporary_assignee") == ct_raw.get("has_temporary_assignee")
                        and prev_raw.get("assignees") == ct_raw.get("assignees")
                        and prev_raw.get("assignee") == ct_raw.get("assignee")
                        and prev_raw.get("other_ownership") == ct_raw.get("other_ownership")
                        and prev_raw.get("ownership_reason") == ct_raw.get("ownership_reason")
                        and prev_raw.get("issue_comments") == ct_raw.get("issue_comments")
                    ):
                        cleanup_summaries.append(dict(prev_sum, role="labeled_cleanup_target"))
                        continue
                ct_sum, ct_tl, ct_art = _reconcile_handoff_target(
                    ct_raw, role="labeled_cleanup_target", master_commit=master_commit, contract=contract,
                    expected_case_id=registered_case_id,
                    expected_positive_artifact_sha256=expected_positive_artifact_sha256,
                )
                cleanup_summaries.append(ct_sum)
                target_set_tl_blockers.extend(ct_tl)
                target_set_art_blockers.extend(ct_art)

    timeline_auth_blockers.extend(target_set_tl_blockers)
    target_auth_blockers.extend(target_set_art_blockers)

    targets_summary = {
        "originating_issue": orig_summary,
        "linked_open_implementation_prs": open_pr_summaries,
        "labeled_cleanup_targets": cleanup_summaries,
        "verified": require_authoritative and len(target_set_tl_blockers) == 0 and len(target_set_art_blockers) == 0,
        "blockers": target_set_tl_blockers + target_set_art_blockers,
    }

    schema_valid = len(schema_blockers) == 0
    timeline_verified = require_authoritative and schema_valid and len(timeline_auth_blockers) == 0
    target_artifact_bound = timeline_verified and _is_valid_sha256_str(expected_positive_artifact_sha256) and len(target_auth_blockers) == 0
    auth_verified = timeline_verified and target_artifact_bound
    auth_blockers = timeline_auth_blockers + target_auth_blockers
    return {
        "schema": contract["schema"], "waiting_label": contract["waiting_label"], "owner_login": contract["owner_login"],
        "required_case_id": registered_case_id, "expected_positive_artifact_sha256": expected_positive_artifact_sha256,
        "recorded_by_owner": boundary["recorded_by_owner"], "schema_valid": schema_valid,
        "timeline_verified": timeline_verified, "target_artifact_bound": target_artifact_bound,
        "authoritatively_verified": auth_verified, "verified": auth_verified, "criteria": criteria_summary,
        "targets": targets_summary,
        "schema_blockers": schema_blockers, "timeline_blockers": timeline_auth_blockers,
        "target_artifact_blockers": target_auth_blockers, "authoritative_blockers": auth_blockers,
        "blockers": schema_blockers + auth_blockers,
    }


# =============================================================================
# 5. Published Grado Release Artifact & Authoritative Delivery Observation
# =============================================================================
def _extract_asset_sha256(asset: Mapping[str, Any]) -> str | None:
    raw = asset.get("digest") if asset.get("digest") is not None else asset.get("sha256")
    if not isinstance(raw, str):
        return None
    val = raw.strip().lower().removeprefix("sha256:")
    return val if _is_valid_sha256_str(val) else None


def _normalize_release_record(rel: Mapping[str, Any]) -> dict[str, Any]:
    rec: dict[str, Any] = {
        "id": rel.get("id"), "tag_name": rel.get("tag_name"), "name": rel.get("name"),
        "html_url": rel.get("html_url"), "draft": rel.get("draft"), "prerelease": rel.get("prerelease"),
        "target_commitish": rel.get("target_commitish"), "resolved_tag_commit": rel.get("resolved_tag_commit"),
        "tag_resolution_error": rel.get("tag_resolution_error"), "published_at": rel.get("published_at"),
        "assets": [
            {"id": a.get("id"), "name": a.get("name"), "size": a.get("size"), "state": a.get("state"),
             "sha256": _extract_asset_sha256(a), "browser_download_url": a.get("browser_download_url")}
            for a in (rel.get("assets") or ()) if isinstance(a, Mapping)
        ],
    }
    if isinstance(rel.get("manifest"), Mapping):
        rec["manifest"] = dict(rel["manifest"])
    return rec


def _has_complete_expected_package_identities(expected_package_files: Any, expected_patch_sha256: Any) -> bool:
    if not isinstance(expected_package_files, Mapping) or frozenset(expected_package_files.keys()) != GRADO_RELEASE_REQUIRED_FILES:
        return False
    for fname in GRADO_RELEASE_REQUIRED_FILES:
        entry = expected_package_files.get(fname)
        if not isinstance(entry, Mapping) or not _is_strict_int(entry.get("size")) or entry["size"] <= 0 or not _is_valid_sha256_str(entry.get("sha256")):
            return False
    return _is_valid_sha256_str(expected_patch_sha256) and expected_package_files[GRADO_PATCH_FILENAME]["sha256"] == expected_patch_sha256


def _resolve_release_tag_commit(
    api: worktree_cleanup.GitHub, prefix: str, tag_name: Any, *, max_depth: int = 8
) -> tuple[str | None, str | None]:
    """Resolve repos/{owner}/{repo}/git/ref/tags/{tag_name}, peeling annotated tags up to max_depth."""
    if not isinstance(tag_name, str) or not tag_name.strip():
        return None, "release missing valid tag_name"
    parts = tag_name.split("/")
    if tag_name != tag_name.strip() or tag_name.startswith("/") or tag_name.endswith("/") or any(p in ("", ".", "..") for p in parts) or any(ord(ch) < 32 for ch in tag_name):
        return None, f"release tag_name {tag_name!r} is malformed"
    encoded = quote(tag_name, safe="/")
    try:
        ref_obj = api.get(f"{prefix}/git/ref/tags/{encoded}")
    except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
        return None, f"failed to resolve tag ref {tag_name!r}: {err}"
    expected_ref = f"refs/tags/{tag_name}"
    if not isinstance(ref_obj, Mapping) or ref_obj.get("ref") != expected_ref:
        return None, f"tag ref {expected_ref!r} missing or ambiguous"

    obj = ref_obj.get("object")
    seen_tag_shas: set[str] = set()
    depth = 0
    while isinstance(obj, Mapping):
        obj_type, obj_sha = obj.get("type"), obj.get("sha")
        if obj_type == "commit":
            if _is_valid_commit_str(obj_sha):
                return obj_sha, None
            return None, f"tag {tag_name!r} resolved to invalid commit SHA {obj_sha!r}"
        if obj_type != "tag":
            return None, f"tag {tag_name!r} resolved to non-commit object type {obj_type!r}"
        if not isinstance(obj_sha, str) or not _SHA1_RE.fullmatch(obj_sha):
            return None, f"annotated tag {tag_name!r} has invalid tag object SHA {obj_sha!r}"
        if obj_sha in seen_tag_shas or depth >= max_depth:
            return None, f"annotated tag {tag_name!r} exceeded peeling depth {max_depth} or hit cycle"
        seen_tag_shas.add(obj_sha)
        depth += 1
        try:
            tag_obj = api.get(f"{prefix}/git/tags/{obj_sha}")
        except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
            return None, f"failed to peel annotated tag {tag_name!r} ({obj_sha}): {err}"
        if not isinstance(tag_obj, Mapping):
            return None, f"annotated tag {tag_name!r} ({obj_sha}) response malformed"
        if tag_obj.get("sha") not in (None, obj_sha):
            return None, f"annotated tag {tag_name!r} sha mismatch ({tag_obj.get('sha')!r} != {obj_sha!r})"
        obj = tag_obj.get("object")
    return None, f"tag {tag_name!r} ref object malformed"


def _evaluate_published_grado_release(
    release_obs: Any, *, master_commit: str,
    expected_package_files: Mapping[str, Mapping[str, Any]] | None = None,
    expected_patch_sha256: str | None = None,
) -> dict[str, Any]:
    """Verify an observed non-draft published Grado GitHub Release whose resolved tag commit
    (peeling annotated tags) and target_commitish equal master_commit and whose 5 uploaded assets
    match the audited production package's exact sizes and SHA-256 digests."""
    def _fail(blockers: list[str]) -> dict[str, Any]:
        return {"verified": False, "matched_release": None, "framework_ci_publisher_scope": FRAMEWORK_CI_PUBLISHER_NOTE, "blockers": blockers}

    if not _has_complete_expected_package_identities(expected_package_files, expected_patch_sha256):
        return _fail([
            "audited production package identities and qualified target ROM binding are required to verify "
            "published Grado GitHub Release assets (standalone check-completion is evidence-only; run "
            "check-all with --package-dir, production FE8U rev-0 --base-rom, and exact-master "
            "--expected-target-rom)"
        ])
    if not isinstance(release_obs, Mapping):
        return _fail([f"authoritative published Grado GitHub Release observation missing ({FRAMEWORK_CI_PUBLISHER_NOTE})"])
    blockers = [f"published Grado GitHub Release observation failed: {release_obs['error'].strip()}"] if isinstance(release_obs.get("error"), str) and release_obs["error"].strip() else []
    releases = release_obs.get("releases")
    if not isinstance(releases, list):
        return _fail(blockers + [f"published Grado GitHub Release list missing ({FRAMEWORK_CI_PUBLISHER_NOTE})"])

    near_misses: list[str] = []
    for raw_rel in releases:
        if not isinstance(raw_rel, Mapping):
            continue
        rel = _normalize_release_record(raw_rel)
        tag = rel.get("tag_name") or f"id={rel.get('id')!r}"
        probs: list[str] = []
        if not isinstance(rel.get("tag_name"), str) or not rel["tag_name"].strip():
            probs.append(f"release {tag!r} missing valid tag_name")
        if rel.get("draft") is not False:
            probs.append(f"release {tag!r} is a draft (draft={rel.get('draft')!r})")
        if rel.get("prerelease") is not False:
            probs.append(f"release {tag!r} is not a final release (prerelease={rel.get('prerelease')!r})")
        if _parse_iso_timestamp(rel.get("published_at")) is None:
            probs.append(f"release {tag!r} missing valid published_at timestamp")
        if isinstance(rel.get("tag_resolution_error"), str) and rel["tag_resolution_error"].strip():
            probs.append(f"release {tag!r} tag resolution failed: {rel['tag_resolution_error'].strip()}")
        resolved_commit = rel.get("resolved_tag_commit")
        if not _is_valid_commit_str(resolved_commit):
            probs.append(f"release {tag!r} missing valid resolved_tag_commit (got {resolved_commit!r})")
        elif resolved_commit != master_commit:
            probs.append(f"release {tag!r} resolved_tag_commit={resolved_commit!r} != master_commit={master_commit!r}")
        if rel.get("target_commitish") != master_commit:
            probs.append(f"release {tag!r} target_commitish={rel.get('target_commitish')!r} != master_commit={master_commit!r}")

        by_name: dict[str, Mapping[str, Any]] = {}
        for asset in rel["assets"]:
            aname = asset.get("name")
            if not isinstance(aname, str) or not aname.strip():
                probs.append(f"release {tag!r} has unnamed asset")
                continue
            if Path(aname).suffix.lower() in FORBIDDEN_RELEASE_ASSET_EXTENSIONS:
                probs.append(f"release {tag!r} contains forbidden asset {aname!r}")
            if aname in by_name:
                probs.append(f"release {tag!r} has duplicate asset {aname!r}")
            by_name[aname] = asset

        present = frozenset(by_name)
        if present != GRADO_RELEASE_REQUIRED_FILES:
            probs.append(f"release {tag!r} asset allowlist mismatch (missing={sorted(GRADO_RELEASE_REQUIRED_FILES - present)}, extra={sorted(present - GRADO_RELEASE_REQUIRED_FILES)})")

        assert isinstance(expected_package_files, Mapping)
        for fname in sorted(GRADO_RELEASE_REQUIRED_FILES & present):
            asset = by_name[fname]
            if asset.get("state") != "uploaded":
                probs.append(f"release {tag!r} asset {fname!r} state={asset.get('state')!r} != 'uploaded'")
            if not _is_strict_int(asset.get("size")) or asset["size"] <= 0:
                probs.append(f"release {tag!r} asset {fname!r} has invalid size {asset.get('size')!r}")
            if not _is_valid_sha256_str(asset.get("sha256")):
                probs.append(f"release {tag!r} asset {fname!r} missing valid sha256 digest")
            exp = expected_package_files[fname]
            if asset.get("size") != exp.get("size"):
                probs.append(f"release {tag!r} asset {fname!r} size {asset.get('size')!r} != package size {exp.get('size')!r}")
            if asset.get("sha256") != exp.get("sha256"):
                probs.append(f"release {tag!r} asset {fname!r} sha256 {asset.get('sha256')!r} != verified package sha256 {exp.get('sha256')!r}")

        if expected_patch_sha256 and GRADO_PATCH_FILENAME in by_name and by_name[GRADO_PATCH_FILENAME].get("sha256") != expected_patch_sha256:
            probs.append(f"release {tag!r} patch sha256 disagrees with verified manifest patch_sha256")
        if isinstance(pub_m := rel.get("manifest"), Mapping):
            if pub_m.get("git_commit") != master_commit:
                probs.append(f"release {tag!r} manifest.git_commit={pub_m.get('git_commit')!r} != {master_commit!r}")
            if expected_patch_sha256 and pub_m.get("patch_sha256") != expected_patch_sha256:
                probs.append(f"release {tag!r} manifest.patch_sha256 disagrees with verified package")

        if not probs:
            return {
                "verified": True,
                "matched_release": {
                    "id": rel["id"], "tag_name": rel["tag_name"], "html_url": rel["html_url"],
                    "target_commitish": rel["target_commitish"], "resolved_tag_commit": rel["resolved_tag_commit"],
                    "published_at": rel["published_at"],
                    "asset_digests": {fname: by_name[fname]["sha256"] for fname in sorted(by_name)},
                },
                "framework_ci_publisher_scope": FRAMEWORK_CI_PUBLISHER_NOTE, "blockers": [],
            }
        near_misses.extend(probs)

    blockers.append(
        ("no published Grado GitHub Release matched verified package & master_commit: " + "; ".join(near_misses[:6]))
        if near_misses
        else f"no published non-draft Grado GitHub Release observed for master_commit {master_commit} ({FRAMEWORK_CI_PUBLISHER_NOTE})"
    )
    return _fail(blockers)


def _fetch_github_comment(
    api: worktree_cleanup.GitHub, repo_name: str, url: Any, *, role: str
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None]:
    parsed = _parse_github_comment_url(url, expected_repo=repo_name)
    if parsed is None:
        return None, None, f"{role} URL {url!r} is not a GitHub comment URL for repository {repo_name!r}"
    try:
        obj = api.get(parsed["endpoint"])
    except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
        return None, parsed, f"failed to fetch {role} comment {url!r}: {err}"
    if not isinstance(obj, Mapping) or obj.get("id") != parsed["comment_id"]:
        return None, parsed, f"{role} comment {url!r} response malformed or comment id mismatch"

    t_num, cid = parsed["target_number"], parsed["comment_id"]
    if parsed["kind"] == "issue_comment":
        exp_api = f"https://api.github.com/repos/{repo_name}/issues/{t_num}"
        exp_htmls = {f"https://github.com/{repo_name}/{t}/{t_num}#issuecomment-{cid}" for t in ("issues", "pull")}
        api_url, html_url = obj.get("issue_url"), obj.get("html_url")
    else:
        exp_api = f"https://api.github.com/repos/{repo_name}/pulls/{t_num}"
        exp_htmls = {f"https://github.com/{repo_name}/pull/{t_num}#discussion_r{cid}"}
        api_url, html_url = obj.get("pull_request_url"), obj.get("html_url")

    if (api_url is None and html_url is None) or (api_url is not None and api_url != exp_api) or (html_url is not None and html_url not in exp_htmls):
        return None, parsed, f"{role} comment {url!r} does not belong to expected issue/PR #{t_num}"
    user = obj.get("user")
    return (
        {
            "id": obj["id"], "kind": parsed["kind"], "url": url, "html_url": html_url, "repo": repo_name,
            "target_number": t_num, "author": user.get("login") if isinstance(user, Mapping) else None,
            "body": obj.get("body"), "created_at": obj.get("created_at"), "updated_at": obj.get("updated_at"),
        },
        parsed, None,
    )


def _normalize_timeline_comment(
    item: Mapping[str, Any], *, repo_name: str, target_number: int, kind: str
) -> dict[str, Any]:
    return {
        "id": item.get("id"), "kind": kind, "html_url": item.get("html_url"), "repo": repo_name,
        "target_number": target_number,
        "author": item["user"].get("login") if isinstance(item.get("user"), Mapping) else None,
        "body": item.get("body"), "created_at": item.get("created_at"), "updated_at": item.get("updated_at"),
    }


def _timeline_had_label_event(events: Sequence[Mapping[str, Any]], label_name: str) -> bool:
    """Return True iff GitHub issue/PR timeline history contains a labeled or unlabeled event for label_name."""
    for ev in events:
        if not isinstance(ev, Mapping) or ev.get("event") not in ("labeled", "unlabeled"):
            continue
        lb = ev.get("label")
        if isinstance(lb, Mapping) and lb.get("name") == label_name:
            return True
        if isinstance(lb, str) and lb == label_name:
            return True
    return False


def _inspect_handoff_comment_history(
    comments: Sequence[Mapping[str, Any]],
    *,
    mention: str,
    owner_login: str,
    allowed_outcomes: Sequence[str],
    case_id_pattern: str,
    expected_case_id: str,
) -> tuple[bool, bool, bool]:
    """Inspect a PR's comment timeline for prior manual-testing handoff activation or typed owner
    handoff outcome comments so previously activated cleanup targets remain discoverable even after
    `waiting-for-manual-testing` and temporary assignee cleanup.

    Returns `(has_any_handoff, has_expected_case_handoff, has_only_foreign_owner_cases)`.
    """
    owner_low = owner_login.strip().lower()
    case_re = re.compile(case_id_pattern)
    has_any_handoff = False
    has_expected_case_handoff = False
    has_unscoped_or_invalid_case = False
    owner_foreign_cases: set[str] = set()

    for item in comments:
        if not isinstance(item, Mapping):
            continue
        cf, c_errs = _parse_handoff_comment_body(item.get("body"), mention=mention)
        is_act_shaped = (
            cf.get("merge_hold") is True
            and cf.get("closure_hold") is True
            and (
                cf.get("_mention_present") is True
                or (isinstance(cf.get("case_id"), str) and isinstance(cf.get("commit"), str))
            )
        )
        is_owner = isinstance(item.get("author"), str) and item["author"].strip().lower() == owner_low
        raw_case = cf.get("case_id")
        valid_case = isinstance(raw_case, str) and case_re.fullmatch(raw_case) is not None
        has_outcome = (cf.get("outcome") in allowed_outcomes) or any("outcome" in e for e in c_errs)
        is_owner_outcome = is_owner and valid_case and has_outcome

        if not is_act_shaped and not is_owner_outcome:
            continue

        has_any_handoff = True
        if valid_case:
            if raw_case == expected_case_id:
                has_expected_case_handoff = True
            elif is_owner_outcome:
                owner_foreign_cases.add(raw_case)
        else:
            has_unscoped_or_invalid_case = True

    has_only_foreign_owner_cases = (
        bool(owner_foreign_cases)
        and not has_expected_case_handoff
        and not has_unscoped_or_invalid_case
    )
    return has_any_handoff, has_expected_case_handoff, has_only_foreign_owner_cases


def _timeline_sort_key(item: Mapping[str, Any]) -> tuple[int, datetime, int, str]:
    ts = _parse_iso_timestamp(item.get("created_at"))
    cid = item["id"] if _is_strict_int(item.get("id")) else 0
    kind = _comment_kind(item)
    if ts is None:
        return (1, datetime.max.replace(tzinfo=timezone.utc), cid, kind)
    return (0, ts, cid, kind)


def _observe_manual_criteria(
    api: worktree_cleanup.GitHub,
    repo_name: str,
    manual_testing_boundary: Mapping[str, Any] | None,
    *,
    waiting_label: str = "waiting-for-manual-testing",
    temporary_assignee: str = "laqieer",
    originating_issue_number: int = M13_ISSUE_NUMBER,
    linked_open_pr_discoverer: Callable[..., Sequence[int]] | None = None,
    labeled_cleanup_target_discoverer: Callable[..., Sequence[int]] | None = None,
    contract: Mapping[str, Any] | None = None,
    expected_case_id: str = M13_CASE_ID,
) -> dict[str, Any]:
    """Observe owner completion comments, optional explicit activations, live PR state/head metadata
    (for both direct /pull/<num> URLs and /issues/<num> PR aliases per open_pr_head_validation),
    complete chronological issue/PR comment timelines (merging BOTH issues/{num}/comments and
    pulls/{num}/comments for every PR target and preserving updated_at), AND ALWAYS discover the
    complete authoritative .github/manual-testing-handoff.json target set for originating issue #341:
      - Originating issue #341,
      - Every linked open implementation PR referencing/closing #341,
      - Every cleanup target currently OR previously labeled `waiting-for-manual-testing` or
        activated for manual testing linked to #341 (even if closed, superseded, or already
        cleaned of its label/temporary assignee), while excluding unrelated historical PRs."""
    out: dict[str, Any] = {}
    criteria_map = manual_testing_boundary.get("criteria") if isinstance(manual_testing_boundary, Mapping) else None
    pr_meta_cache: dict[int, dict[str, Any]] = {}
    issue_meta_cache: dict[int, dict[str, Any]] = {}
    comments_cache: dict[tuple[bool, int], list[dict[str, Any]]] = {}
    timeline_cache: dict[int, tuple[list[dict[str, Any]] | None, str | None, dict[str, Any] | None, str | None]] = {}
    criterion_pr_nums: set[int] = set()
    temp_assignee_low = temporary_assignee.strip().lower()
    resolved_contract = contract if isinstance(contract, Mapping) else _load_manual_handoff_contract(REPO_ROOT)
    handoff_mention = str(resolved_contract["activation_mention"])
    handoff_owner = str(resolved_contract["owner_login"])
    handoff_outcomes = tuple(resolved_contract["allowed_outcomes"])
    handoff_case_pat = str(resolved_contract["completion_fields"]["case_id"]["pattern"])

    def _get_pr_meta(pnum: int) -> dict[str, Any]:
        if pnum not in pr_meta_cache:
            pr_obj = api.get(f"repos/{repo_name}/pulls/{pnum}")
            if not isinstance(pr_obj, Mapping) or pr_obj.get("number") != pnum:
                raise ValueError(f"PR #{pnum} metadata response malformed")
            pr_state = str(pr_obj.get("state") or "").strip().lower()
            if pr_state not in ("open", "closed"):
                raise ValueError(f"PR #{pnum} has invalid state {pr_obj.get('state')!r}")
            head_obj = pr_obj.get("head")
            head_sha = head_obj.get("sha") if isinstance(head_obj, Mapping) else None
            if not _is_valid_commit_str(head_sha):
                raise ValueError(f"PR #{pnum} missing valid head.sha: {head_sha!r}")
            pr_meta_cache[pnum] = {
                "is_pr": True, "number": pnum, "state": pr_state, "head_sha": head_sha,
                "merged": pr_obj.get("merged") is True, "merge_commit_sha": pr_obj.get("merge_commit_sha"),
                "labels": list(pr_obj.get("labels")) if isinstance(pr_obj.get("labels"), list) else [],
                "assignees": _extract_assignee_logins(pr_obj),
                "has_body_or_title": ("body" in pr_obj or "title" in pr_obj),
                "title": str(pr_obj.get("title") or ""),
                "body": str(pr_obj.get("body") or ""),
            }
        return pr_meta_cache[pnum]

    def _get_issue_meta(inum: int) -> dict[str, Any]:
        if inum not in issue_meta_cache:
            iobj = api.get(f"repos/{repo_name}/issues/{inum}")
            if not isinstance(iobj, Mapping) or iobj.get("number") != inum:
                raise ValueError(f"issue/PR #{inum} metadata response malformed")
            issue_meta_cache[inum] = dict(iobj)
        return issue_meta_cache[inum]

    def _get_target_comments(t_num: int, *, is_pr: bool) -> list[dict[str, Any]]:
        key = (is_pr, t_num)
        if key not in comments_cache:
            merged: list[dict[str, Any]] = [
                _normalize_timeline_comment(it, repo_name=repo_name, target_number=t_num, kind="issue_comment")
                for it in api.pages(f"repos/{repo_name}/issues/{t_num}/comments")
                if isinstance(it, Mapping)
            ]
            if is_pr:
                merged.extend(
                    _normalize_timeline_comment(it, repo_name=repo_name, target_number=t_num, kind="pull_review_comment")
                    for it in api.pages(f"repos/{repo_name}/pulls/{t_num}/comments")
                    if isinstance(it, Mapping)
                )
            merged.sort(key=_timeline_sort_key)
            comments_cache[key] = merged
        return list(comments_cache[key])

    for cname in REQUIRED_MANUAL_CRITERIA:
        entry = criteria_map.get(cname) if isinstance(criteria_map, Mapping) else None
        if not isinstance(entry, Mapping):
            out[cname] = {"completion_comment": None, "activation_comment": None, "issue_comments": None, "target_pr": None, "error": "missing manual criterion entry to observe on GitHub"}
            continue
        comp_rec, comp_parsed, comp_err = _fetch_github_comment(
            api, repo_name, entry.get("completion_comment_url") or entry.get("evidence_url"), role="completion"
        )
        if comp_err or comp_rec is None or comp_parsed is None:
            out[cname] = {"completion_comment": None, "activation_comment": None, "issue_comments": None, "target_pr": None, "error": comp_err or "completion comment observation failed"}
            continue

        t_num = comp_parsed["target_number"]
        if t_num not in timeline_cache:
            t_comments: list[dict[str, Any]] | None = None
            t_err: str | None = None
            target_pr: dict[str, Any] | None = None
            target_pr_err: str | None = None
            try:
                is_pr = (
                    comp_parsed["target_type"] == "pull"
                    or comp_parsed["kind"] == "pull_review_comment"
                    or str(comp_rec.get("html_url") or "").startswith(f"https://github.com/{repo_name}/pull/{t_num}#")
                )
                target_obj: Mapping[str, Any] | None = None
                if not is_pr:
                    target_obj = _get_issue_meta(t_num)
                    is_pr = "pull_request" in target_obj and target_obj["pull_request"] is not None

                if is_pr:
                    criterion_pr_nums.add(t_num)
                    pmeta = _get_pr_meta(t_num)
                    t_assignees = list(pmeta["assignees"])
                    target_pr = {
                        "is_pr": True, "number": t_num, "state": pmeta["state"], "head_sha": pmeta["head_sha"],
                        "merged": pmeta["merged"], "merge_commit_sha": pmeta["merge_commit_sha"],
                        "has_waiting_label": _has_label(pmeta["labels"], waiting_label),
                        "assignees": t_assignees,
                        "has_temporary_assignee": any(a.lower() == temp_assignee_low for a in t_assignees),
                    }
                else:
                    t_assignees = _extract_assignee_logins(target_obj) if isinstance(target_obj, Mapping) else []
                    target_pr = {
                        "is_pr": False, "number": t_num,
                        "state": str(target_obj.get("state") or "").strip().lower() if isinstance(target_obj, Mapping) else None,
                        "head_sha": None,
                        "has_waiting_label": _has_label(target_obj.get("labels"), waiting_label) if isinstance(target_obj, Mapping) else False,
                        "assignees": t_assignees,
                        "has_temporary_assignee": any(a.lower() == temp_assignee_low for a in t_assignees),
                    }

                t_comments = _get_target_comments(t_num, is_pr=is_pr)
            except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
                t_err = f"failed to fetch issue/PR #{t_num} metadata or timeline comments: {err}"
                target_pr_err = t_err
            timeline_cache[t_num] = (t_comments, t_err, target_pr, target_pr_err)
        t_comments, t_err, target_pr, target_pr_err = timeline_cache[t_num]

        act_rec = act_err = None
        if (act_url := entry.get("activation_comment_url")) is not None:
            act_rec, act_parsed, act_err = _fetch_github_comment(api, repo_name, act_url, role="activation")
            if act_err is None and act_parsed is not None and act_parsed["target_number"] != t_num:
                act_err, act_rec = f"activation comment URL targets issue/PR #{act_parsed['target_number']}, not #{t_num}", None

        out[cname] = {
            "completion_comment": comp_rec, "activation_comment": act_rec,
            "activation_error": act_err, "timeline_error": t_err, "issue_comments": t_comments,
            "target_pr": target_pr, "target_pr_error": target_pr_err, "error": None,
        }

    # Always observe originating issue (#341) + discover every linked open implementation PR
    # and every labeled cleanup target linked to #341 per .github/manual-testing-handoff.json.
    originating_issue_obs: dict[str, Any]
    try:
        orig_meta = _get_issue_meta(originating_issue_number)
        if "pull_request" in orig_meta and orig_meta["pull_request"] is not None:
            raise ValueError(f"originating issue #{originating_issue_number} unexpectedly returned a PR")
        orig_comments = _get_target_comments(originating_issue_number, is_pr=False)
        orig_assignees = _extract_assignee_logins(orig_meta)
        originating_issue_obs = {
            "number": originating_issue_number,
            "kind": "issue",
            "state": str(orig_meta.get("state") or "").strip().lower() or None,
            "has_waiting_label": _has_label(orig_meta.get("labels"), waiting_label),
            "assignees": orig_assignees,
            "has_temporary_assignee": any(a.lower() == temp_assignee_low for a in orig_assignees),
            "issue_comments": orig_comments,
            "error": None,
        }
    except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
        originating_issue_obs = {
            "number": originating_issue_number,
            "kind": "issue",
            "state": None,
            "has_waiting_label": False,
            "assignees": [],
            "has_temporary_assignee": False,
            "issue_comments": None,
            "error": f"failed to observe originating issue #{originating_issue_number}: {err}",
        }

    linked_open_prs_obs: list[dict[str, Any]] = []
    labeled_cleanup_obs: list[dict[str, Any]] = []
    discovery_errors: list[str] = []

    close_orig_pat = _closing_keyword_pattern(originating_issue_number, issue_repo=repo_name, is_cross_repo=False)
    connected_prs: set[int] = set()
    historical_connected_prs: set[int] = set()
    xref_prs: set[int] = set()
    timeline_closing_kw_prs: set[int] = set()
    graphql_linked_prs: set[int] = set()
    injected_open_prs: set[int] = set()
    injected_labeled_prs: set[int] = set()

    try:
        timeline_events = _fetch_paginated_list(api, f"repos/{repo_name}/issues/{originating_issue_number}/timeline")
        for ev in timeline_events:
            ev_type = ev.get("event")
            if ev_type in ("connected", "disconnected"):
                source = ev.get("source")
                src_obj = (
                    source.get("issue")
                    if isinstance(source, Mapping) and isinstance(source.get("issue"), Mapping)
                    else (ev.get("subject") if isinstance(ev.get("subject"), Mapping) else None)
                )
                if isinstance(src_obj, Mapping):
                    src_repo, pr_num = _extract_timeline_pr_ref(src_obj)
                    if src_repo == repo_name and pr_num is not None:
                        if ev_type == "connected":
                            connected_prs.add(pr_num)
                            historical_connected_prs.add(pr_num)
                        else:
                            connected_prs.discard(pr_num)
            elif ev_type == "cross-referenced":
                source = ev.get("source")
                src_issue = source.get("issue") if isinstance(source, Mapping) else None
                if not isinstance(src_issue, Mapping) or not isinstance(src_issue.get("pull_request"), Mapping):
                    continue
                src_repo, pr_num = _extract_timeline_pr_ref(src_issue)
                if src_repo != repo_name or pr_num is None:
                    continue
                xref_prs.add(pr_num)
                t_title = _strip_markdown_code_and_quotes(str(src_issue.get("title") or ""))
                t_body = _strip_markdown_code_and_quotes(str(src_issue.get("body") or ""))
                if _has_closing_keyword(t_body, close_orig_pat) or _has_closing_keyword(t_title, close_orig_pat):
                    timeline_closing_kw_prs.add(pr_num)
    except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
        discovery_errors.append(
            f"failed to fetch timeline for originating issue #{originating_issue_number}: {err}"
        )

    try:
        for prepo, pnum in _query_closed_by_prs_graphql(
            api, repo_name, originating_issue_number, include_unmerged=True, strict=True
        ):
            if prepo == repo_name:
                graphql_linked_prs.add(pnum)
    except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
        discovery_errors.append(
            f"failed to query GraphQL closedByPullRequestsReferences for originating issue #{originating_issue_number}: {err}"
        )

    if linked_open_pr_discoverer is not None:
        try:
            for raw_n in linked_open_pr_discoverer(api, repo_name, originating_issue_number):
                if not _is_strict_int(raw_n) or raw_n <= 0:
                    raise ValueError(f"invalid PR number from linked_open_pr_discoverer: {raw_n!r}")
                injected_open_prs.add(raw_n)
        except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
            discovery_errors.append(f"linked_open_pr_discoverer failed: {err}")

    if labeled_cleanup_target_discoverer is not None:
        try:
            for raw_n in labeled_cleanup_target_discoverer(api, repo_name, originating_issue_number, waiting_label):
                if not _is_strict_int(raw_n) or raw_n <= 0:
                    raise ValueError(f"invalid target number from labeled_cleanup_target_discoverer: {raw_n!r}")
                injected_labeled_prs.add(raw_n)
        except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
            discovery_errors.append(f"labeled_cleanup_target_discoverer failed: {err}")

    candidate_pr_nums = sorted(
        connected_prs
        | historical_connected_prs
        | graphql_linked_prs
        | xref_prs
        | criterion_pr_nums
        | injected_open_prs
        | injected_labeled_prs
    )
    for pnum in candidate_pr_nums:
        try:
            pmeta = _get_pr_meta(pnum)
        except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
            discovery_errors.append(f"failed to inspect linked PR #{pnum} metadata: {err}")
            continue

        pr_labels = pmeta["labels"]
        if not pr_labels and pnum in issue_meta_cache:
            pr_labels = issue_meta_cache[pnum].get("labels") or []
        has_waiting = _has_label(pr_labels, waiting_label)
        pr_assignees = list(pmeta["assignees"])
        if not pr_assignees and pnum in issue_meta_cache:
            pr_assignees = _extract_assignee_logins(issue_meta_cache[pnum])
        has_temp_assignee = any(a.lower() == temp_assignee_low for a in pr_assignees)
        if pmeta["has_body_or_title"]:
            has_closing_kw = (
                _has_closing_keyword(_strip_markdown_code_and_quotes(pmeta["body"]), close_orig_pat)
                or _has_closing_keyword(_strip_markdown_code_and_quotes(pmeta["title"]), close_orig_pat)
            )
        else:
            has_closing_kw = pnum in timeline_closing_kw_prs

        is_open = pmeta["state"] == "open"
        is_direct_link = (
            pnum in graphql_linked_prs
            or pnum in connected_prs
            or pnum in historical_connected_prs
            or has_closing_kw
            or pnum in injected_open_prs
            or pnum in injected_labeled_prs
            or pnum in criterion_pr_nums
        )

        if pnum in graphql_linked_prs:
            relationship: str | None = "graphql_closed_by"
        elif pnum in connected_prs:
            relationship = "timeline_connected"
        elif has_closing_kw:
            relationship = "pr_closing_keyword"
        elif pnum in injected_open_prs:
            relationship = "injected_open_pr"
        elif has_waiting and (pnum in criterion_pr_nums or pnum in injected_labeled_prs):
            relationship = "waiting_label_linked"
        elif pnum in injected_labeled_prs:
            relationship = "injected_labeled_cleanup"
        elif pnum in criterion_pr_nums:
            relationship = "criterion_target"
        elif pnum in historical_connected_prs:
            relationship = "historical_timeline_connected"
        else:
            relationship = None

        is_labeled_cleanup = (
            (is_direct_link and has_waiting)
            or (pnum in injected_labeled_prs)
            or (pnum in criterion_pr_nums and has_temp_assignee)
            or (
                relationship
                in ("graphql_closed_by", "timeline_connected", "pr_closing_keyword", "historical_timeline_connected")
                and has_temp_assignee
            )
        )

        pr_comments: list[dict[str, Any]] | None = None
        pr_comment_err: str | None = None
        had_waiting_label_history = False
        had_handoff_comment_history = False

        # Discover previously activated or labeled cleanup targets from their GitHub history
        # (comment timeline + issue timeline labeled/unlabeled events) even after
        # `waiting-for-manual-testing` and temporary assignee cleanup, while excluding unrelated
        # historical PRs and cross-reference-only PRs (e.g. `Depends on #341`) that carry the
        # repo-wide `waiting-for-manual-testing` label for their own independent work.
        if (
            (not is_open and not is_labeled_cleanup)
            or (relationship == "historical_timeline_connected" and not is_labeled_cleanup)
            or (is_open and relationship is None and pnum in xref_prs)
        ):
            try:
                pr_comments = _get_target_comments(pnum, is_pr=True)
            except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
                discovery_errors.append(
                    f"failed to inspect linked PR #{pnum} comment history for manual-handoff cleanup discovery: {err}"
                )
                continue

            has_any_handoff, has_expected_case_handoff, _has_only_foreign_owner_cases = _inspect_handoff_comment_history(
                pr_comments,
                mention=handoff_mention,
                owner_login=handoff_owner,
                allowed_outcomes=handoff_outcomes,
                case_id_pattern=handoff_case_pat,
                expected_case_id=expected_case_id,
            )
            if is_direct_link:
                had_handoff_comment_history = has_any_handoff
            else:
                had_handoff_comment_history = has_expected_case_handoff

            if not had_handoff_comment_history and is_direct_link:
                try:
                    pr_tl_events = _fetch_paginated_list(api, f"repos/{repo_name}/issues/{pnum}/timeline")
                    had_waiting_label_history = _timeline_had_label_event(pr_tl_events, waiting_label)
                except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
                    discovery_errors.append(
                        f"failed to inspect linked PR #{pnum} timeline events for {waiting_label!r} history: {err}"
                    )
                    continue

            if had_handoff_comment_history or had_waiting_label_history:
                is_labeled_cleanup = True
                if relationship is None:
                    relationship = (
                        "historical_handoff_comment_linked"
                        if had_handoff_comment_history
                        else "historical_waiting_label_linked"
                    )

        if relationship is None:
            continue

        if (not is_open or relationship == "historical_timeline_connected") and not is_labeled_cleanup:
            continue

        if pr_comments is None:
            try:
                pr_comments = _get_target_comments(pnum, is_pr=True)
            except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
                pr_comment_err = f"failed to fetch PR #{pnum} comment timeline: {err}"

        target_rec = {
            "number": pnum,
            "kind": "pr",
            "state": pmeta["state"],
            "merged": pmeta["merged"],
            "head_sha": pmeta["head_sha"],
            "has_waiting_label": has_waiting,
            "had_waiting_label_history": had_waiting_label_history,
            "had_handoff_comment_history": had_handoff_comment_history,
            "assignees": pr_assignees,
            "has_temporary_assignee": has_temp_assignee,
            "relationship": relationship,
            "issue_comments": pr_comments,
            "error": pr_comment_err,
        }
        if is_open and relationship != "historical_timeline_connected":
            linked_open_prs_obs.append(dict(target_rec))
        if is_labeled_cleanup:
            labeled_cleanup_obs.append(dict(target_rec))

    out["originating_issue"] = originating_issue_obs
    out["linked_open_implementation_prs"] = linked_open_prs_obs
    out["labeled_cleanup_targets"] = labeled_cleanup_obs
    out["target_discovery_error"] = "; ".join(discovery_errors) if discovery_errors else None
    return out


def _fetch_paginated_list(api: worktree_cleanup.GitHub, endpoint: str) -> list[dict[str, Any]]:
    """Paginate a GitHub REST list endpoint whose items (such as timeline cross-reference events)
    may not always carry an integer 'id' field."""
    result: list[dict[str, Any]] = []
    for page in range(1, worktree_cleanup.MAX_RECORDS // worktree_cleanup.PAGE_SIZE + 2):
        sep = "&" if "?" in endpoint else "?"
        rows = api.get(f"{endpoint}{sep}per_page={worktree_cleanup.PAGE_SIZE}&page={page}")
        if not isinstance(rows, list) or len(rows) > worktree_cleanup.PAGE_SIZE:
            raise worktree_cleanup.Retain(f"malformed GitHub page for {endpoint}")
        result.extend(dict(r) for r in rows if isinstance(r, Mapping))
        if len(result) > worktree_cleanup.MAX_RECORDS:
            raise worktree_cleanup.Retain(f"GitHub pagination exceeded safety bound for {endpoint}")
        if len(rows) < worktree_cleanup.PAGE_SIZE:
            return result
    raise worktree_cleanup.Retain(f"GitHub pagination exceeded safety bound for {endpoint}")


def _extract_timeline_pr_ref(src_issue: Mapping[str, Any]) -> tuple[str | None, int | None]:
    pr_info = src_issue.get("pull_request")
    if isinstance(pr_info, Mapping):
        for key, pat in (("url", _PR_API_URL_RE), ("html_url", _PR_HTML_URL_RE)):
            val = pr_info.get(key)
            if isinstance(val, str) and (m := pat.fullmatch(val.strip())) is not None:
                return m.group(1), int(m.group(2))
    html_u = src_issue.get("html_url")
    if isinstance(html_u, str) and (m := _PR_HTML_URL_RE.fullmatch(html_u.strip())) is not None:
        return m.group(1), int(m.group(2))
    repo_u, num = src_issue.get("repository_url"), src_issue.get("number")
    if isinstance(repo_u, str) and repo_u.startswith(_API_REPO_PREFIX) and _is_strict_int(num) and num > 0:
        return repo_u.removeprefix(_API_REPO_PREFIX).strip("/"), num
    return None, None


def _strip_markdown_code_and_quotes(text: str) -> str:
    """Strip complete CommonMark blockquote paragraphs (both `>` lines and lazy continuations),
    fenced code blocks (3+ backtick or tilde fences with matching delimiter character & minimum
    closing length), HTML comments/code/raw-text blocks, ordinary HTML tags/attributes, link
    reference definitions, inline link destinations/titles, indented code blocks, and inline code
    spans of any backtick delimiter length so quoted/code/hidden examples cannot spoof GitHub
    closing keywords or owner closing comments."""
    events, _ = _scan_markdown_outside_quotes_and_fences(
        text, strip_indented_code=True, multiline_code_only=False
    )
    paragraphs: list[list[str]] = []
    cur_para: list[str] = []
    for ev_kind, raw_line in events:
        if ev_kind == "line":
            cur_para.append(raw_line)
        elif cur_para:
            paragraphs.append(list(cur_para))
            cur_para.clear()
    if cur_para:
        paragraphs.append(cur_para)
    return "\n\n".join("\n".join(p) for p in paragraphs)


_NEGATED_CLOSE_PREFIX_RE = re.compile(
    r"\b(?:not|never|no|without|don't|doesn't|didn't|won't|can't|cannot)\s+$", re.IGNORECASE
)


def _has_closing_keyword(text: str, close_pat: re.Pattern[str]) -> bool:
    for m in close_pat.finditer(text):
        line_start = text.rfind("\n", 0, m.start()) + 1
        if _NEGATED_CLOSE_PREFIX_RE.search(text[line_start : m.start()]) is None:
            return True
    return False


def _closing_keyword_pattern(issue_number: int, *, issue_repo: str, is_cross_repo: bool) -> re.Pattern[str]:
    """Build GitHub closing-keyword regex matching ONLY explicit closing syntax for this exact issue.
    Cross-repository PRs MUST qualify issue_repo (bare '#<N>' refers to the foreign repo)."""
    escaped_repo = re.escape(issue_repo)
    if is_cross_repo:
        target_pat = rf"(?:{escaped_repo}#|https://github\.com/{escaped_repo}/issues/){issue_number}(?![0-9])"
    else:
        target_pat = rf"(?:#|{escaped_repo}#|https://github\.com/{escaped_repo}/issues/){issue_number}(?![0-9])"
    return re.compile(rf"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)(?:\s*:)?\s+{target_pat}", re.IGNORECASE)


def _query_closed_by_prs_graphql(
    api: worktree_cleanup.GitHub,
    repo_name: str,
    issue_number: int,
    *,
    include_unmerged: bool = False,
    strict: bool = False,
) -> frozenset[tuple[str, int]]:
    """Query GitHub GraphQL closedByPullRequestsReferences for authoritative closing PRs.

    When `strict=True`, lookup unavailability, transport/CLI failures, GraphQL `errors`,
    and malformed responses fail closed by raising `worktree_cleanup.Retain` instead of
    silently returning an empty set.
    """
    if "/" not in repo_name:
        if strict:
            raise worktree_cleanup.Retain(
                f"invalid repository name {repo_name!r} for GraphQL closedByPullRequestsReferences lookup"
            )
        return frozenset()
    owner, name = repo_name.split("/", 1)
    resp: Any = None
    gql_fn = getattr(api, "graphql", None)
    try:
        if callable(gql_fn):
            resp = gql_fn(_GRAPHQL_CLOSED_BY_QUERY, {"owner": owner, "name": name, "number": issue_number})
        elif type(api) is worktree_cleanup.GitHub:
            raw = worktree_cleanup.execute(
                [
                    "gh", "api", "--hostname", "github.com", "graphql",
                    "-f", f"query={_GRAPHQL_CLOSED_BY_QUERY}",
                    "-f", f"owner={owner}", "-f", f"name={name}", "-F", f"number={issue_number}",
                ],
                api.root,
            )
            resp = json.loads(raw)
        elif strict:
            raise worktree_cleanup.Retain(
                "GraphQL closedByPullRequestsReferences lookup is unavailable on API client"
            )
    except (worktree_cleanup.Retain, OSError, ValueError, KeyError, TypeError) as err:
        if strict:
            raise worktree_cleanup.Retain(
                f"GraphQL closedByPullRequestsReferences lookup failed: {err}"
            ) from err
        return frozenset()
    if not isinstance(resp, Mapping):
        if strict:
            raise worktree_cleanup.Retain(
                "GraphQL closedByPullRequestsReferences response is malformed (expected mapping)"
            )
        return frozenset()
    if resp.get("errors"):
        if strict:
            raise worktree_cleanup.Retain(
                f"GraphQL closedByPullRequestsReferences returned errors: {resp['errors']!r}"
            )
        return frozenset()
    data_obj = resp.get("data")
    repo_node = data_obj.get("repository") if isinstance(data_obj, Mapping) else None
    issue_node = repo_node.get("issue") if isinstance(repo_node, Mapping) else None
    conn = issue_node.get("closedByPullRequestsReferences") if isinstance(issue_node, Mapping) else None
    nodes = conn.get("nodes") if isinstance(conn, Mapping) else None
    if not isinstance(nodes, list):
        if strict:
            raise worktree_cleanup.Retain(
                "GraphQL closedByPullRequestsReferences response missing data.repository.issue.closedByPullRequestsReferences.nodes"
            )
        return frozenset()
    out: set[tuple[str, int]] = set()
    for node in nodes:
        if not isinstance(node, Mapping):
            if strict:
                raise worktree_cleanup.Retain(
                    "GraphQL closedByPullRequestsReferences returned malformed node entry"
                )
            continue
        if not include_unmerged and node.get("merged") is not True:
            continue
        pnum = node.get("number")
        prepo = node.get("repository", {}).get("nameWithOwner") if isinstance(node.get("repository"), Mapping) else None
        if isinstance(prepo, str) and _is_strict_int(pnum) and pnum > 0:
            out.add((prepo, pnum))
        elif strict:
            raise worktree_cleanup.Retain(
                f"GraphQL closedByPullRequestsReferences returned incomplete node entry: {node!r}"
            )
    return frozenset(out)


def _is_negated_prefix(text: str, pos: int) -> bool:
    line_start = text.rfind("\n", 0, pos) + 1
    return _NEGATED_CLOSE_PREFIX_RE.search(text[line_start:pos]) is not None


def _extract_owner_design_closing_prs(cleaned_comment: str, *, expected_pr_repo: str) -> set[int]:
    """Extract Design-repository PR numbers explicitly declared completed and merged in an
    owner-authored closure comment (after stripping Markdown quotes, code fences, indented code,
    HTML comments/code blocks, and inline code spans).

    Recognizes all recorded owner closure styles on Design-delivered issues (#312, #317-#324, #369):
      1) 'Completed and merged in <PR_REF>' (#317-#324)
      2) 'Completed ... in <PR_REF>' paired with an unnegated 'merged' confirmation in the same
         paragraph (#312, issuecomment-6555090082)
      3) Paragraph/sentence-leading '<PR_REF> [was] merged ...' in a comment declaring completion
         in the same or immediately preceding paragraph (#369, issuecomment-6578139418)
    while rejecting WIP comments, unrelated cross-references, and negated statements."""
    if not cleaned_comment.strip():
        return set()
    esc = re.escape(expected_pr_repo)
    pr_ref_pat = (
        rf"(?:"
        rf"\[{esc}#(?P<p_md>[1-9][0-9]*)\]\(https://github\.com/{esc}/pull/(?P=p_md)(?![0-9/#])\)"
        rf"|{esc}#(?P<p_sh>[1-9][0-9]*)(?![0-9])"
        rf"|https://github\.com/{esc}/pull/(?P<p_url>[1-9][0-9]*)(?![0-9/#])"
        rf")"
    )

    def _pr_num(m: re.Match[str]) -> int:
        return int(m.group("p_md") or m.group("p_sh") or m.group("p_url"))

    def _has_unnegated_merged(text: str) -> bool:
        for mm in re.finditer(r"\bmerged\b", text, re.IGNORECASE):
            if not _is_negated_prefix(text, mm.start()):
                sent_start = max(
                    text.rfind("\n", 0, mm.start()),
                    text.rfind(".", 0, mm.start()),
                    text.rfind(";", 0, mm.start()),
                ) + 1
                if (
                    re.search(
                        r"\b(?:not|never|unmerged|before|without)\b[^.!?\n]{0,24}$",
                        text[sent_start : mm.start()],
                        re.IGNORECASE,
                    )
                    is None
                ):
                    return True
        return False

    found: set[int] = set()

    # Pattern 1 (#317-#324): "Completed and merged in <PR_REF>"
    pat_direct = re.compile(rf"\bcompleted\s+and\s+merged\s+in\s+{pr_ref_pat}", re.IGNORECASE)
    for m in pat_direct.finditer(cleaned_comment):
        if not _is_negated_prefix(cleaned_comment, m.start()):
            found.add(_pr_num(m))

    paragraphs = [p.strip() for p in re.split(r"\n[ \t]*\n+", cleaned_comment) if p.strip()]

    # Pattern 2 (#312 / issuecomment-6555090082): "Completed ... in <PR_REF>" + unnegated "merged" in same paragraph
    pat_completed_in = re.compile(
        rf"\bcompleted\b[^.!?\n]*(?:\n[^.!?\n]*){{0,2}}\bin\s+{pr_ref_pat}",
        re.IGNORECASE,
    )
    for para in paragraphs:
        if _has_unnegated_merged(para):
            for m in pat_completed_in.finditer(para):
                if not _is_negated_prefix(para, m.start()):
                    found.add(_pr_num(m))

    # Pattern 3 (#369 / issuecomment-6578139418): leading completion declaration + sentence/line-leading "<PR_REF> [was] merged"
    pat_completed_decl = re.compile(r"(?:^|[.!?]\s+|\n[ \t]*)(?:[-*+]\s+)?completed\b", re.IGNORECASE)
    pat_pr_merged = re.compile(
        rf"(?:^|[.!?]\s+|\n[ \t]*)(?:[-*+]\s+)?{pr_ref_pat}\s+(?:was\s+)?merged\b",
        re.IGNORECASE,
    )
    for idx, para in enumerate(paragraphs):
        has_completion_context = False
        for check_para in (paragraphs[idx - 1 : idx + 1] if idx > 0 else [para]):
            for cm in pat_completed_decl.finditer(check_para):
                if not _is_negated_prefix(check_para, cm.start()):
                    has_completion_context = True
                    break
            if has_completion_context:
                break
        if not has_completion_context:
            continue
        for m in pat_pr_merged.finditer(para):
            if re.search(r"\b(?:not|never)\b", m.group(0), re.IGNORECASE) is None:
                found.add(_pr_num(m))

    return found


def _select_dependent_issue_pr(
    timeline_events: Sequence[Mapping[str, Any]],
    *,
    issue_number: int,
    issue_repo: str = "laqieer/fireemblem8-expansion",
    expected_pr_repo: str,
    hint_pr_number: int | None,
    owner_login: str | None = None,
    closed_by_prs: frozenset[tuple[str, int]] = frozenset(),
) -> tuple[int | None, str | None, str | None]:
    """Select the issue's authoritative merged delivery PR requiring a verified issue-specific
    closing/delivery relationship (NEVER accepting mere 'Depends on #N' / 'Part of #N' / generic
    cross-references) and strictly restricting caller hints to verified candidates."""
    is_cross_repo = expected_pr_repo != issue_repo
    close_pat = _closing_keyword_pattern(issue_number, issue_repo=issue_repo, is_cross_repo=is_cross_repo)
    min_dt = datetime.min.replace(tzinfo=timezone.utc)
    owner_low = owner_login.strip().lower() if isinstance(owner_login, str) and owner_login.strip() else None

    graphql_prs = {pnum for prepo, pnum in closed_by_prs if prepo == expected_pr_repo}
    connected_prs: set[int] = set()
    owner_design_closed_prs: set[int] = set()
    allow_owner_design_comment = is_cross_repo and expected_pr_repo == DESIGN_REPO_NAME

    for ev in timeline_events:
        ev_type = ev.get("event")
        if ev_type in ("connected", "disconnected"):
            source = ev.get("source")
            src_obj = source.get("issue") if isinstance(source, Mapping) and isinstance(source.get("issue"), Mapping) else (ev.get("subject") if isinstance(ev.get("subject"), Mapping) else None)
            if isinstance(src_obj, Mapping):
                src_repo, pr_num = _extract_timeline_pr_ref(src_obj)
                if src_repo == expected_pr_repo and pr_num is not None:
                    if ev_type == "connected":
                        connected_prs.add(pr_num)
                    else:
                        connected_prs.discard(pr_num)
        elif ev_type == "commented" and allow_owner_design_comment and owner_low is not None:
            user_obj = ev.get("user") if isinstance(ev.get("user"), Mapping) else (ev.get("actor") if isinstance(ev.get("actor"), Mapping) else None)
            author = user_obj.get("login") if isinstance(user_obj, Mapping) else None
            if isinstance(author, str) and author.strip().lower() == owner_low:
                cleaned_comment = _strip_markdown_code_and_quotes(str(ev.get("body") or ""))
                owner_design_closed_prs.update(
                    _extract_owner_design_closing_prs(cleaned_comment, expected_pr_repo=expected_pr_repo)
                )

    candidates: dict[int, tuple[int, datetime, int, str]] = {}
    for ev in timeline_events:
        if ev.get("event") != "cross-referenced":
            continue
        source = ev.get("source")
        src_issue = source.get("issue") if isinstance(source, Mapping) else None
        if not isinstance(src_issue, Mapping) or not isinstance(src_issue.get("pull_request"), Mapping):
            continue
        merged_at_raw = src_issue["pull_request"].get("merged_at")
        if not isinstance(merged_at_raw, str) or not merged_at_raw.strip():
            continue
        src_repo, pr_num = _extract_timeline_pr_ref(src_issue)
        if src_repo != expected_pr_repo or pr_num is None:
            continue
        title = _strip_markdown_code_and_quotes(str(src_issue.get("title") or ""))
        body = _strip_markdown_code_and_quotes(str(src_issue.get("body") or ""))
        if pr_num in graphql_prs:
            tier, basis = 4, "graphql_closed_by"
        elif pr_num in connected_prs:
            tier, basis = 3, "timeline_connected"
        elif _has_closing_keyword(body, close_pat) or _has_closing_keyword(title, close_pat):
            tier, basis = 3, "pr_closing_keyword"
        elif is_cross_repo and pr_num in owner_design_closed_prs:
            tier, basis = 3, "owner_closing_comment"
        else:
            continue
        merged_dt = _parse_iso_timestamp(merged_at_raw) or min_dt
        rank = (tier, merged_dt, pr_num, basis)
        if pr_num not in candidates or rank[:3] > candidates[pr_num][:3]:
            candidates[pr_num] = rank

    for pnum in sorted(graphql_prs):
        candidates.setdefault(pnum, (4, min_dt, pnum, "graphql_closed_by"))
    for pnum in sorted(connected_prs):
        candidates.setdefault(pnum, (3, min_dt, pnum, "timeline_connected"))
    if is_cross_repo:
        for pnum in sorted(owner_design_closed_prs):
            candidates.setdefault(pnum, (3, min_dt, pnum, "owner_closing_comment"))

    if not candidates:
        return None, None, f"no merged delivery PR in {expected_pr_repo} with verified closing/delivery relationship to issue #{issue_number}"
    if hint_pr_number is not None:
        if hint_pr_number not in candidates:
            return (
                None, None,
                f"submitted delivery PR hint {expected_pr_repo}#{hint_pr_number} lacks a verified closing/delivery relationship to issue #{issue_number}",
            )
        return hint_pr_number, candidates[hint_pr_number][3], None
    best_pr = max(candidates.items(), key=lambda item: item[1][:3])[0]
    return best_pr, candidates[best_pr][3], None


def _observe_dependent_issues(
    repo: worktree_cleanup.Repository,
    api: worktree_cleanup.GitHub,
    expected_master_commit: str,
    *,
    dependent_issues_payload: Mapping[str, Any] | None = None,
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Observe all 32 dependent issues including verified issue-specific merged delivery PRs, Git
    master ancestry (`git merge-base --is-ancestor`), and exact-master automatic push Build CI runs."""
    prefix = f"repos/{repo.name}"
    owner_login = repo.name.split("/", 1)[0] if "/" in repo.name else None
    observed: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    runs_by_sha: dict[str, tuple[dict[str, Any] | None, str | None]] = {}

    def _latest_master_build_for_sha(sha: str) -> tuple[dict[str, Any] | None, str | None]:
        if sha not in runs_by_sha:
            try:
                raw_runs = api.pages(f"{prefix}/actions/runs?head_sha={sha}", "workflow_runs")
                auto_runs = [
                    r for r in raw_runs
                    if isinstance(r, Mapping)
                    and r.get("path") == worktree_cleanup.BUILD_PATH
                    and r.get("event") == "push"
                    and r.get("head_branch") == "master"
                    and r.get("head_sha") == sha
                    and (not isinstance(r.get("repository"), Mapping) or r["repository"].get("full_name") in (None, repo.name))
                ]
                min_dt = datetime.min.replace(tzinfo=timezone.utc)
                latest = max(
                    auto_runs,
                    key=lambda r: (
                        _parse_iso_timestamp(r.get("updated_at")) or _parse_iso_timestamp(r.get("created_at")) or min_dt,
                        r["run_number"] if _is_strict_int(r.get("run_number")) else 0,
                        r["run_attempt"] if _is_strict_int(r.get("run_attempt")) else 0,
                        r["id"] if _is_strict_int(r.get("id")) else 0,
                    ),
                    default=None,
                )
                if latest is None:
                    runs_by_sha[sha] = (None, None)
                else:
                    runs_by_sha[sha] = (
                        {
                            "id": latest.get("id"), "workflow_path": latest.get("path"), "event": latest.get("event"),
                            "head_branch": latest.get("head_branch"), "head_sha": latest.get("head_sha"),
                            "status": latest.get("status"), "conclusion": latest.get("conclusion"),
                            "created_at": latest.get("created_at"), "updated_at": latest.get("updated_at"),
                        },
                        None,
                    )
            except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as ci_err:
                runs_by_sha[sha] = (None, f"failed to query automatic master Build CI runs for {sha}: {ci_err}")
        return runs_by_sha[sha]

    for issue_label in REQUIRED_DEPENDENT_ISSUES:
        inum = int(issue_label.lstrip("#"))
        is_design = issue_label in DESIGN_REPO_DEPENDENT_ISSUES
        expected_pr_repo = DESIGN_REPO_NAME if is_design else repo.name

        iobj = api.get(f"{prefix}/issues/{inum}")
        if not isinstance(iobj, Mapping) or "pull_request" in iobj or iobj.get("number") != inum:
            errors.append(f"GitHub dependent issue {issue_label} response malformed")
            continue

        state = str(iobj.get("state") or "").strip().lower()
        state_reason = iobj.get("state_reason")
        rec: dict[str, Any] = {
            "number": inum,
            "dependency_class": "design_repo" if is_design else "implementation_repo",
            "state": state,
            "state_reason": state_reason,
            "delivery_pr": None,
            "delivery_error": None,
        }
        if state != "closed" or state_reason != "completed":
            observed[issue_label] = rec
            continue

        hint_entry = dependent_issues_payload.get(issue_label) if isinstance(dependent_issues_payload, Mapping) else None
        hint_pr_num: int | None = None
        hint_proof_sha: str | None = None
        hint_error: str | None = None
        if isinstance(hint_entry, Mapping):
            raw_pr_num = hint_entry.get("pr_number")
            raw_pr_repo = hint_entry.get("pr_repo")
            if raw_pr_repo is not None and raw_pr_repo != expected_pr_repo:
                hint_error = f"submitted delivery PR hint repo {raw_pr_repo!r} != expected {expected_pr_repo!r}"
            elif raw_pr_num is not None:
                if _is_strict_int(raw_pr_num) and raw_pr_num > 0:
                    hint_pr_num = raw_pr_num
                else:
                    hint_error = f"submitted delivery PR hint pr_number invalid: {raw_pr_num!r}"
            raw_proof = hint_entry.get("proof_commit_sha") or hint_entry.get("proof_sha")
            if _is_valid_commit_str(raw_proof):
                hint_proof_sha = raw_proof

        if hint_error is not None:
            rec["delivery_error"] = hint_error
            observed[issue_label] = rec
            continue

        try:
            timeline_events = _fetch_paginated_list(api, f"{prefix}/issues/{inum}/timeline")
            closed_by_prs = _query_closed_by_prs_graphql(api, repo.name, inum)
            pr_num, relationship, sel_err = _select_dependent_issue_pr(
                timeline_events,
                issue_number=inum,
                issue_repo=repo.name,
                expected_pr_repo=expected_pr_repo,
                hint_pr_number=hint_pr_num,
                owner_login=owner_login,
                closed_by_prs=closed_by_prs,
            )
            if pr_num is None or relationship is None:
                rec["delivery_error"] = sel_err or f"no merged delivery PR in {expected_pr_repo} with verified closing/delivery relationship to issue {issue_label}"
                observed[issue_label] = rec
                continue

            pr_obj = api.get(f"repos/{expected_pr_repo}/pulls/{pr_num}")
            if not isinstance(pr_obj, Mapping) or pr_obj.get("number") != pr_num:
                rec["delivery_error"] = f"delivery PR {expected_pr_repo}#{pr_num} response malformed"
                observed[issue_label] = rec
                continue

            if relationship == "pr_closing_keyword" and ("body" in pr_obj or "title" in pr_obj):
                close_pat = _closing_keyword_pattern(inum, issue_repo=repo.name, is_cross_repo=is_design)
                live_body = _strip_markdown_code_and_quotes(str(pr_obj.get("body") or ""))
                live_title = _strip_markdown_code_and_quotes(str(pr_obj.get("title") or ""))
                if not (_has_closing_keyword(live_body, close_pat) or _has_closing_keyword(live_title, close_pat)):
                    rec["delivery_error"] = (
                        f"delivery PR {expected_pr_repo}#{pr_num} live body/title lacks verified closing keyword for {issue_label}"
                    )
                    observed[issue_label] = rec
                    continue

            base_obj = pr_obj.get("base")
            base_ref = base_obj.get("ref") if isinstance(base_obj, Mapping) else None
            merge_sha = pr_obj.get("merge_commit_sha")
            rec["delivery_pr"] = {
                "repo": expected_pr_repo, "number": pr_num,
                "relationship": relationship,
                "state": str(pr_obj.get("state") or "").strip().lower(),
                "merged": pr_obj.get("merged") is True,
                "merge_commit_sha": merge_sha, "base_ref": base_ref, "merged_at": pr_obj.get("merged_at"),
            }

            if not is_design:
                merge_is_anc = False
                if _is_valid_commit_str(merge_sha) and _is_valid_commit_str(expected_master_commit):
                    try:
                        repo.ancestor(merge_sha, expected_master_commit)
                        merge_is_anc = True
                    except worktree_cleanup.Retain as anc_err:
                        rec["delivery_error"] = f"PR #{pr_num} merge_commit_sha {merge_sha} is not an ancestor of master_commit {expected_master_commit}: {anc_err}"
                rec["merge_commit_is_master_ancestor"] = merge_is_anc

                proof_sha = hint_proof_sha if hint_proof_sha is not None else merge_sha
                proof_contains_merge = False
                proof_is_master_anc = False
                if _is_valid_commit_str(proof_sha) and _is_valid_commit_str(merge_sha) and _is_valid_commit_str(expected_master_commit):
                    if proof_sha == merge_sha:
                        proof_contains_merge = merge_is_anc
                        proof_is_master_anc = merge_is_anc
                    else:
                        try:
                            repo.ancestor(merge_sha, proof_sha)
                            proof_contains_merge = True
                            repo.ancestor(proof_sha, expected_master_commit)
                            proof_is_master_anc = True
                        except worktree_cleanup.Retain as proof_err:
                            rec["delivery_error"] = f"proof_commit_sha {proof_sha} failed ancestry invariant for merge {merge_sha} -> master {expected_master_commit}: {proof_err}"
                rec["proof_commit_sha"] = proof_sha
                rec["proof_commit_contains_merge"] = proof_contains_merge
                rec["proof_commit_is_master_ancestor"] = proof_is_master_anc

                if _is_valid_commit_str(proof_sha):
                    dep_run, ci_err = _latest_master_build_for_sha(proof_sha)
                    rec["master_build_run"] = dep_run
                    if ci_err and not rec["delivery_error"]:
                        rec["delivery_error"] = ci_err
                else:
                    rec["master_build_run"] = None
        except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as dep_err:
            rec["delivery_error"] = f"failed to observe delivery evidence for {issue_label}: {dep_err}"
        observed[issue_label] = rec

    return observed, errors


def _validate_coordinator_completion_gates(
    *,
    origin_master_sha: Any,
    github_master_sha: Any,
    has_github_master_sha: bool,
    master_build_run: Any,
    rcc: Any,
    master_commit: str,
    master_build_run_id: int,
    prior_errors: Sequence[str] = (),
) -> tuple[list[str], bool]:
    """Validate coordinator completion gates (exact origin/master + GitHub refs/heads/master,
    green automatic exact-master Build CI run, and passing commit-bound make remote-completion-check)."""
    blockers = [e.strip() for e in prior_errors if isinstance(e, str) and e.strip()]
    if not _is_valid_commit_str(master_commit):
        blockers.append(f"invalid expected master_commit SHA: {master_commit!r}")
    if origin_master_sha != master_commit:
        blockers.append(f"authoritative origin/master SHA ({origin_master_sha!r}) != master_commit ({master_commit})")
    if has_github_master_sha and github_master_sha != master_commit:
        blockers.append(f"authoritative GitHub refs/heads/master SHA ({github_master_sha!r}) != master_commit ({master_commit})")

    if not isinstance(master_build_run, Mapping):
        blockers.append(f"authoritative Build CI run {master_build_run_id} observation missing")
    else:
        checks = (("id", master_build_run_id), ("workflow_path", worktree_cleanup.BUILD_PATH), ("event", "push"),
                  ("head_branch", "master"), ("head_sha", master_commit), ("status", "completed"), ("conclusion", "success"))
        if probs := [f"{f}={master_build_run.get(f)!r} != {exp!r}" for f, exp in checks if master_build_run.get(f) != exp]:
            blockers.append(f"authoritative Build CI run {master_build_run_id} not green on master: " + ", ".join(probs))

    rcc_passed_observed = False
    if not isinstance(rcc, Mapping) or rcc.get("passed") is not True or rcc.get("exit_code") != 0:
        blockers.append(f"authoritative remote-completion-check failed (exit_code={rcc.get('exit_code') if isinstance(rcc, Mapping) else None!r}): {rcc.get('detail') if isinstance(rcc, Mapping) else 'missing'}")
    elif rcc.get("checked_commit") != master_commit:
        blockers.append(f"authoritative remote-completion-check commit {rcc.get('checked_commit')!r} != master_commit {master_commit!r}")
    else:
        rcc_passed_observed = True
    return blockers, rcc_passed_observed


_SCRUBBED_MAKE_ENV_VARS: tuple[str, ...] = (
    "MAKEFLAGS",
    "MFLAGS",
    "GNUMAKEFLAGS",
    "MAKEOVERRIDES",
    "MAKELEVEL",
    "MAKEFILES",
)
_REMOTE_COMPLETION_PASS_RE = re.compile(
    r"^Remote completion gate passed:\s*([0-9a-f]{40})(?:\s+\([^\s()]+\))?\s*$",
    re.MULTILINE,
)


def observe_m13_authoritative_delivery(
    repo_root: Path,
    expected_master_commit: str,
    expected_build_run_id: int,
    *,
    manual_testing_boundary: Mapping[str, Any] | None = None,
    dependent_issues_payload: Mapping[str, Any] | None = None,
    preserve_worktree_paths: Sequence[str | Path] = (),
    apply_worktree_cleanup_targets: Sequence[str | Path] = (),
    worktree_apply_runner: Callable[..., Mapping[str, Any]] | None = None,
    observed_worktree_apply_report: Mapping[str, Any] | None = None,
    github_adapter: worktree_cleanup.GitHub | None = None,
    linked_open_pr_discoverer: Callable[..., Sequence[int]] | None = None,
    labeled_cleanup_target_discoverer: Callable[..., Sequence[int]] | None = None,
) -> dict[str, Any]:
    """Observe live local Git, GitHub master ref/Build CI/32 dependent issues + issue-specific
    delivery & exact-master CI/manual timelines & open-PR heads/releases, `make remote-completion-check`,
    and all-registered worktree cleanup state (read-only by default; opt-in
    --apply-worktree-cleanup-target runs the real worktree_cleanup.py --apply helper ONLY AFTER
    exact master ref, green exact-master Build CI, and `make remote-completion-check` all pass)."""
    repo_root = repo_root.resolve()
    clean_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    errors: list[str] = []

    cp_origin = subprocess.run(
        ["git", "rev-parse", "--verify", "refs/remotes/origin/master"],
        cwd=repo_root, env=clean_env, capture_output=True, text=True, check=False,
    )
    origin_master_sha = cp_origin.stdout.strip() if cp_origin.returncode == 0 else None
    if origin_master_sha is None:
        errors.append(f"git rev-parse refs/remotes/origin/master failed: {cp_origin.stderr.strip() or cp_origin.returncode}")

    make_env = dict(clean_env)
    for var in _SCRUBBED_MAKE_ENV_VARS:
        make_env.pop(var, None)
    try:
        cp_rcc = subprocess.run(
            ["make", "--no-print-directory", "remote-completion-check"],
            cwd=repo_root, env=make_env, capture_output=True, text=True, timeout=120, check=False,
        )
        matched_shas = _REMOTE_COMPLETION_PASS_RE.findall(cp_rcc.stdout) if cp_rcc.returncode == 0 else []
        checked_commit = matched_shas[0] if len(matched_shas) == 1 else None
        rcc_passed = cp_rcc.returncode == 0 and checked_commit is not None
        raw_detail = cp_rcc.stdout.strip() or cp_rcc.stderr.strip()
        if cp_rcc.returncode == 0 and checked_commit is None:
            missing_msg = "missing required 'Remote completion gate passed: <40-hex-sha>' pass line in stdout"
            detail = (f"{missing_msg}: {raw_detail}" if raw_detail else missing_msg)[:300]
        else:
            detail = raw_detail[:300]
        rcc = {
            "command": "make --no-print-directory remote-completion-check",
            "passed": rcc_passed, "exit_code": cp_rcc.returncode,
            "checked_commit": checked_commit, "detail": detail,
        }
    except (OSError, subprocess.TimeoutExpired, M13VerificationError) as err:
        rcc = {
            "command": "make --no-print-directory remote-completion-check",
            "passed": False, "exit_code": -1, "checked_commit": None, "detail": str(err)[:300],
        }

    repo_name_obs: str | None = None
    github_master_sha: str | None = None
    master_build_run: dict[str, Any] | None = None
    observed_issues: dict[str, dict[str, Any]] = {}
    manual_obs: dict[str, dict[str, Any]] = {}
    apply_copy = dict(observed_worktree_apply_report) if isinstance(observed_worktree_apply_report, Mapping) else None
    preserve_list = list(dict.fromkeys([repo_root, *(Path(p).resolve() for p in preserve_worktree_paths)]))
    apply_targets = [str(Path(t).resolve()) for t in apply_worktree_cleanup_targets]
    wt_obs: dict[str, Any] = {
        "registered_worktrees": [], "coordinator_path": str(repo_root), "preserved_paths": [],
        "applied_targets": [], "requested_apply_targets": apply_targets,
        "apply_skipped_due_to_completion_gate_failure": False, "apply_skip_reasons": [],
        "live_plan": None, "observed_apply_report": apply_copy, "error": "not observed",
    }
    rel_obs: dict[str, Any] = {"releases": None, "framework_ci_publisher_scope": FRAMEWORK_CI_PUBLISHER_NOTE, "error": "not observed"}

    try:
        repo = worktree_cleanup.Repository(repo_root, preserve_list)
        repo_name_obs = repo.name
        api = github_adapter if github_adapter is not None else worktree_cleanup.GitHub(repo.root)
        prefix = f"repos/{repo.name}"

        mref = api.get(f"{prefix}/git/ref/heads/master")
        if isinstance(mref, Mapping) and mref.get("ref") == "refs/heads/master" and isinstance(mref.get("object"), Mapping) and mref["object"].get("type") == "commit":
            github_master_sha = mref["object"].get("sha")
        else:
            errors.append("GitHub refs/heads/master response malformed")

        run_obj = api.get(f"{prefix}/actions/runs/{expected_build_run_id}")
        if isinstance(run_obj, Mapping):
            if isinstance(rr := run_obj.get("repository"), Mapping) and rr.get("full_name") not in (None, repo.name):
                errors.append(f"GitHub Build CI run {expected_build_run_id} belongs to foreign repo {rr.get('full_name')!r}")
            master_build_run = {
                "id": run_obj.get("id"), "workflow_path": run_obj.get("path"), "event": run_obj.get("event"),
                "head_branch": run_obj.get("head_branch"), "head_sha": run_obj.get("head_sha"),
                "status": run_obj.get("status"), "conclusion": run_obj.get("conclusion"),
            }
        else:
            errors.append(f"GitHub Build CI run {expected_build_run_id} response malformed")

        core_fetch_errors = list(errors)
        observed_issues, dep_errors = _observe_dependent_issues(
            repo, api, expected_master_commit, dependent_issues_payload=dependent_issues_payload
        )
        errors.extend(dep_errors)

        contract_root = repo_root if (repo_root / MANUAL_HANDOFF_CONTRACT_REL).is_file() else REPO_ROOT
        registry_root = repo_root if (repo_root / REGISTRY_REL).is_file() else REPO_ROOT
        handoff_contract = _load_manual_handoff_contract(contract_root)
        manual_obs = _observe_manual_criteria(
            api,
            repo.name,
            manual_testing_boundary,
            waiting_label=handoff_contract["waiting_label"],
            temporary_assignee=handoff_contract["remove_temporary_assignee"],
            originating_issue_number=M13_ISSUE_NUMBER,
            linked_open_pr_discoverer=linked_open_pr_discoverer,
            labeled_cleanup_target_discoverer=labeled_cleanup_target_discoverer,
            contract=handoff_contract,
            expected_case_id=_resolve_registered_m13_case_id(registry_root),
        )

        try:
            raw_releases = api.pages(f"{prefix}/releases")
            tag_cache: dict[str, tuple[str | None, str | None]] = {}
            observed_releases: list[dict[str, Any]] = []
            for raw_rel in raw_releases:
                if not isinstance(raw_rel, Mapping):
                    continue
                rec = _normalize_release_record(raw_rel)
                if rec.get("draft") is False and rec.get("prerelease") is False:
                    tname = rec.get("tag_name")
                    if isinstance(tname, str) and tname in tag_cache:
                        resolved_sha, tag_err = tag_cache[tname]
                    else:
                        resolved_sha, tag_err = _resolve_release_tag_commit(api, prefix, tname)
                        if isinstance(tname, str):
                            tag_cache[tname] = (resolved_sha, tag_err)
                    rec["resolved_tag_commit"] = resolved_sha
                    rec["tag_resolution_error"] = tag_err
                observed_releases.append(rec)
            rel_obs = {"releases": observed_releases, "framework_ci_publisher_scope": FRAMEWORK_CI_PUBLISHER_NOTE, "error": None}
        except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
            rel_obs["error"] = str(err)

        apply_skipped = False
        apply_skip_reasons: list[str] = []
        try:
            if apply_targets and apply_copy is None:
                if not preserve_worktree_paths:
                    raise M13VerificationError("apply_worktree_cleanup_targets requires explicit preserve_worktree_paths")
                gate_failures, _ = _validate_coordinator_completion_gates(
                    origin_master_sha=origin_master_sha,
                    github_master_sha=github_master_sha,
                    has_github_master_sha=True,
                    master_build_run=master_build_run,
                    rcc=rcc,
                    master_commit=expected_master_commit,
                    master_build_run_id=expected_build_run_id,
                    prior_errors=core_fetch_errors,
                )
                if gate_failures:
                    apply_skipped = True
                    apply_skip_reasons = gate_failures
                elif worktree_apply_runner is not None:
                    apply_copy = dict(worktree_apply_runner(repo, apply_targets, preserve_list, api))
                elif github_adapter is not None:
                    apply_copy = dict(worktree_cleanup.cleanup(repo, api, targets=apply_targets, apply=True))
                else:
                    apply_copy = _execute_worktree_cleanup_apply_cli(repo.root, apply_targets, preserve_list)

            all_inv = worktree_cleanup.inventory(repo.root)
            live_plan = check_m13_worktree_cleanup_plan(repo.root, preserve=preserve_list, github_adapter=api, all_registered=True)
            wt_obs = {
                "registered_worktrees": sorted(all_inv.keys()), "coordinator_path": str(repo.root),
                "preserved_paths": sorted(str(p) for p in preserve_list),
                "applied_targets": [] if apply_skipped else apply_targets,
                "requested_apply_targets": apply_targets,
                "apply_skipped_due_to_completion_gate_failure": apply_skipped,
                "apply_skip_reasons": apply_skip_reasons,
                "live_plan": live_plan, "observed_apply_report": apply_copy, "error": None,
            }
        except (worktree_cleanup.Retain, M13VerificationError, OSError) as err:
            wt_obs["apply_skipped_due_to_completion_gate_failure"] = apply_skipped
            wt_obs["apply_skip_reasons"] = apply_skip_reasons
            wt_obs["error"] = str(err)
    except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
        errors.append(f"GitHub authoritative observation failed: {err}")
        if apply_targets:
            wt_obs["apply_skipped_due_to_completion_gate_failure"] = True
            wt_obs["apply_skip_reasons"] = [f"GitHub authoritative observation failed: {err}"]
        wt_obs["error"] = rel_obs["error"] = str(err)

    return {
        "repository": repo_name_obs,
        "origin_master_sha": origin_master_sha, "github_master_sha": github_master_sha,
        "master_build_run": master_build_run, "remote_completion_check": rcc,
        "dependent_issues": observed_issues, "manual_handoff_observations": manual_obs,
        "worktree_cleanup_observation": wt_obs, "published_release_observation": rel_obs, "errors": errors,
    }


def _evaluate_authoritative_observation(observation: Any, *, master_commit: str, master_build_run_id: int) -> dict[str, Any]:
    if not isinstance(observation, Mapping):
        raise M13VerificationError("authoritative delivery observer must return a mapping")
    dep_delivery_blockers: list[str] = []
    expected_impl_repo = observation.get("repository") if isinstance(observation.get("repository"), str) and observation["repository"].strip() else "laqieer/fireemblem8-expansion"

    origin_sha, github_sha = observation.get("origin_master_sha"), observation.get("github_master_sha")
    run = observation.get("master_build_run")
    rcc = observation.get("remote_completion_check")
    core_blockers, rcc_passed_observed = _validate_coordinator_completion_gates(
        origin_master_sha=origin_sha,
        github_master_sha=github_sha,
        has_github_master_sha=("github_master_sha" in observation),
        master_build_run=run,
        rcc=rcc,
        master_commit=master_commit,
        master_build_run_id=master_build_run_id,
        prior_errors=observation.get("errors") or (),
    )

    dep_obs, closed_count, delivery_verified_count = observation.get("dependent_issues"), 0, 0
    if not isinstance(dep_obs, Mapping):
        core_blockers.append("authoritative dependent_issues observation missing")
    else:
        for issue in REQUIRED_DEPENDENT_ISSUES:
            raw = dep_obs.get(issue)
            st = raw.strip().lower() if isinstance(raw, str) else (str(raw.get("state") or raw.get("status") or "").strip().lower() if isinstance(raw, Mapping) else "")
            reason = raw.get("state_reason") if isinstance(raw, Mapping) else None
            if st != "closed" or reason != "completed":
                core_blockers.append(f"authoritative dependent issue {issue} is not closed/completed (state={st!r}, state_reason={reason!r})")
                continue
            closed_count += 1

            issue_probs: list[str] = []
            if not isinstance(raw, Mapping):
                issue_probs.append("missing delivery evidence record")
            else:
                if isinstance(raw.get("delivery_error"), str) and raw["delivery_error"].strip():
                    issue_probs.append(raw["delivery_error"].strip())
                pr = raw.get("delivery_pr")
                if issue in DESIGN_REPO_DEPENDENT_ISSUES:
                    if not isinstance(pr, Mapping):
                        issue_probs.append(f"missing observed merged PR in {DESIGN_REPO_NAME}")
                    else:
                        if pr.get("repo") != DESIGN_REPO_NAME:
                            issue_probs.append(f"delivery PR repo={pr.get('repo')!r} != {DESIGN_REPO_NAME!r}")
                        if not _is_strict_int(pr.get("number")) or pr["number"] <= 0:
                            issue_probs.append(f"delivery PR missing valid number: {pr.get('number')!r}")
                        if pr.get("relationship") not in VERIFIED_DESIGN_DELIVERY_RELATIONSHIPS:
                            issue_probs.append(
                                f"delivery PR #{pr.get('number')!r} lacks verified delivery relationship (got {pr.get('relationship')!r})"
                            )
                        if pr.get("merged") is not True or str(pr.get("state") or "closed").strip().lower() != "closed":
                            issue_probs.append(f"delivery PR #{pr.get('number')!r} is not merged (state={pr.get('state')!r}, merged={pr.get('merged')!r})")
                        if not _is_valid_commit_str(pr.get("merge_commit_sha")):
                            issue_probs.append(f"delivery PR #{pr.get('number')!r} missing valid 40-hex merge_commit_sha")
                else:
                    merge_sha: str | None = None
                    if not isinstance(pr, Mapping):
                        issue_probs.append(f"missing observed merged PR in {expected_impl_repo}")
                    else:
                        if pr.get("repo") != expected_impl_repo:
                            issue_probs.append(f"delivery PR repo={pr.get('repo')!r} != {expected_impl_repo!r}")
                        if not _is_strict_int(pr.get("number")) or pr["number"] <= 0:
                            issue_probs.append(f"delivery PR missing valid number: {pr.get('number')!r}")
                        if pr.get("relationship") not in VERIFIED_IMPL_DELIVERY_RELATIONSHIPS:
                            issue_probs.append(
                                f"delivery PR #{pr.get('number')!r} lacks verified closing relationship (got {pr.get('relationship')!r})"
                            )
                        if pr.get("merged") is not True or str(pr.get("state") or "closed").strip().lower() != "closed":
                            issue_probs.append(f"delivery PR #{pr.get('number')!r} is not merged (state={pr.get('state')!r}, merged={pr.get('merged')!r})")
                        if pr.get("base_ref") != "master":
                            issue_probs.append(f"delivery PR #{pr.get('number')!r} base_ref={pr.get('base_ref')!r} != 'master'")
                        if not _is_valid_commit_str(pr.get("merge_commit_sha")):
                            issue_probs.append(f"delivery PR #{pr.get('number')!r} missing valid 40-hex merge_commit_sha")
                        else:
                            merge_sha = pr["merge_commit_sha"]

                    if raw.get("merge_commit_is_master_ancestor") is not True:
                        issue_probs.append("merge_commit_sha not verified as ancestor of master_commit via git merge-base --is-ancestor")

                    proof_sha = raw.get("proof_commit_sha")
                    if not _is_valid_commit_str(proof_sha):
                        issue_probs.append(f"missing valid exact-master proof_commit_sha (got {proof_sha!r})")
                    elif merge_sha is not None and proof_sha != merge_sha:
                        if raw.get("proof_commit_contains_merge") is not True or raw.get("proof_commit_is_master_ancestor") is not True:
                            issue_probs.append(f"proof_commit_sha {proof_sha} not verified to contain merge {merge_sha} on master {master_commit}")

                    dep_run = raw.get("master_build_run")
                    if not isinstance(dep_run, Mapping):
                        issue_probs.append(f"missing automatic push Build CI run on exact-master commit {proof_sha!r}")
                    else:
                        if not _is_strict_int(dep_run.get("id")) or dep_run["id"] <= 0:
                            issue_probs.append(f"issue Build CI run missing valid id: {dep_run.get('id')!r}")
                        dep_checks = (
                            ("workflow_path", worktree_cleanup.BUILD_PATH), ("event", "push"),
                            ("head_branch", "master"), ("head_sha", proof_sha),
                            ("status", "completed"), ("conclusion", "success"),
                        )
                        if dprobs := [f"{f}={dep_run.get(f)!r} != {exp!r}" for f, exp in dep_checks if dep_run.get(f) != exp]:
                            issue_probs.append("issue-specific exact-master Build CI not green: " + ", ".join(dprobs))
                        if isinstance(pr, Mapping):
                            pr_mt = _parse_iso_timestamp(pr.get("merged_at"))
                            run_ct = _parse_iso_timestamp(dep_run.get("created_at"))
                            if pr_mt is not None and run_ct is not None and run_ct < pr_mt:
                                issue_probs.append(f"issue Build CI run #{dep_run.get('id')} predates PR merge ({dep_run.get('created_at')} < {pr.get('merged_at')})")

            if issue_probs:
                dep_delivery_blockers.append(f"dependent issue {issue} delivery evidence incomplete: " + "; ".join(issue_probs))
            else:
                delivery_verified_count += 1

    all_blockers = core_blockers + dep_delivery_blockers
    return {
        "verified": len(all_blockers) == 0,
        "core_verified": len(core_blockers) == 0,
        "dependent_delivery_verified": len(dep_delivery_blockers) == 0 and closed_count == len(REQUIRED_DEPENDENT_ISSUES),
        "mode": "authoritative_live", "origin_master_sha": origin_sha,
        "github_master_sha": github_sha, "master_build_run": dict(run) if isinstance(run, Mapping) else None,
        "remote_completion_check": dict(rcc) if isinstance(rcc, Mapping) else None,
        "remote_completion_check_passed": rcc_passed_observed,
        "dependent_issues_closed": closed_count,
        "dependent_issues_delivery_verified": delivery_verified_count,
        "core_blockers": core_blockers,
        "dependent_delivery_blockers": dep_delivery_blockers,
        "blockers": all_blockers,
    }


def _invoke_delivery_observer(
    observer_fn: Callable[..., Mapping[str, Any]], repo_root: Path, master_sha: str, run_id: int, *,
    manual_testing_boundary: Mapping[str, Any], preserve_worktree_paths: Sequence[str | Path],
    dependent_issues_payload: Mapping[str, Any] | None = None,
    apply_worktree_cleanup_targets: Sequence[str | Path] = (),
    worktree_apply_runner: Callable[..., Mapping[str, Any]] | None = None,
) -> Mapping[str, Any]:
    kwargs: dict[str, Any] = {}
    try:
        params = inspect.signature(observer_fn).parameters
        has_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        if has_kw or "manual_testing_boundary" in params:
            kwargs["manual_testing_boundary"] = manual_testing_boundary
        if has_kw or "preserve_worktree_paths" in params:
            kwargs["preserve_worktree_paths"] = preserve_worktree_paths
        if (has_kw or "dependent_issues_payload" in params) and dependent_issues_payload is not None:
            kwargs["dependent_issues_payload"] = dependent_issues_payload
        if (has_kw or "apply_worktree_cleanup_targets" in params) and apply_worktree_cleanup_targets:
            kwargs["apply_worktree_cleanup_targets"] = apply_worktree_cleanup_targets
        if (has_kw or "worktree_apply_runner" in params) and worktree_apply_runner is not None:
            kwargs["worktree_apply_runner"] = worktree_apply_runner
    except (TypeError, ValueError):
        pass
    return observer_fn(repo_root, master_sha, run_id, **kwargs)


# =============================================================================
# 6. Completion-Evidence Validator, check_m13_all & CLI
# =============================================================================
def _validate_retrospective(retro: Any) -> dict[str, int]:
    if not isinstance(retro, Mapping):
        raise M13VerificationError("completion evidence missing retrospective object")
    counts: dict[str, int] = {}
    for section in REQUIRED_RETROSPECTIVE_SECTIONS:
        if section not in retro:
            raise M13VerificationError(f"retrospective missing required section {section!r}")
        val = retro[section]
        items = [val] if isinstance(val, str) else (val if isinstance(val, list) else None)
        if items is None or not items or not all(isinstance(s, str) and s.strip() for s in items):
            raise M13VerificationError(f"retrospective.{section} must be a non-empty list of strings or non-empty string")
        for item in items:
            if _is_placeholder_text(item) or len(item.strip()) < 12:
                raise M13VerificationError(f"retrospective.{section} contains placeholder/trivial entry: {item!r}")
        counts[section] = len(items)
    return counts


def _normalize_issue_status(issue_id: str, raw_entry: Any) -> str:
    if isinstance(raw_entry, str):
        return raw_entry.strip().lower()
    if isinstance(raw_entry, Mapping) and isinstance(raw_entry.get("status"), str):
        return raw_entry["status"].strip().lower()
    raise M13VerificationError(f"dependent_issues[{issue_id!r}] has malformed status entry: {raw_entry!r}")


def _is_pre_merge_payload(payload: Mapping[str, Any]) -> bool:
    stage = payload.get("stage")
    return stage == "pre_merge" or (
        stage is None and payload.get("master_commit") is None and payload.get("master_build_run_id") is None and payload.get("remote_completion_check_passed") is False
    )


def validate_m13_completion_evidence(
    payload: Mapping[str, Any],
    *,
    repo_root: Path = REPO_ROOT,
    active_worktree_paths: Sequence[str | Path] = (),
    dirty_or_ambiguous_worktree_paths: Sequence[str | Path] = (),
    verify_authoritative: bool = False,
    delivery_observer: Callable[..., Mapping[str, Any]] | None = None,
    apply_worktree_cleanup_targets: Sequence[str | Path] = (),
    worktree_apply_runner: Callable[..., Mapping[str, Any]] | None = None,
    expected_package_files: Mapping[str, Mapping[str, Any]] | None = None,
    expected_patch_sha256: str | None = None,
    expected_positive_artifact_sha256: str | None = None,
) -> dict[str, Any]:
    """Validate M13 completion-evidence payload with strict fail-closed authoritative gates."""
    if not isinstance(payload, Mapping):
        raise M13VerificationError("completion evidence payload must be a JSON object")
    _reject_fabricated_freed_bytes(payload, path_label="completion_evidence")

    repo_root = repo_root.resolve()
    retro_counts = _validate_retrospective(payload.get("retrospective"))
    _validate_manual_testing_boundary(payload.get("manual_testing_boundary"), label="manual_testing_boundary")
    if payload.get("worktree_cleanup") is None:
        raise M13VerificationError("completion evidence requires a validated non-null worktree_cleanup report")

    dep_issues = payload.get("dependent_issues")
    if not isinstance(dep_issues, Mapping):
        raise M13VerificationError("completion evidence missing dependent_issues mapping")
    if missing_issues := [i for i in REQUIRED_DEPENDENT_ISSUES if i not in dep_issues]:
        raise M13VerificationError(f"completion evidence missing required dependent issues: {missing_issues}")

    stage, master_commit, master_run_id, remote_ok = (
        payload.get("stage"), payload.get("master_commit"), payload.get("master_build_run_id"), payload.get("remote_completion_check_passed")
    )
    if type(remote_ok) is not bool:
        raise M13VerificationError(f"remote_completion_check_passed must be a boolean, got {remote_ok!r}")

    is_pre_merge = _is_pre_merge_payload(payload)
    auth_requested = verify_authoritative or delivery_observer is not None
    if apply_worktree_cleanup_targets:
        if is_pre_merge:
            raise M13VerificationError("apply_worktree_cleanup_targets is forbidden for pre_merge completion evidence")
        if not auth_requested:
            raise M13VerificationError("apply_worktree_cleanup_targets requires --verify-authoritative")
        if not active_worktree_paths:
            raise M13VerificationError("apply_worktree_cleanup_targets requires explicit --preserve / active_worktree_paths")

    wt_validated = validate_worktree_cleanup_plan(
        payload["worktree_cleanup"], active_paths=active_worktree_paths,
        dirty_or_ambiguous_paths=dirty_or_ambiguous_worktree_paths, allow_apply_mode=not is_pre_merge,
    )
    unapplied_eligible = list(wt_validated["unapplied_eligible_paths"])
    wt_schema_ok = len(unapplied_eligible) == 0

    def _build_result(
        *, status: str, auth_verified: bool, pub_verified: bool, release_qualified: bool, m_sha: str | None,
        m_run: int | None, rcc_passed: bool, pending_deps: list[str], manual_eval: dict[str, Any],
        wt_reconcile: dict[str, Any], wt_complete: bool, auth_eval: dict[str, Any], pub_eval: dict[str, Any],
        pending_gates: list[str],
    ) -> dict[str, Any]:
        return {
            "status": status, "publish_ready_for_closure": status == "complete",
            "authoritatively_verified": auth_verified, "published_artifact_verified": pub_verified,
            "release_qualified": release_qualified,
            "master_commit": m_sha, "master_build_run_id": m_run, "remote_completion_check_passed": rcc_passed,
            "dependent_issues_checked": len(REQUIRED_DEPENDENT_ISSUES), "pending_dependent_issues": pending_deps,
            "retrospective_sections": retro_counts, "manual_testing_bypassed": False,
            "manual_testing_recorded_by_owner": manual_eval["recorded_by_owner"],
            "manual_handoff_verified": manual_eval["verified"], "manual_handoff": manual_eval,
            "worktree_cleanup_schema_valid": wt_schema_ok, "worktree_cleanup_reconciled": wt_reconcile["verified"],
            "worktree_cleanup_complete": wt_complete, "worktree_cleanup_reconciliation": wt_reconcile,
            "unapplied_eligible_worktrees": unapplied_eligible, "authoritative_delivery": auth_eval,
            "published_release": pub_eval, "pending_gates": pending_gates,
        }

    if is_pre_merge:
        if master_commit is not None or master_run_id is not None or remote_ok is not False:
            raise M13VerificationError("pre_merge evidence must keep master_commit=None, master_build_run_id=None, remote_completion_check_passed=False")
        non_terminal: list[str] = []
        for issue in REQUIRED_DEPENDENT_ISSUES:
            st = _normalize_issue_status(issue, dep_issues[issue])
            if st not in PRE_MERGE_ALLOWED_ISSUE_STATUSES:
                raise M13VerificationError(f"dependent issue {issue} has invalid status {st!r}")
            if st not in TERMINAL_ISSUE_STATUSES:
                non_terminal.append(issue)
        return _build_result(
            status="pending_master_merge", auth_verified=False, pub_verified=False, release_qualified=False,
            m_sha=None, m_run=None, rcc_passed=False, pending_deps=non_terminal,
            manual_eval=_evaluate_manual_handoff(payload["manual_testing_boundary"], master_commit=None, repo_root=repo_root, require_authoritative=False),
            wt_reconcile={"verified": False, "mode": "pre_merge_bounded_only", "blockers": ["candidate has not been merged to master"]},
            wt_complete=False,
            auth_eval={"verified": False, "mode": "pre_merge_not_applicable", "blockers": ["candidate has not been merged to master"]},
            pub_eval={"verified": False, "matched_release": None, "framework_ci_publisher_scope": FRAMEWORK_CI_PUBLISHER_NOTE, "blockers": ["candidate has not been merged to master"]},
            pending_gates=[
                "merge candidate PR to master",
                "automatic consolidated Build CI success on exact master commit",
                "make remote-completion-check on clean pushed master",
                "terminal closure and issue-specific delivery/CI verification of all 32 dependent issues (#312-#340, #369, #374, #375)",
                "owner-accepted .github/manual-testing-handoff.json evidence for physical GBA hardware and visual/audio/UX",
                "published non-draft Grado GitHub Release matching verified package manifest and patch SHA-256",
                "coordinator post-merge all-registered completed-worktree cleanup and reconciliation",
            ],
        )

    if stage not in (None, "post_merge"):
        raise M13VerificationError(f"invalid completion evidence stage: {stage!r}")
    valid_sha = _validate_commit_sha(master_commit, field="master_commit")
    if not _is_strict_int(master_run_id) or master_run_id <= 0:
        raise M13VerificationError(f"master_build_run_id must be a positive integer, got {master_run_id!r}")
    if remote_ok is not True:
        raise M13VerificationError("post-merge completion evidence requires remote_completion_check_passed == True")
    if non_term_post := [f"{i}={st}" for i in REQUIRED_DEPENDENT_ISSUES if (st := _normalize_issue_status(i, dep_issues[i])) not in TERMINAL_ISSUE_STATUSES]:
        raise M13VerificationError(f"post-merge completion evidence has non-terminal dependent issues: {non_term_post}")

    has_pkg_identities = _has_complete_expected_package_identities(expected_package_files, expected_patch_sha256)
    has_target_rom_sha = _is_valid_sha256_str(expected_positive_artifact_sha256)
    pending_gates: list[str] = []

    if not auth_requested:
        if not wt_schema_ok:
            pending_gates.append(f"worktree_cleanup has {len(unapplied_eligible)} unapplied eligible target(s): " + ", ".join(unapplied_eligible))
        wt_reconcile = {
            "verified": False, "mode": "offline_schema_only", "registered_worktrees": [], "live_plan": None,
            "missing_from_report": [], "live_eligible_worktrees": list(unapplied_eligible),
            "still_registered_removed_worktrees": [], "unregistered_retained_worktrees": [],
            "unverified_historical_removals": [], "apply_skipped_due_to_completion_gate_failure": False,
            "apply_skip_reasons": [],
            "blockers": ["offline schema validation only: registered worktrees not reconciled"],
        }
        manual_eval = _evaluate_manual_handoff(
            payload["manual_testing_boundary"], master_commit=valid_sha, repo_root=repo_root,
            require_authoritative=False, expected_positive_artifact_sha256=expected_positive_artifact_sha256,
        )
        if not manual_eval["schema_valid"]:
            pending_gates.extend(f"manual_handoff: {b}" for b in manual_eval["schema_blockers"])
        auth_eval = {
            "verified": False, "core_verified": False, "dependent_delivery_verified": False,
            "remote_completion_check_passed": False,
            "mode": "offline_schema_only", "blockers": ["offline schema validation only: authoritative delivery gates not observed"],
        }
        pub_eval = {"verified": False, "matched_release": None, "framework_ci_publisher_scope": FRAMEWORK_CI_PUBLISHER_NOTE, "blockers": ["offline schema validation only: published Grado GitHub Release not observed"]}
        pending_gates.extend(auth_eval["blockers"])
        wt_complete = delivery_ok = pub_ok = auth_ok = False
        observed_rcc_passed = False
    else:
        raw_obs = _invoke_delivery_observer(
            delivery_observer if delivery_observer is not None else observe_m13_authoritative_delivery,
            repo_root, valid_sha, master_run_id,
            manual_testing_boundary=payload["manual_testing_boundary"],
            preserve_worktree_paths=active_worktree_paths,
            dependent_issues_payload=dep_issues,
            apply_worktree_cleanup_targets=apply_worktree_cleanup_targets,
            worktree_apply_runner=worktree_apply_runner,
        )
        auth_eval = _evaluate_authoritative_observation(raw_obs, master_commit=valid_sha, master_build_run_id=master_run_id)
        delivery_ok = auth_eval["verified"]
        observed_rcc_passed = auth_eval["remote_completion_check_passed"] is True
        wt_reconcile = _reconcile_authoritative_worktree_cleanup(
            wt_validated, raw_obs.get("worktree_cleanup_observation") if isinstance(raw_obs, Mapping) else None,
            active_paths=active_worktree_paths, dirty_or_ambiguous_paths=dirty_or_ambiguous_worktree_paths,
        )
        remaining_unapplied = list(wt_reconcile.get("remaining_unapplied_eligible_worktrees", unapplied_eligible))
        wt_schema_ok = len(remaining_unapplied) == 0
        wt_complete = wt_schema_ok and wt_reconcile["verified"]
        unapplied_eligible = sorted(set(remaining_unapplied) | set(wt_reconcile["live_eligible_worktrees"]))
        manual_eval = _evaluate_manual_handoff(
            payload["manual_testing_boundary"], master_commit=valid_sha, repo_root=repo_root,
            authoritative_observations=raw_obs.get("manual_handoff_observations") if isinstance(raw_obs, Mapping) else None,
            require_authoritative=True,
            expected_positive_artifact_sha256=expected_positive_artifact_sha256,
        )
        pub_eval = _evaluate_published_grado_release(
            raw_obs.get("published_release_observation") if isinstance(raw_obs, Mapping) else None,
            master_commit=valid_sha, expected_package_files=expected_package_files, expected_patch_sha256=expected_patch_sha256,
        )
        pub_ok = has_pkg_identities and pub_eval["verified"]
        if not wt_complete:
            pending_gates.extend(f"worktree_cleanup: {b}" for b in wt_reconcile["blockers"])
        if not manual_eval["verified"]:
            pending_gates.extend(f"manual_handoff: {b}" for b in manual_eval["blockers"])
        if not delivery_ok:
            pending_gates.extend(auth_eval["blockers"])
        if not pub_ok:
            pending_gates.extend(f"published_release: {b}" for b in pub_eval["blockers"])
        auth_ok = delivery_ok and wt_complete and manual_eval["verified"] and pub_ok

    if not wt_schema_ok:
        status = "pending_worktree_cleanup"
    elif not manual_eval["schema_valid"]:
        status = "pending_manual_handoff"
    elif not auth_requested:
        status = "schema_valid_only"
    elif not auth_eval.get("core_verified", False) and wt_reconcile.get("apply_skipped_due_to_completion_gate_failure") is True:
        status = "pending_authoritative_delivery"
    elif not wt_complete:
        status = "pending_worktree_cleanup"
    elif not manual_eval["timeline_verified"]:
        status = "pending_manual_handoff"
    elif expected_positive_artifact_sha256 is not None and not manual_eval["target_artifact_bound"]:
        status = "pending_manual_handoff"
    elif not auth_eval.get("core_verified", False):
        status = "pending_authoritative_delivery"
    elif not auth_eval.get("dependent_delivery_verified", False):
        status = "pending_dependent_delivery_evidence"
    elif not has_pkg_identities or not has_target_rom_sha:
        status = "authoritative_evidence_only"
    elif not manual_eval["verified"]:
        status = "pending_manual_handoff"
    elif not pub_ok:
        status = "pending_release_publication"
    else:
        status = "complete"

    return _build_result(
        status=status, auth_verified=auth_ok, pub_verified=pub_ok, release_qualified=status == "complete",
        m_sha=valid_sha, m_run=master_run_id, rcc_passed=observed_rcc_passed, pending_deps=[], manual_eval=manual_eval,
        wt_reconcile=wt_reconcile, wt_complete=wt_complete, auth_eval=auth_eval, pub_eval=pub_eval,
        pending_gates=pending_gates,
    )


def build_pre_merge_completion_evidence(repo_root: Path = REPO_ROOT, *, worktree_plan: Mapping[str, Any] | None = None) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    wt = worktree_plan if worktree_plan is not None else check_m13_worktree_cleanup_plan(repo_root)
    return {
        "schema_version": 1, "issue": M13_ISSUE, "case_id": M13_CASE_ID, "stage": "pre_merge",
        "candidate_head_commit": _git_head_sha(repo_root), "master_commit": None, "master_build_run_id": None,
        "remote_completion_check_passed": False,
        "dependent_issues": {issue: {"status": "pending_merge"} for issue in REQUIRED_DEPENDENT_ISSUES},
        "retrospective": DEFAULT_DELIVERY_RETROSPECTIVE, "manual_testing_boundary": M13_MANUAL_TESTING_BOUNDARY,
        "worktree_cleanup": {"mode": wt["mode"], "repository": wt.get("repository"), "results": wt["results"]},
    }


def check_m13_all(
    repo_root: Path = REPO_ROOT,
    *,
    manifest_path: Path | None = None,
    package_dir: Path | None = None,
    base_rom_path: Path | None = None,
    expected_target_rom_path: Path | None = None,
    expected_target_bytes: bytes | None = None,
    base_contract: patch_release.BaseContract | None = None,
    evidence_path: Path | None = None,
    preserve_worktree_paths: Sequence[str | Path] = (),
    apply_worktree_cleanup_targets: Sequence[str | Path] = (),
    worktree_apply_runner: Callable[..., Mapping[str, Any]] | None = None,
    verify_authoritative: bool = False,
    delivery_observer: Callable[..., Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run all M13 publication, doc/registry, worktree, completion, and published-release gates."""
    repo_root = repo_root.resolve()
    if apply_worktree_cleanup_targets:
        if not (verify_authoritative or delivery_observer is not None):
            raise M13VerificationError("--apply-worktree-cleanup-target requires --verify-authoritative")
        if not preserve_worktree_paths:
            raise M13VerificationError("--apply-worktree-cleanup-target requires explicit --preserve <path>")
        if evidence_path is None:
            raise M13VerificationError("--apply-worktree-cleanup-target requires post-merge --evidence")

    manifest_res = check_m13_release_manifest(
        repo_root, manifest_path=manifest_path, package_dir=package_dir, base_rom_path=base_rom_path,
        expected_target_rom_path=expected_target_rom_path, expected_target_bytes=expected_target_bytes, base_contract=base_contract,
    )
    docs_res = check_m13_release_docs_and_registry(repo_root)
    preserved = list(dict.fromkeys([repo_root, Path.cwd().resolve(), *(Path(p).resolve() for p in preserve_worktree_paths)]))

    if evidence_path is not None:
        try:
            evidence_payload = json.loads(evidence_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            raise M13VerificationError(f"failed to load completion evidence {evidence_path}: {err}") from err
        auth_post = isinstance(evidence_payload, Mapping) and not _is_pre_merge_payload(evidence_payload) and (verify_authoritative or delivery_observer is not None)
        wt_res: dict[str, Any] | None = None if auth_post else check_m13_worktree_cleanup_plan(repo_root, preserve=preserved)
    else:
        wt_res = check_m13_worktree_cleanup_plan(repo_root, preserve=preserved)
        evidence_payload = build_pre_merge_completion_evidence(repo_root, worktree_plan=wt_res)

    m_ver = manifest_res["manifest_verification"]
    ev_master = evidence_payload.get("master_commit") if isinstance(evidence_payload, Mapping) else None
    pkg_audit_eligible = bool(manifest_res.get("package_audit_eligible"))
    pkg_identities_eligible = (
        pkg_audit_eligible
        and isinstance(ev_master, str)
        and m_ver.get("git_commit") == ev_master
        and m_ver.get("embedded_build_commit") == ev_master
        and manifest_res.get("expected_target_build_commit") == ev_master
    )
    audited_target_sha256: str | None = None
    if (
        pkg_identities_eligible
        and _is_valid_sha256_str(manifest_res.get("expected_target_sha256"))
        and manifest_res.get("expected_target_sha256") == m_ver.get("target_rom_sha256")
    ):
        audited_target_sha256 = manifest_res["expected_target_sha256"]

    completion_res = validate_m13_completion_evidence(
        evidence_payload, repo_root=repo_root, active_worktree_paths=preserved,
        verify_authoritative=verify_authoritative, delivery_observer=delivery_observer,
        apply_worktree_cleanup_targets=apply_worktree_cleanup_targets,
        worktree_apply_runner=worktree_apply_runner,
        expected_package_files=manifest_res.get("package_file_identities") if pkg_identities_eligible else None,
        expected_patch_sha256=m_ver.get("patch_sha256") if pkg_identities_eligible else None,
        expected_positive_artifact_sha256=audited_target_sha256,
    )
    if wt_res is None:
        reconcile = completion_res.get("worktree_cleanup_reconciliation") or {}
        wt_res = reconcile.get("live_plan") or reconcile

    pkg_mode = manifest_res["package_qualification_mode"]
    target_bound = bool(manifest_res.get("expected_target_bound"))
    master_commit = completion_res.get("master_commit")
    core_auth_without_target_ok = (
        completion_res["authoritative_delivery"].get("verified") is True
        and completion_res["worktree_cleanup_complete"]
        and completion_res["manual_handoff"].get("timeline_verified") is True
    )
    core_auth_ok = core_auth_without_target_ok and completion_res["manual_handoff_verified"]
    pub_verified = completion_res["published_artifact_verified"]

    pkg_reasons: list[str] = []
    if pkg_mode != "production_package":
        pkg_reasons.append(f"non-release package_qualification_mode={pkg_mode!r} (production --package-dir + FE8U rev-0 --base-rom required)")
    if not manifest_res.get("production_base_verified"):
        pkg_reasons.append("production FE8U rev-0 base ROM contract not verified")
    if not manifest_res.get("m12_package_audit_passed") or not m_ver.get("roundtrip_byte_exact"):
        pkg_reasons.append("full M12 RC package directory audit and BPS roundtrip not verified")
    if not target_bound:
        pkg_reasons.append("reconstructed ROM bytes not bound to independently qualified exact-master --expected-target-rom")
    if not pkg_audit_eligible and not pkg_reasons:
        pkg_reasons.append("package_audit_eligible is false")
    if master_commit is None:
        pkg_reasons.append("master_commit pending merge; cannot bind package to delivered revision")
    else:
        if target_bound and not core_auth_ok:
            pkg_reasons.append("master_commit has not been authoritatively verified across delivery, 32 issues, manual handoff (including target ROM SHA-256 binding), and worktrees")
        elif not target_bound and not core_auth_without_target_ok:
            pkg_reasons.append("master_commit has not been authoritatively verified across delivery, 32 issues, manual handoff, and worktrees")
        if m_ver.get("git_commit") != master_commit:
            pkg_reasons.append(f"package manifest git_commit ({m_ver.get('git_commit')!r}) != master_commit ({master_commit!r})")
        if m_ver.get("embedded_build_commit") != master_commit:
            pkg_reasons.append(f"reconstructed ROM embedded build_commit ({m_ver.get('embedded_build_commit')!r}) != master_commit ({master_commit!r})")
        if target_bound and manifest_res.get("expected_target_build_commit") != master_commit:
            pkg_reasons.append(f"expected target ROM embedded build_commit ({manifest_res.get('expected_target_build_commit')!r}) != master_commit ({master_commit!r})")

    local_pkg_ok = pkg_audit_eligible and len(pkg_reasons) == 0
    combined_pending = list(completion_res.get("pending_gates", [])) + ([] if local_pkg_ok else pkg_reasons)

    comp_status = completion_res["status"]
    if comp_status not in ("complete", "pending_release_publication", "authoritative_evidence_only"):
        overall_status = comp_status
    elif not local_pkg_ok:
        only_missing_target = (
            pkg_mode == "production_package" and manifest_res.get("production_base_verified")
            and manifest_res.get("m12_package_audit_passed") and m_ver.get("roundtrip_byte_exact")
            and not target_bound and core_auth_without_target_ok
            and m_ver.get("git_commit") == master_commit and m_ver.get("embedded_build_commit") == master_commit
        )
        overall_status = "pending_qualified_target_binding" if only_missing_target else "pending_production_package"
    elif not pub_verified:
        overall_status = "pending_release_publication"
    elif comp_status != "complete":
        overall_status = comp_status
    else:
        overall_status = "complete"

    release_qualified = (
        overall_status == "complete"
        and pkg_audit_eligible
        and local_pkg_ok
        and pub_verified
        and completion_res["authoritatively_verified"] is True
        and completion_res["release_qualified"] is True
    )

    return {
        "status": overall_status, "publish_ready_for_closure": overall_status == "complete",
        "authoritatively_verified": completion_res["authoritatively_verified"], "published_artifact_verified": pub_verified,
        "package_qualification_mode": pkg_mode, "expected_target_bound": target_bound,
        "package_audit_eligible": pkg_audit_eligible, "release_qualified": release_qualified,
        "package_qualification_reasons": pkg_reasons, "pending_gates": combined_pending,
        "issue": M13_ISSUE, "case_id": M13_CASE_ID, "contracts": ["TEST-COPYRIGHT-PACKAGING", "TEST-REGRESSION-SUITE"],
        "release_manifest": manifest_res, "docs_and_registry": docs_res,
        "worktree_cleanup_plan": wt_res, "completion_evidence": completion_res,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M13 (#341) Release Publication & Completion-Evidence Verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)

    for name, help_s in (("check-manifest", "Verify release manifest, package dir audit, and artifact_guard"), ("check-all", "Run all M13 publication and completion-evidence checks")):
        p = sub.add_parser(name, help=help_s)
        p.add_argument("--manifest", type=Path, default=None)
        p.add_argument("--package-dir", type=Path, default=None)
        p.add_argument("--base-rom", type=Path, default=None)
        p.add_argument("--expected-target-rom", type=Path, default=None)
        if name == "check-manifest":
            p.add_argument("--revision", default="HEAD")
        else:
            p.add_argument("--evidence", type=Path, default=None)
            p.add_argument("--preserve", action="append", default=[])
            p.add_argument(
                "--apply-worktree-cleanup-target",
                action="append",
                default=[],
                help="Opt-in coordinator flag: invoke scripts/workflow_pilot/worktree_cleanup.py --apply on explicit target(s) during --verify-authoritative (repeatable; requires --verify-authoritative and --preserve)",
            )
            p.add_argument("--verify-authoritative", action="store_true")

    sub.add_parser("check-docs", help="Verify registry.json, documentation-inventory.md, 5 profiles, and NOTICES/README")
    p_wt = sub.add_parser("check-worktree", help="Run read-only completed-worktree cleanup planner")
    p_wt.add_argument("--preserve", action="append", default=[])
    p_wt.add_argument("--target", action="append", default=None)
    p_wt.add_argument("--all-registered", action="store_true")

    p_comp = sub.add_parser(
        "check-completion",
        help="Validate completion-evidence & retrospective payload (evidence-only; use check-all with production package & target ROM for closure readiness)",
    )
    p_comp.add_argument("--evidence", type=Path, default=None)
    p_comp.add_argument("--preserve", action="append", default=[])
    p_comp.add_argument(
        "--apply-worktree-cleanup-target",
        action="append",
        default=[],
        help="Opt-in coordinator flag: invoke scripts/workflow_pilot/worktree_cleanup.py --apply on explicit target(s) during --verify-authoritative (repeatable; requires --verify-authoritative and --preserve)",
    )
    p_comp.add_argument("--verify-authoritative", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-manifest":
            out = check_m13_release_manifest(REPO_ROOT, manifest_path=args.manifest, package_dir=args.package_dir, base_rom_path=args.base_rom, expected_target_rom_path=args.expected_target_rom, revision=args.revision)
        elif args.cmd == "check-docs":
            out = check_m13_release_docs_and_registry(REPO_ROOT)
        elif args.cmd == "check-worktree":
            out = check_m13_worktree_cleanup_plan(REPO_ROOT, targets=args.target, preserve=args.preserve, all_registered=args.all_registered)
        elif args.cmd == "check-completion":
            if args.apply_worktree_cleanup_target:
                if not args.verify_authoritative:
                    raise M13VerificationError("--apply-worktree-cleanup-target requires --verify-authoritative")
                if not args.preserve:
                    raise M13VerificationError("--apply-worktree-cleanup-target requires explicit --preserve <path>")
                if args.evidence is None:
                    raise M13VerificationError("--apply-worktree-cleanup-target requires post-merge --evidence")
            payload = json.loads(args.evidence.read_text(encoding="utf-8")) if args.evidence is not None else build_pre_merge_completion_evidence(REPO_ROOT)
            preserved = [REPO_ROOT, Path.cwd().resolve(), *(Path(p).resolve() for p in args.preserve)]
            out = validate_m13_completion_evidence(
                payload, repo_root=REPO_ROOT, active_worktree_paths=preserved,
                verify_authoritative=args.verify_authoritative,
                apply_worktree_cleanup_targets=args.apply_worktree_cleanup_target,
            )
        else:
            out = check_m13_all(
                REPO_ROOT, manifest_path=args.manifest, package_dir=args.package_dir,
                base_rom_path=args.base_rom, expected_target_rom_path=args.expected_target_rom,
                evidence_path=args.evidence, preserve_worktree_paths=args.preserve,
                apply_worktree_cleanup_targets=args.apply_worktree_cleanup_target,
                verify_authoritative=args.verify_authoritative,
            )
    except (M13VerificationError, OSError, ValueError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
