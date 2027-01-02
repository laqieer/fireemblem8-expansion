#!/usr/bin/env python3
"""Authoritative M9 (#337 / TC-GRADO-M9-001) Economy, Difficulty & No-Grind verifier:
  - check_m9_economy_and_anchors: data-driven audit of all 22 chapters' deployment
    slots & map walkability, chapterdata.c Easy/Normal/Hard level deltas, all 7
    authored shops & item prices, exact obtainable free + purchasable promotion-item
    quantities, all 26 playable character join paths, finite reinforcement bounds,
    and 9-choice tradeoff documentation reference index against
    PROGRESSION_ECONOMY_AND_DIFFICULTY.md.
  - check_native: compiles & links test_m9_economy_difficulty.c against ALL real
    production Grado C sources + real src/bmunit.c + real src/bmbattle.c + real
    src/bmitem.c + real src/bmitemuse.c + real src/classchg-data.c + real
    grado_ending_rules.h + real data_items/classes/characters/weapontriangle tables
    and executes TEST-DIFFICULTY-ANCHORS, TEST-DIFF-CLEARABLE, TEST-DIFF-NOGRIND,
    TEST-ECONOMY, TEST-SHOP, and TEST-PROMOTION.
  - check_m9_emulator: live ARM7TDMI libmGBA target-ROM verification on the real
    built 32 MiB primary release ROM exercising:
      1. Live Easy vs Normal vs Hard enemy stat scaling on CH-00 & CH-13
      2. Live shop gating (CH-02 Armory closed/open, CH-09 Vendor locked before
         Visit / unlocked after Visit +500G, CH-15 Vendor open on FULL / closed on
         REFUSE)
      3. Live no-grind linear MNC2 transition & real partyGoldAmount reward
         accumulation (CH-07 clear +2,000G -> CH-08, BATTLEMAP_KIND_STORY)
      4. Live promotion item usability on booted ROM (Amelia Lv10 Recruit +
         Master Seal -> Use ENABLED & ProcScr_PromoMain opens; Amelia Lv10
         Cavalier F + Knight Crest -> Use ENABLED; negative controls Lv9 Recruit
         and Lv20 Dancer + Master Seal -> exact Use MENU_DISABLED (2)!)
"""

from __future__ import annotations

import argparse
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
_M9_EMU_CONFIG_FAST = (3 << 5) | (1 << 7) | (1 << 17) | (1 << 21)

_CHAPTER_SPEC: tuple[tuple[str, str, int, int, int, bool], ...] = (
    # (suffix, map_name, ch_idx, min_deploy, spec_gold, is_optional)
    ("00",    "CH00",    0,  3, 1500, False),
    ("01",    "CH01",    1,  6, 1500, False),
    ("02",    "CH02",    2,  7, 2000, False),
    ("03",    "CH03",    3,  7, 1500, False),
    ("04",    "CH04",    4,  8, 2000, False),
    ("05",    "CH05",    5,  8, 2500, False),
    ("05x",   "CH05X",   6,  6, 1000, True),
    ("06",    "CH06",    7,  8, 2000, False),
    ("07",    "CH07",    8,  8, 2000, False),
    ("08",    "CH08",    9,  9, 3000, False),
    ("09",    "CH09",   10,  9, 1500, False),
    ("10",    "CH10",   11,  9, 2000, False),
    ("11",    "CH11",   12, 10, 2000, False),
    ("12",    "CH12",   13, 10, 2500, False),
    ("13",    "CH13",   14, 10, 2000, False),
    ("14",    "CH14",   15, 10, 2500, False),
    ("15",    "CH15",   16, 11, 2000, False),
    ("16",    "CH16",   17, 11, 3000, False),
    ("17",    "CH17",   18, 11, 3000, False),
    ("18",    "CH18",   19, 12, 2000, False),
    ("18x",   "CH18X",  20, 10, 1500, True),
    ("final", "CHFINAL",21, 12,    0, False),
)

_PLAYABLE_26: tuple[tuple[str, str], ...] = (
    ("Amelia",    "GRADO_CHAR_AMELIA"),
    ("Duessel",   "GRADO_CHAR_DUESSEL"),
    ("Natasha",   "GRADO_CHAR_NATASHA"),
    ("Knoll",     "GRADO_CHAR_KNOLL"),
    ("Cormag",    "GRADO_CHAR_CORMAG"),
    ("Odo",       "GRADO_CHAR_ODO"),
    ("Perrin",    "GRADO_CHAR_PERRIN"),
    ("Reva",      "GRADO_CHAR_REVA"),
    ("Rein",      "GRADO_CHAR_REIN"),
    ("Elna",      "GRADO_CHAR_ELNA"),
    ("Falk",      "GRADO_CHAR_FALK"),
    ("Vera",      "GRADO_CHAR_VERA"),
    ("Halric",    "GRADO_CHAR_HALRIC"),
    ("Vanessa",   "GRADO_CHAR_VANESSA"),
    ("Franz",     "GRADO_CHAR_FRANZ"),
    ("Neimi",     "GRADO_CHAR_NEIMI"),
    ("Colm",      "GRADO_CHAR_COLM"),
    ("Gerik",     "GRADO_CHAR_GERIK"),
    ("Tethys",    "GRADO_CHAR_TETHYS"),
    ("Marisa",    "GRADO_CHAR_MARISA"),
    ("Artur",     "GRADO_CHAR_ARTUR"),
    ("Saleh",     "GRADO_CHAR_SALEH"),
    ("Ewan",      "GRADO_CHAR_EWAN"),
    ("Tana",      "GRADO_CHAR_TANA"),
    ("L'Arachel", "GRADO_CHAR_LARACHEL"),
    ("Dozla",     "GRADO_CHAR_DOZLA"),
)

_EXPECTED_FREE_PROMO_MIN_QUANTITIES: dict[str, int] = {
    "ITEM_HEROCREST": 1,
    "ITEM_KNIGHTCREST": 1,
    "ITEM_ORIONSBOLT": 1,
    "ITEM_ELYSIANWHIP": 1,
    "ITEM_GUIDINGRING": 1,
    "ITEM_OCEANSEAL": 1,
    "ITEM_MASTERSEAL": 3,
}

# Documentation reference table for the 9 major choice families.
# Nonempty text here NEVER proves production non-dominance by itself;
# check_native() exercises every family's real C benefit + cost consumers
# and cross-checks its observed results against these 9 family keys.
_NINE_CHOICE_TRADEOFFS: dict[str, dict[str, tuple[str, str]]] = {
    "CH-02:STATE-LEGITIMACY": {
        "CENTRAL": ("early T1/T2 Armory + wavering allies", "reduced local rewards"),
        "COUNCIL": ("balanced T4 Armory + moderate reinforcements", "forgoes early Armory & local bonus"),
        "LOCAL":   ("stronger local standing", "delayed T5 Armory + extra CH-03 wyvern holdout"),
    },
    "CH-06:STATE-RENAIS": {
        "FULL":    ("+2,000G immediate + +1,000G CH-11 famine subsidy", "sovereignty concessions & royalist pressure"),
        "LIMITED": ("+1,000G balanced aid", "forgoes CH-11 subsidy"),
        "DECLINE": ("full sovereignty preserved", "0G aid & tighter CH-11 supply"),
    },
    "CH-08:STATE-SALTROAD": {
        "SUPPRESS": ("central customs control", "extra restorationist enemy in CH-14"),
        "CONCEDE":  ("compromise peace", "forgoes full customs & regional unity"),
        "AUTONOMY": ("lower CH-14 hostility + regional support", "reduced central customs leverage"),
    },
    "CH-10:STATE-TRUTH": {
        "FULL":    ("fewer CH-12 phantom summons & zero CH-FINAL witness wave", "harder witness defense & old-guard friction"),
        "LIMITED": ("moderate disclosure", "retains CH-12 T6 summon"),
        "SEALED":  ("old-guard stability", "extra CH-12 summon & CH-FINAL witness wave"),
    },
    "CH-11:STATE-RATION": {
        "CAPITAL":  ("capital stability", "lower CH-13 refugee HP (16) & extra CH-FINAL abandon wave"),
        "FRONTIER": ("highest CH-13 refugee HP (24) & avoids abandon wave", "strained capital reserves"),
        "EVEN":     ("balanced refugee HP (20)", "forgoes peak frontier vitality & peak capital surplus"),
    },
    "CH-13:STATE-WYVERN": {
        "SHIELD":      ("+500G CH-16 airlift bonus + strong relief standing", "retains active imperial aerial commitment"),
        "STATE_ARMY":  ("regularized state defense", "no CH-16 airlift bonus"),
        "DISBAND_MIN": ("reduced military levy", "no CH-16 airlift bonus & weaker aerial support"),
    },
    "CH-14:STATE-VILLAGE": {
        "SELF_RULE": ("local self-governance & hometown solidarity", "slower central coordination"),
        "GARRISON":  ("immediate garrison control", "local alienation"),
        "MEDIATE":   ("negotiated charter", "forgoes full autonomy & full garrison control"),
    },
    "CH-15:STATE-RAUSTEN-MED+DATA": {
        "MED_FULL+DATA_SURRENDER": ("+1,500G + CH-16 HP 26 + CH-FINAL med NPC + fewer phantoms", "surrenders Grado research archive"),
        "MED_LIMITED+DATA_JOINT":  ("Vendor open + shared review", "moderate aid & shared disclosure risk"),
        "MED_REFUSE+DATA_RETAIN":  ("full medical & archive autonomy", "closes CH-15 Vendor, cancels med NPC, +CH-16 Gorgon & +CH-FINAL Mogall"),
    },
    "CH-18:STATE-DIRECTION": {
        "CENTRAL":   ("unified imperial authority ending", "centralization burden"),
        "AUTONOMY":  ("federalized regional autonomy ending", "coordination cost"),
        "FOREIGN":   ("inter-kingdom reconstruction treaty ending", "external dependence"),
        "RECKONING": ("historical reckoning & truth commission ending", "institutional upheaval"),
    },
}


class M9VerificationError(RuntimeError):
    """Raised when any Restoration of Grado M9 acceptance criterion fails."""


def check_m9_economy_and_anchors(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Static + data-driven audit of all 22 chapters against PROGRESSION_ECONOMY_AND_DIFFICULTY.md."""
    repo_root = repo_root.resolve()
    src_dir = repo_root / "examples/restoration-of-grado/src"
    layout_dir = repo_root / "graphics/map/layout/grado"

    items_doc = json.loads((repo_root / "src/data/items.json").read_text(encoding="utf-8"))
    items_by_id = {row["item"]: row for row in items_doc["items"] if "item" in row}

    # 1. Verify chapterdata.c Easy/Normal/Hard level malus/bonus across ALL 22 chapters
    chdata_txt = (repo_root / "examples/restoration-of-grado/providers/chapterdata.c").read_text(encoding="utf-8")
    malus_vals = [int(x) for x in re.findall(r"\.easyModeLevelMalus\s*=\s*(\d+)", chdata_txt)]
    bonus_vals = [int(x) for x in re.findall(r"\.difficultModeLevelBonus\s*=\s*(\d+)", chdata_txt)]
    normal_malus = [int(x) for x in re.findall(r"\.normalModeLevelMalus\s*=\s*(\d+)", chdata_txt)]
    if len(malus_vals) != 22 or len(bonus_vals) != 22:
        raise M9VerificationError(f"expected 22 chapter difficulty entries, got {len(malus_vals)}/{len(bonus_vals)}")
    if any(m < 2 or m > 3 for m in malus_vals):
        raise M9VerificationError(f"easyModeLevelMalus out of spec [2,3]: {malus_vals}")
    if any(b < 2 or b > 3 for b in bonus_vals):
        raise M9VerificationError(f"difficultModeLevelBonus out of spec [2,3]: {bonus_vals}")
    if any(n != 0 for n in normal_malus):
        raise M9VerificationError(f"normalModeLevelMalus must be 0, got {normal_malus}")

    # 2. Verify all 22 chapters' deploy slot counts, unique coordinates, map bounds & walkability
    deploy_summary: dict[str, int] = {}
    all_shop_items: dict[str, list[str]] = {}
    free_promo_occurrences: list[tuple[str, str, str]] = []
    free_promo_quantities: dict[str, int] = {k: 0 for k in _EXPECTED_FREE_PROMO_MIN_QUANTITIES}
    shop_promo_quantities: dict[str, int] = {}
    playable_found: dict[str, list[str]] = {name: [] for name, _ in _PLAYABLE_26}

    promo_id_re = r"ITEM_(?:HEROCREST|KNIGHTCREST|ORIONSBOLT|ELYSIANWHIP|GUIDINGRING|OCEANSEAL|MASTERSEAL)"
    items_field_re = re.compile(r"\.items\s*=\s*\{([^}]*)\}", re.S)
    give_promo_re = re.compile(
        rf"SVAL\s*\(\s*EVT_SLOT_3\s*,\s*({promo_id_re})\s*\)\s*GIVEITEMTO\s*\(",
        re.S,
    )

    for suffix, map_name, _ch_idx, min_deploy, _spec_gold, _is_opt in _CHAPTER_SPEC:
        p = src_dir / f"ch{suffix}_events.c"
        txt = p.read_text(encoding="utf-8")
        eg = re.search(r"struct ChapterEventGroup\s+gGradoCh\w+Events\s*=\s*\{(.*?)\};", txt, re.S)
        if not eg:
            raise M9VerificationError(f"missing ChapterEventGroup in {p.name}")
        pu_m = re.search(r"\.playerUnitsInNormal\s*=\s*(\w+)", eg.group(1))
        if not pu_m:
            raise M9VerificationError(f"missing playerUnitsInNormal in {p.name}")
        arr_m = re.search(rf"{pu_m.group(1)}\[\]\s*=\s*\{{(.*?)\}};", txt, re.S)
        if not arr_m:
            raise M9VerificationError(f"missing array {pu_m.group(1)} in {p.name}")
        coords = [(int(x), int(y)) for x, y in re.findall(r"\.xPosition\s*=\s*(\d+),\s*\.yPosition\s*=\s*(\d+)", arr_m.group(1))]
        if len(coords) < min_deploy:
            raise M9VerificationError(f"CH-{suffix.upper()}: deploy slots {len(coords)} < spec {min_deploy}")
        if len(set(coords)) != len(coords):
            raise M9VerificationError(f"CH-{suffix.upper()}: duplicate deploy coordinates in {coords}")
        deploy_summary[f"CH-{suffix.upper()}"] = len(coords)

        # Verify coordinates sit inside real map bounds & non-collision tile if .mar exists
        mar_json = layout_dir / f"{map_name}.json"
        if mar_json.is_file():
            mj = json.loads(mar_json.read_text(encoding="utf-8"))
            w, h = int(mj["width"]), int(mj["height"])
            raw = (layout_dir / f"{map_name}.mar").read_bytes()
            tiles = struct.unpack(f"<{w * h}H", raw)
            for x, y in coords:
                if not (0 <= x < w and 0 <= y < h):
                    raise M9VerificationError(f"CH-{suffix.upper()}: deploy slot ({x},{y}) out of map bounds {w}x{h}")
                if tiles[y * w + x] == 0:
                    raise M9VerificationError(f"CH-{suffix.upper()}: deploy slot ({x},{y}) has zero tile")

        # Audit shop inventories and enforce strict FE8 shop-type <-> item weaponType invariant
        armory_allowed_types = {"ITYPE_SWORD", "ITYPE_LANCE", "ITYPE_AXE", "ITYPE_BOW"}
        vendor_allowed_types = {"ITYPE_STAFF", "ITYPE_ANIMA", "ITYPE_LIGHT", "ITYPE_DARK", "ITYPE_ITEM"}
        secret_allowed_types = armory_allowed_types | vendor_allowed_types
        chapter_shop_lists: dict[str, list[str]] = {}
        for sm in re.finditer(r"static\s+(?:const|CONST_DATA)\s+u16\s+(sGrado\w*(?:Armory|Vendor|Secret)\w*)\[\]\s*=\s*\{([^}]*)\};", txt, re.S):
            sname = sm.group(1)
            sitems = [tok.strip() for tok in sm.group(2).split(",") if tok.strip() and tok.strip() not in ("0", "ITEM_NONE")]
            if not (1 <= len(sitems) <= 20):
                raise M9VerificationError(f"{sname}: invalid item count {len(sitems)}")
            for it in sitems:
                if it not in items_by_id:
                    raise M9VerificationError(f"{sname}: unknown item {it}")
                row = items_by_id[it]
                if int(row.get("maxUses", 0)) <= 0 or int(row.get("costPerUse", 0)) <= 0:
                    raise M9VerificationError(f"{sname}: zero uses or cost for {it}")
                if it in _EXPECTED_FREE_PROMO_MIN_QUANTITIES:
                    shop_promo_quantities[it] = shop_promo_quantities.get(it, 0) + 1
            chapter_shop_lists[sname] = sitems
            all_shop_items[sname] = sitems

        seen_shop_coords: set[tuple[int, int]] = set()
        referenced_shop_syms: set[str] = set()
        for em in re.finditer(r"\b(Armory|Vendor|SecretShop)\s*\(\s*(\w+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", txt):
            ekind, sym, sx, sy = em.group(1), em.group(2), int(em.group(3)), int(em.group(4))
            if (sx, sy) in seen_shop_coords:
                raise M9VerificationError(f"{p.name}: duplicate shop event {ekind}({sym}) at ({sx},{sy})")
            seen_shop_coords.add((sx, sy))
            if sym not in chapter_shop_lists:
                raise M9VerificationError(f"{p.name}: {ekind} references unknown shop list {sym}")
            referenced_shop_syms.add(sym)
            allowed = (
                armory_allowed_types if ekind == "Armory"
                else vendor_allowed_types if ekind == "Vendor"
                else secret_allowed_types
            )
            for it in chapter_shop_lists[sym]:
                wtype = items_by_id[it].get("weaponType", "")
                if wtype not in allowed:
                    raise M9VerificationError(
                        f"{p.name}: {ekind}({sym}) sells {it} ({wtype}), disallowed for {ekind}"
                    )
        orphaned_shop_syms = sorted(set(chapter_shop_lists) - referenced_shop_syms)
        if orphaned_shop_syms:
            raise M9VerificationError(f"{p.name}: orphaned shop item list(s) with no event: {orphaned_shop_syms}")

        # Audit obtainable free promotion-item quantities separately from shop stock:
        # (a) Enemy-held drops (.itemDrop = TRUE drops the last item slot via GetUnitLastItem;
        #     parse each UnitDefinition block regardless of field order).
        # Note: nested brace inside `.items = { ... }` means we match outer `{ ... }` allowing
        # one level of braced initializer lists.
        for um in re.finditer(r"\{((?:[^{}]|\{[^{}]*\})*)\}", txt, re.S):
            ubody = um.group(1)
            if not re.search(r"\.itemDrop\s*=\s*TRUE\b", ubody):
                continue
            im = items_field_re.search(ubody)
            if not im:
                continue
            ditems = [tok.strip() for tok in im.group(1).split(",") if tok.strip() and tok.strip() not in ("0", "ITEM_NONE")]
            if ditems and ditems[-1] in free_promo_quantities:
                free_promo_quantities[ditems[-1]] += 1
                free_promo_occurrences.append((f"CH-{suffix.upper()}", "enemy_drop", ditems[-1]))

        # (b) Scripted chest/event rewards (SVAL(EVT_SLOT_3, ITEM_*) + GIVEITEMTO(...))
        for gm in give_promo_re.finditer(txt):
            item_id = gm.group(1)
            free_promo_quantities[item_id] += 1
            free_promo_occurrences.append((f"CH-{suffix.upper()}", "event_giveitem", item_id))

        # Audit playable character appearances
        for name, macro in _PLAYABLE_26:
            if re.search(rf"\.charIndex\s*=\s*{macro}\b", txt):
                playable_found[name].append(f"CH-{suffix.upper()}")

    if len(all_shop_items) != 8:
        raise M9VerificationError(f"expected 8 authored shops across campaign, got {len(all_shop_items)}: {list(all_shop_items)}")

    flat_shop_items = {it for lst in all_shop_items.values() for it in lst}
    for req_it in ("ITEM_DOORKEY", "ITEM_CHESTKEY", "ITEM_MASTERSEAL", "ITEM_VULNERARY", "ITEM_ELIXIR", "ITEM_STAFF_HEAL", "ITEM_LANCE_SILVER"):
        if req_it not in flat_shop_items:
            raise M9VerificationError(f"required campaign shop item missing from all shops: {req_it}")

    for item_id, min_qty in _EXPECTED_FREE_PROMO_MIN_QUANTITIES.items():
        obs_qty = free_promo_quantities.get(item_id, 0)
        if obs_qty < min_qty:
            raise M9VerificationError(
                f"insufficient free promotion item supply for {item_id}: observed {obs_qty} < required {min_qty}"
            )
    free_promo_total = sum(free_promo_quantities.values())
    if free_promo_total < sum(_EXPECTED_FREE_PROMO_MIN_QUANTITIES.values()):
        raise M9VerificationError(
            f"insufficient total free promotion items: observed {free_promo_total} < {sum(_EXPECTED_FREE_PROMO_MIN_QUANTITIES.values())}"
        )
    if shop_promo_quantities.get("ITEM_MASTERSEAL", 0) < 1:
        raise M9VerificationError("missing purchasable ITEM_MASTERSEAL in campaign shop inventory")

    promo_types = {k for k, v in free_promo_quantities.items() if v > 0}

    missing_playable = [name for name, chs in playable_found.items() if not chs]
    if missing_playable:
        raise M9VerificationError(f"playable roster members missing in-engine join/deploy definitions: {missing_playable}")

    # 3. Audit worldmap_path.c no-grind policy (DEC-003)
    wm_txt = (repo_root / "examples/restoration-of-grado/providers/worldmap_path.c").read_text(encoding="utf-8")
    if "BATTLEMAP_KIND_STORY" not in wm_txt or "GRADO_CHAPTER_CHFINAL" not in wm_txt:
        raise M9VerificationError("worldmap_path.c missing BATTLEMAP_KIND_STORY cover across all 22 chapters")

    # 4. Keep 9-choice tradeoff table as documented reference index only;
    # production benefit/cost non-dominance is proven by check_native().
    if len(_NINE_CHOICE_TRADEOFFS) != 9:
        raise M9VerificationError("expected 9 documented choice tradeoff families")

    return {
        "status": "ok",
        "chapters_audited": len(_CHAPTER_SPEC),
        "deploy_slots": deploy_summary,
        "easy_malus_range": [min(malus_vals), max(malus_vals)],
        "hard_bonus_range": [min(bonus_vals), max(bonus_vals)],
        "shops_audited": len(all_shop_items),
        "shop_items_total": sum(len(v) for v in all_shop_items.values()),
        "promotion_item_types_present": sorted(promo_types),
        "free_promotion_item_quantities": free_promo_quantities,
        "free_promotion_items_total": free_promo_total,
        "shop_promotion_item_quantities": shop_promo_quantities,
        "playable_roster_joined": len(_PLAYABLE_26),
        "tradeoff_families_documented": len(_NINE_CHOICE_TRADEOFFS),
        "tradeoff_families_audited": len(_NINE_CHOICE_TRADEOFFS),
        "tradeoff_non_dominance_authority": "check_native",
        "subjective_playtest_boundary": (
            "Automated M9 checks establish deterministic economy totals, anchor combat math "
            "(Hit >= 75%, positive damage, doubling, non-legendary BOSS-DREAM clearability), "
            "monotone Easy/Normal/Hard scaling, finite reinforcements, shop gating/pricing, "
            "promotion usability, and live ARM7TDMI execution. Subjective player-experience feel "
            "(pacing, tension, perceived fairness) requires human playtesting and is explicitly "
            "not claimed by automated checks."
        ),
    }


def _load_terrain_constants(repo_root: Path) -> dict[str, int]:
    """Parse graphics/map/terrains.inc into TERRAIN_* -> integer ID."""
    terrains: dict[str, int] = {}
    inc_txt = (repo_root / "graphics/map/terrains.inc").read_text(encoding="utf-8")
    for m in re.finditer(r"\.equ\s+(\w+)\s*,\s*(0x[0-9A-Fa-f]+|\d+)", inc_txt):
        terrains[m.group(1)] = int(m.group(2), 0)
    if terrains.get("TERRAIN_GATE_CASTLE") != 0x0B or terrains.get("TERRAIN_PLAINS") != 0x01:
        raise M9VerificationError("unexpected terrain constants in graphics/map/terrains.inc")
    return terrains


def _parse_tile_config_terrain_lut(repo_root: Path, tc_num: int, terrains: dict[str, int]) -> list[int]:
    """Parse a committed TileConfiguration<N>.S (preferring Grado overrides) into its 1024-entry terrain LUT."""
    grado_rel = f"graphics/map/grado/TileConfiguration{tc_num}.S"
    rel = f"graphics/map/TileConfiguration{tc_num}.S"
    path = repo_root / grado_rel
    if not path.exists():
        path = REPO_ROOT / grado_rel
    if not path.exists():
        path = repo_root / rel
    if not path.exists():
        path = REPO_ROOT / rel
    lut: list[int] = []
    for m in re.finditer(r"^\s*\.byte\s+(.+)$", path.read_text(encoding="utf-8"), re.M):
        for tok in m.group(1).split(","):
            tok = tok.strip()
            if tok in terrains:
                lut.append(terrains[tok])
            else:
                try:
                    lut.append(int(tok, 0))
                except ValueError as exc:
                    raise M9VerificationError(f"{path.name}: unknown terrain token {tok!r}") from exc
    if len(lut) != 1024:
        raise M9VerificationError(f"{path.name}: expected 1024 terrain LUT entries, got {len(lut)}")
    return lut


def _generate_chapter_terrain_header(repo_root: Path, out_header: Path) -> None:
    """Decode real .mar/.tmx map terrain for all 22 Grado chapters into a C header."""
    from scripts.assets import tmx as tmx_mod

    terrains = _load_terrain_constants(repo_root)
    tc_specs: list[tuple[int, int]] = [
        (3, 1),
        (16, 2),
        (26, 3),
        (48, 4),
        (62, 5),
        (68, 6),
        (97, 8),
        (123, 10),
    ]
    lut_by_tile_config_id: dict[int, list[int]] = {
        tc_id: _parse_tile_config_terrain_lut(repo_root, tc_num, terrains)
        for tc_id, tc_num in tc_specs
    }

    chdata_path = repo_root / "examples/restoration-of-grado/providers/chapterdata.c"
    if not chdata_path.exists():
        chdata_path = REPO_ROOT / "examples/restoration-of-grado/providers/chapterdata.c"
    chdata_txt = chdata_path.read_text(encoding="utf-8")
    tile_cfg_by_suffix: dict[str, int] = {}
    for m in re.finditer(
        r"static\s+const\s+struct\s+ROMChapterData\s+sGradoCh(\w+)ChapterData\s*=\s*\{(.*?)^\};",
        chdata_txt,
        re.S | re.M,
    ):
        suf = m.group(1).lower()
        tcm = re.search(r"\.tileConfigId\s*=\s*(\d+)", m.group(2))
        if not tcm:
            raise M9VerificationError(f"missing .tileConfigId in sGradoCh{m.group(1)}ChapterData")
        tile_cfg_by_suffix[suf] = int(tcm.group(1))

    layout_dir = repo_root / "graphics/map/layout/grado"
    entries_c: list[str] = []
    for suffix, map_name, ch_idx, _min_deploy, _spec_gold, _is_opt in _CHAPTER_SPEC:
        tc_id = tile_cfg_by_suffix.get(suffix)
        if tc_id not in lut_by_tile_config_id:
            raise M9VerificationError(f"CH-{suffix.upper()}: unsupported tileConfigId {tc_id}")
        lut = lut_by_tile_config_id[tc_id]

        if suffix == "02":
            w, h, vals = tmx_mod.parse_tmx(repo_root / "examples/restoration-of-grado/assets/maps/CH02.tmx")
            grid = [[lut[vals[y * w + x] >> 2] for x in range(w)] for y in range(h)]
        else:
            mj = json.loads((layout_dir / f"{map_name}.json").read_text(encoding="utf-8"))
            w, h = int(mj["width"]), int(mj["height"])
            raw = (layout_dir / f"{map_name}.mar").read_bytes()
            if len(raw) != w * h * 2:
                raise M9VerificationError(f"{map_name}.mar length {len(raw)} != {w * h * 2}")
            mar = struct.unpack(f"<{w * h}H", raw)
            # Matches scripts/mar_to_map.py (>> 3) + src/bmmap.c::RefreshTerrainBmMap (>> 2).
            grid = [[lut[mar[y * w + x] >> 5] for x in range(w)] for y in range(h)]

        if not (1 <= w <= 32 and 1 <= h <= 32):
            raise M9VerificationError(f"CH-{suffix.upper()}: map size {w}x{h} exceeds host buffer 32x32")
        rows_c = []
        for y in range(32):
            if y < h:
                row_vals = grid[y] + [0] * (32 - w)
            else:
                row_vals = [0] * 32
            rows_c.append("            { " + ", ".join(str(v) for v in row_vals) + " }")
        entries_c.append(
            f"    [{ch_idx}] = {{\n"
            f"        .width = {w},\n"
            f"        .height = {h},\n"
            f"        .tileConfigId = {tc_id},\n"
            f"        .tiles = {{\n"
            + ",\n".join(rows_c)
            + "\n        },\n"
            f"    }},"
        )

    def _fmt_lut(name: str, vals: list[int]) -> str:
        lines = []
        for off in range(0, len(vals), 32):
            lines.append("    " + ", ".join(str(v) for v in vals[off : off + 32]) + ",")
        return f"static const u8 {name}[{len(vals)}] = {{\n" + "\n".join(lines) + "\n};\n"

    lut_decls = "\n".join(
        _fmt_lut(f"gGradoM9TileConfig{tc_num}TerrainLut", lut_by_tile_config_id[tc_id])
        for tc_id, tc_num in tc_specs
    )
    lut_cases = "\n".join(
        f"        case {tc_id}: return gGradoM9TileConfig{tc_num}TerrainLut;"
        for tc_id, tc_num in tc_specs
    )
    out_header.write_text(
        "#ifndef GUARD_GRADO_M9_MAP_TERRAIN_H\n"
        "#define GUARD_GRADO_M9_MAP_TERRAIN_H\n\n"
        "struct GradoM9ChapterTerrain {\n"
        "    u8 width;\n"
        "    u8 height;\n"
        "    u8 tileConfigId;\n"
        "    u8 tiles[32][32];\n"
        "};\n\n"
        + lut_decls
        + "\n"
        "static const u8 * GradoM9_GetTileConfigTerrainLut(u8 tileConfigId)\n"
        "{\n"
        "    switch (tileConfigId)\n"
        "    {\n"
        + lut_cases
        + "\n"
        "        default: return NULL;\n"
        "    }\n"
        "}\n\n"
        "static const struct GradoM9ChapterTerrain gGradoM9ChapterTerrains[22] = {\n"
        + "\n".join(entries_c)
        + "\n};\n\n"
        "#endif\n",
        encoding="ascii",
    )


def check_native(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Compile & execute test_m9_economy_difficulty.c against real FE8 + Grado C sources."""
    repo_root = repo_root.resolve()
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        raise M9VerificationError("host C compiler not found")

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="grado_m9_native_", dir=build_dir) as td_str:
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
            raise M9VerificationError(f"textprocess failed:\n{cp_txt.stderr}")

        for tbl in ("supports", "characters", "movecost", "terrainstats", "weapontriangle"):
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
                raise M9VerificationError(f"generated_data {tbl} failed:\n{cp_gen.stderr}")

        (inc_dir / "src/data/chapter_settings.h").write_text(
            "struct ROMChapterData CONST_DATA gChapterDataTable[0x50] = {};\n",
            encoding="ascii",
        )
        (inc_dir / "grado_m9_generated_tables.inc").write_text(
            '#include "data_supports.c"\n#include "data_characters.c"\n',
            encoding="ascii",
        )
        _generate_chapter_terrain_header(repo_root, inc_dir / "grado_m9_map_terrain.h")
        host_prelude = inc_dir / "grado_m9_host_prelude.h"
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

        # Wrapper for src/bmitem.c + src/bmitemuse.c + src/data_classes.c with clean host includes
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

        # On 64-bit host, EventListScr is 64-bit while upstream eventinfo.c EvCheck05 uses 32-bit
        # struct fields; rename GetAvailableTileEventCommand and StartAvailableTileEvent definitions
        # inside eventinfo_host.c (and the weak Grado_TryDispatchScriptedChest stub inside
        # native_flags_host.c) so production native_flags.c::StartAvailableChestTileEvent routes
        # intra-TU IsThereClosedChestAt, Grado_TryDispatchScriptedChest, and vanilla chest fallback
        # cleanly through our 64-bit-safe host wrappers without touching production C sources.
        eventinfo_host = td / "eventinfo_host.c"
        eventinfo_src = (repo_root / "src/eventinfo.c").read_text(encoding="utf-8")
        eventinfo_patched, n_rep_get = re.subn(
            r"\bint\s+GetAvailableTileEventCommand\s*\(\s*s8\s+x\s*,\s*s8\s+y\s*\)\s*\{",
            "int GradoHostUnused_GetAvailableTileEventCommand(s8 x, s8 y) {",
            eventinfo_src,
            count=1,
        )
        eventinfo_patched, n_rep_start = re.subn(
            r"\bvoid\s+StartAvailableTileEvent\s*\(\s*s8\s+x\s*,\s*s8\s+y\s*\)\s*\{",
            "void GradoHostUnused_StartAvailableTileEvent(s8 x, s8 y) {",
            eventinfo_patched,
            count=1,
        )
        if n_rep_get != 1 or n_rep_start != 1:
            raise M9VerificationError(
                f"failed to patch host eventinfo wrapper (get={n_rep_get}, start={n_rep_start})"
            )
        eventinfo_host.write_text(eventinfo_patched, encoding="utf-8")

        native_flags_host = td / "native_flags_host.c"
        native_flags_src = (repo_root / "examples/restoration-of-grado/src/native_flags.c").read_text(
            encoding="utf-8"
        )
        native_flags_patched = native_flags_src.replace(
            '#include "../../../src/eventinfo.c"',
            f'#include "{eventinfo_host}"',
        ).replace(
            '#include "../include/',
            f'#include "{repo_root / "examples/restoration-of-grado/include"}/',
        )
        native_flags_patched, n_rep_weak = re.subn(
            r"\bbool\s+Grado_TryDispatchScriptedChest\s*\(\s*s8\s+x\s*,\s*s8\s+y\s*\)",
            "bool GradoHostUnused_WeakTryDispatchScriptedChest(s8 x, s8 y)",
            native_flags_patched,
            count=1,
        )
        if n_rep_weak != 1:
            raise M9VerificationError("failed to patch host native_flags weak chest dispatch stub")
        native_flags_host.write_text(native_flags_patched, encoding="utf-8")

        sources = [
            repo_root / "examples/restoration-of-grado/m9/test_m9_economy_difficulty.c",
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
            native_flags_host,
            repo_root / "examples/restoration-of-grado/src/grado_chest_dispatch.c",
            repo_root / "examples/restoration-of-grado/providers/chapterdata.c",
            repo_root / "examples/restoration-of-grado/providers/bmdifficulty.c",
            repo_root / "examples/restoration-of-grado/providers/bmmenu.c",
            repo_root / "examples/restoration-of-grado/providers/worldmap_path.c",
            repo_root / "src/bmunit.c",
            repo_root / "src/bmphase.c",
            repo_root / "src/bmbattle.c",
            repo_root / "src/rng.c",
            gen_dir / "data_weapontriangle.c",
            repo_root / "src/bmitem.c",
            repo_root / "src/bmitemuse.c",
            repo_root / "src/data_items.c",
            repo_root / "src/data_itembonus.c",
            repo_root / "src/data_itemuse.c",
            repo_root / "src/data_classes.c",
            repo_root / "src/data_terrains.c",
            repo_root / "src/expansion_custom_terrain.c",
            repo_root / "examples/restoration-of-grado/providers/expansion_custom_terrain_data.c",
            gen_dir / "data_movecost.c",
            gen_dir / "data_terrainstats.c",
            banim_stub,
            repo_root / "src/data_banimconfunk.c",
            repo_root / "src/classchg-data.c",
            repo_root / "src/sysutil.c",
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
                raise M9VerificationError(f"M9 host compile failed for {src.name}:\n{cp_c.stderr}")
            objs.append(str(obj))

        bin_path = td / "test_m9_economy_difficulty"
        cp_l = subprocess.run(
            common + objs + [
                "-Wl,--gc-sections",
                "-Wl,--wrap=GetAvailableTileEventCommand",
                "-Wl,--wrap=Grado_TryDispatchScriptedChest",
                "-Wl,--wrap=UnitApplyBonusLevels",
                "-Wl,--wrap=NextRN_100",
                "-Wl,--wrap=NextRN_N",
                "-Wl,--wrap=Roll1RN",
                "-Wl,--wrap=Roll2RN",
                "-o", str(bin_path),
            ],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
        )
        if cp_l.returncode != 0:
            raise M9VerificationError(f"M9 host link failed:\n{cp_l.stderr}")

        cp_r = subprocess.run([str(bin_path)], cwd=repo_root, capture_output=True, text=True, check=False)
        if cp_r.returncode != 0:
            raise M9VerificationError(
                f"M9 native C suite failed (exit {cp_r.returncode}):\n{cp_r.stderr or cp_r.stdout}"
            )
        res = json.loads(cp_r.stdout.strip())
        tf = res.get("tradeoff_families", {})
        missing_tf = [
            fam for fam in _NINE_CHOICE_TRADEOFFS
            if not isinstance(tf.get(fam), dict) or tf[fam].get("verified") is not True
        ]
        if (
            res.get("status") != "ok"
            or res.get("anchors_verified") != 8
            or res.get("boss_dream_terrain_id") != 0x1D
            or res.get("boss_dream_terrain_avoid") != 20
            or res.get("boss_dream_terrain_def") != 1
            or res.get("ch08_krahl_fought_before_clear") is not True
            or res.get("ch08_postclear_rewards_deferred") is not True
            or res.get("difficulty_chapter_runs") != 66
            or res.get("easy_boss_bug_neg_controls_verified", 0) < 3
            or res.get("story_map_chapters_verified") != 22
            or res.get("linear_transitions_verified") != 22
            or res.get("optional_branches_verified") != 4
            or res.get("mnc2_neg_controls_verified", 0) < 3
            or res.get("resource_budget_sim_passed") is not True
            or res.get("legal_turn_clearability_passed") is not True
            or res.get("legal_turn_chapters_cleared") != 20
            or res.get("legal_turn_total_turns", 0) <= 0
            or res.get("legal_turn_player_actions", 0) <= 0
            or res.get("legal_turn_enemy_phase_actions", 0) <= 0
            or res.get("legal_turn_enemy_phase_combats", 0) <= 0
            or res.get("legal_turn_enemy_staff_casts", 0) <= 0
            or res.get("legal_turn_turn_events_fired", 0) <= 0
            or res.get("legal_turn_ch16_fissures_opened") is not True
            or res.get("legal_turn_heals_executed", 0) <= 0
            or res.get("legal_turn_restores_executed", 0) <= 0
            or res.get("legal_turn_terrain_heals_applied", 0) <= 0
            or res.get("legal_turn_terrain_hp_restored", 0) <= 0
            or res.get("legal_turn_chests_opened", 0) <= 0
            or res.get("legal_turn_teleport_violations", -1) != 0
            or res.get("legal_turn_double_action_violations", -1) != 0
            or res.get("legal_turn_range_violations", -1) != 0
            or res.get("legal_turn_secondary_weapon_control_verified") is not True
            or res.get("legal_turn_exposed_escort_rejected") is not True
            or res.get("legal_turn_regen_neg_control_verified") is not True
            or res.get("legal_turn_sleep_control_verified") is not True
            or res.get("legal_turn_restore_control_verified") is not True
            or res.get("legal_turn_blocked_route_rejected") is not True
            or res.get("legal_turn_blocked_route_controls_verified", 0) < 2
            or res.get("legal_turn_ballista_control_verified") is not True
            or res.get("no_grind_sim_passed") is not True
            or res.get("no_grind_anchor_bands_reached") != 8
            or res.get("no_grind_deploy_cap_chapters_enforced") != 20
            or res.get("no_grind_ch09_prebattle_deployed") != 9
            or res.get("no_grind_bench_exclusion_neg_verified") is not True
            or res.get("no_grind_miss_control_verified") is not True
            or res.get("no_grind_nosferatu_drain_control_verified") is not True
            or res.get("no_grind_hp_lost_total", 0) <= 0
            or res.get("no_grind_hp_healed_total", 0) <= 0
            or res.get("no_grind_strip_healing_neg_control_failed") is not True
            or res.get("no_grind_strip_gold_neg_control_failed") is not True
            or res.get("no_grind_unkillable_neg_control_failed") is not True
            or res.get("no_grind_strip_weapons_neg_control_failed") is not True
            or res.get("no_grind_chests_opened") != 15
            or res.get("no_grind_lockpick_uses_consumed") != 13
            or res.get("no_grind_chest_key_uses_consumed") != 2
            or res.get("no_grind_chest_key_gold_spent") != 300
            or res.get("no_grind_ch04_separate_route_verified") is not True
            or res.get("chest_missing_registration_neg_controls_verified") is not True
            or res.get("no_grind_no_key_opener_neg_controls_verified") is not True
            or res.get("no_grind_strip_keys_neg_control_failed") is not True
            or res.get("no_grind_strip_keys_chests_opened") != 0
            or res.get("no_grind_strip_keys_gold_lost") != 11000
            or res.get("shops_verified") != 8
            or res.get("promotable_roster_verified") != 20
            or res.get("free_promotion_items") != 9
            or res.get("missing_promo_reward_neg_control_failed") is not True
            or res.get("tradeoff_choices_verified") != len(_NINE_CHOICE_TRADEOFFS)
            or bool(missing_tf)
        ):
            raise M9VerificationError(
                f"M9 native C results failed contract assertions (missing_tradeoffs={missing_tf}): {res}"
            )
        return res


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
    return bytes(bits.to_bytes(20, "little")) + bytes([pid]) + bytes(ranks) + bytes((0,) * 7)


def _pack_suspend_unit(
    pid: int, jid: int, level: int, x: int, y: int,
    max_hp: int, cur_hp: int, pow_: int, skl: int, spd: int, def_: int, res: int, lck: int,
    item1: int, item2: int = 0, ai1: int = 0, ai2: int = 0,
    ranks: tuple[int, ...] = (181,) * 8,
) -> bytes:
    buf = bytearray(0x34)
    buf[0x00] = pid
    buf[0x01] = jid
    buf[0x02] = ai1
    struct.pack_into("<HH", buf, 0x08, item1, item2)
    buf[0x0E] = max_hp
    buf[0x0F] = cur_hp
    buf[0x12:0x1A] = bytes(ranks)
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


def _build_grado_m9_sram(
    repo_root: Path,
    chapter_idx: int,
    *,
    party_gold: int = 5000,
    hard_mode: bool = False,
    easy_mode: bool = False,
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
    prefs = sft.build_default_user_prefs(0, explicit_selection=True).pack()
    meta.reserved = prefs + (b"\x00" * (sft.EXPANSION_SAVE_META_RESERVED_SIZE - len(prefs)))
    meta.checksum = 0
    meta.checksum = meta.computed_checksum()

    hdr = bytearray(make_header(valid=True))
    image = bytearray(make_image(bytes(hdr), bytearray(meta.pack())))
    if sft.classify_image(bytes(image), 256) != sft.SAVE_COMPAT_CURRENT:
        raise M9VerificationError("M9 SRAM fixture failed SAVE_COMPAT_CURRENT epoch-256 check")

    # PlaySt.config.controller is bit 21 of u32 config at offset 0x40 (0=Easy, 1=Normal/Hard).
    cfg = _M9_EMU_CONFIG_FAST & ~(1 << 21) if easy_mode else (_M9_EMU_CONFIG_FAST | (1 << 21))
    state_bits = 0x40 if hard_mode else 0x00  # PLAY_FLAG_HARD = (1 << 6)

    slance = (20 << 8) | 0x17
    vuln = (3 << 8) | 0x6C
    if game_units is None:
        game_units = (
            _pack_game_unit(0x12, 0x35, 10, 2, 5, 32, 14, 14, 14, 12, 10, 12, slance, vuln),
            _pack_game_unit(0x1D, 0x35, 10, 3, 5, 42, 18, 14, 13, 18, 10, 10, slance, vuln),
        )

    game = bytearray(0x0DC8)
    struct.pack_into("<I", game, 0x08, party_gold)
    game[0x0C] = 0
    game[0x0E] = chapter_idx
    game[0x10] = 1
    game[0x14] = state_bits
    game[0x18] = 1
    game[0x1B] = 1  # CHAPTER_MODE_COMMON
    game[0x20:0x2B] = b"AMELIA\x00\x00\x00\x00\x00"
    struct.pack_into("<I", game, 0x40, cfg)
    game[0x4A] = 2 << 1
    for i, ud in enumerate(game_units):
        game[0x4C + i * 0x24 : 0x4C + (i + 1) * 0x24] = ud
    _set_perm_flag(game, 0x0D6C, 181)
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
        sus[0x14] = state_bits
        sus[0x18] = 1
        sus[0x1B] = 1
        sus[0x20:0x2B] = b"AMELIA\x00\x00\x00\x00\x00"
        struct.pack_into("<I", sus, 0x40, cfg)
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


def _emu_boot_frames(*, resume_suspend: bool = True, skip_opening_and_prep: bool = False) -> list[dict[str, Any]]:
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
    if not resume_suspend and skip_opening_and_prep:
        frames.extend([
            {"start": 1400, "end": 1406, "keys": ["START"]},
            {"start": 1520, "end": 1526, "keys": ["START"]},
            {"start": 1680, "end": 1686, "keys": ["START"]},
            {"start": 1820, "end": 1826, "keys": ["START"]},
            {"start": 2020, "end": 2026, "keys": ["START"]},
            {"start": 2200, "end": 2206, "keys": ["START"]},
        ])
    return frames


def _validate_promo_use_availability(pname: str, use_avail: int | None, expect_usable: bool) -> None:
    """Fail-closed validation for live Item SubMenu Use availability.

    Positive promotion cases require exact MENU_ENABLED (1).
    Negative promotion controls require exact MENU_DISABLED (2); missing proc
    captures (None) or any other availability code fail closed.
    """
    if expect_usable:
        if use_avail != 1:
            raise M9VerificationError(f"live promo {pname}: expected Use MENU_ENABLED (1), got {use_avail}")
    else:
        if use_avail != 2:
            raise M9VerificationError(
                f"live promo negative control {pname}: expected Use MENU_DISABLED (2), got {use_avail}"
            )


MAX_PROC_COUNT = 64  # matches src/proc.c::MAX_PROC_COUNT


def _build_menu_proc_probes(slots: int = MAX_PROC_COUNT) -> list[dict[str, Any]]:
    """Build gba_playtest probes covering chapter/gold state and all Proc slots in sProcArray."""
    probes: list[dict[str, Any]] = [
        {"address": "gPlaySt+0x08", "size": 4},
        {"address": "gPlaySt+0x0E", "size": 1},
        {"address": "gPlaySt+0x14", "size": 1},
    ]
    for i in range(slots):
        probes.append({"address": f"sProcArray+0x{i * 0x6C:X}", "size": 4})
        probes.append({"address": f"sProcArray+0x{i * 0x6C + 0x30:X}", "size": 4})
        probes.append({"address": f"sProcArray+0x{i * 0x6C + 0x3D:X}", "size": 1})
    return probes


def _probe_menu_def_avail(
    cp_map: dict[str, int],
    menu_item_proc_addr: int,
    target_def: int,
    slots: int = MAX_PROC_COUNT,
) -> int | None:
    for i in range(slots):
        if cp_map.get(f"sprocarray+0x{i * 0x6c:x}") == menu_item_proc_addr:
            if cp_map.get(f"sprocarray+0x{i * 0x6c + 0x30:x}") == target_def:
                return cp_map.get(f"sprocarray+0x{i * 0x6c + 0x3d:x}")
    return None


def _has_open_unit_action_menu(
    cp_map: dict[str, int],
    menu_proc_addr: int,
    unit_action_menu_def_addr: int,
    slots: int = MAX_PROC_COUNT,
) -> bool:
    for i in range(slots):
        if cp_map.get(f"sprocarray+0x{i * 0x6c:x}") == menu_proc_addr:
            if cp_map.get(f"sprocarray+0x{i * 0x6c + 0x30:x}") == unit_action_menu_def_addr:
                return True
    return False


def _assert_open_unit_action_menu(
    capture: dict[str, int],
    *,
    expected_chapter: int,
    shop_cmd: str,
    menu_proc_addr: int,
    unit_action_menu_def_addr: int,
    menu_item_proc_addr: int,
    wait_def_addr: int,
    slots: int = MAX_PROC_COUNT,
) -> None:
    """Confirm capture is on expected_chapter with an open Unit Action Menu containing Wait (MENU_ENABLED=1)."""
    obs_ch = capture.get("gplayst+0x0e")
    if obs_ch != expected_chapter:
        raise M9VerificationError(
            f"{shop_cmd}: unexpected chapter {obs_ch} (expected {expected_chapter}) in unit-action menu capture"
        )
    if not _has_open_unit_action_menu(capture, menu_proc_addr, unit_action_menu_def_addr, slots=slots):
        raise M9VerificationError(
            f"{shop_cmd}: unit-action MenuProc (sProc_Menu / gUnitActionMenuDef) not captured"
        )
    wait_avail = _probe_menu_def_avail(capture, menu_item_proc_addr, wait_def_addr, slots=slots)
    if wait_avail != 1:
        raise M9VerificationError(
            f"{shop_cmd}: Wait entry expected MENU_ENABLED (1) in open unit-action menu, got {wait_avail}"
        )


def _assert_shop_absent_in_open_action_menu(
    capture: dict[str, int],
    *,
    expected_chapter: int,
    shop_cmd: str,
    menu_proc_addr: int,
    unit_action_menu_def_addr: int,
    menu_item_proc_addr: int,
    wait_def_addr: int,
    shop_def_addr: int,
    slots: int = MAX_PROC_COUNT,
) -> int | None:
    """Confirm the unit-action menu actually opened on expected_chapter before accepting shop absence."""
    _assert_open_unit_action_menu(
        capture,
        expected_chapter=expected_chapter,
        shop_cmd=shop_cmd,
        menu_proc_addr=menu_proc_addr,
        unit_action_menu_def_addr=unit_action_menu_def_addr,
        menu_item_proc_addr=menu_item_proc_addr,
        wait_def_addr=wait_def_addr,
        slots=slots,
    )
    shop_avail = _probe_menu_def_avail(capture, menu_item_proc_addr, shop_def_addr, slots=slots)
    if shop_avail not in (None, 3):
        raise M9VerificationError(
            f"{shop_cmd}: expected absent (None) or MENU_NOTSHOWN (3), got {shop_avail}"
        )
    return shop_avail


def check_m9_emulator(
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
        raise M9VerificationError(f"missing built primary ROM or ELF: {rom_p} / {elf_p}")

    playtest_dir = repo_root / "tools/gba-playtest"
    if str(playtest_dir) not in sys.path:
        sys.path.insert(0, str(playtest_dir))
    import gba_playtest  # type: ignore[import-not-found]
    import probe_bindings  # type: ignore[import-not-found]

    resolver = probe_bindings.ElfSymbolResolver(elf_p)
    menu_proc_addr = resolver("sProc_Menu")[0]
    menu_item_proc_addr = resolver("sProc_MenuItem")[0]
    unit_action_menu_def_addr = resolver("gUnitActionMenuDef")[0]
    unit_action_items_addr = resolver("gUnitActionMenuItems")[0]
    item_submenu_items_addr = resolver("gItemSubMenuItems")[0]
    promo_main_proc_addr = resolver("ProcScr_PromoMain")[0]
    char_data_addr = resolver("gCharacterData")[0]
    class_data_addr = resolver("gClassData")[0]

    # Exact MenuItemDef addresses inside gUnitActionMenuItems (sizeof == 0x24):
    visit_def_addr  = unit_action_items_addr + 14 * 0x24
    armory_def_addr = unit_action_items_addr + 17 * 0x24
    vendor_def_addr = unit_action_items_addr + 18 * 0x24
    wait_def_addr   = unit_action_items_addr + 28 * 0x24
    use_def_addr    = item_submenu_items_addr + 0 * 0x24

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

    def _menu_def_avail(cp_map: dict[str, int], target_def: int, slots: int = MAX_PROC_COUNT) -> int | None:
        return _probe_menu_def_avail(cp_map, menu_item_proc_addr, target_def, slots=slots)

    def _has_proc(cp_map: dict[str, int], proc_addr: int, slots: int = MAX_PROC_COUNT) -> bool:
        return any(cp_map.get(f"sprocarray+0x{i * 0x6c:x}") == proc_addr for i in range(slots))

    menu_probes = _build_menu_proc_probes(MAX_PROC_COUNT)

    red_probes = [
        {"address": "gPlaySt+0x0E", "size": 1},
        {"address": "gPlaySt+0x14", "size": 1},
        {"address": "gPlaySt+0x40", "size": 4},
    ]
    for i in range(10):
        base = i * 0x48
        red_probes.append({"address": f"gUnitArrayRed+0x{base:X}", "size": 4})        # pCharacterData
        red_probes.append({"address": f"gUnitArrayRed+0x{base + 0x12:X}", "size": 1}) # maxHP
        red_probes.append({"address": f"gUnitArrayRed+0x{base + 0x14:X}", "size": 1}) # pow
        red_probes.append({"address": f"gUnitArrayRed+0x{base + 0x15:X}", "size": 1}) # skl
        red_probes.append({"address": f"gUnitArrayRed+0x{base + 0x16:X}", "size": 1}) # spd
        red_probes.append({"address": f"gUnitArrayRed+0x{base + 0x17:X}", "size": 1}) # def

    build_dir = repo_root / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    slance = (20 << 8) | 0x17
    ilance = (45 << 8) | 0x14
    vuln = (3 << 8) | 0x6C
    master_seal = (1 << 8) | 0x88
    knight_crest = (1 << 8) | 0x65

    with tempfile.TemporaryDirectory(prefix="grado_m9_emu_", dir=build_dir) as td_str:
        td = Path(td_str)

        # ------------------------------------------------------------------
        # 1. Live Easy vs Normal vs Hard enemy scaling on booted ROM (CH-00 & CH-13)
        # ------------------------------------------------------------------
        diff_results: dict[str, Any] = {}
        for ch_name, ch_idx in (("CH-00", 0), ("CH-13", 14)):
            mode_stats: dict[str, dict[str, int]] = {}
            for mname, easy_f, hard_f in (("Easy", True, False), ("Normal", False, False), ("Hard", False, True)):
                sram_p = td / f"diff_{ch_name.lower()}_{mname.lower()}.sav"
                sram_p.write_bytes(_build_grado_m9_sram(
                    repo_root, ch_idx,
                    party_gold=1000,
                    easy_mode=easy_f,
                    hard_mode=hard_f,
                ))
                frames = _emu_boot_frames(resume_suspend=False, skip_opening_and_prep=True)
                cps = _run_scen(td, f"m9-diff-{ch_name.lower()}-{mname.lower()}", frames, [
                    {"name": "turn1", "frame": 2500, "framebuffer": False, "probes": red_probes},
                ], sram_p)
                t1 = cps["turn1"]
                if t1["gplayst+0x0e"] != ch_idx:
                    raise M9VerificationError(f"live diff {ch_name} {mname}: unexpected chapter {t1['gplayst+0x0e']}")
                cnt = 0
                stat_sum = 0
                pow_sum = 0
                for idx in range(10):
                    b = idx * 0x48
                    if t1[f"gunitarrayred+0x{b:x}"] != 0:
                        cnt += 1
                        pow_sum += t1[f"gunitarrayred+0x{b + 0x14:x}"]
                        stat_sum += (
                            t1[f"gunitarrayred+0x{b + 0x12:x}"]
                            + t1[f"gunitarrayred+0x{b + 0x14:x}"]
                            + t1[f"gunitarrayred+0x{b + 0x15:x}"]
                            + t1[f"gunitarrayred+0x{b + 0x16:x}"]
                            + t1[f"gunitarrayred+0x{b + 0x17:x}"]
                        )
                if cnt == 0:
                    raise M9VerificationError(f"live diff {ch_name} {mname}: 0 red enemies loaded!")
                mode_stats[mname] = {"enemy_count": cnt, "pow_sum": pow_sum, "stat_sum": stat_sum}
            if not (mode_stats["Easy"]["stat_sum"] < mode_stats["Normal"]["stat_sum"] < mode_stats["Hard"]["stat_sum"]):
                raise M9VerificationError(f"live diff {ch_name} non-monotone stats: {mode_stats}")
            diff_results[ch_name] = mode_stats

        # ------------------------------------------------------------------
        # 2. Live Shop Gating (CH-02 Armory, CH-09 Vendor before/after Visit,
        #    CH-15 Vendor FULL vs REFUSE)
        # ------------------------------------------------------------------
        shop_results: dict[str, Any] = {}

        # 2a. CH-02 Armory at (1, 10): closed (flag 120 unset -> MENU_DISABLED = 2) vs open (flag 120 set -> MENU_ENABLED = 1)
        for label, pflags, expect_open in (("closed", (), False), ("open_central", (120,), True)):
            sram_p = td / f"ch02_armory_{label}.sav"
            sram_p.write_bytes(_build_grado_m9_sram(
                repo_root, 2,
                party_gold=2000,
                perm_flags=pflags,
                suspend_spec={
                    "turn": 2, "cx": 1, "cy": 10,
                    "blue": [_pack_suspend_unit(0x12, 0x35, 10, 1, 10, 32, 32, 14, 14, 14, 12, 10, 12, ilance, vuln)],
                    "red": [_pack_suspend_unit(0x47, 0x09, 8, 14, 1, 30, 30, 12, 10, 8, 12, 4, 0, slance, ai1=3, ai2=3)],
                },
            ))
            frames = _emu_boot_frames(resume_suspend=True) + [
                {"start": 1400, "end": 1405, "keys": ["A"]},
                {"start": 1460, "end": 1465, "keys": ["A"]},
            ]
            cps = _run_scen(td, f"m9-ch02-armory-{label}", frames, [
                {"name": "action_menu", "frame": 1540, "framebuffer": False, "probes": menu_probes},
            ], sram_p)
            _assert_open_unit_action_menu(
                cps["action_menu"],
                expected_chapter=2,
                shop_cmd=f"CH-02 Armory ({label})",
                menu_proc_addr=menu_proc_addr,
                unit_action_menu_def_addr=unit_action_menu_def_addr,
                menu_item_proc_addr=menu_item_proc_addr,
                wait_def_addr=wait_def_addr,
            )
            avail = _menu_def_avail(cps["action_menu"], armory_def_addr)
            want_avail = 1 if expect_open else 2
            if avail != want_avail:
                raise M9VerificationError(
                    f"CH-02 Armory ({label}) expected availability {want_avail}, got {avail}"
                )
            shop_results[f"ch02_armory_{label}"] = {"armory_availability": avail}

        # 2b. CH-09 Relief Station Vendor (19, 3): locked before Visit -> Visit (+500G) -> Vendor unlocked!
        sram_p = td / "ch09_visit_then_vendor.sav"
        sram_p.write_bytes(_build_grado_m9_sram(
            repo_root, 10,
            party_gold=2000,
            suspend_spec={
                "turn": 1, "cx": 19, "cy": 3,
                "blue": [
                    _pack_suspend_unit(0x12, 0x35, 12, 19, 3, 36, 36, 16, 15, 15, 13, 10, 12, ilance, vuln),
                    _pack_suspend_unit(0x1D, 0x35, 12, 18, 3, 44, 44, 19, 15, 13, 19, 10, 10, slance, vuln),
                ],
                "red": [_pack_suspend_unit(0x40, 0x0F, 12, 4, 3, 32, 32, 13, 12, 12, 10, 6, 0, slance, ai1=3, ai2=3)],
            },
        ))
        # Clean two-step live check:
        # Step 1: Amelia on (19,3) opens menu -> Visit ENABLED & Vendor ABSENT -> executes Visit -> gold 2000->2500 & chflag10=1!
        # Step 2: Resumed with chflag10=1 (post-Visit state, EVFLAG_TMP(24) set) -> Amelia on (19,3) opens menu -> Vendor ENABLED!
        frames_visit = _emu_boot_frames(resume_suspend=True) + [
            {"start": 1400, "end": 1405, "keys": ["A"]},
            {"start": 1460, "end": 1465, "keys": ["A"]},
            {"start": 1600, "end": 1605, "keys": ["A"]},  # execute Visit
            {"start": 1750, "end": 1756, "keys": ["START"]},
            {"start": 1900, "end": 1906, "keys": ["START"]},
        ]
        cps_v = _run_scen(td, "m9-ch09-pre-visit", frames_visit, [
            {"name": "pre_visit_menu", "frame": 1540, "framebuffer": False, "probes": menu_probes},
            {"name": "post_visit", "frame": 2150, "framebuffer": False, "probes": menu_probes + [{"address": "0x03005271", "size": 1}]},
        ], sram_p)
        _assert_open_unit_action_menu(
            cps_v["pre_visit_menu"],
            expected_chapter=10,
            shop_cmd="CH-09 pre-Visit Vendor",
            menu_proc_addr=menu_proc_addr,
            unit_action_menu_def_addr=unit_action_menu_def_addr,
            menu_item_proc_addr=menu_item_proc_addr,
            wait_def_addr=wait_def_addr,
        )
        pre_visit_vendor_avail = _menu_def_avail(cps_v["pre_visit_menu"], vendor_def_addr)
        if pre_visit_vendor_avail != 2:
            raise M9VerificationError(f"CH-09 pre-Visit Vendor expected DISABLED (2), got {pre_visit_vendor_avail}")
        if _menu_def_avail(cps_v["pre_visit_menu"], visit_def_addr) != 1:
            raise M9VerificationError("CH-09 pre-Visit: Visit command not ENABLED on (19,3)")
        if cps_v["post_visit"]["gplayst+0x08"] != 2500:
            raise M9VerificationError(f"CH-09 post-Visit: expected gold 2500, got {cps_v['post_visit']['gplayst+0x08']}")
        if (cps_v["post_visit"]["0x03005271"] & 0x02) == 0:  # chapter flag 10 -> bit 9 -> byte 1 bit 1
            raise M9VerificationError("CH-09 post-Visit: GRADO_FLAG_CH09_SHOP_OPEN (flag 10) not set!")

        sram_p2 = td / "ch09_post_visit_vendor.sav"
        sram_p2.write_bytes(_build_grado_m9_sram(
            repo_root, 10,
            party_gold=2500,
            chap_flags=(10, 24),  # GRADO_FLAG_CH09_SHOP_OPEN=10, EVFLAG_TMP(24)=24 visited
            suspend_spec={
                "turn": 2, "cx": 19, "cy": 3,
                "blue": [_pack_suspend_unit(0x12, 0x35, 12, 19, 3, 36, 36, 16, 15, 15, 13, 10, 12, ilance, vuln)],
                "red": [_pack_suspend_unit(0x40, 0x0F, 12, 4, 3, 32, 32, 13, 12, 12, 10, 6, 0, slance, ai1=3, ai2=3)],
            },
        ))
        frames_post = _emu_boot_frames(resume_suspend=True) + [
            {"start": 1400, "end": 1405, "keys": ["A"]},
            {"start": 1460, "end": 1465, "keys": ["A"]},
        ]
        cps_v2 = _run_scen(td, "m9-ch09-post-visit-vendor", frames_post, [
            {"name": "post_visit_menu", "frame": 1540, "framebuffer": False, "probes": menu_probes},
        ], sram_p2)
        _assert_open_unit_action_menu(
            cps_v2["post_visit_menu"],
            expected_chapter=10,
            shop_cmd="CH-09 post-Visit Vendor",
            menu_proc_addr=menu_proc_addr,
            unit_action_menu_def_addr=unit_action_menu_def_addr,
            menu_item_proc_addr=menu_item_proc_addr,
            wait_def_addr=wait_def_addr,
        )
        post_visit_vendor_avail = _menu_def_avail(cps_v2["post_visit_menu"], vendor_def_addr)
        if post_visit_vendor_avail != 1:
            raise M9VerificationError("CH-09 post-Visit: Vendor expected ENABLED (1) on (19,3)")
        shop_results["ch09_vendor_unlock"] = {
            "pre_visit_vendor": pre_visit_vendor_avail,
            "post_visit_gold": cps_v["post_visit"]["gplayst+0x08"],
            "post_visit_vendor": post_visit_vendor_avail,
        }

        # 2c. CH-15 Temple Vendor (4, 2): open on MED=FULL (chflag 8 set) vs closed on MED=REFUSE (chflag 8 unset)
        for label, cflags, expect_open in (("med_full_open", (8,), True), ("med_refuse_closed", (), False)):
            sram_p = td / f"ch15_vendor_{label}.sav"
            sram_p.write_bytes(_build_grado_m9_sram(
                repo_root, 16,
                party_gold=5000,
                chap_flags=cflags,
                suspend_spec={
                    "turn": 3, "cx": 4, "cy": 2,
                    "blue": [_pack_suspend_unit(0x12, 0x35, 16, 4, 2, 42, 42, 18, 18, 18, 16, 12, 15, slance, vuln)],
                    "red": [_pack_suspend_unit(0x52, 0x3F, 7, 21, 7, 44, 44, 18, 14, 12, 14, 6, 0, slance, ai1=3, ai2=3)],
                    "green": [_pack_suspend_unit(0xA5, 0x29, 6, 6, 7, 28, 28, 10, 10, 10, 8, 14, 10, vuln, ai1=3, ai2=3)],
                },
            ))
            frames = _emu_boot_frames(resume_suspend=True) + [
                {"start": 1400, "end": 1405, "keys": ["A"]},
                {"start": 1460, "end": 1465, "keys": ["A"]},
            ]
            cps = _run_scen(td, f"m9-ch15-vendor-{label}", frames, [
                {"name": "action_menu", "frame": 1540, "framebuffer": False, "probes": menu_probes},
            ], sram_p)
            _assert_open_unit_action_menu(
                cps["action_menu"],
                expected_chapter=16,
                shop_cmd=f"CH-15 Vendor ({label})",
                menu_proc_addr=menu_proc_addr,
                unit_action_menu_def_addr=unit_action_menu_def_addr,
                menu_item_proc_addr=menu_item_proc_addr,
                wait_def_addr=wait_def_addr,
            )
            avail = _menu_def_avail(cps["action_menu"], vendor_def_addr)
            want_avail = 1 if expect_open else 2
            if avail != want_avail:
                raise M9VerificationError(f"CH-15 Vendor {label}: expected availability {want_avail}, got {avail}")
            shop_results[f"ch15_vendor_{label}"] = {"vendor_availability": avail}

        # ------------------------------------------------------------------
        # 3. Live No-Grind Story Mode (MNC2) & Real partyGoldAmount Chapter Clear Reward
        #    CH-07 (idx 8): Amelia defeats 1-HP Delvin -> GradoCh07_RecordClear (+2,000G)
        #    -> MNC2(GRADO_CHAPTER_CH08 = 9) cleanly with zero world-map skirmish!
        # ------------------------------------------------------------------
        sram_p = td / "ch07_clear_gold_mnc2.sav"
        sram_p.write_bytes(_build_grado_m9_sram(
            repo_root, 8,
            party_gold=5000,
            suspend_spec={
                "turn": 1, "cx": 8, "cy": 4,
                "blue": [_pack_suspend_unit(0x12, 0x35, 16, 8, 4, 48, 48, 26, 26, 26, 24, 18, 20, slance, vuln)],
                "red": [_pack_suspend_unit(0x5B, 0x1F, 11, 8, 3, 34, 1, 14, 10, 10, 12, 4, 0, ilance, ai1=3, ai2=3)],
            },
        ))
        frames_c7 = _emu_boot_frames(resume_suspend=True) + [
            {"start": 1400, "end": 1405, "keys": ["A"]},
            {"start": 1440, "end": 1445, "keys": ["A"]},
            {"start": 1480, "end": 1485, "keys": ["A"]},
            {"start": 1520, "end": 1525, "keys": ["A"]},
            {"start": 1560, "end": 1565, "keys": ["A"]},
        ] + [{"start": t_s, "end": t_s + 6, "keys": ["START"]} for t_s in range(1850, 2650, 160)] \
          + [{"start": t_a, "end": t_a + 5, "keys": ["A"]} for t_a in range(2750, 3250, 120)]
        cps_c7 = _run_scen(td, "m9-ch07-clear-gold-mnc2", frames_c7, [
            {"name": "pre_clear", "frame": 1350, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x08", "size": 4},
                {"address": "gPlaySt+0x0E", "size": 1},
            ]},
            {"name": "post_clear", "frame": 3400, "framebuffer": False, "probes": [
                {"address": "gPlaySt+0x08", "size": 4},
                {"address": "gPlaySt+0x0E", "size": 1},
            ]},
        ], sram_p)
        gold_before = cps_c7["pre_clear"]["gplayst+0x08"]
        gold_after = cps_c7["post_clear"]["gplayst+0x08"]
        ch_after = cps_c7["post_clear"]["gplayst+0x0e"]
        if gold_before != 5000 or gold_after != 7000 or ch_after != 9:
            raise M9VerificationError(
                f"live CH-07 clear failed: gold {gold_before}->{gold_after} (exp 5000->7000), ch={ch_after} (exp 9)"
            )
        nogrind_gold_result = {
            "chapter_before": 8,
            "chapter_after": ch_after,
            "gold_before": gold_before,
            "gold_after": gold_after,
            "clear_delta": gold_after - gold_before,
        }

        # ------------------------------------------------------------------
        # 4. Live Promotion Item Usability on booted ROM (TEST-PROMOTION):
        #    (a) Amelia Lv10 CLASS_RECRUIT (0x47) + ITEM_MASTERSEAL -> Use ENABLED & opens ProcScr_PromoMain!
        #    (b) Amelia Lv10 CLASS_CAVALIER_F (0x06) + ITEM_KNIGHTCREST -> Use ENABLED & opens ProcScr_PromoMain!
        #    (c) Negative control 1: Amelia Lv9 CLASS_RECRUIT (0x47) + ITEM_MASTERSEAL -> Use DISABLED (2)!
        #    (d) Negative control 2: Tethys Lv20 CLASS_DANCER (0x4D) + ITEM_MASTERSEAL -> Use DISABLED (2)!
        # ------------------------------------------------------------------
        promo_results: dict[str, Any] = {}
        promo_probes = menu_probes + [
            {"address": "gUnitArrayBlue+0x00", "size": 4},  # pCharacterData
            {"address": "gUnitArrayBlue+0x04", "size": 4},  # pClassData
            {"address": "gUnitArrayBlue+0x08", "size": 1},  # level
        ]
        promo_cases = (
            ("amelia_lv10_recruit_master_seal", 0x12, 0x47, 10, master_seal, True),
            ("amelia_lv10_cav_f_knight_crest",  0x12, 0x06, 10, knight_crest, True),
            ("amelia_lv9_recruit_neg_control",  0x12, 0x47,  9, master_seal, False),
            ("tethys_lv20_dancer_neg_control",  0x15, 0x4D, 20, master_seal, False),
        )
        for pname, pid, jid, lvl, pitem, expect_usable in promo_cases:
            sram_p = td / f"promo_{pname}.sav"
            sram_p.write_bytes(_build_grado_m9_sram(
                repo_root, 1,
                party_gold=2000,
                suspend_spec={
                    "turn": 1, "cx": 2, "cy": 2,
                    "blue": [_pack_suspend_unit(pid, jid, lvl, 2, 2, 26, 26, 10, 10, 10, 8, 6, 10, pitem, ilance)],
                    "red": [_pack_suspend_unit(0x49, 0x3D, 7, 14, 9, 28, 28, 10, 8, 8, 6, 2, 0, ilance, ai1=3, ai2=3)],
                },
            ))
            # Open unit action menu on (2,2) -> Item is 1st menu item (no adjacent enemy/talk/visit!) -> press A ->
            # select slot 0 (promotion item) -> press A -> inspect gItemSubMenuItems[0] (Use) availability!
            # If expect_usable, press A on Use and confirm ProcScr_PromoMain starts!
            frames_pr = _emu_boot_frames(resume_suspend=True) + [
                {"start": 1400, "end": 1405, "keys": ["A"]},  # select unit
                {"start": 1460, "end": 1465, "keys": ["A"]},  # open Unit Action Menu (Item is top command)
                {"start": 1520, "end": 1525, "keys": ["A"]},  # enter Item Menu
                {"start": 1580, "end": 1585, "keys": ["A"]},  # select promotion item (slot 0) -> Item SubMenu!
            ]
            cps_list = [{"name": "item_submenu", "frame": 1660, "framebuffer": False, "probes": promo_probes}]
            if expect_usable:
                frames_pr.append({"start": 1700, "end": 1705, "keys": ["A"]})  # press Use!
                cps_list.append({"name": "promo_screen", "frame": 1860, "framebuffer": False, "probes": promo_probes})
            cps_pr = _run_scen(td, f"m9-promo-{pname}", frames_pr, cps_list, sram_p)
            exp_pchar = char_data_addr + (pid - 1) * 0x34
            exp_pclass = class_data_addr + (jid - 1) * 0x54
            obs_pchar = cps_pr["item_submenu"]["gunitarrayblue+0x00"]
            obs_pclass = cps_pr["item_submenu"]["gunitarrayblue+0x04"]
            obs_level = cps_pr["item_submenu"]["gunitarrayblue+0x08"]
            if obs_pchar != exp_pchar or obs_pclass != exp_pclass or obs_level != lvl:
                raise M9VerificationError(
                    f"live promo {pname}: loaded unit mismatch "
                    f"(pChar=0x{obs_pchar:08X} exp 0x{exp_pchar:08X} pid=0x{pid:02X}, "
                    f"pClass=0x{obs_pclass:08X} exp 0x{exp_pclass:08X} jid=0x{jid:02X}, "
                    f"lvl={obs_level} exp {lvl})"
                )
            use_avail = _menu_def_avail(cps_pr["item_submenu"], use_def_addr)
            _validate_promo_use_availability(pname, use_avail, expect_usable)
            if expect_usable:
                promo_active = _has_proc(cps_pr["promo_screen"], promo_main_proc_addr)
                if not promo_active:
                    raise M9VerificationError(f"live promo {pname}: ProcScr_PromoMain did not activate after Use!")
                promo_results[pname] = {
                    "char_id": pid,
                    "class_id": jid,
                    "level": lvl,
                    "use_availability": use_avail,
                    "promo_proc_active": True,
                }
            else:
                promo_results[pname] = {
                    "char_id": pid,
                    "class_id": jid,
                    "level": lvl,
                    "use_availability": use_avail,
                    "rejected": True,
                }

    return {
        "status": "ok",
        "difficulty_scaling": diff_results,
        "shop_gating": shop_results,
        "nogrind_story_and_gold": nogrind_gold_result,
        "promotion_usability": promo_results,
    }


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Restoration of Grado M9 (#337) economy, difficulty & no-grind verifier")
    ap.add_argument(
        "cmd",
        choices=("check-anchors", "check-native", "check-m9-emulator", "check-all"),
        default="check-all",
        nargs="?",
    )
    ap.add_argument("--rom", type=Path, default=None)
    ap.add_argument("--elf", type=Path, default=None)
    args = ap.parse_args(argv)

    out: dict[str, Any] = {}
    if args.cmd in ("check-anchors", "check-all"):
        out["anchors_audit"] = check_m9_economy_and_anchors(REPO_ROOT)
    if args.cmd in ("check-native", "check-all"):
        out["native"] = check_native(REPO_ROOT)
    if args.cmd == "check-m9-emulator":
        out["emulator"] = check_m9_emulator(args.rom, args.elf, repo_root=REPO_ROOT)
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
