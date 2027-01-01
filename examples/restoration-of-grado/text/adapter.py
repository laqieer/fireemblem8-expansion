#!/usr/bin/env python3
"""Project-owned typed narrative validator and FE8 text-pipeline adapter for Restoration of Grado.

Consumes the single authoritative binding document (`bindings.json`) and its
per-locale catalogs (`catalog.en.json`, `catalog.ja.json`, `catalog.zh-Hans.json`)
and emits deterministic build-local inputs for the existing `textprocess.py`
and `scripts.localization.game_catalog` toolchain without duplicating any
encoder, Huffman codec, or runtime decoder.
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.localization.game_catalog.compiled_inputs import load_valid_portrait_ids
from scripts.localization.game_catalog.control_streams import (
    LEGACY_SJIS_SPACE_SCALAR,
    tokenize_payload,
)
from scripts.localization.game_catalog.english_source import (
    _encode_preprocessed_native_english_text,
    _strip_comments,
    encode_english_source_text,
    load_english_definitions,
    load_english_source_entries,
)
from scripts.localization.game_locales.ending_metrics import _ascii_widths
from scripts.localization.legacy_spacing import LEGACY_SJIS_SPACE_WIDTH

SUPPORTED_LOCALES: tuple[str, ...] = ("en", "ja", "zh-Hans")
ALLOWED_RENDERERS: frozenset[str] = frozenset((
    "talk_dialogue_240",
    "box_dialogue_192",
    "character_name_40",
    "goal_window_64",
    "system_default_240",
))
ALLOWED_KINDS: frozenset[str] = frozenset((
    "scene",
    "branch",
    "choice_label",
    "choice_confirm",
    "ui_title",
    "ui_name",
    "ui_desc",
    "ui_objective",
    "ui_notice",
    "support",
    "ending",
))
PORTRAIT_REQUIRED_STATUSES: frozenset[str] = frozenset((
    "authored-original",
    "shipped-alias",
    "provisional-standin",
    "engine-active-unit",
))
PORTRAIT_FORBIDDEN_STATUSES: frozenset[str] = frozenset((
    "narration-no-face",
    "system-notice",
))
ALLOWED_PORTRAIT_STATUSES: frozenset[str] = (
    PORTRAIT_REQUIRED_STATUSES | PORTRAIT_FORBIDDEN_STATUSES
)
META_SPEAKERS: frozenset[str] = frozenset(("NARRATION", "SYSTEM"))
BOOLEAN_FIELD_KINDS: frozenset[str] = frozenset((
    "GRADO_STATE_BOOLEAN",
    "GRADO_STATE_MONOTONIC",
))
# Exact short_ui_surface -> (required kind, required renderer) binding contract.
SHORT_UI_SURFACE_CONTRACT: Mapping[str, tuple[str, str]] = {
    "chapter_title_text": ("ui_title", "system_default_240"),
    "character_name_40": ("ui_name", "character_name_40"),
    "character_desc_192": ("ui_desc", "box_dialogue_192"),
    "chapter_objective_text": ("ui_objective", "goal_window_64"),
    "event_popup_notice": ("ui_notice", "box_dialogue_192"),
    "choice_menu_label": ("choice_label", "system_default_240"),
    "choice_confirm_menu": ("choice_label", "system_default_240"),
    "choice_confirmation_cost": ("choice_confirm", "box_dialogue_192"),
}
# Hard system-font pixel width caps enforced per short_ui_surface across every locale.
# chapter_objective_text maps to GoalDisplay_Init's InitText(&proc->texts[0], 8) -> 64px box.
SHORT_UI_SURFACE_MAX_WIDTH_PX: Mapping[str, int] = {
    "chapter_objective_text": 64,
}
# Single-byte controls allowed to vary per locale (layout/pagination/pauses only).
_LOCALE_LAYOUT_CONTROLS: frozenset[int] = frozenset((
    0x01,  # [NL]
    0x02,  # [NL2]
    0x03,  # [A]
    0x04, 0x05, 0x06, 0x07,  # [....]..[.......] pauses
))
# Renderer-specific supported single-byte controls (include/scene.h, src/scene.c:TalkInterpret,
# src/helpbox.c:BoxDialogueInterpreter_Main, src/fontgrp.c:DrawTextInline).
# Note: 0x1F ([.]) has no TalkInterpret handler and falls through to Text_DrawCharacter.
_RENDERER_ALLOWED_SINGLE_BYTE_CONTROLS: Mapping[str, frozenset[int]] = {
    "talk_dialogue_240": frozenset((
        0x00, 0x01, 0x02, 0x03,  # [X], [NL], [NL2], [A]
        0x04, 0x05, 0x06, 0x07,  # pauses
        0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F,  # [Open*]
        0x10, 0x11,  # [LoadFace], [ClearFace]
        0x12, 0x13, 0x14, 0x15,  # [NormalPrint], [FastPrint], [CloseSpeechFast], [CloseSpeechSlow]
        0x16, 0x17,  # [ToggleMouthMove], [ToggleSmile]
        0x18, 0x19, 0x1A, 0x1B,  # [Yes], [No], [BuySell], [ShopContinue]
        0x1C, 0x1D,  # [SendToBack], [FastPrint]
    )),
    "box_dialogue_192": frozenset((
        0x00, 0x01, 0x02, 0x03,  # [X], [NL], [NL2], [A]
        0x04, 0x05, 0x06, 0x07,  # pauses
        0x12, 0x13, 0x14,  # [NormalPrint], [FastPrint], [CloseSpeechFast]
        0x18, 0x19,  # [Yes], [No] (NOT [BuySell] 0x1A / [ShopContinue] 0x1B)
    )),
    "system_default_240": frozenset((0x00, 0x01)),
    "goal_window_64": frozenset((0x00,)),
    "character_name_40": frozenset((0x00,)),
}
# Physical face-slot capacity in FE8 (include/face.h:4: FACE_SLOT_COUNT = 4).
_MAX_PHYSICAL_FACE_SLOTS = 4
# In-battle FightEvent face-slot capacity (src/scene.c:61: FaceConfig_FightEvent maps all
# 4 FaceProc slots onto tileOffset = 0x20 * 0x40, paletteId = 3; >1 concurrent face corrupts
# portrait VRAM/palette and FaceMouth_Loop DMA at oam2 + 28).
_MAX_BANIM_PHYSICAL_FACE_SLOTS = 1
# In-battle speech bubble inner Win0 text width (src/scene.c:PutTalkBubble sets width = 20
# tiles when IsBattleDeamonActive() is non-zero; InitTalkTextWin clips BG0 text to
# (width - 2) * 8 = 18 * 8 = 144px). Map-only bubble-resize/close controls (0x12..0x15),
# 240px choice menus (0x18..0x1B), and [Move*] (0x80 0x0A..0x11) are disallowed in banim.
_BANIM_TALK_BUBBLE_MAX_WIDTH_PX = 144
# Map speech bubble inner Win0 text width (src/scene.c:TalkPrepNextChar computes
# activeWidth = 2 + Div(GetStrTalkLen(...) + 7, 8) with +12px for [A] (0x03), and
# PutTalkBubble requires width <= 28 so x stays in [1, 29 - width] and WIN0H stays
# in [16, 224] without clipping off-screen or wrapping WIN0H left > right).
_MAP_TALK_BUBBLE_MAX_WIDTH_PX = 208
_BANIM_DISALLOWED_SINGLE_BYTE_CONTROLS: frozenset[int] = frozenset((
    0x12, 0x13, 0x14, 0x15,  # [NormalPrint], [FastPrint], [CloseSpeechFast], [CloseSpeechSlow]
    0x18, 0x19, 0x1A, 0x1B,  # [Yes], [No], [BuySell], [ShopContinue]
))
_BANIM_ENEMY_SPEAKER_IDS: frozenset[str] = frozenset((
    "CHAR-BALDRIC",
    "CHAR-KRAHL",
    "CHAR-WEISS",
    "CHAR-RODERICH",
    "CHAR-LUND",
    "NPC-CH03-KAHN",
    "NPC-CH07-ORAN",
))
# Extended controls that produce runtime rendered text via substitution.
_SUBSTITUTION_EXTENDED_CONTROLS: frozenset[int] = frozenset((0x05, 0x06, 0x12, 0x13, 0x14, 0x15, 0x20, 0x22))
# Renderer-specific supported substitution opcodes (src/msg.c:GetStringFromIndex runs StrInsertTact only;
# StartTalkMsg passes GetStringFromIndex directly to TalkInterpret without special-prefix String_ExpandNames).
# BoxDialogueInterpreter_Main (src/helpbox.c:1799-1826) ignores 0x05 ([G]) and 0x06 (userString).
_RENDERER_ALLOWED_SUBSTITUTIONS: Mapping[str, frozenset[int]] = {
    "talk_dialogue_240": frozenset((0x05, 0x20)),
    "box_dialogue_192": frozenset((0x12, 0x13, 0x14, 0x15, 0x20, 0x22)),
    "system_default_240": frozenset(),
    "goal_window_64": frozenset(),
    "character_name_40": frozenset(),
}
# Renderer-specific supported extended opcodes (excluding face-move/eye/blink handled separately).
# TalkInterpret (src/scene.c) has no handlers for 0x12..0x15, 0x22 ([Item]), or 0x23 ([SetName]);
# 0x06 (userString) is rejected as unqualified dynamic substitution; System GetStringFromIndex does
# not invoke StrInsertTact so 0x20 ([Tact]) is also excluded from system_default_240.
_RENDERER_ALLOWED_EXTENDED_CONTROLS: Mapping[str, frozenset[int]] = {
    "talk_dialogue_240": frozenset((
        0x04,  # [BreakTalk]
        0x05, 0x20,  # [G], [Tact]
        0x21, 0x25,  # [ToggleRed], [ToggleColorInvert]
    )),
    "box_dialogue_192": frozenset((
        0x12, 0x13, 0x14, 0x15, 0x20, 0x22,
        0x21, 0x25,
    )),
    "system_default_240": frozenset(),
    "goal_window_64": frozenset(),
    "character_name_40": frozenset(),
}
# Extended controls that operate on sTalkState->faces[activeFaceSlot] (src/scene.c:1120-1205).
_FACE_MOVE_EXTENDED_CONTROLS: frozenset[int] = frozenset(range(0x0A, 0x12))
_FACE_EYE_BLINK_EXTENDED_CONTROLS: frozenset[int] = frozenset(range(0x16, 0x20))
# Controls permitted between the final [A] wait and [X] in interactive dialogue/box payloads.
_TRAILING_POST_A_SINGLE_CONTROLS: frozenset[int] = frozenset((
    0x11,  # [ClearFace]
    0x14,  # [CloseSpeechFast]
    0x15,  # [CloseSpeechSlow]
    0x16,  # [ToggleMouthMove]
    0x17,  # [ToggleSmile]
))
_TRAILING_POST_A_EXTENDED_CONTROLS: frozenset[int] = frozenset((
    0x25,  # [ToggleColorInvert]
))
# Renderers whose emitted consumer generates continuation resume calls (TEXTCONT/TEXTEND).
_CONTINUATION_CAPABLE_RENDERERS: frozenset[str] = frozenset(("talk_dialogue_240",))


def _requires_terminal_a_wait(renderer: str, kind: str, seg_id: str) -> bool:
    """Return True for every interactive Talk/BoxDialogue segment that must wait for input."""
    is_ending_card = kind == "ending" and seg_id.startswith("END-")
    return (
        renderer == "talk_dialogue_240"
        or (renderer == "box_dialogue_192" and kind != "ui_desc" and not is_ending_card)
    )
FORBIDDEN_PLACEHOLDER_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:TODO|TBD|FIXME|PLACEHOLDER|UNTRANSLATED)\b", re.IGNORECASE),
    re.compile(r"\[(?:TODO|TBD|MT|MISSING)[^\]]*\]", re.IGNORECASE),
    re.compile(r"待译|未翻译|占位符|未翻訳|プレースホルダ"),
)
# Representative vanilla FE8U story signatures that must never leak into Grado narrative catalogs.
VANILLA_FE8U_STORY_SNIPPETS: tuple[str, ...] = (
    "In an age long past, evil flooded over the land.",
    "The Fall of Renais",
    "Escape from Castle Renais",
    "Seth, take Eirika and flee to Frelia",
    "General Seth, please! Wait for me!",
    "Eirika, you must flee to Frelia",
    "Prince Ephraim has gone missing",
    "Our sacred stones are our only hope",
)
_HEX_MSG_ID_RE = re.compile(r"^0x[0-9A-Fa-f]{4}$")
_CONTROL_TOKEN_RE = re.compile(r"\[([^\[\]]+)\]")
_STATE_FIELD_RE = re.compile(
    r"GRADO_FIELD\(\s*([A-Z0-9_]+)\s*,\s*\d+\s*,\s*\d+\s*,\s*(GRADO_STATE_[A-Z0-9_]+)\s*,"
    r"\s*\d+\s*,\s*([A-Z0-9_]+)\s*,\s*(GRADO_STATE_[A-Z0-9_]+)\s*\)",
    re.DOTALL,
)
_STATE_COUNT_RE = re.compile(r"GRADO_COUNT\(\s*([A-Z0-9_]+)\s*,")
_STATE_ALIAS_RE = re.compile(r"GRADO_ALIAS\(\s*([A-Z0-9_]+)\s*,\s*([A-Z0-9_]+)\s*,\s*(\d+)\s*\)")
_RECOVERY_ENUM_RE = re.compile(r"\b(GRADO_STATE_RECOVERY_[A-Z0-9_]+)\b")
# Exact chapter-index ownership matching examples/restoration-of-grado/include/grado_campaign_state.def.
_GRADO_CHAPTER_INDICES: Mapping[str, int] = {
    "CH-00": 0, "CH-01": 1, "CH-02": 2, "CH-03": 3, "CH-04": 4, "CH-05": 5,
    "CH-05X": 6, "CH-06": 7, "CH-07": 8, "CH-08": 9, "CH-09": 10, "CH-10": 11,
    "CH-11": 12, "CH-12": 13, "CH-13": 14, "CH-14": 15, "CH-15": 16, "CH-16": 17,
    "CH-17": 18, "CH-18": 19, "CH-18X": 20, "CH-19": 21, "CH-FINAL": 21, "FINAL": 21,
}


class GradoNarrativeError(ValueError):
    """Raised when Grado narrative bindings or locale catalogs violate the contract."""


def _is_strict_int(value: Any) -> bool:
    return type(value) is int


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise GradoNarrativeError(f"{path}: failed to load JSON: {error}") from error


def _load_grado_state_symbols(
    repo_root: Path,
) -> tuple[dict[str, str], dict[str, int | None], dict[str, tuple[str, int]], frozenset[str]]:
    def_path = repo_root / "examples/restoration-of-grado/include/grado_campaign_state.def"
    hdr_path = repo_root / "examples/restoration-of-grado/include/grado_state.h"
    if not def_path.is_file() or not hdr_path.is_file():
        raise GradoNarrativeError(
            f"missing Grado state contract headers under {def_path.parent}"
        )
    def_text = def_path.read_text(encoding="utf-8")
    hdr_text = hdr_path.read_text(encoding="utf-8")
    fields: dict[str, str] = {}
    field_chapters: dict[str, int | None] = {}
    for name, kind, chapter_tok, scope in _STATE_FIELD_RE.findall(def_text):
        fields[name] = kind
        if scope == "GRADO_STATE_CHAPTER":
            if not chapter_tok.isdigit():
                raise GradoNarrativeError(
                    f"{def_path}: chapter-scoped field {name!r} has non-numeric chapter {chapter_tok!r}"
                )
            field_chapters[name] = int(chapter_tok)
        else:
            field_chapters[name] = None
    for name in _STATE_COUNT_RE.findall(def_text):
        fields[name] = "GRADO_STATE_COUNTER"
        field_chapters[name] = None
    aliases = {
        alias: (field, int(value))
        for alias, field, value in _STATE_ALIAS_RE.findall(def_text)
    }
    recoveries = frozenset(_RECOVERY_ENUM_RE.findall(hdr_text))
    return fields, field_chapters, aliases, recoveries


def _resolve_definitions_path(text_dir: Path, repo_root: Path) -> Path:
    project_defs = text_dir / "textdefs.txt"
    if project_defs.is_file():
        return project_defs
    return repo_root / "texts/textdefs.txt"


def _load_portrait_fid_map(repo_root: Path, definitions_path: Path | None = None) -> dict[str, int]:
    defs = load_english_definitions(definitions_path or (repo_root / "texts/textdefs.txt"))
    fid_map: dict[str, int] = {}
    for name, raw in defs.items():
        if not name.startswith("FID_") or len(raw) != 2:
            continue
        lo, hi = raw
        if lo == 0xFF and hi == 0xFF:
            fid_map[name] = 0xFFFF
        elif hi >= 1:
            fid_map[name] = lo | ((hi - 1) << 8)
    return fid_map


def _validate_condition(
    cond: Any,
    *,
    seg_id: str,
    fields: Mapping[str, str],
    field_chapters: Mapping[str, int | None],
    segment_chapter: str | None,
    aliases: Mapping[str, tuple[str, int]],
    recoveries: frozenset[str],
    unit_ids: frozenset[str],
    allow_none: bool = True,
) -> None:
    def _check_field_chapter(field_name: str) -> None:
        required_chapter = field_chapters.get(field_name)
        if required_chapter is None:
            return
        seg_chapter_idx = (
            _GRADO_CHAPTER_INDICES.get(segment_chapter)
            if isinstance(segment_chapter, str)
            else None
        )
        if seg_chapter_idx != required_chapter:
            raise GradoNarrativeError(
                f"{seg_id}: chapter-scoped field {field_name!r} belongs to chapter "
                f"{required_chapter}, incompatible with segment chapter {segment_chapter!r} "
                "(GRADO_STATE_VALUE_CHAPTER)"
            )

    if cond is None:
        if allow_none:
            return
        raise GradoNarrativeError(f"{seg_id}: nested condition predicate cannot be null")
    if not isinstance(cond, dict):
        raise GradoNarrativeError(f"{seg_id}: condition must be an object or null")
    kind = cond.get("kind")
    if kind == "all_of":
        preds = cond.get("predicates")
        if not isinstance(preds, list) or len(preds) < 2:
            raise GradoNarrativeError(f"{seg_id}: all_of condition requires >= 2 predicates")
        for sub in preds:
            _validate_condition(
                sub,
                seg_id=seg_id,
                fields=fields,
                field_chapters=field_chapters,
                segment_chapter=segment_chapter,
                aliases=aliases,
                recoveries=recoveries,
                unit_ids=unit_ids,
                allow_none=False,
            )
        return
    if kind in ("state_equals", "choice_option"):
        field = cond.get("field")
        alias = cond.get("alias")
        value = cond.get("value")
        if field not in fields:
            raise GradoNarrativeError(f"{seg_id}: unknown Grado state field {field!r}")
        _check_field_chapter(field)
        if alias not in aliases:
            raise GradoNarrativeError(f"{seg_id}: unknown Grado state alias {alias!r}")
        if not _is_strict_int(value):
            raise GradoNarrativeError(f"{seg_id}: condition value must be an integer, got {value!r}")
        expected_field, expected_val = aliases[alias]
        if expected_field != field or expected_val != value:
            raise GradoNarrativeError(
                f"{seg_id}: alias {alias!r} resolves to ({expected_field}, {expected_val}), "
                f"not ({field}, {value})"
            )
        return
    if kind in ("flag_set", "flag_clear"):
        field = cond.get("field")
        if field not in fields:
            raise GradoNarrativeError(f"{seg_id}: unknown Grado flag field {field!r}")
        if fields[field] not in BOOLEAN_FIELD_KINDS:
            raise GradoNarrativeError(
                f"{seg_id}: {kind} requires boolean/monotonic field, but {field!r} is {fields[field]}"
            )
        _check_field_chapter(field)
        return
    if kind == "state_recovery":
        field = cond.get("field")
        recovery = cond.get("recovery")
        if field not in fields:
            raise GradoNarrativeError(f"{seg_id}: unknown recovery field {field!r}")
        _check_field_chapter(field)
        if recovery not in recoveries:
            raise GradoNarrativeError(f"{seg_id}: unknown recovery enum {recovery!r}")
        return
    if kind in ("unit_match", "unit_defeated", "unit_alive", "unit_unavailable"):
        unit = cond.get("unit")
        if unit != "ANY_OTHER_ALLY" and unit not in unit_ids:
            raise GradoNarrativeError(f"{seg_id}: unknown unit operand {unit!r}")
        return
    if kind == "unit_defeated_any":
        units = cond.get("units")
        if not isinstance(units, list) or not units:
            raise GradoNarrativeError(f"{seg_id}: unit_defeated_any requires non-empty units list")
        for unit in units:
            if unit not in unit_ids:
                raise GradoNarrativeError(f"{seg_id}: unknown unit operand {unit!r}")
        return
    raise GradoNarrativeError(f"{seg_id}: unsupported condition kind {kind!r}")


_GLYPH_STRUCT_RE = re.compile(
    r"struct\s+Glyph\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\{(.*?)\n\};",
    re.DOTALL,
)
_GLYPH_WIDTH_RE = re.compile(r"\.width\s*=\s*(\d+)")
_GLYPH_BITMAP_RE = re.compile(r"\.bitmap\s*=\s*\{([^}]*)\}", re.DOTALL)
_GLYPH_TABLE_RE = re.compile(
    r"struct\s+Glyph\s*\*\s*(?:const\s+)?TextGlyphs_System\[\]\s*=\s*\{(.*?)\n\};",
    re.DOTALL,
)


def _glyph_2bpp_ink_right_px(rows: Sequence[int]) -> int:
    """Return exclusive rightmost non-zero pixel column (0..16) in a 16x16 2bpp glyph."""
    max_col = -1
    for word in rows:
        if word == 0:
            continue
        for col in range(15, max_col, -1):
            if (word >> (col * 2)) & 3:
                max_col = col
                break
    return max_col + 1


def _load_grado_system_font_metrics(
    repo_root: Path,
) -> tuple[dict[int, tuple[int, int]], dict[str, dict[int, tuple[int, int]]]]:
    """Load exact GBA System font (advance_px, ink_right_px) for EN and Grado JA/ZH-Hans."""
    expected_ascii_widths = _ascii_widths(repo_root, style="system")
    glyphs_h_path = repo_root / "src/data/fonts/glyphs_1.h"
    try:
        glyphs_src = glyphs_h_path.read_text(encoding="utf-8")
    except OSError as error:
        raise GradoNarrativeError(f"missing ASCII system font table {glyphs_h_path}: {error}") from error

    glyph_defs: dict[str, tuple[int, int]] = {}
    for match in _GLYPH_STRUCT_RE.finditer(glyphs_src):
        name, body = match.group(1), match.group(2)
        w_match = _GLYPH_WIDTH_RE.search(body)
        bm_match = _GLYPH_BITMAP_RE.search(body)
        if w_match is None or bm_match is None:
            raise GradoNarrativeError(f"{glyphs_h_path}: malformed struct Glyph {name!r}")
        rows = [int(tok, 0) for tok in re.findall(r"0x[0-9A-Fa-f]+|\d+", bm_match.group(1))]
        if len(rows) != 16:
            raise GradoNarrativeError(
                f"{glyphs_h_path}: struct Glyph {name!r} has {len(rows)} bitmap rows (expected 16)"
            )
        glyph_defs[name] = (int(w_match.group(1)), _glyph_2bpp_ink_right_px(rows))

    table_match = _GLYPH_TABLE_RE.search(glyphs_src)
    if table_match is None:
        raise GradoNarrativeError(f"{glyphs_h_path}: TextGlyphs_System table not found")
    ascii_metrics: dict[int, tuple[int, int]] = {}
    table_entries = [tok.strip() for tok in table_match.group(1).split(",") if tok.strip()]
    for idx, tok in enumerate(table_entries):
        if tok == "NULL":
            continue
        if not tok.startswith("&") or tok[1:] not in glyph_defs:
            raise GradoNarrativeError(
                f"{glyphs_h_path}: unknown TextGlyphs_System[{idx}] glyph reference {tok!r}"
            )
        ascii_metrics[idx] = glyph_defs[tok[1:]]

    for codepoint, expected_w in expected_ascii_widths.items():
        got = ascii_metrics.get(codepoint)
        if got is None or got[0] != expected_w:
            raise GradoNarrativeError(
                f"{glyphs_h_path}: ASCII U+{codepoint:04X} width mismatch ({got!r} != {expected_w})"
            )

    grado_font_dir = repo_root / "graphics/fonts/grado"
    cjk_metrics: dict[str, dict[int, tuple[int, int]]] = {}
    for locale in ("ja", "zh-Hans"):
        cp_path = grado_font_dir / f"{locale}.system.codepoints.u32le"
        w_path = grado_font_dir / f"{locale}.system.widths.u8"
        tile_path = grado_font_dir / f"{locale}.system.glyphs.2bpp"
        try:
            cp_raw = cp_path.read_bytes()
            w_raw = w_path.read_bytes()
            tile_raw = tile_path.read_bytes()
        except OSError as error:
            raise GradoNarrativeError(
                f"missing Grado system font metrics for {locale}: {error}"
            ) from error
        if len(cp_raw) != len(w_raw) * 4:
            raise GradoNarrativeError(
                f"{cp_path}: codepoint/width count mismatch ({len(cp_raw)} bytes vs {len(w_raw)} widths)"
            )
        if len(tile_raw) != len(w_raw) * 64:
            raise GradoNarrativeError(
                f"{tile_path}: glyph tile count mismatch ({len(tile_raw)} bytes vs {len(w_raw)} * 64)"
            )
        cps = struct.unpack(f"<{len(w_raw)}I", cp_raw)
        loc_map: dict[int, tuple[int, int]] = {}
        for i, (cp, w) in enumerate(zip(cps, w_raw)):
            rows = struct.unpack_from("<16I", tile_raw, i * 64)
            loc_map[cp] = (int(w), _glyph_2bpp_ink_right_px(rows))
        from scripts.fonttools.muzaipixel import (
            default_muzaipixel_fallback_enabled,
            load_muzaipixel_override_blobs,
        )
        if default_muzaipixel_fallback_enabled(repo_root):
            override = load_muzaipixel_override_blobs(repo_root, target="grado").get(
                f"{locale}.system"
            )
            if override is not None:
                m_cp_raw, m_w_raw, m_tile_raw = override
                m_cps = struct.unpack(f"<{len(m_w_raw)}I", m_cp_raw)
                for i, (cp, w) in enumerate(zip(m_cps, m_w_raw)):
                    rows = struct.unpack_from("<16I", m_tile_raw, i * 64)
                    loc_map[cp] = (int(w), _glyph_2bpp_ink_right_px(rows))
        cjk_metrics[locale] = loc_map
    return ascii_metrics, cjk_metrics


def _measure_system_tokens_layout_px(
    tokens: Sequence[Any],
    *,
    locale: str,
    seg_id: str,
    ascii_metrics: Mapping[int, tuple[int, int]],
    cjk_metrics: Mapping[str, Mapping[int, tuple[int, int]]],
    center_box_px: int | None = None,
) -> tuple[int, int]:
    """Return (max_advance_px, max_ink_end_px) across lines using exact FE8 System bitmaps."""
    max_advance_px = 0
    max_ink_end_px = 0
    cur_advance_px = 0
    cur_ink_right_px = 0
    loc_cjk = cjk_metrics.get(locale, {})

    def _finish_line() -> None:
        nonlocal max_advance_px, max_ink_end_px, cur_advance_px, cur_ink_right_px
        if cur_advance_px > max_advance_px:
            max_advance_px = cur_advance_px
        start_x = (
            max(0, (center_box_px - cur_advance_px) // 2)
            if center_box_px is not None
            else 0
        )
        line_ink_end = (start_x + cur_ink_right_px) if cur_ink_right_px > 0 else 0
        if line_ink_end > max_ink_end_px:
            max_ink_end_px = line_ink_end
        cur_advance_px = 0
        cur_ink_right_px = 0

    for token in tokens:
        if token.kind == "control" and token.control == 0x01:
            _finish_line()
            continue
        if token.kind != "scalar" or token.scalar is None:
            continue
        scalar = token.scalar
        if scalar < 0x20:
            continue
        if scalar == LEGACY_SJIS_SPACE_SCALAR:
            if locale != "en":
                cur_advance_px += LEGACY_SJIS_SPACE_WIDTH
            else:
                fb = ascii_metrics.get(0x3F)
                m81 = ascii_metrics.get(0x81, fb)
                m40 = ascii_metrics.get(0x40, fb)
                if m81 is None or m40 is None:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: missing ASCII system glyph for legacy space"
                    )
                if m81[1] > 0:
                    cur_ink_right_px = max(cur_ink_right_px, cur_advance_px + m81[1])
                cur_advance_px += m81[0]
                if m40[1] > 0:
                    cur_ink_right_px = max(cur_ink_right_px, cur_advance_px + m40[1])
                cur_advance_px += m40[0]
            continue
        if scalar < 0x80:
            metric = ascii_metrics.get(scalar)
            if metric is None:
                raise GradoNarrativeError(
                    f"{locale}:{seg_id}: ASCII U+{scalar:04X} is absent from system font"
                )
            w, ink_right = metric
            if ink_right > 0:
                cur_ink_right_px = max(cur_ink_right_px, cur_advance_px + ink_right)
            cur_advance_px += w
            continue
        if scalar == 0x3000 and locale != "en":
            cur_advance_px += 16
            continue
        if locale == "en":
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: non-ASCII U+{scalar:04X} is absent from English system font"
            )
        metric = loc_cjk.get(scalar)
        if metric is None:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: U+{scalar:04X} ({chr(scalar)}) is absent from Grado {locale}.system font"
            )
        w, ink_right = metric
        if ink_right > 0:
            cur_ink_right_px = max(cur_ink_right_px, cur_advance_px + ink_right)
        cur_advance_px += w
    _finish_line()
    return max_advance_px, max_ink_end_px


_TALK_GLYPH_TABLE_RE = re.compile(
    r"struct\s+Glyph\s*\*\s*(?:const\s+)?TextGlyphs_Talk\[\]\s*=\s*\{(.*?)\n\};",
    re.DOTALL,
)


def _load_grado_talk_font_metrics(
    repo_root: Path,
) -> tuple[dict[int, tuple[int, int]], dict[str, dict[int, tuple[int, int]]]]:
    """Load exact GBA Talk font (advance_px, ink_right_px) for EN and Grado JA/ZH-Hans."""
    expected_ascii_widths = _ascii_widths(repo_root, style="talk")
    glyphs_h_path = repo_root / "src/data/fonts/glyphs_2.h"
    try:
        glyphs_src = glyphs_h_path.read_text(encoding="utf-8")
    except OSError as error:
        raise GradoNarrativeError(f"missing ASCII talk font table {glyphs_h_path}: {error}") from error

    glyph_defs: dict[str, tuple[int, int]] = {}
    for match in _GLYPH_STRUCT_RE.finditer(glyphs_src):
        name, body = match.group(1), match.group(2)
        w_match = _GLYPH_WIDTH_RE.search(body)
        bm_match = _GLYPH_BITMAP_RE.search(body)
        if w_match is None or bm_match is None:
            raise GradoNarrativeError(f"{glyphs_h_path}: malformed struct Glyph {name!r}")
        rows = [int(tok, 0) for tok in re.findall(r"0x[0-9A-Fa-f]+|\d+", bm_match.group(1))]
        if len(rows) != 16:
            raise GradoNarrativeError(
                f"{glyphs_h_path}: struct Glyph {name!r} has {len(rows)} bitmap rows (expected 16)"
            )
        glyph_defs[name] = (int(w_match.group(1)), _glyph_2bpp_ink_right_px(rows))

    table_match = _TALK_GLYPH_TABLE_RE.search(glyphs_src)
    if table_match is None:
        raise GradoNarrativeError(f"{glyphs_h_path}: TextGlyphs_Talk table not found")
    ascii_metrics: dict[int, tuple[int, int]] = {}
    table_entries = [tok.strip() for tok in table_match.group(1).split(",") if tok.strip()]
    for idx, tok in enumerate(table_entries):
        if tok == "NULL":
            continue
        if not tok.startswith("&") or tok[1:] not in glyph_defs:
            raise GradoNarrativeError(
                f"{glyphs_h_path}: unknown TextGlyphs_Talk[{idx}] glyph reference {tok!r}"
            )
        ascii_metrics[idx] = glyph_defs[tok[1:]]

    for codepoint, expected_w in expected_ascii_widths.items():
        got = ascii_metrics.get(codepoint)
        if got is None or got[0] != expected_w:
            raise GradoNarrativeError(
                f"{glyphs_h_path}: ASCII U+{codepoint:04X} talk width mismatch ({got!r} != {expected_w})"
            )

    grado_font_dir = repo_root / "graphics/fonts/grado"
    cjk_metrics: dict[str, dict[int, tuple[int, int]]] = {}
    for locale in ("ja", "zh-Hans"):
        cp_path = grado_font_dir / f"{locale}.talk.codepoints.u32le"
        w_path = grado_font_dir / f"{locale}.talk.widths.u8"
        tile_path = grado_font_dir / f"{locale}.talk.glyphs.2bpp"
        try:
            cp_raw = cp_path.read_bytes()
            w_raw = w_path.read_bytes()
            tile_raw = tile_path.read_bytes()
        except OSError as error:
            raise GradoNarrativeError(
                f"missing Grado talk font metrics for {locale}: {error}"
            ) from error
        if len(cp_raw) != len(w_raw) * 4:
            raise GradoNarrativeError(
                f"{cp_path}: codepoint/width count mismatch ({len(cp_raw)} bytes vs {len(w_raw)} widths)"
            )
        if len(tile_raw) != len(w_raw) * 64:
            raise GradoNarrativeError(
                f"{tile_path}: glyph tile count mismatch ({len(tile_raw)} bytes vs {len(w_raw)} * 64)"
            )
        cps = struct.unpack(f"<{len(w_raw)}I", cp_raw)
        loc_map: dict[int, tuple[int, int]] = {}
        for i, (cp, w) in enumerate(zip(cps, w_raw)):
            rows = struct.unpack_from("<16I", tile_raw, i * 64)
            loc_map[cp] = (int(w), _glyph_2bpp_ink_right_px(rows))
        from scripts.fonttools.muzaipixel import (
            default_muzaipixel_fallback_enabled,
            load_muzaipixel_override_blobs,
        )
        if default_muzaipixel_fallback_enabled(repo_root):
            override = load_muzaipixel_override_blobs(repo_root, target="grado").get(
                f"{locale}.talk"
            )
            if override is not None:
                m_cp_raw, m_w_raw, m_tile_raw = override
                m_cps = struct.unpack(f"<{len(m_w_raw)}I", m_cp_raw)
                for i, (cp, w) in enumerate(zip(m_cps, m_w_raw)):
                    rows = struct.unpack_from("<16I", m_tile_raw, i * 64)
                    loc_map[cp] = (int(w), _glyph_2bpp_ink_right_px(rows))
        cjk_metrics[locale] = loc_map
    return ascii_metrics, cjk_metrics


# include/bmio.h & src/bmio.c::TrySetTacticianName: sizeof(gPlaySt.playerName) - 1 = 10 encoded bytes.
_TACTICIAN_NAME_MAX_BYTES = 10
# src/bmlib.c::NumberToStringAscii formats up to 6 decimal positions (numOff <= 5) plus optional '-'.
_GOLD_NUMBER_MAX_DIGITS = 6


def _compute_talk_substitution_widths(
    *,
    locale: str,
    ascii_metrics: Mapping[int, tuple[int, int]],
    loc_cjk: Mapping[int, int] | Mapping[int, tuple[int, int]],
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Return sorted tuples (gold_widths, tact_widths) of all attainable pixel widths."""
    digit_widths = sorted(
        {ascii_metrics[ord(d)][0] for d in "0123456789" if ord(d) in ascii_metrics}
    ) or [8]
    gold_dp: list[set[int]] = [set() for _ in range(_GOLD_NUMBER_MAX_DIGITS + 1)]
    gold_dp[0].add(0)
    for k in range(1, _GOLD_NUMBER_MAX_DIGITS + 1):
        gold_dp[k].update(p + w for p in gold_dp[k - 1] for w in digit_widths)
    gold_set: set[int] = set().union(*gold_dp[1:])
    if ord("-") in ascii_metrics:
        dash_w = ascii_metrics[ord("-")][0]
        gold_set.update(g + dash_w for g in list(gold_set))
    gold_widths = tuple(sorted(gold_set))

    # Exact subset-sum DP over _TACTICIAN_NAME_MAX_BYTES (0..10 UTF-8 bytes) for
    # all attainable mixed ASCII/UTF-8 tactician-name widths.
    widths_by_blen: dict[int, set[int]] = {}
    for sc, (w, _ink) in ascii_metrics.items():
        if 0x20 <= sc < 0x7F:
            widths_by_blen.setdefault(1, set()).add(w)
    if locale != "en":
        widths_by_blen.setdefault(3, set()).add(16)  # U+3000 is 3 UTF-8 bytes, 16px synthesized spacing
        for sc, metric_cjk in loc_cjk.items():
            if sc < 0x80:
                continue
            blen = len(chr(sc).encode("utf-8"))
            if blen > _TACTICIAN_NAME_MAX_BYTES:
                continue
            w = metric_cjk[0] if isinstance(metric_cjk, tuple) else metric_cjk
            widths_by_blen.setdefault(blen, set()).add(w)
    tact_dp: list[set[int]] = [set() for _ in range(_TACTICIAN_NAME_MAX_BYTES + 1)]
    tact_dp[0].add(0)
    for b in range(1, _TACTICIAN_NAME_MAX_BYTES + 1):
        for blen, ws in widths_by_blen.items():
            if blen <= b and tact_dp[b - blen]:
                tact_dp[b].update(p + w for p in tact_dp[b - blen] for w in ws)
    tact_widths = tuple(sorted(set().union(*tact_dp)))
    return gold_widths, tact_widths


def _compute_talk_substitution_bounds(
    *,
    locale: str,
    ascii_metrics: Mapping[int, tuple[int, int]],
    loc_cjk: Mapping[int, int] | Mapping[int, tuple[int, int]],
) -> tuple[int, int]:
    """Return worst-case (max_gold_px, max_tact_px) from attainable width sets."""
    gold_widths, tact_widths = _compute_talk_substitution_widths(
        locale=locale,
        ascii_metrics=ascii_metrics,
        loc_cjk=loc_cjk,
    )
    return gold_widths[-1], tact_widths[-1]


_TALK_CHOICE_LABELS_CACHE: dict[tuple[str, str], tuple[tuple[str, str], tuple[str, str]]] = {}


def _load_talk_choice_labels(
    repo_root: Path,
    locale: str,
) -> tuple[tuple[str, str], tuple[str, str]]:
    """Load exact localized (Yes/No, Buy/Sell) labels for src/scene.c::gYesNoTalkChoice/gBuySellTalkChoice."""
    cache_key = (str(repo_root.resolve()), locale)
    cached = _TALK_CHOICE_LABELS_CACHE.get(cache_key)
    if cached is not None:
        return cached
    if locale == "en":
        entries = load_english_source_entries(
            repo_root / "texts/texts.txt",
            repo_root / "texts/textdefs.txt",
            target_count=3414,
        )
        def _en_label(mid: int) -> str:
            raw = entries[mid].encoded_bytes
            return "".join(chr(b) for b in raw if 0x20 <= b < 0x7F)
        result = ((_en_label(0x0843), _en_label(0x0844)), (_en_label(0x0845), _en_label(0x0846)))
    elif locale == "ja":
        raw_ja = _load_json(repo_root / "texts/locales/ja/raw.json")["providers"]
        idx_text = (repo_root / "texts/locales/ja/indexed.txt").read_text(encoding="utf-8")
        idx_map = {p[:4].upper(): p[5:].strip() for p in idx_text.split("#0x")[1:]}
        result = (
            (raw_ja["0x0843"]["text"], raw_ja["0x0844"]["text"]),
            (idx_map["07BD"], idx_map["07BE"]),
        )
    else:
        raw_zh = {
            rec["import_id"]: rec["text"]
            for rec in _load_json(repo_root / "texts/locales/zh-Hans/raw.json")["records"]
        }
        idx_text = (repo_root / "texts/locales/zh-Hans/indexed.txt").read_text(encoding="utf-8")
        idx_map = {p[:4].upper(): p[5:].strip() for p in idx_text.split("#0x")[1:]}
        result = (
            (raw_zh["fe8cn.raw.import-0017"], raw_zh["fe8cn.raw.import-0018"]),
            (idx_map["07BD"], idx_map["07BE"]),
        )
    _TALK_CHOICE_LABELS_CACHE[cache_key] = result
    return result


def _measure_plain_talk_label_px(
    label: str,
    *,
    locale: str,
    seg_id: str,
    ascii_metrics: Mapping[int, tuple[int, int]],
    loc_cjk: Mapping[int, int] | Mapping[int, tuple[int, int]],
) -> int:
    total = 0
    for ch in label:
        sc = ord(ch)
        if sc >= 0x20:
            w, _ = _talk_scalar_advance_and_ink(
                sc,
                locale=locale,
                seg_id=seg_id,
                ascii_metrics=ascii_metrics,
                loc_cjk=loc_cjk,
            )
            total += w
    return total


def _talk_choice_required_width(first_w: int, second_w: int) -> int:
    """Mirror src/scene.c::GetTalkChoiceRequiredWidth."""
    step = max(40, first_w + 18)
    return 16 + step + second_w


def _talk_choice_label_layout_right(
    limit: int,
    origin: int,
    first_w: int,
    second_w: int,
) -> int:
    """Mirror src/scene.c::GetTalkChoiceLabelLayout and return secondX + secondWidth."""
    first_x = origin + 16
    step = max(40, first_w + 18)
    second_x = first_x + step
    right = second_x + second_w
    if right > limit:
        first_x -= right - limit
        if first_x < origin:
            first_x = origin
        second_x = first_x + step
        right = second_x + second_w
        if right > limit:
            min_step = first_w + 8
            step = limit - first_x - second_w
            if step < min_step:
                step = min_step
            second_x = first_x + step
            right = second_x + second_w
    return right


def _talk_scalar_advance_and_ink(
    scalar: int,
    *,
    locale: str,
    seg_id: str,
    ascii_metrics: Mapping[int, tuple[int, int]],
    loc_cjk: Mapping[int, int] | Mapping[int, tuple[int, int]],
) -> tuple[int, int]:
    """Return (advance_px, ink_right_px) for a Talk-font scalar >= 0x20."""
    if scalar == LEGACY_SJIS_SPACE_SCALAR:
        if locale != "en":
            return LEGACY_SJIS_SPACE_WIDTH, 0
        # Native English UTF-8 builds (FE8_TEXT_UTF8_ENABLED, Text_UsesLocalizedFont()==FALSE)
        # render 0x81 0x40 ([TAB]) via Text_DrawCharacterAscii as two 1-byte glyphs:
        # 0x81 (fallback '?' = 7px) + 0x40 ('@' = 8px) = 15px total.
        fb = ascii_metrics.get(0x3F)
        m81 = ascii_metrics.get(0x81, fb)
        m40 = ascii_metrics.get(0x40, fb)
        if m81 is None or m40 is None:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: missing ASCII talk glyph for legacy space"
            )
        ink = max(m81[1], m81[0] + m40[1]) if (m81[1] > 0 or m40[1] > 0) else 0
        return m81[0] + m40[0], ink
    if scalar < 0x80:
        metric = ascii_metrics.get(scalar)
        if metric is None:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: ASCII U+{scalar:04X} is absent from talk font"
            )
        return metric
    if scalar == 0x3000 and locale != "en":
        return 16, 0
    if locale == "en":
        raise GradoNarrativeError(
            f"{locale}:{seg_id}: non-ASCII U+{scalar:04X} is absent from English talk font"
        )
    metric_cjk = loc_cjk.get(scalar)
    if metric_cjk is None:
        raise GradoNarrativeError(
            f"{locale}:{seg_id}: U+{scalar:04X} ({chr(scalar)}) is absent from Grado {locale}.talk font"
        )
    if isinstance(metric_cjk, tuple):
        return metric_cjk
    return metric_cjk, metric_cjk


def _measure_talk_tokens_layout_px(
    tokens: Sequence[Any],
    *,
    locale: str,
    seg_id: str,
    ascii_metrics: Mapping[int, tuple[int, int]],
    cjk_metrics: Mapping[str, Mapping[int, int]] | Mapping[str, Mapping[int, tuple[int, int]]],
) -> tuple[int, int]:
    """Return (max_advance_px, max_ink_end_px) across banim talk-bubble lines using FE8 Talk bitmaps.

    Called after _check_payload_controls enforces the closed banim control subset
    (_MAX_BANIM_PHYSICAL_FACE_SLOTS == 1, no 0x12..0x15 bubble-resize/close controls,
    no 0x18..0x1B choices, and no [Move*] controls), so only [NL], [NL2], and
    [ClearFace] on the active loaded speaker reset the line cursor.
    """
    max_advance_px = 0
    max_ink_end_px = 0
    cur_advance_px = 0
    cur_ink_right_px = 0
    loc_cjk = cjk_metrics.get(locale, {})
    max_gold_px, max_tact_px = _compute_talk_substitution_bounds(
        locale=locale,
        ascii_metrics=ascii_metrics,
        loc_cjk=loc_cjk,
    )

    def _finish_line() -> None:
        nonlocal max_advance_px, max_ink_end_px, cur_advance_px, cur_ink_right_px
        if cur_advance_px > max_advance_px:
            max_advance_px = cur_advance_px
        if cur_ink_right_px > max_ink_end_px:
            max_ink_end_px = cur_ink_right_px
        cur_advance_px = 0
        cur_ink_right_px = 0

    for token in tokens:
        if token.kind == "control" and token.control is not None:
            if token.control in (0x01, 0x02, 0x11):  # [NL], [NL2], [ClearFace]
                _finish_line()
            continue
        if token.kind == "extended" and token.scalar in (0x05, 0x20):  # [G], [Tact]
            sub_w = max_gold_px if token.scalar == 0x05 else max_tact_px
            cur_ink_right_px = max(cur_ink_right_px, cur_advance_px + sub_w)
            cur_advance_px += sub_w
            continue
        if token.kind != "scalar" or token.scalar is None or token.scalar < 0x20:
            continue
        w, ink_right = _talk_scalar_advance_and_ink(
            token.scalar,
            locale=locale,
            seg_id=seg_id,
            ascii_metrics=ascii_metrics,
            loc_cjk=loc_cjk,
        )
        if ink_right > 0:
            cur_ink_right_px = max(cur_ink_right_px, cur_advance_px + ink_right)
        cur_advance_px += w
    _finish_line()
    return max_advance_px, max_ink_end_px


def _resolve_grado_char_portrait_id(
    char_sym: str,
    speakers: Mapping[str, Any],
) -> int | None:
    """Resolve GRADO_CHAR_* enum name to its speaker portrait_id in bindings.json."""
    stem = char_sym.removeprefix("GRADO_CHAR_").replace("_", "-")
    for candidate in (stem, f"CHAR-{stem}"):
        sp = speakers.get(candidate)
        if isinstance(sp, dict) and _is_strict_int(sp.get("portrait_id")):
            return sp["portrait_id"]
    suffix = f"-{stem}"
    for sp_id, sp in speakers.items():
        if sp_id.startswith("NPC-") and sp_id.endswith(suffix):
            if isinstance(sp, dict) and _is_strict_int(sp.get("portrait_id")):
                return sp["portrait_id"]
    return None


def _load_grado_battle_talk_macros(
    repo_root: Path,
    speakers: Mapping[str, Any] | None = None,
    banim_enemy_pids: frozenset[int] = frozenset(),
) -> tuple[frozenset[str], dict[str, frozenset[int]]]:
    """Return (all_battle_defeat_macros, defeat_ally_subject_pids) with transitive EventScr_* BFS."""
    bq_path = repo_root / "examples/restoration-of-grado/providers/data_battlequotes.c"
    src_dir = repo_root / "examples/restoration-of-grado/src"
    if not bq_path.is_file() or not src_dir.is_dir():
        raise GradoNarrativeError(f"missing Grado battlequotes provider {bq_path}")
    bq_src = _strip_comments(bq_path.read_text(encoding="utf-8"), source_name=str(bq_path))
    event_defs: dict[str, str] = {}
    for p in sorted(src_dir.glob("*.c")):
        c_src = _strip_comments(p.read_text(encoding="utf-8"), source_name=str(p))
        for m in re.finditer(r"\bEventScr\s+(EventScr_[A-Za-z0-9_]+)\s*\[\]\s*=\s*\{(.*?)\};", c_src, re.S):
            event_defs[m.group(1)] = m.group(2)

    def _collect_event_macros(root_sym: str) -> set[str]:
        visited: set[str] = set()
        queue = [root_sym]
        collected: set[str] = set()
        while queue:
            sym = queue.pop()
            if sym in visited:
                continue
            visited.add(sym)
            body = event_defs.get(sym)
            if body is None:
                raise GradoNarrativeError(
                    f"{bq_path}: referenced battle/defeat EventScr {sym!r} not found under {src_dir}"
                )
            collected.update(re.findall(r"\bGRADO_MSG_[A-Z0-9_]+\b", body))
            for sub_sym in re.findall(r"\bEventScr_[A-Za-z0-9_]+\b", body):
                if sub_sym not in visited:
                    queue.append(sub_sym)
        return collected

    macros: set[str] = set(re.findall(r"\bGRADO_MSG_[A-Z0-9_]+\b", bq_src))
    for ev_sym in sorted(set(re.findall(r"\bEventScr_[A-Za-z0-9_]+\b", bq_src))):
        macros.update(_collect_event_macros(ev_sym))

    defeat_ally_subjects: dict[str, set[int]] = {}
    if speakers is not None and "gDefeatTalkList[]" in bq_src:
        defeat_section = bq_src.split("gDefeatTalkList[]", 1)[1]
        for entry_match in re.finditer(r"\{([^{}]+)\}", defeat_section):
            entry_body = entry_match.group(1)
            pid_match = re.search(r"\.pid\s*=\s*(GRADO_CHAR_[A-Z0-9_]+|0x[0-9A-Fa-f]+)", entry_body)
            if pid_match is None or pid_match.group(1).startswith("0x"):
                continue
            entry_macros: set[str] = set(re.findall(r"\bGRADO_MSG_[A-Z0-9_]+\b", entry_body))
            for ev_sym in re.findall(r"\bEventScr_[A-Za-z0-9_]+\b", entry_body):
                entry_macros.update(_collect_event_macros(ev_sym))
            if not entry_macros:
                continue
            subj_pid = _resolve_grado_char_portrait_id(pid_match.group(1), speakers)
            if subj_pid is None:
                raise GradoNarrativeError(
                    f"{bq_path}: cannot resolve DefeatTalkEnt character {pid_match.group(1)!r} to speaker portrait_id"
                )
            if subj_pid not in banim_enemy_pids:
                for mac in entry_macros:
                    defeat_ally_subjects.setdefault(mac, set()).add(subj_pid)

    return (
        frozenset(macros),
        {mac: frozenset(pids) for mac, pids in defeat_ally_subjects.items()},
    )


def _check_payload_controls(
    text: str,
    *,
    seg_id: str,
    locale: str,
    renderer: str,
    kind: str = "",
    continuations: int,
    declared_pids: frozenset[int],
    valid_fid_map: Mapping[str, int],
    valid_portrait_ids: frozenset[int],
    definitions: Mapping[str, tuple[int, ...]],
    is_battle_talk: bool = False,
    max_width_px: int | None = None,
    system_ascii_metrics: Mapping[int, tuple[int, int]] | None = None,
    system_cjk_metrics: Mapping[str, Mapping[int, tuple[int, int]]] | None = None,
    talk_ascii_metrics: Mapping[int, tuple[int, int]] | None = None,
    talk_cjk_metrics: Mapping[str, Mapping[int, tuple[int, int]]] | None = None,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise GradoNarrativeError(f"{locale}:{seg_id}: payload must be a non-empty string")
    if "\n" in text or "\r" in text:
        raise GradoNarrativeError(
            f"{locale}:{seg_id}: physical newlines are forbidden; use [NL] or [NL2]"
        )
    if "//" in text or "/*" in text or "*/" in text:
        raise GradoNarrativeError(
            f"{locale}:{seg_id}: C comment markers are forbidden in catalog strings"
        )
    if not text.endswith("[X]"):
        raise GradoNarrativeError(f"{locale}:{seg_id}: payload must end with [X]")

    # Reject placeholder / machine-translation markers and copied vanilla FE8U story.
    for pat in FORBIDDEN_PLACEHOLDER_PATTERNS:
        if pat.search(text):
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: forbidden placeholder/MT marker matched ({pat.pattern})"
            )
    for snippet in VANILLA_FE8U_STORY_SNIPPETS:
        if snippet in text:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: copied base-game FE8U story text is forbidden"
            )

    # Reject editorial markdown tags left unconverted.
    if re.search(r"<(?:换行|分页|停顿)>|\[肖像:", text):
        raise GradoNarrativeError(
            f"{locale}:{seg_id}: unconverted editorial tag found; use real FE8 control syntax"
        )

    # Enforce strict balanced bracket syntax, symbolic [LoadFace][FID_*] pairing,
    # and no bare [FID_*] tokens or raw [LoadFace] literal bytes.
    pos = 0
    expect_fid_at: int | None = None
    while pos < len(text):
        ch = text[pos]
        if ch == "]":
            raise GradoNarrativeError(f"{locale}:{seg_id}: stray closing bracket ']' at offset {pos}")
        if ch != "[":
            if expect_fid_at is not None:
                raise GradoNarrativeError(
                    f"{locale}:{seg_id}: [LoadFace] must be immediately followed by [FID_*] operand"
                )
            if locale == "en" and ord(ch) >= 0x80:
                raise GradoNarrativeError(
                    f"{locale}:{seg_id}: non-ASCII character U+{ord(ch):04X} is forbidden in English catalog"
                )
            pos += 1
            continue
        close = text.find("]", pos + 1)
        if close < 0:
            raise GradoNarrativeError(f"{locale}:{seg_id}: unclosed control bracket '[' at offset {pos}")
        tok = text[pos + 1 : close]
        if "[" in tok or not tok:
            raise GradoNarrativeError(f"{locale}:{seg_id}: malformed control token [{tok}]")
        if expect_fid_at is not None:
            if tok not in valid_fid_map:
                raise GradoNarrativeError(
                    f"{locale}:{seg_id}: unknown portrait operand [{tok}] after [LoadFace]"
                )
            expect_fid_at = None
        else:
            if tok in valid_fid_map:
                raise GradoNarrativeError(
                    f"{locale}:{seg_id}: bare portrait operand [{tok}] without preceding [LoadFace]"
                )
            if tok not in definitions:
                raise GradoNarrativeError(
                    f"{locale}:{seg_id}: unsupported FE8 control token [{tok}]"
                )
            if tok == "LoadFace":
                expect_fid_at = close + 1
        pos = close + 1
    if expect_fid_at is not None:
        raise GradoNarrativeError(
            f"{locale}:{seg_id}: trailing [LoadFace] missing [FID_*] operand"
        )

    # Encode and tokenize ALL locales through the real FE8 control-stream tokenizer.
    # Use native textprocess.py byte encoding for `en` (so tokens like [TAB] emit 0x81 0x40
    # matching tokenize_payload(..., native_english=True)) and UTF-8 normalization for CJK.
    try:
        if locale == "en":
            encoded = _encode_preprocessed_native_english_text(
                _strip_comments(text, source_name=f"grado:{locale}:{seg_id}"),
                definitions,
                source_name=f"grado:{locale}:{seg_id}",
            )
        else:
            encoded = encode_english_source_text(
                text,
                definitions,
                source_name=f"grado:{locale}:{seg_id}",
            )
        if encoded[:-1].find(b"\x00") != -1:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: embedded [X]/NUL terminator before end of payload"
            )
        tokens = tokenize_payload(
            encoded,
            source_name=f"grado:{locale}:{seg_id}",
            native_english=(locale == "en"),
            strict_opcodes=True,
        )
    except GradoNarrativeError:
        raise
    except Exception as error:
        raise GradoNarrativeError(f"{locale}:{seg_id}: {error}") from error

    face_operands: list[int] = []
    face_slot_loads: list[tuple[int, int]] = []
    semantic_controls: list[tuple[str, int]] = []
    max_face_slots = (
        _MAX_BANIM_PHYSICAL_FACE_SLOTS if is_battle_talk else _MAX_PHYSICAL_FACE_SLOTS
    )
    allowed_subs = _RENDERER_ALLOWED_SUBSTITUTIONS[renderer]
    active_slot: int | None = None
    loaded_slots: set[int] = set()
    break_count = 0
    mouth_toggles = 0
    page_breaks = 0
    nl_count = 0
    rendered_units = 0
    def _check_talk_active_face() -> None:
        if renderer == "talk_dialogue_240" and (
            (declared_pids and (active_slot is None or active_slot not in loaded_slots))
            or (active_slot is not None and active_slot not in loaded_slots)
        ):
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: talk_dialogue_240 rendered output requires an active loaded face"
            )

    for token in tokens:
        if token.kind == "scalar" and token.scalar is not None:
            if token.scalar != LEGACY_SJIS_SPACE_SCALAR and not chr(token.scalar).isspace():
                _check_talk_active_face()
                rendered_units += 1
        elif token.kind == "control" and token.control is not None:
            ctrl = token.control
            if kind == "ui_desc" and ctrl not in (0x00, 0x01):
                raise GradoNarrativeError(
                    f"{locale}:{seg_id}: single-byte control 0x{ctrl:02X} is unsupported in HelpBox character description"
                )
            if ctrl == 0x01:
                nl_count += 1
            if ctrl not in _RENDERER_ALLOWED_SINGLE_BYTE_CONTROLS[renderer]:
                raise GradoNarrativeError(
                    f"{locale}:{seg_id}: single-byte control 0x{ctrl:02X} is unsupported by renderer {renderer!r}"
                )
            if is_battle_talk and ctrl in _BANIM_DISALLOWED_SINGLE_BYTE_CONTROLS:
                raise GradoNarrativeError(
                    f"{locale}:{seg_id}: single-byte control 0x{ctrl:02X} is unsupported in battle/defeat dialogue "
                    "(fixed 20x6 PutTalkBubble)"
                )
            if 0x08 <= ctrl <= 0x0F:  # [OpenFarLeft]..[OpenFarFarRight]
                if renderer != "talk_dialogue_240":
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: face slot control 0x{ctrl:02X} is unsupported by renderer {renderer!r}"
                    )
                active_slot = ctrl - 0x08
                semantic_controls.append(("ctrl", ctrl))
            elif ctrl == 0x10 and token.argument is not None:
                if renderer != "talk_dialogue_240":
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: [LoadFace] is unsupported by renderer {renderer!r}"
                    )
                if active_slot is None:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: [LoadFace] requires an active face slot ([Open*])"
                    )
                arg = token.argument
                pid = 0xFFFF if arg == 0xFFFF else (arg - 0x0100 if arg >= 0x0100 else -1)
                if pid < 0 or (pid != 0xFFFF and pid not in valid_portrait_ids):
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: portrait operand 0x{arg:04X} missing from portrait_registry.json"
                    )
                if pid not in declared_pids:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: portrait ID 0x{pid:04X} is not bound by segment speakers"
                    )
                if active_slot not in loaded_slots and len(loaded_slots) >= max_face_slots:
                    if is_battle_talk:
                        raise GradoNarrativeError(
                            f"{locale}:{seg_id}: [LoadFace] into slot {active_slot} exceeds "
                            f"{_MAX_BANIM_PHYSICAL_FACE_SLOTS} physical FightEvent face slot in "
                            "battle/defeat dialogue (src/scene.c:FaceConfig_FightEvent; use "
                            "[ClearFace] before switching speakers)"
                        )
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: [LoadFace] into slot {active_slot} exceeds "
                        f"{_MAX_PHYSICAL_FACE_SLOTS} physical face slots (include/face.h:4)"
                    )
                loaded_slots.add(active_slot)
                face_operands.append(pid)
                face_slot_loads.append((active_slot, pid))
                semantic_controls.append(("face", pid))
            elif ctrl == 0x11:  # [ClearFace]
                if renderer != "talk_dialogue_240":
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: [ClearFace] is unsupported by renderer {renderer!r}"
                    )
                if active_slot is None or active_slot not in loaded_slots:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: [ClearFace] requires a loaded face in the active slot"
                    )
                loaded_slots.discard(active_slot)
                semantic_controls.append(("ctrl", ctrl))
            elif ctrl == 0x16:  # [ToggleMouthMove]
                mouth_toggles += 1
                semantic_controls.append(("ctrl", ctrl))
            elif ctrl == 0x03:  # [A]
                page_breaks += 1
            elif ctrl not in _LOCALE_LAYOUT_CONTROLS:
                semantic_controls.append(("ctrl", ctrl))
        elif token.kind == "extended" and token.scalar is not None:
            ext = token.scalar
            if kind == "ui_desc":
                raise GradoNarrativeError(
                    f"{locale}:{seg_id}: extended control 0x80 0x{ext:02X} is unsupported in HelpBox character description"
                )
            if ext in _FACE_MOVE_EXTENDED_CONTROLS:
                if renderer != "talk_dialogue_240":
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: face move control 0x80 0x{ext:02X} is unsupported by renderer {renderer!r}"
                    )
                if is_battle_talk:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: face move control 0x80 0x{ext:02X} is unsupported in battle/defeat dialogue "
                        "(MoveTalkFace does not update banim combatant side/flip)"
                    )
                if active_slot is None or active_slot not in loaded_slots:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: face move control 0x80 0x{ext:02X} requires a loaded face in the active slot"
                    )
                dst_slot = ext - 0x0A
                # MoveTalkFace swaps faces when dst_slot is occupied (src/scene.c:1337-1346),
                # so source occupancy is cleared only when moving into an empty slot.
                if dst_slot not in loaded_slots:
                    loaded_slots.discard(active_slot)
                    loaded_slots.add(dst_slot)
                active_slot = dst_slot
            elif ext in _FACE_EYE_BLINK_EXTENDED_CONTROLS:
                if renderer != "talk_dialogue_240":
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: eye/blink control 0x80 0x{ext:02X} is unsupported by renderer {renderer!r}"
                    )
                if active_slot is None or active_slot not in loaded_slots:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: eye/blink control 0x80 0x{ext:02X} requires a loaded face in the active slot"
                    )
            elif ext not in _RENDERER_ALLOWED_EXTENDED_CONTROLS[renderer]:
                raise GradoNarrativeError(
                    f"{locale}:{seg_id}: extended control 0x80 0x{ext:02X} is unsupported by renderer {renderer!r}"
                )
            else:
                if ext == 0x04:
                    break_count += 1
                elif ext in _SUBSTITUTION_EXTENDED_CONTROLS:
                    if ext not in allowed_subs:
                        raise GradoNarrativeError(
                            f"{locale}:{seg_id}: substitution 0x80 0x{ext:02X} is unsupported by renderer {renderer!r}"
                        )
                    _check_talk_active_face()
                    rendered_units += 1
            semantic_controls.append(("ext", ext))

    if renderer == "talk_dialogue_240" and active_slot is not None and active_slot not in loaded_slots:
        raise GradoNarrativeError(
            f"{locale}:{seg_id}: talk_dialogue_240 cannot leave an unloaded face slot selected"
        )

    if kind == "ui_desc" and nl_count > 2:
        raise GradoNarrativeError(
            f"{locale}:{seg_id}: HelpBox character description has {nl_count + 1} lines (max 3)"
        )
    if rendered_units == 0:
        raise GradoNarrativeError(
            f"{locale}:{seg_id}: active translation has no rendered content (empty payloads are reserved for required slots and retired tombstones)"
        )
    if mouth_toggles % 2 != 0:
        raise GradoNarrativeError(
            f"{locale}:{seg_id}: unbalanced [ToggleMouthMove] count ({mouth_toggles})"
        )
    if break_count != continuations:
        raise GradoNarrativeError(
            f"{locale}:{seg_id}: [BreakTalk] count {break_count} != declared continuations {continuations}"
        )

    requires_terminal_a = _requires_terminal_a_wait(renderer, kind, seg_id)
    if requires_terminal_a:
        # Walk backwards from before the final [X] terminator, skipping only
        # non-rendered closing visual controls, and require [A] (0x03) so
        # TalkInterpret / BoxDialogueInterpreter_Main always waits for input
        # even when text speed is set to instant.
        idx_back = len(tokens) - 1
        while idx_back >= 0 and (
            tokens[idx_back].kind == "end"
            or (tokens[idx_back].kind == "control" and tokens[idx_back].control == 0x00)
        ):
            idx_back -= 1
        while idx_back >= 0:
            tok_back = tokens[idx_back]
            if tok_back.kind == "control" and tok_back.control in _TRAILING_POST_A_SINGLE_CONTROLS:
                idx_back -= 1
                continue
            if tok_back.kind == "extended" and tok_back.scalar in _TRAILING_POST_A_EXTENDED_CONTROLS:
                idx_back -= 1
                continue
            break
        has_terminal_a = (
            idx_back >= 0
            and tokens[idx_back].kind == "control"
            and tokens[idx_back].control in (0x03, 0x18, 0x19)
        )
        if not has_terminal_a:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: {renderer} ({kind}) payload must end with [A] wait before [X] "
                "so textboxes wait for user input at fast text speed"
            )

    width_px: int | None = None
    ink_end_px: int | None = None
    if max_width_px is not None:
        if system_ascii_metrics is None or system_cjk_metrics is None:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: system font metrics unavailable for {max_width_px}px width check"
            )
        width_px, ink_end_px = _measure_system_tokens_layout_px(
            tokens,
            locale=locale,
            seg_id=seg_id,
            ascii_metrics=system_ascii_metrics,
            cjk_metrics=system_cjk_metrics,
            center_box_px=max_width_px if renderer == "goal_window_64" else None,
        )
        if width_px > max_width_px:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: rendered system-font width {width_px}px exceeds "
                f"{max_width_px}px limit for {renderer!r}"
            )
        if ink_end_px > max_width_px:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: rendered system-font glyph bitmap reaches x={ink_end_px - 1} "
                f"(extent {ink_end_px}px, advance {width_px}px), exceeding {max_width_px}px limit for {renderer!r}"
            )

    if is_battle_talk:
        if talk_ascii_metrics is None or talk_cjk_metrics is None:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: talk font metrics unavailable for {_BANIM_TALK_BUBBLE_MAX_WIDTH_PX}px banim bubble width check"
            )
        bt_width_px, bt_ink_end_px = _measure_talk_tokens_layout_px(
            tokens,
            locale=locale,
            seg_id=seg_id,
            ascii_metrics=talk_ascii_metrics,
            cjk_metrics=talk_cjk_metrics,
        )
        if bt_width_px > _BANIM_TALK_BUBBLE_MAX_WIDTH_PX:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: rendered banim talk-font width {bt_width_px}px exceeds "
                f"{_BANIM_TALK_BUBBLE_MAX_WIDTH_PX}px inner speech-bubble Win0 limit "
                "(src/scene.c:PutTalkBubble width=20 -> 18*8=144px)"
            )
        if bt_ink_end_px > _BANIM_TALK_BUBBLE_MAX_WIDTH_PX:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: rendered banim talk-font glyph bitmap reaches x={bt_ink_end_px - 1} "
                f"(extent {bt_ink_end_px}px, advance {bt_width_px}px), exceeding "
                f"{_BANIM_TALK_BUBBLE_MAX_WIDTH_PX}px inner speech-bubble Win0 limit"
            )
    elif renderer == "talk_dialogue_240":
        if talk_ascii_metrics is None or talk_cjk_metrics is None:
            raise GradoNarrativeError(
                f"{locale}:{seg_id}: talk font metrics unavailable for {_MAP_TALK_BUBBLE_MAX_WIDTH_PX}px map bubble width check"
            )
        # Exact runtime state machine mirroring src/scene.c::StartTalkExt,
        # TalkPrepNextChar, TalkInterpret (0x12..0x14), and GetStrTalkLenUtf8:
        # tracks (active_face, speaking_face, active_width, speaking_width,
        # line_cursor_px) so:
        # - Every bubble opening checks measured width <= 208px (28 tiles).
        # - 0x12..0x14 recalculates active_width using TalkHasCorrectBubble();
        #   if speaking_face == active_face and speaking_width == active_width
        #   the bubble is retained (preserving line_cursor_px so appended text
        #   cannot overflow (speaking_width - 2) * 8), whereas a speaker switch
        #   or width change reopens cleanly without combining separate speakers.
        loc_cjk = talk_cjk_metrics.get(locale, {})
        gold_widths, tact_widths = _compute_talk_substitution_widths(
            locale=locale,
            ascii_metrics=talk_ascii_metrics,
            loc_cjk=loc_cjk,
        )
        (yes_lbl, no_lbl), (buy_lbl, sell_lbl) = _load_talk_choice_labels(repo_root, locale)
        yes_no_pair_w = (
            _measure_plain_talk_label_px(
                yes_lbl, locale=locale, seg_id=seg_id, ascii_metrics=talk_ascii_metrics, loc_cjk=loc_cjk
            ),
            _measure_plain_talk_label_px(
                no_lbl, locale=locale, seg_id=seg_id, ascii_metrics=talk_ascii_metrics, loc_cjk=loc_cjk
            ),
        )
        buy_sell_pair_w = (
            _measure_plain_talk_label_px(
                buy_lbl, locale=locale, seg_id=seg_id, ascii_metrics=talk_ascii_metrics, loc_cjk=loc_cjk
            ),
            _measure_plain_talk_label_px(
                sell_lbl, locale=locale, seg_id=seg_id, ascii_metrics=talk_ascii_metrics, loc_cjk=loc_cjk
            ),
        )
        yes_no_req_w = max(128, _talk_choice_required_width(*yes_no_pair_w))
        buy_sell_req_w = max(128, _talk_choice_required_width(*buy_sell_pair_w))

        def _px_to_tiles(px: int) -> int:
            return max(3, 2 + (px + 7) // 8)

        def _verify_talk_runtime(gold_px: int, tact_px: int) -> None:
            def _get_str_talk_len_utf8(
                start_idx: int,
                init_active: int | None,
                init_speaking: int | None,
                init_open: bool = False,
            ) -> int:
                speak_face = init_speaking
                active_face = init_active
                is_open = init_open
                cur_len = 0
                max_len = 24
                for t in tokens[start_idx:]:
                    if t.kind == "end":
                        return max(max_len, cur_len)
                    if t.kind == "control" and t.control is not None:
                        c = t.control
                        if c == 0x15:  # CHFE_L_CloseSpeechSlow
                            return max(max_len, cur_len)
                        if c in (0x01, 0x02):  # CHFE_L_NL, CHFE_L_2NL
                            if cur_len > max_len:
                                max_len = cur_len
                            cur_len = 0
                        elif c == 0x03:  # CHFE_L_A
                            cur_len += 12
                        elif 0x08 <= c <= 0x0F:  # CHFE_L_OpenFarLeft..OpenFarFarRight
                            active_face = c - 0x08
                        elif c == 0x11:  # CHFE_L_ClearFace
                            if active_face == speak_face:
                                return max(max_len, cur_len)
                        elif c in (0x12, 0x13, 0x14):  # NormalPrint/FastPrint/CloseSpeechFast
                            if not is_open:
                                return max(max_len, cur_len)
                        elif c in (0x18, 0x19):  # Yes/No
                            cur_len += yes_no_req_w
                        elif c in (0x1A, 0x1B):  # BuySell/ShopContinue
                            cur_len += buy_sell_req_w
                        continue
                    if t.kind == "extended" and t.scalar is not None:
                        ext = t.scalar
                        if 0x0A <= ext <= 0x11:  # MoveFarLeft..MoveFarFarRight
                            active_face = ext - 0x0A
                        elif ext == 0x05:  # [G]
                            # src/scene.c::GetStrTalkLenUtf8 recurses into GetStrTalkLenUtf8(buf, ...)
                            # whose initial maxLineLen is 24px (measurement only; runtime cursor advances gold_px).
                            cur_len += max(24, gold_px)
                        elif ext == 0x20:  # [Tact]
                            cur_len += tact_px
                        continue
                    if t.kind == "scalar" and t.scalar is not None and t.scalar >= 0x20:
                        if active_face != speak_face and active_face is not None:
                            if not is_open:
                                is_open = True
                                speak_face = active_face
                            else:
                                return max(max_len, cur_len)
                        if t.scalar == LEGACY_SJIS_SPACE_SCALAR and locale == "en":
                            # src/scene.c::GetStrTalkLenUtf8 advances past 0x81 0x40 via TextUtf8_Next
                            # while GetCharTextLenASCII measures only byte 0x81 (fallback '?' = 7px).
                            fb = talk_ascii_metrics.get(0x3F)
                            m81 = talk_ascii_metrics.get(0x81, fb)
                            if m81 is None:
                                raise GradoNarrativeError(
                                    f"{locale}:{seg_id}: missing ASCII talk glyph for legacy space"
                                )
                            w = m81[0]
                        else:
                            w, _ = _talk_scalar_advance_and_ink(
                                t.scalar,
                                locale=locale,
                                seg_id=seg_id,
                                ascii_metrics=talk_ascii_metrics,
                                loc_cjk=loc_cjk,
                            )
                        cur_len += w
                return max(max_len, cur_len)

            init_px = _get_str_talk_len_utf8(0, None, None, init_open=False)
            max_px = init_px
            rt_active: int | None = None
            rt_speaking: int | None = None
            rt_active_w = min(28, _px_to_tiles(init_px))
            rt_speaking_w = 0
            line_active = 0
            put_lines = 0
            line_cursor_px = 0

            def _has_correct_bubble() -> bool:
                return (
                    rt_speaking is not None
                    and rt_speaking == rt_active
                    and rt_speaking_w == rt_active_w
                )

            def _prep_rendered_token(tok_idx: int) -> None:
                nonlocal max_px, rt_speaking, rt_active_w, rt_speaking_w
                nonlocal line_active, put_lines, line_cursor_px
                if not _has_correct_bubble() and rt_active is not None:
                    px = _get_str_talk_len_utf8(tok_idx, rt_active, rt_speaking, init_open=False)
                    if px > max_px:
                        max_px = px
                    rt_active_w = min(28, _px_to_tiles(px))
                    rt_speaking = rt_active
                    rt_speaking_w = rt_active_w
                    line_active = 0
                    put_lines = 0
                    line_cursor_px = 0
                if line_active >= 2:  # src/scene.c:920 TalkShiftClear (2-line map Talk bubble)
                    line_active = 1
                    line_cursor_px = 0
                put_lines = 1

            def _check_retained_cursor(advance_px: int, *, temporary_px: int = 0) -> None:
                nonlocal line_cursor_px
                line_cursor_px += advance_px
                effective_w = (
                    rt_speaking_w
                    if (rt_speaking is not None and rt_speaking_w > 2)
                    else min(28, rt_active_w)
                )
                if effective_w > 2:
                    inner_limit_px = (effective_w - 2) * 8
                    if line_cursor_px + temporary_px > inner_limit_px:
                        raise GradoNarrativeError(
                            f"{locale}:{seg_id}: map talk-bubble width {line_cursor_px + temporary_px}px exceeds "
                            f"{inner_limit_px}px retained bubble inner width "
                            f"(exceeds 208px / 28-tile PutTalkBubble / WIN0H safe limit)"
                        )

            for idx, tok in enumerate(tokens):
                if tok.kind == "control" and tok.control is not None:
                    c = tok.control
                    if c == 0x01:  # [NL] — src/scene.c:1135 advances only when putLines==1 or lineActive==1
                        if put_lines == 1 or line_active == 1:
                            line_active += 1
                            line_cursor_px = 0
                        put_lines = 0
                    elif c == 0x02:  # [NL2] — src/scene.c:2352 ClearTalkText resets lineActive/putLines/cursor
                        line_active = 0
                        put_lines = 0
                        line_cursor_px = 0
                    elif c == 0x03:  # [A]
                        _check_retained_cursor(0, temporary_px=12)
                    elif 0x08 <= c <= 0x0F:
                        rt_active = c - 0x08
                    elif c == 0x15 or (c == 0x11 and _has_correct_bubble()):
                        # src/scene.c:1238: CHFE_L_ClearFace clears the bubble only when
                        # TalkHasCorrectBubble() is true (matching both slot and width).
                        rt_speaking = None
                        rt_speaking_w = 0
                        line_active = 0
                        put_lines = 0
                        line_cursor_px = 0
                    elif c in (0x12, 0x13, 0x14):  # NormalPrint/FastPrint/CloseSpeechFast
                        is_open_here = _has_correct_bubble()
                        px = _get_str_talk_len_utf8(idx + 1, rt_active, rt_speaking, init_open=is_open_here)
                        if px > max_px:
                            max_px = px
                        rt_active_w = min(28, _px_to_tiles(px))
                    elif c in (0x18, 0x19, 0x1A, 0x1B):
                        # src/scene.c:1294-1354 & StartTalkChoice: choice controls draw directly
                        # into the currently open bubble without calling TalkPrepNextChar.
                        first_w, second_w = yes_no_pair_w if c in (0x18, 0x19) else buy_sell_pair_w
                        if rt_speaking is None or rt_speaking_w <= 2 or line_active >= 2:
                            raise GradoNarrativeError(
                                f"{locale}:{seg_id}: map talk-bubble width choice control without valid open line "
                                f"(exceeds 208px / 28-tile PutTalkBubble / WIN0H safe limit)"
                            )
                        bubble_inner = (rt_speaking_w - 2) * 8
                        layout_limit = bubble_inner
                        if rt_active_w > 2:
                            layout_limit = min(layout_limit, (rt_active_w - 2) * 8)
                        choice_right = _talk_choice_label_layout_right(
                            layout_limit, line_cursor_px, first_w, second_w
                        )
                        if choice_right > layout_limit:
                            raise GradoNarrativeError(
                                f"{locale}:{seg_id}: map talk-bubble width {choice_right}px choice labels exceeds "
                                f"{layout_limit}px open bubble inner width "
                                f"(exceeds 208px / 28-tile PutTalkBubble / WIN0H safe limit)"
                            )
                        line_cursor_px = choice_right
                elif tok.kind == "extended" and tok.scalar is not None:
                    ext = tok.scalar
                    if 0x0A <= ext <= 0x11:
                        rt_active = ext - 0x0A
                    elif ext == 0x05:  # [G]
                        _prep_rendered_token(idx)
                        _check_retained_cursor(gold_px)
                    elif ext == 0x20:  # [Tact]
                        if tact_px > 0:
                            _prep_rendered_token(idx)
                            _check_retained_cursor(tact_px)
                elif tok.kind == "scalar" and tok.scalar is not None and tok.scalar >= 0x20:
                    _prep_rendered_token(idx)
                    w, _ = _talk_scalar_advance_and_ink(
                        tok.scalar,
                        locale=locale,
                        seg_id=seg_id,
                        ascii_metrics=talk_ascii_metrics,
                        loc_cjk=loc_cjk,
                    )
                    _check_retained_cursor(w)
            bubble_tiles = 2 + (max_px + 7) // 8
            if max_px > _MAP_TALK_BUBBLE_MAX_WIDTH_PX or bubble_tiles > 28:
                raise GradoNarrativeError(
                    f"{locale}:{seg_id}: map talk-bubble width {max_px}px ({bubble_tiles} tiles) exceeds "
                    f"{_MAP_TALK_BUBBLE_MAX_WIDTH_PX}px (28-tile PutTalkBubble / WIN0H safe limit)"
                )

        has_recalc_or_choice = any(
            t.kind == "control" and t.control in (0x12, 0x13, 0x14, 0x18, 0x19, 0x1A, 0x1B)
            for t in tokens
        )
        if has_recalc_or_choice:
            # When 0x12..0x14 or choice controls (0x18..0x1B) are present, bubble retention
            # and choice-label fit depend on attainable runtime widths (not maximum only), so
            # evaluate every correlated (gold_px, tact_px) pair.
            has_gold = any(t.kind == "extended" and t.scalar == 0x05 for t in tokens)
            has_tact = any(t.kind == "extended" and t.scalar == 0x20 for t in tokens)
            gold_candidates = gold_widths if has_gold else (gold_widths[-1],)
            tact_candidates = tact_widths if has_tact else (tact_widths[-1],)
            for gold_px in gold_candidates:
                for tact_px in tact_candidates:
                    _verify_talk_runtime(gold_px, tact_px)
        else:
            _verify_talk_runtime(gold_widths[-1], tact_widths[-1])

    return {
        "face_operands": tuple(face_operands),
        "face_slot_loads": tuple(face_slot_loads),
        "semantic_controls": tuple(semantic_controls),
        "break_count": break_count,
        "page_breaks": page_breaks,
        "width_px": width_px,
        "ink_end_px": ink_end_px,
    }


def validate_grado_bindings(
    text_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Validate Grado's typed bindings and all three locale catalogs end-to-end."""
    bindings_path = text_dir / "bindings.json"
    bindings = _load_json(bindings_path)
    if not isinstance(bindings, dict):
        raise GradoNarrativeError(f"{bindings_path}: root must be an object")
    if bindings.get("schema_version") != 1 or bindings.get("kind") != "grado-typed-narrative-bindings":
        raise GradoNarrativeError(f"{bindings_path}: unsupported schema_version or kind")

    # 1. Required retained slots (always includes 0x0000 / MSG_000).
    req_slots = bindings.get("required_slots")
    if not isinstance(req_slots, dict) or "0x0000" not in req_slots:
        raise GradoNarrativeError(f"{bindings_path}: required_slots must retain 0x0000")
    required_slot_ids: dict[int, str] = {}
    for raw_slot_id, slot_meta in req_slots.items():
        if not isinstance(raw_slot_id, str) or not _HEX_MSG_ID_RE.fullmatch(raw_slot_id):
            raise GradoNarrativeError(f"{bindings_path}: invalid required_slots key {raw_slot_id!r}")
        if not isinstance(slot_meta, dict) or slot_meta.get("retained") is not True:
            raise GradoNarrativeError(f"{bindings_path}: required_slots[{raw_slot_id!r}] must set retained=true")
        macro = slot_meta.get("macro")
        if not isinstance(macro, str) or not re.fullmatch(r"[A-Z0-9_]+", macro):
            raise GradoNarrativeError(f"{bindings_path}: required_slots[{raw_slot_id!r}] has invalid macro {macro!r}")
        required_slot_ids[int(raw_slot_id, 16)] = macro
    if required_slot_ids.get(0) != "MSG_000":
        raise GradoNarrativeError(f"{bindings_path}: required_slots['0x0000'] must retain MSG_000")

    # 2. Namespaces & retired identities.
    namespaces = bindings.get("reserved_namespaces")
    required_ns = ("scene", "choice", "ui", "support", "ending")
    if not isinstance(namespaces, dict) or not set(required_ns).issubset(namespaces):
        raise GradoNarrativeError(
            f"{bindings_path}: reserved_namespaces must declare {', '.join(required_ns)}"
        )
    allowed_prefixes_list: list[str] = []
    for ns_name, ns_meta in namespaces.items():
        if not isinstance(ns_meta, dict) or not isinstance(ns_meta.get("prefix"), str) or not ns_meta["prefix"]:
            raise GradoNarrativeError(
                f"{bindings_path}: reserved_namespaces[{ns_name!r}] must declare a non-empty string prefix"
            )
        allowed_prefixes_list.append(ns_meta["prefix"])
    allowed_prefixes = tuple(allowed_prefixes_list)

    raw_retired = bindings.get("retired_identities", [])
    if not isinstance(raw_retired, list):
        raise GradoNarrativeError(f"{bindings_path}: retired_identities must be a list")
    retired_seg_ids: set[str] = set()
    retired_msg_ids: dict[int, str] = {}
    for idx, rec in enumerate(raw_retired):
        if not isinstance(rec, dict):
            raise GradoNarrativeError(f"{bindings_path}: retired_identities[{idx}] must be an object")
        r_seg = rec.get("segment_id")
        r_mid = rec.get("msg_id")
        if not isinstance(r_seg, str) or not r_seg:
            raise GradoNarrativeError(f"{bindings_path}: retired_identities[{idx}] missing valid segment_id")
        if not isinstance(r_mid, str) or not _HEX_MSG_ID_RE.fullmatch(r_mid):
            raise GradoNarrativeError(
                f"{bindings_path}: retired_identities[{idx}] msg_id must be 4-digit hex (got {r_mid!r})"
            )
        mid_int = int(r_mid, 16)
        if mid_int in required_slot_ids:
            raise GradoNarrativeError(
                f"{bindings_path}: retired_identities[{idx}] cannot retire required slot 0x{mid_int:04X}"
            )
        if r_seg in retired_seg_ids or mid_int in retired_msg_ids:
            raise GradoNarrativeError(
                f"{bindings_path}: duplicate retired identity {r_seg!r} / 0x{mid_int:04X}"
            )
        retired_seg_ids.add(r_seg)
        retired_msg_ids[mid_int] = r_seg

    # 3. Speaker / portrait registry bindings.
    valid_portrait_ids = load_valid_portrait_ids(repo_root)
    definitions_path = _resolve_definitions_path(text_dir, repo_root)
    valid_fid_map = _load_portrait_fid_map(repo_root, definitions_path)
    speakers = bindings.get("speakers")
    if not isinstance(speakers, dict) or not speakers:
        raise GradoNarrativeError(f"{bindings_path}: speakers must be a non-empty object")
    for sp_id, sp_meta in speakers.items():
        if not isinstance(sp_meta, dict):
            raise GradoNarrativeError(f"{bindings_path}: speaker {sp_id!r} must be an object")
        status = sp_meta.get("portrait_status")
        if status not in ALLOWED_PORTRAIT_STATUSES:
            raise GradoNarrativeError(f"{bindings_path}: speaker {sp_id!r} has invalid portrait_status {status!r}")
        fid_tok = sp_meta.get("fid_token")
        pid = sp_meta.get("portrait_id")
        if status in PORTRAIT_REQUIRED_STATUSES:
            if not isinstance(fid_tok, str) or fid_tok not in valid_fid_map:
                raise GradoNarrativeError(
                    f"{bindings_path}: speaker {sp_id!r} ({status}) requires a valid fid_token, got {fid_tok!r}"
                )
            if not _is_strict_int(pid) or valid_fid_map[fid_tok] != pid:
                raise GradoNarrativeError(
                    f"{bindings_path}: speaker {sp_id!r} portrait_id {pid!r} != registry {valid_fid_map[fid_tok]!r}"
                )
            if pid != 0xFFFF and pid not in valid_portrait_ids:
                raise GradoNarrativeError(
                    f"{bindings_path}: speaker {sp_id!r} portrait_id 0x{pid:04X} not in portrait_registry.json"
                )
            if (
                sp_id.startswith("BOSS-")
                or sp_id in _BANIM_ENEMY_SPEAKER_IDS
                or sp_id == "NPC-CH01-RESIDUE"
            ) and fid_tok in {"FID_Soldier1", "FID_FreliaKnight"}:
                raise GradoNarrativeError(
                    f"{bindings_path}: hostile/remnant Grado speaker {sp_id!r} must not use blue allied portrait "
                    f"{fid_tok!r}; use red Grado soldier FID_Soldier2 (0x6B) or an authored enemy portrait"
                )
        else:
            if fid_tok is not None or pid is not None:
                raise GradoNarrativeError(
                    f"{bindings_path}: speaker {sp_id!r} ({status}) must set fid_token=null and portrait_id=null"
                )
    unit_ids = frozenset(sp for sp in speakers if sp not in META_SPEAKERS)

    # 4. State contract symbols from grado_campaign_state.def + grado_state.h,
    #    plus in-battle/defeat segment macros from providers/data_battlequotes.c.
    state_fields, state_field_chapters, state_aliases, state_recoveries = _load_grado_state_symbols(
        repo_root
    )
    banim_enemy_pids = frozenset(
        sp_meta["portrait_id"]
        for sp_id, sp_meta in speakers.items()
        if _is_strict_int(sp_meta.get("portrait_id"))
        and (sp_id.startswith("BOSS-") or sp_id in _BANIM_ENEMY_SPEAKER_IDS)
    )
    battle_talk_macros, defeat_ally_subject_pids = _load_grado_battle_talk_macros(
        repo_root,
        speakers=speakers,
        banim_enemy_pids=banim_enemy_pids,
    )
    definitions = load_english_definitions(definitions_path)
    system_ascii_metrics, system_cjk_metrics = _load_grado_system_font_metrics(repo_root)
    talk_ascii_metrics, talk_cjk_metrics = _load_grado_talk_font_metrics(repo_root)

    # 5. Load and validate headers of all 3 locale catalogs.
    catalogs: dict[str, dict[str, str]] = {}
    for locale in SUPPORTED_LOCALES:
        cat_path = text_dir / f"catalog.{locale}.json"
        cat_doc = _load_json(cat_path)
        if not isinstance(cat_doc, dict):
            raise GradoNarrativeError(f"{cat_path}: root must be an object")
        if cat_doc.get("schema_version") != 1 or cat_doc.get("kind") != "grado-narrative-locale-catalog":
            raise GradoNarrativeError(f"{cat_path}: invalid schema_version or kind")
        if cat_doc.get("locale") != locale:
            raise GradoNarrativeError(f"{cat_path}: catalog locale {cat_doc.get('locale')!r} != {locale!r}")
        if not isinstance(cat_doc.get("lqa_status"), str) or not cat_doc["lqa_status"]:
            raise GradoNarrativeError(f"{cat_path}: missing lqa_status")
        strings = cat_doc.get("strings")
        if not isinstance(strings, dict):
            raise GradoNarrativeError(f"{cat_path}: strings must be an object")
        seg_count_hdr = cat_doc.get("segment_count")
        if not _is_strict_int(seg_count_hdr) or seg_count_hdr != len(strings):
            raise GradoNarrativeError(
                f"{cat_path}: segment_count {seg_count_hdr!r} != actual string count {len(strings)}"
            )
        catalogs[locale] = strings

    # 6. Validate every active segment.
    raw_segments = bindings.get("segments")
    if not isinstance(raw_segments, list) or not raw_segments:
        raise GradoNarrativeError(f"{bindings_path}: segments must be a non-empty array")

    seen_seg_ids: set[str] = set()
    seen_macros: set[str] = set(required_slot_ids.values())
    seen_msg_ids: set[int] = set()
    segments_by_id: dict[str, dict[str, Any]] = {}
    page_counts: dict[str, dict[str, int]] = {loc: {} for loc in SUPPORTED_LOCALES}

    for idx, seg in enumerate(raw_segments):
        if not isinstance(seg, dict):
            raise GradoNarrativeError(f"{bindings_path}: segment[{idx}] must be an object")
        seg_id = seg.get("segment_id")
        if not isinstance(seg_id, str) or not seg_id:
            raise GradoNarrativeError(f"{bindings_path}: segment[{idx}] missing segment_id")
        if not seg_id.startswith(allowed_prefixes):
            raise GradoNarrativeError(
                f"{bindings_path}: segment {seg_id!r} does not use a reserved namespace prefix {allowed_prefixes}"
            )
        if seg_id in retired_seg_ids:
            raise GradoNarrativeError(f"{bindings_path}: retired segment_id {seg_id!r} cannot be reused")
        if seg_id in seen_seg_ids:
            raise GradoNarrativeError(f"{bindings_path}: duplicate segment_id {seg_id!r}")
        seen_seg_ids.add(seg_id)

        kind = seg.get("kind")
        if kind not in ALLOWED_KINDS:
            raise GradoNarrativeError(f"{seg_id}: invalid kind {kind!r}")
        renderer = seg.get("renderer")
        if renderer not in ALLOWED_RENDERERS:
            raise GradoNarrativeError(f"{seg_id}: invalid renderer {renderer!r}")
        ui_surface = seg.get("short_ui_surface")
        if ui_surface is not None:
            if ui_surface not in SHORT_UI_SURFACE_CONTRACT:
                raise GradoNarrativeError(f"{seg_id}: unknown short_ui_surface {ui_surface!r}")
            exp_kind, exp_renderer = SHORT_UI_SURFACE_CONTRACT[ui_surface]
            if kind != exp_kind or renderer != exp_renderer:
                raise GradoNarrativeError(
                    f"{seg_id}: short_ui_surface {ui_surface!r} requires "
                    f"kind={exp_kind!r}, renderer={exp_renderer!r} "
                    f"(got kind={kind!r}, renderer={renderer!r})"
                )
        elif seg_id.startswith("UI-"):
            raise GradoNarrativeError(f"{seg_id}: UI-* segment must declare short_ui_surface")
        macro = seg.get("macro")
        if not isinstance(macro, str) or not re.fullmatch(r"GRADO_MSG_[A-Z0-9_]+", macro):
            raise GradoNarrativeError(f"{seg_id}: invalid macro name {macro!r}")
        if macro in seen_macros:
            raise GradoNarrativeError(f"{seg_id}: duplicate macro {macro!r}")
        seen_macros.add(macro)

        msg_id_raw = seg.get("msg_id")
        if not isinstance(msg_id_raw, str) or not _HEX_MSG_ID_RE.fullmatch(msg_id_raw):
            raise GradoNarrativeError(f"{seg_id}: msg_id must be 4-digit hex (got {msg_id_raw!r})")
        msg_id = int(msg_id_raw, 16)
        if msg_id in required_slot_ids:
            raise GradoNarrativeError(f"{seg_id}: cannot claim retained required slot 0x{msg_id:04X}")
        if msg_id in retired_msg_ids:
            raise GradoNarrativeError(f"{seg_id}: retired msg_id 0x{msg_id:04X} cannot be reused")
        if msg_id in seen_msg_ids:
            raise GradoNarrativeError(f"{seg_id}: duplicate msg_id 0x{msg_id:04X}")
        seen_msg_ids.add(msg_id)

        continuations = seg.get("continuations")
        if not _is_strict_int(continuations) or continuations < 0:
            raise GradoNarrativeError(f"{seg_id}: continuations must be a non-negative integer")
        if continuations > 0 and renderer not in _CONTINUATION_CAPABLE_RENDERERS:
            raise GradoNarrativeError(
                f"{seg_id}: renderer {renderer!r} does not emit a continuation resume sequence "
                f"(continuations must be 0, got {continuations})"
            )

        seg_speakers = seg.get("speakers")
        if not isinstance(seg_speakers, list) or not seg_speakers:
            raise GradoNarrativeError(f"{seg_id}: speakers must be a non-empty list")
        declared_pids: set[int] = set()
        meta_speakers_in_seg: list[str] = []
        char_speakers_in_seg: list[str] = []
        for sp in seg_speakers:
            if sp not in speakers:
                raise GradoNarrativeError(f"{seg_id}: unknown speaker {sp!r}")
            if sp in META_SPEAKERS:
                meta_speakers_in_seg.append(sp)
            else:
                char_speakers_in_seg.append(sp)
            pid = speakers[sp].get("portrait_id")
            if _is_strict_int(pid):
                declared_pids.add(pid)
        if meta_speakers_in_seg and char_speakers_in_seg:
            raise GradoNarrativeError(
                f"{seg_id}: cannot mix speakerless {meta_speakers_in_seg} with portrait speakers "
                f"{char_speakers_in_seg} in one segment (use separate box_dialogue_192 segments)"
            )

        _validate_condition(
            seg.get("condition"),
            seg_id=seg_id,
            fields=state_fields,
            field_chapters=state_field_chapters,
            segment_chapter=seg.get("chapter"),
            aliases=state_aliases,
            recoveries=state_recoveries,
            unit_ids=unit_ids,
        )

        # Validate every locale catalog entry and assert cross-locale portrait & semantic-control parity.
        is_battle_talk = macro in battle_talk_macros
        ally_subjects = defeat_ally_subject_pids.get(macro, frozenset())
        per_locale_slot_loads: dict[str, tuple[tuple[int, int], ...]] = {}
        en_faces: tuple[int, ...] | None = None
        en_semantic: tuple[tuple[str, int], ...] | None = None
        surface_max_width_px = (
            SHORT_UI_SURFACE_MAX_WIDTH_PX.get(ui_surface)
            if isinstance(ui_surface, str)
            else None
        )
        for locale in SUPPORTED_LOCALES:
            if seg_id not in catalogs[locale]:
                raise GradoNarrativeError(f"catalog.{locale}.json: missing translation for {seg_id!r}")
            stats = _check_payload_controls(
                catalogs[locale][seg_id],
                seg_id=seg_id,
                locale=locale,
                renderer=renderer,
                kind=kind,
                continuations=continuations,
                declared_pids=frozenset(declared_pids),
                valid_fid_map=valid_fid_map,
                valid_portrait_ids=valid_portrait_ids,
                definitions=definitions,
                is_battle_talk=is_battle_talk,
                max_width_px=surface_max_width_px,
                system_ascii_metrics=system_ascii_metrics,
                system_cjk_metrics=system_cjk_metrics,
                talk_ascii_metrics=talk_ascii_metrics,
                talk_cjk_metrics=talk_cjk_metrics,
                repo_root=repo_root,
            )
            page_counts[locale][seg_id] = stats["page_breaks"]
            per_locale_slot_loads[locale] = stats["face_slot_loads"]
            if locale == "en":
                en_faces = stats["face_operands"]
                en_semantic = stats["semantic_controls"]
            else:
                if stats["face_operands"] != en_faces:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: portrait sequence {stats['face_operands']} != en {en_faces}"
                    )
                if stats["semantic_controls"] != en_semantic:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: semantic control sequence {stats['semantic_controls']} != en {en_semantic}"
                    )

        if is_battle_talk:
            for locale in SUPPORTED_LOCALES:
                loads = per_locale_slot_loads[locale]
                for slot, pid in loads:
                    if pid in banim_enemy_pids:
                        expected_slot = 1  # OpenMidLeft (EKR_POS_L)
                    elif ally_subjects:
                        expected_slot = 4 if pid in ally_subjects else 1
                    else:
                        expected_slot = 4  # OpenMidRight (EKR_POS_R)
                    if slot != expected_slot:
                        expected_name = "OpenMidLeft" if expected_slot == 1 else "OpenMidRight"
                        raise GradoNarrativeError(
                            f"{locale}:{seg_id}: battle/defeat portrait 0x{pid:04X} must use "
                            f"slot {expected_slot} ([{expected_name}]) to match banim combatant "
                            f"side, got slot {slot}"
                        )

        segments_by_id[seg_id] = seg

    # Enforce dense target_count coverage over required slots + active segments + in-range retired tombstones.
    target_count = bindings.get("target_count")
    if not _is_strict_int(target_count) or target_count <= 0:
        raise GradoNarrativeError(f"{bindings_path}: target_count must be a positive integer")
    in_range_retired = {mid for mid in retired_msg_ids if mid < target_count}
    occupied_ids = set(required_slot_ids) | seen_msg_ids | in_range_retired
    if occupied_ids != set(range(target_count)):
        raise GradoNarrativeError(
            f"{bindings_path}: required + active + in-range retired msg_id set must densely cover "
            f"0x0000..0x{target_count - 1:04X} (target_count={target_count!r})"
        )
    for locale in SUPPORTED_LOCALES:
        extra = sorted(set(catalogs[locale]) - seen_seg_ids)
        if extra:
            raise GradoNarrativeError(
                f"catalog.{locale}.json: unexpected or retired unreferenced segment keys: {extra[:5]}"
            )

    # Enforce exact 1:1 coverage of all UI-* segments in short_ui_resources with graphic_carrier=false.
    short_ui = bindings.get("short_ui_resources")
    if not isinstance(short_ui, list) or not short_ui:
        raise GradoNarrativeError(f"{bindings_path}: short_ui_resources must be a non-empty list")
    seen_ui_res: set[str] = set()
    for res in short_ui:
        if not isinstance(res, dict):
            raise GradoNarrativeError(f"{bindings_path}: short_ui_resources entries must be objects")
        r_seg = res.get("segment_id")
        if r_seg not in segments_by_id or not str(r_seg).startswith("UI-"):
            raise GradoNarrativeError(f"{bindings_path}: short_ui_resource {r_seg!r} must reference a UI-* segment")
        if r_seg in seen_ui_res:
            raise GradoNarrativeError(f"{bindings_path}: duplicate short_ui_resource for {r_seg!r}")
        if res.get("graphic_carrier") is not False:
            raise GradoNarrativeError(
                f"{bindings_path}: short_ui_resource {r_seg!r} must explicitly declare graphic_carrier=false"
            )
        expected_surface = segments_by_id[r_seg].get("short_ui_surface")
        if res.get("surface") != expected_surface:
            raise GradoNarrativeError(
                f"{bindings_path}: short_ui_resource {r_seg!r} surface {res.get('surface')!r} != {expected_surface!r}"
            )
        if expected_surface in SHORT_UI_SURFACE_MAX_WIDTH_PX:
            expected_max_w = SHORT_UI_SURFACE_MAX_WIDTH_PX[expected_surface]
            if res.get("max_width_px") != expected_max_w:
                raise GradoNarrativeError(
                    f"{bindings_path}: short_ui_resource {r_seg!r} ({expected_surface}) "
                    f"must declare max_width_px={expected_max_w} (got {res.get('max_width_px')!r})"
                )
        seen_ui_res.add(r_seg)
    expected_ui_segs = {sid for sid in segments_by_id if sid.startswith("UI-")}
    if seen_ui_res != expected_ui_segs:
        missing_ui = sorted(expected_ui_segs - seen_ui_res)
        raise GradoNarrativeError(
            f"{bindings_path}: short_ui_resources missing UI-* segment(s): {missing_ui[:5]}"
        )

    # Enforce that every interactive TEXTSHOW/TEXTSHOW2/GRADO_END_* message referenced by live
    # chapter event scripts binds to a wait-capable renderer (so terminal [A] enforcement applies).
    src_dir = repo_root / "examples/restoration-of-grado/src"
    if src_dir.is_dir():
        segments_by_macro = {seg["macro"]: seg for seg in segments_by_id.values()}
        for ch_path in sorted(src_dir.glob("ch*_events.c")):
            ch_src = _strip_comments(ch_path.read_text(encoding="utf-8"), source_name=str(ch_path))
            ts_macros: set[str] = set()
            for m_ts in re.finditer(r"\bTEXTSHOW2?\s*\(\s*(GRADO_MSG_[A-Z0-9_]+)\s*\)", ch_src):
                ts_macros.add(m_ts.group(1))
            for m_end in re.finditer(
                r"\bGRADO_END_(?:BOX|3WAY|IF_SET)\s*\(([^)]+)\)",
                ch_src,
                re.S,
            ):
                ts_macros.update(re.findall(r"\bGRADO_MSG_[A-Z0-9_]+\b", m_end.group(1)))
            dir_tokens = re.findall(
                r"\bGRADO_DEFINE_NATIONAL_ENDING_SCRIPT\s*\(\s*[A-Za-z0-9_]+\s*,\s*([A-Z0-9_]+)\s*\)",
                ch_src,
            )
            if dir_tokens:
                for m_paste in re.finditer(r"\b(GRADO_MSG_[A-Z0-9_]+)##DIR##([A-Z0-9_]+)\b", ch_src):
                    for dtok in dir_tokens:
                        ts_macros.add(f"{m_paste.group(1)}{dtok}{m_paste.group(2)}")
            for ts_macro in sorted(ts_macros):
                ts_seg = segments_by_macro.get(ts_macro)
                if ts_seg is None:
                    continue
                if not _requires_terminal_a_wait(ts_seg["renderer"], ts_seg["kind"], ts_seg["segment_id"]):
                    raise GradoNarrativeError(
                        f"{ch_path.name}: interactive TEXTSHOW({ts_macro}) references {ts_seg['segment_id']} "
                        f"with non-interactive renderer={ts_seg['renderer']!r}, kind={ts_seg['kind']!r}; "
                        "interactive display targets must use box_dialogue_192 or talk_dialogue_240 with terminal [A]"
                    )

    _validate_terminology_consistency(catalogs)
    _validate_narrative_hygiene(segments_by_id, catalogs)

    return {
        "target_count": target_count,
        "segment_count": len(raw_segments),
        "in_range_retired_ids": sorted(in_range_retired),
        "required_slot_ids": required_slot_ids,
        "locales": list(SUPPORTED_LOCALES),
        "bindings": bindings,
        "catalogs": catalogs,
        "page_counts": page_counts,
        "battle_talk_macros": battle_talk_macros,
    }


# Chapter objective / notice -> boss unit-card name parity rules.
# Each entry enforces that when both keys are present in a locale catalog, the
# objective/notice payload uses the exact live boss name from UI-NAME-BOSS-*.
_BOSS_OBJECTIVE_PARITY_RULES: tuple[tuple[str, str, tuple[str, ...], bool], ...] = (
    ("UI-OBJ-CH-00", "UI-NAME-BOSS-CH00-RAIDER", ("ja", "zh-Hans"), False),
    ("SCN-CH00-OPEN-01.OBJECTIVE_NOTICE", "UI-NAME-BOSS-CH00-RAIDER", ("en", "ja", "zh-Hans"), True),
    ("UI-OBJ-CH-07", "UI-NAME-BOSS-CH07-DELVIN", ("en", "ja", "zh-Hans"), False),
    ("UI-OBJ-CH-12", "UI-NAME-BOSS-NEWLYON", ("en", "ja", "zh-Hans"), False),
    ("UI-OBJ-CH-FINAL", "UI-NAME-BOSS-DREAM", ("en", "ja", "zh-Hans"), False),
)
# Documented drifted/inconsistent spellings rejected across all active Grado segments
# in favor of each entity's live in-game unit-card, item-popup, or bio canonical form.
_FORBIDDEN_TERMINOLOGY_DRIFT: Mapping[str, tuple[tuple[str, str], ...]] = {
    "zh-Hans": (
        ("护旗首领", "护旗队长 (UI-NAME-BOSS-CH00-RAIDER)"),
        ("王子影", "王子之影 (UI-NAME-BOSS-NEWLYON)"),
        ("煽动官", "暴徒首领 (UI-NAME-BOSS-CH09-AGITATOR)"),
        ("阿米莉亚", "阿米莉娅 (UI-NAME-CHAR-AMELIA)"),
        ("库格", "科玛古 (UI-NAME-CHAR-CORMAG)"),
        ("里昂", "利昂"),
        ("巴尔德里克", "巴德里克 (UI-NAME-CHAR-BALDRIC)"),
        ("盐道", "盐路"),
        ("虎眼石", "虎目石"),
        ("西尔瓦", "希鲁巴"),
        ("希尔瓦", "希鲁巴"),
        ("招降", "说服加入 (NPCs Odo/Perrin are green units, not enemies)"),
        ("卡尔佩里恩", "珀卡拉"),
        ("艾尔温", "埃尔文 (UI-NAME-NPC-ELWIN)"),
        ("维加德", "彼加尔德 (base FE8 0x24c)"),
        ("外传第5章外传", "第5章外传"),
        ("弗兰兹", "弗朗茨 (base FE8 0x215)"),
        ("温妮莎", "瓦内萨 (base FE8 0x217)"),
        ("内美", "梅米 (base FE8 0x219)"),
        ("寇尔姆", "科曼 (base FE8 0x21a)"),
        ("科尔姆", "科曼 (base FE8 0x21a)"),
        ("亚瑟", "阿斯雷 (base FE8 0x224)"),
        ("杰里克", "杰斯特 (base FE8 0x225)"),
        ("蒂蒂丝", "特缇斯 (base FE8 0x226)"),
        ("玛丽莎", "玛莉卡 (base FE8 0x227)"),
        ("萨雷", "塞勒夫 (base FE8 0x228)"),
        ("尤安", "尤恩 (base FE8 0x229)"),
        ("德兹拉", "多兹拉 (base FE8 0x22b)"),
        ("大师之证", "统帅之证 (base FE8 0x3f4)"),
        ("黑斧加姆", "贾尔姆 (base FE8 0x389)"),
        ("暗书魔咒", "格雷普尼尔 (base FE8 0x3bb)"),
        ("格莱普尼尔", "格雷普尼尔 (base FE8 0x3bb)"),
        ("强火魔道书", "地狱业火魔道书 (base FE8 0x3ab)"),
        ("引导之戒", "指引之戒 (base FE8 0x3e1)"),
        ("引导之环", "指引之戒 (base FE8 0x3e1)"),
        ("力量之戒", "能量之环 (base FE8 0x3d5)"),
        ("开锁工具", "盗贼钥匙 (base FE8 0x3e4)"),
        ("远程治疗杖", "治愈之杖 (base FE8 0x3c5)"),
        ("远愈之杖", "治愈之杖 (base FE8 0x3c5)"),
        ("大治疗杖", "治疗之杖 (base FE8 0x3c3)"),
        ("回复杖", "治疗之杖 (base FE8 0x3c3)"),
        ("誓言军", "皇誓军 (Oathsworn)"),
        ("誓约军", "皇誓军 (Oathsworn)"),
    ),
    "ja": (
        ("レヴァ", "レーヴァ (UI-NAME-CHAR-REVA)"),
        ("ロデリヒ", "ローデリヒ (UI-NAME-CHAR-RODERICH)"),
        ("バルドリック", "バルド (UI-NAME-CHAR-BALDRIC)"),
        ("バルドリク", "バルド (UI-NAME-CHAR-BALDRIC)"),
        ("サレハ", "サレフ (base FE8 0x228)"),
        ("シルヴァ", "シルバ"),
        ("外伝・第5章外伝", "第5章外伝"),
        ("避難営", "救護営"),
        ("誓約軍", "皇誓軍 (Oathsworn)"),
    ),
}


def _strip_terminal_x(payload: str) -> str:
    return payload[:-3] if payload.endswith("[X]") else payload


def _validate_terminology_consistency(
    catalogs: Mapping[str, Mapping[str, str]],
) -> None:
    """Enforce boss/objective name parity and reject drifted translations across catalogs."""
    for obj_seg, boss_seg, locales, case_insensitive_en in _BOSS_OBJECTIVE_PARITY_RULES:
        for locale in locales:
            loc_cat = catalogs.get(locale)
            if not loc_cat or obj_seg not in loc_cat or boss_seg not in loc_cat:
                continue
            boss_name = _strip_terminal_x(loc_cat[boss_seg]).strip()
            obj_text = _strip_terminal_x(loc_cat[obj_seg])
            if not boss_name:
                continue
            matched = (
                (boss_name.lower() in obj_text.lower())
                if (locale == "en" and case_insensitive_en)
                else (boss_name in obj_text)
            )
            if not matched:
                raise GradoNarrativeError(
                    f"{locale}:{obj_seg}: objective/notice {obj_text!r} does not match "
                    f"boss unit-card name {boss_name!r} from {boss_seg}"
                )

    zh_cat = catalogs.get("zh-Hans", {})
    if "UI-NAME-NPC-CH04-CIVILIAN" in zh_cat and "UI-DESC-NPC-CH04-CIV" in zh_cat:
        civ_name = _strip_terminal_x(zh_cat["UI-NAME-NPC-CH04-CIVILIAN"]).strip()
        civ_desc = _strip_terminal_x(zh_cat["UI-DESC-NPC-CH04-CIV"])
        if civ_name and civ_name not in civ_desc:
            raise GradoNarrativeError(
                f"zh-Hans:UI-NAME-NPC-CH04-CIVILIAN: unit name {civ_name!r} is inconsistent "
                f"with description {civ_desc!r} in UI-DESC-NPC-CH04-CIV"
            )

    ja_cat = catalogs.get("ja", {})
    if "UI-OBJ-CH-02" in ja_cat and "SCN-CH02-OPEN-01.PART4" in ja_cat:
        if "裁決壇" in ja_cat["SCN-CH02-OPEN-01.PART4"] and "裁決壇" not in ja_cat["UI-OBJ-CH-02"]:
            raise GradoNarrativeError(
                f"ja:UI-OBJ-CH-02: objective {ja_cat['UI-OBJ-CH-02']!r} does not match "
                f"CH-02 dais wording '裁決壇' in SCN-CH02-OPEN-01.PART4"
            )

    for locale, rules in _FORBIDDEN_TERMINOLOGY_DRIFT.items():
        loc_cat = catalogs.get(locale, {})
        for seg_id, payload in loc_cat.items():
            for drifted, canonical in rules:
                if drifted in payload:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: inconsistent translation {drifted!r}; "
                        f"use canonical {canonical}"
                    )


# Structural narrative-hygiene guards (#712 / TC-GRADO-TEXT-POLISH-001):
# Prevent regressions into leaked screenplay speaker prefixes inside GBA speech bubbles,
# mixed 1st/3rd-person POV inside third-person ending chronicle cards, anachronistic
# modern/software jargon, and Japanese protagonist first-person pronoun drift.
_KNOWN_GRADO_SPEAKER_NAMES: Mapping[str, frozenset[str]] = {
    "zh-Hans": frozenset((
        "阿米莉娅", "杜塞尔", "娜塔莎", "克诺鲁", "科玛古",
        "弗朗茨", "瓦内萨", "梅米", "科曼", "阿斯雷", "杰斯特",
        "特缇斯", "玛莉卡", "塞勒夫", "尤恩", "多兹拉", "塔娜", "拉切尔",
        "奥多", "佩兰", "蕾娃", "莱因", "薇拉", "法尔克", "哈里克", "艾尔娜",
        "英格丽", "罗德里希", "伦德", "巴德里克", "卡恩", "埃尔文",
        "沃斯克", "霍尔克", "魏斯", "德尔文", "克拉尔", "奥兰", "哈根",
        "奥尼尔", "格伦", "利昂", "彼加尔德", "帝国之梦", "王子之影",
    )),
    "en": frozenset((
        "Amelia", "Duessel", "Natasha", "Knoll", "Cormag",
        "Franz", "Vanessa", "Neimi", "Colm", "Artur", "Gerik",
        "Tethys", "Marisa", "Saleh", "Ewan", "Dozla", "Tana", "L'Arachel",
        "Odo", "Perrin", "Reva", "Rein", "Vera", "Falk", "Halric", "Elna",
        "Ingrid", "Roderich", "Lund", "Baldric", "Kahn", "Elwin",
        "Vosk", "Holk", "Weiss", "Delvin", "Krahl", "Oran", "Hagen",
        "O'Neill", "Glen", "Lyon", "Vigarde", "Dream", "Shadow",
    )),
    "ja": frozenset((
        "アメリア", "デュッセル", "ナターシャ", "ノール", "クーガー",
        "フランツ", "ヴァネッサ", "ネイミー", "コーマ", "アスレイ", "ジスト",
        "テティス", "マリカ", "サレフ", "ユアン", "ドズラ", "ターナ", "ラーチェル",
        "オド", "ペラン", "レーヴァ", "ライン", "ヴェラ", "ファルク", "ハルリク", "エルナ",
        "イングリット", "ローデリヒ", "ルンド", "バルド", "カーン", "エルウィン",
        "ヴォスク", "ホルク", "ヴァイス", "デルビン", "クラール", "オラン", "ハーゲン",
        "オニール", "グレン", "リオン", "ヴィガルド", "帝国の夢", "王子の影",
    )),
}
_ANACHRONISTIC_JARGON: Mapping[str, tuple[str, ...]] = {
    "zh-Hans": ("读数", "这一版", "控制厅", "正反馈", "照护网"),
    "en": ("this version of", "network of care", "within a system"),
    "ja": ("測定値",),
}
_JA_WASHI_PRONOUN_RE = re.compile(
    r"(?:^|[。！？「])わし、|わし(?:は|が|も|の|を|に|へ|と|で|ら|自身|自ら|だ|じゃ|こそ|なら|。|！|？|\n|$)"
)
_JA_WATASHI_KANA_PRONOUN_RE = re.compile(
    r"(?:^|[。！？「])わたし、|(?<!を)わたし(?:は|が|も|の|を|に|へ|と|で|たち|達|自身|自ら|だ|じゃ|こそ|なら|。|！|？|\n|$)"
)
_JA_WATASHI_KANJI_PRONOUN_RE = re.compile(
    r"(?:^|[。！？「])私、|(?<![\u4e00-\u9fff])私(?:は|が|も|の|を|に|へ|と|で|たち|達|自身|自ら|だ|じゃ|こそ|なら|。|！|？|\n|$)"
)
_EN_MINE_NON_PRONOUN_PREV_WORDS: frozenset[str] = frozenset((
    "a", "an", "the", "this", "that", "each", "every", "one", "to", "in", "into", "at",
    "salt", "iron", "gold", "silver", "coal", "copper", "ore", "old", "deep", "dark",
    "nearby", "local", "abandoned", "collapsed", "border", "mountain", "inland",
    "hillside", "stone", "open",
))
_EN_MINE_NON_PRONOUN_NEXT_WORDS: frozenset[str] = frozenset((
    "shaft", "shafts", "tunnel", "tunnels", "cart", "carts", "worker", "workers",
    "town", "towns", "camp", "camps", "entrance", "mouth", "pit", "pits",
    "road", "roads", "boss", "guard", "guards", "owner", "owners", "gate", "gates", "work",
))
_ENDING_EN_FIRST_PERSON_CORE_RE = re.compile(
    r"\b(?:I|I'm|I've|I'll|I'd|me|Me|my|My|myself|Myself|"
    r"we|We|we're|We're|we've|We've|we'll|We'll|we'd|We'd|"
    r"us|Us|our|Our|ours|Ours|ourselves|Ourselves)\b"
)
_ENDING_EN_MINE_RE = re.compile(r"\b[Mm]ine\b")
_ENDING_FIRST_PERSON_PATTERNS: Mapping[str, re.Pattern[str]] = {
    "zh-Hans": re.compile(r"(?<![自无無忘敌敵大小物])我"),
    "en": _ENDING_EN_FIRST_PERSON_CORE_RE,
    "ja": re.compile(
        r"(?:(?:^|[。！？「])わし、|わし(?:は|が|も|の|を|に|へ|と|で|ら|自身|自ら|だ|じゃ|こそ|なら|。|！|？|\n|$)|"
        r"(?:^|[。！？「])わたし、|(?<!を)わたし(?:は|が|も|の|を|に|へ|と|で|たち|達|自身|自ら|だ|じゃ|こそ|なら|。|！|？|\n|$)|"
        r"あたし|俺|(?<![下公忠])僕|"
        r"(?:^|[。！？「])私、|(?<![\u4e00-\u9fff])私(?:は|が|も|の|を|に|へ|と|で|たち|達|自身|自ら|だ|じゃ|こそ|なら|。|！|？|\n|$))"
    ),
}
_JA_PROTAGONIST_PRONOUNS: Mapping[str, tuple[str, tuple[tuple[str, re.Pattern[str]], ...]]] = {
    "FID_Amelia": (
        "あたし",
        (
            ("わたし", _JA_WATASHI_KANA_PRONOUN_RE),
            ("私", _JA_WATASHI_KANJI_PRONOUN_RE),
            ("俺", re.compile(r"俺")),
            ("僕", re.compile(r"(?<![下公忠])僕")),
            ("わし", _JA_WASHI_PRONOUN_RE),
        ),
    ),
    "FID_Duessel": (
        "わし",
        (
            ("私", _JA_WATASHI_KANJI_PRONOUN_RE),
            ("わたし", _JA_WATASHI_KANA_PRONOUN_RE),
            ("あたし", re.compile(r"あたし")),
            ("俺", re.compile(r"俺")),
            ("僕", re.compile(r"(?<![下公忠])僕")),
        ),
    ),
    "FID_Saleh": (
        "私",
        (
            ("俺", re.compile(r"俺")),
            ("僕", re.compile(r"(?<![下公忠])僕")),
            ("わし", _JA_WASHI_PRONOUN_RE),
            ("あたし", re.compile(r"あたし")),
        ),
    ),
    "FID_Knoll": (
        "私",
        (
            ("わし", _JA_WASHI_PRONOUN_RE),
            ("俺", re.compile(r"俺")),
            ("僕", re.compile(r"(?<![下公忠])僕")),
            ("あたし", re.compile(r"あたし")),
        ),
    ),
}


def _build_speaker_prefix_patterns(
    catalogs: Mapping[str, Mapping[str, str]],
) -> dict[str, re.Pattern[str]]:
    """Build exact known-speaker prefix regexes from UI-NAME-* entries + canonical Grado cast."""
    patterns: dict[str, re.Pattern[str]] = {}
    for locale in SUPPORTED_LOCALES:
        names = set(_KNOWN_GRADO_SPEAKER_NAMES[locale])
        for seg_id, payload in catalogs.get(locale, {}).items():
            if seg_id.startswith("UI-NAME-"):
                clean = _strip_terminal_x(payload).strip()
                if len(clean) >= 2:
                    names.add(clean)
        escaped = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
        colon = r": " if locale == "en" else r"(?:：|: )"
        patterns[locale] = re.compile(rf"(?:^|\])(?:{escaped}){colon}")
    return patterns


def _normalize_visible_text(payload: str, *, locale: str, preserve_breaks: bool = False) -> str:
    if locale == "en":
        return re.sub(r"\s+", " ", re.sub(r"\[[^\]]+\]", " ", payload)).strip()
    if preserve_breaks:
        vis = re.sub(r"\[(?:NL|NL2|A|BreakTalk)\]", "\n", payload)
        return re.sub(r"\[[^\]]+\]", "", vis)
    return re.sub(r"\[[^\]]+\]", "", payload)


def _strip_quoted_visible_text(payload: str, *, locale: str, preserve_breaks: bool = False) -> str:
    vis = _normalize_visible_text(payload, locale=locale, preserve_breaks=preserve_breaks)
    vis = re.sub(r"“[^”]*”", "", vis, flags=re.S)
    vis = re.sub(r"‘[^’]*’", "", vis, flags=re.S)
    vis = re.sub(r"「[^」]*」", "", vis, flags=re.S)
    vis = re.sub(r'"[^"]*"', "", vis, flags=re.S)
    vis = re.sub(r"(?<![A-Za-z])'(?:[^']|(?<=[A-Za-z])'(?=[A-Za-z]))+'(?![A-Za-z])", "", vis, flags=re.S)
    return vis


def _find_ending_first_person_token(unquoted: str, *, locale: str) -> str | None:
    m = _ENDING_FIRST_PERSON_PATTERNS[locale].search(unquoted)
    if m:
        return m.group(0)
    if locale == "en":
        for mm in _ENDING_EN_MINE_RE.finditer(unquoted):
            before = unquoted[: mm.start()]
            after = unquoted[mm.end() :]
            prev_m = re.search(r"([A-Za-z]+)\s+$", before)
            next_m = re.match(r"\s+([A-Za-z]+)", after)
            prev_w = prev_m.group(1).lower() if prev_m else ""
            next_w = next_m.group(1).lower() if next_m else ""
            if prev_w in _EN_MINE_NON_PRONOUN_PREV_WORDS or next_w in _EN_MINE_NON_PRONOUN_NEXT_WORDS:
                continue
            return mm.group(0)
    return None


def _validate_narrative_hygiene(
    segments_by_id: Mapping[str, Mapping[str, Any]],
    catalogs: Mapping[str, Mapping[str, str]],
) -> None:
    """Reject screenplay speaker leaks, broken ending POV, anachronisms, and JA pronoun drift."""
    speaker_prefix_patterns = _build_speaker_prefix_patterns(catalogs)
    for seg_id, seg in segments_by_id.items():
        renderer = seg.get("renderer")
        for locale in SUPPORTED_LOCALES:
            payload = catalogs.get(locale, {}).get(seg_id)
            if payload is None:
                continue

            if renderer == "talk_dialogue_240":
                spk_match = speaker_prefix_patterns[locale].search(payload)
                if spk_match:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: leaked screenplay speaker prefix {spk_match.group(0)!r} "
                        "inside talk_dialogue_240 speech bubble"
                    )

            normalized = _normalize_visible_text(payload, locale=locale)
            haystack = normalized.lower() if locale == "en" else normalized
            for jargon in _ANACHRONISTIC_JARGON[locale]:
                if jargon in haystack:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: anachronistic modern/software jargon {jargon!r}"
                    )

            if seg_id.startswith("END-SOLO-") or seg_id.startswith("END-PAIR-"):
                unquoted = _strip_quoted_visible_text(
                    payload, locale=locale, preserve_breaks=(locale == "ja")
                )
                fp_tok = _find_ending_first_person_token(unquoted, locale=locale)
                if fp_tok is not None:
                    raise GradoNarrativeError(
                        f"{locale}:{seg_id}: unquoted first-person POV {fp_tok!r} "
                        "inside third-person ending chronicle card"
                    )

        ja_payload = catalogs.get("ja", {}).get(seg_id)
        if renderer == "talk_dialogue_240" and ja_payload is not None:
            slots: dict[str, str] = {}
            cur_slot: str | None = None
            turn_buf: list[str] = []

            def _flush_turn(slot_key: str | None) -> None:
                if not turn_buf:
                    return
                turn_text = "".join(turn_buf)
                turn_buf.clear()
                fid = slots.get(slot_key or "")
                if fid not in _JA_PROTAGONIST_PRONOUNS:
                    return
                expected_p, forbidden_rules = _JA_PROTAGONIST_PRONOUNS[fid]
                clean_turn = _strip_quoted_visible_text(turn_text, locale="ja", preserve_breaks=True)
                for fp_label, fp_pat in forbidden_rules:
                    if fp_pat.search(clean_turn):
                        raise GradoNarrativeError(
                            f"ja:{seg_id}: {fid} used drifted first-person pronoun {fp_label!r} "
                            f"(expected {expected_p!r})"
                        )

            for tok in re.split(r"(\[[^\]]+\])", ja_payload):
                if not tok:
                    continue
                if tok.startswith("[Open"):
                    _flush_turn(cur_slot)
                    cur_slot = tok
                elif tok.startswith("[FID_"):
                    if cur_slot:
                        slots[cur_slot] = tok[1:-1]
                elif tok == "[ClearFace]":
                    _flush_turn(cur_slot)
                    if cur_slot:
                        slots.pop(cur_slot, None)
                elif tok == "[X]":
                    _flush_turn(cur_slot)
                elif tok in ("[NL]", "[NL2]", "[A]", "[BreakTalk]"):
                    turn_buf.append(tok)
                elif not tok.startswith("["):
                    turn_buf.append(tok)
            _flush_turn(cur_slot)


def _build_character_consumer_entries(
    segments: Sequence[Mapping[str, Any]],
) -> list[tuple[str, str | None]]:
    char_segs = [s for s in segments if s["renderer"] == "character_name_40"]
    desc_segs = [s for s in segments if s["kind"] == "ui_desc"]
    desc_by_suffix = {
        s["segment_id"][len("UI-DESC-") :]: s
        for s in desc_segs
        if s["segment_id"].startswith("UI-DESC-")
    }
    used_desc: set[str] = set()
    entries: list[tuple[str, str | None]] = []
    for seg in char_segs:
        suffix = seg["segment_id"][len("UI-NAME-") :] if seg["segment_id"].startswith("UI-NAME-") else ""
        dseg = desc_by_suffix.get(suffix)
        if dseg is not None:
            used_desc.add(dseg["segment_id"])
            entries.append((seg["macro"], dseg["macro"]))
        else:
            entries.append((seg["macro"], None))
    fallback_name = char_segs[0]["macro"] if char_segs else "0"
    for dseg in desc_segs:
        if dseg["segment_id"] not in used_desc:
            entries.append((fallback_name, dseg["macro"]))
    return entries


def emit_grado_build_inputs(
    text_dir: Path,
    out_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Path]:
    """Validate and emit deterministic build-local FE8 text-pipeline inputs."""
    validated = validate_grado_bindings(text_dir, repo_root=repo_root)
    bindings = validated["bindings"]
    catalogs = validated["catalogs"]
    target_count = validated["target_count"]
    required_slot_ids = validated["required_slot_ids"]
    segments_by_mid = {int(s["msg_id"], 16): s for s in bindings["segments"]}
    retired_by_mid = {
        int(rec["msg_id"], 16): rec["segment_id"]
        for rec in bindings.get("retired_identities", ())
        if int(rec["msg_id"], 16) < target_count
    }

    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build-local textprocess.py source, C macro header, schema-v2 mapping, and authored CJK catalogs
    #    covering every slot 0x0000..target_count-1 (required sentinels, active segments, and retired tombstones).
    txt_lines: list[str] = []
    hdr_lines = [
        "#ifndef GUARD_GRADO_MSG_ALIASES_H",
        "#define GUARD_GRADO_MSG_ALIASES_H",
        "",
        "/* Generated build-local header from examples/restoration-of-grado/text/bindings.json. */",
    ]
    map_rows: list[dict[str, Any]] = []
    authored_strings: dict[str, dict[str, str]] = {"ja": {}, "zh-Hans": {}}

    for mid in range(target_count):
        hex_id = f"0x{mid:04X}"
        if mid in required_slot_ids:
            macro = required_slot_ids[mid]
            key = f"GRADO-SLOT-{mid:04X}"
            txt_lines.extend([f"## {macro}", "[X]", ""])
            hdr_lines.append(f"#define {macro} {hex_id}")
            authored_strings["ja"][key] = "[X]"
            authored_strings["zh-Hans"][key] = "[X]"
            map_rows.append({
                "target_id": hex_id,
                "state": "verified",
                "source": {"kind": "authored", "translation_key": key},
                "verification": {
                    "method": "grado-typed-narrative-bindings",
                    "evidence": f"Required retained slot {hex_id} ({macro})",
                    "evidence_kind": "project-narrative-binding",
                    "source_table": "examples/restoration-of-grado/text/bindings.json",
                    "source_symbol": macro,
                    "source_key": key,
                    "subsystem": "system",
                    "rationale": f"Retained FE8 slot {hex_id}.",
                    "confidence": "explicit",
                },
            })
        elif mid in retired_by_mid:
            macro = f"GRADO_RETIRED_{mid:04X}"
            key = f"GRADO-RETIRED-{mid:04X}"
            txt_lines.extend([f"## {macro}", "[X]", ""])
            hdr_lines.append(f"#define {macro} {hex_id} /* retired: {retired_by_mid[mid]} */")
            authored_strings["ja"][key] = "[X]"
            authored_strings["zh-Hans"][key] = "[X]"
            map_rows.append({
                "target_id": hex_id,
                "state": "verified",
                "source": {"kind": "authored", "translation_key": key},
                "verification": {
                    "method": "grado-typed-narrative-bindings",
                    "evidence": f"Retired tombstone for {retired_by_mid[mid]} ({hex_id})",
                    "evidence_kind": "project-narrative-binding",
                    "source_table": "examples/restoration-of-grado/text/bindings.json",
                    "source_symbol": macro,
                    "source_key": key,
                    "subsystem": "retired",
                    "rationale": "Immutable retired slot tombstone preventing ID renumbering.",
                    "confidence": "explicit",
                },
            })
        else:
            seg = segments_by_mid[mid]
            seg_id = seg["segment_id"]
            # Escape only line-leading '#' as [HASH] so textprocess.py never parses it as a directive,
            # while preserving any internal '#' characters verbatim.
            en_text_line = re.sub(r"(?m)^#", "[HASH]", catalogs["en"][seg_id])
            txt_lines.extend([f"## {seg['macro']}", en_text_line, ""])
            hdr_lines.append(f"#define {seg['macro']} {hex_id} /* {seg_id} */")
            authored_strings["ja"][seg_id] = catalogs["ja"][seg_id]
            authored_strings["zh-Hans"][seg_id] = catalogs["zh-Hans"][seg_id]
            map_rows.append({
                "target_id": hex_id,
                "state": "verified",
                "source": {"kind": "authored", "translation_key": seg_id},
                "verification": {
                    "method": "grado-typed-narrative-bindings",
                    "evidence": seg["source_ref"],
                    "evidence_kind": "project-narrative-binding",
                    "source_table": "examples/restoration-of-grado/text/bindings.json",
                    "source_symbol": seg["macro"],
                    "source_key": seg_id,
                    "subsystem": seg["kind"],
                    "rationale": f"Typed Restoration of Grado narrative segment {seg_id}.",
                    "confidence": "explicit",
                },
            })

    texts_path = out_dir / "grado_texts.txt"
    texts_path.write_text("\n".join(txt_lines), encoding="utf-8")

    hdr_lines.append(f"#define MSG_COUNT 0x{target_count:04X}")
    hdr_lines.append("")
    hdr_lines.append("#endif /* GUARD_GRADO_MSG_ALIASES_H */")
    hdr_lines.append("")
    aliases_h_path = out_dir / "grado_msg_aliases.h"
    aliases_h_path.write_text("\n".join(hdr_lines), encoding="utf-8")

    mapping_doc = {
        "schema_version": 2,
        "kind": "fe8u-locale-mapping",
        "authority": "verified",
        "authoritative": True,
        "locale_ids": ["ja", "zh-Hans"],
        "note": "Build-local authoritative mapping generated from Restoration of Grado typed narrative bindings.",
        "rows": map_rows,
    }
    mapping_path = out_dir / "grado_mapping.json"
    mapping_path.write_text(json.dumps(mapping_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    authored_paths: dict[str, Path] = {}
    for locale, fname in (("ja", "grado_authored_ja.json"), ("zh-Hans", "grado_authored_zh_hans.json")):
        doc = {
            "schema_version": 1,
            "kind": "fe8u-game-authored-catalog",
            "locale": locale,
            "strings": authored_strings[locale],
        }
        p = out_dir / fname
        p.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        authored_paths[locale] = p

    # 2. Build-local fixed-width display aliases document matching FE8U schema v1.
    #    Width-context policies reuse the canonical shared texts/locales/mapping/text_width_contexts.json.
    aliases_doc = {
        "schema_version": 1,
        "kind": "fe8u-fixed-width-display-aliases",
        "policy": {
            "aliases_are_surface_specific": True,
            "canonical_catalog_payloads_unchanged": True,
            "every_canonical_overflow_requires_alias": True,
            "non_overflow_aliases_forbidden": True,
        },
        "aliases": {
            "ja": {"character_name_40": {}, "class_name_64": {}, "item_name_56": {}},
            "zh-Hans": {"character_name_40": {}, "class_name_64": {}, "item_name_56": {}},
        },
    }
    aliases_json_path = out_dir / "grado_aliases.json"
    aliases_json_path.write_text(json.dumps(aliases_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 3. Build-local C consumer probe binding every active segment to its real FE8 engine consumer
    #    (CharacterData.nameTextId, StartBoxDialogue, EventScr TEXTSHOW/TEXTCONT, GetStringFromIndex)
    #    so selected-text admission (#374) and renderer qualification (#375) verify all active targets.
    segments = [segments_by_mid[mid] for mid in sorted(segments_by_mid)]
    c_lines = [
        '#include "global.h"',
        '#include "bmunit.h"',
        '#include "ending_details.h"',
        '#include "event.h"',
        '#include "EAstdlib.h"',
        '#include "fontgrp.h"',
        '#include "helpbox.h"',
        f'#include "{aliases_h_path.name}"',
        "",
    ]
    char_entries = _build_character_consumer_entries(segments)
    c_lines.append(f"const struct CharacterData gGradoTestChars[{max(1, len(char_entries))}] = {{")
    for idx, (name_macro, desc_macro) in enumerate(char_entries):
        if desc_macro is not None:
            c_lines.append(f"    [{idx}] = {{ .nameTextId = {name_macro}, .descTextId = {desc_macro} }},")
        else:
            c_lines.append(f"    [{idx}] = {{ .nameTextId = {name_macro} }},")
    c_lines.append("};")
    c_lines.append("")
    ending_segs = [
        seg for seg in segments
        if seg["kind"] == "ending" and seg["segment_id"].startswith("END-")
    ]
    if ending_segs:
        c_lines.append(f"const struct CharacterEndingEnt gGradoTestEndings[{len(ending_segs) + 1}] = {{")
        for seg in ending_segs:
            c_lines.append(f"    {{ .type = CHARACTER_ENDING_SOLO, .textId = {seg['macro']} }},")
        c_lines.append("    { .type = CHARACTER_ENDING_NONE },")
        c_lines.append("};")
        c_lines.append("")
    for seg in segments:
        if seg["renderer"] == "talk_dialogue_240":
            c_lines.append(f"CONST_DATA EventScr EventScr_{seg['macro']}[] = {{")
            c_lines.append("    TEXTSTART")
            c_lines.append(f"    TEXTSHOW({seg['macro']})")
            c_lines.append("    TEXTEND")
            for _ in range(seg["continuations"]):
                c_lines.append("    TEXTCONT")
                c_lines.append("    TEXTEND")
            c_lines.append("    REMA")
            c_lines.append("    ENDA")
            c_lines.append("};")
    c_lines.append("")
    c_lines.append("void GradoTestTextConsumers(void) {")
    goal_segs = [seg for seg in segments if seg["renderer"] == "goal_window_64"]
    if goal_segs:
        c_lines.append("    struct Text goalText;")
        c_lines.append("    InitText(&goalText, 8);")
        for g_idx, seg in enumerate(goal_segs):
            c_lines.append(f"    {{")
            c_lines.append(f"        const char * g{g_idx} = GetStringFromIndex({seg['macro']});")
            c_lines.append(f"        Text_InsertDrawString(&goalText, GetStringTextCenteredPos(64, g{g_idx}), TEXT_COLOR_SYSTEM_WHITE, g{g_idx});")
            c_lines.append(f"    }}")
    for seg in segments:
        if seg["renderer"] == "system_default_240":
            c_lines.append(f"    GetStringFromIndex({seg['macro']});")
    c_lines.append("}")
    c_lines.append("")
    c_lines.append("void GradoTestBoxTextConsumers(void) {")
    for seg in segments:
        is_ending_card = seg["kind"] == "ending" and seg["segment_id"].startswith("END-")
        if seg["renderer"] == "box_dialogue_192" and seg["kind"] != "ui_desc" and not is_ending_card:
            c_lines.append(f"    StartBoxDialogue(0, 0, {seg['macro']}, 0);")
    c_lines.append("}")
    c_lines.append("")
    consumers_c_path = out_dir / "grado_consumers.c"
    consumers_c_path.write_text("\n".join(c_lines), encoding="utf-8")

    return {
        "texts": texts_path,
        "aliases_header": aliases_h_path,
        "mapping": mapping_path,
        "authored_ja": authored_paths["ja"],
        "authored_zh_hans": authored_paths["zh-Hans"],
        "aliases_json": aliases_json_path,
        "consumers_c": consumers_c_path,
    }


RELEASE_BASE_MSG_COUNT = 0x0D56


def render_grado_release_providers(
    text_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[Path, str]:
    """Deterministically render the committed release text/mapping/authored/consumer providers.

    Extends the 3,414 inherited framework slots (0x0000..0x0D55) via `#include` / `"extends"`
    and appends all Restoration of Grado narrative segments at 0x0D56.. so all four §2.3
    release profiles compile, admit, qualify, Huffman-compress, and embed real Grado content.
    """
    validated = validate_grado_bindings(text_dir, repo_root=repo_root)
    bindings = validated["bindings"]
    catalogs = validated["catalogs"]
    target_count = int(validated["target_count"])
    segments = sorted(bindings["segments"], key=lambda s: int(s["msg_id"], 16))
    retired_by_mid = {int(r["msg_id"], 16): r["segment_id"] for r in bindings.get("retired_identities", ())}

    seg_by_rel = {int(s["msg_id"], 16): s for s in segments}

    txt_lines: list[str] = [
        "// Generated by examples/restoration-of-grado/text/adapter.py emit-release.",
        "// Do not hand-edit; edit bindings.json / catalog.*.json and rerun emit-release.",
        '#include "../../../texts/texts.txt"',
        "",
    ]
    map_rows: list[dict[str, Any]] = []
    authored_strings: dict[str, dict[str, str]] = {"ja": {}, "zh-Hans": {}}

    # Derive the upper bound from the validated allocation size (not max active
    # segment) so retiring the final segment still emits its GRADO_RETIRED_*
    # tombstone and preserves the published message allocation (4925126945).
    for rel_id in range(1, target_count):
        abs_id = RELEASE_BASE_MSG_COUNT + (rel_id - 1)
        hex_id = f"0x{abs_id:04X}"
        if rel_id in seg_by_rel:
            seg = seg_by_rel[rel_id]
            seg_id = seg["segment_id"]
            en_text_line = re.sub(r"(?m)^#", "[HASH]", catalogs["en"][seg_id])
            txt_lines.extend([f"## {seg['macro']}", en_text_line, ""])
            authored_strings["ja"][seg_id] = catalogs["ja"][seg_id]
            authored_strings["zh-Hans"][seg_id] = catalogs["zh-Hans"][seg_id]
            map_rows.append({
                "target_id": hex_id,
                "state": "verified",
                "source": {"kind": "authored", "translation_key": seg_id},
                "verification": {
                    "method": "grado-typed-narrative-bindings",
                    "evidence": seg["source_ref"],
                    "evidence_kind": "project-narrative-binding",
                    "source_table": "examples/restoration-of-grado/text/bindings.json",
                    "source_symbol": seg["macro"],
                    "source_key": seg_id,
                    "subsystem": seg["kind"],
                    "rationale": f"Typed Restoration of Grado narrative segment {seg_id}.",
                    "confidence": "explicit",
                },
            })
        else:
            retired_seg = retired_by_mid.get(rel_id, f"reserved-slot-0x{rel_id:04X}")
            macro = f"GRADO_RETIRED_{rel_id:04X}"
            key = f"GRADO-RETIRED-{rel_id:04X}"
            txt_lines.extend([f"## {macro}", "[X]", ""])
            authored_strings["ja"][key] = "[X]"
            authored_strings["zh-Hans"][key] = "[X]"
            map_rows.append({
                "target_id": hex_id,
                "state": "verified",
                "source": {"kind": "authored", "translation_key": key},
                "verification": {
                    "method": "grado-typed-narrative-bindings",
                    "evidence": f"Retired tombstone for {retired_seg} ({hex_id})",
                    "evidence_kind": "project-narrative-binding",
                    "source_table": "examples/restoration-of-grado/text/bindings.json",
                    "source_symbol": macro,
                    "source_key": key,
                    "subsystem": "retired",
                    "rationale": "Immutable retired slot tombstone preventing ID renumbering.",
                    "confidence": "explicit",
                },
            })

    mapping_doc = {
        "schema_version": 2,
        "kind": "fe8u-locale-mapping",
        "authority": "verified",
        "authoritative": True,
        "locale_ids": ["ja", "zh-Hans"],
        "extends": "texts/locales/mapping/fe8u_target_map.json",
        "note": "Restoration of Grado release mapping extending verified FE8U slots with authored Grado segments.",
        "rows": map_rows,
    }
    ja_doc = {
        "schema_version": 1,
        "kind": "fe8u-game-authored-catalog",
        "locale": "ja",
        "extends": "texts/locales/authored/catalog.ja.json",
        "strings": authored_strings["ja"],
    }
    zh_doc = {
        "schema_version": 1,
        "kind": "fe8u-game-authored-catalog",
        "locale": "zh-Hans",
        "extends": "texts/locales/authored/catalog.zh-Hans.json",
        "strings": authored_strings["zh-Hans"],
    }

    char_entries = _build_character_consumer_entries(segments)
    c_lines = [
        "/* Generated by examples/restoration-of-grado/text/adapter.py emit-release. */",
        "/* Do not hand-edit; binds all Restoration of Grado narrative segments to real FE8 consumers. */",
        '#include "global.h"',
        '#include "bmunit.h"',
        '#include "ending_details.h"',
        '#include "event.h"',
        '#include "EAstdlib.h"',
        '#include "fontgrp.h"',
        '#include "helpbox.h"',
        '#include "constants/msg.h"',
        "",
        f"const struct CharacterData gGradoNarrativeCharacters[{max(1, len(char_entries))}] = {{",
    ]
    for idx, (name_macro, desc_macro) in enumerate(char_entries):
        if desc_macro is not None:
            c_lines.append(f"    [{idx}] = {{ .nameTextId = {name_macro}, .descTextId = {desc_macro} }},")
        else:
            c_lines.append(f"    [{idx}] = {{ .nameTextId = {name_macro} }},")
    c_lines.append("};")
    c_lines.append("")
    ending_segs = [
        seg for seg in segments
        if seg["kind"] == "ending" and seg["segment_id"].startswith("END-")
    ]
    if ending_segs:
        c_lines.append(f"const struct CharacterEndingEnt gGradoNarrativeEndingConsumers[{len(ending_segs) + 1}] = {{")
        for seg in ending_segs:
            c_lines.append(f"    {{ .type = CHARACTER_ENDING_SOLO, .textId = {seg['macro']} }},")
        c_lines.append("    { .type = CHARACTER_ENDING_NONE },")
        c_lines.append("};")
        c_lines.append("")
    for seg in segments:
        if seg["renderer"] == "talk_dialogue_240":
            c_lines.append(f"CONST_DATA EventScr EventScr_{seg['macro']}[] = {{")
            c_lines.append("    TEXTSTART")
            c_lines.append(f"    TEXTSHOW({seg['macro']})")
            c_lines.append("    TEXTEND")
            for _ in range(seg["continuations"]):
                c_lines.append("    TEXTCONT")
                c_lines.append("    TEXTEND")
            c_lines.append("    REMA")
            c_lines.append("    ENDA")
            c_lines.append("};")
    c_lines.append("")
    c_lines.append("void GradoNarrative_ReferenceConsumers(void)")
    c_lines.append("{")
    rel_goal_segs = [seg for seg in segments if seg["renderer"] == "goal_window_64"]
    if rel_goal_segs:
        c_lines.append("    struct Text goalText;")
        c_lines.append("    InitText(&goalText, 8);")
        for g_idx, seg in enumerate(rel_goal_segs):
            c_lines.append("    {")
            c_lines.append(f"        const char * g{g_idx} = GetStringFromIndex({seg['macro']});")
            c_lines.append(f"        Text_InsertDrawString(&goalText, GetStringTextCenteredPos(64, g{g_idx}), TEXT_COLOR_SYSTEM_WHITE, g{g_idx});")
            c_lines.append("    }")
    for seg in segments:
        is_ending_card = seg["kind"] == "ending" and seg["segment_id"].startswith("END-")
        if seg["renderer"] == "box_dialogue_192" and seg["kind"] != "ui_desc" and not is_ending_card:
            c_lines.append(f"    StartBoxDialogue(0, 0, {seg['macro']}, 0);")
        elif seg["renderer"] == "system_default_240":
            c_lines.append(f"    (void)GetStringFromIndex({seg['macro']});")
    c_lines.append("}")
    c_lines.append("")

    project_root = text_dir.resolve().parent
    return {
        text_dir / "release_texts.txt": "\n".join(txt_lines),
        text_dir / "release_mapping.json": json.dumps(mapping_doc, ensure_ascii=False, indent=2) + "\n",
        text_dir / "release_authored_ja.json": json.dumps(ja_doc, ensure_ascii=False, indent=2) + "\n",
        text_dir / "release_authored_zh_hans.json": json.dumps(zh_doc, ensure_ascii=False, indent=2) + "\n",
        project_root / "src/grado_narrative_consumers.c": "\n".join(c_lines),
    }


def emit_grado_release_providers(
    text_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[Path, str]:
    rendered = render_grado_release_providers(text_dir, repo_root=repo_root)
    for path, content in rendered.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return rendered


def check_grado_release_providers(
    text_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, int]:
    rendered = render_grado_release_providers(text_dir, repo_root=repo_root)
    for path, expected in rendered.items():
        if not path.is_file():
            raise GradoNarrativeError(f"missing committed release text provider: {path}")
        actual = path.read_text(encoding="utf-8")
        if actual != expected:
            raise GradoNarrativeError(
                f"{path}: release text provider drifted from bindings.json/catalog.*.json; "
                "rerun adapter.py emit-release"
            )
    return {
        "files_checked": len(rendered),
        "base_msg_count": RELEASE_BASE_MSG_COUNT,
        "release_target_count": RELEASE_BASE_MSG_COUNT + len(json.loads((text_dir / "release_mapping.json").read_text(encoding="utf-8"))["rows"]),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate and emit Restoration of Grado FE8 text inputs.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_val = sub.add_parser("validate", help="Validate bindings.json and locale catalogs.")
    p_val.add_argument("--text-dir", type=Path, default=Path(__file__).resolve().parent)
    p_emit = sub.add_parser("emit", help="Emit build-local FE8 text-pipeline inputs.")
    p_emit.add_argument("--text-dir", type=Path, default=Path(__file__).resolve().parent)
    p_emit.add_argument("--out-dir", type=Path, required=True)
    p_rel = sub.add_parser("emit-release", help="Emit committed release providers extending FE8U text/mapping/catalogs.")
    p_rel.add_argument("--text-dir", type=Path, default=Path(__file__).resolve().parent)
    p_chk = sub.add_parser("check-release", help="Verify committed release providers match bindings.json/catalog.*.json.")
    p_chk.add_argument("--text-dir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "validate":
            info = validate_grado_bindings(args.text_dir, repo_root=REPO_ROOT)
            print(
                f"OK: validated {info['segment_count']} Grado segments "
                f"(target_count={info['target_count']}, locales={','.join(info['locales'])})"
            )
        elif args.cmd == "emit":
            outputs = emit_grado_build_inputs(args.text_dir, args.out_dir, repo_root=REPO_ROOT)
            print(f"OK: emitted {len(outputs)} build-local files under {args.out_dir}")
        elif args.cmd == "emit-release":
            outputs = emit_grado_release_providers(args.text_dir, repo_root=REPO_ROOT)
            print(f"OK: emitted {len(outputs)} release provider files")
        else:
            info = check_grado_release_providers(args.text_dir, repo_root=REPO_ROOT)
            print(
                f"OK: verified {info['files_checked']} release provider files "
                f"(release_target_count={info['release_target_count']})"
            )
    except GradoNarrativeError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
