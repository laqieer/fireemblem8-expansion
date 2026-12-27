"""Deterministic builder for full-game localized catalogs."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, Mapping, Optional, Sequence, Tuple

from scripts.generated_data.diagnostics import GeneratedDataError
from scripts.generated_data.schema import SchemaInputs

if TYPE_CHECKING:
    from .compiled_fonts import SelectedFontMetrics

from scripts.localization.game_locales.controls import (
    ControlSyntaxError,
    expand_canonical_text,
)
from scripts.localization.game_locales.coverage import load_fe8u_target_ids
from scripts.localization.game_locales.mapping import (
    MappingError,
    format_message_id,
    validate_mapping_document,
)
from scripts.localization.game_locales.fixed_width_labels import (
    ALIASES_PATH as FIXED_WIDTH_ALIASES_PATH,
    SURFACES as FIXED_WIDTH_SURFACES,
    FixedWidthLabelError,
    build_fixed_width_label_metrics,
    load_fixed_width_aliases,
)
from scripts.localization.game_locales.width_contract import (
    DEFAULT_WIDTH_REGISTRY_PATH,
    TextWidthContractError,
    _cached_c_sources,
    _file_stat_sig,
    apply_width_contract,
    load_width_registry,
)
from scripts.localization.legacy_spacing import LEGACY_SJIS_SPACE_BYTES
from scripts.localization.game_locales.parsers import LocaleSourceError, parse_hash_indexed
from scripts.localization.game_locales.raw_providers import (
    PINNED_SOURCE_REPOSITORY,
    PINNED_SOURCE_REVISION,
    RawProvider,
    RawProviderError,
    load_ja_raw_providers,
    resolve_ja_raw_text,
)
from scripts.texttools import textprocess
from scripts.texttools.multilang_codec import build_catalog
from scripts.texttools.multilang_codec.codec import (
    BIT_FRAMED_SCHEMA as CODEC_SCHEMA,
    _validate_message,
)

from .c_emitter import render_config_header, render_declarations, render_header, render_source
from .constants import (
    BUDGET_KIND,
    BUDGET_SCHEMA_VERSION,
    CJK_LOCALE_IDS,
    ENTRY_STRUCT_SIZE_BYTES,
    EU_LOCALE_IDS,
    FALLBACK_KIND_EXPLICIT_ENGLISH,
    FALLBACK_KIND_NONE,
    FALLBACK_KIND_PROVIDER_UNAVAILABLE,
    LOCALE_CATALOG_STRUCT_SIZE_BYTES,
    LOCALE_IDS,
    LOCALE_POINTER_ARRAY_BYTES,
    OUTPUT_BUDGET_NAME,
    OUTPUT_CONFIG_HEADER_NAME,
    OUTPUT_DECLARATIONS_HEADER_NAME,
    OUTPUT_HEADER_NAME,
    OUTPUT_REPORT_NAME,
    OUTPUT_SOURCE_NAME,
    PRESENT_PROVIDER_KINDS,
    REPORT_KIND,
    REPORT_SCHEMA_VERSION,
    SOURCE_KINDS,
    TARGET_STORAGE_BYTES,
)
from .english_source import (
    encode_english_source_text,
    load_english_definitions,
    load_english_source_entries,
    load_native_english_source_entries,
    validate_english_source_header,
)
from .compiled_inputs import (
    _STEP2_OBSERVATION_KEYS,
    _compiler_argv_enables_localized_font,
    _ensure_private_cache_dir,
    _helpbox_rows_for_item_attributes,
    _read_private_cache_bytes,
    _resolve_step2_cache_dir,
    _step2_body_digest,
    _write_private_cache_bytes,
    collect_compiled_observations,
    load_valid_portrait_ids,
    validate_compiled_references,
)
from .model import (
    ComposedGameCatalog,
    EnglishCatalogBundle,
    EntryPayloadMeta,
    GameCatalogBuild,
    GameCatalogError,
    LocaleCatalogBundle,
)
from .control_streams import (
    CONTROL_DOMAIN_FE8J,
    CONTROL_DOMAIN_FE8U,
    DEFAULT_EVENT_ROOT,
    DEFAULT_PORTRAIT_MAP_PATH,
    ENGLISH_STORAGE_BYTES,
    ITEM_ARTICLE_INDEFINITE,
    ControlStreamError,
    expanded_replacement_length,
    load_talk_font_metrics,
    load_portrait_operand_map,
    remap_fe8j_portrait_operands,
    tokenize_payload,
    validate_english_control_stream,
    validate_event_continuations,
    validate_final_payload,
    validate_final_payload_storage,
)

DEFAULT_ENGLISH_TEXTS_PATH = Path("texts/texts.txt")
DEFAULT_ENGLISH_DEFINITIONS_PATH = Path("texts/textdefs.txt")
DEFAULT_JA_INDEXED_PATH = Path("texts/locales/ja/indexed.txt")
DEFAULT_JA_RAW_PATH = Path("texts/locales/ja/raw.json")
DEFAULT_ZH_INDEXED_PATH = Path("texts/locales/zh-Hans/indexed.txt")
DEFAULT_ZH_RAW_PATH = Path("texts/locales/zh-Hans/raw.json")
DEFAULT_MAPPING_PATH = Path("texts/locales/mapping/fe8u_target_map.json")
DEFAULT_EU_MAPPING_PATH = Path("texts/locales/mapping/fe8eu_to_fe8u.json")
DEFAULT_EU_INDEXED_PATHS = {
    locale: Path(f"texts/locales/eu/indexed.{locale}.txt")
    for locale in EU_LOCALE_IDS
}
DEFAULT_EU_AUTHORED_PATHS = {
    locale: Path(f"texts/locales/eu/authored.{locale}.json")
    for locale in EU_LOCALE_IDS
}
DEFAULT_TARGET_HEADER_PATH = Path("include/constants/msg.h")
DEFAULT_AUTHORED_PATHS = {
    "ja": Path("texts/locales/authored/catalog.ja.json"),
    "zh-Hans": Path("texts/locales/authored/catalog.zh-Hans.json"),
}

_AUTHORED_KIND = "fe8u-game-authored-catalog"
_TEXT_TOKEN_RE = re.compile(r"\[([^\[\]\r\n]+)\]")


def canonical_json_bytes(data: Any) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode(
        "utf-8"
    )


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _strict_utf8_text(path: Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise GameCatalogError(f"{path}: file is not strict UTF-8") from error


def _load_json(path: Path) -> Any:
    try:
        return json.loads(_strict_utf8_text(path))
    except json.JSONDecodeError as error:
        raise GameCatalogError(f"{path}: invalid JSON: {error}") from error


def _load_indexed(path: Path) -> Dict[int, str]:
    text = _strict_utf8_text(path)
    matches = list(re.finditer(r"^#0x([0-9A-Fa-f]{4})$", text, re.MULTILINE))
    if not matches:
        raise GameCatalogError(f"{path}: no indexed markers found")
    expected_last_id = int(matches[-1].group(1), 16)
    try:
        messages = parse_hash_indexed(
            text,
            expected_last_id=expected_last_id,
            source_name=str(path),
        )
    except LocaleSourceError as error:
        raise GameCatalogError(str(error)) from error
    return {message.id: message.text for message in messages}


def _load_raw_records(path: Path) -> Dict[str, str]:
    data = _load_json(path)
    if not isinstance(data, dict):
        raise GameCatalogError(f"{path}: raw record root must be an object")
    if data.get("schema_version") != 2:
        raise GameCatalogError(f"{path}: raw records schema_version must be 2")
    if data.get("locale_id") != "zh-Hans":
        raise GameCatalogError(f"{path}: raw records locale_id must be \"zh-Hans\"")
    if data.get("source_layout") != "FE8CN-raw-address":
        raise GameCatalogError(
            f"{path}: raw records source_layout must be FE8CN-raw-address"
        )
    records = data.get("records")
    if not isinstance(records, list):
        raise GameCatalogError(f"{path}: raw records list is missing")
    unique_import_count = data.get("unique_import_count")
    if unique_import_count is not None and unique_import_count != len(records):
        raise GameCatalogError(
            f"{path}: unique_import_count does not match records length"
        )
    if data.get("record_count") is None:
        raise GameCatalogError(f"{path}: record_count is missing")
    result: Dict[str, str] = {}
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise GameCatalogError(f"{path}: records[{index}] must be an object")
        import_id = record.get("import_id")
        text = record.get("text")
        provenance = record.get("provenance")
        if not isinstance(import_id, str) or not import_id:
            raise GameCatalogError(
                f"{path}: records[{index}].import_id must be a non-empty string"
            )
        if not isinstance(text, str):
            raise GameCatalogError(f"{path}: records[{index}].text must be a string")
        if not isinstance(provenance, dict):
            raise GameCatalogError(
                f"{path}: records[{index}].provenance must be an object"
            )
        if import_id in result:
            raise GameCatalogError(f"{path}: duplicate raw import_id {import_id!r}")
        result[import_id] = text
    return result


def _load_ja_raw_records(
    path: Path,
    *,
    expected_repository: str | None,
    expected_revision: str | None,
) -> Dict[int, RawProvider]:
    try:
        return load_ja_raw_providers(
            _load_json(path),
            source_root=Path(path).parent,
            expected_repository=expected_repository,
            expected_revision=expected_revision,
        )
    except RawProviderError as error:
        raise GameCatalogError(f"{path}: {error}") from error


def _resolve_extends_path(
    base_ref: Any, *, child_path: Path, repo_root: Path | None
) -> Path:
    if not isinstance(base_ref, str) or not base_ref.strip():
        raise GameCatalogError(f"{child_path}: extends must be a non-empty relative path string")
    ref_path = Path(base_ref)
    if ref_path.is_absolute():
        raise GameCatalogError(f"{child_path}: extends path must be relative, got {base_ref!r}")
    root = (repo_root or Path(__file__).resolve().parents[3]).resolve()
    candidate = (root / ref_path).resolve()
    if not candidate.is_file():
        candidate = (child_path.resolve().parent / ref_path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as error:
        raise GameCatalogError(
            f"{child_path}: extends path {base_ref!r} escapes repository root"
        ) from error
    if not candidate.is_file():
        raise GameCatalogError(f"{child_path}: extends target {base_ref!r} does not exist")
    return candidate


def _load_authored_catalog_file(
    locale: str,
    path: Path,
    *,
    repo_root: Path | None = None,
    seen: frozenset[Path] = frozenset(),
) -> Dict[str, str]:
    resolved = path.resolve()
    if resolved in seen:
        raise GameCatalogError(f"{path}: cyclic extends reference in authored catalog")
    data = _load_json(path)
    if not isinstance(data, dict):
        raise GameCatalogError(f"{path}: authored catalog root must be an object")
    if data.get("kind") not in (None, _AUTHORED_KIND):
        raise GameCatalogError(
            f"{path}: authored catalog kind must be {_AUTHORED_KIND!r} when present"
        )
    file_locale = data.get("locale", locale)
    if file_locale != locale:
        raise GameCatalogError(
            f"{path}: authored catalog locale {file_locale!r} does not match {locale!r}"
        )
    normalized: Dict[str, str] = {}
    if "extends" in data:
        base_path = _resolve_extends_path(
            data["extends"], child_path=path, repo_root=repo_root
        )
        normalized.update(
            _load_authored_catalog_file(
                locale,
                base_path,
                repo_root=repo_root,
                seen=seen | {resolved},
            )
        )
    strings = data.get("strings")
    if not isinstance(strings, dict):
        raise GameCatalogError(f"{path}: authored catalog strings must be an object")
    for key, value in sorted(strings.items()):
        if not isinstance(key, str) or not key:
            raise GameCatalogError(
                f"{path}: authored translation keys must be non-empty strings"
            )
        if not isinstance(value, str):
            raise GameCatalogError(f"{path}: authored string {key!r} must be a string")
        normalized[key] = value
    return normalized


def _load_authored_catalogs(
    paths: Optional[Mapping[str, Path]], *, repo_root: Path | None = None
) -> Dict[str, Dict[str, str]]:
    if not paths:
        return {}
    catalogs: Dict[str, Dict[str, str]] = {}
    for locale, path in sorted(paths.items()):
        if locale not in LOCALE_IDS:
            raise GameCatalogError(f"unsupported authored locale {locale!r}")
        catalogs[locale] = _load_authored_catalog_file(
            locale, path, repo_root=repo_root
        )
    return catalogs


def _load_mapping_document_dict(
    path: Path,
    *,
    repo_root: Path | None = None,
    seen: frozenset[Path] = frozenset(),
) -> Dict[str, Any]:
    resolved = path.resolve()
    if resolved in seen:
        raise GameCatalogError(f"{path}: cyclic extends reference in mapping document")
    data = _load_json(path)
    if not isinstance(data, dict):
        raise GameCatalogError(f"{path}: mapping root must be an object")
    if "extends" not in data:
        return data
    base_path = _resolve_extends_path(
        data["extends"], child_path=path, repo_root=repo_root
    )
    base_doc = _load_mapping_document_dict(
        base_path, repo_root=repo_root, seen=seen | {resolved}
    )
    for field in ("schema_version", "kind", "authority", "authoritative", "locale_ids"):
        if base_doc.get(field) != data.get(field):
            raise GameCatalogError(
                f"{path}: mapping {field!r} ({data.get(field)!r}) does not match "
                f"extended base {base_path} ({base_doc.get(field)!r})"
            )
    base_rows = base_doc.get("rows")
    child_rows = data.get("rows")
    if not isinstance(base_rows, list) or not isinstance(child_rows, list):
        raise GameCatalogError(f"{path}: mapping rows must be an array")
    merged_by_id: Dict[int, Dict[str, Any]] = {}
    seen_base_ids: set[int] = set()
    for row in base_rows:
        if not isinstance(row, dict) or not isinstance(row.get("target_id"), str):
            raise GameCatalogError(f"{base_path}: malformed base mapping row")
        try:
            tid = int(row["target_id"], 16)
        except ValueError as error:
            raise GameCatalogError(
                f"{base_path}: invalid target_id {row['target_id']!r} in base mapping row"
            ) from error
        if tid in seen_base_ids:
            raise GameCatalogError(
                f"{base_path}: duplicate target_id {row['target_id']!r} in base mapping document"
            )
        seen_base_ids.add(tid)
        merged_by_id[tid] = row
    seen_child_ids: set[int] = set()
    for row in child_rows:
        if not isinstance(row, dict) or not isinstance(row.get("target_id"), str):
            raise GameCatalogError(f"{path}: malformed child mapping row")
        try:
            tid = int(row["target_id"], 16)
        except ValueError as error:
            raise GameCatalogError(
                f"{path}: invalid target_id {row['target_id']!r} in child mapping row"
            ) from error
        if tid in seen_child_ids:
            raise GameCatalogError(
                f"{path}: duplicate target_id {row['target_id']!r} in child mapping document"
            )
        seen_child_ids.add(tid)
        merged_by_id[tid] = row
    merged = {k: v for k, v in data.items() if k != "extends"}
    merged["rows"] = [merged_by_id[tid] for tid in sorted(merged_by_id)]
    return merged


def _load_mapping(path: Path, *, target_count: int, repo_root: Path | None = None):
    data = _load_mapping_document_dict(path, repo_root=repo_root)
    try:
        mapping = validate_mapping_document(data, target_count=target_count, repo_root=repo_root)
    except MappingError as error:
        raise GameCatalogError(str(error)) from error
    if not mapping.coverage_eligible:
        raise GameCatalogError(f"{path}: mapping must be authoritative and verified")
    expected_locales = tuple(CJK_LOCALE_IDS)
    if tuple(mapping.locale_ids) != expected_locales:
        raise GameCatalogError(
            f"{path}: mapping locale_ids must be {expected_locales}, got {mapping.locale_ids}"
        )
    if len(mapping.rows) != target_count:
        raise GameCatalogError(
            f"{path}: mapping row count {len(mapping.rows)} does not match "
            f"target count {target_count}"
        )
    return mapping


def _load_eu_mapping(path: Path, *, target_count: int) -> Tuple[Dict[str, Any], ...]:
    data = _load_json(path)
    if not isinstance(data, dict):
        raise GameCatalogError(f"{path}: EU mapping root must be an object")
    if data.get("kind") != "fe8eu-to-fe8u-target-map":
        raise GameCatalogError(f"{path}: invalid EU mapping kind")
    if data.get("format") != 1 or data.get("authoritative") is not True:
        raise GameCatalogError(f"{path}: EU mapping must be authoritative format 1")
    if data.get("target_count") != target_count:
        raise GameCatalogError(
            f"{path}: target_count {data.get('target_count')!r} does not match {target_count}"
        )
    if tuple(data.get("locale_ids", ())) != EU_LOCALE_IDS:
        raise GameCatalogError(
            f"{path}: locale_ids must be {EU_LOCALE_IDS!r}"
        )
    source_count = data.get("source_message_count")
    if not isinstance(source_count, int) or source_count <= 0:
        raise GameCatalogError(f"{path}: source_message_count must be positive")
    rows = data.get("rows")
    if not isinstance(rows, list) or len(rows) != target_count:
        raise GameCatalogError(
            f"{path}: rows must contain exactly {target_count} entries"
        )

    normalized = []
    for target_id, row in enumerate(rows):
        if not isinstance(row, dict):
            raise GameCatalogError(f"{path}: rows[{target_id}] must be an object")
        if row.get("target_id") != f"0x{target_id:04X}":
            raise GameCatalogError(
                f"{path}: rows[{target_id}].target_id must be 0x{target_id:04X}"
            )
        source = row.get("source")
        if not isinstance(source, dict):
            raise GameCatalogError(f"{path}: rows[{target_id}].source is missing")
        kind = source.get("kind")
        if kind == "indexed":
            source_id = source.get("id")
            if not isinstance(source_id, str) or not re.fullmatch(
                r"0x[0-9A-F]{4}", source_id
            ):
                raise GameCatalogError(
                    f"{path}: rows[{target_id}] indexed id is invalid"
                )
            if int(source_id, 16) >= source_count:
                raise GameCatalogError(
                    f"{path}: rows[{target_id}] indexed id exceeds source range"
                )
        elif kind == "authored":
            if source.get("key") != f"0x{target_id:04X}":
                raise GameCatalogError(
                    f"{path}: rows[{target_id}] authored key must match target"
                )
        elif kind == "concat":
            raw_ids = source.get("ids")
            if (
                not isinstance(raw_ids, list)
                or not raw_ids
                or any(
                    not isinstance(source_id, str)
                    or not re.fullmatch(r"0x[0-9A-F]{4}", source_id)
                    for source_id in raw_ids
                )
            ):
                raise GameCatalogError(
                    f"{path}: rows[{target_id}] concat ids are invalid"
                )
            if any(int(source_id, 16) >= source_count for source_id in raw_ids):
                raise GameCatalogError(
                    f"{path}: rows[{target_id}] concat id exceeds source range"
                )
        elif kind == "english_preserve":
            if not isinstance(source.get("reason"), str) or not source["reason"]:
                raise GameCatalogError(
                    f"{path}: rows[{target_id}] preserve reason is missing"
                )
        else:
            raise GameCatalogError(
                f"{path}: rows[{target_id}] unsupported EU source kind {kind!r}"
            )
        normalized.append(dict(row))
    return tuple(normalized)


def _load_eu_authored_catalogs(
    paths: Mapping[str, Path],
) -> Dict[str, Dict[str, str]]:
    catalogs = {}
    for locale in EU_LOCALE_IDS:
        path = Path(paths[locale])
        data = _load_json(path)
        if data.get("kind") != "fe8eu-target-authored-catalog":
            raise GameCatalogError(f"{path}: invalid EU authored catalog kind")
        if data.get("locale") != locale:
            raise GameCatalogError(f"{path}: locale must be {locale!r}")
        strings = data.get("strings")
        if not isinstance(strings, dict):
            raise GameCatalogError(f"{path}: strings must be an object")
        normalized = {}
        for key, text in strings.items():
            if not isinstance(key, str) or not re.fullmatch(r"0x[0-9A-F]{4}", key):
                raise GameCatalogError(f"{path}: invalid authored target key {key!r}")
            if not isinstance(text, str) or not text:
                raise GameCatalogError(f"{path}: {key} must be a non-empty string")
            encode_canonical_text(text)
            normalized[key] = text
        catalogs[locale] = normalized
    return catalogs


def _encode_control_unit(value: int) -> bytes:
    low = value & 0xFF
    high = (value >> 8) & 0xFF
    chunk = bytes((low,))
    if high:
        chunk += bytes((high,))
    return chunk


def encode_canonical_text(
    text: str,
    *,
    preserve_legacy_sjis_space: bool = False,
) -> bytes:
    try:
        units = expand_canonical_text(text)
    except ControlSyntaxError as error:
        raise GameCatalogError(str(error)) from error
    payload = bytearray()
    for unit in units:
        if isinstance(unit, str):
            if "\r" in unit or "\n" in unit:
                raise GameCatalogError(
                    "literal text contains a physical newline; use [CTRL:0001]"
                )
            encoded = unit.encode("utf-8")
            if preserve_legacy_sjis_space:
                encoded = encoded.replace(
                    "\u3000".encode("utf-8"),
                    LEGACY_SJIS_SPACE_BYTES,
                )
            if b"\x00" in encoded:
                raise GameCatalogError("literal UTF-8 payload contains an embedded NUL byte")
            payload.extend(encoded)
        else:
            payload.extend(_encode_control_unit(unit))
    payload.append(0)
    data = bytes(payload)
    try:
        tokenize_payload(data, source_name="canonical text")
    except ControlStreamError as error:
        raise GameCatalogError(str(error)) from error
    return data


def encode_authored_text(
    text: str,
    definitions: Mapping[str, Tuple[int, ...]],
    *,
    source_name: str,
) -> bytes:
    token_names = _TEXT_TOKEN_RE.findall(text)
    named_tokens = [name for name in token_names if not name.startswith("CTRL:")]
    if named_tokens:
        if len(named_tokens) != len(token_names):
            raise GameCatalogError(
                f"{source_name}: named and canonical control tokens must not mix"
            )
        return encode_english_source_text(
            text,
            definitions,
            source_name=source_name,
        )
    return encode_canonical_text(text)


def _mapping_source_counts(mapping) -> Dict[str, int]:
    counts = Counter(row.source_kind for row in mapping.rows)
    return {kind: counts.get(kind, 0) for kind in SOURCE_KINDS}


def _normalize_enabled_locales(enabled_locales: Sequence[str]) -> Tuple[str, ...]:
    if isinstance(enabled_locales, str):
        requested = tuple(
            item.strip() for item in enabled_locales.split(",") if item.strip()
        )
    else:
        requested = tuple(enabled_locales)

    if not requested:
        raise GameCatalogError("enabled locales must not be empty")

    unsupported = sorted(set(requested) - set(LOCALE_IDS))
    if unsupported:
        raise GameCatalogError(
            f"unsupported enabled game-catalog locale(s) {unsupported!r}; "
            f"expected a subset of {LOCALE_IDS!r}"
        )

    if len(set(requested)) != len(requested):
        raise GameCatalogError("enabled game-catalog locales must not repeat")

    return tuple(locale for locale in LOCALE_IDS if locale in requested)


def _entry_for_locale(
    *,
    locale: str,
    row,
    indexed_sources: Mapping[str, Mapping[int, str]],
    raw_records: Mapping[str, str],
    ja_raw_records: Mapping[int, RawProvider],
    authored_records: Mapping[str, Mapping[str, str]],
    english_definitions: Mapping[str, Tuple[int, ...]],
    portrait_map,
) -> EntryPayloadMeta:
    source = dict(row.source)
    if row.source_kind == "english_fallback":
        return EntryPayloadMeta(
            target_id=row.target_id,
            mapping_source_kind=row.source_kind,
            mapping_source=source,
            locale_provider_kind=None,
            control_domain=None,
            source_text=None,
            encoded_bytes=None,
            fallback_kind=FALLBACK_KIND_EXPLICIT_ENGLISH,
            fallback_reason=source["reason"],
            note=None,
        )

    if row.source_kind == "indexed":
        source_id = int(source["id"], 16)
        if source_id not in indexed_sources[locale]:
            raise GameCatalogError(
                f"{locale}: missing indexed source {source['id']} for target "
                f"{format_message_id(row.target_id)}"
            )
        source_text = indexed_sources[locale][source_id]
        encoded_bytes = encode_canonical_text(
            source_text,
            preserve_legacy_sjis_space=(locale == "ja"),
        )
        try:
            encoded_bytes, _ = remap_fe8j_portrait_operands(
                encoded_bytes,
                target_id=row.target_id,
                portrait_map=portrait_map,
                source_name=(
                    f"{locale} indexed {source['id']} for "
                    f"{format_message_id(row.target_id)}"
                ),
            )
        except ControlStreamError as error:
            raise GameCatalogError(str(error)) from error
        return EntryPayloadMeta(
            target_id=row.target_id,
            mapping_source_kind=row.source_kind,
            mapping_source=source,
            locale_provider_kind="indexed",
            control_domain=CONTROL_DOMAIN_FE8J,
            source_text=source_text,
            encoded_bytes=encoded_bytes,
            fallback_kind=FALLBACK_KIND_NONE,
            fallback_reason=None,
            note=None,
        )

    if row.source_kind == "raw":
        if locale == "zh-Hans":
            import_id = source["import_id"]
            if import_id not in raw_records:
                raise GameCatalogError(
                    f"{locale}: missing raw import {import_id!r} for target "
                    f"{format_message_id(row.target_id)}"
                )
            source_text = raw_records[import_id]
            encoded_bytes = encode_canonical_text(source_text)
            try:
                encoded_bytes, _ = remap_fe8j_portrait_operands(
                    encoded_bytes,
                    target_id=row.target_id,
                    portrait_map=portrait_map,
                    source_name=(
                        f"{locale} raw {import_id!r} for "
                        f"{format_message_id(row.target_id)}"
                    ),
                )
            except ControlStreamError as error:
                raise GameCatalogError(str(error)) from error
            return EntryPayloadMeta(
                target_id=row.target_id,
                mapping_source_kind=row.source_kind,
                mapping_source=source,
                locale_provider_kind="raw",
                control_domain=CONTROL_DOMAIN_FE8J,
                source_text=source_text,
                encoded_bytes=encoded_bytes,
                fallback_kind=FALLBACK_KIND_NONE,
                fallback_reason=None,
                note=None,
            )
        regional_sources = source.get("regional_sources", {})
        ja_source = regional_sources.get("ja", {}) if isinstance(regional_sources, dict) else {}
        ja_kind = ja_source.get("kind") if isinstance(ja_source, dict) else None
        try:
            source_text = resolve_ja_raw_text(
                target_id=row.target_id,
                ja_source=ja_source,
                providers=ja_raw_records,
            )
        except RawProviderError as error:
            raise GameCatalogError(str(error)) from error
        encoded_bytes = encode_canonical_text(
            source_text,
            preserve_legacy_sjis_space=True,
        )
        try:
            encoded_bytes, _ = remap_fe8j_portrait_operands(
                encoded_bytes,
                target_id=row.target_id,
                portrait_map=portrait_map,
                source_name=(
                    f"{locale} raw provider for "
                    f"{format_message_id(row.target_id)}"
                ),
            )
        except ControlStreamError as error:
            raise GameCatalogError(str(error)) from error
        return EntryPayloadMeta(
            target_id=row.target_id,
            mapping_source_kind=row.source_kind,
            mapping_source=source,
            locale_provider_kind="raw",
            control_domain=CONTROL_DOMAIN_FE8J,
            source_text=source_text,
            encoded_bytes=encoded_bytes,
            fallback_kind=FALLBACK_KIND_NONE,
            fallback_reason=None,
            note=None,
        )

    if row.source_kind == "authored":
        translation_key = source["translation_key"]
        locale_catalog = authored_records.get(locale)
        if locale_catalog is None or translation_key not in locale_catalog:
            raise GameCatalogError(
                f"{locale}: missing authored translation {translation_key!r} for target "
                f"{format_message_id(row.target_id)}"
            )
        source_text = locale_catalog[translation_key] + source.get(
            "control_suffix", ""
        )
        return EntryPayloadMeta(
            target_id=row.target_id,
            mapping_source_kind=row.source_kind,
            mapping_source=source,
            locale_provider_kind="authored",
            control_domain=CONTROL_DOMAIN_FE8U,
            source_text=source_text,
            encoded_bytes=encode_authored_text(
                source_text,
                english_definitions,
                source_name=(
                    f"{locale} authored {translation_key!r} for "
                    f"{format_message_id(row.target_id)}"
                ),
            ),
            fallback_kind=FALLBACK_KIND_NONE,
            fallback_reason=None,
            note=None,
        )

    raise GameCatalogError(f"unsupported mapping source kind {row.source_kind!r}")


def _build_locale_bundle(
    *,
    locale: str,
    mapping,
    indexed_sources: Mapping[str, Mapping[int, str]],
    raw_records: Mapping[str, str],
    ja_raw_records: Mapping[int, RawProvider],
    authored_records: Mapping[str, Mapping[str, str]],
    english_definitions: Mapping[str, Tuple[int, ...]],
    portrait_map,
    suffix_share: bool,
    build_huffman: bool = True,
) -> LocaleCatalogBundle:
    entries = tuple(
        _entry_for_locale(
            locale=locale,
            row=row,
            indexed_sources=indexed_sources,
            raw_records=raw_records,
            ja_raw_records=ja_raw_records,
            authored_records=authored_records,
            english_definitions=english_definitions,
            portrait_map=portrait_map,
        )
        for row in mapping.rows
    )
    messages = tuple(entry.encoded_bytes for entry in entries)
    if build_huffman:
        catalog = build_catalog(messages, suffix_share=suffix_share, bit_framed=True)
    else:
        for message in messages:
            if message is not None:
                _validate_message(message, bit_framed=True)
        catalog = None  # type: ignore[assignment]
    return LocaleCatalogBundle(locale=locale, entries=entries, catalog=catalog)


def _build_eu_locale_bundle(
    *,
    locale: str,
    mapping_rows: Sequence[Mapping[str, Any]],
    indexed_source: Mapping[int, str],
    authored_records: Mapping[str, str],
    english_entries: Sequence,
    suffix_share: bool,
    build_huffman: bool = True,
) -> LocaleCatalogBundle:
    entries = []
    for target_id, row in enumerate(mapping_rows):
        source = dict(row["source"])
        kind = source["kind"]
        if kind == "indexed":
            source_id = int(source["id"], 16)
            if source_id not in indexed_source:
                raise GameCatalogError(
                    f"{locale}: missing EU indexed source {source['id']} for "
                    f"{format_message_id(target_id)}"
                )
            source_text = indexed_source[source_id]
            encoded_bytes = encode_canonical_text(source_text)
            provider_kind = "indexed"
            note = None
        elif kind == "authored":
            key = source["key"]
            if key not in authored_records:
                raise GameCatalogError(
                    f"{locale}: missing EU authored target {key}"
                )
            source_text = authored_records[key]
            encoded_bytes = encode_canonical_text(source_text)
            provider_kind = "authored"
            note = "reviewed FE8U-target translation"
        elif kind == "concat":
            source_ids = tuple(int(value, 16) for value in source["ids"])
            try:
                parts = tuple(indexed_source[source_id] for source_id in source_ids)
            except KeyError as error:
                raise GameCatalogError(
                    f"{locale}: missing EU concat source 0x{error.args[0]:04X}"
                ) from error
            source_text = "".join(parts)
            encoded_parts = tuple(encode_canonical_text(part) for part in parts)
            encoded_bytes = (
                b"".join(part[:-1] for part in encoded_parts) + b"\0"
            )
            provider_kind = "indexed"
            note = "concatenated official FE8EU source messages"
        elif kind == "english_preserve":
            source_text = english_entries[target_id].source_text
            encoded_bytes = english_entries[target_id].encoded_bytes
            provider_kind = "authored"
            note = source["reason"]
        else:
            raise GameCatalogError(
                f"{locale}: unsupported EU source kind {kind!r}"
            )

        entries.append(
            EntryPayloadMeta(
                target_id=target_id,
                mapping_source_kind=f"eu_{kind}",
                mapping_source=source,
                locale_provider_kind=provider_kind,
                control_domain=CONTROL_DOMAIN_FE8U,
                source_text=source_text,
                encoded_bytes=encoded_bytes,
                fallback_kind=FALLBACK_KIND_NONE,
                fallback_reason=None,
                note=note,
            )
        )

    entries_tuple = tuple(entries)
    messages = tuple(entry.encoded_bytes for entry in entries_tuple)
    if build_huffman:
        catalog = build_catalog(
            messages, suffix_share=suffix_share, bit_framed=True
        )
    else:
        for message in messages:
            if message is not None:
                _validate_message(message, bit_framed=True)
        catalog = None  # type: ignore[assignment]
    return LocaleCatalogBundle(
        locale=locale,
        entries=entries_tuple,
        catalog=catalog,
    )


def _replacement_bounds(
    payloads: Sequence[bytes],
    targets: frozenset[int] | None,
    *,
    source_prefix: str,
    native_english: bool,
    expand_tact: bool,
) -> tuple[int | None, int | None, int | None]:
    """Return (max_decode_bytes_with_nul, max_insertion_bytes_with_nul, max_expanded_bytes_without_nul)."""
    if not targets:
        return None, None, None
    decode_max: int | None = None
    raw_max: int | None = None
    exp_max: int | None = None
    for tid in targets:
        if not (0 <= tid < len(payloads)):
            continue
        payload = payloads[tid]
        decode_len = len(payload)
        raw_len = (
            expanded_replacement_length(
                payload,
                source_name=f"{source_prefix} 0x{tid:04X}",
                native_english=True,
                expand_tact=False,
            )
            + 1
            if native_english
            else len(payload)
        )
        exp_len = expanded_replacement_length(
            payload,
            source_name=f"{source_prefix} 0x{tid:04X}",
            native_english=native_english,
            expand_tact=expand_tact,
        )
        decode_max = decode_len if decode_max is None else max(decode_max, decode_len)
        raw_max = raw_len if raw_max is None else max(raw_max, raw_len)
        exp_max = exp_len if exp_max is None else max(exp_max, exp_len)
    return decode_max, raw_max, exp_max


def _parse_item_article_kinds(
    raw: Mapping[Any, str] | None,
) -> dict[int, str]:
    if not raw:
        return {}
    result: dict[int, str] = {}
    for key, value in raw.items():
        tid = key if isinstance(key, int) else int(str(key), 0)
        result[tid] = value
    return result


def _article_kind_for_target(
    target_id: int,
    item_name_targets: frozenset[int] | None,
    item_article_kinds: Mapping[int, str] | None,
) -> str | None:
    if item_article_kinds and target_id in item_article_kinds:
        return item_article_kinds[target_id]
    if item_name_targets is not None and target_id in item_name_targets:
        return ITEM_ARTICLE_INDEFINITE
    return None


def _parse_dest_buffer_limits(
    raw: Mapping[Any, Any] | None,
) -> dict[int, tuple[int, str]]:
    if not raw:
        return {}
    result: dict[int, tuple[int, str]] = {}
    for key, value in raw.items():
        tid = key if isinstance(key, int) else int(str(key), 0)
        if isinstance(value, (list, tuple)) and len(value) == 2:
            result[tid] = (int(value[0]), str(value[1]))
        elif isinstance(value, dict) and "capacity_bytes" in value:
            result[tid] = (int(value["capacity_bytes"]), str(value.get("source", "<destination buffer>")))
        elif isinstance(value, int):
            result[tid] = (int(value), "<destination buffer>")
    return result


def _parse_dest_buffer_limit_entries(
    raw: Mapping[Any, Any] | None,
) -> dict[int, tuple[tuple[int, str, frozenset[str]], ...]]:
    if not raw:
        return {}
    result: dict[int, tuple[tuple[int, str, frozenset[str]], ...]] = {}
    for key, entries in raw.items():
        tid = key if isinstance(key, int) else int(str(key), 0)
        parsed: list[tuple[int, str, frozenset[str]]] = []
        for item in entries or ():
            if isinstance(item, dict) and "capacity_bytes" in item:
                parsed.append((
                    int(item["capacity_bytes"]),
                    str(item.get("source", "<destination buffer>")),
                    frozenset(str(loc) for loc in item.get("excluded_locales", ())),
                ))
        if parsed:
            result[tid] = tuple(parsed)
    return result


def _dest_buffer_limit_for_target(
    target_id: int,
    locale: str,
    dest_buffer_limits: Mapping[int, tuple[int, str]] | None,
    dest_buffer_limit_entries: Mapping[int, Sequence[tuple[int, str, frozenset[str]]]] | None,
) -> tuple[int, str] | None:
    if dest_buffer_limit_entries and target_id in dest_buffer_limit_entries:
        applicable = [
            (cap, src)
            for cap, src, excl in dest_buffer_limit_entries[target_id]
            if locale not in excl
        ]
        if not applicable:
            return None
        return min(applicable, key=lambda pair: (pair[0], pair[1]))
    if dest_buffer_limits and target_id in dest_buffer_limits:
        return dest_buffer_limits[target_id]
    return None


def _validate_final_catalog_payloads(
    *,
    locale_bundles: Sequence[LocaleCatalogBundle],
    english_entries,
    portrait_map,
    font_root_path: Path = Path("."),
    font_metrics: SelectedFontMetrics | None = None,
    max_storage_bytes: int | None = None,
    character_name_targets: frozenset[int] | None = None,
    item_name_targets: frozenset[int] | None = None,
    item_article_kinds: Mapping[int, str] | None = None,
    special_transform_targets: frozenset[int] | None = None,
    unconditional_special_transform_targets: frozenset[int] | None = None,
    conditional_special_transform_targets: frozenset[int] | None = None,
    tact_transform_targets: frozenset[int] | None = None,
    dest_buffer_limits: Mapping[int, tuple[int, str]] | None = None,
    dest_buffer_limit_entries: Mapping[int, Sequence[tuple[int, str, frozenset[str]]]] | None = None,
) -> Dict[str, int]:
    totals = Counter()
    max_talk_line_width = 0
    storage_limit = (
        max_storage_bytes
        if max_storage_bytes is not None
        else max(
            TARGET_STORAGE_BYTES,
            *(len(entry.encoded_bytes) for entry in english_entries),
            *(
                len(entry.encoded_bytes)
                for bundle in locale_bundles
                for entry in bundle.entries
                if entry.encoded_bytes is not None
            ),
        )
    )
    en_payloads = tuple(entry.encoded_bytes for entry in english_entries)
    try:
        en_char_decode, en_char_raw, en_char_max = _replacement_bounds(
            en_payloads,
            character_name_targets,
            source_prefix="English target",
            native_english=False,
            expand_tact=True,
        )
        en_item_decode, en_item_raw, en_item_max = _replacement_bounds(
            en_payloads,
            item_name_targets,
            source_prefix="English target",
            native_english=False,
            expand_tact=True,
        )
        for entry in english_entries:
            validate_final_payload_storage(
                entry.encoded_bytes,
                source_name=f"English target 0x{entry.target_id:04X}",
                max_storage_bytes=storage_limit,
                dest_buffer_limit=_dest_buffer_limit_for_target(
                    entry.target_id,
                    "en",
                    dest_buffer_limits,
                    dest_buffer_limit_entries,
                ),
                english_native_buffers=False,
                native_english=False,
                strict_opcodes=True,
                force_tact_transform=(
                    (
                        item_name_targets is not None
                        and entry.target_id in item_name_targets
                    )
                    or (
                        tact_transform_targets is not None
                        and entry.target_id in tact_transform_targets
                    )
                ),
                force_special_transform=(
                    special_transform_targets is not None
                    and entry.target_id in special_transform_targets
                ),
                unconditional_special_transform=(
                    unconditional_special_transform_targets is not None
                    and entry.target_id in unconditional_special_transform_targets
                ),
                conditional_special_transform=(
                    conditional_special_transform_targets is not None
                    and entry.target_id in conditional_special_transform_targets
                ),
                item_article_kind=_article_kind_for_target(
                    entry.target_id, item_name_targets, item_article_kinds,
                ),
                char_substitution_max_bytes=en_char_max,
                item_substitution_max_bytes=en_item_max,
                char_raw_max_bytes=en_char_raw,
                item_raw_max_bytes=en_item_raw,
                char_decode_max_bytes=en_char_decode,
                item_decode_max_bytes=en_item_decode,
            )
            validate_english_control_stream(
                entry.encoded_bytes,
                target_id=entry.target_id,
                portrait_map=portrait_map,
                native_english=False,
            )
    except ControlStreamError as error:
        raise GameCatalogError(str(error)) from error
    for bundle in locale_bundles:
        try:
            talk_metrics = load_talk_font_metrics(
                bundle.locale, repo_root=font_root_path, font_metrics=font_metrics,
            )
        except ControlStreamError as error:
            raise GameCatalogError(str(error)) from error
        loc_payloads = tuple(
            entry.encoded_bytes if entry.encoded_bytes is not None else english_entries[entry.target_id].encoded_bytes
            for entry in bundle.entries
        )
        try:
            loc_char_decode, loc_char_raw, loc_char_max = _replacement_bounds(
                loc_payloads,
                character_name_targets,
                source_prefix=f"{bundle.locale} target",
                native_english=False,
                expand_tact=True,
            )
            loc_item_decode, loc_item_raw, loc_item_max = _replacement_bounds(
                loc_payloads,
                item_name_targets,
                source_prefix=f"{bundle.locale} target",
                native_english=False,
                expand_tact=True,
            )
        except ControlStreamError as error:
            raise GameCatalogError(str(error)) from error
        for entry in bundle.entries:
            loc_dest_limit = _dest_buffer_limit_for_target(
                entry.target_id,
                bundle.locale,
                dest_buffer_limits,
                dest_buffer_limit_entries,
            )
            is_fallback = entry.encoded_bytes is None
            effective_payload = (
                english_entries[entry.target_id].encoded_bytes
                if is_fallback
                else entry.encoded_bytes
            )
            source_name = (
                f"{bundle.locale} fallback target 0x{entry.target_id:04X}"
                if is_fallback
                else f"{bundle.locale} target 0x{entry.target_id:04X}"
            )
            try:
                validate_final_payload_storage(
                    effective_payload,
                    source_name=source_name,
                    max_storage_bytes=storage_limit,
                    dest_buffer_limit=loc_dest_limit,
                    english_native_buffers=False,
                    native_english=False,
                    strict_opcodes=True,
                    force_tact_transform=(
                        (
                            item_name_targets is not None
                            and entry.target_id in item_name_targets
                        )
                        or (
                            tact_transform_targets is not None
                            and entry.target_id in tact_transform_targets
                        )
                    ),
                    force_special_transform=(
                        special_transform_targets is not None
                        and entry.target_id in special_transform_targets
                    ),
                    unconditional_special_transform=(
                        unconditional_special_transform_targets is not None
                        and entry.target_id in unconditional_special_transform_targets
                    ),
                    conditional_special_transform=(
                        conditional_special_transform_targets is not None
                        and entry.target_id in conditional_special_transform_targets
                    ),
                    item_article_kind=(
                        _article_kind_for_target(
                            entry.target_id, item_name_targets, item_article_kinds,
                        )
                        if (is_fallback or entry.fallback_kind != FALLBACK_KIND_NONE)
                        else None
                    ),
                    char_substitution_max_bytes=loc_char_max,
                    item_substitution_max_bytes=loc_item_max,
                    char_raw_max_bytes=loc_char_raw,
                    item_raw_max_bytes=loc_item_raw,
                    char_decode_max_bytes=loc_char_decode,
                    item_decode_max_bytes=loc_item_decode,
                )
            except ControlStreamError as error:
                raise GameCatalogError(str(error)) from error
            if is_fallback:
                continue
            assert entry.control_domain is not None
            try:
                stats = validate_final_payload(
                    entry.encoded_bytes,
                    english_payload=english_entries[entry.target_id].encoded_bytes,
                    target_id=entry.target_id,
                    locale=bundle.locale,
                    control_domain=entry.control_domain,
                    portrait_map=portrait_map,
                    talk_metrics=talk_metrics,
                )
            except ControlStreamError as error:
                raise GameCatalogError(str(error)) from error
            totals.update(stats)
            max_talk_line_width = max(
                max_talk_line_width,
                stats["max_talk_line_width"],
            )
    return {
        "fe8u_mouth_topology_validated_payload_count": totals[
            "fe8u_mouth_topology_validated_payload_count"
        ],
        "max_talk_line_width": max_talk_line_width,
        "mouth_balance_validated_payload_count": totals[
            "mouth_balance_validated_payload_count"
        ],
        "talk_line_count": totals["talk_line_count"],
        "talk_payload_count": totals["talk_payload_count"],
    }


def _entry_report(meta: EntryPayloadMeta, entry) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "target_id": format_message_id(meta.target_id),
        "present": meta.present,
        "mapping_source_kind": meta.mapping_source_kind,
        "mapping_source": meta.mapping_source,
        "provider_kind": meta.locale_provider_kind,
        "control_domain": meta.control_domain,
        "fallback_to_english": not meta.present,
        "fallback_kind": meta.fallback_kind,
        "fallback_reason": meta.fallback_reason,
        "pointer_offset": entry.pointer_offset,
        "compressed_size": entry.compressed_size,
        "bit_length": entry.bit_length,
        "max_decoded_bytes": entry.decoded_size,
        "shared_from": entry.shared_from,
        "decoded_sha256": entry.decoded_sha256,
    }
    if meta.note is not None:
        payload["note"] = meta.note
    return payload


def _entry_table_hash(entries: Sequence[Dict[str, Any]]) -> str:
    return _sha256_bytes(
        json.dumps(entries, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
    )


def _locale_report(bundle: LocaleCatalogBundle, *, suffix_share: bool) -> Dict[str, Any]:
    entry_reports = [
        _entry_report(meta, entry)
        for meta, entry in zip(bundle.entries, bundle.catalog.entries)
    ]
    provider_counts = Counter(
        meta.locale_provider_kind
        for meta in bundle.entries
        if meta.locale_provider_kind is not None
    )
    control_domain_counts = Counter(
        meta.control_domain
        for meta in bundle.entries
        if meta.control_domain is not None
    )
    explicit_fallback_count = sum(
        1 for meta in bundle.entries if meta.fallback_kind == FALLBACK_KIND_EXPLICIT_ENGLISH
    )
    provider_unavailable_count = sum(
        1 for meta in bundle.entries if meta.fallback_kind == FALLBACK_KIND_PROVIDER_UNAVAILABLE
    )
    requirement_bytes = bundle.catalog.budget.max_decoded_bytes
    return {
        "codec_schema": CODEC_SCHEMA,
        "entry_count": len(bundle.entries),
        "present_count": sum(1 for meta in bundle.entries if meta.present),
        "absent_count": sum(1 for meta in bundle.entries if not meta.present),
        "explicit_fallback_count": explicit_fallback_count,
        "provider_unavailable_count": provider_unavailable_count,
        "provider_counts": {kind: provider_counts.get(kind, 0) for kind in PRESENT_PROVIDER_KINDS},
        "control_domain_counts": {
            domain: control_domain_counts.get(domain, 0)
            for domain in (CONTROL_DOMAIN_FE8J, CONTROL_DOMAIN_FE8U)
        },
        "storage": {
            "target_bytes": TARGET_STORAGE_BYTES,
            "required_bytes": requirement_bytes,
            "assertion_bytes": max(TARGET_STORAGE_BYTES, requirement_bytes),
            "target_fits": requirement_bytes <= TARGET_STORAGE_BYTES,
        },
        "hashes": {
            "source_framed_sha256": bundle.catalog.budget.source_sha256,
            "round_trip_framed_sha256": bundle.catalog.budget.round_trip_sha256,
            "compressed_blob_sha256": bundle.catalog.budget.compressed_sha256,
            "node_table_sha256": bundle.catalog.budget.node_table_sha256,
            "entry_table_sha256": _entry_table_hash(entry_reports),
        },
        "huffman": {
            "root_index": bundle.catalog.root_index,
            "node_count": len(bundle.catalog.nodes),
            "nodes": list(bundle.catalog.nodes),
            "compressed_blob_hex": bundle.catalog.compressed_blob.hex(),
            "compressed_bytes": len(bundle.catalog.compressed_blob),
            "suffix_share": suffix_share,
        },
        "budget": bundle.catalog.budget.to_dict(),
        "entries": entry_reports,
    }


def _english_report(
    bundle: EnglishCatalogBundle, *, suffix_share: bool
) -> Dict[str, Any]:
    entry_reports = []
    for meta, entry in zip(bundle.entries, bundle.catalog.entries):
        entry_reports.append(
            {
                "target_id": format_message_id(meta.target_id),
                "definition": meta.definition,
                "present": True,
                "pointer_offset": entry.pointer_offset,
                "compressed_size": entry.compressed_size,
                "bit_length": entry.bit_length,
                "max_decoded_bytes": entry.decoded_size,
                "shared_from": entry.shared_from,
                "decoded_sha256": entry.decoded_sha256,
            }
        )
    requirement_bytes = bundle.catalog.budget.max_decoded_bytes
    return {
        "codec_schema": CODEC_SCHEMA,
        "entry_count": len(bundle.entries),
        "present_count": len(bundle.entries),
        "absent_count": 0,
        "storage": {
            "target_bytes": TARGET_STORAGE_BYTES,
            "required_bytes": requirement_bytes,
            "assertion_bytes": max(TARGET_STORAGE_BYTES, requirement_bytes),
            "target_fits": requirement_bytes <= TARGET_STORAGE_BYTES,
        },
        "hashes": {
            "source_framed_sha256": bundle.catalog.budget.source_sha256,
            "round_trip_framed_sha256": bundle.catalog.budget.round_trip_sha256,
            "compressed_blob_sha256": bundle.catalog.budget.compressed_sha256,
            "node_table_sha256": bundle.catalog.budget.node_table_sha256,
            "entry_table_sha256": _entry_table_hash(entry_reports),
        },
        "huffman": {
            "root_index": bundle.catalog.root_index,
            "node_count": len(bundle.catalog.nodes),
            "nodes": list(bundle.catalog.nodes),
            "compressed_blob_hex": bundle.catalog.compressed_blob.hex(),
            "compressed_bytes": len(bundle.catalog.compressed_blob),
            "suffix_share": suffix_share,
        },
        "budget": bundle.catalog.budget.to_dict(),
        "entries": entry_reports,
    }


def _build_report(
    *,
    english_report,
    mapping_source_counts,
    target_count,
    mapping,
    locale_reports,
    suffix_share: bool,
    width_validation: Mapping[str, Any] | None = None,
) -> Dict[str, Any]:
    report = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "kind": REPORT_KIND,
        "codec_schema": CODEC_SCHEMA,
        "suffix_share": suffix_share,
        "target_count": target_count,
        "mapping_authority": mapping.authority,
        "mapping_authoritative": mapping.authoritative,
        "mapping_source_counts": {
            **{kind: mapping_source_counts.get(kind, 0) for kind in SOURCE_KINDS},
            "unresolved": 0,
        },
        "storage_target_bytes": TARGET_STORAGE_BYTES,
        "enabled_locales": list(locale_reports),
        "compiled_locales": ["en", *locale_reports],
        "shared_english": english_report,
        "locales": locale_reports,
    }
    if width_validation is not None:
        report["width_validation"] = width_validation
    return report


def _build_budget(
    *,
    mapping_source_counts,
    english_bundle: EnglishCatalogBundle,
    locale_bundles: Sequence[LocaleCatalogBundle],
) -> Dict[str, Any]:
    locale_budget = {}
    english_node_bytes = len(english_bundle.catalog.nodes) * 4
    english_compressed_bytes = len(english_bundle.catalog.compressed_blob)
    english_entry_bytes = len(english_bundle.entries) * ENTRY_STRUCT_SIZE_BYTES
    english_estimated_bytes = (
        english_node_bytes
        + english_compressed_bytes
        + english_entry_bytes
        + LOCALE_CATALOG_STRUCT_SIZE_BYTES
    )
    total_node_bytes = english_node_bytes
    total_compressed_bytes = english_compressed_bytes
    total_entry_bytes = english_entry_bytes
    total_present = len(english_bundle.entries)
    total_absent = 0
    for bundle in locale_bundles:
        explicit_fallback_count = sum(
            1 for meta in bundle.entries if meta.fallback_kind == FALLBACK_KIND_EXPLICIT_ENGLISH
        )
        provider_unavailable_count = sum(
            1 for meta in bundle.entries if meta.fallback_kind == FALLBACK_KIND_PROVIDER_UNAVAILABLE
        )
        present_count = sum(1 for meta in bundle.entries if meta.present)
        absent_count = len(bundle.entries) - present_count
        node_bytes = len(bundle.catalog.nodes) * 4
        compressed_bytes = len(bundle.catalog.compressed_blob)
        entry_bytes = len(bundle.entries) * ENTRY_STRUCT_SIZE_BYTES
        estimated_bytes = (
            node_bytes
            + compressed_bytes
            + entry_bytes
            + LOCALE_CATALOG_STRUCT_SIZE_BYTES
        )
        requirement_bytes = bundle.catalog.budget.max_decoded_bytes
        total_node_bytes += node_bytes
        total_compressed_bytes += compressed_bytes
        total_entry_bytes += entry_bytes
        total_present += present_count
        total_absent += absent_count
        locale_budget[bundle.locale] = {
            "present_count": present_count,
            "absent_count": absent_count,
            "explicit_fallback_count": explicit_fallback_count,
            "provider_unavailable_count": provider_unavailable_count,
            "provider_counts": {
                kind: sum(1 for meta in bundle.entries if meta.locale_provider_kind == kind)
                for kind in PRESENT_PROVIDER_KINDS
            },
            "max_decoded_bytes": requirement_bytes,
            "storage_target_bytes": TARGET_STORAGE_BYTES,
            "storage_assertion_bytes": max(TARGET_STORAGE_BYTES, requirement_bytes),
            "storage_target_fits": requirement_bytes <= TARGET_STORAGE_BYTES,
            "node_bytes": node_bytes,
            "compressed_bytes": compressed_bytes,
            "entry_bytes": entry_bytes,
            "locale_catalog_struct_bytes": LOCALE_CATALOG_STRUCT_SIZE_BYTES,
            "estimated_total_c_bytes": estimated_bytes,
            "codec_budget": bundle.catalog.budget.to_dict(),
        }
    return {
        "schema_version": BUDGET_SCHEMA_VERSION,
        "kind": BUDGET_KIND,
        "storage_target_bytes": TARGET_STORAGE_BYTES,
        "enabled_locales": [bundle.locale for bundle in locale_bundles],
        "compiled_locales": ["en", *[bundle.locale for bundle in locale_bundles]],
        "mapping_source_counts": {
            **{kind: mapping_source_counts.get(kind, 0) for kind in SOURCE_KINDS},
            "unresolved": 0,
        },
        "shared_english": {
            "present_count": len(english_bundle.entries),
            "absent_count": 0,
            "max_decoded_bytes": english_bundle.catalog.budget.max_decoded_bytes,
            "storage_target_bytes": TARGET_STORAGE_BYTES,
            "storage_assertion_bytes": max(
                TARGET_STORAGE_BYTES,
                english_bundle.catalog.budget.max_decoded_bytes,
            ),
            "storage_target_fits": (
                english_bundle.catalog.budget.max_decoded_bytes
                <= TARGET_STORAGE_BYTES
            ),
            "node_bytes": english_node_bytes,
            "compressed_bytes": english_compressed_bytes,
            "entry_bytes": english_entry_bytes,
            "catalog_struct_bytes": LOCALE_CATALOG_STRUCT_SIZE_BYTES,
            "estimated_total_c_bytes": english_estimated_bytes,
            "codec_budget": english_bundle.catalog.budget.to_dict(),
        },
        "locales": locale_budget,
        "totals": {
            "present_count": total_present,
            "absent_count": total_absent,
            "node_bytes": total_node_bytes,
            "compressed_bytes": total_compressed_bytes,
            "entry_bytes": total_entry_bytes,
            "locale_catalog_struct_bytes": len(locale_bundles) * LOCALE_CATALOG_STRUCT_SIZE_BYTES,
            "shared_english_catalog_struct_bytes": LOCALE_CATALOG_STRUCT_SIZE_BYTES,
            "locale_pointer_array_bytes": LOCALE_POINTER_ARRAY_BYTES,
            "runtime_scalar_bytes": 4 * (len(locale_bundles) + 1),
            "shared_english_bytes": english_estimated_bytes,
            "estimated_total_c_bytes": (
                total_node_bytes
                + total_compressed_bytes
                + total_entry_bytes
                + (len(locale_bundles) + 1) * LOCALE_CATALOG_STRUCT_SIZE_BYTES
                + LOCALE_POINTER_ARRAY_BYTES
                + 4 * (len(locale_bundles) + 1)
            ),
        },
    }


def _resolve_description_target_ids(
    repo_root: Path,
    *,
    target_count: int,
    schema_inputs: SchemaInputs | None = None,
    compiled_description_targets: frozenset[int] | None = None,
) -> frozenset[int] | None:
    """Return the complete union of inherited and replaced description IDs."""
    if schema_inputs is None and compiled_description_targets is None:
        return None
    found: set[int] = set()
    if compiled_description_targets is not None:
        found.update(tid for tid in compiled_description_targets if 0 <= tid < target_count)
    if schema_inputs is not None:
        # Always include BOTH overridden and inherited tables so overriding one
        # table (e.g. characters) never drops inherited classes/items descriptions.
        table_to_c = {
            "characters": "src/data_characters.c",
            "classes": "src/data_classes.c",
            "items": "src/data_items.c",
        }
        for table, default_c in table_to_c.items():
            if table in schema_inputs.sources:
                schema = schema_inputs.resolve(table)
                source = Path(schema_inputs.source(schema))
                if not source.is_absolute():
                    source = repo_root / source
                try:
                    records = schema.load_records(str(source))
                except GeneratedDataError as error:
                    raise GameCatalogError(str(error)) from error
                for record in records:
                    for is_desc, value in (
                        (True, record.desc_text_id),
                        (False, getattr(record, "use_desc_text_id", 0)),
                    ):
                        if value or (table in ("items", "classes") and is_desc and value == 0):
                            if value >= target_count:
                                raise GameCatalogError(
                                    f"{table}: selected description ID 0x{value:04X} "
                                    "is outside the active set"
                                )
                            found.add(value)
            elif compiled_description_targets is None:
                c_path = repo_root / default_c
                if c_path.is_file():
                    source_text = c_path.read_text(encoding="utf-8")
                    found.update(
                        int(value, 0)
                        for value in re.findall(
                            r"\.(?:descTextId|useDescTextId)\s*=\s*(0x[0-9A-Fa-f]+|\d+)",
                            source_text,
                        )
                        if int(value, 0) < target_count
                    )
    return frozenset(found)


def _merge_schema_item_helpbox_max_lines(
    repo_root: Path,
    *,
    target_count: int,
    schema_inputs: SchemaInputs | None,
    compiled_helpbox_max_lines: Mapping[int, int] | None,
) -> Dict[int, int] | None:
    """Merge schema-sourced item HelpBox description row limits with compiled observations."""
    if schema_inputs is None or "items" not in schema_inputs.sources:
        return (
            dict(compiled_helpbox_max_lines)
            if compiled_helpbox_max_lines is not None
            else None
        )
    schema_items = schema_inputs.resolve("items")
    item_src = Path(schema_inputs.source(schema_items))
    if not item_src.is_absolute():
        item_src = repo_root / item_src
    try:
        item_records = schema_items.load_records(str(item_src))
    except GeneratedDataError as error:
        raise GameCatalogError(str(error)) from error
    hb_merged = dict(compiled_helpbox_max_lines or {})
    for rec in item_records:
        did = rec.desc_text_id
        if not (0 <= did < target_count):
            continue
        raw_attrs = getattr(rec, "attributes", ())
        if isinstance(raw_attrs, int) and not isinstance(raw_attrs, bool):
            cap = _helpbox_rows_for_item_attributes(raw_attrs)
        else:
            aset = set(raw_attrs or ())
            if "IA_LOCK_3" in aset:
                cap = 3
            elif "IA_WEAPON" in aset:
                cap = 1
            elif "IA_STAFF" in aset:
                cap = 2
            else:
                cap = 3
        prev = hb_merged.get(did)
        hb_merged[did] = cap if prev is None else min(prev, cap)
    return hb_merged


def _canonical_json_sha256(obj: Any) -> str:
    return _sha256_bytes(
        json.dumps(
            obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    )


def validate_cjk_atlas_report_consistency(repo_root: Path) -> Dict[str, Any]:
    """Verify JA/ZH System & Talk atlases agree across disk, manifest, and dependent metrics."""
    root = Path(repo_root)
    manifest_path = root / "graphics/fonts/cjk/manifest.json"
    fixed_path = root / "texts/locales/mapping/fixed_width_label_metrics.json"
    ending_path = root / "texts/locales/mapping/ending_layout_metrics.json"
    final_path = root / "texts/locales/mapping/final_mapping_report.json"

    for required_path in (manifest_path, fixed_path, ending_path, final_path):
        if not required_path.is_file():
            raise GameCatalogError(
                f"{required_path}: missing required CJK atlas/mapping report"
            )

    manifest = _load_json(manifest_path)
    assets = manifest.get("assets")
    if not isinstance(assets, dict):
        raise GameCatalogError(f"{manifest_path}: missing assets dictionary")

    observed: Dict[str, Dict[str, str]] = {}
    for locale in CJK_LOCALE_IDS:
        for style in ("system", "talk"):
            key = f"{locale}.{style}"
            asset = assets.get(key)
            if not isinstance(asset, dict):
                raise GameCatalogError(f"{manifest_path}: missing atlas record {key}")
            style_hashes: Dict[str, str] = {}
            for part in ("codepoints", "widths", "bitmap"):
                entry = asset.get(part)
                if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                    raise GameCatalogError(f"{manifest_path}: {key}.{part} is invalid")
                file_path = root / entry["path"]
                if not file_path.is_file():
                    raise GameCatalogError(f"{manifest_path}: missing atlas file {file_path}")
                disk_sha = _sha256_bytes(file_path.read_bytes())
                if disk_sha != entry.get("sha256"):
                    raise GameCatalogError(
                        f"{manifest_path}: {key}.{part} SHA-256 {entry.get('sha256')} "
                        f"disagrees with on-disk {file_path} ({disk_sha})"
                    )
                style_hashes[part] = disk_sha
            observed[key] = style_hashes

    fixed_report = _load_json(fixed_path)
    ending_report = _load_json(ending_path)
    for report_path, report in ((fixed_path, fixed_report), (ending_path, ending_report)):
        font_inputs = report.get("font_inputs")
        if not isinstance(font_inputs, dict):
            raise GameCatalogError(f"{report_path}: missing font_inputs")
        for locale in CJK_LOCALE_IDS:
            entry = font_inputs.get(locale)
            if not isinstance(entry, dict):
                raise GameCatalogError(f"{report_path}: missing {locale} font_inputs")
            expected = observed[f"{locale}.system"]
            if (
                entry.get("codepoints_sha256") != expected["codepoints"]
                or entry.get("widths_sha256") != expected["widths"]
            ):
                raise GameCatalogError(
                    f"{report_path}: stale {locale}.system atlas identity "
                    f"(expected codepoints={expected['codepoints'][:12]}, "
                    f"widths={expected['widths'][:12]})"
                )

    final_report = _load_json(final_path)
    inputs = final_report.get("inputs")
    if not isinstance(inputs, dict):
        raise GameCatalogError(f"{final_path}: missing inputs digest block")
    fixed_sha = _canonical_json_sha256(fixed_report)
    ending_sha = _canonical_json_sha256(ending_report)
    if inputs.get("fixed_width_label_metrics_sha256") != fixed_sha:
        raise GameCatalogError(
            f"{final_path}: fixed_width_label_metrics_sha256 "
            f"{inputs.get('fixed_width_label_metrics_sha256')!r} disagrees with "
            f"{fixed_path} ({fixed_sha})"
        )
    if inputs.get("ending_layout_metrics_sha256") != ending_sha:
        raise GameCatalogError(
            f"{final_path}: ending_layout_metrics_sha256 "
            f"{inputs.get('ending_layout_metrics_sha256')!r} disagrees with "
            f"{ending_path} ({ending_sha})"
        )

    return observed


def compose_game_catalog(
    *,
    english_texts_path: Path = DEFAULT_ENGLISH_TEXTS_PATH,
    english_definitions_path: Path = DEFAULT_ENGLISH_DEFINITIONS_PATH,
    ja_indexed_path: Path = DEFAULT_JA_INDEXED_PATH,
    ja_raw_path: Path = DEFAULT_JA_RAW_PATH,
    zh_indexed_path: Path = DEFAULT_ZH_INDEXED_PATH,
    zh_raw_path: Path = DEFAULT_ZH_RAW_PATH,
    mapping_path: Path = DEFAULT_MAPPING_PATH,
    eu_mapping_path: Path = DEFAULT_EU_MAPPING_PATH,
    eu_indexed_paths: Optional[Mapping[str, Path]] = None,
    eu_authored_paths: Optional[Mapping[str, Path]] = None,
    target_header_path: Path = DEFAULT_TARGET_HEADER_PATH,
    authored_paths: Optional[Mapping[str, Path]] = None,
    engine_root_path: Path | None = None,
    portrait_map_path: Path = DEFAULT_PORTRAIT_MAP_PATH,
    portrait_root_path: Path = Path("."),
    enabled_locales: Sequence[str] = CJK_LOCALE_IDS,
    suffix_share: bool = True,
    ja_raw_expected_repository: str | None = PINNED_SOURCE_REPOSITORY,
    ja_raw_expected_revision: str | None = PINNED_SOURCE_REVISION,
    _build_locale_huffman: bool = True,
) -> ComposedGameCatalog:
    """Compose selected English and enabled locale bundles before font/width qualification."""
    repo_root = (
        Path(engine_root_path).resolve()
        if engine_root_path is not None else Path(__file__).resolve().parents[3]
    )
    enabled_locales = _normalize_enabled_locales(enabled_locales)
    target_count = len(load_fe8u_target_ids(target_header_path))
    english_entries = load_english_source_entries(
        english_texts_path,
        english_definitions_path,
        target_count=target_count,
    )
    validate_english_source_header(english_entries, target_header_path)
    message_ids = {
        entry.definition or f"MSG_{entry.target_id:03X}": entry.target_id
        for entry in english_entries
    }
    english_definitions = load_english_definitions(english_definitions_path)
    english_bundle = EnglishCatalogBundle(
        locale="en",
        entries=english_entries,
        catalog=build_catalog(
            tuple(entry.encoded_bytes for entry in english_entries),
            suffix_share=suffix_share,
            bit_framed=True,
        ),
    )
    mapping = _load_mapping(mapping_path, target_count=target_count, repo_root=repo_root)
    eu_enabled_locales = tuple(
        locale for locale in enabled_locales if locale in EU_LOCALE_IDS
    )
    eu_mapping_rows = (
        _load_eu_mapping(eu_mapping_path, target_count=target_count)
        if eu_enabled_locales
        else ()
    )
    try:
        portrait_map = load_portrait_operand_map(
            portrait_map_path, repo_root=portrait_root_path,
        )
    except ControlStreamError as error:
        raise GameCatalogError(str(error)) from error
    indexed_sources = {}
    if "ja" in enabled_locales:
        indexed_sources["ja"] = _load_indexed(ja_indexed_path)
    if "zh-Hans" in enabled_locales:
        indexed_sources["zh-Hans"] = _load_indexed(zh_indexed_path)
    if eu_indexed_paths is None:
        eu_indexed_paths = DEFAULT_EU_INDEXED_PATHS
    for locale in eu_enabled_locales:
        indexed_sources[locale] = _load_indexed(eu_indexed_paths[locale])
    raw_records = (
        _load_raw_records(zh_raw_path) if "zh-Hans" in enabled_locales else {}
    )
    ja_raw_records = (
        _load_ja_raw_records(
            ja_raw_path,
            expected_repository=ja_raw_expected_repository,
            expected_revision=ja_raw_expected_revision,
        )
        if "ja" in enabled_locales
        else {}
    )
    mapping_source_counts = _mapping_source_counts(mapping)
    if authored_paths is None and mapping_source_counts["authored"]:
        authored_paths = DEFAULT_AUTHORED_PATHS
    authored_records = _load_authored_catalogs(authored_paths, repo_root=repo_root)
    if eu_authored_paths is None:
        eu_authored_paths = DEFAULT_EU_AUTHORED_PATHS
    eu_authored_records = (
        _load_eu_authored_catalogs(eu_authored_paths)
        if eu_enabled_locales
        else {}
    )
    locale_bundles_list = []
    for locale in enabled_locales:
        if locale in EU_LOCALE_IDS:
            locale_bundles_list.append(
                _build_eu_locale_bundle(
                    locale=locale,
                    mapping_rows=eu_mapping_rows,
                    indexed_source=indexed_sources[locale],
                    authored_records=eu_authored_records[locale],
                    english_entries=english_entries,
                    suffix_share=suffix_share,
                    build_huffman=_build_locale_huffman,
                )
            )
        else:
            locale_bundles_list.append(
                _build_locale_bundle(
                    locale=locale,
                    mapping=mapping,
                    indexed_sources=indexed_sources,
                    raw_records=raw_records,
                    ja_raw_records=ja_raw_records,
                    authored_records=authored_records,
                    english_definitions=english_definitions,
                    portrait_map=portrait_map,
                    suffix_share=suffix_share,
                    build_huffman=_build_locale_huffman,
                )
            )
    return ComposedGameCatalog(
        target_count=target_count,
        mapping=mapping,
        english=english_bundle,
        locales=tuple(locale_bundles_list),
        message_ids=message_ids,
        portrait_map=portrait_map,
    )


def build_game_catalog(
    *,
    english_texts_path: Path = DEFAULT_ENGLISH_TEXTS_PATH,
    english_definitions_path: Path = DEFAULT_ENGLISH_DEFINITIONS_PATH,
    ja_indexed_path: Path = DEFAULT_JA_INDEXED_PATH,
    ja_raw_path: Path = DEFAULT_JA_RAW_PATH,
    zh_indexed_path: Path = DEFAULT_ZH_INDEXED_PATH,
    zh_raw_path: Path = DEFAULT_ZH_RAW_PATH,
    mapping_path: Path = DEFAULT_MAPPING_PATH,
    eu_mapping_path: Path = DEFAULT_EU_MAPPING_PATH,
    eu_indexed_paths: Optional[Mapping[str, Path]] = None,
    eu_authored_paths: Optional[Mapping[str, Path]] = None,
    target_header_path: Path = DEFAULT_TARGET_HEADER_PATH,
    authored_paths: Optional[Mapping[str, Path]] = None,
    fixed_width_aliases_path: Path = FIXED_WIDTH_ALIASES_PATH,
    width_registry_path: Path = DEFAULT_WIDTH_REGISTRY_PATH,
    engine_root_path: Path | None = None,
    event_root_path: Path = DEFAULT_EVENT_ROOT,
    portrait_map_path: Path = DEFAULT_PORTRAIT_MAP_PATH,
    portrait_root_path: Path = Path("."),
    font_root_path: Path = Path("."),
    font_metrics: SelectedFontMetrics | None = None,
    schema_inputs: SchemaInputs | None = None,
    compile_context_path: Path | None = None,
    observations_dir: Path | None = None,
    max_storage_bytes: int | None = None,
    enabled_locales: Sequence[str] = CJK_LOCALE_IDS,
    suffix_share: bool = True,
    ja_raw_expected_repository: str | None = PINNED_SOURCE_REPOSITORY,
    ja_raw_expected_revision: str | None = PINNED_SOURCE_REVISION,
) -> GameCatalogBuild:
    repo_root = (
        Path(engine_root_path).resolve()
        if engine_root_path is not None else Path(__file__).resolve().parents[3]
    )
    composition = compose_game_catalog(
        english_texts_path=english_texts_path,
        english_definitions_path=english_definitions_path,
        ja_indexed_path=ja_indexed_path,
        ja_raw_path=ja_raw_path,
        zh_indexed_path=zh_indexed_path,
        zh_raw_path=zh_raw_path,
        mapping_path=mapping_path,
        eu_mapping_path=eu_mapping_path,
        eu_indexed_paths=eu_indexed_paths,
        eu_authored_paths=eu_authored_paths,
        target_header_path=target_header_path,
        authored_paths=authored_paths,
        engine_root_path=repo_root,
        portrait_map_path=portrait_map_path,
        portrait_root_path=portrait_root_path,
        enabled_locales=enabled_locales,
        suffix_share=suffix_share,
        ja_raw_expected_repository=ja_raw_expected_repository,
        ja_raw_expected_revision=ja_raw_expected_revision,
        _build_locale_huffman=False,
    )
    if schema_inputs is not None:
        if (
            schema_inputs.message_header is not None
            and Path(schema_inputs.message_header).resolve()
            != Path(target_header_path).resolve()
        ):
            raise GameCatalogError("selected name context uses a different message header")
        schema_inputs = copy.copy(schema_inputs)
        schema_inputs.message_header = str(target_header_path)

    target_count = composition.target_count
    mapping = composition.mapping
    english_bundle = composition.english
    english_entries = english_bundle.entries
    locale_bundles = composition.locales
    enabled_locales = tuple(bundle.locale for bundle in locale_bundles)
    portrait_map = composition.portrait_map
    mapping_source_counts = _mapping_source_counts(mapping)

    compiled_models = None
    reference_validation = None
    renderer_observations: Dict[str, Any] | None = None
    if compile_context_path is not None:
        valid_portrait_ids = load_valid_portrait_ids(portrait_root_path)
        compiled_models, reference_validation, renderer_observations = (
            validate_compiled_references(
                compile_context_path,
                target_count=target_count,
                valid_portrait_ids=valid_portrait_ids,
                observations_dir=observations_dir,
                return_renderer_observations=True,
            )
        )

    alias_path = Path(fixed_width_aliases_path)
    if not alias_path.is_absolute():
        alias_path = repo_root / alias_path
    english_by_id = {entry.target_id: entry.encoded_bytes for entry in english_entries}
    label_payloads: Dict[str, Mapping[int, bytes]] = {
        "en": english_by_id,
        **{
            bundle.locale: {
                entry.target_id: entry.encoded_bytes
                for entry in bundle.entries
                if entry.encoded_bytes is not None
            }
            for bundle in locale_bundles
        },
    }
    standalone_surface_targets = (
        {surface: frozenset() for surface in FIXED_WIDTH_SURFACES}
        if renderer_observations is None and schema_inputs is None and target_count != 3414
        else None
    )
    try:
        fixed_width_metrics = build_fixed_width_label_metrics(
            repo_root,
            localized_payloads=label_payloads,
            aliases_path=alias_path,
            fallback_payloads=english_by_id,
            schema_inputs=schema_inputs,
            compiled_surface_targets=(
                renderer_observations["surface_targets"]
                if renderer_observations is not None
                else standalone_surface_targets
            ),
            compiled_surface_allocations=(
                renderer_observations.get("surface_allocations")
                if renderer_observations is not None
                else None
            ),
            font_metrics=font_metrics,
            native_english=False,
        )
        all_aliases = load_fixed_width_aliases(alias_path)
    except (FixedWidthLabelError, ControlStreamError) as error:
        raise GameCatalogError(str(error)) from error

    surface_target_ids = {
        surface: frozenset(
            int(target, 16)
            for target in contract["target_ids"]
            if int(target, 16) < target_count
        )
        for surface, contract in fixed_width_metrics["source_contract"].items()
    }
    fixed_label_ids = frozenset().union(*surface_target_ids.values())
    description_label_ids = _resolve_description_target_ids(
        repo_root,
        target_count=target_count,
        schema_inputs=schema_inputs,
        compiled_description_targets=(
            renderer_observations["description_targets"]
            if renderer_observations is not None
            else None
        ),
    )
    display_aliases: Mapping[str, Mapping[str, Mapping[int, str]]] = {
        locale: (
            {
                surface: {
                    tid: text
                    for tid, text in all_aliases[locale][surface].items()
                    if tid in surface_target_ids.get(surface, ())
                }
                for surface in all_aliases[locale]
            }
            if locale in CJK_LOCALE_IDS
            else {}
        )
        for locale in enabled_locales
    }

    unwrapped_locale_entries = {
        bundle.locale: bundle.entries for bundle in locale_bundles
    }
    registry_path = Path(width_registry_path)
    if not registry_path.is_absolute():
        registry_path = repo_root / registry_path
    try:
        width_registry = load_width_registry(registry_path)
        compiled_direct_system = (
            renderer_observations["direct_system"]
            if renderer_observations is not None
            else None
        )
        compiled_direct_system_widths = (
            renderer_observations.get("direct_system_widths")
            if renderer_observations is not None
            else None
        )
        compiled_direct_system_strlen_ids = (
            renderer_observations.get("direct_system_strlen_ids")
            if renderer_observations is not None
            else None
        )
        compiled_direct_ascii_constraints = (
            renderer_observations.get("direct_ascii_constraints")
            if renderer_observations is not None
            else None
        )
        compiled_direct_text_constraints = (
            renderer_observations.get("direct_text_constraints")
            if renderer_observations is not None
            else None
        )
        compiled_direct_talk = (
            renderer_observations["direct_talk"]
            if renderer_observations is not None
            else None
        )
        compiled_direct_talk_single_line = (
            renderer_observations.get("direct_talk_single_line")
            if renderer_observations is not None
            else None
        )
        compiled_direct_talk_single_line_widths = (
            renderer_observations.get("direct_talk_single_line_widths")
            if renderer_observations is not None
            else None
        )
        compiled_direct_box = (
            renderer_observations["direct_box"]
            if renderer_observations is not None
            else None
        )
        compiled_direct_box_max_rows = (
            renderer_observations.get("direct_box_max_rows")
            if renderer_observations is not None
            else None
        )
        compiled_direct_box_configs = (
            renderer_observations.get("direct_box_configs")
            if renderer_observations is not None
            else None
        )
        compiled_direct_box_profiles = (
            renderer_observations.get("direct_box_profiles")
            if renderer_observations is not None
            else None
        )
        compiled_direct_helpbox = (
            renderer_observations["direct_helpbox"]
            if renderer_observations is not None
            else None
        )
        compiled_direct_cg = (
            renderer_observations["direct_cg"]
            if renderer_observations is not None
            else None
        )
        compiled_direct_cg_widths = (
            renderer_observations["direct_cg_widths"]
            if renderer_observations is not None
            else None
        )
        compiled_direct_cg_box_widths = (
            renderer_observations.get("direct_cg_box_widths")
            if renderer_observations is not None
            else None
        )
        compiled_direct_cg_auto_size = (
            renderer_observations.get("direct_cg_auto_size")
            if renderer_observations is not None
            else None
        )
        compiled_direct_cg_auto_right_anchors = (
            renderer_observations.get("direct_cg_auto_right_anchors")
            if renderer_observations is not None
            else None
        )
        compiled_direct_cg_heights = (
            renderer_observations.get("direct_cg_heights")
            if renderer_observations is not None
            else None
        )
        compiled_direct_subtitle = (
            renderer_observations["direct_subtitle"]
            if renderer_observations is not None
            else None
        )
        compiled_ending_targets = (
            renderer_observations["ending_targets"]
            if renderer_observations is not None
            else None
        )
        compiled_ending_title_targets = (
            renderer_observations.get("ending_title_targets")
            if renderer_observations is not None
            else None
        )
        compiled_ending_body_targets = (
            renderer_observations.get("ending_body_targets")
            if renderer_observations is not None
            else None
        )
        compiled_direct_single_line_system = (
            renderer_observations.get("direct_single_line_system")
            if renderer_observations is not None
            else None
        )
        compiled_direct_system_max_lines = (
            renderer_observations.get("direct_system_max_lines")
            if renderer_observations is not None
            else None
        )
        compiled_choice_pairs = (
            renderer_observations.get("choice_entry_pairs")
            if renderer_observations is not None
            else None
        )
        compiled_talk_yes_no_choice_pairs = (
            renderer_observations.get("talk_yes_no_choice_pairs")
            if renderer_observations is not None
            else None
        )
        compiled_talk_buy_sell_choice_pairs = (
            renderer_observations.get("talk_buy_sell_choice_pairs")
            if renderer_observations is not None
            else None
        )
        compiled_cg_choice_pairs = (
            renderer_observations.get("cg_yes_no_choice_pairs")
            if renderer_observations is not None
            else None
        )
        compiled_box_choice_pairs = (
            renderer_observations.get("box_yes_no_choice_pairs")
            if renderer_observations is not None
            else None
        )
        compiled_helpbox_max_lines = _merge_schema_item_helpbox_max_lines(
            repo_root,
            target_count=target_count,
            schema_inputs=schema_inputs,
            compiled_helpbox_max_lines=(
                renderer_observations["helpbox_max_lines"]
                if renderer_observations is not None
                else None
            ),
        )
        compiled_tactician_grids = (
            renderer_observations.get("tactician_grids")
            if renderer_observations is not None
            else None
        )
        width_char_targets = surface_target_ids.get("character_name_40", ())
        width_item_targets = surface_target_ids.get("item_name_56", ())
        all_active_locales = ("en", *enabled_locales)
        _, english_width_validation = apply_width_contract(
            repo_root=repo_root,
            locale="en",
            target_payloads=tuple(entry.encoded_bytes for entry in english_entries),
            registry=width_registry,
            event_root=event_root_path,
            compiled_models=compiled_models,
            compiled_direct_system=compiled_direct_system,
            compiled_direct_system_widths=compiled_direct_system_widths,
            compiled_direct_system_strlen_ids=compiled_direct_system_strlen_ids,
            compiled_direct_ascii_constraints=compiled_direct_ascii_constraints,
            compiled_direct_text_constraints=compiled_direct_text_constraints,
            compiled_direct_system_max_lines=compiled_direct_system_max_lines,
            compiled_direct_single_line_system=compiled_direct_single_line_system,
            compiled_direct_talk=compiled_direct_talk,
            compiled_direct_talk_single_line=compiled_direct_talk_single_line,
            compiled_direct_talk_single_line_widths=compiled_direct_talk_single_line_widths,
            compiled_choice_pairs=compiled_choice_pairs,
            compiled_talk_yes_no_choice_pairs=compiled_talk_yes_no_choice_pairs,
            compiled_talk_buy_sell_choice_pairs=compiled_talk_buy_sell_choice_pairs,
            compiled_cg_choice_pairs=compiled_cg_choice_pairs,
            compiled_box_choice_pairs=compiled_box_choice_pairs,
            compiled_direct_box=compiled_direct_box,
            compiled_direct_box_max_rows=compiled_direct_box_max_rows,
            compiled_direct_box_configs=compiled_direct_box_configs,
            compiled_direct_box_profiles=compiled_direct_box_profiles,
            compiled_direct_helpbox=compiled_direct_helpbox,
            compiled_direct_cg=compiled_direct_cg,
            compiled_direct_cg_widths=compiled_direct_cg_widths,
            compiled_direct_cg_box_widths=compiled_direct_cg_box_widths,
            compiled_direct_cg_auto_size=compiled_direct_cg_auto_size,
            compiled_direct_cg_auto_right_anchors=compiled_direct_cg_auto_right_anchors,
            compiled_direct_cg_heights=compiled_direct_cg_heights,
            compiled_direct_subtitle=compiled_direct_subtitle,
            compiled_ending_targets=compiled_ending_targets,
            compiled_ending_title_targets=compiled_ending_title_targets,
            compiled_ending_body_targets=compiled_ending_body_targets,
            compiled_helpbox_max_lines=compiled_helpbox_max_lines,
            compiled_tactician_grids=compiled_tactician_grids,
            fixed_label_ids=fixed_label_ids,
            description_target_ids=description_label_ids,
            character_name_targets=width_char_targets,
            item_name_targets=width_item_targets,
            font_metrics=font_metrics,
            rewrite=False,
            native_english=False,
            enabled_locales=all_active_locales,
        )
        width_validation: Dict[str, Any] = {"en": english_width_validation}
        rewritten_bundles = []
        for bundle in locale_bundles:
            payloads, validation = apply_width_contract(
                repo_root=repo_root,
                locale=bundle.locale,
                target_payloads=tuple(entry.encoded_bytes for entry in bundle.entries),
                registry=width_registry,
                fallback_payloads=tuple(entry.encoded_bytes for entry in english_entries),
                event_root=event_root_path,
                compiled_models=compiled_models,
                compiled_direct_system=compiled_direct_system,
                compiled_direct_system_widths=compiled_direct_system_widths,
                compiled_direct_system_strlen_ids=compiled_direct_system_strlen_ids,
                compiled_direct_ascii_constraints=compiled_direct_ascii_constraints,
                compiled_direct_text_constraints=compiled_direct_text_constraints,
                compiled_direct_system_max_lines=compiled_direct_system_max_lines,
                compiled_direct_single_line_system=compiled_direct_single_line_system,
                compiled_direct_talk=compiled_direct_talk,
                compiled_direct_talk_single_line=compiled_direct_talk_single_line,
                compiled_direct_talk_single_line_widths=compiled_direct_talk_single_line_widths,
                compiled_choice_pairs=compiled_choice_pairs,
                compiled_talk_yes_no_choice_pairs=compiled_talk_yes_no_choice_pairs,
                compiled_talk_buy_sell_choice_pairs=compiled_talk_buy_sell_choice_pairs,
                compiled_cg_choice_pairs=compiled_cg_choice_pairs,
                compiled_box_choice_pairs=compiled_box_choice_pairs,
                compiled_direct_box=compiled_direct_box,
                compiled_direct_box_max_rows=compiled_direct_box_max_rows,
                compiled_direct_box_configs=compiled_direct_box_configs,
                compiled_direct_box_profiles=compiled_direct_box_profiles,
                compiled_direct_helpbox=compiled_direct_helpbox,
                compiled_direct_cg=compiled_direct_cg,
                compiled_direct_cg_widths=compiled_direct_cg_widths,
                compiled_direct_cg_box_widths=compiled_direct_cg_box_widths,
                compiled_direct_cg_auto_size=compiled_direct_cg_auto_size,
                compiled_direct_cg_auto_right_anchors=compiled_direct_cg_auto_right_anchors,
                compiled_direct_cg_heights=compiled_direct_cg_heights,
                compiled_direct_subtitle=compiled_direct_subtitle,
                compiled_ending_targets=compiled_ending_targets,
                compiled_ending_title_targets=compiled_ending_title_targets,
                compiled_ending_body_targets=compiled_ending_body_targets,
                compiled_helpbox_max_lines=compiled_helpbox_max_lines,
                compiled_tactician_grids=compiled_tactician_grids,
                fixed_label_ids=fixed_label_ids,
                description_target_ids=description_label_ids,
                character_name_targets=width_char_targets,
                item_name_targets=width_item_targets,
                font_metrics=font_metrics,
                native_english=False,
                enabled_locales=all_active_locales,
            )
            entries = tuple(
                replace(entry, encoded_bytes=payload)
                for entry, payload in zip(bundle.entries, payloads)
            )
            rewritten_bundles.append(
                LocaleCatalogBundle(
                    locale=bundle.locale,
                    entries=entries,
                    catalog=build_catalog(
                        payloads, suffix_share=suffix_share, bit_framed=True
                    ),
                )
            )
            width_validation[bundle.locale] = validation
        locale_bundles = tuple(rewritten_bundles)
    except TextWidthContractError as error:
        raise GameCatalogError(str(error)) from error

    locale_reports = {
        bundle.locale: _locale_report(bundle, suffix_share=suffix_share)
        for bundle in locale_bundles
    }
    english_report = _english_report(english_bundle, suffix_share=suffix_share)
    observed_char_names = (
        frozenset(reference_validation.get("character_name_targets", ()))
        if reference_validation is not None
        else None
    )
    observed_item_names = (
        frozenset(reference_validation.get("item_name_targets", ()))
        if reference_validation is not None
        else None
    )
    observed_item_articles = (
        _parse_item_article_kinds(reference_validation.get("item_article_kinds"))
        if reference_validation is not None
        else None
    )
    observed_special_targets = (
        frozenset(reference_validation.get("special_transform_targets", ()))
        if reference_validation is not None
        else None
    )
    # Re-invoke #374's reusable final-payload storage validator AFTER wrapping/transforms.
    observed_unconditional_special_targets = (
        frozenset(reference_validation.get("unconditional_special_transform_targets", ()))
        if reference_validation is not None
        else None
    )
    observed_conditional_special_targets = (
        frozenset(reference_validation.get("conditional_special_transform_targets", ()))
        if reference_validation is not None
        else None
    )
    observed_tact_targets = (
        frozenset(reference_validation.get("tact_transform_targets", ()))
        if reference_validation is not None
        else None
    )
    observed_dest_buffer_limits = (
        _parse_dest_buffer_limits(reference_validation.get("dest_buffer_limits"))
        if reference_validation is not None
        else None
    )
    observed_dest_buffer_limit_entries = (
        _parse_dest_buffer_limit_entries(reference_validation.get("dest_buffer_limit_entries"))
        if reference_validation is not None
        else None
    )
    final_payload_validation = _validate_final_catalog_payloads(
        locale_bundles=locale_bundles,
        english_entries=english_entries,
        portrait_map=portrait_map,
        font_root_path=font_root_path,
        font_metrics=font_metrics,
        max_storage_bytes=max_storage_bytes,
        character_name_targets=observed_char_names,
        item_name_targets=observed_item_names,
        item_article_kinds=observed_item_articles,
        special_transform_targets=observed_special_targets,
        unconditional_special_transform_targets=observed_unconditional_special_targets,
        conditional_special_transform_targets=observed_conditional_special_targets,
        tact_transform_targets=observed_tact_targets,
        dest_buffer_limits=observed_dest_buffer_limits,
        dest_buffer_limit_entries=observed_dest_buffer_limit_entries,
    )
    try:
        control_validation = validate_event_continuations(
            english_payloads=tuple(entry.encoded_bytes for entry in english_entries),
            localized_payloads={
                bundle.locale: tuple(
                    entry.encoded_bytes for entry in bundle.entries
                )
                for bundle in locale_bundles
            },
            event_root=event_root_path,
            models=compiled_models,
        )
    except ControlStreamError as error:
        raise GameCatalogError(str(error)) from error
    report = _build_report(
        english_report=english_report,
        mapping_source_counts=mapping_source_counts,
        target_count=target_count,
        mapping=mapping,
        locale_reports=locale_reports,
        suffix_share=suffix_share,
        width_validation=width_validation,
    )
    if reference_validation is not None:
        report["reference_admission"] = reference_validation
    remapped_targets = {
        entry.target_id
        for locale, entries in unwrapped_locale_entries.items()
        for entry in entries
        if entry.control_domain == CONTROL_DOMAIN_FE8J
        and entry.encoded_bytes is not None
        and entry.encoded_bytes
        != encode_canonical_text(
            entry.source_text or "",
            preserve_legacy_sjis_space=(
                locale == "ja"
                and entry.locale_provider_kind in ("indexed", "raw")
            ),
        )
    }
    cjk_enabled = any(
        bundle.locale in CJK_LOCALE_IDS for bundle in locale_bundles
    )
    if (
        target_count == 3414
        and cjk_enabled
        and len(remapped_targets) != portrait_map.expected_affected_target_count
    ):
        raise GameCatalogError(
            "regional portrait remap affected "
            f"{len(remapped_targets)} targets, expected "
            f"{portrait_map.expected_affected_target_count}"
        )
    report["control_stream_validation"] = {
        **control_validation,
        **final_payload_validation,
        "portrait_remapped_target_count": len(remapped_targets),
        "validated_payload_count": sum(
            entry.encoded_bytes is not None
            for bundle in locale_bundles
            for entry in bundle.entries
        ),
    }
    if fixed_width_metrics is not None:
        report["fixed_width_labels"] = fixed_width_metrics
    budget = _build_budget(
        mapping_source_counts=mapping_source_counts,
        english_bundle=english_bundle,
        locale_bundles=locale_bundles,
    )
    alias_count = sum(
        len(entries)
        for surfaces in display_aliases.values()
        for entries in surfaces.values()
    )
    alias_text_bytes = sum(
        len(text.encode("utf-8")) + 1
        for surfaces in display_aliases.values()
        for entries in surfaces.values()
        for text in entries.values()
    )
    budget["display_aliases"] = {
        "alias_count": alias_count,
        "entry_bytes": alias_count * 8,
        "text_bytes": alias_text_bytes,
        "estimated_total_c_bytes": alias_count * 8 + alias_text_bytes,
    }
    budget["totals"]["estimated_total_c_bytes"] += (
        alias_count * 8 + alias_text_bytes
    )
    return GameCatalogBuild(
        target_count=target_count,
        mapping=mapping,
        mapping_source_counts=mapping_source_counts,
        english=english_bundle,
        locales=locale_bundles,
        report=report,
        budget=budget,
        display_aliases=display_aliases,
        suffix_share=suffix_share,
    )


def _admit_sources_digest(scripts_dir: Path | None = None) -> str:
    root = scripts_dir if scripts_dir is not None else Path(__file__).resolve().parents[2]
    digest = hashlib.sha256()
    for pkg_name in ("localization", "generated_data", "texttools"):
        pkg_dir = root / pkg_name
        if not pkg_dir.is_dir():
            continue
        for path in sorted(pkg_dir.rglob("*.py")):
            rel_parts = path.relative_to(root).parts
            if "tests" in rel_parts or "__pycache__" in rel_parts:
                continue
            digest.update("/".join(rel_parts).encode("utf-8"))
            digest.update(b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
    return digest.hexdigest()


def _compute_admit_english_cache_key(
    *,
    repo_root: Path,
    english_texts_path: Path,
    english_definitions_path: Path,
    target_header_path: Path,
    fixed_width_aliases_path: Path,
    width_registry_path: Path,
    portrait_map_path: Path,
    portrait_root_path: Path,
    event_root_path: Path,
    font_metrics: Any,
    max_storage_bytes: int,
    observations: Sequence[Mapping[str, Any]],
) -> str | None:
    alias_path = Path(fixed_width_aliases_path)
    if not alias_path.is_absolute():
        alias_path = repo_root / alias_path
    registry_path = Path(width_registry_path)
    if not registry_path.is_absolute():
        registry_path = repo_root / registry_path
    portrait_registry = Path(portrait_root_path) / "assets" / "portrait_registry.json"

    required_files = (
        ("english_texts", Path(english_texts_path)),
        ("english_definitions", Path(english_definitions_path)),
        ("target_header", Path(target_header_path)),
        ("fixed_width_aliases", alias_path),
        ("width_registry", registry_path),
        ("portrait_map", Path(portrait_map_path)),
        ("portrait_registry", portrait_registry),
    )
    file_hashes: dict[str, Any] = {}
    try:
        for label, path in required_files:
            if not path.is_file():
                return None
            file_hashes[label] = _sha256_bytes(path.read_bytes())
        visited_text_files: set[str] = set()
        textprocess.parse_source_messages(
            english_texts_path,
            strict_directives=True,
            visited_files=visited_text_files,
        )
        file_hashes["english_texts_tree"] = [
            (
                os.path.relpath(p, repo_root) if os.path.isabs(p) else p,
                _sha256_bytes(Path(p).read_bytes()),
            )
            for p in sorted(visited_text_files)
        ]
        for rel in (
            "src/data/characters.json",
            "src/data/classes.json",
            "src/data/items.json",
            "src/data_characters.c",
            "src/data_classes.c",
            "src/data_items.c",
            "src/data/fonts/glyphs_1.h",
            "src/data/fonts/glyphs_2.h",
            "src/sio_tactician.c",
        ):
            opt = repo_root / rel
            file_hashes[rel] = _sha256_bytes(opt.read_bytes()) if opt.is_file() else None
        file_hashes["c_sources_tree"] = _cached_c_sources(repo_root)[0][1]
        msg_sig = _file_stat_sig(repo_root / "include/constants/msg.h")
        file_hashes["include/constants/msg.h"] = msg_sig[1] if msg_sig is not None else None
        ev_dir = Path(event_root_path)
        ev_sig: list[tuple[str, str]] = []
        if ev_dir.is_dir():
            for p in sorted(ev_dir.rglob("*")):
                if p.is_file():
                    ev_sig.append((str(p.relative_to(ev_dir)), _sha256_bytes(p.read_bytes())))
        obs_digests = []
        for obs in observations:
            sel_src = str(obs.get("selected_source", ""))
            has_dest_buf = any(
                (
                    "dest_buffer_limit" in c
                    or "dest_buffer_limit_refs" in c
                    or "dest_buffer_unresolved" in c
                )
                for c in (*obs.get("direct_calls", ()), *obs.get("unresolved_calls", ()))
            )
            sel_key = (
                sel_src
                if (not sel_src.startswith("build/") or has_dest_buf)
                else f"<build>/{Path(sel_src).name}"
            )
            obs_digests.append(
                (
                    str(obs["logical_source"]),
                    sel_key,
                    bool(_compiler_argv_enables_localized_font(obs.get("compiler_argv", ()))),
                    _step2_body_digest({k: obs[k] for k in _STEP2_OBSERVATION_KEYS}),
                )
            )
        font_semantic = (
            None
            if font_metrics is None
            else {
                "ascii": font_metrics.get("ascii"),
                "localized": font_metrics.get("localized"),
                "locale_mask": font_metrics.get("inputs", {}).get("locale_mask"),
            }
        )
        payload = {
            "schema": 2,
            "sources_sha256": _admit_sources_digest(),
            "files": file_hashes,
            "event_sig": ev_sig,
            "max_storage_bytes": max_storage_bytes,
            "font_metrics": font_semantic,
            "observations": obs_digests,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
    except (OSError, UnicodeError, KeyError, TypeError, ValueError, RecursionError):
        return None


def _load_admit_english_cache(
    cache_dir: Path,
    key: str,
    *,
    font_metrics: Any = None,
) -> Dict[str, Any] | None:
    shard = _ensure_private_cache_dir(cache_dir, "admit-english", key[:2], create=False)
    if shard is None:
        return None
    raw = _read_private_cache_bytes(shard, f"{key}.json")
    if raw is None:
        return None
    try:
        doc = json.loads(raw.decode("utf-8"))
        if not isinstance(doc, dict) or doc.get("cache_key") != key:
            return None
        report = doc.get("report")
        if not isinstance(report, dict):
            return None
        actual_sha = _sha256_bytes(canonical_json_bytes(report))
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, RecursionError):
        return None
    if doc.get("report_sha256") != actual_sha:
        return None
    if font_metrics is not None and "inputs" in font_metrics:
        fwl = report.get("fixed_width_labels")
        if isinstance(fwl, dict):
            f_inputs = fwl.get("font_inputs")
            if isinstance(f_inputs, dict):
                raw_inputs = dict(font_metrics["inputs"])
                if isinstance(raw_inputs.get("font_objects"), tuple):
                    raw_inputs["font_objects"] = list(raw_inputs["font_objects"])
                for entry in f_inputs.values():
                    if isinstance(entry, dict) and "native" in entry:
                        entry["native"] = dict(raw_inputs)
    return report


def _store_admit_english_cache(cache_dir: Path, key: str, report: Dict[str, Any]) -> None:
    shard = _ensure_private_cache_dir(cache_dir, "admit-english", key[:2], create=True)
    if shard is None:
        return
    try:
        raw = json.dumps(
            {
                "cache_key": key,
                "report_sha256": _sha256_bytes(canonical_json_bytes(report)),
                "report": report,
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (UnicodeError, ValueError, TypeError, RecursionError):
        return
    _write_private_cache_bytes(shard, key, raw)


def admit_english_catalog(
    *,
    english_texts_path: Path = DEFAULT_ENGLISH_TEXTS_PATH,
    english_definitions_path: Path = DEFAULT_ENGLISH_DEFINITIONS_PATH,
    target_header_path: Path = DEFAULT_TARGET_HEADER_PATH,
    fixed_width_aliases_path: Path = FIXED_WIDTH_ALIASES_PATH,
    width_registry_path: Path = DEFAULT_WIDTH_REGISTRY_PATH,
    engine_root_path: Path | None = None,
    compile_context_path: Path | None = None,
    observations_dir: Path | None = None,
    event_root_path: Path = DEFAULT_EVENT_ROOT,
    portrait_map_path: Path = DEFAULT_PORTRAIT_MAP_PATH,
    portrait_root_path: Path = Path("."),
    font_metrics: SelectedFontMetrics | None = None,
    schema_inputs: SchemaInputs | None = None,
    max_storage_bytes: int = ENGLISH_STORAGE_BYTES,
    item_name_targets: Sequence[int] | None = None,
    item_article_kinds: Mapping[Any, str] | None = None,
    character_name_targets: Sequence[int] | None = None,
    special_transform_targets: Sequence[int] | None = None,
    unconditional_special_transform_targets: Sequence[int] | None = None,
    conditional_special_transform_targets: Sequence[int] | None = None,
    tact_transform_targets: Sequence[int] | None = None,
    dest_buffer_limits: Mapping[Any, Any] | None = None,
) -> Dict[str, Any]:
    """Run EN/qps-only source, allocation, control, storage, reference, and renderer admission."""
    repo_root = (
        Path(engine_root_path).resolve()
        if engine_root_path is not None else Path(__file__).resolve().parents[3]
    )
    preloaded_obs: list[dict[str, Any]] | None = None
    admit_cache_dir: Path | None = None
    admit_cache_key: str | None = None
    if (
        compile_context_path is not None
        and schema_inputs is None
        and all(
            override is None
            for override in (
                item_name_targets,
                item_article_kinds,
                character_name_targets,
                special_transform_targets,
                unconditional_special_transform_targets,
                conditional_special_transform_targets,
                tact_transform_targets,
                dest_buffer_limits,
            )
        )
    ):
        _ctx, preloaded_obs = collect_compiled_observations(
            compile_context_path,
            observations_dir=observations_dir,
        )
        admit_cache_dir = _resolve_step2_cache_dir(repo_root)
        if admit_cache_dir is not None:
            admit_cache_key = _compute_admit_english_cache_key(
                repo_root=repo_root,
                english_texts_path=english_texts_path,
                english_definitions_path=english_definitions_path,
                target_header_path=target_header_path,
                fixed_width_aliases_path=fixed_width_aliases_path,
                width_registry_path=width_registry_path,
                portrait_map_path=portrait_map_path,
                portrait_root_path=portrait_root_path,
                event_root_path=event_root_path,
                font_metrics=font_metrics,
                max_storage_bytes=max_storage_bytes,
                observations=preloaded_obs,
            )
            if admit_cache_key is not None:
                cached_report = _load_admit_english_cache(
                    admit_cache_dir,
                    admit_cache_key,
                    font_metrics=font_metrics,
                )
                if cached_report is not None:
                    return cached_report

    target_count = len(load_fe8u_target_ids(target_header_path))
    english_entries = load_native_english_source_entries(
        english_texts_path,
        english_definitions_path,
        target_count=target_count,
    )
    validate_english_source_header(english_entries, target_header_path)
    if schema_inputs is not None:
        if (
            schema_inputs.message_header is not None
            and Path(schema_inputs.message_header).resolve()
            != Path(target_header_path).resolve()
        ):
            raise GameCatalogError("selected name context uses a different message header")
        schema_inputs = copy.copy(schema_inputs)
        schema_inputs.message_header = str(target_header_path)
    try:
        valid_portrait_ids = load_valid_portrait_ids(portrait_root_path)
    except Exception as error:
        raise GameCatalogError(str(error)) from error
    # Native English [LoadFace] operands encode `fid + 0x100` (src/scene.c) plus 0xFFFF (FID_Active);
    # validate directly against the active portrait registry without pinning the FE8J remap table.
    valid_face_operands = frozenset(
        pid + 0x100 for pid in valid_portrait_ids if pid > 0
    ) | frozenset((0xFFFF,))

    compiled_models = None
    reference_validation = None
    renderer_observations: Dict[str, Any] | None = None
    if compile_context_path is not None:
        compiled_models, reference_validation, renderer_observations = (
            validate_compiled_references(
                compile_context_path,
                target_count=target_count,
                valid_portrait_ids=valid_portrait_ids,
                observations_dir=observations_dir,
                return_renderer_observations=True,
                preloaded_observations=preloaded_obs,
            )
        )

    effective_item_names = frozenset(
        item_name_targets
        if item_name_targets is not None
        else (
            reference_validation.get("item_name_targets", ())
            if reference_validation is not None
            else ()
        )
    )
    effective_item_articles = _parse_item_article_kinds(
        item_article_kinds
        if item_article_kinds is not None
        else (
            reference_validation.get("item_article_kinds")
            if reference_validation is not None
            else None
        )
    )
    effective_char_names = frozenset(
        character_name_targets
        if character_name_targets is not None
        else (
            reference_validation.get("character_name_targets", ())
            if reference_validation is not None
            else ()
        )
    )
    effective_special_targets = frozenset(
        special_transform_targets
        if special_transform_targets is not None
        else (
            reference_validation.get("special_transform_targets", ())
            if reference_validation is not None
            else ()
        )
    )
    effective_unconditional_special_targets = frozenset(
        unconditional_special_transform_targets
        if unconditional_special_transform_targets is not None
        else (
            reference_validation.get("unconditional_special_transform_targets", ())
            if reference_validation is not None
            else ()
        )
    )
    effective_conditional_special_targets = frozenset(
        conditional_special_transform_targets
        if conditional_special_transform_targets is not None
        else (
            reference_validation.get("conditional_special_transform_targets", ())
            if reference_validation is not None
            else ()
        )
    )
    effective_tact_targets = frozenset(
        tact_transform_targets
        if tact_transform_targets is not None
        else (
            reference_validation.get("tact_transform_targets", ())
            if reference_validation is not None
            else ()
        )
    )
    effective_dest_buffer_limits = _parse_dest_buffer_limits(
        dest_buffer_limits
        if dest_buffer_limits is not None
        else (
            reference_validation.get("dest_buffer_limits")
            if reference_validation is not None
            else None
        )
    )
    effective_dest_buffer_limit_entries = (
        None
        if dest_buffer_limits is not None
        else (
            _parse_dest_buffer_limit_entries(
                reference_validation.get("dest_buffer_limit_entries")
            )
            if reference_validation is not None
            else None
        )
    )
    raw_english_payloads = tuple(entry.raw_native_bytes for entry in english_entries)

    max_payload_bytes = 0
    max_expanded_bytes = 0
    total_face_operands = 0
    try:
        char_decode_max, char_raw_max, char_sub_max = _replacement_bounds(
            raw_english_payloads,
            effective_char_names,
            source_prefix="English target",
            native_english=True,
            expand_tact=False,
        )
        item_decode_max, item_raw_max, item_sub_max = _replacement_bounds(
            raw_english_payloads,
            effective_item_names,
            source_prefix="English target",
            native_english=True,
            expand_tact=True,
        )
        for entry in english_entries:
            payload = entry.raw_native_bytes
            storage = validate_final_payload_storage(
                payload,
                source_name=f"English target 0x{entry.target_id:04X}",
                max_storage_bytes=max_storage_bytes,
                dest_buffer_limit=_dest_buffer_limit_for_target(
                    entry.target_id,
                    "en",
                    effective_dest_buffer_limits,
                    effective_dest_buffer_limit_entries,
                ),
                english_native_buffers=True,
                native_english=True,
                strict_opcodes=True,
                force_tact_transform=(
                    (entry.target_id in effective_item_names)
                    or (entry.target_id in effective_tact_targets)
                ),
                force_special_transform=(entry.target_id in effective_special_targets),
                unconditional_special_transform=(
                    entry.target_id in effective_unconditional_special_targets
                ),
                conditional_special_transform=(
                    entry.target_id in effective_conditional_special_targets
                ),
                item_article_kind=_article_kind_for_target(
                    entry.target_id, effective_item_names, effective_item_articles,
                ),
                char_substitution_max_bytes=char_sub_max,
                item_substitution_max_bytes=item_sub_max,
                char_raw_max_bytes=char_raw_max,
                item_raw_max_bytes=item_raw_max,
                char_decode_max_bytes=char_decode_max,
                item_decode_max_bytes=item_decode_max,
            )
            stream = validate_english_control_stream(
                payload,
                target_id=entry.target_id,
                valid_face_operands=valid_face_operands,
                native_english=True,
            )
            max_payload_bytes = max(max_payload_bytes, storage["payload_bytes"])
            max_expanded_bytes = max(max_expanded_bytes, storage["expanded_bytes"])
            total_face_operands += stream["face_operand_count"]
    except ControlStreamError as error:
        raise GameCatalogError(str(error)) from error

    try:
        continuation_validation = validate_event_continuations(
            english_payloads=tuple(entry.raw_native_bytes for entry in english_entries),
            localized_payloads={},
            event_root=event_root_path,
            models=compiled_models,
            native_english=True,
        )
    except ControlStreamError as error:
        raise GameCatalogError(str(error)) from error

    alias_path = Path(fixed_width_aliases_path)
    if not alias_path.is_absolute():
        alias_path = repo_root / alias_path
    english_by_id = {entry.target_id: entry.encoded_bytes for entry in english_entries}
    standalone_surface_targets = (
        {surface: frozenset() for surface in FIXED_WIDTH_SURFACES}
        if renderer_observations is None and schema_inputs is None and target_count != 3414
        else None
    )
    try:
        fixed_width_metrics = build_fixed_width_label_metrics(
            repo_root,
            localized_payloads={"en": english_by_id},
            aliases_path=alias_path,
            fallback_payloads=english_by_id,
            schema_inputs=schema_inputs,
            compiled_surface_targets=(
                renderer_observations["surface_targets"]
                if renderer_observations is not None
                else standalone_surface_targets
            ),
            compiled_surface_allocations=(
                renderer_observations.get("surface_allocations")
                if renderer_observations is not None
                else None
            ),
            font_metrics=font_metrics,
            native_english=True,
        )
    except (FixedWidthLabelError, ControlStreamError) as error:
        raise GameCatalogError(str(error)) from error

    fixed_label_ids = frozenset(
        int(target, 16)
        for contract in fixed_width_metrics["source_contract"].values()
        for target in contract["target_ids"]
        if int(target, 16) < target_count
    )
    description_label_ids = _resolve_description_target_ids(
        repo_root,
        target_count=target_count,
        schema_inputs=schema_inputs,
        compiled_description_targets=(
            renderer_observations["description_targets"]
            if renderer_observations is not None
            else None
        ),
    )
    registry_path = Path(width_registry_path)
    if not registry_path.is_absolute():
        registry_path = repo_root / registry_path
    try:
        width_registry = load_width_registry(registry_path)
        en_surface_targets = {
            surface: tuple(
                int(target, 16)
                for target in contract["target_ids"]
                if int(target, 16) < target_count
            )
            for surface, contract in fixed_width_metrics["source_contract"].items()
        }
        _, english_width_validation = apply_width_contract(
            repo_root=repo_root,
            locale="en",
            target_payloads=tuple(entry.raw_native_bytes for entry in english_entries),
            registry=width_registry,
            event_root=event_root_path,
            compiled_models=compiled_models,
            compiled_direct_system=(
                renderer_observations["direct_system"]
                if renderer_observations is not None
                else None
            ),
            compiled_direct_system_widths=(
                renderer_observations.get("direct_system_widths")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_system_strlen_ids=(
                renderer_observations.get("direct_system_strlen_ids")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_ascii_constraints=(
                renderer_observations.get("direct_ascii_constraints")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_text_constraints=(
                renderer_observations.get("direct_text_constraints")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_system_max_lines=(
                renderer_observations.get("direct_system_max_lines")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_single_line_system=(
                renderer_observations.get("direct_single_line_system")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_talk=(
                renderer_observations["direct_talk"]
                if renderer_observations is not None
                else None
            ),
            compiled_direct_talk_single_line=(
                renderer_observations.get("direct_talk_single_line")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_talk_single_line_widths=(
                renderer_observations.get("direct_talk_single_line_widths")
                if renderer_observations is not None
                else None
            ),
            compiled_choice_pairs=(
                renderer_observations.get("choice_entry_pairs")
                if renderer_observations is not None
                else None
            ),
            compiled_talk_yes_no_choice_pairs=(
                renderer_observations.get("talk_yes_no_choice_pairs")
                if renderer_observations is not None
                else None
            ),
            compiled_talk_buy_sell_choice_pairs=(
                renderer_observations.get("talk_buy_sell_choice_pairs")
                if renderer_observations is not None
                else None
            ),
            compiled_cg_choice_pairs=(
                renderer_observations.get("cg_yes_no_choice_pairs")
                if renderer_observations is not None
                else None
            ),
            compiled_box_choice_pairs=(
                renderer_observations.get("box_yes_no_choice_pairs")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_box=(
                renderer_observations["direct_box"]
                if renderer_observations is not None
                else None
            ),
            compiled_direct_box_max_rows=(
                renderer_observations.get("direct_box_max_rows")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_box_configs=(
                renderer_observations.get("direct_box_configs")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_box_profiles=(
                renderer_observations.get("direct_box_profiles")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_helpbox=(
                renderer_observations["direct_helpbox"]
                if renderer_observations is not None
                else None
            ),
            compiled_direct_cg=(
                renderer_observations["direct_cg"]
                if renderer_observations is not None
                else None
            ),
            compiled_direct_cg_widths=(
                renderer_observations["direct_cg_widths"]
                if renderer_observations is not None
                else None
            ),
            compiled_direct_cg_box_widths=(
                renderer_observations.get("direct_cg_box_widths")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_cg_auto_size=(
                renderer_observations.get("direct_cg_auto_size")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_cg_auto_right_anchors=(
                renderer_observations.get("direct_cg_auto_right_anchors")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_cg_heights=(
                renderer_observations.get("direct_cg_heights")
                if renderer_observations is not None
                else None
            ),
            compiled_direct_subtitle=(
                renderer_observations["direct_subtitle"]
                if renderer_observations is not None
                else None
            ),
            compiled_ending_targets=(
                renderer_observations["ending_targets"]
                if renderer_observations is not None
                else None
            ),
            compiled_ending_title_targets=(
                renderer_observations.get("ending_title_targets")
                if renderer_observations is not None
                else None
            ),
            compiled_ending_body_targets=(
                renderer_observations.get("ending_body_targets")
                if renderer_observations is not None
                else None
            ),
            compiled_helpbox_max_lines=_merge_schema_item_helpbox_max_lines(
                repo_root,
                target_count=target_count,
                schema_inputs=schema_inputs,
                compiled_helpbox_max_lines=(
                    renderer_observations["helpbox_max_lines"]
                    if renderer_observations is not None
                    else None
                ),
            ),
            compiled_tactician_grids=(
                renderer_observations.get("tactician_grids")
                if renderer_observations is not None
                else None
            ),
            fixed_label_ids=fixed_label_ids,
            description_target_ids=description_label_ids,
            character_name_targets=en_surface_targets.get("character_name_40", ()),
            item_name_targets=en_surface_targets.get("item_name_56", ()),
            font_metrics=font_metrics,
            rewrite=False,
            native_english=True,
        )
    except TextWidthContractError as error:
        raise GameCatalogError(str(error)) from error

    report: Dict[str, Any] = {
        "schema_version": 2,
        "kind": "fe8u-english-text-admission",
        "target_count": target_count,
        "storage": {
            "max_storage_bytes": max_storage_bytes,
            "max_payload_bytes": max_payload_bytes,
            "max_expanded_bytes": max_expanded_bytes,
        },
        "control_stream": {
            "face_operand_count": total_face_operands,
            **continuation_validation,
        },
        "fixed_width_labels": fixed_width_metrics,
        "width_validation": {"en": english_width_validation},
    }
    if reference_validation is not None:
        report["reference_admission"] = reference_validation
    if admit_cache_dir is not None and admit_cache_key is not None:
        _store_admit_english_cache(admit_cache_dir, admit_cache_key, report)
    return report


def _write_text_if_changed(path: Path, text: str) -> bool:
    return _write_bytes_if_changed(path, text.encode("utf-8"))


def _write_bytes_if_changed(path: Path, content: bytes) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_bytes() == content:
        return False
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_bytes(content)
        os.replace(tmp, path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return True


def write_build(build: GameCatalogBuild, *, output_dir: Path) -> Dict[str, Path]:
    output_dir = Path(output_dir)
    config_header_path = output_dir / OUTPUT_CONFIG_HEADER_NAME
    declarations_path = output_dir / OUTPUT_DECLARATIONS_HEADER_NAME
    header_path = output_dir / OUTPUT_HEADER_NAME
    source_path = output_dir / OUTPUT_SOURCE_NAME
    report_path = output_dir / OUTPUT_REPORT_NAME
    budget_path = output_dir / OUTPUT_BUDGET_NAME

    _write_text_if_changed(config_header_path, render_config_header(build))
    _write_text_if_changed(
        declarations_path, render_declarations(build.target_count, build.enabled_locales),
    )
    _write_text_if_changed(header_path, render_header(build))
    _write_text_if_changed(source_path, render_source(build))
    _write_bytes_if_changed(report_path, canonical_json_bytes(build.report))
    _write_bytes_if_changed(budget_path, canonical_json_bytes(build.budget))
    return {
        "config_header": config_header_path,
        "declarations_header": declarations_path,
        "header": header_path,
        "source": source_path,
        "report_json": report_path,
        "budget_json": budget_path,
    }


def generate(
    *,
    output_dir: Path,
    english_texts_path: Path = DEFAULT_ENGLISH_TEXTS_PATH,
    english_definitions_path: Path = DEFAULT_ENGLISH_DEFINITIONS_PATH,
    ja_indexed_path: Path = DEFAULT_JA_INDEXED_PATH,
    ja_raw_path: Path = DEFAULT_JA_RAW_PATH,
    zh_indexed_path: Path = DEFAULT_ZH_INDEXED_PATH,
    zh_raw_path: Path = DEFAULT_ZH_RAW_PATH,
    mapping_path: Path = DEFAULT_MAPPING_PATH,
    eu_mapping_path: Path = DEFAULT_EU_MAPPING_PATH,
    eu_indexed_paths: Optional[Mapping[str, Path]] = None,
    eu_authored_paths: Optional[Mapping[str, Path]] = None,
    target_header_path: Path = DEFAULT_TARGET_HEADER_PATH,
    authored_paths: Optional[Mapping[str, Path]] = None,
    enabled_locales: Sequence[str] = CJK_LOCALE_IDS,
    suffix_share: bool = True,
    font_metrics: SelectedFontMetrics | None = None,
) -> Dict[str, Path]:
    build = build_game_catalog(
        english_texts_path=english_texts_path,
        english_definitions_path=english_definitions_path,
        ja_indexed_path=ja_indexed_path,
        ja_raw_path=ja_raw_path,
        zh_indexed_path=zh_indexed_path,
        zh_raw_path=zh_raw_path,
        mapping_path=mapping_path,
        eu_mapping_path=eu_mapping_path,
        eu_indexed_paths=eu_indexed_paths,
        eu_authored_paths=eu_authored_paths,
        target_header_path=target_header_path,
        authored_paths=authored_paths,
        enabled_locales=enabled_locales,
        suffix_share=suffix_share,
        font_metrics=font_metrics,
    )
    return write_build(build, output_dir=output_dir)
