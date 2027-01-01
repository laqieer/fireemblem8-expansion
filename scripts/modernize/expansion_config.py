#!/usr/bin/env python3
"""Central expansion framework configuration/identity tool (issue #8).

Owns the validation and resolution logic for config.mk's semantic version
and GBA ROM identity fields, plus the two values config.mk cannot express
by itself: the deterministic build commit and the config identity
fingerprint. This is the single source of truth consumed by:

  * modern.mk (via the `resolve` and `generate` subcommands) to validate
    every modern build before any C/assembly compilation or linking, and to
    feed `-D` command-line defines for include/expansion_config.h.
  * scripts/modernize/finalize_rom_header.py, which patches a built ROM's
    header identity fields and regenerates the checksum from the same
    generated expansion_build_metadata.json.
  * scripts/modernize/verify_rom_header.py, which verifies both the header
    and the embedded ExpansionMetadata record (see
    include/expansion_metadata.h) against that same JSON.

Uses only Python stdlib and repository-owned validation modules. The selected
asset manifest is resolved here so enabled custom-spell inventory/resource
digests cannot diverge from the generated runtime package.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, Optional, Tuple

# scripts/localization/schema.py is the single source of truth for the
# stable locale id list (issue #18 sprint 1); this tool only validates and
# encodes EXPANSION_ENABLED_LOCALES/EXPANSION_DEFAULT_LOCALE/
# EXPANSION_PSEUDO_LOCALE against that same list, never a private copy.
_REPO_ROOT_FOR_LOCALE_SCHEMA = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT_FOR_LOCALE_SCHEMA) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT_FOR_LOCALE_SCHEMA))
from scripts.localization import schema as locale_schema  # noqa: E402

# --- Field constraints (see docs/config_identity.md) -----------------------

ASCII_MIN = 0x20
ASCII_MAX = 0x7E

ROM_TITLE_MAX_LEN = 12
ROM_GAME_CODE_LEN = 4
ROM_MAKER_CODE_LEN = 2
ROM_REVISION_MIN = 0
ROM_REVISION_MAX = 255
VERSION_COMPONENT_MIN = 0
VERSION_COMPONENT_MAX = 255

# The save-compatibility epoch/key is stored as a u16 in
# include/save_format.h's ExpansionSaveMeta record.
SAVE_COMPAT_EPOCH_MIN = 0
SAVE_COMPAT_EPOCH_MAX = 0xFFFF

# Starter-feature opt-in flags (issue #6) are strict 0/1 build switches:
# any other value (-1, 2, text) is rejected with an actionable message.
FEATURE_FLAG_MIN = 0
FEATURE_FLAG_MAX = 1

# Item ID cap boundary the issue #6 starter *content* flag depends on.
# scripts/generated_data/idspace.py owns these numbers (ITEM domain
# `default_cap` / `ITEM_EXPANSION_FIRST`); they are restated here because
# this tool is deliberately import-free (it runs as a bare script from
# modern.mk, not as a package module). scripts/modernize/tests/
# test_expansion_config.py asserts the two definitions stay equal, so a
# future cap change cannot silently desynchronize them.
ITEM_ID_DEFAULT_CAP = 0xCD
ITEM_ID_EXPANSION_FIRST = 0xCE

# Named ROM sizes, matching modern.mk's MODERN_ROM_SIZE values.
NAMED_ROM_SIZES = {"16M": 16 * 1024 * 1024, "32M": 32 * 1024 * 1024}

SUPPORTED_PRESETS = ("debug", "release")
SUPPORTED_ABIS = ("aapcs", "apcs-gnu")

# A build id override must look like a git commit SHA (or short prefix):
# hex digits only. This rejects timestamps, branch names, and arbitrary
# strings, matching the "never a timestamp or branch name" requirement.
BUILD_ID_OVERRIDE_PATTERN = re.compile(r"^[0-9a-fA-F]{4,40}$")

# First N hex characters of a SHA-256 digest used as the config fingerprint.
FINGERPRINT_LEN = 16

DEFAULT_VANILLA_ROM_TITLE = "FIREEMBLEM2E"
DEFAULT_VANILLA_ROM_GAME_CODE = "BE8E"
FLASHCART_SAFE_DEFAULT_ROM_TITLE = "FE8EXPANSION"
FLASHCART_SAFE_DEFAULT_ROM_GAME_CODE = "BE8X"
# Game codes matched by ez-flash/omega-kernel Check_Fire_Emblem() (GBApatch.c).
FLASHCART_VANILLA_FE_GAME_CODES = (
    "AFEJ",
    "AFEC",
    "AE7J",
    "AE7E",
    "AE7X",
    "AE7Y",
    "BE8J",
    "BE8E",
    "BE8P",
)
FLASHCART_VANILLA_FE_ROM_TITLES = (
    "FIREEMBLEM6",
    "FIREEMBLEM7",
    "FIREEMBLEME",
    "FIREEMBLEM2J",
    "FIREEMBLEM2E",
    "FIREEMBLEM2P",
)

CUSTOM_SPELL_EFFECT_RUNTIME_ABI = 1
CUSTOM_SPELL_EFFECT_EMPTY_DIGEST = hashlib.sha256(b"").hexdigest()

# config.mk's fixed set of simple scalar assignments this tool understands.
CONFIG_MK_KEYS = (
    "EXPANSION_VERSION_MAJOR",
    "EXPANSION_VERSION_MINOR",
    "EXPANSION_VERSION_PATCH",
    "EXPANSION_ROM_TITLE",
    "EXPANSION_ROM_GAME_CODE",
    "EXPANSION_ROM_MAKER_CODE",
    "EXPANSION_ROM_REVISION",
    "EXPANSION_BUILD_ID",
    "EXPANSION_SAVE_COMPAT_EPOCH",
    "EXPANSION_ENABLED_LOCALES",
    "EXPANSION_DEFAULT_LOCALE",
    "EXPANSION_PSEUDO_LOCALE",
)
# Optional feature/policy keys. Unlike CONFIG_MK_KEYS these are not required
# to be present: a config.mk (or synthetic fixture) that omits one receives
# that setting's documented default. This keeps new optional settings from
# forcing unrelated synthetic fixtures to duplicate the complete config.
CONFIG_MK_FEATURE_KEYS = (
    "EXPANSION_MECHANICS_HOOKS",
    "EXPANSION_MECHANICS_SAMPLE",
    "EXPANSION_DANGER_OVERLAY_MENU",
    "EXPANSION_BLUE_PHASE_DELEGATE",
    "EXPANSION_STARTER_CONTENT",
    "EXPANSION_AOE_REFERENCE",
    "EXPANSION_CUSTOM_SPELL_EFFECTS",
    "EXPANSION_LOCALIZED_TEXT_AUTO_WRAP",
    "EXPANSION_CASUAL_MODE",
    "EXPANSION_HQ_MIXER",
    "EXPANSION_AUTOPLAY_STRATEGIES",
    "EXPANSION_AUTOPLAY_PLANNER",
    "EXPANSION_DISABLE_AUTOSAVE",
    "EXPANSION_FLASHCART_SAFE_HEADER",
    "EXPANSION_EZFLASH_OMEGA",
    "EXPANSION_UNIT_STAT_DEBUG_MENU",
    "EXPANSION_MUZAIPIXEL_FALLBACK",
    "EXPANSION_STORY_AUTOPLAY",
    "EXPANSION_BGM_CONTINUATION_POLICY",
)

BGM_CONTINUATION_POLICIES = ("preserve", "resume", "restart")

_ASSIGNMENT_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*[:?+]?=\s*(.*?)\s*$")


class ConfigError(ValueError):
    """A configuration value is invalid, or an incompatible combination was given."""


def load_project_selection(
    repo_root: Path, project: str, project_profile: Optional[str] = None
) -> dict:
    if not isinstance(project, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_-]*", project
    ):
        raise ConfigError("FE8_PROJECT must be a project directory name or default")
    if project == "default":
        if project_profile not in (None, "default"):
            raise ConfigError("FE8_PROJECT=default requires FE8_PROJECT_PROFILE=default")
        return {
            "project": "default", "profile": "default",
            "settings": {}, "asset_manifest": None,
        }
    if project_profile is not None and (
        not isinstance(project_profile, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", project_profile)
    ):
        raise ConfigError("FE8_PROJECT_PROFILE must be a profile name")
    command = [
        "make", "--no-print-directory", "-s", "-f", "project_selection.mk",
        "project-selection-config", f"FE8_PROJECT={project}",
    ]
    if project_profile is not None:
        command.append(f"FE8_PROJECT_PROFILE={project_profile}")
    environment = {
        key: value for key, value in os.environ.items()
        if key not in {
            "MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES",
            "FE8_PROJECT", "FE8_PROJECT_PROFILE",
        }
    }
    result = subprocess.run(
        command, cwd=repo_root, env=environment,
        text=True, capture_output=True,
    )
    if result.returncode:
        raise ConfigError(result.stderr.strip() or "project selection failed")
    try:
        selection = json.loads(result.stdout)
    except ValueError as exc:
        raise ConfigError("project declaration produced invalid selection JSON") from exc
    if (
        not isinstance(selection, dict)
        or set(selection) != {"project", "profile", "settings", "asset_manifest"}
        or selection["project"] != project
        or not isinstance(selection["profile"], str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", selection["profile"])
        or (project_profile is not None and selection["profile"] != project_profile)
        or not isinstance(selection["settings"], dict)
        or any(
            not isinstance(key, str) or not isinstance(value, str)
            for key, value in selection["settings"].items()
        )
        or (
            selection["asset_manifest"] is not None
            and (
                not isinstance(selection["asset_manifest"], str)
                or not selection["asset_manifest"]
            )
        )
    ):
        raise ConfigError("project declaration produced an inconsistent selection")
    return selection


def resolve_custom_spell_contract(
    repo_root, manifest_path, enabled, item_id_cap=None
):
    path = Path(manifest_path or "assets/manifest.json")
    if not path.is_absolute():
        path = Path(repo_root) / path
    if not path.is_file():
        if enabled:
            raise ConfigError(
                "EXPANSION_CUSTOM_SPELL_EFFECTS=1 requires a readable ASSET_MANIFEST"
            )
        return {
            "inventory_digest": CUSTOM_SPELL_EFFECT_EMPTY_DIGEST,
            "resource_digest": CUSTOM_SPELL_EFFECT_EMPTY_DIGEST,
        }
    if not enabled:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ConfigError(
                "cannot read ASSET_MANIFEST {}: {}".format(path, exc)
            ) from exc
        records = document.get("assets", []) if isinstance(document, dict) else []
        if any(
            isinstance(record, dict)
            and record.get("kind") == "custom-spell-effect"
            for record in records
        ):
            raise ConfigError(
                "custom-spell-effect record(s) require EXPANSION_CUSTOM_SPELL_EFFECTS=1"
            )
        return {
            "inventory_digest": CUSTOM_SPELL_EFFECT_EMPTY_DIGEST,
            "resource_digest": CUSTOM_SPELL_EFFECT_EMPTY_DIGEST,
        }
    try:
        from scripts.assets import custom_spell as custom_spell_assets
        from scripts.assets import manifest as asset_manifest_tool
        from scripts.generated_data.diagnostics import (
            GeneratedDataError,
            GeneratedDataValidationError,
        )
    except ImportError as exc:
        raise ConfigError(
            "custom spell asset validation modules are unavailable"
        ) from exc
    try:
        records = asset_manifest_tool.load_and_validate(
            str(path), 1, item_id_cap=item_id_cap
        )
        return custom_spell_assets.canonical_contract(records)
    except (
        GeneratedDataError,
        GeneratedDataValidationError,
        OSError,
        ValueError,
    ) as exc:
        raise ConfigError("invalid custom spell ASSET_MANIFEST: {}".format(exc)) from exc


# --- Field validation --------------------------------------------------------


def _is_ascii_printable(text: str) -> bool:
    return all(ASCII_MIN <= ord(ch) <= ASCII_MAX for ch in text)


def validate_title(title: str) -> str:
    if not isinstance(title, str) or not title:
        raise ConfigError("EXPANSION_ROM_TITLE must be a non-empty string")
    if len(title) > ROM_TITLE_MAX_LEN:
        raise ConfigError(
            f"EXPANSION_ROM_TITLE {title!r} is {len(title)} bytes; the GBA "
            f"header title field holds at most {ROM_TITLE_MAX_LEN} bytes"
        )
    if not _is_ascii_printable(title):
        raise ConfigError(f"EXPANSION_ROM_TITLE {title!r} must be printable ASCII")
    return title


def validate_game_code(code: str) -> str:
    if not isinstance(code, str) or len(code) != ROM_GAME_CODE_LEN:
        raise ConfigError(
            f"EXPANSION_ROM_GAME_CODE {code!r} must be exactly "
            f"{ROM_GAME_CODE_LEN} ASCII bytes"
        )
    if not _is_ascii_printable(code):
        raise ConfigError(f"EXPANSION_ROM_GAME_CODE {code!r} must be printable ASCII")
    return code


def validate_maker_code(code: str) -> str:
    if not isinstance(code, str) or len(code) != ROM_MAKER_CODE_LEN:
        raise ConfigError(
            f"EXPANSION_ROM_MAKER_CODE {code!r} must be exactly "
            f"{ROM_MAKER_CODE_LEN} ASCII bytes"
        )
    if not _is_ascii_printable(code):
        raise ConfigError(f"EXPANSION_ROM_MAKER_CODE {code!r} must be printable ASCII")
    return code


def validate_revision(value) -> int:
    try:
        revision = int(str(value).strip(), 0)
    except (TypeError, ValueError) as error:
        raise ConfigError(f"EXPANSION_ROM_REVISION {value!r} is not an integer") from error
    if not (ROM_REVISION_MIN <= revision <= ROM_REVISION_MAX):
        raise ConfigError(
            f"EXPANSION_ROM_REVISION {revision} out of range "
            f"[{ROM_REVISION_MIN}, {ROM_REVISION_MAX}]"
        )
    return revision


def validate_save_compat_epoch(value) -> int:
    """Validate EXPANSION_SAVE_COMPAT_EPOCH (see include/save_format.h's
    FE8_EXPANSION_SAVE_COMPAT_EPOCH and docs/save_format.md). Deliberately a
    separate, independent value from the framework semantic version and the
    config fingerprint -- see config.mk's comment for exactly when to bump
    it."""
    try:
        epoch = int(str(value).strip(), 0)
    except (TypeError, ValueError) as error:
        raise ConfigError(
            f"EXPANSION_SAVE_COMPAT_EPOCH {value!r} is not an integer"
        ) from error
    if not (SAVE_COMPAT_EPOCH_MIN <= epoch <= SAVE_COMPAT_EPOCH_MAX):
        raise ConfigError(
            f"EXPANSION_SAVE_COMPAT_EPOCH {epoch} out of range "
            f"[{SAVE_COMPAT_EPOCH_MIN}, {SAVE_COMPAT_EPOCH_MAX}]"
        )
    return epoch


def _normalize_locale_list(value) -> Tuple[str, ...]:
    """Splits a comma-separated EXPANSION_ENABLED_LOCALES string (or accepts
    an already-iterable value, for programmatic callers/tests) into a plain
    tuple of trimmed, non-empty tokens -- no dedup/order/membership
    validation yet, that is validate_enabled_locales's job."""
    if isinstance(value, (list, tuple)):
        raw_items = list(value)
    else:
        text = str(value).strip()
        raw_items = [item.strip() for item in text.split(",")] if text else []
    return tuple(item for item in raw_items if item)


def validate_enabled_locales(value) -> Tuple[str, ...]:
    """Validate EXPANSION_ENABLED_LOCALES (see config.mk and
    scripts/localization/schema.py's LOCALE_IDS/CONFIGURABLE_LOCALES).

    Fails early (ConfigError) on: an empty list, any locale id outside the
    stable locale_schema.LOCALE_IDS set, a repeated locale id, a missing
    'en', or any locale not yet configurable. Japanese and Simplified Chinese
    are production-configurable; validate_locale_rom_size separately requires
    their builds to use the 32 MiB profile. On success, returns the enabled
    set normalized into the fixed stable-id order (locale_schema.LOCALE_IDS'
    order), independent of the input order, so two configs naming the same
    set in a different order are identical from here on (fingerprint
    included).
    """
    items = _normalize_locale_list(value)
    if not items:
        raise ConfigError("EXPANSION_ENABLED_LOCALES must not be empty")

    unknown = [item for item in items if item not in locale_schema.LOCALE_INDEX]
    if unknown:
        raise ConfigError(
            f"EXPANSION_ENABLED_LOCALES contains unknown locale id(s) {unknown!r}; "
            f"expected a subset of {locale_schema.LOCALE_IDS}"
        )

    seen = set()
    duplicates = []
    for item in items:
        if item in seen:
            duplicates.append(item)
        seen.add(item)
    if duplicates:
        raise ConfigError(
            f"EXPANSION_ENABLED_LOCALES contains duplicate locale id(s) {duplicates!r}"
        )

    if "en" not in seen:
        raise ConfigError("EXPANSION_ENABLED_LOCALES must include 'en'")

    unsupported = sorted(
        item for item in seen if item not in locale_schema.CONFIGURABLE_LOCALES
    )
    if unsupported:
        raise ConfigError(
            f"EXPANSION_ENABLED_LOCALES contains locale id(s) not yet configurable: "
            f"{unsupported!r}; expected a subset of "
            f"{locale_schema.CONFIGURABLE_LOCALES}. Other stable locale ids remain "
            f"reserved for future profiles"
        )

    return tuple(sorted(seen, key=lambda name: locale_schema.LOCALE_INDEX[name]))


def validate_default_locale(value, enabled_locales: Tuple[str, ...]) -> str:
    """Validate EXPANSION_DEFAULT_LOCALE: must be one of the stable locale
    ids, and must be a member of the already-validated `enabled_locales`
    set (a build can never default to a locale it does not enable)."""
    text = str(value).strip()
    if text not in locale_schema.LOCALE_INDEX:
        raise ConfigError(
            f"EXPANSION_DEFAULT_LOCALE {value!r} unknown; expected one of "
            f"{locale_schema.LOCALE_IDS}"
        )
    if text not in enabled_locales:
        raise ConfigError(
            f"EXPANSION_DEFAULT_LOCALE {text!r} must be included in "
            f"EXPANSION_ENABLED_LOCALES ({enabled_locales!r})"
        )
    return text


def validate_pseudo_locale(value, enabled_locales: Tuple[str, ...]) -> int:
    """Validate EXPANSION_PSEUDO_LOCALE: must be the literal string '0' or
    '1' (never a truthy-ish alternative like 'yes'/'true'/'2'), and must be
    exactly consistent with whether locale_schema.PSEUDO_LOCALE
    ('qps-ploc') is present in the already-validated `enabled_locales` set
    -- 1 requires qps-ploc enabled, 0 requires it not enabled. This keeps
    the flag from ever silently disagreeing with the enabled-locale set it
    describes."""
    text = str(value).strip()
    if text not in ("0", "1"):
        raise ConfigError(f"EXPANSION_PSEUDO_LOCALE {value!r} must be exactly '0' or '1'")
    flag = int(text)
    qps_enabled = locale_schema.PSEUDO_LOCALE in enabled_locales
    if flag == 1 and not qps_enabled:
        raise ConfigError(
            f"EXPANSION_PSEUDO_LOCALE=1 requires {locale_schema.PSEUDO_LOCALE!r} to be "
            f"present in EXPANSION_ENABLED_LOCALES ({enabled_locales!r})"
        )
    if flag == 0 and qps_enabled:
        raise ConfigError(
            f"EXPANSION_PSEUDO_LOCALE=0 but {locale_schema.PSEUDO_LOCALE!r} is present in "
            f"EXPANSION_ENABLED_LOCALES ({enabled_locales!r}); set EXPANSION_PSEUDO_LOCALE=1 "
            f"or remove it from EXPANSION_ENABLED_LOCALES"
        )
    return flag


def validate_bgm_continuation_policy(value) -> str:
    text = str(value).strip().lower()
    if text not in BGM_CONTINUATION_POLICIES:
        raise ConfigError(
            f"EXPANSION_BGM_CONTINUATION_POLICY {value!r} invalid; expected one of "
            f"{BGM_CONTINUATION_POLICIES}"
        )
    return text


def validate_locale_rom_size(
    enabled_locales: Tuple[str, ...], rom_size_bytes: int
) -> None:
    """Require the upper ROM bank for every real localized game profile."""
    real_locales = tuple(
        locale
        for locale in locale_schema.REAL_LOCALIZED_LOCALES
        if locale in enabled_locales
    )
    required_size = NAMED_ROM_SIZES["32M"]
    if real_locales and rom_size_bytes != required_size:
        raise ConfigError(
            f"EXPANSION_ENABLED_LOCALES enables localized game locale(s) "
            f"{real_locales!r}, which require MODERN_ROM_SIZE=32M "
            f"({required_size} bytes); got {rom_size_bytes} bytes. "
            f"Use MODERN_ROM_SIZE=32M or remove {real_locales!r}"
        )


def validate_feature_flag(name: str, value) -> int:
    """Validate a starter-feature opt-in flag (issue #6): strictly 0 or 1.

    Any other value -- a negative number, 2, or non-numeric text -- is
    rejected with a specific, actionable message, matching the rest of this
    tool's fail-before-writing-anything contract.
    """
    try:
        flag = int(str(value).strip(), 0)
    except (TypeError, ValueError) as error:
        raise ConfigError(
            f"{name} {value!r} is not an integer; expected 0 or 1"
        ) from error
    if not (FEATURE_FLAG_MIN <= flag <= FEATURE_FLAG_MAX):
        raise ConfigError(
            f"{name} {flag} out of range [{FEATURE_FLAG_MIN}, {FEATURE_FLAG_MAX}]; "
            f"expected 0 (off) or 1 (on)"
        )
    return flag


def validate_hq_mixer_profile(flag: int, enabled_locales: Tuple[str, ...]) -> None:
    """Keep the HQ mixer's fixed IWRAM reservation within its stack contract."""
    conflicting_locales = tuple(
        locale for locale in enabled_locales if locale in locale_schema.REAL_LOCALIZED_LOCALES
    )
    if flag and conflicting_locales:
        raise ConfigError(
            "EXPANSION_HQ_MIXER=1 cannot be combined with real localized-game "
            f"profiles {conflicting_locales!r}: the locale transform scratch and "
            "the HQ mixer's IWRAM code/buffer cannot both retain the required "
            "0x1000-byte user-stack floor. Use an en/qps-ploc profile or set "
            "EXPANSION_HQ_MIXER=0"
        )


def compute_locale_mask(enabled_locales: Tuple[str, ...]) -> int:
    """Bitmask over locale_schema.LOCALE_INDEX -- bit N set iff
    locale_schema.LOCALE_IDS[N] is enabled. Matches
    ExpansionLocale_IsEnabled()'s `FE8_EXPANSION_ENABLED_LOCALE_MASK &
    (1u << locale)` check in src/expansion_locale.c exactly."""
    mask = 0
    for name in enabled_locales:
        mask |= 1 << locale_schema.LOCALE_INDEX[name]
    return mask
def validate_item_id_cap(value) -> int:
    """Resolve the active item ID cap (modern.mk's FE8_ITEM_ID_CAP).

    An empty/None value means "not overridden", i.e. the committed default
    cap in include/id_space.h. Anything else must be an integer in
    [0, 0xFF] (the item ID storage width, see
    scripts/generated_data/idspace.py's item domain).
    """
    if value in (None, ""):
        return ITEM_ID_DEFAULT_CAP
    try:
        cap = int(str(value).strip(), 0)
    except (TypeError, ValueError) as error:
        raise ConfigError(
            f"FE8_ITEM_ID_CAP {value!r} is not an integer"
        ) from error
    if not (0 <= cap <= 0xFF):
        raise ConfigError(
            f"FE8_ITEM_ID_CAP 0x{cap:X} out of range [0x00, 0xFF]; the item ID "
            f"storage width is 8 bits (see scripts/generated_data/idspace.py)"
        )
    return cap


def validate_feature_flags(mechanics_hooks, mechanics_sample, danger_overlay_menu,
                           starter_content=0, item_id_cap=None):
    """Validate the three starter-feature flags plus their one dependency.

    The sample mechanic can only be registered through the mechanics hook
    registry, so EXPANSION_MECHANICS_SAMPLE=1 with EXPANSION_MECHANICS_HOOKS=0
    is a contradiction and is rejected here (an actionable error), rather than
    silently linking a sample with no registry to register it into.
    """
    hooks = validate_feature_flag("EXPANSION_MECHANICS_HOOKS", mechanics_hooks)
    sample = validate_feature_flag("EXPANSION_MECHANICS_SAMPLE", mechanics_sample)
    danger = validate_feature_flag("EXPANSION_DANGER_OVERLAY_MENU", danger_overlay_menu)
    content = validate_feature_flag("EXPANSION_STARTER_CONTENT", starter_content)
    cap = validate_item_id_cap(item_id_cap)
    if sample and not hooks:
        raise ConfigError(
            "EXPANSION_MECHANICS_SAMPLE=1 requires EXPANSION_MECHANICS_HOOKS=1: "
            "the sample mechanic is registered through the mechanics hook "
            "registry, which is not linked when EXPANSION_MECHANICS_HOOKS=0"
        )
    if content and not hooks:
        raise ConfigError(
            "EXPANSION_STARTER_CONTENT=1 requires EXPANSION_MECHANICS_HOOKS=1: "
            "the bundled content item's mechanic is registered through the "
            "mechanics hook registry, which is not linked when "
            "EXPANSION_MECHANICS_HOOKS=0"
        )
    if content and cap < ITEM_ID_EXPANSION_FIRST:
        raise ConfigError(
            f"EXPANSION_STARTER_CONTENT=1 requires an expanded item ID cap: the "
            f"bundled content item is ITEM_EXPANSION_CE "
            f"(0x{ITEM_ID_EXPANSION_FIRST:02X}) and the active cap is "
            f"0x{cap:02X}; build with FE8_ITEM_ID_CAP=0x"
            f"{ITEM_ID_EXPANSION_FIRST:02X} (or higher)"
        )
    return hooks, sample, danger, content


def validate_rom_size(value) -> int:
    text = str(value).strip()
    named = NAMED_ROM_SIZES.get(text.upper())
    if named is not None:
        return named
    try:
        size = int(text, 0)
    except ValueError as error:
        allowed = ", ".join(sorted(NAMED_ROM_SIZES))
        raise ConfigError(
            f"MODERN_ROM_SIZE {value!r} invalid; expected one of "
            f"[{allowed}] or an exact byte count"
        ) from error
    if size not in NAMED_ROM_SIZES.values():
        allowed = ", ".join(sorted(NAMED_ROM_SIZES))
        raise ConfigError(
            f"MODERN_ROM_SIZE {value!r} ({size} bytes) is not a supported "
            f"size; expected one of [{allowed}]"
        )
    return size


def _validate_version_component(name: str, value) -> int:
    try:
        component = int(str(value).strip(), 0)
    except (TypeError, ValueError) as error:
        raise ConfigError(f"{name} {value!r} is not an integer") from error
    if not (VERSION_COMPONENT_MIN <= component <= VERSION_COMPONENT_MAX):
        raise ConfigError(
            f"{name} {component} out of range "
            f"[{VERSION_COMPONENT_MIN}, {VERSION_COMPONENT_MAX}]"
        )
    return component


def validate_version(major, minor, patch) -> Tuple[int, int, int]:
    return (
        _validate_version_component("EXPANSION_VERSION_MAJOR", major),
        _validate_version_component("EXPANSION_VERSION_MINOR", minor),
        _validate_version_component("EXPANSION_VERSION_PATCH", patch),
    )


def validate_preset(preset: str) -> str:
    if preset not in SUPPORTED_PRESETS:
        raise ConfigError(
            f"MODERN_CONFIG {preset!r} unsupported; expected one of {SUPPORTED_PRESETS}"
        )
    return preset


def validate_abi(abi: str) -> str:
    if abi not in SUPPORTED_ABIS:
        raise ConfigError(f"MODERN_ABI {abi!r} unsupported; expected one of {SUPPORTED_ABIS}")
    return abi


def validate_text_shift(value) -> int:
    text = str(value).strip()
    try:
        shift = int(text, 0)
    except ValueError as error:
        raise ConfigError(f"MODERN_TEXT_SHIFT {value!r} is not a valid number") from error
    if shift % 4 != 0:
        raise ConfigError(f"MODERN_TEXT_SHIFT {value!r} must be 4-byte aligned")
    return shift


def validate_build_id_override(value: Optional[str]) -> Optional[str]:
    if value in (None, ""):
        return None
    if not BUILD_ID_OVERRIDE_PATTERN.fullmatch(value):
        raise ConfigError(
            f"EXPANSION_BUILD_ID {value!r} must be 4-40 hex characters (a git "
            f"commit SHA or SHA prefix); timestamps and branch names are not allowed"
        )
    return value.lower()


# --- config.mk parsing -------------------------------------------------------


def parse_config_mk(path: Path) -> Dict[str, str]:
    """Parse config.mk's simple `KEY := VALUE` / `KEY ?= VALUE` assignments.

    Only the fixed, documented set of scalar identity/version keys is
    recognized (CONFIG_MK_KEYS); config.mk must keep these as simple literal
    assignments with no Make function calls or variable references, so this
    tiny parser -- deliberately not a full Make evaluator -- stays correct.
    Comments (#...) and blank lines are ignored.
    """
    if not path.is_file():
        raise ConfigError(f"config.mk not found: {path}")
    values: Dict[str, str] = {}
    text = path.read_text(encoding="utf-8")
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        match = _ASSIGNMENT_RE.match(line)
        if not match:
            continue
        key, value = match.group(1), match.group(2)
        if key in CONFIG_MK_KEYS or key in CONFIG_MK_FEATURE_KEYS:
            values[key] = value
    missing = [key for key in CONFIG_MK_KEYS if key not in values]
    if missing:
        raise ConfigError(f"{path} is missing required assignment(s): {', '.join(missing)}")
    return values


# --- Build commit / fingerprint resolution -----------------------------------


def resolve_build_commit(override: Optional[str], repo_root: Path) -> str:
    """Resolve the embedded build commit id.

    Precedence: an explicit override always wins (validate with
    validate_build_id_override first). Otherwise, fall back to `git
    rev-parse HEAD` run from repo_root, which resolves identically for a
    normal branch checkout or a detached HEAD (e.g. a CI checkout of a
    tag/PR merge commit) -- but *only* when `repo_root` is itself bound to
    its own `.git` metadata (a real repository root). `git rev-parse` is
    never invoked otherwise: git's own upward directory discovery would
    silently walk up to and adopt an unrelated *outer* repository's HEAD
    as this candidate's build identity when `repo_root` is a non-git tree
    (e.g. an extracted release archive) nested inside someone else's
    checkout -- a latent identity-confusion bug (issue #9 remediation).
    If no git metadata is bound to `repo_root` at all (a source archive
    with no .git entry of its own, or git itself missing/failing), fall
    back to the fixed deterministic sentinel "unknown" -- never a
    timestamp, branch name, host path, or an outer/ancestor repository's
    identity.
    """
    if override:
        return override
    repo_root = Path(repo_root)
    if not (repo_root / ".git").exists():
        return "unknown"
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return "unknown"
    if result.returncode != 0:
        return "unknown"
    sha = result.stdout.strip()
    if not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
        return "unknown"
    return sha.lower()


def compute_version_packed(major: int, minor: int, patch: int) -> int:
    return ((major & 0xFF) << 16) | ((minor & 0xFF) << 8) | (patch & 0xFF)


def format_version_string(major: int, minor: int, patch: int) -> str:
    return f"{major}.{minor}.{patch}"


def compute_fingerprint(fields: dict) -> str:
    """Deterministic config identity fingerprint over compatibility-relevant
    settings (see docs/config_identity.md for exactly which settings are
    considered compatibility-relevant, and why). Returns the first
    FINGERPRINT_LEN hex characters of a SHA-256 digest over a canonical
    (sorted-key, fixed-separator) JSON encoding of `fields`, so identical
    inputs always produce the same fingerprint on any host.
    """
    canonical = json.dumps(fields, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return digest[:FINGERPRINT_LEN]


# --- Resolved identity --------------------------------------------------------


@dataclass
class ExpansionIdentity:
    version_major: int
    version_minor: int
    version_patch: int
    rom_title: str
    rom_game_code: str
    rom_maker_code: str
    rom_revision: int
    rom_size_bytes: int
    config_preset: str
    abi: str
    text_shift: int
    build_commit: str
    save_compat_epoch: int
    enabled_locales: Tuple[str, ...] = ()
    default_locale: str = locale_schema.DEFAULT_LOCALE
    pseudo_locale_enabled: int = 0
    mechanics_hooks: int = 0
    mechanics_sample: int = 0
    danger_overlay_menu: int = 0
    blue_phase_delegate: int = 0
    starter_content: int = 0
    aoe_reference: int = 0
    custom_spell_effects: int = 0
    custom_spell_effect_runtime_abi: int = 0
    custom_spell_effect_inventory_digest: str = CUSTOM_SPELL_EFFECT_EMPTY_DIGEST
    custom_spell_effect_resource_budget_digest: str = CUSTOM_SPELL_EFFECT_EMPTY_DIGEST
    localized_text_auto_wrap: int = 0
    casual_mode: int = 0
    hq_mixer: int = 0
    autoplay_strategies: int = 0
    bgm_continuation_policy: str = "preserve"
    item_id_cap: int = ITEM_ID_DEFAULT_CAP
    config_fingerprint: str = field(default="")
    autoplay_planner: int = 0
    def __post_init__(self) -> None:
        """Selection and flashcart flags stay outside the positional constructor."""
        self.project: str = "default"
        self.project_profile: str = "default"
        self.rom_title_masked: bool = False
        self.rom_game_code_masked: bool = False
        self.disable_autosave: int = 0
        self.flashcart_safe_header: int = 0
        self.ezflash_omega: int = 0
        self.unit_stat_debug_menu: int = 0
        self.muzaipixel_fallback: int = 1
        self.story_autoplay: int = 1

    @property
    def version_string(self) -> str:
        return format_version_string(self.version_major, self.version_minor, self.version_patch)

    @property
    def version_packed(self) -> int:
        return compute_version_packed(self.version_major, self.version_minor, self.version_patch)

    @property
    def enabled_locale_mask(self) -> int:
        return compute_locale_mask(self.enabled_locales)

    @property
    def default_locale_id(self) -> int:
        return locale_schema.LOCALE_INDEX[self.default_locale]

    def fingerprint_fields(self) -> dict:
        """Compatibility-relevant settings folded into the config fingerprint:
        semantic version, ABI, ROM size, link-time text shift, ROM identity,
        the debug/release preset, (issue #18 sprint 1) the normalized
        enabled-locale set/default locale/pseudo-locale flag, and optional
        feature/policy settings (so toggling any behavior flag or locale
        setting changes the fingerprint). Deliberately does NOT
        include save_compat_epoch: that field has its own independent,
        narrower bump policy (see config.mk) and must never change merely
        because a locale or feature-flag setting changed -- proven by
        scripts/modernize/tests/test_expansion_config.py. See
        docs/config_identity.md and docs/starter_features.md."""
        features = {
            "mechanics_hooks": self.mechanics_hooks,
            "mechanics_sample": self.mechanics_sample,
            "danger_overlay_menu": self.danger_overlay_menu,
            "blue_phase_delegate": self.blue_phase_delegate,
            "starter_content": self.starter_content,
            "aoe_reference": self.aoe_reference,
            "localized_text_auto_wrap": self.localized_text_auto_wrap,
            "casual_mode": self.casual_mode,
            "hq_mixer": self.hq_mixer,
            "autoplay_strategies": self.autoplay_strategies,
            "autoplay_planner": self.autoplay_planner,
        }
        if self.disable_autosave:
            features["disable_autosave"] = self.disable_autosave
        if self.flashcart_safe_header:
            features["flashcart_safe_header"] = self.flashcart_safe_header
        if self.ezflash_omega:
            features["ezflash_omega"] = self.ezflash_omega
        if self.unit_stat_debug_menu:
            features["unit_stat_debug_menu"] = self.unit_stat_debug_menu
        if not self.muzaipixel_fallback:
            features["muzaipixel_fallback"] = 0
        if not self.story_autoplay:
            features["story_autoplay"] = 0
        fields = {
            "version": [self.version_major, self.version_minor, self.version_patch],
            "abi": self.abi,
            "config_preset": self.config_preset,
            "rom_size_bytes": self.rom_size_bytes,
            "text_shift": self.text_shift,
            "rom_title": self.rom_title,
            "rom_game_code": self.rom_game_code,
            "rom_maker_code": self.rom_maker_code,
            "rom_revision": self.rom_revision,
            "enabled_locales": list(self.enabled_locales),
            "default_locale": self.default_locale,
            "pseudo_locale_enabled": self.pseudo_locale_enabled,
            "features": features,
            "bgm_continuation_policy": self.bgm_continuation_policy,
            "item_id_cap": self.item_id_cap,
        }
        if self.custom_spell_effects:
            features["custom_spell_effects"] = self.custom_spell_effects
            fields["custom_spell_effect_contract"] = {
                "runtime_abi": self.custom_spell_effect_runtime_abi,
                "inventory_digest": self.custom_spell_effect_inventory_digest,
                "resource_budget_digest": self.custom_spell_effect_resource_budget_digest,
            }
        if self.project != "default":
            fields["project"] = self.project
            fields["project_profile"] = self.project_profile
        return fields

    def to_dict(self) -> dict:
        data = asdict(self)
        if self.project != "default":
            data["project"] = self.project
            data["project_profile"] = self.project_profile
        data["disable_autosave"] = self.disable_autosave
        data["flashcart_safe_header"] = self.flashcart_safe_header
        data["ezflash_omega"] = self.ezflash_omega
        data["unit_stat_debug_menu"] = self.unit_stat_debug_menu
        data["muzaipixel_fallback"] = self.muzaipixel_fallback
        data["story_autoplay"] = self.story_autoplay
        data["enabled_locales"] = list(self.enabled_locales)
        data["version_string"] = self.version_string
        data["version_packed"] = self.version_packed
        data["enabled_locale_mask"] = self.enabled_locale_mask
        data["default_locale_id"] = self.default_locale_id
        return data


def validate_project_requirements(
    identity: ExpansionIdentity, settings: Dict[str, str]
) -> None:
    validators = {
        "MODERN_ROM_SIZE": ("rom_size_bytes", validate_rom_size),
        "EXPANSION_ROM_TITLE": ("rom_title", validate_title),
        "EXPANSION_ENABLED_LOCALES": ("enabled_locales", validate_enabled_locales),
        "EXPANSION_DEFAULT_LOCALE": (
            "default_locale",
            lambda value: validate_default_locale(value, identity.enabled_locales),
        ),
        "EXPANSION_SAVE_COMPAT_EPOCH": (
            "save_compat_epoch", validate_save_compat_epoch,
        ),
    }
    for key, value in settings.items():
        if key not in validators:
            raise ConfigError(f"project profile declares unsupported setting {key!r}")
        attribute, validator = validators[key]
        if getattr(identity, attribute) != validator(value):
            raise ConfigError(
                f"FE8_PROJECT={identity.project} profile "
                f"{identity.project_profile} requires {key}={value}"
            )


def load_identity(
    config_mk_path: Path,
    config_preset: str,
    abi: str,
    rom_size,
    text_shift=0,
    build_id_override: Optional[str] = None,
    repo_root: Optional[Path] = None,
    version_major=None,
    version_minor=None,
    version_patch=None,
    rom_title: Optional[str] = None,
    rom_game_code: Optional[str] = None,
    rom_maker_code: Optional[str] = None,
    rom_revision=None,
    save_compat_epoch=None,
    enabled_locales=None,
    default_locale=None,
    pseudo_locale=None,
    mechanics_hooks=None,
    mechanics_sample=None,
    danger_overlay_menu=None,
    blue_phase_delegate=None,
    starter_content=None,
    aoe_reference=None,
    custom_spell_effects=None,
    asset_manifest=None,
    localized_text_auto_wrap=None,
    casual_mode=None,
    hq_mixer=None,
    autoplay_strategies=None,
    bgm_continuation_policy=None,
    item_id_cap=None,
    autoplay_planner=None,
    project="default",
    project_profile=None,
    disable_autosave=None,
    flashcart_safe_header=None,
    ezflash_omega=None,
    unit_stat_debug_menu=None,
    muzaipixel_fallback=None,
    story_autoplay=None,
    explicit_rom_title=None,
    explicit_rom_game_code=None,
    explicit_disable_autosave=None,
    explicit_flashcart_safe_header=None,
    explicit_unit_stat_debug_menu=None,
) -> ExpansionIdentity:
    """Parse, validate, and resolve a complete ExpansionIdentity.

    config.mk supplies the defaults for the version/ROM-identity/save-compat
    fields. Any of version_major/version_minor/version_patch/rom_title/
    rom_game_code/rom_maker_code/rom_revision/save_compat_epoch passed as
    not-None override the corresponding config.mk value -- this is how a
    `make ... EXPANSION_ROM_TITLE=...` command-line override (or any other
    Make-level override of a config.mk `?=` default) is threaded through to
    this tool, so the generated metadata JSON/embedded ExpansionMetadata
    record and the `-D` defines compiled into the ROM always agree: there is
    exactly one resolved value per field, never two competing sources of
    truth.

    Raises ConfigError (with a specific, actionable message) for any
    malformed title, game code, maker code, revision, ROM size, semantic
    version, build id, or unsupported preset/ABI -- before any file is
    written.
    """
    config_mk_path = Path(config_mk_path)
    repo_root = Path(repo_root) if repo_root is not None else config_mk_path.resolve().parent

    selection = load_project_selection(repo_root, project, project_profile)
    if project != "default" and abi != "aapcs":
        raise ConfigError(f"FE8_PROJECT={project} supports only modern AAPCS")
    selected_manifest = selection["asset_manifest"]
    if selected_manifest is not None:
        if asset_manifest not in (None, "") and (
            (repo_root / asset_manifest).resolve()
            != (repo_root / selected_manifest).resolve()
        ):
            raise ConfigError("ASSET_MANIFEST contradicts the selected assets provider")
        asset_manifest = selected_manifest
    project_settings = selection["settings"]
    cfg = {**parse_config_mk(config_mk_path), **project_settings}
    if rom_size is None:
        rom_size = project_settings.get("MODERN_ROM_SIZE", "16M")

    major, minor, patch = validate_version(
        version_major if version_major not in (None, "") else cfg["EXPANSION_VERSION_MAJOR"],
        version_minor if version_minor not in (None, "") else cfg["EXPANSION_VERSION_MINOR"],
        version_patch if version_patch not in (None, "") else cfg["EXPANSION_VERSION_PATCH"],
    )
    resolved_preset = validate_preset(config_preset)
    resolved_ezflash_omega = validate_feature_flag(
        "EXPANSION_EZFLASH_OMEGA",
        ezflash_omega
        if ezflash_omega not in (None, "")
        else cfg.get("EXPANSION_EZFLASH_OMEGA", "0"),
    )
    cfg_unit_stat_debug_menu = validate_feature_flag(
        "EXPANSION_UNIT_STAT_DEBUG_MENU",
        cfg.get("EXPANSION_UNIT_STAT_DEBUG_MENU", "0"),
    )
    is_explicit_unit_stat = (
        (unit_stat_debug_menu not in (None, ""))
        if explicit_unit_stat_debug_menu is None
        else bool(int(explicit_unit_stat_debug_menu))
    )
    if unit_stat_debug_menu not in (None, ""):
        parsed_unit_stat_debug_menu = validate_feature_flag(
            "EXPANSION_UNIT_STAT_DEBUG_MENU", unit_stat_debug_menu
        )
        if is_explicit_unit_stat:
            resolved_unit_stat_debug_menu = parsed_unit_stat_debug_menu
        elif resolved_preset == "debug":
            resolved_unit_stat_debug_menu = 1
        else:
            resolved_unit_stat_debug_menu = parsed_unit_stat_debug_menu
    elif resolved_preset == "debug":
        resolved_unit_stat_debug_menu = 1
    else:
        resolved_unit_stat_debug_menu = cfg_unit_stat_debug_menu
    cfg_disable_autosave = validate_feature_flag(
        "EXPANSION_DISABLE_AUTOSAVE",
        cfg.get("EXPANSION_DISABLE_AUTOSAVE", "0"),
    )
    cfg_flashcart_safe_header = validate_feature_flag(
        "EXPANSION_FLASHCART_SAFE_HEADER",
        cfg.get("EXPANSION_FLASHCART_SAFE_HEADER", "0"),
    )
    is_explicit_disable = (
        (disable_autosave not in (None, ""))
        if explicit_disable_autosave is None
        else bool(int(explicit_disable_autosave))
    )
    if disable_autosave not in (None, ""):
        parsed_disable_autosave = validate_feature_flag(
            "EXPANSION_DISABLE_AUTOSAVE", disable_autosave
        )
        if resolved_ezflash_omega and not parsed_disable_autosave:
            if is_explicit_disable:
                raise ConfigError(
                    "EXPANSION_EZFLASH_OMEGA=1 requires EXPANSION_DISABLE_AUTOSAVE=1 "
                    "(contradicted by explicit EXPANSION_DISABLE_AUTOSAVE=0)"
                )
            resolved_disable_autosave = 1
        else:
            resolved_disable_autosave = parsed_disable_autosave
    elif resolved_ezflash_omega:
        resolved_disable_autosave = 1
    else:
        resolved_disable_autosave = cfg_disable_autosave

    is_explicit_safe_header = (
        (flashcart_safe_header not in (None, ""))
        if explicit_flashcart_safe_header is None
        else bool(int(explicit_flashcart_safe_header))
    )
    if flashcart_safe_header not in (None, ""):
        parsed_flashcart_safe_header = validate_feature_flag(
            "EXPANSION_FLASHCART_SAFE_HEADER", flashcart_safe_header
        )
        if resolved_ezflash_omega and not parsed_flashcart_safe_header:
            if is_explicit_safe_header:
                raise ConfigError(
                    "EXPANSION_EZFLASH_OMEGA=1 requires EXPANSION_FLASHCART_SAFE_HEADER=1 "
                    "(contradicted by explicit EXPANSION_FLASHCART_SAFE_HEADER=0)"
                )
            resolved_flashcart_safe_header = 1
        else:
            resolved_flashcart_safe_header = parsed_flashcart_safe_header
    elif resolved_ezflash_omega:
        resolved_flashcart_safe_header = 1
    else:
        resolved_flashcart_safe_header = cfg_flashcart_safe_header

    has_rom_title = rom_title not in (None, "")
    has_rom_game_code = rom_game_code not in (None, "")
    is_explicit_rom_title = (
        has_rom_title
        if explicit_rom_title is None
        else bool(int(explicit_rom_title))
    )
    is_explicit_rom_game_code = (
        has_rom_game_code
        if explicit_rom_game_code is None
        else bool(int(explicit_rom_game_code))
    )
    raw_rom_title = validate_title(
        rom_title if has_rom_title else cfg["EXPANSION_ROM_TITLE"]
    )
    raw_rom_game_code = validate_game_code(
        rom_game_code if has_rom_game_code else cfg["EXPANSION_ROM_GAME_CODE"]
    )
    rom_title_masked = False
    rom_game_code_masked = False
    if resolved_flashcart_safe_header:
        if (
            not is_explicit_rom_game_code
            and raw_rom_game_code == DEFAULT_VANILLA_ROM_GAME_CODE
            and "EXPANSION_ROM_GAME_CODE" not in project_settings
        ):
            rom_game_code = FLASHCART_SAFE_DEFAULT_ROM_GAME_CODE
            rom_game_code_masked = True
        elif raw_rom_game_code in FLASHCART_VANILLA_FE_GAME_CODES:
            raise ConfigError(
                f"EXPANSION_FLASHCART_SAFE_HEADER=1 cannot be combined with vanilla "
                f"Fire Emblem EXPANSION_ROM_GAME_CODE={raw_rom_game_code!r}; omit "
                f"EXPANSION_ROM_GAME_CODE to use {FLASHCART_SAFE_DEFAULT_ROM_GAME_CODE!r} "
                f"or choose a non-vanilla 4-byte game code"
            )
        elif raw_rom_game_code.startswith("F"):
            raise ConfigError(
                f"EXPANSION_FLASHCART_SAFE_HEADER=1 rejects 'F'-prefixed "
                f"EXPANSION_ROM_GAME_CODE={raw_rom_game_code!r} because 'F*' "
                f"game codes trigger Classic NES / Famicom Mini EEPROM "
                f"overrides in emulators such as mGBA; omit "
                f"EXPANSION_ROM_GAME_CODE to use "
                f"{FLASHCART_SAFE_DEFAULT_ROM_GAME_CODE!r} or choose a 'B*'/'A*' code"
            )
        else:
            rom_game_code = raw_rom_game_code

        if (
            not is_explicit_rom_title
            and raw_rom_title == DEFAULT_VANILLA_ROM_TITLE
            and "EXPANSION_ROM_TITLE" not in project_settings
        ):
            rom_title = FLASHCART_SAFE_DEFAULT_ROM_TITLE
            rom_title_masked = True
        elif raw_rom_title in FLASHCART_VANILLA_FE_ROM_TITLES:
            raise ConfigError(
                f"EXPANSION_FLASHCART_SAFE_HEADER=1 cannot be combined with vanilla "
                f"Fire Emblem EXPANSION_ROM_TITLE={raw_rom_title!r}; omit "
                f"EXPANSION_ROM_TITLE to use {FLASHCART_SAFE_DEFAULT_ROM_TITLE!r} "
                f"or choose a non-vanilla title"
            )
        else:
            rom_title = raw_rom_title
    else:
        rom_title = raw_rom_title
        rom_game_code = raw_rom_game_code
    rom_maker_code = validate_maker_code(
        rom_maker_code if rom_maker_code not in (None, "") else cfg["EXPANSION_ROM_MAKER_CODE"]
    )
    rom_revision = validate_revision(
        rom_revision if rom_revision not in (None, "") else cfg["EXPANSION_ROM_REVISION"]
    )
    resolved_save_compat_epoch = validate_save_compat_epoch(
        save_compat_epoch
        if save_compat_epoch not in (None, "")
        else cfg["EXPANSION_SAVE_COMPAT_EPOCH"]
    )
    resolved_enabled_locales = validate_enabled_locales(
        enabled_locales if enabled_locales not in (None, "") else cfg["EXPANSION_ENABLED_LOCALES"]
    )
    resolved_default_locale = validate_default_locale(
        default_locale if default_locale not in (None, "") else cfg["EXPANSION_DEFAULT_LOCALE"],
        resolved_enabled_locales,
    )
    resolved_pseudo_locale = validate_pseudo_locale(
        pseudo_locale if pseudo_locale not in (None, "") else cfg["EXPANSION_PSEUDO_LOCALE"],
        resolved_enabled_locales,
    )
    resolved_item_id_cap = validate_item_id_cap(item_id_cap)
    resolved_hooks, resolved_sample, resolved_danger, resolved_content = validate_feature_flags(
        mechanics_hooks
        if mechanics_hooks not in (None, "")
        else cfg.get("EXPANSION_MECHANICS_HOOKS", "0"),
        mechanics_sample
        if mechanics_sample not in (None, "")
        else cfg.get("EXPANSION_MECHANICS_SAMPLE", "0"),
        danger_overlay_menu
        if danger_overlay_menu not in (None, "")
        else cfg.get("EXPANSION_DANGER_OVERLAY_MENU", "0"),
        starter_content
        if starter_content not in (None, "")
        else cfg.get("EXPANSION_STARTER_CONTENT", "0"),
        resolved_item_id_cap,
    )
    resolved_localized_text_auto_wrap = validate_feature_flag(
        "EXPANSION_LOCALIZED_TEXT_AUTO_WRAP",
        localized_text_auto_wrap
        if localized_text_auto_wrap not in (None, "")
        else cfg.get("EXPANSION_LOCALIZED_TEXT_AUTO_WRAP", "0"),
    )
    resolved_aoe_reference = validate_feature_flag(
        "EXPANSION_AOE_REFERENCE",
        aoe_reference
        if aoe_reference not in (None, "")
        else cfg.get("EXPANSION_AOE_REFERENCE", "0"),
    )
    resolved_custom_spell_effects = validate_feature_flag(
        "EXPANSION_CUSTOM_SPELL_EFFECTS",
        custom_spell_effects
        if custom_spell_effects not in (None, "")
        else cfg.get("EXPANSION_CUSTOM_SPELL_EFFECTS", "0"),
    )
    custom_spell_contract = resolve_custom_spell_contract(
        repo_root,
        asset_manifest,
        resolved_custom_spell_effects,
        resolved_item_id_cap,
    )
    resolved_blue_phase_delegate = validate_feature_flag(
        "EXPANSION_BLUE_PHASE_DELEGATE",
        blue_phase_delegate
        if blue_phase_delegate not in (None, "")
        else cfg.get("EXPANSION_BLUE_PHASE_DELEGATE", "0"),
    )
    resolved_casual_mode = validate_feature_flag(
        "EXPANSION_CASUAL_MODE",
        casual_mode
        if casual_mode not in (None, "")
        else cfg.get("EXPANSION_CASUAL_MODE", "0"),
    )
    resolved_hq_mixer = validate_feature_flag(
        "EXPANSION_HQ_MIXER",
        hq_mixer
        if hq_mixer not in (None, "")
        else cfg.get("EXPANSION_HQ_MIXER", "0"),
    )
    validate_hq_mixer_profile(resolved_hq_mixer, resolved_enabled_locales)
    resolved_autoplay_strategies = validate_feature_flag(
        "EXPANSION_AUTOPLAY_STRATEGIES",
        autoplay_strategies
        if autoplay_strategies not in (None, "")
        else cfg.get("EXPANSION_AUTOPLAY_STRATEGIES", "0"),
    )
    resolved_autoplay_planner = validate_feature_flag(
        "EXPANSION_AUTOPLAY_PLANNER",
        autoplay_planner
        if autoplay_planner not in (None, "")
        else cfg.get("EXPANSION_AUTOPLAY_PLANNER", "0"),
    )
    resolved_muzaipixel_fallback = validate_feature_flag(
        "EXPANSION_MUZAIPIXEL_FALLBACK",
        muzaipixel_fallback
        if muzaipixel_fallback not in (None, "")
        else cfg.get("EXPANSION_MUZAIPIXEL_FALLBACK", "1"),
    )
    resolved_story_autoplay = validate_feature_flag(
        "EXPANSION_STORY_AUTOPLAY",
        story_autoplay
        if story_autoplay not in (None, "")
        else cfg.get("EXPANSION_STORY_AUTOPLAY", "1"),
    )
    resolved_bgm_continuation_policy = validate_bgm_continuation_policy(
        bgm_continuation_policy
        if bgm_continuation_policy not in (None, "")
        else cfg.get("EXPANSION_BGM_CONTINUATION_POLICY", "preserve")
    )
    resolved_rom_size = validate_rom_size(rom_size)
    validate_locale_rom_size(resolved_enabled_locales, resolved_rom_size)
    if resolved_autoplay_planner and resolved_preset != "debug":
        raise ConfigError(
            "EXPANSION_AUTOPLAY_PLANNER is modern-debug-only and requires MODERN_CONFIG=debug: "
            "the local planner mailbox is never present in a release ROM; "
            "use the explicit configured goal "
            "'make expansion-modern-boot-check MODERN_CONFIG=debug'"
        )
    resolved_abi = validate_abi(abi)
    resolved_text_shift = validate_text_shift(text_shift)

    override = build_id_override if build_id_override else (cfg.get("EXPANSION_BUILD_ID") or None)
    override = validate_build_id_override(override)
    build_commit = resolve_build_commit(override, repo_root)

    identity = ExpansionIdentity(
        version_major=major,
        version_minor=minor,
        version_patch=patch,
        rom_title=rom_title,
        rom_game_code=rom_game_code,
        rom_maker_code=rom_maker_code,
        rom_revision=rom_revision,
        rom_size_bytes=resolved_rom_size,
        config_preset=resolved_preset,
        abi=resolved_abi,
        text_shift=resolved_text_shift,
        build_commit=build_commit,
        save_compat_epoch=resolved_save_compat_epoch,
        enabled_locales=resolved_enabled_locales,
        default_locale=resolved_default_locale,
        pseudo_locale_enabled=resolved_pseudo_locale,
        mechanics_hooks=resolved_hooks,
        mechanics_sample=resolved_sample,
        danger_overlay_menu=resolved_danger,
        blue_phase_delegate=resolved_blue_phase_delegate,
        starter_content=resolved_content,
        aoe_reference=resolved_aoe_reference,
        custom_spell_effects=resolved_custom_spell_effects,
        custom_spell_effect_runtime_abi=(
            CUSTOM_SPELL_EFFECT_RUNTIME_ABI if resolved_custom_spell_effects else 0
        ),
        custom_spell_effect_inventory_digest=(
            custom_spell_contract["inventory_digest"]
            if resolved_custom_spell_effects
            else CUSTOM_SPELL_EFFECT_EMPTY_DIGEST
        ),
        custom_spell_effect_resource_budget_digest=(
            custom_spell_contract["resource_digest"]
            if resolved_custom_spell_effects
            else CUSTOM_SPELL_EFFECT_EMPTY_DIGEST
        ),
        localized_text_auto_wrap=resolved_localized_text_auto_wrap,
        casual_mode=resolved_casual_mode,
        hq_mixer=resolved_hq_mixer,
        autoplay_strategies=resolved_autoplay_strategies,
        autoplay_planner=resolved_autoplay_planner,
        bgm_continuation_policy=resolved_bgm_continuation_policy,
        item_id_cap=resolved_item_id_cap,
    )
    identity.project = selection["project"]
    identity.project_profile = selection["profile"]
    identity.rom_title_masked = rom_title_masked
    identity.rom_game_code_masked = rom_game_code_masked
    identity.disable_autosave = resolved_disable_autosave
    identity.flashcart_safe_header = resolved_flashcart_safe_header
    identity.ezflash_omega = resolved_ezflash_omega
    identity.unit_stat_debug_menu = resolved_unit_stat_debug_menu
    identity.muzaipixel_fallback = resolved_muzaipixel_fallback
    identity.story_autoplay = resolved_story_autoplay
    validate_project_requirements(identity, project_settings)
    identity.config_fingerprint = compute_fingerprint(identity.fingerprint_fields())
    return identity


# --- Generated build metadata -------------------------------------------------


def _write_if_changed(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    path.write_text(content, encoding="utf-8")


def generate_metadata_files(output_dir: Path, identity: ExpansionIdentity) -> Dict[str, Path]:
    """Write the deterministic per-build metadata files under output_dir.

    output_dir is expected to be build/expansion-modern/<config>/<abi>/generated
    -- never a committed source directory. Files are only rewritten when
    their content actually changes, so an unrelated rebuild does not touch
    their mtimes.
    """
    output_dir = Path(output_dir)
    data = identity.to_dict()

    json_path = output_dir / "expansion_build_metadata.json"
    _write_if_changed(json_path, json.dumps(data, indent=2, sort_keys=True) + "\n")

    mk_path = output_dir / "expansion_build_metadata.mk"
    mk_lines = [
        "# Generated by scripts/modernize/expansion_config.py -- do not edit.",
        "# Deterministic per-build expansion metadata (issue #8), regenerated",
        "# from config.mk plus MODERN_CONFIG/MODERN_ABI/MODERN_ROM_SIZE/",
        "# MODERN_TEXT_SHIFT/EXPANSION_BUILD_ID on every relevant build.",
        f"MODERN_BUILD_COMMIT := {identity.build_commit}",
        f"MODERN_CONFIG_FINGERPRINT := {identity.config_fingerprint}",
        f"MODERN_VERSION_PACKED := {identity.version_packed}",
        f"MODERN_VERSION_STRING := {identity.version_string}",
        f"MODERN_SAVE_COMPAT_EPOCH := {identity.save_compat_epoch}",
        f"MODERN_EXPANSION_ENABLED_LOCALE_MASK := {identity.enabled_locale_mask}",
        f"MODERN_EXPANSION_DEFAULT_LOCALE_ID := {identity.default_locale_id}",
        f"MODERN_EXPANSION_PSEUDO_LOCALE_ENABLED := {identity.pseudo_locale_enabled}",
        f"MODERN_EXPANSION_AOE_REFERENCE := {identity.aoe_reference}",
        f"MODERN_EXPANSION_CUSTOM_SPELL_EFFECTS := {identity.custom_spell_effects}",
        "MODERN_EXPANSION_CUSTOM_SPELL_EFFECT_RUNTIME_ABI := "
        f"{identity.custom_spell_effect_runtime_abi}",
        "MODERN_EXPANSION_CUSTOM_SPELL_EFFECT_INVENTORY_DIGEST := "
        f"{identity.custom_spell_effect_inventory_digest}",
        "MODERN_EXPANSION_CUSTOM_SPELL_EFFECT_RESOURCE_BUDGET_DIGEST := "
        f"{identity.custom_spell_effect_resource_budget_digest}",
        f"MODERN_EXPANSION_CASUAL_MODE := {identity.casual_mode}",
        f"MODERN_EXPANSION_HQ_MIXER := {identity.hq_mixer}",
        f"MODERN_EXPANSION_AUTOPLAY_STRATEGIES := {identity.autoplay_strategies}",
        f"MODERN_EXPANSION_AUTOPLAY_PLANNER := {identity.autoplay_planner}",
        f"MODERN_EXPANSION_DISABLE_AUTOSAVE := {identity.disable_autosave}",
        f"MODERN_EXPANSION_FLASHCART_SAFE_HEADER := {identity.flashcart_safe_header}",
        f"MODERN_EXPANSION_EZFLASH_OMEGA := {identity.ezflash_omega}",
        f"MODERN_EXPANSION_UNIT_STAT_DEBUG_MENU := {identity.unit_stat_debug_menu}",
        f"MODERN_EXPANSION_MUZAIPIXEL_FALLBACK := {identity.muzaipixel_fallback}",
        f"MODERN_EXPANSION_STORY_AUTOPLAY := {identity.story_autoplay}",
        f"MODERN_EXPANSION_BGM_CONTINUATION_POLICY := {identity.bgm_continuation_policy}",
        "",
    ]
    _write_if_changed(mk_path, "\n".join(mk_lines))

    return {"json": json_path, "mk": mk_path}


# --- CLI ----------------------------------------------------------------------


def _add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config-mk", type=Path, default=Path("config.mk"))
    parser.add_argument("--config", required=True, choices=SUPPORTED_PRESETS)
    parser.add_argument("--abi", required=True, choices=SUPPORTED_ABIS)
    parser.add_argument("--rom-size", required=True)
    parser.add_argument("--text-shift", default="0")
    parser.add_argument("--build-id", default="")
    parser.add_argument("--repo-root", type=Path, default=None)
    parser.add_argument("--project", default="default")
    parser.add_argument("--project-profile", default=None)
    # Optional overrides for the version/ROM-identity fields config.mk
    # otherwise supplies. These exist so a Make-level override (e.g. `make
    # ... EXPANSION_ROM_TITLE=...`) can be threaded through to this tool --
    # the caller (modern.mk) always passes the current Make variable value
    # (default or overridden) here, so there is exactly one resolved value
    # per field instead of the Make-compiled `-D` defines and this tool's
    # generated metadata silently disagreeing.
    parser.add_argument("--version-major", default=None)
    parser.add_argument("--version-minor", default=None)
    parser.add_argument("--version-patch", default=None)
    parser.add_argument("--title", default=None, help="override EXPANSION_ROM_TITLE")
    parser.add_argument("--game-code", default=None, help="override EXPANSION_ROM_GAME_CODE")
    parser.add_argument("--maker-code", default=None, help="override EXPANSION_ROM_MAKER_CODE")
    parser.add_argument("--revision", default=None, help="override EXPANSION_ROM_REVISION")
    parser.add_argument(
        "--save-compat-epoch", default=None, help="override EXPANSION_SAVE_COMPAT_EPOCH"
    )
    parser.add_argument(
        "--enabled-locales", default=None, help="override EXPANSION_ENABLED_LOCALES"
    )
    parser.add_argument(
        "--default-locale", default=None, help="override EXPANSION_DEFAULT_LOCALE"
    )
    parser.add_argument(
        "--pseudo-locale", default=None, help="override EXPANSION_PSEUDO_LOCALE"
    )
    parser.add_argument(
        "--mechanics-hooks",
        default=None,
        help="override EXPANSION_MECHANICS_HOOKS (0 or 1)",
    )
    parser.add_argument(
        "--mechanics-sample",
        default=None,
        help="override EXPANSION_MECHANICS_SAMPLE (0 or 1)",
    )
    parser.add_argument(
        "--danger-overlay-menu",
        default=None,
        help="override EXPANSION_DANGER_OVERLAY_MENU (0 or 1)",
    )
    parser.add_argument(
        "--blue-phase-delegate",
        default=None,
        help="override EXPANSION_BLUE_PHASE_DELEGATE (0 or 1)",
    )
    parser.add_argument(
        "--starter-content",
        default=None,
        help="override EXPANSION_STARTER_CONTENT (0 or 1)",
    )
    parser.add_argument(
        "--aoe-reference",
        default=None,
        help="override EXPANSION_AOE_REFERENCE (0 or 1)",
    )
    parser.add_argument(
        "--custom-spell-effects",
        default=None,
        help="override EXPANSION_CUSTOM_SPELL_EFFECTS (0 or 1)",
    )
    parser.add_argument(
        "--asset-manifest",
        default="assets/manifest.json",
        help="selected source-owned asset manifest",
    )
    parser.add_argument(
        "--item-id-cap",
        default=None,
        help=(
            "the build's active FE8_ITEM_ID_CAP (empty = the committed default "
            "cap); EXPANSION_STARTER_CONTENT=1 requires it to reach "
            "ITEM_EXPANSION_CE"
        ),
    )
    parser.add_argument(
        "--localized-text-auto-wrap",
        default=None,
        help="override EXPANSION_LOCALIZED_TEXT_AUTO_WRAP (0 or 1)",
    )
    parser.add_argument(
        "--casual-mode",
        default=None,
        help="override EXPANSION_CASUAL_MODE (0 or 1)",
    )
    parser.add_argument(
        "--hq-mixer",
        default=None,
        help="override EXPANSION_HQ_MIXER (0 or 1)",
    )
    parser.add_argument(
        "--autoplay-strategies",
        default=None,
        help="override EXPANSION_AUTOPLAY_STRATEGIES (0 or 1)",
    )
    parser.add_argument(
        "--autoplay-planner",
        default=None,
        help="override EXPANSION_AUTOPLAY_PLANNER (0 or 1; debug only)",
    )
    parser.add_argument(
        "--disable-autosave",
        default=None,
        help="override EXPANSION_DISABLE_AUTOSAVE (0 or 1)",
    )
    parser.add_argument(
        "--flashcart-safe-header",
        default=None,
        help="override EXPANSION_FLASHCART_SAFE_HEADER (0 or 1)",
    )
    parser.add_argument(
        "--ezflash-omega",
        default=None,
        help="override EXPANSION_EZFLASH_OMEGA (0 or 1)",
    )
    parser.add_argument(
        "--unit-stat-debug-menu",
        default=None,
        help="override EXPANSION_UNIT_STAT_DEBUG_MENU (0 or 1)",
    )
    parser.add_argument(
        "--muzaipixel-fallback",
        default=None,
        help="override EXPANSION_MUZAIPIXEL_FALLBACK (0 or 1)",
    )
    parser.add_argument(
        "--story-autoplay",
        default=None,
        help="override EXPANSION_STORY_AUTOPLAY (0 or 1)",
    )
    parser.add_argument(
        "--explicit-rom-title",
        default=None,
        choices=("0", "1"),
        help="whether EXPANSION_ROM_TITLE came from an explicit CLI/env override",
    )
    parser.add_argument(
        "--explicit-rom-game-code",
        default=None,
        choices=("0", "1"),
        help="whether EXPANSION_ROM_GAME_CODE came from an explicit CLI/env override",
    )
    parser.add_argument(
        "--explicit-disable-autosave",
        default=None,
        choices=("0", "1"),
        help="whether EXPANSION_DISABLE_AUTOSAVE came from an explicit CLI/env/configure override",
    )
    parser.add_argument(
        "--explicit-flashcart-safe-header",
        default=None,
        choices=("0", "1"),
        help="whether EXPANSION_FLASHCART_SAFE_HEADER came from an explicit CLI/env/configure override",
    )
    parser.add_argument(
        "--explicit-unit-stat-debug-menu",
        default=None,
        choices=("0", "1"),
        help="whether EXPANSION_UNIT_STAT_DEBUG_MENU came from an explicit CLI/env/configure override",
    )
    parser.add_argument(
        "--bgm-continuation-policy",
        default=None,
        help="override EXPANSION_BGM_CONTINUATION_POLICY (preserve, resume, or restart)",
    )


def _resolve_tokens(identity: ExpansionIdentity) -> str:
    return (
        f"MODERN_BUILD_COMMIT={identity.build_commit} "
        f"MODERN_CONFIG_FINGERPRINT={identity.config_fingerprint} "
        f"MODERN_VERSION_PACKED={identity.version_packed} "
        f"MODERN_VERSION_STRING={identity.version_string} "
        f"MODERN_SAVE_COMPAT_EPOCH={identity.save_compat_epoch} "
        f"MODERN_EXPANSION_ENABLED_LOCALE_MASK={identity.enabled_locale_mask} "
        f"MODERN_EXPANSION_DEFAULT_LOCALE_ID={identity.default_locale_id} "
        f"MODERN_EXPANSION_PSEUDO_LOCALE_ENABLED={identity.pseudo_locale_enabled}"
        f" MODERN_EXPANSION_CASUAL_MODE={identity.casual_mode}"
        f" MODERN_EXPANSION_HQ_MIXER={identity.hq_mixer}"
        f" MODERN_EXPANSION_AUTOPLAY_STRATEGIES={identity.autoplay_strategies}"
        f" MODERN_EXPANSION_AUTOPLAY_PLANNER={identity.autoplay_planner}"
        f" MODERN_EXPANSION_DISABLE_AUTOSAVE={identity.disable_autosave}"
        f" MODERN_EXPANSION_FLASHCART_SAFE_HEADER={identity.flashcart_safe_header}"
        f" MODERN_EXPANSION_EZFLASH_OMEGA={identity.ezflash_omega}"
        f" MODERN_EXPANSION_UNIT_STAT_DEBUG_MENU={identity.unit_stat_debug_menu}"
        f" MODERN_EXPANSION_MUZAIPIXEL_FALLBACK={identity.muzaipixel_fallback}"
        f" MODERN_EXPANSION_STORY_AUTOPLAY={identity.story_autoplay}"
        f" MODERN_EXPANSION_ROM_TITLE_MASKED={int(identity.rom_title_masked)}"
        f" MODERN_EXPANSION_ROM_GAME_CODE_MASKED={int(identity.rom_game_code_masked)}"
        f" MODERN_EXPANSION_AOE_REFERENCE={identity.aoe_reference}"
        f" MODERN_EXPANSION_CUSTOM_SPELL_EFFECTS={identity.custom_spell_effects}"
        f" MODERN_EXPANSION_BGM_CONTINUATION_POLICY={identity.bgm_continuation_policy}"
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    validate_p = sub.add_parser(
        "validate", help="validate config.mk plus the given build settings; silent on success"
    )
    _add_common_args(validate_p)

    resolve_p = sub.add_parser(
        "resolve", help="validate, then print resolved MODERN_* KEY=VALUE tokens"
    )
    _add_common_args(resolve_p)

    generate_p = sub.add_parser(
        "generate", help="validate, resolve, and write generated metadata files"
    )
    _add_common_args(generate_p)
    generate_p.add_argument("--output-dir", type=Path, required=True)

    project_p = sub.add_parser("project", help="resolve the reviewed project declaration")
    project_p.add_argument("--repo-root", type=Path, default=Path.cwd())
    project_p.add_argument("--project", default="default")
    project_p.add_argument("--project-profile", default=None)

    args = parser.parse_args(argv)

    try:
        if args.command == "project":
            selection = load_project_selection(
                args.repo_root, args.project, args.project_profile
            )
            print(json.dumps(selection, sort_keys=True))
            return 0
        identity = load_identity(
            config_mk_path=args.config_mk,
            config_preset=args.config,
            abi=args.abi,
            rom_size=args.rom_size,
            text_shift=args.text_shift,
            build_id_override=args.build_id or None,
            repo_root=args.repo_root,
            version_major=args.version_major,
            version_minor=args.version_minor,
            version_patch=args.version_patch,
            rom_title=args.title,
            rom_game_code=args.game_code,
            rom_maker_code=args.maker_code,
            rom_revision=args.revision,
            save_compat_epoch=args.save_compat_epoch,
            enabled_locales=args.enabled_locales,
            default_locale=args.default_locale,
            pseudo_locale=args.pseudo_locale,
            mechanics_hooks=args.mechanics_hooks,
            mechanics_sample=args.mechanics_sample,
            danger_overlay_menu=args.danger_overlay_menu,
            blue_phase_delegate=args.blue_phase_delegate,
            starter_content=args.starter_content,
            aoe_reference=args.aoe_reference,
            custom_spell_effects=args.custom_spell_effects,
            asset_manifest=args.asset_manifest,
            item_id_cap=args.item_id_cap,
            localized_text_auto_wrap=args.localized_text_auto_wrap,
            casual_mode=args.casual_mode,
            hq_mixer=args.hq_mixer,
            autoplay_strategies=args.autoplay_strategies,
            autoplay_planner=args.autoplay_planner,
            disable_autosave=args.disable_autosave,
            flashcart_safe_header=args.flashcart_safe_header,
            ezflash_omega=args.ezflash_omega,
            unit_stat_debug_menu=args.unit_stat_debug_menu,
            muzaipixel_fallback=args.muzaipixel_fallback,
            story_autoplay=args.story_autoplay,
            explicit_rom_title=args.explicit_rom_title,
            explicit_rom_game_code=args.explicit_rom_game_code,
            explicit_disable_autosave=args.explicit_disable_autosave,
            explicit_flashcart_safe_header=args.explicit_flashcart_safe_header,
            explicit_unit_stat_debug_menu=args.explicit_unit_stat_debug_menu,
            bgm_continuation_policy=args.bgm_continuation_policy,
            project=args.project,
            project_profile=args.project_profile,
        )
    except ConfigError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    if args.command == "validate":
        return 0

    if args.command == "generate":
        generate_metadata_files(args.output_dir, identity)

    print(_resolve_tokens(identity))
    return 0


if __name__ == "__main__":
    sys.exit(main())
