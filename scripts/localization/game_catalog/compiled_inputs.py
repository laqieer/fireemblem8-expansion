"""Typed compiler-selected observations and native message reference admission."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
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


OBSERVATION_SCHEMA_VERSION = 1
OBSERVATION_KIND = "fe8-selected-text-unit-observation"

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
    "NewPopup_VerySimple": (0,),
}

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
    "messageId",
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
    r"\b(" + "|".join(sorted(_ALL_CALL_NAMES)) + r")\s*\("
)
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


_INCBIN_STUB_DEFINES: tuple[str, ...] = (
    "-DINCBIN_U8(...)={0}",
    "-DINCBIN_U16(...)={0}",
    "-DINCBIN_U32(...)={0}",
    "-DINCBIN_S8(...)={0}",
    "-DINCBIN_S16(...)={0}",
    "-DINCBIN_S32(...)={0}",
    "-DINCBIN(...)={0}",
)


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
    command: list[str] = []
    arguments = iter(unit["compiler_argv"])
    for argument in arguments:
        if argument in ("-MF", "-MQ", "-MT"):
            next(arguments, None)
        elif (
            argument in ("-MMD", "-MD", "-MP", "-g0", "-g1", "-g2", "-g3", "-g")
            or _OPT_FLAG_RE.fullmatch(argument)
        ):
            continue
        else:
            command.append(argument)
    compile_idx = command.index("-c")
    # Force -O0 -g2 so GCC retains static const tables/structs in ELF/DWARF even
    # when the selected profile compiles release objects with -O2 -g0.
    extra = ["-O0", "-g2", f"-fdump-tree-original={tree_dump_output}"]
    if source_override is not None:
        command[compile_idx + 1] = str(source_override)
    elif unit["preprocessor_argv"] and not use_preprocessed:
        command[compile_idx + 1] = unit["selected_source"]
        extra.extend(_INCBIN_STUB_DEFINES)
    if generated_catalog_dir is not None:
        extra = ["-iquote", str(Path(generated_catalog_dir).resolve()), *extra]
    if depfile_path is not None:
        target = str(depfile_target or object_output)
        extra.extend(["-MMD", "-MP", "-MF", str(depfile_path), "-MQ", target])
    command[compile_idx:compile_idx] = extra
    command[-1] = str(object_output)
    return command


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
            )
        return
    if tag not in ("DW_TAG_structure_type", "DW_TAG_union_type"):
        return
    struct_name = _die_name(dies, die) or (typedefs[0] if typedefs else "<anon>")
    for child_off in die["children"]:
        child = dies[child_off]
        if child["tag"] != "DW_TAG_member":
            continue
        # Skip bitfields (not used for 16-bit/32-bit message IDs)
        if "DW_AT_bit_size" in child["attrs"]:
            continue
        member_off_raw = child["attrs"].get("DW_AT_data_member_location")
        member_off = _parse_dwarf_int(member_off_raw) if member_off_raw is not None else 0
        if member_off is None:
            continue
        abs_off = base_offset + member_off
        member_name = _die_name(dies, child)
        member_type_off = _die_ref(child, "DW_AT_type")
        if member_name in MESSAGE_FIELD_NAMES:
            spec = _scalar_int_spec(dies, member_type_off)
            if spec is not None:
                size, signed = spec
                if abs_off + size <= max_bytes and not _has_reloc(rel_offsets, abs_off, size):
                    value = _read_int(raw, abs_off, size, signed)
                    out_fields.append({
                        "symbol": symbol,
                        "struct": struct_name,
                        "field": member_name,
                        "value": value,
                    })
                continue
            member_size = _type_byte_size(dies, member_type_off)
            if member_size is not None and abs_off + member_size <= max_bytes:
                shifted_rel = {
                    off - abs_off
                    for off in rel_offsets
                    if abs_off <= off < abs_off + member_size
                }
                arr_vals = _extract_integer_array(
                    dies,
                    member_type_off,
                    raw[abs_off : abs_off + member_size],
                    shifted_rel,
                )
                if arr_vals is not None:
                    for idx, value in enumerate(arr_vals):
                        out_fields.append({
                            "symbol": symbol,
                            "struct": struct_name,
                            "field": f"{member_name}[{idx}]",
                            "value": value,
                        })
                    continue
        # Recurse into nested structs/arrays/unions
        member_size = _type_byte_size(dies, member_type_off)
        if member_size is not None and abs_off + member_size <= max_bytes:
            _collect_struct_fields(
                dies, member_type_off, raw, rel_offsets, abs_off, symbol, out_fields,
                max_bytes=abs_off + member_size,
            )


def _is_event_array_type(dies: Mapping[int, dict[str, Any]], type_offset: int | None) -> bool:
    die, typedefs = _unwrap_type(dies, type_offset)
    if any(name in _EVENT_TYPEDEFS for name in typedefs):
        return True
    if die is not None and die["tag"] == "DW_TAG_array_type":
        _, elem_typedefs = _unwrap_type(dies, _die_ref(die, "DW_AT_type"))
        return any(name in _EVENT_TYPEDEFS for name in elem_typedefs)
    return False


def _extract_integer_array(
    dies: Mapping[int, dict[str, Any]],
    type_offset: int | None,
    raw: bytes,
    rel_offsets: set[int],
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
    if size < 2:
        # Ignore byte/char arrays (strings/graphics/flag byte tables)
        return None
    values: list[int] = []
    for off in range(0, len(raw) - (len(raw) % size), size):
        if _has_reloc(rel_offsets, off, size):
            continue
        values.append(_read_int(raw, off, size, signed))
    return values


def _decode_eventscr_bytecode(
    symbol: str,
    raw: bytes,
    rel_map: Mapping[int, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]] | None:
    if len(raw) < 4 or (len(raw) % 4) != 0:
        return None
    words = [struct.unpack_from("<I", raw, off)[0] for off in range(0, len(raw), 4)]
    instructions: list[tuple[int, int, int, int, list[int], bool, str | None]] = []
    index = 0
    while index < len(words):
        if (index * 4) in rel_map:
            return None
        w0 = words[index]
        header = w0 & 0xFFFF
        arg0 = (w0 >> 16) & 0xFFFF
        cmd = (header >> 8) & 0xFF
        hlen = (header >> 4) & 0xF
        sub = header & 0xF
        if hlen == 0 or (hlen % 2) != 0:
            return None
        wlen = hlen // 2
        if index + wlen > len(words):
            return None
        has_rel = any(((index + k) * 4) in rel_map for k in range(1, wlen))
        call_target = rel_map.get((index + 1) * 4) if wlen >= 2 else None
        instructions.append(
            (index, cmd, sub, arg0, words[index + 1 : index + wlen], has_rel, call_target)
        )
        index += wlen

    # Verify this is an EventScr instruction stream rather than an EventListScr trigger table.
    # Valid EventScr commands use low cmds 0x00..0x45 or WM cmds 0x80..0xCF.
    for _, cmd, _, _, _, _, _ in instructions:
        if not (cmd <= 0x45 or 0x80 <= cmd <= 0xCF):
            return None

    labels: dict[int, int] = {}
    for pos, (_, cmd, _, arg0, _, _, _) in enumerate(instructions):
        if cmd == 0x08:  # EV_CMD_LABEL
            labels[arg0] = pos

    # Bounded CFG traversal for event message operands, portraits, and continuations.
    # State: (pc, target_id, start_kind, continuations, dialogue_skipped, active_mode, text_mode, slot2, slot3)
    initial = (
        0, None, None, 0, False, int(EventTextMode.TALK), int(EventTextMode.TALK), None, None,
    )
    stack = [initial]
    visited: set[tuple[Any, ...]] = set()
    messages: set[tuple[str, int, bool]] = set()
    portraits: set[tuple[str, int, int]] = set()
    continuations_found: set[tuple[int, str, int, bool, int]] = set()
    max_steps = max(256, len(instructions) * 64)
    steps = 0

    def _emit_continuation(
        tid: int | None, kind: str | None, cont: int, skipped: bool, mode: int
    ) -> None:
        if tid is not None and kind is not None and not is_dynamic_event_message(kind, tid):
            continuations_found.add((tid, kind, cont, skipped, mode))

    while stack:
        pc, target_id, start_kind, cont, skipped, active_mode, text_mode, slot2, slot3 = stack.pop()
        state = (pc, target_id, start_kind, cont, skipped, active_mode, text_mode, slot2, slot3)
        if state in visited:
            continue
        visited.add(state)
        steps += 1
        if steps > max_steps:
            raise CompiledInputError(
                f"event {symbol}: EventScr continuation analysis exceeded bound ({max_steps} steps)"
            )
        if pc >= len(instructions):
            _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
            continue
        _, cmd, sub, arg0, extra, has_rel, call_target = instructions[pc]

        # Track constant EVT_SLOT_2 (slot 2) and EVT_SLOT_3 (slot 3) across SVAL and clobbers
        next_slot2, next_slot3 = slot2, slot3
        if cmd == 0x05:  # EV_CMD_SVAL
            val = None if (has_rel or not extra) else extra[0]
            if arg0 == 2:
                next_slot2 = val
            elif arg0 == 3:
                next_slot3 = val
        elif cmd in (0x03, 0x04, 0x06, 0x07, 0x0A, 0x0B, 0x0D, 0x19, 0x2E, 0x33):
            next_slot2 = None
            next_slot3 = None

        if cmd == 0x0A and call_target == "Event_TextWithBG":
            # Text_BG(bg, msg) / HouseEvent(msg, bg): SVAL(2, bg); SVAL(3, msg); CALL(Event_TextWithBG)
            _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
            target_id, start_kind, cont, skipped = None, None, 0, False
            if slot3 is not None and slot3 != 0:
                messages.add(("Text_BG", slot3, False))
                _emit_continuation(slot3, "Text_BG", 0, False, int(EventTextMode.TALK))
        elif cmd == 0x1A:  # EV_CMD_SETTEXTTYPE
            next_mode = sub if sub <= 5 else int(EventTextMode.TALK)
            if (
                sub != int(EventTextMode.TALK_WITHOUT_PORTRAITS)
                and next_mode != active_mode
                and next_mode != int(EventTextMode.BOX_TYPE5)
            ):
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                target_id, start_kind, cont, skipped = None, None, 0, False
            active_mode = next_mode
        elif cmd == 0x1B:  # EV_CMD_DISPLAYTEXT
            if sub in (0, 1):  # TEXTSHOW / TEXTSHOW2
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                kind = "TEXTSHOW" if sub == 0 else "EvtTextShow2"
                dynamic = is_dynamic_event_message(kind, arg0)
                resolved_id = arg0
                if dynamic and slot2 is not None:
                    resolved_id = slot2
                    dynamic = False
                if resolved_id != 0:
                    messages.add((kind, resolved_id, dynamic))
                target_id = resolved_id if (not dynamic and resolved_id != 0) else None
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
            fid = arg0
            if fid == 0xFFFF and slot2 is not None:
                fid = slot2 & 0xFFFF
            if fid not in (0xFFFF, 0xFFFE, 0xFFFD):
                portraits.add(("DISPLAYFACE", sub, fid))
        elif cmd == 0x3A:  # EV_CMD_DISPLAYPOPUP
            if sub in (0, 1):
                kind = "NOTIFY" if sub == 0 else "BROWNBOXTEXT"
                dynamic = 0x8000 <= arg0 <= 0xFFFF
                resolved_id = arg0
                if dynamic and slot2 is not None:
                    resolved_id = slot2
                    dynamic = False
                if resolved_id != 0:
                    messages.add((kind, resolved_id, dynamic))
        elif cmd == 0xC6:  # EV_CMD_WM_TEXT
            if extra and not has_rel:
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
                # Mirrors src/eventscr_gmap.c EventC6_WmDisplayText: StartWmTextMsg(a | b).
                val = (extra[0] & 0xFFFF) | ((extra[0] >> 16) & 0xFFFF)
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
            if extra and not has_rel:
                slot = extra[0] & 0xFFFF
                fid = (extra[0] >> 16) & 0xFFFF
                portraits.add(("WM_SHOWPORTRAIT", slot, fid))
        elif cmd == 0x01:  # EV_CMD_END (ENDA / ENDB)
            _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
            continue
        elif cmd == 0x09:  # EV_CMD_GOTO
            dest = labels.get(arg0)
            if dest is not None:
                stack.append((
                    dest + 1, target_id, start_kind, cont, skipped,
                    active_mode, text_mode, next_slot2, next_slot3,
                ))
            else:
                _emit_continuation(target_id, start_kind, cont, skipped, text_mode)
            continue
        elif cmd == 0x0C:  # EV_CMD_BRANCH (BEQ/BNE/...)
            taken_skip: bool | None = None
            if pc > 0 and target_id is not None and extra and not has_rel:
                _, prev_cmd, prev_sub, prev_arg0, _, _, _ = instructions[pc - 1]
                s1 = extra[0] & 0xFFFF
                s2 = (extra[0] >> 16) & 0xFFFF
                if (
                    prev_cmd == 0x03
                    and prev_sub == 0  # EVSUBCMD_CHECK_EVBIT
                    and prev_arg0 in (2, 3)  # EV_STATE_SKIPPING / EV_STATE_0008
                    and {s1, s2} == {0, 0xC}
                ):
                    if sub == 1:  # EVSUBCMD_BNE
                        taken_skip = True
                    elif sub == 0:  # EVSUBCMD_BEQ
                        taken_skip = False
            dest = labels.get(arg0)
            if dest is not None:
                stack.append((
                    dest + 1, target_id, start_kind, cont,
                    skipped or (taken_skip is True),
                    active_mode, text_mode, next_slot2, next_slot3,
                ))
            stack.append((
                pc + 1, target_id, start_kind, cont,
                skipped or (taken_skip is False),
                active_mode, text_mode, next_slot2, next_slot3,
            ))
            continue

        stack.append((
            pc + 1, target_id, start_kind, cont, skipped,
            active_mode, text_mode, next_slot2, next_slot3,
        ))

    return (
        [
            {"symbol": symbol, "kind": k, "target_id": tid, "dynamic": dyn}
            for k, tid, dyn in sorted(messages)
        ],
        [
            {"symbol": symbol, "kind": k, "slot": sl, "portrait_id": fid}
            for k, sl, fid in sorted(portraits)
        ],
        [
            {
                "symbol": symbol,
                "target_id": tid,
                "start_kind": k,
                "continuation_count": c,
                "dialogue_skipped": sk,
                "text_mode": m,
            }
            for tid, k, c, sk, m in sorted(continuations_found)
        ],
    )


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


def _strip_tree_casts(expr: str) -> str:
    text = expr.strip()
    while True:
        # Handle GCC comma-expression printing: "stmt;, value" or "(a, b)"
        if text.startswith("(") and text.endswith(")"):
            if _matching_paren(text, 0) == len(text) - 1:
                text = text[1:-1].strip()
                continue
        cast_match = _LEADING_CAST_RE.match(text)
        if cast_match:
            inner = cast_match.group(0).strip()[1:-1].strip()
            # Only strip C type casts, never parenthesized sub-expressions with operators/calls
            if inner and not any(ch in inner for ch in ("(", ")", ";", "==", "!=", "+", "?")):
                text = text[cast_match.end() :].strip()
                continue
        break
    return text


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


def _parse_full_array_operand(operand: str) -> tuple[str, int] | None:
    """Match a full-operand array subscript 'sym[...][...]' with optional '+/- CONST'."""
    text = operand.strip()
    ident = re.match(r"^([A-Za-z_]\w*)\s*\[", text)
    if not ident:
        return None
    sym = ident.group(1)
    pos = ident.end() - 1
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
        pos = end + 1
        while pos < len(text) and text[pos].isspace():
            pos += 1
    rest = text[pos:].strip()
    if not rest:
        return sym, 0
    delta_match = re.fullmatch(r"([+-])\s*(0[xX][0-9A-Fa-f]+|\d+)", rest)
    if not delta_match:
        return None
    sign = 1 if delta_match.group(1) == "+" else -1
    return sym, sign * int(delta_match.group(2), 0)


def _build_dwarf_struct_field_map(
    dies: Mapping[int, dict[str, Any]],
) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """Return (valid_msg_fields_by_struct, excluded_fields_by_struct) from DWARF."""
    valid: dict[str, set[str]] = {}
    excluded: dict[str, set[str]] = {}
    typedef_targets: dict[str, str] = {}

    for die in dies.values():
        if die["tag"] == "DW_TAG_typedef":
            tname = _die_name(dies, die)
            target_die, _ = _unwrap_type(dies, _die_ref(die, "DW_AT_type"))
            if tname and target_die is not None and target_die["tag"] in (
                "DW_TAG_structure_type", "DW_TAG_union_type"
            ):
                sname = _die_name(dies, target_die)
                if sname:
                    typedef_targets[tname] = sname
        if die["tag"] not in ("DW_TAG_structure_type", "DW_TAG_union_type"):
            continue
        sname = _die_name(dies, die)
        if not sname:
            continue
        for child_off in die["children"]:
            child = dies[child_off]
            if child["tag"] != "DW_TAG_member":
                continue
            mname = _die_name(dies, child)
            if mname not in MESSAGE_FIELD_NAMES:
                continue
            mtype = _die_ref(child, "DW_AT_type")
            is_valid = _scalar_int_spec(dies, mtype) is not None
            if not is_valid:
                mdie, mtypedefs = _unwrap_type(dies, mtype)
                if (
                    mdie is not None
                    and mdie["tag"] == "DW_TAG_array_type"
                    and not any(t in _EXCLUDED_TYPEDEFS for t in mtypedefs)
                ):
                    eoff = _die_ref(mdie, "DW_AT_type")
                    while True:
                        edie, _ = _unwrap_type(dies, eoff)
                        if edie is not None and edie["tag"] == "DW_TAG_array_type":
                            eoff = _die_ref(edie, "DW_AT_type")
                        else:
                            break
                    espec = _scalar_int_spec(dies, eoff)
                    is_valid = espec is not None and espec[0] >= 2
            if is_valid:
                valid.setdefault(sname, set()).add(mname)
            else:
                excluded.setdefault(sname, set()).add(mname)

    for tname, sname in typedef_targets.items():
        if sname in valid:
            valid.setdefault(tname, set()).update(valid[sname])
        if sname in excluded:
            excluded.setdefault(tname, set()).update(excluded[sname])
    return valid, excluded


def _struct_type_accepts_field(
    struct_name: str | None,
    field_name: str,
    valid_map: Mapping[str, set[str]],
    excluded_map: Mapping[str, set[str]],
) -> bool:
    if struct_name is None:
        return True
    if field_name in excluded_map.get(struct_name, ()):
        return False
    if struct_name in valid_map:
        return field_name in valid_map[struct_name]
    return True


def _parse_tree_original(
    dump_text: str,
    *,
    valid_struct_fields: Mapping[str, set[str]] | None = None,
    excluded_struct_fields: Mapping[str, set[str]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    direct_calls: list[dict[str, Any]] = []
    shop_calls: list[dict[str, Any]] = []
    array_call_refs: list[dict[str, Any]] = []
    local_fields: list[dict[str, Any]] = []
    valid_map = valid_struct_fields or {}
    excluded_map = excluded_struct_fields or {}

    for match in _CALL_NAME_RE.finditer(dump_text):
        func_name = match.group(1)
        line_start = dump_text.rfind("\n", 0, match.start()) + 1
        prefix = dump_text[line_start : match.start()]
        if prefix.lstrip().startswith(";;"):
            continue
        open_idx = match.end() - 1
        close_idx = _matching_paren(dump_text, open_idx)
        if close_idx is None:
            continue
        after = dump_text[close_idx + 1 : dump_text.find("\n", close_idx + 1)]
        if line_start == match.start() or (
            not prefix.startswith(" ") and not after.strip().startswith((";", ",", ")", "&&", "||"))
        ):
            continue
        arg_body = dump_text[open_idx + 1 : close_idx]
        raw_args: list[str] = []
        parts = _split_top_level(arg_body, ",")
        for part in parts:
            if raw_args and raw_args[-1].rstrip().endswith(";"):
                raw_args[-1] = part
            else:
                raw_args.append(part)

        def _inspect_operand(arg_index: int, raw_operand: str, is_shop: bool) -> None:
            operand = _strip_tree_casts(raw_operand)
            ternary = _split_top_level_ternary(operand)
            if ternary is not None:
                _inspect_operand(arg_index, ternary[0], is_shop)
                _inspect_operand(arg_index, ternary[1], is_shop)
                return
            if _INT_LITERAL_RE.fullmatch(operand):
                val = int(operand, 0)
                if is_shop:
                    shop_calls.append({"function": func_name, "base_value": val})
                else:
                    direct_calls.append({
                        "function": func_name, "arg_index": arg_index, "value": val,
                    })
                return
            arr_parsed = _parse_full_array_operand(operand)
            if arr_parsed is not None:
                sym, offset_delta = arr_parsed
                array_call_refs.append({
                    "function": func_name,
                    "symbol": sym,
                    "is_shop": is_shop,
                    "offset_delta": offset_delta,
                })

        if func_name in DIRECT_MESSAGE_CALLS:
            for arg_index in DIRECT_MESSAGE_CALLS[func_name]:
                if arg_index < len(raw_args):
                    _inspect_operand(arg_index, raw_args[arg_index], False)
        if func_name in WRAPPER_OFFSET_CALLS:
            arg_index, _ = WRAPPER_OFFSET_CALLS[func_name]
            if arg_index < len(raw_args):
                _inspect_operand(arg_index, raw_args[arg_index], True)

    # Parse local struct initializers and member assignments per function block,
    # consulting DWARF struct-field types so ExpansionMsgId / non-integer fields are excluded.
    func_blocks = re.split(r"(?m)^;; Function ", dump_text)
    for block in func_blocks[1:]:
        var_types: dict[str, str] = {}
        for line in block.splitlines():
            for decl in _LOCAL_DECL_STRUCT_RE.finditer(line):
                var_types[decl.group(3)] = decl.group(1)

            # Local struct initializer lines: "struct Type var = {...};"
            init_decl = re.search(
                r"\b(?:struct|union)\s+([A-Za-z_]\w*)\s+([A-Za-z_]\w*)\s*=\s*\{",
                line,
            )
            if init_decl:
                sname, vname = init_decl.group(1), init_decl.group(2)
                brace_start = line.find("{", init_decl.start())
                init_body = line[brace_start:]
                for fm in _LOCAL_INIT_FIELD_RE.finditer(init_body):
                    fname = fm.group(1)
                    if not _struct_type_accepts_field(sname, fname, valid_map, excluded_map):
                        continue
                    # Also check nested struct types: if outer struct doesn't declare fname,
                    # accept unless all matching structs exclude it.
                    if (
                        sname not in valid_map
                        and fname in excluded_map.get(sname, ())
                    ):
                        continue
                    local_fields.append({
                        "symbol": f"<local:{vname}>",
                        "struct": sname,
                        "field": fname,
                        "value": int(fm.group(2), 0),
                    })
                continue

            for am in _LOCAL_VAR_ASSIGN_RE.finditer(line):
                vname, fname, val_str = am.group(1), am.group(2), am.group(3)
                sname = var_types.get(vname)
                if not _struct_type_accepts_field(sname, fname, valid_map, excluded_map):
                    continue
                local_fields.append({
                    "symbol": f"<local:{vname}>",
                    "struct": sname or "<local>",
                    "field": fname,
                    "value": int(val_str, 0),
                })

    return direct_calls, shop_calls, array_call_refs, local_fields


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
        obj_path = tmp / "unit.o"
        dump_path = tmp / "unit.orig"
        cmd = _observation_compile_command(
            unit,
            source_root=source_root,
            object_output=obj_path,
            tree_dump_output=dump_path,
            source_override=source_override,
            depfile_path=depfile_path,
            depfile_target=depfile_target,
            generated_catalog_dir=generated_catalog_dir,
            use_preprocessed=use_preprocessed,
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
        valid_struct_fields, excluded_struct_fields = _build_dwarf_struct_field_map(dies)

        dump_text = dump_path.read_text(encoding="utf-8", errors="replace") if dump_path.is_file() else ""
        direct_calls, shop_calls, array_call_refs, local_fields = _parse_tree_original(
            dump_text,
            valid_struct_fields=valid_struct_fields,
            excluded_struct_fields=excluded_struct_fields,
        )
        referenced_arrays = {ref["symbol"] for ref in array_call_refs} | _GLOBAL_TRACKED_ARRAYS

        # Index defined ELF OBJECT symbols by exact (shndx, offset) and exact name.
        elf_by_loc: dict[tuple[int, int], dict[str, Any]] = {}
        elf_by_exact_name: dict[str, dict[str, Any]] = {}
        for sym in symbols:
            if sym["shndx"] == 0 or sym["shndx"] >= len(sections):
                continue
            if sym["type"] not in (0, 1):  # STT_NOTYPE / STT_OBJECT
                continue
            if sym["size"] <= 0 or not sym["name"] or sym["name"].startswith("$"):
                continue
            loc = (sym["shndx"], sym["value"])
            # Prefer STT_OBJECT over STT_NOTYPE at the same location.
            if loc not in elf_by_loc or sym["type"] == 1:
                elf_by_loc[loc] = sym
            if sym["name"] not in elf_by_exact_name or sym["bind"] == 1:
                elf_by_exact_name[sym["name"]] = sym

        debug_info_relocs = (
            relocs.get(debug_info_shndx, {}) if debug_info_shndx is not None else {}
        )

        retained_fields: list[dict[str, Any]] = list(local_fields)
        integer_arrays: dict[str, list[int]] = {}
        global_integer_arrays: dict[str, list[int]] = {}
        event_messages: list[dict[str, Any]] = []
        event_portraits: list[dict[str, Any]] = []
        event_continuations: list[dict[str, Any]] = []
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
                sym = elf_by_loc.get((shndx, offset))
                size = sym["size"] if sym is not None else (_type_byte_size(dies, type_off) or 0)
                is_global = (
                    (sym["bind"] == 1)
                    if sym is not None
                    else ("DW_AT_external" in die["attrs"])
                )
            else:
                sym = elf_by_exact_name.get(name)
                if sym is None:
                    continue
                shndx, offset, size = sym["shndx"], sym["value"], sym["size"]
                is_global = sym["bind"] == 1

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
            rmap = {
                off - offset: entry[1]
                for off, entry in sec_relocs.items()
                if offset <= off < offset + size
            }
            rset = set(rmap)

            if _is_event_array_type(dies, type_off):
                decoded = _decode_eventscr_bytecode(name, raw, rmap)
                if decoded is not None:
                    ev_msgs, ev_ports, ev_conts = decoded
                    event_messages.extend(ev_msgs)
                    event_portraits.extend(ev_ports)
                    event_continuations.extend(ev_conts)
                    continue

            if name in referenced_arrays or (is_global and name not in _EXCLUDED_GLOBAL_ARRAYS):
                arr_vals = _extract_integer_array(dies, type_off, raw, rset)
                if arr_vals is not None:
                    if name in referenced_arrays:
                        integer_arrays[name] = arr_vals
                    if is_global and name not in _EXCLUDED_GLOBAL_ARRAYS:
                        global_integer_arrays[name] = arr_vals

            _collect_struct_fields(
                dies,
                type_off,
                raw,
                rset,
                0,
                name,
                retained_fields,
                max_bytes=len(raw),
            )

    return {
        "schema_version": OBSERVATION_SCHEMA_VERSION,
        "kind": OBSERVATION_KIND,
        "logical_source": unit["logical_source"],
        "selected_source": unit["selected_source"],
        "object": unit["object"],
        "direct_calls": direct_calls,
        "shop_calls": shop_calls,
        "array_call_refs": array_call_refs,
        "integer_arrays": integer_arrays,
        "global_integer_arrays": global_integer_arrays,
        "retained_fields": retained_fields,
        "event_messages": event_messages,
        "event_portraits": event_portraits,
        "event_continuations": event_continuations,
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
    dep_tmp = Path(f"{depfile_path}.tmp") if depfile_path is not None else None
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


def _load_unit_observation(path: Path, unit: CompileUnit) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise CompiledInputError(f"{path}: malformed native text observation: {error}") from error
    if (
        not isinstance(data, dict)
        or data.get("schema_version") != OBSERVATION_SCHEMA_VERSION
        or data.get("kind") != OBSERVATION_KIND
        or data.get("logical_source") != unit["logical_source"]
        or data.get("selected_source") != unit["selected_source"]
    ):
        return None
    return data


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
    pending: list[tuple[int, CompileUnit]] = []

    for index, unit in enumerate(units):
        obs_path = observation_path_for_unit(unit, observations_dir=observations_dir)
        loaded = _load_unit_observation(obs_path, unit)
        if loaded is not None:
            results[index] = loaded
        else:
            pending.append((index, unit))

    if pending:
        workers = max_workers or min(8, os.cpu_count() or 1, len(pending))
        if workers <= 1:
            for index, unit in pending:
                results[index] = observe_compile_unit(
                    unit,
                    source_root=root,
                    linker=context["linker"],
                    generated_catalog_dir=generated_catalog_dir,
                )
        else:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = [
                    (
                        index,
                        executor.submit(
                            observe_compile_unit,
                            unit,
                            source_root=root,
                            linker=context["linker"],
                            generated_catalog_dir=generated_catalog_dir,
                        ),
                    )
                    for index, unit in pending
                ]
                for index, future in futures:
                    results[index] = future.result()

    return context, [obs for obs in results if obs is not None]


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

    global_arrays: dict[str, tuple[str, list[int]]] = {}
    for obs in observations:
        for sym, values in obs.get("global_integer_arrays", {}).items():
            global_arrays[sym] = (obs["selected_source"], values)

    def _require_active(value: int, source: str, desc: str) -> None:
        if not (0 <= value < target_count):
            raise CompiledInputError(
                f"{source}: native {desc} ({value} / 0x{value & 0xFFFF:04X}) is outside "
                f"the active message set of {target_count} targets"
            )

    direct_count = 0
    shop_count = 0
    table_count = 0
    field_count = 0
    event_msg_count = 0
    event_portrait_count = 0
    cont_by_target: dict[int, list[EventContinuationModel]] = {}

    for obs in observations:
        src = obs["selected_source"]
        unit_arrays = obs["integer_arrays"]

        for call in obs["direct_calls"]:
            _require_active(call["value"], src, f"{call['function']}(arg{call['arg_index']})")
            direct_count += 1

        for call in obs["shop_calls"]:
            base = call["base_value"]
            _, offset_table_name = WRAPPER_OFFSET_CALLS[call["function"]]
            offsets = unit_arrays.get(offset_table_name)
            if offsets is None and offset_table_name in global_arrays:
                offsets = global_arrays[offset_table_name][1]
            if offsets is None:
                offsets = [0, 1, 2]
            for offset in offsets:
                _require_active(
                    base + offset,
                    src,
                    f"{call['function']}({base} + offset {offset})",
                )
                shop_count += 1

        for ref in obs["array_call_refs"]:
            sym = ref["symbol"]
            delta = int(ref.get("offset_delta", 0))
            values = unit_arrays.get(sym)
            owner_src = src
            if values is None and sym in global_arrays:
                owner_src, values = global_arrays[sym]
            if values is None:
                continue
            if ref.get("is_shop"):
                _, offset_table_name = WRAPPER_OFFSET_CALLS[ref["function"]]
                offsets = unit_arrays.get(offset_table_name)
                if offsets is None and offset_table_name in global_arrays:
                    offsets = global_arrays[offset_table_name][1]
                if offsets is None:
                    offsets = [0, 1, 2]
                for idx, base in enumerate(values):
                    for offset in offsets:
                        _require_active(
                            base + delta + offset,
                            owner_src,
                            f"{sym}[{idx}] via {ref['function']} (+ offset {delta + offset})",
                        )
                        table_count += 1
            else:
                for idx, val in enumerate(values):
                    _require_active(
                        val + delta,
                        owner_src,
                        f"{sym}[{idx}]{f' + {delta}' if delta else ''} via {ref['function']}",
                    )
                    table_count += 1

        for item in obs["retained_fields"]:
            _require_active(
                item["value"],
                src,
                f"{item['symbol']}.{item['field']} ({item['struct']})",
            )
            field_count += 1

        for ev in obs["event_messages"]:
            if ev["dynamic"]:
                continue
            _require_active(
                ev["target_id"],
                src,
                f"event {ev['symbol']} {ev['kind']}",
            )
            event_msg_count += 1

        for ep in obs["event_portraits"]:
            if ep["kind"] == "DISPLAYFACE" and not (0 <= ep["slot"] <= 7):
                raise CompiledInputError(
                    f"{src}: event {ep['symbol']} DISPLAYFACE speaker slot {ep['slot']} "
                    "is outside 0..7"
                )
            if valid_portrait_ids is not None and ep["portrait_id"] not in valid_portrait_ids:
                raise CompiledInputError(
                    f"{src}: event {ep['symbol']} {ep['kind']} portrait operand "
                    f"0x{ep['portrait_id']:04X} is not an active portrait"
                )
            event_portrait_count += 1

        for ec in obs["event_continuations"]:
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
    return continuations, {
        "observed_unit_count": len(observations),
        "direct_call_count": direct_count,
        "shop_call_count": shop_count,
        "table_element_count": table_count,
        "retained_field_count": field_count,
        "event_message_count": event_msg_count,
        "event_portrait_count": event_portrait_count,
        "event_continuation_target_count": len(continuations),
    }
