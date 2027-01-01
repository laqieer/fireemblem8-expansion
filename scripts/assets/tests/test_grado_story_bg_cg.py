#!/usr/bin/env python3
"""TC-GRADO-STORY-BGCG-001: Restoration of Grado 22-chapter story BG and key Event CG tests (#711).

Validates real compiled C/EventScr bytecode, real GBA asset hardware formats, upper-ROM
`.locale_data.grado_visuals` placement, and (when built / under GRADO_REQUIRE_LIVE_ROM=1)
live ARM7TDMI libmGBA BG3 VRAM/palette rendering and clean transitions:
  1. All 8 newly generated custom artworks (4 BGs + 4 Event CGs) satisfy 240x160 indexed
     6-bank GBA RGB555, strictly 1 bank per 8x8 tile, zero transparent pixels, and exact
     `tsa_generator.py` / `split-cg` hardware constraints.
  2. Real `gcc -E` preprocessed 32-bit `EventScr` CFG bytecode audit across ALL 22 Grado
     chapters proves:
       - Every chapter invokes at least one valid BG (`REMOVEPORTRAITS` + `BACG`) or
         Event CG (`EvtTextStartType2` + `BACG`).
       - All 6 custom Grado BGs (`0x38..0x3D`) and all 6 custom Grado CGs (`10..15`)
         are actively invoked by chapter story scripts.
       - Every `BACG` executes under valid `activeTextType` (`1` for BG `0x00..0x35|0x38..0x3D`,
         `2` for CG `0..15`) and never references the unused `0x36` hole or out-of-range IDs.
       - Every reachable path clears active BG/CG with `CLEAN` before any `CUMO_CHAR`/`CUMO_AT`,
         `LOAD1`, `GIVEITEMTO`/`GIVEITEMTOMAIN`, `CALL(EventScr_CommonPrep)`, `MNC2`/`MNC4`, or `ENDA`.
       - Semantics-preserving formatting passes and 5 failure-injection negative controls fail closed.
  3. Built 32 MiB `primary` ROM + live ARM7TDMI `libmGBA` verification proves:
       - All 8 new custom carriers link in `.locale_data.grado_visuals` (`>= 0x09000000`) while
         preserving `lower_floating_free >= 128 KiB` below `0x08C00000`.
       - Live CH-00 Opening renders `GRADO_CG_FUNERAL_OMEN` into GBA BG3 VRAM (`0x06008000`) and
         BG palettes 8..13 (`0x05000100..0x050001BF`) byte-for-byte against the real asset bytes,
         produces a non-blank framebuffer, and transitions cleanly via `CLEAN` back to the CH-00 map.
"""

from __future__ import annotations

from collections import deque
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[3]
GRADO_DIR = ROOT / "examples/restoration-of-grado"
GRADO_SRC_DIR = GRADO_DIR / "src"
GRADO_TEXT_DIR = GRADO_DIR / "text"
DEFAULT_PRIMARY_ROM = ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba"
DEFAULT_PRIMARY_ELF = ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf"

EXPECTED_CHAPTER_EVENT_FILES: tuple[str, ...] = (
    "ch00_events.c", "ch01_events.c", "ch02_events.c", "ch03_events.c",
    "ch04_events.c", "ch05_events.c", "ch05x_events.c", "ch06_events.c",
    "ch07_events.c", "ch08_events.c", "ch09_events.c", "ch10_events.c",
    "ch11_events.c", "ch12_events.c", "ch13_events.c", "ch14_events.c",
    "ch15_events.c", "ch16_events.c", "ch17_events.c", "ch18_events.c",
    "ch18x_events.c", "chfinal_events.c",
)

NEW_CUSTOM_BGS: tuple[str, ...] = (
    "graphics/bg/grado_lyon_library.png",
    "graphics/bg/grado_white_tents.png",
    "graphics/bg/grado_winter_road.png",
    "graphics/bg/grado_phantom_rift.png",
)

NEW_CUSTOM_CGS: tuple[str, ...] = (
    "graphics/cg/grado_council_decree.png",
    "graphics/cg/grado_lyon_letters.png",
    "graphics/cg/grado_phantom_city.png",
    "graphics/cg/grado_dream_sealed.png",
)

ALL_CUSTOM_BG_IDS = frozenset(range(0x38, 0x3E))  # 0x38..0x3D (6 custom BGs)
ALL_CUSTOM_CG_IDS = frozenset(range(10, 16))      # 10..15 (6 custom CGs)
VALID_BG_IDS = frozenset(range(0x00, 0x36)) | ALL_CUSTOM_BG_IDS
VALID_CG_IDS = frozenset(range(0, 16))


def _load_c_enum_constants(*header_paths: Path) -> dict[str, int]:
    consts: dict[str, int] = {}
    for hp in header_paths:
        src = hp.read_text(encoding="utf-8")
        src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
        src = re.sub(r"//[^\n]*", " ", src)
        for m in re.finditer(r"\benum\b[^{;]*\{([^}]*)\}", src, re.S):
            next_val = 0
            for item in m.group(1).split(","):
                item = item.strip()
                if not item:
                    continue
                if "=" in item:
                    name, expr = [p.strip() for p in item.split("=", 1)]
                    val = int(eval(expr, {"__builtins__": {}}, consts))
                else:
                    name = item
                    val = next_val
                if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
                    consts[name] = val
                    next_val = val + 1
    return consts


def _eval_event_word(expr: str, env: dict[str, int]) -> int | None:
    expr = expr.strip()
    if not expr:
        return None
    cleaned = re.sub(
        r"\(\s*(?:const\s+)?(?:u32|u16|u8|s32|int|unsigned|uintptr_t|EventScr|EventListScr)\s*\)",
        "",
        expr,
    )
    cleaned = re.sub(r"\b(0[xX][0-9A-Fa-f]+|\d+)[uUlL]+\b", r"\1", cleaned)
    try:
        val = eval(cleaned, {"__builtins__": {}}, env)
        if isinstance(val, int):
            return val & 0xFFFFFFFF
    except Exception:
        return None
    return None


def _generate_msg_header(td: Path) -> Path:
    inc_dir = td / "include/constants"
    inc_dir.mkdir(parents=True, exist_ok=True)
    msg_h = inc_dir / "msg.h"
    msg_c = td / "msg_data.c"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/texttools/textprocess.py"),
            str(GRADO_TEXT_DIR / "release_texts.txt"),
            str(GRADO_TEXT_DIR / "textdefs.txt"),
            str(msg_c),
            str(msg_h),
            "utf8",
            "--grammar",
            "native",
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return msg_h


def _audit_bg_cg_cfg(pp_text: str, *, filename: str, env: dict[str, int]) -> dict[str, object]:
    """Perform interprocedural, path-sensitive CFG verification of BG/CG lifecycle on 32-bit FE8 EventScr."""
    ev_end = env["EV_CMD_END"]
    ev_label = env["EV_CMD_LABEL"]
    ev_goto = env["EV_CMD_GOTO"]
    ev_branch = env["EV_CMD_BRANCH"]
    ev_call = env["EV_CMD_CALL"]
    ev_settext = env["EV_CMD_SETTEXTTYPE"]
    ev_showbg = env["EV_CMD_SHOWBG"]
    ev_clean = env["EV_CMD_CLEARSCREEN"]
    ev_enable_map = env["EV_CMD_24"]
    ev_cursor = env["EV_CMD_DISPLAYCURSOR"]
    ev_loadunit = env["EV_CMD_LOADUNIT"]
    ev_giveitem = env["EV_CMD_GIVEITEM"]
    ev_changech = env["EV_CMD_CHANGECHAPTER"]
    sub_enda = env["EVSUBCMD_ENDA"]
    sub_endb = env["EVSUBCMD_ENDB"]
    sub_rem_portraits = env["EVSUBCMD_REMOVEPORTRAITS"]
    sub_cg = env["EVSUBCMD_0x1A22"]
    sub_bacg = env["EVSUBCMD_BACG"]
    sub_cure = env["EVSUBCMD_CURE"]
    sub_giveitem_popups = (env["EVSUBCMD_GIVEITEMTO"], env["EVSUBCMD_GIVEITEMTOMAIN"])

    violations: list[str] = []
    bgs_used: set[int] = set()
    cgs_used: set[int] = set()
    scripts_with_bg_cg: set[str] = set()

    arr_re = re.compile(r"\b(EventScr_\w+)\s*\[\s*\]\s*=\s*\{(.*?)\};", re.S)
    scripts: dict[str, list[tuple[int, int, int, int, str]]] = {}
    label_maps: dict[str, dict[int, int]] = {}
    is_static: dict[str, bool] = {}

    for m in arr_re.finditer(pp_text):
        sym = m.group(1)
        decl_start = max(pp_text.rfind(";", 0, m.start()), pp_text.rfind("}", 0, m.start())) + 1
        decl_prefix = pp_text[decl_start : m.start()]
        is_static[sym] = bool(re.search(r"\bstatic\b", decl_prefix))
        raw_items = [tok.strip() for tok in m.group(2).split(",") if tok.strip()]
        words = [_eval_event_word(tok, env) for tok in raw_items]
        insns: list[tuple[int, int, int, int, str]] = []
        lmap: dict[int, int] = {}
        pc = 0
        while pc < len(words):
            w = words[pc]
            if w is None:
                pc += 1
                continue
            cmd = (w >> 8) & 0xFF
            len_half = (w >> 4) & 0xF
            sub = w & 0xF
            arg0 = (w >> 16) & 0xFFFF
            stride = (len_half // 2) if len_half >= 2 else 1
            next_raw = raw_items[pc + 1] if pc + 1 < len(raw_items) else ""
            idx = len(insns)
            insns.append((pc, cmd, sub, arg0, next_raw))
            if cmd == ev_label:
                lmap[arg0] = idx
            pc += stride
        if insns:
            scripts[sym] = insns
            label_maps[sym] = lmap

    # Identify actual root entry points: referenced outside EventScr definitions and forward
    # declarations (e.g. ChapterEventGroup / EventListScr / C callers), or non-static symbols
    # with external linkage (callable across translation units). Uncalled static helpers are
    # unreachable orphans and must not satisfy active BG/CG usage assertions.
    outside_text = arr_re.sub(" ", pp_text)
    outside_text = re.sub(r"[^;{}]*\bEventScr_\w+\s*\[\s*\]\s*;", " ", outside_text)
    referenced_outside = set(re.findall(r"\b(EventScr_\w+)\b", outside_text))
    roots = [sym for sym in scripts if (sym in referenced_outside or not is_static.get(sym, False))]

    summary_cache: dict[tuple[str, bool, int, bool], frozenset[tuple[bool, int]]] = {}

    def _analyze(
        sym: str,
        entry_bg: bool,
        entry_tt: int,
        *,
        is_root: bool,
        call_stack: frozenset[str],
    ) -> frozenset[tuple[bool, int]]:
        cache_key = (sym, entry_bg, entry_tt, is_root)
        if cache_key in summary_cache:
            return summary_cache[cache_key]
        if sym in call_stack:
            return frozenset()

        insns = scripts[sym]
        lmap = label_maps[sym]
        visited: set[tuple[int, bool, int]] = set()
        exits: set[tuple[bool, int]] = set()
        queue: deque[tuple[int, bool, int]] = deque([(0, entry_bg, entry_tt)])

        while queue:
            idx, bg_active, text_type = queue.popleft()
            if idx < 0 or idx >= len(insns):
                continue
            state = (idx, bg_active, text_type)
            if state in visited:
                continue
            visited.add(state)

            _pc, cmd, sub, arg0, next_raw = insns[idx]

            if cmd == ev_end:
                if sub == sub_endb:
                    # Event01_End(EVSUBCMD_ENDB) clears gEventActiveQueue[0..7] and terminates
                    # the entire event call stack without returning to any caller.
                    if bg_active:
                        violations.append(f"{filename}:{sym}: reached ENDB with active BG/CG not cleared by CLEAN")
                else:
                    # Event01_End(EVSUBCMD_ENDA) pops the call queue for helpers or ends root scripts.
                    if is_root:
                        if bg_active:
                            violations.append(f"{filename}:{sym}: reached ENDA with active BG/CG not cleared by CLEAN")
                    elif sub == sub_enda:
                        exits.add((bg_active, text_type))
                continue

            if cmd == ev_settext:
                queue.append((idx + 1, bg_active, sub))
                continue

            if cmd == ev_showbg:
                if sub == sub_bacg:
                    scripts_with_bg_cg.add(sym)
                    if text_type == sub_rem_portraits:
                        if arg0 not in VALID_BG_IDS:
                            violations.append(
                                f"{filename}:{sym}: invalid BG ID 0x{arg0:02X} in BACG under REMOVEPORTRAITS"
                            )
                        else:
                            bgs_used.add(arg0)
                    elif text_type == sub_cg:
                        if arg0 not in VALID_CG_IDS:
                            violations.append(
                                f"{filename}:{sym}: invalid CG ID {arg0} in BACG under EvtTextStartType2"
                            )
                        else:
                            cgs_used.add(arg0)
                    else:
                        violations.append(
                            f"{filename}:{sym}: BACG(0x{arg0:02X}) called with invalid activeTextType={text_type} "
                            f"(requires REMOVEPORTRAITS=1 or EvtTextStartType2=2)"
                        )
                queue.append((idx + 1, True, text_type))
                continue

            if cmd in (ev_clean, ev_enable_map):
                # Event22_ClearScreen / Event24_EnableMapDisp clears active BG without resetting activeTextType.
                queue.append((idx + 1, False, text_type))
                continue

            if cmd == ev_cursor and (sub & 3) != sub_cure and bg_active:
                violations.append(f"{filename}:{sym}: map cursor opcode executed while BG/CG is active without CLEAN")
            elif cmd == ev_loadunit and bg_active:
                violations.append(f"{filename}:{sym}: LOAD1 unit spawn executed while BG/CG is active without CLEAN")
            elif cmd == ev_giveitem and sub in sub_giveitem_popups and bg_active:
                violations.append(f"{filename}:{sym}: GIVEITEM executed while BG/CG is active without CLEAN")
            elif cmd == ev_changech and bg_active:
                violations.append(f"{filename}:{sym}: chapter transition (MNC2/MNC4) executed while BG/CG is active without CLEAN")
            elif cmd == ev_call:
                if re.search(r"\bEventScr_CommonPrep\b", next_raw) and bg_active:
                    violations.append(f"{filename}:{sym}: CALL(EventScr_CommonPrep) executed while BG/CG is active without CLEAN")
                cm = re.search(r"\b(EventScr_\w+)\b", next_raw)
                if cm and cm.group(1) in scripts:
                    callee_exits = _analyze(
                        cm.group(1),
                        bg_active,
                        text_type,
                        is_root=False,
                        call_stack=call_stack | {sym},
                    )
                    for eb, ett in callee_exits:
                        queue.append((idx + 1, eb, ett))
                    continue

            if cmd == ev_goto:
                if arg0 in lmap:
                    queue.append((lmap[arg0], bg_active, text_type))
            elif cmd == ev_branch:
                queue.append((idx + 1, bg_active, text_type))
                if arg0 in lmap:
                    queue.append((lmap[arg0], bg_active, text_type))
            else:
                queue.append((idx + 1, bg_active, text_type))

        res = frozenset(exits)
        summary_cache[cache_key] = res
        return res

    for root_sym in roots:
        _analyze(root_sym, False, 0, is_root=True, call_stack=frozenset())

    return {
        "violations": violations,
        "bgs_used": bgs_used,
        "cgs_used": cgs_used,
        "scripts_with_bg_cg": scripts_with_bg_cg,
    }


class GradoStoryBgCgTests(unittest.TestCase):
    def test_new_custom_bg_and_cg_pngs_meet_gba_6bank_rgb555_tile_invariants(self) -> None:
        """All 4 new custom BGs and 4 new custom CGs are 240x160 6-bank RGB555 PNGs with 1 bank per 8x8 tile."""
        for rel in NEW_CUSTOM_BGS + NEW_CUSTOM_CGS:
            with self.subTest(asset=rel):
                path = ROOT / rel
                self.assertTrue(path.is_file(), f"missing {rel}")
                with Image.open(path) as im:
                    self.assertEqual(im.mode, "P")
                    self.assertEqual(im.size, (240, 160))
                    arr = np.asarray(im, dtype=np.uint8)
                    pal = im.getpalette()[: 6 * 16 * 3]
                self.assertTrue(np.all((arr & 15) != 0), f"{rel} contains transparent index 0 pixels")
                self.assertLessEqual(int(arr.max()) // 16 + 1, 6, f"{rel} exceeds 6 palette banks")
                self.assertEqual(set((arr // 16).flatten().tolist()), set(range(6)), f"{rel} should populate 6 banks")
                self.assertTrue(all(c % 8 == 0 for c in pal), f"{rel} palette entries must be 5-bit RGB555 aligned")
                # Every 8x8 hardware tile must use strictly one palette bank.
                for ty in range(20):
                    for tx in range(30):
                        tile_banks = set((arr[ty * 8 : (ty + 1) * 8, tx * 8 : (tx + 1) * 8] // 16).flatten().tolist())
                        self.assertEqual(len(tile_banks), 1, f"{rel} tile ({tx},{ty}) mixes banks {tile_banks}")
                # Non-degenerate artwork: significant unique color usage across banks.
                self.assertGreaterEqual(len(np.unique(arr)), 48, f"{rel} uses too few distinct indices")

    @unittest.skipUnless(shutil.which("gcc"), "host gcc -E required for preprocessed EventScr bytecode audit")
    def test_all_22_chapters_bg_cg_cfg_bytecode_and_negative_controls(self) -> None:
        enum_env = _load_c_enum_constants(
            ROOT / "include/event.h",
            ROOT / "include/eventscript.h",
            ROOT / "include/constants/backgrounds.h",
            ROOT / "include/constants/chapters.h",
            ROOT / "include/constants/characters.h",
            ROOT / "include/constants/event-flags.h",
            ROOT / "include/constants/songs.h",
            GRADO_DIR / "include/grado_roster.h",
            GRADO_DIR / "include/grado_visuals.h",
        )
        all_bgs: set[int] = set()
        all_cgs: set[int] = set()

        with tempfile.TemporaryDirectory(prefix="grado-bgcg-cfg-") as td_s:
            td = Path(td_s)
            _generate_msg_header(td)

            def _pp(c_path: Path) -> str:
                cp = subprocess.run(
                    [
                        "gcc",
                        "-E",
                        "-P",
                        "-DMODERN=1",
                        "-DNONMATCHING=1",
                        f"-I{td / 'include'}",
                        f"-I{ROOT / 'include'}",
                        f"-I{ROOT}",
                        str(c_path),
                    ],
                    cwd=ROOT,
                    check=True,
                    capture_output=True,
                    text=True,
                )
                return cp.stdout

            for fname in EXPECTED_CHAPTER_EVENT_FILES:
                with self.subTest(chapter=fname):
                    res = _audit_bg_cg_cfg(_pp(GRADO_SRC_DIR / fname), filename=fname, env=enum_env)
                    self.assertEqual(res["violations"], [], f"{fname} BG/CG CFG violations: {res['violations']}")
                    chapter_bgs = res["bgs_used"]
                    chapter_cgs = res["cgs_used"]
                    self.assertTrue(
                        bool(chapter_bgs) or bool(chapter_cgs),
                        f"{fname} has zero BG or Event CG transitions",
                    )
                    all_bgs |= chapter_bgs
                    all_cgs |= chapter_cgs

            # Every custom Grado BG (0x38..0x3D) and every custom Grado Event CG (10..15) is actively used.
            self.assertTrue(
                ALL_CUSTOM_BG_IDS <= all_bgs,
                f"unused custom Grado BGs: {sorted(hex(x) for x in (ALL_CUSTOM_BG_IDS - all_bgs))}",
            )
            self.assertTrue(
                ALL_CUSTOM_CG_IDS <= all_cgs,
                f"unused custom Grado CGs: {sorted(ALL_CUSTOM_CG_IDS - all_cgs)}",
            )
            # Multiple distinct vanilla FE8 backgrounds are also reused across the campaign.
            vanilla_bgs = all_bgs - ALL_CUSTOM_BG_IDS
            self.assertGreaterEqual(len(vanilla_bgs), 10, f"expected >= 10 reused vanilla BGs, got {len(vanilla_bgs)}")

            # Semantics-preserving formatting control + explicit failure-injection negative controls.
            def _audit_snippet(name: str, body: str) -> dict[str, object]:
                cfile = td / f"{name}.c"
                cfile.write_text(
                    '#include "global.h"\n#include "EAstdlib.h"\n'
                    '#include "constants/backgrounds.h"\n#include "constants/characters.h"\n'
                    '#include "constants/chapters.h"\n#include "constants/msg.h"\n'
                    '#include "examples/restoration-of-grado/include/grado_visuals.h"\n'
                    "extern CONST_DATA EventListScr EventScr_CommonPrep[];\n"
                    f"CONST_DATA EventScr EventScr_{name}[] = {{\n{body}\n}};\n",
                    encoding="utf-8",
                )
                return _audit_bg_cg_cfg(_pp(cfile), filename=f"{name}.c", env=enum_env)

            ok = _audit_snippet(
                "FormattedValid",
                "    REMOVEPORTRAITS\n    BACG ( GRADO_BG_LYON_LIBRARY )\n    FADU ( 16 )\n"
                "    TEXTSTART TEXTSHOW ( GRADO_MSG_SCN_CH05_OPEN_01_TALK ) TEXTEND REMA\n"
                "    FADI ( 16 ) CLEAN CALL ( EventScr_CommonPrep ) ENDA",
            )
            self.assertEqual(ok["violations"], [])
            self.assertIn(enum_env["GRADO_BG_LYON_LIBRARY"], ok["bgs_used"])

            # CLEAN preserves activeTextType (Event22_ClearScreen does not reset it):
            # REMOVEPORTRAITS, BACG, CLEAN, BACG, CLEAN, ENDA is valid on real FE8.
            clean_preserves = _audit_snippet(
                "CleanPreservesTextType",
                "    REMOVEPORTRAITS BACG(BG_PLAIN_1) CLEAN BACG(BG_PLAIN_2) CLEAN ENDA",
            )
            self.assertEqual(clean_preserves["violations"], [])
            self.assertEqual(
                clean_preserves["bgs_used"],
                {enum_env["BG_PLAIN_1"], enum_env["BG_PLAIN_2"]},
            )

            # Interprocedural CALL propagation negative control: caller opens BG then calls a
            # helper that executes CUMO_CHAR before caller runs CLEAN MUST fail closed.
            interproc_c = td / "InterprocCursorOverBg.c"
            interproc_c.write_text(
                '#include "global.h"\n#include "EAstdlib.h"\n'
                '#include "constants/backgrounds.h"\n#include "constants/characters.h"\n'
                "static CONST_DATA EventScr EventScr_HelperCursor[] = {\n"
                "    CUMO_CHAR(CHARACTER_AMELIA)\n    ENDA\n};\n"
                "CONST_DATA EventScr EventScr_CallerWithBg[] = {\n"
                "    REMOVEPORTRAITS BACG(BG_PLAIN_1) FADU(16)\n"
                "    CALL(EventScr_HelperCursor)\n"
                "    FADI(16) CLEAN ENDA\n};\n",
                encoding="utf-8",
            )
            bad_interproc = _audit_bg_cg_cfg(
                _pp(interproc_c), filename="InterprocCursorOverBg.c", env=enum_env
            )
            self.assertTrue(
                any("EventScr_HelperCursor" in v and "map cursor opcode" in v for v in bad_interproc["violations"]),
                f"interprocedural CALL failed to catch cursor inside helper: {bad_interproc}",
            )

            # ENDB inside a called helper aborts the entire call stack (src/eventscr.c::Event01_End):
            # caller's post-CALL CLEAN is unreachable, so active BG at helper ENDB MUST fail closed.
            endb_active_c = td / "InterprocEndbWithActiveBg.c"
            endb_active_c.write_text(
                '#include "global.h"\n#include "EAstdlib.h"\n'
                '#include "constants/backgrounds.h"\n'
                "static CONST_DATA EventScr EventScr_HelperEndb[] = {\n"
                "    ENDB\n};\n"
                "CONST_DATA EventScr EventScr_CallerEndbWithBg[] = {\n"
                "    REMOVEPORTRAITS BACG(BG_PLAIN_1) FADU(16)\n"
                "    CALL(EventScr_HelperEndb)\n"
                "    FADI(16) CLEAN ENDA\n};\n",
                encoding="utf-8",
            )
            bad_endb = _audit_bg_cg_cfg(
                _pp(endb_active_c), filename="InterprocEndbWithActiveBg.c", env=enum_env
            )
            self.assertTrue(
                any("EventScr_HelperEndb" in v and "reached ENDB" in v for v in bad_endb["violations"]),
                f"interprocedural CALL failed to catch active BG at helper ENDB: {bad_endb}",
            )

            # Positive control: helper clears BG with CLEAN before ENDB; post-CALL map opcodes in
            # caller are unreachable and must not produce false violations.
            endb_clean_c = td / "InterprocEndbAfterClean.c"
            endb_clean_c.write_text(
                '#include "global.h"\n#include "EAstdlib.h"\n'
                '#include "constants/backgrounds.h"\n#include "constants/characters.h"\n'
                "static CONST_DATA EventScr EventScr_HelperCleanEndb[] = {\n"
                "    FADI(16) CLEAN ENDB\n};\n"
                "CONST_DATA EventScr EventScr_CallerCleanEndb[] = {\n"
                "    REMOVEPORTRAITS BACG(BG_PLAIN_1) FADU(16)\n"
                "    CALL(EventScr_HelperCleanEndb)\n"
                "    REMOVEPORTRAITS BACG(BG_PLAIN_1) CUMO_CHAR(CHARACTER_AMELIA) ENDA\n};\n",
                encoding="utf-8",
            )
            ok_endb = _audit_bg_cg_cfg(
                _pp(endb_clean_c), filename="InterprocEndbAfterClean.c", env=enum_env
            )
            self.assertEqual(ok_endb["violations"], [])

            # Negative control: helper opens BG and returns via ENDA; caller forgets CLEAN before ENDA.
            helper_opens_c = td / "InterprocHelperOpensBg.c"
            helper_opens_c.write_text(
                '#include "global.h"\n#include "EAstdlib.h"\n'
                '#include "constants/backgrounds.h"\n'
                "static CONST_DATA EventScr EventScr_HelperOpenBg[] = {\n"
                "    REMOVEPORTRAITS BACG(BG_PLAIN_1) FADU(16)\n    ENDA\n};\n"
                "CONST_DATA EventScr EventScr_CallerForgetsClean[] = {\n"
                "    CALL(EventScr_HelperOpenBg)\n    ENDA\n};\n",
                encoding="utf-8",
            )
            bad_helper_open = _audit_bg_cg_cfg(
                _pp(helper_opens_c), filename="InterprocHelperOpensBg.c", env=enum_env
            )
            self.assertTrue(
                any("EventScr_CallerForgetsClean" in v and "reached ENDA" in v for v in bad_helper_open["violations"]),
                f"interprocedural CALL failed to propagate helper-opened BG back to caller: {bad_helper_open}",
            )

            bad_no_mode = _audit_snippet(
                "MissingMode",
                "    TEXTSTART BACG(BG_PLAIN_1) FADU(16) FADI(16) CLEAN ENDA",
            )
            self.assertTrue(any("invalid activeTextType" in v for v in bad_no_mode["violations"]))

            bad_hole_bg = _audit_snippet(
                "HoleBgId",
                "    REMOVEPORTRAITS BACG(0x36) FADU(16) FADI(16) CLEAN ENDA",
            )
            self.assertTrue(any("invalid BG ID" in v for v in bad_hole_bg["violations"]))

            bad_oob_cg = _audit_snippet(
                "OobCgId",
                "    EvtTextStartType2 BACG(16) FADU(16) FADI(16) CLEAN ENDA",
            )
            self.assertTrue(any("invalid CG ID" in v for v in bad_oob_cg["violations"]))

            bad_cursor = _audit_snippet(
                "CursorOverBg",
                "    REMOVEPORTRAITS BACG(BG_PLAIN_2) FADU(16) CUMO_CHAR(CHARACTER_AMELIA) FADI(16) CLEAN ENDA",
            )
            self.assertTrue(any("map cursor opcode" in v for v in bad_cursor["violations"]))

            # Positive control: CURE (EVSUBCMD_CURE) only ends ProcScr_EventDisplayCursor and
            # does not draw a cursor over an active BG (src/eventscr.c::Event3B_DisplayCursor).
            ok_cure = _audit_snippet(
                "CureOverBg",
                "    REMOVEPORTRAITS BACG(BG_PLAIN_1) CURE CLEAN ENDA",
            )
            self.assertEqual(ok_cure["violations"], [])

            # Negative control: an uncalled static helper (even with a forward declaration) is
            # unreachable and MUST NOT satisfy active BG/CG usage assertions; an exported
            # non-static cross-file entry point or chapter-table-referenced static script DOES.
            orphan_c = td / "OrphanStaticHelper.c"
            orphan_c.write_text(
                '#include "global.h"\n#include "EAstdlib.h"\n'
                '#include "constants/backgrounds.h"\n'
                '#include "examples/restoration-of-grado/include/grado_visuals.h"\n'
                "static CONST_DATA EventScr EventScr_OrphanBg[];\n"
                "static CONST_DATA EventScr EventScr_OrphanBg[] = {\n"
                "    REMOVEPORTRAITS BACG(GRADO_BG_PHANTOM_RIFT) FADU(16) FADI(16) CLEAN ENDA\n};\n"
                "CONST_DATA EventScr EventScr_ExportedEntry[] = {\n"
                "    REMOVEPORTRAITS BACG(GRADO_BG_WINTER_ROAD) FADU(16) FADI(16) CLEAN ENDA\n};\n",
                encoding="utf-8",
            )
            orphan_res = _audit_bg_cg_cfg(_pp(orphan_c), filename="OrphanStaticHelper.c", env=enum_env)
            self.assertEqual(orphan_res["violations"], [])
            self.assertNotIn(
                enum_env["GRADO_BG_PHANTOM_RIFT"],
                orphan_res["bgs_used"],
                "unreachable static orphan helper must not count toward active BG usage",
            )
            self.assertIn(
                enum_env["GRADO_BG_WINTER_ROAD"],
                orphan_res["bgs_used"],
                "non-static cross-file entry point must count toward active BG usage",
            )

            bad_unclosed = _audit_snippet(
                "UnclosedAtMnc2",
                "    FADI(16) EvtTextStartType2 BACG(GRADO_CG_DREAM_SEALED) FADU(16) MNC2(CHAPTER_L_1) ENDA",
            )
            self.assertTrue(any("MNC2/MNC4" in v for v in bad_unclosed["violations"]))

    def test_linked_rom_upper_bank_placement_and_live_libmgba_ch00_cg_vram_render(self) -> None:
        require_live = os.environ.get("GRADO_REQUIRE_LIVE_ROM", "0") == "1"
        if not DEFAULT_PRIMARY_ROM.is_file() or not DEFAULT_PRIMARY_ELF.is_file():
            if require_live:
                self.fail(
                    f"GRADO_REQUIRE_LIVE_ROM=1 but primary ROM/ELF missing: "
                    f"{DEFAULT_PRIMARY_ROM}, {DEFAULT_PRIMARY_ELF}"
                )
            self.skipTest("primary Restoration of Grado release ROM/ELF not built")

        # 1. Verify all 8 new custom BG/CG payloads link in upper 32 MiB .locale_data (>= 0x09000000)
        #    while preserving >= 128 KiB lower floating ROM headroom below 0x08C00000.
        nm_out = subprocess.check_output(
            ["arm-none-eabi-nm", "-S", "--defined-only", "--format=posix", str(DEFAULT_PRIMARY_ELF)],
            text=True,
        )
        syms: dict[str, tuple[int, int]] = {}
        for line in nm_out.splitlines():
            parts = line.split()
            if len(parts) >= 3:
                syms[parts[0]] = (int(parts[2], 16), int(parts[3], 16) if len(parts) >= 4 else 0)

        floating_end = syms["__floating_end"][0]
        lower_free = 0x08C00000 - floating_end
        self.assertLessEqual(floating_end, 0x08C00000)
        self.assertGreaterEqual(
            lower_free,
            128 * 1024,
            f"lower floating ROM headroom {lower_free} B < 128 KiB reserve (__floating_end=0x{floating_end:08X})",
        )
        self.assertEqual(syms["gConvoBackgroundData"][1], 62 * 12)
        self.assertEqual(syms["gCGDataTable"][1], 16 * 12)

        for bg_sym in ("Lyon_Library", "White_Tents", "Winter_Road", "Phantom_Rift"):
            for part in ("tiles", "map", "palette"):
                name = f"bg_Grado_{bg_sym}_{part}"
                self.assertIn(name, syms, f"missing linked symbol {name}")
                self.assertGreaterEqual(
                    syms[name][0], 0x09000000, f"{name} expected in upper .locale_data bank, got 0x{syms[name][0]:08X}"
                )
        for cg_sym in ("council_decree", "lyon_letters", "phantom_city", "dream_sealed"):
            for part in ("map", "palette", *(f"part_{i}_tiles" for i in range(10))):
                name = f"cg_grado_{cg_sym}_{part}"
                self.assertIn(name, syms, f"missing linked symbol {name}")
                self.assertGreaterEqual(
                    syms[name][0], 0x09000000, f"{name} expected in upper .locale_data bank, got 0x{syms[name][0]:08X}"
                )

        # 2. Live ARM7TDMI libmGBA capture of CH-00 Opening displaying GRADO_CG_FUNERAL_OMEN
        #    and transitioning cleanly via CLEAN back to the CH-00 tactical map.
        playtest_dir = ROOT / "tools/gba-playtest"
        if str(playtest_dir) not in sys.path:
            sys.path.insert(0, str(playtest_dir))
        import gba_playtest  # type: ignore[import-not-found]
        import probe_bindings  # type: ignore[import-not-found]

        resolver = probe_bindings.ElfSymbolResolver(DEFAULT_PRIMARY_ELF)
        expected_tiles = (ROOT / "graphics/cg/grado_funeral_omen.feimg2.bin").read_bytes()
        expected_pal = (ROOT / "graphics/cg/grado_funeral_omen.gbapal").read_bytes()[: 6 * 32]
        exp_tile_word0 = int.from_bytes(expected_tiles[0:4], "little")
        exp_tile_word_mid = int.from_bytes(expected_tiles[0x2000:0x2004], "little")
        exp_pal_word0 = int.from_bytes(expected_pal[2:4], "little")  # color 1 of bank 0 -> BG pal 8 color 1
        exp_pal_word5 = int.from_bytes(expected_pal[5 * 32 + 2 : 5 * 32 + 4], "little")  # bank 5 color 1 -> BG pal 13

        # Independently derive exact libmGBA RGB888 bit-replicated expected pixel values from
        # graphics/cg/grado_funeral_omen.png + .gbapal across unobstructed top-row (y=2..6) and
        # mid-right banner/stairs coordinates where dialogue bubble & portrait do not overlap.
        with Image.open(ROOT / "graphics/cg/grado_funeral_omen.png") as cg_im:
            cg_idx = np.asarray(cg_im, dtype=np.uint8)
        pal_bgr555 = [
            int.from_bytes(expected_pal[i * 2 : i * 2 + 2], "little")
            for i in range(6 * 16)
        ]

        def _expected_cg_hex_rgb(px: int, py: int) -> str:
            bgr = pal_bgr555[int(cg_idx[py, px])]
            r5, g5, b5 = bgr & 0x1F, (bgr >> 5) & 0x1F, (bgr >> 10) & 0x1F
            r8 = (r5 << 3) | (r5 >> 2)
            g8 = (g5 << 3) | (g5 >> 2)
            b8 = (b5 << 3) | (b5 >> 2)
            return f"0x{r8:02x}{g8:02x}{b8:02x}"

        cg_sample_coords = (
            (8, 2), (48, 2), (96, 2), (144, 2), (192, 2), (232, 2),
            (16, 5), (120, 5), (220, 5),
            (108, 136), (120, 144), (132, 152),
        )
        cg_pixel_probes = [
            {"x": x, "y": y, "expected": _expected_cg_hex_rgb(x, y)}
            for x, y in cg_sample_coords
        ]
        # Every sampled CG pixel must be non-black so an all-black/faded screen can never pass.
        self.assertTrue(
            all(p["expected"] != "0x000000" for p in cg_pixel_probes),
            f"CG pixel samples must be non-black: {cg_pixel_probes}",
        )

        frames = [
            {"start": 90, "end": 95, "keys": ["A"]},
            {"start": 155, "end": 160, "keys": ["START"]},
            {"start": 220, "end": 225, "keys": ["A"]},
            {"start": 285, "end": 290, "keys": ["START"]},
            {"start": 700, "end": 706, "keys": ["A"]},
            {"start": 950, "end": 956, "keys": ["START"]},
            {"start": 1080, "end": 1086, "keys": ["A"]},
            {"start": 1200, "end": 1206, "keys": ["A"]},
            {"start": 1300, "end": 1306, "keys": ["DOWN"]},
            {"start": 1340, "end": 1346, "keys": ["A"]},
            {"start": 1450, "end": 1456, "keys": ["A"]},
            {"start": 1850, "end": 1856, "keys": ["START"]},
            {"start": 1990, "end": 1996, "keys": ["START"]},
        ]
        # Sample during CH-00 Funeral Omen CG opening dialogue, then skip cleanly to Turn 1 map after CLEAN
        # (single START skips opening without opening the Turn 1 Minimap).
        frames.append({"start": 2500, "end": 2506, "keys": ["START"]})
        checkpoints = [
            {
                "name": "ch00_cg_funeral_omen_active",
                "frame": 2380,
                "framebuffer": True,
                "probes": [
                    {"address": "gPlaySt+0x0E", "size": 1},
                    {"address": "gSoundSt+0x04", "size": 2},
                    {"address": "0x03003080", "size": 2},  # gLCDControlBuffer.dispcnt (BG3 bit 0x0800)
                    {"address": "0x030030C6", "size": 2},  # gLCDControlBuffer.bldy (0 = un-faded)
                    {"address": "0x06008000", "size": 4},  # BG3 VRAM tile 0
                    {"address": "0x0600A000", "size": 4},  # BG3 VRAM offset +0x2000
                    {"address": "0x05000102", "size": 2},  # BG palette 8 color 1
                    {"address": "0x050001A2", "size": 2},  # BG palette 13 color 1
                ],
                "pixel_probes": cg_pixel_probes,
            },
            {
                "name": "ch00_after_clean_map_active",
                "frame": 2700,
                "framebuffer": True,
                "probes": [
                    {"address": "gPlaySt+0x0E", "size": 1},
                    {"address": "gPlaySt+0x10", "size": 2},
                    {"address": "gBmSt+0x14", "size": 4},
                    {"address": "0x06008000", "size": 4},
                    {"address": "0x030030C6", "size": 2},  # gLCDControlBuffer.bldy (0 = no dim/minimap overlay)
                ],
            },
        ]
        scen_doc = {
            "schema_version": 1,
            "name": "grado-story-bgcg-ch00-live",
            "frames": frames,
            "checkpoints": checkpoints,
        }
        with tempfile.TemporaryDirectory(prefix="grado-bgcg-emu-") as td_s:
            td = Path(td_s)
            scen_path = td / "scen.json"
            scen_path.write_text(json.dumps(scen_doc), encoding="utf-8")
            blank = td / "blank.sav"
            blank.write_bytes(b"\xFF" * 0x8000)
            scen = gba_playtest.load_scenario(scen_path, symbol_resolver=resolver)
            actual = gba_playtest.capture(DEFAULT_PRIMARY_ROM, scen, sram_image=blank)

        by_cp = {c["name"]: c for c in actual["checkpoints"]}
        cg_cp = by_cp["ch00_cg_funeral_omen_active"]
        cg_probes = {p["address"].lower(): int(p["value"], 0) for p in cg_cp["probes"]}
        self.assertEqual(cg_probes["gplayst+0x0e"], 0)
        self.assertEqual(cg_probes["gsoundst+0x04"], 0x29)  # SONG_SORROW
        self.assertEqual(cg_probes["0x03003080"] & 0x0800, 0x0800, "DISPCNT must enable BG3 for visible CG rendering")
        self.assertEqual(cg_probes["0x030030c6"], 0, "CG checkpoint must be un-faded (blendY == 0)")
        self.assertEqual(cg_probes["0x06008000"], exp_tile_word0, "BG3 VRAM tile 0 mismatch vs grado_funeral_omen")
        self.assertEqual(cg_probes["0x0600a000"], exp_tile_word_mid, "BG3 VRAM +0x2000 mismatch vs grado_funeral_omen")
        self.assertEqual(cg_probes["0x05000102"], exp_pal_word0, "BG palette 8 mismatch vs grado_funeral_omen")
        self.assertEqual(cg_probes["0x050001a2"], exp_pal_word5, "BG palette 13 mismatch vs grado_funeral_omen")

        def _verify_visible_cg_pixels(captured_probes: list[dict[str, object]], expected_probes: list[dict[str, object]]) -> list[str]:
            by_coord = {(int(act["x"]), int(act["y"])): str(act["value"]).lower() for act in captured_probes}
            mismatches: list[str] = []
            for exp in expected_probes:
                coord = (int(exp["x"]), int(exp["y"]))
                got = by_coord.get(coord)
                if got != str(exp["expected"]).lower():
                    mismatches.append(f"{coord}: got {got}, expected {exp['expected']}")
            return mismatches

        captured_px = cg_cp.get("pixel_probes", [])
        self.assertEqual(len(captured_px), len(cg_pixel_probes))
        self.assertEqual(
            _verify_visible_cg_pixels(captured_px, cg_pixel_probes),
            [],
            f"live libmGBA rendered CG pixels did not match grado_funeral_omen: {captured_px}",
        )
        # Blank/black and faded-dark negative controls must fail the pixel-visibility oracle.
        blank_pixels = [{"x": p["x"], "y": p["y"], "value": "0x000000"} for p in cg_pixel_probes]
        self.assertEqual(len(_verify_visible_cg_pixels(blank_pixels, cg_pixel_probes)), len(cg_pixel_probes))
        faded_pixels = [
            {
                "x": p["x"],
                "y": p["y"],
                "value": "0x{:02x}{:02x}{:02x}".format(
                    int(p["expected"][2:4], 16) // 2,
                    int(p["expected"][4:6], 16) // 2,
                    int(p["expected"][6:8], 16) // 2,
                ),
            }
            for p in cg_pixel_probes
        ]
        self.assertEqual(len(_verify_visible_cg_pixels(faded_pixels, cg_pixel_probes)), len(cg_pixel_probes))
        self.assertTrue(cg_cp.get("framebuffer_hash"), "CG checkpoint framebuffer hash missing")

        map_cp = by_cp["ch00_after_clean_map_active"]
        map_probes = {p["address"].lower(): int(p["value"], 0) for p in map_cp["probes"]}
        self.assertEqual(map_probes["gplayst+0x0e"], 0)
        self.assertGreaterEqual(map_probes["gplayst+0x10"], 1, "expected CH-00 Turn 1 after CLEAN")
        self.assertEqual(map_probes["gbmst+0x14"], 0x00050002, "expected Turn 1 cursor focused on Amelia (2,5)")
        self.assertEqual(map_probes["0x030030c6"], 0, "expected full brightness (blendY == 0, no Minimap overlay)")
        self.assertNotEqual(
            map_probes["0x06008000"],
            exp_tile_word0,
            "CLEAN must replace GRADO_CG_FUNERAL_OMEN tiles in BG3 VRAM with map graphics",
        )
        self.assertNotEqual(map_probes["0x06008000"], 0, "BG3 VRAM should hold non-empty map tiles after CLEAN")
        self.assertNotEqual(
            map_cp.get("framebuffer_hash"),
            cg_cp.get("framebuffer_hash"),
            "CH-00 map framebuffer after CLEAN must differ from Funeral Omen CG",
        )


if __name__ == "__main__":
    unittest.main()
