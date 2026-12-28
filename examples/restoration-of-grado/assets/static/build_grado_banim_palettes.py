#!/usr/bin/env python3
"""Deterministic generator and verifier for Restoration of Grado character battle animation palettes.

Authors 24 dedicated 5-bank (160-byte) GBA RGB555 `.agbpal` character battle
animation palette files under `graphics/banim/character_palette/grado/` for the
8 New Original Grado Playable Characters across their complete Tier-1 + dual
Tier-2 promotion trees, derived directly from their shipped in-game portraits
(`graphics/portraits/grado/<slug>/`) and OP character arts
(`graphics/op_anim/grado/OpAnim{Perrin,Reva,Vera}.*`).

Each `.agbpal` follows the exact FE8 5-bank structure:
  - Bank 0 (Player): character's authored battle animation palette
  - Bank 1 (Enemy):  same character hair/skin/non-faction colors with class Enemy-red faction indices
  - Bank 2 (NPC):    same character hair/skin/non-faction colors with class NPC-green faction indices
  - Bank 3 (P4):     same character hair/skin/non-faction colors with class Link-Arena-P4 slate indices
  - Bank 4 (Indep):  identical to Bank 0 (used by `ApplyBanimUniquePalette`)
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import struct
import sys

REPO_ROOT = Path(__file__).resolve().parents[4]
STOCK_PAL_DIR = REPO_ROOT / "graphics/banim/character_palette"
GRADO_PAL_DIR = STOCK_PAL_DIR / "grado"

RGB = tuple[int, int, int]


@dataclass(frozen=True)
class GradoBanimPaletteSpec:
    slug: str
    character_macro: str
    portrait_slug: str
    class_macro: str
    config_slot: int
    table_index: int  # 0-based index in character_battle_animation_palette_table[] (108..131)
    abbr: str         # 3-char table tag (matching vanilla convention)
    symbol: str       # C symbol name in data_banim_pal.c / banim_pal_chara.c
    template: str     # Vanilla FE8 character .agbpal stem for the same exact class
    faction_indices: tuple[int, ...]  # Indices that take Enemy/NPC/P4 faction colors from template
    bank0_overrides: dict[int, RGB]   # Authored Bank 0 (Player) RGB overrides


def rgb_to_bgr555(rgb: RGB) -> int:
    r, g, b = rgb
    for ch in (r, g, b):
        if not (0 <= ch <= 255):
            raise ValueError(f"RGB channel out of range: {rgb}")
    return ((r >> 3) & 0x1F) | (((g >> 3) & 0x1F) << 5) | (((b >> 3) & 0x1F) << 10)


def bgr555_to_rgb(val: int) -> RGB:
    return ((val & 0x1F) * 8, ((val >> 5) & 0x1F) * 8, ((val >> 10) & 0x1F) * 8)


def _load_template_banks(template_stem: str) -> list[list[int]]:
    raw = (STOCK_PAL_DIR / f"{template_stem}.agbpal").read_bytes()
    if len(raw) != 160:
        raise ValueError(f"Expected 160-byte template palette, got {len(raw)} for {template_stem}")
    return [
        [struct.unpack_from("<H", raw, b * 32 + i * 2)[0] for i in range(16)]
        for b in range(5)
    ]


# All 24 authored Restoration of Grado original-character battle animation palettes
# (8 original playable characters x 3 promotion-tree classes, appended at table indices 108..131).
GRADO_BANIM_PALETTE_SPECS: tuple[GradoBanimPaletteSpec, ...] = (
    # =========================================================================
    # 1. ODO (CHARACTER_GILLIAM, portrait 110)
    #    Portrait: dark reddish-brown hair, royal cobalt-blue plate armor,
    #              bright imperial gold trim, crimson under-tunic/collar.
    # =========================================================================
    GradoBanimPaletteSpec(
        slug="odo",
        character_macro="CHARACTER_GILLIAM",
        portrait_slug="odo",
        class_macro="CLASS_ARMOR_KNIGHT",
        config_slot=1,
        table_index=108,
        abbr="odo",
        symbol="banim_pal_grado_odo_kn",
        template="banim_pal_gil",
        faction_indices=(1, 2, 3, 4, 5, 6, 9, 12),
        bank0_overrides={
            # [1..6] Royal cobalt-blue plate ramp (darkest -> bright specular)
            1: (16, 40, 96),
            2: (24, 56, 128),
            3: (48, 80, 152),
            4: (112, 144, 208),
            5: (64, 104, 176),
            6: (184, 208, 248),
            # [8,9] Imperial gold shield rim & chest trim
            8: (200, 168, 72),
            9: (248, 224, 104),
        },
    ),
    GradoBanimPaletteSpec(
        slug="odo",
        character_macro="CHARACTER_GILLIAM",
        portrait_slug="odo",
        class_macro="CLASS_GENERAL",
        config_slot=3,
        table_index=109,
        abbr="odo",
        symbol="banim_pal_grado_odo_gn",
        template="banim_pal_gil_2",
        faction_indices=(11, 12, 13, 14),
        bank0_overrides={
            # [2,3,6] Imperial gold shield & armor trim
            2: (248, 224, 112),
            3: (208, 176, 88),
            6: (152, 112, 48),
            # [4,5,7] Crimson inner cape / lining (from portrait collar)
            4: (176, 48, 40),
            5: (128, 24, 24),
            7: (72, 16, 16),
            # [11..14] Royal cobalt-blue General plate (faction-swapped in banks 1..3)
            11: (152, 184, 232),
            12: (120, 152, 208),
            13: (64, 104, 168),
            14: (24, 48, 104),
        },
    ),
    GradoBanimPaletteSpec(
        slug="odo",
        character_macro="CHARACTER_GILLIAM",
        portrait_slug="odo",
        class_macro="CLASS_GREAT_KNIGHT",
        config_slot=4,
        table_index=110,
        abbr="odo",
        symbol="banim_pal_grado_odo_gk",
        template="banim_pal_gil_3",
        faction_indices=(5, 6, 7, 8, 9, 10, 11),
        bank0_overrides={
            # [5..8] Dark steel-slate armored warhorse barding
            5: (200, 200, 216),
            6: (144, 144, 168),
            7: (96, 96, 128),
            8: (56, 56, 88),
            # [9..11] Crimson cape & helmet plume
            9: (208, 72, 56),
            10: (168, 32, 32),
            11: (112, 16, 24),
            # [12..14] Royal cobalt-blue rider plate
            12: (120, 152, 208),
            13: (64, 104, 168),
            14: (24, 48, 104),
        },
    ),

    # =========================================================================
    # 2. PERRIN (CHARACTER_FORDE, portrait 112 + OpAnimPerrin)
    #    Portrait & OP Art: vivid crimson-red hair, crimson-ruby armor plate,
    #                       crisp white mantle/cape, brushed steel-blue accents.
    # =========================================================================
    GradoBanimPaletteSpec(
        slug="perrin",
        character_macro="CHARACTER_FORDE",
        portrait_slug="perrin",
        class_macro="CLASS_CAVALIER",
        config_slot=1,
        table_index=111,
        abbr="per",
        symbol="banim_pal_grado_perrin_cv",
        template="banim_pal_for_3",
        faction_indices=(3, 5),
        bank0_overrides={
            # [3,5] Crisp silver-white saddle cloth & mantle accent (faction-swapped)
            3: (240, 240, 248),
            5: (168, 176, 192),
            # [6,7] Vivid crimson-red hair
            6: (224, 64, 56),
            7: (152, 16, 16),
            # [8..11] Crimson-ruby armor plate with crisp white specular
            8: (248, 216, 216),
            9: (208, 56, 56),
            10: (160, 16, 16),
            11: (88, 0, 16),
        },
    ),
    GradoBanimPaletteSpec(
        slug="perrin",
        character_macro="CHARACTER_FORDE",
        portrait_slug="perrin",
        class_macro="CLASS_PALADIN",
        config_slot=3,
        table_index=112,
        abbr="per",
        symbol="banim_pal_grado_perrin_pl",
        template="banim_pal_for_2",
        faction_indices=(6, 7, 12, 13, 14),
        bank0_overrides={
            # [3,5] Warm cream-palomino horse coat & mane
            3: (216, 176, 128),
            5: (248, 232, 184),
            # [6,7] Crisp white mantle/cape (OpAnimPerrin signature)
            6: (248, 248, 248),
            7: (184, 184, 200),
            # [8..11] Vivid crimson-ruby armor plate
            8: (248, 208, 208),
            9: (208, 56, 56),
            10: (160, 16, 16),
            11: (88, 0, 16),
            # [12..14] Brushed steel-white horse barding
            12: (232, 240, 248),
            13: (152, 176, 200),
            14: (88, 112, 136),
        },
    ),
    GradoBanimPaletteSpec(
        slug="perrin",
        character_macro="CHARACTER_FORDE",
        portrait_slug="perrin",
        class_macro="CLASS_GREAT_KNIGHT",
        config_slot=4,
        table_index=113,
        abbr="per",
        symbol="banim_pal_grado_perrin_gk",
        template="banim_pal_for",
        faction_indices=(5, 6, 7, 8, 9, 10, 11),
        bank0_overrides={
            # [5..8] Crisp silver-white armored horse barding
            5: (240, 240, 248),
            6: (192, 192, 208),
            7: (136, 144, 160),
            8: (80, 88, 104),
            # [9..11] Crisp white cape & plume
            9: (248, 248, 248),
            10: (200, 200, 216),
            11: (128, 136, 152),
            # [12..14] Vivid crimson-ruby rider plate
            12: (224, 72, 64),
            13: (168, 24, 24),
            14: (96, 8, 16),
        },
    ),

    # =========================================================================
    # 3. REVA (CHARACTER_ROSS, portrait 9 + OpAnimReva)
    #    Portrait & OP Art: warm chestnut-amber hair, deep forest-green
    #                       scarf/cloak, warm saddle-brown leather jerkin.
    # =========================================================================
    GradoBanimPaletteSpec(
        slug="reva",
        character_macro="CHARACTER_ROSS",
        portrait_slug="reva",
        class_macro="CLASS_ARCHER_F",
        config_slot=1,
        table_index=114,
        abbr="rev",
        symbol="banim_pal_grado_reva_ar",
        template="banim_pal_mer",
        faction_indices=(11, 12, 13, 14),
        bank0_overrides={
            # [5..7] Warm chestnut-amber hair
            5: (224, 152, 80),
            6: (192, 120, 24),
            7: (112, 56, 8),
            # [8,9] Warm tan / saddle-brown leather jerkin & sleeves
            8: (216, 176, 120),
            9: (160, 112, 64),
            # [11..14] Deep forest-green hunter cloak & outfit
            11: (160, 192, 120),
            12: (112, 152, 80),
            13: (72, 112, 56),
            14: (40, 72, 40),
        },
    ),
    GradoBanimPaletteSpec(
        slug="reva",
        character_macro="CHARACTER_ROSS",
        portrait_slug="reva",
        class_macro="CLASS_SNIPER_F",
        config_slot=3,
        table_index=115,
        abbr="rev",
        symbol="banim_pal_grado_reva_sn",
        template="banim_pal_mer_3",
        faction_indices=(11, 12, 13, 14),
        bank0_overrides={
            # [5..7] Warm chestnut-amber hair
            5: (224, 152, 80),
            6: (192, 120, 24),
            7: (112, 56, 8),
            # [8..10] Warm tan/saddle-brown leather tunic & boots
            8: (216, 176, 120),
            9: (160, 112, 64),
            10: (104, 64, 32),
            # [11..14] Deep forest-green flowing hunter's cloak
            11: (160, 192, 120),
            12: (104, 144, 72),
            13: (64, 104, 48),
            14: (32, 64, 40),
        },
    ),
    GradoBanimPaletteSpec(
        slug="reva",
        character_macro="CHARACTER_ROSS",
        portrait_slug="reva",
        class_macro="CLASS_RANGER_F",
        config_slot=4,
        table_index=116,
        abbr="rev",
        symbol="banim_pal_grado_reva_rn",
        template="banim_pal_mer_2",
        faction_indices=(8, 9, 10, 11),
        bank0_overrides={
            # [5,13] Warm saddle-brown leather inner jerkin
            5: (128, 80, 40),
            13: (184, 136, 80),
            # [6,7] Warm chestnut-amber hair
            6: (216, 144, 64),
            7: (136, 72, 16),
            # [8..11] Deep forest-green mounted hunter cloak
            8: (168, 200, 128),
            9: (112, 152, 80),
            10: (72, 112, 56),
            11: (40, 72, 40),
        },
    ),

    # =========================================================================
    # 4. REIN (CHARACTER_INNES, portrait 15)
    #    Portrait: deep indigo-navy spiky hair, midnight-navy hooded cloak,
    #              deep burgundy/wine-red lining & tunic, brown leather trim.
    # =========================================================================
    GradoBanimPaletteSpec(
        slug="rein",
        character_macro="CHARACTER_INNES",
        portrait_slug="rein",
        class_macro="CLASS_THIEF",
        config_slot=1,
        table_index=117,
        abbr="rei",
        symbol="banim_pal_grado_rein_th",
        template="banim_pal_com_3",
        faction_indices=(13, 14),
        bank0_overrides={
            3: (232, 168, 112),
            4: (40, 32, 56),
            # [5..7] Deep indigo-navy hair
            5: (104, 112, 168),
            6: (64, 72, 128),
            7: (32, 32, 72),
            # [11,12] Midnight indigo-navy hooded cloak
            11: (48, 56, 104),
            12: (88, 96, 144),
            # [13,14] Deep burgundy/wine-red scarf & lining (faction-swapped)
            13: (152, 48, 64),
            14: (88, 24, 40),
        },
    ),
    GradoBanimPaletteSpec(
        slug="rein",
        character_macro="CHARACTER_INNES",
        portrait_slug="rein",
        class_macro="CLASS_ASSASSIN",
        config_slot=3,
        table_index=118,
        abbr="rei",
        symbol="banim_pal_grado_rein_as",
        template="banim_pal_com",
        faction_indices=(12, 13, 14),
        bank0_overrides={
            4: (56, 32, 40),
            # [5,10] Deep burgundy/wine-red cloak lining & scarf
            5: (160, 56, 72),
            10: (96, 24, 40),
            # [6,7] Deep indigo-navy hair
            6: (88, 96, 152),
            7: (40, 48, 96),
            # [11] Warm brown leather boots/straps
            11: (136, 96, 64),
            # [12..14] Midnight indigo-navy primary outfit
            12: (96, 104, 152),
            13: (56, 64, 112),
            14: (24, 24, 64),
        },
    ),
    GradoBanimPaletteSpec(
        slug="rein",
        character_macro="CHARACTER_INNES",
        portrait_slug="rein",
        class_macro="CLASS_ROGUE",
        config_slot=4,
        table_index=119,
        abbr="rei",
        symbol="banim_pal_grado_rein_rg",
        template="banim_pal_com_2",
        faction_indices=(5, 6, 7),
        bank0_overrides={
            # [5..7] Midnight indigo-navy coat (faction-swapped)
            5: (104, 112, 160),
            6: (64, 72, 120),
            7: (32, 32, 72),
            # [8,9] Deep indigo-navy hair
            8: (88, 96, 152),
            9: (40, 40, 88),
            # [10,11] Dark slate-charcoal trousers/boots
            10: (96, 96, 112),
            11: (48, 48, 64),
            # [12..14] Deep burgundy/wine-red vest & scarf trim
            12: (168, 64, 72),
            13: (120, 32, 48),
            14: (72, 16, 32),
        },
    ),

    # =========================================================================
    # 5. VERA (CHARACTER_SYRENE, portrait 53 + OpAnimVera)
    #    Portrait & OP Art: deep royal-purple bob hair, deep cobalt-blue outer
    #                       robe/cape, rich crimson inner tunic, gold trim.
    # =========================================================================
    GradoBanimPaletteSpec(
        slug="vera",
        character_macro="CHARACTER_SYRENE",
        portrait_slug="vera",
        class_macro="CLASS_MAGE_F",
        config_slot=1,
        table_index=120,
        abbr="ver",
        symbol="banim_pal_grado_vera_mg",
        template="banim_pal_lut",
        faction_indices=(12, 13, 14),
        bank0_overrides={
            # [5..7] Deep royal-purple hair
            5: (152, 80, 176),
            6: (112, 40, 136),
            7: (56, 16, 72),
            # [8..10] Rich crimson inner tunic
            8: (208, 48, 64),
            9: (168, 16, 32),
            10: (96, 0, 24),
            # [11] Bright gold embroidery/trim
            11: (248, 192, 64),
            # [12..14] Deep royal cobalt-blue outer robe & cape
            12: (88, 112, 208),
            13: (48, 64, 160),
            14: (24, 32, 112),
        },
    ),
    GradoBanimPaletteSpec(
        slug="vera",
        character_macro="CHARACTER_SYRENE",
        portrait_slug="vera",
        class_macro="CLASS_SAGE_F",
        config_slot=3,
        table_index=121,
        abbr="ver",
        symbol="banim_pal_grado_vera_sg",
        template="banim_pal_lut_3",
        faction_indices=(12, 13, 14),
        bank0_overrides={
            # [5..7] Deep royal-purple hair
            5: (152, 80, 176),
            6: (112, 40, 136),
            7: (56, 16, 72),
            # [8..10] Rich crimson inner dress & mantle
            8: (216, 56, 72),
            9: (168, 16, 32),
            10: (96, 0, 24),
            # [11] Bright gold trim
            11: (248, 192, 64),
            # [12..14] Deep royal cobalt-blue outer robes
            12: (88, 112, 208),
            13: (48, 64, 160),
            14: (24, 32, 112),
        },
    ),
    GradoBanimPaletteSpec(
        slug="vera",
        character_macro="CHARACTER_SYRENE",
        portrait_slug="vera",
        class_macro="CLASS_MAGE_KNIGHT_F",
        config_slot=4,
        table_index=122,
        abbr="ver",
        symbol="banim_pal_grado_vera_mk",
        template="banim_pal_lut_2",
        faction_indices=(12, 13, 14),
        bank0_overrides={
            # [6,7] Deep royal-purple hair
            6: (144, 64, 168),
            7: (72, 24, 96),
            # [8,9] Rich crimson inner bodice/robe
            8: (192, 24, 48),
            9: (104, 8, 24),
            # [10,11] Bright gold collar & sash trim
            10: (248, 192, 64),
            11: (184, 128, 32),
            # [12..14] Deep royal cobalt-blue outer cloak & barding
            12: (88, 112, 208),
            13: (48, 64, 160),
            14: (24, 32, 112),
        },
    ),

    # =========================================================================
    # 6. FALK (CHARACTER_KYLE, portrait 58)
    #    Portrait: dark blue-black hair, dark steel-blue / slate-iron wyvern
    #              armor plate with bold crimson-red trim & piping.
    # =========================================================================
    GradoBanimPaletteSpec(
        slug="falk",
        character_macro="CHARACTER_KYLE",
        portrait_slug="falk",
        class_macro="CLASS_WYVERN_RIDER",
        config_slot=1,
        table_index=123,
        abbr="fal",
        symbol="banim_pal_grado_falk_wr",
        template="banim_pal_cug",
        faction_indices=(10, 11, 12, 13, 14),
        bank0_overrides={
            # [2,3] Bold crimson-red rider armor trim & cloak accent
            2: (144, 16, 32),
            3: (224, 56, 72),
            # [7..9] Weathered bone-slate wyvern belly & muted crimson-slate wing membrane
            7: (192, 176, 168),
            8: (120, 104, 104),
            9: (176, 80, 88),
            # [10..14] Dark steel-blue / slate-iron wyvern & rider plate
            10: (152, 168, 192),
            11: (112, 128, 152),
            12: (72, 88, 120),
            13: (48, 56, 80),
            14: (24, 24, 48),
        },
    ),
    GradoBanimPaletteSpec(
        slug="falk",
        character_macro="CHARACTER_KYLE",
        portrait_slug="falk",
        class_macro="CLASS_WYVERN_LORD",
        config_slot=3,
        table_index=124,
        abbr="fal",
        symbol="banim_pal_grado_falk_wl",
        template="banim_pal_cug_2",
        faction_indices=(10, 11, 12, 13, 14),
        bank0_overrides={
            1: (232, 232, 240),
            # [2,3] Bold crimson saddle & cape accent
            2: (120, 16, 32),
            3: (208, 48, 64),
            # [7..9] Bold crimson armor piping & muted crimson-slate wing membrane
            7: (208, 56, 72),
            8: (128, 24, 40),
            9: (176, 80, 88),
            # [10..14] Dark steel-blue / slate-iron wyvern & plate
            10: (152, 168, 192),
            11: (112, 128, 152),
            12: (72, 88, 120),
            13: (48, 56, 80),
            14: (24, 24, 48),
        },
    ),
    GradoBanimPaletteSpec(
        slug="falk",
        character_macro="CHARACTER_KYLE",
        portrait_slug="falk",
        class_macro="CLASS_WYVERN_KNIGHT",
        config_slot=4,
        table_index=125,
        abbr="fal",
        symbol="banim_pal_grado_falk_wk",
        template="banim_pal_cug_3",
        faction_indices=(10, 11, 12, 13, 14),
        bank0_overrides={
            # [7..9] Crimson trim & muted crimson-slate wing membrane
            7: (208, 56, 72),
            8: (128, 24, 40),
            9: (176, 80, 88),
            # [10..14] Dark steel-blue / slate-iron wyvern & plate
            10: (152, 168, 192),
            11: (112, 128, 152),
            12: (72, 88, 120),
            13: (48, 56, 80),
            14: (24, 24, 48),
        },
    ),

    # =========================================================================
    # 7. HALRIC (CHARACTER_GARCIA, portrait 61)
    #    Portrait: warm chestnut-brown messy hair, saddle-brown / rust-bronze
    #              leather vest & studded pauldron, warm sand-beige tunic.
    # =========================================================================
    GradoBanimPaletteSpec(
        slug="halric",
        character_macro="CHARACTER_GARCIA",
        portrait_slug="halric",
        class_macro="CLASS_FIGHTER",
        config_slot=1,
        table_index=126,
        abbr="hal",
        symbol="banim_pal_grado_halric_fg",
        template="banim_pal_gar_2",
        faction_indices=(12, 13, 14),
        bank0_overrides={
            # [6,7] Warm chestnut-brown hair
            6: (176, 96, 48),
            7: (96, 48, 24),
            # [12..14] Saddle-brown / rust-bronze leather vest & trousers
            12: (208, 136, 72),
            13: (152, 80, 40),
            14: (88, 48, 24),
        },
    ),
    GradoBanimPaletteSpec(
        slug="halric",
        character_macro="CHARACTER_GARCIA",
        portrait_slug="halric",
        class_macro="CLASS_HERO",
        config_slot=3,
        table_index=127,
        abbr="hal",
        symbol="banim_pal_grado_halric_hr",
        template="banim_pal_gar",
        faction_indices=(11, 12, 13),
        bank0_overrides={
            # [5..7] Warm chestnut-brown hair
            5: (200, 120, 56),
            6: (152, 80, 40),
            7: (88, 48, 24),
            # [11..13] Saddle-brown / rust-bronze leather armor & cloak
            11: (208, 136, 72),
            12: (152, 80, 40),
            13: (88, 48, 24),
            # [14] Warm sand-tan linen/leather accent
            14: (208, 168, 112),
        },
    ),
    GradoBanimPaletteSpec(
        slug="halric",
        character_macro="CHARACTER_GARCIA",
        portrait_slug="halric",
        class_macro="CLASS_WARRIOR",
        config_slot=4,
        table_index=128,
        abbr="hal",
        symbol="banim_pal_grado_halric_wr",
        template="banim_pal_gar_3",
        faction_indices=(12, 13, 14),
        bank0_overrides={
            # [8..10] Warm sand-beige worker tunic & trousers (from portrait shirt)
            8: (240, 216, 168),
            9: (192, 160, 112),
            10: (136, 112, 80),
            # [12..14] Saddle-brown / rust-bronze vest & pauldron
            12: (208, 128, 64),
            13: (152, 80, 40),
            14: (88, 48, 24),
        },
    ),

    # =========================================================================
    # 8. ELNA (CHARACTER_MOULDER, portrait 63)
    #    Portrait: warm golden-honey blonde hair with crimson ribbon, pure
    #              pearl-white clerical mantle & robes, crimson & gold trim.
    # =========================================================================
    GradoBanimPaletteSpec(
        slug="elna",
        character_macro="CHARACTER_MOULDER",
        portrait_slug="elna",
        class_macro="CLASS_CLERIC",
        config_slot=1,
        table_index=129,
        abbr="eln",
        symbol="banim_pal_grado_elna_cl",
        template="banim_pal_nat_2",
        faction_indices=(11, 12, 13, 14),
        bank0_overrides={
            # [1] Pure pearl-white apron/inner cloth
            1: (248, 248, 248),
            # [5..7] Warm golden-honey blonde hair
            5: (248, 208, 88),
            6: (224, 160, 40),
            7: (168, 96, 32),
            # [11..14] Pearl-white robes with rich crimson liturgical trim & collar
            11: (248, 248, 248),
            12: (200, 192, 224),
            13: (176, 48, 64),
            14: (120, 16, 40),
        },
    ),
    GradoBanimPaletteSpec(
        slug="elna",
        character_macro="CHARACTER_MOULDER",
        portrait_slug="elna",
        class_macro="CLASS_BISHOP_F",
        config_slot=3,
        table_index=130,
        abbr="eln",
        symbol="banim_pal_grado_elna_bs",
        template="banim_pal_nat",
        faction_indices=(8, 11, 12, 13, 14),
        bank0_overrides={
            # [5,6] Warm golden-honey blonde hair
            5: (248, 208, 88),
            6: (192, 112, 32),
            # [7] Bright gold brooch/trim
            7: (248, 200, 64),
            # [8] Crimson collar/trim accent
            8: (184, 48, 64),
            # [11..14] Pearl-white & crimson liturgical robes
            11: (248, 248, 248),
            12: (208, 200, 224),
            13: (168, 40, 56),
            14: (104, 16, 32),
        },
    ),
    GradoBanimPaletteSpec(
        slug="elna",
        character_macro="CHARACTER_MOULDER",
        portrait_slug="elna",
        class_macro="CLASS_VALKYRIE",
        config_slot=4,
        table_index=131,
        abbr="eln",
        symbol="banim_pal_grado_elna_vk",
        template="banim_pal_nat_3",
        faction_indices=(8, 9, 10, 11, 12, 13, 14),
        bank0_overrides={
            # [6,7] Warm golden-honey blonde hair
            6: (248, 208, 88),
            7: (192, 112, 32),
            # [8..11] Pearl-white & crimson clerical mantle
            8: (248, 248, 248),
            9: (216, 208, 232),
            10: (168, 40, 56),
            11: (104, 16, 32),
            # [12..14] Pearl-white horse with subtle crimson barding accent
            12: (240, 240, 248),
            13: (184, 184, 216),
            14: (112, 32, 48),
        },
    ),
)


def build_palette_bytes(spec: GradoBanimPaletteSpec) -> bytes:
    """Build deterministic 160-byte (5-bank x 16-color BGR555) `.agbpal` payload."""
    tmpl = _load_template_banks(spec.template)
    bank0 = list(tmpl[0])
    for idx, rgb in spec.bank0_overrides.items():
        if not (1 <= idx <= 14):
            raise ValueError(f"{spec.symbol}: override index {idx} must be in 1..14")
        bank0[idx] = rgb_to_bgr555(rgb)

    fac_set = set(spec.faction_indices)
    banks: list[list[int]] = [bank0]
    for b in (1, 2, 3):
        bank = list(bank0)
        for idx in fac_set:
            bank[idx] = tmpl[b][idx]
        banks.append(bank)
    # Bank 4 (Independent / ApplyBanimUniquePalette) matches Bank 0 cleanly.
    banks.append(list(bank0))

    out = bytearray()
    for bank in banks:
        for col in bank:
            if col & 0x8000:
                raise ValueError(f"{spec.symbol}: unexpected high-bit color 0x{col:04X}")
            out.extend(struct.pack("<H", col))
    assert len(out) == 160
    return bytes(out)


def write_all(out_dir: Path = GRADO_PAL_DIR) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for spec in GRADO_BANIM_PALETTE_SPECS:
        dest = out_dir / f"{spec.symbol}.agbpal"
        data = build_palette_bytes(spec)
        if not dest.exists() or dest.read_bytes() != data:
            dest.write_bytes(data)
        written.append(dest)
    return written


def check_all(out_dir: Path = GRADO_PAL_DIR) -> list[str]:
    errors: list[str] = []
    for spec in GRADO_BANIM_PALETTE_SPECS:
        dest = out_dir / f"{spec.symbol}.agbpal"
        expected = build_palette_bytes(spec)
        if not dest.is_file():
            errors.append(f"missing {dest}")
            continue
        actual = dest.read_bytes()
        if actual != expected:
            errors.append(f"drift in {dest} (regenerate with build_grado_banim_palettes.py)")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify committed .agbpal files match generator")
    args = parser.parse_args(argv)
    if args.check:
        errs = check_all()
        if errs:
            for e in errs:
                print(f"ERROR: {e}", file=sys.stderr)
            return 1
        print(f"OK: {len(GRADO_BANIM_PALETTE_SPECS)} Grado character battle animation palettes verified.")
        return 0
    written = write_all()
    print(f"Wrote {len(written)} Grado character battle animation palettes to {GRADO_PAL_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
