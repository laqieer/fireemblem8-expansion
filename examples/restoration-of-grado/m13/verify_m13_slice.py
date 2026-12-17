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
_COMMENT_KV_RE = re.compile(r"^\s*(?:[-*+]\s+)?(?:\*\*|__|`)?([a-z][a-z0-9_]*)(?::(?:\*\*|__|`)?|(?:\*\*|__|`)?\s*[:=])\s*(.+?)\s*$")
_STEPS_HEADER_RE = re.compile(r"^\s*(?:[-*+]\s+|#{1,6}\s+)?(?:\*\*|__|`)?steps(?::(?:\*\*|__|`)?|(?:\*\*|__|`)?\s*[:=])\s*(.*?)\s*$")
_NUMBERED_STEP_RE = re.compile(r"^\s*([1-9][0-9]*)\.\s+(.+?)\s*$")
_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*\n(.*?)\n```", re.DOTALL | re.IGNORECASE)
_HANDOFF_COMMENT_KEYS = frozenset({
    "case_id", "commit", "outcome", "actual_result", "evidence_url", "merge_hold",
    "closure_hold", "mention", "positive_artifact_path", "positive_artifact_sha256",
    "control_artifact_path", "control_artifact_sha256", "environment", "clean_state",
    "steps", "expected", "requested_judgment",
})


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
    release_qualified: bool, audit_passed: bool, file_identities: dict[str, Any] | None,
    verified: dict[str, Any], art_guard: dict[str, Any], extra: Mapping[str, Any] = (),
) -> dict[str, Any]:
    out = {
        "status": "ok", "contract": "TEST-COPYRIGHT-PACKAGING", "source_mode": source_mode,
        "package_qualification_mode": pkg_mode, "qualification_status": qual_status,
        "production_base_verified": prod_base, "expected_target_bound": target_bound,
        "expected_target_sha256": target_sha, "expected_target_build_commit": target_commit,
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
        rel_qual = is_prod_pkg and target_bound
        qual_status = "qualified" if rel_qual else ("pending_qualified_target_binding" if is_prod_pkg else "non_release")
        return _manifest_check_result(
            source_mode="staged-package-dir",
            pkg_mode="production_package" if is_prod_pkg else "synthetic_fixture",
            qual_status=qual_status, prod_base=is_prod_base, target_bound=target_bound,
            target_sha=patch_release.sha256(resolved_target) if target_bound else None,
            target_commit=reconstructed_meta["build_commit"] if target_bound else None,
            release_qualified=rel_qual, audit_passed=True, file_identities=file_identities,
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
            source_mode="manifest-json", pkg_mode="metadata_only", qual_status="non_release",
            prod_base=False, target_bound=False, target_sha=None, target_commit=None,
            release_qualified=False, audit_passed=False, file_identities=None,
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
        source_mode=source_mode, pkg_mode=pkg_mode, qual_status="non_release", prod_base=is_prod_base,
        target_bound=False, target_sha=None, target_commit=None, release_qualified=False, audit_passed=True,
        file_identities=None, verified=verified, art_guard=art_guard, extra={"using_real_built_primary_rom": using_real_rom},
    )


# =============================================================================
# 2. Player / Source-Build / Notices / Registry Structural Verification
# =============================================================================
def check_m13_release_docs_and_registry(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Validate registry.json, documentation-inventory.md, 5 Grado profiles, font & portrait
    provenance manifests, complete 32-issue dependency documentation, and NOTICES/README."""
    repo_root = repo_root.resolve()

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
    m13_text = (repo_root / M13_DOC_REL).read_text(encoding="utf-8")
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
    for slot in ("ja.system", "ja.talk", "zh-Hans.system", "zh-Hans.talk"):
        entry = font_assets.get(slot)
        if not isinstance(entry, dict) or entry["source_priority"]["fehrr_glyph_count"] + entry["source_priority"]["febuilder_fallback_glyph_count"] != entry["glyph_count"]:
            raise M13VerificationError(f"invalid font slot {slot!r} in {FONT_MANIFEST_REL}")
        total_glyphs += entry["glyph_count"]
        total_fehrr += entry["source_priority"]["fehrr_glyph_count"]
        total_fallback += entry["source_priority"]["febuilder_fallback_glyph_count"]
    aligned_font_bytes = font_manifest.get("rom_budget", {}).get("total_aligned_bytes")
    if not _is_strict_int(aligned_font_bytes) or aligned_font_bytes <= 0:
        raise M13VerificationError(f"invalid total_aligned_bytes in {FONT_MANIFEST_REL}")

    asset_manifest = json.loads((repo_root / ASSET_MANIFEST_REL).read_text(encoding="utf-8"))
    portrait_assets = {a["id"]: a for a in asset_manifest.get("assets", []) if isinstance(a, dict) and a.get("kind") == "formatted-portrait-package"}
    generated_portraits = aliased_portraits = 0
    for pid, asset in portrait_assets.items():
        meta_rel = next((s for s in asset.get("sources", []) if s.endswith("metadata.json")), None)
        if meta_rel is None or not (repo_root / meta_rel).is_file():
            raise M13VerificationError(f"portrait {pid} missing metadata.json")
        mode = json.loads((repo_root / meta_rel).read_text(encoding="utf-8")).get("alias", {}).get("mode", "generated")
        if mode == "existing-components":
            aliased_portraits += 1
        elif mode == "generated":
            generated_portraits += 1
        else:
            raise M13VerificationError(f"unexpected portrait alias mode {mode!r} for {pid}")
    for pid, char_code in REQUIRED_EARLY_ORIGINAL_PORTRAITS:
        origin = portrait_assets.get(pid, {}).get("provenance", {}).get("origin", "")
        if pid not in portrait_assets or "#534" not in origin or char_code not in origin:
            raise M13VerificationError(f"portrait {pid} missing or lacks #534/{char_code} attribution")

    notices_text = (repo_root / NOTICES_REL).read_text(encoding="utf-8")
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
    registered_sorted: list[str] = []
    validated_live: dict[str, Any] | None = None
    observed_removed: dict[str, Mapping[str, Any]] = {}

    if not isinstance(wt_observation, Mapping):
        blockers.append("authoritative all-registered worktree_cleanup observation missing")
    else:
        if isinstance(wt_observation.get("error"), str) and wt_observation["error"].strip():
            blockers.append(f"authoritative worktree_cleanup observation failed: {wt_observation['error'].strip()}")

        raw_reg = wt_observation.get("registered_worktrees")
        if not isinstance(raw_reg, list) or not raw_reg or not all(isinstance(p, str) and p and Path(p).is_absolute() for p in raw_reg) or len(set(raw_reg)) != len(raw_reg):
            blockers.append("authoritative registered_worktrees list missing or malformed")
            reg_set: set[str] = set()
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
                    observed_removed = {r["path"]: r for r in v_apply["results"] if r["decision"] == "removed"}
            except M13VerificationError as err:
                blockers.append(f"authoritative observed_apply_report invalid: {err}")

        if validated_live is not None and reg_set:
            live_by_path = {r["path"]: r for r in validated_live["results"]}
            if unassessed := sorted(reg_set - set(live_by_path)):
                blockers.append("live planner omitted registered worktree(s): " + ", ".join(unassessed))
            if extra_live := sorted(set(live_by_path) - reg_set):
                blockers.append("live planner included unregistered path(s): " + ", ".join(extra_live))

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

    for sub_elig in submitted_plan.get("unapplied_eligible_paths", ()):
        if sub_elig not in live_eligible:
            live_eligible.append(sub_elig)
        blockers.append(f"submitted worktree_cleanup report has unapplied 'eligible' target {sub_elig}")

    return {
        "verified": len(blockers) == 0, "mode": "authoritative_all_registered", "registered_worktrees": registered_sorted,
        "live_plan": validated_live, "missing_from_report": missing_from_report, "live_eligible_worktrees": live_eligible,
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
        act, comp = raw["activation"], raw["completion"]["comment"]
        contract = {
            "schema": raw["schema"], "waiting_label": act["label"], "owner_login": act["assignee"].strip(),
            "activation_mention": act["comment"]["mention"].strip(), "activation_fields": dict(act["comment"]["fields"]),
            "completion_fields": dict(comp["fields"]), "bind_to_activation_fields": tuple(comp["bind_to_activation_fields"]),
            "accepted_shapes": tuple(comp["fields"]["evidence_url"]["accepted_shapes"]),
            "allowed_outcomes": frozenset(comp["fields"]["outcome"]["enum"]), "accepted_outcome": comp["cleanup_allowed_outcome"],
        }
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
        raise M13VerificationError(f"malformed {MANUAL_HANDOFF_CONTRACT_REL}: {err}") from err
    if not contract["owner_login"] or not contract["activation_mention"] or not {"case_id", "commit"}.issubset(contract["bind_to_activation_fields"]):
        raise M13VerificationError(f"{MANUAL_HANDOFF_CONTRACT_REL} missing required owner/mention/binding fields")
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


def _normalize_comment_field(key: str, raw_val: Any) -> Any:
    if key in ("merge_hold", "closure_hold"):
        if type(raw_val) is bool:
            return raw_val
        if isinstance(raw_val, str) and (low := _strip_md_scalar(raw_val).lower()) in ("true", "false"):
            return low == "true"
        return raw_val
    if key == "steps" and isinstance(raw_val, list):
        return [_strip_md_scalar(x) if isinstance(x, str) else x for x in raw_val]
    return _strip_md_scalar(raw_val) if isinstance(raw_val, str) else raw_val


def _parse_handoff_comment_body(body: Any, *, mention: str = "@laqieer") -> tuple[dict[str, Any], list[str]]:
    """Parse raw JSON, fenced JSON, or Markdown key:value + numbered `steps:` while ignoring blockquotes."""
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
            obj = json.loads(text)
        except ValueError:
            return
        if isinstance(obj, Mapping) and any(k in _HANDOFF_COMMENT_KEYS for k in obj):
            for k, v in obj.items():
                if isinstance(k, str):
                    _record(k, v)

    stripped = body.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        _ingest_json(stripped)
    for m_json in _FENCED_JSON_RE.finditer(body):
        if (blk := m_json.group(1).strip()).startswith("{") and blk.endswith("}"):
            _ingest_json(blk)

    in_fence = collecting_steps = False
    collected_steps: list[str] = []
    expected_num = 1
    non_quote_lines: list[str] = []

    def _flush_steps() -> None:
        nonlocal collecting_steps, collected_steps, expected_num
        if collecting_steps and collected_steps:
            _record("steps", list(collected_steps))
        collecting_steps, collected_steps, expected_num = False, [], 1

    for raw_line in body.splitlines():
        l_strip = raw_line.lstrip()
        if l_strip.startswith("```"):
            _flush_steps()
            in_fence = not in_fence
            continue
        if in_fence or l_strip.startswith(">"):
            continue
        non_quote_lines.append(raw_line)
        if collecting_steps:
            if not l_strip:
                if collected_steps:
                    _flush_steps()
                continue
            if (m_step := _NUMBERED_STEP_RE.match(raw_line)) is not None:
                step_num = int(m_step.group(1))
                if step_num != expected_num:
                    errors.append(f"steps numbered list out of sequence: expected {expected_num}, got {step_num}")
                collected_steps.append(_strip_md_scalar(m_step.group(2)))
                expected_num = step_num + 1
                continue
            _flush_steps()
        if (m_sh := _STEPS_HEADER_RE.match(raw_line)) is not None:
            trailing = m_sh.group(1).strip()
            if not trailing:
                collecting_steps, collected_steps, expected_num = True, [], 1
            elif (m_in := _NUMBERED_STEP_RE.match(trailing)) is not None and int(m_in.group(1)) == 1:
                collecting_steps, collected_steps, expected_num = True, [_strip_md_scalar(m_in.group(2))], 2
            else:
                errors.append("steps must be formatted as a numbered list (1. ...)")
            continue
        if (m_kv := _COMMENT_KV_RE.match(raw_line)) is not None:
            _record(m_kv.group(1), m_kv.group(2))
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


def _comment_sort_key(comment: Mapping[str, Any]) -> tuple[datetime, int] | None:
    ts, cid = _parse_iso_timestamp(comment.get("created_at")), comment.get("id")
    return (ts, cid) if (ts is not None and _is_strict_int(cid) and cid > 0) else None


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
        reasons.append(f"{prefix}case_id={fields['case_id']!r} != criterion case_id={expected_case_id!r}")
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
    return reasons


def _comment_kind(comment: Mapping[str, Any]) -> str:
    kind = comment.get("kind")
    if kind in ("issue_comment", "pull_review_comment"):
        return kind
    url_s = str(comment.get("html_url") or comment.get("url") or "")
    return "pull_review_comment" if "#discussion_r" in url_s else "issue_comment"


def _comment_strictly_after(
    a_key: tuple[datetime, int], a_kind: str, b_key: tuple[datetime, int], b_kind: str
) -> bool:
    """Return True iff comment A is provably strictly newer than comment B (same-second ties across
    distinct GitHub comment ID spaces are incomparable and therefore fail closed)."""
    return a_key[0] > b_key[0] or (a_key[0] == b_key[0] and a_kind == b_kind and a_key[1] > b_key[1])


def _validate_activation_comment(
    act: Any, *, comp_id: int, comp_target: int, comp_key: tuple[datetime, int] | None,
    comp_fields: Mapping[str, Any], master_commit: str, contract: Mapping[str, Any],
    comp_kind: str = "issue_comment",
) -> tuple[bool, tuple[datetime, int] | None, list[str]]:
    """Validate the COMPLETE .github/manual-testing-handoff.json activation contract including
    distinct positive & control artifact paths and SHA-256 digests."""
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

    pos_p, ctrl_p = act_fields.get("positive_artifact_path"), act_fields.get("control_artifact_path")
    pos_h, ctrl_h = act_fields.get("positive_artifact_sha256"), act_fields.get("control_artifact_sha256")
    if isinstance(pos_p, str) and isinstance(ctrl_p, str) and posixpath.normpath(pos_p.strip().replace("\\", "/")) == posixpath.normpath(ctrl_p.strip().replace("\\", "/")):
        reasons.append("activation comment positive_artifact_path and control_artifact_path must be distinct")
    if isinstance(pos_h, str) and isinstance(ctrl_h, str) and pos_h == ctrl_h:
        reasons.append("activation comment positive_artifact_sha256 and control_artifact_sha256 must be distinct")

    act_key = _comment_sort_key(act)
    if act_key is None:
        reasons.append("activation comment missing valid created_at timestamp")
    elif comp_key is not None and not _comment_strictly_after(comp_key, comp_kind, act_key, act_kind):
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
) -> tuple[int | None, list[str]]:
    """Chronologically reconcile activation and ALL owner completion results on the target issue/PR
    so any later owner rejection overrides an earlier acceptance (even with explicit activation URL)."""
    blockers: list[str] = []
    comp_id, comp_target, comp_key = comp["id"], comp["target_number"], _comment_sort_key(comp)
    comp_kind = _comment_kind(comp)
    comp_ident = (comp_kind, comp_id)
    if comp_key is None:
        return None, ["observed completion comment missing valid created_at timestamp"]
    if not isinstance(timeline_comments, list):
        return None, [f"missing issue/PR #{comp_target} timeline comments required to reconcile subsequent owner rejections"]

    by_ident: dict[tuple[str, int], Mapping[str, Any]] = {}
    for raw_c in (*timeline_comments, comp):
        if isinstance(raw_c, Mapping) and raw_c.get("target_number") in (None, comp_target) and _is_strict_int(raw_c.get("id")) and raw_c["id"] > 0:
            by_ident.setdefault((_comment_kind(raw_c), raw_c["id"]), raw_c)

    owner_low, comp_case_id = contract["owner_login"].lower(), comp_fields.get("case_id")
    owner_results: list[tuple[tuple[datetime, int], str, int, str]] = []
    for (ckind, cid), item in by_ident.items():
        if not isinstance(item.get("author"), str) or item["author"].strip().lower() != owner_low:
            continue
        cf, c_errs = _parse_handoff_comment_body(item.get("body"), mention=contract["activation_mention"])
        if cf.get("case_id") == comp_case_id and cf.get("commit") == master_commit:
            if any("outcome" in e for e in c_errs):
                blockers.append(f"owner comment #{cid} on issue/PR #{comp_target} has conflicting outcome declarations")
                continue
            if cf.get("outcome") in contract["allowed_outcomes"]:
                if (ck := _comment_sort_key(item)) is None:
                    if cf["outcome"] == "rejected":
                        blockers.append(f"owner rejection comment #{cid} on issue/PR #{comp_target} missing valid created_at")
                else:
                    owner_results.append((ck, ckind, cid, cf["outcome"]))

    owner_results.sort(key=lambda r: (r[0][0], 1 if r[3] == "rejected" else 0, r[0][1], r[1]))
    if owner_results:
        _, _, latest_cid, latest_out = owner_results[-1]
        if latest_out != contract["accepted_outcome"]:
            blockers.append(f"latest owner manual-testing result on issue/PR #{comp_target} is {latest_out!r} (comment #{latest_cid}); hold retained")
        if later_rej := [
            cid for k, kind, cid, out in owner_results
            if out == "rejected" and (kind, cid) != comp_ident and not _comment_strictly_after(comp_key, comp_kind, k, kind)
        ]:
            blockers.append(f"selected acceptance comment #{comp_id} superseded by subsequent owner rejection comment(s) {later_rej}")

    prior_rej = [
        (k, kind, cid) for k, kind, cid, out in owner_results
        if out == "rejected" and _comment_strictly_after(comp_key, comp_kind, k, kind)
    ]
    latest_prior_rej = prior_rej[-1] if prior_rej else None

    obs_act_id: int | None = None
    if explicit_act is not None:
        _, act_key, act_reasons = _validate_activation_comment(
            explicit_act, comp_id=comp_id, comp_target=comp_target, comp_key=comp_key,
            comp_fields=comp_fields, master_commit=master_commit, contract=contract, comp_kind=comp_kind,
        )
        if act_reasons:
            blockers.extend(act_reasons)
        elif latest_prior_rej and act_key and not _comment_strictly_after(
            act_key, _comment_kind(explicit_act), latest_prior_rej[0], latest_prior_rej[1]
        ):
            blockers.append(f"explicit activation #{explicit_act.get('id')} predates owner rejection #{latest_prior_rej[2]}; fresh activation required")
        else:
            obs_act_id = explicit_act.get("id")
    else:
        valid_acts: list[tuple[tuple[datetime, int], str, int]] = []
        near_misses: list[str] = []
        for ident, cand in by_ident.items():
            if ident == comp_ident:
                continue
            cand_kind, cid = ident
            is_act, ak, creasons = _validate_activation_comment(
                cand, comp_id=comp_id, comp_target=comp_target, comp_key=comp_key,
                comp_fields=comp_fields, master_commit=master_commit, contract=contract, comp_kind=comp_kind,
            )
            if not creasons and ak is not None:
                valid_acts.append((ak, cand_kind, cid))
            elif is_act:
                near_misses.extend(creasons)
        valid_acts.sort(key=lambda r: (r[0][0], r[0][1], r[1]))
        eligible = (
            [r for r in valid_acts if _comment_strictly_after(r[0], r[1], latest_prior_rej[0], latest_prior_rej[1])]
            if latest_prior_rej else valid_acts
        )
        if eligible:
            obs_act_id = eligible[-1][2]
        elif valid_acts and latest_prior_rej:
            blockers.append(f"no fresh activation comment after owner rejection #{latest_prior_rej[2]} on issue/PR #{comp_target}")
        elif near_misses:
            blockers.append(f"no valid activation comment on issue/PR #{comp_target}: " + "; ".join(near_misses[:6]))
        else:
            blockers.append(f"no matching activation comment on issue/PR #{comp_target} for ({comp_case_id!r}, {master_commit!r})")
    return obs_act_id, blockers


def _evaluate_observed_criterion(
    entry: Mapping[str, Any], obs_entry: Any, *, master_commit: str | None, contract: Mapping[str, Any]
) -> tuple[int | None, str | None, int | None, list[str]]:
    if not isinstance(obs_entry, Mapping):
        return None, None, None, ["missing authoritative GitHub comment observation for criterion"]
    blockers: list[str] = []
    if isinstance(obs_entry.get("error"), str) and obs_entry["error"].strip():
        blockers.append(obs_entry["error"].strip())
    comp = obs_entry.get("completion_comment")
    if not isinstance(comp, Mapping):
        return None, None, None, blockers or ["observed GitHub completion comment missing or could not be fetched"]

    comp_id, comp_target = comp.get("id"), comp.get("target_number")
    obs_comp_id = comp_id if _is_strict_int(comp_id) else None
    if not _is_strict_int(comp_id) or comp_id <= 0:
        blockers.append("observed completion comment missing valid id")
    if not _is_strict_int(comp_target) or comp_target <= 0:
        blockers.append("observed completion comment missing valid issue/PR target_number")

    comp_url = entry.get("completion_comment_url")
    if exp := _parse_github_comment_url(comp_url or entry.get("evidence_url"), expected_repo=str(comp.get("repo") or "laqieer/fireemblem8-expansion")):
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
            comp_fields, expected_case_id=entry.get("case_id"), master_commit=master_commit,
            contract=contract, prefix="observed completion comment ",
        )
    )
    if comp_url is not None and comp_url != entry.get("evidence_url") and comp_fields.get("evidence_url") != entry.get("evidence_url"):
        blockers.append(f"observed completion comment evidence_url={comp_fields.get('evidence_url')!r} != criterion evidence_url={entry.get('evidence_url')!r}")

    for ek in ("activation_error", "timeline_error"):
        if isinstance(obs_entry.get(ek), str) and obs_entry[ek].strip():
            blockers.append(obs_entry[ek].strip())

    obs_act_id: int | None = None
    if _is_strict_int(comp_id) and _is_strict_int(comp_target) and master_commit is not None and not obs_entry.get("activation_error") and not obs_entry.get("timeline_error"):
        obs_act_id, tl_blockers = _reconcile_criterion_timeline(
            comp, obs_entry.get("activation_comment"), obs_entry.get("issue_comments"),
            comp_fields=comp_fields, master_commit=master_commit, contract=contract,
        )
        blockers.extend(tl_blockers)
    return obs_comp_id, (author if isinstance(author, str) else None), obs_act_id, blockers


def _evaluate_manual_handoff(
    boundary: Mapping[str, Any], *, master_commit: str | None, repo_root: Path = REPO_ROOT,
    label: str = "manual_testing_boundary", authoritative_observations: Mapping[str, Any] | None = None,
    require_authoritative: bool = False,
) -> dict[str, Any]:
    _validate_manual_testing_boundary(boundary, label=label)
    contract = _load_manual_handoff_contract(repo_root)
    if boundary.get("waiting_label") not in (None, contract["waiting_label"]):
        raise M13VerificationError(f"{label}.waiting_label={boundary.get('waiting_label')!r} != {contract['waiting_label']!r}")

    schema_blockers: list[str] = [] if boundary["recorded_by_owner"] else ["recorded_by_owner is False (manual hardware and visual/audio/UX handoff still open)"]
    auth_blockers: list[str] = []
    criteria_summary: dict[str, dict[str, Any]] = {}
    criteria_map = boundary.get("criteria")
    comment_shapes = ("repository_issue_comment", "repository_pull_comment", "repository_pull_review")

    for cname in REQUIRED_MANUAL_CRITERIA:
        entry = criteria_map.get(cname) if isinstance(criteria_map, Mapping) else None
        if not isinstance(entry, Mapping):
            criteria_summary[cname] = {"schema_valid": False, "authoritatively_verified": False, "verified": False, "recorded_by_owner": False, "outcome": None, "evidence_url_shape": None, "blockers": ["missing criterion entry"]}
            schema_blockers.append(f"{cname}: missing criterion entry")
            continue

        csb: list[str] = []
        if entry.get("bypassed") is not False:
            csb.append("bypassed must be explicitly False")
        if entry.get("recorded_by_owner") is not True:
            csb.append("recorded_by_owner is not True")
        csb.extend(_validate_completion_fields(entry, expected_case_id=None, master_commit=master_commit, contract=contract))
        for url_field in ("completion_comment_url", "activation_comment_url"):
            if entry.get(url_field) is not None and _match_github_evidence_url(entry[url_field], comment_shapes) is None:
                csb.append(f"{url_field} {entry[url_field]!r} is not an accepted comment URL")

        obs_cid = obs_auth = obs_aid = None
        if not require_authoritative:
            cab = ["owner-authored completion and activation GitHub comments not authoritatively observed"]
        elif not isinstance(authoritative_observations, Mapping):
            cab = ["authoritative GitHub manual-handoff comment observations missing"]
        else:
            obs_cid, obs_auth, obs_aid, cab = _evaluate_observed_criterion(
                entry, authoritative_observations.get(cname), master_commit=master_commit, contract=contract
            )

        c_schema_ok = len(csb) == 0 and boundary["recorded_by_owner"]
        c_auth_ok = require_authoritative and c_schema_ok and len(cab) == 0
        criteria_summary[cname] = {
            "schema_valid": c_schema_ok, "authoritatively_verified": c_auth_ok, "verified": c_auth_ok,
            "recorded_by_owner": entry.get("recorded_by_owner") is True, "outcome": entry.get("outcome"),
            "commit": entry.get("commit"), "evidence_url_shape": _match_github_evidence_url(entry.get("evidence_url"), contract["accepted_shapes"]),
            "observed_completion_comment_id": obs_cid, "observed_completion_author": obs_auth,
            "observed_activation_comment_id": obs_aid, "blockers": csb + cab,
        }
        schema_blockers.extend(f"{cname}: {m}" for m in csb)
        auth_blockers.extend(f"{cname}: {m}" for m in cab)

    schema_valid = len(schema_blockers) == 0
    auth_verified = require_authoritative and schema_valid and len(auth_blockers) == 0
    return {
        "schema": contract["schema"], "waiting_label": contract["waiting_label"], "owner_login": contract["owner_login"],
        "recorded_by_owner": boundary["recorded_by_owner"], "schema_valid": schema_valid,
        "authoritatively_verified": auth_verified, "verified": auth_verified, "criteria": criteria_summary,
        "schema_blockers": schema_blockers, "authoritative_blockers": auth_blockers, "blockers": schema_blockers + auth_blockers,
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
        {"id": obj["id"], "kind": parsed["kind"], "url": url, "html_url": html_url, "repo": repo_name, "target_number": t_num,
         "author": user.get("login") if isinstance(user, Mapping) else None, "body": obj.get("body"), "created_at": obj.get("created_at")},
        parsed, None,
    )


def _normalize_timeline_comment(
    item: Mapping[str, Any], *, repo_name: str, target_number: int, kind: str
) -> dict[str, Any]:
    return {
        "id": item.get("id"), "kind": kind, "html_url": item.get("html_url"), "repo": repo_name,
        "target_number": target_number,
        "author": item["user"].get("login") if isinstance(item.get("user"), Mapping) else None,
        "body": item.get("body"), "created_at": item.get("created_at"),
    }


def _timeline_sort_key(item: Mapping[str, Any]) -> tuple[int, datetime, int, str]:
    ts = _parse_iso_timestamp(item.get("created_at"))
    cid = item["id"] if _is_strict_int(item.get("id")) else 0
    kind = _comment_kind(item)
    if ts is None:
        return (1, datetime.max.replace(tzinfo=timezone.utc), cid, kind)
    return (0, ts, cid, kind)


def _observe_manual_criteria(
    api: worktree_cleanup.GitHub, repo_name: str, manual_testing_boundary: Mapping[str, Any] | None
) -> dict[str, dict[str, Any]]:
    """Observe owner completion comments, optional explicit activations, AND ALWAYS the complete
    chronological issue/PR comment timeline (merging both issue comments and PR review comments for
    every PR target regardless of URL/anchor shape) so later owner rejections cannot be hidden."""
    out: dict[str, dict[str, Any]] = {}
    criteria_map = manual_testing_boundary.get("criteria") if isinstance(manual_testing_boundary, Mapping) else None
    timeline_cache: dict[int, tuple[list[dict[str, Any]] | None, str | None]] = {}

    for cname in REQUIRED_MANUAL_CRITERIA:
        entry = criteria_map.get(cname) if isinstance(criteria_map, Mapping) else None
        if not isinstance(entry, Mapping):
            out[cname] = {"completion_comment": None, "activation_comment": None, "issue_comments": None, "error": "missing manual criterion entry to observe on GitHub"}
            continue
        comp_rec, comp_parsed, comp_err = _fetch_github_comment(
            api, repo_name, entry.get("completion_comment_url") or entry.get("evidence_url"), role="completion"
        )
        if comp_err or comp_rec is None or comp_parsed is None:
            out[cname] = {"completion_comment": None, "activation_comment": None, "issue_comments": None, "error": comp_err or "completion comment observation failed"}
            continue

        t_num = comp_parsed["target_number"]
        if t_num not in timeline_cache:
            try:
                is_pr = (
                    comp_parsed["target_type"] == "pull"
                    or comp_parsed["kind"] == "pull_review_comment"
                    or str(comp_rec.get("html_url") or "").startswith(f"https://github.com/{repo_name}/pull/{t_num}#")
                )
                if not is_pr:
                    target_obj = api.get(f"repos/{repo_name}/issues/{t_num}")
                    if not isinstance(target_obj, Mapping) or target_obj.get("number") != t_num:
                        raise ValueError(f"issue/PR #{t_num} metadata response malformed")
                    is_pr = "pull_request" in target_obj and target_obj["pull_request"] is not None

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
                timeline_cache[t_num] = (merged, None)
            except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
                timeline_cache[t_num] = (None, f"failed to fetch issue/PR #{t_num} timeline comments: {err}")
        t_comments, t_err = timeline_cache[t_num]

        act_rec = act_err = None
        if (act_url := entry.get("activation_comment_url")) is not None:
            act_rec, act_parsed, act_err = _fetch_github_comment(api, repo_name, act_url, role="activation")
            if act_err is None and act_parsed is not None and act_parsed["target_number"] != t_num:
                act_err, act_rec = f"activation comment URL targets issue/PR #{act_parsed['target_number']}, not #{t_num}", None

        out[cname] = {
            "completion_comment": comp_rec, "activation_comment": act_rec,
            "activation_error": act_err, "timeline_error": t_err, "issue_comments": t_comments, "error": None,
        }
    return out


def observe_m13_authoritative_delivery(
    repo_root: Path,
    expected_master_commit: str,
    expected_build_run_id: int,
    *,
    manual_testing_boundary: Mapping[str, Any] | None = None,
    preserve_worktree_paths: Sequence[str | Path] = (),
    observed_worktree_apply_report: Mapping[str, Any] | None = None,
    github_adapter: worktree_cleanup.GitHub | None = None,
) -> dict[str, Any]:
    """Observe live local Git, GitHub master ref/Build CI/32 dependent issues/manual timelines/
    releases, all-registered worktree cleanup state, and `make remote-completion-check`."""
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

    github_master_sha: str | None = None
    master_build_run: dict[str, Any] | None = None
    observed_issues: dict[str, dict[str, Any]] = {}
    manual_obs: dict[str, dict[str, Any]] = {}
    apply_copy = dict(observed_worktree_apply_report) if isinstance(observed_worktree_apply_report, Mapping) else None
    wt_obs: dict[str, Any] = {
        "registered_worktrees": [], "coordinator_path": str(repo_root), "preserved_paths": [],
        "live_plan": None, "observed_apply_report": apply_copy, "error": "not observed",
    }
    rel_obs: dict[str, Any] = {"releases": None, "framework_ci_publisher_scope": FRAMEWORK_CI_PUBLISHER_NOTE, "error": "not observed"}
    preserve_list = list(dict.fromkeys([repo_root, *(Path(p).resolve() for p in preserve_worktree_paths)]))

    try:
        repo = worktree_cleanup.Repository(repo_root, preserve_list)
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

        for issue_label in REQUIRED_DEPENDENT_ISSUES:
            inum = int(issue_label.lstrip("#"))
            iobj = api.get(f"{prefix}/issues/{inum}")
            if isinstance(iobj, Mapping) and "pull_request" not in iobj and iobj.get("number") == inum:
                observed_issues[issue_label] = {"number": inum, "state": str(iobj.get("state") or "").strip().lower(), "state_reason": iobj.get("state_reason")}
            else:
                errors.append(f"GitHub dependent issue {issue_label} response malformed")

        manual_obs = _observe_manual_criteria(api, repo.name, manual_testing_boundary)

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

        try:
            all_inv = worktree_cleanup.inventory(repo.root)
            live_plan = check_m13_worktree_cleanup_plan(repo.root, preserve=preserve_list, github_adapter=api, all_registered=True)
            wt_obs = {
                "registered_worktrees": sorted(all_inv.keys()), "coordinator_path": str(repo.root),
                "preserved_paths": sorted(str(p) for p in preserve_list), "live_plan": live_plan,
                "observed_apply_report": apply_copy, "error": None,
            }
        except (worktree_cleanup.Retain, M13VerificationError, OSError) as err:
            wt_obs["error"] = str(err)
    except (worktree_cleanup.Retain, OSError, KeyError, TypeError, ValueError) as err:
        errors.append(f"GitHub authoritative observation failed: {err}")
        wt_obs["error"] = rel_obs["error"] = str(err)

    try:
        cp_rcc = subprocess.run(["make", "remote-completion-check"], cwd=repo_root, env=clean_env, capture_output=True, text=True, timeout=120, check=False)
        checked_commit = None
        if cp_rcc.returncode == 0:
            m_sha = re.search(r"Remote completion gate passed:\s*([0-9a-f]{40})\b", cp_rcc.stdout)
            checked_commit = m_sha.group(1) if m_sha else _git_head_sha(repo_root)
        rcc = {"command": "make remote-completion-check", "passed": cp_rcc.returncode == 0, "exit_code": cp_rcc.returncode,
               "checked_commit": checked_commit, "detail": (cp_rcc.stdout.strip() or cp_rcc.stderr.strip())[:300]}
    except (OSError, subprocess.TimeoutExpired, M13VerificationError) as err:
        rcc = {"command": "make remote-completion-check", "passed": False, "exit_code": -1, "checked_commit": None, "detail": str(err)[:300]}

    return {
        "origin_master_sha": origin_master_sha, "github_master_sha": github_master_sha,
        "master_build_run": master_build_run, "remote_completion_check": rcc,
        "dependent_issues": observed_issues, "manual_handoff_observations": manual_obs,
        "worktree_cleanup_observation": wt_obs, "published_release_observation": rel_obs, "errors": errors,
    }


def _evaluate_authoritative_observation(observation: Any, *, master_commit: str, master_build_run_id: int) -> dict[str, Any]:
    if not isinstance(observation, Mapping):
        raise M13VerificationError("authoritative delivery observer must return a mapping")
    blockers = [e.strip() for e in (observation.get("errors") or ()) if isinstance(e, str) and e.strip()]
    origin_sha, github_sha = observation.get("origin_master_sha"), observation.get("github_master_sha")
    if origin_sha != master_commit:
        blockers.append(f"authoritative origin/master SHA ({origin_sha!r}) != master_commit ({master_commit})")
    if "github_master_sha" in observation and github_sha != master_commit:
        blockers.append(f"authoritative GitHub refs/heads/master SHA ({github_sha!r}) != master_commit ({master_commit})")

    run = observation.get("master_build_run")
    if not isinstance(run, Mapping):
        blockers.append(f"authoritative Build CI run {master_build_run_id} observation missing")
    else:
        checks = (("id", master_build_run_id), ("workflow_path", worktree_cleanup.BUILD_PATH), ("event", "push"),
                  ("head_branch", "master"), ("head_sha", master_commit), ("status", "completed"), ("conclusion", "success"))
        if probs := [f"{f}={run.get(f)!r} != {exp!r}" for f, exp in checks if run.get(f) != exp]:
            blockers.append(f"authoritative Build CI run {master_build_run_id} not green on master: " + ", ".join(probs))

    rcc = observation.get("remote_completion_check")
    if not isinstance(rcc, Mapping) or rcc.get("passed") is not True or rcc.get("exit_code") != 0:
        blockers.append(f"authoritative remote-completion-check failed (exit_code={rcc.get('exit_code') if isinstance(rcc, Mapping) else None!r}): {rcc.get('detail') if isinstance(rcc, Mapping) else 'missing'}")
    elif rcc.get("checked_commit") not in (None, master_commit):
        blockers.append(f"authoritative remote-completion-check commit {rcc['checked_commit']!r} != master_commit {master_commit!r}")

    dep_obs, closed_count = observation.get("dependent_issues"), 0
    if not isinstance(dep_obs, Mapping):
        blockers.append("authoritative dependent_issues observation missing")
    else:
        for issue in REQUIRED_DEPENDENT_ISSUES:
            raw = dep_obs.get(issue)
            st = raw.strip().lower() if isinstance(raw, str) else (str(raw.get("state") or raw.get("status") or "").strip().lower() if isinstance(raw, Mapping) else "")
            reason = raw.get("state_reason") if isinstance(raw, Mapping) else None
            if st != "closed" or reason == "not_planned":
                blockers.append(f"authoritative dependent issue {issue} is not closed/completed (state={st!r}, state_reason={reason!r})")
            else:
                closed_count += 1

    return {
        "verified": len(blockers) == 0, "mode": "authoritative_live", "origin_master_sha": origin_sha,
        "github_master_sha": github_sha, "master_build_run": dict(run) if isinstance(run, Mapping) else None,
        "remote_completion_check": dict(rcc) if isinstance(rcc, Mapping) else None,
        "dependent_issues_closed": closed_count, "blockers": blockers,
    }


def _invoke_delivery_observer(
    observer_fn: Callable[..., Mapping[str, Any]], repo_root: Path, master_sha: str, run_id: int, *,
    manual_testing_boundary: Mapping[str, Any], preserve_worktree_paths: Sequence[str | Path],
) -> Mapping[str, Any]:
    kwargs: dict[str, Any] = {}
    try:
        params = inspect.signature(observer_fn).parameters
        has_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
        if has_kw or "manual_testing_boundary" in params:
            kwargs["manual_testing_boundary"] = manual_testing_boundary
        if has_kw or "preserve_worktree_paths" in params:
            kwargs["preserve_worktree_paths"] = preserve_worktree_paths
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
    expected_package_files: Mapping[str, Mapping[str, Any]] | None = None,
    expected_patch_sha256: str | None = None,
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
                "terminal closure of all 32 dependent issues (#312-#340, #369, #374, #375)",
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

    auth_requested = verify_authoritative or delivery_observer is not None
    has_pkg_identities = _has_complete_expected_package_identities(expected_package_files, expected_patch_sha256)
    pending_gates: list[str] = []

    if not auth_requested:
        if not wt_schema_ok:
            pending_gates.append(f"worktree_cleanup has {len(unapplied_eligible)} unapplied eligible target(s): " + ", ".join(unapplied_eligible))
        wt_reconcile = {
            "verified": False, "mode": "offline_schema_only", "registered_worktrees": [], "live_plan": None,
            "missing_from_report": [], "live_eligible_worktrees": list(unapplied_eligible),
            "still_registered_removed_worktrees": [], "unregistered_retained_worktrees": [],
            "unverified_historical_removals": [], "blockers": ["offline schema validation only: registered worktrees not reconciled"],
        }
        manual_eval = _evaluate_manual_handoff(payload["manual_testing_boundary"], master_commit=valid_sha, repo_root=repo_root, require_authoritative=False)
        if not manual_eval["schema_valid"]:
            pending_gates.extend(f"manual_handoff: {b}" for b in manual_eval["schema_blockers"])
        auth_eval = {"verified": False, "mode": "offline_schema_only", "blockers": ["offline schema validation only: authoritative delivery gates not observed"]}
        pub_eval = {"verified": False, "matched_release": None, "framework_ci_publisher_scope": FRAMEWORK_CI_PUBLISHER_NOTE, "blockers": ["offline schema validation only: published Grado GitHub Release not observed"]}
        pending_gates.extend(auth_eval["blockers"])
        wt_complete = delivery_ok = pub_ok = auth_ok = False
    else:
        raw_obs = _invoke_delivery_observer(
            delivery_observer if delivery_observer is not None else observe_m13_authoritative_delivery,
            repo_root, valid_sha, master_run_id,
            manual_testing_boundary=payload["manual_testing_boundary"], preserve_worktree_paths=active_worktree_paths,
        )
        auth_eval = _evaluate_authoritative_observation(raw_obs, master_commit=valid_sha, master_build_run_id=master_run_id)
        delivery_ok = auth_eval["verified"]
        wt_reconcile = _reconcile_authoritative_worktree_cleanup(
            wt_validated, raw_obs.get("worktree_cleanup_observation") if isinstance(raw_obs, Mapping) else None,
            active_paths=active_worktree_paths, dirty_or_ambiguous_paths=dirty_or_ambiguous_worktree_paths,
        )
        wt_complete = wt_schema_ok and wt_reconcile["verified"]
        unapplied_eligible = sorted(set(unapplied_eligible) | set(wt_reconcile["live_eligible_worktrees"]))
        manual_eval = _evaluate_manual_handoff(
            payload["manual_testing_boundary"], master_commit=valid_sha, repo_root=repo_root,
            authoritative_observations=raw_obs.get("manual_handoff_observations") if isinstance(raw_obs, Mapping) else None,
            require_authoritative=True,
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
    elif not wt_complete:
        status = "pending_worktree_cleanup"
    elif not manual_eval["verified"]:
        status = "pending_manual_handoff"
    elif not delivery_ok:
        status = "pending_authoritative_delivery"
    elif not has_pkg_identities:
        status = "authoritative_evidence_only"
    elif not pub_ok:
        status = "pending_release_publication"
    else:
        status = "complete"

    return _build_result(
        status=status, auth_verified=auth_ok, pub_verified=pub_ok, release_qualified=status == "complete",
        m_sha=valid_sha, m_run=master_run_id, rcc_passed=True, pending_deps=[], manual_eval=manual_eval,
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
    verify_authoritative: bool = False,
    delivery_observer: Callable[..., Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run all M13 publication, doc/registry, worktree, completion, and published-release gates."""
    repo_root = repo_root.resolve()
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
    pkg_identities_eligible = (
        bool(manifest_res.get("release_qualified"))
        and isinstance(ev_master, str)
        and m_ver.get("git_commit") == ev_master
        and m_ver.get("embedded_build_commit") == ev_master
        and manifest_res.get("expected_target_build_commit") == ev_master
    )
    completion_res = validate_m13_completion_evidence(
        evidence_payload, repo_root=repo_root, active_worktree_paths=preserved,
        verify_authoritative=verify_authoritative, delivery_observer=delivery_observer,
        expected_package_files=manifest_res.get("package_file_identities") if pkg_identities_eligible else None,
        expected_patch_sha256=m_ver.get("patch_sha256") if pkg_identities_eligible else None,
    )
    if wt_res is None:
        reconcile = completion_res.get("worktree_cleanup_reconciliation") or {}
        wt_res = reconcile.get("live_plan") or reconcile

    pkg_mode = manifest_res["package_qualification_mode"]
    target_bound = bool(manifest_res.get("expected_target_bound"))
    master_commit = completion_res.get("master_commit")
    core_auth_ok = (
        completion_res["authoritative_delivery"].get("verified") is True
        and completion_res["worktree_cleanup_complete"]
        and completion_res["manual_handoff_verified"]
    )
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
    if master_commit is None:
        pkg_reasons.append("master_commit pending merge; cannot bind package to delivered revision")
    else:
        if not core_auth_ok:
            pkg_reasons.append("master_commit has not been authoritatively verified across delivery, 32 issues, manual handoff, and worktrees")
        if m_ver.get("git_commit") != master_commit:
            pkg_reasons.append(f"package manifest git_commit ({m_ver.get('git_commit')!r}) != master_commit ({master_commit!r})")
        if m_ver.get("embedded_build_commit") != master_commit:
            pkg_reasons.append(f"reconstructed ROM embedded build_commit ({m_ver.get('embedded_build_commit')!r}) != master_commit ({master_commit!r})")
        if target_bound and manifest_res.get("expected_target_build_commit") != master_commit:
            pkg_reasons.append(f"expected target ROM embedded build_commit ({manifest_res.get('expected_target_build_commit')!r}) != master_commit ({master_commit!r})")

    local_pkg_ok = len(pkg_reasons) == 0
    release_qualified = local_pkg_ok and pub_verified
    combined_pending = list(completion_res.get("pending_gates", [])) + ([] if local_pkg_ok else pkg_reasons)

    comp_status = completion_res["status"]
    if comp_status not in ("complete", "pending_release_publication", "authoritative_evidence_only"):
        overall_status = comp_status
    elif not local_pkg_ok:
        only_missing_target = (
            pkg_mode == "production_package" and manifest_res.get("production_base_verified")
            and manifest_res.get("m12_package_audit_passed") and m_ver.get("roundtrip_byte_exact")
            and not target_bound and core_auth_ok
            and m_ver.get("git_commit") == master_commit and m_ver.get("embedded_build_commit") == master_commit
        )
        overall_status = "pending_qualified_target_binding" if only_missing_target else "pending_production_package"
    elif not pub_verified:
        overall_status = "pending_release_publication"
    else:
        overall_status = "complete"

    return {
        "status": overall_status, "publish_ready_for_closure": overall_status == "complete",
        "authoritatively_verified": completion_res["authoritatively_verified"], "published_artifact_verified": pub_verified,
        "package_qualification_mode": pkg_mode, "expected_target_bound": target_bound, "release_qualified": release_qualified,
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
            payload = json.loads(args.evidence.read_text(encoding="utf-8")) if args.evidence is not None else build_pre_merge_completion_evidence(REPO_ROOT)
            preserved = [REPO_ROOT, Path.cwd().resolve(), *(Path(p).resolve() for p in args.preserve)]
            out = validate_m13_completion_evidence(payload, repo_root=REPO_ROOT, active_worktree_paths=preserved, verify_authoritative=args.verify_authoritative)
        else:
            out = check_m13_all(REPO_ROOT, manifest_path=args.manifest, package_dir=args.package_dir, base_rom_path=args.base_rom, expected_target_rom_path=args.expected_target_rom, evidence_path=args.evidence, preserve_worktree_paths=args.preserve, verify_authoritative=args.verify_authoritative)
    except (M13VerificationError, OSError, ValueError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
