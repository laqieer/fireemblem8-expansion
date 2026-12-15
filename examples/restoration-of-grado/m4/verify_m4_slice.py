#!/usr/bin/env python3
"""M4 crisis-arc verifier for Restoration of Grado (#332 / TC-GRADO-M4-001).

Verifies real M4 contracts (CH-09 / CH-10 / CH-11 / CH-12):
  1. Real map terrain & EVERY production UnitDefinition spawn coordinate parsed
     directly from ch09..ch12_events.c against TileConfiguration1.S.
  2. All 4 new M4 authored original 4-bit indexed PNG portrait packages (tRNS,
     PLTE == .pal, manifest.json ownership).
  3. Deterministic characters.json roster & project-authored descTextId >= 3414
     and zero inherited stock supportData on remapped M4 recruit (Elna).
  4. Strict-linked native C suite (TEST-CH09-MAIN, TEST-CH10-MAIN,
     TEST-CH11-MAIN, TEST-CH12-MAIN) against real ch00..ch12_events.c,
     native_flags.c, chapterdata.c, chapter_title.c, data_battlequotes.c,
     bmsave.c, and #327 state.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class M4VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M4 acceptance criterion fails."""


M4_PORTRAIT_SPECS: dict[str, tuple[int, str]] = {
    "elna": (63, "CHARACTER_MOULDER"),
    "agitator": (66, "CHARACTER_VALTER"),
    "weiss": (67, "CHARACTER_CAELLACH"),
    "newlyon": (72, "CHARACTER_RIEV"),
}

M4_MAP_SPECS: list[tuple[str, str, int, int, list[tuple[int, int]]]] = [
    ("CH09", "ch09_events.c", 16, 12, [(8, 2), (2, 3), (13, 3), (7, 8)]),
    ("CH10", "ch10_events.c", 17, 12, [(2, 1), (14, 1), (8, 5), (8, 9)]),
    ("CH11", "ch11_events.c", 20, 13, [(18, 6), (17, 5), (19, 7), (2, 1), (17, 11), (11, 6)]),
    ("CH12", "ch12_events.c", 18, 13, [(2, 2), (15, 2), (15, 10), (9, 2)]),
]


def _load_terrains(repo_root: Path) -> tuple[dict[str, int], bytes]:
    ter_src = (repo_root / "include/constants/terrains.h").read_text(encoding="utf-8")
    tmap = {m.group(1): int(m.group(2), 0) for m in re.finditer(r"\b(TERRAIN_[A-Z0-9_]+)\s*=\s*(0x[0-9a-fA-F]+|\d+)", ter_src)}
    tc1_src = (repo_root / "graphics/map/TileConfiguration1.S").read_text(encoding="utf-8")
    vals: list[int] = []
    for raw in tc1_src.splitlines():
        ln = raw.split("@", 1)[0].strip()
        if not ln.startswith(".byte"):
            continue
        for tok in ln[5:].split(","):
            tok = tok.strip()
            if tok:
                vals.append(tmap[tok] if tok in tmap else int(tok, 0))
    if len(vals) != 1024:
        raise M4VerificationError(f"TileConfiguration1.S yielded {len(vals)} entries")
    return tmap, bytes(vals)


def _decode_mar(mar_path: Path, json_path: Path, w: int, h: int) -> list[list[int]]:
    meta = json.loads(json_path.read_text(encoding="utf-8"))
    if meta.get("width") != w or meta.get("height") != h:
        raise M4VerificationError(f"{json_path.name}: expected {w}x{h}, got {meta.get('width')}x{meta.get('height')}")
    raw = mar_path.read_bytes()
    if len(raw) != w * h * 2:
        raise M4VerificationError(f"{mar_path.name}: byte size {len(raw)} != {w * h * 2}")
    return [[((struct.unpack_from("<H", raw, (y * w + x) * 2)[0] >> 3) >> 2) & 0x3FF for x in range(w)] for y in range(h)]


def _parse_unit_spawns(c_path: Path) -> list[tuple[int, int]]:
    src = c_path.read_text(encoding="utf-8")
    spawns: list[tuple[int, int]] = []
    for m in re.finditer(
        r"\.xPosition\s*=\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*\.yPosition\s*=\s*(0x[0-9a-fA-F]+|\d+)",
        src,
        re.S,
    ):
        spawns.append((int(m.group(1), 0), int(m.group(2), 0)))
    return spawns


def check_maps(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    tmap, tc1 = _load_terrains(repo_root)
    impassable = {
        tmap["TERRAIN_NONE"],
        tmap["TERRAIN_WALL_REGULAR"],
        tmap["TERRAIN_WALL_DAMAGED"],
        tmap["TERRAIN_CLIFF"],
        tmap["TERRAIN_SEA"],
        tmap["TERRAIN_LAKE"],
    }
    cp_git = subprocess.run(["git", "ls-files", "graphics/map/layout/grado/*.bin"], cwd=repo_root, capture_output=True, text=True, check=False)
    stray = [ln.strip() for ln in cp_git.stdout.splitlines() if ln.strip()]
    if stray:
        raise M4VerificationError(f"forbidden tracked .bin map artifact(s): {stray}")

    summary: dict[str, Any] = {}
    ldir = repo_root / "graphics/map/layout/grado"
    for slug, c_file, w, h, landmarks in M4_MAP_SPECS:
        grid = _decode_mar(ldir / f"{slug}.mar", ldir / f"{slug}.json", w, h)
        spawns = _parse_unit_spawns(repo_root / "examples/restoration-of-grado/src" / c_file)
        if not spawns:
            raise M4VerificationError(f"{c_file}: parsed zero UnitDefinition spawns")
        for x, y in list(spawns) + landmarks:
            if not (0 <= x < w and 0 <= y < h):
                raise M4VerificationError(f"{slug}: coordinate ({x},{y}) out of {w}x{h} bounds")
            if tc1[grid[y][x]] in impassable:
                raise M4VerificationError(f"{slug}: coordinate ({x},{y}) sits on impassable terrain 0x{tc1[grid[y][x]]:02X}")
        summary[slug] = {"width": w, "height": h, "spawns_verified": len(spawns), "landmarks_verified": len(landmarks)}
    return summary


def check_portraits(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    manifest = json.loads((repo_root / "examples/restoration-of-grado/assets/manifest.json").read_text(encoding="utf-8"))
    manifest_ids = {rec["id"] for rec in manifest.get("assets", [])}
    verified: dict[str, int] = {}
    for slug, (pid, _cid) in M4_PORTRAIT_SPECS.items():
        pdir = repo_root / "graphics/portraits/grado" / slug
        data = (pdir / f"{slug}.png").read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            raise M4VerificationError(f"{slug}.png: invalid PNG header")
        pos = 8
        chunks: dict[bytes, bytes] = {}
        while pos < len(data):
            length = struct.unpack_from(">I", data, pos)[0]
            chunks[data[pos + 4 : pos + 8]] = data[pos + 8 : pos + 8 + length]
            pos += 12 + length
        w, h, bd, ct = struct.unpack_from(">IIBB", chunks[b"IHDR"], 0)
        if (w, h, bd, ct) != (128, 112, 4, 3):
            raise M4VerificationError(f"{slug}.png: expected 128x112 4-bit indexed PNG")
        plte = chunks.get(b"PLTE", b"")
        trns = chunks.get(b"tRNS", b"")
        if len(plte) != 48 or not trns or trns[0] != 0:
            raise M4VerificationError(f"{slug}.png: invalid PLTE or missing tRNS index-0 transparency")
        pal_lines = [ln.strip() for ln in (pdir / f"{slug}.pal").read_text(encoding="ascii").splitlines() if ln.strip()]
        for i in range(16):
            if tuple(int(t) for t in pal_lines[3 + i].split()) != tuple(plte[i * 3 : i * 3 + 3]):
                raise M4VerificationError(f"{slug}: PLTE[{i}] != .pal")
        if f"GRADO_{slug.upper()}_PORTRAIT" not in manifest_ids:
            raise M4VerificationError(f"manifest.json missing GRADO_{slug.upper()}_PORTRAIT")
        verified[slug] = pid
    return {"m4_portraits_verified": verified, "manifest_asset_count": len(manifest_ids)}


def check_roster(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    spec = importlib.util.spec_from_file_location("build_grado_characters", repo_root / "examples/restoration-of-grado/data/build_grado_characters.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    expected = mod.build_characters_document(repo_root)
    committed = json.loads((repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))
    if committed != expected:
        raise M4VerificationError("characters.json drifted from build_grado_characters.py")
    by_id = {r["character"]: r for r in committed["characters"] if "character" in r}
    by_cid = {r["characterId"]: r for r in committed["characters"] if "characterId" in r}
    for slug, (pid, cid) in M4_PORTRAIT_SPECS.items():
        if by_id[cid]["portrait"] != pid:
            raise M4VerificationError(f"{cid} ({slug}): portrait {by_id[cid]['portrait']} != {pid}")
        if int(by_id[cid].get("descTextId", 0)) < 3414:
            raise M4VerificationError(f"{cid}: retained stock descTextId")
    if by_id["CHARACTER_MOULDER"].get("supportData") is not None:
        raise M4VerificationError("CHARACTER_MOULDER (Elna): retained stock supportData")
    m4_npc_names: dict[str, int] = {}
    for npc_cid, label in ((0x98, "CH09_DOCTOR"), (0x9A, "CH10_WITNESS"), (0x9C, "CH11_WAGON")):
        row = by_cid.get(npc_cid)
        if row is None:
            raise M4VerificationError(f"missing M4 friendly NPC characterId 0x{npc_cid:02X} ({label})")
        ntid = int(row.get("nameTextId", 0))
        if ntid == 615 or ntid < 3414:
            raise M4VerificationError(
                f"0x{npc_cid:02X} ({label}): inherited stock nameTextId {ntid} (must be != 615 and >= 3414)"
            )
        if int(row.get("descTextId", 0)) < 3414:
            raise M4VerificationError(f"0x{npc_cid:02X} ({label}): retained stock descTextId")
        m4_npc_names[label] = ntid
    return {
        "character_count": len(committed["characters"]),
        "m4_desc_and_portraits_verified": len(M4_PORTRAIT_SPECS),
        "m4_friendly_npc_names_verified": m4_npc_names,
    }


def check_native(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M4VerificationError("host C compiler not found")
    with tempfile.TemporaryDirectory(prefix="grado-m4-native-") as td_str:
        td = Path(td_str)
        gen_inc = td / "gen_text/include"
        (gen_inc / "constants").mkdir(parents=True, exist_ok=True)
        cp_txt = subprocess.run(
            [sys.executable, str(repo_root / "scripts/texttools/textprocess.py"),
             str(repo_root / "examples/restoration-of-grado/text/release_texts.txt"),
             str(repo_root / "examples/restoration-of-grado/text/textdefs.txt"),
             str(td / "gen_text/msg_data.c"), str(gen_inc / "constants/msg.h"),
             "utf8", "--grammar", "native"],
            cwd=repo_root, capture_output=True, text=True, check=False,
        )
        if cp_txt.returncode != 0:
            raise M4VerificationError(f"textprocess failed: {cp_txt.stderr}")
        fb = td / "fb"
        (fb / "src/data").mkdir(parents=True, exist_ok=True)
        (fb / "src/data/chapter_settings.h").write_text("struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {};\n", encoding="ascii")
        bw = td / "bmsave_host.c"
        bw.write_text('#include "global.h"\n#include "bmunit.h"\n#undef UNIT_CHAR_ID\n#define UNIT_CHAR_ID(aUnit) (((aUnit) != NULL && (aUnit)->pCharacterData != NULL) ? (aUnit)->pCharacterData->number : 0)\n#include "src/bmsave.c"\n', encoding="ascii")
        common = [
            cc, "-std=gnu11", "-fgnu89-inline", "-Wall", "-Wextra", "-Werror=implicit-function-declaration",
            "-Wno-unused-parameter", "-Wno-unused-variable", "-Wno-unused-function", "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast", "-Wno-address-of-packed-member", "-Wno-sign-compare",
            "-Wno-missing-field-initializers", "-Wno-type-limits", "-Wno-override-init",
            "-no-pie", "-funsigned-char", "-ffunction-sections", "-fdata-sections",
            "-DMODERN=1", "-DNONMATCHING=1", "-DBUGFIX=1", "-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=0",
            "-DFE8_EXPANSION_SAVE_COMPAT_EPOCH=256",
            "-I", str(gen_inc), "-include", str(gen_inc / "constants/msg.h"),
            "-I", str(repo_root / "include"), "-I", str(repo_root), "-I", str(fb),
        ]
        sources = [
            repo_root / "examples/restoration-of-grado/m4/test_m4_medical_truth_ration.c",
            repo_root / "examples/restoration-of-grado/src/ch00_events.c",
            repo_root / "examples/restoration-of-grado/src/ch01_events.c",
            repo_root / "examples/restoration-of-grado/src/ch02_events.c",
            repo_root / "examples/restoration-of-grado/src/ch03_events.c",
            repo_root / "examples/restoration-of-grado/src/ch04_events.c",
            repo_root / "examples/restoration-of-grado/src/ch05_events.c",
            repo_root / "examples/restoration-of-grado/src/ch05x_events.c",
            repo_root / "examples/restoration-of-grado/src/ch06_events.c",
            repo_root / "examples/restoration-of-grado/src/ch07_events.c",
            repo_root / "examples/restoration-of-grado/src/ch08_events.c",
            repo_root / "examples/restoration-of-grado/src/ch09_events.c",
            repo_root / "examples/restoration-of-grado/src/ch10_events.c",
            repo_root / "examples/restoration-of-grado/src/ch11_events.c",
            repo_root / "examples/restoration-of-grado/src/ch12_events.c",
            repo_root / "examples/restoration-of-grado/src/state.c",
            repo_root / "examples/restoration-of-grado/src/values.c",
            repo_root / "examples/restoration-of-grado/src/campaign_state.c",
            repo_root / "examples/restoration-of-grado/src/lifecycle.c",
            repo_root / "examples/restoration-of-grado/src/native_save_load.c",
            bw,
            repo_root / "src/bmsave-lib.c",
            repo_root / "examples/restoration-of-grado/src/native_flags.c",
            repo_root / "examples/restoration-of-grado/src/grado_chest_dispatch.c",
            repo_root / "examples/restoration-of-grado/providers/bmdifficulty.c",
            repo_root / "examples/restoration-of-grado/providers/bmmenu.c",
            repo_root / "examples/restoration-of-grado/providers/chapterdata.c",
            repo_root / "examples/restoration-of-grado/providers/chapter_title.c",
            repo_root / "examples/restoration-of-grado/providers/data_battlequotes.c",
            repo_root / "examples/restoration-of-grado/providers/data_event_trigger.c",
        ]
        objs: list[str] = []
        for idx, src in enumerate(sources):
            obj = td / f"o{idx}.o"
            cp_c = subprocess.run(common + ["-c", str(src), "-o", str(obj)], cwd=repo_root, capture_output=True, text=True, check=False)
            if cp_c.returncode != 0:
                raise M4VerificationError(f"M4 host compile failed for {src.name}:\n{cp_c.stderr}")
            objs.append(str(obj))
        bin_path = td / "test_m4_medical_truth_ration"
        cp_l = subprocess.run(
            common + objs + [
                "-Wl,--gc-sections",
                "-Wl,--wrap=GetAvailableTileEventCommand",
                "-Wl,--wrap=SramOffsetToAddr",
                "-Wl,--wrap=SramAddrToOffset",
                "-o", str(bin_path),
            ],
            cwd=repo_root, capture_output=True, text=True, check=False,
        )
        if cp_l.returncode != 0:
            raise M4VerificationError(f"M4 host link failed:\n{cp_l.stderr}")
        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M4VerificationError(f"M4 native C suite failed (exit {cp_r.returncode}): {cp_r.stderr or cp_r.stdout}")
        return json.loads(cp_r.stdout.strip())


def _set_perm_flag(buf: bytearray, offset: int, flag: int) -> None:
    bit = flag - 101
    buf[offset + (bit // 8)] |= 1 << (bit % 8)


def _pack_game_save_unit(
    pid: int,
    jid: int,
    level: int,
    max_hp: int,
    items: tuple[int, ...],
) -> bytes:
    """Pack a 0x24-byte struct GameSavePackedUnit matching src/bmsave.c."""
    bits = 0
    pos = 0

    def _put(val: int, width: int) -> None:
        nonlocal bits, pos
        bits |= (val & ((1 << width) - 1)) << pos
        pos += width

    _put(jid, 7)
    _put(level, 5)
    _put(0, 7)     # exp
    _put(0x3F, 6)  # xPos (-1)
    _put(0x3F, 6)  # yPos (-1)
    _put(0, 13)    # state flags (deployed, alive)
    _put(max_hp, 6)
    _put(12, 5)    # pow
    _put(10, 5)    # skl
    _put(10, 5)    # spd
    _put(9, 5)     # def
    _put(8, 5)     # res
    _put(8, 5)     # lck
    _put(0, 5)     # con_bonus
    _put(0, 5)     # mov_bonus
    for i in range(5):
        _put(items[i] if i < len(items) else 0, 14)
    out = bytearray(0x24)
    out[0:20] = bits.to_bytes(20, "little")
    out[20] = pid
    out[21:29] = bytes([0x47] * 8)
    return bytes(out)


def _build_m4_chapter_sram(
    base_bytes: bytes,
    sram_fixture_mod: Any,
    chapter_idx: int,
    *,
    gold: int = 2000,
    extra_perm_flags: tuple[int, ...] = (),
) -> bytes:
    """Build a valid WriteGameSave-format slot-0 SRAM image on top of a ROM-stamped epoch-256 base."""
    img = bytearray(base_bytes)
    for slot in (3, 4):  # invalidate SAVE_ID_SUSPEND & SAVE_ID_SUSPEND_ALT
        info_off = 0x64 + slot * 0x10
        img[info_off : info_off + 0x10] = b"\x00" * 0x10
        img[info_off + 6] = 0xFF
    img[0x62] = 0
    img[0x63] = 0
    img[0x60:0x62] = b"\x00\x00"
    img[0x60:0x62] = sram_fixture_mod.sft.checksum16(bytes(img[:0x50])).to_bytes(2, "little")

    game = bytearray(0x0DC8)
    struct.pack_into("<I", game, 0x08, gold)
    game[0x0C] = 0
    game[0x0E] = chapter_idx
    game[0x14] = 0x00
    game[0x18] = 1
    game[0x1B] = 2      # CHAPTER_MODE_EIRIKA
    game[0x20:0x2B] = b"GRADO\x00\x00\x00\x00\x00\x00"
    game[0x4A] = 2 << 1 # save_menu_type = 2 (direct chapter StartBattleMap)

    core_roster = (
        (0x12, 0x3D, 12, 30, ((30 << 8) | 0x16, (3 << 8) | 0x6C)),  # Amelia
        (0x0D, 0x4A, 10, 26, ((20 << 8) | 0x4C, (15 << 8) | 0x4D)), # Natasha
        (0x1D, 0x35, 12, 42, ((30 << 8) | 0x16,)),                  # Duessel
        (0x1F, 0x2B, 11, 28, ((45 << 8) | 0x45,)),                  # Knoll
        (0x0E, 0x1F, 12, 36, ((30 << 8) | 0x16,)),                  # Cormag
    )
    for i, (pid, jid, lvl, hp, its) in enumerate(core_roster):
        off = 0x4C + i * 0x24
        game[off : off + 0x24] = _pack_game_save_unit(pid, jid, lvl, hp, its)

    # Consistent #327 prior-chapter history (GUIDE_TRUTH=181 + CH00..CH08 producers/choices, RENAIS=FULL).
    base_perm_flags = (
        181,
        201, 202, 203, 140,
        204, 205, 206, 208, 142,
        209, 192,
        210, 146,
    )
    for fl in base_perm_flags + extra_perm_flags:
        _set_perm_flag(game, 0x0D6C, fl)

    img[0x3FC4 : 0x3FC4 + 0x0DC8] = game
    sram_fixture_mod._write_debug_save_block_info(img, 0, kind=0, offset=0x3FC4, size=0x0DC8)
    return bytes(img)


def _decode_unit_pids(
    probes: dict[str, int],
    array_sym: str,
    count: int,
    char_data_addr: int,
) -> list[int]:
    pids: list[int] = []
    for i in range(count):
        key = f"{array_sym.lower()}+0x{i * 0x48:x}"
        ptr = probes.get(key, 0)
        if ptr >= char_data_addr and (ptr - char_data_addr) % 0x34 == 0:
            pid = ((ptr - char_data_addr) // 0x34) + 1
            if 1 <= pid <= 0xFF:
                pids.append(pid)
    return pids


def _verify_grado_title_vram(probes: dict[str, int], label: str) -> None:
    if probes["0x06005000"] != 0:
        raise M4VerificationError(f"{label}: chapter title VRAM column 0 not blank")
    words = [probes[f"0x{addr:08x}"] for addr in (0x060050D0, 0x06005110, 0x06005150, 0x06005190)]
    if not any(w != 0 for w in words):
        raise M4VerificationError(f"{label}: chapter title VRAM glyphs all zero")
    # GradoChapterTitle_RemapRow exclusively emits 4bpp palette indices in {0, 1, 3, 6}.
    allowed_nibbles = {0, 1, 3, 6}
    for w in words:
        for shift in range(0, 32, 4):
            nib = (w >> shift) & 0xF
            if nib not in allowed_nibbles:
                raise M4VerificationError(
                    f"{label}: chapter title VRAM contained non-Grado nibble {nib} in 0x{w:08X} "
                    f"(indicates stock skirmish/fallback title leak)"
                )


def check_m4_emulator(
    rom_path: Path,
    elf_path: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Run live ARM7TDMI libmGBA M4 qualification scenarios:
      1. Clean blank-SRAM CH-00 -> CH-01 live boot & progression (stamps epoch-256 SRAM base).
      2. Real target-ROM entry into CH-09 (16x12), CH-10 (17x12), CH-11 (20x13), and CH-12 (18x13):
         localized Grado title VRAM, Prep entry, Turn-1 Player Phase, loaded Blue/Green/Red
         rosters, and ROM gCharacterData localized nameTextId (!= 615, >= 3414) on 0x98/0x9A/0x9C.
      3. Real target-ROM CH-11 Prep Save -> Cold-Boot Reload -> Post-Prep Start Battle proving
         +1,000G Renais subsidy is paid strictly AFTER Prep and EXACTLY ONCE (no double-pay),
         followed by Cold-Boot Suspend Resume verifying full chapter/gold/flag/unit recovery.
    """
    playtest_dir = repo_root / "tools/gba-playtest"
    playtest_tests_dir = playtest_dir / "tests"
    for extra in (playtest_dir, playtest_tests_dir):
        if str(extra) not in sys.path:
            sys.path.insert(0, str(extra))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]
    import sram_fixture  # type: ignore[import-not-found]

    if not rom_path.is_file() or not elf_path.is_file():
        raise M4VerificationError(f"missing ROM or ELF: {rom_path} / {elf_path}")

    resolver = probe_bindings.ElfSymbolResolver(elf_path)
    required_syms = [
        "gChapterDataTable",
        "gCharacterData",
        "gDefeatTalkList",
        "gBattleTalkList",
        "gGradoCh09Events",
        "gGradoCh10Events",
        "gGradoCh11Events",
        "gGradoCh12Events",
        "GetBattleMapKind",
        "GetChapterTitleWM",
        "GradoCh09_InitOpeningState",
        "GradoCh09_VisitReliefStation",
        "GradoCh09_ResetDepotFlagIfUnretaken",
        "GradoCh10_ApplyTruthChoice",
        "GradoCh11_PayPostPrepSubsidy",
        "GradoCh11_CheckGrainDelivered",
        "GradoCh11_CheckConvoyLoss",
        "GradoCh12_SummonPhantomWave",
        "VendorCommandUsability",
    ]
    resolved_syms: dict[str, str] = {}
    for sym in required_syms:
        addr, _size = resolver(sym)
        if addr == 0:
            raise M4VerificationError(f"required M4 ELF symbol missing or zero: {sym}")
        resolved_syms[sym] = f"0x{addr:08X}"
    char_data_addr, _ = resolver("gCharacterData")

    def _run_scen(
        td: Path,
        name: str,
        frames: list[dict[str, Any]],
        checkpoints: list[dict[str, Any]],
        *,
        sram_in: Path,
        sram_out: Path | None = None,
    ) -> dict[str, dict[str, int]]:
        sp = td / f"{name}.json"
        sp.write_text(
            json.dumps({"schema_version": 1, "name": name, "frames": frames, "checkpoints": checkpoints}),
            encoding="utf-8",
        )
        scen = gba_playtest.load_scenario(sp, symbol_resolver=resolver)
        cap = gba_playtest.capture(rom_path, scen, sram_image=sram_in, sram_output=sram_out)
        return {
            c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
            for c in cap["checkpoints"]
        }

    with tempfile.TemporaryDirectory(prefix="grado-m4-emu-") as td_str:
        td = Path(td_str)
        blank_sram = td / "blank.sav"
        blank_sram.write_bytes(b"\xFF" * 0x8000)
        base_sram = td / "base_ch01.sav"

        # 1. Clean blank-SRAM boot -> CH-00 -> CH-01 progression (stamps real epoch-256 SRAM + EN locale).
        m1_ch00_clear = repo_root / "examples/restoration-of-grado/m1/scenarios/grado-m1-ch00-clear-to-ch02-prep.json"
        if not m1_ch00_clear.is_file():
            raise M4VerificationError(f"missing CH-00 clear input template: {m1_ch00_clear}")
        raw_scen = json.loads(m1_ch00_clear.read_text(encoding="utf-8"))
        intro_cp = next(c for c in raw_scen["checkpoints"] if "intro" in c["name"])
        final_cp = raw_scen["checkpoints"][-1]
        m4_scen_doc = dict(raw_scen)
        m4_scen_doc["name"] = "grado-m4-live-boot-progression"
        m4_scen_doc["checkpoints"] = [
            {
                "name": "ch01_intro_grado_title",
                "frame": intro_cp["frame"],
                "framebuffer": True,
                "probes": [
                    {"address": "gPlaySt+0x0E", "size": 1},
                    {"address": "0x0300525C", "size": 4},
                    {"address": "0x06005000", "size": 4},
                    {"address": "0x06005110", "size": 4},
                    {"address": "0x06005190", "size": 4},
                ],
            },
            {
                "name": "ch01_active_and_m4_rom_tables",
                "frame": final_cp["frame"],
                "framebuffer": True,
                "probes": [
                    {"address": "gPlaySt+0x0E", "size": 1},
                    {"address": "gBmMapSize", "size": 4},
                    {"address": "gUnitArrayBlue+0x08", "size": 1},
                    {"address": "gGradoCh09Events", "size": 4},
                    {"address": "gGradoCh10Events", "size": 4},
                    {"address": "gGradoCh11Events", "size": 4},
                    {"address": "gGradoCh12Events", "size": 4},
                    {"address": f"0x{char_data_addr + (0x98 - 1) * 0x34:08X}", "size": 2},
                    {"address": f"0x{char_data_addr + (0x9A - 1) * 0x34:08X}", "size": 2},
                    {"address": f"0x{char_data_addr + (0x9C - 1) * 0x34:08X}", "size": 2},
                ],
            },
        ]
        scen_path = td / "m4_live.json"
        scen_path.write_text(json.dumps(m4_scen_doc), encoding="utf-8")
        scen = gba_playtest.load_scenario(scen_path, symbol_resolver=resolver)
        cap = gba_playtest.capture(rom_path, scen, sram_image=blank_sram, sram_output=base_sram)
        by_cp = {
            c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
            for c in cap["checkpoints"]
        }
        intro = by_cp["ch01_intro_grado_title"]
        active = by_cp["ch01_active_and_m4_rom_tables"]
        ch_idx = active["gplayst+0x0e"]
        map_sz = active["gbmmapsize"]
        map_w, map_h = map_sz & 0xFFFF, (map_sz >> 16) & 0xFFFF
        if intro["gplayst+0x0e"] != 1 or ch_idx != 1:
            raise M4VerificationError(f"live boot progression landed on chapter intro={intro['gplayst+0x0e']} active={ch_idx}")
        if intro["0x06005000"] != 0 or intro["0x06005110"] == 0 or intro["0x06005190"] == 0:
            raise M4VerificationError("CH-01 localized title VRAM check failed on M4 primary ROM")
        if (map_w, map_h) != (17, 12):
            raise M4VerificationError(f"CH-01 live map size {(map_w, map_h)} != (17, 12)")
        for ev_key in ("ggradoch09events", "ggradoch10events", "ggradoch11events", "ggradoch12events"):
            ptr = active[ev_key]
            if not (0x08000000 <= ptr < 0x0A000000):
                raise M4VerificationError(f"{ev_key} ROM event pointer invalid: 0x{ptr:08X}")
        live_npc_name_ids: dict[str, int] = {}
        for npc_cid, npc_lbl in ((0x98, "CH09_DOCTOR"), (0x9A, "CH10_WITNESS"), (0x9C, "CH11_WAGON")):
            addr_key = f"0x{char_data_addr + (npc_cid - 1) * 0x34:08x}"
            ntid = active[addr_key]
            if ntid == 615 or ntid < 3414:
                raise M4VerificationError(f"live ROM gCharacterData[0x{npc_cid:02X}] nameTextId={ntid} invalid")
            live_npc_name_ids[npc_lbl] = ntid

        base_bytes = base_sram.read_bytes()
        boot_to_prep_frames = [
            {"start": 90, "end": 95, "keys": ["A"]},
            {"start": 155, "end": 160, "keys": ["START"]},
            {"start": 220, "end": 225, "keys": ["A"]},
            {"start": 285, "end": 290, "keys": ["START"]},
            {"start": 700, "end": 705, "keys": ["A"]},
            {"start": 950, "end": 955, "keys": ["START"]},
            {"start": 1160, "end": 1165, "keys": ["A"]},
            {"start": 1260, "end": 1265, "keys": ["A"]},
            {"start": 1650, "end": 1655, "keys": ["START"]},
            {"start": 1750, "end": 1755, "keys": ["START"]},
            {"start": 1850, "end": 1855, "keys": ["START"]},
        ]
        prep_to_turn1_frames = boot_to_prep_frames + [
            {"start": 2250, "end": 2255, "keys": ["START"]},
            {"start": 2400, "end": 2405, "keys": ["A"]},
        ]

        def _roster_probes(blue_n: int, green_n: int, red_n: int) -> list[dict[str, Any]]:
            out: list[dict[str, Any]] = [
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "gPlaySt+0x08", "size": 4},
                {"address": "gPlaySt+0x10", "size": 2},
                {"address": "gPlaySt+0x14", "size": 1},
                {"address": "gBmMapSize", "size": 4},
                {"address": "0x03005270", "size": 4},
            ]
            for i in range(blue_n):
                out.append({"address": f"gUnitArrayBlue+0x{i * 0x48:X}", "size": 4})
            for i in range(green_n):
                out.append({"address": f"gUnitArrayGreen+0x{i * 0x48:X}", "size": 4})
                out.append({"address": f"gUnitArrayGreen+0x{i * 0x48 + 0x12:X}", "size": 2})
            for i in range(red_n):
                out.append({"address": f"gUnitArrayRed+0x{i * 0x48:X}", "size": 4})
            return out

        title_probes = [
            {"address": "gPlaySt+0x0E", "size": 1},
            {"address": "gBmMapSize", "size": 4},
            {"address": "0x06005000", "size": 4},
            {"address": "0x060050D0", "size": 4},
            {"address": "0x06005110", "size": 4},
            {"address": "0x06005150", "size": 4},
            {"address": "0x06005190", "size": 4},
        ]

        m4_chapters_report: dict[str, Any] = {}

        # 2. Live ARM7TDMI entry into CH-09 (16x12), CH-10 (17x12), and CH-12 (18x13).
        direct_specs = (
            ("CH09", 10, (16, 12), (), (0x12, 0x0D), (0x05, 0x13, 0x98, 0x98), (0x99, 0x99, 0x99, 0x43)),
            ("CH10", 11, (17, 12), (211, 195), (0x12, 0x1F), (0x9A, 0x9A, 0x9A), (0x9B, 0x9B, 0x53)),
            ("CH12", 13, (18, 13), (211, 195, 212, 148, 213, 153), (0x12, 0x1F, 0x17, 0x18), (), (0x9E, 0x9E, 0x57)),
        )
        for label, exp_ch, exp_size, extra_fl, exp_blue, exp_green, exp_red in direct_specs:
            ch_sav = td / f"{label}.sav"
            ch_sav.write_bytes(
                _build_m4_chapter_sram(base_bytes, sram_fixture, exp_ch, gold=2000, extra_perm_flags=extra_fl)
            )
            cps = _run_scen(
                td,
                f"grado-m4-{label.lower()}",
                prep_to_turn1_frames,
                [
                    {"name": "title", "frame": 1520, "framebuffer": False, "probes": title_probes},
                    {"name": "prep", "frame": 2150, "framebuffer": False, "probes": _roster_probes(8, 5, 5)},
                    {"name": "turn1", "frame": 2900, "framebuffer": False, "probes": _roster_probes(8, 5, 5)},
                ],
                sram_in=ch_sav,
            )
            t_cp, p_cp, t1_cp = cps["title"], cps["prep"], cps["turn1"]
            _verify_grado_title_vram(t_cp, label)
            t1_sz = (t1_cp["gbmmapsize"] & 0xFFFF, (t1_cp["gbmmapsize"] >> 16) & 0xFFFF)
            if t_cp["gplayst+0x0e"] != exp_ch or p_cp["gplayst+0x0e"] != exp_ch or t1_cp["gplayst+0x0e"] != exp_ch:
                raise M4VerificationError(f"{label}: chapterIndex drifted ({t_cp['gplayst+0x0e']}, {p_cp['gplayst+0x0e']}, {t1_cp['gplayst+0x0e']})")
            if t1_sz != exp_size:
                raise M4VerificationError(f"{label}: live map size {t1_sz} != {exp_size}")
            if (p_cp["gplayst+0x14"] & 0x10) != 0x10:
                raise M4VerificationError(f"{label}: did not enter EventScr_CommonPrep (st=0x{p_cp['gplayst+0x14']:02X})")
            if t1_cp["gplayst+0x10"] != 1 or (t1_cp["gplayst+0x14"] & 0x10) != 0:
                raise M4VerificationError(f"{label}: did not reach Turn 1 Player Phase (turn={t1_cp['gplayst+0x10']} st=0x{t1_cp['gplayst+0x14']:02X})")
            blue_pids = _decode_unit_pids(t1_cp, "gUnitArrayBlue", 8, char_data_addr)
            green_pids = _decode_unit_pids(t1_cp, "gUnitArrayGreen", 5, char_data_addr)
            red_pids = _decode_unit_pids(t1_cp, "gUnitArrayRed", 5, char_data_addr)
            for req_pid in exp_blue:
                if req_pid not in blue_pids:
                    raise M4VerificationError(f"{label}: missing expected Blue PID 0x{req_pid:02X} in {blue_pids}")
            if sorted(green_pids) != sorted(exp_green):
                raise M4VerificationError(f"{label}: live Green roster {green_pids} != {list(exp_green)}")
            if sorted(red_pids) != sorted(exp_red):
                raise M4VerificationError(f"{label}: live Red roster {red_pids} != {list(exp_red)}")
            if label == "CH12" and (t1_cp["0x03005270"] & 0x40) == 0:
                raise M4VerificationError("CH12: GRADO_FLAG_CH12_EWAN not set on Saleh/Ewan join")
            m4_chapters_report[label] = {
                "chapter_index": exp_ch,
                "map_size": list(t1_sz),
                "turn": t1_cp["gplayst+0x10"],
                "blue_pids": [f"0x{x:02X}" for x in blue_pids],
                "green_pids": [f"0x{x:02X}" for x in green_pids],
                "red_pids": [f"0x{x:02X}" for x in red_pids],
            }

        # 3. Live ARM7TDMI CH-11 (20x13): Prep Save -> Cold-Boot Reload (no +1,000G double-pay!)
        #    -> Post-Prep Start Battle (+1,000G paid ONCE!) -> Cold-Boot Suspend Resume recovery!
        ch11_seed = td / "ch11_seed.sav"
        ch11_seed.write_bytes(
            _build_m4_chapter_sram(
                base_bytes, sram_fixture, 12, gold=2000, extra_perm_flags=(211, 195, 212, 148)
            )
        )
        ch11_prep_saved = td / "ch11_prep_saved.sav"
        ch11_prep_save_frames = boot_to_prep_frames + [
            {"start": 2200, "end": 2205, "keys": ["UP"]},
            {"start": 2240, "end": 2245, "keys": ["A"]},
            {"start": 2400, "end": 2405, "keys": ["A"]},
            {"start": 2480, "end": 2485, "keys": ["LEFT"]},
            {"start": 2520, "end": 2525, "keys": ["A"]},
        ]
        cps_11a = _run_scen(
            td,
            "grado-m4-ch11-prep-save",
            ch11_prep_save_frames,
            [
                {"name": "title", "frame": 1520, "framebuffer": False, "probes": title_probes},
                {"name": "prep_before_save", "frame": 2150, "framebuffer": False, "probes": _roster_probes(8, 3, 4)},
                {"name": "prep_after_save", "frame": 2750, "framebuffer": False, "probes": _roster_probes(8, 3, 4)},
            ],
            sram_in=ch11_seed,
            sram_out=ch11_prep_saved,
        )
        _verify_grado_title_vram(cps_11a["title"], "CH11")
        if cps_11a["prep_before_save"]["gplayst+0x08"] != 2000 or cps_11a["prep_after_save"]["gplayst+0x08"] != 2000:
            raise M4VerificationError("CH11: Renais subsidy leaked BEFORE EventScr_CommonPrep returned")
        if (cps_11a["prep_before_save"]["0x03005270"] & 0x00020000) != 0:
            raise M4VerificationError("CH11: EVFLAG_TMP(18) unexpectedly set before Prep exit")
        if ch11_prep_saved.read_bytes() == ch11_seed.read_bytes():
            raise M4VerificationError("CH11: Prep Save did not update SRAM")

        ch11_turn1_sus = td / "ch11_turn1_suspend.sav"
        cps_11b = _run_scen(
            td,
            "grado-m4-ch11-reload-battle",
            prep_to_turn1_frames,
            [
                {"name": "reloaded_prep", "frame": 2150, "framebuffer": False, "probes": _roster_probes(8, 3, 4)},
                {"name": "turn1", "frame": 2900, "framebuffer": False, "probes": _roster_probes(8, 3, 4)},
            ],
            sram_in=ch11_prep_saved,
            sram_out=ch11_turn1_sus,
        )
        rp11, t1_11 = cps_11b["reloaded_prep"], cps_11b["turn1"]
        if rp11["gplayst+0x0e"] != 12 or rp11["gplayst+0x08"] != 2000 or (rp11["gplayst+0x14"] & 0x10) != 0x10:
            raise M4VerificationError(f"CH11: Prep reload state invalid (gold={rp11['gplayst+0x08']}, st=0x{rp11['gplayst+0x14']:02X})")
        t1_11_sz = (t1_11["gbmmapsize"] & 0xFFFF, (t1_11["gbmmapsize"] >> 16) & 0xFFFF)
        if t1_11["gplayst+0x0e"] != 12 or t1_11_sz != (20, 13) or t1_11["gplayst+0x10"] != 1:
            raise M4VerificationError(f"CH11: Turn 1 battle entry invalid (ch={t1_11['gplayst+0x0e']}, size={t1_11_sz})")
        if t1_11["gplayst+0x08"] != 3000 or (t1_11["0x03005270"] & 0x01020000) != 0x01020000:
            raise M4VerificationError(
                f"CH11: post-Prep subsidy failed (gold={t1_11['gplayst+0x08']} != 3000, chflg=0x{t1_11['0x03005270']:08X})"
            )
        ch11_green = _decode_unit_pids(t1_11, "gUnitArrayGreen", 3, char_data_addr)
        ch11_red = _decode_unit_pids(t1_11, "gUnitArrayRed", 4, char_data_addr)
        if sorted(ch11_green) != [0x9C, 0x9C] or sorted(ch11_red) != [0x5A, 0x9D, 0x9D]:
            raise M4VerificationError(f"CH11: live Green/Red roster mismatch (green={ch11_green}, red={ch11_red})")
        wagon0_hp = t1_11["gunitarraygreen+0x12"]
        if (wagon0_hp & 0xFF, (wagon0_hp >> 8) & 0xFF) != (25, 25):
            raise M4VerificationError(f"CH11: MEDNET=STRONG wagon HP 0x{wagon0_hp:04X} != (25, 25)")

        # Cold-Boot Suspend Resume from the live Turn-1 CH-11 Suspend save!
        resume_frames = [
            {"start": 90, "end": 95, "keys": ["A"]},
            {"start": 155, "end": 160, "keys": ["START"]},
            {"start": 220, "end": 225, "keys": ["A"]},
            {"start": 285, "end": 290, "keys": ["START"]},
            {"start": 700, "end": 705, "keys": ["A"]},
            {"start": 950, "end": 955, "keys": ["START"]},
            {"start": 1100, "end": 1105, "keys": ["A"]},
            {"start": 1220, "end": 1225, "keys": ["A"]},
        ]
        cps_11r = _run_scen(
            td,
            "grado-m4-ch11-suspend-resume",
            resume_frames,
            [{"name": "resumed", "frame": 1650, "framebuffer": False, "probes": _roster_probes(8, 3, 4)}],
            sram_in=ch11_turn1_sus,
        )
        res11 = cps_11r["resumed"]
        res11_sz = (res11["gbmmapsize"] & 0xFFFF, (res11["gbmmapsize"] >> 16) & 0xFFFF)
        if (
            res11["gplayst+0x0e"] != 12
            or res11_sz != (20, 13)
            or res11["gplayst+0x08"] != 3000
            or res11["gplayst+0x10"] != 1
            or (res11["0x03005270"] & 0x01020000) != 0x01020000
            or res11["gunitarraygreen+0x12"] != 0x1919
        ):
            raise M4VerificationError(f"CH11: Suspend/Resume recovery mismatch: {res11}")
        m4_chapters_report["CH11"] = {
            "chapter_index": 12,
            "map_size": list(t1_11_sz),
            "prep_save_reload_gold": rp11["gplayst+0x08"],
            "post_prep_turn1_gold": t1_11["gplayst+0x08"],
            "suspend_resumed_gold": res11["gplayst+0x08"],
            "mednet_strong_wagon_hp": [25, 25],
            "green_pids": [f"0x{x:02X}" for x in ch11_green],
            "red_pids": [f"0x{x:02X}" for x in ch11_red],
        }

        return {
            "status": "ok",
            "live_chapter_index": ch_idx,
            "live_map_size": [map_w, map_h],
            "ch00_clear_word": f"0x{intro['0x0300525c']:08X}",
            "m4_elf_symbols_verified": len(resolved_syms),
            "live_m4_npc_name_text_ids": live_npc_name_ids,
            "m4_live_chapters": m4_chapters_report,
            "m4_event_group_rom_ptrs": {
                k: f"0x{active[k]:08X}"
                for k in ("ggradoch09events", "ggradoch10events", "ggradoch11events", "ggradoch12events")
            },
        }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M4 (#332) crisis-arc verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for c in ("check-maps", "check-portraits", "check-roster", "check-native", "check-all"):
        sub.add_parser(c)
    p_emu = sub.add_parser("check-m4-emulator")
    p_emu.add_argument("--rom", type=Path, required=True)
    p_emu.add_argument("--elf", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-maps": res = check_maps()
        elif args.cmd == "check-portraits": res = check_portraits()
        elif args.cmd == "check-roster": res = check_roster()
        elif args.cmd == "check-native": res = check_native()
        elif args.cmd == "check-m4-emulator": res = check_m4_emulator(args.rom, args.elf)
        else:
            res = {"maps": check_maps(), "portraits": check_portraits(), "roster": check_roster(), "native": check_native()}
    except M4VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
