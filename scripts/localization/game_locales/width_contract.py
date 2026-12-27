"""Typed width limits and deterministic CJK/Latin-safe line breaking.

The catalog's source controls are part of the FE8 ABI.  This module therefore
never rewrites a control token, and only emits the existing ``[NL]`` byte
(``0x01``) between two visible scalars.  It is deliberately shared by the
catalog generator and its CI validation path so a generated catalog cannot
pass with a different interpretation from the line-break tool.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Dict, Iterable, Mapping, Sequence, Tuple

if TYPE_CHECKING:
    from scripts.localization.game_catalog.compiled_fonts import SelectedFontMetrics
    from scripts.localization.game_catalog.control_streams import (
        EventContinuationModel,
        StreamToken,
    )

from scripts.localization.legacy_spacing import (
    LEGACY_SJIS_SPACE_SCALAR,
    LEGACY_SJIS_SPACE_WIDTH,
)

from .ending_metrics import EndingLayoutError, _ascii_widths, _cjk_widths
from .fixed_width_labels import SURFACES, _message_ids


DEFAULT_WIDTH_REGISTRY_PATH = Path("texts/locales/mapping/text_width_contexts.json")
_CONTROL_TOKEN_RE = re.compile(r"\[CTRL:([0-9A-F]{4})\]")
_CJK_OPENING_PUNCTUATION = frozenset("([<{「『（［｛〈《【〔〖〘〚“‘")
_CJK_CLOSING_PUNCTUATION = frozenset(")]}>，、。．！？：；％）］｝〉》、】【〕〗〙〛”’")

# Exact SHA-256 digests of the 4 immutable vanilla FE8U English tutorial-box
# payloads that exceed 192px in the original ROM. Never exempt by catalog
# cardinality: any modified or custom box string must satisfy the 192px limit.
CANONICAL_ENGLISH_BOX_OVERFLOW_SHA256: Mapping[int, str] = {
    0x08DD: "0dd4620950865ceaf2da092a71bd716073e373df208337902fc8b3e0ed1f7f23",
    0x08DF: "561588ff27f98118ae6d7736a389447b49b05185be86581ef6ec6632622b3830",
    0x08E5: "8d1e9467bec283c3fb8496c181e9891c4e5462a694ce77b391c8be669923f0ed",
    0x0BCA: "531e1f9fa1bf028e392dc99a121f5d5016981be4ee39c5716749ffb563097082",
}


class TextWidthContractError(ValueError):
    """Raised when a catalog string has no safe, in-bounds rendering layout."""


class TextRenderer(str, Enum):
    TEXT = "text"
    HELPBOX = "helpbox"
    TALK = "talk"
    BOX = "box"
    BOX_MEASURE = "box_dimensions"
    CG = "cg"
    CG_MEASURE = "cg_box_dimensions"
    SUBTITLE = "subtitle"


# Native renderers with fixed compiled glyph tables regardless of a project
# registry's context style override:
# - TEXT: default System font (src/fontgrp.c InitText / Text_DrawString); explicit
#   Talk-font Text callers (SetTextFontGlyphs(1)) pass style="talk" explicitly.
# - TALK: src/scene.c:341 (InitTalk)
# - BOX / BOX_MEASURE: src/helpbox.c:1499,1604,2215 (explicit style="system" still
#   preserves inherited-font premeasurement)
# - HELPBOX: src/statscreen.c:2060,2132; src/helpbox.c:511,713
# - CG / CG_MEASURE: src/cgtext.c:302,354,543,759,877 (CgText_Init)
# - SUBTITLE: src/bb.c:40 (InitSubtitleHelpText)
_NATIVE_RENDERER_DEFAULT_STYLE: Mapping[TextRenderer, str] = {
    TextRenderer.TEXT: "system",
    TextRenderer.HELPBOX: "talk",
    TextRenderer.TALK: "talk",
    TextRenderer.BOX: "talk",
    TextRenderer.BOX_MEASURE: "talk",
    TextRenderer.CG: "talk",
    TextRenderer.CG_MEASURE: "talk",
    TextRenderer.SUBTITLE: "talk",
}


# Native struct Text.x is u8 (include/fontgrp.h); drawing past x=255 wraps modulo 256.
_TEXT_CURSOR_MAX = 255

# Hard native frame/viewport pixel limits enforced by C renderers regardless of
# any wider project game-width-registry policy override:
# - BOX: src/helpbox.c ApplyBoxDialoguePosition & PutBoxDialogueBoxSprites clamp to 0xC0 (192px).
# - HELPBOX: src/helpbox.c DisplayHelpBoxObj clamps to 0xC0 (192px).
# - TALK: src/scene.c InitTalk allocates 30 tiles (240px) per active talk line.
# - CG: src/cgtext.c renders inside the 30-tile (240px) GBA screen viewport
#   (EventText_StartCgTextMsg additionally fixes width=0x14 = 160px on its requirement).
# - TEXT: default 30-tile (240px) viewport when no explicit allocation width is set.
_RENDERER_NATIVE_MAX_PIXELS: Mapping[TextRenderer, int] = {
    TextRenderer.BOX: 192,
    TextRenderer.HELPBOX: 192,
    TextRenderer.TALK: 240,
    TextRenderer.CG: 240,
    TextRenderer.TEXT: 240,
}


def _effective_requirement_max_pixels(
    item: "RendererRequirement", context: "WidthContext"
) -> int:
    """Bound registry width policy by the requirement's and renderer's native capacity."""
    native_cap = _RENDERER_NATIVE_MAX_PIXELS.get(item.renderer)
    if item.max_pixels is not None:
        limit = item.max_pixels
        if native_cap is not None and item.renderer in (
            TextRenderer.BOX,
            TextRenderer.HELPBOX,
            TextRenderer.TALK,
            TextRenderer.CG,
        ):
            limit = min(limit, native_cap)
        elif item.renderer == TextRenderer.TEXT:
            limit = min(limit, _TEXT_CURSOR_MAX)
        return limit
    limit = context.max_pixels
    if native_cap is not None:
        limit = min(limit, native_cap)
    return limit


@dataclass(frozen=True)
class RendererRequirement:
    context: str
    renderer: TextRenderer
    style: str
    sources: Tuple[str, ...]
    measure_only: bool = False
    max_pixels: int | None = None
    max_lines: int | None = None
    cg_auto_size: bool = False
    strict_ascii_glyphs: bool = False
    cg_box_height: int | None = None
    strlen_sized: bool = False
    bytewise_ascii: bool = False
    dynamic_allocs: Tuple[
        Tuple[str, Tuple[str, ...], int, int, int, Tuple[str, ...], int], ...
    ] = ()
    box_clear_rows: int | None = None
    box_nl2_clear_rows: int | None = None
    box_initial_page_rows: int | None = None
    cg_auto_right_anchors: Tuple[Tuple[int, int], ...] = ()
    cg_box_width: int | None = None


def _tokenize_payload(
    payload: bytes, *, source_name: str, native_english: bool = False
):
    """Import lazily: game_catalog.__init__ imports build, which imports us."""

    from scripts.localization.game_catalog.control_streams import tokenize_payload

    return tokenize_payload(
        payload, source_name=source_name, native_english=native_english
    )


def _event_models(event_root: Path):
    from scripts.localization.game_catalog.control_streams import (
        build_event_continuation_models,
    )

    return build_event_continuation_models(event_root)


@dataclass(frozen=True)
class WidthContext:
    name: str
    style: str
    max_pixels: int
    allow_generated_wrap: bool
    source: str


@dataclass(frozen=True)
class WidthRegistry:
    path: Path
    contexts: Mapping[str, WidthContext]
    default_context: str
    ending_context: str
    fixed_context: str
    subtitle_context: str
    talk_context: str
    box_context: str
    cg_context: str
    schema_sha256: str


@dataclass(frozen=True)
class WidthMetrics:
    locale: str
    style: str
    ascii_widths: Mapping[int, int]
    cjk_widths: Mapping[int, int]
    native_english: bool | None = None

    @property
    def is_native_english(self) -> bool:
        return (self.locale == "en") if self.native_english is None else self.native_english


def _canonical_json_bytes(data: Any) -> bytes:
    return (
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")


def load_width_registry(path: Path = DEFAULT_WIDTH_REGISTRY_PATH) -> WidthRegistry:
    """Load the maintained UI/scene width policy and reject schema drift."""

    path = Path(path)
    try:
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise TextWidthContractError(
            f"{path}: width context registry is unavailable or invalid"
        ) from error
    if raw != _canonical_json_bytes(data):
        raise TextWidthContractError(f"{path}: registry JSON must be canonical")
    if (
        not isinstance(data, dict)
        or data.get("kind") != "fe8u-text-width-context-registry"
        or data.get("schema_version") != 2
        or not isinstance(data.get("contexts"), dict)
        or not isinstance(data.get("classification"), dict)
    ):
        raise TextWidthContractError(f"{path}: registry schema is invalid")

    contexts: Dict[str, WidthContext] = {}
    for name, record in data["contexts"].items():
        if (
            not isinstance(name, str)
            or not isinstance(record, dict)
            or set(record) != {
                "allow_generated_wrap",
                "max_pixels",
                "source",
                "style",
            }
            or record["style"] not in ("system", "talk")
            or not isinstance(record["max_pixels"], int)
            or not 1 <= record["max_pixels"] <= 240
            or not isinstance(record["allow_generated_wrap"], bool)
            or not isinstance(record["source"], str)
            or not record["source"]
        ):
            raise TextWidthContractError(f"{path}: context {name!r} is invalid")
        contexts[name] = WidthContext(
            name=name,
            style=record["style"],
            max_pixels=record["max_pixels"],
            allow_generated_wrap=record["allow_generated_wrap"],
            source=record["source"],
        )

    classification = data["classification"]
    required = {
        "box_event_context",
        "cg_event_context",
        "default_context",
        "ending_context",
        "fixed_label_context",
        "subtitle_help_context",
        "talk_event_context",
    }
    if set(classification) != required:
        raise TextWidthContractError(f"{path}: classification keys drifted")
    for name, value in classification.items():
        if not isinstance(value, str) or value not in contexts:
            raise TextWidthContractError(
                f"{path}: classification {name!r} references no context"
            )
    if data.get("policy") != {
        "all_targets_must_be_classified": True,
        "default_context_is_conservative_30_tile_system_text": True,
        "explicit_controls_are_preserved": True,
        "unmapped_runtime_usage_is_not_silently_exempted": True,
    }:
        raise TextWidthContractError(f"{path}: policy drifted")

    return WidthRegistry(
        path=path,
        contexts=contexts,
        default_context=classification["default_context"],
        ending_context=classification["ending_context"],
        fixed_context=classification["fixed_label_context"],
        subtitle_context=classification["subtitle_help_context"],
        talk_context=classification["talk_event_context"],
        box_context=classification["box_event_context"],
        cg_context=classification["cg_event_context"],
        schema_sha256=hashlib.sha256(raw).hexdigest(),
    )


def load_width_metrics(
    repo_root: Path,
    *,
    locale: str,
    style: str,
    font_metrics: SelectedFontMetrics | None = None,
    native_english: bool | None = None,
) -> WidthMetrics:
    """Read exactly the VWF assets that the selected runtime font uses."""

    try:
        if font_metrics is None:
            ascii_widths = _ascii_widths(repo_root, style=style)
            if locale == "en":
                cjk_widths: Mapping[int, int] = {}
            elif locale in ("fr", "de", "es", "it"):
                codepoint_data = (
                    repo_root / f"graphics/fonts/eu/eu.{style}.codepoints.u32le"
                ).read_bytes()
                width_data = (
                    repo_root / f"graphics/fonts/eu/eu.{style}.widths.u8"
                ).read_bytes()
                if len(codepoint_data) != len(width_data) * 4:
                    raise TextWidthContractError(
                        f"{locale}/{style}: EU codepoint/width count mismatch"
                    )
                cjk_widths = {
                    int.from_bytes(codepoint_data[index * 4 : index * 4 + 4], "little"): width
                    for index, width in enumerate(width_data)
                }
            else:
                cjk_widths = _cjk_widths(repo_root, locale, style=style)[0]
        else:
            ascii_widths = font_metrics["ascii"][style]
            cjk_widths = {} if locale == "en" else font_metrics["localized"][locale][style]
    except (
        EndingLayoutError,
        OSError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        KeyError,
    ) as error:
        raise TextWidthContractError(
            f"{locale}/{style}: runtime VWF metrics are unavailable"
        ) from error
    return WidthMetrics(
        locale=locale,
        style=style,
        ascii_widths=ascii_widths,
        cjk_widths=cjk_widths,
        native_english=native_english,
    )


def _scalar_width(
    scalar: int,
    metrics: WidthMetrics,
    *,
    renderer: TextRenderer | None = None,
) -> int:
    if scalar < 0x20:
        return 0
    if scalar == LEGACY_SJIS_SPACE_SCALAR:
        if not metrics.is_native_english or renderer in (None, TextRenderer.TALK):
            return LEGACY_SJIS_SPACE_WIDTH
        if renderer == TextRenderer.TEXT:
            # Non-UTF-8 Text_DrawStringASCII (src/fontgrp.c:1196-1204) draws 0x81 and 0x40
            # as two raw bytes via glyphs[b] ?? glyphs['?'] rather than a Talk 6px space.
            def _fallback_w(b: int) -> int:
                if b in metrics.ascii_widths:
                    return metrics.ascii_widths[b]
                if 0x3F in metrics.ascii_widths:
                    return metrics.ascii_widths[0x3F]
                raise TextWidthContractError(
                    f"{metrics.locale}/{metrics.style}: fallback glyph '?' (U+003F) "
                    "is absent from the runtime font"
                )
            return _fallback_w(0x81) + _fallback_w(0x40)
        # Non-Talk native premeasurement (GetStringTextLenASCII) indexes glyphs[0x81] directly
        # without a NULL guard; require both 0x81 and 0x40 in the selected native font.
        return _scalar_width(0x81, metrics) + _scalar_width(0x40, metrics)
    if (scalar < 0x80 or metrics.is_native_english) and scalar in metrics.ascii_widths:
        return metrics.ascii_widths[scalar]
    if scalar < 0x80:
        raise TextWidthContractError(
            f"{metrics.locale}/{metrics.style}: ASCII U+{scalar:04X} "
            "is absent from the runtime font"
        )
    if scalar == 0x3000 and not metrics.is_native_english:
        return 16
    if metrics.locale == "en":
        raise TextWidthContractError(
            f"{metrics.locale}/{metrics.style}: native glyph U+{scalar:04X} "
            "is absent from the runtime font"
        )
    try:
        return metrics.cjk_widths[scalar]
    except KeyError as error:
        raise TextWidthContractError(
            f"{metrics.locale}/{metrics.style}: U+{scalar:04X} "
            "is absent from the runtime font"
        ) from error


def _visible_scalar(token) -> bool:
    return token.kind == "scalar" and token.scalar is not None


def _hard_line_boundary(token, *, renderer: TextRenderer = TextRenderer.TEXT) -> bool:
    return (
        token.kind == "end"
        or (token.kind == "control" and (
            token.control == 0x01
            or (
                renderer not in (TextRenderer.TEXT, TextRenderer.HELPBOX, TextRenderer.SUBTITLE)
                and token.control == 0x02
            )
            or (
                renderer in (TextRenderer.BOX_MEASURE, TextRenderer.CG_MEASURE)
                and token.control == 0x03
            )
            or (renderer == TextRenderer.TALK and token.control == 0x15)
            or (
                renderer in (TextRenderer.BOX_MEASURE, TextRenderer.CG_MEASURE)
                and token.control in (0x18, 0x19)
            )
            or (
                renderer in (TextRenderer.BOX, TextRenderer.BOX_MEASURE)
                and token.control in (0x12, 0x13, 0x14)
            )
        ))
        or (renderer == TextRenderer.TALK and token.kind == "extended" and token.scalar == 0x04)
    )


# InitSpriteText sets th->tile_width = 32 (src/fontgrp.c:1297), so StartYesNoChoice
# passes limit = th->tile_width * 8 = 256 to GetYesNoChoiceLabelLayout (src/cgtext.c:1707).
_SPRITE_TEXT_TILE_WIDTH_PX = 32 * 8


def yes_no_choice_post_cursor(
    first_width: int,
    second_width: int,
    *,
    limit: int = _SPRITE_TEXT_TILE_WIDTH_PX,
) -> int:
    """Return Text.x cursor left by StartYesNoChoiceWithLimit (src/cgtext.c)."""
    first_x = 16
    step = max(40, first_width + 18)
    second_x = first_x + step
    right = second_x + second_width
    if right > limit:
        first_x -= right - limit
        if first_x < 0:
            first_x = 0
        second_x = first_x + step
        right = second_x + second_width
        if right > limit:
            step = max(first_width + 8, limit - first_x - second_width)
            second_x = first_x + step
    return second_x + second_width


def _effective_choice_post_cursor(choice_post_cursor: int | None) -> int:
    if choice_post_cursor is not None:
        return choice_post_cursor
    return yes_no_choice_post_cursor(0, 0)


def _renderer_line_boundaries(
    tokens: Sequence[StreamToken], renderer: TextRenderer,
) -> frozenset[int]:
    boundaries = set()
    active_speaker = None
    # Track all reachable Talk (bubble_open, bubble_speaker) states so substitution
    # expansions update bubble ownership while preserving possible empty replacements
    # (src/scene.c:TalkInterpret, 4936581087).
    states: set[tuple[bool, int | None]] = {(False, None)}
    pending_selection = None
    for token in tokens:
        if _hard_line_boundary(token, renderer=renderer):
            boundaries.add(token.offset)
        if renderer != TextRenderer.TALK:
            continue
        if token.kind == "control" and token.control is not None:
            if 0x08 <= token.control <= 0x0F:
                active_speaker = token.control - 8
                pending_selection = token.offset
            elif token.control == 0x11:
                if all(b_open and active_speaker == b_spk for b_open, b_spk in states):
                    boundaries.add(token.offset)
                states = {
                    (False, None) if (b_open and active_speaker == b_spk) else (b_open, b_spk)
                    for b_open, b_spk in states
                }
            elif token.control == 0x15:
                states = {(False, None)}
        elif (
            token.kind == "extended"
            and token.scalar is not None
            and 0x0A <= token.scalar <= 0x11
        ):
            # Talk face-move controls (0x80 0x0A..0x11) change activeFace (src/scene.c:1126-1127,2434-2443).
            active_speaker = token.scalar - 0x0A
            pending_selection = token.offset
        elif _visible_scalar(token):
            if (
                pending_selection is not None
                and all(not b_open or active_speaker != b_spk for b_open, b_spk in states)
            ):
                boundaries.add(pending_selection)
            states = {(True, active_speaker)}
            pending_selection = None
        elif _is_substitution_token(token):
            if not _talk_substitution_can_be_empty(token):
                if (
                    pending_selection is not None
                    and all(not b_open or active_speaker != b_spk for b_open, b_spk in states)
                ):
                    boundaries.add(pending_selection)
                states = {(True, active_speaker)}
                pending_selection = None
            else:
                if pending_selection is not None and states == {(False, None)}:
                    boundaries.add(pending_selection)
                states = states | {(True, active_speaker)}
    return frozenset(boundaries)


def _ends_rendering(token, renderer: TextRenderer) -> bool:
    return token.kind == "end" or (
        renderer == TextRenderer.BOX_MEASURE
        and token.kind == "control"
        and token.control in (0x12, 0x13, 0x14)
    )


def _caret_padding(token, renderer: TextRenderer) -> int:
    if token.kind != "control" or token.control is None:
        return 0
    if (
        renderer in (
            TextRenderer.BOX,
            TextRenderer.BOX_MEASURE,
            TextRenderer.CG,
            TextRenderer.CG_MEASURE,
        )
        and token.control == 0x03
    ):
        return 8
    return 0


def _inline_control_advance(
    token,
    renderer: TextRenderer,
    *,
    talk_choice_advance: int = 0x80,
    talk_yes_no_advance: int | None = None,
    talk_buy_sell_advance: int | None = None,
) -> int:
    """Return permanent line-width advance added by engine controls (src/scene.c:GetStrTalkLenUtf8)."""
    if renderer != TextRenderer.TALK or token.kind != "control" or token.control is None:
        return 0
    if token.control == 0x03:  # [A]
        return 12
    if token.control in (0x18, 0x19):  # [Yes]/[No]
        return max(0x80, talk_choice_advance if talk_yes_no_advance is None else talk_yes_no_advance)
    if token.control in (0x1A, 0x1B):  # [BuySell]/[ShopContinue]
        return max(0x80, talk_choice_advance if talk_buy_sell_advance is None else talk_buy_sell_advance)
    return 0


@dataclass(frozen=True)
class SubstitutionBounds:
    """Worst-case rendered widths and replacement glyph sets for dynamic text substitutions."""
    tact_px: int = 0
    item_px: int = 0
    char_px: int = 0
    number_px: int = 0
    tact_scalars: Tuple[int, ...] = ()
    item_scalars: Tuple[int, ...] = ()
    char_scalars: Tuple[int, ...] = ()
    number_scalars: Tuple[int, ...] = ()
    tact_px_by_renderer: Tuple[Tuple[TextRenderer, int], ...] = ()
    item_px_by_renderer: Tuple[Tuple[TextRenderer, int], ...] = ()
    char_px_by_renderer: Tuple[Tuple[TextRenderer, int], ...] = ()
    # Exact correlated `(CG_MEASURE width, CG draw width)` pairs for auto-sized CG
    # validation (4960935509), preserving cross-locale replacements where drawing
    # advances wider than GetCgTextBoxDimensions measures.
    cg_tact_states: Tuple[Tuple[int, int], ...] = ()
    cg_item_states: Tuple[Tuple[int, int], ...] = ()
    cg_char_states: Tuple[Tuple[int, int], ...] = ()

    def tact_width_for(self, renderer: TextRenderer | None) -> int:
        if renderer is not None and self.tact_px_by_renderer:
            for bound_renderer, width in self.tact_px_by_renderer:
                if bound_renderer == renderer:
                    return width
        return self.tact_px

    def item_width_for(self, renderer: TextRenderer | None) -> int:
        if renderer is not None and self.item_px_by_renderer:
            for bound_renderer, width in self.item_px_by_renderer:
                if bound_renderer == renderer:
                    return width
        return self.item_px

    def char_width_for(self, renderer: TextRenderer | None) -> int:
        if renderer is not None and self.char_px_by_renderer:
            for bound_renderer, width in self.char_px_by_renderer:
                if bound_renderer == renderer:
                    return width
        return self.char_px


_C_COMMENT_OR_STRING_RE = re.compile(
    r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|//[^\n]*|/\*.*?\*/',
    re.DOTALL,
)
_C_STRING_LITERAL_RE = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
_C_STRING_GROUP_RE = re.compile(
    r'(?:"(?:[^"\\\n]|\\.)*"(?:\s*"(?:[^"\\\n]|\\.)*")*)'
)
_TACTICIAN_GRID_RE = re.compile(
    r'(?:static\s+)?const\s+char\s+(sTacticianGrid(?:Ja|ZhHans)[A-Za-z0-9_]+)\[\]\s*=\s*'
    r'((?:\s*"(?:[^"\\\n]|\\.)*")+)[\s;]*'
)
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_OCT_DIGITS = frozenset("01234567")
_SIMPLE_C_ESCAPES: Mapping[str, int] = {
    "a": 0x07,
    "b": 0x08,
    "f": 0x0C,
    "n": 0x0A,
    "r": 0x0D,
    "t": 0x09,
    "v": 0x0B,
    "\\": 0x5C,
    "'": 0x27,
    '"': 0x22,
    "?": 0x3F,
}


def _strip_c_comments_preserving_strings(source: str) -> str:
    return _C_COMMENT_OR_STRING_RE.sub(
        lambda m: m.group(0) if m.group(0)[0] in ('"', "'") else " ",
        source,
    )


def _unescape_c_string_literal_bytes(raw_inner: str) -> bytes:
    """Decode one C string literal body (without quotes) into its compiled UTF-8 byte sequence."""
    buf = bytearray()
    pos = 0
    length = len(raw_inner)
    while pos < length:
        ch = raw_inner[pos]
        if ch != "\\":
            buf.extend(ch.encode("utf-8"))
            pos += 1
            continue
        pos += 1
        if pos >= length:
            break
        esc = raw_inner[pos]
        simple_val = _SIMPLE_C_ESCAPES.get(esc)
        if simple_val is not None:
            buf.append(simple_val)
            pos += 1
        elif esc == "u" and pos + 5 <= length and all(
            c in _HEX_DIGITS for c in raw_inner[pos + 1 : pos + 5]
        ):
            cp = int(raw_inner[pos + 1 : pos + 5], 16)
            if not (0xD800 <= cp <= 0xDFFF):
                buf.extend(chr(cp).encode("utf-8"))
            pos += 5
        elif esc == "U" and pos + 9 <= length and all(
            c in _HEX_DIGITS for c in raw_inner[pos + 1 : pos + 9]
        ):
            cp = int(raw_inner[pos + 1 : pos + 9], 16)
            if 0 <= cp <= 0x10FFFF and not (0xD800 <= cp <= 0xDFFF):
                buf.extend(chr(cp).encode("utf-8"))
            pos += 9
        elif esc == "x":
            pos += 1
            start = pos
            while pos < length and raw_inner[pos] in _HEX_DIGITS:
                pos += 1
            if pos > start:
                buf.append(int(raw_inner[start:pos], 16) & 0xFF)
        elif esc in _OCT_DIGITS:
            start = pos
            while pos < length and pos - start < 3 and raw_inner[pos] in _OCT_DIGITS:
                pos += 1
            buf.append(int(raw_inner[start:pos], 8) & 0xFF)
        else:
            buf.extend(esc.encode("utf-8"))
            pos += 1
    return bytes(buf)


def _decode_c_string_literals(literals_src: str, *, errors: str = "strict") -> str:
    """Concatenate adjacent C string literals, truncate at first NUL, and decode UTF-8."""
    raw = b"".join(
        _unescape_c_string_literal_bytes(chunk)
        for chunk in _C_STRING_LITERAL_RE.findall(literals_src)
    )
    nul_pos = raw.find(b"\x00")
    if nul_pos >= 0:
        raw = raw[:nul_pos]
    return raw.decode("utf-8", errors=errors)


def _extract_source_tactician_grids(
    source: str,
    prefixes: Sequence[str],
) -> list[Tuple[str, str]]:
    """Extract and C-unescape static CJK tactician grids from C source (standalone fallback)."""
    cleaned = _strip_c_comments_preserving_strings(source)
    grids: list[Tuple[str, str]] = []
    for name, literals in _TACTICIAN_GRID_RE.findall(cleaned):
        if not any(name.startswith(pref) for pref in prefixes):
            continue
        grids.append((name, _decode_c_string_literals(literals)))
    return grids
# include/bmio.h & src/bmio.c:TrySetTacticianName: sizeof(playerName) - 1 = 10 encoded bytes.
_TACTICIAN_NAME_MAX_BYTES = 10
_GOLD_NUMBER_MAX_DIGITS = 6
# src/cgtext.c:CgText_DrawNameBox centers [SetName]...[NL] with GetStringTextCenteredPos(48, buf)
# and stores the result in unsigned Text.x; >48px wraps to 255 and draws out-of-bounds.
# CgText_CopyName copies into CG_TEXT_NAME_BUFFER_CAPACITY (0x100) -> max 255 payload bytes.
_CG_NAME_BOX_MAX_PIXELS = 48
_CG_NAME_BOX_MAX_BYTES = 255


def _split_cg_name_prefix(
    payload: bytes,
    *,
    native_english: bool = False,
    source_name: str = "CG payload",
) -> Tuple[bytes | None, bytes, bytes]:
    """Split a leading [SetName]...[NL] segment on token boundaries matching CgText_CopyName.

    Raises TextWidthContractError when a leading [SetName] lacks a terminating [NL],
    exceeds CG_TEXT_NAME_BUFFER_CAPACITY - 1 (255 bytes), or contains controls
    unsupported by GetStringTextCenteredPos / Text_InsertDrawString.
    Returns (name_payload_or_None, raw_prefix_bytes, body_payload).
    """
    tokens = _tokenize_payload(
        payload, source_name=source_name, native_english=native_english
    )
    if not tokens or tokens[0].kind != "extended" or tokens[0].scalar != 0x23:
        return None, b"", payload
    name_start = tokens[0].offset + tokens[0].length
    for token in tokens[1:]:
        if token.kind == "control" and token.control == 0x01:
            nl_off = token.offset
            nl_end = token.offset + token.length
            if nl_off - name_start > _CG_NAME_BOX_MAX_BYTES:
                raise TextWidthContractError(
                    f"{source_name}: [SetName] prefix ({nl_off - name_start} bytes) exceeds "
                    f"{_CG_NAME_BOX_MAX_BYTES}-byte CG name buffer capacity"
                )
            return payload[name_start:nl_off] + b"\x00", payload[:nl_end], payload[nl_end:]
        if token.kind == "end":
            break
        if token.kind == "control" or (token.kind == "extended" and token.scalar != 0x20):
            raise TextWidthContractError(
                f"{source_name}: unsupported control token inside [SetName] prefix"
            )
    raise TextWidthContractError(
        f"{source_name}: unterminated [SetName] prefix missing terminating [NL]"
    )


def _tactician_cjk_grid_scalars(
    repo_root: Path,
    cjk_locales: Iterable[str],
    *,
    compiled_tactician_grids: Mapping[str, Any] | None = None,
) -> Tuple[int, ...]:
    """Read reachable CJK tactician grid scalars from compiled ELF data (or unescaped C source)."""
    cjk_sources = tuple(sorted({loc for loc in cjk_locales if loc in ("ja", "zh-Hans")}))
    if not cjk_sources:
        return ()
    scalars: set[int] = set()
    fallback_locales: list[str] = []
    for loc in cjk_sources:
        if compiled_tactician_grids is not None and loc in compiled_tactician_grids:
            for _name, text in compiled_tactician_grids[loc]:
                for ch in str(text):
                    scalars.add(ord(ch))
        else:
            fallback_locales.append(loc)
    if fallback_locales:
        tact_path = repo_root / "src/sio_tactician.c"
        if tact_path.is_file():
            source = tact_path.read_text(encoding="utf-8")
            prefixes = tuple(
                "sTacticianGridJa" if loc == "ja" else "sTacticianGridZhHans"
                for loc in fallback_locales
            )
            for _name, text in _extract_source_tactician_grids(source, prefixes):
                for ch in text:
                    scalars.add(ord(ch))
    return tuple(sorted(scalars))


def _tactician_grid_scalars(
    repo_root: Path,
    locale: str,
    *,
    enabled_locales: Iterable[str] | None = None,
    compiled_tactician_grids: Mapping[str, Any] | None = None,
) -> Tuple[int, ...]:
    if locale not in ("ja", "zh-Hans"):
        return _tactician_ascii_scalars(
            repo_root, compiled_tactician_grids=compiled_tactician_grids
        )
    # In multi-locale CJK builds, gPlaySt.playerName persists across runtime locale
    # switches, so any enabled CJK locale's name-entry grid is a reachable [Tact] input.
    cjk_sources = (
        tuple(sorted({loc for loc in enabled_locales if loc in ("ja", "zh-Hans")} | {locale}))
        if enabled_locales is not None
        else (locale,)
    )
    return _tactician_cjk_grid_scalars(
        repo_root, cjk_sources, compiled_tactician_grids=compiled_tactician_grids
    )


_DEFAULT_PERMITTED_ASCII_TACT_SCALARS: Tuple[int, ...] = tuple(
    ord(ch)
    for ch in " !&,-./0123456789:?ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
)


def _tactician_ascii_scalars(
    repo_root: Path,
    *,
    compiled_tactician_grids: Mapping[str, Any] | None = None,
) -> Tuple[int, ...]:
    """Read the permitted ASCII tactician name-entry characters independently of font coverage."""
    if compiled_tactician_grids is not None and "ascii" in compiled_tactician_grids:
        scalars = {
            ord(ch)
            for literal in compiled_tactician_grids["ascii"]
            for ch in str(literal)
            if 0x20 <= ord(ch) < 0x7F
        }
        return tuple(sorted(scalars))
    src_path = repo_root / "src/sio_tactician.c"
    if not src_path.is_file():
        return _DEFAULT_PERMITTED_ASCII_TACT_SCALARS
    text = _strip_c_comments_preserving_strings(src_path.read_text(encoding="utf-8"))
    match = re.search(
        r"const\s+struct\s+TacticianTextConf\s+gTacticianTextConf\[\s*\]\s*=\s*\{(.*?)\n\};",
        text,
        re.DOTALL,
    )
    if not match:
        return _DEFAULT_PERMITTED_ASCII_TACT_SCALARS
    scalars = {
        ord(ch)
        for group in _C_STRING_GROUP_RE.findall(match.group(1))
        for ch in _decode_c_string_literals(group, errors="replace")
        if 0x20 <= ord(ch) < 0x7F
    }
    return tuple(sorted(scalars)) if scalars else _DEFAULT_PERMITTED_ASCII_TACT_SCALARS


def compute_substitution_bounds(
    repo_root: Path,
    *,
    metrics: WidthMetrics,
    target_payloads: Sequence[bytes] | None = None,
    character_name_ids: Iterable[int] = (),
    item_name_ids: Iterable[int] = (),
    enabled_locales: Iterable[str] | None = None,
    renderer: TextRenderer | None = None,
    compiled_tactician_grids: Mapping[str, Any] | None = None,
) -> SubstitutionBounds:
    """Compute bounded worst-case pixel widths and required glyphs for [Tact]/[Item]/[Char*]/[G]."""
    # SetTalkNumber(int) accepts negative values and NumberToStringAscii prepends '-' (4925751604).
    digit_scalars = tuple(ord(ch) for ch in "0123456789")
    minus_scalar = ord("-")
    number_scalars = (minus_scalar,) + digit_scalars
    digit_widths = [metrics.ascii_widths[s] for s in digit_scalars if s in metrics.ascii_widths]
    minus_width = metrics.ascii_widths.get(minus_scalar, 0)
    number_px = (minus_width + max(digit_widths) * _GOLD_NUMBER_MAX_DIGITS) if digit_widths else 0

    # Permitted replacement scalars must NEVER be filtered by font coverage so
    # _substitution_advance fails loudly whenever a selected font lacks a permitted glyph.
    permitted_ascii_tact = _tactician_ascii_scalars(
        repo_root, compiled_tactician_grids=compiled_tactician_grids
    )
    max_ascii_tact = max(
        (metrics.ascii_widths[s] for s in permitted_ascii_tact if s in metrics.ascii_widths),
        default=0,
    )
    enabled_set = (
        (set(enabled_locales) | {metrics.locale})
        if enabled_locales is not None
        else {metrics.locale}
    )
    own_tact_grid = _tactician_grid_scalars(
        repo_root,
        metrics.locale,
        enabled_locales=(metrics.locale,),
        compiled_tactician_grids=compiled_tactician_grids,
    )
    own_tact_set = set(own_tact_grid)
    reachable_cjk_grid = _tactician_cjk_grid_scalars(
        repo_root, enabled_set, compiled_tactician_grids=compiled_tactician_grids
    )
    extra_fallback_scalars: set[int] = set()

    def _en_byte_width(byte_val: int) -> int:
        if byte_val in metrics.ascii_widths:
            return metrics.ascii_widths[byte_val]
        extra_fallback_scalars.add(0x3F)
        return metrics.ascii_widths.get(0x3F, 0)

    def _compute_tact_px(target_renderer: TextRenderer | None) -> int:
        max_by_blen: dict[int, int] = {}
        if max_ascii_tact > 0:
            max_by_blen[1] = max_ascii_tact
        for s in reachable_cjk_grid:
            encoded = chr(s).encode("utf-8")
            blen = len(encoded)
            if metrics.locale == "en":
                # English never enables Text_UsesLocalizedFont(); Text_DrawCharacterAscii /
                # Text_DrawStringASCII / GetStringTextLenASCII index gActiveFont->glyphs[b]
                # per UTF-8 byte (falling back to '?' only when that byte slot is NULL),
                # with U+3000 (E3 80 80) handled atomically as 16px under UTF-8.
                if not metrics.is_native_english and encoded == b"\xE3\x80\x80":
                    w = 16
                elif (
                    not metrics.is_native_english
                    and target_renderer
                    in (TextRenderer.BOX_MEASURE, TextRenderer.CG_MEASURE)
                ):
                    # GetBoxDialogueSize / GetCgTextBoxDimensions advance via TextUtf8_Next
                    # across the full scalar while GetCharTextLenASCII measures only byte 0.
                    w = _en_byte_width(encoded[0])
                else:
                    w = sum(_en_byte_width(b) for b in encoded)
            else:
                try:
                    w = _scalar_width(s, metrics, renderer=target_renderer)
                except TextWidthContractError:
                    if s not in own_tact_set:
                        # Cross-locale CJK [Tact] glyphs absent from this locale's font face fall back
                        # to '?' at runtime (src/fontgrp.c:Text_GetLocalizedScalarWidth / Text_DrawLocalizedScalar).
                        extra_fallback_scalars.add(0x3F)
                        if 0x3F in metrics.ascii_widths:
                            q_w = metrics.ascii_widths[0x3F]
                            if q_w > max_by_blen.get(blen, 0):
                                max_by_blen[blen] = q_w
                    continue
            if w > max_by_blen.get(blen, 0):
                max_by_blen[blen] = w

        # Exact byte-budget knapsack over TACTICIAN_NAME_MAX_BYTES = 10 for mixed UTF-8/ASCII names.
        dp = [0] * (_TACTICIAN_NAME_MAX_BYTES + 1)
        for b in range(1, _TACTICIAN_NAME_MAX_BYTES + 1):
            best = dp[b - 1]
            for blen, w in max_by_blen.items():
                if blen <= b and dp[b - blen] + w > best:
                    best = dp[b - blen] + w
            dp[b] = best
        return dp[_TACTICIAN_NAME_MAX_BYTES]

    tact_px_map: dict[TextRenderer, int] = {r: _compute_tact_px(r) for r in TextRenderer}
    tact_px = (
        tact_px_map[renderer]
        if renderer is not None
        else max(tact_px_map.values(), default=_compute_tact_px(None))
    )
    tact_px_by_renderer = tuple((r, tact_px_map[r]) for r in TextRenderer)
    tact_scalars = tuple(sorted(set(permitted_ascii_tact) | own_tact_set | extra_fallback_scalars))

    def _compute_correlated_cg_tact_states() -> Tuple[Tuple[int, int], ...]:
        """Return exact correlated `(CG_MEASURE px, CG draw px)` states for valid <=10-byte [Tact] names."""
        # Collect best draw width per `(blen, meas_w)` over all permitted ASCII and CJK tactician scalars.
        pair_by_blen: dict[tuple[int, int], int] = {}
        for s in permitted_ascii_tact:
            w = metrics.ascii_widths.get(s, 0)
            if w > 0 and w > pair_by_blen.get((1, w), -1):
                pair_by_blen[(1, w)] = w
        for s in reachable_cjk_grid:
            encoded = chr(s).encode("utf-8")
            blen = len(encoded)
            if blen > _TACTICIAN_NAME_MAX_BYTES:
                continue
            if metrics.locale == "en":
                if not metrics.is_native_english and encoded == b"\xE3\x80\x80":
                    wm, wd = 16, 16
                elif not metrics.is_native_english:
                    wm = _en_byte_width(encoded[0])
                    wd = sum(_en_byte_width(b) for b in encoded)
                else:
                    w = sum(_en_byte_width(b) for b in encoded)
                    wm, wd = w, w
            else:
                try:
                    wm = _scalar_width(s, metrics, renderer=TextRenderer.CG_MEASURE)
                    wd = _scalar_width(s, metrics, renderer=TextRenderer.CG)
                except TextWidthContractError:
                    if s not in own_tact_set and 0x3F in metrics.ascii_widths:
                        q_w = metrics.ascii_widths[0x3F]
                        wm, wd = q_w, q_w
                    else:
                        continue
            key = (blen, wm)
            if wd > pair_by_blen.get(key, -1):
                pair_by_blen[key] = wd

        # Exact byte-budget DP: for each byte length 0..10 and achievable CG_MEASURE width m,
        # record the maximum achievable CG draw width d.
        dp_states: list[dict[int, int]] = [{} for _ in range(_TACTICIAN_NAME_MAX_BYTES + 1)]
        dp_states[0][0] = 0
        for b in range(1, _TACTICIAN_NAME_MAX_BYTES + 1):
            cur = dict(dp_states[b - 1])
            for (blen, wm), wd in pair_by_blen.items():
                if blen <= b:
                    for pm, pd in dp_states[b - blen].items():
                        nm, nd = pm + wm, pd + wd
                        if nd > cur.get(nm, -1):
                            cur[nm] = nd
            dp_states[b] = cur
        return tuple(sorted(dp_states[_TACTICIAN_NAME_MAX_BYTES].items()))

    cg_tact_states = _compute_correlated_cg_tact_states()

    def _measure_name_set(
        ids: Iterable[int],
    ) -> Tuple[int, Tuple[int, ...], Tuple[Tuple[TextRenderer, int], ...], Tuple[Tuple[int, int], ...]]:
        if target_payloads is None:
            return 0, (), (), ()
        max_px = 0
        max_px_by_renderer: dict[TextRenderer, int] = {r: 0 for r in TextRenderer}
        scalars_seen: set[int] = set()
        cg_pairs: dict[int, int] = {0: 0}
        for tid in ids:
            if not (0 <= tid < len(target_payloads)):
                continue
            payload = target_payloads[tid]
            if tid == 0 and payload == b"\x00":
                continue
            toks = _tokenize_payload(
                payload,
                source_name=f"substitution target 0x{tid:04X}",
                native_english=metrics.is_native_english,
            )
            px = 0
            px_by_renderer: dict[TextRenderer, int] = {r: 0 for r in TextRenderer}
            tact_count = 0
            base_cg_m = 0
            base_cg_d = 0
            for tok in toks:
                if _visible_scalar(tok):
                    assert tok.scalar is not None
                    scalars_seen.add(tok.scalar)
                    if metrics.is_native_english and tok.scalar == LEGACY_SJIS_SPACE_SCALAR:
                        # Native English [TAB] (0x81 0x40) is a 6px space only in Talk;
                        # Box/CG/HelpBox/Text/Subtitle render its two raw ASCII bytes.
                        try:
                            px += _scalar_width(tok.scalar, metrics, renderer=renderer)
                        except TextWidthContractError:
                            # Defer missing-glyph failure until an actual [Item]/[Char] token is validated.
                            pass
                        for r in TextRenderer:
                            try:
                                rw = _scalar_width(tok.scalar, metrics, renderer=r)
                            except TextWidthContractError:
                                pass
                            else:
                                px_by_renderer[r] += rw
                                if r == TextRenderer.CG_MEASURE:
                                    base_cg_m += rw
                                elif r == TextRenderer.CG:
                                    base_cg_d += rw
                    else:
                        try:
                            w = _scalar_width(tok.scalar, metrics)
                        except TextWidthContractError:
                            # Defer missing-glyph failure until an actual [Item]/[Char] token is validated.
                            pass
                        else:
                            px += w
                            base_cg_m += w
                            base_cg_d += w
                            for r in TextRenderer:
                                px_by_renderer[r] += w
                elif tok.kind == "extended" and tok.scalar == 0x20:
                    tact_count += 1
                    px += tact_px
                    for r in TextRenderer:
                        px_by_renderer[r] += tact_px_map[r]
            if tact_count > 0:
                for tm, td in cg_tact_states:
                    cm = base_cg_m + tact_count * tm
                    cd = base_cg_d + tact_count * td
                    if cd > cg_pairs.get(cm, -1):
                        cg_pairs[cm] = cd
            else:
                if base_cg_d > cg_pairs.get(base_cg_m, -1):
                    cg_pairs[base_cg_m] = base_cg_d
            if px > max_px:
                max_px = px
            for r in TextRenderer:
                if px_by_renderer[r] > max_px_by_renderer[r]:
                    max_px_by_renderer[r] = px_by_renderer[r]
        return (
            max_px,
            tuple(sorted(scalars_seen)),
            tuple((r, max_px_by_renderer[r]) for r in TextRenderer),
            tuple(sorted(cg_pairs.items())),
        )

    char_px, char_scalars, char_px_by_renderer, cg_char_states = _measure_name_set(character_name_ids)
    item_px, item_scalars, item_px_by_renderer, cg_item_states = _measure_name_set(item_name_ids)
    return SubstitutionBounds(
        tact_px=tact_px,
        item_px=item_px,
        char_px=char_px,
        number_px=number_px,
        tact_scalars=tact_scalars,
        item_scalars=item_scalars,
        char_scalars=char_scalars,
        number_scalars=number_scalars,
        tact_px_by_renderer=tact_px_by_renderer,
        item_px_by_renderer=item_px_by_renderer,
        char_px_by_renderer=char_px_by_renderer,
        cg_tact_states=cg_tact_states,
        cg_item_states=cg_item_states,
        cg_char_states=cg_char_states,
    )


def _substitution_advance(
    token,
    *,
    metrics: WidthMetrics,
    bounds: SubstitutionBounds | None,
    source_name: str,
    renderer: TextRenderer | None = None,
) -> int:
    """Return worst-case pixel width for rendered substitution tokens and verify replacement glyphs."""
    if token.kind != "extended" or token.scalar is None:
        return 0
    if token.scalar == 0x06:  # Talk userString (SetTalkUnkStr)
        raise TextWidthContractError(
            f"{source_name}: Talk userString substitution (0x80 0x06) has no statically bounded replacement"
        )
    if bounds is None:
        return 0
    if token.scalar == 0x20:  # [Tact]
        for s in bounds.tact_scalars:
            try:
                _scalar_width(s, metrics, renderer=renderer)
            except TextWidthContractError as error:
                raise TextWidthContractError(f"{source_name} ([Tact] replacement): {error}") from error
        return bounds.tact_width_for(renderer)
    if token.scalar == 0x22:  # [Item]
        for s in bounds.item_scalars:
            try:
                _scalar_width(s, metrics, renderer=renderer)
            except TextWidthContractError as error:
                raise TextWidthContractError(f"{source_name} ([Item] replacement): {error}") from error
        return bounds.item_width_for(renderer)
    if token.scalar in (0x12, 0x13, 0x14, 0x15):  # [Char0..3]
        for s in bounds.char_scalars:
            try:
                _scalar_width(s, metrics, renderer=renderer)
            except TextWidthContractError as error:
                raise TextWidthContractError(f"{source_name} ([Char] replacement): {error}") from error
        return bounds.char_width_for(renderer)
    if token.scalar == 0x05:  # [G]
        for s in bounds.number_scalars:
            try:
                _scalar_width(s, metrics, renderer=renderer)
            except TextWidthContractError as error:
                raise TextWidthContractError(f"{source_name} ([G] replacement): {error}") from error
        return bounds.number_px
    return 0


def _is_substitution_token(token) -> bool:
    return token.kind == "extended" and token.scalar in (0x05, 0x06, 0x12, 0x13, 0x14, 0x15, 0x20, 0x22)


def _talk_substitution_can_be_empty(token) -> bool:
    """Return True when a Talk substitution can expand to an empty string.

    [G] (0x80 0x05) expands via NumberToStringAscii (src/bmlib.c:1495), which always
    emits at least one ASCII digit ('0'). [Tact]/[Item]/[Char*] can expand to "".
    """
    return not (token.kind == "extended" and token.scalar == 0x05)


def _is_non_cjk_word_char(char: str) -> bool:
    return char.isalnum() and unicodedata.east_asian_width(char) not in ("W", "F")


def _safe_break(left, right) -> bool:
    """Return whether an inserted NL preserves CJK and Latin word semantics."""

    assert left.scalar is not None and right.scalar is not None
    if (
        left.scalar == LEGACY_SJIS_SPACE_SCALAR
        or right.scalar == LEGACY_SJIS_SPACE_SCALAR
    ):
        return True
    left_char = chr(left.scalar)
    right_char = chr(right.scalar)
    if left_char.isspace() or right_char.isspace():
        return True
    if left_char in _CJK_OPENING_PUNCTUATION:
        return False
    if right_char in _CJK_CLOSING_PUNCTUATION:
        return False
    # Latin/European (including accented) and digit words never split mid-word.
    # CJK has no mandatory whitespace, so scalar boundaries are legal after
    # kinsoku filtering.
    if _is_non_cjk_word_char(left_char) and _is_non_cjk_word_char(right_char):
        return False
    return True


def _encode_inserted_newline(payload: bytes, offset: int) -> bytes:
    return payload[:offset] + b"\x01" + payload[offset:]


_NATIVE_BOX_HANDLED_CONTROLS = frozenset((
    0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07,
    0x12, 0x13, 0x14, 0x18, 0x19,
))
_NATIVE_CG_HANDLED_CONTROLS = frozenset((
    0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07,
    0x16, 0x17, 0x18, 0x19,
))


def _uses_bytewise_ascii_system_renderer(
    metrics: WidthMetrics,
    renderer: TextRenderer,
    *,
    bytewise_ascii: bool = False,
) -> bool:
    """Return True when Text rendering routes to byte-wise Text_DrawStringASCII.

    In src/fontgrp.c:407-410 & 814-850, Text_UsesLocalizedFont() is FALSE for English
    even in multi-locale EU/CJK builds, so English TextRenderer.TEXT always draws bytes;
    direct Text_DrawStringASCII callers set bytewise_ascii=True for every locale.
    """
    return bytewise_ascii or (
        renderer == TextRenderer.TEXT
        and (metrics.is_native_english or metrics.locale == "en")
    )


def _native_raw_control_width(
    token: Any,
    *,
    metrics: WidthMetrics,
    renderer: TextRenderer,
    raw_payload: bytes | None,
    source_name: str,
) -> int:
    """Return raw glyph advance drawn for unhandled native-English controls in TEXT/BOX/CG."""
    is_en_sys = _uses_bytewise_ascii_system_renderer(metrics, renderer)
    if not is_en_sys and not metrics.is_native_english:
        return 0
    if renderer not in (
        TextRenderer.TEXT,
        TextRenderer.BOX,
        TextRenderer.BOX_MEASURE,
        TextRenderer.CG,
        TextRenderer.CG_MEASURE,
    ):
        return 0

    def _byte_w(byte_val: int) -> int:
        if byte_val in metrics.ascii_widths:
            return metrics.ascii_widths[byte_val]
        if 0x3F in metrics.ascii_widths:
            return metrics.ascii_widths[0x3F]
        raise TextWidthContractError(
            f"{source_name}: fallback glyph '?' (U+003F) is absent from runtime font"
        )

    if raw_payload is not None and token.offset + token.length <= len(raw_payload):
        token_bytes = raw_payload[token.offset : token.offset + token.length]
    elif token.kind == "control" and token.control is not None:
        token_bytes = bytes((token.control,))
    elif token.kind == "extended" and token.scalar is not None:
        token_bytes = bytes((0x80, token.scalar))
    else:
        return 0

    if is_en_sys:
        if (token.kind == "control" and token.control != 0x01) or (
            token.kind == "extended" and token.scalar is not None
        ):
            return sum(_byte_w(b) for b in token_bytes)
        return 0

    # Native English BoxDialogue (src/helpbox.c) and CgText (src/cgtext.c):
    # unhandled single-byte controls (including interior 0x1F) fall through to
    # Text_DrawCharacter / GetCharTextLen as raw glyphs, and 3-byte 0x80 controls
    # (str += 2) draw their trailing 3rd byte.
    handled = (
        _NATIVE_CG_HANDLED_CONTROLS
        if renderer in (TextRenderer.CG, TextRenderer.CG_MEASURE)
        else _NATIVE_BOX_HANDLED_CONTROLS
    )
    if token.kind == "control" and token.control is not None:
        if token.control not in handled:
            return sum(_byte_w(b) for b in token_bytes)
    elif token.kind == "extended" and len(token_bytes) > 2:
        return sum(_byte_w(b) for b in token_bytes[2:])
    return 0


def _validate_bytewise_ascii_visible_scalar(
    scalar: int,
    *,
    metrics: WidthMetrics,
    source_name: str,
) -> None:
    """Reject visible glyphs unsupported by bytewise Text_DrawStringASCII (src/fontgrp.c:1196).

    Text_DrawStringASCII never consults localized CJK/EU atlases and never decodes UTF-8
    multibyte characters except its explicit U+3000 (E3 80 80 -> 16px skip) under
    FE8_TEXT_UTF8_ENABLED; any other multibyte scalar displays raw '?'/garbage bytes (4940283006).
    """
    if scalar < 0x20:
        return
    if scalar == 0x3000 and not metrics.is_native_english:
        return
    if scalar >= 0x80:
        if metrics.is_native_english and scalar in metrics.ascii_widths:
            return
        if metrics.is_native_english:
            raise TextWidthContractError(
                f"{source_name}: {metrics.locale}/{metrics.style}: "
                f"native glyph U+{scalar:04X} is absent from the runtime font"
            )
        raise TextWidthContractError(
            f"{source_name}: {metrics.locale}/{metrics.style}: "
            f"visible multibyte character U+{scalar:04X} is unsupported by bytewise "
            "Text_DrawStringASCII"
        )
    if scalar not in metrics.ascii_widths:
        raise TextWidthContractError(
            f"{source_name}: {metrics.locale}/{metrics.style}: "
            f"ASCII U+{scalar:04X} is absent from the runtime font"
        )


def _bytewise_ascii_token_width(
    token: Any,
    *,
    metrics: WidthMetrics,
    raw_payload: bytes | None,
    source_name: str,
    strict_ascii_glyphs: bool = False,
) -> int:
    """Measure every raw byte of a token through Text_DrawCharacterAscii or strict GetStringTextLenASCII."""
    if raw_payload is not None and token.offset + token.length <= len(raw_payload):
        token_bytes = raw_payload[token.offset : token.offset + token.length]
    elif token.scalar is not None:
        token_bytes = (
            b"\x81\x40"
            if (token.scalar == LEGACY_SJIS_SPACE_SCALAR and metrics.is_native_english)
            else chr(token.scalar).encode("utf-8")
        )
    else:
        return 0
    if not metrics.is_native_english and token_bytes == b"\xE3\x80\x80":
        # Shared-UTF-8 English (FE8_TEXT_UTF8_ENABLED) handles U+3000 atomically as a 16px space
        # in Text_DrawStringASCII / Text_DrawCharacterAscii / GetCharTextLenASCII / GetStringTextLenASCII.
        return 16
    is_visible_authored = (
        _visible_scalar(token)
        and not (
            token.scalar == LEGACY_SJIS_SPACE_SCALAR and metrics.is_native_english
        )
        and not (token.scalar == 0x3000 and not metrics.is_native_english)
    )
    if is_visible_authored:
        assert token.scalar is not None
        _validate_bytewise_ascii_visible_scalar(
            token.scalar, metrics=metrics, source_name=source_name
        )
    total = 0
    for byte_val in token_bytes:
        if byte_val in metrics.ascii_widths:
            total += metrics.ascii_widths[byte_val]
        elif strict_ascii_glyphs:
            raise TextWidthContractError(
                f"{source_name}: byte 0x{byte_val:02X} has no glyph in runtime font "
                "for GetStringTextCenteredPos / GetStringTextLenASCII"
            )
        elif 0x3F in metrics.ascii_widths:
            total += metrics.ascii_widths[0x3F]
        else:
            raise TextWidthContractError(
                f"{source_name}: fallback glyph '?' (U+003F) is absent from runtime font"
            )
    return total


def _wrap_one_line(
    payload: bytes,
    *,
    metrics: WidthMetrics,
    max_pixels: int,
    source_name: str,
    renderer: TextRenderer = TextRenderer.TEXT,
    line_boundaries: frozenset[int] | None = None,
    choice_post_cursor: int | None = None,
) -> Tuple[bytes, int | None]:
    """Insert at most one safe NL, returning unchanged bytes when it fits."""

    tokens = _tokenize_payload(
        payload, source_name=source_name, native_english=metrics.is_native_english
    )
    if line_boundaries is None:
        line_boundaries = _renderer_line_boundaries(tokens, renderer)
    eff_choice_cursor = _effective_choice_post_cursor(choice_post_cursor)
    width = 0
    last_safe: Tuple[int, Any] | None = None
    previous_visible: Any | None = None
    en_bytewise_sys = _uses_bytewise_ascii_system_renderer(metrics, renderer)
    for token in tokens:
        if _visible_scalar(token):
            assert token.scalar is not None
            if previous_visible is not None and _safe_break(previous_visible, token):
                last_safe = (token.offset, token)
            try:
                if en_bytewise_sys:
                    width += _bytewise_ascii_token_width(
                        token, metrics=metrics, raw_payload=payload, source_name=source_name
                    )
                else:
                    width += _scalar_width(token.scalar, metrics, renderer=renderer)
            except TextWidthContractError as error:
                raise TextWidthContractError(f"{source_name}: {error}") from error
            previous_visible = token
        elif (
            renderer in (TextRenderer.CG, TextRenderer.BOX)
            and token.kind == "control"
            and token.control in (0x18, 0x19)
        ):
            # StartYesNoChoice (src/cgtext.c:1695-1717, src/helpbox.c:1847-1865) draws
            # both choice labels and leaves th->x at secondX + secondWidth (NOT 0).
            width = eff_choice_cursor
            last_safe = None
            previous_visible = None
        else:
            raw_adv = _native_raw_control_width(
                token,
                metrics=metrics,
                renderer=renderer,
                raw_payload=payload,
                source_name=source_name,
            )
            if raw_adv:
                width += raw_adv
        if width + _caret_padding(token, renderer) <= max_pixels:
            if token.offset in line_boundaries:
                return payload, None
            continue
        if last_safe is None:
            measured = width + _caret_padding(token, renderer)
            raise TextWidthContractError(
                f"{source_name}: unbreakable rendered span is {measured}px, "
                f"exceeding {max_pixels}px"
            )
        offset, _ = last_safe
        # The contract inserts an existing engine control and nothing else:
        # even a wrap-adjacent ASCII space is retained byte-for-byte.
        return _encode_inserted_newline(payload, offset), offset
    return payload, None


def insert_safe_line_breaks(
    payload: bytes,
    *,
    metrics: WidthMetrics,
    max_pixels: int,
    source_name: str,
    renderer: TextRenderer = TextRenderer.TEXT,
    substitution_bounds: SubstitutionBounds | None = None,
    choice_post_cursor: int | None = None,
    talk_choice_advance: int = 0x80,
    talk_yes_no_advance: int | None = None,
    talk_buy_sell_advance: int | None = None,
) -> Tuple[bytes, int]:
    """Wrap every physical rendering line in O(N) without modifying authored controls."""

    if not payload or payload[-1] != 0:
        raise TextWidthContractError(f"{source_name}: payload must be NUL terminated")
    tokens = _tokenize_payload(
        payload, source_name=source_name, native_english=metrics.is_native_english
    )
    if renderer == TextRenderer.TALK:
        return _insert_safe_talk_line_breaks(
            payload,
            tokens,
            metrics=metrics,
            max_pixels=max_pixels,
            source_name=source_name,
            substitution_bounds=substitution_bounds,
            talk_choice_advance=talk_choice_advance,
            talk_yes_no_advance=talk_yes_no_advance,
            talk_buy_sell_advance=talk_buy_sell_advance,
        )
    boundaries = _renderer_line_boundaries(tokens, renderer)
    eff_choice_cursor = _effective_choice_post_cursor(choice_post_cursor)
    insert_offsets: list[int] = []
    width = 0
    previous_visible: Any | None = None
    last_safe_idx: int | None = None
    idx = 0
    count = len(tokens)
    while idx < count:
        token = tokens[idx]
        if _visible_scalar(token):
            assert token.scalar is not None
            if previous_visible is not None and (
                _is_substitution_token(previous_visible)
                or _safe_break(previous_visible, token)
            ):
                if _is_substitution_token(previous_visible):
                    # Allow break after substitution before whitespace or CJK non-closing char.
                    right_char = chr(token.scalar)
                    if (
                        token.scalar == LEGACY_SJIS_SPACE_SCALAR
                        or right_char.isspace()
                        or (not _is_non_cjk_word_char(right_char) and right_char not in _CJK_CLOSING_PUNCTUATION)
                    ):
                        last_safe_idx = idx
                else:
                    last_safe_idx = idx
            try:
                width += _scalar_width(token.scalar, metrics, renderer=renderer)
            except TextWidthContractError as error:
                raise TextWidthContractError(f"{source_name}: {error}") from error
            previous_visible = token
        elif _is_substitution_token(token):
            if previous_visible is not None:
                if _is_substitution_token(previous_visible):
                    last_safe_idx = idx
                else:
                    assert previous_visible.scalar is not None
                    left_char = chr(previous_visible.scalar)
                    if (
                        previous_visible.scalar == LEGACY_SJIS_SPACE_SCALAR
                        or left_char.isspace()
                        or (not _is_non_cjk_word_char(left_char) and left_char not in _CJK_OPENING_PUNCTUATION)
                    ):
                        last_safe_idx = idx
            width += _substitution_advance(
                token,
                metrics=metrics,
                bounds=substitution_bounds,
                source_name=source_name,
                renderer=renderer,
            )
            previous_visible = token
        elif (
            renderer in (TextRenderer.CG, TextRenderer.BOX)
            and token.kind == "control"
            and token.control in (0x18, 0x19)
        ):
            # StartYesNoChoice (src/cgtext.c:1695-1717, src/helpbox.c:1847-1865) draws
            # both choice labels and leaves th->x at secondX + secondWidth (NOT 0).
            width = eff_choice_cursor
            previous_visible = None
            last_safe_idx = None
        else:
            width += _inline_control_advance(token, renderer)
        measured = width + _caret_padding(token, renderer)
        if measured > max_pixels:
            if last_safe_idx is None:
                raise TextWidthContractError(
                    f"{source_name}: unbreakable rendered span is {measured}px, "
                    f"exceeding {max_pixels}px"
                )
            insert_offsets.append(tokens[last_safe_idx].offset)
            # Restart measurement at the wrapped token on the new line.
            idx = last_safe_idx
            width = 0
            previous_visible = None
            last_safe_idx = None
            continue
        if token.offset in boundaries:
            if _ends_rendering(token, renderer):
                break
            width = 0
            previous_visible = None
            last_safe_idx = None
        idx += 1
    if not insert_offsets:
        return payload, 0
    chunks: list[bytes] = []
    prev = 0
    for off in insert_offsets:
        chunks.append(payload[prev:off])
        chunks.append(b"\x01")
        prev = off
    chunks.append(payload[prev:])
    return b"".join(chunks), len(insert_offsets)


def _insert_safe_talk_line_breaks(
    payload: bytes,
    tokens: Sequence[StreamToken],
    *,
    metrics: WidthMetrics,
    max_pixels: int,
    source_name: str,
    substitution_bounds: SubstitutionBounds | None = None,
    talk_choice_advance: int = 0x80,
    talk_yes_no_advance: int | None = None,
    talk_buy_sell_advance: int | None = None,
) -> Tuple[bytes, int]:
    """Wrap Talk lines across all reachable (bubble_open, bubble_speaker) substitution states."""
    insert_offsets: list[int] = []
    active_speaker: int | None = None
    # (bubble_open, bubble_speaker) -> (width, previous_visible, last_safe)
    # where last_safe = (safe_idx, active_speaker_at_safe, bubble_keys_at_safe).
    talk_states: dict[
        tuple[bool, int | None],
        Tuple[
            int,
            Any | None,
            Tuple[int, int | None, frozenset[tuple[bool, int | None]]] | None,
        ],
    ] = {(False, None): (0, None, None)}

    def _merge_wrap(
        dst: dict[
            tuple[bool, int | None],
            Tuple[
                int,
                Any | None,
                Tuple[int, int | None, frozenset[tuple[bool, int | None]]] | None,
            ],
        ],
        key: tuple[bool, int | None],
        w: int,
        prev_v: Any | None,
        safe: Tuple[int, int | None, frozenset[tuple[bool, int | None]]] | None,
    ) -> None:
        old = dst.get(key)
        if old is None or w > old[0] or (w == old[0] and safe is None and old[2] is not None):
            dst[key] = (w, prev_v, safe)

    idx = 0
    count = len(tokens)
    while idx < count:
        token = tokens[idx]
        cur_keys = frozenset(talk_states.keys())
        if _visible_scalar(token):
            assert token.scalar is not None
            try:
                glyph_w = _scalar_width(token.scalar, metrics, renderer=TextRenderer.TALK)
            except TextWidthContractError as error:
                raise TextWidthContractError(f"{source_name}: {error}") from error
            next_states: dict[
                tuple[bool, int | None],
                Tuple[
                    int,
                    Any | None,
                    Tuple[int, int | None, frozenset[tuple[bool, int | None]]] | None,
                ],
            ] = {}
            for (b_open, b_spk), (w, prev_v, safe) in talk_states.items():
                if not b_open or active_speaker != b_spk:
                    _merge_wrap(next_states, (True, active_speaker), glyph_w, token, None)
                else:
                    new_safe = safe
                    if prev_v is not None:
                        if _is_substitution_token(prev_v):
                            right_char = chr(token.scalar)
                            if (
                                token.scalar == LEGACY_SJIS_SPACE_SCALAR
                                or right_char.isspace()
                                or (
                                    not _is_non_cjk_word_char(right_char)
                                    and right_char not in _CJK_CLOSING_PUNCTUATION
                                )
                            ):
                                new_safe = (idx, active_speaker, cur_keys)
                        elif _safe_break(prev_v, token):
                            new_safe = (idx, active_speaker, cur_keys)
                    _merge_wrap(next_states, (True, active_speaker), w + glyph_w, token, new_safe)
        elif _is_substitution_token(token):
            sub_px = _substitution_advance(
                token,
                metrics=metrics,
                bounds=substitution_bounds,
                source_name=source_name,
                renderer=TextRenderer.TALK,
            )
            can_be_empty = _talk_substitution_can_be_empty(token)
            next_states = {}
            for (b_open, b_spk), (w, prev_v, safe) in talk_states.items():
                if not b_open or active_speaker != b_spk:
                    _merge_wrap(next_states, (True, active_speaker), sub_px, token, None)
                else:
                    new_safe = safe
                    if prev_v is not None:
                        if _is_substitution_token(prev_v):
                            new_safe = (idx, active_speaker, cur_keys)
                        else:
                            assert prev_v.scalar is not None
                            left_char = chr(prev_v.scalar)
                            if (
                                prev_v.scalar == LEGACY_SJIS_SPACE_SCALAR
                                or left_char.isspace()
                                or (
                                    not _is_non_cjk_word_char(left_char)
                                    and left_char not in _CJK_OPENING_PUNCTUATION
                                )
                            ):
                                new_safe = (idx, active_speaker, cur_keys)
                    _merge_wrap(next_states, (True, active_speaker), w + sub_px, token, new_safe)
                if can_be_empty:
                    _merge_wrap(next_states, (b_open, b_spk), w, prev_v, safe)
        else:
            inline_adv = _inline_control_advance(
                token,
                TextRenderer.TALK,
                talk_choice_advance=talk_choice_advance,
                talk_yes_no_advance=talk_yes_no_advance,
                talk_buy_sell_advance=talk_buy_sell_advance,
            )
            if inline_adv:
                next_states = {
                    bk: (w + inline_adv, prev_v, safe)
                    for bk, (w, prev_v, safe) in talk_states.items()
                }
            elif token.kind == "control" and token.control is not None and 0x08 <= token.control <= 0x0F:
                active_speaker = token.control - 8
                idx += 1
                continue
            elif (
                token.kind == "extended"
                and token.scalar is not None
                and 0x0A <= token.scalar <= 0x11
            ):
                active_speaker = token.scalar - 0x0A
                idx += 1
                continue
            elif token.kind == "control" and token.control == 0x11:
                next_states = {}
                for (b_open, b_spk), (w, prev_v, safe) in talk_states.items():
                    if b_open and active_speaker == b_spk:
                        _merge_wrap(next_states, (False, None), 0, None, None)
                    else:
                        _merge_wrap(next_states, (b_open, b_spk), w, prev_v, safe)
                talk_states = next_states
                idx += 1
                continue
            elif _hard_line_boundary(token, renderer=TextRenderer.TALK):
                if _ends_rendering(token, TextRenderer.TALK):
                    break
                if token.kind == "control" and token.control == 0x15:
                    talk_states = {(False, None): (0, None, None)}
                else:
                    talk_states = {bk: (0, None, None) for bk in talk_states}
                idx += 1
                continue
            else:
                idx += 1
                continue

        overflowing = [(w, safe) for (w, _, safe) in next_states.values() if w > max_pixels]
        if overflowing:
            unbreakable = [w for w, safe in overflowing if safe is None]
            if unbreakable:
                raise TextWidthContractError(
                    f"{source_name}: unbreakable rendered span is {max(unbreakable)}px, "
                    f"exceeding {max_pixels}px"
                )
            chosen_safe = max(overflowing, key=lambda pair: (pair[0], -pair[1][0]))[1]
            assert chosen_safe is not None
            safe_idx, saved_spk, saved_bkeys = chosen_safe
            insert_offsets.append(tokens[safe_idx].offset)
            idx = safe_idx
            active_speaker = saved_spk
            talk_states = {bk: (0, None, None) for bk in saved_bkeys}
            continue
        talk_states = next_states
        idx += 1

    if not insert_offsets:
        return payload, 0
    chunks: list[bytes] = []
    prev = 0
    for off in insert_offsets:
        chunks.append(payload[prev:off])
        chunks.append(b"\x01")
        prev = off
    chunks.append(payload[prev:])
    return b"".join(chunks), len(insert_offsets)


def _validate_talk_token_widths(
    tokens: Sequence[StreamToken],
    *,
    metrics: WidthMetrics,
    max_pixels: int | None,
    source_name: str,
    substitution_bounds: SubstitutionBounds | None = None,
    max_lines: int | None = None,
    talk_choice_advance: int = 0x80,
    talk_yes_no_advance: int | None = None,
    talk_buy_sell_advance: int | None = None,
) -> Dict[str, int]:
    """Validate Talk streams across all reachable (bubble_open, bubble_speaker) states.

    Native TalkInterpret expands substitutions before TalkPrepNextChar opens the active
    speaker's bubble (src/scene.c:704-1127). Tracking reachable bubble states models both
    non-empty expansions (which open a new speaker bubble) and possible empty expansions
    (which leave any previously open bubble active, 4936581087).
    """
    active_speaker: int | None = None
    # (bubble_open, bubble_speaker) -> (cur_width, saw_visible, completed_lines)
    talk_states: dict[tuple[bool, int | None], Tuple[int, bool, int]] = {
        (False, None): (0, False, 0)
    }
    max_width = 0
    physical_row = 0
    max_physical_row_used = 0

    def _merge(
        dst: dict[tuple[bool, int | None], Tuple[int, bool, int]],
        key: tuple[bool, int | None],
        w: int,
        sv: bool,
        lc: int,
    ) -> None:
        old = dst.get(key)
        if old is None:
            dst[key] = (w, sv, lc)
        else:
            dst[key] = (max(old[0], w), old[1] or sv, max(old[2], lc))

    def _check_line(w: int, sv: bool) -> None:
        nonlocal max_width
        if sv:
            if w > max_width:
                max_width = w
            if max_pixels is not None and w > max_pixels:
                raise TextWidthContractError(
                    f"{source_name}: rendered line is {w}px, exceeding {max_pixels}px"
                )

    for token in tokens:
        if _visible_scalar(token):
            assert token.scalar is not None
            try:
                glyph_w = _scalar_width(token.scalar, metrics, renderer=TextRenderer.TALK)
            except TextWidthContractError as error:
                raise TextWidthContractError(f"{source_name}: {error}") from error
            next_states: dict[tuple[bool, int | None], Tuple[int, bool, int]] = {}
            for (b_open, b_spk), (w, sv, lc) in talk_states.items():
                if not b_open or active_speaker != b_spk:
                    _check_line(w, sv)
                    lc_next = lc + (1 if sv else 0)
                    new_w = glyph_w
                else:
                    lc_next = lc
                    new_w = w + glyph_w
                _merge(next_states, (True, active_speaker), new_w, True, lc_next)
            talk_states = next_states
            max_physical_row_used = max(max_physical_row_used, physical_row + 1)
            continue
        if _is_substitution_token(token):
            sub_px = _substitution_advance(
                token,
                metrics=metrics,
                bounds=substitution_bounds,
                source_name=source_name,
                renderer=TextRenderer.TALK,
            )
            can_be_empty = _talk_substitution_can_be_empty(token)
            next_states = {}
            for (b_open, b_spk), (w, sv, lc) in talk_states.items():
                if not b_open or active_speaker != b_spk:
                    _check_line(w, sv)
                    lc_ne = lc + (1 if sv else 0)
                    new_w = sub_px
                else:
                    lc_ne = lc
                    new_w = w + sub_px
                _merge(next_states, (True, active_speaker), new_w, True, lc_ne)
                if can_be_empty:
                    _merge(next_states, (b_open, b_spk), w, sv, lc)
            talk_states = next_states
            max_physical_row_used = max(max_physical_row_used, physical_row + 1)
            continue
        inline_adv = _inline_control_advance(
            token,
            TextRenderer.TALK,
            talk_choice_advance=talk_choice_advance,
            talk_yes_no_advance=talk_yes_no_advance,
            talk_buy_sell_advance=talk_buy_sell_advance,
        )
        if inline_adv:
            next_states = {}
            for bk, (w, sv, lc) in talk_states.items():
                new_w = w + inline_adv
                _check_line(new_w, True)
                _merge(next_states, bk, new_w, True, lc)
            talk_states = next_states
            max_physical_row_used = max(max_physical_row_used, physical_row + 1)
            continue
        if token.kind == "control" and token.control is not None:
            if 0x08 <= token.control <= 0x0F:
                active_speaker = token.control - 8
                continue
            if token.control == 0x11:
                next_states = {}
                for (b_open, b_spk), (w, sv, lc) in talk_states.items():
                    if b_open and active_speaker == b_spk:
                        _check_line(w, sv)
                        _merge(next_states, (False, None), 0, False, lc + (1 if sv else 0))
                    else:
                        _merge(next_states, (b_open, b_spk), w, sv, lc)
                talk_states = next_states
                continue
        elif (
            token.kind == "extended"
            and token.scalar is not None
            and 0x0A <= token.scalar <= 0x11
        ):
            active_speaker = token.scalar - 0x0A
            continue
        if _hard_line_boundary(token, renderer=TextRenderer.TALK):
            if token.kind == "control" and token.control == 0x15:
                max_lc = 0
                for w, sv, lc in talk_states.values():
                    _check_line(w, sv)
                    max_lc = max(max_lc, lc + (1 if sv else 0))
                talk_states = {(False, None): (0, False, max_lc)}
            else:
                next_states = {}
                for bk, (w, sv, lc) in talk_states.items():
                    _check_line(w, sv)
                    _merge(next_states, bk, 0, False, lc + (1 if sv else 0))
                talk_states = next_states
                if token.kind == "control" and token.control == 0x01:
                    physical_row += 1
                if _ends_rendering(token, TextRenderer.TALK):
                    break

    if max_pixels is not None and max_pixels <= 0 and max_physical_row_used > 0:
        raise TextWidthContractError(
            f"{source_name}: visible content cannot fit in {max_pixels}px allocation"
        )
    line_count = 0
    for w, sv, lc in talk_states.values():
        _check_line(w, sv)
        line_count = max(line_count, lc + (1 if sv else 0))
    if max_lines is not None and max_physical_row_used > max_lines:
        raise TextWidthContractError(
            f"{source_name}: rendered row {max_physical_row_used}, exceeding "
            f"{max_lines}-row capacity"
        )
    return {
        "line_count": line_count,
        "max_line_width": max_width,
    }


def _tokens_to_raw_bytes(
    tokens: Sequence[StreamToken],
    *,
    native_english: bool,
) -> bytes:
    """Reconstruct raw pre-NUL bytes from tokens when validate_token_widths has no raw_payload."""
    parts: list[bytes] = []
    for tok in tokens:
        if tok.kind == "end":
            break
        if tok.kind == "scalar" and tok.scalar is not None:
            if tok.scalar == LEGACY_SJIS_SPACE_SCALAR and native_english:
                parts.append(b"\x81\x40")
            else:
                parts.append(chr(tok.scalar).encode("utf-8"))
        elif tok.kind == "control" and tok.control is not None:
            if tok.control == 0x10 and tok.argument is not None:
                parts.append(
                    bytes((0x10, tok.argument & 0xFF, (tok.argument >> 8) & 0xFF))
                )
            else:
                parts.append(bytes((tok.control,)))
        elif tok.kind == "extended" and tok.scalar is not None:
            if tok.argument is not None:
                parts.append(bytes((0x80, tok.scalar, tok.argument)))
            else:
                parts.append(bytes((0x80, tok.scalar)))
    return b"".join(parts)


def _tokens_to_raw_body_and_visible_scalars(
    tokens: Sequence[StreamToken],
    *,
    raw_payload: bytes | None,
    native_english: bool,
) -> Tuple[bytes, Tuple[Tuple[int, int], ...]]:
    """Return (pre-NUL raw body bytes, (offset, scalar) pairs for visible authored catalog glyphs).

    Intentional raw-control tokens and native/UTF-8 spacing special cases (0x81 0x40 in
    native English, U+3000 in UTF-8) are excluded from visible glyph coverage checks so
    runtime fallback-width modeling never masks a missing authored visible glyph (4938239676).
    """

    def _is_checked_visible_scalar(tok: StreamToken) -> bool:
        if not _visible_scalar(tok):
            return False
        if tok.scalar == LEGACY_SJIS_SPACE_SCALAR and native_english:
            return False
        if tok.scalar == 0x3000 and not native_english:
            return False
        return True

    visible_scalars: list[Tuple[int, int]] = []
    if raw_payload is not None:
        last_body_end = 0
        for tok in tokens:
            if tok.kind == "end":
                break
            tok_end = tok.offset + tok.length
            last_body_end = max(last_body_end, tok_end)
            if _is_checked_visible_scalar(tok):
                assert tok.scalar is not None
                visible_scalars.append((tok.offset, tok.scalar))
        return raw_payload[:last_body_end], tuple(visible_scalars)

    parts: list[bytes] = []
    cur_off = 0
    for tok in tokens:
        if tok.kind == "end":
            break
        chunk = b""
        if tok.kind == "scalar" and tok.scalar is not None:
            if tok.scalar == LEGACY_SJIS_SPACE_SCALAR and native_english:
                chunk = b"\x81\x40"
            else:
                chunk = chr(tok.scalar).encode("utf-8")
        elif tok.kind == "control" and tok.control is not None:
            if tok.control == 0x10 and tok.argument is not None:
                chunk = bytes((0x10, tok.argument & 0xFF, (tok.argument >> 8) & 0xFF))
            else:
                chunk = bytes((tok.control,))
        elif tok.kind == "extended" and tok.scalar is not None:
            if tok.argument is not None:
                chunk = bytes((0x80, tok.scalar, tok.argument))
            else:
                chunk = bytes((0x80, tok.scalar))
        if chunk:
            if _is_checked_visible_scalar(tok):
                assert tok.scalar is not None
                visible_scalars.append((cur_off, tok.scalar))
            parts.append(chunk)
            cur_off += len(chunk)
    return b"".join(parts), tuple(visible_scalars)


def _check_visible_catalog_glyph_coverage(
    visible_scalars: Sequence[Tuple[int, int]] | None,
    *,
    raw_body: bytes,
    drawn_end: int,
    metrics: WidthMetrics,
    source_name: str,
) -> None:
    """Verify every rendered authored visible glyph is supported by bytewise Text_DrawStringASCII (4938239676, 4940283006)."""
    if visible_scalars is not None:
        for offset, scalar in visible_scalars:
            if offset >= drawn_end:
                break
            _validate_bytewise_ascii_visible_scalar(
                scalar, metrics=metrics, source_name=source_name
            )
        return
    pos = 0
    limit = min(drawn_end, len(raw_body))
    while pos < limit:
        if (
            not metrics.is_native_english
            and pos + 3 <= limit
            and raw_body[pos : pos + 3] == b"\xE3\x80\x80"
        ):
            pos += 3
            continue
        raw_byte = raw_body[pos]
        if 0x20 <= raw_byte <= 0x7E and raw_byte not in metrics.ascii_widths:
            raise TextWidthContractError(
                f"{source_name}: {metrics.locale}/{metrics.style}: "
                f"ASCII U+{raw_byte:04X} is absent from the runtime font"
            )
        pos += 1


def _validate_bytewise_ascii_bytes(
    raw_body: bytes,
    *,
    metrics: WidthMetrics,
    max_pixels: int | None,
    max_lines: int | None,
    source_name: str,
    strict_ascii_glyphs: bool = False,
    visible_scalars: Sequence[Tuple[int, int]] | None = None,
) -> Dict[str, int]:
    """Validate raw bytes with exact src/fontgrp.c:Text_DrawStringASCII semantics.

    Applies bytewise measurement consistently across scalars, controls, and
    substitution opcodes (no dialogue-control or substitution dispatch), terminates
    on NUL (0x00) and line-breaks on LF/CHAR_NEWLINE (0x01) even inside multi-byte
    control sequences, retains the atomic 16px U+3000 (E3 80 80) special case when
    FE8_TEXT_UTF8_ENABLED is active (not native_english), and separately rejects
    missing authored visible catalog glyphs instead of silently admitting '?' (4938239676).
    """
    width = 0
    line_count = 0
    physical_row = 0
    max_physical_row_used = 0
    max_width = 0
    saw_visible = False
    idx = 0
    end = len(raw_body)
    while idx < end:
        raw_byte = raw_body[idx]
        if raw_byte == 0x00:
            break
        if raw_byte == 0x01:
            if saw_visible:
                max_width = max(max_width, width)
                if max_pixels is not None and width > max_pixels:
                    raise TextWidthContractError(
                        f"{source_name}: rendered line is {width}px, exceeding {max_pixels}px"
                    )
                line_count += 1
            physical_row += 1
            width = 0
            saw_visible = False
            idx += 1
            continue
        if (
            not metrics.is_native_english
            and idx + 3 <= end
            and raw_body[idx : idx + 3] == b"\xE3\x80\x80"
        ):
            glyph_w = 16
            idx += 3
        else:
            if raw_byte in metrics.ascii_widths:
                glyph_w = metrics.ascii_widths[raw_byte]
            elif strict_ascii_glyphs:
                raise TextWidthContractError(
                    f"{source_name}: byte 0x{raw_byte:02X} has no glyph in runtime font "
                    "for GetStringTextCenteredPos / GetStringTextLenASCII"
                )
            elif 0x3F in metrics.ascii_widths:
                glyph_w = metrics.ascii_widths[0x3F]
            else:
                _check_visible_catalog_glyph_coverage(
                    visible_scalars,
                    raw_body=raw_body,
                    drawn_end=idx + 1,
                    metrics=metrics,
                    source_name=source_name,
                )
                raise TextWidthContractError(
                    f"{source_name}: fallback glyph '?' (U+003F) is absent from runtime font"
                )
            idx += 1
        width += glyph_w
        saw_visible = True
        max_physical_row_used = max(max_physical_row_used, physical_row + 1)
    drawn_end = idx
    if saw_visible:
        max_width = max(max_width, width)
        if max_pixels is not None and width > max_pixels:
            raise TextWidthContractError(
                f"{source_name}: rendered line is {width}px, exceeding {max_pixels}px"
            )
        line_count += 1
    if max_pixels is not None and max_pixels <= 0 and max_physical_row_used > 0:
        raise TextWidthContractError(
            f"{source_name}: visible content cannot fit in {max_pixels}px allocation"
        )
    if max_lines is not None and max_physical_row_used > max_lines:
        raise TextWidthContractError(
            f"{source_name}: rendered row {max_physical_row_used}, exceeding "
            f"{max_lines}-row capacity"
        )
    _check_visible_catalog_glyph_coverage(
        visible_scalars,
        raw_body=raw_body,
        drawn_end=drawn_end,
        metrics=metrics,
        source_name=source_name,
    )
    return {
        "line_count": line_count,
        "max_line_width": max_width,
    }


def _validate_english_subtitle_bytes(
    raw_body: bytes,
    *,
    metrics: WidthMetrics,
    max_pixels: int | None,
    max_lines: int | None,
    source_name: str,
    strict_ascii_glyphs: bool = False,
    visible_scalars: Sequence[Tuple[int, int]] | None = None,
) -> Dict[str, int]:
    """Validate English subtitles with exact src/bb.c:InitSubtitleHelpText + PutSubtitleHelpText semantics.

    In src/fontgrp.c, English always routes Text_DrawCharacter -> Text_DrawCharacterAscii,
    GetCharTextLen -> GetCharTextLenASCII, and GetStringTextLen -> GetStringTextLenASCII
    (Text_UsesLocalizedFont() is FALSE for English even in multi-locale builds). Every byte
    > 0x01 (including controls such as 0x02 [2NL], 0x03 [A], 0x10, 0x80 ...) draws its glyph
    or fallback '?' glyph, splitting across SubtitleHelpProc.text[0..1] when cursor > 0xE0
    (224px) and bounding total GetStringTextLenASCII width by PutSubtitleHelpText's 13-entry
    lut[] (4937538425), while separately rejecting missing authored visible glyphs (4938239676).
    """

    end = len(raw_body)
    nul_pos = raw_body.find(0)
    if nul_pos != -1:
        end = nul_pos

    def _ascii_step(pos: int) -> tuple[int, int]:
        if (
            not metrics.is_native_english
            and pos + 3 <= end
            and raw_body[pos : pos + 3] == b"\xE3\x80\x80"
        ):
            return 16, pos + 3
        raw_byte = raw_body[pos]
        if raw_byte in metrics.ascii_widths:
            return metrics.ascii_widths[raw_byte], pos + 1
        if strict_ascii_glyphs:
            raise TextWidthContractError(
                f"{source_name}: byte 0x{raw_byte:02X} has no glyph in runtime font "
                "for GetStringTextCenteredPos / GetStringTextLenASCII"
            )
        if 0x3F in metrics.ascii_widths:
            return metrics.ascii_widths[0x3F], pos + 1
        _check_visible_catalog_glyph_coverage(
            visible_scalars,
            raw_body=raw_body,
            drawn_end=pos + 1,
            metrics=metrics,
            source_name=source_name,
        )
        raise TextWidthContractError(
            f"{source_name}: fallback glyph '?' (U+003F) is absent from runtime font"
        )

    # Simulate src/bb.c:54-77 `while (*iter > 1)` loop verbatim.
    cursors = [0, 0]
    sub_line = 0
    idx = 0
    saw_visible = False
    while idx < end and raw_body[idx] > 1:
        char_start = idx
        glyph_w, next_idx = _ascii_step(idx)
        cursors[sub_line] += glyph_w
        saw_visible = True
        idx = next_idx
        if cursors[sub_line] > 255:
            raise TextWidthContractError(
                f"{source_name}: subtitle cursor {cursors[sub_line]}px overflows u8 Text.x"
            )
        if cursors[sub_line] > 0xE0:
            sub_line += 1
            if sub_line >= 2:
                raise TextWidthContractError(
                    f"{source_name}: subtitle advances to text slot {sub_line}, "
                    "exceeding 2-entry SubtitleHelpProc.text capacity"
                )
            if metrics.is_native_english:
                # Native !FE8_TEXT_UTF8_ENABLED path (src/bb.c:66): `iter -= 2`.
                idx = next_idx - 2
                if idx < 0:
                    raise TextWidthContractError(
                        f"{source_name}: subtitle split rewinds before buffer start (src/bb.c:66)"
                    )
            else:
                # Shared UTF-8 path (src/bb.c:64): `iter = charStart`.
                idx = char_start
            rewind_w, _ = _ascii_step(idx)
            new_cursor = (cursors[0] - rewind_w) - 0xC0
            if new_cursor < 0 or new_cursor > 0xE0:
                raise TextWidthContractError(
                    f"{source_name}: subtitle cursor {new_cursor}px exceeds "
                    "SubtitleHelpProc.text[1] split threshold (224px)"
                )
            cursors[sub_line] = new_cursor

    # Reject any non-NUL/non-[NL] byte after [NL] (0x01) which InitSubtitleHelpText truncates.
    if idx < end and raw_body[idx] == 0x01:
        if any(b > 1 for b in raw_body[idx + 1 : end]):
            raise TextWidthContractError(
                f"{source_name}: subtitle contains visible content after [NL], "
                "which InitSubtitleHelpText truncates (src/bb.c:54)"
            )

    # Simulate src/bb.c:79 `proc->textCount = ((GetStringTextLen(proc->string) + 16) >> 5) + 1`.
    total_width = 0
    pos = 0
    while pos < end and raw_body[pos] > 1:
        step_w, pos = _ascii_step(pos)
        total_width += step_w

    if saw_visible:
        sprite_count = ((total_width + 16) >> 5) + 1
        if sprite_count > 13:
            raise TextWidthContractError(
                f"{source_name}: subtitle width {total_width}px requires "
                f"{sprite_count} sprite segments, exceeding 13-entry PutSubtitleHelpText lut"
            )
        if max_pixels is not None and total_width > max_pixels:
            raise TextWidthContractError(
                f"{source_name}: rendered line is {total_width}px, exceeding "
                f"{max_pixels}px"
            )
    if max_pixels is not None and max_pixels <= 0 and saw_visible:
        raise TextWidthContractError(
            f"{source_name}: visible content cannot fit in {max_pixels}px allocation"
        )
    if max_lines is not None and saw_visible and max_lines < 1:
        raise TextWidthContractError(
            f"{source_name}: rendered row 1, exceeding {max_lines}-row capacity"
        )
    _check_visible_catalog_glyph_coverage(
        visible_scalars,
        raw_body=raw_body,
        drawn_end=pos,
        metrics=metrics,
        source_name=source_name,
    )
    return {
        "line_count": 1 if saw_visible else 0,
        "max_line_width": total_width,
    }


def validate_token_widths(
    tokens: Sequence[StreamToken],
    *,
    metrics: WidthMetrics,
    max_pixels: int | None,
    source_name: str,
    renderer: TextRenderer = TextRenderer.TEXT,
    substitution_bounds: SubstitutionBounds | None = None,
    max_lines: int | None = None,
    raw_payload: bytes | None = None,
    strict_ascii_glyphs: bool = False,
    bytewise_ascii: bool = False,
    choice_post_cursor: int | None = None,
    talk_choice_advance: int = 0x80,
    talk_yes_no_advance: int | None = None,
    talk_buy_sell_advance: int | None = None,
) -> Dict[str, int]:
    use_bytewise_ascii = _uses_bytewise_ascii_system_renderer(
        metrics, renderer, bytewise_ascii=bytewise_ascii
    )
    if use_bytewise_ascii or (
        renderer == TextRenderer.SUBTITLE
        and (metrics.is_native_english or metrics.locale == "en")
    ):
        raw_body, visible_scalars = _tokens_to_raw_body_and_visible_scalars(
            tokens,
            raw_payload=raw_payload,
            native_english=metrics.is_native_english,
        )
        if use_bytewise_ascii:
            return _validate_bytewise_ascii_bytes(
                raw_body,
                metrics=metrics,
                max_pixels=max_pixels,
                max_lines=max_lines,
                source_name=source_name,
                strict_ascii_glyphs=strict_ascii_glyphs,
                visible_scalars=visible_scalars,
            )
        return _validate_english_subtitle_bytes(
            raw_body,
            metrics=metrics,
            max_pixels=max_pixels,
            max_lines=max_lines,
            source_name=source_name,
            strict_ascii_glyphs=strict_ascii_glyphs,
            visible_scalars=visible_scalars,
        )
    if renderer == TextRenderer.TALK:
        return _validate_talk_token_widths(
            tokens,
            metrics=metrics,
            max_pixels=max_pixels,
            source_name=source_name,
            substitution_bounds=substitution_bounds,
            max_lines=max_lines,
            talk_choice_advance=talk_choice_advance,
            talk_yes_no_advance=talk_yes_no_advance,
            talk_buy_sell_advance=talk_buy_sell_advance,
        )
    boundaries = _renderer_line_boundaries(tokens, renderer)
    eff_choice_cursor = _effective_choice_post_cursor(choice_post_cursor)
    width = 0
    line_count = 0
    physical_row = 0
    max_physical_row_used = 0
    max_width = 0
    saw_visible = False
    # Exact src/bb.c:InitSubtitleHelpText + PutSubtitleHelpText capacity tracking:
    # SubtitleHelpProc.text[2] splits when cursor > 0xE0 (224px) by subtracting 0xC0 (192px)
    # and incrementing line (must stay < 2), and PutSubtitleHelpText's lut[] has 13 entries
    # (proc->textCount = ((total_width + 16) >> 5) + 1 <= 13 -> total_width <= 399px).
    sub_line = 0
    sub_cursor = 0
    saw_subtitle_nl = False
    en_bytewise_sys = _uses_bytewise_ascii_system_renderer(metrics, renderer)
    for token in tokens:
        if _visible_scalar(token):
            assert token.scalar is not None
            if renderer == TextRenderer.SUBTITLE and saw_subtitle_nl:
                raise TextWidthContractError(
                    f"{source_name}: subtitle contains visible content after [NL], "
                    "which InitSubtitleHelpText truncates (src/bb.c:54)"
                )
            try:
                if en_bytewise_sys:
                    glyph_w = _bytewise_ascii_token_width(
                        token,
                        metrics=metrics,
                        raw_payload=raw_payload,
                        source_name=source_name,
                        strict_ascii_glyphs=strict_ascii_glyphs,
                    )
                else:
                    glyph_w = _scalar_width(token.scalar, metrics, renderer=renderer)
            except TextWidthContractError as error:
                raise TextWidthContractError(f"{source_name}: {error}") from error
            width += glyph_w
            if renderer == TextRenderer.SUBTITLE:
                sub_cursor += glyph_w
                if sub_cursor > 0xE0:
                    sub_line += 1
                    if sub_line >= 2:
                        raise TextWidthContractError(
                            f"{source_name}: subtitle advances to text slot {sub_line}, "
                            "exceeding 2-entry SubtitleHelpProc.text capacity"
                        )
                    sub_cursor = (sub_cursor - glyph_w) - 0xC0 + glyph_w
                    if sub_cursor > 0xE0:
                        raise TextWidthContractError(
                            f"{source_name}: subtitle cursor {sub_cursor}px exceeds "
                            "SubtitleHelpProc.text[1] split threshold (224px)"
                        )
            saw_visible = True
            max_physical_row_used = max(max_physical_row_used, physical_row + 1)
            continue
        if _is_substitution_token(token) and not _uses_bytewise_ascii_system_renderer(
            metrics, renderer
        ):
            if renderer == TextRenderer.SUBTITLE and saw_subtitle_nl:
                raise TextWidthContractError(
                    f"{source_name}: subtitle contains substitution after [NL], "
                    "which InitSubtitleHelpText truncates (src/bb.c:54)"
                )
            sub_px = _substitution_advance(
                token,
                metrics=metrics,
                bounds=substitution_bounds,
                source_name=source_name,
                renderer=renderer,
            )
            width += sub_px
            if renderer == TextRenderer.SUBTITLE and sub_px > 0:
                sub_cursor += sub_px
                while sub_cursor > 0xE0:
                    sub_line += 1
                    if sub_line >= 2:
                        raise TextWidthContractError(
                            f"{source_name}: subtitle substitution advances to text slot {sub_line}, "
                            "exceeding 2-entry SubtitleHelpProc.text capacity"
                        )
                    sub_cursor -= 0xC0
            saw_visible = True
            max_physical_row_used = max(max_physical_row_used, physical_row + 1)
            continue
        if renderer == TextRenderer.HELPBOX and metrics.is_native_english:
            # Non-UTF-8 StartHelpBoxExtInternal / ApplyHelpBoxContentSize_bug premeasure
            # via GetStringTextBox / HelpBoxDescriptionHasVisibleContent -> GetStringTextLenASCII
            # (src/fontgrp.c:1230-1241), which indexes gActiveFont->glyphs[b] without a NULL
            # guard for every byte except 0x00 and 0x01. Trailing 0x1F runs are stripped by
            # SetMsgTerminator before premeasurement; any remaining interior 0x1F MUST have
            # a valid glyph in the selected font and contributes its real advance width.
            if token.kind == "control" and token.control == 0x1F:
                if 0x1F not in metrics.ascii_widths:
                    raise TextWidthContractError(
                        f"{source_name}: interior 0x1F glyph is missing in non-UTF-8 HelpBox"
                    )
                adv_1f = metrics.ascii_widths[0x1F]
                if adv_1f:
                    width += adv_1f
                    saw_visible = True
                    max_physical_row_used = max(max_physical_row_used, physical_row + 1)
                    max_width = max(max_width, width)
                    if max_pixels is not None and width > max_pixels:
                        raise TextWidthContractError(
                            f"{source_name}: rendered line is {width}px, exceeding {max_pixels}px"
                        )
                continue
            if token.kind == "control" and token.control != 0x01:
                raise TextWidthContractError(
                    f"{source_name}: control opcode 0x{token.control:02X} is unsupported "
                    "in non-UTF-8 HelpBox"
                )
            if token.kind == "extended":
                raise TextWidthContractError(
                    f"{source_name}: extended control 0x80 0x{token.scalar:02X} is unsupported "
                    "in non-UTF-8 HelpBox"
                )
        elif _uses_bytewise_ascii_system_renderer(metrics, renderer) or (
            renderer
            in (
                TextRenderer.BOX,
                TextRenderer.BOX_MEASURE,
                TextRenderer.CG,
                TextRenderer.CG_MEASURE,
            )
            and metrics.is_native_english
        ):
            adv = _native_raw_control_width(
                token,
                metrics=metrics,
                renderer=renderer,
                raw_payload=raw_payload,
                source_name=source_name,
            )
            if adv:
                width += adv
                saw_visible = True
                max_physical_row_used = max(max_physical_row_used, physical_row + 1)
                max_width = max(max_width, width)
                if max_pixels is not None and width > max_pixels:
                    raise TextWidthContractError(
                        f"{source_name}: rendered line is {width}px, exceeding {max_pixels}px"
                    )
                continue
            if _uses_bytewise_ascii_system_renderer(metrics, renderer) and (
                (token.kind == "control" and token.control != 0x01)
                or (token.kind == "extended" and token.scalar is not None)
            ):
                continue
        if (
            renderer in (TextRenderer.CG_MEASURE, TextRenderer.BOX_MEASURE)
            and token.kind == "control"
            and token.control in (0x18, 0x19)
        ):
            if saw_visible:
                max_width = max(max_width, width)
                if max_pixels is not None and width > max_pixels:
                    raise TextWidthContractError(
                        f"{source_name}: rendered line is {width}px, exceeding "
                        f"{max_pixels}px"
                    )
                line_count += 1
            if choice_post_cursor is not None:
                max_width = max(max_width, choice_post_cursor)
                saw_visible = True
                if max_pixels is not None and choice_post_cursor > max_pixels:
                    raise TextWidthContractError(
                        f"{source_name}: rendered line is {choice_post_cursor}px, exceeding "
                        f"{max_pixels}px"
                    )
            width = 0
            continue
        if (
            renderer in (TextRenderer.CG, TextRenderer.BOX)
            and token.kind == "control"
            and token.control in (0x18, 0x19)
        ):
            if saw_visible:
                max_width = max(max_width, width)
                if max_pixels is not None and width > max_pixels:
                    raise TextWidthContractError(
                        f"{source_name}: rendered line is {width}px, exceeding "
                        f"{max_pixels}px"
                    )
                if renderer == TextRenderer.CG:
                    line_count += 1
            if renderer == TextRenderer.CG:
                # src/cgtext.c:1258-1290 increments parent->thIndex++ before StartYesNoChoice,
                # starting a new row and leaving Text.x after the second choice label.
                physical_row += 1
            # src/cgtext.c:1695-1717 & src/helpbox.c:1847-1865: StartYesNoChoice draws
            # both choice labels via Text_InsertDrawString(th, firstX/secondX, ...) on the
            # active SpriteText row (tile_width=32 -> 256px) and leaves th->x at
            # secondX + secondWidth (NOT 0).
            width = eff_choice_cursor
            saw_visible = True
            max_physical_row_used = max(max_physical_row_used, physical_row + 1)
            max_width = max(max_width, width)
            if max_pixels is not None and width > max_pixels:
                raise TextWidthContractError(
                    f"{source_name}: rendered line is {width}px, exceeding "
                    f"{max_pixels}px"
                )
            continue
        inline_adv = _inline_control_advance(token, renderer)
        if inline_adv:
            width += inline_adv
            saw_visible = True
            max_physical_row_used = max(max_physical_row_used, physical_row + 1)
        padding = _caret_padding(token, renderer)
        if padding:
            saw_visible = True
            max_physical_row_used = max(max_physical_row_used, physical_row + 1)
        if not padding and not inline_adv and token.offset not in boundaries:
            continue
        measured_width = width + padding
        if saw_visible:
            max_width = max(max_width, measured_width)
            if renderer == TextRenderer.SUBTITLE:
                sprite_count = ((measured_width + 16) >> 5) + 1
                if sprite_count > 13:
                    raise TextWidthContractError(
                        f"{source_name}: subtitle width {measured_width}px requires "
                        f"{sprite_count} sprite segments, exceeding 13-entry PutSubtitleHelpText lut"
                    )
            if max_pixels is not None and measured_width > max_pixels:
                raise TextWidthContractError(
                    f"{source_name}: rendered line is {measured_width}px, exceeding "
                    f"{max_pixels}px"
                )
        if token.offset not in boundaries:
            continue
        if saw_visible:
            line_count += 1
        if token.kind == "control" and token.control == 0x01:
            physical_row += 1
            if renderer == TextRenderer.SUBTITLE:
                saw_subtitle_nl = True
        elif renderer == TextRenderer.CG and token.kind == "control" and token.control == 0x02:
            physical_row = 0
        width = 0
        saw_visible = False
        if _ends_rendering(token, renderer):
            if renderer == TextRenderer.SUBTITLE and token.kind == "control" and token.control == 0x01:
                continue
            break
    if max_pixels is not None and max_pixels <= 0 and saw_visible:
        raise TextWidthContractError(
            f"{source_name}: visible content cannot fit in {max_pixels}px allocation"
        )
    if max_lines is not None and max_physical_row_used > max_lines:
        raise TextWidthContractError(
            f"{source_name}: rendered row {max_physical_row_used}, exceeding "
            f"{max_lines}-row capacity"
        )
    return {
        "line_count": line_count,
        "max_line_width": max_width,
    }


def _measure_box_dialogue_page_height(
    tokens: Sequence[StreamToken], start_idx: int
) -> int:
    """Mirror src/helpbox.c:GetBoxDialogueSize height output (hOut) for one page."""
    h = 16
    max_h = 0
    for tok in tokens[start_idx:]:
        if tok.kind == "end":
            break
        if tok.kind == "control" and tok.control is not None:
            ctrl = tok.control
            if ctrl in (0x00, 0x12, 0x13, 0x14):
                break
            if ctrl == 0x01:  # [NL]
                h += 16
            elif ctrl in (0x02, 0x03):  # [NL2], [A]
                if max_h < h:
                    max_h = h
                h = 0
    if max_h < h:
        max_h = h
    return max_h


def _validate_box_dialogue_rows(
    tokens: Sequence[StreamToken],
    *,
    max_rows: int,
    clear_rows: int | None = None,
    nl2_clear_rows: int | None = None,
    initial_page_rows: int | None = None,
    native_english: bool = False,
    source_name: str,
) -> None:
    """Validate BoxDialogue initialized-row capacity and page/scroll transitions (src/helpbox.c).

    InitBoxDialogue initializes gBoxDialogueConf.texts[0..max_rows-1]:
      - 3 rows for ordinary StartBoxDialogue/StartBoxDialogueExt and event modes 4/5
      - 5 rows for yellow tutorial boxes (config & 0x10 and not config & 0x20, event mode 3)
      - (config >> 8) rows when (config & 1) != 0 (bounded by the 5-slot texts[] array)
    BoxDialogue_ClearTextLines (src/helpbox.c:1758-1768) does NOT inspect (config & 1): it
    always clears texts[0..2] (3 rows) and clears texts[0..4] (5 rows) whenever (config & 0x10)
    is set and (config & 0x20) is clear. High-level DrawBoxDialogueText measures hInner via
    GetBoxDialogueSize, whereas direct StartBoxDialogueDrawText(msg, x, y) sets proc->unk_55
    from caller's y / 16 clamped to 0..5 (src/helpbox.c:2254, 2278-2295).
    BoxDialogueInterpreter_Main scrolls on [NL] only when unk_55 == current_line + 1; otherwise
    current_line++ advances into the next texts[] slot. [NL2] (0x02) consumes an optional [NL]
    and, when not followed by [X], either calls BoxDialogue_ClearTextLines (when config & 0x10)
    or scrolls current_line to 0 without changing unk_55. [0x12..0x14] (and non-UTF-8 0x80
    fallthrough) consume an optional [NL], call BoxDialogue_ClearTextLines (clearing clear_rows
    slots), reset current_line = 0, and recompute unk_55 via GetBoxDialogueSize -> u8 unk_57 -> ResizeBox.
    """
    if max_rows < 0 or max_rows > 5:
        raise TextWidthContractError(
            f"{source_name}: BoxDialogue initialized row capacity {max_rows} is outside "
            "valid 5-slot gBoxDialogueConf.texts range 0..5"
        )
    eff_clear_rows = 3 if clear_rows is None else int(clear_rows)
    eff_nl2_clear_rows = 0 if nl2_clear_rows is None else int(nl2_clear_rows)

    def _start_page(start_idx: int, *, is_resize: bool) -> int:
        page_h = _measure_box_dialogue_page_height(tokens, start_idx)
        if is_resize and page_h > 255:
            raise TextWidthContractError(
                f"{source_name}: resized BoxDialogue page height {page_h}px overflows u8 unk_57"
            )
        unk_55 = min(5, max(0, page_h // 16))
        if unk_55 > max_rows:
            raise TextWidthContractError(
                f"{source_name}: BoxDialogue page requires {unk_55} text rows "
                f"(height {page_h}px), exceeding {max_rows}-row initialized capacity"
            )
        return unk_55

    if initial_page_rows is not None:
        if initial_page_rows < 0 or initial_page_rows > 5:
            raise TextWidthContractError(
                f"{source_name}: BoxDialogue initial scrolling height {initial_page_rows} "
                "is outside valid 0..5 range"
            )
        unk_55 = initial_page_rows
    else:
        unk_55 = _start_page(0, is_resize=False)
    current_line = 0
    idx = 0
    count = len(tokens)
    while idx < count:
        tok = tokens[idx]
        if tok.kind == "end":
            break
        if tok.kind == "control" and tok.control is not None:
            ctrl = tok.control
            if ctrl == 0x00:  # [X]
                break
            if ctrl in (0x12, 0x13, 0x14):  # [NormalPrint] / [FastPrint] / [CloseSpeechFast]
                if max_rows < eff_clear_rows:
                    raise TextWidthContractError(
                        f"{source_name}: BoxDialogue opcode 0x{ctrl:02X} clears "
                        f"texts[0..{eff_clear_rows - 1}], exceeding {max_rows}-row initialized capacity"
                    )
                idx += 1
                if idx < count and tokens[idx].kind == "control" and tokens[idx].control == 0x01:
                    idx += 1
                current_line = 0
                unk_55 = _start_page(idx, is_resize=True)
                continue
            if ctrl == 0x01:  # [NL]
                if unk_55 == current_line + 1:
                    if current_line >= max_rows or unk_55 > max_rows:
                        raise TextWidthContractError(
                            f"{source_name}: BoxDialogue scroll touches row "
                            f"{max(current_line + 1, unk_55)}, exceeding "
                            f"{max_rows}-row initialized capacity"
                        )
                else:
                    current_line += 1
                    if current_line >= max_rows:
                        raise TextWidthContractError(
                            f"{source_name}: BoxDialogue advances to row {current_line + 1} "
                            f"(texts[{current_line}]), exceeding {max_rows}-row initialized capacity"
                        )
                idx += 1
                continue
            if ctrl == 0x02:  # [NL2]
                idx += 1
                if idx < count and tokens[idx].kind == "control" and tokens[idx].control == 0x01:
                    idx += 1
                if idx >= count or tokens[idx].kind == "end" or (
                    tokens[idx].kind == "control" and tokens[idx].control == 0x00
                ):
                    break
                if eff_nl2_clear_rows > 0:
                    if max_rows < eff_nl2_clear_rows:
                        raise TextWidthContractError(
                            f"{source_name}: BoxDialogue [2NL] clears "
                            f"texts[0..{eff_nl2_clear_rows - 1}], exceeding {max_rows}-row initialized capacity"
                        )
                elif current_line >= max_rows or unk_55 > max_rows:
                    raise TextWidthContractError(
                        f"{source_name}: BoxDialogue [2NL] page clear touches row "
                        f"{max(current_line + 1, unk_55)}, exceeding "
                        f"{max_rows}-row initialized capacity"
                    )
                current_line = 0
                continue
            if ctrl in (0x03, 0x18, 0x19):  # [A], [Yes], [No]
                if current_line >= max_rows:
                    raise TextWidthContractError(
                        f"{source_name}: BoxDialogue opcode 0x{ctrl:02X} uses row "
                        f"{current_line + 1} (texts[{current_line}]), exceeding "
                        f"{max_rows}-row initialized capacity"
                    )
                idx += 1
                continue
            if ctrl in (0x04, 0x05, 0x06, 0x07):  # pause controls
                idx += 1
                continue
            if current_line >= max_rows:
                raise TextWidthContractError(
                    f"{source_name}: BoxDialogue renders on row {current_line + 1} "
                    f"(texts[{current_line}]), exceeding {max_rows}-row initialized capacity"
                )
            idx += 1
            continue
        if tok.kind == "extended":
            if _is_substitution_token(tok):
                if current_line >= max_rows:
                    raise TextWidthContractError(
                        f"{source_name}: BoxDialogue substitution renders on row "
                        f"{current_line + 1} (texts[{current_line}]), exceeding "
                        f"{max_rows}-row initialized capacity"
                    )
            elif native_english and tok.scalar not in (0x04, 0x21, 0x25):
                # Under #ifndef FE8_TEXT_UTF8_ENABLED (src/helpbox.c:1866-1925), any
                # non-substitution 0x80 opcode other than 0x04/0x21/0x25 falls through to
                # case 0x12..0x14 and calls BoxDialogue_ClearTextLines + ResizeBox.
                if max_rows < eff_clear_rows:
                    raise TextWidthContractError(
                        f"{source_name}: BoxDialogue extended opcode 0x80 0x{tok.scalar or 0:02X} "
                        f"clears texts[0..{eff_clear_rows - 1}], exceeding {max_rows}-row initialized capacity"
                    )
                idx += 1
                if idx < count and tokens[idx].kind == "control" and tokens[idx].control == 0x01:
                    idx += 1
                current_line = 0
                unk_55 = _start_page(idx, is_resize=True)
                continue
            idx += 1
            continue
        if current_line >= max_rows:
            raise TextWidthContractError(
                f"{source_name}: BoxDialogue renders on row {current_line + 1} "
                f"(texts[{current_line}]), exceeding {max_rows}-row initialized capacity"
            )
        idx += 1


def _cg_right_anchor_visible_px(anchor_x: int, anchor_bg_off_x: int, box_width: int) -> int:
    """Mirror CgText_AdjustBoxPosition + CgText_Display horizontal visibility for right-aligned CG boxes."""
    adj_x = ((anchor_x & 0xFF) + (~box_width)) & 0xFF
    screen_x = ((adj_x * 8) - (anchor_bg_off_x & 0xFFFF)) & 0x1FF
    if screen_x >= 240:
        return 0
    return min(box_width * 8, 240 - screen_x)


def validate_payload_width(
    payload: bytes,
    *,
    metrics: WidthMetrics,
    max_pixels: int | None,
    source_name: str,
    renderer: TextRenderer = TextRenderer.TEXT,
    substitution_bounds: SubstitutionBounds | None = None,
    max_lines: int | None = None,
    cg_auto_size: bool = False,
    cg_auto_right_anchors: Sequence[Tuple[int, int]] = (),
    strict_ascii_glyphs: bool = False,
    cg_box_height: int | None = None,
    bytewise_ascii: bool = False,
    box_clear_rows: int | None = None,
    box_nl2_clear_rows: int | None = None,
    box_initial_page_rows: int | None = None,
    choice_post_cursor: int | None = None,
    choice_measure_width: int | None = None,
    choice_pair_widths: Sequence[Tuple[int, int]] = (),
    talk_choice_advance: int = 0x80,
    talk_yes_no_advance: int | None = None,
    talk_buy_sell_advance: int | None = None,
) -> Dict[str, int]:
    """Reject any control-delimited rendered line exceeding its VWF or row limit."""

    tokens = list(
        _tokenize_payload(
            payload, source_name=source_name, native_english=metrics.is_native_english
        )
    )
    if metrics.is_native_english or metrics.locale == "en" or bytewise_ascii:
        # Mirror src/msg.c:SetMsgTerminator / SetLocalizedMsgTerminator on token boundaries
        # so trailing standalone 0x1F ([.]) control runs before [X] (0x00) are stripped
        # without touching 0x80 0x1F or interior 0x1F.
        end_toks = (
            [tokens.pop()]
            if (tokens and (tokens[-1].kind == "end" or (tokens[-1].kind == "control" and tokens[-1].control == 0x00)))
            else []
        )
        if end_toks:
            while tokens and tokens[-1].kind == "control" and tokens[-1].control == 0x1F:
                tokens.pop()
        effective_end = (tokens[-1].offset + tokens[-1].length) if tokens else 0
        tokens.extend(end_toks)
    else:
        effective_end = (tokens[-1].offset + tokens[-1].length) if tokens else 0
    if not bytewise_ascii and renderer == TextRenderer.HELPBOX and metrics.is_native_english:
        # Validate the raw non-UTF-8 byte stream on tokenized bounds: allow supported
        # special-transform substitutions (0x80 0x12..0x15, 0x20 [Tact], 0x22 [Item],
        # expanded by StringInsertSpecialPrefixIfNeeded before measurement/drawing),
        # while rejecting all other extended controls (e.g. 0x80 0x01) and unsupported
        # single-byte controls that trigger NULL glyph dereference in GetStringTextLenASCII.
        # Interior 0x1F bytes remaining after SetMsgTerminator trailing-run stripping require
        # an actual glyph entry in metrics.ascii_widths.
        body = payload[:effective_end]
        pos = 0
        while pos < len(body):
            b = body[pos]
            if b == 0x80:
                if pos + 1 < len(body) and body[pos + 1] in (0x12, 0x13, 0x14, 0x15, 0x20, 0x22):
                    pos += 2
                    continue
                raise TextWidthContractError(
                    f"{source_name}: extended control 0x80 is unsupported in non-UTF-8 HelpBox"
                )
            if b == 0x1F and 0x1F not in metrics.ascii_widths:
                raise TextWidthContractError(
                    f"{source_name}: interior 0x1F glyph is missing in non-UTF-8 HelpBox"
                )
            if b < 0x20 and b not in (0x01, 0x1F):
                raise TextWidthContractError(
                    f"{source_name}: control opcode 0x{b:02X} is unsupported in non-UTF-8 HelpBox"
                )
            pos += 1
    cg_choice_heights: list[int] = []
    if cg_auto_size:
        # Mirror src/cgtext.c:GetCgTextBoxDimensions (lines 863-975) and
        # CgText_Init (line 356: `for (i = 0; i <= proc->boxHeight / 2; i++)`
        # over 6-entry `gCgTextSt.texts[6]` in include/cgtext.h).
        # Note: native English GetCgTextBoxDimensions resets `h` only on [2NL] (0x02),
        # whereas the UTF-8 path resets `h` on both [2NL] (0x02) and [A] (0x03).
        reset_ctrls = (0x02,) if metrics.is_native_english else (0x02, 0x03)
        cur_h = 16
        max_h = 0
        for tok in tokens:
            if tok.kind == "control" and tok.control is not None:
                if tok.control in (0x01, 0x18, 0x19):
                    cur_h += 16
                elif tok.control in reset_ctrls:
                    if cur_h > max_h:
                        max_h = cur_h
                    cur_h = 0
        if cur_h > max_h:
            max_h = cur_h
        auto_box_height = max_h // 8
        required_slots = (auto_box_height // 2) + 1
        if required_slots > 6:
            raise TextWidthContractError(
                f"{source_name}: auto-sized CG page requires {required_slots} Text slots "
                f"(height {max_h}px), exceeding 6-slot CgTextSt.texts capacity"
            )
        cg_choice_heights.append(auto_box_height)
    if cg_box_height is not None:
        cg_choice_heights.append(cg_box_height)
    if cg_choice_heights and renderer in (TextRenderer.CG, TextRenderer.CG_MEASURE):
        # Mirror src/cgtext.c:1094-1114 (`CgText_Display` draws full rows only while
        # `iy < boxHeight / 2`, so displayed row indices are `0..(boxHeight // 2) - 1`,
        # capped at `CgTextSt.texts[0..5]`),
        # src/cgtext.c:1315 (`[NL]` scrolls once `thIndex + 1 >= boxHeight / 2`),
        # src/cgtext.c:1374-1394 & 1532/1553 (`[2NL]` consumes optional `[NL]` and resets `thIndex = 0`),
        # and src/cgtext.c:1258-1290 (`[Yes]` 0x18 / `[No]` 0x19 increment `thIndex++` unconditionally
        # and pass `pTexts[thIndex]` without checking `boxHeight / 2` or scrolling, 4924954429,
        # 4932931079, 4957838409).
        # Note: `[A]` (0x03) waits for input without resetting `thIndex`, so UTF-8 auto-sized boxes
        # must feed their measured auto-size height into this check too (preserving any stricter fixed height).
        for eff_cg_box_height in sorted(dict.fromkeys(cg_choice_heights)):
            displayed_rows = min(eff_cg_box_height // 2, 6)
            if displayed_rows <= 0 and any(
                _visible_scalar(tok)
                or _is_substitution_token(tok)
                or (tok.kind == "control" and tok.control in (0x18, 0x19))
                for tok in tokens
            ):
                raise TextWidthContractError(
                    f"{source_name}: CG boxHeight={eff_cg_box_height} displays 0 full rows "
                    "(iy < boxHeight / 2 in CgText_Display), rejecting visible payload"
                )
            max_displayed_idx = displayed_rows - 1
            th_index = 0
            skip_nl_after_2nl = False
            for tok in tokens:
                if tok.kind == "control" and tok.control is not None:
                    ctrl = tok.control
                    if ctrl == 0x02:  # [2NL]
                        th_index = 0
                        skip_nl_after_2nl = True
                        continue
                    if ctrl == 0x01:  # [NL]
                        if skip_nl_after_2nl:
                            skip_nl_after_2nl = False
                            continue
                        if th_index + 1 < (eff_cg_box_height // 2):
                            th_index += 1
                        continue
                    skip_nl_after_2nl = False
                    if ctrl in (0x18, 0x19):  # [Yes] / [No]
                        th_index += 1
                        if th_index > max_displayed_idx:
                            row_desc = (
                                f"0..{max_displayed_idx}"
                                if max_displayed_idx >= 0
                                else "none"
                            )
                            raise TextWidthContractError(
                                f"{source_name}: CG choice opcode 0x{ctrl:02X} advances thIndex "
                                f"to {th_index}, exceeding displayed CgTextSt.texts rows "
                                f"{row_desc} (boxHeight={eff_cg_box_height})"
                            )
                else:
                    skip_nl_after_2nl = False

    # For strict ASCII premeasurement (GetStringTextCenteredPos -> GetStringTextLenASCII
    # in src/fontgrp.c:1230-1241), every raw byte > 1 before effective_end (after
    # SetMsgTerminator strips trailing [.] 0x1F runs before [X]) and before 0x00/0x01
    # dereferences gActiveFont->glyphs[*str] (with atomic 3-byte U+3000 skip under FE8_TEXT_UTF8_ENABLED).
    if strict_ascii_glyphs and _uses_bytewise_ascii_system_renderer(
        metrics, renderer, bytewise_ascii=bytewise_ascii
    ):
        idx = 0
        while idx < effective_end:
            raw_byte = payload[idx]
            if raw_byte <= 1:
                break
            if (
                not metrics.is_native_english
                and idx + 3 <= effective_end
                and payload[idx : idx + 3] == b"\xE3\x80\x80"
            ):
                idx += 3
                continue
            if raw_byte not in metrics.ascii_widths:
                raise TextWidthContractError(
                    f"{source_name}: byte 0x{raw_byte:02X} has no glyph in runtime font "
                    "for GetStringTextCenteredPos / GetStringTextLenASCII"
                )
            idx += 1

    if renderer == TextRenderer.BOX and max_lines is not None:
        _validate_box_dialogue_rows(
            tokens,
            max_rows=max_lines,
            clear_rows=box_clear_rows,
            nl2_clear_rows=box_nl2_clear_rows,
            initial_page_rows=box_initial_page_rows,
            native_english=metrics.is_native_english,
            source_name=source_name,
        )

    if cg_auto_size and renderer == TextRenderer.CG:
        # Mirror CgText_Init (src/cgtext.c:302-308): when boxWidth < 0, native sizing
        # calls GetCgTextBoxDimensions (ignoring Yes/No choice labels and resetting on [A])
        # and rounds boxWidth = (width + 7) / 8, so CgText_Display clips rendered rows at
        # boxWidth * 8 px (or the right-aligned visible viewport). Validate every supported
        # correlated substitution state `(CG_MEASURE width, CG draw width)` against its own
        # measured-and-rounded box width, not only empty substitutions or independent maxima
        # (4959056351, 4960207706, 4960935509).
        has_tact = any(tok.kind == "extended" and tok.scalar == 0x20 for tok in tokens)
        has_item = any(tok.kind == "extended" and tok.scalar == 0x22 for tok in tokens)
        has_char = any(
            tok.kind == "extended" and tok.scalar in (0x12, 0x13, 0x14, 0x15)
            for tok in tokens
        )
        has_num = any(tok.kind == "extended" and tok.scalar == 0x05 for tok in tokens)

        def _select_cg_states(
            raw_states: Sequence[Tuple[int, int]],
            fallback_m: int,
            fallback_d: int,
        ) -> Tuple[Tuple[int, int], ...]:
            by_m: dict[int, int] = {0: 0}
            if raw_states:
                for sm, sd in raw_states:
                    if sd > by_m.get(sm, -1):
                        by_m[sm] = sd
            if fallback_d > by_m.get(fallback_m, -1):
                by_m[fallback_m] = fallback_d
            ordered = sorted(by_m.items())
            if cg_auto_right_anchors:
                return tuple(ordered)
            # Without right-aligned anchors, keep every state with draw > meas (divergent
            # cross-locale expansions) plus exact Pareto-undominated endpoints `(0, 0)` and
            # max draw so validation is both exact and bounded.
            kept: list[Tuple[int, int]] = []
            max_d_so_far = -1
            for sm, sd in ordered:
                if sd > max_d_so_far:
                    kept.append((sm, sd))
                    max_d_so_far = sd
            return tuple(kept) if kept else ((0, 0),)

        sub = substitution_bounds
        tact_opts = (
            _select_cg_states(
                sub.cg_tact_states,
                sub.tact_width_for(TextRenderer.CG_MEASURE),
                sub.tact_width_for(TextRenderer.CG),
            )
            if (has_tact and sub is not None)
            else ((0, 0),)
        )
        item_opts = (
            _select_cg_states(
                sub.cg_item_states,
                sub.item_width_for(TextRenderer.CG_MEASURE),
                sub.item_width_for(TextRenderer.CG),
            )
            if (has_item and sub is not None)
            else ((0, 0),)
        )
        char_opts = (
            _select_cg_states(
                sub.cg_char_states,
                sub.char_width_for(TextRenderer.CG_MEASURE),
                sub.char_width_for(TextRenderer.CG),
            )
            if (has_char and sub is not None)
            else ((0, 0),)
        )
        num_opts = (
            _select_cg_states((), sub.number_px, sub.number_px)
            if (has_num and sub is not None)
            else ((0, 0),)
        )

        min_meas_seen: int | None = None
        max_meas_seen: int | None = None
        cg_choice_states: Tuple[Tuple[int | None, int | None], ...] = (
            tuple((pm, pd) for pm, pd in choice_pair_widths)
            if choice_pair_widths
            else (
                (
                    choice_post_cursor
                    if choice_measure_width is None
                    else choice_measure_width,
                    choice_post_cursor,
                ),
            )
        )
        for tm, td in tact_opts:
            for im, id_ in item_opts:
                for cm, cd in char_opts:
                    for nm, _nd in num_opts:
                        state_sub = SubstitutionBounds(
                            tact_px=td,
                            item_px=id_,
                            char_px=cd,
                            number_px=nm,
                            tact_scalars=sub.tact_scalars if (sub is not None and (tm or td)) else (),
                            item_scalars=sub.item_scalars if (sub is not None and (im or id_)) else (),
                            char_scalars=sub.char_scalars if (sub is not None and (cm or cd)) else (),
                            number_scalars=sub.number_scalars if (sub is not None and nm) else (),
                            tact_px_by_renderer=(
                                (TextRenderer.CG_MEASURE, tm),
                                (TextRenderer.CG, td),
                            ),
                            item_px_by_renderer=(
                                (TextRenderer.CG_MEASURE, im),
                                (TextRenderer.CG, id_),
                            ),
                            char_px_by_renderer=(
                                (TextRenderer.CG_MEASURE, cm),
                                (TextRenderer.CG, cd),
                            ),
                        )
                        for ch_meas, ch_draw in cg_choice_states:
                            st_meas_res = validate_token_widths(
                                tokens,
                                metrics=metrics,
                                max_pixels=None,
                                source_name=source_name,
                                renderer=TextRenderer.CG_MEASURE,
                                substitution_bounds=state_sub,
                                max_lines=None,
                                raw_payload=payload,
                                strict_ascii_glyphs=strict_ascii_glyphs,
                                bytewise_ascii=bytewise_ascii,
                                choice_post_cursor=ch_meas,
                            )
                            st_meas = st_meas_res["max_line_width"]
                            min_meas_seen = st_meas if min_meas_seen is None else min(min_meas_seen, st_meas)
                            max_meas_seen = st_meas if max_meas_seen is None else max(max_meas_seen, st_meas)
                            st_box_w = (st_meas + 7) // 8
                            st_limit = st_box_w * 8
                            if cg_auto_right_anchors:
                                for anchor_x, anchor_bg_off_x in cg_auto_right_anchors:
                                    vis = _cg_right_anchor_visible_px(
                                        anchor_x, anchor_bg_off_x, st_box_w
                                    )
                                    if vis < st_limit:
                                        st_limit = vis
                            validate_token_widths(
                                tokens,
                                metrics=metrics,
                                max_pixels=st_limit,
                                source_name=source_name,
                                renderer=TextRenderer.CG,
                                substitution_bounds=state_sub,
                                max_lines=None,
                                raw_payload=payload,
                                strict_ascii_glyphs=strict_ascii_glyphs,
                                bytewise_ascii=bytewise_ascii,
                                choice_post_cursor=ch_draw,
                            )

        if (
            cg_auto_right_anchors
            and min_meas_seen is not None
            and max_meas_seen is not None
            and max_meas_seen > min_meas_seen
        ):
            min_box_w = (min_meas_seen + 7) // 8
            max_box_w = (max_meas_seen + 7) // 8
            for anchor_x, anchor_bg_off_x in cg_auto_right_anchors:
                for w_tile in range(max(1, min_box_w), max_box_w + 1):
                    reach_px = min(max_meas_seen, w_tile * 8)
                    if reach_px >= min_meas_seen:
                        vis_w = _cg_right_anchor_visible_px(
                            anchor_x, anchor_bg_off_x, w_tile
                        )
                        if reach_px > vis_w:
                            raise TextWidthContractError(
                                f"{source_name}: right-aligned auto-sized CG box at "
                                f"x={anchor_x}, bg_off_x=0x{anchor_bg_off_x:04X} "
                                f"exceeds visible viewport ({reach_px}px > {vis_w}px "
                                f"for boxWidth={w_tile})"
                            )

    return validate_token_widths(
        tokens,
        metrics=metrics,
        max_pixels=max_pixels,
        source_name=source_name,
        renderer=renderer,
        substitution_bounds=substitution_bounds,
        max_lines=None if renderer == TextRenderer.BOX else max_lines,
        raw_payload=payload,
        strict_ascii_glyphs=strict_ascii_glyphs,
        bytewise_ascii=bytewise_ascii,
        choice_post_cursor=(
            choice_measure_width
            if (
                choice_measure_width is not None
                and renderer in (TextRenderer.CG_MEASURE, TextRenderer.BOX_MEASURE)
            )
            else choice_post_cursor
        ),
        talk_choice_advance=talk_choice_advance,
        talk_yes_no_advance=talk_yes_no_advance,
        talk_buy_sell_advance=talk_buy_sell_advance,
    )


def _ending_target_ids(repo_root: Path) -> frozenset[int]:
    # The existing ending metric verifier owns exact title/solo/paired
    # geometry.  This range is only the registry's scene classification.
    return frozenset(range(0x07D6, 0x0839))


def _fixed_label_target_ids(repo_root: Path) -> frozenset[int]:
    return frozenset(
        target
        for specification in SURFACES.values()
        for target in _message_ids(repo_root / specification["data_path"])
    )


def _direct_talk_choice_target_ids(repo_root: Path, target_count: int) -> Mapping[int, str]:
    """Fallback source scan for ChoiceEntryInfo.msgid labels drawn with Talk font by StartTalkChoice."""
    found: Dict[int, str] = {}
    macros = _msg_macro_values(repo_root)
    scene_path = repo_root / "src/scene.c"
    if not scene_path.is_file():
        return found
    cleaned = re.sub(r"/\*.*?\*/", "", scene_path.read_text(encoding="utf-8"), flags=re.DOTALL)
    cleaned = re.sub(r"//[^\n]*", "", cleaned)
    for arr_m in re.finditer(
        r"\bstruct\s+ChoiceEntryInfo\b[^=]*=\s*\{(.*?)\}\s*;",
        cleaned,
        re.DOTALL,
    ):
        for entry_m in re.finditer(
            r"\{\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*,",
            arr_m.group(1),
        ):
            tok = entry_m.group(1)
            val = macros.get(tok) if tok.startswith("MSG_") else int(tok, 0)
            if val is not None and 0 <= val < target_count:
                found[val] = "ChoiceEntryInfo Talk-font label in scene.c"
    return found


def _direct_talk_target_ids(repo_root: Path, target_count: int) -> Mapping[int, str]:
    """Resolve literal and table-driven non-event talk-text callers."""

    found: Dict[int, str] = {}

    def add(value: int, reason: str) -> None:
        if value < target_count:
            found[value] = reason

    arena = (repo_root / "src/uiarena.c").read_text(encoding="utf-8")
    for value in re.findall(
        r"\bStartArenaDialogue\s*\(\s*(0x[0-9A-Fa-f]+|\d+)", arena
    ):
        add(int(value, 0), "arena direct talk consumer")

    shop = (repo_root / "src/bmshop.c").read_text(encoding="utf-8")
    offsets = [
        int(value, 0)
        for value in re.findall(
            r"\[SHOP_TYPE_[A-Z_]+\]\s*=\s*(0x[0-9A-Fa-f]+|\d+)", shop
        )
    ]
    for value in re.findall(
        r"\bStartShopDialogue\s*\(\s*(0x[0-9A-Fa-f]+|\d+)", shop
    ):
        for offset in offsets:
            add(int(value, 0) + offset, "shop table-driven talk consumer")

    for path in sorted((repo_root / "src").glob("*.c")):
        source = path.read_text(encoding="utf-8")
        for value in re.findall(
            r"\bStartTalkMsg(?:Ext)?\s*\([^,;{}]+,[^,;{}]+,\s*"
            r"(0[xX][0-9A-Fa-f]+|\d+)\s*(?:,|\))",
            source,
        ):
            add(int(value, 0), f"literal StartTalkMsg consumer in {path.name}")
        for value in re.findall(
            r"\bStartTalkExt\s*\([^;{}]*?GetStringFromIndex\s*\(\s*"
            r"(0x[0-9A-Fa-f]+|\d+)\s*\)",
            source,
        ):
            add(int(value, 0), f"literal StartTalkExt consumer in {path.name}")
    return found


def _file_stat_sig(path: Path) -> Tuple[str, str] | None:
    try:
        if not path.is_file():
            return None
        return (str(path.resolve()), hashlib.sha256(path.read_bytes()).hexdigest())
    except OSError:
        return None


_C_SOURCES_CACHE: Tuple[Any, Tuple[Tuple[str, str], ...]] | None = None
_MSG_MACROS_CACHE: Tuple[Any, Dict[str, int]] | None = None
_SOURCE_SCAN_CACHE: Dict[Tuple[str, Any], Any] = {}
_MAX_SOURCE_SCAN_CACHE_ENTRIES = 64


def _store_source_scan_cache(key: Tuple[str, Any], value: Any) -> Any:
    if len(_SOURCE_SCAN_CACHE) >= _MAX_SOURCE_SCAN_CACHE_ENTRIES:
        _SOURCE_SCAN_CACHE.clear()
    _SOURCE_SCAN_CACHE[key] = value
    return value


def _cached_c_sources(repo_root: Path) -> Tuple[Any, Tuple[Tuple[str, str], ...]]:
    global _C_SOURCES_CACHE
    src_dir = repo_root / "src"
    if not src_dir.is_dir():
        return (str(repo_root), ""), ()
    paths = sorted(src_dir.glob("*.c"))
    tree_digest = hashlib.sha256()
    raw_entries: list[Tuple[str, bytes]] = []
    for p in paths:
        if not p.is_file():
            continue
        data = p.read_bytes()
        tree_digest.update(p.name.encode("utf-8"))
        tree_digest.update(b"\0")
        tree_digest.update(hashlib.sha256(data).digest())
        raw_entries.append((p.name, data))
    sig = (str(repo_root.resolve()), tree_digest.hexdigest())
    if _C_SOURCES_CACHE is not None and _C_SOURCES_CACHE[0] == sig:
        return _C_SOURCES_CACHE
    loaded = tuple((name, data.decode("utf-8", errors="replace")) for name, data in raw_entries)
    _C_SOURCES_CACHE = (sig, loaded)
    return _C_SOURCES_CACHE


def _strip_c_comments(source: str) -> str:
    cleaned = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return re.sub(r"//[^\n]*", "", cleaned)


def _msg_macro_values(repo_root: Path) -> Dict[str, int]:
    global _MSG_MACROS_CACHE
    header = repo_root / "include/constants/msg.h"
    sig = _file_stat_sig(header)
    if sig is None:
        return {}
    if _MSG_MACROS_CACHE is not None and _MSG_MACROS_CACHE[0] == sig:
        return dict(_MSG_MACROS_CACHE[1])
    parsed = {
        m.group(1): int(m.group(2), 0)
        for m in re.finditer(
            r"^\s*#define\s+(MSG_[A-Za-z0-9_]+)\s+(0[xX][0-9A-Fa-f]+|\d+)\b",
            header.read_text(encoding="utf-8"),
            re.MULTILINE,
        )
    }
    _MSG_MACROS_CACHE = (sig, parsed)
    return dict(parsed)


def _subtitle_help_target_ids(repo_root: Path, target_count: int) -> Mapping[int, str]:
    c_sig, c_sources = _cached_c_sources(repo_root)
    msg_sig = _file_stat_sig(repo_root / "include/constants/msg.h")
    cache_key = ("subtitle_help", (c_sig, msg_sig, target_count))
    if cache_key in _SOURCE_SCAN_CACHE:
        return _SOURCE_SCAN_CACHE[cache_key]
    found: Dict[int, str] = {}
    macros = _msg_macro_values(repo_root)
    for name, source in c_sources:
        if "StartSubtitleHelp" not in source:
            continue
        for token in re.findall(
            r"\bStartSubtitleHelp\s*\([^;{}]*?GetStringFromIndex\s*\(\s*"
            r"(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*\)",
            source,
        ):
            target = macros.get(token) if token.startswith("MSG_") else int(token, 0)
            if target is not None and 0 <= target < target_count:
                found[target] = f"SubtitleHelp stream consumer in {name}"
    return _store_source_scan_cache(cache_key, MappingProxyType(found))


def _direct_box_target_ids(repo_root: Path, target_count: int) -> Mapping[int, str]:
    c_sig, c_sources = _cached_c_sources(repo_root)
    msg_sig = _file_stat_sig(repo_root / "include/constants/msg.h")
    ch8 = repo_root / "src/events/ch8-eventscript.h"
    ch8_sig = _file_stat_sig(ch8)
    cache_key = ("direct_box", (c_sig, msg_sig, ch8_sig, target_count))
    if cache_key in _SOURCE_SCAN_CACHE:
        return _SOURCE_SCAN_CACHE[cache_key]
    found: Dict[int, str] = {}
    macros = _msg_macro_values(repo_root)
    for name, source in c_sources:
        if "StartBoxDialogue" not in source:
            continue
        for token in re.findall(
            r"\bStartBoxDialogue(?:Ext)?\s*\(\s*[^,;{}]+,\s*[^,;{}]+,\s*"
            r"(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*,",
            source,
        ):
            target = macros.get(token) if token.startswith("MSG_") else int(token, 0)
            if target is not None and 0 <= target < target_count:
                found[target] = f"StartBoxDialogue consumer in {name}"
    if ch8_sig is not None:
        for token in re.findall(
            r"\bSetEventSlotC\s*\(\s*(0[xX][0-9A-Fa-f]+|\d+)\s*\)",
            ch8.read_text(encoding="utf-8"),
        ):
            target = int(token, 0)
            if 0 <= target < target_count:
                found[target] = "SetEventSlotC tutorial-box consumer in ch8-eventscript.h"
    return _store_source_scan_cache(cache_key, MappingProxyType(found))


def _direct_system_target_ids(repo_root: Path, target_count: int) -> Mapping[int, str]:
    """Fallback source scan for explicit System-font direct Text consumers."""
    c_sig, c_sources = _cached_c_sources(repo_root)
    msg_sig = _file_stat_sig(repo_root / "include/constants/msg.h")
    cache_key = ("direct_system", (c_sig, msg_sig, target_count))
    if cache_key in _SOURCE_SCAN_CACHE:
        return _SOURCE_SCAN_CACHE[cache_key]
    found: Dict[int, str] = {}
    macros = _msg_macro_values(repo_root)
    call_patterns = (
        ("PutSioText", r"\bPutSioText\s*\(\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*,"),
        ("NewPopup_VerySimple", r"\bNewPopup_VerySimple\s*\(\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*,"),
        ("SetPrepScreenMenuItem", r"\bSetPrepScreenMenuItem\s*\(\s*[^,;{}]+,\s*[^,;{}]+,\s*[^,;{}]+,\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*,"),
    )
    for name, source in c_sources:
        for fn_name, pattern in call_patterns:
            if fn_name not in source:
                continue
            for token in re.findall(pattern, source):
                target = macros.get(token) if token.startswith("MSG_") else int(token, 0)
                if target is not None and 0 <= target < target_count:
                    found[target] = f"{fn_name} system consumer in {name}"
        if "PutSioText" in source or "gLinkArenaStatusMsg" in source:
            cleaned = _strip_c_comments(source)
            for arr_match in re.finditer(
                r"\bgLinkArenaStatusMsg\s*\[[^\]]*\]\s*=\s*\{([^}]+)\}",
                cleaned,
                re.DOTALL,
            ):
                for tok in re.findall(r"(?:0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)", arr_match.group(1)):
                    val = macros.get(tok) if tok.startswith("MSG_") else int(tok, 0)
                    if val is not None and 0 <= val < target_count:
                        found[val] = f"PutSioText table gLinkArenaStatusMsg consumer in {name}"
    return _store_source_scan_cache(cache_key, MappingProxyType(found))


def _direct_helpbox_target_ids(repo_root: Path, target_count: int) -> Mapping[int, str]:
    """Fallback source scan for StartHelpBox*, StartPrepErrorHelpbox, SetPrepScreenMenuItem help, and menu/list help fields."""
    c_sig, c_sources = _cached_c_sources(repo_root)
    msg_sig = _file_stat_sig(repo_root / "include/constants/msg.h")
    cache_key = ("direct_helpbox", (c_sig, msg_sig, target_count))
    if cache_key in _SOURCE_SCAN_CACHE:
        return _SOURCE_SCAN_CACHE[cache_key]
    found: Dict[int, str] = {}
    macros = _msg_macro_values(repo_root)
    call_patterns = (
        ("StartHelpBox", r"\bStartHelpBox\s*\(\s*[^,;{}]+,\s*[^,;{}]+,\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*\)"),
        ("StartHelpBox_Unk", r"\bStartHelpBox_Unk\s*\(\s*[^,;{}]+,\s*[^,;{}]+,\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*\)"),
        ("StartHelpBoxExt_Unk", r"\bStartHelpBoxExt_Unk\s*\(\s*[^,;{}]+,\s*[^,;{}]+,\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*\)"),
        ("StartHelpBoxTextInit", r"\bStartHelpBoxTextInit\s*\(\s*[^,;{}]+,\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*\)"),
        ("StartPrepErrorHelpbox", r"\bStartPrepErrorHelpbox\s*\(\s*[^,;{}]+,\s*[^,;{}]+,\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*,"),
        ("StartBonusClaimHelpBox", r"\bStartBonusClaimHelpBox\s*\(\s*[^,;{}]+,\s*[^,;{}]+,\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*,"),
        ("SetPrepScreenMenuItem", r"\bSetPrepScreenMenuItem\s*\(\s*[^,;{}]+,\s*[^,;{}]+,\s*[^,;{}]+,\s*[^,;{}]+,\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*\)"),
    )
    cleaned_cache: Dict[str, str] = {}

    def _get_cleaned(fname: str, src: str) -> str:
        val = cleaned_cache.get(fname)
        if val is None:
            val = _strip_c_comments(src)
            cleaned_cache[fname] = val
        return val

    getter_names_needed: List[str] = []
    seen_getters: set[str] = set()
    for name, source in c_sources:
        for fn_name, pattern in call_patterns:
            if fn_name not in source:
                continue
            for token in re.findall(pattern, source):
                target = macros.get(token) if token.startswith("MSG_") else int(token, 0)
                if target is not None and 0 < target < target_count:
                    found[target] = f"{fn_name} consumer in {name}"
        if "MenuItemDef" in source or "gUnitListScreenFields" in source:
            for field_name in ("helpMsgId", "helpTextId"):
                if name in ("uiconfig.c", "expansion_ui_prefs.c", "debugtools_tools.c", "debugtools_registry.c"):
                    continue
                for token in re.findall(
                    rf"\.{field_name}\s*=\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)",
                    source,
                ):
                    target = macros.get(token) if token.startswith("MSG_") else int(token, 0)
                    if target is not None and 0 < target < target_count:
                        found[target] = f"{field_name} help-box consumer in {name}"
            if name == "menu_def.c":
                for token in re.findall(
                    r'\{\s*"[^"]*"\s*,\s*(?:0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*,\s*'
                    r'(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*,',
                    source,
                ):
                    target = macros.get(token) if token.startswith("MSG_") else int(token, 0)
                    if target is not None and 0 < target < target_count:
                        found[target] = f"MenuItemDef.helpMsgId help-box consumer in {name}"
        if "HelpBoxProc" in source or "HelpBoxInfo" in source or "DECL_INFO" in source:
            for token in re.findall(
                r"(?:->|\.)mid\s*=\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)",
                source,
            ):
                target = macros.get(token) if token.startswith("MSG_") else int(token, 0)
                if target is not None and 0 < target < target_count:
                    found[target] = f"HelpBoxProc.mid help-box consumer in {name}"
            if target_count == 3414:
                for hb_body in re.findall(
                    r"\b(?:DECL_INFO|struct\s+HelpBoxInfo(?:\s+CONST_DATA)?)\s+[A-Za-z_]\w*\s*=\s*\{([^}]+)\}",
                    source,
                    re.DOTALL,
                ):
                    hb_fields = [p.strip() for p in hb_body.split(",") if p.strip()]
                    if len(hb_fields) >= 7 and not hb_fields[6].startswith("."):
                        tok = hb_fields[6]
                        if re.fullmatch(r"(?:0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)", tok):
                            target = macros.get(tok) if tok.startswith("MSG_") else int(tok, 0)
                            if target is not None and 0 < target < target_count:
                                found[target] = f"HelpBoxInfo.mid help-box consumer in {name}"
        if "StartHelpBox" in source or "MenuFrozenHelpBox" in source:
            cleaned = _get_cleaned(name, source)
            hb_syms = (
                ("gSupplyHelpTextIndexLookup", "msg_list", "gHelpTextIds_PrepItemScreen", "gHelpTextIds_GMapItemScreen")
                if target_count == 3414
                else ("gSupplyHelpTextIndexLookup", "msg_list")
            )
            for sym in hb_syms:
                if sym not in cleaned:
                    continue
                for arr_match in re.finditer(
                    rf"\b{sym}\s*\[[^\]]*\]\s*=\s*\{{([^}}]+)\}}",
                    cleaned,
                    re.DOTALL,
                ):
                    for tok in re.findall(r"(?:0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)", arr_match.group(1)):
                        val = macros.get(tok) if tok.startswith("MSG_") else int(tok, 0)
                        if val is not None and 0 < val < target_count:
                            found[val] = f"StartHelpBox table {sym} consumer in {name}"
            # Follow finite message-ID getter helpers passed directly to HelpBox consumers
            # (e.g. SaveCompatMenu_GetDiagnosticMsgId -> StartHelpBoxExt_Unk,
            # GetItemCantUseMsgid -> MenuFrozenHelpBox).
            for getter_fn in re.findall(
                r"\b(?:StartHelpBoxExt_Unk|StartHelpBox|StartHelpBox_Unk)\s*\(\s*[^,;{}]+,\s*[^,;{}]+,\s*([A-Za-z_]\w*)\s*\("
                r"|\bMenuFrozenHelpBox\s*\(\s*[^,;{}]+,\s*([A-Za-z_]\w*)\s*\(",
                cleaned,
            ):
                gname = getter_fn[0] or getter_fn[1]
                if gname and gname not in seen_getters:
                    seen_getters.add(gname)
                    getter_names_needed.append(gname)

    for gname in getter_names_needed:
        for gfile, gsrc in c_sources:
            if gname not in gsrc:
                continue
            gclean = _get_cleaned(gfile, gsrc)
            gm = re.search(rf"\b{re.escape(gname)}\s*\([^;{{}}]*\)\s*\{{", gclean)
            if not gm:
                continue
            depth = 1
            pos = gm.end()
            while pos < len(gclean) and depth > 0:
                if gclean[pos] == "{":
                    depth += 1
                elif gclean[pos] == "}":
                    depth -= 1
                pos += 1
            body = gclean[gm.end() : pos - 1]
            for tok in re.findall(
                r"\breturn\s+(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*;",
                body,
            ):
                val = macros.get(tok) if tok.startswith("MSG_") else int(tok, 0)
                if val is not None and 0 < val < target_count:
                    found[val] = f"HelpBox getter {gname} consumer in {gfile}"
    return _store_source_scan_cache(cache_key, MappingProxyType(found))


def _direct_cg_target_ids(
    repo_root: Path, target_count: int
) -> Tuple[Mapping[int, str], Mapping[int, int]]:
    c_sig, c_sources = _cached_c_sources(repo_root)
    msg_sig = _file_stat_sig(repo_root / "include/constants/msg.h")
    cache_key = ("direct_cg", (c_sig, msg_sig, target_count))
    if cache_key in _SOURCE_SCAN_CACHE:
        return _SOURCE_SCAN_CACHE[cache_key]
    found: Dict[int, str] = {}
    widths: Dict[int, int] = {}
    macros = _msg_macro_values(repo_root)
    for name, source in c_sources:
        if "StartCgText" not in source:
            continue
        for width_tok, token in re.findall(
            r"\bStartCgText\s*\(\s*[^,;{}]+,\s*[^,;{}]+,\s*(0[xX][0-9A-Fa-f]+|\d+),\s*[^,;{}]+,\s*"
            r"(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*,",
            source,
        ):
            target = macros.get(token) if token.startswith("MSG_") else int(token, 0)
            w_px = int(width_tok, 0) * 8
            if target is not None and 0 <= target < target_count:
                found[target] = f"StartCgText consumer in {name}"
                if w_px > 0:
                    widths[target] = min(widths.get(target, w_px), w_px)
        cleaned = _strip_c_comments(source)
        arr_widths = [
            int(m.group(1), 0) * 8
            for m in re.finditer(
                r"\bStartCgText\s*\(\s*[^,;{}]+,\s*[^,;{}]+,\s*(0[xX][0-9A-Fa-f]+|\d+),\s*[^,;{}]+,\s*msgs\s*\[",
                cleaned,
            )
            if int(m.group(1), 0) > 0
        ]
        min_arr_px = min(arr_widths) if arr_widths else None
        for arr_match in re.finditer(
            r"\b(?:const\s+)?u(?:8|16|32)\s+msgs\s*\[\s*\d*\s*\]\s*=\s*\{([^}]+)\}",
            cleaned,
            re.DOTALL,
        ):
            for tok in re.findall(r"-?(?:0[xX][0-9A-Fa-f]+|\d+)", arr_match.group(1)):
                val = int(tok, 0)
                if 0 <= val < target_count:
                    found[val] = f"StartCgText array consumer in {name}"
                    if min_arr_px is not None:
                        widths[val] = min(widths.get(val, min_arr_px), min_arr_px)
    return _store_source_scan_cache(
        cache_key, (MappingProxyType(found), MappingProxyType(widths))
    )


def _description_target_ids(repo_root: Path, target_count: int) -> frozenset[int]:
    found = set()
    for relative in ("src/data_characters.c", "src/data_classes.c", "src/data_items.c"):
        source = (repo_root / relative).read_text(encoding="utf-8")
        found.update(
            int(value, 0)
            for value in re.findall(
                r"\.(?:descTextId|useDescTextId)\s*=\s*(0x[0-9A-Fa-f]+|\d+)",
                source,
            )
            if int(value, 0) < target_count
        )
    return frozenset(found)


def _is_canonical_english_box_exception(target_id: int, payload: bytes) -> bool:
    expected = CANONICAL_ENGLISH_BOX_OVERFLOW_SHA256.get(target_id)
    if expected is None:
        return False
    return hashlib.sha256(payload).hexdigest() == expected


def _stock_item_desc_max_lines(repo_root: Path, target_count: int) -> Dict[int, int]:
    """Compute remaining HelpBoxTextScroll rows for stock ItemData.descTextId entries."""
    items_path = repo_root / "src/data/items.json"
    items_sig = _file_stat_sig(items_path)
    if items_sig is None:
        return {}
    c_sig, c_sources = _cached_c_sources(repo_root)
    msg_sig = _file_stat_sig(repo_root / "include/constants/msg.h")
    cache_key = ("stock_item_desc_max_lines", (items_sig, c_sig, msg_sig, target_count))
    if cache_key in _SOURCE_SCAN_CACHE:
        return dict(_SOURCE_SCAN_CACHE[cache_key])
    doc = json.loads(items_path.read_text(encoding="utf-8"))
    rows = doc.get("records") or doc.get("items") or next(
        (v for v in doc.values() if isinstance(v, list)), ()
    )
    limits: Dict[int, int] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        did = row.get("descTextId", 0)
        if isinstance(did, str):
            did = int(did, 0)
        if not (0 <= did < target_count):
            continue
        attrs = set(row.get("attributes") or ())
        if "IA_LOCK_3" in attrs:
            cap = 3
        elif "IA_WEAPON" in attrs:
            cap = 1
        elif "IA_STAFF" in attrs:
            cap = 2
        else:
            cap = 3
        prev = limits.get(did)
        limits[did] = cap if prev is None else min(prev, cap)
    # Also scan static StartHelpBoxTextInit(0xFFFE / -2, msg) calls (HB_EXTINFO_SAVEINFO -> 2 rows).
    macros = _msg_macro_values(repo_root)
    for _name, source in c_sources:
        if "StartHelpBoxTextInit" not in source:
            continue
        for item_tok, msg_tok in re.findall(
            r"\bStartHelpBoxTextInit\s*\(\s*([^,;{}]+?)\s*,\s*(0[xX][0-9A-Fa-f]+|\d+|MSG_[A-Za-z0-9_]+)\s*\)",
            source,
        ):
            tid = macros.get(msg_tok) if msg_tok.startswith("MSG_") else int(msg_tok, 0)
            if tid is None or not (0 < tid < target_count):
                continue
            item_s = item_tok.strip()
            if item_s in ("-2", "0xFFFE", "0xfffe", "0xFFFFFFFE", "HB_EXTINFO_SAVEINFO"):
                prev = limits.get(tid)
                limits[tid] = 2 if prev is None else min(prev, 2)
    _store_source_scan_cache(cache_key, dict(limits))
    return limits


def classify_targets(
    repo_root: Path,
    *,
    target_count: int,
    registry: WidthRegistry,
    event_root: Path | None = None,
    compiled_models: Mapping[int, Tuple[EventContinuationModel, ...]] | None = None,
    compiled_direct_system: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_system_widths: Mapping[int, int] | None = None,
    compiled_direct_system_strlen_ids: Iterable[int] | None = None,
    compiled_direct_ascii_constraints: Mapping[int, Sequence[Any]] | None = None,
    compiled_direct_text_constraints: Mapping[int, Sequence[Any]] | None = None,
    compiled_direct_system_max_lines: Mapping[int, int] | None = None,
    compiled_direct_single_line_system: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_talk: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_talk_single_line: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_talk_single_line_widths: Mapping[int, int] | None = None,
    compiled_direct_box: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_box_max_rows: Mapping[int, int] | None = None,
    compiled_direct_box_configs: Mapping[int, Sequence[Tuple[int, int, int]]] | None = None,
    compiled_direct_box_profiles: Mapping[int, Sequence[Tuple[int, int, int, int | None]]] | None = None,
    compiled_direct_helpbox: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_cg: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_cg_widths: Mapping[int, int] | None = None,
    compiled_direct_cg_box_widths: Mapping[int, int] | None = None,
    compiled_direct_cg_auto_size: Iterable[int] | None = None,
    compiled_direct_cg_auto_right_anchors: Mapping[int, Sequence[Tuple[int, int]]] | None = None,
    compiled_direct_cg_heights: Mapping[int, int] | None = None,
    compiled_direct_subtitle: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_ending_targets: Iterable[int] | None = None,
    compiled_ending_title_targets: Iterable[int] | None = None,
    compiled_ending_body_targets: Iterable[int] | None = None,
    compiled_helpbox_max_lines: Mapping[int, int] | None = None,
    fixed_label_ids: Iterable[int] | None = None,
    description_target_ids: Iterable[int] | None = None,
    target_payloads: Sequence[bytes] | None = None,
    native_english: bool = False,
) -> Tuple[Mapping[int, Tuple[RendererRequirement, ...]], Dict[str, int]]:
    """Retain every known native renderer/resource requirement for each target."""

    from scripts.localization.game_catalog.control_streams import is_dynamic_event_message

    if target_payloads is not None and len(target_payloads) != target_count:
        raise TextWidthContractError("renderer payloads differ from the active target set")
    uses: Dict[
        int,
        Dict[
            Tuple[
                str,
                TextRenderer,
                str,
                bool,
                int | None,
                int | None,
                bool,
                bool,
                int | None,
                bool,
                bool,
                Tuple[
                    Tuple[str, Tuple[str, ...], int, int, int, Tuple[str, ...], int],
                    ...,
                ],
                int | None,
                int | None,
                int | None,
                Tuple[Tuple[int, int], ...],
                int | None,
            ],
            set[str],
        ],
    ] = {target: {} for target in range(target_count)}

    def _norm_dynamic_allocs(
        raw_allocs: Sequence[Any],
    ) -> Tuple[Tuple[str, Tuple[str, ...], int, int, int, Tuple[str, ...], int], ...]:
        norm: list[
            Tuple[str, Tuple[str, ...], int, int, int, Tuple[str, ...], int]
        ] = []
        for entry in raw_allocs:
            if isinstance(entry, Mapping):
                norm.append((
                    str(entry.get("kind", "")),
                    tuple(str(t) for t in entry.get("terms", ())),
                    int(entry.get("const_px", 0)),
                    int(entry.get("cursor_px", 0)),
                    int(entry.get("extra_tiles", 0)),
                    tuple(str(t) for t in entry.get("prior_terms", ())),
                    int(entry.get("center_slack_px", 0)),
                ))
            elif isinstance(entry, tuple) and len(entry) == 7:
                norm.append((
                    str(entry[0]),
                    tuple(str(t) for t in entry[1]),
                    int(entry[2]),
                    int(entry[3]),
                    int(entry[4]),
                    tuple(str(t) for t in entry[5]),
                    int(entry[6]),
                ))
            elif isinstance(entry, tuple) and len(entry) == 5:
                norm.append((
                    str(entry[0]),
                    tuple(str(t) for t in entry[1]),
                    int(entry[2]),
                    int(entry[3]),
                    int(entry[4]),
                    (),
                    0,
                ))
            else:
                norm.append((
                    str(entry.kind),
                    tuple(str(t) for t in entry.terms),
                    int(entry.const_px),
                    int(entry.cursor_px),
                    int(entry.extra_tiles),
                    tuple(str(t) for t in getattr(entry, "prior_terms", ())),
                    int(getattr(entry, "center_slack_px", 0)),
                ))
        return tuple(sorted(set(norm)))

    def add(
        target: int,
        context: str,
        renderer: TextRenderer,
        source: str,
        *,
        style: str | None = None,
        measure_only: bool = False,
        max_pixels: int | None = None,
        max_lines: int | None = None,
        cg_auto_size: bool = False,
        strict_ascii_glyphs: bool = False,
        cg_box_height: int | None = None,
        strlen_sized: bool = False,
        bytewise_ascii: bool = False,
        dynamic_allocs: Sequence[Any] = (),
        box_clear_rows: int | None = None,
        box_nl2_clear_rows: int | None = None,
        box_initial_page_rows: int | None = None,
        cg_auto_right_anchors: Sequence[Tuple[int, int]] = (),
        cg_box_width: int | None = None,
    ) -> None:
        if target not in uses:
            raise TextWidthContractError(
                f"{source}: target 0x{target:04X} is outside the active target set"
            )
        resolved_style = (
            style
            if style is not None
            else _NATIVE_RENDERER_DEFAULT_STYLE.get(
                renderer, registry.contexts[context].style
            )
        )
        norm_cg_right = tuple(
            sorted({(int(x) & 0xFF, int(off) & 0xFFFF) for x, off in cg_auto_right_anchors})
        )
        key = (
            context,
            renderer,
            resolved_style,
            measure_only,
            max_pixels,
            max_lines,
            cg_auto_size,
            strict_ascii_glyphs,
            cg_box_height,
            strlen_sized,
            bytewise_ascii,
            _norm_dynamic_allocs(dynamic_allocs) if dynamic_allocs else (),
            box_clear_rows,
            box_nl2_clear_rows,
            box_initial_page_rows,
            norm_cg_right,
            cg_box_width,
        )
        uses[target].setdefault(key, set()).add(source)

    hb_line_caps = (
        dict(compiled_helpbox_max_lines)
        if compiled_helpbox_max_lines is not None
        else (_stock_item_desc_max_lines(repo_root, target_count) if target_count == 3414 else {})
    )

    def _add_helpbox(target: int, reason: str, *, max_lines: int = 3) -> None:
        # Help-box consumers (src/statscreen.c, src/helpbox.c:HelpBoxIntroDrawTexts /
        # HelpBoxTextScroll_OnLoop) switch to Talk font (SetTextFontGlyphs(1)), clamp
        # width at 0xC0 (192px), break lines only on [NL] (0x01), and initialize only
        # 3 text rows (texts[0..2]) minus pretext_lines for weapon/staff stat headers.
        add(target, registry.box_context, TextRenderer.HELPBOX, reason, max_lines=max_lines)
        add(
            target,
            registry.box_context,
            TextRenderer.BOX_MEASURE,
            reason + " Talk-font box measurement",
            measure_only=True,
        )

    # Native ending allocations in src/ending_details.c:447-453:
    # Two 15-tile (120px) single-row title Text objects (one per character, each
    # drawn once by PutDrawText); solo/paired body = 26 tiles (208px) x 5 rows.
    ending_title_ids: frozenset[int]
    ending_body_ids: frozenset[int]
    if compiled_ending_title_targets is not None or compiled_ending_body_targets is not None:
        ending_title_ids = frozenset(compiled_ending_title_targets or ()) & uses.keys()
        ending_body_ids = frozenset(compiled_ending_body_targets or ()) & uses.keys()
    elif compiled_ending_targets is None and target_count == 3414 and compiled_models is None:
        from .ending_metrics import _ending_contract
        ec = _ending_contract(repo_root)
        ending_title_ids = frozenset(ec["title_ids"]) & uses.keys()
        ending_body_ids = (frozenset(ec["solo_ids"]) | frozenset(ec["paired_ids"])) & uses.keys()
    else:
        ending_title_ids = frozenset()
        ending_body_ids = frozenset()
    for target_id in ending_title_ids:
        add(
            target_id,
            registry.ending_context,
            TextRenderer.TEXT,
            "ending-details title allocation (120px x 1 row)",
            max_pixels=120,
            max_lines=1,
            strict_ascii_glyphs=True,
        )
    for target_id in ending_body_ids:
        add(
            target_id,
            registry.ending_context,
            TextRenderer.TEXT,
            "ending-details body allocation (208px x 5 rows)",
            max_pixels=208,
            max_lines=5,
        )
    ending_ids = (
        frozenset(compiled_ending_targets) & uses.keys()
        if compiled_ending_targets is not None
        else (
            _ending_target_ids(repo_root) & uses.keys()
            if target_count == 3414 and compiled_models is None
            else frozenset()
        )
    ) - ending_title_ids - ending_body_ids
    for target_id in ending_ids:
        add(
            target_id,
            registry.ending_context,
            TextRenderer.TEXT,
            "ending-details source allocation; exact geometry belongs to ending_layout_metrics",
        )
    label_ids = (
        _fixed_label_target_ids(repo_root) & uses.keys()
        if fixed_label_ids is None
        else frozenset(fixed_label_ids) & uses.keys()
    )
    for target_id in label_ids:
        add(
            target_id,
            registry.fixed_context,
            TextRenderer.TEXT,
            "fixed-width label allocation; surface aliases belong to fixed_width_label_metrics",
        )
    desc_ids = (
        _description_target_ids(repo_root, target_count)
        if description_target_ids is None
        else frozenset(description_target_ids) & uses.keys()
    )
    for target_id in desc_ids:
        add(
            target_id,
            registry.default_context,
            TextRenderer.TEXT,
            "data description UI/help consumer",
        )
        add(
            target_id,
            registry.talk_context,
            TextRenderer.TALK,
            "data description talk/text consumer",
        )
        _add_helpbox(
            target_id,
            "data description Talk help-box consumer",
            max_lines=hb_line_caps.get(target_id, 3),
        )

    if compiled_models is not None:
        if isinstance(compiled_models, Mapping):
            event_models: Mapping[int, Sequence[EventContinuationModel]] = compiled_models
        else:
            grouped: Dict[int, list[EventContinuationModel]] = {}
            for model in compiled_models:
                grouped.setdefault(model.target_id, []).append(model)
            event_models = {tid: tuple(items) for tid, items in grouped.items()}
    else:
        event_models = _event_models(
            repo_root / "src/events" if event_root is None else event_root
        )
    for target_id, models in event_models.items():
        if target_id not in uses:
            if compiled_models is None and all(
                is_dynamic_event_message(m.start_kind, target_id) for m in models
            ):
                continue
            raise TextWidthContractError(
                f"event target 0x{target_id:04X} is outside the active target set"
            )
        for model in models:
            if compiled_models is None and is_dynamic_event_message(model.start_kind, target_id):
                continue
            src_path_obj = Path(model.source_path)
            if not src_path_obj.is_absolute():
                rel_src = src_path_obj.as_posix()
            else:
                try:
                    rel_src = Path(os.path.relpath(src_path_obj, repo_root)).as_posix()
                except ValueError:
                    rel_src = str(model.source_path)
            source = f"event mode {model.text_mode.value}: {model.start_kind}@{rel_src}"
            if model.text_mode.value >= 3:
                # src/eventscr.c:Event1B_TEXTSHOW: mode 3 (TUTORIAL_BOX) sets flags=0x10 (5 rows
                # initialized, 5 clear rows, [2NL] clears), mode 4 (SOLO_BOX, flags=0) sets 3 rows
                # (3 clear rows, [2NL] scrolls), and mode 5 (BOX_TYPE5, flags=0x10|0x20) sets 3 rows
                # (3 clear rows, [2NL] clears).
                if model.text_mode.value == 3:
                    box_rows, box_clear_rows, box_nl2_clear_rows = 5, 5, 5
                elif model.text_mode.value == 5:
                    box_rows, box_clear_rows, box_nl2_clear_rows = 3, 3, 3
                else:
                    box_rows, box_clear_rows, box_nl2_clear_rows = 3, 3, 0
                add(
                    target_id,
                    registry.box_context,
                    TextRenderer.BOX,
                    source,
                    max_lines=box_rows,
                    box_clear_rows=box_clear_rows,
                    box_nl2_clear_rows=box_nl2_clear_rows,
                )
                add(
                    target_id,
                    registry.box_context,
                    TextRenderer.BOX_MEASURE,
                    source + " Talk-font box measurement",
                    measure_only=True,
                )
                add(
                    target_id,
                    registry.box_context,
                    TextRenderer.BOX_MEASURE,
                    source + " inherited-font premeasurement",
                    style="system",
                    measure_only=True,
                )
            elif model.text_mode.value == 2:
                # Event mode 2 (CG) calls EventText_StartCgTextMsg -> StartCgText with fixed
                # width=0x14 (160px) and boxHeight=4 (src/eventscr.c:971, 4925751650).
                cg_event_max_px = min(registry.contexts[registry.cg_context].max_pixels, 160)
                add(
                    target_id,
                    registry.cg_context,
                    TextRenderer.CG,
                    source,
                    max_pixels=cg_event_max_px,
                    cg_box_height=4,
                    cg_box_width=160,
                )
                add(
                    target_id,
                    registry.cg_context,
                    TextRenderer.CG_MEASURE,
                    source + " Talk-font box measurement",
                    measure_only=True,
                    max_pixels=cg_event_max_px,
                    cg_box_height=4,
                )
            else:
                add(target_id, registry.talk_context, TextRenderer.TALK, source)

    if compiled_direct_system is not None:
        single_line_map = compiled_direct_single_line_system or {}
        sys_widths = compiled_direct_system_widths or {}
        # Only fall back to the legacy System-only strlen ID set when per-consumer
        # compiled_direct_text_constraints are not supplied (4932931189).
        sys_strlen_ids = (
            frozenset(compiled_direct_system_strlen_ids or ())
            if compiled_direct_text_constraints is None
            else frozenset()
        )
        sys_max_lines = compiled_direct_system_max_lines or {}
        for target_id, reasons in compiled_direct_system.items():
            if target_id in uses:
                is_single = target_id in single_line_map
                sys_limit = sys_widths.get(target_id)
                is_strlen = target_id in sys_strlen_ids
                row_limit = 1 if is_single else sys_max_lines.get(target_id)
                for reason in reasons:
                    add(
                        target_id,
                        registry.default_context,
                        TextRenderer.TEXT,
                        reason,
                        max_pixels=sys_limit,
                        max_lines=row_limit,
                        strlen_sized=is_strlen,
                    )
        for target_id, reasons in single_line_map.items():
            if target_id in uses and target_id not in compiled_direct_system:
                sys_limit = sys_widths.get(target_id)
                is_strlen = target_id in sys_strlen_ids
                for reason in reasons:
                    add(
                        target_id,
                        registry.default_context,
                        TextRenderer.TEXT,
                        reason,
                        max_pixels=sys_limit,
                        max_lines=1,
                        strlen_sized=is_strlen,
                    )
    else:
        for target_id, reason in _direct_system_target_ids(repo_root, target_count).items():
            add(
                target_id,
                registry.default_context,
                TextRenderer.TEXT,
                reason,
                max_lines=1,
            )

    if compiled_direct_talk is not None:
        for target_id, reasons in compiled_direct_talk.items():
            if target_id in uses:
                for reason in reasons:
                    add(target_id, registry.talk_context, TextRenderer.TALK, reason)
    else:
        for target_id, reason in _direct_talk_target_ids(repo_root, target_count).items():
            add(target_id, registry.talk_context, TextRenderer.TALK, reason)

    if compiled_direct_talk_single_line is not None:
        talk_single_widths = compiled_direct_talk_single_line_widths or {}
        # Never propagate System strlen sizing onto Talk consumers (4932931189);
        # Talk strlen/dynamic consumers are preserved per-consumer in compiled_direct_text_constraints.
        for target_id, reasons in compiled_direct_talk_single_line.items():
            if target_id in uses:
                tk_limit = talk_single_widths.get(target_id)
                for reason in reasons:
                    add(
                        target_id,
                        registry.talk_context,
                        TextRenderer.TEXT,
                        reason,
                        style="talk",
                        max_pixels=tk_limit,
                        max_lines=1,
                        strlen_sized=False,
                    )
    elif compiled_direct_talk is None:
        for target_id, reason in _direct_talk_choice_target_ids(repo_root, target_count).items():
            add(
                target_id,
                registry.talk_context,
                TextRenderer.TEXT,
                reason,
                style="talk",
                max_lines=1,
            )

    def _add_compiled_constraints(
        constraints_map: Mapping[int, Sequence[Any]] | None,
        *,
        default_bytewise: bool,
        default_reason: str,
    ) -> None:
        if constraints_map is None:
            return
        for target_id, constraints in constraints_map.items():
            if target_id not in uses:
                continue
            for constraint in constraints:
                if isinstance(constraint, Mapping):
                    c_style = constraint["style"]
                    c_max_px = constraint.get("max_pixels")
                    c_max_lines = constraint.get("max_lines", 1)
                    c_strlen = bool(constraint.get("strlen_sized", False))
                    c_bytewise = bool(constraint.get("bytewise_ascii", default_bytewise))
                    c_dyn = constraint.get("dynamic_allocs", ())
                    c_sources = constraint.get("sources", ())
                else:
                    c_style = constraint.style
                    c_max_px = constraint.max_pixels
                    c_max_lines = constraint.max_lines
                    c_strlen = bool(constraint.strlen_sized)
                    c_bytewise = bool(constraint.bytewise_ascii)
                    c_dyn = getattr(constraint, "dynamic_allocs", ())
                    c_sources = constraint.sources
                c_context = (
                    registry.talk_context if c_style == "talk" else registry.default_context
                )
                for reason in (c_sources or (default_reason,)):
                    add(
                        target_id,
                        c_context,
                        TextRenderer.TEXT,
                        reason,
                        style=c_style,
                        max_pixels=c_max_px,
                        max_lines=c_max_lines,
                        strlen_sized=c_strlen,
                        bytewise_ascii=c_bytewise,
                        dynamic_allocs=c_dyn,
                    )

    _add_compiled_constraints(
        compiled_direct_ascii_constraints,
        default_bytewise=True,
        default_reason="compiled bytewise-ASCII Text consumer",
    )
    _add_compiled_constraints(
        compiled_direct_text_constraints,
        default_bytewise=False,
        default_reason="compiled dynamic Text consumer",
    )

    if compiled_direct_box is not None:
        box_row_caps = compiled_direct_box_max_rows or {}
        box_cfg_map = compiled_direct_box_configs or {}
        box_prof_map = compiled_direct_box_profiles or {}
        box_items: list[tuple[int, str, int, int, int, int | None]] = []
        for tid, reasons in compiled_direct_box.items():
            if tid not in uses:
                continue
            profs = box_prof_map.get(tid)
            if profs:
                eff_profs = tuple(
                    (int(p[0]), int(p[1]), int(p[2]), None if p[3] is None else int(p[3]))
                    for p in profs
                )
            else:
                cfgs = box_cfg_map.get(tid)
                if cfgs:
                    eff_profs = tuple(
                        (
                            int(c[0]),
                            int(c[1]),
                            int(c[2]),
                            None if len(c) < 4 or c[3] is None else int(c[3]),
                        )
                        for c in cfgs
                    )
                else:
                    eff_profs = ((box_row_caps.get(tid, 3), 3, 0, None),)
            for reason in reasons:
                for init_rows, clr_rows, nl2_clr_rows, init_page_rows in eff_profs:
                    box_items.append(
                        (tid, reason, init_rows, clr_rows, nl2_clr_rows, init_page_rows)
                    )
    else:
        box_items = [
            (tid, reason, 5, 5, 5, None)
            if "tutorial-box" in reason
            else (tid, reason, 3, 3, 0, None)
            for tid, reason in _direct_box_target_ids(repo_root, target_count).items()
        ]
    for (
        target_id,
        reason,
        box_rows,
        box_clear_rows,
        box_nl2_clear_rows,
        box_init_page_rows,
    ) in box_items:
        add(
            target_id,
            registry.box_context,
            TextRenderer.BOX,
            reason,
            max_lines=box_rows,
            box_clear_rows=box_clear_rows,
            box_nl2_clear_rows=box_nl2_clear_rows,
            box_initial_page_rows=box_init_page_rows,
        )
        add(
            target_id,
            registry.box_context,
            TextRenderer.BOX_MEASURE,
            reason + " Talk-font box measurement",
            measure_only=True,
        )
        add(
            target_id,
            registry.box_context,
            TextRenderer.BOX_MEASURE,
            reason + " inherited-font premeasurement",
            style="system",
            measure_only=True,
        )

    if compiled_direct_helpbox is not None:
        helpbox_items = [
            (tid, reason)
            for tid, reasons in compiled_direct_helpbox.items()
            if tid in uses
            for reason in reasons
        ]
    else:
        helpbox_items = list(_direct_helpbox_target_ids(repo_root, target_count).items())
    for target_id, reason in helpbox_items:
        _add_helpbox(target_id, reason, max_lines=hb_line_caps.get(target_id, 3))

    if compiled_direct_cg is not None:
        cg_items = [
            (tid, reason)
            for tid, reasons in compiled_direct_cg.items()
            if tid in uses
            for reason in reasons
        ]
        cg_widths = compiled_direct_cg_widths or {}
        cg_box_widths = compiled_direct_cg_box_widths or {}
        cg_auto_ids = frozenset(compiled_direct_cg_auto_size or ())
        cg_auto_right_map = compiled_direct_cg_auto_right_anchors or {}
        cg_heights = compiled_direct_cg_heights or {}
    else:
        raw_cg, cg_widths = _direct_cg_target_ids(repo_root, target_count)
        cg_items = list(raw_cg.items())
        cg_box_widths = {}
        cg_auto_ids = frozenset()
        cg_auto_right_map = {}
        cg_heights = {}
    for target_id, reason in cg_items:
        cg_limit = cg_widths.get(target_id)
        is_auto = target_id in cg_auto_ids
        cg_box_w = None if is_auto else cg_box_widths.get(target_id)
        cg_right = tuple(cg_auto_right_map.get(target_id, ())) if is_auto else ()
        cg_h = cg_heights.get(target_id)
        add(
            target_id,
            registry.cg_context,
            TextRenderer.CG,
            reason,
            max_pixels=cg_limit,
            cg_auto_size=is_auto,
            cg_auto_right_anchors=cg_right,
            cg_box_height=cg_h,
            cg_box_width=cg_box_w,
        )
        add(
            target_id,
            registry.cg_context,
            TextRenderer.CG_MEASURE,
            reason + " Talk-font box measurement",
            measure_only=True,
            max_pixels=cg_limit,
            cg_auto_size=is_auto,
            cg_auto_right_anchors=cg_right,
            cg_box_height=cg_h,
        )

    if compiled_direct_subtitle is not None:
        for target_id, reasons in compiled_direct_subtitle.items():
            if target_id in uses:
                for reason in reasons:
                    add(target_id, registry.subtitle_context, TextRenderer.SUBTITLE, reason)
    else:
        for target_id, reason in _subtitle_help_target_ids(repo_root, target_count).items():
            add(target_id, registry.subtitle_context, TextRenderer.SUBTITLE, reason)

    if target_payloads is not None:
        for target_id, payload in enumerate(target_payloads):
            if any(key[1] in (TextRenderer.BOX, TextRenderer.CG) for key in uses[target_id]):
                continue
            if any(
                token.kind == "control"
                and token.control is not None
                and 0x08 <= token.control <= 0x11
                for token in _tokenize_payload(
                    payload,
                    source_name=f"target 0x{target_id:04X}",
                    native_english=native_english,
                )
            ):
                add(
                    target_id,
                    registry.talk_context,
                    TextRenderer.TALK,
                    "talk control stream (face/speaker geometry)",
                )

    for target_id, requirements in uses.items():
        if not requirements:
            add(
                target_id,
                registry.default_context,
                TextRenderer.TEXT,
                "default 30-tile system Text field",
            )

    assigned = {
        target_id: tuple(
            RendererRequirement(
                context,
                renderer,
                style,
                tuple(sorted(sources)),
                measure_only,
                max_pixels,
                max_lines,
                cg_auto_size,
                strict_ascii_glyphs,
                cg_box_height,
                strlen_sized,
                bytewise_ascii,
                dynamic_allocs,
                box_clear_rows,
                box_nl2_clear_rows,
                box_initial_page_rows,
                cg_auto_right_anchors,
                cg_box_width,
            )
            for (
                context,
                renderer,
                style,
                measure_only,
                max_pixels,
                max_lines,
                cg_auto_size,
                strict_ascii_glyphs,
                cg_box_height,
                strlen_sized,
                bytewise_ascii,
                dynamic_allocs,
                box_clear_rows,
                box_nl2_clear_rows,
                box_initial_page_rows,
                cg_auto_right_anchors,
                cg_box_width,
            ), sources in sorted(
                requirements.items(),
                key=lambda kv: (
                    kv[0][0],
                    kv[0][1].value,
                    kv[0][2],
                    kv[0][3],
                    kv[0][4] or 0,
                    kv[0][5] or 0,
                    kv[0][6],
                    kv[0][7],
                    -1 if kv[0][8] is None else kv[0][8],
                    kv[0][9],
                    kv[0][10],
                    kv[0][11],
                    -1 if kv[0][12] is None else kv[0][12],
                    -1 if kv[0][13] is None else kv[0][13],
                    -1 if kv[0][14] is None else kv[0][14],
                    kv[0][15],
                    -1 if kv[0][16] is None else kv[0][16],
                ),
            )
        )
        for target_id, requirements in uses.items()
    }
    counts: Dict[str, int] = {name: 0 for name in registry.contexts}
    for requirements in assigned.values():
        for context in {requirement.context for requirement in requirements}:
            counts[context] += 1
    return assigned, counts


def apply_width_contract(
    *,
    repo_root: Path,
    locale: str,
    target_payloads: Sequence[bytes | None],
    registry: WidthRegistry,
    fallback_payloads: Sequence[bytes] | None = None,
    event_root: Path | None = None,
    compiled_models: Mapping[int, Tuple[EventContinuationModel, ...]] | None = None,
    compiled_direct_system: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_system_widths: Mapping[int, int] | None = None,
    compiled_direct_system_strlen_ids: Iterable[int] | None = None,
    compiled_direct_ascii_constraints: Mapping[int, Sequence[Any]] | None = None,
    compiled_direct_text_constraints: Mapping[int, Sequence[Any]] | None = None,
    compiled_direct_system_max_lines: Mapping[int, int] | None = None,
    compiled_direct_single_line_system: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_talk: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_talk_single_line: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_talk_single_line_widths: Mapping[int, int] | None = None,
    compiled_choice_pairs: Sequence[Tuple[int, int]] | None = None,
    compiled_talk_yes_no_choice_pairs: Sequence[Tuple[int, int]] | None = None,
    compiled_talk_buy_sell_choice_pairs: Sequence[Tuple[int, int]] | None = None,
    compiled_cg_choice_pairs: Sequence[Tuple[int, int]] | None = None,
    compiled_box_choice_pairs: Sequence[Tuple[int, int]] | None = None,
    compiled_direct_box: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_box_max_rows: Mapping[int, int] | None = None,
    compiled_direct_box_configs: Mapping[int, Sequence[Tuple[int, int, int]]] | None = None,
    compiled_direct_box_profiles: Mapping[int, Sequence[Tuple[int, int, int, int | None]]] | None = None,
    compiled_direct_helpbox: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_cg: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_direct_cg_widths: Mapping[int, int] | None = None,
    compiled_direct_cg_box_widths: Mapping[int, int] | None = None,
    compiled_direct_cg_auto_size: Iterable[int] | None = None,
    compiled_direct_cg_auto_right_anchors: Mapping[int, Sequence[Tuple[int, int]]] | None = None,
    compiled_direct_cg_heights: Mapping[int, int] | None = None,
    compiled_direct_subtitle: Mapping[int, Tuple[str, ...]] | None = None,
    compiled_ending_targets: Iterable[int] | None = None,
    compiled_ending_title_targets: Iterable[int] | None = None,
    compiled_ending_body_targets: Iterable[int] | None = None,
    compiled_helpbox_max_lines: Mapping[int, int] | None = None,
    compiled_tactician_grids: Mapping[str, Any] | None = None,
    fixed_label_ids: Iterable[int] | None = None,
    description_target_ids: Iterable[int] | None = None,
    character_name_targets: Iterable[int] | None = None,
    item_name_targets: Iterable[int] | None = None,
    font_metrics: SelectedFontMetrics | None = None,
    rewrite: bool = True,
    native_english: bool | None = None,
    enabled_locales: Iterable[str] | None = None,
) -> Tuple[Tuple[bytes | None, ...], Dict[str, Any]]:
    """Wrap then validate a complete locale payload table against all contexts."""

    effective_native_english = (
        (locale == "en") if native_english is None else bool(native_english)
    )
    effective: list[bytes] = []
    for target_id, payload in enumerate(target_payloads):
        if payload is None:
            if fallback_payloads is None or len(fallback_payloads) != len(target_payloads):
                raise TextWidthContractError("missing effective English fallback payloads")
            payload = fallback_payloads[target_id]
        effective.append(payload)

    assignments, counts = classify_targets(
        repo_root,
        target_count=len(target_payloads),
        registry=registry,
        event_root=event_root,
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
        fixed_label_ids=fixed_label_ids,
        description_target_ids=description_target_ids,
        target_payloads=effective,
        native_english=effective_native_english,
    )
    metrics_by_style = {
        style: load_width_metrics(
            repo_root,
            locale=locale,
            style=style,
            font_metrics=font_metrics,
            native_english=effective_native_english,
        )
        for style in ("system", "talk")
    }
    char_ids = (
        tuple(character_name_targets)
        if character_name_targets is not None
        else (
            _message_ids(repo_root / SURFACES["character_name_40"]["data_path"])
            if len(target_payloads) == 3414
            else ()
        )
    )
    item_ids = (
        tuple(item_name_targets)
        if item_name_targets is not None
        else (
            _message_ids(repo_root / SURFACES["item_name_56"]["data_path"])
            if len(target_payloads) == 3414
            else ()
        )
    )
    sub_bounds_by_style = {
        style: compute_substitution_bounds(
            repo_root,
            metrics=metrics_by_style[style],
            target_payloads=effective,
            character_name_ids=char_ids,
            item_name_ids=item_ids,
            enabled_locales=enabled_locales,
            compiled_tactician_grids=compiled_tactician_grids,
        )
        for style in ("system", "talk")
    }
    effective_cg_choice_pairs: Tuple[Tuple[int, int], ...] = (
        tuple(compiled_cg_choice_pairs)
        if compiled_cg_choice_pairs is not None
        else (((0x0843, 0x0844), (0x0847, 0x0848)) if len(target_payloads) == 3414 else ())
    )
    effective_box_choice_pairs: Tuple[Tuple[int, int], ...] = (
        tuple(compiled_box_choice_pairs)
        if compiled_box_choice_pairs is not None
        else (((0x0843, 0x0844),) if len(target_payloads) == 3414 else ())
    )

    def _payload_has_yes_no_choice(raw_p: bytes, label: str) -> bool:
        if 0x18 not in raw_p and 0x19 not in raw_p:
            return False
        return any(
            tok.kind == "control" and tok.control in (0x18, 0x19)
            for tok in _tokenize_payload(
                raw_p, source_name=label, native_english=effective_native_english
            )
        )

    def _measure_yes_no_label_width(
        raw_p: bytes, label: str, talk_metrics: WidthMetrics, talk_sub: SubstitutionBounds
    ) -> int:
        toks_yn = list(
            _tokenize_payload(
                raw_p, source_name=label, native_english=talk_metrics.is_native_english
            )
        )
        has_end = bool(
            toks_yn
            and (
                toks_yn[-1].kind == "end"
                or (toks_yn[-1].kind == "control" and toks_yn[-1].control == 0x00)
            )
        )
        trim_len = len(toks_yn) - (1 if has_end else 0)
        while (
            has_end
            and trim_len > 0
            and toks_yn[trim_len - 1].kind == "control"
            and toks_yn[trim_len - 1].control == 0x1F
        ):
            trim_len -= 1
        cut_off = (
            toks_yn[trim_len - 1].offset + toks_yn[trim_len - 1].length
            if trim_len > 0
            else 0
        )
        for tok_yn in toks_yn[:trim_len]:
            if tok_yn.kind == "control" and tok_yn.control == 0x01:
                cut_off = tok_yn.offset
                break
        line_p = raw_p[:cut_off] + b"\x00"
        if _uses_bytewise_ascii_system_renderer(talk_metrics, TextRenderer.TEXT):
            nl_i = line_p.find(b"\x01")
            if nl_i != -1:
                line_p = line_p[:nl_i] + b"\x00"
        return validate_payload_width(
            line_p,
            metrics=talk_metrics,
            max_pixels=None,
            source_name=label,
            renderer=TextRenderer.TEXT,
            substitution_bounds=talk_sub,
        )["max_line_width"]

    effective_choice_pairs: Sequence[Tuple[int, int]] = (
        compiled_choice_pairs
        if compiled_choice_pairs is not None
        else (((0x843, 0x844), (0x845, 0x846)) if len(target_payloads) == 3414 else ())
    )
    effective_talk_yes_no_pairs: Sequence[Tuple[int, int]] = (
        tuple(compiled_talk_yes_no_choice_pairs)
        if compiled_talk_yes_no_choice_pairs is not None
        else (
            ((0x843, 0x844),)
            if compiled_choice_pairs is None and len(target_payloads) == 3414
            else tuple(effective_choice_pairs)
        )
    )
    effective_talk_buy_sell_pairs: Sequence[Tuple[int, int]] = (
        tuple(compiled_talk_buy_sell_choice_pairs)
        if compiled_talk_buy_sell_choice_pairs is not None
        else (
            ((0x845, 0x846),)
            if compiled_choice_pairs is None and len(target_payloads) == 3414
            else tuple(effective_choice_pairs)
        )
    )

    def _compute_talk_choice_advances(payloads_src: Sequence[bytes]) -> Tuple[int, int]:
        talk_metrics = metrics_by_style["talk"]
        talk_sub = sub_bounds_by_style["talk"]

        def _best_for(pairs: Sequence[Tuple[int, int]]) -> int:
            best = 0x80
            for id0, id1 in pairs:
                if not (0 <= id0 < len(payloads_src) and 0 <= id1 < len(payloads_src)):
                    continue
                w0 = _measure_yes_no_label_width(
                    payloads_src[id0],
                    f"{locale} Talk choice pair (0x{id0:04X}, 0x{id1:04X}) label[0]",
                    talk_metrics,
                    talk_sub,
                )
                w1 = _measure_yes_no_label_width(
                    payloads_src[id1],
                    f"{locale} Talk choice pair (0x{id0:04X}, 0x{id1:04X}) label[1]",
                    talk_metrics,
                    talk_sub,
                )
                req = 16 + max(40, w0 + 18) + w1
                if req > best:
                    best = req
            return best

        return _best_for(effective_talk_yes_no_pairs), _best_for(effective_talk_buy_sell_pairs)

    def _make_choice_cursor_resolver(
        payloads_src: Sequence[bytes],
    ):
        cache: Dict[Tuple[TextRenderer, int | None], int | None] = {}

        def _resolve(
            renderer: TextRenderer,
            raw_p: bytes,
            label: str,
            *,
            logical_box_limit: int | None = None,
        ) -> int | None:
            if renderer not in (
                TextRenderer.CG,
                TextRenderer.BOX,
                TextRenderer.CG_MEASURE,
                TextRenderer.BOX_MEASURE,
            ):
                return None
            if not _payload_has_yes_no_choice(raw_p, label):
                return None
            is_measure = renderer in (TextRenderer.CG_MEASURE, TextRenderer.BOX_MEASURE)
            # Only fixed-width CG boxes with a proven logical parent->boxWidth * 8
            # pass a tighter draw compaction limit; measurement renderers stay
            # unbounded, and screen-clipped viewports / policy caps never compact.
            eff_limit = (
                None
                if is_measure
                else (
                    min(logical_box_limit, _SPRITE_TEXT_TILE_WIDTH_PX)
                    if (
                        renderer == TextRenderer.CG
                        and logical_box_limit is not None
                        and logical_box_limit > 0
                    )
                    else _SPRITE_TEXT_TILE_WIDTH_PX
                )
            )
            key = (renderer, eff_limit)
            if key in cache:
                return cache[key]
            pairs = (
                effective_cg_choice_pairs
                if renderer in (TextRenderer.CG, TextRenderer.CG_MEASURE)
                else effective_box_choice_pairs
            )
            talk_metrics = metrics_by_style["talk"]
            talk_sub = sub_bounds_by_style["talk"]
            best: int | None = None
            for id0, id1 in pairs:
                if not (0 <= id0 < len(payloads_src) and 0 <= id1 < len(payloads_src)):
                    continue
                w0 = _measure_yes_no_label_width(
                    payloads_src[id0],
                    f"{locale} YesNo choice pair (0x{id0:04X}, 0x{id1:04X}) label[0]",
                    talk_metrics,
                    talk_sub,
                )
                w1 = _measure_yes_no_label_width(
                    payloads_src[id1],
                    f"{locale} YesNo choice pair (0x{id0:04X}, 0x{id1:04X}) label[1]",
                    talk_metrics,
                    talk_sub,
                )
                if is_measure:
                    cursor = 16 + max(40, w0 + 18) + w1
                else:
                    cursor = yes_no_choice_post_cursor(
                        w0,
                        w1,
                        limit=_SPRITE_TEXT_TILE_WIDTH_PX if eff_limit is None else eff_limit,
                    )
                best = cursor if best is None else max(best, cursor)
            cache[key] = best
            return best

        return _resolve

    resolve_wrap_choice_cursor = _make_choice_cursor_resolver(effective)
    wrap_talk_yes_no_advance, wrap_talk_buy_sell_advance = _compute_talk_choice_advances(effective)
    wrapped_effective: list[bytes] = []
    output: list[bytes | None] = []
    inserted_by_target: list[int] = []
    wrap_error_by_target: list[TextWidthContractError | None] = []
    for target_id, payload in enumerate(target_payloads):
        fallback = payload is None
        requirements = assignments[target_id]
        rewritten = effective[target_id]
        inserted = 0
        wrap_err: TextWidthContractError | None = None
        may_wrap = rewrite and not fallback and all(
            registry.contexts[item.context].allow_generated_wrap
            and item.max_lines != 1
            and not item.bytewise_ascii
            for item in requirements
            if not item.measure_only
        )
        if may_wrap:
            try:
                for item in requirements:
                    if item.measure_only:
                        continue
                    context = registry.contexts[item.context]
                    req_max_pixels = _effective_requirement_max_pixels(item, context)
                    wrap_source = f"{locale} target 0x{target_id:04X} ({item.context})"
                    wrap_logical_limit = (
                        item.cg_box_width
                        if (item.renderer == TextRenderer.CG and not item.cg_auto_size)
                        else None
                    )
                    if item.renderer == TextRenderer.CG:
                        cg_name, cg_prefix, cg_body = _split_cg_name_prefix(
                            rewritten,
                            native_english=effective_native_english,
                            source_name=wrap_source,
                        )
                        if cg_name is not None:
                            wrapped_body, added = insert_safe_line_breaks(
                                cg_body,
                                metrics=metrics_by_style[item.style],
                                max_pixels=req_max_pixels,
                                source_name=wrap_source,
                                renderer=item.renderer,
                                substitution_bounds=sub_bounds_by_style[item.style],
                                choice_post_cursor=resolve_wrap_choice_cursor(
                                    item.renderer,
                                    cg_body,
                                    wrap_source,
                                    logical_box_limit=wrap_logical_limit,
                                ),
                                talk_yes_no_advance=wrap_talk_yes_no_advance,
                                talk_buy_sell_advance=wrap_talk_buy_sell_advance,
                            )
                            rewritten = cg_prefix + wrapped_body
                            inserted += added
                            continue
                    rewritten, added = insert_safe_line_breaks(
                        rewritten,
                        metrics=metrics_by_style[item.style],
                        max_pixels=req_max_pixels,
                        source_name=wrap_source,
                        renderer=item.renderer,
                        substitution_bounds=sub_bounds_by_style[item.style],
                        choice_post_cursor=resolve_wrap_choice_cursor(
                            item.renderer,
                            rewritten,
                            wrap_source,
                            logical_box_limit=wrap_logical_limit,
                        ),
                        talk_yes_no_advance=wrap_talk_yes_no_advance,
                        talk_buy_sell_advance=wrap_talk_buy_sell_advance,
                    )
                    inserted += added
            except TextWidthContractError as err:
                wrap_err = err
        wrapped_effective.append(rewritten)
        output.append(None if fallback else rewritten)
        inserted_by_target.append(inserted)
        wrap_error_by_target.append(wrap_err)

    if any(
        0 <= tid < len(wrapped_effective)
        and wrap_error_by_target[tid] is None
        and wrapped_effective[tid] != effective[tid]
        for tid in (*char_ids, *item_ids)
    ):
        sub_bounds_by_style = {
            style: compute_substitution_bounds(
                repo_root,
                metrics=metrics_by_style[style],
                target_payloads=wrapped_effective,
                character_name_ids=char_ids,
                item_name_ids=item_ids,
                enabled_locales=enabled_locales,
                compiled_tactician_grids=compiled_tactician_grids,
            )
            for style in ("system", "talk")
        }

    def _make_choice_pair_states_resolver(
        payloads_src: Sequence[bytes],
    ):
        cache: Dict[TextRenderer, Tuple[Tuple[int, int], ...]] = {}

        def _resolve_pairs(
            renderer: TextRenderer,
            raw_p: bytes,
            label: str,
        ) -> Tuple[Tuple[int, int], ...]:
            if renderer not in (TextRenderer.CG, TextRenderer.BOX):
                return ()
            if not _payload_has_yes_no_choice(raw_p, label):
                return ()
            if renderer in cache:
                return cache[renderer]
            pairs = (
                effective_cg_choice_pairs
                if renderer == TextRenderer.CG
                else effective_box_choice_pairs
            )
            talk_metrics = metrics_by_style["talk"]
            talk_sub = sub_bounds_by_style["talk"]
            states: list[Tuple[int, int]] = []
            for id0, id1 in pairs:
                if not (0 <= id0 < len(payloads_src) and 0 <= id1 < len(payloads_src)):
                    continue
                w0 = _measure_yes_no_label_width(
                    payloads_src[id0],
                    f"{locale} YesNo choice pair (0x{id0:04X}, 0x{id1:04X}) label[0]",
                    talk_metrics,
                    talk_sub,
                )
                w1 = _measure_yes_no_label_width(
                    payloads_src[id1],
                    f"{locale} YesNo choice pair (0x{id0:04X}, 0x{id1:04X}) label[1]",
                    talk_metrics,
                    talk_sub,
                )
                meas_w = 16 + max(40, w0 + 18) + w1
                draw_w = yes_no_choice_post_cursor(
                    w0, w1, limit=_SPRITE_TEXT_TILE_WIDTH_PX
                )
                pair_state = (meas_w, draw_w)
                if pair_state not in states:
                    states.append(pair_state)
            result = tuple(states)
            cache[renderer] = result
            return result

        return _resolve_pairs

    resolve_final_choice_cursor = _make_choice_cursor_resolver(wrapped_effective)
    resolve_final_choice_pairs = _make_choice_pair_states_resolver(wrapped_effective)
    final_talk_yes_no_advance, final_talk_buy_sell_advance = _compute_talk_choice_advances(
        wrapped_effective
    )
    inserted_total = 0
    max_width = 0
    line_total = 0
    records = []
    for target_id, payload in enumerate(target_payloads):
        if wrap_error_by_target[target_id] is not None:
            raise wrap_error_by_target[target_id]
        fallback = payload is None
        requirements = assignments[target_id]
        rewritten = wrapped_effective[target_id]
        inserted = inserted_by_target[target_id]

        observations = []
        target_width = 0
        for item in requirements:
            context = registry.contexts[item.context]
            effective_limit = _effective_requirement_max_pixels(item, context)
            max_pixels = (
                None
                if item.measure_only or item.renderer == TextRenderer.SUBTITLE
                else effective_limit
            )
            if (
                (locale == "en" or fallback)
                and item.context == registry.box_context
                and _is_canonical_english_box_exception(target_id, rewritten)
            ):
                max_pixels = None
            eval_payload = rewritten
            if item.renderer in (TextRenderer.CG, TextRenderer.CG_MEASURE):
                cg_name, _cg_prefix, cg_body = _split_cg_name_prefix(
                    rewritten,
                    native_english=effective_native_english,
                    source_name=f"{locale} target 0x{target_id:04X} ({item.context})",
                )
                if cg_name is not None:
                    # src/cgtext.c:CgText_DrawNameBox centers [SetName]...[NL] via
                    # GetStringTextCenteredPos(48, buf) -> GetStringTextLenASCII on English,
                    # which indexes glyphs[*str] without NULL/'?' fallback.
                    if item.renderer == TextRenderer.CG:
                        validate_payload_width(
                            cg_name,
                            metrics=metrics_by_style["system"],
                            max_pixels=_CG_NAME_BOX_MAX_PIXELS,
                            source_name=(
                                f"{locale} target 0x{target_id:04X} "
                                f"({item.context}/system/cg_name_box)"
                            ),
                            renderer=TextRenderer.TEXT,
                            substitution_bounds=sub_bounds_by_style["system"],
                            strict_ascii_glyphs=True,
                        )
                    eval_payload = cg_body
            eff_max_pixels = max_pixels
            item_dyn_allocs = list(item.dynamic_allocs)
            if item.strlen_sized and not any(a[0] == "strlen" for a in item_dyn_allocs):
                item_dyn_allocs.append(("strlen", (), 0, 0, 0, (), 0))
            if item_dyn_allocs:
                dyn_source = (
                    f"{locale} target 0x{target_id:04X} "
                    f"({item.context}/{item.style}/{item.renderer.value})"
                )
                dyn_metrics = metrics_by_style[item.style]
                dyn_sub = sub_bounds_by_style[item.style]

                def _measure_first_line_bounds(raw_p: bytes, label: str) -> Tuple[int, int]:
                    # Mirror src/fontgrp.c:GetStringTextLen:
                    # - Localized fonts tokenize via TextUtf8_Next and stop at END or CHAR_NEWLINE (0x01)
                    #   tokens without splitting inside multi-byte extended/face controls (4936581135).
                    # - English bytewise GetStringTextLenASCII stops at the first raw 0x00 or 0x01 byte
                    #   after SetMsgTerminator strips any trailing standalone 0x1F run before [X].
                    toks_fl = _tokenize_payload(
                        raw_p,
                        source_name=label,
                        native_english=dyn_metrics.is_native_english,
                    )
                    if _uses_bytewise_ascii_system_renderer(dyn_metrics, TextRenderer.TEXT):
                        has_end_tok = bool(
                            toks_fl
                            and (
                                toks_fl[-1].kind == "end"
                                or (toks_fl[-1].kind == "control" and toks_fl[-1].control == 0x00)
                            )
                        )
                        trim_len = len(toks_fl) - (1 if has_end_tok else 0)
                        while (
                            has_end_tok
                            and trim_len > 0
                            and toks_fl[trim_len - 1].kind == "control"
                            and toks_fl[trim_len - 1].control == 0x1F
                        ):
                            trim_len -= 1
                        trimmed_toks = list(toks_fl[:trim_len])
                        body_p, visible_scs = _tokens_to_raw_body_and_visible_scalars(
                            trimmed_toks,
                            raw_payload=raw_p,
                            native_english=dyn_metrics.is_native_english,
                        )
                        nul_i = body_p.find(b"\x00")
                        if nul_i != -1:
                            body_p = body_p[:nul_i]
                        nl_i = body_p.find(b"\x01")
                        line_bytes = body_p[:nl_i] if nl_i != -1 else body_p
                        line_vis = tuple(
                            (o, sc) for o, sc in visible_scs if o < len(line_bytes)
                        )
                        st = _validate_bytewise_ascii_bytes(
                            line_bytes,
                            metrics=dyn_metrics,
                            max_pixels=None,
                            max_lines=None,
                            source_name=label,
                            strict_ascii_glyphs=False,
                            visible_scalars=line_vis,
                        )
                        px_v = st["max_line_width"]
                        return px_v, px_v
                    cut_fl = len(raw_p)
                    has_sub = False
                    for tok_fl in toks_fl:
                        if tok_fl.kind == "end" or (
                            tok_fl.kind == "control" and tok_fl.control == 0x01
                        ):
                            cut_fl = tok_fl.offset
                            break
                        if _is_substitution_token(tok_fl):
                            has_sub = True
                    line_p = raw_p[:cut_fl] + b"\x00"
                    max_st = validate_payload_width(
                        line_p,
                        metrics=dyn_metrics,
                        max_pixels=None,
                        source_name=label,
                        renderer=TextRenderer.TEXT,
                        substitution_bounds=dyn_sub,
                        bytewise_ascii=False,
                    )
                    max_px_v = max_st["max_line_width"]
                    if has_sub:
                        min_st = validate_payload_width(
                            line_p,
                            metrics=dyn_metrics,
                            max_pixels=None,
                            source_name=label,
                            renderer=TextRenderer.TEXT,
                            substitution_bounds=SubstitutionBounds(),
                            bytewise_ascii=False,
                        )
                        min_px_v = min_st["max_line_width"]
                    else:
                        min_px_v = max_px_v
                    return min_px_v, max_px_v

                def _measure_dyn_term(term: str) -> Tuple[int, int]:
                    if term == "self":
                        return _measure_first_line_bounds(eval_payload, dyn_source)
                    if term.startswith("msg:"):
                        ref_tid = int(term[4:])
                        if not (0 <= ref_tid < len(wrapped_effective)):
                            raise TextWidthContractError(
                                f"{dyn_source}: dynamic Text allocation references "
                                f"out-of-range message 0x{ref_tid:04X}"
                            )
                        if wrap_error_by_target[ref_tid] is not None:
                            raise wrap_error_by_target[ref_tid]
                        return _measure_first_line_bounds(
                            wrapped_effective[ref_tid],
                            f"{dyn_source} term 0x{ref_tid:04X}",
                        )
                    if term == "helper:GetItemNameWithArticle":
                        art_max = max(
                            (
                                sum(dyn_metrics.ascii_widths.get(ord(ch), 0) for ch in art)
                                for art in ("", "a ", "an ", "some ", "A ", "An ", "Some ")
                            ),
                            default=0,
                        )
                        return 0, dyn_sub.item_width_for(TextRenderer.TEXT) + art_max
                    raise TextWidthContractError(
                        f"{dyn_source}: unsupported dynamic Text allocation term {term!r}"
                    )

                for (
                    d_kind,
                    d_terms,
                    d_const_px,
                    d_cursor_px,
                    d_extra_tiles,
                    d_prior_terms,
                    d_center_slack_px,
                ) in item_dyn_allocs:
                    if d_kind == "strlen":
                        # InitText(th, strlen(str)) allocates (normalized byte length) tiles in u8 Text.tile_width (4928851693, 4932778315).
                        toks_sl = _tokenize_payload(
                            eval_payload,
                            source_name=f"{locale} target 0x{target_id:04X}",
                            native_english=effective_native_english,
                        )
                        cut_sl = len(eval_payload) - 1
                        for tok_sl in reversed(toks_sl):
                            if tok_sl.kind == "end":
                                continue
                            if tok_sl.kind == "control" and tok_sl.control == 0x1F:
                                cut_sl = tok_sl.offset
                            else:
                                break
                        nul_idx = eval_payload.find(b"\x00")
                        if nul_idx != -1 and nul_idx < cut_sl:
                            cut_sl = nul_idx
                        sl_tiles = cut_sl + d_extra_tiles
                        if sl_tiles < 1 or sl_tiles > 255:
                            raise TextWidthContractError(
                                f"{dyn_source}: strlen-sized Text allocation produces {sl_tiles} "
                                "tiles, outside valid u8 Text.tile_width range 1..255"
                            )
                        if d_cursor_px < 0 or d_cursor_px > _TEXT_CURSOR_MAX:
                            raise TextWidthContractError(
                                f"{dyn_source}: strlen-sized Text cursor {d_cursor_px}px is outside "
                                f"valid u8 Text.x range 0..{_TEXT_CURSOR_MAX}"
                            )
                        alloc_rem = sl_tiles * 8 - d_cursor_px
                        if alloc_rem < 0:
                            raise TextWidthContractError(
                                f"{dyn_source}: strlen-sized Text cursor {d_cursor_px}px exceeds "
                                f"allocated {sl_tiles * 8}px"
                            )
                        avail_px = min(alloc_rem, _TEXT_CURSOR_MAX - d_cursor_px)
                        eff_max_pixels = (
                            avail_px if eff_max_pixels is None else min(eff_max_pixels, avail_px)
                        )
                    elif d_kind == "auto_div8":
                        def _canon_dyn_term(raw_t: str) -> str:
                            return f"msg:{target_id}" if raw_t == "self" else raw_t

                        term_bounds: Dict[str, Tuple[int, int]] = {}

                        def _bounds_for(raw_t: str) -> Tuple[int, int]:
                            ck = _canon_dyn_term(raw_t)
                            if ck not in term_bounds:
                                term_bounds[ck] = _measure_dyn_term(raw_t)
                            return term_bounds[ck]

                        term_counts: Dict[str, int] = {}
                        total_min_px = 0
                        total_max_px = 0
                        for term in d_terms:
                            t_min, t_max = _bounds_for(term)
                            ck = _canon_dyn_term(term)
                            term_counts[ck] = term_counts.get(ck, 0) + 1
                            total_min_px += t_min
                            total_max_px += t_max
                        min_tiles = (total_min_px + d_const_px) // 8
                        max_tiles = (total_max_px + d_const_px) // 8
                        if min_tiles < 1 or max_tiles > 255:
                            raise TextWidthContractError(
                                f"{dyn_source}: dynamic Text allocation produces tile count in "
                                f"{min_tiles}..{max_tiles}, outside valid u8 Text.tile_width range 1..255"
                            )
                        if d_cursor_px < 0 or d_cursor_px > _TEXT_CURSOR_MAX:
                            raise TextWidthContractError(
                                f"{dyn_source}: dynamic Text cursor {d_cursor_px}px is outside "
                                f"valid u8 Text.x range 0..{_TEXT_CURSOR_MAX}"
                            )
                        prior_slots: list[Tuple[str, ...]] = []
                        prior_max_px = 0
                        for p_term in d_prior_terms:
                            raw_alts = p_term.split("|") if "|" in p_term else [p_term]
                            slot_alts: list[str] = []
                            slot_max = 0
                            for alt_t in raw_alts:
                                _, a_max = _bounds_for(alt_t)
                                slot_max = max(slot_max, a_max)
                                ck = _canon_dyn_term(alt_t)
                                if ck not in slot_alts:
                                    slot_alts.append(ck)
                            prior_max_px += slot_max
                            prior_slots.append(tuple(slot_alts))

                        def _min_correlated_alloc_rem(
                            p_counts: Mapping[str, int],
                        ) -> int:
                            # Exact global minimum of 8*((sum(a_k*x_k) + d_const_px)//8) - (d_cursor_px + sum(p_k*x_k))
                            # over all reachable x_k in [lo_k, hi_k] via mod-8 remainder DP (4940283035).
                            dp: list[int | None] = [None] * 8
                            dp[d_const_px % 8] = d_const_px - d_cursor_px
                            for ck in sorted(set(term_counts) | set(p_counts)):
                                lo, hi = term_bounds[ck]
                                a = term_counts.get(ck, 0)
                                p = p_counts.get(ck, 0)
                                if ck.startswith("helper:"):
                                    shared = min(a, p)
                                    pieces = (
                                        ([(1, 1)] * shared)
                                        + ([(1, 0)] * (a - shared))
                                        + ([(0, 1)] * (p - shared))
                                    )
                                else:
                                    pieces = [(a, p)]
                                for pa, pp in pieces:
                                    delta = pa - pp
                                    if delta < 0:
                                        cands = range(max(lo, hi - 7), hi + 1)
                                    else:
                                        cands = range(lo, min(hi, lo + 7) + 1)
                                    next_dp: list[int | None] = [None] * 8
                                    for rem, val in enumerate(dp):
                                        if val is None:
                                            continue
                                        for x_val in cands:
                                            nrem = (rem + pa * x_val) % 8
                                            nval = val + delta * x_val
                                            cur = next_dp[nrem]
                                            if cur is None or nval < cur:
                                                next_dp[nrem] = nval
                                    dp = next_dp
                            return min(
                                val - rem for rem, val in enumerate(dp) if val is not None
                            )

                        eff_cursor_px = d_cursor_px + prior_max_px
                        combo_count = 1
                        for slot in prior_slots:
                            combo_count *= len(slot)
                        if combo_count <= 256:
                            prior_combos: list[Dict[str, int]] = [{}]
                            for slot in prior_slots:
                                next_combos: list[Dict[str, int]] = []
                                for combo in prior_combos:
                                    for alt_ck in slot:
                                        updated = dict(combo)
                                        updated[alt_ck] = updated.get(alt_ck, 0) + 1
                                        next_combos.append(updated)
                                prior_combos = next_combos
                            alloc_rem = min(
                                _min_correlated_alloc_rem(pc) for pc in prior_combos
                            )
                        else:
                            alloc_rem = min_tiles * 8 - eff_cursor_px
                            prior_combos = []

                        if alloc_rem < 0:
                            raise TextWidthContractError(
                                f"{dyn_source}: dynamic Text cursor exceeds allocated width "
                                f"(minimum remaining {alloc_rem}px across reachable allocations)"
                            )
                        u8_cursor_px = eff_cursor_px + d_center_slack_px
                        if u8_cursor_px > _TEXT_CURSOR_MAX:
                            raise TextWidthContractError(
                                f"{dyn_source}: dynamic Text cursor {u8_cursor_px}px exceeds "
                                f"native u8 Text.x range 0..{_TEXT_CURSOR_MAX}"
                            )
                        self_key = f"msg:{target_id}"
                        self_bounds = term_bounds.get(self_key)
                        correlated_self_line1 = (
                            self_bounds is not None
                            and self_bounds[0] < self_bounds[1]
                            and term_counts.get(self_key, 0) >= 1
                            and not item.bytewise_ascii
                            and not _uses_bytewise_ascii_system_renderer(
                                dyn_metrics, item.renderer, bytewise_ascii=item.bytewise_ascii
                            )
                            and bool(prior_combos)
                        )
                        if correlated_self_line1:
                            line1_margin = min(
                                _min_correlated_alloc_rem({
                                    **pc,
                                    self_key: pc.get(self_key, 0) + 1,
                                })
                                for pc in prior_combos
                            )
                            if line1_margin < 0:
                                raise TextWidthContractError(
                                    f"{dyn_source}: dynamic Text first line overflows "
                                    f"correlated allocation by {-line1_margin}px"
                                )
                            if u8_cursor_px + self_bounds[1] > _TEXT_CURSOR_MAX:
                                raise TextWidthContractError(
                                    f"{dyn_source}: rendered line is {self_bounds[1]}px, "
                                    f"exceeding {_TEXT_CURSOR_MAX - u8_cursor_px}px"
                                )
                            toks_sp = _tokenize_payload(
                                eval_payload,
                                source_name=dyn_source,
                                native_english=dyn_metrics.is_native_english,
                            )
                            first_nl_end = None
                            for tok_sp in toks_sp:
                                if tok_sp.kind == "control" and tok_sp.control == 0x01:
                                    first_nl_end = tok_sp.offset + tok_sp.length
                                    break
                            avail_after_line1 = min(
                                alloc_rem, _TEXT_CURSOR_MAX - u8_cursor_px
                            )
                            if first_nl_end is not None and first_nl_end < len(eval_payload):
                                validate_payload_width(
                                    eval_payload[first_nl_end:],
                                    metrics=dyn_metrics,
                                    max_pixels=avail_after_line1,
                                    source_name=dyn_source,
                                    renderer=item.renderer,
                                    substitution_bounds=dyn_sub,
                                    max_lines=None,
                                    cg_auto_size=item.cg_auto_size,
                                    strict_ascii_glyphs=item.strict_ascii_glyphs,
                                    cg_box_height=item.cg_box_height,
                                    bytewise_ascii=item.bytewise_ascii,
                                )
                        else:
                            avail_px = min(alloc_rem, _TEXT_CURSOR_MAX - u8_cursor_px)
                            eff_max_pixels = (
                                avail_px
                                if eff_max_pixels is None
                                else min(eff_max_pixels, avail_px)
                            )
                    else:
                        raise TextWidthContractError(
                            f"{dyn_source}: unsupported dynamic Text allocation kind {d_kind!r}"
                        )
            final_source = (
                f"{locale} target 0x{target_id:04X} "
                f"({item.context}/{item.style}/{item.renderer.value})"
            )
            final_logical_limit = (
                item.cg_box_width
                if (item.renderer == TextRenderer.CG and not item.cg_auto_size)
                else None
            )
            stats = validate_payload_width(
                eval_payload,
                metrics=metrics_by_style[item.style],
                max_pixels=eff_max_pixels,
                source_name=final_source,
                renderer=item.renderer,
                substitution_bounds=sub_bounds_by_style[item.style],
                max_lines=None if item.measure_only else item.max_lines,
                cg_auto_size=item.cg_auto_size,
                cg_auto_right_anchors=item.cg_auto_right_anchors,
                strict_ascii_glyphs=item.strict_ascii_glyphs,
                cg_box_height=item.cg_box_height,
                bytewise_ascii=item.bytewise_ascii,
                box_clear_rows=None if item.measure_only else item.box_clear_rows,
                box_nl2_clear_rows=None if item.measure_only else item.box_nl2_clear_rows,
                box_initial_page_rows=None if item.measure_only else item.box_initial_page_rows,
                choice_post_cursor=resolve_final_choice_cursor(
                    item.renderer,
                    eval_payload,
                    final_source,
                    logical_box_limit=final_logical_limit,
                ),
                choice_measure_width=(
                    resolve_final_choice_cursor(
                        TextRenderer.CG_MEASURE
                        if item.renderer in (TextRenderer.CG, TextRenderer.CG_MEASURE)
                        else TextRenderer.BOX_MEASURE,
                        eval_payload,
                        final_source,
                    )
                    if (
                        item.renderer in (TextRenderer.CG_MEASURE, TextRenderer.BOX_MEASURE)
                        or (item.renderer == TextRenderer.CG and item.cg_auto_size)
                    )
                    else None
                ),
                choice_pair_widths=(
                    resolve_final_choice_pairs(
                        item.renderer,
                        eval_payload,
                        final_source,
                    )
                    if item.cg_auto_size and item.renderer == TextRenderer.CG
                    else ()
                ),
                talk_yes_no_advance=final_talk_yes_no_advance,
                talk_buy_sell_advance=final_talk_buy_sell_advance,
            )
            observations.append({
                "context": item.context,
                "renderer": item.renderer.value,
                "style": item.style,
                "measure_only": item.measure_only,
                "sources": list(item.sources),
                **stats,
            })
            if not item.measure_only:
                target_width = max(target_width, stats["max_line_width"])
                line_total += stats["line_count"]

        inserted_total += inserted
        max_width = max(max_width, target_width)
        contexts_for_target = sorted({item.context for item in requirements})
        records.append({
            "context": contexts_for_target[0],
            "contexts": contexts_for_target,
            "generated_line_break_count": inserted,
            "max_line_width": target_width,
            "requirements": observations,
            "target_id": f"0x{target_id:04X}",
            "usage": "; ".join(
                sorted({src for item in requirements for src in item.sources})
            ),
        })

    # Validate paired ChoiceEntryInfo[2] combined layout (src/scene.c:
    # GetTalkChoiceLabelLayout computes step = max(40, w0 + 18) and compacts down to
    # minStep = w0 + 8 against text->tile_width * 8 (240px) or (activeWidth - 2) * 8;
    # bound compaction only by native 240px Talk capacity, never a tighter policy cap).
    talk_native_limit = _RENDERER_NATIVE_MAX_PIXELS[TextRenderer.TALK]
    talk_limit = min(
        registry.contexts[registry.talk_context].max_pixels,
        talk_native_limit,
    )
    for id0, id1 in effective_choice_pairs:
        if not (0 <= id0 < len(wrapped_effective) and 0 <= id1 < len(wrapped_effective)):
            continue
        p0 = wrapped_effective[id0]
        p1 = wrapped_effective[id1]
        s0 = validate_payload_width(
            p0,
            metrics=metrics_by_style["talk"],
            max_pixels=talk_limit,
            source_name=f"{locale} choice pair (0x{id0:04X}, 0x{id1:04X}) label[0]",
            renderer=TextRenderer.TEXT,
            substitution_bounds=sub_bounds_by_style["talk"],
            max_lines=1,
        )
        s1 = validate_payload_width(
            p1,
            metrics=metrics_by_style["talk"],
            max_pixels=talk_limit,
            source_name=f"{locale} choice pair (0x{id0:04X}, 0x{id1:04X}) label[1]",
            renderer=TextRenderer.TEXT,
            substitution_bounds=sub_bounds_by_style["talk"],
            max_lines=1,
        )
        combined_right = yes_no_choice_post_cursor(
            s0["max_line_width"], s1["max_line_width"], limit=talk_native_limit
        )
        if combined_right > talk_limit:
            raise TextWidthContractError(
                f"{locale} choice pair (0x{id0:04X}, 0x{id1:04X}): combined Talk choice "
                f"layout right edge is {combined_right}px (label0={s0['max_line_width']}px, "
                f"label1={s1['max_line_width']}px), exceeding {talk_limit}px"
            )

    return tuple(output), {
        "context_counts": counts,
        "generated_line_break_count": inserted_total,
        "line_count": line_total,
        "locale": locale,
        "max_line_width": max_width,
        "records": records,
        "registry_sha256": registry.schema_sha256,
        "target_count": len(target_payloads),
        "unclassified_target_count": 0,
        "unclassified_targets": [],
    }
