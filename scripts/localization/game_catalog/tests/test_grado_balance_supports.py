"""Regression tests for Restoration of Grado balance, Jagen tuning, early economy,
recruitment clarity, and Support partner roster alignment (Issue #568 / TC-GRADO-BALANCE-001).
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import struct
import subprocess
import unittest
from collections.abc import Mapping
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

NON_GRADO_VANILLA_CHAR_IDS: dict[str, int] = {
    "CHARACTER_EIRIKA": 0x01,
    "CHARACTER_SETH": 0x02,
    "CHARACTER_LUTE": 0x0C,
    "CHARACTER_EPHRAIM": 0x0F,
    "CHARACTER_RENNAC": 0x1B,
    "CHARACTER_JOSHUA": 0x1C,
    "CHARACTER_MYRRH": 0x20,
}

NON_GRADO_VANILLA_CHARS: frozenset[str] = frozenset(NON_GRADO_VANILLA_CHAR_IDS.keys())
ROM_BASE_ADDR = 0x08000000
CHARACTER_ROW_STRIDE = 52
SUPPORT_DATA_SIZE = 22
UNIT_SUPPORT_MAX_COUNT = 7


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _effective_stats(char_row: dict, class_row: dict) -> dict[str, int]:
    cb = class_row.get("base", {})
    pb = char_row.get("base", {})
    out = {
        stat: int(cb.get(stat, 0)) + int(pb.get(stat, 0))
        for stat in ("hp", "pow", "skl", "spd", "def", "res", "con")
    }
    out["lck"] = int(pb.get("lck", 0))
    return out


def audit_rom_support_tables(
    rom: bytes | bytearray,
    syms: Mapping[str, int],
    supports_doc: dict,
) -> dict[str, int]:
    """Decode and verify ALL 256 gCharacterData rows and ALL 26 linked SupportData tables
    (pointer identity, partner IDs, supportExpBase, supportExpGrowth, supportCount, zero-padding,
    absence of vanilla non-Grado partner IDs, and exact 44 reciprocal pairs) against supports.json.
    """
    if "gCharacterData" not in syms:
        raise AssertionError("missing gCharacterData symbol")
    gchar = syms["gCharacterData"]

    def read_rom(addr: int, size: int) -> bytes:
        off = addr - ROM_BASE_ADDR
        if off < 0 or off + size > len(rom):
            raise AssertionError(f"ROM address 0x{addr:08X} (+{size}) out of range")
        return bytes(rom[off : off + size])

    records = supports_doc["records"]
    by_pid: dict[int, dict] = {}
    for rec in records:
        owner = rec["owner"]
        if owner not in CHARACTER_NUMERIC_IDS:
            raise AssertionError(f"unexpected support owner {owner}")
        by_pid[CHARACTER_NUMERIC_IDS[owner]] = rec
    expected_pids = set(CHARACTER_NUMERIC_IDS.values())
    if set(by_pid.keys()) != expected_pids:
        raise AssertionError(f"supports.json owners mismatch: got {len(by_pid)}, expected {len(expected_pids)}")

    bad_vanilla_pids = set(NON_GRADO_VANILLA_CHAR_IDS.values())
    decoded_by_pid: dict[int, tuple[list[int], list[int], list[int]]] = {}

    for pid in range(1, 257):
        row = read_rom(gchar + (pid - 1) * CHARACTER_ROW_STRIDE, CHARACTER_ROW_STRIDE)
        _attrs, psup = struct.unpack_from("<II", row, 40)
        if pid not in by_pid:
            if psup != 0:
                raise AssertionError(
                    f"non-playable character row pid=0x{pid:02X} has non-NULL pSupportData=0x{psup:08X}"
                )
            continue

        rec = by_pid[pid]
        owner = rec["owner"]
        sym_name = rec["symbol"]
        if sym_name not in syms:
            raise AssertionError(f"missing ELF symbol {sym_name} for {owner}")
        expected_addr = syms[sym_name]
        if psup != expected_addr:
            raise AssertionError(
                f"{owner} (pid=0x{pid:02X}) pSupportData=0x{psup:08X} != {sym_name} (0x{expected_addr:08X})"
            )

        raw = read_rom(psup, SUPPORT_DATA_SIZE)
        chars_raw = list(raw[0:7])
        base_raw = list(raw[7:14])
        growth_raw = list(raw[14:21])
        count_raw = raw[21]

        exp_count = int(rec["supportCount"])
        exp_chars = [CHARACTER_NUMERIC_IDS[c] for c in rec["characters"]]
        exp_base = [int(v) for v in rec["supportExpBase"]]
        exp_growth = [int(v) for v in rec["supportExpGrowth"]]

        if count_raw != exp_count:
            raise AssertionError(f"{owner}: decoded supportCount={count_raw} != expected {exp_count}")
        pad = [0] * (UNIT_SUPPORT_MAX_COUNT - exp_count)
        if chars_raw != exp_chars + pad:
            raise AssertionError(
                f"{owner}: decoded characters={chars_raw} != expected {exp_chars + pad}"
            )
        if base_raw != exp_base + pad:
            raise AssertionError(
                f"{owner}: decoded supportExpBase={base_raw} != expected {exp_base + pad}"
            )
        if growth_raw != exp_growth + pad:
            raise AssertionError(
                f"{owner}: decoded supportExpGrowth={growth_raw} != expected {exp_growth + pad}"
            )
        for partner_pid in chars_raw[:count_raw]:
            if partner_pid in bad_vanilla_pids or partner_pid not in expected_pids:
                raise AssertionError(
                    f"{owner}: decoded invalid/vanilla partner pid=0x{partner_pid:02X}"
                )
        decoded_by_pid[pid] = (chars_raw[:count_raw], base_raw[:count_raw], growth_raw[:count_raw])

    # Verify strict reciprocity across all 26 decoded binary tables (44 pairs / 88 directed edges).
    edges: set[tuple[int, int]] = set()
    for pid, (partners, bases, growths) in decoded_by_pid.items():
        for idx, partner_pid in enumerate(partners):
            if partner_pid == pid:
                raise AssertionError(f"pid=0x{pid:02X} has self-support")
            p_partners, p_bases, p_growths = decoded_by_pid[partner_pid]
            if pid not in p_partners:
                raise AssertionError(
                    f"asymmetric binary support edge 0x{pid:02X} -> 0x{partner_pid:02X}"
                )
            bidx = p_partners.index(pid)
            if p_bases[bidx] != bases[idx] or p_growths[bidx] != growths[idx]:
                raise AssertionError(
                    f"mismatched binary support EXP for pair (0x{pid:02X}, 0x{partner_pid:02X})"
                )
            edges.add((min(pid, partner_pid), max(pid, partner_pid)))

    if len(edges) != 44:
        raise AssertionError(f"expected 44 binary reciprocal support pairs, got {len(edges)}")
    return {"owners_verified": len(decoded_by_pid), "reciprocal_pairs": len(edges)}


def _build_synthetic_support_rom(supports_doc: dict) -> tuple[bytearray, dict[str, int]]:
    """Construct a minimal little-endian ROM buffer containing gCharacterData[256] and all 26
    SupportData_* tables from supports.json for host-only audit and corruption negative controls."""
    gchar_off = 0x100
    tables_off = gchar_off + 256 * CHARACTER_ROW_STRIDE + 0x40
    total_size = tables_off + len(supports_doc["records"]) * 24 + 0x40
    buf = bytearray(total_size)
    syms: dict[str, int] = {"gCharacterData": ROM_BASE_ADDR + gchar_off}

    for idx, rec in enumerate(supports_doc["records"]):
        off = tables_off + idx * 24
        addr = ROM_BASE_ADDR + off
        syms[rec["symbol"]] = addr
        pid = CHARACTER_NUMERIC_IDS[rec["owner"]]
        struct.pack_into("<I", buf, gchar_off + (pid - 1) * CHARACTER_ROW_STRIDE + 44, addr)

        cnt = int(rec["supportCount"])
        chars = [CHARACTER_NUMERIC_IDS[c] for c in rec["characters"]] + [0] * (7 - cnt)
        bases = [int(v) for v in rec["supportExpBase"]] + [0] * (7 - cnt)
        growths = [int(v) for v in rec["supportExpGrowth"]] + [0] * (7 - cnt)
        buf[off : off + 7] = bytes(chars)
        buf[off + 7 : off + 14] = bytes(bases)
        buf[off + 14 : off + 21] = bytes(growths)
        buf[off + 21] = cnt
    return buf, syms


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
        cls.m9_verifier = _load_module(
            "grado_verify_m9_slice_for_balance",
            "examples/restoration-of-grado/m9/verify_m9_slice.py",
        )
        cls.m9_native = cls.m9_verifier.check_native(REPO_ROOT)
        cls.native_balance = cls.m9_native["balance_early_combat"]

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

        # Real CH-00 Easy Fighter Lv1 & Lv2 combat via seeded Grado_LoadUnitWithDifficulty +
        # real compiled src/bmbattle.c ComputeProductionBattleStats (64 real InitRN seeds).
        raider_row = self.grado_chars["CHARACTER_BANDIT_CH5"]
        self.assertEqual(
            raider_row.get("base", {}),
            {},
            "CH-00 generic raider slot CHARACTER_BANDIT_CH5 must not retain stale vanilla +2-all-stats",
        )
        self.assertEqual(self.native_balance["seeds_tested"], 64)
        am_easy = self.native_balance["amelia_ch00_easy"]
        self.assertTrue(am_easy["zero_as_penalty"], "Slim Lance must incur zero AS penalty")
        self.assertTrue(am_easy["always_doubles"], "Amelia must double CH-00 Easy Fighters across all seeds")
        self.assertTrue(am_easy["never_doubled"], "CH-00 Easy Fighters must never double Amelia")
        self.assertGreaterEqual(am_easy["min_hit_pct"], 75)
        self.assertGreaterEqual(am_easy["min_double_dmg"], 14)
        self.assertLess(am_easy["max_counter_dmg"] * 2, stats["hp"], "Amelia must survive >= 2 hits on Easy")

        # Real CH-02 Normal Throne Boss Drus combat & turn sequences (src/bmbattle.c::BattleGenerateReal
        # + real CH-02 Throne terrain Def +3 and Enemy Phase start-of-turn +3 HP recovery):
        # 1) Unassisted Lv1 Amelia with Heavy Spear (AS 1 vs Drus AS 5) deals 17 dmg but is doubled
        #    and killed by Drus's counters, and Drus's +3 HP throne heal leaves him at 20 > 17 HP.
        # 2) Assisted team sequences on CH-02's real sole range-1 attack tile (14,2) (since
        #    (13,1) and (15,1) are walls): Odo Heavy Spear at (14,2) -> Perrin at (13,2) legal
        #    adjacent Trade + mounted Rescue (Aid 15 >= Con 15) vacating (14,2) -> Amelia steps
        #    onto (14,2), adjacent Trades Heavy Spear, and kills Drus same-phase; OR 2 full PP+EP
        #    cycles of Duessel Steel Axe chip on (14,2) (+6 HP throne regen + 2 Drus AI_A_03 EP
        #    attacks/counters -> Drus 12 HP, Duessel 24 HP) -> Turn-3 Duessel step-aside to (13,2)
        #    -> Amelia finishes on (14,2) at 0 counter damage.
        drus = self.native_balance["ch02_drus_throne_combat"]
        self.assertEqual(drus["throne_def_bonus"], 3)
        self.assertEqual(drus["throne_heal_per_turn"], 3)
        self.assertEqual(drus["amelia_heavy_spear_as"], 1)
        self.assertEqual(drus["drus_as"], 5)
        self.assertEqual(drus["amelia_single_dmg"], 17)
        self.assertTrue(drus["unassisted_amelia_killed_by_counters"])
        self.assertTrue(drus["throne_heal_survives_second_unassisted_hit"])
        self.assertTrue(drus["odo_then_amelia_same_phase_killed"])
        self.assertTrue(drus["odo_relay_adjacent_verified"])
        self.assertGreater(drus["odo_end_hp"], 0)
        self.assertEqual(drus["amelia_end_hp_odo_combo"], stats["hp"])
        self.assertEqual(drus["duessel_chip_turns"], 2)
        self.assertEqual(drus["duessel_enemy_phase_attacks"], 2)
        self.assertEqual(drus["duessel_throne_healed_total"], 6)
        self.assertEqual(drus["duessel_end_hp"], 24)
        self.assertTrue(drus["duessel_then_amelia_killed"])
        self.assertEqual(drus["amelia_end_hp_duessel_combo"], stats["hp"])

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

        # Real seeded Grado_LoadUnitWithDifficulty (64 seeds, real GetAutoleveledStatIncrease /
        # GetStatIncrease randomized rounding) + real src/bmbattle.c ComputeProductionBattleStats!
        chip = self.native_balance["duessel_steel_sword_chip"]
        self.assertEqual(self.native_balance["seeds_tested"], 64)
        # Prove real FE8 randomized rounding occurred (CH-00 Normal Lv3 Fighter rolls both 21 and 22 HP).
        self.assertEqual(chip["ch00_normal_lv3_fighter"]["min_hp"], 21)
        self.assertEqual(chip["ch00_normal_lv3_fighter"]["max_hp"], 22)

        for key in (
            "ch00_easy_lv1_fighter",
            "ch00_easy_lv2_fighter",
            "ch00_normal_lv3_fighter",
            "ch00_normal_lv4_fighter",
            "ch00_hard_lv3_fighter",
            "ch01_normal_lv5_brigand",
            "ch01_normal_lv5_mercenary",
        ):
            row = chip[key]
            self.assertEqual(row["max_atk_hits"], 1, f"Jagen Duessel must not double {key}")
            self.assertGreater(
                row["min_rem_hp"],
                0,
                f"Jagen Duessel with Steel Sword must never OHKO {key} across seeded rolls ({row})",
            )
            self.assertLessEqual(
                row["max_rem_hp"],
                9,
                f"Jagen Duessel with Steel Sword should chip {key} cleanly into kill range ({row})",
            )
            self.assertEqual(row["max_counter_dmg"], 0, f"Tanky Duessel should absorb {key} hits at 0 damage")

        # Emergency boss-killer check on CH-02 Boss Drus (validated in real multi-turn Throne sequence).
        drus = self.native_balance["ch02_drus_throne_combat"]
        self.assertGreater(drus["duessel_chip_turns"], 0)
        self.assertGreater(drus["duessel_throne_healed_total"], 0)
        self.assertTrue(drus["duessel_then_amelia_killed"])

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

        # CH-03 Kahn Talk triggers: Cormag & Amelia each invoke their OWN recruiter-specific
        # dialogue branch sharing EVFLAG_TMP(20), so Amelia never plays Cormag's dialogue!
        ch03_src = (GRADO_ROOT / "src/ch03_events.c").read_text(encoding="utf-8")
        self.assertRegex(
            ch03_src,
            r"CHAR\(EVFLAG_TMP\(20\),\s*EventScr_GradoCh03_TalkKahn,\s*GRADO_CHAR_CORMAG,\s*GRADO_CHAR_NPC_CH03_KAHN\)",
        )
        self.assertRegex(
            ch03_src,
            r"CHAR\(EVFLAG_TMP\(20\),\s*EventScr_GradoCh03_TalkKahnByAmelia,\s*GRADO_CHAR_AMELIA,\s*GRADO_CHAR_NPC_CH03_KAHN\)",
        )
        self.assertIn("TEXTSHOW(GRADO_MSG_SCN_CH03_TALK_KAHN)", ch03_src)
        self.assertIn("TEXTSHOW(GRADO_MSG_SCN_CH03_TALK_KAHN_AMELIA)", ch03_src)

        # Trilingual in-chapter recruitment hints AND recruiter-specific CH-03 Kahn dialogue payloads.
        for locale, ch02_tok, ch03_tok, glen_tok in (
            ("en", "Odo & Perrin", "Kahn", "Glen"),
            ("ja", "オドとペラン", "カーン", "グレン"),
            ("zh-Hans", "奥多、佩兰", "卡恩", "格伦"),
        ):
            cat = _load_json(GRADO_ROOT / f"text/catalog.{locale}.json")["strings"]
            self.assertIn(ch02_tok, cat["SCN-CH02-OPEN-01.PART4"])
            self.assertIn(ch03_tok, cat["SCN-CH03-OPEN-01.NARRATION"])
            cormag_kahn = cat["SCN-CH03-TALK-KAHN"]
            amelia_kahn = cat["SCN-CH03-TALK-KAHN.AMELIA"]
            self.assertIn("[FID_GradoKahn]", cormag_kahn)
            self.assertIn("[FID_Cormag]", cormag_kahn)
            self.assertIn("[FID_GradoKahn]", amelia_kahn)
            self.assertIn("[FID_Amelia]", amelia_kahn)
            self.assertNotIn("[FID_Cormag]", amelia_kahn)
            self.assertNotIn(glen_tok, amelia_kahn)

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

    def test_rom_support_table_audit_verifies_all_26_owners_and_rejects_non_amelia_corruption(self) -> None:
        buf, syms = _build_synthetic_support_rom(self.grado_supports_doc)
        summary = audit_rom_support_tables(buf, syms, self.grado_supports_doc)
        self.assertEqual(summary, {"owners_verified": 26, "reciprocal_pairs": 44})

        gchar_off = syms["gCharacterData"] - ROM_BASE_ADDR

        # Negative control 1: non-Amelia owner points to the wrong SupportData_* table.
        bad_ptr = bytearray(buf)
        duessel_pid = CHARACTER_NUMERIC_IDS["CHARACTER_DUESSEL"]
        struct.pack_into(
            "<I",
            bad_ptr,
            gchar_off + (duessel_pid - 1) * CHARACTER_ROW_STRIDE + 44,
            syms["SupportData_Cormag"],
        )
        with self.assertRaisesRegex(AssertionError, "CHARACTER_DUESSEL.*pSupportData"):
            audit_rom_support_tables(bad_ptr, syms, self.grado_supports_doc)

        # Negative control 2: non-Amelia SupportData table corrupted with a vanilla non-Grado partner ID.
        bad_partner = bytearray(buf)
        cormag_off = syms["SupportData_Cormag"] - ROM_BASE_ADDR
        bad_partner[cormag_off + 0] = NON_GRADO_VANILLA_CHAR_IDS["CHARACTER_EIRIKA"]
        with self.assertRaisesRegex(AssertionError, "CHARACTER_CORMAG.*decoded characters"):
            audit_rom_support_tables(bad_partner, syms, self.grado_supports_doc)

        # Negative control 3: non-Amelia SupportData table corrupted in EXP growth / supportCount.
        bad_exp = bytearray(buf)
        knoll_off = syms["SupportData_Knoll"] - ROM_BASE_ADDR
        bad_exp[knoll_off + 14] ^= 0x05
        with self.assertRaisesRegex(AssertionError, "CHARACTER_KNOLL.*supportExpGrowth"):
            audit_rom_support_tables(bad_exp, syms, self.grado_supports_doc)

        bad_cnt = bytearray(buf)
        bad_cnt[knoll_off + 21] = 4
        with self.assertRaisesRegex(AssertionError, "CHARACTER_KNOLL.*supportCount"):
            audit_rom_support_tables(bad_cnt, syms, self.grado_supports_doc)

        # Negative control 4: non-playable row carries a stale non-NULL pSupportData pointer.
        bad_nonplayable = bytearray(buf)
        eirika_pid = NON_GRADO_VANILLA_CHAR_IDS["CHARACTER_EIRIKA"]
        struct.pack_into(
            "<I",
            bad_nonplayable,
            gchar_off + (eirika_pid - 1) * CHARACTER_ROW_STRIDE + 44,
            syms["SupportData_Amelia"],
        )
        with self.assertRaisesRegex(AssertionError, "non-playable character row pid=0x01"):
            audit_rom_support_tables(bad_nonplayable, syms, self.grado_supports_doc)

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
            off = addr - ROM_BASE_ADDR
            return rom[off : off + size]

        # Full binary audit across ALL 256 gCharacterData rows and ALL 26 SupportData_* tables
        # (pointer identity, partners, EXP base/growth, count, zero-padding, and 44 reciprocal pairs).
        summary = audit_rom_support_tables(rom, syms, self.grado_supports_doc)
        self.assertEqual(summary, {"owners_verified": 26, "reciprocal_pairs": 44})

        # Non-Amelia corruption negative controls directly on mutable copies of the real 32 MiB ROM!
        gchar = syms["gCharacterData"]
        gchar_off = gchar - ROM_BASE_ADDR
        corrupted_ptr = bytearray(rom)
        struct.pack_into(
            "<I",
            corrupted_ptr,
            gchar_off + (CHARACTER_NUMERIC_IDS["CHARACTER_DUESSEL"] - 1) * CHARACTER_ROW_STRIDE + 44,
            syms["SupportData_Cormag"],
        )
        with self.assertRaisesRegex(AssertionError, "CHARACTER_DUESSEL.*pSupportData"):
            audit_rom_support_tables(corrupted_ptr, syms, self.grado_supports_doc)

        corrupted_partner = bytearray(rom)
        corrupted_partner[syms["SupportData_Cormag"] - ROM_BASE_ADDR] = NON_GRADO_VANILLA_CHAR_IDS["CHARACTER_SETH"]
        with self.assertRaisesRegex(AssertionError, "CHARACTER_CORMAG.*decoded characters"):
            audit_rom_support_tables(corrupted_partner, syms, self.grado_supports_doc)

        # Verify gCharacterData[AMELIA] and gCharacterData[DUESSEL] linked binary bytes!
        am_row = read_rom(gchar + (0x12 - 1) * CHARACTER_ROW_STRIDE, CHARACTER_ROW_STRIDE)
        am_bases = struct.unpack_from("<8b", am_row, 12)  # hp,pow,skl,spd,def,res,lck,con
        am_ranks = struct.unpack_from("<8B", am_row, 20)
        am_growths = struct.unpack_from("<7B", am_row, 28)
        _am_attrs, am_psup = struct.unpack_from("<II", am_row, 40)
        self.assertEqual(am_bases, (7, 4, 7, 7, 5, 3, 8, 1))
        self.assertEqual(am_ranks[1], 31)  # ITYPE_LANCE == WPN_EXP_D
        self.assertEqual(am_growths, (70, 45, 50, 55, 35, 25, 55))
        self.assertEqual(am_psup, syms["SupportData_Amelia"])

        du_row = read_rom(gchar + (0x1D - 1) * CHARACTER_ROW_STRIDE, CHARACTER_ROW_STRIDE)
        du_bases = struct.unpack_from("<8b", du_row, 12)
        _du_attrs, du_psup = struct.unpack_from("<II", du_row, 40)
        self.assertEqual(du_bases, (19, 4, 8, 1, 6, 7, 8, 2))
        self.assertEqual(du_psup, syms["SupportData_Duessel"])


if __name__ == "__main__":
    unittest.main()
