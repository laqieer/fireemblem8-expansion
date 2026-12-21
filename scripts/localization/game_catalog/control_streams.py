"""Bounded validation and regional operand composition for game text."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from enum import IntEnum
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

if TYPE_CHECKING:
    from .compiled_fonts import SelectedFontMetrics

from scripts.localization.game_locales.ending_metrics import (
    EndingLayoutError,
    _ascii_widths,
    _cjk_widths,
)
from scripts.localization.legacy_spacing import (
    LEGACY_SJIS_SPACE_BYTES,
    LEGACY_SJIS_SPACE_SCALAR,
    LEGACY_SJIS_SPACE_WIDTH,
)

CONTROL_DOMAIN_FE8J = "fe8j"
CONTROL_DOMAIN_FE8U = "fe8u"
DEFAULT_PORTRAIT_MAP_PATH = Path(
    "texts/locales/mapping/fe8j_to_fe8u_portrait_operands.json"
)
DEFAULT_EVENT_ROOT = Path("src/events")
TALK_LINE_WIDTH_PIXELS = 240
_TALK_FACE_CONTROLS = frozenset(range(0x08, 0x12))
_TALK_SPEAKER_CONTROLS = frozenset(range(0x08, 0x10))
_TALK_SPEAKER_RESET_CONTROLS = frozenset((0x11, 0x14, 0x15))
_TALK_TRANSPARENT_EXTENDED_CONTROLS = (
    frozenset(range(0x0A, 0x12))
    | frozenset(range(0x16, 0x1A))
    | frozenset(range(0x1B, 0x20))
    | frozenset((0x21, 0x25))
)
_TALK_LINE_BOUNDARY_CONTROLS = _TALK_FACE_CONTROLS | frozenset(
    (0x01, 0x02, 0x03, 0x14, 0x15)
)
_MOUTH_TOPOLOGY_BOUNDARY_CONTROLS = _TALK_FACE_CONTROLS | frozenset(
    (0x03, 0x14, 0x15)
)

_MESSAGE_START_RE = re.compile(
    r"\b(?P<kind>TEXTSHOW|WM_TEXT|EvtTextShow2)\s*\(\s*"
    r"(?P<target>0x[0-9A-Fa-f]+)"
)
_LABEL_RE = re.compile(r"^\s*LABEL\s*\(\s*(0x[0-9A-Fa-f]+|\d+)\s*\)")
_GOTO_RE = re.compile(r"^\s*GOTO\s*\(\s*(0x[0-9A-Fa-f]+|\d+)\s*\)")
_BRANCH_RE = re.compile(
    r"^\s*(?:BEQ|BNE|BGE|BGT|BLE|BLT|BEQ_EVFLAG|BNE_EVFLAG)"
    r"\s*\(\s*(0x[0-9A-Fa-f]+|\d+)"
)
_ARRAY_START_RE = re.compile(
    r"^\s*(?:CONST_DATA\s+)?(?:EventListScr|EventScr)\s+\w+\s*\[\]\s*=\s*\{"
)


class ControlStreamError(ValueError):
    """Raised when a final localized payload is unsafe or semantically invalid."""


class EventTextMode(IntEnum):
    TALK = 0
    TALK_WITHOUT_PORTRAITS = 1
    CG = 2
    TUTORIAL_BOX = 3
    SOLO_BOX = 4
    BOX_TYPE5 = 5


def is_dynamic_event_message(start_kind: str, target_id: int) -> bool:
    """Signed TEXTSHOW operands select an event slot, not a catalog allocation."""

    return start_kind in ("TEXTSHOW", "EvtTextShow2") and 0x8000 <= target_id <= 0xFFFF


@dataclass(frozen=True)
class StreamToken:
    kind: str
    offset: int
    length: int
    control: Optional[int] = None
    argument: Optional[int] = None
    scalar: Optional[int] = None


@dataclass(frozen=True)
class PortraitOperandMap:
    path: Path
    source_to_target: Mapping[int, int]
    valid_target_operands: Set[int]
    target_overrides: Mapping[Tuple[int, int], int]
    expected_affected_target_count: int


@dataclass(frozen=True)
class EventContinuationModel:
    target_id: int
    start_kind: str
    continuation_count: int
    source_path: str
    dialogue_skipped: bool = False
    text_mode: EventTextMode = EventTextMode.TALK


@dataclass(frozen=True)
class TalkFontMetrics:
    locale: str
    ascii_widths: Mapping[int, int]
    cjk_widths: Mapping[int, int]
    allocation_pixels: int = TALK_LINE_WIDTH_PIXELS


def _require_hex_u16(value: object, *, field: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"0x[0-9A-F]{4}", value):
        raise ControlStreamError(f"{field} must use canonical 0xNNNN form")
    return int(value, 16)


def load_portrait_operand_map(
    path: Path = DEFAULT_PORTRAIT_MAP_PATH, *, repo_root: Path = Path(".")
) -> PortraitOperandMap:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ControlStreamError(f"{path}: portrait operand map is unavailable") from error
    if (
        not isinstance(data, dict)
        or data.get("kind") != "fe8j-to-fe8u-portrait-operands"
        or data.get("schema_version") != 1
        or not isinstance(data.get("entries"), list)
        or not isinstance(data.get("target_overrides"), list)
        or not isinstance(data.get("expected"), dict)
    ):
        raise ControlStreamError(f"{path}: portrait operand map schema is invalid")
    derivation = data.get("derivation")
    if (
        not isinstance(derivation, dict)
        or derivation.get("no_numeric_offset_assumption") is not True
        or not isinstance(derivation.get("method"), str)
        or not derivation["method"]
        or not isinstance(derivation.get("sources"), dict)
        or set(derivation["sources"]) != {"fe8j", "fe8u"}
    ):
        raise ControlStreamError(f"{path}: portrait derivation evidence is invalid")
    for region, source in derivation["sources"].items():
        if (
            not isinstance(source, dict)
            or not isinstance(source.get("path"), str)
            or not source["path"]
            or not isinstance(source.get("revision"), str)
            or not re.fullmatch(r"[0-9a-f]{40}", source["revision"])
            or not isinstance(source.get("sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", source["sha256"])
        ):
            raise ControlStreamError(f"{path}: {region} portrait source pin is invalid")
    fe8u_relative = Path(derivation["sources"]["fe8u"]["path"])
    fe8u_source = repo_root / fe8u_relative
    fe8u_registry = None
    if fe8u_source.is_file() and (
        hashlib.sha256(fe8u_source.read_bytes()).hexdigest()
        != derivation["sources"]["fe8u"]["sha256"]
    ):
        raise ControlStreamError(f"{path}: pinned FE8U portrait table changed")
    if fe8u_relative == Path("assets/portrait_registry.json"):
        try:
            document = json.loads(fe8u_source.read_text(encoding="utf-8"))
            rows = document["entries"]
            if not isinstance(rows, list):
                raise TypeError("entries must be a list")
            fe8u_registry = {}
            for index, row in enumerate(rows):
                if not isinstance(row, dict):
                    raise TypeError(f"entries[{index}] must be an object")
                portrait_id = row.get("id")
                if not isinstance(portrait_id, int) or isinstance(portrait_id, bool):
                    raise ControlStreamError(
                        f"{path}: canonical FE8U portrait registry entries[{index}].id "
                        "must be an integer"
                    )
                if portrait_id in fe8u_registry:
                    raise ControlStreamError(
                        f"{path}: canonical FE8U portrait registry has duplicate id "
                        f"{portrait_id}"
                    )
                fe8u_registry[portrait_id] = row
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as error:
            raise ControlStreamError(
                f"{path}: canonical FE8U portrait registry is unavailable"
            ) from error

    source_to_target: Dict[int, int] = {}
    valid_target_operands: Set[int] = set()
    for index, entry in enumerate(data["entries"]):
        if not isinstance(entry, dict):
            raise ControlStreamError(f"{path}: entries[{index}] must be an object")
        if (
            not isinstance(entry.get("name"), str)
            or not entry["name"]
            or not isinstance(entry.get("target_name"), str)
            or not entry["target_name"]
            or entry.get("match_kind") not in (
                "engine-sentinel",
                "named-duplicate-resolution",
                "unique-named-signature",
            )
        ):
            raise ControlStreamError(f"{path}: entries[{index}] evidence is malformed")
        source = _require_hex_u16(
            entry.get("source_operand"), field=f"entries[{index}].source_operand"
        )
        target = _require_hex_u16(
            entry.get("target_operand"), field=f"entries[{index}].target_operand"
        )
        if source in source_to_target:
            raise ControlStreamError(f"{path}: duplicate source operand 0x{source:04X}")
        if fe8u_registry is not None and target != 0xFFFF:
            target_fid = target & 0xFF
            row = fe8u_registry.get(target_fid)
            signature = entry.get("signature")
            blink_names = {
                "FACE_BLINK_NORMAL": 1,
                "FACE_BLINK_CLOSED": 6,
            }
            if (
                row is None
                or not isinstance(signature, dict)
                or signature.get("tileset") != row.get("img")
                or signature.get("palette") != row.get("pal")
                or signature.get("blink") != blink_names.get(row.get("blinkKind"))
            ):
                raise ControlStreamError(
                    f"{path}: target portrait operand 0x{target:04X} no longer matches "
                    "the canonical FE8U portrait registry"
                )
        source_to_target[source] = target
        valid_target_operands.add(target)
    if source_to_target.get(0xFFFF) != 0xFFFF:
        raise ControlStreamError(f"{path}: FID_Active must map 0xFFFF to itself")

    target_overrides: Dict[Tuple[int, int], int] = {}
    for index, override in enumerate(data["target_overrides"]):
        if not isinstance(override, dict):
            raise ControlStreamError(
                f"{path}: target_overrides[{index}] must be an object"
            )
        target_id = _require_hex_u16(
            override.get("target_id"), field=f"target_overrides[{index}].target_id"
        )
        source = _require_hex_u16(
            override.get("source_operand"),
            field=f"target_overrides[{index}].source_operand",
        )
        target = _require_hex_u16(
            override.get("target_operand"),
            field=f"target_overrides[{index}].target_operand",
        )
        mapped = _require_hex_u16(
            override.get("mapped_operand"),
            field=f"target_overrides[{index}].mapped_operand",
        )
        key = (target_id, source)
        if key in target_overrides:
            raise ControlStreamError(
                f"{path}: duplicate target override for 0x{target_id:04X}/"
                f"0x{source:04X}"
            )
        if (
            source not in source_to_target
            or source_to_target[source] != mapped
            or target not in valid_target_operands
        ):
            raise ControlStreamError(
                f"{path}: target override operands are outside the pinned map"
            )
        target_overrides[key] = target

    affected = data["expected"].get("affected_target_count")
    if isinstance(affected, bool) or not isinstance(affected, int) or affected < 0:
        raise ControlStreamError(
            f"{path}: expected.affected_target_count must be non-negative"
        )
    if data["expected"].get("entry_count") != len(data["entries"]):
        raise ControlStreamError(f"{path}: expected.entry_count does not match entries")
    return PortraitOperandMap(
        path=path,
        source_to_target=source_to_target,
        valid_target_operands=valid_target_operands,
        target_overrides=target_overrides,
        expected_affected_target_count=affected,
    )


# Exact engine-supported control opcodes from src/scene.c + src/msg.c + texts/textdefs.txt.
SUPPORTED_SINGLE_CONTROLS = frozenset(range(0x00, 0x1E)) | frozenset((0x1F,))
# 0x09 has no handler in TalkInterpret (src/scene.c:1198-1199 takes default: return 0)
# or any msg/cg/helpbox consumer, so exclude it from supported extended opcodes.
SUPPORTED_EXTENDED_CONTROLS = frozenset(range(0x00, 0x26)) - frozenset((0x09,))
# src/fontgrp.c: s2bppTo4bppLutTable has 13 entries (indices 0..12); TalkInterpret
# passes 0x80 0x00..0x03 operands directly through Text_SetColor -> GetColorLut.
TEXT_COLOR_LUT_COUNT = 13
_COLOR_EXTENDED_CONTROLS = frozenset((0x00, 0x01, 0x02, 0x03))
_NATIVE_ENGLISH_LEGACY_PRINTABLES = frozenset((0x93, 0x94, 0xE9))


class _RawTokenizeError(Exception):
    """Internal source-name-agnostic tokenization error for caching."""


@lru_cache(maxsize=65536)
def _tokenize_payload_cached(
    payload: bytes,
    native_english: bool,
    strict_opcodes: bool,
) -> Tuple[StreamToken, ...]:
    """Tokenize one NUL-terminated UTF-8/control stream without over-reading."""

    if not payload or payload[-1] != 0:
        raise _RawTokenizeError("payload must end in one NUL")
    tokens: List[StreamToken] = []
    append = tokens.append
    token_cls = StreamToken
    offset = 0
    limit = len(payload)
    end_limit = limit - 1
    strict_or_native = strict_opcodes or native_english
    sjis_b0 = LEGACY_SJIS_SPACE_BYTES[0]
    sjis_b1 = LEGACY_SJIS_SPACE_BYTES[1]
    while offset < limit:
        first = payload[offset]
        if first == 0:
            if offset != end_limit:
                raise _RawTokenizeError(f"embedded NUL at byte {offset}")
            append(token_cls("end", offset, 1))
            break
        if first < 0x20:
            if strict_or_native and first not in SUPPORTED_SINGLE_CONTROLS:
                raise _RawTokenizeError(
                    f"unsupported control opcode 0x{first:02X} at byte {offset}"
                )
            if first == 0x10:
                if offset + 3 > end_limit:
                    raise _RawTokenizeError(f"truncated LoadFace at byte {offset}")
                argument = payload[offset + 1] | (payload[offset + 2] << 8)
                append(token_cls("control", offset, 3, control=first, argument=argument))
                offset += 3
                continue
            append(token_cls("control", offset, 1, control=first))
            offset += 1
            continue
        if first < 0x80:
            append(token_cls("scalar", offset, 1, scalar=first))
            offset += 1
            continue
        if first == 0x80:
            if offset + 2 > end_limit:
                raise _RawTokenizeError(f"truncated extended control at byte {offset}")
            payload_byte = payload[offset + 1]
            if strict_or_native and payload_byte not in SUPPORTED_EXTENDED_CONTROLS:
                raise _RawTokenizeError(
                    f"unsupported extended control 0x80 0x{payload_byte:02X} at byte {offset}"
                )
            length = 3 if payload_byte <= 3 else 2
            if offset + length > end_limit:
                raise _RawTokenizeError(f"truncated extended argument at byte {offset}")
            argument = payload[offset + 2] if length == 3 else None
            if (
                strict_or_native
                and payload_byte in _COLOR_EXTENDED_CONTROLS
                and (argument is None or argument >= TEXT_COLOR_LUT_COUNT)
            ):
                raise _RawTokenizeError(
                    f"out-of-range color operand 0x{argument:02X} "
                    f"for extended control 0x80 0x{payload_byte:02X} at byte {offset} "
                    f"(valid range 0x00..0x{TEXT_COLOR_LUT_COUNT - 1:02X})"
                )
            append(
                token_cls(
                    "extended",
                    offset,
                    length,
                    control=first,
                    argument=argument,
                    scalar=payload_byte,
                )
            )
            offset += length
            continue
        if (
            first == sjis_b0
            and offset + 2 <= end_limit
            and payload[offset + 1] == sjis_b1
        ):
            append(token_cls("scalar", offset, 2, scalar=LEGACY_SJIS_SPACE_SCALAR))
            offset += 2
            continue
        if native_english:
            # Match TextUtf8_NextLegacy (src/text_utf8.c): consume remaining high bytes individually
            # so embedded 0x80 control sequences inside non-ASCII byte runs receive exact runtime checks.
            append(token_cls("scalar", offset, 1, scalar=first))
            offset += 1
            continue

        if 0xE0 <= first <= 0xEF:
            if offset + 3 > end_limit:
                raise _RawTokenizeError(f"truncated UTF-8 scalar at byte {offset}")
            b1 = payload[offset + 1]
            b2 = payload[offset + 2]
            if (
                (b1 & 0xC0) != 0x80
                or (b2 & 0xC0) != 0x80
                or (first == 0xE0 and b1 < 0xA0)
                or (first == 0xED and b1 >= 0xA0)
            ):
                raise _RawTokenizeError(f"invalid UTF-8 scalar at byte {offset}")
            scalar = ((first & 0x0F) << 12) | ((b1 & 0x3F) << 6) | (b2 & 0x3F)
            append(token_cls("scalar", offset, 3, scalar=scalar))
            offset += 3
            continue
        if 0xC2 <= first <= 0xDF:
            if offset + 2 > end_limit:
                raise _RawTokenizeError(f"truncated UTF-8 scalar at byte {offset}")
            b1 = payload[offset + 1]
            if (b1 & 0xC0) != 0x80:
                raise _RawTokenizeError(f"invalid UTF-8 scalar at byte {offset}")
            scalar = ((first & 0x1F) << 6) | (b1 & 0x3F)
            append(token_cls("scalar", offset, 2, scalar=scalar))
            offset += 2
            continue
        if 0xF0 <= first <= 0xF4:
            if offset + 4 > end_limit:
                raise _RawTokenizeError(f"truncated UTF-8 scalar at byte {offset}")
            b1 = payload[offset + 1]
            b2 = payload[offset + 2]
            b3 = payload[offset + 3]
            if (
                (b1 & 0xC0) != 0x80
                or (b2 & 0xC0) != 0x80
                or (b3 & 0xC0) != 0x80
                or (first == 0xF0 and b1 < 0x90)
                or (first == 0xF4 and b1 >= 0x90)
            ):
                raise _RawTokenizeError(f"invalid UTF-8 scalar at byte {offset}")
            scalar = (
                ((first & 0x07) << 18)
                | ((b1 & 0x3F) << 12)
                | ((b2 & 0x3F) << 6)
                | (b3 & 0x3F)
            )
            append(token_cls("scalar", offset, 4, scalar=scalar))
            offset += 4
            continue
        raise _RawTokenizeError(f"invalid UTF-8 lead byte 0x{first:02X} at {offset}")
    return tuple(tokens)


def tokenize_payload(
    payload: bytes,
    *,
    source_name: str,
    native_english: bool = False,
    strict_opcodes: bool = False,
) -> Tuple[StreamToken, ...]:
    """Tokenize one NUL-terminated UTF-8/control stream without over-reading."""

    if not isinstance(payload, bytes):
        raise ControlStreamError(f"{source_name}: payload must end in one NUL")
    try:
        return _tokenize_payload_cached(payload, bool(native_english), bool(strict_opcodes))
    except _RawTokenizeError as error:
        raise ControlStreamError(f"{source_name}: {error}") from None


ENGLISH_STORAGE_BYTES = 0x1000
LOCALIZED_TRANSFORM_OUTPUT_BYTES = 0x400
LOCALIZED_TRANSFORM_INSERTION_BYTES = 0x100
# include/localized_game_text.h: sMsgString.buffer1 is 0x555 bytes; live parent
# scratch (buffer2) begins at offset 0x555 and live output (buffer3) at 0xAAA.
ENGLISH_DECODE_CACHE_BYTES = 0x555
ENGLISH_SPECIAL_SCRATCH_BYTES = 0x555
ENGLISH_SPECIAL_OUTPUT_BYTES = 0x356
ENGLISH_TACT_BUFFER_BYTES = 0x100
# include/bmio.h: sizeof(gPlaySt.playerName) == 11 including NUL -> max 10 encoded bytes.
TACTICIAN_NAME_MAX_BYTES = 10

_SUBSTITUTION_EXTENDED_CONTROLS = frozenset((0x12, 0x13, 0x14, 0x15, 0x20, 0x22))
_SPECIAL_SUBSTITUTION_EXTENDED_CONTROLS = frozenset((0x12, 0x13, 0x14, 0x15, 0x22))
_CHAR_SUBSTITUTION_EXTENDED_CONTROLS = frozenset((0x12, 0x13, 0x14, 0x15))


def _normalize_terminator_payload(
    payload: bytes,
    tokens: Sequence[StreamToken],
) -> bytes:
    """Mirror SetMsgTerminator (src/msg.c:1148): strip trailing standalone 0x1F ([.]) tokens before NUL."""
    cut_offset: int | None = None
    for token in reversed(tokens):
        if token.kind == "end":
            continue
        if token.kind == "control" and token.control == 0x1F:
            cut_offset = token.offset
        else:
            break
    if cut_offset is None:
        return payload
    return payload[:cut_offset] + b"\x00"


def expanded_replacement_length(
    payload: bytes,
    *,
    source_name: str,
    native_english: bool = False,
    expand_tact: bool = True,
) -> int:
    """Return worst-case substituted byte length (excluding NUL) for a name replacement."""
    tokens = tokenize_payload(
        payload,
        source_name=source_name,
        native_english=native_english,
        strict_opcodes=True,
    )
    norm_payload = _normalize_terminator_payload(payload, tokens)
    raw_len = len(norm_payload) - 1
    if not expand_tact:
        return raw_len
    tact_count = sum(
        1 for token in tokens if token.kind == "extended" and token.scalar == 0x20
    )
    return raw_len + tact_count * (TACTICIAN_NAME_MAX_BYTES - 2)


ITEM_ARTICLE_NONE = "none"
ITEM_ARTICLE_INDEFINITE = "indefinite"
ITEM_ARTICLE_JUNA_FRUIT = "juna_fruit"
_ITEM_ARTICLE_VOWELS = frozenset(b"AEIOUaeiou")


def item_article_prefix_bytes(payload: bytes, article_kind: str | None) -> int:
    """Return worst-case byte growth from GetItemNameWithArticle -> InsertPrefix."""
    if not article_kind or article_kind == ITEM_ARTICLE_NONE:
        return 0
    if article_kind == ITEM_ARTICLE_JUNA_FRUIT:
        # "Some " / "some " (src/bmitem.c:118)
        return 5
    if article_kind == ITEM_ARTICLE_INDEFINITE:
        # GetStrPrefix checks str[0] after StrInsertTact (src/msg.c:GetStrPrefix).
        # A leading [Tact] (0x80 0x20) can expand to a vowel-initial player name -> "an " (3B).
        if len(payload) >= 2 and payload[0] == 0x80 and payload[1] == 0x20:
            return 3
        if payload and payload[0] in _ITEM_ARTICLE_VOWELS:
            return 3
        return 2
    raise ControlStreamError(f"unsupported item article kind {article_kind!r}")


def validate_substitution_bounds(
    payload: bytes,
    *,
    source_name: str,
    transform_output_bytes: int = LOCALIZED_TRANSFORM_OUTPUT_BYTES,
    transform_insertion_bytes: int = LOCALIZED_TRANSFORM_INSERTION_BYTES,
    english_native_buffers: bool = False,
    native_english: bool = False,
    strict_opcodes: bool = True,
    force_tact_transform: bool = False,
    force_special_transform: bool = False,
    unconditional_special_transform: bool = False,
    conditional_special_transform: bool = False,
    item_article_kind: str | None = None,
    char_substitution_max_bytes: int | None = None,
    item_substitution_max_bytes: int | None = None,
    char_raw_max_bytes: int | None = None,
    item_raw_max_bytes: int | None = None,
    char_decode_max_bytes: int | None = None,
    item_decode_max_bytes: int | None = None,
) -> int:
    """Validate worst-case post-substitution size against native transform buffers."""
    tokens = tokenize_payload(
        payload,
        source_name=source_name,
        native_english=native_english,
        strict_opcodes=strict_opcodes,
    )
    substitutions = [
        token.scalar
        for token in tokens
        if token.kind == "extended" and token.scalar in _SUBSTITUTION_EXTENDED_CONTROLS
    ]
    char_max = (
        char_substitution_max_bytes
        if char_substitution_max_bytes is not None
        else transform_insertion_bytes
    )
    item_max = (
        item_substitution_max_bytes
        if item_substitution_max_bytes is not None
        else transform_insertion_bytes
    )
    effective_char_raw = (
        char_raw_max_bytes
        if char_raw_max_bytes is not None
        else (
            char_substitution_max_bytes + 1
            if char_substitution_max_bytes is not None
            else None
        )
    )
    effective_item_raw = (
        item_raw_max_bytes
        if item_raw_max_bytes is not None
        else (
            item_substitution_max_bytes + 1
            if item_substitution_max_bytes is not None
            else None
        )
    )
    effective_char_decode = (
        char_decode_max_bytes
        if char_decode_max_bytes is not None
        else effective_char_raw
    )
    effective_item_decode = (
        item_decode_max_bytes
        if item_decode_max_bytes is not None
        else effective_item_raw
    )

    # Validate normalized insertion-buffer bounds and original pre-normalization nested
    # decode footprint separately. In native English (src/msg.c), GetStringFromIndex decodes
    # the full un-normalized replacement starting at sMsgString.buffer1 (0x555B) before
    # SetMsgTerminator runs, while the parent's buffer2 scratch (offset 0x555) and buffer3
    # output (0xAAA) are live; in localized builds, decoding writes directly into the
    # 0x100-byte insertion buffer before SetLocalizedMsgTerminator runs.
    has_char_sub = any(s in _CHAR_SUBSTITUTION_EXTENDED_CONTROLS for s in substitutions)
    has_item_sub = 0x22 in substitutions
    if has_char_sub and effective_char_raw is not None:
        char_insertion_cap = (
            ENGLISH_SPECIAL_SCRATCH_BYTES
            if english_native_buffers
            else transform_insertion_bytes
        )
        if effective_char_raw > char_insertion_cap:
            raise ControlStreamError(
                f"{source_name}: referenced character-name replacement "
                f"({effective_char_raw} raw bytes) exceeds the "
                f"0x{char_insertion_cap:X}-byte insertion buffer"
            )
    if has_item_sub and effective_item_raw is not None:
        item_insertion_cap = (
            ENGLISH_TACT_BUFFER_BYTES
            if english_native_buffers
            else transform_insertion_bytes
        )
        if effective_item_raw > item_insertion_cap:
            raise ControlStreamError(
                f"{source_name}: referenced item-name replacement "
                f"({effective_item_raw} raw bytes) exceeds the "
                f"0x{item_insertion_cap:X}-byte insertion buffer"
            )
    if has_char_sub and effective_char_decode is not None:
        char_decode_cap = (
            ENGLISH_DECODE_CACHE_BYTES
            if english_native_buffers
            else transform_insertion_bytes
        )
        if effective_char_decode > char_decode_cap:
            raise ControlStreamError(
                f"{source_name}: referenced character-name replacement "
                f"({effective_char_decode} decoded bytes) exceeds the "
                f"0x{char_decode_cap:X}-byte live decode region"
            )
    if has_item_sub and effective_item_decode is not None:
        item_decode_cap = (
            ENGLISH_DECODE_CACHE_BYTES
            if english_native_buffers
            else transform_insertion_bytes
        )
        if effective_item_decode > item_decode_cap:
            raise ControlStreamError(
                f"{source_name}: referenced item-name replacement "
                f"({effective_item_decode} decoded bytes) exceeds the "
                f"0x{item_decode_cap:X}-byte live decode region"
            )

    # SetMsgTerminator (src/msg.c:1148) runs immediately after decode and removes
    # trailing standalone 0x1F ([.]) tokens before transform/article sizing (4928776932).
    norm_payload = _normalize_terminator_payload(payload, tokens)
    norm_len = len(norm_payload)
    article_prefix_bytes = item_article_prefix_bytes(norm_payload, item_article_kind)
    # Modern HelpBox/BoxDialogue/EventBox/GetStringTextBox consumers route through
    # StringInsertSpecialPrefixIfNeeded() (src/msg.c), which returns MSG_BUFFER1 /
    # MSG_LOCALIZED_STORAGE directly whenever a payload has zero substitution tokens
    # and exceeds buffer3/transform output capacity; direct StringInsertSpecialPrefixByCtrl()
    # callers have no bypass (`unconditional_special_transform=True`) and always copy/expand
    # into the 0x356 / 0x400 transform output buffer even without substitutions.
    has_special = (
        any(scalar in _SPECIAL_SUBSTITUTION_EXTENDED_CONTROLS for scalar in substitutions)
        or unconditional_special_transform
        or (force_special_transform and bool(substitutions))
        or (conditional_special_transform and (0x20 in substitutions))
    )
    # Only actual StrInsertTact consumers (e.g. GetItemName / article-prefixed item names)
    # pass through the 0x100-byte Tact scratch/output path; ordinary Talk dialogue streams
    # [Tact] directly from GetTacticianNameString() (src/scene.c:1100-1107).
    has_tact = force_tact_transform or (article_prefix_bytes > 0)
    if not has_special and not has_tact:
        return norm_len

    if english_native_buffers:
        worst = norm_len
        if has_special:
            if norm_len > ENGLISH_SPECIAL_SCRATCH_BYTES:
                raise ControlStreamError(
                    f"{source_name}: payload ({norm_len} bytes) exceeds the "
                    f"0x{ENGLISH_SPECIAL_SCRATCH_BYTES:X}-byte transform scratch buffer"
                )
            expanded = norm_len + sum(
                (TACTICIAN_NAME_MAX_BYTES - 2)
                if scalar == 0x20
                else (
                    (char_max - 2)
                    if scalar in _CHAR_SUBSTITUTION_EXTENDED_CONTROLS
                    else (item_max - 2)
                )
                for scalar in substitutions
            )
            if expanded > ENGLISH_SPECIAL_OUTPUT_BYTES:
                raise ControlStreamError(
                    f"{source_name}: expanded substitutions ({expanded} bytes) exceed the "
                    f"0x{ENGLISH_SPECIAL_OUTPUT_BYTES:X}-byte transform output buffer"
                )
            worst = max(worst, expanded)
        if has_tact:
            if norm_len > ENGLISH_TACT_BUFFER_BYTES:
                raise ControlStreamError(
                    f"{source_name}: payload ({norm_len} bytes) exceeds the "
                    f"0x{ENGLISH_TACT_BUFFER_BYTES:X}-byte Tact transform scratch buffer"
                )
            tact_count = sum(1 for scalar in substitutions if scalar == 0x20)
            expanded = (
                norm_len
                + tact_count * (TACTICIAN_NAME_MAX_BYTES - 2)
                + article_prefix_bytes
            )
            if expanded > ENGLISH_TACT_BUFFER_BYTES:
                detail = (
                    f" (including {article_prefix_bytes}-byte article prefix)"
                    if article_prefix_bytes
                    else ""
                )
                raise ControlStreamError(
                    f"{source_name}: expanded Tact/article substitutions ({expanded} bytes{detail}) "
                    f"exceed the 0x{ENGLISH_TACT_BUFFER_BYTES:X}-byte transform buffer"
                )
            worst = max(worst, expanded)
        return worst

    expanded = norm_len + sum(
        (TACTICIAN_NAME_MAX_BYTES - 2)
        if scalar == 0x20
        else (
            (char_max - 2)
            if scalar in _CHAR_SUBSTITUTION_EXTENDED_CONTROLS
            else (item_max - 2)
        )
        for scalar in substitutions
    ) + article_prefix_bytes
    if expanded > transform_output_bytes:
        detail = (
            f" (including {article_prefix_bytes}-byte article prefix)"
            if article_prefix_bytes
            else ""
        )
        raise ControlStreamError(
            f"{source_name}: expanded substitutions ({expanded} bytes{detail}) exceed the "
            f"0x{transform_output_bytes:X}-byte transform buffer"
        )
    return expanded


def validate_final_payload_storage(
    payload: bytes,
    *,
    source_name: str,
    max_storage_bytes: int,
    dest_buffer_limit: tuple[int, str] | None = None,
    transform_output_bytes: int = LOCALIZED_TRANSFORM_OUTPUT_BYTES,
    transform_insertion_bytes: int = LOCALIZED_TRANSFORM_INSERTION_BYTES,
    english_native_buffers: bool = False,
    native_english: bool = False,
    strict_opcodes: bool = True,
    force_tact_transform: bool = False,
    force_special_transform: bool = False,
    unconditional_special_transform: bool = False,
    conditional_special_transform: bool = False,
    item_article_kind: str | None = None,
    char_substitution_max_bytes: int | None = None,
    item_substitution_max_bytes: int | None = None,
    char_raw_max_bytes: int | None = None,
    item_raw_max_bytes: int | None = None,
    char_decode_max_bytes: int | None = None,
    item_decode_max_bytes: int | None = None,
) -> Dict[str, int]:
    """Reusable final-payload storage and control-stream validator for published bytes.

    Callers (including dependent renderer/wrapping passes) must invoke this on
    the final published byte stream after any allowed wrapping or transform.
    """
    if not payload or not payload.endswith(b"\x00"):
        raise ControlStreamError(f"{source_name}: final payload must end with a NUL byte")
    tokens = tokenize_payload(
        payload,
        source_name=source_name,
        native_english=native_english,
        strict_opcodes=strict_opcodes,
    )
    if len(payload) > max_storage_bytes:
        raise ControlStreamError(
            f"{source_name}: final payload ({len(payload)} bytes) exceeds the "
            f"0x{max_storage_bytes:X}-byte storage bound"
        )
    if dest_buffer_limit is not None:
        dest_capacity, dest_source = dest_buffer_limit
        if len(payload) > dest_capacity:
            raise ControlStreamError(
                f"{source_name}: final payload ({len(payload)} bytes including NUL) exceeds "
                f"destination buffer capacity {dest_capacity} bytes (0x{dest_capacity:X}) at {dest_source}"
            )
    expanded_bytes = validate_substitution_bounds(
        payload,
        source_name=source_name,
        transform_output_bytes=transform_output_bytes,
        transform_insertion_bytes=transform_insertion_bytes,
        english_native_buffers=english_native_buffers,
        native_english=native_english,
        strict_opcodes=strict_opcodes,
        force_tact_transform=force_tact_transform,
        force_special_transform=force_special_transform,
        unconditional_special_transform=unconditional_special_transform,
        conditional_special_transform=conditional_special_transform,
        item_article_kind=item_article_kind,
        char_substitution_max_bytes=char_substitution_max_bytes,
        item_substitution_max_bytes=item_substitution_max_bytes,
        char_raw_max_bytes=char_raw_max_bytes,
        item_raw_max_bytes=item_raw_max_bytes,
        char_decode_max_bytes=char_decode_max_bytes,
        item_decode_max_bytes=item_decode_max_bytes,
    )
    return {
        "payload_bytes": len(payload),
        "expanded_bytes": expanded_bytes,
        "token_count": len(tokens),
    }


def validate_english_control_stream(
    payload: bytes,
    *,
    target_id: int,
    portrait_map: PortraitOperandMap | None = None,
    valid_face_operands: Set[int] | None = None,
    native_english: bool = True,
) -> Dict[str, int]:
    """Validate control syntax, supported opcodes, and portrait operands for English payloads."""
    name = f"English target 0x{target_id:04X}"
    tokens = tokenize_payload(
        payload,
        source_name=name,
        native_english=native_english,
        strict_opcodes=True,
    )
    faces = _face_operands(tokens)
    allowed_faces = (
        valid_face_operands
        if valid_face_operands is not None
        else (portrait_map.valid_target_operands if portrait_map is not None else frozenset())
    )
    invalid_faces = [
        operand
        for operand in faces
        if operand not in allowed_faces
    ]
    if invalid_faces:
        raise ControlStreamError(
            f"{name}: invalid FE8U FID operand(s) "
            + ", ".join(f"0x{operand:04X}" for operand in invalid_faces)
        )
    return {
        "break_talk_count": _break_talk_count(tokens),
        "face_operand_count": len(faces),
        "token_count": len(tokens),
    }


def _face_operands(tokens: Iterable[StreamToken]) -> Tuple[int, ...]:
    return tuple(
        token.argument
        for token in tokens
        if token.kind == "control" and token.control == 0x10
        and token.argument is not None
    )


def _break_talk_count(tokens: Iterable[StreamToken]) -> int:
    return sum(
        token.kind == "extended" and token.scalar == 0x04
        for token in tokens
    )


def _consecutive_newline_count(tokens: Sequence[StreamToken]) -> int:
    controls = [
        token.control
        for token in tokens
        if token.kind in ("control", "extended", "scalar")
    ]
    return sum(left == 0x01 and right == 0x01 for left, right in zip(controls, controls[1:]))


def _continuation_speakers(
    tokens: Sequence[StreamToken],
) -> Tuple[Optional[int], ...]:
    speakers: List[Optional[int]] = []
    active_slot = None
    pending_continuation = False
    for token in tokens:
        if token.kind == "extended" and token.scalar == 0x04:
            if pending_continuation:
                speakers.append(None)
            pending_continuation = True
            continue

        if token.kind == "control":
            if token.control in _TALK_SPEAKER_CONTROLS:
                active_slot = token.control
            elif token.control in _TALK_SPEAKER_RESET_CONTROLS:
                active_slot = None
            continue

        if (
            token.kind == "extended"
            and token.scalar in _TALK_TRANSPARENT_EXTENDED_CONTROLS
        ):
            continue

        if token.kind == "end":
            if pending_continuation:
                speakers.append(None)
            break

        if pending_continuation:
            speakers.append(active_slot)
            pending_continuation = False

    return tuple(speakers)


def validate_mouth_toggle_balance(payload: bytes, *, source_name: str) -> None:
    tokens = tokenize_payload(payload, source_name=source_name)
    active_offset = None
    for token in tokens:
        if token.kind == "control" and token.control == 0x16:
            active_offset = None if active_offset is not None else token.offset
            continue
        boundary = (
            token.kind == "end"
            or (
                token.kind == "extended"
                and token.scalar == 0x04
            )
            or (
                token.kind == "control"
                and token.control in _MOUTH_TOPOLOGY_BOUNDARY_CONTROLS
            )
        )
        if active_offset is not None and boundary:
            raise ControlStreamError(
                f"{source_name}: ToggleMouthMove at byte {active_offset} "
                f"is not paired before byte {token.offset}"
            )


def load_talk_font_metrics(
    locale: str,
    *,
    repo_root: Path = Path("."),
    font_metrics: SelectedFontMetrics | None = None,
) -> TalkFontMetrics:
    if font_metrics is not None:
        return TalkFontMetrics(
            locale=locale, ascii_widths=font_metrics["ascii"]["talk"],
            cjk_widths=font_metrics["localized"].get(locale, {}).get("talk", {}),
        )
    try:
        ascii_widths = _ascii_widths(repo_root, style="talk")
        if locale in ("fr", "de", "es", "it"):
            codepoint_data = (
                repo_root / "graphics/fonts/eu/eu.talk.codepoints.u32le"
            ).read_bytes()
            width_data = (
                repo_root / "graphics/fonts/eu/eu.talk.widths.u8"
            ).read_bytes()
            if len(codepoint_data) != len(width_data) * 4:
                raise ControlStreamError(
                    f"{locale}: EU talk-font codepoint/width count mismatch"
                )
            cjk_widths = {
                int.from_bytes(
                    codepoint_data[index * 4 : index * 4 + 4], "little"
                ): width
                for index, width in enumerate(width_data)
            }
        else:
            cjk_widths, _ = _cjk_widths(repo_root, locale, style="talk")
    except (EndingLayoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ControlStreamError(
            f"{locale}: runtime system-font metrics are unavailable"
        ) from error
    return TalkFontMetrics(
        locale=locale,
        ascii_widths=ascii_widths,
        cjk_widths=cjk_widths,
    )


def _is_talk_payload(tokens: Sequence[StreamToken]) -> bool:
    return any(
        token.kind == "control" and token.control in _TALK_FACE_CONTROLS
        for token in tokens
    )


def _scalar_width(scalar: int, *, metrics: TalkFontMetrics) -> int:
    if scalar < 0x20:
        return 0
    if scalar == LEGACY_SJIS_SPACE_SCALAR:
        return LEGACY_SJIS_SPACE_WIDTH
    if scalar < 0x80:
        try:
            return metrics.ascii_widths[scalar]
        except KeyError as error:
            raise ControlStreamError(
                f"{metrics.locale}: ASCII U+{scalar:04X} is absent from the system font"
            ) from error
    if scalar == 0x3000:
        return 16
    try:
        return metrics.cjk_widths[scalar]
    except KeyError as error:
        raise ControlStreamError(
            f"{metrics.locale}: U+{scalar:04X} is absent from committed system metrics"
        ) from error


def validate_talk_line_widths(
    tokens: Sequence[StreamToken],
    *,
    source_name: str,
    metrics: TalkFontMetrics,
) -> Dict[str, int]:
    if not _is_talk_payload(tokens):
        return {
            "talk_line_count": 0,
            "talk_payload_count": 0,
            "max_talk_line_width": 0,
        }

    line_width = 0
    line_scalars: List[int] = []
    line_count = 0
    max_line_width = 0
    for token in tokens:
        if token.kind == "scalar":
            assert token.scalar is not None
            line_width += _scalar_width(token.scalar, metrics=metrics)
            line_scalars.append(token.scalar)
            continue
        boundary = (
            token.kind == "end"
            or (token.kind == "extended" and token.scalar == 0x04)
            or (
                token.kind == "control"
                and token.control in _TALK_LINE_BOUNDARY_CONTROLS
            )
        )
        if not boundary:
            continue
        if line_scalars:
            line_count += 1
            max_line_width = max(max_line_width, line_width)
            if line_width > metrics.allocation_pixels:
                preview = "".join(
                    " " if scalar == LEGACY_SJIS_SPACE_SCALAR else chr(scalar)
                    for scalar in line_scalars
                )
                raise ControlStreamError(
                    f"{source_name}: talk line {preview!r} is {line_width}px, "
                    f"exceeding the {metrics.allocation_pixels}px allocation"
                )
        line_width = 0
        line_scalars = []

    return {
        "talk_line_count": line_count,
        "talk_payload_count": 1,
        "max_talk_line_width": max_line_width,
    }


def _mouth_topology(
    tokens: Sequence[StreamToken],
) -> Tuple[Tuple[Tuple[str, int], ...], Tuple[int, ...]]:
    boundaries = []
    toggle_counts = []
    toggles = 0
    for token in tokens:
        if token.kind == "control" and token.control == 0x16:
            toggles += 1
            continue
        boundary = None
        if token.kind == "end":
            boundary = ("end", 0)
        elif token.kind == "extended" and token.scalar == 0x04:
            boundary = ("extended", 0x04)
        elif (
            token.kind == "control"
            and token.control in _MOUTH_TOPOLOGY_BOUNDARY_CONTROLS
        ):
            assert token.control is not None
            boundary = ("control", token.control)
        if boundary is not None:
            boundaries.append(boundary)
            toggle_counts.append(toggles)
            toggles = 0
    return tuple(boundaries), tuple(toggle_counts)


def remap_fe8j_portrait_operands(
    payload: bytes,
    *,
    target_id: int,
    portrait_map: PortraitOperandMap,
    source_name: str,
) -> Tuple[bytes, int]:
    tokens = tokenize_payload(payload, source_name=source_name)
    output = bytearray(payload)
    changed = 0
    for token in tokens:
        if token.kind != "control" or token.control != 0x10:
            continue
        assert token.argument is not None
        source_operand = token.argument
        try:
            target_operand = portrait_map.target_overrides.get(
                (target_id, source_operand),
                portrait_map.source_to_target[source_operand],
            )
        except KeyError as error:
            raise ControlStreamError(
                f"{source_name}: unmapped FE8J FID operand 0x{source_operand:04X}"
            ) from error
        if target_operand != source_operand:
            changed += 1
        output[token.offset + 1] = target_operand & 0xFF
        output[token.offset + 2] = target_operand >> 8
    return bytes(output), changed


def validate_final_payload(
    payload: bytes,
    *,
    english_payload: bytes,
    target_id: int,
    locale: str,
    control_domain: str,
    portrait_map: PortraitOperandMap,
    talk_metrics: TalkFontMetrics,
) -> Dict[str, int]:
    name = f"{locale} target 0x{target_id:04X}"
    tokens = tokenize_payload(payload, source_name=name, strict_opcodes=True)
    english_tokens = tokenize_payload(
        english_payload, source_name=f"English target 0x{target_id:04X}", strict_opcodes=True
    )
    faces = _face_operands(tokens)
    english_faces = _face_operands(english_tokens)
    invalid_faces = [
        operand
        for operand in faces
        if operand not in portrait_map.valid_target_operands
    ]
    if invalid_faces:
        raise ControlStreamError(
            f"{name}: invalid FE8U FID operand(s) "
            + ", ".join(f"0x{operand:04X}" for operand in invalid_faces)
        )
    if locale in ("fr", "de", "es", "it"):
        face_index = 0
        for operand in faces:
            if (
                face_index < len(english_faces)
                and operand == english_faces[face_index]
            ):
                face_index += 1
        if face_index != len(english_faces):
            raise ControlStreamError(
                f"{name}: FE8U target FID operands are not preserved in order"
            )
    elif faces != english_faces:
        raise ControlStreamError(
            f"{name}: FID operands do not match FE8U target context: "
            f"{tuple(f'0x{x:04X}' for x in faces)} != "
            f"{tuple(f'0x{x:04X}' for x in english_faces)}"
        )
    speakers_after_break = _continuation_speakers(tokens)
    english_speakers_after_break = _continuation_speakers(english_tokens)
    if speakers_after_break != english_speakers_after_break:
        raise ControlStreamError(
            f"{name}: continuation speakers after BreakTalk do not match "
            "FE8U target: "
            f"{speakers_after_break} != {english_speakers_after_break}"
        )
    if locale != "en":
        validate_mouth_toggle_balance(payload, source_name=name)
    mouth_topology_comparable = 0
    if control_domain == CONTROL_DOMAIN_FE8U and locale not in (
        "fr",
        "de",
        "es",
        "it",
    ):
        localized_topology = _mouth_topology(tokens)
        english_topology = _mouth_topology(english_tokens)
        if localized_topology[0] == english_topology[0]:
            mouth_topology_comparable = 1
            if localized_topology[1] != english_topology[1]:
                raise ControlStreamError(
                    f"{name}: ToggleMouthMove topology does not match the "
                    "FE8U target control structure"
                )
    localized_double_nl = _consecutive_newline_count(tokens)
    english_double_nl = _consecutive_newline_count(english_tokens)
    if (
        locale not in ("fr", "de", "es", "it")
        and localized_double_nl > english_double_nl
    ):
        raise ControlStreamError(
            f"{name}: {localized_double_nl} consecutive-NL pair(s) exceed "
            f"English target context count {english_double_nl}"
        )
    talk_stats = validate_talk_line_widths(
        tokens,
        source_name=name,
        metrics=talk_metrics,
    )
    return {
        "break_talk_count": _break_talk_count(tokens),
        "fe8u_mouth_topology_validated_payload_count": mouth_topology_comparable,
        "face_operand_count": len(faces),
        "mouth_balance_validated_payload_count": 1,
        "token_count": len(tokens),
        **talk_stats,
    }


def _event_arrays(event_root: Path) -> Iterable[Tuple[Path, List[str]]]:
    import os

    paths: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(event_root):
        dirnames.sort()
        for filename in sorted(filenames):
            path = Path(dirpath) / filename
            if path.suffix in (".c", ".h") and path.is_file():
                paths.append(path)
    for path in paths:
        lines = path.read_text(encoding="utf-8").splitlines()
        current: Optional[List[str]] = None
        for line in lines:
            if current is None:
                if _ARRAY_START_RE.search(line):
                    current = []
                continue
            if line.strip() == "};":
                yield path, current
                current = None
                continue
            current.append(line)


_TEXT_MODE_COMMANDS = {
    "TEXTSTART": EventTextMode.TALK,
    "EvtTextStart": EventTextMode.TALK,
    "Text": EventTextMode.TALK,
    "Text_BG": EventTextMode.TALK,
    "Event_TextWithBG": EventTextMode.TALK,
    "EventScr_TextShowWithFadeIn": EventTextMode.TALK,
    "REMOVEPORTRAITS": EventTextMode.TALK_WITHOUT_PORTRAITS,
    "EvtTextStartType1": EventTextMode.TALK_WITHOUT_PORTRAITS,
    "SetBackground": EventTextMode.TALK_WITHOUT_PORTRAITS,
    "EventScr_SetBackground": EventTextMode.TALK_WITHOUT_PORTRAITS,
    "EvtTextStartType2": EventTextMode.CG,
    "_1A22": EventTextMode.CG,
    "TUTORIALTEXTBOXSTART": EventTextMode.TUTORIAL_BOX,
    "EvtTextTutorialStart": EventTextMode.TUTORIAL_BOX,
    "EvtTextStartType3": EventTextMode.TUTORIAL_BOX,
    "EventScr_Tutorial_Exec0": EventTextMode.TUTORIAL_BOX,
    "EventScr_Tutorial_Exec1": EventTextMode.TUTORIAL_BOX,
    "EventScr_FloorClearInTower": EventTextMode.TUTORIAL_BOX,
    "SOLOTEXTBOXSTART": EventTextMode.SOLO_BOX,
    "EvtTextStartType4": EventTextMode.SOLO_BOX,
    "EvtTextStartType5": EventTextMode.BOX_TYPE5,
    "_1A25": EventTextMode.BOX_TYPE5,
}
_TEXT_MODE_RE = re.compile(r"\b(" + "|".join(_TEXT_MODE_COMMANDS) + r")\b")
_CHECK_SKIP_EVBIT_RE = re.compile(r"\b(?:CHECK_EVBIT|EventCheckEvbit)\s*\(\s*(?:2|3|EV_STATE_0008)\s*\)")


_TUT_EXEC0_RE = re.compile(
    r"\bTutEventExecType0\s*\(\s*[^,]+,\s*[^,]+,\s*[^,]+,\s*"
    r"(?P<t1>0[xX][0-9A-Fa-f]+|\d+)\s*,\s*[^,]+,\s*(?P<t2>0[xX][0-9A-Fa-f]+|\d+)\s*,",
    re.DOTALL,
)
_TUT_EXEC1_RE = re.compile(
    r"\bTutEventExecType1\s*\(\s*[^,]+,\s*[^,]+,\s*(?P<t1>0[xX][0-9A-Fa-f]+|\d+)\s*,",
    re.DOTALL,
)


def _array_continuations(path: Path, lines: Sequence[str]) -> Iterable[EventContinuationModel]:
    # Extract tutorial-box macro arguments spanning multiple lines (TutEventExecType0/1).
    joined_text = "\n".join(lines)
    joined_no_comments = re.sub(r"/\*.*?\*/", "", joined_text, flags=re.DOTALL)
    joined_no_comments = re.sub(r"//[^\n]*", "", joined_no_comments)
    clean_lines = joined_no_comments.splitlines()
    results = set()
    for match in _TUT_EXEC0_RE.finditer(joined_no_comments):
        for group_name in ("t1", "t2"):
            tid = int(match.group(group_name), 0)
            if tid != 0:
                results.add((tid, "TutEventExecType0", 0, False, EventTextMode.TUTORIAL_BOX))
    for match in _TUT_EXEC1_RE.finditer(joined_no_comments):
        tid = int(match.group("t1"), 0)
        if tid != 0:
            results.add((tid, "TutEventExecType1", 0, False, EventTextMode.TUTORIAL_BOX))

    lines = clean_lines
    labels = {}
    for index, line in enumerate(lines):
        match = _LABEL_RE.search(line)
        if match:
            labels.setdefault(int(match.group(1), 0), index)

    initial = (0, None, None, 0, False, EventTextMode.TALK, EventTextMode.TALK)
    stack = [initial]
    visited = set()
    max_steps = max(64, len(lines) * 32)
    steps = 0
    while stack:
        pc, target_id, start_kind, continuations, skipped, active_mode, text_mode = stack.pop()
        state = (pc, target_id, start_kind, continuations, skipped, active_mode, text_mode)
        if state in visited:
            continue
        visited.add(state)
        steps += 1
        if steps > max_steps:
            raise ControlStreamError(f"{path}: event continuation analysis exceeded bound")
        if pc >= len(lines):
            if target_id is not None and start_kind is not None:
                results.add((target_id, start_kind, continuations, skipped, text_mode))
            continue
        line = lines[pc]
        mode_match = _TEXT_MODE_RE.search(line)
        if mode_match:
            next_mode = _TEXT_MODE_COMMANDS[mode_match.group(1)]
            if (
                next_mode != EventTextMode.TALK_WITHOUT_PORTRAITS
                and next_mode != active_mode
                and next_mode != EventTextMode.BOX_TYPE5
            ):
                if target_id is not None and start_kind is not None:
                    results.add((target_id, start_kind, continuations, skipped, text_mode))
                target_id, start_kind, continuations, skipped = None, None, 0, False
            active_mode = next_mode
        message = _MESSAGE_START_RE.search(line)
        if message:
            if target_id is not None and start_kind is not None:
                results.add((target_id, start_kind, continuations, skipped, text_mode))
            target_id = int(message.group("target"), 0)
            start_kind = message.group("kind")
            text_mode = EventTextMode.TALK if start_kind == "WM_TEXT" else active_mode
            continuations = 0
            skipped = False
        elif re.search(r"\bTEXTCONT\b", line) and target_id is not None:
            continuations += 1

        if re.search(r"\b(REMA|WM_REMOVETEXT)\b", line):
            if target_id is not None and start_kind is not None:
                results.add((target_id, start_kind, continuations, skipped, text_mode))
            target_id, start_kind, continuations, skipped = None, None, 0, False
        if re.search(r"\bENDA\b", line):
            if target_id is not None and start_kind is not None:
                results.add((target_id, start_kind, continuations, skipped, text_mode))
            continue

        goto = _GOTO_RE.search(line)
        if goto:
            destination = labels.get(int(goto.group(1), 0))
            if destination is not None:
                stack.append((
                    destination + 1, target_id, start_kind, continuations, skipped,
                    active_mode, text_mode,
                ))
            continue
        branch = _BRANCH_RE.search(line)
        if branch:
            taken_skip = None
            if pc > 0 and target_id is not None and _CHECK_SKIP_EVBIT_RE.search(lines[pc - 1]):
                if re.search(r"\bBNE\b", line):
                    taken_skip = True
                elif re.search(r"\bBEQ\b", line):
                    taken_skip = False
            destination = labels.get(int(branch.group(1), 0))
            if destination is not None:
                stack.append((
                    destination + 1, target_id, start_kind, continuations,
                    skipped or (taken_skip is True), active_mode, text_mode,
                ))
            stack.append((
                pc + 1, target_id, start_kind, continuations,
                skipped or (taken_skip is False), active_mode, text_mode,
            ))
            continue
        stack.append((
            pc + 1, target_id, start_kind, continuations, skipped, active_mode, text_mode,
        ))

    for target_id, start_kind, continuations, skipped, text_mode in sorted(results):
        yield EventContinuationModel(
            target_id=target_id,
            start_kind=start_kind,
            continuation_count=continuations,
            source_path=path.as_posix(),
            dialogue_skipped=skipped,
            text_mode=text_mode,
        )


def build_event_continuation_models(
    event_root: Path = DEFAULT_EVENT_ROOT,
) -> Mapping[int, Tuple[EventContinuationModel, ...]]:
    by_target: Dict[int, List[EventContinuationModel]] = {}
    for path, lines in _event_arrays(event_root):
        for model in _array_continuations(path, lines):
            by_target.setdefault(model.target_id, []).append(model)
    return {
        target_id: tuple(
            sorted(
                {
                    (
                        model.start_kind,
                        model.continuation_count,
                        model.source_path,
                        model.dialogue_skipped,
                        model.text_mode,
                    ): model
                    for model in models
                }.values(),
                key=lambda model: (
                    model.start_kind,
                    model.continuation_count,
                    model.source_path,
                    model.dialogue_skipped,
                    int(model.text_mode),
                ),
            )
        )
        for target_id, models in by_target.items()
    }


def validate_event_continuations(
    *,
    english_payloads: Sequence[bytes],
    localized_payloads: Mapping[str, Sequence[Optional[bytes]]],
    event_root: Path = DEFAULT_EVENT_ROOT,
    models: Optional[Mapping[int, Tuple[EventContinuationModel, ...]]] = None,
    native_english: bool = False,
) -> Dict[str, int]:
    if models is None:
        models = build_event_continuation_models(event_root)
    checked = 0
    for target_id, target_models in sorted(models.items()):
        if target_id >= len(english_payloads):
            if all(
                is_dynamic_event_message(model.start_kind, target_id)
                for model in target_models
            ):
                continue
            raise ControlStreamError(
                f"event message target 0x{target_id:04X} is outside the active "
                f"message set of {len(english_payloads)} targets"
            )
        english_tokens = tokenize_payload(
            english_payloads[target_id],
            source_name=f"English target 0x{target_id:04X}",
            native_english=native_english,
            strict_opcodes=native_english,
        )
        english_breaks = _break_talk_count(english_tokens)
        for model in target_models:
            if model.dialogue_skipped:
                compatible = model.continuation_count <= english_breaks
            elif model.start_kind == "WM_TEXT":
                compatible = english_breaks in (
                    model.continuation_count,
                    model.continuation_count + 1,
                )
            else:
                compatible = english_breaks == model.continuation_count
            if not compatible:
                raise ControlStreamError(
                    f"English target 0x{target_id:04X}: {english_breaks} "
                    f"BreakTalk(s) incompatible with {model.start_kind} "
                    f"TEXTCONT count {model.continuation_count} in "
                    f"{model.source_path}"
                )
        for locale, payloads in sorted(localized_payloads.items()):
            payload = payloads[target_id]
            if payload is None:
                continue
            localized_breaks = _break_talk_count(
                tokenize_payload(
                    payload, source_name=f"{locale} target 0x{target_id:04X}"
                )
            )
            if localized_breaks != english_breaks:
                raise ControlStreamError(
                    f"{locale} target 0x{target_id:04X}: {localized_breaks} "
                    f"BreakTalk(s) != FE8U target count {english_breaks}"
                )
        checked += 1
    return {
        "modeled_target_count": checked,
        "model_count": sum(len(value) for value in models.values()),
    }
