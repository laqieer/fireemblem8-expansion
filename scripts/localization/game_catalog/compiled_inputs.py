"""Typed compiler-selected observations and native message reference admission."""

from __future__ import annotations

from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
from typing import Any, Mapping, Sequence, TypedDict

from .constants import OUTPUT_SOURCE_NAME
from .control_streams import (
    EventContinuationModel,
    EventTextMode,
    ITEM_ARTICLE_INDEFINITE,
    ITEM_ARTICLE_JUNA_FRUIT,
    ITEM_ARTICLE_NONE,
    is_dynamic_event_message,
)
from .model import GameCatalogError


class CompiledInputError(GameCatalogError):
    """The native context cannot establish its selected compiler inputs."""


class CompileUnit(TypedDict):
    logical_source: str
    selected_source: str
    compiler_input: str
    object: str
    compiler_argv: list[str]
    preprocessor_argv: list[str]


class CompileContext(TypedDict):
    source_root: str
    linker: str
    units: list[CompileUnit]


@dataclass(frozen=True, order=True)
class DynamicTileAlloc:
    """Preserved runtime InitText/InitTextDb dynamic tile-count expression."""

    kind: str
    terms: tuple[str, ...] = ()
    const_px: int = 0
    cursor_px: int = 0
    extra_tiles: int = 0
    prior_terms: tuple[str, ...] = ()
    center_slack_px: int = 0


@dataclass(frozen=True)
class RendererConstraint:
    """Compiled Text consumer constraint preserving rendering mode and allocation together."""

    style: str
    max_pixels: int | None
    max_lines: int | None = 1
    strlen_sized: bool = False
    bytewise_ascii: bool = False
    dynamic_allocs: tuple[DynamicTileAlloc, ...] = ()
    sources: tuple[str, ...] = ()


OBSERVATION_SCHEMA_VERSION = 58
# Native struct Text.x is u8 (include/fontgrp.h); drawing past x=255 wraps modulo 256.
_TEXT_CURSOR_MAX = 255


def _remaining_text_pixels(alloc_px: int, cursor_x: int) -> int:
    """Bound remaining drawable pixels by both allocation capacity and native u8 Text.x (0..255)."""
    if cursor_x < 0 or cursor_x > _TEXT_CURSOR_MAX:
        return -1
    return min(alloc_px - cursor_x, _TEXT_CURSOR_MAX - cursor_x)


def _remaining_centered_pixels(alloc_px: int, c_base: int, c_w: int) -> int:
    """Bound centered draw `c_base + (c_w - len) // 2` by allocation and native u8 Text.x (0..255)."""
    if c_base < 0 or c_w < 0 or c_base + c_w > alloc_px:
        return -1
    # Final cursor is c_base + (c_w + len) // 2 <= 255 iff len <= 2 * (255 - c_base) + 1 - c_w.
    cursor_rem = 2 * (_TEXT_CURSOR_MAX - c_base) + 1 - c_w
    if cursor_rem < 0:
        return -1
    return min(alloc_px - c_base, c_w, cursor_rem)
OBSERVATION_KIND = "fe8-selected-text-unit-observation"
EVENT_SLOT_QUEUE_COUNT = 30  # include/event.h: EVENT_SLOT_QUEUE_COUNT = 0x1E
_SLOT_C_TAG = "__slot_c__"
_SLOT_C_BAD_OP_TAG = "__slot_c_unsupported__"
_UNKNOWN_QUEUE_TAG = "__unknown_queue__"
_SYM_SLOT_TAG = "__sym_slot__"
# CgText auto-size (src/cgtext.c:297-309): PutTalkBubbleTm renders (boxWidth + 2) tiles
# on the 30-tile GBA screen, capping auto-sized inner width at 28 tiles (224px).
# Fixed widths (CG_TEXT_FLAG_0 no-bubble) cannot exceed the 30-tile (240px) GBA viewport
# / 32-tile InitSpriteText u8 Text.x buffer capacity.
_CG_AUTO_MAX_PIXELS = 224
_CG_FIXED_MAX_TILES = 30
# Direct System-font callers whose backing Text allocation is narrower than 30 tiles:
# - PutSioText draws into gSioTexts[text_idx] (24 tiles = 192px, src/sio_main2.c:105-106)
# - SetPrepScreenMenuItem draws arg3 label into InitText(..., 7) (7 tiles = 56px, src/prep_menuproc.c:599)
# - ParsePrepMenuDescTexts / StartPrepMenuDesc draw into 5 x 14-tile gPrepMainMenuTexts[5..9] (112px x 5 rows, src/prep_atmenu.c:156-157)
# - SaveMenuDrawSubSelBoxExt draws msgId at x=0 before Cancel at x=44 inside 10-tile (80px) gSaveMenuSubBoxText (src/savedraw.c:977-997)
_DIRECT_SYSTEM_PIXEL_LIMITS: Mapping[str, int] = {
    "PutSioText": 192,
    "SetPrepScreenMenuItem": 56,
    "ParsePrepMenuDescTexts": 112,
    "StartPrepMenuDesc": 112,
    "SaveMenuDrawSubSelBoxExt": 44,
}
_DIRECT_SYSTEM_MAX_LINES: Mapping[str, int] = {
    "ParsePrepMenuDescTexts": 5,
    "StartPrepMenuDesc": 5,
}
# Enclosing Text_DrawString(GetStringFromIndex(...)) inside specific callers with known narrower budgets:
# - SaveMenuDrawSubSelBoxExt draws Cancel at x=0x2C (44) inside 80px gSaveMenuSubBoxText -> 36px remaining.
_CALLER_ENCLOSING_SYSTEM_PIXEL_LIMITS: Mapping[str, int] = {
    "SaveMenuDrawSubSelBoxExt": 36,
}
_INDIRECT_CALL_RE = re.compile(
    r"(?:->|\.)(?!(?:drawGlyph|get_draw_dest)\s*\()[A-Za-z_]\w*\s*\(|\(\s*\*\s*[A-Za-z_]\w*[^)]*\)\s*\("
)
# GBA BIOS/handwritten assembly/VRAM blit/libc primitives proven never to touch gEventSlots.
_SAFE_NON_SLOT_C_RUNTIME_SYMBOLS: frozenset[str] = frozenset((
    "SetEventSlotC",
    "Decompress", "DrawGlyphRam",
    "CpuSet", "CpuFastSet", "LZ77UnCompWram", "LZ77UnCompVram", "HuffUnComp",
    "RLUnCompWram", "RLUnCompVram", "SoftReset", "RegisterRamReset", "VBlankIntrWait",
    "Div", "DivArm", "Sqrt", "ArcTan", "ArcTan2", "BgAffineSet", "ObjAffineSet",
    "BitUnPack", "SoundBiasReset", "SoundBiasSet",
    "CallARM_FillTileRect", "CallARM_PushToSecondaryOAM", "CallARM_PushToPrimaryOAM",
    "CallARM_DecompText", "CallARM_DecompTextBounded", "CallARM_Func5",
    "m4aSongNumStart", "m4aSongNumStop", "m4aMPlayAllStop", "m4aMPlayFadeOut",
    "memset", "memcpy", "memmove", "memcmp", "strlen", "strcpy", "strncpy", "strcmp", "strncmp",
    "__aeabi_idiv", "__aeabi_uidiv", "__aeabi_idivmod", "__aeabi_uidivmod",
    "__aeabi_memcpy", "__aeabi_memset", "__aeabi_memclr",
    "__aeabi_memcpy4", "__aeabi_memset4", "__aeabi_memclr4",
))
_QUEUE_API_RE = re.compile(r"\b(?:gEventSlotQueue|SlotQueuePush|SlotQueuePop)\b")
_EVENT_SLOTS_REF_RE = re.compile(
    r"\bgEventSlots\b(?:\s*\[\s*(0[xX][0-9A-Fa-f]+|\d+)\s*\])?"
)
_BRANCH_OR_EXIT_RE = re.compile(
    r"\b(?:if|else|switch|case|for|while|do|goto|return)\b|\?|&&|\|\|"
)
_DWARF_PLUS_UCONST_RE = re.compile(r"DW_OP_plus_uconst:\s*(\d+)")
_SIGNED_DEC_INT_RE = re.compile(r"-?\d+")
_UNARY_ADDR_OF_IDENT_RE = re.compile(r"&\s*(?:\(\s*)*([A-Za-z_]\w*)\b")
_NESTED_SCALAR_ASSIGN_RE = re.compile(r"(?<![=!<>.\w>])([A-Za-z_]\w*)\s*=(?!=)")
_STMT_ASSIGN_RE = re.compile(r"(?<![=!<>.\w>])([A-Za-z_]\w*)\s*=(?!=)([^;]+);")
_SIZEOF_CALL_RE = re.compile(r"\bsizeof\s*\([^()]*\)")
_PLAIN_IDENT_SCAN_RE = re.compile(r"(?<![.>\w])([A-Za-z_]\w*)\b")
_PTR_DECL_TAIL_RE = re.compile(r"^\*+\s*[A-Za-z_)]")
_SUBSCRIPT_SYM_RE = re.compile(r"([A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*)*)\s*\[")
_LEADING_ELSE_RE = re.compile(r"^\s*else\b")
_LEADING_LBRACE_RE = re.compile(r"^\s*\{")
_DOM_COND_PREFIX_RE = re.compile(r"\b(?:if|else|for|while|do|switch|sizeof)\b|\?|&&|\|\|")
_DOM_LABEL_RE = re.compile(r"(?:^|[;{}]\s*)(?:<[^>]+>|[A-Za-z_]\w*)\s*:(?!:)", re.MULTILINE)
_DOM_CASE_DEFAULT_RE = re.compile(r"\b(?:case|default)\b")
_DOM_BREAK_EXIT_RE = re.compile(r"\b(?:break|return|goto)\b")
_LOOP_LABEL_RE = re.compile(r"(?:^|[;{}]\s*)(<[^>]+>|[A-Za-z_]\w*)\s*:(?!:)", re.MULTILINE)
_LOOP_GOTO_RE = re.compile(r"\bgoto\s+(<[^>]+>|[A-Za-z_]\w*)\s*;")
_TRAILING_DO_RE = re.compile(r"\bdo$")
_WHITESPACE_RUN_RE = re.compile(r"\s+")


_LVALUE_SUFFIX_RE = re.compile(r"^\s*(?:=(?!=)|[+\-*/%&|^]=|<<=|>>=|\+\+|--)")


def _is_lvalue_prefix(prefix: str) -> bool:
    """Return True iff `prefix` ends with pre-increment/decrement or unary address-of `&`
    (NOT binary `&` like `mask & gEventSlots[12]` or logical `&&` like `flag && gEventSlots[12]`).
    """
    s = prefix.rstrip()
    if s.endswith(("++", "--")):
        return True
    if not s.endswith("&") or s.endswith("&&"):
        return False
    before_amp = s[:-1].rstrip()
    if not before_amp:
        return True
    return before_amp[-1] in "(,[=;:?{+-*/%&|^!<>~" or bool(
        re.search(r"\b(?:return|case|sizeof)\s*$", before_amp)
    )


def _classify_event_slot_mutations(masked_block: str) -> tuple[bool, bool, bool, bool, bool]:
    """Classify a function body's queue/Slot-C mutation behavior conservatively.

    Returns (mutates_queue, mutates_slot_c, mutates_raw_slot_c, unconditional_slot_c, has_indirect).
    Pure rvalue reads (e.g. `unsigned x = gEventSlots[12];`, `flag && gEventSlots[12]`,
    `mask & gEventSlots[12]`) are NOT treated as writes; any store, increment/decrement,
    or unary address escape (`u32 *s = gEventSlots;`, `&gEventSlots[...]`) is classified conservatively.
    """
    has_indirect = bool(_INDIRECT_CALL_RE.search(masked_block))
    mut_queue = has_indirect or bool(_QUEUE_API_RE.search(masked_block))
    has_set_slot_c = bool(re.search(r"\bSetEventSlotC\b", masked_block))
    mut_raw_slot_c = False
    mut_slot_c = has_indirect or has_set_slot_c
    n_blk = len(masked_block)
    for m in _EVENT_SLOTS_REF_RE.finditer(masked_block):
        lit_idx = m.group(1)
        prefix_write = _is_lvalue_prefix(masked_block[: m.start()])
        if lit_idx is not None:
            is_write = prefix_write or bool(_LVALUE_SUFFIX_RE.match(masked_block[m.end() :]))
            if not is_write:
                continue
            idx_val = int(lit_idx, 0)
            if idx_val == 0xC:
                mut_slot_c = True
                mut_raw_slot_c = True
            elif idx_val == 0xD:
                mut_queue = True
        else:
            tail = masked_block[m.end() :]
            ws_len = len(tail) - len(tail.lstrip())
            if m.end() + ws_len < n_blk and masked_block[m.end() + ws_len] == "[":
                # Non-literal subscript `gEventSlots[expr]`: locate matching `]` and check for write/address-of.
                depth = 0
                pos = m.end() + ws_len
                close_br = -1
                while pos < n_blk:
                    if masked_block[pos] == "[":
                        depth += 1
                    elif masked_block[pos] == "]":
                        depth -= 1
                        if depth == 0:
                            close_br = pos
                            break
                    pos += 1
                is_write = (
                    close_br < 0
                    or prefix_write
                    or bool(_LVALUE_SUFFIX_RE.match(masked_block[close_br + 1 :]))
                )
                if not is_write:
                    continue
            # Bare `gEventSlots` (address escape) or write to non-literal subscript `gEventSlots[i] = ...`.
            mut_queue = True
            mut_slot_c = True
            mut_raw_slot_c = True
    uncond_slot_c = False
    if has_set_slot_c and not mut_raw_slot_c and not has_indirect:
        set_m = re.search(r"\bSetEventSlotC\b", masked_block)
        if set_m is not None and not _BRANCH_OR_EXIT_RE.search(masked_block[: set_m.start()]):
            uncond_slot_c = True
    return mut_queue, mut_slot_c, mut_raw_slot_c, uncond_slot_c, has_indirect
_CALLBACK_TABLE_DISPATCH_RE = re.compile(
    r"\b(StartMenu|StartMenuExt|StartMenuAdjusted|StartOrphanMenu|StartOrphanMenuAdjusted|"
    r"Proc_Start|Proc_StartBlocking)\s*\(\s*(?:\([^)]*\)\s*)*&?\s*([A-Za-z_]\w*)"
)
_C_CALL_KEYWORDS = frozenset((
    "if", "else", "for", "while", "switch", "return", "sizeof", "do", "case",
    "goto", "typedef", "struct", "union", "enum", "_Static_assert", "typeof",
    "__typeof__", "__alignof__", "SetEventSlotC",
    "void", "int", "char", "short", "long", "unsigned", "signed", "const", "volatile",
    "u8", "u16", "u32", "s8", "s16", "s32",
))

# Enclosing calls around GetStringFromIndex(...) that determine its runtime renderer
# for both literal and finite-table operands (retaining every consumer when an ID has many).
_ENCLOSING_GETSTRING_CONSUMERS: Mapping[str, str] = {
    "StartSubtitleHelp": "subtitle",
    "StartTalkExt": "talk",
    "Text_DrawString": "single_line_system",
    "Text_DrawStringASCII": "single_line_ascii",
    "PutDrawText": "single_line_system",
    "PutDrawTextCentered": "single_line_system",
    "Text_InsertDrawString": "single_line_system",
    "Text_AppendString": "single_line_system",
}
_ENCLOSING_GETSTRING_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in sorted(_ENCLOSING_GETSTRING_CONSUMERS)) + r")\s*\("
)

# Stable ExpansionLocaleId -> canonical locale code mapping (include/expansion_locale.h).
_EXPANSION_LOCALE_ID_TO_CODE: Mapping[int, str] = {
    0: "en",
    1: "ja",
    2: "zh-Hans",
    3: "fr",
    4: "de",
    5: "es",
    6: "it",
    7: "qps-ploc",
}

# Exact item-index article rules from src/bmitem.c:GetItemNameWithArticle.
ITEM_NO_ARTICLE_INDICES: frozenset[int] = frozenset((
    0x3C,  # ITEM_ANIMA_FIMBULVETR
    0x3E,  # ITEM_ANIMA_EXCALIBUR
    0x49,  # ITEM_DARK_FENRIR
    0x4A,  # ITEM_DARK_GLEIPNIR
    0x77,  # ITEM_GOLD
    0x78,  # ITEM_LANCE_REGINLEIF
    0x85,  # ITEM_SWORD_SIEGLINDE
    0x87,  # ITEM_LIGHT_IVALDI
    0x89,  # ITEM_METISSTOME
    0x8C,  # ITEM_STAFF_LATONA
    0x8E,  # ITEM_LANCE_VIDOFNIR
    0x8F,  # ITEM_DARK_NAGLFAR
    0x91,  # ITEM_SWORD_AUDHULMA
    0x92,  # ITEM_LANCE_SIEGMUND
    0x93,  # ITEM_AXE_GARM
    0x94,  # ITEM_BOW_NIDHOGG
    0x9A,  # ITEM_1G
    0x9B,  # ITEM_5G
    0x9C,  # ITEM_10G
    0x9D,  # ITEM_50G
    0x9E,  # ITEM_100G
    0x9F,  # ITEM_3000G
    0xA0,  # ITEM_5000G
    0xB6,  # ITEM_ANIMA_AIRCALIBUR
    0xB8,  # ITEM_150G
    0xB9,  # ITEM_200G
))
ITEM_JUNAFRUIT_INDEX = 0xB7
_ARTICLE_KIND_RANK: Mapping[str, int] = {
    ITEM_ARTICLE_NONE: 0,
    ITEM_ARTICLE_INDEFINITE: 1,
    ITEM_ARTICLE_JUNA_FRUIT: 2,
}


def _article_kind_for_item_index(item_index: int | None) -> str:
    if item_index is None:
        # Unknown item index (e.g. runtime field write) must assume worst-case 5-byte "Some " prefix (4929397996).
        return ITEM_ARTICLE_JUNA_FRUIT
    if item_index in ITEM_NO_ARTICLE_INDICES:
        return ITEM_ARTICLE_NONE
    if item_index == ITEM_JUNAFRUIT_INDEX:
        return ITEM_ARTICLE_JUNA_FRUIT
    return ITEM_ARTICLE_INDEFINITE

# Authoritative typed native message-ID consumer registry.
DIRECT_MESSAGE_CALLS: Mapping[str, tuple[int, ...]] = {
    "GetStringFromIndex": (0,),
    "GetStringFromIndexInBuffer": (0,),
    "GetStringFromIndexInBufferWithLimit": (0,),
    "PutSioText": (0,),
    "StartCgText": (4,),
    "StartHelpBox": (2,),
    "StartHelpBox_Unk": (2,),
    "StartHelpBoxExt_Unk": (2,),
    "StartHelpBoxTextInit": (1,),
    "StartPrepErrorHelpbox": (2,),
    "SetPrepScreenMenuItem": (3, 4),
    "StartTalkMsg": (2,),
    "StartTalkMsgExt": (2,),
    "StartArenaDialogue": (0,),
    "StartBoxDialogue": (2,),
    "StartBoxDialogueExt": (2,),
    "StartBoxDialogueDrawText": (0,),
    "DrawBoxDialogueText": (2,),
    "StartHelpoxDirect": (0,),
    "StartBonusClaimHelpBox": (2,),
    "StartPopupHelpBox": (2,),
    "StartSaveMenuPopupHelpBox": (2,),
    "MenuFrozenHelpBox": (1,),
    "StartLockingHelpBox_Unused": (0,),
    "EventText_StartBoxDialogueMsg": (1,),
    "EventText_StartCgTextMsg": (1,),
    "EventText_StartTalkMsg": (1,),
    "StartWmTextMsg": (0,),
    "NewPopup_VerySimple": (0,),
    "NewPopup2_PlanC": (2,),
    "StartBrownTextBox": (0,),
    "StartBrownTextBoxCore": (2,),
    "ChangeClassDescription": (0,),
    "StartPrepMenuDesc": (0,),
    "ParsePrepMenuDescTexts": (0,),
    "PrepItemUseBooster_OnDraw": (3,),
    "SaveMenuDrawSubSelBoxExt": (0,),
}

# Authoritative 1:1 renderer-family classification for every (func, arg_index) in DIRECT_MESSAGE_CALLS.
CALL_ARG_RENDERER_FAMILIES: Mapping[tuple[str, int], str] = {
    ("GetStringFromIndex", 0): "decoder",
    ("GetStringFromIndexInBuffer", 0): "decoder",
    ("GetStringFromIndexInBufferWithLimit", 0): "decoder",
    ("PutSioText", 0): "system",
    ("NewPopup_VerySimple", 0): "system",
    ("NewPopup2_PlanC", 2): "system",
    ("SetPrepScreenMenuItem", 3): "system",
    ("SetPrepScreenMenuItem", 4): "helpbox",
    ("StartHelpBox", 2): "helpbox",
    ("StartHelpBox_Unk", 2): "helpbox",
    ("StartHelpBoxExt_Unk", 2): "helpbox",
    ("StartHelpBoxTextInit", 1): "helpbox",
    ("StartPrepErrorHelpbox", 2): "helpbox",
    ("StartHelpoxDirect", 0): "helpbox",
    ("StartBonusClaimHelpBox", 2): "helpbox",
    ("StartPopupHelpBox", 2): "helpbox",
    ("StartSaveMenuPopupHelpBox", 2): "helpbox",
    ("MenuFrozenHelpBox", 1): "helpbox",
    ("StartLockingHelpBox_Unused", 0): "helpbox",
    ("StartBoxDialogue", 2): "box",
    ("StartBoxDialogueExt", 2): "box",
    ("StartBoxDialogueDrawText", 0): "box",
    ("DrawBoxDialogueText", 2): "box",
    ("EventText_StartBoxDialogueMsg", 1): "box",
    ("StartBrownTextBox", 0): "system",
    ("StartBrownTextBoxCore", 2): "system",
    ("StartPrepMenuDesc", 0): "system",
    ("ParsePrepMenuDescTexts", 0): "system",
    ("PrepItemUseBooster_OnDraw", 3): "system",
    ("SaveMenuDrawSubSelBoxExt", 0): "system",
    ("StartCgText", 4): "cg",
    ("EventText_StartCgTextMsg", 1): "cg",
    ("StartTalkMsg", 2): "talk",
    ("StartTalkMsgExt", 2): "talk",
    ("StartArenaDialogue", 0): "talk",
    ("EventText_StartTalkMsg", 1): "talk",
    ("StartWmTextMsg", 0): "talk",
    ("ChangeClassDescription", 0): "talk",
}

# System consumers that invoke Text_DrawString / PutDrawText on a single row (stops at first [NL]).
SINGLE_LINE_SYSTEM_CALLS: frozenset[tuple[str, int]] = frozenset((
    ("PutSioText", 0),
    ("NewPopup_VerySimple", 0),
    ("NewPopup2_PlanC", 2),
    ("SetPrepScreenMenuItem", 3),
    ("StartBrownTextBox", 0),
    ("StartBrownTextBoxCore", 2),
    ("PrepItemUseBooster_OnDraw", 3),
    ("SaveMenuDrawSubSelBoxExt", 0),
))

# Retained struct fields whose consumers are known System or Talk-helpbox renderers.
HELPBOX_STRUCT_FIELDS: frozenset[tuple[str, str]] = frozenset((
    ("MenuItemDef", "helpMsgId"),
    ("UnitListScreenField", "helpTextId"),
    ("PrepMenuItem", "msg_rtext"),
    ("HelpBoxInfo", "mid"),
    ("HelpBoxProc", "mid"),
))
SYSTEM_STRUCT_FIELDS: frozenset[tuple[str, str]] = frozenset((
    ("MenuItemDef", "nameMsgId"),
    ("UnitListScreenField", "labelString"),
    ("LATeamListConfig", "menuTextId"),
    ("PopupInstruction", "data"),
))
# Tight single-line System pixel caps for retained struct fields whose consumers use fixed
# tile widths (e.g. src/sio_teamlist.c:477 DrawLinkArenaTeamListMenu calls
# PutDrawTextCentered(&gUnk_Sio_7[i], ..., GetStringFromIndex(ptr[i].menuTextId), 7) -> 56px).
SYSTEM_STRUCT_FIELD_WIDTHS: Mapping[tuple[str, str], int] = {
    ("LATeamListConfig", "menuTextId"): 56,
}
# ChoiceEntryInfo.msgid is measured and drawn in Talk font by StartTalkChoice (src/scene.c:1573-1588).
TALK_SINGLE_LINE_STRUCT_FIELDS: frozenset[tuple[str, str]] = frozenset((
    ("ChoiceEntryInfo", "msgid"),
))
ENDING_TITLE_STRUCT_FIELDS: frozenset[tuple[str, str]] = frozenset((
    ("EndingTitleEnt", "titleTextId"),
))
ENDING_BODY_STRUCT_FIELDS: frozenset[tuple[str, str]] = frozenset((
    ("CharacterEndingEnt", "textId"),
))
ENDING_STRUCT_FIELDS: frozenset[tuple[str, str]] = (
    ENDING_TITLE_STRUCT_FIELDS | ENDING_BODY_STRUCT_FIELDS
)
# Item attribute bits matching include/bmitem.h & src/helpbox.c:GetHelpBoxItemInfoKind.
_IA_WEAPON = 0x00000001
_IA_STAFF = 0x00000004
_IA_LOCK_3 = 0x00000400  # 1 << 10 (include/bmitem.h:47; 0x4000 is IA_NEGATE_FLYING)


def _helpbox_rows_for_item_attributes(attributes: int | None) -> int:
    """Return remaining HelpBoxTextScroll rows (3 - pretext_lines) from src/helpbox.c.

    When attributes are unknown (e.g. finite-table assignments to ItemData.descTextId
    without proven item attributes), conservatively enforce 1 description row so weapon
    stat pretext lines cannot index past texts[2] in HelpBoxTextScroll_OnLoop (4927785355).
    """
    if attributes is None:
        return 1
    if attributes & _IA_LOCK_3:
        return 3
    if attributes & _IA_WEAPON:
        return 1
    if attributes & _IA_STAFF:
        return 2
    return 3

_SPECIAL_TRANSFORM_CALLS = frozenset((
    "StartHelpBox",
    "StartHelpBox_Unk",
    "StartHelpBoxExt_Unk",
    "StartHelpBoxTextInit",
    "StartPrepErrorHelpbox",
    "StartHelpoxDirect",
    "StartBonusClaimHelpBox",
    "StartPopupHelpBox",
    "StartSaveMenuPopupHelpBox",
    "MenuFrozenHelpBox",
    "StartLockingHelpBox_Unused",
    "StartBoxDialogue",
    "StartBoxDialogueExt",
    "StartBoxDialogueDrawText",
    "DrawBoxDialogueText",
    "EventText_StartBoxDialogueMsg",
))
# Direct (function, arg_index) pairs whose message ID reaches StringInsertSpecialPrefixByCtrl
# (and not sibling label arguments such as SetPrepScreenMenuItem arg 3).
_SPECIAL_TRANSFORM_CALL_ARGS: frozenset[tuple[str, int]] = frozenset((
    ("SetPrepScreenMenuItem", 4),
))
# Direct active-cache native transform consumers (src/fontgrp.c:717, src/msg.c:1322,1540,1561):
# - GetStringTextBox (under MODERN, ignores its argument and calls StringInsertSpecialPrefixIfNeeded)
#   and StringInsertSpecialPrefixIfNeeded: transform the active GetStringFromIndex cache into
#   buffer3 (0x356) / 0x400 when substitution controls are present (bypassing substitution-free overflow).
# - StringInsertSpecialPrefixByCtrl: ALWAYS copies/transforms the active cache into buffer2 (0x555) /
#   buffer3 (0x356) / 0x400 even without substitution controls.
# - StrInsertTact: ALWAYS copies/transforms the active cache into buffer4/buffer5 (0x100) / 0x400
#   even without [Tact].
_CACHE_TRANSFORM_CONSUMERS_RE = re.compile(
    r"(?<!\.)(?<!->)\b("
    r"GetStringTextBox"
    r"|StringInsertSpecialPrefixIfNeeded"
    r"|StringInsertSpecialPrefixByCtrl"
    r"|StrInsertTact"
    r")\s*\("
)
_MSG_CACHE_WRITE_RE = re.compile(r"(?<!\.)(?<!->)\b(GetStringFromIndex)\s*\(")
# StartCgText / EventText_StartCgTextMsg call StringInsertSpecialPrefixByCtrl only when DoesStringContainTact() succeeds (src/cgtext.c:608,671).
_CONDITIONAL_SPECIAL_TRANSFORM_CALLS = frozenset(("StartCgText", "EventText_StartCgTextMsg"))
_CG_START_CALL_RE = re.compile(r"\b(StartCgText|EventText_StartCgTextMsg)\s*\(")
_CG_END_CALL_RE = re.compile(r"\b(EndCgText|Proc_End|Proc_EndEach)\s*\(")
_CG_PROC_GOTO_RE = re.compile(r"\b(Proc_Goto|Proc_GotoScript)\s*\(")
_CG_PRIMITIVE_NAMES = frozenset((
    "StartCgText",
    "EventText_StartCgTextMsg",
    "EndCgText",
    "CgTextExists",
    "FadeOutCgText",
    "SetCgTextFlags",
    "SetCgTextFlag",
    "ClearCgTextFlag",
    "GetCgTextFlags",
))


def _parse_cg_call_geometry(
    func_name: str,
    raw_args: Sequence[str],
    eval_finite_int_expr: Any,
) -> tuple[int | None, int | None, bool, str | None]:
    """Return (viewport_px, box_height, auto_size, unresolved) for StartCgText/EventText_StartCgTextMsg."""
    cg_viewport_px: int | None = None
    cg_viewport_unresolved: str | None = None
    cg_auto_size: bool = False
    cg_box_height: int | None = None
    if func_name == "StartCgText" and len(raw_args) > 2:
        def _to_s8(v: int) -> int:
            b = v & 0xFF
            return b - 0x100 if (b & 0x80) else b

        raw_w_vals = eval_finite_int_expr(raw_args[2])
        raw_h_vals = (
            eval_finite_int_expr(raw_args[3]) if len(raw_args) > 3 else None
        )
        # StartCgText stores width/height into s8 boxWidth/boxHeight (include/cgtext.h,
        # src/cgtext.c:651-652) before CgText_Init checks `< 0` and initializes
        # `for (i = 0; i <= boxHeight / 2; i++) InitSpriteText(proc->pTexts[i])`
        # over the 6-entry gCgTextSt.texts[6] array (src/cgtext.c:356-358).
        width_vals = [_to_s8(w) for w in raw_w_vals] if raw_w_vals is not None else None
        height_vals = [_to_s8(h) for h in raw_h_vals] if raw_h_vals is not None else None
        all_auto_width = bool(width_vals) and all(w < 0 for w in width_vals)
        all_auto_height = bool(height_vals) and all(h < 0 for h in height_vals)
        any_auto_height = bool(height_vals) and any(h < 0 for h in height_vals)
        fixed_heights = [h for h in (height_vals or ()) if h >= 0]
        if not all_auto_width and height_vals is None and len(raw_args) > 3:
            cg_viewport_unresolved = f"height {raw_args[3].strip()}"
        elif not all_auto_width and height_vals is not None and any(
            h >= 0 and (h // 2) >= 6 for h in height_vals
        ):
            cg_viewport_unresolved = (
                f"height {raw_args[3].strip()} (exceeds 6-slot CgTextSt.texts capacity)"
            )
        elif all_auto_height:
            cg_viewport_px = _CG_AUTO_MAX_PIXELS
            cg_auto_size = True
        elif width_vals is None or any(w == 0 for w in width_vals):
            cg_viewport_unresolved = raw_args[2].strip()
        elif any(w > _CG_FIXED_MAX_TILES for w in width_vals):
            cg_viewport_unresolved = (
                f"width {raw_args[2].strip()} (exceeds {_CG_FIXED_MAX_TILES}-tile/240px "
                "CG viewport and u8 Text.x capacity)"
            )
        else:
            cand_px = [w * 8 for w in width_vals if w > 0]
            if any(w < 0 for w in width_vals) or any_auto_height:
                cand_px.append(_CG_AUTO_MAX_PIXELS)
                cg_auto_size = True
            if cand_px:
                cg_viewport_px = min(cand_px)
            else:
                cg_viewport_unresolved = raw_args[2].strip()
            if fixed_heights and not all_auto_width:
                cg_box_height = min(fixed_heights)
    elif func_name == "EventText_StartCgTextMsg":
        # EventText_StartCgTextMsg invokes StartCgText with width=0x14 (160px), boxHeight=4 (src/eventscr.c:971).
        cg_viewport_px = 160
        cg_box_height = 4
    return cg_viewport_px, cg_box_height, cg_auto_size, cg_viewport_unresolved


def _is_proccmd_array_type(dies: Mapping[int, dict[str, Any]], type_off: int) -> bool:
    """Return True when DWARF type_off is an array of 8-byte `struct ProcCmd`."""
    cur: int | None = type_off
    seen: set[int] = set()
    while cur is not None and cur in dies and cur not in seen:
        seen.add(cur)
        td = dies[cur]
        if td["tag"] in ("DW_TAG_const_type", "DW_TAG_volatile_type", "DW_TAG_typedef"):
            cur = _die_type_ref(dies, td)
            continue
        break
    if cur is None or cur not in dies or dies[cur]["tag"] != "DW_TAG_array_type":
        return False
    elem: int | None = _die_type_ref(dies, dies[cur])
    seen_e: set[int] = set()
    while elem is not None and elem in dies and elem not in seen_e:
        seen_e.add(elem)
        ed = dies[elem]
        if ed["tag"] in ("DW_TAG_const_type", "DW_TAG_volatile_type", "DW_TAG_typedef"):
            elem = _die_type_ref(dies, ed)
            continue
        break
    if elem is None or elem not in dies or dies[elem]["tag"] != "DW_TAG_structure_type":
        return False
    return _die_name(dies, dies[elem]) == "ProcCmd" and _type_byte_size(dies, elem) == 8
# include/popup.h enum popup_opcode_index: POPUP_OP_MSG == 6 stores a message ID in PopupInstruction.data.
_POPUP_OP_MSG = 6
_SPECIAL_TRANSFORM_FIELDS = frozenset((
    "descTextId",
    "useDescTextId",
    "helpTextId",
    "help_text_id",
    "helpMsgId",
    "msg_rtext",
    "mid",
))

# Wrapper functions whose message IDs are derived from a base ID plus a
# finite compiled offset table (e.g. StartShopDialogue + gShopDialogueOffsetLut).
WRAPPER_OFFSET_CALLS: Mapping[str, tuple[int, str]] = {
    "StartShopDialogue": (0, "gShopDialogueOffsetLut"),
}

# Typed integer struct fields that hold FE8 gameplay message IDs (excluding
# ExpansionMsgId fields, which belong to the separate expansion UI registry).
MESSAGE_FIELD_NAMES: frozenset[str] = frozenset((
    "nameTextId",
    "nameMsgId",
    "descTextId",
    "useDescTextId",
    "helpTextId",
    "helpMsgId",
    "textId",
    "msgId",
    "msgid",
    "messageId",
    "mid",
    "labelString",
    "menuTextId",
    "msg_rtext",
    "itemName",
    "goalWindowTextId",
    "goalTextId",
    "labelTextId",
    "optionTextId",
    "details",
    "msg",
    "chapTitleTextId",
    "chapTitleTextIdInHectorStory",
    "statusObjectiveTextId",
    "titleTextId",
    "divinationTextIdBeginning",
    "divinationTextIdEnding",
    "divinationTextIdInEliwoodStory",
    "divinationTextIdInHectorStory",
))

# Non-gameplay typedefs that must never be validated against MSG_COUNT.
_EXCLUDED_TYPEDEFS: frozenset[str] = frozenset(("ExpansionMsgId",))

# MenuItemDef.onDraw callbacks that interpret nameMsgId/helpMsgId as ExpansionMsgId
# or ExpansionLocaleId, not gameplay MSG_* indices (src/bmmenu.c, src/debugtools_*.c,
# src/expansion_language_menu.c).
_EXPANSION_MENU_DRAW_FUNCS: frozenset[str] = frozenset((
    "ExpansionMapMenuItem_Draw",
    "ExpansionLanguageMenu_RowDraw",
    "DebugToolsTools_LocalizedMenuItemDraw",
    "DebugToolsUnit_ReadOnlyMenuItemDraw",
    "DebugToolsUnit_ValueMenuItemDraw",
    "DebugToolsHub_BuiltinActionRowDraw",
))

# Known globally defined integer offset/message tables exported across units.
_GLOBAL_TRACKED_ARRAYS: frozenset[str] = frozenset((
    "gShopDialogueOffsetLut",
    "gPrepFortuneSubMenuTextIds",
    "gLinkArenaStatusMsg",
))

_EVENT_TYPEDEFS: frozenset[str] = frozenset(("EventScr", "EventListScr"))
_ALL_CALL_NAMES: frozenset[str] = (
    frozenset(DIRECT_MESSAGE_CALLS) | frozenset(WRAPPER_OFFSET_CALLS)
)

_DIE_HEADER_RE = re.compile(
    r"^\s*<(?P<depth>\d+)><(?P<offset>[0-9a-fA-F]+)>:\s*Abbrev Number:\s*\d+\s*\((?P<tag>DW_TAG_\w+)\)"
)
_DIE_ATTR_RE = re.compile(
    r"^\s*<(?P<offset>[0-9a-fA-F]+)>\s+(?P<attr>DW_AT_\w+)\s*:\s*(?P<value>.*)$"
)
_REF_OFFSET_RE = re.compile(r"<0x([0-9a-fA-F]+)>")
_DW_OP_ADDR_RE = re.compile(r"DW_OP_addr:\s*(?:0x)?([0-9a-fA-F]+)")
_INT_LITERAL_RE = re.compile(r"^-?(?:0[xX][0-9A-Fa-f]+|[0-9]+)$")
_CALL_NAME_RE = re.compile(
    r"(?<!\.)(?<!->)\b(" + "|".join(sorted(_ALL_CALL_NAMES)) + r")\s*\("
)


def _is_member_qualified_callee(text: str, pos: int) -> bool:
    """Return True when the callee at `pos` is member-qualified (`.fn` or `->fn`)."""
    idx = pos - 1
    while idx >= 0 and text[idx].isspace():
        idx -= 1
    if idx < 0:
        return False
    if text[idx] == ".":
        return not (idx >= 2 and text[idx - 2 : idx + 1] == "...")
    return text[idx] == ">" and idx >= 1 and text[idx - 1] == "-"


_CONTROL_OR_NONVAR_PREFIX_RE = re.compile(
    r"^\s*(?:typedef|return|if|else|while|for|switch|case|default|goto|do)\b"
)
_EXTERN_FUNC_DECL_RE = re.compile(
    r"^\s*extern\s+(?:(?!\(\s*\*).)*?\b([A-Za-z_]\w*)\s*\([^;]*\)\s*;\s*$"
)
_DECL_NONCALL_PREFIX_RE = re.compile(r"^\s*(?:extern|typedef)\b")
_TRAILING_QUAL_STAR_RE = re.compile(
    r"(?:\s*(?:\*|\b(?:const|volatile|restrict)\b))+\s*$"
)
_LEADING_QUAL_STAR_RE = re.compile(
    r"^(?:\*|\b(?:const|volatile|restrict)\b|\s)+"
)
_FNPTR_PAREN_STAR_RE = re.compile(r"\(\s*\*")
_TRAILING_IDENT_RE = re.compile(r"\b([A-Za-z_]\w*)\s*$")
_PLAIN_IDENT_RE = re.compile(r"[A-Za-z_]\w*")
_LABEL_OR_CASE_RE = re.compile(
    r"(?:^|[;{}])\s*(?:<[^>]+>|[A-Za-z_]\w*|case\b[^:]*|default)\s*:(?!:)",
    re.MULTILINE,
)
_LOCAL_SCALAR_DECL_RE = re.compile(
    r"^\s*(?:const\s+|volatile\s+|register\s+|static\s+|unsigned\s+|signed\s+)*"
    r"(?:int|short|long|char|s8|u8|s16|u16|s32|u32|int8_t|uint8_t|int16_t|uint16_t|int32_t|uint32_t|size_t|ssize_t)\s+"
    r"([A-Za-z_]\w*)\b"
)
_LOCAL_STRUCT_INIT_RE = re.compile(
    r"\b(?:struct|union)\s+([A-Za-z_]\w*)\s+(?:(?:const|volatile|restrict)\s+)*([A-Za-z_][\w.]*)\s*((?:\[[^\]]*\]\s*)*)=\s*\{"
)
_BARE_NONCALL_IDENT_RE = re.compile(r"(?<![.\w>])\b([A-Za-z_]\w*)\b(?!\s*\()")


def _extract_local_fnptr_decl_name(line: str) -> str | None:
    """Extract the variable name from a local function-pointer declaration line.

    Supports both GCC `-fdump-tree-original` syntax (`char * (*<T2d0>) (int) name = cb;`,
    `char * (*MsgFn) (int) * name[2] = ...;`) and raw C declarator syntax
    (`char *(*name)(int) = cb;`, `char *(*(*name)(int))(int) = 0;`).
    """
    stripped = line.strip()
    if (
        not stripped
        or stripped.startswith((";;", "#", "{", "}", "("))
        or _CONTROL_OR_NONVAR_PREFIX_RE.match(stripped)
        or not _FNPTR_PAREN_STAR_RE.search(stripped)
    ):
        return None
    lhs = stripped
    depth = 0
    bdepth = 0
    for idx, ch in enumerate(stripped):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "[":
            bdepth += 1
        elif ch == "]":
            bdepth = max(0, bdepth - 1)
        elif ch == "=" and depth == 0 and bdepth == 0:
            if idx + 1 < len(stripped) and stripped[idx + 1] == "=":
                return None
            if idx > 0 and stripped[idx - 1] in "!<>+-*/%&|^":
                return None
            lhs = stripped[:idx].rstrip()
            break
    else:
        if not lhs.endswith(";"):
            return None
        lhs = lhs[:-1].rstrip()
    if not lhs:
        return None

    # Form 1 (GCC -fdump-tree-original): `<type> (*<Txxx>|*Typedef) (<params>) [*|qual]* <name>[dims]*`
    if not lhs.endswith(")"):
        tail = lhs
        while tail.endswith("]"):
            lb = tail.rfind("[")
            if lb < 0:
                break
            tail = tail[:lb].rstrip()
        m_name = _TRAILING_IDENT_RE.search(tail)
        if m_name is not None:
            vname = m_name.group(1)
            before_name = tail[: m_name.start()].rstrip()
            before_q = _TRAILING_QUAL_STAR_RE.sub("", before_name)
            if (
                before_q.endswith(")")
                and vname not in _C_KEYWORDS
                and _FNPTR_PAREN_STAR_RE.search(before_q)
            ):
                return vname

    # Form 2 (raw C declarator syntax): `<ret-type> (*[qual]* <name>[dims]*) (<params>)`
    if lhs.endswith(")"):
        first_lp = lhs.find("(")
        if first_lp <= 0:
            return None
        prefix = lhs[:first_lp].strip()
        if not prefix or not (prefix[0].isalpha() or prefix[0] == "_"):
            return None
        cur = lhs[first_lp:]
        while cur.startswith("("):
            close_p = _matching_paren(cur, 0)
            if close_p is None:
                return None
            inner = cur[1:close_p].strip()
            after = cur[close_p + 1 :].strip()
            while after.startswith("["):
                rb = after.find("]")
                if rb < 0:
                    return None
                after = after[rb + 1 :].strip()
            if not after.startswith("(") or not inner.startswith("*"):
                return None
            inner = _LEADING_QUAL_STAR_RE.sub("", inner)
            while inner.endswith("]"):
                lb = inner.rfind("[")
                if lb < 0:
                    break
                inner = inner[:lb].rstrip()
            if _PLAIN_IDENT_RE.fullmatch(inner) and inner not in _C_KEYWORDS:
                return inner
            if "(" in inner:
                cur = inner[inner.find("(") :]
            else:
                return None
    return None


def _iter_engine_call_matches(
    pattern: re.Pattern[str],
    block: str,
    masked_block: str,
    *,
    is_shadowed: Any = None,
):
    """Yield `(match, open_idx, close_idx)` for unqualified, unshadowed engine calls in a tree-original block."""
    for match in pattern.finditer(masked_block):
        if _is_member_qualified_callee(masked_block, match.start()):
            continue
        line_start = masked_block.rfind("\n", 0, match.start()) + 1
        prefix = masked_block[line_start : match.start()]
        if prefix.lstrip().startswith(";;") or _DECL_NONCALL_PREFIX_RE.match(prefix):
            continue
        if is_shadowed is not None and is_shadowed(match.start(), match.group(1)):
            continue
        open_idx = match.end() - 1
        close_idx = _matching_paren(block, open_idx)
        if close_idx is None:
            continue
        line_end = masked_block.find("\n", close_idx + 1)
        after = masked_block[close_idx + 1 : None if line_end < 0 else line_end]
        if line_start == match.start() or (
            not prefix.startswith(" ")
            and not after.strip().startswith((";", ",", ")", "&&", "||"))
        ):
            continue
        yield match, open_idx, close_idx
_LOCAL_DECL_STRUCT_RE = re.compile(
    r"\b(?:struct|union)\s+([A-Za-z_]\w*)\s+(\*\s*)?([A-Za-z_]\w*)\b"
)
_LOCAL_VAR_ASSIGN_RE = re.compile(
    r"\b([A-Za-z_]\w*)\s*(?:\.|->)\s*("
    + "|".join(sorted(MESSAGE_FIELD_NAMES))
    + r")\s*=\s*(-?(?:0[xX][0-9A-Fa-f]+|[0-9]+))\b(?!B)"
)
_LOCAL_INIT_FIELD_RE = re.compile(
    r"\.("
    + "|".join(sorted(MESSAGE_FIELD_NAMES))
    + r")\s*=\s*(-?(?:0[xX][0-9A-Fa-f]+|[0-9]+))\b(?!B)"
)
_LEADING_CAST_RE = re.compile(r"^\s*\([^()]*\)\s*")
_OPT_FLAG_RE = re.compile(r"^-O(?:[0-3sgz]|fast)?$")
_EXCLUDED_GLOBAL_ARRAYS: frozenset[str] = frozenset((
    "gMsgHuffmanTable",
    "gMsgHuffmanTableRoot",
    "gEventSlots",
    "gEventSlotQueue",
))


def load_compile_context(path: Path) -> CompileContext:
    try:
        context = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CompiledInputError(
            f"{path}: selected compilation context is unreadable or malformed: {error}"
        ) from error
    if (not isinstance(context, dict) or type(context.get("schema_version")) is not int
            or context["schema_version"] != 1 or context.get("kind") != "fe8-selected-text-inputs"
            or not isinstance(context.get("source_root"), str)
            or not Path(context["source_root"]).is_absolute()
            or not isinstance(context.get("linker"), str) or not context["linker"]
            or not isinstance(context.get("units"), list) or not context["units"]):
        raise CompiledInputError(f"{path}: invalid selected compilation context")
    units: list[CompileUnit] = []
    names = set()
    objects = set()
    for unit in context["units"]:
        if (not isinstance(unit, dict) or any(
                not isinstance(unit.get(field), str) or not unit[field]
                for field in ("logical_source", "selected_source", "compiler_input", "object"))
                or not isinstance(unit.get("compiler_argv"), list)
                or any(not isinstance(argument, str) for argument in unit["compiler_argv"])
                or not isinstance(unit.get("preprocessor_argv", []), list)
                or any(not isinstance(argument, str)
                       for argument in unit.get("preprocessor_argv", []))):
            raise CompiledInputError(f"{path}: invalid selected compilation unit")
        name = unit["logical_source"]
        argv = unit["compiler_argv"]
        if (name in names or unit["object"] in objects or argv.count("-c") != 1 or len(argv) < 5
                or not argv[0]
                or argv[-2:] != ["-o", unit["object"]]
                or argv.index("-c") >= len(argv) - 2
                or argv[argv.index("-c") + 1] != unit["compiler_input"]):
            raise CompiledInputError(f"{path}: ambiguous selected compilation unit {name}")
        names.add(name)
        objects.add(unit["object"])
        units.append({
            "logical_source": name, "selected_source": unit["selected_source"],
            "compiler_input": unit["compiler_input"], "object": unit["object"],
            "compiler_argv": argv, "preprocessor_argv": unit.get("preprocessor_argv", []),
        })
    return {
        "source_root": context["source_root"], "linker": context["linker"], "units": units,
    }


def observation_path_for_unit(unit: CompileUnit, *, observations_dir: Path | None = None) -> Path:
    obj = Path(unit["object"])
    if observations_dir is not None:
        rel = Path(unit["logical_source"]).with_suffix(".textobs.json")
        return Path(observations_dir) / rel
    return obj.with_suffix(".textobs.json")


def _select_readelf(unit: CompileUnit, linker: str | None = None) -> str:
    candidates: list[str] = []
    for tool in (unit["compiler_argv"][0], linker or ""):
        if not tool:
            continue
        tool_path = Path(tool)
        name = tool_path.name
        for suffix in ("gcc", "cc", "ld"):
            if name.endswith("-" + suffix):
                prefix = name[: -len(suffix)]
                sibling = str(tool_path.with_name(prefix + "readelf"))
                candidates.append(sibling)
    candidates.extend(("arm-none-eabi-readelf", "readelf"))
    for candidate in candidates:
        if os.path.sep in candidate:
            if os.access(candidate, os.X_OK):
                return candidate
        else:
            found = shutil.which(candidate)
            if found:
                return found
    raise CompiledInputError("readelf tool is unavailable for native text observation")


_INCBIN_STUB_MARKER = "__FE8_INCBIN_STUB__"
_INCBIN_STUB_DEFINES: tuple[str, ...] = (
    f"-DINCBIN_U8(...)={_INCBIN_STUB_MARKER}({{0}})",
    f"-DINCBIN_U16(...)={_INCBIN_STUB_MARKER}({{0}})",
    f"-DINCBIN_U32(...)={_INCBIN_STUB_MARKER}({{0}})",
    f"-DINCBIN_S8(...)={_INCBIN_STUB_MARKER}({{0}})",
    f"-DINCBIN_S16(...)={_INCBIN_STUB_MARKER}({{0}})",
    f"-DINCBIN_S32(...)={_INCBIN_STUB_MARKER}({{0}})",
    f"-DINCBIN(...)={_INCBIN_STUB_MARKER}({{0}})",
)
_INCBIN_DECL_RE = re.compile(
    rf"\b([A-Za-z_]\w*)\s*(?:\[[^\]]*\]\s*)*=\s*{_INCBIN_STUB_MARKER}\s*\("
)


def _resolve_incbin_decl_symbol(text: str, marker_pos: int) -> str | None:
    """Resolve the declared symbol owning `= __FE8_INCBIN_STUB__(...)` across trailing attributes/extents."""
    pos = marker_pos - 1
    while pos >= 0 and text[pos].isspace():
        pos -= 1
    if pos < 0 or text[pos] != "=":
        return None
    pos -= 1
    while pos >= 0:
        while pos >= 0 and text[pos].isspace():
            pos -= 1
        if pos < 0 or text[pos] in ";{}":
            return None
        if text[pos] in ")]":
            close_ch = text[pos]
            open_ch = "(" if close_ch == ")" else "["
            depth = 1
            pos -= 1
            while pos >= 0 and depth > 0:
                if text[pos] == close_ch:
                    depth += 1
                elif text[pos] == open_ch:
                    depth -= 1
                pos -= 1
            if depth != 0:
                return None
            # Skip attribute/asm keyword immediately preceding balanced `(...)` (e.g. `__attribute__((...))`).
            if close_ch == ")":
                kw_end = pos + 1
                while pos >= 0 and text[pos].isspace():
                    pos -= 1
                kw_stop = pos + 1
                while pos >= 0 and (text[pos].isalnum() or text[pos] == "_"):
                    pos -= 1
                kw = text[pos + 1 : kw_stop]
                if kw not in ("__attribute__", "__attribute", "__asm__", "__asm", "asm"):
                    pos = kw_end - 1
            continue
        if text[pos].isalnum() or text[pos] == "_":
            end = pos + 1
            while pos >= 0 and (text[pos].isalnum() or text[pos] == "_"):
                pos -= 1
            ident = text[pos + 1 : end]
            if ident in ("const", "volatile", "restrict", "__restrict__", "__restrict"):
                continue
            return ident
        return None
    return None


def _extract_and_strip_incbin_stubs(pre_path: Path) -> set[str]:
    """Record every active symbol whose initializer was stubbed from INCBIN_* and strip the marker."""
    text = pre_path.read_text(encoding="utf-8", errors="replace")
    if _INCBIN_STUB_MARKER not in text:
        return set()
    # Mask preprocessor directive lines (e.g. `-g3 -E` `#define INCBIN_U8(...) __FE8_INCBIN_STUB__({0})`
    # and `#line` markers) with same-length spaces so offsets stay exact while only C code is scanned.
    code_only = re.sub(
        r"(?m)^[ \t]*#[^\n]*",
        lambda m: " " * len(m.group(0)),
        text,
    )
    stubbed: set[str] = set()
    for match in re.finditer(rf"\b{_INCBIN_STUB_MARKER}\s*\(", code_only):
        sym = _resolve_incbin_decl_symbol(code_only, match.start())
        if sym is None:
            raise CompiledInputError(
                f"{pre_path}: cannot resolve owning symbol for INCBIN stubbed declaration"
            )
        stubbed.add(sym)
    cleaned = "".join(
        line
        if line.lstrip().startswith("#")
        else line.replace(f"{_INCBIN_STUB_MARKER}({{0}})", "{0}")
        for line in text.splitlines(keepends=True)
    )
    cleaned_code = re.sub(r"(?m)^[ \t]*#[^\n]*", "", cleaned)
    if _INCBIN_STUB_MARKER in cleaned_code:
        raise CompiledInputError(
            f"{pre_path}: unexpected unstripped INCBIN stub marker"
        )
    # Fabricated `{0}` INCBIN stubs shrink unsized arrays to 1 element and would distort
    # `sizeof(blob)` / `ARRAY_COUNT(blob)` before GCC folds constants (4924688417).
    for sym in sorted(stubbed):
        if re.search(
            rf"\b(?:sizeof|_Alignof|__alignof__|__alignof)\s*(?:\(\s*[^;{{}}()]*\b{re.escape(sym)}\b[^;{{}}()]*\)|\b{re.escape(sym)}\b)",
            cleaned_code,
        ):
            raise CompiledInputError(
                f"{pre_path}: sizeof/alignof over stubbed INCBIN symbol {sym} requires "
                "preprocessed compiler input (cannot admit fabricated array extents)"
            )
    pre_path.write_text(cleaned, encoding="utf-8")
    return stubbed


def _observation_preprocess_command(
    unit: CompileUnit,
    *,
    preprocessed_output: Path,
    source_override: Path | None = None,
    depfile_path: Path | None = None,
    depfile_target: Path | None = None,
    generated_catalog_dir: Path | None = None,
    use_preprocessed: bool = False,
) -> list[str]:
    """Preprocess with the exact selected flags (preserving -O2/-Os/__OPTIMIZE__)."""
    command: list[str] = []
    arguments = iter(unit["compiler_argv"])
    for argument in arguments:
        if argument in ("-MF", "-MQ", "-MT"):
            next(arguments, None)
        elif argument in ("-MMD", "-MD", "-MP"):
            continue
        else:
            command.append(argument)
    compile_idx = command.index("-c")
    command[compile_idx] = "-E"
    extra: list[str] = []
    if source_override is not None:
        command[compile_idx + 1] = str(source_override)
    elif unit["preprocessor_argv"] and not use_preprocessed:
        command[compile_idx + 1] = unit["selected_source"]
        extra.extend(_INCBIN_STUB_DEFINES)
    if generated_catalog_dir is not None:
        extra = ["-iquote", str(Path(generated_catalog_dir).resolve()), *extra]
    if depfile_path is not None:
        target = str(depfile_target or preprocessed_output)
        extra.extend(["-MMD", "-MP", "-MF", str(depfile_path), "-MQ", target])
    command[compile_idx:compile_idx] = extra
    command[-1] = str(preprocessed_output)
    return command


def _observation_compile_preprocessed_command(
    unit: CompileUnit,
    *,
    preprocessed_input: Path,
    object_output: Path,
    tree_dump_output: Path,
) -> list[str]:
    """Compile already-preprocessed .i at -O0 -g2 so static consts & DWARF survive."""
    command: list[str] = []
    arguments = iter(unit["compiler_argv"])
    skip_next = {
        "-MF", "-MQ", "-MT", "-I", "-iquote", "-isystem", "-include",
        "-imacros", "-D", "-U", "-c", "-o",
    }
    for argument in arguments:
        if argument in skip_next:
            next(arguments, None)
            continue
        if (
            argument in ("-MMD", "-MD", "-MP", "-g0", "-g1", "-g2", "-g3", "-g", "-Werror")
            or argument.startswith(("-I", "-D", "-U", "-iquote", "-isystem", "-include", "-M"))
            or _OPT_FLAG_RE.fullmatch(argument)
        ):
            continue
        command.append(argument)
    command.extend([
        "-x", "cpp-output",
        "-O0", "-g2",
        f"-fdump-tree-original={tree_dump_output}",
        "-c", str(preprocessed_input),
        "-o", str(object_output),
    ])
    return command


def _observation_compile_command(
    unit: CompileUnit,
    *,
    source_root: Path,
    object_output: Path,
    tree_dump_output: Path,
    source_override: Path | None = None,
    depfile_path: Path | None = None,
    depfile_target: Path | None = None,
    generated_catalog_dir: Path | None = None,
    use_preprocessed: bool = False,
) -> list[str]:
    del source_root
    return _observation_preprocess_command(
        unit,
        preprocessed_output=object_output,
        source_override=source_override,
        depfile_path=depfile_path,
        depfile_target=depfile_target,
        generated_catalog_dir=generated_catalog_dir,
        use_preprocessed=use_preprocessed,
    )


def load_valid_portrait_ids(repo_root: Path) -> frozenset[int]:
    registry_path = Path(repo_root) / "assets" / "portrait_registry.json"
    try:
        document = json.loads(registry_path.read_text(encoding="utf-8"))
        entries = document["entries"]
        if not isinstance(entries, list) or not entries:
            raise ValueError("entries must be a non-empty list")
        ids = frozenset(int(entry["id"]) for entry in entries)
    except (
        OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError,
    ) as error:
        raise CompiledInputError(
            f"{registry_path}: active portrait registry is missing or invalid: {error}"
        ) from error
    return ids


def _parse_elf32(
    path: Path,
) -> tuple[
    list[dict[str, Any]],
    dict[int, dict[int, tuple[int, str, int, int, int]]],
    list[dict[str, Any]],
    int | None,
]:
    data = Path(path).read_bytes()
    if len(data) < 52 or data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 1:
        raise CompiledInputError(f"{path}: expected 32-bit little-endian ELF object")
    (e_shoff,) = struct.unpack_from("<I", data, 32)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 46)
    shdrs = [
        struct.unpack_from("<10I", data, e_shoff + index * e_shentsize)
        for index in range(e_shnum)
    ]
    shstr_off, shstr_size = shdrs[e_shstrndx][4], shdrs[e_shstrndx][5]
    shstr = data[shstr_off : shstr_off + shstr_size]

    def _cstr(table: bytes, idx: int) -> str:
        end = table.find(b"\x00", idx)
        if end < 0:
            end = len(table)
        return table[idx:end].decode("utf-8", errors="replace")

    sections: list[dict[str, Any]] = []
    debug_info_shndx: int | None = None
    for idx, sh in enumerate(shdrs):
        sh_type, sh_off, sh_size = sh[1], sh[4], sh[5]
        name = _cstr(shstr, sh[0])
        if name == ".debug_info":
            debug_info_shndx = idx
        sections.append({
            "name": name,
            "type": sh_type,
            "flags": sh[2],
            "offset": sh_off,
            "size": sh_size,
            "link": sh[6],
            "info": sh[7],
            "entsize": sh[9],
            "data": b"\x00" * sh_size if sh_type == 8 else data[sh_off : sh_off + sh_size],
        })

    symbols: list[dict[str, Any]] = []
    for sec in sections:
        if sec["type"] == 2:  # SHT_SYMTAB
            strtab = sections[sec["link"]]["data"]
            for pos in range(0, sec["size"], 16):
                st_name, st_val, st_size, st_info, _other, st_shndx = struct.unpack_from(
                    "<IIIBBH", sec["data"], pos
                )
                symbols.append({
                    "name": _cstr(strtab, st_name),
                    "value": st_val,
                    "size": st_size,
                    "type": st_info & 0xF,
                    "bind": st_info >> 4,
                    "shndx": st_shndx,
                })

    relocs: dict[int, dict[int, tuple[int, str, int, int, int]]] = {}
    for sec in sections:
        if sec["type"] in (4, 9):  # SHT_RELA=4, SHT_REL=9
            entsz = sec["entsize"] or (12 if sec["type"] == 4 else 8)
            rmap = relocs.setdefault(sec["info"], {})
            for pos in range(0, sec["size"], entsz):
                r_off, r_info = struct.unpack_from("<II", sec["data"], pos)
                sym_idx = r_info >> 8
                if sym_idx < len(symbols):
                    sym = symbols[sym_idx]
                    rmap[r_off] = (
                        sym_idx, sym["name"], sym["type"], sym["shndx"], sym["value"],
                    )
                else:
                    rmap[r_off] = (sym_idx, "", 0, 0, 0)

    return sections, relocs, symbols, debug_info_shndx


def _parse_dwarf_int(raw: str) -> int | None:
    plus = _DWARF_PLUS_UCONST_RE.search(raw)
    if plus:
        return int(plus.group(1), 10)
    text = raw.strip()
    if text.startswith("("):
        # e.g. "(data1) 16", "(implicit_const) 4", "(uword) 2", "(sdata) 4"
        closing = text.find(")")
        if closing >= 0:
            text = text[closing + 1 :].strip()
    tokens = text.split()
    if not tokens:
        return None
    token = tokens[0].rstrip(",")
    if token.startswith(("0x", "0X")):
        try:
            return int(token, 16)
        except ValueError:
            return None
    if _SIGNED_DEC_INT_RE.fullmatch(token):
        return int(token, 10)
    return None


def _parse_dwarf_string(raw: str) -> str:
    text = raw.strip()
    if "): " in text:
        return text.split("): ", 1)[1].strip()
    if text.startswith("("):
        closing = text.find(")")
        if closing >= 0:
            rest = text[closing + 1 :].strip()
            if rest.startswith(":"):
                rest = rest[1:].strip()
            return rest
    return text


def _parse_dwarf_info(object_path: Path, readelf: str) -> tuple[dict[int, dict[str, Any]], list[int]]:
    result = subprocess.run(
        [readelf, "-W", "--debug-dump=info", str(object_path)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    if result.returncode:
        raise CompiledInputError(
            f"{object_path}: readelf DWARF inspection failed:\n{result.stdout}{result.stderr}"
        )
    dies: dict[int, dict[str, Any]] = {}
    root_children: list[int] = []
    stack: list[tuple[int, int]] = []
    current: dict[str, Any] | None = None

    for line in result.stdout.splitlines():
        header = _DIE_HEADER_RE.match(line)
        if header:
            depth = int(header.group("depth"))
            offset = int(header.group("offset"), 16)
            die: dict[str, Any] = {
                "offset": offset,
                "depth": depth,
                "tag": header.group("tag"),
                "attrs": {},
                "attr_offsets": {},
                "children": [],
            }
            dies[offset] = die
            while stack and stack[-1][0] >= depth:
                stack.pop()
            if stack:
                dies[stack[-1][1]]["children"].append(offset)
            else:
                root_children.append(offset)
            stack.append((depth, offset))
            current = die
            continue
        if current is not None:
            attr_match = _DIE_ATTR_RE.match(line)
            if attr_match:
                attr_name = attr_match.group("attr")
                current["attrs"][attr_name] = attr_match.group("value").strip()
                current["attr_offsets"][attr_name] = int(attr_match.group("offset"), 16)
    return dies, root_children


def _die_ref(die: dict[str, Any], attr: str) -> int | None:
    raw = die["attrs"].get(attr)
    if not raw:
        return None
    match = _REF_OFFSET_RE.search(raw)
    return int(match.group(1), 16) if match else None


def _die_name(dies: Mapping[int, dict[str, Any]], die: dict[str, Any]) -> str | None:
    raw = die["attrs"].get("DW_AT_name")
    if raw is not None:
        return _parse_dwarf_string(raw)
    for link in ("DW_AT_specification", "DW_AT_abstract_origin"):
        target = _die_ref(die, link)
        if target is not None and target in dies:
            name = _die_name(dies, dies[target])
            if name:
                return name
    return None


def _die_type_ref(dies: Mapping[int, dict[str, Any]], die: dict[str, Any]) -> int | None:
    ref = _die_ref(die, "DW_AT_type")
    if ref is not None:
        return ref
    for link in ("DW_AT_specification", "DW_AT_abstract_origin"):
        target = _die_ref(die, link)
        if target is not None and target in dies:
            found = _die_type_ref(dies, dies[target])
            if found is not None:
                return found
    return None


def _unwrap_type(
    dies: Mapping[int, dict[str, Any]], type_offset: int | None
) -> tuple[dict[str, Any] | None, tuple[str, ...]]:
    typedefs: list[str] = []
    seen: set[int] = set()
    offset = type_offset
    while offset is not None and offset in dies and offset not in seen:
        seen.add(offset)
        die = dies[offset]
        tag = die["tag"]
        if tag == "DW_TAG_typedef":
            name = _die_name(dies, die)
            if name:
                typedefs.append(name)
            offset = _die_ref(die, "DW_AT_type")
        elif tag in ("DW_TAG_const_type", "DW_TAG_volatile_type", "DW_TAG_restrict_type"):
            offset = _die_ref(die, "DW_AT_type")
        else:
            return die, tuple(typedefs)
    return None, tuple(typedefs)


def _type_byte_size(dies: Mapping[int, dict[str, Any]], type_offset: int | None) -> int | None:
    die, _ = _unwrap_type(dies, type_offset)
    if die is None:
        return None
    raw = die["attrs"].get("DW_AT_byte_size")
    if raw is not None:
        return _parse_dwarf_int(raw)
    if die["tag"] == "DW_TAG_enumeration_type":
        inner = _die_ref(die, "DW_AT_type")
        if inner is not None:
            return _type_byte_size(dies, inner)
    if die["tag"] == "DW_TAG_array_type":
        elem_size = _type_byte_size(dies, _die_ref(die, "DW_AT_type"))
        if elem_size is None:
            return None
        total = elem_size
        for child_off in die["children"]:
            child = dies[child_off]
            if child["tag"] != "DW_TAG_subrange_type":
                continue
            count = _subrange_count(child)
            if count is None:
                return None
            total *= count
        return total
    return None


def _subrange_count(subrange_die: dict[str, Any]) -> int | None:
    if "DW_AT_count" in subrange_die["attrs"]:
        return _parse_dwarf_int(subrange_die["attrs"]["DW_AT_count"])
    if "DW_AT_upper_bound" in subrange_die["attrs"]:
        upper = _parse_dwarf_int(subrange_die["attrs"]["DW_AT_upper_bound"])
        if upper is not None:
            return upper + 1
    return None


def _scalar_int_spec(
    dies: Mapping[int, dict[str, Any]], type_offset: int | None
) -> tuple[int, bool] | None:
    """Return (byte_size, signed) if type_offset is a scalar integer/enum type."""
    die, typedefs = _unwrap_type(dies, type_offset)
    if die is None or any(name in _EXCLUDED_TYPEDEFS for name in typedefs):
        return None
    tag = die["tag"]
    if tag == "DW_TAG_enumeration_type":
        size = _type_byte_size(dies, die["offset"])
        if size not in (1, 2, 4, 8):
            return None
        inner_off = _die_ref(die, "DW_AT_type")
        if inner_off is not None:
            inner_spec = _scalar_int_spec(dies, inner_off)
            if inner_spec is not None:
                return size, inner_spec[1]
        enc_raw = die["attrs"].get("DW_AT_encoding", "")
        signed = "(signed" in enc_raw and "(unsigned" not in enc_raw
        return size, signed
    if tag != "DW_TAG_base_type":
        return None
    enc_raw = die["attrs"].get("DW_AT_encoding", "")
    # DWARF encodings: 5=signed, 6=signed char, 7=unsigned, 8=unsigned char, 2=boolean
    enc_num = _parse_dwarf_int(enc_raw)
    if enc_num not in (5, 6, 7, 8):
        return None
    size = _parse_dwarf_int(die["attrs"].get("DW_AT_byte_size", ""))
    if size not in (1, 2, 4, 8):
        return None
    return size, enc_num in (5, 6)


def _read_int(raw: bytes, offset: int, size: int, signed: bool) -> int:
    fmt = {
        (1, False): "<B", (1, True): "<b",
        (2, False): "<H", (2, True): "<h",
        (4, False): "<I", (4, True): "<i",
        (8, False): "<Q", (8, True): "<q",
    }[(size, signed)]
    return struct.unpack_from(fmt, raw, offset)[0]


def _has_reloc(rel_offsets: set[int], start: int, size: int) -> bool:
    for off in range(start, start + size):
        if off in rel_offsets:
            return True
    return False


def _collect_struct_fields(
    dies: Mapping[int, dict[str, Any]],
    type_offset: int | None,
    raw: bytes,
    rel_offsets: set[int],
    base_offset: int,
    symbol: str,
    out_fields: list[dict[str, Any]],
    *,
    max_bytes: int,
    array_index: int | None = None,
    array_path: str = "",
    rel_map: Mapping[int, str] | None = None,
) -> None:
    die, typedefs = _unwrap_type(dies, type_offset)
    if die is None or any(name in _EXCLUDED_TYPEDEFS for name in typedefs):
        return
    tag = die["tag"]
    if tag == "DW_TAG_array_type":
        elem_type_off = _die_ref(die, "DW_AT_type")
        elem_size = _type_byte_size(dies, elem_type_off)
        if not elem_size or elem_size <= 0:
            return
        # Check if element type can possibly contain structs (skip pure scalar arrays fast)
        elem_die, _ = _unwrap_type(dies, elem_type_off)
        if elem_die is None or elem_die["tag"] not in (
            "DW_TAG_structure_type", "DW_TAG_union_type", "DW_TAG_array_type"
        ):
            return
        dims: list[int | None] = []
        for child_off in die["children"]:
            child = dies[child_off]
            if child["tag"] == "DW_TAG_subrange_type":
                dims.append(_subrange_count(child))
        total_elems = 1
        for dim in dims:
            if dim is None:
                total_elems = (max_bytes - base_offset) // elem_size
                break
            total_elems *= dim
        multi_dims_valid = len(dims) > 1 and all(
            isinstance(d, int) and d > 0 for d in dims[1:]
        )
        for index in range(max(0, total_elems)):
            elem_off = base_offset + index * elem_size
            if elem_off + elem_size > max_bytes:
                break
            if multi_dims_valid:
                rem = index
                inner_dim = int(dims[-1])
                eff_idx = rem % inner_dim
                rem //= inner_dim
                outer_idxs: list[int] = []
                for d_sz in reversed(dims[1:-1]):
                    outer_idxs.append(rem % int(d_sz))
                    rem //= int(d_sz)
                outer_idxs.append(rem)
                outer_idxs.reverse()
                elem_path = array_path + "".join(f"[{oi}]" for oi in outer_idxs)
            else:
                eff_idx = index
                elem_path = array_path
            if elem_die["tag"] == "DW_TAG_array_type":
                next_path = f"{elem_path}[{eff_idx}]"
                next_idx: int | None = None
            else:
                next_path = elem_path
                next_idx = eff_idx
            _collect_struct_fields(
                dies, elem_type_off, raw, rel_offsets, elem_off, symbol, out_fields,
                max_bytes=elem_off + elem_size,
                array_index=next_idx,
                array_path=next_path,
                rel_map=rel_map,
            )
        return
    if tag not in ("DW_TAG_structure_type", "DW_TAG_union_type"):
        return
    struct_name = _die_name(dies, die) or (typedefs[0] if typedefs else "<anon>")
    if struct_name == "MenuItemDef" and rel_map:
        for child_off in die["children"]:
            child = dies[child_off]
            if child["tag"] != "DW_TAG_member" or "DW_AT_bit_size" in child["attrs"]:
                continue
            if _die_name(dies, child) == "onDraw":
                m_off_raw = child["attrs"].get("DW_AT_data_member_location")
                m_off = _parse_dwarf_int(m_off_raw) if m_off_raw is not None else 0
                if m_off is not None and rel_map.get(base_offset + m_off) in _EXPANSION_MENU_DRAW_FUNCS:
                    return
                break
    if struct_name == "PopupInstruction":
        # include/popup.h: PopupInstruction.data holds a message ID iff opcode == POPUP_OP_MSG (6).
        op_val: int | None = None
        data_val: int | None = None
        data_relocated = False
        for child_off in die["children"]:
            child = dies[child_off]
            if child["tag"] != "DW_TAG_member" or "DW_AT_bit_size" in child["attrs"]:
                continue
            cname = _die_name(dies, child)
            if cname not in ("opcode", "data"):
                continue
            m_off_raw = child["attrs"].get("DW_AT_data_member_location")
            m_off = _parse_dwarf_int(m_off_raw) if m_off_raw is not None else 0
            spec = _scalar_int_spec(dies, _die_ref(child, "DW_AT_type"))
            if m_off is None or spec is None:
                continue
            abs_m = base_offset + m_off
            if abs_m + spec[0] <= max_bytes:
                if _has_reloc(rel_offsets, abs_m, spec[0]):
                    if cname == "data":
                        data_relocated = True
                else:
                    val = _read_int(raw, abs_m, spec[0], spec[1])
                    if cname == "opcode":
                        op_val = val
                    else:
                        data_val = val
        if op_val == _POPUP_OP_MSG:
            if data_relocated:
                out_fields.append({
                    "symbol": symbol,
                    "struct": "PopupInstruction",
                    "field": "data",
                    "value": -1,
                    "unresolved_mutation": f"relocation in {symbol}.data",
                })
            elif data_val is not None:
                out_fields.append({
                    "symbol": symbol,
                    "struct": "PopupInstruction",
                    "field": "data",
                    "value": data_val,
                })
        return
    if struct_name in ("EndingTitleEnt", "CharacterEndingEnt"):
        # Ending tables terminate on pid == 0 (EndingTitleEnt) or type == 0
        # (CharacterEndingEnt), NOT on titleTextId/textId == 0 (src/ending_details.c:822,1110).
        disc_field = "pid" if struct_name == "EndingTitleEnt" else "type"
        for child_off in die["children"]:
            child = dies[child_off]
            if child["tag"] != "DW_TAG_member" or "DW_AT_bit_size" in child["attrs"]:
                continue
            if _die_name(dies, child) != disc_field:
                continue
            m_off_raw = child["attrs"].get("DW_AT_data_member_location")
            m_off = _parse_dwarf_int(m_off_raw) if m_off_raw is not None else 0
            spec = _scalar_int_spec(dies, _die_ref(child, "DW_AT_type"))
            if m_off is not None and spec is not None:
                abs_m = base_offset + m_off
                if abs_m + spec[0] <= max_bytes and not _has_reloc(rel_offsets, abs_m, spec[0]):
                    if _read_int(raw, abs_m, spec[0], spec[1]) == 0:
                        return
    item_number_value: int | None = None
    item_attributes_value: int | None = None
    if struct_name == "ItemData":
        for child_off in die["children"]:
            child = dies[child_off]
            if child["tag"] != "DW_TAG_member" or "DW_AT_bit_size" in child["attrs"]:
                continue
            cname = _die_name(dies, child)
            if cname not in ("number", "attributes"):
                continue
            m_off_raw = child["attrs"].get("DW_AT_data_member_location")
            m_off = _parse_dwarf_int(m_off_raw) if m_off_raw is not None else 0
            spec = _scalar_int_spec(dies, _die_ref(child, "DW_AT_type"))
            if m_off is not None and spec is not None:
                abs_m = base_offset + m_off
                if abs_m + spec[0] <= max_bytes and not _has_reloc(rel_offsets, abs_m, spec[0]):
                    val_read = _read_int(raw, abs_m, spec[0], spec[1])
                    if cname == "number":
                        item_number_value = val_read
                    else:
                        item_attributes_value = val_read
    for child_off in die["children"]:
        child = dies[child_off]
        if child["tag"] != "DW_TAG_member":
            continue
        member_name = _die_name(dies, child)
        member_type_off = _die_ref(child, "DW_AT_type")
        if "DW_AT_bit_size" in child["attrs"]:
            if member_name not in MESSAGE_FIELD_NAMES:
                continue
            _, bf_typedefs = _unwrap_type(dies, member_type_off)
            if any(td in _EXCLUDED_TYPEDEFS for td in bf_typedefs):
                continue
            bit_size = _parse_dwarf_int(child["attrs"].get("DW_AT_bit_size"))
            spec = _scalar_int_spec(dies, member_type_off)
            if bit_size is None or bit_size <= 0 or spec is None:
                raise CompiledInputError(
                    f"{symbol}: message-ID bitfield {struct_name}.{member_name} lacks "
                    "decodable DWARF layout attributes"
                )
            signed_bf = spec[1]
            data_bit_off = _parse_dwarf_int(child["attrs"].get("DW_AT_data_bit_offset"))
            if data_bit_off is not None:
                abs_bit_off = base_offset * 8 + data_bit_off
            else:
                m_off_raw = child["attrs"].get("DW_AT_data_member_location")
                m_off = _parse_dwarf_int(m_off_raw) if m_off_raw is not None else 0
                bit_off = _parse_dwarf_int(child["attrs"].get("DW_AT_bit_offset"))
                byte_sz = _parse_dwarf_int(child["attrs"].get("DW_AT_byte_size")) or spec[0]
                if m_off is None or bit_off is None or byte_sz is None:
                    raise CompiledInputError(
                        f"{symbol}: message-ID bitfield {struct_name}.{member_name} lacks "
                        "decodable DWARF bit offset"
                    )
                # Little-endian ARM DWARF2/3 bit_offset counts from MSB of container.
                abs_bit_off = (base_offset + m_off) * 8 + (byte_sz * 8 - bit_off - bit_size)
            byte_start = abs_bit_off // 8
            byte_end = (abs_bit_off + bit_size + 7) // 8
            if byte_start < 0 or byte_end > max_bytes:
                raise CompiledInputError(
                    f"{symbol}: message-ID bitfield {struct_name}.{member_name} exceeds object bounds"
                )
            if _has_reloc(rel_offsets, byte_start, byte_end - byte_start):
                out_fields.append({
                    "symbol": symbol,
                    "struct": struct_name,
                    "field": member_name,
                    "value": -1,
                    "unresolved_mutation": f"relocation in {symbol}.{member_name}",
                })
            else:
                raw_int = int.from_bytes(raw[byte_start:byte_end], "little")
                bf_val = (raw_int >> (abs_bit_off % 8)) & ((1 << bit_size) - 1)
                if signed_bf and (bf_val & (1 << (bit_size - 1))):
                    bf_val -= 1 << bit_size
                out_fields.append({
                    "symbol": symbol,
                    "struct": struct_name,
                    "field": member_name,
                    "value": bf_val,
                })
            continue
        member_off_raw = child["attrs"].get("DW_AT_data_member_location")
        member_off = _parse_dwarf_int(member_off_raw) if member_off_raw is not None else 0
        if member_off is None:
            continue
        abs_off = base_offset + member_off
        if member_name in MESSAGE_FIELD_NAMES:
            spec = _scalar_int_spec(dies, member_type_off)
            if spec is not None:
                size, signed = spec
                if abs_off + size <= max_bytes:
                    if _has_reloc(rel_offsets, abs_off, size):
                        # Reject address-valued relocations in integer message fields (4925308170).
                        out_fields.append({
                            "symbol": symbol,
                            "struct": struct_name,
                            "field": member_name,
                            "value": -1,
                            "unresolved_mutation": f"relocation in {symbol}.{member_name}",
                        })
                    else:
                        value = _read_int(raw, abs_off, size, signed)
                        entry: dict[str, Any] = {
                            "symbol": symbol,
                            "struct": struct_name,
                            "field": member_name,
                            "value": value,
                        }
                        if struct_name == "ItemData" and member_name == "nameTextId":
                            eff_idx = array_index if array_index is not None else item_number_value
                            if eff_idx is not None:
                                entry["item_index"] = eff_idx
                        elif struct_name == "ItemData" and member_name == "descTextId":
                            eff_idx = array_index if array_index is not None else item_number_value
                            if eff_idx is not None:
                                entry["item_index"] = eff_idx
                            if item_attributes_value is not None:
                                entry["item_attributes"] = item_attributes_value
                        elif struct_name == "ChoiceEntryInfo" and member_name == "msgid":
                            if array_index is not None:
                                entry["array_index"] = array_index
                                entry["array_path"] = array_path
                                elem_sz = _type_byte_size(dies, type_offset) or 8
                                entry["array_base_offset"] = base_offset - array_index * elem_sz
                        out_fields.append(entry)
                continue
            member_size = _type_byte_size(dies, member_type_off)
            if member_size is not None and abs_off + member_size <= max_bytes:
                shifted_rel = {
                    off - abs_off
                    for off in rel_offsets
                    if abs_off <= off < abs_off + member_size
                }
                field_arr_reloc: list[bool] = []
                arr_vals = _extract_integer_array(
                    dies,
                    member_type_off,
                    raw[abs_off : abs_off + member_size],
                    shifted_rel,
                    allow_byte_elements=True,
                    has_reloc_out=field_arr_reloc,
                )
                if arr_vals is not None:
                    if field_arr_reloc:
                        out_fields.append({
                            "symbol": symbol,
                            "struct": struct_name,
                            "field": member_name,
                            "value": -1,
                            "unresolved_mutation": f"relocation in {symbol}.{member_name}",
                        })
                    for idx, value in enumerate(arr_vals):
                        out_fields.append({
                            "symbol": symbol,
                            "struct": struct_name,
                            "field": f"{member_name}[{idx}]",
                            "value": value,
                        })
                    continue
        # Recurse into nested structs/arrays/unions (forwarding rel_map so embedded
        # MenuItemDef rows preserve their onDraw expansion-UI callback recognition).
        member_size = _type_byte_size(dies, member_type_off)
        if member_size is not None and abs_off + member_size <= max_bytes:
            cur_prefix = (
                f"{array_path}[{array_index}]" if array_index is not None else array_path
            )
            child_path = (
                f"{cur_prefix}.{member_name}"
                if (cur_prefix and member_name)
                else (member_name or cur_prefix)
            )
            _collect_struct_fields(
                dies, member_type_off, raw, rel_offsets, abs_off, symbol, out_fields,
                max_bytes=abs_off + member_size,
                array_path=child_path,
                rel_map=rel_map,
            )


def _event_array_typedef(dies: Mapping[int, dict[str, Any]], type_offset: int | None) -> str | None:
    die, typedefs = _unwrap_type(dies, type_offset)
    for name in typedefs:
        if name in _EVENT_TYPEDEFS:
            return name
    if die is not None and die["tag"] == "DW_TAG_array_type":
        _, elem_typedefs = _unwrap_type(dies, _die_ref(die, "DW_AT_type"))
        for name in elem_typedefs:
            if name in _EVENT_TYPEDEFS:
                return name
    return None


def _is_event_array_type(dies: Mapping[int, dict[str, Any]], type_offset: int | None) -> bool:
    return _event_array_typedef(dies, type_offset) is not None


# Exact word lengths from src/eventinfo.c:gEventListCmdInfoTable.
_EVENT_LIST_CMD_WORD_LENGTHS: Mapping[int, int] = {
    0x00: 1,
    0x01: 3, 0x02: 3, 0x03: 4, 0x04: 4, 0x05: 3, 0x06: 3, 0x07: 3, 0x08: 3,
    0x09: 3, 0x0A: 3, 0x0B: 3, 0x0C: 3, 0x0D: 3, 0x0E: 3, 0x0F: 4, 0x10: 4,
}


def _is_valid_event_list_table(words: Sequence[int], rel_map: Mapping[int, str]) -> bool:
    """Return True iff words form a valid FE8U EventListScr trigger table ending in END_MAIN."""
    pos = 0
    while pos < len(words):
        if (pos * 4) in rel_map:
            return False
        cmd_id = words[pos] & 0xFFFF
        wlen = _EVENT_LIST_CMD_WORD_LENGTHS.get(cmd_id)
        if wlen is None or pos + wlen > len(words):
            return False
        pos += wlen
        if cmd_id == 0x00:
            return all(
                words[k] == 0 and (k * 4) not in rel_map
                for k in range(pos, len(words))
            )
    return False


def _extract_integer_array(
    dies: Mapping[int, dict[str, Any]],
    type_offset: int | None,
    raw: bytes,
    rel_offsets: set[int],
    *,
    allow_byte_elements: bool = False,
    has_reloc_out: list[bool] | None = None,
) -> list[int] | None:
    die, _ = _unwrap_type(dies, type_offset)
    if die is None or die["tag"] != "DW_TAG_array_type":
        return None
    elem_off = _die_ref(die, "DW_AT_type")
    # Unwrap nested array dimensions (e.g. int arr[3][2])
    while True:
        elem_die, _ = _unwrap_type(dies, elem_off)
        if elem_die is not None and elem_die["tag"] == "DW_TAG_array_type":
            elem_off = _die_ref(elem_die, "DW_AT_type")
        else:
            break
    spec = _scalar_int_spec(dies, elem_off)
    if spec is None:
        return None
    size, signed = spec
    if size < 2 and not allow_byte_elements:
        # Ignore unreferenced byte/char arrays (strings/graphics/flag tables);
        # preserve byte-sized tables when explicitly referenced by a message consumer.
        return None
    if size == 1:
        # Deduplicate byte tables to at most 256 unique byte values so arbitrarily
        # large cross-unit byte tables (>4096 B) stay compact and lossless.
        seen_bytes: set[int] = set()
        for off in range(0, len(raw)):
            if off in rel_offsets:
                if has_reloc_out is not None:
                    has_reloc_out.append(True)
                continue
            seen_bytes.add(_read_int(raw, off, 1, signed))
        return sorted(seen_bytes)
    values: list[int] = []
    for off in range(0, len(raw) - (len(raw) % size), size):
        if _has_reloc(rel_offsets, off, size):
            if has_reloc_out is not None:
                has_reloc_out.append(True)
            continue
        values.append(_read_int(raw, off, size, signed))
    return values


def _array_elem_int_spec(
    dies: Mapping[int, dict[str, Any]],
    type_offset: int | None,
) -> tuple[int, bool] | None:
    die, _ = _unwrap_type(dies, type_offset)
    if die is None or die["tag"] != "DW_TAG_array_type":
        return None
    elem_off = _die_ref(die, "DW_AT_type")
    while True:
        elem_die, _ = _unwrap_type(dies, elem_off)
        if elem_die is not None and elem_die["tag"] == "DW_TAG_array_type":
            elem_off = _die_ref(elem_die, "DW_AT_type")
        else:
            break
    return _scalar_int_spec(dies, elem_off)


def _collect_member_integer_arrays(
    dies: Mapping[int, dict[str, Any]],
    type_offset: int | None,
    raw: bytes,
    rel_offsets: set[int],
    base_offset: int,
    prefix: str,
    out_arrays: dict[str, list[int]],
    out_reloc: set[str],
    out_specs: dict[str, tuple[int, bool]],
    *,
    referenced_arrays: set[str],
    max_bytes: int | None = None,
) -> None:
    """Recursively extract finite integer-array members of struct/union/array-of-struct symbols (4927398506)."""
    if max_bytes is None:
        max_bytes = len(raw)
    die, _ = _unwrap_type(dies, type_offset)
    if die is None:
        return
    if die["tag"] == "DW_TAG_array_type":
        elem_type_off = _die_ref(die, "DW_AT_type")
        elem_die, _ = _unwrap_type(dies, elem_type_off)
        if elem_die is None or elem_die["tag"] not in ("DW_TAG_structure_type", "DW_TAG_union_type", "DW_TAG_array_type"):
            return
        elem_size = _type_byte_size(dies, elem_type_off)
        if not elem_size or elem_size <= 0:
            return
        count = (max_bytes - base_offset) // elem_size
        elem_prefix = f"{prefix}[]"
        for idx in range(count):
            elem_off = base_offset + idx * elem_size
            if elem_off + elem_size > max_bytes:
                break
            sub_arrays: dict[str, list[int]] = {}
            sub_reloc: set[str] = set()
            sub_specs: dict[str, tuple[int, bool]] = {}
            _collect_member_integer_arrays(
                dies,
                elem_type_off,
                raw,
                rel_offsets,
                elem_off,
                elem_prefix,
                sub_arrays,
                sub_reloc,
                sub_specs,
                referenced_arrays=referenced_arrays,
                max_bytes=elem_off + elem_size,
            )
            for k, vals in sub_arrays.items():
                out_arrays.setdefault(k, []).extend(vals)
            out_reloc.update(sub_reloc)
            out_specs.update(sub_specs)
        return
    if die["tag"] not in ("DW_TAG_structure_type", "DW_TAG_union_type"):
        return
    for child_off in die["children"]:
        child = dies.get(child_off)
        if child is None or child["tag"] != "DW_TAG_member":
            continue
        member_name = _die_name(dies, child)
        if not member_name:
            continue
        member_type_off = _die_ref(child, "DW_AT_type")
        if member_type_off is None:
            continue
        member_off_raw = child["attrs"].get("DW_AT_data_member_location")
        member_off = _parse_dwarf_int(member_off_raw) if member_off_raw is not None else 0
        if member_off is None:
            continue
        abs_off = base_offset + member_off
        member_size = _type_byte_size(dies, member_type_off)
        if not member_size or member_size <= 0 or abs_off + member_size > max_bytes:
            continue
        full_name = f"{prefix}.{member_name}"
        shifted_rel = {
            off - abs_off
            for off in rel_offsets
            if abs_off <= off < abs_off + member_size
        }
        m_reloc: list[bool] = []
        vals = _extract_integer_array(
            dies,
            member_type_off,
            raw[abs_off : abs_off + member_size],
            shifted_rel,
            allow_byte_elements=True,
            has_reloc_out=m_reloc,
        )
        if vals is not None:
            out_arrays[full_name] = vals
            if m_reloc:
                out_reloc.add(full_name)
            spec = _array_elem_int_spec(dies, member_type_off)
            if spec is not None:
                out_specs[full_name] = spec
            continue
        _collect_member_integer_arrays(
            dies,
            member_type_off,
            raw,
            rel_offsets,
            abs_off,
            full_name,
            out_arrays,
            out_reloc,
            out_specs,
            referenced_arrays=referenced_arrays,
            max_bytes=abs_off + member_size,
        )


# Always prefer selected compiled EventScr IR over name-based summaries.
_BUILTIN_EVENT_CALLS: frozenset[str] = frozenset()
_TRACKED_EVENT_SLOTS: frozenset[int] = frozenset(range(1, 0xE))
# Opcodes from src/eventscr.c that overwrite gEventSlots[0xC] or gEventSlots[0xD]
# (0x0F Event0F_CounterOps and 0x3C Event3C_MoveCursor write 0xC only on sub == 0;
# world-map 0x80..0xCF never write slots).
_SLOT_C_WRITE_CMDS: frozenset[int] = frozenset((0x03, 0x04, 0x19, 0x1D, 0x2E, 0x33, 0x36))
_SLOT_D_WRITE_CMDS: frozenset[int] = frozenset((0x07,))
_WIDENED_SLOT = -1
_MAX_LOOP_SLOT_VALUES = 256
_MAX_EVENT_CALL_DEPTH = 8


def _eval_event_branch(sub: int, v1: Any, v2: Any) -> bool | None:
    """Evaluate Event0C_Branch (src/eventscr.c:381-435) when both operands are known constants."""
    if (
        not isinstance(v1, int)
        or not isinstance(v2, int)
        or v1 == _WIDENED_SLOT
        or v2 == _WIDENED_SLOT
    ):
        return None
    a = v1 - 0x100000000 if (v1 & 0x80000000) else v1
    b = v2 - 0x100000000 if (v2 & 0x80000000) else v2
    if sub == 0:  # BEQ
        return a == b
    if sub == 1:  # BNE
        return a != b
    if sub == 2:  # BGE
        return a >= b
    if sub == 3:  # BGT
        return a > b
    if sub == 4:  # BLE
        return a <= b
    if sub == 5:  # BLT
        return a < b
    return None


def _slot_get(slots: tuple[tuple[int, Any], ...], idx: int) -> Any:
    if idx == 0:
        return 0
    for k, v in slots:
        if k == idx:
            return v
    return None


def _slot_set(
    slots: tuple[tuple[int, Any], ...],
    idx: int,
    val: Any,
    *,
    live_slots: frozenset[int] = _TRACKED_EVENT_SLOTS,
) -> tuple[tuple[int, Any], ...]:
    if idx not in live_slots:
        return slots
    filtered = [(k, v) for k, v in slots if k != idx]
    if val is not None:
        if isinstance(val, int):
            stored: Any = _WIDENED_SLOT if val == _WIDENED_SLOT else (val & 0xFFFFFFFF)
        else:
            stored = val
        filtered.append((idx, stored))
        filtered.sort()
    return tuple(filtered)


def _eval_event_slot_op(sub: int, v1: Any, v2: Any) -> Any:
    if (isinstance(v1, tuple) and v1[0] == _UNKNOWN_QUEUE_TAG) or (
        isinstance(v2, tuple) and v2[0] == _UNKNOWN_QUEUE_TAG
    ):
        origin = (
            v1[1] if (isinstance(v1, tuple) and v1[0] == _UNKNOWN_QUEUE_TAG) else v2[1]
        )
        return (_UNKNOWN_QUEUE_TAG, origin)
    if sub in (0, 6, 7):  # SADD / SORR / SXOR with 0 preserves symbolic Slot-C value
        if v1 == 0 and isinstance(v2, tuple):
            return v2
        if v2 == 0 and isinstance(v1, tuple):
            return v1
    elif sub == 1 and v2 == 0 and isinstance(v1, tuple):  # SSUB(dest, src, 0)
        return v1
    if isinstance(v1, tuple) or isinstance(v2, tuple):
        if (
            isinstance(v1, tuple)
            and v1[0] == _SLOT_C_TAG
            and isinstance(v2, int)
            and v2 != _WIDENED_SLOT
            and len(v1[2]) < 8
        ):
            return (_SLOT_C_TAG, v1[1], v1[2] + ((sub, True, v2 & 0xFFFFFFFF),))
        if (
            isinstance(v2, tuple)
            and v2[0] == _SLOT_C_TAG
            and isinstance(v1, int)
            and v1 != _WIDENED_SLOT
            and len(v2[2]) < 8
        ):
            return (_SLOT_C_TAG, v2[1], v2[2] + ((sub, False, v1 & 0xFFFFFFFF),))
        origin = v1[1] if isinstance(v1, tuple) else v2[1]
        return (_SLOT_C_BAD_OP_TAG, origin)
    if v1 == _WIDENED_SLOT or v2 == _WIDENED_SLOT:
        return _WIDENED_SLOT
    if not isinstance(v1, int) or not isinstance(v2, int):
        return None
    a = v1 & 0xFFFFFFFF
    b = v2 & 0xFFFFFFFF
    if sub == 0:  # EVSUBCMD_SADD
        return (a + b) & 0xFFFFFFFF
    if sub == 1:  # EVSUBCMD_SSUB
        return (a - b) & 0xFFFFFFFF
    if sub == 2:  # EVSUBCMD_SMUL
        return (a * b) & 0xFFFFFFFF
    if sub == 3:  # EVSUBCMD_SDIV
        return (a // b) & 0xFFFFFFFF if b != 0 else None
    if sub == 4:  # EVSUBCMD_SMOD
        return (a % b) & 0xFFFFFFFF if b != 0 else None
    if sub == 5:  # EVSUBCMD_SAND
        return a & b
    if sub == 6:  # EVSUBCMD_SORR
        return a | b
    if sub == 7:  # EVSUBCMD_SXOR
        return a ^ b
    if sub == 8:  # EVSUBCMD_SLSL
        return ((a << b) & 0xFFFFFFFF) if b < 32 else 0
    if sub == 9:  # EVSUBCMD_SLSR
        return (a >> b) if b < 32 else 0
    return None


def _apply_slot_c_ops(
    val: int,
    ops: Sequence[Sequence[Any]] | None,
    *,
    kind: str,
    symbol: str,
) -> int:
    cur: Any = val
    for op in ops or ():
        sub, is_lhs, cval = int(op[0]), bool(op[1]), int(op[2])
        cur = (
            _eval_event_slot_op(sub, cur, cval)
            if is_lhs
            else _eval_event_slot_op(sub, cval, cur)
        )
        if not isinstance(cur, int) or cur == _WIDENED_SLOT:
            raise CompiledInputError(
                f"event {symbol}: {kind} EVT_SLOT_C arithmetic failed for callback value {val}"
            )
    raw16 = cur & 0xFFFF
    if kind in ("NOTIFY", "BROWNBOXTEXT"):
        return raw16 - 0x10000 if (raw16 & 0x8000) else raw16
    return raw16


def _parse_eventscr_ir(
    symbol: str,
    raw: bytes,
    rel_map: Mapping[int, str],
    *,
    event_typedef: str = "EventScr",
) -> dict[str, Any] | None:
    """Decode EventScr/EventListScr bytes into compact serializable instructions."""
    if len(raw) < 4 or (len(raw) % 4) != 0:
        raise CompiledInputError(
            f"event {symbol}: {event_typedef} byte length {len(raw)} is not a non-empty multiple of 4"
        )
    words = [struct.unpack_from("<I", raw, off)[0] for off in range(0, len(raw), 4)]
    if event_typedef == "EventListScr" and _is_valid_event_list_table(words, rel_map):
        return None
    insts: list[list[Any]] = []
    inst_offsets: list[int] = []
    call_reloc_offsets: list[int] = []
    index = 0
    undecodable_word: int | None = None
    undecodable_val: int | None = None
    while index < len(words):
        if insts and all(
            words[k] == 0 and (k * 4) not in rel_map
            for k in range(index, len(words))
        ):
            break
        if (index * 4) in rel_map:
            undecodable_word = index
            undecodable_val = words[index]
            break
        w0 = words[index]
        header = w0 & 0xFFFF
        arg0 = (w0 >> 16) & 0xFFFF
        cmd = (header >> 8) & 0xFF
        hlen = (header >> 4) & 0xF
        sub = header & 0xF
        if (
            hlen == 0
            or (hlen % 2) != 0
            or not (cmd <= 0x45 or 0x80 <= cmd <= 0xCF)
        ):
            undecodable_word = index
            undecodable_val = w0
            break
        wlen = hlen // 2
        if index + wlen > len(words):
            undecodable_word = index
            undecodable_val = w0
            break
        has_rel = any(((index + k) * 4) in rel_map for k in range(1, wlen))
        raw_rel = rel_map.get((index + 1) * 4) if wlen >= 2 else None
        if isinstance(raw_rel, tuple):
            call_target, call_entry_off = raw_rel
        else:
            call_target, call_entry_off = raw_rel, 0
        if cmd in (0x0A, 0x0B) and call_target:
            call_reloc_offsets.append((index + 1) * 4)
        extra0 = words[index + 1] if wlen >= 2 else None
        inst_offsets.append(index * 4)
        insts.append([cmd, sub, arg0, extra0, has_rel, call_target, call_entry_off])
        index += wlen

    if not insts:
        if all(w == 0 and (k * 4) not in rel_map for k, w in enumerate(words)):
            return None
        raise CompiledInputError(
            f"event {symbol}: undecodable {event_typedef} bytecode at word 0 "
            f"(0x{words[0]:08X})"
        )
    return {
        "typedef": event_typedef,
        "insts": insts,
        "inst_offsets": inst_offsets,
        "undecodable_word": undecodable_word,
        "undecodable_val": undecodable_val,
        "call_reloc_offsets": call_reloc_offsets,
    }


def _decode_eventscr_ir(
    root_symbol: str,
    ir_map: Mapping[str, Mapping[str, Any]],
    *,
    root_unit: int = 0,
    unit_ir_maps: Mapping[int, Mapping[str, Mapping[str, Any]]] | None = None,
    global_event_ir: Mapping[str, tuple[int, Mapping[str, Any]]] | None = None,
    unit_global_event_names: Mapping[int, set[str]] | None = None,
    called_targets_out: set[tuple[int, str]] | None = None,
    asmc_queue_safe: Any = None,
    asmc_slot_c_safe: Any = None,
    asmc_slot_c_uncond: Any = None,
    slot_c_resolver: Any = None,
    strict_unknown_queue: bool = False,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    """Bounded interprocedural CFG traversal of EventScr IR with unit-scoped CALL-stack propagation."""
    units = unit_ir_maps if unit_ir_maps is not None else {root_unit: ir_map}
    globals_map = global_event_ir if global_event_ir is not None else {}
    unit_globals = unit_global_event_names if unit_global_event_names is not None else {}

    def _get_ir(unit_id: int, sym: str) -> Mapping[str, Any]:
        u_map = units.get(unit_id)
        if u_map is not None and sym in u_map:
            return u_map[sym]
        return globals_map[sym][1]

    def _resolve_call_target(unit_id: int, target: str) -> tuple[int, str] | None:
        u_map = units.get(unit_id)
        if (
            u_map is not None
            and target in u_map
            and target not in unit_globals.get(unit_id, ())
        ):
            return (unit_id, target)
        g_entry = globals_map.get(target)
        if g_entry is not None:
            return (g_entry[0], target)
        if u_map is not None and target in u_map:
            return (unit_id, target)
        return None

    root_ir = _get_ir(root_unit, root_symbol)
    labels_cache: dict[tuple[int, str], dict[int, int]] = {}

    def _labels_for(unit_id: int, sym: str, entry_pc: int = 0) -> dict[int, int]:
        key = (unit_id, sym, entry_pc)
        cached = labels_cache.get(key)
        if cached is not None:
            return cached
        tbl: dict[int, int] = {}
        insts_list = _get_ir(unit_id, sym)["insts"]
        for pos in range(entry_pc, len(insts_list)):
            inst = insts_list[pos]
            if inst[0] == 0x08:  # EV_CMD_LABEL (Event09_Goto searches from pEventStart = entry_pc)
                tbl.setdefault(inst[2], pos)
        labels_cache[key] = tbl
        return tbl

    # Collect reachable scripts from (root_unit, root_symbol) for exact live-slot & queue slicing.
    reachable_scripts: set[tuple[int, str]] = set()
    rstack = [(root_unit, root_symbol)]
    while rstack:
        runit, rsym = rstack.pop()
        if (runit, rsym) in reachable_scripts:
            continue
        reachable_scripts.add((runit, rsym))
        for rinst in _get_ir(runit, rsym)["insts"]:
            if rinst[0] in (0x05, 0x0A, 0x0B) and rinst[5] and rinst[5] not in _BUILTIN_EVENT_CALLS:
                rcallee = _resolve_call_target(runit, rinst[5])
                if rcallee is not None and rcallee not in reachable_scripts:
                    rstack.append(rcallee)

    has_tut_exec = any(
        rinst[0] == 0x0A and rinst[5] in ("EventScr_Tutorial_Exec0", "EventScr_Tutorial_Exec1")
        for runit, rsym in reachable_scripts
        for rinst in _get_ir(runit, rsym)["insts"]
    )
    has_dequeue = any(
        rinst[0] == 0x07 and rinst[1] == 2
        for runit, rsym in reachable_scripts
        for rinst in _get_ir(runit, rsym)["insts"]
    )
    tracks_queue = has_tut_exec or has_dequeue
    tut_msg_positions = frozenset((1, 2, 4))
    max_queue_len = EVENT_SLOT_QUEUE_COUNT if has_dequeue else 5

    live_set: set[int] = {2, 3}
    if tracks_queue:
        live_set.add(1)
        live_set.add(0xD)
        for runit, rsym in reachable_scripts:
            for rinst in _get_ir(runit, rsym)["insts"]:
                if rinst[0] == 0x07 and rinst[1] == 0 and rinst[2] in _TRACKED_EVENT_SLOTS:
                    live_set.add(rinst[2])
    changed = True
    while changed:
        changed = False
        for runit, rsym in reachable_scripts:
            for rinst in _get_ir(runit, rsym)["insts"]:
                if rinst[0] == 0x06:  # EV_CMD_SLOT_OP
                    d_s = rinst[2] & 0xF
                    if d_s in live_set:
                        for src_s in ((rinst[2] >> 4) & 0xF, (rinst[2] >> 8) & 0xF):
                            if src_s in _TRACKED_EVENT_SLOTS and src_s not in live_set:
                                live_set.add(src_s)
                                changed = True
    consumer_live_slots = frozenset(live_set)
    changed = True
    while changed:
        changed = False
        for runit, rsym in reachable_scripts:
            for rinst in _get_ir(runit, rsym)["insts"]:
                if rinst[0] == 0x06:  # EV_CMD_SLOT_OP
                    d_s = rinst[2] & 0xF
                    if d_s in live_set:
                        for src_s in ((rinst[2] >> 4) & 0xF, (rinst[2] >> 8) & 0xF):
                            if src_s in _TRACKED_EVENT_SLOTS and src_s not in live_set:
                                live_set.add(src_s)
                                changed = True
                elif rinst[0] == 0x0C and rinst[3] is not None and not rinst[4]:  # EV_CMD_BRANCH
                    bs1 = rinst[3] & 0xFFFF
                    bs2 = (rinst[3] >> 16) & 0xFFFF
                    for src_s in (bs1, bs2):
                        if src_s in _TRACKED_EVENT_SLOTS and src_s not in live_set:
                            live_set.add(src_s)
                            changed = True
    live_slots = frozenset(live_set)
    # Track queue length whenever slot 0xD feeds any message or branch, even without SDEQUEUE (4928776468).
    tracks_queue = tracks_queue or (0xD in live_slots)
    if 0xD in live_slots:
        max_queue_len = EVENT_SLOT_QUEUE_COUNT

    # Exact interprocedural backward slot & queue liveness over reachable_scripts:
    # drops dead scratch slots (e.g. loop counters in EventScr_9EE84C) and dead queues
    # once no reachable continuation can read them, preventing exponential state blowup
    # with zero loss of soundness.
    script_list = sorted(reachable_scripts)
    indirect_call_sites: list[tuple[int, str, int]] = []
    call_return_sites: dict[tuple[int, str], list[tuple[int, str, int]]] = {}
    enqueued_entries: list[tuple[int, str, int]] = []
    for runit, rsym in script_list:
        rinsts = _get_ir(runit, rsym)["insts"]
        for rpc, rinst in enumerate(rinsts):
            rcmd, rsub, rarg0, rextra0, rhas_rel, rtarget = rinst[:6]
            if rcmd == 0x0A:
                if rtarget:
                    rcallee = _resolve_call_target(runit, rtarget)
                    if rcallee is not None and rcallee in reachable_scripts:
                        call_return_sites.setdefault(rcallee, []).append((runit, rsym, rpc + 1))
                elif not rhas_rel and rextra0 is not None and (rextra0 & 0x80000000):
                    indirect_call_sites.append((runit, rsym, rpc + 1))
            elif rcmd == 0x0B:
                if rtarget:
                    rcallee = _resolve_call_target(runit, rtarget)
                    if rcallee is not None and rcallee in reachable_scripts:
                        rentry_off = rinst[6] if len(rinst) > 6 else 0
                        rentry_pc = 0
                        if rentry_off:
                            roffs = _get_ir(rcallee[0], rcallee[1]).get("inst_offsets", ())
                            if rentry_off in roffs:
                                rentry_pc = roffs.index(rentry_off)
                        enqueued_entries.append((rcallee[0], rcallee[1], rentry_pc))
                elif not rhas_rel and rextra0 is not None and (rextra0 & 0x80000000):
                    for qu, qs in script_list:
                        enqueued_entries.append((qu, qs, 0))

    live_in_slots: dict[tuple[int, str, int], set[int]] = {}
    live_in_queue: dict[tuple[int, str, int], bool] = {}
    for runit, rsym in script_list:
        n_inst = len(_get_ir(runit, rsym)["insts"])
        for rpc in range(n_inst + 1):
            live_in_slots[(runit, rsym, rpc)] = set()
            live_in_queue[(runit, rsym, rpc)] = False

    def _inst_label_targets(runit: int, rsym: str, label_id: int) -> list[int]:
        out_pcs: list[int] = []
        for lpc, linst in enumerate(_get_ir(runit, rsym)["insts"]):
            if linst[0] == 0x08 and linst[2] == label_id:
                out_pcs.append(lpc)
        return out_pcs

    liveness_changed = True
    while liveness_changed:
        liveness_changed = False
        enq_slots: set[int] = set()
        enq_q = False
        for qu, qs, qpc in enqueued_entries:
            enq_slots |= live_in_slots[(qu, qs, qpc)]
            enq_q = enq_q or live_in_queue[(qu, qs, qpc)]
        ind_ret_slots: set[int] = set()
        ind_ret_q = False
        for iu, isym, ipc in indirect_call_sites:
            ind_ret_slots |= live_in_slots[(iu, isym, ipc)]
            ind_ret_q = ind_ret_q or live_in_queue[(iu, isym, ipc)]
        all_entry_slots: set[int] = set()
        all_entry_q = False
        for qu, qs in script_list:
            all_entry_slots |= live_in_slots[(qu, qs, 0)]
            all_entry_q = all_entry_q or live_in_queue[(qu, qs, 0)]

        for runit, rsym in script_list:
            rinsts = _get_ir(runit, rsym)["insts"]
            n_inst = len(rinsts)
            # Exit state after last instruction: returns to callers (or enqueued events).
            exit_slots = set(enq_slots) | ind_ret_slots
            exit_q = enq_q or ind_ret_q
            for cu, csym, cpc in call_return_sites.get((runit, rsym), ()):
                exit_slots |= live_in_slots[(cu, csym, cpc)]
                exit_q = exit_q or live_in_queue[(cu, csym, cpc)]
            if exit_slots - live_in_slots[(runit, rsym, n_inst)]:
                live_in_slots[(runit, rsym, n_inst)] |= exit_slots
                liveness_changed = True
            if exit_q and not live_in_queue[(runit, rsym, n_inst)]:
                live_in_queue[(runit, rsym, n_inst)] = True
                liveness_changed = True

            for rpc in range(n_inst - 1, -1, -1):
                rinst = rinsts[rpc]
                rcmd, rsub, rarg0, rextra0, rhas_rel, rtarget = rinst[:6]
                out_s: set[int] = set()
                out_q = False
                if rcmd == 0x01:  # ENDA / ENDB
                    if rsub == 0:
                        out_s = set(exit_slots)
                        out_q = exit_q
                    else:
                        out_s = set(enq_slots)
                        out_q = enq_q
                elif rcmd == 0x09:  # GOTO
                    tgts = _inst_label_targets(runit, rsym, rarg0)
                    if tgts:
                        for tpc in tgts:
                            out_s |= live_in_slots[(runit, rsym, tpc)]
                            out_q = out_q or live_in_queue[(runit, rsym, tpc)]
                    else:
                        out_s = set(live_in_slots[(runit, rsym, rpc + 1)])
                        out_q = live_in_queue[(runit, rsym, rpc + 1)]
                elif rcmd == 0x0C:  # BRANCH
                    out_s = set(live_in_slots[(runit, rsym, rpc + 1)])
                    out_q = live_in_queue[(runit, rsym, rpc + 1)]
                    for tpc in _inst_label_targets(runit, rsym, rarg0):
                        out_s |= live_in_slots[(runit, rsym, tpc)]
                        out_q = out_q or live_in_queue[(runit, rsym, tpc)]
                    if rextra0 is not None and not rhas_rel:
                        for bs in (rextra0 & 0xFFFF, (rextra0 >> 16) & 0xFFFF):
                            if bs in live_slots:
                                out_s.add(bs)
                else:
                    out_s = set(live_in_slots[(runit, rsym, rpc + 1)])
                    out_q = live_in_queue[(runit, rsym, rpc + 1)]
                    if rcmd == 0x05:  # SVAL
                        out_s.discard(rarg0)
                        if rarg0 == 0xD and not rhas_rel and rextra0 == 0:
                            out_q = False
                    elif rcmd == 0x06:  # SLOT_OP
                        out_s.discard(rarg0 & 0xF)
                        for src_s in ((rarg0 >> 4) & 0xF, (rarg0 >> 8) & 0xF):
                            if src_s in live_slots:
                                out_s.add(src_s)
                    elif rcmd == 0x07:  # Queue ops (read-modify-write queue length slot 0xD, 4928776468)
                        if 0xD in out_s:
                            out_q = True
                        out_s.discard(0xD)
                        if rsub == 0 and (has_dequeue or has_tut_exec) and out_q and rarg0 in live_slots:
                            out_s.add(rarg0)
                        elif rsub == 1 and (has_dequeue or has_tut_exec) and out_q and 1 in live_slots:
                            out_s.add(1)
                        elif rsub == 2:
                            out_s.discard(rarg0)
                            out_q = True
                    elif rcmd == 0x0A:  # CALL
                        if rtarget:
                            rcallee = _resolve_call_target(runit, rtarget)
                            if rcallee is not None and rcallee in reachable_scripts:
                                rentry_off = rinst[6] if len(rinst) > 6 else 0
                                rentry_pc = 0
                                if rentry_off:
                                    roffs = _get_ir(rcallee[0], rcallee[1]).get("inst_offsets", ())
                                    if rentry_off in roffs:
                                        rentry_pc = roffs.index(rentry_off)
                                out_s |= live_in_slots[(rcallee[0], rcallee[1], rentry_pc)]
                                out_q = out_q or live_in_queue[(rcallee[0], rcallee[1], rentry_pc)]
                            elif rtarget == "Event_TextWithBG":
                                out_s.discard(2)
                                out_s.add(3)
                            elif rtarget in ("EventScr_Tutorial_Exec0", "EventScr_Tutorial_Exec1"):
                                out_q = True
                        elif not rhas_rel and rextra0 is not None and (rextra0 & 0x80000000):
                            out_s.add(2)
                            out_s |= all_entry_slots
                            out_q = out_q or all_entry_q
                    elif rcmd == 0x0B:  # ENQUEUE_CALL
                        if not rhas_rel and rextra0 is not None and (rextra0 & 0x80000000):
                            out_s.add(2)
                    elif rcmd in (0x1B, 0x1E, 0x3A):
                        if rarg0 >= 0x8000:
                            out_s.add(2)
                if out_s - live_in_slots[(runit, rsym, rpc)]:
                    live_in_slots[(runit, rsym, rpc)] |= out_s
                    liveness_changed = True
                if out_q and not live_in_queue[(runit, rsym, rpc)]:
                    live_in_queue[(runit, rsym, rpc)] = True
                    liveness_changed = True

    def _prune_state_live(
        u: int,
        s: str,
        pos_pc: int,
        sl: tuple[tuple[int, Any], ...],
        q_vals: tuple[Any, ...],
    ) -> tuple[tuple[tuple[int, Any], ...], tuple[Any, ...]]:
        l_slots = live_in_slots.get((u, s, pos_pc))
        l_queue = live_in_queue.get((u, s, pos_pc), True)
        if l_slots is not None and sl:
            sl = tuple((k, v) for k, v in sl if k in l_slots)
        if not l_queue and q_vals:
            q_vals = ()
        return sl, q_vals

    # State: (cur_unit, cur_sym, pc, cur_entry_pc, call_stack, target_id, start_kind,
    #         cont, skipped, active_mode, text_mode, slots, queue, slot_c_asmc, queued_calls)
    # Each call_stack frame records (ret_unit, ret_sym, ret_pc, ret_entry_pc, active_callee_key)
    # where active_callee_key = (callee_unit, callee_sym, slot2_sym_or_None) so higher-order
    # trampolines like EventScr_CallOnTutorialMode(A) -> A -> EventScr_CallOnTutorialMode(B)
    # are permitted while true direct or indirect recursion fails closed.
    initial = (
        root_unit, root_symbol, 0, 0, (), None, None, 0, False,
        int(EventTextMode.TALK), int(EventTextMode.TALK), (), (), None, (),
    )
    stack = [initial]
    visited: set[tuple[Any, ...]] = set()
    messages: set[tuple[str, int, bool, bool, str | None, tuple[Any, ...], int]] = set()
    portraits: set[tuple[str, int, int]] = set()
    continuations_found: set[tuple[int, str, int, bool, int]] = set()
    slot_c_continuations_found: set[
        tuple[str | None, tuple[Any, ...], str, int, bool, int]
    ] = set()
    loop_slot_seen: dict[tuple[int, str, int, tuple[Any, ...], int], set[int]] = {}
    total_reachable_insts = sum(
        len(_get_ir(runit, rsym)["insts"]) for runit, rsym in reachable_scripts
    )
    max_steps = max(16384, total_reachable_insts * 256)
    steps = 0

    def _widen_backedge_slots(
        u: int, s: str, dest_pc: int, cs: tuple[Any, ...], sl: tuple[tuple[int, Any], ...]
    ) -> tuple[tuple[int, Any], ...]:
        if not sl:
            return sl
        out: list[tuple[int, Any]] = []
        for k, v in sl:
            if not isinstance(v, int) or v == _WIDENED_SLOT:
                out.append((k, v))
                continue
            key = (u, s, dest_pc, cs, k)
            limit = _MAX_LOOP_SLOT_VALUES if k in consumer_live_slots else 8
            bucket = loop_slot_seen.get(key)
            if bucket is None:
                loop_slot_seen[key] = {v}
                out.append((k, v))
            elif v in bucket:
                out.append((k, v))
            elif len(bucket) < limit:
                bucket.add(v)
                out.append((k, v))
            elif k in consumer_live_slots:
                out.append((k, _WIDENED_SLOT))
            # Branch-only counter slot exceeding its small concrete bound widens to unknown
            # (omitted -> None), exploring both branch outcomes soundly without blowup.
        return tuple(out)

    def _emit_continuation(
        tid: Any, kind: str | None, cont: int, skipped: bool, mode: int
    ) -> None:
        if tid is None or kind is None:
            return
        if isinstance(tid, tuple) and tid[0] == _SLOT_C_TAG:
            slot_c_continuations_found.add((tid[1], tid[2], kind, cont, skipped, mode))
        elif isinstance(tid, int):
            continuations_found.add((tid, kind, cont, skipped, mode))

    def _exit_or_next_queued(
        tid: Any,
        kind: str | None,
        c_cnt: int,
        sk: bool,
        a_mode: int,
        t_mode: int,
        sl: tuple[tuple[int, Any], ...],
        q_vals: tuple[Any, ...],
        sc_asmc: str | None,
        q_calls: tuple[tuple[int, str, int], ...],
    ) -> None:
        _emit_continuation(tid, kind, c_cnt, sk, t_mode)
        if q_calls:
            q_unit, q_sym, q_entry = q_calls[0]
            # CallNextQueuedEvent -> EventEngine_Create resets activeTextType to TALK
            # while preserving shared gEventSlots and gEventSlotQueue (src/event.c:228-268).
            stack.append((
                q_unit, q_sym, q_entry, q_entry, (), None, None, 0, False,
                int(EventTextMode.TALK), int(EventTextMode.TALK),
                sl, q_vals, sc_asmc, q_calls[1:],
            ))

    while stack:
        raw_state = stack.pop()
        p_slots, p_queue = _prune_state_live(
            raw_state[0], raw_state[1], raw_state[2], raw_state[11], raw_state[12]
        )
        state = (*raw_state[:11], p_slots, p_queue, raw_state[13], raw_state[14])
        if state in visited:
            continue
        visited.add(state)
        (
            cur_unit, cur_sym, pc, cur_entry_pc, call_stack, target_id, start_kind, cont, skipped,
            active_mode, text_mode, slots, queue, slot_c_asmc, queued_calls,
        ) = state
        steps += 1
        if steps > max_steps:
            raise CompiledInputError(
                f"event {root_symbol}: EventScr continuation analysis exceeded bound ({max_steps} steps)"
            )
        cur_ir = _get_ir(cur_unit, cur_sym)
        insts = cur_ir["insts"]
        if pc >= len(insts):
            if cur_ir["undecodable_word"] is not None:
                raise CompiledInputError(
                    f"event {cur_sym}: reachable execution fell into undecodable "
                    f"{cur_ir['typedef']} bytecode at word {cur_ir['undecodable_word']} "
                    f"(0x{cur_ir['undecodable_val']:08X})"
                )
            if call_stack:
                ret_unit, ret_sym, ret_pc, ret_entry_pc = call_stack[-1][:4]
                stack.append((
                    ret_unit, ret_sym, ret_pc, ret_entry_pc, call_stack[:-1], target_id, start_kind,
                    cont, skipped, active_mode, text_mode, slots, queue, slot_c_asmc, queued_calls,
                ))
            else:
                _exit_or_next_queued(
                    target_id, start_kind, cont, skipped, active_mode, text_mode,
                    slots, queue, slot_c_asmc, queued_calls,
                )
            continue

        raw_inst = insts[pc]
        cmd, sub, arg0, extra0, has_rel, call_target = raw_inst[:6]
        call_entry_off = raw_inst[6] if len(raw_inst) > 6 else 0
        next_slots = slots
        next_queue = queue
        next_slot_c_asmc = slot_c_asmc
        next_queued = queued_calls
        slot1 = _slot_get(slots, 1)
        slot2 = _slot_get(slots, 2)
        slot3 = _slot_get(slots, 3)

        if cmd in _SLOT_C_WRITE_CMDS or (cmd in (0x0F, 0x3C) and sub == 0):
            next_slots = _slot_set(next_slots, 0xC, None, live_slots=live_slots)
            next_slot_c_asmc = None
        if cmd in _SLOT_D_WRITE_CMDS:
            next_slots = _slot_set(next_slots, 0xD, None, live_slots=live_slots)

        def _reconcile_queue_slot_d(cur_q: tuple[Any, ...], new_len: Any) -> tuple[Any, ...]:
            if not tracks_queue:
                return cur_q
            if new_len == 0:
                return ()
            q_unk = bool(
                cur_q and isinstance(cur_q[0], tuple) and cur_q[0][0] == _UNKNOWN_QUEUE_TAG
            )
            if not q_unk and isinstance(new_len, int) and 0 < new_len <= len(cur_q):
                return cur_q[:new_len]
            return ((_UNKNOWN_QUEUE_TAG, "EVT_SLOT_D"),)

        if cmd == 0x05:  # EV_CMD_SVAL
            if has_rel and call_target:
                val: Any = (_SYM_SLOT_TAG, call_target, call_entry_off)
            elif has_rel or extra0 is None:
                val = None
            else:
                val = extra0
            next_slots = _slot_set(next_slots, arg0, val, live_slots=live_slots)
            if arg0 == 0xC:
                next_slot_c_asmc = None
            elif arg0 == 0xD:
                next_queue = _reconcile_queue_slot_d(next_queue, val)
        elif cmd == 0x06:  # EV_CMD_SLOT_OP (dest=arg0&F, src1=(arg0>>4)&F, src2=(arg0>>8)&F)
            dest_slot = arg0 & 0xF
            src1 = (arg0 >> 4) & 0xF
            src2 = (arg0 >> 8) & 0xF

            def _read_op_slot(s: int) -> Any:
                v = _slot_get(slots, s)
                if v is not None:
                    return v
                if s == 0xC:
                    return (_SLOT_C_TAG, slot_c_asmc, ())
                return None

            op_res = _eval_event_slot_op(sub, _read_op_slot(src1), _read_op_slot(src2))
            next_slots = _slot_set(next_slots, dest_slot, op_res, live_slots=live_slots)
            if dest_slot == 0xC:
                next_slot_c_asmc = None
            elif dest_slot == 0xD:
                next_queue = _reconcile_queue_slot_d(next_queue, op_res)
        elif cmd == 0x07 and tracks_queue:  # EV_CMD_SLOT_QUEUE
            queue_is_unknown = bool(
                next_queue
                and isinstance(next_queue[0], tuple)
                and next_queue[0][0] == _UNKNOWN_QUEUE_TAG
            )
            if sub == 1:  # SAVETOQUEUE (push slot 1)
                if not queue_is_unknown and len(next_queue) < max_queue_len:
                    pushed_val = (
                        slot1
                        if has_dequeue or len(next_queue) in tut_msg_positions
                        else None
                    )
                    next_queue = (*next_queue, pushed_val)
                    next_slots = _slot_set(
                        next_slots, 0xD, len(next_queue), live_slots=live_slots
                    )
            elif sub == 0:  # SENQUEUE
                if not queue_is_unknown:
                    pushed = _slot_get(slots, arg0)
                    if pushed is None and arg0 == 0xC:
                        pushed = (_SLOT_C_TAG, slot_c_asmc, ())
                    if len(next_queue) < max_queue_len:
                        pushed_val = (
                            pushed
                            if has_dequeue or len(next_queue) in tut_msg_positions
                            else None
                        )
                        next_queue = (*next_queue, pushed_val)
                        next_slots = _slot_set(
                            next_slots, 0xD, len(next_queue), live_slots=live_slots
                        )
            elif sub == 2:  # SDEQUEUE
                if queue_is_unknown:
                    popped = next_queue[0]
                else:
                    popped = next_queue[0] if next_queue else None
                    next_queue = next_queue[1:] if next_queue else ()
                next_slots = _slot_set(next_slots, arg0, popped, live_slots=live_slots)
                if not queue_is_unknown and arg0 != 0xD:
                    next_slots = _slot_set(
                        next_slots, 0xD, len(next_queue), live_slots=live_slots
                    )
                if arg0 == 0xC:
                    next_slot_c_asmc = None
        elif cmd == 0x07 and sub == 2:  # SDEQUEUE without queue tracking
            next_slots = _slot_set(next_slots, arg0, None, live_slots=live_slots)
            if arg0 == 0xC:
                next_slot_c_asmc = None
        elif cmd == 0x0A:  # EV_CMD_CALL
            eff_call_target = call_target
            eff_call_entry_off = call_entry_off
            if not has_rel and extra0 is not None and (extra0 & 0x80000000):
                # Event0A_Call: if (dst < 0) dst = gEventSlots[2] (src/eventscr.c:309).
                if isinstance(slot2, tuple) and slot2[0] == _SYM_SLOT_TAG:
                    eff_call_target = slot2[1]
                    eff_call_entry_off = slot2[2]
                elif slot2 == _WIDENED_SLOT:
                    raise CompiledInputError(
                        f"event {root_symbol}: indirect CALL slot 2 operand widened across loop bound "
                        "and cannot be statically admitted"
                    )
                elif isinstance(slot2, tuple) and slot2[0] == _UNKNOWN_QUEUE_TAG:
                    if strict_unknown_queue or not (len(slot2) >= 3 and slot2[2]):
                        raise CompiledInputError(
                            f"event {root_symbol}: indirect CALL consumes event queue after "
                            f"unreconstructable queue mutation ({slot2[1] or '<unknown>'})"
                        )
            # Always execute the actual selected compiled callee body when present;
            # only fall back to stock summaries when no compiled definition exists.
            resolved_callee = (
                _resolve_call_target(cur_unit, eff_call_target)
                if eff_call_target
                else None
            )
            if resolved_callee is not None:
                if len(call_stack) >= _MAX_EVENT_CALL_DEPTH:
                    raise CompiledInputError(
                        f"event {cur_sym}: CALL to {resolved_callee[1]} exceeded maximum "
                        f"call depth ({_MAX_EVENT_CALL_DEPTH}) and cannot be statically admitted"
                    )
                slot2_sym_key = (
                    slot2
                    if isinstance(slot2, tuple) and slot2[0] == _SYM_SLOT_TAG
                    else None
                )
                callee_key = (resolved_callee[0], resolved_callee[1], slot2_sym_key)
                if resolved_callee == (cur_unit, cur_sym) or any(
                    frame[4] == callee_key for frame in call_stack
                ):
                    raise CompiledInputError(
                        f"event {cur_sym}: recursive CALL to {resolved_callee[1]} "
                        "cannot be statically admitted"
                    )
                callee_unit, callee_sym = resolved_callee
                entry_pc = 0
                if eff_call_entry_off:
                    callee_offsets = _get_ir(callee_unit, callee_sym).get("inst_offsets", ())
                    try:
                        entry_pc = callee_offsets.index(eff_call_entry_off)
                    except ValueError as err:
                        raise CompiledInputError(
                            f"event {cur_sym}: CALL target {callee_sym}+{eff_call_entry_off} "
                            "does not land on an EventScr instruction boundary"
                        ) from err
                if called_targets_out is not None:
                    called_targets_out.add(resolved_callee)
                stack.append((
                    callee_unit, callee_sym, entry_pc, entry_pc,
                    (*call_stack, (cur_unit, cur_sym, pc + 1, cur_entry_pc, callee_key)),
                    target_id, start_kind, cont, skipped,
                    active_mode, text_mode, next_slots, next_queue, next_slot_c_asmc, next_queued,
                ))
                continue
            if eff_call_entry_off and eff_call_target:
                raise CompiledInputError(
                    f"event {cur_sym}: CALL target {eff_call_target}+{eff_call_entry_off} "
                    "has an unresolvable nonzero entry offset"
                )
            if eff_call_target == "EventScr_Tutorial_Exec0":
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                target_id, start_kind, cont, skipped = None, None, 0, False
                active_mode = int(EventTextMode.TUTORIAL_BOX)
                for q_idx in (2, 4):
                    if q_idx < len(queue):
                        q_msg = queue[q_idx]
                        if q_msg == _WIDENED_SLOT:
                            raise CompiledInputError(
                                f"event {root_symbol}: TutEventExecType0 queue[{q_idx}] operand "
                                "widened across loop bound and cannot be statically admitted"
                            )
                        if isinstance(q_msg, tuple) and q_msg[0] == _SLOT_C_BAD_OP_TAG:
                            raise CompiledInputError(
                                f"event {root_symbol}: TutEventExecType0 depends on unsupported "
                                f"arithmetic over EVT_SLOT_C from {q_msg[1] or '<unknown>'}"
                            )
                        if isinstance(q_msg, tuple) and q_msg[0] == _UNKNOWN_QUEUE_TAG:
                            if strict_unknown_queue or q_msg[1] == "EVT_SLOT_D":
                                raise CompiledInputError(
                                    f"event {root_symbol}: TutEventExecType0 consumes event queue after "
                                    f"unreconstructable queue mutation ({q_msg[1] or '<unknown>'})"
                                )
                        if isinstance(q_msg, int):
                            q_id = q_msg & 0xFFFF
                            if q_id != 0:
                                messages.add((
                                    "TutEventExecType0", q_id, False, False, None, (),
                                    int(EventTextMode.TUTORIAL_BOX),
                                ))
                                _emit_continuation(
                                    q_id, "TutEventExecType0", 0, False,
                                    int(EventTextMode.TUTORIAL_BOX),
                                )
                        elif isinstance(q_msg, tuple) and q_msg[0] == _SLOT_C_TAG:
                            messages.add((
                                "TutEventExecType0", 0xFFFF, True, True, q_msg[1], q_msg[2],
                                int(EventTextMode.TUTORIAL_BOX),
                            ))
                            _emit_continuation(
                                q_msg, "TutEventExecType0", 0, False,
                                int(EventTextMode.TUTORIAL_BOX),
                            )
                next_slots, next_queue, next_slot_c_asmc = (), (), None
            elif eff_call_target == "EventScr_Tutorial_Exec1":
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                target_id, start_kind, cont, skipped = None, None, 0, False
                active_mode = int(EventTextMode.TUTORIAL_BOX)
                if 1 < len(queue):
                    q_msg = queue[1]
                    if q_msg == _WIDENED_SLOT:
                        raise CompiledInputError(
                            f"event {root_symbol}: TutEventExecType1 queue[1] operand "
                            "widened across loop bound and cannot be statically admitted"
                        )
                    if isinstance(q_msg, tuple) and q_msg[0] == _SLOT_C_BAD_OP_TAG:
                        raise CompiledInputError(
                            f"event {root_symbol}: TutEventExecType1 depends on unsupported "
                            f"arithmetic over EVT_SLOT_C from {q_msg[1] or '<unknown>'}"
                        )
                    if isinstance(q_msg, tuple) and q_msg[0] == _UNKNOWN_QUEUE_TAG:
                        if strict_unknown_queue or q_msg[1] == "EVT_SLOT_D":
                            raise CompiledInputError(
                                f"event {root_symbol}: TutEventExecType1 consumes event queue after "
                                f"unreconstructable queue mutation ({q_msg[1] or '<unknown>'})"
                            )
                    if isinstance(q_msg, int):
                        q_id = q_msg & 0xFFFF
                        if q_id != 0:
                            messages.add((
                                "TutEventExecType1", q_id, False, False, None, (),
                                int(EventTextMode.TUTORIAL_BOX),
                            ))
                            _emit_continuation(
                                q_id, "TutEventExecType1", 0, False,
                                int(EventTextMode.TUTORIAL_BOX),
                            )
                    elif isinstance(q_msg, tuple) and q_msg[0] == _SLOT_C_TAG:
                        messages.add((
                            "TutEventExecType1", 0xFFFF, True, True, q_msg[1], q_msg[2],
                            int(EventTextMode.TUTORIAL_BOX),
                        ))
                        _emit_continuation(
                            q_msg, "TutEventExecType1", 0, False,
                            int(EventTextMode.TUTORIAL_BOX),
                        )
                next_slots, next_queue, next_slot_c_asmc = (), (), None
            elif eff_call_target == "EventScr_FloorClearInTower":
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                target_id, start_kind, cont, skipped = None, None, 0, False
                active_mode = int(EventTextMode.TUTORIAL_BOX)
                next_slots, next_queue, next_slot_c_asmc = (), (), None
            elif eff_call_target == "Event_TextWithBG":
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                target_id, start_kind, cont, skipped = None, None, 0, False
                active_mode = int(EventTextMode.TALK)
                if slot3 == _WIDENED_SLOT:
                    raise CompiledInputError(
                        f"event {root_symbol}: Text_BG slot 3 operand widened across loop bound "
                        "and cannot be statically admitted"
                    )
                if isinstance(slot3, tuple) and slot3[0] == _SLOT_C_BAD_OP_TAG:
                    raise CompiledInputError(
                        f"event {root_symbol}: Text_BG depends on unsupported arithmetic over "
                        f"EVT_SLOT_C from {slot3[1] or '<unknown>'}"
                    )
                if isinstance(slot3, tuple) and slot3[0] == _UNKNOWN_QUEUE_TAG:
                    if strict_unknown_queue or slot3[1] == "EVT_SLOT_D":
                        raise CompiledInputError(
                            f"event {root_symbol}: Text_BG consumes event queue after "
                            f"unreconstructable queue mutation ({slot3[1] or '<unknown>'})"
                        )
                if isinstance(slot3, int):
                    slot3_id = slot3 & 0xFFFF
                    if slot3_id != 0:
                        messages.add(("Text_BG", slot3_id, False, False, None, (), int(EventTextMode.TALK)))
                        _emit_continuation(slot3_id, "Text_BG", 0, False, int(EventTextMode.TALK))
                elif isinstance(slot3, tuple) and slot3[0] == _SLOT_C_TAG:
                    messages.add(("Text_BG", 0xFFFF, True, True, slot3[1], slot3[2], int(EventTextMode.TALK)))
                    _emit_continuation(slot3, "Text_BG", 0, False, int(EventTextMode.TALK))
                next_slots = _slot_set(next_slots, 2, slot3, live_slots=live_slots)
                next_slot_c_asmc = None
            elif eff_call_target == "EventScr_SetBackground":
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                target_id, start_kind, cont, skipped = None, None, 0, False
                active_mode = int(EventTextMode.TALK_WITHOUT_PORTRAITS)
                next_slot_c_asmc = None
            elif eff_call_target == "EventScr_TextShowWithFadeIn":
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                target_id, start_kind, cont, skipped = None, None, 0, False
                active_mode = int(EventTextMode.TALK)
                next_slot_c_asmc = None
            else:
                next_slots, next_slot_c_asmc = (), None
                if tracks_queue:
                    next_queue = ((_UNKNOWN_QUEUE_TAG, eff_call_target, True),)
                else:
                    next_queue = ()
        elif cmd == 0x0B:  # EV_CMD_ENQUEUE_CALL (Event0B_EnqueueCall preserves slots into queued event)
            eff_q_target = call_target
            eff_q_entry_off = call_entry_off
            if not has_rel and extra0 is not None and (extra0 & 0x80000000):
                # Event0B_EnqueueCall: if ((int)ptr < 0) ptr = gEventSlots[0x02] (src/eventscr.c:340).
                if isinstance(slot2, tuple) and slot2[0] == _SYM_SLOT_TAG:
                    eff_q_target = slot2[1]
                    eff_q_entry_off = slot2[2]
            if eff_q_target:
                q_callee = _resolve_call_target(cur_unit, eff_q_target)
                if q_callee is not None:
                    q_unit, q_sym = q_callee
                    q_entry_pc = 0
                    if eff_q_entry_off:
                        q_offsets = _get_ir(q_unit, q_sym).get("inst_offsets", ())
                        try:
                            q_entry_pc = q_offsets.index(eff_q_entry_off)
                        except ValueError as err:
                            raise CompiledInputError(
                                f"event {cur_sym}: ENQUEUE_CALL target {q_sym}+{eff_q_entry_off} "
                                "does not land on an EventScr instruction boundary"
                            ) from err
                    q_item = (q_unit, q_sym, q_entry_pc)
                    # EnqueueEventCall preserves duplicate calls in a 16-entry FIFO (src/event.c:209-226).
                    if len(next_queued) < 16:
                        if called_targets_out is not None:
                            called_targets_out.add(q_callee)
                        next_queued = (*next_queued, q_item)
                elif eff_q_entry_off:
                    raise CompiledInputError(
                        f"event {cur_sym}: ENQUEUE_CALL target {eff_q_target}+{eff_q_entry_off} "
                        "has an unresolvable nonzero entry offset"
                    )
        elif cmd == 0x0D:  # ASMC (0x0B ENQUEUE_CALL queues an event without altering slots)
            if tracks_queue:
                if asmc_queue_safe is not None and asmc_queue_safe(cur_unit, call_target):
                    next_queue = queue
                else:
                    next_queue = ((_UNKNOWN_QUEUE_TAG, call_target),)
            else:
                next_queue = ()
            if asmc_slot_c_safe is not None and asmc_slot_c_safe(cur_unit, call_target):
                # Proven non-Slot-C-writing ASMC preserves both concrete slot C values
                # and the reaching Slot-C producer callback.
                sc_val = _slot_get(slots, 0xC)
                next_slots = _slot_set((), 0xC, sc_val, live_slots=live_slots) if sc_val is not None else ()
                next_slot_c_asmc = slot_c_asmc
            elif asmc_slot_c_uncond is not None and asmc_slot_c_uncond(cur_unit, call_target):
                # Proven unconditional SetEventSlotC callback overwrites any prior producer.
                next_slots = ()
                next_slot_c_asmc = (cur_unit, call_target) if call_target is not None else None
            else:
                # Potentially conditional Slot-C writer: explore BOTH the new callback
                # overwriting slot C AND the incoming slot C value/producer surviving!
                new_prov = (cur_unit, call_target) if call_target is not None else None
                sc_val = _slot_get(slots, 0xC)
                if sc_val is not None:
                    keep_slots = _slot_set((), 0xC, sc_val, live_slots=live_slots)
                    stack.append((
                        cur_unit, cur_sym, pc + 1, cur_entry_pc, call_stack, target_id,
                        start_kind, cont, skipped, active_mode, text_mode, keep_slots,
                        next_queue, slot_c_asmc, next_queued,
                    ))
                elif slot_c_asmc is not None and slot_c_asmc != new_prov:
                    stack.append((
                        cur_unit, cur_sym, pc + 1, cur_entry_pc, call_stack, target_id,
                        start_kind, cont, skipped, active_mode, text_mode, (),
                        next_queue, slot_c_asmc, next_queued,
                    ))
                next_slots = ()
                next_slot_c_asmc = new_prov
        elif cmd == 0x1A:  # EV_CMD_SETTEXTTYPE (src/eventscr.c:Event1A_TEXTSTART)
            next_mode = sub if sub <= 5 else int(EventTextMode.TALK)
            if next_mode != active_mode and next_mode != int(EventTextMode.BOX_TYPE5):
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                target_id, start_kind, cont, skipped = None, None, 0, False
            active_mode = next_mode
        elif cmd == 0x1B:  # EV_CMD_DISPLAYTEXT
            if sub in (0, 1):  # TEXTSHOW / TEXTSHOW2
                kind = "TEXTSHOW" if sub == 0 else "EvtTextShow2"
                if arg0 == 0:
                    # Event1B_TEXTSHOW treats literal 0 as an immediate no-op without
                    # reading slot 2 or clearing the active continuation (src/eventscr.c:1032).
                    pass
                else:
                    dynamic = 0x8000 <= arg0 <= 0xFFFF
                    resolved_id = arg0
                    slot_c_used = False
                    slot_c_origin: Any = None
                    slot_c_ops: tuple[Any, ...] = ()
                    if dynamic:
                        if slot2 == _WIDENED_SLOT:
                            raise CompiledInputError(
                                f"event {root_symbol}: {kind} slot 2 operand widened across loop bound "
                                "and cannot be statically admitted"
                            )
                        if isinstance(slot2, tuple) and slot2[0] == _SLOT_C_BAD_OP_TAG:
                            raise CompiledInputError(
                                f"event {root_symbol}: {kind} depends on unsupported arithmetic over "
                                f"EVT_SLOT_C from {slot2[1] or '<unknown>'}"
                            )
                        if isinstance(slot2, tuple) and slot2[0] == _UNKNOWN_QUEUE_TAG:
                            if strict_unknown_queue or slot2[1] == "EVT_SLOT_D":
                                raise CompiledInputError(
                                    f"event {root_symbol}: {kind} consumes event queue after "
                                    f"unreconstructable queue mutation ({slot2[1] or '<unknown>'})"
                                )
                        if isinstance(slot2, int):
                            # Event1B_TEXTSHOW narrows gEventSlots[2] to unsigned 16-bit (src/eventscr.c:1030).
                            resolved_id = slot2 & 0xFFFF
                            dynamic = False
                        elif isinstance(slot2, tuple) and slot2[0] == _SLOT_C_TAG:
                            slot_c_used = True
                            slot_c_origin = slot2[1]
                            slot_c_ops = slot2[2]
                    if not dynamic and not slot_c_used and resolved_id == 0:
                        # Slot-resolved 0 is also a no-op preserving the active continuation.
                        pass
                    elif slot_c_used and slot_c_resolver is not None:
                        if isinstance(slot_c_origin, tuple):
                            sc_u, sc_fn = slot_c_origin
                        else:
                            sc_u, sc_fn = cur_unit, slot_c_origin
                        sc_cands = slot_c_resolver(sc_u, sc_fn)
                        if sc_cands:
                            resolved_vals = sorted({
                                _apply_slot_c_ops(
                                    val, slot_c_ops, kind=kind, symbol=root_symbol
                                ) & 0xFFFF
                                for _csrc, val in sc_cands
                            })
                            # Event1B_TEXTSHOW treats 0 as a no-op preserving the active
                            # message and its following TEXTCONT continuations (src/eventscr.c:1032).
                            if 0 in resolved_vals:
                                stack.append((
                                    cur_unit, cur_sym, pc + 1, cur_entry_pc, call_stack,
                                    target_id, start_kind, cont, skipped, active_mode,
                                    text_mode, next_slots, next_queue, next_slot_c_asmc,
                                    next_queued,
                                ))
                            nz_vals = [v for v in resolved_vals if v != 0]
                            if nz_vals:
                                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                                messages.add((
                                    kind, 0xFFFF, True, True, slot_c_origin, slot_c_ops, active_mode,
                                ))
                                for nz_id in nz_vals:
                                    stack.append((
                                        cur_unit, cur_sym, pc + 1, cur_entry_pc, call_stack,
                                        nz_id, kind, 0, False, active_mode, active_mode,
                                        next_slots, next_queue, next_slot_c_asmc,
                                        next_queued,
                                    ))
                            continue
                        _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                        messages.add((
                            kind, resolved_id, dynamic, slot_c_used, slot_c_origin, slot_c_ops,
                            active_mode,
                        ))
                        target_id = (_SLOT_C_TAG, slot_c_origin, slot_c_ops)
                        start_kind = kind
                        text_mode = active_mode
                        cont = 0
                        skipped = False
                    else:
                        _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                        messages.add((
                            kind, resolved_id, dynamic, slot_c_used, slot_c_origin, slot_c_ops,
                            active_mode,
                        ))
                        if slot_c_used:
                            target_id = (_SLOT_C_TAG, slot_c_origin, slot_c_ops)
                            start_kind = kind
                        elif not dynamic:
                            target_id = resolved_id
                            start_kind = kind
                        else:
                            target_id = None
                            start_kind = None
                        text_mode = active_mode
                        cont = 0
                        skipped = False
            elif sub == 2:  # REMA
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                target_id, start_kind, cont, skipped = None, None, 0, False
        elif cmd == 0x1C:  # EV_CMD_CONTINUETEXT (TEXTCONT)
            if target_id is not None:
                cont += 1
        elif cmd == 0x1E:  # EV_CMD_DISPLAYFACE
            fid: int | None = arg0
            if fid == 0xFFFF:
                if slot2 == _WIDENED_SLOT:
                    raise CompiledInputError(
                        f"event {root_symbol}: DISPLAYFACE slot 2 operand widened across loop bound "
                        "and cannot be statically admitted"
                    )
                if isinstance(slot2, tuple) and slot2[0] == _UNKNOWN_QUEUE_TAG:
                    if strict_unknown_queue or slot2[1] == "EVT_SLOT_D":
                        raise CompiledInputError(
                            f"event {root_symbol}: DISPLAYFACE consumes event queue after "
                            f"unreconstructable queue mutation ({slot2[1] or '<unknown>'})"
                        )
                if isinstance(slot2, int):
                    # Event1E_ resolves gEventSlots[2] into `s16 evArgument` only once (src/eventscr.c:1270-1271).
                    fid = slot2 & 0xFFFF
                else:
                    # Unknown / uninitialized slot 2 stays dynamic; distinct from a resolved 0xFFFF.
                    fid = None
            if fid is None or fid in (0xFFFE, 0xFFFD):
                # Unknown dynamic slot, or post-resolution ClearFace (-2) / EndTalk (-3) sentinel.
                portraits.add(("DISPLAYFACE", sub, -1))
            else:
                # Event1E_ stores `gUnk_36.str[2] = evArgument; gUnk_36.str[3] = 1;`, so
                # TalkLoadFace consumes `(u8)evArgument` (src/eventscr.c:1282, src/scene.c:1237-1244).
                portraits.add(("DISPLAYFACE", sub, fid & 0xFF))
        elif cmd == 0x3A:  # EV_CMD_DISPLAYPOPUP
            if sub in (0, 1):
                kind = "NOTIFY" if sub == 0 else "BROWNBOXTEXT"
                dynamic = 0x8000 <= arg0 <= 0xFFFF
                resolved_id = arg0
                slot_c_used = False
                slot_c_origin = None
                slot_c_ops = ()
                if dynamic:
                    if slot2 == _WIDENED_SLOT:
                        raise CompiledInputError(
                            f"event {root_symbol}: {kind} slot 2 operand widened across loop bound "
                            "and cannot be statically admitted"
                        )
                    if isinstance(slot2, tuple) and slot2[0] == _SLOT_C_BAD_OP_TAG:
                        raise CompiledInputError(
                            f"event {root_symbol}: {kind} depends on unsupported arithmetic over "
                            f"EVT_SLOT_C from {slot2[1] or '<unknown>'}"
                        )
                    if isinstance(slot2, tuple) and slot2[0] == _UNKNOWN_QUEUE_TAG:
                        if strict_unknown_queue or slot2[1] == "EVT_SLOT_D":
                            raise CompiledInputError(
                                f"event {root_symbol}: {kind} consumes event queue after "
                                f"unreconstructable queue mutation ({slot2[1] or '<unknown>'})"
                            )
                    if isinstance(slot2, int):
                        # Event3A_DisplayPopup stores gEventSlots[2] in `s16 textId` (src/eventscr.c:3715).
                        raw16 = slot2 & 0xFFFF
                        resolved_id = raw16 - 0x10000 if (raw16 & 0x8000) else raw16
                        dynamic = False
                    elif isinstance(slot2, tuple) and slot2[0] == _SLOT_C_TAG:
                        slot_c_used = True
                        slot_c_origin = slot2[1]
                        slot_c_ops = slot2[2]
                if resolved_id != 0:
                    messages.add((
                        kind, resolved_id, dynamic, slot_c_used, slot_c_origin, slot_c_ops,
                        int(EventTextMode.TALK),
                    ))
        elif cmd == 0xC6:  # EV_CMD_WM_TEXT
            if extra0 is not None and not has_rel:
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                val = (extra0 & 0xFFFF) | ((extra0 >> 16) & 0xFFFF)
                messages.add(("WM_TEXT", val, False, False, None, (), int(EventTextMode.TALK)))
                target_id = val
                start_kind = "WM_TEXT"
                text_mode = int(EventTextMode.TALK)
                cont = 0
                skipped = False
        elif cmd == 0xC9:  # EV_CMD_WM_REMOVETEXT
            _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
            target_id, start_kind, cont, skipped = None, None, 0, False
        elif cmd == 0xC4:  # EV_CMD_WM_SHOWPORTRAIT
            if extra0 is not None and not has_rel:
                slot = extra0 & 0xFFFF
                fid = (extra0 >> 16) & 0xFFFF
                portraits.add(("WM_SHOWPORTRAIT", slot, fid))
        elif cmd == 0xC5:  # EV_CMD_WM_CLEARPORTRAIT
            portraits.add(("WM_CLEARPORTRAIT", arg0, -1))
        elif cmd == 0x01:  # EV_CMD_END (ENDA=sub 0 returns from CALL; ENDB=sub 1 exits all)
            if sub == 0 and call_stack:
                ret_unit, ret_sym, ret_pc, ret_entry_pc = call_stack[-1][:4]
                stack.append((
                    ret_unit, ret_sym, ret_pc, ret_entry_pc, call_stack[:-1], target_id, start_kind,
                    cont, skipped, active_mode, text_mode, next_slots, next_queue, next_slot_c_asmc,
                    next_queued,
                ))
            else:
                _exit_or_next_queued(
                    target_id, start_kind, cont, skipped, active_mode, text_mode,
                    next_slots, next_queue, next_slot_c_asmc, next_queued,
                )
            continue
        elif cmd == 0x09:  # EV_CMD_GOTO
            dest = _labels_for(cur_unit, cur_sym, cur_entry_pc).get(arg0)
            if dest is not None:
                dest_pc = dest + 1
                edge_slots = (
                    _widen_backedge_slots(cur_unit, cur_sym, dest_pc, call_stack, next_slots)
                    if dest <= pc
                    else next_slots
                )
                stack.append((
                    cur_unit, cur_sym, dest_pc, cur_entry_pc, call_stack, target_id, start_kind,
                    cont, skipped, active_mode, text_mode, edge_slots, next_queue, next_slot_c_asmc,
                    next_queued,
                ))
            else:
                _exit_or_next_queued(
                    target_id, start_kind, cont, skipped, active_mode, text_mode,
                    next_slots, next_queue, next_slot_c_asmc, next_queued,
                )
            continue
        elif cmd == 0x0C:  # EV_CMD_BRANCH (BEQ/BNE/BGE/BGT/BLE/BLT)
            taken_skip: bool | None = None
            known_branch: bool | None = None
            if extra0 is not None and not has_rel:
                s1 = extra0 & 0xFFFF
                s2 = (extra0 >> 16) & 0xFFFF
                known_branch = _eval_event_branch(
                    sub, _slot_get(slots, s1), _slot_get(slots, s2)
                )
                if pc > 0 and target_id is not None:
                    prev_cmd, prev_sub, prev_arg0 = insts[pc - 1][:3]
                    if (
                        prev_cmd == 0x03
                        and prev_sub == 0
                        and prev_arg0 in (2, 3)
                        and {s1, s2} == {0, 0xC}
                    ):
                        if sub == 1:
                            taken_skip = True
                        elif sub == 0:
                            taken_skip = False
            dest = _labels_for(cur_unit, cur_sym, cur_entry_pc).get(arg0)
            if known_branch is not False and dest is not None:
                dest_pc = dest + 1
                edge_slots = (
                    _widen_backedge_slots(cur_unit, cur_sym, dest_pc, call_stack, next_slots)
                    if dest <= pc
                    else next_slots
                )
                stack.append((
                    cur_unit, cur_sym, dest_pc, cur_entry_pc, call_stack, target_id, start_kind,
                    cont, skipped or (taken_skip is True),
                    active_mode, text_mode, edge_slots, next_queue, next_slot_c_asmc, next_queued,
                ))
            if known_branch is not True:
                stack.append((
                    cur_unit, cur_sym, pc + 1, cur_entry_pc, call_stack, target_id, start_kind,
                    cont, skipped or (taken_skip is False),
                    active_mode, text_mode, next_slots, next_queue, next_slot_c_asmc, next_queued,
                ))
            continue

        stack.append((
            cur_unit, cur_sym, pc + 1, cur_entry_pc, call_stack, target_id, start_kind, cont,
            skipped, active_mode, text_mode, next_slots, next_queue, next_slot_c_asmc, next_queued,
        ))

    def _unpack_sc_prov(sc_prov: Any) -> tuple[int | None, str | None]:
        if isinstance(sc_prov, tuple) and len(sc_prov) == 2:
            return int(sc_prov[0]), sc_prov[1]
        return None, sc_prov

    def _sc_sort_key(sc_prov: Any) -> tuple[int, str]:
        u, fn = _unpack_sc_prov(sc_prov)
        return (-1 if u is None else u, fn or "")

    def _msg_rec(
        entry: tuple[str, int, bool, bool, Any, tuple[Any, ...], int]
    ) -> dict[str, Any]:
        k, tid, dyn, sc_used, sc_prov, sc_ops, tmode = entry
        rec: dict[str, Any] = {"symbol": root_symbol, "kind": k, "target_id": tid, "dynamic": dyn}
        if sc_used:
            sc_u, sc_fn = _unpack_sc_prov(sc_prov)
            rec["slot_c_consumer"] = True
            rec["slot_c_asmc"] = sc_fn
            if sc_u is not None:
                rec["slot_c_unit"] = sc_u
            rec["text_mode"] = tmode
            if sc_ops:
                rec["slot_c_ops"] = [[op[0], op[1], op[2]] for op in sc_ops]
        return rec

    cont_records: list[dict[str, Any]] = [
        {
            "symbol": root_symbol,
            "target_id": tid,
            "start_kind": k,
            "continuation_count": c,
            "dialogue_skipped": sk,
            "text_mode": m,
        }
        for tid, k, c, sk, m in sorted(continuations_found)
    ]
    for sc_prov, sc_ops, k, c, sk, m in sorted(
        slot_c_continuations_found,
        key=lambda e: (_sc_sort_key(e[0]), e[1], e[2], e[3], e[4], e[5]),
    ):
        sc_u, sc_fn = _unpack_sc_prov(sc_prov)
        crec: dict[str, Any] = {
            "symbol": root_symbol,
            "target_id": None,
            "slot_c_consumer": True,
            "slot_c_asmc": sc_fn,
            "start_kind": k,
            "continuation_count": c,
            "dialogue_skipped": sk,
            "text_mode": m,
        }
        if sc_u is not None:
            crec["slot_c_unit"] = sc_u
        if sc_ops:
            crec["slot_c_ops"] = [[op[0], op[1], op[2]] for op in sc_ops]
        cont_records.append(crec)

    return (
        [
            _msg_rec(entry)
            for entry in sorted(
                messages,
                key=lambda e: (e[0], e[1], e[2], e[3], _sc_sort_key(e[4]), e[5], e[6]),
            )
        ],
        [
            {
                "symbol": root_symbol,
                "kind": k,
                "slot": sl,
                "portrait_id": (None if fid < 0 else fid),
            }
            for k, sl, fid in sorted(portraits)
        ],
        cont_records,
    )


def _decode_eventscr_bytecode(
    symbol: str,
    raw: bytes,
    rel_map: Mapping[int, str],
    *,
    event_typedef: str = "EventScr",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]] | None:
    ir = _parse_eventscr_ir(symbol, raw, rel_map, event_typedef=event_typedef)
    if ir is None:
        return None
    return _decode_eventscr_ir(symbol, {symbol: ir})


def _split_top_level(text: str, delimiter: str = ",") -> list[str]:
    parts: list[str] = []
    start = 0
    depth = 0
    in_string: str | None = None
    escaped = False
    for index, char in enumerate(text):
        if in_string is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == in_string:
                in_string = None
            continue
        if char in ('"', "'"):
            in_string = char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char == delimiter and depth == 0:
            parts.append(text[start:index])
            start = index + 1
    parts.append(text[start:])
    return parts


def _matching_paren(text: str, opening: int) -> int | None:
    depth = 0
    in_string: str | None = None
    escaped = False
    for index in range(opening, len(text)):
        char = text[index]
        if in_string is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == in_string:
                in_string = None
            continue
        if char in ('"', "'"):
            in_string = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index
    return None


_C_INT_CAST_SPECS: Mapping[str, tuple[int, bool]] = {
    "s8": (8, True),
    "int8_t": (8, True),
    "signed char": (8, True),
    "u8": (8, False),
    "uint8_t": (8, False),
    "unsigned char": (8, False),
    "char": (8, False),  # ARM EABI / arm-none-eabi-gcc default char is unsigned
    "bool8": (8, False),
    "s16": (16, True),
    "int16_t": (16, True),
    "short": (16, True),
    "short int": (16, True),
    "signed short": (16, True),
    "signed short int": (16, True),
    "u16": (16, False),
    "uint16_t": (16, False),
    "unsigned short": (16, False),
    "unsigned short int": (16, False),
    "short unsigned": (16, False),
    "short unsigned int": (16, False),
    "short signed": (16, True),
    "short signed int": (16, True),
    "s32": (32, True),
    "int32_t": (32, True),
    "int": (32, True),
    "signed": (32, True),
    "signed int": (32, True),
    "long": (32, True),
    "long int": (32, True),
    "signed long": (32, True),
    "signed long int": (32, True),
    "long signed": (32, True),
    "long signed int": (32, True),
    "u32": (32, False),
    "uint32_t": (32, False),
    "unsigned": (32, False),
    "unsigned int": (32, False),
    "unsigned long": (32, False),
    "unsigned long int": (32, False),
    "long unsigned": (32, False),
    "long unsigned int": (32, False),
    "s64": (64, True),
    "int64_t": (64, True),
    "long long": (64, True),
    "long long int": (64, True),
    "signed long long": (64, True),
    "signed long long int": (64, True),
    "long long signed": (64, True),
    "long long signed int": (64, True),
    "u64": (64, False),
    "uint64_t": (64, False),
    "unsigned long long": (64, False),
    "unsigned long long int": (64, False),
    "long long unsigned": (64, False),
    "long long unsigned int": (64, False),
}


def _parse_c_int_cast(
    type_text: str,
    *,
    plain_char_signed: bool = False,
    typedef_int_specs: Mapping[str, tuple[int, bool]] | None = None,
) -> tuple[int, bool] | None:
    """Return (bit_width, is_signed) for a C integer cast type, or None if non-integer/unknown."""
    cleaned = re.sub(r"\b(?:const|volatile|restrict)\b", " ", type_text)
    cleaned = " ".join(cleaned.split())
    if cleaned == "char":
        return (8, plain_char_signed)
    spec = _C_INT_CAST_SPECS.get(cleaned)
    if spec is not None:
        return spec
    if typedef_int_specs is not None:
        return typedef_int_specs.get(cleaned)
    return None


def _collect_dwarf_int_typedefs(
    dies: Mapping[int, dict[str, Any]],
) -> dict[tuple[str | None, str], tuple[int, bool] | None]:
    """Map (enclosing_func_or_None, typedef_or_enum_name) in DWARF to (bit_width, is_signed).

    Conflicting definitions within the same (scope, name) resolve to None (ambiguous -> fail closed)
    so function-local typedefs never overwrite or conflate across scopes (4924131100).
    """
    parent_of: dict[int, int] = {}
    for parent_off, p_die in dies.items():
        for child_off in p_die.get("children", ()):
            parent_of[child_off] = parent_off

    def _enclosing_sub(off: int) -> str | None:
        cur_o = parent_of.get(off)
        seen_o: set[int] = set()
        while cur_o is not None and cur_o in dies and cur_o not in seen_o:
            seen_o.add(cur_o)
            d = dies[cur_o]
            if d["tag"] == "DW_TAG_subprogram":
                return _die_name(dies, d)
            cur_o = parent_of.get(cur_o)
        return None

    specs: dict[tuple[str | None, str], tuple[int, bool] | None] = {}

    def _record_spec(scope: str | None, key: str, spec: tuple[int, bool]) -> None:
        full_key = (scope, key)
        if full_key not in specs:
            specs[full_key] = spec
        elif specs[full_key] != spec:
            specs[full_key] = None

    for die_off, die in dies.items():
        tag = die["tag"]
        if tag not in ("DW_TAG_typedef", "DW_TAG_enumeration_type"):
            continue
        name = _die_name(dies, die)
        if not name:
            continue
        scope = _enclosing_sub(die_off)
        if tag == "DW_TAG_enumeration_type":
            bsize = _parse_dwarf_int(die["attrs"].get("DW_AT_byte_size", ""))
            if not bsize or bsize <= 0:
                continue
            utype = _die_type_ref(dies, die)
            is_signed = True
            if utype is not None and utype in dies:
                enc = dies[utype]["attrs"].get("DW_AT_encoding", "")
                if "unsigned" in enc or _parse_dwarf_int(enc) in (7, 8):
                    is_signed = False
            _record_spec(scope, f"enum {name}", (bsize * 8, is_signed))
            continue
        cur: dict[str, Any] | None = die
        seen: set[int] = set()
        while cur is not None and cur["offset"] not in seen:
            seen.add(cur["offset"])
            ctag = cur["tag"]
            if ctag in (
                "DW_TAG_typedef",
                "DW_TAG_const_type",
                "DW_TAG_volatile_type",
                "DW_TAG_restrict_type",
            ):
                nxt = _die_type_ref(dies, cur)
                cur = dies.get(nxt) if nxt is not None else None
                continue
            if ctag == "DW_TAG_base_type":
                bsize = _parse_dwarf_int(cur["attrs"].get("DW_AT_byte_size", ""))
                enc = cur["attrs"].get("DW_AT_encoding", "")
                code = _parse_dwarf_int(enc)
                if bsize and bsize > 0 and (
                    "signed" in enc
                    or "unsigned" in enc
                    or "boolean" in enc
                    or code in (2, 5, 6, 7, 8)
                ):
                    is_signed = (
                        False
                        if ("unsigned" in enc or "boolean" in enc or code in (2, 7, 8))
                        else True
                    )
                    _record_spec(scope, name, (bsize * 8, is_signed))
            elif ctag == "DW_TAG_enumeration_type":
                bsize = _parse_dwarf_int(cur["attrs"].get("DW_AT_byte_size", ""))
                if bsize and bsize > 0:
                    utype = _die_type_ref(dies, cur)
                    is_signed = True
                    if utype is not None and utype in dies:
                        enc = dies[utype]["attrs"].get("DW_AT_encoding", "")
                        if "unsigned" in enc or _parse_dwarf_int(enc) in (7, 8):
                            is_signed = False
                    _record_spec(scope, name, (bsize * 8, is_signed))
            break
    return specs


def _collect_dwarf_elem_specs(
    dies: Mapping[int, dict[str, Any]],
) -> tuple[
    dict[tuple[str | None, str], tuple[int, bool] | None],
    dict[tuple[str | None, str], tuple[int, bool] | None],
]:
    """Map (enclosing_func_or_None, var_name) to scalar element (bits, signed) for pointers and arrays."""
    parent_of: dict[int, int] = {}
    for parent_off, p_die in dies.items():
        for child_off in p_die.get("children", ()):
            parent_of[child_off] = parent_off

    def _enclosing_sub(off: int) -> str | None:
        cur_o = parent_of.get(off)
        seen_o: set[int] = set()
        while cur_o is not None and cur_o in dies and cur_o not in seen_o:
            seen_o.add(cur_o)
            d = dies[cur_o]
            if d["tag"] == "DW_TAG_subprogram":
                return _die_name(dies, d)
            cur_o = parent_of.get(cur_o)
        return None

    ptr_specs: dict[tuple[str | None, str], tuple[int, bool] | None] = {}
    arr_specs: dict[tuple[str | None, str], tuple[int, bool] | None] = {}

    def _record(
        table: dict[tuple[str | None, str], tuple[int, bool] | None],
        scope: str | None,
        name: str,
        spec: tuple[int, bool] | None,
    ) -> None:
        k = (scope, name)
        if k not in table:
            table[k] = spec
        elif table[k] != spec:
            table[k] = None

    for die_off, die in dies.items():
        if die["tag"] not in ("DW_TAG_variable", "DW_TAG_formal_parameter"):
            continue
        name = _die_name(dies, die)
        if not name:
            continue
        toff = _die_type_ref(dies, die)
        if toff is None:
            continue
        udie, _ = _unwrap_type(dies, toff)
        if udie is None:
            continue
        scope = _enclosing_sub(die_off)
        if udie["tag"] == "DW_TAG_pointer_type":
            ptoff = _die_ref(udie, "DW_AT_type")
            es = _scalar_int_spec(dies, ptoff) if ptoff is not None else None
            _record(ptr_specs, scope, name, (es[0] * 8, bool(es[1])) if es is not None else None)
        elif udie["tag"] == "DW_TAG_array_type":
            eoff = _die_ref(udie, "DW_AT_type")
            while eoff is not None:
                edie, _ = _unwrap_type(dies, eoff)
                if edie is not None and edie["tag"] == "DW_TAG_array_type":
                    eoff = _die_ref(edie, "DW_AT_type")
                else:
                    break
            es = _scalar_int_spec(dies, eoff) if eoff is not None else None
            _record(arr_specs, scope, name, (es[0] * 8, bool(es[1])) if es is not None else None)
    return ptr_specs, arr_specs


def _collect_dwarf_ptr_byte_sizes(
    dies: Mapping[int, dict[str, Any]],
) -> dict[tuple[str | None, str], int | None]:
    """Map (enclosing_func_or_None, ptr_var_name) to pointed-to element byte size from DWARF."""
    parent_of: dict[int, int] = {}
    for parent_off, p_die in dies.items():
        for child_off in p_die.get("children", ()):
            parent_of[child_off] = parent_off

    def _enclosing_sub(off: int) -> str | None:
        cur_o = parent_of.get(off)
        seen_o: set[int] = set()
        while cur_o is not None and cur_o in dies and cur_o not in seen_o:
            seen_o.add(cur_o)
            d = dies[cur_o]
            if d["tag"] == "DW_TAG_subprogram":
                return _die_name(dies, d)
            cur_o = parent_of.get(cur_o)
        return None

    sizes: dict[tuple[str | None, str], int | None] = {}
    for die_off, die in dies.items():
        if die["tag"] not in ("DW_TAG_variable", "DW_TAG_formal_parameter"):
            continue
        name = _die_name(dies, die)
        if not name:
            continue
        toff = _die_type_ref(dies, die)
        if toff is None:
            continue
        udie, _ = _unwrap_type(dies, toff)
        if udie is None or udie["tag"] != "DW_TAG_pointer_type":
            continue
        ptoff = _die_ref(udie, "DW_AT_type")
        bsz = _type_byte_size(dies, ptoff) if ptoff is not None else None
        k = (_enclosing_sub(die_off), name)
        if k not in sizes:
            sizes[k] = bsz
        elif sizes[k] != bsz:
            sizes[k] = None
    return sizes


def _strip_outer_parens(expr: str) -> str:
    s = expr.strip()
    while len(s) >= 2 and s[0] == "(" and _matching_paren(s, 0) == len(s) - 1:
        s = s[1:-1].strip()
    return s


def _split_postfix_chain(expr: str) -> tuple[str, list[tuple[str, str]]]:
    """Parse a whitespace-free C expression into `(base, [(op, arg), ...])` for `.`, `->`, `[...]`."""
    s = _strip_outer_parens(expr)
    if not s:
        return s, []
    if s[0] == "(":
        close_i = _matching_paren(s, 0)
        if close_i is None:
            return s, []
        base = _strip_outer_parens(s[1:close_i])
        i = close_i + 1
    elif s[0] == "*":
        m_id = re.match(r"^\*[A-Za-z_]\w*", s)
        if not m_id:
            return s, []
        base = m_id.group(0)
        i = m_id.end()
    else:
        m_id = re.match(r"^[A-Za-z_]\w*", s)
        if not m_id:
            return s, []
        base = m_id.group(0)
        i = m_id.end()
    steps: list[tuple[str, str]] = []
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == ".":
            m_f = re.match(r"^[A-Za-z_]\w*", s[i + 1 :])
            if not m_f:
                return s, []
            steps.append((".", m_f.group(0)))
            i += 1 + m_f.end()
        elif ch == "-" and i + 1 < n and s[i + 1] == ">":
            m_f = re.match(r"^[A-Za-z_]\w*", s[i + 2 :])
            if not m_f:
                return s, []
            steps.append(("->", m_f.group(0)))
            i += 2 + m_f.end()
        elif ch == "[":
            depth_b = 0
            depth_p = 0
            close_b: int | None = None
            for j in range(i, n):
                cj = s[j]
                if cj == "[":
                    depth_b += 1
                elif cj == "]":
                    depth_b -= 1
                    if depth_b == 0 and depth_p == 0:
                        close_b = j
                        break
                elif cj == "(":
                    depth_p += 1
                elif cj == ")":
                    depth_p -= 1
            if close_b is None:
                return s, []
            steps.append(("[", s[i + 1 : close_b]))
            i = close_b + 1
        else:
            return s, []
    return base, steps


def _format_postfix_chain(base: str, steps: Sequence[tuple[str, str]]) -> str:
    if not steps:
        return base
    b = _strip_outer_parens(base)
    needs_parens = bool(
        not re.fullmatch(r"[A-Za-z_]\w*", b)
        and (
            b.startswith(("&", "*"))
            or any(c in b for c in ("+", "-", "/", "%", "?", ":", ","))
        )
    )
    if needs_parens:
        # Don't double-parenthesize a clean postfix chain without binary/unary ops.
        sub_b, sub_steps = _split_postfix_chain(b)
        if sub_steps and re.fullmatch(r"[A-Za-z_]\w*", sub_b):
            needs_parens = False
    out = f"({b})" if needs_parens else b
    for op, arg in steps:
        if op == "[":
            out += f"[{arg}]"
        else:
            out += f"{op}{arg}"
    return out


def _split_top_level_byte_offset(expr: str) -> tuple[str, str, int] | None:
    """Split top-level `<lhs>+<int>` or `<lhs>-<int>` (ignoring `->` and nested `()`/`[]`)."""
    s = _strip_outer_parens(expr)
    depth_p = 0
    depth_b = 0
    split_idx = -1
    split_op = ""
    n = len(s)
    for i, ch in enumerate(s):
        if ch == "(":
            depth_p += 1
        elif ch == ")":
            depth_p -= 1
        elif ch == "[":
            depth_b += 1
        elif ch == "]":
            depth_b -= 1
        elif depth_p == 0 and depth_b == 0 and i > 0 and ch in ("+", "-"):
            if ch == "-" and i + 1 < n and s[i + 1] == ">":
                continue
            prev = s[i - 1]
            if prev in ("+", "-", "*", "/", "%", "&", "|", "^", "=", "<", ">", "!", "?", ":", ","):
                continue
            split_idx = i
            split_op = ch
    if split_idx <= 0:
        return None
    lhs = s[:split_idx].strip()
    rhs = s[split_idx + 1 :].strip()
    if not lhs or not re.fullmatch(r"(?:0[xX][0-9A-Fa-f]+|\d+)", rhs):
        return None
    return lhs, split_op, int(rhs, 0)


def _apply_indexed_offset(base_amp_expr: str, delta_idx: int) -> str | None:
    """Apply an integer element-index offset to an `&...` array/element address expression."""
    if not base_amp_expr.startswith("&"):
        return None
    inner = _strip_outer_parens(base_amp_expr[1:])
    lb, lsteps = _split_postfix_chain(inner)
    if not lb:
        return None
    if lsteps and lsteps[-1][0] == "[" and re.fullmatch(r"\d+", lsteps[-1][1]):
        new_idx = int(lsteps[-1][1]) + delta_idx
        if new_idx < 0:
            return None
        new_steps = lsteps[:-1] + ([] if new_idx == 0 else [("[", str(new_idx))])
        return "&" + _format_postfix_chain(lb, new_steps)
    if delta_idx < 0:
        return None
    if delta_idx == 0:
        return "&" + _format_postfix_chain(lb, lsteps)
    return "&" + _format_postfix_chain(lb, lsteps + [("[", str(delta_idx))])


def _canonicalize_ptr_expr(expr: str, *, is_text_ptr: bool = False) -> str:
    """Canonicalize C address/member/deref identities (`&(&h)->a` -> `&h.a`, `&(*p).a` -> `&p->a`, etc.)."""
    cur = re.sub(r"\s+", "", expr)
    for _ in range(8):
        prev = cur
        cur = _strip_outer_parens(cur)
        if not cur:
            return cur
        if cur.startswith("&"):
            inner = _strip_outer_parens(cur[1:])
            base, steps = _split_postfix_chain(inner)
            if base.startswith("*"):
                deref_inner = _strip_outer_parens(base[1:])
                if not steps:
                    cur = deref_inner
                    continue
                if steps[0][0] == ".":
                    base = deref_inner
                    steps = [("->", steps[0][1])] + steps[1:]
            while steps and steps[0][0] == "->" and base.startswith("&"):
                y = _strip_outer_parens(base[1:])
                y_base, y_steps = _split_postfix_chain(y)
                if not y_base:
                    break
                base = y_base
                steps = y_steps + [(".", steps[0][1])] + steps[1:]
            # Normalize `&(&Y)[0]...` -> `&Y...` and trailing / pre-`.` `[0]` on address-of array elements,
            # while NEVER collapsing `[0]` immediately followed by another `[` (preserving 2D `&a[0][1]` != `&a[1]`).
            changed_zero = True
            while changed_zero and steps:
                changed_zero = False
                if base.startswith("&") and steps[0] == ("[", "0") and (
                    len(steps) == 1 or steps[1][0] != "["
                ):
                    y = _strip_outer_parens(base[1:])
                    y_base, y_steps = _split_postfix_chain(y)
                    if y_base:
                        base = y_base
                        steps = y_steps + steps[1:]
                        changed_zero = True
                        continue
                for k in range(len(steps) - 1, -1, -1):
                    if steps[k] == ("[", "0") and (
                        k == len(steps) - 1 or steps[k + 1][0] != "["
                    ):
                        steps = steps[:k] + steps[k + 1 :]
                        changed_zero = True
                        break
            cur = "&" + _format_postfix_chain(base, steps)
        elif cur.startswith("*"):
            inner = _strip_outer_parens(cur[1:])
            if inner.startswith("&"):
                cur = _strip_outer_parens(inner[1:])
        else:
            if is_text_ptr:
                off_parts = _split_top_level_byte_offset(cur)
                if off_parts is not None:
                    o_lhs, o_op, o_bytes = off_parts
                    if o_bytes == 0:
                        cur = _canonicalize_ptr_expr(o_lhs, is_text_ptr=True)
                        continue
                    # Native struct Text is 8 bytes (include/fontgrp.h); GCC lowers `ptr + k` to `ptr + 8*k`.
                    if o_bytes % 8 == 0:
                        lhs_c = _canonicalize_ptr_expr(o_lhs, is_text_ptr=True)
                        delta = (o_bytes // 8) if o_op == "+" else -(o_bytes // 8)
                        rewritten = _apply_indexed_offset(lhs_c, delta)
                        if rewritten is not None:
                            cur = rewritten
                            continue
            base, steps = _split_postfix_chain(cur)
            if steps and steps[0][0] == "->" and base.startswith("&"):
                y = _strip_outer_parens(base[1:])
                y_base, y_steps = _split_postfix_chain(y)
                if y_base:
                    cur = _format_postfix_chain(y_base, y_steps + [(".", steps[0][1])] + steps[1:])
        if cur == prev:
            break
    return cur


_FIXED_WIDTH_SURFACE_ALLOC_FNS: Mapping[str, str] = {
    "UnitList_SetupDisplay": "character_name_40",
    "PrepItemUse_InitDisplay": "class_name_64",
    "BattleForecast_Init": "item_name_56",
}
_FIXED_WIDTH_SURFACE_RESOLVER_APIS: Mapping[str, str] = {
    "GetCharacterDisplayNameForWidth": "character_name_40",
    "GetClassDisplayNameForWidth": "class_name_64",
    "GetItemDisplayNameForWidth": "item_name_56",
}
_FIXED_WIDTH_SURFACE_RESOLVER_RE = re.compile(
    r"\b(" + "|".join(_FIXED_WIDTH_SURFACE_RESOLVER_APIS) + r")\s*\("
)
_MEMBER_PTR_ASSIGN_RE = re.compile(
    r"(?<![=!<>.\w>])([A-Za-z_]\w*(?:\s*(?:\.|->)\s*[A-Za-z_]\w*|\s*\[[^\[\]]+\])+)\s*=(?!=)([^;]+);"
)


def _matches_fixed_width_surface_handle(surface: str, hkey: str) -> bool:
    """Return True if canonical Text* handle `hkey` owns the audited fixed-width surface."""
    if surface == "character_name_40":
        return hkey == "&gUnitlistscreen_2" or hkey.startswith("&gUnitlistscreen_2[")
    if surface == "class_name_64":
        # TEXT_PREPITEM_CLASS == 8 (include/prepscreen.h); `texts = gPrepItemTexts; texts + 64`
        # and `&gPrepItemTexts[TEXT_PREPITEM_CLASS]` both canonicalize to `&gPrepItemTexts[8]`.
        return hkey == "&gPrepItemTexts[8]"
    if surface == "item_name_56":
        return hkey.endswith("->itemNameText") or hkey.endswith(".itemNameText")
    return False


_TEXT_FIELD_WRITE_RE = re.compile(r"(?:(\.)|(->))\s*(x|tile_width)\b")
_GETSTRING_SINGLE_RE = re.compile(r"\b(GetStringFromIndex)\s*\(")
_SUBTITLE_HELP_CALL_RE = re.compile(r"\b(StartSubtitleHelp)\s*\(")
_SET_EVENT_SLOT_C_RE = re.compile(r"\b(SetEventSlotC)\s*\(")
_TU_FONT_RE = re.compile(
    r"\b(InitTextFont|ResetText|InitSystemTextFont|InitTalkTextFont|SetTextFont|SetTextFontGlyphs)\s*\("
)
_TEXT_ASSIGN_OP_RE = re.compile(r"^(<<=|>>=|[+\-*/%&|^]=|=(?!=))")


def _extract_member_lhs_receiver(
    masked_text: str, raw_text: str, op_pos: int
) -> tuple[int, str] | None:
    """Walk backward from `.` or `->` at `op_pos` to extract `(recv_start, raw_recv)`."""
    end_idx = op_pos - 1
    while end_idx >= 0 and masked_text[end_idx].isspace():
        end_idx -= 1
    if end_idx < 0:
        return None
    end_ch = masked_text[end_idx]
    if not (end_ch.isalnum() or end_ch in ("_", ")", "]")):
        return None
    cur_end = end_idx + 1
    i = end_idx
    while i >= 0:
        ch = masked_text[i]
        if ch == ")":
            depth = 0
            j = i
            while j >= 0:
                if masked_text[j] == ")":
                    depth += 1
                elif masked_text[j] == "(":
                    depth -= 1
                    if depth == 0:
                        break
                j -= 1
            if depth != 0:
                return None
            i = j - 1
            k = i
            while k >= 0 and masked_text[k].isspace():
                k -= 1
            if k >= 0 and (masked_text[k].isalnum() or masked_text[k] == "_"):
                m_start = k
                while m_start > 0 and (
                    masked_text[m_start - 1].isalnum() or masked_text[m_start - 1] == "_"
                ):
                    m_start -= 1
                word = masked_text[m_start : k + 1]
                if word not in _C_KEYWORDS:
                    i = m_start - 1
        elif ch == "]":
            depth = 0
            j = i
            while j >= 0:
                if masked_text[j] == "]":
                    depth += 1
                elif masked_text[j] == "[":
                    depth -= 1
                    if depth == 0:
                        break
                j -= 1
            if depth != 0:
                return None
            i = j - 1
            while i >= 0 and masked_text[i].isspace():
                i -= 1
            continue
        elif ch.isalnum() or ch == "_":
            j = i
            while j > 0 and (masked_text[j - 1].isalnum() or masked_text[j - 1] == "_"):
                j -= 1
            word = masked_text[j : i + 1]
            if word in _C_KEYWORDS:
                return None
            i = j - 1
        else:
            break
        k = i
        while k >= 0 and masked_text[k].isspace():
            k -= 1
        if (
            k >= 0
            and masked_text[k] == "."
            and not (k >= 2 and masked_text[k - 2 : k + 1] == "...")
        ):
            k -= 1
            while k >= 0 and masked_text[k].isspace():
                k -= 1
            i = k
            continue
        if k >= 1 and masked_text[k] == ">" and masked_text[k - 1] == "-":
            k -= 2
            while k >= 0 and masked_text[k].isspace():
                k -= 1
            i = k
            continue
        break
    recv_start = i + 1
    while recv_start < cur_end and masked_text[recv_start].isspace():
        recv_start += 1
    raw_recv = raw_text[recv_start:cur_end].strip()
    if not raw_recv:
        return None
    return recv_start, raw_recv


def _extract_assign_rhs(
    masked_text: str, raw_text: str, start_idx: int
) -> tuple[str, int] | None:
    """Scan forward from after an assignment operator to the end of its assignment-expression RHS."""
    n = len(masked_text)
    i = start_idx
    while i < n and masked_text[i].isspace():
        i += 1
    if i >= n:
        return None
    depth_p = 0
    depth_b = 0
    depth_c = 0
    j = i
    while j < n:
        ch = masked_text[j]
        if ch == "(":
            depth_p += 1
        elif ch == ")":
            if depth_p == 0:
                break
            depth_p -= 1
        elif ch == "[":
            depth_b += 1
        elif ch == "]":
            if depth_b == 0:
                break
            depth_b -= 1
        elif ch == "{":
            depth_c += 1
        elif ch == "}":
            if depth_c == 0:
                break
            depth_c -= 1
        elif depth_p == 0 and depth_b == 0 and depth_c == 0 and ch in (";", ","):
            break
        j += 1
    rhs = raw_text[i:j].strip()
    if not rhs:
        return None
    return rhs, j


def _dynamic_text_handle_base(hkey: str) -> str | None:
    """Return dynamic array/pointer base for a non-constant indexed/offset Text* handle key."""
    if not hkey or hkey in ("<unresolved_alias>", "<mutated>"):
        return None
    if hkey.startswith("&"):
        inner = _strip_outer_parens(hkey[1:])
        base, steps = _split_postfix_chain(inner)
        if not base or not steps:
            return None
        for idx, (op, arg) in enumerate(steps):
            if op == "[" and not re.fullmatch(r"\d+", arg):
                return "&" + _format_postfix_chain(base, steps[:idx])
        return None
    if _split_top_level_byte_offset(hkey) is None:
        m_dyn = re.match(r"^([A-Za-z_]\w*)[+-]", hkey)
        if m_dyn is not None and not hkey[m_dyn.end() - 1 :].startswith("->"):
            return m_dyn.group(1)
    return None


def _handle_matches_dynamic_base(hkey: str, dyn_base: str) -> bool:
    """Return True when concrete handle `hkey` may alias dynamic array/pointer base `dyn_base`."""
    if dyn_base.startswith("&"):
        bare = dyn_base[1:]
        return (
            hkey == dyn_base
            or hkey.startswith(dyn_base + "[")
            or hkey == bare
            or hkey.startswith((bare + "+", bare + "-"))
        )
    return (
        hkey == dyn_base
        or hkey == f"&{dyn_base}"
        or hkey.startswith((f"{dyn_base}+", f"{dyn_base}-", f"&{dyn_base}["))
    )


def _collect_dwarf_buffer_sizes(
    dies: Mapping[int, dict[str, Any]],
) -> tuple[
    dict[tuple[str | None, str], tuple[int, tuple[int, ...]] | None],
    dict[tuple[str, str], tuple[int, tuple[int, ...]]],
]:
    """Extract fixed-size array (elem_bytes, dims) for DWARF variables and struct/union members."""
    parent_of: dict[int, int] = {}
    for parent_off, p_die in dies.items():
        for child_off in p_die.get("children", ()):
            parent_of[child_off] = parent_off

    def _enclosing_sub(off: int) -> str | None:
        cur_o = parent_of.get(off)
        seen_o: set[int] = set()
        while cur_o is not None and cur_o in dies and cur_o not in seen_o:
            seen_o.add(cur_o)
            d = dies[cur_o]
            if d["tag"] == "DW_TAG_subprogram":
                return _die_name(dies, d)
            cur_o = parent_of.get(cur_o)
        return None

    def _fixed_array_spec(type_off: int | None) -> tuple[int, tuple[int, ...]] | None:
        cur_off = type_off
        dims: list[int] = []
        seen: set[int] = set()
        while cur_off is not None and cur_off not in seen:
            seen.add(cur_off)
            cur_die, _ = _unwrap_type(dies, cur_off)
            if cur_die is None or cur_die["tag"] != "DW_TAG_array_type":
                break
            sub_dims = [
                _subrange_count(dies[c_off])
                for c_off in cur_die["children"]
                if dies[c_off]["tag"] == "DW_TAG_subrange_type"
            ]
            if not sub_dims or any(d is None or d < 0 for d in sub_dims):
                return None
            dims.extend(int(d) for d in sub_dims if d is not None)
            cur_off = _die_ref(cur_die, "DW_AT_type")
        if not dims:
            return None
        elem_die, _ = _unwrap_type(dies, cur_off)
        if elem_die is not None and elem_die["tag"] == "DW_TAG_pointer_type":
            return None
        elem_size = _type_byte_size(dies, cur_off)
        if elem_size is None or elem_size <= 0:
            return None
        return (elem_size, tuple(dims))

    var_specs: dict[tuple[str | None, str], tuple[int, tuple[int, ...]] | None] = {}
    member_specs: dict[tuple[str, str], tuple[int, tuple[int, ...]]] = {}

    for die_off, die in dies.items():
        tag = die["tag"]
        if tag == "DW_TAG_variable":
            name = _die_name(dies, die)
            if not name:
                continue
            spec = _fixed_array_spec(_die_type_ref(dies, die))
            if spec is None:
                continue
            key = (_enclosing_sub(die_off), name)
            if key not in var_specs:
                var_specs[key] = spec
            elif var_specs[key] != spec:
                var_specs[key] = None
        elif tag in ("DW_TAG_structure_type", "DW_TAG_union_type"):
            if not die["children"] and "DW_AT_declaration" in die["attrs"]:
                continue
            tkey = f"die:0x{die['offset']:x}"
            for child_off in die["children"]:
                child = dies[child_off]
                if child["tag"] != "DW_TAG_member":
                    continue
                mname = _die_name(dies, child)
                if not mname:
                    continue
                spec = _fixed_array_spec(_die_ref(child, "DW_AT_type"))
                if spec is not None:
                    member_specs[(tkey, mname)] = spec
    return var_specs, member_specs


def _strip_outer_parens_balanced(expr: str) -> str:
    cur = expr.strip()
    while cur.startswith("(") and cur.endswith(")"):
        close = _matching_paren(cur, 0)
        if close == len(cur) - 1:
            cur = cur[1:-1].strip()
        else:
            break
    return cur


_PTR_CAST_PREFIX_RE = re.compile(
    r"^\(\s*(?P<ptype>(?:(?:const|volatile|restrict|unsigned|signed|short|long|struct|union|enum)\s+)*"
    r"[A-Za-z_]\w*(?:\s+(?:const|volatile|restrict|unsigned|signed|short|long))*\s*\*+(?:\s*(?:const|volatile|restrict))*)\s*\)\s*"
)


def _strip_outer_ptr_casts(
    expr: str,
    *,
    plain_char_signed: bool = False,
    typedef_int_specs: Mapping[str, tuple[int, bool]] | None = None,
) -> tuple[str, int | None]:
    """Strip balanced outer parens and C pointer casts, returning (inner_expr, last_pointee_bytes)."""
    cur = _strip_outer_parens_balanced(expr)
    last_pointee_bytes: int | None = None
    while True:
        cm = _PTR_CAST_PREFIX_RE.match(cur)
        if cm is None:
            break
        ptype = cm.group("ptype")
        # Only track exact single-indirection pointee byte size for pointer arithmetic.
        if ptype.count("*") == 1:
            base_t = ptype.split("*", 1)[0].strip()
            if re.search(r"\bvoid\b", base_t):
                last_pointee_bytes = 1
            else:
                espec = _parse_c_pointer_elem_spec(
                    ptype,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                last_pointee_bytes = (espec[0] // 8) if espec is not None else None
        else:
            last_pointee_bytes = None
        cur = _strip_outer_parens_balanced(cur[cm.end() :])
    return cur, last_pointee_bytes


def _split_top_level_additive_any(expr: str) -> tuple[str, str, str] | None:
    """Split a trailing top-level binary '+' or '-' from expr, returning (lhs, op, rhs)."""
    depth = 0
    in_string: str | None = None
    escaped = False
    last_op: tuple[int, str] | None = None
    n = len(expr)
    idx = 0
    while idx < n:
        ch = expr[idx]
        if in_string is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_string:
                in_string = None
            idx += 1
            continue
        if ch in ('"', "'"):
            in_string = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth == 0 and ch == "-" and idx + 1 < n and expr[idx + 1] == ">":
            idx += 2
            continue
        elif depth == 0 and ch in "+-" and idx > 0:
            if idx + 1 < n and expr[idx + 1] == ch:
                idx += 2
                continue
            prev = expr[:idx].rstrip()
            if prev and prev[-1] not in "(,[+-*/%&|^?:=!<>~":
                if not (_PTR_CAST_PREFIX_RE.fullmatch(prev) or _LEADING_CAST_RE.fullmatch(prev)):
                    last_op = (idx, ch)
        idx += 1
    if last_op is None:
        return None
    op_idx, op_ch = last_op
    lhs = expr[:op_idx].strip()
    rhs = expr[op_idx + 1 :].strip()
    if not lhs or not rhs:
        return None
    return lhs, op_ch, rhs


def _apply_subscripts_to_buffer_spec(
    elem_bytes: int,
    dims: Sequence[int],
    subscripts: Sequence[str | int | None],
    *,
    plain_char_signed: bool = False,
    typedef_int_specs: Mapping[str, tuple[int, bool]] | None = None,
    expr_desc: str = "<destination buffer>",
) -> tuple[int | None, str | None]:
    """Return (remaining_capacity_bytes, unresolved_reason) for array[subscripts...]."""
    if elem_bytes <= 0 or not dims:
        return None, None
    n_sub = len(subscripts)
    n_dim = len(dims)
    if n_sub == 0:
        total = elem_bytes
        for d in dims:
            total *= d
        return total, None
    if n_sub > n_dim:
        return None, (
            f"cannot establish remaining capacity for over-subscripted "
            f"destination buffer {expr_desc!r}"
        )

    def _parse_const_sub(sub: str | int | None) -> tuple[bool, int | None]:
        if sub is None:
            return False, None
        if isinstance(sub, int):
            return True, sub
        s_txt = sub.strip()
        cleaned, casts, unres = _strip_tree_casts_checked(
            s_txt,
            plain_char_signed=plain_char_signed,
            typedef_int_specs=typedef_int_specs,
        )
        if not unres and _INT_LITERAL_RE.fullmatch(cleaned):
            return True, _apply_c_int_casts(int(cleaned, 0), casts)
        return False, None

    outer_count = n_sub if n_sub < n_dim else n_dim - 1
    for dim_i in range(outer_count):
        is_const, idx_val = _parse_const_sub(subscripts[dim_i])
        if is_const and idx_val is not None:
            if idx_val < 0 or idx_val >= dims[dim_i]:
                return None, (
                    f"out-of-range constant index {idx_val} (dimension {dims[dim_i]}) "
                    f"in destination buffer {expr_desc!r}"
                )

    if n_sub < n_dim:
        total = elem_bytes
        for d in dims[n_sub:]:
            total *= d
        return total, None

    is_const, last_val = _parse_const_sub(subscripts[-1])
    if not is_const or last_val is None:
        return None, (
            f"cannot establish remaining capacity for destination buffer {expr_desc!r} "
            "with non-constant final element index"
        )
    if last_val < 0:
        return None, (
            f"negative final element index {last_val} in destination buffer {expr_desc!r}"
        )
    return max(0, dims[-1] - last_val) * elem_bytes, None


def _parse_dst_lvalue_chain(
    expr: str,
) -> tuple[str, bool, list[str], list[tuple[str, str, list[str]]]] | None:
    """Parse a clean destination buffer lvalue: base[subs...](.|->member[subs...])*."""
    cur = _strip_outer_parens_balanced(expr)
    if cur.startswith("&"):
        cur = _strip_outer_parens_balanced(cur[1:])
    if not cur:
        return None
    pos = 0
    n = len(cur)
    # Handle GCC pointer-index lowering `(ptr + (sizetype)(i * N))->member`.
    if cur.startswith("("):
        close = _matching_paren(cur, 0)
        if close is None:
            return None
        inner = _strip_outer_parens_balanced(cur[1:close])
        after = cur[close + 1 :].lstrip()
        if not after.startswith(("->", ".")):
            return None
        bm = re.match(r"^(?:\([^)]*\)\s*)*([A-Za-z_]\w*)\b", inner)
        if bm is None or bm.group(1) in _C_KEYWORDS:
            return None
        base_name = bm.group(1)
        is_call = False
        base_subs: list[str] = []
        pos = close + 1
    else:
        bm = re.match(r"^([A-Za-z_]\w*)", cur)
        if bm is None or bm.group(1) in _C_KEYWORDS:
            return None
        base_name = bm.group(1)
        pos = bm.end()
        while pos < n and cur[pos].isspace():
            pos += 1
        is_call = False
        if pos < n and cur[pos] == "(":
            close = _matching_paren(cur, pos)
            if close is None:
                return None
            is_call = True
            pos = close + 1
        base_subs = []
        while pos < n:
            while pos < n and cur[pos].isspace():
                pos += 1
            if pos >= n or cur[pos] != "[":
                break
            bd = 0
            end_b = None
            for k in range(pos, n):
                if cur[k] == "[":
                    bd += 1
                elif cur[k] == "]":
                    bd -= 1
                    if bd == 0:
                        end_b = k
                        break
            if end_b is None:
                return None
            base_subs.append(cur[pos + 1 : end_b].strip())
            pos = end_b + 1

    members: list[tuple[str, str, list[str]]] = []
    while pos < n:
        while pos < n and cur[pos].isspace():
            pos += 1
        if pos >= n:
            break
        if cur.startswith("->", pos):
            op = "->"
            pos += 2
        elif cur[pos] == ".":
            op = "."
            pos += 1
        else:
            return None
        while pos < n and cur[pos].isspace():
            pos += 1
        mm = re.match(r"^([A-Za-z_]\w*)", cur[pos:])
        if mm is None or mm.group(1) in _C_KEYWORDS:
            return None
        mname = mm.group(1)
        pos += mm.end()
        msubs: list[str] = []
        while pos < n:
            while pos < n and cur[pos].isspace():
                pos += 1
            if pos >= n or cur[pos] != "[":
                break
            bd = 0
            end_b = None
            for k in range(pos, n):
                if cur[k] == "[":
                    bd += 1
                elif cur[k] == "]":
                    bd -= 1
                    if bd == 0:
                        end_b = k
                        break
            if end_b is None:
                return None
            msubs.append(cur[pos + 1 : end_b].strip())
            pos = end_b + 1
        members.append((op, mname, msubs))
    if is_call and not members:
        return None
    return (base_name, is_call, base_subs, members)


def _is_dwarf_const_type(
    dies: Mapping[int, dict[str, Any]], type_off: int | None
) -> bool:
    """Return True if a DWARF variable/array type (or its element type) is const-qualified."""
    cur_off = type_off
    seen: set[int] = set()
    while cur_off is not None and cur_off in dies and cur_off not in seen:
        seen.add(cur_off)
        die = dies[cur_off]
        tag = die["tag"]
        if tag == "DW_TAG_const_type":
            return True
        if tag in (
            "DW_TAG_array_type",
            "DW_TAG_typedef",
            "DW_TAG_volatile_type",
            "DW_TAG_restrict_type",
        ):
            cur_off = _die_type_ref(dies, die)
            continue
        break
    return False


def _type_contains_message_fields(
    dies: Mapping[int, dict[str, Any]],
    type_off: int | None,
    _seen: set[int] | None = None,
) -> bool:
    """Return True if a DWARF type (struct/union/array) contains any retained message-ID field."""
    seen = set() if _seen is None else _seen
    cur_off = type_off
    while cur_off is not None and cur_off in dies and cur_off not in seen:
        seen.add(cur_off)
        die = dies[cur_off]
        tag = die["tag"]
        if tag in (
            "DW_TAG_array_type",
            "DW_TAG_typedef",
            "DW_TAG_const_type",
            "DW_TAG_volatile_type",
            "DW_TAG_restrict_type",
        ):
            cur_off = _die_type_ref(dies, die)
            continue
        if tag in ("DW_TAG_structure_type", "DW_TAG_union_type"):
            sname = _die_name(dies, die)
            if sname == "PopupInstruction":
                return True
            for child_off in die["children"]:
                child = dies[child_off]
                if child["tag"] != "DW_TAG_member":
                    continue
                fname = _die_name(dies, child)
                mtype = _die_type_ref(dies, child)
                _mdie, mtypedefs = _unwrap_type(dies, mtype)
                if fname in MESSAGE_FIELD_NAMES and not any(
                    t in _EXCLUDED_TYPEDEFS for t in mtypedefs
                ):
                    return True
                if _type_contains_message_fields(dies, mtype, seen):
                    return True
        break
    return False


def _detect_plain_char_signed(
    dies: Mapping[int, dict[str, Any]], argv: Sequence[str] = ()
) -> bool:
    """Determine plain `char` signedness from DWARF base-type encoding or compiler flags."""
    for die in dies.values():
        if die["tag"] != "DW_TAG_base_type":
            continue
        if _die_name(dies, die) != "char":
            continue
        enc = die["attrs"].get("DW_AT_encoding", "")
        if "unsigned" in enc:
            return False
        if "signed" in enc:
            return True
        code = _parse_dwarf_int(enc)
        if code in (5, 6):
            return True
        if code in (7, 8):
            return False
    signed = False
    for arg in argv:
        if arg == "-fsigned-char":
            signed = True
        elif arg == "-funsigned-char":
            signed = False
    return signed


def _apply_c_int_casts(value: int, casts: Sequence[Sequence[Any]]) -> int:
    """Apply a sequence of outermost-to-innermost (bits, signed) integer casts in C order."""
    result = value
    for bits, is_signed in reversed(casts):
        mask = (1 << int(bits)) - 1
        result &= mask
        if is_signed and result >= (1 << (int(bits) - 1)):
            result -= (1 << int(bits))
    return result


def _has_top_level_additive(expr: str) -> bool:
    """Return True if expr has a binary '+' or '-' at top-level paren/bracket depth."""
    depth = 0
    in_string: str | None = None
    escaped = False
    for idx, ch in enumerate(expr):
        if in_string is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_string:
                in_string = None
            continue
        if ch in ('"', "'"):
            in_string = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth == 0 and ch in "+-" and idx > 0:
            prev = expr[:idx].rstrip()
            if prev and prev[-1] not in "(,[+-*/%&|^?:=!<>":
                return True
    return False


def _strip_tree_casts_checked(
    expr: str,
    *,
    plain_char_signed: bool = False,
    typedef_int_specs: Mapping[str, tuple[int, bool]] | None = None,
) -> tuple[str, list[list[Any]], bool]:
    """Strip outer parentheses and C casts that bind to the whole expression, flagging unresolved casts."""
    text = expr.strip()
    casts: list[list[Any]] = []
    had_unresolved = False
    while True:
        if text.startswith("(") and text.endswith(")"):
            if _matching_paren(text, 0) == len(text) - 1:
                text = text[1:-1].strip()
                continue
        cast_match = _LEADING_CAST_RE.match(text)
        if cast_match:
            inner = cast_match.group(0).strip()[1:-1].strip()
            if inner and not any(ch in inner for ch in ("(", ")", ";", "==", "!=", "+", "?")):
                rest = text[cast_match.end() :].strip()
                # C cast precedence is tighter than binary +/-: in `(u8)gIds[i] + 1`,
                # `(u8)` binds only to `gIds[i]`, not to the outer sum!
                if _has_top_level_additive(rest):
                    break
                spec = _parse_c_int_cast(
                    inner,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                if spec is not None:
                    casts.append([spec[0], spec[1]])
                else:
                    had_unresolved = True
                text = rest
                continue
        break
    return text, casts, had_unresolved


def _strip_tree_casts_with_info(
    expr: str,
    *,
    plain_char_signed: bool = False,
    typedef_int_specs: Mapping[str, tuple[int, bool]] | None = None,
) -> tuple[str, list[list[Any]]]:
    text, casts, _ = _strip_tree_casts_checked(
        expr,
        plain_char_signed=plain_char_signed,
        typedef_int_specs=typedef_int_specs,
    )
    return text, casts


def _strip_tree_casts(expr: str) -> str:
    return _strip_tree_casts_with_info(expr)[0]


def _mask_c_string_literals(text: str) -> str:
    """Replace characters inside C string/char literals with same-length spaces (preserving offsets & newlines)."""
    out: list[str] = []
    in_string: str | None = None
    escaped = False
    for ch in text:
        if in_string is not None:
            if escaped:
                escaped = False
                out.append("\n" if ch == "\n" else " ")
            elif ch == "\\":
                escaped = True
                out.append(" ")
            elif ch == in_string:
                in_string = None
                out.append(ch)
            else:
                out.append("\n" if ch == "\n" else " ")
            continue
        if ch in ('"', "'"):
            in_string = ch
            out.append(ch)
        else:
            out.append(ch)
    return "".join(out)


def _is_clean_message_field_access(expr: str) -> bool:
    """Return True if expr is a clean `base.field`/`base->field` read of a retained message field."""
    fm = re.search(r"(?:\.|->)\s*([A-Za-z_]\w*)\s*$", expr)
    if not fm or fm.group(1) not in MESSAGE_FIELD_NAMES:
        return False
    if _split_top_level_additive_offset(expr) is not None:
        return False
    before = expr[: fm.start()]
    depth = 0
    for ch in before:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif depth == 0 and ch in "+-*/%&|^~<>!=":
            return False
    return True


def _iter_nested_scalar_assigns(masked_text: str) -> list[tuple[int, str, str]]:
    """Find scalar assignments nested inside larger expressions (e.g. `Consume(id = 99)`, `if ((id = f()) != 0)`)."""
    found: list[tuple[int, str, str]] = []
    n = len(masked_text)
    for m in _NESTED_SCALAR_ASSIGN_RE.finditer(masked_text):
        ident = m.group(1)
        if ident in _C_KEYWORDS:
            continue
        start = m.start(1)
        before = masked_text[:start].rstrip()
        # Skip line-start plain assignments/declarations (already collected by Pass 1b),
        # member assignments (`a.id =`, `a->id =`), and compound ops (`+=`, `==`, etc.).
        if not before:
            continue
        if before.endswith((".", "->")):
            continue
        # Only capture assignments nested after an opening delimiter, comma, operator, or keyword
        # (so `int id = 1;` declarations where `before` ends with a type identifier are skipped).
        last_ch = before[-1]
        if last_ch.isalnum() or last_ch == "_" or last_ch == "*":
            continue
        rhs_start = m.end()
        # Extract RHS up to matching top-level `,`, `)`, `]`, `;`, `&&`, `||`, `?`, `:`.
        depth = 0
        pos = rhs_start
        while pos < n:
            ch = masked_text[pos]
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                if depth == 0:
                    break
                depth -= 1
            elif depth == 0:
                if ch in ",;?:":
                    break
                if masked_text.startswith("&&", pos) or masked_text.startswith("||", pos):
                    break
            pos += 1
        rhs_txt = masked_text[rhs_start:pos].strip()
        if rhs_txt:
            found.append((start, ident, rhs_txt))
    return found


def _split_top_level_assignment(expr: str) -> tuple[str, str, str] | None:
    """Split a top-level C assignment expression (`lhs = rhs`, `lhs += rhs`, etc.) into `(lhs, op, rhs)`."""
    depth = 0
    in_string: str | None = None
    escaped = False
    n = len(expr)
    i = 0
    while i < n:
        ch = expr[i]
        if in_string is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_string:
                in_string = None
            i += 1
            continue
        if ch in ('"', "'"):
            in_string = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif depth == 0:
            for op in ("<<=", ">>=", "+=", "-=", "*=", "/=", "%=", "&=", "^=", "|="):
                if expr.startswith(op, i):
                    lhs = expr[:i].strip()
                    rhs = expr[i + len(op) :].strip()
                    if lhs and rhs:
                        return lhs, op, rhs
                    return None
            if ch == "=":
                prev = expr[i - 1] if i > 0 else ""
                nxt = expr[i + 1] if i + 1 < n else ""
                if prev not in ("=", "!", "<", ">") and nxt != "=":
                    lhs = expr[:i].strip()
                    rhs = expr[i + 1 :].strip()
                    if lhs and rhs:
                        return lhs, "=", rhs
                    return None
        i += 1
    return None


def _split_top_level_ternary(expr: str) -> tuple[str, str] | None:
    """If expr is a top-level C ternary 'cond ? then_expr : else_expr', return (then, else)."""
    depth = 0
    in_string: str | None = None
    escaped = False
    q_pos: int | None = None
    ternary_depth = 0
    for index, char in enumerate(expr):
        if in_string is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == in_string:
                in_string = None
            continue
        if char in ('"', "'"):
            in_string = char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif depth == 0:
            if char == "?":
                if q_pos is None:
                    q_pos = index
                ternary_depth += 1
            elif char == ":" and ternary_depth > 0:
                ternary_depth -= 1
                if ternary_depth == 0 and q_pos is not None:
                    return expr[q_pos + 1 : index].strip(), expr[index + 1 :].strip()
    return None


_C_UNRESOLVED_DEREF_KEYWORDS: frozenset[str] = frozenset((
    "const", "volatile", "restrict", "unsigned", "signed", "char", "short", "int",
    "long", "float", "double", "void", "struct", "union", "enum", "sizeof", "sizetype",
    "u8", "u16", "u32", "s8", "s16", "s32", "bool", "bool8",
))


def _split_top_level_additive_offset(expr: str) -> tuple[str, int] | None:
    """Split a trailing top-level '+/- INT_CONST' from expr, returning (lhs, delta)."""
    depth = 0
    in_string: str | None = None
    escaped = False
    last_op: tuple[int, str] | None = None
    for idx, ch in enumerate(expr):
        if in_string is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_string:
                in_string = None
            continue
        if ch in ('"', "'"):
            in_string = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth == 0 and ch in "+-" and idx > 0:
            prev = expr[:idx].rstrip()
            if prev and prev[-1] not in "(,[+-*/%&|^?:=!<>":
                last_op = (idx, ch)
    if last_op is None:
        return None
    op_idx, op_ch = last_op
    rhs = expr[op_idx + 1 :].strip()
    if not re.fullmatch(r"0[xX][0-9A-Fa-f]+|\d+", rhs):
        return None
    sign = 1 if op_ch == "+" else -1
    return expr[:op_idx].strip(), sign * int(rhs, 0)


def _parse_full_array_operand(
    operand: str,
    *,
    plain_char_signed: bool = False,
    typedef_int_specs: Mapping[str, tuple[int, bool]] | None = None,
) -> tuple[str, int, str, list[list[Any]], bool] | None:
    """Match a full-operand array subscript '[(cast)...]sym[idx]...' (or parenthesized) with optional '+/- CONST'."""
    text = operand.strip()
    delta = 0
    split = _split_top_level_additive_offset(text)
    if split is not None:
        text, delta = split
    # Peel any parentheses and C casts that bind strictly to the array element (before + delta).
    text, base_casts, base_unresolved = _strip_tree_casts_checked(
        text,
        plain_char_signed=plain_char_signed,
        typedef_int_specs=typedef_int_specs,
    )
    ident = re.match(r"^([A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*)*)\s*\[", text)
    if not ident:
        # Also match pointer-arithmetic indirect table reads dumped by GCC -fdump-tree-original,
        # e.g. `*(gIds + (sizetype) ((unsigned int) i * 2))` or `*gIds`.
        if text.startswith("*"):
            ptr_expr = text[1:].strip()
            while ptr_expr.startswith("(") and ptr_expr.endswith(")"):
                depth = 0
                wrapped = True
                for pos_i, ch in enumerate(ptr_expr):
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                        if depth == 0 and pos_i < len(ptr_expr) - 1:
                            wrapped = False
                            break
                if not wrapped or depth != 0:
                    break
                ptr_expr = ptr_expr[1:-1].strip()
            # Reject pointer casts (which reinterpret element width) and member accesses.
            if not ptr_expr.startswith("(") and "->" not in ptr_expr and "." not in ptr_expr:
                m_deref = re.match(r"^([A-Za-z_]\w*)(?:\s*(?:[+-].*)?)?$", ptr_expr)
                if m_deref and m_deref.group(1) not in _C_UNRESOLVED_DEREF_KEYWORDS:
                    return m_deref.group(1), delta, "*", base_casts, base_unresolved
        return None
    sym = re.sub(r"\s+", "", ident.group(1))
    pos = ident.end() - 1
    subscripts: list[str] = []
    chained_member = False
    while pos < len(text) and text[pos] == "[":
        depth = 0
        end = None
        for idx in range(pos, len(text)):
            if text[idx] == "[":
                depth += 1
            elif text[idx] == "]":
                depth -= 1
                if depth == 0:
                    end = idx
                    break
        if end is None:
            return None
        subscripts.append(text[pos + 1 : end])
        pos = end + 1
        while pos < len(text) and text[pos].isspace():
            pos += 1
        # Handle array-of-struct member arrays such as `gRows[i].ids[j]` -> `gRows[].ids` (4927398506).
        if pos < len(text) and text[pos] == ".":
            m_mem = re.match(r"^\.\s*([A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*)*)\s*\[", text[pos:])
            if m_mem:
                sym = f"{sym}[].{re.sub(r'\\s+', '', m_mem.group(1))}"
                pos += m_mem.end() - 1
                chained_member = True
                continue
    if text[pos:].strip():
        return None
    norm_idx = "*" if chained_member else "][".join(_normalize_index_expr(s) for s in subscripts)
    return sym, delta, norm_idx, base_casts, base_unresolved


def _normalize_index_expr(expr: str) -> str:
    """Canonicalize an array subscript expression while preserving value-changing casts."""
    text = expr.strip()
    while text.startswith("(") and text.endswith(")"):
        if _matching_paren(text, 0) == len(text) - 1:
            text = text[1:-1].strip()
        else:
            break
    return re.sub(r"\s+", "", text)


def _matching_brace(text: str, opening: int) -> int | None:
    depth = 0
    in_string: str | None = None
    escaped = False
    for index in range(opening, len(text)):
        char = text[index]
        if in_string is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == in_string:
                in_string = None
            continue
        if char in ('"', "'"):
            in_string = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
    return None


def _build_dwarf_struct_field_map(
    dies: Mapping[int, dict[str, Any]],
) -> tuple[
    dict[str, set[str]],
    dict[str, set[str]],
    dict[tuple[str, str], tuple[str, bool]],
    dict[str, list[tuple[str, tuple[str, bool] | None]]],
    dict[tuple[str | None, str], list[str]],
    dict[tuple[str, str], list[str]],
    dict[tuple[str, str], tuple[int, bool]],
    dict[str, str],
    dict[tuple[str, str], bool],
    dict[tuple[str, str], tuple[int | None, ...]],
    dict[tuple[str, str], int | None],
    set[str],
    dict[str, list[tuple[str, str, tuple[int | None, ...]]]],
]:
    """Return DWARF DIE-keyed struct maps plus scoped tag/variable resolvers.

    Keys in valid/excluded/member_struct_types/ordered_members are unique DWARF
    DIE identities ('die:0x...') so distinct block-local structs with the same
    tag name never merge or cross-exclude each other.
    """
    parent_of: dict[int, int] = {}
    for p_off, p_die in dies.items():
        for c_off in p_die["children"]:
            parent_of[c_off] = p_off
    member_byte_signed: dict[tuple[str, str], bool] = {}

    def _enclosing_subprogram(off: int) -> str | None:
        cur = parent_of.get(off)
        seen: set[int] = set()
        while cur is not None and cur not in seen and cur in dies:
            seen.add(cur)
            if dies[cur]["tag"] == "DW_TAG_subprogram":
                return _die_name(dies, dies[cur])
            cur = parent_of.get(cur)
        return None

    def _die_type_key(type_die: Mapping[str, Any]) -> str:
        return f"die:0x{type_die['offset']:x}"

    valid: dict[str, set[str]] = {}
    excluded: dict[str, set[str]] = {}
    member_struct_types: dict[tuple[str, str], tuple[str, bool]] = {}
    member_struct_dims: dict[tuple[str, str], tuple[int | None, ...]] = {}
    member_msg_array_counts: dict[tuple[str, str], int | None] = {}
    union_types: set[str] = set()
    anon_struct_members: dict[str, list[tuple[str, str, tuple[int | None, ...]]]] = {}
    ordered_members: dict[str, list[tuple[str, tuple[str, bool] | None]]] = {}
    scoped_tag_types: dict[tuple[str | None, str], list[str]] = {}
    local_var_types: dict[tuple[str, str], list[str]] = {}
    local_int_array_vars: dict[tuple[str, str], tuple[int, bool]] = {}
    display_names: dict[str, str] = {}

    def _add_unique(mapping: dict[Any, list[str]], key: Any, val: str) -> None:
        bucket = mapping.setdefault(key, [])
        if val not in bucket:
            bucket.append(val)

    def _array_dims_and_elem_type(
        type_off: int | None,
    ) -> tuple[int | None, tuple[int | None, ...]]:
        cur_off = type_off
        dims: list[int | None] = []
        seen: set[int] = set()
        while cur_off is not None and cur_off not in seen:
            seen.add(cur_off)
            cur_die, _ = _unwrap_type(dies, cur_off)
            if cur_die is None or cur_die["tag"] != "DW_TAG_array_type":
                break
            sub_dims = [
                _subrange_count(dies[c_off])
                for c_off in cur_die["children"]
                if dies[c_off]["tag"] == "DW_TAG_subrange_type"
            ]
            if sub_dims:
                dims.extend(sub_dims)
            else:
                dims.append(None)
            cur_off = _die_ref(cur_die, "DW_AT_type")
        return cur_off, tuple(dims)

    def _int_array_elem_spec(type_off: int | None) -> tuple[int, bool] | None:
        cur_die, _ = _unwrap_type(dies, type_off)
        if cur_die is None or cur_die["tag"] != "DW_TAG_array_type":
            return None
        elem_off, _ = _array_dims_and_elem_type(type_off)
        return _scalar_int_spec(dies, elem_off)

    def _nested_struct_info_with_dims(
        type_off: int | None,
    ) -> tuple[str, tuple[int | None, ...]] | None:
        elem_off, dims = _array_dims_and_elem_type(type_off)
        cur_die, _ = _unwrap_type(dies, elem_off)
        if cur_die is not None and cur_die["tag"] in (
            "DW_TAG_structure_type", "DW_TAG_union_type"
        ):
            return (_die_type_key(cur_die), dims)
        return None

    def _nested_struct_info(
        type_off: int | None, *, follow_pointers: bool = False
    ) -> tuple[str, bool] | None:
        cur_off = type_off
        is_array = False
        while True:
            cur_die, _ = _unwrap_type(dies, cur_off)
            if cur_die is None:
                return None
            if cur_die["tag"] == "DW_TAG_array_type":
                is_array = True
                cur_off = _die_ref(cur_die, "DW_AT_type")
                continue
            if follow_pointers and cur_die["tag"] == "DW_TAG_pointer_type":
                cur_off = _die_ref(cur_die, "DW_AT_type")
                continue
            if cur_die["tag"] in ("DW_TAG_structure_type", "DW_TAG_union_type"):
                return (_die_type_key(cur_die), is_array)
            return None

    for die_off, die in sorted(dies.items()):
        tag = die["tag"]
        if tag == "DW_TAG_typedef":
            tname = _die_name(dies, die)
            target_die, _ = _unwrap_type(dies, _die_ref(die, "DW_AT_type"))
            if tname and target_die is not None and target_die["tag"] in (
                "DW_TAG_structure_type", "DW_TAG_union_type"
            ):
                tkey = _die_type_key(target_die)
                sub = _enclosing_subprogram(die_off)
                _add_unique(scoped_tag_types, (sub, tname), tkey)
                display_names.setdefault(tkey, _die_name(dies, target_die) or tname)
            continue
        if tag == "DW_TAG_subprogram":
            fname = _die_name(dies, die)
            if fname:
                tref = _die_type_ref(dies, die)
                info = _nested_struct_info(tref, follow_pointers=True)
                if info is not None:
                    _add_unique(local_var_types, (None, f"__fnret__:{fname}"), info[0])
            continue
        if tag in ("DW_TAG_variable", "DW_TAG_formal_parameter"):
            sub = _enclosing_subprogram(die_off)
            vname = _die_name(dies, die)
            if vname:
                tref = _die_type_ref(dies, die)
                info = _nested_struct_info(tref, follow_pointers=True)
                if info is not None:
                    _add_unique(local_var_types, (sub, vname), info[0])
                elif sub and tag == "DW_TAG_variable":
                    aspec = _int_array_elem_spec(tref)
                    if aspec is not None:
                        local_int_array_vars[(sub, vname)] = aspec
            continue
        if tag not in ("DW_TAG_structure_type", "DW_TAG_union_type"):
            continue
        # Skip forward declarations with no children/size.
        if not die["children"] and "DW_AT_declaration" in die["attrs"]:
            continue
        tkey = _die_type_key(die)
        if tag == "DW_TAG_union_type":
            union_types.add(tkey)
        sname = _die_name(dies, die)
        if sname:
            display_names[tkey] = sname
            sub = _enclosing_subprogram(die_off)
            _add_unique(scoped_tag_types, (sub, sname), tkey)
        members_list: list[tuple[str, tuple[str, bool] | None]] = []
        anon_idx = 0
        for child_off in die["children"]:
            child = dies[child_off]
            if child["tag"] != "DW_TAG_member":
                continue
            mname = _die_name(dies, child)
            mtype = _die_ref(child, "DW_AT_type")
            if not mname:
                anon_with_dims = _nested_struct_info_with_dims(mtype)
                if anon_with_dims is not None:
                    anon_key = f"<anon:{anon_idx}>"
                    anon_idx += 1
                    anon_tkey, anon_dims = anon_with_dims
                    members_list.append((anon_key, (anon_tkey, bool(anon_dims))))
                    member_struct_dims[(tkey, anon_key)] = anon_dims
                    anon_struct_members.setdefault(tkey, []).append(
                        (anon_key, anon_tkey, anon_dims)
                    )
                continue
            nested_with_dims = _nested_struct_info_with_dims(mtype)
            nested_info = (
                (nested_with_dims[0], bool(nested_with_dims[1]))
                if nested_with_dims is not None
                else None
            )
            members_list.append((mname, nested_info))
            if nested_with_dims is not None:
                member_struct_dims[(tkey, mname)] = nested_with_dims[1]
            chain_info = nested_info or _nested_struct_info(mtype, follow_pointers=True)
            if chain_info is not None:
                member_struct_types[(tkey, mname)] = chain_info
            if mname not in MESSAGE_FIELD_NAMES:
                continue
            is_valid = _scalar_int_spec(dies, mtype) is not None
            if not is_valid:
                mdie, mtypedefs = _unwrap_type(dies, mtype)
                if (
                    mdie is not None
                    and mdie["tag"] == "DW_TAG_array_type"
                    and not any(t in _EXCLUDED_TYPEDEFS for t in mtypedefs)
                ):
                    eoff, m_arr_dims = _array_dims_and_elem_type(mtype)
                    espec = _scalar_int_spec(dies, eoff)
                    is_valid = espec is not None and espec[0] >= 1
                    if is_valid and espec is not None:
                        member_byte_signed[(tkey, mname)] = bool(espec[1])
                        if m_arr_dims and all(d is not None for d in m_arr_dims):
                            total_cnt = 1
                            for d in m_arr_dims:
                                assert d is not None
                                total_cnt *= d
                            member_msg_array_counts[(tkey, mname)] = total_cnt
                        else:
                            member_msg_array_counts[(tkey, mname)] = None
            if is_valid:
                valid.setdefault(tkey, set()).add(mname)
            else:
                excluded.setdefault(tkey, set()).add(mname)
        if members_list and tkey not in ordered_members:
            ordered_members[tkey] = members_list

    return (
        valid,
        excluded,
        member_struct_types,
        ordered_members,
        scoped_tag_types,
        local_var_types,
        local_int_array_vars,
        display_names,
        member_byte_signed,
        member_struct_dims,
        member_msg_array_counts,
        union_types,
        anon_struct_members,
    )


def _struct_type_accepts_field(
    struct_name: str | None,
    field_name: str,
    valid_map: Mapping[str, set[str]],
    excluded_map: Mapping[str, set[str]],
    ordered_members: Mapping[str, list[tuple[str, str | None]]] | None = None,
) -> bool:
    if struct_name is None:
        return True
    if field_name in excluded_map.get(struct_name, ()):
        return False
    if struct_name in valid_map:
        return field_name in valid_map[struct_name]
    if ordered_members is not None and struct_name in ordered_members:
        # Struct is known to DWARF but has no valid message fields of its own.
        return False
    return True


def _extract_brace_int_values(body: str) -> list[int] | None:
    """Recursively extract constant integer values from a C brace initializer."""
    inner = body.strip()
    if inner.startswith("{") and inner.endswith("}"):
        inner = inner[1:-1].strip()
    if not inner:
        return []
    values: list[int] = []
    for raw_item in _split_top_level(inner, ","):
        item = raw_item.strip()
        if not item:
            continue
        # Strip optional array designator like "[0] = 123"
        desig = re.match(r"^\[[^\]]+\]\s*=\s*(.*)$", item, re.DOTALL)
        if desig:
            item = desig.group(1).strip()
        if item.startswith("{") and item.endswith("}"):
            nested = _extract_brace_int_values(item)
            if nested is None:
                return None
            values.extend(nested)
            continue
        cleaned = _strip_tree_casts(item)
        if _INT_LITERAL_RE.fullmatch(cleaned):
            values.append(int(cleaned, 0))
        else:
            return None
    return values


_ARR_RANGE_DESIG_RE = re.compile(
    r"^\[\s*([^\].]+?)\s*\.\.\.\s*([^\]]+)\s*\]\s*=\s*(.*)$", re.DOTALL
)
_ARR_SINGLE_DESIG_RE = re.compile(r"^\[\s*([^\]]+)\s*\]\s*=\s*(.*)$", re.DOTALL)
_FIELD_DESIG_RE = re.compile(r"^\.([A-Za-z_][\w.]*)\s*=\s*(.*)$", re.DOTALL)
_GCC_ANON_FIELD_RE = re.compile(r"^D\.\d+$")


def _parse_declared_array_dims(dims_text: str) -> tuple[int | None, ...]:
    """Return per-dimension declared integer bounds (or None for unsized/nonconst) from C '[N]...'."""
    raw_dims = re.findall(r"\[([^\]]*)\]", dims_text)
    if not raw_dims:
        return ()
    dims: list[int | None] = []
    for dim_expr in raw_dims:
        cleaned = dim_expr.strip()
        if re.fullmatch(r"(?:0[xX][0-9A-Fa-f]+|\d+)[uUlL]*", cleaned):
            dims.append(int(re.sub(r"[uUlL]+$", "", cleaned), 0))
        else:
            dims.append(None)
    return tuple(dims)


def _walk_struct_initializer(
    body: str,
    *,
    struct_name: str | None,
    vname: str,
    valid_map: Mapping[str, set[str]],
    excluded_map: Mapping[str, set[str]],
    member_struct_types: Mapping[tuple[str, str], tuple[str, bool]],
    ordered_members: Mapping[str, list[tuple[str, tuple[str, bool] | None]]],
    out_fields: list[dict[str, Any]],
    is_array_of_struct: bool = False,
    array_dims: Sequence[int | None] | None = None,
    member_struct_dims: Mapping[tuple[str, str], tuple[int | None, ...]] | None = None,
    member_msg_array_counts: Mapping[tuple[str, str], int | None] | None = None,
    union_types: frozenset[str] | set[str] | None = None,
    anon_struct_members: Mapping[str, Sequence[tuple[str, str, tuple[int | None, ...]]]] | None = None,
    display_names: Mapping[str, str] | None = None,
    member_byte_signed: Mapping[tuple[str, str], bool] | None = None,
    plain_char_signed: bool = False,
    on_field_expr: Any = None,
    _visited_zero_types: frozenset[str] = frozenset(),
    _array_index: int | None = None,
    _array_path: str = "",
) -> None:
    """Recursively walk a C brace initializer, including compiler-implied zeros for omitted members/elements."""
    inner = body.strip()
    if inner.startswith("{") and inner.endswith("}"):
        inner = inner[1:-1].strip()
    struct_label = (
        (display_names or {}).get(struct_name, struct_name)
        if struct_name is not None
        else "<local>"
    )
    dims: tuple[int | None, ...] = (
        tuple(array_dims)
        if array_dims is not None
        else ((None,) if is_array_of_struct else ())
    )

    def _parse_desig_int(raw_idx: str) -> int | None:
        cl = _strip_tree_casts(raw_idx)
        return int(cl, 0) if _INT_LITERAL_RE.fullmatch(cl) else None

    def _emit_scalar_field_expr(
        label: str,
        field_name: str,
        expr_text: str,
        *,
        arr_index: int | None = None,
        arr_path: str | None = None,
    ) -> None:
        eff_arr_idx = _array_index if arr_index is None else arr_index
        eff_arr_path = _array_path if arr_path is None else arr_path
        if on_field_expr is not None:
            on_field_expr(label, field_name, expr_text, eff_arr_idx, eff_arr_path)
            return
        cleaned, rhs_casts, rhs_unres = _strip_tree_casts_checked(
            expr_text, plain_char_signed=plain_char_signed
        )
        ternary = _split_top_level_ternary(cleaned)
        if ternary is not None:
            _emit_scalar_field_expr(
                label, field_name, ternary[0], arr_index=eff_arr_idx, arr_path=eff_arr_path
            )
            _emit_scalar_field_expr(
                label, field_name, ternary[1], arr_index=eff_arr_idx, arr_path=eff_arr_path
            )
            return
        if not rhs_unres and _INT_LITERAL_RE.fullmatch(cleaned):
            rec: dict[str, Any] = {
                "symbol": f"<local:{vname}>",
                "struct": label,
                "field": field_name,
                "value": _apply_c_int_casts(int(cleaned, 0), rhs_casts),
            }
        else:
            rec = {
                "symbol": f"<local:{vname}>",
                "struct": label,
                "field": field_name,
                "value": -1,
                "unresolved_mutation": expr_text.strip(),
            }
        if label == "ChoiceEntryInfo" and field_name == "msgid" and eff_arr_idx is not None:
            rec["array_index"] = eff_arr_idx
            rec["array_path"] = eff_arr_path
        out_fields.append(rec)

    def _emit_zero_msg_array_omitted(
        s_label: str,
        fname: str,
        total_count: int | None,
        explicit_indices: set[int],
    ) -> None:
        if total_count is not None:
            if total_count <= 0:
                return
            if total_count <= 64:
                for idx in range(total_count):
                    if idx not in explicit_indices:
                        _emit_scalar_field_expr(s_label, f"{fname}[{idx}]", "0")
            else:
                in_bounds = {i for i in explicit_indices if 0 <= i < total_count}
                if len(in_bounds) < total_count:
                    first_missing = 0
                    while first_missing in in_bounds:
                        first_missing += 1
                    _emit_scalar_field_expr(s_label, f"{fname}[{first_missing}]", "0")
        elif explicit_indices:
            inferred = max(explicit_indices) + 1
            for idx in range(min(inferred, 64)):
                if idx not in explicit_indices:
                    _emit_scalar_field_expr(s_label, f"{fname}[{idx}]", "0")

    def _emit_zero_struct(
        skey: str | None,
        visited: frozenset[str],
        *,
        z_arr_index: int | None = None,
        z_arr_path: str = "",
    ) -> None:
        if skey is None or skey in visited:
            return
        s_label = (display_names or {}).get(skey, skey)
        if s_label == "PopupInstruction":
            # Zero-initialized PopupInstruction has opcode == 0 (POPUP_OP_END != POPUP_OP_MSG).
            return
        next_visited = visited | {skey}
        cur_z_prefix = f"{z_arr_path}[{z_arr_index}]" if z_arr_index is not None else z_arr_path
        for mname, child_info in ordered_members.get(skey, ()):
            if child_info is not None:
                child_struct, child_is_arr = child_info
                child_dims = (member_struct_dims or {}).get(
                    (skey, mname), ((None,) if child_is_arr else ())
                )
                child_z_path = f"{cur_z_prefix}.{mname}" if cur_z_prefix else mname
                _emit_zero_aggregate(child_struct, child_dims, next_visited, z_arr_path=child_z_path)
                continue
            if mname in MESSAGE_FIELD_NAMES and _struct_type_accepts_field(
                skey, mname, valid_map, excluded_map, ordered_members
            ):
                if (
                    member_msg_array_counts is not None
                    and (skey, mname) in member_msg_array_counts
                ):
                    _emit_zero_msg_array_omitted(
                        s_label, mname, member_msg_array_counts[(skey, mname)], set()
                    )
                else:
                    _emit_scalar_field_expr(
                        s_label,
                        mname,
                        "0",
                        arr_index=z_arr_index,
                        arr_path=z_arr_path,
                    )

    def _emit_zero_aggregate(
        skey: str | None,
        agg_dims: Sequence[int | None],
        visited: frozenset[str],
        *,
        z_arr_path: str = "",
    ) -> None:
        if agg_dims:
            if all(d is not None and d > 0 for d in agg_dims):
                s_label = (display_names or {}).get(skey, skey) if skey is not None else None
                if len(agg_dims) == 1:
                    dim0 = int(agg_dims[0])
                    if s_label == "ChoiceEntryInfo":
                        limit = min(dim0, 64)
                        for zi in range(limit):
                            _emit_zero_struct(
                                skey, visited, z_arr_index=zi, z_arr_path=z_arr_path
                            )
                        return
                    _emit_zero_struct(skey, visited, z_arr_index=0, z_arr_path=z_arr_path)
                else:
                    dim0 = int(agg_dims[0])
                    rest = agg_dims[1:]
                    if s_label == "ChoiceEntryInfo":
                        for zi in range(min(dim0, 16)):
                            _emit_zero_aggregate(
                                skey, rest, visited, z_arr_path=f"{z_arr_path}[{zi}]"
                            )
                        return
                    _emit_zero_aggregate(skey, rest, visited, z_arr_path=f"{z_arr_path}[0]")
            return
        _emit_zero_struct(skey, visited, z_arr_index=None, z_arr_path=z_arr_path)

    def _collect_nested_leaf_exprs(brace_text: str, out_exprs: list[str]) -> None:
        sub = brace_text.strip()
        if sub.startswith("{") and sub.endswith("}"):
            sub = sub[1:-1].strip()
        for raw_el in _split_top_level(sub, ","):
            el = raw_el.strip()
            if not el:
                continue
            rm = _ARR_RANGE_DESIG_RE.match(el)
            if rm:
                el = rm.group(3).strip()
            else:
                sm = _ARR_SINGLE_DESIG_RE.match(el)
                if sm:
                    el = sm.group(2).strip()
            if el.startswith("{") and el.endswith("}"):
                _collect_nested_leaf_exprs(el, out_exprs)
            else:
                out_exprs.append(el)

    def _walk_msg_array_init(
        s_label: str,
        fname: str,
        brace_rhs: str,
        total_count: int | None,
    ) -> None:
        elem_inner = brace_rhs[1:-1].strip()
        if not elem_inner:
            _emit_zero_msg_array_omitted(s_label, fname, total_count, set())
            return
        raw_items = [el.strip() for el in _split_top_level(elem_inner, ",") if el.strip()]
        has_nested_brace = False
        for el in raw_items:
            val_part = el
            rm = _ARR_RANGE_DESIG_RE.match(el)
            if rm:
                val_part = rm.group(3).strip()
            else:
                sm = _ARR_SINGLE_DESIG_RE.match(el)
                if sm:
                    val_part = sm.group(2).strip()
            if val_part.startswith("{") and val_part.endswith("}"):
                has_nested_brace = True
                break
        if has_nested_brace:
            arr_vals = _extract_brace_int_values(brace_rhs)
            if arr_vals is not None:
                for idx, val in enumerate(arr_vals):
                    out_fields.append({
                        "symbol": f"<local:{vname}>",
                        "struct": s_label,
                        "field": f"{fname}[{idx}]",
                        "value": val,
                    })
                _emit_zero_msg_array_omitted(
                    s_label, fname, total_count, set(range(len(arr_vals)))
                )
            else:
                leaves: list[str] = []
                _collect_nested_leaf_exprs(brace_rhs, leaves)
                for idx, leaf in enumerate(leaves):
                    _emit_scalar_field_expr(s_label, f"{fname}[{idx}]", leaf)
                _emit_zero_msg_array_omitted(
                    s_label, fname, total_count, set(range(len(leaves)))
                )
            return
        explicit_indices: set[int] = set()
        next_i = 0
        for el in raw_items:
            rm = _ARR_RANGE_DESIG_RE.match(el)
            if rm:
                lo = _parse_desig_int(rm.group(1))
                hi = _parse_desig_int(rm.group(2))
                val_expr = rm.group(3).strip()
                if lo is not None and hi is not None and hi >= lo:
                    if hi - lo < 64:
                        for idx_v in range(lo, hi + 1):
                            explicit_indices.add(idx_v)
                            _emit_scalar_field_expr(s_label, f"{fname}[{idx_v}]", val_expr)
                    else:
                        explicit_indices.update(range(lo, hi + 1))
                        _emit_scalar_field_expr(s_label, f"{fname}[{lo}]", val_expr)
                    next_i = hi + 1
                else:
                    explicit_indices.add(next_i)
                    _emit_scalar_field_expr(s_label, f"{fname}[{next_i}]", val_expr)
                    next_i += 1
                continue
            sm = _ARR_SINGLE_DESIG_RE.match(el)
            if sm:
                idx_v = _parse_desig_int(sm.group(1))
                if idx_v is None:
                    idx_v = next_i
                val_expr = sm.group(2).strip()
                explicit_indices.add(idx_v)
                _emit_scalar_field_expr(s_label, f"{fname}[{idx_v}]", val_expr)
                next_i = idx_v + 1
                continue
            explicit_indices.add(next_i)
            _emit_scalar_field_expr(s_label, f"{fname}[{next_i}]", el)
            next_i += 1
        _emit_zero_msg_array_omitted(s_label, fname, total_count, explicit_indices)

    def _recurse(
        sub_body: str,
        sub_struct: str | None,
        sub_dims: Sequence[int | None],
        *,
        sub_arr_index: int | None = None,
        sub_arr_path: str = "",
    ) -> None:
        _walk_struct_initializer(
            sub_body,
            struct_name=sub_struct,
            vname=vname,
            valid_map=valid_map,
            excluded_map=excluded_map,
            member_struct_types=member_struct_types,
            ordered_members=ordered_members,
            out_fields=out_fields,
            is_array_of_struct=bool(sub_dims),
            array_dims=tuple(sub_dims),
            member_struct_dims=member_struct_dims,
            member_msg_array_counts=member_msg_array_counts,
            union_types=union_types,
            anon_struct_members=anon_struct_members,
            display_names=display_names,
            member_byte_signed=member_byte_signed,
            plain_char_signed=plain_char_signed,
            on_field_expr=on_field_expr,
            _visited_zero_types=_visited_zero_types,
            _array_index=sub_arr_index,
            _array_path=sub_arr_path,
        )

    # Array of structs/unions (1D or multi-dimensional).
    if dims:
        outer_dim = dims[0]
        rest_dims = dims[1:]
        initialized_indices: set[int] = set()
        next_idx = 0
        for raw_item in _split_top_level(inner, ","):
            item = raw_item.strip()
            if not item:
                continue
            rm = _ARR_RANGE_DESIG_RE.match(item)
            elem_indices: list[int]
            if rm:
                lo = _parse_desig_int(rm.group(1))
                hi = _parse_desig_int(rm.group(2))
                val_item = rm.group(3).strip()
                if lo is not None and hi is not None and hi >= lo:
                    initialized_indices.update(range(lo, hi + 1))
                    if hi - lo < 64:
                        elem_indices = list(range(lo, hi + 1))
                    else:
                        elem_indices = [lo, lo + 1] if hi > lo else [lo]
                    next_idx = hi + 1
                else:
                    initialized_indices.add(next_idx)
                    elem_indices = [next_idx]
                    next_idx += 1
            else:
                sm = _ARR_SINGLE_DESIG_RE.match(item)
                if sm:
                    idx_v = _parse_desig_int(sm.group(1))
                    if idx_v is None:
                        idx_v = next_idx
                    val_item = sm.group(2).strip()
                    initialized_indices.add(idx_v)
                    elem_indices = [idx_v]
                    next_idx = idx_v + 1
                else:
                    val_item = item
                    initialized_indices.add(next_idx)
                    elem_indices = [next_idx]
                    next_idx += 1
            sub_body_str = (
                val_item if (val_item.startswith("{") and val_item.endswith("}")) else ("{" + val_item + "}")
            )
            for elem_i in elem_indices:
                if rest_dims:
                    _recurse(
                        sub_body_str,
                        struct_name,
                        rest_dims,
                        sub_arr_index=None,
                        sub_arr_path=f"{_array_path}[{elem_i}]",
                    )
                else:
                    _recurse(
                        sub_body_str,
                        struct_name,
                        rest_dims,
                        sub_arr_index=elem_i,
                        sub_arr_path=_array_path,
                    )
        eff_dim: int | None = None
        if outer_dim is not None and outer_dim > 0:
            eff_dim = outer_dim
        elif initialized_indices:
            eff_dim = max(initialized_indices) + 1
        if eff_dim is not None:
            in_bounds = {i for i in initialized_indices if 0 <= i < eff_dim}
            if len(in_bounds) < eff_dim:
                if not rest_dims and struct_label == "ChoiceEntryInfo":
                    if eff_dim <= 64:
                        omitted = [i for i in range(eff_dim) if i not in in_bounds]
                    else:
                        omitted = []
                        for i in range(eff_dim):
                            if i not in in_bounds:
                                omitted.append(i)
                                if len(omitted) >= 2:
                                    break
                    for om_i in omitted:
                        _emit_zero_struct(
                            struct_name,
                            _visited_zero_types,
                            z_arr_index=om_i,
                            z_arr_path=_array_path,
                        )
                elif rest_dims and struct_label == "ChoiceEntryInfo":
                    for om_i in range(min(eff_dim, 16)):
                        if om_i not in in_bounds:
                            _emit_zero_aggregate(
                                struct_name,
                                rest_dims,
                                _visited_zero_types,
                                z_arr_path=f"{_array_path}[{om_i}]",
                            )
                else:
                    _emit_zero_aggregate(
                        struct_name,
                        rest_dims,
                        _visited_zero_types,
                        z_arr_path=f"{_array_path}[0]" if rest_dims else _array_path,
                    )
        return

    # Single struct or union.
    if struct_label == "PopupInstruction":
        # Decode local struct PopupInstruction { .opcode = POPUP_OP_MSG (6), .data = msgId },
        # including compiler-implied .data == 0 when .opcode == 6 omits .data.
        pop_op: int | None = None
        pop_data_expr: str | None = None
        pos_i = 0
        for raw_item in _split_top_level(inner, ","):
            it = raw_item.strip()
            if not it:
                continue
            fm = _FIELD_DESIG_RE.match(it)
            if fm:
                fn, val_s = fm.group(1), fm.group(2).strip()
                if fn == "opcode":
                    cl, cl_c = _strip_tree_casts_with_info(val_s)
                    if _INT_LITERAL_RE.fullmatch(cl):
                        pop_op = _apply_c_int_casts(int(cl, 0), cl_c)
                elif fn == "data":
                    pop_data_expr = val_s
            else:
                if pos_i == 0:
                    cl, cl_c = _strip_tree_casts_with_info(it)
                    if _INT_LITERAL_RE.fullmatch(cl):
                        pop_op = _apply_c_int_casts(int(cl, 0), cl_c)
                elif pos_i == 1:
                    pop_data_expr = it
                pos_i += 1
        if pop_op == _POPUP_OP_MSG:
            _emit_scalar_field_expr(
                "PopupInstruction",
                "data",
                pop_data_expr if pop_data_expr is not None else "0",
            )
        return

    members = ordered_members.get(struct_name, []) if struct_name is not None else []
    member_by_name = {mname: minfo for mname, minfo in members}

    if struct_label == "MenuItemDef" and inner:
        # Match ELF _collect_struct_fields: skip expansion-UI MenuItemDef entries whose
        # onDraw callback interprets nameMsgId/helpMsgId as ExpansionMsgId.
        on_draw_idx = next(
            (i for i, (mname, _) in enumerate(members) if mname == "onDraw"), None
        )
        on_draw_expr: str | None = None
        chk_pos = 0
        for raw_item in _split_top_level(inner, ","):
            it = raw_item.strip()
            if not it:
                continue
            fm = _FIELD_DESIG_RE.match(it)
            if fm:
                fn, val_s = fm.group(1), fm.group(2).strip()
                for idx, (mname, _) in enumerate(members):
                    if mname == fn:
                        chk_pos = idx + 1
                        break
                if fn == "onDraw":
                    on_draw_expr = val_s
            else:
                if on_draw_idx is not None and chk_pos == on_draw_idx:
                    on_draw_expr = it
                chk_pos += 1
        if on_draw_expr is not None:
            cleaned_cb = _strip_tree_casts(on_draw_expr).strip()
            while cleaned_cb.startswith("(") and cleaned_cb.endswith(")"):
                cleaned_cb = cleaned_cb[1:-1].strip()
            if cleaned_cb.startswith("&"):
                cleaned_cb = cleaned_cb[1:].strip()
            if cleaned_cb in _EXPANSION_MENU_DRAW_FUNCS:
                return

    cur_struct_prefix = (
        f"{_array_path}[{_array_index}]" if _array_index is not None else _array_path
    )

    def _member_path(m_name: str) -> str:
        return f"{cur_struct_prefix}.{m_name}" if cur_struct_prefix else m_name

    def _handle_member_value(
        fname: str,
        rhs: str,
        child_info: tuple[str, bool] | None,
    ) -> None:
        if rhs.startswith("{") and rhs.endswith("}"):
            if child_info is not None:
                child_struct, child_is_arr = child_info
                child_dims = (
                    (member_struct_dims or {}).get(
                        (struct_name, fname), ((None,) if child_is_arr else ())
                    )
                    if struct_name is not None
                    else ((None,) if child_is_arr else ())
                )
                _recurse(
                    rhs,
                    child_struct,
                    child_dims,
                    sub_arr_index=None,
                    sub_arr_path=_member_path(fname),
                )
            elif fname in MESSAGE_FIELD_NAMES and _struct_type_accepts_field(
                struct_name, fname, valid_map, excluded_map, ordered_members
            ):
                total_cnt = (
                    (member_msg_array_counts or {}).get((struct_name, fname))
                    if struct_name is not None
                    else None
                )
                _walk_msg_array_init(struct_label, fname, rhs, total_cnt)
            return
        if child_info is not None:
            child_struct, child_is_arr = child_info
            child_dims = (
                (member_struct_dims or {}).get(
                    (struct_name, fname), ((None,) if child_is_arr else ())
                )
                if struct_name is not None
                else ((None,) if child_is_arr else ())
            )
            _recurse(
                "{" + rhs + "}",
                child_struct,
                child_dims,
                sub_arr_index=None,
                sub_arr_path=_member_path(fname),
            )
            return
        if (
            rhs.startswith('"')
            and rhs.endswith('"')
            and len(rhs) >= 2
            and fname in MESSAGE_FIELD_NAMES
            and _struct_type_accepts_field(
                struct_name, fname, valid_map, excluded_map, ordered_members
            )
        ):
            elem_signed = (
                member_byte_signed.get((struct_name, fname), plain_char_signed)
                if (member_byte_signed is not None and struct_name is not None)
                else plain_char_signed
            )
            decoded = _decode_c_byte_string(rhs, signed=elem_signed)
            for idx, val in enumerate(decoded):
                out_fields.append({
                    "symbol": f"<local:{vname}>",
                    "struct": struct_label,
                    "field": f"{fname}[{idx}]",
                    "value": val,
                })
            total_cnt = (
                (member_msg_array_counts or {}).get((struct_name, fname))
                if struct_name is not None
                else None
            )
            if total_cnt is not None:
                _emit_zero_msg_array_omitted(
                    struct_label, fname, total_cnt, set(range(len(decoded)))
                )
            else:
                _emit_scalar_field_expr(struct_label, f"{fname}[{len(decoded)}]", "0")
            return
        if fname in MESSAGE_FIELD_NAMES and _struct_type_accepts_field(
            struct_name, fname, valid_map, excluded_map, ordered_members
        ):
            _emit_scalar_field_expr(struct_label, fname, rhs)

    initialized_members: set[str] = set()
    pos_idx = 0
    for raw_item in _split_top_level(inner, ","):
        item = raw_item.strip()
        if not item:
            continue

        field_match = _FIELD_DESIG_RE.match(item)
        if field_match:
            fname = field_match.group(1)
            rhs = field_match.group(2).strip()
            if _GCC_ANON_FIELD_RE.fullmatch(fname) and struct_name is not None:
                anon_entries = (anon_struct_members or {}).get(struct_name, ())
                if anon_entries:
                    matched_anons = list(anon_entries)
                    if len(anon_entries) > 1 and rhs.startswith("{") and rhs.endswith("}"):
                        rhs_fields = {
                            m.group(1)
                            for part in _split_top_level(rhs[1:-1], ",")
                            for m in [_FIELD_DESIG_RE.match(part.strip())]
                            if m is not None
                        }
                        if rhs_fields:
                            narrowed = [
                                ent
                                for ent in anon_entries
                                if rhs_fields.issubset(
                                    {mn for mn, _ in ordered_members.get(ent[1], ())}
                                )
                            ]
                            if narrowed:
                                matched_anons = narrowed
                    for anon_key, anon_tkey, anon_dims in matched_anons:
                        initialized_members.add(anon_key)
                        _recurse(
                            rhs,
                            anon_tkey,
                            anon_dims,
                            sub_arr_index=None,
                            sub_arr_path=cur_struct_prefix,
                        )
                continue
            initialized_members.add(fname)
            for idx, (mname, _) in enumerate(members):
                if mname == fname:
                    pos_idx = idx + 1
                    break
            if struct_name is not None and struct_name in ordered_members:
                child_info = member_by_name.get(fname)
            else:
                child_info = (
                    member_struct_types.get((struct_name, fname))
                    if struct_name is not None
                    else None
                )
            _handle_member_value(fname, rhs, child_info)
            continue

        if pos_idx < len(members):
            fname, child_info = members[pos_idx]
            pos_idx += 1
            initialized_members.add(fname)
            _handle_member_value(fname, item, child_info)

    # Emit compiler-implied zeros for omitted retained members (C aggregate zero-initialization).
    if struct_name is not None and members:
        is_union = bool(union_types and struct_name in union_types)
        if not is_union or not initialized_members:
            next_visited = _visited_zero_types | {struct_name}
            for mname, child_info in members:
                if mname in initialized_members:
                    continue
                if child_info is not None:
                    child_struct, child_is_arr = child_info
                    child_dims = (member_struct_dims or {}).get(
                        (struct_name, mname), ((None,) if child_is_arr else ())
                    )
                    _emit_zero_aggregate(
                        child_struct,
                        child_dims,
                        next_visited,
                        z_arr_path=_member_path(mname),
                    )
                elif mname in MESSAGE_FIELD_NAMES and _struct_type_accepts_field(
                    struct_name, mname, valid_map, excluded_map, ordered_members
                ):
                    if (
                        member_msg_array_counts is not None
                        and (struct_name, mname) in member_msg_array_counts
                    ):
                        _emit_zero_msg_array_omitted(
                            struct_label,
                            mname,
                            member_msg_array_counts[(struct_name, mname)],
                            set(),
                        )
                    else:
                        _emit_scalar_field_expr(struct_label, mname, "0")


_LOCAL_INT_ARRAY_DECL_RE = re.compile(
    r"^\s*(?P<qual>(?:(?:static|const|volatile|register|unsigned|signed|short|long)\s+)*)"
    r"(?P<type>u8|s8|u16|s16|u32|s32|int|short|long|char|"
    r"int8_t|uint8_t|int16_t|uint16_t|int32_t|uint32_t|"
    r"unsigned\s+char|signed\s+char|"
    r"unsigned\s+short|signed\s+short|unsigned\s+int|signed\s+int)\s+"
    r"(?P<post_qual>(?:(?:const|volatile)\s+)*)(?P<name>[A-Za-z_]\w*)\s*(?P<dims>(?:\[[^\]]*\]\s*)+)\s*"
    r"(?:=\s*(?:(?P<brace>\{.*\})|(?P<str>\"(?:\\.|[^\"\\])*\")))?\s*;",
    re.DOTALL,
)
# Typedef-based local integer arrays resolved via DWARF (e.g. `typedef u16 MessageId; const MessageId ids[2] = {1, 99};`).
_LOCAL_TYPEDEF_ARRAY_DECL_RE = re.compile(
    r"^\s*(?P<qual>(?:(?:static|const|volatile|register)\s+)*)"
    r"(?P<type>[A-Za-z_]\w*)\s+"
    r"(?P<post_qual>(?:(?:const|volatile)\s+)*)(?P<name>[A-Za-z_]\w*)\s*(?P<dims>(?:\[[^\]]*\]\s*)+)\s*"
    r"(?:=\s*(?:(?P<brace>\{.*\})|(?P<str>\"(?:\\.|[^\"\\])*\")))?\s*;",
    re.DOTALL,
)


def _parse_declared_array_extent(dims_text: str) -> tuple[int | None, bool]:
    """Return (total_element_count_or_None, has_nonconst_dimension) from C '[N]...' dimensions."""
    raw_dims = re.findall(r"\[([^\]]*)\]", dims_text)
    if not raw_dims:
        return None, False
    total = 1
    for dim_expr in raw_dims:
        cleaned = dim_expr.strip()
        if not cleaned:
            return None, False
        if not re.fullmatch(r"(?:0[xX][0-9A-Fa-f]+|\d+)[uUlL]*", cleaned):
            return None, True
        total *= int(re.sub(r"[uUlL]+$", "", cleaned), 0)
    return total, False


def _decode_c_byte_string(literal: str, *, signed: bool = False) -> list[int]:
    """Decode a GCC -fdump-tree-original C string literal byte array into integer values."""
    inner = literal[1:-1]
    simple = {
        "a": 0x07, "b": 0x08, "f": 0x0C, "n": 0x0A, "r": 0x0D,
        "t": 0x09, "v": 0x0B, "\\": 0x5C, "'": 0x27, '"': 0x22, "?": 0x3F,
    }
    values: list[int] = []
    pos = 0
    while pos < len(inner):
        ch = inner[pos]
        if ch != "\\":
            byte = ord(ch) & 0xFF
            pos += 1
        else:
            pos += 1
            if pos >= len(inner):
                break
            esc = inner[pos]
            if esc in simple:
                byte = simple[esc]
                pos += 1
            elif esc == "x":
                pos += 1
                start = pos
                while pos < len(inner) and inner[pos] in "0123456789abcdefABCDEF":
                    pos += 1
                byte = int(inner[start:pos], 16) & 0xFF if pos > start else 0
            elif esc in "01234567":
                start = pos
                while pos < len(inner) and pos - start < 3 and inner[pos] in "01234567":
                    pos += 1
                byte = int(inner[start:pos], 8) & 0xFF
            else:
                byte = ord(esc) & 0xFF
                pos += 1
        values.append(byte - 256 if (signed and byte >= 128) else byte)
    return values
_LOCAL_ARRAY_ELEM_ASSIGN_RE = re.compile(
    r"\b([A-Za-z_]\w*(?:\s*(?:\[[^\]]+\])*\s*\.\s*[A-Za-z_]\w*)*)\s*((?:\[[^\]]+\])+)\s*=(?!=)\s*([^;]+);"
)
_C_KEYWORDS: frozenset[str] = frozenset((
    "auto", "break", "case", "char", "const", "continue", "default", "do",
    "double", "else", "enum", "extern", "float", "for", "goto", "if",
    "inline", "int", "long", "register", "restrict", "return", "short",
    "signed", "sizeof", "static", "struct", "switch", "typedef", "union",
    "unsigned", "void", "volatile", "while", "NULL", "TRUE", "FALSE",
))
# Non-plain mutating operations on array elements: compound assignments (+=, -=, ...),
# prefix/postfix ++/--, and taking the address of an element (&arr[idx]).
_ARRAY_ELEM_MUTATE_RE = re.compile(
    r"(?:"
    r"(?:\+\+|--|&)\s*\b([A-Za-z_]\w*(?:\s*(?:\[[^\]]+\])*\s*\.\s*[A-Za-z_]\w*)*)\s*\["
    r"|\b([A-Za-z_]\w*(?:\s*(?:\[[^\]]+\])*\s*\.\s*[A-Za-z_]\w*)*)\s*(?:\[[^\]]+\])+\s*(?:\+\+|--|[+\-*/%&|^]=|<<=|>>=)"
    r")"
)


def _norm_member_array_path(raw_path: str) -> str:
    compact = re.sub(r"\s+", "", raw_path)
    return re.sub(r"\[[^\]]+\]", "[]", compact)


def _compute_lexical_scopes(block: str) -> list[tuple[int, int]]:
    """Return all statement-block `{ ... }` spans (excluding `= { ... }` initializers)."""
    scopes: list[tuple[int, int]] = []
    stack: list[tuple[int, bool]] = []
    in_string: str | None = None
    escaped = False
    last_nonws = ""
    for pos, ch in enumerate(block):
        if in_string is not None:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == in_string:
                in_string = None
            continue
        if ch in ('"', "'"):
            in_string = ch
            last_nonws = ch
            continue
        if ch == "{":
            parent_init = bool(stack and stack[-1][1])
            is_init = parent_init or last_nonws in ("=", ",", "(")
            stack.append((pos, is_init))
            last_nonws = ch
            continue
        if ch == "}":
            if stack:
                start, is_init = stack.pop()
                if not is_init:
                    scopes.append((start, pos))
            last_nonws = ch
            continue
        if not ch.isspace():
            last_nonws = ch
    scopes.sort(key=lambda s: (s[1] - s[0], s[0]))
    return scopes


def _enclosing_scopes(scopes: Sequence[tuple[int, int]], pos: int) -> list[tuple[int, int]]:
    """Return statement-block scopes enclosing `pos`, ordered innermost to outermost."""
    return [span for span in scopes if span[0] <= pos <= span[1]]


def _compute_full_expr_spans(masked_block: str) -> tuple[list[int], list[int]]:
    """Return parallel (starts, ends) of top-level full-expression spans in a GCC tree-original block.

    Splits only at top-level statement-block `{`/`}` and `;` (excluding GCC `a;, b` comma-operator
    separators, parenthesized/bracketed subexpressions, GNU statement expressions inside calls,
    and aggregate brace initializers) so nested calls and unsequenced sibling arguments share one
    full-expression span.
    """
    starts: list[int] = []
    ends: list[int] = []
    n = len(masked_block)
    paren_depth = 0
    bracket_depth = 0
    init_brace_depth = 0
    cur_start = 0
    last_nonws = ""
    i = 0
    while i < n:
        ch = masked_block[i]
        if ch == "(":
            paren_depth += 1
        elif ch == ")":
            if paren_depth > 0:
                paren_depth -= 1
        elif ch == "[":
            bracket_depth += 1
        elif ch == "]":
            if bracket_depth > 0:
                bracket_depth -= 1
        elif ch == "{":
            if (
                paren_depth > 0
                or bracket_depth > 0
                or init_brace_depth > 0
                or last_nonws in ("=", ",", "(")
            ):
                init_brace_depth += 1
            else:
                if cur_start < i:
                    starts.append(cur_start)
                    ends.append(i)
                cur_start = i + 1
        elif ch == "}":
            if init_brace_depth > 0:
                init_brace_depth -= 1
            elif paren_depth == 0 and bracket_depth == 0:
                if cur_start < i:
                    starts.append(cur_start)
                    ends.append(i)
                cur_start = i + 1
        elif ch == ";" and paren_depth == 0 and bracket_depth == 0 and init_brace_depth == 0:
            j = i + 1
            while j < n and masked_block[j].isspace():
                j += 1
            if j >= n or masked_block[j] != ",":
                starts.append(cur_start)
                ends.append(i + 1)
                cur_start = i + 1
        if not ch.isspace():
            last_nonws = ch
        i += 1
    if cur_start < n:
        starts.append(cur_start)
        ends.append(n)
    return starts, ends


_INTERVENING_CALL_RE = re.compile(
    r"\b(?!(?:if|else|for|while|switch|return|sizeof)\b)[A-Za-z_]\w*\s*\("
    r"|\]\s*\("
    r"|\(\s*\*[^)]+\)\s*\("
)


def _is_unary_amp_at(text: str, amp_pos: int) -> bool:
    """Return True if `&` at `amp_pos` is unary address-of rather than binary/logical AND."""
    if amp_pos > 0 and text[amp_pos - 1] == "&":
        return False
    if amp_pos + 1 < len(text) and text[amp_pos + 1] in ("&", "="):
        return False
    before = text[:amp_pos].rstrip()
    if not before:
        return True
    if re.search(r"\b(?:return|case)$", before):
        return True
    last = before[-1]
    if last.isalnum() or last in ("_", "]", "'", '"'):
        return False
    if last == ")":
        depth = 0
        open_p = -1
        for k in range(len(before) - 1, -1, -1):
            if before[k] == ")":
                depth += 1
            elif before[k] == "(":
                depth -= 1
                if depth == 0:
                    open_p = k
                    break
        if open_p < 0:
            return False
        # Only unary `&` follows a C type cast `(T) &x` or control condition `if (cond) &x`.
        if re.search(r"\b(?:if|while|for|switch)\s*$", before[:open_p]):
            return True
        return bool(
            re.fullmatch(
                r"\(\s*(?:(?:const|volatile|restrict|unsigned|signed|short|long|struct|union|enum)\s+)*"
                r"[A-Za-z_]\w*(?:\s*\*)*\s*\)",
                before[open_p:],
            )
        )
    return True


def _iter_unary_addr_of_idents(text: str, *, allow_member_or_sub: bool = False) -> list[tuple[int, str]]:
    """Yield `(amp_pos, ident)` for every unary address-of `&ident` (or `&(ident)`) in `text`."""
    found: list[tuple[int, str]] = []
    for m in _UNARY_ADDR_OF_IDENT_RE.finditer(text):
        if not _is_unary_amp_at(text, m.start()):
            continue
        ident = m.group(1)
        if ident in _C_KEYWORDS:
            continue
        open_parens = m.group(0).count("(")
        tail = text[m.end() :].lstrip()
        unclosed = open_parens
        t_idx = 0
        while unclosed > 0 and t_idx < len(tail):
            if tail[t_idx] == ")":
                unclosed -= 1
                t_idx += 1
                while t_idx < len(tail) and tail[t_idx].isspace():
                    t_idx += 1
            else:
                break
        if unclosed > 0:
            continue
        after_close = tail[t_idx:]
        if not allow_member_or_sub:
            if after_close.startswith((".", "->", "[")):
                continue
        found.append((m.start(), ident))
    return found


def _has_unary_addr_of(text: str, idents: Iterable[str]) -> bool:
    """Return True if `text` takes the unary address (`&ident`) of any name in `idents`."""
    wanted = set(idents)
    if not wanted:
        return False
    return any(ident in wanted for _, ident in _iter_unary_addr_of_idents(text, allow_member_or_sub=True))


def _dominating_excluded_sentinels(
    block: str,
    call_pos: int,
    sym: str,
    norm_index: str,
    *,
    min_guard_pos: int = 0,
    enclosing_call_scopes: Sequence[tuple[int, int]] = (),
    ident_decl_scopes: Mapping[str, Sequence[tuple[int, int]]] | None = None,
) -> list[int]:
    """Return sentinel values provably excluded for the exact side-effect-free indexed operand reaching call_pos."""
    # Reject side-effecting subscripts (e.g. `ids[i++]`, assignments, function calls `fn(...)`,
    # comma ops) while permitting pure C type casts like `(int)i`.
    if re.search(r"\+\+|--|=|,|\b[A-Za-z_]\w*\s*\(", norm_index):
        return []
    excluded: set[int] = set()
    cond_re = re.compile(
        rf"\bif\s*\(\s*(?:\([^)]*\)\s*)*\b{re.escape(sym)}\s*(\[(?:[^\[\]]+)\](?:\s*\[(?:[^\[\]]+)\])*)\s*"
        rf"(==|!=)\s*(?:\([^)]*\)\s*)*(-?(?:0[xX][0-9A-Fa-f]+|\d+))\s*\)"
    )
    tracked_idents = {sym} | set(re.findall(r"\b[A-Za-z_]\w*\b", norm_index))
    # If the address of the table or any index variable is taken anywhere in the function
    # (e.g. `int *p = &i; ... *p = 1;`), alias writes can mutate it between guard and call.
    if _has_unary_addr_of(block, tracked_idents):
        return []
    write_re = re.compile(
        r"(?:"
        + "|".join(
            rf"(?:\b{re.escape(ident)}\b(?:\s*\[[^\]]*\])*\s*(?:=(?!=)|[+\-*/%&|^]=|\+\+|--))"
            rf"|(?:(?:\+\+|--)\s*\b{re.escape(ident)}\b)"
            for ident in sorted(tracked_idents)
        )
        + r")"
    )
    decl_scopes_map = ident_decl_scopes or {}
    call_scope_set = set(enclosing_call_scopes)

    def _is_shadowed_between(guard_pos: int) -> bool:
        if guard_pos < min_guard_pos:
            return True
        if not decl_scopes_map or not call_scope_set:
            return False
        for ident in tracked_idents:
            for span in decl_scopes_map.get(ident, ()):
                if span in call_scope_set and span[0] > guard_pos:
                    return True
        return False

    def _stmt_span(start: int) -> tuple[int, int] | None:
        pos = start
        while pos < len(block) and block[pos].isspace():
            pos += 1
        if pos >= len(block):
            return None
        if block[pos] == "{":
            end = _matching_brace(block, pos)
            return (pos, end) if end is not None else None
        semi = block.find(";", pos)
        return (pos, semi) if semi >= 0 else None

    def _is_unconditional_exit(stmt_text: str) -> bool:
        body = stmt_text.strip()
        if body.startswith("{") and body.endswith("}"):
            body = body[1:-1].strip()
        # Reject any nested branch/loop so partial exits (e.g. `if (flag) return;`) never match.
        # Only `return` unconditionally exits the function; `goto` can jump to a label reaching call_pos.
        if re.search(r"\b(?:if|switch|for|while|do)\b|\?", body):
            return False
        stmts = [s.strip() for s in body.split(";") if s.strip()]
        return bool(stmts) and bool(re.match(r"^return\b", stmts[-1]))

    label_re = _LABEL_OR_CASE_RE
    # Any intervening direct or indirect call between a guard and the consumer can mutate
    # file-scope/aliased tables or indices (e.g. `Mutate();`, `callbacks[j]();`, `(*fp)();`, 4925498712).
    call_re = _INTERVENING_CALL_RE

    for cm in cond_re.finditer(block, 0, call_pos):
        if _is_shadowed_between(cm.start()):
            continue
        raw_subs = re.findall(r"\[([^\[\]]+)\]", cm.group(1))
        cond_norm = "][".join(_normalize_index_expr(s) for s in raw_subs)
        if cond_norm != norm_index:
            continue
        op = cm.group(2)
        val = int(cm.group(3), 0)
        then_span = _stmt_span(cm.end())
        if then_span is None:
            continue
        then_start, then_end = then_span
        if op == "!=":
            if then_start <= call_pos <= then_end:
                region = block[then_start:call_pos]
                if (
                    not write_re.search(region)
                    and not label_re.search(region)
                    and not call_re.search(region)
                ):
                    excluded.add(val)
            continue
        # op == "=="
        if then_start <= call_pos <= then_end:
            continue
        after = then_end + 1
        while after < len(block) and block[after].isspace():
            after += 1
        if block.startswith("else", after) and (
            after + 4 == len(block) or not (block[after + 4].isalnum() or block[after + 4] == "_")
        ):
            else_span = _stmt_span(after + 4)
            if else_span is not None and else_span[0] <= call_pos <= else_span[1]:
                region = block[else_span[0]:call_pos]
                if (
                    not write_re.search(region)
                    and not label_re.search(region)
                    and not call_re.search(region)
                ):
                    excluded.add(val)
        else:
            then_body = block[then_start : then_end + 1]
            if _is_unconditional_exit(then_body):
                between = block[then_end + 1 : call_pos]
                depth = 0
                fell_out = False
                for ch in between:
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth < 0:
                            fell_out = True
                            break
                if (
                    not fell_out
                    and depth == 0
                    and not write_re.search(between)
                    and not label_re.search(between)
                    and not call_re.search(between)
                ):
                    excluded.add(val)
    return sorted(excluded)


def _dominating_scalar_excluded_sentinels(
    block: str,
    call_pos: int,
    var_name: str,
    *,
    min_guard_pos: int = 0,
    enclosing_call_scopes: Sequence[tuple[int, int]] = (),
    ident_decl_scopes: Mapping[str, Sequence[tuple[int, int]]] | None = None,
) -> list[int]:
    """Return sentinel values provably excluded for scalar variable `var_name` reaching `call_pos`."""
    excluded: set[int] = set()
    if _has_unary_addr_of(block, (var_name,)):
        return []
    cond_re = re.compile(
        rf"\bif\s*\(\s*(?:\([^)]*\)\s*)*\b{re.escape(var_name)}\b\s*"
        rf"(==|!=)\s*(?:\([^)]*\)\s*)*(-?(?:0[xX][0-9A-Fa-f]+|\d+))\s*\)"
    )
    write_re = re.compile(
        rf"(?:(?<![.>\w])\b{re.escape(var_name)}\b\s*(?:=(?!=)|[+\-*/%&|^]=|\+\+|--))"
        rf"|(?:(?:\+\+|--)\s*\b{re.escape(var_name)}\b)"
    )
    label_re = _LABEL_OR_CASE_RE
    call_re = _INTERVENING_CALL_RE
    decl_scopes_map = ident_decl_scopes or {}
    call_scope_set = set(enclosing_call_scopes)

    def _is_shadowed_between(guard_pos: int) -> bool:
        if guard_pos < min_guard_pos:
            return True
        if not decl_scopes_map or not call_scope_set:
            return False
        for span in decl_scopes_map.get(var_name, ()):
            if span in call_scope_set and span[0] > guard_pos:
                return True
        return False

    def _stmt_span(start: int) -> tuple[int, int] | None:
        pos = start
        while pos < len(block) and block[pos].isspace():
            pos += 1
        if pos >= len(block):
            return None
        if block[pos] == "{":
            end = _matching_brace(block, pos)
            return (pos, end) if end is not None else None
        semi = block.find(";", pos)
        return (pos, semi) if semi >= 0 else None

    def _is_unconditional_exit(stmt_text: str) -> bool:
        body = stmt_text.strip()
        if body.startswith("{") and body.endswith("}"):
            body = body[1:-1].strip()
        if re.search(r"\b(?:if|switch|for|while|do)\b|\?", body):
            return False
        stmts = [s.strip() for s in body.split(";") if s.strip()]
        return bool(stmts) and bool(re.match(r"^return\b", stmts[-1]))

    for cm in cond_re.finditer(block, 0, call_pos):
        if _is_shadowed_between(cm.start()):
            continue
        op = cm.group(1)
        val = int(cm.group(2), 0)
        then_span = _stmt_span(cm.end())
        if then_span is None:
            continue
        then_start, then_end = then_span
        if op == "!=":
            if then_start <= call_pos <= then_end:
                region = block[then_start:call_pos]
                if not write_re.search(region) and not label_re.search(region) and not call_re.search(region):
                    excluded.add(val)
            continue
        # op == "==": never exclude sentinel when call_pos is inside the equality branch (4924890927).
        if then_start <= call_pos <= then_end:
            continue
        after = then_end + 1
        while after < len(block) and block[after].isspace():
            after += 1
        if block.startswith("else", after) and (
            after + 4 == len(block) or not (block[after + 4].isalnum() or block[after + 4] == "_")
        ):
            else_span = _stmt_span(after + 4)
            if else_span is not None and else_span[0] <= call_pos <= else_span[1]:
                region = block[else_span[0]:call_pos]
                if not write_re.search(region) and not label_re.search(region) and not call_re.search(region):
                    excluded.add(val)
        else:
            then_body = block[then_start : then_end + 1]
            if _is_unconditional_exit(then_body):
                between = block[then_end + 1 : call_pos]
                depth = 0
                fell_out = False
                for ch in between:
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth < 0:
                            fell_out = True
                            break
                if (
                    not fell_out
                    and depth == 0
                    and not write_re.search(between)
                    and not label_re.search(between)
                    and not call_re.search(between)
                ):
                    excluded.add(val)
    return sorted(excluded)


def _parse_c_pointer_elem_spec(
    type_text: str,
    *,
    plain_char_signed: bool = False,
    typedef_int_specs: Mapping[str, tuple[int, bool]] | None = None,
) -> tuple[int, bool] | None:
    """Parse the pointee scalar integer (bits, signed) from a C pointer type like 'const signed char *'."""
    t = type_text.strip()
    if "*" not in t:
        return None
    # Reject pointer-to-pointer (`int **`).
    if t.count("*") != 1:
        return None
    base = t.split("*", 1)[0].strip()
    return _parse_c_int_cast(
        base,
        plain_char_signed=plain_char_signed,
        typedef_int_specs=typedef_int_specs,
    )


def _extract_ptr_target_entries(
    expr: str,
    *,
    plain_char_signed: bool = False,
    typedef_int_specs: Mapping[str, tuple[int, bool]] | None = None,
) -> list[tuple[str, tuple[int, bool] | None, bool]]:
    """Extract (target_sym, explicit_pointee_spec, had_unrecognized_ptr_cast) from a C pointer expression."""
    text = expr.strip()
    if not text:
        return []
    while text.startswith("(") and text.endswith(")") and _matching_paren(text, 0) == len(text) - 1:
        text = text[1:-1].strip()
    ternary = _split_top_level_ternary(text)
    if ternary is not None:
        return _extract_ptr_target_entries(
            ternary[0], plain_char_signed=plain_char_signed, typedef_int_specs=typedef_int_specs
        ) + _extract_ptr_target_entries(
            ternary[1], plain_char_signed=plain_char_signed, typedef_int_specs=typedef_int_specs
        )
    cast_spec: tuple[int, bool] | None = None
    bad_cast = False
    while True:
        cm = _LEADING_CAST_RE.match(text)
        if not cm:
            break
        rest = text[cm.end() :].strip()
        if not rest:
            break
        inner_t = cm.group(0).strip()[1:-1].strip()
        if "*" in inner_t:
            pspec = _parse_c_pointer_elem_spec(
                inner_t,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if pspec is None:
                bad_cast = True
            elif cast_spec is None:
                cast_spec = pspec
            elif cast_spec != pspec:
                bad_cast = True
        text = rest
        while text.startswith("(") and text.endswith(")") and _matching_paren(text, 0) == len(text) - 1:
            text = text[1:-1].strip()
    # Split top-level pointer arithmetic `base + offset` / `base - offset`.
    depth = 0
    for idx in range(len(text)):
        ch = text[idx]
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif depth == 0 and ch in "+-" and idx > 0:
            prev = text[:idx].rstrip()
            if prev and prev[-1] not in "(,[+-*/%&|^?:=!<>~":
                text = prev
                break
    while text.startswith("(") and text.endswith(")") and _matching_paren(text, 0) == len(text) - 1:
        text = text[1:-1].strip()
    if text.startswith("&"):
        text = text[1:].strip()
        while text.startswith("(") and text.endswith(")") and _matching_paren(text, 0) == len(text) - 1:
            text = text[1:-1].strip()
    if "->" in text or "." in text:
        return []
    m = re.match(r"^([A-Za-z_]\w*)(?:\s*\[[^\]]*\])*\s*$", text)
    if m and m.group(1) not in _C_KEYWORDS:
        return [(m.group(1), cast_spec, bad_cast)]
    return []


_PTR_DECL_ANY_RE = re.compile(
    r"^\s*(?P<ptype>(?:(?:const|volatile|register|static|restrict|unsigned|signed|short|long)\s+)*"
    r"(?:(?:struct|union|enum)\s+)?[A-Za-z_]\w*(?:\s*(?:const|volatile|restrict)\s+)*(?:\s*\*+)+)\s*"
    r"(?:(?:const|volatile|restrict)\s+)*(?P<name>[A-Za-z_]\w*)\s*(?:=(?!=)\s*(?P<rhs>[^;]+))?;"
)
_SCALAR_DECL_ANY_RE = re.compile(
    r"^\s*(?:(?:const|volatile|register|static|unsigned|signed|short|long)\s+)*"
    r"[A-Za-z_]\w*\s+(?:(?:const|volatile)\s+)*(?P<name>[A-Za-z_]\w*)\s*(?:=(?!=)\s*(?P<rhs>[^;]+))?;"
)
_PLAIN_IDENT_ASSIGN_RE = re.compile(
    r"^\s*([A-Za-z_]\w*)\s*=(?!=)\s*([^;]+);"
)
_SCALAR_MUTATE_RE = re.compile(
    r"(?:(?<![.>\w])\b([A-Za-z_]\w*)\b\s*(?:\+\+|--|[+\-*/%&|^]=|<<=|>>=))"
    r"|(?:(?:\+\+|--)\s*\b([A-Za-z_]\w*)\b(?![.\[\->]))"
)
_LOCAL_CHAIN_ASSIGN_RE = re.compile(
    r"(?:\(\s*([A-Za-z_]\w*)\s*[+-](?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)|\b([A-Za-z_]\w*))"
    r"((?:(?:\[[^\]]*\])|(?:\.|->)[A-Za-z_]\w*)+)\s*([+\-*/%&|^]?=|<<=|>>=)\s*([^;]+);"
)
_LOCAL_CHAIN_INCDEC_RE = re.compile(
    r"(?:\+\+|--)\s*(?:\(\s*([A-Za-z_]\w*)\s*[+-][^)]*\)|\b([A-Za-z_]\w*))"
    r"((?:(?:\[[^\]]*\])|(?:\.|->)[A-Za-z_]\w*)+)"
    r"|(?:\(\s*([A-Za-z_]\w*)\s*[+-][^)]*\)|\b([A-Za-z_]\w*))"
    r"((?:(?:\[[^\]]*\])|(?:\.|->)[A-Za-z_]\w*)+)\s*(?:\+\+|--)"
)


def _parse_tree_original(
    dump_text: str,
    *,
    valid_struct_fields: Mapping[str, set[str]] | None = None,
    excluded_struct_fields: Mapping[str, set[str]] | None = None,
    member_struct_types: Mapping[tuple[str, str], tuple[str, bool]] | None = None,
    ordered_struct_members: Mapping[str, list[tuple[str, tuple[str, bool] | None]]] | None = None,
    scoped_tag_types: Mapping[tuple[str | None, str], Sequence[str]] | None = None,
    local_var_types: Mapping[tuple[str, str], Sequence[str]] | None = None,
    local_int_array_vars: Mapping[tuple[str, str], tuple[int, bool]] | None = None,
    display_names: Mapping[str, str] | None = None,
    plain_char_signed: bool = False,
    typedef_int_specs: Mapping[Any, tuple[int, bool] | None] | None = None,
    member_byte_signed: Mapping[tuple[str, str], bool] | None = None,
    member_struct_dims: Mapping[tuple[str, str], tuple[int | None, ...]] | None = None,
    member_msg_array_counts: Mapping[tuple[str, str], int | None] | None = None,
    union_types: frozenset[str] | set[str] | None = None,
    anon_struct_members: Mapping[str, Sequence[tuple[str, str, tuple[int | None, ...]]]] | None = None,
    dwarf_ptr_elem_specs: Mapping[tuple[str | None, str], tuple[int, bool] | None] | None = None,
    dwarf_arr_elem_specs: Mapping[tuple[str | None, str], tuple[int, bool] | None] | None = None,
    dwarf_ptr_byte_sizes: Mapping[tuple[str | None, str], int | None] | None = None,
    func_param_names: Mapping[str, set[str]] | None = None,
    file_scope_var_names: frozenset[str] | set[str] | None = None,
    func_return_struct_types: Mapping[str, str] | None = None,
    dwarf_var_array_specs: Mapping[tuple[str | None, str], tuple[int, tuple[int, ...]] | None] | None = None,
    dwarf_member_array_specs: Mapping[tuple[str, str], tuple[int, tuple[int, ...]]] | None = None,
    local_defined_functions: frozenset[str] | set[str] | None = None,
    nonnull_local_ptr_arrays: frozenset[str] | set[str] | None = None,
) -> tuple[Any, ...]:
    direct_calls: list[dict[str, Any]] = []
    shop_calls: list[dict[str, Any]] = []
    array_call_refs: list[dict[str, Any]] = []
    field_table_refs: list[dict[str, Any]] = []
    local_fields: list[dict[str, Any]] = []
    local_integer_arrays: dict[str, list[int]] = {}
    unresolved_local_arrays: set[str] = set()
    escaped_global_idents: set[str] = set()
    subtitle_help_targets: set[int] = set()
    subtitle_help_calls: list[dict[str, Any]] = []
    event_slot_c_targets: set[int] = set()
    event_slot_c_calls: list[dict[str, Any]] = []
    defined_functions: list[str] = []
    function_calls: dict[str, list[str]] = {}
    queue_mutating_functions: set[str] = set()
    slot_c_mutating_functions: set[str] = set()
    raw_slot_c_mutating_functions: set[str] = set()
    unconditional_slot_c_functions: set[str] = set()
    indirect_call_functions: set[str] = set()
    callback_table_refs: dict[str, list[tuple[str, str]]] = {}
    message_getters: dict[str, dict[str, Any]] = {}
    getter_call_refs: list[dict[str, Any]] = []
    func_font_summaries: dict[str, dict[str, Any]] = {}
    func_cg_summaries: dict[str, dict[str, Any]] = {}
    cache_overwrite_helper_calls: list[dict[str, Any]] = []
    fixed_width_surface_allocations: dict[str, dict[str, Any]] = {}
    fixed_width_surface_resolvers: list[dict[str, Any]] = []
    valid_map = valid_struct_fields or {}
    excluded_map = excluded_struct_fields or {}
    nested_types = member_struct_types or {}
    ordered_map = ordered_struct_members or {}
    tag_types_map = scoped_tag_types or {}
    var_types_map = local_var_types or {}
    int_arr_vars_map = local_int_array_vars or {}
    disp_map = display_names or {}
    dwarf_ptr_specs_map = dwarf_ptr_elem_specs or {}
    dwarf_arr_specs_map = dwarf_arr_elem_specs or {}
    dwarf_ptr_sizes_map = dwarf_ptr_byte_sizes or {}
    dwarf_var_buf_map = dwarf_var_array_specs or {}
    dwarf_mem_buf_map = dwarf_member_array_specs or {}
    anon_struct_map = anon_struct_members or {}
    local_def_fns = frozenset(local_defined_functions or ())
    nonnull_ptr_arrs = frozenset(nonnull_local_ptr_arrays or ())

    def _resolve_dwarf_type_keys(caller_fn: str, vname: str | None, tag_name: str | None) -> list[str]:
        if vname is not None:
            vkeys = list(var_types_map.get((caller_fn, vname), ()))
            if not vkeys:
                vkeys = list(var_types_map.get((None, vname), ()))
            if vkeys:
                if tag_name is not None:
                    matching = [k for k in vkeys if disp_map.get(k) == tag_name]
                    if matching:
                        return matching
                return vkeys
        if tag_name is not None:
            fn_keys = list(tag_types_map.get((caller_fn, tag_name), ()))
            if fn_keys:
                return fn_keys
            cu_keys = list(tag_types_map.get((None, tag_name), ()))
            if cu_keys:
                return cu_keys
            return [tag_name]
        return []

    # Split into function blocks so calls and local automatic arrays/structs keep
    # exact function-local and lexical-scope identity.
    _local_scalar_decl_re = _LOCAL_SCALAR_DECL_RE
    file_scope_vars = frozenset(file_scope_var_names or ())
    func_ret_structs = func_return_struct_types or {}
    all_typedef_specs = typedef_int_specs or {}
    is_scoped_typedefs = any(isinstance(k, tuple) for k in all_typedef_specs)

    def _typedef_specs_for_fn(fn_name: str) -> dict[str, tuple[int, bool]]:
        if not is_scoped_typedefs:
            return {k: v for k, v in all_typedef_specs.items() if v is not None}
        resolved: dict[str, tuple[int, bool]] = {}
        for (sfn, tname), tspec in all_typedef_specs.items():
            if sfn is None and tspec is not None:
                resolved[tname] = tspec
        for (sfn, tname), tspec in all_typedef_specs.items():
            if sfn == fn_name:
                if tspec is None:
                    resolved.pop(tname, None)
                else:
                    resolved[tname] = tspec
        return resolved

    func_blocks = re.split(r"(?m)^;; Function ", dump_text)

    # Pass 0: discover unit-local (static) locale-dispatch helper functions that
    # switch on ExpansionLocale_GetCurrent() and unconditionally return a proven
    # non-NULL pointer for specific locale IDs (e.g. GetLocalizedInitialMultiArenaRankingName).
    nonnull_locale_helpers: dict[str, frozenset[str]] = {}
    _locale_switch_re = re.compile(
        r"\bswitch\s*\(\s*(?:\([^)]*\)\s*)*ExpansionLocale_GetCurrent\s*\(\s*\)\s*\)\s*\{"
    )
    for _hb in func_blocks[1:]:
        _hfl = _hb.split("\n", 1)[0]
        _hfm = re.match(r"([A-Za-z_]\w*)", _hfl)
        if not _hfm:
            continue
        _hname = _hfm.group(1)
        if _hname not in local_def_fns:
            continue
        _swm = _locale_switch_re.search(_hb)
        if _swm is None:
            continue
        _sw_open = _swm.end() - 1
        _sw_close = _matching_brace(_hb, _sw_open)
        if _sw_close is None:
            continue
        _sw_body = _hb[_sw_open + 1 : _sw_close]
        _case_matches = list(
            re.finditer(r"\b(?:case\s+(0[xX][0-9A-Fa-f]+|\d+)\s*:|default\s*:)", _sw_body)
        )
        _guaranteed: set[str] = set()
        for _ci, _cm in enumerate(_case_matches):
            _cid_txt = _cm.group(1)
            if _cid_txt is None:
                continue
            _cid = int(_cid_txt, 0)
            _lcode = _EXPANSION_LOCALE_ID_TO_CODE.get(_cid)
            if _lcode is None:
                continue
            _seg_end = _case_matches[_ci + 1].start() if _ci + 1 < len(_case_matches) else len(_sw_body)
            _seg = _sw_body[_cm.end() : _seg_end].lstrip(" \t\r\n;")
            _rm = re.match(r"return\s+([^;]+);", _seg)
            if _rm is None:
                continue
            _rexpr, _ = _strip_outer_ptr_casts(_rm.group(1).strip())
            if _rexpr.startswith('"') and _rexpr.endswith('"'):
                _guaranteed.add(_lcode)
            elif re.match(r"^&\s*[A-Za-z_]\w*", _rexpr):
                _guaranteed.add(_lcode)
            else:
                _am = re.match(r"^([A-Za-z_]\w*)\s*\[[^\]]+\]\s*$", _rexpr)
                if _am is not None and _am.group(1) in nonnull_ptr_arrs:
                    _guaranteed.add(_lcode)
        if _guaranteed:
            nonnull_locale_helpers[_hname] = frozenset(_guaranteed)

    # Pass 0b: precompute TU-wide font-object glyph styles once per TU using binding-aware
    # engine call matching so shadowed/member/string-literal calls never fabricate font state
    # (4927241259, 4935805116).
    tu_font_styles: dict[str, set[str]] = {}
    if _TU_FONT_RE.search(dump_text):
        for _fb in func_blocks[1:]:
            _ffl = _fb.split("\n", 1)[0]
            _ffm = re.match(r"([A-Za-z_]\w*)", _ffl)
            _ffn = _ffm.group(1) if _ffm else "<anon>"
            _fmasked = _mask_c_string_literals(_fb)
            if not _TU_FONT_RE.search(_fmasked):
                continue
            _ftdefs = _typedef_specs_for_fn(_ffn)
            _fscopes = _compute_lexical_scopes(_fb)
            _fdef_scope = (0, len(_fb))
            _fvar_decl_pos: dict[tuple[tuple[int, int], str], int] = {}
            _fext_decl_pos: dict[tuple[tuple[int, int], str], int] = {}
            for _fp_nm in (func_param_names or {}).get(_ffn, ()):
                _fvar_decl_pos[(_fdef_scope, _fp_nm)] = 0
            _foff = 0
            for _fline, _fml in zip(_fb.splitlines(keepends=True), _fmasked.splitlines(keepends=True)):
                _fmt = _fml.rstrip("\r\n")
                _fenc = _enclosing_scopes(_fscopes, _foff)
                _fsp = _fenc[0] if _fenc else _fdef_scope
                if not _fmt.lstrip().startswith(";;"):
                    _fext = _EXTERN_FUNC_DECL_RE.match(_fmt)
                    if _fext and _fext.group(1) not in _C_KEYWORDS:
                        _enm = _fext.group(1)
                        _prev_e = _fext_decl_pos.get((_fsp, _enm))
                        if _prev_e is None or _foff < _prev_e:
                            _fext_decl_pos[(_fsp, _enm)] = _foff
                    else:
                        _ffnp = _extract_local_fnptr_decl_name(_fmt)
                        if _ffnp is not None:
                            _fvar_decl_pos[(_fsp, _ffnp)] = _foff
                        else:
                            _fpm = _PTR_DECL_ANY_RE.match(_fmt)
                            if _fpm and _fpm.group("name") not in _C_KEYWORDS:
                                _fvar_decl_pos[(_fsp, _fpm.group("name"))] = _foff
                            else:
                                _fsm = _local_scalar_decl_re.match(_fmt)
                                if _fsm:
                                    _fvar_decl_pos[(_fsp, _fsm.group(1))] = _foff
                                else:
                                    _fsm2 = _SCALAR_DECL_ANY_RE.match(_fmt)
                                    if (
                                        _fsm2
                                        and "*" not in _fmt.split("=", 1)[0]
                                        and "[" not in _fmt.split("=", 1)[0]
                                        and _fsm2.group("name") not in _C_KEYWORDS
                                        and not _fmt.lstrip().startswith(
                                            ("return ", "goto ", "case ", "extern ", "typedef ")
                                        )
                                    ):
                                        _fvar_decl_pos[(_fsp, _fsm2.group("name"))] = _foff
                _foff += len(_fline)

            def _is_tu_font_shadowed(pos: int, name: str) -> bool:
                for _enc in _enclosing_scopes(_fscopes, pos):
                    _ep = _fext_decl_pos.get((_enc, name))
                    _vp = _fvar_decl_pos.get((_enc, name))
                    _ea = _ep is not None and pos >= _ep
                    _va = _vp is not None and pos >= _vp
                    if _ea and not _va:
                        return False
                    if _va and not _ea:
                        return True
                    if _ea and _va:
                        return _vp > _ep
                if (_fdef_scope, name) in _fvar_decl_pos:
                    return True
                return name in file_scope_vars

            def _tu_norm_font(expr_txt: str) -> str:
                _cl, _, _ = _strip_tree_casts_checked(
                    expr_txt.strip(),
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=_ftdefs,
                )
                return re.sub(r"\s+", "", _cl)

            def _tu_parse_int(expr_txt: str) -> int | None:
                _cl, _lc, _unr = _strip_tree_casts_checked(
                    expr_txt.strip(),
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=_ftdefs,
                )
                if not _unr and _INT_LITERAL_RE.fullmatch(_cl):
                    return _apply_c_int_casts(int(_cl, 0), _lc)
                return None

            def _tu_is_null(expr_txt: str) -> bool:
                _nm = _tu_norm_font(expr_txt)
                if _nm in ("NULL", "nullptr", "0", "0B", "0b", "0u", "0U", "0l", "0L", "0ul", "0UL"):
                    return True
                return _tu_parse_int(expr_txt) == 0

            _tu_cur_font = "__default__"
            for tf_m, tf_open, tf_close in _iter_engine_call_matches(
                _TU_FONT_RE,
                _fb,
                _fmasked,
                is_shadowed=_is_tu_font_shadowed,
            ):
                tf_fn = tf_m.group(1)
                tf_args = _split_top_level(_fb[tf_open + 1 : tf_close], ",")
                if tf_fn == "InitTextFont":
                    fk = "__default__" if (not tf_args or _tu_is_null(tf_args[0])) else _tu_norm_font(tf_args[0])
                    _tu_cur_font = fk
                    tu_font_styles.setdefault(fk, set()).add("system")
                elif tf_fn == "ResetText":
                    _tu_cur_font = "__default__"
                    tu_font_styles.setdefault("__default__", set()).add("system")
                elif tf_fn == "SetTextFont" and tf_args:
                    _tu_cur_font = "__default__" if _tu_is_null(tf_args[0]) else _tu_norm_font(tf_args[0])
                elif tf_fn == "InitSystemTextFont":
                    tu_font_styles.setdefault(_tu_cur_font, set()).add("system")
                elif tf_fn == "InitTalkTextFont":
                    tu_font_styles.setdefault(_tu_cur_font, set()).add("talk")
                elif tf_fn == "SetTextFontGlyphs" and tf_args:
                    gv = _tu_parse_int(tf_args[0])
                    if gv == 1:
                        tu_font_styles.setdefault(_tu_cur_font, set()).add("talk")
                    elif gv == 0:
                        tu_font_styles.setdefault(_tu_cur_font, set()).add("system")
                    else:
                        tu_font_styles.setdefault(_tu_cur_font, set()).update(("system", "talk"))

    for block in func_blocks[1:]:
        _prev_local_fields_len = len(local_fields)
        first_line = block.split("\n", 1)[0]
        fn_match = re.match(r"([A-Za-z_]\w*)", first_line)
        caller_fn = fn_match.group(1) if fn_match else "<anon>"
        if caller_fn != "<anon>":
            defined_functions.append(caller_fn)
        typedef_int_specs = _typedef_specs_for_fn(caller_fn)

        # Mask C string/char literal contents with same-length spaces so regex scans
        # ignore call-looking text inside quoted strings while preserving exact offsets.
        masked_block = _mask_c_string_literals(block)
        if caller_fn != "<anon>":
            callees = sorted({
                cm.group(1)
                for cm in re.finditer(r"(?<![.\w>])\b([A-Za-z_]\w*)\s*\(", masked_block)
                if cm.group(1) not in _C_CALL_KEYWORDS and cm.group(1) != caller_fn
            })
            if callees:
                function_calls[caller_fn] = callees
            mut_q, mut_sc, mut_raw_sc, uncond_sc, has_ind = _classify_event_slot_mutations(masked_block)
            if mut_q:
                queue_mutating_functions.add(caller_fn)
            if mut_sc:
                slot_c_mutating_functions.add(caller_fn)
            if mut_raw_sc:
                raw_slot_c_mutating_functions.add(caller_fn)
            if uncond_sc:
                unconditional_slot_c_functions.add(caller_fn)
            if has_ind:
                indirect_call_functions.add(caller_fn)
            cb_pairs: list[tuple[str, str]] = []
            disp_counts: dict[str, int] = {}
            for tm in _CALLBACK_TABLE_DISPATCH_RE.finditer(masked_block):
                d_fn, t_sym = tm.group(1), tm.group(2)
                cb_pairs.append((d_fn, t_sym))
                disp_counts[d_fn] = disp_counts.get(d_fn, 0) + 1
            if cb_pairs:
                # Only allow replacing a dispatcher in function_calls when every call site
                # to that dispatcher in caller_fn resolved to a static table argument.
                filtered_pairs = []
                for d_fn, t_sym in sorted(set(cb_pairs)):
                    total_d = len(re.findall(rf"(?<![.\w>])\b{re.escape(d_fn)}\s*\(", masked_block))
                    if disp_counts.get(d_fn, 0) == total_d:
                        filtered_pairs.append((d_fn, t_sym))
                    else:
                        filtered_pairs.append(("", t_sym))
                callback_table_refs[caller_fn] = filtered_pairs
        scopes = _compute_lexical_scopes(block)
        full_expr_starts, full_expr_ends = _compute_full_expr_spans(masked_block)
        default_scope = (0, len(block))

        def _full_expr_span_at(pos: int) -> tuple[int, int]:
            idx = bisect_right(full_expr_starts, pos) - 1
            if 0 <= idx < len(full_expr_starts) and full_expr_starts[idx] <= pos < full_expr_ends[idx]:
                return (full_expr_starts[idx], full_expr_ends[idx])
            return (pos, pos + 1)

        def _innermost_scope(pos: int) -> tuple[int, int]:
            enc = _enclosing_scopes(scopes, pos)
            return enc[0] if enc else default_scope

        # 1. Extract function-local automatic integer arrays, scalar/index decl scopes,
        #    and struct declarations/initializers FIRST so every call, write, and sentinel
        #    guard binds to its exact enclosing lexical declaration.
        scope_struct_types: dict[tuple[tuple[int, int], str], list[str]] = {}
        scope_array_keys: dict[tuple[tuple[int, int], str], str] = {}
        ident_decl_scopes: dict[str, list[tuple[int, int]]] = {}
        scope_var_decl_pos: dict[tuple[tuple[int, int], str], int] = {}
        scope_extern_func_decls: dict[tuple[tuple[int, int], str], int] = {}

        def _record_local_var_binding(s_span: tuple[int, int], name: str, decl_pos: int) -> None:
            prev = scope_var_decl_pos.get((s_span, name))
            if prev is None or decl_pos > prev:
                scope_var_decl_pos[(s_span, name)] = decl_pos

        for _fp_name in (func_param_names or {}).get(caller_fn, ()):
            ident_decl_scopes.setdefault(_fp_name, []).append(default_scope)
            scope_var_decl_pos[(default_scope, _fp_name)] = 0
        declared_local_array_keys: set[str] = set()
        declared_local_array_names: set[str] = set()
        mutable_local_array_keys: set[str] = set()
        elem_assigned_arrays: dict[str, list[int]] = {}
        elem_nonconst_arrays: set[str] = set()

        # Collect distinct lexical scopes per (vname, sname) in source order so sibling
        # blocks declaring distinct local structs with the same tag/variable name bind 1:1
        # to their exact DWARF DIEs instead of merging across sibling scopes.
        struct_decl_scopes_by_var: dict[tuple[str, str], list[tuple[int, int]]] = {}
        struct_decl_matches = list(_LOCAL_DECL_STRUCT_RE.finditer(masked_block))
        struct_init_matches = list(_LOCAL_STRUCT_INIT_RE.finditer(masked_block))
        for decl in struct_decl_matches:
            s_span = _innermost_scope(decl.start())
            sname, vname = decl.group(1), decl.group(3)
            bucket = struct_decl_scopes_by_var.setdefault((vname, sname), [])
            if s_span not in bucket:
                bucket.append(s_span)
        for init_decl in struct_init_matches:
            s_span = _innermost_scope(init_decl.start())
            sname, vname = init_decl.group(1), init_decl.group(2)
            bucket = struct_decl_scopes_by_var.setdefault((vname, sname), [])
            if s_span not in bucket:
                bucket.append(s_span)

        def _scoped_dwarf_type_keys(
            s_span: tuple[int, int], vname: str, sname: str
        ) -> list[str]:
            tkeys = _resolve_dwarf_type_keys(caller_fn, vname, sname)
            decl_scopes = struct_decl_scopes_by_var.get((vname, sname), ())
            if len(tkeys) > 1 and len(decl_scopes) == len(tkeys) and s_span in decl_scopes:
                return [tkeys[decl_scopes.index(s_span)]]
            return tkeys

        for decl in struct_decl_matches:
            s_span = _innermost_scope(decl.start())
            sname, vname = decl.group(1), decl.group(3)
            scope_struct_types[(s_span, vname)] = _scoped_dwarf_type_keys(s_span, vname, sname)
            ident_decl_scopes.setdefault(vname, []).append(s_span)
            _record_local_var_binding(s_span, vname, decl.start())

        # Register local struct initializer variable types and spans up front; walk
        # their field expressions after Pass 1a-1c so local arrays, pointer aliases,
        # and scalar table temporaries are already bound.
        seen_init_spans: set[tuple[int, int]] = set()
        pending_struct_inits: list[tuple[int, str, list[str], str, tuple[int | None, ...]]] = []
        for init_decl in struct_init_matches:
            sname, vname, dims_text = init_decl.group(1), init_decl.group(2), init_decl.group(3)
            s_span = _innermost_scope(init_decl.start())
            tkeys = _scoped_dwarf_type_keys(s_span, vname, sname)
            scope_struct_types[(s_span, vname)] = tkeys
            ident_decl_scopes.setdefault(vname, []).append(s_span)
            _record_local_var_binding(s_span, vname, init_decl.start())
            brace_start = init_decl.end() - 1
            brace_end = _matching_brace(block, brace_start)
            if brace_end is None:
                continue
            span = (brace_start, brace_end)
            if span in seen_init_spans:
                continue
            seen_init_spans.add(span)
            arr_dims = _parse_declared_array_dims(dims_text)
            pending_struct_inits.append(
                (init_decl.start(), vname, tkeys or [sname], block[brace_start : brace_end + 1], arr_dims)
            )

        def _match_local_int_array_decl(
            text_line: str,
        ) -> tuple[str, str, str | None, str | None, bool, bool, tuple[int, bool] | None] | None:
            m = _LOCAL_INT_ARRAY_DECL_RE.match(text_line)
            if m:
                qual_text = f"{m.group('qual')}{m.group('type')} {m.group('post_qual')}"
                decl_type = m.group("type")
                if re.search(r"\bunsigned\b", qual_text):
                    is_signed_byte = False
                elif re.search(r"\bsigned\b", qual_text):
                    is_signed_byte = True
                elif decl_type == "char":
                    is_signed_byte = plain_char_signed
                else:
                    is_signed_byte = decl_type in ("s8", "int8_t")
                is_const_decl = bool(re.search(r"\bconst\b", qual_text))
                elem_spec = _parse_c_int_cast(
                    qual_text,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                return (
                    m.group("name"),
                    m.group("dims"),
                    m.group("brace"),
                    m.group("str"),
                    is_signed_byte,
                    is_const_decl,
                    elem_spec,
                )
            tm = _LOCAL_TYPEDEF_ARRAY_DECL_RE.match(text_line)
            if tm and tm.group("type") not in _C_KEYWORDS:
                vname = tm.group("name")
                aspec = int_arr_vars_map.get((caller_fn, vname))
                if aspec is not None:
                    qual_text = f"{tm.group('qual')}{tm.group('post_qual')}"
                    is_const_decl = bool(re.search(r"\bconst\b", qual_text))
                    return (
                        vname,
                        tm.group("dims"),
                        tm.group("brace"),
                        tm.group("str"),
                        aspec[1],
                        is_const_decl,
                        (aspec[0] * 8, bool(aspec[1])),
                    )
            return None

        # Pass 1a: collect every local finite integer array, pointer, & scalar declaration with its exact scope.
        local_arr_elem_specs: dict[str, tuple[int, bool] | None] = {}
        scope_array_buffer_specs: dict[tuple[tuple[int, int], str], tuple[int, tuple[int, ...]]] = {}
        scope_ptr_elem_specs: dict[tuple[tuple[int, int], str], tuple[int, bool] | None] = {}
        scope_decl_spans: dict[str, set[tuple[int, int]]] = {}
        line_spans: list[tuple[int, str, str]] = []
        offset = 0
        raw_lines = block.splitlines(keepends=True)
        masked_lines = masked_block.splitlines(keepends=True)
        for raw_line, m_line in zip(raw_lines, masked_lines):
            line_text = raw_line.rstrip("\r\n")
            masked_text = m_line.rstrip("\r\n")
            line_spans.append((offset, line_text, masked_text))
            s_span = _innermost_scope(offset)
            arr_info = _match_local_int_array_decl(line_text)
            if arr_info is not None:
                vname, dims_text, init_brace, init_str, is_signed_byte, is_const_decl, elem_spec = arr_info
                key = f"{caller_fn}::@{s_span[0]}:{s_span[1]}::{vname}"
                scope_array_keys[(s_span, vname)] = key
                local_arr_elem_specs[key] = elem_spec
                decl_dims = _parse_declared_array_dims(dims_text)
                if elem_spec is not None and decl_dims and all(d is not None for d in decl_dims):
                    scope_array_buffer_specs[(s_span, vname)] = (
                        elem_spec[0] // 8,
                        tuple(int(d) for d in decl_dims if d is not None),
                    )
                else:
                    dw_spec = dwarf_var_buf_map.get((caller_fn, vname))
                    if dw_spec is not None:
                        scope_array_buffer_specs[(s_span, vname)] = dw_spec
                ident_decl_scopes.setdefault(vname, []).append(s_span)
                scope_decl_spans.setdefault(vname, set()).add(s_span)
                _record_local_var_binding(s_span, vname, offset)
                declared_local_array_keys.add(key)
                declared_local_array_names.add(vname)
                if not is_const_decl:
                    mutable_local_array_keys.add(key)
                declared_count, nonconst_dim = _parse_declared_array_extent(dims_text)
                if nonconst_dim:
                    unresolved_local_arrays.add(key)
                elif init_brace is not None:
                    vals = _extract_brace_int_values(init_brace)
                    if vals is not None:
                        # Preserve C implicit zero-initialization for partially initialized arrays.
                        if declared_count is not None and len(vals) < declared_count and 0 not in vals:
                            vals = list(vals) + [0]
                        local_integer_arrays[key] = vals
                    else:
                        unresolved_local_arrays.add(key)
                elif init_str is not None:
                    vals = _decode_c_byte_string(init_str, signed=is_signed_byte)
                    # Preserve C string NUL terminator and any zero-padded tail bytes.
                    if (declared_count is None or len(vals) < declared_count) and 0 not in vals:
                        vals = list(vals) + [0]
                    local_integer_arrays[key] = vals
            elif not masked_text.lstrip().startswith(";;"):
                ext_fn_decl = _EXTERN_FUNC_DECL_RE.match(masked_text)
                if ext_fn_decl and ext_fn_decl.group(1) not in _C_KEYWORDS:
                    ext_fn_name = ext_fn_decl.group(1)
                    prev_ext = scope_extern_func_decls.get((s_span, ext_fn_name))
                    if prev_ext is None or offset < prev_ext:
                        scope_extern_func_decls[(s_span, ext_fn_name)] = offset
                else:
                    fnptr_var = _extract_local_fnptr_decl_name(masked_text)
                    if fnptr_var is not None:
                        ident_decl_scopes.setdefault(fnptr_var, []).append(s_span)
                        scope_decl_spans.setdefault(fnptr_var, set()).add(s_span)
                        _record_local_var_binding(s_span, fnptr_var, offset)
                    else:
                        pm_decl = _PTR_DECL_ANY_RE.match(masked_text)
                        if pm_decl and pm_decl.group("name") not in _C_KEYWORDS:
                            pvar = pm_decl.group("name")
                            ident_decl_scopes.setdefault(pvar, []).append(s_span)
                            scope_decl_spans.setdefault(pvar, set()).add(s_span)
                            _record_local_var_binding(s_span, pvar, offset)
                            pspec = _parse_c_pointer_elem_spec(
                                pm_decl.group("ptype"),
                                plain_char_signed=plain_char_signed,
                                typedef_int_specs=typedef_int_specs,
                            )
                            scope_ptr_elem_specs[(s_span, pvar)] = pspec
                        else:
                            scalar_decl = _local_scalar_decl_re.match(masked_text)
                            if scalar_decl:
                                vname = scalar_decl.group(1)
                                ident_decl_scopes.setdefault(vname, []).append(s_span)
                                scope_decl_spans.setdefault(vname, set()).add(s_span)
                                _record_local_var_binding(s_span, vname, offset)
                            else:
                                sm_decl = _SCALAR_DECL_ANY_RE.match(masked_text)
                                if (
                                    sm_decl
                                    and "*" not in masked_text.split("=", 1)[0]
                                    and "[" not in masked_text.split("=", 1)[0]
                                    and sm_decl.group("name") not in _C_KEYWORDS
                                    and not masked_text.lstrip().startswith(
                                        ("return ", "goto ", "case ", "extern ", "typedef ")
                                    )
                                ):
                                    vname = sm_decl.group("name")
                                    ident_decl_scopes.setdefault(vname, []).append(s_span)
                                    scope_decl_spans.setdefault(vname, set()).add(s_span)
                                    _record_local_var_binding(s_span, vname, offset)
            offset += len(raw_line)

        def _is_callee_shadowed(pos: int, name: str) -> bool:
            """Return True iff `name` at `pos` lexically binds to a parameter, local, or file-scope variable."""
            for enc in _enclosing_scopes(scopes, pos):
                ext_pos = scope_extern_func_decls.get((enc, name))
                var_pos = scope_var_decl_pos.get((enc, name))
                ext_active = ext_pos is not None and pos >= ext_pos
                var_active = var_pos is not None and pos >= var_pos
                if ext_active and not var_active:
                    return False
                if var_active and not ext_active:
                    return True
                if ext_active and var_active:
                    return var_pos > ext_pos
            if (default_scope, name) in scope_var_decl_pos:
                return True
            if name in file_scope_vars:
                return True
            return False

        def _resolve_ident_key(pos: int, name: str) -> tuple[tuple[int, int], str]:
            """Resolve variable `name` at `pos` to its innermost enclosing lexical declaration scope (4924688618)."""
            spans = scope_decl_spans.get(name)
            if spans:
                for enc in _enclosing_scopes(scopes, pos):
                    if enc in spans:
                        return (enc, name)
            return (default_scope, name)

        def _resolve_array_elem_spec(sym: str, local_key: str | None) -> tuple[int, bool] | None:
            if local_key is not None:
                return local_arr_elem_specs.get(local_key)
            if (caller_fn, sym) in dwarf_arr_specs_map:
                return dwarf_arr_specs_map[(caller_fn, sym)]
            return dwarf_arr_specs_map.get((None, sym))

        def _resolve_ptr_elem_spec(pkey: tuple[tuple[int, int], str]) -> tuple[int, bool] | None:
            if pkey in scope_ptr_elem_specs:
                return scope_ptr_elem_specs[pkey]
            pname = pkey[1]
            if (caller_fn, pname) in dwarf_ptr_specs_map:
                return dwarf_ptr_specs_map[(caller_fn, pname)]
            return dwarf_ptr_specs_map.get((None, pname))

        def _resolve_local_array(pos: int, name: str) -> tuple[str | None, int]:
            for s_span in _enclosing_scopes(scopes, pos):
                key = scope_array_keys.get((s_span, name))
                if key is not None:
                    return key, s_span[0]
            key = scope_array_keys.get((default_scope, name))
            if key is not None:
                return key, default_scope[0]
            # Fail closed if DWARF proves this is a local integer array whose declaration
            # was never parsed in this function (never hijack an outer global after a sibling block).
            if (caller_fn, name) in int_arr_vars_map and name not in declared_local_array_names:
                fallback_key = f"{caller_fn}::dwarf_unresolved::{name}"
                unresolved_local_arrays.add(fallback_key)
                return fallback_key, 0
            return None, 0

        def _resolve_local_struct(pos: int, name: str) -> list[str]:
            for s_span in _enclosing_scopes(scopes, pos):
                tkeys = scope_struct_types.get((s_span, name))
                if tkeys is not None:
                    return tkeys
            tkeys = scope_struct_types.get((default_scope, name))
            if tkeys is not None:
                return tkeys
            return _resolve_dwarf_type_keys(caller_fn, name, None)

        # Defer member-chain assignments until Pass 1c finishes building ptr_aliases
        # and scalar_table_origins so `proc->mid = ids[i]`, `proc->mid = p[i]`, and
        # `proc->mid = id` all resolve finite-table provenance cleanly.
        pending_chain_assigns: list[tuple[int, str, str, str, str, str]] = []
        # Keyed by lexical declaration `(decl_scope, var_name)` so sibling scopes never leak (4924688618).
        raw_ptr_edges: dict[tuple[tuple[int, int], str], list[tuple[str, int, tuple[int, bool] | None, bool]]] = {}
        ptr_decl_init_stmts: list[tuple[int, tuple[tuple[int, int], str], str]] = []
        scalar_assign_stmts: list[tuple[int, tuple[tuple[int, int], str], str]] = []
        mutated_scalar_positions: dict[tuple[tuple[int, int], str], list[int]] = {}
        # Track address-taken scalars (`&id`) separately so later overwrites `id = 1;`
        # cannot clear the escape warning while aliases can still write through `*p` (4929057361).
        addr_escaped_scalar_positions: dict[tuple[tuple[int, int], str], list[int]] = {}

        def _record_mutated_scalar(m_key: tuple[tuple[int, int], str], m_pos: int) -> None:
            pts = mutated_scalar_positions.setdefault(m_key, [])
            if m_pos not in pts:
                pts.append(m_pos)

        def _record_addr_escaped_scalar(e_key: tuple[tuple[int, int], str], e_pos: int) -> None:
            pts = addr_escaped_scalar_positions.setdefault(e_key, [])
            if e_pos not in pts:
                pts.append(e_pos)

        # Pass 1b: track element writes (plain, compound, ++/--, &arr[idx]), address escapes, & pointer/scalar provenance.
        for line_off, line_text, masked_text in line_spans:
            if _match_local_int_array_decl(line_text) is not None:
                continue
            stripped_m = masked_text.lstrip()
            if not stripped_m.startswith(";;"):
                pm = _PTR_DECL_ANY_RE.match(masked_text)
                if pm and pm.group("rhs") is not None and pm.group("name") not in _C_KEYWORDS:
                    pvar, prhs = pm.group("name"), pm.group("rhs")
                    ppos = line_off + pm.start()
                    pkey = _resolve_ident_key(ppos, pvar)
                    ptr_decl_init_stmts.append((ppos, pkey, prhs))
                    for tsym, cspec, bad_c in _extract_ptr_target_entries(
                        prhs,
                        plain_char_signed=plain_char_signed,
                        typedef_int_specs=typedef_int_specs,
                    ):
                        raw_ptr_edges.setdefault(pkey, []).append((tsym, ppos, cspec, bad_c))
                else:
                    am = _PLAIN_IDENT_ASSIGN_RE.match(masked_text)
                    if am and am.group(1) not in _C_KEYWORDS:
                        lhs_id, rhs_txt = am.group(1), am.group(2)
                        apos = line_off + am.start()
                        lkey = _resolve_ident_key(apos, lhs_id)
                        for tsym, cspec, bad_c in _extract_ptr_target_entries(
                            rhs_txt,
                            plain_char_signed=plain_char_signed,
                            typedef_int_specs=typedef_int_specs,
                        ):
                            raw_ptr_edges.setdefault(lkey, []).append((tsym, apos, cspec, bad_c))
                        scalar_assign_stmts.append((apos, lkey, rhs_txt))
                    else:
                        sm = _SCALAR_DECL_ANY_RE.match(masked_text)
                        if (
                            sm
                            and sm.group("rhs") is not None
                            and "*" not in masked_text.split("=", 1)[0]
                            and "[" not in masked_text.split("=", 1)[0]
                        ):
                            svar, srhs = sm.group("name"), sm.group("rhs")
                            if svar not in _C_KEYWORDS:
                                spos = line_off + sm.start()
                                scalar_assign_stmts.append((spos, _resolve_ident_key(spos, svar), srhs))
                for sm_mut in _SCALAR_MUTATE_RE.finditer(masked_text):
                    mv = sm_mut.group(1) or sm_mut.group(2)
                    if mv and mv not in _C_KEYWORDS:
                        mpos = line_off + sm_mut.start()
                        _record_mutated_scalar(_resolve_ident_key(mpos, mv), mpos)
                for amp_off, amp_var in _iter_unary_addr_of_idents(masked_text):
                    apos_amp = line_off + amp_off
                    _record_addr_escaped_scalar(_resolve_ident_key(apos_amp, amp_var), apos_amp)
                # Collect scalar assignments nested inside larger expressions (e.g.
                # `Consume(id = 99);`, `if ((id = get_id()) != 0)`, 4925308243).
                for n_off, n_ident, n_rhs in _iter_nested_scalar_assigns(masked_text):
                    n_pos = line_off + n_off
                    scalar_assign_stmts.append((n_pos, _resolve_ident_key(n_pos, n_ident), n_rhs))

            for em in _LOCAL_ARRAY_ELEM_ASSIGN_RE.finditer(masked_text):
                vname, _idx_expr, rhs = _norm_member_array_path(em.group(1)), em.group(2), em.group(3)
                key, _ = _resolve_local_array(line_off + em.start(), vname)
                target_key = key if key is not None else f"<global>::{vname}"
                cleaned, rhs_casts, rhs_unresolved = _strip_tree_casts_checked(
                    rhs,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                if not rhs_unresolved and _INT_LITERAL_RE.fullmatch(cleaned):
                    elem_assigned_arrays.setdefault(target_key, []).append(
                        _apply_c_int_casts(int(cleaned, 0), rhs_casts)
                    )
                else:
                    elem_nonconst_arrays.add(target_key)

            for mm in _ARRAY_ELEM_MUTATE_RE.finditer(masked_text):
                vname_raw = mm.group(1) or mm.group(2)
                if not vname_raw:
                    continue
                vname = _norm_member_array_path(vname_raw)
                is_addr_take = mm.group(0).lstrip().startswith("&")
                key, _ = _resolve_local_array(line_off + mm.start(), vname)
                if is_addr_take:
                    if key is not None:
                        if key in mutable_local_array_keys:
                            elem_nonconst_arrays.add(key)
                    elif vname not in ident_decl_scopes:
                        escaped_global_idents.add(vname)
                else:
                    target_key = key if key is not None else f"<global>::{vname}"
                    elem_nonconst_arrays.add(target_key)

            # Detect pointer-alias / address escapes of mutable arrays (e.g. `u16 *p = gIds;`,
            # `foo(gIds);`, `gIds + 1`, `&gIds`), ignoring `sizeof(...)`, member accesses, and calls.
            if not masked_text.lstrip().startswith(";;"):
                scan_text = _SIZEOF_CALL_RE.sub(" ", masked_text) if "sizeof" in masked_text else masked_text
                for im in _PLAIN_IDENT_SCAN_RE.finditer(scan_text):
                    ident = im.group(1)
                    if ident in _C_KEYWORDS:
                        continue
                    tail = scan_text[im.end() :].lstrip()
                    if tail.startswith(("[", "(", ":", ".", "->")):
                        continue
                    # Skip type-name tokens in declarations like `u16 *p` or `(u16 *)`.
                    if tail.startswith("*") and _PTR_DECL_TAIL_RE.match(tail):
                        continue
                    key, _ = _resolve_local_array(line_off + im.start(), ident)
                    if key is not None:
                        if key in mutable_local_array_keys:
                            elem_nonconst_arrays.add(key)
                    elif ident not in ident_decl_scopes:
                        escaped_global_idents.add(ident)

            for im_inc in _LOCAL_CHAIN_INCDEC_RE.finditer(masked_text):
                vname = im_inc.group(1) or im_inc.group(2) or im_inc.group(4) or im_inc.group(5)
                chain_str = im_inc.group(3) or im_inc.group(6) or ""
                if not vname or ("." not in chain_str and "->" not in chain_str):
                    continue
                parts = [p for p in re.split(r"\.|->|\[[^\]]*\]", chain_str) if p]
                if not parts:
                    continue
                fname = parts[-1]
                if fname not in MESSAGE_FIELD_NAMES:
                    continue
                candidate_keys = _resolve_local_struct(line_off + im_inc.start(), vname) or [None]
                for init_key in candidate_keys:
                    cur_struct: str | None = init_key
                    for mid_field in parts[:-1]:
                        info = (
                            nested_types.get((cur_struct, mid_field))
                            if cur_struct is not None
                            else None
                        )
                        cur_struct = info[0] if info is not None else None
                    if not _struct_type_accepts_field(
                        cur_struct, fname, valid_map, excluded_map, ordered_map
                    ):
                        continue
                    local_fields.append({
                        "symbol": (
                            f"<local:{caller_fn}@{_resolve_ident_key(line_off + im_inc.start(), vname)[0][0]}:{vname}>"
                            if vname in ident_decl_scopes
                            else vname
                        ),
                        "struct": disp_map.get(cur_struct, cur_struct) if cur_struct is not None else "<local>",
                        "field": fname,
                        "value": -1,
                        "unresolved_mutation": im_inc.group(0).strip(),
                    })

            for cm in _LOCAL_CHAIN_ASSIGN_RE.finditer(masked_text):
                vname = cm.group(1) or cm.group(2)
                chain_str, assign_op, rhs = cm.group(3), cm.group(4), cm.group(5)
                if "." not in chain_str and "->" not in chain_str:
                    continue
                pending_chain_assigns.append(
                    (line_off + cm.start(), vname, chain_str, assign_op, rhs, cm.group(0).strip())
                )

        # Preserve full unmodified pointer RHS expressions so destination buffer aliases
        # retain subscripts and pointer arithmetic (e.g. `char *p = &buf[i];`, `p = buf + 5;`).
        raw_ptr_rhs_edges: dict[tuple[tuple[int, int], str], list[tuple[str, int]]] = {}
        for _pp, _pk, _pr in ptr_decl_init_stmts:
            raw_ptr_rhs_edges.setdefault(_pk, []).append((_pr, _pp))
        for _ap, _ak, _ar in scalar_assign_stmts:
            raw_ptr_rhs_edges.setdefault(_ak, []).append((_ar, _ap))

        # Pass 1c: close scope-keyed pointer-to-table aliases (`p = sIds`, `p = &sIds[0]`,
        # `q = p`, ternary) while preserving element width/signedness (4924688470, 4924688618).
        # Entry: (target_sym, local_key, min_guard_pos, reinterpreted, ptr_elem_spec)
        ptr_aliases: dict[
            tuple[tuple[int, int], str],
            list[tuple[str, str | None, int, bool, tuple[int, bool] | None]],
        ] = {}
        for pkey in raw_ptr_edges:
            p_spec = _resolve_ptr_elem_spec(pkey)
            resolved_targets: list[tuple[str, str | None, int, bool, tuple[int, bool] | None]] = []
            seen_nodes: set[tuple[tuple[int, int], str]] = {pkey}
            work: list[tuple[str, int, tuple[int, bool] | None, bool]] = list(raw_ptr_edges[pkey])
            while work:
                cand_sym, cand_pos, edge_cast, edge_bad = work.pop()
                cand_lkey, cand_min_pos = _resolve_local_array(cand_pos, cand_sym)
                cand_ikey = _resolve_ident_key(cand_pos, cand_sym)
                if cand_lkey is None and cand_ikey in raw_ptr_edges:
                    if cand_ikey in seen_nodes:
                        continue
                    seen_nodes.add(cand_ikey)
                    cand_pspec = _resolve_ptr_elem_spec(cand_ikey)
                    step_bad = edge_bad or (
                        p_spec is not None and cand_pspec is not None and p_spec != cand_pspec
                    ) or (
                        edge_cast is not None and cand_pspec is not None and edge_cast != cand_pspec
                    )
                    for nxt_sym, nxt_pos, nxt_cast, nxt_bad in raw_ptr_edges[cand_ikey]:
                        work.append((nxt_sym, nxt_pos, nxt_cast or edge_cast, step_bad or nxt_bad))
                    continue
                t_spec = _resolve_array_elem_spec(cand_sym, cand_lkey)
                eff_p_spec = p_spec if p_spec is not None else edge_cast
                reinterpreted = bool(edge_bad)
                if t_spec is not None:
                    if eff_p_spec is None or eff_p_spec != t_spec:
                        reinterpreted = True
                    elif edge_cast is not None and edge_cast != t_spec:
                        reinterpreted = True
                elif edge_cast is not None and p_spec is not None and edge_cast != p_spec:
                    reinterpreted = True
                tup = (cand_sym, cand_lkey, cand_min_pos, reinterpreted, eff_p_spec)
                if tup not in resolved_targets:
                    resolved_targets.append(tup)
            if resolved_targets:
                ptr_aliases[pkey] = resolved_targets

        def _expand_table_sym(
            sym: str, pos: int
        ) -> list[tuple[str, str | None, int, bool, bool, tuple[int, bool] | None]]:
            """Return [(target_sym, local_key, min_guard_pos, is_direct, reinterpreted, ptr_elem_spec)]."""
            lkey, min_pos = _resolve_local_array(pos, sym)
            if lkey is not None:
                return [(sym, lkey, min_pos, True, False, None)]
            pkey = _resolve_ident_key(pos, sym)
            if pkey in ptr_aliases:
                out = [(ts, lk, mp, False, reint, psp) for (ts, lk, mp, reint, psp) in ptr_aliases[pkey]]
                out.append((sym, None, 0, True, False, None))
                return out
            return [(sym, None, 0, True, False, None)]

        def _find_unresolved_table_syms(operand_text: str, pos: int) -> list[tuple[str, str | None]]:
            found: list[tuple[str, str | None]] = []
            seen_f: set[tuple[str, str | None]] = set()

            def _add_sym(s: str) -> None:
                for ts, lk, _mp, _is_d, _reint, _psp in _expand_table_sym(s, pos):
                    if (ts, lk) not in seen_f:
                        seen_f.add((ts, lk))
                        found.append((ts, lk))

            bracket_depth = 0
            idx_pos = 0
            n_op = len(operand_text)
            while idx_pos < n_op:
                ch = operand_text[idx_pos]
                if ch == "[":
                    bracket_depth += 1
                    idx_pos += 1
                    continue
                if ch == "]":
                    bracket_depth = max(0, bracket_depth - 1)
                    idx_pos += 1
                    continue
                if bracket_depth == 0 and (ch.isalpha() or ch == "_"):
                    m_sym = _SUBSCRIPT_SYM_RE.match(operand_text, idx_pos)
                    if m_sym:
                        sym = _WHITESPACE_RUN_RE.sub("", m_sym.group(1))
                        sub_pos = m_sym.end() - 1
                        while sub_pos < n_op and operand_text[sub_pos] == "[":
                            bd = 0
                            end_b = None
                            for k in range(sub_pos, n_op):
                                if operand_text[k] == "[":
                                    bd += 1
                                elif operand_text[k] == "]":
                                    bd -= 1
                                    if bd == 0:
                                        end_b = k
                                        break
                            if end_b is None:
                                break
                            sub_pos = end_b + 1
                            while sub_pos < n_op and operand_text[sub_pos].isspace():
                                sub_pos += 1
                            if sub_pos < n_op and operand_text[sub_pos] == ".":
                                m_mem = re.match(
                                    r"^\.\s*([A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*)*)\s*\[",
                                    operand_text[sub_pos:],
                                )
                                if m_mem:
                                    sym = f"{sym}[].{re.sub(r'\\s+', '', m_mem.group(1))}"
                                    sub_pos += m_mem.end() - 1
                                    continue
                        after_sub = operand_text[sub_pos:].lstrip()
                        prev_nonws = operand_text[:idx_pos].rstrip()
                        is_member = prev_nonws.endswith((".", "->")) or after_sub.startswith((".", "->"))
                        if not is_member:
                            _add_sym(sym)
                        idx_pos = sub_pos
                        continue
                idx_pos += 1
            if "*" in operand_text:
                seen_deref: set[str] = set()
                for star_m in re.finditer(r"\*", operand_text):
                    prev_star = operand_text[: star_m.start()].rstrip()
                    if prev_star and prev_star[-1] not in "(,[+-*/%&|^?:=!<>~)":
                        continue
                    if prev_star.endswith(")"):
                        cp = len(prev_star) - 1
                        pd = 0
                        open_p = -1
                        while cp >= 0:
                            if prev_star[cp] == ")":
                                pd += 1
                            elif prev_star[cp] == "(":
                                pd -= 1
                                if pd == 0:
                                    open_p = cp
                                    break
                            cp -= 1
                        if open_p < 0 or not re.fullmatch(
                            r"\(\s*(?:(?:const|volatile|restrict|unsigned|signed|struct|union|enum)\s+)*"
                            r"[A-Za-z_]\w*(?:\s*\*)*\s*\)",
                            prev_star[open_p:],
                        ):
                            continue
                    tail = operand_text[star_m.end() :].lstrip()
                    if tail.startswith("("):
                        pd = 0
                        end_p = len(tail)
                        for k, ch in enumerate(tail):
                            if ch == "(":
                                pd += 1
                            elif ch == ")":
                                pd -= 1
                                if pd == 0:
                                    end_p = k + 1
                                    break
                        deref_span = tail[:end_p]
                    else:
                        m_id = re.match(r"([A-Za-z_]\w*)", tail)
                        deref_span = m_id.group(1) if m_id else ""
                    for id_m in re.finditer(r"\b([A-Za-z_]\w*)\b", deref_span):
                        sym = id_m.group(1)
                        if sym in _C_UNRESOLVED_DEREF_KEYWORDS or sym in seen_deref:
                            continue
                        before_id = deref_span[: id_m.start()].rstrip()
                        after_id = deref_span[id_m.end() :].lstrip()
                        if before_id.endswith((".", "->")) or after_id.startswith((".", "->", "(")):
                            continue
                        seen_deref.add(sym)
                        _add_sym(sym)
            return found

        # Pass 1d: collect scope-keyed AND position-aware finite-table provenance plus
        # literal/unresolved reassignments through scalar temporaries (4927398582).
        # Compute loop intervals (backward gotos and structured loops) so writes after
        # a lookup only reach that lookup if a loop back-edge can carry them around.
        scalar_loop_intervals: list[tuple[int, int]] = []
        _sc_label_pos: dict[str, int] = {}
        for _lm in _LOOP_LABEL_RE.finditer(masked_block):
            _ln = _lm.group(1)
            if _ln != "default" and _ln not in _sc_label_pos:
                _sc_label_pos[_ln] = _lm.start(1)
        for _gm in _LOOP_GOTO_RE.finditer(masked_block):
            _lp = _sc_label_pos.get(_gm.group(1))
            if _lp is not None and _lp < _gm.start():
                scalar_loop_intervals.append((_lp, _gm.end()))
        for _sc_open, _sc_close in scopes:
            _pre = masked_block[max(0, _sc_open - 120) : _sc_open].rstrip()
            if _TRAILING_DO_RE.search(_pre):
                scalar_loop_intervals.append((_sc_open, _sc_close))
            elif _pre.endswith(")"):
                _dp = 0
                _pi = len(_pre) - 1
                while _pi >= 0:
                    if _pre[_pi] == ")":
                        _dp += 1
                    elif _pre[_pi] == "(":
                        _dp -= 1
                        if _dp == 0:
                            if re.search(r"\b(?:while|for)\s*$", _pre[:_pi]):
                                scalar_loop_intervals.append((_sc_open, _sc_close))
                            break
                    _pi -= 1

        def _scalar_is_disjoint_if_else(def_pos: int, use_pos: int) -> bool:
            def_sc = _enclosing_scopes(scopes, def_pos)
            use_sc = _enclosing_scopes(scopes, use_pos)
            for sc in def_sc:
                if sc not in use_sc and sc[1] < use_pos:
                    else_m = _LEADING_ELSE_RE.match(masked_block, sc[1] + 1, use_pos)
                    if else_m:
                        else_end = else_m.end()
                        lb = _LEADING_LBRACE_RE.match(masked_block, else_end)
                        if lb:
                            else_open = lb.end() - 1
                            if any(usc[0] == else_open for usc in use_sc):
                                return True
                        else:
                            semi = masked_block.find(";", else_end)
                            if semi != -1 and use_pos < semi:
                                return True
            return False

        def _scalar_event_dominates(ev_pos: int, target_pos: int) -> bool:
            """Return True iff ev_pos unconditionally executes on every CFG path to target_pos (4927675199)."""
            if ev_pos >= target_pos:
                return False
            ev_sc = _enclosing_scopes(scopes, ev_pos)
            tgt_sc = _enclosing_scopes(scopes, target_pos)
            if len(ev_sc) > len(tgt_sc) or ev_sc != tgt_sc[len(tgt_sc) - len(ev_sc) :]:
                return False
            ev_stmt_start = _full_expr_span_at(ev_pos)[0]
            prefix = masked_block[ev_stmt_start:ev_pos]
            if _DOM_COND_PREFIX_RE.search(prefix):
                return False
            between = masked_block[ev_pos:target_pos]
            if _DOM_LABEL_RE.search(between):
                return False
            if _DOM_CASE_DEFAULT_RE.search(between):
                return False
            if _DOM_CASE_DEFAULT_RE.search(prefix):
                if _DOM_BREAK_EXIT_RE.search(between):
                    return False
            return True

        scalar_all_assign_positions: dict[tuple[tuple[int, int], str], list[int]] = {}
        for _ap_all, _ak_all, _ in scalar_assign_stmts:
            _ap_list = scalar_all_assign_positions.setdefault(_ak_all, [])
            if _ap_all not in _ap_list:
                _ap_list.append(_ap_all)
        # Assignments that contain an unmodified self-referencing arm (e.g. `id = flag ? 1 : id`)
        # preserve incoming provenance rather than killing prior definitions (4928492151).
        scalar_preserve_assign_positions: dict[tuple[tuple[int, int], str], set[int]] = {}

        def _scalar_def_reaches(
            def_pos: int,
            use_pos: int,
            vkey: tuple[tuple[int, int], str] | None = None,
        ) -> bool:
            """Return True iff a write at def_pos reaches use_pos without being dominantly overwritten (4927398582, 4927675199, 4928492151)."""
            kills = scalar_all_assign_positions.get(vkey, ()) if vkey is not None else ()
            preserved = scalar_preserve_assign_positions.get(vkey, ()) if vkey is not None else ()
            def_stmt = _full_expr_span_at(def_pos)
            use_stmt = _full_expr_span_at(use_pos)
            if def_stmt == use_stmt:
                if def_pos != use_pos and not _scalar_is_disjoint_if_else(def_pos, use_pos):
                    return True
            elif def_stmt[1] <= use_stmt[0] and not _scalar_is_disjoint_if_else(def_pos, use_pos):
                killed_forward = False
                for k_pos in kills:
                    if k_pos in preserved:
                        continue
                    k_stmt = _full_expr_span_at(k_pos)
                    if (
                        def_stmt[1] <= k_stmt[0]
                        and k_stmt[1] <= use_stmt[0]
                        and _scalar_event_dominates(k_pos, use_pos)
                    ):
                        # Forward path is killed unless a loop carries def_pos around k_pos back to use_pos.
                        if all(
                            ls <= k_pos < use_pos
                            for ls, le in scalar_loop_intervals
                            if ls <= def_pos <= le and ls <= use_pos <= le
                        ):
                            killed_forward = True
                            break
                if not killed_forward:
                    return True
            for l_start, l_end in scalar_loop_intervals:
                if l_start <= use_pos <= l_end and l_start <= def_pos <= l_end:
                    # Back-edge carries def_pos to use_pos unless an unconditional overwrite executes
                    # between loop header and use_pos on every iteration.
                    killed_back = any(
                        k_pos not in preserved
                        and l_start <= k_pos
                        and k_pos != def_pos
                        and _full_expr_span_at(k_pos)[1] <= use_stmt[0]
                        and _scalar_event_dominates(k_pos, use_pos)
                        for k_pos in kills
                    )
                    if not killed_back:
                        return True
            return False

        # Origin tuple: (sym, local_key, offset_delta, base_casts, outer_casts, guards_tuple, unresolved_expr, ptr_elem_spec)
        def _local_owner_id(vname: str, at_pos: int) -> str:
            """Return function- and declaration-scope-qualified owner key for local struct variables (4930248396)."""
            d_sc = _resolve_ident_key(at_pos, vname)[0]
            return f"{caller_fn}@{d_sc[0]}:{vname}"

        def _local_owner_sym(vname: str, at_pos: int) -> str:
            if vname in ident_decl_scopes:
                return f"<local:{_local_owner_id(vname, at_pos)}>"
            return vname

        scalar_table_events: dict[
            tuple[tuple[int, int], str],
            list[tuple[int, tuple[str, str | None, int, list[list[Any]], list[list[Any]], tuple[int, ...], str | None, tuple[int, bool] | None]]],
        ] = {}
        scalar_const_events: dict[tuple[tuple[int, int], str], list[tuple[int, int]]] = {}
        scalar_msg_field_events: dict[
            tuple[tuple[int, int], str],
            list[tuple[int, tuple[str, str | None, str | None, tuple[tuple[int, bool], ...]]]],
        ] = {}
        scalar_global_events: dict[
            tuple[tuple[int, int], str],
            list[tuple[int, tuple[str, int, list[list[Any]], list[list[Any]], bool, str]]],
        ] = {}
        scalar_unresolved_positions: dict[tuple[tuple[int, int], str], list[int]] = {}
        scalar_tainted_const_positions: dict[tuple[tuple[int, int], str], list[int]] = {}
        scalar_copy_edges: list[
            tuple[
                tuple[tuple[int, int], str],
                tuple[tuple[int, int], str],
                int,
                list[list[Any]],
                list[list[Any]],
                bool,
                str,
                int,
            ]
        ] = []
        scalar_unres_refs: list[tuple[tuple[tuple[int, int], str], tuple[tuple[int, int], str], int]] = []

        def _add_scalar_unresolved(dkey: tuple[tuple[int, int], str], pos: int) -> bool:
            pts = scalar_unresolved_positions.setdefault(dkey, [])
            if pos not in pts:
                pts.append(pos)
                return True
            return False

        def _add_scalar_tainted(dkey: tuple[tuple[int, int], str], pos: int) -> bool:
            pts = scalar_tainted_const_positions.setdefault(dkey, [])
            if pos not in pts:
                pts.append(pos)
                return True
            return False

        def _collect_scalar_rhs(
            dest_key: tuple[tuple[int, int], str],
            raw_rhs: str,
            assign_pos: int,
            outer_casts: Sequence[Sequence[Any]] = (),
            outer_unres: bool = False,
        ) -> None:
            op, local_casts, local_unres = _strip_tree_casts_checked(
                raw_rhs,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            all_casts = list(outer_casts) + local_casts
            any_unres = outer_unres or local_unres
            ternary = _split_top_level_ternary(op)
            if ternary is not None:
                _collect_scalar_rhs(dest_key, ternary[0], assign_pos, all_casts, any_unres)
                _collect_scalar_rhs(dest_key, ternary[1], assign_pos, all_casts, any_unres)
                return
            if _INT_LITERAL_RE.fullmatch(op):
                if any_unres:
                    _add_scalar_unresolved(dest_key, assign_pos)
                    return
                cval = _apply_c_int_casts(int(op, 0), all_casts)
                cbucket = scalar_const_events.setdefault(dest_key, [])
                if (assign_pos, cval) not in cbucket:
                    cbucket.append((assign_pos, cval))
                return
            arr_parsed = _parse_full_array_operand(
                op,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if arr_parsed is not None:
                sym, offset_delta, norm_index, base_casts, base_unres = arr_parsed
                eff_outer = list(all_casts)
                if (
                    eff_outer
                    and base_casts
                    and offset_delta != 0
                    and base_casts[0][0] < 32
                    and base_casts[0][1] is False
                ):
                    eff_outer.append(base_casts[0])
                assign_enc = _enclosing_scopes(scopes, assign_pos)
                for t_sym, t_lkey, t_min_pos, is_direct, reint, p_spec in _expand_table_sym(sym, assign_pos):
                    guards = (
                        tuple(
                            _dominating_excluded_sentinels(
                                masked_block,
                                assign_pos,
                                t_sym,
                                norm_index,
                                min_guard_pos=t_min_pos,
                                enclosing_call_scopes=assign_enc,
                                ident_decl_scopes=ident_decl_scopes,
                            )
                        )
                        if is_direct and norm_index != "*"
                        else ()
                    )
                    if reint:
                        unres_str: str | None = f"reinterpreted pointer alias {sym} -> {t_sym}"
                    elif any_unres or base_unres:
                        unres_str = raw_rhs.strip()
                    else:
                        unres_str = None
                    entry = (t_sym, t_lkey, offset_delta, list(base_casts), list(eff_outer), guards, unres_str, p_spec)
                    bucket = scalar_table_events.setdefault(dest_key, [])
                    if (assign_pos, entry) not in bucket:
                        bucket.append((assign_pos, entry))
                return
            # Check for scalar-to-scalar copy (`id2 = (u16)id1 + 1`).
            split = _split_top_level_additive_offset(op)
            base_expr, s_delta = split if split is not None else (op, 0)
            s_ident, s_base_casts, s_base_unres = _strip_tree_casts_checked(
                base_expr,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if re.fullmatch(r"[A-Za-z_]\w*", s_ident) and s_ident not in _C_KEYWORDS:
                src_key = _resolve_ident_key(assign_pos, s_ident)
                if src_key == dest_key:
                    if s_delta != 0 or any_unres or s_base_unres or all_casts or s_base_casts:
                        _record_mutated_scalar(dest_key, assign_pos)
                    else:
                        scalar_preserve_assign_positions.setdefault(dest_key, set()).add(assign_pos)
                    return
                eff_outer = list(all_casts)
                if (
                    eff_outer
                    and s_base_casts
                    and s_delta != 0
                    and s_base_casts[0][0] < 32
                    and s_base_casts[0][1] is False
                ):
                    eff_outer.append(s_base_casts[0])
                if s_ident not in ident_decl_scopes:
                    # Preserve cross-unit/file-scope scalar global provenance through local copies (4930248293)
                    # while keeping the copy edge so runtime parameter reassignments (`id = dyn;`) still fail closed.
                    sg_rec = (
                        s_ident,
                        s_delta,
                        list(s_base_casts),
                        eff_outer,
                        bool(any_unres or s_base_unres),
                        raw_rhs.strip(),
                    )
                    sgb = scalar_global_events.setdefault(dest_key, [])
                    if (assign_pos, sg_rec) not in sgb:
                        sgb.append((assign_pos, sg_rec))
                scalar_copy_edges.append(
                    (dest_key, src_key, s_delta, list(s_base_casts), eff_outer, any_unres or s_base_unres, raw_rhs.strip(), assign_pos)
                )
                return
            # Unresolved expression over a table/pointer-alias assigned to scalar (`id = sIds[i] * 2`),
            # skipping a shop wrapper's own offset table (validated at every caller via WRAPPER_OFFSET_CALLS).
            own_shop_offset_tbl = (
                WRAPPER_OFFSET_CALLS[caller_fn][1]
                if caller_fn in WRAPPER_OFFSET_CALLS
                else None
            )
            unres_tbls = _find_unresolved_table_syms(op, assign_pos)
            for t_sym, t_lkey in unres_tbls:
                if t_sym == own_shop_offset_tbl:
                    continue
                entry = (t_sym, t_lkey, 0, [], [], (), op, None)
                bucket = scalar_table_events.setdefault(dest_key, [])
                if (assign_pos, entry) not in bucket:
                    bucket.append((assign_pos, entry))
            if any(ch in op.replace("->", " ") for ch in "+-*/%&|^<>~!="):
                for id_m in re.finditer(r"\b([A-Za-z_]\w*)\b", op):
                    src_id = id_m.group(1)
                    if src_id not in _C_KEYWORDS:
                        scalar_unres_refs.append((dest_key, _resolve_ident_key(assign_pos, src_id), assign_pos))
            # Clean retained message-field reads (e.g. `goalTextId = GetROMChapterStruct(...)->goalWindowTextId`
            # in src/player_interface.c) draw from struct tables already exhaustively validated
            # via retained_fields; record owning type/object and field so downstream arithmetic
            # (`goalTextId + 1`) and shop wrappers validate only reaching values (4928492302, 4929057540).
            if not any_unres and _is_clean_message_field_access(op):
                m_mf = re.search(r"(?:\.|->)\s*([A-Za-z_]\w*)\s*$", op.strip())
                if m_mf is not None:
                    mf_fname = m_mf.group(1)
                    mf_base_m = re.match(r"^\s*(?:&\s*|\*\s*)*([A-Za-z_]\w*)\b", op.strip())
                    mf_owner_sym: str | None = None
                    mf_struct_hint: str | None = None
                    if mf_base_m is not None:
                        bv = mf_base_m.group(1)
                        ls_keys = _resolve_local_struct(assign_pos, bv)
                        if ls_keys:
                            mf_struct_hint = disp_map.get(ls_keys[0], ls_keys[0])
                        if "->" not in op:
                            mf_owner_sym = _local_owner_sym(bv, assign_pos)
                    mfb = scalar_msg_field_events.setdefault(dest_key, [])
                    mf_casts = tuple((int(c[0]), bool(c[1])) for c in all_casts)
                    mf_rec = (mf_fname, mf_owner_sym, mf_struct_hint, mf_casts)
                    if (assign_pos, mf_rec) not in mfb:
                        mfb.append((assign_pos, mf_rec))
                return
            # Arithmetic on retained message fields assigned to a scalar (`id = row.msgId + 1`)
            # must taint the scalar so downstream calls fail closed (4928492302).
            op_arith_check = re.sub(
                r"^\s*(?:(?:\(\s*[A-Za-z_][\w\s\*]*\)\s*)|(?:[&*](?!=)\s*))+",
                " ",
                op.replace("->", "  "),
            )
            if any(ch in op_arith_check for ch in "+-*/%&|^<>~!="):
                if any(
                    fm.group(1) in MESSAGE_FIELD_NAMES
                    for fm in re.finditer(r"(?:\.|->)\s*([A-Za-z_]\w*)", op)
                ):
                    _add_scalar_tainted(dest_key, assign_pos)
            # Any other non-literal, non-table assignment (`id = runtime_val;`, `id = foo();`)
            # invalidates treating a table-backed scalar as exclusively its prior table at downstream uses (4924688499, 4927398582).
            if not (own_shop_offset_tbl and any(ts == own_shop_offset_tbl for ts, _ in unres_tbls)):
                _add_scalar_unresolved(dest_key, assign_pos)

        for assign_pos, lhs_key, rhs_txt in scalar_assign_stmts:
            _collect_scalar_rhs(lhs_key, rhs_txt, assign_pos)

        # Flow-sensitive fixed-point propagation of scalar-to-scalar table, literal, and
        # mutation/unresolved provenance along reaching copy edges (4924688538, 4927398582).
        _MAX_SCALAR_ORIGINS = 128
        max_fp_iters = max(64, len(scalar_copy_edges) * 2 + 4)
        fp_converged = False
        for _ in range(max_fp_iters):
            progressed = False
            for dest_key, src_key, s_delta, s_base_casts, s_outer_casts, s_unres, raw_s, assign_pos in scalar_copy_edges:
                src_tbl_events = [
                    orig for (sp, orig) in scalar_table_events.get(src_key, ())
                    if _scalar_def_reaches(sp, assign_pos, src_key)
                ]
                if src_tbl_events:
                    assign_enc = _enclosing_scopes(scopes, assign_pos)
                    src_guards = tuple(
                        _dominating_scalar_excluded_sentinels(
                            masked_block,
                            assign_pos,
                            src_key[1],
                            min_guard_pos=src_key[0][0],
                            enclosing_call_scopes=assign_enc,
                            ident_decl_scopes=ident_decl_scopes,
                        )
                    )
                    bucket = scalar_table_events.setdefault(dest_key, [])
                    for t_sym, t_lkey, o_delta, o_base, o_outer, o_guards, o_unres, o_psp in src_tbl_events:
                        can_guard_raw = (o_delta == 0 and not o_base and not o_outer)
                        merged_guards = (
                            tuple(sorted(set(o_guards) | set(src_guards)))
                            if can_guard_raw
                            else o_guards
                        )
                        if o_unres or s_unres:
                            new_entry = (t_sym, t_lkey, 0, [], [], merged_guards, o_unres or raw_s, o_psp)
                        elif o_delta == 0:
                            new_entry = (
                                t_sym,
                                t_lkey,
                                s_delta,
                                list(s_base_casts) + list(o_outer) + list(o_base),
                                list(s_outer_casts),
                                merged_guards,
                                None,
                                o_psp,
                            )
                        elif s_delta == 0:
                            new_entry = (
                                t_sym,
                                t_lkey,
                                o_delta,
                                list(o_base),
                                list(s_outer_casts) + list(s_base_casts) + list(o_outer),
                                merged_guards,
                                None,
                                o_psp,
                            )
                        elif not o_outer and not s_base_casts:
                            new_entry = (
                                t_sym,
                                t_lkey,
                                o_delta + s_delta,
                                list(o_base),
                                list(s_outer_casts),
                                merged_guards,
                                None,
                                o_psp,
                            )
                        else:
                            new_entry = (t_sym, t_lkey, 0, [], [], merged_guards, raw_s, o_psp)
                        if (assign_pos, new_entry) not in bucket:
                            if len(bucket) >= _MAX_SCALAR_ORIGINS:
                                if _add_scalar_unresolved(dest_key, assign_pos):
                                    progressed = True
                            else:
                                bucket.append((assign_pos, new_entry))
                                progressed = True
                src_const_vals = [
                    cv for (sp, cv) in scalar_const_events.get(src_key, ())
                    if _scalar_def_reaches(sp, assign_pos, src_key)
                ]
                if src_const_vals:
                    assign_enc = _enclosing_scopes(scopes, assign_pos)
                    src_c_guards = set(
                        _dominating_scalar_excluded_sentinels(
                            masked_block,
                            assign_pos,
                            src_key[1],
                            min_guard_pos=src_key[0][0],
                            enclosing_call_scopes=assign_enc,
                            ident_decl_scopes=ident_decl_scopes,
                        )
                    )
                    cbucket = scalar_const_events.setdefault(dest_key, [])
                    for cv in src_const_vals:
                        if cv in src_c_guards:
                            continue
                        if s_unres:
                            if _add_scalar_unresolved(dest_key, assign_pos):
                                progressed = True
                        else:
                            eff_cv = _apply_c_int_casts(
                                _apply_c_int_casts(cv, s_base_casts) + s_delta, s_outer_casts
                            )
                            if (assign_pos, eff_cv) not in cbucket:
                                if len(cbucket) >= _MAX_SCALAR_ORIGINS:
                                    if _add_scalar_unresolved(dest_key, assign_pos):
                                        progressed = True
                                else:
                                    cbucket.append((assign_pos, eff_cv))
                                    progressed = True
                src_mfields = [
                    mf for (sp, mf) in scalar_msg_field_events.get(src_key, ())
                    if _scalar_def_reaches(sp, assign_pos, src_key)
                ]
                if src_mfields:
                    if s_delta != 0 or s_unres:
                        if _add_scalar_tainted(dest_key, assign_pos):
                            progressed = True
                    else:
                        mfb = scalar_msg_field_events.setdefault(dest_key, [])
                        extra_c = tuple(
                            (int(c[0]), bool(c[1]))
                            for c in (list(s_outer_casts) + list(s_base_casts))
                        )
                        for mf_fn, mf_ow, mf_st, mf_cs in src_mfields:
                            composed = (mf_fn, mf_ow, mf_st, extra_c + mf_cs)
                            if (assign_pos, composed) not in mfb:
                                mfb.append((assign_pos, composed))
                                progressed = True
                src_sglobals = [
                    sg for (sp, sg) in scalar_global_events.get(src_key, ())
                    if _scalar_def_reaches(sp, assign_pos, src_key)
                ]
                if src_sglobals:
                    sgb = scalar_global_events.setdefault(dest_key, [])
                    for sg_sym, sg_delta, sg_bc, sg_oc, sg_unres, sg_raw in src_sglobals:
                        if sg_unres or s_unres:
                            c_sg = (sg_sym, 0, [], [], True, raw_s)
                        elif s_delta == 0:
                            c_sg = (
                                sg_sym,
                                sg_delta,
                                list(sg_bc),
                                list(s_outer_casts) + list(s_base_casts) + list(sg_oc),
                                False,
                                sg_raw,
                            )
                        elif not sg_oc and not s_base_casts:
                            c_sg = (
                                sg_sym,
                                sg_delta + s_delta,
                                list(sg_bc),
                                list(s_outer_casts),
                                False,
                                sg_raw,
                            )
                        else:
                            c_sg = (sg_sym, 0, [], [], True, raw_s)
                        if (assign_pos, c_sg) not in sgb:
                            sgb.append((assign_pos, c_sg))
                            progressed = True
                if any(_scalar_def_reaches(mp, assign_pos, src_key) for mp in mutated_scalar_positions.get(src_key, ())) or any(
                    _scalar_def_reaches(ep, assign_pos, None)
                    for ep in addr_escaped_scalar_positions.get(src_key, ())
                ):
                    if assign_pos not in mutated_scalar_positions.get(dest_key, ()):
                        _record_mutated_scalar(dest_key, assign_pos)
                        progressed = True
                if any(_scalar_def_reaches(up, assign_pos, src_key) for up in scalar_unresolved_positions.get(src_key, ())):
                    if _add_scalar_unresolved(dest_key, assign_pos):
                        progressed = True
                if any(_scalar_def_reaches(tp, assign_pos, src_key) for tp in scalar_tainted_const_positions.get(src_key, ())):
                    if _add_scalar_tainted(dest_key, assign_pos):
                        progressed = True
            for dest_key, src_key, u_pos in scalar_unres_refs:
                src_tbl_u = [
                    orig for (sp, orig) in scalar_table_events.get(src_key, ())
                    if _scalar_def_reaches(sp, u_pos)
                ]
                if src_tbl_u:
                    bucket = scalar_table_events.setdefault(dest_key, [])
                    for t_sym, t_lkey, *_ in src_tbl_u:
                        new_entry = (t_sym, t_lkey, 0, [], [], (), f"arithmetic over {src_key[1]}", None)
                        if (u_pos, new_entry) not in bucket:
                            bucket.append((u_pos, new_entry))
                            progressed = True
                # Also propagate cross-unit scalar global origins through non-additive expressions (4931424494).
                src_sg_u = [
                    sg for (sp, sg) in scalar_global_events.get(src_key, ())
                    if _scalar_def_reaches(sp, u_pos)
                ]
                if src_sg_u:
                    sg_ub = scalar_global_events.setdefault(dest_key, [])
                    for sg_sym, *_ in src_sg_u:
                        bad_sg = (sg_sym, 0, [], [], True, f"arithmetic over {src_key[1]}")
                        if (u_pos, bad_sg) not in sg_ub:
                            sg_ub.append((u_pos, bad_sg))
                            progressed = True
                elif src_key[1] not in ident_decl_scopes:
                    sg_ub = scalar_global_events.setdefault(dest_key, [])
                    bad_sg = (src_key[1], 0, [], [], True, f"arithmetic over {src_key[1]}")
                    if (u_pos, bad_sg) not in sg_ub:
                        sg_ub.append((u_pos, bad_sg))
                        progressed = True
                if (
                    any(_scalar_def_reaches(sp, u_pos) for sp, _ in scalar_const_events.get(src_key, ()))
                    or any(_scalar_def_reaches(tp, u_pos) for tp in scalar_tainted_const_positions.get(src_key, ()))
                ):
                    changed_t = _add_scalar_tainted(dest_key, u_pos)
                    changed_u = _add_scalar_unresolved(dest_key, u_pos)
                    if changed_t or changed_u:
                        progressed = True
                elif (
                    any(_scalar_def_reaches(mp, u_pos) for mp in mutated_scalar_positions.get(src_key, ()))
                    or any(_scalar_def_reaches(up, u_pos) for up in scalar_unresolved_positions.get(src_key, ()))
                ):
                    if _add_scalar_unresolved(dest_key, u_pos):
                        progressed = True
            if not progressed:
                fp_converged = True
                break
        if not fp_converged:
            for dest_key, *_, assign_pos in scalar_copy_edges:
                _add_scalar_unresolved(dest_key, assign_pos)

        # If a table-backed or literal-backed scalar is reassigned from an untracked
        # scalar/parameter (`int id = sIds[i]; id = dyn;`), record that reassignment at
        # assign_pos (flow-sensitively, so earlier uses are not rejected, 4927398582)
        # and propagate to downstream copies (4925050908).
        for dest_key, src_key, *_, assign_pos in scalar_copy_edges:
            src_has_reaching_finite = (
                any(_scalar_def_reaches(sp, assign_pos) for sp, _ in scalar_table_events.get(src_key, ()))
                or any(_scalar_def_reaches(sp, assign_pos) for sp, _ in scalar_const_events.get(src_key, ()))
            )
            if not src_has_reaching_finite and (
                dest_key in scalar_table_events or dest_key in scalar_const_events
            ):
                _add_scalar_unresolved(dest_key, assign_pos)
        for _ in range(max_fp_iters):
            taint_progressed = False
            for dest_key, src_key, *_, assign_pos in scalar_copy_edges:
                if any(_scalar_def_reaches(mp, assign_pos) for mp in mutated_scalar_positions.get(src_key, ())):
                    if assign_pos not in mutated_scalar_positions.get(dest_key, ()):
                        _record_mutated_scalar(dest_key, assign_pos)
                        taint_progressed = True
                if any(_scalar_def_reaches(up, assign_pos) for up in scalar_unresolved_positions.get(src_key, ())):
                    if _add_scalar_unresolved(dest_key, assign_pos):
                        taint_progressed = True
                if any(_scalar_def_reaches(tp, assign_pos) for tp in scalar_tainted_const_positions.get(src_key, ())):
                    if _add_scalar_tainted(dest_key, assign_pos):
                        taint_progressed = True
            if not taint_progressed:
                break

        def _reaching_scalar_state(
            vkey: tuple[tuple[int, int], str], use_pos: int
        ) -> tuple[
            list[tuple[str, str | None, int, list[list[Any]], list[list[Any]], tuple[int, ...], str | None, tuple[int, bool] | None]],
            list[int],
            bool,
            bool,
            bool,
        ]:
            """Return (table_origins, const_vals, is_mutated, is_unresolved, is_tainted) reaching use_pos."""
            tbls: list[tuple[str, str | None, int, list[list[Any]], list[list[Any]], tuple[int, ...], str | None, tuple[int, bool] | None]] = []
            for p, orig in scalar_table_events.get(vkey, ()):
                if _scalar_def_reaches(p, use_pos, vkey) and orig not in tbls:
                    tbls.append(orig)
            consts: list[int] = []
            for p, cv in scalar_const_events.get(vkey, ()):
                if _scalar_def_reaches(p, use_pos, vkey) and cv not in consts:
                    consts.append(cv)
            is_mut = any(
                _scalar_def_reaches(p, use_pos, vkey) for p in mutated_scalar_positions.get(vkey, ())
            ) or any(
                _scalar_def_reaches(p, use_pos, None)
                for p in addr_escaped_scalar_positions.get(vkey, ())
            )
            is_unres = any(_scalar_def_reaches(p, use_pos, vkey) for p in scalar_unresolved_positions.get(vkey, ()))
            is_taint = any(_scalar_def_reaches(p, use_pos, vkey) for p in scalar_tainted_const_positions.get(vkey, ()))
            if tbls and is_mut:
                for t_sym, t_lkey, *_ in list(tbls):
                    ex = (t_sym, t_lkey, 0, [], [], (), f"mutated scalar {vkey[1]}", None)
                    if ex not in tbls:
                        tbls.append(ex)
            if tbls and is_unres:
                for t_sym, t_lkey, *_ in list(tbls):
                    ex = (t_sym, t_lkey, 0, [], [], (), f"reassigned scalar {vkey[1]}", None)
                    if ex not in tbls:
                        tbls.append(ex)
            return tbls, consts, is_mut, is_unres, is_taint

        def _combine_scalar_origin_with_use(
            origin: tuple[str, str | None, int, list[list[Any]], list[list[Any]], tuple[int, ...], str | None, tuple[int, bool] | None],
            use_delta: int,
            use_base_casts: Sequence[Sequence[Any]],
            use_outer_casts: Sequence[Sequence[Any]],
            use_unres: bool,
            raw_use: str,
            extra_guards: Sequence[int],
        ) -> tuple[str, str | None, int, list[list[Any]], list[list[Any]], list[int], str | None, tuple[int, bool] | None]:
            t_sym, t_lkey, o_delta, o_base, o_outer, o_guards, o_unres, o_psp = origin
            can_guard_raw = (o_delta == 0 and not o_base and not o_outer)
            guards = sorted(set(o_guards) | set(extra_guards)) if can_guard_raw else sorted(o_guards)
            if o_unres or use_unres:
                return t_sym, t_lkey, 0, [], [], guards, o_unres or raw_use, o_psp
            if o_delta == 0:
                return (
                    t_sym,
                    t_lkey,
                    use_delta,
                    [list(c) for c in use_base_casts] + list(o_outer) + list(o_base),
                    [list(c) for c in use_outer_casts],
                    guards,
                    None,
                    o_psp,
                )
            if use_delta == 0:
                return (
                    t_sym,
                    t_lkey,
                    o_delta,
                    list(o_base),
                    [list(c) for c in use_outer_casts] + [list(c) for c in use_base_casts] + list(o_outer),
                    guards,
                    None,
                    o_psp,
                )
            if not o_outer and not use_base_casts:
                return (
                    t_sym,
                    t_lkey,
                    o_delta + use_delta,
                    list(o_base),
                    [list(c) for c in use_outer_casts],
                    guards,
                    None,
                    o_psp,
                )
            return t_sym, t_lkey, 0, [], [], guards, raw_use, o_psp

        def _record_field_value_expr(
            field_symbol: str,
            struct_label: str,
            fname: str,
            raw_expr: str,
            pos: int,
            *,
            strict_unresolved: bool,
            unresolved_label: str | None = None,
            outer_casts: Sequence[Sequence[Any]] = (),
            outer_unres: bool = False,
            array_index: int | str | None = None,
            array_path: str | None = None,
        ) -> None:
            lf_start = len(local_fields)
            ft_start = len(field_table_refs)
            try:
                _record_field_value_expr_impl(
                    field_symbol,
                    struct_label,
                    fname,
                    raw_expr,
                    pos,
                    strict_unresolved=strict_unresolved,
                    unresolved_label=unresolved_label,
                    outer_casts=outer_casts,
                    outer_unres=outer_unres,
                )
            finally:
                if (
                    struct_label == "ChoiceEntryInfo"
                    and fname == "msgid"
                    and array_index is not None
                ):
                    eff_path = array_path if array_path is not None else ""
                    for rec in local_fields[lf_start:]:
                        if rec.get("struct") == "ChoiceEntryInfo" and rec.get("field") == "msgid":
                            rec.setdefault("array_index", array_index)
                            rec.setdefault("array_path", eff_path)
                    for fref in field_table_refs[ft_start:]:
                        if fref.get("struct") == "ChoiceEntryInfo" and fref.get("field") == "msgid":
                            fref.setdefault("array_index", array_index)
                            fref.setdefault("array_path", eff_path)

        def _record_field_value_expr_impl(
            field_symbol: str,
            struct_label: str,
            fname: str,
            raw_expr: str,
            pos: int,
            *,
            strict_unresolved: bool,
            unresolved_label: str | None = None,
            outer_casts: Sequence[Sequence[Any]] = (),
            outer_unres: bool = False,
        ) -> None:
            operand, local_casts, local_unres = _strip_tree_casts_checked(
                raw_expr,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            all_casts = list(outer_casts) + local_casts
            any_unres = outer_unres or local_unres
            ternary = _split_top_level_ternary(operand)
            if ternary is not None:
                _record_field_value_expr(
                    field_symbol, struct_label, fname, ternary[0], pos,
                    strict_unresolved=strict_unresolved, unresolved_label=unresolved_label,
                    outer_casts=all_casts, outer_unres=any_unres,
                )
                _record_field_value_expr(
                    field_symbol, struct_label, fname, ternary[1], pos,
                    strict_unresolved=strict_unresolved, unresolved_label=unresolved_label,
                    outer_casts=all_casts, outer_unres=any_unres,
                )
                return
            assign_expr = _split_top_level_assignment(operand)
            if assign_expr is not None:
                _a_lhs, a_op, a_rhs = assign_expr
                if a_op == "=":
                    _record_field_value_expr(
                        field_symbol, struct_label, fname, a_rhs, pos,
                        strict_unresolved=strict_unresolved, unresolved_label=unresolved_label,
                        outer_casts=all_casts, outer_unres=any_unres,
                    )
                else:
                    local_fields.append({
                        "symbol": field_symbol,
                        "struct": struct_label,
                        "field": fname,
                        "value": -1,
                        "unresolved_mutation": unresolved_label or raw_expr.strip(),
                    })
                return
            if _INT_LITERAL_RE.fullmatch(operand):
                if any_unres:
                    local_fields.append({
                        "symbol": field_symbol,
                        "struct": struct_label,
                        "field": fname,
                        "value": -1,
                        "unresolved_mutation": unresolved_label or raw_expr.strip(),
                    })
                    return
                local_fields.append({
                    "symbol": field_symbol,
                    "struct": struct_label,
                    "field": fname,
                    "value": _apply_c_int_casts(int(operand, 0), all_casts),
                })
                return
            pos_enc = _enclosing_scopes(scopes, pos)
            arr_parsed = _parse_full_array_operand(
                operand,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if arr_parsed is not None:
                sym, offset_delta, norm_index, base_casts, base_unres = arr_parsed
                eff_outer = list(all_casts)
                if (
                    eff_outer
                    and base_casts
                    and offset_delta != 0
                    and base_casts[0][0] < 32
                    and base_casts[0][1] is False
                ):
                    eff_outer.append(base_casts[0])
                for t_sym, t_lkey, t_min_pos, is_direct, reint, p_spec in _expand_table_sym(sym, pos):
                    if reint or any_unres or base_unres:
                        field_table_refs.append({
                            "caller": caller_fn,
                            "field_symbol": field_symbol,
                            "struct": struct_label,
                            "field": fname,
                            "symbol": t_sym,
                            "local_key": t_lkey,
                            "offset_delta": offset_delta,
                            "unresolved_expr": (
                                f"reinterpreted pointer alias {sym} -> {t_sym}"
                                if reint
                                else raw_expr.strip()
                            ),
                        })
                        continue
                    sentinels = (
                        _dominating_excluded_sentinels(
                            masked_block,
                            pos,
                            t_sym,
                            norm_index,
                            min_guard_pos=t_min_pos,
                            enclosing_call_scopes=pos_enc,
                            ident_decl_scopes=ident_decl_scopes,
                        )
                        if is_direct and norm_index != "*"
                        else []
                    )
                    fref: dict[str, Any] = {
                        "caller": caller_fn,
                        "field_symbol": field_symbol,
                        "struct": struct_label,
                        "field": fname,
                        "symbol": t_sym,
                        "local_key": t_lkey,
                        "offset_delta": offset_delta,
                    }
                    if p_spec is not None and not is_direct:
                        fref["ptr_elem_spec"] = [p_spec[0], p_spec[1]]
                    if base_casts:
                        fref["base_casts"] = base_casts
                    if eff_outer:
                        fref["casts"] = eff_outer
                    if sentinels:
                        fref["guarded_sentinels"] = sentinels
                    field_table_refs.append(fref)
                return
            # Scalar temporary with finite-table provenance (`proc->mid = id`).
            split = _split_top_level_additive_offset(operand)
            base_expr, use_delta = split if split is not None else (operand, 0)
            s_ident, s_base_casts, s_base_unres = _strip_tree_casts_checked(
                base_expr,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            s_vkey = _resolve_ident_key(pos, s_ident) if re.fullmatch(r"[A-Za-z_]\w*", s_ident) else None
            if s_vkey is not None:
                r_tbls, r_consts, r_mut, r_unres, r_taint = _reaching_scalar_state(s_vkey, pos)
            else:
                r_tbls, r_consts, r_mut, r_unres, r_taint = ([], [], False, False, False)
            if s_vkey is not None and (
                r_tbls
                or r_consts
                or r_taint
                or (
                    (r_mut or r_unres)
                    and (s_vkey in scalar_table_events or s_vkey in scalar_const_events)
                )
            ):
                eff_outer = list(all_casts)
                if (
                    eff_outer
                    and s_base_casts
                    and use_delta != 0
                    and s_base_casts[0][0] < 32
                    and s_base_casts[0][1] is False
                ):
                    eff_outer.append(s_base_casts[0])
                sc_guards = _dominating_scalar_excluded_sentinels(
                    masked_block,
                    pos,
                    s_ident,
                    min_guard_pos=s_vkey[0][0],
                    enclosing_call_scopes=pos_enc,
                    ident_decl_scopes=ident_decl_scopes,
                )
                for origin in r_tbls:
                    t_sym, t_lkey, c_delta, c_base, c_outer, c_guards, c_unres, c_psp = _combine_scalar_origin_with_use(
                        origin, use_delta, s_base_casts, eff_outer, any_unres or s_base_unres, raw_expr.strip(), sc_guards
                    )
                    fref = {
                        "caller": caller_fn,
                        "field_symbol": field_symbol,
                        "struct": struct_label,
                        "field": fname,
                        "symbol": t_sym,
                        "local_key": t_lkey,
                        "offset_delta": c_delta,
                    }
                    if c_psp is not None:
                        fref["ptr_elem_spec"] = [c_psp[0], c_psp[1]]
                    if c_unres:
                        fref["unresolved_expr"] = c_unres
                    else:
                        if c_base:
                            fref["base_casts"] = c_base
                        if c_outer:
                            fref["casts"] = c_outer
                        if c_guards:
                            fref["guarded_sentinels"] = c_guards
                    field_table_refs.append(fref)
                # Validate literal-backed scalars both standalone and alongside table provenance (4924688499, 4924891033, 4925050908, 4927398582).
                if not r_tbls and (r_mut or r_unres or r_taint):
                    local_fields.append({
                        "symbol": field_symbol,
                        "struct": struct_label,
                        "field": fname,
                        "value": -1,
                        "unresolved_mutation": unresolved_label or raw_expr.strip(),
                    })
                    return
                for cv in r_consts:
                    if cv in sc_guards:
                        continue
                    if any_unres or s_base_unres:
                        local_fields.append({
                            "symbol": field_symbol,
                            "struct": struct_label,
                            "field": fname,
                            "value": -1,
                            "unresolved_mutation": unresolved_label or raw_expr.strip(),
                        })
                    else:
                        eff_cv = _apply_c_int_casts(
                            _apply_c_int_casts(cv, s_base_casts) + use_delta, eff_outer
                        )
                        local_fields.append({
                            "symbol": field_symbol,
                            "struct": struct_label,
                            "field": fname,
                            "value": eff_cv,
                        })
                # Also carry reaching cross-unit scalar global origins on the same local (4931424390).
                for sg_sym, sg_delta, sg_bc, sg_oc, sg_unres, _sg_raw in [
                    sg for (sp, sg) in scalar_global_events.get(s_vkey, ())
                    if _scalar_def_reaches(sp, pos, s_vkey)
                ]:
                    sg_fref: dict[str, Any] = {
                        "caller": caller_fn,
                        "field_symbol": field_symbol,
                        "struct": struct_label,
                        "field": fname,
                        "symbol": sg_sym,
                        "local_key": None,
                        "is_scalar_global": True,
                        "offset_delta": sg_delta + use_delta,
                    }
                    if sg_unres or any_unres or s_base_unres or (use_delta != 0 and (sg_oc or s_base_casts)):
                        sg_fref["unresolved_expr"] = raw_expr.strip()
                    else:
                        if sg_bc:
                            sg_fref["base_casts"] = list(sg_bc)
                        eff_foc = list(eff_outer) + list(s_base_casts) + list(sg_oc)
                        if eff_foc:
                            sg_fref["casts"] = eff_foc
                        if sc_guards:
                            sg_fref["guarded_sentinels"] = sc_guards
                    field_table_refs.append(sg_fref)
                return
            if s_vkey is not None:
                reaching_sg_f = [
                    sg for (sp, sg) in scalar_global_events.get(s_vkey, ())
                    if _scalar_def_reaches(sp, pos, s_vkey)
                ]
                if reaching_sg_f:
                    sc_guards_f = _dominating_scalar_excluded_sentinels(
                        masked_block,
                        pos,
                        s_ident,
                        min_guard_pos=s_vkey[0][0],
                        enclosing_call_scopes=pos_enc,
                        ident_decl_scopes=ident_decl_scopes,
                    )
                    for sg_sym, sg_delta, sg_bc, sg_oc, sg_unres, _sg_raw in reaching_sg_f:
                        sg_fref2: dict[str, Any] = {
                            "caller": caller_fn,
                            "field_symbol": field_symbol,
                            "struct": struct_label,
                            "field": fname,
                            "symbol": sg_sym,
                            "local_key": None,
                            "is_scalar_global": True,
                            "offset_delta": sg_delta + use_delta,
                        }
                        if sg_unres or any_unres or s_base_unres or (use_delta != 0 and (sg_oc or s_base_casts)):
                            sg_fref2["unresolved_expr"] = raw_expr.strip()
                        else:
                            if sg_bc:
                                sg_fref2["base_casts"] = list(sg_bc)
                            eff_foc2 = list(all_casts) + list(s_base_casts) + list(sg_oc)
                            if eff_foc2:
                                sg_fref2["casts"] = eff_foc2
                            if sc_guards_f:
                                sg_fref2["guarded_sentinels"] = sc_guards_f
                        field_table_refs.append(sg_fref2)
                    return
            # Direct extern/file-scope scalar global assigned to retained message field (`gRow.msgId = gSelectedId`, 4931424390).
            if (
                re.fullmatch(r"[A-Za-z_]\w*", s_ident)
                and s_ident not in _C_KEYWORDS
                and s_ident not in ident_decl_scopes
            ):
                sg_fref_d: dict[str, Any] = {
                    "caller": caller_fn,
                    "field_symbol": field_symbol,
                    "struct": struct_label,
                    "field": fname,
                    "symbol": s_ident,
                    "local_key": None,
                    "is_scalar_global": True,
                    "offset_delta": use_delta,
                }
                if s_base_casts:
                    sg_fref_d["base_casts"] = list(s_base_casts)
                if all_casts:
                    sg_fref_d["casts"] = list(all_casts)
                if any_unres or s_base_unres:
                    sg_fref_d["unresolved_expr"] = raw_expr.strip()
                if strict_unresolved:
                    sg_fref_d["strict_unresolved"] = True
                field_table_refs.append(sg_fref_d)
                return
            unres_tbls = _find_unresolved_table_syms(operand, pos)
            if unres_tbls:
                for t_sym, t_lkey in unres_tbls:
                    field_table_refs.append({
                        "caller": caller_fn,
                        "field_symbol": field_symbol,
                        "struct": struct_label,
                        "field": fname,
                        "symbol": t_sym,
                        "local_key": t_lkey,
                        "offset_delta": 0,
                        "unresolved_expr": operand,
                    })
                return
            rhs_no_arrow = raw_expr.replace("->", " ")
            has_arith = bool(re.search(r"[+\-*/%&|^~<>!=]", rhs_no_arrow))
            if has_arith and not _is_clean_message_field_access(operand):
                for _gid_m in _BARE_NONCALL_IDENT_RE.finditer(operand):
                    _gs = _gid_m.group(1)
                    if _gs not in _C_KEYWORDS and _gs not in ident_decl_scopes:
                        field_table_refs.append({
                            "caller": caller_fn,
                            "field_symbol": field_symbol,
                            "struct": struct_label,
                            "field": fname,
                            "symbol": _gs,
                            "local_key": None,
                            "is_scalar_global": True,
                            "offset_delta": 0,
                            "unresolved_expr": operand,
                        })
            if strict_unresolved or any_unres or has_arith:
                local_fields.append({
                    "symbol": field_symbol,
                    "struct": struct_label,
                    "field": fname,
                    "value": -1,
                    "unresolved_mutation": unresolved_label or raw_expr.strip(),
                })

        # Walk local struct brace initializers now that local arrays, ptr_aliases, and
        # scalar_table_origins are populated (4924412739, 4937538344).
        for init_pos, vname, tkeys, brace_body, arr_dims in pending_struct_inits:
            owner_key = _local_owner_id(vname, init_pos)
            for tkey in tkeys:
                _walk_struct_initializer(
                    brace_body,
                    struct_name=tkey,
                    vname=owner_key,
                    valid_map=valid_map,
                    excluded_map=excluded_map,
                    member_struct_types=nested_types,
                    ordered_members=ordered_map,
                    out_fields=local_fields,
                    is_array_of_struct=bool(arr_dims),
                    array_dims=arr_dims,
                    member_struct_dims=member_struct_dims,
                    member_msg_array_counts=member_msg_array_counts,
                    union_types=union_types,
                    anon_struct_members=anon_struct_members,
                    display_names=disp_map,
                    member_byte_signed=member_byte_signed,
                    plain_char_signed=plain_char_signed,
                    on_field_expr=lambda lbl, fn, expr, aidx=None, apath="", _ok=owner_key, _ip=init_pos: _record_field_value_expr(
                        f"<local:{_ok}>",
                        lbl,
                        fn,
                        expr,
                        _ip,
                        strict_unresolved=True,
                        array_index=aidx,
                        array_path=apath,
                    ),
                )

        def _parse_choice_int_expr(raw_s: str) -> int | None:
            cleaned_i, i_casts, i_unres = _strip_tree_casts_checked(
                raw_s,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if not i_unres and _INT_LITERAL_RE.fullmatch(cleaned_i):
                return _apply_c_int_casts(int(cleaned_i, 0), i_casts)
            return None

        def _extract_choice_array_access(
            vname_c: str,
            chain_c: str,
            full_stmt_c: str,
            elem_size_c: int,
        ) -> tuple[int | str | None, str | None]:
            leading_idx: int | str | None = None
            stripped_stmt = full_stmt_c.lstrip()
            if stripped_stmt.startswith("("):
                cp = _matching_paren(stripped_stmt, 0)
                if cp is not None:
                    inner_base = stripped_stmt[1:cp].strip()
                    m_off = re.match(rf"^{re.escape(vname_c)}\s*([+-])(.*)$", inner_base)
                    if m_off is not None:
                        sign = 1 if m_off.group(1) == "+" else -1
                        off_val = _parse_choice_int_expr(m_off.group(2))
                        if off_val is not None and elem_size_c > 0:
                            byte_off = sign * off_val
                            leading_idx = (
                                byte_off // elem_size_c
                                if (byte_off >= 0 and byte_off % elem_size_c == 0)
                                else "*"
                            )
                        else:
                            leading_idx = "*"
            toks = re.findall(r"\[[^\]]*\]|\.[A-Za-z_]\w*|->[A-Za-z_]\w*", chain_c)
            if not toks:
                return None, None
            final_sep = "->" if toks[-1].startswith("->") else "."
            norm_toks: list[tuple[str, Any]] = []
            if leading_idx is not None:
                norm_toks.append(("idx", leading_idx))
            for tok in toks[:-1]:
                if tok.startswith("["):
                    idx_v = _parse_choice_int_expr(tok[1:-1])
                    norm_toks.append(("idx", idx_v if (idx_v is not None and idx_v >= 0) else "*"))
                else:
                    norm_toks.append(("field", tok[2:] if tok.startswith("->") else tok[1:]))
            if norm_toks and norm_toks[-1][0] == "idx":
                arr_idx: int | str = norm_toks[-1][1]
                path_toks = norm_toks[:-1]
            elif final_sep == "->":
                arr_idx = 0
                path_toks = norm_toks
            else:
                return None, None
            path_parts: list[str] = []
            for kind, val in path_toks:
                if kind == "field":
                    path_parts.append(f".{val}" if path_parts else str(val))
                else:
                    path_parts.append(f"[{val}]")
            return arr_idx, "".join(path_parts)

        # Recognize MenuItemDef row assignments whose same-scope .onDraw callback is an
        # expansion-UI renderer (mirroring ELF _collect_struct_fields and _walk_struct_initializer).
        expansion_menu_row_keys: set[tuple[tuple[int, int], str, str]] = set()
        for _ap, _vn, _cs, _op, _rhs, _fs in pending_chain_assigns:
            if _op != "=":
                continue
            _p = [p for p in re.split(r"\.|->|\[[^\]]*\]", _cs) if p]
            if not _p or _p[-1] != "onDraw":
                continue
            _cb = _strip_tree_casts(_rhs).strip()
            while _cb.startswith("(") and _cb.endswith(")"):
                _cb = _cb[1:-1].strip()
            if _cb.startswith("&"):
                _cb = _cb[1:].strip()
            if _cb in _EXPANSION_MENU_DRAW_FUNCS:
                _lhs_row = re.sub(r"(?:\.|->)\s*onDraw\s*$", "", _fs.split("=", 1)[0].strip())
                expansion_menu_row_keys.add((_innermost_scope(_ap), _vn, _lhs_row))

        # Process member-chain assignments (`proc->mid = ids[i]`, `row.msgId = ...`, 4924412768, 4937538344).
        for assign_pos, vname, chain_str, assign_op, rhs, full_stmt in pending_chain_assigns:
            parts = [p for p in re.split(r"\.|->|\[[^\]]*\]", chain_str) if p]
            if not parts:
                continue
            fname = parts[-1]
            if fname not in MESSAGE_FIELD_NAMES:
                continue
            candidate_keys = _resolve_local_struct(assign_pos, vname) or [None]
            is_local_struct_var = any(
                k_v == vname for (_sc, k_v) in scope_struct_types
            ) and not chain_str.lstrip().startswith("->")
            for init_key in candidate_keys:
                cur_struct = init_key
                for mid_field in parts[:-1]:
                    info = (
                        nested_types.get((cur_struct, mid_field))
                        if cur_struct is not None
                        else None
                    )
                    cur_struct = info[0] if info is not None else None
                if not _struct_type_accepts_field(
                    cur_struct, fname, valid_map, excluded_map, ordered_map
                ):
                    continue
                struct_label = disp_map.get(cur_struct, cur_struct) if cur_struct is not None else "<local>"
                if struct_label == "MenuItemDef" and fname in ("nameMsgId", "helpMsgId"):
                    _lhs_row_cur = re.sub(
                        rf"(?:\.|->)\s*{re.escape(fname)}\s*$",
                        "",
                        full_stmt.split("=", 1)[0].strip(),
                    )
                    if (_innermost_scope(assign_pos), vname, _lhs_row_cur) in expansion_menu_row_keys:
                        continue
                owner_sym_label = _local_owner_sym(vname, assign_pos)
                choice_aidx: int | str | None = None
                choice_apath: str | None = None
                if struct_label == "ChoiceEntryInfo" and fname == "msgid":
                    c_elem_sz = (
                        (dwarf_ptr_byte_sizes or {}).get((caller_fn, vname))
                        or (dwarf_ptr_byte_sizes or {}).get((None, vname))
                        or 8
                    )
                    choice_aidx, choice_apath = _extract_choice_array_access(
                        vname, chain_str, full_stmt, int(c_elem_sz)
                    )
                choice_targets: list[tuple[str, int | str | None, str | None]] = [
                    (owner_sym_label, choice_aidx, choice_apath)
                ]
                if (
                    struct_label == "ChoiceEntryInfo"
                    and fname == "msgid"
                    and choice_aidx is not None
                    and choice_apath == ""
                    and vname in ident_decl_scopes
                ):
                    c_pkey = _resolve_ident_key(assign_pos, vname)
                    c_edges = [
                        (prhs, pdef)
                        for (prhs, pdef) in raw_ptr_rhs_edges.get(c_pkey, ())
                        if pdef < assign_pos and not _is_disjoint_if_else_early(pdef, assign_pos)
                    ]
                    if c_edges:
                        resolved_ct: list[tuple[str, int | str | None, str | None]] = []
                        saw_unres_edge = False
                        def _strip_ptr_casts(expr_p: str) -> str:
                            cur_p = expr_p.strip()
                            while True:
                                prev_p = cur_p
                                if cur_p.startswith("("):
                                    cp_p = _matching_paren(cur_p, 0)
                                    if cp_p == len(cur_p) - 1:
                                        cur_p = cur_p[1:-1].strip()
                                        continue
                                    if cp_p is not None and cp_p + 1 < len(cur_p):
                                        rest_p = cur_p[cp_p + 1 :].strip()
                                        if rest_p and not re.match(
                                            r"^(?:&&|\|\||[+\-*/%|^!<>=?:,;)])", rest_p
                                        ):
                                            cur_p = rest_p
                                            continue
                                if cur_p == prev_p:
                                    break
                            return cur_p

                        for prhs, pdef in c_edges:
                            p_clean = _strip_ptr_casts(prhs)
                            p_split = _split_top_level_additive_offset(p_clean)
                            p_base_expr, p_byte_off = p_split if p_split is not None else (p_clean, 0)
                            p_base_expr = _strip_ptr_casts(p_base_expr)
                            if p_base_expr.startswith("&"):
                                p_base_expr = p_base_expr[1:].strip()
                            m_pb = re.fullmatch(
                                r"([A-Za-z_]\w*)((?:\[[^\]]*\]|\.[A-Za-z_]\w*)*)", p_base_expr
                            )
                            if m_pb is None or m_pb.group(1) == vname:
                                saw_unres_edge = True
                                continue
                            pb_var, pb_chain = m_pb.group(1), m_pb.group(2)
                            pb_toks = re.findall(r"\[[^\]]*\]|\.[A-Za-z_]\w*", pb_chain)
                            pb_norm: list[tuple[str, Any]] = []
                            for bt in pb_toks:
                                if bt.startswith("["):
                                    bi = _parse_choice_int_expr(bt[1:-1])
                                    pb_norm.append(("idx", bi if (bi is not None and bi >= 0) else "*"))
                                else:
                                    pb_norm.append(("field", bt[1:]))
                            if pb_norm and pb_norm[-1][0] == "idx":
                                base_idx: int | str = pb_norm[-1][1]
                                base_path_toks = pb_norm[:-1]
                            else:
                                base_idx = 0
                                base_path_toks = pb_norm
                            bp_parts: list[str] = []
                            for bk, bv in base_path_toks:
                                if bk == "field":
                                    bp_parts.append(f".{bv}" if bp_parts else str(bv))
                                else:
                                    bp_parts.append(f"[{bv}]")
                            base_path_s = "".join(bp_parts)
                            off_idx: int | str = (
                                (p_byte_off // int(c_elem_sz))
                                if (int(c_elem_sz) > 0 and p_byte_off % int(c_elem_sz) == 0)
                                else "*"
                            )
                            if base_idx == "*" or off_idx == "*" or choice_aidx == "*":
                                eff_cidx: int | str = "*"
                            else:
                                sum_i = int(base_idx) + int(off_idx) + int(choice_aidx)
                                eff_cidx = sum_i if sum_i >= 0 else "*"
                            resolved_ct.append(
                                (_local_owner_sym(pb_var, pdef), eff_cidx, base_path_s)
                            )
                        if resolved_ct:
                            if saw_unres_edge:
                                resolved_ct.append((owner_sym_label, choice_aidx, choice_apath))
                            choice_targets = resolved_ct
                for tgt_sym, tgt_aidx, tgt_apath in choice_targets:
                    if assign_op != "=":
                        rec_mut: dict[str, Any] = {
                            "symbol": tgt_sym,
                            "struct": struct_label,
                            "field": fname,
                            "value": -1,
                            "unresolved_mutation": full_stmt,
                        }
                        if tgt_aidx is not None:
                            rec_mut["array_index"] = tgt_aidx
                            rec_mut["array_path"] = tgt_apath or ""
                        local_fields.append(rec_mut)
                        continue
                    _record_field_value_expr(
                        tgt_sym,
                        struct_label,
                        fname,
                        rhs,
                        assign_pos,
                        strict_unresolved=is_local_struct_var,
                        unresolved_label=full_stmt,
                        array_index=tgt_aidx,
                        array_path=tgt_apath,
                    )

        # Finalize local finite arrays and file-scope/global table element writes:
        # always include reachable writes into initialized arrays and fail closed on
        # any non-constant write.
        for key in declared_local_array_keys:
            if key in elem_nonconst_arrays or key in unresolved_local_arrays:
                local_integer_arrays.pop(key, None)
                unresolved_local_arrays.add(key)
            elif key in elem_assigned_arrays:
                existing = list(local_integer_arrays.get(key, ()))
                for val in elem_assigned_arrays[key]:
                    if val not in existing:
                        existing.append(val)
                local_integer_arrays[key] = existing
            elif key not in local_integer_arrays:
                unresolved_local_arrays.add(key)
        for gkey, gvals in elem_assigned_arrays.items():
            if not gkey.startswith("<global>::"):
                continue
            if gkey in elem_nonconst_arrays:
                unresolved_local_arrays.add(gkey)
                continue
            existing = list(local_integer_arrays.get(gkey, ()))
            for val in gvals:
                if val not in existing:
                    existing.append(val)
            local_integer_arrays[gkey] = existing
        for gkey in elem_nonconst_arrays:
            if gkey.startswith("<global>::"):
                unresolved_local_arrays.add(gkey)
        # Track writes/mutations/address-escapes to file-scope/global scalar variables
        # under `<scalar_global>::` (isolated from `<global>::` array writes, 4929698889).
        for _sap, (_ssc, _svname), _srhs in scalar_assign_stmts:
            if _svname in ident_decl_scopes or _svname in _C_KEYWORDS:
                continue
            sgkey = f"<scalar_global>::{_svname}"
            _s_stack = [_srhs]
            _s_vals: list[int] = []
            _s_all_const = True
            while _s_stack:
                _s_cur = _s_stack.pop()
                _s_cl, _s_cs, _s_unr = _strip_tree_casts_checked(
                    _s_cur,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                if _s_unr:
                    _s_all_const = False
                    break
                _s_tern = _split_top_level_ternary(_s_cl)
                if _s_tern is not None:
                    _s_stack.append(_s_tern[0])
                    _s_stack.append(_s_tern[1])
                elif _INT_LITERAL_RE.fullmatch(_s_cl):
                    _s_vals.append(_apply_c_int_casts(int(_s_cl, 0), _s_cs))
                else:
                    _s_all_const = False
                    break
            if not _s_all_const or not _s_vals:
                unresolved_local_arrays.add(sgkey)
            else:
                existing = list(local_integer_arrays.get(sgkey, ()))
                for _sv in _s_vals:
                    if _sv not in existing:
                        existing.append(_sv)
                local_integer_arrays[sgkey] = existing
        for _m_sc, _m_vn in (
            *mutated_scalar_positions.keys(),
            *addr_escaped_scalar_positions.keys(),
        ):
            if _m_vn not in ident_decl_scopes and _m_vn not in _C_KEYWORDS:
                unresolved_local_arrays.add(f"<scalar_global>::{_m_vn}")

        # Pre-compute per-Text-handle tile-width allocations (`InitText` / `InitTextDb`)
        # and cursor advances (`Text_SetCursor` / `Text_Skip`) plus enclosing renderer call spans
        # so every enclosing single-line Text call carries its per-call pixel bound (4925751479).
        def _norm_text_handle(expr_txt: str) -> str:
            cleaned_th, _, _ = _strip_tree_casts_checked(
                expr_txt.strip(),
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            return re.sub(r"\s+", "", cleaned_th)

        def _parse_int_lit_simple(expr_txt: str) -> int | None:
            cleaned_v, l_c, unres_v = _strip_tree_casts_checked(
                expr_txt.strip(),
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if not unres_v and _INT_LITERAL_RE.fullmatch(cleaned_v):
                return _apply_c_int_casts(int(cleaned_v, 0), l_c)
            return None

        # Track (pos, handle_key, alloc_px_or_none) from InitText/InitTextDb/InitSpriteText and
        # (pos, handle_key, kind, val_or_none) from ClearText/SpriteText_Clear/Text_SetCursor/
        # Text_SetParams/Text_Skip and prior cursor-advancing Text draw calls (4926215766/5821/5865).
        _TEXT_DRAW_ADVANCE_FNS = frozenset((
            "Text_DrawString",
            "Text_AppendString",
            "Text_DrawNumber",
            "Text_DrawNumberOrSpace",
            "Text_DrawNumberOrBlank",
            "Text_DrawCharacter",
            "Text_DrawStringASCII",
            "Text_DrawCharacterAscii",
            "Text_InsertDrawString",
            "Text_InsertDrawNumberOrBlank",
            "PutDrawText",
            "PutDrawTextCentered",
        ))
        def _is_null_text_handle(expr_txt: str) -> bool:
            norm = _norm_text_handle(expr_txt)
            if norm in ("NULL", "nullptr", "0", "0B", "0b", "0u", "0U", "0l", "0L", "0ul", "0UL"):
                return True
            parsed = _parse_int_lit_simple(expr_txt)
            return parsed == 0

        # Reuse backward-jump and structured loop intervals already computed above (4927241408).
        loop_intervals = scalar_loop_intervals

        # Collect local Text*/holder pointer alias definitions (e.g. `struct Text *p = &th;`,
        # `struct Holder *p = &h;`, `p = q;`, `p = flag ? &a : &b;`), pointer mutations
        # (`p++`, `p += 1`), and address-taken pointer variables (`&p`) to resolve aliases
        # across plain AND member expressions while preserving member identity and reaching
        # definitions (4927241349, 4934909855).
        def _split_alias_rhs_targets(rhs_raw: str) -> tuple[str, ...]:
            # Stop at top-level comma so `p = &h, InitText(...)` captures only `&h`.
            first_expr = _split_top_level(rhs_raw, ",")[0].strip() if rhs_raw else ""
            if not first_expr:
                return ()
            rhs_branches: list[str] = []
            _work_rhs = [first_expr]
            while _work_rhs:
                cur_r = _work_rhs.pop().strip()
                cur_clean, _, _ = _strip_tree_casts_checked(
                    cur_r,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                tern_r = _split_top_level_ternary(cur_clean)
                if tern_r is not None:
                    _work_rhs.append(tern_r[0])
                    _work_rhs.append(tern_r[1])
                else:
                    rhs_branches.append(cur_clean)
            norm_targets: list[str] = []
            for rb in rhs_branches:
                nk = _canonicalize_ptr_expr(_norm_text_handle(rb), is_text_ptr=False)
                if nk and nk not in norm_targets:
                    norm_targets.append(nk)
            return tuple(norm_targets)

        text_ptr_alias_events_by_key: dict[tuple[tuple[int, int], str], list[tuple[int, tuple[str, ...]]]] = {}
        for am in _STMT_ASSIGN_RE.finditer(masked_block):
            a_var = am.group(1)
            if a_var in _C_KEYWORDS:
                continue
            a_pos = am.start(1)
            a_rhs_raw = block[am.start(2) : am.end(2)].strip()
            norm_targets = _split_alias_rhs_targets(a_rhs_raw)
            if norm_targets:
                a_vkey = _resolve_ident_key(a_pos, a_var)
                text_ptr_alias_events_by_key.setdefault(a_vkey, []).append((a_pos, norm_targets))
        for mm in _SCALAR_MUTATE_RE.finditer(masked_block):
            m_var = mm.group(1) or mm.group(2)
            if not m_var or m_var in _C_KEYWORDS:
                continue
            m_pos = mm.start(1) if mm.group(1) else mm.start(2)
            m_vkey = _resolve_ident_key(m_pos, m_var)
            text_ptr_alias_events_by_key.setdefault(m_vkey, []).append((m_pos, ("<mutated>",)))
        for _ev_list in text_ptr_alias_events_by_key.values():
            _ev_list.sort(key=lambda item: item[0])

        addr_taken_ptr_vkeys: set[tuple[tuple[int, int], str]] = {
            _resolve_ident_key(amp_pos, ident)
            for amp_pos, ident in _iter_unary_addr_of_idents(
                masked_block, allow_member_or_sub=False
            )
        }

        def _is_disjoint_if_else_early(ev_pos: int, target_pos: int) -> bool:
            return _scalar_is_disjoint_if_else(ev_pos, target_pos)

        def _event_dominates_early(ev_pos: int, target_pos: int) -> bool:
            if ev_pos >= target_pos:
                return False
            ev_sc = _enclosing_scopes(scopes, ev_pos)
            tgt_sc = _enclosing_scopes(scopes, target_pos)
            if len(ev_sc) > len(tgt_sc) or ev_sc != tgt_sc[len(tgt_sc) - len(ev_sc) :]:
                return False
            ev_stmt_start = _full_expr_span_at(ev_pos)[0]
            prefix = masked_block[ev_stmt_start:ev_pos]
            if _DOM_COND_PREFIX_RE.search(prefix):
                return False
            between = masked_block[ev_pos:target_pos]
            if _DOM_LABEL_RE.search(between):
                return False
            if _DOM_CASE_DEFAULT_RE.search(between):
                return False
            if _DOM_CASE_DEFAULT_RE.search(prefix):
                if _DOM_BREAK_EXIT_RE.search(between):
                    return False
            return True

        def _reaching_ptr_aliases(var_name: str, at_pos: int) -> list[tuple[int, str]]:
            """Return reaching `(def_pos, target_expr)` pairs for pointer `var_name` at `at_pos`."""
            vkey = _resolve_ident_key(at_pos, var_name)
            defs = text_ptr_alias_events_by_key.get(vkey)
            if not defs:
                return []
            reaching: list[tuple[int, str]] = []
            for dp, atgts in defs:
                reaches = False
                if dp < at_pos and not _is_disjoint_if_else_early(dp, at_pos):
                    reaches = True
                else:
                    for ls, le in loop_intervals:
                        if ls <= at_pos <= le and ls <= dp <= le:
                            reaches = True
                            break
                if not reaches:
                    continue
                killed = False
                if dp < at_pos:
                    for kp, _ in defs:
                        if dp < kp < at_pos and _event_dominates_early(kp, at_pos):
                            if all(
                                ls <= kp < at_pos
                                for ls, le in loop_intervals
                                if ls <= dp <= le and ls <= at_pos <= le
                            ):
                                killed = True
                                break
                else:
                    killed = all(
                        any(ls <= kp < at_pos and _event_dominates_early(kp, at_pos) for kp, _ in defs)
                        for ls, le in loop_intervals
                        if ls <= at_pos <= le and ls <= dp <= le
                    )
                if not killed:
                    for t in atgts:
                        if (dp, t) not in reaching:
                            reaching.append((dp, t))
            return reaching

        def _ptr_elem_byte_size(var_name: str) -> int | None:
            sz = dwarf_ptr_sizes_map.get((caller_fn, var_name))
            if sz is not None:
                return sz
            return dwarf_ptr_sizes_map.get((None, var_name))

        def _qualify_shadowed_object_base(expr_c: str, at_pos: int) -> str:
            """Disambiguate nested-scope same-named local structs (e.g. inner vs outer `h`)."""
            if not expr_c.startswith("&"):
                return expr_c
            inner = _strip_outer_parens(expr_c[1:])
            b, steps = _split_postfix_chain(inner)
            if re.fullmatch(r"[A-Za-z_]\w*", b) and len(scope_decl_spans.get(b, ())) > 1:
                vk = _resolve_ident_key(at_pos, b)
                if vk[0] != default_scope:
                    return "&" + _format_postfix_chain(f"{b}@{vk[0][0]}", steps)
            return expr_c

        def _tag_mutated_subscripts(expr_c: str, def_pos: int, use_pos: int) -> str:
            """Distinguish `&arr[i]` captured at `def_pos` if `i` is later modified before `use_pos`."""
            if "[" not in expr_c:
                return expr_c
            lo, hi = (def_pos, use_pos) if def_pos <= use_pos else (use_pos, def_pos)

            def _repl_idx(m_sub: re.Match[str]) -> str:
                idx_txt = m_sub.group(1)
                if re.fullmatch(r"\d+", idx_txt):
                    return m_sub.group(0)
                for im in re.finditer(r"\b([A-Za-z_]\w*)\b", idx_txt):
                    iv = im.group(1)
                    if iv in _C_KEYWORDS:
                        continue
                    iv_key = _resolve_ident_key(def_pos, iv)
                    for dp_iv, _ in text_ptr_alias_events_by_key.get(iv_key, ()):
                        if lo < dp_iv < hi:
                            return f"[{idx_txt}@{def_pos}]"
                return m_sub.group(0)

            return re.sub(r"\[([^\[\]]+)\]", _repl_idx, expr_c)

        # Collect member-pointer assignments (`h.tp = &h.text;`, `p->tp = &h.text;`)
        # resolved through pointer aliases at assignment time (4934909855).
        text_member_ptr_alias_events: dict[str, list[tuple[int, tuple[str, ...]]]] = {}

        def _reaching_member_ptr_aliases(member_key: str, at_pos: int) -> list[tuple[int, str]]:
            defs = text_member_ptr_alias_events.get(member_key)
            if not defs:
                return []
            reaching: list[tuple[int, str]] = []
            for dp, atgts in defs:
                reaches = False
                if dp < at_pos and not _is_disjoint_if_else_early(dp, at_pos):
                    reaches = True
                else:
                    for ls, le in loop_intervals:
                        if ls <= at_pos <= le and ls <= dp <= le:
                            reaches = True
                            break
                if not reaches:
                    continue
                killed = False
                if dp < at_pos:
                    for kp, _ in defs:
                        if dp < kp < at_pos and _event_dominates_early(kp, at_pos):
                            if all(
                                ls <= kp < at_pos
                                for ls, le in loop_intervals
                                if ls <= dp <= le and ls <= at_pos <= le
                            ):
                                killed = True
                                break
                if not killed:
                    for t in atgts:
                        if (dp, t) not in reaching:
                            reaching.append((dp, t))
            return reaching

        def _resolve_text_handle_keys(expr_txt: str, at_pos: int, *, _allow_member_lookup: bool = True) -> tuple[str, ...]:
            """Resolve a Text* expression (plain, ternary, or member/deref/offset) to canonical object identity key(s) (4927241349, 4927564291, 4934909855)."""
            # Split top-level ternary handle arguments like `PutDrawText(cond ? &th : NULL, ...)`
            # or `Text_DrawString(cond ? &p->text : &h2.text, ...)`.
            seed_exprs: list[str] = []
            _work_seed = [expr_txt.strip()]
            while _work_seed:
                cur_s = _work_seed.pop().strip()
                clean_s, _, _ = _strip_tree_casts_checked(
                    cur_s,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                tern_s = _split_top_level_ternary(clean_s)
                if tern_s is not None:
                    _work_seed.append(tern_s[1])
                    _work_seed.append(tern_s[0])
                else:
                    nk_s = _norm_text_handle(clean_s)
                    if nk_s:
                        seed_exprs.append(_canonicalize_ptr_expr(nk_s, is_text_ptr=True))
            if not seed_exprs:
                return ()
            hkey = seed_exprs[0]
            out: list[str] = []
            visited: set[tuple[str, int]] = set()
            queue: list[tuple[str, int]] = [(se, at_pos) for se in seed_exprs]
            _MAX_ALIAS_STATES = 64

            def _add_out(key: str) -> None:
                if key and key not in out:
                    out.append(key)

            def _enqueue(expr_next: str, pos_next: int) -> None:
                if len(visited) >= _MAX_ALIAS_STATES:
                    _add_out("<unresolved_alias>")
                    return
                nxt = _canonicalize_ptr_expr(expr_next, is_text_ptr=True)
                if (nxt, pos_next) not in visited:
                    queue.append((nxt, pos_next))

            while queue:
                cur, cur_pos = queue.pop(0)
                cur = _canonicalize_ptr_expr(cur, is_text_ptr=True)
                state = (cur, cur_pos)
                if state in visited:
                    continue
                visited.add(state)
                if cur in ("<mutated>", "<unresolved_alias>"):
                    _add_out("<unresolved_alias>")
                    continue
                if re.fullmatch(r"[A-Za-z_]\w*", cur):
                    if _resolve_ident_key(cur_pos, cur) in addr_taken_ptr_vkeys:
                        _add_out("<unresolved_alias>")
                    reaching_tgts = _reaching_ptr_aliases(cur, cur_pos)
                    if reaching_tgts:
                        for ap_t, t in reaching_tgts:
                            if t == "<mutated>":
                                _add_out("<unresolved_alias>")
                            else:
                                _enqueue(_tag_mutated_subscripts(t, ap_t, cur_pos), ap_t)
                        continue
                    _add_out(cur)
                    continue
                if cur.startswith("&"):
                    inner = _strip_outer_parens(cur[1:])
                    base, steps = _split_postfix_chain(inner)
                    if steps and steps[0][0] == "->":
                        if re.fullmatch(r"[A-Za-z_]\w*", base):
                            if _resolve_ident_key(cur_pos, base) in addr_taken_ptr_vkeys:
                                _add_out("<unresolved_alias>")
                            reaching_tgts = _reaching_ptr_aliases(base, cur_pos)
                            if reaching_tgts:
                                for ap_t, t in reaching_tgts:
                                    if t == "<mutated>":
                                        _add_out("<unresolved_alias>")
                                    else:
                                        t_tagged = _tag_mutated_subscripts(t, ap_t, cur_pos)
                                        rebuilt = "&" + _format_postfix_chain(t_tagged, steps)
                                        _enqueue(rebuilt, ap_t)
                                continue
                        else:
                            # Handle pointer-arithmetic base like `&(p + 24)->text` (GCC lowering of `&p[1].text`).
                            off_b = _split_top_level_byte_offset(base)
                            if off_b is not None and re.fullmatch(r"[A-Za-z_]\w*", off_b[0]):
                                b_ident, b_op, b_bytes = off_b
                                if _resolve_ident_key(cur_pos, b_ident) in addr_taken_ptr_vkeys:
                                    _add_out("<unresolved_alias>")
                                reaching_tgts = _reaching_ptr_aliases(b_ident, cur_pos)
                                if reaching_tgts:
                                    elem_sz = _ptr_elem_byte_size(b_ident)
                                    for ap_t, t in reaching_tgts:
                                        if t == "<mutated>":
                                            _add_out("<unresolved_alias>")
                                            continue
                                        t_tagged = _tag_mutated_subscripts(t, ap_t, cur_pos)
                                        rewritten_base: str | None = None
                                        if elem_sz and elem_sz > 0 and b_bytes % elem_sz == 0:
                                            delta = (b_bytes // elem_sz) if b_op == "+" else -(b_bytes // elem_sz)
                                            rewritten_base = _apply_indexed_offset(t_tagged, delta)
                                        if rewritten_base is not None:
                                            rebuilt = "&" + _format_postfix_chain(rewritten_base, steps)
                                        else:
                                            rebuilt = "&" + _format_postfix_chain(
                                                f"({t_tagged}){b_op}{b_bytes}", steps
                                            )
                                        _enqueue(rebuilt, ap_t)
                                    continue
                            else:
                                # Dynamic pointer-arithmetic offset on an aliased base (`&p[i].text` ->
                                # `&(p + (sizetype)(i * N))->text`): fail closed rather than losing capacity!
                                m_dyn_b = re.match(r"^([A-Za-z_]\w*)[+-]", base)
                                if m_dyn_b is not None and _reaching_ptr_aliases(m_dyn_b.group(1), cur_pos):
                                    _add_out("<unresolved_alias>")
                                    continue
                    elif steps and _allow_member_lookup:
                        # Handle deeper `->` after `.` / `[` (e.g. `&h.ip->text`).
                        arrow_idx = next((k for k, st in enumerate(steps) if st[0] == "->"), -1)
                        if arrow_idx > 0:
                            prefix_lval = _format_postfix_chain(base, steps[:arrow_idx])
                            reaching_m = _reaching_member_ptr_aliases(prefix_lval, cur_pos)
                            if reaching_m:
                                tail_steps = steps[arrow_idx:]
                                for ap_t, t in reaching_m:
                                    if t == "<mutated>":
                                        _add_out("<unresolved_alias>")
                                    else:
                                        rebuilt = "&" + _format_postfix_chain(t, tail_steps)
                                        _enqueue(rebuilt, ap_t)
                                continue
                    _add_out(_qualify_shadowed_object_base(cur, cur_pos))
                    continue
                if cur.startswith("*"):
                    ptr_inner = _strip_outer_parens(cur[1:])
                    if re.fullmatch(r"[A-Za-z_]\w*", ptr_inner):
                        if _resolve_ident_key(cur_pos, ptr_inner) in addr_taken_ptr_vkeys:
                            _add_out("<unresolved_alias>")
                        reaching_tgts = _reaching_ptr_aliases(ptr_inner, cur_pos)
                        if reaching_tgts:
                            for ap_t, t in reaching_tgts:
                                if t == "<mutated>":
                                    _add_out("<unresolved_alias>")
                                else:
                                    rebuilt = "*" + (
                                        t if re.fullmatch(r"[A-Za-z_]\w*", t) else f"({t})"
                                    )
                                    _enqueue(rebuilt, ap_t)
                            continue
                    _add_out(cur)
                    continue
                # Top-level byte-offset arithmetic on Text* pointer (`texts + 64`, `p + 8`).
                off_parts = _split_top_level_byte_offset(cur)
                if off_parts is not None and re.fullmatch(r"[A-Za-z_]\w*", off_parts[0]):
                    o_lhs, o_op, o_bytes = off_parts
                    if _resolve_ident_key(cur_pos, o_lhs) in addr_taken_ptr_vkeys:
                        _add_out("<unresolved_alias>")
                    reaching_tgts = _reaching_ptr_aliases(o_lhs, cur_pos)
                    if reaching_tgts:
                        for ap_t, t in reaching_tgts:
                            if t == "<mutated>":
                                _add_out("<unresolved_alias>")
                            else:
                                _enqueue(f"({t}){o_op}{o_bytes}", ap_t)
                        continue
                else:
                    m_dyn_t = re.match(r"^([A-Za-z_]\w*)[+-]", cur)
                    if m_dyn_t is not None and not cur[m_dyn_t.end() - 1 :].startswith("->"):
                        if _reaching_ptr_aliases(m_dyn_t.group(1), cur_pos):
                            _add_out("<unresolved_alias>")
                            continue
                # Member-pointer value without leading `&` (e.g. `p->tp`, `h.tp`).
                base_m, steps_m = _split_postfix_chain(cur)
                if steps_m:
                    if steps_m[0][0] == "->" and re.fullmatch(r"[A-Za-z_]\w*", base_m):
                        if _resolve_ident_key(cur_pos, base_m) in addr_taken_ptr_vkeys:
                            _add_out("<unresolved_alias>")
                        reaching_tgts = _reaching_ptr_aliases(base_m, cur_pos)
                        if reaching_tgts:
                            for ap_t, t in reaching_tgts:
                                if t == "<mutated>":
                                    _add_out("<unresolved_alias>")
                                else:
                                    rebuilt = _format_postfix_chain(t, steps_m)
                                    _enqueue(rebuilt, ap_t)
                            continue
                    if _allow_member_lookup:
                        reaching_m = _reaching_member_ptr_aliases(cur, cur_pos)
                        if reaching_m:
                            for ap_t, t in reaching_m:
                                if t == "<mutated>":
                                    _add_out("<unresolved_alias>")
                                else:
                                    _enqueue(t, ap_t)
                            continue
                _add_out(cur)
            return tuple(out) if out else (hkey,)

        # Populate member-pointer alias assignments (`h.tp = &h.text;`, `p->tp = &h.text;`).
        for mam in _MEMBER_PTR_ASSIGN_RE.finditer(masked_block):
            ma_lhs_raw = mam.group(1).strip()
            ma_pos = mam.start(1)
            ma_rhs_raw = block[mam.start(2) : mam.end(2)].strip()
            ma_targets = _split_alias_rhs_targets(ma_rhs_raw)
            if not ma_targets:
                continue
            # Ignore plain non-zero scalar writes (e.g. `h.x = 4;`) that cannot be pointer targets.
            if all(_INT_LITERAL_RE.fullmatch(t) and int(t, 0) != 0 for t in ma_targets):
                continue
            lhs_keys = _resolve_text_handle_keys(f"&({ma_lhs_raw})", ma_pos, _allow_member_lookup=False)
            for lk in lhs_keys:
                if lk.startswith("&"):
                    mkey = _strip_outer_parens(lk[1:])
                    text_member_ptr_alias_events.setdefault(mkey, []).append((ma_pos, ma_targets))
        for _mev_list in text_member_ptr_alias_events.values():
            _mev_list.sort(key=lambda item: item[0])

        # Bind auto-sizing proofs strictly to reaching assignments AND measured string payloads
        # (invalidating on reassignment/mutation and rejecting unrelated strings, 4927785420).
        _auto_var_defs: dict[str, list[tuple[int, str]]] = {}
        for _am in _STMT_ASSIGN_RE.finditer(masked_block):
            _av = _am.group(1)
            if _av in _C_KEYWORDS:
                continue
            _auto_var_defs.setdefault(_av, []).append((_am.start(1), block[_am.start(2) : _am.end(2)].strip()))
        for _mm in _SCALAR_MUTATE_RE.finditer(masked_block):
            _mv = _mm.group(1) or _mm.group(2)
            if _mv and _mv not in _C_KEYWORDS:
                _auto_var_defs.setdefault(_mv, []).append((_mm.start(), "<mutated>"))

        def _auto_reaching_defs(var_name: str, at_pos: int) -> list[tuple[int, str]]:
            defs = _auto_var_defs.get(var_name)
            if not defs:
                return []
            reaching: list[tuple[int, str]] = []
            for dp, rhs in defs:
                reaches = False
                if dp < at_pos and not _is_disjoint_if_else_early(dp, at_pos):
                    reaches = True
                else:
                    for ls, le in loop_intervals:
                        if ls <= at_pos <= le and ls <= dp <= le:
                            reaches = True
                            break
                if not reaches:
                    continue
                # Check if another assignment to var_name dominantly kills dp before at_pos.
                killed = False
                if dp < at_pos:
                    for kp, _ in defs:
                        if dp < kp < at_pos and _event_dominates_early(kp, at_pos):
                            if all(
                                ls <= kp < at_pos
                                for ls, le in loop_intervals
                                if ls <= dp <= le and ls <= at_pos <= le
                            ):
                                killed = True
                                break
                else:
                    killed = all(
                        any(ls <= kp < at_pos and _event_dominates_early(kp, at_pos) for kp, _ in defs)
                        for ls, le in loop_intervals
                        if ls <= at_pos <= le and ls <= dp <= le
                    )
                if not killed:
                    reaching.append((dp, rhs))
            return reaching

        def _extract_balanced_call_arg(
            expr_txt: str, fn_name: str, at_pos: int | None = None
        ) -> str | None:
            if at_pos is not None and _is_callee_shadowed(at_pos, fn_name):
                return None
            m_fn = re.match(rf"^{re.escape(fn_name)}\s*\(", expr_txt)
            if not m_fn:
                return None
            op_i = m_fn.end() - 1
            cl_i = _matching_paren(expr_txt, op_i)
            if cl_i is None or expr_txt[cl_i + 1 :].strip():
                return None
            return expr_txt[op_i + 1 : cl_i].strip()

        def _enclosing_branch_guards(at_pos: int) -> tuple[tuple[str, str], ...]:
            """Extract normalized enclosing if/else branch guards at `at_pos` (4928851626)."""
            guards: list[tuple[str, str]] = []
            enc = _enclosing_scopes(scopes, at_pos)

            def _extract_preceding_if_cond(before_idx: int) -> str | None:
                pre = masked_block[max(0, before_idx - 240) : before_idx].rstrip()
                if not pre.endswith(")"):
                    return None
                depth_p = 0
                j = len(pre) - 1
                while j >= 0:
                    if pre[j] == ")":
                        depth_p += 1
                    elif pre[j] == "(":
                        depth_p -= 1
                        if depth_p == 0:
                            if re.search(r"\bif\s*$", pre[:j]):
                                raw_c = pre[j + 1 : -1].strip()
                                return re.sub(r"\s+", " ", raw_c)
                            return None
                    j -= 1
                return None

            for sc_open, _sc_close in reversed(enc):
                pre = masked_block[max(0, sc_open - 40) : sc_open].rstrip()
                if re.search(r"\belse$", pre):
                    else_pos = sc_open - len(masked_block[sc_open - len(pre) : sc_open])
                    # Walk back to the closing '}' of the preceding `if (...) { ... }`.
                    brace_close = masked_block.rfind("}", 0, sc_open)
                    if brace_close != -1:
                        for prev_open, prev_close in scopes:
                            if prev_close == brace_close:
                                c_txt = _extract_preceding_if_cond(prev_open)
                                if c_txt:
                                    guards.append(("-", c_txt))
                                break
                else:
                    c_txt = _extract_preceding_if_cond(sc_open)
                    if c_txt:
                        guards.append(("+", c_txt))
            return tuple(guards)

        def _branch_guards_compatible(
            g_a: tuple[tuple[str, str], ...],
            g_b: tuple[tuple[str, str], ...],
            pos_a: int,
            pos_b: int,
        ) -> bool:
            """Return False only when a variable-stable condition is asserted both + and - across g_a and g_b."""
            if not g_a or not g_b:
                return True
            lo, hi = (pos_a, pos_b) if pos_a <= pos_b else (pos_b, pos_a)
            by_cond: dict[str, set[str]] = {}
            for sign, cond in (*g_a, *g_b):
                by_cond.setdefault(cond, set()).add(sign)
            for cond, signs in by_cond.items():
                if len(signs) < 2:
                    continue
                # Condition is contradictory only if no identifier in `cond` is written between lo and hi.
                ids = [
                    m.group(0)
                    for m in re.finditer(r"\b[A-Za-z_]\w*\b", cond)
                    if m.group(0) not in _C_KEYWORDS
                ]
                stable = True
                for iv in ids:
                    for dp, _ in _auto_var_defs.get(iv, ()):
                        if lo <= dp <= hi:
                            stable = False
                            break
                    if not stable:
                        break
                if stable:
                    return False
            return True

        # Proven non-decoding / non-font-changing calls allowed inside auto-sized Text proofs
        # (src/banim-ekrpopup.c:DrawBattlePopup). Any other call (direct GetStringFromIndex OR
        # an arbitrary helper that may transitively decode a message or change active font)
        # invalidates auto-sizing proofs cleanly (4929330306, 4930225521, 4930225571).
        _NON_MSG_DECODING_CALLS = frozenset((
            "InitText", "InitTextDb", "InitSpriteText", "ClearText", "SpriteText_Clear",
            "Text_SetCursor", "Text_Skip", "Text_SetColor", "Text_SetParams",
            "Text_DrawString", "Text_DrawStringASCII", "Text_InsertDrawString", "Text_AppendString",
            "Text_DrawNumber", "Text_DrawNumberOrSpace", "Text_DrawNumberOrBlank",
            "Text_DrawCharacter", "Text_DrawCharacterAscii", "Text_InsertDrawNumberOrBlank",
            "GetStringTextLen", "GetStringTextCenteredPos", "GetStringTextBox", "strlen",
            "SetTextFontGlyphs", "InitTalkTextFont", "InitSystemTextFont",
            "InitTextFont", "ResetText", "SetTextFont",
            "MakeBattlePopupTileMapFromTSA", "LZ77UnCompVram", "BG_SetPosition",
            "BG_EnableSyncByMask", "ResetIconGraphics_", "LoadIconPalette",
        ))
        _NON_FONT_CHANGING_CALLS = _NON_MSG_DECODING_CALLS - frozenset((
            "SetTextFontGlyphs", "InitTalkTextFont", "InitSystemTextFont",
            "InitTextFont", "ResetText", "SetTextFont",
        ))
        _NON_FONT_CHANGING_CALLS = _NON_FONT_CHANGING_CALLS | frozenset((
            "GetStringFromIndex", "GetStringFromIndexInBuffer", "GetStringFromIndexInBufferWithLimit",
            "GetItemNameWithArticle", "PutDrawText", "PutDrawTextCentered",
        ))
        auto_cache_write_positions: list[int] = []
        potential_font_helper_calls: list[tuple[int, str]] = []
        cg_callee_calls: list[tuple[int, str]] = []
        _fn_body_open = masked_block.find("{")
        for _cw in re.finditer(r"\b([A-Za-z_]\w*)\s*\(", masked_block):
            if _fn_body_open != -1 and _cw.start() <= _fn_body_open:
                continue
            _cw_name = _cw.group(1)
            if _cw_name in _C_KEYWORDS:
                continue
            _cw_ls = masked_block.rfind("\n", 0, _cw.start()) + 1
            _cw_pre = masked_block[_cw_ls : _cw.start()]
            if _cw_ls == 0 or _cw_pre.lstrip().startswith(";;") or _DECL_NONCALL_PREFIX_RE.match(_cw_pre):
                continue
            _cw_is_indirect = (
                _is_member_qualified_callee(masked_block, _cw.start())
                or _is_callee_shadowed(_cw.start(), _cw_name)
            )
            if _cw_is_indirect or _cw_name not in _NON_MSG_DECODING_CALLS:
                auto_cache_write_positions.append(_cw.start())
            if _cw_is_indirect:
                potential_font_helper_calls.append((_cw.start(), "<indirect>"))
            else:
                if _cw_name not in _CG_PRIMITIVE_NAMES:
                    cg_callee_calls.append((_cw.start(), _cw_name))
                if _cw_name not in _NON_FONT_CHANGING_CALLS and _cw_name not in (
                    "SetTextFontGlyphs", "InitTalkTextFont", "InitSystemTextFont",
                    "InitTextFont", "ResetText", "SetTextFont",
                ):
                    potential_font_helper_calls.append((_cw.start(), _cw_name))

        def _cache_overwritten_between(def_pos: int, use_pos: int) -> bool:
            stmt_end = masked_block.find(";", def_pos)
            if stmt_end == -1:
                stmt_end = def_pos
            for cw_p in auto_cache_write_positions:
                if stmt_end < cw_p < use_pos and not _is_disjoint_if_else_early(cw_p, use_pos):
                    return True
                for ls, le in loop_intervals:
                    if ls <= use_pos <= le and ls <= cw_p <= le and not (def_pos <= cw_p <= stmt_end):
                        return True
            return False

        def _resolve_str_payload_alternatives(str_expr: str, at_pos: int, depth: int = 0) -> list[frozenset[str]] | None:
            """Return one key-set per possible reaching string payload (None if unproven, 4928112724, 4929330306)."""
            if depth > 6:
                return None
            cleaned, _, _ = _strip_tree_casts_checked(
                str_expr.strip(),
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if not cleaned:
                return None
            if _extract_balanced_call_arg(cleaned, "GetItemNameWithArticle", at_pos) is not None:
                return [frozenset(("helper:GetItemNameWithArticle",))]
            for dec_fn in ("GetStringFromIndex", "GetStringFromIndexInBuffer", "GetStringFromIndexInBufferWithLimit"):
                arg_body = _extract_balanced_call_arg(cleaned, dec_fn, at_pos)
                if arg_body is not None:
                    d_args = _split_top_level(arg_body, ",")
                    if d_args:
                        lit_id = _parse_int_lit_simple(d_args[0])
                        if lit_id is not None:
                            return [frozenset((f"msg:{lit_id}",))]
                    return None
            if re.fullmatch(r"[A-Za-z_]\w*", cleaned) and cleaned not in _C_KEYWORDS:
                rdefs = _auto_reaching_defs(cleaned, at_pos)
                if not rdefs:
                    return None
                alts: list[frozenset[str]] = []
                for dp, rhs in rdefs:
                    rhs_clean, _, _ = _strip_tree_casts_checked(
                        rhs.strip(),
                        plain_char_signed=plain_char_signed,
                        typedef_int_specs=typedef_int_specs,
                    )
                    # GetStringFromIndex returns shared decode storage; any intervening
                    # GetStringFromIndex overwrites its contents and invalidates the proof (4929330306).
                    if _extract_balanced_call_arg(rhs_clean, "GetStringFromIndex", dp) is not None:
                        if _cache_overwritten_between(dp, at_pos):
                            return None
                    sub = _resolve_str_payload_alternatives(rhs, dp, depth + 1)
                    if sub is None:
                        alts.append(frozenset((f"var:{cleaned}@{dp}",)))
                    else:
                        for s_alt in sub:
                            alts.append(s_alt | {f"var:{cleaned}@{dp}"})
                return alts if alts else None
            return None

        def _resolve_str_payload_keys(str_expr: str, at_pos: int, depth: int = 0) -> frozenset[str]:
            alts = _resolve_str_payload_alternatives(str_expr, at_pos, depth)
            if not alts:
                return frozenset()
            merged: set[str] = set()
            for alt in alts:
                merged.update(alt)
            return frozenset(merged)

        # Each sizing path is (measured_counts, extra_pad_px, pos, branch_guards, meas_positions, term_alts).
        _MAX_AUTO_PATHS = 32

        def _eval_proven_px_paths(
            expr_txt: str, at_pos: int, depth: int = 0
        ) -> list[
            tuple[
                dict[str, int],
                int,
                int,
                tuple[tuple[str, str], ...],
                tuple[int, ...],
                tuple[frozenset[str], ...],
            ]
        ] | None:
            """Return exact per-path (key_counts, extra_pad_px, def_pos, guards, meas_positions, term_alts) or None.

            Never unions alternative reaching definitions (4928851626), preserves exact
            measurement multiplicities so repeated draws fail closed (4928851793), binds
            every GetStringTextLen measurement site so font changes before drawing fail closed (4929607651),
            and keeps exact per-call term alternatives so dynamic tile counts validate against 1..255 (4932778315).
            """
            if depth > 8:
                return None
            cleaned, _, _ = _strip_tree_casts_checked(
                expr_txt.strip(),
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if not cleaned or cleaned == "<mutated>":
                return None
            terms = _split_top_level(cleaned, "+")
            base_guards = _enclosing_branch_guards(at_pos)
            # Start with one empty path and take Cartesian sum across additive terms.
            cur_paths: list[
                tuple[
                    dict[str, int],
                    int,
                    int,
                    tuple[tuple[str, str], ...],
                    tuple[int, ...],
                    tuple[frozenset[str], ...],
                ]
            ] = [({}, 0, at_pos, base_guards, (), ())]
            for term in terms:
                t_clean, _, _ = _strip_tree_casts_checked(
                    term.strip(),
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                len_arg = _extract_balanced_call_arg(t_clean, "GetStringTextLen", at_pos)
                if len_arg is not None:
                    arg_alts = _resolve_str_payload_alternatives(len_arg, at_pos)
                    if not arg_alts:
                        return None
                    next_paths = []
                    for kc, pad, ppos, pg, mp, ta in cur_paths:
                        new_mp = tuple(dict.fromkeys((*mp, at_pos)))
                        for alt in arg_alts:
                            new_kc = dict(kc)
                            for k in alt:
                                new_kc[k] = new_kc.get(k, 0) + 1
                            next_paths.append((new_kc, pad, ppos, pg, new_mp, (*ta, alt)))
                            if len(next_paths) > _MAX_AUTO_PATHS:
                                return None
                    cur_paths = next_paths
                    continue
                if len(_split_top_level(t_clean, "+")) >= 2:
                    sub_paths = _eval_proven_px_paths(t_clean, at_pos, depth + 1)
                    if sub_paths is None:
                        return None
                    next_paths = []
                    for kc, pad, ppos, pg, mp, ta in cur_paths:
                        for skc, spad, _spos, sg, smp, sta in sub_paths:
                            if not _branch_guards_compatible(pg, sg, ppos, _spos):
                                continue
                            new_kc = dict(kc)
                            for k, cnt in skc.items():
                                new_kc[k] = new_kc.get(k, 0) + cnt
                            merged_g = tuple(dict.fromkeys((*pg, *sg)))
                            merged_mp = tuple(dict.fromkeys((*mp, *smp)))
                            next_paths.append((
                                new_kc, pad + spad, min(ppos, _spos), merged_g, merged_mp, (*ta, *sta),
                            ))
                            if len(next_paths) > _MAX_AUTO_PATHS:
                                return None
                    if not next_paths:
                        return None
                    cur_paths = next_paths
                    continue
                lit_v = _parse_int_lit_simple(t_clean)
                if lit_v is not None and lit_v >= 0:
                    cur_paths = [(kc, pad + lit_v, ppos, pg, mp, ta) for kc, pad, ppos, pg, mp, ta in cur_paths]
                    continue
                if re.fullmatch(r"[A-Za-z_]\w*", t_clean) and t_clean not in _C_KEYWORDS:
                    rdefs = _auto_reaching_defs(t_clean, at_pos)
                    if not rdefs:
                        return None
                    var_paths: list[
                        tuple[
                            dict[str, int],
                            int,
                            int,
                            tuple[tuple[str, str], ...],
                            tuple[int, ...],
                            tuple[frozenset[str], ...],
                        ]
                    ] = []
                    for dp, rhs in rdefs:
                        d_paths = _eval_proven_px_paths(rhs, dp, depth + 1)
                        if d_paths is None:
                            return None
                        var_paths.extend(d_paths)
                        if len(var_paths) > _MAX_AUTO_PATHS:
                            return None
                    next_paths = []
                    for kc, pad, ppos, pg, mp, ta in cur_paths:
                        for vkc, vpad, vpos, vg, vmp, vta in var_paths:
                            if not _branch_guards_compatible(pg, vg, ppos, vpos):
                                continue
                            new_kc = dict(kc)
                            for k, cnt in vkc.items():
                                new_kc[k] = new_kc.get(k, 0) + cnt
                            merged_g = tuple(dict.fromkeys((*pg, *vg)))
                            merged_mp = tuple(dict.fromkeys((*mp, *vmp)))
                            next_paths.append((
                                new_kc, pad + vpad, min(ppos, vpos), merged_g, merged_mp, (*ta, *vta),
                            ))
                            if len(next_paths) > _MAX_AUTO_PATHS:
                                return None
                    if not next_paths:
                        return None
                    cur_paths = next_paths
                    continue
                return None
            return cur_paths

        def _eval_proven_tile_width(
            expr_txt: str, at_pos: int, depth: int = 0
        ) -> tuple[str, Any, str | None, str | None] | None:
            """Return ('auto_sized', paths, tile_var, px_var) or ('strlen_sized', alts, None, None) or None."""
            if depth > 8:
                return None
            cleaned, _, _ = _strip_tree_casts_checked(
                expr_txt.strip(),
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if not cleaned or cleaned == "<mutated>":
                return None
            sl_arg = _extract_balanced_call_arg(cleaned, "strlen", at_pos)
            if sl_arg is not None:
                # strlen(str) allocates byte_count * 8 px; carry to compiled-font width validation (4928851693).
                sl_alts = _resolve_str_payload_alternatives(sl_arg, at_pos)
                if not sl_alts or len(sl_alts) != 1:
                    return None
                return ("strlen_sized", sl_alts[0], None, None)
            if re.fullmatch(r"[A-Za-z_]\w*", cleaned) and cleaned not in _C_KEYWORDS:
                rdefs = _auto_reaching_defs(cleaned, at_pos)
                if not rdefs:
                    return None
                all_paths: list[tuple[Any, ...]] = []
                px_var: str | None = None
                for dp, rhs in rdefs:
                    rk = _eval_proven_tile_width(rhs, dp, depth + 1)
                    if rk is None or rk[0] != "auto_sized":
                        return None
                    all_paths.extend(rk[1])
                    if len(all_paths) > _MAX_AUTO_PATHS:
                        return None
                    if px_var is None:
                        px_var = rk[3]
                return ("auto_sized", all_paths, cleaned, px_var) if all_paths else None
            # Form 1: `(px_sum + C) >> 3` or `(px_sum + C) / 8` with C >= 7
            m_div = re.match(r"^(.*)\s*(>>|/)\s*(0x[0-9a-fA-F]+|\d+)[uUlL]*$", cleaned, re.DOTALL)
            if m_div:
                lhs_raw, op_div, rhs_lit = m_div.group(1).strip(), m_div.group(2), int(m_div.group(3), 0)
                if (op_div == ">>" and rhs_lit == 3) or (op_div == "/" and rhs_lit == 8):
                    lhs_clean, _, _ = _strip_tree_casts_checked(
                        lhs_raw,
                        plain_char_signed=plain_char_signed,
                        typedef_int_specs=typedef_int_specs,
                    )
                    terms = _split_top_level(lhs_clean, "+")
                    if len(terms) >= 2:
                        const_sum = 0
                        non_const: list[str] = []
                        ok_terms = True
                        for term in terms:
                            lit_v = _parse_int_lit_simple(term)
                            if lit_v is not None:
                                if lit_v < 0:
                                    ok_terms = False
                                    break
                                const_sum += lit_v
                            else:
                                non_const.append(term.strip())
                        if ok_terms and const_sum >= 7 and non_const:
                            px_expr = " + ".join(non_const)
                            paths = _eval_proven_px_paths(px_expr, at_pos, depth + 1)
                            if paths and all(bool(p[0]) for p in paths):
                                single_px = non_const[0] if (len(non_const) == 1 and re.fullmatch(r"[A-Za-z_]\w*", non_const[0])) else None
                                bonus = const_sum - 7
                                adj = [
                                    (kc, pad + bonus, ppos, pg, mp, ta, pad + const_sum, const_sum)
                                    for kc, pad, ppos, pg, mp, ta in paths
                                ]
                                return ("auto_sized", adj, None, single_px)
            # Form 2: `(px_sum >> 3) + C` or `(px_sum / 8) + C` with C >= 1
            sum_parts = _split_top_level(cleaned, "+")
            if len(sum_parts) >= 2:
                const_sum = 0
                div_parts: list[str] = []
                ok_p = True
                for p in sum_parts:
                    lv = _parse_int_lit_simple(p)
                    if lv is not None:
                        if lv < 0:
                            ok_p = False
                            break
                        const_sum += lv
                    else:
                        div_parts.append(p.strip())
                if ok_p and const_sum >= 1 and len(div_parts) == 1:
                    dp_clean, _, _ = _strip_tree_casts_checked(
                        div_parts[0],
                        plain_char_signed=plain_char_signed,
                        typedef_int_specs=typedef_int_specs,
                    )
                    m_d2 = re.match(r"^(.*)\s*(>>|/)\s*(0x[0-9a-fA-F]+|\d+)[uUlL]*$", dp_clean, re.DOTALL)
                    if m_d2:
                        op2, rhs2 = m_d2.group(2), int(m_d2.group(3), 0)
                        if (op2 == ">>" and rhs2 == 3) or (op2 == "/" and rhs2 == 8):
                            px_raw = m_d2.group(1).strip()
                            paths = _eval_proven_px_paths(px_raw, at_pos, depth + 1)
                            if paths and all(bool(p[0]) for p in paths):
                                single_px = px_raw if re.fullmatch(r"[A-Za-z_]\w*", px_raw) else None
                                bonus = (const_sum - 1) * 8
                                adj = [
                                    (kc, pad + bonus, ppos, pg, mp, ta, pad + const_sum * 8, const_sum * 8)
                                    for kc, pad, ppos, pg, mp, ta in paths
                                ]
                                return ("auto_sized", adj, None, single_px)
            return None

        text_alloc_events: list[tuple[int, str, int | str | tuple[Any, ...], bool, bool]] = []
        text_cursor_events: list[tuple[int, str, str, int | None, str | None, bool]] = []
        text_glyph_style_events: list[tuple[int, str]] = []
        known_text_handle_keys: set[str] = set()
        _TEXT_EVENT_RE = re.compile(
            r"\b("
            r"InitText|InitTextDb|InitSpriteText|ClearText|SpriteText_Clear|"
            r"SetTextFontGlyphs|InitTalkTextFont|InitSystemTextFont|InitTextFont|ResetText|SetTextFont|"
            r"Text_SetCursor|Text_SetParams|Text_Skip|"
            r"Text_DrawString|Text_AppendString|Text_DrawNumber|Text_DrawNumberOrSpace|"
            r"Text_DrawNumberOrBlank|Text_DrawCharacter|Text_DrawStringASCII|"
            r"Text_DrawCharacterAscii|Text_InsertDrawString|Text_InsertDrawNumberOrBlank|"
            r"PutDrawText|PutDrawTextCentered"
            r")\s*\("
        )
        for th_m, th_open, th_close in _iter_engine_call_matches(
            _TEXT_EVENT_RE,
            block,
            masked_block,
            is_shadowed=_is_callee_shadowed,
        ):
            th_fn = th_m.group(1)
            th_args = _split_top_level(block[th_open + 1 : th_close], ",")
            if th_fn == "InitTalkTextFont":
                text_glyph_style_events.append((th_m.start(), "talk"))
                continue
            if th_fn in ("InitSystemTextFont", "InitTextFont", "ResetText"):
                text_glyph_style_events.append((th_m.start(), "system"))
                continue
            if th_fn == "SetTextFont":
                if not th_args:
                    text_glyph_style_events.append((th_m.start(), "both"))
                elif _is_null_text_handle(th_args[0]):
                    def_styles = tu_font_styles.get("__default__", {"system"})
                    if def_styles == {"talk"}:
                        text_glyph_style_events.append((th_m.start(), "talk"))
                    elif def_styles <= {"system"}:
                        text_glyph_style_events.append((th_m.start(), "system"))
                    else:
                        text_glyph_style_events.append((th_m.start(), "both"))
                else:
                    fk = _norm_text_handle(th_args[0])
                    f_styles = tu_font_styles.get(fk)
                    if f_styles == {"system"}:
                        text_glyph_style_events.append((th_m.start(), "system"))
                    elif f_styles == {"talk"}:
                        text_glyph_style_events.append((th_m.start(), "talk"))
                    else:
                        text_glyph_style_events.append((th_m.start(), "both"))
                continue
            if not th_args:
                continue
            if th_fn == "SetTextFontGlyphs":
                gval = _parse_int_lit_simple(th_args[0])
                if gval == 1:
                    text_glyph_style_events.append((th_m.start(), "talk"))
                elif gval == 0:
                    text_glyph_style_events.append((th_m.start(), "system"))
                else:
                    text_glyph_style_events.append((th_m.start(), "both"))
                continue
            if th_fn == "PutDrawText" and _is_null_text_handle(th_args[0]):
                continue
            hkeys = _resolve_text_handle_keys(th_args[0], th_m.start())
            if not hkeys:
                continue
            for _hk in hkeys:
                if _hk != "<unresolved_alias>":
                    known_text_handle_keys.add(_hk)
            is_must_target = len(hkeys) == 1 and hkeys[0] != "<unresolved_alias>"
            for hkey in hkeys:
                if th_fn in ("InitText", "InitTextDb") and len(th_args) >= 2:
                    tw = _parse_int_lit_simple(th_args[1])
                    if tw is not None:
                        # Text.tile_width is u8 (include/fontgrp.h); reject widths outside 1..255 (4929607766).
                        alloc_val: int | str | tuple[Any, ...] = (tw * 8) if (1 <= tw <= 255) else -1
                    else:
                        auto_info = _eval_proven_tile_width(th_args[1], th_m.start())
                        if auto_info is not None:
                            alloc_val = auto_info
                        else:
                            alloc_val = "unresolved"
                    text_alloc_events.append((th_m.start(), hkey, alloc_val, is_must_target, True))
                    text_cursor_events.append((th_m.start(), hkey, "set", 0, None, is_must_target))
                elif th_fn == "InitSpriteText":
                    # InitSpriteText sets th->tile_width = 32 (256 px, src/fontgrp.c, 4928112773).
                    text_alloc_events.append((th_m.start(), hkey, 256, is_must_target, True))
                    text_cursor_events.append((th_m.start(), hkey, "set", 0, None, is_must_target))
                elif th_fn in ("ClearText", "SpriteText_Clear"):
                    text_cursor_events.append((th_m.start(), hkey, "set", 0, None, is_must_target))
                elif th_fn in ("Text_SetCursor", "Text_SetParams") and len(th_args) >= 2:
                    cx = _parse_int_lit_simple(th_args[1])
                    text_cursor_events.append((th_m.start(), hkey, "set" if cx is not None else "unknown", cx, th_args[1].strip(), is_must_target))
                elif th_fn == "Text_Skip" and len(th_args) >= 2:
                    dx = _parse_int_lit_simple(th_args[1])
                    text_cursor_events.append((th_m.start(), hkey, "add" if dx is not None else "unknown", dx, th_args[1].strip(), is_must_target))
                elif th_fn in _TEXT_DRAW_ADVANCE_FNS:
                    draw_s_arg = None
                    if th_fn in ("Text_DrawString", "Text_DrawStringASCII", "Text_AppendString") and len(th_args) >= 2:
                        draw_s_arg = th_args[1].strip()
                    elif th_fn == "Text_InsertDrawString" and len(th_args) >= 4:
                        draw_s_arg = th_args[3].strip()
                    elif th_fn == "PutDrawText" and len(th_args) >= 6:
                        draw_s_arg = th_args[5].strip()
                    elif th_fn == "PutDrawTextCentered" and len(th_args) >= 4:
                        draw_s_arg = th_args[3].strip()
                    text_cursor_events.append((th_m.start(), hkey, "draw", None, draw_s_arg, is_must_target))

        # Track typed direct and alias-based writes to `struct Text.x` and `struct Text.tile_width`
        # (including compound ops, ++/--, struct initializers, and whole-struct copies) so direct
        # stores enforce the exact same bounds as Text_SetCursor / Text_Skip / InitText and
        # non-constant mutations fail closed (4935805047).
        def _is_text_struct_type_key(tkey: str) -> bool:
            if disp_map.get(tkey, tkey) != "Text":
                return False
            members = ordered_map.get(tkey)
            if members is not None:
                mnames = {mn for mn, _ in members}
                return "x" in mnames and "tile_width" in mnames
            return True

        def _resolve_expr_struct_type_keys(
            raw_expr: str, at_pos: int, depth: int = 0
        ) -> list[str]:
            if depth > 6:
                return []
            s = raw_expr.strip()
            if not s:
                return []
            # Respect explicit casts to `struct Text` (e.g. `((struct Text *)vp)->x = 200`).
            m_cast_tag = re.match(
                r"^\(\s*(?:(?:const|volatile|restrict)\s+)*struct\s+([A-Za-z_]\w*)\s*(?:\*\s*)*\)",
                s,
            )
            if m_cast_tag is not None:
                return _resolve_dwarf_type_keys(caller_fn, None, m_cast_tag.group(1))
            cleaned_e, _, _ = _strip_tree_casts_checked(
                s,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if not cleaned_e:
                return []
            tern_e = _split_top_level_ternary(cleaned_e)
            if tern_e is not None:
                t_out: list[str] = []
                for arm in tern_e:
                    for tk in _resolve_expr_struct_type_keys(arm, at_pos, depth + 1):
                        if tk not in t_out:
                            t_out.append(tk)
                return t_out
            norm_e = _strip_outer_parens(re.sub(r"\s+", "", cleaned_e))
            if not norm_e:
                return []
            if norm_e.startswith(("&", "*")):
                inner_e = _strip_outer_parens(norm_e[1:])
                b_chk, st_chk = _split_postfix_chain(inner_e)
                if not st_chk:
                    return _resolve_expr_struct_type_keys(inner_e, at_pos, depth + 1)
                norm_e = inner_e
            base_e, steps_e = _split_postfix_chain(norm_e)
            if not base_e:
                return []
            base_types: list[str] = []
            if base_e.startswith(("&", "*")):
                base_types = _resolve_expr_struct_type_keys(base_e[1:], at_pos, depth + 1)
            else:
                m_fcall = re.match(r"^([A-Za-z_]\w*)\s*\(", base_e)
                if m_fcall is not None and _matching_paren(base_e, m_fcall.end() - 1) == len(base_e) - 1:
                    fn_c = m_fcall.group(1)
                    base_types = list(var_types_map.get((None, f"__fnret__:{fn_c}"), ()))
                    if not base_types and fn_c in func_ret_structs:
                        base_types = _resolve_dwarf_type_keys(caller_fn, None, func_ret_structs[fn_c])
                else:
                    off_e = _split_top_level_byte_offset(base_e)
                    if off_e is not None:
                        base_types = _resolve_expr_struct_type_keys(off_e[0], at_pos, depth + 1)
                    else:
                        m_arith = re.match(r"^([A-Za-z_]\w*)[+-]", base_e)
                        if m_arith is not None and not base_e[m_arith.end() - 1 :].startswith("->"):
                            base_types = _resolve_local_struct(at_pos, m_arith.group(1))
                        elif re.fullmatch(r"[A-Za-z_]\w*", base_e):
                            base_types = _resolve_local_struct(at_pos, base_e)
                            if not base_types:
                                for ap_t, t_alias in _reaching_ptr_aliases(base_e, at_pos):
                                    if t_alias not in ("<mutated>", "<unresolved_alias>"):
                                        for tk in _resolve_expr_struct_type_keys(t_alias, ap_t, depth + 1):
                                            if tk not in base_types:
                                                base_types.append(tk)
            cur_types = list(base_types)
            for op_s, arg_s in steps_e:
                if op_s == "[":
                    continue
                next_types: list[str] = []
                for tk in cur_types:
                    ni = nested_types.get((tk, arg_s))
                    if ni is not None:
                        if ni[0] not in next_types:
                            next_types.append(ni[0])
                        continue
                    # Also step through anonymous struct/union members.
                    _q_anon = [tk]
                    _seen_a: set[str] = {tk}
                    while _q_anon:
                        _atk = _q_anon.pop(0)
                        for _an_name, _an_tkey, _an_dims in anon_struct_map.get(_atk, ()):
                            ni_a = nested_types.get((_an_tkey, arg_s))
                            if ni_a is not None and ni_a[0] not in next_types:
                                next_types.append(ni_a[0])
                            if _an_tkey not in _seen_a:
                                _seen_a.add(_an_tkey)
                                _q_anon.append(_an_tkey)
                cur_types = next_types
                if not cur_types:
                    break
            return cur_types

        def _is_text_struct_receiver(
            raw_recv: str, at_pos: int, resolved_hkeys: Sequence[str]
        ) -> bool:
            tkeys = _resolve_expr_struct_type_keys(raw_recv, at_pos)
            if tkeys:
                return any(_is_text_struct_type_key(tk) for tk in tkeys)
            if re.search(r"\bstruct\s+Text\b", raw_recv):
                return True
            return any(
                hk != "<unresolved_alias>" and hk in known_text_handle_keys
                for hk in resolved_hkeys
            )

        def _eval_text_field_rhs_ints(
            rhs_raw: str, at_pos: int, *, u8_mask: bool = True, depth: int = 0
        ) -> list[int] | None:
            if depth > 6:
                return None
            cleaned_r, l_casts_r, unres_r = _strip_tree_casts_checked(
                rhs_raw.strip(),
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if not cleaned_r:
                return None
            # Handle chained assignment `p->x = th.x = 50` by evaluating inner RHS.
            ch_assign = _split_top_level_assignment(cleaned_r)
            if ch_assign is not None:
                _clhs, _cop, _crhs = ch_assign
                if _cop != "=":
                    return None
                return _eval_text_field_rhs_ints(_crhs, at_pos, u8_mask=u8_mask, depth=depth + 1)
            tern_r = _split_top_level_ternary(cleaned_r)
            if tern_r is not None:
                v0 = _eval_text_field_rhs_ints(tern_r[0], at_pos, u8_mask=u8_mask, depth=depth + 1)
                v1 = _eval_text_field_rhs_ints(tern_r[1], at_pos, u8_mask=u8_mask, depth=depth + 1)
                if v0 is None or v1 is None:
                    return None
                out_v = list(v0)
                for item_v in v1:
                    if item_v not in out_v:
                        out_v.append(item_v)
                return out_v
            if not unres_r and _INT_LITERAL_RE.fullmatch(cleaned_r):
                val = _apply_c_int_casts(int(cleaned_r, 0), l_casts_r)
                return [(val & 0xFF) if u8_mask else val]
            # Handle simple constant additive sums like `200 + 12`.
            add_parts = _split_top_level(cleaned_r, "+")
            if not unres_r and len(add_parts) >= 2:
                p_vals = [_parse_int_lit_simple(pt) for pt in add_parts]
                if all(pv is not None for pv in p_vals):
                    tot = _apply_c_int_casts(sum(pv for pv in p_vals if pv is not None), l_casts_r)
                    return [(tot & 0xFF) if u8_mask else tot]
            return None

        def _match_self_add_const(
            rhs_raw: str, lhs_hkey: str, field_name: str, at_pos: int
        ) -> int | None:
            """Recognize GCC -fdump-tree-original `th.x = th.x + C` lowering of `th.x += C`."""
            cleaned_r, _, _ = _strip_tree_casts_checked(
                rhs_raw.strip(),
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            add_parts = _split_top_level(cleaned_r, "+")
            if len(add_parts) != 2:
                return None
            for p_self, p_const in ((add_parts[0], add_parts[1]), (add_parts[1], add_parts[0])):
                c_val = _parse_int_lit_simple(p_const)
                if c_val is None or not (0 <= c_val <= 255):
                    continue
                s_clean, _, _ = _strip_tree_casts_checked(
                    p_self.strip(),
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                m_sf = re.search(rf"(?:(\.)|(->))\s*{re.escape(field_name)}\s*$", s_clean)
                if m_sf is None:
                    continue
                s_recv = s_clean[: m_sf.start()].strip()
                if not s_recv:
                    continue
                s_ptr = f"&({s_recv})" if m_sf.group(1) == "." else s_recv
                s_hkeys = _resolve_text_handle_keys(s_ptr, at_pos)
                if len(s_hkeys) == 1 and s_hkeys[0] == lhs_hkey:
                    return c_val
            return None

        def _expand_write_targets(hkeys: Sequence[str]) -> list[tuple[str, bool]]:
            is_single_concrete = (
                len(hkeys) == 1
                and hkeys[0] != "<unresolved_alias>"
                and _dynamic_text_handle_base(hkeys[0]) is None
            )
            targets: list[tuple[str, bool]] = []
            seen_t: set[tuple[str, bool]] = set()
            for hk in hkeys:
                dyn_b = _dynamic_text_handle_base(hk)
                if dyn_b is not None:
                    pair_d = (f"<dyn_base>:{dyn_b}", False)
                    if pair_d not in seen_t:
                        seen_t.add(pair_d)
                        targets.append(pair_d)
                pair_k = (hk, is_single_concrete)
                if pair_k not in seen_t:
                    seen_t.add(pair_k)
                    targets.append(pair_k)
            return targets

        for _fm in _TEXT_FIELD_WRITE_RE.finditer(masked_block):
            if _fn_body_open != -1 and _fm.start() <= _fn_body_open:
                continue
            _f_ls = masked_block.rfind("\n", 0, _fm.start()) + 1
            if _f_ls == 0 or masked_block[_f_ls : _fm.start()].lstrip().startswith(";;"):
                continue
            _lhs_info = _extract_member_lhs_receiver(masked_block, block, _fm.start())
            if _lhs_info is None:
                continue
            _recv_start, _raw_recv = _lhs_info
            _field_nm = _fm.group(3)
            _recv_ptr = f"&({_raw_recv})" if _fm.group(1) == "." else _raw_recv
            _after_idx = _fm.end()
            while _after_idx < len(masked_block) and masked_block[_after_idx].isspace():
                _after_idx += 1
            _tail_str = masked_block[_after_idx:]
            _m_aop = _TEXT_ASSIGN_OP_RE.match(_tail_str)
            _post_inc = _tail_str[:2] if _tail_str.startswith(("++", "--")) else None
            _pre_txt = masked_block[_f_ls:_recv_start].rstrip()
            _pre_inc = _pre_txt[-2:] if _pre_txt.endswith(("++", "--")) else None
            if _m_aop is None and _post_inc is None and _pre_inc is None:
                continue
            _fhkeys = _resolve_text_handle_keys(_recv_ptr, _fm.start())
            if not _fhkeys or not _is_text_struct_receiver(_raw_recv, _fm.start(), _fhkeys):
                continue
            for _hk in _fhkeys:
                if _hk != "<unresolved_alias>":
                    known_text_handle_keys.add(_hk)
            _wtargets = _expand_write_targets(_fhkeys)
            if _m_aop is not None:
                _aop = _m_aop.group(1)
                _rhs_info = _extract_assign_rhs(masked_block, block, _after_idx + len(_aop))
                if _rhs_info is None:
                    for _thk, _tmust in _wtargets:
                        if _field_nm == "x":
                            text_cursor_events.append((_fm.start(), _thk, "unknown", None, None, _tmust))
                        else:
                            text_alloc_events.append((_fm.start(), _thk, "unresolved", _tmust, False))
                    continue
                _rhs_raw, _ = _rhs_info
                if _field_nm == "x":
                    if _aop == "=":
                        _rvals = _eval_text_field_rhs_ints(_rhs_raw, _fm.start(), u8_mask=True)
                        if _rvals is not None:
                            _worst_x = max(_rvals)
                            for _thk, _tmust in _wtargets:
                                text_cursor_events.append((_fm.start(), _thk, "set", _worst_x, _rhs_raw, _tmust))
                        else:
                            _single_hk = (
                                _fhkeys[0]
                                if (len(_fhkeys) == 1 and _fhkeys[0] != "<unresolved_alias>")
                                else None
                            )
                            _self_dx = (
                                _match_self_add_const(_rhs_raw, _single_hk, "x", _fm.start())
                                if _single_hk is not None
                                else None
                            )
                            if _self_dx is not None:
                                for _thk, _tmust in _wtargets:
                                    text_cursor_events.append((_fm.start(), _thk, "add", _self_dx, _rhs_raw, _tmust))
                            else:
                                for _thk, _tmust in _wtargets:
                                    text_cursor_events.append((_fm.start(), _thk, "unknown", None, _rhs_raw, _tmust))
                    elif _aop == "+=":
                        _rvals = _eval_text_field_rhs_ints(_rhs_raw, _fm.start(), u8_mask=False)
                        if _rvals is not None and all(0 <= _v <= 255 for _v in _rvals):
                            _worst_dx = max(_rvals)
                            for _thk, _tmust in _wtargets:
                                text_cursor_events.append((_fm.start(), _thk, "add", _worst_dx, _rhs_raw, _tmust))
                        else:
                            for _thk, _tmust in _wtargets:
                                text_cursor_events.append((_fm.start(), _thk, "unknown", None, _rhs_raw, _tmust))
                    else:
                        for _thk, _tmust in _wtargets:
                            text_cursor_events.append((_fm.start(), _thk, "unknown", None, _rhs_raw, _tmust))
                else:  # tile_width
                    if _aop == "=":
                        _rvals = _eval_text_field_rhs_ints(_rhs_raw, _fm.start(), u8_mask=True)
                        if _rvals is not None:
                            _tw_alloc: int | str | tuple[Any, ...] = (
                                min(_v * 8 for _v in _rvals)
                                if all(1 <= _v <= 255 for _v in _rvals)
                                else -1
                            )
                        else:
                            _auto_tw = _eval_proven_tile_width(_rhs_raw, _fm.start())
                            _tw_alloc = _auto_tw if _auto_tw is not None else "unresolved"
                        for _thk, _tmust in _wtargets:
                            text_alloc_events.append((_fm.start(), _thk, _tw_alloc, _tmust, False))
                    else:
                        for _thk, _tmust in _wtargets:
                            text_alloc_events.append((_fm.start(), _thk, "unresolved", _tmust, False))
            else:
                _inc_op = _post_inc or _pre_inc
                if _field_nm == "x":
                    if _inc_op == "++":
                        for _thk, _tmust in _wtargets:
                            text_cursor_events.append((_fm.start(), _thk, "add", 1, None, _tmust))
                    else:
                        for _thk, _tmust in _wtargets:
                            text_cursor_events.append((_fm.start(), _thk, "unknown", None, None, _tmust))
                else:
                    for _thk, _tmust in _wtargets:
                        text_alloc_events.append((_fm.start(), _thk, "unresolved", _tmust, False))

        # Local `struct Text` aggregate initializers (`struct Text th = { .x = 12, .tile_width = 2 };`).
        for _init_pos, _ivname, _itkeys, _ibrace, _idims in pending_struct_inits:
            if _idims or not any(_is_text_struct_type_key(_tk) for _tk in _itkeys):
                continue
            _ihkey = _qualify_shadowed_object_base(f"&{_ivname}", _init_pos)
            known_text_handle_keys.add(_ihkey)
            _ibody = _ibrace[1:-1].strip()
            _init_parts = [p.strip() for p in _split_top_level(_ibody, ",") if p.strip()]
            _has_desig = any(p.startswith(".") for p in _init_parts)
            _init_alloc_v: int | str | tuple[Any, ...] = -1
            _init_cx_kind = "set"
            _init_cx_val: int | None = 0
            if _init_parts and not _has_desig:
                if len(_init_parts) == 1 and _parse_int_lit_simple(_init_parts[0]) == 0:
                    _init_alloc_v = -1
                    _init_cx_val = 0
                else:
                    # Positional struct Text: { chr_position, x, colorId, tile_width, ... }
                    if len(_init_parts) > 1:
                        _pxv = _eval_text_field_rhs_ints(_init_parts[1], _init_pos, u8_mask=True)
                        if _pxv is not None:
                            _init_cx_val = max(_pxv)
                        else:
                            _init_cx_kind, _init_cx_val = "unknown", None
                    if len(_init_parts) > 3:
                        _ptw = _eval_text_field_rhs_ints(_init_parts[3], _init_pos, u8_mask=True)
                        if _ptw is not None:
                            _init_alloc_v = (
                                min(_v * 8 for _v in _ptw)
                                if all(1 <= _v <= 255 for _v in _ptw)
                                else -1
                            )
                        else:
                            _init_alloc_v = "unresolved"
            else:
                for _ip in _init_parts:
                    _dm = re.match(r"^\.\s*([A-Za-z_]\w*)\s*=\s*(.*)$", _ip, re.DOTALL)
                    if _dm is None:
                        continue
                    _dfn, _drhs = _dm.group(1), _dm.group(2).strip()
                    if _dfn == "x":
                        _dxv = _eval_text_field_rhs_ints(_drhs, _init_pos, u8_mask=True)
                        if _dxv is not None:
                            _init_cx_val = max(_dxv)
                        else:
                            _init_cx_kind, _init_cx_val = "unknown", None
                    elif _dfn == "tile_width":
                        _dtw = _eval_text_field_rhs_ints(_drhs, _init_pos, u8_mask=True)
                        if _dtw is not None:
                            _init_alloc_v = (
                                min(_v * 8 for _v in _dtw)
                                if all(1 <= _v <= 255 for _v in _dtw)
                                else -1
                            )
                        else:
                            _auto_itw = _eval_proven_tile_width(_drhs, _init_pos)
                            _init_alloc_v = _auto_itw if _auto_itw is not None else "unresolved"
            text_alloc_events.append((_init_pos, _ihkey, _init_alloc_v, True, True))
            text_cursor_events.append((_init_pos, _ihkey, _init_cx_kind, _init_cx_val, None, True))

        # Whole-struct `struct Text` value copies (`th = other;`, `*p = other;`, `h.text = other;`)
        # overwrite both `tile_width` and `x`; fail closed by invalidating both bounds.
        def _is_embedded_text_member_lval(raw_lhs: str, at_pos: int) -> bool:
            norm_l = _strip_outer_parens(re.sub(r"\s+", "", raw_lhs))
            base_l, steps_l = _split_postfix_chain(norm_l)
            if not steps_l:
                return False
            last_op, last_arg = steps_l[-1]
            if last_op == "[":
                tkeys_l = _resolve_expr_struct_type_keys(raw_lhs, at_pos)
                return any(_is_text_struct_type_key(tk) for tk in tkeys_l)
            if last_arg in ("x", "tile_width"):
                return False
            parent_expr = _format_postfix_chain(base_l, steps_l[:-1])
            parent_tkeys = _resolve_expr_struct_type_keys(parent_expr, at_pos)
            for ptk in parent_tkeys:
                for mn, minfo in ordered_map.get(ptk, ()):
                    if mn == last_arg and minfo is not None and _is_text_struct_type_key(minfo[0]):
                        return True
            return False

        for _wam in _STMT_ASSIGN_RE.finditer(masked_block):
            if _fn_body_open != -1 and _wam.start(1) <= _fn_body_open:
                continue
            _wvar = _wam.group(1)
            if _wvar in _C_KEYWORDS:
                continue
            _wls = masked_block.rfind("\n", 0, _wam.start(1)) + 1
            _wpre = masked_block[_wls : _wam.start(1)].lstrip()
            if _wls == 0 or _wpre.startswith((";;", "struct ", "union ", "const ", "static ", "typedef ", "extern ")):
                continue
            _wpos = _wam.start(1)
            if re.search(r"(?:^|[;{},()])\s*\*\s*$", _wpre):
                # Deref copy `*p = other;` (never a typedef pointer declaration `MyText *p = &th;`).
                _wtkeys = _resolve_local_struct(_wpos, _wvar)
                if not any(_is_text_struct_type_key(tk) for tk in _wtkeys):
                    continue
                _psz = _ptr_elem_byte_size(_wvar)
                if _psz is not None and _psz != 8:
                    continue
                _whkeys = _resolve_text_handle_keys(_wvar, _wpos)
            elif not _wpre or _wpre.rstrip().endswith((";", "{", "}", ",", ")", ":")):
                # Plain value copy `th = other;` (skip declarations and pointer vars like `p = &th;`).
                if (
                    (caller_fn, _wvar) in dwarf_ptr_sizes_map
                    or (None, _wvar) in dwarf_ptr_sizes_map
                    or _resolve_ident_key(_wpos, _wvar) in scope_ptr_elem_specs
                ):
                    continue
                _wtkeys = _resolve_local_struct(_wpos, _wvar)
                if not any(_is_text_struct_type_key(tk) for tk in _wtkeys):
                    continue
                _whkeys = _resolve_text_handle_keys(f"&{_wvar}", _wpos)
            else:
                continue
            for _thk, _tmust in _expand_write_targets(_whkeys):
                text_alloc_events.append((_wpos, _thk, "unresolved", _tmust, False))
                text_cursor_events.append((_wpos, _thk, "unknown", None, None, _tmust))

        for _wmam in _MEMBER_PTR_ASSIGN_RE.finditer(masked_block):
            if _fn_body_open != -1 and _wmam.start(1) <= _fn_body_open:
                continue
            _wmlhs = _wmam.group(1).strip()
            _wmpos = _wmam.start(1)
            if not _is_embedded_text_member_lval(_wmlhs, _wmpos):
                continue
            _wmhkeys = _resolve_text_handle_keys(f"&({_wmlhs})", _wmpos)
            for _thk, _tmust in _expand_write_targets(_wmhkeys):
                text_alloc_events.append((_wmpos, _thk, "unresolved", _tmust, False))
                text_cursor_events.append((_wmpos, _thk, "unknown", None, None, _tmust))

        text_alloc_events.sort(key=lambda item: item[0])
        text_cursor_events.sort(key=lambda item: item[0])

        # Record compiled fixed-width surface allocations and CJK width-resolver calls
        # from the AST so compiled admission enforces real allocations without raw-source
        # spelling anchors (4934910024).
        _fw_surface = _FIXED_WIDTH_SURFACE_ALLOC_FNS.get(caller_fn)
        if _fw_surface is not None:
            _fw_allocs: list[int | str] = []
            for _apos, _ahkey, _apx, _amust, _aresets in text_alloc_events:
                if not _matches_fixed_width_surface_handle(_fw_surface, _ahkey):
                    continue
                if isinstance(_apx, int):
                    _fw_allocs.append(_apx)
                else:
                    _fw_allocs.append("unresolved")
            fixed_width_surface_allocations[_fw_surface] = {
                "function": caller_fn,
                "allocations": _fw_allocs,
            }
        for _rm, _ropen, _rclose in _iter_engine_call_matches(
            _FIXED_WIDTH_SURFACE_RESOLVER_RE,
            block,
            masked_block,
            is_shadowed=_is_callee_shadowed,
        ):
            _r_api = _rm.group(1)
            _r_args = _split_top_level(block[_ropen + 1 : _rclose], ",")
            _r_max_px = _parse_int_lit_simple(_r_args[1]) if len(_r_args) >= 2 else None
            fixed_width_surface_resolvers.append({
                "surface": _FIXED_WIDTH_SURFACE_RESOLVER_APIS[_r_api],
                "api": _r_api,
                "caller": caller_fn,
                "max_pixels": _r_max_px,
            })

        def _parse_centered_pos_width(
            expr_txt: str, at_pos: int | None = None
        ) -> tuple[int, int, str] | None:
            """Recognize [base_x +] (cast)GetStringTextCenteredPos(width, str) -> (base_x, width, str_expr)."""
            if at_pos is not None and _is_callee_shadowed(at_pos, "GetStringTextCenteredPos"):
                return None
            cleaned, _, _ = _strip_tree_casts_checked(
                expr_txt.strip(),
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            m_cp = re.match(r"^GetStringTextCenteredPos\s*\((.*)\)$", cleaned, re.DOTALL)
            if m_cp:
                cp_args = _split_top_level(m_cp.group(1), ",")
                if len(cp_args) >= 2:
                    w = _parse_int_lit_simple(cp_args[0])
                    if w is not None:
                        return (0, w, cp_args[1].strip())
                return None
            # Also handle `base_x + (cast)GetStringTextCenteredPos(width, str)` or reversed sum.
            sum_parts = _split_top_level(cleaned, "+")
            if len(sum_parts) == 2:
                for p_base, p_call in ((sum_parts[0], sum_parts[1]), (sum_parts[1], sum_parts[0])):
                    b_val = _parse_int_lit_simple(p_base)
                    if b_val is None:
                        continue
                    c_clean, _, _ = _strip_tree_casts_checked(
                        p_call.strip(),
                        plain_char_signed=plain_char_signed,
                        typedef_int_specs=typedef_int_specs,
                    )
                    m_sub = re.match(r"^GetStringTextCenteredPos\s*\((.*)\)$", c_clean, re.DOTALL)
                    if m_sub:
                        cp_args = _split_top_level(m_sub.group(1), ",")
                        if len(cp_args) >= 2:
                            w = _parse_int_lit_simple(cp_args[0])
                            if w is not None:
                                return (b_val, w, cp_args[1].strip())
            return None

        def _centered_str_matches_drawn(
            centered_str_expr: str,
            draw_str_expr: str | None,
            at_pos: int,
        ) -> bool:
            """Require GetStringTextCenteredPos's measured string to match the drawn payload (4928851751)."""
            if not draw_str_expr or not centered_str_expr:
                return False
            c_clean, _, _ = _strip_tree_casts_checked(
                centered_str_expr.strip(),
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            d_clean, _, _ = _strip_tree_casts_checked(
                draw_str_expr.strip(),
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if not c_clean or not d_clean or c_clean.startswith('"'):
                return False
            if re.sub(r"\s+", "", c_clean) == re.sub(r"\s+", "", d_clean):
                return True
            c_alts = _resolve_str_payload_alternatives(c_clean, at_pos)
            d_alts = _resolve_str_payload_alternatives(d_clean, at_pos)
            if c_alts and d_alts and len(c_alts) == 1 and len(d_alts) == 1:
                return bool(c_alts[0] & d_alts[0])
            return False

        def _is_disjoint_if_else(ev_pos: int, target_pos: int) -> bool:
            """Return True when ev_pos is inside a closed `if (...) { ... }` block whose `else` encloses target_pos."""
            return _scalar_is_disjoint_if_else(ev_pos, target_pos)

        def _event_dominates(ev_pos: int, target_pos: int) -> bool:
            """Return True only when ev_pos unconditionally executes on every path to target_pos."""
            if ev_pos >= target_pos:
                return False
            ev_sc = _enclosing_scopes(scopes, ev_pos)
            tgt_sc = _enclosing_scopes(scopes, target_pos)
            # _enclosing_scopes returns innermost-first, so an ancestor scope is a suffix (4926577821).
            if len(ev_sc) > len(tgt_sc) or ev_sc != tgt_sc[len(tgt_sc) - len(ev_sc) :]:
                return False
            ev_stmt_start = _full_expr_span_at(ev_pos)[0]
            prefix = masked_block[ev_stmt_start:ev_pos]
            if _DOM_COND_PREFIX_RE.search(prefix):
                return False
            between = masked_block[ev_pos:target_pos]
            # Any label (C label or GCC <D.xxxx>:) between ev_pos and target_pos allows
            # a jump (goto/switch/loop back-edge) to bypass ev_pos (4926577756).
            if _DOM_LABEL_RE.search(between):
                return False
            if _DOM_CASE_DEFAULT_RE.search(between):
                return False
            if _DOM_CASE_DEFAULT_RE.search(prefix):
                if _DOM_BREAK_EXIT_RE.search(between):
                    return False
            return True

        # Sentinels returned by _enclosing_call_pixel_cap when a tracked Text handle
        # has an unproven cursor position or an unresolved InitText/InitTextDb width (4926868191).
        _UNKNOWN_TEXT_CURSOR_SENTINEL = -2000000
        _UNKNOWN_TEXT_ALLOC_SENTINEL = -3000000
        _STRLEN_SIZED_SENTINEL = -4000000

        def _reaching_glyph_styles(enc_pos: int) -> tuple[str, ...]:
            styles: set[str] = {"system"}
            for gpos, gkind in text_glyph_style_events:
                if gpos >= enc_pos:
                    continue
                if _is_disjoint_if_else(gpos, enc_pos):
                    continue
                if gkind == "both":
                    styles = {"system", "talk"}
                elif _event_dominates(gpos, enc_pos):
                    styles = {gkind}
                else:
                    styles.add(gkind)
            return tuple(sorted(styles))

        def _event_targets_handle(ev_hkey: str, hkey: str) -> bool:
            if ev_hkey == hkey or ev_hkey == "<unresolved_alias>":
                return True
            if ev_hkey.startswith("<dyn_base>:"):
                return _handle_matches_dynamic_base(hkey, ev_hkey[11:])
            return False

        def _resolve_handle_capacity(
            hkeys: Sequence[str],
            enc_pos: int,
            *,
            explicit_x_expr: str | None,
            has_explicit_x: bool,
            draw_str_expr: str | None = None,
            centered_width_px: int | None = None,
            synthetic_allocs: Sequence[tuple[int, int | str | tuple[Any, ...]]] | None = None,
            enc_close: int | None = None,
        ) -> tuple[int | None, list[dict[str, Any]]]:
            eff_end = enc_close if (enc_close is not None and enc_close > enc_pos) else enc_pos
            explicit_x = _parse_int_lit_simple(explicit_x_expr) if (has_explicit_x and explicit_x_expr is not None) else None
            centered_spec = (
                _parse_centered_pos_width(explicit_x_expr, enc_pos)
                if (has_explicit_x and explicit_x is None and explicit_x_expr is not None)
                else None
            )
            if has_explicit_x and explicit_x is not None and (explicit_x < 0 or explicit_x > _TEXT_CURSOR_MAX):
                return -1, []
            if has_explicit_x and centered_spec is not None and (centered_spec[0] < 0 or centered_spec[1] < 0):
                return -1, []
            drawn_alts = (
                _resolve_str_payload_alternatives(draw_str_expr, enc_pos)
                if draw_str_expr is not None
                else None
            )

            def _is_proven_auto_centering_cursor(
                cur_expr: str | None, at_p: int, tile_var: str | None, px_var: str | None
            ) -> bool:
                """Recognize `xcursor = (tile_var * 8 - px_var) >> 1` (src/banim-ekrpopup.c:176)."""
                if not cur_expr or not tile_var or not px_var:
                    return False
                c_clean, _, _ = _strip_tree_casts_checked(
                    cur_expr.strip(),
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                if re.fullmatch(r"[A-Za-z_]\w*", c_clean) and c_clean not in _C_KEYWORDS:
                    rdefs = _auto_reaching_defs(c_clean, at_p)
                    return bool(rdefs) and all(
                        _is_proven_auto_centering_cursor(rhs, dp, tile_var, px_var) for dp, rhs in rdefs
                    )
                pat = (
                    rf"^\s*\(?\s*{re.escape(tile_var)}\s*\*\s*8\s*-\s*{re.escape(px_var)}\s*\)?\s*"
                    rf"(?:>>\s*1|/\s*2)\s*$"
                )
                return re.fullmatch(pat, c_clean) is not None

            def _resolve_auto_term_key(alt: frozenset[str]) -> str | None:
                msg_ks = sorted(k for k in alt if k.startswith("msg:"))
                if len(msg_ks) == 1:
                    return msg_ks[0]
                if "helper:GetItemNameWithArticle" in alt:
                    return "helper:GetItemNameWithArticle"
                if drawn_alts and all(bool(alt & d_alt) for d_alt in drawn_alts):
                    return "self"
                return None

            overall_worst: int | None = None
            dynamic_allocs: list[dict[str, Any]] = []
            seen_dyn: set[str] = set()

            def _add_dyn_alloc(spec: dict[str, Any]) -> None:
                sig = json.dumps(spec, sort_keys=True)
                if sig not in seen_dyn:
                    seen_dyn.add(sig)
                    dynamic_allocs.append(spec)

            for hkey in hkeys:
                if hkey == "<unresolved_alias>":
                    if text_alloc_events:
                        return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                    continue
                if synthetic_allocs is not None:
                    reaching_allocs: list[tuple[int, int | str | tuple[Any, ...], bool]] = [
                        (apos, apx, True) for apos, apx in synthetic_allocs
                    ]
                else:
                    reaching_allocs = []
                    for apos, ahkey, apx, amust, aresets in text_alloc_events:
                        if apos >= eff_end or apos == enc_pos or not _event_targets_handle(ahkey, hkey):
                            continue
                        if apos < enc_pos and _is_disjoint_if_else(apos, enc_pos):
                            continue
                        if (
                            apos < enc_pos
                            and amust
                            and ahkey == hkey
                            and _event_dominates(apos, enc_pos)
                        ):
                            reaching_allocs = [(apos, apx, aresets)]
                        else:
                            reaching_allocs.append((apos, apx, aresets))
                # Fail closed if any reaching InitText/InitTextDb/tile_width allocation is unresolved OR
                # auto-sized without covering EVERY possible drawn payload on EVERY compatible
                # sizing path, OR if prior draws/cursor exceed proven budget (4926868191,
                # 4927785420, 4928112724, 4928112773, 4928851626, 4928851693, 4928851793, 4932778315, 4935805047).
                draw_guards = _enclosing_branch_guards(enc_pos)
                for apos, apx, aresets in reaching_allocs:
                    if apx == "unresolved":
                        return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                    if isinstance(apx, tuple) and apx[0] == "strlen_sized":
                        sl_keys = apx[1]
                        if not drawn_alts or not all(bool(alt & sl_keys) for alt in drawn_alts):
                            return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                        if has_explicit_x:
                            if explicit_x is None or explicit_x != 0:
                                return _UNKNOWN_TEXT_CURSOR_SENTINEL, []
                        else:
                            sl_start = apos if aresets else 0
                            sl_unknown = not aresets
                            for cpos, chkey, ckind, cval, _craw, cmust in text_cursor_events:
                                if not (sl_start <= cpos < eff_end) or cpos == enc_pos or not _event_targets_handle(chkey, hkey):
                                    continue
                                if cpos < enc_pos and _is_disjoint_if_else(cpos, enc_pos):
                                    continue
                                if aresets and _is_disjoint_if_else(apos, cpos):
                                    continue
                                if not aresets and _is_disjoint_if_else(cpos, apos):
                                    continue
                                if ckind == "set" and cval == 0:
                                    if cpos < enc_pos and cmust and chkey == hkey and _event_dominates(cpos, enc_pos):
                                        sl_unknown = False
                                    continue
                                return _UNKNOWN_TEXT_CURSOR_SENTINEL, []
                            if sl_unknown:
                                return _UNKNOWN_TEXT_CURSOR_SENTINEL, []
                        _add_dyn_alloc({
                            "kind": "strlen",
                            "extra_tiles": 0,
                            "cursor_px": 0,
                        })
                        continue
                    if isinstance(apx, tuple) and apx[0] == "auto_sized":
                        all_paths, auto_tile_var, auto_px_var = apx[1], apx[2], apx[3]
                        if not drawn_alts:
                            return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                        # Filter to sizing paths whose branch guards do not contradict draw_guards (4928851626).
                        compat_paths = [
                            p for p in all_paths
                            if _branch_guards_compatible(p[3], draw_guards, p[2], enc_pos)
                        ]
                        if not compat_paths:
                            return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                        # Require every GetStringTextLen measurement site to use the exact same
                        # single reaching glyph style as the draw site, with no intervening helper
                        # call that could switch fonts (4929607651, 4930225571).
                        draw_styles = _reaching_glyph_styles(enc_pos)
                        for (
                            p_counts,
                            p_pad,
                            _p_pos,
                            _p_guards,
                            p_meas_positions,
                            p_term_alts,
                            p_total_const_px,
                            p_center_slack_raw,
                        ) in compat_paths:
                            if len(draw_styles) != 1 or not p_meas_positions:
                                return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                            if any(_reaching_glyph_styles(mp) != draw_styles for mp in p_meas_positions):
                                return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                            if any(
                                mp < fpos < enc_pos and not _is_disjoint_if_else(fpos, enc_pos)
                                for mp in p_meas_positions
                                for fpos, _fnm in potential_font_helper_calls
                            ):
                                return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                            # Every compatible sizing path MUST cover every drawn payload alternative (4928851626).
                            if not all(
                                any(p_counts.get(k, 0) >= 1 for k in alt) for alt in drawn_alts
                            ):
                                return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                            resolved_terms: list[str] = []
                            for t_alt in p_term_alts:
                                tk = _resolve_auto_term_key(t_alt)
                                if tk is None:
                                    return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                                resolved_terms.append(tk)
                            if not resolved_terms:
                                return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                            if has_explicit_x:
                                if explicit_x is None or explicit_x > p_pad:
                                    return _UNKNOWN_TEXT_CURSOR_SENTINEL, []
                                _add_dyn_alloc({
                                    "kind": "auto_div8",
                                    "terms": resolved_terms,
                                    "const_px": p_total_const_px,
                                    "cursor_px": explicit_x,
                                })
                                continue
                            # Track exact measurement multiplicities and cursor pad across prior events (4928851793).
                            rem_counts = dict(p_counts)
                            auto_cursor = 0
                            auto_centered = False
                            prior_draw_terms: list[str] = []
                            auto_cur_unknown = not aresets
                            last_auto_reset = apos if aresets else -1
                            auto_start = apos if aresets else 0
                            for cpos, chkey, ckind, cval, craw, cmust in text_cursor_events:
                                if not (auto_start <= cpos < eff_end) or cpos == enc_pos or not _event_targets_handle(chkey, hkey):
                                    continue
                                if cpos < enc_pos and _is_disjoint_if_else(cpos, enc_pos):
                                    continue
                                if aresets and _is_disjoint_if_else(apos, cpos):
                                    continue
                                if not aresets and _is_disjoint_if_else(cpos, apos):
                                    continue
                                c_guards = _enclosing_branch_guards(cpos)
                                if not _branch_guards_compatible(c_guards, draw_guards, cpos, enc_pos):
                                    continue
                                if ckind == "set" and cval is not None:
                                    if cval < 0:
                                        return -1, []
                                    if cpos < enc_pos and cmust and chkey == hkey and _event_dominates(cpos, enc_pos):
                                        auto_cursor = cval
                                        auto_centered = False
                                        auto_cur_unknown = False
                                        last_auto_reset = cpos
                                        if cval == 0:
                                            rem_counts = dict(p_counts)
                                            prior_draw_terms = []
                                    else:
                                        auto_cursor = max(auto_cursor, cval)
                                elif ckind == "unknown" and _is_proven_auto_centering_cursor(
                                    craw, cpos, auto_tile_var, auto_px_var
                                ):
                                    if cpos < enc_pos and cmust and chkey == hkey and _event_dominates(cpos, enc_pos):
                                        auto_cursor = 0
                                        auto_centered = True
                                        auto_cur_unknown = False
                                        last_auto_reset = cpos
                                        rem_counts = dict(p_counts)
                                        prior_draw_terms = []
                                elif ckind == "add" and cval is not None:
                                    if cval < 0:
                                        return -1, []
                                    in_unreset_loop = False
                                    if cval > 0:
                                        for l_start, l_end in loop_intervals:
                                            if l_start <= cpos <= l_end:
                                                if not (
                                                    l_start <= last_auto_reset <= cpos
                                                    and enc_pos <= l_end
                                                    and _event_dominates(last_auto_reset, cpos)
                                                ):
                                                    in_unreset_loop = True
                                                    break
                                    if in_unreset_loop:
                                        auto_cur_unknown = True
                                    else:
                                        auto_cursor += cval
                                elif ckind == "draw":
                                    # Decrement measured multiplicity for every prior draw (4928851793).
                                    p_alts = (
                                        _resolve_str_payload_alternatives(craw, cpos)
                                        if craw is not None
                                        else None
                                    )
                                    if not p_alts:
                                        auto_cur_unknown = True
                                    else:
                                        # Reject if any prior-draw alternative lacks remaining budget;
                                        # consume one copy from all matching keys across alternatives.
                                        consumed_any = False
                                        alt_term_keys: list[str] = []
                                        for pa in p_alts:
                                            matched_ks = [k for k in pa if rem_counts.get(k, 0) >= 1]
                                            if not matched_ks:
                                                auto_cur_unknown = True
                                                break
                                            for mk in matched_ks:
                                                rem_counts[mk] = rem_counts[mk] - 1
                                            atk = _resolve_auto_term_key(pa)
                                            if atk is None:
                                                auto_cur_unknown = True
                                                break
                                            if atk not in alt_term_keys:
                                                alt_term_keys.append(atk)
                                            consumed_any = True
                                        if not consumed_any:
                                            auto_cur_unknown = True
                                        elif alt_term_keys:
                                            prior_draw_terms.append("|".join(sorted(alt_term_keys)))
                                else:
                                    auto_cur_unknown = True
                            # Verify current draw STILL has >= 1 remaining measured copy on every alternative!
                            if auto_cur_unknown or auto_cursor > p_pad:
                                return _UNKNOWN_TEXT_CURSOR_SENTINEL, []
                            center_slack_px = (p_center_slack_raw // 2) if auto_centered else 0
                            if auto_cursor > _TEXT_CURSOR_MAX or auto_cursor + center_slack_px > _TEXT_CURSOR_MAX:
                                return -1, []
                            if not all(
                                any(rem_counts.get(k, 0) >= 1 for k in alt) for alt in drawn_alts
                            ):
                                return _UNKNOWN_TEXT_CURSOR_SENTINEL, []
                            dyn_entry: dict[str, Any] = {
                                "kind": "auto_div8",
                                "terms": resolved_terms,
                                "const_px": p_total_const_px,
                                "cursor_px": auto_cursor,
                            }
                            if prior_draw_terms:
                                dyn_entry["prior_terms"] = prior_draw_terms
                            if center_slack_px:
                                dyn_entry["center_slack_px"] = center_slack_px
                            _add_dyn_alloc(dyn_entry)
                known_allocs = [(apos, apx, aresets) for apos, apx, aresets in reaching_allocs if isinstance(apx, int)]
                if not known_allocs:
                    continue
                for apos, apx, aresets in known_allocs:
                    if apx <= 0:
                        return -1, []
                    if centered_width_px is not None:
                        rem = _remaining_centered_pixels(apx, 0, centered_width_px)
                    elif has_explicit_x:
                        if explicit_x is not None:
                            rem = _remaining_text_pixels(apx, explicit_x)
                        elif centered_spec is not None:
                            c_base, c_w, c_str = centered_spec
                            if not _centered_str_matches_drawn(c_str, draw_str_expr, enc_pos):
                                return _UNKNOWN_TEXT_CURSOR_SENTINEL, []
                            rem = _remaining_centered_pixels(apx, c_base, c_w)
                        else:
                            return _UNKNOWN_TEXT_CURSOR_SENTINEL, []
                    else:
                        cursor_x = 0
                        cursor_unknown = not aresets
                        last_dom_reset_pos = apos if aresets else -1
                        cursor_start = apos if aresets else 0
                        for cpos, chkey, ckind, cval, _craw, cmust in text_cursor_events:
                            if not (cursor_start <= cpos < eff_end) or cpos == enc_pos or not _event_targets_handle(chkey, hkey):
                                continue
                            if cpos < enc_pos and _is_disjoint_if_else(cpos, enc_pos):
                                continue
                            if aresets and _is_disjoint_if_else(apos, cpos):
                                continue
                            if not aresets and _is_disjoint_if_else(cpos, apos):
                                continue
                            if ckind == "set" and cval is not None:
                                if cval < 0:
                                    return -1, []
                                if cpos < enc_pos and cmust and chkey == hkey and _event_dominates(cpos, enc_pos):
                                    cursor_x = cval
                                    cursor_unknown = False
                                    last_dom_reset_pos = cpos
                                else:
                                    cursor_x = max(cursor_x, cval)
                            elif ckind == "add" and cval is not None:
                                if cval < 0:
                                    return -1, []
                                # Any positive Text_Skip / Text.x += inside a loop whose cumulative executions
                                # are not reset within the same iteration is unproven (4927241408, 4935805047).
                                in_unreset_loop = False
                                if cval > 0:
                                    for l_start, l_end in loop_intervals:
                                        if l_start <= cpos <= l_end:
                                            reset_in_same_iter = (
                                                l_start <= last_dom_reset_pos <= cpos
                                                and enc_pos <= l_end
                                                and _event_dominates(last_dom_reset_pos, cpos)
                                            )
                                            if not reset_in_same_iter:
                                                in_unreset_loop = True
                                                break
                                if in_unreset_loop:
                                    cursor_unknown = True
                                else:
                                    cursor_x += cval
                            else:
                                # Non-literal Text_SetCursor/Text_SetParams/Text_Skip, direct dynamic Text.x
                                # store, or prior cursor-advancing draw call leaves remaining capacity unproven
                                # (4926215766/5865, 4935805047).
                                cursor_unknown = True
                        if cursor_unknown:
                            return _UNKNOWN_TEXT_CURSOR_SENTINEL, []
                        rem = _remaining_text_pixels(apx, cursor_x)
                    if overall_worst is None or rem < overall_worst:
                        overall_worst = rem
            return overall_worst, dynamic_allocs

        def _enclosing_call_pixel_cap(
            enc_fn: str, enc_pos: int, enc_args: Sequence[str], enc_close: int | None = None
        ) -> tuple[int | None, list[dict[str, Any]]]:
            if enc_fn == "PutDrawText" and len(enc_args) >= 5:
                x_expr = enc_args[3]
                x_val = _parse_int_lit_simple(x_expr)
                centered_spec = _parse_centered_pos_width(x_expr, enc_pos) if x_val is None else None
                if x_val is not None and (x_val < 0 or x_val > _TEXT_CURSOR_MAX):
                    return -1, []
                if centered_spec is not None and (centered_spec[0] < 0 or centered_spec[1] < 0):
                    return -1, []
                draw_s = enc_args[5] if len(enc_args) >= 6 else None

                def _resolve_null_putdrawtext_cap() -> tuple[int | None, list[dict[str, Any]]]:
                    tw = _parse_int_lit_simple(enc_args[4])
                    if tw is None:
                        auto_info = _eval_proven_tile_width(enc_args[4], enc_pos)
                        if auto_info is None:
                            # Fail closed on unresolved PutDrawText(NULL, ...) tile_width
                            # instead of dropping to the 240px default (4934909934).
                            return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                        return _resolve_handle_capacity(
                            ("__null_putdrawtext__",),
                            enc_pos,
                            explicit_x_expr=x_expr,
                            has_explicit_x=True,
                            draw_str_expr=draw_s,
                            synthetic_allocs=[(max(0, enc_pos - 1), auto_info)],
                            enc_close=enc_close,
                        )
                    if tw <= 0 or tw > 255:
                        return -1, []
                    alloc_px = tw * 8
                    if x_val is not None:
                        return _remaining_text_pixels(alloc_px, x_val), []
                    if centered_spec is not None:
                        c_base, c_w, c_str = centered_spec
                        if not _centered_str_matches_drawn(c_str, draw_s, enc_pos):
                            return _UNKNOWN_TEXT_CURSOR_SENTINEL, []
                        return _remaining_centered_pixels(alloc_px, c_base, c_w), []
                    return _UNKNOWN_TEXT_CURSOR_SENTINEL, []

                if _is_null_text_handle(enc_args[0]):
                    return _resolve_null_putdrawtext_cap()
                hkeys = _resolve_text_handle_keys(enc_args[0], enc_pos)
                if not hkeys:
                    return None, []
                has_null_alias = any(_is_null_text_handle(k) for k in hkeys)
                nonnull_keys = tuple(k for k in hkeys if not _is_null_text_handle(k))
                if has_null_alias:
                    n_cap, n_dyn = _resolve_null_putdrawtext_cap()
                    if not nonnull_keys:
                        return n_cap, n_dyn
                    if n_cap is not None and (n_cap <= _UNKNOWN_TEXT_CURSOR_SENTINEL or n_cap < 0):
                        return n_cap, []
                    h_cap, h_dyn = _resolve_handle_capacity(
                        nonnull_keys,
                        enc_pos,
                        explicit_x_expr=x_expr,
                        has_explicit_x=True,
                        draw_str_expr=draw_s,
                        enc_close=enc_close,
                    )
                    if h_cap is not None and (h_cap <= _UNKNOWN_TEXT_CURSOR_SENTINEL or h_cap < 0):
                        return h_cap, []
                    combined_cap = (
                        min(n_cap, h_cap)
                        if (n_cap is not None and h_cap is not None)
                        else (n_cap if n_cap is not None else h_cap)
                    )
                    combined_dyn = list(n_dyn)
                    seen_c = {json.dumps(d, sort_keys=True) for d in combined_dyn}
                    for d in h_dyn:
                        sig = json.dumps(d, sort_keys=True)
                        if sig not in seen_c:
                            seen_c.add(sig)
                            combined_dyn.append(d)
                    return combined_cap, combined_dyn
                return _resolve_handle_capacity(
                    nonnull_keys,
                    enc_pos,
                    explicit_x_expr=x_expr,
                    has_explicit_x=True,
                    draw_str_expr=draw_s,
                    enc_close=enc_close,
                )
            if enc_fn == "PutDrawTextCentered" and len(enc_args) >= 5:
                # PutDrawTextCentered(text, x, y, str, tile_width) centers str in tile_width*8 px
                # via `(width*8 - GetStringTextLen(str)) >> 1` (src/bmlib.c, 4927564117, 4934111963).
                tw = _parse_int_lit_simple(enc_args[4])
                if tw is None:
                    return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                if tw <= 0 or tw > 255:
                    return -1, []
                centered_px = tw * 8
                cursor_cap = 2 * _TEXT_CURSOR_MAX + 1 - centered_px
                if cursor_cap < 0:
                    return -1, []
                eff_centered_cap = min(centered_px, cursor_cap)
                hkeys = _resolve_text_handle_keys(enc_args[0], enc_pos)
                if hkeys:
                    h_cap, h_dyn = _resolve_handle_capacity(
                        hkeys,
                        enc_pos,
                        explicit_x_expr="0",
                        has_explicit_x=True,
                        draw_str_expr=enc_args[3],
                        centered_width_px=centered_px,
                        enc_close=enc_close,
                    )
                    if any(d.get("kind") == "strlen" for d in h_dyn):
                        return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                    if h_cap is not None:
                        if h_cap == _STRLEN_SIZED_SENTINEL:
                            return _UNKNOWN_TEXT_ALLOC_SENTINEL, []
                        if h_cap <= _UNKNOWN_TEXT_CURSOR_SENTINEL or h_cap < 0:
                            return h_cap, []
                        return min(eff_centered_cap, h_cap), h_dyn
                    if h_dyn:
                        return eff_centered_cap, h_dyn
                return eff_centered_cap, []
            if enc_fn not in ("Text_DrawString", "Text_DrawStringASCII", "Text_InsertDrawString", "Text_AppendString") or not enc_args:
                return None, []
            hkeys = _resolve_text_handle_keys(enc_args[0], enc_pos)
            if not hkeys:
                return None, []
            if enc_fn == "Text_InsertDrawString" and len(enc_args) >= 2:
                return _resolve_handle_capacity(
                    hkeys,
                    enc_pos,
                    explicit_x_expr=enc_args[1],
                    has_explicit_x=True,
                    draw_str_expr=enc_args[3] if len(enc_args) >= 4 else None,
                    enc_close=enc_close,
                )
            return _resolve_handle_capacity(
                hkeys,
                enc_pos,
                explicit_x_expr=None,
                has_explicit_x=False,
                draw_str_expr=enc_args[1] if len(enc_args) >= 2 else None,
                enc_close=enc_close,
            )

        def _font_timeline_at(at_pos: int) -> dict[str, Any]:
            """Build ordered active-font timeline reaching `at_pos` for interprocedural propagation (4930225571, 4937538235)."""
            last_dom_pos = -1
            last_dom_kind: str | None = None
            for gpos, gkind in text_glyph_style_events:
                if gpos < at_pos and _event_dominates(gpos, at_pos) and gpos > last_dom_pos:
                    last_dom_pos = gpos
                    last_dom_kind = gkind
            base_inherits = last_dom_pos == -1
            if last_dom_kind == "both":
                base_styles: list[str] = ["system", "talk"]
            elif last_dom_kind is not None:
                base_styles = [last_dom_kind]
            else:
                base_styles = []

            raw_steps: list[tuple[int, int, list[Any]]] = []
            for gpos, gkind in text_glyph_style_events:
                if last_dom_pos < gpos < at_pos and not _is_disjoint_if_else(gpos, at_pos):
                    raw_steps.append((gpos, 0, ["direct", gkind]))
            for fpos, fnm in potential_font_helper_calls:
                if fnm == "<indirect>":
                    continue
                if last_dom_pos < fpos < at_pos and not _is_disjoint_if_else(fpos, at_pos):
                    raw_steps.append((fpos, 1, ["call", fnm, _event_dominates(fpos, at_pos)]))
            # Loop-carried back-edge font changes after `at_pos` inside enclosing loops whose
            # header is not dominated by a direct font setter before `at_pos`.
            for ls, le in loop_intervals:
                if ls <= at_pos <= le and last_dom_pos < ls:
                    for gpos, gkind in text_glyph_style_events:
                        if at_pos < gpos <= le:
                            raw_steps.append((ls, -2, ["direct", gkind]))
                    for fpos, fnm in potential_font_helper_calls:
                        if fnm == "<indirect>":
                            continue
                        if at_pos < fpos <= le:
                            raw_steps.append((ls, -1, ["call", fnm, False]))
            raw_steps.sort(key=lambda item: (item[0], item[1]))
            steps: list[list[Any]] = []
            for _, _, step in raw_steps:
                if not steps or steps[-1] != step:
                    steps.append(step)

            tl: dict[str, Any] = {"base_inherits": base_inherits}
            if base_styles:
                tl["base_styles"] = base_styles
            if steps:
                tl["steps"] = steps
            return tl

        # Record per-function multi-exit font timelines and call edges for cross-unit
        # Talk <-> System propagation (4930225571, 4937538235).
        _outer_fn_scope = max(scopes, key=lambda s: s[1] - s[0]) if scopes else None
        _fn_exit_pos = (
            _outer_fn_scope[1] - 1
            if _outer_fn_scope is not None and _outer_fn_scope[1] > _outer_fn_scope[0] + 1
            else (default_scope[1] if default_scope[1] > 0 else len(masked_block))
        )
        _font_exit_positions: list[int] = [
            rm.start()
            for rm in re.finditer(r"\breturn\b", masked_block)
            if not masked_block[masked_block.rfind("\n", 0, rm.start()) + 1 : rm.start()]
            .lstrip()
            .startswith(";;")
        ]
        if not any(_event_dominates(rp, _fn_exit_pos) for rp in _font_exit_positions):
            _font_exit_positions.append(_fn_exit_pos)
        _exit_timelines: list[dict[str, Any]] = []
        for _ep in _font_exit_positions:
            _etl = _font_timeline_at(_ep)
            if _etl not in _exit_timelines:
                _exit_timelines.append(_etl)
        _fn_call_edges: list[dict[str, Any]] = []
        for _fpos, _fnm in potential_font_helper_calls:
            if _fnm == "<indirect>":
                continue
            _edge_rec = {
                "callee": _fnm,
                "timeline": _font_timeline_at(_fpos),
            }
            if _edge_rec not in _fn_call_edges:
                _fn_call_edges.append(_edge_rec)
        func_font_summaries[caller_fn] = {
            "exit_timelines": _exit_timelines,
            "call_edges": _fn_call_edges,
        }

        def _eval_finite_int_expr(
            raw_expr: str,
            outer_casts: Sequence[Sequence[Any]] = (),
        ) -> list[int] | None:
            op, l_casts, unres = _strip_tree_casts_checked(
                raw_expr,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if unres:
                return None
            all_c = list(outer_casts) + l_casts
            tern = _split_top_level_ternary(op)
            if tern is not None:
                lhs_vals = _eval_finite_int_expr(tern[0], all_c)
                rhs_vals = _eval_finite_int_expr(tern[1], all_c)
                if lhs_vals is None or rhs_vals is None:
                    return None
                return lhs_vals + [v for v in rhs_vals if v not in lhs_vals]
            if _INT_LITERAL_RE.fullmatch(op):
                return [_apply_c_int_casts(int(op, 0), all_c)]
            return None

        # Per-function CG proc lifecycle summary (src/cgtext.c:610-628, 4936580916):
        # StartCgText retains the active gProcScr_CgTextMain's boxWidth/boxHeight when one
        # is already running. Track every StartCgText/EventText_StartCgTextMsg geometry,
        # synchronous EndCgText/Proc_End(Proc_Find(gProcScr_CgTextMain))/Proc_EndEach ends,
        # and !CgTextExists() / Proc_Find(gProcScr_CgTextMain)==0 fresh-proc guards.
        def _split_call_args_at(o_idx: int, c_idx: int) -> list[str]:
            out_a: list[str] = []
            for p_a in _split_top_level(block[o_idx + 1 : c_idx], ","):
                if out_a and out_a[-1].rstrip().endswith(";"):
                    out_a[-1] = p_a
                else:
                    out_a.append(p_a)
            return out_a

        def _strip_expr_casts_and_parens(expr_s: str) -> str:
            cur_s = expr_s.strip()
            while True:
                prev_s = cur_s
                if cur_s.startswith("(") and _matching_paren(cur_s, 0) == len(cur_s) - 1:
                    cur_s = cur_s[1:-1].strip()
                    continue
                if cur_s.startswith("("):
                    cp = _matching_paren(cur_s, 0)
                    if cp is not None and cp + 1 < len(cur_s):
                        rest_s = cur_s[cp + 1 :].strip()
                        if rest_s and not re.match(r"^(?:&&|\|\||[+\-*/%|^!<>=?:,;)])", rest_s):
                            cur_s = rest_s
                            continue
                if cur_s == prev_s:
                    break
            return cur_s

        def _is_cg_proc_scr_expr(expr_s: str) -> bool:
            c_s = _strip_expr_casts_and_parens(expr_s)
            if c_s.startswith("&"):
                c_s = _strip_expr_casts_and_parens(c_s[1:])
            return c_s == "gProcScr_CgTextMain"

        def _is_cg_exists_expr(expr_s: str, ref_pos: int) -> bool:
            c_s = _strip_expr_casts_and_parens(expr_s)
            m_ex = re.fullmatch(r"CgTextExists\s*\(\s*\)", c_s)
            if m_ex is not None:
                return not _is_callee_shadowed(ref_pos, "CgTextExists")
            m_pf = re.match(r"^Proc_Find\s*\(", c_s)
            if m_pf is not None:
                pf_close = _matching_paren(c_s, m_pf.end() - 1)
                if pf_close == len(c_s) - 1 and not _is_callee_shadowed(ref_pos, "Proc_Find"):
                    return _is_cg_proc_scr_expr(c_s[m_pf.end() : pf_close])
            return False

        cg_start_events: list[tuple[int, dict[str, Any]]] = []
        cg_start_by_pos: dict[int, dict[str, Any]] = {}
        for _cg_m, _cg_open, _cg_close in _iter_engine_call_matches(
            _CG_START_CALL_RE,
            block,
            masked_block,
            is_shadowed=_is_callee_shadowed,
        ):
            _cg_fn = _cg_m.group(1)
            _cg_args = _split_call_args_at(_cg_open, _cg_close)
            _cg_w, _cg_h, _cg_auto, _cg_unres = _parse_cg_call_geometry(
                _cg_fn, _cg_args, _eval_finite_int_expr
            )
            _cg_tid_idx = 4 if _cg_fn == "StartCgText" else 1
            _cg_const_tid: int | None = None
            if _cg_tid_idx < len(_cg_args):
                _cg_tid_vals = _eval_finite_int_expr(_cg_args[_cg_tid_idx])
                if _cg_tid_vals is not None and len(_cg_tid_vals) == 1:
                    _cg_const_tid = int(_cg_tid_vals[0])
            _cg_pos = _cg_m.start()
            _cg_in_loop = any(ls <= _cg_pos <= le for ls, le in loop_intervals)
            _cg_rec: dict[str, Any] = {
                "width_px": _cg_w,
                "box_height": _cg_h,
                "auto_size": _cg_auto,
                "unresolved": _cg_unres,
                "site_pos": _cg_pos,
                "const_tid": _cg_const_tid,
                "in_loop": _cg_in_loop,
            }
            cg_start_events.append((_cg_pos, _cg_rec))
            cg_start_by_pos[_cg_pos] = _cg_rec

        cg_end_positions: list[int] = []
        for _ce_m, _ce_open, _ce_close in _iter_engine_call_matches(
            _CG_END_CALL_RE,
            block,
            masked_block,
            is_shadowed=_is_callee_shadowed,
        ):
            _ce_fn = _ce_m.group(1)
            if _ce_fn == "EndCgText":
                cg_end_positions.append(_ce_m.start())
            elif _ce_fn == "Proc_EndEach":
                _ce_args = _split_call_args_at(_ce_open, _ce_close)
                if _ce_args and _is_cg_proc_scr_expr(_ce_args[0]):
                    cg_end_positions.append(_ce_m.start())
            elif _ce_fn == "Proc_End":
                _ce_args = _split_call_args_at(_ce_open, _ce_close)
                if _ce_args and _is_cg_exists_expr(_ce_args[0], _ce_m.start()):
                    cg_end_positions.append(_ce_m.start())

        # Fresh-proc guards proving Proc_Find(gProcScr_CgTextMain) == NULL:
        # - cg_fresh_block_guards: (block_start, block_end) where CG is guaranteed inactive at block_start
        # - cg_fresh_dom_guards: (dom_check_pos, fresh_pos) where CG is guaranteed inactive after fresh_pos
        cg_fresh_block_guards: list[tuple[int, int]] = []
        cg_fresh_dom_guards: list[tuple[int, int]] = []
        if "CgTextExists" in masked_block or "gProcScr_CgTextMain" in masked_block:
            _goto_target_counts: dict[str, int] = {}
            for _gm_cnt in _LOOP_GOTO_RE.finditer(masked_block):
                _gl = _gm_cnt.group(1)
                _goto_target_counts[_gl] = _goto_target_counts.get(_gl, 0) + 1
            for _if_m in re.finditer(r"\bif\s*\(", masked_block):
                _if_pos = _if_m.start()
                _if_open = _if_m.end() - 1
                _if_close = _matching_paren(masked_block, _if_open)
                if _if_close is None:
                    continue
                _cond_s = _strip_expr_casts_and_parens(block[_if_open + 1 : _if_close])
                _cond_kind: str | None = None  # "zero" (not active) or "nonzero" (active)
                _eq_m = re.fullmatch(r"(.+?)\s*(==|!=)\s*(0[bB]?)", _cond_s)
                _eq_rev = re.fullmatch(r"(0[bB]?)\s*(==|!=)\s*(.+)", _cond_s)
                if _eq_m is not None and _is_cg_exists_expr(_eq_m.group(1), _if_pos):
                    _cond_kind = "zero" if _eq_m.group(2) == "==" else "nonzero"
                elif _eq_rev is not None and _is_cg_exists_expr(_eq_rev.group(3), _if_pos):
                    _cond_kind = "zero" if _eq_rev.group(2) == "==" else "nonzero"
                elif _cond_s.startswith("!") and _is_cg_exists_expr(_cond_s[1:], _if_pos):
                    _cond_kind = "zero"
                elif _is_cg_exists_expr(_cond_s, _if_pos):
                    _cond_kind = "nonzero"
                if _cond_kind is None:
                    continue
                _body_p = _if_close + 1
                while _body_p < len(masked_block) and masked_block[_body_p].isspace():
                    _body_p += 1
                if _body_p >= len(masked_block):
                    continue
                if masked_block[_body_p] == "{":
                    _then_end = _matching_brace(masked_block, _body_p)
                    if _then_end is None:
                        continue
                    _then_start = _body_p
                    _after_then = _then_end + 1
                else:
                    _semi = masked_block.find(";", _body_p)
                    if _semi == -1:
                        continue
                    _then_start = _body_p
                    _then_end = _semi
                    _after_then = _semi + 1
                _then_txt = masked_block[_then_start : _then_end + 1]
                # Check optional `else` branch immediately following `then`.
                _else_start: int | None = None
                _else_end: int | None = None
                _el_m = _LEADING_ELSE_RE.match(masked_block[_after_then:])
                if _el_m is not None:
                    _ep = _after_then + _el_m.end()
                    while _ep < len(masked_block) and masked_block[_ep].isspace():
                        _ep += 1
                    if _ep < len(masked_block):
                        if masked_block[_ep] == "{":
                            _ee = _matching_brace(masked_block, _ep)
                            if _ee is not None:
                                _else_start, _else_end = _ep, _ee
                        else:
                            _es = masked_block.find(";", _ep)
                            if _es != -1:
                                _else_start, _else_end = _ep, _es
                if _cond_kind == "zero":
                    cg_fresh_block_guards.append((_then_start, _then_end))
                else:
                    if _else_start is not None and _else_end is not None:
                        cg_fresh_block_guards.append((_else_start, _else_end))
                    # Early-exit guard: `if (CgTextExists() != 0) { return ...; }`
                    _t_inner = _then_txt.strip()
                    if _t_inner.startswith("{") and _t_inner.endswith("}"):
                        _t_inner = _t_inner[1:-1].strip()
                    if re.fullmatch(r"return(?:\s+[^;{}]*)?;", _t_inner):
                        cg_fresh_dom_guards.append((_if_pos, _after_then))
                    # Wait-loop exit: `if (CgTextExists() != 0) goto <back>; else goto <exit>; <exit>:;`
                    if _else_start is not None and _else_end is not None:
                        _g_back = re.fullmatch(r"goto\s+(<[^>]+>|[A-Za-z_]\w*)\s*;", _t_inner)
                        _e_inner = masked_block[_else_start : _else_end + 1].strip()
                        _g_exit = re.fullmatch(r"goto\s+(<[^>]+>|[A-Za-z_]\w*)\s*;", _e_inner)
                        if (
                            _g_back is not None
                            and _g_exit is not None
                            and _goto_target_counts.get(_g_exit.group(1), 0) == 1
                        ):
                            _exit_lbl = re.escape(_g_exit.group(1))
                            _lbl_m = re.search(
                                rf"{_exit_lbl}\s*:\s*;?",
                                masked_block[_else_end + 1 :],
                            )
                            if _lbl_m is not None:
                                _lbl_end = _else_end + 1 + _lbl_m.end()
                                cg_fresh_dom_guards.append((_lbl_end, _lbl_end))

        cg_proc_goto_positions: list[int] = [
            _pg_m.start()
            for _pg_m, _pg_o, _pg_c in _iter_engine_call_matches(
                _CG_PROC_GOTO_RE,
                block,
                masked_block,
                is_shadowed=_is_callee_shadowed,
            )
        ]

        def _cg_end_kills_before_loop_back(ev_pos: int, lp: int, gp: int) -> bool:
            """Return True when an unconditional CG end kills ev_pos before loop back-edge gp."""
            ev_sc = _enclosing_scopes(scopes, ev_pos)
            body_close = next((sc_c for sc_o, sc_c in ev_sc if lp <= sc_o < ev_pos < sc_c <= gp), gp)
            for e_pos in cg_end_positions:
                if ev_pos < e_pos < body_close:
                    if _event_dominates(e_pos, body_close) and not _DOM_BREAK_EXIT_RE.search(
                        masked_block[ev_pos:e_pos]
                    ):
                        return True
            return False

        def _cg_context_at(
            at_pos: int,
            *,
            self_site_pos: int | None = None,
        ) -> dict[str, Any]:
            last_dom_end = -1
            for e_pos in cg_end_positions:
                if e_pos < at_pos and _event_dominates(e_pos, at_pos):
                    last_dom_end = max(last_dom_end, e_pos)
            for g_start, g_end in cg_fresh_block_guards:
                if g_start <= at_pos <= g_end:
                    if not any(ls <= at_pos <= le and g_start < ls for ls, le in loop_intervals):
                        last_dom_end = max(last_dom_end, g_start)
            for dom_p, fresh_p in cg_fresh_dom_guards:
                if fresh_p <= at_pos and (dom_p == at_pos or _event_dominates(dom_p, at_pos)):
                    last_dom_end = max(last_dom_end, fresh_p)
            inherits_entry = last_dom_end == -1
            local_prev_geoms: list[dict[str, Any]] = []
            seen_sp: set[int] = set()
            for s_pos, s_rec in cg_start_events:
                if last_dom_end < s_pos < at_pos and not _is_disjoint_if_else(s_pos, at_pos):
                    if s_pos not in seen_sp:
                        seen_sp.add(s_pos)
                        local_prev_geoms.append(s_rec)
            pre_callees: list[list[Any]] = []
            dom_pre_callees: list[list[Any]] = []
            seen_pc: set[tuple[int, str]] = set()
            for c_pos, c_nm in cg_callee_calls:
                if last_dom_end < c_pos < at_pos and not _is_disjoint_if_else(c_pos, at_pos):
                    if (c_pos, c_nm) not in seen_pc:
                        seen_pc.add((c_pos, c_nm))
                        pre_callees.append([c_pos, c_nm])
                        if _event_dominates(c_pos, at_pos):
                            dom_pre_callees.append([c_pos, c_nm])
            # Loop-carried CG starts and callees when no dominating CG end stands between
            # loop header `ls` and `at_pos` (4936580916).
            for ls, le in loop_intervals:
                if not (ls <= at_pos <= le) or last_dom_end >= ls:
                    continue
                for s_pos, s_rec in cg_start_events:
                    if ls <= s_pos <= le and not _cg_end_kills_before_loop_back(s_pos, ls, le):
                        if s_pos not in seen_sp:
                            seen_sp.add(s_pos)
                            rec_copy = dict(s_rec)
                            if self_site_pos is not None and s_pos == self_site_pos:
                                rec_copy["loop_self"] = True
                            local_prev_geoms.append(rec_copy)
                for c_pos, c_nm in cg_callee_calls:
                    if ls <= c_pos <= le and not _cg_end_kills_before_loop_back(c_pos, ls, le):
                        if (c_pos, c_nm) not in seen_pc:
                            seen_pc.add((c_pos, c_nm))
                            pre_callees.append([c_pos, c_nm])
            ctx_out: dict[str, Any] = {
                "inherits_entry": inherits_entry,
            }
            if local_prev_geoms:
                ctx_out["local_prev_geoms"] = local_prev_geoms
            if pre_callees:
                ctx_out["pre_callees"] = pre_callees
            if dom_pre_callees:
                ctx_out["dom_pre_callees"] = dom_pre_callees
            if self_site_pos is not None:
                ctx_out["site_pos"] = self_site_pos
                ctx_out["in_loop"] = any(ls <= self_site_pos <= le for ls, le in loop_intervals)
            return ctx_out

        if (
            cg_start_events
            or cg_end_positions
            or cg_fresh_block_guards
            or cg_fresh_dom_guards
            or cg_callee_calls
            or cg_proc_goto_positions
        ):
            _cg_exit_pos = (
                scopes[0][1] - 1
                if scopes and scopes[0][1] > scopes[0][0] + 1
                else _fn_exit_pos
            )
            _cg_exit_positions: list[int] = [
                rm.start()
                for rm in re.finditer(r"\breturn\b", masked_block)
                if not masked_block[masked_block.rfind("\n", 0, rm.start()) + 1 : rm.start()]
                .lstrip()
                .startswith(";;")
            ]
            # Include fallthrough exit unless an unconditional top-level return precedes `}`.
            if not any(_event_dominates(rp, _cg_exit_pos) for rp in _cg_exit_positions):
                _cg_exit_positions.append(_cg_exit_pos)
            _exit_ctxs = [_cg_context_at(ep) for ep in _cg_exit_positions]
            _exit_local_starts: list[dict[str, Any]] = []
            _seen_ex_sp: set[int] = set()
            _exit_pre_callees: list[list[Any]] = []
            _seen_ex_pc: set[tuple[int, str]] = set()
            for _ec in _exit_ctxs:
                for _eg in _ec.get("local_prev_geoms", ()):
                    _esp = int(_eg.get("site_pos", -1))
                    if _esp not in _seen_ex_sp:
                        _seen_ex_sp.add(_esp)
                        _exit_local_starts.append(_eg)
                for _epc in _ec.get("pre_callees", ()):
                    _epk = (int(_epc[0]), str(_epc[1]))
                    if _epk not in _seen_ex_pc:
                        _seen_ex_pc.add(_epk)
                        _exit_pre_callees.append(_epc)
            _cg_summary: dict[str, Any] = {
                "exit_inherits_entry": any(_ec["inherits_entry"] for _ec in _exit_ctxs),
            }
            if _exit_local_starts:
                _cg_summary["exit_local_starts"] = _exit_local_starts
            if _exit_pre_callees:
                _cg_summary["exit_pre_callees"] = _exit_pre_callees
            if len(_exit_ctxs) == 1 and _exit_ctxs[0].get("dom_pre_callees"):
                _cg_summary["exit_dom_pre_callees"] = _exit_ctxs[0]["dom_pre_callees"]
            if _cg_exit_positions and all(
                not _ec["inherits_entry"]
                and any(
                    e_pos < ep and _event_dominates(e_pos, ep)
                    for e_pos in cg_end_positions
                )
                for ep, _ec in zip(_cg_exit_positions, _exit_ctxs)
            ):
                _cg_summary["has_dom_end_at_exit"] = True
            if cg_proc_goto_positions:
                _cg_summary["goto_contexts"] = [
                    _cg_context_at(gp) for gp in cg_proc_goto_positions
                ]
            _cg_call_edges: list[dict[str, Any]] = []
            for _c_pos, _c_nm in cg_callee_calls:
                _ce_ctx = _cg_context_at(_c_pos)
                _edge: dict[str, Any] = {
                    "callee": _c_nm,
                    "inherits_entry": _ce_ctx["inherits_entry"],
                }
                if _ce_ctx.get("local_prev_geoms"):
                    _edge["local_prev_geoms"] = _ce_ctx["local_prev_geoms"]
                if _ce_ctx.get("pre_callees"):
                    _edge["pre_callees"] = _ce_ctx["pre_callees"]
                if _ce_ctx.get("dom_pre_callees"):
                    _edge["dom_pre_callees"] = _ce_ctx["dom_pre_callees"]
                _cg_call_edges.append(_edge)
            if _cg_call_edges:
                _cg_summary["call_edges"] = _cg_call_edges
            func_cg_summaries[caller_fn] = _cg_summary

        enclosing_getstring_spans: list[tuple[int, int, str, str, int | None, dict[str, Any] | None]] = []
        for enc_call, s_open, s_close in _iter_engine_call_matches(
            _ENCLOSING_GETSTRING_RE,
            block,
            masked_block,
            is_shadowed=_is_callee_shadowed,
        ):
            enc_fn = enc_call.group(1)
            enc_args = _split_top_level(block[s_open + 1 : s_close], ",")
            enc_px, enc_dyn = _enclosing_call_pixel_cap(enc_fn, enc_call.start(), enc_args, s_close)
            base_role = _ENCLOSING_GETSTRING_CONSUMERS[enc_fn]
            if base_role in ("single_line_system", "single_line_ascii"):
                _ftl = _font_timeline_at(enc_call.start())
                _fmeta: dict[str, Any] = {"font_timeline": _ftl}
                if enc_dyn:
                    _fmeta["dynamic_allocs"] = enc_dyn
                for st_kind in _reaching_glyph_styles(enc_call.start()):
                    if base_role == "single_line_ascii":
                        eff_role = "single_line_ascii_talk" if st_kind == "talk" else "single_line_ascii_system"
                    else:
                        eff_role = "single_line_talk" if st_kind == "talk" else "single_line_system"
                    enclosing_getstring_spans.append((
                        s_open, s_close, enc_fn, eff_role, enc_px, _fmeta,
                    ))
            else:
                enclosing_getstring_spans.append((
                    s_open, s_close, enc_fn, base_role, enc_px, None,
                ))

        # Collect spans of direct active-cache transform consumers
        # (GetStringTextBox, StringInsertSpecialPrefixIfNeeded, StringInsertSpecialPrefixByCtrl,
        # StrInsertTact) AND every unshadowed GetStringFromIndex(...) cache write, consistently
        # resolving lexical shadowing and member qualification across both scans.
        cache_transform_spans: list[tuple[str, int, int, int]] = [
            (st_m.group(1), st_m.start(), st_open, st_close)
            for st_m, st_open, st_close in _iter_engine_call_matches(
                _CACHE_TRANSFORM_CONSUMERS_RE,
                block,
                masked_block,
                is_shadowed=_is_callee_shadowed,
            )
        ]

        msg_cache_writes: list[tuple[int, int, int, tuple[int, int]]] = (
            [
                (cw_m.start(), cw_open, cw_close, _full_expr_span_at(cw_m.start()))
                for cw_m, cw_open, cw_close in _iter_engine_call_matches(
                    _MSG_CACHE_WRITE_RE,
                    block,
                    masked_block,
                    is_shadowed=_is_callee_shadowed,
                )
            ]
            if cache_transform_spans
            else []
        )

        def _cache_write_kills_before_consumer(
            k_start: int,
            k_close: int,
            k_stmt: tuple[int, int],
            c_start: int,
            c_open: int,
            c_close: int,
            c_stmt: tuple[int, int],
        ) -> bool:
            if k_stmt[1] <= c_stmt[0]:
                return _scalar_event_dominates(k_start, c_start)
            if c_open < k_start and k_close < c_close:
                return _scalar_event_dominates(k_start, c_close)
            return False

        def _msg_cache_write_reaches(
            w_start: int,
            w_open: int,
            w_close: int,
            c_start: int,
            c_open: int,
            c_close: int,
        ) -> bool:
            """Return True iff GetStringFromIndex at (w_start..w_close) can supply the active cache at consumer (c_start..c_close) (4928492228, 4934377724)."""
            if c_open < w_start and w_close < c_close:
                return True
            w_stmt = _full_expr_span_at(w_start)
            c_stmt = _full_expr_span_at(c_start)
            if w_stmt == c_stmt:
                # Within the same full expression (e.g. unsequenced sibling arguments), retain the
                # write unless the consumer strictly executes inside the write's own arguments.
                if not (w_open < c_start and c_close < w_close):
                    return True
            elif w_stmt[1] <= c_stmt[0] and not _scalar_is_disjoint_if_else(w_start, c_start):
                killed_fwd = False
                for k_start, _k_open, k_close, k_stmt in msg_cache_writes:
                    # Only a write in a strictly later full expression can kill writes from w_stmt
                    # (never let nested argument calls or unsequenced siblings kill each other).
                    if (
                        w_stmt[1] <= k_stmt[0]
                        and _cache_write_kills_before_consumer(
                            k_start, k_close, k_stmt, c_start, c_open, c_close, c_stmt
                        )
                    ):
                        if all(
                            ls <= k_start < c_close
                            for ls, le in scalar_loop_intervals
                            if ls <= w_start <= le and ls <= c_start <= le
                        ):
                            killed_fwd = True
                            break
                if not killed_fwd:
                    return True
            for ls, le in scalar_loop_intervals:
                if ls <= c_start <= le and ls <= w_start <= le:
                    killed_back = any(
                        ls <= k_start
                        and k_start != w_start
                        and _cache_write_kills_before_consumer(
                            k_start, k_close, k_stmt, c_start, c_open, c_close, c_stmt
                        )
                        for k_start, _k_open, k_close, k_stmt in msg_cache_writes
                    )
                    if not killed_back:
                        return True
            return False

        # Pre-collect local pointers assigned from GetStringFromIndex(...) so a subsequent
        # standalone GetStringFromIndex(...) overwrite propagates downstream renderer constraints
        # from any still-live pointer aliasing the shared decode cache (4929607896).
        _prior_cache_str_vars: list[tuple[int, str]] = []
        for _pcm, _pc_open, _pc_close in _iter_engine_call_matches(
            _GETSTRING_SINGLE_RE,
            block,
            masked_block,
            is_shadowed=_is_callee_shadowed,
        ):
            _pc_sep = max(
                masked_block.rfind(";", 0, _pcm.start()),
                masked_block.rfind("{", 0, _pcm.start()),
                masked_block.rfind("}", 0, _pcm.start()),
            )
            _pc_lhs = masked_block[_pc_sep + 1 : _pcm.start()]
            _pc_am = re.search(r"\b([A-Za-z_]\w*)\s*=\s*(?:\([^)]*\)\s*)*$", _pc_lhs)
            if _pc_am is None:
                _pc_tm = re.match(
                    r"^\s*(?:const\s+)?(?:char\s*\*\s*)?([A-Za-z_]\w*)\s*=(?!=)(.*)$",
                    _pc_lhs,
                    re.DOTALL,
                )
                if _pc_tm is not None and re.search(r"[?:]\s*(?:\([^)]*\)\s*)*$", _pc_tm.group(2)):
                    _pc_am = _pc_tm
            if _pc_am is not None and _pc_am.group(1) not in ("return", "case"):
                _prior_cache_str_vars.append((_pcm.start(), _pc_am.group(1)))

        scope_by_close: dict[int, tuple[int, int]] = {sc[1]: sc for sc in scopes}

        def _extract_if_header_before(end_pos: int) -> tuple[int, str] | None:
            pre = masked_block[:end_pos].rstrip()
            if not pre.endswith(")"):
                return None
            depth = 0
            open_p = -1
            for k in range(len(pre) - 1, -1, -1):
                if pre[k] == ")":
                    depth += 1
                elif pre[k] == "(":
                    depth -= 1
                    if depth == 0:
                        open_p = k
                        break
            if open_p < 0:
                return None
            if_m = re.search(r"\bif\s*$", pre[:open_p])
            if if_m is None:
                return None
            return if_m.start(), pre[open_p + 1 : -1].strip()

        def _locales_excluded_when_var_is_null(var_name: str, if_pos: int) -> set[str]:
            if not nonnull_locale_helpers or var_name in _C_KEYWORDS:
                return set()
            vkey = _resolve_ident_key(if_pos, var_name)
            reaching = [
                (apos, arhs)
                for apos, akey, arhs in (*scalar_assign_stmts, *ptr_decl_init_stmts)
                if akey == vkey and _scalar_def_reaches(apos, if_pos, vkey)
            ]
            if not reaching or not any(_scalar_event_dominates(apos, if_pos) for apos, _ in reaching):
                return set()
            common: set[str] | None = None
            for apos, arhs in reaching:
                cleaned_rhs, _ = _strip_outer_ptr_casts(
                    arhs.strip(),
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                hm = re.match(r"^([A-Za-z_]\w*)\s*\(", cleaned_rhs)
                if hm is None:
                    return set()
                hname = hm.group(1)
                if hname not in nonnull_locale_helpers or _is_callee_shadowed(apos, hname):
                    return set()
                hlocs = set(nonnull_locale_helpers[hname])
                common = hlocs if common is None else (common & hlocs)
            return common or set()

        def _locales_excluded_by_cond(cond_txt: str, if_pos: int, *, in_else: bool) -> set[str]:
            cond = _strip_outer_parens_balanced(cond_txt)
            excl: set[str] = set()
            # Direct `ExpansionLocale_GetCurrent() == K` (in else) or `!= K` (in then).
            parts = _split_top_level(cond, "||") if in_else else _split_top_level(cond, "&&")
            op_pat = "==" if in_else else "!="
            for part in parts:
                p = _strip_outer_parens_balanced(part)
                m_lr = re.fullmatch(
                    rf"(?:\([^)]*\)\s*)*ExpansionLocale_GetCurrent\s*\(\s*\)\s*{op_pat}\s*(?:\([^)]*\)\s*)*(0[xX][0-9A-Fa-f]+|\d+)[uUlL]*",
                    p,
                )
                m_rl = re.fullmatch(
                    rf"(?:\([^)]*\)\s*)*(0[xX][0-9A-Fa-f]+|\d+)[uUlL]*\s*{op_pat}\s*(?:\([^)]*\)\s*)*ExpansionLocale_GetCurrent\s*\(\s*\)",
                    p,
                )
                mm = m_lr or m_rl
                if mm is not None:
                    lcode = _EXPANSION_LOCALE_ID_TO_CODE.get(int(mm.group(1), 0))
                    if lcode is not None:
                        excl.add(lcode)
            # Null-check against a unit-local locale-dispatch helper (e.g. `if (ptr != 0B) ... else { ... }`).
            if in_else:
                m_nn = re.fullmatch(r"([A-Za-z_]\w*)(?:\s*!=\s*(?:0B|0|NULL))?", cond)
                if m_nn is not None:
                    excl.update(_locales_excluded_when_var_is_null(m_nn.group(1), if_pos))
            else:
                m_nl = re.fullmatch(r"(?:!\s*([A-Za-z_]\w*)|([A-Za-z_]\w*)\s*==\s*(?:0B|0|NULL))", cond)
                if m_nl is not None:
                    vnm = m_nl.group(1) or m_nl.group(2)
                    if vnm:
                        excl.update(_locales_excluded_when_var_is_null(vnm, if_pos))
            return excl

        def _call_excluded_locales(pos: int) -> list[str]:
            excl: set[str] = set()
            for sc_open, _sc_close in _enclosing_scopes(scopes, pos):
                before_sc = masked_block[:sc_open].rstrip()
                else_m = re.search(r"\belse\s*$", before_sc)
                if else_m is not None:
                    before_else = before_sc[: else_m.start()].rstrip()
                    if before_else.endswith("}"):
                        then_sc = scope_by_close.get(len(before_else) - 1)
                        if then_sc is not None:
                            hdr = _extract_if_header_before(then_sc[0])
                            if hdr is not None:
                                excl.update(_locales_excluded_by_cond(hdr[1], hdr[0], in_else=True))
                else:
                    hdr = _extract_if_header_before(sc_open)
                    if hdr is not None:
                        excl.update(_locales_excluded_by_cond(hdr[1], hdr[0], in_else=False))
            return sorted(excl)

        def _lookup_member_buffer_spec(
            struct_tkey: str, member_name: str, seen_tkeys: set[str] | None = None
        ) -> tuple[int, tuple[int, ...]] | None:
            direct = dwarf_mem_buf_map.get((struct_tkey, member_name))
            if direct is not None:
                return direct
            seen = set() if seen_tkeys is None else seen_tkeys
            if struct_tkey in seen:
                return None
            seen.add(struct_tkey)
            for _ak, anon_tkey, _adims in anon_struct_map.get(struct_tkey, ()):
                found = _lookup_member_buffer_spec(anon_tkey, member_name, seen)
                if found is not None:
                    return found
            return None

        def _resolve_local_array_buffer_spec(
            pos: int, name: str
        ) -> tuple[int, tuple[int, ...]] | None:
            for s_span in _enclosing_scopes(scopes, pos):
                spec = scope_array_buffer_specs.get((s_span, name))
                if spec is not None:
                    return spec
            return scope_array_buffer_specs.get((default_scope, name))

        def _resolve_dst_buffer_capacity(
            raw_dst_expr: str,
            pos: int,
            _seen_ptrs: frozenset[tuple[tuple[int, int], str]] = frozenset(),
            _outer_ptee: int | None = None,
        ) -> tuple[int | None, list[dict[str, Any]], str | None]:
            cur = _strip_outer_parens_balanced(raw_dst_expr)
            if not cur:
                return None, [], None
            ternary = _split_top_level_ternary(cur)
            if ternary is not None:
                c1, r1, u1 = _resolve_dst_buffer_capacity(
                    ternary[0], pos, _seen_ptrs, _outer_ptee
                )
                c2, r2, u2 = _resolve_dst_buffer_capacity(
                    ternary[1], pos, _seen_ptrs, _outer_ptee
                )
                if u1 is not None or u2 is not None:
                    return None, [], (u1 or u2)
                caps = [c for c in (c1, c2) if c is not None]
                return (min(caps) if caps else None), (r1 + r2), None
            # Handle pointer arithmetic `base +/- offset` BEFORE stripping prefix pointer casts,
            # because in C `(char *) &storage + 4` parses as `((char *) &storage) + 4`.
            add_any = _split_top_level_additive_any(cur)
            if add_any is not None:
                inner_expr, op_ch, rhs_expr = add_any
                inner_clean, inner_ptee = _strip_outer_ptr_casts(
                    inner_expr,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                base_cap, base_refs, base_unres = _resolve_dst_buffer_capacity(
                    inner_expr, pos, _seen_ptrs
                )
                if base_unres is not None:
                    return None, [], base_unres
                has_global_buf_refs = any(r.get("kind") == "global_buf" for r in base_refs)
                if base_cap is None and not has_global_buf_refs:
                    return None, [], None
                rhs_clean, rhs_casts, rhs_unres = _strip_tree_casts_checked(
                    rhs_expr,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                is_const_rhs = (
                    not rhs_unres and _INT_LITERAL_RE.fullmatch(rhs_clean) is not None
                )
                if not is_const_rhs:
                    if base_cap is not None:
                        return None, [], (
                            f"cannot establish remaining capacity for destination buffer "
                            f"{raw_dst_expr.strip()!r} with non-constant offset "
                            f"{rhs_expr.strip()!r}"
                        )
                    upd_refs = [
                        {**r, "offset_unknown": True, "raw_expr": raw_dst_expr.strip()}
                        if r.get("kind") == "global_buf"
                        else r
                        for r in base_refs
                    ]
                    return None, upd_refs, None
                raw_delta = _apply_c_int_casts(int(rhs_clean, 0), rhs_casts)
                add_delta = raw_delta if op_ch == "+" else -raw_delta
                if add_delta < 0 or add_delta >= 0x80000000:
                    if base_cap is not None:
                        return None, [], (
                            f"negative or out-of-range offset in destination buffer "
                            f"{raw_dst_expr.strip()!r}"
                        )
                    upd_refs = [
                        {**r, "offset_delta": add_delta, "raw_expr": raw_dst_expr.strip()}
                        if r.get("kind") == "global_buf"
                        else r
                        for r in base_refs
                    ]
                    return None, upd_refs, None
                stride: int | None = inner_ptee
                if stride is None:
                    parsed_in = _parse_dst_lvalue_chain(inner_clean)
                    if parsed_in is not None and not parsed_in[1] and not parsed_in[3]:
                        bname_in, _, bsubs_in, _ = parsed_in
                        sp_in = _resolve_local_array_buffer_spec(pos, bname_in)
                        if sp_in is None and bname_in not in ident_decl_scopes:
                            sp_in = dwarf_var_buf_map.get((None, bname_in))
                        if sp_in is not None:
                            eb_in, dims_in = sp_in
                            rem_dims = (
                                dims_in[len(bsubs_in) + 1 :]
                                if len(bsubs_in) < len(dims_in)
                                else ()
                            )
                            st = eb_in
                            for rd in rem_dims:
                                st *= rd
                            stride = st
                        elif bname_in in ident_decl_scopes:
                            pkey_in = _resolve_ident_key(pos, bname_in)
                            pspec_in = scope_ptr_elem_specs.get(pkey_in)
                            if pspec_in is None:
                                pspec_in = dwarf_ptr_specs_map.get((caller_fn, bname_in))
                            if pspec_in is not None and pspec_in[0] > 0:
                                stride = pspec_in[0] // 8
                out_cap: int | None = None
                if base_cap is not None:
                    if add_delta == 0:
                        out_cap = base_cap
                    elif stride is not None:
                        out_cap = max(0, base_cap - add_delta * stride)
                    else:
                        return None, [], (
                            f"cannot establish element stride for offset destination buffer "
                            f"{raw_dst_expr.strip()!r}"
                        )
                out_refs: list[dict[str, Any]] = []
                for r in base_refs:
                    if r.get("kind") == "global_buf":
                        nr = dict(r)
                        nr["raw_expr"] = raw_dst_expr.strip()
                        if add_delta != 0:
                            prev_d = int(nr.get("offset_delta", 0))
                            prev_s = nr.get("offset_stride")
                            if prev_d == 0:
                                nr["offset_delta"] = add_delta
                                if stride is not None:
                                    nr["offset_stride"] = stride
                            elif prev_s == stride:
                                nr["offset_delta"] = prev_d + add_delta
                            else:
                                nr["offset_unknown"] = True
                        out_refs.append(nr)
                    else:
                        out_refs.append(r)
                return out_cap, out_refs, None

            expr_clean, cast_ptee = _strip_outer_ptr_casts(
                cur,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            outer_ptee = cast_ptee if cast_ptee is not None else _outer_ptee
            if expr_clean != cur:
                return _resolve_dst_buffer_capacity(
                    expr_clean, pos, _seen_ptrs, outer_ptee
                )

            parsed = _parse_dst_lvalue_chain(expr_clean)
            if parsed is None:
                return None, [], None
            base_name, is_call, base_subs, members = parsed
            if members:
                if is_call:
                    ret_sname = func_ret_structs.get(base_name)
                    cand_tkeys = _resolve_dwarf_type_keys(caller_fn, None, ret_sname) if ret_sname else []
                else:
                    cand_tkeys = _resolve_local_struct(pos, base_name)
                leaf_caps: list[int] = []
                for init_tkey in cand_tkeys:
                    cur_tkey: str | None = init_tkey
                    for _op, mid_name, _mid_subs in members[:-1]:
                        if cur_tkey is None:
                            break
                        minfo = nested_types.get((cur_tkey, mid_name))
                        cur_tkey = minfo[0] if minfo is not None else None
                    if cur_tkey is None:
                        continue
                    _leaf_op, leaf_name, leaf_subs = members[-1]
                    mspec = _lookup_member_buffer_spec(cur_tkey, leaf_name)
                    if mspec is not None:
                        mcap, munres = _apply_subscripts_to_buffer_spec(
                            mspec[0],
                            mspec[1],
                            leaf_subs,
                            plain_char_signed=plain_char_signed,
                            typedef_int_specs=typedef_int_specs,
                            expr_desc=raw_dst_expr.strip(),
                        )
                        if munres is not None:
                            return None, [], munres
                        if mcap is not None:
                            leaf_caps.append(mcap)
                return (min(leaf_caps) if leaf_caps else None), [], None

            # Direct variable (local array, local pointer alias, CU-scope array, or cross-TU extern array).
            local_spec = _resolve_local_array_buffer_spec(pos, base_name)
            if local_spec is not None:
                cap, unres = _apply_subscripts_to_buffer_spec(
                    local_spec[0],
                    local_spec[1],
                    base_subs,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                    expr_desc=raw_dst_expr.strip(),
                )
                return cap, [], unres
            if base_name in ident_decl_scopes:
                pkey = _resolve_ident_key(pos, base_name)
                if pkey not in _seen_ptrs and pkey in raw_ptr_rhs_edges:
                    next_seen = _seen_ptrs | {pkey}
                    ptr_caps: list[int] = []
                    ptr_refs: list[dict[str, Any]] = []
                    self_mut_positions: list[int] = []
                    def _eval_ptr_rhs(rhs_expr: str, epos: int) -> str | None:
                        if base_subs:
                            rhs_clean, _ = _strip_outer_ptr_casts(
                                rhs_expr,
                                plain_char_signed=plain_char_signed,
                                typedef_int_specs=typedef_int_specs,
                            )
                            if _parse_dst_lvalue_chain(rhs_clean) is not None:
                                sub_expr = rhs_clean + "".join(f"[{s}]" for s in base_subs)
                            else:
                                sub_expr = rhs_expr
                        else:
                            sub_expr = rhs_expr
                        pc, pr, pu = _resolve_dst_buffer_capacity(sub_expr, epos, next_seen)
                        if pu is not None:
                            return pu
                        if pc is not None:
                            ptr_caps.append(pc)
                        ptr_refs.extend(pr)
                        return None

                    for rhs_expr, epos in raw_ptr_rhs_edges[pkey]:
                        if not _scalar_def_reaches(epos, pos, pkey):
                            continue
                        if re.search(rf"\b{re.escape(base_name)}\b", rhs_expr) and any(
                            ch in rhs_expr.replace("->", " ") for ch in "+-["
                        ):
                            self_mut_positions.append(epos)
                            continue
                        pu = _eval_ptr_rhs(rhs_expr, epos)
                        if pu is not None:
                            return None, [], pu
                    # A dominating self-shift (`p = p + 1;`) kills the prior init at `pos`,
                    # so inspect definitions reaching `sm_pos` to detect shifts of known buffers.
                    for sm_pos in self_mut_positions:
                        for prev_rhs, prev_pos in raw_ptr_rhs_edges[pkey]:
                            if prev_pos == sm_pos or not _scalar_def_reaches(prev_pos, sm_pos, pkey):
                                continue
                            if re.search(rf"\b{re.escape(base_name)}\b", prev_rhs) and any(
                                ch in prev_rhs.replace("->", " ") for ch in "+-["
                            ):
                                continue
                            pu = _eval_ptr_rhs(prev_rhs, prev_pos)
                            if pu is not None:
                                return None, [], pu
                    ptr_mut = bool(self_mut_positions) or any(
                        _scalar_def_reaches(mp, pos, pkey)
                        for mp in mutated_scalar_positions.get(pkey, ())
                    ) or any(
                        _scalar_def_reaches(ap, pos, None)
                        for ap in addr_escaped_scalar_positions.get(pkey, ())
                    )
                    if ptr_mut and (
                        ptr_caps or any(r.get("kind") == "global_buf" for r in ptr_refs)
                    ):
                        if ptr_caps:
                            return None, [], (
                                f"cannot establish remaining capacity for mutated pointer alias "
                                f"{base_name!r} in destination buffer {raw_dst_expr.strip()!r}"
                            )
                        upd_refs = [
                            {**r, "offset_unknown": True, "raw_expr": raw_dst_expr.strip()}
                            if r.get("kind") == "global_buf"
                            else r
                            for r in ptr_refs
                        ]
                        return None, upd_refs, None
                    return (min(ptr_caps) if ptr_caps else None), ptr_refs, None
                return None, [], None
            cu_spec = dwarf_var_buf_map.get((None, base_name))
            if cu_spec is not None:
                cap, unres = _apply_subscripts_to_buffer_spec(
                    cu_spec[0],
                    cu_spec[1],
                    base_subs,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                    expr_desc=raw_dst_expr.strip(),
                )
                return cap, [], unres
            # Incomplete extern array (e.g. `extern char gBuf[];`) resolved across TUs in validate_compiled_references.
            # Skip pointers whose DWARF type in this TU is already known to be DW_TAG_pointer_type.
            if (
                base_name not in _C_KEYWORDS
                and (None, base_name) not in dwarf_ptr_specs_map
                and outer_ptee in (None, 1, 2, 4, 8)
            ):
                const_subs: list[int | None] = []
                for s_expr in base_subs:
                    sc, scasts, sunres = _strip_tree_casts_checked(
                        s_expr,
                        plain_char_signed=plain_char_signed,
                        typedef_int_specs=typedef_int_specs,
                    )
                    if not sunres and _INT_LITERAL_RE.fullmatch(sc):
                        const_subs.append(_apply_c_int_casts(int(sc, 0), scasts))
                    else:
                        const_subs.append(None)
                return None, [{
                    "kind": "global_buf",
                    "symbol": base_name,
                    "subscripts": const_subs,
                    "raw_expr": raw_dst_expr.strip(),
                }], None
            return None, [], None

        def _resolve_limit_arg(
            raw_limit_expr: str,
            pos: int,
            outer_casts: Sequence[Sequence[Any]] = (),
            outer_unres: bool = False,
        ) -> tuple[int | None, list[dict[str, Any]], str | None]:
            operand, local_casts, local_unres = _strip_tree_casts_checked(
                raw_limit_expr,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            all_casts = list(outer_casts) + local_casts
            any_unres = outer_unres or local_unres
            if not operand:
                return None, [], None
            ternary = _split_top_level_ternary(operand)
            if ternary is not None:
                c1, r1, u1 = _resolve_limit_arg(ternary[0], pos, all_casts, any_unres)
                c2, r2, u2 = _resolve_limit_arg(ternary[1], pos, all_casts, any_unres)
                if u1 is not None or u2 is not None:
                    return None, [], (u1 or u2)
                caps = [c for c in (c1, c2) if c is not None]
                return (min(caps) if caps else None), (r1 + r2), None
            assign_expr = _split_top_level_assignment(operand)
            if assign_expr is not None:
                _lhs, a_op, a_rhs = assign_expr
                if a_op == "=":
                    return _resolve_limit_arg(a_rhs, pos, all_casts, any_unres)
                return None, [], None
            bos_m = re.match(r"^__builtin_object_size\s*\(", operand)
            if bos_m is not None:
                bos_open = bos_m.end() - 1
                bos_close = _matching_paren(operand, bos_open)
                if bos_close == len(operand) - 1:
                    bos_args = _split_top_level(operand[bos_open + 1 : bos_close], ",")
                    if bos_args:
                        return _resolve_dst_buffer_capacity(bos_args[0], pos)
            u32_casts = [[int(c[0]), bool(c[1])] for c in all_casts] + [[32, False]]
            if _INT_LITERAL_RE.fullmatch(operand):
                if any_unres:
                    return None, [], None
                return _apply_c_int_casts(int(operand, 0), u32_casts), [], None
            arr_parsed = _parse_full_array_operand(
                operand,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if arr_parsed is not None:
                sym, offset_delta, _norm_idx, base_casts, base_unres = arr_parsed
                if any_unres or base_unres:
                    return None, [], None
                eff_outer = [[int(c[0]), bool(c[1])] for c in all_casts]
                if (
                    eff_outer
                    and base_casts
                    and offset_delta != 0
                    and base_casts[0][0] < 32
                    and base_casts[0][1] is False
                ):
                    eff_outer.append([int(base_casts[0][0]), bool(base_casts[0][1])])
                eff_outer_u32 = eff_outer + [[32, False]]
                caps_arr: list[int] = []
                refs_arr: list[dict[str, Any]] = []
                for t_sym, local_key, _mgp, _isdir, reint, _psp in _expand_table_sym(sym, pos):
                    if reint:
                        continue
                    if local_key is not None and local_key in local_integer_arrays:
                        for rv in local_integer_arrays[local_key]:
                            caps_arr.append(
                                _apply_c_int_casts(
                                    _apply_c_int_casts(rv, base_casts) + offset_delta,
                                    eff_outer_u32,
                                )
                            )
                    else:
                        refs_arr.append({
                            "kind": "limit_array",
                            "symbol": t_sym,
                            "local_key": local_key,
                            "offset_delta": offset_delta,
                            "base_casts": [[int(c[0]), bool(c[1])] for c in base_casts],
                            "casts": eff_outer_u32,
                        })
                return (min(caps_arr) if caps_arr else None), refs_arr, None

            split = _split_top_level_additive_offset(operand)
            base_expr, use_delta = split if split is not None else (operand, 0)
            s_ident, s_base_casts, s_base_unres = _strip_tree_casts_checked(
                base_expr,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if any_unres or s_base_unres or not re.fullmatch(r"[A-Za-z_]\w*", s_ident) or s_ident in _C_KEYWORDS:
                return None, [], None
            eff_outer_s = [[int(c[0]), bool(c[1])] for c in all_casts]
            if (
                eff_outer_s
                and s_base_casts
                and use_delta != 0
                and s_base_casts[0][0] < 32
                and s_base_casts[0][1] is False
            ):
                eff_outer_s.append([int(s_base_casts[0][0]), bool(s_base_casts[0][1])])
            eff_outer_s_u32 = eff_outer_s + [[32, False]]
            if s_ident in ident_decl_scopes:
                s_vkey = _resolve_ident_key(pos, s_ident)
                r_tbls, r_consts, _r_mut, _r_unres, _r_taint = _reaching_scalar_state(s_vkey, pos)
                caps_sc: list[int] = []
                refs_sc: list[dict[str, Any]] = []
                for cv in r_consts:
                    caps_sc.append(
                        _apply_c_int_casts(
                            _apply_c_int_casts(cv, s_base_casts) + use_delta,
                            eff_outer_s_u32,
                        )
                    )
                for origin in r_tbls:
                    t_sym, t_lkey, c_delta, c_base, c_outer, _c_g, c_unres, _c_p = _combine_scalar_origin_with_use(
                        origin, use_delta, s_base_casts, eff_outer_s, False, raw_limit_expr.strip(), []
                    )
                    if c_unres:
                        continue
                    c_outer_u32 = [[int(c[0]), bool(c[1])] for c in c_outer] + [[32, False]]
                    if t_lkey is not None and t_lkey in local_integer_arrays:
                        for rv in local_integer_arrays[t_lkey]:
                            caps_sc.append(
                                _apply_c_int_casts(
                                    _apply_c_int_casts(rv, c_base) + c_delta,
                                    c_outer_u32,
                                )
                            )
                    else:
                        refs_sc.append({
                            "kind": "limit_array",
                            "symbol": t_sym,
                            "local_key": t_lkey,
                            "offset_delta": c_delta,
                            "base_casts": [[int(c[0]), bool(c[1])] for c in c_base],
                            "casts": c_outer_u32,
                        })
                for sg_sym, sg_delta, sg_bc, sg_oc, sg_unres, _sg_raw in [
                    sg for (sp, sg) in scalar_global_events.get(s_vkey, ())
                    if _scalar_def_reaches(sp, pos, s_vkey)
                ]:
                    if sg_unres or (use_delta != 0 and (sg_oc or s_base_casts)):
                        continue
                    refs_sc.append({
                        "kind": "limit_scalar_global",
                        "symbol": sg_sym,
                        "offset_delta": sg_delta + use_delta,
                        "base_casts": [[int(c[0]), bool(c[1])] for c in sg_bc],
                        "casts": (
                            eff_outer_s
                            + [[int(c[0]), bool(c[1])] for c in s_base_casts]
                            + [[int(c[0]), bool(c[1])] for c in sg_oc]
                            + [[32, False]]
                        ),
                    })
                return (min(caps_sc) if caps_sc else None), refs_sc, None
            return None, [{
                "kind": "limit_scalar_global",
                "symbol": s_ident,
                "offset_delta": use_delta,
                "base_casts": [[int(c[0]), bool(c[1])] for c in s_base_casts],
                "casts": eff_outer_s_u32,
            }], None

        # 2. Inspect direct text/shop calls within this function block (scanning masked_block
        #    so quoted string literals never match as calls and excluding member-qualified or
        #    lexically shadowed callbacks), binding each array operand, integer cast conversion,
        #    and sentinel guard to its exact lexical declaration.
        for match, open_idx, close_idx in _iter_engine_call_matches(
            _CALL_NAME_RE,
            block,
            masked_block,
            is_shadowed=_is_callee_shadowed,
        ):
            func_name = match.group(1)
            arg_body = block[open_idx + 1 : close_idx]
            raw_args: list[str] = []
            parts = _split_top_level(arg_body, ",")
            for part in parts:
                if raw_args and raw_args[-1].rstrip().endswith(";"):
                    raw_args[-1] = part
                else:
                    raw_args.append(part)

            cg_viewport_px: int | None = None
            cg_viewport_unresolved: str | None = None
            cg_auto_size: bool = False
            cg_box_height: int | None = None
            cg_call_context: dict[str, Any] | None = None
            helpbox_items: list[int] | None = None
            helpbox_item_unresolved: str | None = None
            call_pos = match.start()
            if func_name in ("StartCgText", "EventText_StartCgTextMsg"):
                cg_viewport_px, cg_box_height, cg_auto_size, cg_viewport_unresolved = (
                    _parse_cg_call_geometry(func_name, raw_args, _eval_finite_int_expr)
                )
                cg_call_context = _cg_context_at(call_pos, self_site_pos=call_pos)
            elif func_name == "StartHelpBoxTextInit" and len(raw_args) > 0:
                item_vals = _eval_finite_int_expr(raw_args[0])
                if item_vals:
                    helpbox_items = [v & 0xFFFF for v in item_vals]
                else:
                    helpbox_item_unresolved = raw_args[0].strip()
            call_enclosing = _enclosing_scopes(scopes, call_pos)
            enclosing_renderers: list[list[Any]] = []
            if func_name in (
                "GetStringFromIndex",
                "GetStringFromIndexInBuffer",
                "GetStringFromIndexInBufferWithLimit",
            ):
                best_span: int | None = None
                direct_encs: list[tuple[str, str, int | None, dict[str, Any] | None]] = []
                for s_open, s_close, e_fn, e_role, e_px, e_fmeta in enclosing_getstring_spans:
                    if s_open < call_pos < s_close:
                        span_len = s_close - s_open
                        if best_span is None or span_len < best_span:
                            best_span = span_len
                            direct_encs = [(e_fn, e_role, e_px, e_fmeta)]
                        elif span_len == best_span:
                            direct_encs.append((e_fn, e_role, e_px, e_fmeta))
                for de_fn, de_role, de_px, de_fmeta in direct_encs:
                    entry_enc: list[Any] = [de_fn, de_role]
                    if de_px is not None or de_fmeta is not None:
                        entry_enc.append(de_px)
                    if de_fmeta is not None:
                        entry_enc.append(de_fmeta)
                    if entry_enc not in enclosing_renderers:
                        enclosing_renderers.append(entry_enc)

                # Collect pointer/buffer variables populated by this decoder call:
                #   1. Assigned return pointer (`str = GetStringFromIndex*(...)` or ternary
                #      `str = flag ? GetStringFromIndex(1) : GetStringFromIndex(2)`, 4929607825)
                #   2. Destination buffer argument (`GetStringFromIndexInBuffer*(id, buf[, lim])`, 4927241497)
                #   3. Any live pointer previously assigned from GetStringFromIndex whose shared
                #      decode buffer this GetStringFromIndex overwrites (4929607896).
                propagated_str_vars: list[str] = []
                stmt_sep = max(
                    masked_block.rfind(";", 0, call_pos),
                    masked_block.rfind("{", 0, call_pos),
                    masked_block.rfind("}", 0, call_pos),
                )
                lhs_text = masked_block[stmt_sep + 1 : call_pos]
                assign_m = re.search(
                    r"\b([A-Za-z_]\w*)\s*=\s*(?:\([^)]*\)\s*)*$",
                    lhs_text,
                )
                if assign_m is None:
                    # Also handle ternary assignment arms: `s = flag ? GetStringFromIndex(1) : GetStringFromIndex(2);`
                    tern_lhs_m = re.match(
                        r"^\s*(?:const\s+)?(?:char\s*\*\s*)?([A-Za-z_]\w*)\s*=(?!=)(.*)$",
                        lhs_text,
                        re.DOTALL,
                    )
                    if tern_lhs_m is not None and re.search(r"[?:]\s*(?:\([^)]*\)\s*)*$", tern_lhs_m.group(2)):
                        assign_m = tern_lhs_m
                if assign_m is not None:
                    assigned_var = assign_m.group(1)
                    if assigned_var not in ("return", "case"):
                        propagated_str_vars.append(assigned_var)
                if func_name == "GetStringFromIndex":
                    # Any live local pointer previously assigned from GetStringFromIndex (or
                    # copied from one before this call) shares the same decode buffer; overwriting
                    # the cache means subsequent draws of that pointer display THIS call's message (4929607896).
                    _cache_alias_re = re.compile(r"(?<![=!<>.\w>])([A-Za-z_]\w*)\s*=(?!=)([^;]+);")
                    _live_cache_vars: list[tuple[int, str]] = []
                    for _pc_pos, _pc_var in _prior_cache_str_vars:
                        if _pc_pos >= call_pos:
                            continue
                        if _is_disjoint_if_else(_pc_pos, call_pos):
                            continue
                        _pc_re = re.compile(rf"(?<![.\w>])\b{re.escape(_pc_var)}\b\s*=(?!=)")
                        _pc_killed = any(
                            _event_dominates(_pc_rm.start(), call_pos)
                            for _pc_rm in _pc_re.finditer(masked_block, _pc_pos + 1, call_pos)
                        )
                        if not _pc_killed:
                            _live_cache_vars.append((_pc_pos, _pc_var))
                            if _pc_var not in propagated_str_vars:
                                propagated_str_vars.append(_pc_var)
                    _idx_lcv = 0
                    while _idx_lcv < len(_live_cache_vars):
                        _lv_pos, _lv_var = _live_cache_vars[_idx_lcv]
                        _idx_lcv += 1
                        _lv_use_re = re.compile(rf"(?<![.\w>])\b{re.escape(_lv_var)}\b(?!\s*(?:\.|->|\())")
                        for _am_c in _cache_alias_re.finditer(masked_block, _lv_pos + 1, call_pos):
                            _al_lhs = _am_c.group(1)
                            if _al_lhs in _C_KEYWORDS or _al_lhs in propagated_str_vars:
                                continue
                            if _is_disjoint_if_else(_lv_pos, _am_c.start()) or _is_disjoint_if_else(_am_c.start(), call_pos):
                                continue
                            if _lv_use_re.search(_am_c.group(2)):
                                _al_re = re.compile(rf"(?<![.\w>])\b{re.escape(_al_lhs)}\b\s*=(?!=)")
                                if not any(
                                    _event_dominates(_arm.start(), call_pos)
                                    for _arm in _al_re.finditer(masked_block, _am_c.end(), call_pos)
                                ):
                                    propagated_str_vars.append(_al_lhs)
                                    _live_cache_vars.append((_am_c.start(), _al_lhs))
                if func_name in ("GetStringFromIndexInBuffer", "GetStringFromIndexInBufferWithLimit") and len(raw_args) >= 2:
                    buf_clean, _, _ = _strip_tree_casts_checked(
                        raw_args[1].strip(),
                        plain_char_signed=plain_char_signed,
                        typedef_int_specs=typedef_int_specs,
                    )
                    m_buf_addr = re.fullmatch(r"&\s*([A-Za-z_]\w*)\s*(?:\[\s*0\s*\])?", buf_clean)
                    if m_buf_addr:
                        buf_var = m_buf_addr.group(1)
                    elif re.fullmatch(r"[A-Za-z_]\w*", buf_clean):
                        buf_var = buf_clean
                    else:
                        buf_var = None
                    if buf_var and buf_var not in _C_KEYWORDS and buf_var not in propagated_str_vars:
                        propagated_str_vars.append(buf_var)

                call_scope_set = set(call_enclosing)
                assign_inner = call_enclosing[0] if call_enclosing else default_scope
                # Transitive forward propagation of string pointer aliases (`q = s;`, `r = flag ? q : other;`)
                # so copied message pointers retain every renderer/width constraint (4929330385).
                str_worklist: list[tuple[str, int, set[tuple[int, int]], tuple[int, int]]] = [
                    (v, close_idx + 1, call_scope_set, assign_inner) for v in propagated_str_vars
                ]
                seen_str_states: set[tuple[str, int]] = set()
                while str_worklist:
                    tracked_var, start_pos, cur_scope_set, cur_inner = str_worklist.pop(0)
                    state_k = (tracked_var, start_pos)
                    if state_k in seen_str_states:
                        continue
                    seen_str_states.add(state_k)
                    use_limit = len(masked_block)
                    reassign_re = re.compile(
                        rf"(?<![.\w>])\b{re.escape(tracked_var)}\b\s*=(?!=)"
                    )
                    for rm in reassign_re.finditer(masked_block, start_pos):
                        rm_abs = rm.start()
                        rm_scope = _innermost_scope(rm_abs)
                        if rm_scope not in cur_scope_set:
                            # Reassignment in a sibling branch (e.g. `else { str = ...; }`)
                            # does not kill this reaching definition at the post-branch join.
                            continue
                        rm_sep = max(
                            masked_block.rfind(";", 0, rm_abs),
                            masked_block.rfind("{", 0, rm_abs),
                            masked_block.rfind("}", 0, rm_abs),
                        )
                        if re.match(r"^\s*else\b", masked_block[rm_sep + 1 : rm_abs]):
                            continue
                        use_limit = rm_abs
                        break
                    var_use_re = re.compile(
                        rf"(?<![.\w>])\b{re.escape(tracked_var)}\b(?!\s*(?:\.|->|\())"
                    )
                    line_split_re = re.compile(
                        rf"\b{re.escape(tracked_var)}\s*=\s*(?:\([^)]*\)\s*)*(GetStringLineEnd)\s*\([^;]*\b{re.escape(tracked_var)}\b"
                    )
                    for s_open, s_close, e_fn, e_role, e_px, e_fmeta in enclosing_getstring_spans:
                        if start_pos - 1 < s_open < use_limit:
                            use_scope = _innermost_scope(s_open)
                            # Reachable if in the same/inner block OR in an enclosing scope
                            # after our branch joins (never inside a disjoint sibling branch).
                            if (
                                use_scope in cur_scope_set
                                or (cur_inner[0] <= s_open <= cur_inner[1])
                            ) and var_use_re.search(masked_block[s_open + 1 : s_close]):
                                eff_e_role = e_role
                                if e_role in ("single_line_system", "single_line_talk") and any(
                                    ls <= s_open
                                    and s_close < le
                                    and any(
                                        not _is_member_qualified_callee(masked_block, m_ls.start(1))
                                        and not _is_callee_shadowed(m_ls.start(1), "GetStringLineEnd")
                                        for m_ls in line_split_re.finditer(masked_block, s_close, le)
                                    )
                                    for ls, le in loop_intervals
                                ):
                                    eff_e_role = (
                                        "multiline_talk"
                                        if e_role == "single_line_talk"
                                        else "multiline_system"
                                    )
                                pair: list[Any] = [e_fn, eff_e_role]
                                if e_px is not None or e_fmeta is not None:
                                    pair.append(e_px)
                                if e_fmeta is not None:
                                    pair.append(e_fmeta)
                                if pair not in enclosing_renderers:
                                    enclosing_renderers.append(pair)
                                # If any helper call runs between this GetStringFromIndex and this draw
                                # of its shared-buffer pointer, record it so transitive decoders inside
                                # that helper receive this draw's renderer/width constraints (4930225521).
                                if func_name == "GetStringFromIndex":
                                    for h_pos, h_name in potential_font_helper_calls:
                                        if h_name == "<indirect>":
                                            continue
                                        if call_pos < h_pos < s_open and not _is_disjoint_if_else(h_pos, s_open):
                                            cache_overwrite_helper_calls.append({
                                                "caller": caller_fn,
                                                "callee": h_name,
                                                "enclosing_renderers": [pair],
                                            })
                    # Enqueue downstream local copies `alias_var = ...tracked_var...;` within (start_pos, use_limit).
                    copy_re = re.compile(r"(?<![=!<>.\w>])([A-Za-z_]\w*)\s*=(?!=)([^;]+);")
                    for cm in copy_re.finditer(masked_block, start_pos, use_limit):
                        c_lhs = cm.group(1)
                        if c_lhs in _C_KEYWORDS or c_lhs == tracked_var:
                            continue
                        c_pos = cm.start(1)
                        c_scope = _innermost_scope(c_pos)
                        if not (
                            c_scope in cur_scope_set
                            or (cur_inner[0] <= c_pos <= cur_inner[1])
                        ):
                            continue
                        c_rhs = cm.group(2)
                        if var_use_re.search(c_rhs):
                            c_enc = _enclosing_scopes(scopes, c_pos)
                            c_inner = c_enc[0] if c_enc else default_scope
                            str_worklist.append((c_lhs, cm.end(), set(c_enc), c_inner))
            enclosing_fn = enclosing_renderers[0][0] if enclosing_renderers else None
            enclosing_renderer = enclosing_renderers[0][1] if enclosing_renderers else None
            in_subtitle_help = any(r[1] == "subtitle" for r in enclosing_renderers)
            call_reaches_string_transform = False
            call_reaches_unconditional_special = False
            call_reaches_tact_transform = False
            call_dest_buffer_limit: int | None = None
            call_dest_buffer_limit_refs: list[dict[str, Any]] = []
            call_dest_buffer_excluded_locales: list[str] = []
            call_dest_buffer_unresolved: str | None = None
            if func_name == "GetStringFromIndex" and cache_transform_spans:
                # GetStringTextBox (under MODERN), StringInsertSpecialPrefixIfNeeded,
                # StringInsertSpecialPrefixByCtrl, and StrInsertTact transform ONLY the active
                # sMsgString cache written by a reaching GetStringFromIndex call — never separate
                # buffers written by GetStringFromIndexInBuffer[WithLimit] (src/fontgrp.c:719-722,
                # src/msg.c:1322,1540,1561).
                for c_name, c_start, c_open, c_close in cache_transform_spans:
                    if _msg_cache_write_reaches(
                        call_pos, open_idx, close_idx, c_start, c_open, c_close
                    ):
                        if c_name in ("GetStringTextBox", "StringInsertSpecialPrefixIfNeeded"):
                            call_reaches_string_transform = True
                        elif c_name == "StringInsertSpecialPrefixByCtrl":
                            call_reaches_string_transform = True
                            call_reaches_unconditional_special = True
                        elif c_name == "StrInsertTact":
                            call_reaches_tact_transform = True
            elif func_name in (
                "GetStringFromIndexInBuffer",
                "GetStringFromIndexInBufferWithLimit",
            ):
                observed_caps: list[int] = []
                if len(raw_args) >= 2:
                    dst_cap, dst_refs, dst_unres = _resolve_dst_buffer_capacity(
                        raw_args[1], call_pos
                    )
                    if dst_unres is not None:
                        call_dest_buffer_unresolved = dst_unres
                    if dst_cap is not None:
                        observed_caps.append(dst_cap)
                    call_dest_buffer_limit_refs.extend(dst_refs)
                if func_name == "GetStringFromIndexInBufferWithLimit" and len(raw_args) >= 3:
                    lim_cap, lim_refs, lim_unres = _resolve_limit_arg(
                        raw_args[2], call_pos
                    )
                    if lim_unres is not None and call_dest_buffer_unresolved is None:
                        call_dest_buffer_unresolved = lim_unres
                    if lim_cap is not None:
                        observed_caps.append(lim_cap)
                    call_dest_buffer_limit_refs.extend(lim_refs)
                if observed_caps:
                    call_dest_buffer_limit = min(observed_caps)
                if (
                    call_dest_buffer_limit is not None
                    or call_dest_buffer_limit_refs
                    or call_dest_buffer_unresolved is not None
                ):
                    call_dest_buffer_excluded_locales = _call_excluded_locales(call_pos)

            call_emitted_transform_entry = False

            def _apply_call_transform_flags(entry: dict[str, Any]) -> None:
                nonlocal call_emitted_transform_entry
                call_emitted_transform_entry = True
                if call_reaches_string_transform:
                    entry["special_transform"] = True
                if call_reaches_unconditional_special:
                    entry["unconditional_special_transform"] = True
                if call_reaches_tact_transform:
                    entry["tact_transform"] = True
                if (
                    call_dest_buffer_limit is not None
                    or call_dest_buffer_limit_refs
                    or call_dest_buffer_unresolved is not None
                ):
                    entry.setdefault("caller", caller_fn)
                if call_dest_buffer_limit is not None:
                    entry["dest_buffer_limit"] = call_dest_buffer_limit
                if call_dest_buffer_limit_refs:
                    entry["dest_buffer_limit_refs"] = list(call_dest_buffer_limit_refs)
                if call_dest_buffer_excluded_locales:
                    entry["dest_buffer_excluded_locales"] = list(call_dest_buffer_excluded_locales)
                if call_dest_buffer_unresolved is not None:
                    entry["dest_buffer_unresolved"] = call_dest_buffer_unresolved
                if cg_call_context is not None:
                    entry["cg_context"] = cg_call_context
                    if cg_viewport_px is not None and "viewport_px" not in entry:
                        entry["viewport_px"] = cg_viewport_px
                    if cg_viewport_unresolved is not None and "viewport_unresolved" not in entry:
                        entry["viewport_unresolved"] = cg_viewport_unresolved
                    if cg_auto_size and "cg_auto_size" not in entry:
                        entry["cg_auto_size"] = True
                    if cg_box_height is not None and "cg_box_height" not in entry:
                        entry["cg_box_height"] = cg_box_height

            def _inspect_operand(
                arg_index: int,
                raw_operand: str,
                is_shop: bool,
                outer_casts: Sequence[Sequence[Any]] = (),
                outer_unresolved_cast: bool = False,
            ) -> None:
                operand, local_casts, local_unresolved_cast = _strip_tree_casts_checked(
                    raw_operand,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                all_casts = list(outer_casts) + local_casts
                any_unresolved_cast = outer_unresolved_cast or local_unresolved_cast
                ternary = _split_top_level_ternary(operand)
                if ternary is not None:
                    _inspect_operand(
                        arg_index, ternary[0], is_shop, all_casts, any_unresolved_cast
                    )
                    _inspect_operand(
                        arg_index, ternary[1], is_shop, all_casts, any_unresolved_cast
                    )
                    return
                assign_expr = _split_top_level_assignment(operand)
                if assign_expr is not None:
                    a_lhs, a_op, a_rhs = assign_expr
                    # Validate assignment-expression result instead of silently dropping it (4925050968).
                    lhs_ident = re.sub(r"^\(+|\)+$", "", a_lhs).strip()
                    lhs_self_ref = (
                        re.fullmatch(r"[A-Za-z_]\w*", lhs_ident) is not None
                        and re.search(rf"\b{re.escape(lhs_ident)}\b", a_rhs) is not None
                    )
                    if a_op != "=" or (lhs_self_ref and any(ch in a_rhs.replace("->", " ") for ch in "+-*/%&|^<>~!=")):
                        array_call_refs.append({
                            "caller": caller_fn,
                            "function": func_name,
                            "symbol": f"<assign:{lhs_ident or 'expr'}>",
                            "local_key": None,
                            "is_shop": is_shop,
                            "offset_delta": 0,
                            "unresolved_expr": raw_operand.strip(),
                        })
                        return
                    _inspect_operand(
                        arg_index, a_rhs, is_shop, all_casts, any_unresolved_cast
                    )
                    return
                if _INT_LITERAL_RE.fullmatch(operand):
                    if any_unresolved_cast:
                        array_call_refs.append({
                            "caller": caller_fn,
                            "function": func_name,
                            "symbol": "<cast>",
                            "local_key": None,
                            "is_shop": is_shop,
                            "offset_delta": 0,
                            "unresolved_expr": raw_operand.strip(),
                        })
                        return
                    val = _apply_c_int_casts(int(operand, 0), all_casts)
                    if is_shop:
                        _sc_e: dict[str, Any] = {"function": func_name, "base_value": val}
                        if caller_fn:
                            _sc_e["caller"] = caller_fn
                        shop_calls.append(_sc_e)
                    else:
                        call_entry: dict[str, Any] = {
                            "function": func_name, "arg_index": arg_index, "value": val,
                        }
                        if caller_fn:
                            call_entry["caller"] = caller_fn
                        if in_subtitle_help:
                            call_entry["is_subtitle"] = True
                        if enclosing_renderers:
                            call_entry["enclosing_renderers"] = enclosing_renderers
                            call_entry["enclosing_renderer"] = enclosing_renderer
                            call_entry["enclosing_function"] = enclosing_fn
                        if cg_viewport_px is not None:
                            call_entry["viewport_px"] = cg_viewport_px
                        if cg_viewport_unresolved is not None:
                            call_entry["viewport_unresolved"] = cg_viewport_unresolved
                        if cg_auto_size:
                            call_entry["cg_auto_size"] = True
                        if cg_box_height is not None:
                            call_entry["cg_box_height"] = cg_box_height
                        if helpbox_items is not None:
                            call_entry["helpbox_items"] = helpbox_items
                            call_entry["helpbox_item"] = helpbox_items[0]
                        if helpbox_item_unresolved is not None:
                            call_entry["helpbox_item_unresolved"] = helpbox_item_unresolved
                        _apply_call_transform_flags(call_entry)
                        direct_calls.append(call_entry)
                    return
                arr_parsed = _parse_full_array_operand(
                    operand,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                if arr_parsed is not None:
                    sym, offset_delta, norm_index, base_casts, base_unresolved_cast = arr_parsed
                    eff_outer_casts = list(all_casts)
                    if (
                        eff_outer_casts
                        and base_casts
                        and offset_delta != 0
                        and base_casts[0][0] < 32
                        and base_casts[0][1] is False
                    ):
                        # GCC shorten_binary_op prints `(u8)(x + 1)` as `(int) ((u8) x + 1)`,
                        # where the parenthesized PLUS_EXPR itself wraps at `base_casts[0]` width.
                        eff_outer_casts.append(base_casts[0])
                    for t_sym, local_key, min_guard_pos, is_direct, reint, p_spec in _expand_table_sym(sym, call_pos):
                        if reint or any_unresolved_cast or base_unresolved_cast:
                            array_call_refs.append({
                                "caller": caller_fn,
                                "function": func_name,
                                "symbol": t_sym,
                                "local_key": local_key,
                                "is_shop": is_shop,
                                "offset_delta": offset_delta,
                                "unresolved_expr": (
                                    f"reinterpreted pointer alias {sym} -> {t_sym}"
                                    if reint
                                    else raw_operand.strip()
                                ),
                            })
                            continue
                        sentinels = (
                            _dominating_excluded_sentinels(
                                masked_block,
                                call_pos,
                                t_sym,
                                norm_index,
                                min_guard_pos=min_guard_pos,
                                enclosing_call_scopes=call_enclosing,
                                ident_decl_scopes=ident_decl_scopes,
                            )
                            if is_direct and norm_index != "*"
                            else []
                        )
                        ref_entry: dict[str, Any] = {
                            "caller": caller_fn,
                            "function": func_name,
                            "arg_index": arg_index,
                            "symbol": t_sym,
                            "local_key": local_key,
                            "is_shop": is_shop,
                            "offset_delta": offset_delta,
                        }
                        if in_subtitle_help:
                            ref_entry["is_subtitle"] = True
                        if enclosing_renderers:
                            ref_entry["enclosing_renderers"] = enclosing_renderers
                            ref_entry["enclosing_renderer"] = enclosing_renderer
                            ref_entry["enclosing_function"] = enclosing_fn
                        if p_spec is not None and not is_direct:
                            ref_entry["ptr_elem_spec"] = [p_spec[0], p_spec[1]]
                        if base_casts:
                            ref_entry["base_casts"] = base_casts
                        if eff_outer_casts:
                            ref_entry["casts"] = eff_outer_casts
                        if sentinels:
                            ref_entry["guarded_sentinels"] = sentinels
                        if cg_viewport_px is not None:
                            ref_entry["viewport_px"] = cg_viewport_px
                        if cg_viewport_unresolved is not None:
                            ref_entry["viewport_unresolved"] = cg_viewport_unresolved
                        if cg_auto_size:
                            ref_entry["cg_auto_size"] = True
                        if cg_box_height is not None:
                            ref_entry["cg_box_height"] = cg_box_height
                        if helpbox_items is not None:
                            ref_entry["helpbox_items"] = helpbox_items
                            ref_entry["helpbox_item"] = helpbox_items[0]
                        if helpbox_item_unresolved is not None:
                            ref_entry["helpbox_item_unresolved"] = helpbox_item_unresolved
                        _apply_call_transform_flags(ref_entry)
                        array_call_refs.append(ref_entry)
                else:
                    # Capture direct getter-function calls passed to message consumers
                    # (e.g. ParsePrepMenuDescTexts(Prep_GetActiveMenuItemTextId()),
                    # StartHelpBoxExt_Unk(..., SaveCompatMenu_GetDiagnosticMsgId(...)),
                    # PutSioText(SioMenu_GetItemHelpText(...), ...)).
                    callee_m = re.match(r"^([A-Za-z_]\w*)\s*\(", operand)
                    if callee_m is not None:
                        callee_name = callee_m.group(1)
                        c_open = callee_m.end() - 1
                        c_close = _matching_paren(operand, c_open)
                        if (
                            callee_name not in _C_CALL_KEYWORDS
                            and c_close == len(operand) - 1
                            and not any_unresolved_cast
                        ):
                            gref: dict[str, Any] = {
                                "caller": caller_fn,
                                "function": func_name,
                                "arg_index": arg_index,
                                "callee": callee_name,
                                "is_shop": is_shop,
                            }
                            if all_casts:
                                gref["casts"] = all_casts
                            if in_subtitle_help:
                                gref["is_subtitle"] = True
                            if enclosing_renderers:
                                gref["enclosing_renderers"] = enclosing_renderers
                                gref["enclosing_renderer"] = enclosing_renderer
                                gref["enclosing_function"] = enclosing_fn
                            if cg_viewport_px is not None:
                                gref["viewport_px"] = cg_viewport_px
                            if cg_viewport_unresolved is not None:
                                gref["viewport_unresolved"] = cg_viewport_unresolved
                            if cg_auto_size:
                                gref["cg_auto_size"] = True
                            if cg_box_height is not None:
                                gref["cg_box_height"] = cg_box_height
                            if helpbox_items is not None:
                                gref["helpbox_items"] = helpbox_items
                                gref["helpbox_item"] = helpbox_items[0]
                            if helpbox_item_unresolved is not None:
                                gref["helpbox_item_unresolved"] = helpbox_item_unresolved
                            _apply_call_transform_flags(gref)
                            getter_call_refs.append(gref)
                            return
                    # Preserve finite-table provenance through scalar temporaries (`id = sIds[i]; fn(id)`),
                    # including shop-offset wrappers and optional casts / `+/- CONST` offsets (4924330616).
                    split = _split_top_level_additive_offset(operand)
                    base_expr, use_delta = split if split is not None else (operand, 0)
                    s_ident, s_base_casts, s_base_unres = _strip_tree_casts_checked(
                        base_expr,
                        plain_char_signed=plain_char_signed,
                        typedef_int_specs=typedef_int_specs,
                    )
                    s_vkey = _resolve_ident_key(call_pos, s_ident) if re.fullmatch(r"[A-Za-z_]\w*", s_ident) else None
                    if s_vkey is not None:
                        r_tbls, r_consts, r_mut, r_unres, r_taint = _reaching_scalar_state(s_vkey, call_pos)
                    else:
                        r_tbls, r_consts, r_mut, r_unres, r_taint = ([], [], False, False, False)
                    if s_vkey is not None and (
                        r_tbls
                        or r_consts
                        or r_taint
                        or (
                            (r_mut or r_unres)
                            and (s_vkey in scalar_table_events or s_vkey in scalar_const_events)
                        )
                    ):
                        eff_outer_casts = list(all_casts)
                        if (
                            eff_outer_casts
                            and s_base_casts
                            and use_delta != 0
                            and s_base_casts[0][0] < 32
                            and s_base_casts[0][1] is False
                        ):
                            eff_outer_casts.append(s_base_casts[0])
                        sc_guards = _dominating_scalar_excluded_sentinels(
                            masked_block,
                            call_pos,
                            s_ident,
                            min_guard_pos=s_vkey[0][0],
                            enclosing_call_scopes=call_enclosing,
                            ident_decl_scopes=ident_decl_scopes,
                        )
                        for origin in r_tbls:
                            t_sym, t_lkey, c_delta, c_base, c_outer, c_guards, c_unres, c_psp = _combine_scalar_origin_with_use(
                                origin,
                                use_delta,
                                s_base_casts,
                                eff_outer_casts,
                                any_unresolved_cast or s_base_unres,
                                raw_operand.strip(),
                                sc_guards,
                            )
                            ref_entry = {
                                "caller": caller_fn,
                                "function": func_name,
                                "arg_index": arg_index,
                                "symbol": t_sym,
                                "local_key": t_lkey,
                                "is_shop": is_shop,
                                "offset_delta": c_delta,
                            }
                            if in_subtitle_help:
                                ref_entry["is_subtitle"] = True
                            if enclosing_renderers:
                                ref_entry["enclosing_renderers"] = enclosing_renderers
                                ref_entry["enclosing_renderer"] = enclosing_renderer
                                ref_entry["enclosing_function"] = enclosing_fn
                            if cg_viewport_px is not None:
                                ref_entry["viewport_px"] = cg_viewport_px
                            if cg_viewport_unresolved is not None:
                                ref_entry["viewport_unresolved"] = cg_viewport_unresolved
                            if cg_auto_size:
                                ref_entry["cg_auto_size"] = True
                            if cg_box_height is not None:
                                ref_entry["cg_box_height"] = cg_box_height
                            if helpbox_items is not None:
                                ref_entry["helpbox_items"] = helpbox_items
                                ref_entry["helpbox_item"] = helpbox_items[0]
                            if helpbox_item_unresolved is not None:
                                ref_entry["helpbox_item_unresolved"] = helpbox_item_unresolved
                            if c_psp is not None:
                                ref_entry["ptr_elem_spec"] = [c_psp[0], c_psp[1]]
                            if c_unres:
                                ref_entry["unresolved_expr"] = c_unres
                            else:
                                if c_base:
                                    ref_entry["base_casts"] = c_base
                                if c_outer:
                                    ref_entry["casts"] = c_outer
                                if c_guards:
                                    ref_entry["guarded_sentinels"] = c_guards
                            _apply_call_transform_flags(ref_entry)
                            array_call_refs.append(ref_entry)
                        # Validate literal-backed scalars both standalone and alongside table provenance (4924688499, 4924891033, 4925050908, 4927398582).
                        if not r_tbls and (r_mut or r_unres or r_taint):
                            reason_kind = "mutated" if r_mut else "reassigned"
                            array_call_refs.append({
                                "caller": caller_fn,
                                "function": func_name,
                                "symbol": f"<scalar:{s_ident}>",
                                "local_key": None,
                                "is_shop": is_shop,
                                "offset_delta": 0,
                                "unresolved_expr": f"{reason_kind} scalar {s_ident}",
                            })
                            return
                        for cv in r_consts:
                            if cv in sc_guards:
                                continue
                            if any_unresolved_cast or s_base_unres:
                                array_call_refs.append({
                                    "caller": caller_fn,
                                    "function": func_name,
                                    "symbol": "<cast>",
                                    "local_key": None,
                                    "is_shop": is_shop,
                                    "offset_delta": 0,
                                    "unresolved_expr": raw_operand.strip(),
                                })
                                continue
                            eff_cv = _apply_c_int_casts(
                                _apply_c_int_casts(cv, s_base_casts) + use_delta, eff_outer_casts
                            )
                            if is_shop:
                                _sc_e2: dict[str, Any] = {"function": func_name, "base_value": eff_cv}
                                if caller_fn:
                                    _sc_e2["caller"] = caller_fn
                                shop_calls.append(_sc_e2)
                            else:
                                sc_call_entry: dict[str, Any] = {
                                    "function": func_name, "arg_index": arg_index, "value": eff_cv,
                                }
                                if caller_fn:
                                    sc_call_entry["caller"] = caller_fn
                                if in_subtitle_help:
                                    sc_call_entry["is_subtitle"] = True
                                if enclosing_renderers:
                                    sc_call_entry["enclosing_renderers"] = enclosing_renderers
                                    sc_call_entry["enclosing_renderer"] = enclosing_renderer
                                    sc_call_entry["enclosing_function"] = enclosing_fn
                                if cg_viewport_px is not None:
                                    sc_call_entry["viewport_px"] = cg_viewport_px
                                if cg_viewport_unresolved is not None:
                                    sc_call_entry["viewport_unresolved"] = cg_viewport_unresolved
                                if cg_auto_size:
                                    sc_call_entry["cg_auto_size"] = True
                                if cg_box_height is not None:
                                    sc_call_entry["cg_box_height"] = cg_box_height
                                if helpbox_items is not None:
                                    sc_call_entry["helpbox_items"] = helpbox_items
                                    sc_call_entry["helpbox_item"] = helpbox_items[0]
                                if helpbox_item_unresolved is not None:
                                    sc_call_entry["helpbox_item_unresolved"] = helpbox_item_unresolved
                                _apply_call_transform_flags(sc_call_entry)
                                direct_calls.append(sc_call_entry)
                        # Also emit any reaching cross-unit scalar global origins on the same local (4930248293).
                        for sg_sym, sg_delta, sg_bc, sg_oc, sg_unres, sg_raw in [
                            sg for (sp, sg) in scalar_global_events.get(s_vkey, ())
                            if _scalar_def_reaches(sp, call_pos, s_vkey)
                        ]:
                            sg_c_ref: dict[str, Any] = {
                                "caller": caller_fn,
                                "function": func_name,
                                "arg_index": arg_index,
                                "symbol": sg_sym,
                                "local_key": None,
                                "is_shop": is_shop,
                                "is_scalar_global": True,
                                "offset_delta": sg_delta + use_delta,
                            }
                            if sg_unres or any_unresolved_cast or s_base_unres or (use_delta != 0 and (sg_oc or s_base_casts)):
                                sg_c_ref["unresolved_expr"] = raw_operand.strip()
                            else:
                                eff_bc = list(sg_bc)
                                eff_oc = list(eff_outer_casts) + list(s_base_casts) + list(sg_oc)
                                if eff_bc:
                                    sg_c_ref["base_casts"] = eff_bc
                                if eff_oc:
                                    sg_c_ref["casts"] = eff_oc
                                if sc_guards:
                                    sg_c_ref["guarded_sentinels"] = sc_guards
                            if in_subtitle_help:
                                sg_c_ref["is_subtitle"] = True
                            if enclosing_renderers:
                                sg_c_ref["enclosing_renderers"] = enclosing_renderers
                                sg_c_ref["enclosing_renderer"] = enclosing_renderer
                                sg_c_ref["enclosing_function"] = enclosing_fn
                            if cg_viewport_px is not None:
                                sg_c_ref["viewport_px"] = cg_viewport_px
                            if cg_viewport_unresolved is not None:
                                sg_c_ref["viewport_unresolved"] = cg_viewport_unresolved
                            if cg_auto_size:
                                sg_c_ref["cg_auto_size"] = True
                            if cg_box_height is not None:
                                sg_c_ref["cg_box_height"] = cg_box_height
                            if helpbox_items is not None:
                                sg_c_ref["helpbox_items"] = helpbox_items
                                sg_c_ref["helpbox_item"] = helpbox_items[0]
                            if helpbox_item_unresolved is not None:
                                sg_c_ref["helpbox_item_unresolved"] = helpbox_item_unresolved
                            _apply_call_transform_flags(sg_c_ref)
                            array_call_refs.append(sg_c_ref)
                        return
                    if s_vkey is not None:
                        reaching_sg = [
                            sg for (sp, sg) in scalar_global_events.get(s_vkey, ())
                            if _scalar_def_reaches(sp, call_pos, s_vkey)
                        ]
                        if reaching_sg:
                            sc_guards_sg = _dominating_scalar_excluded_sentinels(
                                masked_block,
                                call_pos,
                                s_ident,
                                min_guard_pos=s_vkey[0][0],
                                enclosing_call_scopes=call_enclosing,
                                ident_decl_scopes=ident_decl_scopes,
                            )
                            eff_outer_sg = list(all_casts)
                            for sg_sym, sg_delta, sg_bc, sg_oc, sg_unres, sg_raw in reaching_sg:
                                sg_c_ref2: dict[str, Any] = {
                                    "caller": caller_fn,
                                    "function": func_name,
                                    "arg_index": arg_index,
                                    "symbol": sg_sym,
                                    "local_key": None,
                                    "is_shop": is_shop,
                                    "is_scalar_global": True,
                                    "offset_delta": sg_delta + use_delta,
                                }
                                if sg_unres or any_unresolved_cast or s_base_unres or (use_delta != 0 and (sg_oc or s_base_casts)):
                                    sg_c_ref2["unresolved_expr"] = raw_operand.strip()
                                else:
                                    if sg_bc:
                                        sg_c_ref2["base_casts"] = list(sg_bc)
                                    eff_oc2 = eff_outer_sg + list(s_base_casts) + list(sg_oc)
                                    if eff_oc2:
                                        sg_c_ref2["casts"] = eff_oc2
                                    if sc_guards_sg:
                                        sg_c_ref2["guarded_sentinels"] = sc_guards_sg
                                if in_subtitle_help:
                                    sg_c_ref2["is_subtitle"] = True
                                if enclosing_renderers:
                                    sg_c_ref2["enclosing_renderers"] = enclosing_renderers
                                    sg_c_ref2["enclosing_renderer"] = enclosing_renderer
                                    sg_c_ref2["enclosing_function"] = enclosing_fn
                                if cg_viewport_px is not None:
                                    sg_c_ref2["viewport_px"] = cg_viewport_px
                                if cg_viewport_unresolved is not None:
                                    sg_c_ref2["viewport_unresolved"] = cg_viewport_unresolved
                                if cg_auto_size:
                                    sg_c_ref2["cg_auto_size"] = True
                                if cg_box_height is not None:
                                    sg_c_ref2["cg_box_height"] = cg_box_height
                                if helpbox_items is not None:
                                    sg_c_ref2["helpbox_items"] = helpbox_items
                                    sg_c_ref2["helpbox_item"] = helpbox_items[0]
                                if helpbox_item_unresolved is not None:
                                    sg_c_ref2["helpbox_item_unresolved"] = helpbox_item_unresolved
                                _apply_call_transform_flags(sg_c_ref2)
                                array_call_refs.append(sg_c_ref2)
                            reaching_mf_chk = [
                                mf for (sp, mf) in scalar_msg_field_events.get(s_vkey, ())
                                if _scalar_def_reaches(sp, call_pos, s_vkey)
                            ]
                            if not reaching_mf_chk:
                                return
                        reaching_mf = [
                            mf for (sp, mf) in scalar_msg_field_events.get(s_vkey, ())
                            if _scalar_def_reaches(sp, call_pos, s_vkey)
                        ]
                        if reaching_mf:
                            if use_delta != 0 or any_unresolved_cast or s_base_unres:
                                array_call_refs.append({
                                    "caller": caller_fn,
                                    "function": func_name,
                                    "symbol": f"<field:{reaching_mf[0][0]}>",
                                    "local_key": None,
                                    "is_shop": is_shop,
                                    "offset_delta": 0,
                                    "unresolved_expr": raw_operand.strip(),
                                })
                                return
                            # Preserve consumer provenance for ALL retained-field scalar reads so
                            # shop offsets, narrowing casts, and transform-capacity requirements
                            # all bind to the field's validated targets (4928776779, 4929398075, 4929968549).
                            for mf_fname, mf_owner, mf_struct, mf_casts in reaching_mf:
                                eff_mf_casts = (
                                    [[int(c[0]), bool(c[1])] for c in all_casts]
                                    + [[int(c[0]), bool(c[1])] for c in s_base_casts]
                                    + [[int(c[0]), bool(c[1])] for c in mf_casts]
                                )
                                has_narrow_cast = any(c[0] < 32 for c in eff_mf_casts)
                                mf_ref: dict[str, Any] = {
                                    "caller": caller_fn,
                                    "function": func_name,
                                    "arg_index": arg_index,
                                    "symbol": f"<retained_field:{mf_fname}>",
                                    "local_key": mf_struct,
                                    "owner_symbol": mf_owner,
                                    "is_shop": is_shop,
                                    "offset_delta": 0,
                                }
                                if not (is_shop or has_narrow_cast):
                                    mf_ref["provenance_only"] = True
                                if eff_mf_casts:
                                    mf_ref["casts"] = eff_mf_casts
                                _apply_call_transform_flags(mf_ref)
                                array_call_refs.append(mf_ref)
                            return
                    # Observe file-scope/extern scalar integer globals (e.g. `GetStringFromIndex(gMid_Lv)`
                    # in src/uiarena.c:330 / src/banim-ekrlvup.c:231, 4929398130).
                    if (
                        re.fullmatch(r"[A-Za-z_]\w*", s_ident)
                        and s_ident not in _C_KEYWORDS
                        and s_ident not in ident_decl_scopes
                    ):
                        sg_ref: dict[str, Any] = {
                            "caller": caller_fn,
                            "function": func_name,
                            "arg_index": arg_index,
                            "symbol": s_ident,
                            "local_key": None,
                            "is_shop": is_shop,
                            "is_scalar_global": True,
                            "offset_delta": use_delta,
                        }
                        if s_base_casts:
                            sg_ref["base_casts"] = list(s_base_casts)
                        if all_casts:
                            sg_ref["casts"] = list(all_casts)
                        if any_unresolved_cast or s_base_unres:
                            sg_ref["unresolved_expr"] = raw_operand.strip()
                        if in_subtitle_help:
                            sg_ref["is_subtitle"] = True
                        if enclosing_renderers:
                            sg_ref["enclosing_renderers"] = enclosing_renderers
                            sg_ref["enclosing_renderer"] = enclosing_renderer
                            sg_ref["enclosing_function"] = enclosing_fn
                        if cg_viewport_px is not None:
                            sg_ref["viewport_px"] = cg_viewport_px
                        if cg_viewport_unresolved is not None:
                            sg_ref["viewport_unresolved"] = cg_viewport_unresolved
                        if cg_auto_size:
                            sg_ref["cg_auto_size"] = True
                        if cg_box_height is not None:
                            sg_ref["cg_box_height"] = cg_box_height
                        if helpbox_items is not None:
                            sg_ref["helpbox_items"] = helpbox_items
                            sg_ref["helpbox_item"] = helpbox_items[0]
                        if helpbox_item_unresolved is not None:
                            sg_ref["helpbox_item_unresolved"] = helpbox_item_unresolved
                        _apply_call_transform_flags(sg_ref)
                        array_call_refs.append(sg_ref)
                        return
                    # Detect unsupported arithmetic/bitwise expressions over finite integer tables
                    # or pointer aliases / table- or literal-derived scalar temporaries / cross-unit
                    # scalar globals (e.g. `ids[i] * 2`, `gSelectedId * 2`, `gSelectedId << 1`, 4925051025, 4931424494).
                    seen_unres_pairs: set[tuple[str, str | None]] = set()
                    for t_sym, t_lkey in _find_unresolved_table_syms(operand, call_pos):
                        if (t_sym, t_lkey) not in seen_unres_pairs:
                            seen_unres_pairs.add((t_sym, t_lkey))
                            array_call_refs.append({
                                "caller": caller_fn,
                                "function": func_name,
                                "symbol": t_sym,
                                "local_key": t_lkey,
                                "is_shop": is_shop,
                                "offset_delta": 0,
                                "unresolved_expr": operand,
                            })
                    if not _is_clean_message_field_access(operand) and re.search(
                        r"[+\-*/%&|^~<>]", operand.replace("->", " ")
                    ):
                        seen_unres_sg: set[str] = set()
                        for _sg_m in _BARE_NONCALL_IDENT_RE.finditer(operand):
                            _sgs = _sg_m.group(1)
                            if (
                                _sgs not in _C_KEYWORDS
                                and _sgs not in ident_decl_scopes
                                and _sgs not in seen_unres_sg
                            ):
                                seen_unres_sg.add(_sgs)
                                array_call_refs.append({
                                    "caller": caller_fn,
                                    "function": func_name,
                                    "arg_index": arg_index,
                                    "symbol": _sgs,
                                    "local_key": None,
                                    "is_shop": is_shop,
                                    "is_scalar_global": True,
                                    "offset_delta": 0,
                                    "unresolved_expr": operand,
                                })
                    # Clean retained struct-field reads (e.g. `(ptr + (sizetype)((unsigned int)i * 16))->menuTextId`
                    # lowered from `ptr[i].menuTextId` in src/sio_teamlist.c) use index arithmetic inside the base
                    # pointer expression, not on a message-ID scalar; preserve consumer provenance for ALL consumers
                    # so shop offsets, narrowing casts, and transform-capacity bounds apply (4928776779, 4929398075, 4929968549).
                    if _is_clean_message_field_access(operand):
                        has_narrow_direct = any(c[0] < 32 for c in all_casts)
                        m_shop_f = re.search(r"(?:\.|->)\s*([A-Za-z_]\w*)\s*$", operand.strip())
                        if m_shop_f is not None:
                            op_stripped = operand.strip()
                            while True:
                                cm_sf = _LEADING_CAST_RE.match(op_stripped)
                                if cm_sf is None:
                                    break
                                op_stripped = op_stripped[cm_sf.end() :].lstrip()
                            sf_base_m = re.match(r"^\s*(?:\(\s*|&\s*|\*\s*)*([A-Za-z_]\w*)\b", op_stripped)
                            sf_owner: str | None = None
                            sf_struct: str | None = None
                            if sf_base_m is not None:
                                sbv = sf_base_m.group(1)
                                sls = _resolve_local_struct(call_pos, sbv)
                                if sls:
                                    sf_struct = disp_map.get(sls[0], sls[0])
                                elif (
                                    op_stripped[sf_base_m.end() :].lstrip().startswith("(")
                                    and sbv in func_ret_structs
                                ):
                                    sf_struct = func_ret_structs[sbv]
                                if "->" not in operand:
                                    sf_owner = _local_owner_sym(sbv, call_pos)
                            shop_f_ref: dict[str, Any] = {
                                "caller": caller_fn,
                                "function": func_name,
                                "arg_index": arg_index,
                                "symbol": f"<retained_field:{m_shop_f.group(1)}>",
                                "local_key": sf_struct,
                                "owner_symbol": sf_owner,
                                "is_shop": is_shop,
                                "offset_delta": 0,
                            }
                            if not (is_shop or has_narrow_direct):
                                shop_f_ref["provenance_only"] = True
                            if all_casts:
                                shop_f_ref["casts"] = list(all_casts)
                            _apply_call_transform_flags(shop_f_ref)
                            array_call_refs.append(shop_f_ref)
                        return
                    # Strip bracketed subscripts (`arr[i]`) and function-call argument
                    # lists (`fn(arg)`) while preserving `.` and `->` so arithmetic on
                    # retained message fields (`row.msgId + 1`, `ptr->msgId + 1`) is caught
                    # without mistaking index/argument scalars for arithmetic on a message ID (4928492302).
                    no_sub_chars: list[str] = []
                    bdepth = 0
                    p_call_depths: list[int] = []
                    pdepth = 0
                    idx_c = 0
                    n_c = len(operand)
                    while idx_c < n_c:
                        ch = operand[idx_c]
                        if ch == "[":
                            bdepth += 1
                            no_sub_chars.append(" ")
                        elif ch == "]":
                            bdepth = max(0, bdepth - 1)
                            no_sub_chars.append(" ")
                        elif bdepth > 0:
                            pass
                        elif ch == "(":
                            pdepth += 1
                            prev_txt = "".join(no_sub_chars).rstrip()
                            if prev_txt and (prev_txt[-1].isalnum() or prev_txt[-1] == "_"):
                                p_call_depths.append(pdepth)
                                no_sub_chars.append(" ")
                            elif not p_call_depths:
                                no_sub_chars.append(ch)
                        elif ch == ")":
                            if p_call_depths and p_call_depths[-1] == pdepth:
                                p_call_depths.pop()
                                no_sub_chars.append(" ")
                            elif not p_call_depths:
                                no_sub_chars.append(ch)
                            pdepth = max(0, pdepth - 1)
                        elif not p_call_depths:
                            no_sub_chars.append(ch)
                        idx_c += 1
                    op_no_sub = "".join(no_sub_chars)
                    op_no_sub_arith = re.sub(
                        r"^\s*(?:(?:\(\s*[A-Za-z_][\w\s\*]*\)\s*)|(?:[&*](?!=)\s*))+",
                        " ",
                        op_no_sub.replace("->", "  "),
                    )
                    if any(ch in op_no_sub_arith for ch in "+-*/%&|^<>~!="):
                        for mf_m in re.finditer(r"(?:\.|->)\s*([A-Za-z_]\w*)", op_no_sub):
                            mf_name = mf_m.group(1)
                            if (
                                mf_name in MESSAGE_FIELD_NAMES
                                and (f"<field:{mf_name}>", None) not in seen_unres_pairs
                            ):
                                seen_unres_pairs.add((f"<field:{mf_name}>", None))
                                array_call_refs.append({
                                    "caller": caller_fn,
                                    "function": func_name,
                                    "symbol": f"<field:{mf_name}>",
                                    "local_key": None,
                                    "is_shop": is_shop,
                                    "offset_delta": 0,
                                    "unresolved_expr": operand,
                                })
                        for id_m in re.finditer(r"\b([A-Za-z_]\w*)\b", op_no_sub):
                            sv = id_m.group(1)
                            before_sv = op_no_sub[: id_m.start()].rstrip()
                            after_sv = op_no_sub[id_m.end() :].lstrip()
                            if before_sv.endswith((".", "->")) or after_sv.startswith((".", "->", "(")):
                                continue
                            sv_key = _resolve_ident_key(call_pos, sv)
                            sv_tbls, sv_consts, _sv_m, _sv_u, sv_taint = _reaching_scalar_state(sv_key, call_pos)
                            sv_mfields = [
                                mf for (sp, mf) in scalar_msg_field_events.get(sv_key, ())
                                if _scalar_def_reaches(sp, call_pos, sv_key)
                            ]
                            if sv_tbls:
                                for origin in sv_tbls:
                                    t_sym, t_lkey = origin[0], origin[1]
                                    if (t_sym, t_lkey) not in seen_unres_pairs:
                                        seen_unres_pairs.add((t_sym, t_lkey))
                                        array_call_refs.append({
                                            "caller": caller_fn,
                                            "function": func_name,
                                            "symbol": t_sym,
                                            "local_key": t_lkey,
                                            "is_shop": is_shop,
                                            "offset_delta": 0,
                                            "unresolved_expr": operand,
                                        })
                            elif (
                                (sv_consts or sv_taint or sv_mfields)
                                and sv not in _C_KEYWORDS
                                and (f"<scalar:{sv}>", None) not in seen_unres_pairs
                            ):
                                seen_unres_pairs.add((f"<scalar:{sv}>", None))
                                array_call_refs.append({
                                    "caller": caller_fn,
                                    "function": func_name,
                                    "symbol": f"<scalar:{sv}>",
                                    "local_key": None,
                                    "is_shop": is_shop,
                                    "offset_delta": 0,
                                    "unresolved_expr": operand,
                                })

            if func_name in DIRECT_MESSAGE_CALLS:
                for arg_index in DIRECT_MESSAGE_CALLS[func_name]:
                    if arg_index < len(raw_args):
                        _inspect_operand(arg_index, raw_args[arg_index], False)
            if func_name in WRAPPER_OFFSET_CALLS:
                arg_index, _ = WRAPPER_OFFSET_CALLS[func_name]
                if arg_index < len(raw_args):
                    _inspect_operand(arg_index, raw_args[arg_index], True)
            if not call_emitted_transform_entry and (
                call_dest_buffer_unresolved is not None
                or any(
                    r.get("kind") == "global_buf"
                    and (
                        r.get("offset_unknown")
                        or (
                            "offset_delta" in r
                            and (int(r["offset_delta"]) < 0 or int(r["offset_delta"]) >= 0x80000000)
                        )
                        or any(s is None or (isinstance(s, int) and s < 0) for s in r.get("subscripts", ()))
                    )
                    for r in call_dest_buffer_limit_refs
                )
            ):
                dst_check_ref: dict[str, Any] = {
                    "caller": caller_fn,
                    "function": func_name,
                    "arg_index": 0,
                    "symbol": "<dest_buffer>",
                    "local_key": None,
                    "is_shop": False,
                    "offset_delta": 0,
                    "provenance_only": True,
                }
                _apply_call_transform_flags(dst_check_ref)
                array_call_refs.append(dst_check_ref)

        # 2b. Capture StartSubtitleHelp(..., GetStringFromIndex(CONST)) and SetEventSlotC(...)
        #     through binding-aware engine call matching (excluding shadowed/member callbacks).
        for _sub_m, _sub_open, _sub_close in _iter_engine_call_matches(
            _SUBTITLE_HELP_CALL_RE,
            block,
            masked_block,
            is_shadowed=_is_callee_shadowed,
        ):
            for _gm, _g_open, _g_close in _iter_engine_call_matches(
                _GETSTRING_SINGLE_RE,
                block,
                masked_block,
                is_shadowed=_is_callee_shadowed,
            ):
                if not (_sub_open < _gm.start() and _g_close < _sub_close):
                    continue
                _g_lit = _parse_int_lit_simple(block[_g_open + 1 : _g_close])
                if _g_lit is not None:
                    subtitle_help_targets.add(_g_lit)
                    _sub_rec: dict[str, Any] = {"value": _g_lit}
                    if caller_fn and caller_fn != "<anon>":
                        _sub_rec["caller"] = caller_fn
                    subtitle_help_calls.append(_sub_rec)
        for slotc_call, sc_open, sc_close in _iter_engine_call_matches(
            _SET_EVENT_SLOT_C_RE,
            block,
            masked_block,
            is_shadowed=_is_callee_shadowed,
        ):
            sc_pos = slotc_call.start()
            sc_raw = block[sc_open + 1 : sc_close].strip()
            sc_enclosing = _enclosing_scopes(scopes, sc_pos)

            def _collect_slotc_vals(
                expr: str,
                outer_casts: Sequence[Sequence[Any]] = (),
                outer_unres: bool = False,
            ) -> None:
                op, l_casts, unres = _strip_tree_casts_checked(
                    expr,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                all_c = list(outer_casts) + l_casts
                any_unres = outer_unres or unres
                tern = _split_top_level_ternary(op)
                if tern is not None:
                    _collect_slotc_vals(tern[0], all_c, any_unres)
                    _collect_slotc_vals(tern[1], all_c, any_unres)
                    return
                if _INT_LITERAL_RE.fullmatch(op):
                    if any_unres:
                        event_slot_c_calls.append({
                            "caller": caller_fn,
                            "unresolved_expr": expr.strip(),
                        })
                        return
                    val = _apply_c_int_casts(int(op, 0), all_c)
                    event_slot_c_targets.add(val)
                    event_slot_c_calls.append({"caller": caller_fn, "value": val})
                    return
                arr_p = _parse_full_array_operand(
                    op,
                    plain_char_signed=plain_char_signed,
                    typedef_int_specs=typedef_int_specs,
                )
                if arr_p is not None:
                    sym, delta, norm_idx, b_casts, b_unres = arr_p
                    local_key, min_gpos = _resolve_local_array(sc_pos, sym)
                    if any_unres or b_unres:
                        event_slot_c_calls.append({
                            "caller": caller_fn,
                            "symbol": sym,
                            "local_key": local_key,
                            "unresolved_expr": expr.strip(),
                        })
                        return
                    eff_c = list(all_c)
                    if (
                        eff_c
                        and b_casts
                        and delta != 0
                        and b_casts[0][0] < 32
                        and b_casts[0][1] is False
                    ):
                        eff_c.append(b_casts[0])
                    sentinels = _dominating_excluded_sentinels(
                        masked_block,
                        sc_pos,
                        sym,
                        norm_idx,
                        min_guard_pos=min_gpos,
                        enclosing_call_scopes=sc_enclosing,
                        ident_decl_scopes=ident_decl_scopes,
                    )
                    rec: dict[str, Any] = {
                        "caller": caller_fn,
                        "symbol": sym,
                        "local_key": local_key,
                        "offset_delta": delta,
                    }
                    if b_casts:
                        rec["base_casts"] = b_casts
                    if eff_c:
                        rec["casts"] = eff_c
                    if sentinels:
                        rec["guarded_sentinels"] = sentinels
                    event_slot_c_calls.append(rec)
                    return
                event_slot_c_calls.append({
                    "caller": caller_fn,
                    "unresolved_expr": expr.strip(),
                })

            _collect_slotc_vals(sc_raw)

        # 2c. Capture finite message-ID getter return values (integer literals, observed
        #     integer-array subscripts, and retained struct-field reads) for interprocedural
        #     message-consumer and renderer-limit propagation (4924954340).
        fn_ret_literals: set[int] = set()
        fn_ret_arrays: list[dict[str, Any]] = []
        seen_ret_arrays: set[str] = set()
        fn_ret_fields: list[dict[str, Any]] = []
        seen_ret_fields: set[str] = set()
        fn_has_unresolved_return = False

        def _collect_getter_return(
            expr: str,
            ret_pos: int,
            outer_casts: Sequence[Sequence[Any]] = (),
            outer_unres: bool = False,
        ) -> None:
            nonlocal fn_has_unresolved_return
            cleaned_ret = re.sub(r"^<retval>\s*=\s*", "", expr.strip())
            op, l_casts, unres = _strip_tree_casts_checked(
                cleaned_ret,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            all_c = list(outer_casts) + l_casts
            any_unres = outer_unres or unres
            tern = _split_top_level_ternary(op)
            if tern is not None:
                _collect_getter_return(tern[0], ret_pos, all_c, any_unres)
                _collect_getter_return(tern[1], ret_pos, all_c, any_unres)
                return
            if any_unres:
                fn_has_unresolved_return = True
                return
            if _INT_LITERAL_RE.fullmatch(op):
                val = _apply_c_int_casts(int(op, 0), all_c)
                fn_ret_literals.add(val)
                return
            arr_p = _parse_full_array_operand(
                op,
                plain_char_signed=plain_char_signed,
                typedef_int_specs=typedef_int_specs,
            )
            if arr_p is not None:
                sym, delta, _norm_idx, b_casts, b_unres = arr_p
                if b_unres:
                    fn_has_unresolved_return = True
                    return
                eff_c = list(all_c)
                if (
                    eff_c
                    and b_casts
                    and delta != 0
                    and b_casts[0][0] < 32
                    and b_casts[0][1] is False
                ):
                    eff_c.append(b_casts[0])
                for t_sym, local_key, _mp, _is_d, reint, _p_spec in _expand_table_sym(sym, ret_pos):
                    if reint:
                        fn_has_unresolved_return = True
                        continue
                    arec: dict[str, Any] = {
                        "symbol": t_sym,
                        "local_key": local_key,
                        "offset_delta": delta,
                    }
                    if b_casts:
                        arec["base_casts"] = b_casts
                    if eff_c:
                        arec["casts"] = eff_c
                    sig = json.dumps(arec, sort_keys=True)
                    if sig not in seen_ret_arrays:
                        seen_ret_arrays.add(sig)
                        fn_ret_arrays.append(arec)
                return
            # Recognize validated retained struct-field returns (e.g. `return ent->titleTextId;`
            # in GetPidTitleTextId or `return (ptr + (sizetype)...)->helpTextId;` in GetLATeamListHelpTextId)
            # and record their struct/field binding so caller renderer/width caps propagate to every
            # retained message ID in those struct tables (4924954340).
            fm_ret = re.search(r"(?:\.|->)\s*([A-Za-z_]\w*)\s*$", op)
            if fm_ret and fm_ret.group(1) in MESSAGE_FIELD_NAMES and _split_top_level_additive_offset(op) is None:
                fname_ret = fm_ret.group(1)
                # Ensure no top-level binary operator wraps the member access itself (e.g. `p->mid * 2`).
                before_member = op[: fm_ret.start()].strip()
                depth = 0
                has_outer_op = False
                for ch in before_member:
                    if ch in "([":
                        depth += 1
                    elif ch in ")]":
                        depth = max(0, depth - 1)
                    elif depth == 0 and ch in "+-*/%&|^~":
                        has_outer_op = True
                        break
                if not has_outer_op:
                    # Unwrap outer balanced parens & leading casts from `before_member` to find base var/symbol.
                    base_expr = before_member
                    while base_expr.startswith("(") and _matching_paren(base_expr, 0) == len(base_expr) - 1:
                        base_expr = base_expr[1:-1].strip()
                    base_expr = re.sub(
                        r"^(?:\(\s*(?:(?:const|volatile|restrict|struct|union|enum)\s+)*[A-Za-z_]\w*(?:\s*\*)*\s*\)\s*)+",
                        "",
                        base_expr,
                    ).strip()
                    while base_expr.startswith("(") and _matching_paren(base_expr, 0) == len(base_expr) - 1:
                        base_expr = base_expr[1:-1].strip()
                    base_m = re.match(r"^([A-Za-z_]\w*)(?:\s*(?:\[|[+-]|$))", base_expr)
                    base_ident = base_m.group(1) if base_m and base_m.group(1) not in _C_KEYWORDS else None
                    matched_structs: list[str] = []
                    if base_ident is not None:
                        for tk in _resolve_local_struct(ret_pos, base_ident):
                            if _struct_type_accepts_field(tk, fname_ret, valid_map, excluded_map, ordered_map):
                                st_lbl = disp_map.get(tk, tk)
                                if st_lbl not in matched_structs:
                                    matched_structs.append(st_lbl)
                    else:
                        ret_call_m = re.match(r"^([A-Za-z_]\w*)\s*\(", base_expr)
                        if (
                            ret_call_m is not None
                            and ret_call_m.group(1) not in _C_KEYWORDS
                            and _matching_paren(base_expr, ret_call_m.end() - 1) == len(base_expr) - 1
                        ):
                            for tk in var_types_map.get((None, f"__fnret__:{ret_call_m.group(1)}"), ()):
                                if _struct_type_accepts_field(tk, fname_ret, valid_map, excluded_map, ordered_map):
                                    st_lbl = disp_map.get(tk, tk)
                                    if st_lbl not in matched_structs:
                                        matched_structs.append(st_lbl)
                    if matched_structs:
                        for st_lbl in matched_structs:
                            frec: dict[str, Any] = {"struct": st_lbl, "field": fname_ret}
                            if all_c:
                                frec["casts"] = all_c
                            fsig_r = json.dumps(frec, sort_keys=True)
                            if fsig_r not in seen_ret_fields:
                                seen_ret_fields.add(fsig_r)
                                fn_ret_fields.append(frec)
                        return
                    if base_ident is not None:
                        # Global struct array/variable (e.g. `gFoo[i].helpTextId`) — resolved
                        # against retained_fields/field_table_refs by symbol+field at call validation time
                        # (failing closed if no matching retained struct symbol exists).
                        frec = {"symbol": base_ident, "field": fname_ret}
                        if all_c:
                            frec["casts"] = all_c
                        fsig_r = json.dumps(frec, sort_keys=True)
                        if fsig_r not in seen_ret_fields:
                            seen_ret_fields.add(fsig_r)
                            fn_ret_fields.append(frec)
                        return
            fn_has_unresolved_return = True

        for ret_m in re.finditer(r"\breturn\b\s*([^;{}]+);", masked_block):
            ret_pos = ret_m.start()
            ret_line_start = masked_block.rfind("\n", 0, ret_pos) + 1
            if masked_block[ret_line_start:ret_pos].lstrip().startswith(";;"):
                continue
            ret_expr = block[ret_m.start(1) : ret_m.end(1)].strip()
            if ret_expr:
                _collect_getter_return(ret_expr, ret_pos)
        if fn_ret_literals or fn_ret_arrays or fn_ret_fields:
            g_entry: dict[str, Any] = {
                "literals": sorted(fn_ret_literals),
                "arrays": fn_ret_arrays,
            }
            if fn_ret_fields:
                g_entry["fields"] = fn_ret_fields
            if fn_has_unresolved_return:
                g_entry["has_unresolved_return"] = True
            message_getters[caller_fn] = g_entry
        if caller_fn != "<anon>":
            for _lf_item in local_fields[_prev_local_fields_len:]:
                _lf_item.setdefault("caller", caller_fn)

    # Deduplicate local_fields preserving order (GCC prints declarations twice in -tree-original).
    dedup_local: list[dict[str, Any]] = []
    seen_local: set[tuple[Any, ...]] = set()
    for item in local_fields:
        sig = (
            item["symbol"],
            item["struct"],
            item["field"],
            item["value"],
            item.get("unresolved_mutation"),
            item.get("caller"),
            item.get("array_index"),
            item.get("array_path"),
        )
        if sig not in seen_local:
            seen_local.add(sig)
            dedup_local.append(item)

    dedup_slotc: list[dict[str, Any]] = []
    seen_slotc: set[str] = set()
    for item in event_slot_c_calls:
        sig_sc = json.dumps(item, sort_keys=True)
        if sig_sc not in seen_slotc:
            seen_slotc.add(sig_sc)
            dedup_slotc.append(item)

    dedup_field_table_refs: list[dict[str, Any]] = []
    seen_ftrefs: set[tuple[Any, ...]] = set()
    for fref in field_table_refs:
        fsig = (
            fref["caller"],
            fref["field_symbol"],
            fref["struct"],
            fref["field"],
            fref["symbol"],
            fref.get("local_key"),
            fref.get("offset_delta", 0),
            tuple(tuple(c) for c in fref.get("base_casts", ())),
            tuple(tuple(c) for c in fref.get("casts", ())),
            tuple(fref.get("guarded_sentinels", ())),
            fref.get("unresolved_expr"),
            fref.get("array_index"),
            fref.get("array_path"),
        )
        if fsig not in seen_ftrefs:
            seen_ftrefs.add(fsig)
            dedup_field_table_refs.append(fref)

    return (
        direct_calls,
        shop_calls,
        array_call_refs,
        dedup_local,
        local_integer_arrays,
        sorted(unresolved_local_arrays),
        sorted(escaped_global_idents),
        sorted(subtitle_help_targets),
        sorted(event_slot_c_targets),
        dedup_slotc,
        sorted(set(defined_functions)),
        function_calls,
        sorted(queue_mutating_functions),
        sorted(slot_c_mutating_functions),
        sorted(raw_slot_c_mutating_functions),
        sorted(unconditional_slot_c_functions),
        sorted(indirect_call_functions),
        callback_table_refs,
        message_getters,
        getter_call_refs,
        dedup_field_table_refs,
        func_font_summaries,
        cache_overwrite_helper_calls,
        fixed_width_surface_allocations,
        fixed_width_surface_resolvers,
        subtitle_help_calls,
        func_cg_summaries,
    )


def _resolve_dwarf_variable_location(
    die: dict[str, Any],
    debug_info_relocs: Mapping[int, tuple[int, str, int, int, int]],
    sections: Sequence[dict[str, Any]],
) -> tuple[int, int] | None:
    """Resolve a DW_TAG_variable's exact (shndx, section_offset) via .rel.debug_info + DW_OP_addr."""
    loc_raw = die["attrs"].get("DW_AT_location", "")
    addr_match = _DW_OP_ADDR_RE.search(loc_raw)
    if not addr_match:
        return None
    addr = int(addr_match.group(1), 16)
    attr_off = die.get("attr_offsets", {}).get("DW_AT_location")
    if attr_off is None:
        return None
    # In DWARF exprloc: 1-byte ULEB128 length (5), 1-byte DW_OP_addr (0x03), then 4-byte relocated addr.
    for delta in (2, 1, 3, 4):
        rel = debug_info_relocs.get(attr_off + delta)
        if rel is None:
            continue
        _sym_idx, _sym_name, _sym_type, sym_shndx, _sym_val = rel
        if 0 < sym_shndx < len(sections):
            return sym_shndx, addr
    return None


def observe_compile_unit(
    unit: CompileUnit,
    *,
    source_root: Path,
    linker: str | None = None,
    depfile_path: Path | None = None,
    depfile_target: Path | None = None,
    generated_catalog_dir: Path | None = None,
    use_preprocessed: bool = False,
) -> dict[str, Any]:
    """Compile one selected unit with GCC to extract compiler-resolved observations."""
    source_override: Path | None = None
    if (generated_catalog_dir is not None
            and unit["logical_source"] == "src/localized_game_text-catalog.c"):
        if unit["preprocessor_argv"]:
            raise CompiledInputError(
                f"{unit['selected_source']}: generated catalog slot cannot use data preprocessing"
            )
        source_override = Path(generated_catalog_dir) / OUTPUT_SOURCE_NAME

    readelf = _select_readelf(unit, linker=linker)
    with TemporaryDirectory(prefix="fe8-textobs-") as tmpdir:
        tmp = Path(tmpdir)
        pre_path = tmp / "unit.i"
        obj_path = tmp / "unit.o"
        dump_path = tmp / "unit.orig"
        # Step 1: Preprocess with the EXACT selected flags (preserving -O2/-Os,
        # __OPTIMIZE__, __OPTIMIZE_SIZE__, __NO_INLINE__, -DNDEBUG, etc.).
        pre_cmd = _observation_preprocess_command(
            unit,
            preprocessed_output=pre_path,
            source_override=source_override,
            depfile_path=depfile_path,
            depfile_target=depfile_target,
            generated_catalog_dir=generated_catalog_dir,
            use_preprocessed=use_preprocessed,
        )
        try:
            preprocessed = subprocess.run(
                pre_cmd,
                cwd=source_root,
                capture_output=True,
                text=True,
                timeout=90,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise CompiledInputError(
                f"{unit['selected_source']}: native observation preprocess failed: {error}"
            ) from error
        if preprocessed.returncode:
            raise CompiledInputError(
                f"{unit['selected_source']}: native observation preprocess failed:\n"
                + preprocessed.stdout + preprocessed.stderr
            )
        incbin_stubbed_symbols = _extract_and_strip_incbin_stubs(pre_path)

        # Step 2: Compile the exact preprocessed stream at -O0 -g2 so static const
        # tables/structs and DWARF types remain intact without altering #ifdef branches.
        cmd = _observation_compile_preprocessed_command(
            unit,
            preprocessed_input=pre_path,
            object_output=obj_path,
            tree_dump_output=dump_path,
        )
        try:
            compiled = subprocess.run(
                cmd,
                cwd=source_root,
                capture_output=True,
                text=True,
                timeout=90,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise CompiledInputError(
                f"{unit['selected_source']}: native observation compile failed: {error}"
            ) from error
        if compiled.returncode:
            raise CompiledInputError(
                f"{unit['selected_source']}: native observation compile failed:\n"
                + compiled.stdout + compiled.stderr
            )

        sections, relocs, symbols, debug_info_shndx = _parse_elf32(obj_path)
        dies, _ = _parse_dwarf_info(obj_path, readelf)
        (
            valid_struct_fields,
            excluded_struct_fields,
            member_struct_types,
            ordered_struct_members,
            scoped_tag_types,
            local_var_types,
            local_int_array_vars,
            display_names,
            member_byte_signed,
            member_struct_dims,
            member_msg_array_counts,
            union_types,
            anon_struct_members,
        ) = _build_dwarf_struct_field_map(dies)

        plain_char_signed = _detect_plain_char_signed(dies, unit.get("argv", ()))
        typedef_int_specs = _collect_dwarf_int_typedefs(dies)
        dwarf_ptr_elem_specs, dwarf_arr_elem_specs = _collect_dwarf_elem_specs(dies)
        dwarf_ptr_byte_sizes = _collect_dwarf_ptr_byte_sizes(dies)
        dwarf_var_array_specs, dwarf_member_array_specs = _collect_dwarf_buffer_sizes(dies)
        func_param_names: dict[str, set[str]] = {}
        file_scope_var_names: set[str] = set()
        func_return_struct_types: dict[str, str] = {}
        for die in dies.values():
            if die["tag"] == "DW_TAG_subprogram":
                fn_nm = _die_name(dies, die)
                if not fn_nm:
                    continue
                ret_ref = _die_type_ref(dies, die)
                seen_rt: set[int] = set()
                while ret_ref is not None and ret_ref not in seen_rt and ret_ref in dies:
                    seen_rt.add(ret_ref)
                    rd = dies[ret_ref]
                    if rd["tag"] in ("DW_TAG_structure_type", "DW_TAG_union_type"):
                        rname = _die_name(dies, rd)
                        if rname:
                            func_return_struct_types[fn_nm] = rname
                        break
                    if rd["tag"] in (
                        "DW_TAG_pointer_type",
                        "DW_TAG_const_type",
                        "DW_TAG_volatile_type",
                        "DW_TAG_restrict_type",
                        "DW_TAG_typedef",
                    ):
                        ret_ref = _die_type_ref(dies, rd)
                    else:
                        break
                if "DW_AT_declaration" in die["attrs"]:
                    continue
                for c_off in die.get("children", ()):
                    cd = dies.get(c_off)
                    if cd and cd["tag"] == "DW_TAG_formal_parameter":
                        p_nm = _die_name(dies, cd)
                        if p_nm:
                            func_param_names.setdefault(fn_nm, set()).add(p_nm)
            elif die["tag"] == "DW_TAG_variable" and die["depth"] == 1:
                v_nm = _die_name(dies, die)
                if v_nm:
                    file_scope_var_names.add(v_nm)

        # Index defined ELF OBJECT and FUNC symbols by exact (shndx, offset) and exact name,
        # plus preserve STB_LOCAL vs STB_GLOBAL vs STB_WEAK binding independently of text refs.
        elf_by_loc: dict[tuple[int, int], dict[str, Any]] = {}
        elf_func_by_loc: dict[tuple[int, int], dict[str, Any]] = {}
        elf_by_exact_name: dict[str, dict[str, Any]] = {}
        unit_static_defined_names: set[str] = set()
        elf_external_names: set[str] = set()
        defined_functions: set[str] = set()
        local_defined_functions: set[str] = set()
        global_defined_functions: set[str] = set()
        global_symbol_bindings: dict[str, str] = {}

        def _elf_bind_label(bind_val: int) -> str:
            if bind_val == 1:
                return "global"
            if bind_val == 2:
                return "weak"
            return f"bind:{bind_val}"

        for sym in symbols:
            sname = sym["name"]
            if not sname or sname.startswith("$"):
                continue
            if sym["bind"] in (1, 2):
                elf_external_names.add(sname)
            if sym["shndx"] == 0 or sym["shndx"] >= len(sections):
                continue
            if sym["type"] == 2:  # STT_FUNC
                defined_functions.add(sname)
                elf_func_by_loc[(sym["shndx"], sym["value"] & ~1)] = sym
                if sym["bind"] == 0:
                    local_defined_functions.add(sname)
                else:
                    global_defined_functions.add(sname)
                    global_symbol_bindings[sname] = _elf_bind_label(sym["bind"])
                continue
            if sym["type"] not in (0, 1):  # STT_NOTYPE / STT_OBJECT
                continue
            if sym["bind"] == 0:
                unit_static_defined_names.add(sname)
            else:
                global_symbol_bindings[sname] = _elf_bind_label(sym["bind"])
            if sym["size"] <= 0:
                continue
            loc = (sym["shndx"], sym["value"])
            # Prefer STT_OBJECT over STT_NOTYPE at the same location.
            if loc not in elf_by_loc or sym["type"] == 1:
                elf_by_loc[loc] = sym
            prev_exact = elf_by_exact_name.get(sname)
            if (
                prev_exact is None
                or (sym["bind"] == 1 and prev_exact["bind"] != 1)
                or (sym["bind"] == 2 and prev_exact["bind"] == 0)
            ):
                elf_by_exact_name[sname] = sym
        defined_functions = local_defined_functions | global_defined_functions

        # Prove unit-local const pointer arrays whose every slot is non-NULL in ELF
        # (used to identify static locale-dispatch helpers that bypass a fallback call).
        nonnull_local_ptr_arrays: set[str] = set()
        for die in dies.values():
            if die["tag"] != "DW_TAG_variable" or die["depth"] != 1:
                continue
            if "DW_AT_declaration" in die["attrs"] or "DW_AT_location" not in die["attrs"]:
                continue
            v_nm = _die_name(dies, die)
            if not v_nm or v_nm not in unit_static_defined_names:
                continue
            toff = _die_type_ref(dies, die)
            if toff is None or not _is_dwarf_const_type(dies, toff):
                continue
            udie, _ = _unwrap_type(dies, toff)
            if udie is None or udie["tag"] != "DW_TAG_array_type":
                continue
            edie, _ = _unwrap_type(dies, _die_ref(udie, "DW_AT_type"))
            if edie is None or edie["tag"] != "DW_TAG_pointer_type":
                continue
            ptr_dims = [
                _subrange_count(dies[c_off])
                for c_off in udie["children"]
                if dies[c_off]["tag"] == "DW_TAG_subrange_type"
            ]
            if len(ptr_dims) != 1 or ptr_dims[0] is None or ptr_dims[0] <= 0:
                continue
            ptr_count = int(ptr_dims[0])
            sym_rec = elf_by_exact_name.get(v_nm)
            if sym_rec is None or sym_rec["bind"] != 0 or sym_rec["size"] != ptr_count * 4:
                continue
            sec = sections[sym_rec["shndx"]]
            sec_relocs = relocs.get(sym_rec["shndx"], {})
            sec_data = sec["data"]
            all_nonnull = True
            for slot_i in range(ptr_count):
                slot_off = sym_rec["value"] + slot_i * 4
                if slot_off in sec_relocs:
                    continue
                if slot_off + 4 <= len(sec_data):
                    (word,) = struct.unpack_from("<I", sec_data, slot_off)
                    if word != 0:
                        continue
                all_nonnull = False
                break
            if all_nonnull:
                nonnull_local_ptr_arrays.add(v_nm)

        global_array_buffer_specs: dict[str, list[Any]] = {}
        for (sc_fn, v_nm), v_spec in dwarf_var_array_specs.items():
            if sc_fn is not None or v_spec is None:
                continue
            if v_nm in unit_static_defined_names or v_nm not in global_symbol_bindings:
                continue
            if dwarf_arr_elem_specs.get((None, v_nm)) is None:
                continue
            global_array_buffer_specs[v_nm] = [v_spec[0], list(v_spec[1])]

        dump_text = dump_path.read_text(encoding="utf-8", errors="replace") if dump_path.is_file() else ""
        (
            direct_calls,
            shop_calls,
            array_call_refs,
            local_fields,
            local_integer_arrays,
            unresolved_local_arrays,
            escaped_global_idents,
            subtitle_help_targets,
            event_slot_c_targets,
            event_slot_c_calls,
            tree_defined_functions,
            function_calls,
            queue_mutating_functions,
            slot_c_mutating_functions,
            raw_slot_c_mutating_functions,
            unconditional_slot_c_functions,
            indirect_call_functions,
            callback_table_refs,
            message_getters,
            getter_call_refs,
            field_table_refs,
            func_font_summaries,
            cache_overwrite_helper_calls,
            fixed_width_surface_allocations,
            fixed_width_surface_resolvers,
            subtitle_help_calls,
            func_cg_summaries,
        ) = _parse_tree_original(
            dump_text,
            valid_struct_fields=valid_struct_fields,
            excluded_struct_fields=excluded_struct_fields,
            member_struct_types=member_struct_types,
            ordered_struct_members=ordered_struct_members,
            scoped_tag_types=scoped_tag_types,
            local_var_types=local_var_types,
            local_int_array_vars=local_int_array_vars,
            display_names=display_names,
            plain_char_signed=plain_char_signed,
            typedef_int_specs=typedef_int_specs,
            member_byte_signed=member_byte_signed,
            member_struct_dims=member_struct_dims,
            member_msg_array_counts=member_msg_array_counts,
            union_types=union_types,
            anon_struct_members=anon_struct_members,
            dwarf_ptr_elem_specs=dwarf_ptr_elem_specs,
            dwarf_arr_elem_specs=dwarf_arr_elem_specs,
            dwarf_ptr_byte_sizes=dwarf_ptr_byte_sizes,
            func_param_names=func_param_names,
            file_scope_var_names=file_scope_var_names,
            func_return_struct_types=func_return_struct_types,
            dwarf_var_array_specs=dwarf_var_array_specs,
            dwarf_member_array_specs=dwarf_member_array_specs,
            local_defined_functions=local_defined_functions,
            nonnull_local_ptr_arrays=nonnull_local_ptr_arrays,
        )
        defined_functions |= set(tree_defined_functions)
        referenced_arrays = (
            {ref["symbol"] for ref in array_call_refs}
            | {fref["symbol"] for fref in field_table_refs}
            | {rec["symbol"] for rec in event_slot_c_calls if rec.get("symbol")}
            | {
                a["symbol"]
                for g in message_getters.values()
                for a in g.get("arrays", ())
                if a.get("symbol")
            }
            | {
                lref["symbol"]
                for entry in (*direct_calls, *array_call_refs, *getter_call_refs)
                for lref in entry.get("dest_buffer_limit_refs", ())
                if lref.get("kind") in ("limit_array", "limit_scalar_global") and lref.get("symbol")
            }
            | _GLOBAL_TRACKED_ARRAYS
        )
        for w_fn, (_, w_tbl) in WRAPPER_OFFSET_CALLS.items():
            if w_fn in defined_functions:
                referenced_arrays.add(w_tbl)

        # Follow ELF data-section relocations from dispatched menu/proc tables
        # (e.g. StartMenu(&MenuDef_RouteSplit) -> MenuItemDef_RouteSplit ->
        # Command_EirikaMode / Command_EphraimMode) into function_calls so callback
        # traversal reaches real dispatched handlers without guessing sibling functions.
        if callback_table_refs:
            for caller_fn, disp_pairs in callback_table_refs.items():
                dispatched_fns: set[str] = set()
                seen_objs: set[tuple[int, int]] = set()
                obj_queue: list[tuple[dict[str, Any], int]] = []
                resolved_dispatchers: set[str] = set()
                unresolved_dispatchers: set[str] = set()
                for d_fn, tname in disp_pairs:
                    tsym = elf_by_exact_name.get(tname)
                    if tsym is not None:
                        obj_queue.append((tsym, 0))
                        if d_fn:
                            resolved_dispatchers.add(d_fn)
                    elif d_fn:
                        unresolved_dispatchers.add(d_fn)
                resolved_dispatchers -= unresolved_dispatchers
                while obj_queue:
                    cur_obj, depth = obj_queue.pop()
                    okey = (cur_obj["shndx"], cur_obj["value"])
                    if okey in seen_objs or depth > 4:
                        continue
                    seen_objs.add(okey)
                    osec_rmap = relocs.get(cur_obj["shndx"], {})
                    osec_data = sections[cur_obj["shndx"]]["data"]
                    ostart = cur_obj["value"]
                    oend = ostart + cur_obj["size"]
                    for r_off, (r_sym_idx, r_sym_name, r_sym_type, r_sym_shndx, _r_sym_val) in osec_rmap.items():
                        if not (ostart <= r_off < oend):
                            continue
                        target_func: dict[str, Any] | None = None
                        target_data: dict[str, Any] | None = None
                        if r_sym_type == 3 and 0 < r_sym_shndx < len(sections):  # STT_SECTION
                            if r_off + 4 <= len(osec_data):
                                (addend,) = struct.unpack_from("<I", osec_data, r_off)
                                target_func = elf_func_by_loc.get((r_sym_shndx, addend & ~1))
                                target_data = elf_by_loc.get((r_sym_shndx, addend))
                        elif r_sym_name and not r_sym_name.startswith("$"):
                            rsym = symbols[r_sym_idx] if r_sym_idx < len(symbols) else None
                            if rsym is not None and rsym["type"] == 2:
                                target_func = rsym
                            elif rsym is not None and rsym["type"] in (0, 1) and rsym["size"] > 0:
                                target_data = rsym
                            elif r_sym_name in defined_functions:
                                dispatched_fns.add(r_sym_name)
                        if target_func is not None and target_func["name"]:
                            dispatched_fns.add(target_func["name"])
                        elif target_data is not None:
                            obj_queue.append((target_data, depth + 1))
                if dispatched_fns or resolved_dispatchers:
                    existing = set(function_calls.get(caller_fn, ())) - resolved_dispatchers
                    merged = sorted(existing | (dispatched_fns - {caller_fn}))
                    if merged:
                        function_calls[caller_fn] = merged
                    elif caller_fn in function_calls:
                        del function_calls[caller_fn]

        debug_info_relocs = (
            relocs.get(debug_info_shndx, {}) if debug_info_shndx is not None else {}
        )

        # Preserve each retained struct owner's ELF linkage ("local" for automatic or
        # file-scope STB_LOCAL static symbols, "external" for cross-TU global/weak owners)
        # so retained-field joins never cross unrelated file-scope static owners (4931796856).
        def _sym_owner_binding(owner_name: str) -> str:
            if str(owner_name).startswith("<local:") or owner_name in unit_static_defined_names:
                return "local"
            return "external"

        retained_fields: list[dict[str, Any]] = []
        for lf in local_fields:
            lf_rec = dict(lf)
            lf_rec["owner_binding"] = _sym_owner_binding(str(lf_rec["symbol"]))
            retained_fields.append(lf_rec)
        for fref in field_table_refs:
            fref["owner_binding"] = _sym_owner_binding(str(fref["field_symbol"]))
        for ref in array_call_refs:
            if str(ref.get("symbol", "")).startswith("<retained_field:"):
                ref_owner = ref.get("owner_symbol")
                if ref_owner:
                    ref["owner_binding"] = _sym_owner_binding(str(ref_owner))
        integer_arrays: dict[str, list[int]] = {}
        global_integer_arrays: dict[str, list[int]] = {}
        integer_scalars: dict[str, int] = {}
        global_integer_scalars: dict[str, int] = {}
        unit_mutable_scalars: set[str] = set()
        global_mutable_scalars: set[str] = set()
        unit_mutable_arrays: set[str] = set()
        global_mutable_arrays: set[str] = set()
        unit_incbin_arrays: set[str] = set()
        global_incbin_arrays: set[str] = set()
        unit_relocated_arrays: set[str] = set()
        global_relocated_arrays: set[str] = set()
        incbin_typed_consumers: list[dict[str, str]] = []
        event_messages: list[dict[str, Any]] = []
        event_portraits: list[dict[str, Any]] = []
        event_continuations: list[dict[str, Any]] = []
        unit_event_ir: dict[str, dict[str, Any]] = {}
        cg_proc_scripts: list[dict[str, Any]] = []
        proc_script_ranges: set[tuple[int, int, int]] = set()
        referenced_local_functions: set[str] = set()
        referenced_global_functions: set[str] = set()
        unit_call_target_relocs: set[tuple[int, int]] = set()
        global_event_ir_names: set[str] = set()
        weak_global_event_ir_names: set[str] = set()
        seen_locations: set[tuple[int, int, int]] = set()

        for die in dies.values():
            if die["tag"] != "DW_TAG_variable":
                continue
            if "DW_AT_declaration" in die["attrs"]:
                continue
            if "DW_AT_location" not in die["attrs"]:
                continue
            name = _die_name(dies, die)
            if not name:
                continue
            type_off = _die_type_ref(dies, die)
            if type_off is None:
                continue

            resolved = _resolve_dwarf_variable_location(die, debug_info_relocs, sections)
            sym: dict[str, Any] | None = None
            if resolved is not None:
                shndx, offset = resolved
                exact_sym = elf_by_exact_name.get(name)
                if exact_sym is not None and (exact_sym["shndx"], exact_sym["value"]) == (shndx, offset):
                    sym = exact_sym
                else:
                    sym = elf_by_loc.get((shndx, offset))
                size = sym["size"] if sym is not None else (_type_byte_size(dies, type_off) or 0)
                if sym is not None:
                    is_global = sym["bind"] != 0
                    is_weak_global = sym["bind"] == 2
                else:
                    is_global = "DW_AT_external" in die["attrs"]
                    is_weak_global = False
            else:
                sym = elf_by_exact_name.get(name)
                if sym is None:
                    continue
                shndx, offset, size = sym["shndx"], sym["value"], sym["size"]
                is_global = sym["bind"] != 0
                is_weak_global = sym["bind"] == 2

            if is_global and name not in global_symbol_bindings:
                global_symbol_bindings[name] = (
                    _elf_bind_label(sym["bind"]) if sym is not None else "global"
                )

            if size <= 0 or shndx <= 0 or shndx >= len(sections):
                continue
            loc_key = (shndx, offset, size)
            if loc_key in seen_locations:
                continue
            seen_locations.add(loc_key)

            sec = sections[shndx]
            if offset + size > len(sec["data"]):
                continue
            raw = sec["data"][offset : offset + size]
            sec_relocs = relocs.get(shndx, {})
            rmap: dict[int, str] = {}
            ev_rmap: dict[int, tuple[str, int]] = {}
            for r_off, entry in sec_relocs.items():
                if offset <= r_off < offset + size:
                    rel_local = r_off - offset
                    _r_sym_idx, r_sym_name, r_sym_type, r_sym_shndx, _r_sym_val = entry
                    resolved_name = r_sym_name
                    entry_offset = 0
                    if r_sym_type == 3 and 0 < r_sym_shndx < len(sections):  # STT_SECTION
                        if rel_local + 4 <= len(raw):
                            (addend,) = struct.unpack_from("<I", raw, rel_local)
                            target_sym = (
                                elf_by_loc.get((r_sym_shndx, addend))
                                or elf_func_by_loc.get((r_sym_shndx, addend & ~1))
                            )
                            if target_sym is None:
                                for (t_shndx, t_off), cand in elf_by_loc.items():
                                    if t_shndx == r_sym_shndx and t_off <= addend < t_off + cand["size"]:
                                        target_sym = cand
                                        entry_offset = addend - t_off
                                        break
                            if target_sym is not None:
                                resolved_name = target_sym["name"]
                    elif rel_local + 4 <= len(raw):
                        (entry_offset,) = struct.unpack_from("<I", raw, rel_local)
                    rmap[rel_local] = resolved_name
                    ev_rmap[rel_local] = (resolved_name, entry_offset)
            rset = set(rmap)

            event_typedef = _event_array_typedef(dies, type_off)
            if name in incbin_stubbed_symbols:
                # Never publish fabricated {0} stub values for INCBIN-initialized data;
                # reject INCBIN-backed event scripts / message-bearing structs directly,
                # and record scalar table identity so any consumer referencing it fails closed.
                if event_typedef is not None:
                    incbin_typed_consumers.append({"symbol": name, "kind": event_typedef})
                elif _type_contains_message_fields(dies, type_off):
                    incbin_typed_consumers.append({"symbol": name, "kind": "retained-struct"})
                unit_incbin_arrays.add(name)
                if is_global:
                    global_incbin_arrays.add(name)
                continue

            if event_typedef is not None:
                # Key by resolved ELF symbol name (e.g. `script.0`, `script.1`) so
                # function-scoped `static const EventScr script[]` arrays never overwrite
                # one another and stay aligned with ELF relocation targets.
                ev_key = (
                    sym["name"]
                    if (sym is not None and sym.get("name"))
                    else f"{name}@{shndx}:{offset}"
                )
                ir = _parse_eventscr_ir(ev_key, raw, ev_rmap, event_typedef=event_typedef)
                if ir is not None:
                    for rel_off in ir.pop("call_reloc_offsets", ()):
                        unit_call_target_relocs.add((shndx, offset + rel_off))
                    unit_event_ir[ev_key] = ir
                    if is_global:
                        global_event_ir_names.add(ev_key)
                        if ev_key not in global_symbol_bindings:
                            global_symbol_bindings[ev_key] = (
                                _elf_bind_label(sym["bind"]) if sym is not None else "global"
                            )
                        if is_weak_global or global_symbol_bindings.get(ev_key) == "weak":
                            weak_global_event_ir_names.add(ev_key)
                continue

            if _is_proccmd_array_type(dies, type_off):
                proc_script_ranges.add((shndx, offset, offset + size))
                proc_ops: list[list[Any]] = []
                for p_off in range(0, len(raw) - (len(raw) % 8), 8):
                    p_op, p_imm = struct.unpack_from("<hh", raw, p_off)
                    p_tgt = rmap.get(p_off + 4)
                    if p_op == 0x00:
                        proc_ops.append(["end"])
                    elif p_op in (0x02, 0x03, 0x04, 0x16, 0x18) and p_tgt:
                        proc_ops.append(["call", p_op, p_tgt, p_tgt in local_defined_functions])
                    elif p_op == 0x14:
                        if p_tgt == "CgTextExists":
                            proc_ops.append(["wait_cg"])
                        elif p_tgt:
                            proc_ops.append(["call", p_op, p_tgt, p_tgt in local_defined_functions])
                    elif p_op in (0x08, 0x09) and p_tgt == "gProcScr_CgTextMain":
                        proc_ops.append(["wait_cg"])
                    elif p_op == 0x0B:
                        proc_ops.append(["label", p_imm])
                    elif p_op == 0x0C:
                        proc_ops.append(["goto", p_imm])
                    elif p_op == 0x0D and p_tgt:
                        proc_ops.append(["jump", p_tgt, p_tgt in unit_static_defined_names])
                    elif p_op in (0x0E, 0x10):
                        proc_ops.append(["yield"])
                if proc_ops:
                    p_key = (
                        sym["name"]
                        if (sym is not None and sym.get("name"))
                        else f"{name}@{shndx}:{offset}"
                    )
                    cg_proc_scripts.append({
                        "symbol": p_key,
                        "binding": (
                            "weak" if is_weak_global else ("global" if is_global else "local")
                        ),
                        "ops": proc_ops,
                    })
                continue

            if name not in _EXCLUDED_GLOBAL_ARRAYS:
                if name in referenced_arrays or is_global:
                    arr_has_reloc: list[bool] = []
                    arr_vals = _extract_integer_array(
                        dies, type_off, raw, rset,
                        allow_byte_elements=True,
                        has_reloc_out=arr_has_reloc,
                    )
                    if arr_vals is not None:
                        is_mutable_arr = bool(sec["flags"] & 0x1) and not _is_dwarf_const_type(
                            dies, type_off
                        )
                        if name in referenced_arrays:
                            integer_arrays[name] = arr_vals
                            if is_mutable_arr:
                                unit_mutable_arrays.add(name)
                            if arr_has_reloc:
                                unit_relocated_arrays.add(name)
                        if is_global and name not in _EXCLUDED_GLOBAL_ARRAYS:
                            global_integer_arrays[name] = arr_vals
                            if is_mutable_arr:
                                global_mutable_arrays.add(name)
                            if arr_has_reloc:
                                global_relocated_arrays.add(name)
                    else:
                        # Extract scalar integer globals (e.g. `CONST_DATA int gMid_Lv = 0x4E7` in
                        # src/statscreen.c:2910 and mutable globals, 4929398130, 4929698889, 4930248483).
                        sc_spec = _scalar_int_spec(dies, type_off)
                        if sc_spec is not None and sc_spec[0] in (1, 2, 4):
                            sc_sz, sc_signed = sc_spec
                            is_mutable_sc = bool(sec["flags"] & 0x1) and not _is_dwarf_const_type(
                                dies, type_off
                            )
                            if not _has_reloc(rset, 0, sc_sz):
                                sc_val = (
                                    0
                                    if sec.get("type") == "SHT_NOBITS" or len(raw) < sc_sz
                                    else _read_int(raw, 0, sc_sz, sc_signed)
                                )
                                if name in referenced_arrays:
                                    integer_scalars[name] = sc_val
                                    if is_mutable_sc:
                                        unit_mutable_scalars.add(name)
                                if is_global:
                                    global_integer_scalars[name] = sc_val
                                    if is_mutable_sc:
                                        global_mutable_scalars.add(name)
                # Extract finite integer-array members of struct/union/array-of-struct symbols (4927398506).
                need_member_arrays = is_global or any(
                    r.startswith(f"{name}.") or r.startswith(f"{name}[].")
                    for r in referenced_arrays
                )
                if need_member_arrays:
                    mem_arrays: dict[str, list[int]] = {}
                    mem_relocs: set[str] = set()
                    mem_specs: dict[str, tuple[int, bool]] = {}
                    _collect_member_integer_arrays(
                        dies,
                        type_off,
                        raw,
                        rset,
                        0,
                        name,
                        mem_arrays,
                        mem_relocs,
                        mem_specs,
                        referenced_arrays=referenced_arrays,
                        max_bytes=len(raw),
                    )
                    if mem_arrays:
                        is_mutable_struct = bool(sec["flags"] & 0x1) and not _is_dwarf_const_type(
                            dies, type_off
                        )
                        for m_name, m_vals in mem_arrays.items():
                            if m_name in mem_specs:
                                dwarf_arr_elem_specs[(None, m_name)] = mem_specs[m_name]
                            if m_name in referenced_arrays:
                                integer_arrays[m_name] = m_vals
                                if is_mutable_struct:
                                    unit_mutable_arrays.add(m_name)
                                if m_name in mem_relocs:
                                    unit_relocated_arrays.add(m_name)
                            if is_global:
                                global_integer_arrays[m_name] = m_vals
                                if is_mutable_struct:
                                    global_mutable_arrays.add(m_name)
                                if m_name in mem_relocs:
                                    global_relocated_arrays.add(m_name)

            rf_start = len(retained_fields)
            _collect_struct_fields(
                dies,
                type_off,
                raw,
                rset,
                0,
                name,
                retained_fields,
                max_bytes=len(raw),
                rel_map=rmap,
            )
            dwarf_owner_binding = "external" if is_global else "local"
            for rf_item in retained_fields[rf_start:]:
                rf_item["owner_binding"] = dwarf_owner_binding
                if is_weak_global:
                    rf_item["weak_definition"] = True

        # Collect symbols referenced by any ELF relocation outside EventScr 0x0A CALL
        # operands, separating private unit-local (STB_LOCAL) references from external
        # references so a private static script in unit C never blocks suppression of
        # an unrelated external call-only helper of the same spelling in unit A.
        local_non_call_referenced_events: set[str] = set()
        external_non_call_referenced_events: set[str] = set()
        for sec_idx, sec_rmap in relocs.items():
            if not (0 < sec_idx < len(sections)):
                continue
            rsec = sections[sec_idx]
            if rsec["type"] != 1 or not (rsec["flags"] & 0x2):
                continue
            rsec_data = rsec["data"]
            for r_off, (r_sym_idx, r_sym_name, r_sym_type, r_sym_shndx, _r_sym_val) in sec_rmap.items():
                if (sec_idx, r_off) in unit_call_target_relocs:
                    continue
                if r_sym_type == 3 and 0 < r_sym_shndx < len(sections):
                    if r_off + 4 <= len(rsec_data):
                        (addend,) = struct.unpack_from("<I", rsec_data, r_off)
                        target_sym = elf_by_loc.get((r_sym_shndx, addend))
                        if target_sym is not None and target_sym["name"] in unit_event_ir:
                            if target_sym["bind"] == 0:
                                local_non_call_referenced_events.add(target_sym["name"])
                            else:
                                external_non_call_referenced_events.add(target_sym["name"])
                elif r_sym_name and not r_sym_name.startswith("$"):
                    sym_rec = symbols[r_sym_idx] if r_sym_idx < len(symbols) else None
                    if sym_rec is not None and sym_rec["type"] in (0, 1):
                        if sym_rec["bind"] == 0:
                            local_non_call_referenced_events.add(r_sym_name)
                        else:
                            external_non_call_referenced_events.add(r_sym_name)
        unit_non_call_referenced_events = (
            local_non_call_referenced_events | external_non_call_referenced_events
        )

        # Second pass: run exact interprocedural CFG decode within this unit,
        # compute transitive replay roots (any script reaching an external CALL
        # directly or via local callees), and retain the complete reachable local
        # closure for every replay root and exported global script.
        local_callees: dict[str, set[str]] = {}
        local_callers: dict[str, set[str]] = {}
        direct_ext_callers: set[str] = set()
        ev_direct_asmc: set[str] = set()
        ev_direct_queue: set[str] = set()
        ev_direct_slotc_read: set[str] = set()
        for ev_name, ev_ir in unit_event_ir.items():
            for inst in ev_ir["insts"]:
                if inst[0] == 0x0D:
                    ev_direct_asmc.add(ev_name)
                elif inst[0] == 0x07:
                    ev_direct_queue.add(ev_name)
                    if inst[1] == 0 and inst[2] == 0xC:
                        ev_direct_slotc_read.add(ev_name)
                elif inst[0] == 0x06:
                    if ((inst[2] >> 4) & 0xF) == 0xC or ((inst[2] >> 8) & 0xF) == 0xC:
                        ev_direct_slotc_read.add(ev_name)
                elif inst[0] in (0x0A, 0x0B):
                    if inst[5] and inst[5] not in _BUILTIN_EVENT_CALLS:
                        callee = inst[5]
                        if callee in ("EventScr_Tutorial_Exec0", "EventScr_Tutorial_Exec1"):
                            ev_direct_queue.add(ev_name)
                        if callee in unit_event_ir:
                            local_callees.setdefault(ev_name, set()).add(callee)
                            local_callers.setdefault(callee, set()).add(ev_name)
                            if callee in weak_global_event_ir_names:
                                direct_ext_callers.add(ev_name)
                        else:
                            direct_ext_callers.add(ev_name)
                    elif not inst[4] and inst[3] is not None and (inst[3] & 0x80000000):
                        # Indirect CALL(-1) / ENQUEUE_CALL(-1) via gEventSlots[2]: replay cross-unit.
                        direct_ext_callers.add(ev_name)
                elif inst[0] == 0x05 and inst[5] and inst[5] in unit_event_ir:
                    # Relocated SVAL script target: retain local script in exported closure.
                    callee = inst[5]
                    local_callees.setdefault(ev_name, set()).add(callee)
                    local_callers.setdefault(callee, set()).add(ev_name)
                    if callee in weak_global_event_ir_names:
                        direct_ext_callers.add(ev_name)
        # Compute replay eligibility across reachable local CALLs so parents that
        # split queue pushes/ASMC/dequeues or ASMC/Slot-C reads into local helpers
        # are always replayed with the full cross-unit ASMC mutation oracles.
        for ev_name in unit_event_ir:
            seen_loc: set[str] = set()
            lstack = [ev_name]
            reaches_asmc = False
            reaches_queue_or_slotc = False
            while lstack:
                cur_loc = lstack.pop()
                if cur_loc in seen_loc:
                    continue
                seen_loc.add(cur_loc)
                if cur_loc in ev_direct_asmc:
                    reaches_asmc = True
                if cur_loc in ev_direct_queue or cur_loc in ev_direct_slotc_read:
                    reaches_queue_or_slotc = True
                if reaches_asmc and reaches_queue_or_slotc:
                    direct_ext_callers.add(ev_name)
                    break
                for c_loc in local_callees.get(cur_loc, ()):
                    if c_loc not in seen_loc:
                        lstack.append(c_loc)

        external_call_event_roots_set: set[str] = set()
        rev_stack = list(direct_ext_callers)
        while rev_stack:
            cur_ev = rev_stack.pop()
            if cur_ev in external_call_event_roots_set:
                continue
            external_call_event_roots_set.add(cur_ev)
            for caller_ev in local_callers.get(cur_ev, ()):
                if caller_ev not in external_call_event_roots_set:
                    rev_stack.append(caller_ev)

        exported_names: set[str] = set()
        fwd_stack = list(external_call_event_roots_set | global_event_ir_names)
        while fwd_stack:
            cur_ev = fwd_stack.pop()
            if cur_ev in exported_names or cur_ev not in unit_event_ir:
                continue
            exported_names.add(cur_ev)
            for callee_ev in local_callees.get(cur_ev, ()):
                if callee_ev not in exported_names:
                    fwd_stack.append(callee_ev)

        exported_event_ir: dict[str, dict[str, Any]] = {
            ev_name: unit_event_ir[ev_name] for ev_name in sorted(exported_names)
        }

        unit_entry_roots = [
            ev_name
            for ev_name in unit_event_ir
            if ev_name not in local_callers or ev_name in unit_non_call_referenced_events
        ]
        unit_entry_roots_set = set(unit_entry_roots)
        visited_via_call: set[tuple[int, str]] = set()
        for ev_name in unit_entry_roots:
            ev_msgs, ev_ports, ev_conts = _decode_eventscr_ir(
                ev_name,
                unit_event_ir,
                called_targets_out=visited_via_call,
                strict_unknown_queue=False,
            )
            event_messages.extend(ev_msgs)
            event_portraits.extend(ev_ports)
            event_continuations.extend(ev_conts)
        for ev_name in unit_event_ir:
            if ev_name in unit_entry_roots_set or (0, ev_name) in visited_via_call:
                continue
            ev_msgs, ev_ports, ev_conts = _decode_eventscr_ir(
                ev_name, unit_event_ir, strict_unknown_queue=False
            )
            event_messages.extend(ev_msgs)
            event_portraits.extend(ev_ports)
            event_continuations.extend(ev_conts)
        external_call_event_roots = sorted(
            ev_name
            for ev_name in external_call_event_roots_set
            if ev_name in unit_entry_roots_set or (0, ev_name) not in visited_via_call
        )

        # Include file-scope data-initializer relocations (e.g. `u16 *p = gIds;`)
        # in mutable-table escape analysis while preserving local/global symbol binding.
        data_escaped_local: set[str] = set()
        data_escaped_global: set[str] = set()
        # Strict read-only allowlist for struct-table pointer relocations (4930248483, 4931424575):
        # Collect exact non-pointer scalar fields of each struct/union holder, and mark a struct
        # holder escaped UNLESS every occurrence across all units is strictly either (a) a non-pointer
        # scalar field read (`holder[i].x`) or (b) an immediate rvalue dereference (`*holder[i].msg[...]`)
        # not on an assignment/mutation LHS. Passing `gRef.ptr` to a function (`SetId(gRef.ptr)`)
        # or copying it (`q = gRef.ptr`) fails closed in both single-unit and cross-unit builds.
        struct_holder_names: set[str] = set()
        struct_holder_nonptr_fields: dict[str, set[str]] = {}
        for die in dies.values():
            if die["tag"] != "DW_TAG_variable":
                continue
            dname = _die_name(dies, die)
            dtype = _die_type_ref(dies, die)
            if not dname or dtype is None:
                continue
            cur_t: int | None = dtype
            seen_t: set[int] = set()
            while cur_t is not None and cur_t in dies and cur_t not in seen_t:
                seen_t.add(cur_t)
                td = dies[cur_t]
                if td["tag"] in (
                    "DW_TAG_typedef",
                    "DW_TAG_const_type",
                    "DW_TAG_volatile_type",
                    "DW_TAG_array_type",
                ):
                    cur_t = _die_type_ref(dies, td)
                    continue
                break
            if cur_t is not None and cur_t in dies and dies[cur_t]["tag"] in ("DW_TAG_structure_type", "DW_TAG_union_type"):
                struct_holder_names.add(dname)
                np_fields: set[str] = set()
                for child_off in dies[cur_t].get("children", ()):
                    cd = dies.get(child_off)
                    if cd and cd["tag"] == "DW_TAG_member":
                        mname = _die_name(dies, cd)
                        mtype = _die_type_ref(dies, cd)
                        if mname and mtype is not None and _scalar_int_spec(dies, mtype) is not None:
                            np_fields.add(mname)
                struct_holder_nonptr_fields[dname] = np_fields

        def _is_holder_usage_strictly_readonly(holder: str, text_dump: str, nonptr_fields: set[str]) -> bool:
            if not text_dump or holder not in text_dump:
                return True
            h_esc = re.escape(holder)
            for hm in re.finditer(rf"(?<![.\w>])\b{h_esc}\b", text_dump):
                ls = text_dump.rfind("\n", 0, hm.start()) + 1
                if text_dump[ls : hm.start()].lstrip().startswith(";;"):
                    continue
                # Extract immediate suffix after `holder` (subscripts & member accesses).
                rest = text_dump[hm.end() : min(len(text_dump), hm.end() + 180)]
                # Check if this occurrence accesses a proven non-pointer scalar field (e.g. `.x`, `.y`)
                # with NO write operator following it.
                m_fld = re.match(r"^\s*(?:\[[^\]]*\]\s*)*\.\s*([A-Za-z_]\w*)\b", rest)
                if m_fld is not None and m_fld.group(1) in nonptr_fields:
                    after_f = rest[m_fld.end() :].lstrip()
                    if not re.match(r"^(?:\+\+|--|[+\-*/%&|^]?=(?!=))", after_f):
                        continue
                # Otherwise, REQUIRE an immediate rvalue `*` dereference (`*holder...`) with NO LHS write!
                pre = text_dump[max(ls, hm.start() - 60) : hm.start()].rstrip()
                if not re.search(r"\*\s*(?:\(\s*)*$", pre):
                    return False
                # Reject any assignment/mutation right after the dereference chain (`*holder.ptr = ...`).
                stmt_tail = text_dump[hm.end() : text_dump.find(";", hm.end()) if text_dump.find(";", hm.end()) != -1 else len(text_dump)]
                if re.match(r"^[^,;()]*\)\s*(?:\+\+|--|[+\-*/%&|^]?=(?!=))", stmt_tail) or re.match(
                    r"^(?:\s*(?:\[[^\]]*\]|\.\s*\w+|->\s*\w+))*\s*(?:\+\+|--|[+\-*/%&|^]?=(?!=))",
                    stmt_tail,
                ):
                    return False
            return True

        data_scalar_escaped_local: set[str] = set()
        data_scalar_escaped_global: set[str] = set()
        data_scalar_struct_edges_local: list[tuple[str, str]] = []
        data_scalar_struct_edges_global: list[tuple[str, str]] = []
        for sec_idx, sec_rmap in relocs.items():
            if not (0 < sec_idx < len(sections)):
                continue
            rsec = sections[sec_idx]
            # Only allocated non-executable PROGBITS data sections (.data, .rodata, .data.rel*).
            if rsec["type"] != 1 or not (rsec["flags"] & 0x2) or (rsec["flags"] & 0x4):
                continue
            rsec_data = rsec["data"]
            for r_off, (r_sym_idx, r_sym_name, r_sym_type, r_sym_shndx, _r_sym_val) in sec_rmap.items():
                holder_name: str | None = None
                for (h_shndx, h_off), h_cand in elf_by_loc.items():
                    if h_shndx == sec_idx and h_off <= r_off < h_off + h_cand["size"]:
                        holder_name = h_cand["name"]
                        break
                t_name: str | None = None
                t_is_local = False
                if r_sym_type == 3 and 0 < r_sym_shndx < len(sections):  # STT_SECTION
                    if r_off + 4 <= len(rsec_data):
                        (addend,) = struct.unpack_from("<I", rsec_data, r_off)
                        target_sym = elf_by_loc.get((r_sym_shndx, addend))
                        if target_sym is None:
                            for (t_shndx, t_off), cand in elf_by_loc.items():
                                if t_shndx == r_sym_shndx and t_off <= addend < t_off + cand["size"]:
                                    target_sym = cand
                                    break
                        if target_sym is not None:
                            t_name = target_sym["name"]
                            t_is_local = target_sym["bind"] == 0
                elif r_sym_name and not r_sym_name.startswith("$"):
                    sym_rec = symbols[r_sym_idx] if r_sym_idx < len(symbols) else None
                    if sym_rec is not None and sym_rec["type"] in (0, 1):
                        t_name = r_sym_name
                        t_is_local = sym_rec["bind"] == 0
                if t_name is not None:
                    if t_is_local:
                        data_escaped_local.add(t_name)
                        if holder_name in struct_holder_names:
                            data_scalar_struct_edges_local.append((holder_name, t_name))
                        else:
                            data_scalar_escaped_local.add(t_name)
                    else:
                        data_escaped_global.add(t_name)
                        if holder_name in struct_holder_names:
                            data_scalar_struct_edges_global.append((holder_name, t_name))
                        else:
                            data_scalar_escaped_global.add(t_name)

        # Collect non-ProcCmd function relocation targets across allocated code/data sections
        # so CG proc lifetime analysis distinguishes ProcCmd-synchronized callbacks and
        # unreferenced dead functions from arbitrary external/address-taken callbacks (4936580916).
        for fsec_idx, fsec_rmap in relocs.items():
            if not (0 < fsec_idx < len(sections)):
                continue
            fsec = sections[fsec_idx]
            if fsec["type"] != 1 or not (fsec["flags"] & 0x2):
                continue
            fsec_data = fsec["data"]
            fsec_proc_ranges = [
                (ps_lo, ps_hi)
                for (ps_sh, ps_lo, ps_hi) in proc_script_ranges
                if ps_sh == fsec_idx
            ]
            for fr_off, (fr_sym_idx, fr_sym_name, fr_sym_type, fr_sym_shndx, _fr_sym_val) in fsec_rmap.items():
                if any(ps_lo <= fr_off < ps_hi for ps_lo, ps_hi in fsec_proc_ranges):
                    continue
                if fr_sym_type == 3 and 0 < fr_sym_shndx < len(sections):
                    if fr_off + 4 <= len(fsec_data):
                        (f_addend,) = struct.unpack_from("<I", fsec_data, fr_off)
                        fsym = elf_func_by_loc.get((fr_sym_shndx, f_addend & ~1))
                        if fsym is not None:
                            if fsym["bind"] == 0:
                                referenced_local_functions.add(fsym["name"])
                            else:
                                referenced_global_functions.add(fsym["name"])
                elif fr_sym_name and not fr_sym_name.startswith("$"):
                    fsym_rec = symbols[fr_sym_idx] if fr_sym_idx < len(symbols) else None
                    if fsym_rec is not None and fsym_rec["type"] in (0, 2):
                        if fsym_rec["bind"] == 0:
                            referenced_local_functions.add(fr_sym_name)
                        else:
                            referenced_global_functions.add(fr_sym_name)

        non_readonly_struct_holders: set[str] = set()
        for sh_name in struct_holder_names:
            if not _is_holder_usage_strictly_readonly(
                sh_name, dump_text, struct_holder_nonptr_fields.get(sh_name, set())
            ):
                non_readonly_struct_holders.add(sh_name)
        for h_nm, t_nm in data_scalar_struct_edges_local:
            if h_nm in non_readonly_struct_holders:
                data_scalar_escaped_local.add(t_nm)
        for h_nm, t_nm in data_scalar_struct_edges_global:
            if h_nm in non_readonly_struct_holders:
                data_scalar_escaped_global.add(t_nm)

        # Export cross-unit struct-holder relocation edges & non-readonly uses so an external
        # TU passing `gRef.ptr` to a setter (`SetId(gRef.ptr)`) still marks `gId` escaped (4931424575).
        external_struct_scalar_edges = sorted(
            [h, t]
            for h, t in data_scalar_struct_edges_global
            if t not in unit_static_defined_names
            and h not in unit_static_defined_names
            and h not in non_readonly_struct_holders
        )
        external_non_readonly_struct_holders = sorted(
            non_readonly_struct_holders - unit_static_defined_names
        )

        unresolved_set = set(unresolved_local_arrays)
        escaped_set = set(escaped_global_idents)
        for esc_name in escaped_set | data_escaped_local | data_escaped_global:
            if esc_name in unit_mutable_arrays:
                unresolved_set.add(f"<global>::{esc_name}")
        # Scalar globals do NOT decay to pointers when passed by value (e.g. GetStringFromIndex(gSelectedId));
        # only explicit `&sym` (already tracked in _parse_tree_original) and non-readonly ELF data relocations
        # (`int *p = &gId;`, or a mutated/copied struct pointer table, 4930248483) escape a mutable scalar's address.
        for esc_name in data_scalar_escaped_local | data_scalar_escaped_global:
            if esc_name in unit_mutable_scalars:
                unresolved_set.add(f"<scalar_global>::{esc_name}")
        unresolved_local_arrays = sorted(unresolved_set)
        written_global_names = (
            {
                k[len("<global>::"):]
                for k in local_integer_arrays
                if k.startswith("<global>::")
            }
            | {
                k[len("<global>::"):]
                for k in unresolved_set
                if k.startswith("<global>::")
            }
            | {
                k[len("<scalar_global>::"):]
                for k in local_integer_arrays
                if k.startswith("<scalar_global>::")
            }
            | {
                k[len("<scalar_global>::"):]
                for k in unresolved_set
                if k.startswith("<scalar_global>::")
            }
            | escaped_set
            | data_escaped_local
        )
        static_written_symbols = sorted(unit_static_defined_names & written_global_names)
        escaped_globals = sorted(
            ((escaped_set & elf_external_names) | data_escaped_global)
            - unit_static_defined_names
        )
        data_escaped_globals = sorted(data_scalar_escaped_global - unit_static_defined_names)

    effective_use_preprocessed = bool(use_preprocessed and unit["preprocessor_argv"])
    selected_source_file = (
        source_override
        if source_override is not None
        else (source_root / unit["selected_source"])
    )
    source_file = (
        (source_root / unit["compiler_input"])
        if effective_use_preprocessed
        else selected_source_file
    )
    try:
        selected_source_sha256 = hashlib.sha256(selected_source_file.read_bytes()).hexdigest()
        source_sha256 = (
            selected_source_sha256
            if source_file == selected_source_file
            else hashlib.sha256(source_file.read_bytes()).hexdigest()
        )
    except OSError as error:
        raise CompiledInputError(
            f"{unit['selected_source']}: cannot hash selected source {source_file}: {error}"
        ) from error

    return {
        "schema_version": OBSERVATION_SCHEMA_VERSION,
        "kind": OBSERVATION_KIND,
        "logical_source": unit["logical_source"],
        "selected_source": unit["selected_source"],
        "compiler_input": unit["compiler_input"],
        "compiler_argv": list(unit["compiler_argv"]),
        "preprocessor_argv": list(unit["preprocessor_argv"]),
        "use_preprocessed": effective_use_preprocessed,
        "selected_source_sha256": selected_source_sha256,
        "source_sha256": source_sha256,
        "object": unit["object"],
        "direct_calls": direct_calls,
        "shop_calls": shop_calls,
        "array_call_refs": array_call_refs,
        "field_table_refs": field_table_refs,
        "message_getters": message_getters,
        "getter_call_refs": getter_call_refs,
        "integer_arrays": integer_arrays,
        "local_integer_arrays": local_integer_arrays,
        "unresolved_local_arrays": unresolved_local_arrays,
        "subtitle_help_targets": subtitle_help_targets,
        "subtitle_help_calls": subtitle_help_calls,
        "event_slot_c_targets": event_slot_c_targets,
        "event_slot_c_calls": event_slot_c_calls,
        "function_calls": function_calls,
        "func_font_summaries": func_font_summaries,
        "func_cg_summaries": func_cg_summaries,
        "cg_proc_scripts": cg_proc_scripts,
        "referenced_local_functions": sorted(referenced_local_functions),
        "referenced_global_functions": sorted(referenced_global_functions),
        "cache_overwrite_helper_calls": cache_overwrite_helper_calls,
        "fixed_width_surface_allocations": fixed_width_surface_allocations,
        "fixed_width_surface_resolvers": fixed_width_surface_resolvers,
        "queue_mutating_functions": queue_mutating_functions,
        "slot_c_mutating_functions": slot_c_mutating_functions,
        "raw_slot_c_mutating_functions": raw_slot_c_mutating_functions,
        "unconditional_slot_c_functions": unconditional_slot_c_functions,
        "indirect_call_functions": indirect_call_functions,
        "defined_functions": sorted(defined_functions),
        "local_defined_functions": sorted(local_defined_functions),
        "global_defined_functions": sorted(global_defined_functions),
        "global_symbol_bindings": global_symbol_bindings,
        "global_integer_arrays": global_integer_arrays,
        "integer_scalars": integer_scalars,
        "global_integer_scalars": global_integer_scalars,
        "global_array_elem_specs": {
            sym: [spec[0], spec[1]]
            for sym in global_integer_arrays
            if (spec := dwarf_arr_elem_specs.get((None, sym))) is not None
        },
        "global_array_buffer_specs": global_array_buffer_specs,
        "mutable_global_arrays": sorted(global_mutable_arrays),
        "mutable_global_scalars": sorted(global_mutable_scalars),
        "escaped_globals": escaped_globals,
        "static_defined_symbols": sorted(unit_static_defined_names),
        "data_escaped_globals": data_escaped_globals,
        "struct_scalar_edges": external_struct_scalar_edges,
        "non_readonly_struct_holders": external_non_readonly_struct_holders,
        "static_written_symbols": static_written_symbols,
        "incbin_stubbed_arrays": sorted(unit_incbin_arrays),
        "global_incbin_stubbed_arrays": sorted(global_incbin_arrays),
        "relocated_integer_arrays": sorted(unit_relocated_arrays),
        "global_relocated_integer_arrays": sorted(global_relocated_arrays),
        "incbin_typed_consumers": incbin_typed_consumers,
        "retained_fields": retained_fields,
        "event_messages": event_messages,
        "event_portraits": event_portraits,
        "event_continuations": event_continuations,
        "event_script_ir": exported_event_ir,
        "global_event_script_names": sorted(global_event_ir_names),
        "external_call_event_roots": external_call_event_roots,
        "local_non_call_referenced_events": sorted(local_non_call_referenced_events),
        "external_non_call_referenced_events": sorted(external_non_call_referenced_events),
    }


def write_unit_observation(
    unit: CompileUnit,
    *,
    source_root: Path,
    output_path: Path,
    linker: str | None = None,
    depfile_path: Path | None = None,
    generated_catalog_dir: Path | None = None,
    use_preprocessed: bool = False,
) -> dict[str, Any]:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    dep_tmp = (
        depfile_path.with_name(f".{depfile_path.name}.{os.getpid()}.tmp")
        if depfile_path is not None
        else None
    )
    if depfile_path is not None:
        depfile_path.parent.mkdir(parents=True, exist_ok=True)
    observation = observe_compile_unit(
        unit,
        source_root=source_root,
        linker=linker,
        depfile_path=dep_tmp,
        depfile_target=output_path,
        generated_catalog_dir=generated_catalog_dir,
        use_preprocessed=use_preprocessed,
    )
    payload = (
        json.dumps(observation, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    if dep_tmp is not None and dep_tmp.is_file() and depfile_path is not None:
        os.replace(dep_tmp, depfile_path)
    if output_path.is_file() and output_path.read_bytes() == payload:
        # Advance mtime so GNU Make treats this leaf observation as up to date
        # after non-semantic prerequisite edits instead of re-running forever.
        os.utime(output_path, None)
    else:
        tmp = output_path.with_name(f".{output_path.name}.{os.getpid()}.tmp")
        tmp.write_bytes(payload)
        os.replace(tmp, output_path)
    return observation


def _parse_depfile_prereqs(depfile_path: Path) -> list[str] | None:
    """Return prerequisite tokens from the first Make rule in depfile_path, or None if missing/malformed."""
    if not depfile_path.is_file():
        return None
    try:
        raw = depfile_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    # Join backslash-continued lines first, then parse ONLY the first logical Make rule
    # so `-MP` phony target lines (e.g. `include/global.h:`) are ignored.
    joined = re.sub(r"\\\r?\n", " ", raw)
    first_rule = next((ln for ln in joined.splitlines() if ":" in ln), "")
    if not first_rule:
        return None
    colon = first_rule.find(":")
    # Split respecting backslash-escaped spaces in Make depfiles.
    body = first_rule[colon + 1 :]
    tokens: list[str] = []
    cur: list[str] = []
    idx = 0
    while idx < len(body):
        ch = body[idx]
        if ch == "\\" and idx + 1 < len(body) and body[idx + 1] in (" ", "\\", "#"):
            cur.append(body[idx + 1])
            idx += 2
            continue
        if ch.isspace():
            if cur:
                tokens.append("".join(cur))
                cur = []
        else:
            cur.append(ch)
        idx += 1
    if cur:
        tokens.append("".join(cur))
    return tokens


def _depfile_prereqs_are_fresh(depfile_path: Path, obs_mtime_ns: int, source_root: Path) -> bool:
    """Return False if the sibling Make .d depfile is missing or any prerequisite in its first rule is missing/newer than obs."""
    tokens = _parse_depfile_prereqs(depfile_path)
    if tokens is None:
        return False
    for tok in tokens:
        dep = Path(tok)
        if not dep.is_absolute():
            dep = source_root / dep
        try:
            if dep.stat().st_mtime_ns > obs_mtime_ns:
                return False
        except OSError:
            return False
    return True


def _depfile_path_for_observation(obs_path: Path) -> Path:
    s = str(obs_path)
    if s.endswith(".textobs.json"):
        return Path(s[: -len(".textobs.json")] + ".textobs.d")
    return obs_path.with_suffix(".d")


def _escape_make_dep_token(token: str) -> str:
    return (
        token.replace("\\", "\\\\")
        .replace(" ", "\\ ")
        .replace("#", "\\#")
        .replace("$", "$$")
    )


def _write_unit_observation_task(
    task: tuple[int, CompileUnit, str, str, str, str | None, str | None, bool],
) -> tuple[int, str]:
    (
        index,
        unit,
        source_root_str,
        output_path_str,
        depfile_path_str,
        linker,
        generated_catalog_dir_str,
        use_preprocessed,
    ) = task
    write_unit_observation(
        unit,
        source_root=Path(source_root_str),
        output_path=Path(output_path_str),
        linker=linker,
        depfile_path=Path(depfile_path_str),
        generated_catalog_dir=(
            Path(generated_catalog_dir_str)
            if generated_catalog_dir_str is not None
            else None
        ),
        use_preprocessed=use_preprocessed,
    )
    return index, depfile_path_str


def observe_all_units(
    context_path: Path,
    *,
    observations_dir: Path | None = None,
    stamp_path: Path | None = None,
    depfile_path: Path | None = None,
    generated_catalog_dir: Path | None = None,
    max_workers: int | None = None,
) -> dict[str, int]:
    """Observe all selected units in parallel, reusing fresh per-unit .textobs.json caches."""
    context = load_compile_context(context_path)
    root = Path(context["source_root"])
    units = [
        unit for unit in context["units"]
        if unit["logical_source"] != "src/localized_game_text-catalog.c"
        or generated_catalog_dir is not None
    ]
    obs_paths: list[Path] = []
    dep_paths: list[Path] = []
    pending: list[tuple[int, CompileUnit, Path, Path, bool]] = []

    for index, unit in enumerate(units):
        obs_path = observation_path_for_unit(unit, observations_dir=observations_dir)
        dep_path = _depfile_path_for_observation(obs_path)
        obs_paths.append(obs_path)
        dep_paths.append(dep_path)
        loaded = _load_unit_observation(
            obs_path,
            unit,
            source_root=root,
            generated_catalog_dir=generated_catalog_dir,
        )
        if loaded is None:
            pre_path = root / unit["compiler_input"]
            raw_path = root / unit["selected_source"]
            refresh_use_pre = bool(
                unit["preprocessor_argv"]
                and unit["compiler_input"] != unit["selected_source"]
                and pre_path.is_file()
                and (
                    not raw_path.is_file()
                    or pre_path.stat().st_mtime_ns >= raw_path.stat().st_mtime_ns
                )
            )
            pending.append((index, unit, obs_path, dep_path, refresh_use_pre))

    if pending:
        compile_unit_workers = (
            max(1, min(max_workers, len(pending)))
            if max_workers is not None
            else min(len(pending), max(1, os.cpu_count() or 1))
        )
        if compile_unit_workers <= 1:
            for _idx, unit, obs_path, dep_path, refresh_use_pre in pending:
                write_unit_observation(
                    unit,
                    source_root=root,
                    output_path=obs_path,
                    linker=context["linker"],
                    depfile_path=dep_path,
                    generated_catalog_dir=generated_catalog_dir,
                    use_preprocessed=refresh_use_pre,
                )
        else:
            tasks = [
                (
                    index,
                    unit,
                    str(root),
                    str(obs_path),
                    str(dep_path),
                    context["linker"],
                    str(generated_catalog_dir) if generated_catalog_dir is not None else None,
                    refresh_use_pre,
                )
                for index, unit, obs_path, dep_path, refresh_use_pre in pending
            ]
            completed: set[int] = set()
            try:
                with ProcessPoolExecutor(max_workers=compile_unit_workers) as executor:
                    for done_idx, _ in executor.map(_write_unit_observation_task, tasks):
                        completed.add(done_idx)
            except (OSError, PermissionError):
                for index, unit, obs_path, dep_path, refresh_use_pre in pending:
                    if index not in completed:
                        write_unit_observation(
                            unit,
                            source_root=root,
                            output_path=obs_path,
                            linker=context["linker"],
                            depfile_path=dep_path,
                            generated_catalog_dir=generated_catalog_dir,
                            use_preprocessed=refresh_use_pre,
                        )

    if depfile_path is not None and stamp_path is not None:
        merged_prereqs: list[str] = []
        seen_prereqs: set[str] = set()
        for dep_path in dep_paths:
            for tok in _parse_depfile_prereqs(dep_path) or ():
                if tok not in seen_prereqs:
                    seen_prereqs.add(tok)
                    merged_prereqs.append(tok)
        dep_out = Path(depfile_path)
        dep_out.parent.mkdir(parents=True, exist_ok=True)
        escaped_target = _escape_make_dep_token(str(stamp_path))
        escaped_prereqs = [_escape_make_dep_token(tok) for tok in merged_prereqs]
        lines = [f"{escaped_target}: \\"]
        for tok in escaped_prereqs:
            lines.append(f" {tok} \\")
        if lines[-1].endswith(" \\"):
            lines[-1] = lines[-1][:-2]
        for tok in escaped_prereqs:
            lines.append(f"{tok}:")
        dep_bytes = ("\n".join(lines) + "\n").encode("utf-8")
        dep_tmp = dep_out.with_name(f".{dep_out.name}.{os.getpid()}.tmp")
        dep_tmp.write_bytes(dep_bytes)
        os.replace(dep_tmp, dep_out)

    if stamp_path is not None:
        stamp_out = Path(stamp_path)
        stamp_out.parent.mkdir(parents=True, exist_ok=True)
        stamp_payload = (
            json.dumps(
                {
                    "schema_version": OBSERVATION_SCHEMA_VERSION,
                    "unit_count": len(units),
                },
                sort_keys=True,
            )
            + "\n"
        ).encode("utf-8")
        if stamp_out.is_file() and stamp_out.read_bytes() == stamp_payload:
            os.utime(stamp_out, None)
        else:
            stamp_tmp = stamp_out.with_name(f".{stamp_out.name}.{os.getpid()}.tmp")
            stamp_tmp.write_bytes(stamp_payload)
            os.replace(stamp_tmp, stamp_out)

    return {
        "unit_count": len(units),
        "reused_count": len(units) - len(pending),
        "refreshed_count": len(pending),
    }


def _load_unit_observation(
    path: Path,
    unit: CompileUnit,
    *,
    source_root: Path,
    generated_catalog_dir: Path | None = None,
) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        obs_stat = path.stat()
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CompiledInputError(f"{path}: malformed native text observation: {error}") from error
    if (
        not isinstance(data, dict)
        or data.get("schema_version") != OBSERVATION_SCHEMA_VERSION
        or data.get("kind") != OBSERVATION_KIND
        or data.get("logical_source") != unit["logical_source"]
        or data.get("selected_source") != unit["selected_source"]
        or data.get("compiler_input") != unit["compiler_input"]
        or data.get("compiler_argv") != unit["compiler_argv"]
        or data.get("preprocessor_argv") != unit["preprocessor_argv"]
    ):
        return None
    obs_use_pre = bool(data.get("use_preprocessed", False))
    if obs_use_pre and not unit["preprocessor_argv"]:
        return None
    selected_source_file = (
        (Path(generated_catalog_dir) / OUTPUT_SOURCE_NAME)
        if (
            generated_catalog_dir is not None
            and unit["logical_source"] == "src/localized_game_text-catalog.c"
        )
        else (source_root / unit["selected_source"])
    )
    source_file = (
        (source_root / unit["compiler_input"])
        if obs_use_pre
        else selected_source_file
    )
    if not selected_source_file.is_file() or not source_file.is_file():
        return None
    try:
        cur_selected_sha = hashlib.sha256(selected_source_file.read_bytes()).hexdigest()
        cur_sha = (
            cur_selected_sha
            if source_file == selected_source_file
            else hashlib.sha256(source_file.read_bytes()).hexdigest()
        )
    except OSError:
        return None
    if (
        data.get("selected_source_sha256") != cur_selected_sha
        or data.get("source_sha256") != cur_sha
    ):
        return None
    dep_path = Path(str(path)[: -len(".textobs.json")] + ".textobs.d") if str(path).endswith(".textobs.json") else path.with_suffix(".d")
    if not _depfile_prereqs_are_fresh(dep_path, obs_stat.st_mtime_ns, source_root):
        return None
    return data


def _observe_compile_unit_task(
    task: tuple[int, CompileUnit, str, str | None, str | None, bool],
) -> tuple[int, dict[str, Any]]:
    index, unit, source_root_str, linker, generated_catalog_dir_str, use_preprocessed = task
    observation = observe_compile_unit(
        unit,
        source_root=Path(source_root_str),
        linker=linker,
        generated_catalog_dir=(
            Path(generated_catalog_dir_str)
            if generated_catalog_dir_str is not None
            else None
        ),
        use_preprocessed=use_preprocessed,
    )
    return index, observation


def collect_compiled_observations(
    context_path: Path,
    *,
    observations_dir: Path | None = None,
    generated_catalog_dir: Path | None = None,
    max_workers: int | None = None,
) -> tuple[CompileContext, list[dict[str, Any]]]:
    context = load_compile_context(context_path)
    root = Path(context["source_root"])
    units = [
        unit for unit in context["units"]
        if unit["logical_source"] != "src/localized_game_text-catalog.c"
        or generated_catalog_dir is not None
    ]
    results: list[dict[str, Any] | None] = [None] * len(units)
    pending: list[tuple[int, CompileUnit, bool]] = []

    for index, unit in enumerate(units):
        obs_path = observation_path_for_unit(unit, observations_dir=observations_dir)
        loaded = _load_unit_observation(
            obs_path,
            unit,
            source_root=root,
            generated_catalog_dir=generated_catalog_dir,
        )
        if loaded is not None:
            results[index] = loaded
        else:
            # Preserve preprocessed observation mode when refreshing units that have a
            # fresh, distinct preprocessed compiler_input (e.g. build/.../data_fonts.c).
            pre_path = root / unit["compiler_input"]
            raw_path = root / unit["selected_source"]
            refresh_use_pre = bool(
                unit["preprocessor_argv"]
                and unit["compiler_input"] != unit["selected_source"]
                and pre_path.is_file()
                and (
                    not raw_path.is_file()
                    or pre_path.stat().st_mtime_ns >= raw_path.stat().st_mtime_ns
                )
            )
            pending.append((index, unit, refresh_use_pre))

    if pending:
        compile_unit_workers = (
            max(1, min(max_workers, len(pending)))
            if max_workers is not None
            else min(len(pending), max(1, os.cpu_count() or 1))
        )
        if compile_unit_workers <= 1:
            for index, unit, refresh_use_pre in pending:
                results[index] = observe_compile_unit(
                    unit,
                    source_root=root,
                    linker=context["linker"],
                    generated_catalog_dir=generated_catalog_dir,
                    use_preprocessed=refresh_use_pre,
                )
        else:
            tasks = [
                (
                    index,
                    unit,
                    str(root),
                    context["linker"],
                    str(generated_catalog_dir) if generated_catalog_dir is not None else None,
                    refresh_use_pre,
                )
                for index, unit, refresh_use_pre in pending
            ]
            try:
                with ProcessPoolExecutor(max_workers=compile_unit_workers) as executor:
                    for index, observation in executor.map(_observe_compile_unit_task, tasks):
                        results[index] = observation
            except (OSError, PermissionError):
                for index, unit, refresh_use_pre in pending:
                    if results[index] is None:
                        results[index] = observe_compile_unit(
                            unit,
                            source_root=root,
                            linker=context["linker"],
                            generated_catalog_dir=generated_catalog_dir,
                            use_preprocessed=refresh_use_pre,
                        )

    return context, [obs for obs in results if obs is not None]


def _base_elf_symbol(sym: str) -> str:
    return sym.split(".", 1)[0].split("[", 1)[0]


def _resolve_external_definitions(
    candidates: Mapping[str, list[tuple[int, str, str, Any]]],
    *,
    kind_label: str,
) -> tuple[dict[str, tuple[int, str, Any]], dict[str, str]]:
    """Resolve external ELF definitions using strong (`STB_GLOBAL`) > weak (`STB_WEAK`) precedence.

    - Exactly one strong definition wins over any number of weak definitions, independent of order.
    - Otherwise, exactly one weak definition wins.
    - Multiple strong definitions, multiple weak definitions without a strong override, or
      unsupported bindings are reported in `ambiguous` with deterministic sorted sources.
    """
    winners: dict[str, tuple[int, str, Any]] = {}
    ambiguous: dict[str, str] = {}
    for sym, defs in candidates.items():
        strong = [d for d in defs if d[2] == "global"]
        weak = [d for d in defs if d[2] == "weak"]
        other = [d for d in defs if d[2] not in ("global", "weak")]
        if other:
            srcs = ", ".join(sorted({d[1] for d in defs}))
            ambiguous[sym] = (
                f"ambiguous {kind_label} symbol {sym} has unsupported ELF binding across: {srcs}"
            )
        elif len(strong) == 1:
            obs_idx, src, _bind, payload = strong[0]
            winners[sym] = (obs_idx, src, payload)
        elif len(strong) > 1:
            srcs = ", ".join(sorted(d[1] for d in strong))
            ambiguous[sym] = (
                f"ambiguous {kind_label} symbol {sym} has multiple strong (STB_GLOBAL) "
                f"definitions: {srcs}"
            )
        elif len(weak) == 1:
            obs_idx, src, _bind, payload = weak[0]
            winners[sym] = (obs_idx, src, payload)
        elif len(weak) > 1:
            srcs = ", ".join(sorted(d[1] for d in weak))
            ambiguous[sym] = (
                f"ambiguous {kind_label} symbol {sym} has multiple weak (STB_WEAK) "
                f"definitions without a strong override: {srcs}"
            )
    return winners, ambiguous


def _entry_owner_binding(entry: Mapping[str, Any], owner_key: str) -> str | None:
    binding = entry.get("owner_binding")
    if binding is not None:
        return str(binding)
    owner_val = entry.get(owner_key)
    if not owner_val:
        return None
    return "local" if str(owner_val).startswith("<local:") else "external"


@dataclass
class _ResolvedElfProgram:
    """Order-independent strong (`STB_GLOBAL`) > weak (`STB_WEAK`) program symbol index."""

    elf_sym_winner: dict[str, tuple[int, str, Any]]
    elf_sym_ambiguous: dict[str, str]
    global_arrays: dict[str, tuple[str, list[int]]]
    ambiguous_global_arrays: dict[str, str]
    global_scalars: dict[str, tuple[str, int]]
    ambiguous_global_scalars: dict[str, str]
    global_array_elem_specs: dict[str, tuple[int, bool]]
    global_array_buffer_specs: dict[str, tuple[int, tuple[int, ...]]]
    global_mutable_arrays: set[str]
    global_mutable_scalars: set[str]
    global_incbin_arrays_map: dict[str, str]
    global_relocated_arrays_map: dict[str, str]
    global_const_writes: dict[str, list[int]]
    global_nonconst_writes: dict[str, str]
    global_scalar_const_writes: dict[str, list[int]]
    global_scalar_nonconst_writes: dict[str, str]
    global_fn_def_obs: dict[str, Mapping[str, Any]]
    ambiguous_global_functions: dict[str, str]

    @staticmethod
    def is_unit_local_array(unit_obs: Mapping[str, Any], sym_name: str) -> bool:
        return (
            sym_name not in unit_obs.get("global_integer_arrays", {})
            and sym_name not in unit_obs.get("global_incbin_stubbed_arrays", ())
        )

    @staticmethod
    def is_unit_local_scalar(unit_obs: Mapping[str, Any], sym_name: str) -> bool:
        return (
            sym_name in unit_obs.get("integer_scalars", {})
            and sym_name not in unit_obs.get("global_integer_scalars", {})
        )

    def is_overridden_weak_retained_field(
        self,
        cand_idx: int,
        item: Mapping[str, Any],
        unit_obs: Mapping[str, Any] | None = None,
    ) -> bool:
        if unit_obs is not None:
            caller = item.get("caller")
            if caller and self.is_overridden_weak_function(cand_idx, unit_obs, caller):
                return True
        if not item.get("weak_definition") or _entry_owner_binding(item, "symbol") != "external":
            return False
        base = _base_elf_symbol(str(item.get("symbol", "")))
        winner = self.elf_sym_winner.get(base)
        return winner is not None and winner[0] != cand_idx

    def is_overridden_weak_function(
        self, cand_idx: int, unit_obs: Mapping[str, Any], fn_name: str
    ) -> bool:
        if fn_name in unit_obs.get("local_defined_functions", ()):
            return False
        if fn_name not in unit_obs.get("global_defined_functions", ()):
            return False
        winner = self.elf_sym_winner.get(fn_name)
        return winner is not None and winner[0] != cand_idx

    def resolve_scalar_global_values(
        self, unit_obs: Mapping[str, Any], sym_name: str
    ) -> list[int] | None:
        unit_scalars = unit_obs.get("integer_scalars", {})
        unit_larr = unit_obs.get("local_integer_arrays", {})
        sgkey = f"<scalar_global>::{sym_name}"
        if self.is_unit_local_scalar(unit_obs, sym_name):
            init_v = int(unit_scalars[sym_name])
            extra_sc = unit_larr.get(sgkey, ())
            return [init_v] + [v for v in extra_sc if v != init_v]
        if sym_name in self.ambiguous_global_scalars:
            raise CompiledInputError(
                f"{unit_obs['selected_source']}: {self.ambiguous_global_scalars[sym_name]}"
            )
        if sym_name in self.global_scalars:
            init_v = int(self.global_scalars[sym_name][1])
            return [init_v] + [
                v for v in self.global_scalar_const_writes.get(sym_name, ()) if v != init_v
            ]
        if sgkey in unit_larr:
            return [0] + [v for v in unit_larr[sgkey] if v != 0]
        return None

    def resolve_retained_field_values(
        self,
        observations: Sequence[Mapping[str, Any]],
        ref_obs_idx: int,
        ref_obs: Mapping[str, Any],
        ref: Mapping[str, Any],
        *,
        fail_on_unresolved_mutation: bool,
    ) -> list[int]:
        ref_sym = str(ref["symbol"])
        rf_name = ref_sym[len("<retained_field:") : -1]
        rf_struct_hint = ref.get("local_key")
        rf_owner_sym = ref.get("owner_symbol")
        rf_owner_binding = _entry_owner_binding(ref, "owner_symbol")
        rf_src = ref_obs["selected_source"]
        rf_vals: list[int] = []

        def _owner_matches(
            entry: Mapping[str, Any],
            owner_key: str,
            cand_obs_idx: int,
        ) -> bool:
            f_raw = str(entry.get("field", ""))
            if f_raw != rf_name and f_raw.split("[", 1)[0] != rf_name:
                return False
            if rf_struct_hint and entry.get("struct") and entry.get("struct") != rf_struct_hint:
                return False
            if rf_owner_sym:
                c_sym = entry.get(owner_key)
                if not c_sym or c_sym != rf_owner_sym:
                    return False
                c_binding = _entry_owner_binding(entry, owner_key)
                if rf_owner_binding == "local":
                    if cand_obs_idx != ref_obs_idx or c_binding != "local":
                        return False
                elif rf_owner_binding == "external":
                    if c_binding != "external":
                        return False
            return True

        search_units = (
            ((ref_obs_idx, ref_obs),)
            if (rf_owner_sym and rf_owner_binding == "local")
            else tuple(enumerate(observations))
        )
        for cand_idx, any_obs in search_units:
            for rf in any_obs.get("retained_fields", ()):
                if not _owner_matches(rf, "symbol", cand_idx):
                    continue
                if self.is_overridden_weak_retained_field(cand_idx, rf, any_obs):
                    continue
                if _entry_owner_binding(rf, "symbol") == "external":
                    rf_base = _base_elf_symbol(str(rf.get("symbol", "")))
                    if rf_base in self.elf_sym_ambiguous:
                        raise CompiledInputError(f"{rf_src}: {self.elf_sym_ambiguous[rf_base]}")
                if rf.get("unresolved_mutation"):
                    if fail_on_unresolved_mutation:
                        raise CompiledInputError(
                            f"{rf_src}: unresolved mutation of retained message field "
                            f"{rf_name} passed to {ref['function']}"
                        )
                    continue
                rv = int(rf["value"])
                if rv not in rf_vals:
                    rf_vals.append(rv)
            for ft in any_obs.get("field_table_refs", ()):
                if ft.get("unresolved_expr"):
                    continue
                ft_caller = ft.get("caller")
                if ft_caller and self.is_overridden_weak_function(cand_idx, any_obs, ft_caller):
                    continue
                if not _owner_matches(ft, "field_symbol", cand_idx):
                    continue
                ft_tsym = ft["symbol"]
                ft_lkey = ft.get("local_key")
                ft_larr = any_obs.get("local_integer_arrays", {})
                ft_uarr = any_obs.get("integer_arrays", {})
                if ft.get("is_scalar_global"):
                    ft_vals: Sequence[int] = self.resolve_scalar_global_values(any_obs, ft_tsym) or ()
                elif ft_lkey is not None and ft_lkey in ft_larr:
                    ft_vals = ft_larr[ft_lkey]
                elif ft_tsym in ft_uarr and self.is_unit_local_array(any_obs, ft_tsym):
                    ft_vals = list(ft_uarr[ft_tsym]) + [
                        v
                        for v in ft_larr.get(f"<global>::{ft_tsym}", ())
                        if v not in ft_uarr[ft_tsym]
                    ]
                elif ft_tsym in self.ambiguous_global_arrays:
                    raise CompiledInputError(f"{rf_src}: {self.ambiguous_global_arrays[ft_tsym]}")
                elif ft_tsym in self.global_arrays:
                    ft_base = self.global_arrays[ft_tsym][1]
                    ft_vals = list(ft_base) + [
                        v for v in self.global_const_writes.get(ft_tsym, ()) if v not in ft_base
                    ]
                elif f"<global>::{ft_tsym}" in ft_larr:
                    ft_vals = [0] + [v for v in ft_larr[f"<global>::{ft_tsym}"] if v != 0]
                else:
                    ft_vals = ()
                ft_guarded = set(ft.get("guarded_sentinels", ()))
                ft_delta = int(ft.get("offset_delta", 0))
                ft_bc = ft.get("base_casts", ())
                ft_oc = ft.get("casts", ())
                for fv in ft_vals:
                    if fv in ft_guarded:
                        continue
                    fe = _apply_c_int_casts(_apply_c_int_casts(fv, ft_bc) + ft_delta, ft_oc)
                    if fe not in rf_vals:
                        rf_vals.append(fe)
        return rf_vals

    def resolve_shop_offsets(
        self,
        obs: Mapping[str, Any],
        offset_table_name: str,
        fn_name: str,
        src: str,
        *,
        allow_legacy_fallback: bool = False,
    ) -> list[int]:
        """Resolve shop offset table in the wrapper's winning ELF defining TU."""
        local_fns = obs.get("local_defined_functions", ())
        global_fns = obs.get("global_defined_functions", ())
        has_linkage = bool(local_fns or global_fns)
        if fn_name in local_fns:
            wrapper_obs: Mapping[str, Any] | None = obs
        elif fn_name in self.ambiguous_global_functions:
            raise CompiledInputError(
                f"{src}: {self.ambiguous_global_functions[fn_name]} (called via {fn_name})"
            )
        elif fn_name in self.global_fn_def_obs:
            wrapper_obs = self.global_fn_def_obs[fn_name]
        elif allow_legacy_fallback and not has_linkage:
            wrapper_obs = obs
        else:
            wrapper_obs = None
        gkey = f"<global>::{offset_table_name}"
        if wrapper_obs is not None:
            w_arrays = wrapper_obs.get("integer_arrays", {})
            w_local_arrays = wrapper_obs.get("local_integer_arrays", {})
            w_unresolved_locals = set(wrapper_obs.get("unresolved_local_arrays", ()))
            w_incbin = set(wrapper_obs.get("incbin_stubbed_arrays", ()))
            w_reloc = set(wrapper_obs.get("relocated_integer_arrays", ()))
            w_is_local = self.is_unit_local_array(wrapper_obs, offset_table_name)
            if w_is_local:
                if offset_table_name in w_incbin:
                    raise CompiledInputError(
                        f"{src}: INCBIN-backed offset table {offset_table_name} used by {fn_name} "
                        "cannot be validated through stubbed observation"
                    )
                if offset_table_name in w_reloc:
                    raise CompiledInputError(
                        f"{src}: offset table {offset_table_name} used by {fn_name} contains "
                        "relocated address-valued element(s)"
                    )
                if offset_table_name in w_arrays:
                    if gkey in w_unresolved_locals:
                        raise CompiledInputError(
                            f"{src}: mutable offset table {offset_table_name} used by {fn_name} "
                            "has an unresolved non-constant write"
                        )
                    vals = list(w_arrays[offset_table_name])
                    for wval in w_local_arrays.get(gkey, ()):
                        if wval not in vals:
                            vals.append(wval)
                    return vals
                if offset_table_name in wrapper_obs.get("static_written_symbols", ()):
                    if gkey in w_unresolved_locals:
                        raise CompiledInputError(
                            f"{src}: mutable offset table {offset_table_name} used by {fn_name} "
                            "has an unresolved non-constant write"
                        )
                    if gkey in w_local_arrays:
                        return [0] + [v for v in w_local_arrays[gkey] if v != 0]
        if offset_table_name in self.ambiguous_global_arrays:
            raise CompiledInputError(
                f"{src}: {self.ambiguous_global_arrays[offset_table_name]} (used by {fn_name})"
            )
        if offset_table_name in self.global_incbin_arrays_map:
            raise CompiledInputError(
                f"{src}: cross-unit INCBIN-backed offset table {offset_table_name} "
                f"(from {self.global_incbin_arrays_map[offset_table_name]}) used by {fn_name} "
                "cannot be validated through stubbed observation"
            )
        if offset_table_name in self.global_relocated_arrays_map:
            raise CompiledInputError(
                f"{src}: cross-unit offset table {offset_table_name} "
                f"(from {self.global_relocated_arrays_map[offset_table_name]}) used by {fn_name} "
                "contains relocated address-valued element(s)"
            )
        if offset_table_name in self.global_arrays:
            if offset_table_name in self.global_nonconst_writes:
                raise CompiledInputError(
                    f"{src}: mutable offset table {offset_table_name} used by {fn_name} "
                    "has an unresolved non-constant write"
                )
            vals = list(self.global_arrays[offset_table_name][1])
            for wval in self.global_const_writes.get(offset_table_name, ()):
                if wval not in vals:
                    vals.append(wval)
            return vals
        if offset_table_name in self.global_nonconst_writes:
            raise CompiledInputError(
                f"{src}: mutable offset table {offset_table_name} used by {fn_name} "
                "has an unresolved non-constant write"
            )
        if offset_table_name in self.global_const_writes:
            return [0] + [v for v in self.global_const_writes[offset_table_name] if v != 0]
        if wrapper_obs is not None:
            w_local_arrays = wrapper_obs.get("local_integer_arrays", {})
            w_unresolved_locals = set(wrapper_obs.get("unresolved_local_arrays", ()))
            if gkey in w_unresolved_locals:
                raise CompiledInputError(
                    f"{src}: mutable offset table {offset_table_name} used by {fn_name} "
                    "has an unresolved non-constant write"
                )
            if gkey in w_local_arrays:
                return [0] + [v for v in w_local_arrays[gkey] if v != 0]
        return [0, 1, 2]

    def effective_unit_defined_fns(
        self, observations: Sequence[Mapping[str, Any]]
    ) -> list[tuple[str, frozenset[str]]]:
        """Return per-unit defined functions excluding overridden weak external definitions."""
        result: list[tuple[str, frozenset[str]]] = []
        for oi, obs in enumerate(observations):
            local_fns = set(obs.get("local_defined_functions", ()))
            global_fns = set(obs.get("global_defined_functions", ()))
            if local_fns or global_fns:
                eff_fns = local_fns | {
                    gfn
                    for gfn in global_fns
                    if not self.is_overridden_weak_function(oi, obs, gfn)
                }
            else:
                eff_fns = set(obs.get("defined_functions", ()))
            result.append((obs["selected_source"], frozenset(eff_fns)))
        return result


def _resolve_program_elf_symbols(
    observations: Sequence[Mapping[str, Any]],
) -> _ResolvedElfProgram:
    """Resolve program-wide external ELF symbol ownership (strong > weak, order-independent)."""
    elf_sym_candidates: dict[str, list[tuple[int, str, str, None]]] = {}
    for obs_idx, obs in enumerate(observations):
        src = obs["selected_source"]
        unit_ext_bindings: dict[str, str] = {
            str(sym): str(bind)
            for sym, bind in obs.get("global_symbol_bindings", {}).items()
        }
        for sym in obs.get("global_integer_arrays", ()):
            unit_ext_bindings.setdefault(_base_elf_symbol(str(sym)), "global")
        for sym in obs.get("global_incbin_stubbed_arrays", ()):
            unit_ext_bindings.setdefault(_base_elf_symbol(str(sym)), "global")
        for sym in obs.get("global_integer_scalars", ()):
            unit_ext_bindings.setdefault(str(sym), "global")
        for sym in obs.get("global_defined_functions", ()):
            unit_ext_bindings.setdefault(str(sym), "global")
        for sym in obs.get("global_event_script_names", ()):
            unit_ext_bindings.setdefault(str(sym), "global")
        for sym, bind in unit_ext_bindings.items():
            elf_sym_candidates.setdefault(sym, []).append((obs_idx, src, bind, None))
    elf_sym_winner, elf_sym_ambiguous = _resolve_external_definitions(
        elf_sym_candidates, kind_label="external ELF"
    )

    global_arrays: dict[str, tuple[str, list[int]]] = {}
    ambiguous_global_arrays: dict[str, str] = {}
    seen_global_array_keys: set[str] = set()
    global_scalars: dict[str, tuple[str, int]] = {}
    ambiguous_global_scalars: dict[str, str] = {}
    seen_global_scalar_keys: set[str] = set()
    global_array_elem_specs: dict[str, tuple[int, bool]] = {}
    global_array_buffer_specs: dict[str, tuple[int, tuple[int, ...]]] = {}
    global_mutable_arrays: set[str] = set()
    global_mutable_scalars: set[str] = set()
    global_escaped_symbols: dict[str, str] = {}
    global_data_escaped_symbols: dict[str, str] = {}
    global_struct_scalar_edges: list[tuple[str, str, str]] = []
    global_non_readonly_struct_holders: set[str] = set()
    global_incbin_arrays_map: dict[str, str] = {}
    global_relocated_arrays_map: dict[str, str] = {}
    global_const_writes: dict[str, list[int]] = {}
    global_nonconst_writes: dict[str, str] = {}
    global_scalar_const_writes: dict[str, list[int]] = {}
    global_scalar_nonconst_writes: dict[str, str] = {}

    for obs_idx, obs in enumerate(observations):
        obs_unit_arrays = obs.get("integer_arrays", {})
        obs_global_arrays = obs.get("global_integer_arrays", {})
        obs_unit_scalars = obs.get("integer_scalars", {})
        obs_global_scalars = obs.get("global_integer_scalars", {})
        obs_static_syms = set(obs.get("static_written_symbols", ()))
        obs_elem_specs = obs.get("global_array_elem_specs", {})
        obs_mut_arrs = set(obs.get("mutable_global_arrays", ()))
        obs_reloc_arrs = set(obs.get("global_relocated_integer_arrays", ()))
        obs_mut_scals = set(obs.get("mutable_global_scalars", ()))
        for sym, values in obs_global_arrays.items():
            seen_global_array_keys.add(sym)
            base = _base_elf_symbol(sym)
            if base in elf_sym_ambiguous:
                ambiguous_global_arrays[sym] = elf_sym_ambiguous[base]
                continue
            winner = elf_sym_winner.get(base)
            if winner is None or winner[0] != obs_idx:
                continue
            global_arrays[sym] = (obs["selected_source"], list(values))
            espec = obs_elem_specs.get(sym)
            if isinstance(espec, (list, tuple)) and len(espec) == 2:
                global_array_elem_specs[sym] = (int(espec[0]), bool(espec[1]))
            if sym in obs_mut_arrs:
                global_mutable_arrays.add(sym)
            if sym in obs_reloc_arrs:
                global_relocated_arrays_map[sym] = obs["selected_source"]
        for sym in obs.get("global_incbin_stubbed_arrays", ()):
            seen_global_array_keys.add(sym)
            base = _base_elf_symbol(sym)
            if base in elf_sym_ambiguous:
                ambiguous_global_arrays[sym] = elf_sym_ambiguous[base]
                continue
            winner = elf_sym_winner.get(base)
            if winner is None or winner[0] != obs_idx:
                continue
            global_incbin_arrays_map[sym] = obs["selected_source"]
        for sym, sval in obs_global_scalars.items():
            seen_global_scalar_keys.add(sym)
            if sym in elf_sym_ambiguous:
                ambiguous_global_scalars[sym] = elf_sym_ambiguous[sym]
                continue
            winner = elf_sym_winner.get(sym)
            if winner is None or winner[0] != obs_idx:
                continue
            global_scalars[sym] = (obs["selected_source"], int(sval))
            if sym in obs_mut_scals:
                global_mutable_scalars.add(sym)
        for sym, bspec in obs.get("global_array_buffer_specs", {}).items():
            if sym in elf_sym_ambiguous:
                continue
            winner = elf_sym_winner.get(sym)
            if winner is None or winner[0] != obs_idx:
                continue
            if (
                isinstance(bspec, (list, tuple))
                and len(bspec) == 2
                and isinstance(bspec[1], (list, tuple))
                and bspec[1]
            ):
                global_array_buffer_specs[sym] = (
                    int(bspec[0]),
                    tuple(int(d) for d in bspec[1]),
                )
        for sym in obs.get("escaped_globals", ()):
            if sym in obs_static_syms or (
                sym in obs_unit_arrays and sym not in obs_global_arrays
            ) or (
                sym in obs_unit_scalars and sym not in obs_global_scalars
            ):
                continue
            global_escaped_symbols.setdefault(sym, obs["selected_source"])
        for sym in obs.get("data_escaped_globals", ()):
            if sym in obs_static_syms or (
                sym in obs_unit_scalars and sym not in obs_global_scalars
            ):
                continue
            global_data_escaped_symbols.setdefault(sym, obs["selected_source"])
        for edge in obs.get("struct_scalar_edges", ()):
            if isinstance(edge, (list, tuple)) and len(edge) == 2:
                global_struct_scalar_edges.append((str(edge[0]), str(edge[1]), obs["selected_source"]))
        for h_nm in obs.get("non_readonly_struct_holders", ()):
            global_non_readonly_struct_holders.add(str(h_nm))
        for gkey, gvals in obs.get("local_integer_arrays", {}).items():
            if gkey.startswith("<global>::"):
                gsym = gkey[len("<global>::"):]
                if gsym in obs_static_syms or (
                    gsym in obs_unit_arrays and gsym not in obs_global_arrays
                ):
                    continue
                bucket = global_const_writes.setdefault(gsym, [])
                for val in gvals:
                    if val not in bucket:
                        bucket.append(val)
            elif gkey.startswith("<scalar_global>::"):
                ssym = gkey[len("<scalar_global>::"):]
                if ssym in obs_static_syms or (
                    ssym in obs_unit_scalars and ssym not in obs_global_scalars
                ):
                    continue
                sbucket = global_scalar_const_writes.setdefault(ssym, [])
                for val in gvals:
                    if val not in sbucket:
                        sbucket.append(val)
        for gkey in obs.get("unresolved_local_arrays", ()):
            if gkey.startswith("<global>::"):
                gsym = gkey[len("<global>::"):]
                if gsym in obs_static_syms or (
                    gsym in obs_unit_arrays and gsym not in obs_global_arrays
                ):
                    continue
                global_nonconst_writes.setdefault(gsym, obs["selected_source"])
            elif gkey.startswith("<scalar_global>::"):
                ssym = gkey[len("<scalar_global>::"):]
                if ssym in obs_static_syms or (
                    ssym in obs_unit_scalars and ssym not in obs_global_scalars
                ):
                    continue
                global_scalar_nonconst_writes.setdefault(ssym, obs["selected_source"])

    # Fail closed if a weak global array/scalar was overridden by an incompatible strong symbol.
    for sym in seen_global_array_keys:
        if sym in ambiguous_global_arrays or sym in global_arrays or sym in global_incbin_arrays_map:
            continue
        base = _base_elf_symbol(sym)
        if base in elf_sym_winner:
            ambiguous_global_arrays[sym] = (
                f"external array {sym} is overridden by incompatible strong definition "
                f"of {base} in {elf_sym_winner[base][1]}"
            )
    for sym in seen_global_scalar_keys:
        if sym in ambiguous_global_scalars or sym in global_scalars:
            continue
        if sym in elf_sym_winner:
            ambiguous_global_scalars[sym] = (
                f"external scalar {sym} is overridden by incompatible strong definition "
                f"in {elf_sym_winner[sym][1]}"
            )
    for h_nm, t_nm, h_src in global_struct_scalar_edges:
        if h_nm in global_non_readonly_struct_holders:
            global_data_escaped_symbols.setdefault(t_nm, h_src)
    for sym in global_mutable_arrays & global_escaped_symbols.keys():
        global_nonconst_writes.setdefault(sym, global_escaped_symbols[sym])
    for sym in global_mutable_scalars & global_data_escaped_symbols.keys():
        global_scalar_nonconst_writes.setdefault(sym, global_data_escaped_symbols[sym])

    global_fn_def_obs: dict[str, Mapping[str, Any]] = {}
    ambiguous_global_functions: dict[str, str] = {}
    seen_global_fn_names: set[str] = set()
    for _obs_idx, _obs in enumerate(observations):
        for _gfn in _obs.get("global_defined_functions", ()):
            seen_global_fn_names.add(_gfn)
            if _gfn in elf_sym_ambiguous:
                ambiguous_global_functions[_gfn] = elf_sym_ambiguous[_gfn]
                continue
            _winner = elf_sym_winner.get(_gfn)
            if _winner is None or _winner[0] != _obs_idx:
                continue
            global_fn_def_obs[_gfn] = _obs
    for _gfn in seen_global_fn_names:
        if _gfn in ambiguous_global_functions or _gfn in global_fn_def_obs:
            continue
        if _gfn in elf_sym_winner:
            ambiguous_global_functions[_gfn] = (
                f"external function {_gfn} is overridden by incompatible strong definition "
                f"in {elf_sym_winner[_gfn][1]}"
            )

    return _ResolvedElfProgram(
        elf_sym_winner=elf_sym_winner,
        elf_sym_ambiguous=elf_sym_ambiguous,
        global_arrays=global_arrays,
        ambiguous_global_arrays=ambiguous_global_arrays,
        global_scalars=global_scalars,
        ambiguous_global_scalars=ambiguous_global_scalars,
        global_array_elem_specs=global_array_elem_specs,
        global_array_buffer_specs=global_array_buffer_specs,
        global_mutable_arrays=global_mutable_arrays,
        global_mutable_scalars=global_mutable_scalars,
        global_incbin_arrays_map=global_incbin_arrays_map,
        global_relocated_arrays_map=global_relocated_arrays_map,
        global_const_writes=global_const_writes,
        global_nonconst_writes=global_nonconst_writes,
        global_scalar_const_writes=global_scalar_const_writes,
        global_scalar_nonconst_writes=global_scalar_nonconst_writes,
        global_fn_def_obs=global_fn_def_obs,
        ambiguous_global_functions=ambiguous_global_functions,
    )


def _build_slot_c_callback_resolver(
    observations: Sequence[Mapping[str, Any]],
    *,
    elf_program: _ResolvedElfProgram | None = None,
):
    """Build a TU/linkage-scoped resolver mapping (consumer_obs_idx, asmc_name) -> [(call_src, val), ...].

    Supports literal values, finite compiler-observed tables (e.g. `SetEventSlotC(ids[i])`),
    and fails closed with CompiledInputError if a text-bound callback has an unresolved producer.
    """
    elf = elf_program if elf_program is not None else _resolve_program_elf_symbols(observations)
    global_arrays = elf.global_arrays
    ambiguous_global_arrays = elf.ambiguous_global_arrays
    global_incbin_arrays_map = elf.global_incbin_arrays_map
    global_const_writes = elf.global_const_writes
    global_nonconst_writes = elf.global_nonconst_writes

    recs_by_unit_fn: dict[tuple[int, str], list[tuple[int, Mapping[str, Any]]]] = {}
    recs_by_obs: dict[int, list[tuple[int, Mapping[str, Any]]]] = {}
    recs_by_fn_fallback: dict[str, list[tuple[int, Mapping[str, Any]]]] = {}
    unit_local_fns: dict[int, set[str]] = {}
    unit_global_fns: dict[int, set[str]] = {}
    global_fn_def_units: dict[str, list[int]] = {}
    legacy_fn_def_units: dict[str, list[int]] = {}
    all_recs: list[tuple[int, Mapping[str, Any]]] = []

    for obs_idx, obs in enumerate(observations):
        has_linkage = (
            "local_defined_functions" in obs or "global_defined_functions" in obs
        )
        l_fns = set(obs.get("local_defined_functions", ()))
        g_fns = {
            fn
            for fn in obs.get("global_defined_functions", ())
            if not elf.is_overridden_weak_function(obs_idx, obs, fn)
        }
        unit_local_fns[obs_idx] = l_fns
        unit_global_fns[obs_idx] = g_fns
        if has_linkage:
            for fn in g_fns:
                global_fn_def_units.setdefault(fn, []).append(obs_idx)
        else:
            for fn in obs.get("defined_functions", ()):
                legacy_fn_def_units.setdefault(fn, []).append(obs_idx)

        slot_c_calls = obs.get("event_slot_c_calls")
        if slot_c_calls is not None:
            for rec in slot_c_calls:
                caller = rec.get("caller")
                if caller:
                    if has_linkage and elf.is_overridden_weak_function(obs_idx, obs, caller):
                        continue
                    recs_by_unit_fn.setdefault((obs_idx, caller), []).append((obs_idx, rec))
                    if not has_linkage or caller in g_fns:
                        recs_by_fn_fallback.setdefault(caller, []).append((obs_idx, rec))
                recs_by_obs.setdefault(obs_idx, []).append((obs_idx, rec))
                all_recs.append((obs_idx, rec))
        else:
            for val in obs.get("event_slot_c_targets", ()):
                rec = {"value": int(val)}
                recs_by_obs.setdefault(obs_idx, []).append((obs_idx, rec))
                all_recs.append((obs_idx, rec))

    def _expand_rec(oi: int, rec: Mapping[str, Any]) -> list[tuple[str, int]]:
        obs = observations[oi]
        src = obs["selected_source"]
        if rec.get("unresolved_expr"):
            raise CompiledInputError(
                f"{src}: SetEventSlotC({rec['unresolved_expr']}) in {rec.get('caller', '<unknown>')} "
                "feeds a dynamic event-text consumer with an unresolved non-constant operand"
            )
        if "value" in rec:
            return [(src, int(rec["value"]))]
        sym = rec.get("symbol")
        if not sym:
            return []
        caller = rec.get("caller")
        delta = int(rec.get("offset_delta", 0))
        guarded = set(rec.get("guarded_sentinels", ()))
        base_casts = rec.get("base_casts", ())
        outer_casts = rec.get("casts", ())
        local_key = rec.get("local_key")
        local_arrays = obs.get("local_integer_arrays", {})
        unresolved_locals = set(obs.get("unresolved_local_arrays", ()))
        unit_incbin = set(obs.get("incbin_stubbed_arrays", ()))
        unit_arrays = obs.get("integer_arrays", {})
        if local_key is not None and local_key in local_arrays:
            values = local_arrays[local_key]
        elif local_key is not None and local_key in unresolved_locals:
            raise CompiledInputError(
                f"{src}: finite automatic array {sym} in {caller} passed to SetEventSlotC "
                "has an unresolved non-constant initializer"
            )
        elif elf.is_unit_local_array(obs, sym) and sym in unit_incbin:
            raise CompiledInputError(
                f"{src}: INCBIN-backed table {sym} passed to SetEventSlotC cannot be validated"
            )
        elif elf.is_unit_local_array(obs, sym) and sym in unit_arrays:
            gkey = f"<global>::{sym}"
            if gkey in unresolved_locals:
                raise CompiledInputError(
                    f"{src}: mutable table {sym} passed to SetEventSlotC has an unresolved write"
                )
            extra = local_arrays.get(gkey, ())
            values = list(unit_arrays[sym]) + [v for v in extra if v not in unit_arrays[sym]]
        elif sym in ambiguous_global_arrays:
            raise CompiledInputError(
                f"{src}: {ambiguous_global_arrays[sym]} (passed to SetEventSlotC)"
            )
        elif sym in global_incbin_arrays_map:
            raise CompiledInputError(
                f"{src}: cross-unit INCBIN-backed table {sym} passed to SetEventSlotC cannot be validated"
            )
        elif sym in global_arrays:
            if sym in global_nonconst_writes:
                raise CompiledInputError(
                    f"{src}: cross-unit mutable table {sym} passed to SetEventSlotC has an unresolved write"
                )
            base_vals = global_arrays[sym][1]
            values = list(base_vals) + [v for v in global_const_writes.get(sym, ()) if v not in base_vals]
        elif f"<global>::{sym}" in unresolved_locals or sym in global_nonconst_writes:
            raise CompiledInputError(
                f"{src}: mutable table {sym} passed to SetEventSlotC has an unresolved write"
            )
        elif f"<global>::{sym}" in local_arrays:
            values = [0] + [v for v in local_arrays[f"<global>::{sym}"] if v != 0]
        else:
            raise CompiledInputError(
                f"{src}: table {sym} passed to SetEventSlotC in {caller} could not be resolved"
            )
        out: list[tuple[str, int]] = []
        for raw_val in values:
            if raw_val in guarded:
                continue
            eff = _apply_c_int_casts(
                _apply_c_int_casts(raw_val, base_casts) + delta, outer_casts
            )
            out.append((src, eff))
        return out

    unit_raw_slot_c_mutators: dict[int, set[str]] = {
        oi: set(obs.get("raw_slot_c_mutating_functions", ()))
        for oi, obs in enumerate(observations)
    }
    unit_indirect_callers: dict[int, set[str]] = {
        oi: set(obs.get("indirect_call_functions", ()))
        for oi, obs in enumerate(observations)
    }

    def _collect_reachable_recs(start_nodes: Sequence[tuple[int, str]]) -> list[tuple[int, Mapping[str, Any]]]:
        visited_fns: set[tuple[int, str]] = set()
        queue_fns: list[tuple[int, str]] = list(start_nodes)
        collected: list[tuple[int, Mapping[str, Any]]] = []
        while queue_fns:
            cur_oi, cur_fn = queue_fns.pop()
            if (cur_oi, cur_fn) in visited_fns:
                continue
            visited_fns.add((cur_oi, cur_fn))
            if cur_fn in unit_raw_slot_c_mutators[cur_oi]:
                raise CompiledInputError(
                    f"{observations[cur_oi]['selected_source']}: callback {cur_fn} writes "
                    "gEventSlots[0xC] directly without SetEventSlotC and cannot be statically admitted"
                )
            if cur_fn in unit_indirect_callers[cur_oi]:
                raise CompiledInputError(
                    f"{observations[cur_oi]['selected_source']}: callback {cur_fn} performs "
                    "an indirect call that may overwrite EVT_SLOT_C and cannot be statically admitted"
                )
            collected.extend(recs_by_unit_fn.get((cur_oi, cur_fn), ()))
            callees = observations[cur_oi].get("function_calls", {}).get(cur_fn, ())
            for callee in callees:
                if callee in _SAFE_NON_SLOT_C_RUNTIME_SYMBOLS:
                    continue
                if callee in unit_local_fns[cur_oi] or callee in unit_global_fns[cur_oi]:
                    if (cur_oi, callee) not in visited_fns:
                        queue_fns.append((cur_oi, callee))
                elif callee in global_fn_def_units:
                    for g_oi in global_fn_def_units[callee]:
                        if (g_oi, callee) not in visited_fns:
                            queue_fns.append((g_oi, callee))
                else:
                    raise CompiledInputError(
                        f"{observations[cur_oi]['selected_source']}: callback {cur_fn} calls "
                        f"unresolved external function {callee} that may overwrite EVT_SLOT_C"
                    )
        return collected

    def _resolve(consumer_obs_idx: int, asmc: str | None) -> list[tuple[str, int]]:
        if not all_recs and not any(unit_raw_slot_c_mutators.values()):
            return []
        selected: list[tuple[int, Mapping[str, Any]]] | None = None
        if asmc:
            if asmc in unit_local_fns[consumer_obs_idx] or asmc in unit_global_fns[consumer_obs_idx]:
                selected = _collect_reachable_recs([(consumer_obs_idx, asmc)])
            elif asmc in global_fn_def_units:
                g_units = global_fn_def_units[asmc]
                selected = _collect_reachable_recs([(oi, asmc) for oi in g_units])
            elif asmc in recs_by_fn_fallback:
                selected = recs_by_fn_fallback[asmc]
            elif asmc in legacy_fn_def_units:
                tu_recs = [r for oi in legacy_fn_def_units[asmc] for r in recs_by_obs.get(oi, ())]
                if tu_recs:
                    selected = tu_recs
            else:
                # Unknown/uncompiled named ASMC callback has no resolvable producer.
                selected = []
        if selected is None:
            selected = all_recs
        expanded: list[tuple[str, int]] = []
        for oi, rec in selected:
            expanded.extend(_expand_rec(oi, rec))
        return expanded

    return _resolve


def _resolve_slot_c_text_bindings(
    observations: Sequence[Mapping[str, Any]],
    cross_unit_event_results: Mapping[
        tuple[int, str],
        tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]],
    ] | None = None,
    suppressed_cross_unit_helpers: frozenset[tuple[int, str]] | set[tuple[int, str]] | None = None,
    *,
    elf_program: _ResolvedElfProgram | None = None,
    overridden_weak_events: frozenset[tuple[int, str]] | set[tuple[int, str]] | None = None,
) -> list[tuple[str, int, str, str, int]]:
    """Bind SetEventSlotC callback values to dynamic event-text consumers reading EVT_SLOT_C.

    Returns deduplicated (call_source, target_id, event_symbol, event_kind, text_mode) tuples.
    """
    elf = elf_program if elf_program is not None else _resolve_program_elf_symbols(observations)
    resolve_cb = _build_slot_c_callback_resolver(observations, elf_program=elf)
    redecoded_map = cross_unit_event_results or {}
    suppressed = suppressed_cross_unit_helpers or set()
    overridden = overridden_weak_events or set()
    bound: list[tuple[str, int, str, str, int]] = []
    seen: set[tuple[str, int, str, str, int]] = set()
    for obs_idx, obs in enumerate(observations):
        redecoded_syms = {sym for (oi, sym) in redecoded_map if oi == obs_idx}
        suppressed_syms = {sym for (oi, sym) in suppressed if oi == obs_idx}
        overridden_syms = {sym for (oi, sym) in overridden if oi == obs_idx}
        skip = redecoded_syms | suppressed_syms | overridden_syms
        eff_msgs = [
            ev for ev in obs.get("event_messages", ())
            if ev.get("symbol") not in skip
        ]
        for sym in sorted(redecoded_syms - suppressed_syms):
            eff_msgs.extend(redecoded_map[(obs_idx, sym)][0])
        for ev in eff_msgs:
            if not ev.get("slot_c_consumer"):
                continue
            sc_asmc = ev.get("slot_c_asmc")
            sc_unit = ev.get("slot_c_unit", obs_idx)
            candidates = resolve_cb(sc_unit, sc_asmc)
            ev_sym = str(ev.get("symbol", ""))
            ev_kind = str(ev.get("kind", "TEXTSHOW"))
            tmode = int(ev.get("text_mode", int(EventTextMode.TUTORIAL_BOX)))
            if sc_asmc and not candidates:
                raise CompiledInputError(
                    f"{obs['selected_source']}: event {ev_sym} {ev_kind} consumes EVT_SLOT_C "
                    f"from {sc_asmc} with no resolvable SetEventSlotC producer"
                )
            sc_ops = ev.get("slot_c_ops")
            for call_src, val in candidates:
                eff_val = _apply_slot_c_ops(val, sc_ops, kind=ev_kind, symbol=ev_sym)
                if eff_val == 0 and ev_kind in ("TEXTSHOW", "EvtTextShow2", "Text_BG", "TutEventExecType0", "TutEventExecType1"):
                    continue
                sig = (call_src, eff_val, ev_sym, ev_kind, tmode)
                if sig not in seen:
                    seen.add(sig)
                    bound.append(sig)
    return bound


def _index_retained_field_values(
    observations: Sequence[Mapping[str, Any]],
    *,
    global_arrays: Mapping[str, Any],
    global_const_writes: Mapping[str, Sequence[int]],
    elf_program: _ResolvedElfProgram | None = None,
) -> tuple[
    dict[tuple[str, str], list[int]],
    dict[int, dict[tuple[str, str], list[int]]],
    dict[tuple[str, str], list[int]],
]:
    """Index retained struct-field message IDs by `(struct, field)` and TU/linkage-scoped `(symbol, field)`."""
    elf = elf_program if elf_program is not None else _resolve_program_elf_symbols(observations)
    by_struct: dict[tuple[str, str], set[int]] = {}
    unit_by_symbol: dict[int, dict[tuple[str, str], set[int]]] = {}
    global_by_symbol: dict[tuple[str, str], set[int]] = {}
    for obs_idx, obs in enumerate(observations):
        obs_id = id(obs)
        u_sym_map = unit_by_symbol.setdefault(obs_id, {})
        static_syms = set(obs.get("static_defined_symbols", ())) | set(
            obs.get("static_written_symbols", ())
        )
        for item in obs.get("retained_fields", ()):
            if item.get("unresolved_mutation"):
                continue
            if elf.is_overridden_weak_retained_field(obs_idx, item, obs):
                continue
            val = int(item["value"])
            sname = str(item.get("struct", ""))
            fname = str(item.get("field", "")).split("[", 1)[0]
            sym = str(item.get("symbol", ""))
            if sname and fname:
                by_struct.setdefault((sname, fname), set()).add(val)
            if sym and fname and not sym.startswith("<"):
                u_sym_map.setdefault((sym, fname), set()).add(val)
                if sym not in static_syms:
                    global_by_symbol.setdefault((sym, fname), set()).add(val)
        unit_arrays = obs.get("integer_arrays", {})
        local_arrays = obs.get("local_integer_arrays", {})
        for fref in obs.get("field_table_refs", ()):
            if fref.get("unresolved_expr"):
                continue
            f_caller = fref.get("caller")
            if f_caller and elf.is_overridden_weak_function(obs_idx, obs, f_caller):
                continue
            sym = fref["symbol"]
            local_key = fref.get("local_key")
            delta = int(fref.get("offset_delta", 0))
            guarded = set(fref.get("guarded_sentinels", ()))
            base_casts = fref.get("base_casts", ())
            outer_casts = fref.get("casts", ())
            if fref.get("is_scalar_global"):
                sc_vals = elf.resolve_scalar_global_values(obs, sym)
                if sc_vals is None:
                    continue
                vals: Sequence[int] = sc_vals
            elif local_key is not None and local_key in local_arrays:
                vals = local_arrays[local_key]
            elif elf.is_unit_local_array(obs, sym) and sym in unit_arrays:
                gkey = f"<global>::{sym}"
                extra = local_arrays.get(gkey, ())
                vals = list(unit_arrays[sym]) + [v for v in extra if v not in unit_arrays[sym]]
            elif sym in elf.ambiguous_global_arrays:
                raise CompiledInputError(
                    f"{obs['selected_source']}: {elf.ambiguous_global_arrays[sym]}"
                )
            elif sym in global_arrays:
                raw_g = global_arrays[sym]
                base_vals = raw_g[1] if isinstance(raw_g, tuple) else raw_g
                vals = list(base_vals) + [v for v in global_const_writes.get(sym, ()) if v not in base_vals]
            elif f"<global>::{sym}" in local_arrays:
                vals = [0] + [v for v in local_arrays[f"<global>::{sym}"] if v != 0]
            else:
                continue
            sname = str(fref.get("struct", ""))
            fname = str(fref.get("field", "")).split("[", 1)[0]
            fsym = str(fref.get("field_symbol", ""))
            for raw_v in vals:
                if raw_v in guarded:
                    continue
                eff_v = _apply_c_int_casts(
                    _apply_c_int_casts(raw_v, base_casts) + delta, outer_casts
                )
                if sname and fname:
                    by_struct.setdefault((sname, fname), set()).add(eff_v)
                if fsym and fname and not fsym.startswith("<"):
                    u_sym_map.setdefault((fsym, fname), set()).add(eff_v)
                    if fsym not in static_syms:
                        global_by_symbol.setdefault((fsym, fname), set()).add(eff_v)
    return (
        {k: sorted(v) for k, v in by_struct.items()},
        {oid: {k: sorted(v) for k, v in smap.items()} for oid, smap in unit_by_symbol.items()},
        {k: sorted(v) for k, v in global_by_symbol.items()},
    )


def _resolve_getter_call_values(
    obs_idx: int,
    gref: Mapping[str, Any],
    *,
    unit_getters_by_idx: Sequence[Mapping[str, tuple[Mapping[str, Any], Mapping[str, Any]]]],
    global_getters: Mapping[str, tuple[Mapping[str, Any], Mapping[str, Any]]],
    global_arrays: Mapping[str, Any],
    global_const_writes: Mapping[str, Sequence[int]],
    global_nonconst_writes: frozenset[str] | set[str] | Mapping[str, str] = frozenset(),
    global_incbin_arrays_map: Mapping[str, str] = (),
    global_relocated_arrays_map: Mapping[str, str] = (),
    retained_field_values: Mapping[tuple[str, str], Sequence[int]] | None = None,
    unit_symbol_field_values: Mapping[int, Mapping[tuple[str, str], Sequence[int]]] | None = None,
    global_symbol_field_values: Mapping[tuple[str, str], Sequence[int]] | None = None,
    unit_defined_fns_by_idx: Sequence[tuple[str, frozenset[str]]] | None = None,
    global_defined_fns: Mapping[str, str] | None = None,
    ambiguous_global_arrays: Mapping[str, str] = (),
    ambiguous_global_functions: Mapping[str, str] = (),
) -> tuple[str, list[int]] | None:
    callee = gref["callee"]
    fn = gref["function"]
    outer_casts = gref.get("casts", ())
    caller_src = (
        unit_defined_fns_by_idx[obs_idx][0]
        if (unit_defined_fns_by_idx is not None and obs_idx < len(unit_defined_fns_by_idx))
        else "<unknown>"
    )
    g_entry = unit_getters_by_idx[obs_idx].get(callee)
    if g_entry is None:
        # Never fall back to an unrelated external/global getter when `callee` is defined
        # in the caller's own translation unit with only unresolved returns (4925751396).
        if unit_defined_fns_by_idx is not None and obs_idx < len(unit_defined_fns_by_idx):
            _csrc, local_fns = unit_defined_fns_by_idx[obs_idx]
            if callee in local_fns:
                raise CompiledInputError(
                    f"{caller_src}: locally defined getter {callee} passed to {fn} has an "
                    "unresolved non-constant return and cannot be admitted as a complete finite set"
                )
        if ambiguous_global_functions and callee in ambiguous_global_functions:
            raise CompiledInputError(
                f"{caller_src}: {ambiguous_global_functions[callee]} (passed to {fn})"
            )
        g_entry = global_getters.get(callee)
        if g_entry is None:
            # Reject globally defined getters in other selected translation units whose returns
            # are all unresolved, without confusing them with unrelated file-local static
            # functions (4932778490).
            if global_defined_fns is not None and callee in global_defined_fns:
                def_src = global_defined_fns[callee]
                raise CompiledInputError(
                    f"{def_src}: globally defined getter {callee} passed to {fn} "
                    f"(from {caller_src}) has an unresolved non-constant return and "
                    "cannot be admitted as a complete finite set"
                )
            return None
    g_obs, g_spec = g_entry
    g_src = g_obs["selected_source"]
    if g_spec.get("has_unresolved_return"):
        raise CompiledInputError(
            f"{g_src}: getter {callee} passed to {fn} has an unresolved non-constant return "
            "and cannot be admitted as a complete finite set"
        )
    g_unit_arrays = g_obs.get("integer_arrays", {})
    g_local_arrays = g_obs.get("local_integer_arrays", {})
    g_unresolved_locals = set(g_obs.get("unresolved_local_arrays", ()))
    g_unit_incbin = set(g_obs.get("incbin_stubbed_arrays", ()))
    g_unit_reloc = set(g_obs.get("relocated_integer_arrays", ()))
    incbin_map = dict(global_incbin_arrays_map) if global_incbin_arrays_map else {}
    reloc_map = dict(global_relocated_arrays_map) if global_relocated_arrays_map else {}
    ambig_arr_map = dict(ambiguous_global_arrays) if ambiguous_global_arrays else {}
    resolved_vals: list[int] = [
        _apply_c_int_casts(int(v), outer_casts)
        for v in g_spec.get("literals", ())
    ]
    for aref in g_spec.get("arrays", ()):
        asym = aref["symbol"]
        alocal = aref.get("local_key")
        adelta = int(aref.get("offset_delta", 0))
        ab_casts = aref.get("base_casts", ())
        # Cast lists are outermost-first (_apply_c_int_casts applies reversed(casts)),
        # so caller casts wrap outside the getter's return casts (4924237487).
        ao_casts = list(outer_casts) + list(aref.get("casts", ()))
        is_unit_local = _ResolvedElfProgram.is_unit_local_array(g_obs, asym)
        if alocal is not None and alocal in g_local_arrays:
            avals = g_local_arrays[alocal]
        elif alocal is not None and alocal in g_unresolved_locals:
            raise CompiledInputError(
                f"{g_src}: finite automatic array {asym} returned by getter {callee} "
                f"passed to {fn} has an unresolved non-constant initializer or write"
            )
        elif is_unit_local and asym in g_unit_incbin:
            raise CompiledInputError(
                f"{g_src}: INCBIN-backed message table {asym} returned by getter {callee} "
                f"passed to {fn} cannot be validated through stubbed observation"
            )
        elif is_unit_local and asym in g_unit_reloc:
            raise CompiledInputError(
                f"{g_src}: finite integer table {asym} returned by getter {callee} "
                f"passed to {fn} contains relocated address-valued element(s)"
            )
        elif is_unit_local and asym in g_unit_arrays:
            agkey = f"<global>::{asym}"
            if agkey in g_unresolved_locals:
                raise CompiledInputError(
                    f"{g_src}: mutable integer table {asym} returned by getter {callee} "
                    f"passed to {fn} has an unresolved non-constant write or escape"
                )
            extra = g_local_arrays.get(agkey, ())
            avals = list(g_unit_arrays[asym]) + [v for v in extra if v not in g_unit_arrays[asym]]
        elif asym in ambig_arr_map:
            raise CompiledInputError(
                f"{g_src}: {ambig_arr_map[asym]} (returned by getter {callee} passed to {fn})"
            )
        elif asym in incbin_map:
            raise CompiledInputError(
                f"{g_src}: cross-unit INCBIN-backed message table {asym} (from "
                f"{incbin_map[asym]}) returned by getter {callee} passed to {fn} "
                "cannot be validated through stubbed observation"
            )
        elif asym in reloc_map:
            raise CompiledInputError(
                f"{g_src}: cross-unit finite integer table {asym} (from "
                f"{reloc_map[asym]}) returned by getter {callee} passed to {fn} "
                "contains relocated address-valued element(s)"
            )
        elif asym in global_arrays:
            if asym in global_nonconst_writes:
                raise CompiledInputError(
                    f"{g_src}: mutable integer table {asym} returned by getter {callee} "
                    f"passed to {fn} has an unresolved non-constant write or escape"
                )
            raw_g = global_arrays[asym]
            base_vals = raw_g[1] if isinstance(raw_g, tuple) else raw_g
            avals = list(base_vals) + [v for v in global_const_writes.get(asym, ()) if v not in base_vals]
        elif f"<global>::{asym}" in g_unresolved_locals:
            raise CompiledInputError(
                f"{g_src}: mutable integer table {asym} returned by getter {callee} "
                f"passed to {fn} has an unresolved non-constant write or escape"
            )
        elif f"<global>::{asym}" in g_local_arrays:
            avals = [0] + [v for v in g_local_arrays[f"<global>::{asym}"] if v != 0]
        else:
            avals = None
        if avals is None:
            continue
        for raw_v in avals:
            eff_v = _apply_c_int_casts(
                _apply_c_int_casts(raw_v, ab_casts) + adelta, ao_casts
            )
            resolved_vals.append(eff_v)
    g_unit_sym_fields = (unit_symbol_field_values or {}).get(id(g_obs), {})
    for fref in g_spec.get("fields", ()):
        fname = fref["field"]
        fo_casts = list(outer_casts) + list(fref.get("casts", ()))
        if "struct" in fref:
            sname = fref["struct"]
            fvals = (retained_field_values or {}).get((sname, fname), ())
        else:
            fsym = fref["symbol"]
            # Resolve against the getter's defining translation unit first so unrelated
            # static tables with the same symbol name in other units never leak (4925575239).
            if (fsym, fname) in g_unit_sym_fields:
                fvals = g_unit_sym_fields[(fsym, fname)]
            elif global_symbol_field_values is not None and (fsym, fname) in global_symbol_field_values:
                fvals = global_symbol_field_values[(fsym, fname)]
            else:
                raise CompiledInputError(
                    f"{g_src}: getter {callee} passed to {fn} returns unresolved struct field "
                    f"{fsym}.{fname} not present in observed retained tables"
                )
        for raw_v in fvals:
            # Preserve message ID 0 through getter resolution so consumers like PutSioText
            # retain their renderer/width requirements on slot 0 (4925575315).
            resolved_vals.append(_apply_c_int_casts(raw_v, fo_casts))
    return g_src, resolved_vals


def _index_message_getters(
    observations: Sequence[Mapping[str, Any]],
    *,
    elf_program: _ResolvedElfProgram | None = None,
) -> tuple[
    list[dict[str, tuple[Mapping[str, Any], Mapping[str, Any]]]],
    dict[str, tuple[Mapping[str, Any], Mapping[str, Any]]],
    dict[str, str],
]:
    elf = elf_program if elf_program is not None else _resolve_program_elf_symbols(observations)
    unit_getters_by_idx: list[dict[str, tuple[Mapping[str, Any], Mapping[str, Any]]]] = []
    global_getters: dict[str, tuple[Mapping[str, Any], Mapping[str, Any]]] = {}
    global_defined_fns: dict[str, str] = {}
    for obs_idx, obs in enumerate(observations):
        local_defined = set(obs.get("local_defined_functions", ()))
        global_defined = set(obs.get("global_defined_functions", ()))
        for gfn in global_defined:
            if gfn in elf.ambiguous_global_functions or elf.is_overridden_weak_function(obs_idx, obs, gfn):
                continue
            global_defined_fns[gfn] = obs["selected_source"]
        has_linkage = bool(local_defined or global_defined)
        u_map: dict[str, tuple[Mapping[str, Any], Mapping[str, Any]]] = {}
        for gname, gspec in obs.get("message_getters", {}).items():
            if gname in local_defined:
                u_map[gname] = (obs, gspec)
            elif has_linkage and gname in global_defined:
                if gname in elf.ambiguous_global_functions or elf.is_overridden_weak_function(obs_idx, obs, gname):
                    continue
                u_map[gname] = (obs, gspec)
                global_getters[gname] = (obs, gspec)
            else:
                u_map[gname] = (obs, gspec)
                if (not has_linkage) or (gname not in local_defined):
                    global_getters[gname] = (obs, gspec)
        unit_getters_by_idx.append(u_map)
    return unit_getters_by_idx, global_getters, global_defined_fns


def extract_renderer_observations(
    observations: Sequence[Mapping[str, Any]],
    *,
    target_count: int,
    cross_unit_event_results: Mapping[
        tuple[int, str],
        tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]],
    ] | None = None,
    suppressed_cross_unit_helpers: frozenset[tuple[int, str]] | set[tuple[int, str]] | None = None,
    elf_program: _ResolvedElfProgram | None = None,
    overridden_weak_events: frozenset[tuple[int, str]] | set[tuple[int, str]] | None = None,
) -> dict[str, Any]:
    """Derive renderer surface, description, and direct talk/box/cg/subtitle sets from compiled observations."""
    elf = elf_program if elf_program is not None else _resolve_program_elf_symbols(observations)
    global_arrays = elf.global_arrays
    ambiguous_global_arrays = elf.ambiguous_global_arrays
    global_const_writes = elf.global_const_writes
    global_nonconst_writes = elf.global_nonconst_writes
    global_incbin_arrays_map = elf.global_incbin_arrays_map
    global_relocated_arrays_map = elf.global_relocated_arrays_map
    if overridden_weak_events is None:
        eff_overridden_weak_events: set[tuple[int, str]] = set()
        for _oi, _obs in enumerate(observations):
            for _ev_sym in _obs.get("global_event_script_names", ()):
                _ev_w = elf.elf_sym_winner.get(_ev_sym)
                if _ev_w is not None and _ev_w[0] != _oi:
                    eff_overridden_weak_events.add((_oi, _ev_sym))
    else:
        eff_overridden_weak_events = set(overridden_weak_events)

    def _resolve_renderer_shop_offsets(
        obs: Mapping[str, Any], offset_table_name: str, fn_name: str
    ) -> list[int]:
        return elf.resolve_shop_offsets(
            obs,
            offset_table_name,
            fn_name,
            obs["selected_source"],
            allow_legacy_fallback=True,
        )

    surface_targets: dict[str, set[int]] = {
        "character_name_40": set(),
        "class_name_64": set(),
        "item_name_56": set(),
    }
    description_targets: set[int] = set()
    ending_title_targets: set[int] = set()
    ending_body_targets: set[int] = set()
    ending_targets: set[int] = set()
    helpbox_max_lines: dict[int, int] = {}
    direct_system: dict[int, set[str]] = {}
    direct_system_widths: dict[int, int] = {}
    direct_system_strlen_ids: set[int] = set()
    # Preserve per-consumer bytewise-ASCII rendering mode and dynamic tile-allocation
    # bounds paired with each consumer's style so shared message IDs never merge width
    # caps or strlen_sized flags across modes/styles (4932018013, 4932778315, 4932931189).
    direct_ascii_constraints: dict[
        int, dict[tuple[str, int | None, bool, tuple[DynamicTileAlloc, ...]], set[str]]
    ] = {}
    direct_text_constraints: dict[
        int, dict[tuple[str, int | None, int | None, bool, tuple[DynamicTileAlloc, ...]], set[str]]
    ] = {}
    direct_system_max_lines: dict[int, int] = {}

    # Interprocedural active-font propagation (4930225571, 4937538235):
    #   1. Bottom-up monotone fixed point: compute each function's exact exit transfer
    #      `callee_exit_out[fk] ⊆ {"<entry>", "system", "talk"}` across all return/exit paths
    #      so BOTH Talk-setting AND System-restoring helpers propagate cleanly (including
    #      dominating restorations and conditional `{system, talk}` ambiguity).
    #   2. Top-down monotone fixed point: compute each function's reachable entry font set
    #      `func_entry_styles[fk] ⊆ {"system", "talk"}` along every call edge timeline.
    # Note: unit-local `static` functions are keyed by `(obs_idx, fn)` while external/global
    # functions share `(None, fn)` so static helpers in unrelated TUs never collide.
    _local_only_fns: dict[int, set[str]] = {
        oi: set(obs.get("local_defined_functions", ()))
        for oi, obs in enumerate(observations)
    }

    def _fn_key(oi: int, fn_name: str) -> tuple[int | None, str]:
        return (oi, fn_name) if fn_name in _local_only_fns.get(oi, ()) else (None, fn_name)

    _font_summaries: dict[tuple[int | None, str], list[tuple[int, Mapping[str, Any]]]] = {}
    for oi, obs in enumerate(observations):
        for fn_nm, fsum in obs.get("func_font_summaries", {}).items():
            if elf.is_overridden_weak_function(oi, obs, fn_nm):
                continue
            _font_summaries.setdefault(_fn_key(oi, fn_nm), []).append((oi, fsum))

    def _eval_font_timeline(
        oi: int | None,
        tl: Mapping[str, Any],
        entry_styles: frozenset[str],
        exit_map: Mapping[tuple[int | None, str], frozenset[str]],
        *,
        finalize: bool = False,
    ) -> frozenset[str]:
        styles: set[str] = (
            set(entry_styles)
            if tl.get("base_inherits", True)
            else set(tl.get("base_styles", ()))
        )
        for step in tl.get("steps", ()):
            kind = step[0]
            if kind == "direct":
                gk = step[1]
                if gk == "both":
                    styles.update(("system", "talk"))
                else:
                    styles.add(gk)
            elif kind == "call":
                callee_nm = str(step[1])
                dominates = bool(step[2])
                ck = _fn_key(oi, callee_nm) if oi is not None else (None, callee_nm)
                if ck not in exit_map:
                    # External/unobserved callee: conservative passthrough.
                    continue
                c_out = exit_map[ck]
                if finalize and not c_out:
                    continue
                c_sets = c_out - {"<entry>"}
                if dominates and "<entry>" not in c_out:
                    styles = set(c_sets)
                else:
                    styles.update(c_sets)
        return frozenset(styles)

    callee_exit_out: dict[tuple[int | None, str], frozenset[str]] = {
        fk: frozenset() for fk in _font_summaries
    }
    _fp_changed = True
    while _fp_changed:
        _fp_changed = False
        for fk, entries in _font_summaries.items():
            cur = set(callee_exit_out[fk])
            for oi, fsum in entries:
                if "exit_timelines" in fsum:
                    for etl in fsum["exit_timelines"]:
                        cur.update(
                            _eval_font_timeline(
                                oi, etl, frozenset(("<entry>",)), callee_exit_out
                            )
                        )
                else:
                    # Backward compatibility with legacy synthetic summary fixtures.
                    if fsum.get("sets_talk"):
                        cur.add("talk")
                    if fsum.get("sets_system"):
                        cur.add("system")
                    if fsum.get("inherits_entry_at_exit", True):
                        cur.add("<entry>")
                    for c_nm in fsum.get("exit_pre_callees", ()):
                        c_out = callee_exit_out.get(_fn_key(oi, c_nm))
                        if c_out:
                            cur.update(c_out - {"<entry>"})
            new_out = frozenset(cur)
            if new_out != callee_exit_out[fk]:
                callee_exit_out[fk] = new_out
                _fp_changed = True
    for fk, out_val in list(callee_exit_out.items()):
        if not out_val:
            callee_exit_out[fk] = frozenset(("<entry>",))

    func_entry_styles: dict[tuple[int | None, str], frozenset[str]] = {
        fk: frozenset(("system",)) for fk in _font_summaries
    }
    _fp_changed = True
    while _fp_changed:
        _fp_changed = False
        for fk, entries in _font_summaries.items():
            caller_entry = func_entry_styles[fk]
            for oi, fsum in entries:
                for edge in fsum.get("call_edges", ()):
                    ck = _fn_key(oi, edge["callee"])
                    if ck not in func_entry_styles:
                        continue
                    if "timeline" in edge:
                        edge_styles = _eval_font_timeline(
                            oi,
                            edge["timeline"],
                            caller_entry,
                            callee_exit_out,
                            finalize=True,
                        )
                    else:
                        edge_styles_s: set[str] = set()
                        if edge.get("local_talk"):
                            edge_styles_s.add("talk")
                        if edge.get("local_system"):
                            edge_styles_s.add("system")
                        if edge.get("inherits_entry"):
                            edge_styles_s.update(caller_entry)
                        for pc in edge.get("pre_callees", ()):
                            c_out = callee_exit_out.get(_fn_key(oi, pc))
                            if c_out:
                                edge_styles_s.update(c_out - {"<entry>"})
                        edge_styles = frozenset(edge_styles_s)
                    merged = func_entry_styles[ck] | edge_styles
                    if merged != func_entry_styles[ck]:
                        func_entry_styles[ck] = merged
                        _fp_changed = True

    # Interprocedural & ProcCmd CG proc retained-geometry analysis (src/cgtext.c:610-628, 4936580916):
    # When gProcScr_CgTextMain is already active, StartCgText replaces proc->str while retaining
    # the active proc's boxWidth and boxHeight (including initialized CgTextSt.texts choice slots).
    # Geometry key: (width_px, box_height, auto_size, unresolved, site_oi, site_fn, site_pos, const_tid, in_loop)
    _cg_summaries: dict[tuple[int | None, str], list[tuple[int, Mapping[str, Any]]]] = {}
    for oi, obs in enumerate(observations):
        for fn_nm, csum in obs.get("func_cg_summaries", {}).items():
            if elf.is_overridden_weak_function(oi, obs, fn_nm):
                continue
            _cg_summaries.setdefault(_fn_key(oi, fn_nm), []).append((oi, csum))

    def _cg_geom_key(
        oi: int, fn_nm: str, g: Mapping[str, Any]
    ) -> tuple[int | None, int | None, bool, str | None, int, str, int, int | None, bool]:
        return (
            g.get("width_px"),
            g.get("box_height"),
            bool(g.get("auto_size", False)),
            g.get("unresolved"),
            oi,
            fn_nm,
            int(g.get("site_pos", -1)),
            g.get("const_tid"),
            bool(g.get("in_loop", False) or g.get("loop_self", False)),
        )

    # Bottom-up fixed point: compute functions that unconditionally end CG proc (`fn_must_end_cg`)
    # and CG geometries a function may leave active on exit (`fn_exit_cg_geoms`).
    fn_must_end_cg: set[tuple[int | None, str]] = {(None, "EndCgText")}
    fn_exit_cg_geoms: dict[
        tuple[int | None, str],
        set[tuple[int | None, int | None, bool, str | None, int, str, int, int | None, bool]],
    ] = {}
    if (None, "EventText_StartCgTextMsg") not in _cg_summaries:
        fn_exit_cg_geoms[(None, "EventText_StartCgTextMsg")] = {
            (160, 4, False, None, -1, "EventText_StartCgTextMsg", -1, None, False)
        }

    def _cg_ctx_geoms(
        oi: int,
        caller_nm: str,
        ctx: Mapping[str, Any],
        entry_geoms: set[tuple[int | None, int | None, bool, str | None, int, str, int, int | None, bool]],
    ) -> set[tuple[int | None, int | None, bool, str | None, int, str, int, int | None, bool]]:
        eff_dom_end = -1
        for c_pos, c_nm in ctx.get("dom_pre_callees", ()):
            if _fn_key(oi, c_nm) in fn_must_end_cg:
                eff_dom_end = max(eff_dom_end, int(c_pos))
        eff_inherits = bool(ctx.get("inherits_entry", True)) and (eff_dom_end == -1)
        out: set[tuple[int | None, int | None, bool, str | None, int, str, int, int | None, bool]] = (
            set(entry_geoms) if eff_inherits else set()
        )
        for g in ctx.get("local_prev_geoms", ()):
            if eff_dom_end != -1 and int(g.get("site_pos", -1)) <= eff_dom_end:
                continue
            out.add(_cg_geom_key(oi, caller_nm, g))
        for c_pos, c_nm in ctx.get("pre_callees", ()):
            if eff_dom_end != -1 and int(c_pos) <= eff_dom_end:
                continue
            out |= fn_exit_cg_geoms.get(_fn_key(oi, c_nm), set())
        return out

    _cg_fp = True
    while _cg_fp:
        _cg_fp = False
        for fk, entries in _cg_summaries.items():
            cur_geoms = fn_exit_cg_geoms.setdefault(fk, set())
            before_len = len(cur_geoms)
            all_end = bool(entries)
            for oi, csum in entries:
                fn_nm = fk[1]
                eff_dom_end = -1
                for c_pos, c_nm in csum.get("exit_dom_pre_callees", ()):
                    if _fn_key(oi, c_nm) in fn_must_end_cg:
                        eff_dom_end = max(eff_dom_end, int(c_pos))
                has_end = bool(csum.get("has_dom_end_at_exit")) or (eff_dom_end != -1)
                entry_has_after = False
                for g in csum.get("exit_local_starts", ()):
                    if eff_dom_end != -1 and int(g.get("site_pos", -1)) <= eff_dom_end:
                        continue
                    cur_geoms.add(_cg_geom_key(oi, fn_nm, g))
                    entry_has_after = True
                for c_pos, c_nm in csum.get("exit_pre_callees", ()):
                    if eff_dom_end != -1 and int(c_pos) <= eff_dom_end:
                        continue
                    cg_c = fn_exit_cg_geoms.get(_fn_key(oi, c_nm), set())
                    if cg_c:
                        cur_geoms |= cg_c
                        entry_has_after = True
                if not has_end or entry_has_after:
                    all_end = False
            if len(cur_geoms) > before_len:
                _cg_fp = True
            if all_end and fk not in fn_must_end_cg:
                fn_must_end_cg.add(fk)
                _cg_fp = True

    def _fn_cg_exit_inherits_entry(fk: tuple[int | None, str]) -> bool:
        if fk in fn_must_end_cg:
            return False
        entries = _cg_summaries.get(fk)
        if not entries:
            return True
        for oi, csum in entries:
            if not csum.get("exit_inherits_entry", True):
                continue
            if any(
                _fn_key(oi, c_nm) in fn_must_end_cg
                for _, c_nm in csum.get("exit_dom_pre_callees", ())
            ):
                continue
            return True
        return False

    # Collect non-overridden ProcCmd scripts and function reachability sets.
    live_proc_scripts: list[tuple[int, str, str, Sequence[Sequence[Any]]]] = []
    proc_script_by_key: dict[tuple[int | None, str], int] = {}
    all_proc_script_fns: set[tuple[int | None, str]] = set()
    for oi, obs in enumerate(observations):
        for pscr in obs.get("cg_proc_scripts", ()):
            p_sym = str(pscr["symbol"])
            p_bind = str(pscr.get("binding", "global"))
            if p_bind == "weak":
                p_win = elf.elf_sym_winner.get(p_sym)
                if p_win is not None and p_win[0] != oi:
                    continue
            p_ops = pscr.get("ops", ())
            p_idx = len(live_proc_scripts)
            live_proc_scripts.append((oi, p_sym, p_bind, p_ops))
            p_key = (oi, p_sym) if p_bind == "local" else (None, p_sym)
            proc_script_by_key[p_key] = p_idx
            for op in p_ops:
                if op and op[0] == "call" and len(op) >= 4:
                    op_fk = (oi, op[2]) if (op[3] or op[2] in _local_only_fns.get(oi, ())) else (None, op[2])
                    all_proc_script_fns.add(op_fk)

    all_called_fns: set[tuple[int | None, str]] = set()
    all_nonproc_reloc_fns: set[tuple[int | None, str]] = set()
    for fk_c, c_entries in _cg_summaries.items():
        for oi_c, csum_c in c_entries:
            for edge_c in csum_c.get("call_edges", ()):
                all_called_fns.add(_fn_key(oi_c, edge_c["callee"]))
    for oi, obs in enumerate(observations):
        for r_lfn in obs.get("referenced_local_functions", ()):
            all_nonproc_reloc_fns.add((oi, r_lfn))
        for r_gfn in obs.get("referenced_global_functions", ()):
            all_nonproc_reloc_fns.add((None, r_gfn))

    has_rom_entry = any(
        "AgbMain" in obs.get("global_defined_functions", ()) for obs in observations
    )
    _ROM_ENTRY_FNS = frozenset(((None, "AgbMain"), (None, "IrqMain"), (None, "IntrMain")))

    def _is_dead_cg_fn(fk: tuple[int | None, str]) -> bool:
        return (
            has_rom_entry
            and fk not in _ROM_ENTRY_FNS
            and fk not in all_called_fns
            and fk not in all_nonproc_reloc_fns
            and fk not in all_proc_script_fns
        )

    def _is_proccmd_only_cg_fn(fk: tuple[int | None, str]) -> bool:
        return (
            fk in all_proc_script_fns
            and fk not in all_called_fns
            and fk not in all_nonproc_reloc_fns
        )

    global_escaped_cg_geoms: set[
        tuple[int | None, int | None, bool, str | None, int, str, int, int | None, bool]
    ] = set()
    for fk, ex_geoms in fn_exit_cg_geoms.items():
        if not ex_geoms or fk not in _cg_summaries or _is_dead_cg_fn(fk) or _is_proccmd_only_cg_fn(fk):
            continue
        if fk[0] is None or fk not in all_called_fns or fk in all_nonproc_reloc_fns:
            global_escaped_cg_geoms |= ex_geoms

    fn_entry_cg_geoms: dict[
        tuple[int | None, str],
        set[tuple[int | None, int | None, bool, str | None, int, str, int, int | None, bool]],
    ] = {}

    # Top-down + ProcCmd dataflow fixed point until global_escaped_cg_geoms & fn_entry_cg_geoms stabilize.
    _cg_td_fp = True
    while _cg_td_fp:
        _cg_td_fp = False
        # Seed non-dead, non-ProcCmd-only top-level/callback functions with global_escaped_cg_geoms.
        if global_escaped_cg_geoms:
            for fk in _cg_summaries:
                if _is_dead_cg_fn(fk) or _is_proccmd_only_cg_fn(fk):
                    continue
                if fk[0] is None or fk not in all_called_fns or fk in all_nonproc_reloc_fns:
                    ent = fn_entry_cg_geoms.setdefault(fk, set())
                    if not global_escaped_cg_geoms.issubset(ent):
                        ent |= global_escaped_cg_geoms
                        _cg_td_fp = True

        # Forward dataflow over every live ProcCmd script (respecting PROC_WHILE(CgTextExists),
        # PROC_WHILE_EXISTS/PROC_END_EACH(gProcScr_CgTextMain), PROC_REPEAT, PROC_GOTO/JUMP,
        # and callback-initiated Proc_Goto skipping wait_cg).
        if live_proc_scripts:
            scr_in: list[
                list[set[tuple[int | None, int | None, bool, str | None, int, str, int, int | None, bool]]]
            ] = [
                [set() for _ in p_ops] for _oi, _psym, _pbind, p_ops in live_proc_scripts
            ]
            for s_idx, (_oi, _psym, _pbind, p_ops) in enumerate(live_proc_scripts):
                if p_ops and global_escaped_cg_geoms:
                    scr_in[s_idx][0] |= global_escaped_cg_geoms
            scr_labels: list[dict[int, list[int]]] = []
            for _oi, _psym, _pbind, p_ops in live_proc_scripts:
                lmap: dict[int, list[int]] = {}
                for idx_op, op in enumerate(p_ops):
                    if op and op[0] == "label":
                        lmap.setdefault(int(op[1]), []).append(idx_op)
                scr_labels.append(lmap)
            _ps_fp = True
            while _ps_fp:
                _ps_fp = False
                for s_idx, (s_oi, _psym, _pbind, p_ops) in enumerate(live_proc_scripts):
                    s_in = scr_in[s_idx]
                    lmap = scr_labels[s_idx]
                    n_ops = len(p_ops)
                    for idx_op, op in enumerate(p_ops):
                        if not op:
                            continue
                        cur_g = s_in[idx_op]
                        kind = op[0]
                        if kind == "end":
                            if cur_g and not cur_g.issubset(global_escaped_cg_geoms):
                                global_escaped_cg_geoms |= cur_g
                                _cg_td_fp = True
                        elif kind == "wait_cg":
                            pass  # Clears active CG proc: out = set()
                        elif kind == "yield":
                            if cur_g and not cur_g.issubset(global_escaped_cg_geoms):
                                global_escaped_cg_geoms |= cur_g
                                _cg_td_fp = True
                            if idx_op + 1 < n_ops and cur_g and not cur_g.issubset(s_in[idx_op + 1]):
                                s_in[idx_op + 1] |= cur_g
                                _ps_fp = True
                        elif kind == "label":
                            if idx_op + 1 < n_ops and not cur_g.issubset(s_in[idx_op + 1]):
                                s_in[idx_op + 1] |= cur_g
                                _ps_fp = True
                        elif kind == "goto":
                            tgts = lmap.get(int(op[1]), ())
                            if tgts:
                                for ti in tgts:
                                    if not cur_g.issubset(s_in[ti]):
                                        s_in[ti] |= cur_g
                                        _ps_fp = True
                            elif cur_g and not cur_g.issubset(global_escaped_cg_geoms):
                                global_escaped_cg_geoms |= cur_g
                                _cg_td_fp = True
                        elif kind == "jump":
                            jk = (s_oi, op[1]) if op[2] else (None, op[1])
                            j_idx = proc_script_by_key.get(jk)
                            if j_idx is not None and live_proc_scripts[j_idx][3]:
                                if not cur_g.issubset(scr_in[j_idx][0]):
                                    scr_in[j_idx][0] |= cur_g
                                    _ps_fp = True
                            elif cur_g and not cur_g.issubset(global_escaped_cg_geoms):
                                global_escaped_cg_geoms |= cur_g
                                _cg_td_fp = True
                        elif kind == "call":
                            c_opcode, c_fn, c_is_loc = int(op[1]), str(op[2]), bool(op[3])
                            cfk = (
                                (s_oi, c_fn)
                                if (c_is_loc or c_fn in _local_only_fns.get(s_oi, ()))
                                else (None, c_fn)
                            )
                            if cur_g:
                                c_ent = fn_entry_cg_geoms.setdefault(cfk, set())
                                if not cur_g.issubset(c_ent):
                                    c_ent |= cur_g
                                    _cg_td_fp = True
                            if cfk in fn_must_end_cg:
                                out_g: set[
                                    tuple[int | None, int | None, bool, str | None, int, str, int, int | None, bool]
                                ] = set()
                            elif not _fn_cg_exit_inherits_entry(cfk):
                                out_g = set(fn_exit_cg_geoms.get(cfk, set()))
                            else:
                                out_g = cur_g | fn_exit_cg_geoms.get(cfk, set())
                            if c_opcode == 0x03 and out_g:  # PROC_REPEAT loops on itself
                                if not out_g.issubset(s_in[idx_op]):
                                    s_in[idx_op] |= out_g
                                    _ps_fp = True
                            # If callback calls Proc_Goto/Proc_GotoScript while CG proc can be active,
                            # it may bypass a following PROC_WHILE(CgTextExists).
                            for g_oi, g_csum in _cg_summaries.get(cfk, ()):
                                for gctx in g_csum.get("goto_contexts", ()):
                                    g_geoms = _cg_ctx_geoms(g_oi, c_fn, gctx, cur_g)
                                    if g_geoms:
                                        for l_indices in lmap.values():
                                            for li in l_indices:
                                                if not g_geoms.issubset(s_in[li]):
                                                    s_in[li] |= g_geoms
                                                    _ps_fp = True
                                        if not g_geoms.issubset(global_escaped_cg_geoms):
                                            global_escaped_cg_geoms |= g_geoms
                                            _cg_td_fp = True
                            if idx_op + 1 < n_ops:
                                if out_g and not out_g.issubset(s_in[idx_op + 1]):
                                    s_in[idx_op + 1] |= out_g
                                    _ps_fp = True
                            elif out_g and not out_g.issubset(global_escaped_cg_geoms):
                                global_escaped_cg_geoms |= out_g
                                _cg_td_fp = True

        # Propagate top-down along C call edges.
        for fk, entries in _cg_summaries.items():
            if _is_dead_cg_fn(fk):
                continue
            caller_entry = fn_entry_cg_geoms.get(fk, set())
            for oi, csum in entries:
                for edge in csum.get("call_edges", ()):
                    edge_g = _cg_ctx_geoms(oi, fk[1], edge, caller_entry)
                    if not edge_g:
                        continue
                    ck = _fn_key(oi, edge["callee"])
                    c_ent = fn_entry_cg_geoms.setdefault(ck, set())
                    if not edge_g.issubset(c_ent):
                        c_ent |= edge_g
                        _cg_td_fp = True

    def _apply_retained_cg_geoms(
        tid: int,
        src: str,
        fn: str,
        prev_geoms: Iterable[
            tuple[int | None, int | None, bool, str | None, int, str, int, int | None, bool]
        ],
        *,
        cur_site_key: tuple[int | None, str | None, int | None] = (None, None, None),
        cur_in_loop: bool = False,
    ) -> None:
        for (
            p_w,
            p_h,
            p_auto,
            p_unres,
            p_oi,
            p_fn,
            p_pos,
            p_const_tid,
            p_in_loop,
        ) in prev_geoms:
            if p_unres:
                raise CompiledInputError(
                    f"{src}: {fn} target 0x{tid:04X} may reuse an active CG proc with "
                    f"unresolved geometry ({p_unres})"
                )
            if p_auto:
                # Re-entering the exact same non-loop single-literal auto-size StartCgText
                # for the exact same message ID retains identical measured dimensions; any
                # other auto-sized prior proc retains data-dependent geometry from an earlier
                # message and must fail closed unless proven ended.
                if (
                    cur_site_key == (p_oi, p_fn, p_pos)
                    and not cur_in_loop
                    and not p_in_loop
                    and p_const_tid is not None
                    and p_const_tid == tid
                ):
                    continue
                raise CompiledInputError(
                    f"{src}: {fn} target 0x{tid:04X} may reuse an active auto-sized CG proc "
                    f"(from {p_fn}) without establishing that the previous CG proc ended"
                )
            if isinstance(p_w, int) and p_w > 0:
                prev_w = direct_cg_widths.get(tid)
                direct_cg_widths[tid] = p_w if prev_w is None else min(prev_w, p_w)
            if isinstance(p_h, int) and p_h >= 0:
                prev_h = direct_cg_heights.get(tid)
                direct_cg_heights[tid] = p_h if prev_h is None else min(prev_h, p_h)
    direct_single_line_system: dict[int, set[str]] = {}
    direct_talk: dict[int, set[str]] = {}
    direct_talk_single_line: dict[int, set[str]] = {}
    direct_talk_single_line_widths: dict[int, int] = {}
    choice_entry_pairs: set[tuple[int, int]] = set()
    direct_box: dict[int, set[str]] = {}
    direct_helpbox: dict[int, set[str]] = {}
    direct_cg: dict[int, set[str]] = {}
    direct_cg_widths: dict[int, int] = {}
    direct_cg_auto_size: set[int] = set()
    direct_cg_heights: dict[int, int] = {}
    direct_subtitle: dict[int, set[str]] = {}

    struct_to_surface = {
        "CharacterData": "character_name_40",
        "ClassData": "class_name_64",
        "ItemData": "item_name_56",
    }

    def _record_renderer_call(
        fn: str,
        tid: int,
        src: str,
        *,
        obs_idx: int | None = None,
        arg_index: int | None = None,
        caller: str | None = None,
        viewport_px: int | None = None,
        viewport_unresolved: str | None = None,
        cg_auto_size: bool = False,
        cg_box_height: int | None = None,
        cg_context: Mapping[str, Any] | None = None,
        helpbox_item: int | None = None,
        helpbox_items: Sequence[int] | None = None,
        helpbox_item_unresolved: str | None = None,
        is_subtitle: bool = False,
        enclosing_renderer: str | None = None,
        enclosing_function: str | None = None,
        enclosing_renderers: Sequence[Sequence[Any]] | None = None,
    ) -> None:
        if not (0 <= tid < target_count):
            return
        if (
            obs_idx is not None
            and caller
            and elf.is_overridden_weak_function(obs_idx, observations[obs_idx], caller)
        ):
            return
        enc_items: list[tuple[str | None, str, int | None, Mapping[str, Any] | None]] = []
        if enclosing_renderers:
            for item_pair in enclosing_renderers:
                if len(item_pair) >= 2:
                    epx = int(item_pair[2]) if len(item_pair) >= 3 and isinstance(item_pair[2], int) else None
                    emeta = item_pair[3] if len(item_pair) >= 4 and isinstance(item_pair[3], Mapping) else None
                    enc_items.append((item_pair[0], item_pair[1], epx, emeta))
        else:
            eff_enc = enclosing_renderer or ("subtitle" if is_subtitle else None)
            if eff_enc is not None:
                enc_items.append((enclosing_function, eff_enc, None, None))
        # Resolve exact interprocedural active glyph styles ({system}, {talk}, or {system, talk})
        # at every text draw site using the caller's entry fonts and callee exit effects,
        # propagating BOTH Talk-setting AND System-restoring helpers (4930225571, 4937538235).
        if enc_items and caller:
            c_fk = _fn_key(obs_idx, caller) if obs_idx is not None else (None, caller)
            caller_entry = func_entry_styles.get(c_fk, frozenset(("system",)))
            resolved_enc_items: list[
                tuple[str | None, str, int | None, Mapping[str, Any] | None]
            ] = []
            seen_resolved_keys: set[tuple[Any, ...]] = set()
            _TEXT_STYLE_ROLES = frozenset((
                "single_line_system",
                "single_line_talk",
                "single_line_ascii_system",
                "single_line_ascii_talk",
                "multiline_system",
                "multiline_talk",
            ))

            def _role_for_style(base_role_i: str, st: str) -> str:
                if base_role_i in ("single_line_ascii_system", "single_line_ascii_talk"):
                    return "single_line_ascii_talk" if st == "talk" else "single_line_ascii_system"
                if base_role_i in ("multiline_system", "multiline_talk"):
                    return "multiline_talk" if st == "talk" else "multiline_system"
                return "single_line_talk" if st == "talk" else "single_line_system"

            for enc_fn_i, enc_role_i, enc_px_i, emeta in enc_items:
                if enc_role_i in _TEXT_STYLE_ROLES and emeta and "font_timeline" in emeta:
                    eff_styles = _eval_font_timeline(
                        obs_idx,
                        emeta["font_timeline"],
                        caller_entry,
                        callee_exit_out,
                        finalize=True,
                    )
                    if not eff_styles:
                        eff_styles = frozenset(("system",))
                    out_meta = (
                        {"dynamic_allocs": emeta["dynamic_allocs"]}
                        if emeta.get("dynamic_allocs")
                        else None
                    )
                    dyn_sig = (
                        json.dumps(emeta["dynamic_allocs"], sort_keys=True)
                        if emeta.get("dynamic_allocs")
                        else None
                    )
                    for st in sorted(eff_styles):
                        r_role = _role_for_style(enc_role_i, st)
                        r_key = (enc_fn_i, r_role, enc_px_i, dyn_sig)
                        if r_key not in seen_resolved_keys:
                            seen_resolved_keys.add(r_key)
                            resolved_enc_items.append((enc_fn_i, r_role, enc_px_i, out_meta))
                    continue
                resolved_enc_items.append((enc_fn_i, enc_role_i, enc_px_i, emeta))
                # Legacy synthetic fixture fallback (inherits_entry/pre_callees without font_timeline).
                if enc_role_i in _TEXT_STYLE_ROLES and emeta:
                    inh = bool(emeta.get("inherits_entry"))
                    pre_cs = emeta.get("pre_callees", ())
                    extra_styles: set[str] = set()
                    if inh:
                        extra_styles.update(caller_entry)
                    for pc in pre_cs:
                        c_out = callee_exit_out.get(
                            _fn_key(obs_idx, pc) if obs_idx is not None else (None, pc)
                        )
                        if c_out:
                            extra_styles.update(c_out - {"<entry>"})
                    out_meta = (
                        {"dynamic_allocs": emeta["dynamic_allocs"]}
                        if emeta.get("dynamic_allocs")
                        else None
                    )
                    for st in sorted(extra_styles):
                        r_role = _role_for_style(enc_role_i, st)
                        if r_role != enc_role_i:
                            resolved_enc_items.append((enc_fn_i, r_role, enc_px_i, out_meta))
            enc_items = resolved_enc_items
        if enc_items:
            for enc_fn_i, enc_role_i, enc_px_i, emeta in enc_items:
                if enc_role_i == "subtitle":
                    direct_subtitle.setdefault(tid, set()).add(
                        f"{enc_fn_i or 'StartSubtitleHelp'}({fn}) consumer in {src}"
                    )
                elif enc_role_i == "talk":
                    direct_talk.setdefault(tid, set()).add(
                        f"{enc_fn_i or 'StartTalkExt'}({fn}) consumer in {src}"
                    )
                elif enc_role_i in (
                    "single_line_system",
                    "single_line_talk",
                    "single_line_ascii_system",
                    "single_line_ascii_talk",
                    "multiline_system",
                    "multiline_talk",
                ):
                    enc_label = enc_fn_i or "Text_DrawString"
                    is_ascii_role = enc_role_i in (
                        "single_line_ascii_system",
                        "single_line_ascii_talk",
                    )
                    is_talk_role = enc_role_i in (
                        "single_line_talk",
                        "single_line_ascii_talk",
                        "multiline_talk",
                    )
                    is_multiline_role = enc_role_i in ("multiline_system", "multiline_talk")
                    dyn_list: list[DynamicTileAlloc] = []
                    if isinstance(emeta, Mapping):
                        for raw_d in emeta.get("dynamic_allocs", ()):
                            if isinstance(raw_d, Mapping):
                                dyn_list.append(
                                    DynamicTileAlloc(
                                        kind=str(raw_d.get("kind", "")),
                                        terms=tuple(str(t) for t in raw_d.get("terms", ())),
                                        const_px=int(raw_d.get("const_px", 0)),
                                        cursor_px=int(raw_d.get("cursor_px", 0)),
                                        extra_tiles=int(raw_d.get("extra_tiles", 0)),
                                        prior_terms=tuple(
                                            str(t) for t in raw_d.get("prior_terms", ())
                                        ),
                                        center_slack_px=int(raw_d.get("center_slack_px", 0)),
                                    )
                                )
                    is_strlen_role = any(d.kind == "strlen" for d in dyn_list)
                    if isinstance(enc_px_i, int):
                        if enc_px_i == -4000000:
                            is_strlen_role = True
                            if not any(d.kind == "strlen" for d in dyn_list):
                                dyn_list.append(DynamicTileAlloc(kind="strlen"))
                            enc_px_i = None
                        elif enc_px_i <= -3000000:
                            raise CompiledInputError(
                                f"{src}: {caller} -> {enc_label}({fn}) has unresolved Text allocation width "
                                f"for message ID 0x{tid:04X}"
                            )
                        elif enc_px_i <= -2000000:
                            raise CompiledInputError(
                                f"{src}: {caller} -> {enc_label}({fn}) has unproven Text cursor/remaining "
                                f"capacity (unresolved cursor/skip or prior draw without reset) for message ID 0x{tid:04X}"
                            )
                        elif enc_px_i < 0:
                            raise CompiledInputError(
                                f"{src}: {caller} -> {enc_label}({fn}) has out-of-range Text allocation/cursor "
                                f"(remaining_px={enc_px_i}) for message ID 0x{tid:04X}"
                            )
                    dyn_tuple = tuple(sorted(set(dyn_list)))
                    eff_px: int | None = enc_px_i if isinstance(enc_px_i, int) else None
                    if caller in _CALLER_ENCLOSING_SYSTEM_PIXEL_LIMITS:
                        c_cap = _CALLER_ENCLOSING_SYSTEM_PIXEL_LIMITS[caller]
                        eff_px = c_cap if eff_px is None else min(eff_px, c_cap)
                    row_cap: int | None = None if is_multiline_role else 1
                    if is_ascii_role:
                        ascii_style = "talk" if is_talk_role else "system"
                        reason_ascii = (
                            f"{enc_label}({fn}) single-line bytewise-ASCII "
                            f"{'Talk-font' if is_talk_role else 'system'} consumer in {src}"
                        )
                        direct_ascii_constraints.setdefault(tid, {}).setdefault(
                            (ascii_style, eff_px, is_strlen_role, dyn_tuple), set()
                        ).add(reason_ascii)
                    elif is_talk_role:
                        reason_tk = (
                            f"{enc_label}({fn}) "
                            f"{'multi-line' if is_multiline_role else 'single-line'} "
                            f"Talk-font consumer in {src}"
                        )
                        if dyn_tuple or is_strlen_role:
                            direct_text_constraints.setdefault(tid, {}).setdefault(
                                ("talk", eff_px, row_cap, is_strlen_role, dyn_tuple), set()
                            ).add(reason_tk)
                        if is_multiline_role:
                            direct_talk.setdefault(tid, set()).add(reason_tk)
                        else:
                            direct_talk_single_line.setdefault(tid, set()).add(reason_tk)
                            if eff_px is not None:
                                prev_tk = direct_talk_single_line_widths.get(tid)
                                direct_talk_single_line_widths[tid] = (
                                    eff_px if prev_tk is None else min(prev_tk, eff_px)
                                )
                    else:
                        reason_sys = f"{enc_label}({fn}) system consumer in {src}"
                        if is_strlen_role:
                            direct_system_strlen_ids.add(tid)
                        if dyn_tuple or is_strlen_role:
                            direct_text_constraints.setdefault(tid, {}).setdefault(
                                ("system", eff_px, row_cap, is_strlen_role, dyn_tuple), set()
                            ).add(reason_sys)
                        direct_system.setdefault(tid, set()).add(reason_sys)
                        if not is_multiline_role:
                            direct_single_line_system.setdefault(tid, set()).add(
                                f"{enc_label}({fn}) single-line system consumer in {src}"
                            )
                        if eff_px is not None:
                            prev_sys = direct_system_widths.get(tid)
                            direct_system_widths[tid] = (
                                eff_px if prev_sys is None else min(prev_sys, eff_px)
                            )
            return
        if arg_index is None:
            args = DIRECT_MESSAGE_CALLS.get(fn, ())
            if len(args) == 1:
                arg_index = args[0]
            else:
                raise CompiledInputError(
                    f"{src}: multi-argument consumer {fn} requires an explicit arg_index"
                )
        family = CALL_ARG_RENDERER_FAMILIES.get((fn, arg_index))
        if family == "system":
            direct_system.setdefault(tid, set()).add(f"{fn} system consumer in {src}")
            if (fn, arg_index) in SINGLE_LINE_SYSTEM_CALLS:
                direct_single_line_system.setdefault(tid, set()).add(
                    f"{fn} single-line system consumer in {src}"
                )
            sys_cap = _DIRECT_SYSTEM_PIXEL_LIMITS.get(fn)
            if sys_cap is not None:
                prev_sys = direct_system_widths.get(tid)
                direct_system_widths[tid] = (
                    sys_cap if prev_sys is None else min(prev_sys, sys_cap)
                )
            sys_lines = _DIRECT_SYSTEM_MAX_LINES.get(fn)
            if sys_lines is not None:
                prev_lines = direct_system_max_lines.get(tid)
                direct_system_max_lines[tid] = (
                    sys_lines if prev_lines is None else min(prev_lines, sys_lines)
                )
        elif family == "talk":
            direct_talk.setdefault(tid, set()).add(f"{fn} consumer in {src}")
        elif family == "box":
            direct_box.setdefault(tid, set()).add(f"{fn} consumer in {src}")
        elif family == "helpbox":
            direct_helpbox.setdefault(tid, set()).add(f"{fn} consumer in {src}")
            if helpbox_item_unresolved:
                raise CompiledInputError(
                    f"{src}: {fn} target 0x{tid:04X} has unresolved item capacity "
                    f"expression {helpbox_item_unresolved!r}"
                )
            eff_items: list[int] = (
                [int(it) for it in helpbox_items]
                if helpbox_items
                else ([helpbox_item] if isinstance(helpbox_item, int) else [])
            )
            for it in eff_items:
                if it == 0xFFFE:  # HB_EXTINFO_SAVEINFO (pretext_lines = 1 -> 2 rows)
                    rows = 2
                elif (it & 0xFF) in item_attrs_by_index:
                    rows = _helpbox_rows_for_item_attributes(item_attrs_by_index[it & 0xFF])
                else:
                    rows = 3
                prev_rows = helpbox_max_lines.get(tid)
                helpbox_max_lines[tid] = rows if prev_rows is None else min(prev_rows, rows)
        elif family == "cg":
            direct_cg.setdefault(tid, set()).add(f"{fn} consumer in {src}")
            if viewport_unresolved:
                raise CompiledInputError(
                    f"{src}: {fn} target 0x{tid:04X} has unresolved viewport width "
                    f"expression {viewport_unresolved!r}"
                )
            if isinstance(viewport_px, int) and viewport_px > 0:
                prev = direct_cg_widths.get(tid)
                direct_cg_widths[tid] = (
                    viewport_px if prev is None else min(prev, viewport_px)
                )
            if cg_auto_size:
                direct_cg_auto_size.add(tid)
            eff_cg_h = cg_box_height
            if eff_cg_h is None and fn == "EventText_StartCgTextMsg":
                eff_cg_h = 4
            if isinstance(eff_cg_h, int) and eff_cg_h >= 0:
                prev_h = direct_cg_heights.get(tid)
                direct_cg_heights[tid] = (
                    eff_cg_h if prev_h is None else min(prev_h, eff_cg_h)
                )
            if cg_context is not None and obs_idx is not None and caller:
                c_fk_cg = _fn_key(obs_idx, caller)
                prev_cg = _cg_ctx_geoms(
                    obs_idx,
                    caller,
                    cg_context,
                    fn_entry_cg_geoms.get(c_fk_cg, set()),
                )
                if prev_cg:
                    _apply_retained_cg_geoms(
                        tid,
                        src,
                        fn,
                        prev_cg,
                        cur_site_key=(obs_idx, caller, cg_context.get("site_pos")),
                        cur_in_loop=bool(cg_context.get("in_loop", False)),
                    )

    # First collect ItemData attributes by item index and finite message-ID getters by linkage.
    item_attrs_by_index: dict[int, int] = {}
    for oi_attr, obs in enumerate(observations):
        for item in obs.get("retained_fields", ()):
            if elf.is_overridden_weak_retained_field(oi_attr, item, obs):
                continue
            if item.get("struct") == "ItemData" and item.get("field") == "descTextId":
                idx = item.get("item_index")
                attrs = item.get("item_attributes")
                if isinstance(idx, int) and isinstance(attrs, int):
                    item_attrs_by_index[idx] = attrs
    unit_getters_by_idx, global_getters, global_defined_fns = _index_message_getters(
        observations, elf_program=elf
    )
    unit_defined_fns_by_idx = elf.effective_unit_defined_fns(observations)
    (
        retained_field_values,
        unit_symbol_field_values,
        global_symbol_field_values,
    ) = _index_retained_field_values(
        observations,
        global_arrays=global_arrays,
        global_const_writes=global_const_writes,
        elf_program=elf,
    )

    # Index ALL resolved GetStringFromIndex targets per defining function (literal direct_calls,
    # array/scalar/field refs, and getter calls) before propagating helper cache-overwrite
    # constraints (4930225521, 4934112147).
    _fn_gsi_targets: dict[tuple[int | None, str], set[tuple[int, str]]] = {}

    def _record_gsi_target(
        oi: int, obs_cur: Mapping[str, Any], caller_nm: str | None, tid: int, dsrc: str
    ) -> None:
        if not caller_nm or not (0 <= tid < target_count):
            return
        if elf.is_overridden_weak_function(oi, obs_cur, caller_nm):
            return
        _fn_gsi_targets.setdefault(_fn_key(oi, caller_nm), set()).add((tid, dsrc))

    def _record_retained_field(
        sname: str,
        fname: str,
        val: int,
        src: str,
        *,
        item_attributes: int | None = None,
    ) -> None:
        if not (0 <= val < target_count):
            return
        if fname == "nameTextId" and sname in struct_to_surface:
            surface_targets[struct_to_surface[sname]].add(val)
        elif fname in ("descTextId", "useDescTextId") and sname in struct_to_surface and (
            val != 0 or (sname in ("ItemData", "ClassData") and fname == "descTextId")
        ):
            description_targets.add(val)
            if sname == "ItemData" and fname == "descTextId":
                rows = _helpbox_rows_for_item_attributes(item_attributes)
                prev_rows = helpbox_max_lines.get(val)
                helpbox_max_lines[val] = rows if prev_rows is None else min(prev_rows, rows)
        elif (sname, fname) in ENDING_TITLE_STRUCT_FIELDS:
            ending_title_targets.add(val)
            ending_targets.add(val)
        elif (sname, fname) in ENDING_BODY_STRUCT_FIELDS:
            ending_body_targets.add(val)
            ending_targets.add(val)
        elif (sname, fname) in HELPBOX_STRUCT_FIELDS and (
            val != 0 or (sname in ("HelpBoxInfo", "HelpBoxProc") and fname == "mid")
        ):
            direct_helpbox.setdefault(val, set()).add(
                f"{sname}.{fname} help-box consumer in {src}"
            )
        elif (sname, fname) in SYSTEM_STRUCT_FIELDS and val != 0:
            direct_system.setdefault(val, set()).add(
                f"{sname}.{fname} system consumer in {src}"
            )
            direct_single_line_system.setdefault(val, set()).add(
                f"{sname}.{fname} single-line system consumer in {src}"
            )
            if (sname, fname) in SYSTEM_STRUCT_FIELD_WIDTHS:
                w_px = SYSTEM_STRUCT_FIELD_WIDTHS[(sname, fname)]
                prev_w = direct_system_widths.get(val)
                direct_system_widths[val] = w_px if prev_w is None else min(prev_w, w_px)
        elif (sname, fname) in TALK_SINGLE_LINE_STRUCT_FIELDS:
            direct_talk_single_line.setdefault(val, set()).add(
                f"{sname}.{fname} Talk-font label consumer in {src}"
            )

    # Pair consecutive ChoiceEntryInfo[2] entries (src/scene.c:StartTalkChoice) across
    # ELF static/global tables, automatic initializers, field assignments, and table-backed
    # field refs, keyed by (scope_owner, symbol, group_key) so nested choice arrays and
    # distinct automatic/static variables never collide (4929330461, 4937538344).
    choice_by_sym: dict[tuple[int | None, str, tuple[str, Any]], dict[int | str, set[int]]] = {}

    def _record_choice_entry(
        obs_i: int,
        sym_name: str,
        owner_binding: Any,
        aidx: Any,
        apath: Any,
        abase: Any,
        val: int,
    ) -> None:
        if not (isinstance(aidx, int) or aidx == "*") or not (0 <= val < target_count):
            return
        scope_k = (
            obs_i
            if (owner_binding == "local" or sym_name.startswith("<local:"))
            else None
        )
        if isinstance(apath, str):
            grp_k: tuple[str, Any] = ("path", apath)
        else:
            grp_k = ("off", abase if isinstance(abase, int) else None)
        choice_by_sym.setdefault((scope_k, sym_name, grp_k), {}).setdefault(aidx, set()).add(val)

    for obs_idx, obs in enumerate(observations):
        src = obs["selected_source"]
        unit_arrays = obs.get("integer_arrays", {})
        local_arrays = obs.get("local_integer_arrays", {})
        for item in obs.get("retained_fields", ()):
            if elf.is_overridden_weak_retained_field(obs_idx, item, obs):
                continue
            if _entry_owner_binding(item, "symbol") == "external":
                item_base = _base_elf_symbol(str(item.get("symbol", "")))
                if item_base in elf.elf_sym_ambiguous:
                    raise CompiledInputError(f"{src}: {elf.elf_sym_ambiguous[item_base]}")
            _record_retained_field(
                item.get("struct", ""),
                item.get("field", "").split("[", 1)[0],
                item["value"],
                src,
                item_attributes=item.get("item_attributes"),
            )

        # Also propagate renderer/width limits to finite-table field assignments
        # (e.g. `character->nameTextId = ids[i]`, `item->descTextId = ids[i]`, 4925575367).
        for fref in obs.get("field_table_refs", ()):
            if fref.get("unresolved_expr"):
                continue
            f_caller = fref.get("caller")
            if f_caller and elf.is_overridden_weak_function(obs_idx, obs, f_caller):
                continue
            sym = fref["symbol"]
            local_key = fref.get("local_key")
            delta = int(fref.get("offset_delta", 0))
            guarded = set(fref.get("guarded_sentinels", ()))
            base_casts = fref.get("base_casts", ())
            outer_casts = fref.get("casts", ())
            if fref.get("is_scalar_global"):
                f_values = elf.resolve_scalar_global_values(obs, sym)
                if f_values is None:
                    continue
            elif local_key is not None and local_key in local_arrays:
                f_values = local_arrays[local_key]
            elif elf.is_unit_local_array(obs, sym) and sym in unit_arrays:
                gkey = f"<global>::{sym}"
                extra = local_arrays.get(gkey, ())
                f_values = list(unit_arrays[sym]) + [v for v in extra if v not in unit_arrays[sym]]
            elif sym in ambiguous_global_arrays:
                raise CompiledInputError(f"{src}: {ambiguous_global_arrays[sym]}")
            elif sym in global_arrays:
                base_vals = global_arrays[sym][1]
                f_values = list(base_vals) + [v for v in global_const_writes.get(sym, ()) if v not in base_vals]
            elif f"<global>::{sym}" in local_arrays:
                f_values = [0] + [v for v in local_arrays[f"<global>::{sym}"] if v != 0]
            else:
                continue
            f_sname = fref.get("struct", "")
            f_fname = fref.get("field", "").split("[", 1)[0]
            for raw_val in f_values:
                if raw_val in guarded:
                    continue
                eff_val = _apply_c_int_casts(
                    _apply_c_int_casts(raw_val, base_casts) + delta, outer_casts
                )
                _record_retained_field(f_sname, f_fname, eff_val, src)
                if f_sname == "ChoiceEntryInfo" and f_fname == "msgid":
                    _record_choice_entry(
                        obs_idx,
                        str(fref.get("field_symbol", "")),
                        fref.get("owner_binding"),
                        fref.get("array_index"),
                        fref.get("array_path"),
                        fref.get("array_base_offset"),
                        eff_val,
                    )

        for item in obs.get("retained_fields", ()):
            if elf.is_overridden_weak_retained_field(obs_idx, item, obs):
                continue
            if item.get("struct") == "ChoiceEntryInfo" and item.get("field") == "msgid":
                _record_choice_entry(
                    obs_idx,
                    str(item.get("symbol", "")),
                    item.get("owner_binding"),
                    item.get("array_index"),
                    item.get("array_path"),
                    item.get("array_base_offset"),
                    item["value"],
                )

        for call in obs.get("direct_calls", ()):
            c_caller = call.get("caller")
            if c_caller and elf.is_overridden_weak_function(obs_idx, obs, c_caller):
                continue
            if call["function"] == "GetStringFromIndex":
                _record_gsi_target(obs_idx, obs, c_caller, int(call["value"]), src)
            _record_renderer_call(
                call["function"],
                call["value"],
                src,
                obs_idx=obs_idx,
                arg_index=call.get("arg_index"),
                caller=c_caller,
                viewport_px=call.get("viewport_px"),
                viewport_unresolved=call.get("viewport_unresolved"),
                cg_auto_size=bool(call.get("cg_auto_size", False)),
                cg_box_height=call.get("cg_box_height"),
                cg_context=call.get("cg_context"),
                helpbox_item=call.get("helpbox_item"),
                helpbox_items=call.get("helpbox_items"),
                helpbox_item_unresolved=call.get("helpbox_item_unresolved"),
                is_subtitle=bool(call.get("is_subtitle", False)),
                enclosing_renderer=call.get("enclosing_renderer"),
                enclosing_function=call.get("enclosing_function"),
                enclosing_renderers=call.get("enclosing_renderers"),
            )

        for ref in obs.get("array_call_refs", ()):
            if ref.get("unresolved_expr"):
                continue
            fn = ref["function"]
            sym = ref["symbol"]
            caller = ref.get("caller")
            if caller and elf.is_overridden_weak_function(obs_idx, obs, caller):
                continue
            delta = int(ref.get("offset_delta", 0))
            guarded = set(ref.get("guarded_sentinels", ()))
            base_casts = ref.get("base_casts", ())
            outer_casts = ref.get("casts", ())
            if "local_key" in ref:
                local_key = ref["local_key"]
            else:
                local_key = f"{caller}::{sym}" if caller else None
            if ref.get("is_scalar_global"):
                values = elf.resolve_scalar_global_values(obs, sym)
            elif local_key is not None and local_key in local_arrays:
                values = local_arrays[local_key]
            elif elf.is_unit_local_array(obs, sym) and sym in unit_arrays:
                gkey = f"<global>::{sym}"
                extra = local_arrays.get(gkey, ())
                values = list(unit_arrays[sym]) + [v for v in extra if v not in unit_arrays[sym]]
            elif sym in ambiguous_global_arrays:
                raise CompiledInputError(
                    f"{src}: {ambiguous_global_arrays[sym]} (passed to {fn})"
                )
            elif sym in global_arrays:
                base_vals = global_arrays[sym][1]
                values = list(base_vals) + [v for v in global_const_writes.get(sym, ()) if v not in base_vals]
            elif sym.startswith("<retained_field:") and sym.endswith(">") and not ref.get("provenance_only"):
                rf_vals_r = elf.resolve_retained_field_values(
                    observations, obs_idx, obs, ref, fail_on_unresolved_mutation=False
                )
                values = rf_vals_r if rf_vals_r else None
            elif f"<global>::{sym}" in local_arrays:
                values = [0] + [v for v in local_arrays[f"<global>::{sym}"] if v != 0]
            else:
                values = None
            if values is None:
                continue
            if ref.get("is_shop"):
                _, offset_table_name = WRAPPER_OFFSET_CALLS[fn]
                offsets = _resolve_renderer_shop_offsets(obs, offset_table_name, fn)
                for raw_base in values:
                    if raw_base in guarded:
                        continue
                    cast_base = _apply_c_int_casts(
                        _apply_c_int_casts(raw_base, base_casts) + delta, outer_casts
                    )
                    for offset in offsets:
                        tid = cast_base + offset
                        if 0 <= tid < target_count:
                            direct_talk.setdefault(tid, set()).add(f"shop talk consumer in {src}")
            else:
                for raw_val in values:
                    if raw_val in guarded:
                        continue
                    eff_val = _apply_c_int_casts(
                        _apply_c_int_casts(raw_val, base_casts) + delta, outer_casts
                    )
                    if fn == "GetStringFromIndex":
                        _record_gsi_target(obs_idx, obs, caller, eff_val, src)
                    _record_renderer_call(
                        fn,
                        eff_val,
                        src,
                        obs_idx=obs_idx,
                        arg_index=ref.get("arg_index"),
                        caller=caller,
                        viewport_px=ref.get("viewport_px"),
                        viewport_unresolved=ref.get("viewport_unresolved"),
                        cg_auto_size=bool(ref.get("cg_auto_size", False)),
                        cg_box_height=ref.get("cg_box_height"),
                        cg_context=ref.get("cg_context"),
                        helpbox_item=ref.get("helpbox_item"),
                        helpbox_items=ref.get("helpbox_items"),
                        helpbox_item_unresolved=ref.get("helpbox_item_unresolved"),
                        is_subtitle=bool(ref.get("is_subtitle", False)),
                        enclosing_renderer=ref.get("enclosing_renderer"),
                        enclosing_function=ref.get("enclosing_function"),
                        enclosing_renderers=ref.get("enclosing_renderers"),
                    )

        for gref in obs.get("getter_call_refs", ()):
            callee = gref["callee"]
            fn = gref["function"]
            caller = gref.get("caller")
            if caller and elf.is_overridden_weak_function(obs_idx, obs, caller):
                continue
            resolved = _resolve_getter_call_values(
                obs_idx,
                gref,
                unit_getters_by_idx=unit_getters_by_idx,
                global_getters=global_getters,
                global_arrays=global_arrays,
                global_const_writes=global_const_writes,
                global_nonconst_writes=global_nonconst_writes,
                global_incbin_arrays_map=global_incbin_arrays_map,
                global_relocated_arrays_map=global_relocated_arrays_map,
                retained_field_values=retained_field_values,
                unit_symbol_field_values=unit_symbol_field_values,
                global_symbol_field_values=global_symbol_field_values,
                unit_defined_fns_by_idx=unit_defined_fns_by_idx,
                global_defined_fns=global_defined_fns,
                ambiguous_global_arrays=ambiguous_global_arrays,
                ambiguous_global_functions=elf.ambiguous_global_functions,
            )
            if resolved is None:
                continue
            g_src, resolved_vals = resolved
            if gref.get("is_shop"):
                _, offset_table_name = WRAPPER_OFFSET_CALLS[fn]
                offsets = _resolve_renderer_shop_offsets(obs, offset_table_name, fn)
                for base_v in resolved_vals:
                    for offset in offsets:
                        tid = base_v + offset
                        if 0 <= tid < target_count:
                            direct_talk.setdefault(tid, set()).add(
                                f"shop talk getter {callee} consumer in {src}"
                            )
            else:
                for eff_v in resolved_vals:
                    if eff_v < 0:
                        continue
                    g_reason_src = f"{src} via {callee} ({g_src})"
                    if fn == "GetStringFromIndex":
                        _record_gsi_target(obs_idx, obs, caller, eff_v, g_reason_src)
                    _record_renderer_call(
                        fn,
                        eff_v,
                        g_reason_src,
                        obs_idx=obs_idx,
                        arg_index=gref.get("arg_index"),
                        caller=caller,
                        viewport_px=gref.get("viewport_px"),
                        viewport_unresolved=gref.get("viewport_unresolved"),
                        cg_auto_size=bool(gref.get("cg_auto_size", False)),
                        cg_box_height=gref.get("cg_box_height"),
                        cg_context=gref.get("cg_context"),
                        helpbox_item=gref.get("helpbox_item"),
                        helpbox_items=gref.get("helpbox_items"),
                        helpbox_item_unresolved=gref.get("helpbox_item_unresolved"),
                        is_subtitle=bool(gref.get("is_subtitle", False)),
                        enclosing_renderer=gref.get("enclosing_renderer"),
                        enclosing_function=gref.get("enclosing_function"),
                        enclosing_renderers=gref.get("enclosing_renderers"),
                    )

        for call in obs.get("shop_calls", ()):
            s_caller = call.get("caller")
            if s_caller and elf.is_overridden_weak_function(obs_idx, obs, s_caller):
                continue
            base = call["base_value"]
            _, offset_table_name = WRAPPER_OFFSET_CALLS[call["function"]]
            offsets = _resolve_renderer_shop_offsets(obs, offset_table_name, call["function"])
            for offset in offsets:
                tid = base + offset
                if 0 <= tid < target_count:
                    direct_talk.setdefault(tid, set()).add(f"shop talk consumer in {src}")

        if "subtitle_help_calls" in obs:
            for sc in obs["subtitle_help_calls"]:
                sc_caller = sc.get("caller")
                if sc_caller and elf.is_overridden_weak_function(obs_idx, obs, sc_caller):
                    continue
                tid = sc["value"]
                if 0 <= tid < target_count:
                    direct_subtitle.setdefault(tid, set()).add(
                        f"StartSubtitleHelp consumer in {src}"
                    )
        else:
            for tid in obs.get("subtitle_help_targets", ()):
                if 0 <= tid < target_count:
                    direct_subtitle.setdefault(tid, set()).add(
                        f"StartSubtitleHelp consumer in {src}"
                    )

    # Finalize ChoiceEntryInfo[2] pairs across all observations, merging wildcard outer
    # subscripts (`grid[*][0]`) into matching concrete paths on the same owner symbol.
    _wild_choice_paths = [
        (k, idx_map)
        for k, idx_map in choice_by_sym.items()
        if k[2][0] == "path" and "[*]" in str(k[2][1])
    ]
    if _wild_choice_paths:
        for (w_scope, w_sym, (_, w_pat)), w_map in _wild_choice_paths:
            w_re = re.compile(
                "^" + re.escape(str(w_pat)).replace(re.escape("[*]"), r"\[\d+\]") + "$"
            )
            for (c_scope, c_sym, (c_kind, c_val)), c_map in choice_by_sym.items():
                if c_scope == w_scope and c_sym == w_sym and c_kind == "path" and "[*]" not in str(c_val):
                    if w_re.fullmatch(str(c_val)):
                        for wi, wvals in w_map.items():
                            c_map.setdefault(wi, set()).update(wvals)
    for idx_map in choice_by_sym.values():
        wild_vals = idx_map.get("*", set())
        int_indices = sorted(k for k in idx_map if isinstance(k, int))
        seen_even_bases: set[int] = set()
        for k in int_indices:
            seen_even_bases.add(k - (k % 2))
        for even_i in sorted(seen_even_bases):
            left_vals = idx_map.get(even_i, set()) | wild_vals
            right_vals = idx_map.get(even_i + 1, set()) | wild_vals
            if left_vals and right_vals:
                for v0 in left_vals:
                    for v1 in right_vals:
                        choice_entry_pairs.add((v0, v1))
        if not seen_even_bases and wild_vals:
            for v0 in wild_vals:
                for v1 in wild_vals:
                    choice_entry_pairs.add((v0, v1))

    # Compiler-observed event popups (NOTIFY -> NewPopup_VerySimple, BROWNBOXTEXT -> StartBrownTextBoxCore)
    # render in single-line System font and must retain System requirements alongside any Talk uses.
    redecoded_map = cross_unit_event_results or {}
    suppressed = suppressed_cross_unit_helpers or set()
    for obs_idx, obs in enumerate(observations):
        src = obs["selected_source"]
        redecoded_syms = {sym for (oi, sym) in redecoded_map if oi == obs_idx}
        suppressed_syms = {sym for (oi, sym) in suppressed if oi == obs_idx}
        overridden_syms = {sym for (oi, sym) in eff_overridden_weak_events if oi == obs_idx}
        skip = redecoded_syms | suppressed_syms | overridden_syms
        eff_ev_msgs = [
            ev for ev in obs.get("event_messages", ())
            if ev.get("symbol") not in skip
        ]
        for sym in sorted(redecoded_syms - suppressed_syms):
            eff_ev_msgs.extend(redecoded_map[(obs_idx, sym)][0])
        for ev in eff_ev_msgs:
            if ev.get("dynamic") or ev.get("kind") not in ("NOTIFY", "BROWNBOXTEXT"):
                continue
            tid = ev.get("target_id")
            if isinstance(tid, int) and 0 <= tid < target_count:
                ev_sym = ev.get("symbol", "")
                ev_kind = ev["kind"]
                direct_system.setdefault(tid, set()).add(
                    f"event {ev_sym} {ev_kind} system consumer in {src}"
                )
                direct_single_line_system.setdefault(tid, set()).add(
                    f"event {ev_sym} {ev_kind} single-line system consumer in {src}"
                )
        # Apply any retained CG proc geometry to event-script mode-2 CG continuations as well.
        if global_escaped_cg_geoms and any(
            p_auto
            or p_unres
            or (isinstance(p_w, int) and p_w < 160)
            or (isinstance(p_h, int) and p_h < 4)
            for p_w, p_h, p_auto, p_unres, *_ in global_escaped_cg_geoms
        ):
            eff_ev_conts_r = [
                ec for ec in obs.get("event_continuations", ())
                if ec.get("symbol") not in skip
            ]
            for sym in sorted(redecoded_syms - suppressed_syms):
                eff_ev_conts_r.extend(redecoded_map[(obs_idx, sym)][2])
            for ec in eff_ev_conts_r:
                if int(ec.get("text_mode", 0)) != int(EventTextMode.CG):
                    continue
                ec_tid = ec.get("target_id")
                if isinstance(ec_tid, int) and 0 <= ec_tid < target_count:
                    direct_cg.setdefault(ec_tid, set()).add(
                        f"event {ec.get('symbol', '')} CG consumer in {src}"
                    )
                    prev_h_ec = direct_cg_heights.get(ec_tid)
                    direct_cg_heights[ec_tid] = (
                        4 if prev_h_ec is None else min(prev_h_ec, 4)
                    )
                    _apply_retained_cg_geoms(
                        ec_tid,
                        src,
                        "EventText_StartCgTextMsg",
                        global_escaped_cg_geoms,
                    )

    for call_src, tid, ev_sym, ev_kind, tmode in _resolve_slot_c_text_bindings(
        observations,
        cross_unit_event_results,
        suppressed_cross_unit_helpers,
        elf_program=elf,
        overridden_weak_events=eff_overridden_weak_events,
    ):
        if not (0 <= tid < target_count):
            continue
        reason = f"SetEventSlotC -> event {ev_sym} {ev_kind} consumer in {call_src}"
        if ev_kind in ("NOTIFY", "BROWNBOXTEXT"):
            direct_system.setdefault(tid, set()).add(reason)
            direct_single_line_system.setdefault(tid, set()).add(reason)
        elif tmode >= 3:
            direct_box.setdefault(tid, set()).add(reason)
        elif tmode == int(EventTextMode.CG):
            direct_cg.setdefault(tid, set()).add(reason)
            prev_h = direct_cg_heights.get(tid)
            direct_cg_heights[tid] = 4 if prev_h is None else min(prev_h, 4)
            if global_escaped_cg_geoms:
                _apply_retained_cg_geoms(
                    tid,
                    call_src,
                    "EventText_StartCgTextMsg",
                    global_escaped_cg_geoms,
                )
        else:
            direct_talk.setdefault(tid, set()).add(reason)

    # Propagate fixed-size/enclosing renderer constraints across transitive helper calls that
    # overwrite the shared GetStringFromIndex decode cache before drawing (4930225521, 4934112147).
    _fn_callees_graph: dict[tuple[int | None, str], set[tuple[int | None, str]]] = {}
    for oi, obs in enumerate(observations):
        for c_fn, c_list in obs.get("function_calls", {}).items():
            if elf.is_overridden_weak_function(oi, obs, c_fn):
                continue
            cfk = _fn_key(oi, c_fn)
            b = _fn_callees_graph.setdefault(cfk, set())
            for callee_nm in c_list:
                b.add(_fn_key(oi, callee_nm))
    for oi, obs in enumerate(observations):
        osrc = obs["selected_source"]
        for ov in obs.get("cache_overwrite_helper_calls", ()):
            if ov.get("caller") and elf.is_overridden_weak_function(oi, obs, ov["caller"]):
                continue
            start_k = _fn_key(oi, ov["callee"])
            seen_ov: set[tuple[int | None, str]] = set()
            stack_ov = [start_k]
            while stack_ov:
                cur_k = stack_ov.pop()
                if cur_k in seen_ov:
                    continue
                seen_ov.add(cur_k)
                if cur_k[0] is None and cur_k[1] in elf.ambiguous_global_functions:
                    raise CompiledInputError(
                        f"{osrc}: {elf.ambiguous_global_functions[cur_k[1]]} "
                        f"(reached via cache-overwriting helper {ov['callee']})"
                    )
                for tid_ov, dsrc_ov in _fn_gsi_targets.get(cur_k, ()):
                    _record_renderer_call(
                        "GetStringFromIndex",
                        tid_ov,
                        f"{osrc} via {ov['callee']} ({dsrc_ov})",
                        obs_idx=oi,
                        caller=ov.get("caller"),
                        enclosing_renderers=ov.get("enclosing_renderers"),
                    )
                for nxt_k in _fn_callees_graph.get(cur_k, ()):
                    if nxt_k not in seen_ov:
                        stack_ov.append(nxt_k)

    surface_allocations: dict[str, int] = {}
    for oi, obs in enumerate(observations):
        osrc = obs["selected_source"]
        for surface, info in obs.get("fixed_width_surface_allocations", {}).items():
            alloc_fn = info.get("function", "")
            if alloc_fn and elf.is_overridden_weak_function(oi, obs, alloc_fn):
                continue
            allocs = info.get("allocations", ())
            if not allocs:
                raise CompiledInputError(
                    f"{osrc}: {alloc_fn} defines fixed-width surface {surface} "
                    "without an observable InitText/InitTextDb allocation"
                )
            resolved_pxs: list[int] = []
            for a_val in allocs:
                if not isinstance(a_val, int) or a_val <= 0:
                    raise CompiledInputError(
                        f"{osrc}: {alloc_fn} has unresolved or out-of-range allocation "
                        f"for fixed-width surface {surface}: {a_val!r}"
                    )
                resolved_pxs.append(a_val)
            min_px = min(resolved_pxs)
            prev_px = surface_allocations.get(surface)
            surface_allocations[surface] = min_px if prev_px is None else min(prev_px, min_px)
    for oi, obs in enumerate(observations):
        osrc = obs["selected_source"]
        for rinfo in obs.get("fixed_width_surface_resolvers", ()):
            rcaller = rinfo.get("caller", "")
            if rcaller and elf.is_overridden_weak_function(oi, obs, rcaller):
                continue
            rsurface = rinfo["surface"]
            rapi = rinfo["api"]
            rmax = rinfo.get("max_pixels")
            if not isinstance(rmax, int) or rmax <= 0:
                raise CompiledInputError(
                    f"{osrc}: {rcaller} calls {rapi} with unresolved or invalid maxPixels"
                )
            alloc_px = surface_allocations.get(rsurface)
            if alloc_px is not None and rmax > alloc_px:
                raise CompiledInputError(
                    f"{osrc}: {rcaller} calls {rapi}(..., {rmax}) exceeding compiled "
                    f"{rsurface} allocation ({alloc_px}px)"
                )

    return {
        "surface_targets": {k: frozenset(v) for k, v in surface_targets.items()},
        "surface_allocations": surface_allocations,
        "description_targets": frozenset(description_targets),
        "ending_targets": frozenset(ending_targets),
        "ending_title_targets": frozenset(ending_title_targets),
        "ending_body_targets": frozenset(ending_body_targets),
        "helpbox_max_lines": dict(sorted(helpbox_max_lines.items())),
        "direct_system": {k: tuple(sorted(v)) for k, v in sorted(direct_system.items())},
        "direct_system_widths": dict(sorted(direct_system_widths.items())),
        "direct_system_strlen_ids": tuple(sorted(direct_system_strlen_ids)),
        "direct_ascii_constraints": {
            tid: tuple(
                RendererConstraint(
                    style=style,
                    max_pixels=max_px,
                    max_lines=1,
                    strlen_sized=is_strlen,
                    bytewise_ascii=True,
                    dynamic_allocs=dyn_allocs,
                    sources=tuple(sorted(reasons)),
                )
                for (style, max_px, is_strlen, dyn_allocs), reasons in sorted(
                    cmap.items(),
                    key=lambda kv: (
                        kv[0][0],
                        -1 if kv[0][1] is None else kv[0][1],
                        kv[0][2],
                        kv[0][3],
                    ),
                )
            )
            for tid, cmap in sorted(direct_ascii_constraints.items())
        },
        "direct_text_constraints": {
            tid: tuple(
                RendererConstraint(
                    style=style,
                    max_pixels=max_px,
                    max_lines=row_cap,
                    strlen_sized=is_strlen,
                    bytewise_ascii=False,
                    dynamic_allocs=dyn_allocs,
                    sources=tuple(sorted(reasons)),
                )
                for (style, max_px, row_cap, is_strlen, dyn_allocs), reasons in sorted(
                    cmap.items(),
                    key=lambda kv: (
                        kv[0][0],
                        -1 if kv[0][1] is None else kv[0][1],
                        -1 if kv[0][2] is None else kv[0][2],
                        kv[0][3],
                        kv[0][4],
                    ),
                )
            )
            for tid, cmap in sorted(direct_text_constraints.items())
        },
        "direct_system_max_lines": dict(sorted(direct_system_max_lines.items())),
        "direct_single_line_system": {
            k: tuple(sorted(v)) for k, v in sorted(direct_single_line_system.items())
        },
        "direct_talk": {k: tuple(sorted(v)) for k, v in sorted(direct_talk.items())},
        "direct_talk_single_line": {
            k: tuple(sorted(v)) for k, v in sorted(direct_talk_single_line.items())
        },
        "direct_talk_single_line_widths": dict(sorted(direct_talk_single_line_widths.items())),
        "choice_entry_pairs": tuple(sorted(choice_entry_pairs)),
        "direct_box": {k: tuple(sorted(v)) for k, v in sorted(direct_box.items())},
        "direct_helpbox": {k: tuple(sorted(v)) for k, v in sorted(direct_helpbox.items())},
        "direct_cg": {k: tuple(sorted(v)) for k, v in sorted(direct_cg.items())},
        "direct_cg_widths": dict(sorted(direct_cg_widths.items())),
        "direct_cg_auto_size": frozenset(direct_cg_auto_size),
        "direct_cg_heights": dict(sorted(direct_cg_heights.items())),
        "direct_subtitle": {k: tuple(sorted(v)) for k, v in sorted(direct_subtitle.items())},
    }


_SAFE_NON_QUEUE_RUNTIME_SYMBOLS: frozenset[str] = _SAFE_NON_SLOT_C_RUNTIME_SYMBOLS
_SAFE_NON_SLOT_C_PURE_RUNTIME_SYMBOLS: frozenset[str] = (
    _SAFE_NON_SLOT_C_RUNTIME_SYMBOLS - frozenset(("SetEventSlotC",))
)


def _build_asmc_safe_checker(
    observations: Sequence[Mapping[str, Any]],
    *,
    mutating_field: str,
):
    """Return (consumer_obs_idx, fn_name) -> True iff fn_name is proven free of `mutating_field`."""
    safe_runtime_callees = (
        _SAFE_NON_QUEUE_RUNTIME_SYMBOLS
        if mutating_field == "queue_mutating_functions"
        else _SAFE_NON_SLOT_C_PURE_RUNTIME_SYMBOLS
    )
    unit_local_fns: dict[int, set[str]] = {}
    unit_global_fns: dict[int, set[str]] = {}
    global_fn_units: dict[str, list[int]] = {}
    unit_mutators: dict[int, set[str]] = {}
    for oi, obs in enumerate(observations):
        l_fns = set(obs.get("local_defined_functions", ()))
        g_fns = set(obs.get("global_defined_functions", ()))
        unit_local_fns[oi] = l_fns
        unit_global_fns[oi] = g_fns
        for fn in g_fns:
            global_fn_units.setdefault(fn, []).append(oi)
        unit_mutators[oi] = set(obs.get(mutating_field, ()))
    cache: dict[tuple[int, str], bool] = {}

    def _is_safe(consumer_oi: int, fn_name: str | None) -> bool:
        if not fn_name:
            return False
        key = (consumer_oi, fn_name)
        cached = cache.get(key)
        if cached is not None:
            return cached
        if fn_name in unit_local_fns[consumer_oi] or fn_name in unit_global_fns[consumer_oi]:
            starts = [(consumer_oi, fn_name)]
        elif fn_name in global_fn_units:
            starts = [(oi, fn_name) for oi in global_fn_units[fn_name]]
        else:
            cache[key] = False
            return False
        visited: set[tuple[int, str]] = set()
        stack = list(starts)
        while stack:
            cur_oi, cur_fn = stack.pop()
            if (cur_oi, cur_fn) in visited:
                continue
            visited.add((cur_oi, cur_fn))
            if cur_fn in unit_mutators[cur_oi]:
                cache[key] = False
                return False
            for callee in observations[cur_oi].get("function_calls", {}).get(cur_fn, ()):
                if callee in safe_runtime_callees:
                    # Proven BIOS/assembly/libc primitive (e.g. CpuSet/memcpy); any
                    # caller passing gEventSlotQueue/gEventSlots is already flagged in cur_fn.
                    continue
                if callee in unit_local_fns[cur_oi] or callee in unit_global_fns[cur_oi]:
                    if (cur_oi, callee) not in visited:
                        stack.append((cur_oi, callee))
                elif callee in global_fn_units:
                    for g_oi in global_fn_units[callee]:
                        if (g_oi, callee) not in visited:
                            stack.append((g_oi, callee))
                else:
                    # Unknown/uncompiled callee cannot be proven non-mutating.
                    cache[key] = False
                    return False
        cache[key] = True
        return True

    return _is_safe


def validate_compiled_references(
    context_path: Path,
    *,
    target_count: int,
    valid_portrait_ids: frozenset[int] | None = None,
    observations_dir: Path | None = None,
    generated_catalog_dir: Path | None = None,
    return_renderer_observations: bool = False,
):
    """Validate all compiler-selected message/portrait/event references."""
    _context, observations = collect_compiled_observations(
        context_path,
        observations_dir=observations_dir,
        generated_catalog_dir=generated_catalog_dir,
    )

    # Resolve program-wide external ELF symbol ownership using strong (STB_GLOBAL) >
    # weak (STB_WEAK) precedence so cross-unit joins are strictly order-independent
    # and reject ambiguous ownership across array, scalar, function, and event joins (4932541839, 4934112071).
    elf_program = _resolve_program_elf_symbols(observations)
    elf_sym_winner = elf_program.elf_sym_winner
    elf_sym_ambiguous = elf_program.elf_sym_ambiguous
    global_arrays = elf_program.global_arrays
    ambiguous_global_arrays = elf_program.ambiguous_global_arrays
    global_scalars = elf_program.global_scalars
    ambiguous_global_scalars = elf_program.ambiguous_global_scalars
    global_array_elem_specs = elf_program.global_array_elem_specs
    global_array_buffer_specs = elf_program.global_array_buffer_specs
    global_incbin_arrays_map = elf_program.global_incbin_arrays_map
    global_relocated_arrays_map = elf_program.global_relocated_arrays_map
    global_const_writes = elf_program.global_const_writes
    global_nonconst_writes = elf_program.global_nonconst_writes
    global_scalar_const_writes = elf_program.global_scalar_const_writes
    global_scalar_nonconst_writes = elf_program.global_scalar_nonconst_writes
    ambiguous_global_functions = elf_program.ambiguous_global_functions

    def _require_active(value: int, source: str, desc: str) -> None:
        if not (0 <= value < target_count):
            raise CompiledInputError(
                f"{source}: native {desc} ({value} / 0x{value & 0xFFFF:04X}) is outside "
                f"the active message set of {target_count} targets"
            )

    _is_unit_local_array = elf_program.is_unit_local_array
    _is_unit_local_scalar = elf_program.is_unit_local_scalar
    _resolve_scalar_global_values = elf_program.resolve_scalar_global_values
    _is_overridden_weak_retained_field = elf_program.is_overridden_weak_retained_field
    _is_overridden_weak_function = elf_program.is_overridden_weak_function

    def _resolve_retained_field_values(
        ref_obs_idx: int,
        ref_obs: Mapping[str, Any],
        ref: Mapping[str, Any],
        *,
        fail_on_unresolved_mutation: bool,
    ) -> list[int]:
        return elf_program.resolve_retained_field_values(
            observations,
            ref_obs_idx,
            ref_obs,
            ref,
            fail_on_unresolved_mutation=fail_on_unresolved_mutation,
        )

    direct_count = 0
    shop_count = 0
    table_count = 0
    field_count = 0
    event_msg_count = 0
    event_portrait_count = 0
    cont_by_target: dict[int, list[EventContinuationModel]] = {}

    def _resolve_shop_offsets(
        obs: Mapping[str, Any], offset_table_name: str, fn_name: str, src: str
    ) -> list[int]:
        return elf_program.resolve_shop_offsets(obs, offset_table_name, fn_name, src)

    # Build unit-scoped EventScr IR maps and ELF-resolved external-only global index so
    # private static scripts never collide across units, strong scripts beat weak scripts
    # independent of observation order, and ambiguous event script ownership fails closed.
    unit_ir_maps: dict[int, Mapping[str, Mapping[str, Any]]] = {}
    unit_global_event_names: dict[int, set[str]] = {}
    unit_local_non_call_refs: dict[int, set[str]] = {}
    global_event_ir: dict[str, tuple[int, Mapping[str, Any]]] = {}
    overridden_weak_events: set[tuple[int, str]] = set()
    program_external_non_call_refs: set[str] = set()
    for obs_idx, obs in enumerate(observations):
        ev_ir_map = obs.get("event_script_ir", {})
        unit_ir_maps[obs_idx] = ev_ir_map
        unit_local_non_call_refs[obs_idx] = set(obs.get("local_non_call_referenced_events", ()))
        program_external_non_call_refs.update(
            obs.get("external_non_call_referenced_events", ())
        )
        # Backward compatibility for synthetic tests passing legacy non_call_referenced_events.
        program_external_non_call_refs.update(obs.get("non_call_referenced_events", ()))
        global_names = set(obs.get("global_event_script_names", ()))
        unit_global_event_names[obs_idx] = global_names
        for ev_sym in sorted(global_names):
            if ev_sym in elf_sym_ambiguous:
                raise CompiledInputError(
                    f"{obs['selected_source']}: {elf_sym_ambiguous[ev_sym]}"
                )
            ev_winner = elf_sym_winner.get(ev_sym)
            if ev_winner is not None and ev_winner[0] != obs_idx:
                overridden_weak_events.add((obs_idx, ev_sym))
                continue
            if ev_sym in ev_ir_map:
                global_event_ir[ev_sym] = (obs_idx, ev_ir_map[ev_sym])
    for _ov_idx, _ov_sym in sorted(overridden_weak_events):
        if _ov_sym not in global_event_ir and _ov_sym in elf_sym_winner:
            raise CompiledInputError(
                f"{observations[_ov_idx]['selected_source']}: external event script {_ov_sym} "
                f"is overridden by incompatible strong definition in {elf_sym_winner[_ov_sym][1]}"
            )

    asmc_queue_safe = _build_asmc_safe_checker(observations, mutating_field="queue_mutating_functions")
    asmc_slot_c_safe = _build_asmc_safe_checker(observations, mutating_field="slot_c_mutating_functions")
    unit_uncond_slot_c = {
        oi: set(obs.get("unconditional_slot_c_functions", ()))
        for oi, obs in enumerate(observations)
    }
    unit_local_fns_u = {
        oi: set(obs.get("local_defined_functions", ()))
        for oi, obs in enumerate(observations)
    }
    unit_global_fns_u = {
        oi: set(obs.get("global_defined_functions", ()))
        for oi, obs in enumerate(observations)
    }
    global_uncond_slot_c_units: dict[str, list[int]] = {}
    for oi, obs in enumerate(observations):
        for fn in obs.get("global_defined_functions", ()):
            global_uncond_slot_c_units.setdefault(fn, []).append(oi)

    def asmc_slot_c_uncond(consumer_oi: int, fn_name: str | None) -> bool:
        if not fn_name:
            return False
        # Resolve TU-local linkage before consulting global summaries so a same-named
        # static conditional callback never inherits another unit's global unconditional setter.
        if fn_name in unit_local_fns_u[consumer_oi] or fn_name in unit_global_fns_u[consumer_oi]:
            return fn_name in unit_uncond_slot_c[consumer_oi]
        g_units = global_uncond_slot_c_units.get(fn_name)
        return bool(g_units) and all(fn_name in unit_uncond_slot_c[oi] for oi in g_units)

    resolve_slot_c_cb = _build_slot_c_callback_resolver(observations, elf_program=elf_program)
    cross_unit_called_targets: set[tuple[int, str]] = set()
    cross_unit_event_results: dict[tuple[int, str], tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]] = {}
    for obs_idx, obs in enumerate(observations):
        ext_roots = obs.get("external_call_event_roots", ())
        if not ext_roots:
            continue
        u_map = unit_ir_maps[obs_idx]
        for root_sym in ext_roots:
            if (obs_idx, root_sym) in overridden_weak_events:
                continue
            if root_sym in u_map:
                cross_unit_event_results[(obs_idx, root_sym)] = _decode_eventscr_ir(
                    root_sym,
                    u_map,
                    root_unit=obs_idx,
                    unit_ir_maps=unit_ir_maps,
                    global_event_ir=global_event_ir,
                    unit_global_event_names=unit_global_event_names,
                    called_targets_out=cross_unit_called_targets,
                    asmc_queue_safe=asmc_queue_safe,
                    asmc_slot_c_safe=asmc_slot_c_safe,
                    asmc_slot_c_uncond=asmc_slot_c_uncond,
                    slot_c_resolver=resolve_slot_c_cb,
                    strict_unknown_queue=True,
                )
    suppressed_cross_unit_helpers: set[tuple[int, str]] = {
        (oi, sym)
        for (oi, sym) in cross_unit_called_targets
        if sym not in unit_local_non_call_refs[oi]
        and not (sym in unit_global_event_names[oi] and sym in program_external_non_call_refs)
    }

    unit_getters_by_idx, global_getters, global_defined_fns_v = _index_message_getters(
        observations, elf_program=elf_program
    )
    unit_defined_fns_by_idx_v = elf_program.effective_unit_defined_fns(observations)
    (
        retained_field_values_v,
        unit_symbol_field_values_v,
        global_symbol_field_values_v,
    ) = _index_retained_field_values(
        observations,
        global_arrays=global_arrays,
        global_const_writes=global_const_writes,
        elf_program=elf_program,
    )

    for obs_idx, obs in enumerate(observations):
        src = obs["selected_source"]
        unit_arrays = obs["integer_arrays"]

        for stub_rec in obs.get("incbin_typed_consumers", ()):
            stub_sym = str(stub_rec["symbol"])
            if obs.get("global_symbol_bindings", {}).get(stub_sym) == "weak":
                if stub_sym in elf_sym_ambiguous:
                    raise CompiledInputError(f"{src}: {elf_sym_ambiguous[stub_sym]}")
                stub_winner = elf_sym_winner.get(stub_sym)
                if stub_winner is not None and stub_winner[0] != obs_idx:
                    continue
            raise CompiledInputError(
                f"{src}: INCBIN-backed {stub_rec['kind']} symbol {stub_rec['symbol']} "
                "cannot be validated through stubbed observation"
            )

        for call in obs["direct_calls"]:
            c_caller = call.get("caller")
            if c_caller and _is_overridden_weak_function(obs_idx, obs, c_caller):
                continue
            _require_active(call["value"], src, f"{call['function']}(arg{call['arg_index']})")
            direct_count += 1

        for call in obs["shop_calls"]:
            s_caller = call.get("caller")
            if s_caller and _is_overridden_weak_function(obs_idx, obs, s_caller):
                continue
            base = call["base_value"]
            _, offset_table_name = WRAPPER_OFFSET_CALLS[call["function"]]
            offsets = _resolve_shop_offsets(obs, offset_table_name, call["function"], src)
            for offset in offsets:
                _require_active(
                    base + offset,
                    src,
                    f"{call['function']}({base} + offset {offset})",
                )
                shop_count += 1

        for ref in obs["array_call_refs"]:
            sym = ref["symbol"]
            if sym in _EXCLUDED_GLOBAL_ARRAYS:
                continue
            caller = ref.get("caller")
            if caller and _is_overridden_weak_function(obs_idx, obs, caller):
                continue
            delta = int(ref.get("offset_delta", 0))
            if "local_key" in ref:
                local_key = ref["local_key"]
            else:
                local_key = f"{caller}::{sym}" if caller else None
            local_arrays = obs.get("local_integer_arrays", {})
            unresolved_locals = set(obs.get("unresolved_local_arrays", ()))
            unit_incbin = set(obs.get("incbin_stubbed_arrays", ()))
            unit_reloc = set(obs.get("relocated_integer_arrays", ()))
            values = None
            owner_src = src
            is_known_table = False
            if ref.get("is_scalar_global"):
                unit_scalars = obs.get("integer_scalars", {})
                sgkey = f"<scalar_global>::{sym}"
                if _is_unit_local_scalar(obs, sym):
                    is_known_table = True
                    if sgkey in unresolved_locals:
                        raise CompiledInputError(
                            f"{src}: mutable scalar global {sym} passed to "
                            f"{ref['function']} has an unresolved non-constant write"
                        )
                    values = [int(unit_scalars[sym])]
                    for wv in local_arrays.get(sgkey, ()):
                        if wv not in values:
                            values.append(wv)
                elif sym in ambiguous_global_scalars:
                    raise CompiledInputError(
                        f"{src}: {ambiguous_global_scalars[sym]} (passed to {ref['function']})"
                    )
                elif sym in global_scalars:
                    is_known_table = True
                    if sym in global_scalar_nonconst_writes:
                        raise CompiledInputError(
                            f"{src}: mutable scalar global {sym} passed to "
                            f"{ref['function']} has an unresolved non-constant write"
                        )
                    owner_src, gs_val = global_scalars[sym]
                    values = [int(gs_val)]
                    for wv in global_scalar_const_writes.get(sym, ()):
                        if wv not in values:
                            values.append(wv)
                else:
                    continue
                if ref.get("unresolved_expr"):
                    raise CompiledInputError(
                        f"{src}: unsupported expression {ref['unresolved_expr']!r} over "
                        f"scalar global {sym} passed to {ref['function']}"
                    )
            elif local_key is not None and local_key in local_arrays:
                values = local_arrays[local_key]
                is_known_table = True
            elif local_key is not None and local_key in unresolved_locals:
                raise CompiledInputError(
                    f"{src}: finite automatic array {sym} in {caller} passed to "
                    f"{ref['function']} has an unresolved non-constant initializer"
                )
            elif _is_unit_local_array(obs, sym) and sym in unit_incbin:
                raise CompiledInputError(
                    f"{src}: INCBIN-backed message table {sym} passed to {ref['function']} "
                    "cannot be validated through stubbed observation"
                )
            elif _is_unit_local_array(obs, sym) and sym in unit_reloc:
                raise CompiledInputError(
                    f"{src}: finite integer table {sym} passed to {ref['function']} "
                    "contains relocated address-valued element(s)"
                )
            elif _is_unit_local_array(obs, sym) and sym in unit_arrays:
                is_known_table = True
                gkey = f"<global>::{sym}"
                if gkey in unresolved_locals:
                    raise CompiledInputError(
                        f"{src}: mutable integer table {sym} passed to "
                        f"{ref['function']} has an unresolved non-constant write"
                    )
                values = list(unit_arrays[sym])
                for wval in local_arrays.get(gkey, ()):
                    if wval not in values:
                        values.append(wval)
            elif sym in ambiguous_global_arrays:
                raise CompiledInputError(
                    f"{src}: {ambiguous_global_arrays[sym]} (passed to {ref['function']})"
                )
            elif sym in global_incbin_arrays_map:
                raise CompiledInputError(
                    f"{src}: cross-unit INCBIN-backed message table {sym} (from "
                    f"{global_incbin_arrays_map[sym]}) passed to {ref['function']} "
                    "cannot be validated through stubbed observation"
                )
            elif sym in global_relocated_arrays_map:
                raise CompiledInputError(
                    f"{src}: cross-unit finite integer table {sym} (from "
                    f"{global_relocated_arrays_map[sym]}) passed to {ref['function']} "
                    "contains relocated address-valued element(s)"
                )
            elif sym in global_arrays:
                is_known_table = True
                if sym in global_nonconst_writes:
                    raise CompiledInputError(
                        f"{src}: mutable integer table {sym} passed to "
                        f"{ref['function']} has an unresolved non-constant write"
                    )
                owner_src, base_values = global_arrays[sym]
                values = list(base_values)
                for wval in global_const_writes.get(sym, ()):
                    if wval not in values:
                        values.append(wval)
            elif sym.startswith("<retained_field:") and sym.endswith(">"):
                # Validate retained message-field values passed to shop wrappers with gShopDialogueOffsetLut,
                # scoped to the owning type, unit, and ELF binding so unrelated private static rows never
                # pollute shop offsets (4928776779, 4929057540, 4931796856).
                rf_name = sym[len("<retained_field:") : -1]
                rf_vals = _resolve_retained_field_values(
                    obs_idx, obs, ref, fail_on_unresolved_mutation=True
                )
                if not rf_vals:
                    if not ref.get("provenance_only"):
                        raise CompiledInputError(
                            f"{src}: retained message field {rf_name} passed to {ref['function']} "
                            "has no statically validated values"
                        )
                    continue
                is_known_table = True
                values = rf_vals
            elif f"<global>::{sym}" in local_arrays:
                # Zero-initialized (.bss) file-scope table with constant writes.
                is_known_table = True
                values = [0] + [v for v in local_arrays[f"<global>::{sym}"] if v != 0]
            if ref.get("unresolved_expr"):
                if is_known_table or sym.startswith("<"):
                    raise CompiledInputError(
                        f"{src}: unsupported expression {ref['unresolved_expr']!r} over "
                        f"finite integer table {sym} passed to {ref['function']}"
                    )
                continue
            if values is None:
                continue
            ptr_espec = ref.get("ptr_elem_spec")
            if ptr_espec is not None and sym in global_array_elem_specs:
                if (int(ptr_espec[0]), bool(ptr_espec[1])) != global_array_elem_specs[sym]:
                    raise CompiledInputError(
                        f"{src}: reinterpreted pointer alias over finite integer table {sym} "
                        f"passed to {ref['function']}"
                    )
            guarded = set(ref.get("guarded_sentinels", ()))
            base_casts = ref.get("base_casts", ())
            outer_casts = ref.get("casts", ())
            if ref.get("is_shop"):
                _, offset_table_name = WRAPPER_OFFSET_CALLS[ref["function"]]
                offsets = _resolve_shop_offsets(obs, offset_table_name, ref["function"], src)
                for idx, raw_base in enumerate(values):
                    if raw_base in guarded:
                        continue
                    cast_base = _apply_c_int_casts(
                        _apply_c_int_casts(raw_base, base_casts) + delta, outer_casts
                    )
                    for offset in offsets:
                        _require_active(
                            cast_base + offset,
                            owner_src,
                            f"{sym}[{idx}] via {ref['function']} (+ offset {delta + offset})",
                        )
                        table_count += 1
            else:
                for idx, raw_val in enumerate(values):
                    if raw_val in guarded:
                        continue
                    eff_val = _apply_c_int_casts(
                        _apply_c_int_casts(raw_val, base_casts) + delta, outer_casts
                    )
                    _require_active(
                        eff_val,
                        owner_src,
                        f"{sym}[{idx}]{f' + {delta}' if delta else ''} via {ref['function']}",
                    )
                    table_count += 1

        for gref in obs.get("getter_call_refs", ()):
            g_caller = gref.get("caller")
            if g_caller and _is_overridden_weak_function(obs_idx, obs, g_caller):
                continue
            fn = gref["function"]
            callee = gref["callee"]
            resolved = _resolve_getter_call_values(
                obs_idx,
                gref,
                unit_getters_by_idx=unit_getters_by_idx,
                global_getters=global_getters,
                global_arrays=global_arrays,
                global_const_writes=global_const_writes,
                global_nonconst_writes=global_nonconst_writes,
                global_incbin_arrays_map=global_incbin_arrays_map,
                global_relocated_arrays_map=global_relocated_arrays_map,
                retained_field_values=retained_field_values_v,
                unit_symbol_field_values=unit_symbol_field_values_v,
                global_symbol_field_values=global_symbol_field_values_v,
                unit_defined_fns_by_idx=unit_defined_fns_by_idx_v,
                global_defined_fns=global_defined_fns_v,
                ambiguous_global_arrays=ambiguous_global_arrays,
                ambiguous_global_functions=ambiguous_global_functions,
            )
            if resolved is None:
                continue
            g_src, resolved_vals = resolved
            if gref.get("is_shop"):
                _, offset_table_name = WRAPPER_OFFSET_CALLS[fn]
                offsets = _resolve_shop_offsets(obs, offset_table_name, fn, src)
                for base_v in resolved_vals:
                    for offset in offsets:
                        _require_active(
                            base_v + offset,
                            f"{src} via {callee} ({g_src})",
                            f"{fn}({callee}() + offset {offset})",
                        )
                        shop_count += 1
            else:
                for eff_v in resolved_vals:
                    # src/sio_main2.c:PutSioText explicitly treats negative msg as blank clear.
                    if fn == "PutSioText" and eff_v < 0:
                        continue
                    _require_active(
                        eff_v,
                        f"{src} via {callee} ({g_src})",
                        f"{fn}({callee}())",
                    )
                    direct_count += 1

        for fref in obs.get("field_table_refs", ()):
            sym = fref["symbol"]
            if sym in _EXCLUDED_GLOBAL_ARRAYS:
                continue
            caller = fref.get("caller")
            if caller and _is_overridden_weak_function(obs_idx, obs, caller):
                continue
            delta = int(fref.get("offset_delta", 0))
            local_key = fref.get("local_key")
            local_arrays = obs.get("local_integer_arrays", {})
            unresolved_locals = set(obs.get("unresolved_local_arrays", ()))
            unit_incbin = set(obs.get("incbin_stubbed_arrays", ()))
            unit_reloc = set(obs.get("relocated_integer_arrays", ()))
            field_desc = f"{fref['field_symbol']}.{fref['field']} ({fref['struct']})"
            values = None
            owner_src = src
            is_known_table = False
            if fref.get("is_scalar_global"):
                unit_scalars = obs.get("integer_scalars", {})
                sgkey = f"<scalar_global>::{sym}"
                if _is_unit_local_scalar(obs, sym):
                    is_known_table = True
                    if sgkey in unresolved_locals:
                        raise CompiledInputError(
                            f"{src}: mutable scalar global {sym} assigned to "
                            f"{field_desc} has an unresolved non-constant write"
                        )
                    init_v = int(unit_scalars[sym])
                    values = [init_v] + [v for v in local_arrays.get(sgkey, ()) if v != init_v]
                elif sym in ambiguous_global_scalars:
                    raise CompiledInputError(
                        f"{src}: {ambiguous_global_scalars[sym]} (assigned to {field_desc})"
                    )
                elif sym in global_scalars:
                    is_known_table = True
                    if sym in global_scalar_nonconst_writes:
                        raise CompiledInputError(
                            f"{src}: mutable scalar global {sym} assigned to "
                            f"{field_desc} has an unresolved non-constant write"
                        )
                    owner_src, init_v = global_scalars[sym]
                    values = [int(init_v)] + [
                        v for v in global_scalar_const_writes.get(sym, ()) if v != int(init_v)
                    ]
                elif sgkey in unresolved_locals or sym in global_scalar_nonconst_writes:
                    raise CompiledInputError(
                        f"{src}: mutable scalar global {sym} assigned to "
                        f"{field_desc} has an unresolved non-constant write"
                    )
                elif fref.get("strict_unresolved"):
                    raise CompiledInputError(
                        f"{src}: unresolved mutation of retained message field {field_desc}: {sym}"
                    )
            elif local_key is not None and local_key in local_arrays:
                values = local_arrays[local_key]
                is_known_table = True
            elif local_key is not None and local_key in unresolved_locals:
                raise CompiledInputError(
                    f"{src}: finite automatic array {sym} in {caller} assigned to "
                    f"{field_desc} has an unresolved non-constant initializer"
                )
            elif _is_unit_local_array(obs, sym) and sym in unit_incbin:
                raise CompiledInputError(
                    f"{src}: INCBIN-backed message table {sym} assigned to {field_desc} "
                    "cannot be validated through stubbed observation"
                )
            elif _is_unit_local_array(obs, sym) and sym in unit_reloc:
                raise CompiledInputError(
                    f"{src}: finite integer table {sym} assigned to {field_desc} "
                    "contains relocated address-valued element(s)"
                )
            elif _is_unit_local_array(obs, sym) and sym in unit_arrays:
                is_known_table = True
                gkey = f"<global>::{sym}"
                if gkey in unresolved_locals:
                    raise CompiledInputError(
                        f"{src}: mutable integer table {sym} assigned to "
                        f"{field_desc} has an unresolved non-constant write"
                    )
                values = list(unit_arrays[sym])
                for wval in local_arrays.get(gkey, ()):
                    if wval not in values:
                        values.append(wval)
            elif sym in ambiguous_global_arrays:
                raise CompiledInputError(
                    f"{src}: {ambiguous_global_arrays[sym]} (assigned to {field_desc})"
                )
            elif sym in global_incbin_arrays_map:
                raise CompiledInputError(
                    f"{src}: cross-unit INCBIN-backed message table {sym} (from "
                    f"{global_incbin_arrays_map[sym]}) assigned to {field_desc} "
                    "cannot be validated through stubbed observation"
                )
            elif sym in global_relocated_arrays_map:
                raise CompiledInputError(
                    f"{src}: cross-unit finite integer table {sym} (from "
                    f"{global_relocated_arrays_map[sym]}) assigned to {field_desc} "
                    "contains relocated address-valued element(s)"
                )
            elif sym in global_arrays:
                is_known_table = True
                if sym in global_nonconst_writes:
                    raise CompiledInputError(
                        f"{src}: mutable integer table {sym} assigned to "
                        f"{field_desc} has an unresolved non-constant write"
                    )
                owner_src, base_values = global_arrays[sym]
                values = list(base_values)
                for wval in global_const_writes.get(sym, ()):
                    if wval not in values:
                        values.append(wval)
            elif f"<global>::{sym}" in local_arrays:
                is_known_table = True
                values = [0] + [v for v in local_arrays[f"<global>::{sym}"] if v != 0]
            if fref.get("unresolved_expr"):
                if is_known_table or sym.startswith("<"):
                    raise CompiledInputError(
                        f"{src}: unsupported expression {fref['unresolved_expr']!r} over "
                        f"finite integer table {sym} assigned to {field_desc}"
                    )
                continue
            if values is None:
                continue
            ptr_espec = fref.get("ptr_elem_spec")
            if ptr_espec is not None and sym in global_array_elem_specs:
                if (int(ptr_espec[0]), bool(ptr_espec[1])) != global_array_elem_specs[sym]:
                    raise CompiledInputError(
                        f"{src}: reinterpreted pointer alias over finite integer table {sym} "
                        f"assigned to {field_desc}"
                    )
            guarded = set(fref.get("guarded_sentinels", ()))
            base_casts = fref.get("base_casts", ())
            outer_casts = fref.get("casts", ())
            for idx, raw_val in enumerate(values):
                if raw_val in guarded:
                    continue
                eff_val = _apply_c_int_casts(
                    _apply_c_int_casts(raw_val, base_casts) + delta, outer_casts
                )
                _require_active(
                    eff_val,
                    owner_src,
                    f"{sym}[{idx}]{f' + {delta}' if delta else ''} assigned to {field_desc}",
                )
                table_count += 1

        for item in obs["retained_fields"]:
            if _is_overridden_weak_retained_field(obs_idx, item, obs):
                continue
            if _entry_owner_binding(item, "symbol") == "external":
                item_base = _base_elf_symbol(str(item.get("symbol", "")))
                if item_base in elf_sym_ambiguous:
                    raise CompiledInputError(f"{src}: {elf_sym_ambiguous[item_base]}")
            if item.get("unresolved_mutation"):
                raise CompiledInputError(
                    f"{src}: unresolved mutation of retained message field "
                    f"{item['symbol']}.{item['field']} ({item['struct']}): "
                    f"{item['unresolved_mutation']}"
                )
            _require_active(
                item["value"],
                src,
                f"{item['symbol']}.{item['field']} ({item['struct']})",
            )
            field_count += 1

        redecoded_syms = {
            sym for (oi, sym) in cross_unit_event_results if oi == obs_idx
        }
        suppressed_syms = {
            sym for (oi, sym) in suppressed_cross_unit_helpers if oi == obs_idx
        }
        overridden_syms = {
            sym for (oi, sym) in overridden_weak_events if oi == obs_idx
        }
        skip_standalone = redecoded_syms | suppressed_syms | overridden_syms
        eff_event_messages = [
            ev for ev in obs["event_messages"] if ev["symbol"] not in skip_standalone
        ]
        eff_event_portraits = [
            ep for ep in obs["event_portraits"] if ep["symbol"] not in skip_standalone
        ]
        eff_event_continuations = [
            ec for ec in obs["event_continuations"] if ec["symbol"] not in skip_standalone
        ]
        for sym in sorted(redecoded_syms - suppressed_syms):
            cm, cp, cc = cross_unit_event_results[(obs_idx, sym)]
            eff_event_messages.extend(cm)
            eff_event_portraits.extend(cp)
            eff_event_continuations.extend(cc)

        for ev in eff_event_messages:
            if ev["dynamic"]:
                continue
            _require_active(
                ev["target_id"],
                src,
                f"event {ev['symbol']} {ev['kind']}",
            )
            event_msg_count += 1

        for ep in eff_event_portraits:
            if ep["kind"] == "DISPLAYFACE" and not (0 <= ep["slot"] <= 7):
                raise CompiledInputError(
                    f"{src}: event {ep['symbol']} DISPLAYFACE speaker slot {ep['slot']} "
                    "is outside 0..7"
                )
            if ep["kind"] in ("WM_SHOWPORTRAIT", "WM_CLEARPORTRAIT") and not (0 <= ep["slot"] <= 1):
                raise CompiledInputError(
                    f"{src}: event {ep['symbol']} {ep['kind']} world-map face slot "
                    f"{ep['slot']} is outside 0..1"
                )
            if (
                valid_portrait_ids is not None
                and ep["portrait_id"] is not None
                and ep["portrait_id"] not in valid_portrait_ids
            ):
                raise CompiledInputError(
                    f"{src}: event {ep['symbol']} {ep['kind']} portrait operand "
                    f"0x{ep['portrait_id']:04X} is not an active portrait"
                )
            event_portrait_count += 1

        for ec in eff_event_continuations:
            if ec.get("slot_c_consumer"):
                sc_ops = ec.get("slot_c_ops")
                sc_u = ec.get("slot_c_unit", obs_idx)
                for _call_src, bound_val in resolve_slot_c_cb(sc_u, ec.get("slot_c_asmc")):
                    eff_bound = _apply_slot_c_ops(
                        bound_val,
                        sc_ops,
                        kind=ec["start_kind"],
                        symbol=str(ec.get("symbol", "")),
                    )
                    if eff_bound == 0 and ec["start_kind"] in ("TEXTSHOW", "EvtTextShow2", "Text_BG", "TutEventExecType0", "TutEventExecType1"):
                        continue
                    if 0 <= eff_bound < target_count:
                        cont_by_target.setdefault(eff_bound, []).append(
                            EventContinuationModel(
                                target_id=eff_bound,
                                start_kind=ec["start_kind"],
                                continuation_count=ec["continuation_count"],
                                source_path=src,
                                dialogue_skipped=bool(ec.get("dialogue_skipped", False)),
                                text_mode=EventTextMode(ec.get("text_mode", int(EventTextMode.TALK))),
                            )
                        )
                continue
            model = EventContinuationModel(
                target_id=ec["target_id"],
                start_kind=ec["start_kind"],
                continuation_count=ec["continuation_count"],
                source_path=src,
                dialogue_skipped=bool(ec.get("dialogue_skipped", False)),
                text_mode=EventTextMode(ec.get("text_mode", int(EventTextMode.TALK))),
            )
            cont_by_target.setdefault(ec["target_id"], []).append(model)

    slot_c_bindings = _resolve_slot_c_text_bindings(
        observations,
        cross_unit_event_results,
        suppressed_cross_unit_helpers,
        elf_program=elf_program,
        overridden_weak_events=overridden_weak_events,
    )
    for call_src, val, ev_sym, ev_kind, _tmode in slot_c_bindings:
        _require_active(
            val,
            call_src,
            f"SetEventSlotC callback target for event {ev_sym} {ev_kind}",
        )
        event_msg_count += 1

    continuations = {
        tid: tuple(
            sorted(
                {
                    (
                        m.start_kind,
                        m.continuation_count,
                        m.source_path,
                        m.dialogue_skipped,
                        m.text_mode,
                    ): m
                    for m in models
                }.values(),
                key=lambda m: (
                    m.start_kind,
                    m.continuation_count,
                    m.source_path,
                    m.dialogue_skipped,
                    int(m.text_mode),
                ),
            )
        )
        for tid, models in cont_by_target.items()
    }
    item_name_targets: set[int] = set()
    item_article_kinds: dict[int, str] = {}
    character_name_targets: set[int] = set()
    special_transform_targets: set[int] = set()
    unconditional_special_transform_targets: set[int] = set()
    conditional_special_transform_targets: set[int] = set()
    tact_transform_targets: set[int] = set()
    dest_buffer_limits: dict[int, tuple[int, str]] = {}
    dest_buffer_limit_buckets: dict[int, dict[frozenset[str], tuple[int, str]]] = {}

    def _record_dest_buffer_limit(
        tid: int,
        capacity: int,
        source_desc: str,
        excluded_locales: Sequence[str] = (),
    ) -> None:
        excl = frozenset(excluded_locales)
        tid_buckets = dest_buffer_limit_buckets.setdefault(tid, {})
        prev_b = tid_buckets.get(excl)
        if prev_b is None or capacity < prev_b[0] or (capacity == prev_b[0] and source_desc < prev_b[1]):
            tid_buckets[excl] = (capacity, source_desc)
        if "en" not in excl:
            prev = dest_buffer_limits.get(tid)
            if prev is None or capacity < prev[0] or (capacity == prev[0] and source_desc < prev[1]):
                dest_buffer_limits[tid] = (capacity, source_desc)

    def _resolve_entry_dest_buffer_limit(
        obs_rec: Mapping[str, Any], entry: Mapping[str, Any]
    ) -> int | None:
        src_name = obs_rec["selected_source"]
        e_caller = entry.get("caller")
        e_fn = entry.get("function", "GetStringFromIndexInBuffer")
        e_loc = f"{src_name}:{e_caller} ({e_fn})" if e_caller else f"{src_name} ({e_fn})"
        unres_reason = entry.get("dest_buffer_unresolved")
        if unres_reason:
            raise CompiledInputError(f"{e_loc}: {unres_reason}")
        caps: list[int] = []
        raw_lim = entry.get("dest_buffer_limit")
        if raw_lim is not None:
            caps.append(int(raw_lim))
        u_arrs = obs_rec["integer_arrays"]
        l_arrs = obs_rec.get("local_integer_arrays", {})
        for lref in entry.get("dest_buffer_limit_refs", ()):
            kind = lref.get("kind")
            lsym = lref.get("symbol")
            if not lsym:
                continue
            if kind == "global_buf":
                if lsym in elf_sym_ambiguous:
                    raise CompiledInputError(f"{e_loc}: {elf_sym_ambiguous[lsym]}")
                bspec = global_array_buffer_specs.get(lsym)
                if bspec is not None:
                    eb, dims = bspec
                    subs = lref.get("subscripts", ())
                    raw_expr = lref.get("raw_expr") or lsym
                    sub_cap, sub_unres = _apply_subscripts_to_buffer_spec(
                        eb, dims, subs, expr_desc=raw_expr
                    )
                    if sub_unres is not None:
                        raise CompiledInputError(f"{e_loc}: {sub_unres}")
                    if lref.get("offset_unknown"):
                        raise CompiledInputError(
                            f"{e_loc}: cannot establish remaining capacity for "
                            f"destination buffer {raw_expr!r} with non-constant offset"
                        )
                    if "offset_delta" in lref and sub_cap is not None:
                        odelta = int(lref["offset_delta"])
                        if odelta < 0 or odelta >= 0x80000000:
                            raise CompiledInputError(
                                f"{e_loc}: negative or out-of-range offset in "
                                f"destination buffer {raw_expr!r}"
                            )
                        ostride = lref.get("offset_stride")
                        if ostride is None:
                            n_sub = len(subs)
                            n_dim = len(dims)
                            st = eb
                            if n_sub < n_dim:
                                for d in dims[n_sub + 1 :]:
                                    st *= d
                            ostride = st
                        sub_cap = max(0, sub_cap - odelta * int(ostride))
                    if sub_cap is not None:
                        caps.append(sub_cap)
            elif kind == "limit_scalar_global":
                obs_unres = set(obs_rec.get("unresolved_local_arrays", ()))
                sgkey = f"<scalar_global>::{lsym}"
                if (
                    (_is_unit_local_scalar(obs_rec, lsym) and sgkey in obs_unres)
                    or (not _is_unit_local_scalar(obs_rec, lsym) and lsym in global_scalar_nonconst_writes)
                ):
                    continue
                svals = _resolve_scalar_global_values(obs_rec, lsym)
                if svals is not None:
                    ldelta = int(lref.get("offset_delta", 0))
                    lbc = lref.get("base_casts", ())
                    loc = lref.get("casts", ())
                    for sv in svals:
                        caps.append(
                            _apply_c_int_casts(_apply_c_int_casts(sv, lbc) + ldelta, loc)
                        )
            elif kind == "limit_array":
                obs_unres = set(obs_rec.get("unresolved_local_arrays", ()))
                llkey = lref.get("local_key")
                avals: Sequence[int] | None = None
                if llkey is not None and llkey in l_arrs:
                    avals = l_arrs[llkey]
                elif _is_unit_local_array(obs_rec, lsym) and lsym in u_arrs:
                    gkey = f"<global>::{lsym}"
                    if gkey in obs_unres:
                        continue
                    extra = l_arrs.get(gkey, ())
                    avals = list(u_arrs[lsym]) + [v for v in extra if v not in u_arrs[lsym]]
                elif lsym in global_arrays:
                    if lsym in global_nonconst_writes:
                        continue
                    bvals = global_arrays[lsym][1]
                    avals = list(bvals) + [v for v in global_const_writes.get(lsym, ()) if v not in bvals]
                elif f"<global>::{lsym}" in l_arrs:
                    if f"<global>::{lsym}" in obs_unres:
                        continue
                    avals = [0] + [v for v in l_arrs[f"<global>::{lsym}"] if v != 0]
                if avals is not None:
                    ldelta = int(lref.get("offset_delta", 0))
                    lbc = lref.get("base_casts", ())
                    loc = lref.get("casts", ())
                    for av in avals:
                        caps.append(
                            _apply_c_int_casts(_apply_c_int_casts(av, lbc) + ldelta, loc)
                        )
        return min(caps) if caps else None

    for obs_idx, obs in enumerate(observations):
        obs_src = obs["selected_source"]
        unit_arrays = obs["integer_arrays"]
        local_arrays = obs.get("local_integer_arrays", {})
        for call in obs["direct_calls"]:
            c_caller_tr = call.get("caller")
            if c_caller_tr and _is_overridden_weak_function(obs_idx, obs, c_caller_tr):
                continue
            if not (0 <= call["value"] < target_count):
                continue
            fn = call["function"]
            arg_idx = call.get("arg_index")
            if call.get("unconditional_special_transform"):
                unconditional_special_transform_targets.add(call["value"])
                special_transform_targets.add(call["value"])
            elif (
                call.get("special_transform")
                or fn in _SPECIAL_TRANSFORM_CALLS
                or (fn, arg_idx) in _SPECIAL_TRANSFORM_CALL_ARGS
            ):
                special_transform_targets.add(call["value"])
            elif fn in _CONDITIONAL_SPECIAL_TRANSFORM_CALLS:
                conditional_special_transform_targets.add(call["value"])
            if call.get("tact_transform"):
                tact_transform_targets.add(call["value"])
            call_dest_cap = _resolve_entry_dest_buffer_limit(obs, call)
            if call_dest_cap is not None:
                c_caller = call.get("caller")
                c_desc = f"{obs_src}:{c_caller} ({fn})" if c_caller else f"{obs_src} ({fn})"
                _record_dest_buffer_limit(
                    call["value"],
                    call_dest_cap,
                    c_desc,
                    call.get("dest_buffer_excluded_locales", ()),
                )
        for ref in obs["array_call_refs"]:
            if ref.get("unresolved_expr"):
                continue
            caller = ref.get("caller")
            if caller and _is_overridden_weak_function(obs_idx, obs, caller):
                continue
            fn = ref["function"]
            arg_idx = ref.get("arg_index")
            is_uncond_special = bool(ref.get("unconditional_special_transform"))
            is_special = (
                is_uncond_special
                or bool(ref.get("special_transform"))
                or fn in _SPECIAL_TRANSFORM_CALLS
                or (fn, arg_idx) in _SPECIAL_TRANSFORM_CALL_ARGS
            )
            is_cond_special = (not is_special) and (fn in _CONDITIONAL_SPECIAL_TRANSFORM_CALLS)
            is_tact = bool(ref.get("tact_transform"))
            ref_dest_cap = _resolve_entry_dest_buffer_limit(obs, ref)
            if not (is_special or is_cond_special or is_tact or ref_dest_cap is not None):
                continue
            sym = ref["symbol"]
            delta = int(ref.get("offset_delta", 0))
            guarded = set(ref.get("guarded_sentinels", ()))
            base_casts = ref.get("base_casts", ())
            outer_casts = ref.get("casts", ())
            if "local_key" in ref:
                local_key = ref["local_key"]
            else:
                local_key = f"{caller}::{sym}" if caller else None
            if ref.get("is_scalar_global"):
                values = _resolve_scalar_global_values(obs, sym)
            elif local_key is not None and local_key in local_arrays:
                values = local_arrays[local_key]
            elif _is_unit_local_array(obs, sym) and sym in unit_arrays:
                gkey = f"<global>::{sym}"
                extra = local_arrays.get(gkey, ())
                values = list(unit_arrays[sym]) + [v for v in extra if v not in unit_arrays[sym]]
            elif sym in global_arrays:
                base_vals = global_arrays[sym][1]
                values = list(base_vals) + [v for v in global_const_writes.get(sym, ()) if v not in base_vals]
            elif sym.startswith("<retained_field:") and sym.endswith(">"):
                rf_vals_tr = _resolve_retained_field_values(
                    obs_idx, obs, ref, fail_on_unresolved_mutation=False
                )
                values = rf_vals_tr if rf_vals_tr else None
            elif f"<global>::{sym}" in local_arrays:
                values = [0] + [v for v in local_arrays[f"<global>::{sym}"] if v != 0]
            else:
                values = None
            if values is not None:
                r_desc = f"{obs_src}:{caller} ({fn})" if caller else f"{obs_src} ({fn})"
                r_excl = ref.get("dest_buffer_excluded_locales", ())
                for raw_val in values:
                    if raw_val in guarded:
                        continue
                    eff = _apply_c_int_casts(
                        _apply_c_int_casts(raw_val, base_casts) + delta, outer_casts
                    )
                    if 0 <= eff < target_count:
                        if is_special:
                            special_transform_targets.add(eff)
                        if is_uncond_special:
                            unconditional_special_transform_targets.add(eff)
                        if is_cond_special:
                            conditional_special_transform_targets.add(eff)
                        if is_tact:
                            tact_transform_targets.add(eff)
                        if ref_dest_cap is not None:
                            _record_dest_buffer_limit(eff, ref_dest_cap, r_desc, r_excl)
        for gref in obs.get("getter_call_refs", ()):
            g_caller_tr = gref.get("caller")
            if g_caller_tr and _is_overridden_weak_function(obs_idx, obs, g_caller_tr):
                continue
            fn = gref["function"]
            arg_idx = gref.get("arg_index")
            resolved = _resolve_getter_call_values(
                obs_idx,
                gref,
                unit_getters_by_idx=unit_getters_by_idx,
                global_getters=global_getters,
                global_arrays=global_arrays,
                global_const_writes=global_const_writes,
                global_nonconst_writes=global_nonconst_writes,
                global_incbin_arrays_map=global_incbin_arrays_map,
                global_relocated_arrays_map=global_relocated_arrays_map,
                retained_field_values=retained_field_values_v,
                unit_symbol_field_values=unit_symbol_field_values_v,
                global_symbol_field_values=global_symbol_field_values_v,
                unit_defined_fns_by_idx=unit_defined_fns_by_idx_v,
                global_defined_fns=global_defined_fns_v,
                ambiguous_global_arrays=ambiguous_global_arrays,
                ambiguous_global_functions=ambiguous_global_functions,
            )
            if resolved is None:
                continue
            _, resolved_vals = resolved
            if gref.get("is_shop"):
                _, offset_table_name = WRAPPER_OFFSET_CALLS[fn]
                offsets = _resolve_shop_offsets(obs, offset_table_name, fn, obs["selected_source"])
                for base_v in resolved_vals:
                    for offset in offsets:
                        tid = base_v + offset
                        if 0 <= tid < target_count:
                            special_transform_targets.add(tid)
                continue
            g_uncond_special = bool(gref.get("unconditional_special_transform"))
            g_special = (
                g_uncond_special
                or bool(gref.get("special_transform"))
                or fn in _SPECIAL_TRANSFORM_CALLS
                or (fn, arg_idx) in _SPECIAL_TRANSFORM_CALL_ARGS
            )
            g_cond_special = (not g_special) and (fn in _CONDITIONAL_SPECIAL_TRANSFORM_CALLS)
            g_tact = bool(gref.get("tact_transform"))
            g_dest_cap = _resolve_entry_dest_buffer_limit(obs, gref)
            if not (g_special or g_cond_special or g_tact or g_dest_cap is not None):
                continue
            g_caller = gref.get("caller")
            g_desc = f"{obs_src}:{g_caller} ({fn})" if g_caller else f"{obs_src} ({fn})"
            g_excl = gref.get("dest_buffer_excluded_locales", ())
            for eff in resolved_vals:
                if 0 <= eff < target_count:
                    if g_special:
                        special_transform_targets.add(eff)
                    if g_uncond_special:
                        unconditional_special_transform_targets.add(eff)
                    if g_cond_special:
                        conditional_special_transform_targets.add(eff)
                    if g_tact:
                        tact_transform_targets.add(eff)
                    if g_dest_cap is not None:
                        _record_dest_buffer_limit(eff, g_dest_cap, g_desc, g_excl)
        for item in obs["retained_fields"]:
            if _is_overridden_weak_retained_field(obs_idx, item, obs):
                continue
            val = item["value"]
            if val < 0 or val >= target_count:
                continue
            base_field = item["field"].split("[", 1)[0]
            if base_field == "nameTextId":
                # Message ID 0 is a valid nameTextId allocation (not a universal sentinel).
                if item["struct"] == "ItemData":
                    item_name_targets.add(val)
                    kind = _article_kind_for_item_index(item.get("item_index"))
                    prev = item_article_kinds.get(val)
                    if prev is None or _ARTICLE_KIND_RANK[kind] > _ARTICLE_KIND_RANK[prev]:
                        item_article_kinds[val] = kind
                elif item["struct"] == "CharacterData":
                    character_name_targets.add(val)
            elif (
                val > 0
                or (
                    val == 0
                    and (
                        (base_field == "mid" and item.get("struct") in ("HelpBoxInfo", "HelpBoxProc"))
                        or (base_field == "descTextId" and item.get("struct") in ("ItemData", "ClassData"))
                    )
                )
            ) and base_field in _SPECIAL_TRANSFORM_FIELDS:
                special_transform_targets.add(val)
        for fref in obs.get("field_table_refs", ()):
            if fref.get("unresolved_expr"):
                continue
            f_caller_tr = fref.get("caller")
            if f_caller_tr and _is_overridden_weak_function(obs_idx, obs, f_caller_tr):
                continue
            sym = fref["symbol"]
            delta = int(fref.get("offset_delta", 0))
            guarded = set(fref.get("guarded_sentinels", ()))
            base_casts = fref.get("base_casts", ())
            outer_casts = fref.get("casts", ())
            local_key = fref.get("local_key")
            if fref.get("is_scalar_global"):
                values = _resolve_scalar_global_values(obs, sym)
            elif local_key is not None and local_key in local_arrays:
                values = local_arrays[local_key]
            elif _is_unit_local_array(obs, sym) and sym in unit_arrays:
                gkey = f"<global>::{sym}"
                extra = local_arrays.get(gkey, ())
                values = list(unit_arrays[sym]) + [v for v in extra if v not in unit_arrays[sym]]
            elif sym in global_arrays:
                base_vals = global_arrays[sym][1]
                values = list(base_vals) + [v for v in global_const_writes.get(sym, ()) if v not in base_vals]
            elif f"<global>::{sym}" in local_arrays:
                values = [0] + [v for v in local_arrays[f"<global>::{sym}"] if v != 0]
            else:
                values = None
            if values is None:
                continue
            base_field = fref["field"].split("[", 1)[0]
            f_struct = fref.get("struct")
            for raw_val in values:
                if raw_val in guarded:
                    continue
                val = _apply_c_int_casts(
                    _apply_c_int_casts(raw_val, base_casts) + delta, outer_casts
                )
                if val < 0 or val >= target_count:
                    continue
                if base_field == "nameTextId":
                    if f_struct == "ItemData":
                        item_name_targets.add(val)
                        # Table-derived item-name assignments have unknown destination item_index:
                        # apply worst-case 5-byte Juna Fruit article prefix (4929699047).
                        f_kind = _article_kind_for_item_index(None)
                        f_prev = item_article_kinds.get(val)
                        if f_prev is None or _ARTICLE_KIND_RANK[f_kind] > _ARTICLE_KIND_RANK[f_prev]:
                            item_article_kinds[val] = f_kind
                    elif f_struct == "CharacterData":
                        character_name_targets.add(val)
                elif (
                    val > 0
                    or (
                        val == 0
                        and (
                            (base_field == "mid" and f_struct in ("HelpBoxInfo", "HelpBoxProc"))
                            or (base_field == "descTextId" and f_struct in ("ItemData", "ClassData"))
                        )
                    )
                ) and base_field in _SPECIAL_TRANSFORM_FIELDS:
                    special_transform_targets.add(val)
        redecoded_syms = {
            sym for (oi, sym) in cross_unit_event_results if oi == obs_idx
        }
        suppressed_syms = {
            sym for (oi, sym) in suppressed_cross_unit_helpers if oi == obs_idx
        }
        overridden_syms = {
            sym for (oi, sym) in overridden_weak_events if oi == obs_idx
        }
        skip_standalone = redecoded_syms | suppressed_syms | overridden_syms
        eff_conts = [
            ec for ec in obs["event_continuations"] if ec["symbol"] not in skip_standalone
        ]
        for sym in sorted(redecoded_syms - suppressed_syms):
            eff_conts.extend(cross_unit_event_results[(obs_idx, sym)][2])
        for ec in eff_conts:
            # Event modes 3/4/5 (TUTORIAL_BOX / SOLO_BOX / BOX_TYPE5) invoke StartBoxDialogue
            # -> StringInsertSpecialPrefixByCtrl unconditionally (src/eventscr.c, src/helpbox.c).
            # Event mode 2 (CG) invokes StartCgText, which transforms only when DoesStringContainTact().
            tid = ec.get("target_id")
            if not isinstance(tid, int):
                continue
            mode = ec.get("text_mode", 0)
            if 0 <= tid < target_count:
                if mode >= 3:
                    special_transform_targets.add(tid)
                elif mode == int(EventTextMode.CG):
                    conditional_special_transform_targets.add(tid)

    for _call_src, val, _ev_sym, ev_kind, tmode in slot_c_bindings:
        if ev_kind in ("NOTIFY", "BROWNBOXTEXT"):
            continue
        if 0 <= val < target_count:
            if tmode >= 3:
                special_transform_targets.add(val)
            elif tmode == int(EventTextMode.CG):
                conditional_special_transform_targets.add(val)

    summary = {
        "observed_unit_count": len(observations),
        "direct_call_count": direct_count,
        "shop_call_count": shop_count,
        "table_element_count": table_count,
        "retained_field_count": field_count,
        "event_message_count": event_msg_count,
        "event_portrait_count": event_portrait_count,
        "event_continuation_target_count": len(continuations),
        "item_name_targets": sorted(item_name_targets),
        "item_article_kinds": {
            f"0x{tid:04X}": item_article_kinds[tid]
            for tid in sorted(item_article_kinds)
        },
        "character_name_targets": sorted(character_name_targets),
        "special_transform_targets": sorted(special_transform_targets),
        "unconditional_special_transform_targets": sorted(unconditional_special_transform_targets),
        "conditional_special_transform_targets": sorted(conditional_special_transform_targets),
        "tact_transform_targets": sorted(tact_transform_targets),
        "dest_buffer_limits": {
            f"0x{tid:04X}": [cap, src_desc]
            for tid, (cap, src_desc) in sorted(dest_buffer_limits.items())
        },
        "dest_buffer_limit_entries": {
            f"0x{tid:04X}": [
                {
                    "capacity_bytes": cap,
                    "source": src_desc,
                    "excluded_locales": sorted(excl),
                }
                for excl, (cap, src_desc) in sorted(
                    buckets.items(),
                    key=lambda kv: (kv[1][0], sorted(kv[0]), kv[1][1]),
                )
            ]
            for tid, buckets in sorted(dest_buffer_limit_buckets.items())
            if any(excl for excl in buckets)
        },
    }
    if return_renderer_observations:
        return continuations, summary, extract_renderer_observations(
            observations,
            target_count=target_count,
            cross_unit_event_results=cross_unit_event_results,
            suppressed_cross_unit_helpers=suppressed_cross_unit_helpers,
            elf_program=elf_program,
            overridden_weak_events=overridden_weak_events,
        )
    return continuations, summary
