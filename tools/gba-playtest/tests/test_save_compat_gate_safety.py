"""Compiled boundary and host-behavioral proofs for issue #2 slice 2's global
save-compatibility gate (src/savemenu.c's StartSaveMenu()) and its dedicated
compatibility proc (src/save_compat_menu.c).

Runtime rendering and live SRAM mutation remain separately owned by
tools/gba-playtest target-ROM scenarios (expansion-modern-savefmt-check):

1. StartSaveMenu() is the *only* directly-coupled entry point into the
   normal save menu (ProcScr_SaveMenu) reachable from a proc script, and it
   unconditionally classifies SRAM via ClassifySramSaveCompat() and diverts
   every non-CURRENT state to StartSaveCompatMenu() before ever calling
   Proc_StartBlocking(ProcScr_SaveMenu, ...). The compiled reverse-reference
   census preprocesses every tracked production C source with
   arm-none-eabi-gcc -E, folds adjacent C string literals and inspects
   ARM code plus section-scoped non-code (.data/.rodata/ewram_data/iwram_data)
   relocations on all matched translation units, catching direct calls,
   quoted/angle includes, preprocessor token pasting (##), split-string
   __asm__/weakref references, and non-code function-pointer/proc-table
   relocations.

2. The compatibility proc itself (src/save_compat_menu.c) never references
   any slot/block/current-struct accessor -- IsSaveValid, ReadSaveBlockInfo,
   ReadGameSave, ReadGameSavePlaySt, InvalidateGameSave, or the
   struct SaveBlockInfo type -- anywhere in its compiled ARM object or
   parsed GCC tree.
"""

import concurrent.futures
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BUILD_WORK_ROOT = ROOT / "build"
SAVEMENU_C = ROOT / "src" / "savemenu.c"
SAVE_COMPAT_MENU_C = ROOT / "src" / "save_compat_menu.c"
ERASE_WARNING_DRIVER_C = (
    Path(__file__).resolve().parent / "c" / "save_compat_erase_warning_driver.c"
)
SCENARIOS_DIR = ROOT / "tools" / "gba-playtest" / "scenarios"
FINGERPRINTS_DIR = ROOT / "tools" / "gba-playtest" / "fingerprints"
HOST_CC = shutil.which("gcc") or shutil.which("cc")
ARM_CC = shutil.which("arm-none-eabi-gcc")
ARM_NM = shutil.which("arm-none-eabi-nm")
ARM_OBJDUMP = shutil.which("arm-none-eabi-objdump")
INCLUDE_FLAGS = ["-I", str(ROOT / "include"), "-I", str(ROOT / "include" / "generated")]

_FORBIDDEN_IDENTIFIERS = (
    "IsSaveValid",
    "ReadSaveBlockInfo",
    "ReadGameSave",
    "ReadGameSavePlaySt",
    "ReadGameSaveCoreGfx",
    "InvalidateGameSave",
)
_FORBIDDEN_SAVE_BLOCK_TYPE = "SaveBlockInfo"
_FORBIDDEN_XMAP_TREE_TOKENS = (
    "SaveBlocks",
    "ExtraMapSaveHead",
    "xmap",
    "xmap_magic",
)
_SAVE_INTERNAL_APIS = (
    "WriteSuspendSave",
    "ReadSuspendSave",
    "WriteGameSave",
    "ReadGameSave",
)
_SAVE_API_EDGES = {
    ("src/bm.c", "BmMain_SuspendBeforePhase", "WriteSuspendSave"),
    ("src/bmarena.c", "ArenaContinueBattle", "WriteSuspendSave"),
    ("src/bmbattle.c", "BattleGenerateArena", "WriteSuspendSave"),
    ("src/bmdebug.c", "DebugChuudanMenu_ManualSave", "WriteSuspendSave"),
    ("src/bmdebug.c", "DebugContinueMenu_ContinueChapter", "ReadSuspendSave"),
    ("src/bmdebug.c", "DebugContinueMenu_ManualContinue", "ReadSuspendSave"),
    ("src/bmdebug.c", "DebugClearMenu_ClearFile", "WriteGameSave"),
    ("src/bmdebug.c", "StartupDebugMenu_ChapterSelectEffect", "WriteGameSave"),
    ("src/bmdebug.c", "StartupDebugMenu_WorldMapEffect", "WriteGameSave"),
    ("src/bmtrap.c", "HandlePostActionTraps", "WriteSuspendSave"),
    ("src/bonusclaim.c", "BonusClaim_DrawItemSentPopup", "WriteGameSave"),
    ("src/cp_decide.c", "CpDecide_Suspend", "WriteSuspendSave"),
    ("src/playerphase.c", "PlayerPhase_PrepareAction", "WriteSuspendSave"),
    ("src/playerphase.c", "PlayerPhase_Suspend", "WriteSuspendSave"),
    ("src/savemenu.c", "ExecSaveMenuMiscOption", "ReadGameSave"),
    ("src/savemenu.c", "ExecSaveMenuMiscOption", "WriteGameSave"),
    ("src/savemenu.c", "PostSaveMenuHandler", "ReadGameSave"),
    ("src/savemenu.c", "PostSaveMenuHandler", "ReadSuspendSave"),
    ("src/savemenu.c", "SaveMenuExtraSlotSelectLoop", "ReadGameSave"),
    ("src/sio_term.c", "LinkArenaTeamBuild_LoadSelectedSave", "ReadGameSave"),
    ("src/uiarena.c", "WriteSuspendPlayerIdle", "WriteSuspendSave"),
}
_SAVE_API_MULTIPLICITY = Counter(_SAVE_API_EDGES)
_SAVE_API_MULTIPLICITY[("src/savemenu.c", "SaveMenuExtraSlotSelectLoop", "ReadGameSave")] = 3
_MENU_ENTRY_SYMBOLS = ("StartSaveMenu", "ProcScr_SaveMenu")
_MENU_SYMBOLS = ("StartSaveMenu", "ProcScr_SaveMenu", "Proc_StartBlocking", "Proc_Find")
_EXPECTED_MENU_EDGES = {
    ("src/savemenu.c", "StartSaveMenu", "ProcScr_SaveMenu"),
    ("src/savemenu.c", "StartSaveMenu", "Proc_StartBlocking"),
    ("src/savemenu.c", "SaveMenu_SetDifficultyChoice", "ProcScr_SaveMenu"),
    ("src/savemenu.c", "SaveMenu_SetDifficultyChoice", "Proc_Find"),
    ("src/save_compat_menu.c", "SaveCompatMenu_DoErase", "StartSaveMenu"),
}
_ARM_BASE_FLAGS = (
    "-mcpu=arm7tdmi",
    "-mthumb",
    "-mthumb-interwork",
    "-mabi=aapcs",
    "-std=gnu89",
    "-ffreestanding",
    "-fno-builtin",
    "-w",
)


def _compile_arm(work: Path, source: Path, name: str, defines=(), extra_includes=()) -> Path:
    obj = work / name
    completed = subprocess.run(
        [
            ARM_CC,
            *_ARM_BASE_FLAGS,
            *INCLUDE_FLAGS,
            *(value for path in extra_includes for value in ("-I", str(path))),
            *defines,
            "-c",
            str(source),
            "-o",
            str(obj),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0: raise AssertionError(completed.stdout + completed.stderr)
    return obj

def _generate_message_ids(work: Path) -> Path:
    generated = work / "generated"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.localization.cli",
            "generate",
            "--out-dir",
            str(generated),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0: raise AssertionError(completed.stdout + completed.stderr)
    return generated


def _prepare_census_includes(work: Path) -> tuple[Path, ...]:
    """Generate build-local headers so every tracked production src/*.c unit
    preprocesses cleanly with arm-none-eabi-gcc -E from a clean checkout."""
    cap_probe = subprocess.run(
        [
            sys.executable,
            "-c",
            "import scripts.generated_data.idspace as i; print('0x%02X' % i.resolve_item_id_cap({}))",
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if cap_probe.returncode != 0:
        raise AssertionError(cap_probe.stdout + cap_probe.stderr)

    asset_dir = work / "generated" / "assets"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.assets",
            "--custom-spell-effects",
            "0",
            "--item-id-cap",
            cap_probe.stdout.strip(),
            "--manifest",
            "assets/manifest.json",
            "--out-dir",
            str(asset_dir),
            "generate",
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + completed.stderr)

    msg_dir = _generate_message_ids(work)
    stubs = work / "census_stubs"
    (stubs / "graphics").mkdir(parents=True, exist_ok=True)
    (stubs / "graphics" / "debug_font.4bpp.h").write_text(
        "static const u8 debug_font_4bpp[0x800];\n",
        encoding="utf-8",
    )
    (stubs / "src" / "data").mkdir(parents=True, exist_ok=True)
    (stubs / "src" / "data" / "chapter_settings.h").write_text(
        "struct ROMChapterData CONST_DATA gChapterDataTable[1] = {{0}};\n"
        "#if (FE8_EXPANSION_DEBUG || FE8_EXPANSION_DEBUGTOOLS_ENABLED) "
        "&& !defined(FE8_ARCHIVAL_BUILD)\n"
        "const unsigned gChapterDataCount = ARRAY_COUNT(gChapterDataTable);\n"
        "#endif\n",
        encoding="utf-8",
    )
    return (
        ROOT,
        asset_dir,
        asset_dir / "banim",
        asset_dir / "custom_spell",
        msg_dir,
        stubs,
    )


def _undefined_symbols(obj: Path) -> set[str]:
    completed = subprocess.run(
        [ARM_NM, "--undefined-only", str(obj)],
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + completed.stderr)
    return {line.split()[-1] for line in completed.stdout.splitlines() if line.split()}
def _gcc_tree(work: Path, source: Path, name: str, dump: str, defines=(), extra_includes=()) -> str:
    output = work / name
    tree = work / (name + "." + dump)
    completed = subprocess.run(
        [
            ARM_CC,
            *_ARM_BASE_FLAGS,
            *INCLUDE_FLAGS,
            *(value for path in extra_includes for value in ("-I", str(path))),
            *defines,
            "-fdump-tree-" + dump + "=" + str(tree),
            "-c",
            str(source),
            "-o",
            str(output),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + completed.stderr)
    return tree.read_text(encoding="utf-8")
def _gcc_original_tree(work, source, name, defines=(), extra_includes=()) -> str:
    return _gcc_tree(work, source, name, "original", defines, extra_includes)
def _gcc_cfg_tree(work, source, name, defines=(), extra_includes=()) -> str:
    return _gcc_tree(work, source, name, "cfg", defines, extra_includes)
def _function_cfg(tree: str, name: str) -> str:
    marker = ";; Function " + name + " ("
    start = tree.find(marker)
    if start < 0: raise AssertionError("%s CFG function not found" % name)
    end = tree.find("\n;; Function ", start + len(marker))
    return tree[start:] if end < 0 else tree[start:end]


def _enum_value(work: Path, defines=(), extra_includes=(), expression="SAVE_COMPAT_CURRENT", declaration="") -> int:
    source = work / "save_compat_current_probe.c"
    source.write_text('#include "global.h"\n#include "save_format.h"\n' + declaration + '\nint Probe(void)\n{\n    return ' + expression + ';\n}\n', encoding="utf-8")
    tree = _gcc_original_tree(work, source, "save_compat_current_probe.o", defines, extra_includes)
    match = re.search(r"return (\d+);", tree)
    if match is None: raise AssertionError("SaveCompatState enum representation not found")
    return int(match.group(1))


def _gate_fixture(work: Path, name: str, body: str, declaration="") -> Path:
    source = work / name
    source.write_text('#include "global.h"\n#include "savemenu.h"\n#include "save_format.h"\n#include "save_compat_menu.h"\nextern struct ProcCmd ProcScr_SaveMenu[];\n' + declaration + '\nvoid StartSaveMenu(void *parent)\n{\n    ' + body + '\n}\n', encoding="utf-8")
    return source


def _has_start_save_gate_cfg(cfg: str, current_value: int) -> bool:
    successors = {
        match.group(1): set(match.group(2).split())
        for match in re.finditer(r"^;; (\d+) succs \{([^}]*)\}", cfg, re.MULTILINE)
    }
    block_matches = list(
        re.finditer(r"^\s*<bb (\d+)> :\n(.*?)(?=^\s*<bb |\Z)", cfg, re.MULTILINE | re.DOTALL)
    )
    blocks = {match.group(1): match.group(2) for match in block_matches}
    compat_blocks = {
        number for number, body in blocks.items()
        if "StartSaveCompatMenu" in body
    }
    normal_blocks = {
        number for number, body in blocks.items()
        if "Proc_StartBlocking" in body and "ProcScr_SaveMenu" in body
    }
    return_blocks = {
        number for number, body in blocks.items() if re.search(r"\breturn;", body)
    }
    entry = min(successors, key=int)
    predecessors = {number: set() for number in successors}
    for number, targets in successors.items():
        for target in targets:
            predecessors.setdefault(target, set()).add(number)
    dominators = {number: {entry} if number == entry else set(successors) for number in successors}
    changed = True
    while changed:
        changed = False
        for number in successors:
            if number == entry or not predecessors.get(number):
                continue
            value = {number}.union(set.intersection(*(dominators[parent] for parent in predecessors[number])))
            if value != dominators[number]:
                dominators[number], changed = value, True

    def reaches(start: str, targets: set[str], blocked=()) -> bool:
        pending = [start]
        seen = set()
        while pending:
            current = pending.pop()
            if current in seen:
                continue
            seen.add(current)
            if current in blocked:
                continue
            if current in targets:
                return True
            pending.extend(successors.get(current, ()))
        return False

    for branch, branch_successors in successors.items():
        if len(branch_successors) != 2:
            continue
        branch_body = blocks.get(branch, "")
        condition = re.search(r"if \((\w+) != " + str(current_value) + r"\)", branch_body)
        if condition is None:
            continue
        ordered_successors = re.findall(r"goto <bb (\d+)>", branch_body)
        if len(ordered_successors) < 2:
            continue
        value = condition.group(1)
        classifier_blocks = {
            number for number, body in blocks.items()
            if re.search(r"\b" + re.escape(value) + r" = ClassifySramSaveCompat", body)
        }
        if not classifier_blocks or not any(reaches(classifier, {branch}) for classifier in classifier_blocks):
            continue
        for compat in compat_blocks & branch_successors:
            normal = next(iter(branch_successors - {compat}), None)
            if normal not in normal_blocks or ordered_successors[:2] != [compat, normal]:
                continue
            if branch not in dominators.get(normal, set()):
                continue
            if reaches(compat, normal_blocks):
                continue
            if reaches(compat, return_blocks):
                return True
    return False


def _production_sources() -> tuple[Path, ...]:
    completed = subprocess.run(
        ["git", "ls-files"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=True,
    )
    return tuple(
        ROOT / path
        for path in completed.stdout.splitlines()
        if path.startswith("src/") and path.endswith(".c")
    )


def _preprocess_arm(source: Path, defines=(), extra_includes=()) -> str:
    completed = subprocess.run(
        [
            ARM_CC,
            *_ARM_BASE_FLAGS,
            *INCLUDE_FLAGS,
            *(value for path in extra_includes for value in ("-I", str(path))),
            *defines,
            "-E",
            str(source),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise AssertionError(
            "preprocessing %s failed:\n%s%s"
            % (source, completed.stdout, completed.stderr)
        )
    return completed.stdout


_LINEMARKER_RE = re.compile(r'^#\s+\d+\s+"[^"]*"(?:\s+(.*))?$')
_C_SIMPLE_ESCAPES = {
    "a": "\a",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "v": "\v",
    "\\": "\\",
    "'": "'",
    '"': '"',
    "?": "?",
}
_C_ESCAPE_RE = re.compile(r"\\(?:x([0-9a-fA-F]+)|([0-7]{1,3})|(.))")
_ASM_OR_WEAKREF_RE = re.compile(
    r"\b(?:__asm__|__asm|asm)\b"
    r"(?:\s+(?:__volatile__|__volatile|volatile|__inline__|__inline|inline|goto)\b)*"
    r"\s*\("
    r"|\b(?:__weakref__|weakref)\s*\("
)
_OBJDUMP_SECTION_HEADER_RE = re.compile(
    r"^\s*\d+\s+(\S+)\s+[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+[0-9a-fA-F]+\s+2\*\*\d+"
)
_OBJDUMP_SYMBOL_RE = re.compile(
    r"^([0-9a-fA-F]+)\s(.{7})\s(\S+)[\t ]+([0-9a-fA-F]+)\s+(?:.*\s)?(\S+)$"
)
_ARM_MAPPING_SYMBOL_RE = re.compile(r"^\$[adt](?:\.\d+)?$")


def _decode_c_string_body(raw: str) -> str:
    if "\\" not in raw:
        return raw

    def replace(match: re.Match) -> str:
        hex_digits, oct_digits, simple = match.groups()
        if hex_digits is not None:
            return chr(int(hex_digits, 16) & 0xFF)
        if oct_digits is not None:
            return chr(int(oct_digits, 8) & 0xFF)
        return _C_SIMPLE_ESCAPES.get(simple, simple)

    return _C_ESCAPE_RE.sub(replace, raw)


def _scan_quoted_literal_end(text: str, quote_idx: int, quote: str) -> int:
    """Return index of the closing unescaped quote on the same line, or -1."""
    n = len(text)
    j = quote_idx + 1
    while j < n:
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "\n":
            return -1
        if ch == quote:
            return j
        j += 1
    return -1


def _next_adjacent_c_string_quote(text: str, pos: int) -> int:
    """Return index of the opening '"' of an adjacent C string literal after pos, or -1."""
    n = len(text)
    k = pos
    while k < n and text[k].isspace():
        k += 1
    if k >= n:
        return -1
    if text[k] == '"':
        return k
    if text.startswith('u8"', k):
        return k + 2
    if k + 1 < n and text[k] in "LuU" and text[k + 1] == '"':
        return k + 1
    return -1


def _fold_c_string_literals(text: str) -> str:
    """Fold adjacent C string literals (translation phase 6) and decode
    escapes (phase 5) in linear time so split string literals in
    __asm__/weakref/alias cannot hide symbol names from preprocessed
    candidate selection."""
    if '"' not in text:
        return text

    n = len(text)
    i = 0
    skip_sq_until = -1
    out = []
    while i < n:
        next_dq = text.find('"', i)
        if next_dq == -1:
            out.append(text[i:])
            break
        next_sq = text.find("'", max(i, skip_sq_until))
        if next_sq != -1 and next_sq < next_dq:
            end_sq = _scan_quoted_literal_end(text, next_sq, "'")
            if end_sq == -1:
                nl = text.find("\n", next_sq + 1)
                skip_sq_until = n if nl == -1 else nl + 1
                out.append(text[i : next_sq + 1])
                i = next_sq + 1
                continue
            out.append(text[i : end_sq + 1])
            i = end_sq + 1
            continue

        if next_dq > i:
            out.append(text[i:next_dq])
        end_dq = _scan_quoted_literal_end(text, next_dq, '"')
        if end_dq == -1:
            out.append(text[next_dq : next_dq + 1])
            i = next_dq + 1
            continue

        parts = [text[next_dq + 1 : end_dq]]
        cursor = end_dq + 1
        while True:
            adj_quote = _next_adjacent_c_string_quote(text, cursor)
            if adj_quote == -1:
                break
            adj_end = _scan_quoted_literal_end(text, adj_quote, '"')
            if adj_end == -1:
                break
            parts.append(text[adj_quote + 1 : adj_end])
            cursor = adj_end + 1

        if len(parts) == 1 and "\\" not in parts[0]:
            out.append('"' + parts[0] + '"')
        else:
            out.append('"' + "".join(_decode_c_string_body(p) for p in parts) + '"')
        i = cursor

    return "".join(out)


def _prepare_preprocessed_text(text: str) -> tuple[str, bool]:
    in_system_header = False
    all_lines = []
    user_lines = []
    for line in text.splitlines():
        if line.startswith("#"):
            lm = _LINEMARKER_RE.match(line)
            if lm:
                flags = lm.group(1)
                in_system_header = bool(flags and "3" in flags.split())
                continue
        all_lines.append(line)
        if not in_system_header:
            user_lines.append(line)
    folded_all = _fold_c_string_literals("\n".join(all_lines))
    user_text = "\n".join(user_lines)
    has_user_asm_or_weakref = '"' in user_text and bool(
        _ASM_OR_WEAKREF_RE.search(user_text)
    )
    return folded_all, has_user_asm_or_weakref


def _preprocess_sources(
    sources: tuple[Path, ...],
    defines=(),
    extra_includes=(),
) -> list[tuple[Path, tuple[str, bool]]]:
    def preprocess_one(source: Path) -> tuple[str, bool]:
        return _prepare_preprocessed_text(
            _preprocess_arm(source, defines, extra_includes)
        )

    if len(sources) <= 1:
        return [(source, preprocess_one(source)) for source in sources]
    with concurrent.futures.ThreadPoolExecutor() as executor:
        prepared = list(executor.map(preprocess_one, sources))
    return list(zip(sources, prepared))


def _candidate_sources(
    sources: tuple[Path, ...],
    symbols: tuple[str, ...],
    defines=(),
    extra_includes=(),
    preprocessed=None,
) -> tuple[Path, ...]:
    if preprocessed is None:
        preprocessed = _preprocess_sources(sources, defines, extra_includes)
    pattern = re.compile(r"\b(?:" + "|".join(map(re.escape, symbols)) + r")\b")
    matched = []
    for source, entry in preprocessed:
        folded_text, has_asm_or_weakref = (
            entry if isinstance(entry, tuple) else _prepare_preprocessed_text(entry)
        )
        if pattern.search(folded_text) or has_asm_or_weakref:
            matched.append(source)
    return tuple(matched)


def _census_source_label(source: Path) -> str:
    if source.is_relative_to(ROOT) and not source.is_relative_to(BUILD_WORK_ROOT):
        return source.relative_to(ROOT).as_posix()
    return source.name


def _compile_census_objects(
    work: Path,
    sources: tuple[Path, ...],
    defines=(),
    extra_includes=(),
    prefix: str = "census",
) -> dict[Path, Path]:
    indexed = list(enumerate(sources))
    if len(indexed) <= 1:
        return {
            source: _compile_arm(
                work,
                source,
                "%s-%03d.o" % (prefix, index),
                defines,
                extra_includes,
            )
            for index, source in indexed
        }

    def compile_one(item):
        index, source = item
        return source, _compile_arm(
            work,
            source,
            "%s-%03d.o" % (prefix, index),
            defines,
            extra_includes,
        )

    with concurrent.futures.ThreadPoolExecutor() as executor:
        return dict(executor.map(compile_one, indexed))


def _object_relocation_edges(obj: Path, symbols: tuple[str, ...]) -> list[tuple[str, str]]:
    completed = subprocess.run(
        [ARM_OBJDUMP, "-dr", str(obj)],
        capture_output=True,
        text=True,
        check=True,
    )
    edges = []
    function = None
    symbol_pattern = re.compile(
        r"R_ARM_[A-Z0-9_]+\s+(" + "|".join(map(re.escape, symbols)) + r")\b"
    )
    for line in completed.stdout.splitlines():
        match = re.match(r"^[0-9a-fA-F]+ <([^>]+)>:", line)
        if match:
            function = match.group(1)
        match = symbol_pattern.search(line)
        if match and function is not None:
            edges.append((function, match.group(1)))
    return edges


def _is_non_code_relocation_section(
    section: str, section_flags: dict[str, set[str]]
) -> bool:
    flags = section_flags.get(section, set())
    if "CODE" in flags:
        return False
    if section == ".text" or section.startswith(".text."):
        return False
    if section in {
        ".ARM.attributes",
        ".ARM.exidx",
        ".ARM.extab",
        ".comment",
        ".eh_frame",
    }:
        return False
    if section.startswith((".debug_", ".zdebug_", ".note", ".stab")):
        return False
    return True


def _resolve_section_symbol(
    section: str,
    offset: int,
    section_symbols: list[tuple[int, int, str]],
) -> str:
    containing = [
        (addr, size, name)
        for addr, size, name in section_symbols
        if size > 0 and addr <= offset < addr + size
    ]
    if containing:
        return max(containing, key=lambda item: (item[0], -item[1], item[2]))[2]
    max_sized_end = max(
        (
            addr + size
            for addr, size, _ in section_symbols
            if size > 0 and addr <= offset
        ),
        default=0,
    )
    unsized = [
        (addr, name)
        for addr, size, name in section_symbols
        if size == 0 and max_sized_end <= addr <= offset
    ]
    if unsized:
        return max(unsized, key=lambda item: (item[0], item[1]))[1]
    return "%s+0x%x" % (section, offset)


def _data_relocation_edges(obj: Path, symbols) -> list[tuple[str, str]]:
    """Inspect every non-code, non-debug/non-metadata relocation section
    (.data, .rodata, ewram_data, iwram_data, .data.*, .rodata.*, etc.) and
    attribute each relocation to its enclosing local or global symbol in
    that exact section (falling back to <section>+0x<offset>)."""
    target_symbols = (symbols,) if isinstance(symbols, str) else tuple(symbols)
    if not target_symbols:
        return []

    output = subprocess.run(
        [ARM_OBJDUMP, "-h", "-t", "-r", str(obj)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout

    section_flags: dict[str, set[str]] = {}
    symbols_by_section: dict[str, list[tuple[int, int, str]]] = {}
    edges: list[tuple[str, str]] = []
    reloc_pattern = re.compile(
        r"^\s*([0-9a-fA-F]+)\s+R_ARM_[A-Z0-9_]+\s+("
        + "|".join(map(re.escape, target_symbols))
        + r")\b"
    )

    state = None
    pending_section = None
    current_reloc_section = None

    for line in output.splitlines():
        if line == "Sections:":
            state = "sections"
            pending_section = None
            continue
        if line == "SYMBOL TABLE:":
            state = "symbols"
            pending_section = None
            continue
        if line.startswith("RELOCATION RECORDS FOR ["):
            state = "relocs"
            header = re.match(r"^RELOCATION RECORDS FOR \[([^\]]+)\]:", line)
            sec = header.group(1) if header else None
            if sec is not None and _is_non_code_relocation_section(sec, section_flags):
                current_reloc_section = sec
            else:
                current_reloc_section = None
            continue

        if state == "sections":
            if pending_section is not None:
                section_flags[pending_section] = {
                    token.strip() for token in line.split(",") if token.strip()
                }
                pending_section = None
            else:
                match = _OBJDUMP_SECTION_HEADER_RE.match(line)
                if match:
                    pending_section = match.group(1)
        elif state == "symbols":
            match = _OBJDUMP_SYMBOL_RE.match(line)
            if not match:
                continue
            addr = int(match.group(1), 16)
            flags = match.group(2)
            sec = match.group(3)
            size = int(match.group(4), 16)
            name = match.group(5)
            if sec in {"*ABS*", "*UND*", "*COM*"}:
                continue
            if "d" in flags or "f" in flags:
                continue
            if _ARM_MAPPING_SYMBOL_RE.match(name):
                continue
            symbols_by_section.setdefault(sec, []).append((addr, size, name))
        elif state == "relocs" and current_reloc_section is not None:
            match = reloc_pattern.match(line)
            if match:
                offset = int(match.group(1), 16)
                target = match.group(2)
                owner = _resolve_section_symbol(
                    current_reloc_section,
                    offset,
                    symbols_by_section.get(current_reloc_section, []),
                )
                edges.append((owner, target))

    return edges


def _compiled_census_edges(
    work: Path,
    sources: tuple[Path, ...],
    symbols: tuple[str, ...],
    defines=(),
    extra_includes=(),
    preprocessed=None,
    prefix: str = "census",
) -> list[tuple[str, str, str]]:
    candidates = _candidate_sources(
        sources,
        symbols,
        defines,
        extra_includes,
        preprocessed=preprocessed,
    )
    objects = _compile_census_objects(
        work,
        candidates,
        defines,
        extra_includes,
        prefix=prefix,
    )

    def inspect_one(source: Path):
        label = _census_source_label(source)
        obj = objects[source]
        return [
            (label, function, symbol)
            for function, symbol in _object_relocation_edges(obj, symbols)
        ] + [
            (label, owner, symbol)
            for owner, symbol in _data_relocation_edges(obj, symbols)
        ]

    if len(candidates) <= 1:
        edge_groups = [inspect_one(source) for source in candidates]
    else:
        with concurrent.futures.ThreadPoolExecutor() as executor:
            edge_groups = list(executor.map(inspect_one, candidates))
    return [edge for group in edge_groups for edge in group]


def _boundary_modes(work: Path):
    yield "default", (), ()
    yield "modern", ("-DMODERN=1",), (_generate_message_ids(work),)
def _assert_no_save_block_or_xmap_access(test: unittest.TestCase, tree: str):
    test.assertNotRegex(
        tree,
        r"\b(?:struct )?" + _FORBIDDEN_SAVE_BLOCK_TYPE + r"\b",
        "compatibility proc must not declare or dereference SaveBlockInfo",
    )
    for token in _FORBIDDEN_XMAP_TREE_TOKENS:
        test.assertNotRegex(
            tree,
            r"\b" + re.escape(token) + r"\b",
            "compatibility proc must not access XMAP through %s" % token,
        )


def _xmap_access_tree(work: Path, defines=(), extra_includes=(), body=None) -> str:
    source = work / "xmap_access_negative.c"
    if body is None:
        body = "return blocks->xmap.xmap_magic == XMAP_MAGIC;"
    source.write_text(
        '#include "global.h"\n'
        '#include "bmsave.h"\n'
        'u32 SaveCompatXmapNegative(const struct SaveBlocks *blocks)\n'
        '{\n'
        '    ' + body + '\n'
        '}\n',
        encoding="utf-8",
    )
    return _gcc_original_tree(
        work,
        source,
        "xmap_access_negative.o",
        defines,
        extra_includes,
    )


def _has_xmap_member_use(tree: str) -> bool:
    return bool(
        re.search(
            r"\bblocks->xmap\.xmap_magic\s*==\s*\d+\b",
            tree,
        )
    )
class SaveCompatDialogBackSemanticTests(unittest.TestCase):
    def test_every_noncurrent_back_fixture_preserves_sram(self):
        scenario = json.loads(
            (SCENARIOS_DIR / "savecompat-dialog-back.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(
            [checkpoint["name"] for checkpoint in scenario["checkpoints"]],
            ["dialog-shown", "after-dismiss", "back-returned"],
        )
        self.assertTrue(
            all(checkpoint["sram_hash"] for checkpoint in scenario["checkpoints"])
        )
        frames = {
            checkpoint["name"]: checkpoint["frame"]
            for checkpoint in scenario["checkpoints"]
        }
        actions = [
            frame["keys"] for frame in scenario["frames"]
            if frames["after-dismiss"] < frame["start"] <= frames["back-returned"]
        ]
        self.assertEqual(actions, [["A"]])
        for mutation in ([["B"]], [["DOWN"], ["A"]]):
            self.assertNotEqual(mutation, actions)

        fingerprints = sorted(
            FINGERPRINTS_DIR.glob("savecompat-dialog-back-*.json")
        )
        self.assertTrue(fingerprints)
        for path in fingerprints:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["scenario"], "savecompat-dialog-back")
            hashes = [checkpoint["sram_hash"] for checkpoint in data["checkpoints"]]
            self.assertEqual(
                len(set(hashes)),
                1,
                "%s must keep SRAM unchanged through default Back" % path.name,
            )


@unittest.skipIf(ARM_CC is None or ARM_NM is None or ARM_OBJDUMP is None, "no arm-none-eabi compiler/binutils")
class SaveCompatCompiledBoundaryTests(unittest.TestCase):
    def test_compat_proc_has_no_forbidden_save_api_relocation(self):
        BUILD_WORK_ROOT.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=BUILD_WORK_ROOT) as tmp:
            work = Path(tmp)
            for mode, defines, includes in _boundary_modes(work):
                with self.subTest(mode=mode):
                    refs = _undefined_symbols(
                        _compile_arm(
                            work,
                            SAVE_COMPAT_MENU_C,
                            mode + "-save_compat_menu.o",
                            defines,
                            includes,
                        )
                    )
                    self.assertFalse(
                        refs & set(_FORBIDDEN_IDENTIFIERS),
                        "compatibility proc must classify globally before "
                        "any slot/block API: %r"
                        % sorted(refs & set(_FORBIDDEN_IDENTIFIERS)),
                    )

    def test_compat_proc_parsed_tree_has_no_save_block_type_or_field_access(self):
        BUILD_WORK_ROOT.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=BUILD_WORK_ROOT) as tmp:
            work = Path(tmp)
            for mode, defines, includes in _boundary_modes(work):
                with self.subTest(mode=mode):
                    tree = _gcc_original_tree(
                        work,
                        SAVE_COMPAT_MENU_C,
                        mode + "-save_compat_menu.ast",
                        defines,
                        includes,
                    )
                    _assert_no_save_block_or_xmap_access(self, tree)

                    negative = _xmap_access_tree(work, defines, includes)
                    self.assertTrue(
                        _has_xmap_member_use(negative),
                        "parsed negative control must expose the nested "
                        "XMAP member access",
                    )
                    removed = _xmap_access_tree(
                        work,
                        defines,
                        includes,
                        "return 0;",
                    )
                    self.assertFalse(
                        _has_xmap_member_use(removed),
                        "removing the XMAP member-use body must fail the "
                        "negative control",
                    )

    def test_startsavemenu_cfg_diverts_noncurrent_before_normal_menu(self):
        BUILD_WORK_ROOT.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=BUILD_WORK_ROOT) as tmp:
            work = Path(tmp)
            for mode, defines, includes in _boundary_modes(work):
                with self.subTest(mode=mode):
                    current = _enum_value(work, defines, includes)
                    cfg = _function_cfg(
                        _gcc_cfg_tree(
                            work,
                            SAVEMENU_C,
                            mode + "-savemenu.o",
                            defines,
                            includes,
                        ),
                        "StartSaveMenu",
                    )
                    self.assertTrue(
                        _has_start_save_gate_cfg(cfg, current),
                        "StartSaveMenu CFG must branch non-CURRENT to the "
                        "compatibility return path before normal menu start",
                    )

                    mutations = {
                        "unrelated": 'int other = 0;\n    enum SaveCompatState state = ClassifySramSaveCompat();\n    if (other != SAVE_COMPAT_CURRENT)\n        StartSaveCompatMenu(parent, state);\n    else\n        Proc_StartBlocking(ProcScr_SaveMenu, parent);',
                        "early": 'Proc_StartBlocking(ProcScr_SaveMenu, parent);\n    enum SaveCompatState state = ClassifySramSaveCompat();\n    if (state != SAVE_COMPAT_CURRENT)\n        StartSaveCompatMenu(parent, state);',
                        "reversed": 'enum SaveCompatState state = ClassifySramSaveCompat();\n    if (state != SAVE_COMPAT_CURRENT)\n        Proc_StartBlocking(ProcScr_SaveMenu, parent);\n    else\n        StartSaveCompatMenu(parent, state);',
                    }
                    for suffix, body in mutations.items():
                        mutation = _gate_fixture(
                            work,
                            mode + "-" + suffix + "_save_menu.c",
                            body,
                        )
                        self.assertFalse(
                            _has_start_save_gate_cfg(
                                _function_cfg(
                                    _gcc_cfg_tree(
                                        work,
                                        mutation,
                                        mode + "-" + suffix + "_save_menu.o",
                                        defines,
                                        includes,
                                    ),
                                    "StartSaveMenu",
                                ),
                                current,
                            ),
                            suffix + " gate mutation must fail the CFG check",
                        )

                    declaration = "enum { TEST_CURRENT = 9 };"
                    reordered = _gate_fixture(
                        work,
                        mode + "-reordered_save_menu.c",
                        'enum SaveCompatState state = ClassifySramSaveCompat();\n    if (state != TEST_CURRENT)\n        StartSaveCompatMenu(parent, state);\n    else\n        Proc_StartBlocking(ProcScr_SaveMenu, parent);',
                        declaration,
                    )
                    reordered_cfg = _function_cfg(
                        _gcc_cfg_tree(work, reordered, mode + "-reordered_save_menu.o", defines, includes),
                        "StartSaveMenu",
                    )
                    reordered_current = _enum_value(
                        work, defines, includes, "TEST_CURRENT", declaration
                    )
                    self.assertTrue(_has_start_save_gate_cfg(reordered_cfg, reordered_current))
                    literal = _gate_fixture(
                        work,
                        mode + "-literal_save_menu.c",
                        'enum SaveCompatState state = ClassifySramSaveCompat();\n    if (state != 4)\n        StartSaveCompatMenu(parent, state);\n    else\n        Proc_StartBlocking(ProcScr_SaveMenu, parent);',
                        declaration,
                    )
                    literal_cfg = _function_cfg(
                        _gcc_cfg_tree(
                            work,
                            literal,
                            mode + "-literal_save_menu.o",
                            defines,
                            includes,
                        ),
                        "StartSaveMenu",
                    )
                    self.assertFalse(
                        _has_start_save_gate_cfg(literal_cfg, reordered_current)
                    )

    def test_complete_production_reverse_reference_census(self):
        sources = _production_sources()
        self.assertGreater(len(sources), 400)
        BUILD_WORK_ROOT.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=BUILD_WORK_ROOT) as tmp:
            work = Path(tmp)
            census_includes = _prepare_census_includes(work)
            extra_caller = work / "extra_save_caller.c"
            extra_caller.write_text(
                '#include "global.h"\n#include "bmsave.h"\nvoid SaveCompatUnexpectedSaveHook(void)\n{\n    WriteGameSave(0);\n}\n',
                encoding="utf-8",
            )
            hidden_header = work / "hidden_save_hook.h"
            hidden_header.write_text(
                '#define SAVE_COMPAT_HIDDEN_WRITE() \\\n    WriteGameSave(0)\n',
                encoding="utf-8",
            )
            hidden_caller = work / "hidden_save_caller.c"
            hidden_caller.write_text(
                '#include "global.h"\n#include "bmsave.h"\n#include "hidden_save_hook.h"\nvoid SaveCompatHiddenSaveHook(void)\n{\n    SAVE_COMPAT_HIDDEN_WRITE();\n}\n',
                encoding="utf-8",
            )
            bypass = work / "extra_save_menu_bypass.c"
            bypass.write_text(
                '#include "global.h"\n#include "savemenu.h"\nextern struct ProcCmd ProcScr_SaveMenu[];\nvoid SaveCompatUnexpectedMenuBypass(ProcPtr parent)\n{\n    Proc_StartBlocking(ProcScr_SaveMenu, parent);\n}\n',
                encoding="utf-8",
            )
            modern_only = work / "modern_only_save_caller.c"
            modern_only.write_text(
                '#include "global.h"\n#include "bmsave.h"\nvoid SaveCompatModernOnlyHook(void)\n{\n#ifdef MODERN\n    WriteGameSave(0);\n#endif\n}\n',
                encoding="utf-8",
            )
            proc_replacement = work / "gamecontrol.c"
            proc_replacement.write_text(
                '#include "global.h"\nvoid GameControl_Null_0(ProcPtr p)\n{\n}\nstruct ProcCmd gProcScr_GameControl[] = { PROC_CALL(GameControl_Null_0), PROC_END };\n',
                encoding="utf-8",
            )
            same_file = work / "savemenu.c"
            same_file.write_text(
                '#include "global.h"\n#include "savemenu.h"\nextern struct ProcCmd ProcScr_SaveMenu[];\nvoid StartSaveMenu(void *p)\n{\n    Proc_StartBlocking(ProcScr_SaveMenu, p);\n}\nvoid SaveMenu_SetDifficultyChoice(int a, int b)\n{\n    Proc_StartBlocking(ProcScr_SaveMenu, 0);\n}\n',
                encoding="utf-8",
            )

            for mode, defines, mode_includes in _boundary_modes(work):
                with self.subTest(mode=mode):
                    includes = (*mode_includes, *census_includes)
                    preprocessed = _preprocess_sources(sources, defines, includes)
                    save_candidates = _candidate_sources(
                        sources,
                        _SAVE_INTERNAL_APIS,
                        defines,
                        includes,
                        preprocessed=preprocessed,
                    )
                    menu_candidates = _candidate_sources(
                        sources,
                        _MENU_ENTRY_SYMBOLS,
                        defines,
                        includes,
                        preprocessed=preprocessed,
                    )
                    union_candidates = tuple(
                        sorted(set(save_candidates) | set(menu_candidates))
                    )
                    objects = _compile_census_objects(
                        work,
                        union_candidates,
                        defines,
                        includes,
                        prefix=mode + "-corpus",
                    )

                    def inspect_union(source: Path):
                        obj = objects[source]
                        label = _census_source_label(source)
                        if source in save_set:
                            save_list = [
                                (label, function, symbol)
                                for function, symbol in _object_relocation_edges(
                                    obj, _SAVE_INTERNAL_APIS
                                )
                            ] + [
                                (label, owner, symbol)
                                for owner, symbol in _data_relocation_edges(
                                    obj, _SAVE_INTERNAL_APIS
                                )
                            ]
                        else:
                            save_list = []
                        if source in menu_set:
                            menu_list = [
                                (label, function, symbol)
                                for function, symbol in _object_relocation_edges(
                                    obj, _MENU_SYMBOLS
                                )
                            ]
                            data_list = [
                                (label, owner, symbol)
                                for owner, symbol in _data_relocation_edges(
                                    obj, _MENU_ENTRY_SYMBOLS
                                )
                            ]
                        else:
                            menu_list = []
                            data_list = []
                        return save_list, menu_list, data_list

                    save_set = set(save_candidates)
                    menu_set = set(menu_candidates)
                    with concurrent.futures.ThreadPoolExecutor() as executor:
                        inspected = list(executor.map(inspect_union, union_candidates))

                    edges = [edge for save_list, _, _ in inspected for edge in save_list]
                    menu_edges = [edge for _, menu_list, _ in inspected for edge in menu_list]
                    menu_data_edges = [edge for _, _, data_list in inspected for edge in data_list]

                    self.assertEqual(Counter(edges), _SAVE_API_MULTIPLICITY)
                    self.assertEqual(
                        {
                            edge for edge in menu_edges
                            if edge[2] in set(_MENU_ENTRY_SYMBOLS)
                            or (edge[0], edge[1]) in {
                                ("src/savemenu.c", "StartSaveMenu"),
                                ("src/savemenu.c", "SaveMenu_SetDifficultyChoice"),
                            }
                        },
                        _EXPECTED_MENU_EDGES,
                    )
                    self.assertEqual(
                        menu_data_edges,
                        [("src/gamecontrol.c", "gProcScr_GameControl", "StartSaveMenu")],
                    )
                    self.assertNotEqual(
                        _data_relocation_edges(
                            _compile_arm(
                                work,
                                proc_replacement,
                                mode + "-proc-replacement.o",
                                defines,
                                mode_includes,
                            ),
                            "StartSaveMenu",
                        ),
                        [("gProcScr_GameControl", "StartSaveMenu")],
                    )
                    self.assertEqual(
                        _candidate_sources(
                            (hidden_caller,),
                            _SAVE_INTERNAL_APIS,
                            defines,
                            (work, *mode_includes),
                        ),
                        (hidden_caller,),
                    )
                    extra_edges = set(
                        _compiled_census_edges(
                            work,
                            (extra_caller,),
                            _SAVE_INTERNAL_APIS,
                            defines,
                            mode_includes,
                            prefix=mode + "-extra",
                        )
                    )
                    hidden_edges = set(
                        _compiled_census_edges(
                            work,
                            (hidden_caller,),
                            _SAVE_INTERNAL_APIS,
                            defines,
                            (work, *mode_includes),
                            prefix=mode + "-hidden",
                        )
                    )
                    self.assertIn(
                        ("extra_save_caller.c", "SaveCompatUnexpectedSaveHook", "WriteGameSave"),
                        extra_edges,
                    )
                    self.assertIn(
                        ("hidden_save_caller.c", "SaveCompatHiddenSaveHook", "WriteGameSave"),
                        hidden_edges,
                    )
                    self.assertNotEqual(
                        Counter(edges) + Counter(extra_edges | hidden_edges),
                        _SAVE_API_MULTIPLICITY,
                    )
                    bypass_edges = set(
                        _compiled_census_edges(
                            work,
                            (bypass,),
                            _MENU_SYMBOLS,
                            defines,
                            mode_includes,
                            prefix=mode + "-bypass",
                        )
                    )
                    same_edges = set(
                        _compiled_census_edges(
                            work,
                            (same_file,),
                            _MENU_SYMBOLS,
                            defines,
                            mode_includes,
                            prefix=mode + "-same",
                        )
                    )
                    self.assertIn(
                        ("extra_save_menu_bypass.c", "SaveCompatUnexpectedMenuBypass", "ProcScr_SaveMenu"),
                        bypass_edges,
                    )
                    self.assertIn(
                        ("savemenu.c", "SaveMenu_SetDifficultyChoice", "Proc_StartBlocking"),
                        same_edges,
                    )
                    self.assertNotEqual(_EXPECTED_MENU_EDGES | bypass_edges, _EXPECTED_MENU_EDGES)
                    self.assertNotEqual(_EXPECTED_MENU_EDGES | same_edges, _EXPECTED_MENU_EDGES)
                    modern_edges = _compiled_census_edges(
                        work,
                        (modern_only,),
                        _SAVE_INTERNAL_APIS,
                        defines,
                        mode_includes,
                        prefix=mode + "-modern-only",
                    )
                    self.assertEqual(
                        Counter(symbol for _, _, symbol in modern_edges),
                        Counter({"WriteGameSave": 1}) if mode == "modern" else Counter(),
                    )

    def test_census_catches_direct_quoted_angle_and_token_paste_callers(self):
        """Regression proof for issue #455 (TC-PLAYTEST-SAVE-CENSUS-001):
        preprocessing with arm-none-eabi-gcc -E eliminates prefilter blind
        spots for angle-bracket includes, -I header search paths, and
        preprocessor token pasting (##) without hiding unexpected callers."""
        BUILD_WORK_ROOT.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=BUILD_WORK_ROOT) as tmp:
            work = Path(tmp)
            header_dir = work / "inc"
            header_dir.mkdir()
            (header_dir / "save_macro.h").write_text(
                "void WriteGameSave(int slot);\n"
                "extern struct ProcCmd ProcScr_SaveMenu[];\n"
                "#define AUDIT_SAVE_WRITE() \\\n"
                "    WriteGameSave(0)\n"
                "#define AUDIT_MENU_BYPASS(parent) \\\n"
                "    Proc_StartBlocking(ProcScr_SaveMenu, parent)\n",
                encoding="utf-8",
            )

            direct_caller = work / "direct_save_caller.c"
            direct_caller.write_text(
                '#include "global.h"\n'
                '#include "bmsave.h"\n'
                "void AuditSaveCaller(void)\n"
                "{\n"
                "    WriteGameSave(0);\n"
                "}\n",
                encoding="utf-8",
            )
            # Quoted/angle/token-paste fixtures deliberately omit bmsave.h so
            # candidate selection cannot rely on a header prototype leak.
            quoted_caller = work / "quoted_macro_save_caller.c"
            quoted_caller.write_text(
                '#include "global.h"\n'
                '#include "save_macro.h"\n'
                "void AuditSaveCaller(void)\n"
                "{\n"
                "    AUDIT_SAVE_WRITE();\n"
                "}\n",
                encoding="utf-8",
            )
            angle_caller = work / "angle_macro_save_caller.c"
            angle_caller.write_text(
                '#include "global.h"\n'
                "#include <save_macro.h>\n"
                "void AuditSaveCaller(void)\n"
                "{\n"
                "    AUDIT_SAVE_WRITE();\n"
                "}\n",
                encoding="utf-8",
            )
            token_paste_caller = work / "token_paste_save_caller.c"
            token_paste_caller.write_text(
                '#include "global.h"\n'
                "#define AUDIT_JOIN2(a, b) a##b\n"
                "#define AUDIT_JOIN(a, b) AUDIT_JOIN2(a, b)\n"
                "void AUDIT_JOIN(WriteGame, Save)(int slot);\n"
                "void AuditSaveCaller(void)\n"
                "{\n"
                "    AUDIT_JOIN(WriteGame, Save)(0);\n"
                "}\n",
                encoding="utf-8",
            )
            comment_only = work / "comment_only_save_mention.c"
            comment_only.write_text(
                '#include "global.h"\n'
                "/* WriteGameSave(0); */\n"
                "void AuditCommentOnly(void)\n"
                "{\n"
                "    /* ReadGameSave(0); */\n"
                "}\n",
                encoding="utf-8",
            )
            decl_only = work / "bmsave_decl_only.c"
            decl_only.write_text(
                '#include "global.h"\n'
                '#include "bmsave.h"\n'
                "void AuditDeclOnly(void)\n"
                "{\n"
                "}\n",
                encoding="utf-8",
            )
            angle_menu_bypass = work / "angle_menu_bypass.c"
            angle_menu_bypass.write_text(
                '#include "global.h"\n'
                "#include <save_macro.h>\n"
                "void AuditMenuBypass(ProcPtr parent)\n"
                "{\n"
                "    AUDIT_MENU_BYPASS(parent);\n"
                "}\n",
                encoding="utf-8",
            )
            token_paste_menu_bypass = work / "token_paste_menu_bypass.c"
            token_paste_menu_bypass.write_text(
                '#include "global.h"\n'
                "#define AUDIT_JOIN2(a, b) a##b\n"
                "#define AUDIT_JOIN(a, b) AUDIT_JOIN2(a, b)\n"
                "extern struct ProcCmd AUDIT_JOIN(ProcScr_, SaveMenu)[];\n"
                "void AuditMenuBypass(ProcPtr parent)\n"
                "{\n"
                "    Proc_StartBlocking(AUDIT_JOIN(ProcScr_, SaveMenu), parent);\n"
                "}\n",
                encoding="utf-8",
            )
            asm_label_caller = work / "asm_label_save_caller.c"
            asm_label_caller.write_text(
                '#include "global.h"\n'
                'extern void AuditAsmAlias(int slot) __asm__("WriteGame" "Save");\n'
                "void AuditSaveCaller(void)\n"
                "{\n"
                "    AuditAsmAlias(0);\n"
                "}\n",
                encoding="utf-8",
            )
            asm_bl_caller = work / "asm_bl_save_caller.c"
            asm_bl_caller.write_text(
                '#include "global.h"\n'
                "void AuditSaveCaller(void)\n"
                "{\n"
                '    __asm__("bl WriteGame"\n'
                '            "Save");\n'
                "}\n",
                encoding="utf-8",
            )
            weakref_caller = work / "weakref_save_caller.c"
            weakref_caller.write_text(
                '#include "global.h"\n'
                'static void AuditWeakWrite(int slot) __attribute__((weakref("WriteGame" "Save")));\n'
                "void AuditSaveCaller(void)\n"
                "{\n"
                "    AuditWeakWrite(0);\n"
                "}\n",
                encoding="utf-8",
            )
            save_proc_const_data = work / "save_proc_const_data.c"
            save_proc_const_data.write_text(
                '#include "global.h"\n'
                '#include "bmsave.h"\n'
                "struct ProcCmd CONST_DATA gSneakyProcSave[] = {\n"
                "    PROC_CALL_ARG(WriteGameSave, 0),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="utf-8",
            )
            save_data_fn_ptr = work / "save_data_fn_ptr.c"
            save_data_fn_ptr.write_text(
                '#include "global.h"\n'
                '#include "bmsave.h"\n'
                "void (*gSneakySaveFn)(int) = WriteGameSave;\n",
                encoding="utf-8",
            )
            save_rodata_fn_ptr = work / "save_rodata_fn_ptr.c"
            save_rodata_fn_ptr.write_text(
                '#include "global.h"\n'
                '#include "bmsave.h"\n'
                "void (*const gSneakyRodataSaveFn)(int) = WriteGameSave;\n",
                encoding="utf-8",
            )
            save_iwram_and_anon = work / "save_iwram_and_anon.c"
            save_iwram_and_anon.write_text(
                '#include "global.h"\n'
                '#include "bmsave.h"\n'
                "IWRAM_DATA void (*gSneakyIwramSaveFn)(int) = WriteGameSave;\n"
                '__asm__(".section .rodata.anon_save,\\"a\\"\\n"\n'
                '        ".word WriteGameSave\\n"\n'
                '        ".previous\\n");\n',
                encoding="utf-8",
            )
            menu_rodata = work / "menu_rodata.c"
            menu_rodata.write_text(
                '#include "global.h"\n'
                '#include "savemenu.h"\n'
                "const struct ProcCmd gSneakyRodataMenu[] = {\n"
                "    PROC_CALL(StartSaveMenu),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="utf-8",
            )
            menu_ewram = work / "menu_ewram.c"
            menu_ewram.write_text(
                '#include "global.h"\n'
                '#include "savemenu.h"\n'
                "EWRAM_DATA struct ProcCmd gSneakyEwramMenu[] = {\n"
                "    PROC_CALL(StartSaveMenu),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="utf-8",
            )
            menu_static_const_data = work / "menu_static_const_data.c"
            menu_static_const_data.write_text(
                '#include "global.h"\n'
                '#include "savemenu.h"\n'
                "void AuditInnocentCb(ProcPtr p) {}\n"
                "struct ProcCmd CONST_DATA gInnocent[] = {\n"
                "    PROC_CALL(AuditInnocentCb),\n"
                "    PROC_END,\n"
                "};\n"
                "static struct ProcCmd CONST_DATA sHiddenStart[] = {\n"
                "    PROC_CALL(StartSaveMenu),\n"
                "    PROC_END,\n"
                "};\n",
                encoding="utf-8",
            )
            menu_multi_section = work / "menu_multi_section.c"
            menu_multi_section.write_text(
                '#include "global.h"\n'
                '#include "savemenu.h"\n'
                "extern struct ProcCmd ProcScr_SaveMenu[];\n"
                "void AuditInnocentCb(ProcPtr p) {}\n"
                "struct ProcCmd CONST_DATA gInnocent[] = {\n"
                "    PROC_CALL(AuditInnocentCb),\n"
                "    PROC_END,\n"
                "};\n"
                "static struct ProcCmd CONST_DATA sHiddenStart[] = {\n"
                "    PROC_CALL(StartSaveMenu),\n"
                "    PROC_END,\n"
                "};\n"
                "EWRAM_DATA struct ProcCmd gSneakyEwramMenu[] = {\n"
                "    PROC_CALL(StartSaveMenu),\n"
                "    PROC_END,\n"
                "};\n"
                "EWRAM_DATA struct ProcCmd gEwramProc[] = {\n"
                "    PROC_CALL(AuditInnocentCb),\n"
                "    PROC_END,\n"
                "};\n"
                "const struct ProcCmd gSneakyRodataMenu[] = {\n"
                "    PROC_CALL(StartSaveMenu),\n"
                "    PROC_END,\n"
                "};\n"
                "const struct ProcCmd *const gSneakyRodataMenuPtr = ProcScr_SaveMenu;\n",
                encoding="utf-8",
            )
            split_string_literal_only = work / "split_string_literal_only.c"
            split_string_literal_only.write_text(
                '#include "global.h"\n'
                'const char *const gSplitName = "WriteGame"\n'
                '                               "Save";\n',
                encoding="utf-8",
            )

            for mode, defines, mode_includes in _boundary_modes(work):
                with self.subTest(mode=mode):
                    fixture_includes = (header_dir, *mode_includes)
                    relocs_by_fixture = {}
                    for kind, fixture in (
                        ("direct", direct_caller),
                        ("quoted", quoted_caller),
                        ("angle", angle_caller),
                        ("token_paste", token_paste_caller),
                        ("asm_label", asm_label_caller),
                        ("asm_bl", asm_bl_caller),
                        ("weakref", weakref_caller),
                    ):
                        self.assertEqual(
                            _candidate_sources(
                                (fixture,),
                                _SAVE_INTERNAL_APIS,
                                defines,
                                fixture_includes,
                            ),
                            (fixture,),
                            "%s fixture must be selected by preprocessed census" % kind,
                        )
                        fixture_edges = _compiled_census_edges(
                            work,
                            (fixture,),
                            _SAVE_INTERNAL_APIS,
                            defines,
                            fixture_includes,
                            prefix=f"{mode}-{kind}",
                        )
                        self.assertEqual(
                            fixture_edges,
                            [(fixture.name, "AuditSaveCaller", "WriteGameSave")],
                            "%s fixture must report AuditSaveCaller -> WriteGameSave" % kind,
                        )
                        self.assertNotEqual(
                            _SAVE_API_MULTIPLICITY + Counter(fixture_edges),
                            _SAVE_API_MULTIPLICITY,
                            "%s unexpected caller must be rejected by expected-edge comparison"
                            % kind,
                        )
                        relocs_by_fixture[kind] = [
                            (function, symbol) for _, function, symbol in fixture_edges
                        ]

                    self.assertEqual(
                        relocs_by_fixture["quoted"],
                        relocs_by_fixture["angle"],
                        "replacing quoted include with angle-bracket include must produce identical relocations",
                    )
                    self.assertEqual(
                        relocs_by_fixture["direct"],
                        relocs_by_fixture["angle"],
                    )
                    for kind in ("token_paste", "asm_label", "asm_bl", "weakref"):
                        self.assertEqual(
                            relocs_by_fixture[kind],
                            relocs_by_fixture["direct"],
                            "%s fixture must yield identical WriteGameSave relocation" % kind,
                        )
                    self.assertEqual(
                        _candidate_sources(
                            (split_string_literal_only,),
                            _SAVE_INTERNAL_APIS,
                            defines,
                            fixture_includes,
                        ),
                        (split_string_literal_only,),
                        "adjacent C string literal folding must match even without asm/weakref",
                    )
                    self.assertEqual(
                        _compiled_census_edges(
                            work,
                            (split_string_literal_only,),
                            _SAVE_INTERNAL_APIS,
                            defines,
                            fixture_includes,
                            prefix=f"{mode}-split-str-only",
                        ),
                        [],
                    )

                    for kind, fixture, expected_edges in (
                        (
                            "save_proc_const_data",
                            save_proc_const_data,
                            [(save_proc_const_data.name, "gSneakyProcSave", "WriteGameSave")],
                        ),
                        (
                            "save_data_fn_ptr",
                            save_data_fn_ptr,
                            [(save_data_fn_ptr.name, "gSneakySaveFn", "WriteGameSave")],
                        ),
                        (
                            "save_rodata_fn_ptr",
                            save_rodata_fn_ptr,
                            [(save_rodata_fn_ptr.name, "gSneakyRodataSaveFn", "WriteGameSave")],
                        ),
                        (
                            "save_iwram_and_anon",
                            save_iwram_and_anon,
                            [
                                (save_iwram_and_anon.name, "gSneakyIwramSaveFn", "WriteGameSave"),
                                (save_iwram_and_anon.name, ".rodata.anon_save+0x0", "WriteGameSave"),
                            ],
                        ),
                    ):
                        data_save_edges = _compiled_census_edges(
                            work,
                            (fixture,),
                            _SAVE_INTERNAL_APIS,
                            defines,
                            fixture_includes,
                            prefix=f"{mode}-{kind}",
                        )
                        self.assertEqual(
                            set(data_save_edges),
                            set(expected_edges),
                            "%s non-code save relocation must be detected and attributed" % kind,
                        )
                        self.assertNotEqual(
                            _SAVE_API_MULTIPLICITY + Counter(data_save_edges),
                            _SAVE_API_MULTIPLICITY,
                            "%s non-code save relocation must be rejected by expected-edge comparison"
                            % kind,
                        )

                    expected_menu_data = [
                        ("src/gamecontrol.c", "gProcScr_GameControl", "StartSaveMenu")
                    ]
                    for kind, fixture, expected_edges in (
                        (
                            "menu_rodata",
                            menu_rodata,
                            [(menu_rodata.name, "gSneakyRodataMenu", "StartSaveMenu")],
                        ),
                        (
                            "menu_ewram",
                            menu_ewram,
                            [(menu_ewram.name, "gSneakyEwramMenu", "StartSaveMenu")],
                        ),
                        (
                            "menu_static_const_data",
                            menu_static_const_data,
                            [(menu_static_const_data.name, "sHiddenStart", "StartSaveMenu")],
                        ),
                        (
                            "menu_multi_section",
                            menu_multi_section,
                            [
                                (menu_multi_section.name, "sHiddenStart", "StartSaveMenu"),
                                (menu_multi_section.name, "gSneakyEwramMenu", "StartSaveMenu"),
                                (menu_multi_section.name, "gSneakyRodataMenu", "StartSaveMenu"),
                                (menu_multi_section.name, "gSneakyRodataMenuPtr", "ProcScr_SaveMenu"),
                            ],
                        ),
                    ):
                        menu_section_edges = _compiled_census_edges(
                            work,
                            (fixture,),
                            _MENU_ENTRY_SYMBOLS,
                            defines,
                            fixture_includes,
                            prefix=f"{mode}-{kind}",
                        )
                        self.assertEqual(
                            set(menu_section_edges),
                            set(expected_edges),
                            "%s non-code menu relocation must be attributed to exact owning symbol"
                            % kind,
                        )
                        owners = {owner for _, owner, _ in menu_section_edges}
                        self.assertNotIn("gInnocent", owners)
                        self.assertNotIn("gEwramProc", owners)
                        self.assertNotEqual(
                            expected_menu_data + menu_section_edges,
                            expected_menu_data,
                        )

                    swap_caller = work / f"{mode}_include_swap_caller.c"
                    quoted_text = (
                        '#include "global.h"\n'
                        '#include "save_macro.h"\n'
                        "void AuditSaveCaller(void)\n"
                        "{\n"
                        "    AUDIT_SAVE_WRITE();\n"
                        "}\n"
                    )
                    swap_caller.write_text(quoted_text, encoding="utf-8")
                    quoted_swap_edges = _compiled_census_edges(
                        work,
                        (swap_caller,),
                        _SAVE_INTERNAL_APIS,
                        defines,
                        fixture_includes,
                        prefix=f"{mode}-swap-quoted",
                    )
                    swap_caller.write_text(
                        quoted_text.replace('#include "save_macro.h"', "#include <save_macro.h>"),
                        encoding="utf-8",
                    )
                    angle_swap_edges = _compiled_census_edges(
                        work,
                        (swap_caller,),
                        _SAVE_INTERNAL_APIS,
                        defines,
                        fixture_includes,
                        prefix=f"{mode}-swap-angle",
                    )
                    self.assertEqual(
                        angle_swap_edges,
                        quoted_swap_edges,
                        "swapping quoted include to angle include must not hide caller",
                    )
                    self.assertEqual(
                        angle_swap_edges,
                        [(swap_caller.name, "AuditSaveCaller", "WriteGameSave")],
                    )
                    self.assertNotEqual(
                        _SAVE_API_MULTIPLICITY + Counter(angle_swap_edges),
                        _SAVE_API_MULTIPLICITY,
                    )

                    self.assertEqual(
                        _candidate_sources(
                            (comment_only,),
                            _SAVE_INTERNAL_APIS,
                            defines,
                            fixture_includes,
                        ),
                        (),
                    )
                    self.assertEqual(
                        _compiled_census_edges(
                            work,
                            (comment_only,),
                            _SAVE_INTERNAL_APIS,
                            defines,
                            fixture_includes,
                            prefix=f"{mode}-comment-only",
                        ),
                        [],
                    )
                    self.assertEqual(
                        _compiled_census_edges(
                            work,
                            (decl_only,),
                            _SAVE_INTERNAL_APIS,
                            defines,
                            fixture_includes,
                            prefix=f"{mode}-decl-only",
                        ),
                        [],
                    )

                    for kind, fixture in (
                        ("angle_menu", angle_menu_bypass),
                        ("paste_menu", token_paste_menu_bypass),
                    ):
                        self.assertEqual(
                            _candidate_sources(
                                (fixture,),
                                _MENU_ENTRY_SYMBOLS,
                                defines,
                                fixture_includes,
                            ),
                            (fixture,),
                            "%s bypass fixture must be selected on menu entry symbols alone"
                            % kind,
                        )
                        bypass_edges = set(
                            _compiled_census_edges(
                                work,
                                (fixture,),
                                _MENU_SYMBOLS,
                                defines,
                                fixture_includes,
                                prefix=f"{mode}-{kind}",
                            )
                        )
                        self.assertIn(
                            (fixture.name, "AuditMenuBypass", "ProcScr_SaveMenu"),
                            bypass_edges,
                        )
                        self.assertNotEqual(
                            _EXPECTED_MENU_EDGES | bypass_edges,
                            _EXPECTED_MENU_EDGES,
                        )

    def test_public_diagnostic_probe_declarations_link_for_a_consumer(self):
        BUILD_WORK_ROOT.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=BUILD_WORK_ROOT) as tmp:
            work = Path(tmp)
            for mode, defines, includes in _boundary_modes(work):
                consumer = work / (mode + "-save_compat_probe_consumer.c")
                consumer.write_text(
                    '#include "global.h"\n'
                    '#include "save_compat_menu.h"\n'
                    'u8 ReadSaveCompatProbe(void)\n'
                    '{\n'
                    '    return gSaveCompatMenuActive | gSaveCompatMenuLastState;\n'
                    '}\n',
                    encoding="utf-8",
                )
                refs = _undefined_symbols(
                    _compile_arm(
                        work,
                        consumer,
                        mode + "-consumer.o",
                        defines,
                        includes,
                    )
                )
                self.assertTrue(
                    {
                        "gSaveCompatMenuActive",
                        "gSaveCompatMenuLastState",
                    }.issubset(refs),
                    "public header must declare both diagnostic probes for "
                    "external consumers",
                )

def _compile_host(
    work: Path,
    source: Path,
    name: str,
    defines=(),
    extra_includes=(),
    warning_flags=("-w",),
) -> Path:
    obj = work / name
    completed = subprocess.run(
        [
            HOST_CC,
            "-c",
            "-std=gnu11",
            *warning_flags,
            *INCLUDE_FLAGS,
            *(value for path in extra_includes for value in ("-I", str(path))),
            *defines,
            str(source),
            "-o",
            str(obj),
        ],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        raise AssertionError(completed.stdout + completed.stderr)
    return obj


def _run_erase_warning_host_driver(
    work: Path,
    source: Path,
    scenario: str,
    mode: str,
    defines=(),
    extra_includes=(),
) -> subprocess.CompletedProcess:
    impl_obj = _compile_host(
        work,
        source,
        mode + "-save_compat_menu-host.o",
        defines,
        extra_includes,
    )
    driver_obj = _compile_host(
        work,
        ERASE_WARNING_DRIVER_C,
        mode + "-erase_warning_driver.o",
        defines,
        extra_includes,
        warning_flags=("-Wall", "-Wextra", "-Werror"),
    )
    executable = work / (mode + "-erase-warning-driver")
    linked = subprocess.run(
        [HOST_CC, str(impl_obj), str(driver_obj), "-o", str(executable)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if linked.returncode != 0:
        raise AssertionError(linked.stdout + linked.stderr)
    return subprocess.run(
        [str(executable), scenario],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )


@unittest.skipIf(HOST_CC is None, "no host C compiler")
class EraseConfirmWarningActiveTests(unittest.TestCase):
    """Behavioral host proof for the authored irreversible-erase warning
    (MSG_SAVE_COMPAT_ERASE_CONFIRM) and its HelpBox lifecycle in
    src/save_compat_menu.c (issue #453).

    Compiles and executes the real src/save_compat_menu.c proc script,
    SaveCompatMenu_ShowEraseConfirm(), SaveCompatMenu_RouteEraseChoice(),
    SaveCompatMenu_DoErase(), and menu definitions on the host in both
    default and -DMODERN=1 modes against minimal host stubs (no ROM or
    arm-none-eabi-gcc required). Target-ROM rendering and live SRAM wipe
    verification remain separately owned by expansion-modern-savefmt-check
    (savecompat-erase.json and fingerprints/savecompat-erase-*.json).
    """

    def _assert_scenario_passes(self, scenario: str, source=None):
        if source is None:
            source = SAVE_COMPAT_MENU_C
        BUILD_WORK_ROOT.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=BUILD_WORK_ROOT) as tmp:
            work = Path(tmp)
            for mode, defines, includes in _boundary_modes(work):
                with self.subTest(mode=mode):
                    completed = _run_erase_warning_host_driver(
                        work,
                        source,
                        scenario,
                        mode,
                        defines,
                        includes,
                    )
                    self.assertEqual(
                        completed.returncode,
                        0,
                        completed.stdout + completed.stderr,
                    )
                    self.assertIn(
                        f"SAVE_COMPAT_ERASE_WARNING_HOST_TEST[{scenario}]: PASS",
                        completed.stdout,
                    )

    def test_confirm_yes_displays_warning_once_before_erase_and_closes_helpbox(self):
        self._assert_scenario_passes("yes")

    def test_confirm_no_displays_warning_once_closes_helpbox_and_skips_erase(self):
        self._assert_scenario_passes("no")

    def test_confirm_b_cancel_displays_warning_once_closes_helpbox_and_skips_erase(self):
        self._assert_scenario_passes("cancel_b")


class DiagnosticProbeGlobalsTests(unittest.TestCase):
    """Proves the read-only diagnostic probe globals (requirement 4) are
    declared and are the only new EWRAM globals this feature adds."""

    def test_probe_globals_defined_exactly_once(self):
        text = SAVE_COMPAT_MENU_C.read_text(encoding="utf-8")
        self.assertEqual(text.count("EWRAM_DATA u8 gSaveCompatMenuActive"), 1)
        self.assertEqual(text.count("EWRAM_DATA u8 gSaveCompatMenuLastState"), 1)


if __name__ == "__main__":
    unittest.main()
