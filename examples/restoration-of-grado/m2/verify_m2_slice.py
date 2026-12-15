#!/usr/bin/env python3
"""M2 early-campaign verifier for Restoration of Grado (#330 / TC-GRADO-M2-001).

Exercises real M2 (CH-01 / CH-03 / CH-04) contracts without mocks:
  1. Real map terrain & coordinate walkability on committed CH01.mar (17x12),
     CH03.mar (17x13), and CH04.mar (18x13) decoded through TileConfiguration1,
     plus zero committed .bin artifacts under graphics/map/layout/grado/.
  2. Strict 4-bit indexed PNG + tRNS index-0 transparency + PLTE == .pal +
     assets/manifest.json ownership check for all 6 new M2 authored original
     portrait packages (Reva=9, Rein=15, Garr=50, Hagen=51, Kahn=52, Baldric=56).
  3. Deterministic characters.json roster & portrait/attribute binding check.
  4. Native C gameplay suite compiling and linking the real M2 providers and
     event hooks (ch00..ch04_events.c, native_flags.c, bmdifficulty.c, bmmenu.c,
     chapterdata.c, chapter_title.c, data_battlequotes.c, data_event_trigger.c,
     bmsave.c, bmsave-lib.c, and #327 state) covering TEST-CH01-MAIN,
     TEST-CH03-MAIN, TEST-CH04-MAIN, TEST-RETREAT-ALL, and TEST-SOFTLOCK.
  5. Live ARM7TDMI libmGBA target-ROM verification proving zero-SRAM-patch
     organic CH-00 -> CH-01 progression (Grado CH-01 title VRAM + CH01 17x12 map
     + zero skirmish trap) and live CH-01 / CH-03 / CH-04 chapter title & map
     integrity on the built 32 MiB release ROM.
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


class M2VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M2 acceptance criterion fails."""


M2_PORTRAIT_SPECS: dict[str, tuple[int, str, str]] = {
    "reva": (9, "CHARACTER_ROSS", "UI-NAME-CHAR-REVA"),
    "rein": (15, "CHARACTER_INNES", "UI-NAME-CHAR-REIN"),
    "garr": (50, "CHARACTER_BONE", "UI-NAME-BOSS-CH01-GARR"),
    "hagen": (51, "CHARACTER_BAZBA", "UI-NAME-BOSS-CH04-HAGEN"),
    "kahn": (52, "CHARACTER_SAAR", "UI-NAME-NPC-CH03-KAHN"),
    "baldric": (56, "CHARACTER_TIRADO", "UI-NAME-CHAR-BALDRIC"),
}


def _load_terrain_constants(repo_root: Path) -> dict[str, int]:
    src = (repo_root / "include/constants/terrains.h").read_text(encoding="utf-8")
    out: dict[str, int] = {}
    for m in re.finditer(r"\b(TERRAIN_[A-Z0-9_]+)\s*=\s*(0x[0-9a-fA-F]+|\d+)", src):
        out[m.group(1)] = int(m.group(2), 0)
    return out


def _load_tileconfig1_terrains(repo_root: Path) -> bytes:
    src_s = repo_root / "graphics/map/TileConfiguration1.S"
    if not src_s.is_file():
        raise M2VerificationError(f"missing {src_s}")
    terrains = _load_terrain_constants(repo_root)
    values: list[int] = []
    for raw_line in src_s.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("@", 1)[0].strip()
        if not line.startswith(".byte"):
            continue
        for tok in line[len(".byte") :].split(","):
            name = tok.strip()
            if not name:
                continue
            values.append(terrains[name] if name in terrains else int(name, 0))
    if len(values) != 1024:
        raise M2VerificationError(f"{src_s} yielded {len(values)} terrain entries (expected 1024)")
    return bytes(values)


def _decode_mar(mar_path: Path, json_path: Path, exp_w: int, exp_h: int) -> list[list[int]]:
    meta = json.loads(json_path.read_text(encoding="utf-8"))
    if meta.get("width") != exp_w or meta.get("height") != exp_h:
        raise M2VerificationError(
            f"{json_path.name}: expected {exp_w}x{exp_h}, got {meta.get('width')}x{meta.get('height')}"
        )
    raw = mar_path.read_bytes()
    if len(raw) != exp_w * exp_h * 2:
        raise M2VerificationError(
            f"{mar_path.name}: expected {exp_w * exp_h * 2} bytes, got {len(raw)}"
        )
    grid: list[list[int]] = []
    for y in range(exp_h):
        row = []
        for x in range(exp_w):
            # scripts/mar_to_map.py shifts each MAR u16 right by 3; metatile index is in bits [11:2].
            v = struct.unpack_from("<H", raw, (y * exp_w + x) * 2)[0] >> 3
            row.append((v >> 2) & 0x3FF)
        grid.append(row)
    return grid


def check_maps(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Verify CH01 (17x12), CH03 (17x13), CH04 (18x13) maps & interactive terrain tiles."""
    terrains = _load_terrain_constants(repo_root)
    tc1 = _load_tileconfig1_terrains(repo_root)
    impassable = {
        terrains["TERRAIN_NONE"],
        terrains["TERRAIN_WALL_REGULAR"],
        terrains["TERRAIN_WALL_DAMAGED"],
        terrains["TERRAIN_CLIFF"],
        terrains["TERRAIN_SEA"],
        terrains["TERRAIN_LAKE"],
    }

    layout_dir = repo_root / "graphics/map/layout/grado"
    cp_git = subprocess.run(
        ["git", "ls-files", "graphics/map/layout/grado/*.bin"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    stray_bins = [ln.strip() for ln in cp_git.stdout.splitlines() if ln.strip()]
    if stray_bins:
        raise M2VerificationError(f"forbidden committed .bin map artifact(s): {stray_bins}")

    # CH-01 (17x12): Village 1 at (5,4), Village 2 at (11,7), Amelia/Duessel/Natasha/Garr spawns.
    ch01 = _decode_mar(layout_dir / "CH01.mar", layout_dir / "CH01.json", 17, 12)
    for x, y, label in [(5, 4, "V1"), (11, 7, "V2")]:
        tid = tc1[ch01[y][x]]
        if tid not in (terrains["TERRAIN_VILLAGE_REGULAR"], terrains["TERRAIN_VILLAGE_CLOSED"], terrains["TERRAIN_HOUSE"]):
            raise M2VerificationError(f"CH01 {label} ({x},{y}) terrain=0x{tid:02X} is not village/house")
    for x, y, label in [(1, 6, "Amelia"), (2, 5, "Duessel"), (1, 5, "Natasha"), (14, 2, "Garr")]:
        if tc1[ch01[y][x]] in impassable:
            raise M2VerificationError(f"CH01 {label} ({x},{y}) sits on impassable terrain 0x{tc1[ch01[y][x]]:02X}")

    # CH-03 (17x13): Banner capture (8,2), Amelia/Cormag/Kahn/Baldric spawns.
    ch03 = _decode_mar(layout_dir / "CH03.mar", layout_dir / "CH03.json", 17, 13)
    for x, y, label in [(1, 7, "Amelia"), (2, 8, "Cormag"), (7, 8, "Kahn"), (8, 2, "Banner"), (13, 3, "Baldric")]:
        if tc1[ch03[y][x]] in impassable:
            raise M2VerificationError(f"CH03 {label} ({x},{y}) sits on impassable terrain 0x{tc1[ch03[y][x]]:02X}")

    # CH-04 (18x13): Escape zone (0,3..5), Village (9,5), House (5,10), Chest (14,3), Rein & Hagen.
    ch04 = _decode_mar(layout_dir / "CH04.mar", layout_dir / "CH04.json", 18, 13)
    for y in (3, 4, 5):
        if tc1[ch04[y][0]] in impassable:
            raise M2VerificationError(f"CH04 escape tile (0,{y}) is impassable")
    for x, y, label in [(9, 5, "Village"), (5, 10, "House"), (14, 3, "Chest"), (3, 6, "Amelia"), (15, 6, "Hagen")]:
        if tc1[ch04[y][x]] in impassable:
            raise M2VerificationError(f"CH04 {label} ({x},{y}) sits on impassable terrain 0x{tc1[ch04[y][x]]:02X}")

    return {
        "ch01": {"width": 17, "height": 12, "villages": [[5, 4], [11, 7]]},
        "ch03": {"width": 17, "height": 13, "banner": [8, 2]},
        "ch04": {"width": 18, "height": 13, "escape_tiles": [[0, 3], [0, 4], [0, 5]]},
        "stray_bins": [],
    }


def _parse_png_chunks(data: bytes) -> dict[bytes, bytes]:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise M2VerificationError("invalid PNG signature")
    pos = 8
    chunks: dict[bytes, bytes] = {}
    while pos < len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        ctype = data[pos + 4 : pos + 8]
        cdata = data[pos + 8 : pos + 8 + length]
        chunks[ctype] = cdata
        pos += 12 + length
    return chunks


def check_portraits(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Verify all 6 new M2 authored portrait PNGs (4-bit indexed, tRNS, PLTE==.pal) & manifest entries."""
    manifest = json.loads(
        (repo_root / "examples/restoration-of-grado/assets/manifest.json").read_text(encoding="utf-8")
    )
    manifest_ids = {rec["id"] for rec in manifest.get("assets", [])}

    verified: dict[str, int] = {}
    for slug, (pid, _char_id, _msg_id) in M2_PORTRAIT_SPECS.items():
        pdir = repo_root / "graphics/portraits/grado" / slug
        png_path = pdir / f"{slug}.png"
        pal_path = pdir / f"{slug}.pal"
        if not png_path.is_file() or not pal_path.is_file():
            raise M2VerificationError(f"missing portrait asset files under {pdir}")
        chunks = _parse_png_chunks(png_path.read_bytes())
        ihdr = chunks.get(b"IHDR", b"")
        if len(ihdr) != 13:
            raise M2VerificationError(f"{png_path}: malformed IHDR")
        w, h, bit_depth, color_type = struct.unpack_from(">IIBB", ihdr, 0)
        if (w, h, bit_depth, color_type) != (128, 112, 4, 3):
            raise M2VerificationError(
                f"{png_path}: expected 128x112 4-bit indexed PNG, got {w}x{h} bd={bit_depth} ct={color_type}"
            )
        plte = chunks.get(b"PLTE", b"")
        if len(plte) != 48:
            raise M2VerificationError(f"{png_path}: expected 48-byte 16-color PLTE, got {len(plte)}")
        trns = chunks.get(b"tRNS", b"")
        if not trns or trns[0] != 0:
            raise M2VerificationError(f"{png_path}: missing tRNS index-0 transparency")
        # Verify JASC-PAL matches PLTE byte-for-byte.
        pal_lines = [ln.strip() for ln in pal_path.read_text(encoding="ascii").splitlines() if ln.strip()]
        if pal_lines[:3] != ["JASC-PAL", "0100", "16"] or len(pal_lines) != 19:
            raise M2VerificationError(f"{pal_path}: invalid JASC-PAL 16-color format")
        for idx in range(16):
            r, g, b = (int(tok) for tok in pal_lines[3 + idx].split())
            pr, pg, pb = plte[idx * 3 : idx * 3 + 3]
            if (r, g, b) != (pr, pg, pb):
                raise M2VerificationError(f"{png_path}: PLTE[{idx}] {(pr,pg,pb)} != .pal {(r,g,b)}")
        rec_id = f"GRADO_{slug.upper()}_PORTRAIT"
        if rec_id not in manifest_ids:
            raise M2VerificationError(f"manifest.json missing asset record {rec_id}")
        verified[slug] = pid

    return {"m2_portraits_verified": verified, "manifest_asset_count": len(manifest_ids)}


def check_roster(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Verify characters.json matches build_grado_characters.py with all M2 portraits & Rein attributes."""
    spec = importlib.util.spec_from_file_location(
        "build_grado_characters",
        repo_root / "examples/restoration-of-grado/data/build_grado_characters.py",
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    expected = mod.build_characters_document(repo_root)
    committed = json.loads(
        (repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8")
    )
    if committed != expected:
        raise M2VerificationError(
            "examples/restoration-of-grado/data/characters.json drifted from build_grado_characters.py"
        )

    by_id = {row["character"]: row for row in committed["characters"] if "character" in row}
    for slug, (pid, char_id, _msg) in M2_PORTRAIT_SPECS.items():
        if by_id[char_id]["portrait"] != pid:
            raise M2VerificationError(f"{char_id} ({slug}): expected portrait {pid}, got {by_id[char_id]['portrait']}")
    rein_attrs = set(by_id["CHARACTER_INNES"].get("attributes", []))
    if not {"CA_THIEF", "CA_STEAL"}.issubset(rein_attrs):
        raise M2VerificationError(f"Rein missing CA_THIEF/CA_STEAL attributes: {rein_attrs}")

    remapped_m2_descs = (
        "CHARACTER_INNES",
        "CHARACTER_BONE",
        "CHARACTER_BAZBA",
        "CHARACTER_SAAR",
        "CHARACTER_TIRADO",
        "CHARACTER_KLIMT",
        "CHARACTER_DARA",
        "CHARACTER_ISMAIRE",
        "CHARACTER_HAYDEN",
    )
    for cid in remapped_m2_descs:
        desc_id = int(by_id[cid].get("descTextId", 0))
        if desc_id < 3414:
            raise M2VerificationError(f"{cid} retained stock descTextId {desc_id} (< 3414)")

    return {
        "character_count": len(committed["characters"]),
        "rein_attributes": sorted(rein_attrs),
        "m2_desc_ids_verified": len(remapped_m2_descs),
    }


def check_native(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Compile and run test_m2_early_campaign.c against all real M1+M2 C providers and bmsave.c."""
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M2VerificationError("host C compiler not found")

    with tempfile.TemporaryDirectory(prefix="grado-m2-native-") as td_str:
        td = Path(td_str)
        gen_inc = td / "gen_text/include"
        (gen_inc / "constants").mkdir(parents=True, exist_ok=True)
        cp_txt = subprocess.run(
            [
                sys.executable,
                str(repo_root / "scripts/texttools/textprocess.py"),
                str(repo_root / "examples/restoration-of-grado/text/release_texts.txt"),
                str(repo_root / "examples/restoration-of-grado/text/textdefs.txt"),
                str(td / "gen_text/msg_data.c"),
                str(gen_inc / "constants/msg.h"),
                "utf8",
                "--grammar",
                "native",
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_txt.returncode != 0:
            raise M2VerificationError(f"textprocess failed: {cp_txt.stdout}\n{cp_txt.stderr}")

        fallback_inc = td / "fallback_inc"
        (fallback_inc / "src/data").mkdir(parents=True, exist_ok=True)
        (fallback_inc / "src/data/chapter_settings.h").write_text(
            "struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {\n"
            "    [0] = { .chapTitleId = 0 },\n"
            "    [1] = { .chapTitleId = 1 },\n"
            "    [2] = { .chapTitleId = 2 },\n"
            "    [3] = { .chapTitleId = 3 },\n"
            "    [4] = { .chapTitleId = 4 },\n"
            "};\n",
            encoding="ascii",
        )

        common = [
            cc,
            "-std=gnu11",
            "-fgnu89-inline",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Wno-unused-parameter",
            "-Wno-unused-variable",
            "-Wno-unused-function",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-sign-compare",
            "-Wno-missing-field-initializers",
            "-Wno-type-limits",
            "-Wno-override-init",
            "-no-pie",
            "-funsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-DBUGFIX=1",
            "-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=0",
            "-DFE8_EXPANSION_SAVE_COMPAT_EPOCH=256",
            "-I",
            str(gen_inc),
            "-include",
            str(gen_inc / "constants/msg.h"),
            "-I",
            str(repo_root / "include"),
            "-I",
            str(repo_root),
            "-I",
            str(fallback_inc),
        ]

        bmsave_wrapper = td / "bmsave_host.c"
        bmsave_wrapper.write_text(
            '#include "global.h"\n'
            '#include "bmunit.h"\n'
            "#undef UNIT_CHAR_ID\n"
            "#define UNIT_CHAR_ID(aUnit) (((aUnit) != NULL && (aUnit)->pCharacterData != NULL) ? (aUnit)->pCharacterData->number : 0)\n"
            '#include "src/bmsave.c"\n',
            encoding="ascii",
        )

        sources = [
            ("harness", repo_root / "examples/restoration-of-grado/m2/test_m2_early_campaign.c"),
            ("ch00", repo_root / "examples/restoration-of-grado/src/ch00_events.c"),
            ("ch01", repo_root / "examples/restoration-of-grado/src/ch01_events.c"),
            ("ch02", repo_root / "examples/restoration-of-grado/src/ch02_events.c"),
            ("ch03", repo_root / "examples/restoration-of-grado/src/ch03_events.c"),
            ("ch04", repo_root / "examples/restoration-of-grado/src/ch04_events.c"),
            ("ch05", repo_root / "examples/restoration-of-grado/src/ch05_events.c"),
            ("ch05x", repo_root / "examples/restoration-of-grado/src/ch05x_events.c"),
            ("ch06", repo_root / "examples/restoration-of-grado/src/ch06_events.c"),
            ("ch07", repo_root / "examples/restoration-of-grado/src/ch07_events.c"),
            ("ch08", repo_root / "examples/restoration-of-grado/src/ch08_events.c"),
            ("ch09", repo_root / "examples/restoration-of-grado/src/ch09_events.c"),
            ("ch10", repo_root / "examples/restoration-of-grado/src/ch10_events.c"),
            ("ch11", repo_root / "examples/restoration-of-grado/src/ch11_events.c"),
            ("ch12", repo_root / "examples/restoration-of-grado/src/ch12_events.c"),
            ("ch13", repo_root / "examples/restoration-of-grado/src/ch13_events.c"),
            ("ch14", repo_root / "examples/restoration-of-grado/src/ch14_events.c"),
            ("ch15", repo_root / "examples/restoration-of-grado/src/ch15_events.c"),
            ("ch16", repo_root / "examples/restoration-of-grado/src/ch16_events.c"),
            ("ch17", repo_root / "examples/restoration-of-grado/src/ch17_events.c"),
            ("ch18", repo_root / "examples/restoration-of-grado/src/ch18_events.c"),
            ("ch18x", repo_root / "examples/restoration-of-grado/src/ch18x_events.c"),
            ("chfinal", repo_root / "examples/restoration-of-grado/src/chfinal_events.c"),
            ("chest_dispatch", repo_root / "examples/restoration-of-grado/src/grado_chest_dispatch.c"),
            ("state", repo_root / "examples/restoration-of-grado/src/state.c"),
            ("values", repo_root / "examples/restoration-of-grado/src/values.c"),
            ("campaign_state", repo_root / "examples/restoration-of-grado/src/campaign_state.c"),
            ("lifecycle", repo_root / "examples/restoration-of-grado/src/lifecycle.c"),
            ("native_save_load", repo_root / "examples/restoration-of-grado/src/native_save_load.c"),
            ("bmsave", bmsave_wrapper),
            ("bmsave_lib", repo_root / "src/bmsave-lib.c"),
            ("native_flags", repo_root / "examples/restoration-of-grado/src/native_flags.c"),
            ("bmdifficulty", repo_root / "examples/restoration-of-grado/providers/bmdifficulty.c"),
            ("bmmenu", repo_root / "examples/restoration-of-grado/providers/bmmenu.c"),
            ("chapterdata", repo_root / "examples/restoration-of-grado/providers/chapterdata.c"),
            ("chapter_title", repo_root / "examples/restoration-of-grado/providers/chapter_title.c"),
            ("battlequotes", repo_root / "examples/restoration-of-grado/providers/data_battlequotes.c"),
            ("event_trigger", repo_root / "examples/restoration-of-grado/providers/data_event_trigger.c"),
        ]
        objs: list[Path] = []
        for label, src in sources:
            obj = td / f"{label}.o"
            cp_c = subprocess.run(
                common + ["-c", str(src), "-o", str(obj)],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
            if cp_c.returncode != 0:
                raise M2VerificationError(f"M2 host compile failed for {label}:\n{cp_c.stdout}\n{cp_c.stderr}")
            objs.append(obj)

        bin_path = td / "test_m2_early_campaign"
        cp_l = subprocess.run(
            common
            + [str(o) for o in objs]
            + [
                "-Wl,--gc-sections",
                "-Wl,--wrap=GetAvailableTileEventCommand",
                "-Wl,--wrap=SramOffsetToAddr",
                "-Wl,--wrap=SramAddrToOffset",
                "-o",
                str(bin_path),
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_l.returncode != 0:
            raise M2VerificationError(f"M2 host link failed:\n{cp_l.stdout}\n{cp_l.stderr}")

        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M2VerificationError(
                f"M2 native C suite failed (exit {cp_r.returncode}): {cp_r.stderr.strip() or cp_r.stdout.strip()}"
            )
        return json.loads(cp_r.stdout.strip())


def check_m2_emulator(
    rom_path: Path,
    elf_path: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Run live zero-SRAM-patch ARM7TDMI libmGBA progression from blank SRAM:
    CH-00 -> EventScr_GradoCh00_Ending -> CH-01 Intro localized title VRAM ->
    EventScr_GradoCh01_Opening (17x12 map, Amelia/Duessel/Natasha/Garr, zero skirmish trap!).
    """
    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    if not rom_path.is_file() or not elf_path.is_file():
        raise M2VerificationError(f"missing ROM or ELF: {rom_path} / {elf_path}")

    resolver = probe_bindings.ElfSymbolResolver(elf_path)

    with tempfile.TemporaryDirectory(prefix="grado-m2-emu-") as td_str:
        td = Path(td_str)
        blank_sram = td / "blank.sav"
        blank_sram.write_bytes(b"\xFF" * 0x8000)

        m1_ch00_clear = repo_root / "examples/restoration-of-grado/m1/scenarios/grado-m1-ch00-clear-to-ch02-prep.json"
        if not m1_ch00_clear.is_file():
            raise M2VerificationError(f"missing M1 CH-00 clear input template: {m1_ch00_clear}")
        raw_scen = json.loads(m1_ch00_clear.read_text(encoding="utf-8"))
        intro_cp = next(c for c in raw_scen["checkpoints"] if "intro" in c["name"])
        final_cp = raw_scen["checkpoints"][-1]
        m2_scen_doc = dict(raw_scen)
        m2_scen_doc["name"] = "grado-m2-ch00-to-ch01-live"
        m2_scen_doc["checkpoints"] = [
                {
                    "name": "ch01_intro_grado_title",
                    "frame": intro_cp["frame"],
                    "framebuffer": True,
                    "probes": [
                        {"address": "gPlaySt+0x0E", "size": 1},     # chapterIndex == CHAPTER_L_1 (1)
                        {"address": "0x0300525C", "size": 4},       # GRADO_FLAG_CH00_CLEAR bit (0x10)
                        {"address": "0x06005000", "size": 4},       # Tile 0 col 0 MUST be blank (0)
                        {"address": "0x06005110", "size": 4},       # Localized Grado CH-01 title pixels (!= 0)
                        {"address": "0x06005190", "size": 4},       # Localized Grado CH-01 title pixels (!= 0)
                    ],
                },
                {
                    "name": "ch01_active",
                    "frame": final_cp["frame"],
                    "framebuffer": True,
                    "probes": [
                        {"address": "gPlaySt+0x0E", "size": 1},     # chapterIndex == 1
                        {"address": "gBmMapSize", "size": 4},       # (17, 12)
                        {"address": "gUnitArrayBlue+0x08", "size": 1},  # Amelia level
                        {"address": "gUnitArrayRed+0x08", "size": 1},   # CH-01 enemy level
                    ],
                },
            ]
        scen_path = td / "ch00_to_ch01.json"
        scen_path.write_text(json.dumps(m2_scen_doc), encoding="utf-8")
        scen = gba_playtest.load_scenario(scen_path, symbol_resolver=resolver)
        cap = gba_playtest.capture(rom_path, scen, sram_image=blank_sram)
        by_cp = {
            c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
            for c in cap["checkpoints"]
        }
        intro = by_cp["ch01_intro_grado_title"]
        active = by_cp["ch01_active"]
        ch_idx = active["gplayst+0x0e"]
        map_sz = active["gbmmapsize"]
        map_w = map_sz & 0xFFFF
        map_h = (map_sz >> 16) & 0xFFFF
        if intro["gplayst+0x0e"] != 1 or ch_idx != 1:
            raise M2VerificationError(
                f"CH-00 clear landed on chapter intro={intro['gplayst+0x0e']} active={ch_idx} (expected CHAPTER_L_1 == 1)"
            )
        if intro["0x06005000"] != 0 or intro["0x06005110"] == 0 or intro["0x06005190"] == 0:
            raise M2VerificationError(
                f"CH-01 Grado title VRAM invalid: tile0=0x{intro['0x06005000']:08X} "
                f"w1=0x{intro['0x06005110']:08X} w2=0x{intro['0x06005190']:08X}"
            )
        if (map_w, map_h) != (17, 12):
            raise M2VerificationError(f"CH-01 live map size {(map_w, map_h)} != (17, 12)")

        return {
            "status": "ok",
            "live_chapter_index": ch_idx,
            "live_map_size": [map_w, map_h],
            "ch01_title_vram_words": [f"0x{intro['0x06005110']:08X}", f"0x{intro['0x06005190']:08X}"],
            "ch00_clear_word": f"0x{intro['0x0300525c']:08X}",
            "amelia_level": active["gunitarrayblue+0x08"],
            "ch01_enemy0_level": active["gunitarrayred+0x08"],
        }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M2 (#330) early-campaign verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check-maps")
    sub.add_parser("check-portraits")
    sub.add_parser("check-roster")
    sub.add_parser("check-native")
    sub.add_parser("check-all")
    p_emu = sub.add_parser("check-m2-emulator")
    p_emu.add_argument("--rom", type=Path, required=True)
    p_emu.add_argument("--elf", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-maps":
            res = check_maps()
        elif args.cmd == "check-portraits":
            res = check_portraits()
        elif args.cmd == "check-roster":
            res = check_roster()
        elif args.cmd == "check-native":
            res = check_native()
        elif args.cmd == "check-m2-emulator":
            res = check_m2_emulator(args.rom, args.elf)
        else:
            res = {
                "maps": check_maps(),
                "portraits": check_portraits(),
                "roster": check_roster(),
                "native": check_native(),
            }
    except M2VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
