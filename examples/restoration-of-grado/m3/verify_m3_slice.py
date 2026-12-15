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
    ("CH06",  "ch06_events.c",  19, 12, [(17, 6), (5, 2), (13, 10), (2, 2)]),
    ("CH07",  "ch07_events.c",  17, 13, [(8, 1), (8, 3), (5, 2), (11, 2)]),
    ("CH08",  "ch08_events.c",  19, 14, [(13, 4), (6, 4), (10, 10), (9, 6), (16, 3), (8, 10), (3, 11)]),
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
        raise M3VerificationError(f"TileConfiguration1.S yielded {len(vals)} entries")
    return tmap, bytes(vals)


def _decode_mar(mar_path: Path, json_path: Path, w: int, h: int) -> list[list[int]]:
    meta = json.loads(json_path.read_text(encoding="utf-8"))
    if meta.get("width") != w or meta.get("height") != h:
        raise M3VerificationError(f"{json_path.name}: expected {w}x{h}, got {meta.get('width')}x{meta.get('height')}")
    raw = mar_path.read_bytes()
    if len(raw) != w * h * 2:
        raise M3VerificationError(f"{mar_path.name}: byte size {len(raw)} != {w * h * 2}")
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
        raise M3VerificationError(f"forbidden tracked .bin map artifact(s): {stray}")

    summary: dict[str, Any] = {}
    ldir = repo_root / "graphics/map/layout/grado"
    for slug, c_file, w, h, landmarks in M3_MAP_SPECS:
        grid = _decode_mar(ldir / f"{slug}.mar", ldir / f"{slug}.json", w, h)
        spawns = _parse_unit_spawns(repo_root / "examples/restoration-of-grado/src" / c_file)
        if not spawns:
            raise M3VerificationError(f"{c_file}: parsed zero UnitDefinition spawns")
        for x, y in list(spawns) + landmarks:
            if not (0 <= x < w and 0 <= y < h):
                raise M3VerificationError(f"{slug}: coordinate ({x},{y}) out of {w}x{h} bounds")
            if tc1[grid[y][x]] in impassable:
                raise M3VerificationError(f"{slug}: coordinate ({x},{y}) sits on impassable terrain 0x{tc1[grid[y][x]]:02X}")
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
    for slug, (pid, cid) in M3_PORTRAIT_SPECS.items():
        if by_id[cid]["portrait"] != pid:
            raise M3VerificationError(f"{cid} ({slug}): portrait {by_id[cid]['portrait']} != {pid}")
        if int(by_id[cid].get("descTextId", 0)) < 3414:
            raise M3VerificationError(f"{cid}: retained stock descTextId")
    non_null_supports = [
        row.get("character") or row.get("characterId")
        for row in committed["characters"]
        if row.get("supportData") is not None
    ]
    if non_null_supports:
        raise M3VerificationError(
            f"inherited stock supportData retained on {len(non_null_supports)} character row(s): {non_null_supports[:5]}"
        )
    return {
        "character_count": len(committed["characters"]),
        "m3_desc_and_portraits_verified": len(M3_PORTRAIT_SPECS),
        "support_data_count": 0,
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
            repo_root / "src/worldmap_node_data.c",
            repo_root / "src/worldmap_shop_data.c",
            repo_root / "src/worldmap_screen2.c",
            repo_root / "src/worldmap_path.c",
            repo_root / "src/worldmap_timemons.c",
            dw,
            repo_root / "examples/restoration-of-grado/src/native_flags.c",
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


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M3 (#331) mid-campaign verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for c in ("check-maps", "check-portraits", "check-roster", "check-native", "check-all"):
        sub.add_parser(c)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-maps": res = check_maps()
        elif args.cmd == "check-portraits": res = check_portraits()
        elif args.cmd == "check-roster": res = check_roster()
        elif args.cmd == "check-native": res = check_native()
        else:
            res = {"maps": check_maps(), "portraits": check_portraits(), "roster": check_roster(), "native": check_native()}
    except M3VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
