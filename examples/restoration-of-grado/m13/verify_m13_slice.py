#!/usr/bin/env python3
"""Authoritative M13 (#341 / TC-GRADO-M13-001) Release Publication & Completion-Evidence verifier.

Verifies Restoration of Grado's final publication artifacts, release docs,
test-case & documentation registries, read-only completed-worktree planning,
manual-testing handoff contract, authoritative delivery observations, and
completion-evidence / delivery-retrospective schema across
TEST-COPYRIGHT-PACKAGING and TEST-REGRESSION-SUITE:

  1. Release Manifest & Full Package Directory Verification
     (verify_m13_release_manifest, check_m13_release_manifest,
     check_m13_artifact_guard):
     - Audits --package-dir directly through M12's verify_m12_rc_package
       (requiring --base-rom, validating the exact 5-file allowlist, rejecting
       missing or extra/restricted files, checking NOTICES.md, README.md,
       SHA256SUMS.txt, canonical manifest.json, disguised binary/secret scans,
       BPS roundtrip, authoritative primary/release/aapcs ExpansionMetadata,
       embedded build_commit == git_commit binding, and exact bytewise equality
       with an independently qualified exact-master --expected-target-rom).
     - Tracks package_qualification_mode (production_package,
       synthetic_fixture, metadata_only, none), expected_target_bound, and
       release_qualified so synthetic fixtures, synthetic base ROMs,
       metadata-only checks, unstaged local checks, and production packages
       omitting --expected-target-rom stay explicitly non-release
       (pending_qualified_target_binding).
     - Enforces zero restricted raw content via scripts/artifact_guard.py.

  2. Player / Source-Build / Notices / Registry Structural Verification
     (check_m13_release_docs_and_registry):
     - Parses docs/test-cases/registry.json and confirms the complete Grado
       milestone sequence (M0A foundation cases through TC-GRADO-M13-001) is
       registered and linked to real docs with valid heading anchors.
     - Parses docs/documentation-inventory.md via scripts/check_docs.py and
       confirms all Grado docs including m13/README.md and NOTICES.md are
       registered with status 'current'.
     - Resolves all 5 supported Grado profiles (primary, en-backup, ja-backup,
       zh-Hans-backup, reference) via scripts/modernize/expansion_config.py
       and verifies save_compat_epoch == 256 and exact ROM/locale contracts.
     - Parses graphics/fonts/grado/manifest.json and
       examples/restoration-of-grado/assets/manifest.json to cross-check real
       CJK glyph (FEHRR-first + FEBuilderGBA/Noto CJK fallback) and portrait
       (#325 CHAR-ODO/CHAR-PERRIN/CHAR-RODERICH/CHAR-INGRID + full cast)
       provenance against NOTICES.md and m13/README.md, ensuring zero
       fabricated master commit SHAs or future CI run IDs appear.

  3. Completed-Worktree Cleanup Planner Integration
     (check_m13_worktree_cleanup_plan, validate_worktree_cleanup_plan):
     - Invokes scripts/workflow_pilot/worktree_cleanup.py strictly in
       read-only dry-run mode (apply=False), preserving all active/assigned
       and ambiguous workspaces, validating allocated_bytes & retained reasons,
       and rejecting any fabricated freed-byte totals or removal of active,
       dirty, or ambiguous worktrees.
     - For pre-merge checks, runs the bounded current-checkout (+ master)
       planner (status: "pending_master_merge").
     - For authoritative post-merge completion (--verify-authoritative),
       enumerates ALL registered Git worktrees via `git worktree list
       --porcelain`, runs the read-only planner across every registered
       worktree with active/assigned paths preserved, and reconciles every
       registered worktree against the submitted worktree_cleanup report —
       blocking completion (pending_worktree_cleanup) if any registered
       worktree is missing from the report or freshly assessed as eligible.

  4. Authoritative Delivery, Manual Handoff & Completion-Evidence Validator
     (observe_m13_authoritative_delivery, validate_m13_completion_evidence,
     build_pre_merge_completion_evidence, check_m13_all):
     - Separates offline schema validation (status: "schema_valid_only",
       publish_ready_for_closure: False, authoritatively_verified: False,
       manual_handoff_verified: False, worktree_cleanup_complete: False) from
       live authoritative delivery verification (--verify-authoritative:
       origin/master + GitHub refs/heads/master, exact automatic push Build CI
       workflow run, make remote-completion-check, closed dependent issues
       #316 and #328-#340, actual GitHub activation & owner-authored laqieer
       accepted completion comments, and all-registered worktree reconciliation).
     - Loads .github/manual-testing-handoff.json and holds completion
       (status: "pending_manual_handoff", publish_ready_for_closure: False)
       until both physical_gba_hardware and human_visual_audio_ux have
       authoritatively observed owner-authored (laqieer) accepted completion
       comments bound to matching activation comments (case_id & commit ==
       master_commit) on the same issue/PR.
     - Requires a qualified production package bound byte-for-byte to an
       independently qualified exact-master --expected-target-rom before
       check-all grants release_qualified=True and status=="complete".
"""

from __future__ import annotations

import argparse
from datetime import datetime
import importlib.util
import inspect
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import check_docs
from scripts.modernize import bps_patch, patch_release, verify_rom_header as vrh
from scripts.modernize.expansion_config import load_identity
from scripts.workflow_pilot import worktree_cleanup

M13_ISSUE = "#341"
M13_CASE_ID = "TC-GRADO-M13-001"
M13_FEATURE_ID = "grado-m13-publish"
M13_DOC_REL = Path("examples/restoration-of-grado/m13/README.md")
NOTICES_REL = Path("examples/restoration-of-grado/NOTICES.md")
GRADO_README_REL = Path("examples/restoration-of-grado/README.md")
FONT_MANIFEST_REL = Path("graphics/fonts/grado/manifest.json")
ASSET_MANIFEST_REL = Path("examples/restoration-of-grado/assets/manifest.json")
REGISTRY_REL = Path("docs/test-cases/registry.json")
INVENTORY_REL = Path("docs/documentation-inventory.md")

SAVE_COMPAT_EPOCH = 256
PRIMARY_ROM_SIZE_BYTES = 32 * 1024 * 1024
MIN_PRIMARY_MSG_COUNT = 4417

SUPPORTED_PROFILE_CONTRACTS: dict[str, dict[str, Any]] = {
    "primary": {
        "rom_size_bytes": 32 * 1024 * 1024,
        "enabled_locales": ["en", "ja", "zh-Hans"],
        "default_locale_id": 0,
        "save_compat_epoch": SAVE_COMPAT_EPOCH,
        "rom_title": "GRADO RESTOR",
    },
    "en-backup": {
        "rom_size_bytes": 32 * 1024 * 1024,
        "enabled_locales": ["en"],
        "default_locale_id": 0,
        "save_compat_epoch": SAVE_COMPAT_EPOCH,
        "rom_title": "GRADO RESTOR",
    },
    "ja-backup": {
        "rom_size_bytes": 32 * 1024 * 1024,
        "enabled_locales": ["en", "ja"],
        "default_locale_id": 1,
        "save_compat_epoch": SAVE_COMPAT_EPOCH,
        "rom_title": "GRADO RESTOR",
    },
    "zh-Hans-backup": {
        "rom_size_bytes": 32 * 1024 * 1024,
        "enabled_locales": ["en", "zh-Hans"],
        "default_locale_id": 2,
        "save_compat_epoch": SAVE_COMPAT_EPOCH,
        "rom_title": "GRADO RESTOR",
    },
    "reference": {
        "rom_size_bytes": 16 * 1024 * 1024,
        "enabled_locales": ["en"],
        "default_locale_id": 0,
        "save_compat_epoch": SAVE_COMPAT_EPOCH,
        "rom_title": "FIREEMBLEM2E",
    },
}

EXPECTED_GRADO_CASE_SEQUENCE: tuple[str, ...] = (
    # M0A / Foundation cases
    "TC-GRADO-ALLOCATION-001",
    "TC-GRADO-GUIDE-001",
    "TC-GRADO-STATE-VALUES-001",
    "TC-GRADO-SAVE-COMPAT-001",
    "TC-GRADO-SAVE-FLAGS-001",
    "TC-GRADO-SAVE-PATHS-001",
    "TC-GRADO-CHOICE-CHECKPOINTS-001",
    "TC-GRADO-NARRATIVE-001",
    "TC-GRADO-NATIVE-VISUALS-001",
    "TC-GRADO-CJK-FONTS-001",
    # M0B through M13 milestone cases
    "TC-GRADO-M0B-001",
    "TC-GRADO-M1-001",
    "TC-GRADO-M2-001",
    "TC-GRADO-M3-001",
    "TC-GRADO-M4-001",
    "TC-GRADO-M5-001",
    "TC-GRADO-M6-001",
    "TC-GRADO-M7-001",
    "TC-GRADO-M8-001",
    "TC-GRADO-M9-001",
    "TC-GRADO-M10-001",
    "TC-GRADO-M11-001",
    "TC-GRADO-M12-001",
    "TC-GRADO-M13-001",
)

EXPECTED_GRADO_DOC_PATHS: tuple[str, ...] = (
    "examples/restoration-of-grado/README.md",
    "examples/restoration-of-grado/NOTICES.md",
    "examples/restoration-of-grado/assets/README.md",
    "examples/restoration-of-grado/fonts/README.md",
    "examples/restoration-of-grado/text/README.md",
    "examples/restoration-of-grado/m0b/README.md",
    "examples/restoration-of-grado/m1/README.md",
    "examples/restoration-of-grado/m2/README.md",
    "examples/restoration-of-grado/m3/README.md",
    "examples/restoration-of-grado/m4/README.md",
    "examples/restoration-of-grado/m5/README.md",
    "examples/restoration-of-grado/m6/README.md",
    "examples/restoration-of-grado/m7/README.md",
    "examples/restoration-of-grado/m8/README.md",
    "examples/restoration-of-grado/m9/README.md",
    "examples/restoration-of-grado/m10/README.md",
    "examples/restoration-of-grado/m11/README.md",
    "examples/restoration-of-grado/m12/README.md",
    "examples/restoration-of-grado/m13/README.md",
)

REQUIRED_EARLY_ORIGINAL_PORTRAITS: tuple[tuple[str, str], ...] = (
    ("GRADO_ODO_PORTRAIT", "CHAR-ODO"),
    ("GRADO_PERRIN_PORTRAIT", "CHAR-PERRIN"),
    ("GRADO_RODERICH_PORTRAIT", "CHAR-RODERICH"),
    ("GRADO_INGRID_PORTRAIT", "CHAR-INGRID"),
)

REQUIRED_DEPENDENT_ISSUES: tuple[str, ...] = (
    "#316",
    "#328",
    "#329",
    "#330",
    "#331",
    "#332",
    "#333",
    "#334",
    "#335",
    "#336",
    "#337",
    "#338",
    "#339",
    "#340",
)

TERMINAL_ISSUE_STATUSES = frozenset({"closed", "merged"})
PRE_MERGE_ALLOWED_ISSUE_STATUSES = frozenset({"open", "closed", "merged", "in_progress", "pending_merge"})

REQUIRED_RETROSPECTIVE_SECTIONS: tuple[str, ...] = (
    "what_went_well",
    "what_caused_friction",
    "lessons_and_followups",
)

PLACEHOLDER_TEXT_VALUES = frozenset(
    {"", "n/a", "none", "tbd", "todo", "placeholder", "pending", "unknown", "pass", "ok"}
)

FORBIDDEN_FREED_BYTE_KEYS = frozenset(
    {
        "freed_bytes",
        "total_freed_bytes",
        "estimated_freed_bytes",
        "reclaimed_bytes",
        "bytes_freed",
        "disk_freed_bytes",
        "freed_mib",
        "freed_mb",
    }
)

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SHA1_RE = re.compile(r"^[0-9a-f]{40}$")
_PLACEHOLDER_COMMIT_RE = re.compile(r"^([0-9a-f])\1{39}$")

# Detects fabricated post-merge master SHA or Build CI run ID claims accidentally
# committed into pre-merge release docs.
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
        "Preserve explicit non-bypass fields for post-merge master CI and physical GBA hardware / human AV/UX manual handoff criteria.",
    ],
}

REQUIRED_MANUAL_CRITERIA: tuple[str, ...] = (
    "physical_gba_hardware",
    "human_visual_audio_ux",
)

MANUAL_HANDOFF_CONTRACT_REL = Path(".github/manual-testing-handoff.json")

PACKAGE_QUALIFICATION_MODES = frozenset(
    {"production_package", "synthetic_fixture", "metadata_only", "none"}
)

_SYNTHETIC_TARGET_MARKER_OFFSET = 0x01000000
_SYNTHETIC_TARGET_MARKER = b"GRADO-M12-SYNTH!"

# Exact GitHub evidence URL shapes declared by .github/manual-testing-handoff.json
# (mirrors scripts/docs_check_tests/test_development_workflow_skill.py).
GITHUB_EVIDENCE_URL_PATTERNS: dict[str, re.Pattern[str]] = {
    "repository_issue_comment": re.compile(
        r"^https://github\.com/laqieer/fireemblem8-expansion/issues/[1-9][0-9]*#issuecomment-[1-9][0-9]*$"
    ),
    "repository_pull_comment": re.compile(
        r"^https://github\.com/laqieer/fireemblem8-expansion/pull/[1-9][0-9]*#issuecomment-[1-9][0-9]*$"
    ),
    "repository_pull_review": re.compile(
        r"^https://github\.com/laqieer/fireemblem8-expansion/pull/[1-9][0-9]*#discussion_r[1-9][0-9]*$"
    ),
    "repository_actions_run": re.compile(
        r"^https://github\.com/laqieer/fireemblem8-expansion/actions/runs/[1-9][0-9]*$"
    ),
    "repository_actions_artifact": re.compile(
        r"^https://github\.com/laqieer/fireemblem8-expansion/actions/runs/[1-9][0-9]*/artifacts/[1-9][0-9]*$"
    ),
    "repository_blob_at_commit": re.compile(
        r"^https://github\.com/laqieer/fireemblem8-expansion/blob/[0-9a-f]{40}/[^?#\s]+$"
    ),
    "github_user_attachment": re.compile(
        r"^https://github\.com/user-attachments/assets/[0-9A-Za-z-]+$"
    ),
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
        "physical_gba_hardware": {
            "case_id": M13_CASE_ID,
            "bypassed": False,
            "recorded_by_owner": False,
            "commit": None,
            "actual_result": "",
            "evidence_url": None,
            "outcome": None,
        },
        "human_visual_audio_ux": {
            "case_id": M13_CASE_ID,
            "bypassed": False,
            "recorded_by_owner": False,
            "commit": None,
            "actual_result": "",
            "evidence_url": None,
            "outcome": None,
        },
    },
}


class M13VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M13 publication or completion-evidence check fails."""


def _load_m12_verifier(repo_root: Path):
    rel = "examples/restoration-of-grado/m12/verify_m12_slice.py"
    spec = importlib.util.spec_from_file_location("grado_verify_m12_for_m13", repo_root / rel)
    if spec is None or spec.loader is None:
        raise M13VerificationError(f"failed to load M12 verifier at {rel}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _normalize_embedded_metadata(embedded: Mapping[str, Any]) -> dict[str, Any]:
    return {
        k: (v.hex() if isinstance(v, (bytes, bytearray)) else v)
        for k, v in embedded.items()
    }


def _is_synthetic_target_rom(rom_bytes: bytes) -> bool:
    end = _SYNTHETIC_TARGET_MARKER_OFFSET + len(_SYNTHETIC_TARGET_MARKER)
    return len(rom_bytes) >= end and rom_bytes[_SYNTHETIC_TARGET_MARKER_OFFSET:end] == _SYNTHETIC_TARGET_MARKER


_GITHUB_ISSUE_COMMENT_URL_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/(issues|pull)/([1-9][0-9]*)#issuecomment-([1-9][0-9]*)$"
)
_GITHUB_PULL_REVIEW_COMMENT_URL_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/pull/([1-9][0-9]*)#discussion_r([1-9][0-9]*)$"
)

_HANDOFF_COMMENT_KEYS = frozenset(
    {
        "case_id",
        "commit",
        "outcome",
        "actual_result",
        "evidence_url",
        "merge_hold",
        "closure_hold",
        "mention",
        "positive_artifact_path",
        "positive_artifact_sha256",
        "control_artifact_path",
        "control_artifact_sha256",
        "environment",
        "clean_state",
        "expected",
        "requested_judgment",
    }
)

_COMMENT_KV_RE = re.compile(
    r"^\s*(?:[-*+]\s+|\d+\.\s+)?(?:\*\*|__|`)?([a-z][a-z0-9_]*)(?::(?:\*\*|__|`)?|(?:\*\*|__|`)?\s*[:=])\s*(.+?)\s*$"
)
_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*\n(.*?)\n```", re.DOTALL | re.IGNORECASE)


def _load_manual_handoff_contract(repo_root: Path) -> dict[str, Any]:
    contract_path = repo_root / MANUAL_HANDOFF_CONTRACT_REL
    if not contract_path.is_file():
        raise M13VerificationError(f"missing manual-testing handoff contract: {contract_path}")
    try:
        raw = json.loads(contract_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise M13VerificationError(f"failed to parse {MANUAL_HANDOFF_CONTRACT_REL}: {err}") from err
    if not isinstance(raw, Mapping) or raw.get("schema") != "fe8.manual-testing-handoff.v1":
        raise M13VerificationError(
            f"unexpected schema in {MANUAL_HANDOFF_CONTRACT_REL}: {raw.get('schema') if isinstance(raw, Mapping) else raw!r}"
        )
    try:
        waiting_label = raw["activation"]["label"]
        owner_login = raw["activation"]["assignee"]
        activation_mention = raw["activation"]["comment"]["mention"]
        comp_comment = raw["completion"]["comment"]
        bind_to_activation_fields = tuple(comp_comment["bind_to_activation_fields"])
        fields = comp_comment["fields"]
        case_id_re = re.compile(fields["case_id"]["pattern"])
        accepted_shapes = tuple(fields["evidence_url"]["accepted_shapes"])
        allowed_outcomes = frozenset(fields["outcome"]["enum"])
        accepted_outcome = comp_comment["cleanup_allowed_outcome"]
    except (KeyError, TypeError, re.error) as err:
        raise M13VerificationError(f"malformed {MANUAL_HANDOFF_CONTRACT_REL}: {err}") from err
    if not isinstance(owner_login, str) or not owner_login.strip():
        raise M13VerificationError(f"{MANUAL_HANDOFF_CONTRACT_REL} missing non-empty activation.assignee")
    if not isinstance(activation_mention, str) or not activation_mention.strip():
        raise M13VerificationError(f"{MANUAL_HANDOFF_CONTRACT_REL} missing non-empty activation.comment.mention")
    if not bind_to_activation_fields or not {"case_id", "commit"}.issubset(set(bind_to_activation_fields)):
        raise M13VerificationError(
            f"{MANUAL_HANDOFF_CONTRACT_REL} bind_to_activation_fields must include case_id and commit: "
            f"{bind_to_activation_fields!r}"
        )
    unknown_shapes = [s for s in accepted_shapes if s not in GITHUB_EVIDENCE_URL_PATTERNS]
    if unknown_shapes:
        raise M13VerificationError(
            f"{MANUAL_HANDOFF_CONTRACT_REL} declares unsupported evidence_url shapes: {unknown_shapes}"
        )
    return {
        "schema": raw["schema"],
        "waiting_label": waiting_label,
        "owner_login": owner_login.strip(),
        "activation_mention": activation_mention.strip(),
        "bind_to_activation_fields": bind_to_activation_fields,
        "case_id_re": case_id_re,
        "accepted_shapes": accepted_shapes,
        "allowed_outcomes": allowed_outcomes,
        "accepted_outcome": accepted_outcome,
    }


def _match_github_evidence_url(value: Any, accepted_shapes: Sequence[str]) -> str | None:
    if not isinstance(value, str):
        return None
    for shape in accepted_shapes:
        pat = GITHUB_EVIDENCE_URL_PATTERNS.get(shape)
        if pat is not None and pat.fullmatch(value):
            return shape
    return None


def _parse_github_comment_url(url: Any, *, expected_repo: str) -> dict[str, Any] | None:
    if not isinstance(url, str):
        return None
    m_issue = _GITHUB_ISSUE_COMMENT_URL_RE.fullmatch(url)
    if m_issue is not None:
        repo_name, target_type, num_s, cid_s = m_issue.groups()
        if repo_name != expected_repo:
            return None
        target_number = int(num_s)
        comment_id = int(cid_s)
        return {
            "kind": "issue_comment",
            "repo": repo_name,
            "target_type": target_type,
            "target_number": target_number,
            "comment_id": comment_id,
            "endpoint": f"repos/{repo_name}/issues/comments/{comment_id}",
            "timeline_comments_endpoint": f"repos/{repo_name}/issues/{target_number}/comments",
        }
    m_rev = _GITHUB_PULL_REVIEW_COMMENT_URL_RE.fullmatch(url)
    if m_rev is not None:
        repo_name, num_s, cid_s = m_rev.groups()
        if repo_name != expected_repo:
            return None
        target_number = int(num_s)
        comment_id = int(cid_s)
        return {
            "kind": "pull_review_comment",
            "repo": repo_name,
            "target_type": "pull",
            "target_number": target_number,
            "comment_id": comment_id,
            "endpoint": f"repos/{repo_name}/pulls/comments/{comment_id}",
            "timeline_comments_endpoint": f"repos/{repo_name}/issues/{target_number}/comments",
        }
    return None


def _strip_md_scalar(raw: str) -> str:
    val = raw.strip()
    changed = True
    while changed and len(val) >= 2:
        changed = False
        for left, right in (("**", "**"), ("__", "__"), ("`", "`"), ('"', '"'), ("'", "'"), ("<", ">")):
            if val.startswith(left) and val.endswith(right) and len(val) > len(left) + len(right):
                inner = val[len(left) : len(val) - len(right)]
                if left not in inner and right not in inner:
                    val = inner.strip()
                    changed = True
                    break
    return val


def _normalize_comment_field(key: str, raw_val: Any) -> Any:
    if key in ("merge_hold", "closure_hold"):
        if type(raw_val) is bool:
            return raw_val
        if isinstance(raw_val, str):
            low = _strip_md_scalar(raw_val).lower()
            if low == "true":
                return True
            if low == "false":
                return False
        return raw_val
    if isinstance(raw_val, str):
        return _strip_md_scalar(raw_val)
    return raw_val


def _parse_handoff_comment_body(
    body: Any,
    *,
    mention: str = "@laqieer",
) -> tuple[dict[str, Any], list[str]]:
    """Parse structured activation or completion fields from a GitHub comment body.

    Supports raw JSON objects, fenced ```json blocks, and Markdown/plain `key: value` lines.
    Ignores Markdown blockquotes (`> ...`) so quoted text cannot spoof fields, and rejects
    conflicting duplicate declarations of the same handoff field."""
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
            return
        parsed[key] = val

    stripped = body.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        try:
            obj = json.loads(stripped)
            if isinstance(obj, Mapping):
                for k, v in obj.items():
                    if isinstance(k, str):
                        _record(k, v)
        except ValueError:
            pass

    for m_json in _FENCED_JSON_RE.finditer(body):
        block = m_json.group(1).strip()
        if not (block.startswith("{") and block.endswith("}")):
            continue
        try:
            obj = json.loads(block)
        except ValueError:
            continue
        if isinstance(obj, Mapping) and any(k in _HANDOFF_COMMENT_KEYS for k in obj):
            for k, v in obj.items():
                if isinstance(k, str):
                    _record(k, v)

    in_fence = False
    non_blockquote_lines: list[str] = []
    for raw_line in body.splitlines():
        l_strip = raw_line.lstrip()
        if l_strip.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if l_strip.startswith(">"):
            continue
        non_blockquote_lines.append(raw_line)
        m_kv = _COMMENT_KV_RE.match(raw_line)
        if m_kv is not None:
            _record(m_kv.group(1), m_kv.group(2))

    non_blockquote_text = "\n".join(non_blockquote_lines)
    mention_pat = re.compile(rf"(?:^|[^A-Za-z0-9_-]){re.escape(mention)}(?=$|[^A-Za-z0-9_-])")
    mention_present = (
        parsed.get("mention") == mention
        or mention_pat.search(non_blockquote_text) is not None
    )
    parsed["_mention_present"] = mention_present
    return parsed, errors


def _parse_iso_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def _is_strict_int(value: Any) -> bool:
    return type(value) is int


def _validate_sha256(value: Any, *, field: str) -> str:
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise M13VerificationError(f"invalid SHA-256 for {field}: {value!r}")
    if _PLACEHOLDER_COMMIT_RE.fullmatch(value[:40]) and len(set(value)) == 1:
        raise M13VerificationError(f"fabricated repeated-character SHA-256 for {field}: {value!r}")
    return value


def _validate_commit_sha(value: Any, *, field: str) -> str:
    if not isinstance(value, str) or not _SHA1_RE.fullmatch(value):
        raise M13VerificationError(f"invalid 40-hex commit SHA for {field}: {value!r}")
    if _PLACEHOLDER_COMMIT_RE.fullmatch(value):
        raise M13VerificationError(f"fabricated placeholder commit SHA for {field}: {value!r}")
    return value


def _git_head_sha(repo_root: Path) -> str:
    cp = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if cp.returncode != 0:
        raise M13VerificationError(f"git rev-parse HEAD failed in {repo_root}: {cp.stderr.strip()}")
    return _validate_commit_sha(cp.stdout.strip(), field="HEAD")


# =============================================================================
# 1. Tracked-Artifact Guard & Release Manifest / Patch-Identity Verification
# =============================================================================
def check_m13_artifact_guard(
    repo_root: Path = REPO_ROOT,
    *,
    revision: str = "HEAD",
    guard_script_root: Path | None = None,
) -> dict[str, Any]:
    """Execute the repository's real scripts/artifact_guard.py --revision <rev> and fail closed
    on any restricted raw ROM, patch, ELF, save, or prohibited artifact finding."""
    repo_root = repo_root.resolve()
    script_root = (guard_script_root if guard_script_root is not None else REPO_ROOT).resolve()
    guard_script = script_root / "scripts/artifact_guard.py"
    if not guard_script.is_file():
        raise M13VerificationError(f"missing artifact guard script: {guard_script}")

    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    cp = subprocess.run(
        [sys.executable, str(guard_script), "--revision", revision],
        cwd=repo_root,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    findings = [line.strip() for line in cp.stdout.splitlines() if line.strip()]
    if cp.returncode != 0:
        detail = "; ".join(findings[:10]) or cp.stderr.strip() or f"exit {cp.returncode}"
        raise M13VerificationError(
            f"TEST-COPYRIGHT-PACKAGING: scripts/artifact_guard.py --revision {revision} "
            f"failed (exit {cp.returncode}): {detail}"
        )
    return {
        "status": "ok",
        "revision": revision,
        "exit_code": cp.returncode,
        "findings_count": len(findings),
    }


def verify_m13_release_manifest(
    manifest: Mapping[str, Any],
    *,
    base_bytes: bytes | None = None,
    patch_bytes: bytes | None = None,
    expected_target_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Validate an M12/patch-release manifest dict for exact SHA-256 format, non-empty artifact
    identities, save_compat_epoch == 256, contingency_required == False, honest non-bypassed
    manual boundary, and (when base_bytes & patch_bytes are provided) bit-for-bit BPS roundtrip."""
    if not isinstance(manifest, Mapping):
        raise M13VerificationError("release manifest must be a JSON object")

    if manifest.get("project") != "restoration-of-grado":
        raise M13VerificationError(f"manifest.project mismatch: {manifest.get('project')!r}")
    if manifest.get("profile") != "primary":
        raise M13VerificationError(f"manifest.profile must be 'primary', got {manifest.get('profile')!r}")
    if manifest.get("locales") != ["en", "ja", "zh-Hans"]:
        raise M13VerificationError(f"manifest.locales mismatch: {manifest.get('locales')!r}")
    if manifest.get("default_locale") != "en":
        raise M13VerificationError(f"manifest.default_locale mismatch: {manifest.get('default_locale')!r}")

    rom_size = manifest.get("rom_size_bytes")
    if not _is_strict_int(rom_size) or rom_size != PRIMARY_ROM_SIZE_BYTES:
        raise M13VerificationError(
            f"manifest.rom_size_bytes must equal {PRIMARY_ROM_SIZE_BYTES}, got {rom_size!r}"
        )

    epoch = manifest.get("save_compat_epoch")
    if not _is_strict_int(epoch) or epoch != SAVE_COMPAT_EPOCH:
        raise M13VerificationError(
            f"manifest.save_compat_epoch must equal {SAVE_COMPAT_EPOCH}, got {epoch!r}"
        )

    msg_count = manifest.get("msg_count")
    if not _is_strict_int(msg_count) or msg_count < MIN_PRIMARY_MSG_COUNT:
        raise M13VerificationError(
            f"manifest.msg_count must be >= {MIN_PRIMARY_MSG_COUNT}, got {msg_count!r}"
        )

    if manifest.get("contingency_required") is not False:
        raise M13VerificationError(
            f"manifest.contingency_required must be False, got {manifest.get('contingency_required')!r}"
        )

    patch_filename = manifest.get("patch_filename")
    if not isinstance(patch_filename, str) or not patch_filename.strip() or not patch_filename.endswith(".bps"):
        raise M13VerificationError(f"manifest.patch_filename invalid: {patch_filename!r}")
    if manifest.get("patch_producer") != bps_patch.IDENTITY:
        raise M13VerificationError(
            f"manifest.patch_producer must be {bps_patch.IDENTITY!r}, got {manifest.get('patch_producer')!r}"
        )
    patch_size = manifest.get("patch_size_bytes")
    if not _is_strict_int(patch_size) or patch_size <= 0:
        raise M13VerificationError(f"manifest.patch_size_bytes must be a positive int, got {patch_size!r}")

    patch_sha = _validate_sha256(manifest.get("patch_sha256"), field="manifest.patch_sha256")
    target_sha = _validate_sha256(manifest.get("target_rom_sha256"), field="manifest.target_rom_sha256")
    base_sha = _validate_sha256(manifest.get("base_rom_sha256"), field="manifest.base_rom_sha256")
    git_commit = _validate_commit_sha(manifest.get("git_commit"), field="manifest.git_commit")

    base_rec = manifest.get("base")
    if not isinstance(base_rec, Mapping):
        raise M13VerificationError("manifest.base record missing")
    if base_rec.get("sha256") != base_sha:
        raise M13VerificationError("manifest.base.sha256 disagrees with manifest.base_rom_sha256")
    _validate_commit_sha(base_rec.get("sha1"), field="manifest.base.sha1")
    if base_rec.get("size") != patch_release.BASE_ROM_SIZE:
        raise M13VerificationError(f"manifest.base.size mismatch: {base_rec.get('size')!r}")

    allowed_files = manifest.get("allowed_files")
    if not isinstance(allowed_files, list) or len(allowed_files) != 5 or patch_filename not in allowed_files:
        raise M13VerificationError(f"manifest.allowed_files invalid: {allowed_files!r}")
    for fname in allowed_files:
        if not isinstance(fname, str) or fname.lower().endswith((".gba", ".elf", ".sav", ".srm", ".bios")):
            raise M13VerificationError(f"manifest.allowed_files contains forbidden entry: {fname!r}")

    bm = manifest.get("beta_manual_criteria_status")
    _validate_manual_testing_boundary(bm, label="manifest.beta_manual_criteria_status")

    roundtrip_verified = False
    embedded_build_commit: str | None = None
    reconstructed_metadata: dict[str, Any] | None = None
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
            raise M13VerificationError(
                f"reconstructed ROM size {len(reconstructed)} != {PRIMARY_ROM_SIZE_BYTES}"
            )
        actual_target_sha = patch_release.sha256(reconstructed)
        if actual_target_sha != target_sha:
            raise M13VerificationError(
                f"reconstructed ROM SHA-256 {actual_target_sha} != manifest.target_rom_sha256 {target_sha}"
            )
        if expected_target_bytes is not None and reconstructed != expected_target_bytes:
            raise M13VerificationError("reconstructed ROM bytes differ from expected_target_bytes")
        try:
            emb = vrh.parse_expansion_metadata(reconstructed)
        except vrh.ExpansionMetadataError as err:
            raise M13VerificationError(f"reconstructed ROM embedded metadata invalid: {err}") from err
        reconstructed_metadata = _normalize_embedded_metadata(emb)
        manifest_embedded = manifest.get("embedded_metadata")
        if not isinstance(manifest_embedded, Mapping) or dict(manifest_embedded) != reconstructed_metadata:
            raise M13VerificationError(
                "manifest.embedded_metadata missing or disagrees with reconstructed ROM embedded metadata"
            )
        embedded_build_commit = reconstructed_metadata.get("build_commit")
        if embedded_build_commit != git_commit:
            raise M13VerificationError(
                f"reconstructed ROM embedded build_commit={embedded_build_commit!r} "
                f"disagrees with manifest.git_commit={git_commit!r}"
            )
        roundtrip_verified = True

    return {
        "status": "ok",
        "profile": "primary",
        "save_compat_epoch": epoch,
        "msg_count": msg_count,
        "contingency_required": False,
        "patch_filename": patch_filename,
        "patch_size_bytes": patch_size,
        "patch_sha256": patch_sha,
        "target_rom_sha256": target_sha,
        "base_rom_sha256": base_sha,
        "git_commit": git_commit,
        "embedded_build_commit": embedded_build_commit,
        "roundtrip_byte_exact": roundtrip_verified,
    }


def _resolve_package_base_contract(
    base_bytes: bytes,
    m12: Any,
    *,
    explicit_contract: patch_release.BaseContract | None = None,
) -> tuple[patch_release.BaseContract, bool]:
    """Return (BaseContract, is_production_fe8u_rev0_base) for package verification."""
    prod_contract = patch_release.FE8U_REV0
    if explicit_contract is not None:
        return explicit_contract, explicit_contract == prod_contract
    base_sha = patch_release.sha256(base_bytes)
    if base_sha == prod_contract.sha256:
        return prod_contract, True
    syn_base, syn_contract = m12.make_synthetic_fe8u_base()
    if base_sha == syn_contract.sha256 and base_bytes == syn_base:
        return syn_contract, False
    return prod_contract, False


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
    """Verify release manifest, full M12 RC package directory audit + BPS roundtrip,
    authoritative expected-target-ROM binding, and tracked artifact_guard on revision.

    When --package-dir is supplied, --base-rom is strictly required and verification
    delegates directly to M12's verify_m12_rc_package (full 5-file allowlist, NOTICES.md,
    README.md, SHA256SUMS.txt, content/magic/secret scans, BPS roundtrip, embedded
    ExpansionMetadata & build_commit == git_commit binding, plus exact bytewise equality
    against --expected-target-rom / expected_target_bytes when provided) AND checks
    authoritative primary/release/aapcs ExpansionMetadata against config.mk/project.mk.

    Explicitly tracks package_qualification_mode ('production_package',
    'synthetic_fixture', 'metadata_only', 'none'), expected_target_bound, and
    release_qualified so synthetic fixtures, metadata-only checks, unstaged checks, and
    production packages omitting --expected-target-rom never masquerade as a qualified
    exact-master production release."""
    repo_root = repo_root.resolve()
    if package_dir is not None and manifest_path is not None:
        raise M13VerificationError("cannot specify both --package-dir and --manifest")
    if expected_target_rom_path is not None and expected_target_bytes is not None:
        raise M13VerificationError(
            "cannot specify both expected_target_rom_path and expected_target_bytes"
        )

    resolved_expected_target_bytes: bytes | None = None
    if expected_target_rom_path is not None:
        target_p = Path(expected_target_rom_path)
        if target_p.is_symlink() or not target_p.is_file():
            raise M13VerificationError(
                f"TEST-COPYRIGHT-PACKAGING: --expected-target-rom must be an existing regular file: "
                f"{expected_target_rom_path}"
            )
        resolved_expected_target_bytes = target_p.read_bytes()
    elif expected_target_bytes is not None:
        resolved_expected_target_bytes = bytes(expected_target_bytes)

    art_guard = check_m13_artifact_guard(repo_root, revision=revision)

    if package_dir is not None:
        if base_rom_path is None:
            raise M13VerificationError(
                "TEST-COPYRIGHT-PACKAGING: --base-rom is required when verifying --package-dir"
            )
        base_p = Path(base_rom_path)
        if base_p.is_symlink() or not base_p.is_file():
            raise M13VerificationError(
                f"TEST-COPYRIGHT-PACKAGING: --base-rom must be an existing regular file: {base_rom_path}"
            )
        base_bytes = base_p.read_bytes()
        if resolved_expected_target_bytes is not None and len(resolved_expected_target_bytes) != PRIMARY_ROM_SIZE_BYTES:
            raise M13VerificationError(
                f"TEST-COPYRIGHT-PACKAGING: --expected-target-rom size "
                f"{len(resolved_expected_target_bytes)} != {PRIMARY_ROM_SIZE_BYTES}"
            )
        m12 = _load_m12_verifier(repo_root)
        contract, is_production_base = _resolve_package_base_contract(
            base_bytes, m12, explicit_contract=base_contract
        )
        try:
            manifest, reconstructed = m12.verify_m12_rc_package(
                base_bytes,
                Path(package_dir),
                repo_root=repo_root,
                contract=contract,
                expected_target_bytes=resolved_expected_target_bytes,
            )
        except m12.M12VerificationError as err:
            raise M13VerificationError(str(err)) from err

        primary_ident = load_identity(
            repo_root / "config.mk",
            config_preset="release",
            abi="aapcs",
            rom_size=None,
            repo_root=repo_root,
            project="restoration-of-grado",
            project_profile="primary",
        ).to_dict()
        primary_ident.pop("build_commit", None)
        try:
            vrh.verify_expansion_metadata(reconstructed, primary_ident)
        except vrh.ExpansionMetadataError as err:
            raise M13VerificationError(
                f"TEST-COPYRIGHT-PACKAGING: reconstructed ROM failed authoritative primary/release/aapcs "
                f"ExpansionMetadata check: {err}"
            ) from err

        reconstructed_metadata = _normalize_embedded_metadata(
            vrh.parse_expansion_metadata(reconstructed)
        )
        verified = verify_m13_release_manifest(manifest)
        verified["roundtrip_byte_exact"] = True
        verified["embedded_build_commit"] = reconstructed_metadata["build_commit"]

        is_synthetic_target = _is_synthetic_target_rom(reconstructed)
        is_production_pkg = (
            is_production_base
            and manifest.get("base_mode") == "fe8u-rev0"
            and not is_synthetic_target
        )
        expected_target_bound = resolved_expected_target_bytes is not None
        expected_target_sha256 = (
            patch_release.sha256(resolved_expected_target_bytes) if expected_target_bound else None
        )
        expected_target_build_commit = (
            reconstructed_metadata["build_commit"] if expected_target_bound else None
        )
        release_qualified = is_production_pkg and expected_target_bound
        if release_qualified:
            qualification_status = "qualified"
        elif is_production_pkg and not expected_target_bound:
            qualification_status = "pending_qualified_target_binding"
        else:
            qualification_status = "non_release"
        pkg_qual_mode = "production_package" if is_production_pkg else "synthetic_fixture"
        return {
            "status": "ok",
            "contract": "TEST-COPYRIGHT-PACKAGING",
            "source_mode": "staged-package-dir",
            "package_qualification_mode": pkg_qual_mode,
            "qualification_status": qualification_status,
            "production_base_verified": is_production_base,
            "expected_target_bound": expected_target_bound,
            "expected_target_sha256": expected_target_sha256,
            "expected_target_build_commit": expected_target_build_commit,
            "release_qualified": release_qualified,
            "m12_package_audit_passed": True,
            "manifest_verification": verified,
            "reconstructed_metadata": reconstructed_metadata,
            "artifact_guard": art_guard,
        }

    if resolved_expected_target_bytes is not None:
        raise M13VerificationError(
            "TEST-COPYRIGHT-PACKAGING: --expected-target-rom requires --package-dir for full BPS reconstruction binding"
        )

    if manifest_path is not None:
        m_path = manifest_path.resolve()
        if not m_path.is_file():
            raise M13VerificationError(f"missing release manifest: {m_path}")
        try:
            manifest = json.loads(m_path.read_text(encoding="utf-8"))
        except ValueError as err:
            raise M13VerificationError(f"malformed release manifest {m_path}: {err}") from err
        verified = verify_m13_release_manifest(manifest)
        return {
            "status": "ok",
            "contract": "TEST-COPYRIGHT-PACKAGING",
            "source_mode": "manifest-json",
            "package_qualification_mode": "metadata_only",
            "qualification_status": "non_release",
            "production_base_verified": False,
            "expected_target_bound": False,
            "expected_target_sha256": None,
            "expected_target_build_commit": None,
            "release_qualified": False,
            "m12_package_audit_passed": False,
            "manifest_verification": verified,
            "artifact_guard": art_guard,
        }

    # Live staging & roundtrip via M12's real BPS/patch_release pipeline in a build-local scratch dir.
    # Because no published --package-dir is being audited, this path is explicitly non-release.
    m12 = _load_m12_verifier(repo_root)
    p_rom = repo_root / m12.PRIMARY_ROM_REL
    commit = _git_head_sha(repo_root)
    using_real_rom = p_rom.is_file()
    if using_real_rom:
        target_bytes = p_rom.read_bytes()
        source_mode = "live-built-primary-rom"
    else:
        if not allow_synthetic_if_unbuilt:
            raise M13VerificationError(f"missing built primary ROM: {p_rom}")
        target_bytes = m12._make_synthetic_primary_target(repo_root, commit)
        source_mode = "live-synthetic-primary-fixture"

    if base_rom_path is not None:
        base_p = Path(base_rom_path)
        if base_p.is_symlink() or not base_p.is_file():
            raise M13VerificationError(
                f"TEST-COPYRIGHT-PACKAGING: --base-rom must be an existing regular file: {base_rom_path}"
            )
        base_bytes = base_p.read_bytes()
        contract, is_production_base = _resolve_package_base_contract(
            base_bytes, m12, explicit_contract=base_contract
        )
        base_mode = "fe8u-rev0" if is_production_base else "synthetic-16m-ci-control"
    else:
        base_bytes, contract = m12.make_synthetic_fe8u_base()
        is_production_base = False
        base_mode = "synthetic-16m-ci-control"

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grado_m13_manifest_", dir=build_dir) as td_str:
        pkg_dir = Path(td_str) / "rc-package"
        try:
            manifest = m12.stage_m12_rc_package(
                base_bytes,
                target_bytes,
                pkg_dir,
                repo_root=repo_root,
                contract=contract,
                base_mode=base_mode,
                commit=commit,
            )
        except m12.M12VerificationError as err:
            raise M13VerificationError(str(err)) from err
        patch_bytes = (pkg_dir / manifest["patch_filename"]).read_bytes()
        verified = verify_m13_release_manifest(
            manifest,
            base_bytes=base_bytes,
            patch_bytes=patch_bytes,
            expected_target_bytes=target_bytes,
        )

    pkg_qual_mode = (
        "none"
        if (using_real_rom and is_production_base and not _is_synthetic_target_rom(target_bytes))
        else "synthetic_fixture"
    )
    return {
        "status": "ok",
        "contract": "TEST-COPYRIGHT-PACKAGING",
        "source_mode": source_mode,
        "using_real_built_primary_rom": using_real_rom,
        "package_qualification_mode": pkg_qual_mode,
        "qualification_status": "non_release",
        "production_base_verified": is_production_base,
        "expected_target_bound": False,
        "expected_target_sha256": None,
        "expected_target_build_commit": None,
        "release_qualified": False,
        "m12_package_audit_passed": True,
        "manifest_verification": verified,
        "artifact_guard": art_guard,
    }


# =============================================================================
# 2. Player / Source-Build / Notices / Registry Structural Verification
# =============================================================================
def check_m13_release_docs_and_registry(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Validate parsed docs/test-cases/registry.json (complete M0A..M13 Grado sequence),
    parsed docs/documentation-inventory.md, all 5 Grado profiles via expansion_config.py,
    real font & portrait manifests, and NOTICES.md / m13/README.md structural & non-fabrication
    invariants."""
    repo_root = repo_root.resolve()

    # 1. Real scripts/check_docs.py parsed test-case registry validation
    reg_findings = check_docs.check_test_case_registry(str(repo_root))
    if reg_findings:
        raise M13VerificationError(
            f"docs/test-cases/registry.json failed check_docs validation: {reg_findings[0]}"
        )

    reg_data = json.loads((repo_root / REGISTRY_REL).read_text(encoding="utf-8"))
    expected_fids = reg_data.get("coverage", {}).get("expected_feature_ids", [])
    if M13_FEATURE_ID not in expected_fids:
        raise M13VerificationError(
            f"{M13_FEATURE_ID!r} missing from coverage.expected_feature_ids in {REGISTRY_REL}"
        )

    features_by_id = {f["id"]: f for f in reg_data.get("features", [])}
    if M13_FEATURE_ID not in features_by_id:
        raise M13VerificationError(f"{M13_FEATURE_ID!r} missing from features in {REGISTRY_REL}")
    m13_feat = features_by_id[M13_FEATURE_ID]
    if m13_feat.get("reference") != M13_DOC_REL.as_posix() or M13_CASE_ID not in m13_feat.get("required_cases", []):
        raise M13VerificationError(f"malformed {M13_FEATURE_ID} feature entry: {m13_feat}")

    cases_by_id = {c["id"]: c for c in reg_data.get("cases", [])}
    missing_cases = [cid for cid in EXPECTED_GRADO_CASE_SEQUENCE if cid not in cases_by_id]
    if missing_cases:
        raise M13VerificationError(f"missing Grado milestone cases in registry.json: {missing_cases}")

    for cid in EXPECTED_GRADO_CASE_SEQUENCE:
        case = cases_by_id[cid]
        doc_path = repo_root / case["document"]
        if not doc_path.is_file():
            raise M13VerificationError(f"case {cid} points to missing document {case['document']}")

    m13_case = cases_by_id[M13_CASE_ID]
    if m13_case.get("document") != M13_DOC_REL.as_posix():
        raise M13VerificationError(f"{M13_CASE_ID} document mismatch: {m13_case.get('document')!r}")

    # Verify M13 case anchor resolves against real heading slugs of m13/README.md
    m13_text = (repo_root / M13_DOC_REL).read_text(encoding="utf-8")
    m13_stripped = check_docs.strip_fenced_blocks(m13_text)
    m13_slugs = check_docs.compute_heading_slugs(m13_stripped)
    if m13_case.get("anchor") not in m13_slugs:
        raise M13VerificationError(
            f"{M13_CASE_ID} anchor {m13_case.get('anchor')!r} not found in {M13_DOC_REL} headings"
        )

    # 2. Real parsed docs/documentation-inventory.md check
    inv_entries, inv_errors = check_docs.parse_inventory(str(repo_root))
    if inv_errors:
        raise M13VerificationError(f"documentation-inventory.md parse errors: {inv_errors}")
    missing_docs = [p for p in EXPECTED_GRADO_DOC_PATHS if p not in inv_entries]
    if missing_docs:
        raise M13VerificationError(f"Grado docs missing from documentation-inventory.md: {missing_docs}")
    non_current = [p for p in EXPECTED_GRADO_DOC_PATHS if inv_entries[p].status != "current"]
    if non_current:
        raise M13VerificationError(f"Grado docs with non-current status in inventory: {non_current}")

    # 3. Real 5-profile configuration resolution via scripts/modernize/expansion_config.py
    resolved_profiles: dict[str, dict[str, Any]] = {}
    for prof, expected in SUPPORTED_PROFILE_CONTRACTS.items():
        ident = load_identity(
            repo_root / "config.mk",
            config_preset="release",
            abi="aapcs",
            rom_size=None,
            repo_root=repo_root,
            project="restoration-of-grado",
            project_profile=prof,
        ).to_dict()
        for key, exp_val in expected.items():
            if ident.get(key) != exp_val:
                raise M13VerificationError(
                    f"profile {prof} contract mismatch for {key}: got {ident.get(key)!r}, expected {exp_val!r}"
                )
        fp = ident.get("config_fingerprint")
        if not isinstance(fp, str) or len(fp) != 16:
            raise M13VerificationError(f"profile {prof} missing 16-char config_fingerprint")
        resolved_profiles[prof] = {
            "rom_size_bytes": ident["rom_size_bytes"],
            "enabled_locales": ident["enabled_locales"],
            "default_locale_id": ident["default_locale_id"],
            "save_compat_epoch": ident["save_compat_epoch"],
            "config_fingerprint": fp,
        }

    # 4. Real parsed font & portrait provenance manifests
    font_manifest = json.loads((repo_root / FONT_MANIFEST_REL).read_text(encoding="utf-8"))
    font_assets = font_manifest.get("assets", {})
    total_glyphs = 0
    total_fehrr = 0
    total_fallback = 0
    for slot in ("ja.system", "ja.talk", "zh-Hans.system", "zh-Hans.talk"):
        entry = font_assets.get(slot)
        if not isinstance(entry, dict):
            raise M13VerificationError(f"missing font slot {slot!r} in {FONT_MANIFEST_REL}")
        gc = entry["glyph_count"]
        sp = entry["source_priority"]
        if sp["fehrr_glyph_count"] + sp["febuilder_fallback_glyph_count"] != gc:
            raise M13VerificationError(f"font slot {slot!r} source_priority counts do not sum to {gc}")
        total_glyphs += gc
        total_fehrr += sp["fehrr_glyph_count"]
        total_fallback += sp["febuilder_fallback_glyph_count"]
    aligned_font_bytes = font_manifest.get("rom_budget", {}).get("total_aligned_bytes")
    if not _is_strict_int(aligned_font_bytes) or aligned_font_bytes <= 0:
        raise M13VerificationError(f"invalid total_aligned_bytes in {FONT_MANIFEST_REL}")

    asset_manifest = json.loads((repo_root / ASSET_MANIFEST_REL).read_text(encoding="utf-8"))
    portrait_assets = {
        a["id"]: a
        for a in asset_manifest.get("assets", [])
        if isinstance(a, dict) and a.get("kind") == "formatted-portrait-package"
    }
    generated_portraits = 0
    aliased_portraits = 0
    for pid, asset in portrait_assets.items():
        meta_rel = next((s for s in asset.get("sources", []) if s.endswith("metadata.json")), None)
        if meta_rel is None or not (repo_root / meta_rel).is_file():
            raise M13VerificationError(f"portrait {pid} missing metadata.json")
        md = json.loads((repo_root / meta_rel).read_text(encoding="utf-8"))
        mode = md.get("alias", {}).get("mode", "generated")
        if mode == "existing-components":
            aliased_portraits += 1
        elif mode == "generated":
            generated_portraits += 1
        else:
            raise M13VerificationError(f"unexpected portrait alias mode {mode!r} for {pid}")

    for pid, char_code in REQUIRED_EARLY_ORIGINAL_PORTRAITS:
        if pid not in portrait_assets:
            raise M13VerificationError(f"missing required #325 portrait {pid} in {ASSET_MANIFEST_REL}")
        origin = portrait_assets[pid].get("provenance", {}).get("origin", "")
        if "#534" not in origin or char_code not in origin:
            raise M13VerificationError(f"portrait {pid} provenance missing #534/{char_code} attribution")

    # 5. Structural & honesty checks on NOTICES.md and m13/README.md
    notices_text = (repo_root / NOTICES_REL).read_text(encoding="utf-8")
    notices_stripped = check_docs.strip_fenced_blocks(notices_text)
    notices_slugs = check_docs.compute_heading_slugs(notices_stripped)
    if len(notices_slugs) < 5:
        raise M13VerificationError(f"{NOTICES_REL} missing required notice sections (found {len(notices_slugs)})")

    for doc_label, raw_text in ((NOTICES_REL.as_posix(), notices_text), (M13_DOC_REL.as_posix(), m13_text)):
        for rule_name, pat in _FABRICATED_POST_MERGE_DOC_PATTERNS:
            if pat.search(raw_text):
                raise M13VerificationError(
                    f"pre-merge doc {doc_label} contains fabricated post-merge value ({rule_name})"
                )

    # Confirm NOTICES.md and m13/README.md both reflect the exact manifest glyph total and #325/#534 portraits
    formatted_glyphs = f"{total_glyphs:,}"
    for doc_label, raw_text in ((NOTICES_REL.as_posix(), notices_text), (M13_DOC_REL.as_posix(), m13_text)):
        if formatted_glyphs not in raw_text:
            raise M13VerificationError(
                f"{doc_label} glyph count drifted from {FONT_MANIFEST_REL} (expected {formatted_glyphs})"
            )
        for _, char_code in REQUIRED_EARLY_ORIGINAL_PORTRAITS:
            if char_code not in raw_text:
                raise M13VerificationError(f"{doc_label} missing #325 portrait attribution for {char_code}")
        for required_ref in ("FEHRR", "FEBuilderGBA", "Noto CJK", "#534", "waiting-for-manual-testing"):
            if required_ref not in raw_text:
                raise M13VerificationError(f"{doc_label} missing required provenance/boundary reference {required_ref!r}")

    for prof in SUPPORTED_PROFILE_CONTRACTS:
        if prof not in m13_text:
            raise M13VerificationError(f"{M13_DOC_REL} missing supported profile {prof!r}")

    return {
        "status": "ok",
        "registry_cases_verified": len(EXPECTED_GRADO_CASE_SEQUENCE),
        "inventory_docs_verified": len(EXPECTED_GRADO_DOC_PATHS),
        "profiles_verified": resolved_profiles,
        "font_provenance": {
            "total_glyphs": total_glyphs,
            "fehrr_glyphs": total_fehrr,
            "febuilder_fallback_glyphs": total_fallback,
            "total_aligned_bytes": aligned_font_bytes,
        },
        "portrait_provenance": {
            "total_packages": len(portrait_assets),
            "generated_original_packages": generated_portraits,
            "existing_components_aliases": aliased_portraits,
            "early_325_portraits": [c for _, c in REQUIRED_EARLY_ORIGINAL_PORTRAITS],
        },
        "m13_doc_headings": len(m13_slugs),
        "notices_headings": len(notices_slugs),
    }


# =============================================================================
# 3. Completed-Worktree Cleanup Planner Integration (Strictly Read-Only)
# =============================================================================
def _reject_fabricated_freed_bytes(obj: Any, *, path_label: str) -> None:
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            if isinstance(key, str) and key.lower() in FORBIDDEN_FREED_BYTE_KEYS:
                raise M13VerificationError(
                    f"fabricated freed-byte field {key!r} is forbidden in {path_label}"
                )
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
    """Validate a scripts/workflow_pilot/worktree_cleanup.py report:
      - Enforces dry-run mode unless allow_apply_mode=True.
      - Rejects any fabricated freed-byte keys anywhere in the payload.
      - Validates exact decision/reasons/allocated_bytes schema on every row.
      - Fails closed if any active, dirty, or ambiguous worktree is marked 'eligible' or 'removed'."""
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

    protected_set = {
        str(Path(p).resolve())
        for p in (*active_paths, *dirty_or_ambiguous_paths)
    }

    retained_count = 0
    eligible_count = 0
    removed_count = 0
    unapplied_eligible_paths: list[str] = []
    observed_paths: set[str] = set()
    # Exact scripts/workflow_pilot/worktree_cleanup.py vocabulary:
    # dry-run emits only {"retained", "eligible"}; apply revalidates every eligible
    # row into either "removed" or "retained" (never leaving "eligible").
    allowed_decisions = {"retained", "removed"} if mode == "apply" else {"retained", "eligible"}

    for idx, row in enumerate(results):
        if not isinstance(row, Mapping):
            raise M13VerificationError(f"worktree cleanup results[{idx}] must be an object")
        wpath = row.get("path")
        if not isinstance(wpath, str) or not wpath or not Path(wpath).is_absolute():
            raise M13VerificationError(f"worktree cleanup results[{idx}] has non-absolute path: {wpath!r}")
        if wpath in observed_paths:
            raise M13VerificationError(f"duplicate worktree path in cleanup plan: {wpath}")
        observed_paths.add(wpath)

        decision = row.get("decision")
        if decision not in allowed_decisions:
            raise M13VerificationError(
                f"worktree cleanup results[{idx}] ({wpath}) has disallowed decision {decision!r} in mode {mode!r}"
            )

        reasons = row.get("reasons")
        if not isinstance(reasons, list) or not all(isinstance(r, str) and r.strip() for r in reasons):
            raise M13VerificationError(f"worktree cleanup results[{idx}] ({wpath}) has malformed reasons: {reasons!r}")

        alloc = row.get("allocated_bytes")
        if alloc is not None and (not _is_strict_int(alloc) or alloc < 0):
            raise M13VerificationError(
                f"worktree cleanup results[{idx}] ({wpath}) has invalid allocated_bytes: {alloc!r}"
            )

        canon = str(Path(wpath).resolve()) if Path(wpath).exists() else wpath
        if canon in protected_set or wpath in protected_set:
            if decision != "retained":
                raise M13VerificationError(
                    f"protected active/dirty/ambiguous worktree {wpath} was marked {decision!r} instead of 'retained'"
                )

        if decision == "retained":
            if not reasons:
                raise M13VerificationError(f"retained worktree {wpath} missing non-empty retention reasons")
            retained_count += 1
        elif decision == "eligible":
            if not _is_strict_int(alloc) or alloc < 0:
                raise M13VerificationError(f"eligible worktree {wpath} missing observed non-negative allocated_bytes")
            eligible_count += 1
            unapplied_eligible_paths.append(wpath)
        else:
            if not _is_strict_int(alloc) or alloc < 0:
                raise M13VerificationError(f"removed worktree {wpath} missing observed non-negative allocated_bytes")
            removed_count += 1

    return {
        "status": "ok",
        "mode": mode,
        "repository": report.get("repository"),
        "total_assessed": len(results),
        "retained_count": retained_count,
        "eligible_count": eligible_count,
        "removed_count": removed_count,
        "unapplied_eligible_paths": unapplied_eligible_paths,
        "fabricated_freed_bytes_present": False,
        "results": [
            {
                "path": r["path"],
                "decision": r["decision"],
                "reasons": list(r["reasons"]),
                "allocated_bytes": r["allocated_bytes"],
            }
            for r in results
        ],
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
    """Run scripts/workflow_pilot/worktree_cleanup.py strictly in read-only planning mode
    (apply=False) and validate every safety/schema invariant."""
    repo_root = repo_root.resolve()
    preserve_paths: list[Path] = [repo_root]
    for item in preserve:
        p = Path(item).resolve()
        if p not in preserve_paths:
            preserve_paths.append(p)

    try:
        repo = worktree_cleanup.Repository(repo_root, preserve_paths)
        all_inventory = worktree_cleanup.inventory(repo.root)
        if targets is not None:
            selected_targets = [str(Path(t).resolve()) for t in targets]
        elif all_registered:
            selected_targets = []
        else:
            # Default bounded check inspects the active worktree (plus master worktree if registered)
            # so local/CI runs remain fast and deterministic without querying 100+ historical PRs.
            selected_targets = [str(repo.root)]
            for wpath, wrec in all_inventory.items():
                if wrec.get("branch") == "refs/heads/master" and wpath not in selected_targets:
                    selected_targets.append(wpath)
        api = github_adapter if github_adapter is not None else worktree_cleanup.GitHub(repo.root)
        raw_report = worktree_cleanup.cleanup(repo, api, targets=selected_targets, apply=False)
    except (worktree_cleanup.Retain, OSError) as err:
        raise M13VerificationError(f"worktree_cleanup read-only planner failed: {err}") from err

    active_list = list(preserve_paths)
    for wpath, wrec in all_inventory.items():
        if wrec.get("branch") == "refs/heads/master":
            active_list.append(Path(wpath))

    validated = validate_worktree_cleanup_plan(
        raw_report,
        active_paths=active_list,
        dirty_or_ambiguous_paths=dirty_or_ambiguous_paths,
        allow_apply_mode=False,
    )
    validated["registered_worktree_count"] = len(all_inventory)
    return validated


# =============================================================================
# 4. Manual Handoff, Authoritative Delivery & Completion-Evidence Validator
# =============================================================================
def _validate_manual_testing_boundary(boundary: Any, *, label: str) -> None:
    """Validate structural honesty invariants on a manual_testing_boundary object.
    Fails closed (raises M13VerificationError) on any attempt to bypass manual criteria
    or falsely claim agent physical-hardware or human native-speaker LQA verification."""
    if not isinstance(boundary, Mapping):
        raise M13VerificationError(f"{label} must be an object")
    if boundary.get("bypassed") is not False:
        raise M13VerificationError(
            f"{label}.bypassed must be False (manual GBA hardware/UX criteria cannot be bypassed)"
        )
    if boundary.get("physical_hardware_verified_by_agent") is not False:
        raise M13VerificationError(f"{label}.physical_hardware_verified_by_agent must be False")
    if boundary.get("human_native_lqa_claimed") is not False:
        raise M13VerificationError(f"{label}.human_native_lqa_claimed must be False")
    recorded = boundary.get("recorded_by_owner")
    if type(recorded) is not bool:
        raise M13VerificationError(f"{label}.recorded_by_owner must be a boolean")
    if boundary.get("handoff_schema") != MANUAL_HANDOFF_CONTRACT_REL.as_posix():
        raise M13VerificationError(f"{label}.handoff_schema mismatch: {boundary.get('handoff_schema')!r}")
    open_criteria = boundary.get("open_manual_criteria")
    if not recorded:
        if (
            not isinstance(open_criteria, list)
            or len(open_criteria) < 2
            or not all(isinstance(item, str) and item.strip() for item in open_criteria)
        ):
            raise M13VerificationError(
                f"{label}.open_manual_criteria must explicitly list open hardware and human visual/audio/UX criteria"
            )
    criteria = boundary.get("criteria")
    if criteria is not None:
        if not isinstance(criteria, Mapping):
            raise M13VerificationError(f"{label}.criteria must be an object when provided")
        for cname, centry in criteria.items():
            if not isinstance(centry, Mapping):
                raise M13VerificationError(f"{label}.criteria.{cname} must be an object")
            if centry.get("bypassed") is True:
                raise M13VerificationError(
                    f"{label}.criteria.{cname}.bypassed must be False (manual criteria cannot be bypassed)"
                )


def _validate_activation_candidate(
    act: Any,
    *,
    comp_id: int,
    comp_target: int,
    comp_ts: datetime | None,
    comp_fields: Mapping[str, Any],
    master_commit: str,
    contract: Mapping[str, Any],
) -> tuple[bool, list[str]]:
    """Return (is_activation_shaped, mismatch_reasons) for a candidate observed activation comment.
    Empty mismatch_reasons means the candidate fully binds the completion comment."""
    if not isinstance(act, Mapping):
        return False, ["activation comment record is malformed"]
    act_id = act.get("id")
    if not _is_strict_int(act_id) or act_id <= 0:
        return False, ["activation comment missing positive integer id"]
    if act_id == comp_id:
        return False, ["activation comment cannot be the same comment as completion comment"]
    act_target = act.get("target_number")
    if act_target != comp_target:
        return False, [
            f"activation comment target issue/PR #{act_target!r} != completion target #{comp_target}"
        ]

    act_fields, act_parse_errors = _parse_handoff_comment_body(
        act.get("body"), mention=contract["activation_mention"]
    )
    is_activation_shaped = (
        act_fields.get("_mention_present") is True
        and act_fields.get("merge_hold") is True
        and act_fields.get("closure_hold") is True
    )
    reasons: list[str] = []
    if act_parse_errors:
        reasons.extend(f"activation comment parse error: {e}" for e in act_parse_errors)
    if act_fields.get("_mention_present") is not True:
        reasons.append(f"activation comment missing required mention {contract['activation_mention']!r}")
    if act_fields.get("merge_hold") is not True:
        reasons.append("activation comment missing merge_hold=true")
    if act_fields.get("closure_hold") is not True:
        reasons.append("activation comment missing closure_hold=true")

    act_ts = _parse_iso_timestamp(act.get("created_at"))
    if act_ts is not None and comp_ts is not None and act_ts > comp_ts:
        reasons.append("activation comment post-dates completion comment")

    for bind_field in contract["bind_to_activation_fields"]:
        act_val = act_fields.get(bind_field)
        comp_val = comp_fields.get(bind_field)
        if not isinstance(act_val, str) or not act_val.strip():
            reasons.append(f"activation comment missing required binding field {bind_field!r}")
            continue
        if bind_field == "case_id" and contract["case_id_re"].fullmatch(act_val) is None:
            reasons.append(f"activation comment case_id={act_val!r} does not match contract pattern")
        if bind_field == "commit" and (
            not _SHA1_RE.fullmatch(act_val) or _PLACEHOLDER_COMMIT_RE.fullmatch(act_val)
        ):
            reasons.append(f"activation comment commit={act_val!r} is not a valid 40-hex commit SHA")
        if act_val != comp_val:
            reasons.append(
                f"activation comment {bind_field}={act_val!r} mismatches completion {bind_field}={comp_val!r}"
            )
        if bind_field == "commit" and act_val != master_commit:
            reasons.append(
                f"activation comment commit={act_val!r} mismatches master_commit={master_commit!r}"
            )

    return is_activation_shaped, reasons


def _evaluate_manual_handoff(
    boundary: Mapping[str, Any],
    *,
    master_commit: str | None,
    repo_root: Path = REPO_ROOT,
    label: str = "manual_testing_boundary",
    authoritative_observations: Mapping[str, Any] | None = None,
    require_authoritative: bool = False,
) -> dict[str, Any]:
    """Evaluate manual_testing_boundary against .github/manual-testing-handoff.json for every
    required criterion (physical_gba_hardware and human_visual_audio_ux).

    Honesty violations (bypassed=True, false agent hardware/human-LQA claims) raise
    M13VerificationError. Schema checks validate caller-supplied fields, but manual_handoff
    NEVER reports verified=True without authoritative GitHub observation of BOTH:
      1. an existing owner-authored (laqieer) completion comment containing parsed case_id,
         commit == master_commit, outcome == 'accepted', and nonblank actual_result; AND
      2. a distinct matching activation comment on the same issue/PR bound on
         bind_to_activation_fields (case_id, commit == master_commit)."""
    _validate_manual_testing_boundary(boundary, label=label)
    contract = _load_manual_handoff_contract(repo_root)

    waiting_label = boundary.get("waiting_label")
    if waiting_label is not None and waiting_label != contract["waiting_label"]:
        raise M13VerificationError(
            f"{label}.waiting_label={waiting_label!r} does not match {MANUAL_HANDOFF_CONTRACT_REL} "
            f"({contract['waiting_label']!r})"
        )

    schema_blockers: list[str] = []
    auth_blockers: list[str] = []
    criteria_summary: dict[str, dict[str, Any]] = {}
    top_recorded = boundary["recorded_by_owner"]
    if not top_recorded:
        schema_blockers.append(
            "recorded_by_owner is False (manual hardware and visual/audio/UX handoff still open)"
        )

    criteria_map = boundary.get("criteria")
    comment_shapes = ("repository_issue_comment", "repository_pull_comment", "repository_pull_review")
    if not isinstance(criteria_map, Mapping):
        for crit_name in REQUIRED_MANUAL_CRITERIA:
            criteria_summary[crit_name] = {
                "schema_valid": False,
                "authoritatively_verified": False,
                "verified": False,
                "recorded_by_owner": False,
                "outcome": None,
                "evidence_url_shape": None,
                "blockers": ["missing criterion entry in manual_testing_boundary.criteria"],
            }
            schema_blockers.append(f"{crit_name}: missing criterion entry in manual_testing_boundary.criteria")
    else:
        for crit_name in REQUIRED_MANUAL_CRITERIA:
            entry = criteria_map.get(crit_name)
            if not isinstance(entry, Mapping):
                criteria_summary[crit_name] = {
                    "schema_valid": False,
                    "authoritatively_verified": False,
                    "verified": False,
                    "recorded_by_owner": False,
                    "outcome": None,
                    "evidence_url_shape": None,
                    "blockers": ["missing criterion entry"],
                }
                schema_blockers.append(f"{crit_name}: missing criterion entry")
                continue

            crit_schema_blockers: list[str] = []
            if entry.get("bypassed") is not False:
                crit_schema_blockers.append("bypassed must be explicitly False")

            crit_recorded = entry.get("recorded_by_owner")
            if crit_recorded is not True:
                crit_schema_blockers.append("recorded_by_owner is not True")

            case_id = entry.get("case_id")
            if not isinstance(case_id, str) or contract["case_id_re"].fullmatch(case_id) is None:
                crit_schema_blockers.append(
                    f"case_id {case_id!r} does not match {MANUAL_HANDOFF_CONTRACT_REL} pattern"
                )

            outcome = entry.get("outcome")
            if outcome != contract["accepted_outcome"]:
                if outcome in contract["allowed_outcomes"]:
                    crit_schema_blockers.append(
                        f"outcome is {outcome!r} (closure hold retained until 'accepted')"
                    )
                else:
                    crit_schema_blockers.append(
                        f"outcome is {outcome!r} (expected {contract['accepted_outcome']!r})"
                    )

            crit_commit = entry.get("commit")
            if master_commit is None:
                crit_schema_blockers.append("master_commit is not yet established")
            elif (
                not isinstance(crit_commit, str)
                or not _SHA1_RE.fullmatch(crit_commit)
                or _PLACEHOLDER_COMMIT_RE.fullmatch(crit_commit)
            ):
                crit_schema_blockers.append(f"commit {crit_commit!r} is not a valid 40-hex commit SHA")
            elif crit_commit != master_commit:
                crit_schema_blockers.append(
                    f"commit {crit_commit!r} does not match master_commit {master_commit!r} "
                    "(changed head requires fresh handoff)"
                )

            actual_result = entry.get("actual_result")
            if (
                not isinstance(actual_result, str)
                or not actual_result.strip()
                or actual_result.strip().casefold() in PLACEHOLDER_TEXT_VALUES
            ):
                crit_schema_blockers.append("actual_result must be nonblank observation text")

            ev_url = entry.get("evidence_url")
            ev_shape = _match_github_evidence_url(ev_url, contract["accepted_shapes"])
            if ev_shape is None:
                crit_schema_blockers.append(
                    f"evidence_url {ev_url!r} does not match any accepted GitHub evidence URL shape "
                    f"in {MANUAL_HANDOFF_CONTRACT_REL}"
                )
            elif (
                ev_shape == "repository_blob_at_commit"
                and isinstance(crit_commit, str)
                and f"/blob/{crit_commit}/" not in ev_url
            ):
                crit_schema_blockers.append("blob evidence_url commit does not match criterion commit")

            comp_comment_url = entry.get("completion_comment_url")
            if comp_comment_url is not None and _match_github_evidence_url(comp_comment_url, comment_shapes) is None:
                crit_schema_blockers.append(
                    f"completion_comment_url {comp_comment_url!r} is not an accepted GitHub comment URL"
                )
            act_comment_url = entry.get("activation_comment_url")
            if act_comment_url is not None and _match_github_evidence_url(act_comment_url, comment_shapes) is None:
                crit_schema_blockers.append(
                    f"activation_comment_url {act_comment_url!r} is not an accepted GitHub comment URL"
                )

            crit_schema_valid = len(crit_schema_blockers) == 0 and top_recorded
            crit_auth_blockers: list[str] = []
            observed_comp_id: int | None = None
            observed_comp_author: str | None = None
            observed_act_id: int | None = None

            if not require_authoritative:
                crit_auth_blockers.append(
                    "owner-authored completion and activation GitHub comments not authoritatively observed"
                )
            else:
                if not isinstance(authoritative_observations, Mapping):
                    crit_auth_blockers.append(
                        "authoritative GitHub manual-handoff comment observations missing"
                    )
                else:
                    obs_entry = authoritative_observations.get(crit_name)
                    if not isinstance(obs_entry, Mapping):
                        crit_auth_blockers.append(
                            "missing authoritative GitHub comment observation for criterion"
                        )
                    else:
                        obs_err = obs_entry.get("error")
                        if isinstance(obs_err, str) and obs_err.strip():
                            crit_auth_blockers.append(obs_err.strip())
                        comp = obs_entry.get("completion_comment")
                        if not isinstance(comp, Mapping):
                            if not crit_auth_blockers:
                                crit_auth_blockers.append(
                                    "observed GitHub completion comment missing or could not be fetched"
                                )
                        else:
                            comp_id = comp.get("id")
                            comp_target = comp.get("target_number")
                            observed_comp_id = comp_id if _is_strict_int(comp_id) else None
                            if not _is_strict_int(comp_id) or comp_id <= 0:
                                crit_auth_blockers.append("observed completion comment missing valid id")
                            if not _is_strict_int(comp_target) or comp_target <= 0:
                                crit_auth_blockers.append(
                                    "observed completion comment missing valid issue/PR target_number"
                                )
                            expected_comp_url = comp_comment_url or ev_url
                            expected_comp_parsed = _parse_github_comment_url(
                                expected_comp_url,
                                expected_repo=str(comp.get("repo") or "laqieer/fireemblem8-expansion"),
                            )
                            if expected_comp_parsed is not None:
                                if comp_id != expected_comp_parsed["comment_id"]:
                                    crit_auth_blockers.append(
                                        f"observed completion comment id={comp_id!r} != URL comment id="
                                        f"{expected_comp_parsed['comment_id']}"
                                    )
                                if comp_target != expected_comp_parsed["target_number"]:
                                    crit_auth_blockers.append(
                                        f"observed completion comment target #{comp_target!r} != URL target "
                                        f"#{expected_comp_parsed['target_number']}"
                                    )

                            comp_author = comp.get("author")
                            observed_comp_author = comp_author if isinstance(comp_author, str) else None
                            if (
                                not isinstance(comp_author, str)
                                or comp_author.strip().lower() != contract["owner_login"].lower()
                            ):
                                crit_auth_blockers.append(
                                    f"observed completion comment authored by {comp_author!r} "
                                    f"(must be repository owner {contract['owner_login']!r})"
                                )

                            comp_fields, comp_parse_errors = _parse_handoff_comment_body(
                                comp.get("body"), mention=contract["activation_mention"]
                            )
                            for pe in comp_parse_errors:
                                crit_auth_blockers.append(f"observed completion comment parse error: {pe}")

                            comp_case_id = comp_fields.get("case_id")
                            if not isinstance(comp_case_id, str) or contract["case_id_re"].fullmatch(comp_case_id) is None:
                                crit_auth_blockers.append(
                                    f"observed completion comment missing valid case_id (got {comp_case_id!r})"
                                )
                            elif isinstance(case_id, str) and comp_case_id != case_id:
                                crit_auth_blockers.append(
                                    f"observed completion comment case_id={comp_case_id!r} != criterion case_id={case_id!r}"
                                )

                            comp_commit = comp_fields.get("commit")
                            if (
                                not isinstance(comp_commit, str)
                                or not _SHA1_RE.fullmatch(comp_commit)
                                or _PLACEHOLDER_COMMIT_RE.fullmatch(comp_commit)
                            ):
                                crit_auth_blockers.append(
                                    f"observed completion comment missing valid 40-hex commit (got {comp_commit!r})"
                                )
                            elif master_commit is not None and comp_commit != master_commit:
                                crit_auth_blockers.append(
                                    f"observed completion comment commit={comp_commit!r} != master_commit={master_commit!r}"
                                )

                            comp_outcome = comp_fields.get("outcome")
                            if comp_outcome != contract["accepted_outcome"]:
                                if comp_outcome in contract["allowed_outcomes"]:
                                    crit_auth_blockers.append(
                                        f"observed completion comment outcome is {comp_outcome!r} "
                                        "(closure hold retained until 'accepted')"
                                    )
                                else:
                                    crit_auth_blockers.append(
                                        f"observed completion comment outcome is {comp_outcome!r} "
                                        f"(expected {contract['accepted_outcome']!r})"
                                    )

                            comp_actual = comp_fields.get("actual_result")
                            if (
                                not isinstance(comp_actual, str)
                                or not comp_actual.strip()
                                or comp_actual.strip().casefold() in PLACEHOLDER_TEXT_VALUES
                            ):
                                crit_auth_blockers.append(
                                    "observed completion comment actual_result must be nonblank observation text"
                                )

                            comp_ev_url = comp_fields.get("evidence_url")
                            separate_comp_url = comp_comment_url is not None and comp_comment_url != ev_url
                            if separate_comp_url:
                                if comp_ev_url != ev_url:
                                    crit_auth_blockers.append(
                                        f"observed completion comment evidence_url={comp_ev_url!r} != criterion evidence_url={ev_url!r}"
                                    )
                            elif comp_ev_url is not None:
                                if _match_github_evidence_url(comp_ev_url, contract["accepted_shapes"]) is None:
                                    crit_auth_blockers.append(
                                        f"observed completion comment evidence_url={comp_ev_url!r} has unsupported shape"
                                    )

                            # Match observed completion comment against activation comment on the SAME issue/PR.
                            act_err = obs_entry.get("activation_error")
                            if isinstance(act_err, str) and act_err.strip():
                                crit_auth_blockers.append(act_err.strip())
                            elif (
                                _is_strict_int(comp_id)
                                and _is_strict_int(comp_target)
                                and master_commit is not None
                            ):
                                comp_ts = _parse_iso_timestamp(comp.get("created_at"))
                                explicit_act = obs_entry.get("activation_comment")
                                timeline_comments = obs_entry.get("issue_comments")
                                if explicit_act is not None:
                                    _, act_reasons = _validate_activation_candidate(
                                        explicit_act,
                                        comp_id=comp_id,
                                        comp_target=comp_target,
                                        comp_ts=comp_ts,
                                        comp_fields=comp_fields,
                                        master_commit=master_commit,
                                        contract=contract,
                                    )
                                    if act_reasons:
                                        crit_auth_blockers.extend(act_reasons)
                                    else:
                                        observed_act_id = explicit_act.get("id")
                                elif isinstance(timeline_comments, list):
                                    matched_act: Mapping[str, Any] | None = None
                                    near_misses: list[str] = []
                                    for cand in timeline_comments:
                                        if isinstance(cand, Mapping) and cand.get("id") == comp_id:
                                            continue
                                        is_act, cand_reasons = _validate_activation_candidate(
                                            cand,
                                            comp_id=comp_id,
                                            comp_target=comp_target,
                                            comp_ts=comp_ts,
                                            comp_fields=comp_fields,
                                            master_commit=master_commit,
                                            contract=contract,
                                        )
                                        if not cand_reasons:
                                            matched_act = cand
                                            break
                                        if is_act:
                                            near_misses.extend(cand_reasons)
                                    if matched_act is not None:
                                        observed_act_id = matched_act.get("id")
                                    elif near_misses:
                                        crit_auth_blockers.append(
                                            "no matching activation comment bound to completion on "
                                            f"issue/PR #{comp_target}: " + "; ".join(near_misses[:4])
                                        )
                                    else:
                                        crit_auth_blockers.append(
                                            f"no matching activation comment found on issue/PR #{comp_target} "
                                            f"for case_id={comp_case_id!r} and commit={master_commit!r}"
                                        )
                                else:
                                    crit_auth_blockers.append(
                                        "missing observed activation comment or issue timeline comments for completion binding"
                                    )

            crit_auth_verified = (
                require_authoritative
                and crit_schema_valid
                and len(crit_auth_blockers) == 0
            )
            all_crit_blockers = crit_schema_blockers + crit_auth_blockers
            criteria_summary[crit_name] = {
                "schema_valid": crit_schema_valid,
                "authoritatively_verified": crit_auth_verified,
                "verified": crit_auth_verified,
                "recorded_by_owner": crit_recorded is True,
                "outcome": outcome,
                "commit": crit_commit,
                "evidence_url_shape": ev_shape,
                "observed_completion_comment_id": observed_comp_id,
                "observed_completion_author": observed_comp_author,
                "observed_activation_comment_id": observed_act_id,
                "blockers": all_crit_blockers,
            }
            schema_blockers.extend(f"{crit_name}: {msg}" for msg in crit_schema_blockers)
            auth_blockers.extend(f"{crit_name}: {msg}" for msg in crit_auth_blockers)

    schema_valid = len(schema_blockers) == 0
    authoritatively_verified = require_authoritative and schema_valid and len(auth_blockers) == 0
    return {
        "schema": contract["schema"],
        "waiting_label": contract["waiting_label"],
        "owner_login": contract["owner_login"],
        "recorded_by_owner": top_recorded,
        "schema_valid": schema_valid,
        "authoritatively_verified": authoritatively_verified,
        "verified": authoritatively_verified,
        "criteria": criteria_summary,
        "schema_blockers": schema_blockers,
        "authoritative_blockers": auth_blockers,
        "blockers": schema_blockers + auth_blockers,
    }


def _fetch_github_comment(
    api: worktree_cleanup.GitHub,
    repo_name: str,
    url: Any,
    *,
    role: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None]:
    """Fetch and target-verify a single GitHub issue/PR/review comment via gh api."""
    parsed = _parse_github_comment_url(url, expected_repo=repo_name)
    if parsed is None:
        return None, None, (
            f"{role} URL {url!r} is not a GitHub comment URL for repository {repo_name!r}"
        )
    try:
        obj = api.get(parsed["endpoint"])
    except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
        return None, parsed, f"failed to fetch {role} comment {url!r}: {err}"

    if not isinstance(obj, Mapping) or obj.get("id") != parsed["comment_id"]:
        return None, parsed, f"{role} comment {url!r} response malformed or comment id mismatch"

    target_num = parsed["target_number"]
    comment_id = parsed["comment_id"]
    if parsed["kind"] == "issue_comment":
        expected_issue_url = f"https://api.github.com/repos/{repo_name}/issues/{target_num}"
        expected_html_urls = {
            f"https://github.com/{repo_name}/issues/{target_num}#issuecomment-{comment_id}",
            f"https://github.com/{repo_name}/pull/{target_num}#issuecomment-{comment_id}",
        }
        issue_url = obj.get("issue_url")
        html_url = obj.get("html_url")
        if issue_url is None and html_url is None:
            return None, parsed, f"{role} comment {url!r} response missing issue_url/html_url target binding"
        if issue_url is not None and issue_url != expected_issue_url:
            return None, parsed, (
                f"{role} comment {url!r} belongs to {issue_url!r}, not expected {expected_issue_url!r}"
            )
        if html_url is not None and html_url not in expected_html_urls:
            return None, parsed, (
                f"{role} comment {url!r} html_url {html_url!r} does not match expected issue/PR #{target_num}"
            )
    else:
        expected_pr_url = f"https://api.github.com/repos/{repo_name}/pulls/{target_num}"
        expected_html_url = f"https://github.com/{repo_name}/pull/{target_num}#discussion_r{comment_id}"
        pr_url = obj.get("pull_request_url")
        html_url = obj.get("html_url")
        if pr_url is None and html_url is None:
            return None, parsed, f"{role} review comment {url!r} response missing pull_request_url/html_url"
        if pr_url is not None and pr_url != expected_pr_url:
            return None, parsed, (
                f"{role} review comment {url!r} belongs to {pr_url!r}, not expected {expected_pr_url!r}"
            )
        if html_url is not None and html_url != expected_html_url:
            return None, parsed, (
                f"{role} review comment {url!r} html_url {html_url!r} does not match PR #{target_num}"
            )

    user_obj = obj.get("user")
    author = user_obj.get("login") if isinstance(user_obj, Mapping) else None
    record = {
        "id": obj.get("id"),
        "url": url,
        "html_url": obj.get("html_url"),
        "repo": repo_name,
        "target_number": target_num,
        "author": author,
        "body": obj.get("body"),
        "created_at": obj.get("created_at"),
    }
    return record, parsed, None


def observe_m13_authoritative_delivery(
    repo_root: Path,
    expected_master_commit: str,
    expected_build_run_id: int,
    *,
    manual_testing_boundary: Mapping[str, Any] | None = None,
    preserve_worktree_paths: Sequence[str | Path] = (),
    github_adapter: worktree_cleanup.GitHub | None = None,
) -> dict[str, Any]:
    """Observe real local Git, GitHub API, manual-handoff comments, all-registered worktree
    cleanup state, and `make remote-completion-check` delivery state.

    Reuses worktree_cleanup.Repository / worktree_cleanup.GitHub (gh api), `git rev-parse
    origin/master`, `git worktree list --porcelain`, read-only `worktree_cleanup` across
    all registered worktrees, and `make remote-completion-check` so closure readiness is
    never granted from unverified caller-supplied JSON alone."""
    repo_root = repo_root.resolve()
    clean_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    errors: list[str] = []

    # 1. Local origin/master SHA
    origin_master_sha: str | None = None
    cp_origin = subprocess.run(
        ["git", "rev-parse", "--verify", "refs/remotes/origin/master"],
        cwd=repo_root,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    if cp_origin.returncode == 0:
        origin_master_sha = cp_origin.stdout.strip()
    else:
        errors.append(
            f"git rev-parse refs/remotes/origin/master failed: {cp_origin.stderr.strip() or cp_origin.returncode}"
        )

    # 2. Live GitHub refs/heads/master, Build CI run, dependent issues, manual comments & worktrees
    github_master_sha: str | None = None
    master_build_run: dict[str, Any] | None = None
    observed_issues: dict[str, dict[str, Any]] = {}
    manual_handoff_observations: dict[str, dict[str, Any]] = {}
    worktree_cleanup_observation: dict[str, Any] = {
        "registered_worktrees": [],
        "coordinator_path": str(repo_root),
        "preserved_paths": [],
        "live_plan": None,
        "error": "not observed",
    }

    preserve_list: list[Path] = [repo_root]
    for p in preserve_worktree_paths:
        resolved_p = Path(p).resolve()
        if resolved_p not in preserve_list:
            preserve_list.append(resolved_p)

    try:
        repo = worktree_cleanup.Repository(repo_root, preserve_list)
        api = github_adapter if github_adapter is not None else worktree_cleanup.GitHub(repo.root)
        prefix = f"repos/{repo.name}"

        master_ref = api.get(f"{prefix}/git/ref/heads/master")
        if (
            isinstance(master_ref, Mapping)
            and master_ref.get("ref") == "refs/heads/master"
            and isinstance(master_ref.get("object"), Mapping)
            and master_ref["object"].get("type") == "commit"
        ):
            github_master_sha = master_ref["object"].get("sha")
        else:
            errors.append("GitHub refs/heads/master response malformed")

        run_obj = api.get(f"{prefix}/actions/runs/{expected_build_run_id}")
        if isinstance(run_obj, Mapping):
            run_repo = run_obj.get("repository")
            if isinstance(run_repo, Mapping) and run_repo.get("full_name") not in (None, repo.name):
                errors.append(
                    f"GitHub Build CI run {expected_build_run_id} belongs to foreign repository "
                    f"{run_repo.get('full_name')!r}"
                )
            master_build_run = {
                "id": run_obj.get("id"),
                "workflow_path": run_obj.get("path"),
                "event": run_obj.get("event"),
                "head_branch": run_obj.get("head_branch"),
                "head_sha": run_obj.get("head_sha"),
                "status": run_obj.get("status"),
                "conclusion": run_obj.get("conclusion"),
            }
        else:
            errors.append(f"GitHub Build CI run {expected_build_run_id} response malformed")

        for issue_label in REQUIRED_DEPENDENT_ISSUES:
            issue_num = int(issue_label.lstrip("#"))
            issue_obj = api.get(f"{prefix}/issues/{issue_num}")
            if (
                isinstance(issue_obj, Mapping)
                and "pull_request" not in issue_obj
                and issue_obj.get("number") == issue_num
            ):
                observed_issues[issue_label] = {
                    "number": issue_obj.get("number"),
                    "state": str(issue_obj.get("state") or "").strip().lower(),
                    "state_reason": issue_obj.get("state_reason"),
                }
            else:
                errors.append(f"GitHub dependent issue {issue_label} response malformed")

        # 2b. Observe actual GitHub completion & activation comments for each manual criterion
        criteria_map = (
            manual_testing_boundary.get("criteria")
            if isinstance(manual_testing_boundary, Mapping)
            else None
        )
        timeline_cache: dict[int, tuple[list[dict[str, Any]] | None, str | None]] = {}
        for crit_name in REQUIRED_MANUAL_CRITERIA:
            entry = criteria_map.get(crit_name) if isinstance(criteria_map, Mapping) else None
            if not isinstance(entry, Mapping):
                manual_handoff_observations[crit_name] = {
                    "completion_comment": None,
                    "activation_comment": None,
                    "issue_comments": None,
                    "error": "missing manual criterion entry to observe on GitHub",
                }
                continue
            comp_url = entry.get("completion_comment_url") or entry.get("evidence_url")
            comp_rec, comp_parsed, comp_err = _fetch_github_comment(
                api, repo.name, comp_url, role="completion"
            )
            if comp_err is not None or comp_rec is None or comp_parsed is None:
                manual_handoff_observations[crit_name] = {
                    "completion_comment": None,
                    "activation_comment": None,
                    "issue_comments": None,
                    "error": comp_err or "completion comment observation failed",
                }
                continue

            act_url = entry.get("activation_comment_url")
            if act_url is not None:
                act_rec, act_parsed, act_err = _fetch_github_comment(
                    api, repo.name, act_url, role="activation"
                )
                if act_err is None and act_parsed is not None and act_parsed["target_number"] != comp_parsed["target_number"]:
                    act_err = (
                        f"activation comment URL {act_url!r} targets issue/PR #{act_parsed['target_number']}, "
                        f"not completion target #{comp_parsed['target_number']}"
                    )
                    act_rec = None
                manual_handoff_observations[crit_name] = {
                    "completion_comment": comp_rec,
                    "activation_comment": act_rec,
                    "activation_error": act_err,
                    "issue_comments": None,
                    "error": None,
                }
            else:
                t_num = comp_parsed["target_number"]
                if t_num not in timeline_cache:
                    try:
                        raw_comments = api.pages(comp_parsed["timeline_comments_endpoint"])
                        norm_comments: list[dict[str, Any]] = []
                        for item in raw_comments:
                            if not isinstance(item, Mapping):
                                continue
                            u_obj = item.get("user")
                            norm_comments.append(
                                {
                                    "id": item.get("id"),
                                    "html_url": item.get("html_url"),
                                    "repo": repo.name,
                                    "target_number": t_num,
                                    "author": u_obj.get("login") if isinstance(u_obj, Mapping) else None,
                                    "body": item.get("body"),
                                    "created_at": item.get("created_at"),
                                }
                            )
                        timeline_cache[t_num] = (norm_comments, None)
                    except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
                        timeline_cache[t_num] = (
                            None,
                            f"failed to fetch issue/PR #{t_num} comments for activation binding: {err}",
                        )
                t_comments, t_err = timeline_cache[t_num]
                manual_handoff_observations[crit_name] = {
                    "completion_comment": comp_rec,
                    "activation_comment": None,
                    "activation_error": t_err,
                    "issue_comments": t_comments,
                    "error": None,
                }

        # 2c. Enumerate ALL registered Git worktrees and run read-only worktree_cleanup planner
        try:
            all_inventory = worktree_cleanup.inventory(repo.root)
            live_plan = check_m13_worktree_cleanup_plan(
                repo.root,
                preserve=preserve_list,
                github_adapter=api,
                all_registered=True,
            )
            worktree_cleanup_observation = {
                "registered_worktrees": sorted(all_inventory.keys()),
                "coordinator_path": str(repo.root),
                "preserved_paths": sorted(str(p) for p in preserve_list),
                "live_plan": live_plan,
                "error": None,
            }
        except (worktree_cleanup.Retain, M13VerificationError, OSError) as err:
            worktree_cleanup_observation = {
                "registered_worktrees": [],
                "coordinator_path": str(repo.root),
                "preserved_paths": sorted(str(p) for p in preserve_list),
                "live_plan": None,
                "error": str(err),
            }
    except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
        errors.append(f"GitHub authoritative observation failed: {err}")
        worktree_cleanup_observation["error"] = str(err)

    # 3. Repository's real `make remote-completion-check` gate
    try:
        cp_rcc = subprocess.run(
            ["make", "remote-completion-check"],
            cwd=repo_root,
            env=clean_env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        rcc_detail = (cp_rcc.stdout.strip() or cp_rcc.stderr.strip())[:300]
        checked_commit: str | None = None
        if cp_rcc.returncode == 0:
            m_sha = re.search(r"Remote completion gate passed:\s*([0-9a-f]{40})\b", cp_rcc.stdout)
            checked_commit = m_sha.group(1) if m_sha else _git_head_sha(repo_root)
        remote_completion_check = {
            "command": "make remote-completion-check",
            "passed": cp_rcc.returncode == 0,
            "exit_code": cp_rcc.returncode,
            "checked_commit": checked_commit,
            "detail": rcc_detail,
        }
    except (OSError, subprocess.TimeoutExpired, M13VerificationError) as err:
        remote_completion_check = {
            "command": "make remote-completion-check",
            "passed": False,
            "exit_code": -1,
            "checked_commit": None,
            "detail": str(err)[:300],
        }

    return {
        "origin_master_sha": origin_master_sha,
        "github_master_sha": github_master_sha,
        "master_build_run": master_build_run,
        "remote_completion_check": remote_completion_check,
        "dependent_issues": observed_issues,
        "manual_handoff_observations": manual_handoff_observations,
        "worktree_cleanup_observation": worktree_cleanup_observation,
        "errors": errors,
    }


def _evaluate_authoritative_observation(
    observation: Any,
    *,
    master_commit: str,
    master_build_run_id: int,
) -> dict[str, Any]:
    """Compare an authoritative delivery observation against claimed master_commit,
    master_build_run_id, remote-completion-check, and all required dependent issues."""
    if not isinstance(observation, Mapping):
        raise M13VerificationError("authoritative delivery observer must return a mapping")

    blockers: list[str] = []
    obs_errors = observation.get("errors")
    if isinstance(obs_errors, list):
        for err_msg in obs_errors:
            if isinstance(err_msg, str) and err_msg.strip():
                blockers.append(err_msg.strip())

    origin_sha = observation.get("origin_master_sha")
    if origin_sha != master_commit:
        blockers.append(
            f"authoritative origin/master SHA ({origin_sha!r}) does not match master_commit ({master_commit})"
        )

    github_sha = observation.get("github_master_sha")
    if "github_master_sha" in observation and github_sha != master_commit:
        blockers.append(
            f"authoritative GitHub refs/heads/master SHA ({github_sha!r}) does not match master_commit ({master_commit})"
        )

    run = observation.get("master_build_run")
    if not isinstance(run, Mapping):
        blockers.append(f"authoritative Build CI run {master_build_run_id} observation missing")
    else:
        run_problems: list[str] = []
        if run.get("id") != master_build_run_id:
            run_problems.append(f"id={run.get('id')!r} != {master_build_run_id}")
        if run.get("workflow_path") != worktree_cleanup.BUILD_PATH:
            run_problems.append(f"workflow_path={run.get('workflow_path')!r} != {worktree_cleanup.BUILD_PATH!r}")
        if run.get("event") != "push":
            run_problems.append(f"event={run.get('event')!r} != 'push'")
        if run.get("head_branch") != "master":
            run_problems.append(f"head_branch={run.get('head_branch')!r} != 'master'")
        if run.get("head_sha") != master_commit:
            run_problems.append(f"head_sha={run.get('head_sha')!r} != {master_commit!r}")
        if run.get("status") != "completed" or run.get("conclusion") != "success":
            run_problems.append(f"status/conclusion={run.get('status')!r}/{run.get('conclusion')!r}")
        if run_problems:
            blockers.append(
                f"authoritative Build CI run {master_build_run_id} not green on master: "
                + ", ".join(run_problems)
            )

    rcc = observation.get("remote_completion_check")
    if not isinstance(rcc, Mapping) or rcc.get("passed") is not True or rcc.get("exit_code") != 0:
        detail = rcc.get("detail") if isinstance(rcc, Mapping) else "missing observation"
        code = rcc.get("exit_code") if isinstance(rcc, Mapping) else None
        blockers.append(f"authoritative remote-completion-check failed (exit_code={code!r}): {detail}")
    elif "checked_commit" in rcc and rcc["checked_commit"] is not None and rcc["checked_commit"] != master_commit:
        blockers.append(
            f"authoritative remote-completion-check verified commit {rcc['checked_commit']!r} != "
            f"master_commit {master_commit!r}"
        )

    dep_obs = observation.get("dependent_issues")
    closed_count = 0
    if not isinstance(dep_obs, Mapping):
        blockers.append("authoritative dependent_issues observation missing")
    else:
        for issue_label in REQUIRED_DEPENDENT_ISSUES:
            raw_entry = dep_obs.get(issue_label)
            if isinstance(raw_entry, str):
                st = raw_entry.strip().lower()
                reason = None
            elif isinstance(raw_entry, Mapping):
                st = str(raw_entry.get("state") or raw_entry.get("status") or "").strip().lower()
                reason = raw_entry.get("state_reason")
            else:
                st = ""
                reason = None
            if st != "closed" or reason == "not_planned":
                blockers.append(
                    f"authoritative dependent issue {issue_label} is not closed/completed "
                    f"(state={st!r}, state_reason={reason!r})"
                )
            else:
                closed_count += 1

    return {
        "verified": len(blockers) == 0,
        "mode": "authoritative_live",
        "origin_master_sha": origin_sha,
        "github_master_sha": github_sha,
        "master_build_run": dict(run) if isinstance(run, Mapping) else None,
        "remote_completion_check": dict(rcc) if isinstance(rcc, Mapping) else None,
        "dependent_issues_closed": closed_count,
        "blockers": blockers,
    }


def _reconcile_authoritative_worktree_cleanup(
    submitted_plan: Mapping[str, Any],
    wt_observation: Any,
    *,
    active_paths: Sequence[str | Path] = (),
    dirty_or_ambiguous_paths: Sequence[str | Path] = (),
) -> dict[str, Any]:
    """Reconcile submitted worktree_cleanup report against ALL currently registered Git worktrees
    assessed live via read-only worktree_cleanup with active/assigned paths preserved."""
    blockers: list[str] = []
    missing_from_report: list[str] = []
    live_eligible_paths: list[str] = []
    still_registered_removed: list[str] = []
    unregistered_retained: list[str] = []
    registered_sorted: list[str] = []
    validated_live: dict[str, Any] | None = None

    if not isinstance(wt_observation, Mapping):
        blockers.append("authoritative all-registered worktree_cleanup observation missing")
    else:
        obs_err = wt_observation.get("error")
        if isinstance(obs_err, str) and obs_err.strip():
            blockers.append(f"authoritative worktree_cleanup observation failed: {obs_err.strip()}")

        raw_registered = wt_observation.get("registered_worktrees")
        if (
            not isinstance(raw_registered, list)
            or not raw_registered
            or not all(isinstance(p, str) and p and Path(p).is_absolute() for p in raw_registered)
            or len(set(raw_registered)) != len(raw_registered)
        ):
            blockers.append("authoritative registered_worktrees list missing or malformed")
            registered_set: set[str] = set()
        else:
            registered_set = set(raw_registered)
            registered_sorted = sorted(registered_set)

        raw_live_plan = wt_observation.get("live_plan")
        if not isinstance(raw_live_plan, Mapping):
            blockers.append("authoritative live all-registered worktree_cleanup plan missing")
        else:
            try:
                validated_live = validate_worktree_cleanup_plan(
                    raw_live_plan,
                    active_paths=active_paths,
                    dirty_or_ambiguous_paths=dirty_or_ambiguous_paths,
                    allow_apply_mode=False,
                )
            except M13VerificationError as err:
                blockers.append(f"authoritative live worktree_cleanup plan invalid: {err}")

        if validated_live is not None and registered_set:
            live_by_path = {row["path"]: row for row in validated_live["results"]}
            unassessed = sorted(registered_set - set(live_by_path))
            extra_live = sorted(set(live_by_path) - registered_set)
            if unassessed:
                blockers.append(
                    "live all-registered worktree_cleanup planner omitted registered worktree(s): "
                    + ", ".join(unassessed)
                )
            if extra_live:
                blockers.append(
                    "live all-registered worktree_cleanup planner included unregistered path(s): "
                    + ", ".join(extra_live)
                )

            for wpath in registered_sorted:
                live_row = live_by_path.get(wpath)
                if live_row is None:
                    continue
                if live_row["decision"] == "eligible":
                    live_eligible_paths.append(wpath)
                    blockers.append(
                        f"live registered worktree {wpath} is freshly assessed as 'eligible' (cleanup unapplied)"
                    )
                elif live_row["decision"] != "retained":
                    blockers.append(
                        f"live registered worktree {wpath} has unexpected disposition {live_row['decision']!r}"
                    )

            submitted_by_path = {row["path"]: row for row in submitted_plan["results"]}
            for wpath in registered_sorted:
                sub_row = submitted_by_path.get(wpath)
                if sub_row is None:
                    missing_from_report.append(wpath)
                    blockers.append(
                        f"registered worktree {wpath} is missing from submitted worktree_cleanup report"
                    )
                elif sub_row["decision"] == "removed":
                    still_registered_removed.append(wpath)
                    blockers.append(
                        f"worktree {wpath} marked 'removed' in submitted report is still registered in Git"
                    )
                elif sub_row["decision"] != "retained":
                    blockers.append(
                        f"registered worktree {wpath} has non-retained submitted decision {sub_row['decision']!r}"
                    )

            for wpath, sub_row in sorted(submitted_by_path.items()):
                if sub_row["decision"] == "retained" and wpath not in registered_set:
                    unregistered_retained.append(wpath)
                    blockers.append(
                        f"submitted 'retained' worktree {wpath} is not currently registered in Git"
                    )

    for sub_elig in submitted_plan.get("unapplied_eligible_paths", ()):
        if sub_elig not in live_eligible_paths:
            live_eligible_paths.append(sub_elig)
        blockers.append(f"submitted worktree_cleanup report has unapplied 'eligible' target {sub_elig}")

    return {
        "verified": len(blockers) == 0,
        "mode": "authoritative_all_registered",
        "registered_worktrees": registered_sorted,
        "live_plan": validated_live,
        "missing_from_report": missing_from_report,
        "live_eligible_worktrees": live_eligible_paths,
        "still_registered_removed_worktrees": still_registered_removed,
        "unregistered_retained_worktrees": unregistered_retained,
        "blockers": blockers,
    }


def _invoke_delivery_observer(
    observer_fn: Callable[..., Mapping[str, Any]],
    repo_root: Path,
    master_sha: str,
    run_id: int,
    *,
    manual_testing_boundary: Mapping[str, Any],
    preserve_worktree_paths: Sequence[str | Path],
) -> Mapping[str, Any]:
    kwargs: dict[str, Any] = {}
    try:
        params = inspect.signature(observer_fn).parameters
        has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        if has_var_kw or "manual_testing_boundary" in params:
            kwargs["manual_testing_boundary"] = manual_testing_boundary
        if has_var_kw or "preserve_worktree_paths" in params:
            kwargs["preserve_worktree_paths"] = preserve_worktree_paths
    except (TypeError, ValueError):
        pass
    return observer_fn(repo_root, master_sha, run_id, **kwargs)


def _validate_retrospective(retro: Any) -> dict[str, int]:
    if not isinstance(retro, Mapping):
        raise M13VerificationError("completion evidence missing retrospective object")
    counts: dict[str, int] = {}
    for section in REQUIRED_RETROSPECTIVE_SECTIONS:
        if section not in retro:
            raise M13VerificationError(f"retrospective missing required section {section!r}")
        value = retro[section]
        if isinstance(value, list):
            cleaned = [s.strip() for s in value if isinstance(s, str) and s.strip()]
            if not cleaned or len(cleaned) != len(value):
                raise M13VerificationError(f"retrospective.{section} must be a non-empty list of non-empty strings")
            for item in cleaned:
                if item.casefold() in PLACEHOLDER_TEXT_VALUES or len(item) < 12:
                    raise M13VerificationError(f"retrospective.{section} contains placeholder/trivial entry: {item!r}")
            counts[section] = len(cleaned)
        elif isinstance(value, str):
            stripped = value.strip()
            if stripped.casefold() in PLACEHOLDER_TEXT_VALUES or len(stripped) < 12:
                raise M13VerificationError(f"retrospective.{section} contains placeholder/empty text: {value!r}")
            counts[section] = 1
        else:
            raise M13VerificationError(
                f"retrospective.{section} must be a non-empty list of strings or non-empty string"
            )
    return counts


def _normalize_issue_status(issue_id: str, raw_entry: Any) -> str:
    if isinstance(raw_entry, str):
        return raw_entry.strip().lower()
    if isinstance(raw_entry, Mapping):
        status = raw_entry.get("status")
        if isinstance(status, str):
            return status.strip().lower()
    raise M13VerificationError(f"dependent_issues[{issue_id!r}] has malformed status entry: {raw_entry!r}")


def validate_m13_completion_evidence(
    payload: Mapping[str, Any],
    *,
    repo_root: Path = REPO_ROOT,
    active_worktree_paths: Sequence[str | Path] = (),
    dirty_or_ambiguous_worktree_paths: Sequence[str | Path] = (),
    verify_authoritative: bool = False,
    delivery_observer: Callable[[Path, str, int], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate a structured M13 completion-evidence payload with strict fail-closed gates:

      - Requires a non-null validated worktree_cleanup report (never omitted or null) and,
        in authoritative post-merge mode, enumerates ALL registered Git worktrees via
        `git worktree list --porcelain`, runs the read-only planner across every registered
        worktree with active/assigned paths preserved, and reconciles every registered
        worktree against the submitted report (blocking with 'pending_worktree_cleanup' if
        any registered worktree is omitted or still freshly assessed as 'eligible').
      - Loads .github/manual-testing-handoff.json and blocks completion
        (status='pending_manual_handoff') unless BOTH physical_gba_hardware and
        human_visual_audio_ux are authoritatively backed by observed GitHub comments: an
        owner-authored (laqieer) accepted completion comment (case_id, commit == master_commit,
        outcome == 'accepted', nonblank actual_result) bound to a distinct matching activation
        comment on the same issue/PR (case_id & commit == master_commit).
      - Separates offline schema validation (status='schema_valid_only',
        publish_ready_for_closure=False, authoritatively_verified=False,
        manual_handoff_verified=False, worktree_cleanup_complete=False) from live
        authoritative delivery verification (verify_authoritative=True or injected
        delivery_observer), blocking completion (status='pending_authoritative_delivery') on
        any mismatched origin/master SHA, non-green Build CI run, failed remote-completion-check,
        or still-open dependent issue.
      - Returns status='pending_master_merge' when evaluated pre-merge."""
    if not isinstance(payload, Mapping):
        raise M13VerificationError("completion evidence payload must be a JSON object")
    _reject_fabricated_freed_bytes(payload, path_label="completion_evidence")

    repo_root = repo_root.resolve()
    retro_counts = _validate_retrospective(payload.get("retrospective"))
    _validate_manual_testing_boundary(payload.get("manual_testing_boundary"), label="manual_testing_boundary")

    wt_section = payload.get("worktree_cleanup")
    if wt_section is None:
        raise M13VerificationError(
            "completion evidence requires a validated non-null worktree_cleanup report"
        )

    dep_issues = payload.get("dependent_issues")
    if not isinstance(dep_issues, Mapping):
        raise M13VerificationError("completion evidence missing dependent_issues mapping")
    missing_issues = [issue for issue in REQUIRED_DEPENDENT_ISSUES if issue not in dep_issues]
    if missing_issues:
        raise M13VerificationError(f"completion evidence missing required dependent issues: {missing_issues}")

    stage = payload.get("stage")
    master_commit = payload.get("master_commit")
    master_run_id = payload.get("master_build_run_id")
    remote_check_passed = payload.get("remote_completion_check_passed")

    if type(remote_check_passed) is not bool:
        raise M13VerificationError(
            f"remote_completion_check_passed must be a boolean, got {remote_check_passed!r}"
        )

    is_pre_merge = (
        stage == "pre_merge"
        or (stage is None and master_commit is None and master_run_id is None and remote_check_passed is False)
    )

    wt_validated = validate_worktree_cleanup_plan(
        wt_section,
        active_paths=active_worktree_paths,
        dirty_or_ambiguous_paths=dirty_or_ambiguous_worktree_paths,
        allow_apply_mode=not is_pre_merge,
    )
    unapplied_eligible = list(wt_validated["unapplied_eligible_paths"])
    worktree_cleanup_schema_complete = len(unapplied_eligible) == 0

    if is_pre_merge:
        if master_commit is not None:
            raise M13VerificationError(
                f"pre_merge completion evidence must keep master_commit=None, got {master_commit!r}"
            )
        if master_run_id is not None:
            raise M13VerificationError(
                f"pre_merge completion evidence must keep master_build_run_id=None, got {master_run_id!r}"
            )
        if remote_check_passed is not False:
            raise M13VerificationError(
                "pre_merge completion evidence cannot claim remote_completion_check_passed=True"
            )
        non_terminal: list[str] = []
        for issue in REQUIRED_DEPENDENT_ISSUES:
            st = _normalize_issue_status(issue, dep_issues[issue])
            if st not in PRE_MERGE_ALLOWED_ISSUE_STATUSES:
                raise M13VerificationError(f"dependent issue {issue} has invalid status {st!r}")
            if st not in TERMINAL_ISSUE_STATUSES:
                non_terminal.append(issue)

        manual_eval = _evaluate_manual_handoff(
            payload["manual_testing_boundary"],
            master_commit=None,
            repo_root=repo_root,
            require_authoritative=False,
        )
        return {
            "status": "pending_master_merge",
            "publish_ready_for_closure": False,
            "authoritatively_verified": False,
            "master_commit": None,
            "master_build_run_id": None,
            "remote_completion_check_passed": False,
            "dependent_issues_checked": len(REQUIRED_DEPENDENT_ISSUES),
            "pending_dependent_issues": non_terminal,
            "retrospective_sections": retro_counts,
            "manual_testing_bypassed": False,
            "manual_testing_recorded_by_owner": manual_eval["recorded_by_owner"],
            "manual_handoff_verified": False,
            "manual_handoff": manual_eval,
            "worktree_cleanup_schema_valid": worktree_cleanup_schema_complete,
            "worktree_cleanup_reconciled": False,
            "worktree_cleanup_complete": False,
            "worktree_cleanup_reconciliation": {
                "verified": False,
                "mode": "pre_merge_bounded_only",
                "blockers": ["candidate has not been merged to master"],
            },
            "unapplied_eligible_worktrees": unapplied_eligible,
            "authoritative_delivery": {
                "verified": False,
                "mode": "pre_merge_not_applicable",
                "blockers": ["candidate has not been merged to master"],
            },
            "pending_gates": [
                "merge candidate PR to master",
                "automatic consolidated Build CI success on exact master commit",
                "make remote-completion-check on clean pushed master",
                "terminal closure of dependent issues #316 and #328-#340",
                "owner-accepted .github/manual-testing-handoff.json evidence for physical GBA hardware and visual/audio/UX",
                "coordinator post-merge all-registered completed-worktree cleanup and reconciliation",
            ],
        }

    # Post-merge schema validation: fail closed on malformed or non-terminal JSON fields.
    if stage not in (None, "post_merge"):
        raise M13VerificationError(f"invalid completion evidence stage: {stage!r}")

    valid_master_sha = _validate_commit_sha(master_commit, field="master_commit")
    if not _is_strict_int(master_run_id) or master_run_id <= 0:
        raise M13VerificationError(
            f"master_build_run_id must be a positive integer, got {master_run_id!r}"
        )
    if remote_check_passed is not True:
        raise M13VerificationError(
            "post-merge completion evidence requires remote_completion_check_passed == True"
        )

    non_terminal_post: list[str] = []
    for issue in REQUIRED_DEPENDENT_ISSUES:
        st = _normalize_issue_status(issue, dep_issues[issue])
        if st not in TERMINAL_ISSUE_STATUSES:
            non_terminal_post.append(f"{issue}={st}")
    if non_terminal_post:
        raise M13VerificationError(
            f"post-merge completion evidence has non-terminal dependent issues: {non_terminal_post}"
        )

    authoritative_requested = verify_authoritative or delivery_observer is not None
    pending_gates: list[str] = []

    if not authoritative_requested:
        if not worktree_cleanup_schema_complete:
            pending_gates.append(
                f"worktree_cleanup has {len(unapplied_eligible)} unapplied eligible target(s): "
                + ", ".join(unapplied_eligible)
            )
        wt_reconcile: dict[str, Any] = {
            "verified": False,
            "mode": "offline_schema_only",
            "registered_worktrees": [],
            "live_plan": None,
            "missing_from_report": [],
            "live_eligible_worktrees": list(unapplied_eligible),
            "still_registered_removed_worktrees": [],
            "unregistered_retained_worktrees": [],
            "blockers": [
                "offline schema validation only: all registered Git worktrees were not freshly assessed "
                "or reconciled against worktree_cleanup"
            ],
        }
        worktree_cleanup_complete = False

        manual_eval = _evaluate_manual_handoff(
            payload["manual_testing_boundary"],
            master_commit=valid_master_sha,
            repo_root=repo_root,
            require_authoritative=False,
        )
        manual_schema_valid = manual_eval["schema_valid"]
        manual_handoff_verified = False
        if not manual_schema_valid:
            pending_gates.extend(f"manual_handoff: {b}" for b in manual_eval["schema_blockers"])

        auth_eval: dict[str, Any] = {
            "verified": False,
            "mode": "offline_schema_only",
            "blockers": [
                "offline schema validation only: caller-supplied JSON was not verified against "
                "authoritative origin/master, Build CI, make remote-completion-check, GitHub issues, "
                "owner-authored manual-handoff comments, and all registered Git worktrees"
            ],
        }
        delivery_verified = False
        authoritatively_verified = False
        pending_gates.extend(auth_eval["blockers"])
    else:
        observer_fn = delivery_observer if delivery_observer is not None else observe_m13_authoritative_delivery
        raw_obs = _invoke_delivery_observer(
            observer_fn,
            repo_root,
            valid_master_sha,
            master_run_id,
            manual_testing_boundary=payload["manual_testing_boundary"],
            preserve_worktree_paths=active_worktree_paths,
        )
        auth_eval = _evaluate_authoritative_observation(
            raw_obs,
            master_commit=valid_master_sha,
            master_build_run_id=master_run_id,
        )
        delivery_verified = auth_eval["verified"]

        wt_reconcile = _reconcile_authoritative_worktree_cleanup(
            wt_validated,
            raw_obs.get("worktree_cleanup_observation") if isinstance(raw_obs, Mapping) else None,
            active_paths=active_worktree_paths,
            dirty_or_ambiguous_paths=dirty_or_ambiguous_worktree_paths,
        )
        worktree_cleanup_complete = worktree_cleanup_schema_complete and wt_reconcile["verified"]
        unapplied_eligible = sorted(set(unapplied_eligible) | set(wt_reconcile["live_eligible_worktrees"]))
        if not worktree_cleanup_complete:
            pending_gates.extend(f"worktree_cleanup: {b}" for b in wt_reconcile["blockers"])

        manual_eval = _evaluate_manual_handoff(
            payload["manual_testing_boundary"],
            master_commit=valid_master_sha,
            repo_root=repo_root,
            authoritative_observations=(
                raw_obs.get("manual_handoff_observations") if isinstance(raw_obs, Mapping) else None
            ),
            require_authoritative=True,
        )
        manual_schema_valid = manual_eval["schema_valid"]
        manual_handoff_verified = manual_eval["verified"]
        if not manual_handoff_verified:
            pending_gates.extend(f"manual_handoff: {b}" for b in manual_eval["blockers"])

        if not delivery_verified:
            pending_gates.extend(auth_eval["blockers"])

        authoritatively_verified = (
            delivery_verified and worktree_cleanup_complete and manual_handoff_verified
        )

    if not worktree_cleanup_schema_complete:
        status = "pending_worktree_cleanup"
    elif not manual_schema_valid:
        status = "pending_manual_handoff"
    elif not authoritative_requested:
        status = "schema_valid_only"
    elif not worktree_cleanup_complete:
        status = "pending_worktree_cleanup"
    elif not manual_handoff_verified:
        status = "pending_manual_handoff"
    elif not delivery_verified:
        status = "pending_authoritative_delivery"
    else:
        status = "complete"

    return {
        "status": status,
        "publish_ready_for_closure": status == "complete",
        "authoritatively_verified": authoritatively_verified,
        "master_commit": valid_master_sha,
        "master_build_run_id": master_run_id,
        "remote_completion_check_passed": True,
        "dependent_issues_checked": len(REQUIRED_DEPENDENT_ISSUES),
        "pending_dependent_issues": [],
        "retrospective_sections": retro_counts,
        "manual_testing_bypassed": False,
        "manual_testing_recorded_by_owner": manual_eval["recorded_by_owner"],
        "manual_handoff_verified": manual_handoff_verified,
        "manual_handoff": manual_eval,
        "worktree_cleanup_schema_valid": worktree_cleanup_schema_complete,
        "worktree_cleanup_reconciled": wt_reconcile["verified"],
        "worktree_cleanup_complete": worktree_cleanup_complete,
        "worktree_cleanup_reconciliation": wt_reconcile,
        "unapplied_eligible_worktrees": unapplied_eligible,
        "authoritative_delivery": auth_eval,
        "pending_gates": pending_gates,
    }


def build_pre_merge_completion_evidence(
    repo_root: Path = REPO_ROOT,
    *,
    worktree_plan: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build an honest pre-merge completion-evidence payload from the current checkout without
    fabricating any future master SHA, future CI run ID, or fake freed-byte count."""
    repo_root = repo_root.resolve()
    head_sha = _git_head_sha(repo_root)
    wt = worktree_plan if worktree_plan is not None else check_m13_worktree_cleanup_plan(repo_root)
    return {
        "schema_version": 1,
        "issue": M13_ISSUE,
        "case_id": M13_CASE_ID,
        "stage": "pre_merge",
        "candidate_head_commit": head_sha,
        "master_commit": None,
        "master_build_run_id": None,
        "remote_completion_check_passed": False,
        "dependent_issues": {
            issue: {"status": "pending_merge"} for issue in REQUIRED_DEPENDENT_ISSUES
        },
        "retrospective": DEFAULT_DELIVERY_RETROSPECTIVE,
        "manual_testing_boundary": M13_MANUAL_TESTING_BOUNDARY,
        "worktree_cleanup": {
            "mode": wt["mode"],
            "repository": wt.get("repository"),
            "results": wt["results"],
        },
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
    verify_authoritative: bool = False,
    delivery_observer: Callable[..., Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run all four M13 release publication, doc/registry, read-only worktree-plan, and
    completion-evidence checks, enforcing production package qualification, exact bytewise
    --expected-target-rom binding to the qualified exact-master artifact, owner-authored
    manual-handoff comment observation, and all-registered worktree reconciliation before
    granting release_qualified=True / status='complete'."""
    repo_root = repo_root.resolve()
    manifest_res = check_m13_release_manifest(
        repo_root,
        manifest_path=manifest_path,
        package_dir=package_dir,
        base_rom_path=base_rom_path,
        expected_target_rom_path=expected_target_rom_path,
        expected_target_bytes=expected_target_bytes,
        base_contract=base_contract,
    )
    docs_res = check_m13_release_docs_and_registry(repo_root)

    preserved: list[Path] = []
    for cand in (repo_root, Path.cwd().resolve(), *preserve_worktree_paths):
        resolved = Path(cand).resolve()
        if resolved not in preserved:
            preserved.append(resolved)

    if evidence_path is not None:
        try:
            evidence_payload = json.loads(evidence_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            raise M13VerificationError(f"failed to load completion evidence {evidence_path}: {err}") from err
        stage = evidence_payload.get("stage") if isinstance(evidence_payload, Mapping) else None
        is_pre_merge = isinstance(evidence_payload, Mapping) and (
            stage == "pre_merge"
            or (
                stage is None
                and evidence_payload.get("master_commit") is None
                and evidence_payload.get("master_build_run_id") is None
                and evidence_payload.get("remote_completion_check_passed") is False
            )
        )
        authoritative_post_merge = (not is_pre_merge) and (
            verify_authoritative or delivery_observer is not None
        )
        wt_res: dict[str, Any] | None = (
            None
            if authoritative_post_merge
            else check_m13_worktree_cleanup_plan(repo_root, preserve=preserved, all_registered=False)
        )
    else:
        wt_res = check_m13_worktree_cleanup_plan(repo_root, preserve=preserved, all_registered=False)
        evidence_payload = build_pre_merge_completion_evidence(repo_root, worktree_plan=wt_res)

    completion_res = validate_m13_completion_evidence(
        evidence_payload,
        repo_root=repo_root,
        active_worktree_paths=preserved,
        verify_authoritative=verify_authoritative,
        delivery_observer=delivery_observer,
    )

    if wt_res is None:
        reconcile = completion_res.get("worktree_cleanup_reconciliation") or {}
        wt_res = reconcile.get("live_plan") or reconcile

    # Only a real --package-dir verified against production FE8U_REV0 AND bound byte-for-byte
    # to an independently qualified exact-master --expected-target-rom qualifies as a release.
    pkg_mode = manifest_res["package_qualification_mode"]
    expected_target_bound = bool(manifest_res.get("expected_target_bound"))
    expected_target_build_commit = manifest_res.get("expected_target_build_commit")
    pkg_reasons: list[str] = []
    m_ver = manifest_res["manifest_verification"]
    master_commit = completion_res.get("master_commit")

    if pkg_mode != "production_package":
        pkg_reasons.append(
            f"non-release package_qualification_mode={pkg_mode!r} (production --package-dir + FE8U rev-0 --base-rom required)"
        )
    if not manifest_res.get("production_base_verified"):
        pkg_reasons.append("production FE8U rev-0 base ROM contract not verified")
    if not manifest_res.get("m12_package_audit_passed") or not m_ver.get("roundtrip_byte_exact"):
        pkg_reasons.append("full M12 RC package directory audit and BPS roundtrip not verified")
    if not expected_target_bound:
        pkg_reasons.append(
            "reconstructed ROM bytes are not bound to an independently qualified exact-master --expected-target-rom artifact"
        )
    if master_commit is None:
        pkg_reasons.append("master_commit pending merge; cannot bind package to delivered revision")
    else:
        if not completion_res["authoritatively_verified"]:
            pkg_reasons.append(
                "master_commit has not been authoritatively verified against origin/master, Build CI, "
                "owner-authored manual-handoff comments, and all registered worktrees"
            )
        if m_ver.get("git_commit") != master_commit:
            pkg_reasons.append(
                f"package manifest git_commit ({m_ver.get('git_commit')!r}) != master_commit ({master_commit!r})"
            )
        if m_ver.get("embedded_build_commit") != master_commit:
            pkg_reasons.append(
                f"reconstructed ROM embedded build_commit ({m_ver.get('embedded_build_commit')!r}) != "
                f"master_commit ({master_commit!r})"
            )
        if expected_target_bound and expected_target_build_commit != master_commit:
            pkg_reasons.append(
                f"expected target ROM embedded build_commit ({expected_target_build_commit!r}) != "
                f"master_commit ({master_commit!r})"
            )

    release_qualified = len(pkg_reasons) == 0
    combined_pending = list(completion_res.get("pending_gates", []))
    if not release_qualified:
        combined_pending.extend(pkg_reasons)

    if completion_res["status"] == "complete" and release_qualified:
        overall_status = "complete"
        overall_publish_ready = True
    elif completion_res["status"] == "complete" and not release_qualified:
        if (
            pkg_mode == "production_package"
            and manifest_res.get("production_base_verified")
            and manifest_res.get("m12_package_audit_passed")
            and m_ver.get("roundtrip_byte_exact")
            and not expected_target_bound
            and m_ver.get("git_commit") == master_commit
            and m_ver.get("embedded_build_commit") == master_commit
        ):
            overall_status = "pending_qualified_target_binding"
        else:
            overall_status = "pending_production_package"
        overall_publish_ready = False
    else:
        overall_status = completion_res["status"]
        overall_publish_ready = False

    return {
        "status": overall_status,
        "publish_ready_for_closure": overall_publish_ready,
        "authoritatively_verified": completion_res["authoritatively_verified"],
        "package_qualification_mode": pkg_mode,
        "expected_target_bound": expected_target_bound,
        "release_qualified": release_qualified,
        "package_qualification_reasons": pkg_reasons,
        "pending_gates": combined_pending,
        "issue": M13_ISSUE,
        "case_id": M13_CASE_ID,
        "contracts": ["TEST-COPYRIGHT-PACKAGING", "TEST-REGRESSION-SUITE"],
        "release_manifest": manifest_res,
        "docs_and_registry": docs_res,
        "worktree_cleanup_plan": wt_res,
        "completion_evidence": completion_res,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Restoration of Grado M13 (#341) Release Publication & Completion-Evidence Verifier"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_man = sub.add_parser("check-manifest", help="Verify release manifest, full package dir audit, and artifact_guard")
    p_man.add_argument("--manifest", type=Path, default=None, help="Existing manifest.json to validate (metadata-only, non-release)")
    p_man.add_argument("--package-dir", type=Path, default=None, help="Existing staged RC package directory (requires --base-rom)")
    p_man.add_argument("--base-rom", type=Path, default=None, help="Local legal FE8U rev-0 base ROM (required with --package-dir)")
    p_man.add_argument(
        "--expected-target-rom",
        type=Path,
        default=None,
        help="Independently qualified exact-master primary 32 MiB ROM for bytewise target binding",
    )
    p_man.add_argument("--revision", default="HEAD", help="Git revision to scan with scripts/artifact_guard.py")

    sub.add_parser("check-docs", help="Verify registry.json, documentation-inventory.md, 5 profiles, and NOTICES/README")

    p_wt = sub.add_parser("check-worktree", help="Run read-only completed-worktree cleanup planner")
    p_wt.add_argument("--preserve", action="append", default=[], help="Additional active worktree path to preserve")
    p_wt.add_argument("--target", action="append", default=None, help="Specific registered worktree path(s) to plan")
    p_wt.add_argument("--all-registered", action="store_true", help="Assess all registered worktrees (read-only)")

    p_comp = sub.add_parser("check-completion", help="Validate completion-evidence & retrospective payload")
    p_comp.add_argument("--evidence", type=Path, default=None, help="Completion-evidence JSON file (default: pre-merge)")
    p_comp.add_argument(
        "--preserve",
        action="append",
        default=[],
        help="Active/assigned worktree path to preserve during authoritative all-registered worktree reconciliation",
    )
    p_comp.add_argument(
        "--verify-authoritative",
        action="store_true",
        help="Verify master commit, Build CI run, remote-completion-check, dependent issues, owner manual comments, and all registered worktrees authoritatively",
    )

    p_all = sub.add_parser("check-all", help="Run all M13 publication and completion-evidence checks")
    p_all.add_argument("--manifest", type=Path, default=None)
    p_all.add_argument("--package-dir", type=Path, default=None)
    p_all.add_argument("--base-rom", type=Path, default=None)
    p_all.add_argument(
        "--expected-target-rom",
        type=Path,
        default=None,
        help="Independently qualified exact-master primary 32 MiB ROM for bytewise target binding",
    )
    p_all.add_argument("--evidence", type=Path, default=None)
    p_all.add_argument(
        "--preserve",
        action="append",
        default=[],
        help="Active/assigned worktree path to preserve during authoritative all-registered worktree reconciliation",
    )
    p_all.add_argument(
        "--verify-authoritative",
        action="store_true",
        help="Verify master commit, Build CI run, remote-completion-check, dependent issues, owner manual comments, and all registered worktrees authoritatively",
    )

    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-manifest":
            out = check_m13_release_manifest(
                REPO_ROOT,
                manifest_path=args.manifest,
                package_dir=args.package_dir,
                base_rom_path=args.base_rom,
                expected_target_rom_path=args.expected_target_rom,
                revision=args.revision,
            )
        elif args.cmd == "check-docs":
            out = check_m13_release_docs_and_registry(REPO_ROOT)
        elif args.cmd == "check-worktree":
            out = check_m13_worktree_cleanup_plan(
                REPO_ROOT,
                targets=args.target,
                preserve=args.preserve,
                all_registered=args.all_registered,
            )
        elif args.cmd == "check-completion":
            if args.evidence is not None:
                payload = json.loads(args.evidence.read_text(encoding="utf-8"))
            else:
                payload = build_pre_merge_completion_evidence(REPO_ROOT)
            preserved = [REPO_ROOT, Path.cwd().resolve(), *(Path(p).resolve() for p in args.preserve)]
            out = validate_m13_completion_evidence(
                payload,
                repo_root=REPO_ROOT,
                active_worktree_paths=preserved,
                verify_authoritative=args.verify_authoritative,
            )
        else:
            out = check_m13_all(
                REPO_ROOT,
                manifest_path=args.manifest,
                package_dir=args.package_dir,
                base_rom_path=args.base_rom,
                expected_target_rom_path=args.expected_target_rom,
                evidence_path=args.evidence,
                preserve_worktree_paths=args.preserve,
                verify_authoritative=args.verify_authoritative,
            )
    except (M13VerificationError, OSError, ValueError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1

    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
