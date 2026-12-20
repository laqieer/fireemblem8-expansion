"""Regression tests for Restoration of Grado balance, Jagen tuning, early economy,
recruitment clarity, and Support partner roster alignment (Issue #568 / TC-GRADO-BALANCE-001).
"""

from __future__ import annotations

import json
import re
import shutil
import struct
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
GRADO_ROOT = REPO_ROOT / "examples/restoration-of-grado"
PRIMARY_ROM = REPO_ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.gba"
PRIMARY_ELF = REPO_ROOT / "build/projects/restoration-of-grado/primary/release/aapcs/fireemblem8.elf"

WEXP_VALUES: dict[str, int] = {
    "WPN_EXP_0": 0,
    "WPN_EXP_E": 1,
    "WPN_EXP_D": 31,
    "WPN_EXP_C": 71,
    "WPN_EXP_B": 121,
    "WPN_EXP_A": 181,
    "WPN_EXP_S": 251,
}

CHARACTER_NUMERIC_IDS: dict[str, int] = {
    "CHARACTER_GILLIAM": 0x03,
    "CHARACTER_FRANZ": 0x04,
    "CHARACTER_MOULDER": 0x05,
    "CHARACTER_VANESSA": 0x06,
    "CHARACTER_ROSS": 0x07,
    "CHARACTER_NEIMI": 0x08,
    "CHARACTER_COLM": 0x09,
    "CHARACTER_GARCIA": 0x0A,
    "CHARACTER_INNES": 0x0B,
    "CHARACTER_NATASHA": 0x0D,
    "CHARACTER_CORMAG": 0x0E,
    "CHARACTER_FORDE": 0x10,
    "CHARACTER_KYLE": 0x11,
    "CHARACTER_AMELIA": 0x12,
    "CHARACTER_ARTUR": 0x13,
    "CHARACTER_GERIK": 0x14,
    "CHARACTER_TETHYS": 0x15,
    "CHARACTER_MARISA": 0x16,
    "CHARACTER_SALEH": 0x17,
    "CHARACTER_EWAN": 0x18,
    "CHARACTER_LARACHEL": 0x19,
    "CHARACTER_DOZLA": 0x1A,
    "CHARACTER_DUESSEL": 0x1D,
    "CHARACTER_KNOLL": 0x1F,
    "CHARACTER_SYRENE": 0x21,
    "CHARACTER_TANA": 0x22,
}

NON_GRADO_VANILLA_CHARS: frozenset[str] = frozenset({
    "CHARACTER_EIRIKA",
    "CHARACTER_EPHRAIM",
    "CHARACTER_SETH",
    "CHARACTER_LUTE",
    "CHARACTER_JOSHUA",
    "CHARACTER_RENNAC",
    "CHARACTER_MYRRH",
})


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _effective_stats(char_row: dict, class_row: dict) -> dict[str, int]:
    cb = class_row.get("base", {})
    pb = char_row.get("base", {})
    out = {
        stat: int(cb.get(stat, 0)) + int(pb.get(stat, 0))
        for stat in ("hp", "pow", "skl", "spd", "def", "res", "con")
    }
    out["lck"] = int(pb.get("lck", 0))
    return out


def _autolevel_enemy(
    char_row: dict,
    class_row: dict,
    level: int,
    level_delta: int = 0,
) -> dict[str, int]:
    """Mirror FE8 UnitAutolevelCore / UnitAutolevelPenalty expected enemy stats."""
    cb = class_row["base"]
    pb = char_row.get("base", {})
    cg = class_row["growth"]
    base_lv = int(char_row.get("baseLevel", 1))
    eff_levels = max(0, (level - base_lv) + level_delta)
    stats: dict[str, int] = {}
    for stat in ("hp", "pow", "skl", "spd", "def", "res"):
        stats[stat] = int(cb.get(stat, 0)) + int(pb.get(stat, 0)) + (eff_levels * int(cg.get(stat, 0))) // 100
    stats["con"] = int(cb.get("con", 0)) + int(pb.get("con", 0))
    stats["lck"] = int(pb.get("lck", 0)) + (eff_levels * int(cg.get("lck", 0))) // 100
    return stats


def _wt_bonus(atk_type: str, def_type: str) -> tuple[int, int]:
    if (atk_type, def_type) in (
        ("ITYPE_SWORD", "ITYPE_AXE"),
        ("ITYPE_AXE", "ITYPE_LANCE"),
        ("ITYPE_LANCE", "ITYPE_SWORD"),
    ):
        return (1, 15)
    if (def_type, atk_type) in (
        ("ITYPE_SWORD", "ITYPE_AXE"),
        ("ITYPE_AXE", "ITYPE_LANCE"),
        ("ITYPE_LANCE", "ITYPE_SWORD"),
    ):
        return (-1, -15)
    return (0, 0)


def _eval_combat(
    atk: dict[str, int],
    atk_wpn: dict,
    dfd: dict[str, int],
    dfd_wpn: dict,
    *,
    dfd_terr_def: int = 0,
    dfd_terr_avo: int = 0,
) -> dict[str, int]:
    wt_atk, wt_hit = _wt_bonus(atk_wpn["weaponType"], dfd_wpn["weaponType"])
    a_as = atk["spd"] - max(0, int(atk_wpn["weight"]) - atk["con"])
    d_as = dfd["spd"] - max(0, int(dfd_wpn["weight"]) - dfd["con"])
    a_dmg = max(0, atk["pow"] + int(atk_wpn["might"]) + wt_atk - (dfd["def"] + dfd_terr_def))
    d_dmg = max(0, dfd["pow"] + int(dfd_wpn["might"]) - wt_atk - atk["def"])
    a_hit = max(
        0,
        min(
            100,
            int(atk_wpn["hit"]) + atk["skl"] * 2 + atk["lck"] // 2 + wt_hit
            - (d_as * 2 + dfd["lck"] + dfd_terr_avo),
        ),
    )
    a_hits = 2 if a_as - d_as >= 4 else 1
    d_hits = 2 if d_as - a_as >= 4 else 1
    rem_hp = max(0, dfd["hp"] - a_dmg * a_hits)
    return {
        "atk_as": a_as,
        "dfd_as": d_as,
        "atk_dmg": a_dmg,
        "atk_hits": a_hits,
        "atk_hit": a_hit,
        "dfd_dmg": d_dmg,
        "dfd_hits": d_hits,
        "rem_hp": rem_hp,
    }


def _extract_unit_items(c_source: str, array_name: str, char_macro: str) -> list[str]:
    arr_m = re.search(
        rf"struct UnitDefinition\s+{re.escape(array_name)}\[\]\s*=\s*\{{(.*?)\n\}};",
        c_source,
        re.S,
    )
    if arr_m is None:
        raise AssertionError(f"missing UnitDefinition array {array_name}")
    for blk in re.findall(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", arr_m.group(1)):
        if re.search(rf"\.charIndex\s*=\s*{re.escape(char_macro)}\b", blk):
            im = re.search(r"\.items\s*=\s*\{([^}]*)\}", blk)
            if im is None:
                return []
            return re.findall(r"\bITEM_[A-Z0-9_]+\b", im.group(1))
    raise AssertionError(f"{char_macro} not found in {array_name}")


class GradoBalanceAndSupportsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.grado_chars_doc = _load_json(GRADO_ROOT / "data/characters.json")
        cls.grado_chars = {
            row["character"]: row
            for row in cls.grado_chars_doc["characters"]
            if "character" in row
        }
        cls.grado_chars_by_cid = {
            row["characterId"]: row
            for row in cls.grado_chars_doc["characters"]
            if "characterId" in row
        }
        cls.classes = {
            row["class"]: row
            for row in _load_json(REPO_ROOT / "src/data/classes.json")["classes"]
        }
        cls.items = {
            row["item"]: row
            for row in _load_json(REPO_ROOT / "src/data/items.json")["items"]
        }
        cls.grado_supports_doc = _load_json(GRADO_ROOT / "data/supports.json")
        cls.vanilla_supports_doc = _load_json(REPO_ROOT / "src/data/supports.json")
        cls.vanilla_chars = {
            row["character"]: row
            for row in _load_json(REPO_ROOT / "src/data/characters.json")["characters"]
            if "character" in row
        }

    def test_amelia_early_viability_stats_rank_inventory_and_easy_combat(self) -> None:
        amelia_row = self.grado_chars["CHARACTER_AMELIA"]
        amelia_cls = self.classes[amelia_row["defaultClass"]]
        stats = _effective_stats(amelia_row, amelia_cls)

        self.assertEqual(amelia_row["defaultClass"], "CLASS_RECRUIT")
        self.assertEqual(amelia_row["baseLevel"], 1)
        self.assertIn("CA_LORD", amelia_row.get("attributes", []))
        self.assertGreaterEqual(stats["hp"], 20)
        self.assertGreaterEqual(stats["pow"], 7)
        self.assertGreaterEqual(stats["skl"], 7)
        self.assertGreaterEqual(stats["spd"], 8)
        self.assertGreaterEqual(stats["lck"], 8)
        self.assertGreaterEqual(stats["def"], 5)
        self.assertGreaterEqual(stats["res"], 4)
        self.assertGreaterEqual(stats["con"], 7)

        lance_rank = amelia_row.get("baseRanks", {}).get("ITYPE_LANCE", "WPN_EXP_0")
        self.assertGreaterEqual(
            WEXP_VALUES[lance_rank],
            WEXP_VALUES["WPN_EXP_D"],
            "Amelia must start at Lance rank >= D to wield Heavy Spear in CH-02",
        )

        growth = amelia_row["growth"]
        self.assertGreaterEqual(growth["hp"], 65)
        self.assertGreaterEqual(growth["pow"], 40)
        self.assertGreaterEqual(growth["skl"], 45)
        self.assertGreaterEqual(growth["spd"], 50)
        self.assertGreaterEqual(growth["def"], 30)
        self.assertGreaterEqual(growth["res"], 20)
        self.assertGreaterEqual(growth["lck"], 50)

        # CH-00..CH-05 starting/fallback inventories include Slim Lance (slot 0) + Javelin + Vulnerary.
        for ch_file, arr_name in (
            ("ch00_events.c", "sGradoCh00PlayerUnits"),
            ("ch01_events.c", "sGradoCh01InitialPlayerUnits"),
            ("ch02_events.c", "sGradoCh02InitialPlayerUnits"),
            ("ch03_events.c", "sGradoCh03FallbackParty"),
            ("ch04_events.c", "sGradoCh04FallbackParty"),
            ("ch05_events.c", "sGradoCh05FallbackPlayer"),
        ):
            src = (GRADO_ROOT / "src" / ch_file).read_text(encoding="utf-8")
            inv = _extract_unit_items(src, arr_name, "GRADO_CHAR_AMELIA")
            self.assertEqual(inv[0], "ITEM_LANCE_SLIM", f"{ch_file}:{arr_name} slot 0 must be Slim Lance")
            self.assertIn("ITEM_LANCE_JAVELIN", inv, f"{ch_file}:{arr_name} must include Javelin")
            self.assertIn("ITEM_VULNERARY", inv, f"{ch_file}:{arr_name} must include Vulnerary")
            if ch_file == "ch00_events.c":
                self.assertLessEqual(
                    len(inv),
                    3,
                    "CH-00 Amelia must leave 2 inventory slots free for Boss drop + Cortege Elixir",
                )

        # Zero AS penalty with Slim Lance (Wt 4 <= Con 7).
        slim = self.items["ITEM_LANCE_SLIM"]
        self.assertLessEqual(int(slim["weight"]), stats["con"])

        # Real CH-00 Easy Fighter Lv1 & Lv2 combat (using real CHARACTER_BANDIT_CH5 row).
        raider_row = self.grado_chars["CHARACTER_BANDIT_CH5"]
        self.assertEqual(
            raider_row.get("base", {}),
            {},
            "CH-00 generic raider slot CHARACTER_BANDIT_CH5 must not retain stale vanilla +2-all-stats",
        )
        for lv in (1, 2):
            foe = _autolevel_enemy(raider_row, self.classes["CLASS_FIGHTER"], lv, level_delta=-2)
            res = _eval_combat(stats, slim, foe, self.items["ITEM_AXE_IRON"])
            self.assertEqual(res["atk_as"], stats["spd"], "Slim Lance must incur zero AS penalty")
            self.assertEqual(res["atk_hits"], 2, f"Amelia must double CH-00 Easy Lv{lv} Fighter with Slim Lance")
            self.assertEqual(res["dfd_hits"], 1, f"CH-00 Easy Lv{lv} Fighter must not double Amelia")
            self.assertGreaterEqual(res["atk_hit"], 75)
            self.assertGreaterEqual(res["atk_dmg"] * res["atk_hits"], 14)
            self.assertLess(res["dfd_dmg"] * 2, stats["hp"], "Amelia must survive at least 2 hits on Easy")

        # Heavy Spear usability & 2-hit lethality on CH-02 Boss Drus (Throne Def 14+3=17, HP 34).
        heavy_spear = self.items["ITEM_LANCE_HEAVYSPEAR"]
        drus_stats = _effective_stats(
            self.grado_chars["CHARACTER_BREGUET"],
            self.classes[self.grado_chars["CHARACTER_BREGUET"]["defaultClass"]],
        )
        eff_dmg = max(0, stats["pow"] + int(heavy_spear["might"]) * 3 - (drus_stats["def"] + 3))
        self.assertGreaterEqual(eff_dmg, 17, "Lv1 Amelia with Heavy Spear must 2-shot CH-02 Boss Drus")

    def test_duessel_jagen_tuning_steel_sword_chip_and_tankiness(self) -> None:
        duessel_row = self.grado_chars["CHARACTER_DUESSEL"]
        duessel_stats = _effective_stats(duessel_row, self.classes[duessel_row["defaultClass"]])

        self.assertGreaterEqual(duessel_stats["hp"], 40)
        self.assertGreaterEqual(duessel_stats["def"], 17)
        self.assertGreaterEqual(duessel_stats["res"], 10)
        self.assertGreaterEqual(duessel_stats["con"], 15)
        self.assertLessEqual(duessel_stats["pow"], 13, "Duessel base Str must be tuned for non-OHKO early chip")
        self.assertLessEqual(duessel_stats["spd"], 8, "Duessel base Spd must not double early CH-00/CH-01 soldiers")

        ch00_src = (GRADO_ROOT / "src/ch00_events.c").read_text(encoding="utf-8")
        du_inv = _extract_unit_items(ch00_src, "sGradoCh00PlayerUnits", "GRADO_CHAR_DUESSEL")
        self.assertEqual(du_inv[0], "ITEM_SWORD_STEEL", "Duessel slot 0 must be Steel Sword for Jagen chip")
        self.assertTrue(
            "ITEM_LANCE_IRON" in du_inv or "ITEM_LANCE_SILVER" in du_inv,
            "Duessel must carry a Lance for weapon-triangle coverage",
        )
        self.assertTrue(
            "ITEM_AXE_STEEL" in du_inv or "ITEM_AXE_IRON" in du_inv,
            "Duessel must carry an Axe for weapon-triangle coverage",
        )
        self.assertIn("ITEM_VULNERARY", du_inv, "Duessel should retain Vulnerary self-healing")

        steel_sword = self.items["ITEM_SWORD_STEEL"]
        raider_row = self.grado_chars["CHARACTER_BANDIT_CH5"]
        brigand_row = self.grado_chars_by_cid[0x88]
        deserter_row = self.grado_chars_by_cid[0x89]

        early_soldiers = [
            ("CH-00 Easy Fighter Lv1", raider_row, "CLASS_FIGHTER", 1, -2, "ITEM_AXE_IRON"),
            ("CH-00 Easy Fighter Lv2", raider_row, "CLASS_FIGHTER", 2, -2, "ITEM_AXE_IRON"),
            ("CH-00 Normal Fighter Lv3", raider_row, "CLASS_FIGHTER", 3, 0, "ITEM_AXE_IRON"),
            ("CH-00 Normal Fighter Lv4", raider_row, "CLASS_FIGHTER", 4, 0, "ITEM_AXE_IRON"),
            ("CH-00 Hard Fighter Lv3", raider_row, "CLASS_FIGHTER", 3, 2, "ITEM_AXE_IRON"),
            ("CH-01 Normal Brigand Lv5", brigand_row, "CLASS_BRIGAND", 5, 0, "ITEM_AXE_IRON"),
            ("CH-01 Normal Mercenary Lv5", deserter_row, "CLASS_MERCENARY", 5, 0, "ITEM_SWORD_IRON"),
        ]
        for label, crow, cls_name, lv, delta, wpn_name in early_soldiers:
            foe = _autolevel_enemy(crow, self.classes[cls_name], lv, level_delta=delta)
            res = _eval_combat(duessel_stats, steel_sword, foe, self.items[wpn_name])
            self.assertEqual(res["atk_hits"], 1, f"Jagen Duessel must not double {label}")
            self.assertGreater(
                res["rem_hp"],
                0,
                f"Jagen Duessel with Steel Sword must leave {label} alive for Amelia/allies (got rem_hp={res['rem_hp']})",
            )
            self.assertLessEqual(
                res["rem_hp"],
                9,
                f"Jagen Duessel with Steel Sword should chip {label} cleanly into kill range (got rem_hp={res['rem_hp']})",
            )
            self.assertEqual(res["dfd_dmg"], 0, f"Tanky Duessel should absorb {label} hits at 0 damage")

        # Emergency boss-killer check on CH-02 Boss Drus (Throne Def 17, heal 3/turn).
        drus_stats = _effective_stats(
            self.grado_chars["CHARACTER_BREGUET"],
            self.classes[self.grado_chars["CHARACTER_BREGUET"]["defaultClass"]],
        )
        vs_drus_axe = _eval_combat(
            duessel_stats, self.items["ITEM_AXE_STEEL"], drus_stats, self.items["ITEM_LANCE_STEEL"], dfd_terr_def=3
        )
        self.assertGreater(vs_drus_axe["atk_dmg"], drus_stats["hp"] // 10)

    def test_ch00_starting_funds_early_economy_and_ch02_ch03_recruitment_triggers(self) -> None:
        ch00_src = (GRADO_ROOT / "src/ch00_events.c").read_text(encoding="utf-8")
        gold_m = re.search(r"gPlaySt\.partyGoldAmount\s*=\s*(\d+)\s*;", ch00_src)
        self.assertIsNotNone(gold_m, "CH-00 must initialize gPlaySt.partyGoldAmount explicitly")
        start_gold = int(gold_m.group(1))
        self.assertGreaterEqual(start_gold, 1000, "CH-00 starting treasury must be >= 1000G")
        self.assertEqual(start_gold, 1500)

        # CH-02 Odo & Perrin dual-recruiter Talk triggers (Amelia OR Duessel).
        ch02_src = (GRADO_ROOT / "src/ch02_events.c").read_text(encoding="utf-8")
        for recruiter, target in (
            ("GRADO_CHAR_DUESSEL", "GRADO_CHAR_ODO"),
            ("GRADO_CHAR_AMELIA", "GRADO_CHAR_ODO"),
            ("GRADO_CHAR_AMELIA", "GRADO_CHAR_PERRIN"),
            ("GRADO_CHAR_DUESSEL", "GRADO_CHAR_PERRIN"),
        ):
            self.assertRegex(
                ch02_src,
                rf"CHAR\([^,]+,\s*EventScr_GradoCh02_Talk\w+,\s*{recruiter},\s*{target}\)",
                f"CH-02 missing Talk trigger {recruiter} -> {target}",
            )

        # CH-03 Kahn Talk triggers: BOTH Cormag AND Amelia can talk to Kahn (sharing EVFLAG_TMP(20)).
        ch03_src = (GRADO_ROOT / "src/ch03_events.c").read_text(encoding="utf-8")
        for recruiter in ("GRADO_CHAR_CORMAG", "GRADO_CHAR_AMELIA"):
            self.assertRegex(
                ch03_src,
                rf"CHAR\(EVFLAG_TMP\(20\),\s*EventScr_GradoCh03_TalkKahn,\s*{recruiter},\s*GRADO_CHAR_NPC_CH03_KAHN\)",
                f"CH-03 missing Kahn Talk trigger for {recruiter}",
            )

        # Trilingual in-chapter recruitment hints for CH-02 & CH-03.
        for locale, ch02_tok, ch03_tok in (
            ("en", "Odo & Perrin", "Kahn"),
            ("ja", "オドとペラン", "カーン"),
            ("zh-Hans", "奥多、佩兰", "卡恩"),
        ):
            cat = _load_json(GRADO_ROOT / f"text/catalog.{locale}.json")["strings"]
            self.assertIn(ch02_tok, cat["SCN-CH02-OPEN-01.PART4"])
            self.assertIn(ch03_tok, cat["SCN-CH03-OPEN-01.NARRATION"])

    def test_support_partner_roster_alignment_zero_vanilla_leaks(self) -> None:
        records = self.grado_supports_doc["records"]
        by_owner = {r["owner"]: r for r in records}
        playable_26 = set(CHARACTER_NUMERIC_IDS.keys())

        self.assertEqual(set(by_owner.keys()), playable_26)
        self.assertFalse(set(by_owner.keys()) & NON_GRADO_VANILLA_CHARS)

        # Amelia supports strictly early Grado cast (Duessel, Cormag, Natasha, Reva=ROSS, Perrin=FORDE),
        # with ZERO vanilla Franz / Neimi / Ewan entries!
        amelia_partners = by_owner["CHARACTER_AMELIA"]["characters"]
        self.assertEqual(
            amelia_partners,
            [
                "CHARACTER_DUESSEL",
                "CHARACTER_CORMAG",
                "CHARACTER_NATASHA",
                "CHARACTER_ROSS",
                "CHARACTER_FORDE",
            ],
        )
        for vanilla_only in ("CHARACTER_FRANZ", "CHARACTER_NEIMI", "CHARACTER_EWAN"):
            self.assertNotIn(vanilla_only, amelia_partners)

        # Negative control: vanilla FE8 supports.json DOES list Franz/Neimi/Ewan for Amelia,
        # proving the assertion above genuinely distinguishes Grado from vanilla.
        vanilla_amelia = next(
            r for r in self.vanilla_supports_doc["records"] if r["owner"] == "CHARACTER_AMELIA"
        )
        self.assertTrue({"CHARACTER_FRANZ", "CHARACTER_NEIMI", "CHARACTER_EWAN"} <= set(vanilla_amelia["characters"]))

        # Strict reciprocity across all 26 owners and 44 pairs (88 directed edges).
        edges: set[tuple[str, str]] = set()
        for owner, rec in by_owner.items():
            self.assertEqual(len(rec["characters"]), rec["supportCount"])
            self.assertEqual(len(rec["supportExpBase"]), rec["supportCount"])
            self.assertEqual(len(rec["supportExpGrowth"]), rec["supportCount"])
            for idx, partner in enumerate(rec["characters"]):
                self.assertIn(partner, playable_26)
                self.assertNotIn(partner, NON_GRADO_VANILLA_CHARS)
                self.assertNotEqual(partner, owner)
                back = by_owner[partner]
                self.assertIn(owner, back["characters"], f"asymmetric support {owner} -> {partner}")
                bidx = back["characters"].index(owner)
                self.assertEqual(back["supportExpBase"][bidx], rec["supportExpBase"][idx])
                self.assertEqual(back["supportExpGrowth"][bidx], rec["supportExpGrowth"][idx])
                edges.add(tuple(sorted((owner, partner))))
        self.assertEqual(len(edges), 44)

        # characters.json binds supportData strictly to those 26 owners (0 stale links on other 230 rows).
        char_sup_map = {
            row["character"]: row["supportData"]
            for row in self.grado_chars_doc["characters"]
            if row.get("supportData")
        }
        self.assertEqual(len(char_sup_map), 26)
        for owner, rec in by_owner.items():
            self.assertEqual(char_sup_map[owner], rec["symbol"])

        # grado_support_tables.inc matches the exact same 44 pairs for both talk list and paired endings.
        inc_src = (GRADO_ROOT / "providers/grado_support_tables.inc").read_text(encoding="utf-8")
        talk_sec = inc_src.split("#ifdef GRADO_EMIT_SUPPORT_TALK_LIST")[1].split("#endif")[0]
        talk_pairs = {
            tuple(sorted((m.group(1), m.group(2))))
            for m in re.finditer(r"\{\s*(CHARACTER_\w+),\s*(CHARACTER_\w+),", talk_sec)
        }
        self.assertEqual(talk_pairs, edges)

    def test_all_22_chapters_difficulty_scaling_and_default_fe8_untouched(self) -> None:
        ch_src = (GRADO_ROOT / "providers/chapterdata.c").read_text(encoding="utf-8")
        structs = re.findall(
            r"static const struct ROMChapterData (\w+)\s*=\s*\{(.*?)\n\};",
            ch_src,
            re.S,
        )
        self.assertEqual(len(structs), 22)
        for name, body in structs:
            em = int(re.search(r"\.easyModeLevelMalus\s*=\s*(\d+)", body).group(1))
            nm_m = re.search(r"\.normalModeLevelMalus\s*=\s*(\d+)", body)
            nm = int(nm_m.group(1)) if nm_m else 0
            hb = int(re.search(r"\.difficultModeLevelBonus\s*=\s*(\d+)", body).group(1))
            self.assertIn(em, (2, 3), f"{name}: easyModeLevelMalus={em} outside [2,3]")
            self.assertEqual(nm, 0, f"{name}: normalModeLevelMalus must be 0")
            self.assertIn(hb, (2, 3), f"{name}: difficultModeLevelBonus={hb} outside [2,3]")
            # Mid/late chapters without bespoke Easy enemy arrays get full -3 Easy malus.
            if name not in (
                "sGradoCh00ChapterData",
                "sGradoCh01ChapterData",
                "sGradoCh02ChapterData",
                "sGradoCh03ChapterData",
                "sGradoCh04ChapterData",
            ):
                self.assertEqual(em, 3, f"{name}: expected easyModeLevelMalus=3 for welcoming mid/late Easy")

        # Default vanilla FE8 Amelia & Duessel remain 100% untouched!
        van_amelia = _effective_stats(
            self.vanilla_chars["CHARACTER_AMELIA"],
            self.classes[self.vanilla_chars["CHARACTER_AMELIA"]["defaultClass"]],
        )
        van_duessel = _effective_stats(
            self.vanilla_chars["CHARACTER_DUESSEL"],
            self.classes[self.vanilla_chars["CHARACTER_DUESSEL"]["defaultClass"]],
        )
        self.assertEqual(van_amelia["hp"], 16)
        self.assertEqual(van_amelia["pow"], 4)
        self.assertEqual(van_duessel["pow"], 17)
        self.assertEqual(van_duessel["spd"], 12)

    def test_built_primary_rom_embeds_balanced_stats_and_grado_support_tables(self) -> None:
        if not (PRIMARY_ROM.is_file() and PRIMARY_ELF.is_file()):
            self.skipTest("primary Grado ROM/ELF not yet built in this host-only environment")
        nm = shutil.which("arm-none-eabi-nm")
        if not nm:
            self.skipTest("arm-none-eabi-nm unavailable")

        rom = PRIMARY_ROM.read_bytes()
        self.assertEqual(len(rom), 32 * 1024 * 1024)
        syms: dict[str, int] = {}
        for line in subprocess.check_output([nm, str(PRIMARY_ELF)], text=True).splitlines():
            parts = line.split()
            if len(parts) == 3:
                syms[parts[2]] = int(parts[0], 16)

        def read_rom(addr: int, size: int) -> bytes:
            off = addr - 0x08000000
            return rom[off : off + size]

        # Verify SupportData_Amelia binary bytes inside the linked 32 MiB ROM!
        sd_am = read_rom(syms["SupportData_Amelia"], 24)
        self.assertEqual(sd_am[21], 5)
        self.assertEqual(
            list(sd_am[:5]),
            [0x1D, 0x0E, 0x0D, 0x07, 0x10],  # Duessel, Cormag, Natasha, Reva(Ross), Perrin(Forde)
        )
        for bad_pid in (0x04, 0x08, 0x18):  # Franz, Neimi, Ewan
            self.assertNotIn(bad_pid, sd_am[:5])

        # Verify gCharacterData[AMELIA] and gCharacterData[DUESSEL] linked binary bytes!
        gchar = syms["gCharacterData"]
        am_row = read_rom(gchar + (0x12 - 1) * 52, 52)
        am_bases = struct.unpack_from("<8b", am_row, 12)  # hp,pow,skl,spd,def,res,lck,con
        am_ranks = struct.unpack_from("<8B", am_row, 20)
        am_growths = struct.unpack_from("<7B", am_row, 28)
        _am_attrs, am_psup = struct.unpack_from("<II", am_row, 40)
        self.assertEqual(am_bases, (7, 4, 7, 7, 5, 3, 8, 1))
        self.assertEqual(am_ranks[1], 31)  # ITYPE_LANCE == WPN_EXP_D
        self.assertEqual(am_growths, (70, 45, 50, 55, 35, 25, 55))
        self.assertEqual(am_psup, syms["SupportData_Amelia"])

        du_row = read_rom(gchar + (0x1D - 1) * 52, 52)
        du_bases = struct.unpack_from("<8b", du_row, 12)
        _du_attrs, du_psup = struct.unpack_from("<II", du_row, 40)
        self.assertEqual(du_bases, (19, 4, 8, 1, 6, 7, 8, 2))
        self.assertEqual(du_psup, syms["SupportData_Duessel"])

        # Verify ALL 256 gCharacterData rows: strictly 26 Grado playable characters have non-NULL pSupportData.
        expected_pids = set(CHARACTER_NUMERIC_IDS.values())
        linked_non_null: set[int] = set()
        for pid in range(1, 257):
            row = read_rom(gchar + (pid - 1) * 52, 52)
            _attrs, psup = struct.unpack_from("<II", row, 40)
            if psup != 0:
                linked_non_null.add(pid)
        self.assertEqual(linked_non_null, expected_pids)


if __name__ == "__main__":
    unittest.main()
