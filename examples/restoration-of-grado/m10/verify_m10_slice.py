#!/usr/bin/env python3
"""Authoritative M10 (#338 / TC-GRADO-M10-001) Complete Playable Alpha verifier.

Produces freshly measured, integrated end-to-end M10 Alpha evidence across the
complete 22-chapter Restoration of Grado build without relabeling partial milestones:
  - check_m10_integrated_assets_and_catalog: verifies all 22 chapter maps & deploy
    walkability, all 27 authored portrait packages, all 1,003+ trilingual segments
    (en / ja / zh-Hans), 0 missing #326 CJK glyphs, 0 untranslated English leakage
    in ja/zh-Hans, 44/44 reciprocal support chains (132 scenes), 74/74 ending scenes
    (4 + 26 + 44), 7 reserved support IDs absent, and 3,009+ native C render probes.
  - check_m10_native: complementary host-linked C verification compiling & linking
    test_m10_playable_alpha.c against ALL real integrated production C sources (22
    ch*_events.c, state/values/campaign/lifecycle, bmsave + bmsave-bwl, native_flags,
    chest dispatch, providers/*, bmreliance, bmitem, bmtrick, generated tables) for
    deep state/economy/support/BWL-SRAM/village-closure/defeat-talk/ending-table
    audits (complementary to, not a replacement for, continuous target-ROM chains).
  - check_m10_profiles_and_budgets: evaluates all 5 Grado Make profiles (primary,
    en-backup, ja-backup, zh-Hans-backup, reference) + default isolation, and inspects
    the real built primary (32 MiB) & reference (16 MiB) ROM/ELF artifacts for exact
    ROM/floating/upper-bank/EWRAM/IWRAM/stack budgets, save epoch 256, and MSG_COUNT.
  - check_m10_emulator: live ARM7TDMI libmGBA target-ROM Alpha qualification on the
    freshly built 32 MiB primary release ROM exercising:
      1. TEST-CH00-MAIN: real New Game boot -> CH-00 opening + active squad + trilingual
      2. Mid-campaign checkpoints: CH-05 -> CH-05X -> CH-06 carried SRAM, CH-08 shop,
         CH-15 chest MapChange, and CH-16 localized title (M10-DEFECT-001)
      3. TEST-CHFINAL-MAIN + TEST-SUPPORT-ALL + TEST-END-ALL: carried-SRAM endgame
         chains across CENTRAL (paired card 0..43) & RECKONING (solo fallback 44..69)
         + trilingual (en/ja/zh-Hans)
      4. TRUE CONTINUOUS TARGET-ROM LIVE-ARM7TDMI CAMPAIGN CHAINS (single continuous
         emulator session from clean blank SRAM with 0 chapterIndex overwrites):
           - Path A: full 22-chapter optional-included campaign (CH-00..CH-05 ->
             CH-05X -> CH-06..CH-18 -> CH-18X -> CH-FINAL -> MNC4 + CharacterEndings)
           - Path B: 20-chapter main-only campaign (CH-00..CH-05 -> CH-06..CH-18 ->
             CH-FINAL -> MNC4 + CharacterEndings, skipping CH-05X & CH-18X)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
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

from scripts.assets.tmx import TmxError, parse_tmx
from scripts.modernize.expansion_config import ConfigError, load_identity
from scripts.modernize.verify_rom_header import (
    ExpansionMetadataError,
    RomHeaderError,
    verify_rom_header,
)

DEFAULT_PRIMARY_ROM = Path("build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba")
DEFAULT_PRIMARY_ELF = Path("build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf")
DEFAULT_REFERENCE_ROM = Path("build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8.gba")
DEFAULT_REFERENCE_ELF = Path("build/projects/restoration-of-grado/reference/release/aapcs/fireemblem8.elf")

_M10_EMU_CONFIG_FAST = (3 << 5) | (1 << 7) | (1 << 17) | (1 << 21)

CHAR_ENDING_ENT_STRIDE = 8        # sizeof(struct CharacterEndingEnt) on ARM32 AAPCS
CHAR_ENDING_PAIRED_COUNT = 44     # indices 0..43 (44 paired endings)
CHAR_ENDING_SOLO_START = 44       # indices 44..69 (26 solo endings)
CHAR_ENDING_SOLO_END = 69
CHAR_ENDING_SENTINEL_INDEX = 70   # CHARACTER_ENDING_NONE sentinel

_VILLAGE_MAR_COORDS: tuple[tuple[int, str, int, int], ...] = (
    (1,  "CH01", 5,  4),
    (1,  "CH01", 11, 7),
    (4,  "CH04", 9,  5),
    (5,  "CH05", 3,  2),
    (7,  "CH06", 5,  2),
    (7,  "CH06", 16, 14),
    (9,  "CH08", 10,  12),
    (10, "CH09", 2,  3),
    (14, "CH13", 2,  2),
    (15, "CH14", 2,  15),
    (18, "CH17", 13, 2),
    (19, "CH18", 22, 14),
)

RELEASE_QUALIFICATION_STATUS = "alpha-only-not-distributable"
REMAINING_FOR_BETA_RC_PUBLISH: dict[str, list[str]] = {
    "M11_Beta_QA_and_LQA (#339)": [
        "Full Beta QA regression sweeps across all 3 difficulties and edge-case combat/AI/UI interactions",
        "Human native-speaker LQA and prose/terminology review across en, ja, and zh-Hans (TEST-I18N-LQA)",
        "Material subjective visual, portrait, audio, pacing, and UX playtest judgment by human testers",
    ],
    "M12_Release_Candidate (#340)": [
        "RC freeze verification across all four 32 MiB release profiles (primary, en-backup, ja-backup, zh-Hans-backup)",
        "Real GBA hardware / flashcart / multi-emulator compatibility and sustained-play stability checks",
        "Zero open P0/P1 Beta/RC defects with final reproducible RC candidate artifacts",
    ],
    "M13_Release_and_Packaging (#341)": [
        "Clean-room UPS/BPS release patch generation and verification against legally owned baserom.gba",
        "Final distribution bundle checksums, release notes, provenance/legal clearance, and publication",
    ],
}

INTEGRATION_DEFECTS_RESOLVED: list[dict[str, str]] = [
    {
        "id": "M10-DEFECT-001",
        "file": "examples/restoration-of-grado/providers/chapter_title.c",
        "summary": (
            "GetChapterTitleWM retained a stale M4 bound (<= GRADO_CHAPTER_CH12), causing CH-16 "
            "(index 17 == CHAPTER_E_17 -> NODE_NARUBE_RIVER) and CH-17 (index 18 == CHAPTER_E_18 -> "
            "NODE_NELERAS_PEAK) to fall through to vanilla GradoNative_GetChapterTitleWM and render "
            "vanilla skirmish banners 0x4C ('Narube River') / 0x4D ('Neleras Peak') on Chapter Intro "
            "and Chapter Status screens."
        ),
        "fix": "Extended GetChapterTitleWM guard to chapterData->chapterIndex <= GRADO_CHAPTER_CHFINAL.",
    },
    {
        "id": "M10-DEFECT-002",
        "file": "examples/restoration-of-grado/providers/chapterdata.c",
        "summary": (
            "All 7 M5/M6 scripted chests dispatched by grado_chest_dispatch.c (CH-14 (15,2), "
            "CH-15 (14,2), CH-16 (16,10), CH-17 (3,2)/(16,2)/(16,11), CH-18X (9,10)) and 9 M3-M6 "
            "visited villages lacked MapChange entries in GetChapterMapChangesPointer, causing "
            "GetMapChangeIdAt(x,y) to return -1 and leaving looted chests/villages visually unclosed."
        ),
        "fix": (
            "Added TileConfiguration1 empty-chest (0x0004) and closed-village (0x0080) MapChange tables "
            "for CH-05..CH-18X (preserving CH-16 fissure IDs 0 & 1) and wired them in GetChapterMapChangesPointer."
        ),
    },
    {
        "id": "M10-DEFECT-003",
        "file": "examples/restoration-of-grado/providers/chapterdata.c",
        "summary": (
            "sGradoCh13ChapterData..sGradoChFinalChapterData omitted .internalName, .mapEventDataId, "
            "and .gmapEventId (leaving NULL/0), breaking DebugToolsSelector_IsChapterAvailable() and "
            "ROMChapterData metadata inspection across all 8 late-campaign chapters."
        ),
        "fix": (
            "Populated .internalName ('GRADO_CH13'..'GRADO_CHFINAL'), .mapEventDataId, and .gmapEventId "
            "matching src/data/chapter_settings.json for all 8 chapters."
        ),
    },
    {
        "id": "M10-DEFECT-004",
        "file": "src/classchg-main.c",
        "summary": (
            "Make6C_PromotionMain omitted a return statement on its Proc_StartBlocking(ProcScr_PromoMain, proc) "
            "call. Under modern arm-none-eabi-gcc -O2, MakePromotionScreen inlined Make6C_PromotionMain, "
            "folded the undefined return value to NULL, and dropped child->pid/child->terrain writes — causing "
            "Amelia's Lv.10 trainee promotion during continuous target-ROM play to pass animId=-1 to "
            "InitMainMiniAnim, decompress banim_data[-1].script (0xFFFFFFFF) into gBanimScrLeft, and "
            "corrupt gPlaySt across EWRAM."
        ),
        "fix": "Returned Proc_StartBlocking(ProcScr_PromoMain, proc) explicitly in Make6C_PromotionMain.",
    },
    {
        "id": "M10-DEFECT-005",
        "file": "src/bmsave.c",
        "summary": (
            "WriteGameSavePackedUnit dereferenced unit->pCharacterData and unit->pClassData before "
            "checking if (NULL == unit->pCharacterData), and declared its fallback tmp_unit inside "
            "the inner if block. Under modern arm-none-eabi-gcc -O2 (-fdelete-null-pointer-checks), "
            "GCC eliminated the NULL guard completely, reading non-zero bytes from GBA BIOS address "
            "0x00000004 for all 48 empty blue unit slots and filling GameSaveBlock.units[3..50] with "
            "phantom corrupted units upon cold-reboot SRAM reload. Exposed directly by M10's true "
            "cold-reboot SRAM reload verification."
        ),
        "fix": (
            "Under #ifdef MODERN (preserving archival agbcc matching), check NULL == unit->pCharacterData "
            "before dereferencing, hoist tmp_unit to function scope, and guard SGM_SetCharacterKnown "
            "in WriteGameSave."
        ),
    },
]

_CHAPTER_MAP_SPECS: tuple[tuple[str, str, int, int], ...] = (
    ("00", "CH00", 0, 3),
    ("01", "CH01", 1, 6),
    ("02", "CH02_TMX", 2, 7),
    ("03", "CH03", 3, 7),
    ("04", "CH04", 4, 8),
    ("05", "CH05", 5, 8),
    ("05x", "CH05X", 6, 6),
    ("06", "CH06", 7, 8),
    ("07", "CH07", 8, 8),
    ("08", "CH08", 9, 9),
    ("09", "CH09", 10, 9),
    ("10", "CH10", 11, 9),
    ("11", "CH11", 12, 10),
    ("12", "CH12", 13, 10),
    ("13", "CH13", 14, 10),
    ("14", "CH14", 15, 10),
    ("15", "CH15", 16, 11),
    ("16", "CH16", 17, 11),
    ("17", "CH17", 18, 11),
    ("18", "CH18", 19, 12),
    ("18x", "CH18X", 20, 10),
    ("final", "CHFINAL", 21, 12),
)

_EXPECTED_RESERVED_SUPPORTS = [
    "SUP-004", "SUP-005", "SUP-018", "SUP-021", "SUP-022", "SUP-035", "SUP-045",
]

# Allowed intentional non-English-leakage Latin tokens in ja/zh-Hans (e.g., none in story prose;
# only control codes [..] are stripped before checking).
_LATIN_LEAK_RE = re.compile(r"[A-Za-z]{2,}")


class M10VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M10 Alpha qualification criterion fails."""


def _m10_tempdir(repo_root: Path, prefix: str) -> tempfile.TemporaryDirectory[str]:
    """Create a transient working directory under build/ when free space permits,
    or under an explicitly configured TMPDIR when the worktree volume is nearly full."""
    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    env_tmp = os.environ.get("TMPDIR")
    if env_tmp and Path(env_tmp).is_dir():
        try:
            if shutil.disk_usage(build_dir).free < 128 * 1024 * 1024:
                return tempfile.TemporaryDirectory(prefix=prefix, dir=env_tmp)
        except OSError:
            pass
    return tempfile.TemporaryDirectory(prefix=prefix, dir=build_dir)


def _m10_work_dir(repo_root: Path) -> Path:
    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    env_tmp = os.environ.get("TMPDIR")
    if env_tmp and Path(env_tmp).is_dir():
        try:
            if shutil.disk_usage(build_dir).free < 128 * 1024 * 1024:
                return Path(env_tmp)
        except OSError:
            pass
    return build_dir


def _load_py(name: str, rel_path: str, repo_root: Path):
    spec = importlib.util.spec_from_file_location(name, repo_root / rel_path)
    if spec is None or spec.loader is None:
        raise M10VerificationError(f"failed to load module {rel_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _eval_make_vars(repo_root: Path, vars_: Sequence[str], project: str, profile: str = "") -> dict[str, str]:
    body = "@true" + "".join(f"; printf '%s=%s\\n' '{v}' '$({v})'" for v in vars_)
    cmd = [
        "make", "--no-print-directory", "-s", "NODEP=1", "MODERN_DRY_RUN=1",
        f"FE8_PROJECT={project}",
        "--eval", f"print-grado-m10-vars:; {body}",
        "print-grado-m10-vars",
    ]
    if profile:
        cmd.append(f"FE8_PROJECT_PROFILE={profile}")
    cp = subprocess.run(cmd, cwd=repo_root, capture_output=True, text=True, check=False)
    if cp.returncode != 0:
        raise M10VerificationError(f"make evaluation failed for {project}/{profile}:\n{cp.stderr or cp.stdout}")
    out: dict[str, str] = {}
    for line in cp.stdout.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _load_terrain_constants(repo_root: Path) -> tuple[dict[str, int], dict[int, str]]:
    by_name: dict[str, int] = {}
    by_id: dict[int, str] = {}
    for rel in ("include/constants/terrains.h", "include/expansion_custom_terrain.h"):
        p = repo_root / rel
        if not p.is_file():
            continue
        src = p.read_text(encoding="utf-8")
        for m in re.finditer(r"\b(TERRAIN_[A-Z0-9_]+)\s*=\s*(0x[0-9a-fA-F]+|\d+)", src):
            name = m.group(1)
            val = int(m.group(2), 0)
            by_name[name] = val
            if name not in {"TERRAIN_COUNT", "TERRAIN_MAX"}:
                by_id.setdefault(val, name)
    if not by_name:
        raise M10VerificationError("failed to parse TERRAIN_* constants from include/constants/terrains.h")
    return by_name, by_id


def _load_tileconfig_terrains(
    repo_root: Path,
    config_num: int,
    terrain_by_name: dict[str, int],
) -> bytes:
    src_s = repo_root / f"graphics/map/grado/TileConfiguration{config_num}.S"
    if not src_s.is_file():
        src_s = repo_root / f"graphics/map/TileConfiguration{config_num}.S"
    if not src_s.is_file():
        raise M10VerificationError(f"missing {src_s}")
    values: list[int] = []
    for raw_line in src_s.read_text(encoding="utf-8").splitlines():
        line = raw_line.split("@", 1)[0].strip()
        if not line.startswith(".byte"):
            continue
        for tok in line[len(".byte") :].split(","):
            name = tok.strip()
            if not name:
                continue
            values.append(terrain_by_name[name] if name in terrain_by_name else int(name, 0))
    if len(values) != 1024:
        raise M10VerificationError(f"{src_s} yielded {len(values)} terrain entries (expected 1024)")
    return bytes(values)


def _load_chapter_tileconfig_numbers(repo_root: Path) -> dict[str, int]:
    """Parse real tileConfigId per chapter from providers/chapterdata.c and resolve
    each asset table slot to its TileConfigurationN number via src/data/data_8B363C.c."""
    def _pick(rel: str) -> Path:
        cand = repo_root / rel
        return cand if cand.exists() else REPO_ROOT / rel

    asset_src = _pick("src/data/data_8B363C.c").read_text(encoding="utf-8")
    tbl_m = re.search(
        r"gChapterDataAssetTable\s*\[\s*\]\s*=\s*\{(.*?)\};",
        asset_src,
        re.S,
    )
    if not tbl_m:
        raise M10VerificationError("unable to locate gChapterDataAssetTable in src/data/data_8B363C.c")
    asset_body = re.sub(r"/\*.*?\*/", " ", tbl_m.group(1), flags=re.S)
    asset_body = re.sub(r"//[^\n]*", " ", asset_body)
    asset_entries = [tok.strip() for tok in asset_body.split(",") if tok.strip()]
    slot_to_tc_num: dict[int, int] = {}
    for idx, sym in enumerate(asset_entries):
        m_tc = re.fullmatch(r"TileConfiguration(\d+)", sym)
        if m_tc:
            slot_to_tc_num[idx] = int(m_tc.group(1))

    chdata_src = _pick("examples/restoration-of-grado/providers/chapterdata.c").read_text(encoding="utf-8")
    chdata_clean = re.sub(r"/\*.*?\*/", " ", chdata_src, flags=re.S)
    chdata_clean = re.sub(r"//[^\n]*", " ", chdata_clean)
    ch_to_tc: dict[str, int] = {}
    for m_ch in re.finditer(
        r'\.internalName\s*=\s*"(GRADO_CH[0-9A-Z]+)".*?\.tileConfigId\s*=\s*(0x[0-9a-fA-F]+|\d+)',
        chdata_clean,
        re.S,
    ):
        internal_name = m_ch.group(1)
        tc_slot = int(m_ch.group(2), 0)
        if tc_slot not in slot_to_tc_num:
            raise M10VerificationError(
                f"{internal_name}: tileConfigId {tc_slot} does not map to a TileConfigurationN entry"
            )
        ch_to_tc[internal_name] = slot_to_tc_num[tc_slot]
    return ch_to_tc


def _load_movecost_and_class_tables(
    repo_root: Path,
) -> tuple[dict[str, dict[str, int]], dict[str, str], dict[str, str], dict[str, str]]:
    mc_doc = json.loads((repo_root / "src/data/movecost.json").read_text(encoding="utf-8"))
    movecost_by_sym: dict[str, dict[str, int]] = {}
    for prof in mc_doc["profiles"]:
        for weather in ("normal", "rain", "snow"):
            entry = prof.get(weather)
            if isinstance(entry, dict) and "symbol" in entry and "values" in entry:
                movecost_by_sym[entry["symbol"]] = {
                    str(k): int(v) for k, v in entry["values"].items()
                }

    ct_path = repo_root / "examples/restoration-of-grado/data/custom_terrains.json"
    if ct_path.is_file():
        ct_doc = json.loads(ct_path.read_text(encoding="utf-8"))
        for entry in ct_doc.get("terrains", []):
            sym = str(entry["symbol"])
            for weather, suffix in (("normal", "Normal"), ("rain", "Rain"), ("snow", "Snow")):
                for prof_name, cost_val in entry.get("move_costs", {}).get(weather, {}).items():
                    if prof_name == "DemonKing":
                        mc_sym = "TerrainTable_MovCost_DemonKing"
                    elif prof_name == "Ballista":
                        mc_sym = "TerrainMoveCost_Ballista"
                    else:
                        mc_sym = f"TerrainTable_MovCost_{prof_name}{suffix}"
                    if mc_sym in movecost_by_sym:
                        movecost_by_sym[mc_sym][sym] = int(cost_val)

    classes_doc = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))
    class_to_movecost_sym: dict[str, str] = {}
    for cls in classes_doc["classes"]:
        tbl = cls.get("movCostTable")
        if cls.get("class") and isinstance(tbl, list) and tbl:
            class_to_movecost_sym[cls["class"]] = tbl[0]

    chars_doc = json.loads(
        (repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8")
    )
    char_to_default_class: dict[str, str] = {}
    for row in chars_doc["characters"]:
        if row.get("character") and row.get("defaultClass"):
            char_to_default_class[row["character"]] = row["defaultClass"]

    roster_src = (
        repo_root / "examples/restoration-of-grado/include/grado_roster.h"
    ).read_text(encoding="utf-8")
    grado_char_alias: dict[str, str] = {
        m.group(1): m.group(2)
        for m in re.finditer(r"\b(GRADO_CHAR_\w+)\s*=\s*(CHARACTER_\w+)", roster_src)
    }
    return movecost_by_sym, class_to_movecost_sym, char_to_default_class, grado_char_alias


def _extract_deploy_slots(c_source: str, array_name: str) -> list[tuple[str, str, int, int]]:
    """Extract (charIndex, classIndex, xPosition, yPosition) from a UnitDefinition[] initializer
    using brace-depth parsing so nested .items = { ... } initializers are handled safely."""
    stripped = re.sub(r"/\*.*?\*/", " ", c_source, flags=re.S)
    stripped = re.sub(r"//[^\n]*", " ", stripped)
    m_arr = re.search(rf"\b{re.escape(array_name)}\s*\[\s*\]\s*=\s*\{{", stripped)
    if not m_arr:
        raise M10VerificationError(f"missing deploy array {array_name}")
    idx = m_arr.end()
    depth = 1
    entry_start: int | None = None
    slots: list[tuple[str, str, int, int]] = []
    x_re = re.compile(r"\.xPosition\s*=\s*(-?(?:0[xX][0-9a-fA-F]+|\d+))")
    y_re = re.compile(r"\.yPosition\s*=\s*(-?(?:0[xX][0-9a-fA-F]+|\d+))")
    char_re = re.compile(r"\.charIndex\s*=\s*([A-Z0-9_]+)")
    cls_re = re.compile(r"\.classIndex\s*=\s*([A-Z0-9_]+)")
    while idx < len(stripped) and depth > 0:
        ch = stripped[idx]
        if ch == "{":
            if depth == 1:
                entry_start = idx + 1
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 1 and entry_start is not None:
                body = stripped[entry_start:idx]
                xm = x_re.search(body)
                ym = y_re.search(body)
                if xm is not None or ym is not None:
                    if xm is None or ym is None:
                        raise M10VerificationError(
                            f"{array_name}: UnitDefinition entry missing xPosition or yPosition"
                        )
                    chm = char_re.search(body)
                    clm = cls_re.search(body)
                    slots.append((
                        chm.group(1) if chm else "",
                        clm.group(1) if clm else "",
                        int(xm.group(1), 0),
                        int(ym.group(1), 0),
                    ))
                entry_start = None
        idx += 1
    return slots


def check_m10_map_deploy_walkability(
    repo_root: Path = REPO_ROOT,
    *,
    layout_dir: Path | None = None,
    tmx_ch02: Path | None = None,
    src_dir: Path | None = None,
) -> dict[str, int]:
    """Verify all 22 Grado chapter maps (including CH-02 TMX tile layer) resolve every
    deployed unit's real terrain via its chapter TileConfiguration and have finite
    class movement cost (0 < cost < 255) in src/data/movecost.json."""
    repo_root = repo_root.resolve()
    actual_src_dir = (src_dir if src_dir is not None else repo_root / "examples/restoration-of-grado/src").resolve()
    actual_layout_dir = (layout_dir if layout_dir is not None else repo_root / "graphics/map/layout/grado").resolve()
    actual_tmx_ch02 = (
        tmx_ch02 if tmx_ch02 is not None else repo_root / "examples/restoration-of-grado/assets/maps/CH02.tmx"
    ).resolve()

    terrain_by_name, terrain_by_id = _load_terrain_constants(repo_root)
    ch_to_tc_num = _load_chapter_tileconfig_numbers(repo_root)
    movecost_by_sym, class_to_mc_sym, char_to_def_cls, grado_char_alias = _load_movecost_and_class_tables(repo_root)
    tc_cache: dict[int, bytes] = {}

    maps_verified = 0
    deploy_slots_verified = 0

    for suffix, map_name, _ch_idx, min_deploy in _CHAPTER_MAP_SPECS:
        internal_name = f"GRADO_CH{suffix.upper()}"
        if internal_name not in ch_to_tc_num:
            raise M10VerificationError(f"missing tileConfigId for {internal_name} in providers/chapterdata.c")
        tc_num = ch_to_tc_num[internal_name]
        if tc_num not in tc_cache:
            tc_cache[tc_num] = _load_tileconfig_terrains(repo_root, tc_num, terrain_by_name)
        tc = tc_cache[tc_num]

        ch_src = (actual_src_dir / f"ch{suffix}_events.c").read_text(encoding="utf-8")
        eg = re.search(r"struct ChapterEventGroup\s+gGradoCh\w+Events\s*=\s*\{(.*?)\};", ch_src, re.S)
        if not eg:
            raise M10VerificationError(f"missing ChapterEventGroup in ch{suffix}_events.c")
        pu_norm = re.search(r"\.playerUnitsInNormal\s*=\s*(\w+)", eg.group(1))
        pu_hard = re.search(r"\.playerUnitsInHard\s*=\s*(\w+)", eg.group(1))
        if not pu_norm:
            raise M10VerificationError(f"missing playerUnitsInNormal in ch{suffix}_events.c")

        array_names = [pu_norm.group(1)]
        if pu_hard and pu_hard.group(1) not in array_names:
            array_names.append(pu_hard.group(1))

        if map_name == "CH02_TMX":
            if not actual_tmx_ch02.is_file():
                raise M10VerificationError(f"missing CH-02 TMX map: {actual_tmx_ch02}")
            try:
                w, h, tmx_vals = parse_tmx(actual_tmx_ch02)
            except TmxError as exc:
                raise M10VerificationError(f"CH-02 TMX parse failed ({actual_tmx_ch02}): {exc}") from exc
            base_tiles = list(tmx_vals)
        else:
            mj_p = actual_layout_dir / f"{map_name}.json"
            mar_p = actual_layout_dir / f"{map_name}.mar"
            if not mj_p.is_file() or not mar_p.is_file():
                raise M10VerificationError(f"missing map artifacts for {map_name}: {mj_p} / {mar_p}")
            mj = json.loads(mj_p.read_text(encoding="utf-8"))
            w, h = int(mj["width"]), int(mj["height"])
            raw = mar_p.read_bytes()
            if len(raw) != w * h * 2:
                raise M10VerificationError(f"{map_name}.mar size mismatch: {len(raw)} != {w * h * 2}")
            # scripts/mar_to_map.py shifts each MAR u16 right by 3 into gBmMapBaseTiles;
            # GBA RefreshTerrainBmMap indexes TileConfiguration by (base_tile >> 2) & 0x3FF.
            base_tiles = [v >> 3 for v in struct.unpack(f"<{w * h}H", raw)]

        for arr_name in array_names:
            slots = _extract_deploy_slots(ch_src, arr_name)
            coords = [(x, y) for _, _, x, y in slots]
            if len(slots) < min_deploy or len(set(coords)) != len(coords):
                raise M10VerificationError(
                    f"CH-{suffix.upper()} ({arr_name}): invalid deploy slots {coords} (min {min_deploy})"
                )
            for char_tok, class_tok, x, y in slots:
                if not (0 <= x < w and 0 <= y < h):
                    raise M10VerificationError(
                        f"CH-{suffix.upper()} ({arr_name}): deploy ({x},{y}) out of {w}x{h} bounds"
                    )
                cls_name = class_tok
                if not cls_name or cls_name == "0":
                    resolved_char = grado_char_alias.get(char_tok, char_tok)
                    cls_name = char_to_def_cls.get(resolved_char, "")
                if cls_name not in class_to_mc_sym:
                    raise M10VerificationError(
                        f"CH-{suffix.upper()} ({arr_name}): unable to resolve movement-cost class "
                        f"for char={char_tok!r} class={class_tok!r}"
                    )
                base_tile = base_tiles[y * w + x]
                metatile_idx = (base_tile >> 2) & 0x3FF
                terrain_id = tc[metatile_idx]
                terrain_name = terrain_by_id.get(terrain_id)
                if terrain_name is None:
                    raise M10VerificationError(
                        f"CH-{suffix.upper()} ({arr_name}): unknown terrain ID 0x{terrain_id:02X} "
                        f"at ({x},{y}) metatile 0x{base_tile:04X}"
                    )
                mc_sym = class_to_mc_sym[cls_name]
                cost = movecost_by_sym[mc_sym].get(terrain_name, -1)
                if cost <= 0 or cost >= 255:
                    raise M10VerificationError(
                        f"CH-{suffix.upper()} ({arr_name}): deploy slot ({x},{y}) for {cls_name} "
                        f"lands on impassable terrain {terrain_name} (base_tile=0x{base_tile:04X}, "
                        f"metatile={metatile_idx}, movecost={cost}, table={mc_sym})"
                    )
            if arr_name == pu_norm.group(1):
                deploy_slots_verified += len(slots)
        maps_verified += 1

    if maps_verified != 22:
        raise M10VerificationError(f"expected 22 chapter maps, got {maps_verified}")
    return {
        "chapter_maps_verified": maps_verified,
        "deploy_slots_verified": deploy_slots_verified,
    }


def check_m10_integrated_assets_and_catalog(
    repo_root: Path = REPO_ROOT,
    *,
    layout_dir: Path | None = None,
    tmx_ch02: Path | None = None,
    src_dir: Path | None = None,
) -> dict[str, Any]:
    """Verify all 22 chapter maps & deploy walkability, 27 authored portraits,
    1,003+ trilingual segments, 0 CJK missing glyphs, 0 English leakage in ja/zh-Hans,
    44/44 reciprocal support chains (132 scenes), 74/74 ending scenes, 7 reserved
    support IDs absent, and 3,009+ native C render probes!"""
    repo_root = repo_root.resolve()

    # 1. Verify all 22 chapter maps and class-specific terrain walkability (including CH-02 TMX!)
    map_walk = check_m10_map_deploy_walkability(
        repo_root,
        layout_dir=layout_dir,
        tmx_ch02=tmx_ch02,
        src_dir=src_dir,
    )
    maps_verified = map_walk["chapter_maps_verified"]
    deploy_slots_verified = map_walk["deploy_slots_verified"]

    # 2. Verify all authored portraits under graphics/portraits/grado/
    portrait_root = repo_root / "graphics/portraits/grado"
    if not portrait_root.is_dir():
        raise M10VerificationError(f"missing authored portraits dir: {portrait_root}")
    portrait_dirs = sorted(p for p in portrait_root.iterdir() if p.is_dir())
    if len(portrait_dirs) < 27:
        raise M10VerificationError(f"expected >= 27 authored portrait packages, got {len(portrait_dirs)}")
    for pdir in portrait_dirs:
        pngs = list(pdir.glob("*.png"))
        pals = list(pdir.glob("*.pal"))
        meta = pdir / "metadata.json"
        if not pngs or not pals or not meta.is_file():
            raise M10VerificationError(f"incomplete portrait package {pdir.name}: png={len(pngs)} pal={len(pals)} meta={meta.is_file()}")

    # 3. Validate all 1,003+ trilingual narrative segments via text/adapter.py
    tdir = repo_root / "examples/restoration-of-grado/text"
    adapter = _load_py("grado_text_adapter", "examples/restoration-of-grado/text/adapter.py", repo_root)
    validated = adapter.validate_grado_bindings(tdir, repo_root=repo_root)
    bdoc = validated["bindings"]
    cats = validated["catalogs"]
    segs = bdoc["segments"]
    if len(segs) < 1003:
        raise M10VerificationError(f"expected >= 1003 narrative segments, got {len(segs)}")

    # Verify zero English/Latin leakage and zero fallback copies in ja / zh-Hans across ALL segments!
    leakage_errors: list[str] = []
    for s in segs:
        sid = s["segment_id"]
        en_raw = cats["en"][sid]
        for loc in ("ja", "zh-Hans"):
            raw = cats[loc][sid]
            visible = re.sub(r"\[[^\]]+\]", "", raw).strip()
            if not visible:
                leakage_errors.append(f"{loc}:{sid}: empty visible payload")
            elif raw == en_raw:
                leakage_errors.append(f"{loc}:{sid}: exact English fallback copy")
            elif _LATIN_LEAK_RE.search(visible):
                leakage_errors.append(f"{loc}:{sid}: Latin leakage in {visible!r}")
    if leakage_errors:
        raise M10VerificationError(f"trilingual leakage/fallback defects ({len(leakage_errors)}): {leakage_errors[:5]}")

    # 4. Verify 44/44 reciprocal support chains (132 scenes), 74/74 ending scenes, and 7 reserved IDs absent
    m7 = _load_py("grado_verify_m7", "examples/restoration-of-grado/m7/verify_m7_slice.py", repo_root)
    sup_graph = m7.check_support_graph(repo_root)
    sup_pol = m7.check_support_policy_and_reserved(repo_root)
    if sup_graph["reciprocal_pairs"] != 44 or sup_pol["conversations"] != 132:
        raise M10VerificationError(f"support graph/policy mismatch: {sup_graph} / {sup_pol}")
    if sup_pol["reserved_verified"] != len(_EXPECTED_RESERVED_SUPPORTS):
        raise M10VerificationError(f"reserved support count mismatch: {sup_pol}")
    if sup_pol["solo_endings"] != 26 or sup_pol["paired_endings"] != 44:
        raise M10VerificationError(f"ending scene counts mismatch: {sup_pol}")

    # 5. Native C render probe across ALL 3,009+ trilingual records (0 missing CJK glyphs, <= 240px)
    m0b = _load_py("grado_m0b_qualify", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
    probe = m0b.check_native_render_probe(repo_root)
    if probe["probed_records"] < 3009:
        raise M10VerificationError(f"expected >= 3009 native render probes, got {probe['probed_records']}")
    if probe["max_measured_px"] > 240:
        raise M10VerificationError(f"native render probe overflow: {probe['max_measured_px']}px > 240px")

    return {
        "status": "ok",
        "release_qualification_status": RELEASE_QUALIFICATION_STATUS,
        "chapter_maps_verified": maps_verified,
        "deploy_slots_verified": deploy_slots_verified,
        "authored_portraits_verified": len(portrait_dirs),
        "narrative_segments_verified": len(segs),
        "locales_verified": ["en", "ja", "zh-Hans"],
        "untranslated_leakage_count": 0,
        "missing_cjk_glyphs": 0,
        "support_owners": sup_graph["owners"],
        "support_chains_reciprocal": sup_graph["reciprocal_pairs"],
        "support_conversations": sup_pol["conversations"],
        "reserved_support_ids_absent": list(_EXPECTED_RESERVED_SUPPORTS),
        "ending_scenes_national": 4,
        "ending_scenes_solo": sup_pol["solo_endings"],
        "ending_scenes_paired": sup_pol["paired_endings"],
        "ending_scenes_total": 4 + sup_pol["solo_endings"] + sup_pol["paired_endings"],
        "render_probe": probe,
    }


def check_m10_native(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Compile & execute test_m10_playable_alpha.c against ALL real integrated production C sources."""
    repo_root = repo_root.resolve()
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M10VerificationError("host C compiler not found")

    with _m10_tempdir(repo_root, "grado_m10_native_") as td_str:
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
            raise M10VerificationError(f"textprocess failed:\n{cp_txt.stderr}")

        for tbl in ("supports", "characters", "movecost", "terrainstats"):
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
                raise M10VerificationError(f"generated_data {tbl} failed:\n{cp_gen.stderr}")

        (inc_dir / "src/data/chapter_settings.h").write_text(
            "struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {};\n",
            encoding="ascii",
        )
        (inc_dir / "grado_m10_generated_tables.inc").write_text(
            '#include "data_supports.c"\n#include "data_characters.c"\n',
            encoding="ascii",
        )
        terrain_by_name, _ = _load_terrain_constants(repo_root)
        ch_to_tc_num = _load_chapter_tileconfig_numbers(repo_root)
        tc_bytes_cache: dict[int, bytes] = {}
        for tc_num in sorted(set(ch_to_tc_num.values())):
            tc_bytes_cache[tc_num] = _load_tileconfig_terrains(repo_root, tc_num, terrain_by_name)
        tc_num_list = sorted(tc_bytes_cache)
        tc_num_to_slot = {n: i for i, n in enumerate(tc_num_list)}
        ch_tc_slots: list[int] = []
        for suffix, _map_name, _ch_idx, _min_deploy in _CHAPTER_MAP_SPECS:
            tc_num = ch_to_tc_num[f"GRADO_CH{suffix.upper()}"]
            ch_tc_slots.append(tc_num_to_slot[tc_num])
        village_rows: list[str] = []
        layout_dir = repo_root / "graphics/map/layout/grado"
        for v_ch, v_map, vx, vy in _VILLAGE_MAR_COORDS:
            vmj = json.loads((layout_dir / f"{v_map}.json").read_text(encoding="utf-8"))
            vw, vh = int(vmj["width"]), int(vmj["height"])
            vraw = (layout_dir / f"{v_map}.mar").read_bytes()
            if len(vraw) != vw * vh * 2 or not (0 <= vx < vw and 0 <= vy < vh):
                raise M10VerificationError(f"invalid village coordinate ({vx},{vy}) in {v_map}.mar")
            v_mar = struct.unpack_from("<H", vraw, (vy * vw + vx) * 2)[0]
            v_base = v_mar >> 3
            village_rows.append(f"    {{ {v_ch}, {vx}, {vy}, 0x{v_base:04X}u }}")
        tc1_lines = [
            f"static const u8 kGradoAllTileConfigTerrains[{len(tc_num_list)}][1024] = {{",
        ]
        for tc_num in tc_num_list:
            tbytes = tc_bytes_cache[tc_num]
            tc1_lines.append("    {")
            for i in range(0, 1024, 16):
                tc1_lines.append("        " + ", ".join(str(b) for b in tbytes[i : i + 16]) + ",")
            tc1_lines.append("    },")
        tc1_lines.extend([
            "};",
            f"static const u8 kGradoChapterTileConfigSlot[22] = {{ {', '.join(str(s) for s in ch_tc_slots)} }};",
            f"static const u8 kGradoChapterTileConfigNum[22] = {{ {', '.join(str(ch_to_tc_num[f'GRADO_CH{s.upper()}']) for s, _, _, _ in _CHAPTER_MAP_SPECS)} }};",
            "struct GradoVillageMarTile { u8 chapterIndex; s8 x; s8 y; u16 baseTile; };",
            "static const struct GradoVillageMarTile kGradoVillageMarTiles[] = {",
            ",\n".join(village_rows),
            "};",
            f"static const int kGradoVillageMarTileCount = {len(village_rows)};",
            "",
        ])
        (inc_dir / "grado_m10_tileconfig1.inc").write_text("\n".join(tc1_lines), encoding="ascii")
        host_prelude = inc_dir / "grado_m10_host_prelude.h"
        host_prelude.write_text(
            '#include "global.h"\n#undef CONST_DATA\n#define CONST_DATA\n',
            encoding="ascii",
        )

        classes_doc = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))
        banim_syms = sorted({row["battleAnim"] for row in classes_doc["classes"] if row.get("battleAnim")})
        banim_stub = td / "banimconf_host_stub.c"
        banim_stub.write_text(
            '#include "global.h"\n#include "ekrbattle.h"\n'
            + "\n".join(f"CONST_DATA struct BattleAnimDef {sym}[1] = {{ {{ 0 }} }};" for sym in banim_syms)
            + "\n",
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
        bwl_w = td / "bmsave_bwl_host.c"
        bwl_w.write_text(
            '#include "global.h"\n'
            '#include "bmunit.h"\n'
            '#undef UNIT_CHAR_ID\n'
            '#define UNIT_CHAR_ID(aUnit) (((aUnit) != NULL && (aUnit)->pCharacterData != NULL) ? (aUnit)->pCharacterData->number : 0)\n'
            '#include "src/bmsave-bwl.c"\n',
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
            repo_root / "examples/restoration-of-grado/m10/test_m10_playable_alpha.c",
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
            bwl_w,
            repo_root / "src/bmsave-lib.c",
            repo_root / "examples/restoration-of-grado/src/native_flags.c",
            repo_root / "examples/restoration-of-grado/src/grado_chest_dispatch.c",
            repo_root / "examples/restoration-of-grado/providers/chapterdata.c",
            repo_root / "examples/restoration-of-grado/providers/chapter_title.c",
            repo_root / "examples/restoration-of-grado/providers/bmdifficulty.c",
            repo_root / "examples/restoration-of-grado/providers/bmmenu.c",
            repo_root / "examples/restoration-of-grado/providers/worldmap_path.c",
            repo_root / "examples/restoration-of-grado/providers/data_battlequotes.c",
            repo_root / "examples/restoration-of-grado/providers/data_event_trigger.c",
            repo_root / "examples/restoration-of-grado/providers/ending_details.c",
            repo_root / "src/bmreliance.c",
            repo_root / "src/bmreliance-data.c",
            repo_root / "src/bmitem.c",
            repo_root / "src/data_items.c",
            repo_root / "src/data_itembonus.c",
            repo_root / "src/data_itemuse.c",
            repo_root / "src/data_classes.c",
            repo_root / "src/data_terrains.c",
            repo_root / "src/expansion_custom_terrain.c",
            repo_root / "examples/restoration-of-grado/providers/expansion_custom_terrain_data.c",
            repo_root / "src/bmtrick.c",
            repo_root / "src/bmudisp.c",
            gen_dir / "data_movecost.c",
            gen_dir / "data_terrainstats.c",
            banim_stub,
            repo_root / "src/data_banimconfunk.c",
            repo_root / "src/sysutil.c",
            gen_dir / "msg_data.c",
        ]

        objs: list[str] = []
        for idx, src in enumerate(sources):
            obj = td / f"o{idx}.o"
            cp_c = subprocess.run(
                common + ["-c", str(src), "-o", str(obj)],
                cwd=repo_root,
                capture_output=True,
                text=True,
                check=False,
            )
            if cp_c.returncode != 0:
                raise M10VerificationError(f"M10 host compile failed for {src.name}:\n{cp_c.stderr}")
            objs.append(str(obj))

        bin_path = td / "test_m10_playable_alpha"
        cp_l = subprocess.run(
            common + objs + [
                "-Wl,--gc-sections",
                "-Wl,--wrap=SramOffsetToAddr",
                "-Wl,--wrap=SramAddrToOffset",
                "-Wl,--wrap=GetAvailableTileEventCommand",
                "-o", str(bin_path),
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_l.returncode != 0:
            raise M10VerificationError(f"M10 host link failed:\n{cp_l.stderr}")

        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M10VerificationError(
                f"M10 native C Alpha suite failed (exit {cp_r.returncode}):\n{cp_r.stderr or cp_r.stdout}"
            )
        res = json.loads(cp_r.stdout.strip())
        if (
            res.get("status") != "ok"
            or len(res.get("chapters", [])) != 22
            or res["path_a_full_22_chapters"]["playable_roster_recruited"] != 26
            or res["path_a_full_22_chapters"]["ch18_gold"] != 42300
            or res["path_a_full_22_chapters"]["final_gold"] != 43800
            or res["path_a_full_22_chapters"].get("villages_closed_via_event") != 12
            or res["path_a_full_22_chapters"].get("village_closure_neg_controls_passed", 0) < 5
            or res["path_b_20_chapters_retreat_matrix"]["chapters_cleared"] != 20
            or res["path_b_20_chapters_retreat_matrix"]["final_gold"] != 41300
            or not res["path_b_20_chapters_retreat_matrix"].get("bwl_sram_roundtrip_verified")
            or not res["path_b_20_chapters_retreat_matrix"].get("bwl_sram_zero_neg_control")
            or not res["path_b_20_chapters_retreat_matrix"].get("amelia_gameover_via_defeat_talk")
            or not res["path_b_20_chapters_retreat_matrix"].get("defeat_talk_non_lord_neg_control")
            or res["path_c_four_directions"]["directions_verified"] != 4
            or res.get("production_trigger_clears") != 50
            or res.get("trigger_negative_controls_passed", 0) < 55
            or res.get("support_chains_verified") != 44
            or res.get("ending_scenes_total") != 74
            or res.get("compiled_gold_reward_paths_verified") != 38
            or not res.get("transitive_double_pay_neg_control_passed")
            or res.get("midmap_enemy_focus_events_verified") != 6
            or res.get("chapter_destpos_markers_verified") != 22
            or not res.get("chapter_destpos_neg_control_passed")
            or res.get("defeat_talk_playable_matrix_verified") != 26 * 22
            or res.get("defeat_talk_named_officers_verified") != 2
            or not res.get("defeat_talk_neg_control_passed")
            or res.get("returning_join_chapters_verified") != 6
            or res.get("returning_join_skip_chapters_verified") != 6
            or res.get("returning_join_allies_verified") != 13
            or res.get("returning_join_neg_controls_passed") != 3
            or res.get("reinforce_warn_checks_verified") != 35
            or res.get("reinforce_warn_neg_controls_verified") != 12
            or res.get("opening_map_sprites_chapters_verified") != 22
            or res.get("visible_cursor_sites_verified") != 16
            or res.get("visible_cursor_neg_controls_verified") != 8
            or res.get("recruit_join_bgm_scripts_verified") != 18
            or res.get("recruit_join_bgm_allies_verified") != 23
            or res.get("recruit_join_bgm_neg_controls_verified") != 15
            or res.get("hidden_treasure_opening_hints_verified") != 1
            or res.get("hidden_treasure_opening_hint_neg_controls_verified") != 2
        ):
            raise M10VerificationError(f"M10 native C Alpha results failed contract assertions: {res}")

        res["integration_defects_resolved"] = INTEGRATION_DEFECTS_RESOLVED
        res["open_alpha_blockers"] = 0
        res["remaining_for_beta_rc_publish"] = REMAINING_FOR_BETA_RC_PUBLISH
        return res


def _read_compiled_save_compat_epoch(
    rom_bytes: bytes,
    syms: dict[str, tuple[int, int]],
    *,
    expect_epoch: int,
    rom_path: Path,
    elf_path: Path,
) -> int:
    """Read gGradoCompiledSaveCompatEpoch directly from the linked ROM bytes with strict
    symbol presence, u16 size, and ROM-bounds validation — never falling back to expect_epoch."""
    sym = syms.get("gGradoCompiledSaveCompatEpoch")
    if sym is None:
        raise M10VerificationError(
            f"{elf_path}: missing required gGradoCompiledSaveCompatEpoch symbol"
        )
    epoch_addr, epoch_size = sym
    if epoch_size != 2:
        raise M10VerificationError(
            f"{elf_path}: gGradoCompiledSaveCompatEpoch has unexpected size {epoch_size} (expected 2)"
        )
    epoch_off = epoch_addr - 0x08000000
    if not (0 <= epoch_off and epoch_off + epoch_size <= len(rom_bytes)):
        raise M10VerificationError(
            f"{rom_path}: gGradoCompiledSaveCompatEpoch address 0x{epoch_addr:08X} out of ROM bounds "
            f"(rom_size={len(rom_bytes)})"
        )
    compiled_epoch = struct.unpack_from("<H", rom_bytes, epoch_off)[0]
    if compiled_epoch != expect_epoch:
        raise M10VerificationError(
            f"{rom_path}: compiled save compat epoch {compiled_epoch} != expected {expect_epoch}"
        )
    return compiled_epoch


def _verify_profile_rom_metadata(
    rom_path: Path,
    *,
    expect_profile: str,
    expect_project: str = "restoration-of-grado",
    config_preset: str = "release",
    abi: str = "aapcs",
    repo_root: Path = REPO_ROOT,
) -> tuple[Any, dict[str, Any]]:
    """Bind a built ROM's GBA cartridge header AND embedded ExpansionMetadata record
    (locales, default locale, ABI, config_preset, config_fingerprint, size, title,
    game/maker/revision) strictly to the expected project/profile build identity."""
    try:
        identity = load_identity(
            repo_root / "config.mk",
            config_preset=config_preset,
            abi=abi,
            rom_size=None,
            project=expect_project,
            project_profile=expect_profile,
            repo_root=repo_root,
        )
    except ConfigError as exc:
        raise M10VerificationError(
            f"failed to resolve expected identity for {expect_project}/{expect_profile}: {exc}"
        ) from exc

    expected_meta = identity.to_dict()
    # build_commit reflects the commit that built the ROM; keep all profile/locale/ABI/config fields strict.
    expected_meta.pop("build_commit", None)
    try:
        hdr_facts = verify_rom_header(
            rom_path,
            expected_size=identity.rom_size_bytes,
            expected_title=identity.rom_title,
            expected_game_code=identity.rom_game_code,
            expected_maker_code=identity.rom_maker_code,
            expected_revision=identity.rom_revision,
            expected_metadata=expected_meta,
        )
    except (RomHeaderError, ExpansionMetadataError) as exc:
        raise M10VerificationError(
            f"{rom_path} (expected profile {expect_profile!r}): header/metadata verification failed: {exc}"
        ) from exc
    return identity, hdr_facts


def _inspect_built_artifact(
    rom_path: Path,
    elf_path: Path,
    *,
    expect_profile: str,
    expect_project: str = "restoration-of-grado",
    config_preset: str = "release",
    abi: str = "aapcs",
    expect_rom_bytes: int,
    expect_epoch: int,
    expect_title: str | None,
    expect_locale_bank: bool,
    repo_root: Path,
) -> dict[str, Any]:
    if not rom_path.is_file() or not elf_path.is_file():
        raise M10VerificationError(f"missing built ROM or ELF: {rom_path} / {elf_path}")

    rom_size = rom_path.stat().st_size
    if rom_size != expect_rom_bytes:
        raise M10VerificationError(f"{rom_path}: expected {expect_rom_bytes} bytes, got {rom_size}")

    identity, hdr_facts = _verify_profile_rom_metadata(
        rom_path,
        expect_profile=expect_profile,
        expect_project=expect_project,
        config_preset=config_preset,
        abi=abi,
        repo_root=repo_root,
    )
    if identity.rom_size_bytes != expect_rom_bytes:
        raise M10VerificationError(
            f"profile {expect_profile!r}: resolved rom_size_bytes {identity.rom_size_bytes} != expected {expect_rom_bytes}"
        )
    if identity.save_compat_epoch != expect_epoch:
        raise M10VerificationError(
            f"profile {expect_profile!r}: resolved save_compat_epoch {identity.save_compat_epoch} != expected {expect_epoch}"
        )
    if expect_title is not None and identity.rom_title != expect_title:
        raise M10VerificationError(
            f"profile {expect_profile!r}: resolved rom_title {identity.rom_title!r} != expected {expect_title!r}"
        )

    readelf = shutil.which("arm-none-eabi-readelf") or shutil.which("readelf")
    nm = shutil.which("arm-none-eabi-nm") or shutil.which("nm")
    objcopy = shutil.which("arm-none-eabi-objcopy")
    if not readelf or not nm or not objcopy:
        raise M10VerificationError(
            "arm-none-eabi-readelf, arm-none-eabi-nm, and arm-none-eabi-objcopy are required "
            "for ELF/ROM binding and budget inspection"
        )

    m0b = _load_py("grado_m0b_qualify", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
    rom_bytes = rom_path.read_bytes()
    try:
        m0b.verify_elf_rom_binding(
            rom_path,
            elf_path,
            objcopy=objcopy,
            rom_bytes=rom_bytes,
            label=f"{expect_profile} ({rom_path.name})",
            work_dir=_m10_work_dir(repo_root),
        )
    except m0b.M0bQualificationError as exc:
        raise M10VerificationError(str(exc)) from exc

    sections = m0b._read_elf_sections(elf_path, readelf)
    syms = m0b._read_elf_symbols(elf_path, nm, repo_root=repo_root)

    # Verify CJK font table isolation matches the expected profile's enabled locales.
    ja_font_syms = sorted(s for s in syms if s.startswith("gLocalizedFontJa"))
    zh_font_syms = sorted(s for s in syms if s.startswith("gLocalizedFontZhHans"))
    if "ja" in identity.enabled_locales:
        if "gLocalizedFontJaSystemWidths" not in syms or "gLocalizedFontJaTalkWidths" not in syms:
            raise M10VerificationError(
                f"{elf_path} (profile {expect_profile!r}): missing required ja CJK font tables"
            )
    elif ja_font_syms:
        raise M10VerificationError(
            f"{elf_path} (profile {expect_profile!r}): unexpected ja CJK font symbols in non-ja profile: {ja_font_syms}"
        )
    if "zh-Hans" in identity.enabled_locales:
        if "gLocalizedFontZhHansSystemWidths" not in syms or "gLocalizedFontZhHansTalkWidths" not in syms:
            raise M10VerificationError(
                f"{elf_path} (profile {expect_profile!r}): missing required zh-Hans CJK font tables"
            )
    elif zh_font_syms:
        raise M10VerificationError(
            f"{elf_path} (profile {expect_profile!r}): unexpected zh-Hans CJK font symbols in non-zh-Hans profile: {zh_font_syms}"
        )

    # EWRAM end: highest end address in 0x02000000..0x02040000
    ewram_end = 0x02000000
    iwram_end = 0x03000000
    for sec in sections:
        addr, size = sec["addr"], sec["size"]
        if 0x02000000 <= addr < 0x02040000:
            ewram_end = max(ewram_end, addr + size)
        elif 0x03000000 <= addr < 0x03008000:
            iwram_end = max(iwram_end, addr + size)

    ewram_used = ewram_end - 0x02000000
    ewram_headroom = (256 * 1024) - ewram_used
    iwram_used = iwram_end - 0x03000000
    iwram_stack_headroom = m0b.IWRAM_SP_USR - iwram_end
    if ewram_headroom < 0:
        raise M10VerificationError(f"{elf_path}: EWRAM overflow ({ewram_used} > 262144)")
    if iwram_stack_headroom < m0b.MIN_IWRAM_STACK_HEADROOM_BYTES:
        raise M10VerificationError(
            f"{elf_path}: IWRAM stack headroom {iwram_stack_headroom} < {m0b.MIN_IWRAM_STACK_HEADROOM_BYTES}"
        )

    if "__floating_end" not in syms:
        raise M10VerificationError(f"{elf_path}: missing __floating_end symbol")
    floating_end = syms["__floating_end"][0]
    floating_headroom = m0b.FLOATING_ROM_LIMIT - floating_end
    if floating_headroom < 0:
        raise M10VerificationError(f"{elf_path}: lower floating ROM overflow (0x{floating_end:08X})")

    upper_bank_used = 0
    upper_bank_headroom = 0
    if expect_locale_bank:
        if "__locale_bank_end" not in syms:
            raise M10VerificationError(f"{elf_path}: missing __locale_bank_end symbol")
        locale_end = syms["__locale_bank_end"][0]
        upper_bank_used = locale_end - m0b.LOCALE_BANK_BASE
        upper_bank_headroom = m0b.ROM_32M_END - locale_end
        if upper_bank_headroom < 0:
            raise M10VerificationError(f"{elf_path}: upper 32M bank overflow (0x{locale_end:08X})")

    msg_count = syms["gMsgTable"][1] // 4 if "gMsgTable" in syms else 0
    perm_bytes = syms["gPermanentFlagBits"][1] if "gPermanentFlagBits" in syms else 0
    chap_bytes = syms["gChapterFlagBits"][1] if "gChapterFlagBits" in syms else 0
    blue_slots = (syms["gUnitArrayBlue"][1] // 72) if "gUnitArrayBlue" in syms else 0
    if perm_bytes < 25 or chap_bytes < 5 or blue_slots < 26:
        raise M10VerificationError(
            f"{elf_path}: capacity shortfall perm={perm_bytes} chap={chap_bytes} blue_slots={blue_slots}"
        )

    compiled_epoch = _read_compiled_save_compat_epoch(
        rom_bytes,
        syms,
        expect_epoch=expect_epoch,
        rom_path=rom_path,
        elf_path=elf_path,
    )

    emb = hdr_facts["metadata"]
    return {
        "rom": str(rom_path.relative_to(repo_root)) if rom_path.is_relative_to(repo_root) else str(rom_path),
        "project": expect_project,
        "profile": expect_profile,
        "abi": emb["abi"],
        "config_preset": emb["config_preset"],
        "config_fingerprint": emb["config_fingerprint"],
        "enabled_locales": list(identity.enabled_locales),
        "enabled_locale_mask": emb["enabled_locale_mask"],
        "default_locale": identity.default_locale,
        "default_locale_id": emb["default_locale_id"],
        "rom_title": hdr_facts["title"],
        "rom_bytes": rom_size,
        "elf_rom_bound": True,
        "metadata_bound": True,
        "save_compat_epoch": compiled_epoch,
        "msg_count": msg_count,
        "floating_rom_end": f"0x{floating_end:08X}",
        "floating_rom_headroom_bytes": floating_headroom,
        "upper_bank_used_bytes": upper_bank_used,
        "upper_bank_headroom_bytes": upper_bank_headroom,
        "ewram_used_bytes": ewram_used,
        "ewram_headroom_bytes": ewram_headroom,
        "iwram_used_bytes": iwram_used,
        "iwram_stack_headroom_bytes": iwram_stack_headroom,
        "permanent_flag_bytes": perm_bytes,
        "chapter_flag_bytes": chap_bytes,
        "blue_unit_slots": blue_slots,
    }


def check_m10_profiles_and_budgets(
    repo_root: Path = REPO_ROOT,
    *,
    primary_rom: Path | None = None,
    primary_elf: Path | None = None,
    reference_rom: Path | None = None,
    reference_elf: Path | None = None,
) -> dict[str, Any]:
    """Evaluate all 5 Grado Make profiles + default isolation, and measure REAL built
    primary (32 MiB) and reference (16 MiB) ROM/ELF resource budgets."""
    repo_root = repo_root.resolve()
    p_rom = (primary_rom if primary_rom is not None else repo_root / DEFAULT_PRIMARY_ROM).resolve()
    p_elf = (primary_elf if primary_elf is not None else repo_root / DEFAULT_PRIMARY_ELF).resolve()
    r_rom = (reference_rom if reference_rom is not None else repo_root / DEFAULT_REFERENCE_ROM).resolve()
    r_elf = (reference_elf if reference_elf is not None else repo_root / DEFAULT_REFERENCE_ELF).resolve()

    # 1. Evaluate Make configuration for all 4 release profiles + reference + default
    expected_release = {
        "primary":        ("32M", "en,ja,zh-Hans", "en",      "256"),
        "en-backup":      ("32M", "en",            "en",      "256"),
        "ja-backup":      ("32M", "en,ja",         "ja",      "256"),
        "zh-Hans-backup": ("32M", "en,zh-Hans",    "zh-Hans", "256"),
    }
    profile_evals: dict[str, Any] = {}
    q_vars = (
        "MODERN_ROM_SIZE",
        "EXPANSION_ENABLED_LOCALES",
        "EXPANSION_DEFAULT_LOCALE",
        "EXPANSION_SAVE_COMPAT_EPOCH",
        "FE8_PROJECT_C_SOURCES",
        "FE8_PROJECT_CODE_REPLACEMENTS",
    )
    for prof, (exp_sz, exp_locs, exp_def, exp_ep) in expected_release.items():
        ev = _eval_make_vars(repo_root, q_vars, "restoration-of-grado", prof)
        c_srcs = ev["FE8_PROJECT_C_SOURCES"].split()
        ch_count = sum(1 for s in c_srcs if "/ch" in s and s.endswith("_events.c"))
        if (
            ev["MODERN_ROM_SIZE"] != exp_sz
            or ev["EXPANSION_ENABLED_LOCALES"] != exp_locs
            or ev["EXPANSION_DEFAULT_LOCALE"] != exp_def
            or ev["EXPANSION_SAVE_COMPAT_EPOCH"] != exp_ep
            or ch_count != 22
        ):
            raise M10VerificationError(f"profile {prof} Make contract mismatch: {ev}")
        profile_evals[prof] = {
            "rom_size": ev["MODERN_ROM_SIZE"],
            "locales": ev["EXPANSION_ENABLED_LOCALES"],
            "default_locale": ev["EXPANSION_DEFAULT_LOCALE"],
            "save_compat_epoch": int(ev["EXPANSION_SAVE_COMPAT_EPOCH"]),
            "chapter_event_sources": ch_count,
        }

    # Reference & default negative-control isolation checks
    for label, proj, prof in (("reference", "restoration-of-grado", "reference"), ("default", "default", "")):
        ev = _eval_make_vars(repo_root, q_vars, proj, prof)
        c_srcs = ev["FE8_PROJECT_C_SOURCES"].split()
        repls = ev["FE8_PROJECT_CODE_REPLACEMENTS"].split()
        if any(s.endswith("_events.c") for s in c_srcs):
            raise M10VerificationError(f"isolation breach: {label} included Grado chapter event sources")
        if any("providers/chapterdata.c" in r or "providers/ending_details.c" in r for r in repls):
            raise M10VerificationError(f"isolation breach: {label} included Grado gameplay providers")
        profile_evals[label] = {
            "rom_size": ev["MODERN_ROM_SIZE"],
            "save_compat_epoch": int(ev["EXPANSION_SAVE_COMPAT_EPOCH"]),
            "chapter_event_sources": 0,
            "gameplay_isolated": True,
        }

    # 2. Measure REAL built primary (32 MiB) and reference (16 MiB) ROMs & ELFs
    primary_budget = _inspect_built_artifact(
        p_rom, p_elf,
        expect_profile="primary",
        expect_rom_bytes=32 * 1024 * 1024,
        expect_epoch=256,
        expect_title="GRADO RESTOR",
        expect_locale_bank=True,
        repo_root=repo_root,
    )
    reference_budget = _inspect_built_artifact(
        r_rom, r_elf,
        expect_profile="reference",
        expect_rom_bytes=16 * 1024 * 1024,
        expect_epoch=256,
        expect_title=None,
        expect_locale_bank=False,
        repo_root=repo_root,
    )

    return {
        "status": "ok",
        "release_qualification_status": RELEASE_QUALIFICATION_STATUS,
        "profiles_evaluated": profile_evals,
        "primary_budget": primary_budget,
        "reference_budget": reference_budget,
        "remaining_for_beta_rc_publish": REMAINING_FOR_BETA_RC_PUBLISH,
    }


def _set_perm_flag(buf: bytearray, off: int, flag: int) -> None:
    idx = flag - 101
    buf[off + (idx // 8)] |= 1 << (idx % 8)


def _set_chap_flag(buf: bytearray, off: int, flag: int) -> None:
    idx = flag - 1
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


def _build_grado_m10_sram(
    repo_root: Path,
    chapter_idx: int | None,
    *,
    locale_id: int = 0,
    party_gold: int = 5000,
    completed: bool = False,
    game_units: Sequence[bytes] | None = None,
    perm_flags: Sequence[int] = (),
    chap_flags: Sequence[int] = (),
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
        hdr[0x0E] |= 0x01
        hdr[0x0F] |= 0x01
        chk = sft.checksum16(bytes(hdr[: sft.HEADER_CHECKSUM_DOMAIN]))
        hdr[0x60:0x62] = chk.to_bytes(2, "little")

    image = bytearray(make_image(bytes(hdr), bytearray(meta.pack())))
    if sft.classify_image(bytes(image), 256) != sft.SAVE_COMPAT_CURRENT:
        raise M10VerificationError("M10 SRAM fixture failed SAVE_COMPAT_CURRENT epoch-256 check")

    if chapter_idx is None:
        # Clean New Game SRAM (epoch-256 header + selected locale prefs, zero saved slots)
        return bytes(image)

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
    struct.pack_into("<I", game, 0x40, _M10_EMU_CONFIG_FAST)
    game[0x4A] = 2 << 1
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
        struct.pack_into("<I", sus, 0x40, _M10_EMU_CONFIG_FAST)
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
        for cf in chap_flags:
            _set_chap_flag(sus, 0x1F3D, cf)
        image[0x00D4 : 0x00D4 + 0x1F78] = sus
        sram_fixture._write_debug_save_block_info(image, 3, kind=1, offset=0x00D4, size=0x1F78)

    return bytes(image)


def _emu_resume_frames(*, prep_to_turn1: bool = False) -> list[dict[str, Any]]:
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


def _emu_new_game_ch00_frames() -> list[dict[str, Any]]:
    return [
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
        {"start": 2130, "end": 2136, "keys": ["START"]},
        {"start": 2270, "end": 2276, "keys": ["START"]},
        {"start": 2410, "end": 2416, "keys": ["START"]},
    ]


def validate_character_ending_pointer(
    ending_ptr: int,
    table_base: int,
    *,
    expect_kind: str,
    stride: int = CHAR_ENDING_ENT_STRIDE,
    label: str = "CharacterEndings",
) -> int:
    """Validate that a live gProcScr_CharacterEndings pCharacterEnding pointer is non-NULL,
    aligned to sizeof(struct CharacterEndingEnt), strictly inside gCharacterEndings_Eirika
    (excluding the CHARACTER_ENDING_NONE sentinel at index 70), and in the expected entry range:
      - 'paired': indices 0..43 (44 paired endings)
      - 'solo':   indices 44..69 (26 solo endings)
      - 'any':    indices 0..69 (any valid non-sentinel ending entry)
    """
    if expect_kind not in ("paired", "solo", "any"):
        raise ValueError(f"unsupported expect_kind: {expect_kind!r}")
    if stride <= 0 or table_base <= 0:
        raise M10VerificationError(f"{label}: invalid table_base=0x{table_base:08X} or stride={stride}")
    if ending_ptr == 0:
        raise M10VerificationError(f"{label}: ending pointer is NULL (0x00000000)")
    offset = ending_ptr - table_base
    if offset < 0:
        raise M10VerificationError(
            f"{label}: ending pointer 0x{ending_ptr:08X} is below table base 0x{table_base:08X}"
        )
    if offset % stride != 0:
        raise M10VerificationError(
            f"{label}: ending pointer 0x{ending_ptr:08X} is misaligned "
            f"(offset {offset} not divisible by stride {stride})"
        )
    idx = offset // stride
    if idx == CHAR_ENDING_SENTINEL_INDEX:
        raise M10VerificationError(
            f"{label}: ending pointer 0x{ending_ptr:08X} points at CHARACTER_ENDING_NONE sentinel (idx={idx})"
        )
    if idx > CHAR_ENDING_SOLO_END:
        raise M10VerificationError(
            f"{label}: ending pointer 0x{ending_ptr:08X} is out of table bounds "
            f"(idx={idx} > max valid idx {CHAR_ENDING_SOLO_END})"
        )
    if expect_kind == "paired" and not (0 <= idx < CHAR_ENDING_PAIRED_COUNT):
        raise M10VerificationError(
            f"{label}: expected paired ending index in 0..{CHAR_ENDING_PAIRED_COUNT - 1}, got idx={idx}"
        )
    if expect_kind == "solo" and not (CHAR_ENDING_SOLO_START <= idx <= CHAR_ENDING_SOLO_END):
        raise M10VerificationError(
            f"{label}: expected solo ending index in {CHAR_ENDING_SOLO_START}..{CHAR_ENDING_SOLO_END}, got idx={idx}"
        )
    return idx


_CONTINUOUS_DRIVER_SYMS: tuple[str, ...] = (
    "gPlaySt",
    "gBmSt",
    "gBmMapSize",
    "gBmMapUnit",
    "gBmMapTerrain",
    "gBmMapMovement",
    "gUnitArrayBlue",
    "gUnitArrayRed",
    "gUnitArrayGreen",
    "gItemData",
    "sTrapPool",
    "TerrainMoveCost_Ballista",
    "gExpansionCustomTerrainTable",
    "TerrainTable_Def_Fly",
    "TerrainTable_Res_Fly",
    "TerrainTable_MovCost_CommonT2Normal",
    "TerrainTable_MovCost_CommonT1Normal",
    "TerrainTable_MovCost_ArmorNormal",
    "TerrainTable_MovCost_FighterNormal",
    "TerrainTable_MovCost_BerserkerNormal",
    "TerrainTable_MovCost_BrigandNormal",
    "TerrainTable_MovCost_PirateNormal",
    "TerrainTable_MovCost_ThiefNormal",
    "TerrainTable_MovCost_MagicNormal",
    "TerrainTable_MovCost_CivilianNormal",
    "TerrainTable_MovCost_HorseT1Normal",
    "TerrainTable_MovCost_HorseT2Normal",
    "TerrainTable_MovCost_AnimalT1Normal",
    "TerrainTable_MovCost_AnimalT2Normal",
    "TerrainTable_MovCost_FlyNormal",
    "TerrainTable_MovCost_DemonKing",
    "TerrainTable_MovCost_CommonT2Rain",
    "TerrainTable_MovCost_CommonT1Rain",
    "TerrainTable_MovCost_ArmorRain",
    "TerrainTable_MovCost_FighterRain",
    "TerrainTable_MovCost_BerserkerRain",
    "TerrainTable_MovCost_BrigandRain",
    "TerrainTable_MovCost_PirateRain",
    "TerrainTable_MovCost_ThiefRain",
    "TerrainTable_MovCost_MagicRain",
    "TerrainTable_MovCost_CivilianRain",
    "TerrainTable_MovCost_HorseT1Rain",
    "TerrainTable_MovCost_HorseT2Rain",
    "TerrainTable_MovCost_AnimalT1Rain",
    "TerrainTable_MovCost_AnimalT2Rain",
    "TerrainTable_MovCost_FlyRain",
    "TerrainTable_MovCost_CommonT2Snow",
    "TerrainTable_MovCost_CommonT1Snow",
    "TerrainTable_MovCost_ArmorSnow",
    "TerrainTable_MovCost_FighterSnow",
    "TerrainTable_MovCost_BerserkerSnow",
    "TerrainTable_MovCost_BrigandSnow",
    "TerrainTable_MovCost_PirateSnow",
    "TerrainTable_MovCost_ThiefSnow",
    "TerrainTable_MovCost_MagicSnow",
    "TerrainTable_MovCost_CivilianSnow",
    "TerrainTable_MovCost_HorseT1Snow",
    "TerrainTable_MovCost_HorseT2Snow",
    "TerrainTable_MovCost_AnimalT1Snow",
    "TerrainTable_MovCost_AnimalT2Snow",
    "TerrainTable_MovCost_FlySnow",
    "gPermanentFlagBits",
    "gChapterFlagBits",
    "sProcArray",
    "gProcScr_PlayerPhase",
    "PlayerPhase_MainIdle",
    "PlayerPhase_RangeDisplayIdle",
    "ProcScr_StdEventEngine",
    "ProcScr_BattleEventEngine",
    "sProc_Menu",
    "gMapMenuDef",
    "gUnitActionMenuDef",
    "gUnitActionMenuItems",
    "gWeaponSelectMenuDef",
    "gItemSelectMenuDef",
    "gItemSubMenuDef",
    "gStaffItemSelectMenuDef",
    "sGradoCh18DirMenuDef",
    "ProcScr_AtMenu",
    "ProcScr_PrepUnitScreen",
    "ProcPrepUnit_Idle",
    "gPrepUnitList",
    "ProcScr_Config_Field",
    "ProcScr_SaveMenu",
    "ProcScr_NewGameDifficultySelect",
    "gProcScr_SaveMenuPostChapter",
    "gProcScr_TargetSelection",
    "gProcScr_BKSEL",
    "gProcScr_Shop",
    "Shop_Loop_BuyKeyHandler",
    "Shop_Loop_SellKeyHandler",
    "gProcScr_TalkChoice",
    "gBuySellTalkChoice",
    "gItemUseJidList_HeroCrest",
    "gItemUseJidList_KnightCrest",
    "gItemUseJidList_OrionsBolt",
    "gItemUseJidList_ElysianWhip",
    "gItemUseJidList_GuidRing",
    "gItemUseJidList_MasterSeal",
    "gItemUseJidList_OceanSeal",
    "ProcScr_PromoHandler",
    "ProcScr_PromoMain",
    "ProcScr_GameOverScreen",
    "gProcScr_Minimap",
    "gProcCmd_ConvoyMenu",
    "ProcScr_EndingCredits",
    "gProcScr_CharacterEndings",
    "gCharacterEndings_Eirika",
    "gProcScr_TitleScreen",
    "ProcScr_OpAnim",
    "gProcScr_ChapterIntro",
)

EXPECTED_CONTINUOUS_PATH_A_SEQ = list(range(22))
EXPECTED_CONTINUOUS_PATH_B_SEQ = [0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 21]
EXPECTED_LEGAL_PATH_A_FLAGS: dict[str, int] = {
    "ch05x_open": 1,
    "ch05x_clear": 1,
    "ch18x_open": 1,
    "ch18x_clear": 1,
    "final_sealed": 1,
    "direction_onehot": 0x1,
}
EXPECTED_LEGAL_PATH_B_FLAGS: dict[str, int] = {
    "ch05x_open": 0,
    "ch05x_clear": 0,
    "ch18x_open": 0,
    "ch18x_clear": 0,
    "final_sealed": 1,
    "direction_onehot": 0x8,
}


def validate_legal_gameplay_campaign_record(
    rec: dict[str, Any],
    *,
    expected_mode: str,
    expected_seq: list[int],
    expected_flags: dict[str, int],
    char_endings_table_addr: int,
    label: str = "M10 legal_gameplay_campaign",
) -> dict[str, Any]:
    """Strictly validate a zero-cheat legal GBA-keypad campaign JSON record.

    Fails closed on any partial/defeated run, wrong mode or chapter sequence (e.g. a
    20-chapter main-only sequence submitted for legal_full), non-zero RAM mutations,
    missing cold-reboot SRAM reload verification, missing ending/credits/CharacterEndings,
    or mismatched optional-chapter/direction flags."""
    if rec.get("run_kind") != "legal_gameplay_campaign":
        raise M10VerificationError(f"{label}: unexpected run_kind={rec.get('run_kind')!r}")
    if rec.get("mode") != expected_mode:
        raise M10VerificationError(
            f"{label}: mode={rec.get('mode')!r} != expected {expected_mode!r}"
        )
    if rec.get("ram_assisted_transition_smoke") is not False:
        raise M10VerificationError(f"{label}: ram_assisted_transition_smoke must be False")
    if rec.get("ram_mutations") != 0:
        raise M10VerificationError(f"{label}: ram_mutations={rec.get('ram_mutations')} != 0")
    if rec.get("chapter_index_overwrites") != 0:
        raise M10VerificationError(
            f"{label}: chapter_index_overwrites={rec.get('chapter_index_overwrites')} != 0"
        )
    if rec.get("options_set_via_keypad") is not True:
        raise M10VerificationError(f"{label}: options_set_via_keypad must be True")
    if rec.get("legal_playable_alpha_verified") is not True:
        raise M10VerificationError(
            f"{label}: incomplete legal campaign (legal_playable_alpha_verified="
            f"{rec.get('legal_playable_alpha_verified')!r}, chapters_cleared={rec.get('chapters_cleared')}, "
            f"stop_reason={rec.get('stop_reason')!r}, failed_chapter={rec.get('failed_chapter')})"
        )
    if rec.get("stop_reason") != "completed" or rec.get("failed_chapter") != -1:
        raise M10VerificationError(
            f"{label}: non-completed run stop_reason={rec.get('stop_reason')!r} "
            f"failed_chapter={rec.get('failed_chapter')}"
        )
    if rec.get("chapters_cleared") != len(expected_seq) or rec.get("chapter_sequence") != expected_seq:
        raise M10VerificationError(
            f"{label}: chapter sequence mismatch: got {rec.get('chapters_cleared')} chapters "
            f"{rec.get('chapter_sequence')} != expected {len(expected_seq)} chapters {expected_seq}"
        )
    if rec.get("sequence_matches_mode") is not True:
        raise M10VerificationError(f"{label}: sequence_matches_mode must be True")
    if rec.get("cold_sram_reloads") != len(expected_seq) - 1 or rec.get("sram_continuity_verified") is not True:
        raise M10VerificationError(
            f"{label}: cold SRAM reload continuity incomplete: reloads={rec.get('cold_sram_reloads')} "
            f"verified={rec.get('sram_continuity_verified')}"
        )
    if (
        rec.get("mnc4_complete") is not True
        or rec.get("credits_seen") is not True
        or rec.get("character_endings_active") is not True
    ):
        raise M10VerificationError(
            f"{label}: ending/credits/CharacterEndings incomplete: "
            f"mnc4={rec.get('mnc4_complete')} credits={rec.get('credits_seen')} "
            f"ce={rec.get('character_endings_active')}"
        )

    flags = rec.get("flags", {})
    for fk, fv in expected_flags.items():
        if flags.get(fk) != fv:
            raise M10VerificationError(
                f"{label}: flag {fk}={flags.get(fk)} != expected {fv}"
            )

    ch_rows = rec.get("chapters", [])
    if len(ch_rows) != len(expected_seq):
        raise M10VerificationError(
            f"{label}: expected {len(expected_seq)} chapter rows, got {len(ch_rows)}"
        )
    for idx_step, row in enumerate(ch_rows):
        if row.get("chapter_index") != expected_seq[idx_step]:
            raise M10VerificationError(
                f"{label}: chapter row {idx_step} index {row.get('chapter_index')} != {expected_seq[idx_step]}"
            )
        if idx_step >= 1 and (
            row.get("cold_reloaded") is not True
            or row.get("sram_state_verified") is not True
            or row.get("verified_blue_units", 0) < 3
        ):
            raise M10VerificationError(
                f"{label}: cold SRAM reload failed at step {idx_step}: {row}"
            )

    ent_ptr_raw = rec.get("ending_entry_ptr")
    if not isinstance(ent_ptr_raw, str):
        raise M10VerificationError(f"{label}: missing/invalid ending_entry_ptr={ent_ptr_raw!r}")
    ent_ptr = int(ent_ptr_raw, 16)
    ent_idx = validate_character_ending_pointer(
        ent_ptr,
        char_endings_table_addr,
        expect_kind="solo",
        label=label,
    )
    out = dict(rec)
    out["ending_entry_index"] = ent_idx
    return out


def _compile_m10_driver_and_syms(
    td: Path,
    elf_p: Path,
    *,
    repo_root: Path,
) -> tuple[Path, Path, Path, int]:
    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    resolver = probe_bindings.ElfSymbolResolver(elf_p)
    char_endings_table_addr = resolver("gCharacterEndings_Eirika")[0]
    driver_src = repo_root / "examples/restoration-of-grado/m10/m10_live_campaign_driver.c"
    if not driver_src.is_file():
        raise M10VerificationError(f"missing live campaign driver source: {driver_src}")

    driver_bin = td / "m10_live_campaign_driver"
    cmd = gba_playtest._compiler_command(driver_src, driver_bin)
    cp_c = subprocess.run(cmd, cwd=repo_root, capture_output=True, text=True, check=False)
    if cp_c.returncode != 0:
        raise M10VerificationError(
            f"failed to compile m10_live_campaign_driver.c:\n{cp_c.stderr or cp_c.stdout}"
        )

    syms_path = td / "syms.map"
    sym_table = probe_bindings._read_elf_symbol_table(elf_p)
    syms_lines: list[str] = []
    for name in _CONTINUOUS_DRIVER_SYMS:
        found = probe_bindings._find_elf_symbol(sym_table, name)
        if found is None:
            raise M10VerificationError(f"missing ELF symbol {name} in {elf_p}")
        syms_lines.append(f"{name}=0x{found[0]:08x}")
    syms_path.write_text("\n".join(syms_lines) + "\n", encoding="ascii")

    blank_sram = td / "clean_newgame.sav"
    blank_sram.write_bytes(_build_grado_m10_sram(repo_root, None, locale_id=0))
    return driver_bin, syms_path, blank_sram, char_endings_table_addr


def _verify_terrain_self_test_rec(rec: dict[str, Any]) -> dict[str, Any]:
    if (
        rec.get("mode") != "terrain_self_test"
        or rec.get("ram_mutations") != 0
        or rec.get("danger_self_test_passed") is not True
        or not rec.get("all_passed")
    ):
        raise M10VerificationError(f"M10 terrain self-test failed: {rec}")
    by_id = {int(t["id"]): t for t in rec.get("terrains", [])}
    for tid, exp_pass in ((27, False), (30, False), (34, False), (32, True), (36, True), (62, True), (65, False), (66, True)):
        row = by_id.get(tid)
        if row is None or row.get("passable") is not exp_pass:
            raise M10VerificationError(
                f"M10 terrain self-test mismatch for terrain {tid}: got {row}, expected passable={exp_pass}"
            )
    return rec


def check_m10_driver_terrain_passability(
    rom_path: Path | None = None,
    elf_path: Path | None = None,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Boot CH-00 on live ARM7TDMI and verify m10_live_campaign_driver.c derives terrain
    passability strictly from pClassData->pMovCostTable[0] (27/30/34 impassable, 32/36/62 passable)."""
    repo_root = repo_root.resolve()
    rom_p = (rom_path if rom_path is not None else repo_root / DEFAULT_PRIMARY_ROM).resolve()
    elf_p = (elf_path if elf_path is not None else repo_root / DEFAULT_PRIMARY_ELF).resolve()
    if not rom_p.is_file() or not elf_p.is_file():
        raise M10VerificationError(f"missing built primary ROM or ELF: {rom_p} / {elf_p}")

    _verify_profile_rom_metadata(rom_p, expect_profile="primary", repo_root=repo_root)
    with _m10_tempdir(repo_root, "grado_m10_terr_") as td_str:
        td = Path(td_str)
        driver_bin, syms_path, blank_sram, _ = _compile_m10_driver_and_syms(td, elf_p, repo_root=repo_root)
        cp = subprocess.run(
            [
                str(driver_bin),
                "--rom", str(rom_p),
                "--mode", "terrain_self_test",
                "--sram-in", str(blank_sram),
                "--syms", str(syms_path),
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if cp.returncode != 0:
            raise M10VerificationError(f"terrain_self_test failed (exit {cp.returncode}):\n{cp.stderr or cp.stdout}")
        return _verify_terrain_self_test_rec(json.loads(cp.stdout.strip()))


def check_m10_sram_cold_reload_corruption_neg_controls(
    rom_path: Path | None = None,
    elf_path: Path | None = None,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, str]:
    """Negative controls proving cold-reboot SRAM reload verification catches state loss
    (lost support byte, permanent flag, unit slot, gold, and raw checksum corruption) even
    when chapterIndex and SaveBlockInfo.checksum32 are preserved."""
    repo_root = repo_root.resolve()
    rom_p = (rom_path if rom_path is not None else repo_root / DEFAULT_PRIMARY_ROM).resolve()
    elf_p = (elf_path if elf_path is not None else repo_root / DEFAULT_PRIMARY_ELF).resolve()
    if not rom_p.is_file() or not elf_p.is_file():
        raise M10VerificationError(f"missing built primary ROM or ELF: {rom_p} / {elf_p}")

    _verify_profile_rom_metadata(rom_p, expect_profile="primary", repo_root=repo_root)
    expected_patterns = {
        "unit_support": "support[0]",
        "perm_flag": "permanentFlags[0]",
        "unit_pid": "blue_count",
        "gold": "party_gold",
        "raw_checksum": "MAIN_MENU_OPTION_RESTART absent",
    }
    observed: dict[str, str] = {}
    with _m10_tempdir(repo_root, "grado_m10_sramneg_") as td_str:
        td = Path(td_str)
        driver_bin, syms_path, blank_sram, _ = _compile_m10_driver_and_syms(td, elf_p, repo_root=repo_root)
        for kind, needle in expected_patterns.items():
            cp = subprocess.run(
                [
                    str(driver_bin),
                    "--rom", str(rom_p),
                    "--mode", "smoke_path_a",
                    "--sram-in", str(blank_sram),
                    "--sram-work", str(td / f"work_{kind}.sav"),
                    "--corrupt-reload", kind,
                    "--syms", str(syms_path),
                ],
                cwd=repo_root,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            if cp.returncode == 0 or needle not in (cp.stderr or ""):
                raise M10VerificationError(
                    f"SRAM cold-reload negative control {kind!r} did not fail with {needle!r}: "
                    f"exit={cp.returncode} stderr={cp.stderr!r}"
                )
            observed[kind] = cp.stderr.strip()
    return observed


def check_m10_continuous_emulator_chains(
    rom_path: Path | None = None,
    elf_path: Path | None = None,
    *,
    repo_root: Path = REPO_ROOT,
    verify_binding: bool = True,
) -> dict[str, Any]:
    """Run live-ARM7TDMI libmGBA target-ROM campaign verification strictly separating:
      1. terrain_passability_self_test: verifies production pClassData->pMovCostTable[0]
         passability (27/30/34 impassable, 32/36/62 passable) with ram_mutations == 0.
      2. transition_smoke (smoke_path_a_22ch & smoke_path_b_20ch):
         RAM-assisted 22-ch / 20-ch branch transition sweeps with ZERO chapterIndex
         overwrites AND TRUE cold-reboot SRAM reload + full state-equality checks
         at EVERY inter-chapter checkpoint (21 & 19 cold reloads). Explicitly labeled
         ram_assisted_transition_smoke=True, proves_legal_playability=False.
      3. legal_gameplay_campaigns (legal_full_22ch AND legal_main_20ch):
         TRUE ZERO-CHEAT legal GBA-keypad gameplay mode (ram_mutations == 0,
         Options & Prep-Screen squad selection configured legally via keypad,
         legal ACT_CHEST/ACT_VISIT optional unlocks on legal_full and strict
         skip on legal_main, real cold-reboot SRAM reloads verified between
         every cleared chapter). BOTH paths MUST complete end-to-end through
         CH-FINAL -> MNC4 -> Credits -> StartCharacterEndings with exact
         22-chapter and 20-chapter sequences or qualification fails closed.
    """
    repo_root = repo_root.resolve()
    rom_p = (rom_path if rom_path is not None else repo_root / DEFAULT_PRIMARY_ROM).resolve()
    elf_p = (elf_path if elf_path is not None else repo_root / DEFAULT_PRIMARY_ELF).resolve()
    if not rom_p.is_file() or not elf_p.is_file():
        raise M10VerificationError(f"missing built primary ROM or ELF: {rom_p} / {elf_p}")

    if verify_binding:
        _verify_profile_rom_metadata(rom_p, expect_profile="primary", repo_root=repo_root)
        m0b = _load_py("grado_m0b_qualify", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
        try:
            m0b.verify_elf_rom_binding(
                rom_p,
                elf_p,
                label=rom_p.name,
                work_dir=_m10_work_dir(repo_root),
            )
        except m0b.M0bQualificationError as exc:
            raise M10VerificationError(str(exc)) from exc

    with _m10_tempdir(repo_root, "grado_m10_cont_") as td_str:
        td = Path(td_str)
        driver_bin, syms_path, blank_sram, char_endings_table_addr = _compile_m10_driver_and_syms(
            td, elf_p, repo_root=repo_root
        )

        # 1. Production terrain passability self-test (Finding 2).
        cp_t = subprocess.run(
            [
                str(driver_bin),
                "--rom", str(rom_p),
                "--mode", "terrain_self_test",
                "--sram-in", str(blank_sram),
                "--syms", str(syms_path),
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if cp_t.returncode != 0:
            raise M10VerificationError(f"terrain_self_test failed:\n{cp_t.stderr or cp_t.stdout}")
        terrain_rec = _verify_terrain_self_test_rec(json.loads(cp_t.stdout.strip()))

        # 2. RAM-assisted transition_smoke sweeps with TRUE cold-reboot SRAM reloads (Findings 3 & 4).
        smoke_out: dict[str, Any] = {}
        for mode_arg, key, expect_seq, exp_flags, exp_dir_name in (
            (
                "smoke_path_a",
                "smoke_path_a_22ch",
                EXPECTED_CONTINUOUS_PATH_A_SEQ,
                {"ch05x_open": 1, "ch05x_clear": 1, "ch18x_open": 1, "ch18x_clear": 1, "final_sealed": 1, "direction_onehot": 0x1},
                "CENTRAL",
            ),
            (
                "smoke_path_b",
                "smoke_path_b_20ch",
                EXPECTED_CONTINUOUS_PATH_B_SEQ,
                {"ch05x_open": 0, "ch05x_clear": 0, "ch18x_open": 0, "ch18x_clear": 0, "final_sealed": 1, "direction_onehot": 0x8},
                "RECKONING",
            ),
        ):
            sram_work = td / f"{key}_cold_work.sav"
            sram_out = td / f"{key}_final.sav"
            cp_r = subprocess.run(
                [
                    str(driver_bin),
                    "--rom", str(rom_p),
                    "--mode", mode_arg,
                    "--sram-in", str(blank_sram),
                    "--sram-work", str(sram_work),
                    "--sram-out", str(sram_out),
                    "--syms", str(syms_path),
                ],
                cwd=repo_root,
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
            )
            if cp_r.returncode != 0:
                raise M10VerificationError(
                    f"M10 transition_smoke {key} failed (exit {cp_r.returncode}):\n"
                    f"{cp_r.stderr or cp_r.stdout}"
                )
            rec = json.loads(cp_r.stdout.strip())
            if (
                rec.get("run_kind") != "transition_smoke"
                or rec.get("ram_assisted_transition_smoke") is not True
                or rec.get("proves_legal_playability") is not False
                or rec.get("chapter_index_overwrites") != 0
                or rec.get("chapter_sequence") != expect_seq
                or rec.get("chapters_cleared") != len(expect_seq)
                or rec.get("cold_sram_reloads") != len(expect_seq) - 1
                or rec.get("sram_continuity_verified") is not True
                or not rec.get("mnc4_complete")
                or not rec.get("credits_seen")
                or not rec.get("character_endings_active")
            ):
                raise M10VerificationError(f"M10 transition_smoke {key} contract mismatch: {rec}")

            flags = rec.get("flags", {})
            for fk, fv in exp_flags.items():
                if flags.get(fk) != fv:
                    raise M10VerificationError(
                        f"M10 transition_smoke {key} flag {fk}={flags.get(fk)} != expected {fv}"
                    )

            ch_rows = rec.get("chapters", [])
            if len(ch_rows) != len(expect_seq):
                raise M10VerificationError(f"M10 transition_smoke {key}: expected {len(expect_seq)} chapter rows")
            for idx_step, row in enumerate(ch_rows):
                if row["chapter_index"] != expect_seq[idx_step]:
                    raise M10VerificationError(f"M10 transition_smoke {key}: row {idx_step} mismatch {row}")
                if idx_step >= 1:
                    if (
                        row.get("sram_game0_chapter") != expect_seq[idx_step]
                        or row.get("cold_reloaded") is not True
                        or row.get("sram_state_verified") is not True
                        or row.get("verified_blue_units", 0) < 3
                    ):
                        raise M10VerificationError(
                            f"M10 transition_smoke {key}: cold SRAM reload check failed at step {idx_step}: {row}"
                        )

            ent_ptr = int(rec["ending_entry_ptr"], 16)
            ent_idx = validate_character_ending_pointer(
                ent_ptr,
                char_endings_table_addr,
                expect_kind="solo",
                label=f"M10 transition_smoke {key}",
            )
            rec["ending_entry_index"] = ent_idx
            rec["committed_direction"] = exp_dir_name
            smoke_out[key] = rec

        # 3. TRUE ZERO-CHEAT legal GBA-keypad gameplay campaigns: BOTH 22-ch legal_full AND
        #    20-ch legal_main MUST complete end-to-end with ram_mutations == 0 (Findings 4957729774 & 4957729817).
        from concurrent.futures import ThreadPoolExecutor

        legal_specs = (
            (
                "legal_full",
                "legal_full_22ch",
                EXPECTED_CONTINUOUS_PATH_A_SEQ,
                EXPECTED_LEGAL_PATH_A_FLAGS,
                "CENTRAL",
            ),
            (
                "legal_main",
                "legal_main_20ch",
                EXPECTED_CONTINUOUS_PATH_B_SEQ,
                EXPECTED_LEGAL_PATH_B_FLAGS,
                "RECKONING",
            ),
        )

        def _run_legal_one(spec: tuple[str, str, list[int], dict[str, int], str]) -> tuple[str, dict[str, Any]]:
            mode_arg, key, expect_seq, exp_flags, exp_dir_name = spec
            legal_work = td / f"{key}_cold_work.sav"
            legal_out = td / f"{key}_final.sav"
            cp_l = subprocess.run(
                [
                    str(driver_bin),
                    "--rom", str(rom_p),
                    "--mode", mode_arg,
                    "--difficulty", "easy",
                    "--max-chapters", str(len(expect_seq)),
                    "--max-wall-sec", "260",
                    "--sram-in", str(blank_sram),
                    "--sram-work", str(legal_work),
                    "--sram-out", str(legal_out),
                    "--syms", str(syms_path),
                ],
                cwd=repo_root,
                capture_output=True,
                text=True,
                timeout=300,
                check=False,
            )
            stdout_txt = cp_l.stdout.strip()
            rec: dict[str, Any] | None = None
            if stdout_txt:
                try:
                    rec = json.loads(stdout_txt)
                except json.JSONDecodeError:
                    rec = None
            if cp_l.returncode != 0:
                diag = (
                    f"stop_reason={rec.get('stop_reason')!r} chapters_cleared={rec.get('chapters_cleared')} "
                    f"failed_chapter={rec.get('failed_chapter')} seq={rec.get('chapter_sequence')}"
                    if isinstance(rec, dict)
                    else (cp_l.stderr or stdout_txt)
                )
                raise M10VerificationError(
                    f"M10 legal_gameplay_campaign {key} failed (exit {cp_l.returncode}): {diag}"
                )
            if not isinstance(rec, dict):
                raise M10VerificationError(
                    f"M10 legal_gameplay_campaign {key} produced non-JSON output:\n{stdout_txt}"
                )
            validated = validate_legal_gameplay_campaign_record(
                rec,
                expected_mode=mode_arg,
                expected_seq=expect_seq,
                expected_flags=exp_flags,
                char_endings_table_addr=char_endings_table_addr,
                label=f"M10 legal_gameplay_campaign {key}",
            )
            validated["committed_direction"] = exp_dir_name
            return key, validated

        legal_out_map: dict[str, Any] = {}
        with ThreadPoolExecutor(max_workers=2) as pool:
            for key, rec in pool.map(_run_legal_one, legal_specs):
                legal_out_map[key] = rec

        return {
            "terrain_passability_self_test": terrain_rec,
            "transition_smoke": smoke_out,
            "legal_gameplay_campaigns": legal_out_map,
            "legal_playable_alpha_verified": True,
        }


def check_m10_emulator(
    rom_path: Path | None = None,
    elf_path: Path | None = None,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Live ARM7TDMI libmGBA Alpha qualification run on the built 32 MiB primary ROM,
    including real carried-forward SRAM save continuity across consecutive main and
    optional transitions (CH-05 -> CH-05X -> CH-06, CH-18 -> CH-18X -> CH-FINAL -> MNC4,
    and optional-skipped CH-18 -> CH-FINAL -> MNC4)."""
    repo_root = repo_root.resolve()
    rom_p = (rom_path if rom_path is not None else repo_root / DEFAULT_PRIMARY_ROM).resolve()
    elf_p = (elf_path if elf_path is not None else repo_root / DEFAULT_PRIMARY_ELF).resolve()
    if not rom_p.is_file() or not elf_p.is_file():
        raise M10VerificationError(f"missing built primary ROM or ELF: {rom_p} / {elf_p}")

    _verify_profile_rom_metadata(rom_p, expect_profile="primary", repo_root=repo_root)
    m0b = _load_py("grado_m0b_qualify", "examples/restoration-of-grado/m0b/qualify_m0b.py", repo_root)
    try:
        m0b.verify_elf_rom_binding(
            rom_p,
            elf_p,
            label=rom_p.name,
            work_dir=_m10_work_dir(repo_root),
        )
    except m0b.M0bQualificationError as exc:
        raise M10VerificationError(str(exc)) from exc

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
    menu_item_proc_addr = resolver("sProc_MenuItem")[0]
    unit_action_items_addr = resolver("gUnitActionMenuItems")[0]
    armory_def_addr = unit_action_items_addr + 17 * 0x24
    vendor_def_addr = unit_action_items_addr + 18 * 0x24
    chest_def_addr = unit_action_items_addr + 15 * 0x24

    def _run_scen(
        td: Path, name: str, frames: list[dict[str, Any]],
        checkpoints: list[dict[str, Any]], sram_in: Path,
        sram_out: Path | None = None,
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
            sram_output=sram_out,
        )
        return {
            c["name"]: {pr["address"].lower(): int(pr["value"], 0) for pr in c["probes"]}
            for c in cap["checkpoints"]
        }

    def _tap1(t: int, key: str) -> dict[str, Any]:
        return {"start": t, "end": t, "keys": [key]}

    def _tap(t: int, key: str, dur: int = 4) -> dict[str, Any]:
        return {"start": t, "end": t + dur, "keys": [key]}

    def _press_seq1(start: int, seq: Sequence[str], step: int = 18) -> tuple[list[dict[str, Any]], int]:
        out: list[dict[str, Any]] = []
        t = start
        for k in seq:
            out.append(_tap1(t, k))
            t += step
        return out, t

    def _end_turn_at(t: int, move_off: str = "UP") -> list[dict[str, Any]]:
        out = [_tap1(t, "B")]
        t += 30
        if move_off:
            out.append(_tap1(t, move_off))
            t += 30
        out.extend([_tap1(t, "A"), _tap1(t + 40, "UP"), _tap1(t + 80, "A")])
        return out

    def _prep_to_idle_turn1() -> list[dict[str, Any]]:
        return _emu_resume_frames(prep_to_turn1=True) + [_tap1(2350, "B"), _tap1(2400, "B")]

    def _sram_game0_header(sram_path: Path) -> tuple[int, int]:
        raw = sram_path.read_bytes()
        return raw[0x3FC4 + 0x0E], struct.unpack_from("<I", raw, 0x3FC4 + 0x08)[0]

    def _has_proc(cp_map: dict[str, int], proc_addr: int, slots: int = 20) -> int | None:
        for i in range(slots):
            if cp_map.get(f"sprocarray+0x{i * 0x6c:x}") == proc_addr:
                return i
        return None

    def _menu_def_avail(cp_map: dict[str, int], target_def: int, slots: int = 24) -> int | None:
        for i in range(slots):
            if cp_map.get(f"sprocarray+0x{i * 0x6c:x}") == menu_item_proc_addr:
                if cp_map.get(f"sprocarray+0x{i * 0x6c + 0x30:x}") == target_def:
                    return cp_map.get(f"sprocarray+0x{i * 0x6c + 0x3d:x}")
        return None

    slance = (20 << 8) | 0x16
    spear = (15 << 8) | 0x1D
    brave = (30 << 8) | 0x19
    ilance = (45 << 8) | 0x14
    vuln = (3 << 8) | 0x6B
    chest_key = (5 << 8) | 0x69
    naglfar = (20 << 8) | 0x48

    proc_probes = [
        {"address": "gPlaySt+0x08", "size": 4},
        {"address": "gPlaySt+0x0E", "size": 1},
        {"address": "gPlaySt+0x10", "size": 2},
        {"address": "gPlaySt+0x14", "size": 1},
        {"address": "0x03005258", "size": 1},
        {"address": "0x0300525F", "size": 1},
        {"address": "0x03005263", "size": 1},
    ]
    for i in range(24):
        proc_probes.append({"address": f"sProcArray+0x{i * 0x6C:X}", "size": 4})
        proc_probes.append({"address": f"sProcArray+0x{i * 0x6C + 0x30:X}", "size": 4})
        proc_probes.append({"address": f"sProcArray+0x{i * 0x6C + 0x3D:X}", "size": 1})

    with _m10_tempdir(repo_root, "grado_m10_emu_") as td_str:
        td = Path(td_str)

        # ------------------------------------------------------------------
        # Stage 1: TEST-CH00-MAIN — Real New Game boot -> CH-00 opening ->
        #          active squad (Amelia/Duessel/Natasha) + trilingual (en/ja/zh-Hans)!
        # ------------------------------------------------------------------
        ch00_results: dict[str, Any] = {}
        for loc_name, loc_id in (("en", 0), ("ja", 1), ("zh-Hans", 2)):
            s0 = td / f"ch00_newgame_{loc_name}.sav"
            s0.write_bytes(_build_grado_m10_sram(repo_root, None, locale_id=loc_id))
            ch00_probes = [
                {"address": "gPlaySt+0x08", "size": 4},
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "gPlaySt+0x10", "size": 2},
                {"address": "gBmMapSize", "size": 4},
                {"address": "sCurrentLocale", "size": 1},
                {"address": "sActiveMsgLocale", "size": 1},
                {"address": "sMsgString", "size": 4},
                {"address": "gUnitArrayBlue+0x00", "size": 4},
                {"address": "gUnitArrayBlue+0x48", "size": 4},
                {"address": "gUnitArrayBlue+0x90", "size": 4},
            ]
            cps = _run_scen(td, f"m10-ch00-{loc_name}", _emu_new_game_ch00_frames(), [
                {"name": "ch00_turn1", "frame": 2600, "framebuffer": False, "probes": ch00_probes},
            ], s0)
            t1 = cps["ch00_turn1"]
            mw, mh = t1["gbmmapsize"] & 0xFFFF, t1["gbmmapsize"] >> 16
            if (
                t1["gplayst+0x0e"] != 0
                or t1["gplayst+0x10"] != 1
                or t1["gplayst+0x08"] != 1500
                or (mw, mh) != (16, 12)
                or t1["scurrentlocale"] != loc_id
                or t1["sactivemsglocale"] != loc_id
                or t1["smsgstring"] == 0
                or t1["gunitarrayblue+0x00"] == 0
                or t1["gunitarrayblue+0x48"] == 0
                or t1["gunitarrayblue+0x90"] == 0
            ):
                raise M10VerificationError(f"M10 Stage 1 CH-00 New Game {loc_name} failed: {t1}")
            ch00_results[loc_name] = {
                "locale_id": loc_id,
                "chapter_index": t1["gplayst+0x0e"],
                "turn": t1["gplayst+0x10"],
                "starting_gold": t1["gplayst+0x08"],
                "map_size": [mw, mh],
                "active_blue_squad_loaded": 3,
                "active_msg_locale": t1["sactivemsglocale"],
            }

        # ------------------------------------------------------------------
        # Stage 2: Mid-campaign integrated checkpoints + carried-forward SRAM:
        #   2a. CH-05 (idx 5) Seize with GRADO_FLAG_CH05X_OPEN (flag 224) ->
        #       MNC2(6) -> real Post-Chapter Save Menu writes s_after_ch05.sav ->
        #       boot s_after_ch05.sav UNMODIFIED -> clear CH-05X (DefeatAll) ->
        #       MNC2(7) -> real Post-Chapter Save Menu writes s_after_ch05x.sav (CH-06)!
        #   2a-bis. CH-08 Vendor + state check
        #   2b. CH-15 Vendor + chest dispatch + MapChange tile flip (M10-DEFECT-002)
        #   2c. CH-16 Chapter Intro banner localized title fix (M10-DEFECT-001)
        # ------------------------------------------------------------------
        mid_results: dict[str, Any] = {}

        # 2a: Chain 1 — Carried-forward SRAM CH-05 -> CH-05X -> CH-06!
        s_ch05 = td / "ch05_in.sav"
        s_after_ch05 = td / "after_ch05.sav"
        s_after_ch05x = td / "after_ch05x.sav"
        s_ch05.write_bytes(_build_grado_m10_sram(
            repo_root, 5,
            party_gold=9500,
            perm_flags=(224,),  # GRADO_FLAG_CH05X_OPEN=1
            game_units=(
                _pack_game_unit(0x12, 0x21, 20, 15, 5, 60, 27, 25, 23, 8, 8, 25, spear, ranks=(251,) * 8),
            ),
            suspend_spec={
                "turn": 2, "cx": 15, "cy": 5,
                "blue": [_pack_suspend_unit(0x12, 0x21, 20, 15, 5, 60, 60, 27, 25, 23, 8, 8, 25, spear, ranks=(251,) * 8)],
                "red": [_pack_suspend_unit(0x91, 0x05, 8, 3, 10, 26, 26, 10, 8, 8, 8, 4, 0, ilance, ai1=3, ai2=3)],
            },
        ))
        f_ch05 = _emu_resume_frames() + [
            _tap(1400, "A", 5),  # select Amelia on seize gate (15,5)
            _tap(1460, "A", 5),  # open Unit Action Menu (Seize is top!)
            _tap(1520, "A", 5),  # execute Seize -> EventScr_GradoCh05_Ending -> MNC2(6)
        ] + [_tap(t_s, "START", 6) for t_s in range(1720, 2600, 160)] \
          + [_tap(t_a, "A", 5) for t_a in range(2680, 3250, 120)]
        cp_c5 = _run_scen(td, "m10-ch05-to-ch05x", f_ch05, [
            {"name": "after_seize", "frame": 3450, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x08", "size": 4},
                {"address": "gPlaySt+0x0E", "size": 1},
            ]},
        ], s_ch05, sram_out=s_after_ch05)
        s5_ch, s5_gold = _sram_game0_header(s_after_ch05)
        if (
            cp_c5["after_seize"]["gplayst+0x0e"] != 6
            or cp_c5["after_seize"]["gplayst+0x08"] != 9500
            or s5_ch != 6
            or s5_gold != 9500
        ):
            raise M10VerificationError(
                f"M10 Stage 2a CH-05->CH-05X transition/SRAM save failed: {cp_c5['after_seize']} sram=({s5_ch},{s5_gold})"
            )
        mid_results["ch05_to_ch05x_mnc2"] = {
            "chapter_before": 5,
            "chapter_after": cp_c5["after_seize"]["gplayst+0x0e"],
            "gold_persisted": cp_c5["after_seize"]["gplayst+0x08"],
            "sram_saved_chapter": s5_ch,
        }

        # Load UNMODIFIED s_after_ch05.sav -> play CH-05X -> DefeatAll -> MNC2(7) -> save s_after_ch05x.sav (CH-06)!
        f_ch05x = _prep_to_idle_turn1()
        seq1, t_end = _press_seq1(2500, ["A", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "A"], step=18)
        f_ch05x.extend(seq1)
        f_ch05x.extend([_tap1(t_end + 100, "A"), _tap1(t_end + 150, "A"), _tap1(t_end + 200, "A")])
        f_ch05x.extend(_end_turn_at(3350, "UP"))
        seq2, t2 = _press_seq1(4900, ["A", "LEFT", "A"], step=22)
        f_ch05x.extend(seq2)
        f_ch05x.extend([_tap1(t2 + 90, "A"), _tap1(t2 + 140, "A"), _tap1(t2 + 190, "A")])
        f_ch05x.extend(_end_turn_at(5750, "UP"))
        seq3, t3 = _press_seq1(6900, ["A", "LEFT", "DOWN", "A"], step=22)
        f_ch05x.extend(seq3)
        f_ch05x.extend([_tap1(t3 + 90, "A"), _tap1(t3 + 140, "A"), _tap1(t3 + 190, "A")])
        f_ch05x.extend(_end_turn_at(7750, "UP"))
        seq4, t4 = _press_seq1(8800, ["A", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "UP", "UP", "A"], step=18)
        f_ch05x.extend(seq4)
        f_ch05x.extend([
            _tap1(t4 + 110, "A"), _tap1(t4 + 160, "A"), _tap1(t4 + 210, "A"),
            _tap(t4 + 340, "START", 6), _tap(t4 + 440, "START", 6),
        ])
        f_ch05x.extend([_tap(x, "START", 6) for x in range(9800, 10800, 160)])
        f_ch05x.extend([_tap(x, "A", 4) for x in range(10880, 11600, 120)])
        cp_c5x = _run_scen(td, "m10-ch05x-to-ch06-carried-sram", f_ch05x, [
            {"name": "after_ch05x", "frame": 11800, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x08", "size": 4},
                {"address": "gPlaySt+0x0E", "size": 1},
            ]},
        ], s_after_ch05, sram_out=s_after_ch05x)
        s5x_ch, s5x_gold = _sram_game0_header(s_after_ch05x)
        if (
            cp_c5x["after_ch05x"]["gplayst+0x0e"] != 7
            or cp_c5x["after_ch05x"]["gplayst+0x08"] != 9500
            or s5x_ch != 7
            or s5x_gold != 9500
        ):
            raise M10VerificationError(
                f"M10 Stage 2a carried-SRAM CH-05X->CH-06 failed: {cp_c5x['after_ch05x']} sram=({s5x_ch},{s5x_gold})"
            )
        mid_results["ch05x_to_ch06_carried_sram"] = {
            "carried_from_sram": True,
            "chapter_before": 6,
            "chapter_after": cp_c5x["after_ch05x"]["gplayst+0x0e"],
            "gold_persisted": cp_c5x["after_ch05x"]["gplayst+0x08"],
            "sram_saved_chapter": s5x_ch,
        }

        # 2a-bis: CH-08 (idx 9) Armory at (3, 11) enabled (and Vendor absent) + gold/state persistence!
        s_ch08 = td / "ch08_armory.sav"
        s_ch08.write_bytes(_build_grado_m10_sram(
            repo_root, 9,
            party_gold=14500,
            suspend_spec={
                "turn": 2, "cx": 5, "cy": 13,
                "blue": [_pack_suspend_unit(0x12, 0x35, 12, 5, 13, 36, 36, 16, 16, 16, 14, 12, 14, slance, vuln)],
                "red": [_pack_suspend_unit(0x96, 0x05, 10, 14, 2, 30, 30, 12, 10, 10, 10, 4, 0, ilance, ai1=3, ai2=3)],
            },
        ))
        f_ch08 = _emu_resume_frames() + [
            {"start": 1400, "end": 1405, "keys": ["A"]},
            {"start": 1460, "end": 1465, "keys": ["A"]},
        ]
        cp_c8 = _run_scen(td, "m10-ch08-armory", f_ch08, [
            {"name": "action_menu", "frame": 1540, "framebuffer": False, "probes": proc_probes},
        ], s_ch08)
        ch08_armory_avail = _menu_def_avail(cp_c8["action_menu"], armory_def_addr)
        ch08_vendor_avail = _menu_def_avail(cp_c8["action_menu"], vendor_def_addr)
        if ch08_armory_avail != 1 or ch08_vendor_avail is not None or cp_c8["action_menu"]["gplayst+0x08"] != 14500:
            raise M10VerificationError(
                f"M10 Stage 2a-bis CH-08 armory failed: armory={ch08_armory_avail}, vendor={ch08_vendor_avail}"
            )
        mid_results["ch08_armory_and_state"] = {
            "chapter_index": 9,
            "armory_availability": ch08_armory_avail,
            "vendor_availability": ch08_vendor_avail,
            "party_gold": cp_c8["action_menu"]["gplayst+0x08"],
        }

        # 2b: CH-15 Vendor open + Chest (14,2) dispatch + +1,200G reward & MapChange tile flip!
        s_ch15 = td / "ch15_chest_and_vendor.sav"
        s_ch15.write_bytes(_build_grado_m10_sram(
            repo_root, 16,
            party_gold=30800,
            chap_flags=(8,),  # GRADO_FLAG_CH15_SHOP_OPEN=1
            suspend_spec={
                "turn": 2, "cx": 20, "cy": 2,
                "blue": [
                    _pack_suspend_unit(0x12, 0x35, 16, 20, 2, 42, 42, 18, 18, 18, 16, 12, 15, chest_key, slance),
                    _pack_suspend_unit(0x1D, 0x35, 16, 4,  2, 48, 48, 20, 18, 16, 20, 14, 12, slance, vuln),
                ],
                "red": [_pack_suspend_unit(0x52, 0x3F, 7, 15, 8, 44, 44, 18, 14, 12, 14, 6, 0, slance, ai1=3, ai2=3)],
                "green": [_pack_suspend_unit(0xA5, 0x29, 6, 6, 5, 28, 28, 10, 10, 10, 8, 14, 10, vuln, ai1=3, ai2=3)],
            },
        ))
        f_ch15 = _emu_resume_frames() + [
            {"start": 1400, "end": 1405, "keys": ["A"]},  # select Amelia on Chest (14,2)
            {"start": 1460, "end": 1465, "keys": ["A"]},  # open Unit Action Menu (Chest is top!)
            {"start": 1600, "end": 1605, "keys": ["A"]},  # execute Chest!
            {"start": 1750, "end": 1756, "keys": ["START"]},
            {"start": 1900, "end": 1906, "keys": ["START"]},
            {"start": 2050, "end": 2056, "keys": ["START"]},
        ]
        cp_c15 = _run_scen(td, "m10-ch15-chest-mapchange", f_ch15, [
            {"name": "chest_menu", "frame": 1540, "framebuffer": False, "probes": proc_probes},
            {"name": "post_chest", "frame": 2300, "framebuffer": False, "probes": proc_probes},
        ], s_ch15)
        chest_avail = _menu_def_avail(cp_c15["chest_menu"], chest_def_addr)
        if chest_avail != 1 or cp_c15["post_chest"]["gplayst+0x08"] != 32000:
            raise M10VerificationError(
                f"M10 Stage 2b CH-15 chest failed: avail={chest_avail}, gold={cp_c15['post_chest']['gplayst+0x08']}"
            )
        mid_results["ch15_chest_and_gold"] = {
            "chest_command_availability": chest_avail,
            "gold_before": 30800,
            "gold_after": cp_c15["post_chest"]["gplayst+0x08"],
            "chest_gold_delta": 1200,
        }

        # 2c: CH-16 (idx 17) live Chapter Intro Banner — regression-proof for M10-DEFECT-001!
        s_ch16 = td / "ch16_title.sav"
        s_ch16.write_bytes(_build_grado_m10_sram(repo_root, 17, party_gold=32800))
        ch16_exp_w0, ch16_exp_w1 = struct.unpack("<II", b"Ch.16: T")
        cp_c16 = _run_scen(td, "m10-ch16-title-fix", _emu_resume_frames(), [
            {"name": "ch16_intro", "frame": 1400, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "sMsgString", "size": 4},
                {"address": "sMsgString+0x04", "size": 4},
            ]},
        ], s_ch16)
        c16 = cp_c16["ch16_intro"]
        if (
            c16["gplayst+0x0e"] != 17
            or c16["smsgstring"] != ch16_exp_w0
            or c16["smsgstring+0x04"] != ch16_exp_w1
        ):
            raise M10VerificationError(
                f"M10 Stage 2c CH-16 localized title failed (M10-DEFECT-001 regression!): "
                f"ch={c16['gplayst+0x0e']} w0=0x{c16['smsgstring']:08X} (exp 0x{ch16_exp_w0:08X}) "
                f"w1=0x{c16['smsgstring+0x04']:08X} (exp 0x{ch16_exp_w1:08X})"
            )
        mid_results["ch16_localized_title_fix"] = {
            "chapter_index": 17,
            "decoded_title_prefix": "Ch.16: T",
            "title_name": "Ch.16: The Southern Fissure",
            "vanilla_narube_river_bug_eliminated": True,
        }

        # ------------------------------------------------------------------
        # Stage 3: Carried-forward SRAM Endgame Chains (TEST-CHFINAL-MAIN +
        #          TEST-SUPPORT-ALL + TEST-END-ALL):
        #   Chain 2 (Main + Optional):
        #     CH-18 (CENTRAL, CH-18X unlocked, Amelia x Duessel A-rank) ->
        #     [real SRAM] -> CH-18X (Turn 1..9 survival) ->
        #     [real SRAM] -> CH-FINAL (live combat BOSS-DREAM) ->
        #     MNC4 -> StartCharacterEndings (Amelia x Duessel paired card!)
        #   Chain 3 (Optional-Skipped + Retreat):
        #     CH-18 (RECKONING, CH-18X locked, Duessel retired) ->
        #     [real SRAM] -> CH-FINAL (live combat BOSS-DREAM) ->
        #     MNC4 -> StartCharacterEndings (solo fallback card!)
        #   Plus live trilingual CH-FINAL rendering across en / ja / zh-Hans!
        # ------------------------------------------------------------------
        endgame_chain: dict[str, Any] = {}
        endgame_results: dict[str, Any] = {}
        amelia_sup = (241, 0, 0, 0, 0, 0, 0)
        duessel_sup = (241, 0, 0, 0, 0, 0, 0)

        def _chfinal_live_boss_kill_frames() -> list[dict[str, Any]]:
            ff = _prep_to_idle_turn1()
            s1, t_m = _press_seq1(2500, ["A", "UP", "UP", "UP", "UP", "UP", "UP", "UP", "UP", "A"], step=18)
            ff.extend(s1)
            ff.extend([_tap1(t_m + 140, "UP"), _tap1(t_m + 190, "A")])  # Wait at (13,9)
            ff.extend(_end_turn_at(t_m + 280, "UP"))
            s2, t_m2 = _press_seq1(4850, ["A", "LEFT", "UP", "UP", "UP", "UP", "UP", "UP", "UP", "A"], step=18)  # (13,9) -> (12,2)
            ff.extend(s2)
            ff.extend([
                _tap1(t_m2 + 160, "A"), _tap1(t_m2 + 220, "A"), _tap1(t_m2 + 280, "A"),
                _tap(t_m2 + 380, "START", 6), _tap(t_m2 + 460, "START", 6),
            ])
            ff.extend(_end_turn_at(6400, "LEFT"))
            # Turn 3 at (12,2): finish BOSS-DREAM -> AFEV(EVFLAG_WIN, ..., EVFLAG_DEFEAT_BOSS) -> MNC4!
            ff.extend([_tap1(7900, "A"), _tap1(7950, "A"), _tap1(8010, "A"), _tap1(8070, "A"), _tap1(8130, "A")])
            ff.extend([_tap(x, "START", 6) for x in range(8800, 10000, 150)])
            ff.extend([_tap(x, "A", 4) for x in range(10050, 11100, 100)])
            ff.extend([_tap(x, "START", 6) for x in range(11300, 12000, 200)])
            return ff

        # Chain 2a: CH-18 (idx 19, CENTRAL, CH-18X open, Amelia x Duessel A-rank) -> MNC2(20) -> real SRAM!
        s_ch18 = td / "ch18_central_in.sav"
        s_after_ch18 = td / "after_ch18_central.sav"
        s_after_ch18x = td / "after_ch18x_central.sav"
        s_ch18.write_bytes(_build_grado_m10_sram(
            repo_root, 19,
            party_gold=38800,
            completed=True,
            perm_flags=(171, 175, 247, 198),  # GRADO_FLAG_CH18X_OPEN=1 (247)
            suspend_spec={
                "turn": 9, "cx": 9, "cy": 4,
                "blue": [
                    _pack_suspend_unit(0x12, 0x21, 20, 9, 4, 60, 60, 27, 25, 23, 28, 22, 30, spear, brave, ranks=(251,) * 8, supports=amelia_sup),
                    _pack_suspend_unit(0x1D, 0x35, 19, 10, 4, 60, 60, 28, 26, 26, 30, 26, 20, spear, ranks=(251,) * 8, supports=duessel_sup),
                ],
                "red": [_pack_suspend_unit(0xAA, 0x07, 11, 15, 11, 44, 44, 18, 14, 14, 16, 8, 0, ilance, ai1=3, ai2=3)],
            },
        ))
        f_ch18 = _emu_resume_frames() + [
            _tap1(1400, "UP"), _tap(1440, "A", 4), _tap1(1480, "UP"), _tap(1520, "A", 4),
        ] + [_tap(t_a, "A", 4) for t_a in range(1950, 3650, 120)] \
          + [_tap(t_s, "START", 6) for t_s in range(3700, 4200, 160)] \
          + [_tap(t_a, "A", 4) for t_a in range(4250, 4750, 120)]
        cp_c18 = _run_scen(td, "m10-ch18-to-ch18x", f_ch18, [
            {"name": "after_ch18", "frame": 4950, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x08", "size": 4},
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "0x03005258", "size": 1},
            ]},
        ], s_ch18, sram_out=s_after_ch18)
        c18 = cp_c18["after_ch18"]
        s18_ch, s18_gold = _sram_game0_header(s_after_ch18)
        if (
            c18["gplayst+0x0e"] != 20
            or c18["gplayst+0x08"] != 40800
            or (c18["0x03005258"] & 0x1E) != 0x02
            or s18_ch != 20
            or s18_gold != 40800
        ):
            raise M10VerificationError(f"M10 Stage 3 Chain 2a CH-18->CH-18X failed: {c18} sram=({s18_ch},{s18_gold})")
        endgame_chain["ch18_to_ch18x"] = {
            "chapter_before": 19,
            "chapter_after": c18["gplayst+0x0e"],
            "gold_after": c18["gplayst+0x08"],
            "committed_direction": "CENTRAL",
            "sram_saved_chapter": s18_ch,
        }

        # Chain 2b: Load UNMODIFIED s_after_ch18.sav -> CH-18X Turn 1..9 -> MNC2(21) -> real SRAM!
        f_ch18x = _prep_to_idle_turn1()
        for base_t in (2500, 4800, 6600, 8400, 10200, 11400, 12600, 13800):
            f_ch18x.extend(_end_turn_at(base_t, "UP"))
        f_ch18x.extend([_tap(x, "START", 6) for x in range(14500, 15500, 160)])
        f_ch18x.extend([_tap(x, "A", 4) for x in range(15580, 16300, 120)])
        cp_c18x = _run_scen(td, "m10-ch18x-to-chfinal-carried-sram", f_ch18x, [
            {"name": "after_ch18x", "frame": 16500, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x08", "size": 4},
                {"address": "gPlaySt+0x0E", "size": 1},
            ]},
        ], s_after_ch18, sram_out=s_after_ch18x)
        c18x = cp_c18x["after_ch18x"]
        s18x_ch, s18x_gold = _sram_game0_header(s_after_ch18x)
        if c18x["gplayst+0x0e"] != 21 or c18x["gplayst+0x08"] != 40800 or s18x_ch != 21 or s18x_gold != 40800:
            raise M10VerificationError(
                f"M10 Stage 3 Chain 2b carried-SRAM CH-18X->CH-FINAL failed: {c18x} sram=({s18x_ch},{s18x_gold})"
            )
        endgame_chain["ch18x_to_chfinal"] = {
            "carried_from_sram": True,
            "chapter_before": 20,
            "chapter_after": c18x["gplayst+0x0e"],
            "gold_persisted": c18x["gplayst+0x08"],
            "sram_saved_chapter": s18x_ch,
        }

        # Chain 2c: Load UNMODIFIED s_after_ch18x.sav -> CH-FINAL live BOSS-DREAM defeat -> MNC4 -> CE (paired!)
        f_chfin = _chfinal_live_boss_kill_frames()
        cp_fin_cen = _run_scen(td, "m10-chfinal-central-carried-sram", f_chfin, [
            {"name": "post_mnc4", "frame": 10600, "framebuffer": False, "probes": proc_probes},
            {"name": "ce_1", "frame": 12200, "framebuffer": False, "probes": proc_probes},
            {"name": "ce_2", "frame": 12500, "framebuffer": False, "probes": proc_probes},
            {"name": "ce_3", "frame": 12800, "framebuffer": False, "probes": proc_probes},
        ], s_after_ch18x)
        pm_cen = cp_fin_cen["post_mnc4"]
        ce_cp, ce_slot = None, None
        for cn in ("ce_1", "ce_2", "ce_3"):
            sl = _has_proc(cp_fin_cen[cn], char_endings_script_addr)
            if sl is not None:
                ce_cp, ce_slot = cp_fin_cen[cn], sl
                break
        if (
            (pm_cen["gplayst+0x14"] & 0x20) != 0x20
            or (pm_cen["0x03005258"] & 0x1E) != 0x02
            or (pm_cen["0x0300525f"] & 0x03) != 0x03  # CH18X_CLEAR (bit 0) + FINAL_SEALED (bit 1)
            or (pm_cen["0x03005263"] & 0x03) != 0x03
            or ce_slot is None
            or ce_cp is None
        ):
            raise M10VerificationError(f"M10 Stage 3 Chain 2c CENTRAL carried-SRAM CH-FINAL failed: pm={pm_cen} ce={ce_slot}")
        cen_ent_ptr = ce_cp[f"sprocarray+0x{ce_slot * 0x6c + 0x30:x}"]
        cen_ent_idx = validate_character_ending_pointer(
            cen_ent_ptr,
            char_endings_table_addr,
            expect_kind="paired",
            label="M10 Stage 3 Chain 2c CENTRAL",
        )
        endgame_results["CENTRAL"] = {
            "carried_from_sram": True,
            "ch18x_clear_carried": True,
            "mnc4_complete": True,
            "character_endings_active": True,
            "ending_entry_index": cen_ent_idx,
            "paired_card_active": True,
            "party_gold": pm_cen["gplayst+0x08"],
        }

        # Chain 3: Optional-skipped carried-forward SRAM CH-18 (RECKONING, Duessel retired) -> CH-FINAL -> MNC4 -> CE (solo!)
        s_ch18_skip = td / "ch18_reckoning_skip_in.sav"
        s_after_skip = td / "after_ch18_reckoning_skip.sav"
        s_ch18_skip.write_bytes(_build_grado_m10_sram(
            repo_root, 19,
            party_gold=37800,
            completed=True,
            perm_flags=(172, 175, 176, 177, 178, 180, 199),  # NO flag 247 (CH18X locked!); Duessel retired (176)!
            suspend_spec={
                "turn": 9, "cx": 9, "cy": 4,
                "blue": [
                    _pack_suspend_unit(0x12, 0x21, 20, 9, 4, 60, 60, 27, 25, 23, 28, 22, 30, spear, brave, ranks=(251,) * 8, supports=amelia_sup),
                    _pack_suspend_unit(0x1D, 0x35, 19, 10, 4, 60, 60, 28, 26, 26, 30, 26, 20, spear, ranks=(251,) * 8, supports=duessel_sup),
                ],
                "red": [_pack_suspend_unit(0xAA, 0x07, 11, 15, 11, 44, 44, 18, 14, 14, 16, 8, 0, ilance, ai1=3, ai2=3)],
            },
        ))
        f_ch18_skip = _emu_resume_frames() + [
            _tap1(1400, "UP"), _tap(1440, "A", 4), _tap1(1480, "UP"), _tap(1520, "A", 4),
            _tap(1900, "START", 6), _tap1(2080, "DOWN"), _tap1(2130, "DOWN"), _tap1(2180, "DOWN"),
        ] + [_tap(t_a, "A", 4) for t_a in range(2250, 3650, 120)] \
          + [_tap(t_s, "START", 6) for t_s in range(3700, 4200, 160)] \
          + [_tap(t_a, "A", 4) for t_a in range(4250, 4750, 120)]
        cp_c18_skip = _run_scen(td, "m10-ch18-skip-to-chfinal", f_ch18_skip, [
            {"name": "after_ch18_skip", "frame": 4950, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x08", "size": 4},
                {"address": "gPlaySt+0x0E", "size": 1},
                {"address": "0x03005258", "size": 1},
            ]},
        ], s_ch18_skip, sram_out=s_after_skip)
        c18_sk = cp_c18_skip["after_ch18_skip"]
        ssk_ch, ssk_gold = _sram_game0_header(s_after_skip)
        if (
            c18_sk["gplayst+0x0e"] != 21
            or c18_sk["gplayst+0x08"] != 39800
            or (c18_sk["0x03005258"] & 0x1E) != 0x10
            or ssk_ch != 21
            or ssk_gold != 39800
        ):
            raise M10VerificationError(
                f"M10 Stage 3 Chain 3a optional-skipped CH-18->CH-FINAL failed: {c18_sk} sram=({ssk_ch},{ssk_gold})"
            )
        endgame_chain["ch18_skip_to_chfinal"] = {
            "chapter_before": 19,
            "chapter_after": c18_sk["gplayst+0x0e"],
            "optional_ch18x_skipped": True,
            "gold_after": c18_sk["gplayst+0x08"],
            "committed_direction": "RECKONING",
            "sram_saved_chapter": ssk_ch,
        }

        # Load UNMODIFIED s_after_skip.sav -> CH-FINAL live BOSS-DREAM defeat -> MNC4 -> CE (solo fallback!)
        cp_fin_rec = _run_scen(td, "m10-chfinal-reckoning-carried-sram", f_chfin, [
            {"name": "post_mnc4", "frame": 10600, "framebuffer": False, "probes": proc_probes},
            {"name": "ce_1", "frame": 12200, "framebuffer": False, "probes": proc_probes},
            {"name": "ce_2", "frame": 12500, "framebuffer": False, "probes": proc_probes},
            {"name": "ce_3", "frame": 12800, "framebuffer": False, "probes": proc_probes},
        ], s_after_skip)
        pm_rec = cp_fin_rec["post_mnc4"]
        ce_cp, ce_slot = None, None
        for cn in ("ce_1", "ce_2", "ce_3"):
            sl = _has_proc(cp_fin_rec[cn], char_endings_script_addr)
            if sl is not None:
                ce_cp, ce_slot = cp_fin_rec[cn], sl
                break
        if (
            (pm_rec["gplayst+0x14"] & 0x20) != 0x20
            or (pm_rec["0x03005258"] & 0x1E) != 0x10
            or (pm_rec["0x0300525f"] & 0x03) != 0x02  # FINAL_SEALED set, CH18X_CLEAR == 0!
            or (pm_rec["0x03005263"] & 0x03) != 0x03
            or ce_slot is None
            or ce_cp is None
        ):
            raise M10VerificationError(f"M10 Stage 3 Chain 3b RECKONING carried-SRAM CH-FINAL failed: pm={pm_rec} ce={ce_slot}")
        rec_ent_ptr = ce_cp[f"sprocarray+0x{ce_slot * 0x6c + 0x30:x}"]
        rec_ent_idx = validate_character_ending_pointer(
            rec_ent_ptr,
            char_endings_table_addr,
            expect_kind="solo",
            label="M10 Stage 3 Chain 3b RECKONING",
        )
        endgame_results["RECKONING"] = {
            "carried_from_sram": True,
            "ch18x_clear_carried": False,
            "mnc4_complete": True,
            "character_endings_active": True,
            "ending_entry_index": rec_ent_idx,
            "paired_card_active": False,
            "party_gold": pm_rec["gplayst+0x08"],
        }

        # Live trilingual CH-FINAL rendering across en / ja / zh-Hans
        trilingual_end: dict[str, Any] = {}
        for loc_name, loc_id, exp_prefix in (
            ("en",      0, b"The Drea"),
            ("ja",      1, "帝国の".encode("utf-8")[:8]),
            ("zh-Hans", 2, "帝国之".encode("utf-8")[:8]),
        ):
            exp_w0, exp_w1 = struct.unpack("<II", exp_prefix)
            s_loc = td / f"chfinal_loc_{loc_name}.sav"
            s_loc.write_bytes(_build_grado_m10_sram(
                repo_root, 21,
                locale_id=loc_id,
                party_gold=42300,
                perm_flags=(166, 220, 171, 175, 247),
                suspend_spec={
                    "turn": 1, "cx": 14, "cy": 3,
                    "blue": [_pack_suspend_unit(0x12, 0x08, 20, 14, 3, 60, 60, 30, 30, 30, 30, 30, 30, slance)],
                    "red": [_pack_suspend_unit(0x6C, 0x62, 20, 14, 2, 72, 1, 24, 20, 18, 22, 22, 0, naglfar, ai1=3, ai2=3)],
                },
            ))
            f_loc = _emu_resume_frames() + [
                {"start": 1400, "end": 1405, "keys": ["A"]},
                {"start": 1440, "end": 1445, "keys": ["A"]},
                {"start": 1480, "end": 1485, "keys": ["A"]},
                {"start": 1520, "end": 1525, "keys": ["A"]},
                {"start": 1560, "end": 1565, "keys": ["A"]},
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
                {"address": "sCurrentLocale", "size": 1},
                {"address": "sActiveMsgLocale", "size": 1},
                {"address": "sMsgString", "size": 4},
                {"address": "sMsgString+0x04", "size": 4},
            ] + [{"address": f"sProcArray+0x{i * 0x6C:X}", "size": 4} for i in range(16)]
            cp_loc = _run_scen(td, f"m10-chfinal-loc-{loc_name}", f_loc, [
                {"name": "rendering", "frame": 2920, "framebuffer": False, "probes": loc_probes},
                {"name": "complete", "frame": 4850, "framebuffer": False, "probes": loc_probes},
            ], s_loc)
            er, ec = cp_loc["rendering"], cp_loc["complete"]
            if (
                er["scurrentlocale"] != loc_id
                or er["sactivemsglocale"] != loc_id
                or _has_proc(er, box_dialogue_script_addr, 16) is None
                or er["smsgstring"] != exp_w0
                or er["smsgstring+0x04"] != exp_w1
                or (ec["gplayst+0x14"] & 0x20) != 0x20
                or _has_proc(ec, credits_script_addr, 16) is None
            ):
                raise M10VerificationError(f"M10 Stage 3 trilingual {loc_name} failed: er={er} ec={ec}")
            trilingual_end[loc_name] = {
                "locale_id": loc_id,
                "box_dialogue_active": True,
                "decoded_utf8_prefix_hex": f"{exp_w0:08X}{exp_w1:08X}",
                "mnc4_complete": True,
                "credits_active": True,
            }

        continuous_chains = check_m10_continuous_emulator_chains(
            rom_p,
            elf_p,
            repo_root=repo_root,
            verify_binding=False,
        )

        legal_verified = bool(continuous_chains.get("legal_playable_alpha_verified"))
        if not legal_verified:
            raise M10VerificationError(
                "M10 emulator qualification failed: zero-cheat legal_full (22-ch) and "
                "legal_main (20-ch) campaigns must BOTH pass with legal_playable_alpha_verified=True"
            )

        return {
            "status": "ok",
            "release_qualification_status": RELEASE_QUALIFICATION_STATUS,
            "legal_playable_alpha_verified": True,
            "remaining_alpha_criteria": [],
            "rom": str(rom_p.relative_to(repo_root)) if rom_p.is_relative_to(repo_root) else str(rom_p),
            "stage1_ch00_new_game_trilingual": ch00_results,
            "stage2_mid_campaign_checkpoints": mid_results,
            "stage3_endgame_transitions": endgame_chain,
            "stage3_endgame_directions_and_supports": endgame_results,
            "stage3_endgame_trilingual": trilingual_end,
            "stage4_terrain_passability_self_test": continuous_chains["terrain_passability_self_test"],
            "stage4_transition_smoke": continuous_chains["transition_smoke"],
            "stage4_legal_gameplay_campaigns": continuous_chains["legal_gameplay_campaigns"],
            "remaining_for_beta_rc_publish": REMAINING_FOR_BETA_RC_PUBLISH,
        }


def check_all(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    return {
        "release_qualification_status": RELEASE_QUALIFICATION_STATUS,
        "assets_and_catalog": check_m10_integrated_assets_and_catalog(repo_root),
        "native": check_m10_native(repo_root),
        "profiles_and_budgets": check_m10_profiles_and_budgets(repo_root),
        "remaining_for_beta_rc_publish": REMAINING_FOR_BETA_RC_PUBLISH,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restoration of Grado M10 (#338) Complete Playable Alpha verifier")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for c in ("check-assets", "check-native", "check-budgets", "check-all"):
        sub.add_parser(c)
    p_emu = sub.add_parser("check-m10-emulator")
    p_emu.add_argument("--rom", type=Path, default=None)
    p_emu.add_argument("--elf", type=Path, default=None)
    p_cont = sub.add_parser("check-m10-continuous")
    p_cont.add_argument("--rom", type=Path, default=None)
    p_cont.add_argument("--elf", type=Path, default=None)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-assets":
            res = check_m10_integrated_assets_and_catalog()
        elif args.cmd == "check-native":
            res = check_m10_native()
        elif args.cmd == "check-budgets":
            res = check_m10_profiles_and_budgets()
        elif args.cmd == "check-m10-emulator":
            res = check_m10_emulator(args.rom, args.elf)
        elif args.cmd == "check-m10-continuous":
            res = check_m10_continuous_emulator_chains(args.rom, args.elf)
        else:
            res = check_all()
    except M10VerificationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
