#!/usr/bin/env python3
"""Authoritative M13 (#341 / TC-GRADO-M13-001) Release Publication & Completion-Evidence verifier.

Verifies Restoration of Grado's final publication artifacts, release docs,
test-case & documentation registries, read-only completed-worktree planning,
and completion-evidence / delivery-retrospective schema across
TEST-COPYRIGHT-PACKAGING and TEST-REGRESSION-SUITE:

  1. Release Manifest & Patch-Identity Verification (verify_m13_release_manifest,
     check_m13_release_manifest, check_m13_artifact_guard):
     - Parses an M12/patch-release JSON manifest (or stages one live via
       m12/verify_m12_slice.py + scripts/modernize/bps_patch.py +
       scripts/modernize/patch_release.py), enforces exact 64-hex SHA-256
       format, non-empty artifact identities, bit-for-bit BPS patch roundtrip,
       save_compat_epoch == 256, contingency_required == False, honest
       non-bypassed beta_manual_criteria_status, and zero restricted raw
       content via scripts/artifact_guard.py --revision <rev>.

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

  3. Read-Only Completed-Worktree Cleanup Planner Integration
     (check_m13_worktree_cleanup_plan, validate_worktree_cleanup_plan):
     - Invokes scripts/workflow_pilot/worktree_cleanup.py strictly in
       read-only dry-run mode (apply=False), preserving all active/assigned
       and ambiguous workspaces, validating allocated_bytes & retained reasons,
       and rejecting any fabricated freed-byte totals or removal of active,
       dirty, or ambiguous worktrees.

  4. Completion-Evidence & Retrospective Validator
     (validate_m13_completion_evidence, build_pre_merge_completion_evidence):
     - Validates exact 40-hex master_commit, positive int master_build_run_id,
       remote_completion_check_passed == True, all dependent issues #316 and
       #328-#340 present with terminal status, populated retrospective
       sections, honest non-bypassed manual hardware/UX boundary, and clean
       worktree-cleanup evidence.
     - Returns explicit status == "pending_master_merge" when evaluated
       pre-merge rather than faking green!
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import check_docs
from scripts.modernize import bps_patch, patch_release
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
        "roundtrip_byte_exact": roundtrip_verified,
    }


def check_m13_release_manifest(
    repo_root: Path = REPO_ROOT,
    *,
    manifest_path: Path | None = None,
    package_dir: Path | None = None,
    base_rom_path: Path | None = None,
    revision: str = "HEAD",
    allow_synthetic_if_unbuilt: bool = True,
) -> dict[str, Any]:
    """Verify release manifest, BPS patch-identity roundtrip, and tracked artifact_guard on revision."""
    repo_root = repo_root.resolve()
    art_guard = check_m13_artifact_guard(repo_root, revision=revision)

    if package_dir is not None:
        pkg = package_dir.resolve()
        m_path = pkg / "manifest.json"
        if not m_path.is_file():
            raise M13VerificationError(f"missing manifest.json in package_dir: {pkg}")
        try:
            manifest = json.loads(m_path.read_text(encoding="utf-8"))
        except ValueError as err:
            raise M13VerificationError(f"malformed manifest.json in {pkg}: {err}") from err
        base_b = base_rom_path.read_bytes() if base_rom_path is not None else None
        patch_b = None
        if base_b is not None:
            p_name = manifest.get("patch_filename")
            if not isinstance(p_name, str) or not (pkg / p_name).is_file():
                raise M13VerificationError(f"missing patch file {p_name!r} in {pkg}")
            patch_b = (pkg / p_name).read_bytes()
        verified = verify_m13_release_manifest(manifest, base_bytes=base_b, patch_bytes=patch_b)
        return {
            "status": "ok",
            "contract": "TEST-COPYRIGHT-PACKAGING",
            "source_mode": "staged-package-dir",
            "manifest_verification": verified,
            "artifact_guard": art_guard,
        }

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
            "manifest_verification": verified,
            "artifact_guard": art_guard,
        }

    # Live staging & roundtrip via M12's real BPS/patch_release pipeline in a build-local scratch dir.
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
        base_bytes = base_rom_path.read_bytes()
        contract = patch_release.FE8U_REV0
        base_mode = "fe8u-rev0"
    else:
        base_bytes, contract = m12.make_synthetic_fe8u_base()
        base_mode = "synthetic-16m-ci-control"

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grado_m13_manifest_", dir=build_dir) as td_str:
        pkg_dir = Path(td_str) / "rc-package"
        manifest = m12.stage_m12_rc_package(
            base_bytes,
            target_bytes,
            pkg_dir,
            repo_root=repo_root,
            contract=contract,
            base_mode=base_mode,
            commit=commit,
        )
        patch_bytes = (pkg_dir / manifest["patch_filename"]).read_bytes()
        verified = verify_m13_release_manifest(
            manifest,
            base_bytes=base_bytes,
            patch_bytes=patch_bytes,
            expected_target_bytes=target_bytes,
        )

    return {
        "status": "ok",
        "contract": "TEST-COPYRIGHT-PACKAGING",
        "source_mode": source_mode,
        "using_real_built_primary_rom": using_real_rom,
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
    observed_paths: set[str] = set()
    allowed_decisions = {"retained", "eligible", "removed"} if allow_apply_mode else {"retained", "eligible"}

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
# 4. Completion-Evidence & Delivery-Retrospective Validator
# =============================================================================
def _validate_manual_testing_boundary(boundary: Any, *, label: str) -> None:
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
    if boundary.get("handoff_schema") != ".github/manual-testing-handoff.json":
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
    else:
        owner_ev = boundary.get("owner_evidence_url")
        if not isinstance(owner_ev, str) or not owner_ev.startswith("https://github.com/"):
            raise M13VerificationError(
                f"{label}.recorded_by_owner=True requires a real GitHub owner_evidence_url"
            )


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
    active_worktree_paths: Sequence[str | Path] = (),
    dirty_or_ambiguous_worktree_paths: Sequence[str | Path] = (),
) -> dict[str, Any]:
    """Validate a structured M13 completion-evidence payload.

    Returns explicit {"status": "pending_master_merge", ...} when evaluated pre-merge
    (master_commit is None, master_build_run_id is None, remote_completion_check_passed is False)
    rather than faking green! Raises M13VerificationError on any fabricated/malformed field,
    missing dependent issue, bypassed manual hardware/UX claim, missing retrospective section,
    fabricated freed-byte total, or unsafe worktree-cleanup decision."""
    if not isinstance(payload, Mapping):
        raise M13VerificationError("completion evidence payload must be a JSON object")
    _reject_fabricated_freed_bytes(payload, path_label="completion_evidence")

    # Always validate retrospective, manual boundary, and worktree cleanup regardless of stage.
    retro_counts = _validate_retrospective(payload.get("retrospective"))
    _validate_manual_testing_boundary(payload.get("manual_testing_boundary"), label="manual_testing_boundary")

    wt_section = payload.get("worktree_cleanup")
    if wt_section is not None:
        allow_apply = payload.get("stage") == "post_merge"
        validate_worktree_cleanup_plan(
            wt_section,
            active_paths=active_worktree_paths,
            dirty_or_ambiguous_paths=dirty_or_ambiguous_worktree_paths,
            allow_apply_mode=allow_apply,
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

        return {
            "status": "pending_master_merge",
            "publish_ready_for_closure": False,
            "master_commit": None,
            "master_build_run_id": None,
            "remote_completion_check_passed": False,
            "dependent_issues_checked": len(REQUIRED_DEPENDENT_ISSUES),
            "pending_dependent_issues": non_terminal,
            "retrospective_sections": retro_counts,
            "manual_testing_bypassed": False,
            "pending_gates": [
                "merge candidate PR to master",
                "automatic consolidated Build CI success on exact master commit",
                "make remote-completion-check on clean pushed master",
                "terminal closure of dependent issues #316 and #328-#340",
                "coordinator post-merge eligible completed-worktree cleanup",
            ],
        }

    # Post-merge complete validation: EVERY completion gate must hold strictly!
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

    return {
        "status": "complete",
        "publish_ready_for_closure": True,
        "master_commit": valid_master_sha,
        "master_build_run_id": master_run_id,
        "remote_completion_check_passed": True,
        "dependent_issues_checked": len(REQUIRED_DEPENDENT_ISSUES),
        "pending_dependent_issues": [],
        "retrospective_sections": retro_counts,
        "manual_testing_bypassed": False,
        "manual_testing_recorded_by_owner": payload["manual_testing_boundary"]["recorded_by_owner"],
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
    evidence_path: Path | None = None,
) -> dict[str, Any]:
    """Run all four M13 release publication, doc/registry, read-only worktree-plan, and
    completion-evidence checks."""
    repo_root = repo_root.resolve()
    manifest_res = check_m13_release_manifest(
        repo_root,
        manifest_path=manifest_path,
        package_dir=package_dir,
        base_rom_path=base_rom_path,
    )
    docs_res = check_m13_release_docs_and_registry(repo_root)
    wt_res = check_m13_worktree_cleanup_plan(repo_root)

    if evidence_path is not None:
        try:
            evidence_payload = json.loads(evidence_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            raise M13VerificationError(f"failed to load completion evidence {evidence_path}: {err}") from err
    else:
        evidence_payload = build_pre_merge_completion_evidence(repo_root, worktree_plan=wt_res)

    completion_res = validate_m13_completion_evidence(
        evidence_payload,
        active_worktree_paths=[repo_root, Path.cwd().resolve()],
    )
    return {
        "status": completion_res["status"],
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

    p_man = sub.add_parser("check-manifest", help="Verify release manifest, BPS roundtrip, and artifact_guard")
    p_man.add_argument("--manifest", type=Path, default=None, help="Existing manifest.json to validate")
    p_man.add_argument("--package-dir", type=Path, default=None, help="Existing staged RC package directory")
    p_man.add_argument("--base-rom", type=Path, default=None, help="Optional local legal FE8U rev-0 base ROM")
    p_man.add_argument("--revision", default="HEAD", help="Git revision to scan with scripts/artifact_guard.py")

    sub.add_parser("check-docs", help="Verify registry.json, documentation-inventory.md, 5 profiles, and NOTICES/README")

    p_wt = sub.add_parser("check-worktree", help="Run read-only completed-worktree cleanup planner")
    p_wt.add_argument("--preserve", action="append", default=[], help="Additional active worktree path to preserve")
    p_wt.add_argument("--target", action="append", default=None, help="Specific registered worktree path(s) to plan")
    p_wt.add_argument("--all-registered", action="store_true", help="Assess all registered worktrees (read-only)")

    p_comp = sub.add_parser("check-completion", help="Validate completion-evidence & retrospective payload")
    p_comp.add_argument("--evidence", type=Path, default=None, help="Completion-evidence JSON file (default: pre-merge)")

    p_all = sub.add_parser("check-all", help="Run all M13 publication and completion-evidence checks")
    p_all.add_argument("--manifest", type=Path, default=None)
    p_all.add_argument("--package-dir", type=Path, default=None)
    p_all.add_argument("--base-rom", type=Path, default=None)
    p_all.add_argument("--evidence", type=Path, default=None)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-manifest":
            out = check_m13_release_manifest(
                REPO_ROOT,
                manifest_path=args.manifest,
                package_dir=args.package_dir,
                base_rom_path=args.base_rom,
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
            out = validate_m13_completion_evidence(payload, active_worktree_paths=[REPO_ROOT, Path.cwd().resolve()])
        else:
            out = check_m13_all(
                REPO_ROOT,
                manifest_path=args.manifest,
                package_dir=args.package_dir,
                base_rom_path=args.base_rom,
                evidence_path=args.evidence,
            )
    except (M13VerificationError, OSError, ValueError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1

    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
