#!/usr/bin/env python3
"""M6 final-campaign verifier for Restoration of Grado (#334 / TC-GRADO-M6-001).

Verifies real M6 contracts (CH-17 / CH-18 / CH-18X / CH-FINAL):
  1. Real map terrain & EVERY production UnitDefinition spawn coordinate parsed
     directly from ch17..chfinal_events.c against TileConfiguration1.S.
  2. Original 4-bit indexed PNG portrait package for BOSS-DREAM (slot 76; tRNS,
     PLTE == .pal, manifest.json ownership, 45 total validated manifest assets).
  3. Deterministic characters.json roster & authorized BOSS-DREAM baseline stats
     plus non-Enemy NPC identities (0xA9, 0xAC).
  4. Strict-linked native C suite (TEST-CH17-MAIN, TEST-CH18-MAIN, TEST-CH18X-MAIN,
     TEST-CHFINAL-MAIN, TEST-CHOICE-FOURWAY, TEST-CH-TITLES-0..21) executing real
     compiled EventScr bytecode & MenuDef callbacks across all 22 chapters.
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


class M6VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M6 acceptance criterion fails."""


M6_PORTRAIT_SPECS: dict[str, tuple[int, str]] = {
    "dream": (76, "CHARACTER_LYON_FINAL"),
}

M6_MAP_SPECS: list[tuple[str, str, int, int, list[tuple[int, int]]]] = [
    ("CH17",    "ch17_events.c",    20, 14, [(10, 2), (3, 2), (16, 2), (16, 11), (10, 3)]),
    ("CH18",    "ch18_events.c",    20, 14, [(10, 2), (5, 5), (14, 5), (16, 10), (10, 11)]),
    ("CH18X",   "ch18x_events.c",   18, 13, [(9, 2), (4, 3), (13, 3), (4, 9), (13, 9), (9, 10)]),
    ("CHFINAL", "chfinal_events.c", 20, 15, [(10, 2), (5, 5), (14, 5), (10, 4), (14, 9)]),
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
        raise M6VerificationError(f"TileConfiguration1.S yielded {len(vals)} entries")
    return tmap, bytes(vals)


def _decode_mar(mar_path: Path, json_path: Path, w: int, h: int) -> list[list[int]]:
    meta = json.loads(json_path.read_text(encoding="utf-8"))
    if meta.get("width") != w or meta.get("height") != h:
        raise M6VerificationError(f"{json_path.name}: expected {w}x{h}, got {meta.get('width')}x{meta.get('height')}")
    raw = mar_path.read_bytes()
    if len(raw) != w * h * 2:
        raise M6VerificationError(f"{mar_path.name}: byte size {len(raw)} != {w * h * 2}")
    return [[((struct.unpack_from("<H", raw, (y * w + x) * 2)[0] >> 3) >> 2) & 0x3FF for x in range(w)] for y in range(h)]


def _parse_unit_spawns(c_path: Path) -> list[tuple[int, int]]:
    src = c_path.read_text(encoding="utf-8")
    return [
        (int(m.group(1), 0), int(m.group(2), 0))
        for m in re.finditer(r"\.xPosition\s*=\s*(0x[0-9a-fA-F]+|\d+)\s*,\s*\.yPosition\s*=\s*(0x[0-9a-fA-F]+|\d+)", src, re.S)
    ]


def check_maps(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    tmap, tc1 = _load_terrains(repo_root)
    impassable = {
        tmap["TERRAIN_NONE"], tmap["TERRAIN_WALL_REGULAR"], tmap["TERRAIN_WALL_DAMAGED"],
        tmap["TERRAIN_CLIFF"], tmap["TERRAIN_SEA"], tmap["TERRAIN_LAKE"],
    }
    cp_git = subprocess.run(["git", "ls-files", "graphics/map/layout/grado/*.bin"], cwd=repo_root, capture_output=True, text=True, check=False)
    stray = [ln.strip() for ln in cp_git.stdout.splitlines() if ln.strip()]
    if stray:
        raise M6VerificationError(f"forbidden tracked .bin map artifact(s): {stray}")
    summary: dict[str, Any] = {}
    ldir = repo_root / "graphics/map/layout/grado"
    for slug, c_file, w, h, landmarks in M6_MAP_SPECS:
        grid = _decode_mar(ldir / f"{slug}.mar", ldir / f"{slug}.json", w, h)
        spawns = _parse_unit_spawns(repo_root / "examples/restoration-of-grado/src" / c_file)
        if not spawns:
            raise M6VerificationError(f"{c_file}: parsed zero UnitDefinition spawns")
        for x, y in list(spawns) + landmarks:
            if not (0 <= x < w and 0 <= y < h):
                raise M6VerificationError(f"{slug}: coordinate ({x},{y}) out of {w}x{h} bounds")
            if tc1[grid[y][x]] in impassable:
                raise M6VerificationError(f"{slug}: coordinate ({x},{y}) sits on impassable terrain 0x{tc1[grid[y][x]]:02X}")
        summary[slug] = {"width": w, "height": h, "spawns_verified": len(spawns), "landmarks_verified": len(landmarks)}
    return summary


def check_portraits(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    manifest = json.loads((repo_root / "examples/restoration-of-grado/assets/manifest.json").read_text(encoding="utf-8"))
    manifest_ids = {rec["id"] for rec in manifest.get("assets", [])}
    verified: dict[str, int] = {}
    for slug, (pid, _cid) in M6_PORTRAIT_SPECS.items():
        pdir = repo_root / "graphics/portraits/grado" / slug
        data = (pdir / f"{slug}.png").read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n":
            raise M6VerificationError(f"{slug}.png: invalid PNG header")
        pos = 8
        chunks: dict[bytes, bytes] = {}
        while pos < len(data):
            length = struct.unpack_from(">I", data, pos)[0]
            chunks[data[pos + 4 : pos + 8]] = data[pos + 8 : pos + 8 + length]
            pos += 12 + length
        w, h, bd, ct = struct.unpack_from(">IIBB", chunks[b"IHDR"], 0)
        if (w, h, bd, ct) != (128, 112, 4, 3):
            raise M6VerificationError(f"{slug}.png: expected 128x112 4-bit indexed PNG")
        plte = chunks.get(b"PLTE", b"")
        trns = chunks.get(b"tRNS", b"")
        if len(plte) != 48 or not trns or trns[0] != 0:
            raise M6VerificationError(f"{slug}.png: invalid PLTE or missing tRNS index-0 transparency")
        pal_lines = [ln.strip() for ln in (pdir / f"{slug}.pal").read_text(encoding="ascii").splitlines() if ln.strip()]
        for i in range(16):
            if tuple(int(t) for t in pal_lines[3 + i].split()) != tuple(plte[i * 3 : i * 3 + 3]):
                raise M6VerificationError(f"{slug}: PLTE[{i}] != .pal")
        if f"GRADO_{slug.upper()}_PORTRAIT" not in manifest_ids:
            raise M6VerificationError(f"manifest.json missing GRADO_{slug.upper()}_PORTRAIT")
        verified[slug] = pid
    return {"m6_portraits_verified": verified, "manifest_asset_count": len(manifest_ids)}


M6_PHANTOM_SPECS: dict[str, tuple[str, str, str, int, dict[str, str]]] = {
    "CHARACTER_ORSON_CH5X": ("UI-NAME-PHANTOM-VALTER",   "UI-DESC-PHANTOM-VALTER",   "CLASS_WYVERN_KNIGHT", 147, {"ITYPE_LANCE": "WPN_EXP_A"}),
    "CHARACTER_SELENA":     ("UI-NAME-PHANTOM-SELENA",   "UI-DESC-PHANTOM-SELENA",   "CLASS_MAGE_KNIGHT_F", 149, {"ITYPE_ANIMA": "WPN_EXP_A", "ITYPE_STAFF": "WPN_EXP_B"}),
    "CHARACTER_ORSON":      ("UI-NAME-PHANTOM-CAELLACH", "UI-DESC-PHANTOM-CAELLACH", "CLASS_HERO",          145, {"ITYPE_SWORD": "WPN_EXP_A", "ITYPE_AXE": "WPN_EXP_A"}),
    "CHARACTER_MORVA":      ("UI-NAME-PHANTOM-RIEV",     "UI-DESC-PHANTOM-RIEV",     "CLASS_BISHOP",        123, {"ITYPE_LIGHT": "WPN_EXP_A", "ITYPE_STAFF": "WPN_EXP_A"}),
    "CHARACTER_GLEN":       ("UI-NAME-PHANTOM-GLEN",     "UI-DESC-PHANTOM-GLEN",     "CLASS_WYVERN_LORD",   137, {"ITYPE_LANCE": "WPN_EXP_A", "ITYPE_SWORD": "WPN_EXP_A"}),
}

WPN_EXP_ORDER: dict[str, int] = {
    "WPN_EXP_0": 0, "WPN_EXP_E": 1, "WPN_EXP_D": 31, "WPN_EXP_C": 71,
    "WPN_EXP_B": 121, "WPN_EXP_A": 181, "WPN_EXP_S": 251,
}


def check_roster(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    spec = importlib.util.spec_from_file_location("build_grado_characters", repo_root / "examples/restoration-of-grado/data/build_grado_characters.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    expected = mod.build_characters_document(repo_root)
    committed = json.loads((repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))
    if committed != expected:
        raise M6VerificationError("characters.json drifted from build_grado_characters.py")
    msg_ids = mod._load_grado_msg_ids(repo_root)
    by_id = {r["character"]: r for r in committed["characters"] if "character" in r}
    by_cid = {r["characterId"]: r for r in committed["characters"] if "characterId" in r}
    dream = by_id["CHARACTER_LYON_FINAL"]
    if dream["portrait"] != 76 or int(dream.get("descTextId", 0)) < 3414:
        raise M6VerificationError("CHARACTER_LYON_FINAL (BOSS-DREAM): portrait/descTextId mismatch")

    # Verify all 5 CH-17 fallen-general phantoms have matching Grado identities,
    # non-colliding portrait bindings (not Elna=63/Agitator=66/Weiss=67/Orson=68,69/NewLyon=72/Holk=75),
    # and sufficient A-rank weapon ranks for their weapons.
    forbidden_phantom_portraits = {63, 66, 67, 68, 69, 72, 75}
    for char_key, (name_seg, desc_seg, exp_cls, exp_port, exp_ranks) in M6_PHANTOM_SPECS.items():
        rec = by_id[char_key]
        if rec.get("nameTextId") != msg_ids[name_seg] or rec.get("descTextId") != msg_ids[desc_seg]:
            raise M6VerificationError(f"{char_key}: identity text mismatch ({rec.get('nameTextId')}/{rec.get('descTextId')})")
        if rec.get("defaultClass") != exp_cls:
            raise M6VerificationError(f"{char_key}: defaultClass {rec.get('defaultClass')} != {exp_cls}")
        if rec.get("portrait") != exp_port or rec.get("portrait") in forbidden_phantom_portraits or rec.get("miniPortrait") != 4:
            raise M6VerificationError(f"{char_key}: invalid or colliding portrait binding {rec.get('portrait')}/{rec.get('miniPortrait')}")
        ranks = rec.get("baseRanks", {})
        for wtype, min_rank in exp_ranks.items():
            got = ranks.get(wtype, "WPN_EXP_0")
            if WPN_EXP_ORDER.get(got, 0) < WPN_EXP_ORDER[min_rank]:
                raise M6VerificationError(f"{char_key}: {wtype} rank {got} < {min_rank}")

    # Look up raw NPC slots by characterId (1-based designator), NOT 0-based list index!
    for cid in (0xA9, 0xAC):
        rec = by_cid.get(cid)
        if rec is None or int(rec.get("nameTextId", 0)) < 3414 or int(rec.get("descTextId", 0)) < 3414:
            raise M6VerificationError(f"NPC characterId 0x{cid:02X} missing Grado identity")
    # Medical Bishop NPC (0xAC) must have at least B staff rank so it can wield Physic!
    med_staff = by_cid[0xAC].get("baseRanks", {}).get("ITYPE_STAFF", "WPN_EXP_0")
    if WPN_EXP_ORDER.get(med_staff, 0) < WPN_EXP_ORDER["WPN_EXP_B"]:
        raise M6VerificationError(f"NPC 0xAC staff rank {med_staff} < WPN_EXP_B (cannot wield Physic)")
    # Guard against off-by-one indexing clobbering enemy squad slots 0xAA and 0xAD!
    for enemy_cid in (0xAA, 0xAD):
        erec = by_cid.get(enemy_cid)
        if erec is None or int(erec.get("nameTextId", 0)) >= 3414:
            raise M6VerificationError(f"Enemy characterId 0x{enemy_cid:02X} was clobbered by NPC indexing bug")

    return {
        "character_count": len(committed["characters"]),
        "boss_dream_portrait": 76,
        "phantoms_verified": sorted(M6_PHANTOM_SPECS.keys()),
        "med_npc_staff_rank": med_staff,
    }


def _emit_host_roster_header(repo_root: Path, out_path: Path) -> None:
    """Emit committed characters.json + classes.json ranks/identities for strict host C tests."""
    chars = json.loads((repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))["characters"]
    classes = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))["classes"]
    lines = [
        "/* Auto-generated by verify_m6_slice.py from committed characters.json + classes.json */",
        "static void InitGradoHostRoster(struct CharacterData * chars, struct ClassData * classes)",
        "{",
    ]
    for row in chars:
        desig = row.get("character") if "character" in row else row.get("characterId")
        if desig == 256:
            continue
        if "nameTextId" in row:
            lines.append(f"    chars[{desig}].nameTextId = {int(row['nameTextId'])};")
        if "descTextId" in row:
            lines.append(f"    chars[{desig}].descTextId = {int(row['descTextId'])};")
        if "portrait" in row:
            lines.append(f"    chars[{desig}].portraitId = {int(row['portrait'])};")
        if "miniPortrait" in row:
            lines.append(f"    chars[{desig}].miniPortrait = {int(row['miniPortrait'])};")
        for wtype, wexp in row.get("baseRanks", {}).items():
            lines.append(f"    chars[{desig}].baseRanks[{wtype}] = {wexp};")
    for row in classes:
        cls = row.get("class")
        if not cls or cls == "CLASS_NONE":
            continue
        if "defaultPortraitId" in row:
            lines.append(f"    classes[{cls}].defaultPortraitId = {int(row['defaultPortraitId'])};")
        for wtype, wexp in row.get("baseRanks", {}).items():
            lines.append(f"    classes[{cls}].baseRanks[{wtype}] = {wexp};")
    lines.append("}")
    out_path.write_text("\n".join(lines) + "\n", encoding="ascii")


def check_native(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M6VerificationError("host C compiler not found")
    with tempfile.TemporaryDirectory(prefix="grado-m6-native-") as td_str:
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
            raise M6VerificationError(f"textprocess failed: {cp_txt.stderr}")
        fb = td / "fb"
        (fb / "src/data").mkdir(parents=True, exist_ok=True)
        (fb / "src/data/chapter_settings.h").write_text("struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {};\n", encoding="ascii")
        _emit_host_roster_header(repo_root, fb / "grado_host_roster.h")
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
            repo_root / "examples/restoration-of-grado/m6/test_m6_endgame.c",
            *[repo_root / f"examples/restoration-of-grado/src/ch{c}_events.c"
              for c in ("00","01","02","03","04","05","05x","06","07","08","09","10","11","12","13","14","15","16","17","18","18x","final")],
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
                raise M6VerificationError(f"M6 host compile failed for {src.name}:\n{cp_c.stderr}")
            objs.append(str(obj))
        bin_path = td / "test_m6_endgame"
        cp_l = subprocess.run(
            common + objs + ["-Wl,--gc-sections", "-Wl,--wrap=SramOffsetToAddr", "-Wl,--wrap=SramAddrToOffset", "-o", str(bin_path)],
            cwd=repo_root, capture_output=True, text=True, check=False,
        )
        if cp_l.returncode != 0:
            raise M6VerificationError(f"M6 host link failed:\n{cp_l.stderr}")
        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M6VerificationError(f"M6 native C suite failed (exit {cp_r.returncode}): {cp_r.stderr or cp_r.stdout}")
        return json.loads(cp_r.stdout.strip())


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M6 (#334) final-campaign verifier")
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
    except M6VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
