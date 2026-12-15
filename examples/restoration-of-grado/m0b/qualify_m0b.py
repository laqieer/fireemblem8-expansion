#!/usr/bin/env python3
"""M0B qualification verifier for Restoration of Grado (#328 / TC-GRADO-M0B-001).

Exercises all five authoritative M0B contracts over real project inputs, linked
32 MiB ARM7TDMI/Thumb AAPCS ELFs/ROMs, and deterministic negative controls:
  - TEST-TEXT-CJK-PREFLIGHT (four §2.3 release profiles + stop/go decision)
  - TEST-I18N-BUILD-PARITY  (non-locale gameplay/state/save parity across all 4 profiles)
  - TEST-TEXT-CJK-GLYPHS    (full-corpus FEHRR/FEBuilder glyph coverage + Huffman round-trip)
  - TEST-ROM-SPACE          (actual ROM/EWRAM/IWRAM/stack + unit/flag/world-map capacities)
  - TEST-SAVE-COMPAT        (Grado schema v1 epoch 256 across all 4 release profiles)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.localization.game_catalog.english_source import (
    encode_english_source_text,
    load_english_definitions,
)
from scripts.texttools.multilang_codec import DecodeStatus, build_catalog
from scripts.modernize.expansion_config import ConfigError, load_identity
from scripts.modernize.verify_rom_header import (
    ExpansionMetadataError,
    RomHeaderError,
    verify_rom_header,
)

ROM_32M_BYTES = 32 * 1024 * 1024
EWRAM_LIMIT_BYTES = 256 * 1024
IWRAM_LIMIT_BYTES = 32 * 1024
IWRAM_BASE = 0x03000000
# Exact linker bounds from linker/expansion.ld:14-23:
#   __iwram_top          = 0x03008000
#   __sp_irq             = __iwram_top - 0x060 = 0x03007FA0
#   __sp_usr             = __sp_irq - 0x1A0    = 0x03007E00
#   __iwram_static_limit = __sp_usr - 0x1000   = 0x03006E00
IWRAM_SP_IRQ = 0x03007FA0
IWRAM_SP_USR = 0x03007E00
MIN_IWRAM_STACK_HEADROOM_BYTES = 0x1000
# Explicit M1-M8 remaining content headroom reserve inside 32 MiB primary ROM
# (remaining 21 maps + 15 BG + 13 CG + remaining campaign/support/ending scripts).
M1_TO_M8_REMAINING_ROM_RESERVE_BYTES = 6 * 1024 * 1024

EXPECTED_RELEASE_PROFILES: Mapping[str, Mapping[str, Any]] = {
    "primary": {
        "enabled_locales": "en,ja,zh-Hans",
        "default_locale": "en",
        "enabled_locale_mask": 0x07,
        "rom_size": "32M",
        "rom_title": "GRADO RESTOR",
        "save_compat_epoch": "256",
        "cjk_locales": ("ja", "zh-Hans"),
    },
    "en-backup": {
        "enabled_locales": "en",
        "default_locale": "en",
        "enabled_locale_mask": 0x01,
        "rom_size": "32M",
        "rom_title": "GRADO RESTOR",
        "save_compat_epoch": "256",
        "cjk_locales": (),
    },
    "ja-backup": {
        "enabled_locales": "en,ja",
        "default_locale": "ja",
        "enabled_locale_mask": 0x03,
        "rom_size": "32M",
        "rom_title": "GRADO RESTOR",
        "save_compat_epoch": "256",
        "cjk_locales": ("ja",),
    },
    "zh-Hans-backup": {
        "enabled_locales": "en,zh-Hans",
        "default_locale": "zh-Hans",
        "enabled_locale_mask": 0x05,
        "rom_size": "32M",
        "rom_title": "GRADO RESTOR",
        "save_compat_epoch": "256",
        "cjk_locales": ("zh-Hans",),
    },
}

# Non-locale gameplay/state/save/world-map ELF symbols that must exist with
# identical byte sizes across all four §2.3 release profiles (TEST-I18N-BUILD-PARITY).
PARITY_DATA_SYMBOLS: tuple[str, ...] = (
    "gPlaySt",
    "gUnitArrayBlue",
    "gUnitArrayRed",
    "gUnitArrayGreen",
    "gBattleActor",
    "gBattleTarget",
    "gGMData",
    "gPermanentFlagBits",
    "gChapterFlagBits",
    "gGradoCompiledSaveCompatEpoch",
    "gGradoNarrativeCharacters",
)
PARITY_CODE_SYMBOLS: tuple[str, ...] = (
    "GradoState_ValidateCampaign",
    "GradoState_PreflightNativeSave",
    "GradoState_ApplyLoadRecovery",
    "GradoState_ResolveEnding",
    "GradoNarrative_ReferenceConsumers",
)
# Expected physical live EWRAM flag-buffer sizes verified directly on linked ELFs
# (backing the 25-byte / 200-bit saved permanent slice and 5-byte / 40-bit chapter slice).
REQUIRED_FLAG_BYTE_SIZES: Mapping[str, int] = {
    "gPermanentFlagBits": 32,  # u8[0x20] live EWRAM backing 25-byte / 200-bit saved permanent flags
    "gChapterFlagBits": 16,    # u8[0x10] live EWRAM backing 5-byte / 40-bit saved chapter flags
}


class M0bQualificationError(ValueError):
    """Raised when any Restoration of Grado M0B contract check fails."""


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise M0bQualificationError(f"cannot load module from {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_profiles(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Verify all 4 §2.3 release profiles, preserved reference, default isolation, and negative controls."""
    repo_root = repo_root.resolve()
    config_mk = repo_root / "config.mk"
    clean_env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in {
            "MAKEFLAGS",
            "MFLAGS",
            "MAKELEVEL",
            "MAKEOVERRIDES",
            "FE8_PROJECT",
            "FE8_PROJECT_PROFILE",
        }
    }
    report: dict[str, Any] = {"profiles": {}, "negative_controls": {}}

    # 1. Default unselected framework must remain unchanged (empty project settings, epoch 2).
    unselected = load_identity(
        config_mk, config_preset="release", abi="aapcs", rom_size="16M", repo_root=repo_root
    )
    if unselected.project != "default" or unselected.save_compat_epoch != 2:
        raise M0bQualificationError(
            f"default unselected config drifted: project={unselected.project} epoch={unselected.save_compat_epoch}"
        )
    report["default_unselected"] = {
        "project": unselected.project,
        "profile": unselected.project_profile,
        "save_compat_epoch": unselected.save_compat_epoch,
        "enabled_locales": list(unselected.enabled_locales),
    }

    # 2. All four §2.3 release profiles.
    for prof, expected in EXPECTED_RELEASE_PROFILES.items():
        proc = subprocess.run(
            [
                "make",
                "--no-print-directory",
                "-s",
                "-f",
                "project_selection.mk",
                "project-selection-config",
                "FE8_PROJECT=restoration-of-grado",
                f"FE8_PROJECT_PROFILE={prof}",
            ],
            cwd=repo_root,
            env=clean_env,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise M0bQualificationError(
                f"profile {prof} project-selection-config failed: {proc.stderr.strip()}"
            )
        sel = json.loads(proc.stdout)
        settings = sel["settings"]
        for key, exp_val in (
            ("MODERN_ROM_SIZE", expected["rom_size"]),
            ("EXPANSION_ROM_TITLE", expected["rom_title"]),
            ("EXPANSION_ENABLED_LOCALES", expected["enabled_locales"]),
            ("EXPANSION_DEFAULT_LOCALE", expected["default_locale"]),
            ("EXPANSION_SAVE_COMPAT_EPOCH", expected["save_compat_epoch"]),
        ):
            if settings.get(key) != exp_val:
                raise M0bQualificationError(
                    f"profile {prof}: {key}={settings.get(key)!r} != expected {exp_val!r}"
                )
        if sel.get("asset_manifest") != "examples/restoration-of-grado/assets/manifest.json":
            raise M0bQualificationError(
                f"profile {prof}: unexpected asset_manifest {sel.get('asset_manifest')!r}"
            )
        ident = load_identity(
            config_mk,
            config_preset="release",
            abi="aapcs",
            rom_size=None,
            repo_root=repo_root,
            project="restoration-of-grado",
            project_profile=prof,
        )
        if ident.rom_size_bytes != ROM_32M_BYTES:
            raise M0bQualificationError(f"profile {prof}: rom_size_bytes={ident.rom_size_bytes} != 32M")
        if ident.save_compat_epoch != 256:
            raise M0bQualificationError(f"profile {prof}: epoch={ident.save_compat_epoch} != 256")
        if ident.enabled_locale_mask != expected["enabled_locale_mask"]:
            raise M0bQualificationError(
                f"profile {prof}: locale_mask=0x{ident.enabled_locale_mask:X} != 0x{expected['enabled_locale_mask']:X}"
            )
        report["profiles"][prof] = {
            "rom_size_bytes": ident.rom_size_bytes,
            "rom_title": ident.rom_title,
            "save_compat_epoch": ident.save_compat_epoch,
            "enabled_locales": list(ident.enabled_locales),
            "default_locale": ident.default_locale,
            "enabled_locale_mask": ident.enabled_locale_mask,
            "config_fingerprint": ident.config_fingerprint,
            "asset_manifest": sel["asset_manifest"],
        }

    # 3. Negative control: contradicting required profile override must fail closed.
    try:
        load_identity(
            config_mk,
            config_preset="release",
            abi="aapcs",
            rom_size="16M",
            repo_root=repo_root,
            project="restoration-of-grado",
            project_profile="primary",
        )
    except ConfigError as err:
        report["negative_controls"]["contradicting_rom_size_override"] = str(err)
    else:
        raise M0bQualificationError(
            "negative control failed: 16M override on 32M primary profile was not rejected"
        )

    try:
        load_identity(
            config_mk,
            config_preset="release",
            abi="aapcs",
            rom_size=None,
            save_compat_epoch="2",
            repo_root=repo_root,
            project="restoration-of-grado",
            project_profile="primary",
        )
    except ConfigError as err:
        report["negative_controls"]["contradicting_epoch_override"] = str(err)
    else:
        raise M0bQualificationError(
            "negative control failed: epoch=2 override on epoch=256 primary profile was not rejected"
        )

    return report


def check_corpus_and_glyphs(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Verify #326 full-corpus CJK fonts, #316/#328 narrative bindings, portrait upgrades, and Huffman round-trip."""
    repo_root = repo_root.resolve()
    font_mod = _load_module(
        "grado_fonts_m0b",
        repo_root / "examples/restoration-of-grado/fonts/build_grado_fonts.py",
    )
    font_report = font_mod.check_grado_fonts(repo_root)

    text_dir = repo_root / "examples/restoration-of-grado/text"
    adapter = _load_module("grado_adapter_m0b", text_dir / "adapter.py")
    binding_report = adapter.validate_grado_bindings(text_dir, repo_root=repo_root)
    release_providers = adapter.check_grado_release_providers(text_dir, repo_root=repo_root)
    bindings = binding_report["bindings"]

    # Confirm #325 authored-original portraits are bound (not provisional stand-ins).
    expected_originals = {
        "NPC-CH02-INGRID": (108, "FID_GradoIngrid"),
        "CHAR-ODO": (110, "FID_GradoOdo"),
        "CHAR-PERRIN": (112, "FID_GradoPerrin"),
        "CHAR-RODERICH": (113, "FID_GradoRoderich"),
    }
    for sp_id, (exp_pid, exp_fid) in expected_originals.items():
        sp = bindings["speakers"].get(sp_id)
        if (
            not isinstance(sp, dict)
            or sp.get("portrait_status") != "authored-original"
            or sp.get("portrait_id") != exp_pid
            or sp.get("fid_token") != exp_fid
        ):
            raise M0bQualificationError(
                f"speaker {sp_id} not bound to #325 authored-original portrait ({exp_pid}/{exp_fid}): {sp!r}"
            )

    if bindings["design_source"].get("lqa_status") not in ("ai-lqa-accepted", "human-lqa-accepted"):
        raise M0bQualificationError(
            f"unexpected design_source.lqa_status={bindings['design_source'].get('lqa_status')!r}"
        )

    # Confirm 100% glyph coverage of Grado ja/zh-Hans catalogs against real graphics/fonts/grado/*
    # and lossless Huffman encode/decode round-trip across all three locales (en, ja, zh-Hans).
    grado_font_dir = repo_root / "graphics/fonts/grado"
    font_codepoints: dict[str, dict[str, set[int]]] = {}
    for loc in ("ja", "zh-Hans"):
        font_codepoints[loc] = {}
        for style in ("system", "talk"):
            raw_cp = (grado_font_dir / f"{loc}.{style}.codepoints.u32le").read_bytes()
            font_codepoints[loc][style] = set(struct.unpack(f"<{len(raw_cp) // 4}I", raw_cp))

    rend_by_seg = {seg["segment_id"]: seg["renderer"] for seg in bindings["segments"]}
    defs = load_english_definitions(text_dir / "textdefs.txt")
    huffman_stats: dict[str, dict[str, int]] = {}
    locale_lqa_statuses: dict[str, str] = {}
    for loc in ("en", "ja", "zh-Hans"):
        cat = json.loads((text_dir / f"catalog.{loc}.json").read_text(encoding="utf-8"))
        cat_lqa = cat.get("lqa_status")
        if cat_lqa not in ("ai-lqa-accepted", "human-lqa-accepted"):
            raise M0bQualificationError(
                f"catalog.{loc}.json has unaccepted lqa_status={cat_lqa!r} "
                "(expected 'ai-lqa-accepted' or 'human-lqa-accepted')"
            )
        locale_lqa_statuses[loc] = cat_lqa
        encoded_streams: list[bytes] = []
        for seg_id, text in sorted(cat["strings"].items()):
            if loc in ("ja", "zh-Hans"):
                plain = re.sub(r"\[[^\[\]\r\n]+\]", "", text)
                rend = rend_by_seg[seg_id]
                req_styles = (
                    ("system", "talk")
                    if rend == "box_dialogue_192"
                    else (("system",) if rend in ("character_name_40", "system_default_240") else ("talk",))
                )
                for st in req_styles:
                    for ch in plain:
                        cp = ord(ch)
                        if cp >= 0x80 and cp not in font_codepoints[loc][st]:
                            raise M0bQualificationError(
                                f"{loc} {seg_id} ({rend}/{st}): missing U+{cp:04X} ({ch}) in graphics/fonts/grado"
                            )
            encoded = encode_english_source_text(
                text,
                defs,
                source_name=f"{loc}:{seg_id}",
            )
            encoded_streams.append(encoded)
        huff_cat = build_catalog(tuple(encoded_streams), suffix_share=True, bit_framed=True)
        for idx, expected_raw in enumerate(encoded_streams):
            decoded = huff_cat.decode_entry(idx)
            if decoded != expected_raw:
                raise M0bQualificationError(
                    f"{loc} entry {idx}: Huffman round-trip mismatch "
                    f"(expected {len(expected_raw)} B, decoded {len(decoded)} B)"
                )
        huffman_stats[loc] = {
            "segments": len(encoded_streams),
            "raw_bytes": sum(len(s) for s in encoded_streams),
            "compressed_bytes": len(huff_cat.compressed_blob),
            "huffman_table_bytes": len(huff_cat.nodes) * 4,
        }

    return {
        "grado_fonts": font_report,
        "segment_count": len(bindings["segments"]),
        "release_providers": release_providers,
        "authored_original_portraits": sorted(expected_originals.keys()),
        "lqa_status": bindings["design_source"]["lqa_status"],
        "locale_lqa_statuses": locale_lqa_statuses,
        "huffman_roundtrip": huffman_stats,
    }


def measure_full_corpus_message_storage(design_repo: Path) -> dict[str, dict[str, int]]:
    """Measure exact Huffman-compressed full-corpus manuscript storage per locale from Restoration_of_Grado-Design."""
    scripts_root = design_repo.resolve() / "docs/05_scripts"
    if not scripts_root.is_dir():
        raise M0bQualificationError(
            f"design repository missing docs/05_scripts directory: {scripts_root}"
        )
    locale_roots: dict[str, tuple[Path, ...]] = {
        "en": (scripts_root / "locales/en",),
        "ja": (scripts_root / "locales/ja",),
        "zh-Hans": (
            scripts_root / "chapters",
            scripts_root / "supports",
            scripts_root / "ENDING_SCRIPTS.md",
            scripts_root / "locales/EARLY_UI_TEXT.md",
        ),
    }
    measured: dict[str, dict[str, int]] = {}
    for loc, roots in locale_roots.items():
        files: list[Path] = []
        for rd in roots:
            if rd.is_file():
                files.append(rd)
            elif rd.is_dir():
                files.extend(sorted(rd.rglob("*.md")))
        if not files:
            raise M0bQualificationError(f"no authoritative {loc} manuscript files under {scripts_root}")
        entries: list[bytes] = []
        for fpath in files:
            for line in fpath.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if (
                    not stripped
                    or stripped.startswith("#")
                    or stripped.startswith(">")
                    or stripped.startswith("---")
                    or stripped.startswith("```")
                ):
                    continue
                entries.append(stripped.encode("utf-8") + b"\x00")
        huff = build_catalog(tuple(entries), suffix_share=True, bit_framed=True)
        raw_bytes = sum(len(e) for e in entries)
        compressed_bytes = len(huff.compressed_blob)
        huffman_table_bytes = len(huff.nodes) * 4
        pointer_table_bytes = len(entries) * 4
        measured[loc] = {
            "files": len(files),
            "entries": len(entries),
            "raw_bytes": raw_bytes,
            "compressed_bytes": compressed_bytes,
            "huffman_table_bytes": huffman_table_bytes,
            "pointer_table_bytes": pointer_table_bytes,
            "total_storage_bytes": compressed_bytes + huffman_table_bytes + pointer_table_bytes,
        }
    return measured


def _read_elf_sections(elf_path: Path, readelf: str) -> list[dict[str, Any]]:
    proc = subprocess.run(
        [readelf, "-S", "-W", str(elf_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    sections: list[dict[str, Any]] = []
    sec_re = re.compile(
        r"^\s*\[\s*\d+\]\s+(\S+)\s+(\S+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+([0-9a-fA-F]+)\s+\S+\s+(\S*)"
    )
    for line in proc.stdout.splitlines():
        m = sec_re.match(line)
        if not m:
            continue
        sections.append({
            "name": m.group(1),
            "type": m.group(2),
            "addr": int(m.group(3), 16),
            "offset": int(m.group(4), 16),
            "size": int(m.group(5), 16),
            "flags": m.group(6),
        })
    return sections


def _read_elf_symbols(elf_path: Path, nm: str) -> dict[str, tuple[int, int]]:
    proc = subprocess.run(
        [nm, "-S", "--size-sort", str(elf_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    syms: dict[str, tuple[int, int]] = {}
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) == 4:
            syms[parts[3]] = (int(parts[0], 16), int(parts[1], 16))
        elif len(parts) == 3 and parts[2] not in syms:
            syms[parts[2]] = (int(parts[0], 16), 0)
    return syms


def check_built_roms(
    build_root: Path,
    *,
    repo_root: Path = REPO_ROOT,
    profiles: Sequence[str] = tuple(EXPECTED_RELEASE_PROFILES.keys()),
    config: str = "release",
    design_repo: Path | None = None,
) -> dict[str, Any]:
    """Verify ROM/ELF identity, metadata, save epoch, Grado text, budgets, and 4-profile parity."""
    import tempfile

    readelf = shutil.which("arm-none-eabi-readelf") or "arm-none-eabi-readelf"
    nm = shutil.which("arm-none-eabi-nm") or "arm-none-eabi-nm"
    objcopy = shutil.which("arm-none-eabi-objcopy") or "arm-none-eabi-objcopy"
    repo_root = repo_root.resolve()
    config_mk = repo_root / "config.mk"
    build_root = (repo_root / build_root) if not build_root.is_absolute() else build_root

    text_dir = repo_root / "examples/restoration-of-grado/text"
    adapter = _load_module("grado_adapter_m0b_roms", text_dir / "adapter.py")
    rel_info = adapter.check_grado_release_providers(text_dir, repo_root=repo_root)
    expected_msg_count = rel_info["release_target_count"]

    per_profile: dict[str, dict[str, Any]] = {}
    parity_ref: dict[str, int] | None = None

    for prof in profiles:
        expected = EXPECTED_RELEASE_PROFILES[prof]
        art_dir = build_root / "projects/restoration-of-grado" / prof / config / "aapcs"
        elf_path = art_dir / "fireemblem8.elf"
        rom_path = art_dir / "fireemblem8.gba"
        if not elf_path.is_file() or not rom_path.is_file():
            raise M0bQualificationError(
                f"missing linked artifacts for profile {prof}: {elf_path} / {rom_path}"
            )

        # 1. Validate GBA ROM header, checksum, and embedded ExpansionMetadata against
        #    this exact profile's expected identity (title, size, locales, default locale,
        #    config_fingerprint, preset, ABI).
        identity = load_identity(
            config_mk,
            config_preset=config,
            abi="aapcs",
            rom_size=None,
            project="restoration-of-grado",
            project_profile=prof,
            repo_root=repo_root,
        )
        expected_meta = identity.to_dict()
        # build_commit reflects the commit that built the ROM; keep all config/profile fields strict.
        expected_meta.pop("build_commit", None)
        try:
            hdr_info = verify_rom_header(
                rom_path,
                expected_size=ROM_32M_BYTES,
                expected_title=expected["rom_title"],
                expected_metadata=expected_meta,
            )
        except (RomHeaderError, ExpansionMetadataError) as error:
            raise M0bQualificationError(
                f"profile {prof}: ROM header/metadata verification failed: {error}"
            ) from error
        rom_bytes = rom_path.read_bytes()
        rom_size = len(rom_bytes)

        # 2. Cryptographically/bytewise bind the .gba ROM to the exact inspected .elf via objcopy.
        with tempfile.TemporaryDirectory(prefix=f"grado-m0b-elfbind-{prof}-") as td:
            elf_bin_path = Path(td) / "from_elf.bin"
            cp = subprocess.run(
                [
                    objcopy,
                    "--strip-debug",
                    "-O",
                    "binary",
                    "--gap-fill=0xff",
                    str(elf_path),
                    str(elf_bin_path),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            if cp.returncode != 0:
                raise M0bQualificationError(
                    f"profile {prof}: objcopy failed on {elf_path}: {cp.stderr}"
                )
            elf_bin = elf_bin_path.read_bytes()
            if len(elf_bin) > rom_size:
                raise M0bQualificationError(
                    f"profile {prof}: ELF binary image ({len(elf_bin)} B) exceeds ROM size ({rom_size} B)"
                )
            # modern_rom_header.py finalize stamps the GBA title/code/checksum
            # at 0xA0..0xBD after objcopy; verify_rom_header above already checked
            # that exact slice against the profile identity. Every other byte of
            # the ROM image must match the ELF binary verbatim.
            if (
                rom_bytes[:0xA0] != elf_bin[:0xA0]
                or rom_bytes[0xBE : len(elf_bin)] != elf_bin[0xBE:]
            ):
                raise M0bQualificationError(
                    f"profile {prof}: ROM bytes do not match ELF {elf_path} (stale or mismatched ROM/ELF pair)"
                )
            tail = rom_bytes[len(elf_bin) :]
            if tail and set(tail) - {0xFF, 0x00}:
                raise M0bQualificationError(
                    f"profile {prof}: ROM padding past ELF end contains unexpected non-pad bytes"
                )

        sections = _read_elf_sections(elf_path, readelf)
        syms = _read_elf_symbols(elf_path, nm)

        rom_end = 0x08000000
        ewram_end = 0x02000000
        iwram_end = IWRAM_BASE
        for sec in sections:
            if "A" not in sec["flags"] or sec["size"] == 0:
                continue
            start, end = sec["addr"], sec["addr"] + sec["size"]
            if 0x08000000 <= start < 0x0A000000:
                rom_end = max(rom_end, end)
            elif 0x02000000 <= start < 0x02040000:
                ewram_end = max(ewram_end, end)
            elif IWRAM_BASE <= start < IWRAM_BASE + IWRAM_LIMIT_BYTES:
                iwram_end = max(iwram_end, end)

        rom_used = rom_end - 0x08000000
        rom_free = ROM_32M_BYTES - rom_used
        ewram_used = ewram_end - 0x02000000
        iwram_used = iwram_end - IWRAM_BASE
        stack_headroom = IWRAM_SP_USR - iwram_end

        if rom_used > ROM_32M_BYTES:
            raise M0bQualificationError(f"profile {prof}: ROM used {rom_used} exceeds 32 MiB")
        if rom_free < M1_TO_M8_REMAINING_ROM_RESERVE_BYTES:
            raise M0bQualificationError(
                f"profile {prof}: ROM headroom {rom_free} B < required M1-M8 reserve "
                f"{M1_TO_M8_REMAINING_ROM_RESERVE_BYTES} B"
            )
        if ewram_used > EWRAM_LIMIT_BYTES:
            raise M0bQualificationError(f"profile {prof}: EWRAM used {ewram_used} exceeds 256 KiB")
        if stack_headroom < MIN_IWRAM_STACK_HEADROOM_BYTES:
            raise M0bQualificationError(
                f"profile {prof}: IWRAM user-stack headroom {stack_headroom} B < linker floor "
                f"{MIN_IWRAM_STACK_HEADROOM_BYTES} B (__sp_usr=0x{IWRAM_SP_USR:08X})"
            )

        # 3. Verify required non-locale gameplay/state/save/Grado-text symbols and parity across profiles.
        parity_sizes: dict[str, int] = {}
        for sname in PARITY_DATA_SYMBOLS:
            if sname not in syms or syms[sname][1] <= 0:
                raise M0bQualificationError(f"profile {prof}: missing data symbol {sname}")
            parity_sizes[sname] = syms[sname][1]
        for sname in PARITY_CODE_SYMBOLS:
            if sname not in syms:
                raise M0bQualificationError(f"profile {prof}: missing Grado code symbol {sname}")
        for fname, exp_bytes in REQUIRED_FLAG_BYTE_SIZES.items():
            if parity_sizes[fname] != exp_bytes:
                raise M0bQualificationError(
                    f"profile {prof}: {fname} size {parity_sizes[fname]} != {exp_bytes}"
                )

        # 4. Verify compiled save-compatibility epoch 256 directly from the linked ROM bytes.
        epoch_addr, epoch_size = syms["gGradoCompiledSaveCompatEpoch"]
        if epoch_size != 2 or not (0x08000000 <= epoch_addr < 0x08000000 + rom_size - 1):
            raise M0bQualificationError(
                f"profile {prof}: gGradoCompiledSaveCompatEpoch invalid location 0x{epoch_addr:08X} ({epoch_size} B)"
            )
        compiled_epoch = struct.unpack_from("<H", rom_bytes, epoch_addr - 0x08000000)[0]
        if compiled_epoch != int(expected["save_compat_epoch"]):
            raise M0bQualificationError(
                f"profile {prof}: compiled ROM save_compat_epoch={compiled_epoch} != {expected['save_compat_epoch']}"
            )

        # 5. Verify real Grado release text table count (vanilla + Grado narrative segments) is linked.
        if "gMsgTable" not in syms:
            raise M0bQualificationError(f"profile {prof}: missing gMsgTable symbol")
        msg_table_entries = syms["gMsgTable"][1] // 4
        if msg_table_entries != expected_msg_count:
            raise M0bQualificationError(
                f"profile {prof}: gMsgTable has {msg_table_entries} entries, expected "
                f"{expected_msg_count} (Grado release text provider not linked)"
            )

        if parity_ref is None:
            parity_ref = parity_sizes
        elif parity_sizes != parity_ref:
            raise M0bQualificationError(
                f"profile {prof}: non-locale symbol size parity drift vs {profiles[0]}: "
                f"{parity_sizes} != {parity_ref}"
            )

        # 6. Verify intentional locale font isolation:
        #    enabled locales require both System and Talk tables; disabled locales
        #    must NOT contain ANY matching locale font symbol (catching single-table leakage, 4925653518).
        ja_font_syms = sorted(s for s in syms if s.startswith("gLocalizedFontJa"))
        zh_font_syms = sorted(s for s in syms if s.startswith("gLocalizedFontZhHans"))
        has_ja_font = "gLocalizedFontJaSystemWidths" in syms and "gLocalizedFontJaTalkWidths" in syms
        has_zh_font = "gLocalizedFontZhHansSystemWidths" in syms and "gLocalizedFontZhHansTalkWidths" in syms
        if "ja" in expected["cjk_locales"]:
            if not has_ja_font:
                raise M0bQualificationError(
                    f"profile {prof}: missing required ja CJK font tables (found {ja_font_syms})"
                )
        elif ja_font_syms:
            raise M0bQualificationError(
                f"profile {prof}: leaked ja CJK font symbol(s) in disabled profile: {ja_font_syms}"
            )
        if "zh-Hans" in expected["cjk_locales"]:
            if not has_zh_font:
                raise M0bQualificationError(
                    f"profile {prof}: missing required zh-Hans CJK font tables (found {zh_font_syms})"
                )
        elif zh_font_syms:
            raise M0bQualificationError(
                f"profile {prof}: leaked zh-Hans CJK font symbol(s) in disabled profile: {zh_font_syms}"
            )

        per_profile[prof] = {
            "rom_size_bytes": rom_size,
            "rom_used_bytes": rom_used,
            "rom_free_bytes": rom_free,
            "rom_used_pct": round(rom_used * 100.0 / ROM_32M_BYTES, 2),
            "ewram_used_bytes": ewram_used,
            "ewram_free_bytes": EWRAM_LIMIT_BYTES - ewram_used,
            "iwram_used_bytes": iwram_used,
            "iwram_sp_usr": f"0x{IWRAM_SP_USR:08X}",
            "iwram_stack_headroom_bytes": stack_headroom,
            "compiled_save_compat_epoch": compiled_epoch,
            "msg_table_entries": msg_table_entries,
            "config_fingerprint": hdr_info["metadata"]["config_fingerprint"],
            "enabled_locale_mask": hdr_info["metadata"]["enabled_locale_mask"],
            "default_locale_id": hdr_info["metadata"]["default_locale_id"],
            "elf_rom_bound": True,
            "has_ja_cjk_font": has_ja_font,
            "has_zh_hans_cjk_font": has_zh_font,
            "parity_data_sizes": parity_sizes,
        }

    full_corpus_storage: dict[str, dict[str, int]] | None = None
    pending_deterministic: list[str] = []
    if design_repo is not None:
        full_corpus_storage = measure_full_corpus_message_storage(design_repo)
        for prof, pdata in per_profile.items():
            raw_enabled = EXPECTED_RELEASE_PROFILES[prof]["enabled_locales"]
            enabled = raw_enabled.split(",") if isinstance(raw_enabled, str) else list(raw_enabled)
            corpus_bytes = sum(full_corpus_storage[loc]["total_storage_bytes"] for loc in enabled)
            after_corpus_free = pdata["rom_free_bytes"] - corpus_bytes
            pdata["full_corpus_message_storage_bytes"] = corpus_bytes
            pdata["rom_free_after_full_corpus_bytes"] = after_corpus_free
            if after_corpus_free < M1_TO_M8_REMAINING_ROM_RESERVE_BYTES:
                raise M0bQualificationError(
                    f"profile {prof}: ROM headroom after full-corpus message storage "
                    f"({after_corpus_free} B) < required M1-M8 reserve "
                    f"{M1_TO_M8_REMAINING_ROM_RESERVE_BYTES} B"
                )
    else:
        pending_deterministic.append(
            "full-corpus campaign/support/ending message storage per profile "
            "(supply --design-repo <path> to measure all authoritative manuscripts per locale)"
        )

    return {
        "go_decision": "conditional-primary",
        "deterministic_checks_passed": not pending_deterministic,
        "full_corpus_storage_measured": full_corpus_storage is not None,
        "full_corpus_storage": full_corpus_storage,
        "pending_deterministic_criteria": pending_deterministic,
        "pending_manual_criteria": [
            "physical GBA/flashcart hardware boot and visual legibility verification (unexecuted on headless Linux host)"
        ],
        "contingency_required": False,
        "profiles": per_profile,
        "m1_to_m8_reserve_bytes": M1_TO_M8_REMAINING_ROM_RESERVE_BYTES,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M0B qualification verifier (#328).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-profiles", help="Verify all 4 §2.3 release profiles and negative controls.")
    sub.add_parser("check-corpus", help="Verify #326 CJK fonts, #325 portraits, and Huffman round-trip.")
    p_roms = sub.add_parser("check-roms", help="Verify ROM/RAM/stack budgets and 4-profile parity on linked ELFs.")
    p_roms.add_argument("--build-root", type=Path, required=True)
    p_roms.add_argument("--config", default="release")
    p_roms.add_argument("--design-repo", type=Path, default=None)
    p_all = sub.add_parser("check-all", help="Run profile, corpus, and linked-ROM M0B checks.")
    p_all.add_argument("--build-root", type=Path, default=None)
    p_all.add_argument("--config", default="release")
    p_all.add_argument("--design-repo", type=Path, default=None)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-profiles":
            out = check_profiles()
        elif args.cmd == "check-corpus":
            out = check_corpus_and_glyphs()
        elif args.cmd == "check-roms":
            out = check_built_roms(
                args.build_root, config=args.config, design_repo=args.design_repo
            )
        else:
            out = {
                "profiles": check_profiles(),
                "corpus": check_corpus_and_glyphs(),
            }
            if args.build_root is not None:
                out["roms"] = check_built_roms(
                    args.build_root, config=args.config, design_repo=args.design_repo
                )
    except M0bQualificationError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
