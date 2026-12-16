"""Typed compiler-selected observations and native message reference admission."""

from __future__ import annotations

from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import threading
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


OBSERVATION_SCHEMA_VERSION = 44
OBSERVATION_KIND = "fe8-selected-text-unit-observation"
EVENT_SLOT_QUEUE_COUNT = 30  # include/event.h: EVENT_SLOT_QUEUE_COUNT = 0x1E
_UNKNOWN_QUEUE_TAG = "__unknown_queue__"
_SYM_SLOT_TAG = "__sym_slot__"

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

# MenuItemDef.onDraw callbacks that interpret nameMsgId/helpMsgId as ExpansionMsgId,
# not gameplay MSG_* indices (src/bmmenu.c, src/debugtools_tools.c, src/debugtools_registry.c).
_EXPANSION_MENU_DRAW_FUNCS: frozenset[str] = frozenset((
    "ExpansionMapMenuItem_Draw",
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
_ADDR_TAKEN_IDENT_RE = re.compile(r"&\s*(?:\(\s*)*([A-Za-z_]\w*)\b")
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
_SIZEOF_SIMPLE_RE = re.compile(r"\bsizeof\s*\([^()]*\)")
_IDENT_TOKEN_RE = re.compile(r"(?<![.>\w])([A-Za-z_]\w*)\b")
_BARE_NONCALL_IDENT_RE = re.compile(r"(?<![.\w>])\b([A-Za-z_]\w*)\b(?!\s*\()")
_SCALAR_LABEL_DEF_RE = re.compile(
    r"(?:^|[;{}]\s*)(<[^>]+>|[A-Za-z_]\w*)\s*:(?!:)",
    re.MULTILINE,
)
_GOTO_LABEL_RE = re.compile(r"\bgoto\s+(<[^>]+>|[A-Za-z_]\w*)\s*;")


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
        elif (
            argument in ("-MMD", "-MD", "-MP", "-g", "-g0", "-g1", "-g2", "-g3")
            or argument.startswith(("-ggdb", "-gdwarf"))
        ):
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
    plus = re.search(r"DW_OP_plus_uconst:\s*(\d+)", raw)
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
    if re.fullmatch(r"-?\d+", token):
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
        for index in range(max(0, total_elems)):
            elem_off = base_offset + index * elem_size
            if elem_off + elem_size > max_bytes:
                break
            _collect_struct_fields(
                dies, elem_type_off, raw, rel_offsets, elem_off, symbol, out_fields,
                max_bytes=elem_off + elem_size,
                array_index=index,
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
    item_number_value: int | None = None
    if struct_name == "ItemData":
        for child_off in die["children"]:
            child = dies[child_off]
            if child["tag"] != "DW_TAG_member" or "DW_AT_bit_size" in child["attrs"]:
                continue
            if _die_name(dies, child) != "number":
                continue
            m_off_raw = child["attrs"].get("DW_AT_data_member_location")
            m_off = _parse_dwarf_int(m_off_raw) if m_off_raw is not None else 0
            spec = _scalar_int_spec(dies, _die_ref(child, "DW_AT_type"))
            if m_off is not None and spec is not None:
                abs_m = base_offset + m_off
                if abs_m + spec[0] <= max_bytes and not _has_reloc(rel_offsets, abs_m, spec[0]):
                    item_number_value = _read_int(raw, abs_m, spec[0], spec[1])
            break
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
            _collect_struct_fields(
                dies, member_type_off, raw, rel_offsets, abs_off, symbol, out_fields,
                max_bytes=abs_off + member_size,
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
    if not isinstance(v1, int) or not isinstance(v2, int) or v1 == _WIDENED_SLOT or v2 == _WIDENED_SLOT:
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


def _slot_get(slots: tuple[tuple[int, int], ...], idx: int) -> int | None:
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


def _eval_event_slot_op(sub: int, v1: Any, v2: Any) -> int | None:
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
    strict_unknown_queue: bool = True,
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

    # Compute exact live slots feeding message/portrait consumers (slots 2/3 and any
    # transitive EV_CMD_SLOT_OP inputs) across all scripts reachable from root_symbol.
    reachable_scripts: set[tuple[int, str]] = set()
    rstack = [(root_unit, root_symbol)]
    while rstack:
        runit, rsym = rstack.pop()
        if (runit, rsym) in reachable_scripts:
            continue
        reachable_scripts.add((runit, rsym))
        for rinst in _get_ir(runit, rsym)["insts"]:
            if rinst[0] in (0x05, 0x0A, 0x0B) and rinst[5]:
                rcallee = _resolve_call_target(runit, rinst[5])
                if rcallee is not None and rcallee not in reachable_scripts:
                    rstack.append(rcallee)

    has_dequeue = any(
        rinst[0] == 0x07 and rinst[1] == 2
        for runit, rsym in reachable_scripts
        for rinst in _get_ir(runit, rsym)["insts"]
    )
    live_set: set[int] = {2, 3}
    if has_dequeue:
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
    track_queue = has_dequeue or (0xD in live_slots)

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
                        if rsub == 0 and has_dequeue and out_q and rarg0 in live_slots:
                            out_s.add(rarg0)
                        elif rsub == 1 and has_dequeue and out_q and 1 in live_slots:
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
    #         cont, skipped, active_mode, text_mode, slots, queue, queued_calls)
    # Each call_stack frame records (ret_unit, ret_sym, ret_pc, ret_entry_pc, active_callee_key)
    # where active_callee_key = (callee_unit, callee_sym, slot2_sym_or_None) so higher-order
    # trampolines like EventScr_CallOnTutorialMode(A) -> A -> EventScr_CallOnTutorialMode(B)
    # are permitted while true direct or indirect recursion fails closed.
    initial = (
        root_unit, root_symbol, 0, 0, (), None, None, 0, False,
        int(EventTextMode.TALK), int(EventTextMode.TALK), (), (), (),
    )
    stack = [initial]
    visited: set[tuple[Any, ...]] = set()
    messages: set[tuple[str, int, bool]] = set()
    portraits: set[tuple[str, int, int]] = set()
    continuations_found: set[tuple[int, str, int, bool, int]] = set()
    # Loop-header value history (applied ONLY on backward edges so finite acyclic branches
    # preserve every value without loss; widened loop slots fail closed if consumed).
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
        tid: int | None, kind: str | None, cont: int, skipped: bool, mode: int
    ) -> None:
        # Unresolved dynamic operands already leave target_id=None; resolved slot values
        # in 0x8000..0xFFFE are real active message IDs when MSG_COUNT > 0x8000.
        if tid is not None and kind is not None:
            continuations_found.add((tid, kind, cont, skipped, mode))

    def _exit_or_next_queued(
        tid: int | None,
        kind: str | None,
        c_cnt: int,
        sk: bool,
        a_mode: int,
        t_mode: int,
        sl: tuple[tuple[int, Any], ...],
        q_vals: tuple[Any, ...],
        q_calls: tuple[tuple[int, str, int], ...],
    ) -> None:
        _emit_continuation(tid, kind, c_cnt, sk, t_mode)
        if q_calls:
            q_unit, q_sym, q_entry = q_calls[0]
            # CallNextQueuedEvent -> EventEngine_Create resets activeTextType to TALK
            # while preserving shared gEventSlots and gEventSlotQueue (src/event.c:228-268).
            stack.append((
                q_unit, q_sym, q_entry, q_entry, (), None, None, 0, False,
                int(EventTextMode.TALK), int(EventTextMode.TALK), sl, q_vals, q_calls[1:],
            ))

    while stack:
        raw_state = stack.pop()
        p_slots, p_queue = _prune_state_live(
            raw_state[0], raw_state[1], raw_state[2], raw_state[11], raw_state[12]
        )
        state = (*raw_state[:11], p_slots, p_queue, raw_state[13])
        if state in visited:
            continue
        visited.add(state)
        (
            cur_unit, cur_sym, pc, cur_entry_pc, call_stack, target_id, start_kind, cont, skipped,
            active_mode, text_mode, slots, queue, queued_calls,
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
                    cont, skipped, active_mode, text_mode, slots, queue, queued_calls,
                ))
            else:
                _exit_or_next_queued(
                    target_id, start_kind, cont, skipped, active_mode, text_mode,
                    slots, queue, queued_calls,
                )
            continue

        raw_inst = insts[pc]
        cmd, sub, arg0, extra0, has_rel, call_target = raw_inst[:6]
        call_entry_off = raw_inst[6] if len(raw_inst) > 6 else 0
        next_slots = slots
        next_queue = queue
        next_queued = queued_calls
        slot1 = _slot_get(slots, 1)
        slot2 = _slot_get(slots, 2)
        slot3 = _slot_get(slots, 3)

        if cmd in _SLOT_C_WRITE_CMDS or (cmd in (0x0F, 0x3C) and sub == 0):
            next_slots = _slot_set(next_slots, 0xC, None, live_slots=live_slots)
        if cmd in _SLOT_D_WRITE_CMDS:
            next_slots = _slot_set(next_slots, 0xD, None, live_slots=live_slots)

        def _reconcile_queue_slot_d(cur_q: tuple[Any, ...], new_len: Any) -> tuple[Any, ...]:
            if not track_queue:
                return ()
            if isinstance(new_len, int) and new_len != _WIDENED_SLOT:
                n = new_len & 0xFFFFFFFF
                if n == 0:
                    return ()
                if cur_q and isinstance(cur_q[0], tuple) and cur_q[0][0] == _UNKNOWN_QUEUE_TAG:
                    return cur_q
                if n <= len(cur_q):
                    return cur_q[:n]
            return ((_UNKNOWN_QUEUE_TAG, "EVT_SLOT_D"),)

        if cmd == 0x05:  # EV_CMD_SVAL
            if has_rel and call_target:
                val: Any = (_SYM_SLOT_TAG, call_target, call_entry_off)
            elif has_rel or extra0 is None:
                val = None
            else:
                val = extra0
            next_slots = _slot_set(next_slots, arg0, val, live_slots=live_slots)
            if arg0 == 0xD:
                next_queue = _reconcile_queue_slot_d(queue, val)
        elif cmd == 0x06:  # EV_CMD_SLOT_OP (dest=arg0&F, src1=(arg0>>4)&F, src2=(arg0>>8)&F)
            dest_slot = arg0 & 0xF
            src1 = (arg0 >> 4) & 0xF
            src2 = (arg0 >> 8) & 0xF
            v1 = _slot_get(slots, src1)
            v2 = _slot_get(slots, src2)
            if (isinstance(v1, tuple) and v1[0] == _UNKNOWN_QUEUE_TAG) or (
                isinstance(v2, tuple) and v2[0] == _UNKNOWN_QUEUE_TAG
            ):
                op_res: Any = v1 if isinstance(v1, tuple) else v2
            else:
                op_res = _eval_event_slot_op(sub, v1, v2)
            next_slots = _slot_set(next_slots, dest_slot, op_res, live_slots=live_slots)
            if dest_slot == 0xD:
                next_queue = _reconcile_queue_slot_d(queue, op_res)
        elif cmd == 0x07:  # Event07_SlotQueueOperations (src/eventscr.c:216-247)
            if track_queue:
                is_unknown_q = bool(
                    queue and isinstance(queue[0], tuple) and queue[0][0] == _UNKNOWN_QUEUE_TAG
                )
                if sub == 0:  # SENQUEUE(slot)
                    pushed = _slot_get(slots, arg0) if has_dequeue else 0
                    if not is_unknown_q and len(queue) < EVENT_SLOT_QUEUE_COUNT:
                        next_queue = (*queue, pushed)
                    elif is_unknown_q:
                        next_queue = queue
                    next_slots = _slot_set(
                        next_slots, 0xD, None if is_unknown_q else len(next_queue),
                        live_slots=live_slots,
                    )
                elif sub == 1:  # SENQUEUE1 / SAVETOQUEUE
                    pushed1 = slot1 if has_dequeue else 0
                    if not is_unknown_q and len(queue) < EVENT_SLOT_QUEUE_COUNT:
                        next_queue = (*queue, pushed1)
                    elif is_unknown_q:
                        next_queue = queue
                    next_slots = _slot_set(
                        next_slots, 0xD, None if is_unknown_q else len(next_queue),
                        live_slots=live_slots,
                    )
                elif sub == 2:  # SDEQUEUE(slot)
                    if is_unknown_q:
                        popped: Any = queue[0]
                        next_queue = queue
                    elif queue:
                        popped = queue[0]
                        next_queue = queue[1:]
                    else:
                        popped = 0
                        next_queue = ()
                    next_slots = _slot_set(next_slots, arg0, popped, live_slots=live_slots)
                    next_slots = _slot_set(
                        next_slots, 0xD, None if is_unknown_q else len(next_queue),
                        live_slots=live_slots,
                    )
            elif sub == 2:
                next_slots = _slot_set(next_slots, arg0, None, live_slots=live_slots)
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
            # only fall back to stock summaries when no compiled definition exists in the build.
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
                    active_mode, text_mode, next_slots, next_queue, next_queued,
                ))
                continue
            if eff_call_entry_off and eff_call_target:
                raise CompiledInputError(
                    f"event {cur_sym}: CALL target {eff_call_target}+{eff_call_entry_off} "
                    "has an unresolvable nonzero entry offset"
                )
            if eff_call_target == "Event_TextWithBG":
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                target_id, start_kind, cont, skipped = None, None, 0, False
                active_mode = int(EventTextMode.TALK)
                if slot3 == _WIDENED_SLOT:
                    raise CompiledInputError(
                        f"event {root_symbol}: Text_BG slot 3 operand widened across loop bound "
                        "and cannot be statically admitted"
                    )
                if isinstance(slot3, tuple) and slot3[0] == _UNKNOWN_QUEUE_TAG:
                    if strict_unknown_queue or not (len(slot3) >= 3 and slot3[2]):
                        raise CompiledInputError(
                            f"event {root_symbol}: Text_BG consumes event queue after "
                            f"unreconstructable queue mutation ({slot3[1] or '<unknown>'})"
                        )
                if isinstance(slot3, int):
                    slot3_id = slot3 & 0xFFFF
                    if slot3_id != 0:
                        messages.add(("Text_BG", slot3_id, False))
                        _emit_continuation(slot3_id, "Text_BG", 0, False, int(EventTextMode.TALK))
                next_slots = _slot_set(next_slots, 2, slot3, live_slots=live_slots)
            elif eff_call_target == "EventScr_SetBackground":
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                target_id, start_kind, cont, skipped = None, None, 0, False
                active_mode = int(EventTextMode.TALK_WITHOUT_PORTRAITS)
            elif eff_call_target == "EventScr_TextShowWithFadeIn":
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                target_id, start_kind, cont, skipped = None, None, 0, False
                active_mode = int(EventTextMode.TALK)
            else:
                next_slots = ()
                if track_queue:
                    next_queue = ((_UNKNOWN_QUEUE_TAG, eff_call_target, True),)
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
        elif cmd == 0x0D:  # ASMC (0x0B ENQUEUE_CALL only queues an event without altering slots)
            next_slots = ()
            if track_queue:
                next_queue = ((_UNKNOWN_QUEUE_TAG, call_target),)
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
                    if dynamic:
                        if slot2 == _WIDENED_SLOT:
                            raise CompiledInputError(
                                f"event {root_symbol}: {kind} slot 2 operand widened across loop bound "
                                "and cannot be statically admitted"
                            )
                        if isinstance(slot2, tuple) and slot2[0] == _UNKNOWN_QUEUE_TAG:
                            if strict_unknown_queue or not (len(slot2) >= 3 and slot2[2]):
                                raise CompiledInputError(
                                    f"event {root_symbol}: {kind} consumes event queue after "
                                    f"unreconstructable queue mutation ({slot2[1] or '<unknown>'})"
                                )
                        if isinstance(slot2, int):
                            # Event1B_TEXTSHOW narrows gEventSlots[2] to unsigned 16-bit (src/eventscr.c:1030).
                            resolved_id = slot2 & 0xFFFF
                            dynamic = False
                    if not dynamic and resolved_id == 0:
                        # Slot-resolved 0 is also a no-op preserving the active continuation.
                        pass
                    else:
                        _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                        messages.add((kind, resolved_id, dynamic))
                        target_id = resolved_id if not dynamic else None
                        start_kind = kind if target_id is not None else None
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
                    if strict_unknown_queue or not (len(slot2) >= 3 and slot2[2]):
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
                if dynamic:
                    if slot2 == _WIDENED_SLOT:
                        raise CompiledInputError(
                            f"event {root_symbol}: {kind} slot 2 operand widened across loop bound "
                            "and cannot be statically admitted"
                        )
                    if isinstance(slot2, tuple) and slot2[0] == _UNKNOWN_QUEUE_TAG:
                        if strict_unknown_queue or not (len(slot2) >= 3 and slot2[2]):
                            raise CompiledInputError(
                                f"event {root_symbol}: {kind} consumes event queue after "
                                f"unreconstructable queue mutation ({slot2[1] or '<unknown>'})"
                            )
                    if isinstance(slot2, int):
                        # Event3A_DisplayPopup stores gEventSlots[2] in `s16 textId` (src/eventscr.c:3715).
                        raw16 = slot2 & 0xFFFF
                        resolved_id = raw16 - 0x10000 if (raw16 & 0x8000) else raw16
                        dynamic = False
                if resolved_id != 0:
                    messages.add((kind, resolved_id, dynamic))
        elif cmd == 0xC6:  # EV_CMD_WM_TEXT
            if extra0 is not None and not has_rel:
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                val = (extra0 & 0xFFFF) | ((extra0 >> 16) & 0xFFFF)
                messages.add(("WM_TEXT", val, False))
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
                    cont, skipped, active_mode, text_mode, next_slots, next_queue, next_queued,
                ))
            else:
                _exit_or_next_queued(
                    target_id, start_kind, cont, skipped, active_mode, text_mode,
                    next_slots, next_queue, next_queued,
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
                    cont, skipped, active_mode, text_mode, edge_slots, next_queue, next_queued,
                ))
            else:
                _exit_or_next_queued(
                    target_id, start_kind, cont, skipped, active_mode, text_mode,
                    next_slots, next_queue, next_queued,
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
                    active_mode, text_mode, edge_slots, next_queue, next_queued,
                ))
            if known_branch is not True:
                stack.append((
                    cur_unit, cur_sym, pc + 1, cur_entry_pc, call_stack, target_id, start_kind,
                    cont, skipped or (taken_skip is False),
                    active_mode, text_mode, next_slots, next_queue, next_queued,
                ))
            continue

        stack.append((
            cur_unit, cur_sym, pc + 1, cur_entry_pc, call_stack, target_id, start_kind, cont,
            skipped, active_mode, text_mode, next_slots, next_queue, next_queued,
        ))

    return (
        [
            {"symbol": root_symbol, "kind": k, "target_id": tid, "dynamic": dyn}
            for k, tid, dyn in sorted(messages)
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
        [
            {
                "symbol": root_symbol,
                "target_id": tid,
                "start_kind": k,
                "continuation_count": c,
                "dialogue_skipped": sk,
                "text_mode": m,
            }
            for tid, k, c, sk, m in sorted(continuations_found)
        ],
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
    for m in re.finditer(r"(?<![=!<>.\w>])([A-Za-z_]\w*)\s*=(?!=)", masked_text):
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

    def _emit_scalar_field_expr(label: str, field_name: str, expr_text: str) -> None:
        if on_field_expr is not None:
            on_field_expr(label, field_name, expr_text)
            return
        cleaned, rhs_casts, rhs_unres = _strip_tree_casts_checked(
            expr_text, plain_char_signed=plain_char_signed
        )
        ternary = _split_top_level_ternary(cleaned)
        if ternary is not None:
            _emit_scalar_field_expr(label, field_name, ternary[0])
            _emit_scalar_field_expr(label, field_name, ternary[1])
            return
        if not rhs_unres and _INT_LITERAL_RE.fullmatch(cleaned):
            out_fields.append({
                "symbol": f"<local:{vname}>",
                "struct": label,
                "field": field_name,
                "value": _apply_c_int_casts(int(cleaned, 0), rhs_casts),
            })
        else:
            out_fields.append({
                "symbol": f"<local:{vname}>",
                "struct": label,
                "field": field_name,
                "value": -1,
                "unresolved_mutation": expr_text.strip(),
            })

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

    def _emit_zero_struct(skey: str | None, visited: frozenset[str]) -> None:
        if skey is None or skey in visited:
            return
        s_label = (display_names or {}).get(skey, skey)
        if s_label == "PopupInstruction":
            # Zero-initialized PopupInstruction has opcode == 0 (POPUP_OP_END != POPUP_OP_MSG).
            return
        next_visited = visited | {skey}
        for mname, child_info in ordered_members.get(skey, ()):
            if child_info is not None:
                child_struct, child_is_arr = child_info
                child_dims = (member_struct_dims or {}).get(
                    (skey, mname), ((None,) if child_is_arr else ())
                )
                _emit_zero_aggregate(child_struct, child_dims, next_visited)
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
                    _emit_scalar_field_expr(s_label, mname, "0")

    def _emit_zero_aggregate(
        skey: str | None,
        agg_dims: Sequence[int | None],
        visited: frozenset[str],
    ) -> None:
        if agg_dims:
            if all(d is not None and d > 0 for d in agg_dims):
                _emit_zero_struct(skey, visited)
            return
        _emit_zero_struct(skey, visited)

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

    def _recurse(sub_body: str, sub_struct: str | None, sub_dims: Sequence[int | None]) -> None:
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
            if rm:
                lo = _parse_desig_int(rm.group(1))
                hi = _parse_desig_int(rm.group(2))
                val_item = rm.group(3).strip()
                if lo is not None and hi is not None and hi >= lo:
                    initialized_indices.update(range(lo, hi + 1))
                    next_idx = hi + 1
                else:
                    initialized_indices.add(next_idx)
                    next_idx += 1
            else:
                sm = _ARR_SINGLE_DESIG_RE.match(item)
                if sm:
                    idx_v = _parse_desig_int(sm.group(1))
                    if idx_v is None:
                        idx_v = next_idx
                    val_item = sm.group(2).strip()
                    initialized_indices.add(idx_v)
                    next_idx = idx_v + 1
                else:
                    val_item = item
                    initialized_indices.add(next_idx)
                    next_idx += 1
            if val_item.startswith("{") and val_item.endswith("}"):
                _recurse(val_item, struct_name, rest_dims)
            else:
                _recurse("{" + val_item + "}", struct_name, rest_dims)
        has_omitted = False
        if outer_dim is not None:
            if outer_dim > 0:
                in_bounds = {i for i in initialized_indices if 0 <= i < outer_dim}
                has_omitted = len(in_bounds) < outer_dim
        elif initialized_indices:
            inferred = max(initialized_indices) + 1
            in_bounds = {i for i in initialized_indices if 0 <= i < inferred}
            has_omitted = len(in_bounds) < inferred
        if has_omitted:
            _emit_zero_aggregate(struct_name, rest_dims, _visited_zero_types)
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
                _recurse(rhs, child_struct, child_dims)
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
            _recurse("{" + rhs + "}", child_struct, child_dims)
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
                        _recurse(rhs, anon_tkey, anon_dims)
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
                    _emit_zero_aggregate(child_struct, child_dims, next_visited)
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
    r"\b([A-Za-z_]\w*(?:(?:\s*\[[^\]]+\])*\s*\.\s*[A-Za-z_]\w*)*)\s*((?:\[[^\]]+\])+)\s*=(?!=)\s*([^;]+);"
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
    r"(?:\+\+|--|&)\s*\b([A-Za-z_]\w*(?:(?:\s*\[[^\]]+\])*\s*\.\s*[A-Za-z_]\w*)*)\s*\["
    r"|\b([A-Za-z_]\w*(?:(?:\s*\[[^\]]+\])*\s*\.\s*[A-Za-z_]\w*)*)\s*(?:\[[^\]]+\])+\s*(?:\+\+|--|[+\-*/%&|^]=|<<=|>>=)"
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
    for m in _ADDR_TAKEN_IDENT_RE.finditer(text):
        if not _is_unary_amp_at(text, m.start()):
            continue
        ident = m.group(1)
        if ident in _C_KEYWORDS:
            continue
        if not allow_member_or_sub:
            tail = text[m.end() :].lstrip()
            if tail.startswith((".", "->", "[")):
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
    r"^\s*(?P<ptype>(?:(?:const|volatile|register|static|restrict|unsigned|signed|short|long|struct\s+[A-Za-z_]\w*|union\s+[A-Za-z_]\w*|enum\s+[A-Za-z_]\w*)\s+)*"
    r"[A-Za-z_]\w*(?:\s*\*)+)\s*(?:(?:const|volatile|restrict)\s+)*(?P<name>[A-Za-z_]\w*)\s*(?:=(?!=)\s*(?P<rhs>[^;]+))?;"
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
    r"(?:\(\s*([A-Za-z_]\w*)\s*[+-][^)]*\)|\b([A-Za-z_]\w*))"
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
    func_param_names: Mapping[str, set[str]] | None = None,
    file_scope_var_names: frozenset[str] | set[str] | None = None,
    func_return_struct_types: Mapping[str, str] | None = None,
    dwarf_var_array_specs: Mapping[tuple[str | None, str], tuple[int, tuple[int, ...]] | None] | None = None,
    dwarf_member_array_specs: Mapping[tuple[str, str], tuple[int, tuple[int, ...]]] | None = None,
    local_defined_functions: frozenset[str] | set[str] | None = None,
    nonnull_local_ptr_arrays: frozenset[str] | set[str] | None = None,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, list[int]],
    list[str],
    list[str],
    list[dict[str, Any]],
]:
    direct_calls: list[dict[str, Any]] = []
    shop_calls: list[dict[str, Any]] = []
    array_call_refs: list[dict[str, Any]] = []
    field_table_refs: list[dict[str, Any]] = []
    local_fields: list[dict[str, Any]] = []
    local_integer_arrays: dict[str, list[int]] = {}
    unresolved_local_arrays: set[str] = set()
    escaped_global_idents: set[str] = set()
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

    for block in func_blocks[1:]:
        first_line = block.split("\n", 1)[0]
        fn_match = re.match(r"([A-Za-z_]\w*)", first_line)
        caller_fn = fn_match.group(1) if fn_match else "<anon>"
        typedef_int_specs = _typedef_specs_for_fn(caller_fn)

        # Mask C string/char literal contents with same-length spaces so regex scans
        # ignore call-looking text inside quoted strings while preserving exact offsets.
        masked_block = _mask_c_string_literals(block)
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
                scan_text = _SIZEOF_SIMPLE_RE.sub(" ", masked_text)
                for im in _IDENT_TOKEN_RE.finditer(scan_text):
                    ident = im.group(1)
                    if ident in _C_KEYWORDS:
                        continue
                    tail = scan_text[im.end() :].lstrip()
                    if tail.startswith(("[", "(", ":", ".", "->")):
                        continue
                    # Skip type-name tokens in declarations like `u16 *p` or `(u16 *)`.
                    if re.match(r"^\*+\s*[A-Za-z_)]", tail):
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
                    m_sym = re.match(r"([A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*)*)\s*\[", operand_text[idx_pos:])
                    if m_sym:
                        sym = re.sub(r"\s+", "", m_sym.group(1))
                        sub_pos = idx_pos + m_sym.end() - 1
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
        for _lm in _SCALAR_LABEL_DEF_RE.finditer(masked_block):
            _ln = _lm.group(1)
            if _ln != "default" and _ln not in _sc_label_pos:
                _sc_label_pos[_ln] = _lm.start(1)
        for _gm in _GOTO_LABEL_RE.finditer(masked_block):
            _lp = _sc_label_pos.get(_gm.group(1))
            if _lp is not None and _lp < _gm.start():
                scalar_loop_intervals.append((_lp, _gm.end()))
        for _sc_open, _sc_close in scopes:
            _pre = masked_block[max(0, _sc_open - 120) : _sc_open].rstrip()
            if re.search(r"\bdo$", _pre):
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
                    after = masked_block[sc[1] + 1 : use_pos]
                    else_m = re.match(r"^\s*else\b", after)
                    if else_m:
                        else_end = sc[1] + 1 + else_m.end()
                        rest_after = masked_block[else_end:]
                        lb = re.match(r"^\s*\{", rest_after)
                        if lb:
                            else_open = else_end + lb.end() - 1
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
            if re.search(r"\b(?:if|else|for|while|do|switch|sizeof)\b|\?|&&|\|\|", prefix):
                return False
            between = masked_block[ev_pos:target_pos]
            if re.search(r"(?:^|[;{}]\s*)(?:<[^>]+>|[A-Za-z_]\w*)\s*:(?!:)", between, re.MULTILINE):
                return False
            if re.search(r"\b(?:case|default)\b", between):
                return False
            if re.search(r"\b(?:case|default)\b", prefix):
                if re.search(r"\b(?:break|return|goto)\b", between):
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
        # scalar_table_origins are populated (4924412739).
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
                    on_field_expr=lambda lbl, fn, expr, _ok=owner_key, _ip=init_pos: _record_field_value_expr(
                        f"<local:{_ok}>", lbl, fn, expr, _ip, strict_unresolved=True
                    ),
                )

        # Process member-chain assignments (`proc->mid = ids[i]`, `row.msgId = ...`, 4924412768).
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
                owner_sym_label = _local_owner_sym(vname, assign_pos)
                if assign_op != "=":
                    local_fields.append({
                        "symbol": owner_sym_label,
                        "struct": struct_label,
                        "field": fname,
                        "value": -1,
                        "unresolved_mutation": full_stmt,
                    })
                    continue
                _record_field_value_expr(
                    owner_sym_label,
                    struct_label,
                    fname,
                    rhs,
                    assign_pos,
                    strict_unresolved=is_local_struct_var,
                    unresolved_label=full_stmt,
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

            call_pos = match.start()
            call_enclosing = _enclosing_scopes(scopes, call_pos)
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
                        shop_calls.append({"function": func_name, "base_value": val})
                    else:
                        dc_entry: dict[str, Any] = {
                            "function": func_name, "arg_index": arg_index, "value": val,
                        }
                        _apply_call_transform_flags(dc_entry)
                        direct_calls.append(dc_entry)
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
                        if p_spec is not None and not is_direct:
                            ref_entry["ptr_elem_spec"] = [p_spec[0], p_spec[1]]
                        if base_casts:
                            ref_entry["base_casts"] = base_casts
                        if eff_outer_casts:
                            ref_entry["casts"] = eff_outer_casts
                        if sentinels:
                            ref_entry["guarded_sentinels"] = sentinels
                        _apply_call_transform_flags(ref_entry)
                        array_call_refs.append(ref_entry)
                else:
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
                                shop_calls.append({"function": func_name, "base_value": eff_cv})
                            else:
                                sc_entry: dict[str, Any] = {
                                    "function": func_name, "arg_index": arg_index, "value": eff_cv,
                                }
                                _apply_call_transform_flags(sc_entry)
                                direct_calls.append(sc_entry)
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

    # Deduplicate local_fields preserving order (GCC prints declarations twice in -tree-original).
    dedup_local: list[dict[str, Any]] = []
    seen_local: set[tuple[str, str, str, int, str | None]] = set()
    for item in local_fields:
        sig = (
            item["symbol"],
            item["struct"],
            item["field"],
            item["value"],
            item.get("unresolved_mutation"),
        )
        if sig not in seen_local:
            seen_local.add(sig)
            dedup_local.append(item)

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
        dedup_field_table_refs,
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


_STEP2_OBSERVATION_KEY_TYPES: dict[str, type] = {
    "direct_calls": list,
    "shop_calls": list,
    "array_call_refs": list,
    "field_table_refs": list,
    "integer_arrays": dict,
    "local_integer_arrays": dict,
    "unresolved_local_arrays": list,
    "local_defined_functions": list,
    "global_defined_functions": list,
    "global_symbol_bindings": dict,
    "global_integer_arrays": dict,
    "integer_scalars": dict,
    "global_integer_scalars": dict,
    "global_array_elem_specs": dict,
    "global_array_buffer_specs": dict,
    "mutable_global_arrays": list,
    "mutable_global_scalars": list,
    "escaped_globals": list,
    "data_escaped_globals": list,
    "struct_scalar_edges": list,
    "non_readonly_struct_holders": list,
    "static_written_symbols": list,
    "incbin_stubbed_arrays": list,
    "global_incbin_stubbed_arrays": list,
    "relocated_integer_arrays": list,
    "global_relocated_integer_arrays": list,
    "incbin_typed_consumers": list,
    "retained_fields": list,
    "event_messages": list,
    "event_portraits": list,
    "event_continuations": list,
    "event_script_ir": dict,
    "global_event_script_names": list,
    "external_call_event_roots": list,
    "local_non_call_referenced_events": list,
    "external_non_call_referenced_events": list,
}
_STEP2_OBSERVATION_KEYS: frozenset[str] = frozenset(_STEP2_OBSERVATION_KEY_TYPES)


def _step2_body_digest(step2: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(step2, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


@lru_cache(maxsize=1)
def _analyzer_sources_digest() -> str:
    """Hash analyzer implementation files so any logic edit invalidates Step-2 cache entries."""
    here = Path(__file__).resolve().parent
    h = hashlib.sha256()
    for rel in (
        here / "compiled_inputs.py",
        here / "control_streams.py",
        here / "model.py",
        here / "constants.py",
        here.parent / "game_locales" / "coverage.py",
    ):
        h.update(rel.name.encode("utf-8"))
        h.update(b"\0")
        h.update(rel.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def _resolve_step2_cache_dir(source_root: Path) -> Path | None:
    env_val = os.environ.get("FE8_TEXTOBS_CACHE_DIR")
    if env_val is not None:
        stripped = env_val.strip()
        if not stripped or stripped.lower() in ("0", "off", "false", "none"):
            return None
        return Path(stripped)
    return source_root / "build" / ".textobs-step2-cache"


def _executable_identity(token: str, *, source_root: Path) -> list[Any] | None:
    candidate = Path(token)
    if candidate.is_absolute() or os.sep in token or (os.altsep and os.altsep in token):
        resolved = candidate if candidate.is_absolute() else (source_root / candidate)
    else:
        found = shutil.which(token)
        if not found:
            return None
        resolved = Path(found)
    try:
        real = resolved.resolve(strict=True)
        st = real.stat()
    except OSError:
        return None
    identity: list[Any] = [str(real), st.st_size, st.st_mtime_ns]
    if st.st_size <= 65536:
        try:
            identity.append(hashlib.sha256(real.read_bytes()).hexdigest())
        except OSError:
            return None
    return identity


def _compute_step2_cache_key(
    *,
    raw_preprocessed_bytes: bytes | None = None,
    raw_preprocessed_sha256: str | None = None,
    step2_cmd: Sequence[str],
    pre_path: Path,
    obj_path: Path,
    dump_path: Path,
    readelf: str,
    logical_source: str,
    source_root: Path,
    char_sign_flags: Sequence[str],
) -> str | None:
    if not step2_cmd:
        return None
    cc_id = _executable_identity(step2_cmd[0], source_root=source_root)
    readelf_id = _executable_identity(readelf, source_root=source_root)
    if cc_id is None or readelf_id is None:
        return None
    pre_sha = (
        raw_preprocessed_sha256
        if raw_preprocessed_sha256 is not None
        else hashlib.sha256(raw_preprocessed_bytes or b"").hexdigest()
    )
    pre_s, obj_s, dump_s = str(pre_path), str(obj_path), str(dump_path)
    norm_cmd = [
        arg.replace(pre_s, "<PRE>").replace(obj_s, "<OBJ>").replace(dump_s, "<DUMP>")
        for arg in step2_cmd
    ]
    payload = {
        "schema_version": OBSERVATION_SCHEMA_VERSION,
        "analyzer_sha256": _analyzer_sources_digest(),
        "source_root": str(source_root.resolve()),
        "logical_source": logical_source,
        "cc": cc_id,
        "readelf": readelf_id,
        "cmd": norm_cmd,
        "char_sign_flags": list(char_sign_flags),
        "preprocessed_sha256": pre_sha,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _load_step2_cache(cache_dir: Path, key: str) -> dict[str, Any] | None:
    path = cache_dir / key[:2] / f"{key}.json"
    if not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            return None
        if doc.get("cache_key") != key or doc.get("schema_version") != OBSERVATION_SCHEMA_VERSION:
            return None
        step2 = doc.get("step2")
        if not isinstance(step2, dict) or set(step2.keys()) != _STEP2_OBSERVATION_KEYS:
            return None
        for field_name, expected_type in _STEP2_OBSERVATION_KEY_TYPES.items():
            if not isinstance(step2[field_name], expected_type):
                return None
        if doc.get("step2_sha256") != _step2_body_digest(step2):
            return None
    except (OSError, ValueError, TypeError):
        return None
    return step2


_BATCH_FILE_SHA256: dict[Path, str | None] | None = None
_BATCH_DIR_DIGEST: dict[Path, str] | None = None


def _init_batch_io_cache() -> None:
    global _BATCH_FILE_SHA256, _BATCH_DIR_DIGEST
    _BATCH_FILE_SHA256 = {}
    _BATCH_DIR_DIGEST = {}


def _clear_batch_io_cache() -> None:
    global _BATCH_FILE_SHA256, _BATCH_DIR_DIGEST
    _BATCH_FILE_SHA256 = None
    _BATCH_DIR_DIGEST = None


def _file_sha256(path: Path) -> str | None:
    cache = _BATCH_FILE_SHA256
    if cache is not None and path in cache:
        return cache[path]
    try:
        digest: str | None = (
            hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
        )
    except OSError:
        digest = None
    if cache is not None:
        cache[path] = digest
    return digest


def _dir_listing_digest(directory: Path) -> str:
    cache = _BATCH_DIR_DIGEST
    if cache is not None and directory in cache:
        return cache[directory]
    try:
        entries = sorted(os.listdir(directory))
        digest = hashlib.sha256(
            "\0".join(entries).encode("utf-8", errors="surrogateescape")
        ).hexdigest()
    except OSError:
        digest = "<missing>"
    if cache is not None:
        cache[directory] = digest
    return digest


def _is_safe_rel_subpath(rel_sub: str) -> bool:
    if not rel_sub:
        return True
    p = Path(rel_sub)
    return not p.is_absolute() and ".." not in p.parts


_UNSUPPORTED_STEP1_FLAGS: frozenset[str] = frozenset((
    "-I-",
    "-nostdinc",
    "-iprefix",
    "-iwithprefix",
    "-iwithprefixbefore",
    "-isysroot",
    "--sysroot",
    "-imacros",
    "-include",
))


def _normalize_step1_plan(
    pre_cmd: Sequence[str],
    *,
    source_root: Path,
    pre_path: Path,
    logical_source: str,
) -> tuple[str, list[Path], list[Path]] | None:
    """Build a content-safe Step-1 key and include-directory lists from pre_cmd."""
    if not pre_cmd:
        return None
    cc_id = _executable_identity(pre_cmd[0], source_root=source_root)
    if cc_id is None:
        return None
    resolved_root = source_root.resolve()
    build_root = resolved_root / "build"
    cc_prefix = Path(cc_id[0]).resolve().parent.parent
    pre_s = str(pre_path)

    norm_cmd: list[str] = []
    build_inc_dirs: list[Path] = []
    static_inc_dirs: list[Path] = []
    input_source_dir: Path | None = None

    def register_inc_dir(raw_dir: str, *, is_system: bool = False) -> str | None:
        p = Path(raw_dir)
        abs_p = (p if p.is_absolute() else (resolved_root / p)).resolve()
        if is_system:
            # -MMD omits -isystem headers from the depfile; only cache standard
            # toolchain/OS system include dirs outside source_root/build_root.
            try:
                abs_p.relative_to(resolved_root)
                return None
            except ValueError:
                pass
            allowed_sys = False
            for sys_root in (Path("/usr"), cc_prefix):
                try:
                    abs_p.relative_to(sys_root)
                    allowed_sys = True
                    break
                except ValueError:
                    continue
            if not allowed_sys:
                return None
        try:
            abs_p.relative_to(build_root)
            is_build_dir = True
        except ValueError:
            is_build_dir = False
        if is_build_dir:
            if abs_p not in build_inc_dirs:
                build_inc_dirs.append(abs_p)
            return f"<BUILD_INC_{build_inc_dirs.index(abs_p)}>"
        if abs_p not in static_inc_dirs:
            static_inc_dirs.append(abs_p)
        return raw_dir

    it = iter(pre_cmd)
    for arg in it:
        if arg in _UNSUPPORTED_STEP1_FLAGS or arg.startswith(
            ("--sysroot=", "-isysroot", "-iprefix", "-iwithprefix")
        ):
            return None
        if arg in ("-MF", "-MQ", "-MT"):
            next(it, None)
            continue
        if arg in ("-MMD", "-MD", "-MP"):
            continue
        if arg == "-o":
            out_arg = next(it, "")
            norm_cmd.extend(["-o", "<PRE>" if out_arg == pre_s else out_arg])
            continue
        if arg == "-E":
            src_arg = next(it, "")
            norm_cmd.extend(["-E", src_arg])
            if src_arg:
                sp = Path(src_arg)
                abs_sp = (sp if sp.is_absolute() else (resolved_root / sp)).resolve()
                input_source_dir = abs_sp.parent
            continue
        if arg in ("-I", "-iquote", "-isystem", "-idirafter"):
            dir_arg = next(it, "")
            reg = register_inc_dir(dir_arg, is_system=(arg == "-isystem"))
            if reg is None:
                return None
            norm_cmd.extend([arg, reg])
            continue
        if arg.startswith(("-I", "-iquote", "-isystem", "-idirafter")):
            for pref in ("-idirafter", "-iquote", "-isystem", "-I"):
                if arg.startswith(pref) and len(arg) > len(pref):
                    reg = register_inc_dir(
                        arg[len(pref):], is_system=(pref == "-isystem")
                    )
                    if reg is None:
                        return None
                    norm_cmd.append(pref + reg)
                    break
            continue
        norm_cmd.append("<PRE>" if arg == pre_s else arg)

    if input_source_dir is not None and input_source_dir not in static_inc_dirs:
        try:
            input_source_dir.relative_to(build_root)
        except ValueError:
            static_inc_dirs.append(input_source_dir)

    payload = {
        "schema_version": OBSERVATION_SCHEMA_VERSION,
        "analyzer_sha256": _analyzer_sources_digest(),
        "source_root": str(resolved_root),
        "logical_source": logical_source,
        "cc": cc_id,
        "pre_cmd": norm_cmd,
    }
    key = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return key, build_inc_dirs, static_inc_dirs


def _resolve_checked_dir(
    spec: Sequence[Any],
    *,
    build_inc_dirs: Sequence[Path],
    source_root: Path,
) -> Path | None:
    if len(spec) != 2:
        return None
    kind, ref = spec[0], spec[1]
    if kind == "build_inc":
        if not isinstance(ref, int) or ref < 0 or ref >= len(build_inc_dirs):
            return None
        return build_inc_dirs[ref]
    if kind == "static":
        if not isinstance(ref, str):
            return None
        p = Path(ref)
        return p if p.is_absolute() else (source_root / p)
    return None


def _write_cached_depfile(depfile_path: Path, depfile_target: Path, prereqs: Sequence[str]) -> None:
    escaped_target = _escape_make_dep_token(str(depfile_target))
    escaped_prereqs = [_escape_make_dep_token(p) for p in prereqs]
    lines = [f"{escaped_target}: " + " ".join(escaped_prereqs)]
    for p in escaped_prereqs[1:]:
        lines.append(f"{p}:")
    depfile_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = depfile_path.with_name(
        f".{depfile_path.name}.{os.getpid()}.{threading.get_ident()}.tmp"
    )
    tmp.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    os.replace(tmp, depfile_path)


def _load_step1_and_step2_cache(
    cache_dir: Path,
    *,
    step1_key: str,
    build_inc_dirs: Sequence[Path],
    source_root: Path,
    step2_cmd: Sequence[str],
    pre_path: Path,
    obj_path: Path,
    dump_path: Path,
    readelf: str,
    logical_source: str,
    char_sign_flags: Sequence[str],
    depfile_path: Path | None,
    depfile_target: Path | None,
) -> dict[str, Any] | None:
    path = cache_dir / "step1" / step1_key[:2] / f"{step1_key}.json"
    if not path.is_file():
        return None
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            return None
        if doc.get("step1_key") != step1_key or doc.get("schema_version") != OBSERVATION_SCHEMA_VERSION:
            return None
        body = doc.get("body")
        if not isinstance(body, dict):
            return None
        if doc.get("step1_sha256") != _step2_body_digest(body):
            return None
        pre_sha = body.get("preprocessed_sha256")
        checked_dirs = body.get("checked_dirs")
        prereqs = body.get("prereqs")
        if (
            not isinstance(pre_sha, str)
            or not isinstance(checked_dirs, list)
            or not isinstance(prereqs, list)
            or not prereqs
        ):
            return None
    except (OSError, ValueError, TypeError):
        return None

    # 1. Verify every searched include directory (+ included subdirs) listing matches.
    for entry in checked_dirs:
        if not isinstance(entry, list) or len(entry) != 3:
            return None
        dir_spec, subdir, expected_digest = entry
        if (
            not isinstance(subdir, str)
            or not isinstance(expected_digest, str)
            or not _is_safe_rel_subpath(subdir)
        ):
            return None
        base_dir = _resolve_checked_dir(
            dir_spec, build_inc_dirs=build_inc_dirs, source_root=source_root
        )
        if base_dir is None:
            return None
        target_dir = base_dir if not subdir else (base_dir / subdir)
        if _dir_listing_digest(target_dir) != expected_digest:
            return None

    # 2. Verify every exact prerequisite file from the -MMD depfile matches SHA-256.
    resolved_prereq_tokens: list[str] = []
    for entry in prereqs:
        if not isinstance(entry, list) or len(entry) < 3:
            return None
        kind = entry[0]
        if kind == "build_inc" and len(entry) == 4:
            idx, rel_sub, expected_sha = entry[1], entry[2], entry[3]
            if (
                not isinstance(idx, int)
                or idx < 0
                or idx >= len(build_inc_dirs)
                or not isinstance(rel_sub, str)
                or not rel_sub
                or not _is_safe_rel_subpath(rel_sub)
                or not isinstance(expected_sha, str)
            ):
                return None
            fpath = build_inc_dirs[idx] / rel_sub
            token = str(fpath)
        elif kind == "path" and len(entry) == 3:
            raw_tok, expected_sha = entry[1], entry[2]
            if not isinstance(raw_tok, str) or not isinstance(expected_sha, str):
                return None
            p = Path(raw_tok)
            fpath = p if p.is_absolute() else (source_root / p)
            token = raw_tok
        else:
            return None
        actual_sha = _file_sha256(fpath)
        if actual_sha is None or actual_sha != expected_sha:
            return None
        resolved_prereq_tokens.append(token)

    # 3. Verify and load matching Step-2 entry keyed on exact preprocessed_sha256.
    step2_key = _compute_step2_cache_key(
        raw_preprocessed_sha256=pre_sha,
        step2_cmd=step2_cmd,
        pre_path=pre_path,
        obj_path=obj_path,
        dump_path=dump_path,
        readelf=readelf,
        logical_source=logical_source,
        source_root=source_root,
        char_sign_flags=char_sign_flags,
    )
    if step2_key is None:
        return None
    step2 = _load_step2_cache(cache_dir, step2_key)
    if step2 is None:
        return None
    if depfile_path is not None:
        _write_cached_depfile(
            depfile_path,
            depfile_target or pre_path,
            resolved_prereq_tokens,
        )
    return step2


def _store_step1_cache(
    cache_dir: Path,
    *,
    step1_key: str,
    raw_preprocessed_sha256: str,
    depfile_path: Path,
    build_inc_dirs: Sequence[Path],
    static_inc_dirs: Sequence[Path],
    source_root: Path,
) -> None:
    prereq_tokens = _parse_depfile_prereqs(depfile_path)
    if not prereq_tokens:
        return
    resolved_root = source_root.resolve()
    prereqs: list[list[Any]] = []
    checked_subdirs: set[str] = {""}
    extra_parent_dirs: set[Path] = set()
    for tok in prereq_tokens:
        p = Path(tok)
        abs_p = (p if p.is_absolute() else (resolved_root / p)).resolve()
        digest = _file_sha256(abs_p)
        if digest is None:
            return
        matched_build_idx: int | None = None
        matched_rel: str | None = None
        for idx, bdir in enumerate(build_inc_dirs):
            try:
                rel = abs_p.relative_to(bdir)
                matched_build_idx = idx
                matched_rel = rel.as_posix()
                parent_rel = rel.parent.as_posix()
                if parent_rel and parent_rel != ".":
                    checked_subdirs.add(parent_rel)
                break
            except ValueError:
                continue
        if matched_build_idx is not None and matched_rel is not None:
            prereqs.append(["build_inc", matched_build_idx, matched_rel, digest])
        else:
            prereqs.append(["path", tok, digest])
            under_static = False
            for sdir in static_inc_dirs:
                try:
                    rel = abs_p.relative_to(sdir)
                    under_static = True
                    parent_rel = rel.parent.as_posix()
                    if parent_rel and parent_rel != ".":
                        checked_subdirs.add(parent_rel)
                except ValueError:
                    continue
            if not under_static:
                extra_parent_dirs.add(abs_p.parent)

    checked_dirs: list[list[Any]] = []
    seen_checked: set[tuple[str, Any, str]] = set()
    sorted_subdirs = sorted(checked_subdirs)
    for idx, bdir in enumerate(build_inc_dirs):
        for sub in sorted_subdirs:
            key_c = ("build_inc", idx, sub)
            if key_c in seen_checked:
                continue
            seen_checked.add(key_c)
            tdir = bdir if not sub else (bdir / sub)
            checked_dirs.append([["build_inc", idx], sub, _dir_listing_digest(tdir)])
    for sdir in static_inc_dirs:
        for sub in sorted_subdirs:
            key_c = ("static", str(sdir), sub)
            if key_c in seen_checked:
                continue
            seen_checked.add(key_c)
            tdir = sdir if not sub else (sdir / sub)
            checked_dirs.append([["static", str(sdir)], sub, _dir_listing_digest(tdir)])
    for pdir in sorted(extra_parent_dirs):
        key_c = ("static", str(pdir), "")
        if key_c in seen_checked:
            continue
        seen_checked.add(key_c)
        checked_dirs.append([["static", str(pdir)], "", _dir_listing_digest(pdir)])

    body = {
        "preprocessed_sha256": raw_preprocessed_sha256,
        "prereqs": prereqs,
        "checked_dirs": checked_dirs,
    }
    shard = cache_dir / "step1" / step1_key[:2]
    path = shard / f"{step1_key}.json"
    tmp = shard / f".{step1_key}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        shard.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(
            {
                "step1_key": step1_key,
                "schema_version": OBSERVATION_SCHEMA_VERSION,
                "step1_sha256": _step2_body_digest(body),
                "body": body,
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        tmp.write_bytes(raw)
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def _store_step2_cache(cache_dir: Path, key: str, step2: Mapping[str, Any]) -> None:
    shard = cache_dir / key[:2]
    path = shard / f"{key}.json"
    tmp = shard / f".{key}.{os.getpid()}.{threading.get_ident()}.tmp"
    try:
        shard.mkdir(parents=True, exist_ok=True)
        step2_dict = dict(step2)
        raw = json.dumps(
            {
                "cache_key": key,
                "schema_version": OBSERVATION_SCHEMA_VERSION,
                "step2_sha256": _step2_body_digest(step2_dict),
                "step2": step2_dict,
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        tmp.write_bytes(raw)
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def _assemble_unit_observation(
    *,
    unit: CompileUnit,
    source_root: Path,
    source_override: Path | None,
    use_preprocessed: bool,
    step2: Mapping[str, Any],
) -> dict[str, Any]:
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

    result: dict[str, Any] = {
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
    }
    result.update(step2)
    return result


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
        effective_depfile = depfile_path if depfile_path is not None else (tmp / "unit.d")
        # Step 1: Preprocess with the EXACT selected flags (preserving -O2/-Os,
        # __OPTIMIZE__, __OPTIMIZE_SIZE__, __NO_INLINE__, -DNDEBUG, etc.).
        pre_cmd = _observation_preprocess_command(
            unit,
            preprocessed_output=pre_path,
            source_override=source_override,
            depfile_path=effective_depfile,
            depfile_target=depfile_target,
            generated_catalog_dir=generated_catalog_dir,
            use_preprocessed=use_preprocessed,
        )
        cmd = _observation_compile_preprocessed_command(
            unit,
            preprocessed_input=pre_path,
            object_output=obj_path,
            tree_dump_output=dump_path,
        )
        char_sign_flags = [
            flag for flag in unit.get("argv", ())
            if flag in ("-fsigned-char", "-funsigned-char")
        ]
        cache_dir = _resolve_step2_cache_dir(source_root)
        step1_plan = (
            _normalize_step1_plan(
                pre_cmd,
                source_root=source_root,
                pre_path=pre_path,
                logical_source=unit["logical_source"],
            )
            if cache_dir is not None
            else None
        )
        if cache_dir is not None and step1_plan is not None:
            s1_key, s1_build_incs, _s1_static_incs = step1_plan
            step1_hit = _load_step1_and_step2_cache(
                cache_dir,
                step1_key=s1_key,
                build_inc_dirs=s1_build_incs,
                source_root=source_root,
                step2_cmd=cmd,
                pre_path=pre_path,
                obj_path=obj_path,
                dump_path=dump_path,
                readelf=readelf,
                logical_source=unit["logical_source"],
                char_sign_flags=char_sign_flags,
                depfile_path=depfile_path,
                depfile_target=depfile_target,
            )
            if step1_hit is not None:
                return _assemble_unit_observation(
                    unit=unit,
                    source_root=source_root,
                    source_override=source_override,
                    use_preprocessed=use_preprocessed,
                    step2=step1_hit,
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
        raw_preprocessed_bytes = pre_path.read_bytes()
        raw_preprocessed_sha256 = hashlib.sha256(raw_preprocessed_bytes).hexdigest()
        cache_key = (
            _compute_step2_cache_key(
                raw_preprocessed_sha256=raw_preprocessed_sha256,
                step2_cmd=cmd,
                pre_path=pre_path,
                obj_path=obj_path,
                dump_path=dump_path,
                readelf=readelf,
                logical_source=unit["logical_source"],
                source_root=source_root,
                char_sign_flags=char_sign_flags,
            )
            if cache_dir is not None
            else None
        )
        step2_result: dict[str, Any] | None = (
            _load_step2_cache(cache_dir, cache_key)
            if (cache_dir is not None and cache_key is not None)
            else None
        )

        if step2_result is not None:
            if cache_dir is not None and step1_plan is not None:
                _store_step1_cache(
                    cache_dir,
                    step1_key=step1_plan[0],
                    raw_preprocessed_sha256=raw_preprocessed_sha256,
                    depfile_path=effective_depfile,
                    build_inc_dirs=step1_plan[1],
                    static_inc_dirs=step1_plan[2],
                    source_root=source_root,
                )
            return _assemble_unit_observation(
                unit=unit,
                source_root=source_root,
                source_override=source_override,
                use_preprocessed=use_preprocessed,
                step2=step2_result,
            )

        incbin_stubbed_symbols = _extract_and_strip_incbin_stubs(pre_path)

        # Step 2: Compile the exact preprocessed stream at -O0 -g2 so static const
        # tables/structs and DWARF types remain intact without altering #ifdef branches.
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
            if sym["type"] == 2:  # STT_FUNC (Thumb bit masked for section+addend lookup)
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
            field_table_refs,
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
            func_param_names=func_param_names,
            file_scope_var_names=file_scope_var_names,
            func_return_struct_types=func_return_struct_types,
            dwarf_var_array_specs=dwarf_var_array_specs,
            dwarf_member_array_specs=dwarf_member_array_specs,
            local_defined_functions=local_defined_functions,
            nonnull_local_ptr_arrays=nonnull_local_ptr_arrays,
        )
        referenced_arrays = (
            {ref["symbol"] for ref in array_call_refs}
            | {fref["symbol"] for fref in field_table_refs}
            | {
                lref["symbol"]
                for entry in (*direct_calls, *array_call_refs)
                for lref in entry.get("dest_buffer_limit_refs", ())
                if lref.get("kind") in ("limit_array", "limit_scalar_global") and lref.get("symbol")
            }
            | _GLOBAL_TRACKED_ARRAYS
        )
        for w_fn, (_, w_tbl) in WRAPPER_OFFSET_CALLS.items():
            if w_fn in defined_functions:
                referenced_arrays.add(w_tbl)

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
                                # Match interior offset (`CALL(sStaticHelper + 2)`).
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
        for ev_name, ev_ir in unit_event_ir.items():
            for inst in ev_ir["insts"]:
                if inst[0] in (0x0A, 0x0B):
                    if inst[5] and inst[5] not in _BUILTIN_EVENT_CALLS:
                        callee = inst[5]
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

        # Decode entry points first; skip standalone decoding for call-only helpers
        # (called via CALL with no non-CALL reference) once visited in caller context.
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
        # Only replay external-calling entry roots (or unvisited helpers), never
        # same-unit call-only bridge helpers already covered via their callers.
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

    step2_computed: dict[str, Any] = {
        "direct_calls": direct_calls,
        "shop_calls": shop_calls,
        "array_call_refs": array_call_refs,
        "field_table_refs": field_table_refs,
        "integer_arrays": integer_arrays,
        "local_integer_arrays": local_integer_arrays,
        "unresolved_local_arrays": unresolved_local_arrays,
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
    if cache_dir is not None and cache_key is not None:
        _store_step2_cache(cache_dir, cache_key, step2_computed)
        if step1_plan is not None:
            _store_step1_cache(
                cache_dir,
                step1_key=step1_plan[0],
                raw_preprocessed_sha256=raw_preprocessed_sha256,
                depfile_path=effective_depfile,
                build_inc_dirs=step1_plan[1],
                static_inc_dirs=step1_plan[2],
                source_root=source_root,
            )

    return _assemble_unit_observation(
        unit=unit,
        source_root=source_root,
        source_override=source_override,
        use_preprocessed=use_preprocessed,
        step2=step2_computed,
    )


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
            _init_batch_io_cache()
            try:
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
            finally:
                _clear_batch_io_cache()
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
                with ProcessPoolExecutor(
                    max_workers=compile_unit_workers,
                    initializer=_init_batch_io_cache,
                ) as executor:
                    for done_idx, _ in executor.map(_write_unit_observation_task, tasks):
                        completed.add(done_idx)
            except (OSError, PermissionError):
                _init_batch_io_cache()
                try:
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
                finally:
                    _clear_batch_io_cache()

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


def validate_compiled_references(
    context_path: Path,
    *,
    target_count: int,
    valid_portrait_ids: frozenset[int] | None = None,
    observations_dir: Path | None = None,
    generated_catalog_dir: Path | None = None,
) -> tuple[dict[int, tuple[EventContinuationModel, ...]], dict[str, int]]:
    """Validate all compiler-selected message/portrait/event references."""
    _context, observations = collect_compiled_observations(
        context_path,
        observations_dir=observations_dir,
        generated_catalog_dir=generated_catalog_dir,
    )

    # Resolve program-wide external ELF symbol ownership using strong (STB_GLOBAL) >
    # weak (STB_WEAK) precedence so cross-unit joins are strictly order-independent
    # and reject ambiguous ownership across array, scalar, function, and event joins (4932541839).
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

    def _require_active(value: int, source: str, desc: str) -> None:
        if not (0 <= value < target_count):
            raise CompiledInputError(
                f"{source}: native {desc} ({value} / 0x{value & 0xFFFF:04X}) is outside "
                f"the active message set of {target_count} targets"
            )

    def _is_unit_local_array(unit_obs: Mapping[str, Any], sym_name: str) -> bool:
        return (
            sym_name not in unit_obs.get("global_integer_arrays", {})
            and sym_name not in unit_obs.get("global_incbin_stubbed_arrays", ())
        )

    def _is_unit_local_scalar(unit_obs: Mapping[str, Any], sym_name: str) -> bool:
        return (
            sym_name in unit_obs.get("integer_scalars", {})
            and sym_name not in unit_obs.get("global_integer_scalars", {})
        )

    def _resolve_scalar_global_values(
        unit_obs: Mapping[str, Any], sym_name: str
    ) -> list[int] | None:
        unit_scalars = unit_obs.get("integer_scalars", {})
        unit_larr = unit_obs.get("local_integer_arrays", {})
        sgkey = f"<scalar_global>::{sym_name}"
        if _is_unit_local_scalar(unit_obs, sym_name):
            init_v = int(unit_scalars[sym_name])
            extra_sc = unit_larr.get(sgkey, ())
            return [init_v] + [v for v in extra_sc if v != init_v]
        if sym_name in ambiguous_global_scalars:
            raise CompiledInputError(
                f"{unit_obs['selected_source']}: {ambiguous_global_scalars[sym_name]}"
            )
        if sym_name in global_scalars:
            init_v = int(global_scalars[sym_name][1])
            return [init_v] + [
                v for v in global_scalar_const_writes.get(sym_name, ()) if v != init_v
            ]
        if sgkey in unit_larr:
            return [0] + [v for v in unit_larr[sgkey] if v != 0]
        return None

    def _entry_owner_binding(entry: Mapping[str, Any], owner_key: str) -> str | None:
        binding = entry.get("owner_binding")
        if binding is not None:
            return str(binding)
        owner_val = entry.get(owner_key)
        if not owner_val:
            return None
        return "local" if str(owner_val).startswith("<local:") else "external"

    def _is_overridden_weak_retained_field(cand_idx: int, item: Mapping[str, Any]) -> bool:
        if not item.get("weak_definition") or _entry_owner_binding(item, "symbol") != "external":
            return False
        base = _base_elf_symbol(str(item.get("symbol", "")))
        winner = elf_sym_winner.get(base)
        return winner is not None and winner[0] != cand_idx

    def _resolve_retained_field_values(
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
                if _entry_owner_binding(rf, "symbol") == "external":
                    rf_base = _base_elf_symbol(str(rf.get("symbol", "")))
                    if rf_base in elf_sym_ambiguous:
                        raise CompiledInputError(f"{rf_src}: {elf_sym_ambiguous[rf_base]}")
                    if _is_overridden_weak_retained_field(cand_idx, rf):
                        continue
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
                if not _owner_matches(ft, "field_symbol", cand_idx):
                    continue
                ft_tsym = ft["symbol"]
                ft_lkey = ft.get("local_key")
                ft_larr = any_obs.get("local_integer_arrays", {})
                ft_uarr = any_obs.get("integer_arrays", {})
                if ft.get("is_scalar_global"):
                    ft_vals: Sequence[int] = _resolve_scalar_global_values(any_obs, ft_tsym) or ()
                elif ft_lkey is not None and ft_lkey in ft_larr:
                    ft_vals = ft_larr[ft_lkey]
                elif ft_tsym in ft_uarr and _is_unit_local_array(any_obs, ft_tsym):
                    ft_vals = list(ft_uarr[ft_tsym]) + [
                        v
                        for v in ft_larr.get(f"<global>::{ft_tsym}", ())
                        if v not in ft_uarr[ft_tsym]
                    ]
                elif ft_tsym in ambiguous_global_arrays:
                    raise CompiledInputError(f"{rf_src}: {ambiguous_global_arrays[ft_tsym]}")
                elif ft_tsym in global_arrays:
                    ft_base = global_arrays[ft_tsym][1]
                    ft_vals = list(ft_base) + [
                        v for v in global_const_writes.get(ft_tsym, ()) if v not in ft_base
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

    direct_count = 0
    shop_count = 0
    table_count = 0
    field_count = 0
    event_msg_count = 0
    event_portrait_count = 0
    cont_by_target: dict[int, list[EventContinuationModel]] = {}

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

    def _resolve_shop_offsets(
        obs: Mapping[str, Any], offset_table_name: str, fn_name: str, src: str
    ) -> list[int]:
        # Resolve shop offset tables in the shop wrapper's winning ELF defining TU (NOT the caller's TU
        # or an overridden weak definition) so an unrelated caller-local `static const gShopDialogueOffsetLut[]`
        # or overridden weak wrapper cannot shadow the linked wrapper's offset table (4923049071, 4932541839).
        if fn_name in obs.get("local_defined_functions", ()):
            wrapper_obs: Mapping[str, Any] | None = obs
        else:
            if fn_name in ambiguous_global_functions:
                raise CompiledInputError(
                    f"{src}: {ambiguous_global_functions[fn_name]} (called via {fn_name})"
                )
            wrapper_obs = global_fn_def_obs.get(fn_name)
        gkey = f"<global>::{offset_table_name}"
        if wrapper_obs is not None:
            w_arrays = wrapper_obs["integer_arrays"]
            w_local_arrays = wrapper_obs.get("local_integer_arrays", {})
            w_unresolved_locals = set(wrapper_obs.get("unresolved_local_arrays", ()))
            w_incbin = set(wrapper_obs.get("incbin_stubbed_arrays", ()))
            w_reloc = set(wrapper_obs.get("relocated_integer_arrays", ()))
            w_is_local = _is_unit_local_array(wrapper_obs, offset_table_name)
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
        if offset_table_name in ambiguous_global_arrays:
            raise CompiledInputError(
                f"{src}: {ambiguous_global_arrays[offset_table_name]} (used by {fn_name})"
            )
        if offset_table_name in global_incbin_arrays_map:
            raise CompiledInputError(
                f"{src}: cross-unit INCBIN-backed offset table {offset_table_name} "
                f"(from {global_incbin_arrays_map[offset_table_name]}) used by {fn_name} "
                "cannot be validated through stubbed observation"
            )
        if offset_table_name in global_relocated_arrays_map:
            raise CompiledInputError(
                f"{src}: cross-unit offset table {offset_table_name} "
                f"(from {global_relocated_arrays_map[offset_table_name]}) used by {fn_name} "
                "contains relocated address-valued element(s)"
            )
        if offset_table_name in global_arrays:
            if offset_table_name in global_nonconst_writes:
                raise CompiledInputError(
                    f"{src}: mutable offset table {offset_table_name} used by {fn_name} "
                    "has an unresolved non-constant write"
                )
            vals = list(global_arrays[offset_table_name][1])
            for wval in global_const_writes.get(offset_table_name, ()):
                if wval not in vals:
                    vals.append(wval)
            return vals
        if offset_table_name in global_nonconst_writes:
            raise CompiledInputError(
                f"{src}: mutable offset table {offset_table_name} used by {fn_name} "
                "has an unresolved non-constant write"
            )
        if offset_table_name in global_const_writes:
            return [0] + [v for v in global_const_writes[offset_table_name] if v != 0]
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
                )
    suppressed_cross_unit_helpers: set[tuple[int, str]] = {
        (oi, sym)
        for (oi, sym) in cross_unit_called_targets
        if sym not in unit_local_non_call_refs[oi]
        and not (sym in unit_global_event_names[oi] and sym in program_external_non_call_refs)
    }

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
            _require_active(call["value"], src, f"{call['function']}(arg{call['arg_index']})")
            direct_count += 1

        for call in obs["shop_calls"]:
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

        for fref in obs.get("field_table_refs", ()):
            sym = fref["symbol"]
            if sym in _EXCLUDED_GLOBAL_ARRAYS:
                continue
            caller = fref.get("caller")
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
            if _entry_owner_binding(item, "symbol") == "external":
                item_base = _base_elf_symbol(str(item.get("symbol", "")))
                if item_base in elf_sym_ambiguous:
                    raise CompiledInputError(f"{src}: {elf_sym_ambiguous[item_base]}")
                if _is_overridden_weak_retained_field(obs_idx, item):
                    continue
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
            model = EventContinuationModel(
                target_id=ec["target_id"],
                start_kind=ec["start_kind"],
                continuation_count=ec["continuation_count"],
                source_path=src,
                dialogue_skipped=bool(ec.get("dialogue_skipped", False)),
                text_mode=EventTextMode(ec.get("text_mode", int(EventTextMode.TALK))),
            )
            cont_by_target.setdefault(ec["target_id"], []).append(model)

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
            caller = ref.get("caller")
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
        for item in obs["retained_fields"]:
            if _is_overridden_weak_retained_field(obs_idx, item):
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
                    and base_field == "mid"
                    and item.get("struct") in ("HelpBoxInfo", "HelpBoxProc")
                )
            ) and base_field in _SPECIAL_TRANSFORM_FIELDS:
                special_transform_targets.add(val)
        for fref in obs.get("field_table_refs", ()):
            if fref.get("unresolved_expr"):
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
                        and base_field == "mid"
                        and f_struct in ("HelpBoxInfo", "HelpBoxProc")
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
            mode = ec.get("text_mode", 0)
            if 0 <= ec["target_id"] < target_count:
                if mode >= 3:
                    special_transform_targets.add(ec["target_id"])
                elif mode == int(EventTextMode.CG):
                    conditional_special_transform_targets.add(ec["target_id"])

    return continuations, {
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
