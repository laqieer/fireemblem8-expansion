#!/usr/bin/env python3
"""Authoritative M12 (#340 / TC-GRADO-M12-001) Release-Candidate Packaging & Regression verifier.

Qualifies Restoration of Grado's single trilingual primary 32 MiB release candidate
across all four tester-facing M12 contracts while reusing the repository's existing
packaging and governance engines (scripts/modernize/bps_patch.py,
scripts/modernize/patch_release.py, scripts/artifact_guard.py, and
scripts/release_rehearsal/source_guard.py):
  - Reproducible Builds (check_m12_reproducible_build): proves exact byte-for-byte
    deterministic builds across two independent MODERN_BUILD_ROOT directories plus
    exact ELF PT_LOAD-to-ROM byte binding and header/metadata/epoch parity.
  - TEST-COPYRIGHT-PACKAGING (check_m12_patch_packaging_and_copyright): stages and
    audits the patch-only RC package (exact 5-file allowlist: .bps, manifest.json,
    README.md, NOTICES.md, SHA256SUMS.txt), verifies byte-exact BPS roundtrip and
    live libmGBA boot of the roundtripped patched ROM, probes an optional local
    FE8U rev-0 base ROM without ever logging/copying/committing its path or bytes,
    ALWAYS runs deterministic synthetic 16 MiB base-image roundtrip for CI, and
    proves all four fail-closed negative controls (1-byte BPS corruption, wrong
    base ROM, forbidden .gba/.bios/secret injection into package, and raw-ROM/.bps
    injection caught by scripts/artifact_guard.py).
  - TEST-ROM-SPACE & TEST-SAVE-COMPAT (check_m12_rom_space_and_save_compat): checks
    compiled ELF/ROM symbols & PT_LOAD bindings for primary (32 MiB) and reference
    (16 MiB), reads gGradoCompiledSaveCompatEpoch==256 directly from ROM bytes
    (fail-closed if missing/mismatched), verifies lower floating / upper .locale_data
    / EWRAM / IWRAM stack / saved-unit / world-map capacities (proving primary has
    >13.5 MiB (14.18 MB) .locale_data free so contingency_required=False), and verifies live
    ARM7TDMI libmGBA SRAM save/load & epoch-256 fail-closed rejection directly on
    the roundtripped patched primary ROM.
  - TEST-REGRESSION-SUITE (check_m12_regression_suite): executes integrated live
    ARM7TDMI libmGBA regressions directly on the roundtripped patched primary ROM
    (CH-00 trilingual en/ja/zh-Hans, mid-campaign shop/chest/gold/CH-16 title,
    CH-18 -> CH-18X -> CH-FINAL -> MNC4 -> StartCharacterEndings across all 4
    parallel directions, and live SRAM TEST-SAVE-COMPAT), cross-validates the
    M0B-M11 qualification chain with zero regressions, and honestly records
    beta_manual_criteria_status without bypassing physical GBA hardware or
    subjective human visual/audio/UX judgment.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import importlib.util
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts import artifact_guard
from scripts.modernize import bps_patch, patch_release, verify_rom_header as vrh
from scripts.modernize.expansion_config import load_identity
from scripts.release_rehearsal import source_guard

PRIMARY_ROM_REL = Path("build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba")
PRIMARY_ELF_REL = Path("build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf")
REFERENCE_ROM_REL = Path("build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8.gba")
REFERENCE_ELF_REL = Path("build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8.elf")
NOTICES_REL = Path("examples/restoration-of-grado/NOTICES.md")

RC_PATCH_FILENAME = "restoration-of-grado-primary-trilingual-aapcs.bps"
RC_ALLOWED_PACKAGE_FILES = frozenset(
    {
        RC_PATCH_FILENAME,
        "manifest.json",
        "README.md",
        "NOTICES.md",
        "SHA256SUMS.txt",
    }
)
RC_FORBIDDEN_PACKAGE_EXTENSIONS = frozenset(
    set(source_guard.PROHIBITED_EXTENSIONS)
    | {".bios", ".rom", ".bin", ".key", ".pem", ".env", ".p12", ".pfx", ".secret"}
) - {".bps"}

RC_PROFILE_NAME = "primary"
RC_LOCALES = ["en", "ja", "zh-Hans"]
RC_DEFAULT_LOCALE = "en"
RC_ROM_SIZE_BYTES = 32 * 1024 * 1024
RC_SAVE_COMPAT_EPOCH = 256
RC_EXPECTED_MSG_COUNT = 4417
RC_ROM_TITLE = "GRADO RESTOR"

CHARACTER_ENDING_ENT_SIZE = 8
CHARACTER_ENDING_PAIRED_COUNT = 44
CHARACTER_ENDING_TOTAL_CARDS = 70  # 44 paired (0..43) + 26 solo (44..69); index 70 is CHARACTER_ENDING_NONE sentinel
CHARACTER_ENDING_AMELIA_DUESSEL_PAIRED_INDEX = 0
CHARACTER_ENDING_AMELIA_SOLO_INDEX = 44

SAVE_COMPAT_STATE_EMPTY = 0
SAVE_COMPAT_STATE_CURRENT = 4
SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE = 7
MSG_SAVE_COMPAT_UNKNOWN = 0x0D52
PERMANENT_FLAG_BITS_SIZE = 0x19
PROC_STRUCT_SIZE = 0x6C
SAVEMENU_POPUP_MSG_ID_OFFSET = 0x58

REQUIRED_TEST_PERF_CHAPTERS: tuple[str, ...] = (
    "CH-00",
    "CH-04",
    "CH-13",
    "CH-16",
    "CH-17",
    "CH-FINAL",
)
HEAVY_WORKLOAD_PERF_CHAPTERS: tuple[str, ...] = ("CH-04", "CH-13", "CH-16", "CH-17")
MIN_TEST_PERF_STACK_HEADROOM_BYTES = 1024

RC_RELEASE_QUALIFICATION_STATUS = "rc-automated-qualified-pending-beta-manual-hardware-av-ux"
RC_PENDING_REAL_BASE_STATUS = "pending-real-fe8u-base-rom-roundtrip"

EXPECTED_OPEN_MANUAL_CRITERIA: tuple[str, ...] = (
    "Physical GBA hardware / flashcart boot, SRAM battery persistence, and real-hardware timing verification",
    "Subjective human visual, portrait, audio/BGM mixing, pacing, and UX judgment (visual/audio/ux eligibility)",
)


def _expected_beta_manual_criteria_status() -> dict[str, Any]:
    return {
        "handoff_schema": ".github/manual-testing-handoff.json",
        "waiting_label": "waiting-for-manual-testing",
        "recorded_by_owner": False,
        "bypassed": False,
        "human_native_lqa_claimed": False,
        "physical_hardware_verified_by_agent": False,
        "lqa_authority": (
            "ai-lqa-accepted (#534-authorized autonomous full-corpus AI linguistic acceptance; "
            "explicitly distinct from human native-speaker review)"
        ),
        "open_manual_criteria": list(EXPECTED_OPEN_MANUAL_CRITERIA),
    }


BETA_MANUAL_CRITERIA_STATUS: dict[str, Any] = _expected_beta_manual_criteria_status()


def _validate_beta_manual_criteria_status(bm_status: Any) -> None:
    """Validate manifest.beta_manual_criteria_status strictly against the declared
    Beta manual-testing boundary (exact keys, strict False booleans without int
    coercion, exact declared open_manual_criteria, and exact boundary metadata)."""
    expected = _expected_beta_manual_criteria_status()
    if not isinstance(bm_status, dict):
        raise M12VerificationError(
            "TEST-COPYRIGHT-PACKAGING: manifest.beta_manual_criteria_status missing or invalid"
        )
    if set(bm_status.keys()) != set(expected.keys()):
        raise M12VerificationError(
            "TEST-COPYRIGHT-PACKAGING: manifest.beta_manual_criteria_status keys mismatch "
            f"(got {sorted(bm_status.keys())!r}, expected {sorted(expected.keys())!r})"
        )
    for flag in (
        "recorded_by_owner",
        "bypassed",
        "human_native_lqa_claimed",
        "physical_hardware_verified_by_agent",
    ):
        if bm_status.get(flag) is not False:
            raise M12VerificationError(
                f"TEST-COPYRIGHT-PACKAGING: manifest.beta_manual_criteria_status.{flag}="
                f"{bm_status.get(flag)!r} != False (falsely claims owner acceptance or bypasses Beta manual criteria)"
            )
    criteria = bm_status.get("open_manual_criteria")
    if (
        not isinstance(criteria, list)
        or not all(isinstance(item, str) for item in criteria)
        or criteria != list(EXPECTED_OPEN_MANUAL_CRITERIA)
    ):
        raise M12VerificationError(
            "TEST-COPYRIGHT-PACKAGING: manifest.beta_manual_criteria_status.open_manual_criteria "
            "does not match declared unresolved physical-GBA/AV/UX criteria"
        )
    for field in ("handoff_schema", "waiting_label", "lqa_authority"):
        if bm_status.get(field) != expected[field]:
            raise M12VerificationError(
                f"TEST-COPYRIGHT-PACKAGING: manifest.beta_manual_criteria_status.{field} "
                "does not match declared Beta manual-testing boundary"
            )

# Patterns that must NEVER appear inside any staged RC package text file
# (secrets, credentials, private base URLs, or private workstation paths).
_FORBIDDEN_PACKAGE_TEXT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("github_pat_classic", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("github_pat_fine", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("bearer_token", re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{16,}\b")),
    ("baserom_url_assignment", re.compile(r"\bBASEROM_URL\s*=")),
    ("baserom_url_json_key", re.compile(r'"BASEROM_URL"\s*:', re.IGNORECASE)),
    ("private_file_uri", re.compile(r"\bfile:///")),
    ("private_unix_home_path", re.compile(r"(?:/home/|/Users/)[A-Za-z0-9._-]+/")),
    ("private_windows_user_path", re.compile(r"[A-Za-z]:\\Users\\")),
)

_MANIFEST_PROHIBITED_URI_RE = re.compile(r"(?:https?|ftps?|s3|file)://", re.IGNORECASE)

RC_CONTINGENCY_RATIONALE = (
    "Primary single trilingual 32 MiB ROM retains >13.5 MiB (14.18 MB) upper .locale_data headroom "
    "and >248 KiB lower floating headroom; backup split profiles are verified in M11 "
    "and not required for RC distribution."
)

RC_MANIFEST_ALLOWED_KEYS: frozenset[str] = frozenset(
    {
        "schema_version",
        "project",
        "milestone",
        "issue",
        "case_id",
        "profile",
        "locales",
        "default_locale",
        "rom_size_bytes",
        "save_compat_epoch",
        "msg_count",
        "contingency_required",
        "contingency_rationale",
        "base_mode",
        "base_rom_sha256",
        "base",
        "target_rom_sha256",
        "target_rom_title",
        "patch_filename",
        "patch_size_bytes",
        "patch_sha256",
        "patch_producer",
        "git_commit",
        "embedded_metadata",
        "allowed_files",
        "beta_manual_criteria_status",
    }
)


def _scan_json_values_for_prohibited_uris(obj: Any, path: str = "manifest") -> None:
    if isinstance(obj, str):
        if _MANIFEST_PROHIBITED_URI_RE.search(obj):
            raise M12VerificationError(
                f"TEST-COPYRIGHT-PACKAGING: prohibited download/remote URI detected in {path}"
            )
    elif isinstance(obj, Mapping):
        for k, v in obj.items():
            if isinstance(k, str) and _MANIFEST_PROHIBITED_URI_RE.search(k):
                raise M12VerificationError(
                    f"TEST-COPYRIGHT-PACKAGING: prohibited download/remote URI in key at {path}"
                )
            _scan_json_values_for_prohibited_uris(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for idx, item in enumerate(obj):
            _scan_json_values_for_prohibited_uris(item, f"{path}[{idx}]")

_REQUIRED_NOTICES_MARKERS: tuple[str, ...] = (
    "FEHRR",
    "FEBuilderGBA",
    "Noto CJK",
    "#534",
    "does **not** claim",
    "explicitly distinct",
    "waiting-for-manual-testing",
)

# Exact ROM byte spans rewritten post-objcopy by scripts/modernize/finalize_rom_header.py:
#   [0xA0, 0xB2) -> title (12 B) + game_code (4 B) + maker_code (2 B)
#   [0xBC, 0xBE) -> revision (1 B) + header checksum (1 B)
# Unchanged header bytes [0xB2, 0xBC) (fixed byte 0x96, unit code 0xB3, device type 0xB4,
# reserved 0xB5..0xBB) MUST match the ELF verbatim so ELF-to-ROM binding rejects header drift.
_FINALIZED_HEADER_SPANS: tuple[tuple[int, int], ...] = (
    (vrh.HEADER_TITLE_OFFSET, vrh.HEADER_MAKER_CODE_OFFSET + vrh.HEADER_MAKER_CODE_SIZE),
    (vrh.HEADER_SOFTWARE_VERSION_OFFSET, vrh.HEADER_CHECKSUM_OFFSET + 1),
)

REQUIRED_RETAINED_REGRESSION_KEYS: tuple[str, ...] = (
    "m1_ch00_ch02_progression_prep_choices_retire_suspend_seize",
    "m2_ch01_ch04_titles_banner_escape_and_provider_binding",
    "m3_ch06_ch08_skip_held_a_cancel_and_choices",
    "m4_ch09_ch12_medical_truth_ration_and_summons",
    "m5_ch13_equipability_and_ch15_dual_choice",
    "m6_ch17_ch18_suspend_choice_chfinal_credits",
    "m7_linked_elf_support_and_ending_bindings",
    "m8_endings_reopen_exiled_and_trilingual",
    "m9_difficulty_shops_nogrind_and_promotions",
    "m10_optional_gaiden_transitions_and_profiles",
    "m11_dense_scene_perf_skip_safe_and_sram",
)

EXPECTED_M1_CHOICE_BRANCHES: tuple[str, ...] = ("central", "council", "local")
EXPECTED_M4_LIVE_SCENARIOS: tuple[str, ...] = (
    "CH09",
    "CH09_NATASHA_RETIRE",
    "CH10",
    "CH10_WITNESS_COLLAPSE",
    "CH11",
    "CH12",
    "CH12_CORE_RETIRE",
)

_PT_LOAD_RE = re.compile(
    r"^\s*LOAD\s+0x([0-9a-fA-F]+)\s+0x([0-9a-fA-F]+)\s+0x([0-9a-fA-F]+)\s+"
    r"0x([0-9a-fA-F]+)\s+0x([0-9a-fA-F]+)\s+([RWE ]+?)\s+0x([0-9a-fA-F]+)\s*$"
)


class M12VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M12 RC packaging or regression contract fails."""


def _load_py(name: str, rel_path: str, repo_root: Path):
    spec = importlib.util.spec_from_file_location(name, repo_root / rel_path)
    if spec is None or spec.loader is None:
        raise M12VerificationError(f"failed to load module {rel_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _git_head_sha(repo_root: Path) -> str:
    cp = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    sha = cp.stdout.strip()
    if cp.returncode != 0 or len(sha) != 40 or any(c not in "0123456789abcdef" for c in sha):
        raise M12VerificationError(f"unable to resolve lowercase 40-hex git HEAD in {repo_root}")
    return sha


def _read_elf_pt_load_segments(elf_path: Path, readelf: str) -> list[dict[str, Any]]:
    cp = subprocess.run(
        [readelf, "-l", "-W", str(elf_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if cp.returncode != 0:
        raise M12VerificationError(f"readelf -l failed on {elf_path}: {cp.stderr or cp.stdout}")
    segments: list[dict[str, Any]] = []
    for line in cp.stdout.splitlines():
        m = _PT_LOAD_RE.match(line)
        if not m:
            continue
        segments.append(
            {
                "offset": int(m.group(1), 16),
                "vaddr": int(m.group(2), 16),
                "paddr": int(m.group(3), 16),
                "filesz": int(m.group(4), 16),
                "memsz": int(m.group(5), 16),
                "flags": m.group(6).strip(),
                "align": int(m.group(7), 16),
            }
        )
    if not segments:
        raise M12VerificationError(f"no PT_LOAD program headers found in {elf_path}")
    return segments


def _slices_match_outside_finalized_header(
    rom_slice: bytes,
    elf_slice: bytes,
    *,
    rom_offset: int,
) -> bool:
    """Compare ELF and ROM byte slices verbatim outside the exact offsets rewritten
    post-objcopy by scripts/modernize/finalize_rom_header.py ([0xA0, 0xB2) and [0xBC, 0xBE)).
    Unchanged header bytes [0xB2, 0xBC) are compared byte-for-byte."""
    if len(rom_slice) != len(elf_slice):
        return False
    size = len(rom_slice)
    cur = 0
    for span_start, span_end in _FINALIZED_HEADER_SPANS:
        rel_start = max(0, span_start - rom_offset)
        rel_end = min(size, span_end - rom_offset)
        if rel_start < rel_end:
            if rom_slice[cur:rel_start] != elf_slice[cur:rel_start]:
                return False
            cur = max(cur, rel_end)
    return rom_slice[cur:] == elf_slice[cur:]


def _verify_elf_pt_load_rom_binding(
    rom_path: Path,
    elf_path: Path,
    *,
    readelf: str,
    objcopy: str,
    repo_root: Path,
) -> dict[str, Any]:
    """Prove exact byte-for-byte binding between every ELF PT_LOAD ROM segment's
    PROGBITS sections (and objcopy --gap-fill=0xff inter-section gaps) and the .gba ROM."""
    rom_bytes = rom_path.read_bytes()
    elf_bytes = elf_path.read_bytes()
    rom_size = len(rom_bytes)
    segments = _read_elf_pt_load_segments(elf_path, readelf)
    m0b = _load_py("grado_m0b_m12_ptload", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
    sections = m0b._read_elf_sections(elf_path, readelf)

    rom_segments_checked = 0
    progbits_sections_bound = 0
    rom_bytes_bound = 0
    for seg in segments:
        filesz = seg["filesz"]
        paddr = seg["paddr"]
        foff = seg["offset"]
        if filesz == 0:
            continue
        if not (0x08000000 <= paddr < 0x08000000 + rom_size):
            continue
        rom_off = paddr - 0x08000000
        if rom_off + filesz > rom_size or foff + filesz > len(elf_bytes):
            raise M12VerificationError(
                f"{elf_path}: PT_LOAD segment paddr=0x{paddr:08X} filesz=0x{filesz:X} out of bounds"
            )
        # Verify every PROGBITS+ALLOC section residing inside this PT_LOAD segment byte-for-byte
        seg_secs = [
            s for s in sections
            if s["type"] == "PROGBITS"
            and "A" in s["flags"]
            and s["size"] > 0
            and foff <= s["offset"]
            and s["offset"] + s["size"] <= foff + filesz
        ]
        if not seg_secs:
            raise M12VerificationError(
                f"{elf_path}: PT_LOAD segment at paddr=0x{paddr:08X} contains no PROGBITS sections"
            )
        for sec in seg_secs:
            s_foff = sec["offset"]
            s_sz = sec["size"]
            s_rom_off = rom_off + (s_foff - foff)
            seg_elf = elf_bytes[s_foff : s_foff + s_sz]
            seg_rom = rom_bytes[s_rom_off : s_rom_off + s_sz]
            # finalize_rom_header.py rewrites strictly [0xA0, 0xB2) (title/game/maker) and
            # [0xBC, 0xBE) (revision/checksum). Every other byte, including [0xB2, 0xBC), MUST match ELF verbatim!
            if not _slices_match_outside_finalized_header(seg_rom, seg_elf, rom_offset=s_rom_off):
                raise M12VerificationError(
                    f"{rom_path}: PT_LOAD section {sec['name']} (paddr=0x{paddr:08X}) disagrees with ELF {elf_path}"
                )
            progbits_sections_bound += 1
            rom_bytes_bound += s_sz
        rom_segments_checked += 1

    if rom_segments_checked == 0 or rom_bytes_bound == 0:
        raise M12VerificationError(f"{elf_path}: no ROM-resident PT_LOAD segments found")

    # Cross-check complete objcopy --gap-fill=0xff binary output (covers all inter-section gaps too!)
    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grado_m12_ptload_", dir=build_dir) as td_str:
        elf_bin_path = Path(td_str) / "from_elf.bin"
        cp = subprocess.run(
            [objcopy, "--strip-debug", "-O", "binary", "--gap-fill=0xff", str(elf_path), str(elf_bin_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if cp.returncode != 0:
            raise M12VerificationError(f"objcopy failed for {elf_path}: {cp.stderr or cp.stdout}")
        elf_bin = elf_bin_path.read_bytes()
        if len(elf_bin) > rom_size:
            raise M12VerificationError(f"{elf_path}: objcopy image ({len(elf_bin)} B) > ROM size ({rom_size} B)")
        if not _slices_match_outside_finalized_header(rom_bytes[: len(elf_bin)], elf_bin, rom_offset=0):
            raise M12VerificationError(
                f"{rom_path}: full objcopy image disagrees with ELF {elf_path} (stale or tampered ROM/ELF pair)"
            )
        tail = rom_bytes[len(elf_bin) :]
        if tail and (set(tail) - {0xFF, 0x00}):
            raise M12VerificationError(f"{rom_path}: unexpected non-padding bytes past ELF image end")

    return {
        "pt_load_segments_verified": rom_segments_checked,
        "progbits_sections_bound": progbits_sections_bound,
        "pt_load_rom_bytes_bound": rom_bytes_bound,
        "elf_binary_span_bytes": len(elf_bin),
        "rom_sha256": patch_release.sha256(rom_bytes),
        "elf_sha256": patch_release.sha256(elf_bytes),
    }


def _read_compiled_save_compat_epoch(
    rom_bytes: bytes,
    syms: Mapping[str, tuple[int, int]],
    *,
    label: str,
) -> int:
    if "gGradoCompiledSaveCompatEpoch" not in syms:
        raise M12VerificationError(f"{label}: missing required ELF symbol gGradoCompiledSaveCompatEpoch")
    addr, size = syms["gGradoCompiledSaveCompatEpoch"]
    rom_off = addr - 0x08000000
    if size != 2 or rom_off < 0 or rom_off + 2 > len(rom_bytes):
        raise M12VerificationError(
            f"{label}: invalid gGradoCompiledSaveCompatEpoch location addr=0x{addr:08X} size={size}"
        )
    epoch = struct.unpack_from("<H", rom_bytes, rom_off)[0]
    if epoch != RC_SAVE_COMPAT_EPOCH:
        raise M12VerificationError(
            f"{label}: gGradoCompiledSaveCompatEpoch={epoch} != expected {RC_SAVE_COMPAT_EPOCH}"
        )
    return epoch


def _build_primary_into_root(repo_root: Path, build_root_rel: Path, jobs: int) -> tuple[Path, Path]:
    cmd = [
        "make",
        "expansion-modern-rom",
        "FE8_PROJECT=restoration-of-grado",
        "FE8_PROJECT_PROFILE=primary",
        "MODERN_CONFIG=release",
        "MODERN_ABI=aapcs",
        f"MODERN_BUILD_ROOT={build_root_rel.as_posix()}",
        f"-j{max(1, jobs)}",
    ]
    cp = subprocess.run(cmd, cwd=repo_root, capture_output=True, text=True, check=False)
    if cp.returncode != 0:
        tail = "\n".join((cp.stderr or cp.stdout).splitlines()[-25:])
        raise M12VerificationError(f"reproducible build failed for {build_root_rel}:\n{tail}")
    out_dir = repo_root / build_root_rel / "projects/restoration-of-grado/primary/release/aapcs"
    rom_p = out_dir / "fireemblem8.gba"
    elf_p = out_dir / "fireemblem8.elf"
    if not rom_p.is_file() or not elf_p.is_file():
        raise M12VerificationError(f"build into {build_root_rel} did not produce ROM/ELF: {rom_p} / {elf_p}")
    return rom_p, elf_p


# =============================================================================
# 1. Reproducible Build Verification (Two Independent MODERN_BUILD_ROOTs)
# =============================================================================
def check_m12_reproducible_build(
    repo_root: Path = REPO_ROOT,
    *,
    rom_a: Path | None = None,
    elf_a: Path | None = None,
    rom_b: Path | None = None,
    elf_b: Path | None = None,
    rebuild_second_root: bool = False,
    rebuild_two_fresh_roots: bool = False,
    jobs: int | None = None,
    keep_temp_roots: bool = False,
) -> dict[str, Any]:
    """Prove exact byte-for-byte deterministic primary 32 MiB release ROM builds across
    independent MODERN_BUILD_ROOT directories AND exact ELF-to-ROM PT_LOAD byte binding."""
    repo_root = repo_root.resolve()
    readelf = shutil.which("arm-none-eabi-readelf") or shutil.which("readelf")
    nm = shutil.which("arm-none-eabi-nm") or shutil.which("nm")
    objcopy = shutil.which("arm-none-eabi-objcopy") or shutil.which("objcopy")
    if not (readelf and nm and objcopy):
        raise M12VerificationError("arm-none-eabi-{readelf,nm,objcopy} are required for M12 reproducibility checks")

    m0b = _load_py("grado_m0b_m12_repro", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
    njobs = jobs if jobs is not None else (os.cpu_count() or 4)
    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    temp_dirs: list[Path] = []

    try:
        if rebuild_two_fresh_roots:
            dir_a = Path(tempfile.mkdtemp(prefix="m12-repro-a-", dir=build_dir))
            dir_b = Path(tempfile.mkdtemp(prefix="m12-repro-b-", dir=build_dir))
            temp_dirs.extend([dir_a, dir_b])
            pa_rom, pa_elf = _build_primary_into_root(repo_root, dir_a.relative_to(repo_root), njobs)
            pb_rom, pb_elf = _build_primary_into_root(repo_root, dir_b.relative_to(repo_root), njobs)
            mode = "two-independent-fresh-build-roots"
        else:
            pa_rom = (rom_a if rom_a is not None else repo_root / PRIMARY_ROM_REL).resolve()
            pa_elf = (elf_a if elf_a is not None else repo_root / PRIMARY_ELF_REL).resolve()
            if not pa_rom.is_file() or not pa_elf.is_file():
                raise M12VerificationError(f"missing primary build A ROM or ELF: {pa_rom} / {pa_elf}")
            if rebuild_second_root:
                dir_b = Path(tempfile.mkdtemp(prefix="m12-repro-b-", dir=build_dir))
                temp_dirs.append(dir_b)
                pb_rom, pb_elf = _build_primary_into_root(repo_root, dir_b.relative_to(repo_root), njobs)
                mode = "primary-vs-fresh-independent-build-root"
            else:
                if rom_b is None or elf_b is None:
                    raise M12VerificationError(
                        "check_m12_reproducible_build requires either rom_b/elf_b, "
                        "rebuild_second_root=True, or rebuild_two_fresh_roots=True"
                    )
                pb_rom, pb_elf = rom_b.resolve(), elf_b.resolve()
                if not pb_rom.is_file() or not pb_elf.is_file():
                    raise M12VerificationError(f"missing primary build B ROM or ELF: {pb_rom} / {pb_elf}")
                if pa_rom == pb_rom:
                    raise M12VerificationError("reproducible build comparison requires two distinct ROM paths")
                mode = "two-supplied-build-roots"

        bytes_a = pa_rom.read_bytes()
        bytes_b = pb_rom.read_bytes()
        if len(bytes_a) != RC_ROM_SIZE_BYTES or len(bytes_b) != RC_ROM_SIZE_BYTES:
            raise M12VerificationError(
                f"unexpected primary ROM sizes: A={len(bytes_a)} B={len(bytes_b)} (expected {RC_ROM_SIZE_BYTES})"
            )

        sha_a = patch_release.sha256(bytes_a)
        sha_b = patch_release.sha256(bytes_b)
        if sha_a != sha_b or bytes_a != bytes_b:
            first_diff = next((i for i, (x, y) in enumerate(zip(bytes_a, bytes_b)) if x != y), -1)
            raise M12VerificationError(
                f"reproducible build mismatch: sha256(A)={sha_a} != sha256(B)={sha_b} "
                f"(first differing byte at offset 0x{first_diff:X})"
            )

        ident = load_identity(
            repo_root / "config.mk",
            config_preset="release",
            abi="aapcs",
            rom_size=None,
            repo_root=repo_root,
            project="restoration-of-grado",
            project_profile="primary",
        )
        exp_meta = ident.to_dict()
        exp_meta.pop("build_commit", None)
        try:
            hdr_a = vrh.verify_rom_header(
                pa_rom,
                expected_size=RC_ROM_SIZE_BYTES,
                expected_title=RC_ROM_TITLE,
                expected_game_code=ident.rom_game_code,
                expected_maker_code=ident.rom_maker_code,
                expected_revision=ident.rom_revision,
                expected_metadata=exp_meta,
            )
            hdr_b = vrh.verify_rom_header(
                pb_rom,
                expected_size=RC_ROM_SIZE_BYTES,
                expected_title=RC_ROM_TITLE,
                expected_game_code=ident.rom_game_code,
                expected_maker_code=ident.rom_maker_code,
                expected_revision=ident.rom_revision,
                expected_metadata=exp_meta,
            )
        except (vrh.RomHeaderError, vrh.ExpansionMetadataError) as err:
            raise M12VerificationError(f"reproducible ROM header/metadata check failed: {err}") from err
        if hdr_a["metadata"] != hdr_b["metadata"]:
            raise M12VerificationError("embedded ExpansionMetadata diverged between build A and build B")

        bind_a = _verify_elf_pt_load_rom_binding(pa_rom, pa_elf, readelf=readelf, objcopy=objcopy, repo_root=repo_root)
        bind_b = _verify_elf_pt_load_rom_binding(pb_rom, pb_elf, readelf=readelf, objcopy=objcopy, repo_root=repo_root)

        syms_a = m0b._read_elf_symbols(pa_elf, nm, repo_root=repo_root)
        syms_b = m0b._read_elf_symbols(pb_elf, nm, repo_root=repo_root)
        epoch_a = _read_compiled_save_compat_epoch(bytes_a, syms_a, label="repro-build-A")
        epoch_b = _read_compiled_save_compat_epoch(bytes_b, syms_b, label="repro-build-B")

        return {
            "status": "ok",
            "mode": mode,
            "profile": RC_PROFILE_NAME,
            "git_commit": hdr_a["metadata"]["build_commit"],
            "rom_size_bytes": RC_ROM_SIZE_BYTES,
            "byte_identical": True,
            "rom_a_sha256": sha_a,
            "rom_b_sha256": sha_b,
            "save_compat_epoch": epoch_a if epoch_a == epoch_b else -1,
            "config_fingerprint": hdr_a["metadata"]["config_fingerprint"],
            "pt_load_binding_a": bind_a,
            "pt_load_binding_b": bind_b,
        }
    finally:
        if not keep_temp_roots:
            for d in temp_dirs:
                shutil.rmtree(d, ignore_errors=True)


def check_m12_reproducible_build_negative_controls(
    repo_root: Path = REPO_ROOT,
    *,
    primary_rom: Path | None = None,
    primary_elf: Path | None = None,
) -> dict[str, str]:
    """Prove reproducibility and ELF PT_LOAD binding fail closed on 1-byte ROM mutations."""
    repo_root = repo_root.resolve()
    p_rom = (primary_rom if primary_rom is not None else repo_root / PRIMARY_ROM_REL).resolve()
    p_elf = (primary_elf if primary_elf is not None else repo_root / PRIMARY_ELF_REL).resolve()
    readelf = shutil.which("arm-none-eabi-readelf") or shutil.which("readelf")
    objcopy = shutil.which("arm-none-eabi-objcopy") or shutil.which("objcopy")
    if not (p_rom.is_file() and p_elf.is_file() and readelf and objcopy):
        raise M12VerificationError("missing primary ROM/ELF or binutils for reproducibility negative controls")

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, str] = {}
    with tempfile.TemporaryDirectory(prefix="grado_m12_reproneg_", dir=build_dir) as td_str:
        td = Path(td_str)
        mut_rom = td / "mutated.gba"
        data = bytearray(p_rom.read_bytes())
        data[0x200] ^= 0x01  # mutate 1 byte inside first PT_LOAD ROM segment (outside header 0xA0..0xBD)
        mut_rom.write_bytes(bytes(data))

        try:
            check_m12_reproducible_build(
                repo_root, rom_a=p_rom, elf_a=p_elf, rom_b=mut_rom, elf_b=p_elf
            )
        except M12VerificationError as err:
            results["one_byte_rom_drift"] = str(err)[:180]
        else:
            raise M12VerificationError("negative control one_byte_rom_drift unexpectedly passed")

        try:
            _verify_elf_pt_load_rom_binding(mut_rom, p_elf, readelf=readelf, objcopy=objcopy, repo_root=repo_root)
        except M12VerificationError as err:
            results["pt_load_rom_tamper"] = str(err)[:180]
        else:
            raise M12VerificationError("negative control pt_load_rom_tamper unexpectedly passed")

        # Flip unchanged header byte 0xB3 (outside finalize_rom_header.py spans [0xA0,0xB2) & [0xBC,0xBE))
        # and recompute header checksum 0xBD so verify_rom_header passes while ELF binding MUST reject!
        hdr_b3_rom = td / "mutated_hdr_0xb3.gba"
        hdr_b3 = bytearray(p_rom.read_bytes())
        hdr_b3[0xB3] ^= 0x01
        hdr_b3[vrh.HEADER_CHECKSUM_OFFSET] = vrh.compute_checksum(bytes(hdr_b3))
        hdr_b3_rom.write_bytes(bytes(hdr_b3))
        vrh.verify_rom_header(hdr_b3_rom, expected_size=RC_ROM_SIZE_BYTES, expected_title=RC_ROM_TITLE)
        try:
            _verify_elf_pt_load_rom_binding(hdr_b3_rom, p_elf, readelf=readelf, objcopy=objcopy, repo_root=repo_root)
        except M12VerificationError as err:
            results["unchanged_header_0xb3_tamper"] = str(err)[:180]
        else:
            raise M12VerificationError("negative control unchanged_header_0xb3_tamper unexpectedly passed")

    return results


# =============================================================================
# 2. TEST-COPYRIGHT-PACKAGING (Existing BPS/Patch-Release Engine + Strict Guards)
# =============================================================================
def make_synthetic_fe8u_base(size: int = patch_release.BASE_ROM_SIZE) -> tuple[bytes, patch_release.BaseContract]:
    """Create a deterministic synthetic 16 MiB FE8U-header base image and matching BaseContract
    for automated CI/unit testing without requiring or bundling any commercial ROM."""
    if size < vrh.HEADER_END:
        raise M12VerificationError(f"synthetic base size too small: {size}")
    # Deterministic non-trivial 16 MiB pattern constructed in ~15ms
    pattern = bytes((i * 37 + 17) & 0xFF for i in range(4096))
    reps, rem = divmod(size, len(pattern))
    buf = bytearray(pattern * reps + pattern[:rem])
    buf[0x00:0x04] = b"\x2E\x00\x00\xEA"
    buf[0x04:0x14] = artifact_guard.GBA_LOGO_PREFIX
    buf[0xA0:0xAC] = patch_release.BASE_TITLE.encode("ascii")
    buf[0xAC:0xB0] = patch_release.BASE_GAME_CODE.encode("ascii")
    buf[0xB0:0xB2] = patch_release.BASE_MAKER_CODE.encode("ascii")
    buf[0xB2] = patch_release.BASE_FIXED_BYTE
    buf[0xB3:0xBC] = b"\x00" * 9
    buf[0xBC] = patch_release.BASE_REVISION
    buf[0xBD] = vrh.compute_checksum(bytes(buf))
    raw = bytes(buf)
    contract = patch_release.BaseContract(
        size=len(raw),
        sha256=patch_release.sha256(raw),
        sha1=hashlib.sha1(raw).hexdigest(),
        checksum=buf[0xBD],
    )
    patch_release.validate_base(raw, contract)
    return raw, contract


def _load_explicit_real_fe8u_base(explicit_base: Path) -> bytes:
    """Validate an explicitly selected --base-rom against FE8U rev-0 fail-closed.
    NEVER logs, prints, or echoes the caller's filesystem path or raw ROM bytes."""
    try:
        st = explicit_base.lstat()
    except OSError:
        raise M12VerificationError("explicit --base-rom is missing or unreadable") from None
    if stat.S_ISLNK(st.st_mode):
        raise M12VerificationError("explicit --base-rom must be a regular file (symlinks rejected)")
    if not stat.S_ISREG(st.st_mode):
        raise M12VerificationError("explicit --base-rom is not a regular file")
    if st.st_size != patch_release.FE8U_REV0.size:
        raise M12VerificationError(
            f"explicit --base-rom size mismatch: got {st.st_size} bytes, "
            f"expected {patch_release.FE8U_REV0.size} bytes (clean 16 MiB FE8U rev-0)"
        )
    try:
        data = explicit_base.read_bytes()
    except OSError:
        raise M12VerificationError("explicit --base-rom could not be read") from None
    if len(data) != patch_release.FE8U_REV0.size:
        raise M12VerificationError(
            f"explicit --base-rom size mismatch: got {len(data)} bytes, "
            f"expected {patch_release.FE8U_REV0.size} bytes (clean 16 MiB FE8U rev-0)"
        )
    try:
        patch_release.validate_base(data, patch_release.FE8U_REV0)
    except patch_release.PatchReleaseError:
        rev_note = ""
        expected_id = (
            patch_release.BASE_TITLE.encode("ascii")
            + patch_release.BASE_GAME_CODE.encode("ascii")
            + patch_release.BASE_MAKER_CODE.encode("ascii")
        )
        if data[0xA0:0xB2] == expected_id and data[0xBC] != patch_release.FE8U_REV0.revision:
            rev_note = (
                f" (wrong ROM revision {data[0xBC]}; "
                f"expected revision {patch_release.FE8U_REV0.revision})"
            )
        raise M12VerificationError(
            f"explicit --base-rom failed FE8U rev-0 validation{rev_note}: "
            "SHA-256/header contract mismatch"
        ) from None
    return data


def _discover_optional_real_fe8u_base(repo_root: Path) -> bytes | None:
    """Silently probe an optional local legal FE8U rev-0 base ROM in memory for
    automatic discovery ONLY (never used when --base-rom is explicitly supplied).
    NEVER logs, prints, copies, or records the path, origin, or bytes of any real base ROM."""
    candidates: list[Path] = []
    env_base = os.environ.get("PATCH_BASE_ROM")
    if env_base:
        candidates.append(Path(env_base))
    candidates.append(repo_root / "baserom.gba")
    roms_dir = repo_root.parent / "GBA-FE-ROMS"
    if roms_dir.is_dir():
        try:
            for item in sorted(roms_dir.iterdir()):
                if item.is_file() and item.suffix.lower() == ".gba":
                    candidates.append(item)
        except OSError:
            pass

    for cand in candidates:
        try:
            if not cand.is_file() or cand.is_symlink():
                continue
            if cand.stat().st_size != patch_release.FE8U_REV0.size:
                continue
            data = cand.read_bytes()
            patch_release.validate_base(data, patch_release.FE8U_REV0)
            return data
        except (OSError, patch_release.PatchReleaseError):
            continue
    return None


def _expected_base_mode_for_contract(contract: patch_release.BaseContract) -> str:
    return "fe8u-rev0" if contract == patch_release.FE8U_REV0 else "synthetic-16m-ci-control"


def _render_rc_readme(
    *,
    commit: str,
    base_sha256: str,
    patch_sha256: str,
    target_sha256: str,
    base_mode: str,
    profile: str = RC_PROFILE_NAME,
    save_compat_epoch: int = RC_SAVE_COMPAT_EPOCH,
    msg_count: int = RC_EXPECTED_MSG_COUNT,
) -> bytes:
    base_desc = (
        "an independently obtained legal clean Fire Emblem: The Sacred Stones (USA) revision 0 (FE8U) image"
        if base_mode == "fe8u-rev0"
        else "the declared 16 MiB base image recorded in manifest.json (CI synthetic base control)"
    )
    text = (
        "# Restoration of Grado — Release-Candidate Patch Package (M12 / `#340`)\n\n"
        f"- **Profile:** `{profile}` (single trilingual 32 MiB release ROM: `en`, `ja`, `zh-Hans`; default `en`)\n"
        f"- **Git Commit:** `{commit}`\n"
        f"- **Save Compatibility:** Grado schema v1, `EXPANSION_SAVE_COMPAT_EPOCH={save_compat_epoch}`\n"
        f"- **Message Catalog:** `{msg_count}` entries (`1,003` authored trilingual segments)\n"
        f"- **Contingency Split Needed:** `false` (primary retains >13.5 MiB / 14.18 MB upper `.locale_data` & >248 KiB lower floating headroom)\n"
        f"- **Base ROM SHA-256:** `{base_sha256}`\n"
        f"- **Patch SHA-256:** `{patch_sha256}`\n"
        f"- **Target ROM SHA-256:** `{target_sha256}`\n\n"
        "## Allowed Package Contents\n\n"
        "This package distributes **no `.gba` ROM, BIOS, `.elf`, `.sav`, private provenance, or credentials**. "
        "It contains strictly five files:\n\n"
        f"1. `{RC_PATCH_FILENAME}` — deterministic BPS patch (`{bps_patch.IDENTITY}`)\n"
        "2. `manifest.json` — canonical profile, digest, base-contract, and embedded-metadata manifest\n"
        "3. `README.md` — this patch-apply and reproducible source-build guide\n"
        "4. `NOTICES.md` — third-party font/tool/asset notices and `#534` provenance\n"
        "5. `SHA256SUMS.txt` — SHA-256 checksums for all package files\n\n"
        "## Verify Checksums & Apply the Patch Locally\n\n"
        f"Supply {base_desc} locally (never overwrite the base image), verify `SHA256SUMS.txt` inside "
        "the extracted package directory, write the patched ROM to a separate path, and confirm its "
        f"SHA-256 matches `target_rom_sha256` (`{target_sha256}`) in `manifest.json`.\n\n"
        "### Option A — Standalone `BPS1` Patcher (Download-Only Players, No Source Checkout Required)\n\n"
        "This five-file release package contains no `scripts/` directory. Apply "
        f"`{RC_PATCH_FILENAME}` to your verified clean 16 MiB base ROM using any standard `BPS1` "
        "patcher (such as **Floating IPS / Flips** or **RomPatcher.js**), then confirm the output "
        f"ROM SHA-256 matches `{target_sha256}`:\n\n"
        "```bash\n"
        "sha256sum -c SHA256SUMS.txt\n"
        "# Example with Flips CLI (or apply via the Flips GUI / RomPatcher.js):\n"
        f"flips --apply {RC_PATCH_FILENAME} \\\n"
        "  /path/to/legal-fe8u-rev0.gba \\\n"
        "  /path/to/restoration-of-grado-primary.gba\n"
        "sha256sum /path/to/restoration-of-grado-primary.gba\n"
        "```\n\n"
        "### Option B — Repository Stdlib-Only CLI (Requires a `fireemblem8-expansion` Source Checkout)\n\n"
        "Prerequisite: a local `laqieer/fireemblem8-expansion` source checkout providing "
        "`scripts/modernize/bps_patch.py` (running `python3 -m scripts.modernize.bps_patch` from a "
        "download-only package directory fails with `ModuleNotFoundError: No module named 'scripts'`). "
        "Either invoke the script directly by path from the extracted package directory, or run from "
        "the repository root:\n\n"
        "```bash\n"
        "# From the extracted release-package directory (explicit path to repo script):\n"
        "sha256sum -c SHA256SUMS.txt\n"
        "python3 /path/to/fireemblem8-expansion/scripts/modernize/bps_patch.py apply \\\n"
        "  --source /path/to/legal-fe8u-rev0.gba \\\n"
        f"  --patch {RC_PATCH_FILENAME} \\\n"
        "  --output /path/to/restoration-of-grado-primary.gba\n"
        "sha256sum /path/to/restoration-of-grado-primary.gba\n\n"
        "# Or from the root of a fireemblem8-expansion source checkout:\n"
        "cd /path/to/fireemblem8-expansion && python3 -m scripts.modernize.bps_patch apply \\\n"
        "  --source /path/to/legal-fe8u-rev0.gba \\\n"
        f"  --patch /path/to/package/{RC_PATCH_FILENAME} \\\n"
        "  --output /path/to/restoration-of-grado-primary.gba\n"
        "```\n\n"
        "## Byte-Identical Build From Source\n\n"
        f"Check out the exact published revision (`{commit}` from `manifest.json`'s `git_commit`, or the\n"
        "verified release tag resolving to that commit) before building. `scripts/modernize/expansion_config.py`'s\n"
        "`resolve_build_commit` embeds the checkout's `HEAD` SHA into `ExpansionMetadata`, so building from a\n"
        "newer commit on `master` (even a documentation-only commit) produces a different ROM SHA-256:\n\n"
        "```bash\n"
        f"git checkout {commit}\n"
        "make -f make_tools.mk -j$(nproc)\n"
        "make expansion-modern-rom \\\n"
        "  FE8_PROJECT=restoration-of-grado \\\n"
        "  FE8_PROJECT_PROFILE=primary \\\n"
        "  MODERN_CONFIG=release \\\n"
        "  MODERN_ABI=aapcs -j$(nproc)\n"
        f"# Confirm output SHA-256 matches target_rom_sha256 ({target_sha256}):\n"
        "sha256sum build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba\n"
        "```\n\n"
        "## Save Compatibility & Manual-Testing Boundary\n\n"
        "- Start with blank or epoch-256 SRAM. Legacy vanilla FE8U saves and other epochs fail closed.\n"
        "- Automated RC checks verify reproducibility, BPS roundtrip, budgets, and headless `libmGBA` gameplay/SRAM.\n"
        "- Physical GBA hardware / flashcart checks and subjective human visual/audio/UX judgment remain open\n"
        "  manual criteria under `.github/manual-testing-handoff.json` (`waiting-for-manual-testing`) unless\n"
        "  explicitly recorded by `@laqieer`.\n"
    )
    return text.encode("utf-8")


def _format_sha256sums(package_dir: Path) -> bytes:
    lines: list[str] = []
    for name in sorted(RC_ALLOWED_PACKAGE_FILES - {"SHA256SUMS.txt"}):
        digest = patch_release.sha256((package_dir / name).read_bytes())
        lines.append(f"{digest}  {name}\n")
    return "".join(lines).encode("ascii")


def _scan_text_for_forbidden_content(name: str, text: str) -> None:
    for rule_name, pat in _FORBIDDEN_PACKAGE_TEXT_PATTERNS:
        if pat.search(text):
            raise M12VerificationError(
                f"TEST-COPYRIGHT-PACKAGING forbidden content ({rule_name}) detected in {name}"
            )


def _normalize_embedded_metadata(embedded: Mapping[str, Any]) -> dict[str, Any]:
    return {
        k: (v.hex() if isinstance(v, (bytes, bytearray)) else v)
        for k, v in embedded.items()
    }


_EXPANSION_METADATA_TEXT_FIELD_SIZES: Mapping[str, int] = {
    "version_string": 16,
    "build_commit": 41,
    "config_fingerprint": 17,
    "config_preset": 8,
    "abi": 12,
    "rom_title": 13,
    "rom_game_code": 5,
    "rom_maker_code": 3,
}


def _authoritative_primary_release_metadata(repo_root: Path, *, commit: str) -> dict[str, Any]:
    """Compute the authoritative Grado primary release/AAPCS ExpansionMetadata identity
    directly from config.mk and project selection, independent of any staged manifest."""
    ident = load_identity(
        repo_root / "config.mk",
        config_preset="release",
        abi="aapcs",
        rom_size=None,
        repo_root=repo_root,
        project="restoration-of-grado",
        project_profile=RC_PROFILE_NAME,
    )
    if (
        ident.project != "restoration-of-grado"
        or ident.project_profile != RC_PROFILE_NAME
        or ident.config_preset != "release"
        or ident.abi != "aapcs"
        or ident.rom_size_bytes != RC_ROM_SIZE_BYTES
        or list(ident.enabled_locales) != RC_LOCALES
        or ident.default_locale != RC_DEFAULT_LOCALE
        or ident.save_compat_epoch != RC_SAVE_COMPAT_EPOCH
        or ident.rom_title != RC_ROM_TITLE
    ):
        raise M12VerificationError(
            "authoritative Grado primary release/AAPCS identity failed profile invariants"
        )
    meta = ident.to_dict()
    meta["build_commit"] = commit
    return meta


def _with_embedded_metadata_fields(rom_bytes: bytes, **updates: Any) -> bytes:
    """Return a copy of rom_bytes with selected embedded ExpansionMetadata fields replaced."""
    meta_off = vrh.find_expansion_metadata(rom_bytes)
    raw = rom_bytes[meta_off : meta_off + vrh.EXPANSION_METADATA_STRUCT.size]
    fields = list(vrh.EXPANSION_METADATA_STRUCT.unpack(raw))
    for field_name, new_val in updates.items():
        idx = vrh.EXPANSION_METADATA_FIELDS.index(field_name)
        if field_name in _EXPANSION_METADATA_TEXT_FIELD_SIZES:
            size = _EXPANSION_METADATA_TEXT_FIELD_SIZES[field_name]
            fields[idx] = str(new_val).encode("ascii").ljust(size, b"\x00")[:size]
        else:
            fields[idx] = new_val
    out = bytearray(rom_bytes)
    out[meta_off : meta_off + vrh.EXPANSION_METADATA_STRUCT.size] = vrh.EXPANSION_METADATA_STRUCT.pack(*fields)
    return bytes(out)


def _with_embedded_build_commit(rom_bytes: bytes, new_commit: str) -> bytes:
    """Return a copy of rom_bytes with its embedded ExpansionMetadata.build_commit replaced."""
    return _with_embedded_metadata_fields(rom_bytes, build_commit=new_commit)


def _with_rom_header_revision(rom_bytes: bytes, new_revision: int) -> bytes:
    """Return a checksum-valid copy of rom_bytes with GBA header byte 0xBC set to new_revision
    while leaving embedded ExpansionMetadata.rom_revision untouched (negative control helper)."""
    out = bytearray(rom_bytes)
    out[vrh.HEADER_SOFTWARE_VERSION_OFFSET] = new_revision & 0xFF
    out[vrh.HEADER_CHECKSUM_OFFSET] = vrh.compute_checksum(bytes(out))
    return bytes(out)


def _make_crafted_bps_patch(source_size: int, target_size: int, source_crc: int) -> bytes:
    """Construct a tiny, valid-CRC32 BPS1 patch declaring arbitrary source_size/target_size
    with a TargetRead(1) + TargetCopy(target_size - 1) expansion payload (negative control helper)."""
    body = bytearray(bps_patch.MAGIC)
    body += bps_patch.encode_number(source_size)
    body += bps_patch.encode_number(target_size)
    body += bps_patch.encode_number(0)  # empty metadata
    if target_size >= 1:
        body += bps_patch.encode_number(((1 - 1) << 2) | bps_patch.ACTION_TARGET_READ)
        body += b"\x00"
    if target_size > 1:
        body += bps_patch.encode_number((((target_size - 1) - 1) << 2) | bps_patch.ACTION_TARGET_COPY)
        body += bps_patch.encode_number(0)
    body += struct.pack("<II", source_crc & 0xFFFFFFFF, 0)
    body += struct.pack("<I", bps_patch.crc32(bytes(body)))
    return bytes(body)


def stage_m12_rc_package(
    base_bytes: bytes,
    target_bytes: bytes,
    package_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
    contract: patch_release.BaseContract = patch_release.FE8U_REV0,
    base_mode: str = "fe8u-rev0",
    commit: str | None = None,
    msg_count: int = RC_EXPECTED_MSG_COUNT,
    expected_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Stage a complete M12 patch-only RC package using scripts/modernize/bps_patch.py and
    scripts/modernize/patch_release.py into a fresh non-tracked output directory."""
    repo_root = repo_root.resolve()
    if package_dir.exists():
        raise M12VerificationError(f"RC package staging directory already exists: {package_dir}")

    notices_src = repo_root / NOTICES_REL
    if not notices_src.is_file():
        raise M12VerificationError(f"missing required tracked notices file: {notices_src}")
    notices_bytes = notices_src.read_bytes()

    git_commit = commit if commit is not None else _git_head_sha(repo_root)
    if len(git_commit) != 40 or any(c not in "0123456789abcdef" for c in git_commit):
        raise M12VerificationError("invalid git_commit: expected 40-char lowercase hex SHA-1")

    expected_base_mode = _expected_base_mode_for_contract(contract)
    if base_mode != expected_base_mode:
        raise M12VerificationError(
            f"RC base_mode={base_mode!r} disagrees with base contract (expected {expected_base_mode!r})"
        )

    try:
        patch_release.validate_base(base_bytes, contract)
    except patch_release.PatchReleaseError as err:
        raise M12VerificationError(f"RC base validation failed: {err}") from err

    if len(target_bytes) != RC_ROM_SIZE_BYTES:
        raise M12VerificationError(
            f"RC target ROM size mismatch: got {len(target_bytes)}, expected {RC_ROM_SIZE_BYTES}"
        )

    # Compute the authoritative Grado primary release/AAPCS identity independently of caller input.
    auth_meta = _authoritative_primary_release_metadata(repo_root, commit=git_commit)

    # Validate target GBA header and embedded ExpansionMetadata directly from target bytes!
    try:
        hdr = patch_release._header(target_bytes)
        if (
            hdr["title"] != auth_meta["rom_title"]
            or hdr["game_code"] != auth_meta["rom_game_code"]
            or hdr["maker_code"] != auth_meta["rom_maker_code"]
            or hdr["fixed_byte"] != patch_release.BASE_FIXED_BYTE
            or hdr["revision"] != auth_meta["rom_revision"]
            or hdr["checksum"] != hdr["computed_checksum"]
        ):
            raise M12VerificationError(f"RC target GBA header mismatch: {hdr}")
        embedded = vrh.parse_expansion_metadata(target_bytes)
        embedded_commit = embedded.get("build_commit")
        if not isinstance(embedded_commit, str) or embedded_commit != git_commit:
            raise M12VerificationError(
                f"RC target embedded build_commit={embedded_commit!r} does not match "
                f"package git_commit={git_commit!r}"
            )
        # Always enforce the authoritative primary release/AAPCS identity even when expected_metadata is None.
        vrh.verify_expansion_metadata(target_bytes, auth_meta)
        if expected_metadata is not None:
            if "build_commit" in expected_metadata and expected_metadata["build_commit"] != git_commit:
                raise M12VerificationError(
                    f"RC expected_metadata build_commit={expected_metadata['build_commit']!r} "
                    f"does not match package git_commit={git_commit!r}"
                )
            vrh.verify_expansion_metadata(target_bytes, {**expected_metadata, "build_commit": git_commit})
    except (patch_release.PatchReleaseError, vrh.ExpansionMetadataError) as err:
        raise M12VerificationError(f"RC target metadata check failed: {err}") from err

    if embedded["rom_size_bytes"] != RC_ROM_SIZE_BYTES or embedded["enabled_locale_mask"] != 0x07 or embedded["default_locale_id"] != 0:
        raise M12VerificationError(f"RC target embedded locale/size mismatch: {embedded}")

    # Create deterministic BPS patch via REAL scripts/modernize/bps_patch.py and prove exact roundtrip!
    patch_bytes = bps_patch.create_patch(base_bytes, target_bytes)
    reconstructed = bps_patch.apply_patch(base_bytes, patch_bytes)
    if reconstructed != target_bytes:
        raise M12VerificationError("BPS roundtrip mismatch immediately after create_patch")

    patch_digest = patch_release.sha256(patch_bytes)
    target_digest = patch_release.sha256(target_bytes)
    base_digest = patch_release.sha256(base_bytes)

    embedded_json = _normalize_embedded_metadata(embedded)
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "project": "restoration-of-grado",
        "milestone": "M12",
        "issue": "#340",
        "case_id": "TC-GRADO-M12-001",
        "profile": RC_PROFILE_NAME,
        "locales": list(RC_LOCALES),
        "default_locale": RC_DEFAULT_LOCALE,
        "rom_size_bytes": RC_ROM_SIZE_BYTES,
        "save_compat_epoch": RC_SAVE_COMPAT_EPOCH,
        "msg_count": msg_count,
        "contingency_required": False,
        "contingency_rationale": RC_CONTINGENCY_RATIONALE,
        "base_mode": base_mode,
        "base_rom_sha256": base_digest,
        "base": patch_release._base_record(base_bytes),
        "target_rom_sha256": target_digest,
        "target_rom_title": RC_ROM_TITLE,
        "patch_filename": RC_PATCH_FILENAME,
        "patch_size_bytes": len(patch_bytes),
        "patch_sha256": patch_digest,
        "patch_producer": bps_patch.IDENTITY,
        "git_commit": git_commit,
        "embedded_metadata": embedded_json,
        "allowed_files": sorted(RC_ALLOWED_PACKAGE_FILES),
        "beta_manual_criteria_status": _expected_beta_manual_criteria_status(),
    }

    readme_bytes = _render_rc_readme(
        commit=git_commit,
        base_sha256=base_digest,
        patch_sha256=patch_digest,
        target_sha256=target_digest,
        base_mode=base_mode,
        profile=RC_PROFILE_NAME,
        save_compat_epoch=RC_SAVE_COMPAT_EPOCH,
        msg_count=msg_count,
    )

    package_dir.mkdir(parents=True)
    (package_dir / RC_PATCH_FILENAME).write_bytes(patch_bytes)
    (package_dir / "manifest.json").write_bytes(patch_release.canonical_json(manifest))
    (package_dir / "README.md").write_bytes(readme_bytes)
    (package_dir / "NOTICES.md").write_bytes(notices_bytes)
    (package_dir / "SHA256SUMS.txt").write_bytes(_format_sha256sums(package_dir))

    verify_m12_rc_package(
        base_bytes,
        package_dir,
        repo_root=repo_root,
        contract=contract,
        expected_target_bytes=target_bytes,
        expected_commit=commit,
    )
    return manifest


def _verify_bps_header(
    patch_bytes: bytes,
    *,
    expected_source_size: int,
    expected_target_size: int = RC_ROM_SIZE_BYTES,
) -> tuple[int, int]:
    """Parse the BPS1 header (magic, source_size, target_size, metadata_size VLQs matching
    scripts/modernize/bps_patch.py) and fail closed BEFORE bps_patch.apply_patch on any
    source_size mismatch, target_size mismatch (blocking TargetCopy expansion bombs), or
    nonempty BPS metadata."""
    if len(patch_bytes) < len(bps_patch.MAGIC) + 12 or patch_bytes[: len(bps_patch.MAGIC)] != bps_patch.MAGIC:
        raise M12VerificationError("TEST-COPYRIGHT-PACKAGING: patch missing BPS1 magic or truncated header")
    offset = len(bps_patch.MAGIC)
    try:
        source_size, offset = bps_patch.decode_number(patch_bytes, offset)
        target_size, offset = bps_patch.decode_number(patch_bytes, offset)
        metadata_size, offset = bps_patch.decode_number(patch_bytes, offset)
    except bps_patch.BpsError as err:
        raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: invalid BPS header VLQ: {err}") from err
    if source_size != expected_source_size:
        raise M12VerificationError(
            f"TEST-COPYRIGHT-PACKAGING: BPS header source_size={source_size} "
            f"!= expected {expected_source_size}"
        )
    if target_size != expected_target_size:
        raise M12VerificationError(
            f"TEST-COPYRIGHT-PACKAGING: BPS header target_size={target_size} "
            f"!= expected {expected_target_size}"
        )
    if metadata_size != 0:
        raise M12VerificationError(
            f"TEST-COPYRIGHT-PACKAGING: nonempty BPS metadata rejected (metadata_size={metadata_size})"
        )
    return source_size, target_size


def verify_m12_rc_package(
    base_bytes: bytes,
    package_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
    contract: patch_release.BaseContract = patch_release.FE8U_REV0,
    expected_target_bytes: bytes | None = None,
    expected_commit: str | None = None,
) -> tuple[dict[str, Any], bytes]:
    """Fail-closed TEST-COPYRIGHT-PACKAGING audit + BPS roundtrip reconstruction of an RC package.
    Returns (manifest, reconstructed_target_rom_bytes)."""
    repo_root = repo_root.resolve()
    if package_dir.is_symlink() or not package_dir.is_dir():
        raise M12VerificationError("TEST-COPYRIGHT-PACKAGING: package directory missing or symlinked")

    entries = list(package_dir.iterdir())
    for entry in entries:
        if entry.is_symlink() or not entry.is_file():
            raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: non-regular member rejected: {entry.name}")
        ext = entry.suffix.lower()
        if ext in RC_FORBIDDEN_PACKAGE_EXTENSIONS:
            raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: forbidden artifact extension rejected: {entry.name}")

    present_names = {entry.name for entry in entries}
    if present_names != RC_ALLOWED_PACKAGE_FILES:
        extra = sorted(present_names - RC_ALLOWED_PACKAGE_FILES)
        missing = sorted(RC_ALLOWED_PACKAGE_FILES - present_names)
        raise M12VerificationError(
            f"TEST-COPYRIGHT-PACKAGING: allowlist mismatch (extra={extra}, missing={missing})"
        )

    # Scan every non-patch file for disguised binary magic AND forbidden secrets/credentials/private paths
    for text_name in sorted(RC_ALLOWED_PACKAGE_FILES - {RC_PATCH_FILENAME}):
        raw = (package_dir / text_name).read_bytes()
        head = raw[: source_guard.MAGIC_READ_BYTES]
        sg_magic = source_guard.classify_magic(head)
        ag_magic = artifact_guard.classify_magic(head)
        if sg_magic or ag_magic:
            raise M12VerificationError(
                f"TEST-COPYRIGHT-PACKAGING: disguised binary magic ({sg_magic or ag_magic}) in {text_name}"
            )
        try:
            decoded = raw.decode("utf-8")
        except UnicodeDecodeError as err:
            raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: non-UTF-8 content in {text_name}") from err
        _scan_text_for_forbidden_content(text_name, decoded)

    # Verify NOTICES.md matches tracked source and retains required honest provenance notices
    notices_raw = (package_dir / "NOTICES.md").read_bytes()
    tracked_notices = (repo_root / NOTICES_REL).read_bytes()
    if notices_raw != tracked_notices:
        raise M12VerificationError("TEST-COPYRIGHT-PACKAGING: staged NOTICES.md drifted from tracked NOTICES.md")
    notices_txt = notices_raw.decode("utf-8")
    for marker in _REQUIRED_NOTICES_MARKERS:
        if marker not in notices_txt:
            raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: NOTICES.md missing required honesty marker {marker!r}")

    # Verify SHA256SUMS.txt covers every other file with exact SHA-256 digests
    sums_lines = (package_dir / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines()
    expected_sum_targets = sorted(RC_ALLOWED_PACKAGE_FILES - {"SHA256SUMS.txt"})
    if len(sums_lines) != len(expected_sum_targets):
        raise M12VerificationError("TEST-COPYRIGHT-PACKAGING: SHA256SUMS.txt entry count mismatch")
    seen_targets: list[str] = []
    for line in sums_lines:
        parts = line.split("  ")
        if len(parts) != 2 or len(parts[0]) != 64:
            raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: malformed SHA256SUMS.txt line: {line!r}")
        digest, fname = parts
        if fname not in RC_ALLOWED_PACKAGE_FILES or fname == "SHA256SUMS.txt":
            raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: unexpected file in SHA256SUMS.txt: {fname!r}")
        actual = patch_release.sha256((package_dir / fname).read_bytes())
        if actual != digest:
            raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: SHA256SUMS.txt mismatch for {fname}")
        seen_targets.append(fname)
    if sorted(seen_targets) != expected_sum_targets:
        raise M12VerificationError("TEST-COPYRIGHT-PACKAGING: SHA256SUMS.txt target set mismatch")

    # Verify canonical manifest.json & required RC metadata fields
    manifest_raw = (package_dir / "manifest.json").read_bytes()
    try:
        manifest = json.loads(manifest_raw.decode("utf-8"))
    except ValueError as err:
        raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: malformed manifest.json: {err}") from err
    if not isinstance(manifest, dict) or patch_release.canonical_json(manifest) != manifest_raw:
        raise M12VerificationError("TEST-COPYRIGHT-PACKAGING: manifest.json is not canonical JSON")

    _scan_json_values_for_prohibited_uris(manifest)
    manifest_keys = set(manifest.keys())
    if manifest_keys != RC_MANIFEST_ALLOWED_KEYS:
        extra_keys = sorted(manifest_keys - RC_MANIFEST_ALLOWED_KEYS)
        missing_keys = sorted(RC_MANIFEST_ALLOWED_KEYS - manifest_keys)
        raise M12VerificationError(
            f"TEST-COPYRIGHT-PACKAGING: manifest.json schema key mismatch (extra={extra_keys}, missing={missing_keys})"
        )

    required_exact = {
        "schema_version": 1,
        "project": "restoration-of-grado",
        "milestone": "M12",
        "issue": "#340",
        "case_id": "TC-GRADO-M12-001",
        "profile": RC_PROFILE_NAME,
        "locales": RC_LOCALES,
        "default_locale": RC_DEFAULT_LOCALE,
        "rom_size_bytes": RC_ROM_SIZE_BYTES,
        "save_compat_epoch": RC_SAVE_COMPAT_EPOCH,
        "msg_count": RC_EXPECTED_MSG_COUNT,
        "contingency_required": False,
        "contingency_rationale": RC_CONTINGENCY_RATIONALE,
        "target_rom_title": RC_ROM_TITLE,
        "patch_filename": RC_PATCH_FILENAME,
        "patch_producer": bps_patch.IDENTITY,
        "allowed_files": sorted(RC_ALLOWED_PACKAGE_FILES),
    }
    for key, exp_val in required_exact.items():
        if manifest.get(key) != exp_val:
            raise M12VerificationError(
                f"TEST-COPYRIGHT-PACKAGING: manifest.{key}={manifest.get(key)!r} != expected {exp_val!r}"
            )
    commit_val = manifest.get("git_commit")
    if not isinstance(commit_val, str) or len(commit_val) != 40 or any(c not in "0123456789abcdef" for c in commit_val):
        raise M12VerificationError("TEST-COPYRIGHT-PACKAGING: manifest.git_commit invalid")

    _validate_beta_manual_criteria_status(manifest.get("beta_manual_criteria_status"))

    expected_base_mode = _expected_base_mode_for_contract(contract)
    if manifest.get("base_mode") != expected_base_mode:
        raise M12VerificationError(
            f"TEST-COPYRIGHT-PACKAGING: manifest.base_mode={manifest.get('base_mode')!r} "
            f"!= expected {expected_base_mode!r}"
        )

    # Validate base contract and base record in manifest
    try:
        patch_release.validate_base(base_bytes, contract)
    except patch_release.PatchReleaseError as err:
        raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: base validation failed: {err}") from err
    verified_base_sha256 = patch_release.sha256(base_bytes)
    if manifest.get("base_rom_sha256") != verified_base_sha256 or manifest.get("base") != patch_release._base_record(base_bytes):
        raise M12VerificationError("TEST-COPYRIGHT-PACKAGING: manifest base record mismatch")

    # Verify BPS1 header (exact source_size, exact target_size, and empty metadata) BEFORE
    # calling bps_patch.apply_patch so malformed/expansion-bomb patches fail instantaneously!
    patch_bytes = (package_dir / RC_PATCH_FILENAME).read_bytes()
    _verify_bps_header(
        patch_bytes,
        expected_source_size=len(base_bytes),
        expected_target_size=RC_ROM_SIZE_BYTES,
    )
    verified_patch_sha256 = patch_release.sha256(patch_bytes)
    if manifest.get("patch_size_bytes") != len(patch_bytes) or manifest.get("patch_sha256") != verified_patch_sha256:
        raise M12VerificationError("TEST-COPYRIGHT-PACKAGING: manifest patch digest/size mismatch")

    try:
        reconstructed = bps_patch.apply_patch(base_bytes, patch_bytes)
    except bps_patch.BpsError as err:
        raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: BPS apply failed: {err}") from err

    if len(reconstructed) != RC_ROM_SIZE_BYTES:
        raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: patched ROM size {len(reconstructed)} != {RC_ROM_SIZE_BYTES}")
    verified_target_sha256 = patch_release.sha256(reconstructed)
    if verified_target_sha256 != manifest.get("target_rom_sha256"):
        raise M12VerificationError("TEST-COPYRIGHT-PACKAGING: reconstructed ROM SHA-256 mismatch vs manifest")
    if expected_target_bytes is not None and reconstructed != expected_target_bytes:
        raise M12VerificationError("TEST-COPYRIGHT-PACKAGING: reconstructed ROM bytes != built primary ROM")

    # Verify reconstructed ROM's GBA header and authoritative release/AAPCS embedded ExpansionMetadata
    # independently of manifest.embedded_metadata (rejecting debug ROMs or foreign config fingerprints
    # even when copied verbatim into manifest.json!).
    auth_meta = _authoritative_primary_release_metadata(repo_root, commit=commit_val)
    auth_meta_no_commit = {k: v for k, v in auth_meta.items() if k != "build_commit"}
    try:
        hdr = patch_release._header(reconstructed)
        if (
            hdr["title"] != auth_meta["rom_title"]
            or hdr["game_code"] != auth_meta["rom_game_code"]
            or hdr["maker_code"] != auth_meta["rom_maker_code"]
            or hdr["fixed_byte"] != patch_release.BASE_FIXED_BYTE
            or hdr["revision"] != auth_meta["rom_revision"]
            or hdr["checksum"] != hdr["computed_checksum"]
        ):
            raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: reconstructed ROM header invalid: {hdr}")
        emb = vrh.verify_expansion_metadata(reconstructed, auth_meta_no_commit)
        if emb["rom_size_bytes"] != RC_ROM_SIZE_BYTES or emb["enabled_locale_mask"] != 0x07 or emb["default_locale_id"] != 0:
            raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: reconstructed ROM metadata mismatch: {emb}")
    except (patch_release.PatchReleaseError, vrh.ExpansionMetadataError) as err:
        raise M12VerificationError(f"TEST-COPYRIGHT-PACKAGING: reconstructed ROM verification failed: {err}") from err

    reconstructed_metadata = _normalize_embedded_metadata(emb)
    manifest_embedded = manifest.get("embedded_metadata")
    if not isinstance(manifest_embedded, dict) or not manifest_embedded or manifest_embedded != reconstructed_metadata:
        raise M12VerificationError(
            "TEST-COPYRIGHT-PACKAGING: manifest.embedded_metadata missing, empty, or does not match "
            "reconstructed ROM embedded metadata"
        )
    if reconstructed_metadata.get("build_commit") != commit_val:
        raise M12VerificationError(
            f"TEST-COPYRIGHT-PACKAGING: reconstructed ROM embedded build_commit="
            f"{reconstructed_metadata.get('build_commit')!r} does not match manifest.git_commit={commit_val!r}"
        )

    bound_commit = expected_commit if expected_commit is not None else _git_head_sha(repo_root)
    if (
        not isinstance(bound_commit, str)
        or len(bound_commit) != 40
        or any(c not in "0123456789abcdef" for c in bound_commit)
    ):
        raise M12VerificationError(
            f"TEST-COPYRIGHT-PACKAGING: invalid expected_commit={bound_commit!r}"
        )
    if commit_val != bound_commit:
        raise M12VerificationError(
            f"TEST-COPYRIGHT-PACKAGING: package git_commit={commit_val!r} does not match "
            f"expected candidate HEAD={bound_commit!r}"
        )

    # Verify packaged README.md byte-for-byte against the deterministic renderer using verified identities!
    expected_readme = _render_rc_readme(
        commit=commit_val,
        base_sha256=verified_base_sha256,
        patch_sha256=verified_patch_sha256,
        target_sha256=verified_target_sha256,
        base_mode=expected_base_mode,
        profile=RC_PROFILE_NAME,
        save_compat_epoch=RC_SAVE_COMPAT_EPOCH,
        msg_count=RC_EXPECTED_MSG_COUNT,
    )
    actual_readme = (package_dir / "README.md").read_bytes()
    if actual_readme != expected_readme:
        raise M12VerificationError(
            "TEST-COPYRIGHT-PACKAGING: staged README.md does not match deterministic RC package README renderer"
        )

    return manifest, reconstructed


def _verify_artifact_guard_negative_control(repo_root: Path) -> dict[str, Any]:
    """Prove current repository HEAD passes artifact_guard.py with 0 findings AND injecting a
    raw .gba ROM filename/magic or .bps patch into a disposable git repo fails artifact_guard.py loudly!"""
    cp_head = subprocess.run(
        [sys.executable, str(repo_root / "scripts/artifact_guard.py"), "--revision", "HEAD"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if cp_head.returncode != 0:
        raise M12VerificationError(
            f"TEST-COPYRIGHT-PACKAGING: current HEAD failed artifact_guard (rc={cp_head.returncode}): "
            f"{cp_head.stdout} {cp_head.stderr}"
        )

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grado_m12_artguard_", dir=build_dir) as td_str:
        td = Path(td_str)
        env = dict(os.environ)
        for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
            env.pop(k, None)

        def _git(*args: str) -> None:
            cp = subprocess.run(["git", *args], cwd=td, env=env, capture_output=True, text=True, check=False)
            if cp.returncode != 0:
                raise M12VerificationError(f"disposable git {' '.join(args)} failed: {cp.stderr}")

        _git("init", "-q")
        _git("config", "user.email", "m12-test@example.invalid")
        _git("config", "user.name", "M12 Test")

        # Stage a raw .gba file carrying real GBA header magic + a disguised .bps patch binary
        fake_gba = bytearray(0xC0)
        fake_gba[4:20] = artifact_guard.GBA_LOGO_PREFIX
        fake_gba[0xB2] = 0x96
        (td / "leaked_rom.gba").write_bytes(bytes(fake_gba))
        (td / "leaked_patch.bps").write_bytes(b"BPS1\x80\x80\x80" + b"\x00" * 12)
        _git("add", "leaked_rom.gba", "leaked_patch.bps")

        cp_ag = subprocess.run(
            [sys.executable, str(repo_root / "scripts/artifact_guard.py"), "--index"],
            cwd=td,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_ag.returncode != 1:
            raise M12VerificationError(
                f"artifact_guard negative control expected exit 1, got {cp_ag.returncode}: {cp_ag.stdout} {cp_ag.stderr}"
            )
        out_txt = cp_ag.stdout
        for required_finding in (
            "leaked_rom.gba: prohibited-extension",
            "leaked_rom.gba: prohibited-magic-gba-header",
            "leaked_patch.bps: prohibited-extension",
            "leaked_patch.bps: prohibited-magic-bps-patch",
        ):
            if required_finding not in out_txt:
                raise M12VerificationError(
                    f"artifact_guard negative control missing expected finding {required_finding!r} in:\n{out_txt}"
                )

    return {
        "repo_head_findings": 0,
        "disposable_git_injection_exit_code": cp_ag.returncode,
        "detected_findings": sorted(line.strip() for line in out_txt.splitlines() if line.strip()),
    }


def _boot_patched_rom_smoke(patched_rom_path: Path, elf_path: Path, repo_root: Path) -> dict[str, Any]:
    """Boot the BPS-roundtripped patched primary ROM live on ARM7TDMI libmGBA and prove
    monotonic VBlank progression + ProcScr_ExpansionLanguageSelector activation on unset SRAM."""
    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    nm = shutil.which("arm-none-eabi-nm") or shutil.which("nm")
    if not nm:
        raise M12VerificationError("arm-none-eabi-nm required for patched ROM libmGBA boot smoke")
    m0b = _load_py("grado_m0b_m12_boot", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
    m11 = _load_py("grado_m11_m12_boot", "examples/restoration-of-grado/m11/verify_m11_slice.py", repo_root)
    syms = m0b._read_elf_symbols(elf_path, nm, repo_root=repo_root)
    resolver = probe_bindings.ElfSymbolResolver(elf_path)
    lang_sel_addr = resolver("ProcScr_ExpansionLanguageSelector")[0]
    gclk_hex = f"0x{syms['gGameClock'][0]:08X}"
    gclk_key = gclk_hex.lower()

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grado_m12_patchboot_", dir=build_dir) as td_str:
        td = Path(td_str)
        unset_sram = td / "unset.sav"
        unset_sram.write_bytes(m11._build_blank_epoch256_sram(repo_root, explicit_locale=None))
        probes = [{"address": gclk_hex, "size": 4}] + [
            {"address": f"sProcArray+0x{i * 0x6C:X}", "size": 4} for i in range(16)
        ]
        sp = td / "patched_boot.json"
        sp.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "name": "m12-patched-primary-boot",
                    "frames": [
                        {"start": 90, "end": 95, "keys": ["A"]},
                        {"start": 155, "end": 160, "keys": ["START"]},
                        {"start": 220, "end": 225, "keys": ["A"]},
                        {"start": 285, "end": 290, "keys": ["START"]},
                    ],
                    "checkpoints": [
                        {"name": "early", "frame": 360, "framebuffer": False, "probes": probes},
                        {"name": "settled", "frame": 600, "framebuffer": False, "probes": probes},
                    ],
                }
            ),
            encoding="utf-8",
        )
        cap = gba_playtest.capture(
            patched_rom_path,
            gba_playtest.load_scenario(sp, symbol_resolver=resolver),
            sram_image=unset_sram,
        )
        cp_map = {
            c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
            for c in cap["checkpoints"]
        }
        clk_delta = cp_map["settled"][gclk_key] - cp_map["early"][gclk_key]
        selector_seen = any(
            cp_map[cn].get(f"sprocarray+0x{i * 0x6c:x}") == lang_sel_addr
            for cn in ("early", "settled")
            for i in range(16)
        )
        if clk_delta < 100 or not selector_seen:
            raise M12VerificationError(
                f"patched ROM live boot failed: clk_delta={clk_delta}, selector_seen={selector_seen}"
            )
    return {
        "booted_on_libmgba": True,
        "vblank_clock_delta": clk_delta,
        "runtime_locale_selector_active": selector_seen,
    }


def _make_synthetic_primary_target(repo_root: Path, commit: str) -> bytes:
    """Build a valid synthetic 32 MiB Grado primary target image for pure host-only CI unit tests
    when no compiled ROM exists yet; never used when real built primary ROM is supplied."""
    ident = load_identity(
        repo_root / "config.mk",
        config_preset="release",
        abi="aapcs",
        rom_size=None,
        repo_root=repo_root,
        project="restoration-of-grado",
        project_profile="primary",
    )
    meta = ident.to_dict()
    meta["build_commit"] = commit
    buf = bytearray(RC_ROM_SIZE_BYTES)
    buf[0x00:0x04] = b"\x2E\x00\x00\xEA"
    buf[0x04:0x14] = artifact_guard.GBA_LOGO_PREFIX
    buf[0xA0:0xAC] = RC_ROM_TITLE.encode("ascii")
    buf[0xAC:0xB0] = patch_release.BASE_GAME_CODE.encode("ascii")
    buf[0xB0:0xB2] = patch_release.BASE_MAKER_CODE.encode("ascii")
    buf[0xB2] = patch_release.BASE_FIXED_BYTE
    buf[0xBC] = patch_release.BASE_REVISION
    buf[0xBD] = vrh.compute_checksum(bytes(buf))
    # Embed real ExpansionMetadata struct at 0x1000
    ver_parts = [int(x) for x in meta["version_string"].split(".")]
    packed_meta = vrh.EXPANSION_METADATA_STRUCT.pack(
        vrh.EXPANSION_METADATA_MAGIC,
        ver_parts[0],
        ver_parts[1],
        ver_parts[2],
        0,
        meta["version_packed"],
        meta["version_string"].encode("ascii").ljust(16, b"\x00"),
        commit.encode("ascii").ljust(41, b"\x00"),
        meta["config_fingerprint"].encode("ascii").ljust(17, b"\x00"),
        meta["config_preset"].encode("ascii").ljust(8, b"\x00"),
        meta["abi"].encode("ascii").ljust(12, b"\x00"),
        RC_ROM_TITLE.encode("ascii").ljust(13, b"\x00"),
        patch_release.BASE_GAME_CODE.encode("ascii").ljust(5, b"\x00"),
        patch_release.BASE_MAKER_CODE.encode("ascii").ljust(3, b"\x00"),
        patch_release.BASE_REVISION,
        RC_ROM_SIZE_BYTES,
        0x07,
        0,
        0,
        b"\x00\x00",
    )
    buf[0x1000 : 0x1000 + len(packed_meta)] = packed_meta
    # Deterministic upper-bank marker
    buf[0x01000000 : 0x01000010] = b"GRADO-M12-SYNTH!"
    return bytes(buf)


def check_m12_patch_packaging_and_copyright(
    repo_root: Path = REPO_ROOT,
    *,
    primary_rom: Path | None = None,
    primary_elf: Path | None = None,
    explicit_base_rom: Path | None = None,
    boot_patched_rom: bool = True,
    allow_synthetic_target_if_unbuilt: bool = False,
) -> dict[str, Any]:
    """Execute complete TEST-COPYRIGHT-PACKAGING verification:
      1. Stage & verify RC package via scripts/modernize/bps_patch.py + patch_release.py
         against deterministic synthetic 16 MiB base (always) and optional real FE8U rev-0
         base (if locally available, without logging/copying/committing its path or bytes).
      2. Prove exact byte-for-byte BPS roundtrip + live libmGBA boot of patched ROM.
      3. Prove all 4 fail-closed negative controls:
         - 1-byte corrupted .bps fails CRC32/roundtrip
         - wrong base ROM fails CRC32/base validation
         - injecting .gba, .bios, or secret token into staged package fails loudly
         - injecting raw .gba/.bps into disposable git repo fails scripts/artifact_guard.py."""
    repo_root = repo_root.resolve()
    # Explicit --base-rom MUST be validated fail-closed immediately; never fall back to
    # automatic discovery or synthetic-only ok! Silent skip is strictly for automatic discovery.
    if explicit_base_rom is not None:
        real_base: bytes | None = _load_explicit_real_fe8u_base(explicit_base_rom)
    else:
        real_base = _discover_optional_real_fe8u_base(repo_root)

    commit = _git_head_sha(repo_root)
    p_rom = (primary_rom if primary_rom is not None else repo_root / PRIMARY_ROM_REL).resolve()
    p_elf = (primary_elf if primary_elf is not None else repo_root / PRIMARY_ELF_REL).resolve()

    using_real_rom = p_rom.is_file()
    if not using_real_rom:
        if not allow_synthetic_target_if_unbuilt:
            raise M12VerificationError(f"missing built primary ROM for RC packaging: {p_rom}")
        target_bytes = _make_synthetic_primary_target(repo_root, commit)
        msg_count = RC_EXPECTED_MSG_COUNT
    else:
        if boot_patched_rom and not p_elf.is_file():
            raise M12VerificationError(
                f"missing primary ELF required for patched ROM live boot verification: {p_elf}"
            )
        target_bytes = p_rom.read_bytes()
        msg_count = RC_EXPECTED_MSG_COUNT
        if p_elf.is_file():
            nm = shutil.which("arm-none-eabi-nm") or shutil.which("nm")
            if nm:
                m0b = _load_py("grado_m0b_m12_pkg", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
                syms = m0b._read_elf_symbols(p_elf, nm, repo_root=repo_root)
                msg_count = syms["gMsgTable"][1] // 4

    exp_meta = _authoritative_primary_release_metadata(repo_root, commit=commit)

    syn_base, syn_contract = make_synthetic_fe8u_base()
    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    negative_controls: dict[str, str] = {}
    boot_report: dict[str, Any] | None = None
    real_base_report: dict[str, Any] = {
        "tested": False,
        "status": "not_tested",
        "reason": "no local FE8U rev-0 base image present",
    }

    with tempfile.TemporaryDirectory(prefix="grado_m12_pkg_", dir=build_dir) as td_str:
        td = Path(td_str)

        # 1. Stage & verify deterministic synthetic 16 MiB base -> primary 32 MiB RC package
        pkg_dir = td / "rc-package-synthetic"
        manifest = stage_m12_rc_package(
            syn_base,
            target_bytes,
            pkg_dir,
            repo_root=repo_root,
            contract=syn_contract,
            base_mode="synthetic-16m-ci-control",
            commit=commit,
            msg_count=msg_count,
            expected_metadata=exp_meta,
        )
        _, reconstructed_syn = verify_m12_rc_package(
            syn_base,
            pkg_dir,
            repo_root=repo_root,
            contract=syn_contract,
            expected_target_bytes=target_bytes,
        )

        # Live libmGBA boot of the BPS-roundtripped patched ROM!
        if boot_patched_rom and using_real_rom:
            if not p_elf.is_file():
                raise M12VerificationError(
                    f"missing primary ELF required for patched ROM live boot verification: {p_elf}"
                )
            readelf = shutil.which("arm-none-eabi-readelf") or shutil.which("readelf")
            objcopy = shutil.which("arm-none-eabi-objcopy") or shutil.which("objcopy")
            if not (readelf and objcopy):
                raise M12VerificationError(
                    "arm-none-eabi-{readelf,objcopy} required for patched ROM/ELF PT_LOAD binding"
                )
            patched_path = td / "roundtripped_primary.gba"
            patched_path.write_bytes(reconstructed_syn)
            try:
                _verify_elf_pt_load_rom_binding(
                    patched_path, p_elf, readelf=readelf, objcopy=objcopy, repo_root=repo_root
                )
                boot_report = _boot_patched_rom_smoke(patched_path, p_elf, repo_root)
            finally:
                patched_path.unlink(missing_ok=True)

        # 2. Real FE8U rev-0 base ROM roundtrip (explicitly validated above or auto-discovered;
        #    never logs/copies/commits path or bytes!)
        if real_base is not None:
            real_pkg_dir = td / "rc-package-fe8u"
            try:
                real_manifest = stage_m12_rc_package(
                    real_base,
                    target_bytes,
                    real_pkg_dir,
                    repo_root=repo_root,
                    contract=patch_release.FE8U_REV0,
                    base_mode="fe8u-rev0",
                    commit=commit,
                    msg_count=msg_count,
                    expected_metadata=exp_meta,
                )
                real_base_report = {
                    "tested": True,
                    "status": "ok",
                    "base_contract": "FE8U_REV0",
                    "git_commit": real_manifest["git_commit"],
                    "patch_size_bytes": real_manifest["patch_size_bytes"],
                    "patch_sha256": real_manifest["patch_sha256"],
                    "target_rom_sha256": real_manifest["target_rom_sha256"],
                    "target_roundtrip_exact": True,
                }
            finally:
                shutil.rmtree(real_pkg_dir, ignore_errors=True)

        # 3. Negative Control 1: Corrupt 1 byte inside staged .bps -> CRC32 / roundtrip fails loudly!
        bps_bytes = (pkg_dir / RC_PATCH_FILENAME).read_bytes()
        corrupt_bps = bytearray(bps_bytes)
        corrupt_bps[len(corrupt_bps) // 2] ^= 0xFF
        try:
            bps_patch.apply_patch(syn_base, bytes(corrupt_bps))
        except bps_patch.BpsError as err:
            negative_controls["corrupt_bps_1byte"] = str(err)
        else:
            raise M12VerificationError("negative control corrupt_bps_1byte unexpectedly succeeded!")

        # 4. Negative Control 2: Wrong base ROM -> BPS source CRC32 mismatch fails loudly!
        wrong_base = bytearray(syn_base)
        wrong_base[-1] ^= 0x01
        try:
            bps_patch.apply_patch(bytes(wrong_base), bps_bytes)
        except bps_patch.BpsError as err:
            negative_controls["wrong_base_rom"] = str(err)
        else:
            raise M12VerificationError("negative control wrong_base_rom unexpectedly succeeded!")

        # 5. Negative Control 3a: Injecting a .gba file into staged package fails loudly!
        pkg_gba = td / "neg-gba"
        shutil.copytree(pkg_dir, pkg_gba)
        try:
            fake_rom = bytearray(0xC0)
            fake_rom[4:20] = artifact_guard.GBA_LOGO_PREFIX
            fake_rom[0xB2] = 0x96
            (pkg_gba / "forbidden.gba").write_bytes(bytes(fake_rom))
            try:
                verify_m12_rc_package(syn_base, pkg_gba, repo_root=repo_root, contract=syn_contract)
            except M12VerificationError as err:
                negative_controls["inject_gba_file"] = str(err)
            else:
                raise M12VerificationError("negative control inject_gba_file unexpectedly passed!")
        finally:
            shutil.rmtree(pkg_gba, ignore_errors=True)

        # 6. Negative Control 3b: Injecting a .bios file into staged package fails loudly!
        pkg_bios = td / "neg-bios"
        shutil.copytree(pkg_dir, pkg_bios)
        try:
            (pkg_bios / "gba.bios").write_bytes(b"\x00" * 64)
            try:
                verify_m12_rc_package(syn_base, pkg_bios, repo_root=repo_root, contract=syn_contract)
            except M12VerificationError as err:
                negative_controls["inject_bios_file"] = str(err)
            else:
                raise M12VerificationError("negative control inject_bios_file unexpectedly passed!")
        finally:
            shutil.rmtree(pkg_bios, ignore_errors=True)

        # 7. Negative Control 3c: Injecting a secret token into README.md (even with updated SHA256SUMS!) fails loudly!
        pkg_sec = td / "neg-secret"
        shutil.copytree(pkg_dir, pkg_sec)
        try:
            synth_token = "ghp_" + ("A1b2C3d4E5" * 4)
            (pkg_sec / "README.md").write_text(
                (pkg_sec / "README.md").read_text(encoding="utf-8") + f"\nLeaked: {synth_token}\n",
                encoding="utf-8",
            )
            (pkg_sec / "SHA256SUMS.txt").write_bytes(_format_sha256sums(pkg_sec))
            try:
                verify_m12_rc_package(syn_base, pkg_sec, repo_root=repo_root, contract=syn_contract)
            except M12VerificationError as err:
                negative_controls["inject_secret_token"] = str(err)
            else:
                raise M12VerificationError("negative control inject_secret_token unexpectedly passed!")
        finally:
            shutil.rmtree(pkg_sec, ignore_errors=True)

        # 8. Negative Control 3d: Older/mismatched embedded build_commit rejected before BPS creation!
        stale_commit = "0" * 40 if commit != "0" * 40 else "1" * 40
        stale_target = _with_embedded_build_commit(target_bytes, stale_commit)
        pkg_stale = td / "neg-stale-commit"
        try:
            stage_m12_rc_package(
                syn_base,
                stale_target,
                pkg_stale,
                repo_root=repo_root,
                contract=syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=commit,
                msg_count=msg_count,
                expected_metadata=exp_meta,
            )
        except M12VerificationError as err:
            if pkg_stale.exists():
                raise M12VerificationError("negative control stale_build_commit_target created staging dir!")
            negative_controls["stale_build_commit_target"] = str(err)
        else:
            raise M12VerificationError("negative control stale_build_commit_target unexpectedly passed!")

        # 9. Negative Control 3e: Clearing manifest.embedded_metadata (even with refreshed SHA256SUMS!) fails audit!
        pkg_empty_meta = td / "neg-empty-embedded-meta"
        shutil.copytree(pkg_dir, pkg_empty_meta)
        try:
            bad_manifest = dict(manifest)
            bad_manifest["embedded_metadata"] = {}
            (pkg_empty_meta / "manifest.json").write_bytes(patch_release.canonical_json(bad_manifest))
            (pkg_empty_meta / "SHA256SUMS.txt").write_bytes(_format_sha256sums(pkg_empty_meta))
            try:
                verify_m12_rc_package(syn_base, pkg_empty_meta, repo_root=repo_root, contract=syn_contract)
            except M12VerificationError as err:
                negative_controls["manifest_embedded_metadata_cleared"] = str(err)
            else:
                raise M12VerificationError("negative control manifest_embedded_metadata_cleared unexpectedly passed!")
        finally:
            shutil.rmtree(pkg_empty_meta, ignore_errors=True)

        # 10. Negative Control 3f: Unrelated valid manifest.git_commit (even with refreshed SHA256SUMS!) fails audit!
        pkg_bad_commit = td / "neg-bad-manifest-commit"
        shutil.copytree(pkg_dir, pkg_bad_commit)
        try:
            bad_manifest = dict(manifest)
            bad_manifest["git_commit"] = stale_commit
            (pkg_bad_commit / "manifest.json").write_bytes(patch_release.canonical_json(bad_manifest))
            (pkg_bad_commit / "SHA256SUMS.txt").write_bytes(_format_sha256sums(pkg_bad_commit))
            try:
                verify_m12_rc_package(syn_base, pkg_bad_commit, repo_root=repo_root, contract=syn_contract)
            except M12VerificationError as err:
                negative_controls["manifest_git_commit_mismatch"] = str(err)
            else:
                raise M12VerificationError("negative control manifest_git_commit_mismatch unexpectedly passed!")
        finally:
            shutil.rmtree(pkg_bad_commit, ignore_errors=True)

        # 10b. Negative Control 3g: Empty or unrelated README.md (even with refreshed SHA256SUMS!) fails audit!
        for neg_key, bad_readme in (
            ("readme_empty_tamper", b""),
            ("readme_unrelated_tamper", b"# Unrelated notes\nNo patch or build instructions.\n"),
        ):
            pkg_readme = td / f"neg-{neg_key}"
            shutil.copytree(pkg_dir, pkg_readme)
            try:
                (pkg_readme / "README.md").write_bytes(bad_readme)
                (pkg_readme / "SHA256SUMS.txt").write_bytes(_format_sha256sums(pkg_readme))
                try:
                    verify_m12_rc_package(syn_base, pkg_readme, repo_root=repo_root, contract=syn_contract)
                except M12VerificationError as err:
                    negative_controls[neg_key] = str(err)
                else:
                    raise M12VerificationError(f"negative control {neg_key} unexpectedly passed!")
            finally:
                shutil.rmtree(pkg_readme, ignore_errors=True)

        # 10c. Negative Control 3h: Debug ROM / wrong config_fingerprint copied verbatim into manifest
        #      (with matching README and refreshed SHA256SUMS!) MUST be rejected by BOTH staging
        #      (even with expected_metadata=None) and standalone verify_m12_rc_package!
        debug_ident = load_identity(
            repo_root / "config.mk",
            config_preset="debug",
            abi="aapcs",
            rom_size=None,
            repo_root=repo_root,
            project="restoration-of-grado",
            project_profile=RC_PROFILE_NAME,
        )
        wrong_fp = "0" * 16 if exp_meta["config_fingerprint"] != "0" * 16 else "f" * 16
        for neg_key, mutated_target in (
            (
                "debug_rom_copied_to_manifest",
                _with_embedded_metadata_fields(
                    target_bytes,
                    config_preset="debug",
                    config_fingerprint=debug_ident.config_fingerprint,
                ),
            ),
            (
                "wrong_config_fingerprint_copied_to_manifest",
                _with_embedded_metadata_fields(target_bytes, config_fingerprint=wrong_fp),
            ),
        ):
            pkg_stage_bad = td / f"neg-stage-{neg_key}"
            stage_err_msg = ""
            try:
                stage_m12_rc_package(
                    syn_base,
                    mutated_target,
                    pkg_stage_bad,
                    repo_root=repo_root,
                    contract=syn_contract,
                    base_mode="synthetic-16m-ci-control",
                    commit=commit,
                    msg_count=msg_count,
                    expected_metadata=None,
                )
            except M12VerificationError as stage_err:
                if pkg_stage_bad.exists():
                    raise M12VerificationError(f"negative control {neg_key} created staging dir!")
                stage_err_msg = str(stage_err)
            else:
                raise M12VerificationError(f"stage_m12_rc_package unexpectedly accepted {neg_key}!")

            pkg_audit_bad = td / f"neg-audit-{neg_key}"
            shutil.copytree(pkg_dir, pkg_audit_bad)
            try:
                bad_patch = bps_patch.create_patch(syn_base, mutated_target)
                bad_patch_sha = patch_release.sha256(bad_patch)
                bad_target_sha = patch_release.sha256(mutated_target)
                bad_emb = _normalize_embedded_metadata(vrh.parse_expansion_metadata(mutated_target))
                bad_manifest = {
                    **manifest,
                    "patch_size_bytes": len(bad_patch),
                    "patch_sha256": bad_patch_sha,
                    "target_rom_sha256": bad_target_sha,
                    "embedded_metadata": bad_emb,
                }
                (pkg_audit_bad / RC_PATCH_FILENAME).write_bytes(bad_patch)
                (pkg_audit_bad / "manifest.json").write_bytes(patch_release.canonical_json(bad_manifest))
                (pkg_audit_bad / "README.md").write_bytes(
                    _render_rc_readme(
                        commit=commit,
                        base_sha256=patch_release.sha256(syn_base),
                        patch_sha256=bad_patch_sha,
                        target_sha256=bad_target_sha,
                        base_mode="synthetic-16m-ci-control",
                        profile=RC_PROFILE_NAME,
                        save_compat_epoch=RC_SAVE_COMPAT_EPOCH,
                        msg_count=msg_count,
                    )
                )
                (pkg_audit_bad / "SHA256SUMS.txt").write_bytes(_format_sha256sums(pkg_audit_bad))
                try:
                    verify_m12_rc_package(syn_base, pkg_audit_bad, repo_root=repo_root, contract=syn_contract)
                except M12VerificationError as audit_err:
                    negative_controls[neg_key] = f"stage={stage_err_msg}; audit={audit_err}"
                else:
                    raise M12VerificationError(f"verify_m12_rc_package unexpectedly accepted {neg_key}!")
            finally:
                shutil.rmtree(pkg_audit_bad, ignore_errors=True)

        # 10d. Negative Control 3i: Nonempty BPS metadata (even with unchanged target ROM bytes,
        #      refreshed manifest digest/size, matching README.md, and updated SHA256SUMS.txt!) MUST fail!
        pkg_bps_meta = td / "neg-bps-metadata"
        shutil.copytree(pkg_dir, pkg_bps_meta)
        try:
            meta_patch = bps_patch.create_patch(
                syn_base, target_bytes, metadata=b"secret=123 /private/path"
            )
            meta_patch_sha = patch_release.sha256(meta_patch)
            meta_manifest = {
                **manifest,
                "patch_size_bytes": len(meta_patch),
                "patch_sha256": meta_patch_sha,
            }
            (pkg_bps_meta / RC_PATCH_FILENAME).write_bytes(meta_patch)
            (pkg_bps_meta / "manifest.json").write_bytes(patch_release.canonical_json(meta_manifest))
            (pkg_bps_meta / "README.md").write_bytes(
                _render_rc_readme(
                    commit=commit,
                    base_sha256=patch_release.sha256(syn_base),
                    patch_sha256=meta_patch_sha,
                    target_sha256=manifest["target_rom_sha256"],
                    base_mode="synthetic-16m-ci-control",
                    profile=RC_PROFILE_NAME,
                    save_compat_epoch=RC_SAVE_COMPAT_EPOCH,
                    msg_count=msg_count,
                )
            )
            (pkg_bps_meta / "SHA256SUMS.txt").write_bytes(_format_sha256sums(pkg_bps_meta))
            try:
                verify_m12_rc_package(syn_base, pkg_bps_meta, repo_root=repo_root, contract=syn_contract)
            except M12VerificationError as meta_err:
                negative_controls["bps_nonempty_metadata"] = str(meta_err)
            else:
                raise M12VerificationError("negative control bps_nonempty_metadata unexpectedly passed!")
        finally:
            shutil.rmtree(pkg_bps_meta, ignore_errors=True)

        # 10e. Negative Control 3j: Tiny malformed BPS patches declaring oversized target_size (1 GiB
        #      TargetCopy expansion bomb) or wrong source_size MUST be rejected in _verify_bps_header
        #      BEFORE bps_patch.apply_patch runs!
        syn_base_crc = bps_patch.crc32(syn_base)
        for neg_key, crafted_bps in (
            ("bps_header_oversized_target", _make_crafted_bps_patch(len(syn_base), 1 << 30, syn_base_crc)),
            ("bps_header_wrong_source_size", _make_crafted_bps_patch(len(syn_base) - 1, RC_ROM_SIZE_BYTES, syn_base_crc)),
        ):
            pkg_bps_sz = td / f"neg-{neg_key}"
            shutil.copytree(pkg_dir, pkg_bps_sz)
            try:
                crafted_sha = patch_release.sha256(crafted_bps)
                crafted_manifest = {
                    **manifest,
                    "patch_size_bytes": len(crafted_bps),
                    "patch_sha256": crafted_sha,
                }
                (pkg_bps_sz / RC_PATCH_FILENAME).write_bytes(crafted_bps)
                (pkg_bps_sz / "manifest.json").write_bytes(patch_release.canonical_json(crafted_manifest))
                (pkg_bps_sz / "README.md").write_bytes(
                    _render_rc_readme(
                        commit=commit,
                        base_sha256=patch_release.sha256(syn_base),
                        patch_sha256=crafted_sha,
                        target_sha256=manifest["target_rom_sha256"],
                        base_mode="synthetic-16m-ci-control",
                        profile=RC_PROFILE_NAME,
                        save_compat_epoch=RC_SAVE_COMPAT_EPOCH,
                        msg_count=msg_count,
                    )
                )
                (pkg_bps_sz / "SHA256SUMS.txt").write_bytes(_format_sha256sums(pkg_bps_sz))
                try:
                    verify_m12_rc_package(syn_base, pkg_bps_sz, repo_root=repo_root, contract=syn_contract)
                except M12VerificationError as sz_err:
                    negative_controls[neg_key] = str(sz_err)
                else:
                    raise M12VerificationError(f"negative control {neg_key} unexpectedly passed!")
            finally:
                shutil.rmtree(pkg_bps_sz, ignore_errors=True)

        # 10f. Negative Control 3k: Checksum-valid ROM header with revision 1 while embedded
        #      ExpansionMetadata still declares rom_revision=0 MUST be rejected by BOTH staging
        #      and standalone package audit!
        rev1_target = _with_rom_header_revision(target_bytes, 1)
        pkg_stage_rev1 = td / "neg-stage-rev1"
        try:
            stage_m12_rc_package(
                syn_base,
                rev1_target,
                pkg_stage_rev1,
                repo_root=repo_root,
                contract=syn_contract,
                base_mode="synthetic-16m-ci-control",
                commit=commit,
                msg_count=msg_count,
                expected_metadata=None,
            )
        except M12VerificationError as rev_stage_err:
            if pkg_stage_rev1.exists():
                raise M12VerificationError("negative control header_revision_mismatch created staging dir!")
            rev_stage_msg = str(rev_stage_err)
        else:
            raise M12VerificationError("stage_m12_rc_package unexpectedly accepted header revision 1!")

        pkg_audit_rev1 = td / "neg-audit-rev1"
        shutil.copytree(pkg_dir, pkg_audit_rev1)
        try:
            rev1_patch = bps_patch.create_patch(syn_base, rev1_target)
            rev1_patch_sha = patch_release.sha256(rev1_patch)
            rev1_target_sha = patch_release.sha256(rev1_target)
            rev1_manifest = {
                **manifest,
                "patch_size_bytes": len(rev1_patch),
                "patch_sha256": rev1_patch_sha,
                "target_rom_sha256": rev1_target_sha,
            }
            (pkg_audit_rev1 / RC_PATCH_FILENAME).write_bytes(rev1_patch)
            (pkg_audit_rev1 / "manifest.json").write_bytes(patch_release.canonical_json(rev1_manifest))
            (pkg_audit_rev1 / "README.md").write_bytes(
                _render_rc_readme(
                    commit=commit,
                    base_sha256=patch_release.sha256(syn_base),
                    patch_sha256=rev1_patch_sha,
                    target_sha256=rev1_target_sha,
                    base_mode="synthetic-16m-ci-control",
                    profile=RC_PROFILE_NAME,
                    save_compat_epoch=RC_SAVE_COMPAT_EPOCH,
                    msg_count=msg_count,
                )
            )
            (pkg_audit_rev1 / "SHA256SUMS.txt").write_bytes(_format_sha256sums(pkg_audit_rev1))
            try:
                verify_m12_rc_package(syn_base, pkg_audit_rev1, repo_root=repo_root, contract=syn_contract)
            except M12VerificationError as rev_audit_err:
                negative_controls["header_revision_mismatch_vs_metadata"] = (
                    f"stage={rev_stage_msg}; audit={rev_audit_err}"
                )
            else:
                raise M12VerificationError("verify_m12_rc_package unexpectedly accepted header revision 1!")
        finally:
            shutil.rmtree(pkg_audit_rev1, ignore_errors=True)

        # 10g. Negative Control 3l: Tampering manifest.beta_manual_criteria_status to claim
        #      owner acceptance (recorded_by_owner=True) or erase/omit unresolved open_manual_criteria
        #      (even with refreshed SHA256SUMS.txt!) MUST be rejected by verify_m12_rc_package!
        for neg_key, bm_patch in (
            ("manifest_recorded_by_owner_true", {"recorded_by_owner": True}),
            ("manifest_open_manual_criteria_empty", {"open_manual_criteria": []}),
            ("manifest_open_manual_criteria_omitted", {"open_manual_criteria": [EXPECTED_OPEN_MANUAL_CRITERIA[0]]}),
        ):
            pkg_bm = td / f"neg-{neg_key}"
            shutil.copytree(pkg_dir, pkg_bm)
            try:
                bad_manifest = {
                    **manifest,
                    "beta_manual_criteria_status": {
                        **manifest["beta_manual_criteria_status"],
                        **bm_patch,
                    },
                }
                (pkg_bm / "manifest.json").write_bytes(patch_release.canonical_json(bad_manifest))
                (pkg_bm / "SHA256SUMS.txt").write_bytes(_format_sha256sums(pkg_bm))
                try:
                    verify_m12_rc_package(syn_base, pkg_bm, repo_root=repo_root, contract=syn_contract)
                except M12VerificationError as bm_err:
                    negative_controls[neg_key] = str(bm_err)
                else:
                    raise M12VerificationError(f"negative control {neg_key} unexpectedly passed!")
            finally:
                shutil.rmtree(pkg_bm, ignore_errors=True)

        # 11. Negative Control 4: scripts/artifact_guard.py on HEAD + disposable git injection!
        art_guard_report = _verify_artifact_guard_negative_control(repo_root)

    return {
        "status": "ok",
        "contract": "TEST-COPYRIGHT-PACKAGING",
        "using_real_built_primary_rom": using_real_rom,
        "patch_producer": bps_patch.IDENTITY,
        "package_allowed_files": sorted(RC_ALLOWED_PACKAGE_FILES),
        "synthetic_base_package": {
            "patch_filename": manifest["patch_filename"],
            "patch_size_bytes": manifest["patch_size_bytes"],
            "patch_sha256": manifest["patch_sha256"],
            "target_rom_sha256": manifest["target_rom_sha256"],
            "base_rom_sha256": manifest["base_rom_sha256"],
            "save_compat_epoch": manifest["save_compat_epoch"],
            "msg_count": manifest["msg_count"],
            "contingency_required": manifest["contingency_required"],
            "roundtrip_byte_exact": True,
        },
        "real_fe8u_base_package": real_base_report,
        "patched_rom_live_boot": boot_report,
        "negative_controls": negative_controls,
        "artifact_guard": art_guard_report,
        "beta_manual_criteria_status": BETA_MANUAL_CRITERIA_STATUS,
    }


# =============================================================================
# 3. TEST-ROM-SPACE & TEST-SAVE-COMPAT (ELF/PT_LOAD Budgets + Live Patched-ROM SRAM)
# =============================================================================
def _perm_flag_mask(flags: Sequence[int]) -> int:
    """Return the bitmask in gPermanentFlagBits (bit = flag - 101) for the given permanent flags."""
    mask = 0
    for flag in flags:
        if not isinstance(flag, int) or isinstance(flag, bool) or flag <= 100:
            raise ValueError(f"invalid permanent flag ID: {flag!r}")
        bit_index = flag - 101
        if bit_index >= PERMANENT_FLAG_BITS_SIZE * 8:
            raise ValueError(f"permanent flag ID out of range: {flag}")
        mask |= 1 << bit_index
    return mask


def _require_strict_int(mapping: Mapping[str, Any], key: str, *, label: str) -> int:
    val = mapping.get(key)
    if not isinstance(val, int) or isinstance(val, bool):
        raise M12VerificationError(f"{label}: expected integer field {key!r}, got {val!r}")
    return val


def _require_strict_bool(mapping: Mapping[str, Any], key: str, *, label: str) -> bool:
    val = mapping.get(key)
    if not isinstance(val, bool):
        raise M12VerificationError(f"{label}: expected boolean field {key!r}, got {val!r}")
    return val


def _validate_live_sram_valid_resume(
    observed: Mapping[str, Any],
    *,
    label: str,
    expected_chapter: int,
    expected_gold: int,
    expected_turn: int,
    expected_perm_flag_mask: int,
) -> dict[str, Any]:
    """Assert that a compatible epoch-256 Suspend save cleanly entered gameplay and restored
    full PlaySt, permanent flags, and blue unit state without triggering any refusal gate."""
    chapter_index = _require_strict_int(observed, "chapter_index", label=label)
    turn = _require_strict_int(observed, "turn", label=label)
    gold = _require_strict_int(observed, "gold", label=label)
    perm_flags = _require_strict_int(observed, "perm_flags", label=label)
    blue_unit_char_ptr = _require_strict_int(observed, "blue_unit_char_ptr", label=label)
    bmap_main_active = _require_strict_bool(observed, "bmap_main_active", label=label)
    save_compat_menu_observed = _require_strict_bool(observed, "save_compat_menu_observed", label=label)
    save_compat_menu_last_state = _require_strict_int(observed, "save_compat_menu_last_state", label=label)
    save_menu_active = _require_strict_bool(observed, "save_menu_active", label=label)
    raw_popups = observed.get("refusal_popup_msg_ids")
    if not isinstance(raw_popups, (list, tuple)) or any(
        not isinstance(m, int) or isinstance(m, bool) for m in raw_popups
    ):
        raise M12VerificationError(f"{label}: expected integer list 'refusal_popup_msg_ids', got {raw_popups!r}")
    refusal_popup_msg_ids = list(raw_popups)

    if not bmap_main_active:
        raise M12VerificationError(f"{label}: gProc_BMapMain was not active after valid Suspend resume")
    if save_compat_menu_observed or save_compat_menu_last_state != SAVE_COMPAT_STATE_EMPTY:
        raise M12VerificationError(
            f"{label}: unexpected SaveCompatMenu gate on valid save "
            f"(observed={save_compat_menu_observed}, last_state={save_compat_menu_last_state})"
        )
    if save_menu_active or refusal_popup_msg_ids:
        raise M12VerificationError(
            f"{label}: save menu/refusal popup remained active on valid save "
            f"(save_menu_active={save_menu_active}, popups={[hex(m) for m in refusal_popup_msg_ids]})"
        )
    if chapter_index != expected_chapter or gold != expected_gold or turn != expected_turn:
        raise M12VerificationError(
            f"{label}: restored PlaySt mismatch "
            f"(chapter={chapter_index} != {expected_chapter}, gold={gold} != {expected_gold}, turn={turn} != {expected_turn})"
        )
    if (perm_flags & expected_perm_flag_mask) != expected_perm_flag_mask:
        raise M12VerificationError(
            f"{label}: expected permanent flags not restored "
            f"(observed=0x{perm_flags:x}, expected_mask=0x{expected_perm_flag_mask:x})"
        )
    if not (0x08000000 <= blue_unit_char_ptr < 0x0A000000):
        raise M12VerificationError(
            f"{label}: saved blue unit pCharacterData pointer not restored "
            f"(observed=0x{blue_unit_char_ptr:08X})"
        )

    return {
        "chapter_index": chapter_index,
        "turn": turn,
        "party_gold": gold,
        "perm_flags_hex": f"0x{perm_flags:x}",
        "blue_unit_char_ptr": f"0x{blue_unit_char_ptr:08X}",
        "bmap_main_active": bmap_main_active,
        "save_compat_menu_observed": save_compat_menu_observed,
        "save_compat_menu_last_state": save_compat_menu_last_state,
        "save_menu_active": save_menu_active,
        "refusal_popup_msg_ids": [f"0x{m:04X}" for m in refusal_popup_msg_ids],
        "loaded_cleanly": True,
    }


def _validate_live_sram_rejection(
    observed: Mapping[str, Any],
    *,
    label: str,
    forbidden_chapter: int,
    forbidden_gold: int,
    forbidden_turn: int,
    forbidden_perm_flag_mask: int,
    expected_compat_state: int | None = None,
    expected_refusal_popup_msg_id: int | None = None,
    require_save_menu_active: bool = False,
) -> dict[str, Any]:
    """Assert BOTH that the engine entered its actual fail-closed rejection state (never
    compatible / never gameplay map) AND that zero saved gameplay state (chapterIndex, turn,
    gold, injected permanent flags, or blue unit pointer) was installed, even partially."""
    if forbidden_chapter <= 0 or forbidden_gold <= 0 or forbidden_turn <= 0 or forbidden_perm_flag_mask <= 0:
        raise M12VerificationError(
            f"{label}: invalid forbidden gameplay sentinel values "
            f"(chapter={forbidden_chapter}, gold={forbidden_gold}, turn={forbidden_turn}, mask={forbidden_perm_flag_mask})"
        )
    if expected_compat_state is None and expected_refusal_popup_msg_id is None:
        raise M12VerificationError(f"{label}: rejection check requires at least one expected engine rejection signal")
    if expected_compat_state is not None and expected_compat_state in (
        SAVE_COMPAT_STATE_EMPTY,
        SAVE_COMPAT_STATE_CURRENT,
    ):
        raise M12VerificationError(
            f"{label}: expected_compat_state must be a non-empty incompatible state, got {expected_compat_state}"
        )

    chapter_index = _require_strict_int(observed, "chapter_index", label=label)
    turn = _require_strict_int(observed, "turn", label=label)
    gold = _require_strict_int(observed, "gold", label=label)
    perm_flags = _require_strict_int(observed, "perm_flags", label=label)
    blue_unit_char_ptr = _require_strict_int(observed, "blue_unit_char_ptr", label=label)
    bmap_main_active = _require_strict_bool(observed, "bmap_main_active", label=label)
    save_compat_menu_observed = _require_strict_bool(observed, "save_compat_menu_observed", label=label)
    save_compat_menu_last_state = _require_strict_int(observed, "save_compat_menu_last_state", label=label)
    save_menu_active = _require_strict_bool(observed, "save_menu_active", label=label)
    raw_popups = observed.get("refusal_popup_msg_ids")
    if not isinstance(raw_popups, (list, tuple)) or any(
        not isinstance(m, int) or isinstance(m, bool) for m in raw_popups
    ):
        raise M12VerificationError(f"{label}: expected integer list 'refusal_popup_msg_ids', got {raw_popups!r}")
    refusal_popup_msg_ids = list(raw_popups)

    # 1. Gameplay map must NEVER be active on a rejected save.
    if bmap_main_active:
        raise M12VerificationError(
            f"{label}: gameplay map proc gProc_BMapMain became active despite incompatible/corrupt save"
        )

    # 2. Actual engine rejection state must match the expected rejection path.
    if expected_compat_state is not None:
        if save_compat_menu_last_state == SAVE_COMPAT_STATE_CURRENT:
            raise M12VerificationError(
                f"{label}: engine reported SAVE_COMPAT_CURRENT ({SAVE_COMPAT_STATE_CURRENT}) instead of rejecting"
            )
        if not save_compat_menu_observed:
            raise M12VerificationError(
                f"{label}: SaveCompatMenu gate was not observed active "
                f"(gSaveCompatMenuActive/gProcScr_SaveCompatMenu missing; last_state={save_compat_menu_last_state})"
            )
        if save_compat_menu_last_state != expected_compat_state:
            raise M12VerificationError(
                f"{label}: unexpected SaveCompatState {save_compat_menu_last_state}, "
                f"expected {expected_compat_state}"
            )
        if save_menu_active or observed.get("save_menu_ever_active") is True:
            raise M12VerificationError(
                f"{label}: ProcScr_SaveMenu became active instead of staying blocked at SaveCompatMenu"
            )

    if expected_refusal_popup_msg_id is not None:
        if save_compat_menu_last_state == SAVE_COMPAT_STATE_CURRENT:
            raise M12VerificationError(
                f"{label}: unexpected SAVE_COMPAT_CURRENT state recorded on native load refusal path"
            )
        if save_compat_menu_observed:
            raise M12VerificationError(
                f"{label}: unexpected SaveCompatMenu gate triggered on epoch-256 corrupt-slot refusal path"
            )
        if expected_refusal_popup_msg_id not in refusal_popup_msg_ids:
            raise M12VerificationError(
                f"{label}: native load refusal popup gProcScr_Savemenu_0 with "
                f"msgId=0x{expected_refusal_popup_msg_id:04X} not observed "
                f"(observed={[f'0x{m:04X}' for m in refusal_popup_msg_ids]})"
            )
        if require_save_menu_active and not save_menu_active:
            raise M12VerificationError(
                f"{label}: ProcScr_SaveMenu did not remain active after native load refusal"
            )

    # 3. Zero saved gameplay state may be installed (even partially when gold == 0).
    if chapter_index == forbidden_chapter or chapter_index != 0:
        raise M12VerificationError(
            f"{label}: saved chapterIndex was installed "
            f"(observed={chapter_index}, forbidden={forbidden_chapter})"
        )
    if turn == forbidden_turn or turn != 0:
        raise M12VerificationError(
            f"{label}: saved chapterTurnNumber was installed "
            f"(observed={turn}, forbidden={forbidden_turn})"
        )
    if gold == forbidden_gold or gold != 0:
        raise M12VerificationError(
            f"{label}: saved partyGoldAmount was installed "
            f"(observed={gold}, forbidden={forbidden_gold})"
        )
    if (perm_flags & forbidden_perm_flag_mask) != 0:
        raise M12VerificationError(
            f"{label}: saved permanent flags were installed "
            f"(observed=0x{perm_flags:x}, forbidden_mask=0x{forbidden_perm_flag_mask:x})"
        )
    if perm_flags != 0:
        raise M12VerificationError(
            f"{label}: unexpected permanent flags installed on rejected save (observed=0x{perm_flags:x})"
        )
    if blue_unit_char_ptr != 0:
        raise M12VerificationError(
            f"{label}: saved blue unit was installed "
            f"(gUnitArrayBlue[0].pCharacterData=0x{blue_unit_char_ptr:08X})"
        )

    return {
        "observed_chapter_index": chapter_index,
        "observed_turn": turn,
        "observed_live_gold": gold,
        "observed_perm_flags_hex": f"0x{perm_flags:x}",
        "observed_blue_unit_char_ptr": f"0x{blue_unit_char_ptr:08X}",
        "bmap_main_active": bmap_main_active,
        "save_compat_menu_observed": save_compat_menu_observed,
        "save_compat_menu_last_state": save_compat_menu_last_state,
        "save_menu_active": save_menu_active,
        "refusal_popup_msg_ids": [f"0x{m:04X}" for m in refusal_popup_msg_ids],
        "rejected": True,
    }


def _run_live_sram_compat_on_rom(
    rom_path: Path,
    elf_path: Path,
    repo_root: Path,
) -> dict[str, Any]:
    """Execute live ARM7TDMI libmGBA TEST-SAVE-COMPAT (valid epoch-256 CH-16 Suspend/Resume,
    out-of-epoch 2 fail-closed, corrupt multi-bit STATE-DIRECTION fail-closed) on the given ROM."""
    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    for rel in ("tools/gba-playtest/tests", "scripts/modernize", "scripts/modernize/tests"):
        p = str(repo_root / rel)
        if p not in sys.path:
            sys.path.insert(0, p)
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]
    import save_format_tool as sft  # type: ignore[import-not-found]
    import sram_fixture  # type: ignore[import-not-found]

    m10 = _load_py("grado_m10_m12_sram", "examples/restoration-of-grado/m10/verify_m10_slice.py", repo_root)
    resolver = probe_bindings.ElfSymbolResolver(elf_path)
    _, proc_pool_size = resolver("sProcArray")
    if proc_pool_size <= 0 or (proc_pool_size % PROC_STRUCT_SIZE) != 0:
        raise M12VerificationError(f"unexpected sProcArray size {proc_pool_size} in {elf_path}")
    proc_count = proc_pool_size // PROC_STRUCT_SIZE
    compat_menu_script_addr = resolver("gProcScr_SaveCompatMenu")[0]
    save_menu_script_addr = resolver("ProcScr_SaveMenu")[0]
    popup_script_addr = resolver("gProcScr_Savemenu_0")[0]
    bmap_main_script_addr = resolver("gProc_BMapMain")[0]
    perm_flags_base = probe_bindings.resolve_elf_symbol_address(elf_path, "gPermanentFlagBits")

    slance = (20 << 8) | 0x16
    vuln = (3 << 8) | 0x6B
    perm_flag_addrs = [f"0x{perm_flags_base + b:08x}" for b in range(PERMANENT_FLAG_BITS_SIZE)]
    probes: list[dict[str, Any]] = [
        {"address": "gSaveCompatMenuActive", "size": 1},
        {"address": "gSaveCompatMenuLastState", "size": 1},
        {"address": "gPlaySt+0x08", "size": 4},
        {"address": "gPlaySt+0x0E", "size": 1},
        {"address": "gPlaySt+0x10", "size": 2},
        {"address": "gUnitArrayBlue", "size": 4},
        *({"address": addr, "size": 1} for addr in perm_flag_addrs),
    ]
    for i in range(proc_count):
        probes.append({"address": f"sProcArray+0x{i * PROC_STRUCT_SIZE:x}", "size": 4})
        probes.append(
            {"address": f"sProcArray+0x{i * PROC_STRUCT_SIZE + SAVEMENU_POPUP_MSG_ID_OFFSET:x}", "size": 4}
        )

    def _decode_checkpoint(cp_map: Mapping[str, int]) -> dict[str, Any]:
        scripts = [cp_map[f"sprocarray+0x{i * PROC_STRUCT_SIZE:x}"] for i in range(proc_count)]
        popups = [
            cp_map[f"sprocarray+0x{i * PROC_STRUCT_SIZE + SAVEMENU_POPUP_MSG_ID_OFFSET:x}"]
            for i in range(proc_count)
            if scripts[i] == popup_script_addr
        ]
        perm_bytes = bytes(cp_map[addr] & 0xFF for addr in perm_flag_addrs)
        return {
            "compat_active": cp_map["gsavecompatmenuactive"] != 0 and compat_menu_script_addr in scripts,
            "compat_last_state": cp_map["gsavecompatmenulaststate"],
            "save_menu_active": save_menu_script_addr in scripts,
            "bmap_main_active": bmap_main_script_addr in scripts,
            "refusal_popup_msg_ids": popups,
            "gold": cp_map["gplayst+0x08"],
            "chapter_index": cp_map["gplayst+0x0e"],
            "turn": cp_map["gplayst+0x10"],
            "perm_flags": int.from_bytes(perm_bytes, "little"),
            "blue_unit_char_ptr": cp_map["gunitarrayblue"],
        }

    def _exec(
        td: Path,
        name: str,
        sram_bytes: bytes,
        final_frame: int,
        *,
        gate_frame: int = 1020,
        reject_gate_gameplay: bool = False,
    ) -> dict[str, Any]:
        s_p = td / f"{name}.sav"
        s_p.write_bytes(sram_bytes)
        sp = td / f"{name}.json"
        sp.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "name": name,
                    "frames": m10._emu_resume_frames(),
                    "checkpoints": [
                        {"name": "gate", "frame": gate_frame, "framebuffer": False, "probes": probes},
                        {"name": "final", "frame": final_frame, "framebuffer": False, "probes": probes},
                    ],
                }
            ),
            encoding="utf-8",
        )
        cap = gba_playtest.capture(rom_path, gba_playtest.load_scenario(sp, symbol_resolver=resolver), sram_image=s_p)
        by_name = {
            cp["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in cp["probes"]}
            for cp in cap["checkpoints"]
        }
        gate = _decode_checkpoint(by_name["gate"])
        final = _decode_checkpoint(by_name["final"])

        if gate["compat_active"] and gate["compat_last_state"] != final["compat_last_state"]:
            raise M12VerificationError(
                f"{name}: inconsistent SaveCompatState between gate ({gate['compat_last_state']}) "
                f"and final ({final['compat_last_state']})"
            )
        if reject_gate_gameplay and (
            gate["bmap_main_active"]
            or gate["chapter_index"] != 0
            or gate["turn"] != 0
            or gate["gold"] != 0
            or gate["perm_flags"] != 0
            or gate["blue_unit_char_ptr"] != 0
        ):
            raise M12VerificationError(
                f"{name}: saved gameplay state leaked at gate checkpoint "
                f"(bmap={gate['bmap_main_active']}, chapter={gate['chapter_index']}, turn={gate['turn']}, "
                f"gold={gate['gold']}, perm_flags=0x{gate['perm_flags']:x}, "
                f"blue_unit=0x{gate['blue_unit_char_ptr']:08X})"
            )

        return {
            "chapter_index": final["chapter_index"],
            "turn": final["turn"],
            "gold": final["gold"],
            "perm_flags": final["perm_flags"],
            "blue_unit_char_ptr": final["blue_unit_char_ptr"],
            "bmap_main_active": final["bmap_main_active"],
            "save_compat_menu_observed": gate["compat_active"] or final["compat_active"],
            "save_compat_menu_last_state": final["compat_last_state"],
            "save_menu_active": final["save_menu_active"],
            "save_menu_ever_active": gate["save_menu_active"] or final["save_menu_active"],
            "refusal_popup_msg_ids": final["refusal_popup_msg_ids"],
        }

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grado_m12_sram_", dir=build_dir) as td_str:
        td = Path(td_str)

        # 1. Valid epoch-256 Suspend/Resume at CH-16 (index 17, gold 32,800G, turn 3, flags 166+181+220)
        valid_sram = m10._build_grado_m10_sram(
            repo_root,
            17,
            party_gold=32800,
            perm_flags=(166, 220),
            chap_flags=(2,),
            suspend_spec={
                "turn": 3,
                "cx": 4,
                "cy": 5,
                "blue": [
                    m10._pack_suspend_unit(0x12, 0x08, 17, 4, 5, 50, 50, 24, 22, 22, 20, 18, 18, slance, vuln),
                    m10._pack_suspend_unit(0x1D, 0x35, 17, 5, 5, 54, 54, 24, 20, 18, 24, 16, 14, slance, vuln),
                ],
                "red": [
                    m10._pack_suspend_unit(0x47, 0x0F, 12, 14, 5, 48, 48, 20, 18, 16, 16, 14, 0, slance, ai1=3, ai2=3),
                ],
            },
        )
        obs_ok = _exec(td, "m12-sram-valid-ch16", valid_sram, 1500)
        valid_rep = _validate_live_sram_valid_resume(
            obs_ok,
            label="patched-ROM live valid epoch-256 Suspend/Resume",
            expected_chapter=17,
            expected_gold=32800,
            expected_turn=3,
            expected_perm_flag_mask=_perm_flag_mask((166, 181, 220)),
        )

        # 2. Out-of-epoch (compat_epoch=2) fail-closed rejection with full Suspend payload
        bad_ep = bytearray(
            m10._build_grado_m10_sram(
                repo_root,
                16,
                party_gold=22222,
                perm_flags=(166,),
                suspend_spec={
                    "turn": 4,
                    "cx": 6,
                    "cy": 5,
                    "blue": [
                        m10._pack_suspend_unit(0x12, 0x08, 16, 6, 5, 50, 50, 24, 22, 22, 20, 18, 18, slance, vuln),
                    ],
                    "red": [
                        m10._pack_suspend_unit(0x47, 0x0F, 12, 14, 5, 48, 48, 20, 18, 16, 16, 14, 0, slance, ai1=3, ai2=3),
                    ],
                },
            )
        )
        bad_meta = sft.build_current_expansion_save_meta(repo_root)
        bad_meta.compat_epoch = 2
        bad_meta.build_commit_short = sram_fixture.DETERMINISTIC_BUILD_COMMIT_SHORT
        bad_meta.checksum = 0
        bad_meta.checksum = bad_meta.computed_checksum()
        bad_ep[sft.META_OFFSET : sft.META_OFFSET + sft.META_SIZE] = bad_meta.pack()
        obs_ep = _exec(td, "m12-sram-neg-epoch2", bytes(bad_ep), 1550, reject_gate_gameplay=True)
        ep_rep = _validate_live_sram_rejection(
            obs_ep,
            label="patched-ROM live SRAM negative control (out-of-epoch 2)",
            forbidden_chapter=16,
            forbidden_gold=22222,
            forbidden_turn=4,
            forbidden_perm_flag_mask=_perm_flag_mask((166, 181)),
            expected_compat_state=SAVE_COMPAT_STATE_CONFIG_INCOMPATIBLE,
        )

        # 3. Corrupt multi-bit STATE-DIRECTION (flags 166+167 both set) fail-closed rejection
        corrupt_sram = m10._build_grado_m10_sram(
            repo_root,
            19,
            party_gold=33333,
            perm_flags=(166, 167),
            suspend_spec={
                "turn": 5,
                "cx": 9,
                "cy": 4,
                "blue": [m10._pack_suspend_unit(0x12, 0x08, 19, 9, 4, 56, 56, 26, 26, 26, 24, 22, 22, slance)],
                "red": [m10._pack_suspend_unit(0xAA, 0x07, 11, 15, 11, 44, 44, 18, 14, 14, 16, 8, 0, slance, ai1=3, ai2=3)],
            },
        )
        obs_cor = _exec(td, "m12-sram-neg-multibit", corrupt_sram, 1550, reject_gate_gameplay=True)
        cor_rep = _validate_live_sram_rejection(
            obs_cor,
            label="patched-ROM live SRAM negative control (corrupt multi-bit STATE-DIRECTION)",
            forbidden_chapter=19,
            forbidden_gold=33333,
            forbidden_turn=5,
            forbidden_perm_flag_mask=_perm_flag_mask((166, 167, 181)),
            expected_refusal_popup_msg_id=MSG_SAVE_COMPAT_UNKNOWN,
            require_save_menu_active=True,
        )

    return {
        "valid_epoch256_suspend_resume": valid_rep,
        "out_of_epoch2_fail_closed": {
            "injected_epoch": 2,
            "injected_chapter": 16,
            "injected_turn": 4,
            "injected_gold": 22222,
            "injected_flags": [166, 181],
            **ep_rep,
        },
        "corrupt_multibit_direction_fail_closed": {
            "injected_chapter": 19,
            "injected_turn": 5,
            "injected_gold": 33333,
            "injected_flags": [166, 167, 181],
            **cor_rep,
        },
    }


def check_m12_rom_space_and_save_compat(
    repo_root: Path = REPO_ROOT,
    *,
    primary_rom: Path | None = None,
    primary_elf: Path | None = None,
    reference_rom: Path | None = None,
    reference_elf: Path | None = None,
    run_live_sram_on_patched_rom: bool = True,
) -> dict[str, Any]:
    """Verify TEST-ROM-SPACE and TEST-SAVE-COMPAT on real compiled primary (32 MiB) and
    reference (16 MiB) ROM/ELF pairs with PT_LOAD byte binding, direct ROM epoch-256 read,
    saved-unit/world-map capacity bounds, negative controls, and live patched-ROM SRAM tests."""
    repo_root = repo_root.resolve()
    p_rom = (primary_rom if primary_rom is not None else repo_root / PRIMARY_ROM_REL).resolve()
    p_elf = (primary_elf if primary_elf is not None else repo_root / PRIMARY_ELF_REL).resolve()
    r_rom = (reference_rom if reference_rom is not None else repo_root / REFERENCE_ROM_REL).resolve()
    r_elf = (reference_elf if reference_elf is not None else repo_root / REFERENCE_ELF_REL).resolve()

    for label, rp, ep in (("primary", p_rom, p_elf), ("reference", r_rom, r_elf)):
        if not rp.is_file() or not ep.is_file():
            raise M12VerificationError(f"missing built {label} ROM or ELF: {rp} / {ep}")

    readelf = shutil.which("arm-none-eabi-readelf") or shutil.which("readelf")
    nm = shutil.which("arm-none-eabi-nm") or shutil.which("nm")
    objcopy = shutil.which("arm-none-eabi-objcopy") or shutil.which("objcopy")
    if not (readelf and nm and objcopy):
        raise M12VerificationError("arm-none-eabi-{readelf,nm,objcopy} required for TEST-ROM-SPACE")

    m0b = _load_py("grado_m0b_m12_space", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)

    def _inspect(prof: str, rp: Path, ep: Path, *, exp_size: int, exp_title: str | None, exp_locale_bank: bool, min_msg: int) -> tuple[dict[str, Any], dict[str, tuple[int, int]]]:
        ident = load_identity(
            repo_root / "config.mk",
            config_preset="release",
            abi="aapcs",
            rom_size=None,
            repo_root=repo_root,
            project="restoration-of-grado",
            project_profile=prof,
        )
        exp_meta = ident.to_dict()
        exp_meta.pop("build_commit", None)
        hdr_kw: dict[str, Any] = {
            "expected_size": exp_size,
            "expected_game_code": ident.rom_game_code,
            "expected_maker_code": ident.rom_maker_code,
            "expected_revision": ident.rom_revision,
            "expected_metadata": exp_meta,
        }
        if exp_title is not None:
            hdr_kw["expected_title"] = exp_title
        try:
            hdr = vrh.verify_rom_header(rp, **hdr_kw)
        except (vrh.RomHeaderError, vrh.ExpansionMetadataError) as err:
            raise M12VerificationError(f"{prof}: header/metadata failure: {err}") from err

        pt_bind = _verify_elf_pt_load_rom_binding(rp, ep, readelf=readelf, objcopy=objcopy, repo_root=repo_root)
        sections = m0b._read_elf_sections(ep, readelf)
        syms = m0b._read_elf_symbols(ep, nm, repo_root=repo_root)
        rom_bytes = rp.read_bytes()
        compiled_epoch = _read_compiled_save_compat_epoch(rom_bytes, syms, label=prof)

        ewram_end = 0x02000000
        iwram_end = 0x03000000
        for sec in sections:
            if "A" not in sec["flags"] or sec["size"] == 0:
                continue
            addr, size = sec["addr"], sec["size"]
            if 0x02000000 <= addr < 0x02040000:
                ewram_end = max(ewram_end, addr + size)
            elif 0x03000000 <= addr < 0x03008000:
                iwram_end = max(iwram_end, addr + size)
        ewram_used = ewram_end - 0x02000000
        ewram_headroom = (256 * 1024) - ewram_used
        iwram_used = iwram_end - 0x03000000
        iwram_stack_headroom = m0b.IWRAM_SP_USR - iwram_end
        if ewram_headroom <= 0 or iwram_stack_headroom < m0b.MIN_IWRAM_STACK_HEADROOM_BYTES:
            raise M12VerificationError(
                f"{prof}: RAM budget breach ewram_headroom={ewram_headroom} iwram_stack={iwram_stack_headroom}"
            )

        floating_end = syms["__floating_end"][0]
        floating_headroom = m0b.FLOATING_ROM_LIMIT - floating_end
        if floating_headroom < m0b.LOWER_FLOATING_CODE_RESERVE_BYTES:
            raise M12VerificationError(f"{prof}: lower floating headroom {floating_headroom} < 128 KiB")

        locale_end = syms["__locale_bank_end"][0]
        upper_used = locale_end - m0b.LOCALE_BANK_BASE
        upper_headroom = (m0b.ROM_32M_END - locale_end) if exp_size == RC_ROM_SIZE_BYTES else 0
        if exp_locale_bank and (upper_used <= 0 or upper_headroom < m0b.M1_TO_M8_REMAINING_ROM_RESERVE_BYTES):
            raise M12VerificationError(
                f"{prof}: upper .locale_data budget breach used={upper_used} headroom={upper_headroom}"
            )
        if not exp_locale_bank and upper_used != 0:
            raise M12VerificationError(f"{prof}: expected 0 B .locale_data, got {upper_used}")

        msg_count = syms["gMsgTable"][1] // 4
        if msg_count < min_msg:
            raise M12VerificationError(f"{prof}: msg_count={msg_count} < {min_msg}")

        return (
            {
                "rom_size_bytes": exp_size,
                "rom_sha256": pt_bind["rom_sha256"],
                "save_compat_epoch": compiled_epoch,
                "msg_count": msg_count,
                "config_fingerprint": hdr["metadata"]["config_fingerprint"],
                "floating_rom_end": f"0x{floating_end:08X}",
                "lower_floating_headroom_bytes": floating_headroom,
                "upper_locale_bank_used_bytes": upper_used,
                "upper_locale_bank_headroom_bytes": upper_headroom,
                "ewram_used_bytes": ewram_used,
                "ewram_headroom_bytes": ewram_headroom,
                "iwram_used_bytes": iwram_used,
                "iwram_stack_headroom_bytes": iwram_stack_headroom,
                "pt_load_binding": pt_bind,
            },
            syms,
        )

    primary_rep, primary_syms = _inspect(
        "primary", p_rom, p_elf,
        exp_size=RC_ROM_SIZE_BYTES, exp_title=RC_ROM_TITLE, exp_locale_bank=True, min_msg=RC_EXPECTED_MSG_COUNT
    )
    reference_rep, _ = _inspect(
        "reference", r_rom, r_elf,
        exp_size=16 * 1024 * 1024, exp_title=None, exp_locale_bank=False, min_msg=3414
    )

    live_parity = {s: primary_syms[s][1] for s in m0b.PARITY_DATA_SYMBOLS if s in primary_syms}
    capacities = m0b.check_saved_unit_and_worldmap_capacities(repo_root, live_parity_sizes=live_parity)

    # Negative control: mutated gGradoCompiledSaveCompatEpoch in ROM bytes MUST fail closed!
    bad_epoch_bytes = bytearray(p_rom.read_bytes())
    ep_off = primary_syms["gGradoCompiledSaveCompatEpoch"][0] - 0x08000000
    struct.pack_into("<H", bad_epoch_bytes, ep_off, 2)
    try:
        _read_compiled_save_compat_epoch(bytes(bad_epoch_bytes), primary_syms, label="neg-epoch2")
    except M12VerificationError as err:
        neg_epoch_msg = str(err)
    else:
        raise M12VerificationError("negative control mutated ROM save_compat_epoch unexpectedly passed!")

    # Live ARM7TDMI libmGBA SRAM save/load & epoch-256 fail-closed on the ROUNDTRIPPED PATCHED primary ROM!
    patched_sram_report: dict[str, Any] | None = None
    if run_live_sram_on_patched_rom:
        syn_base, _ = make_synthetic_fe8u_base()
        target_bytes = p_rom.read_bytes()
        patch = bps_patch.create_patch(syn_base, target_bytes)
        reconstructed = bps_patch.apply_patch(syn_base, patch)
        if reconstructed != target_bytes:
            raise M12VerificationError("BPS roundtrip mismatch inside check_m12_rom_space_and_save_compat")
        build_dir = repo_root / "build"
        build_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="grado_m12_sramrom_", dir=build_dir) as td_str:
            patched_rom_path = Path(td_str) / "patched_primary.gba"
            patched_rom_path.write_bytes(reconstructed)
            patched_sram_report = _run_live_sram_compat_on_rom(patched_rom_path, p_elf, repo_root)

    return {
        "status": "ok",
        "contracts": ["TEST-ROM-SPACE", "TEST-SAVE-COMPAT"],
        "contingency_required": False,
        "primary": primary_rep,
        "reference": reference_rep,
        "saved_unit_and_worldmap_capacities": capacities,
        "negative_control_mutated_rom_epoch": neg_epoch_msg,
        "patched_rom_live_sram_compat": patched_sram_report,
    }


# =============================================================================
# 4. TEST-REGRESSION-SUITE (Live Patched-ROM Full Regression + M0B-M11 Chain)
# =============================================================================
def _verify_character_ending_card_pointer(
    ending_ptr: int,
    table_base: int,
    *,
    expected_index: int,
    direction: str = "",
) -> int:
    """Validate proc->pCharacterEnding is non-NULL, aligned to sizeof(struct CharacterEndingEnt)
    from gCharacterEndings_Eirika, not the CHARACTER_ENDING_NONE sentinel (index 70), and
    equals the exact expected card index (0 for Amelia/Duessel paired, 44 for Amelia solo)."""
    ctx = f" {direction}" if direction else ""
    if table_base <= 0:
        raise M12VerificationError(
            f"M12 patched-ROM{ctx}: invalid gCharacterEndings_Eirika base 0x{table_base:08X}"
        )
    if ending_ptr == 0:
        raise M12VerificationError(f"M12 patched-ROM{ctx}: character-ending pointer is NULL")
    delta = ending_ptr - table_base
    if delta < 0 or (delta % CHARACTER_ENDING_ENT_SIZE) != 0:
        raise M12VerificationError(
            f"M12 patched-ROM{ctx}: character-ending pointer 0x{ending_ptr:08X} is misaligned "
            f"relative to table base 0x{table_base:08X} (delta={delta}, entry_size={CHARACTER_ENDING_ENT_SIZE})"
        )
    ent_idx = delta // CHARACTER_ENDING_ENT_SIZE
    if ent_idx == CHARACTER_ENDING_TOTAL_CARDS:
        raise M12VerificationError(
            f"M12 patched-ROM{ctx}: character-ending pointer reached CHARACTER_ENDING_NONE sentinel "
            f"(index {ent_idx}, expected {expected_index})"
        )
    if not (0 <= ent_idx < CHARACTER_ENDING_TOTAL_CARDS):
        raise M12VerificationError(
            f"M12 patched-ROM{ctx}: character-ending index {ent_idx} out of table bounds "
            f"[0, {CHARACTER_ENDING_TOTAL_CARDS}) (expected {expected_index})"
        )
    if ent_idx != expected_index:
        raise M12VerificationError(
            f"M12 patched-ROM{ctx}: unexpected character-ending card index {ent_idx}, "
            f"expected {expected_index}"
        )
    return ent_idx


def _validate_m12_test_perf_evidence(
    test_perf: Any,
    *,
    expected_rom_sha256: str,
    context: str,
) -> str:
    """Validate that live M11 TEST-PERF evidence passed on the exact expected primary ROM SHA-256."""
    if not isinstance(test_perf, Mapping):
        raise M12VerificationError(f"{context}: missing test_perf evidence")
    if test_perf.get("status") != "ok":
        raise M12VerificationError(
            f"{context}: test_perf.status={test_perf.get('status')!r} != 'ok'"
        )
    perf_sha = test_perf.get("rom_sha256")
    if not isinstance(perf_sha, str) or len(perf_sha) != 64 or any(c not in "0123456789abcdef" for c in perf_sha):
        raise M12VerificationError(f"{context}: invalid or missing test_perf.rom_sha256: {perf_sha!r}")
    if perf_sha != expected_rom_sha256:
        raise M12VerificationError(
            f"{context}: test_perf.rom_sha256={perf_sha} != expected {expected_rom_sha256}"
        )
    if test_perf.get("elf_rom_binding_verified") is not True:
        raise M12VerificationError(f"{context}: test_perf.elf_rom_binding_verified is not True")

    scenes = test_perf.get("dense_scene_perf")
    if not isinstance(scenes, Mapping):
        raise M12VerificationError(f"{context}: test_perf.dense_scene_perf missing")
    for ch_label in REQUIRED_TEST_PERF_CHAPTERS:
        sc = scenes.get(ch_label)
        if not isinstance(sc, Mapping):
            raise M12VerificationError(f"{context}: test_perf.dense_scene_perf missing chapter {ch_label}")
        if (
            not isinstance(sc.get("completed_main_loops"), int)
            or sc["completed_main_loops"] <= 0
            or not isinstance(sc.get("observed_stack_headroom_bytes"), int)
            or sc["observed_stack_headroom_bytes"] < MIN_TEST_PERF_STACK_HEADROOM_BYTES
            or sc.get("stalls") != 0
        ):
            raise M12VerificationError(
                f"{context}: test_perf chapter {ch_label} failed VBlank/stack criteria: {sc}"
            )
        if ch_label in HEAVY_WORKLOAD_PERF_CHAPTERS:
            heavy = sc.get("heavy_workload_phase")
            idle = sc.get("idle_cursor_baseline")
            if not isinstance(heavy, Mapping) or not isinstance(idle, Mapping):
                raise M12VerificationError(
                    f"{context}: test_perf chapter {ch_label} missing heavy_workload_phase or idle_cursor_baseline"
                )
            if (
                not isinstance(heavy.get("completed_main_loops"), int)
                or heavy["completed_main_loops"] <= 0
                or not isinstance(heavy.get("observed_stack_headroom_bytes"), int)
                or heavy["observed_stack_headroom_bytes"] < MIN_TEST_PERF_STACK_HEADROOM_BYTES
                or heavy.get("stalls") != 0
            ):
                raise M12VerificationError(
                    f"{context}: test_perf heavy workload {ch_label} failed VBlank/stack criteria: {heavy}"
                )
    return perf_sha


def _verify_linked_rom_provider_binding(
    rom_bytes: bytes,
    syms: Mapping[str, tuple[int, int]],
    *,
    container_sym: str,
    expected_target_sym: str,
    forbidden_target_sym: str,
    label: str,
) -> dict[str, Any]:
    """Verify that a linked ROM table/function in the roundtripped primary ROM directly
    references the overridden Grado Thumb symbol (and never its GradoNative_* alias)."""
    for sym_name in (container_sym, expected_target_sym):
        if sym_name not in syms:
            raise M12VerificationError(f"{label}: missing required linked ELF symbol {sym_name}")
    c_addr, c_size = syms[container_sym]
    c_off = c_addr - 0x08000000
    if c_size <= 0 or c_off < 0 or c_off + c_size > len(rom_bytes):
        raise M12VerificationError(
            f"{label}: invalid ROM span for {container_sym} (addr=0x{c_addr:08X}, size={c_size})"
        )
    container_bytes = rom_bytes[c_off : c_off + c_size]
    exp_addr = syms[expected_target_sym][0] | 1
    if struct.pack("<I", exp_addr) not in container_bytes:
        raise M12VerificationError(
            f"{label}: linked ROM symbol {container_sym} does not reference {expected_target_sym} "
            f"(0x{exp_addr:08X})"
        )
    if forbidden_target_sym in syms:
        forb_addr = syms[forbidden_target_sym][0] | 1
        if struct.pack("<I", forb_addr) in container_bytes:
            raise M12VerificationError(
                f"{label}: linked ROM symbol {container_sym} still references forbidden alias "
                f"{forbidden_target_sym} (0x{forb_addr:08X})"
            )
    return {
        "container_symbol": container_sym,
        "bound_target_symbol": expected_target_sym,
        "bound_target_thumb_addr": f"0x{exp_addr:08X}",
        "forbidden_alias_absent": forbidden_target_sym,
    }


def _validate_executed_retained_regressions(
    executed: Any,
    *,
    expected_rom_sha256: str,
    context: str,
) -> int:
    """Validate that EVERY required retained artifact-dependent milestone regression actually
    executed and passed against the exact BPS-roundtripped primary ROM SHA-256 (zero file-existence proxies)."""
    if not isinstance(executed, Mapping):
        raise M12VerificationError(f"{context}: missing executed_retained_regressions evidence")
    for key in REQUIRED_RETAINED_REGRESSION_KEYS:
        entry = executed.get(key)
        if not isinstance(entry, Mapping):
            raise M12VerificationError(
                f"{context}: executed_retained_regressions missing required executed check {key!r}"
            )
        if entry.get("passed") is not True:
            raise M12VerificationError(
                f"{context}: executed_retained_regressions[{key!r}].passed={entry.get('passed')!r} != True"
            )
        entry_sha = entry.get("patched_rom_sha256")
        if entry_sha != expected_rom_sha256:
            raise M12VerificationError(
                f"{context}: executed_retained_regressions[{key!r}].patched_rom_sha256={entry_sha!r} "
                f"!= expected {expected_rom_sha256}"
            )
        fn_name = entry.get("function")
        if not isinstance(fn_name, str) or not fn_name.strip():
            raise M12VerificationError(
                f"{context}: executed_retained_regressions[{key!r}] missing function identifier"
            )
        elapsed = entry.get("elapsed_seconds")
        if not isinstance(elapsed, (int, float)) or isinstance(elapsed, bool) or elapsed < 0:
            raise M12VerificationError(
                f"{context}: executed_retained_regressions[{key!r}] invalid elapsed_seconds={elapsed!r}"
            )
        assertions = entry.get("assertions")
        if not isinstance(assertions, Mapping) or not assertions:
            raise M12VerificationError(
                f"{context}: executed_retained_regressions[{key!r}] missing executed assertions"
            )

    # Concrete sub-scenario assertions for M1..M4 retained emulator verifiers so partial runs cannot pass.
    m1_a = executed["m1_ch00_ch02_progression_prep_choices_retire_suspend_seize"]["assertions"]
    m1_branches = m1_a.get("choice_branches_verified")
    m1_retire = m1_a.get("retire_suspend_resume")
    if (
        m1_a.get("ch00_clear_to_ch02_prep_gold") != 2000
        or m1_a.get("prep_reload_gold") != 2000
        or m1_a.get("title_vram_matches_intro_and_savemenu") is not True
        or not isinstance(m1_branches, Sequence)
        or isinstance(m1_branches, (str, bytes))
        or set(m1_branches) != set(EXPECTED_M1_CHOICE_BRANCHES)
        or m1_a.get("choice_branch_count") != len(EXPECTED_M1_CHOICE_BRANCHES)
        or not isinstance(m1_retire, Mapping)
        or m1_retire.get("turn") != 4
        or m1_retire.get("legitimacy") != 1
        or m1_retire.get("natasha_retired") != 1
        or m1_a.get("seize_ending_next_chapter") != 3
        or not isinstance(m1_a.get("sallycursor_provider_binding"), Mapping)
        or not m1_a["sallycursor_provider_binding"]
    ):
        raise M12VerificationError(
            f"{context}: M1 retained regression missing complete check_ch02_emulator sub-scenario evidence: {m1_a!r}"
        )

    m2_a = executed["m2_ch01_ch04_titles_banner_escape_and_provider_binding"]["assertions"]
    m2_ch01 = m2_a.get("ch01")
    m2_ch03 = m2_a.get("ch03")
    m2_ch04 = m2_a.get("ch04")
    if (
        not isinstance(m2_ch01, Mapping)
        or m2_ch01.get("map_size") != [17, 12]
        or not isinstance(m2_ch03, Mapping)
        or m2_ch03.get("wyvern_kept") != 3
        or m2_ch03.get("baldric_gone") != 1
        or m2_ch03.get("suspend_resume_verified") is not True
        or not isinstance(m2_ch04, Mapping)
        or m2_ch04.get("green_ai_civ01_evacuated") != 1
        or m2_ch04.get("suspend_resume_verified") is not True
        or m2_ch04.get("next_chapter_index") != 5
        or not isinstance(m2_a.get("cp_perform_provider_binding"), Mapping)
        or not m2_a["cp_perform_provider_binding"]
    ):
        raise M12VerificationError(
            f"{context}: M2 retained regression missing complete check_m2_emulator sub-scenario evidence: {m2_a!r}"
        )

    m3_a = executed["m3_ch06_ch08_skip_held_a_cancel_and_choices"]["assertions"]
    m3_c6 = m3_a.get("ch06_renais")
    m3_c8 = m3_a.get("ch08_saltroad")
    if (
        m3_a.get("choice_chapters_verified") != 2
        or not isinstance(m3_c6, Mapping)
        or m3_c6.get("held_a_start_blocked") is not True
        or m3_c6.get("b_blocked_on_3way") is not True
        or m3_c6.get("confirm_held_a_blocked") is not True
        or m3_c6.get("b_cancel_left_unset") is not True
        or m3_c6.get("confirmed_onehot") != 2
        or m3_c6.get("next_chapter") != 8
        or not isinstance(m3_c8, Mapping)
        or m3_c8.get("held_a_start_blocked") is not True
        or m3_c8.get("b_blocked_on_3way") is not True
        or m3_c8.get("confirm_held_a_blocked") is not True
        or m3_c8.get("b_cancel_left_unset") is not True
        or m3_c8.get("confirmed_onehot") != 4
        or m3_c8.get("next_chapter") != 10
    ):
        raise M12VerificationError(
            f"{context}: M3 retained regression missing complete check_m3_emulator sub-scenario evidence: {m3_a!r}"
        )

    m4_a = executed["m4_ch09_ch12_medical_truth_ration_and_summons"]["assertions"]
    m4_scens = m4_a.get("m4_live_scenarios_verified")
    if (
        not isinstance(m4_scens, Sequence)
        or isinstance(m4_scens, (str, bytes))
        or set(m4_scens) != set(EXPECTED_M4_LIVE_SCENARIOS)
        or m4_a.get("m4_live_scenario_count") != len(EXPECTED_M4_LIVE_SCENARIOS)
        or m4_a.get("ch11_seize_blocked_before_delivery") is not True
        or m4_a.get("ch11_choice_ration_cancel_then_confirm") != "FRONTIER"
        or m4_a.get("ch11_persisted_gold") != 5000
        or m4_a.get("ch12_denial_cores_sealed") != 4
        or m4_a.get("ch12_denial_cores_knoll_retired") != 3
    ):
        raise M12VerificationError(
            f"{context}: M4 retained regression missing complete check_m4_emulator sub-scenario evidence: {m4_a!r}"
        )

    return len(REQUIRED_RETAINED_REGRESSION_KEYS)


def check_m12_regression_suite(
    repo_root: Path = REPO_ROOT,
    *,
    primary_rom: Path | None = None,
    primary_elf: Path | None = None,
    reference_rom: Path | None = None,
    reference_elf: Path | None = None,
    include_milestone_chain: bool = True,
    expected_commit: str | None = None,
) -> dict[str, Any]:
    """Run integrated live ARM7TDMI libmGBA RC regression directly on the BPS-roundtripped
    patched primary ROM (CH-00 trilingual en/ja/zh-Hans, mid-campaign optional gaiden/shop/
    chest/gold/CH-16 title, CH-18 -> CH-18X -> CH-FINAL -> MNC4 -> StartCharacterEndings
    across all 4 parallel directions, live SRAM TEST-SAVE-COMPAT, and ALL retained
    artifact-dependent milestone regressions M1..M11 executed directly against the
    roundtripped primary ROM & PT_LOAD-bound ELF)."""
    repo_root = repo_root.resolve()
    p_rom = (primary_rom if primary_rom is not None else repo_root / PRIMARY_ROM_REL).resolve()
    p_elf = (primary_elf if primary_elf is not None else repo_root / PRIMARY_ELF_REL).resolve()
    r_rom = (reference_rom if reference_rom is not None else repo_root / REFERENCE_ROM_REL).resolve()
    r_elf = (reference_elf if reference_elf is not None else repo_root / REFERENCE_ELF_REL).resolve()
    if not p_rom.is_file() or not p_elf.is_file():
        raise M12VerificationError(f"missing built primary ROM or ELF for M12 regression: {p_rom} / {p_elf}")
    if not r_rom.is_file() or not r_elf.is_file():
        raise M12VerificationError(f"missing built reference ROM or ELF for M12 regression: {r_rom} / {r_elf}")

    readelf = shutil.which("arm-none-eabi-readelf") or shutil.which("readelf")
    nm = shutil.which("arm-none-eabi-nm") or shutil.which("nm")
    objcopy = shutil.which("arm-none-eabi-objcopy") or shutil.which("objcopy")
    if not (readelf and nm and objcopy):
        raise M12VerificationError("arm-none-eabi-{readelf,nm,objcopy} required for M12 regression suite")

    for rel in (
        "tools/gba-playtest",
        "tools/gba-playtest/tests",
        "scripts/modernize",
        "scripts/modernize/tests",
    ):
        p_str = str(repo_root / rel)
        if p_str not in sys.path:
            sys.path.insert(0, p_str)
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]
    import save_format_tool  # noqa: F401  # type: ignore[import-not-found]
    import sram_fixture  # noqa: F401  # type: ignore[import-not-found]
    import test_save_format_tool  # noqa: F401  # type: ignore[import-not-found]

    m0b = _load_py("grado_m0b_m12_reg", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
    m1 = _load_py("grado_m1_m12_reg", "examples/restoration-of-grado/m1/verify_m1_slice.py", repo_root)
    m2 = _load_py("grado_m2_m12_reg", "examples/restoration-of-grado/m2/verify_m2_slice.py", repo_root)
    m3 = _load_py("grado_m3_m12_reg", "examples/restoration-of-grado/m3/verify_m3_slice.py", repo_root)
    m4 = _load_py("grado_m4_m12_reg", "examples/restoration-of-grado/m4/verify_m4_slice.py", repo_root)
    m5 = _load_py("grado_m5_m12_reg", "examples/restoration-of-grado/m5/verify_m5_slice.py", repo_root)
    m6 = _load_py("grado_m6_m12_reg", "examples/restoration-of-grado/m6/verify_m6_slice.py", repo_root)
    m7 = _load_py("grado_m7_m12_reg", "examples/restoration-of-grado/m7/verify_m7_slice.py", repo_root)
    m8 = _load_py("grado_m8_m12_reg", "examples/restoration-of-grado/m8/verify_m8_slice.py", repo_root)
    m9 = _load_py("grado_m9_m12_reg", "examples/restoration-of-grado/m9/verify_m9_slice.py", repo_root)
    m10 = _load_py("grado_m10_m12_reg", "examples/restoration-of-grado/m10/verify_m10_slice.py", repo_root)
    m11 = _load_py("grado_m11_m12_reg", "examples/restoration-of-grado/m11/verify_m11_slice.py", repo_root)

    # Reconstruct primary ROM strictly via REAL scripts/modernize/bps_patch.py roundtrip!
    syn_base, _ = make_synthetic_fe8u_base()
    raw_primary = p_rom.read_bytes()
    bps_bytes = bps_patch.create_patch(syn_base, raw_primary)
    patched_bytes = bps_patch.apply_patch(syn_base, bps_bytes)
    if patched_bytes != raw_primary:
        raise M12VerificationError("M12 regression suite: BPS roundtrip did not reproduce primary ROM")
    patched_rom_sha256 = patch_release.sha256(patched_bytes)

    # Bind the roundtripped primary ROM's GBA header, profile metadata, and embedded build_commit
    # directly to the expected candidate revision BEFORE invoking libmGBA!
    target_commit = expected_commit if expected_commit is not None else _git_head_sha(repo_root)
    auth_meta = _authoritative_primary_release_metadata(repo_root, commit=target_commit)
    try:
        hdr = patch_release._header(patched_bytes)
        if (
            hdr["title"] != auth_meta["rom_title"]
            or hdr["game_code"] != auth_meta["rom_game_code"]
            or hdr["maker_code"] != auth_meta["rom_maker_code"]
            or hdr["fixed_byte"] != patch_release.BASE_FIXED_BYTE
            or hdr["revision"] != auth_meta["rom_revision"]
            or hdr["checksum"] != hdr["computed_checksum"]
        ):
            raise M12VerificationError(f"M12 regression primary ROM GBA header mismatch: {hdr}")
        embedded = vrh.parse_expansion_metadata(patched_bytes)
        if embedded.get("build_commit") != target_commit:
            raise M12VerificationError(
                f"M12 regression primary ROM embedded build_commit={embedded.get('build_commit')!r} "
                f"does not match expected candidate commit={target_commit!r}"
            )
        vrh.verify_expansion_metadata(patched_bytes, auth_meta)
    except (patch_release.PatchReleaseError, vrh.ExpansionMetadataError) as err:
        raise M12VerificationError(f"M12 regression primary ROM metadata check failed: {err}") from err

    resolver = probe_bindings.ElfSymbolResolver(p_elf)
    primary_syms = m0b._read_elf_symbols(p_elf, nm, repo_root=repo_root)
    char_endings_script_addr = resolver("gProcScr_CharacterEndings")[0]
    char_endings_table_addr = resolver("gCharacterEndings_Eirika")[0]
    menu_item_proc_addr = resolver("sProc_MenuItem")[0]
    unit_action_items_addr = resolver("gUnitActionMenuItems")[0]
    vendor_def_addr = unit_action_items_addr + 18 * 0x24
    chest_def_addr = unit_action_items_addr + 15 * 0x24

    slance = (20 << 8) | 0x16
    ilance = (45 << 8) | 0x14
    vuln = (3 << 8) | 0x6B
    chest_key = (5 << 8) | 0x69
    naglfar = (20 << 8) | 0x48

    def _has_proc(cp_map: dict[str, int], proc_addr: int, slots: int = 20) -> int | None:
        for i in range(slots):
            if cp_map.get(f"sprocarray+0x{i * 0x6c:x}") == proc_addr:
                return i
        return None

    def _menu_def_avail(cp_map: dict[str, int], target_def: int, slots: int = 24) -> int | None:
        for i in range(slots):
            if cp_map.get(f"sprocarray+0x{i * 0x6c:x}") == menu_item_proc_addr:
                if cp_map.get(f"sprocarray+0x{i * 0x6c + 0x30:x}") == target_def:
                    return cp_map.get(f"sprocarray+0x{i * 0x6c + 0x3d:x}")
        return None

    proc_probes = [
        {"address": "gPlaySt+0x08", "size": 4},
        {"address": "gPlaySt+0x0E", "size": 1},
        {"address": "gPlaySt+0x10", "size": 2},
        {"address": "gPlaySt+0x14", "size": 1},
        {"address": "0x03005258", "size": 1},
        {"address": "0x0300525F", "size": 1},
        {"address": "0x03005263", "size": 1},
    ]
    for i in range(24):
        proc_probes.append({"address": f"sProcArray+0x{i * 0x6C:X}", "size": 4})
        proc_probes.append({"address": f"sProcArray+0x{i * 0x6C + 0x30:X}", "size": 4})
        proc_probes.append({"address": f"sProcArray+0x{i * 0x6C + 0x3D:X}", "size": 1})

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="grado_m12_reg_", dir=build_dir) as td_str:
        td = Path(td_str)
        patched_rom_path = td / "patched_primary.gba"
        patched_rom_path.write_bytes(patched_bytes)
        # Cryptographically bind p_elf to the exact BPS-roundtripped ROM before any ELF-assisted probe or check!
        _verify_elf_pt_load_rom_binding(
            patched_rom_path, p_elf, readelf=readelf, objcopy=objcopy, repo_root=repo_root
        )
        backend_bin = td / "gba-playtest-backend"
        gba_playtest.build_backend(backend_bin)

        def _run(name: str, frames: list[dict[str, Any]], cps: list[dict[str, Any]], sram_p: Path) -> dict[str, dict[str, int]]:
            sp = td / f"{name}.json"
            sp.write_text(json.dumps({"schema_version": 1, "name": name, "frames": frames, "checkpoints": cps}), encoding="utf-8")
            cap = gba_playtest.capture(
                patched_rom_path,
                gba_playtest.load_scenario(sp, symbol_resolver=resolver),
                sram_image=sram_p,
                backend_path=backend_bin,
                work_dir=td,
            )
            return {c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]} for c in cap["checkpoints"]}

        # ------------------------------------------------------------------
        # Stage 1: CH-00 New Game boot across ALL 3 locales (en / ja / zh-Hans)
        # ------------------------------------------------------------------
        ch00_trilingual: dict[str, Any] = {}
        ch00_probes = [
            {"address": "gPlaySt+0x08", "size": 4},
            {"address": "gPlaySt+0x0E", "size": 1},
            {"address": "gPlaySt+0x10", "size": 2},
            {"address": "gBmMapSize", "size": 4},
            {"address": "sCurrentLocale", "size": 1},
            {"address": "sActiveMsgLocale", "size": 1},
            {"address": "sMsgString", "size": 4},
            {"address": "gUnitArrayBlue+0x00", "size": 4},
            {"address": "gUnitArrayBlue+0x48", "size": 4},
            {"address": "gUnitArrayBlue+0x90", "size": 4},
        ]
        for loc_name, loc_id in (("en", 0), ("ja", 1), ("zh-Hans", 2)):
            s0 = td / f"ch00_{loc_name}.sav"
            s0.write_bytes(m10._build_grado_m10_sram(repo_root, None, locale_id=loc_id))
            t1 = _run(f"m12-ch00-{loc_name}", m10._emu_new_game_ch00_frames(), [
                {"name": "t1", "frame": 2600, "framebuffer": False, "probes": ch00_probes},
            ], s0)["t1"]
            mw, mh = t1["gbmmapsize"] & 0xFFFF, t1["gbmmapsize"] >> 16
            if (
                t1["gplayst+0x0e"] != 0
                or t1["gplayst+0x10"] != 1
                or (mw, mh) != (16, 12)
                or t1["scurrentlocale"] != loc_id
                or t1["sactivemsglocale"] != loc_id
                or t1["smsgstring"] == 0
                or t1["gunitarrayblue+0x00"] == 0
                or t1["gunitarrayblue+0x48"] == 0
                or t1["gunitarrayblue+0x90"] == 0
            ):
                raise M12VerificationError(f"M12 patched-ROM CH-00 {loc_name} failed: {t1}")
            ch00_trilingual[loc_name] = {
                "locale_id": loc_id,
                "chapter_index": 0,
                "turn": 1,
                "map_size": [mw, mh],
                "blue_squad_loaded": 3,
                "active_msg_locale": t1["sactivemsglocale"],
            }

        # ------------------------------------------------------------------
        # Stage 2: Mid-campaign shop / choice / gold / CH-16 localized title
        # ------------------------------------------------------------------
        mid_campaign: dict[str, Any] = {}

        # 2a. CH-08 Vendor + 14,500G gold persistence
        s_ch08 = td / "ch08_vendor.sav"
        s_ch08.write_bytes(m10._build_grado_m10_sram(
            repo_root, 9, party_gold=14500,
            suspend_spec={
                "turn": 2, "cx": 3, "cy": 11,
                "blue": [m10._pack_suspend_unit(0x12, 0x35, 12, 3, 11, 36, 36, 16, 16, 16, 14, 12, 14, slance, vuln)],
                "red": [m10._pack_suspend_unit(0x96, 0x05, 10, 14, 2, 30, 30, 12, 10, 10, 10, 4, 0, ilance, ai1=3, ai2=3)],
            },
        ))
        c8 = _run("m12-ch08-vendor", m10._emu_resume_frames() + [
            {"start": 1400, "end": 1405, "keys": ["A"]},
            {"start": 1460, "end": 1465, "keys": ["A"]},
        ], [{"name": "menu", "frame": 1540, "framebuffer": False, "probes": proc_probes}], s_ch08)["menu"]
        v_avail = _menu_def_avail(c8, vendor_def_addr)
        if v_avail != 1 or c8["gplayst+0x08"] != 14500:
            raise M12VerificationError(f"M12 patched-ROM CH-08 vendor failed: avail={v_avail} gold={c8['gplayst+0x08']}")
        mid_campaign["ch08_vendor_and_gold"] = {"chapter_index": 9, "vendor_available": True, "party_gold": 14500}

        # 2b. CH-15 Chest dispatch + +1,200G gold update (30,800G -> 32,000G)
        s_ch15 = td / "ch15_chest.sav"
        s_ch15.write_bytes(m10._build_grado_m10_sram(
            repo_root, 16, party_gold=30800, chap_flags=(8,),
            suspend_spec={
                "turn": 2, "cx": 14, "cy": 2,
                "blue": [
                    m10._pack_suspend_unit(0x12, 0x35, 16, 14, 2, 42, 42, 18, 18, 18, 16, 12, 15, chest_key, slance),
                    m10._pack_suspend_unit(0x1D, 0x35, 16, 4, 2, 48, 48, 20, 18, 16, 20, 14, 12, slance, vuln),
                ],
                "red": [m10._pack_suspend_unit(0x52, 0x3F, 7, 15, 8, 44, 44, 18, 14, 12, 14, 6, 0, slance, ai1=3, ai2=3)],
                "green": [m10._pack_suspend_unit(0xA5, 0x29, 6, 6, 5, 28, 28, 10, 10, 10, 8, 14, 10, vuln, ai1=3, ai2=3)],
            },
        ))
        c15 = _run("m12-ch15-chest", m10._emu_resume_frames() + [
            {"start": 1400, "end": 1405, "keys": ["A"]},
            {"start": 1460, "end": 1465, "keys": ["A"]},
            {"start": 1600, "end": 1605, "keys": ["A"]},
            {"start": 1750, "end": 1756, "keys": ["START"]},
            {"start": 1900, "end": 1906, "keys": ["START"]},
            {"start": 2050, "end": 2056, "keys": ["START"]},
        ], [
            {"name": "menu", "frame": 1540, "framebuffer": False, "probes": proc_probes},
            {"name": "post", "frame": 2300, "framebuffer": False, "probes": proc_probes},
        ], s_ch15)
        ch_avail = _menu_def_avail(c15["menu"], chest_def_addr)
        if ch_avail != 1 or c15["post"]["gplayst+0x08"] != 32000:
            raise M12VerificationError(f"M12 patched-ROM CH-15 chest failed: avail={ch_avail} gold={c15['post']['gplayst+0x08']}")
        mid_campaign["ch15_chest_and_gold"] = {"chest_available": True, "gold_before": 30800, "gold_after": 32000}

        # 2c. CH-16 localized title banner ("The Sout" / "The Southern Fissure")
        s_ch16 = td / "ch16_title.sav"
        s_ch16.write_bytes(m10._build_grado_m10_sram(repo_root, 17, party_gold=32800))
        exp_w0, exp_w1 = struct.unpack("<II", b"The Sout")
        c16 = _run("m12-ch16-title", m10._emu_resume_frames(), [
            {"name": "intro", "frame": 1400, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "sMsgString", "size": 4},
                {"address": "sMsgString+0x04", "size": 4},
            ]},
        ], s_ch16)["intro"]
        if c16["gplayst+0x0e"] != 17 or c16["smsgstring"] != exp_w0 or c16["smsgstring+0x04"] != exp_w1:
            raise M12VerificationError(f"M12 patched-ROM CH-16 title regression: {c16}")
        mid_campaign["ch16_localized_title"] = {"chapter_index": 17, "decoded_prefix": "The Sout"}

        # ------------------------------------------------------------------
        # Stage 3: CH-18 FourWayPrompt choice -> CH-18X + ALL 4 DIRECTIONS
        #          through CH-FINAL -> MNC4 -> StartCharacterEndings!
        # ------------------------------------------------------------------
        s_ch18 = td / "ch18_choice.sav"
        s_ch18.write_bytes(m10._build_grado_m10_sram(
            repo_root, 19, party_gold=38800, perm_flags=(247,),
            suspend_spec={
                "turn": 9, "cx": 9, "cy": 4,
                "blue": [m10._pack_suspend_unit(0x12, 0x08, 19, 9, 4, 56, 56, 26, 26, 26, 24, 22, 22, slance, vuln)],
                "red": [m10._pack_suspend_unit(0xAA, 0x07, 11, 15, 11, 44, 44, 18, 14, 14, 16, 8, 0, slance, ai1=3, ai2=3)],
            },
        ))
        f_ch18 = m10._emu_resume_frames() + [
            {"start": 1400, "end": 1405, "keys": ["UP"]},
            {"start": 1440, "end": 1445, "keys": ["A"]},
            {"start": 1480, "end": 1485, "keys": ["UP"]},
            {"start": 1520, "end": 1525, "keys": ["A"]},
        ] + [{"start": t_a, "end": t_a + 5, "keys": ["A"]} for t_a in range(1950, 3650, 120)] \
          + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(3700, 4200, 160)] \
          + [{"start": t_a, "end": t_a + 5, "keys": ["A"]} for t_a in range(4250, 4650, 120)]
        c18 = _run("m12-ch18-choice", f_ch18, [
            {"name": "after", "frame": 4850, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x08", "size": 4},
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "0x03005258", "size": 1},
            ]},
        ], s_ch18)["after"]
        if c18["gplayst+0x0e"] != 20 or c18["gplayst+0x08"] != 40800 or (c18["0x03005258"] & 0x1E) != 0x02:
            raise M12VerificationError(f"M12 patched-ROM CH-18->CH-18X choice failed: {c18}")

        four_directions: dict[str, Any] = {}
        dir_specs = (
            ("CENTRAL",   166, 0x02, (172, 175, 247, 198), True,  CHARACTER_ENDING_AMELIA_DUESSEL_PAIRED_INDEX),
            ("AUTONOMY",  167, 0x04, (171, 173, 176, 199), False, CHARACTER_ENDING_AMELIA_SOLO_INDEX),
            ("FOREIGN",   168, 0x08, (170, 174, 247, 177, 200), False, CHARACTER_ENDING_AMELIA_SOLO_INDEX),
            ("RECKONING", 169, 0x10, (172, 175, 178, 180, 198), False, CHARACTER_ENDING_AMELIA_SOLO_INDEX),
        )
        for dname, dflag, dmask, xflags, expect_paired, expected_card_idx in dir_specs:
            has_a = expect_paired or (dname == "AUTONOMY")
            sup_a = (241, 0, 0, 0, 0, 0, 0) if has_a else (0,) * 7
            s_fin = td / f"chfinal_{dname.lower()}.sav"
            s_fin.write_bytes(m10._build_grado_m10_sram(
                repo_root, 21, party_gold=42300 if expect_paired else 39800, completed=True,
                perm_flags=(dflag, 220, *xflags),
                suspend_spec={
                    "turn": 1, "cx": 10, "cy": 3,
                    "blue": [
                        m10._pack_suspend_unit(0x12, 0x08, 20, 10, 3, 60, 60, 30, 30, 30, 30, 30, 30, slance, supports=sup_a),
                        m10._pack_suspend_unit(0x1D, 0x35, 18, 9, 4, 55, 55, 24, 20, 18, 26, 18, 15, slance, supports=sup_a),
                    ],
                    "red": [m10._pack_suspend_unit(0x6C, 0x62, 20, 10, 2, 72, 1, 24, 20, 18, 22, 22, 0, naglfar, ai1=3, ai2=3)],
                },
            ))
            f_fin = m10._emu_resume_frames() + [
                {"start": 1400, "end": 1405, "keys": ["A"]},
                {"start": 1440, "end": 1445, "keys": ["A"]},
                {"start": 1480, "end": 1485, "keys": ["A"]},
                {"start": 1520, "end": 1525, "keys": ["A"]},
                {"start": 1560, "end": 1565, "keys": ["A"]},
            ] + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(1850, 2600, 150)] \
              + [{"start": t_a, "end": t_a + 5, "keys": ["A"]} for t_a in range(2700, 3500, 100)] \
              + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(3800, 4400, 200)]
            cps = _run(f"m12-dir-{dname.lower()}", f_fin, [
                {"name": "post_mnc4", "frame": 3100, "framebuffer": False, "probes": proc_probes},
                {"name": "ce_1", "frame": 4600, "framebuffer": False, "probes": proc_probes},
                {"name": "ce_2", "frame": 4900, "framebuffer": False, "probes": proc_probes},
                {"name": "ce_3", "frame": 5200, "framebuffer": False, "probes": proc_probes},
            ], s_fin)
            pm = cps["post_mnc4"]
            ce_cp, ce_slot = None, None
            for cn in ("ce_1", "ce_2", "ce_3"):
                sl = _has_proc(cps[cn], char_endings_script_addr)
                if sl is not None:
                    ce_cp, ce_slot = cps[cn], sl
                    break
            if (
                (pm["gplayst+0x14"] & 0x20) != 0x20
                or (pm["0x03005258"] & 0x1E) != dmask
                or (pm["0x0300525f"] & 0x02) != 0x02
                or (pm["0x03005263"] & 0x03) != 0x03
                or ce_slot is None
                or ce_cp is None
            ):
                raise M12VerificationError(f"M12 patched-ROM direction {dname} failed: pm={pm} ce_slot={ce_slot}")
            ent_ptr = ce_cp[f"sprocarray+0x{ce_slot * 0x6c + 0x30:x}"]
            ent_idx = _verify_character_ending_card_pointer(
                ent_ptr,
                char_endings_table_addr,
                expected_index=expected_card_idx,
                direction=dname,
            )
            is_paired = ent_idx < CHARACTER_ENDING_PAIRED_COUNT
            if is_paired != expect_paired:
                raise M12VerificationError(f"M12 patched-ROM {dname}: expected paired={expect_paired}, got idx={ent_idx}")
            four_directions[dname] = {
                "direction_mask": f"0x{dmask:02X}",
                "mnc4_complete": True,
                "character_endings_active": True,
                "expected_ending_entry_index": expected_card_idx,
                "ending_entry_index": ent_idx,
                "paired_card_active": is_paired,
            }

        # ------------------------------------------------------------------
        # Stage 4: Live SRAM TEST-SAVE-COMPAT directly on patched ROM
        # ------------------------------------------------------------------
        sram_compat = _run_live_sram_compat_on_rom(patched_rom_path, p_elf, repo_root)

        # ------------------------------------------------------------------
        # Stage 5: Execute ALL retained artifact-dependent milestone regressions
        #          (M1, M2, M3, M4, M5, M6, M7, M8, M9, M10, M11 TEST-PERF/SKIP-SAFE)
        #          directly against the BPS-roundtripped primary ROM & bound ELF
        #          (zero file-existence proxies!).
        # ------------------------------------------------------------------
        def _exec_m1_ch02_emulator_and_provider() -> dict[str, Any]:
            t0 = time.monotonic()
            sally_bind = _verify_linked_rom_provider_binding(
                patched_bytes,
                primary_syms,
                container_sym="gProcScr_SALLYCURSOR",
                expected_target_sym="InitPrepScreenCursorPosition",
                forbidden_target_sym="GradoNative_InitPrepScreenCursorPosition",
                label="M1 prep_sallycursor",
            )
            try:
                res_m1 = m1.check_ch02_emulator(patched_rom_path, p_elf, repo_root=repo_root)
            except Exception as err:
                raise M12VerificationError(f"retained M1 patched-ROM regression failed: {err}") from err
            branches = res_m1.get("branches")
            retire = res_m1.get("retire_suspend_resume")
            if (
                res_m1.get("status") != "ok"
                or res_m1.get("ch00_clear_to_ch02_prep_gold") != 2000
                or res_m1.get("prep_reload_gold") != 2000
                or res_m1.get("title_vram_matches_intro_and_savemenu") is not True
                or not isinstance(branches, Mapping)
                or set(branches.keys()) != set(EXPECTED_M1_CHOICE_BRANCHES)
                or not isinstance(retire, Mapping)
                or retire.get("turn") != 4
                or retire.get("legitimacy") != 1
                or retire.get("natasha_retired") != 1
                or res_m1.get("seize_ending_next_chapter") != 3
            ):
                raise M12VerificationError(f"retained M1 patched-ROM assertions failed: {res_m1}")
            return {
                "milestone": "M1",
                "function": (
                    "examples/restoration-of-grado/m1/verify_m1_slice.py::check_ch02_emulator "
                    "+ gProcScr_SALLYCURSOR linked ROM binding"
                ),
                "patched_rom_sha256": patched_rom_sha256,
                "passed": True,
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "assertions": {
                    "ch00_clear_to_ch02_prep_gold": res_m1["ch00_clear_to_ch02_prep_gold"],
                    "prep_reload_gold": res_m1["prep_reload_gold"],
                    "title_vram_matches_intro_and_savemenu": res_m1["title_vram_matches_intro_and_savemenu"],
                    "choice_branches_verified": sorted(branches.keys()),
                    "choice_branch_count": len(branches),
                    "choice_branches": dict(branches),
                    "retire_suspend_resume": dict(retire),
                    "seize_ending_next_chapter": res_m1["seize_ending_next_chapter"],
                    "sallycursor_provider_binding": sally_bind,
                },
            }

        def _exec_m2_emulator_and_provider() -> dict[str, Any]:
            t0 = time.monotonic()
            esc_bind = _verify_linked_rom_provider_binding(
                patched_bytes,
                primary_syms,
                container_sym="CpPerform_PerformAction",
                expected_target_sym="AiEscapeAction",
                forbidden_target_sym="GradoNative_AiEscapeAction",
                label="M2 cp_perform",
            )
            try:
                res_m2 = m2.check_m2_emulator(patched_rom_path, p_elf, repo_root=repo_root)
            except Exception as err:
                raise M12VerificationError(f"retained M2 patched-ROM regression failed: {err}") from err
            if (
                res_m2.get("status") != "ok"
                or res_m2.get("ch01", {}).get("map_size") != [17, 12]
                or res_m2.get("ch03", {}).get("wyvern_kept") != 3
                or res_m2.get("ch03", {}).get("baldric_gone") != 1
                or res_m2.get("ch03", {}).get("suspend_resume_verified") is not True
                or res_m2.get("ch04", {}).get("green_ai_civ01_evacuated") != 1
                or res_m2.get("ch04", {}).get("suspend_resume_verified") is not True
                or res_m2.get("ch04", {}).get("next_chapter_index") != 5
            ):
                raise M12VerificationError(f"retained M2 patched-ROM assertions failed: {res_m2}")
            return {
                "milestone": "M2",
                "function": (
                    "examples/restoration-of-grado/m2/verify_m2_slice.py::check_m2_emulator "
                    "+ CpPerform_PerformAction linked ROM binding "
                    "(test_grado_m2_early_campaign.py::test_cp_perform_provider_binds_overridden_escape_action)"
                ),
                "patched_rom_sha256": patched_rom_sha256,
                "passed": True,
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "assertions": {
                    "live_chain": res_m2["live_chain"],
                    "ch01": res_m2["ch01"],
                    "ch03": res_m2["ch03"],
                    "ch04": res_m2["ch04"],
                    "cp_perform_provider_binding": esc_bind,
                },
            }

        def _exec_m3_emulator() -> dict[str, Any]:
            t0 = time.monotonic()
            try:
                res_m3 = m3.check_m3_emulator(patched_rom_path, p_elf, repo_root=repo_root)
            except Exception as err:
                raise M12VerificationError(f"retained M3 patched-ROM regression failed: {err}") from err
            c6 = res_m3.get("ch06_renais")
            c8 = res_m3.get("ch08_saltroad")
            if (
                res_m3.get("status") != "ok"
                or not isinstance(c6, Mapping)
                or c6.get("held_a_start_blocked") is not True
                or c6.get("b_blocked_on_3way") is not True
                or c6.get("confirm_held_a_blocked") is not True
                or c6.get("b_cancel_left_unset") is not True
                or c6.get("confirmed_onehot") != 2
                or c6.get("next_chapter") != 8
                or not isinstance(c8, Mapping)
                or c8.get("held_a_start_blocked") is not True
                or c8.get("b_blocked_on_3way") is not True
                or c8.get("confirm_held_a_blocked") is not True
                or c8.get("b_cancel_left_unset") is not True
                or c8.get("confirmed_onehot") != 4
                or c8.get("next_chapter") != 10
            ):
                raise M12VerificationError(f"retained M3 patched-ROM assertions failed: {res_m3}")
            return {
                "milestone": "M3",
                "function": "examples/restoration-of-grado/m3/verify_m3_slice.py::check_m3_emulator",
                "patched_rom_sha256": patched_rom_sha256,
                "passed": True,
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "assertions": {
                    "ch06_renais": dict(c6),
                    "ch08_saltroad": dict(c8),
                    "choice_chapters_verified": 2,
                },
            }

        def _exec_m4_emulator() -> dict[str, Any]:
            t0 = time.monotonic()
            try:
                res_m4 = m4.check_m4_emulator(patched_rom_path, p_elf, repo_root=repo_root)
            except Exception as err:
                raise M12VerificationError(f"retained M4 patched-ROM regression failed: {err}") from err
            chapters = res_m4.get("m4_live_chapters")
            if (
                res_m4.get("status") != "ok"
                or res_m4.get("live_chapter_index") != 1
                or res_m4.get("live_map_size") != [17, 12]
                or not isinstance(chapters, Mapping)
                or set(chapters.keys()) != set(EXPECTED_M4_LIVE_SCENARIOS)
                or chapters["CH11"].get("seize_blocked_before_delivery") is not True
                or chapters["CH11"].get("choice_ration_cancel_then_confirm") != "FRONTIER"
                or chapters["CH11"].get("persisted_gold") != 5000
                or chapters["CH12"].get("persisted_denial_cores") != 4
                or chapters["CH12_CORE_RETIRE"].get("persisted_denial_cores") != 3
            ):
                raise M12VerificationError(f"retained M4 patched-ROM assertions failed: {res_m4}")
            return {
                "milestone": "M4",
                "function": "examples/restoration-of-grado/m4/verify_m4_slice.py::check_m4_emulator",
                "patched_rom_sha256": patched_rom_sha256,
                "passed": True,
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "assertions": {
                    "live_chapter_index": res_m4["live_chapter_index"],
                    "live_map_size": res_m4["live_map_size"],
                    "m4_elf_symbols_verified": res_m4["m4_elf_symbols_verified"],
                    "m4_live_scenarios_verified": sorted(chapters.keys()),
                    "m4_live_scenario_count": len(chapters),
                    "ch11_seize_blocked_before_delivery": chapters["CH11"]["seize_blocked_before_delivery"],
                    "ch11_choice_ration_cancel_then_confirm": chapters["CH11"]["choice_ration_cancel_then_confirm"],
                    "ch11_persisted_gold": chapters["CH11"]["persisted_gold"],
                    "ch12_denial_cores_sealed": chapters["CH12"]["persisted_denial_cores"],
                    "ch12_denial_cores_knoll_retired": chapters["CH12_CORE_RETIRE"]["persisted_denial_cores"],
                },
            }

        def _exec_m5_emulator() -> dict[str, Any]:
            t0 = time.monotonic()
            try:
                res_m5 = m5.check_m5_emulator(patched_rom_path, p_elf, repo_root=repo_root)
            except Exception as err:
                raise M12VerificationError(f"retained M5 patched-ROM regression failed: {err}") from err
            if res_m5.get("status") != "ok":
                raise M12VerificationError(f"retained M5 patched-ROM regression non-ok: {res_m5}")
            return {
                "milestone": "M5",
                "function": "examples/restoration-of-grado/m5/verify_m5_slice.py::check_m5_emulator",
                "patched_rom_sha256": patched_rom_sha256,
                "passed": True,
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "assertions": {
                    "ch13_baldric_live_lance_rank": res_m5["ch13_baldric_live_lance_rank"],
                    "ch15_dual_choice_full_retain": res_m5["ch15_dual_choice_full_retain"],
                    "ch15_med_refuse_surrender": res_m5["ch15_med_refuse_surrender"],
                },
            }

        def _exec_m6_emulator() -> dict[str, Any]:
            t0 = time.monotonic()
            try:
                res_m6 = m6.check_m6_emulator(patched_rom_path, p_elf, repo_root=repo_root)
            except Exception as err:
                raise M12VerificationError(f"retained M6 patched-ROM regression failed: {err}") from err
            if (
                res_m6.get("status") != "ok"
                or not res_m6["ch18"].get("target_suspend_resume_preserved")
                or not res_m6["ch18"].get("start_skip_and_held_a_blocked")
                or not res_m6["ch18"].get("b_cancel_cleared_pending")
                or res_m6["ch18"].get("committed_direction") != "RECKONING"
                or not res_m6["chfinal"].get("ending_credits_proc_active")
            ):
                raise M12VerificationError(f"retained M6 patched-ROM assertions failed: {res_m6}")
            return {
                "milestone": "M6",
                "function": (
                    "examples/restoration-of-grado/m6/verify_m6_slice.py::check_m6_emulator "
                    "(test_grado_m6_endgame.py::test_m6_target_rom_emulator_endgame_and_credits)"
                ),
                "patched_rom_sha256": patched_rom_sha256,
                "passed": True,
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "assertions": {
                    "ch17_map_size": res_m6["ch17"]["map_size"],
                    "ch17_enemies_loaded": res_m6["ch17"]["enemies_loaded"],
                    "ch18_target_suspend_resume_preserved": res_m6["ch18"]["target_suspend_resume_preserved"],
                    "ch18_start_skip_and_held_a_blocked": res_m6["ch18"]["start_skip_and_held_a_blocked"],
                    "ch18_b_cancel_cleared_pending": res_m6["ch18"]["b_cancel_cleared_pending"],
                    "ch18_committed_direction": res_m6["ch18"]["committed_direction"],
                    "ch18_mnc2_next_chapter": res_m6["ch18"]["mnc2_next_chapter"],
                    "chfinal_boss_dream_hp": res_m6["chfinal"]["boss_dream_stats"]["hp"],
                    "chfinal_med_npc_absent_on_refuse": res_m6["chfinal"]["med_npc_absent_on_refuse"],
                    "chfinal_mnc4_play_flag_complete": res_m6["chfinal"]["mnc4_play_flag_complete"],
                    "chfinal_ending_credits_proc_active": res_m6["chfinal"]["ending_credits_proc_active"],
                },
            }

        def _exec_m7_rom_symbols() -> dict[str, Any]:
            t0 = time.monotonic()
            try:
                res_m7 = m7.check_rom_symbols(repo_root, elf_path=p_elf)
            except Exception as err:
                raise M12VerificationError(f"retained M7 ELF symbol/disassembly check failed: {err}") from err
            if res_m7.get("defeat_lut_entries") != 26:
                raise M12VerificationError(f"retained M7 ELF symbol check unexpected result: {res_m7}")
            return {
                "milestone": "M7",
                "function": "examples/restoration-of-grado/m7/verify_m7_slice.py::check_rom_symbols",
                "patched_rom_sha256": patched_rom_sha256,
                "passed": True,
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "assertions": res_m7,
            }

        def _exec_m8_emulator() -> dict[str, Any]:
            t0 = time.monotonic()
            try:
                res_m8 = m8.check_m8_emulator(patched_rom_path, p_elf, repo_root=repo_root)
            except Exception as err:
                raise M12VerificationError(f"retained M8 patched-ROM regression failed: {err}") from err
            if (
                res_m8.get("status") != "ok"
                or not res_m8["missing_direction_reopen"].get("reopened_prompt")
                or res_m8["missing_direction_reopen"].get("committed_direction") != "FOREIGN"
                or res_m8["exiled_no_replay"].get("recovered_roderich") != "EXILED"
                or res_m8["exiled_no_replay"].get("silver_lance_replayed") is not False
            ):
                raise M12VerificationError(f"retained M8 patched-ROM assertions failed: {res_m8}")
            return {
                "milestone": "M8",
                "function": (
                    "examples/restoration-of-grado/m8/verify_m8_slice.py::check_m8_emulator "
                    "(test_grado_m8_endings_statespace.py::test_m8_target_rom_emulator_endings_reopen_exiled_and_trilingual)"
                ),
                "patched_rom_sha256": patched_rom_sha256,
                "passed": True,
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "assertions": {
                    "four_directions": sorted(res_m8["four_directions"].keys()),
                    "missing_direction_reopen": res_m8["missing_direction_reopen"],
                    "exiled_no_replay": res_m8["exiled_no_replay"],
                    "trilingual_endings": sorted(res_m8["trilingual"].keys()),
                },
            }

        def _exec_m9_emulator() -> dict[str, Any]:
            t0 = time.monotonic()
            try:
                res_m9 = m9.check_m9_emulator(patched_rom_path, p_elf, repo_root=repo_root)
            except Exception as err:
                raise M12VerificationError(f"retained M9 patched-ROM regression failed: {err}") from err
            if res_m9.get("status") != "ok":
                raise M12VerificationError(f"retained M9 patched-ROM assertions failed: {res_m9}")
            return {
                "milestone": "M9",
                "function": (
                    "examples/restoration-of-grado/m9/verify_m9_slice.py::check_m9_emulator "
                    "(test_grado_m9_economy_difficulty.py::test_m9_target_rom_emulator_difficulty_shops_nogrind_and_promotions)"
                ),
                "patched_rom_sha256": patched_rom_sha256,
                "passed": True,
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "assertions": {
                    "difficulty_chapters_monotonic": sorted(res_m9["difficulty_scaling"].keys()),
                    "shop_gating_cases_verified": len(res_m9["shop_gating"]),
                    "nogrind_ch07_clear_delta": res_m9["nogrind_story_and_gold"]["clear_delta"],
                    "nogrind_ch07_next_chapter": res_m9["nogrind_story_and_gold"]["chapter_after"],
                    "promotion_cases_verified": len(res_m9["promotion_usability"]),
                },
            }

        def _exec_m10_optional_gaidens_and_profiles() -> dict[str, Any]:
            t0 = time.monotonic()
            with tempfile.TemporaryDirectory(prefix="grado_m12_ret_m10_", dir=build_dir) as m10_td_str:
                m10_td = Path(m10_td_str)

                def _run_m10(name: str, frames: list[dict[str, Any]], cps: list[dict[str, Any]], sram_p: Path) -> dict[str, dict[str, int]]:
                    sp = m10_td / f"{name}.json"
                    sp.write_text(
                        json.dumps({"schema_version": 1, "name": name, "frames": frames, "checkpoints": cps}),
                        encoding="utf-8",
                    )
                    cap = gba_playtest.capture(
                        patched_rom_path,
                        gba_playtest.load_scenario(sp, symbol_resolver=resolver),
                        sram_image=sram_p,
                        backend_path=backend_bin,
                        work_dir=m10_td,
                    )
                    return {c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]} for c in cap["checkpoints"]}

                # Distinct M10 live scenario 1: CH-05 Seize -> optional CH-05X (idx 6, 9,500G persisted)
                s_c5 = m10_td / "ch05_to_ch05x.sav"
                s_c5.write_bytes(m10._build_grado_m10_sram(
                    repo_root, 5, party_gold=9500, perm_flags=(224,),
                    suspend_spec={
                        "turn": 2, "cx": 15, "cy": 5,
                        "blue": [m10._pack_suspend_unit(0x12, 0x35, 10, 15, 5, 36, 36, 16, 16, 16, 14, 12, 14, slance, vuln)],
                        "red": [m10._pack_suspend_unit(0x91, 0x05, 8, 3, 10, 26, 26, 10, 8, 8, 8, 4, 0, ilance, ai1=3, ai2=3)],
                    },
                ))
                f_c5 = m10._emu_resume_frames() + [
                    {"start": 1400, "end": 1405, "keys": ["A"]},
                    {"start": 1460, "end": 1465, "keys": ["A"]},
                    {"start": 1520, "end": 1525, "keys": ["A"]},
                ] + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(1720, 2600, 160)] \
                  + [{"start": t_a, "end": t_a + 5, "keys": ["A"]} for t_a in range(2680, 3250, 120)]
                c5 = _run_m10("m12-m10-ch05-to-ch05x", f_c5, [
                    {"name": "after_seize", "frame": 3450, "framebuffer": False, "probes": [
                        {"address": "gPlaySt+0x08", "size": 4},
                        {"address": "gPlaySt+0x0E", "size": 1},
                    ]},
                ], s_c5)["after_seize"]
                if c5["gplayst+0x0e"] != 6 or c5["gplayst+0x08"] != 9500:
                    raise M12VerificationError(f"retained M10 CH-05->CH-05X failed on patched ROM: {c5}")

                # Distinct M10 live scenario 2: CH-18X Turn 8 -> Turn 9 -> CH-FINAL (idx 21, 42,300G persisted)
                s_c18x = m10_td / "ch18x_to_chfinal.sav"
                s_c18x.write_bytes(m10._build_grado_m10_sram(
                    repo_root, 20, party_gold=42300, perm_flags=(166, 220, 247),
                    suspend_spec={
                        "turn": 8, "cx": 9, "cy": 6,
                        "blue": [m10._pack_suspend_unit(0x12, 0x08, 20, 9, 6, 58, 58, 28, 28, 28, 26, 24, 24, slance, vuln)],
                        "red": [m10._pack_suspend_unit(0xAB, 0x61, 14, 3, 2, 42, 42, 18, 16, 16, 14, 14, 0, naglfar, ai1=3, ai2=3)],
                    },
                ))
                f_c18x = m10._emu_resume_frames() + [
                    {"start": 1400, "end": 1405, "keys": ["UP"]},
                    {"start": 1440, "end": 1445, "keys": ["A"]},
                    {"start": 1480, "end": 1485, "keys": ["UP"]},
                    {"start": 1520, "end": 1525, "keys": ["A"]},
                ] + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(1900, 2800, 160)] \
                  + [{"start": t_a, "end": t_a + 5, "keys": ["A"]} for t_a in range(2860, 3450, 120)]
                c18x = _run_m10("m12-m10-ch18x-to-chfinal", f_c18x, [
                    {"name": "after_ch18x", "frame": 3650, "framebuffer": False, "probes": [
                        {"address": "gPlaySt+0x08", "size": 4},
                        {"address": "gPlaySt+0x0E", "size": 1},
                    ]},
                ], s_c18x)["after_ch18x"]
                if c18x["gplayst+0x0e"] != 21 or c18x["gplayst+0x08"] != 42300:
                    raise M12VerificationError(f"retained M10 CH-18X->CH-FINAL failed on patched ROM: {c18x}")

            try:
                m10_pb = m10.check_m10_profiles_and_budgets(
                    repo_root,
                    primary_rom=patched_rom_path,
                    primary_elf=p_elf,
                    reference_rom=r_rom,
                    reference_elf=r_elf,
                )
            except Exception as err:
                raise M12VerificationError(f"retained M10 profiles/budgets check failed: {err}") from err
            if m10_pb.get("status") != "ok":
                raise M12VerificationError(f"retained M10 profiles/budgets non-ok: {m10_pb}")

            return {
                "milestone": "M10",
                "function": (
                    "examples/restoration-of-grado/m10/verify_m10_slice.py::check_m10_profiles_and_budgets "
                    "+ patched-ROM CH-05->CH-05X & CH-18X->CH-FINAL MNC2 "
                    "(test_grado_m10_playable_alpha.py::test_m10_profiles_and_budgets + "
                    "test_m10_target_rom_live_emulator_alpha_qualification)"
                ),
                "patched_rom_sha256": patched_rom_sha256,
                "passed": True,
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "assertions": {
                    "ch05_to_ch05x_mnc2": {"chapter_after": c5["gplayst+0x0e"], "gold_persisted": c5["gplayst+0x08"]},
                    "ch18x_to_chfinal_mnc2": {"chapter_after": c18x["gplayst+0x0e"], "gold_persisted": c18x["gplayst+0x08"]},
                    "profiles_and_budgets_verified": True,
                    "equivalent_executed_alpha_stages": {
                        "stage1_ch00_trilingual": "patched_rom_emulator_regression.ch00_trilingual",
                        "stage2_ch08_ch15_ch16": "patched_rom_emulator_regression.mid_campaign",
                        "stage3_ch18_and_endings": "patched_rom_emulator_regression.four_directions_chfinal_endings + m8_endings_reopen_exiled_and_trilingual",
                    },
                },
            }

        def _exec_m11_perf_and_skip_safe() -> tuple[dict[str, Any], dict[str, Any]]:
            t0 = time.monotonic()
            try:
                m11_perf_res = m11.check_m11_emulator_perf_and_save(
                    repo_root,
                    primary_rom=patched_rom_path,
                    primary_elf=p_elf,
                    expected_build_commit=target_commit,
                    include_backup_profiles=False,
                )
            except m11.M11VerificationError as err:
                raise M12VerificationError(f"M12 patched-ROM TEST-PERF failed: {err}") from err
            tp = {
                "status": m11_perf_res.get("status"),
                "contract": "TEST-PERF",
                "rom_sha256": m11_perf_res.get("primary_rom_sha256"),
                "build_commit": m11_perf_res.get("build_commit"),
                "elf_rom_binding_verified": m11_perf_res.get("elf_rom_binding_verified"),
                "stack_measurement_method": m11_perf_res.get("stack_measurement_method"),
                "stack_measurement_bounds_note": m11_perf_res.get("stack_measurement_bounds_note"),
                "main_loop_measurement_method": m11_perf_res.get("main_loop_measurement_method"),
                "dense_scene_perf": m11_perf_res.get("dense_scene_perf"),
                "live_target_rom_skip_safe": m11_perf_res.get("live_target_rom_skip_safe"),
            }
            _validate_m12_test_perf_evidence(
                tp,
                expected_rom_sha256=patched_rom_sha256,
                context="M12 patched-ROM regression",
            )
            ret_entry = {
                "milestone": "M11",
                "function": (
                    "examples/restoration-of-grado/m11/verify_m11_slice.py::check_m11_emulator_perf_and_save "
                    "(primary profile; include_backup_profiles=False because contingency_required=False)"
                ),
                "patched_rom_sha256": patched_rom_sha256,
                "passed": True,
                "elapsed_seconds": round(time.monotonic() - t0, 3),
                "assertions": {
                    "dense_scene_chapters_verified": sorted(tp["dense_scene_perf"].keys()),
                    "live_target_rom_skip_safe": tp["live_target_rom_skip_safe"],
                    "include_backup_profiles": False,
                },
            }
            return tp, ret_entry

        workers = min(4, max(1, os.cpu_count() or 2))
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            fut_m1 = pool.submit(_exec_m1_ch02_emulator_and_provider)
            fut_m2 = pool.submit(_exec_m2_emulator_and_provider)
            fut_m3 = pool.submit(_exec_m3_emulator)
            fut_m4 = pool.submit(_exec_m4_emulator)
            fut_m5 = pool.submit(_exec_m5_emulator)
            fut_m6 = pool.submit(_exec_m6_emulator)
            fut_m7 = pool.submit(_exec_m7_rom_symbols)
            fut_m8 = pool.submit(_exec_m8_emulator)
            fut_m9 = pool.submit(_exec_m9_emulator)
            fut_m10 = pool.submit(_exec_m10_optional_gaidens_and_profiles)
            fut_m11 = pool.submit(_exec_m11_perf_and_skip_safe)

            test_perf, m11_retained = fut_m11.result()
            executed_retained_regressions: dict[str, Any] = {
                "m1_ch00_ch02_progression_prep_choices_retire_suspend_seize": fut_m1.result(),
                "m2_ch01_ch04_titles_banner_escape_and_provider_binding": fut_m2.result(),
                "m3_ch06_ch08_skip_held_a_cancel_and_choices": fut_m3.result(),
                "m4_ch09_ch12_medical_truth_ration_and_summons": fut_m4.result(),
                "m5_ch13_equipability_and_ch15_dual_choice": fut_m5.result(),
                "m6_ch17_ch18_suspend_choice_chfinal_credits": fut_m6.result(),
                "m7_linked_elf_support_and_ending_bindings": fut_m7.result(),
                "m8_endings_reopen_exiled_and_trilingual": fut_m8.result(),
                "m9_difficulty_shops_nogrind_and_promotions": fut_m9.result(),
                "m10_optional_gaiden_transitions_and_profiles": fut_m10.result(),
                "m11_dense_scene_perf_skip_safe_and_sram": m11_retained,
            }

        _validate_executed_retained_regressions(
            executed_retained_regressions,
            expected_rom_sha256=patched_rom_sha256,
            context="M12 patched-ROM regression",
        )

    # ------------------------------------------------------------------
    # Stage 6: Cross-validate zero regressions across Grado M8-M11 host chain
    #          (executed checks only — zero file-existence counting!)
    # ------------------------------------------------------------------
    milestone_chain: dict[str, Any] = {}
    if include_milestone_chain:
        lqa = m11.check_m11_i18n_lqa(repo_root)
        if lqa.get("status") != "ok" or not lqa.get("ai_lqa_acceptance", {}).get("is_current"):
            raise M12VerificationError(f"M11 TEST-I18N-LQA acceptance not current/ok: {lqa}")
        glyphs = m11.check_m11_cjk_glyphs(repo_root)
        m11_nat = m11.check_m11_native(repo_root)
        m10_assets = m10.check_m10_integrated_assets_and_catalog(repo_root)
        m9_econ = m9.check_m9_economy_and_anchors(repo_root)
        m8_nat = m8.check_native(repo_root)

        milestone_chain = {
            "m11_lqa": {
                "strings_audited": lqa["automated_lqa_checks"]["localized_strings_checked"],
                "open_s1_defects": lqa["ai_lqa_acceptance"]["open_s1_defects"],
                "open_s2_defects": lqa["ai_lqa_acceptance"]["open_s2_defects"],
                "ai_lqa_status": lqa["ai_lqa_acceptance"]["status"],
            },
            "m11_cjk_glyphs": {
                "missing_glyphs": glyphs["missing_glyphs"],
                "native_render_probes": glyphs["native_render_probe"]["probed_records"],
                "max_measured_px": glyphs["native_render_probe"]["max_measured_px"],
            },
            "m11_native_beta_qa": {
                "skip_safe_chapters": m11_nat["skip_safe"]["chapters_verified"],
                "choice_locks": m11_nat["skip_safe"]["irreversible_choice_locks_verified"],
                "save_compat_checks": m11_nat["save_compat"]["checks_passed"],
                "adversarial_mandatory_chapters": m11_nat["softlock_and_difficulty"]["adversarial_mandatory_chapters_cleared"],
                "ai_transitions": m11_nat["ai_switch"]["transitions_verified"],
                "map_changes_verified": m11_nat["map_changes"]["entries_verified"],
            },
            "m10_integrated_assets": {
                "chapter_maps": m10_assets["chapter_maps_verified"],
                "authored_portraits": m10_assets["authored_portraits_verified"],
                "support_chains": m10_assets["support_chains_reciprocal"],
                "ending_scenes": m10_assets["ending_scenes_total"],
            },
            "m9_economy_anchors": {
                "status": m9_econ["status"],
                "chapters_audited": m9_econ["chapters_audited"],
                "shops_audited": m9_econ["shops_audited"],
                "playable_roster_joined": m9_econ["playable_roster_joined"],
                "tradeoff_families_audited": m9_econ["tradeoff_families_audited"],
            },
            "m8_statespace": {
                "national_combinations_verified": m8_nat["national_combinations_verified"],
                "overlay_domains_verified": m8_nat["overlay_domains_verified"],
            },
        }

    return {
        "status": "ok",
        "contract": "TEST-REGRESSION-SUITE",
        "contracts": ["TEST-REGRESSION-SUITE", "TEST-PERF"],
        "release_qualification_status": RC_RELEASE_QUALIFICATION_STATUS,
        "patched_rom_sha256": patched_rom_sha256,
        "bps_patch_size_bytes": len(bps_bytes),
        "test_perf": test_perf,
        "executed_retained_regressions": executed_retained_regressions,
        "patched_rom_emulator_regression": {
            "ch00_trilingual": ch00_trilingual,
            "mid_campaign": mid_campaign,
            "ch18_to_ch18x_choice": {
                "chapter_after": c18["gplayst+0x0e"],
                "gold_after": c18["gplayst+0x08"],
                "direction": "CENTRAL",
            },
            "four_directions_chfinal_endings": four_directions,
            "live_sram_save_compat": sram_compat,
            "test_perf_rom_sha256": test_perf["rom_sha256"],
        },
        "m0b_to_m11_qualification_chain": milestone_chain,
        "beta_manual_criteria_status": BETA_MANUAL_CRITERIA_STATUS,
    }


def verify_m12_cross_check_rom_hashes(
    reproducible_build: Mapping[str, Any],
    copyright_packaging: Mapping[str, Any],
    rom_space_and_save_compat: Mapping[str, Any],
    regression_suite: Mapping[str, Any],
) -> dict[str, Any]:
    """Bind packaging, capacity, and regression primary ROM SHA-256 digests to the
    reproducible build result so check-all fails closed if the packaged/tested ROM
    diverges from the reproducible outputs (including under --two-fresh-roots)."""

    def _require_sha256(value: Any, label: str) -> str:
        if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise M12VerificationError(f"check-all ROM hash binding: invalid or missing {label}: {value!r}")
        return value

    repro_a = _require_sha256(reproducible_build.get("rom_a_sha256"), "reproducible_build.rom_a_sha256")
    repro_b = _require_sha256(reproducible_build.get("rom_b_sha256"), "reproducible_build.rom_b_sha256")
    if repro_a != repro_b:
        raise M12VerificationError(
            f"check-all ROM hash binding: reproducible_build.rom_a_sha256={repro_a} != rom_b_sha256={repro_b}"
        )

    for pt_key in ("pt_load_binding_a", "pt_load_binding_b"):
        pt = reproducible_build.get(pt_key)
        if pt is not None:
            pt_sha = _require_sha256(pt.get("rom_sha256"), f"reproducible_build.{pt_key}.rom_sha256")
            if pt_sha != repro_a:
                raise M12VerificationError(
                    f"check-all ROM hash binding: reproducible_build.{pt_key}.rom_sha256={pt_sha} != {repro_a}"
                )

    syn_pkg = copyright_packaging.get("synthetic_base_package")
    pkg_sha = _require_sha256(
        syn_pkg.get("target_rom_sha256") if isinstance(syn_pkg, Mapping) else None,
        "copyright_packaging.synthetic_base_package.target_rom_sha256",
    )

    primary_cap = rom_space_and_save_compat.get("primary")
    cap_sha = _require_sha256(
        primary_cap.get("rom_sha256") if isinstance(primary_cap, Mapping) else None,
        "rom_space_and_save_compat.primary.rom_sha256",
    )
    if isinstance(primary_cap, Mapping) and primary_cap.get("pt_load_binding") is not None:
        cap_pt_sha = _require_sha256(
            primary_cap["pt_load_binding"].get("rom_sha256"),
            "rom_space_and_save_compat.primary.pt_load_binding.rom_sha256",
        )
        if cap_pt_sha != cap_sha:
            raise M12VerificationError(
                f"check-all ROM hash binding: rom_space_and_save_compat.primary.pt_load_binding.rom_sha256="
                f"{cap_pt_sha} != {cap_sha}"
            )

    reg_sha = _require_sha256(
        regression_suite.get("patched_rom_sha256"),
        "regression_suite.patched_rom_sha256",
    )

    mismatches: list[str] = []
    for label, actual in (
        ("copyright_packaging", pkg_sha),
        ("rom_space_and_save_compat.primary", cap_sha),
        ("regression_suite", reg_sha),
    ):
        if actual != repro_a:
            mismatches.append(f"{label}={actual} != reproducible_build={repro_a}")

    real_base_pkg = copyright_packaging.get("real_fe8u_base_package")
    if isinstance(real_base_pkg, Mapping) and real_base_pkg.get("tested"):
        real_pkg_sha = _require_sha256(
            real_base_pkg.get("target_rom_sha256"),
            "copyright_packaging.real_fe8u_base_package.target_rom_sha256",
        )
        if real_pkg_sha != repro_a:
            mismatches.append(
                f"copyright_packaging.real_fe8u_base_package={real_pkg_sha} != reproducible_build={repro_a}"
            )

    if mismatches:
        raise M12VerificationError(
            "check-all ROM hash mismatch against reproducible build output: " + "; ".join(mismatches)
        )

    test_perf_sha = _validate_m12_test_perf_evidence(
        regression_suite.get("test_perf"),
        expected_rom_sha256=repro_a,
        context="check-all TEST-PERF binding",
    )
    retained_count = _validate_executed_retained_regressions(
        regression_suite.get("executed_retained_regressions"),
        expected_rom_sha256=repro_a,
        context="check-all retained-regression binding",
    )

    return {
        "bound_rom_sha256": repro_a,
        "reproducible_build_rom_a_sha256": repro_a,
        "reproducible_build_rom_b_sha256": repro_b,
        "copyright_packaging_target_rom_sha256": pkg_sha,
        "rom_space_and_save_compat_primary_rom_sha256": cap_sha,
        "regression_suite_patched_rom_sha256": reg_sha,
        "regression_suite_test_perf_rom_sha256": test_perf_sha,
        "executed_retained_regressions_bound": retained_count,
        "all_equal": True,
    }


def check_m12_all(
    repo_root: Path = REPO_ROOT,
    *,
    two_fresh_roots: bool = False,
    explicit_base_rom: Path | None = None,
    jobs: int | None = None,
    primary_rom: Path | None = None,
    primary_elf: Path | None = None,
    reference_rom: Path | None = None,
    reference_elf: Path | None = None,
) -> dict[str, Any]:
    """Run all M12 RC qualification checks, bind every primary ROM SHA-256 to the
    reproducible build output, and grant rc_qualified=True ONLY when a real clean
    FE8U rev-0 patch roundtrip succeeded (never on synthetic-only host runs)."""
    if explicit_base_rom is not None:
        # Fail fast with a sanitized error before spending minutes rebuilding ROMs.
        _load_explicit_real_fe8u_base(explicit_base_rom)

    repro = check_m12_reproducible_build(
        repo_root,
        rom_a=None if two_fresh_roots else primary_rom,
        elf_a=None if two_fresh_roots else primary_elf,
        rebuild_second_root=not two_fresh_roots,
        rebuild_two_fresh_roots=two_fresh_roots,
        jobs=jobs,
    )
    repro_neg = check_m12_reproducible_build_negative_controls(
        repo_root,
        primary_rom=primary_rom,
        primary_elf=primary_elf,
    )
    packaging = check_m12_patch_packaging_and_copyright(
        repo_root,
        primary_rom=primary_rom,
        primary_elf=primary_elf,
        explicit_base_rom=explicit_base_rom,
    )
    space_save = check_m12_rom_space_and_save_compat(
        repo_root,
        primary_rom=primary_rom,
        primary_elf=primary_elf,
        reference_rom=reference_rom,
        reference_elf=reference_elf,
    )
    regression = check_m12_regression_suite(
        repo_root,
        primary_rom=primary_rom,
        primary_elf=primary_elf,
        reference_rom=reference_rom,
        reference_elf=reference_elf,
    )
    rom_hash_binding = verify_m12_cross_check_rom_hashes(
        repro, packaging, space_save, regression
    )

    real_fe8u = packaging.get("real_fe8u_base_package")
    real_fe8u_tested = isinstance(real_fe8u, Mapping) and real_fe8u.get("tested") is True
    real_fe8u_ok = (
        real_fe8u_tested
        and real_fe8u.get("status") == "ok"
        and real_fe8u.get("target_roundtrip_exact", True) is True
    )
    automated_rc_checks_passed = bool(real_fe8u_ok)
    # Physical GBA/flashcart and subjective human visual/audio/UX criteria are
    # non-agent-verifiable and remain open until accepted owner-recorded
    # handoff evidence exists for this exact target ROM SHA-256.
    manual_criteria_verified = False
    hold_reasons: list[str] = []
    if not real_fe8u_ok:
        hold_reasons.append(
            "missing_clean_fe8u_base_rom"
            if not real_fe8u_tested
            else "real_fe8u_base_roundtrip_not_ok"
        )
    if not manual_criteria_verified:
        hold_reasons.append("open_manual_hardware_and_av_ux_criteria")

    rc_qualified = bool(automated_rc_checks_passed and manual_criteria_verified)
    if not real_fe8u_ok:
        overall_status = "pending_real_fe8u_base"
        release_qual_status = RC_PENDING_REAL_BASE_STATUS
    elif not manual_criteria_verified:
        overall_status = "pending_manual_hardware_av_ux"
        release_qual_status = RC_RELEASE_QUALIFICATION_STATUS
    else:
        overall_status = "rc_qualified"
        release_qual_status = RC_RELEASE_QUALIFICATION_STATUS

    syn_pkg = packaging.get("synthetic_base_package")
    synthetic_ci_control = {
        "passed": True,
        "target_rom_sha256": rom_hash_binding["copyright_packaging_target_rom_sha256"],
        "roundtrip_byte_exact": bool(
            isinstance(syn_pkg, Mapping) and syn_pkg.get("roundtrip_byte_exact", True)
        ),
    }

    return {
        "status": overall_status,
        "rc_qualified": rc_qualified,
        "automated_rc_checks_passed": automated_rc_checks_passed,
        "manual_criteria_verified": manual_criteria_verified,
        "hold_reasons": hold_reasons,
        "release_qualification_status": release_qual_status,
        "synthetic_ci_control": synthetic_ci_control,
        "rom_hash_binding": rom_hash_binding,
        "reproducible_build": repro,
        "reproducible_negative_controls": repro_neg,
        "copyright_packaging": packaging,
        "rom_space_and_save_compat": space_save,
        "regression_suite": regression,
        "beta_manual_criteria_status": BETA_MANUAL_CRITERIA_STATUS,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M12 (#340) RC Packaging & Regression Verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_repro = sub.add_parser("check-repro", help="Verify byte-exact reproducible primary 32 MiB build & PT_LOAD binding")
    p_repro.add_argument("--two-fresh-roots", action="store_true", help="Build into two brand-new MODERN_BUILD_ROOT dirs")
    p_repro.add_argument("--jobs", type=int, default=None)

    p_pkg = sub.add_parser("check-packaging", help="Run TEST-COPYRIGHT-PACKAGING + BPS roundtrip + all negative controls")
    p_pkg.add_argument("--base-rom", type=Path, default=None, help="Explicit local legal FE8U rev-0 base ROM (validated fail-closed; never logged)")
    p_pkg.add_argument("--primary-rom", type=Path, default=None, help="Override path to built primary ROM")
    p_pkg.add_argument("--primary-elf", type=Path, default=None, help="Override path to built primary ELF")
    p_pkg.add_argument(
        "--skip-live-boot",
        action="store_true",
        help="Explicitly skip live libmGBA boot verification of the patched ROM",
    )

    sub.add_parser("check-space-save", help="Run TEST-ROM-SPACE + TEST-SAVE-COMPAT (ELF/PT_LOAD + live patched-ROM SRAM)")
    sub.add_parser("check-regression", help="Run TEST-REGRESSION-SUITE on patched primary ROM + M0B-M11 chain")

    p_all = sub.add_parser("check-all", help="Run all M12 RC packaging and regression checks")
    p_all.add_argument("--two-fresh-roots", action="store_true")
    p_all.add_argument("--base-rom", type=Path, default=None, help="Explicit local legal FE8U rev-0 base ROM (validated fail-closed; never logged)")
    p_all.add_argument("--jobs", type=int, default=None)
    p_all.add_argument(
        "--allow-pending-holds",
        "--allow-pending-real-base",
        dest="allow_pending_holds",
        action="store_true",
        help="Return exit code 0 when automated checks pass while non-automated holds remain open (still reports rc_qualified=false)",
    )

    args = parser.parse_args(argv)
    exit_code = 0
    try:
        if args.cmd == "check-repro":
            out = {
                "reproducible_build": check_m12_reproducible_build(
                    REPO_ROOT,
                    rebuild_second_root=not args.two_fresh_roots,
                    rebuild_two_fresh_roots=args.two_fresh_roots,
                    jobs=args.jobs,
                ),
                "negative_controls": check_m12_reproducible_build_negative_controls(REPO_ROOT),
            }
        elif args.cmd == "check-packaging":
            out = check_m12_patch_packaging_and_copyright(
                REPO_ROOT,
                primary_rom=args.primary_rom,
                primary_elf=args.primary_elf,
                explicit_base_rom=args.base_rom,
                boot_patched_rom=not args.skip_live_boot,
            )
        elif args.cmd == "check-space-save":
            out = check_m12_rom_space_and_save_compat(REPO_ROOT)
        elif args.cmd == "check-regression":
            out = check_m12_regression_suite(REPO_ROOT)
        else:
            out = check_m12_all(
                REPO_ROOT,
                two_fresh_roots=args.two_fresh_roots,
                explicit_base_rom=args.base_rom,
                jobs=args.jobs,
            )
            if not out.get("rc_qualified"):
                manual_only_hold = (
                    args.allow_pending_holds
                    and out.get("automated_rc_checks_passed") is True
                    and out.get("status") == "pending_manual_hardware_av_ux"
                )
                if not manual_only_hold:
                    exit_code = 2
    except M12VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(out, indent=2, ensure_ascii=False))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
