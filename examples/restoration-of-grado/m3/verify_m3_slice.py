#!/usr/bin/env python3
"""M3 mid-campaign verifier for Restoration of Grado (#331 / TC-GRADO-M3-001).

Verifies real M3 contracts (CH-05 / CH-05X / CH-06 / CH-07 / CH-08):
  1. Real map terrain & EVERY production UnitDefinition spawn coordinate parsed
     directly from ch05..ch08_events.c against TileConfiguration1.S.
  2. All 9 new M3 authored original 4-bit indexed PNG portrait packages (tRNS,
     PLTE == .pal, manifest.json ownership).
  3. Deterministic characters.json roster & project-authored descTextId >= 3414
     and zero inherited stock supportData across all 256 character rows.
  4. Strict-linked native C suite (TEST-CH05-MAIN, TEST-CH05X-LOCKED/UNLOCKED,
     TEST-CH05X-MAIN, TEST-CH06-MAIN, TEST-CH07-MAIN, TEST-CH08-MAIN) against
     real ch00..ch08_events.c, native_flags.c, chapterdata.c, chapter_title.c,
     data_battlequotes.c, bmsave.c, bmsave-gmap.c, worldmap_path.c,
     worldmap_node_data.c, worldmap_screen2.c, bm.c, debugtools_selector.c,
     and #327 state.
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


class M3VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M3 acceptance criterion fails."""


M3_PORTRAIT_SPECS: dict[str, tuple[int, str]] = {
    "vera": (53, "CHARACTER_SYRENE"),
    "corbin": (54, "CHARACTER_NOVALA"),
    "echo": (55, "CHARACTER_MURRAY"),
    "selas": (57, "CHARACTER_BINKS"),
    "falk": (58, "CHARACTER_KYLE"),
    "oran": (59, "CHARACTER_AIAS"),
    "delvin": (60, "CHARACTER_CARLYLE"),
    "halric": (61, "CHARACTER_GARCIA"),
    "krahl": (62, "CHARACTER_GHEB"),
}

M3_MAP_SPECS: list[tuple[str, str, int, int, list[tuple[int, int]]]] = [
    ("CH05",  "ch05_events.c",  17, 12, [(15, 5), (8, 2), (3, 2), (13, 1), (13, 10)]),
    ("CH05X", "ch05x_events.c", 15, 11, [(11, 2), (3, 2), (7, 8), (10, 9)]),
    ("CH06",  "ch06_events.c",  24, 16, [(22, 8), (5, 2), (16, 14), (2, 2)]),
    ("CH07",  "ch07_events.c",  22, 17, [(10, 1), (10, 3), (7, 2), (13, 2)]),
    ("CH08",  "ch08_events.c",  24, 18, [(15, 6), (8, 6), (12, 12), (11, 8), (18, 5), (10, 12), (5, 13)]),
]


def _load_terrains(repo_root: Path) -> tuple[dict[str, int], dict[str, bytes]]:
    def _pick(rel: str) -> Path:
        cand = repo_root / rel
        return cand if cand.exists() else REPO_ROOT / rel

    ter_src = _pick("include/constants/terrains.h").read_text(encoding="utf-8")
    ct_path = _pick("include/expansion_custom_terrain.h")
    if ct_path.is_file():
        ter_src += "\n" + ct_path.read_text(encoding="utf-8")
    tmap = {m.group(1): int(m.group(2), 0) for m in re.finditer(r"\b(TERRAIN_[A-Z0-9_]+)\s*=\s*(0x[0-9a-fA-F]+|\d+)", ter_src)}
    asset_src = re.sub(r"/\*.*?\*/", " ", _pick("src/data/data_8B363C.c").read_text(encoding="utf-8"), flags=re.S)
    tbl_m = re.search(r"gChapterDataAssetTable\s*\[\s*\]\s*=\s*\{(.*?)\};", asset_src, re.S)
    assert tbl_m is not None
    entries = [tok.strip() for tok in tbl_m.group(1).split(",") if tok.strip()]
    slot_tc = {i: sym for i, sym in enumerate(entries) if sym.endswith("TileConfiguration") or re.fullmatch(r"TileConfiguration\d+", sym)}
    chdata = re.sub(r"/\*.*?\*/", " ", _pick("examples/restoration-of-grado/providers/chapterdata.c").read_text(encoding="utf-8"), flags=re.S)
    tc_cache: dict[str, bytes] = {}
    by_slug: dict[str, bytes] = {}
    for m in re.finditer(r'\.internalName\s*=\s*"GRADO_(CH[0-9A-Z]+)".*?\.tileConfigId\s*=\s*(\d+)', chdata, re.S):
        slug, tc_slot = m.group(1), int(m.group(2))
        sym = slot_tc[tc_slot]
        if sym not in tc_cache:
            vals: list[int] = []
            grado_tc = _pick(f"graphics/map/grado/{sym}.S")
            tc_path = grado_tc if grado_tc.is_file() else _pick(f"graphics/map/{sym}.S")
            for raw in tc_path.read_text(encoding="utf-8").splitlines():
                ln = raw.split("@", 1)[0].strip()
                if not ln.startswith(".byte"):
                    continue
                for tok in ln[5:].split(","):
                    tok = tok.strip()
                    if tok:
                        vals.append(tmap[tok] if tok in tmap else int(tok, 0))
            if len(vals) != 1024:
                raise M3VerificationError(f"{sym}.S yielded {len(vals)} entries")
            tc_cache[sym] = bytes(vals)
        by_slug[slug] = tc_cache[sym]
    return tmap, by_slug


def _decode_mar(mar_path: Path, json_path: Path, w: int, h: int) -> list[list[int]]:
    meta = json.loads(json_path.read_text(encoding="utf-8"))
    if meta.get("width") != w or meta.get("height") != h:
        raise M3VerificationError(f"{json_path.name}: expected {w}x{h}, got {meta.get('width')}x{meta.get('height')}")
    raw = mar_path.read_bytes()
    if len(raw) != w * h * 2:
        raise M3VerificationError(f"{mar_path.name}: byte size {len(raw)} != {w * h * 2}")
    return [[((struct.unpack_from("<H", raw, (y * w + x) * 2)[0] >> 3) >> 2) & 0x3FF for x in range(w)] for y in range(h)]


def _parse_unit_spawns(c_path: Path) -> list[tuple[int, int]]:
    """Parse every non-terminator struct UnitDefinition initializer regardless of
    designator order, failing closed if any entry has missing or unparsed coordinates."""
    raw_src = c_path.read_text(encoding="utf-8")
    src = re.sub(r"/\*.*?\*/", " ", raw_src, flags=re.S)
    src = re.sub(r"//[^\n]*", " ", src)

    arr_re = re.compile(r"struct\s+UnitDefinition\s+(\w+)\s*\[\s*\]\s*=\s*\{")
    x_re = re.compile(r"\.xPosition\s*=\s*([^,\}\n]+)")
    y_re = re.compile(r"\.yPosition\s*=\s*([^,\}\n]+)")
    int_re = re.compile(r"^[+-]?(?:0[xX][0-9a-fA-F]+|0[0-7]*|[1-9][0-9]*)$")

    spawns: list[tuple[int, int]] = []
    found_array = False
    for m_arr in arr_re.finditer(src):
        found_array = True
        arr_name = m_arr.group(1)
        idx = m_arr.end()
        depth = 1
        entry_start: int | None = None
        while idx < len(src) and depth > 0:
            ch = src[idx]
            if ch == "{":
                if depth == 1:
                    entry_start = idx + 1
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 1 and entry_start is not None:
                    entry = src[entry_start:idx].strip()
                    entry_start = None
                    if not entry or entry == "0":
                        pass
                    else:
                        xm = x_re.search(entry)
                        ym = y_re.search(entry)
                        if xm is None or ym is None:
                            raise M3VerificationError(
                                f"{c_path.name}: unparsed UnitDefinition in {arr_name} "
                                f"(missing .xPosition or .yPosition): {entry[:100]!r}"
                            )
                        xs = xm.group(1).strip()
                        ys = ym.group(1).strip()
                        if not int_re.fullmatch(xs) or not int_re.fullmatch(ys):
                            raise M3VerificationError(
                                f"{c_path.name}: unparsed UnitDefinition coordinate in {arr_name}: "
                                f"x={xs!r}, y={ys!r}"
                            )
                        spawns.append((int(xs, 0), int(ys, 0)))
            idx += 1
        if depth != 0:
            raise M3VerificationError(f"{c_path.name}: unterminated UnitDefinition array {arr_name}")
    if not found_array:
        raise M3VerificationError(f"{c_path.name}: no struct UnitDefinition arrays found")
    return spawns


def check_maps(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    tmap, tc_by_slug = _load_terrains(repo_root)
    impassable = {
        tmap["TERRAIN_NONE"],
        tmap["TERRAIN_WALL_REGULAR"],
        tmap["TERRAIN_WALL_DAMAGED"],
        tmap["TERRAIN_CLIFF"],
        tmap["TERRAIN_SEA"],
        tmap["TERRAIN_LAKE"],
        tmap["TERRAIN_CUSTOM_0"],
    }
    cp_git = subprocess.run(["git", "ls-files", "graphics/map/layout/grado/*.bin"], cwd=repo_root, capture_output=True, text=True, check=False)
    stray = [ln.strip() for ln in cp_git.stdout.splitlines() if ln.strip()]
    if stray:
        raise M3VerificationError(f"forbidden tracked .bin map artifact(s): {stray}")

    summary: dict[str, Any] = {}
    ldir = repo_root / "graphics/map/layout/grado"
    for slug, c_file, w, h, landmarks in M3_MAP_SPECS:
        tc = tc_by_slug[slug]
        grid = _decode_mar(ldir / f"{slug}.mar", ldir / f"{slug}.json", w, h)
        spawns = _parse_unit_spawns(repo_root / "examples/restoration-of-grado/src" / c_file)
        if not spawns:
            raise M3VerificationError(f"{c_file}: parsed zero UnitDefinition spawns")
        for x, y in list(spawns) + landmarks:
            if not (0 <= x < w and 0 <= y < h):
                raise M3VerificationError(f"{slug}: coordinate ({x},{y}) out of {w}x{h} bounds")
            if tc[grid[y][x]] in impassable:
                raise M3VerificationError(f"{slug}: coordinate ({x},{y}) sits on impassable terrain 0x{tc[grid[y][x]]:02X}")
        summary[slug] = {"width": w, "height": h, "spawns_verified": len(spawns), "landmarks_verified": len(landmarks)}
    return summary


def check_portraits(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    manifest = json.loads((repo_root / "examples/restoration-of-grado/assets/manifest.json").read_text(encoding="utf-8"))
    manifest_ids = {rec["id"] for rec in manifest.get("assets", [])}
    verified: dict[str, int] = {}
    for slug, (pid, _cid) in M3_PORTRAIT_SPECS.items():
        pdir = repo_root / "graphics/portraits/grado" / slug
        data = (pdir / f"{slug}.png").read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            raise M3VerificationError(f"{slug}.png: invalid PNG header")
        pos = 8
        chunks: dict[bytes, bytes] = {}
        while pos < len(data):
            length = struct.unpack_from(">I", data, pos)[0]
            chunks[data[pos + 4 : pos + 8]] = data[pos + 8 : pos + 8 + length]
            pos += 12 + length
        w, h, bd, ct = struct.unpack_from(">IIBB", chunks[b"IHDR"], 0)
        if (w, h, bd, ct) != (128, 112, 4, 3):
            raise M3VerificationError(f"{slug}.png: expected 128x112 4-bit indexed PNG")
        plte = chunks.get(b"PLTE", b"")
        trns = chunks.get(b"tRNS", b"")
        if len(plte) != 48 or not trns or trns[0] != 0:
            raise M3VerificationError(f"{slug}.png: invalid PLTE or missing tRNS index-0 transparency")
        pal_lines = [ln.strip() for ln in (pdir / f"{slug}.pal").read_text(encoding="ascii").splitlines() if ln.strip()]
        for i in range(16):
            if tuple(int(t) for t in pal_lines[3 + i].split()) != tuple(plte[i * 3 : i * 3 + 3]):
                raise M3VerificationError(f"{slug}: PLTE[{i}] != .pal")
        if f"GRADO_{slug.upper()}_PORTRAIT" not in manifest_ids:
            raise M3VerificationError(f"manifest.json missing GRADO_{slug.upper()}_PORTRAIT")
        verified[slug] = pid
    return {"m3_portraits_verified": verified, "manifest_asset_count": len(manifest_ids)}


def check_roster(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    spec = importlib.util.spec_from_file_location("build_grado_characters", repo_root / "examples/restoration-of-grado/data/build_grado_characters.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    expected = mod.build_characters_document(repo_root)
    committed = json.loads((repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))
    if committed != expected:
        raise M3VerificationError("characters.json drifted from build_grado_characters.py")
    by_id = {r["character"]: r for r in committed["characters"] if "character" in r}
    by_cid = {r["characterId"]: r for r in committed["characters"] if "characterId" in r}
    for slug, (pid, cid) in M3_PORTRAIT_SPECS.items():
        if by_id[cid]["portrait"] != pid:
            raise M3VerificationError(f"{cid} ({slug}): portrait {by_id[cid]['portrait']} != {pid}")
        if int(by_id[cid].get("descTextId", 0)) < 3414:
            raise M3VerificationError(f"{cid}: retained stock descTextId")
    sup_path = repo_root / "examples/restoration-of-grado/data/supports.json"
    grado_sup_owners = (
        {r["owner"]: r["symbol"] for r in json.loads(sup_path.read_text(encoding="utf-8"))["records"]}
        if sup_path.is_file()
        else {}
    )
    for recruit_cid in ("CHARACTER_SYRENE", "CHARACTER_KYLE", "CHARACTER_GARCIA"):
        expected_sd = grado_sup_owners.get(recruit_cid)
        if by_id[recruit_cid].get("supportData") != expected_sd:
            raise M3VerificationError(f"{recruit_cid}: unexpected supportData {by_id[recruit_cid].get('supportData')!r}")
    convoy = by_cid.get(0x97)
    if convoy is None:
        raise M3VerificationError("missing CH-08 convoy character row 0x97")
    if int(convoy.get("nameTextId", 0)) < 3414:
        raise M3VerificationError(
            f"CH-08 convoy (0x97) retained stock nameTextId={convoy.get('nameTextId')!r}"
        )
    if int(convoy.get("descTextId", 0)) < 3414:
        raise M3VerificationError(
            f"CH-08 convoy (0x97) retained stock descTextId={convoy.get('descTextId')!r}"
        )
    unexpected_supports = [
        row.get("character") or row.get("characterId")
        for row in committed["characters"]
        if row.get("supportData") != grado_sup_owners.get(row.get("character"))
    ]
    if unexpected_supports:
        raise M3VerificationError(
            f"unexpected supportData on {len(unexpected_supports)} character row(s): {unexpected_supports[:5]}"
        )
    return {
        "character_count": len(committed["characters"]),
        "m3_desc_and_portraits_verified": len(M3_PORTRAIT_SPECS),
        "convoy_name_text_id": int(convoy["nameTextId"]),
        "convoy_desc_text_id": int(convoy["descTextId"]),
        "support_data_count": len(grado_sup_owners),
    }


def check_native(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M3VerificationError("host C compiler not found")
    with tempfile.TemporaryDirectory(prefix="grado-m3-native-") as td_str:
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
            raise M3VerificationError(f"textprocess failed: {cp_txt.stderr}")
        gen_loc = td / "gen_loc"
        gen_loc.mkdir(parents=True, exist_ok=True)
        cp_loc = subprocess.run(
            [sys.executable, "-m", "scripts.localization.cli",
             "generate", "--out-dir", str(gen_loc)],
            cwd=repo_root, capture_output=True, text=True, check=False,
        )
        if cp_loc.returncode != 0:
            raise M3VerificationError(f"localization header generate failed: {cp_loc.stderr or cp_loc.stdout}")
        fb = td / "fb"
        (fb / "src/data").mkdir(parents=True, exist_ok=True)
        (fb / "src/data/chapter_settings.h").write_text(
            "struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {};\n"
            "const unsigned gChapterDataCount = 0x50;\n",
            encoding="ascii",
        )
        _, tc_by_slug = _load_terrains(repo_root)
        tc3_csv = ", ".join(str(b) for b in tc_by_slug["CH05"])
        (fb / "grado_tc3_terrains.h").write_text(
            f"static const u8 sGradoTc3TerrainLookup[1024] = {{ {tc3_csv} }};\n",
            encoding="ascii",
        )
        bw = td / "bmsave_host.c"
        bw.write_text('#include "global.h"\n#include "bmunit.h"\n#undef UNIT_CHAR_ID\n#define UNIT_CHAR_ID(aUnit) (((aUnit) != NULL && (aUnit)->pCharacterData != NULL) ? (aUnit)->pCharacterData->number : 0)\n#include "src/bmsave.c"\n', encoding="ascii")
        dw = td / "debugtools_selector_host.c"
        dw.write_text(
            '#include "src/debugtools_selector.c"\n'
            'int GradoHost_DebugToolsSelector_IsChapterAvailable(int chapterId)\n'
            '{\n'
            '    return DebugToolsSelector_IsChapterAvailable(chapterId);\n'
            '}\n',
            encoding="ascii",
        )
        common = [
            cc, "-std=gnu11", "-fgnu89-inline", "-Wall", "-Wextra", "-Werror=implicit-function-declaration",
            "-Wno-unused-parameter", "-Wno-unused-variable", "-Wno-unused-function", "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast", "-Wno-address-of-packed-member", "-Wno-sign-compare",
            "-Wno-missing-field-initializers", "-Wno-type-limits", "-Wno-override-init",
            "-no-pie", "-funsigned-char", "-ffunction-sections", "-fdata-sections",
            "-DMODERN=1", "-DNONMATCHING=1", "-DBUGFIX=1", "-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=0",
            "-DFE8_EXPANSION_SAVE_COMPAT_EPOCH=256",
            "-I", str(gen_inc), "-include", str(gen_inc / "constants/msg.h"),
            "-I", str(gen_loc),
            "-I", str(repo_root / "include"), "-I", str(repo_root), "-I", str(fb),
        ]
        sources = [
            repo_root / "examples/restoration-of-grado/m3/test_m3_mid_campaign.c",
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
            repo_root / "examples/restoration-of-grado/src/state.c",
            repo_root / "examples/restoration-of-grado/src/values.c",
            repo_root / "examples/restoration-of-grado/src/campaign_state.c",
            repo_root / "examples/restoration-of-grado/src/lifecycle.c",
            repo_root / "examples/restoration-of-grado/src/native_save_load.c",
            bw,
            repo_root / "src/bmsave-lib.c",
            repo_root / "src/bmsave-gmap.c",
            repo_root / "src/bm.c",
            repo_root / "src/bmarch.c",
            repo_root / "src/bmtrap.c",
            repo_root / "src/bmtrick.c",
            repo_root / "src/uichapterstatus.c",
            repo_root / "src/worldmap_node_data.c",
            repo_root / "src/worldmap_shop_data.c",
            repo_root / "src/worldmap_screen2.c",
            repo_root / "src/worldmap_path.c",
            repo_root / "src/worldmap_timemons.c",
            dw,
            repo_root / "examples/restoration-of-grado/src/native_flags.c",
            repo_root / "examples/restoration-of-grado/src/grado_chest_dispatch.c",
            repo_root / "examples/restoration-of-grado/src/ch09_events.c",
            repo_root / "examples/restoration-of-grado/src/ch10_events.c",
            repo_root / "examples/restoration-of-grado/src/ch11_events.c",
            repo_root / "examples/restoration-of-grado/src/ch12_events.c",
            repo_root / "examples/restoration-of-grado/src/ch13_events.c",
            repo_root / "examples/restoration-of-grado/src/ch14_events.c",
            repo_root / "examples/restoration-of-grado/src/ch15_events.c",
            repo_root / "examples/restoration-of-grado/src/ch16_events.c",
            repo_root / "examples/restoration-of-grado/src/ch17_events.c",
            repo_root / "examples/restoration-of-grado/src/ch18_events.c",
            repo_root / "examples/restoration-of-grado/src/ch18x_events.c",
            repo_root / "examples/restoration-of-grado/src/chfinal_events.c",
            repo_root / "examples/restoration-of-grado/providers/bmcontainer.c",
            repo_root / "examples/restoration-of-grado/providers/bmdifficulty.c",
            repo_root / "examples/restoration-of-grado/providers/bmmenu.c",
            repo_root / "examples/restoration-of-grado/providers/chapterdata.c",
            repo_root / "examples/restoration-of-grado/providers/chapter_title.c",
            repo_root / "examples/restoration-of-grado/providers/data_battlequotes.c",
            repo_root / "examples/restoration-of-grado/providers/data_event_trigger.c",
        ]
        objcopy = shutil.which("objcopy")
        if not objcopy:
            raise M3VerificationError("host objcopy not found")
        objs: list[str] = []
        for idx, src in enumerate(sources):
            obj = td / f"o{idx}.o"
            extra = (
                ["-UFE8_EXPANSION_DEBUGTOOLS_ENABLED", "-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=1"]
                if src == dw or src.name == "test_m3_mid_campaign.c"
                else []
            )
            cp_c = subprocess.run(common + extra + ["-c", str(src), "-o", str(obj)], cwd=repo_root, capture_output=True, text=True, check=False)
            if cp_c.returncode != 0:
                raise M3VerificationError(f"M3 host compile failed for {src.name}:\n{cp_c.stderr}")
            if src.name == "native_flags.c":
                cp_oc = subprocess.run(
                    [objcopy, "--weaken-symbol=GetAvailableTileEventCommand", str(obj)],
                    cwd=repo_root, capture_output=True, text=True, check=False,
                )
                if cp_oc.returncode != 0:
                    raise M3VerificationError(f"M3 host objcopy failed:\n{cp_oc.stderr}")
            objs.append(str(obj))
        bin_path = td / "test_m3_mid_campaign"
        cp_l = subprocess.run(
            common + objs + ["-Wl,--gc-sections", "-Wl,--wrap=SramOffsetToAddr", "-Wl,--wrap=SramAddrToOffset", "-o", str(bin_path)],
            cwd=repo_root, capture_output=True, text=True, check=False,
        )
        if cp_l.returncode != 0:
            raise M3VerificationError(f"M3 host link failed:\n{cp_l.stderr}")
        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M3VerificationError(f"M3 native C suite failed (exit {cp_r.returncode}): {cp_r.stderr or cp_r.stdout}")
        return json.loads(cp_r.stdout.strip())


ALL_BLACK_FRAMEBUFFER_HASH = "fnv1a64-rgb24:2d9ab45bcfc84b25"


def _set_perm_flag(buf: bytearray, flag_id: int) -> None:
    bit = flag_id - 0x65
    buf[bit // 8] |= 1 << (bit % 8)


def _set_chap_flag(buf: bytearray, flag_id: int) -> None:
    buf[flag_id // 8] |= 1 << (flag_id % 8)


def _pack_story_wm(node_id: int) -> bytearray:
    wm = bytearray(0x24)
    for b in (2 * node_id, 2 * node_id + 1):
        wm[b // 8] |= 1 << (b % 8)
    struct.pack_into("<H", wm, 0x0C, 1 | (node_id << 1))
    wm[0x1C] = 0x0E
    return wm


def build_m3_choice_suspend_sram(chapter_slug: str, repo_root: Path = REPO_ROOT) -> bytes:
    """Build a deterministic, checksum-valid Grado epoch-256 Suspend+Backing SRAM image
    for live ARM7TDMI target-ROM verification of CH-06 CHOICE-RENAIS or CH-08 CHOICE-SALTROAD.
    Never committed as a binary; synthesized from exact ARM7TDMI SaveBlocks layout."""
    for sub in ("tools/gba-playtest/tests", "scripts/modernize", "scripts/modernize/tests"):
        p = str(repo_root / sub)
        if p not in sys.path:
            sys.path.insert(0, p)
    import save_format_tool as sft  # type: ignore[import-not-found]
    import sram_fixture as sf  # type: ignore[import-not-found]
    from test_save_format_tool import make_header, make_image  # type: ignore[import-not-found]

    if chapter_slug == "ch06":
        chapter, node_id, x, y = 7, 6, 22, 8
        perm_flags = [140, 201, 202, 203, 204, 205, 206]
        chap_flags: list[int] = []
        blue_units = [
            (0x12, 0x47, 22, 8),  # Amelia on Seize waystation
            (0x04, 0x05, 3, 5),   # Franz
            (0x06, 0x48, 3, 7),   # Vanessa
            (0x08, 0x1A, 1, 5),   # Neimi
            (0x09, 0x0D, 1, 7),   # Colm
        ]
        red_units = [(0x93, 0x05, 7, 5)]
        green_units: list[tuple[int, int, int, int]] = []
    elif chapter_slug == "ch08":
        chapter, node_id, x, y = 9, 8, 15, 6
        perm_flags = [140, 143, 192, 201, 202, 203, 204, 205, 206, 208, 209]
        chap_flags = [19]  # EVFLAG_TMP(19): Krahl already withdrew
        blue_units = [(0x12, 0x47, 15, 6)]  # Amelia on Seize customs post
        red_units = [(0x96, 0x3F, 6, 4)]
        green_units = [
            (0x0A, 0x3F, 8, 10),  # Halric alive
            (0x97, 0x6D, 6, 11),  # Convoy wagon alive
        ]
    else:
        raise M3VerificationError(f"unsupported M3 choice SRAM slug: {chapter_slug!r}")

    gold = 1000
    meta = sft.build_current_expansion_save_meta(repo_root)
    meta.compat_epoch = 256
    meta.build_commit_short = sf.DETERMINISTIC_BUILD_COMMIT_SHORT
    meta.checksum = 0
    meta.checksum = meta.computed_checksum()
    header = make_header(valid=True)
    image = bytearray(make_image(header, bytearray(meta.pack())))
    image[0x62] = 0
    image[0x63] = 1
    image[0x60:0x62] = sft.checksum16(bytes(image[:0x50])).to_bytes(2, "little")

    perm = bytearray(0x19)
    _set_perm_flag(perm, 181)  # GRADO_INTERNAL_GUIDE_TRUTH
    for f in perm_flags:
        _set_perm_flag(perm, f)
    chap = bytearray(7)
    for f in chap_flags:
        _set_chap_flag(chap, f)
    wm = _pack_story_wm(node_id)

    game = bytearray(0xDC8)
    struct.pack_into("<I", game, 0x08, gold)
    game[0x0C] = 0
    game[0x0E] = chapter
    game[0x10] = 1
    game[0x18] = 1
    game[0x1B] = 2  # CHAPTER_MODE_EIRIKA
    game[0x20:0x25] = b"GRADO"
    game[0x0D6C : 0x0D6C + 0x19] = perm
    game[0x0D8C : 0x0D8C + 0x24] = wm
    image[0x3FC4 : 0x3FC4 + 0xDC8] = game

    sus = bytearray(0x1F78)
    struct.pack_into("<I", sus, 0x08, gold)
    sus[0x0C] = 0
    sus[0x0E] = chapter
    sus[0x0F] = 0  # FACTION_BLUE
    struct.pack_into("<H", sus, 0x10, 1)
    sus[0x12] = x
    sus[0x13] = y
    sus[0x18] = 1
    sus[0x1B] = 2  # CHAPTER_MODE_EIRIKA
    sus[0x20:0x25] = b"GRADO"
    for idx, (pid, jid, ux, uy) in enumerate(blue_units):
        off = 0x0084 + idx * 0x34
        sf._write_debug_suspend_unit(
            sus, off, pid=pid, jid=jid, level=8, x=ux, y=uy,
            max_hp=30, pow_=12, skl=12, spd=12, def_=10, res=8, lck=10,
        )
        struct.pack_into("<H", sus, off + 0x08, 0x14 | (45 << 8))
    for idx, (pid, jid, ux, uy) in enumerate(red_units):
        off = 0x0B14 + idx * 0x34
        sf._write_debug_suspend_unit(
            sus, off, pid=pid, jid=jid, level=8, x=ux, y=uy,
            max_hp=24, pow_=8, skl=8, spd=8, def_=6, res=4, lck=4,
        )
    for idx, (pid, jid, ux, uy) in enumerate(green_units):
        off = 0x153C + idx * 0x34
        sf._write_debug_suspend_unit(
            sus, off, pid=pid, jid=jid, level=5, x=ux, y=uy,
            max_hp=24, pow_=8, skl=8, spd=8, def_=6, res=4, lck=4,
        )
    sus[0x1F24 : 0x1F24 + 0x19] = perm
    sus[0x1F3D : 0x1F3D + 7] = chap
    sus[0x1F44 : 0x1F44 + 0x24] = wm
    image[0x204C : 0x204C + 0x1F78] = sus

    sf._write_debug_save_block_info(image, 0, kind=0, offset=0x3FC4, size=0xDC8)
    sf._write_debug_save_block_info(image, 4, kind=1, offset=0x204C, size=0x1F78)
    if sft.classify_image(bytes(image), 256) != sft.SAVE_COMPAT_CURRENT:
        raise M3VerificationError(f"M3 {chapter_slug} suspend SRAM did not classify SAVE_COMPAT_CURRENT")
    return bytes(image)


def _assert_visible_menu_checkpoint(
    name: str,
    cp: dict[str, int],
    fb: str,
    *,
    bg_off: str = "0x14c",
) -> None:
    if not fb or fb == ALL_BLACK_FRAMEBUFFER_HASH:
        raise M3VerificationError(f"{name}: framebuffer missing or all-black ({fb!r})")
    if (cp["0x03003080"] & 0x1300) != 0x1300 or cp["0x030030c6"] != 0:
        raise M3VerificationError(
            f"{name}: display not restored visibly (DISPCNT=0x{cp['0x03003080']:04X}, blendY={cp['0x030030c6']})"
        )
    if cp[f"gbg0tilemapbuffer+{bg_off}"] == 0 or cp[f"gbg1tilemapbuffer+{bg_off}"] == 0:
        raise M3VerificationError(
            f"{name}: menu tilemap not rendered at +{bg_off} "
            f"(BG0=0x{cp[f'gbg0tilemapbuffer+{bg_off}']:08X}, "
            f"BG1=0x{cp[f'gbg1tilemapbuffer+{bg_off}']:08X})"
        )


def check_m3_emulator(
    rom_path: Path,
    elf_path: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Run live ARM7TDMI libmGBA target-ROM verification on the built 32 MiB primary ROM
    proving real Proc scheduler, key scanning, StartMenu/RedrawMenu/Menu_OnIdle, and
    Event10_ModifyEvBit(0x1) across BOTH CH-06 CHOICE-RENAIS and CH-08 CHOICE-SALTROAD:
    START skip protection, held-A rejection on 3-way & confirm menus, B-blocked on 3-way
    menu, B-cancel leaving state unset, and fresh-A confirmation + MNC2 transition."""
    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    if not rom_path.is_file() or not elf_path.is_file():
        raise M3VerificationError(f"missing ROM or ELF: {rom_path} / {elf_path}")

    resolver = probe_bindings.ElfSymbolResolver(elf_path)
    m3_dir = repo_root / "examples/restoration-of-grado/m3"

    with tempfile.TemporaryDirectory(prefix="grado-m3-emu-") as td_str:
        td = Path(td_str)

        def run_scen(slug: str, scen_name: str) -> tuple[dict[str, dict[str, int]], dict[str, str]]:
            sram_path = td / f"{slug}.sav"
            sram_path.write_bytes(build_m3_choice_suspend_sram(slug, repo_root))
            sp = m3_dir / f"scenarios/{scen_name}.json"
            fp = m3_dir / f"fingerprints/{scen_name}.json"
            scen = gba_playtest.load_scenario(sp, symbol_resolver=resolver)
            expected = json.loads(fp.read_text(encoding="utf-8"))
            actual = gba_playtest.capture(rom_path, scen, sram_image=sram_path)
            diffs = gba_playtest.compare_fingerprints(expected, actual, policy="behavior")
            if diffs:
                raise M3VerificationError(
                    f"M3 target-ROM scenario {scen_name} behavior mismatch: {'; '.join(diffs[:5])}"
                )
            probes_by_cp = {
                c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
                for c in actual["checkpoints"]
            }
            fbs_by_cp = {c["name"]: str(c.get("framebuffer_hash", "")) for c in actual["checkpoints"]}
            return probes_by_cp, fbs_by_cp

        # 1. CH-06 CHOICE-RENAIS live ARM7TDMI verification
        c6, fb6 = run_scen("ch06", "grado-m3-ch06-choice-renais")
        r6 = c6["ch06_resumed_on_station"]
        h6 = c6["ch06_held_a_start_no_commit"]
        b6 = c6["ch06_b_blocked_on_choice"]
        p6 = c6["ch06_pending_held_a_confirm_no_commit"]
        x6 = c6["ch06_after_b_cancel_back"]
        l6 = c6["ch06_pending_limited"]
        f6 = c6["ch06_confirmed_limited_to_ch07"]
        _assert_visible_menu_checkpoint("ch06_held_a_start_no_commit", h6, fb6["ch06_held_a_start_no_commit"])
        _assert_visible_menu_checkpoint("ch06_b_blocked_on_choice", b6, fb6["ch06_b_blocked_on_choice"])
        _assert_visible_menu_checkpoint(
            "ch06_pending_held_a_confirm_no_commit",
            p6,
            fb6["ch06_pending_held_a_confirm_no_commit"],
            bg_off="0x1d4",
        )
        _assert_visible_menu_checkpoint("ch06_after_b_cancel_back", x6, fb6["ch06_after_b_cancel_back"])
        if (
            r6["gplayst+0x0e"] != 7
            or r6["gbmmapsize"] != 0x00100018
            or r6["gplayst+0x08"] != 1000
            or h6["sgradoch06pendingrenais+0x00"] != 0
            or ((h6["0x03005255"] >> 1) & 7) != 0
            or h6["gplayst+0x08"] != 1000
            or b6["sgradoch06pendingrenais+0x00"] != 0
            or ((b6["0x03005255"] >> 1) & 7) != 0
            or p6["sgradoch06pendingrenais+0x00"] != 1
            or ((p6["0x03005255"] >> 1) & 7) != 0
            or p6["gplayst+0x08"] != 1000
            or (p6["0x03003080"] & 0x1300) != 0x1300
            or p6["0x030030c6"] != 0
            or x6["sgradoch06pendingrenais+0x00"] != 0
            or ((x6["0x03005255"] >> 1) & 7) != 0
            or x6["gplayst+0x08"] != 1000
            or l6["sgradoch06pendingrenais+0x00"] != 2
            or ((l6["0x03005255"] >> 1) & 7) != 0
            or f6["gplayst+0x0e"] != 8
            or f6["gbmmapsize"] != 0x00110016
            or f6["sgradoch06pendingrenais+0x00"] != 0
            or ((f6["0x03005255"] >> 1) & 7) != 2
            or f6["gplayst+0x08"] != 2000
            or (f6["0x0300525d"] & 0x08) != 0x08
            or (f6["0x03005268"] & 0x01) != 0x01
        ):
            raise M3VerificationError("CH-06 Renais live target-ROM semantic assertion failed")

        # 2. CH-08 CHOICE-SALTROAD live ARM7TDMI verification
        c8, fb8 = run_scen("ch08", "grado-m3-ch08-choice-saltroad")
        r8 = c8["ch08_resumed_on_customs"]
        h8 = c8["ch08_held_a_start_no_commit"]
        b8 = c8["ch08_b_blocked_on_choice"]
        p8 = c8["ch08_pending_held_a_confirm_no_commit"]
        x8 = c8["ch08_after_b_cancel_back"]
        a8 = c8["ch08_pending_autonomy"]
        f8 = c8["ch08_confirmed_autonomy_to_ch09"]
        _assert_visible_menu_checkpoint("ch08_held_a_start_no_commit", h8, fb8["ch08_held_a_start_no_commit"])
        _assert_visible_menu_checkpoint("ch08_b_blocked_on_choice", b8, fb8["ch08_b_blocked_on_choice"])
        _assert_visible_menu_checkpoint(
            "ch08_pending_held_a_confirm_no_commit",
            p8,
            fb8["ch08_pending_held_a_confirm_no_commit"],
            bg_off="0x1d4",
        )
        _assert_visible_menu_checkpoint("ch08_after_b_cancel_back", x8, fb8["ch08_after_b_cancel_back"])
        if (
            r8["gplayst+0x0e"] != 9
            or r8["gbmmapsize"] != 0x00120018
            or r8["gplayst+0x08"] != 1000
            or r8["gunitarrayblue+0x20"] != 0
            or h8["sgradoch08pendingsaltroad+0x00"] != 0
            or ((h8["0x03005255"] >> 4) & 7) != 0
            or h8["gplayst+0x08"] != 3000
            or (h8["gunitarrayblue+0x20"] & 0xFF) != 0x88
            or b8["sgradoch08pendingsaltroad+0x00"] != 0
            or ((b8["0x03005255"] >> 4) & 7) != 0
            or p8["sgradoch08pendingsaltroad+0x00"] != 1
            or ((p8["0x03005255"] >> 4) & 7) != 0
            or (p8["0x03003080"] & 0x1300) != 0x1300
            or p8["0x030030c6"] != 0
            or x8["sgradoch08pendingsaltroad+0x00"] != 0
            or ((x8["0x03005255"] >> 4) & 7) != 0
            or a8["sgradoch08pendingsaltroad+0x00"] != 3
            or ((a8["0x03005255"] >> 4) & 7) != 0
            or f8["gplayst+0x0e"] != 10
            or f8["sgradoch08pendingsaltroad+0x00"] != 0
            or ((f8["0x03005255"] >> 4) & 7) != 4
            or ((f8["0x03005255"] >> 1) & 7) != 2
            or f8["gplayst+0x08"] != 3000
            or (f8["gunitarrayblue+0x20"] & 0xFF) != 0x88
            or (f8["0x0300525d"] & 0x20) != 0x20
            or (f8["0x03005267"] & 0x80) != 0x80
        ):
            raise M3VerificationError("CH-08 Saltroad live target-ROM semantic assertion failed")

    return {
        "status": "ok",
        "ch06_renais": {
            "held_a_start_blocked": True,
            "b_blocked_on_3way": True,
            "confirm_held_a_blocked": True,
            "b_cancel_left_unset": True,
            "confirmed_onehot": 2,
            "final_gold": 2000,
            "envoy_safe": 1,
            "next_chapter": 8,
            "next_map_size": [22, 17],
        },
        "ch08_saltroad": {
            "held_a_start_blocked": True,
            "b_blocked_on_3way": True,
            "confirm_held_a_blocked": True,
            "b_cancel_left_unset": True,
            "confirmed_onehot": 4,
            "final_gold": 3000,
            "master_seal_item_id": "0x88",
            "convoy_safe": 1,
            "next_chapter": 10,
        },
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M3 (#331) mid-campaign verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for c in ("check-maps", "check-portraits", "check-roster", "check-native", "check-all"):
        sub.add_parser(c)
    p_emu = sub.add_parser(
        "check-m3-emulator",
        help="Run live ARM7TDMI libmGBA target-ROM CHOICE-RENAIS & CHOICE-SALTROAD scenarios.",
    )
    p_emu.add_argument("--rom", type=Path, required=True)
    p_emu.add_argument("--elf", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-maps": res = check_maps()
        elif args.cmd == "check-portraits": res = check_portraits()
        elif args.cmd == "check-roster": res = check_roster()
        elif args.cmd == "check-native": res = check_native()
        elif args.cmd == "check-m3-emulator": res = check_m3_emulator(args.rom, args.elf)
        else:
            res = {"maps": check_maps(), "portraits": check_portraits(), "roster": check_roster(), "native": check_native()}
    except M3VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
