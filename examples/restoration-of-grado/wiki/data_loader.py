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
}

CHAPTER_DIMS: dict[str, tuple[int, int]] = {
    "CH00": (16, 12), "CH01": (17, 12), "CH02": (16, 12), "CH03": (17, 13),
    "CH04": (18, 13), "CH05": (17, 12), "CH05X": (15, 11), "CH06": (19, 12),
    "CH07": (17, 13), "CH08": (19, 14), "CH09": (16, 12), "CH10": (17, 12),
    "CH11": (20, 13), "CH12": (18, 13), "CH13": (18, 13), "CH14": (19, 13),
    "CH15": (18, 12), "CH16": (20, 14), "CH17": (20, 14), "CH18": (20, 14),
    "CH18X": (18, 13), "CHFINAL": (20, 15),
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
class ChapterData:
    key: str
    slug: str
    ordinal: int
    event_file: str
    titles: dict[str, str]
    objectives: dict[str, str]
    width: int
    height: int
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
    shops: list[ShopRecord]
    villages: list[tuple[int, int, str]]
    houses: list[tuple[int, int, str]]
    chests: list[tuple[int, int, str]]
    talks: list[tuple[str, str, str]]
    turns: list[tuple[int, int, str, str]]
    areas: list[tuple[int, int, int, int, str]]
    seize_pos: tuple[int, int] | None
    terrain_grid: list[list[str]]


class TrilingualResolver:
    """Resolve any FE8/Grado numeric text ID or Grado segment ID into en/ja/zh-Hans."""

    def __init__(self, repo_root: Path) -> None:
        self.repo_root = repo_root
        grado_text = repo_root / "examples/restoration-of-grado/text"
        bindings = json.loads((grado_text / "bindings.json").read_text(encoding="utf-8"))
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
class GradoGameData:
    repo_root: Path
    resolver: TrilingualResolver
    grado_to_fe8_char: dict[str, str]
    fe8_char_to_cid: dict[str, int]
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
        text = (repo_root / f"graphics/map/TileConfiguration{tc_num}.S").read_text(encoding="utf-8")
        terrains = [
            tok.strip()
            for m in re.finditer(r"\.byte\s+([^\n]+)", text)
            for tok in m.group(1).split(",")
            if tok.strip()
        ]
        configs[tc_num] = terrains
    return configs


def _load_chapter_terrain_grid(repo_root: Path, ch_key: str, tc_num: int, tile_configs: dict[int, list[str]]) -> list[list[str]]:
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
    return [[terrains[mt] if 0 <= mt < len(terrains) else "TERRAIN_NONE" for mt in row] for row in metatiles]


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
            "tileConfigId": _int("tileConfigId", 3),
            "hasPrepScreen": _sym("hasPrepScreen", "FALSE") == "TRUE",
            "easyModeLevelMalus": _int("easyModeLevelMalus", 2),
            "difficultModeLevelBonus": _int("difficultModeLevelBonus", 2),
            "goalWindowDataType": _sym("goalWindowDataType", "GOAL_TYPE_DEFEAT_ALL"),
            "goalWindowEndTurnNumber": _int("goalWindowEndTurnNumber", 0),
            "destPosX": _int("destPosX", 0xFF),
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
    grado_to_fe8, fe8_to_cid = _parse_char_constants(repo_root)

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
        areas = [(int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)), m.group(1))
                 for m in re.finditer(r"\bAREA\s*\([^,]+,\s*(\w+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", c_clean)]

        seize_m = re.search(r"\bSeize\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)", c_clean)
        if not seize_m:
            seize_m = re.search(r"\bSeize_\s*\([^,]+,\s*\w+\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", c_clean)
        seize_pos = (int(seize_m.group(1)), int(seize_m.group(2))) if seize_m else None

        # Deployment limit: count non-empty slots in DeploySlots / PlayerUnits array
        deploy_limit = 0
        for arr_name, ulist in unit_arrays.items():
            if "DeploySlots" in arr_name or arr_name == "sGradoCh00PlayerUnits":
                deploy_limit = len(ulist)
                break

        cd = chapterdata_map[ch_key]
        tc_num = TILE_CONFIG_ID_TO_NUM[cd["tileConfigId"]]
        w, h = CHAPTER_DIMS[ch_key]
        terrain_grid = _load_chapter_terrain_grid(repo_root, ch_key, tc_num, tile_configs)

        ch_obj = ChapterData(
            key=ch_key,
            slug=ch_slug,
            ordinal=ordinal,
            event_file=event_file,
            titles=resolver.all_locales_segment(CHAPTER_TITLE_SEG[ch_key]),
            objectives=resolver.all_locales_segment(CHAPTER_OBJ_SEG[ch_key]),
            width=w,
            height=h,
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
            shops=shops,
            villages=villages,
            houses=houses,
            chests=chests,
            talks=talks,
            turns=turns,
            areas=areas,
            seize_pos=seize_pos,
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
            if "Easy" in arr_name or "Deploy" in arr_name or "Fallback" in arr_name:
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

    return GradoGameData(
        repo_root=repo_root,
        resolver=resolver,
        grado_to_fe8_char=grado_to_fe8,
        fe8_char_to_cid=fe8_to_cid,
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
