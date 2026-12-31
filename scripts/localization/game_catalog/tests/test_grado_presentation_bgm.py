#!/usr/bin/env python3
"""TC-GRADO-PRESENTATION-001: Restoration of Grado 22-chapter presentation, UI, and BGM contract tests (#564).

Exercises real compiled C providers, real FE8 EventScr bytecode streams, real FE8/Grado
system glyph width tables, and (when built) live ARM7TDMI libmGBA target-ROM execution:
  1. Real compiled `providers/chapterdata.c` + `providers/banim-efxsound.c`:
     - All 22 chapters' `prepScreenNumber` decode via FE8's `(n >> 1, bool(n & 1))` rule
       (`src/prep_menuproc.c:PutPrepChapterSprite_Default`) to exact chapter numbers
       (`CH-00 -> (0, False)`, `CH-03 -> (3, False)`, `CH-05X -> (5, True)`,
       `CH-18X -> (18, True)`, `CH-FINAL -> (19, False)` at `CHAPTER_E_21`).
     - All 22 chapters' `mapBgmIds` (Blue/Red/Green) are valid non-zero FE8 music IDs, and
       `CH-00` uses solemn `SONG_CONFRONT_THE_PAST` instead of upbeat `SONG_DISTANT_ROADS`.
     - Real `GetBanimBossBGM(&unit)` resolves a valid boss battle track for every Grado boss
       across all 22 chapters (including CH-17 Glen & Valter phantoms, CH-12 Prince's Shadow,
       and CH-FINAL Dream of Empire), with a non-boss negative control (`GRADO_CHAR_AMELIA -> -1`).
  2. All 22 `UI-TITLE-CH-*` entries across `en`, `ja`, and `zh-Hans`:
     - Every chapter title includes consistent trilingual numbering (`Prologue:`/`序章 `,
       `Ch.1:`..`Ch.18:`/`第1章 `..`第18章 `, `Ch.5x:`/`第5章外伝 `/`第5章外传 `,
       `Ch.18x:`/`第18章外伝 `/`第18章外传 `, `Final:`/`終章 `/`终章 `).
     - Real FE8 `TextGlyphs_System` + Grado CJK system glyph metrics prove zero missing glyphs
       and rendered pixel width `<= 192 px` (`GRADO_TITLE_TEXT_TILES = 24`).
     - Release providers (`release_texts.txt`, `release_authored_{ja,zh_hans}.json`, etc.)
       stay synchronized with `bindings.json` / `catalog.*.json`.
  3. All 22 `examples/restoration-of-grado/src/ch*_events.c` files preprocessed through real `gcc -E`
     and walked as FE8 `EventScr` command streams (including expanded macros like `GRADO_END_BOX`):
     - Zero bare uncentered `TUTORIALTEXTBOXSTART` (every scroll box sets `EVT_SLOT_B = 0xFFFFFFFF`).
     - Zero unframed speakerless narration (`TEXTSTART` never targets a speakerless segment).
     - Zero portrait dialogues misrouted to `TUTORIALTEXTBOXSTART`.
     - `CH-00` opening starts with `MUSC(SONG_SORROW)` for the funeral and switches to
       `MUSC(SONG_TENSION)` strictly between `TEXTEND` and `TEXTCONT` on the ambush; all 22
       chapters have valid non-zero opening and ending `MUSC` BGM IDs.
     - Explicit negative controls verify the auditor fails loudly on an uncentered
       `TUTORIALTEXTBOXSTART` or an unframed speakerless `TEXTSTART`.
  4. Live ARM7TDMI libmGBA target-ROM verification (when primary release ROM/ELF is built):
     - Boots the real 32 MiB Grado ROM from blank SRAM into CH-00 Opening and probes live RAM
       to prove `SONG_SORROW (0x29)` plays during the funeral eulogy, switches to `SONG_TENSION (0x25)`
       on ambush, renders the objective scroll box centered (`gBoxDialogueConf.unk_42 == 0x0110`),
       and transitions to `SONG_CONFRONT_THE_PAST (0x12)` on Turn 1 Player Phase.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
GRADO_DIR = ROOT / "examples/restoration-of-grado"
GRADO_TEXT_DIR = GRADO_DIR / "text"
GRADO_SRC_DIR = GRADO_DIR / "src"
GRADO_PROVIDERS_DIR = GRADO_DIR / "providers"
DEFAULT_PRIMARY_ROM = ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba"
DEFAULT_PRIMARY_ELF = ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf"

EXPECTED_CHAPTER_SPEC: tuple[tuple[int, str, str, int, bool, tuple[str, str, str]], ...] = (
    # (ch_idx, internal_name, title_seg_id, expected_num, is_gaiden, (en_prefix, ja_prefix, zh_prefix))
    (0,  "GRADO_CH00",    "UI-TITLE-CH-00",    0,  False, ("Prologue: ", "序章 ",    "序章 ")),
    (1,  "GRADO_CH01",    "UI-TITLE-CH-01",    1,  False, ("Ch.1: ",     "第1章 ",   "第1章 ")),
    (2,  "GRADO_CH02",    "UI-TITLE-CH-02",    2,  False, ("Ch.2: ",     "第2章 ",   "第2章 ")),
    (3,  "GRADO_CH03",    "UI-TITLE-CH-03",    3,  False, ("Ch.3: ",     "第3章 ",   "第3章 ")),
    (4,  "GRADO_CH04",    "UI-TITLE-CH-04",    4,  False, ("Ch.4: ",     "第4章 ",   "第4章 ")),
    (5,  "GRADO_CH05",    "UI-TITLE-CH-05",    5,  False, ("Ch.5: ",     "第5章 ",   "第5章 ")),
    (6,  "GRADO_CH05X",   "UI-TITLE-CH-05X",   5,  True,  ("Ch.5x: ",    "第5章外伝 ", "第5章外传 ")),
    (7,  "GRADO_CH06",    "UI-TITLE-CH-06",    6,  False, ("Ch.6: ",     "第6章 ",   "第6章 ")),
    (8,  "GRADO_CH07",    "UI-TITLE-CH-07",    7,  False, ("Ch.7: ",     "第7章 ",   "第7章 ")),
    (9,  "GRADO_CH08",    "UI-TITLE-CH-08",    8,  False, ("Ch.8: ",     "第8章 ",   "第8章 ")),
    (10, "GRADO_CH09",    "UI-TITLE-CH-09",    9,  False, ("Ch.9: ",     "第9章 ",   "第9章 ")),
    (11, "GRADO_CH10",    "UI-TITLE-CH-10",    10, False, ("Ch.10: ",    "第10章 ",  "第10章 ")),
    (12, "GRADO_CH11",    "UI-TITLE-CH-11",    11, False, ("Ch.11: ",    "第11章 ",  "第11章 ")),
    (13, "GRADO_CH12",    "UI-TITLE-CH-12",    12, False, ("Ch.12: ",    "第12章 ",  "第12章 ")),
    (14, "GRADO_CH13",    "UI-TITLE-CH-13",    13, False, ("Ch.13: ",    "第13章 ",  "第13章 ")),
    (15, "GRADO_CH14",    "UI-TITLE-CH-14",    14, False, ("Ch.14: ",    "第14章 ",  "第14章 ")),
    (16, "GRADO_CH15",    "UI-TITLE-CH-15",    15, False, ("Ch.15: ",    "第15章 ",  "第15章 ")),
    (17, "GRADO_CH16",    "UI-TITLE-CH-16",    16, False, ("Ch.16: ",    "第16章 ",  "第16章 ")),
    (18, "GRADO_CH17",    "UI-TITLE-CH-17",    17, False, ("Ch.17: ",    "第17章 ",  "第17章 ")),
    (19, "GRADO_CH18",    "UI-TITLE-CH-18",    18, False, ("Ch.18: ",    "第18章 ",  "第18章 ")),
    (20, "GRADO_CH18X",   "UI-TITLE-CH-18X",   18, True,  ("Ch.18x: ",   "第18章外伝 ", "第18章外传 ")),
    (21, "GRADO_CHFINAL", "UI-TITLE-CH-FINAL", 19, False, ("Final: ",    "終章 ",    "终章 ")),
)

EXPECTED_CHAPTER_EVENT_FILES: tuple[str, ...] = (
    "ch00_events.c", "ch01_events.c", "ch02_events.c", "ch03_events.c",
    "ch04_events.c", "ch05_events.c", "ch05x_events.c", "ch06_events.c",
    "ch07_events.c", "ch08_events.c", "ch09_events.c", "ch10_events.c",
    "ch11_events.c", "ch12_events.c", "ch13_events.c", "ch14_events.c",
    "ch15_events.c", "ch16_events.c", "ch17_events.c", "ch18_events.c",
    "ch18x_events.c", "chfinal_events.c",
)

def _load_c_enum_constants(*header_paths: Path) -> dict[str, int]:
    """Parse real C enum definitions from project headers so preprocessed EventScr expressions
    evaluate cleanly to exact 32-bit GBA bytecode words."""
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


def _load_ascii_system_widths() -> dict[str, int]:
    glyph_w: dict[str, int] = {}
    all_txt = ""
    for p in sorted((ROOT / "src/data/fonts").glob("glyphs_*.h")):
        txt = p.read_text(encoding="utf-8")
        all_txt += txt
        for m in re.finditer(r"struct Glyph\s+(gFontgrp_\w+)\s*=\s*\{[^}]*?\.width\s*=\s*(\d+)", txt, re.S):
            glyph_w[m.group(1)] = int(m.group(2))
    m = re.search(r"TextGlyphs_System\s*\[\s*\]\s*=\s*\{([^;]+)\};", all_txt, re.S)
    assert m is not None, "TextGlyphs_System missing in src/data/fonts"
    out: dict[str, int] = {}
    for idx, tok in enumerate(t.strip() for t in m.group(1).split(",") if t.strip()):
        if tok.startswith("&") and tok[1:].strip() in glyph_w:
            out[chr(idx)] = glyph_w[tok[1:].strip()]
    return out


def _load_grado_cjk_system_widths(locale: str) -> dict[str, int]:
    cp_b = (ROOT / f"graphics/fonts/grado/{locale}.system.codepoints.u32le").read_bytes()
    w_b = (ROOT / f"graphics/fonts/grado/{locale}.system.widths.u8").read_bytes()
    cps = struct.unpack(f"<{len(cp_b) // 4}I", cp_b)
    return {chr(cp): w for cp, w in zip(cps, w_b)}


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


def _parse_msg_header_ids(msg_h: Path) -> dict[int, str]:
    by_id: dict[int, str] = {}
    for m in re.finditer(r"^\s*#define\s+(GRADO_MSG_[A-Z0-9_]+)\s+(0x[0-9A-Fa-f]+|\d+)", msg_h.read_text(encoding="utf-8"), re.M):
        by_id[int(m.group(2), 0)] = m.group(1)
    return by_id


def _load_adapter():
    spec = importlib.util.spec_from_file_location("grado_adapter_pres", GRADO_TEXT_DIR / "adapter.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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


def _audit_preprocessed_event_source(
    source_text: str,
    *,
    filename: str,
    env: dict[str, int],
    id_to_macro: dict[int, str],
    macro_has_face: dict[str, bool],
) -> dict[str, Any]:
    """Decode every EventScr array in preprocessed C source into real 32-bit FE8 opcodes."""
    ev_cmd_end = env["EV_CMD_END"]
    ev_cmd_sval = env["EV_CMD_SVAL"]
    ev_cmd_bgm12 = env["EV_CMD_BGMCHANGE_12"]
    ev_cmd_settext = env["EV_CMD_SETTEXTTYPE"]
    ev_cmd_disptext = env["EV_CMD_DISPLAYTEXT"]
    ev_cmd_conttext = env["EV_CMD_CONTINUETEXT"]
    ev_cmd_endtext = env["EV_CMD_ENDTEXT"]
    sub_textstart = env["EVSUBCMD_TEXTSTART"]
    sub_tut = env["EVSUBCMD_TUTORIALTEXTBOXSTART"]
    sub_textshow = env["EVSUBCMD_TEXTSHOW"]
    sub_rema = env["EVSUBCMD_REMA"]
    slot_b = env["EVT_SLOT_B"]

    arr_re = re.compile(r"\b(EventScr_\w+)\s*\[\s*\]\s*=\s*\{(.*?)\};", re.S)
    violations: list[str] = []
    centered_boxes = 0
    portrait_talks = 0
    musc_by_script: dict[str, list[int]] = {}
    ch00_ambush_sequence_ok = False

    for m in arr_re.finditer(source_text):
        sym = m.group(1)
        body = m.group(2)
        raw_items = [tok.strip() for tok in body.split(",") if tok.strip()]
        words: list[int | None] = [_eval_event_word(tok, env) for tok in raw_items]

        active_text_type: int | None = None
        slot_b_val: int | None = None
        pc = 0
        script_muscs: list[int] = []
        seq_ops: list[tuple[str, int]] = []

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

            if cmd == ev_cmd_end:
                break
            elif cmd == ev_cmd_sval:
                if arg0 == slot_b and pc + 1 < len(words):
                    slot_b_val = words[pc + 1]
            elif cmd == ev_cmd_bgm12:
                script_muscs.append(arg0)
                seq_ops.append(("MUSC", arg0))
            elif cmd == ev_cmd_settext:
                active_text_type = sub
                seq_ops.append(("SETTEXT", sub))
            elif cmd == ev_cmd_disptext:
                if sub == sub_textshow:
                    seq_ops.append(("TEXTSHOW", arg0))
                    mac = id_to_macro.get(arg0)
                    if mac is not None and mac in macro_has_face:
                        has_face = macro_has_face[mac]
                        if active_text_type == sub_tut:
                            if slot_b_val != 0xFFFFFFFF:
                                violations.append(
                                    f"{filename}:{sym}: uncentered TUTORIALTEXTBOXSTART for {mac} "
                                    f"(EVT_SLOT_B={slot_b_val!r}, expected 0xFFFFFFFF)"
                                )
                            else:
                                centered_boxes += 1
                            if has_face:
                                violations.append(
                                    f"{filename}:{sym}: portrait dialogue {mac} misrouted to TUTORIALTEXTBOXSTART"
                                )
                        elif active_text_type == sub_textstart:
                            if not has_face:
                                violations.append(
                                    f"{filename}:{sym}: unframed speakerless narration {mac} uses bare TEXTSTART"
                                )
                            else:
                                portrait_talks += 1
                elif sub == sub_rema:
                    slot_b_val = None
                    active_text_type = None
                    seq_ops.append(("REMA", 0))
            elif cmd == ev_cmd_endtext:
                seq_ops.append(("TEXTEND", 0))
            elif cmd == ev_cmd_conttext:
                seq_ops.append(("TEXTCONT", 0))
            pc += stride

        if script_muscs:
            musc_by_script[sym] = script_muscs

        if sym == "EventScr_GradoCh00_Opening":
            idx_sorrow = next((i for i, op in enumerate(seq_ops) if op == ("MUSC", env["SONG_SORROW"])), -1)
            idx_tension = next((i for i, op in enumerate(seq_ops) if op == ("MUSC", env["SONG_TENSION"])), -1)
            idx_show_open = next(
                (i for i, op in enumerate(seq_ops) if op[0] == "TEXTSHOW" and id_to_macro.get(op[1]) == "GRADO_MSG_SCN_CH00_OPEN_01"),
                -1,
            )
            if 0 <= idx_sorrow < idx_show_open < idx_tension:
                if (
                    seq_ops[idx_tension - 1] == ("TEXTEND", 0)
                    and idx_tension + 1 < len(seq_ops)
                    and seq_ops[idx_tension + 1] == ("TEXTCONT", 0)
                ):
                    ch00_ambush_sequence_ok = True

    return {
        "violations": violations,
        "centered_boxes": centered_boxes,
        "portrait_talks": portrait_talks,
        "musc_by_script": musc_by_script,
        "ch00_ambush_sequence_ok": ch00_ambush_sequence_ok,
    }


class GradoPresentationAndBgmTests(unittest.TestCase):
    def test_all_22_trilingual_chapter_titles_numbered_and_fit_192px_banner(self) -> None:
        adapter = _load_adapter()
        adapter.validate_grado_bindings(GRADO_TEXT_DIR, repo_root=ROOT)
        adapter.check_grado_release_providers(GRADO_TEXT_DIR, repo_root=ROOT)

        cats = {
            loc: json.loads((GRADO_TEXT_DIR / f"catalog.{loc}.json").read_text(encoding="utf-8"))["strings"]
            for loc in ("en", "ja", "zh-Hans")
        }
        ascii_w = _load_ascii_system_widths()
        cjk_w = {
            "ja": _load_grado_cjk_system_widths("ja"),
            "zh-Hans": _load_grado_cjk_system_widths("zh-Hans"),
        }

        for _idx, _internal, seg_id, _num, _gaiden, (en_pre, ja_pre, zh_pre) in EXPECTED_CHAPTER_SPEC:
            for loc, prefix in (("en", en_pre), ("ja", ja_pre), ("zh-Hans", zh_pre)):
                raw = cats[loc][seg_id]
                self.assertTrue(raw.endswith("[X]"), f"{loc}:{seg_id} missing [X]")
                body = raw[:-3]
                self.assertTrue(
                    body.startswith(prefix),
                    f"{loc}:{seg_id} = {body!r} missing required chapter number prefix {prefix!r}",
                )
                self.assertGreater(len(body), len(prefix), f"{loc}:{seg_id} has empty title after prefix")
                total_px = 0
                for ch in body:
                    if ord(ch) < 0x80:
                        self.assertIn(ch, ascii_w, f"{loc}:{seg_id} missing ASCII system glyph {ch!r}")
                        total_px += ascii_w[ch]
                    else:
                        self.assertIn(ch, cjk_w[loc], f"{loc}:{seg_id} missing {loc}.system glyph {ch!r}")
                        total_px += cjk_w[loc][ch]
                self.assertLessEqual(
                    total_px,
                    192,
                    f"{loc}:{seg_id} = {body!r} width {total_px}px exceeds 192px (24 tiles) chapter-title banner",
                )

    @unittest.skipUnless(shutil.which("gcc"), "host gcc required for compiled C provider verification")
    def test_compiled_chapterdata_prep_numbers_and_map_bgm_and_boss_bgms(self) -> None:
        with tempfile.TemporaryDirectory(prefix="grado-pres-c-") as td_s:
            td = Path(td_s)
            _generate_msg_header(td)
            fallback_inc = td / "fallback_inc"
            (fallback_inc / "src/data").mkdir(parents=True, exist_ok=True)
            (fallback_inc / "src/data/chapter_settings.h").write_text(
                "struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = { { 0 } };\n",
                encoding="ascii",
            )
            probe_c = td / "probe_presentation.c"
            probe_bin = td / "probe_presentation"

            probe_c.write_text(
                r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "global.h"
#include "chapterdata.h"
#include "bmunit.h"
#include "ekrbattle.h"
#include "m4a.h"
#include "expansion_bgm.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/songs.h"
#include "examples/restoration-of-grado/include/grado_roster.h"

/* Stub symbols referenced by src/chapterdata.c & providers/chapterdata.c */
const void * gChapterDataAssetTable[128] = { 0 };
struct ExtraMapInfo * gExtraMapInfo = NULL;
u8 gGenericBuffer[0x2000];
void (*ReadSramFast)(void const * src, void * dst, u32 size) = NULL;
u32 GetExtraMapMapSize(void) { return 0; }
void const * GetExtraMapMapReadAddr(void) { return NULL; }
char * GetStringFromIndex(int idx) { (void)idx; return ""; }
s16 gBanimIdx[2];
s16 gEfxHpLutOff[2];
struct BattleHit gBattleHitArray[BATTLE_HIT_MAX];
s16 GetBattleAnimRoundTypeFlags(int r) { (void)r; return 0; }
s16 GetEfxHp(int idx) { (void)idx; return 0; }
int CheckRoundCrit(struct Anim * a) { (void)a; return FALSE; }
void Sound_SetDefaultMaxNumChannels(void) {}
CONST_DATA struct ChapterEventGroup gGradoCh00Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh01Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh02Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh03Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh04Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh05Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh05xEvents = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh06Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh07Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh08Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh09Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh10Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh11Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh12Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh13Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh14Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh15Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh16Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh17Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh18Events = { 0 };
CONST_DATA struct ChapterEventGroup gGradoCh18xEvents = { 0 };
CONST_DATA struct ChapterEventGroup gGradoChFinalEvents = { 0 };

#include "examples/restoration-of-grado/providers/chapterdata.c"

struct BmSt gBmSt;
struct PlaySt gPlaySt;
struct BattleStats gBattleStats;
struct BattleUnit gBattleActor;
struct BattleUnit gBattleTarget;
struct BattleUnit * gpEkrBattleUnitLeft = NULL;
struct BattleUnit * gpEkrBattleUnitRight = NULL;
struct MusicPlayerInfo gMPlayInfo_BGM1;
const struct MusicPlayer gMPlayTable[1] = { { 0 } };
const struct Song gSongTable[1] = { { 0 } };
s16 gBanimValid[2];
s16 gBanimTerrain[2];
s16 gBanimCon[2];
s16 gBanimFactionPal[2];
s16 gEkrInitialHitSide;
s16 gEkrDistanceType;
u16 * gBanimSongTable1[8];
u16 * gBanimSongTable2[8];
u16 * gBanimSongTable3[8];
u16 * gBanimSongTable4[8];
u16 * gBanimSongTable5[8];
u16 * gBanimSongTable6[8];
u16 * gBanimSongTable7[8];
u16 * gBanimSongTable8[8];

static struct Unit * sProbeMapUnits[2] = { NULL, NULL };
static int sLastOverrideBgm = -1;

ProcPtr Proc_Start(const struct ProcCmd * script, ProcPtr parent) { (void)script; (void)parent; return NULL; }
void Proc_Break(ProcPtr proc) { (void)proc; }
void Sound_SetBGMVolume(int v) { (void)v; }
void Sound_SetSEVolume(int v) { (void)v; }
void m4aSongNumStart(u16 n) { (void)n; }
void m4aSongNumStop(u16 n) { (void)n; }
void m4aMPlayStop(struct MusicPlayerInfo * p) { (void)p; }
void m4aMPlayImmInit(struct MusicPlayerInfo * p) { (void)p; }
void m4aMPlayPanpotControl(struct MusicPlayerInfo * p, u16 t, s8 pan) { (void)p; (void)t; (void)pan; }
int Div(int a, int b) { return b ? (a / b) : 0; }
int Screen2Pan(int x) { return x; }
struct Anim * GetAnimAnotherSide(struct Anim * a) { return a; }
int GetAISLayerId(struct Anim * a) { (void)a; return 0; }
int GetAnimPosition(struct Anim * a) { (void)a; return 0; }
int GetAnimSpriteRotScaleX(u32 h) { (void)h; return 0; }
int GetAnimSpriteRotScaleY(u32 h) { (void)h; return 0; }
int GetBattleAnimArenaFlag(void) { return 0; }
int GetBanimLinkArenaFlag(void) { return 0; }
int CheckBanimHensei(void) { return FALSE; }
s16 EkrCheckWeaponSieglindeSiegmund(u16 item) { (void)item; return FALSE; }
bool EkrCheckAttackRound(u16 r) { (void)r; return FALSE; }
bool CheckFlag82(void) { return FALSE; }
void SetFlag82(void) {}
struct Unit * GetUnitFromCharId(int pid) {
    int k;
    for (k = 0; k < 2; k++)
    {
        if (sProbeMapUnits[k] != NULL && sProbeMapUnits[k]->pCharacterData != NULL
            && sProbeMapUnits[k]->pCharacterData->number == pid)
            return sProbeMapUnits[k];
    }
    return NULL;
}
void MakeBgmOverridePersist(void) {}
void ExpansionBgm_Override(enum ExpansionBgmContext c, int s) { (void)c; sLastOverrideBgm = s; }
void ExpansionBgm_Restore(enum ExpansionBgmContext c, u16 sp) { (void)c; (void)sp; }
int ExpansionBgm_SelectActionSong(enum ExpansionBgmAction a, const struct Unit * u, int i, enum ExpansionBgmStaffKind sk, int l) {
    (void)a; (void)u; (void)i; (void)sk; return l;
}
int GetItemIndex(int item) { return item & 0xFF; }

#include "examples/restoration-of-grado/providers/banim-efxsound.c"

static int ProbeEkrBattleBgm(int leftPid, u8 leftIndex, int rightPid, u8 rightIndex)
{
    struct CharacterData cLeft;
    struct CharacterData cRight;
    struct ClassData cls;
    struct BattleUnit buLeft;
    struct BattleUnit buRight;

    memset(&cLeft, 0, sizeof(cLeft));
    memset(&cRight, 0, sizeof(cRight));
    memset(&cls, 0, sizeof(cls));
    memset(&buLeft, 0, sizeof(buLeft));
    memset(&buRight, 0, sizeof(buRight));
    memset(&gBmSt, 0, sizeof(gBmSt));
    memset(&gBattleStats, 0, sizeof(gBattleStats));

    cLeft.number = (u8)leftPid;
    cRight.number = (u8)rightPid;
    buLeft.unit.pCharacterData = &cLeft;
    buLeft.unit.pClassData = &cls;
    buLeft.unit.index = leftIndex;
    buRight.unit.pCharacterData = &cRight;
    buRight.unit.pClassData = &cls;
    buRight.unit.index = rightIndex;

    sProbeMapUnits[0] = &buLeft.unit;
    sProbeMapUnits[1] = &buRight.unit;
    gpEkrBattleUnitLeft = &buLeft;
    gpEkrBattleUnitRight = &buRight;
    gBanimValid[POS_L] = TRUE;
    gBanimValid[POS_R] = TRUE;
    gBanimFactionPal[0] = 0;
    gBanimFactionPal[1] = 1;
    gEkrInitialHitSide = 0;
    gEkrDistanceType = 0;
    sLastOverrideBgm = -1;

    EkrPlayMainBGM();
    return sLastOverrideBgm;
}

int main(void)
{
    static const struct {
        const char * name;
        int pid;
    } kBosses[] = {
        { "GRADO_CHAR_BOSS_CH00_RAIDER",   GRADO_CHAR_BOSS_CH00_RAIDER },
        { "GRADO_CHAR_BOSS_CH01_GARR",     GRADO_CHAR_BOSS_CH01_GARR },
        { "GRADO_CHAR_BOSS_CH02_DRUS",     GRADO_CHAR_BOSS_CH02_DRUS },
        { "GRADO_CHAR_BALDRIC",            GRADO_CHAR_BALDRIC },
        { "GRADO_CHAR_BOSS_CH04_HAGEN",    GRADO_CHAR_BOSS_CH04_HAGEN },
        { "GRADO_CHAR_BOSS_CH05_CORBIN",   GRADO_CHAR_BOSS_CH05_CORBIN },
        { "GRADO_CHAR_BOSS_CH05X_ECHO",    GRADO_CHAR_BOSS_CH05X_ECHO },
        { "GRADO_CHAR_BOSS_CH06_SELAS",    GRADO_CHAR_BOSS_CH06_SELAS },
        { "GRADO_CHAR_BOSS_CH07_DELVIN",   GRADO_CHAR_BOSS_CH07_DELVIN },
        { "GRADO_CHAR_KRAHL",              GRADO_CHAR_KRAHL },
        { "GRADO_CHAR_BOSS_CH09_AGITATOR", GRADO_CHAR_BOSS_CH09_AGITATOR },
        { "GRADO_CHAR_WEISS",              GRADO_CHAR_WEISS },
        { "GRADO_CHAR_BOSS_NEWLYON",       GRADO_CHAR_BOSS_NEWLYON },
        { "GRADO_CHAR_BOSS_CH14_VOSK",     GRADO_CHAR_BOSS_CH14_VOSK },
        { "GRADO_CHAR_LUND",               GRADO_CHAR_LUND },
        { "GRADO_CHAR_BOSS_CH15_HOLK",     GRADO_CHAR_BOSS_CH15_HOLK },
        { "GRADO_CHAR_PHANTOM_VALTER",     GRADO_CHAR_PHANTOM_VALTER },
        { "GRADO_CHAR_PHANTOM_SELENA",     GRADO_CHAR_PHANTOM_SELENA },
        { "GRADO_CHAR_PHANTOM_CAELLACH",   GRADO_CHAR_PHANTOM_CAELLACH },
        { "GRADO_CHAR_PHANTOM_RIEV",       GRADO_CHAR_PHANTOM_RIEV },
        { "GRADO_CHAR_PHANTOM_GLEN",       GRADO_CHAR_PHANTOM_GLEN },
        { "GRADO_CHAR_RODERICH",           GRADO_CHAR_RODERICH },
        { "GRADO_CHAR_BOSS_DREAM",         GRADO_CHAR_BOSS_DREAM },
    };
    unsigned i;

    printf("{\"chfinal_is_e21\": %s, \"chapters\": [",
           ((int)GRADO_CHAPTER_CHFINAL == (int)CHAPTER_E_21) ? "true" : "false");
    for (i = 0; i <= GRADO_CHAPTER_CHFINAL; i++)
    {
        const struct ROMChapterData * ch = GetROMChapterStruct(i);
        printf("%s{\"idx\": %u, \"internalName\": \"%s\", \"prepScreenNumber\": %u, "
               "\"blue\": %u, \"red\": %u, \"green\": %u, \"blueH\": %u, \"redH\": %u, \"greenH\": %u, \"altBG\": %u}",
               i ? ", " : "",
               i, ch->internalName, (unsigned)ch->prepScreenNumber,
               (unsigned)ch->mapBgmIds[MAP_BGM_BLUE],
               (unsigned)ch->mapBgmIds[MAP_BGM_RED],
               (unsigned)ch->mapBgmIds[MAP_BGM_GREEN],
               (unsigned)ch->mapBgmIds[MAP_BGM_BLUE_HECTOR],
               (unsigned)ch->mapBgmIds[MAP_BGM_RED_HECTOR],
               (unsigned)ch->mapBgmIds[MAP_BGM_GREEN_HECTOR],
               (unsigned)ch->mapBgmIds[MAP_BGM_BLUE_GREEN_ALT]);
    }
    printf("], \"bosses\": {");
    for (i = 0; i < sizeof(kBosses) / sizeof(kBosses[0]); i++)
    {
        struct CharacterData cdata;
        struct Unit unit;
        memset(&cdata, 0, sizeof(cdata));
        memset(&unit, 0, sizeof(unit));
        cdata.number = (u8)kBosses[i].pid;
        unit.pCharacterData = &cdata;
        printf("%s\"%s\": %d", i ? ", " : "", kBosses[i].name, GetBanimBossBGM(&unit));
    }
    {
        struct CharacterData cdata;
        struct Unit unit;
        memset(&cdata, 0, sizeof(cdata));
        memset(&unit, 0, sizeof(unit));
        cdata.number = GRADO_CHAR_AMELIA;
        unit.pCharacterData = &cdata;
        printf("}, \"amelia_non_boss_bgm\": %d, \"ekr_sides\": {", GetBanimBossBGM(&unit));
    }
    printf("\"left_glen\": %d, \"right_glen\": %d, "
           "\"left_newlyon\": %d, \"right_newlyon\": %d, "
           "\"left_dream\": %d, \"right_dream\": %d, "
           "\"blue_boss_left\": %d, \"blue_boss_right\": %d, \"non_boss\": %d}}\n",
           ProbeEkrBattleBgm(GRADO_CHAR_PHANTOM_GLEN, FACTION_RED | 1, GRADO_CHAR_AMELIA, FACTION_BLUE | 1),
           ProbeEkrBattleBgm(GRADO_CHAR_AMELIA, FACTION_BLUE | 1, GRADO_CHAR_PHANTOM_GLEN, FACTION_RED | 1),
           ProbeEkrBattleBgm(GRADO_CHAR_BOSS_NEWLYON, FACTION_RED | 1, GRADO_CHAR_AMELIA, FACTION_BLUE | 1),
           ProbeEkrBattleBgm(GRADO_CHAR_AMELIA, FACTION_BLUE | 1, GRADO_CHAR_BOSS_NEWLYON, FACTION_RED | 1),
           ProbeEkrBattleBgm(GRADO_CHAR_BOSS_DREAM, FACTION_RED | 1, GRADO_CHAR_AMELIA, FACTION_BLUE | 1),
           ProbeEkrBattleBgm(GRADO_CHAR_AMELIA, FACTION_BLUE | 1, GRADO_CHAR_BOSS_DREAM, FACTION_RED | 1),
           ProbeEkrBattleBgm(GRADO_CHAR_BALDRIC, FACTION_BLUE | 2, GRADO_CHAR_CH01_BRIGAND, FACTION_RED | 1),
           ProbeEkrBattleBgm(GRADO_CHAR_CH01_BRIGAND, FACTION_RED | 1, GRADO_CHAR_BALDRIC, FACTION_BLUE | 2),
           ProbeEkrBattleBgm(GRADO_CHAR_CH01_BRIGAND, FACTION_RED | 1, GRADO_CHAR_AMELIA, FACTION_BLUE | 1));
    return 0;
}
""",
                encoding="utf-8",
            )

            cp_cc = subprocess.run(
                [
                    "gcc",
                    "-std=gnu11",
                    "-Wall",
                    "-Wextra",
                    "-Wno-unused-function",
                    "-Wno-unused-variable",
                    "-Wno-unused-parameter",
                    "-Wno-override-init",
                    "-DMODERN=1",
                    "-DNONMATCHING=1",
                    f"-I{td / 'include'}",
                    f"-I{fallback_inc}",
                    f"-I{ROOT / 'include'}",
                    f"-I{ROOT}",
                    str(probe_c),
                    "-o",
                    str(probe_bin),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(cp_cc.returncode, 0, f"gcc failed:\n{cp_cc.stderr}")
            cp = subprocess.run([str(probe_bin)], check=True, capture_output=True, text=True)
            report = json.loads(cp.stdout)

        self.assertTrue(report["chfinal_is_e21"], "GRADO_CHAPTER_CHFINAL must equal CHAPTER_E_21 (PREP_KIND_FINAL_MAP)")
        self.assertEqual(len(report["chapters"]), 22)

        for row, (exp_idx, exp_name, _seg, exp_num, exp_gaiden, _pre) in zip(report["chapters"], EXPECTED_CHAPTER_SPEC):
            self.assertEqual(row["idx"], exp_idx)
            self.assertEqual(row["internalName"], exp_name)
            prep = row["prepScreenNumber"]
            decoded_num = prep >> 1
            decoded_gaiden = bool(prep & 1)
            self.assertEqual(
                (decoded_num, decoded_gaiden),
                (exp_num, exp_gaiden),
                f"{exp_name}: prepScreenNumber={prep} decoded to ({decoded_num}, {decoded_gaiden}), "
                f"expected ({exp_num}, {exp_gaiden})",
            )
            for slot in ("blue", "red", "green", "blueH", "redH", "greenH"):
                self.assertGreaterEqual(row[slot], 0x01, f"{exp_name}.{slot} BGM is 0")
                self.assertLessEqual(row[slot], 0x46, f"{exp_name}.{slot} BGM 0x{row[slot]:X} invalid")

        # CH-00 specifically must NOT use cheerful SONG_DISTANT_ROADS (0x09)
        ch00 = report["chapters"][0]
        self.assertEqual(ch00["blue"], 0x12)   # SONG_CONFRONT_THE_PAST
        self.assertEqual(ch00["blueH"], 0x12)
        self.assertNotEqual(ch00["altBG"], 0x09)

        # CH-FINAL uses FE8's climactic SONG_THE_FINAL_BATTLE (0x45)
        chfinal = report["chapters"][21]
        self.assertEqual(chfinal["blue"], 0x45)

        # All 23 Grado bosses resolve to valid boss battle tracks via real GetBanimBossBGM()
        valid_boss_songs = {0x1B, 0x1C, 0x1D, 0x1E}
        self.assertEqual(len(report["bosses"]), 23)
        for boss_name, song_id in report["bosses"].items():
            self.assertIn(
                song_id,
                valid_boss_songs,
                f"Boss {boss_name} returned non-boss BGM {song_id}",
            )
        self.assertEqual(report["bosses"]["GRADO_CHAR_PHANTOM_GLEN"], 0x1C)
        self.assertEqual(report["bosses"]["GRADO_CHAR_PHANTOM_VALTER"], 0x1C)
        self.assertEqual(report["bosses"]["GRADO_CHAR_BOSS_NEWLYON"], 0x1D)
        self.assertEqual(report["bosses"]["GRADO_CHAR_BOSS_DREAM"], 0x1E)
        # Negative control: playable lord Amelia is not a boss
        self.assertEqual(report["amelia_non_boss_bgm"], -1)

        # Real EkrPlayMainBGM() must trigger Grado boss BGM on BOTH left AND right battle sides,
        # while suppressing boss override for blue-faction units and ordinary non-boss enemies!
        sides = report["ekr_sides"]
        self.assertEqual(sides["left_glen"], 0x1C)
        self.assertEqual(sides["right_glen"], 0x1C)
        self.assertEqual(sides["left_newlyon"], 0x1D)
        self.assertEqual(sides["right_newlyon"], 0x1D)
        self.assertEqual(sides["left_dream"], 0x1E)
        self.assertEqual(sides["right_dream"], 0x1E)
        self.assertNotIn(sides["blue_boss_left"], valid_boss_songs)
        self.assertNotIn(sides["blue_boss_right"], valid_boss_songs)
        self.assertNotIn(sides["non_boss"], valid_boss_songs)

    @unittest.skipUnless(shutil.which("gcc"), "host gcc -E required for preprocessed EventScr bytecode audit")
    def test_all_22_chapters_preprocessed_events_centered_boxes_no_unframed_narration_and_valid_bgm(self) -> None:
        bindings = json.loads((GRADO_TEXT_DIR / "bindings.json").read_text(encoding="utf-8"))
        cat_en = json.loads((GRADO_TEXT_DIR / "catalog.en.json").read_text(encoding="utf-8"))["strings"]
        macro_has_face = {
            seg["macro"]: ("[LoadFace]" in cat_en[seg["segment_id"]])
            for seg in bindings["segments"]
        }
        enum_env = _load_c_enum_constants(
            ROOT / "include/event.h",
            ROOT / "include/eventscript.h",
            ROOT / "include/constants/songs.h",
            ROOT / "include/constants/chapters.h",
            ROOT / "include/constants/characters.h",
            ROOT / "include/constants/event-flags.h",
            GRADO_DIR / "include/grado_roster.h",
        )

        with tempfile.TemporaryDirectory(prefix="grado-pres-ev-") as td_s:
            td = Path(td_s)
            msg_h = _generate_msg_header(td)
            id_to_macro = _parse_msg_header_ids(msg_h)

            total_centered = 0
            total_talks = 0
            ch00_ambush_ok = False

            for fname in EXPECTED_CHAPTER_EVENT_FILES:
                src_path = GRADO_SRC_DIR / fname
                self.assertTrue(src_path.is_file(), f"missing {src_path}")
                pp = subprocess.run(
                    [
                        "gcc",
                        "-E",
                        "-P",
                        "-DMODERN=1",
                        "-DNONMATCHING=1",
                        f"-I{td / 'include'}",
                        f"-I{ROOT / 'include'}",
                        f"-I{ROOT}",
                        str(src_path),
                    ],
                    cwd=ROOT,
                    check=True,
                    capture_output=True,
                    text=True,
                )
                res = _audit_preprocessed_event_source(
                    pp.stdout,
                    filename=fname,
                    env=enum_env,
                    id_to_macro=id_to_macro,
                    macro_has_face=macro_has_face,
                )
                self.assertEqual(res["violations"], [], f"{fname} EventScr presentation violations: {res['violations']}")
                total_centered += res["centered_boxes"]
                total_talks += res["portrait_talks"]

                # Every chapter must have valid non-zero Opening & Ending MUSC tracks
                open_muscs = [songs for sym, songs in res["musc_by_script"].items() if sym.endswith("_Opening")]
                end_muscs = [songs for sym, songs in res["musc_by_script"].items() if sym.endswith("_Ending")]
                self.assertEqual(len(open_muscs), 1, f"{fname}: expected Opening MUSC script")
                self.assertEqual(len(end_muscs), 1, f"{fname}: expected Ending MUSC script")
                for sid in open_muscs[0] + end_muscs[0]:
                    self.assertGreaterEqual(sid, 0x01, f"{fname}: invalid MUSC song ID {sid}")
                    self.assertLessEqual(sid, 0x46, f"{fname}: invalid MUSC song ID 0x{sid:X}")

                if fname == "ch00_events.c":
                    self.assertEqual(open_muscs[0], [enum_env["SONG_SORROW"], enum_env["SONG_TENSION"]])
                    self.assertEqual(end_muscs[0], [enum_env["SONG_INTO_THE_SHADOW_OF_VICTORY"]])
                    ch00_ambush_ok = res["ch00_ambush_sequence_ok"]

            self.assertTrue(ch00_ambush_ok, "CH-00 Opening must play SONG_SORROW then switch to SONG_TENSION on ambush")
            self.assertGreaterEqual(total_centered, 200, "expected >= 200 centered scroll boxes across 22 chapters")
            self.assertGreaterEqual(total_talks, 40, "expected portrait dialogues preserved on TEXTSTART")

            # Negative controls: removing SVAL(EVT_SLOT_B, 0xFFFFFFFF) or using bare TEXTSTART on
            # a speakerless narration segment MUST be rejected by the EventScr bytecode auditor!
            bad_uncentered_c = td / "bad_uncentered.c"
            bad_uncentered_c.write_text(
                '#include "global.h"\n#include "EAstdlib.h"\n#include "constants/msg.h"\n'
                'CONST_DATA EventScr EventScr_BadUncentered[] = {\n'
                '    TUTORIALTEXTBOXSTART\n'
                '    TEXTSHOW(GRADO_MSG_SCN_CH00_OMEN_FLAG)\n'
                '    TEXTEND\n'
                '    REMA\n'
                '    ENDA\n'
                '};\n',
                encoding="utf-8",
            )
            pp_bad1 = subprocess.run(
                ["gcc", "-E", "-P", f"-I{td / 'include'}", f"-I{ROOT / 'include'}", str(bad_uncentered_c)],
                cwd=ROOT, check=True, capture_output=True, text=True,
            )
            res_bad1 = _audit_preprocessed_event_source(
                pp_bad1.stdout, filename="bad_uncentered.c", env=enum_env,
                id_to_macro=id_to_macro, macro_has_face=macro_has_face,
            )
            self.assertTrue(
                any("uncentered TUTORIALTEXTBOXSTART" in v for v in res_bad1["violations"]),
                f"negative control failed to reject uncentered box: {res_bad1}",
            )

            bad_unframed_c = td / "bad_unframed.c"
            bad_unframed_c.write_text(
                '#include "global.h"\n#include "EAstdlib.h"\n#include "constants/msg.h"\n'
                'CONST_DATA EventScr EventScr_BadUnframed[] = {\n'
                '    TEXTSTART\n'
                '    TEXTSHOW(GRADO_MSG_SCN_WM_CH00_PART1)\n'
                '    TEXTEND\n'
                '    REMA\n'
                '    ENDA\n'
                '};\n',
                encoding="utf-8",
            )
            pp_bad2 = subprocess.run(
                ["gcc", "-E", "-P", f"-I{td / 'include'}", f"-I{ROOT / 'include'}", str(bad_unframed_c)],
                cwd=ROOT, check=True, capture_output=True, text=True,
            )
            res_bad2 = _audit_preprocessed_event_source(
                pp_bad2.stdout, filename="bad_unframed.c", env=enum_env,
                id_to_macro=id_to_macro, macro_has_face=macro_has_face,
            )
            self.assertTrue(
                any("unframed speakerless narration" in v for v in res_bad2["violations"]),
                f"negative control failed to reject unframed speakerless narration: {res_bad2}",
            )

    @unittest.skipUnless(shutil.which("gcc"), "host gcc -E required for preprocessed EventScr bytecode audit")
    def test_all_18_character_join_events_emit_comrades_bgm_bytecode_and_negative_controls(self) -> None:
        """TC-GRADO-RECRUIT-BGM-001 (#699): audit real preprocessed 32-bit FE8 EventScr bytecode
        and real sound/song_table.s player slots (ms=0 BGM1 vs ms=1 BGM2) for all 18 join/recruitment
        scripts across all 22 chapters, plus negative controls."""
        enum_env = _load_c_enum_constants(
            ROOT / "include/event.h",
            ROOT / "include/eventscript.h",
            ROOT / "include/constants/songs.h",
            ROOT / "include/constants/chapters.h",
            ROOT / "include/constants/characters.h",
            ROOT / "include/constants/event-flags.h",
            GRADO_DIR / "include/grado_roster.h",
        )
        song_table_ms: list[int] = [
            int(m.group(1))
            for m in re.finditer(
                r"^\s*song\s+\S+\s*,\s*(\d+)\s*,\s*\d+",
                (ROOT / "sound/song_table.s").read_text(encoding="utf-8"),
                re.M,
            )
        ]
        self.assertGreater(len(song_table_ms), 0x50, "failed to parse sound/song_table.s")

        ev_end = enum_env["EV_CMD_END"]
        ev_call = enum_env["EV_CMD_CALL"]
        ev_bgm12 = enum_env["EV_CMD_BGMCHANGE_12"]
        ev_bgm13 = enum_env["EV_CMD_BGMCHANGE_13"]
        ev_bgmov = enum_env["EV_CMD_BGMOVERWRITE"]
        sub_muss = enum_env["EVSUBCMD_MUSS"]
        sub_mure = enum_env["EVSUBCMD_MURE"]
        ev_stal = enum_env["EV_CMD_STALL"]
        ev_disptext = enum_env["EV_CMD_DISPLAYTEXT"]
        sub_textshow = enum_env["EVSUBCMD_TEXTSHOW"]
        song_comrades = enum_env["SONG_COMRADES"]
        song_victory = enum_env["SONG_INTO_THE_SHADOW_OF_VICTORY"]
        self.assertEqual(song_table_ms[song_comrades], 0, "SONG_COMRADES must use BGM1 (ms=0)")

        def _decode_script_ops(pp_text: str, sym: str) -> list[tuple[str, int]]:
            m = re.search(rf"\b{re.escape(sym)}\s*\[\s*\]\s*=\s*\{{(.*?)\}};", pp_text, re.S)
            self.assertIsNotNone(m, f"missing EventScr array {sym}")
            assert m is not None
            raw_items = [tok.strip() for tok in m.group(1).split(",") if tok.strip()]
            words = [_eval_event_word(tok, enum_env) for tok in raw_items]
            ops: list[tuple[str, int]] = []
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
                if cmd == ev_end:
                    break
                elif cmd == ev_call and pc + 1 < len(raw_items) and re.search(r"\bEventScr_CommonPrep\b", raw_items[pc + 1]):
                    ops.append(("PREP", 0))
                elif cmd == ev_bgm12:
                    ops.append(("MUSC", arg0))
                elif cmd == ev_bgm13:
                    ops.append(("BGM13_FADEOUT", 0) if arg0 == 0x7FFF else ("BGM13_START", arg0))
                elif cmd == ev_bgmov and sub == sub_muss:
                    ops.append(("MUSS", arg0))
                elif cmd == ev_bgmov and sub == sub_mure:
                    ops.append(("MURE", arg0))
                elif cmd == ev_stal:
                    ops.append(("STAL", arg0))
                elif cmd == ev_disptext and sub == sub_textshow:
                    ops.append(("TEXTSHOW", arg0))
                pc += stride
            return ops

        def _muss_respects_bgm2_player(ops: list[tuple[str, int]], initial_bgm: int) -> bool:
            active_bgm = initial_bgm
            for op, arg in ops:
                if op in ("MUSC", "BGM13_START"):
                    active_bgm = -1 if (arg >= 0x8000 or arg == 0x7FFF) else arg
                elif op == "BGM13_FADEOUT":
                    active_bgm = 0
                elif op == "MUSS":
                    if not (0 <= active_bgm < len(song_table_ms) and song_table_ms[active_bgm] == 1):
                        return False
            return True

        music_change_ops = ("MUSC", "BGM13_START", "BGM13_FADEOUT", "MUSS", "MURE")

        def _has_valid_override_join(
            ops: list[tuple[str, int]],
            join_msg_id: int,
            *,
            initial_bgm: int,
            before_prep: bool,
            notice_msg_id: int | None = None,
        ) -> bool:
            scope = ops
            if before_prep:
                prep_idx = next((i for i, op in enumerate(ops) if op[0] == "PREP"), -1)
                if prep_idx < 0:
                    return False
                scope = ops[:prep_idx]
            if not _muss_respects_bgm2_player(scope, initial_bgm):
                return False
            mc = [(i, op, arg) for i, (op, arg) in enumerate(scope) if op in music_change_ops]
            if before_prep:
                if len(mc) != 3:
                    return False
                (i_open, op0, s0), (i_muss, op1, s1), (i_mure, op2, s2) = mc
                if not (
                    i_open == 0
                    and op0 == "MUSC"
                    and 0 <= s0 < len(song_table_ms)
                    and song_table_ms[s0] == 1
                    and op1 == "MUSS"
                    and s1 == song_comrades
                    and op2 == "MURE"
                    and s2 == 0x2
                ):
                    return False
            else:
                if len(mc) != 2:
                    return False
                (i_muss, op1, s1), (i_mure, op2, s2) = mc
                if not (op1 == "MUSS" and s1 == song_comrades and op2 == "MURE" and s2 == 0x2):
                    return False
            if not (i_muss + 1 < len(scope) and scope[i_muss + 1] == ("STAL", 33)):
                return False
            text_idx = next(
                (i for i, op in enumerate(scope) if op == ("TEXTSHOW", join_msg_id)),
                -1,
            )
            if not (i_muss + 1 < text_idx < i_mure):
                return False
            if notice_msg_id is not None:
                notice_idx = next(
                    (i for i, op in enumerate(scope) if op == ("TEXTSHOW", notice_msg_id)),
                    -1,
                )
                if not (i_mure < notice_idx):
                    return False
            return True

        def _has_valid_musc_opening_join(
            ops: list[tuple[str, int]],
            open_song_id: int,
            join_msg_id: int,
            after_restore_msg_id: int | None = None,
        ) -> bool:
            prep_idx = next((i for i, op in enumerate(ops) if op[0] == "PREP"), -1)
            if prep_idx < 0:
                return False
            scope = ops[:prep_idx]
            if song_table_ms[open_song_id] != 0:
                return False
            mc = [(i, op, arg) for i, (op, arg) in enumerate(scope) if op in music_change_ops]
            if len(mc) != 3:
                return False
            (i_open1, op0, s0), (i_com, op1, s1), (i_open2, op2, s2) = mc
            if not (
                i_open1 == 0
                and op0 == "MUSC" and s0 == open_song_id
                and op1 == "MUSC" and s1 == song_comrades
                and op2 == "MUSC" and s2 == open_song_id
            ):
                return False
            i_text = next((i for i, op in enumerate(scope) if op == ("TEXTSHOW", join_msg_id)), -1)
            if not (i_com < i_text < i_open2):
                return False
            if after_restore_msg_id is not None:
                i_after = next((i for i, op in enumerate(scope) if op == ("TEXTSHOW", after_restore_msg_id)), -1)
                if not (i_open2 < i_after):
                    return False
            return True

        def _has_valid_ch02_ending_knoll_join(
            ops: list[tuple[str, int]],
            *,
            act_id: int,
            ret_id: int,
            part3_id: int,
            notice_id: int,
        ) -> bool:
            mc = [(i, op, arg) for i, (op, arg) in enumerate(ops) if op in music_change_ops]
            if len(mc) != 2:
                return False
            (i_com, op0, s0), (i_vic, op1, s1) = mc
            if not (i_com == 0 and op0 == "MUSC" and s0 == song_comrades and op1 == "MUSC" and s1 == song_victory):
                return False
            try:
                i_act = ops.index(("TEXTSHOW", act_id))
                i_ret = ops.index(("TEXTSHOW", ret_id))
                i_p3 = ops.index(("TEXTSHOW", part3_id))
                i_not = ops.index(("TEXTSHOW", notice_id))
            except ValueError:
                return False
            return i_com < i_act < i_ret < i_p3 < i_vic < i_not

        # Parse each chapter's MAP_BGM_BLUE from providers/chapterdata.c so mid-map MUSS checks use real chapter BGM.
        chdata_src = (GRADO_PROVIDERS_DIR / "chapterdata.c").read_text(encoding="utf-8")
        chapter_blue_bgm: dict[str, int] = {}
        for m_ch in re.finditer(
            r"sGrado(Ch\w+)ChapterData\s*=\s*\{.*?\[MAP_BGM_BLUE\]\s*=\s*(SONG_[A-Z0-9_]+)",
            chdata_src,
            re.S,
        ):
            chapter_blue_bgm[f"{m_ch.group(1).lower()}_events.c"] = enum_env[m_ch.group(2)]
        self.assertEqual(len(chapter_blue_bgm), 22)
        for fname, blue_sid in chapter_blue_bgm.items():
            self.assertEqual(song_table_ms[blue_sid], 1, f"{fname} MAP_BGM_BLUE 0x{blue_sid:X} must use BGM2 (ms=1)")

        with tempfile.TemporaryDirectory(prefix="grado-recruit-bgm-") as td_s:
            td = Path(td_s)
            msg_h = _generate_msg_header(td)
            macro_to_id = {v: k for k, v in _parse_msg_header_ids(msg_h).items()}

            pp_cache: dict[str, str] = {}

            def _pp(fname: str) -> str:
                if fname not in pp_cache:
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
                            str(GRADO_SRC_DIR / fname),
                        ],
                        cwd=ROOT,
                        check=True,
                        capture_output=True,
                        text=True,
                    )
                    pp_cache[fname] = cp.stdout
                return pp_cache[fname]

            # Global 22-chapter m4a player invariant: NO EventScr in ANY chapter may call MUSS over an ms=0 (BGM1) song!
            for fname in EXPECTED_CHAPTER_EVENT_FILES:
                pp_text = _pp(fname)
                for m_arr in re.finditer(r"\b(EventScr_\w+)\s*\[\s*\]\s*=\s*\{", pp_text):
                    sym = m_arr.group(1)
                    ops = _decode_script_ops(pp_text, sym)
                    init_bgm = 0 if sym.endswith(("_Opening", "_Ending")) else chapter_blue_bgm[fname]
                    self.assertTrue(
                        _muss_respects_bgm2_player(ops, init_bgm),
                        f"{fname}:{sym} calls MUSS while active BGM uses BGM1 (ms=0): {ops}",
                    )

            # 12 BGM2 (ms=1) MUSS/MURE override join scripts (11 mid-map + CH-08 Opening SONG_TENSION).
            override_specs: tuple[tuple[str, str, str, bool, str | None], ...] = (
                ("ch01_events.c", "EventScr_GradoCh01_VisitV2",          "GRADO_MSG_SCN_CH01_TALK_REVA",         False, "GRADO_MSG_UI_NOTICE_SCN_CH01_TALK_REVA"),
                ("ch02_events.c", "EventScr_GradoCh02_TalkOdoByDuessel", "GRADO_MSG_SCN_CH02_TALK_ODO_DUESSEL",  False, "GRADO_MSG_SCN_CH02_TALK_ODO_PART3"),
                ("ch02_events.c", "EventScr_GradoCh02_TalkOdoByAmelia",  "GRADO_MSG_SCN_CH02_TALK_ODO_AMELIA",   False, "GRADO_MSG_SCN_CH02_TALK_ODO_PART3"),
                ("ch02_events.c", "EventScr_GradoCh02_TalkPerrinByAmelia","GRADO_MSG_SCN_CH02_TALK_PERRIN_AMELIA", False, "GRADO_MSG_SCN_CH02_TALK_PERRIN_PART3"),
                ("ch02_events.c", "EventScr_GradoCh02_TalkPerrinByDuessel","GRADO_MSG_SCN_CH02_TALK_PERRIN_DUESSEL", False, "GRADO_MSG_SCN_CH02_TALK_PERRIN_PART3"),
                ("ch04_events.c", "EventScr_GradoCh04_TalkRein",         "GRADO_MSG_SCN_CH04_TALK_REIN",         False, "GRADO_MSG_UI_NOTICE_SCN_CH04_TALK_REIN"),
                ("ch05_events.c", "EventScr_GradoCh05_TalkVera",         "GRADO_MSG_SCN_CH05_TALK_VERA",         False, None),
                ("ch07_events.c", "EventScr_GradoCh07_TalkFalk",         "GRADO_MSG_SCN_CH07_TALK_FALK_CORMAG",  False, None),
                ("ch08_events.c", "EventScr_GradoCh08_Opening",          "GRADO_MSG_SCN_CH08_JOIN_MERCS",        True,  "GRADO_MSG_UI_NOTICE_CH08_JOIN_MERCS"),
                ("ch08_events.c", "EventScr_GradoCh08_TalkHalric",       "GRADO_MSG_SCN_CH08_TALK_HALRIC",       False, None),
                ("ch09_events.c", "EventScr_GradoCh09_TalkElna",         "GRADO_MSG_SCN_CH09_TALK_ELNA",         False, None),
                ("ch09_events.c", "EventScr_GradoCh09_TalkArtur",        "GRADO_MSG_SCN_CH09_TALK_ARTUR",        False, "GRADO_MSG_UI_NOTICE_SCN_CH09_TALK_ARTUR"),
            )
            self.assertEqual(len(override_specs), 12)
            for fname, sym, msg_mac, before_prep, notice_mac in override_specs:
                ops = _decode_script_ops(_pp(fname), sym)
                init_bgm = 0 if before_prep else chapter_blue_bgm[fname]
                self.assertTrue(
                    _has_valid_override_join(
                        ops,
                        macro_to_id[msg_mac],
                        initial_bgm=init_bgm,
                        before_prep=before_prep,
                        notice_msg_id=macro_to_id[notice_mac] if notice_mac is not None else None,
                    ),
                    f"{fname}:{sym} failed BGM2 MUSS(SONG_COMRADES)->STAL(33)->TEXTSHOW({msg_mac})->MURE(0x2) contract: {ops}",
                )

            # 5 BGM1 (ms=0) opening join scripts using MUSC(openSong) -> MUSC(SONG_COMRADES) -> MUSC(openSong).
            musc_opening_specs: tuple[tuple[str, str, str, str, str], ...] = (
                ("ch03_events.c", "EventScr_GradoCh03_Opening", "SONG_INDIGNATION",            "GRADO_MSG_SCN_CH03_OPEN_01_TALK", "GRADO_MSG_SCN_CH03_OPEN_01_LOCAL"),
                ("ch06_events.c", "EventScr_GradoCh06_Opening", "SONG_SOLVE_THE_RIDDLE",       "GRADO_MSG_SCN_CH06_JOIN_ENVOYS",  "GRADO_MSG_UI_NOTICE_CH06_JOIN_ENVOYS"),
                ("ch12_events.c", "EventScr_GradoCh12_Opening", "SONG_LYON_ORGAN_ARRANGEMENT", "GRADO_MSG_SCN_CH12_JOIN_MAGES",   "GRADO_MSG_UI_NOTICE_CH12_JOIN_MAGES"),
                ("ch13_events.c", "EventScr_GradoCh13_Opening", "SONG_INDIGNATION",            "GRADO_MSG_SCN_CH13_JOIN_TANA",    "GRADO_MSG_UI_NOTICE_CH13_JOIN_TANA"),
                ("ch15_events.c", "EventScr_GradoCh15_Opening", "SONG_SOLVE_THE_RIDDLE",       "GRADO_MSG_SCN_CH15_JOIN_RAUSTEN", "GRADO_MSG_UI_NOTICE_CH15_JOIN_RAUSTEN"),
            )
            self.assertEqual(len(musc_opening_specs), 5)
            for fname, sym, open_song_mac, join_mac, after_mac in musc_opening_specs:
                ops = _decode_script_ops(_pp(fname), sym)
                self.assertTrue(
                    _has_valid_musc_opening_join(
                        ops,
                        enum_env[open_song_mac],
                        macro_to_id[join_mac],
                        macro_to_id[after_mac],
                    ),
                    f"{fname}:{sym} failed BGM1 MUSC({open_song_mac})->MUSC(SONG_COMRADES)->MUSC({open_song_mac}) contract: {ops}",
                )

            # 18th join script: CH-02 Ending (Knoll joins via exact MUSC(SONG_COMRADES) -> MUSC(SONG_INTO_THE_SHADOW_OF_VICTORY)).
            ch02_end_ops = _decode_script_ops(_pp("ch02_events.c"), "EventScr_GradoCh02_Ending")
            self.assertTrue(
                _has_valid_ch02_ending_knoll_join(
                    ch02_end_ops,
                    act_id=macro_to_id["GRADO_MSG_SCN_CH02_END_KNOLL_DUESSEL_ACTIVE"],
                    ret_id=macro_to_id["GRADO_MSG_SCN_CH02_END_KNOLL_DUESSEL_RETIRED"],
                    part3_id=macro_to_id["GRADO_MSG_SCN_CH02_END_KNOLL_PART3"],
                    notice_id=macro_to_id["GRADO_MSG_SCN_CH02_END_KNOLL_RECRUIT_NOTICE"],
                ),
                f"ch02_events.c:EventScr_GradoCh02_Ending failed Knoll MUSC contract: {ch02_end_ops}",
            )

            # Non-recruit CHAR persuasion scripts must NOT emit MUSS(SONG_COMRADES).
            for fname, sym in (
                ("ch03_events.c", "EventScr_GradoCh03_TalkKahn"),
                ("ch03_events.c", "EventScr_GradoCh03_TalkKahnByAmelia"),
                ("ch07_events.c", "EventScr_GradoCh07_TalkOran"),
                ("ch13_events.c", "EventScr_GradoCh13_TalkOldGuard"),
            ):
                ops = _decode_script_ops(_pp(fname), sym)
                self.assertFalse(
                    any(op == ("MUSS", song_comrades) for op in ops),
                    f"non-recruit {fname}:{sym} unexpectedly emitted MUSS(SONG_COMRADES)",
                )

            # Semantics-preserving formatting control + negative controls across all 3 validator families.
            def _decode_synthetic(snippet: str, sym: str) -> list[tuple[str, int]]:
                cfile = td / f"{sym}.c"
                cfile.write_text(
                    '#include "global.h"\n#include "EAstdlib.h"\n'
                    '#include "constants/msg.h"\n#include "constants/songs.h"\n'
                    "extern CONST_DATA EventListScr EventScr_CommonPrep[];\n"
                    + snippet,
                    encoding="utf-8",
                )
                pp = subprocess.run(
                    ["gcc", "-E", "-P", f"-I{td / 'include'}", f"-I{ROOT / 'include'}", str(cfile)],
                    cwd=ROOT, check=True, capture_output=True, text=True,
                )
                return _decode_script_ops(pp.stdout, sym)

            def _check_synthetic(snippet: str, sym: str, *, initial_bgm: int) -> bool:
                return _has_valid_override_join(
                    _decode_synthetic(snippet, sym),
                    macro_to_id["GRADO_MSG_SCN_CH09_TALK_ELNA"],
                    initial_bgm=initial_bgm,
                    before_prep=False,
                )

            ch09_blue = chapter_blue_bgm["ch09_events.c"]
            self.assertTrue(
                _check_synthetic(
                    "CONST_DATA EventScr EventScr_ReformattedJoin[] = {\n"
                    "    MUSS ( SONG_COMRADES )\n    STAL ( 33 )\n"
                    "    TEXTSTART TEXTSHOW ( GRADO_MSG_SCN_CH09_TALK_ELNA ) TEXTEND REMA\n"
                    "    MURE ( 0x2 ) EVBIT_T(7) ENDA\n};\n",
                    "EventScr_ReformattedJoin",
                    initial_bgm=ch09_blue,
                )
            )
            self.assertFalse(
                _check_synthetic(
                    "CONST_DATA EventScr EventScr_NoBgmJoin[] = {\n"
                    "    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA\n"
                    "    EVBIT_T(7) ENDA\n};\n",
                    "EventScr_NoBgmJoin",
                    initial_bgm=ch09_blue,
                )
            )
            self.assertFalse(
                _check_synthetic(
                    "CONST_DATA EventScr EventScr_NoStallJoin[] = {\n"
                    "    MUSS(SONG_COMRADES)\n"
                    "    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA\n"
                    "    MURE(0x2) EVBIT_T(7) ENDA\n};\n",
                    "EventScr_NoStallJoin",
                    initial_bgm=ch09_blue,
                )
            )
            self.assertFalse(
                _check_synthetic(
                    "CONST_DATA EventScr EventScr_NoRestoreJoin[] = {\n"
                    "    MUSS(SONG_COMRADES) STAL(33)\n"
                    "    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA\n"
                    "    EVBIT_T(7) ENDA\n};\n",
                    "EventScr_NoRestoreJoin",
                    initial_bgm=ch09_blue,
                )
            )
            self.assertFalse(
                _check_synthetic(
                    "CONST_DATA EventScr EventScr_MussOverBgm1[] = {\n"
                    "    MUSC(SONG_INDIGNATION)\n"
                    "    MUSS(SONG_COMRADES) STAL(33)\n"
                    "    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA\n"
                    "    MURE(0x2) EVBIT_T(7) ENDA\n};\n",
                    "EventScr_MussOverBgm1",
                    initial_bgm=0,
                )
            )
            self.assertFalse(
                _check_synthetic(
                    "CONST_DATA EventScr EventScr_MuscfastBgm1BeforeMuss[] = {\n"
                    "    MUSCFAST(SONG_INDIGNATION)\n"
                    "    MUSS(SONG_COMRADES) STAL(33)\n"
                    "    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA\n"
                    "    MURE(0x2) EVBIT_T(7) ENDA\n};\n",
                    "EventScr_MuscfastBgm1BeforeMuss",
                    initial_bgm=ch09_blue,
                )
            )
            self.assertFalse(
                _check_synthetic(
                    "CONST_DATA EventScr EventScr_Bgm13FadeOutBeforeMuss[] = {\n"
                    "    MUSCFAST(SONG_SILENT)\n"
                    "    MUSS(SONG_COMRADES) STAL(33)\n"
                    "    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA\n"
                    "    MURE(0x2) EVBIT_T(7) ENDA\n};\n",
                    "EventScr_Bgm13FadeOutBeforeMuss",
                    initial_bgm=ch09_blue,
                )
            )
            self.assertFalse(
                _check_synthetic(
                    "CONST_DATA EventScr EventScr_Bgm13InsideMuss[] = {\n"
                    "    MUSS(SONG_COMRADES) STAL(33)\n"
                    "    MUSCFAST(SONG_SILENT)\n"
                    "    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH09_TALK_ELNA) TEXTEND REMA\n"
                    "    MURE(0x2) EVBIT_T(7) ENDA\n};\n",
                    "EventScr_Bgm13InsideMuss",
                    initial_bgm=ch09_blue,
                )
            )
            self.assertFalse(
                _has_valid_musc_opening_join(
                    _decode_synthetic(
                        "CONST_DATA EventScr EventScr_OpeningSilentFade[] = {\n"
                        "    MUSC(SONG_INDIGNATION)\n"
                        "    MUSC(SONG_COMRADES)\n"
                        "    MUSCFAST(SONG_SILENT)\n"
                        "    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH03_OPEN_01_TALK) TEXTEND REMA\n"
                        "    MUSC(SONG_INDIGNATION)\n"
                        "    CALL(EventScr_CommonPrep)\n"
                        "    EVBIT_T(7) ENDA\n};\n",
                        "EventScr_OpeningSilentFade",
                    ),
                    enum_env["SONG_INDIGNATION"],
                    macro_to_id["GRADO_MSG_SCN_CH03_OPEN_01_TALK"],
                )
            )
            self.assertFalse(
                _has_valid_ch02_ending_knoll_join(
                    _decode_synthetic(
                        "CONST_DATA EventScr EventScr_EndingSilentFade[] = {\n"
                        "    MUSC(SONG_COMRADES)\n"
                        "    MUSCFAST(SONG_SILENT)\n"
                        "    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH02_END_KNOLL_DUESSEL_ACTIVE) TEXTEND REMA\n"
                        "    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH02_END_KNOLL_DUESSEL_RETIRED) TEXTEND REMA\n"
                        "    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH02_END_KNOLL_PART3) TEXTEND REMA\n"
                        "    MUSC(SONG_INTO_THE_SHADOW_OF_VICTORY)\n"
                        "    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART\n"
                        "    TEXTSHOW(GRADO_MSG_SCN_CH02_END_KNOLL_RECRUIT_NOTICE) TEXTEND REMA\n"
                        "    EVBIT_T(7) ENDA\n};\n",
                        "EventScr_EndingSilentFade",
                    ),
                    act_id=macro_to_id["GRADO_MSG_SCN_CH02_END_KNOLL_DUESSEL_ACTIVE"],
                    ret_id=macro_to_id["GRADO_MSG_SCN_CH02_END_KNOLL_DUESSEL_RETIRED"],
                    part3_id=macro_to_id["GRADO_MSG_SCN_CH02_END_KNOLL_PART3"],
                    notice_id=macro_to_id["GRADO_MSG_SCN_CH02_END_KNOLL_RECRUIT_NOTICE"],
                )
            )

    def test_project_isolation_leaves_default_framework_providers_untouched(self) -> None:
        proj_mk = (GRADO_DIR / "project.mk").read_text(encoding="utf-8")
        self.assertIn(
            "src/banim-efxsound.c=examples/restoration-of-grado/providers/banim-efxsound.c",
            proj_mk,
        )
        self.assertIn(
            "src/chapterdata.c=examples/restoration-of-grado/providers/chapterdata.c",
            proj_mk,
        )
        # Default framework banim-efxsound.c and chapterdata.c must not reference Grado symbols.
        self.assertNotIn("GRADO_CHAR_", (ROOT / "src/banim-efxsound.c").read_text(encoding="utf-8"))
        self.assertNotIn("GRADO_CH00", (ROOT / "src/chapterdata.c").read_text(encoding="utf-8"))

    def test_live_target_rom_ch00_bgm_transitions_and_centered_scroll_box(self) -> None:
        if not DEFAULT_PRIMARY_ROM.is_file() or not DEFAULT_PRIMARY_ELF.is_file():
            self.skipTest("primary Restoration of Grado release ROM/ELF not built")

        playtest_dir = ROOT / "tools/gba-playtest"
        if str(playtest_dir) not in sys.path:
            sys.path.insert(0, str(playtest_dir))
        import gba_playtest  # type: ignore[import-not-found]
        import probe_bindings  # type: ignore[import-not-found]

        resolver = probe_bindings.ElfSymbolResolver(DEFAULT_PRIMARY_ELF)
        # Resolve gEventSlots dynamically from the linked ELF (assembly symbol lacks ELF st_size
        # so probe_bindings rejects symbolic offsets, while nm gives its exact runtime address).
        nm_out = subprocess.check_output(
            ["arm-none-eabi-nm", str(DEFAULT_PRIMARY_ELF)], text=True
        )
        m_slots = re.search(r"^([0-9a-fA-F]+)\s+\S\s+gEventSlots$", nm_out, re.M)
        self.assertIsNotNone(m_slots, "gEventSlots missing from primary ELF symbol table")
        slot_b_addr = f"0x{int(m_slots.group(1), 16) + 0x2C:08x}"

        frames = [
            {"start": 90, "end": 95, "keys": ["A"]},        # commit English
            {"start": 155, "end": 160, "keys": ["START"]},  # skip intro logo
            {"start": 220, "end": 225, "keys": ["A"]},      # press start on title
            {"start": 285, "end": 290, "keys": ["START"]},
            {"start": 700, "end": 706, "keys": ["A"]},      # New Game
            {"start": 950, "end": 956, "keys": ["START"]},
            {"start": 1080, "end": 1086, "keys": ["A"]},
            {"start": 1200, "end": 1206, "keys": ["A"]},
            {"start": 1300, "end": 1306, "keys": ["DOWN"]},
            {"start": 1340, "end": 1346, "keys": ["A"]},
            {"start": 1450, "end": 1456, "keys": ["A"]},    # confirm Normal -> CH-00 intro
            {"start": 1850, "end": 1856, "keys": ["START"]},
            {"start": 1990, "end": 1996, "keys": ["START"]},
        ]
        checkpoints = []
        t = 2350
        for step_idx in range(32):
            frames.append({"start": t, "end": t + 4, "keys": ["A"]})
            checkpoints.append(
                {
                    "name": f"step_{step_idx:02d}",
                    "frame": t + 40,
                    "framebuffer": False,
                    "probes": [
                        {"address": "gPlaySt+0x0E", "size": 1},
                        {"address": "gSoundSt+0x04", "size": 2},
                        {"address": "gBoxDialogueConf+0x42", "size": 2},
                        {"address": "gPlaySt+0x10", "size": 2},
                        {"address": slot_b_addr, "size": 4},
                        {"address": "sTalkStateCore+0x00", "size": 4},
                    ],
                }
            )
            t += 70

        scen_doc = {
            "schema_version": 1,
            "name": "grado-presentation-ch00-live",
            "frames": frames,
            "checkpoints": checkpoints,
        }
        with tempfile.TemporaryDirectory(prefix="grado-pres-emu-") as td_s:
            td = Path(td_s)
            scen_path = td / "scen.json"
            scen_path.write_text(json.dumps(scen_doc), encoding="utf-8")
            blank = td / "blank.sav"
            blank.write_bytes(b"\xFF" * 0x8000)
            scen = gba_playtest.load_scenario(scen_path, symbol_resolver=resolver)
            actual = gba_playtest.capture(DEFAULT_PRIMARY_ROM, scen, sram_image=blank)

        steps = [
            {p["address"].lower(): int(p["value"], 0) for p in c["probes"]}
            for c in actual["checkpoints"]
        ]

        # Classify every time-ordered sample by its coupled
        # (chapter, turn, song, box_cfg, slot_b, talk_str) state and prove the exact
        # contiguous causal state-machine transition sequence with zero regressions:
        #   funeral_eulogy -> ambush_dialogue -> objective_scroll_box -> [turn1_phase_change] -> turn1_map_phase
        phase_trace: list[str] = []
        funeral_talk_ptrs: list[int] = []
        ambush_talk_ptrs: list[int] = []
        for idx, s in enumerate(steps):
            ch = s["gplayst+0x0e"]
            turn = s["gplayst+0x10"]
            song = s["gsoundst+0x04"]
            box = s["gboxdialogueconf+0x42"]
            slot_b = s[slot_b_addr]
            talk_ptr = s["stalkstatecore+0x00"]

            self.assertEqual(ch, 0, f"step {idx}: unexpected chapterIndex {ch}")
            self.assertNotEqual(song, 0x09, f"step {idx}: CH-00 must never play SONG_DISTANT_ROADS (0x09)")
            if box & 0x0010:
                self.assertEqual(
                    box & 0x0110,
                    0x0110,
                    f"step {idx}: uncentered parchment scroll box config 0x{box:04X}",
                )

            if turn == 0 and song == 0x00 and box == 0x0000 and talk_ptr == 0:
                state = "pre_opening"
            elif turn == 0 and song == 0x29 and box == 0x0000 and slot_b == 0 and talk_ptr != 0:
                state = "funeral_eulogy"
                funeral_talk_ptrs.append(talk_ptr)
            elif turn == 0 and song == 0x25 and box == 0x0000 and slot_b == 0 and talk_ptr != 0:
                state = "ambush_dialogue"
                ambush_talk_ptrs.append(talk_ptr)
            elif turn == 0 and song == 0x25 and box == 0x0110 and slot_b == 0xFFFFFFFF:
                state = "objective_scroll_box"
            elif turn == 1 and song == 0x25 and box == 0x0110 and slot_b == 0xFFFFFFFF:
                state = "turn1_phase_change"
            elif turn == 1 and song == 0x12 and slot_b == 0xFFFFFFFF:
                state = "turn1_map_phase"
            else:
                self.fail(
                    f"step {idx}: unexpected CH-00 transition tuple "
                    f"(turn={turn}, song=0x{song:02X}, box=0x{box:04X}, slotB=0x{slot_b:08X}, talk=0x{talk_ptr:08X})"
                )

            if not phase_trace or phase_trace[-1] != state:
                phase_trace.append(state)

        if phase_trace and phase_trace[0] == "pre_opening":
            phase_trace = phase_trace[1:]
        observed_without_banner = [p for p in phase_trace if p != "turn1_phase_change"]
        self.assertEqual(
            observed_without_banner,
            ["funeral_eulogy", "ambush_dialogue", "objective_scroll_box", "turn1_map_phase"],
            f"unexpected CH-00 causal transition trace: {phase_trace}",
        )
        if "turn1_phase_change" in phase_trace:
            self.assertEqual(
                phase_trace,
                ["funeral_eulogy", "ambush_dialogue", "objective_scroll_box", "turn1_phase_change", "turn1_map_phase"],
            )
        # Prove talk cursor actively progressed during BOTH funeral_eulogy (SONG_SORROW)
        # and post-[BreakTalk] ambush_dialogue (SONG_TENSION)
        self.assertGreater(funeral_talk_ptrs[-1], funeral_talk_ptrs[0])
        self.assertGreater(ambush_talk_ptrs[0], funeral_talk_ptrs[-1])
        self.assertGreater(ambush_talk_ptrs[-1], ambush_talk_ptrs[0])


if __name__ == "__main__":
    unittest.main()
