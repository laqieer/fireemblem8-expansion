#!/usr/bin/env python3
"""Generate Restoration of Grado characters.json from stock src/data/characters.json.

Applies the exact §13.1/§13.2/§14 CH00/CH02 character roster deltas (names,
portraits, base stats, weapon ranks, growths, and Amelia's CA_LORD leadership
attribute) while preserving all 13 returning FE8 allies and every inherited row.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _load_grado_msg_ids(repo_root: Path) -> dict[str, int]:
    bindings = json.loads(
        (repo_root / "examples/restoration-of-grado/text/bindings.json").read_text(encoding="utf-8")
    )
    base_count = 3414
    ids: dict[str, int] = {}
    for seg in bindings["segments"]:
        local_id = int(seg["msg_id"], 16)
        ids[seg["segment_id"]] = base_count + (local_id - 1)
    return ids


def _load_class_bases(repo_root: Path) -> dict[str, dict[str, int]]:
    doc = json.loads((repo_root / "src/data/classes.json").read_text(encoding="utf-8"))
    out: dict[str, dict[str, int]] = {}
    for row in doc["classes"]:
        b = row.get("base", {})
        out[row["class"]] = {
            "hp": int(b.get("hp", 0)),
            "pow": int(b.get("pow", 0)),
            "skl": int(b.get("skl", 0)),
            "spd": int(b.get("spd", 0)),
            "def": int(b.get("def", 0)),
            "res": int(b.get("res", 0)),
            "con": int(b.get("con", 0)),
        }
    return out


def _personal_base(target: dict[str, int], cls_base: dict[str, int]) -> dict[str, int]:
    res: dict[str, int] = {}
    for stat in ("hp", "pow", "skl", "spd", "def", "res", "con"):
        if stat in target:
            delta = target[stat] - cls_base[stat]
            if delta != 0:
                res[stat] = delta
    if "lck" in target and target["lck"] != 0:
        res["lck"] = target["lck"]
    return res


def build_characters_document(repo_root: Path = REPO_ROOT) -> dict:
    stock = json.loads((repo_root / "src/data/characters.json").read_text(encoding="utf-8"))
    msg_ids = _load_grado_msg_ids(repo_root)
    cls_bases = _load_class_bases(repo_root)

    # Strip inherited stock FE8 supportData across all 256 rows until M7 (#335)
    # authors complete reciprocal Grado support tables, preventing asymmetric
    # UnitKill -> InitUnitsupports writes to other->supports[-1] (src/bmreliance.c).
    for row in stock["characters"]:
        row.pop("supportData", None)

    by_id = {row["character"]: row for row in stock["characters"] if "character" in row}
    by_cid = {row["characterId"]: row for row in stock["characters"] if "characterId" in row}

    # Disable all inherited vanilla FE8 supports until Restoration of Grado's own
    # authored support conversations (#322/#323) are wired: stock gSupportTalkList
    # remains linked, so leaving supportData on either side (e.g. Reva=CHARACTER_ROSS
    # or Amelia=CHARACTER_AMELIA) would either trigger vanilla Ross-Amelia (0x0CBF)
    # or cause asymmetric supports[-1] writes in src/bmreliance.c.
    for row in stock["characters"]:
        row.pop("supportData", None)

    # 1. Core 5 (CH00/CH02 active: Amelia, Duessel, Natasha, Knoll).
    amelia = by_id["CHARACTER_AMELIA"]
    amelia["nameTextId"] = msg_ids["UI-NAME-CHAR-AMELIA"]
    amelia["defaultClass"] = "CLASS_RECRUIT"
    amelia["portrait"] = 25
    amelia["affinity"] = "UNIT_AFFIN_THUNDER"
    amelia["baseLevel"] = 1
    amelia["base"] = _personal_base(
        {"hp": 20, "pow": 7, "skl": 7, "spd": 8, "lck": 8, "def": 5, "res": 4, "con": 7},
        cls_bases["CLASS_RECRUIT"],
    )
    amelia["baseRanks"] = {"ITYPE_LANCE": "WPN_EXP_D"}
    amelia["growth"] = {"hp": 70, "pow": 45, "skl": 50, "spd": 55, "def": 35, "res": 25, "lck": 55}
    amelia["attributes"] = ["CA_FEMALE", "CA_LORD"]

    duessel = by_id["CHARACTER_DUESSEL"]
    duessel["nameTextId"] = msg_ids["UI-NAME-CHAR-DUESSEL"]
    duessel["defaultClass"] = "CLASS_GREAT_KNIGHT"
    duessel["portrait"] = 37
    duessel["affinity"] = "UNIT_AFFIN_ANIMA"
    duessel["baseLevel"] = 8
    duessel["base"] = _personal_base(
        {"hp": 40, "pow": 12, "skl": 12, "spd": 7, "lck": 8, "def": 17, "res": 10, "con": 15},
        cls_bases["CLASS_GREAT_KNIGHT"],
    )
    duessel["baseRanks"] = {
        "ITYPE_SWORD": "WPN_EXP_A",
        "ITYPE_LANCE": "WPN_EXP_A",
        "ITYPE_AXE": "WPN_EXP_A",
    }
    duessel["growth"] = {"hp": 85, "pow": 75, "skl": 45, "spd": 85, "def": 45, "res": 35, "lck": 25}

    natasha = by_id["CHARACTER_NATASHA"]
    natasha["nameTextId"] = msg_ids["UI-NAME-CHAR-NATASHA"]
    natasha["defaultClass"] = "CLASS_CLERIC"
    natasha["portrait"] = 17
    natasha["affinity"] = "UNIT_AFFIN_ICE"
    natasha["baseLevel"] = 1
    natasha["base"] = _personal_base(
        {"hp": 18, "pow": 2, "skl": 4, "spd": 8, "lck": 6, "def": 2, "res": 6, "con": 4},
        cls_bases["CLASS_CLERIC"],
    )
    natasha["baseRanks"] = {"ITYPE_STAFF": "WPN_EXP_D"}

    knoll = by_id["CHARACTER_KNOLL"]
    knoll["nameTextId"] = msg_ids["UI-NAME-CHAR-KNOLL"]
    knoll["defaultClass"] = "CLASS_SHAMAN"
    knoll["portrait"] = 41
    knoll["affinity"] = "UNIT_AFFIN_DARK"
    knoll["baseLevel"] = 9
    knoll["base"] = _personal_base(
        {"hp": 21, "pow": 12, "skl": 9, "spd": 8, "lck": 0, "def": 2, "res": 10, "con": 7},
        cls_bases["CLASS_SHAMAN"],
    )
    knoll["baseRanks"] = {"ITYPE_DARK": "WPN_EXP_C"}

    cormag = by_id["CHARACTER_CORMAG"]
    cormag["nameTextId"] = msg_ids["UI-NAME-CHAR-CORMAG"]
    cormag["defaultClass"] = "CLASS_WYVERN_RIDER"
    cormag["affinity"] = "UNIT_AFFIN_FIRE"
    cormag["baseLevel"] = 9
    cormag["base"] = _personal_base(
        {"hp": 30, "pow": 14, "skl": 9, "spd": 10, "lck": 4, "def": 12, "res": 2, "con": 11},
        cls_bases["CLASS_WYVERN_RIDER"],
    )
    cormag["baseRanks"] = {"ITYPE_LANCE": "WPN_EXP_C"}

    # 2. Original Grado CH00..CH04 allies (Odo, Perrin, Reva, Rein).
    odo = by_id["CHARACTER_GILLIAM"]
    odo["nameTextId"] = msg_ids["UI-NAME-CHAR-ODO"]
    odo["descTextId"] = msg_ids["UI-DESC-CHAR-ODO"]
    odo["defaultClass"] = "CLASS_ARMOR_KNIGHT"
    odo["portrait"] = 110
    odo["affinity"] = "UNIT_AFFIN_ICE"
    odo["baseLevel"] = 4
    odo["base"] = _personal_base(
        {"hp": 26, "pow": 9, "skl": 6, "spd": 4, "lck": 5, "def": 12, "res": 3, "con": 15},
        cls_bases["CLASS_ARMOR_KNIGHT"],
    )
    odo["baseRanks"] = {"ITYPE_LANCE": "WPN_EXP_C"}
    odo["growth"] = {"hp": 90, "pow": 50, "skl": 40, "spd": 25, "def": 55, "res": 20, "lck": 30}

    perrin = by_id["CHARACTER_FORDE"]
    perrin["nameTextId"] = msg_ids["UI-NAME-CHAR-PERRIN"]
    perrin["descTextId"] = msg_ids["UI-DESC-CHAR-PERRIN"]
    perrin["defaultClass"] = "CLASS_CAVALIER"
    perrin["portrait"] = 112
    perrin["affinity"] = "UNIT_AFFIN_ANIMA"
    perrin["baseLevel"] = 3
    perrin["base"] = _personal_base(
        {"hp": 23, "pow": 8, "skl": 7, "spd": 9, "lck": 5, "def": 7, "res": 2, "con": 10},
        cls_bases["CLASS_CAVALIER"],
    )
    perrin["baseRanks"] = {"ITYPE_SWORD": "WPN_EXP_D", "ITYPE_LANCE": "WPN_EXP_D"}
    perrin["growth"] = {"hp": 80, "pow": 50, "skl": 50, "spd": 50, "def": 30, "res": 20, "lck": 35}

    reva = by_id["CHARACTER_ROSS"]
    reva["nameTextId"] = msg_ids["UI-NAME-CHAR-REVA"]
    reva["descTextId"] = msg_ids["UI-DESC-CHAR-REVA"]
    reva["defaultClass"] = "CLASS_ARCHER_F"
    reva["portrait"] = 9
    reva["affinity"] = "UNIT_AFFIN_WIND"
    reva["baseLevel"] = 2
    reva["base"] = _personal_base(
        {"hp": 21, "pow": 7, "skl": 8, "spd": 8, "lck": 5, "def": 5, "res": 2, "con": 7},
        cls_bases["CLASS_ARCHER_F"],
    )
    reva["baseRanks"] = {"ITYPE_BOW": "WPN_EXP_D"}
    reva["growth"] = {"hp": 70, "pow": 55, "skl": 60, "spd": 50, "def": 25, "res": 20, "lck": 35}
    reva["attributes"] = ["CA_FEMALE"]

    rein = by_id["CHARACTER_INNES"]
    rein["nameTextId"] = msg_ids["UI-NAME-CHAR-REIN"]
    rein["descTextId"] = msg_ids["UI-DESC-CHAR-REIN"]
    rein["defaultClass"] = "CLASS_THIEF"
    rein["portrait"] = 15
    rein["affinity"] = "UNIT_AFFIN_WIND"
    rein["baseLevel"] = 3
    rein["base"] = _personal_base(
        {"hp": 21, "pow": 7, "skl": 7, "spd": 12, "lck": 6, "def": 5, "res": 2, "con": 7},
        cls_bases["CLASS_THIEF"],
    )
    rein["baseRanks"] = {"ITYPE_SWORD": "WPN_EXP_D"}
    rein["growth"] = {"hp": 65, "pow": 45, "skl": 60, "spd": 65, "def": 25, "res": 20, "lck": 45}
    rein["attributes"] = ["CA_STEAL", "CA_THIEF"]

    # 3. CH00/CH02 Bosses, Event Antagonist, NPCs, and CH00 Banner-Guard Raiders.
    raider = by_id["CHARACTER_ONEILL"]
    raider["nameTextId"] = msg_ids["UI-NAME-BOSS-CH00-RAIDER"]
    raider["descTextId"] = msg_ids["UI-DESC-BOSS-CH00-RAIDER"]
    raider["defaultClass"] = "CLASS_FIGHTER"
    raider["portrait"] = 48
    raider["baseLevel"] = 6
    raider["base"] = _personal_base(
        {"hp": 26, "pow": 8, "skl": 8, "spd": 7, "lck": 2, "def": 6, "res": 1, "con": 13},
        cls_bases["CLASS_FIGHTER"],
    )
    raider["baseRanks"] = {"ITYPE_AXE": "WPN_EXP_D"}
    raider["attributes"] = ["CA_BOSS"]

    drus = by_id["CHARACTER_BREGUET"]
    drus["nameTextId"] = msg_ids["UI-NAME-BOSS-CH02-DRUS"]
    drus["descTextId"] = msg_ids["UI-DESC-BOSS-CH02-DRUS"]
    drus["defaultClass"] = "CLASS_ARMOR_KNIGHT"
    drus["portrait"] = 49
    drus["baseLevel"] = 8
    drus["base"] = _personal_base(
        {"hp": 34, "pow": 12, "skl": 8, "spd": 5, "lck": 3, "def": 14, "res": 3, "con": 16},
        cls_bases["CLASS_ARMOR_KNIGHT"],
    )
    drus["baseRanks"] = {"ITYPE_LANCE": "WPN_EXP_C"}
    drus["attributes"] = ["CA_BOSS"]

    roderich = by_id["CHARACTER_VIGARDE"]
    roderich["nameTextId"] = msg_ids["UI-NAME-CHAR-RODERICH"]
    roderich["descTextId"] = msg_ids["UI-DESC-CHAR-RODERICH"]
    roderich["defaultClass"] = "CLASS_GENERAL"
    roderich["portrait"] = 113
    roderich["attributes"] = ["CA_BOSS"]

    ingrid = by_id["CHARACTER_MANSEL"]
    ingrid["nameTextId"] = msg_ids["UI-NAME-NPC-CH02-INGRID"]
    ingrid["descTextId"] = msg_ids["UI-DESC-NPC-CH02-INGRID"]
    ingrid["portrait"] = 108

    cortege = by_id["CHARACTER_CITIZEN"]
    cortege["nameTextId"] = msg_ids["UI-NAME-NPC-CH00-CORTEGE"]
    cortege["descTextId"] = msg_ids["UI-DESC-NPC-CH00-CORTEGE"]

    # Replace misleading stock Carcino-bandit descriptions, stale +2-all-stats
    # Chapter 5 personal bases on CHARACTER_BANDIT_CH5 (#568), and inherited
    # portraits (0x66->76 Dream, 0x67->77 unused man) so generic CH-00
    # banner-guard soldiers display authentic FE8 Class Cards (#566).
    for ch00_enemy in (by_id["CHARACTER_BANDIT_CH5"], by_cid[0x67]):
        ch00_enemy["nameTextId"] = 0x024D  # Soldier
        ch00_enemy["descTextId"] = msg_ids["UI-DESC-ENEMY-CH00-RAIDER"]
        ch00_enemy["portrait"] = 0
        ch00_enemy.pop("base", None)

    # 4. M2 (CH01 / CH03 / CH04) Bosses, Antagonist, NPCs, and CH04 Civilians.
    garr = by_id["CHARACTER_BONE"]
    garr["nameTextId"] = msg_ids["UI-NAME-BOSS-CH01-GARR"]
    garr["descTextId"] = msg_ids["UI-DESC-BOSS-CH01-GARR"]
    garr["defaultClass"] = "CLASS_BRIGAND"
    garr["portrait"] = 50
    garr["baseLevel"] = 7
    garr["base"] = _personal_base(
        {"hp": 32, "pow": 11, "skl": 6, "spd": 6, "lck": 2, "def": 5, "res": 0, "con": 14},
        cls_bases["CLASS_BRIGAND"],
    )
    garr["baseRanks"] = {"ITYPE_AXE": "WPN_EXP_C"}
    garr["attributes"] = ["CA_BOSS"]

    baldric = by_id["CHARACTER_TIRADO"]
    baldric["nameTextId"] = msg_ids["UI-NAME-CHAR-BALDRIC"]
    baldric["descTextId"] = msg_ids["UI-DESC-CHAR-BALDRIC"]
    baldric["defaultClass"] = "CLASS_WYVERN_RIDER"
    baldric["portrait"] = 56
    baldric["baseLevel"] = 8
    baldric["base"] = _personal_base(
        {"hp": 35, "pow": 14, "skl": 10, "spd": 9, "lck": 4, "def": 13, "res": 3, "con": 12},
        cls_bases["CLASS_WYVERN_RIDER"],
    )
    baldric["baseRanks"] = {"ITYPE_LANCE": "WPN_EXP_C"}
    baldric["attributes"] = ["CA_BOSS"]

    kahn = by_id["CHARACTER_SAAR"]
    kahn["nameTextId"] = msg_ids["UI-NAME-NPC-CH03-KAHN"]
    kahn["descTextId"] = msg_ids["UI-DESC-NPC-CH03-KAHN"]
    kahn["defaultClass"] = "CLASS_WYVERN_RIDER"
    kahn["portrait"] = 52
    kahn["baseLevel"] = 6
    kahn["base"] = _personal_base(
        {"hp": 28, "pow": 11, "skl": 8, "spd": 8, "lck": 3, "def": 10, "res": 2, "con": 11},
        cls_bases["CLASS_WYVERN_RIDER"],
    )
    kahn["baseRanks"] = {"ITYPE_LANCE": "WPN_EXP_D"}

    hagen = by_id["CHARACTER_BAZBA"]
    hagen["nameTextId"] = msg_ids["UI-NAME-BOSS-CH04-HAGEN"]
    hagen["descTextId"] = msg_ids["UI-DESC-BOSS-CH04-HAGEN"]
    hagen["defaultClass"] = "CLASS_FIGHTER"
    hagen["portrait"] = 51
    hagen["baseLevel"] = 9
    hagen["base"] = _personal_base(
        {"hp": 36, "pow": 12, "skl": 7, "spd": 7, "lck": 3, "def": 5, "res": 1, "con": 15},
        cls_bases["CLASS_FIGHTER"],
    )
    hagen["baseRanks"] = {"ITYPE_AXE": "WPN_EXP_C"}
    hagen["attributes"] = ["CA_BOSS"]

    # Assign authentic vanilla FE8 villager portraits (never Klimt/Dara/Ismaire/Hayden royalty) (#566).
    for civ_key, civ_class, civ_portrait in (
        ("CHARACTER_KLIMT", "CLASS_CIVILIAN_F2", 96),    # Villager_Woman
        ("CHARACTER_DARA", "CLASS_CIVILIAN_M2", 90),     # Villager_Man_2
        ("CHARACTER_ISMAIRE", "CLASS_CIVILIAN_F2", 97),  # Villager_Girl_Brown_Hair
        ("CHARACTER_HAYDEN", "CLASS_CIVILIAN_M2", 93),   # Villager_Young_Man
    ):
        civ = by_id[civ_key]
        civ["nameTextId"] = msg_ids["UI-NAME-NPC-CH04-CIVILIAN"]
        civ["descTextId"] = msg_ids["UI-DESC-NPC-CH04-CIV"]
        civ["defaultClass"] = civ_class
        civ["portrait"] = civ_portrait
        civ["baseLevel"] = 1
        civ["base"] = _personal_base(
            {"hp": 16, "pow": 0, "skl": 0, "spd": 4, "lck": 5, "def": 1, "res": 1, "con": 5},
            cls_bases[civ_class],
        )

    # 5. M3 (CH05 / CH05X / CH06 / CH07 / CH08) Recruits, Bosses, NPCs, & Krahl.
    vera = by_id["CHARACTER_SYRENE"]
    vera["nameTextId"] = msg_ids["UI-NAME-CHAR-VERA"]
    vera["descTextId"] = msg_ids["UI-DESC-CHAR-VERA"]
    vera["defaultClass"] = "CLASS_MAGE_F"
    vera["portrait"] = 53
    vera["affinity"] = "UNIT_AFFIN_LIGHT"
    vera["baseLevel"] = 3
    vera["base"] = _personal_base(
        {"hp": 20, "pow": 8, "skl": 7, "spd": 9, "lck": 6, "def": 4, "res": 7, "con": 6},
        cls_bases["CLASS_MAGE_F"],
    )
    vera["baseRanks"] = {"ITYPE_ANIMA": "WPN_EXP_C"}
    vera["growth"] = {"hp": 55, "pow": 65, "skl": 50, "spd": 55, "def": 20, "res": 45, "lck": 40}
    vera["attributes"] = ["CA_FEMALE"]

    corbin = by_id["CHARACTER_NOVALA"]
    corbin["nameTextId"] = msg_ids["UI-NAME-BOSS-CH05-CORBIN"]
    corbin["descTextId"] = msg_ids["UI-DESC-BOSS-CH05-CORBIN"]
    corbin["defaultClass"] = "CLASS_MERCENARY"
    corbin["portrait"] = 54
    corbin["baseLevel"] = 10
    corbin["base"] = _personal_base(
        {"hp": 36, "pow": 13, "skl": 14, "spd": 13, "lck": 5, "def": 9, "res": 4, "con": 13},
        cls_bases["CLASS_MERCENARY"],
    )
    corbin["baseRanks"] = {"ITYPE_SWORD": "WPN_EXP_C"}
    corbin["attributes"] = ["CA_BOSS"]

    echo = by_id["CHARACTER_MURRAY"]
    echo["nameTextId"] = msg_ids["UI-NAME-BOSS-CH05X-ECHO"]
    echo["descTextId"] = msg_ids["UI-DESC-BOSS-CH05X-ECHO"]
    echo["defaultClass"] = "CLASS_SHAMAN"
    echo["portrait"] = 55
    echo["baseLevel"] = 9
    echo["base"] = _personal_base(
        {"hp": 34, "pow": 12, "skl": 9, "spd": 8, "lck": 0, "def": 6, "res": 10, "con": 8},
        cls_bases["CLASS_SHAMAN"],
    )
    echo["baseRanks"] = {"ITYPE_DARK": "WPN_EXP_C", "ITYPE_LIGHT": "WPN_EXP_D"}
    echo["attributes"] = ["CA_BOSS"]

    selas = by_id["CHARACTER_BINKS"]
    selas["nameTextId"] = msg_ids["UI-NAME-BOSS-CH06-SELAS"]
    selas["descTextId"] = msg_ids["UI-DESC-BOSS-CH06-SELAS"]
    selas["defaultClass"] = "CLASS_ARCHER"
    selas["portrait"] = 57
    selas["baseLevel"] = 11
    selas["base"] = _personal_base(
        {"hp": 34, "pow": 13, "skl": 13, "spd": 11, "lck": 4, "def": 7, "res": 3, "con": 10},
        cls_bases["CLASS_ARCHER"],
    )
    selas["baseRanks"] = {"ITYPE_BOW": "WPN_EXP_C"}
    selas["attributes"] = ["CA_BOSS"]

    falk = by_id["CHARACTER_KYLE"]
    falk["nameTextId"] = msg_ids["UI-NAME-CHAR-FALK"]
    falk["descTextId"] = msg_ids["UI-DESC-CHAR-FALK"]
    falk["defaultClass"] = "CLASS_WYVERN_RIDER"
    falk["portrait"] = 58
    falk["affinity"] = "UNIT_AFFIN_WIND"
    falk["baseLevel"] = 7
    falk["base"] = _personal_base(
        {"hp": 30, "pow": 13, "skl": 9, "spd": 9, "lck": 5, "def": 15, "res": 3, "con": 12},
        cls_bases["CLASS_WYVERN_RIDER"],
    )
    falk["baseRanks"] = {"ITYPE_LANCE": "WPN_EXP_C"}
    falk["growth"] = {"hp": 85, "pow": 50, "skl": 45, "spd": 40, "def": 45, "res": 20, "lck": 30}

    oran = by_id["CHARACTER_AIAS"]
    oran["nameTextId"] = msg_ids["UI-NAME-NPC-CH07-ORAN"]
    oran["descTextId"] = msg_ids["UI-DESC-NPC-CH07-ORAN"]
    oran["defaultClass"] = "CLASS_WYVERN_RIDER"
    oran["portrait"] = 59
    oran["baseLevel"] = 8
    oran["base"] = _personal_base(
        {"hp": 30, "pow": 13, "skl": 9, "spd": 10, "lck": 3, "def": 12, "res": 1, "con": 11},
        cls_bases["CLASS_WYVERN_RIDER"],
    )
    oran["baseRanks"] = {"ITYPE_LANCE": "WPN_EXP_C"}

    delvin = by_id["CHARACTER_CARLYLE"]
    delvin["nameTextId"] = msg_ids["UI-NAME-BOSS-CH07-DELVIN"]
    delvin["descTextId"] = msg_ids["UI-DESC-BOSS-CH07-DELVIN"]
    delvin["defaultClass"] = "CLASS_WYVERN_RIDER"
    delvin["portrait"] = 60
    delvin["baseLevel"] = 11
    delvin["base"] = _personal_base(
        {"hp": 38, "pow": 16, "skl": 12, "spd": 12, "lck": 4, "def": 15, "res": 3, "con": 13},
        cls_bases["CLASS_WYVERN_RIDER"],
    )
    delvin["baseRanks"] = {"ITYPE_LANCE": "WPN_EXP_B"}
    delvin["attributes"] = ["CA_BOSS"]

    halric = by_id["CHARACTER_GARCIA"]
    halric["nameTextId"] = msg_ids["UI-NAME-CHAR-HALRIC"]
    halric["descTextId"] = msg_ids["UI-DESC-CHAR-HALRIC"]
    halric["defaultClass"] = "CLASS_FIGHTER"
    halric["portrait"] = 61
    halric["affinity"] = "UNIT_AFFIN_ANIMA"
    halric["baseLevel"] = 8
    halric["base"] = _personal_base(
        {"hp": 34, "pow": 14, "skl": 9, "spd": 10, "lck": 6, "def": 8, "res": 2, "con": 14},
        cls_bases["CLASS_FIGHTER"],
    )
    halric["baseRanks"] = {"ITYPE_AXE": "WPN_EXP_C"}
    halric["growth"] = {"hp": 90, "pow": 60, "skl": 45, "spd": 45, "def": 35, "res": 15, "lck": 30}

    krahl = by_id["CHARACTER_GHEB"]
    krahl["nameTextId"] = msg_ids["UI-NAME-CHAR-KRAHL"]
    krahl["descTextId"] = msg_ids["UI-DESC-CHAR-KRAHL"]
    krahl["defaultClass"] = "CLASS_WARRIOR"
    krahl["portrait"] = 62
    krahl["baseLevel"] = 8
    krahl["base"] = _personal_base(
        {"hp": 44, "pow": 18, "skl": 12, "spd": 10, "lck": 5, "def": 11, "res": 4, "con": 15},
        cls_bases["CLASS_WARRIOR"],
    )
    krahl["baseRanks"] = {"ITYPE_AXE": "WPN_EXP_B", "ITYPE_BOW": "WPN_EXP_D"}
    krahl["attributes"] = ["CA_BOSS"]

    # 6. M4 (CH09..CH12) Elna, Agitator, Weiss, & NewLyon.
    elna = by_id["CHARACTER_MOULDER"]
    elna["nameTextId"] = msg_ids["UI-NAME-CHAR-ELNA"]
    elna["descTextId"] = msg_ids["UI-DESC-CHAR-ELNA"]
    elna["defaultClass"] = "CLASS_CLERIC"
    elna["portrait"] = 63
    elna["affinity"] = "UNIT_AFFIN_LIGHT"
    elna["baseLevel"] = 8
    elna["base"] = _personal_base(
        {"hp": 24, "pow": 10, "skl": 9, "spd": 11, "lck": 10, "def": 5, "res": 13, "con": 6},
        cls_bases["CLASS_CLERIC"],
    )
    elna["baseRanks"] = {"ITYPE_STAFF": "WPN_EXP_B"}
    elna["growth"] = {"hp": 60, "pow": 50, "skl": 50, "spd": 50, "def": 25, "res": 50, "lck": 45}
    elna["attributes"] = ["CA_FEMALE"]
    elna.pop("supportData", None)

    agitator = by_id["CHARACTER_VALTER"]
    agitator["nameTextId"] = msg_ids["UI-NAME-BOSS-CH09-AGITATOR"]
    agitator["descTextId"] = msg_ids["UI-DESC-BOSS-CH09-AGITATOR"]
    agitator["defaultClass"] = "CLASS_MERCENARY"
    agitator["portrait"] = 66
    agitator["baseLevel"] = 12
    agitator["base"] = _personal_base(
        {"hp": 40, "pow": 15, "skl": 14, "spd": 13, "lck": 5, "def": 9, "res": 4, "con": 13},
        cls_bases["CLASS_MERCENARY"],
    )
    agitator["baseRanks"] = {"ITYPE_SWORD": "WPN_EXP_B"}
    agitator["attributes"] = ["CA_BOSS"]

    weiss = by_id["CHARACTER_CAELLACH"]
    weiss["nameTextId"] = msg_ids["UI-NAME-CHAR-WEISS"]
    weiss["descTextId"] = msg_ids["UI-DESC-CHAR-WEISS"]
    weiss["defaultClass"] = "CLASS_DRUID"
    weiss["portrait"] = 67
    weiss["baseLevel"] = 5
    weiss["base"] = _personal_base(
        {"hp": 36, "pow": 15, "skl": 12, "spd": 11, "lck": 4, "def": 8, "res": 16, "con": 8},
        cls_bases["CLASS_DRUID"],
    )
    weiss["baseRanks"] = {"ITYPE_DARK": "WPN_EXP_A", "ITYPE_STAFF": "WPN_EXP_B"}
    weiss["attributes"] = ["CA_BOSS"]

    newlyon = by_id["CHARACTER_RIEV"]
    newlyon["nameTextId"] = msg_ids["UI-NAME-BOSS-NEWLYON"]
    newlyon["descTextId"] = msg_ids["UI-DESC-BOSS-NEWLYON"]
    newlyon["defaultClass"] = "CLASS_NECROMANCER"
    newlyon["portrait"] = 72
    newlyon["baseLevel"] = 8
    newlyon["base"] = _personal_base(
        {"hp": 46, "pow": 18, "skl": 13, "spd": 11, "lck": 0, "def": 11, "res": 17, "con": 9},
        cls_bases["CLASS_NECROMANCER"],
    )
    newlyon["baseRanks"] = {"ITYPE_DARK": "WPN_EXP_A", "ITYPE_STAFF": "WPN_EXP_A"}
    newlyon["attributes"] = ["CA_BOSS"]

    # 7. M5 (CH13..CH16) Vosk, Lund, & Holk.
    vosk = by_id["CHARACTER_BERAN"]
    vosk["nameTextId"] = msg_ids["UI-NAME-BOSS-CH14-VOSK"]
    vosk["descTextId"] = msg_ids["UI-DESC-BOSS-CH14-VOSK"]
    vosk["defaultClass"] = "CLASS_PALADIN"
    vosk["portrait"] = 73
    vosk["baseLevel"] = 8
    vosk["base"] = _personal_base(
        {"hp": 46, "pow": 18, "skl": 16, "spd": 15, "lck": 6, "def": 15, "res": 9, "con": 13},
        cls_bases["CLASS_PALADIN"],
    )
    vosk["baseRanks"] = {"ITYPE_LANCE": "WPN_EXP_A", "ITYPE_SWORD": "WPN_EXP_B"}
    vosk["attributes"] = ["CA_BOSS"]

    lund = by_id["CHARACTER_PABLO"]
    lund["nameTextId"] = msg_ids["UI-NAME-CHAR-LUND"]
    lund["descTextId"] = msg_ids["UI-DESC-CHAR-LUND"]
    lund["defaultClass"] = "CLASS_SAGE"
    lund["portrait"] = 74
    lund["baseLevel"] = 8
    lund["base"] = _personal_base(
        {"hp": 38, "pow": 16, "skl": 14, "spd": 12, "lck": 7, "def": 9, "res": 16, "con": 8},
        cls_bases["CLASS_SAGE"],
    )
    lund["baseRanks"] = {"ITYPE_ANIMA": "WPN_EXP_A", "ITYPE_STAFF": "WPN_EXP_B"}
    lund["attributes"] = ["CA_BOSS"]

    holk = by_id["CHARACTER_ZONTA"]
    holk["nameTextId"] = msg_ids["UI-NAME-BOSS-CH15-HOLK"]
    holk["descTextId"] = msg_ids["UI-DESC-BOSS-CH15-HOLK"]
    holk["defaultClass"] = "CLASS_WARRIOR"
    holk["portrait"] = 75
    holk["baseLevel"] = 7
    holk["base"] = _personal_base(
        {"hp": 50, "pow": 20, "skl": 14, "spd": 12, "lck": 5, "def": 12, "res": 6, "con": 15},
        cls_bases["CLASS_WARRIOR"],
    )
    holk["baseRanks"] = {"ITYPE_AXE": "WPN_EXP_A", "ITYPE_BOW": "WPN_EXP_C"}
    holk["attributes"] = ["CA_BOSS"]

    # 8. M6 (CH17..CH-FINAL) five fallen-general phantoms, BOSS-DREAM (authorized baseline HP72/Pow24/Skl20/Spd18/Lck0/Def22/Res22/Con20), & NPC identities.
    phantom_valter = by_id["CHARACTER_ORSON_CH5X"]
    phantom_valter["nameTextId"] = msg_ids["UI-NAME-PHANTOM-VALTER"]
    phantom_valter["descTextId"] = msg_ids["UI-DESC-PHANTOM-VALTER"]
    phantom_valter["defaultClass"] = "CLASS_WYVERN_KNIGHT"
    phantom_valter["portrait"] = 147  # portrait_Wyvern_Knight_card (non-colliding)
    phantom_valter["miniPortrait"] = 4
    phantom_valter["affinity"] = "UNIT_AFFIN_ICE"
    phantom_valter["baseLevel"] = 13
    phantom_valter["base"] = _personal_base(
        {"hp": 45, "pow": 19, "skl": 17, "spd": 17, "lck": 3, "def": 13, "res": 12, "con": 11},
        cls_bases["CLASS_WYVERN_KNIGHT"],
    )
    phantom_valter["baseRanks"] = {"ITYPE_LANCE": "WPN_EXP_A"}
    phantom_valter["attributes"] = ["CA_BOSS"]

    phantom_selena = by_id["CHARACTER_SELENA"]
    phantom_selena["nameTextId"] = msg_ids["UI-NAME-PHANTOM-SELENA"]
    phantom_selena["descTextId"] = msg_ids["UI-DESC-PHANTOM-SELENA"]
    phantom_selena["defaultClass"] = "CLASS_MAGE_KNIGHT_F"
    phantom_selena["portrait"] = 149  # portrait_Mage_Knight_card (non-colliding; slot 63 is Elna)
    phantom_selena["miniPortrait"] = 4
    phantom_selena["affinity"] = "UNIT_AFFIN_THUNDER"
    phantom_selena["baseLevel"] = 13
    phantom_selena["base"] = _personal_base(
        {"hp": 38, "pow": 14, "skl": 13, "spd": 16, "lck": 10, "def": 11, "res": 17, "con": 6},
        cls_bases["CLASS_MAGE_KNIGHT_F"],
    )
    phantom_selena["baseRanks"] = {"ITYPE_ANIMA": "WPN_EXP_A", "ITYPE_STAFF": "WPN_EXP_B"}
    phantom_selena["attributes"] = ["CA_FEMALE", "CA_BOSS"]

    phantom_caellach = by_id["CHARACTER_ORSON"]
    phantom_caellach["nameTextId"] = msg_ids["UI-NAME-PHANTOM-CAELLACH"]
    phantom_caellach["descTextId"] = msg_ids["UI-DESC-PHANTOM-CAELLACH"]
    phantom_caellach["defaultClass"] = "CLASS_HERO"
    phantom_caellach["portrait"] = 145  # portrait_Hero_card (non-colliding)
    phantom_caellach["miniPortrait"] = 4
    phantom_caellach["affinity"] = "UNIT_AFFIN_THUNDER"
    phantom_caellach["baseLevel"] = 13
    phantom_caellach["base"] = _personal_base(
        {"hp": 47, "pow": 19, "skl": 14, "spd": 13, "lck": 14, "def": 15, "res": 13, "con": 13},
        cls_bases["CLASS_HERO"],
    )
    phantom_caellach["baseRanks"] = {"ITYPE_SWORD": "WPN_EXP_A", "ITYPE_AXE": "WPN_EXP_A"}
    phantom_caellach["attributes"] = ["CA_BOSS"]

    phantom_riev = by_id["CHARACTER_MORVA"]
    phantom_riev["nameTextId"] = msg_ids["UI-NAME-PHANTOM-RIEV"]
    phantom_riev["descTextId"] = msg_ids["UI-DESC-PHANTOM-RIEV"]
    phantom_riev["defaultClass"] = "CLASS_BISHOP"
    phantom_riev["portrait"] = 123  # portrait_Bishop_card (non-colliding)
    phantom_riev["miniPortrait"] = 4
    phantom_riev["affinity"] = "UNIT_AFFIN_DARK"
    phantom_riev["baseLevel"] = 13
    phantom_riev["base"] = _personal_base(
        {"hp": 49, "pow": 14, "skl": 21, "spd": 19, "lck": 9, "def": 16, "res": 18, "con": 7},
        cls_bases["CLASS_BISHOP"],
    )
    phantom_riev["baseRanks"] = {"ITYPE_LIGHT": "WPN_EXP_A", "ITYPE_STAFF": "WPN_EXP_A"}
    phantom_riev["attributes"] = ["CA_BOSS"]

    phantom_glen = by_id["CHARACTER_GLEN"]
    phantom_glen["nameTextId"] = msg_ids["UI-NAME-PHANTOM-GLEN"]
    phantom_glen["descTextId"] = msg_ids["UI-DESC-PHANTOM-GLEN"]
    phantom_glen["defaultClass"] = "CLASS_WYVERN_LORD"
    phantom_glen["portrait"] = 137  # portrait_Wyvern_Lord_card (non-colliding; slot 75 is Holk)
    phantom_glen["miniPortrait"] = 4
    phantom_glen["affinity"] = "UNIT_AFFIN_WIND"
    phantom_glen["baseLevel"] = 14
    phantom_glen["base"] = _personal_base(
        {"hp": 46, "pow": 20, "skl": 17, "spd": 13, "lck": 7, "def": 18, "res": 5, "con": 12},
        cls_bases["CLASS_WYVERN_LORD"],
    )
    phantom_glen["baseRanks"] = {"ITYPE_LANCE": "WPN_EXP_A", "ITYPE_SWORD": "WPN_EXP_A"}
    phantom_glen["attributes"] = ["CA_BOSS"]

    dream = by_id["CHARACTER_LYON_FINAL"]
    dream["nameTextId"] = msg_ids["UI-NAME-BOSS-DREAM"]
    dream["descTextId"] = msg_ids["UI-DESC-BOSS-DREAM"]
    dream["defaultClass"] = "CLASS_NECROMANCER"
    dream["portrait"] = 76
    dream["baseLevel"] = 20
    dream["base"] = _personal_base(
        {"hp": 72, "pow": 24, "skl": 20, "spd": 18, "lck": 0, "def": 22, "res": 22, "con": 20},
        cls_bases["CLASS_NECROMANCER"],
    )
    dream["baseRanks"] = {"ITYPE_DARK": "WPN_EXP_S", "ITYPE_STAFF": "WPN_EXP_S"}
    dream["attributes"] = ["CA_BOSS"]

    delegate = by_cid[0xA9]
    delegate["nameTextId"] = msg_ids["UI-NAME-NPC-CH18-DELEGATE"]
    delegate["descTextId"] = msg_ids["UI-DESC-NPC-CH18-DELEGATE"]
    delegate["defaultClass"] = "CLASS_CIVILIAN_M1"
    delegate["miniPortrait"] = 5

    med_npc = by_cid[0xAC]
    med_npc["nameTextId"] = msg_ids["UI-NAME-NPC-CHFINAL-MEDIC"]
    med_npc["descTextId"] = msg_ids["UI-DESC-NPC-CHFINAL-MEDIC"]
    med_npc["defaultClass"] = "CLASS_BISHOP"
    med_npc["miniPortrait"] = 2
    med_npc["baseRanks"] = {"ITYPE_STAFF": "WPN_EXP_B"}

    # M5 project-owned NPC identities (0xA0 Refugee, 0xA3 Elwin, 0xA4 Village Rep,
    # 0xA5 Rausten Envoy, 0xA7 Evacuee) — replaces untouched stock "Enemy" (615) rows.
    ch13_refugee = by_cid[0xA0]
    ch13_refugee["nameTextId"] = msg_ids["UI-NAME-NPC-CH13-REFUGEE"]
    ch13_refugee["descTextId"] = msg_ids["UI-DESC-NPC-CH13-REFUGEE"]
    ch13_refugee["defaultClass"] = "CLASS_CIVILIAN_M1"
    ch13_refugee["baseLevel"] = 1

    elwin = by_cid[0xA3]
    elwin["nameTextId"] = msg_ids["UI-NAME-NPC-ELWIN"]
    elwin["descTextId"] = msg_ids["UI-DESC-NPC-ELWIN"]
    elwin["defaultClass"] = "CLASS_CIVILIAN_M1"
    elwin["baseLevel"] = 1

    village_rep = by_cid[0xA4]
    village_rep["nameTextId"] = msg_ids["UI-NAME-NPC-VILLAGE-REP"]
    village_rep["descTextId"] = msg_ids["UI-DESC-NPC-VILLAGE-REP"]
    village_rep["defaultClass"] = "CLASS_CIVILIAN_F1"
    village_rep["baseLevel"] = 1
    village_rep["attributes"] = ["CA_FEMALE"]

    envoy = by_cid[0xA5]
    envoy["nameTextId"] = msg_ids["UI-NAME-NPC-ENVOY"]
    envoy["descTextId"] = msg_ids["UI-DESC-NPC-ENVOY"]
    envoy["defaultClass"] = "CLASS_BISHOP"
    envoy["baseLevel"] = 6
    envoy["baseRanks"] = {"ITYPE_STAFF": "WPN_EXP_B", "ITYPE_LIGHT": "WPN_EXP_C"}

    ch16_evacuee = by_cid[0xA7]
    ch16_evacuee["nameTextId"] = msg_ids["UI-NAME-NPC-CH16-EVACUEE"]
    ch16_evacuee["descTextId"] = msg_ids["UI-DESC-NPC-CH16-EVACUEE"]
    ch16_evacuee["defaultClass"] = "CLASS_CIVILIAN_M1"
    ch16_evacuee["baseLevel"] = 1

    # M4 friendly objective NPCs (0x98 Doctor, 0x9A Witness, 0x9C Grain Wagon):
    # replace inherited stock nameTextId=615 ("Enemy") and bandit miniPortrait.
    for npc_cid, name_seg, desc_seg, npc_cls in (
        (0x98, "UI-NAME-NPC-CH09-DOCTOR", "UI-DESC-NPC-CH09-DOCTOR", "CLASS_CIVILIAN_M1"),
        (0x9A, "UI-NAME-NPC-CH10-WITNESS", "UI-DESC-NPC-CH10-WITNESS", "CLASS_CIVILIAN_M1"),
        (0x9C, "UI-NAME-NPC-CH11-WAGON", "UI-DESC-NPC-CH11-WAGON", "CLASS_TRANSPORTER_WAGON"),
    ):
        npc_row = by_cid[npc_cid]
        npc_row["nameTextId"] = msg_ids[name_seg]
        npc_row["descTextId"] = msg_ids[desc_seg]
        npc_row["defaultClass"] = npc_cls
        npc_row["miniPortrait"] = 5

    # Preserve CH-11 grain wagon rescueability (UNIT_CON = 25 - 15 = 10) by high-Aid
    # mounted/flying/heavy allies while keeping authentic FE7 baseCon=25 on the class.
    by_cid[0x9C]["base"] = {"con": -15}

    # CH-08 friendly supply convoy wagon (slot 0x97): replace stock "Enemy" nameTextId=615.
    convoy = by_cid[0x97]
    convoy["nameTextId"] = msg_ids["UI-NAME-NPC-CH08-CONVOY"]
    convoy["descTextId"] = msg_ids["UI-DESC-NPC-CH08-CONVOY"]
    convoy["defaultClass"] = "CLASS_TRANSPORTER_WAGON"
    convoy["miniPortrait"] = 5

    # 8b. Issue #567 / #683 / #701: Authentic enemy faction naming and species-aligned minimug IDs
    # across all 22 chapters using stock trilingual FE8 text IDs (0x0255 Monster/魔物,
    # 0x02DE Brigand/山贼, 0x02C5 Thief/盗贼, 0x024D Soldier/古拉德兵, 0x024E Remnant/古拉德残部),
    # project-authored Grado brigand/mercenary descriptions (avoiding stock Carcino/Binks/Pablo
    # leaks), and vanilla FE8 GetGenericChibiImg() slots (3 = red human soldier helmet,
    # 4 = red monster eye).
    brigand_desc = msg_ids["UI-DESC-ENEMY-BRIGAND"]
    enemy_faction_specs: tuple[tuple[int, int, int, str | None, int | None], ...] = (
        # (cid, nameTextId, descTextId, defaultClass_or_None, miniPortrait_or_None)
        (0x85, 0x02C5, 0x02AC, "CLASS_THIEF",        3),  # CH-02 Agitator Thief
        (0x86, 0x02DE, brigand_desc, "CLASS_BRIGAND", 3),  # CH-02 Riot Brigand
        (0x88, 0x02DE, brigand_desc, "CLASS_BRIGAND", 3),  # CH-01 Brigand
        (0x89, 0x024E, 0x02AA, "CLASS_MERCENARY",    3),  # CH-01 Deserter
        (0x8A, 0x024E, 0x02AA, "CLASS_FIGHTER",      3),  # CH-01 Residue Soldier
        (0x8B, 0x0255, 0x02B1, "CLASS_REVENANT",     4),  # CH-01/06/09/11 Monster (Revenant/Mogall)
        (0x8E, 0x024E, 0x02AA, "CLASS_ARCHER",       3),  # CH-03 Camp Archer (Grado Remnant)
        (0x90, 0x0255, 0x02B1, "CLASS_REVENANT",     4),  # CH-04 Chasm Monster (Revenant/Bael/Mogall/Gargoyle)
        (0x91, msg_ids["UI-NAME-ENEMY-MERCENARY"], msg_ids["UI-DESC-ENEMY-MERCENARY"], "CLASS_MERCENARY",  3),  # CH-05 Arsonist Mercenary
        (0x92, 0x0255, 0x02B1, "CLASS_BONEWALKER",   4),  # CH-05X Resonance Phantom/Monster
        (0x93, msg_ids["UI-NAME-ENEMY-MERCENARY"], msg_ids["UI-DESC-ENEMY-MERCENARY"], "CLASS_MERCENARY",  3),  # CH-06 Border Ambusher
        (0x94, 0x024E, 0x02AA, "CLASS_WYVERN_RIDER", 3),  # CH-07 Wavering Wyvern Guard
        (0x95, 0x024D, 0x02A9, "CLASS_WYVERN_RIDER", 3),  # CH-07 Hardline Wyvern Soldier
        (0x96, 0x02DE, brigand_desc, "CLASS_BRIGAND", 3),  # CH-08 Salt Road Rebel/Brigand
        (0x99, 0x02DE, brigand_desc, "CLASS_BRIGAND", 3),  # CH-09 Camp Rioter/Brigand
        (0x9B, msg_ids["UI-NAME-ENEMY-MERCENARY"], msg_ids["UI-DESC-ENEMY-MERCENARY"], "CLASS_MYRMIDON",   3),  # CH-10 Trial Assassin
        (0x9D, 0x02DE, brigand_desc, "CLASS_BRIGAND", 3),  # CH-11 Famine Raider/Brigand
        (0x9E, 0x0255, 0x02B1, "CLASS_BONEWALKER",   4),  # CH-12 Summoned Shade/Monster
        (0x9F, 0x024E, 0x02AA, "CLASS_WYVERN_RIDER", 3),  # CH-13 Old-Guard Wyvern Remnant
        (0xA1, 0x0255, 0x02B1, "CLASS_GARGOYLE",     4),  # CH-13 Mountain Monster (Gargoyle)
        (0xA2, 0x024E, 0x02AA, "CLASS_CAVALIER",     3),  # CH-14 Restorationist Remnant
        (0xA6, 0x024D, 0x02A9, "CLASS_FIGHTER",      3),  # CH-15 Border Militia Soldier
        (0xA8, 0x0255, 0x02B1, "CLASS_CYCLOPS",      4),  # CH-16 Fissure Monster (Cyclops/Gorgon/Wight)
        (0xAA, 0x024D, 0x02A9, "CLASS_PALADIN",      3),  # CH-18 Coup Guard Soldier
        (0xAB, 0x0255, 0x02B1, "CLASS_ENTOUMBED",    4),  # CH-18X Memory Echo Monster
        (0xAD, 0x0255, 0x02B1, "CLASS_BONEWALKER_BOW", 4),# CH-FINAL Echo Monster
    )
    for cid, name_tid, desc_tid, def_cls, mini_pid in enemy_faction_specs:
        erow = by_cid[cid]
        erow["nameTextId"] = name_tid
        erow["descTextId"] = desc_tid
        if def_cls is not None:
            erow["defaultClass"] = def_cls
        if mini_pid is not None:
            erow["miniPortrait"] = mini_pid

    # 9. M7 (#335): bind authoritative SupportData_* strictly to the 26 playable
    # Grado characters and strip stale vanilla supportData from all other 230 rows.
    sup_doc = json.loads(
        (repo_root / "examples/restoration-of-grado/data/supports.json").read_text(encoding="utf-8")
    )
    playable_support_map = {rec["owner"]: rec["symbol"] for rec in sup_doc["records"]}
    for row in stock["characters"]:
        char_key = row.get("character")
        if char_key in playable_support_map:
            row["supportData"] = playable_support_map[char_key]
        else:
            row.pop("supportData", None)

    return stock



def main() -> int:
    out_path = REPO_ROOT / "examples/restoration-of-grado/data/characters.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = build_characters_document(REPO_ROOT)
    out_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OK: wrote {out_path} ({len(doc['characters'])} characters)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
