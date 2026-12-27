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
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.localization.game_catalog.build import (
    DEFAULT_AUTHORED_PATHS,
    DEFAULT_JA_INDEXED_PATH,
    DEFAULT_JA_RAW_PATH,
    DEFAULT_MAPPING_PATH,
    DEFAULT_ZH_INDEXED_PATH,
    DEFAULT_ZH_RAW_PATH,
    compose_game_catalog,
)
from scripts.localization.game_catalog.english_source import (
    encode_english_source_text,
    load_english_definitions,
)
from scripts.localization.game_locales.width_contract import load_width_metrics
from scripts.texttools import huffman as native_huffman
from scripts.texttools import textprocess as native_textprocess
from scripts.texttools.multilang_codec import DecodeStatus, build_catalog
from scripts.modernize.expansion_config import ConfigError, load_identity
from scripts.modernize.verify_rom_header import (
    ExpansionMetadataError,
    RomHeaderError,
    verify_rom_header,
)

ROM_32M_BYTES = 32 * 1024 * 1024
ROM_BASE = 0x08000000
FLOATING_ROM_LIMIT = 0x08C00000
LOCALE_BANK_BASE = 0x09000000
ROM_32M_END = ROM_BASE + ROM_32M_BYTES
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
# Per-destination ROM reserves (linker/expansion.ld:418 caps lower floating ROM at 0x08C00000;
# upper 16 MiB bank 0x09000000..0x0A000000 holds .locale_data and future 32M upper-bank payloads):
#   - Lower floating reserve (after native textprocess.py full-corpus EN): 128 KiB floor for M1-M8 code/events.
#   - Upper 32M bank reserve (after full-corpus localized catalogs): 6 MiB floor for remaining M1-M8 growth.
LOWER_FLOATING_CODE_RESERVE_BYTES = 128 * 1024
M1_TO_M8_REMAINING_ROM_RESERVE_BYTES = 6 * 1024 * 1024

# Exact production C emitter struct sizes (scripts/localization/game_catalog/c_emitter.py):
#   sizeof(struct GameLocalizationCatalogEntry)  = 20 B (data*, compressedSize, bitLength, maxDecodedBytes, 4x u8)
#   sizeof(struct GameLocalizationLocaleCatalog) = 44 B (11x u32/pointer fields)
#   sizeof(gGameLocalizationCatalogs)            = 24 B (6 locale catalog pointers)
#   gMsgTable entry                              =  4 B; gMsgHuffmanTableRoot = 4 B
GAME_LOCALIZATION_CATALOG_ENTRY_BYTES = 20
GAME_LOCALIZATION_LOCALE_CATALOG_BYTES = 44
GAME_LOCALIZATION_CATALOG_TABLE_BYTES = 24
LEGACY_MSG_POINTER_BYTES = 4
LEGACY_MSG_ROOT_BYTES = 4
UNIT_STRUCT_BYTES = 72
# Authoritative Restoration of Grado campaign capacity peaks from
# laqieer/Restoration_of_Grado-Design@7dbecc6c (verified directly from the
# Design checkout whenever --design-repo is supplied):
#   - playable_blue: 26 playable allies (CHARACTER_ROSTER_CLASS_AND_STATS.md §1)
#   - peak_chapter_red: 27 worst-case cumulative chapter enemies (CH12.md: 11 init + 16 reinforcements)
#   - peak_chapter_green: 6 worst-case simultaneous green NPCs (CH18X: 5; CH02: 3 + up to 2 flipped X3/X4; +1 ally scout margin)
#   - worldmap_nodes: 22 chapters (20 mainline + CH05X + CH18X)
#   - worldmap_paths: 21 linear/side-branch world-map path edges (22 - 1)
#   - worldmap_units: 1 active main party (FEAT-NO-GRIND: no skirmish/monster parties)
#   - saved_permanent_flag_bytes: 25 B (200 bits in #327 native_flags.c)
#   - saved_chapter_flag_bytes: 5 B (40 bits in #327 native_flags.c)
REQUIRED_CAMPAIGN_PEAKS: Mapping[str, int] = {
    "playable_blue": 26,
    "peak_chapter_red": 27,
    "peak_chapter_green": 6,
    "worldmap_nodes": 22,
    "worldmap_paths": 21,
    "worldmap_units": 1,
    "saved_permanent_flag_bytes": 25,
    "saved_chapter_flag_bytes": 5,
}
REQUIRED_CHAPTER_SPECS: tuple[str, ...] = (
    "CH00_PROLOGUE.md",
    "CH01.md",
    "CH02.md",
    "CH03.md",
    "CH04.md",
    "CH05.md",
    "CH05X.md",
    "CH06.md",
    "CH07.md",
    "CH08.md",
    "CH09.md",
    "CH10.md",
    "CH11.md",
    "CH12.md",
    "CH13.md",
    "CH14.md",
    "CH15.md",
    "CH16.md",
    "CH17.md",
    "CH18.md",
    "CH18X.md",
    "CH_FINAL.md",
)

# Complete authoritative manuscript sets in laqieer/Restoration_of_Grado-Design (docs/05_scripts/).
REQUIRED_CHAPTER_SCRIPTS: tuple[str, ...] = (
    "CH00_PROLOGUE_SCRIPT.md",
    "CH01_SCRIPT.md",
    "CH02_SCRIPT.md",
    "CH03_SCRIPT.md",
    "CH04_SCRIPT.md",
    "CH05_SCRIPT.md",
    "CH05X_SCRIPT.md",
    "CH06_SCRIPT.md",
    "CH07_SCRIPT.md",
    "CH08_SCRIPT.md",
    "CH09_SCRIPT.md",
    "CH10_SCRIPT.md",
    "CH11_SCRIPT.md",
    "CH12_SCRIPT.md",
    "CH13_SCRIPT.md",
    "CH14_SCRIPT.md",
    "CH15_SCRIPT.md",
    "CH16_SCRIPT.md",
    "CH17_SCRIPT.md",
    "CH18_SCRIPT.md",
    "CH18X_SCRIPT.md",
    "CH_FINAL_SCRIPT.md",
)
REQUIRED_SUPPORT_SCRIPTS: tuple[str, ...] = (
    "SUPPORT_AMELIA_CORMAG.md",
    "SUPPORT_AMELIA_DUESSEL.md",
    "SUPPORT_AMELIA_NATASHA.md",
    "SUPPORT_AMELIA_PERRIN.md",
    "SUPPORT_AMELIA_REVA.md",
    "SUPPORT_ARTUR_ELNA.md",
    "SUPPORT_ARTUR_LARACHEL.md",
    "SUPPORT_ARTUR_SALEH.md",
    "SUPPORT_COLM_NEIMI.md",
    "SUPPORT_COLM_REIN.md",
    "SUPPORT_COLM_TETHYS.md",
    "SUPPORT_CORMAG_DUESSEL.md",
    "SUPPORT_CORMAG_FALK.md",
    "SUPPORT_CORMAG_NATASHA.md",
    "SUPPORT_CORMAG_TANA.md",
    "SUPPORT_DOZLA_GERIK.md",
    "SUPPORT_DOZLA_HALRIC.md",
    "SUPPORT_DOZLA_LARACHEL.md",
    "SUPPORT_DUESSEL_GERIK.md",
    "SUPPORT_DUESSEL_NATASHA.md",
    "SUPPORT_DUESSEL_ODO.md",
    "SUPPORT_ELNA_NATASHA.md",
    "SUPPORT_ELNA_VERA.md",
    "SUPPORT_EWAN_KNOLL.md",
    "SUPPORT_EWAN_SALEH.md",
    "SUPPORT_EWAN_VERA.md",
    "SUPPORT_FALK_ODO.md",
    "SUPPORT_FALK_VANESSA.md",
    "SUPPORT_FRANZ_NEIMI.md",
    "SUPPORT_FRANZ_PERRIN.md",
    "SUPPORT_FRANZ_VANESSA.md",
    "SUPPORT_GERIK_MARISA.md",
    "SUPPORT_HALRIC_ODO.md",
    "SUPPORT_HALRIC_REVA.md",
    "SUPPORT_KNOLL_LARACHEL.md",
    "SUPPORT_KNOLL_NATASHA.md",
    "SUPPORT_KNOLL_SALEH.md",
    "SUPPORT_KNOLL_VERA.md",
    "SUPPORT_MARISA_TANA.md",
    "SUPPORT_MARISA_TETHYS.md",
    "SUPPORT_NEIMI_TETHYS.md",
    "SUPPORT_PERRIN_VANESSA.md",
    "SUPPORT_REIN_REVA.md",
    "SUPPORT_REIN_TANA.md",
)
REQUIRED_ENDING_SCRIPTS: Mapping[str, tuple[str, ...]] = {
    "en": (
        "locales/en/ENDING_CHARACTERS.md",
        "locales/en/ENDING_NATIONAL.md",
        "locales/en/ENDING_PAIRS.md",
    ),
    "ja": (
        "locales/ja/ENDING_CHARACTERS.md",
        "locales/ja/ENDING_NATIONAL.md",
        "locales/ja/ENDING_PAIRS.md",
    ),
    "zh-Hans": ("ENDING_SCRIPTS.md",),
}
REQUIRED_UI_SCRIPT_REL = "locales/EARLY_UI_TEXT.md"
_UI_LOCALE_COLUMN = {"zh-Hans": 2, "en": 3, "ja": 4}
_PROBE_LOCALE_IDS = {"en": 0, "ja": 1, "zh-Hans": 2}
_RENDERER_TO_PROBE_SURFACE = {
    "talk_dialogue_240": (0, 240),
    "box_dialogue_192": (1, 192),
    "character_name_40": (2, 40),
    "goal_window_64": (2, 64),
    "system_default_240": (2, 240),
}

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
                    else (("system",) if rend in ("character_name_40", "goal_window_64", "system_default_240") else ("talk",))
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


def _extract_manuscript_entries(fpath: Path) -> list[bytes]:
    entries: list[bytes] = []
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
    return entries


def _extract_ui_entries(ui_path: Path, locale: str) -> list[bytes]:
    col_idx = _UI_LOCALE_COLUMN[locale]
    entries: list[bytes] = []
    for line in ui_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cells) < 5 or cells[0] == "Owner" or set(cells[0]) <= {"-", ":"}:
            continue
        val = cells[col_idx]
        if val:
            entries.append(val.encode("utf-8") + b"\x00")
    return entries


_LINKED_CATALOG_BASELINE_CACHE: dict[tuple[str, tuple[tuple[str, int, int], ...]], dict[str, Any]] = {}


def _measure_native_english_u16(
    u16_messages: Sequence[Sequence[int]],
) -> dict[str, int]:
    """Build one native textprocess.py Huffman tree over u16 messages and measure exact storage."""
    all_u16: list[int] = []
    for arr in u16_messages:
        all_u16.extend(arr)
    freq_table = native_textprocess.GenerateFreqTable(all_u16)
    native_huffman.all_nodes.clear()
    native_huffman.cache.clear()
    huff_tree = native_huffman.BuildHuffmanTree(freq_table)
    if huff_tree.is_leaf():
        huff_tree = native_huffman.HuffNodeCreateNode(huff_tree, huff_tree)
    huff_table = native_huffman.BuildHuffmanTable()
    code_table = native_huffman.build_code_table(huff_tree)
    # textprocess.py emits each message as its own static const u8 CompressedText_*[] without suffix sharing.
    compressed_bytes = sum(len(native_huffman.CompressData(arr, code_table)) for arr in u16_messages)
    huffman_table_bytes = len(huff_table) * 4
    return {
        "entries": len(u16_messages),
        "compressed_bytes": compressed_bytes,
        "huffman_table_bytes": huffman_table_bytes,
        "root_bytes": LEGACY_MSG_ROOT_BYTES,
        "pointer_table_bytes": len(u16_messages) * LEGACY_MSG_POINTER_BYTES,
    }


def _measure_native_english_textprocess(
    entries: Sequence[bytes],
    *,
    repo_root: Path = REPO_ROOT,
    existing_u16_messages: Sequence[Sequence[int]] | None = None,
    existing_native_metrics: Mapping[str, int] | None = None,
) -> dict[str, int]:
    """Measure legacy English gMsgTable/gMsgHuffmanTable/CompressedText_* using native textprocess.py (4926311678, 4964704930)."""
    defs_path = repo_root / "examples/restoration-of-grado/text/textdefs.txt"
    control_chars = native_textprocess.load_control_chars(str(defs_path))
    u16_messages: list[list[int]] = []
    for raw in entries:
        # Manuscript prose is raw UTF-8 + NUL; neutralize literal '['/']' so it is encoded
        # as literal text rather than parsed as unknown control tags, and append [X].
        body = raw[:-1].decode("utf-8").replace("[", "(").replace("]", ")") + "[X]"
        arr = native_textprocess.text_to_utf8_u16_array(body, control_chars, "native")
        u16_messages.append(arr)
    rep = _measure_native_english_u16(u16_messages)
    if existing_u16_messages is not None:
        existing_m = (
            dict(existing_native_metrics)
            if existing_native_metrics is not None
            else _measure_native_english_u16(existing_u16_messages)
        )
        combined_m = _measure_native_english_u16(list(existing_u16_messages) + u16_messages)
        exist_total = existing_m["compressed_bytes"] + existing_m["huffman_table_bytes"]
        comb_total = combined_m["compressed_bytes"] + combined_m["huffman_table_bytes"]
        rep["existing_compressed_bytes"] = existing_m["compressed_bytes"]
        rep["existing_huffman_table_bytes"] = existing_m["huffman_table_bytes"]
        rep["combined_compressed_bytes"] = combined_m["compressed_bytes"]
        rep["combined_huffman_table_bytes"] = combined_m["huffman_table_bytes"]
        rep["combined_delta_compressed_bytes"] = (
            combined_m["compressed_bytes"] - existing_m["compressed_bytes"]
        )
        rep["combined_delta_huffman_table_bytes"] = (
            combined_m["huffman_table_bytes"] - existing_m["huffman_table_bytes"]
        )
        rep["combined_delta_bytes"] = max(0, comb_total - exist_total)
    return rep


def _measure_combined_catalog_delta(
    entries: Sequence[bytes],
    existing_entries: Sequence[bytes],
    *,
    existing_compressed_bytes: int | None = None,
    existing_huffman_table_bytes: int | None = None,
) -> dict[str, int]:
    """Recompress the combined inherited/Grado/manuscript catalog in one Huffman tree and compute its delta (4964704930)."""
    standalone = build_catalog(tuple(entries), suffix_share=True, bit_framed=True)
    standalone_comp = len(standalone.compressed_blob)
    standalone_tree = len(standalone.nodes) * 4

    if existing_compressed_bytes is None or existing_huffman_table_bytes is None:
        existing_huff = build_catalog(tuple(existing_entries), suffix_share=True, bit_framed=True)
        exist_comp = len(existing_huff.compressed_blob)
        exist_tree = len(existing_huff.nodes) * 4
    else:
        exist_comp = int(existing_compressed_bytes)
        exist_tree = int(existing_huffman_table_bytes)

    combined = build_catalog(
        tuple(existing_entries) + tuple(entries),
        suffix_share=True,
        bit_framed=True,
    )
    comb_comp = len(combined.compressed_blob)
    comb_tree = len(combined.nodes) * 4
    return {
        "compressed_bytes": standalone_comp,
        "huffman_table_bytes": standalone_tree,
        "existing_compressed_bytes": exist_comp,
        "existing_huffman_table_bytes": exist_tree,
        "combined_compressed_bytes": comb_comp,
        "combined_huffman_table_bytes": comb_tree,
        "combined_delta_compressed_bytes": comb_comp - exist_comp,
        "combined_delta_huffman_table_bytes": comb_tree - exist_tree,
        "combined_delta_bytes": max(0, (comb_comp + comb_tree) - (exist_comp + exist_tree)),
    }


def _load_existing_linked_catalog_baseline(repo_root: Path) -> dict[str, Any]:
    """Load the exact inherited + Grado message corpus already linked into the M0B ROM (4964704930)."""
    repo_root = repo_root.resolve()
    tdir = repo_root / "examples/restoration-of-grado/text"
    watched_paths = (
        repo_root / "texts/texts.txt",
        tdir / "release_texts.txt",
        tdir / "textdefs.txt",
        tdir / "release_mapping.json",
        tdir / "release_authored_ja.json",
        tdir / "release_authored_zh_hans.json",
        repo_root / DEFAULT_MAPPING_PATH,
        repo_root / DEFAULT_JA_INDEXED_PATH,
        repo_root / DEFAULT_JA_RAW_PATH,
        repo_root / DEFAULT_ZH_INDEXED_PATH,
        repo_root / DEFAULT_ZH_RAW_PATH,
        repo_root / DEFAULT_AUTHORED_PATHS["ja"],
        repo_root / DEFAULT_AUTHORED_PATHS["zh-Hans"],
    )
    fingerprint_items: list[tuple[str, int, int]] = []
    for p in watched_paths:
        if not p.is_file():
            raise M0bQualificationError(f"missing linked catalog baseline input: {p}")
        st = p.stat()
        fingerprint_items.append((str(p), st.st_size, st.st_mtime_ns))
    cache_key = (str(repo_root), tuple(fingerprint_items))
    cached = _LINKED_CATALOG_BASELINE_CACHE.get(cache_key)
    if cached is not None:
        return cached

    control_chars = native_textprocess.load_control_chars(str(tdir / "textdefs.txt"))
    release_texts = tdir / "release_texts.txt"
    prev_all_data = list(native_textprocess.all_data)
    try:
        native_textprocess.all_data.clear()
        raw_msgs = native_textprocess.process_file(
            str(release_texts), control_chars, "utf8", grammar="native"
        )
        ordered_msgs = native_textprocess.order_messages(raw_msgs, str(release_texts))
    finally:
        native_textprocess.all_data[:] = prev_all_data

    native_en_u16 = tuple(tuple(m.data) for m in ordered_msgs)
    native_en_metrics = _measure_native_english_u16(native_en_u16)

    with tempfile.TemporaryDirectory(prefix="grado-m0b-baseline-") as td:
        hdr_path = Path(td) / "msg.h"
        with hdr_path.open("w", encoding="utf-8") as fh:
            native_textprocess.write_header(ordered_msgs, fh)
        composed = compose_game_catalog(
            english_texts_path=release_texts,
            english_definitions_path=tdir / "textdefs.txt",
            mapping_path=tdir / "release_mapping.json",
            authored_paths={
                "ja": tdir / "release_authored_ja.json",
                "zh-Hans": tdir / "release_authored_zh_hans.json",
            },
            target_header_path=hdr_path,
            enabled_locales=("ja", "zh-Hans"),
            engine_root_path=repo_root,
        )

    catalogs: dict[str, dict[str, Any]] = {
        "en": {
            "entries": tuple(e.encoded_bytes for e in composed.english.entries),
            "compressed_bytes": len(composed.english.catalog.compressed_blob),
            "huffman_table_bytes": len(composed.english.catalog.nodes) * 4,
        }
    }
    for lb in composed.locales:
        catalogs[lb.locale] = {
            "entries": tuple(e.encoded_bytes for e in lb.entries),
            "compressed_bytes": len(lb.catalog.compressed_blob),
            "huffman_table_bytes": len(lb.catalog.nodes) * 4,
        }

    baseline = {
        "native_en_u16": native_en_u16,
        "native_en_metrics": native_en_metrics,
        "catalogs": catalogs,
    }
    _LINKED_CATALOG_BASELINE_CACHE[cache_key] = baseline
    return baseline


def _verify_design_repo_checkout(design_repo: Path, repo_root: Path) -> dict[str, Any]:
    """Verify design_repo is a clean git checkout matching text/bindings.json and fonts/inventory.json (4926643109)."""
    design_repo = design_repo.resolve()
    bindings_path = repo_root / "examples/restoration-of-grado/text/bindings.json"
    inv_path = repo_root / "examples/restoration-of-grado/fonts/inventory.json"
    bindings_rev = json.loads(bindings_path.read_text(encoding="utf-8")).get("design_source", {}).get("revision")
    inv_rev = json.loads(inv_path.read_text(encoding="utf-8")).get("design_source", {}).get("commit")
    if not isinstance(bindings_rev, str) or not re.fullmatch(r"[0-9a-f]{40}", bindings_rev):
        raise M0bQualificationError(f"invalid design_source.revision in {bindings_path}: {bindings_rev!r}")
    if bindings_rev != inv_rev:
        raise M0bQualificationError(
            f"accepted Design revision mismatch between {bindings_path} ({bindings_rev}) and {inv_path} ({inv_rev})"
        )
    try:
        head = subprocess.check_output(
            ["git", "-C", str(design_repo), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.PIPE,
        ).strip()
        status = subprocess.check_output(
            ["git", "-C", str(design_repo), "status", "--porcelain"],
            text=True,
            stderr=subprocess.PIPE,
        ).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise M0bQualificationError(
            f"design repository ({design_repo}) is not a valid git checkout: {exc}"
        ) from exc
    if head != bindings_rev:
        raise M0bQualificationError(
            f"design repository ({design_repo}) HEAD {head} != accepted revision {bindings_rev} "
            f"(from text/bindings.json and fonts/inventory.json)"
        )
    if status:
        raise M0bQualificationError(
            f"design repository ({design_repo}) has uncommitted changes; clean checkout required"
        )
    return {
        "revision": head,
        "clean": True,
        "bindings_revision": bindings_rev,
        "fonts_inventory_commit": inv_rev,
    }


def measure_full_corpus_message_storage(
    design_repo: Path,
    *,
    repo_root: Path = REPO_ROOT,
    verify_git_revision: bool = True,
    baseline: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate accepted Design revision, clean state, all manuscripts, and measure combined Huffman delta per locale."""
    repo_root = repo_root.resolve()
    design_identity: dict[str, Any] | None = None
    if verify_git_revision:
        design_identity = _verify_design_repo_checkout(design_repo, repo_root)
    scripts_root = design_repo.resolve() / "docs/05_scripts"
    if not scripts_root.is_dir():
        raise M0bQualificationError(
            f"design repository missing docs/05_scripts directory: {scripts_root}"
        )

    # Validate every required manuscript root directory exists (never silently skip missing roots, 4925817317).
    required_dirs = (
        scripts_root / "chapters",
        scripts_root / "supports",
        scripts_root / "locales",
        scripts_root / "locales/en",
        scripts_root / "locales/en/chapters",
        scripts_root / "locales/en/supports",
        scripts_root / "locales/ja",
        scripts_root / "locales/ja/chapters",
        scripts_root / "locales/ja/supports",
    )
    missing_dirs = [str(d.relative_to(scripts_root)) for d in required_dirs if not d.is_dir()]
    if missing_dirs:
        raise M0bQualificationError(
            f"design repository missing required manuscript root director(ies) under {scripts_root}: "
            f"{', '.join(missing_dirs)}"
        )

    ui_path = scripts_root / REQUIRED_UI_SCRIPT_REL
    if not ui_path.is_file():
        raise M0bQualificationError(
            f"design repository missing required UI manuscript: {REQUIRED_UI_SCRIPT_REL}"
        )

    active_baseline = (
        baseline if baseline is not None else _load_existing_linked_catalog_baseline(repo_root)
    )
    measured: dict[str, dict[str, int]] = {}
    for loc in ("en", "ja", "zh-Hans"):
        chap_dir = scripts_root / ("chapters" if loc == "zh-Hans" else f"locales/{loc}/chapters")
        supp_dir = scripts_root / ("supports" if loc == "zh-Hans" else f"locales/{loc}/supports")
        required_files: list[Path] = (
            [chap_dir / name for name in REQUIRED_CHAPTER_SCRIPTS]
            + [supp_dir / name for name in REQUIRED_SUPPORT_SCRIPTS]
            + [scripts_root / rel for rel in REQUIRED_ENDING_SCRIPTS[loc]]
        )
        missing_files = [
            str(fp.relative_to(scripts_root)) for fp in required_files if not fp.is_file()
        ]
        if missing_files:
            raise M0bQualificationError(
                f"incomplete {loc} manuscript set under {scripts_root}: missing {len(missing_files)} "
                f"required file(s): {', '.join(missing_files[:8])}"
            )

        entries: list[bytes] = []
        for fpath in required_files:
            file_entries = _extract_manuscript_entries(fpath)
            if not file_entries:
                raise M0bQualificationError(
                    f"empty {loc} manuscript file: {fpath.relative_to(scripts_root)}"
                )
            entries.extend(file_entries)

        ui_entries = _extract_ui_entries(ui_path, loc)
        if not ui_entries:
            raise M0bQualificationError(
                f"{REQUIRED_UI_SCRIPT_REL} contains no {loc} UI entries"
            )
        entries.extend(ui_entries)

        base_cat = active_baseline["catalogs"][loc]
        cat_delta = _measure_combined_catalog_delta(
            entries,
            base_cat["entries"],
            existing_compressed_bytes=base_cat.get("compressed_bytes"),
            existing_huffman_table_bytes=base_cat.get("huffman_table_bytes"),
        )
        raw_bytes = sum(len(e) for e in entries)
        loc_rec: dict[str, int] = {
            "files": len(required_files) + 1,
            "chapters": len(REQUIRED_CHAPTER_SCRIPTS),
            "supports": len(REQUIRED_SUPPORT_SCRIPTS),
            "endings": len(REQUIRED_ENDING_SCRIPTS[loc]),
            "entries": len(entries),
            "raw_bytes": raw_bytes,
            "compressed_bytes": cat_delta["compressed_bytes"],
            "huffman_table_bytes": cat_delta["huffman_table_bytes"],
            "existing_compressed_bytes": cat_delta["existing_compressed_bytes"],
            "existing_huffman_table_bytes": cat_delta["existing_huffman_table_bytes"],
            "combined_compressed_bytes": cat_delta["combined_compressed_bytes"],
            "combined_huffman_table_bytes": cat_delta["combined_huffman_table_bytes"],
            "combined_delta_compressed_bytes": cat_delta["combined_delta_compressed_bytes"],
            "combined_delta_huffman_table_bytes": cat_delta["combined_delta_huffman_table_bytes"],
            "combined_delta_bytes": cat_delta["combined_delta_bytes"],
            "legacy_pointer_table_bytes": len(entries) * LEGACY_MSG_POINTER_BYTES,
            "catalog_entry_table_bytes": len(entries) * GAME_LOCALIZATION_CATALOG_ENTRY_BYTES,
            "catalog_descriptor_bytes": GAME_LOCALIZATION_LOCALE_CATALOG_BYTES,
        }
        if loc == "en":
            native_en = _measure_native_english_textprocess(
                entries,
                repo_root=repo_root,
                existing_u16_messages=active_baseline["native_en_u16"],
                existing_native_metrics=active_baseline.get("native_en_metrics"),
            )
            loc_rec["native_textprocess_compressed_bytes"] = native_en["compressed_bytes"]
            loc_rec["native_textprocess_huffman_table_bytes"] = native_en["huffman_table_bytes"]
            loc_rec["native_textprocess_existing_compressed_bytes"] = native_en["existing_compressed_bytes"]
            loc_rec["native_textprocess_existing_huffman_table_bytes"] = native_en["existing_huffman_table_bytes"]
            loc_rec["native_textprocess_combined_compressed_bytes"] = native_en["combined_compressed_bytes"]
            loc_rec["native_textprocess_combined_huffman_table_bytes"] = native_en["combined_huffman_table_bytes"]
            loc_rec["native_textprocess_combined_delta_bytes"] = native_en["combined_delta_bytes"]
        measured[loc] = loc_rec
    if design_identity is not None:
        measured["_design_source"] = design_identity
    return measured


def compute_profile_full_corpus_storage(
    profile: str,
    full_corpus_storage: Mapping[str, Mapping[str, int]],
) -> dict[str, Any]:
    """Compute exact production message/catalog ROM storage delta split by destination region (4925817362, 4926311678, 4926311730, 4964704930).

    Uses combined-corpus Huffman recompression deltas (inherited + Grado + full
    manuscripts compressed under one shared Huffman tree, minus the already-linked
    inherited + Grado text storage) so symbol-distribution shifts that enlarge
    retained messages are fully charged against remaining ROM headroom:
      - Lower floating ROM (<= 0x08C00000): native textprocess.py English delta + pointers.
      - Upper 32 MiB locale bank (0x09000000..0x0A000000, localized profiles only):
        gGameLocalizationEnglishCatalog + enabled gGameLocalizationCatalog<Loc> deltas + entry tables.
    """
    raw_enabled = EXPECTED_RELEASE_PROFILES[profile]["enabled_locales"]
    enabled = raw_enabled.split(",") if isinstance(raw_enabled, str) else list(raw_enabled)
    en_data = full_corpus_storage["en"]
    if "native_textprocess_combined_delta_bytes" not in en_data:
        raise M0bQualificationError(
            "full_corpus_storage['en'] missing required combined-corpus native_textprocess_combined_delta_bytes"
        )
    for loc in enabled:
        if "combined_delta_bytes" not in full_corpus_storage[loc]:
            raise M0bQualificationError(
                f"full_corpus_storage[{loc!r}] missing required combined-corpus combined_delta_bytes"
            )
    native_en_delta = int(en_data["native_textprocess_combined_delta_bytes"])
    translated = [loc for loc in enabled if loc != "en"]

    if not translated:
        en_slots = en_data["entries"]
        english_legacy = (
            native_en_delta
            + LEGACY_MSG_ROOT_BYTES
            + en_slots * LEGACY_MSG_POINTER_BYTES
        )
        return {
            "mode": "english-only",
            "shared_slot_count": en_slots,
            "lower_floating_bytes": english_legacy,
            "upper_locale_bank_bytes": 0,
            "english_legacy_bytes": english_legacy,
            "english_catalog_bytes": 0,
            "translated_catalog_bytes": 0,
            "catalog_table_bytes": 0,
            "total_storage_bytes": english_legacy,
        }

    shared_slots = max(full_corpus_storage[loc]["entries"] for loc in enabled)
    english_legacy = (
        native_en_delta
        + LEGACY_MSG_ROOT_BYTES
        + shared_slots * LEGACY_MSG_POINTER_BYTES
    )
    english_catalog = (
        GAME_LOCALIZATION_LOCALE_CATALOG_BYTES
        + shared_slots * GAME_LOCALIZATION_CATALOG_ENTRY_BYTES
        + int(en_data["combined_delta_bytes"])
    )
    translated_catalog = 0
    for loc in translated:
        ldata = full_corpus_storage[loc]
        translated_catalog += (
            GAME_LOCALIZATION_LOCALE_CATALOG_BYTES
            + shared_slots * GAME_LOCALIZATION_CATALOG_ENTRY_BYTES
            + int(ldata["combined_delta_bytes"])
        )
    upper_bank_bytes = (
        english_catalog
        + translated_catalog
        + GAME_LOCALIZATION_CATALOG_TABLE_BYTES
    )
    total = english_legacy + upper_bank_bytes
    return {
        "mode": "localized-catalog",
        "shared_slot_count": shared_slots,
        "lower_floating_bytes": english_legacy,
        "upper_locale_bank_bytes": upper_bank_bytes,
        "english_legacy_bytes": english_legacy,
        "english_catalog_bytes": english_catalog,
        "translated_catalog_bytes": translated_catalog,
        "catalog_table_bytes": GAME_LOCALIZATION_CATALOG_TABLE_BYTES,
        "total_storage_bytes": total,
    }


def check_native_render_probe(
    repo_root: Path = REPO_ROOT,
    *,
    custom_records: Sequence[Mapping[str, Any]] | None = None,
    muzaipixel_fallback: bool | None = None,
) -> dict[str, Any]:
    """Compile and run the bounded native C System/Talk probe against real Grado fonts and dialogue (4925817236)."""
    import tempfile
    from scripts.fonttools.muzaipixel import default_muzaipixel_fallback_enabled

    repo_root = repo_root.resolve()
    muzai_flag = (
        1
        if (
            default_muzaipixel_fallback_enabled(repo_root)
            if muzaipixel_fallback is None
            else bool(muzaipixel_fallback)
        )
        else 0
    )
    cc = shutil.which("cc")
    if cc is None:
        raise M0bQualificationError("host C compiler 'cc' unavailable for native Grado System/Talk render probe")

    preproc = repo_root / "tools/preproc/preproc"
    if not preproc.is_file():
        cp = subprocess.run(
            ["make", "-C", str(repo_root / "tools/preproc")],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp.returncode != 0:
            raise M0bQualificationError(f"failed to build tools/preproc/preproc: {cp.stdout}\n{cp.stderr}")

    sys_metrics = load_width_metrics(repo_root, locale="en", style="system")
    talk_metrics = load_width_metrics(repo_root, locale="en", style="talk")
    ascii_sys = bytes(sys_metrics.ascii_widths.get(i, 0) for i in range(128))
    ascii_talk = bytes(talk_metrics.ascii_widths.get(i, 0) for i in range(128))

    portrait_reg = json.loads((repo_root / "assets/portrait_registry.json").read_text(encoding="utf-8"))
    valid_portraits = {int(e["id"]) for e in portrait_reg["entries"]}
    grado_manifest = json.loads(
        (repo_root / "examples/restoration-of-grado/assets/manifest.json").read_text(encoding="utf-8")
    )
    for asset in grado_manifest.get("assets", []):
        if asset.get("kind") == "formatted-portrait-package":
            pid = asset.get("ownership", {}).get("portraitId")
            if isinstance(pid, int):
                valid_portraits.add(pid)
    sorted_portraits = sorted(valid_portraits)

    records: list[tuple[int, int, int, str, bytes]] = []
    if custom_records is not None:
        for rec in custom_records:
            records.append((
                _PROBE_LOCALE_IDS[rec["locale"]],
                int(rec["surface"]),
                int(rec["max_px"]),
                str(rec["segment_id"]),
                bytes(rec["payload"]),
            ))
    else:
        text_dir = repo_root / "examples/restoration-of-grado/text"
        bindings = json.loads((text_dir / "bindings.json").read_text(encoding="utf-8"))
        rend_by_seg = {seg["segment_id"]: seg["renderer"] for seg in bindings["segments"]}
        defs = load_english_definitions(text_dir / "textdefs.txt")
        for loc in ("en", "ja", "zh-Hans"):
            cat = json.loads((text_dir / f"catalog.{loc}.json").read_text(encoding="utf-8"))
            encoded_list: list[tuple[str, bytes]] = []
            for seg_id, text in sorted(cat["strings"].items()):
                encoded = encode_english_source_text(text, defs, source_name=f"{loc}:{seg_id}")
                encoded_list.append((seg_id, encoded))
            # Decode through the real Huffman catalog so the probe exercises post-Huffman runtime bytes.
            huff = build_catalog(
                tuple(raw for _, raw in encoded_list),
                suffix_share=True,
                bit_framed=True,
            )
            for idx, (seg_id, _) in enumerate(encoded_list):
                decoded = huff.decode_entry(idx)
                rend = rend_by_seg[seg_id]
                surface_id, max_px = _RENDERER_TO_PROBE_SURFACE[rend]
                records.append((
                    _PROBE_LOCALE_IDS[loc],
                    surface_id,
                    max_px,
                    f"{loc}:{seg_id}",
                    decoded,
                ))

    fixture = bytearray(b"GRMP")
    fixture.extend(ascii_sys)
    fixture.extend(ascii_talk)
    fixture.extend(struct.pack("<I", len(sorted_portraits)))
    for pid in sorted_portraits:
        fixture.extend(struct.pack("<H", pid))
    fixture.extend(struct.pack("<I", len(records)))
    for loc_id, surf_id, max_px, seg_id, payload in records:
        id_bytes = seg_id.encode("ascii")
        fixture.extend(struct.pack("<BBHHI", loc_id, surf_id, max_px, len(id_bytes), len(payload)))
        fixture.extend(id_bytes)
        fixture.extend(payload)

    with tempfile.TemporaryDirectory(prefix="grado-m0b-render-probe-") as td_str:
        td = Path(td_str)
        pre_font = td / "grado_localized_font_data.pre.c"
        cp_pre = subprocess.run(
            [str(preproc), str(repo_root / "examples/restoration-of-grado/providers/localized_font_data.c")],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_pre.returncode != 0:
            raise M0bQualificationError(f"preproc failed on Grado font data: {cp_pre.stdout}\n{cp_pre.stderr}")
        pre_font.write_text(cp_pre.stdout, encoding="utf-8")

        common = [
            cc,
            "-std=gnu89",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Werror=declaration-after-statement",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-unused-parameter",
            "-no-pie",
            "-funsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-DFE8_EXPANSION_MODERN_BUILD=1",
            f"-DFE8_EXPANSION_MUZAIPIXEL_FALLBACK={muzai_flag}",
            "-DFE8_EXPANSION_ENABLED_LOCALE_MASK=0x07u",
            "-DFE8_TEXT_CONSUMER_HOST_TEST=1",
            "-I",
            str(repo_root / "include"),
            "-I",
            str(repo_root),
        ]
        objs: list[Path] = []
        for label, src in (
            ("scene", repo_root / "src/scene.c"),
            ("cgtext", repo_root / "src/cgtext.c"),
            ("helpbox", repo_root / "src/helpbox.c"),
            ("text_utf8", repo_root / "src/text_utf8.c"),
            ("localized_font", repo_root / "src/localized_font.c"),
            ("grado_font_data", pre_font),
        ):
            obj = td / f"{label}.o"
            cp_cc = subprocess.run(
                common + ["-c", str(src), "-o", str(obj)],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
            if cp_cc.returncode != 0:
                raise M0bQualificationError(f"native render probe compile failed for {label}: {cp_cc.stdout}\n{cp_cc.stderr}")
            objs.append(obj)

        probe_bin = td / "grado_render_probe_host"
        cp_link = subprocess.run(
            common
            + [str(repo_root / "examples/restoration-of-grado/m0b/grado_render_probe_host.c")]
            + [str(o) for o in objs]
            + ["-Wl,--gc-sections", "-Wl,--unresolved-symbols=ignore-all", "-o", str(probe_bin)],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_link.returncode != 0:
            raise M0bQualificationError(f"native render probe link failed: {cp_link.stdout}\n{cp_link.stderr}")

        fixture_path = td / "grado_render_fixture.bin"
        fixture_path.write_bytes(bytes(fixture))
        cp_run = subprocess.run(
            [str(probe_bin), str(fixture_path)],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_run.returncode != 0:
            raise M0bQualificationError(
                f"native Grado System/Talk render probe failed (exit {cp_run.returncode}): "
                f"{cp_run.stderr.strip() or cp_run.stdout.strip()}"
            )
        result = json.loads(cp_run.stdout.strip())
        if custom_records is None and result.get("authored_original_face_mask") != 0xF:
            raise M0bQualificationError(
                f"native render probe did not exercise all four #325 authored-original portraits "
                f"(mask=0x{result.get('authored_original_face_mask', 0):X}, expected 0xF)"
            )
        return result


def _parse_c_int_literal(expr: str) -> int:
    expr = expr.strip()
    return int(expr, 0)


def _extract_c_struct_body(source: str, struct_name: str, path: Path) -> str:
    m = re.search(rf"\bstruct\s+{re.escape(struct_name)}\s*\{{(.*?)\}}", source, re.S)
    if not m:
        raise M0bQualificationError(f"missing 'struct {struct_name}' definition in {path}")
    return m.group(1)


def _extract_c_func_body(source: str, func_name: str, path: Path) -> str:
    m = re.search(rf"\b{re.escape(func_name)}\s*\([^)]*\)\s*\{{", source)
    if not m:
        raise M0bQualificationError(f"missing function '{func_name}' in {path}")
    depth = 1
    idx = m.end()
    while idx < len(source) and depth > 0:
        ch = source[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        idx += 1
    if depth != 0:
        raise M0bQualificationError(f"unterminated function '{func_name}' in {path}")
    return source[m.end() : idx - 1]


def _parse_reinforcement_waves(
    turn_col: str,
    stop_col: str,
    full_row: str,
    *,
    chapter_label: str,
) -> tuple[int, int | None]:
    """Derive exact reinforcement wave count (or explicit simultaneous unit cap) from a chapter schedule.

    Rejects unsupported/unbounded periodic schedules and never treats estimated chapter duration
    (`预计游玩回合`) as an enforced reinforcement limit (4930281349, 4931039329).
    Returns `(waves, explicit_simultaneous_cap)` where `explicit_simultaneous_cap` is non-None
    only when the schedule states an enforced active-unit cap instead of a finite wave count.
    """
    # 1. Explicit enforced wave count (`出 N 波` / `共 N 波` / `最多 N 波` / `至多 N 波`).
    w_m = re.search(r"(?:出|共|最多|至多)\s*(\d+)\s*波", full_row)
    if w_m:
        waves = int(w_m.group(1))
        if waves <= 0:
            raise M0bQualificationError(f"{chapter_label}: non-positive reinforcement wave count in row {full_row!r}")
        return waves, None

    sched_txt = f"{turn_col} {stop_col}"
    step_m = re.search(r"每\s*(\d+)\s*回合", sched_txt)
    step = int(step_m.group(1)) if step_m else 1
    if step <= 0:
        raise M0bQualificationError(f"{chapter_label}: invalid reinforcement step {step} in row {full_row!r}")

    # 2. Explicit enforced finite turn range (`T3..T62`, `3-62`, `3~62`, `第 3 至 62 回合`, or `第 3 回合起每回合` + `至 T62`).
    range_m = re.search(
        r"(?:第\s*)?T?(\d+)\s*(?:回合)?\s*(?:\.\.|~|～|—|–|-|至|到)\s*(?:第\s*)?T?(\d+)",
        turn_col,
    )
    if range_m is None:
        range_m = re.search(
            r"(?:第\s*)?T?(\d+)\s*回合起.*?(?:至|到|封顶)\s*(?:第\s*)?T?(\d+)",
            sched_txt,
        )
    if range_m is not None:
        start_t, end_t = int(range_m.group(1)), int(range_m.group(2))
        if end_t < start_t:
            raise M0bQualificationError(
                f"{chapter_label}: inverted reinforcement turn range {start_t}..{end_t} in row {full_row!r}"
            )
        return ((end_t - start_t) // step) + 1, None

    # 3. Explicit enforced simultaneous active-unit cap (`同屏上限 N` / `同时在场上限 N` / `场上上限 N`).
    sim_m = re.search(r"(?:同屏|同时在场|场上|在场)(?:敌军|幻影|单位)?上限\s*(\d+)", full_row)
    if sim_m is not None:
        cap = int(sim_m.group(1))
        if cap <= 0:
            raise M0bQualificationError(f"{chapter_label}: non-positive simultaneous unit cap in row {full_row!r}")
        return 0, cap

    # 4. Any remaining periodic schedule (`每回合` / `每 N 回合`) has no enforced wave/turn/simultaneous
    #    bound (estimated `预计游玩回合` is not an enforced limit); fail closed (4931039329).
    if "每回合" in sched_txt or step_m is not None:
        raise M0bQualificationError(
            f"{chapter_label}: periodic reinforcement schedule lacks an enforced wave, turn, "
            f"or simultaneous-unit limit: {turn_col!r} / {stop_col!r}"
        )

    # 5. Explicit discrete turn list (`第 3 回合`, `第 3、5、7 回合`, `T3, T5`).
    branch_counts = [
        len(re.findall(r"\d+", part))
        for part in re.split(r"[;；]", turn_col)
        if re.findall(r"\d+", part)
    ]
    if branch_counts:
        return max(branch_counts), None

    raise M0bQualificationError(
        f"{chapter_label}: unable to derive reinforcement wave count from schedule {turn_col!r} / {stop_col!r}"
    )


def measure_campaign_unit_and_worldmap_peaks(
    design_repo: Path,
    *,
    repo_root: Path = REPO_ROOT,
    verify_git_revision: bool = False,
) -> dict[str, Any]:
    """Measure authoritative Grado campaign unit/world-map peaks from the Design repo (4926871305)."""
    design_repo = design_repo.resolve()
    if verify_git_revision:
        _verify_design_repo_checkout(design_repo, repo_root.resolve())

    roster_path = design_repo / "docs/02_game_design/CHARACTER_ROSTER_CLASS_AND_STATS.md"
    chapters_dir = design_repo / "docs/04_chapters"
    if not roster_path.is_file():
        raise M0bQualificationError(f"design repository missing roster spec: {roster_path}")
    if not chapters_dir.is_dir():
        raise M0bQualificationError(f"design repository missing chapter specs dir: {chapters_dir}")

    roster_txt = roster_path.read_text(encoding="utf-8")
    m_roster = re.search(r"可玩角色\s*=\s*\*\*(\d+)\*\*", roster_txt)
    if not m_roster:
        raise M0bQualificationError(f"unable to parse explicit playable roster count in {roster_path}")
    playable_blue = int(m_roster.group(1))

    missing_specs = [name for name in REQUIRED_CHAPTER_SPECS if not (chapters_dir / name).is_file()]
    if missing_specs:
        raise M0bQualificationError(
            f"design repository missing {len(missing_specs)} required chapter spec(s): {', '.join(missing_specs[:6])}"
        )

    peak_init_red = 0
    peak_init_red_chapter = ""
    peak_total_red = 0
    peak_total_red_chapter = ""
    peak_green = 0
    peak_green_chapter = ""

    for ch_name in REQUIRED_CHAPTER_SPECS:
        txt = (chapters_dir / ch_name).read_text(encoding="utf-8")
        m_d = re.search(r"^## D\..*?(?=^## E\.|\Z)", txt, re.M | re.S)
        m_c = re.search(r"^## C\..*?(?=^## D\.|\Z)", txt, re.M | re.S)
        sec_d = m_d.group(0) if m_d else ""
        sec_c = m_c.group(0) if m_c else ""

        init_red = 0
        rein_units = 0
        flipped_green = 0
        in_enemy_tbl = False
        in_rein_tbl = False
        for line in sec_d.splitlines():
            if line.startswith("| 标签 |"):
                in_enemy_tbl, in_rein_tbl = True, False
                continue
            if line.startswith("| 编号 |"):
                in_enemy_tbl, in_rein_tbl = False, True
                continue
            if not line.startswith("|"):
                in_enemy_tbl = in_rein_tbl = False
                continue
            if re.match(r"^\|\s*-+", line):
                continue
            cols = [c.strip() for c in line.strip("|").split("|")]
            if in_enemy_tbl and len(cols) >= 2:
                if cols[0] in ("自动", "招募") or cols[0].startswith(("NPC", "友军")):
                    continue
                m_x = re.search(r"×\s*(\d+)", cols[1])
                cnt = int(m_x.group(1)) if m_x else 1
                init_red += cnt
                row_txt = " ".join(cols)
                if "转友军" in row_txt or "按选择变" in row_txt:
                    flipped_green += cnt
            elif in_rein_tbl and len(cols) >= 4:
                ms = re.findall(r"×\s*(\d+)", cols[3])
                per_wave = sum(int(x) for x in ms) if ms else 1
                stop_col = cols[5] if len(cols) >= 6 else ""
                waves, sim_cap = _parse_reinforcement_waves(
                    cols[1],
                    stop_col,
                    " ".join(cols),
                    chapter_label=ch_name,
                )
                rein_units += sim_cap if sim_cap is not None else (per_wave * waves)

        green_coords = 0
        for line in sec_c.splitlines():
            if "初始位置" in line:
                rhs = line.split("：", 1)[1] if "：" in line else line
                for seg in rhs.split("；"):
                    seg = seg.strip()
                    if any(k in seg for k in ("友军", "NPC", "队列", "绿军", "代表", "车队", "平民", "难民", "医师", "医生", "证人", "伤员")) and not seg.startswith(("我军", "敌军", "Boss")):
                        green_coords += len(re.findall(r"\(\d+,\d+\)", seg))
        uniq_npcs = len(set(re.findall(r"NPC-[A-Z0-9-]+", sec_d)))
        ch_green_peak = max(green_coords, uniq_npcs) + flipped_green

        if init_red > peak_init_red:
            peak_init_red, peak_init_red_chapter = init_red, ch_name
        if init_red + rein_units > peak_total_red:
            peak_total_red, peak_total_red_chapter = init_red + rein_units, ch_name
        if ch_green_peak > peak_green:
            peak_green, peak_green_chapter = ch_green_peak, ch_name

    chapter_count = len(REQUIRED_CHAPTER_SPECS)
    return {
        "source": "design-repo",
        "playable_blue": playable_blue,
        "peak_chapter_init_red": peak_init_red,
        "peak_chapter_init_red_source": peak_init_red_chapter,
        "peak_chapter_red": peak_total_red,
        "peak_chapter_red_source": peak_total_red_chapter,
        "peak_chapter_green": peak_green,
        "peak_chapter_green_source": peak_green_chapter,
        "worldmap_nodes": chapter_count,
        "worldmap_paths": chapter_count - 1,
        "worldmap_units": 1,
        "saved_permanent_flag_bytes": REQUIRED_CAMPAIGN_PEAKS["saved_permanent_flag_bytes"],
        "saved_chapter_flag_bytes": REQUIRED_CAMPAIGN_PEAKS["saved_chapter_flag_bytes"],
    }


def check_saved_unit_and_worldmap_capacities(
    repo_root: Path = REPO_ROOT,
    *,
    design_repo: Path | None = None,
    live_parity_sizes: Mapping[str, int] | None = None,
    verify_git_revision: bool = True,
) -> dict[str, Any]:
    """Qualify actual selected live/saved-unit and world-map capacities vs Grado campaign peaks (4926871305)."""
    repo_root = repo_root.resolve()
    bmsave_h = repo_root / "include/bmsave.h"
    worldmap_h = repo_root / "include/worldmap.h"
    bmsave_gmap_c = repo_root / "src/bmsave-gmap.c"
    for p in (bmsave_h, worldmap_h, bmsave_gmap_c):
        if not p.is_file():
            raise M0bQualificationError(f"missing capacity-defining engine source: {p}")

    bmsave_src = bmsave_h.read_text(encoding="utf-8")
    worldmap_src = worldmap_h.read_text(encoding="utf-8")
    gmap_c_src = bmsave_gmap_c.read_text(encoding="utf-8")

    # 1. Parse save-unit, BWL, chapter-stats, and flag-array capacities from include/bmsave.h.
    def _parse_enum_or_macro(name: str) -> int:
        m = re.search(rf"\b{name}\s*=\s*(0x[0-9a-fA-F]+|\d+)", bmsave_src)
        if not m:
            m = re.search(rf"#define\s+{name}\s+(0x[0-9a-fA-F]+|\d+)", bmsave_src)
        if not m:
            raise M0bQualificationError(f"unable to parse {name} from {bmsave_h}")
        return _parse_c_int_literal(m.group(1))

    save_blue = _parse_enum_or_macro("UNIT_SAVE_AMOUNT_BLUE")
    save_red = _parse_enum_or_macro("UNIT_SAVE_AMOUNT_RED")
    save_green = _parse_enum_or_macro("UNIT_SAVE_AMOUNT_GREEN")
    bwl_num = _parse_enum_or_macro("BWL_ARRAY_NUM")
    win_num = _parse_enum_or_macro("WIN_ARRAY_NUM")

    game_save_body = _extract_c_struct_body(bmsave_src, "GameSaveBlock", bmsave_h)
    susp_save_body = _extract_c_struct_body(bmsave_src, "SuspendSaveBlock", bmsave_h)
    gmap_save_body = _extract_c_struct_body(bmsave_src, "GMapSaveInfo", bmsave_h)

    if not re.search(r"\bunits\s*\[\s*UNIT_SAVE_AMOUNT_BLUE\s*\]", game_save_body):
        raise M0bQualificationError("GameSaveBlock.units is not bound to UNIT_SAVE_AMOUNT_BLUE")
    for field, macro in (
        ("blueUnits", "UNIT_SAVE_AMOUNT_BLUE"),
        ("redUnits", "UNIT_SAVE_AMOUNT_RED"),
        ("greenUnits", "UNIT_SAVE_AMOUNT_GREEN"),
    ):
        if not re.search(rf"\b{field}\s*\[\s*{macro}\s*\]", susp_save_body):
            raise M0bQualificationError(f"SuspendSaveBlock.{field} is not bound to {macro}")

    m_perm_game = re.search(r"\bpermanentFlags\s*\[\s*(0x[0-9a-fA-F]+|\d+)\s*\]", game_save_body)
    m_perm_susp = re.search(r"\bpermanentFlags\s*\[\s*(0x[0-9a-fA-F]+|\d+)\s*\]", susp_save_body)
    m_chap_susp = re.search(r"\bchapterFlags\s*\[\s*(0x[0-9a-fA-F]+|\d+)\s*\]", susp_save_body)
    if not (m_perm_game and m_perm_susp and m_chap_susp):
        raise M0bQualificationError(f"unable to parse saved flag array bounds in {bmsave_h}")
    saved_perm_flag_bytes = min(
        _parse_c_int_literal(m_perm_game.group(1)),
        _parse_c_int_literal(m_perm_susp.group(1)),
    )
    saved_chap_flag_bytes = _parse_c_int_literal(m_chap_susp.group(1))

    # 2. Parse GMapSaveInfo bit/array capacities and live GMapData/OpenPaths capacities.
    m_save_nodes = re.search(r"\bnodes\s*\[\s*(0x[0-9a-fA-F]+|\d+)\s*\]", gmap_save_body)
    m_save_paths = re.search(r"\bpaths\s*\[\s*(0x[0-9a-fA-F]+|\d+)\s*\]", gmap_save_body)
    m_save_units = re.search(r"\bunits\s*\[\s*(0x[0-9a-fA-F]+|\d+)\s*\]", gmap_save_body)
    if not (m_save_nodes and m_save_paths and m_save_units):
        raise M0bQualificationError(f"unable to parse GMapSaveInfo array bounds in {bmsave_h}")
    save_gmap_node_slots = (_parse_c_int_literal(m_save_nodes.group(1)) * 8) // 2
    save_gmap_path_slots = _parse_c_int_literal(m_save_paths.group(1)) * 8
    save_gmap_unit_slots = _parse_c_int_literal(m_save_units.group(1))

    gmap_data_body = _extract_c_struct_body(worldmap_src, "GMapData", worldmap_h)
    open_paths_body = _extract_c_struct_body(worldmap_src, "OpenPaths", worldmap_h)
    m_live_wm_units = re.search(r"\bunits\s*\[\s*(0x[0-9a-fA-F]+|\d+)\s*\]", gmap_data_body)
    m_live_wm_nodes = re.search(r"\bnodes\s*\[\s*(0x[0-9a-fA-F]+|\d+)\s*\]", gmap_data_body)
    m_live_wm_paths = re.search(r"\bopenPaths\s*\[\s*(0x[0-9a-fA-F]+|\d+)\s*\]", open_paths_body)
    if not (m_live_wm_units and m_live_wm_nodes and m_live_wm_paths):
        raise M0bQualificationError(f"unable to parse GMapData/OpenPaths array bounds in {worldmap_h}")
    live_wm_units = _parse_c_int_literal(m_live_wm_units.group(1))
    live_wm_nodes = _parse_c_int_literal(m_live_wm_nodes.group(1))
    live_wm_paths = _parse_c_int_literal(m_live_wm_paths.group(1))

    # 3. Parse actual world-map serializer loop bounds from src/bmsave-gmap.c.
    def _loop_limit(func_name: str, var_name: str = "i", *, min_non_zero: bool = True) -> int:
        body = _extract_c_func_body(gmap_c_src, func_name, bmsave_gmap_c)
        bounds = [
            _parse_c_int_literal(m.group(1))
            for m in re.finditer(rf"for\s*\(\s*{var_name}\s*=\s*0\s*;\s*{var_name}\s*<\s*(0x[0-9a-fA-F]+|\d+)\s*;", body)
        ]
        if not bounds:
            raise M0bQualificationError(f"unable to parse loop bound in {func_name} ({bmsave_gmap_c})")
        # WriteWorldMapNodes first zeroes nodeFlags[0..7] before looping nodes[0..0x1d];
        # take the final loop bound which serializes the logical items.
        val = bounds[-1]
        if min_non_zero and val < 0:
            raise M0bQualificationError(f"invalid negative loop bound in {func_name}")
        return val

    write_wm_nodes = _loop_limit("WriteWorldMapNodes")
    read_wm_nodes = _loop_limit("ReadWorldMapNodes")
    read_wm_paths = _loop_limit("ReadWorldMapPaths")
    write_wm_units = _loop_limit("WriteWorldMapUnits")
    read_wm_units = _loop_limit("ReadWorldMapUnits")

    # Effective saved world-map capacities are bounded by live array, save struct storage, and both write/read loops.
    effective_wm_nodes = min(live_wm_nodes, save_gmap_node_slots, write_wm_nodes, read_wm_nodes)
    effective_wm_paths = min(live_wm_paths, save_gmap_path_slots, read_wm_paths)
    effective_wm_units = min(live_wm_units, save_gmap_unit_slots, write_wm_units, read_wm_units)

    # 4. Incorporate live ELF buffer capacities when linked ELFs were inspected.
    live_blue_slots: int | None = None
    live_red_slots: int | None = None
    live_green_slots: int | None = None
    if live_parity_sizes is not None:
        live_blue_slots = live_parity_sizes["gUnitArrayBlue"] // UNIT_STRUCT_BYTES
        live_red_slots = live_parity_sizes["gUnitArrayRed"] // UNIT_STRUCT_BYTES
        live_green_slots = live_parity_sizes["gUnitArrayGreen"] // UNIT_STRUCT_BYTES
        effective_blue = min(live_blue_slots, save_blue)
        effective_red = min(live_red_slots, save_red)
        effective_green = min(live_green_slots, save_green)
    else:
        effective_blue = save_blue
        effective_red = save_red
        effective_green = save_green

    # 5. Qualify against authoritative campaign peaks (Design-measured when --design-repo is provided).
    if design_repo is not None:
        peaks = measure_campaign_unit_and_worldmap_peaks(
            design_repo,
            repo_root=repo_root,
            verify_git_revision=verify_git_revision,
        )
    else:
        peaks = {"source": "baseline-floor", **REQUIRED_CAMPAIGN_PEAKS}

    req_blue = max(REQUIRED_CAMPAIGN_PEAKS["playable_blue"], int(peaks["playable_blue"]))
    req_red = max(REQUIRED_CAMPAIGN_PEAKS["peak_chapter_red"], int(peaks["peak_chapter_red"]))
    req_green = max(REQUIRED_CAMPAIGN_PEAKS["peak_chapter_green"], int(peaks["peak_chapter_green"]))
    req_nodes = max(REQUIRED_CAMPAIGN_PEAKS["worldmap_nodes"], int(peaks["worldmap_nodes"]))
    req_paths = max(REQUIRED_CAMPAIGN_PEAKS["worldmap_paths"], int(peaks["worldmap_paths"]))
    req_wm_units = max(REQUIRED_CAMPAIGN_PEAKS["worldmap_units"], int(peaks["worldmap_units"]))
    req_perm_bytes = REQUIRED_CAMPAIGN_PEAKS["saved_permanent_flag_bytes"]
    req_chap_bytes = REQUIRED_CAMPAIGN_PEAKS["saved_chapter_flag_bytes"]

    checks = (
        ("saved blue units (UNIT_SAVE_AMOUNT_BLUE)", effective_blue, req_blue),
        ("saved red units (UNIT_SAVE_AMOUNT_RED)", effective_red, req_red),
        ("saved green units (UNIT_SAVE_AMOUNT_GREEN)", effective_green, req_green),
        ("saved BWL character stats (BWL_ARRAY_NUM)", bwl_num, req_blue),
        ("saved chapter win stats (WIN_ARRAY_NUM)", win_num, req_nodes),
        ("saved world-map nodes (GMapData/GMapSaveInfo/bmsave-gmap.c)", effective_wm_nodes, req_nodes),
        ("saved world-map open paths (OpenPaths/GMapSaveInfo/bmsave-gmap.c)", effective_wm_paths, req_paths),
        ("saved world-map units (GMapSaveInfo.units/WriteWorldMapUnits/ReadWorldMapUnits)", effective_wm_units, req_wm_units),
        ("saved permanent flags (GameSaveBlock/SuspendSaveBlock.permanentFlags)", saved_perm_flag_bytes, req_perm_bytes),
        ("saved chapter flags (SuspendSaveBlock.chapterFlags)", saved_chap_flag_bytes, req_chap_bytes),
    )
    for label, capacity, required in checks:
        if capacity < required:
            raise M0bQualificationError(
                f"capacity shortfall for {label}: selected capacity {capacity} < required Grado campaign peak {required}"
            )

    return {
        "campaign_peaks": peaks,
        "units": {
            "blue": {
                "live_slots": live_blue_slots,
                "saved_slots": save_blue,
                "effective_saved_slots": effective_blue,
                "required_peak": req_blue,
                "headroom": effective_blue - req_blue,
            },
            "red": {
                "live_slots": live_red_slots,
                "saved_slots": save_red,
                "effective_saved_slots": effective_red,
                "required_peak": req_red,
                "headroom": effective_red - req_red,
            },
            "green": {
                "live_slots": live_green_slots,
                "saved_slots": save_green,
                "effective_saved_slots": effective_green,
                "required_peak": req_green,
                "headroom": effective_green - req_green,
            },
            "bwl_slots": bwl_num,
            "chapter_stat_slots": win_num,
        },
        "worldmap": {
            "nodes": {
                "live_slots": live_wm_nodes,
                "save_struct_slots": save_gmap_node_slots,
                "write_loop_slots": write_wm_nodes,
                "read_loop_slots": read_wm_nodes,
                "effective_saved_slots": effective_wm_nodes,
                "required_peak": req_nodes,
                "headroom": effective_wm_nodes - req_nodes,
            },
            "paths": {
                "live_slots": live_wm_paths,
                "save_struct_slots": save_gmap_path_slots,
                "read_loop_slots": read_wm_paths,
                "effective_saved_slots": effective_wm_paths,
                "required_peak": req_paths,
                "headroom": effective_wm_paths - req_paths,
            },
            "units": {
                "live_slots": live_wm_units,
                "save_struct_slots": save_gmap_unit_slots,
                "write_loop_slots": write_wm_units,
                "read_loop_slots": read_wm_units,
                "effective_saved_slots": effective_wm_units,
                "required_peak": req_wm_units,
                "headroom": effective_wm_units - req_wm_units,
            },
        },
        "flags": {
            "saved_permanent_flag_bytes": saved_perm_flag_bytes,
            "required_permanent_flag_bytes": req_perm_bytes,
            "saved_chapter_flag_bytes": saved_chap_flag_bytes,
            "required_chapter_flag_bytes": req_chap_bytes,
        },
    }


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


_COMPILER_TYPE_SIZE_CACHE: dict[Path, dict[str, int]] = {}


def _measure_compiler_linker_symbol_sizes(repo_root: Path = REPO_ROOT) -> dict[str, int]:
    """Query arm-none-eabi-gcc for exact aggregate sizes of zero-sized linker-provided symbols (4928256005).

    Linker-script PROVIDE symbols such as gGMData have st_size == 0 and interior aliases
    (e.g. gUnk_78 at +0xA4 = 164 B in linker/iwram.ld), so next-symbol span truncates
    sizeof(struct GMapData) (208 B). Derive exact aggregate sizes from compiler type info.
    """
    import tempfile

    repo_root = repo_root.resolve()
    cached = _COMPILER_TYPE_SIZE_CACHE.get(repo_root)
    if cached is not None:
        return dict(cached)

    arm_gcc = shutil.which("arm-none-eabi-gcc")
    arm_objcopy = shutil.which("arm-none-eabi-objcopy")
    if not arm_gcc or not arm_objcopy:
        raise M0bQualificationError(
            "arm-none-eabi-gcc and arm-none-eabi-objcopy are required to measure ARM aggregate sizes"
        )
    probe_c = (
        '#include "global.h"\n'
        '#include "worldmap.h"\n'
        'const u32 gM0bSizes[1] = {\n'
        '    (u32)sizeof(struct GMapData),\n'
        '};\n'
    )
    with tempfile.TemporaryDirectory(prefix="grado-m0b-sizeof-") as td:
        td_p = Path(td)
        src_p = td_p / "probe_sizes.c"
        obj_p = td_p / "probe_sizes.o"
        bin_p = td_p / "probe_sizes.bin"
        src_p.write_text(probe_c, encoding="ascii")
        cp = subprocess.run(
            [
                arm_gcc,
                "-mcpu=arm7tdmi",
                "-mthumb",
                "-mthumb-interwork",
                "-std=gnu11",
                "-fgnu89-inline",
                "-ffreestanding",
                "-DMODERN=1",
                "-DNONMATCHING=1",
                "-I",
                str(repo_root / "include"),
                "-I",
                str(repo_root),
                "-c",
                str(src_p),
                "-o",
                str(obj_p),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if cp.returncode != 0:
            raise M0bQualificationError(
                f"failed to query compiler aggregate sizes via {arm_gcc}: {cp.stderr or cp.stdout}"
            )
        cp_oc = subprocess.run(
            [arm_objcopy, "-O", "binary", "-j", ".rodata", str(obj_p), str(bin_p)],
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_oc.returncode != 0 or not bin_p.is_file() or bin_p.stat().st_size < 4:
            raise M0bQualificationError(
                f"failed to extract compiler aggregate sizes from {obj_p}: {cp_oc.stderr}"
            )
        (gmap_sz,) = struct.unpack_from("<I", bin_p.read_bytes(), 0)
    sizes = {
        "gGMData": int(gmap_sz),
    }
    _COMPILER_TYPE_SIZE_CACHE[repo_root] = sizes
    return dict(sizes)


def _read_elf_symbols(
    elf_path: Path,
    nm: str,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, tuple[int, int]]:
    # Authoritative ELF symbol extraction (4926643168, 4928256005, 4930281440):
    #   1. `nm -S -n` emits EVERY symbol with its exact ELF st_size, including zero-sized
    #      section-end symbols (__floating_end, __locale_bank_end) and linker PROVIDE
    #      symbols (gGMData, gPermanentFlagBits, gChapterFlagBits).
    #   2. Derive gPermanentFlagBits and gChapterFlagBits sizes directly from their owning
    #      linker boundaries (`gChapterFlagBits - gPermanentFlagBits` and
    #      `gGMData - gChapterFlagBits`), so any narrowed linker allocation is caught.
    #   3. Retain compiler type sizing (`sizeof(struct GMapData)`) only for `gGMData`,
    #      whose interior alias `gUnk_78` would otherwise truncate next-symbol span.
    syms: dict[str, tuple[int, int]] = {}
    proc_n = subprocess.run(
        [nm, "-S", "-n", str(elf_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    for line in proc_n.stdout.splitlines():
        parts = line.split()
        if len(parts) == 4:
            syms[parts[3]] = (int(parts[0], 16), int(parts[1], 16))
        elif len(parts) == 3 and parts[2] not in syms:
            syms[parts[2]] = (int(parts[0], 16), 0)
    for sym_name, end_sym in (
        ("gPermanentFlagBits", "gChapterFlagBits"),
        ("gChapterFlagBits", "gGMData"),
    ):
        if sym_name in syms and syms[sym_name][1] == 0:
            if end_sym not in syms or syms[end_sym][0] <= syms[sym_name][0]:
                raise M0bQualificationError(
                    f"{elf_path}: cannot derive linker boundary size for {sym_name} without {end_sym} > {sym_name}"
                )
            syms[sym_name] = (syms[sym_name][0], syms[end_sym][0] - syms[sym_name][0])
    if "gGMData" in syms and syms["gGMData"][1] == 0:
        compiler_sizes = _measure_compiler_linker_symbol_sizes(repo_root)
        if "gGMData" in compiler_sizes:
            syms["gGMData"] = (syms["gGMData"][0], compiler_sizes["gGMData"])
    return syms


def verify_elf_rom_binding(
    rom_path: Path,
    elf_path: Path,
    *,
    objcopy: str | None = None,
    rom_bytes: bytes | None = None,
    label: str = "",
    work_dir: Path | None = None,
) -> bytes:
    """Bytewise bind a built .gba ROM to its paired .elf via objcopy across all PT_LOAD segments."""
    import tempfile

    objcopy_bin = objcopy or shutil.which("arm-none-eabi-objcopy") or "arm-none-eabi-objcopy"
    if not shutil.which(objcopy_bin) and not Path(objcopy_bin).is_file():
        raise M0bQualificationError(f"arm-none-eabi-objcopy is required for ELF-to-ROM binding: {objcopy_bin}")

    prefix = f"{label}: " if label else ""
    actual_rom = rom_bytes if rom_bytes is not None else rom_path.read_bytes()
    rom_size = len(actual_rom)
    tmp_parent = work_dir if work_dir is not None else rom_path.parent
    tmp_parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grado-elfbind-", dir=tmp_parent) as td:
        elf_bin_path = Path(td) / "from_elf.bin"
        cp = subprocess.run(
            [
                objcopy_bin,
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
                f"{prefix}objcopy failed on {elf_path}: {cp.stderr}"
            )
        elf_bin = elf_bin_path.read_bytes()
        if len(elf_bin) > rom_size:
            raise M0bQualificationError(
                f"{prefix}ELF binary image ({len(elf_bin)} B) exceeds ROM size ({rom_size} B)"
            )
        # modern_rom_header.py finalize stamps the GBA title/code/checksum
        # at 0xA0..0xBD after objcopy; verify_rom_header checks that exact
        # slice against the profile identity. Every other byte of the ROM
        # image must match the ELF binary verbatim.
        if (
            actual_rom[:0xA0] != elf_bin[:0xA0]
            or actual_rom[0xBE : len(elf_bin)] != elf_bin[0xBE:]
        ):
            raise M0bQualificationError(
                f"{prefix}ROM bytes do not match ELF {elf_path} (stale or mismatched ROM/ELF pair)"
            )
        tail = actual_rom[len(elf_bin) :]
        if tail and set(tail) - {0xFF, 0x00}:
            raise M0bQualificationError(
                f"{prefix}ROM padding past ELF end contains unexpected non-pad bytes"
            )
    return actual_rom


def check_built_roms(
    build_root: Path,
    *,
    repo_root: Path = REPO_ROOT,
    profiles: Sequence[str] = tuple(EXPECTED_RELEASE_PROFILES.keys()),
    config: str = "release",
    design_repo: Path | None = None,
    render_probe_passed: bool = False,
) -> dict[str, Any]:
    """Verify ROM/ELF identity, metadata, save epoch, Grado text, budgets, and 4-profile parity."""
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
        verify_elf_rom_binding(
            rom_path,
            elf_path,
            objcopy=objcopy,
            rom_bytes=rom_bytes,
            label=f"profile {prof}",
            work_dir=repo_root / "build",
        )

        sections = _read_elf_sections(elf_path, readelf)
        syms = _read_elf_symbols(elf_path, nm)

        rom_end = ROM_BASE
        upper_bank_end = LOCALE_BANK_BASE
        ewram_end = 0x02000000
        iwram_end = IWRAM_BASE
        for sec in sections:
            if "A" not in sec["flags"] or sec["size"] == 0:
                continue
            start, end = sec["addr"], sec["addr"] + sec["size"]
            if ROM_BASE <= start < ROM_32M_END:
                rom_end = max(rom_end, end)
                if start >= LOCALE_BANK_BASE:
                    upper_bank_end = max(upper_bank_end, end)
            elif 0x02000000 <= start < 0x02040000:
                ewram_end = max(ewram_end, end)
            elif IWRAM_BASE <= start < IWRAM_BASE + IWRAM_LIMIT_BYTES:
                iwram_end = max(iwram_end, end)

        if "__floating_end" not in syms:
            raise M0bQualificationError(
                f"profile {prof}: missing __floating_end linker symbol (required for 0x08C00000 lower-region qualification)"
            )
        floating_end = syms["__floating_end"][0]
        if not (ROM_BASE <= floating_end <= FLOATING_ROM_LIMIT):
            raise M0bQualificationError(
                f"profile {prof}: __floating_end 0x{floating_end:08X} exceeds lower floating limit 0x{FLOATING_ROM_LIMIT:08X}"
            )
        if "__locale_bank_end" in syms:
            upper_bank_end = max(upper_bank_end, syms["__locale_bank_end"][0])

        rom_used = rom_end - ROM_BASE
        rom_free = ROM_32M_BYTES - rom_used
        lower_floating_used = floating_end - ROM_BASE
        lower_floating_free = FLOATING_ROM_LIMIT - floating_end
        upper_bank_used = upper_bank_end - LOCALE_BANK_BASE
        upper_bank_free = ROM_32M_END - upper_bank_end
        ewram_used = ewram_end - 0x02000000
        iwram_used = iwram_end - IWRAM_BASE
        stack_headroom = IWRAM_SP_USR - iwram_end

        if rom_used > ROM_32M_BYTES:
            raise M0bQualificationError(f"profile {prof}: ROM used {rom_used} exceeds 32 MiB")
        if lower_floating_free < LOWER_FLOATING_CODE_RESERVE_BYTES:
            raise M0bQualificationError(
                f"profile {prof}: lower floating ROM headroom {lower_floating_free} B "
                f"(__floating_end=0x{floating_end:08X} vs 0x{FLOATING_ROM_LIMIT:08X}) "
                f"< required code/event reserve {LOWER_FLOATING_CODE_RESERVE_BYTES} B"
            )
        if upper_bank_free < M1_TO_M8_REMAINING_ROM_RESERVE_BYTES:
            raise M0bQualificationError(
                f"profile {prof}: upper 32 MiB ROM bank headroom {upper_bank_free} B "
                f"< required M1-M8 reserve {M1_TO_M8_REMAINING_ROM_RESERVE_BYTES} B"
            )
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
            "floating_end": f"0x{floating_end:08X}",
            "lower_floating_used_bytes": lower_floating_used,
            "lower_floating_free_bytes": lower_floating_free,
            "upper_bank_used_bytes": upper_bank_used,
            "upper_bank_free_bytes": upper_bank_free,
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

    saved_capacities = check_saved_unit_and_worldmap_capacities(
        repo_root=repo_root,
        design_repo=design_repo,
        live_parity_sizes=parity_ref,
    )

    full_corpus_storage: dict[str, Any] | None = None
    design_source_verified: dict[str, Any] | None = None
    pending_deterministic: list[str] = []
    if design_repo is not None:
        full_corpus_storage = measure_full_corpus_message_storage(design_repo, repo_root=repo_root)
        design_source_verified = full_corpus_storage.get("_design_source")
        for prof, pdata in per_profile.items():
            breakdown = compute_profile_full_corpus_storage(prof, full_corpus_storage)
            corpus_bytes = breakdown["total_storage_bytes"]
            lower_needed = breakdown["lower_floating_bytes"]
            upper_needed = breakdown["upper_locale_bank_bytes"]
            lower_after = pdata["lower_floating_free_bytes"] - lower_needed
            upper_after = pdata["upper_bank_free_bytes"] - upper_needed
            # Aggregate remaining ROM headroom is the sum of both regional reserves (4930281506),
            # never subtracting lower-floating English bytes a second time from the upper bank.
            after_corpus_free = lower_after + upper_after
            pdata["full_corpus_message_storage_bytes"] = corpus_bytes
            pdata["full_corpus_storage_breakdown"] = breakdown
            pdata["lower_floating_free_after_full_corpus_bytes"] = lower_after
            pdata["upper_bank_free_after_full_corpus_bytes"] = upper_after
            pdata["rom_free_after_full_corpus_bytes"] = after_corpus_free
            if lower_after < LOWER_FLOATING_CODE_RESERVE_BYTES:
                raise M0bQualificationError(
                    f"profile {prof}: lower floating ROM headroom after native English message storage "
                    f"({lower_after} B, __floating_end={pdata['floating_end']} vs 0x{FLOATING_ROM_LIMIT:08X}) "
                    f"< required lower-region code/event reserve {LOWER_FLOATING_CODE_RESERVE_BYTES} B"
                )
            if upper_after < M1_TO_M8_REMAINING_ROM_RESERVE_BYTES:
                raise M0bQualificationError(
                    f"profile {prof}: upper 32 MiB locale bank headroom after full-corpus localized catalogs "
                    f"({upper_after} B) < required M1-M8 reserve {M1_TO_M8_REMAINING_ROM_RESERVE_BYTES} B"
                )
            if after_corpus_free < M1_TO_M8_REMAINING_ROM_RESERVE_BYTES:
                raise M0bQualificationError(
                    f"profile {prof}: ROM headroom after full-corpus message storage "
                    f"({after_corpus_free} B) < required M1-M8 reserve "
                    f"{M1_TO_M8_REMAINING_ROM_RESERVE_BYTES} B"
                )
    else:
        pending_deterministic.append(
            "full-corpus campaign/support/ending message storage and Design-measured unit/world-map peaks "
            "(supply --design-repo <path> to measure all authoritative manuscripts and chapter specs)"
        )
    if not render_probe_passed:
        pending_deterministic.append(
            "real Grado System/Talk native rendering probe for dialogue, controls, and portraits "
            "(run check-render or check-all)"
        )

    return {
        "go_decision": "conditional-primary",
        "deterministic_checks_passed": not pending_deterministic,
        "full_corpus_storage_measured": full_corpus_storage is not None,
        "design_source": design_source_verified,
        "render_probe_passed": render_probe_passed,
        "saved_capacities": saved_capacities,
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
    sub.add_parser("check-render", help="Compile and run bounded native Grado System/Talk rendering probe.")
    p_cap = sub.add_parser("check-capacities", help="Verify saved-unit and world-map capacities vs Grado campaign peaks.")
    p_cap.add_argument("--design-repo", type=Path, default=None)
    p_roms = sub.add_parser("check-roms", help="Verify ROM/RAM/stack budgets and 4-profile parity on linked ELFs.")
    p_roms.add_argument("--build-root", type=Path, required=True)
    p_roms.add_argument("--config", default="release")
    p_roms.add_argument("--design-repo", type=Path, default=None)
    p_all = sub.add_parser("check-all", help="Run profile, corpus, native render probe, and linked-ROM M0B checks.")
    p_all.add_argument("--build-root", type=Path, default=None)
    p_all.add_argument("--config", default="release")
    p_all.add_argument("--design-repo", type=Path, default=None)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-profiles":
            out = check_profiles()
        elif args.cmd == "check-corpus":
            out = check_corpus_and_glyphs()
        elif args.cmd == "check-render":
            out = check_native_render_probe()
        elif args.cmd == "check-capacities":
            out = check_saved_unit_and_worldmap_capacities(design_repo=args.design_repo)
        elif args.cmd == "check-roms":
            out = check_built_roms(
                args.build_root,
                config=args.config,
                design_repo=args.design_repo,
                render_probe_passed=False,
            )
        else:
            render_rep = check_native_render_probe()
            out = {
                "profiles": check_profiles(),
                "corpus": check_corpus_and_glyphs(),
                "capacities": check_saved_unit_and_worldmap_capacities(design_repo=args.design_repo),
                "render_probe": render_rep,
            }
            if args.build_root is not None:
                out["roms"] = check_built_roms(
                    args.build_root,
                    config=args.config,
                    design_repo=args.design_repo,
                    render_probe_passed=True,
                )
    except M0bQualificationError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
