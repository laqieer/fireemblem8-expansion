"""Audit compact display aliases against real fixed-width UI allocations."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, Mapping, Sequence, Tuple

from scripts.generated_data.diagnostics import GeneratedDataError
from scripts.generated_data.schema import SchemaInputs
from scripts.localization.legacy_spacing import LEGACY_SJIS_SPACE_SCALAR

if TYPE_CHECKING:
    from scripts.localization.game_catalog.compiled_fonts import SelectedFontMetrics

from .ending_metrics import (
    EndingLayoutError,
    _ascii_widths,
    _cjk_widths,
    _line_width,
)

# Exact SHA-256 digests of unmodified vanilla FE8U English (6) and FE8EU
# (23) enemy/NPC character_name_40 labels that exceed 40px in the original
# ROMs. Never exempt custom or modified names: any non-verbatim name over
# 40/56/64px must fail loudly even when translations exist.
CANONICAL_ENGLISH_NARROW_LABEL_OVERFLOW_SHA256: Mapping[int, str] = {
    0x0253: "0fba7061ff0074c1af9b33c61e680f2887a64d84cf00e44ef498abfb8dc61ac3",
    0x0254: "dfa48d0cc26c21d5767506ba23bd88af437c702fb975f42357b8b253ff081205",
    0x0261: "ade204354e77903e10a80fce45e39440ca57975f48b3ca3b81ecd7526dfb5301",
    0x0265: "391a18fa5cccaf25eec75fff45e6923148021a539a64c750cfc51ef724c31cf8",
    0x0266: "ef34b804dbc053f096d810ffc912dfcb3b4d0d7425d0ac09569c28f9b98056f2",
    0x026C: "744b69e43a5d9396e606393b50d208f59e900d5555609a1ec04c978e5180ea78",
}

CANONICAL_VANILLA_NARROW_LABEL_OVERFLOW_SHA256: Mapping[str, Mapping[int, str]] = {
    "en": CANONICAL_ENGLISH_NARROW_LABEL_OVERFLOW_SHA256,
    "fr": {
        0x0251: "a2eb167bab20aeac8a69c78cae35211fa37959f3f44fc6e79185fa62c231c21f",
        0x0253: "88f6dcf7a469c41196dd5cc7014e3ca1bcd7cbfb1971cb664c68d0aec99eb5eb",
        0x0261: "01a3eee011fb9a0ffd777349ae0d8f4f9368baaca6e64b87e7a0417511089b95",
        0x0265: "2f33b058071e570fade5369603dee79fe137484ff367f679537ed21516723750",
        0x026C: "6ac857756ecd50f718ad0f75a023f605d5691757cc9adc476c50b3b841c4f11f",
        0x026D: "af589d6aad892df2f99537481d3c751035b10e1494b927723a5adf8c9d61ca63",
    },
    "de": {
        0x024E: "57a8590c3a924bc362fe8471901d1b0ee57bb2814a38733bb56570837f62fae3",
        0x0252: "57a8590c3a924bc362fe8471901d1b0ee57bb2814a38733bb56570837f62fae3",
        0x0263: "9c53bcc1a0b2a24bc8a01b34a26145fd80d383a04a135052e4abd95fc6994035",
    },
    "es": {
        0x0253: "0b055583370e458b5dd1d5cc29216257802785dbb21a95de1b0eceb5cec7fe71",
        0x0254: "fd0f09186b14ef7bc482f7b16251429a2008e50215cabe6ab4a141d2f984f62b",
        0x0261: "9a6d9c76f19f12525cf36be996235cc11f718d1ddac3596e54a712fcdcd99180",
        0x0263: "048c0528470bb4a70e62b49319ef0074bcd015fb0e148af2a185a27b4571f3a5",
        0x0265: "7cc85ec93dd081b95cc175045ad3f1aa639e43b095896a67b81981c4c202cbac",
        0x0266: "06f0ba5e3cfc25b3988356ffe14e3af199137033fda3ddf357b715ba1df9562a",
        0x026C: "06e0b6a72c8563efa809d0356fdb3d454c97f69d18379af0e5dce135f48ffa24",
    },
    "it": {
        0x0250: "06d3d18ac3fb4b52fac5e83cedf7cdff648d85f907f9fe59865fec395c70f132",
        0x0251: "09761c572ccf532c1850faafdbfa860fa557b01467db31aa2907ba1fb25b4740",
        0x0253: "0b055583370e458b5dd1d5cc29216257802785dbb21a95de1b0eceb5cec7fe71",
        0x0254: "2566c38e7f110a735a6aba0033d035cee224a94c7623072c840f9a2449f93ee5",
        0x0263: "00949bcf5aa2866d7e3d53b97de979f0e0a459c834a969bf45ee3a7cd3faf049",
        0x0266: "593552fe81efe2589b20b643b940eadeff61119def107da80f061cc3cb32a152",
        0x026C: "a7270767be296b0d2e3d3dea1bc964d51d0570f82a69b4049c18d812f2284374",
    },
}


ALIASES_PATH = Path("texts/locales/fixed_width_display_aliases.json")
SURFACE_VALUES = {
    "character_name_40": 1,
    "class_name_64": 2,
    "item_name_56": 3,
}
SURFACES = {
    "character_name_40": {
        "allocation_pixels": 40,
        "api": "GetCharacterDisplayNameForWidth",
        "category": "character",
        "data_path": Path("src/data_characters.c"),
        "call_sites": (
            {
                "allocation": "InitText(&gUnitlistscreen_2[i], 5);",
                "allocation_function": "UnitList_SetupDisplay",
                "fallback": (
                    "GetStringFromIndex(\n"
                    "                gSortedUnits[unitNum]->unit->"
                    "pCharacterData->nameTextId)"
                ),
                "path": Path("src/unitlistscreen.c"),
                "resolver_function": "UnitList_PutRow",
                "resolver": (
                    "GetCharacterDisplayNameForWidth(\n"
                    "                gSortedUnits[unitNum]->unit->"
                    "pCharacterData, 40)"
                ),
            },
        ),
    },
    "class_name_64": {
        "allocation_pixels": 64,
        "api": "GetClassDisplayNameForWidth",
        "category": "class",
        "data_path": Path("src/data_classes.c"),
        "call_sites": (
            {
                "allocation": (
                    "InitText(&texts[TEXT_PREPITEM_CLASS], 8);"
                ),
                "allocation_function": "PrepItemUse_InitDisplay",
                "fallback": (
                    "str = GetStringFromIndex(unit->pClassData->nameTextId);"
                ),
                "path": Path("src/prep_itemuse.c"),
                "resolver": (
                    "str = GetClassDisplayNameForWidth(unit->pClassData, 64);"
                ),
                "resolver_function": "DrawPrepScreenItemUseStatLabels",
            },
        ),
    },
    "item_name_56": {
        "allocation_pixels": 56,
        "api": "GetItemDisplayNameForWidth",
        "category": "item",
        "data_path": Path("src/data_items.c"),
        "call_sites": (
            {
                "allocation": (
                    "InitTextDb(&proc->itemNameText, 7);"
                ),
                "allocation_function": "BattleForecast_Init",
                "fallback": "char* str = GetItemName(itemIdx);",
                "path": Path("src/bksel.c"),
                "resolver": (
                    "char* str = GetItemDisplayNameForWidth(itemIdx, 56);"
                ),
                "resolver_function": "PutBattleForecastItemName",
            },
        ),
    },
}
_TARGET_RE = re.compile(r"0x[0-9A-F]{4}")
_SHA256_RE = re.compile(r"[0-9a-f]{64}")


class FixedWidthLabelError(ValueError):
    """Raised when a final localized label can overrun a fixed UI field."""


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _load_json(path: Path) -> Tuple[Any, bytes]:
    raw = Path(path).read_bytes()
    try:
        return json.loads(raw.decode("utf-8")), raw
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FixedWidthLabelError(f"{path}: expected strict UTF-8 JSON") from error


def load_fixed_width_aliases(
    path: Path = ALIASES_PATH,
) -> Dict[str, Dict[str, Dict[int, str]]]:
    data, _ = _load_json(path)
    if not isinstance(data, dict):
        raise FixedWidthLabelError(f"{path}: alias registry root must be an object")
    if data.get("schema_version") != 1:
        raise FixedWidthLabelError(f"{path}: schema_version must be 1")
    if data.get("kind") != "fe8u-fixed-width-display-aliases":
        raise FixedWidthLabelError(f"{path}: alias registry kind is invalid")
    if data.get("policy") != {
        "aliases_are_surface_specific": True,
        "canonical_catalog_payloads_unchanged": True,
        "every_canonical_overflow_requires_alias": True,
        "non_overflow_aliases_forbidden": True,
    }:
        raise FixedWidthLabelError(f"{path}: alias registry policy drifted")
    raw_aliases = data.get("aliases")
    if not isinstance(raw_aliases, dict) or set(raw_aliases) != {"ja", "zh-Hans"}:
        raise FixedWidthLabelError(f"{path}: aliases must contain exact JA/ZH maps")

    aliases: Dict[str, Dict[str, Dict[int, str]]] = {}
    for locale, raw_surfaces in raw_aliases.items():
        if not isinstance(raw_surfaces, dict) or set(raw_surfaces) != set(SURFACES):
            raise FixedWidthLabelError(
                f"{path}: {locale} must contain every fixed-width surface"
            )
        locale_aliases = {}
        for surface, raw_entries in raw_surfaces.items():
            if not isinstance(raw_entries, dict):
                raise FixedWidthLabelError(
                    f"{path}: {locale}/{surface} aliases must be an object"
                )
            entries = {}
            for target, text in raw_entries.items():
                if not isinstance(target, str) or not _TARGET_RE.fullmatch(target):
                    raise FixedWidthLabelError(
                        f"{path}: {locale}/{surface} target {target!r} is invalid"
                    )
                if (
                    not isinstance(text, str)
                    or not text
                    or "\n" in text
                    or "\r" in text
                    or "[CTRL:" in text
                ):
                    raise FixedWidthLabelError(
                        f"{path}: {locale}/{surface}/{target} alias is invalid"
                    )
                entries[int(target, 16)] = text
            locale_aliases[surface] = entries
        aliases[locale] = locale_aliases
    return aliases


def _message_ids(path: Path) -> Tuple[int, ...]:
    text = path.read_text(encoding="utf-8")
    ids = tuple(
        sorted(
            {
                int(value, 0)
                for value in re.findall(
                    r"\.nameTextId\s*=\s*(0x[0-9A-Fa-f]+|\d+)",
                    text,
                )
            }
        )
    )
    if not ids:
        raise FixedWidthLabelError(f"{path}: no nameTextId values found")
    return ids


def _function_body(source: str, function: str, *, path: Path) -> str:
    match = re.search(
        rf"\b{re.escape(function)}\s*\([^;]*?\)\s*\{{",
        source,
        flags=re.DOTALL,
    )
    if match is None:
        raise FixedWidthLabelError(
            f"{path}: fixed-width audit function {function} is missing"
        )
    depth = 1
    index = match.end()
    while index < len(source) and depth:
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
        index += 1
    if depth:
        raise FixedWidthLabelError(
            f"{path}: fixed-width audit function {function} is unterminated"
        )
    return source[match.start() : index]


def _source_contract(repo_root: Path) -> Dict[str, Any]:
    inputs = {}
    api_counts = {specification["api"]: 0 for specification in SURFACES.values()}
    for surface, specification in SURFACES.items():
        call_sites = []
        for call_site in specification["call_sites"]:
            path = repo_root / call_site["path"]
            raw = path.read_bytes()
            text = raw.decode("utf-8")
            allocation_body = _function_body(
                text,
                call_site["allocation_function"],
                path=path,
            )
            resolver_body = _function_body(
                text,
                call_site["resolver_function"],
                path=path,
            )
            if allocation_body.count(call_site["allocation"]) != 1:
                raise FixedWidthLabelError(
                    f"{path}: expected one {surface} allocation in "
                    f"{call_site['allocation_function']}"
                )
            for field in ("resolver", "fallback"):
                if resolver_body.count(call_site[field]) != 1:
                    raise FixedWidthLabelError(
                        f"{path}: expected one {surface} {field} in "
                        f"{call_site['resolver_function']}"
                    )
            resolver_offset = resolver_body.index(call_site["resolver"])
            fallback_offset = resolver_body.index(call_site["fallback"])
            guard_offset = resolver_body.rfind(
                "#if FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED",
                0,
                resolver_offset,
            )
            else_offset = resolver_body.find("#else", resolver_offset)
            endif_offset = resolver_body.find("#endif", fallback_offset)
            if not (
                guard_offset >= 0
                and resolver_offset < else_offset < fallback_offset < endif_offset
            ):
                raise FixedWidthLabelError(
                    f"{path}: {surface} resolver/fallback must be guarded by "
                    "FE8_LOCALIZED_GAME_TEXT_CJK_PROFILE_ENABLED"
                )
            api_counts[specification["api"]] += text.count(
                specification["api"] + "("
            )
            call_sites.append(
                {
                    "allocation_anchor": call_site["allocation"],
                    "allocation_function": call_site["allocation_function"],
                    "fallback_anchor": call_site["fallback"],
                    "path": call_site["path"].as_posix(),
                    "resolver_anchor": call_site["resolver"],
                    "resolver_function": call_site["resolver_function"],
                    "sha256": _sha256(raw),
                }
            )
        data_path = repo_root / specification["data_path"]
        data_raw = data_path.read_bytes()
        inputs[surface] = {
            "allocation_pixels": specification["allocation_pixels"],
            "call_sites": call_sites,
            "category": specification["category"],
            "data_source": {
                "path": specification["data_path"].as_posix(),
                "sha256": _sha256(data_raw),
            },
            "target_ids": [
                f"0x{target_id:04X}" for target_id in _message_ids(data_path)
            ],
        }
    for api, call_count in api_counts.items():
        definition_count = sum(
            path.read_text(encoding="utf-8").count(api + "(")
            for path in (repo_root / "src").glob("*.c")
        )
        if definition_count != call_count + 1:
            raise FixedWidthLabelError(
                f"{api}: expected one definition plus {call_count} audited "
                f"call(s), found {definition_count}"
            )
    return inputs


def _records(
    *,
    locale: str,
    surface: str,
    payloads: Mapping[int, str],
    aliases: Mapping[int, str],
    target_ids: Sequence[int],
    allocation_pixels: int,
    ascii_widths: Mapping[int, int],
    cjk_widths: Mapping[int, int],
    payload_widths: Mapping[int, int] | None = None,
    raw_bytes: Mapping[int, bytes] | None = None,
    fallback_ids: frozenset[int] = frozenset(),
) -> Tuple[Dict[str, Any], ...]:
    target_set = set(target_ids)
    stale_aliases = sorted(set(aliases) - target_set)
    if stale_aliases:
        raise FixedWidthLabelError(
            f"{locale}/{surface}: aliases target non-{SURFACES[surface]['category']} "
            + ", ".join(f"0x{target_id:04X}" for target_id in stale_aliases)
        )

    records = []
    overflow_ids = set()
    display_to_targets: Dict[Tuple[str, int], list[int]] = {}
    for target_id in target_ids:
        canonical = payloads.get(target_id)
        if not isinstance(canonical, str) or not canonical:
            raise FixedWidthLabelError(
                f"{locale}/{surface}: 0x{target_id:04X} has no final payload"
            )
        try:
            canonical_width = (
                payload_widths[target_id]
                if payload_widths is not None and target_id in payload_widths
                else _line_width(
                    canonical,
                    locale=locale,
                    ascii_widths=ascii_widths,
                    cjk_widths=cjk_widths,
                )
            )
        except EndingLayoutError as error:
            raise FixedWidthLabelError(
                f"{locale}/{surface}/0x{target_id:04X}: {error}"
            ) from error
        alias = aliases.get(target_id)
        baseline_locale = "en" if target_id in fallback_ids else locale
        canonical_vanilla_baseline = (
            surface == "character_name_40"
            and allocation_pixels >= SURFACES[surface]["allocation_pixels"]
            and raw_bytes is not None
            and target_id in raw_bytes
            and CANONICAL_VANILLA_NARROW_LABEL_OVERFLOW_SHA256.get(
                baseline_locale, {}
            ).get(target_id)
            == _sha256(raw_bytes[target_id])
        )
        if canonical_width > allocation_pixels and not canonical_vanilla_baseline:
            overflow_ids.add(target_id)
            if alias is None:
                raise FixedWidthLabelError(
                    f"{locale}/{surface}/0x{target_id:04X}: canonical width "
                    f"{canonical_width}px exceeds {allocation_pixels}px without "
                    "a display alias"
                )
        elif alias is not None:
            raise FixedWidthLabelError(
                f"{locale}/{surface}/0x{target_id:04X}: non-overflow alias is "
                "forbidden"
            )
        display = alias if alias is not None else canonical
        try:
            display_width = canonical_width if alias is None else _line_width(
                display,
                locale=locale,
                ascii_widths=ascii_widths,
                cjk_widths=cjk_widths,
            )
        except EndingLayoutError as error:
            raise FixedWidthLabelError(
                f"{locale}/{surface}/0x{target_id:04X} alias: {error}"
            ) from error
        if display_width > allocation_pixels and not canonical_vanilla_baseline:
            raise FixedWidthLabelError(
                f"{locale}/{surface}/0x{target_id:04X}: display width "
                f"{display_width}px exceeds {allocation_pixels}px"
            )
        display_to_targets.setdefault((display, display_width), []).append(target_id)
        records.append(
            {
                "alias_applied": alias is not None,
                "canonical_text": canonical,
                "canonical_width": canonical_width,
                "display_text": display,
                "display_width": display_width,
                "target_id": f"0x{target_id:04X}",
            }
        )
    if set(aliases) != overflow_ids:
        raise FixedWidthLabelError(
            f"{locale}/{surface}: alias set does not exactly match overflows"
        )
    collisions = {
        display: targets
        for display, targets in display_to_targets.items()
        if len(targets) > 1 and any(target in aliases for target in targets)
    }
    if collisions:
        detail = "; ".join(
            f"{text!r}@{width}px="
            + ",".join(f"0x{target_id:04X}" for target_id in targets)
            for (text, width), targets in sorted(collisions.items())
        )
        raise FixedWidthLabelError(
            f"{locale}/{surface}: compact display aliases collide: {detail}"
        )
    return tuple(records)


def _compiled_surface_contract(
    *,
    compiled_surface_targets: Mapping[str, frozenset[int]],
    compiled_surface_allocations: Mapping[str, int] | None = None,
) -> Dict[str, Any]:
    """Build fixed-width surface contract from compiler-selected AST/ELF observations."""
    inputs: Dict[str, Any] = {}
    for surface, specification in SURFACES.items():
        alloc_px = specification["allocation_pixels"]
        if (
            compiled_surface_allocations is not None
            and surface in compiled_surface_allocations
        ):
            alloc_px = int(compiled_surface_allocations[surface])
            if alloc_px <= 0:
                raise FixedWidthLabelError(
                    f"{surface}: compiled allocation {alloc_px}px is invalid"
                )
        targets = compiled_surface_targets.get(surface) or frozenset()
        inputs[surface] = {
            "allocation_pixels": alloc_px,
            "call_sites": [
                {
                    "allocation_function": call_site["allocation_function"],
                    "path": call_site["path"].as_posix(),
                    "resolver_function": call_site["resolver_function"],
                    "source": "compiled_observations",
                }
                for call_site in specification["call_sites"]
            ],
            "category": specification["category"],
            "data_source": {
                "path": specification["data_path"].as_posix(),
                "source": "compiled_observations",
            },
            "target_ids": [
                f"0x{target:04X}" for target in sorted(targets)
            ],
        }
    return inputs


def build_fixed_width_label_metrics(
    repo_root: Path,
    *,
    localized_payloads: Mapping[str, Mapping[int, str | bytes]],
    aliases_path: Path | None = None,
    fallback_payloads: Mapping[int, bytes] | None = None,
    schema_inputs: SchemaInputs | None = None,
    compiled_surface_targets: Mapping[str, frozenset[int]] | None = None,
    compiled_surface_allocations: Mapping[str, int] | None = None,
    font_metrics: SelectedFontMetrics | None = None,
    native_english: bool = True,
) -> Dict[str, Any]:
    repo_root = Path(repo_root)
    aliases_path = (
        repo_root / ALIASES_PATH if aliases_path is None else Path(aliases_path)
    )
    aliases, alias_raw = _load_json(aliases_path)
    parsed_aliases = load_fixed_width_aliases(aliases_path)
    if not _SHA256_RE.fullmatch(_sha256(alias_raw)):
        raise FixedWidthLabelError("alias registry SHA-256 generation failed")
    if compiled_surface_targets is not None:
        source_contract = _compiled_surface_contract(
            compiled_surface_targets=compiled_surface_targets,
            compiled_surface_allocations=compiled_surface_allocations,
        )
    else:
        source_contract = _source_contract(repo_root)
    if schema_inputs is not None:
        # Always resolve every table (overridden or inherited) so inherited
        # tables are never silently dropped when SchemaInputs is supplied.
        for surface, specification in SURFACES.items():
            table = {"character": "characters", "class": "classes", "item": "items"}[
                specification["category"]
            ]
            if table not in schema_inputs.sources:
                continue
            schema = schema_inputs.resolve(table)
            source = Path(schema_inputs.source(schema))
            if not source.is_absolute():
                source = repo_root / source
            try:
                records = schema.load_records(str(source))
            except GeneratedDataError as error:
                raise FixedWidthLabelError(str(error)) from error
            targets = {
                record.name_text_id
                for record in records
                if (record.name_text_id is not None and record.name_text_id >= 0)
                or record.name_text_loc is not None
            }
            if fallback_payloads is not None and not targets <= set(fallback_payloads):
                raise FixedWidthLabelError(
                    f"{table}: selected name IDs are outside the active set"
                )
            existing = (
                {int(t, 16) for t in source_contract[surface]["target_ids"]}
                if compiled_surface_targets is not None
                and compiled_surface_targets.get(surface) is not None
                else set()
            )
            source_contract[surface]["target_ids"] = [
                f"0x{target:04X}" for target in sorted(existing | targets)
            ]
            source_contract[surface]["data_source"] = {
                "path": str(schema_inputs.source(schema)),
                "sha256": _sha256(source.read_bytes()),
            }
    if font_metrics is None:
        ascii_widths = _ascii_widths(repo_root)
    else:
        try:
            ascii_widths = font_metrics["ascii"]["system"]
        except KeyError as error:
            raise FixedWidthLabelError(
                "selected native system-font metrics are unavailable"
            ) from error
    locales = {}
    font_inputs = {}
    total_aliases = 0
    total_labels = 0
    for locale in ("en", "ja", "zh-Hans", "fr", "de", "es", "it"):
        if locale not in localized_payloads:
            continue
        if locale == "en":
            cjk_widths: Mapping[int, int] = {}
            font_input: Any = (
                {"native": font_metrics["inputs"], "locale": "en", "style": "system"}
                if font_metrics is not None
                else {"locale": "en", "style": "system", "source": "graphics/font/font_item"}
            )
        elif font_metrics is None and locale in ("ja", "zh-Hans"):
            cjk_widths, font_input = _cjk_widths(repo_root, locale)
        elif font_metrics is None:
            codepoint_path = repo_root / "graphics/fonts/eu/eu.system.codepoints.u32le"
            width_path = repo_root / "graphics/fonts/eu/eu.system.widths.u8"
            codepoint_data = codepoint_path.read_bytes()
            width_data = width_path.read_bytes()
            if len(codepoint_data) != len(width_data) * 4:
                raise FixedWidthLabelError(
                    f"{locale}: EU codepoint/width count mismatch"
                )
            cjk_widths = {
                int.from_bytes(codepoint_data[index * 4 : index * 4 + 4], "little"): width
                for index, width in enumerate(width_data)
            }
            font_input = {
                "codepoints_path": codepoint_path.relative_to(repo_root).as_posix(),
                "widths_path": width_path.relative_to(repo_root).as_posix(),
            }
        else:
            locale_tables = font_metrics["localized"].get(locale)
            if locale_tables is not None and "system" in locale_tables:
                cjk_widths = locale_tables["system"]
            else:
                has_non_ascii = False
                for _val in localized_payloads[locale].values():
                    if isinstance(_val, bytes):
                        if any(b >= 0x80 for b in _val):
                            has_non_ascii = True
                            break
                    elif any(ord(ch) >= 0x80 for ch in _val):
                        has_non_ascii = True
                        break
                if has_non_ascii:
                    raise FixedWidthLabelError(
                        f"{locale}: selected native system-font metrics are unavailable"
                    )
                cjk_widths = {}
            font_input = {
                "native": font_metrics["inputs"],
                "locale": locale,
                "style": "system",
                "glyph_count": len(cjk_widths),
            }
        font_inputs[locale] = font_input
        surfaces = {}
        locale_aliases = parsed_aliases.get(locale, {})
        for surface, specification in SURFACES.items():
            contract = source_contract[surface]
            target_ids = tuple(
                int(target, 16)
                for target in contract["target_ids"]
                if fallback_payloads is None or int(target, 16) in fallback_payloads
            )
            payloads = localized_payloads[locale]
            effective_target_ids: list[int] = []
            effective_payloads: Dict[int, str] = {}
            payload_widths: Dict[int, int] = {}
            raw_bytes_map: Dict[int, bytes] = {}
            used_fallback_ids: set[int] = set()
            for target in target_ids:
                payload = payloads.get(target)
                used_fallback = False
                if payload is None and fallback_payloads is not None:
                    payload = fallback_payloads.get(target)
                    used_fallback = payload is not None
                if payload is None:
                    effective_target_ids.append(target)
                    continue
                # Stock empty message 0x0000 is an unused placeholder sentinel in base tables,
                # whereas any non-empty message allocated at 0x0000 must still satisfy surface bounds.
                if target == 0 and payload in (b"\x00", ""):
                    continue
                effective_target_ids.append(target)
                if used_fallback:
                    used_fallback_ids.add(target)
                if isinstance(payload, bytes):
                    from scripts.localization.game_catalog.control_streams import (
                        ControlStreamError,
                        tokenize_payload,
                    )
                    from .width_contract import (
                        TextWidthContractError,
                        WidthMetrics,
                        _scalar_width,
                    )

                    is_native_en = native_english and (locale == "en" or used_fallback)
                    is_bytewise_en = (locale == "en") or used_fallback
                    try:
                        tokens = tokenize_payload(
                            payload,
                            source_name=f"name 0x{target:04X}",
                            native_english=is_native_en,
                        )
                    except (ControlStreamError, ValueError) as error:
                        raise FixedWidthLabelError(
                            f"name 0x{target:04X}: invalid rendered payload"
                        ) from error
                    if any(
                        token.kind == "extended"
                        and token.scalar in (0x12, 0x13, 0x14, 0x15, 0x20, 0x22)
                        for token in tokens
                    ):
                        raise FixedWidthLabelError(
                            f"name 0x{target:04X}: substitutions are unsupported in fixed labels"
                        )
                    if any(
                        token.kind == "control" and token.control in (0x01, 0x02)
                        for token in tokens
                    ):
                        raise FixedWidthLabelError(
                            f"name 0x{target:04X}: line controls are unsupported in fixed labels"
                        )
                    # Native English GetStringTextLenASCII treats any remaining byte
                    # as a raw glyph-table index (null deref on missing glyph), except any
                    # trailing run of 0x1F ([.]) which SetMsgTerminator strips to NUL on decode
                    # (src/msg.c:1152-1185); localized DrawTextInline permits 0x80 0x21/0x25.
                    trailing_1f_start = (
                        len(tokens) - 1 if (tokens and tokens[-1].kind == "end") else len(tokens)
                    )
                    while (
                        trailing_1f_start > 0
                        and tokens[trailing_1f_start - 1].kind == "control"
                        and tokens[trailing_1f_start - 1].control == 0x1F
                    ):
                        trailing_1f_start -= 1
                    for tok_idx, token in enumerate(tokens):
                        if token.kind == "control":
                            if token.control == 0x1F and tok_idx >= trailing_1f_start:
                                continue
                            raise FixedWidthLabelError(
                                f"name 0x{target:04X}: control opcode 0x{token.control:02X} "
                                "is unsupported in fixed labels"
                            )
                        if token.kind == "extended" and (
                            is_bytewise_en or token.scalar not in (0x21, 0x25)
                        ):
                            raise FixedWidthLabelError(
                                f"name 0x{target:04X}: extended control 0x80 0x{token.scalar:02X} "
                                "is unsupported in fixed labels"
                            )
                    metrics = WidthMetrics(
                        locale="en" if used_fallback else locale,
                        style="system",
                        ascii_widths=ascii_widths,
                        cjk_widths=cjk_widths,
                        native_english=is_native_en,
                    )
                    scalars = tuple(
                        token.scalar
                        for token in tokens
                        if token.kind == "scalar" and token.scalar is not None
                    )
                    try:
                        total_px = 0
                        if is_bytewise_en:
                            # English labels and English fallbacks run GetStringTextLenASCII
                            # (src/fontgrp.c:1230-1241), consuming UTF-8 U+3000 atomically as a
                            # 16px space when FE8_TEXT_UTF8_ENABLED (!is_native_en) and indexing
                            # glyphs[b] directly for all other bytes.
                            eff_end = (
                                tokens[trailing_1f_start - 1].offset
                                + tokens[trailing_1f_start - 1].length
                                if trailing_1f_start > 0
                                else 0
                            )
                            idx = 0
                            while idx < eff_end:
                                if (
                                    not is_native_en
                                    and idx + 3 <= eff_end
                                    and payload[idx : idx + 3] == b"\xE3\x80\x80"
                                ):
                                    total_px += 16
                                    idx += 3
                                    continue
                                byte_val = payload[idx]
                                if byte_val not in ascii_widths:
                                    raise FixedWidthLabelError(
                                        f"{locale}/{surface}/0x{target:04X}: raw byte "
                                        f"0x{byte_val:02X} has no glyph in System font for "
                                        "GetStringTextLenASCII"
                                    )
                                total_px += ascii_widths[byte_val]
                                idx += 1
                        else:
                            for scalar in scalars:
                                total_px += _scalar_width(scalar, metrics)
                        payload_widths[target] = total_px
                    except TextWidthContractError as error:
                        raise FixedWidthLabelError(
                            f"{locale}/{surface}/0x{target:04X}: {error}"
                        ) from error
                    effective_payloads[target] = "".join(
                        "\u3000" if scalar == LEGACY_SJIS_SPACE_SCALAR else chr(scalar)
                        for scalar in scalars
                    )
                    raw_bytes_map[target] = payload
                else:
                    effective_payloads[target] = payload
            # Preserve active-catalog aliases for this surface so _records rejects
            # stale or mis-surfaced aliases (only prune out-of-range IDs for reduced catalogs).
            active_aliases = {
                target: value
                for target, value in locale_aliases.get(surface, {}).items()
                if fallback_payloads is None or target in fallback_payloads
            }
            effective_allocation_pixels = int(contract["allocation_pixels"])
            records = _records(
                locale=locale,
                surface=surface,
                payloads=effective_payloads,
                aliases=active_aliases,
                target_ids=tuple(effective_target_ids),
                allocation_pixels=effective_allocation_pixels,
                ascii_widths=ascii_widths,
                cjk_widths=cjk_widths,
                payload_widths=payload_widths or None,
                raw_bytes=raw_bytes_map or None,
                fallback_ids=frozenset(used_fallback_ids),
            )
            alias_count = sum(record["alias_applied"] for record in records)
            total_aliases += alias_count
            total_labels += len(records)
            surfaces[surface] = {
                "allocation_pixels": effective_allocation_pixels,
                "alias_count": alias_count,
                "label_count": len(records),
                "overflow_count": 0,
                "records": list(records),
            }
        locales[locale] = {"surfaces": surfaces}
    return {
        "alias_registry": {
            "path": (
                aliases_path.relative_to(repo_root).as_posix()
                if aliases_path.is_relative_to(repo_root)
                else aliases_path.as_posix()
            ),
            "sha256": _sha256(alias_raw),
        },
        "font_inputs": font_inputs,
        "kind": "fe8u-fixed-width-label-metrics",
        "locales": locales,
        "schema_version": 1,
        "source_contract": source_contract,
        "summary": {
            "alias_count": total_aliases,
            "label_count": total_labels,
            "locale_count": len(locales),
            "overflow_count": 0,
            "surface_count": len(SURFACES),
        },
    }
