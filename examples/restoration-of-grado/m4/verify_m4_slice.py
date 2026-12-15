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
    for slug, (pid, cid) in M4_PORTRAIT_SPECS.items():
        if by_id[cid]["portrait"] != pid:
            raise M4VerificationError(f"{cid} ({slug}): portrait {by_id[cid]['portrait']} != {pid}")
        if int(by_id[cid].get("descTextId", 0)) < 3414:
            raise M4VerificationError(f"{cid}: retained stock descTextId")
    if by_id["CHARACTER_MOULDER"].get("supportData") is not None:
        raise M4VerificationError("CHARACTER_MOULDER (Elna): retained stock supportData")
    return {"character_count": len(committed["characters"]), "m4_desc_and_portraits_verified": len(M4_PORTRAIT_SPECS)}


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


def check_m4_emulator(
    rom_path: Path,
    elf_path: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Run live ARM7TDMI libmGBA boot + progression + M4 ELF/ROM symbol verification."""
    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    if not rom_path.is_file() or not elf_path.is_file():
        raise M4VerificationError(f"missing ROM or ELF: {rom_path} / {elf_path}")

    resolver = probe_bindings.ElfSymbolResolver(elf_path)
    required_syms = [
        "gChapterDataTable",
        "gDefeatTalkList",
        "gBattleTalkList",
        "gGradoCh09Events",
        "gGradoCh10Events",
        "gGradoCh11Events",
        "gGradoCh12Events",
        "GradoCh09_InitOpeningState",
        "GradoCh09_VisitReliefStation",
        "GradoCh09_ResetDepotFlagIfUnretaken",
        "GradoCh10_ApplyTruthChoice",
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

    with tempfile.TemporaryDirectory(prefix="grado-m4-emu-") as td_str:
        td = Path(td_str)
        blank_sram = td / "blank.sav"
        blank_sram.write_bytes(b"\xFF" * 0x8000)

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
                ],
            },
        ]
        scen_path = td / "m4_live.json"
        scen_path.write_text(json.dumps(m4_scen_doc), encoding="utf-8")
        scen = gba_playtest.load_scenario(scen_path, symbol_resolver=resolver)
        cap = gba_playtest.capture(rom_path, scen, sram_image=blank_sram)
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
        return {
            "status": "ok",
            "live_chapter_index": ch_idx,
            "live_map_size": [map_w, map_h],
            "ch00_clear_word": f"0x{intro['0x0300525c']:08X}",
            "m4_elf_symbols_verified": len(resolved_syms),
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
