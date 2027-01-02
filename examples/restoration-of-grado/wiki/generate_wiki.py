#!/usr/bin/env python3
"""Deterministic trilingual GitHub Wiki generator & validator for Restoration of Grado.

Generates 178 GitHub Wiki Markdown pages, 22 annotated Live Game Map PNGs,
26 playable character portrait PNGs, and 8 animated 96x80 full-face GIFs
(eye blink + 3-frame talking mouth) for the 8 new original Grado characters,
modeled after fireemblem.net/fe/fe8/index.htm:
  - Emits trilingual framework navigation (`Home.md`, `Home-JA.md`, `Home-ZH.md`,
    `Projects-Built-on-FE8-Expansion.md`, `Projects-Built-on-FE8-Expansion-JA.md`,
    `Projects-Built-on-FE8-Expansion-ZH.md`, and `_Sidebar.md`) from the
    repository's single source of truth (`docs/i18n/wiki_portal.json` +
    `docs/i18n/manifest.json` via `scripts/docs_i18n.py`).
  - Emits 57 player-facing pages in each of the 3 game-supported languages:
      * Simplified Chinese (zh-Hans -> *-ZH*)
      * English (en -> *-EN*)
      * Japanese (ja -> *-JA*)
    covering the Portal Index, all 22 Chapter Walkthroughs (with annotated Live
    Game Maps, decoded Tactical Terrain Maps, rosters, per-phase reinforcement
    tables, area events, rewards, shops, choices, and strategies), 22 separate
    Chapter Story & Dialogue Script pages (generated verbatim from source
    bindings and trilingual catalogs), and 12 Detailed Game Data, Differences &
    Story/Play Guides (with 80x72 character portraits on Character Recruitment
    & Profiles).
"""

from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path
import re
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Support running both as `python3 examples/restoration-of-grado/wiki/generate_wiki.py`
# and via importlib from unit tests.
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

import chapters_i18n  # noqa: E402
import data_loader  # noqa: E402
import i18n  # noqa: E402
import render_maps  # noqa: E402
import render_portraits  # noqa: E402
import story_script  # noqa: E402
import wiki_slugs  # noqa: E402
from scripts import docs_i18n  # noqa: E402

LOCALES = wiki_slugs.GRADO_LOCALES
LOCALE_SLUG = wiki_slugs.GRADO_LOCALE_SLUG
WPN_RANK_LETTER = data_loader.WPN_RANK_LETTER

DATA_PAGES: tuple[tuple[str, str], ...] = wiki_slugs.GRADO_DATA_PAGES

# Compact ASCII tactical map glyphs (100% original data-derived, zero bitmap copyright issues)
TERRAIN_CHAR: dict[str, str] = {
    "TERRAIN_PLAINS": ".",
    "TERRAIN_ROAD": "=",
    "TERRAIN_FLOOR_REGULAR": ".",
    "TERRAIN_FLOOR_MAGIC": "*",
    "TERRAIN_FOREST": "t",
    "TERRAIN_THICKET": "T",
    "TERRAIN_MOUNTAIN": "^",
    "TERRAIN_PEAK": "M",
    "TERRAIN_FORT": "+",
    "TERRAIN_GATE_CASTLE": "G",
    "TERRAIN_THRONE": "K",
    "TERRAIN_PILLAR": "o",
    "TERRAIN_VILLAGE_REGULAR": "V",
    "TERRAIN_VILLAGE_CLOSED": "v",
    "TERRAIN_HOUSE": "H",
    "TERRAIN_ARMORY": "A",
    "TERRAIN_VENDOR": "S",
    "TERRAIN_ARENA_REGULAR": "@",
    "TERRAIN_CHEST_FULL": "C",
    "TERRAIN_CHEST_EMPTY": "c",
    "TERRAIN_SAND": ":",
    "TERRAIN_DESERT": ":",
    "TERRAIN_RIVER": "~",
    "TERRAIN_SEA": "~",
    "TERRAIN_LAKE": "~",
    "TERRAIN_WATER": "~",
    "TERRAIN_BRIDGE_REGULAR": "=",
    "TERRAIN_BRIDGE_14": "=",
    "TERRAIN_STAIRS": "%",
    "TERRAIN_DOOR": "D",
    "TERRAIN_RUINS_REGULAR": "r",
    "TERRAIN_WALL_REGULAR": "#",
    "TERRAIN_WALL_DAMAGED": "#",
    "TERRAIN_ROOF": "#",
    "TERRAIN_CLIFF": "X",
    "TERRAIN_FENCE_REGULAR": "#",
    "TERRAIN_FENCE_32": "#",
    "TERRAIN_BRACE": "#",
    "TERRAIN_TILE_2C": "#",
    "TERRAIN_TILE_2E": "#",
    "TERRAIN_BONE": "#",
    "TERRAIN_DARK": "#",
    "TERRAIN_CUSTOM_0": "b",
    "TERRAIN_CUSTOM_1": "d",
}

MAP_LEGEND: dict[str, str] = {
    "zh-Hans": "`.`平地/地板 `=`道路/桥梁 `t`森林 `^`山地 `+`砦 `o`柱 `b`书架 `d`书桌 `~`水域 `#`墙/屋顶 `X`悬崖 | `P`我方起点 `B`Boss `★`制压/目标 `R`可招募/关键NPC `V`村庄 `H`民家 `C`宝箱 `A`武器店 `S`道具店 `@`斗技场",
    "en": "`.` Plains/Floor `=` Road/Bridge `t` Forest `^` Mountain `+` Fort `o` Pillar `b` Bookshelf `d` Desk `~` Water `#` Wall/Roof `X` Cliff | `P` Start `B` Boss `★` Seize/Goal `R` Recruit/Key NPC `V` Village `H` House `C` Chest `A` Armory `S` Vendor `@` Arena",
    "ja": "`.`平地/床 `=`道/橋 `t`森 `^`山 `+`砦 `o`柱 `b`本棚 `d`書机 `~`水 `#`壁/屋根 `X`崖 | `P`自軍開始 `B`ボス `★`制圧/目標 `R`加入/重要NPC `V`村 `H`民家 `C`宝箱 `A`武器屋 `S`道具屋 `@`闘技場",
}

CLASS_SKILL_NOTES: dict[str, dict[str, str]] = {
    "CLASS_SWORDMASTER":     {"zh-Hans": "必杀 +15%", "en": "Crit +15%", "ja": "必殺+15%"},
    "CLASS_SWORDMASTER_F":   {"zh-Hans": "必杀 +15%", "en": "Crit +15%", "ja": "必殺+15%"},
    "CLASS_BERSERKER":       {"zh-Hans": "必杀 +15%，可渡海登山", "en": "Crit +15%; crosses peaks/water", "ja": "必殺+15%・高山/海移動可"},
    "CLASS_SNIPER":          {"zh-Hans": "必中（Sure Shot）", "en": "Sure Shot", "ja": "必的"},
    "CLASS_SNIPER_F":        {"zh-Hans": "必中（Sure Shot）", "en": "Sure Shot", "ja": "必的"},
    "CLASS_WYVERN_KNIGHT":   {"zh-Hans": "贯通（Pierce）、飞行、再移动", "en": "Pierce, Flying, Canto", "ja": "貫通・飛行・再移動"},
    "CLASS_WYVERN_KNIGHT_F": {"zh-Hans": "贯通（Pierce）、飞行、再移动", "en": "Pierce, Flying, Canto", "ja": "貫通・飛行・再移動"},
    "CLASS_GENERAL":         {"zh-Hans": "大盾（Great Shield）", "en": "Great Shield", "ja": "大盾"},
    "CLASS_GENERAL_F":       {"zh-Hans": "大盾（Great Shield）", "en": "Great Shield", "ja": "大盾"},
    "CLASS_ASSASSIN":        {"zh-Hans": "瞬杀（Silencer）、盗贼视野", "en": "Silencer, Thief vision", "ja": "瞬殺・盗賊視界"},
    "CLASS_ASSASSIN_F":      {"zh-Hans": "瞬杀（Silencer）、盗贼视野", "en": "Silencer, Thief vision", "ja": "瞬殺・盗賊視界"},
    "CLASS_ROGUE":           {"zh-Hans": "无钥匙开锁（Pick）、偷窃", "en": "Pick (keyless lockpick), Steal", "ja": "鍵開け（鍵不要）・盗む"},
    "CLASS_THIEF":           {"zh-Hans": "偷窃（Steal）、盗贼钥匙开锁", "en": "Steal, Lockpick", "ja": "盗む・鍵開け"},
    "CLASS_BISHOP":          {"zh-Hans": "魔物克星（Slayer：对魔物 ×3）", "en": "Slayer (×3 vs Monsters)", "ja": "魔物特効（魔物に威力×3）"},
    "CLASS_BISHOP_F":        {"zh-Hans": "魔物克星（Slayer：对魔物 ×3）", "en": "Slayer (×3 vs Monsters)", "ja": "魔物特効（魔物に威力×3）"},
    "CLASS_SUMMONER":        {"zh-Hans": "召唤幻灵（Summon）", "en": "Summon Phantom", "ja": "召喚（亡霊戦士）"},
    "CLASS_DANCER":          {"zh-Hans": "舞蹈（再行动）", "en": "Dance (Refresh ally)", "ja": "踊る（再行動）"},
    "CLASS_PALADIN":         {"zh-Hans": "骑兵、再移动", "en": "Mounted, Canto", "ja": "騎馬・再移動"},
    "CLASS_PALADIN_F":       {"zh-Hans": "骑兵、再移动", "en": "Mounted, Canto", "ja": "騎馬・再移動"},
    "CLASS_GREAT_KNIGHT":    {"zh-Hans": "重甲骑兵、三武器、再移动", "en": "Armored Cavalry, 3 weapons, Canto", "ja": "重装騎馬・3武器・再移動"},
    "CLASS_GREAT_KNIGHT_F":  {"zh-Hans": "重甲骑兵、三武器、再移动", "en": "Armored Cavalry, 3 weapons, Canto", "ja": "重装騎馬・3武器・再移動"},
    "CLASS_FALCON_KNIGHT":   {"zh-Hans": "飞行、再移动", "en": "Flying, Canto", "ja": "飛行・再移動"},
    "CLASS_WYVERN_LORD":     {"zh-Hans": "飞行、再移动", "en": "Flying, Canto", "ja": "飛行・再移動"},
    "CLASS_WYVERN_LORD_F":   {"zh-Hans": "飞行、再移动", "en": "Flying, Canto", "ja": "飛行・再移動"},
    "CLASS_VALKYRIE":        {"zh-Hans": "骑兵、再移动", "en": "Mounted, Canto", "ja": "騎馬・再移動"},
    "CLASS_MAGE_KNIGHT":     {"zh-Hans": "骑兵、再移动", "en": "Mounted, Canto", "ja": "騎馬・再移動"},
    "CLASS_MAGE_KNIGHT_F":   {"zh-Hans": "骑兵、再移动", "en": "Mounted, Canto", "ja": "騎馬・再移動"},
    "CLASS_RANGER":          {"zh-Hans": "骑兵、再移动", "en": "Mounted, Canto", "ja": "騎馬・再移動"},
    "CLASS_RANGER_F":        {"zh-Hans": "骑兵、再移动", "en": "Mounted, Canto", "ja": "騎馬・再移動"},
    "CLASS_NECROMANCER":     {"zh-Hans": "召唤幻灵、暗/杖最高级", "en": "Summon, Dark/Staff mastery", "ja": "召喚・闇/杖上位"},
}


COORD_LABELS: dict[str, dict[str, str]] = {
    "开场":       {"zh-Hans": "开场",         "en": "Opening",         "ja": "開始時"},
    "过关":       {"zh-Hans": "过关",         "en": "Clear",           "ja": "クリア時"},
    "过关抉择":   {"zh-Hans": "过关抉择",     "en": "Clear Choice",    "ja": "クリア選択"},
    "谈判 / 过关": {"zh-Hans": "谈判 / 过关", "en": "Talk / Clear",    "ja": "交渉／クリア"},
    "开场 / 过关": {"zh-Hans": "开场 / 过关", "en": "Start / Clear",   "ja": "開始／クリア"},
    "对话罗德里希": {"zh-Hans": "对话罗德里希", "en": "Talk Roderich", "ja": "ローデリヒ会話"},
    "5处记忆点":  {"zh-Hans": "5处记忆点",    "en": "5 Memory Tiles",  "ja": "記憶マス×5"},
    "终局":       {"zh-Hans": "终局",         "en": "Finale",          "ja": "決着時"},
}


def fmt_coord(coord: str, locale: str) -> str:
    if coord in COORD_LABELS:
        return COORD_LABELS[coord][locale]
    return coord


def page_name(locale: str, suffix: str = "") -> str:
    base = f"Restoration-of-Grado-{LOCALE_SLUG[locale]}"
    return f"{base}-{suffix}" if suffix else base


def esc_md(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def lang_switcher(current_locale: str, suffix: str = "") -> str:
    parts = []
    for loc in LOCALES:
        label = i18n.UI[loc]["lang_name"]
        target = page_name(loc, suffix)
        if loc == current_locale:
            parts.append(f"**{label}**")
        else:
            parts.append(f"[{label}]({target})")
    return "🌐 " + " | ".join(parts)


def fmt_class(g: data_loader.GradoGameData, cls_id: str, locale: str) -> str:
    cl = g.classes_by_id.get(cls_id)
    if not cl:
        return cls_id
    name = g.resolver.text_by_id(int(cl.get("nameTextId", 0)), locale)
    return name or cls_id


def fmt_item(g: data_loader.GradoGameData, item_id: str, locale: str) -> str:
    it = g.items_by_id.get(item_id)
    if not it:
        return item_id
    name = g.resolver.text_by_id(int(it.get("nameTextId", 0)), locale)
    return name or item_id


def fmt_char_name(g: data_loader.GradoGameData, char_sym: str, locale: str) -> str:
    # Check playable first
    fe8_id = g.grado_to_fe8_char.get(char_sym, char_sym)
    for pc in g.playable:
        if pc.grado_char == char_sym or pc.fe8_char == fe8_id:
            return pc.names[locale]
    crow = g.characters_raw.get(fe8_id)
    if crow is None and fe8_id.startswith("0x"):
        crow = g.characters_by_cid.get(int(fe8_id, 16))
    if crow is None and fe8_id.isdigit():
        crow = g.characters_by_cid.get(int(fe8_id))
    if crow is not None:
        name = g.resolver.text_by_id(int(crow.get("nameTextId", 0)), locale)
        if name:
            return name
    return char_sym


def fmt_ranks(ranks: dict[str, str], locale: str) -> str:
    if not ranks:
        return "—"
    parts = []
    for itype, val in ranks.items():
        ltr = WPN_RANK_LETTER.get(val, val)
        if ltr == "-":
            continue
        tname = i18n.WPN_TYPE_NAMES.get(itype, {}).get(locale, itype)
        parts.append(f"{tname} {ltr}")
    return " / ".join(parts) if parts else "—"


def fmt_ai(ai: list[str], locale: str) -> str:
    if not ai:
        return "—"
    a0 = ai[0]
    a1 = ai[1] if len(ai) > 1 else ""
    try:
        a3 = int(ai[3], 0) if len(ai) > 3 else 0
    except ValueError:
        a3 = 0
    if (a3 & 0x20) != 0:
        return {"zh-Hans": "原地待机（不移动）", "en": "Stationary (No Move)", "ja": "その場待機（移動しない）"}[locale]
    if a0 in ("AI_A_00", "0"):
        if a1 == "AI_B_03":
            return {"zh-Hans": "范围迎击", "en": "Attack in Range", "ja": "範囲内迎撃"}[locale]
        return {"zh-Hans": "主动进攻", "en": "Aggressive", "ja": "積極攻撃"}[locale]
    if a0 == "AI_A_03":
        return {"zh-Hans": "原地待机（不移动）", "en": "Stationary (No Move)", "ja": "その場待機（移動しない）"}[locale]
    if a1 == "GRADO_AI_B_ESCORT_DEST":
        return {"zh-Hans": "避险前进/抵达目标", "en": "Escort / Advance", "ja": "安全移動・目的地へ"}[locale]
    if a0 == "AI_A_06":
        return {"zh-Hans": "避战撤离", "en": "Escape / Flee", "ja": "避難・撤退"}[locale]
    return ", ".join(ai[:2])


def item_price(it: dict[str, Any]) -> int:
    cost_per = int(it.get("costPerUse", 0))
    uses = int(it.get("maxUses", 0))
    if cost_per <= 0:
        return 0
    return cost_per * max(uses, 1)


def fmt_item_bonuses(bonuses: dict[str, int], locale: str) -> str:
    labels = {
        "hp":  {"zh-Hans": "HP", "en": "HP", "ja": "HP"},
        "pow": {"zh-Hans": "力/魔", "en": "Str/Mag", "ja": "力/魔"},
        "skl": {"zh-Hans": "技", "en": "Skl", "ja": "技"},
        "spd": {"zh-Hans": "速", "en": "Spd", "ja": "速"},
        "lck": {"zh-Hans": "运", "en": "Lck", "ja": "運"},
        "def": {"zh-Hans": "守", "en": "Def", "ja": "守"},
        "res": {"zh-Hans": "魔防", "en": "Res", "ja": "魔防"},
        "mov": {"zh-Hans": "移动", "en": "Mov", "ja": "移動"},
        "con": {"zh-Hans": "体格", "en": "Con", "ja": "体格"},
    }
    return ", ".join(f"{labels.get(k, {}).get(locale, k)}+{v}" for k, v in bonuses.items() if v)


def render_tactical_map(g: data_loader.GradoGameData, ch: data_loader.ChapterData, locale: str) -> str:
    grid = [[TERRAIN_CHAR.get(t, ".") for t in row] for row in ch.terrain_grid]
    w, h = ch.width, ch.height

    def put(x: int, y: int, sym: str) -> None:
        if 0 <= y < h and 0 <= x < w:
            grid[y][x] = sym

    # Player starts
    for arr_name, ulist in ch.unit_arrays.items():
        if "DeploySlots" in arr_name or arr_name == "sGradoCh00PlayerUnits":
            for u in ulist:
                put(u.x, u.y, "P")
        elif "Npc" in arr_name or "Join" in arr_name or "Delegates" in arr_name or "Witnesses" in arr_name or "Wagons" in arr_name or "Envoy" in arr_name or "Refugees" in arr_name or "Evacuees" in arr_name:
            for u in ulist:
                put(u.x, u.y, "R")

    # Locations
    for x, y, _ in ch.villages:
        put(x, y, "V")
    for x, y, _ in ch.houses:
        put(x, y, "H")
    for x, y, _ in ch.chests:
        put(x, y, "C")
    for sh in ch.shops:
        put(sh.x, sh.y, "A" if sh.kind in ("armory", "secret") else "S")

    # Bosses
    for arr_name, ulist in ch.unit_arrays.items():
        if "Easy" in arr_name:
            continue
        for u in ulist:
            if u.allegiance == "FACTION_ID_RED":
                fe8_id = g.grado_to_fe8_char.get(u.char_index, u.char_index)
                crow = g.characters_raw.get(fe8_id)
                if crow and "CA_BOSS" in crow.get("attributes", []):
                    put(u.x, u.y, "B")

    # Seize / escape goal
    if ch.seize_pos:
        put(ch.seize_pos[0], ch.seize_pos[1], "★")
    elif ch.dest_pos[0] != 0xFF:
        put(ch.dest_pos[0], ch.dest_pos[1], "★")

    # Format with coordinate axes
    tens = "    " + "".join(str(x // 10) if x >= 10 else " " for x in range(w))
    ones = "    " + "".join(str(x % 10) for x in range(w))
    lines = [tens, ones, "   +" + "-" * w + "+"]
    for y, row in enumerate(grid):
        lines.append(f"{y:2d} |" + "".join(row) + "|")
    lines.append("   +" + "-" * w + "+")
    return "```text\n" + "\n".join(lines) + "\n```\n\n" + f"> **{i18n.UI[locale]['tbl_map_legend']}:** {MAP_LEGEND[locale]}"


def compute_expected_stats(
    g: data_loader.GradoGameData,
    pc: data_loader.PlayableCharacter,
    target_cls_id: str | None = None,
    levels_before_promo: int = 0,
    levels_after_promo: int = 0,
) -> dict[str, float]:
    """Compute exact FE8 expected average stats clamped to class caps."""
    cur_cls = g.classes_by_id[pc.join_class]
    cur_caps = cur_cls.get("max", {})
    stats: dict[str, float] = {
        s: float(pc.base_stats[s]) for s in ("hp", "pow", "skl", "spd", "lck", "def", "res")
    }
    caps_lck = 30
    for s in stats:
        cap = caps_lck if s == "lck" else int(cur_caps.get(s, 20))
        stats[s] = min(float(cap), stats[s] + levels_before_promo * (pc.growths[s] / 100.0))

    if target_cls_id and target_cls_id in g.classes_by_id:
        promo_cls = g.classes_by_id[target_cls_id]
        pgain = promo_cls.get("promotionGain", {})
        pcaps = promo_cls.get("max", {})
        for s in stats:
            gain = float(pgain.get(s, 0)) if s != "lck" else 0.0
            cap = caps_lck if s == "lck" else int(pcaps.get(s, 30))
            val = min(float(cap), stats[s] + gain)
            stats[s] = min(float(cap), val + levels_after_promo * (pc.growths[s] / 100.0))
    return stats


def get_home_slugs(repo_root: Path = REPO_ROOT) -> dict[str, str]:
    """Read validated framework Home slugs from ``docs/i18n/wiki_portal.json``."""
    return docs_i18n.get_wiki_home_pages(str(repo_root))


def render_framework_pages(repo_root: Path = REPO_ROOT) -> dict[str, str]:
    """Render trilingual Home pages and _Sidebar.md from single source."""
    return docs_i18n.render_wiki_framework_pages(str(repo_root))


def render_home_md(locale: str = "en", repo_root: Path = REPO_ROOT) -> str:
    """Render localized root Home page from docs/i18n/wiki_portal.json."""
    home_slugs = get_home_slugs(repo_root)
    return render_framework_pages(repo_root)[f"{home_slugs[locale]}.md"]


def render_sidebar_md(repo_root: Path = REPO_ROOT) -> str:
    """Render trilingual _Sidebar.md from docs/i18n/wiki_portal.json."""
    return render_framework_pages(repo_root)["_Sidebar.md"]


def render_portal(
    g: data_loader.GradoGameData,
    locale: str,
    home_slugs: dict[str, str] | None = None,
) -> str:
    u = i18n.UI[locale]
    resolved_homes = home_slugs if home_slugs is not None else get_home_slugs(REPO_ROOT)
    home_slug = resolved_homes[locale]
    lines: list[str] = [
        f"# {u['game_title']}",
        "",
        f"*{u['game_subtitle']}*",
        "",
        f"{lang_switcher(locale)} · [{u['back_to_framework']}]({home_slug})",
        "",
        f"## {u['section_overview']}",
        "",
        "| | |",
        "| --- | --- |",
    ]
    for k, v in i18n.PORTAL_INFO_CARD[locale]:
        lines.append(f"| **{esc_md(k)}** | {v} |")

    # Highlight section: Key Differences from Original Official FE8
    lines.extend(["", f"## {u['section_differences_highlight']}", ""])
    for bullet in i18n.DIFFERENCES_PORTAL_BULLETS[locale]:
        lines.append(f"- {bullet}")
    lines.extend([
        "",
        f"➡️ **[{u['page_differences']}]({page_name(locale, 'Differences')})**",
    ])

    # Walkthrough guide grouped by Act (fireemblem.net/fe/fe8/index.htm style grid!)
    lines.extend(["", f"## {u['section_walkthrough']}", ""])
    recruits_by_ch: dict[str, list[str]] = {}
    for pc in g.playable:
        recruits_by_ch.setdefault(pc.join_chapter, []).append(pc.names[locale])

    acts = [
        (u["act_1"], ["CH00", "CH01", "CH02", "CH03", "CH04"]),
        (u["act_2"], ["CH05", "CH05X", "CH06", "CH07", "CH08"]),
        (u["act_3"], ["CH09", "CH10", "CH11", "CH12"]),
        (u["act_4"], ["CH13", "CH14", "CH15", "CH16", "CH17", "CH18", "CH18X", "CHFINAL"]),
    ]
    for act_title, ch_keys in acts:
        lines.extend([
            f"### {act_title}",
            "",
            f"| {u['tbl_chapter']} | {u['tbl_title']} | {u['tbl_story_page']} | {u['tbl_objective']} | {u['tbl_map']} | {u['tbl_deploy']} | {u['tbl_recruits']} |",
            "| --- | --- | --- | --- | --- | ---: | --- |",
        ])
        for ck in ch_keys:
            ch = g.chapters_by_key[ck]
            p = page_name(locale, ch.slug)
            sp = page_name(locale, wiki_slugs.grado_story_slug(ch.slug))
            gaiden_badge = f" `{u['gaiden_tag']}`" if "X" in ck else ""
            rec_str = ", ".join(recruits_by_ch.get(ck, [])) or "—"
            lines.append(
                f"| **{ck}**{gaiden_badge} | [{esc_md(ch.titles[locale])}]({p}) | [{u['link_story_script']}]({sp}) | {esc_md(ch.objectives[locale])} | `{ch.width}×{ch.height}` | {ch.deploy_limit} | {esc_md(rec_str)} |"
            )
        lines.append("")

    # Detailed Game Data Grid (2 columns like fireemblem.net data matrix)
    lines.extend([
        f"## {u['section_data']}",
        "",
        f"| {u['section_data']} | {u['section_story_choices']} / {u['section_play']} |",
        "| --- | --- |",
    ])
    left_pages = DATA_PAGES[:6]
    right_pages = DATA_PAGES[6:]
    max_len = max(len(left_pages), len(right_pages))
    for i in range(max_len):
        lcell = f"[{u[left_pages[i][1]]}]({page_name(locale, left_pages[i][0])})" if i < len(left_pages) else ""
        rcell = f"[{u[right_pages[i][1]]}]({page_name(locale, right_pages[i][0])})" if i < len(right_pages) else ""
        lines.append(f"| {lcell} | {rcell} |")

    lines.extend(["", "---", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"


def render_chapter(g: data_loader.GradoGameData, ch: data_loader.ChapterData, idx: int, locale: str) -> str:
    u = i18n.UI[locale]
    guide = chapters_i18n.CHAPTER_GUIDES[ch.key]
    map_idx = render_maps.assign_chapter_map_indices(g, ch)

    story_page = page_name(locale, wiki_slugs.grado_story_slug(ch.slug))
    nav_parts = []
    if idx > 0:
        prev_ch = g.chapters[idx - 1]
        nav_parts.append(f"⬅️ [{u['prev_ch']}: {esc_md(prev_ch.titles[locale])}]({page_name(locale, prev_ch.slug)})")
    nav_parts.append(f"🏠 [{u['back_to_portal']}]({page_name(locale)})")
    nav_parts.append(f"📖 [{u['link_story_script']}]({story_page})")
    if idx + 1 < len(g.chapters):
        next_ch = g.chapters[idx + 1]
        nav_parts.append(f"[{u['next_ch']}: {esc_md(next_ch.titles[locale])}]({page_name(locale, next_ch.slug)}) ➡️")
    nav_bar = " · ".join(nav_parts)

    prep_str = u["tbl_yes"] if ch.has_prep else u["tbl_no"]
    defeat_str = guide["special_defeat"][locale] if guide["special_defeat"] else u["defeat_amelia"]
    diff_str = f"Easy `-{ch.easy_malus} Lv` / Normal `±0` / Hard `+{ch.hard_bonus} Lv`"

    lines: list[str] = [
        f"# {ch.titles[locale]}",
        "",
        lang_switcher(locale, ch.slug),
        "",
        nav_bar,
        "",
        f"## {u['tbl_chapter_meta']}",
        "",
        "| | |",
        "| --- | --- |",
        f"| **{u['meta_map_size']}** | `{ch.width} × {ch.height}` (TileConfig {ch.tile_config_num}) |",
        f"| **{u['meta_prep']}** | {prep_str} |",
        f"| **{u['meta_deploy']}** | {ch.deploy_limit} |",
        f"| **{u['meta_victory']}** | {esc_md(ch.objectives[locale])} |",
        f"| **{u['meta_defeat']}** | {defeat_str} |",
        f"| **{u['meta_diff']}** | {diff_str} |",
        f"| **{u['meta_bgm']}** | `{ch.bgm_blue}` / `{ch.bgm_red}` |",
        "",
        f"## {u['tbl_live_map']}",
        "",
        f"![{esc_md(ch.titles[locale])} — {u['tbl_live_map']}](images/maps/{ch.key}.png)",
        "",
        f"> {u['tbl_live_map_legend']}",
    ]

    if map_idx.area_events:
        lines.extend([
            "",
            f"### {u['tbl_area_events']}",
            "",
            f"| {u['tbl_idx']} | {u['tbl_area_range']} | {u['tbl_area_desc']} |",
            "| --- | --- | --- |",
        ])
        for ae in map_idx.area_events:
            aw = ae.x2 - ae.x1 + 1
            ah = ae.y2 - ae.y1 + 1
            rng = f"`({ae.x1}, {ae.y1})`" if (aw == 1 and ah == 1) else f"`({ae.x1}, {ae.y1})–({ae.x2}, {ae.y2})` ({aw}×{ah})"
            lines.append(f"| **`{ae.index}`** | {rng} | {ae.labels[locale]} |")

    if map_idx.player_badges:
        lines.extend([
            "",
            f"### {u['tbl_player_starts']}",
            "",
        ])
        if ch.has_prep:
            lines.append(u["tbl_prep_slot_note"])
            lines.append("")
        col_who = u["tbl_deploy_slot"] if ch.has_prep else u["tbl_char"]
        lines.extend([
            f"| {u['tbl_idx']} | {col_who} | {u['tbl_coord']} |",
            "| --- | --- | --- |",
        ])
        for slot_i, (pbadge, pu) in enumerate(map_idx.player_badges, 1):
            if ch.has_prep:
                label = u["tbl_slot_leader"] if slot_i == 1 else u["tbl_slot_n"].format(n=slot_i)
            else:
                label = esc_md(fmt_char_name(g, pu.char_index, locale))
            lines.append(f"| **`{pbadge}`** | {label} | `({pu.x}, {pu.y})` |")

    lines.extend([
        "",
        f"## {u['tbl_tactical_map']}",
        "",
        render_tactical_map(g, ch, locale),
        "",
        f"## {u['tbl_story_notes']}",
        "",
        guide["story"][locale],
        "",
        f"📖 {u['story_nav_from_walkthrough']} **[{esc_md(ch.titles[locale])} — {u['story_page_suffix']}]({story_page})**",
        "",
        f"## {u['tbl_walkthrough']}",
        "",
    ])
    for step_i, step in enumerate(guide["walkthrough"][locale], 1):
        lines.append(f"{step_i}. {step}")
    if guide["tips"][locale]:
        lines.append("")
        for tip in guide["tips"][locale]:
            lines.append(f"> 💡 {tip}")

    # Recruits in this chapter
    ch_recruits = [pc for pc in g.playable if pc.join_chapter == ch.key]
    if ch_recruits:
        lines.extend([
            "",
            f"## {u['tbl_recruits_sec']}",
            "",
            f"| {u['tbl_char']} | {u['tbl_class']} | {u['tbl_lv']} | {u['tbl_items']} | {u['tbl_join_how']} |",
            "| --- | --- | ---: | --- | --- |",
        ])
        for pc in ch_recruits:
            it_str = ", ".join(fmt_item(g, it, locale) for it in pc.join_items) or "—"
            lines.append(
                f"| **[{esc_md(pc.names[locale])}]({page_name(locale, 'Characters-Stats')})** | {esc_md(fmt_class(g, pc.join_class, locale))} | {pc.join_level} | {esc_md(it_str)} | {i18n.RECRUIT_HOW[pc.slug][locale]} |"
            )

    # Locations, rewards & shops
    if guide["rewards"] or ch.shops:
        lines.extend([
            "",
            f"## {u['tbl_locations_sec']}",
            "",
            f"| {u['tbl_coord']} | {u['tbl_type']} | {u['tbl_reward']} | {u['tbl_cond']} |",
            "| --- | --- | --- | --- |",
        ])
        for rw in guide["rewards"]:
            lines.append(
                f"| `{fmt_coord(rw['coord'], locale)}` | {esc_md(rw['kind'][locale])} | {rw['reward'][locale]} | {rw['cond'][locale]} |"
            )
        for sh in ch.shops:
            shop_label = u[f"shop_{sh.kind}"]
            lines.extend([
                "",
                f"### {shop_label} `({sh.x}, {sh.y})`",
                "",
                f"| {u['tbl_item']} | {u['tbl_rank']} | {u['tbl_uses']} | {u['tbl_price']} |",
                "| --- | --- | ---: | ---: |",
            ])
            for it_id in sh.items:
                it = g.items_by_id.get(it_id, {})
                rank_l = WPN_RANK_LETTER.get(it.get("requiredWexp", "WPN_EXP_0"), "—")
                uses = int(it.get("maxUses", 0))
                pr = item_price(it)
                lines.append(f"| {esc_md(fmt_item(g, it_id, locale))} | {rank_l} | {uses} | {pr:,}{u['gold_unit']} |")

    # Strategic Choices in this chapter
    ch_choices = [c for c in i18n.CHOICES_MATRIX if c["chapter"] == ch.key]
    if ch_choices:
        lines.extend(["", f"## {u['tbl_choices_sec']}", ""])
        for ch_c in ch_choices:
            lines.append(f"### {ch_c['title'][locale]} (`{ch_c['state']}`)")
            lines.append("")
            lines.append(f"| {u['tbl_option']} | {u['tbl_notes']} |")
            lines.append("| --- | --- |")
            for seg_id, note_map in ch_c["options"]:
                opt_label = g.resolver.text_segment(seg_id, locale)
                lines.append(f"| **{esc_md(opt_label)}** | {note_map[locale]} |")
            lines.append("")
        lines.append(f"➡️ [{u['page_choices']}]({page_name(locale, 'Choices-Endings')})")

    # NPC Units (with N# map index)
    if map_idx.npc_badges:
        lines.extend([
            "",
            f"## {u['tbl_npc_units']}",
            "",
            f"| {u['tbl_idx']} | {u['tbl_char']} | {u['tbl_class']} | {u['tbl_lv']} | {u['tbl_coord']} | {u['tbl_items']} |",
            "| --- | --- | --- | ---: | --- | --- |",
        ])
        for nbadge, nu in map_idx.npc_badges:
            it_str = ", ".join(fmt_item(g, it, locale) for it in nu.items) or "—"
            lines.append(
                f"| **`{nbadge}`** | {esc_md(fmt_char_name(g, nu.char_index, locale))} | {esc_md(fmt_class(g, nu.class_index, locale))} | {nu.level} | `({nu.x}, {nu.y})` | {esc_md(it_str)} |"
            )

    # Enemy Roster (Normal/Hard baseline, with E# map index)
    if map_idx.enemy_badges:
        lines.extend([
            "",
            f"## {u['tbl_enemy_roster']}",
            "",
            f"| {u['tbl_idx']} | {u['tbl_char']} | {u['tbl_class']} | {u['tbl_lv']} | {u['tbl_coord']} | {u['tbl_items']} | {u['tbl_drop']} | {u['tbl_ai']} |",
            "| --- | --- | --- | ---: | --- | --- | --- | --- |",
        ])
        for ebadge, eu, is_boss in map_idx.enemy_badges:
            ename = fmt_char_name(g, eu.char_index, locale)
            if is_boss:
                ename = f"**[Boss] {ename}**"
            it_str = ", ".join(fmt_item(g, it, locale) for it in eu.items) or "—"
            drop_str = u["tbl_yes"] if eu.item_drop else "—"
            lines.append(
                f"| **`{ebadge}`** | {esc_md(ename)} | {esc_md(fmt_class(g, eu.class_index, locale))} | {eu.level} | `({eu.x}, {eu.y})` | {esc_md(it_str)} | {drop_str} | {fmt_ai(eu.ai, locale)} |"
            )

    if ch.initial_enemies_easy:
        easy_note = {
            "zh-Hans": f"- 简单模式配置：**{len(ch.initial_enemies_easy)}** 名敌军（普通/困难基准 **{len(ch.initial_enemies_normal)}** 名，等级修正 `Easy -{ch.easy_malus} Lv`）。",
            "en": f"- Easy Mode roster: **{len(ch.initial_enemies_easy)}** units vs Normal/Hard baseline **{len(ch.initial_enemies_normal)}** units (`Easy -{ch.easy_malus} Lv`).",
            "ja": f"- イージーモード配置：**{len(ch.initial_enemies_easy)}** 体（ノーマル／ハード基準 **{len(ch.initial_enemies_normal)}** 体、補正 `Easy -{ch.easy_malus} Lv`）。",
        }[locale]
        lines.extend([
            "",
            f"### {u['tbl_easy_roster']}",
            "",
            easy_note,
        ])

    # Reinforcements: phase overview bullets + detailed per-phase/wave Unit Data Tables (with R# map index!)
    lines.extend(["", f"## {u['tbl_reinforcements']}", ""])
    for rline in guide["reinforcements"][locale]:
        lines.append(f"- {rline}")

    if ch.reinforcement_waves:
        lines.extend(["", f"### {u['tbl_reinf_tables']}", ""])
        for wave in ch.reinforcement_waves:
            lines.extend([
                f"#### {wave.phase_labels[locale]}",
                "",
                f"*{wave.condition_labels[locale]}*",
                "",
                f"| {u['tbl_idx']} | {u['tbl_char']} | {u['tbl_class']} | {u['tbl_lv']} | {u['tbl_coord']} | {u['tbl_items']} | {u['tbl_drop']} | {u['tbl_ai']} |",
                "| --- | --- | --- | ---: | --- | --- | --- | --- |",
            ])
            for ru in wave.units:
                rbadge = map_idx.reinf_coord_to_badge.get((ru.x, ru.y), "R?")
                rname = fmt_char_name(g, ru.char_index, locale)
                it_str = ", ".join(fmt_item(g, it, locale) for it in ru.items) or "—"
                drop_str = u["tbl_yes"] if ru.item_drop else "—"
                lines.append(
                    f"| **`{rbadge}`** | {esc_md(rname)} | {esc_md(fmt_class(g, ru.class_index, locale))} | {ru.level} | `({ru.x}, {ru.y})` | {esc_md(it_str)} | {drop_str} | {fmt_ai(ru.ai, locale)} |"
                )
            lines.append("")

    lines.extend(["", "---", nav_bar, "", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"


def render_characters_recruitment(g: data_loader.GradoGameData, locale: str) -> str:
    u = i18n.UI[locale]
    orig_heading = {
        "zh-Hans": "新增 8 名古拉德原创角色全头像动画（96×80 · 眨眼与说话）",
        "en": "8 New Original Grado Characters — Animated Full Portraits (96×80 · Eye & Mouth)",
        "ja": "グラド新キャラ8名 フル顔グラフィックアニメ（96×80・まばたき＆口パク）",
    }[locale]
    orig_intro = {
        "zh-Hans": "以下为《古拉德复兴录》新增的 8 名原创可操控角色 96×80 全身对话框头像动态预览（按 GBA 实机眨眼与 3 帧口型动画合成）：",
        "en": "Animated 96×80 dialogue full portraits for all 8 newly added original Grado playable characters (rendered with GBA eye-blink and 3-frame talking mouth frames):",
        "ja": "『グラド復興記』で新規追加されたオリジナル操作可能キャラ8名の 96×80 フル顔グラフィック（GBA実機仕様のまばたき＋3フレーム口パクアニメ）です。",
    }[locale]
    lines = [
        f"# {u['page_recruit']}",
        "",
        f"{lang_switcher(locale, 'Characters-Recruitment')} · [{u['back_to_portal']}]({page_name(locale)})",
        "",
        f"## {orig_heading}",
        "",
        orig_intro,
        "",
    ]
    originals = [pc for pc in g.playable if pc.role == "original"]
    # Render a clean 4-column x 2-row animated gallery table
    for start in range(0, len(originals), 4):
        chunk = originals[start : start + 4]
        hdr = "| " + " | ".join(
            f"**[{esc_md(pc.names[locale])}]({page_name(locale, 'Characters-Stats')})**" for pc in chunk
        ) + " |"
        sep = "| " + " | ".join(":---:" for _ in chunk) + " |"
        imgs = "| " + " | ".join(
            f"![{esc_md(pc.names[locale])}](images/portraits/{pc.slug.lower()}_full.gif)"
            for pc in chunk
        ) + " |"
        meta_row = "| " + " | ".join(
            f"[{g.chapters_by_key[pc.join_chapter].key}]({page_name(locale, g.chapters_by_key[pc.join_chapter].slug)}) · {esc_md(fmt_class(g, pc.join_class, locale))} Lv.{pc.join_level}"
            for pc in chunk
        ) + " |"
        lines.extend([hdr, sep, imgs, meta_row, ""])

    all_heading = {
        "zh-Hans": "全 26 名可操控角色加入与定位一览",
        "en": "All 26 Playable Characters — Recruitment & Profiles",
        "ja": "全26名 味方加入条件・プロフィール一覧",
    }[locale]
    lines.extend([
        f"## {all_heading}",
        "",
        f"| {u['tbl_char']} | {u['tbl_portrait']} | {u['tbl_group']} | {u['tbl_join_ch']} | {u['tbl_class']} | {u['tbl_lv']} | {u['tbl_join_how']} | {u['tbl_defeat_rule']} | {u['tbl_desc']} |",
        "| --- | :---: | --- | --- | --- | ---: | --- | --- | --- |",
    ])
    for pc in g.playable:
        ch = g.chapters_by_key[pc.join_chapter]
        ch_link = f"[{ch.key}]({page_name(locale, ch.slug)})"
        role_str = u[f"role_{pc.role}"]
        defeat_str = u[f"defeat_{pc.defeat_rule}"]
        portrait_md = f"![{esc_md(pc.names[locale])}](images/portraits/{pc.slug.lower()}.png)"
        lines.append(
            f"| **{esc_md(pc.names[locale])}** | {portrait_md} | {role_str} | {ch_link} | {esc_md(fmt_class(g, pc.join_class, locale))} | {pc.join_level} | {i18n.RECRUIT_HOW[pc.slug][locale]} | {defeat_str} | {esc_md(pc.descs[locale])} |"
        )
    lines.extend(["", "---", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"


def render_characters_stats(g: data_loader.GradoGameData, locale: str) -> str:
    u = i18n.UI[locale]
    lines = [
        f"# {u['page_stats']}",
        "",
        f"{lang_switcher(locale, 'Characters-Stats')} · [{u['back_to_portal']}]({page_name(locale)})",
        "",
        f"| {u['tbl_char']} | {u['tbl_class']} | {u['tbl_lv']} | {u['tbl_hp']} | {u['tbl_pow']} | {u['tbl_skl']} | {u['tbl_spd']} | {u['tbl_lck']} | {u['tbl_def']} | {u['tbl_res']} | {u['tbl_con']} | {u['tbl_mov']} | {u['tbl_affin']} | {u['tbl_ranks']} | {u['tbl_items']} |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |",
    ]
    for pc in g.playable:
        s = pc.base_stats
        aff = i18n.AFFINITY_NAMES.get(pc.affinity, {}).get(locale, pc.affinity)
        ranks_s = fmt_ranks(pc.weapon_ranks, locale)
        items_s = ", ".join(fmt_item(g, it, locale) for it in pc.join_items) or "—"
        lines.append(
            f"| **{esc_md(pc.names[locale])}** | {esc_md(fmt_class(g, pc.join_class, locale))} | {pc.join_level} | "
            f"{s['hp']} | {s['pow']} | {s['skl']} | {s['spd']} | {s['lck']} | {s['def']} | {s['res']} | {s['con']} | {s['mov']} | "
            f"{aff} | {esc_md(ranks_s)} | {esc_md(items_s)} |"
        )
    lines.extend(["", "---", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"


def fmt_expected_stats(stats: dict[str, float], cls: dict, default_cap: int = 20) -> str:
    cells = []
    for stat in ("hp", "pow", "skl", "spd", "lck", "def", "res"):
        cap = 30 if stat == "lck" else int(cls.get("max", {}).get(stat, default_cap))
        value = f"{stats[stat]:.1f}"
        if stats[stat] >= cap:
            value = rf"$\color{{green}}{{{value}}}$"
        cells.append(value)
    return " | ".join(cells)


def render_characters_growths(g: data_loader.GradoGameData, locale: str) -> str:
    u = i18n.UI[locale]
    sec1 = {"zh-Hans": "1. 全 26 名角色成长率一览（%）", "en": "1. Character Growth Rates (%)", "ja": "1. 全26キャラ成長率一覧（%）"}[locale]
    sec2 = {"zh-Hans": "2. 满级成长期待值（20级 / 20→20转职后，按职业上限截断）", "en": "2. Expected Average Stats (Lv.20 / Promoted Lv.20/20, Capped)", "ja": "2. Lv20・CC後Lv20/20 期待値一覧（上限補正済）"}[locale]
    lines = [
        f"# {u['page_growths']}",
        "",
        f"{lang_switcher(locale, 'Characters-Growths')} · [{u['back_to_portal']}]({page_name(locale)})",
        "",
        f"## {sec1}",
        "",
        f"| {u['tbl_char']} | {u['tbl_class']} | {u['tbl_hp']} | {u['tbl_pow']} | {u['tbl_skl']} | {u['tbl_spd']} | {u['tbl_lck']} | {u['tbl_def']} | {u['tbl_res']} | {u['tbl_total']} |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for pc in g.playable:
        gr = pc.growths
        tot = sum(gr.values())
        lines.append(
            f"| **{esc_md(pc.names[locale])}** | {esc_md(fmt_class(g, pc.join_class, locale))} | "
            f"{gr['hp']}% | {gr['pow']}% | {gr['skl']}% | {gr['spd']}% | {gr['lck']}% | {gr['def']}% | {gr['res']}% | **{tot}%** |"
        )

    lines.extend([
        "",
        f"## {sec2}",
        "",
        {"zh-Hans": "绿色数值表示已达到最终职业的能力上限（幸运上限为30）。",
         "en": "Green values have reached the final class's stat cap (Luck caps at 30).",
         "ja": "緑色の数値は最終クラスの能力上限に達しています（幸運の上限は30）。"}[locale],
        "",
        f"| {u['tbl_char']} | {u['tbl_class']} | {u['tbl_hp']} | {u['tbl_pow']} | {u['tbl_skl']} | {u['tbl_spd']} | {u['tbl_lck']} | {u['tbl_def']} | {u['tbl_res']} |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for pc in g.playable:
        cls_obj = g.classes_by_id[pc.join_class]
        is_promoted = "CA_PROMOTED" in cls_obj.get("attributes", [])
        if is_promoted or pc.join_class == "CLASS_DANCER":
            lv_ups = max(0, 20 - pc.join_level)
            exp = compute_expected_stats(g, pc, None, lv_ups, 0)
            lbl = f"{fmt_class(g, pc.join_class, locale)} (Lv.20)"
            lines.append(
                f"| **{esc_md(pc.names[locale])}** | {esc_md(lbl)} | "
                f"{fmt_expected_stats(exp, cls_obj)} |"
            )
        elif pc.join_class == "CLASS_RECRUIT":
            # Amelia: derive all 2-step Trainee -> Tier 1 -> Tier 2 routes dynamically from gPromoJidLut
            # (Cavalier -> Paladin / Great Knight, Knight -> General / Great Knight)
            for mid in g.promo_branches.get("CLASS_RECRUIT", ()):
                mid_exp = compute_expected_stats(g, pc, mid, 9, 19)
                for fin in g.promo_branches.get(mid, ()):
                    fin_cls = g.classes_by_id[fin]
                    pg = fin_cls.get("promotionGain", {})
                    fcaps = fin_cls.get("max", {})
                    fexp = {}
                    for s in ("hp", "pow", "skl", "spd", "lck", "def", "res"):
                        cap = 30 if s == "lck" else int(fcaps.get(s, 30))
                        g_add = float(pg.get(s, 0)) if s != "lck" else 0.0
                        fexp[s] = min(float(cap), min(float(cap), mid_exp[s] + g_add) + 19 * (pc.growths[s] / 100.0))
                    lbl = f"{fmt_class(g, mid, locale)} → {fmt_class(g, fin, locale)} (10/20/20)"
                    lines.append(
                        f"| **{esc_md(pc.names[locale])}** | {esc_md(lbl)} | "
                        f"{fmt_expected_stats(fexp, fin_cls, 30)} |"
                    )
        else:
            lv_pre = max(0, 20 - pc.join_level)
            branches = g.promo_branches.get(pc.join_class, [])
            if not branches:
                exp = compute_expected_stats(g, pc, None, lv_pre, 0)
                lines.append(
                    f"| **{esc_md(pc.names[locale])}** | {esc_md(fmt_class(g, pc.join_class, locale))} (Lv.20) | "
                    f"{fmt_expected_stats(exp, cls_obj)} |"
                )
            else:
                for tgt in branches:
                    exp = compute_expected_stats(g, pc, tgt, lv_pre, 19)
                    t_label = fmt_class(g, tgt, locale)
                    if tgt == "CLASS_PUPIL_T2":
                        t_label += {"zh-Hans": " (超见习)", "en": " (Super)", "ja": " (上位)"}[locale]
                    lbl = f"{t_label} (20/20)"
                    lines.append(
                        f"| **{esc_md(pc.names[locale])}** | {esc_md(lbl)} | "
                        f"{fmt_expected_stats(exp, g.classes_by_id[tgt], 30)} |"
                    )
    lines.extend(["", "---", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"


def render_classes(g: data_loader.GradoGameData, locale: str) -> str:
    u = i18n.UI[locale]
    # Collect all relevant playable + promoted + boss/monster classes (skip civilians/dummies/duplicates)
    featured_classes: list[str] = [
        # Trainee & Tier 1 playable
        "CLASS_RECRUIT", "CLASS_PUPIL_T1",
        "CLASS_CAVALIER", "CLASS_CAVALIER_F",
        "CLASS_ARMOR_KNIGHT", "CLASS_ARMOR_KNIGHT_F",
        "CLASS_FIGHTER", "CLASS_MERCENARY", "CLASS_MYRMIDON_F",
        "CLASS_ARCHER", "CLASS_ARCHER_F", "CLASS_THIEF",
        "CLASS_PEGASUS_KNIGHT", "CLASS_WYVERN_RIDER",
        "CLASS_MAGE", "CLASS_MAGE_F", "CLASS_MONK", "CLASS_CLERIC", "CLASS_SHAMAN", "CLASS_TROUBADOUR",
        "CLASS_DANCER",
        # Tier 2 promoted playable
        "CLASS_PALADIN", "CLASS_PALADIN_F",
        "CLASS_GREAT_KNIGHT", "CLASS_GREAT_KNIGHT_F",
        "CLASS_GENERAL", "CLASS_GENERAL_F",
        "CLASS_HERO", "CLASS_SWORDMASTER_F", "CLASS_WARRIOR", "CLASS_BERSERKER",
        "CLASS_SNIPER", "CLASS_SNIPER_F", "CLASS_RANGER", "CLASS_RANGER_F",
        "CLASS_ASSASSIN", "CLASS_ASSASSIN_F", "CLASS_ROGUE",
        "CLASS_FALCON_KNIGHT", "CLASS_WYVERN_LORD", "CLASS_WYVERN_KNIGHT", "CLASS_WYVERN_KNIGHT_F",
        "CLASS_SAGE", "CLASS_SAGE_F", "CLASS_MAGE_KNIGHT", "CLASS_MAGE_KNIGHT_F",
        "CLASS_BISHOP", "CLASS_BISHOP_F", "CLASS_VALKYRIE",
        "CLASS_DRUID", "CLASS_SUMMONER", "CLASS_NECROMANCER",
        # Major enemy & monster classes
        "CLASS_BRIGAND", "CLASS_REVENANT", "CLASS_BONEWALKER", "CLASS_WIGHT",
        "CLASS_MOGALL", "CLASS_GARGOYLE", "CLASS_GORGON", "CLASS_CYCLOPS", "CLASS_DRACO_ZOMBIE",
    ]
    sec1 = {"zh-Hans": "1. 职业基本能力、移动力与转职路线", "en": "1. Class Base Stats, Movement & Promotion Tree", "ja": "1. クラス基本能力・移動力・CCルート"}[locale]
    sec2 = {"zh-Hans": "2. 职业能力上限与转职加成表", "en": "2. Class Stat Caps & Promotion Stat Gains", "ja": "2. クラス能力上限・CCボーナス表"}[locale]

    lines = [
        f"# {u['page_classes']}",
        "",
        f"{lang_switcher(locale, 'Classes')} · [{u['back_to_portal']}]({page_name(locale)})",
        "",
        f"## {sec1}",
        "",
        f"| {u['tbl_class']} | {u['tbl_hp']} | {u['tbl_pow']} | {u['tbl_skl']} | {u['tbl_spd']} | {u['tbl_def']} | {u['tbl_res']} | {u['tbl_con']} | {u['tbl_mov']} | {u['tbl_ranks']} | {u['tbl_promo_to']} |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for cid in featured_classes:
        cl = g.classes_by_id.get(cid)
        if not cl:
            continue
        b = cl.get("base", {})
        fem = " (F)" if cid.endswith("_F") else ""
        cname = fmt_class(g, cid, locale) + fem
        ranks_s = fmt_ranks(cl.get("baseRanks", {}), locale)
        promos = g.promo_branches.get(cid, [])
        promo_s = " / ".join(fmt_class(g, p, locale) for p in promos) if promos else "—"
        lines.append(
            f"| **{esc_md(cname)}** | {b.get('hp',0)} | {b.get('pow',0)} | {b.get('skl',0)} | {b.get('spd',0)} | {b.get('def',0)} | {b.get('res',0)} | {b.get('con',0)} | {b.get('mov',0)} | {esc_md(ranks_s)} | {esc_md(promo_s)} |"
        )

    lines.extend([
        "",
        f"## {sec2}",
        "",
        f"| {u['tbl_class']} | {u['tbl_hp']} | {u['tbl_pow']} | {u['tbl_skl']} | {u['tbl_spd']} | {u['tbl_def']} | {u['tbl_res']} | {u['tbl_con']} | {u['tbl_promo_gain']} | {u['tbl_skills']} |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
    ])
    for cid in featured_classes:
        cl = g.classes_by_id.get(cid)
        if not cl:
            continue
        mx = cl.get("max", {})
        pg = cl.get("promotionGain", {})
        fem = " (F)" if cid.endswith("_F") else ""
        cname = fmt_class(g, cid, locale) + fem
        pg_parts = [f"{k.upper()}+{pg[k]}" for k in ("hp", "pow", "skl", "spd", "def", "res") if pg.get(k, 0) > 0]
        pg_s = ", ".join(pg_parts) if pg_parts else "—"
        sk_s = CLASS_SKILL_NOTES.get(cid, {}).get(locale, "—")
        lines.append(
            f"| **{esc_md(cname)}** | {mx.get('hp',60)} | {mx.get('pow',20)} | {mx.get('skl',20)} | {mx.get('spd',20)} | {mx.get('def',20)} | {mx.get('res',20)} | {mx.get('con',20)} | {esc_md(pg_s)} | {esc_md(sk_s)} |"
        )
    lines.extend(["", "---", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"


def render_items(g: data_loader.GradoGameData, locale: str) -> str:
    u = i18n.UI[locale]
    cat_order = [
        ("ITYPE_SWORD",   {"zh-Hans": "剑（Swords）",         "en": "Swords",          "ja": "剣（Swords）"}),
        ("ITYPE_LANCE",   {"zh-Hans": "枪（Lances）",         "en": "Lances",          "ja": "槍（Lances）"}),
        ("ITYPE_AXE",     {"zh-Hans": "斧（Axes）",           "en": "Axes",            "ja": "斧（Axes）"}),
        ("ITYPE_BOW",     {"zh-Hans": "弓（Bows）",           "en": "Bows",            "ja": "弓（Bows）"}),
        ("ITYPE_ANIMA",   {"zh-Hans": "理魔法（Anima）",      "en": "Anima Magic",     "ja": "理魔法（Anima）"}),
        ("ITYPE_LIGHT",   {"zh-Hans": "光魔法（Light）",      "en": "Light Magic",     "ja": "光魔法（Light）"}),
        ("ITYPE_DARK",    {"zh-Hans": "暗魔法（Dark）",       "en": "Dark Magic",      "ja": "闇魔法（Dark）"}),
        ("ITYPE_STAFF",   {"zh-Hans": "杖（Staves）",         "en": "Staves",          "ja": "杖（Staves）"}),
        ("ITYPE_ITEM",    {"zh-Hans": "消耗品、能力药与转职道具", "en": "Consumables, Boosters & Promotion Items", "ja": "消耗品・ドーピング・CCアイテム"}),
        ("ITYPE_MONSTER", {"zh-Hans": "魔物武器（Monster）",  "en": "Monster Weapons", "ja": "魔物武器（Monster）"}),
    ]
    lines = [
        f"# {u['page_items']}",
        "",
        f"{lang_switcher(locale, 'Items')} · [{u['back_to_portal']}]({page_name(locale)})",
        "",
    ]
    for itype, heading_map in cat_order:
        cat_items = [
            it for it in g.items
            if it.get("weaponType") == itype
            and it.get("item") != "ITEM_NONE"
            and int(it.get("nameTextId", 0)) > 0
            and "DUMMY" not in it.get("item", "")
            and not it.get("item", "").endswith("_GOLD")
            and "BALLISTA" not in it.get("item", "")
        ]
        # Filter out blank/dummy localized entries
        valid_items = []
        for it in cat_items:
            nm = g.resolver.text_by_id(int(it["nameTextId"]), locale)
            if not nm or nm in ("--", "-", "Dummy", "ダミー", "空白"):
                continue
            valid_items.append((nm, it))
        if not valid_items:
            continue
        lines.extend([
            f"## {heading_map[locale]}",
            "",
            f"| {u['tbl_item']} | {u['tbl_rank']} | {u['tbl_range']} | {u['tbl_wt']} | {u['tbl_mt']} | {u['tbl_hit']} | {u['tbl_crit']} | {u['tbl_uses']} | {u['tbl_price']} | {u['tbl_notes']} |",
            "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
        ])
        for nm, it in valid_items:
            rank_l = WPN_RANK_LETTER.get(it.get("requiredWexp", "WPN_EXP_0"), "—")
            if rank_l == "-" and "IA_LOCK_1" in it.get("attributes", []):
                rank_l = "★"
            rng_d = it.get("range", {})
            rmin, rmax = int(rng_d.get("min", 0)), int(rng_d.get("max", 0))
            if rmin == 15 and rmax == 15:
                rng_s = {"zh-Hans": "全图", "en": "All", "ja": "全体"}[locale]
            elif rmin > 0 and rmax == 0:
                rng_s = {
                    "zh-Hans": f"{rmin}–max(5, 魔÷2)",
                    "en": f"{rmin}–max(5, Mag/2)",
                    "ja": f"{rmin}–max(5, 魔力÷2)",
                }[locale]
            elif rmin == 0 and rmax == 0:
                rng_s = "—"
            elif rmin == rmax:
                rng_s = f"{rmin}"
            else:
                rng_s = f"{rmin}–{rmax}"
            wt = int(it.get("weight", 0))
            mt = int(it.get("might", 0))
            hit = int(it.get("hit", 0))
            crit = int(it.get("crit", 0))
            uses = int(it.get("maxUses", 0))
            pr = item_price(it)
            pr_s = f"{pr:,}{u['gold_unit']}" if pr > 0 else "—"
            notes: list[str] = []
            eff = it.get("effectiveness")
            if eff and eff in i18n.EFFECTIVENESS_NAMES:
                notes.append(i18n.EFFECTIVENESS_NAMES[eff][locale])
            sb_sym = it.get("statBonuses")
            if sb_sym and sb_sym in g.item_bonuses:
                bstr = fmt_item_bonuses(g.item_bonuses[sb_sym], locale)
                if bstr:
                    notes.append(bstr)
            desc_tid = int(it.get("descTextId", 0))
            if desc_tid > 0:
                dtxt = g.resolver.text_by_id(desc_tid, locale)
                if dtxt and dtxt not in ("--", "-", "Dummy"):
                    notes.append(dtxt)
            lines.append(
                f"| **{esc_md(nm)}** | {rank_l} | {rng_s} | {wt} | {mt} | {hit} | {crit} | {uses or '∞'} | {pr_s} | {esc_md(' · '.join(notes) or '—')} |"
            )
        lines.append("")
    lines.extend(["---", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"


def render_shops_chests(g: data_loader.GradoGameData, locale: str) -> str:
    u = i18n.UI[locale]
    sec1 = {"zh-Hans": "1. 全 8 座武器店与道具店一览", "en": "1. All 8 Armories & Vendors", "ja": "1. 全8店舗 武器屋・道具屋一覧"}[locale]
    sec2 = {"zh-Hans": "2. 全 22 章宝箱、村庄、民家与资金报酬总表", "en": "2. All Chests, Villages, Houses & Gold Rewards (Ch.00–Ch.Final)", "ja": "2. 全22章 宝箱・村・民家・資金報酬一覧"}[locale]
    lines = [
        f"# {u['page_shops']}",
        "",
        f"{lang_switcher(locale, 'Shops-Chests')} · [{u['back_to_portal']}]({page_name(locale)})",
        "",
        f"## {sec1}",
        "",
    ]
    for ch in g.chapters:
        for sh in ch.shops:
            shop_label = u[f"shop_{sh.kind}"]
            lines.append(f"### [{ch.key}: {esc_md(ch.titles[locale])}]({page_name(locale, ch.slug)}) — {shop_label} `({sh.x}, {sh.y})`")
            lines.append("")
            lines.append(f"| {u['tbl_item']} | {u['tbl_rank']} | {u['tbl_uses']} | {u['tbl_price']} |")
            lines.append("| --- | --- | ---: | ---: |")
            for it_id in sh.items:
                it = g.items_by_id.get(it_id, {})
                rank_l = WPN_RANK_LETTER.get(it.get("requiredWexp", "WPN_EXP_0"), "—")
                uses = int(it.get("maxUses", 0))
                pr = item_price(it)
                lines.append(f"| {esc_md(fmt_item(g, it_id, locale))} | {rank_l} | {uses} | {pr:,}{u['gold_unit']} |")
            lines.append("")

    lines.extend([
        f"## {sec2}",
        "",
        f"| {u['tbl_chapter']} | {u['tbl_coord']} | {u['tbl_type']} | {u['tbl_reward']} | {u['tbl_cond']} |",
        "| --- | --- | --- | --- | --- |",
    ])
    for ch in g.chapters:
        guide = chapters_i18n.CHAPTER_GUIDES[ch.key]
        for rw in guide["rewards"]:
            lines.append(
                f"| [{ch.key}]({page_name(locale, ch.slug)}) | `{fmt_coord(rw['coord'], locale)}` | {esc_md(rw['kind'][locale])} | {rw['reward'][locale]} | {rw['cond'][locale]} |"
            )
    lines.extend(["", "---", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"


def render_supports(g: data_loader.GradoGameData, locale: str) -> str:
    u = i18n.UI[locale]
    sec1 = {"zh-Hans": "1. 支援属性加成表（每级 C/B/A 叠加，双方属性取和再向下取整）", "en": "1. Affinity Support Bonuses (Per Rank; Summed & Floored Across Both Partners)", "ja": "1. 属性別支援補正表（両者の合計を段階ごとに加算・小数点切捨て）"}[locale]
    sec2 = {"zh-Hans": "2. 全 44 组支援关系总表（132 段 C/B/A 对话，全配对均有双人结局）", "en": "2. Complete 44 Adopted Support Pairs (132 C–B–A Conversations)", "ja": "2. 全44組 支援関係一覧（全132会話・全組ペアEDあり）"}[locale]
    sec3 = {"zh-Hans": "3. 按角色查询支援对象（全 26 人）", "en": "3. Support Partners by Character (All 26 Units)", "ja": "3. キャラクター別 支援相手一覧（全26名）"}[locale]
    sec4 = {"zh-Hans": "4. 支援对话精选导览（点击展开查看游戏内实际对话节选）", "en": "4. Support Conversations Preview (Expand for In-Game Excerpts)", "ja": "4. 支援会話プレビュー（折りたたみ展開でゲーム内会話抜粋を表示）"}[locale]

    sup_hdr = {
        "zh-Hans": f"| {u['tbl_affin']} | 攻击 | 防御 | 命中 | 回避 | 必杀 | 必避 |",
        "en":      f"| {u['tbl_affin']} | Atk | Def | Hit | Avo | Crit | Dodge |",
        "ja":      f"| {u['tbl_affin']} | 攻撃 | 防御 | 命中 | 回避 | 必殺 | 必避 |",
    }[locale]
    lines = [
        f"# {u['page_supports']}",
        "",
        f"{lang_switcher(locale, 'Supports')} · [{u['back_to_portal']}]({page_name(locale)})",
        "",
        f"## {sec1}",
        "",
        sup_hdr,
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for ab in g.affinity_bonuses:
        aname = i18n.AFFINITY_NAMES.get(ab["affinity"], {}).get(locale, ab["affinity"])
        lines.append(
            f"| **{aname}** | +{ab['bonusAttack']/2:.1f} | +{ab['bonusDefense']/2:.1f} | +{ab['bonusHit']/2:.1f} | +{ab['bonusAvoid']/2:.1f} | +{ab['bonusCrit']/2:.1f} | +{ab['bonusDodge']/2:.1f} |"
        )

    lines.extend([
        "",
        f"## {sec2}",
        "",
        f"| ID | {u['tbl_char']} A | {u['tbl_char']} B | {u['tbl_base_pts']} | {u['tbl_growth_pts']} | {u['tbl_turns_cba']} | {u['tbl_relation']} | {u['tbl_theme']} | {u['tbl_paired_end']} |",
        "| --- | --- | --- | ---: | ---: | --- | --- | --- | --- |",
    ])
    for pair in g.support_policy["pairs"]:
        sup_id = pair["support_id"]
        pc_a = g.playable_by_slug[pair["slug_a"]]
        pc_b = g.playable_by_slug[pair["slug_b"]]
        # Look up exact base & growth from supports.json
        base_pts, grow_pts = 15, 8
        for pslug, bp, gp in pc_a.supports:
            if pslug == pc_b.slug:
                base_pts, grow_pts = bp, gp
                break
        # FE8 caps support growth at each rank threshold (80 / 160 / 240); conversing bumps
        # points to 81 (after C) and 161 (after B) per src/bmreliance.c:88-109, so excess
        # points never carry over across ranks.
        t_c = math.ceil(max(0, 80 - base_pts) / grow_pts)
        t_b = t_c + math.ceil((160 - 81) / grow_pts)
        t_a = t_b + math.ceil((240 - 161) / grow_pts)
        rel = i18n.RELATION_NAMES.get(pair["relation"], {}).get(locale, pair["relation"])
        theme = g.support_themes.get(sup_id, {}).get(locale, "")
        pe = u["tbl_yes"] if pair.get("has_paired_ending") else u["tbl_no"]
        lines.append(
            f"| `{sup_id}` | **{esc_md(pc_a.names[locale])}** | **{esc_md(pc_b.names[locale])}** | {base_pts} | +{grow_pts} | {t_c} / {t_b} / {t_a} | {esc_md(rel)} | {esc_md(theme)} | {pe} |"
        )

    lines.extend([
        "",
        f"## {sec3}",
        "",
        f"| {u['tbl_char']} | {u['tbl_affin']} | {u['tbl_partner']} |",
        "| --- | --- | --- |",
    ])
    for pc in g.playable:
        aff = i18n.AFFINITY_NAMES.get(pc.affinity, {}).get(locale, pc.affinity)
        plist = ", ".join(f"{g.playable_by_slug[ps].names[locale]} ({bp}/+{gp})" for ps, bp, gp in pc.supports)
        lines.append(f"| **{esc_md(pc.names[locale])}** | {aff} | {esc_md(plist)} |")

    # Collapsible C/B/A previews pulled verbatim from catalog.{locale}.json
    lines.extend(["", f"## {sec4}", ""])
    for pair in g.support_policy["pairs"]:
        sup_id = pair["support_id"]
        pc_a = g.playable_by_slug[pair["slug_a"]]
        pc_b = g.playable_by_slug[pair["slug_b"]]
        theme = g.support_themes.get(sup_id, {}).get(locale, "")
        lines.append(f"<details><summary><strong>{sup_id}</strong>: {esc_md(pc_a.names[locale])} × {esc_md(pc_b.names[locale])} — {esc_md(theme)}</summary>")
        lines.append("")
        for rank in ("C", "B", "A"):
            seg_id = f"{sup_id}-{rank}"
            if seg_id in g.resolver.grado_catalogs[locale]:
                dlns = data_loader.clean_fe8_dialogue_lines(g.resolver.raw_segment(seg_id, locale), locale)
                excerpt = " / ".join(dlns[:3])
                if len(dlns) > 3:
                    excerpt += " ..."
                lines.append(f"- **{rank}**: {excerpt}")
        lines.append("")
        lines.append("</details>")

    lines.extend(["", "---", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"


def render_mechanics(g: data_loader.GradoGameData, locale: str) -> str:
    u = i18n.UI[locale]
    sec_wt = {"zh-Hans": "4. 武器相克与魔法三角（`weapontriangle.json`）", "en": "4. Weapon Triangle & Trinity of Magic (`weapontriangle.json`)", "ja": "4. 武器・魔法三すくみ補正（`weapontriangle.json`）"}[locale]
    sec_tr = {"zh-Hans": "5. 地形防御、回避与魔防加成（`terrainstats.json`）", "en": "5. Terrain Defense, Avoid & Resistance Bonuses (`terrainstats.json`)", "ja": "5. 地形効果一覧（`terrainstats.json`）"}[locale]
    wt_hdr = {
        "zh-Hans": "| 攻击方 | 防御方 | 命中修正 | 威力修正 |",
        "en":      "| Attacker | Defender | Hit | Atk |",
        "ja":      "| 攻撃側 | 防御側 | 命中補正 | 威力補正 |",
    }[locale]
    tr_hdr = {
        "zh-Hans": "| 地形 | 回避 | 防御 | 魔防 |",
        "en":      "| Terrain | Avoid | Def | Res |",
        "ja":      "| 地形 | 回避 | 防御 | 魔防 |",
    }[locale]
    lines = [
        f"# {u['page_mechanics']}",
        "",
        f"{lang_switcher(locale, 'Mechanics')} · [{u['back_to_portal']}]({page_name(locale)})",
        "",
        i18n.MECHANICS_SECTIONS[locale].strip(),
        "",
        f"## {sec_wt}",
        "",
        wt_hdr,
        "| --- | --- | ---: | ---: |",
    ]
    for rule in g.weapon_triangle:
        an = i18n.WPN_TYPE_NAMES.get(rule["attacker"], {}).get(locale, rule["attacker"])
        dn = i18n.WPN_TYPE_NAMES.get(rule["defender"], {}).get(locale, rule["defender"])
        hb = int(rule["hitBonus"])
        ab = int(rule["atkBonus"])
        lines.append(f"| **{an}** | {dn} | {hb:+d}% | {ab:+d} |")

    lines.extend([
        "",
        f"## {sec_tr}",
        "",
        tr_hdr,
        "| --- | ---: | ---: | ---: |",
    ])
    avo_t = g.terrain_stats.get("terrainAvoid", {})
    def_t = g.terrain_stats.get("terrainDefense", {})
    res_t = g.terrain_stats.get("terrainResistance", {})
    for tkey, tnames in i18n.TERRAIN_NAMES.items():
        if tkey in avo_t:
            lines.append(f"| **{tnames[locale]}** | +{avo_t.get(tkey, 0)}% | +{def_t.get(tkey, 0)} | +{res_t.get(tkey, 0)} |")

    lines.extend(["", "---", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"


def _chfinal_consequence_coords(g: data_loader.GradoGameData) -> dict[str, str]:
    ch_final = g.chapters_by_key["CHFINAL"]
    waves_by_name = {w.array_name: w.units for w in ch_final.reinforcement_waves}

    def _first_coord(arr_name: str) -> str:
        units = waves_by_name.get(arr_name)
        if not units:
            raise ValueError(f"CHFINAL missing reinforcement wave {arr_name}")
        return f"({units[0].x}, {units[0].y})"

    med_npcs = [u for u in ch_final.npc_units if u.char_index == "GRADO_CHAR_CHFINAL_MED_NPC"]
    if not med_npcs:
        raise ValueError("CHFINAL missing GRADO_CHAR_CHFINAL_MED_NPC")
    return {
        "witness_coord": _first_coord("sGradoChFinalWitnessWave"),
        "abandon_coord": _first_coord("sGradoChFinalAbandonWave"),
        "data_coord": _first_coord("sGradoChFinalDataNode"),
        "martyr_coord": _first_coord("sGradoChFinalMartyrWave"),
        "med_npc_coord": f"({med_npcs[0].x}, {med_npcs[0].y})",
    }


def render_choices_endings(g: data_loader.GradoGameData, locale: str) -> str:
    u = i18n.UI[locale]
    sec_choices = {"zh-Hans": "1. 全 10 项重大政治与战略抉择总表", "en": "1. All 10 Major Strategic & Political Choices", "ja": "1. 全10種の重大政策・戦略選択一覧"}[locale]
    sec_nat = {"zh-Hans": "2. 4 大平行国家结局导览（`SCN-ENDING-*`）", "en": "2. The 4 Parallel National Endings (`SCN-ENDING-*`)", "ja": "2. 4大国家エンディング概要（`SCN-ENDING-*`）"}[locale]
    sec_var = {"zh-Hans": "3. 条件触发双人结局与个人结局差分索引", "en": "3. State-Dependent Paired & Solo Ending Variants", "ja": "3. 条件分岐ペアED・個人ED差分リスト"}[locale]
    chfinal_coords = _chfinal_consequence_coords(g)

    lines = [
        f"# {u['page_choices']}",
        "",
        f"{lang_switcher(locale, 'Choices-Endings')} · [{u['back_to_portal']}]({page_name(locale)})",
        "",
        i18n.ENDINGS_GUIDE_EXTRA[locale].format(**chfinal_coords).strip(),
        "",
        f"## {sec_choices}",
        "",
    ]
    for ch_c in i18n.CHOICES_MATRIX:
        ch = g.chapters_by_key[ch_c["chapter"]]
        lines.append(f"### [{ch.key}]({page_name(locale, ch.slug)}) — {ch_c['title'][locale]} (`{ch_c['state']}`)")
        lines.append("")
        lines.append(f"| {u['tbl_option']} | {u['tbl_notes']} |")
        lines.append("| --- | --- |")
        for seg_id, note_map in ch_c["options"]:
            opt_lbl = g.resolver.text_segment(seg_id, locale)
            lines.append(f"| **{esc_md(opt_lbl)}** | {note_map[locale]} |")
        lines.append("")

    # 4 National Endings previews from actual trilingual catalog
    lines.extend([f"## {sec_nat}", ""])
    nat_defs = [
        ("CENTRAL",   "CHOICE-CH18-DIR-CENTRAL-LABEL",   "SCN-ENDING-CENTRAL-OPEN"),
        ("AUTONOMY",  "CHOICE-CH18-DIR-AUTONOMY-LABEL",  "SCN-ENDING-AUTONOMY-OPEN"),
        ("FOREIGN",   "CHOICE-CH18-DIR-FOREIGN-LABEL",   "SCN-ENDING-FOREIGN-OPEN"),
        ("RECKONING", "CHOICE-CH18-DIR-RECKONING-LABEL", "SCN-ENDING-RECKONING-OPEN"),
    ]
    for dir_key, lbl_seg, open_seg in nat_defs:
        lbl = g.resolver.text_segment(lbl_seg, locale)
        lines.append(f"### {lbl} (`STATE-DIRECTION = {dir_key}`)")
        lines.append("")
        if open_seg in g.resolver.grado_catalogs[locale]:
            dlns = data_loader.clean_fe8_dialogue_lines(g.resolver.raw_segment(open_seg, locale), locale)
            lines.append(f"> {' '.join(dlns[:3])}")
            lines.append("")

    # Paired & Solo ending state variants
    lines.extend([
        f"## {sec_var}",
        "",
        f"| {u['tbl_type']} | ID / {u['tbl_char']} | {u['tbl_cond']} |",
        "| --- | --- | --- |",
    ])
    pair_by_id = {p["support_id"]: p for p in g.support_policy["pairs"]}
    for sup_id, suf, cond_map in g.paired_ending_variants:
        p = pair_by_id[sup_id]
        na = g.playable_by_slug[p["slug_a"]].names[locale]
        nb = g.playable_by_slug[p["slug_b"]].names[locale]
        lines.append(f"| {u['tbl_paired_end']} | `{sup_id}-{suf}` ({esc_md(na)} × {esc_md(nb)}) | {cond_map[locale]} |")
    for slug, suf, cond_map in g.solo_ending_variants:
        nm = g.playable_by_slug[slug].names[locale]
        lines.append(f"| {u['tbl_char']} | `{slug}-{suf}` ({esc_md(nm)}) | {cond_map[locale]} |")

    lines.extend(["", "---", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"


def render_bosses(g: data_loader.GradoGameData, locale: str) -> str:
    u = i18n.UI[locale]
    note = {
        "zh-Hans": "下表为**普通模式（Normal）**基准能力；简单模式按各章下调 2～3 级并同步削减固定 Boss 能力，困难模式按各章上调 2～3 级。标有 `可说得` 的指挥官（卡恩、奥兰）可通过对话令其停战；摄政罗德里希在第 18 章可由阿米莉娅或杜塞尔对话非致命捕缚。",
        "en": "Stats shown are **Normal Mode** baselines. Easy applies `-2` to `-3` level/stat reductions; Hard applies `+2` to `+3` bonus levels. Commanders **Kahn** (Ch.3) and **Oran** (Ch.7) can be persuaded to stand down; **Roderich** (Ch.18) can be captured non-lethally via Talk.",
        "ja": "表の能力は**ノーマルモード基準**です（イージーは-2〜-3補正、ハードは+2〜+3補正）。**カーン**（第3章）と**オラン**（第7章）は会話説得で戦線離脱でき、第18章の**ローデリヒ**は会話で非殺傷捕縛が可能です。",
    }[locale]
    lines = [
        f"# {u['page_bosses']}",
        "",
        f"{lang_switcher(locale, 'Bosses')} · [{u['back_to_portal']}]({page_name(locale)})",
        "",
        note,
        "",
        f"| {u['tbl_chapter']} | {u['tbl_char']} | {u['tbl_class']} | {u['tbl_lv']} | {u['tbl_hp']} | {u['tbl_pow']} | {u['tbl_skl']} | {u['tbl_spd']} | {u['tbl_lck']} | {u['tbl_def']} | {u['tbl_res']} | {u['tbl_items']} | {u['tbl_desc']} |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    persuadable = {"GRADO_CHAR_NPC_CH03_KAHN", "GRADO_CHAR_NPC_CH07_ORAN"}
    for b in g.bosses:
        tag = ""
        if b.grado_char in persuadable:
            tag = {"zh-Hans": " *(可说得)*", "en": " *(Persuadable)*", "ja": " *(説得可)*"}[locale]
        for app in b.appearances:
            ch = g.chapters_by_key[app.chapter]
            s = app.base_stats
            it_str = ", ".join(fmt_item(g, it, locale) for it in app.items) or "—"
            if app.item_drop:
                it_str += {"zh-Hans": " *(掉落)*", "en": " *(Drop)*", "ja": " *(ドロップ)*"}[locale]
            lines.append(
                f"| [{ch.key}]({page_name(locale, ch.slug)}) | **{esc_md(b.names[locale])}**{tag} | {esc_md(fmt_class(g, app.class_id, locale))} | "
                f"{app.level} | {s['hp']} | {s['pow']} | {s['skl']} | {s['spd']} | {s['lck']} | {s['def']} | {s['res']} | "
                f"{esc_md(it_str)} | {esc_md(b.descs[locale])} |"
            )
    lines.extend(["", "---", f"*{u['footer_note']}*"])
    return "\n".join(lines) + "\n"


def render_differences(g: data_loader.GradoGameData, locale: str) -> str:
    """Render comprehensive Differences from Original Official FE8 page with live-computed roster diffs."""
    u = i18n.UI[locale]
    sec = i18n.DIFFERENCES_SECTIONS[locale]
    sec2_title = {
        "zh-Hans": "2. 回归角色数值、职业与加入等级变动（对比原版 `src/data/characters.json`）",
        "en": "2. Returning Character Stat, Growth, Class & Join-Level Changes (vs. Vanilla FE8)",
        "ja": "2. 再登場キャラクターの能力・成長率・加入クラス変更（原作 FE8 比較）",
    }[locale]
    sec3_title = {
        "zh-Hans": "3. 全 8 名古拉德原创角色一览（取代未回归的原版角色栏位）",
        "en": "3. The 8 Original Grado Allies (Occupying Non-Returning Vanilla FE8 Slots)",
        "ja": "3. グラド新キャラクター8名一覧（原作未登場キャラ枠を置換）",
    }[locale]
    hdr_vanilla = {"zh-Hans": "原版 FE8 默认数据", "en": "Vanilla FE8 Default", "ja": "原作 FE8 基準"}[locale]
    hdr_grado = {"zh-Hans": "本作《古拉德复兴录》数据", "en": "Restoration of Grado", "ja": "『グラド復興記』仕様"}[locale]
    hdr_slot = {"zh-Hans": "替换的原版栏位", "en": "Replaced Vanilla Slot", "ja": "置換元の原作枠"}[locale]

    def _vanilla_stats(vrow: dict[str, Any]) -> dict[str, int]:
        vcl = g.classes_by_id[vrow["defaultClass"]]
        cb, pb = vcl.get("base", {}), vrow.get("base", {})
        st = {s: int(cb.get(s, 0)) + int(pb.get(s, 0)) for s in ("hp", "pow", "skl", "spd", "def", "res", "con")}
        st["lck"] = int(pb.get("lck", 0))
        return st

    lines = [
        f"# {u['page_differences']}",
        "",
        f"{lang_switcher(locale, 'Differences')} · [{u['back_to_portal']}]({page_name(locale)})",
        "",
        sec["intro"],
        "",
        sec["core_table"].strip(),
        "",
        f"## {sec2_title}",
        "",
        f"| {u['tbl_char']} | {hdr_vanilla} | {hdr_grado} |",
        "| --- | --- | --- |",
    ]
    for pc in g.playable:
        if pc.role == "original":
            continue
        vrow = g.vanilla_characters_raw.get(pc.fe8_char)
        if not vrow:
            continue
        vst = _vanilla_stats(vrow)
        gst = pc.base_stats
        vgr = {s: int(vrow.get("growth", {}).get(s, 0)) for s in ("hp", "pow", "skl", "spd", "lck", "def", "res")}
        ggr = pc.growths
        v_recruits = g.vanilla_recruits.get(pc.fe8_char, [])
        if not v_recruits:
            v_recruits = [data_loader.VanillaRecruitEntry(
                route="both", class_id=vrow["defaultClass"], level=int(vrow.get("baseLevel", 1)), autolevel=False
            )]
        g_cls_name = fmt_class(g, pc.join_class, locale)
        g_lv = pc.join_level
        route_names = {
            "zh-Hans": {"eirika": "艾瑞柯篇", "ephraim": "艾弗拉姆篇"},
            "en":      {"eirika": "Eirika",   "ephraim": "Ephraim"},
            "ja":      {"eirika": "エイリーク編", "ephraim": "エフラム編"},
        }[locale]
        unique_pairs = {(vr.class_id, vr.level) for vr in v_recruits}
        if len(unique_pairs) == 1:
            vr0 = v_recruits[0]
            v_cls_lv_str = f"{fmt_class(g, vr0.class_id, locale)} Lv.{vr0.level}"
        else:
            unique_classes = {vr.class_id for vr in v_recruits}
            if len(unique_classes) == 1:
                cls_lbl = fmt_class(g, v_recruits[0].class_id, locale)
                lv_bits = " / ".join(f"Lv.{vr.level} ({route_names[vr.route]})" for vr in v_recruits)
                v_cls_lv_str = f"{cls_lbl} {lv_bits}"
            else:
                v_cls_lv_str = " / ".join(
                    f"{fmt_class(g, vr.class_id, locale)} Lv.{vr.level} ({route_names[vr.route]})"
                    for vr in v_recruits
                )
        v_ranks = fmt_ranks(vrow.get("baseRanks", {}), locale)
        g_ranks = fmt_ranks(pc.weapon_ranks, locale)
        # Include any character whose stats, growths, joining class/level on any vanilla route, ranks, or defeat/lord rule differs
        join_differs = any(vr.class_id != pc.join_class or vr.level != g_lv for vr in v_recruits)
        changed = (
            vst != {k: gst[k] for k in vst}
            or vgr != ggr
            or join_differs
            or v_ranks != g_ranks
            or pc.slug in ("AMELIA", "DUESSEL", "LARACHEL")
        )
        if not changed:
            continue
        v_parts = [v_cls_lv_str]
        g_parts = [f"{g_cls_name} Lv.{g_lv} ({pc.join_chapter})"]
        stat_lbls = {
            "zh-Hans": (("hp", "HP"), ("pow", "力/魔"), ("skl", "技"), ("spd", "速"), ("lck", "运"), ("def", "守"), ("res", "魔防"), ("con", "体格")),
            "en":      (("hp", "HP"), ("pow", "Pow"),   ("skl", "Skl"), ("spd", "Spd"), ("lck", "Lck"), ("def", "Def"), ("res", "Res"), ("con", "Con")),
            "ja":      (("hp", "HP"), ("pow", "力/魔"), ("skl", "技"), ("spd", "速"), ("lck", "運"), ("def", "守"), ("res", "魔防"), ("con", "体格")),
        }[locale]
        grow_lbl = {"zh-Hans": "成长率", "en": "Growth", "ja": "成長率"}[locale]
        stat_deltas_v, stat_deltas_g = [], []
        for sk, slbl in stat_lbls:
            if vst[sk] != gst[sk]:
                stat_deltas_v.append(f"{slbl} {vst[sk]}")
                stat_deltas_g.append(f"{slbl} {gst[sk]}")
        if stat_deltas_v:
            v_parts.append(", ".join(stat_deltas_v))
            g_parts.append(", ".join(stat_deltas_g))
        if vgr != ggr:
            v_parts.append(f"{grow_lbl} {sum(vgr.values())}% ({vgr['hp']}/{vgr['pow']}/{vgr['skl']}/{vgr['spd']}/{vgr['lck']}/{vgr['def']}/{vgr['res']})")
            g_parts.append(f"{grow_lbl} {sum(ggr.values())}% ({ggr['hp']}/{ggr['pow']}/{ggr['skl']}/{ggr['spd']}/{ggr['lck']}/{ggr['def']}/{ggr['res']})")
        if v_ranks != g_ranks:
            v_parts.append(v_ranks)
            g_parts.append(g_ranks)
        if pc.slug == "AMELIA":
            g_parts.append("`CA_LORD`")
        if pc.slug == "LARACHEL":
            v_parts.append({"zh-Hans": "原版负伤隐退", "en": "Vanilla: retreats", "ja": "原作: 負傷離脱"}[locale])
            g_parts.append(u["defeat_permadeath"])
        lines.append(
            f"| **[{esc_md(pc.names[locale])}]({page_name(locale, 'Characters-Stats')})** | {esc_md(' · '.join(v_parts))} | {esc_md(' · '.join(g_parts))} |"
        )

    lines.extend([
        "",
        f"## {sec3_title}",
        "",
        f"| {u['tbl_char']} | {u['tbl_portrait']} | {u['tbl_join_ch']} | {u['tbl_class']} | {u['tbl_lv']} | {hdr_slot} | {u['tbl_desc']} |",
        "| --- | :---: | --- | --- | ---: | --- | --- |",
    ])
    for pc in g.playable:
        if pc.role != "original":
            continue
        vrow = g.vanilla_characters_raw.get(pc.fe8_char, {})
        vname = g.resolver.text_by_id(int(vrow.get("nameTextId", 0)), locale) if vrow else pc.fe8_char
        ch = g.chapters_by_key[pc.join_chapter]
        gif_md = f"![{esc_md(pc.names[locale])}](images/portraits/{pc.slug.lower()}_full.gif)"
        lines.append(
            f"| **[{esc_md(pc.names[locale])}]({page_name(locale, 'Characters-Stats')})** | {gif_md} | [{ch.key}]({page_name(locale, ch.slug)}) | {esc_md(fmt_class(g, pc.join_class, locale))} | {pc.join_level} | `{pc.fe8_char}` ({esc_md(vname)}) | {esc_md(pc.descs[locale])} |"
        )

    lines.extend([
        "",
        sec["unchanged"].strip(),
        "",
        "---",
        f"*{u['footer_note']}*",
    ])
    return "\n".join(lines) + "\n"


def render_play_guide(locale: str) -> str:
    u = i18n.UI[locale]
    return "\n".join([
        f"# {u['page_play']}",
        "",
        f"{lang_switcher(locale, 'Play-Guide')} · [{u['back_to_portal']}]({page_name(locale)})",
        "",
        i18n.PLAY_GUIDE_CONTENT[locale].strip(),
        "",
        "---",
        f"*{u['footer_note']}*",
    ]) + "\n"


def build_all_pages(g: data_loader.GradoGameData, repo_root: Path = REPO_ROOT) -> dict[str, str]:
    """Generate the complete 178-file trilingual GitHub Wiki dictionary (`filename.md -> content`)."""
    home_slugs = get_home_slugs(repo_root)
    pages: dict[str, str] = render_framework_pages(repo_root)
    for locale in LOCALES:
        pages[f"{page_name(locale)}.md"] = render_portal(g, locale, home_slugs=home_slugs)
        for idx, ch in enumerate(g.chapters):
            pages[f"{page_name(locale, ch.slug)}.md"] = render_chapter(g, ch, idx, locale)
            story_suf = wiki_slugs.grado_story_slug(ch.slug)
            pages[f"{page_name(locale, story_suf)}.md"] = story_script.render_chapter_story(
                g,
                ch,
                idx,
                locale,
                lang_switcher_fn=lang_switcher,
                esc_md_fn=esc_md,
            )
        pages[f"{page_name(locale, 'Differences')}.md"] = render_differences(g, locale)
        pages[f"{page_name(locale, 'Characters-Recruitment')}.md"] = render_characters_recruitment(g, locale)
        pages[f"{page_name(locale, 'Characters-Stats')}.md"] = render_characters_stats(g, locale)
        pages[f"{page_name(locale, 'Characters-Growths')}.md"] = render_characters_growths(g, locale)
        pages[f"{page_name(locale, 'Classes')}.md"] = render_classes(g, locale)
        pages[f"{page_name(locale, 'Items')}.md"] = render_items(g, locale)
        pages[f"{page_name(locale, 'Shops-Chests')}.md"] = render_shops_chests(g, locale)
        pages[f"{page_name(locale, 'Supports')}.md"] = render_supports(g, locale)
        pages[f"{page_name(locale, 'Mechanics')}.md"] = render_mechanics(g, locale)
        pages[f"{page_name(locale, 'Choices-Endings')}.md"] = render_choices_endings(g, locale)
        pages[f"{page_name(locale, 'Bosses')}.md"] = render_bosses(g, locale)
        pages[f"{page_name(locale, 'Play-Guide')}.md"] = render_play_guide(locale)
    return pages


def _github_heading_slug(heading_text: str) -> str:
    """Compute GitHub-compatible Markdown heading anchor slug (supports Unicode/CJK)."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", heading_text)
    text = re.sub(r"[`*_~]", "", text).strip().lower()
    # Keep Unicode word characters (letters/digits/underscore), spaces, and hyphens; drop punctuation.
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"\s", "-", text)
    return text


def _extract_page_anchors(content: str) -> set[str]:
    """Return all GitHub-compatible heading and explicit HTML id/name anchors in a page."""
    anchors: set[str] = set()
    counts: dict[str, int] = {}
    in_fence = False
    for line in content.splitlines():
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        hm = re.match(r"^#{1,6}\s+(.+?)\s*#*$", line)
        if hm:
            base = _github_heading_slug(hm.group(1))
            if base:
                idx = counts.get(base, 0)
                counts[base] = idx + 1
                anchors.add(base if idx == 0 else f"{base}-{idx}")
        for am in re.finditer(r'\b(?:id|name)=["\']([^"\']+)["\']', line):
            anchors.add(am.group(1).strip().lower())
    return anchors


def validate_pages(
    pages: dict[str, str],
    g: data_loader.GradoGameData,
    repo_root: Path = REPO_ROOT,
    home_slugs: dict[str, str] | None = None,
) -> list[str]:
    """Run strict structural, link-closure, fragment-anchor, slug-uniqueness, and trilingual parity checks."""
    errors: list[str] = []
    resolved_homes = home_slugs if home_slugs is not None else get_home_slugs(repo_root)

    # 1. Exact page count & case-insensitive unique GitHub Wiki slugs
    resolved_projects = docs_i18n.get_wiki_projects_pages(str(repo_root))
    declared_project_slugs = docs_i18n.get_wiki_declared_project_slugs(str(repo_root))
    projects_slug_set = set(resolved_projects.values())
    expected_per_locale = 1 + 2 * len(g.chapters) + len(DATA_PAGES)
    expected_total = 7 + len(LOCALES) * expected_per_locale
    if len(pages) != expected_total:
        errors.append(f"Expected {expected_total} wiki pages, got {len(pages)}")

    slugs = {Path(fn).stem for fn in pages}
    showcase_slugs = slugs | declared_project_slugs
    lower_counts = Counter(s.lower() for s in slugs)
    for low, cnt in lower_counts.items():
        if cnt > 1:
            errors.append(f"Duplicate case-insensitive GitHub Wiki slug: {low}")

    anchors_by_slug = {Path(fn).stem: _extract_page_anchors(content) for fn, content in pages.items()}

    # 2. Check every internal Markdown link (including #fragments), image link, code fence balance, and placeholder hygiene
    link_pat = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)\)")
    img_pat = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)\)")
    wikilink_pat = re.compile(r"\[\[([^\]]+)\]\]")
    expected_map_imgs = {f"images/maps/{ch.key}.png" for ch in g.chapters}
    expected_portrait_imgs = {f"images/portraits/{pc.slug.lower()}.png" for pc in g.playable}
    expected_full_gif_imgs = {
        f"images/portraits/{pc.slug.lower()}_full.gif"
        for pc in g.playable
        if pc.role == "original"
    }
    expected_imgs = expected_map_imgs | expected_portrait_imgs | expected_full_gif_imgs
    for fn, content in sorted(pages.items()):
        if not content.strip():
            errors.append(f"{fn}: empty page")
            continue
        cur_slug = Path(fn).stem
        # Balanced triple-backtick fences
        fence_count = len(re.findall(r"^```", content, re.M))
        if fence_count % 2 != 0:
            errors.append(f"{fn}: unbalanced code fences ({fence_count})")

        # Forbidden placeholders
        for bad in ("TODO", "TBD", "FIXME", "MISSING_TEXT"):
            if re.search(rf"\b{bad}\b", content):
                errors.append(f"{fn}: contains placeholder token {bad}")

        # Verify image links point to expected rendered chapter maps or character portraits
        for _alt, img_target in img_pat.findall(content):
            if img_target.startswith(("http://", "https://")):
                continue
            if img_target not in expected_imgs:
                errors.append(f"{fn}: unexpected image link -> {img_target}")

        # Verify all internal links and fragment anchors resolve
        allowed_targets = showcase_slugs if cur_slug in projects_slug_set else slugs
        for _lbl, target in link_pat.findall(content):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            if target.startswith("#"):
                frag = target[1:].strip().lower()
                if not frag or frag not in anchors_by_slug.get(cur_slug, set()):
                    errors.append(f"{fn}: broken fragment link -> {target}")
                continue
            page_part, has_hash, frag_part = target.partition("#")
            slug = page_part[:-3] if page_part.endswith(".md") else page_part
            if slug not in allowed_targets:
                errors.append(f"{fn}: broken internal link target -> {target}")
            elif has_hash and slug in anchors_by_slug:
                frag = frag_part.strip().lower()
                if not frag or frag not in anchors_by_slug.get(slug, set()):
                    errors.append(f"{fn}: broken fragment link -> {target}")

        for wl in wikilink_pat.findall(content):
            raw_target = wl.split("|")[-1].strip()
            page_part, has_hash, frag_part = raw_target.partition("#")
            if page_part not in slugs:
                errors.append(f"{fn}: broken wikilink -> [[{wl}]]")
            elif has_hash:
                frag = frag_part.strip().lower()
                if not frag or frag not in anchors_by_slug.get(page_part, set()):
                    errors.append(f"{fn}: broken fragment wikilink -> [[{wl}]]")

    # 3. Verify 3-language symmetry & language switcher on Home pages, Projects showcase pages, and every Grado page
    for group_label, slug_map in (("framework Home", resolved_homes), ("projects showcase", resolved_projects)):
        for loc, slug in slug_map.items():
            fn = f"{slug}.md"
            if fn not in pages:
                errors.append(f"Missing trilingual {group_label} page: {fn}")
                continue
            content = pages[fn]
            for other_loc, other_slug in slug_map.items():
                if other_loc == loc:
                    continue
                if f"]({other_slug})" not in content:
                    errors.append(f"{fn}: missing {group_label} switcher link to {other_slug}")

    for suffix in (
        [""]
        + [ch.slug for ch in g.chapters]
        + [wiki_slugs.grado_story_slug(ch.slug) for ch in g.chapters]
        + [dp[0] for dp in DATA_PAGES]
    ):
        for loc in LOCALES:
            fn = f"{page_name(loc, suffix)}.md"
            if fn not in pages:
                errors.append(f"Missing trilingual counterpart: {fn}")
                continue
            content = pages[fn]
            for other_loc in LOCALES:
                if other_loc == loc:
                    continue
                other_slug = page_name(other_loc, suffix)
                if f"]({other_slug})" not in content:
                    errors.append(f"{fn}: missing language switcher link to {other_slug}")

    # 4. Data parity checks across all 3 locales (guard lookups so missing pages report diagnostics, never KeyError)
    for loc, spk in story_script.unmapped_speakers(g):
        errors.append(f"Unmapped story speaker {spk} for locale {loc}")
    for loc in LOCALES:
        # All 26 playable characters present on Recruitment, Stats, Growths, Supports
        # (and every playable character portrait embedded on Characters-Recruitment)
        for suf in ("Characters-Recruitment", "Characters-Stats", "Characters-Growths", "Supports"):
            fn = f"{page_name(loc, suf)}.md"
            body = pages.get(fn)
            if body is None:
                continue
            for pc in g.playable:
                if pc.names[loc] not in body:
                    errors.append(f"{fn}: missing character {pc.slug} ({pc.names[loc]})")
                if suf == "Characters-Recruitment":
                    img_rel = f"images/portraits/{pc.slug.lower()}.png"
                    if f"]({img_rel})" not in body:
                        errors.append(f"{fn}: missing portrait image {img_rel} for {pc.slug}")
                    if pc.role == "original":
                        gif_rel = f"images/portraits/{pc.slug.lower()}_full.gif"
                        if f"]({gif_rel})" not in body:
                            errors.append(f"{fn}: missing animated full-face GIF {gif_rel} for {pc.slug}")
        diff_fn = f"{page_name(loc, 'Differences')}.md"
        diff_body = pages.get(diff_fn)
        if diff_body is not None:
            for pc in g.playable:
                if pc.role == "original":
                    gif_rel = f"images/portraits/{pc.slug.lower()}_full.gif"
                    if f"]({gif_rel})" not in diff_body:
                        errors.append(f"{diff_fn}: missing animated full-face GIF {gif_rel} for {pc.slug}")
        # All 44 support IDs present
        sup_fn = f"{page_name(loc, 'Supports')}.md"
        sup_body = pages.get(sup_fn)
        if sup_body is not None:
            for pair in g.support_policy["pairs"]:
                if pair["support_id"] not in sup_body:
                    errors.append(f"{sup_fn}: missing support {pair['support_id']}")
        # All 22 chapter titles & standalone story pages linked from portal
        portal_fn = f"{page_name(loc)}.md"
        portal_body = pages.get(portal_fn)
        if portal_body is not None:
            for ch in g.chapters:
                if f"]({page_name(locale=loc, suffix=ch.slug)})" not in portal_body:
                    errors.append(f"{portal_fn}: missing portal link to {ch.slug}")
                story_slug = wiki_slugs.grado_story_slug(ch.slug)
                if f"]({page_name(locale=loc, suffix=story_slug)})" not in portal_body:
                    errors.append(f"{portal_fn}: missing portal link to {story_slug}")
        # Verify all 7 shops listed on Shops-Chests
        shops_fn = f"{page_name(loc, 'Shops-Chests')}.md"
        shops_body = pages.get(shops_fn)
        if shops_body is not None:
            for ch in g.chapters:
                for sh in ch.shops:
                    if f"({sh.x}, {sh.y})" not in shops_body:
                        errors.append(f"{shops_fn}: missing shop {ch.key} ({sh.x}, {sh.y})")

        # Verify every chapter page embeds Live Game Map BEFORE Tactical Terrain Map,
        # includes Area Events table when areas exist, renders Reinforcement tables when waves exist,
        # and reciprocally links its standalone chapter Story & Dialogue page with 100% segment coverage.
        u_loc = i18n.UI[loc]
        for ch in g.chapters:
            ch_fn = f"{page_name(loc, ch.slug)}.md"
            ch_body = pages.get(ch_fn)
            story_suf = wiki_slugs.grado_story_slug(ch.slug)
            story_slug = page_name(loc, story_suf)
            story_fn = f"{story_slug}.md"
            story_body = pages.get(story_fn)
            if ch_body is not None:
                live_pos = ch_body.find(f"images/maps/{ch.key}.png")
                tact_pos = ch_body.find(f"## {u_loc['tbl_tactical_map']}")
                if live_pos < 0 or tact_pos < 0 or live_pos >= tact_pos:
                    errors.append(f"{ch_fn}: Live Game Map image must appear before Tactical Terrain Map")
                if ch.area_events and f"### {u_loc['tbl_area_events']}" not in ch_body:
                    errors.append(f"{ch_fn}: missing Area Events table")
                if ch.reinforcement_waves and f"### {u_loc['tbl_reinf_tables']}" not in ch_body:
                    errors.append(f"{ch_fn}: missing detailed Reinforcement unit tables")
                if f"]({story_slug})" not in ch_body:
                    errors.append(f"{ch_fn}: missing link to standalone story page {story_slug}")
            if story_body is not None:
                ch_slug = page_name(loc, ch.slug)
                if f"]({ch_slug})" not in story_body:
                    errors.append(f"{story_fn}: missing link back to walkthrough page {ch_slug}")
                raw_tag_m = story_script.RAW_CONTROL_TAG_RE.search(story_body)
                if raw_tag_m is not None:
                    errors.append(f"{story_fn}: leaked raw FE8 control tag {raw_tag_m.group(0)}")
                bindings_speakers = g.resolver.bindings.get("speakers", {})
                colon = story_script.STORY_LABELS[loc]["colon"]
                seg_blocks: dict[str, str] = {}
                cur_sid: str | None = None
                cur_buf: list[str] = []

                def _close_seg_block() -> None:
                    nonlocal cur_sid, cur_buf
                    if cur_sid is not None:
                        if cur_sid in seg_blocks:
                            errors.append(f"{story_fn}: duplicate source segment {cur_sid}")
                        else:
                            seg_blocks[cur_sid] = "\n".join(cur_buf)
                        cur_sid = None
                        cur_buf = []

                for sline in story_body.splitlines():
                    if sline.startswith(("## ", "### ", "#### ", "---")):
                        _close_seg_block()
                        hm_sid = re.search(r"`([^`]+)`", sline)
                        if hm_sid and sline.startswith(("### ", "#### ")):
                            cur_sid = hm_sid.group(1)
                            cur_buf = []
                    elif cur_sid is not None:
                        cur_buf.append(sline)
                _close_seg_block()
                for seg in story_script.chapter_story_segments(g, ch.key):
                    sid = seg["segment_id"]
                    if sid not in seg_blocks:
                        errors.append(f"{story_fn}: missing source segment {sid}")
                        continue
                    block_text = seg_blocks[sid]
                    expected_turns = story_script.parse_fe8_script(
                        raw=g.resolver.raw_segment(sid, loc),
                        locale=loc,
                        bindings_speakers=bindings_speakers,
                        seg_speakers=list(seg.get("speakers") or []),
                        resolve_name=lambda spk_id, _loc=loc: story_script.resolve_speaker_name(g, spk_id, _loc),
                    )
                    for turn in expected_turns:
                        if turn.speaker_name:
                            expected_first = f"**{turn.speaker_name}{colon}** {turn.paragraphs[0]}"
                            if expected_first not in block_text:
                                errors.append(f"{story_fn}: missing or misattributed dialogue in {sid}")
                                break
                            for extra_para in turn.paragraphs[1:]:
                                if extra_para not in block_text:
                                    errors.append(f"{story_fn}: missing dialogue text in {sid}")
                                    break
                        else:
                            for para in turn.paragraphs:
                                if f"> {para}" not in block_text:
                                    errors.append(f"{story_fn}: missing narration text in {sid}")
                                    break

        choices_fn = f"{page_name(loc, 'Choices-Endings')}.md"
        choices_body = pages.get(choices_fn)
        if choices_body is not None:
            chfinal_coords = _chfinal_consequence_coords(g)
            row_specs = (
                ("TRUTH = SEALED", "witness_coord"),
                ("RATION = CAPITAL", "abandon_coord"),
                ("RAUSTEN-DATA = RETAIN", "data_coord"),
                ("RODERICH = KILLED", "martyr_coord"),
                ("RAUSTEN-MED = REFUSE", "med_npc_coord"),
            )
            table_rows = [
                ln.strip() for ln in choices_body.splitlines() if ln.strip().startswith("|")
            ]
            for flag_token, key_name in row_specs:
                expected = f"`{chfinal_coords[key_name]}`"
                matching = [r for r in table_rows if f"`{flag_token}`" in r]
                if not matching:
                    errors.append(
                        f"{choices_fn}: missing CHFINAL consequence row for `{flag_token}`"
                    )
                    continue
                row_cells = [c.strip() for c in matching[0].strip("|").split("|")]
                conseq_cell = row_cells[1] if len(row_cells) >= 2 else ""
                if expected not in conseq_cell:
                    errors.append(
                        f"{choices_fn}: CHFINAL `{flag_token}` row ({key_name}) expected {expected} in consequence cell"
                    )

    # 5. Cross-locale leakage guard: English pages must not leak CJK outside the language switcher
    #    (and the two literal language-option names on EN Play-Guide); Japanese pages must not leak
    #    Simplified-Chinese-only coord labels.
    cjk_pat = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]")
    play_guide_en_allowed = ("日本語 (Japanese)", "简体中文 (Simplified Chinese)")
    for fn, content in sorted(pages.items()):
        if fn.startswith("Restoration-of-Grado-EN"):
            for ln_no, ln in enumerate(content.splitlines(), 1):
                if ln.startswith("🌐 "):
                    continue
                scan_ln = ln
                if fn == "Restoration-of-Grado-EN-Play-Guide.md":
                    for allowed in play_guide_en_allowed:
                        scan_ln = scan_ln.replace(allowed, "")
                if cjk_pat.search(scan_ln):
                    errors.append(f"{fn}:{ln_no}: unexpected CJK text on English page: {ln[:80]}")
        if fn.startswith("Restoration-of-Grado-JA"):
            for bad_zh in ("`开场`", "`过关`", "`对话罗德里希`", "`终局`", "`5处记忆点`"):
                if bad_zh in content:
                    errors.append(f"{fn}: leaked Simplified Chinese token {bad_zh}")

    # 6. Run shared framework-portal live-path, fragment, and Home/Projects-parity validation,
    #    and ensure caller-supplied framework pages match the canonical single-source rendering.
    portal_findings = docs_i18n.validate_wiki_framework_portal(str(repo_root))
    for finding in portal_findings:
        errors.append(f"{finding.file}: {finding.message}")
    if not portal_findings:
        expected_fw = render_framework_pages(repo_root)
        for fw_fn, expected_content in sorted(expected_fw.items()):
            if pages.get(fw_fn) != expected_content:
                errors.append(
                    f"{fw_fn}: supplied framework page diverges from canonical docs/i18n/wiki_portal.json rendering"
                )

    return errors


def write_pages(pages: dict[str, str], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for fn, content in sorted(pages.items()):
        (out_dir / fn).write_text(content, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate & validate trilingual Restoration of Grado GitHub Wiki pages.")
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT, help="Repository root path")
    parser.add_argument("--out-dir", type=Path, default=None, help="Output directory to write Markdown wiki pages, map PNGs, and portrait PNGs")
    parser.add_argument("--validate", action="store_true", help="Run strict structural, link, and data-parity validation")
    parser.add_argument("--skip-maps", action="store_true", help="Skip rendering PNG map images when writing to --out-dir")
    parser.add_argument("--skip-portraits", action="store_true", help="Skip rendering PNG character portraits when writing to --out-dir")
    args = parser.parse_args(argv)

    g = data_loader.load_game_data(args.repo_root)
    pages = build_all_pages(g, repo_root=args.repo_root)

    if args.validate or args.out_dir is None:
        errors = validate_pages(pages, g, repo_root=args.repo_root)
        if errors:
            for err in errors[:30]:
                print(f"ERROR: {err}", file=sys.stderr)
            print(f"Validation failed with {len(errors)} error(s).", file=sys.stderr)
            return 1

    if args.out_dir is not None:
        write_pages(pages, args.out_dir)
        map_count = 0
        if not args.skip_maps:
            renderer = render_maps.ChapterMapRenderer(g)
            written_maps = renderer.render_all_chapters(args.out_dir / "images/maps")
            map_count = len(written_maps)
        portrait_count = 0
        full_gif_count = 0
        if not args.skip_portraits:
            prenderer = render_portraits.CharacterPortraitRenderer(g)
            written_portraits = prenderer.render_all_playable(args.out_dir / "images/portraits")
            portrait_count = len(written_portraits)
            written_gifs = prenderer.render_original_animated_full_portraits(args.out_dir / "images/portraits")
            full_gif_count = len(written_gifs)
        print(
            f"OK: wrote {len(pages)} wiki pages, {map_count} map PNGs, "
            f"{portrait_count} portrait PNGs, and {full_gif_count} animated full-face GIFs to {args.out_dir}"
        )
    else:
        print(f"OK: validated {len(pages)} wiki pages in memory (3 languages x {1 + 2 * len(g.chapters) + len(DATA_PAGES)} pages + Home/Projects trilingual + _Sidebar)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
