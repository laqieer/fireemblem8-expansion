"""Authoritative read-only game data loader for Restoration of Grado wiki generation.

Extracts all player-facing game data directly from the repository's live
Restoration of Grado and framework source files so every stat, growth, item,
class, shop, chest, village, reinforcement, support, choice, ending, and
trilingual string (`zh-Hans`, `en`, `ja`) matches the compiled ROM exactly.
"""

from __future__ import annotations

import importlib.util
import json
from dataclasses import dataclass, field
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET
from typing import Any

from scripts.localization.game_catalog import build as game_catalog_build

LOCALES: tuple[str, ...] = ("zh-Hans", "en", "ja")
LOCALE_SLUG: dict[str, str] = {
    "zh-Hans": "ZH",
    "en": "EN",
    "ja": "JA",
}

CHAPTER_ORDER: tuple[tuple[str, str, str, int], ...] = (
    # (ch_key, page_slug, event_file, chapter_ordinal)
    ("CH00",    "Ch00",    "ch00_events.c",    0),
    ("CH01",    "Ch01",    "ch01_events.c",    1),
    ("CH02",    "Ch02",    "ch02_events.c",    2),
    ("CH03",    "Ch03",    "ch03_events.c",    3),
    ("CH04",    "Ch04",    "ch04_events.c",    4),
    ("CH05",    "Ch05",    "ch05_events.c",    5),
    ("CH05X",   "Ch05x",   "ch05x_events.c",   6),
    ("CH06",    "Ch06",    "ch06_events.c",    7),
    ("CH07",    "Ch07",    "ch07_events.c",    8),
    ("CH08",    "Ch08",    "ch08_events.c",    9),
    ("CH09",    "Ch09",    "ch09_events.c",    10),
    ("CH10",    "Ch10",    "ch10_events.c",    11),
    ("CH11",    "Ch11",    "ch11_events.c",    12),
    ("CH12",    "Ch12",    "ch12_events.c",    13),
    ("CH13",    "Ch13",    "ch13_events.c",    14),
    ("CH14",    "Ch14",    "ch14_events.c",    15),
    ("CH15",    "Ch15",    "ch15_events.c",    16),
    ("CH16",    "Ch16",    "ch16_events.c",    17),
    ("CH17",    "Ch17",    "ch17_events.c",    18),
    ("CH18",    "Ch18",    "ch18_events.c",    19),
    ("CH18X",   "Ch18x",   "ch18x_events.c",   20),
    ("CHFINAL", "ChFinal", "chfinal_events.c", 21),
)

CHAPTER_TITLE_SEG: dict[str, str] = {
    "CH00": "UI-TITLE-CH-00",
    "CH01": "UI-TITLE-CH-01",
    "CH02": "UI-TITLE-CH-02",
    "CH03": "UI-TITLE-CH-03",
    "CH04": "UI-TITLE-CH-04",
    "CH05": "UI-TITLE-CH-05",
    "CH05X": "UI-TITLE-CH-05X",
    "CH06": "UI-TITLE-CH-06",
    "CH07": "UI-TITLE-CH-07",
    "CH08": "UI-TITLE-CH-08",
    "CH09": "UI-TITLE-CH-09",
    "CH10": "UI-TITLE-CH-10",
    "CH11": "UI-TITLE-CH-11",
    "CH12": "UI-TITLE-CH-12",
    "CH13": "UI-TITLE-CH-13",
    "CH14": "UI-TITLE-CH-14",
    "CH15": "UI-TITLE-CH-15",
    "CH16": "UI-TITLE-CH-16",
    "CH17": "UI-TITLE-CH-17",
    "CH18": "UI-TITLE-CH-18",
    "CH18X": "UI-TITLE-CH-18X",
    "CHFINAL": "UI-TITLE-CH-FINAL",
}

CHAPTER_OBJ_SEG: dict[str, str] = {
    k: v.replace("UI-TITLE-", "UI-OBJ-") for k, v in CHAPTER_TITLE_SEG.items()
}

TILE_CONFIG_ID_TO_NUM: dict[int, int] = {
    3: 1,
    16: 2,
    26: 3,
    48: 4,
    62: 5,
    68: 6,
    97: 8,
    123: 10,
}

CHAPTER_DIMS: dict[str, tuple[int, int]] = {
    "CH00": (16, 12), "CH01": (17, 12), "CH02": (16, 12), "CH03": (17, 13),
    "CH04": (18, 13), "CH05": (17, 12), "CH05X": (15, 11), "CH06": (24, 16),
    "CH07": (22, 17), "CH08": (24, 18), "CH09": (22, 16), "CH10": (22, 16),
    "CH11": (26, 17), "CH12": (24, 17), "CH13": (24, 18), "CH14": (25, 18),
    "CH15": (24, 16), "CH16": (26, 18), "CH17": (26, 18), "CH18": (26, 18),
    "CH18X": (24, 17), "CHFINAL": (26, 20),
}

WPN_RANK_LETTER: dict[str, str] = {
    "WPN_EXP_0": "-",
    "WPN_EXP_E": "E",
    "WPN_EXP_D": "D",
    "WPN_EXP_C": "C",
    "WPN_EXP_B": "B",
    "WPN_EXP_A": "A",
    "WPN_EXP_S": "S",
}
WPN_RANK_ORDER: dict[str, int] = {
    "WPN_EXP_0": 0,
    "WPN_EXP_E": 1,
    "WPN_EXP_D": 2,
    "WPN_EXP_C": 3,
    "WPN_EXP_B": 4,
    "WPN_EXP_A": 5,
    "WPN_EXP_S": 6,
}

# Playable unit join overrides explicitly applied by chapter scripts when recruited
PLAYABLE_JOIN_SPECS: dict[str, tuple[str, str, dict[str, str]]] = {
    # slug: (join_chapter_key, unit_array_name, rank_floors)
    "AMELIA":   ("CH00", "sGradoCh00PlayerUnits",   {}),
    "DUESSEL":  ("CH00", "sGradoCh00PlayerUnits",   {}),
    "NATASHA":  ("CH00", "sGradoCh00PlayerUnits",   {}),
    "REVA":     ("CH01", "sGradoCh01RevaJoin",      {}),
    "ODO":      ("CH02", "sGradoCh02NpcUnits",      {}),
    "PERRIN":   ("CH02", "sGradoCh02NpcUnits",      {}),
    "KNOLL":    ("CH02", "sGradoCh02KnollJoin",     {}),
    "CORMAG":   ("CH03", "sGradoCh03CormagJoin",    {}),
    "REIN":     ("CH04", "sGradoCh04NpcUnits",      {}),
    "VERA":     ("CH05", "sGradoCh05VeraNpc",       {}),
    "FRANZ":    ("CH06", "sGradoCh06EnvoysJoin",    {}),
    "VANESSA":  ("CH06", "sGradoCh06EnvoysJoin",    {}),
    "NEIMI":    ("CH06", "sGradoCh06EnvoysJoin",    {}),
    "COLM":     ("CH06", "sGradoCh06EnvoysJoin",    {}),
    "FALK":     ("CH07", "sGradoCh07FalkNpc",       {}),
    "HALRIC":   ("CH08", "sGradoCh08NpcUnits",      {}),
    "GERIK":    ("CH08", "sGradoCh08MercJoin",      {}),
    "MARISA":   ("CH08", "sGradoCh08MercJoin",      {"ITYPE_SWORD": "WPN_EXP_C"}),
    "TETHYS":   ("CH08", "sGradoCh08MercJoin",      {}),
    "ELNA":     ("CH09", "sGradoCh09NpcUnits",      {}),
    "ARTUR":    ("CH09", "sGradoCh09NpcUnits",      {}),
    "SALEH":    ("CH12", "sGradoCh12SalehEwanJoin", {}),
    "EWAN":     ("CH12", "sGradoCh12SalehEwanJoin", {}),
    "TANA":     ("CH13", "sGradoCh13TanaJoin",      {"ITYPE_LANCE": "WPN_EXP_A"}),
    "LARACHEL": ("CH15", "sGradoCh15RaustenJoin",   {"ITYPE_STAFF": "WPN_EXP_C", "ITYPE_LIGHT": "WPN_EXP_C"}),
    "DOZLA":    ("CH15", "sGradoCh15RaustenJoin",   {}),
}


def clean_fe8_text(raw: str, locale: str = "en") -> str:
    """Strip FE8 control tags for clean Markdown prose while preserving natural spacing."""
    nl_join = "" if locale in ("zh-Hans", "ja") else " "
    text = raw.replace("[NL2]", nl_join).replace("[NL]", nl_join)
    text = re.sub(r"\[[^\]]*\]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_fe8_dialogue_lines(raw: str, locale: str = "en") -> list[str]:
    """Convert FE8 dialogue script into readable paragraphs without raw control tags."""
    nl_join = "" if locale in ("zh-Hans", "ja") else " "
    s = raw.replace("[X]", "")
    s = re.sub(r"\[Open[^\]]*\]|\[LoadFace\]\[[^\]]*\]|\[ClearFace\]|\[Move[^\]]*\]", "\n", s)
    s = s.replace("[BreakTalk]", "\n")
    s = s.replace("[A]", "\n").replace("[NL2]", "\n").replace("[NL]", nl_join)
    s = s.replace("[....]", "……" if locale in ("zh-Hans", "ja") else "...")
    s = s.replace("[.....]", "……" if locale in ("zh-Hans", "ja") else "...")
    s = re.sub(r"\[[^\]]*\]", "", s)
    lines = []
    for part in s.splitlines():
        cleaned = re.sub(r"\s+", " ", part).strip()
        if cleaned:
            lines.append(cleaned)
    return lines


def _extract_balanced_braces(text: str, start_idx: int) -> tuple[str, int]:
    """Return substring inside `{...}` starting at `start_idx` and index right after `}`."""
    assert text[start_idx] == "{"
    depth = 0
    i = start_idx
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start_idx + 1 : i], i + 1
        i += 1
    raise ValueError(f"Unbalanced braces starting at offset {start_idx}")


def _strip_c_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"//[^\n]*", "", text)
    return text


@dataclass
class UnitDef:
    char_index: str
    class_index: str
    allegiance: str
    level: int
    autolevel: bool
    x: int
    y: int
    item_drop: bool
    items: list[str]
    ai: list[str]


@dataclass
class PlayableCharacter:
    slug: str
    fe8_char: str
    grado_char: str
    role: str  # core / original / returning
    defeat_rule: str  # game_over / core_retreater / permadeath
    names: dict[str, str]
    descs: dict[str, str]
    join_chapter: str
    join_class: str
    join_level: int
    default_class: str
    base_level: int
    portrait_id: int
    affinity: str
    base_stats: dict[str, int]  # hp, pow, skl, spd, lck, def, res, con, mov (exact joining stats!)
    growths: dict[str, int]     # hp, pow, skl, spd, lck, def, res
    weapon_ranks: dict[str, str]
    join_items: list[str]
    attributes: list[str]
    supports: list[tuple[str, int, int]]  # (partner_slug, base_exp, growth_exp)


@dataclass
class BossAppearance:
    chapter: str
    class_id: str
    level: int
    base_stats: dict[str, int]
    items: list[str]
    item_drop: bool


@dataclass
class BossRecord:
    grado_char: str
    fe8_char: str
    chapters: list[str]
    names: dict[str, str]
    descs: dict[str, str]
    class_id: str
    level: int
    base_stats: dict[str, int]
    weapon_ranks: dict[str, str]
    items_by_chapter: dict[str, list[str]]
    drops_by_chapter: dict[str, bool]
    appearances: list[BossAppearance] = field(default_factory=list)


@dataclass
class ShopRecord:
    chapter: str
    kind: str  # armory / vendor / secret
    x: int
    y: int
    symbol: str
    items: list[str]


@dataclass
class AreaEvent:
    index: str  # A, B, C, ...
    x1: int
    y1: int
    x2: int
    y2: int
    script: str
    labels: dict[str, str]  # zh-Hans, en, ja description


@dataclass
class ReinforcementWave:
    array_name: str
    phase_labels: dict[str, str]      # e.g. Turn 3 Enemy Phase — Wave 1 (Normal)
    condition_labels: dict[str, str]  # e.g. Normal mode / Baldric active
    units: list[UnitDef]


@dataclass
class ChapterData:
    key: str
    slug: str
    ordinal: int
    event_file: str
    titles: dict[str, str]
    objectives: dict[str, str]
    width: int
    height: int
    obj1_id: int
    palette_id: int
    tile_config_id: int
    obj_anim_id: int
    tile_config_num: int
    has_prep: bool
    goal_type: str
    goal_turns: int
    dest_pos: tuple[int, int]
    easy_malus: int
    hard_bonus: int
    bgm_blue: str
    bgm_red: str
    deploy_limit: int
    unit_arrays: dict[str, list[UnitDef]]
    player_start_units: list[UnitDef]
    npc_units: list[UnitDef]
    initial_enemies_normal: list[UnitDef]
    initial_enemies_easy: list[UnitDef]
    reinforcement_waves: list[ReinforcementWave]
    shops: list[ShopRecord]
    villages: list[tuple[int, int, str]]
    houses: list[tuple[int, int, str]]
    chests: list[tuple[int, int, str]]
    talks: list[tuple[str, str, str]]
    turns: list[tuple[int, int, str, str]]
    areas: list[tuple[int, int, int, int, str]]
    area_events: list[AreaEvent]
    seize_pos: tuple[int, int] | None
    metatile_grid: list[list[int]]
    terrain_grid: list[list[str]]


class TrilingualResolver:
    """Resolve any FE8/Grado numeric text ID or Grado segment ID into en/ja/zh-Hans."""

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = repo_root
        grado_text = repo_root / "examples/restoration-of-grado/text"
        bindings = json.loads((grado_text / "bindings.json").read_text(encoding="utf-8"))
        self.bindings: dict[str, Any] = bindings
        self.segment_to_msg_id: dict[str, int] = {}
        self.msg_id_to_segment: dict[int, str] = {}
        base_count = 3414
        for seg in bindings["segments"]:
            local_id = int(seg["msg_id"], 16)
            tid = base_count + (local_id - 1)
            self.segment_to_msg_id[seg["segment_id"]] = tid
            self.msg_id_to_segment[tid] = seg["segment_id"]

        target_count = base_count + len(bindings["segments"])
        self.en_entries = game_catalog_build.load_english_source_entries(
            grado_text / "release_texts.txt",
            grado_text / "textdefs.txt",
            target_count=target_count,
        )
        mapping = game_catalog_build._load_mapping(
            grado_text / "release_mapping.json",
            target_count=target_count,
            repo_root=repo_root,
        )
        self.rows_by_id = {r.target_id: r for r in mapping.rows}
        self.ja_idx = game_catalog_build._load_indexed(repo_root / "texts/locales/ja/indexed.txt")
        self.zh_idx = game_catalog_build._load_indexed(repo_root / "texts/locales/zh-Hans/indexed.txt")
        self.zh_raw = game_catalog_build._load_raw_records(repo_root / "texts/locales/zh-Hans/raw.json")
        self.ja_raw = game_catalog_build._load_ja_raw_records(
            repo_root / "texts/locales/ja/raw.json",
            expected_repository=game_catalog_build.PINNED_SOURCE_REPOSITORY,
            expected_revision=game_catalog_build.PINNED_SOURCE_REVISION,
        )
        self.authored = game_catalog_build._load_authored_catalogs(
            {
                "ja": grado_text / "release_authored_ja.json",
                "zh-Hans": grado_text / "release_authored_zh_hans.json",
            },
            repo_root=repo_root,
        )
        self.grado_catalogs: dict[str, dict[str, str]] = {
            loc: json.loads((grado_text / f"catalog.{loc}.json").read_text(encoding="utf-8"))["strings"]
            for loc in LOCALES
        }

    def raw_by_id(self, tid: int, locale: str) -> str:
        if tid <= 0 or tid >= len(self.en_entries):
            return ""
        if locale == "en":
            return self.en_entries[tid].source_text
        row = self.rows_by_id.get(tid)
        if row is None:
            return self.en_entries[tid].source_text
        sk = row.source_kind
        src = row.source
        if sk == "authored":
            key = src.get("translation_key") or src.get("id")
            if key in self.authored[locale]:
                return self.authored[locale][key]
            if key in self.grado_catalogs[locale]:
                return self.grado_catalogs[locale][key]
        if sk == "indexed":
            sid = int(src["id"], 16) if isinstance(src["id"], str) else int(src["id"])
            return (self.ja_idx if locale == "ja" else self.zh_idx)[sid]
        if sk == "raw":
            return (self.ja_raw if locale == "ja" else self.zh_raw)[src["id"]]
        if sk == "per_locale":
            sub = src[locale]
            sub_k = sub["kind"]
            if sub_k == "authored":
                key = sub.get("translation_key") or sub.get("id")
                return self.authored[locale].get(key, self.grado_catalogs[locale].get(key, ""))
            if sub_k == "indexed":
                sid = int(sub["id"], 16) if isinstance(sub["id"], str) else int(sub["id"])
                return (self.ja_idx if locale == "ja" else self.zh_idx)[sid]
            if sub_k == "raw":
                return (self.ja_raw if locale == "ja" else self.zh_raw)[sub["id"]]
        return self.en_entries[tid].source_text

    def text_by_id(self, tid: int, locale: str) -> str:
        return clean_fe8_text(self.raw_by_id(tid, locale), locale)

    def all_locales_by_id(self, tid: int) -> dict[str, str]:
        return {loc: self.text_by_id(tid, loc) for loc in LOCALES}

    def raw_segment(self, segment_id: str, locale: str) -> str:
        return self.grado_catalogs[locale][segment_id]

    def text_segment(self, segment_id: str, locale: str) -> str:
        return clean_fe8_text(self.grado_catalogs[locale][segment_id], locale)

    def all_locales_segment(self, segment_id: str) -> dict[str, str]:
        return {loc: self.text_segment(segment_id, loc) for loc in LOCALES}


@dataclass
class VanillaRecruitEntry:
    route: str      # "both", "eirika", or "ephraim"
    class_id: str
    level: int
    autolevel: bool


@dataclass
class GradoGameData:
    repo_root: Path
    resolver: TrilingualResolver
    chapter_asset_table: list[str]
    grado_to_fe8_char: dict[str, str]
    fe8_char_to_cid: dict[str, int]
    vanilla_characters_raw: dict[str, dict[str, Any]]
    vanilla_recruits: dict[str, list[VanillaRecruitEntry]]
    characters_raw: dict[str, dict[str, Any]]
    characters_by_cid: dict[int, dict[str, Any]]
    classes: list[dict[str, Any]]
    classes_by_id: dict[str, dict[str, Any]]
    items: list[dict[str, Any]]
    items_by_id: dict[str, dict[str, Any]]
    item_bonuses: dict[str, dict[str, int]]
    promo_branches: dict[str, list[str]]
    affinity_bonuses: list[dict[str, Any]]
    weapon_triangle: list[dict[str, Any]]
    terrain_stats: dict[str, dict[str, int]]  # field -> terrain -> int (common)
    terrain_flier_stats: dict[str, dict[str, int]]
    move_costs: dict[str, dict[str, int]]  # profile -> terrain -> cost
    playable: list[PlayableCharacter]
    playable_by_slug: dict[str, PlayableCharacter]
    bosses: list[BossRecord]
    chapters: list[ChapterData]
    chapters_by_key: dict[str, ChapterData]
    support_policy: dict[str, Any]
    support_themes: dict[str, dict[str, str]]  # sup_id -> locale -> theme
    support_records: dict[str, dict[str, Any]]  # owner fe8_char -> record
    paired_ending_variants: list[tuple[str, str, dict[str, str]]]
    solo_ending_variants: list[tuple[str, str, dict[str, str]]]


def _parse_char_constants(repo_root: Path) -> tuple[dict[str, str], dict[str, int]]:
    roster_text = _strip_c_comments(
        (repo_root / "examples/restoration-of-grado/include/grado_roster.h").read_text(encoding="utf-8")
    )
    grado_to_fe8: dict[str, str] = {}
    for m in re.finditer(r"(GRADO_CHAR_\w+)\s*=\s*(CHARACTER_\w+|0x[0-9A-Fa-f]+|\d+)", roster_text):
        grado_to_fe8[m.group(1)] = m.group(2)

    char_h = _strip_c_comments((repo_root / "include/constants/characters.h").read_text(encoding="utf-8"))
    fe8_to_cid: dict[str, int] = {}
    cur = 0
    enum_m = re.search(r"enum\s*\{(.*?)\};", char_h, re.S)
    if enum_m:
        for tok in enum_m.group(1).split(","):
            tok = tok.strip()
            if not tok:
                continue
            if "=" in tok:
                k, v = [p.strip() for p in tok.split("=", 1)]
                cur = int(v, 0)
                fe8_to_cid[k] = cur
            else:
                fe8_to_cid[tok] = cur
            cur += 1
    return grado_to_fe8, fe8_to_cid


def _parse_item_bonuses(repo_root: Path) -> dict[str, dict[str, int]]:
    text = _strip_c_comments((repo_root / "src/data_itembonus.c").read_text(encoding="utf-8"))
    out: dict[str, dict[str, int]] = {}
    for m in re.finditer(r"struct\s+ItemStatBonuses\s+(ItemBonus_\w+)\s*=\s*\{(.*?)\};", text, re.S):
        bonuses: dict[str, int] = {}
        for fm in re.finditer(r"\.(\w+)Bonus\s*=\s*(-?\d+)", m.group(2)):
            bonuses[fm.group(1)] = int(fm.group(2))
        out[m.group(1)] = bonuses
    return out


def _parse_promo_branches(repo_root: Path) -> dict[str, list[str]]:
    text = _strip_c_comments((repo_root / "src/classchg-data.c").read_text(encoding="utf-8"))
    m = re.search(r"gPromoJidLut\[\]\[2\]\s*=\s*\{(.*?)\n\};", text, re.S)
    out: dict[str, list[str]] = {}
    if m:
        for em in re.finditer(r"\[(CLASS_\w+)\]\s*=\s*\{([^}]+)\}", m.group(1)):
            targets = re.findall(r"CLASS_\w+", em.group(2))
            if targets:
                out[em.group(1)] = targets
    return out


def _parse_affinity_bonuses(repo_root: Path) -> list[dict[str, Any]]:
    text = _strip_c_comments((repo_root / "src/bmreliance-data.c").read_text(encoding="utf-8"))
    m = re.search(r"gAffinityBonuses\[\]\s*=\s*\{(.*?)\n\};", text, re.S)
    out: list[dict[str, Any]] = []
    if not m:
        return out
    body = m.group(1)
    idx = 0
    while idx < len(body):
        brace = body.find("{", idx)
        if brace < 0:
            break
        block, idx = _extract_balanced_braces(body, brace)
        am = re.search(r"\.affinity\s*=\s*(UNIT_AFFIN_\w+)", block)
        if not am:
            continue
        rec: dict[str, Any] = {"affinity": am.group(1)}
        for field_name in ("bonusAttack", "bonusDefense", "bonusHit", "bonusAvoid", "bonusCrit", "bonusDodge"):
            fm = re.search(rf"\.{field_name}\s*=\s*(-?\d+)", block)
            rec[field_name] = int(fm.group(1)) if fm else 0
        out.append(rec)
    return out


def _parse_unit_definition_arrays(c_text: str) -> dict[str, list[UnitDef]]:
    clean = _strip_c_comments(c_text)
    out: dict[str, list[UnitDef]] = {}
    pat = re.compile(r"struct\s+UnitDefinition\s+(?:CONST_DATA\s+)?(\w+)\[\]\s*=\s*\{")
    for m in pat.finditer(clean):
        arr_name = m.group(1)
        body, _ = _extract_balanced_braces(clean, m.end() - 1)
        units: list[UnitDef] = []
        idx = 0
        while idx < len(body):
            brace = body.find("{", idx)
            if brace < 0:
                break
            entry, idx = _extract_balanced_braces(body, brace)
            cm = re.search(r"\.charIndex\s*=\s*([A-Za-z0-9_]+)", entry)
            if not cm or cm.group(1) == "0":
                continue
            def _s(field_name: str, default: str = "") -> str:
                fm = re.search(rf"\.{field_name}\s*=\s*([A-Za-z0-9_]+)", entry)
                return fm.group(1) if fm else default
            def _i(field_name: str, default: int = 0) -> int:
                fm = re.search(rf"\.{field_name}\s*=\s*(-?(?:0x[0-9A-Fa-f]+|\d+))", entry)
                return int(fm.group(1), 0) if fm else default
            items_m = re.search(r"\.items\s*=\s*\{([^}]*)\}", entry)
            items = [x for x in re.findall(r"ITEM_\w+", items_m.group(1)) if x != "ITEM_NONE"] if items_m else []
            ai_m = re.search(r"\.ai\s*=\s*\{([^}]*)\}", entry)
            ai = [x.strip() for x in ai_m.group(1).split(",") if x.strip()] if ai_m else []
            units.append(UnitDef(
                char_index=cm.group(1),
                class_index=_s("classIndex"),
                allegiance=_s("allegiance"),
                level=_i("level", 1),
                autolevel=_s("autolevel") in ("TRUE", "1"),
                x=_i("xPosition", 0),
                y=_i("yPosition", 0),
                item_drop=_s("itemDrop") in ("TRUE", "1"),
                items=items,
                ai=ai,
            ))
        out[arr_name] = units
    return out


def _load_tile_configs(repo_root: Path) -> dict[int, list[str]]:
    configs: dict[int, list[str]] = {}
    for tc_num in sorted(set(TILE_CONFIG_ID_TO_NUM.values())):
        grado_p = repo_root / f"graphics/map/grado/TileConfiguration{tc_num}.S"
        tc_path = grado_p if grado_p.is_file() else (repo_root / f"graphics/map/TileConfiguration{tc_num}.S")
        text = tc_path.read_text(encoding="utf-8")
        terrains = [
            tok.strip()
            for m in re.finditer(r"\.byte\s+([^\n]+)", text)
            for tok in m.group(1).split(",")
            if tok.strip()
        ]
        configs[tc_num] = terrains
    return configs


def _load_chapter_metatile_and_terrain_grids(
    repo_root: Path, ch_key: str, tc_num: int, tile_configs: dict[int, list[str]]
) -> tuple[list[list[int]], list[list[str]]]:
    w, h = CHAPTER_DIMS[ch_key]
    terrains = tile_configs[tc_num]
    if ch_key == "CH02":
        tree = ET.parse(repo_root / "examples/restoration-of-grado/assets/maps/CH02.tmx")
        root = tree.getroot()
        data_el = root.find("./layer/data")
        assert data_el is not None and data_el.text is not None
        gids = [int(tok.strip()) for tok in data_el.text.replace("\n", ",").split(",") if tok.strip()]
        metatiles = [[(gids[y * w + x] - 1) >> 2 for x in range(w)] for y in range(h)]
    else:
        raw = (repo_root / f"graphics/map/layout/grado/{ch_key}.mar").read_bytes()
        metatiles = [[struct.unpack_from("<H", raw, 2 * (y * w + x))[0] >> 5 for x in range(w)] for y in range(h)]
    terrain_grid = [[terrains[mt] if 0 <= mt < len(terrains) else "TERRAIN_NONE" for mt in row] for row in metatiles]
    return metatiles, terrain_grid


def _parse_chapter_asset_table(repo_root: Path) -> list[str]:
    text = _strip_c_comments((repo_root / "src/data/data_8B363C.c").read_text(encoding="utf-8"))
    m = re.search(r"gChapterDataAssetTable\[\]\s*=\s*\{(.*?)\};", text, re.S)
    assert m is not None, "gChapterDataAssetTable not found"
    return [tok.strip() for tok in m.group(1).split(",") if tok.strip()]


AREA_EVENT_LABELS: dict[str, dict[str, str]] = {
    "EventScr_GradoCh00_OmenAltar": {
        "zh-Hans": "祭坛异兆触发区（记录 `GRADO_FLAG_CH00_OMEN`）",
        "en": "Memorial Altar Omen Zone (records `GRADO_FLAG_CH00_OMEN`)",
        "ja": "祭壇オーメン発生エリア（`GRADO_FLAG_CH00_OMEN` 記録）",
    },
    "EventScr_GradoCh02_VisitCivic": {
        "zh-Hans": "东侧市民大厅区（任一我方单位在此区域待机/行动结束后自动触发一次，获 **+500G**）",
        "en": "East Civic Hall Zone (triggers once when any blue unit finishes an action inside, granting **+500G**)",
        "ja": "東の市民庁エリア（味方がエリア内で待機・行動終了すると一度だけ発生し **+500G** 獲得）",
    },
    "EventScr_GradoCh03_CaptureBanner": {
        "zh-Hans": "高地军旗区（触发异兆与动摇阵营倒戈/撤离事件）",
        "en": "Camp Banner Tile (triggers banner omen & wavering-squad switch)",
        "ja": "高地軍旗マス（オーメン＆動揺隊離脱イベント発生）",
    },
    "EventScr_GradoCh04_EscapeTile": {
        "zh-Hans": "西侧撤离区（我方全员及被救出平民从此脱出）",
        "en": "West Escape Zone (evacuate civilians & all player units)",
        "ja": "西側脱出エリア（民間人＆味方全軍の避難出口）",
    },
    "EventScr_GradoCh05x_FinalDesk": {
        "zh-Hans": "利昂终桌（踩踏获能量之环 + 利昂的愿望）",
        "en": "Lyon's Final Desk (Energy Ring + Lyon's Wish flag)",
        "ja": "リオンの机（エナジーリング＋リオンの願い）",
    },
    "EventScr_GradoCh08_DesertTreasure1": {
        "zh-Hans": "沙漠埋藏财宝 A — **必杀剑（Killing Edge）**（盗贼/侠盗 100% 发现，其他我方单位按幸运%发现；未发现可重试）",
        "en": "Desert Hidden Treasure A — **Killing Edge** (Thief/Rogue 100%, other blue units Luck%; retryable until found)",
        "ja": "砂漠の埋蔵財宝 A — **キルソード**（盗賊・ローグ100%、他の味方は幸運%で発見・未発見時は再挑戦可）",
    },
    "EventScr_GradoCh08_DesertTreasure2": {
        "zh-Hans": "沙漠埋藏财宝 B — **疾风之羽（Speedwings）**（盗贼/侠盗 100% 发现，其他我方单位按幸运%发现；未发现可重试）",
        "en": "Desert Hidden Treasure B — **Speedwings** (Thief/Rogue 100%, other blue units Luck%; retryable until found)",
        "ja": "砂漠の埋蔵財宝 B — **はやての羽**（盗賊・ローグ100%、他の味方は幸運%で発見・未発見時は再挑戦可）",
    },
    "EventScr_GradoCh08_DesertTreasure3": {
        "zh-Hans": "沙漠埋藏财宝 C — **地狱业火（Elfire）**（盗贼/侠盗 100% 发现，其他我方单位按幸运%发现；未发现可重试）",
        "en": "Desert Hidden Treasure C — **Elfire** (Thief/Rogue 100%, other blue units Luck%; retryable until found)",
        "ja": "砂漠の埋蔵財宝 C — **エルファイアー**（盗賊・ローグ100%、他の味方は幸運%で発見・未発見時は再挑戦可）",
    },
    "EventScr_GradoCh08_DesertTreasure4": {
        "zh-Hans": "沙漠埋藏财宝 D — **龙之盾（Dracoshield）**（盗贼/侠盗 100% 发现，其他我方单位按幸运%发现；未发现可重试）",
        "en": "Desert Hidden Treasure D — **Dracoshield** (Thief/Rogue 100%, other blue units Luck%; retryable until found)",
        "ja": "砂漠の埋蔵財宝 D — **竜の盾**（盗賊・ローグ100%、他の味方は幸運%で発見・未発見時は再挑戦可）",
    },
    "EventScr_GradoCh08_DesertTreasure5": {
        "zh-Hans": "沙漠埋藏财宝 E — **治愈之杖（Physic）**（盗贼/侠盗 100% 发现，其他我方单位按幸运%发现；未发现可重试）",
        "en": "Desert Hidden Treasure E — **Physic** (Thief/Rogue 100%, other blue units Luck%; retryable until found)",
        "ja": "砂漠の埋蔵財宝 E — **リブロー**（盗賊・ローグ100%、他の味方は幸運%で発見・未発見時は再挑戦可）",
    },
    "EventScr_GradoCh09_RetakeDepot": {
        "zh-Hans": "北侧补给库（踩踏夺回并获复原之杖）",
        "en": "North Supply Depot (reclaim for Restore staff)",
        "ja": "北側補給庫（奪還でレストの杖を入手）",
    },
    "EventScr_GradoCh11_CheckDeliveryZone": {
        "zh-Hans": "东侧粮仓交付区（至少 1 辆粮车抵达或被救出运入）",
        "en": "East Grain Delivery Zone (escort or Rescue-carry ≥1 grain wagon here)",
        "ja": "東側糧食納入エリア（糧車1台以上を到達または救出搬入）",
    },
    "EventScr_GradoCh13_SealRuin": {
        "zh-Hans": "地震裂隙遗迹（踩踏永久封印 T4/T7 魔物增援）",
        "en": "Quake-Cracked Ruin (step to permanently seal Turn 4 & 7 monster surges)",
        "ja": "裂けた遺跡（踏破で4T・7Tの魔物増援を永久封印）",
    },
    "EventScr_GradoCh15_TempleArrival": {
        "zh-Hans": "神殿议事区（罗斯顿特使抵达后解锁制压 `(21, 7)`）",
        "en": "Temple Arrival Zone (escort Rausten Envoy here to unlock Seize at `(21, 7)`)",
        "ja": "神殿到着エリア（ロストン特使到達で `(21, 7)` 制圧解禁）",
    },
    "EventScr_GradoCh16_Armory": {
        "zh-Hans": "旧武器库区域（`(22, 3)` 武器店售全套银/必杀武器，相邻 `(23, 3)` 道具店售高阶魔法、远疗/复原杖、特效药、宝箱钥匙与统帅之证）",
        "en": "Imperial Vault Armory Tile (`(22, 3)` Armory stocks Silver/Killer weapons; adjacent `(23, 3)` Vendor stocks high-tier magic, Physic/Restore, Elixir, Chest Key & Master Seal)",
        "ja": "旧武器庫マス（`(22, 3)` 武器屋は銀・キラー武器一式、隣接 `(23, 3)` 道具屋は上級魔法・リブロー/レスト・特効薬・宝の鍵・マスタープルフを販売）",
    },
    "EventScr_GradoCh16_WestEscape": {
        "zh-Hans": "西侧裂谷撤离区（难民或救出搬运者可于此撤离；阿米莉娅踏入即刻胜利过关）",
        "en": "West Rift Escape Zone (evacuees / Rescue drop-off exit; Amelia stepping in clears chapter)",
        "ja": "西側脱出エリア（避難民・救出輸送の離脱地点／アメリア到達で即クリア）",
    },
    "EventScr_GradoCh18_LundEscapeArea": {
        "zh-Hans": "伦德伯爵逃脱区（第5回合起若未救出埃尔文则伦德由此潜逃）",
        "en": "Count Lund Escape Zone (Turn 5+ exit unless Elwin was freed)",
        "ja": "ルンド伯逃亡エリア（エルウィン未救出だと5T以降ここから脱出）",
    },
    "EventScr_GradoCh18x_Mem0": {
        "zh-Hans": "记忆坐标 1 — 阿米莉娅轴（5处记忆之一）",
        "en": "Memory Tile 1 — Amelia Axis (1 of 5)",
        "ja": "記憶マス 1 — アメリア軸（全5か所）",
    },
    "EventScr_GradoCh18x_Mem1": {
        "zh-Hans": "记忆坐标 2 — 杜塞尔轴（5处记忆之一）",
        "en": "Memory Tile 2 — Duessel Axis (2 of 5)",
        "ja": "記憶マス 2 — デュッセル軸（全5か所）",
    },
    "EventScr_GradoCh18x_Mem2": {
        "zh-Hans": "记忆坐标 3 — 克诺鲁轴（5处记忆之一）",
        "en": "Memory Tile 3 — Knoll Axis (3 of 5)",
        "ja": "記憶マス 3 — ノール軸（全5か所）",
    },
    "EventScr_GradoCh18x_Mem3": {
        "zh-Hans": "记忆坐标 4 — 科玛古轴（5处记忆之一）",
        "en": "Memory Tile 4 — Cormag Axis (4 of 5)",
        "ja": "記憶マス 4 — クーガー軸（全5か所）",
    },
    "EventScr_GradoCh18x_Mem4": {
        "zh-Hans": "记忆坐标 5 — 娜塔莎轴（5处记忆之一）",
        "en": "Memory Tile 5 — Natasha Axis (5 of 5)",
        "ja": "記憶マス 5 — ナターシャ軸（全5か所）",
    },
}

# Explicit, source-verified per-chapter reinforcement / conditional / consequence waves
REINFORCEMENT_WAVE_SPECS: dict[str, list[tuple[str, dict[str, str], dict[str, str]]]] = {
    "CH00": [
        ("sGradoCh00Reinforce1Easy",
         {"zh-Hans": "第 4 回合敌方阶段 — 第 1 波（简单模式）", "en": "Turn 4 Enemy Phase — Wave 1 (Easy)", "ja": "4T 敵軍フェイズ — 増援第1波（イージー）"},
         {"zh-Hans": "仅简单模式（延迟至第 4 回合）", "en": "Easy mode only (delayed to Turn 4)", "ja": "イージーのみ（4T目に遅延出現）"}),
        ("sGradoCh00Reinforce1Normal",
         {"zh-Hans": "第 3 回合敌方阶段 — 第 1 波（普通模式）", "en": "Turn 3 Enemy Phase — Wave 1 (Normal)", "ja": "3T 敵軍フェイズ — 増援第1波（ノーマル）"},
         {"zh-Hans": "普通模式", "en": "Normal mode", "ja": "ノーマルモード"}),
        ("sGradoCh00Reinforce1Hard",
         {"zh-Hans": "第 3 回合敌方阶段 — 第 1 波（困难模式）", "en": "Turn 3 Enemy Phase — Wave 1 (Hard)", "ja": "3T 敵軍フェイズ — 増援第1波（ハード）"},
         {"zh-Hans": "困难模式", "en": "Hard mode", "ja": "ハードモード"}),
        ("sGradoCh00Reinforce2Normal",
         {"zh-Hans": "第 4 回合敌方阶段 — 第 2 波（普通模式）", "en": "Turn 4 Enemy Phase — Wave 2 (Normal)", "ja": "4T 敵軍フェイズ — 増援第2波（ノーマル）"},
         {"zh-Hans": "普通模式（简单模式省略）", "en": "Normal mode (omitted on Easy)", "ja": "ノーマルのみ（イージーは出現せず）"}),
        ("sGradoCh00Reinforce2Hard",
         {"zh-Hans": "第 4 回合敌方阶段 — 第 2 波（困难模式）", "en": "Turn 4 Enemy Phase — Wave 2 (Hard)", "ja": "4T 敵軍フェイズ — 増援第2波（ハード）"},
         {"zh-Hans": "困难模式", "en": "Hard mode", "ja": "ハードモード"}),
    ],
    "CH01": [
        ("sGradoCh01HardExtraBrigand",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemy (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
        ("sGradoCh01R1Easy",
         {"zh-Hans": "第 4 回合敌方阶段 — 第 1 波（简单模式）", "en": "Turn 4 Enemy Phase — Wave 1 (Easy)", "ja": "4T 敵軍フェイズ — 増援第1波（イージー）"},
         {"zh-Hans": "仅简单模式（延迟至第 4 回合）", "en": "Easy mode only (delayed to Turn 4)", "ja": "イージーのみ（4T目に遅延）"}),
        ("sGradoCh01R1Normal",
         {"zh-Hans": "第 3 回合敌方阶段 — 第 1 波（普通模式）", "en": "Turn 3 Enemy Phase — Wave 1 (Normal)", "ja": "3T 敵軍フェイズ — 増援第1波（ノーマル）"},
         {"zh-Hans": "普通模式", "en": "Normal mode", "ja": "ノーマルモード"}),
        ("sGradoCh01R1Hard",
         {"zh-Hans": "第 3 回合敌方阶段 — 第 1 波（困难模式）", "en": "Turn 3 Enemy Phase — Wave 1 (Hard)", "ja": "3T 敵軍フェイズ — 増援第1波（ハード）"},
         {"zh-Hans": "困难模式", "en": "Hard mode", "ja": "ハードモード"}),
        ("sGradoCh01R2Normal",
         {"zh-Hans": "第 4 回合敌方阶段 — 第 2 波（普通模式）", "en": "Turn 4 Enemy Phase — Wave 2 (Normal)", "ja": "4T 敵軍フェイズ — 増援第2波（ノーマル）"},
         {"zh-Hans": "普通模式（简单模式省略）", "en": "Normal mode (omitted on Easy)", "ja": "ノーマルのみ（イージーなし）"}),
        ("sGradoCh01R2Hard",
         {"zh-Hans": "第 4 回合敌方阶段 — 第 2 波（困难模式）", "en": "Turn 4 Enemy Phase — Wave 2 (Hard)", "ja": "4T 敵軍フェイズ — 増援第2波（ハード）"},
         {"zh-Hans": "困难模式", "en": "Hard mode", "ja": "ハードモード"}),
    ],
    "CH02": [
        ("sGradoCh02R1Single",
         {"zh-Hans": "第 3 回合敌方阶段 — 第 1 波（强力摄政令 / 简单模式）", "en": "Turn 3 Enemy Phase — Wave 1 (`CENTRAL` or Easy)", "ja": "3T 敵軍フェイズ — 増援第1波（`CENTRAL` またはイージー）"},
         {"zh-Hans": "选择 `CENTRAL` 或简单模式触发轻量单兵波", "en": "Light single-unit wave when `CENTRAL` chosen or on Easy", "ja": "`CENTRAL` 選択時またはイージー時の軽量1体波"}),
        ("sGradoCh02R1Normal",
         {"zh-Hans": "第 3 回合敌方阶段 — 第 1 波（普通模式，非 `CENTRAL`）", "en": "Turn 3 Enemy Phase — Wave 1 (Normal, `COUNCIL`/`LOCAL`)", "ja": "3T 敵軍フェイズ — 増援第1波（ノーマル・`COUNCIL`/`LOCAL`）"},
         {"zh-Hans": "普通模式选择 `COUNCIL` 或 `LOCAL`", "en": "Normal mode with `COUNCIL` or `LOCAL`", "ja": "ノーマルで `COUNCIL` / `LOCAL` 選択時"}),
        ("sGradoCh02R1Hard",
         {"zh-Hans": "第 3 回合敌方阶段 — 第 1 波（困难模式，非 `CENTRAL`）", "en": "Turn 3 Enemy Phase — Wave 1 (Hard, `COUNCIL`/`LOCAL`)", "ja": "3T 敵軍フェイズ — 増援第1波（ハード・`COUNCIL`/`LOCAL`）"},
         {"zh-Hans": "困难模式选择 `COUNCIL` 或 `LOCAL`", "en": "Hard mode with `COUNCIL` or `LOCAL`", "ja": "ハードで `COUNCIL` / `LOCAL` 選択時"}),
        ("sGradoCh02R2Normal",
         {"zh-Hans": "第 4 / 5 回合我方阶段 — 第 2 波（普通模式，仅 `LOCAL`）", "en": "Turns 4 / 5 Player Phase — Wave 2 (Normal, `LOCAL` only)", "ja": "4・5T 自軍フェイズ — 増援第2波（ノーマル・`LOCAL` 限定）"},
         {"zh-Hans": "仅第 2 章选择地方让步（`STATE-LEGITIMACY = LOCAL`）时触发（简单模式仅 T4；`COUNCIL` 不刷新）", "en": "Spawns only when `STATE-LEGITIMACY = LOCAL` (Easy: T4 only; never on `COUNCIL`)", "ja": "`STATE-LEGITIMACY = LOCAL` 選択時のみ（イージーは4Tのみ／`COUNCIL` では出現せず）"}),
        ("sGradoCh02R2Hard",
         {"zh-Hans": "第 4 / 5 回合我方阶段 — 第 2 波（困难模式，仅 `LOCAL`）", "en": "Turns 4 / 5 Player Phase — Wave 2 (Hard, `LOCAL` only)", "ja": "4・5T 自軍フェイズ — 増援第2波（ハード・`LOCAL` 限定）"},
         {"zh-Hans": "仅困难模式且选择 `STATE-LEGITIMACY = LOCAL` 时触发（`COUNCIL` 不刷新）", "en": "Hard mode only when `STATE-LEGITIMACY = LOCAL` (never on `COUNCIL`)", "ja": "ハードかつ `STATE-LEGITIMACY = LOCAL` 選択時のみ（`COUNCIL` では出現せず）"}),
    ],
    "CH03": [
        ("sGradoCh03HardExtraHoldout",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Holdout (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
        ("sGradoCh03LocalExtraHoldout",
         {"zh-Hans": "开场条件敌军（第 2 章选择 `LOCAL`）", "en": "Opening Conditional Holdout (Ch.2 `LOCAL`)", "ja": "開幕条件追加（第2章 `LOCAL` 選択時）"},
         {"zh-Hans": "第 2 章选择地方让步（`STATE-LEGITIMACY = LOCAL`）时额外出现", "en": "Spawns if Ch.2 choice was `LOCAL`", "ja": "第2章で「地方に委ねる」選択時に追加出現"}),
    ],
    "CH04": [
        ("sGradoCh04R1Normal",
         {"zh-Hans": "第 3 / 5 / 7 回合敌方阶段 — 第 1 波追兵（普通；简单仅第 4 回合）", "en": "Turns 3 / 5 / 7 Enemy Phase — Wave 1 (Normal; Easy Turn 4 only)", "ja": "3・5・7T 敵軍フェイズ — 増援第1波（ノーマル／イージーは4Tのみ）"},
         {"zh-Hans": "普通模式 T3/T5/T7；简单模式仅 T4", "en": "Normal T3/T5/T7; Easy T4 only", "ja": "ノーマル 3/5/7T・イージー 4Tのみ"}),
        ("sGradoCh04R1Hard",
         {"zh-Hans": "第 3 / 5 / 7 回合敌方阶段 — 第 1 波追兵（困难模式）", "en": "Turns 3 / 5 / 7 Enemy Phase — Wave 1 (Hard)", "ja": "3・5・7T 敵軍フェイズ — 増援第1波（ハード）"},
         {"zh-Hans": "困难模式 T3/T5/T7", "en": "Hard mode T3/T5/T7", "ja": "ハードモード 3/5/7T"}),
        ("sGradoCh04R2Normal",
         {"zh-Hans": "第 4 回合敌方阶段 — 第 2 波追兵（普通模式）", "en": "Turn 4 Enemy Phase — Wave 2 (Normal)", "ja": "4T 敵軍フェイズ — 増援第2波（ノーマル）"},
         {"zh-Hans": "普通模式（简单模式省略）", "en": "Normal mode (omitted on Easy)", "ja": "ノーマルのみ（イージーなし）"}),
        ("sGradoCh04R2Hard",
         {"zh-Hans": "第 4 回合敌方阶段 — 第 2 波追兵（困难模式）", "en": "Turn 4 Enemy Phase — Wave 2 (Hard)", "ja": "4T 敵軍フェイズ — 増援第2波（ハード）"},
         {"zh-Hans": "困难模式", "en": "Hard mode", "ja": "ハードモード"}),
    ],
    "CH05": [
        ("sGradoCh05ReinforceWave",
         {"zh-Hans": "第 4 回合（普通/困难）、第 5 回合（简单）、第 6 回合（困难）敌方阶段 — 纵火贼增援", "en": "Turn 4 (Normal/Hard), Turn 5 (Easy), Turn 6 (Hard) Enemy Phase — Arsonist Wave", "ja": "4T（ノーマル/ハード）・5T（イージー）・6T（ハード）敵軍フェイズ — 放火賊増援"},
         {"zh-Hans": "简单仅 T5；普通仅 T4；困难 T4 与 T6", "en": "Easy: T5 only; Normal: T4; Hard: T4 & T6", "ja": "イージー 5Tのみ／ノーマル 4T／ハード 4T・6T"}),
    ],
    "CH05X": [
        ("sGradoCh05xHardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
    ],
    "CH06": [
        ("sGradoCh06HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
        ("sGradoCh06Reinforce",
         {"zh-Hans": "第 4 回合敌方阶段 — 边境伏兵增援（普通/困难）", "en": "Turn 4 Enemy Phase — Border Ambusher Wave (Normal/Hard)", "ja": "4T 敵軍フェイズ — 国境伏兵増援（ノーマル／ハード）"},
         {"zh-Hans": "普通与困难模式（简单模式省略）", "en": "Normal & Hard (omitted on Easy)", "ja": "ノーマル・ハードのみ（イージーなし）"}),
    ],
    "CH07": [
        ("sGradoCh07HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
        ("sGradoCh07Reinforce",
         {"zh-Hans": "第 4 回合敌方阶段 — 飞龙援军（普通/困难，巴德里克在场时）", "en": "Turn 4 Enemy Phase — Wyvern Reinforcements (Normal/Hard, while Baldric active)", "ja": "4T 敵軍フェイズ — 飛竜増援（ノーマル／ハード・バルド健在時）"},
         {"zh-Hans": "普通与困难模式且巴德里克尚未撤退", "en": "Normal & Hard while Baldric has not withdrawn", "ja": "ノーマル・ハードかつバルド未撤退時"}),
    ],
    "CH08": [
        ("sGradoCh08HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
        ("sGradoCh08Reinforce",
         {"zh-Hans": "第 4 回合敌方阶段 — 盐路叛军增援（普通/困难，克拉尔在场时）", "en": "Turn 4 Enemy Phase — Salt Rebel Reinforcement (Normal/Hard, while Krahl active)", "ja": "4T 敵軍フェイズ — 塩の道反乱軍増援（ノーマル／ハード・クラール健在時）"},
         {"zh-Hans": "普通与困难模式且克拉尔未撤退", "en": "Normal & Hard while Krahl has not withdrawn", "ja": "ノーマル・ハードかつクラール未撤退時"}),
    ],
    "CH09": [
        ("sGradoCh09HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
    ],
    "CH10": [
        ("sGradoCh10HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
    ],
    "CH11": [
        ("sGradoCh11HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
    ],
    "CH12": [
        ("sGradoCh12HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
        ("sGradoCh12SummonWave",
         {"zh-Hans": "第 3 / 6 回合敌方阶段 — 暗影召唤增援（Boss 存活；第 6 回合需非 `TRUTH = FULL`）", "en": "Turns 3 & 6 Enemy Phase — Summoned Shade Wave (Boss alive; T6 skipped if `TRUTH = FULL`)", "ja": "3・6T 敵軍フェイズ — 召喚亡霊増援（ボス生存時／6T目は `TRUTH = FULL` で免除）"},
         {"zh-Hans": "需 Boss 王子之影存活；若第 10 章选择全面公开（`STATE-TRUTH = FULL`）则免除第 6 回合召唤波", "en": "Requires Boss Shadow alive; Turn 6 wave is suppressed if Ch.10 choice was `STATE-TRUTH = FULL`", "ja": "ボス「王子の影」生存中のみ発生。第10章で全面公開（`STATE-TRUTH = FULL`）選択時は6T目が免除"}),
    ],
    "CH13": [
        ("sGradoCh13HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
        ("sGradoCh13RuinSurge",
         {"zh-Hans": "第 4 / 7 回合敌方阶段 — 遗迹裂隙魔物增援", "en": "Turns 4 & 7 Enemy Phase — Quake-Ruin Monster Surge", "ja": "4・7T 敵軍フェイズ — 遺跡裂け目魔物増援"},
         {"zh-Hans": "若 `(18, 3)` 遗迹尚未踩踏封印则于 T4、T7 涌出", "en": "Spawns on T4 & T7 unless ruin `(18, 3)` is sealed", "ja": "`(18, 3)` 未封印時に4T・7T出現"}),
    ],
    "CH14": [
        ("sGradoCh14HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
        ("sGradoCh14HostileExtra",
         {"zh-Hans": "开场条件追加敌军（第 8 章选择 `SUPPRESS`）", "en": "Opening Conditional Extra (Ch.8 `SUPPRESS`)", "ja": "開幕条件追加敵（第8章 `SUPPRESS` 選択時）"},
         {"zh-Hans": "第 8 章选择盐路中央直管（`STATE-SALTROAD = SUPPRESS`）时额外配置", "en": "Spawns if Ch.8 Salt Road choice was `SUPPRESS`", "ja": "第8章で中央管理選択時に追加配置"}),
    ],
    "CH15": [
        ("sGradoCh15HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
    ],
    "CH16": [
        ("sGradoCh16HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
        ("sGradoCh16RetainedDataExtra",
         {"zh-Hans": "开场因果追加敌军（第 15 章选择 `RAUSTEN-DATA = RETAIN`）", "en": "Opening Consequence Extra (Ch.15 `RAUSTEN-DATA = RETAIN`)", "ja": "開幕因果追加敵（第15章研究資料保持時）"},
         {"zh-Hans": "第 15 章选择古拉德自留研究资料时额外刷于 `(22, 10)`", "en": "Spawns at `(22, 10)` if Dark Stone research was retained in Ch.15", "ja": "第15章で研究資料をグラド保持にした場合 `(22, 10)` に出現"}),
    ],
    "CH17": [
        ("sGradoCh17HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
    ],
    "CH18": [
        ("sGradoCh18HardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
    ],
    "CH18X": [
        ("sGradoCh18xHardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
    ],
    "CHFINAL": [
        ("sGradoChFinalHardExtra",
         {"zh-Hans": "开场追加敌军（困难模式）", "en": "Opening Extra Enemies (Hard)", "ja": "開幕追加配置（ハード）"},
         {"zh-Hans": "仅困难模式开场追加", "en": "Hard mode opening extra", "ja": "ハードモード開幕追加"}),
        ("sGradoChFinalWitnessWave",
         {"zh-Hans": "开场因果波 1 — 证人怨影（第 10 章 `TRUTH = SEALED`）", "en": "Opening Consequence Wave 1 — Witness Echo (Ch.10 `TRUTH = SEALED`)", "ja": "開幕因果波 1 — 証人の残響（第10章 `TRUTH = SEALED`）"},
         {"zh-Hans": "第 10 章封存审判记录时额外生成", "en": "Spawns when Ch.10 records were sealed", "ja": "第10章で記録を封印した場合に出現"}),
        ("sGradoChFinalAbandonWave",
         {"zh-Hans": "开场因果波 2 — 遗弃之影（第 11 章 `RATION = CAPITAL`）", "en": "Opening Consequence Wave 2 — Abandon Echo (Ch.11 `RATION = CAPITAL`)", "ja": "開幕因果波 2 — 遺棄の残響（第11章 `RATION = CAPITAL`）"},
         {"zh-Hans": "第 11 章优先保障帝都时额外生成", "en": "Spawns when Ch.11 prioritized the Capital", "ja": "第11章で帝都優先を選んだ場合に出現"}),
        ("sGradoChFinalDataNode",
         {"zh-Hans": "开场因果波 3 — 研究残响节点（第 15 章 `RAUSTEN-DATA = RETAIN`）", "en": "Opening Consequence Wave 3 — Data Node (Ch.15 `RAUSTEN-DATA = RETAIN`)", "ja": "開幕因果波 3 — 研究残響ノード（第15章 `RAUSTEN-DATA = RETAIN`）"},
         {"zh-Hans": "第 15 章古拉德自留研究资料时额外生成", "en": "Spawns when Ch.15 retained Dark Stone research", "ja": "第15章で研究資料を保持した場合に出現"}),
        ("sGradoChFinalMartyrWave",
         {"zh-Hans": "开场因果波 4 — 殉道者之影（第 18 章 `RODERICH = KILLED`）", "en": "Opening Consequence Wave 4 — Martyr Echo (Ch.18 `RODERICH = KILLED`)", "ja": "開幕因果波 4 — 殉教者の残響（第18章 `RODERICH = KILLED`）"},
         {"zh-Hans": "第 18 章直接击杀罗德里希时额外生成", "en": "Spawns when Regent Roderich was killed in Ch.18", "ja": "第18章でローデリヒを討伐した場合に出現"}),
    ],
}


# Canonical vanilla FE8 recruitment UnitDefinition symbols for all 18 returning characters.
# Parsed live from src/events_udefs.c & src/events/ch1-eventudefs.h instead of relying on
# characters.json `baseLevel` (which is only the autolevel reference, e.g. Ewan baseLevel=2
# vs actual Lv.1 join, Knoll baseLevel=9 vs actual Lv.10 join, route-split Saleh/Duessel/Cormag).
VANILLA_RECRUIT_UDEFS: dict[str, list[tuple[str, str, str]]] = {
    "CHARACTER_AMELIA":   [("eirika",  "src/events_udefs.c", "UnitDef_Ch9AEnemy_8"),
                           ("ephraim", "src/events_udefs.c", "UnitDef_Ch9BEnemy_2")],
    "CHARACTER_DUESSEL":  [("ephraim", "src/events_udefs.c", "UnitDef_Ch10BNPC_0"),
                           ("eirika",  "src/events_udefs.c", "UnitDef_Ch15AAlly_1")],
    "CHARACTER_NATASHA":  [("both",    "src/events_udefs.c", "UnitDef_Ch5Ally_0")],
    "CHARACTER_KNOLL":    [("ephraim", "src/events_udefs.c", "UnitDef_Ch14BAlly_1"),
                           ("eirika",  "src/events_udefs.c", "UnitDef_Ch15AAlly_1")],
    "CHARACTER_CORMAG":   [("ephraim", "src/events_udefs.c", "UnitDef_Ch10BEnemy_6"),
                           ("eirika",  "src/events_udefs.c", "UnitDef_Ch13AEnemy_9")],
    "CHARACTER_VANESSA":  [("both",    "src/events_udefs.c", "UnitDef_Ch2Ally")],
    "CHARACTER_FRANZ":    [("both",    "src/events/ch1-eventudefs.h", "UnitDef_Event_Ch1AllyReinforce")],
    "CHARACTER_NEIMI":    [("both",    "src/events_udefs.c", "UnitDef_Event_Ch3Ally")],
    "CHARACTER_COLM":     [("both",    "src/events_udefs.c", "UnitDef_Ch3NPC")],
    "CHARACTER_ARTUR":    [("both",    "src/events_udefs.c", "UnitDef_Ch4Ally_1")],
    "CHARACTER_GERIK":    [("eirika",  "src/events_udefs.c", "UnitDef_Ch10ANPC"),
                           ("ephraim", "src/events_udefs.c", "UnitDef_Ch13BAlly_1")],
    "CHARACTER_TETHYS":   [("eirika",  "src/events_udefs.c", "UnitDef_Ch10ANPC"),
                           ("ephraim", "src/events_udefs.c", "UnitDef_Ch13BAlly_1")],
    "CHARACTER_MARISA":   [("eirika",  "src/events_udefs.c", "UnitDef_Ch10AEnemy_0"),
                           ("ephraim", "src/events_udefs.c", "UnitDef_Ch12BEnemy_0")],
    "CHARACTER_SALEH":    [("eirika",  "src/events_udefs.c", "UnitDef_Ch12AAlly_1"),
                           ("ephraim", "src/events_udefs.c", "UnitDef_Ch15BAlly_1")],
    "CHARACTER_EWAN":     [("eirika",  "src/events_udefs.c", "UnitDef_Ch12AAlly_0"),
                           ("ephraim", "src/events_udefs.c", "UnitDef_Ch12BAlly_1")],
    "CHARACTER_TANA":     [("eirika",  "src/events_udefs.c", "UnitDef_Ch9AAlly_0"),
                           ("ephraim", "src/events_udefs.c", "UnitDef_Ch9BMixed_0")],
    "CHARACTER_LARACHEL": [("eirika",  "src/events_udefs.c", "UnitDef_Ch11ANPC"),
                           ("ephraim", "src/events_udefs.c", "UnitDef_Ch11BNPC")],
    "CHARACTER_DOZLA":    [("eirika",  "src/events_udefs.c", "UnitDef_Ch11ANPC"),
                           ("ephraim", "src/events_udefs.c", "UnitDef_Ch11BNPC")],
}


def _load_vanilla_recruits(repo_root: Path) -> dict[str, list[VanillaRecruitEntry]]:
    """Parse exact vanilla FE8 recruitment class/level from UnitDefinition arrays."""
    file_cache: dict[str, str] = {}
    out: dict[str, list[VanillaRecruitEntry]] = {}
    for char_id, specs in VANILLA_RECRUIT_UDEFS.items():
        entries: list[VanillaRecruitEntry] = []
        for route, rel_path, arr_name in specs:
            if rel_path not in file_cache:
                file_cache[rel_path] = (repo_root / rel_path).read_text(encoding="utf-8")
            txt = file_cache[rel_path]
            m = re.search(rf"struct\s+UnitDefinition\s+{re.escape(arr_name)}\s*\[\]\s*=\s*\{{", txt)
            if not m:
                raise RuntimeError(f"Vanilla recruitment UnitDefinition {arr_name} not found in {rel_path}")
            i = m.end()
            depth = 1
            while i < len(txt) and depth > 0:
                if txt[i] == "{":
                    depth += 1
                elif txt[i] == "}":
                    depth -= 1
                i += 1
            body = txt[m.end() : i - 1]
            # Walk top-level { ... } structs inside the array
            found = False
            j = 0
            while j < len(body):
                if body[j] == "{":
                    k = j + 1
                    d = 1
                    while k < len(body) and d > 0:
                        if body[k] == "{":
                            d += 1
                        elif body[k] == "}":
                            d -= 1
                        k += 1
                    blk = body[j + 1 : k - 1]
                    cm = re.search(r"\.charIndex\s*=\s*(\w+)", blk)
                    if cm and cm.group(1) == char_id:
                        clsm = re.search(r"\.classIndex\s*=\s*(\w+)", blk)
                        lvlm = re.search(r"\.level\s*=\s*(\d+)", blk)
                        autom = re.search(r"\.autolevel\s*=\s*(\w+)", blk)
                        entries.append(VanillaRecruitEntry(
                            route=route,
                            class_id=clsm.group(1) if clsm else "",
                            level=int(lvlm.group(1)) if lvlm else 1,
                            autolevel=(autom.group(1) in ("1", "TRUE")) if autom else False,
                        ))
                        found = True
                        break
                    j = k
                else:
                    j += 1
            if not found:
                raise RuntimeError(f"Character {char_id} not found inside {arr_name} ({rel_path})")
        out[char_id] = entries
    return out


# Event-withdrawal UnitDefinition arrays that appear on the Turn-1 map (and thus belong
# on the chapter's Turn-1 map & enemy table) but withdraw via cutscene before combat
# and therefore do not represent fightable boss encounters in boss_map.
CUTSCENE_ONLY_UNIT_ARRAYS: frozenset[str] = frozenset({
    "sGradoCh02RoderichGroup",
})


def _build_ch03_dynamic_waves() -> list[ReinforcementWave]:
    """Build exact UnitDef waves matching GradoCh03_SpawnReinforceWave in ch03_events.c:615-670."""
    waves: list[ReinforcementWave] = []
    for turn, wave_idx in ((3, 0), (5, 1), (7, 2)):
        lvl_norm = 5 + wave_idx
        lvl_hard = 5 + wave_idx * 2
        norm_units = [
            UnitDef("GRADO_CHAR_CH03_HOLDOUT_WYVERN", "CLASS_WYVERN_RIDER", "FACTION_ID_RED", lvl_norm, True, 7, 0, False, ["ITEM_LANCE_IRON"], ["AI_A_00", "AI_B_00"]),
            UnitDef("GRADO_CHAR_CH03_HOLDOUT_WYVERN", "CLASS_WYVERN_RIDER", "FACTION_ID_RED", lvl_norm, True, 8, 0, False, ["ITEM_LANCE_IRON"], ["AI_A_00", "AI_B_00"]),
        ]
        hard_extra = [
            UnitDef("GRADO_CHAR_CH03_HOLDOUT_WYVERN", "CLASS_WYVERN_RIDER", "FACTION_ID_RED", lvl_hard, True, 7, 0, False, ["ITEM_LANCE_IRON"], ["AI_A_00", "AI_B_00"]),
            UnitDef("GRADO_CHAR_CH03_HOLDOUT_WYVERN", "CLASS_WYVERN_RIDER", "FACTION_ID_RED", lvl_hard, True, 8, 0, False, ["ITEM_LANCE_IRON"], ["AI_A_00", "AI_B_00"]),
            UnitDef("GRADO_CHAR_CH03_CAMP_ARCHER", "CLASS_ARCHER", "FACTION_ID_RED", lvl_hard, True, 6, 0, False, ["ITEM_BOW_IRON"], ["AI_A_00", "AI_B_00"]),
        ]
        easy_note_zh = "简单/普通模式（简单模式仅第3回合 Lv5）" if turn == 3 else "仅普通模式（简单模式省略）"
        easy_note_en = "Easy & Normal (Easy stops after Turn 3)" if turn == 3 else "Normal mode (omitted on Easy)"
        easy_note_ja = "イージー／ノーマル（イージーは3Tのみ）" if turn == 3 else "ノーマルのみ（イージーなし）"
        waves.append(ReinforcementWave(
            array_name=f"GradoCh03_DynamicT{turn}Normal",
            phase_labels={
                "zh-Hans": f"第 {turn} 回合敌方阶段 — 高原飞龙增援（普通模式；巴德里克在场时）",
                "en": f"Turn {turn} Enemy Phase — Plateau Wyvern Wave (Normal; while Baldric active)",
                "ja": f"{turn}T 敵軍フェイズ — 高原飛竜増援（ノーマル・バルド健在時）",
            },
            condition_labels={"zh-Hans": easy_note_zh, "en": easy_note_en, "ja": easy_note_ja},
            units=norm_units,
        ))
        waves.append(ReinforcementWave(
            array_name=f"GradoCh03_DynamicT{turn}Hard",
            phase_labels={
                "zh-Hans": f"第 {turn} 回合敌方阶段 — 高原飞龙+弓手增援（困难模式；巴德里克在场时）",
                "en": f"Turn {turn} Enemy Phase — Plateau Wyvern & Archer Wave (Hard; while Baldric active)",
                "ja": f"{turn}T 敵軍フェイズ — 高原飛竜＋弓兵増援（ハード・バルド健在時）",
            },
            condition_labels={"zh-Hans": "困难模式且巴德里克在场", "en": "Hard mode while Baldric active", "ja": "ハードモードかつバルド健在時"},
            units=hard_extra,
        ))
    return waves


def _parse_chapterdata(repo_root: Path) -> dict[str, dict[str, Any]]:
    text = _strip_c_comments(
        (repo_root / "examples/restoration-of-grado/providers/chapterdata.c").read_text(encoding="utf-8")
    )
    out: dict[str, dict[str, Any]] = {}
    pat = re.compile(r"struct\s+ROMChapterData\s+sGradoCh([A-Za-z0-9]+)ChapterData\s*=\s*\{")
    for m in pat.finditer(text):
        key = "CH" + m.group(1).upper()
        body, _ = _extract_balanced_braces(text, m.end() - 1)
        def _int(name: str, default: int = 0) -> int:
            fm = re.search(rf"\.{name}\s*=\s*(0x[0-9A-Fa-f]+|\d+)", body)
            return int(fm.group(1), 0) if fm else default
        def _sym(name: str, default: str = "") -> str:
            fm = re.search(rf"\.{name}\s*=\s*([A-Za-z0-9_]+)", body)
            return fm.group(1) if fm else default
        bgm_blue_m = re.search(r"\[MAP_BGM_BLUE\]\s*=\s*(SONG_\w+)", body)
        bgm_red_m = re.search(r"\[MAP_BGM_RED\]\s*=\s*(SONG_\w+)", body)
        out[key] = {
            "obj1Id": _int("obj1Id", 1),
            "paletteId": _int("paletteId", 2),
            "tileConfigId": _int("tileConfigId", 3),
            "objAnimId": _int("objAnimId", 0),
            "hasPrepScreen": _sym("hasPrepScreen", "FALSE") == "TRUE",
            "easyModeLevelMalus": _int("easyModeLevelMalus", 2),
            "difficultModeLevelBonus": _int("difficultModeLevelBonus", 2),
            "goalWindowDataType": _sym("goalWindowDataType", "GOAL_TYPE_DEFEAT_ALL"),
            "goalWindowEndTurnNumber": _int("goalWindowEndTurnNumber", 0),
            "destPosX": _int("destPosX", 0),
            "destPosY": _int("destPosY", 0),
            "bgmBlue": bgm_blue_m.group(1) if bgm_blue_m else "",
            "bgmRed": bgm_red_m.group(1) if bgm_red_m else "",
        }
    return out


def _format_typed_condition(cond: dict[str, Any], locale: str) -> str:
    kind = cond.get("kind", "")
    if kind == "state_equals":
        alias = cond.get("alias", cond.get("field", ""))
        return f"`{alias}`"
    if kind == "flag_set":
        fld = cond.get("field", "")
        sfx = {"zh-Hans": "已触发", "en": "set", "ja": "成立"}[locale]
        return f"`{fld}` ({sfx})"
    if kind == "flag_clear":
        fld = cond.get("field", "")
        sfx = {"zh-Hans": "未触发", "en": "not set", "ja": "未成立"}[locale]
        return f"`{fld}` ({sfx})"
    if kind == "all_of":
        sep = {"zh-Hans": " 且 ", "en": " AND ", "ja": " かつ "}[locale]
        return sep.join(_format_typed_condition(p, locale) for p in cond.get("predicates", []))
    return str(cond)
def _load_build_grado_supports_module(repo_root: Path) -> Any:
    path = repo_root / "examples/restoration-of-grado/data/build_grado_supports.py"
    spec = importlib.util.spec_from_file_location("grado_build_supports", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_game_data(repo_root: Path) -> GradoGameData:
    """Load complete, authoritative Restoration of Grado + FE8 engine datasets."""
    repo_root = repo_root.resolve()
    resolver = TrilingualResolver(repo_root)
    chapter_asset_table = _parse_chapter_asset_table(repo_root)
    grado_to_fe8, fe8_to_cid = _parse_char_constants(repo_root)

    vchars_doc = json.loads((repo_root / "src/data/characters.json").read_text(encoding="utf-8"))
    vanilla_chars_raw = {row["character"]: row for row in vchars_doc["characters"] if "character" in row}

    chars_doc = json.loads((repo_root / "examples/restoration-of-grado/data/characters.json").read_text(encoding="utf-8"))
    chars_raw: dict[str, dict[str, Any]] = {}
    chars_by_cid: dict[int, dict[str, Any]] = {}
    for row in chars_doc["characters"]:
        if "character" in row:
            chars_raw[row["character"]] = row
            cid = fe8_to_cid.get(row["character"])
            if cid is not None:
                chars_by_cid[cid] = row
        if "characterId" in row:
            chars_by_cid[int(row["characterId"])] = row

    classes_list = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))["classes"]
    classes_by_id = {c["class"]: c for c in classes_list if "class" in c}

    items_list = json.loads((repo_root / "src/data/items.json").read_text(encoding="utf-8"))["items"]
    items_by_id = {it["item"]: it for it in items_list if "item" in it}

    item_bonuses = _parse_item_bonuses(repo_root)
    promo_branches = _parse_promo_branches(repo_root)
    affinity_bonuses = _parse_affinity_bonuses(repo_root)
    weapon_triangle = json.loads((repo_root / "src/data/weapontriangle.json").read_text(encoding="utf-8"))["rules"]

    tstats_raw = json.loads((repo_root / "src/data/terrainstats.json").read_text(encoding="utf-8"))["tables"]
    terrain_stats: dict[str, dict[str, int]] = {}
    terrain_flier_stats: dict[str, dict[str, int]] = {}
    for tbl in tstats_raw:
        if tbl.get("mobility") == "common":
            terrain_stats[tbl["field"]] = dict(tbl["values"])
        elif tbl.get("mobility") == "flier":
            terrain_flier_stats[tbl["field"]] = dict(tbl["values"])

    movecost_raw = json.loads((repo_root / "src/data/movecost.json").read_text(encoding="utf-8"))["profiles"]
    move_costs = {p["profile"]: dict(p["normal"]["values"]) for p in movecost_raw}

    custom_terrains_path = repo_root / "examples/restoration-of-grado/data/custom_terrains.json"
    if custom_terrains_path.is_file():
        ct_doc = json.loads(custom_terrains_path.read_text(encoding="utf-8"))
        for entry in ct_doc.get("terrains", []):
            sym = str(entry["symbol"])
            c_common = entry["combat"]["common"]
            c_fly = entry["combat"]["fly"]
            terrain_stats.setdefault("terrainAvoid", {})[sym] = int(c_common["avoid"])
            terrain_stats.setdefault("terrainDefense", {})[sym] = int(c_common["defense"])
            terrain_stats.setdefault("terrainResistance", {})[sym] = int(c_common["resistance"])
            terrain_flier_stats.setdefault("terrainAvoid", {})[sym] = int(c_fly["avoid"])
            terrain_flier_stats.setdefault("terrainDefense", {})[sym] = int(c_fly["defense"])
            terrain_flier_stats.setdefault("terrainResistance", {})[sym] = int(c_fly["resistance"])
            for prof_name, cost_val in entry.get("move_costs", {}).get("normal", {}).items():
                move_costs.setdefault(prof_name, {})[sym] = int(cost_val)

    support_policy = json.loads(
        (repo_root / "examples/restoration-of-grado/data/support_policy.json").read_text(encoding="utf-8")
    )
    supports_doc = json.loads(
        (repo_root / "examples/restoration-of-grado/data/supports.json").read_text(encoding="utf-8")
    )
    support_records = {r["owner"]: r for r in supports_doc["records"]}
    sup_mod = _load_build_grado_supports_module(repo_root)

    support_themes: dict[str, dict[str, str]] = {}
    for tup in sup_mod.ADOPTED_SUPPORT_PAIRS:
        sup_id, _a, _b, _rel, _rom, _pol, t_en, t_ja, t_zh = tup
        support_themes[sup_id] = {"en": t_en, "ja": t_ja, "zh-Hans": t_zh}

    paired_variants = [
        (s, suf, {loc: _format_typed_condition(tcond, loc) for loc in LOCALES})
        for s, suf, _cond, tcond in sup_mod.PAIRED_ENDING_VARIANTS
    ]
    solo_variants = [
        (slug, suf, {loc: _format_typed_condition(tcond, loc) for loc in LOCALES})
        for slug, suf, _mode, _conds, tcond in sup_mod.SOLO_ENDING_STATE_VARIANTS
    ]

    # Parse all 22 chapters
    chapterdata_map = _parse_chapterdata(repo_root)
    tile_configs = _load_tile_configs(repo_root)
    chapters: list[ChapterData] = []
    chapters_by_key: dict[str, ChapterData] = {}
    src_dir = repo_root / "examples/restoration-of-grado/src"

    for ch_key, ch_slug, event_file, ordinal in CHAPTER_ORDER:
        c_raw = (src_dir / event_file).read_text(encoding="utf-8")
        c_clean = _strip_c_comments(c_raw)
        unit_arrays = _parse_unit_definition_arrays(c_raw)

        # Shop item tables
        shop_tables: dict[str, list[str]] = {}
        for sm in re.finditer(
            r"(?:static\s+)?(?:CONST_DATA\s+|const\s+)+u16\s+(?:CONST_DATA\s+)?(\w*(?:Shop|Armory|Vendor|Secret)\w*)\[\]\s*=\s*\{([^}]+)\};",
            c_clean,
            re.S,
        ):
            shop_tables[sm.group(1)] = [x for x in re.findall(r"ITEM_\w+", sm.group(2)) if x != "ITEM_NONE"]

        shops: list[ShopRecord] = []
        for kind_tok, kind_label in (("Armory", "armory"), ("Vendor", "vendor"), ("SecretShop", "secret")):
            for lm in re.finditer(rf"\b{kind_tok}\s*\(\s*(\w+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", c_clean):
                sym = lm.group(1)
                actual_kind = "secret" if "Secret" in sym else kind_label
                shops.append(ShopRecord(
                    chapter=ch_key,
                    kind=actual_kind,
                    x=int(lm.group(2)),
                    y=int(lm.group(3)),
                    symbol=sym,
                    items=shop_tables.get(sym, []),
                ))

        villages = [(int(m.group(2)), int(m.group(3)), m.group(1))
                    for m in re.finditer(r"\bVillage\s*\([^,]+,\s*(\w+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", c_clean)]
        houses = [(int(m.group(2)), int(m.group(3)), m.group(1))
                  for m in re.finditer(r"\bHouse\s*\([^,]+,\s*(\w+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", c_clean)]
        chests = [(int(m.group(2)), int(m.group(3)), m.group(1))
                  for m in re.finditer(r"\bLOCA\s*\([^,]+,\s*(\w+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*TILE_COMMAND_CHEST\s*\)", c_clean)]
        talks = [(m.group(2), m.group(3), m.group(1))
                 for m in re.finditer(r"\bCHAR\s*\([^,]+,\s*(\w+)\s*,\s*([A-Za-z0-9_]+)\s*,\s*([A-Za-z0-9_]+)\s*\)", c_clean)]
        turns = [(int(m.group(2)), int(m.group(3)), m.group(4), m.group(1))
                 for m in re.finditer(r"\bTURN\s*\([^,]+,\s*(\w+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(FACTION_\w+)\s*\)", c_clean)]
        # Resolve integer #defines in the chapter file (e.g., GRADO_CH11_DELIVERY_X1..Y2)
        c_macros: dict[str, int] = {
            m.group(1): int(m.group(2), 0)
            for m in re.finditer(r"#define\s+([A-Z0-9_]+)\s+(0x[0-9A-Fa-f]+|\d+)", c_clean)
        }
        def _resolve_int(tok: str) -> int:
            t = tok.strip()
            return c_macros[t] if t in c_macros else int(t, 0)

        areas = [
            (_resolve_int(m.group(2)), _resolve_int(m.group(3)), _resolve_int(m.group(4)), _resolve_int(m.group(5)), m.group(1))
            for m in re.finditer(r"\bAREA\s*\([^,]+,\s*(\w+)\s*,\s*([^,]+),\s*([^,]+),\s*([^,]+),\s*([^)]+)\)", c_clean)
        ]
        area_events: list[AreaEvent] = []
        for a_idx, (x1, y1, x2, y2, script_name) in enumerate(areas):
            lbl_map = AREA_EVENT_LABELS.get(script_name, {
                "zh-Hans": script_name, "en": script_name, "ja": script_name,
            })
            area_events.append(AreaEvent(
                index=chr(ord("A") + a_idx),
                x1=x1, y1=y1, x2=x2, y2=y2,
                script=script_name,
                labels=lbl_map,
            ))

        seize_m = re.search(r"\bSeize\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)", c_clean)
        if not seize_m:
            seize_m = re.search(r"\bSeize_\s*\([^,]+,\s*\w+\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", c_clean)
        seize_pos = (int(seize_m.group(1)), int(seize_m.group(2))) if seize_m else None

        # Player start/deployment positions
        player_start_units: list[UnitDef] = []
        for arr_name, ulist in unit_arrays.items():
            if "DeploySlots" in arr_name or arr_name == "sGradoCh00PlayerUnits":
                player_start_units = list(ulist)
                break
        deploy_limit = len(player_start_units)

        # Allied / neutral Green NPCs
        npc_units: list[UnitDef] = []
        for arr_name, ulist in unit_arrays.items():
            if any(k in arr_name for k in ("Npc", "Cortege", "Delegates", "Witnesses", "Wagons", "Envoy", "Refugees", "Evacuees", "Civilians", "MedNpc")):
                for unit in ulist:
                    if unit.allegiance == "FACTION_ID_GREEN":
                        npc_units.append(unit)

        # Structured reinforcement / conditional / consequence waves
        reinf_specs = REINFORCEMENT_WAVE_SPECS.get(ch_key, [])
        reinf_array_names = {spec[0] for spec in reinf_specs}
        reinforcement_waves: list[ReinforcementWave] = []
        for arr_name, phase_lbls, cond_lbls in reinf_specs:
            if arr_name in unit_arrays and unit_arrays[arr_name]:
                reinforcement_waves.append(ReinforcementWave(
                    array_name=arr_name,
                    phase_labels=phase_lbls,
                    condition_labels=cond_lbls,
                    units=list(unit_arrays[arr_name]),
                ))
        if ch_key == "CH03":
            reinforcement_waves.extend(_build_ch03_dynamic_waves())

        # Initial enemy rosters (Normal/Hard baseline vs Easy; Wavering squads and
        # Turn-1 withdrawing groups like sGradoCh02RoderichGroup load on ALL difficulties!)
        initial_enemies_normal: list[UnitDef] = []
        initial_enemies_easy: list[UnitDef] = []
        has_easy_array = any(
            "Easy" in k and k not in reinf_array_names and k not in CUTSCENE_ONLY_UNIT_ARRAYS
            for k in unit_arrays
        )
        for arr_name, ulist in unit_arrays.items():
            if (
                arr_name in reinf_array_names
                or "Deploy" in arr_name
                or "Fallback" in arr_name
                or "InitialPlayer" in arr_name
                or "Join" in arr_name
            ):
                continue
            for unit in ulist:
                if unit.allegiance == "FACTION_ID_RED":
                    if "Easy" in arr_name:
                        initial_enemies_easy.append(unit)
                    else:
                        initial_enemies_normal.append(unit)
                        if has_easy_array and ("Wavering" in arr_name or arr_name in CUTSCENE_ONLY_UNIT_ARRAYS):
                            initial_enemies_easy.append(unit)

        cd = chapterdata_map[ch_key]
        tc_num = TILE_CONFIG_ID_TO_NUM[cd["tileConfigId"]]
        w, h = CHAPTER_DIMS[ch_key]
        metatile_grid, terrain_grid = _load_chapter_metatile_and_terrain_grids(repo_root, ch_key, tc_num, tile_configs)

        ch_obj = ChapterData(
            key=ch_key,
            slug=ch_slug,
            ordinal=ordinal,
            event_file=event_file,
            titles=resolver.all_locales_segment(CHAPTER_TITLE_SEG[ch_key]),
            objectives=resolver.all_locales_segment(CHAPTER_OBJ_SEG[ch_key]),
            width=w,
            height=h,
            obj1_id=cd["obj1Id"],
            palette_id=cd["paletteId"],
            tile_config_id=cd["tileConfigId"],
            obj_anim_id=cd["objAnimId"],
            tile_config_num=tc_num,
            has_prep=cd["hasPrepScreen"],
            goal_type=cd["goalWindowDataType"],
            goal_turns=cd["goalWindowEndTurnNumber"],
            dest_pos=(cd["destPosX"], cd["destPosY"]),
            easy_malus=cd["easyModeLevelMalus"],
            hard_bonus=cd["difficultModeLevelBonus"],
            bgm_blue=cd["bgmBlue"],
            bgm_red=cd["bgmRed"],
            deploy_limit=deploy_limit,
            unit_arrays=unit_arrays,
            player_start_units=player_start_units,
            npc_units=npc_units,
            initial_enemies_normal=initial_enemies_normal,
            initial_enemies_easy=initial_enemies_easy,
            reinforcement_waves=reinforcement_waves,
            shops=shops,
            villages=villages,
            houses=houses,
            chests=chests,
            talks=talks,
            turns=turns,
            areas=areas,
            area_events=area_events,
            seize_pos=seize_pos,
            metatile_grid=metatile_grid,
            terrain_grid=terrain_grid,
        )
        chapters.append(ch_obj)
        chapters_by_key[ch_key] = ch_obj

    # Build 26 playable characters with exact joining stats, inventories, ranks, and supports
    fe8_to_slug = {r[1]: r[0] for r in sup_mod.PLAYABLE_ROSTER}
    playable: list[PlayableCharacter] = []
    playable_by_slug: dict[str, PlayableCharacter] = {}
    core_retreaters = {"DUESSEL", "NATASHA", "KNOLL", "CORMAG"}

    for slug, fe8_char, _sup_sym, role, _fid, en_name, ja_name, zh_name, _earliest_ch in sup_mod.PLAYABLE_ROSTER:
        crow = chars_raw[fe8_char]
        grado_char = f"GRADO_CHAR_{slug}"
        join_ch, join_arr, rank_floors = PLAYABLE_JOIN_SPECS[slug]
        ch_obj = chapters_by_key[join_ch]
        join_udef = next(
            (u for u in ch_obj.unit_arrays[join_arr]
             if u.char_index == grado_char or grado_to_fe8.get(u.char_index) == fe8_char),
            None,
        )
        assert join_udef is not None, f"Missing join UnitDefinition for {slug} in {join_ch}.{join_arr}"
        join_cls = classes_by_id[join_udef.class_index]
        cb = join_cls.get("base", {})
        pb = crow.get("base", {})
        base_stats = {
            s: int(cb.get(s, 0)) + int(pb.get(s, 0))
            for s in ("hp", "pow", "skl", "spd", "def", "res", "con")
        }
        base_stats["lck"] = int(pb.get("lck", 0))
        base_stats["mov"] = int(cb.get("mov", 0))

        # Weapon ranks: FE8 uses character baseRank if nonzero, else class baseRank, then chapter floor
        ranks: dict[str, str] = {}
        char_ranks = crow.get("baseRanks", {})
        cls_ranks = join_cls.get("baseRanks", {})
        for itype in ("ITYPE_SWORD", "ITYPE_LANCE", "ITYPE_AXE", "ITYPE_BOW", "ITYPE_STAFF", "ITYPE_ANIMA", "ITYPE_LIGHT", "ITYPE_DARK"):
            val = char_ranks.get(itype) or cls_ranks.get(itype)
            floor_val = rank_floors.get(itype)
            if floor_val and (not val or WPN_RANK_ORDER[floor_val] > WPN_RANK_ORDER[val]):
                val = floor_val
            if val and val != "WPN_EXP_0":
                ranks[itype] = val

        growths_raw = crow.get("growth", {})
        growths = {s: int(growths_raw.get(s, 0)) for s in ("hp", "pow", "skl", "spd", "lck", "def", "res")}

        srec = support_records.get(fe8_char, {})
        sup_list: list[tuple[str, int, int]] = []
        for partner_fe8, b_exp, g_exp in zip(
            srec.get("characters", []),
            srec.get("supportExpBase", []),
            srec.get("supportExpGrowth", []),
        ):
            sup_list.append((fe8_to_slug[partner_fe8], int(b_exp), int(g_exp)))

        defeat_rule = "game_over" if slug == "AMELIA" else ("core_retreater" if slug in core_retreaters else "permadeath")
        descs = resolver.all_locales_by_id(int(crow.get("descTextId", 0)))
        names = {"en": en_name, "ja": ja_name, "zh-Hans": zh_name}

        pc = PlayableCharacter(
            slug=slug,
            fe8_char=fe8_char,
            grado_char=grado_char,
            role=role,
            defeat_rule=defeat_rule,
            names=names,
            descs=descs,
            join_chapter=join_ch,
            join_class=join_udef.class_index,
            join_level=join_udef.level,
            default_class=crow["defaultClass"],
            base_level=int(crow.get("baseLevel", 1)),
            portrait_id=int(crow.get("portrait", 0)),
            affinity=crow.get("affinity", ""),
            base_stats=base_stats,
            growths=growths,
            weapon_ranks=ranks,
            join_items=list(join_udef.items),
            attributes=list(crow.get("attributes", [])),
            supports=sup_list,
        )
        playable.append(pc)
        playable_by_slug[slug] = pc

    # Build named boss & antagonist list from chapters + characters.json
    boss_map: dict[str, BossRecord] = {}
    boss_order: list[str] = []
    for ch in chapters:
        for arr_name, ulist in ch.unit_arrays.items():
            if (
                arr_name in CUTSCENE_ONLY_UNIT_ARRAYS
                or "Easy" in arr_name
                or "Deploy" in arr_name
                or "Fallback" in arr_name
            ):
                continue
            for u in ulist:
                if u.allegiance != "FACTION_ID_RED":
                    continue
                fe8_id = grado_to_fe8.get(u.char_index, u.char_index)
                crow = chars_raw.get(fe8_id)
                if crow is None:
                    continue
                if "CA_BOSS" not in crow.get("attributes", []):
                    continue
                if u.char_index not in boss_map:
                    cls_obj = classes_by_id[u.class_index]
                    cb = cls_obj.get("base", {})
                    pb = crow.get("base", {})
                    bstats = {
                        s: int(cb.get(s, 0)) + int(pb.get(s, 0))
                        for s in ("hp", "pow", "skl", "spd", "def", "res", "con")
                    }
                    bstats["lck"] = int(pb.get("lck", 0))
                    bstats["mov"] = int(cb.get("mov", 0))
                    # BOSS-DREAM Normal stats override in chfinal_events.c
                    if u.char_index == "GRADO_CHAR_BOSS_DREAM":
                        bstats.update({"hp": 72, "pow": 24, "skl": 20, "spd": 18, "lck": 0, "def": 22, "res": 22})
                    boss_map[u.char_index] = BossRecord(
                        grado_char=u.char_index,
                        fe8_char=fe8_id,
                        chapters=[],
                        names=resolver.all_locales_by_id(int(crow.get("nameTextId", 0))),
                        descs=resolver.all_locales_by_id(int(crow.get("descTextId", 0))),
                        class_id=u.class_index,
                        level=u.level,
                        base_stats=bstats,
                        weapon_ranks=dict(crow.get("baseRanks", {})),
                        items_by_chapter={},
                        drops_by_chapter={},
                    )
                    boss_order.append(u.char_index)
                br = boss_map[u.char_index]
                if ch.key not in br.chapters:
                    cls_obj_ch = classes_by_id[u.class_index]
                    cb_ch = cls_obj_ch.get("base", {})
                    pb_ch = crow.get("base", {})
                    bstats_ch = {
                        s: int(cb_ch.get(s, 0)) + int(pb_ch.get(s, 0))
                        for s in ("hp", "pow", "skl", "spd", "def", "res", "con")
                    }
                    bstats_ch["lck"] = int(pb_ch.get("lck", 0))
                    bstats_ch["mov"] = int(cb_ch.get("mov", 0))
                    if u.char_index == "GRADO_CHAR_BOSS_DREAM":
                        bstats_ch.update({"hp": 72, "pow": 24, "skl": 20, "spd": 18, "lck": 0, "def": 22, "res": 22})
                    br.chapters.append(ch.key)
                    br.items_by_chapter[ch.key] = list(u.items)
                    br.drops_by_chapter[ch.key] = u.item_drop
                    br.appearances.append(BossAppearance(
                        chapter=ch.key,
                        class_id=u.class_index,
                        level=u.level,
                        base_stats=bstats_ch,
                        items=list(u.items),
                        item_drop=u.item_drop,
                    ))

    bosses = [boss_map[k] for k in boss_order]

    vanilla_recruits = _load_vanilla_recruits(repo_root)

    return GradoGameData(
        repo_root=repo_root,
        resolver=resolver,
        chapter_asset_table=chapter_asset_table,
        grado_to_fe8_char=grado_to_fe8,
        fe8_char_to_cid=fe8_to_cid,
        vanilla_characters_raw=vanilla_chars_raw,
        vanilla_recruits=vanilla_recruits,
        characters_raw=chars_raw,
        characters_by_cid=chars_by_cid,
        classes=classes_list,
        classes_by_id=classes_by_id,
        items=items_list,
        items_by_id=items_by_id,
        item_bonuses=item_bonuses,
        promo_branches=promo_branches,
        affinity_bonuses=affinity_bonuses,
        weapon_triangle=weapon_triangle,
        terrain_stats=terrain_stats,
        terrain_flier_stats=terrain_flier_stats,
        move_costs=move_costs,
        playable=playable,
        playable_by_slug=playable_by_slug,
        bosses=bosses,
        chapters=chapters,
        chapters_by_key=chapters_by_key,
        support_policy=support_policy,
        support_themes=support_themes,
        support_records=support_records,
        paired_ending_variants=paired_variants,
        solo_ending_variants=solo_variants,
    )
