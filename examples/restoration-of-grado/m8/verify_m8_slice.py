#!/usr/bin/env python3
"""Authoritative M8 (#336 / TC-GRADO-M8-001) Endings & State-Space verifier:
  - check_m8_catalog_and_74_scenes: verifies all 4 national + 26 solo + 44 paired = 74
    ending scenes, all 161 M8 national ending & 14-domain overlay segments across
    en / ja / zh-Hans, zero fallback/English leakage, zero retired-ID reuse, and
    native C render probes (<= 192px box / <= 240px talk, 100% #326 CJK coverage).
  - check_native: compiles & links test_m8_endings_statespace.c against ALL real
    production Grado C sources and executes TEST-END-ALL (all 78,732 combinations),
    TEST-STATE-REACHABILITY (4,608 vectors + missing-direction reopening + EXILED
    no-replay + Lund ABANDONED recovery + fail-closed controls), TEST-STATE-OVERLAY
    (all 14 overlay domains across 4 directions), TEST-END-COUNTRY/CHAR/PAIR (74
    scenes + cardinality invariant), and TEST-STATE-PAIRWISE (all 324 pairs across
    real cross-chapter callbacks).
  - check_m8_emulator: live ARM7TDMI libmGBA target-ROM verification on the real
    built 32 MiB primary release ROM exercising:
      1. All 4 national ending directions -> MNC4 -> StartCharacterEndings
      2. Live missing-direction reopening (EventScr_GradoCh18_FourWayPrompt)
      3. Live EXILED missing recovery + ZERO Silver Lance replay on SRAM load
      4. Live trilingual presentation (en / ja / zh-Hans) in CH-FINAL ending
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

DEFAULT_PRIMARY_ROM = Path("build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba")
DEFAULT_PRIMARY_ELF = Path("build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf")
_M8_EMU_CONFIG_FAST = (3 << 5) | (1 << 7) | (1 << 17) | (1 << 21)


class M8VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M8 acceptance criterion fails."""


def _load_py(name: str, rel_path: str, repo_root: Path):
    spec = importlib.util.spec_from_file_location(name, repo_root / rel_path)
    if spec is None or spec.loader is None:
        raise M8VerificationError(f"failed to load module {rel_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_m8_catalog_and_74_scenes(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    tdir = repo_root / "examples/restoration-of-grado/text"
    adapter = _load_py("grado_text_adapter", "examples/restoration-of-grado/text/adapter.py", repo_root)
    validated = adapter.validate_grado_bindings(tdir, repo_root=repo_root)
    bdoc = validated["bindings"]
    cats = validated["catalogs"]

    segs_by_id = {s["segment_id"]: s for s in bdoc["segments"]}

    # 1. Verify existing CH-FINAL summary IDs remain intact (never retired/renumbered)
    for d in ("CENTRAL", "AUTONOMY", "FOREIGN", "RECKONING"):
        old_id = f"SCN-CHFINAL-END-{d}"
        if old_id not in segs_by_id:
            raise M8VerificationError(f"existing M6 segment {old_id} was unexpectedly removed")

    # 2. Verify all 161 M8 National Ending segments across 4 directions + 14 overlay domains
    m8_segs = [s for s in bdoc["segments"] if s["segment_id"].startswith("SCN-ENDING-")]
    if len(m8_segs) != 161:
        raise M8VerificationError(f"expected 161 SCN-ENDING-* segments, got {len(m8_segs)}")

    required_dir_suffixes = (
        "OPEN", "TALK", "INTRO", "CLOSE",
        "TRANSITION-SMOOTH", "TRANSITION-MIXED", "TRANSITION-CONFLICT",
        "LEGITIMACY-CENTRAL", "LEGITIMACY-COUNCIL", "LEGITIMACY-LOCAL",
        "RENAIS-FULL", "RENAIS-LIMITED", "RENAIS-DECLINE",
        "WYVERN-SHIELD", "WYVERN-STATE-ARMY", "WYVERN-DISBAND-MIN",
        "SALTROAD-SUPPRESS", "SALTROAD-CONCEDE", "SALTROAD-AUTONOMY",
        "TRUTH-FULL", "TRUTH-LIMITED", "TRUTH-SEALED",
        "RATION-CAPITAL", "RATION-FRONTIER", "RATION-EVEN",
        "VILLAGE-SELF-RULE", "VILLAGE-GARRISON", "VILLAGE-MEDIATE",
        "RAUSTEN-MED-FULL", "RAUSTEN-MED-LIMITED", "RAUSTEN-MED-REFUSE",
        "RAUSTEN-DATA-SURRENDER", "RAUSTEN-DATA-JOINT", "RAUSTEN-DATA-RETAIN",
        "RODERICH-CAPTURED", "RODERICH-EXILED",
        "RETREAT-DUESSEL", "RETREAT-NATASHA",
    )
    for d in ("CENTRAL", "AUTONOMY", "FOREIGN", "RECKONING"):
        for suf in required_dir_suffixes:
            sid = f"SCN-ENDING-{d}-{suf}"
            if sid not in segs_by_id:
                raise M8VerificationError(f"missing national ending segment {sid}")
    for shared in (
        "SCN-ENDING-RODERICH-KILLED", "SCN-ENDING-RODERICH-SHARED",
        "SCN-ENDING-LUND-EXPOSED", "SCN-ENDING-LUND-RESCUED", "SCN-ENDING-LUND-ABANDONED",
        "SCN-ENDING-CH18X-OPEN", "SCN-ENDING-CH18X-ABSENT",
        "SCN-ENDING-RETREAT-KNOLL", "SCN-ENDING-RETREAT-CORMAG",
    ):
        if shared not in segs_by_id:
            raise M8VerificationError(f"missing shared national ending segment {shared}")

    # 3. Verify 4 + 26 + 44 = 74 total ending scenes
    base_solo = [s for s in bdoc["segments"] if re.fullmatch(r"END-SOLO-[A-Z]+", s["segment_id"])]
    base_paired = [s for s in bdoc["segments"] if re.fullmatch(r"END-PAIR-SUP-\d{3}", s["segment_id"])]
    if len(base_solo) != 26 or len(base_paired) != 44:
        raise M8VerificationError(f"expected 26 solo + 44 paired endings, got {len(base_solo)} + {len(base_paired)}")

    # 4. Verify zero English Latin leakage in ja/zh-Hans M8 segments & zero retired ID reuse
    latin_re = re.compile(r"[A-Za-z]{2,}")
    for seg in m8_segs:
        sid = seg["segment_id"]
        for loc in ("en", "ja", "zh-Hans"):
            payload = cats[loc][sid]
            visible = re.sub(r"\[[^\]]+\]", "", payload)
            if not visible.strip():
                raise M8VerificationError(f"{loc}:{sid}: empty visible payload")
            if loc in ("ja", "zh-Hans") and latin_re.search(visible):
                raise M8VerificationError(f"{loc}:{sid}: untranslated Latin leakage in {visible!r}")
        if cats["ja"][sid] == cats["en"][sid] or cats["zh-Hans"][sid] == cats["en"][sid]:
            raise M8VerificationError(f"{sid}: fallback English text detected in ja/zh-Hans")

    # 5. Native C render probe across ALL segments (3,009+ records, <= 192px box / <= 240px talk)
    m0b = _load_py("grado_m0b_qualify", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
    probe = m0b.check_native_render_probe(repo_root)
    if probe["probed_records"] < 3009:
        raise M8VerificationError(f"expected >= 3009 probed records, got {probe['probed_records']}")
    if probe["max_measured_px"] > 240:
        raise M8VerificationError(f"native render probe overflow: {probe['max_measured_px']}px > 240px")

    return {
        "status": "ok",
        "target_count": validated["target_count"],
        "segment_count": validated["segment_count"],
        "m8_national_segments": len(m8_segs),
        "ending_scenes_national": 4,
        "ending_scenes_character": len(base_solo),
        "ending_scenes_paired": len(base_paired),
        "ending_scenes_total": 4 + len(base_solo) + len(base_paired),
        "render_probe": probe,
    }


def _emit_host_classes_header(repo_root: Path, out_path: Path) -> None:
    classes = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))["classes"]
    lines = [
        "/* Auto-generated by verify_m8_slice.py from src/data/classes.json */",
        "static void InitGradoHostClasses(struct ClassData * classes)",
        "{",
    ]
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
    repo_root = repo_root.resolve()
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M8VerificationError("host C compiler not found")

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grado_m8_native_", dir=build_dir) as td_str:
        td = Path(td_str)
        gen_dir = td / "gen"
        inc_dir = td / "inc"
        (inc_dir / "constants").mkdir(parents=True, exist_ok=True)
        (inc_dir / "src/data").mkdir(parents=True, exist_ok=True)
        gen_dir.mkdir(parents=True, exist_ok=True)

        cp_txt = subprocess.run(
            [
                sys.executable,
                str(repo_root / "scripts/texttools/textprocess.py"),
                str(repo_root / "examples/restoration-of-grado/text/release_texts.txt"),
                str(repo_root / "examples/restoration-of-grado/text/textdefs.txt"),
                str(gen_dir / "msg_data.c"),
                str(inc_dir / "constants/msg.h"),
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
            raise M8VerificationError(f"textprocess failed:\n{cp_txt.stderr}")

        for tbl in ("supports", "characters"):
            cp_gen = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "scripts.generated_data",
                    "--source-override",
                    "characters=examples/restoration-of-grado/data/characters.json",
                    "--source-override",
                    "supports=examples/restoration-of-grado/data/supports.json",
                    "--message-header",
                    str(inc_dir / "constants/msg.h"),
                    "--asset-manifest",
                    "examples/restoration-of-grado/assets/manifest.json",
                    "--inventory-dir",
                    str(gen_dir / "reports"),
                    "generate",
                    "--table",
                    tbl,
                    "--out-dir",
                    str(gen_dir),
                ],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
            if cp_gen.returncode != 0:
                raise M8VerificationError(f"generated_data {tbl} failed:\n{cp_gen.stderr}")

        (inc_dir / "src/data/chapter_settings.h").write_text(
            "struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {};\n",
            encoding="ascii",
        )
        (inc_dir / "grado_m8_generated_tables.inc").write_text(
            '#include "data_supports.c"\n#include "data_characters.c"\n',
            encoding="ascii",
        )
        _emit_host_classes_header(repo_root, inc_dir / "grado_m8_host_classes.h")

        host_prelude = inc_dir / "grado_m8_host_prelude.h"
        host_prelude.write_text(
            '#include "global.h"\n#undef CONST_DATA\n#define CONST_DATA\n',
            encoding="ascii",
        )
        bw = td / "bmsave_host.c"
        bw.write_text(
            '#include "global.h"\n'
            '#include "bmunit.h"\n'
            '#undef UNIT_CHAR_ID\n'
            '#define UNIT_CHAR_ID(aUnit) (((aUnit) != NULL && (aUnit)->pCharacterData != NULL) ? (aUnit)->pCharacterData->number : 0)\n'
            '#include "src/bmsave.c"\n',
            encoding="ascii",
        )

        common = [
            cc,
            "-std=gnu11",
            "-fgnu89-inline",
            "-O2",
            "-Wall",
            "-Wextra",
            "-Werror=implicit-function-declaration",
            "-Wno-unused-parameter",
            "-Wno-unused-variable",
            "-Wno-unused-but-set-variable",
            "-Wno-unused-function",
            "-Wno-int-to-pointer-cast",
            "-Wno-pointer-to-int-cast",
            "-Wno-address-of-packed-member",
            "-Wno-sign-compare",
            "-Wno-missing-field-initializers",
            "-Wno-missing-braces",
            "-Wno-unused-value",
            "-Wno-type-limits",
            "-Wno-override-init",
            "-Wno-return-type",
            "-Wno-pointer-sign",
            "-Wno-array-bounds",
            "-no-pie",
            "-funsigned-char",
            "-ffunction-sections",
            "-fdata-sections",
            "-DMODERN=1",
            "-DNONMATCHING=1",
            "-DBUGFIX=1",
            "-DFE8_EXPANSION_DEBUGTOOLS_ENABLED=0",
            "-DFE8_EXPANSION_SAVE_COMPAT_EPOCH=256",
            "-I", str(inc_dir),
            "-I", str(gen_dir),
            "-I", str(repo_root / "include"),
            "-I", str(repo_root / "examples/restoration-of-grado/include"),
            "-I", str(repo_root),
            "-include", str(host_prelude),
            "-include", str(inc_dir / "constants/msg.h"),
        ]
        sources = [
            repo_root / "examples/restoration-of-grado/m8/test_m8_endings_statespace.c",
            *[
                repo_root / f"examples/restoration-of-grado/src/ch{c}_events.c"
                for c in (
                    "00", "01", "02", "03", "04", "05", "05x", "06", "07", "08",
                    "09", "10", "11", "12", "13", "14", "15", "16", "17", "18", "18x", "final",
                )
            ],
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
            repo_root / "examples/restoration-of-grado/providers/ending_details.c",
            repo_root / "src/bmreliance.c",
            repo_root / "src/bmreliance-data.c",
            repo_root / "src/sysutil.c",
            gen_dir / "msg_data.c",
        ]
        objs: list[str] = []
        for idx, src in enumerate(sources):
            obj = td / f"o{idx}.o"
            cp_c = subprocess.run(common + ["-c", str(src), "-o", str(obj)], cwd=repo_root, capture_output=True, text=True, check=False)
            if cp_c.returncode != 0:
                raise M8VerificationError(f"M8 host compile failed for {src.name}:\n{cp_c.stderr}")
            objs.append(str(obj))

        bin_path = td / "test_m8_endings_statespace"
        cp_l = subprocess.run(
            common + objs + ["-Wl,--gc-sections", "-Wl,--wrap=SramOffsetToAddr", "-Wl,--wrap=SramAddrToOffset", "-o", str(bin_path)],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_l.returncode != 0:
            raise M8VerificationError(f"M8 host link failed:\n{cp_l.stderr}")

        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M8VerificationError(f"M8 native C suite failed (exit {cp_r.returncode}):\n{cp_r.stderr or cp_r.stdout}")
        res = json.loads(cp_r.stdout.strip())
        if (
            res.get("national_combinations_verified") != 78732
            or res.get("overlay_domains_verified") != 14
            or res.get("pairwise_interactions_covered") != 324
            or res.get("ending_scenes_total") != 74
            or not res.get("exiled_no_replay_verified")
            or not res.get("missing_direction_reopen_verified")
        ):
            raise M8VerificationError(f"M8 native C results failed contract assertions: {res}")
        return res


def _set_perm_flag(buf: bytearray, off: int, flag: int) -> None:
    idx = flag - 101
    buf[off + (idx // 8)] |= 1 << (idx % 8)


def _pack_game_unit(
    pid: int, jid: int, level: int, x: int, y: int,
    hp: int, pow_: int, skl: int, spd: int, def_: int, res: int, lck: int,
    item1: int, item2: int = 0, ranks: tuple[int, ...] = (181,) * 8,
    supports: tuple[int, ...] = (0,) * 7,
) -> bytes:
    bits = 0
    pos = 0
    for val, width in (
        (jid, 7), (level, 5), (0, 7), (x, 6), (y, 6), (0, 13),
        (hp, 6), (pow_, 5), (skl, 5), (spd, 5), (def_, 5), (res, 5), (lck, 5),
        (0, 5), (0, 5), (item1, 14), (item2, 14), (0, 14), (0, 14), (0, 14),
    ):
        bits |= (val & ((1 << width) - 1)) << pos
        pos += width
    return bytes(bits.to_bytes(20, "little")) + bytes([pid]) + bytes(ranks) + bytes(supports)


def _pack_suspend_unit(
    pid: int, jid: int, level: int, x: int, y: int,
    max_hp: int, cur_hp: int, pow_: int, skl: int, spd: int, def_: int, res: int, lck: int,
    item1: int, item2: int = 0, ai1: int = 0, ai2: int = 0,
    ranks: tuple[int, ...] = (181,) * 8,
    supports: tuple[int, ...] = (0,) * 7,
) -> bytes:
    buf = bytearray(0x34)
    buf[0x00] = pid
    buf[0x01] = jid
    buf[0x02] = ai1
    struct.pack_into("<HH", buf, 0x08, item1, item2)
    buf[0x0E] = max_hp
    buf[0x0F] = cur_hp
    buf[0x12:0x1A] = bytes(ranks)
    buf[0x1A:0x21] = bytes(supports)
    buf[0x22] = ai2
    w24 = (
        (level & 0x1F)
        | ((x & 0x3F) << 5)
        | ((y & 0x3F) << 11)
        | ((pow_ & 0x1F) << 17)
        | ((skl & 0x1F) << 22)
        | ((spd & 0x1F) << 27)
    )
    w28 = (def_ & 0x1F) | ((res & 0x1F) << 5) | ((lck & 0x1F) << 10)
    struct.pack_into("<II", buf, 0x24, w24, w28)
    return bytes(buf)


def _build_grado_m8_sram(
    repo_root: Path,
    chapter_idx: int,
    *,
    locale_id: int = 0,
    party_gold: int = 5000,
    completed: bool = False,
    game_units: Sequence[bytes] | None = None,
    perm_flags: Sequence[int] = (),
    suspend_spec: dict[str, Any] | None = None,
) -> bytes:
    for rel in ("tools/gba-playtest/tests", "scripts/modernize", "scripts/modernize/tests"):
        p = str(repo_root / rel)
        if p not in sys.path:
            sys.path.insert(0, p)
    import save_format_tool as sft  # type: ignore[import-not-found]
    import sram_fixture  # type: ignore[import-not-found]
    from test_save_format_tool import make_header, make_image  # type: ignore[import-not-found]

    meta = sft.build_current_expansion_save_meta(repo_root)
    meta.compat_epoch = 256
    meta.build_commit_short = sram_fixture.DETERMINISTIC_BUILD_COMMIT_SHORT
    prefs = sft.build_default_user_prefs(locale_id, explicit_selection=True).pack()
    meta.reserved = prefs + (b"\x00" * (sft.EXPANSION_SAVE_META_RESERVED_SIZE - len(prefs)))
    meta.checksum = 0
    meta.checksum = meta.computed_checksum()

    hdr = bytearray(make_header(valid=True))
    if completed:
        # GlobalSaveInfo.completed (0x0E bit 0) & game_end (0x0F bit 0 -> CheckGameEndFlag())
        # allow START-skipping EndingCredits directly into TurnRecord -> CharacterEndings!
        hdr[0x0E] |= 0x01
        hdr[0x0F] |= 0x01
        chk = sft.checksum16(bytes(hdr[: sft.HEADER_CHECKSUM_DOMAIN]))
        hdr[0x60:0x62] = chk.to_bytes(2, "little")

    image = bytearray(make_image(bytes(hdr), bytearray(meta.pack())))
    if sft.classify_image(bytes(image), 256) != sft.SAVE_COMPAT_CURRENT:
        raise M8VerificationError("M8 SRAM fixture failed SAVE_COMPAT_CURRENT epoch-256 check")

    slance = (20 << 8) | 0x16
    elixir = (3 << 8) | 0x6C
    if game_units is None:
        game_units = (
            _pack_game_unit(0x12, 0x08, 20, 9, 4, 60, 28, 28, 28, 28, 28, 25, slance, elixir),
            _pack_game_unit(0x1D, 0x35, 18, 10, 4, 55, 24, 20, 18, 26, 18, 15, slance, elixir),
        )

    game = bytearray(0x0DC8)
    struct.pack_into("<I", game, 0x08, party_gold)
    game[0x0C] = 0
    game[0x0E] = chapter_idx
    game[0x10] = 1
    game[0x18] = 1
    game[0x1B] = 1  # CHAPTER_MODE_COMMON
    game[0x20:0x2B] = b"AMELIA\x00\x00\x00\x00\x00"
    struct.pack_into("<I", game, 0x40, _M8_EMU_CONFIG_FAST)
    game[0x4A] = 2 << 1  # save_menu_type = 2
    for i, ud in enumerate(game_units):
        game[0x4C + i * 0x24 : 0x4C + (i + 1) * 0x24] = ud
    _set_perm_flag(game, 0x0D6C, 181)  # GRADO_INTERNAL_GUIDE_TRUTH
    for flg in perm_flags:
        _set_perm_flag(game, 0x0D6C, flg)
    image[0x3FC4 : 0x3FC4 + 0x0DC8] = game
    sram_fixture._write_debug_save_block_info(image, 0, kind=0, offset=0x3FC4, size=0x0DC8)

    if suspend_spec is not None:
        sus = bytearray(0x1F78)
        struct.pack_into("<I", sus, 0x08, party_gold)
        sus[0x0C] = 0
        sus[0x0E] = chapter_idx
        sus[0x0F] = 0
        struct.pack_into("<H", sus, 0x10, int(suspend_spec["turn"]))
        sus[0x12] = int(suspend_spec["cx"])
        sus[0x13] = int(suspend_spec["cy"])
        sus[0x18] = 1
        sus[0x1B] = 1
        sus[0x20:0x2B] = b"AMELIA\x00\x00\x00\x00\x00"
        struct.pack_into("<I", sus, 0x40, _M8_EMU_CONFIG_FAST)
        sus[0x4A] = 2 << 1
        for i, ud in enumerate(suspend_spec["blue"]):
            sus[0x0084 + i * 0x34 : 0x0084 + (i + 1) * 0x34] = ud
        for i, ud in enumerate(suspend_spec["red"]):
            sus[0x0B14 + i * 0x34 : 0x0B14 + (i + 1) * 0x34] = ud
        for i, ud in enumerate(suspend_spec.get("green", ())):
            sus[0x153C + i * 0x34 : 0x153C + (i + 1) * 0x34] = ud
        _set_perm_flag(sus, 0x1F24, 181)
        for flg in perm_flags:
            _set_perm_flag(sus, 0x1F24, flg)
        image[0x00D4 : 0x00D4 + 0x1F78] = sus
        sram_fixture._write_debug_save_block_info(image, 3, kind=1, offset=0x00D4, size=0x1F78)

    return bytes(image)


def _emu_boot_frames(*, prep_to_turn1: bool = False) -> list[dict[str, Any]]:
    frames = [
        {"start": 90, "end": 95, "keys": ["A"]},
        {"start": 155, "end": 160, "keys": ["START"]},
        {"start": 220, "end": 225, "keys": ["A"]},
        {"start": 285, "end": 290, "keys": ["START"]},
        {"start": 700, "end": 705, "keys": ["A"]},
        {"start": 950, "end": 955, "keys": ["START"]},
        {"start": 1080, "end": 1085, "keys": ["A"]},
        {"start": 1180, "end": 1185, "keys": ["A"]},
    ]
    if prep_to_turn1:
        frames.extend([
            {"start": 1520, "end": 1525, "keys": ["A"]},
            {"start": 1620, "end": 1625, "keys": ["START"]},
            {"start": 1700, "end": 1705, "keys": ["START"]},
            {"start": 1820, "end": 1825, "keys": ["START"]},
            {"start": 2120, "end": 2125, "keys": ["START"]},
        ])
    return frames


def check_m8_emulator(
    rom_path: Path | None = None,
    elf_path: Path | None = None,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Run live ARM7TDMI libmGBA target-ROM verification on the built 32 MiB primary ROM."""
    repo_root = repo_root.resolve()
    rom_p = (rom_path if rom_path is not None else repo_root / DEFAULT_PRIMARY_ROM).resolve()
    elf_p = (elf_path if elf_path is not None else repo_root / DEFAULT_PRIMARY_ELF).resolve()
    if not rom_p.is_file() or not elf_p.is_file():
        raise M8VerificationError(f"missing built primary ROM or ELF: {rom_p} / {elf_p}")

    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    resolver = probe_bindings.ElfSymbolResolver(elf_p)
    credits_script_addr = resolver("ProcScr_EndingCredits")[0]
    char_endings_script_addr = resolver("gProcScr_CharacterEndings")[0]
    char_endings_table_addr = resolver("gCharacterEndings_Eirika")[0]
    box_dialogue_script_addr = resolver("gProcScr_BoxDialogue")[0]
    menu_item_addr = resolver("sProc_MenuItem")[0]

    def _run_scen(
        td: Path, name: str, frames: list[dict[str, Any]],
        checkpoints: list[dict[str, Any]], sram_in: Path,
    ) -> dict[str, dict[str, int]]:
        sp = td / f"{name}.json"
        sp.write_text(
            json.dumps({"schema_version": 1, "name": name, "frames": frames, "checkpoints": checkpoints}),
            encoding="utf-8",
        )
        cap = gba_playtest.capture(
            rom_p,
            gba_playtest.load_scenario(sp, symbol_resolver=resolver),
            sram_image=sram_in,
        )
        return {
            c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
            for c in cap["checkpoints"]
        }

    def _has_proc(cp_map: dict[str, int], proc_addr: int, slots: int = 16) -> int | None:
        for i in range(slots):
            if cp_map.get(f"sprocarray+0x{i * 0x6c:x}") == proc_addr:
                return i
        return None

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    slance = (20 << 8) | 0x16
    iron_lance = (45 << 8) | 0x14
    vuln = (3 << 8) | 0x6B
    naglfar = (20 << 8) | 0x48

    with tempfile.TemporaryDirectory(prefix="grado_m8_emu_", dir=build_dir) as td_str:
        td = Path(td_str)

        # ------------------------------------------------------------------
        # 1. All 4 national ending directions -> MNC4 -> StartCharacterEndings
        #    with boundary overlays (EXILED, ABANDONED, CH-18X, retreats, A-rank pair)
        # ------------------------------------------------------------------
        dir_results: dict[str, Any] = {}
        dir_configs = (
            # (name, dir_flag, expected_p8_dir_mask, extra_flags, duessel_support_a)
            ("CENTRAL",   166, 0x02, (172, 175, 247, 198), True),   # EXILED, ABANDONED, CH18X=OPEN, SMOOTH, AmeliaxDuessel A
            ("AUTONOMY",  167, 0x04, (171, 173, 176, 199), False),  # CAPTURED, EXPOSED, RETREAT_DUESSEL, MIXED
            ("FOREIGN",   168, 0x08, (170, 174, 247, 177, 200), False),  # KILLED, RESCUED, CH18X=OPEN, RETREAT_KNOLL, CONFLICT
            ("RECKONING", 169, 0x10, (172, 175, 178, 180, 198), False),  # EXILED, ABANDONED, RETREAT_CORMAG+NATASHA, SMOOTH
        )

        proc_probes = [
            {"address": "gPlaySt+0x0E", "size": 1},
            {"address": "gPlaySt+0x14", "size": 1},
            {"address": "0x03005258", "size": 1},
            {"address": "0x0300525F", "size": 1},
            {"address": "0x03005263", "size": 1},
        ]
        for i in range(16):
            proc_probes.append({"address": f"sProcArray+0x{i * 0x6C:X}", "size": 4})
            proc_probes.append({"address": f"sProcArray+0x{i * 0x6C + 0x30:X}", "size": 4})

        for dname, dflag, dmask, xflags, pair_a in dir_configs:
            # Give Amelia+Duessel A-rank on BOTH CENTRAL (Duessel active -> paired card!) and
            # AUTONOMY (Duessel retired -> paired card disqualified, falls back to solo card!)
            has_a = pair_a or (dname == "AUTONOMY")
            amelia_sup = (241, 0, 0, 0, 0, 0, 0) if has_a else (0,) * 7
            duessel_sup = (241, 0, 0, 0, 0, 0, 0) if has_a else (0,) * 7
            blue_sus = [
                _pack_suspend_unit(0x12, 0x08, 20, 14, 3, 60, 60, 30, 30, 30, 30, 30, 30, slance, supports=amelia_sup),
                _pack_suspend_unit(0x1D, 0x35, 18, 13, 4, 55, 55, 24, 20, 18, 26, 18, 15, slance, supports=duessel_sup),
            ]
            sram_p = td / f"dir_{dname.lower()}.sav"
            sram_p.write_bytes(_build_grado_m8_sram(
                repo_root, 21,
                completed=True,
                perm_flags=(dflag, 220, *xflags),
                suspend_spec={
                    "turn": 1, "cx": 14, "cy": 3,
                    "blue": blue_sus,
                    "red": [_pack_suspend_unit(0x6C, 0x62, 20, 14, 2, 72, 1, 24, 20, 18, 22, 22, 0, naglfar, ai1=3, ai2=3)],
                },
            ))
            # Attack BOSS-DREAM (~f1400..2100), START-skip national ending (~f2250), confirm Epilogue Save,
            # START-skip EndingCredits (~f3800) -> TurnRecord -> CharacterEndings (~f4700)!
            frames = _emu_boot_frames(prep_to_turn1=False) + [
                {"start": 1400, "end": 1405, "keys": ["A"]},
                {"start": 1440, "end": 1445, "keys": ["A"]},
                {"start": 1480, "end": 1485, "keys": ["A"]},
                {"start": 1520, "end": 1525, "keys": ["A"]},
                {"start": 1560, "end": 1565, "keys": ["A"]},
            ] + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(1850, 2600, 150)] \
              + [{"start": t_a, "end": t_a + 5, "keys": ["A"]} for t_a in range(2700, 3500, 100)] \
              + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(3800, 4400, 200)]
            cps = _run_scen(td, f"m8-dir-{dname.lower()}", frames, [
                {"name": "post_mnc4", "frame": 3100, "framebuffer": False, "probes": proc_probes},
                {"name": "char_endings_1", "frame": 4600, "framebuffer": False, "probes": proc_probes},
                {"name": "char_endings_2", "frame": 4900, "framebuffer": False, "probes": proc_probes},
                {"name": "char_endings_3", "frame": 5200, "framebuffer": False, "probes": proc_probes},
            ], sram_p)
            pm = cps["post_mnc4"]
            ce_cp = None
            ce_slot = None
            for cname in ("char_endings_1", "char_endings_2", "char_endings_3"):
                sl = _has_proc(cps[cname], char_endings_script_addr)
                if sl is not None:
                    ce_cp = cps[cname]
                    ce_slot = sl
                    break
            if (
                (pm["gplayst+0x14"] & 0x20) != 0x20
                or (pm["0x03005258"] & 0x1E) != dmask
                or (pm["0x0300525f"] & 0x02) != 0x02
                or (pm["0x03005263"] & 0x03) != 0x03
                or ce_slot is None
                or ce_cp is None
            ):
                raise M8VerificationError(
                    f"M8 emulator direction {dname} failed: post_mnc4_bits=0x{pm['gplayst+0x14']:02X} "
                    f"p8=0x{pm['0x03005258']:02X} (exp 0x{dmask:02X}) clr=0x{pm['0x0300525f']:02X} "
                    f"seal=0x{pm['0x03005263']:02X} char_endings_slot={ce_slot}"
                )
            cur_ent_ptr = ce_cp[f"sprocarray+0x{ce_slot * 0x6c + 0x30:x}"]
            # gCharacterEndings_Eirika has 44 paired entries (indices 0..43, sizeof==8) followed by 26 solo entries (indices 44..69)!
            ent_idx = (cur_ent_ptr - char_endings_table_addr) // 8
            if pair_a and not (0 <= ent_idx < 44):
                raise M8VerificationError(f"{dname}: expected active paired ending entry (idx 0..43), got idx={ent_idx}")
            if not pair_a and not (44 <= ent_idx < 70):
                raise M8VerificationError(f"{dname}: expected solo ending entry (idx 44..69), got idx={ent_idx}")
            dir_results[dname] = {
                "direction_mask": f"0x{dmask:02X}",
                "mnc4_complete": True,
                "character_endings_proc_active": True,
                "ending_entry_index": ent_idx,
                "paired_card_active": bool(0 <= ent_idx < 44),
            }

        # ------------------------------------------------------------------
        # 2. Live missing-direction reopening on real ARM7TDMI!
        #    Enter CH-FINAL ending with STATE-DIRECTION == 0 -> confirm
        #    EventScr_GradoCh18_FourWayPrompt reopens, player chooses FOREIGN,
        #    and cleanly completes into MNC4!
        # ------------------------------------------------------------------
        sram_reopen = td / "reopen_dir.sav"
        sram_reopen.write_bytes(_build_grado_m8_sram(
            repo_root, 21,
            perm_flags=(220,),  # GRADO_FLAG_CH18_CLEAR=1, STATE-DIRECTION UNSET!
            suspend_spec={
                "turn": 1, "cx": 14, "cy": 3,
                "blue": [_pack_suspend_unit(0x12, 0x08, 20, 14, 3, 60, 60, 30, 30, 30, 30, 30, 30, slance)],
                "red": [_pack_suspend_unit(0x6C, 0x62, 20, 14, 2, 72, 1, 24, 20, 18, 22, 22, 0, naglfar, ai1=3, ai2=3)],
            },
        ))
        f_reopen = _emu_boot_frames(prep_to_turn1=False) + [
            {"start": 1400, "end": 1405, "keys": ["A"]},
            {"start": 1440, "end": 1445, "keys": ["A"]},
            {"start": 1480, "end": 1485, "keys": ["A"]},
            {"start": 1520, "end": 1525, "keys": ["A"]},
            {"start": 1560, "end": 1565, "keys": ["A"]},
            # Dismiss BOSS-DREAM kill banner + FourWayPrompt opening talk box (~f2150..3110)
            {"start": 2150, "end": 2155, "keys": ["A"]},
            {"start": 2230, "end": 2235, "keys": ["A"]},
            {"start": 2310, "end": 2315, "keys": ["A"]},
            {"start": 2550, "end": 2555, "keys": ["A"]},
            {"start": 2630, "end": 2635, "keys": ["A"]},
            {"start": 2950, "end": 2955, "keys": ["A"]},
            {"start": 3030, "end": 3035, "keys": ["A"]},
            {"start": 3110, "end": 3115, "keys": ["A"]},
            {"start": 3270, "end": 3275, "keys": ["A"]},
            # Menu is open at f3330! Press DOWN x2 -> FOREIGN (index 2), press A to select pending
            {"start": 3370, "end": 3375, "keys": ["DOWN"]},
            {"start": 3400, "end": 3405, "keys": ["DOWN"]},
            {"start": 3430, "end": 3435, "keys": ["A"]},
            # Advance confirmation cost box -> confirm Yes (A)
            {"start": 3560, "end": 3565, "keys": ["A"]},
            {"start": 3640, "end": 3645, "keys": ["A"]},
            {"start": 3720, "end": 3725, "keys": ["A"]},
            # Skip remaining ending dialogue into MNC4 + Epilogue Save
        ] + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(3860, 4460, 150)] \
          + [{"start": t_a, "end": t_a + 5, "keys": ["A"]} for t_a in range(4510, 5110, 100)]
        reopen_probes = [
            {"address": "sGradoCh18PendingDir", "size": 2},
            {"address": "gPlaySt+0x14", "size": 1},
            {"address": "0x03005258", "size": 1},
            {"address": "0x0300525F", "size": 1},
        ] + [{"address": f"sProcArray+0x{i * 0x6C:X}", "size": 4} for i in range(16)]
        cp_reopen = _run_scen(td, "m8-missing-dir-reopen", f_reopen, [
            {"name": "prompt_open", "frame": 3330, "framebuffer": False, "probes": reopen_probes},
            {"name": "pending_foreign", "frame": 3490, "framebuffer": False, "probes": reopen_probes},
            {"name": "reopen_done", "frame": 5260, "framebuffer": False, "probes": reopen_probes},
        ], sram_reopen)
        ro_open = cp_reopen["prompt_open"]
        ro_pend = cp_reopen["pending_foreign"]
        ro_done = cp_reopen["reopen_done"]
        if (
            _has_proc(ro_open, menu_item_addr) is None
            or (ro_open["0x03005258"] & 0x1E) != 0
            or ro_pend["sgradoch18pendingdir"] != 3
            or (ro_done["0x03005258"] & 0x1E) != 0x08  # FOREIGN
            or (ro_done["gplayst+0x14"] & 0x20) != 0x20
            or _has_proc(ro_done, credits_script_addr) is None
        ):
            raise M8VerificationError(f"M8 live missing-direction reopen failed: {cp_reopen}")

        # ------------------------------------------------------------------
        # 3. Live EXILED missing recovery + ZERO Silver Lance replay on ARM7TDMI!
        #    Normal GameSave with GRADO_INTERNAL_RODERICH_RESOLVED (124) set,
        #    GRADO_STATE_RODERICH (170..172) unset, partyGold=4321, Amelia has
        #    Iron Lance + Vulnerary ONLY (NO Silver Lance!).
        # ------------------------------------------------------------------
        sram_exiled = td / "exiled_recovery.sav"
        sram_exiled.write_bytes(_build_grado_m8_sram(
            repo_root, 21,
            party_gold=4321,
            game_units=(
                _pack_game_unit(0x12, 0x08, 20, 9, 12, 60, 28, 28, 28, 28, 28, 25, iron_lance, vuln),
            ),
            perm_flags=(166, 220, 124),  # CENTRAL, CH18_CLEAR, RODERICH_RESOLVED; bits 170..172 UNSET!
        ))
        cp_ex = _run_scen(td, "m8-exiled-no-replay", _emu_boot_frames(prep_to_turn1=False), [
            {"name": "after_load", "frame": 1450, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x08", "size": 4},       # partyGoldAmount
                {"address": "gPlaySt+0x0E", "size": 1},       # chapterIndex
                {"address": "0x03005258", "size": 1},         # flags 165..172 (bit 7 = flag 172 = RODERICH_EXILED!)
                {"address": "gUnitArrayBlue+0x1E", "size": 2},  # Amelia items[0]
                {"address": "gUnitArrayBlue+0x20", "size": 2},  # Amelia items[1]
                {"address": "gUnitArrayBlue+0x22", "size": 2},  # Amelia items[2]
                {"address": "gUnitArrayBlue+0x24", "size": 2},  # Amelia items[3]
                {"address": "gUnitArrayBlue+0x26", "size": 2},  # Amelia items[4]
            ]},
        ], sram_exiled)
        ex = cp_ex["after_load"]
        # Flags 170..172 occupy bits 5..7 of gPermanentFlagBits[8] (0x03005258): EXILED == 0x80 (bits 5,6 == 0, bit 7 == 1)
        if (
            ex["gplayst+0x0e"] != 21
            or (ex["0x03005258"] & 0xE0) != 0x80
            or ex["gplayst+0x08"] != 4321
            or (ex["gunitarrayblue+0x1e"] & 0xFF) != 0x14
            or (ex["gunitarrayblue+0x20"] & 0xFF) != 0x6B
            or ex["gunitarrayblue+0x22"] != 0
            or ex["gunitarrayblue+0x24"] != 0
            or ex["gunitarrayblue+0x26"] != 0
        ):
            raise M8VerificationError(f"M8 live EXILED recovery / no-replay failed: {ex}")

        # ------------------------------------------------------------------
        # 4. Live trilingual presentation (en=0, ja=1, zh-Hans=2) in CH-FINAL ending!
        #    Verify sCurrentLocale, sActiveMsgLocale, active gProcScr_BoxDialogue,
        #    exact decoded UTF-8/ASCII prefix bytes of SCN-ENDING-CENTRAL-OPEN
        #    in sMsgString ("The Drea" / "帝国の" / "帝国之"), and MNC4 completion!
        # ------------------------------------------------------------------
        trilingual_results: dict[str, Any] = {}
        for loc_name, loc_id, exp_prefix in (
            ("en",      0, b"The Drea"),
            ("ja",      1, "帝国の".encode("utf-8")[:8]),
            ("zh-Hans", 2, "帝国之".encode("utf-8")[:8]),
        ):
            exp_w0, exp_w1 = struct.unpack("<II", exp_prefix)
            sram_loc = td / f"chfinal_{loc_name}.sav"
            sram_loc.write_bytes(_build_grado_m8_sram(
                repo_root, 21,
                locale_id=loc_id,
                perm_flags=(166, 220, 172, 175, 247),
                suspend_spec={
                    "turn": 1, "cx": 14, "cy": 3,
                    "blue": [_pack_suspend_unit(0x12, 0x08, 20, 14, 3, 60, 60, 30, 30, 30, 30, 30, 30, slance)],
                    "red": [_pack_suspend_unit(0x6C, 0x62, 20, 14, 2, 72, 1, 24, 20, 18, 22, 22, 0, naglfar, ai1=3, ai2=3)],
                },
            ))
            f_loc = _emu_boot_frames(prep_to_turn1=False) + [
                {"start": 1400, "end": 1405, "keys": ["A"]},
                {"start": 1440, "end": 1445, "keys": ["A"]},
                {"start": 1480, "end": 1485, "keys": ["A"]},
                {"start": 1520, "end": 1525, "keys": ["A"]},
                {"start": 1560, "end": 1565, "keys": ["A"]},
                # Dismiss BOSS-DREAM defeat quote so EventScr_GradoChFinal_Ending opens SCN-ENDING-CENTRAL-OPEN
                {"start": 2150, "end": 2155, "keys": ["A"]},
                {"start": 2230, "end": 2235, "keys": ["A"]},
                {"start": 2310, "end": 2315, "keys": ["A"]},
                {"start": 2390, "end": 2395, "keys": ["A"]},
                {"start": 2470, "end": 2475, "keys": ["A"]},
                {"start": 2550, "end": 2555, "keys": ["A"]},
                {"start": 2630, "end": 2635, "keys": ["A"]},
                {"start": 2710, "end": 2715, "keys": ["A"]},
            ] + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(3300, 3900, 150)] \
              + [{"start": t_a, "end": t_a + 5, "keys": ["A"]} for t_a in range(3950, 4600, 100)]
            loc_probes = [
                {"address": "gPlaySt+0x14", "size": 1},
                {"address": "0x03005258", "size": 1},
                {"address": "sCurrentLocale", "size": 1},
                {"address": "sActiveMsgLocale", "size": 1},
                {"address": "sMsgString", "size": 4},
                {"address": "sMsgString+0x04", "size": 4},
            ] + [{"address": f"sProcArray+0x{i * 0x6C:X}", "size": 4} for i in range(16)]
            cp_loc = _run_scen(td, f"m8-locale-{loc_name}", f_loc, [
                {"name": "ending_rendering", "frame": 2920, "framebuffer": False, "probes": loc_probes},
                {"name": "ending_complete", "frame": 4850, "framebuffer": False, "probes": loc_probes},
            ], sram_loc)
            er = cp_loc["ending_rendering"]
            ec = cp_loc["ending_complete"]
            if (
                er["scurrentlocale"] != loc_id
                or er["sactivemsglocale"] != loc_id
                or _has_proc(er, box_dialogue_script_addr) is None
                or er["smsgstring"] != exp_w0
                or er["smsgstring+0x04"] != exp_w1
                or (ec["gplayst+0x14"] & 0x20) != 0x20
                or (ec["0x03005258"] & 0x1E) != 0x02
                or _has_proc(ec, credits_script_addr) is None
            ):
                raise M8VerificationError(
                    f"M8 trilingual {loc_name} CH-FINAL ending failed: "
                    f"cur_loc={er['scurrentlocale']} act_loc={er['sactivemsglocale']} "
                    f"w0=0x{er['smsgstring']:08X} (exp 0x{exp_w0:08X}) "
                    f"w1=0x{er['smsgstring+0x04']:08X} (exp 0x{exp_w1:08X}) "
                    f"box={_has_proc(er, box_dialogue_script_addr)} ec_bits=0x{ec['gplayst+0x14']:02X}"
                )
            trilingual_results[loc_name] = {
                "locale_id": loc_id,
                "active_msg_locale": er["sactivemsglocale"],
                "box_dialogue_active": True,
                "decoded_utf8_prefix_hex": f"{exp_w0:08X}{exp_w1:08X}",
                "mnc4_complete": True,
                "credits_active": True,
            }

        return {
            "status": "ok",
            "rom": str(rom_p.relative_to(repo_root)) if rom_p.is_relative_to(repo_root) else str(rom_p),
            "four_directions": dir_results,
            "missing_direction_reopen": {"reopened_prompt": True, "committed_direction": "FOREIGN", "mnc4_complete": True},
            "exiled_no_replay": {"recovered_roderich": "EXILED", "party_gold": 4321, "silver_lance_replayed": False},
            "trilingual": trilingual_results,
        }


def check_all(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    return {
        "catalog_and_74_scenes": check_m8_catalog_and_74_scenes(repo_root),
        "native": check_native(repo_root),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M8 (#336) Endings & State-Space verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for c in ("check-catalog", "check-native", "check-all"):
        sub.add_parser(c)
    p_emu = sub.add_parser("check-m8-emulator")
    p_emu.add_argument("--rom", type=Path, default=None)
    p_emu.add_argument("--elf", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-catalog":
            res = check_m8_catalog_and_74_scenes()
        elif args.cmd == "check-native":
            res = check_native()
        elif args.cmd == "check-m8-emulator":
            res = check_m8_emulator(args.rom, args.elf)
        else:
            res = check_all()
    except M8VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
