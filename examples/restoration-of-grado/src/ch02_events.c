#include "global.h"

#include "bm.h"
#include "bmitem.h"
#include "bmmap.h"
#include "bmsave.h"
#include "bmshop.h"
#include "bmtrap.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "EAstdlib.h"
#include "cp_common.h"
#include "event.h"
#include "eventcall.h"
#include "eventinfo.h"
#include "eventscript.h"
#include "hardware.h"
#include "uimenu.h"
#include "bmmenu.h"
#include "worldmap.h"
#include "constants/backgrounds.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/msg.h"
#include "constants/songs.h"
#include "constants/worldmap.h"
#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_visuals.h"

extern CONST_DATA EventListScr EventScr_CommonPrep[];

/*
 * CH-02: An Empire Without an Emperor (DOC-CH02)
 *   - Map: 16x12 examples/restoration-of-grado/assets/maps/CH02.tmx (Fort tileset 60/0/61/62)
 *   - Seize Assembly Hall Dais (14,1) by Amelia or active Duessel
 *   - Duessel pre-retreat (STATE-RETREAT-DUESSEL == 1): Duessel undeployable; Ingrid leads
 *     degraded narrative variants while all 3 CHOICE-LEGITIMACY options & callbacks stay intact
 *   - CHOICE-LEGITIMACY (CENTRAL/COUNCIL[default]/LOCAL) placed after skip boundary;
 *     immediately mutates wavering garrison X3/X4 faction/AI, Armory open turn (1/4/5), and R1/R2
 *   - Roderich event unit withdraws north unkillable with guards X1/X2
 *   - Dual-recruiter Talk recruitment for Odo & Perrin (Amelia OR Duessel)
 *   - 1,500g imperial stipend + 500g Civic House visit = 2,000g; Knoll auto-recruits at clear
 */

int GradoCh02_IsDuesselActive(void)
{
    u16 retired = 0;
    struct Unit * duessel;

    if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_2, &retired)
        == GRADO_STATE_VALUE_VALID && retired != 0)
        return FALSE;

    duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
    if (duessel == NULL || (duessel->state & (US_DEAD | US_NOT_DEPLOYED)) != 0)
        return FALSE;

    return TRUE;
}

int GradoCh02_IsIngridAlive(void)
{
    struct Unit * ingrid = GetUnitFromCharId(GRADO_CHAR_INGRID);

    if (ingrid == NULL || (ingrid->state & US_DEAD) != 0)
        return FALSE;
    return TRUE;
}

int GradoCh02_IsShopOpen(void)
{
    u16 open = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH02_SHOP_OPEN, CHAPTER_L_2, &open)
        == GRADO_STATE_VALUE_VALID && open != 0)
        return TRUE;
    return FALSE;
}

int GradoCh02_GetClosedArmoryHelpMsgId(void)
{
    u16 leg = GRADO_LEGITIMACY_UNSET;

    if (GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &leg)
        == GRADO_STATE_VALUE_VALID)
    {
        if (leg == GRADO_LEGITIMACY_COUNCIL)
            return GRADO_MSG_UI_DESC_CH02_ARMORY_CLOSED_T4;
        if (leg == GRADO_LEGITIMACY_LOCAL)
            return GRADO_MSG_UI_DESC_CH02_ARMORY_CLOSED_T5;
    }

    return GRADO_MSG_UI_DESC_CH02_ARMORY_CLOSED_T1;
}

/* 7 nonzero player deployment slots along walkable South Plaza road (row 10, cols 3..9).
 * FE8 Prep_ShowDeployableTiles/GetChapterAllyUnitCount terminate on charIndex == 0, so
 * every deployment position must carry a nonzero charIndex before the final { 0 }. */
static const struct UnitDefinition sGradoCh02PlayerDeploySlots[] = {
    {
        .charIndex = GRADO_CHAR_AMELIA,
        .classIndex = CLASS_RECRUIT,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 5,
        .yPosition = 10,
        .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_DUESSEL,
        .classIndex = CLASS_GREAT_KNIGHT,
        .allegiance = FACTION_ID_BLUE,
        .level = 8,
        .xPosition = 4,
        .yPosition = 10,
        .items = { ITEM_SWORD_STEEL, ITEM_AXE_STEEL, ITEM_LANCE_SILVER, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_NATASHA,
        .classIndex = CLASS_CLERIC,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 6,
        .yPosition = 10,
        .items = { ITEM_STAFF_HEAL },
    },
    {
        .charIndex = GRADO_CHAR_REVA,
        .classIndex = CLASS_ARCHER_F,
        .allegiance = FACTION_ID_BLUE,
        .level = 2,
        .xPosition = 7,
        .yPosition = 10,
        .items = { ITEM_BOW_IRON, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_ODO,
        .classIndex = CLASS_ARMOR_KNIGHT,
        .allegiance = FACTION_ID_BLUE,
        .level = 4,
        .xPosition = 3,
        .yPosition = 10,
    },
    {
        .charIndex = GRADO_CHAR_PERRIN,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_BLUE,
        .level = 3,
        .xPosition = 8,
        .yPosition = 10,
    },
    {
        .charIndex = GRADO_CHAR_KNOLL,
        .classIndex = CLASS_SHAMAN,
        .allegiance = FACTION_ID_BLUE,
        .level = 9,
        .xPosition = 9,
        .yPosition = 10,
    },
    { 0 },
};

/* Standalone CH-02 fallback party when CH-00 carryover units do not yet exist. */
static const struct UnitDefinition sGradoCh02InitialPlayerUnits[] = {
    {
        .charIndex = GRADO_CHAR_AMELIA,
        .classIndex = CLASS_RECRUIT,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 5,
        .yPosition = 10,
        .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_DUESSEL,
        .classIndex = CLASS_GREAT_KNIGHT,
        .allegiance = FACTION_ID_BLUE,
        .level = 8,
        .xPosition = 4,
        .yPosition = 10,
        .items = { ITEM_SWORD_STEEL, ITEM_AXE_STEEL, ITEM_LANCE_SILVER, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_NATASHA,
        .classIndex = CLASS_CLERIC,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 6,
        .yPosition = 10,
        .items = { ITEM_STAFF_HEAL },
    },
    { 0 },
};

/* Reva joins at CH-02 opening on both CH-00 carryover and standalone CH-02 starts. */
static const struct UnitDefinition sGradoCh02RevaJoin[] = {
    {
        .charIndex = GRADO_CHAR_REVA,
        .classIndex = CLASS_ARCHER_F,
        .allegiance = FACTION_ID_BLUE,
        .level = 2,
        .xPosition = 7,
        .yPosition = 10,
        .items = { ITEM_BOW_IRON, ITEM_VULNERARY },
    },
    { 0 },
};

/* Green CH-02 NPCs: Ingrid (non-combat civic rep), Odo (recruitable), Perrin (recruitable). */
static const struct UnitDefinition sGradoCh02NpcUnits[] = {
    {
        .charIndex = GRADO_CHAR_INGRID,
        .classIndex = CLASS_CIVILIAN_F2,
        .allegiance = FACTION_ID_GREEN,
        .level = 1,
        .xPosition = 2,
        .yPosition = 10,
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_ODO,
        .classIndex = CLASS_ARMOR_KNIGHT,
        .allegiance = FACTION_ID_GREEN,
        .level = 4,
        .xPosition = 7,
        .yPosition = 4,
        .items = { ITEM_LANCE_IRON, ITEM_LANCE_HEAVYSPEAR, ITEM_VULNERARY },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_PERRIN,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_GREEN,
        .level = 3,
        .xPosition = 4,
        .yPosition = 7,
        .items = { ITEM_SWORD_IRON, ITEM_LANCE_IRON, ITEM_VULNERARY },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

/* Roderich event unit + accompanying guards X1/X2 (withdraw north after CHOICE-LEGITIMACY). */
static const struct UnitDefinition sGradoCh02RoderichGroup[] = {
    {
        .charIndex = GRADO_CHAR_RODERICH,
        .classIndex = CLASS_GENERAL,
        .allegiance = FACTION_ID_RED,
        .level = 13,
        .xPosition = 13,
        .yPosition = 2,
        .items = { ITEM_LANCE_SILVER },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH02_RODERICH_GUARD,
        .classIndex = CLASS_ARMOR_KNIGHT,
        .allegiance = FACTION_ID_RED,
        .level = 6,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 2,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH02_RODERICH_GUARD,
        .classIndex = CLASS_MYRMIDON,
        .allegiance = FACTION_ID_RED,
        .level = 6,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 2,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

/* Wavering garrison X3/X4 (converted/guarded/hostilized immediately by CHOICE-LEGITIMACY). */
static const struct UnitDefinition sGradoCh02WaveringUnits[] = {
    {
        .charIndex = GRADO_CHAR_CH02_WAVERING_GARRISON,
        .classIndex = CLASS_SOLDIER,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .autolevel = TRUE,
        .xPosition = 9,
        .yPosition = 4,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH02_WAVERING_GARRISON,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .autolevel = TRUE,
        .xPosition = 9,
        .yPosition = 2,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

/* Oathsworn street troops X5/X6/X7 + Boss Drus on Seize Dais (14,1). */
static const struct UnitDefinition sGradoCh02EnemyUnitsNormal[] = {
    /* X5: Oathsworn Hand-Axe Fighter Lv 6 (guards dais entrance outside Turn-1 CENTRAL Green reach) */
    {
        .charIndex = GRADO_CHAR_CH02_OATHSWORN,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 6,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 3,
        .items = { ITEM_AXE_HANDAXE },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    /* X6: Oathsworn Archer Lv 5 */
    {
        .charIndex = GRADO_CHAR_CH02_OATHSWORN,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .autolevel = TRUE,
        .xPosition = 5,
        .yPosition = 6,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    /* X7: Oathsworn Agitator Thief Lv 4 (starts at (9,7), dashes to East Vault (14,5) on T1 EP, loots T2 EP, escapes north via (8,0) on T5 EP; drops Angelic Robe once looted or Chest Key beforehand) */
    {
        .charIndex = GRADO_CHAR_CH02_INGRID_THIEF,
        .classIndex = CLASS_THIEF,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 9,
        .yPosition = 7,
        .itemDrop = TRUE,
        .items = { ITEM_SWORD_IRON, ITEM_CHESTKEY },
        .ai = { AI_A_06, AI_B_05, 0, 0 },
    },
    /* B: BOSS-CH02-DRUS on Throne (14,1), drops Steel Lance (GetUnitLastItem -> last slot) */
    {
        .charIndex = GRADO_CHAR_BOSS_CH02_DRUS,
        .classIndex = CLASS_ARMOR_KNIGHT,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .xPosition = 14,
        .yPosition = 1,
        .itemDrop = TRUE,
        .items = { ITEM_VULNERARY, ITEM_LANCE_STEEL },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

/* Easy mode drops X5 and lowers Drus to Lv 7 (retains Steel Lance drop as last item). */
static const struct UnitDefinition sGradoCh02EnemyUnitsEasy[] = {
    {
        .charIndex = GRADO_CHAR_CH02_OATHSWORN,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 5,
        .yPosition = 6,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH02_INGRID_THIEF,
        .classIndex = CLASS_THIEF,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 9,
        .yPosition = 7,
        .itemDrop = TRUE,
        .items = { ITEM_SWORD_IRON, ITEM_CHESTKEY },
        .ai = { AI_A_06, AI_B_05, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_BOSS_CH02_DRUS,
        .classIndex = CLASS_ARMOR_KNIGHT,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .xPosition = 14,
        .yPosition = 1,
        .itemDrop = TRUE,
        .items = { ITEM_VULNERARY, ITEM_LANCE_STEEL },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

/* Knoll joins automatically at CH-02 end for CH-03+ deployment. */
static const struct UnitDefinition sGradoCh02KnollJoin[] = {
    {
        .charIndex = GRADO_CHAR_KNOLL,
        .classIndex = CLASS_SHAMAN,
        .allegiance = FACTION_ID_BLUE,
        .level = 9,
        .xPosition = 13,
        .yPosition = 2,
        .items = { ITEM_DARK_FLUX, ITEM_VULNERARY },
    },
    { 0 },
};

/* R1 reinforcements (Turn 3, South-East road (14,11)/(13,11)/(12,11)). */
static const struct UnitDefinition sGradoCh02R1Single[] = {
    {
        .charIndex = GRADO_CHAR_CH02_RIOT_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 11,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh02R1Normal[] = {
    {
        .charIndex = GRADO_CHAR_CH02_RIOT_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 11,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH02_RIOT_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 11,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh02R1Hard[] = {
    {
        .charIndex = GRADO_CHAR_CH02_RIOT_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 11,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH02_RIOT_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 11,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH02_RIOT_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 11,
        .items = { ITEM_AXE_HANDAXE },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

/* R2 reinforcements (LOCAL choice only, Turns 4 & 5, South-West road (0,10)/(0,11)/(1,11)). */
static const struct UnitDefinition sGradoCh02R2Normal[] = {
    {
        .charIndex = GRADO_CHAR_CH02_RIOT_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 0,
        .yPosition = 10,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH02_RIOT_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 0,
        .yPosition = 11,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh02R2Hard[] = {
    {
        .charIndex = GRADO_CHAR_CH02_RIOT_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 0,
        .yPosition = 10,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH02_RIOT_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 0,
        .yPosition = 11,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH02_RIOT_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 1,
        .yPosition = 11,
        .items = { ITEM_AXE_HANDAXE },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

/* Capital Armory inventory (physical weapons only: Iron/Steel suites, ranged, anti-armor Heavy Spear). */
static CONST_DATA u16 sGradoCh02ArmoryItems[] = {
    ITEM_SWORD_IRON,
    ITEM_LANCE_IRON,
    ITEM_AXE_IRON,
    ITEM_BOW_IRON,
    ITEM_SWORD_STEEL,
    ITEM_LANCE_STEEL,
    ITEM_AXE_STEEL,
    ITEM_LANCE_JAVELIN,
    ITEM_AXE_HANDAXE,
    ITEM_LANCE_HEAVYSPEAR,
    ITEM_NONE,
};

const u16 * GradoCh02_GetArmoryItems(void)
{
    return sGradoCh02ArmoryItems;
}

void GradoCh02_EnforcePreRetreat(void)
{
    u16 retired = 0;

    if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_2, &retired)
        == GRADO_STATE_VALUE_VALID && retired != 0)
    {
        struct Unit * duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        if (duessel != NULL)
            duessel->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    }

    retired = 0;
    if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_NATASHA, CHAPTER_L_2, &retired)
        == GRADO_STATE_VALUE_VALID && retired != 0)
    {
        struct Unit * natasha = GetUnitFromCharId(GRADO_CHAR_NATASHA);
        if (natasha != NULL)
            natasha->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    }
}

static int GradoCh02_ClaimOpeningStipendCore(void)
{
    int gold = 0;

    /* Skip-safe imperial stipend: 1,500g base (+ 500g Civic House = 2,000g total).
     * When reloading a Prep-screen save, FE8 clears chapter flags and replays
     * the opening event with PLAY_FLAG_PREPSCREEN already set in gPlaySt; do
     * not pay the stipend again while still marking EVFLAG_TMP(14) for this session. */
    if (!CheckFlag(EVFLAG_TMP(14)))
    {
        if ((gPlaySt.chapterStateBits & PLAY_FLAG_PREPSCREEN) == 0)
            gold = 1500;
        SetFlag(EVFLAG_TMP(14));
    }
    return gold;
}

static void GradoCh02_ClaimOpeningStipend(void)
{
    int gold = GradoCh02_ClaimOpeningStipendCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

static void GradoCh02_InitOpeningUnits(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh02InitialPlayerUnits);

    /* In standalone CH-02 (before CH-01 clear), instantiate Reva for M1 compatibility;
     * when carrying over from CH-01, respect CH-01's unique Village 2 recruitment! */
    {
        u16 ch01Cleared = 0;
        if (GetUnitFromCharId(GRADO_CHAR_REVA) == NULL
            && (GradoState_ReadSymbol(GRADO_FLAG_CH01_CLEAR, CHAPTER_L_2, &ch01Cleared)
                != GRADO_STATE_VALUE_VALID || ch01Cleared == 0))
            LoadUnits(sGradoCh02RevaJoin);
    }

    GradoCh02_EnforcePreRetreat();

    if (GetUnitFromCharId(GRADO_CHAR_INGRID) == NULL)
        LoadUnits(sGradoCh02NpcUnits);
    if (GetUnitFromCharId(GRADO_CHAR_BOSS_CH02_DRUS) == NULL)
    {
        Grado_LoadEnemyUnits(sGradoCh02WaveringUnits);
        Grado_LoadEnemyUnits(Grado_IsEasyMode()
            ? sGradoCh02EnemyUnitsEasy
            : sGradoCh02EnemyUnitsNormal);
    }
    if (GetUnitFromCharId(GRADO_CHAR_RODERICH) == NULL && !CheckFlag(EVFLAG_TMP(15)))
        Grado_LoadEnemyUnits(sGradoCh02RoderichGroup);

    gPlaySt.xCursor = 7;
    gPlaySt.yCursor = 10;
    SetCursorMapPosition(7, 10);
    Grado_RefreshMapUnits();
}

void GradoCh02_InitOpeningState(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh02_ClaimOpeningStipendCore();
    GradoCh02_InitOpeningUnits();
}

void GradoCh02_RecordRoderichSeenAndOmen(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_RODERICH) == NULL && !CheckFlag(EVFLAG_TMP(15)))
        Grado_LoadEnemyUnits(sGradoCh02RoderichGroup);
    GradoState_WriteSymbol(GRADO_FLAG_CH02_RODERICH_SEEN, CHAPTER_L_2, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH02_OMEN, CHAPTER_L_2, 1);
}

void GradoCh02_ApplyLegitimacyChoice(u16 choice)
{
    int i;
    u16 effective = choice;
    u16 existing = GRADO_LEGITIMACY_UNSET;

    /* Single-commit idempotency: once CHOICE-LEGITIMACY is committed, never replay
     * faction/shop effects or overwrite the committed decision on reload/re-entry. */
    if (GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &existing) == GRADO_STATE_VALUE_VALID
        && existing >= GRADO_LEGITIMACY_CENTRAL
        && existing <= GRADO_LEGITIMACY_LOCAL)
    {
        gEventSlots[EVT_SLOT_C] = existing;
        return;
    }

    /* Safe default on missing/invalid choice: COUNCIL (2). */
    if (effective < GRADO_LEGITIMACY_CENTRAL || effective > GRADO_LEGITIMACY_LOCAL)
        effective = GRADO_LEGITIMACY_COUNCIL;

    GradoState_WriteSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, effective);
    GradoState_RecordResolution(GRADO_STATE_LEGITIMACY, CHAPTER_L_2);

    /* Apply immediate wavering garrison X3/X4 faction/AI consequences. */
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * unit = GetUnit(i);
        if (!UNIT_IS_VALID(unit) || (unit->state & US_DEAD) != 0)
            continue;
        if (unit->pCharacterData->number != GRADO_CHAR_CH02_WAVERING_GARRISON)
            continue;

        if (effective == GRADO_LEGITIMACY_CENTRAL)
        {
            /* CENTRAL: wavering garrison obeys immediately -> switches to green ally. */
            UnitChangeFaction(unit, FACTION_GREEN);
            unit->ai1 = AI_A_03;
            unit->ai2 = AI_B_03;
        }
        else if (effective == GRADO_LEGITIMACY_COUNCIL)
        {
            /* COUNCIL: hesitant compliance -> holds position as defensive garrison. */
            unit->ai1 = AI_A_03;
            unit->ai2 = AI_B_03;
        }
        else
        {
            /* LOCAL: central chain weakest -> wavering garrison turns actively hostile. */
            unit->ai1 = AI_A_00;
            unit->ai2 = AI_B_00;
        }
    }

    /* CENTRAL opens the Capital Armory immediately; COUNCIL opens T4; LOCAL opens T5. */
    if (effective == GRADO_LEGITIMACY_CENTRAL)
    {
        GradoState_WriteSymbol(GRADO_FLAG_CH02_SHOP_OPEN, CHAPTER_L_2, 1);
        Grado_RefreshMapUnits();
    }

    gEventSlots[EVT_SLOT_C] = effective;
}

void GradoCh02_WithdrawRoderichAndGuards(void)
{
    int i;
    int cleared = 0;

    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * unit = GetUnit(i);
        if (!UNIT_IS_VALID(unit) || (unit->state & US_DEAD) != 0)
            continue;
        if (unit->pCharacterData->number == GRADO_CHAR_RODERICH
            || unit->pCharacterData->number == GRADO_CHAR_CH02_RODERICH_GUARD)
        {
            ClearUnit(unit);
            cleared++;
        }
    }
    if (cleared > 0)
        Grado_RefreshMapUnits();
    SetFlag(EVFLAG_TMP(15));
}

void GradoCh02_TryOpenShopForTurn(int turnNumber)
{
    u16 leg = GRADO_LEGITIMACY_COUNCIL;
    int targetTurn = 4;

    if (GradoCh02_IsShopOpen())
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    if (GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &leg) != GRADO_STATE_VALUE_VALID)
        leg = GRADO_LEGITIMACY_COUNCIL;

    if (leg == GRADO_LEGITIMACY_CENTRAL)
        targetTurn = 1;
    else if (leg == GRADO_LEGITIMACY_LOCAL)
        targetTurn = 5;

    if (turnNumber >= targetTurn)
    {
        GradoState_WriteSymbol(GRADO_FLAG_CH02_SHOP_OPEN, CHAPTER_L_2, 1);
        gEventSlots[EVT_SLOT_C] = leg;
    }
    else
    {
        gEventSlots[EVT_SLOT_C] = 0;
    }
}

static int GradoCh02_ClaimCivicFundsCore(void)
{
    u16 visited = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH02_CIVIC, CHAPTER_L_2, &visited)
        == GRADO_STATE_VALUE_VALID && visited != 0)
        return 0;

    GradoState_WriteSymbol(GRADO_FLAG_CH02_CIVIC, CHAPTER_L_2, 1);
    return 500;
}

static void GradoCh02_CanTriggerCivicArea(void)
{
    u16 visited = 0;

    /* Re-arm EVFLAG_TMP(20) if a non-blue unit (e.g. Thief X7 or green NPC) ends
     * its action inside Civic Hall (9,5)-(15,8) so enemy/NPC moves never consume it. */
    if (gPlaySt.faction != FACTION_BLUE
        || gActiveUnit == NULL
        || gActiveUnit->pCharacterData == NULL
        || UNIT_FACTION(gActiveUnit) != FACTION_BLUE
        || (gActiveUnit->state & US_DEAD) != 0
        || (gActiveUnit->pClassData != NULL && gActiveUnit->pClassData->number == CLASS_PHANTOM))
    {
        ClearFlag(EVFLAG_TMP(20));
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    if (GradoState_ReadSymbol(GRADO_FLAG_CH02_CIVIC, CHAPTER_L_2, &visited)
        == GRADO_STATE_VALUE_VALID && visited != 0)
    {
        SetFlag(EVFLAG_TMP(20));
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    SetFlag(EVFLAG_TMP(20));
    gEventSlots[EVT_SLOT_C] = 1;
}

static void GradoCh02_SlotCActiveIsBlue(void)
{
    gEventSlots[EVT_SLOT_C] = (gPlaySt.faction == FACTION_BLUE
                               && gActiveUnit != NULL
                               && gActiveUnit->pCharacterData != NULL
                               && UNIT_FACTION(gActiveUnit) == FACTION_BLUE) ? 1u : 0u;
}

static void GradoCh02_ClaimCivicFunds(void)
{
    int gold = GradoCh02_ClaimCivicFundsCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh02_GrantCivicFunds(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh02_ClaimCivicFundsCore();
}

void GradoCh02_RecruitOdo(void)
{
    struct Unit * odo = GetUnitFromCharId(GRADO_CHAR_ODO);

    if (odo != NULL && (odo->state & US_DEAD) == 0 && UNIT_FACTION(odo) != FACTION_BLUE)
    {
        UnitChangeFaction(odo, FACTION_BLUE);
        Grado_RefreshMapUnits();
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH02_ODO, CHAPTER_L_2, 1);
}

void GradoCh02_RecruitPerrin(void)
{
    struct Unit * perrin = GetUnitFromCharId(GRADO_CHAR_PERRIN);

    if (perrin != NULL && (perrin->state & US_DEAD) == 0 && UNIT_FACTION(perrin) != FACTION_BLUE)
    {
        UnitChangeFaction(perrin, FACTION_BLUE);
        Grado_RefreshMapUnits();
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH02_PERRIN, CHAPTER_L_2, 1);
}

void GradoCh02_RecruitKnollAtEnd(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_KNOLL) == NULL)
    {
        LoadUnits(sGradoCh02KnollJoin);
        Grado_RefreshMapUnits();
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH02_KNOLL, CHAPTER_L_2, 1);
}

void GradoCh02_SpawnReinforceWave1(void)
{
    u16 leg = GRADO_LEGITIMACY_COUNCIL;
    const struct UnitDefinition * defs;

    if (CheckFlag(EVFLAG_TMP(16)))
        return;

    if (GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &leg) != GRADO_STATE_VALUE_VALID)
        leg = GRADO_LEGITIMACY_COUNCIL;

    if (leg == GRADO_LEGITIMACY_CENTRAL || Grado_IsEasyMode())
        defs = sGradoCh02R1Single;
    else if (Grado_IsHardMode())
        defs = sGradoCh02R1Hard;
    else
        defs = sGradoCh02R1Normal;

    if (Grado_LoadUnitsSafe(defs) > 0)
        SetFlag(EVFLAG_TMP(16));
}

void GradoCh02_SpawnReinforceWave2(int turnNumber)
{
    u16 leg = GRADO_LEGITIMACY_COUNCIL;
    int waveFlag;
    const struct UnitDefinition * defs;

    if (GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &leg) != GRADO_STATE_VALUE_VALID
        || leg != GRADO_LEGITIMACY_LOCAL)
        return;

    if (turnNumber != 4 && turnNumber != 5)
        return;
    if (Grado_IsEasyMode() && turnNumber == 5)
        return;

    waveFlag = (turnNumber == 4) ? EVFLAG_TMP(17) : EVFLAG_TMP(18);
    if (CheckFlag(waveFlag))
        return;

    defs = Grado_IsHardMode() ? sGradoCh02R2Hard : sGradoCh02R2Normal;
    if (Grado_LoadUnitsSafe(defs) > 0)
        SetFlag(waveFlag);
}

void GradoCh02_CheckIngridStatus(void)
{
    if (!GradoCh02_IsIngridAlive() && !CheckFlag(EVFLAG_TMP(19)))
        SetFlag(EVFLAG_TMP(19));
}

void GradoCh02_RecordClear(void)
{
    u16 leg = 0;

    if (GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &leg) != GRADO_STATE_VALUE_VALID
        || leg == GRADO_LEGITIMACY_UNSET)
    {
        GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_COUNCIL);
    }
    GradoCh02_RecruitKnollAtEnd();
    GradoState_WriteSymbol(GRADO_FLAG_CH02_CLEAR, CHAPTER_L_2, 1);
    /* Advance world-map active story node from NODE_IDE to NODE_BORGO_RIDGE (CHAPTER_L_3). */
    gGMData.nodes[NODE_IDE].state = GM_NODE_STATE_VALID;
    gGMData.nodes[NODE_BORGO_RIDGE].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
    gGMData.units[0].location = NODE_BORGO_RIDGE;
}

/* Pending (uncommitted) legitimacy selection held until explicit affirmative confirmation. */
static EWRAM_DATA u16 sGradoCh02PendingLegitimacy = GRADO_LEGITIMACY_UNSET;

void GradoCh02_SelectPendingLegitimacy(u16 choice)
{
    if (choice >= GRADO_LEGITIMACY_CENTRAL && choice <= GRADO_LEGITIMACY_LOCAL)
        sGradoCh02PendingLegitimacy = choice;
    else
        sGradoCh02PendingLegitimacy = GRADO_LEGITIMACY_UNSET;
    gEventSlots[EVT_SLOT_C] = sGradoCh02PendingLegitimacy;
}

u16 GradoCh02_GetPendingLegitimacy(void)
{
    return sGradoCh02PendingLegitimacy;
}

int GradoCh02_ConfirmPendingLegitimacy(int confirmed)
{
    if (confirmed
        && sGradoCh02PendingLegitimacy >= GRADO_LEGITIMACY_CENTRAL
        && sGradoCh02PendingLegitimacy <= GRADO_LEGITIMACY_LOCAL)
    {
        u16 chosen = sGradoCh02PendingLegitimacy;
        sGradoCh02PendingLegitimacy = GRADO_LEGITIMACY_UNSET;
        GradoCh02_ApplyLegitimacyChoice(chosen);
        gEventSlots[EVT_SLOT_C] = 1;
        return TRUE;
    }

    /* Cancellation leaves campaign state untouched and returns to the 3-way choice. */
    sGradoCh02PendingLegitimacy = GRADO_LEGITIMACY_UNSET;
    gEventSlots[EVT_SLOT_C] = 0;
    return FALSE;
}

/* Native 3-option CHOICE-LEGITIMACY menu (sets pending choice only; B stays on menu). */
static u8 GradoCh02_ChoiceSelectCentral(struct MenuProc * menu, struct MenuItemProc * item)
{
    (void)menu;
    (void)item;
    GradoCh02_SelectPendingLegitimacy(GRADO_LEGITIMACY_CENTRAL);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

static u8 GradoCh02_ChoiceSelectCouncil(struct MenuProc * menu, struct MenuItemProc * item)
{
    (void)menu;
    (void)item;
    GradoCh02_SelectPendingLegitimacy(GRADO_LEGITIMACY_COUNCIL);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

static u8 GradoCh02_ChoiceSelectLocal(struct MenuProc * menu, struct MenuItemProc * item)
{
    (void)menu;
    (void)item;
    GradoCh02_SelectPendingLegitimacy(GRADO_LEGITIMACY_LOCAL);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

static u8 GradoCh02_ChoiceBlockBPress(struct MenuProc * menu, struct MenuItemProc * item)
{
    (void)menu;
    (void)item;
    return MENU_ACT_SND6B;
}

static u8 GradoCh02_ConfirmYes(struct MenuProc * menu, struct MenuItemProc * item)
{
    (void)menu;
    (void)item;
    GradoCh02_ConfirmPendingLegitimacy(TRUE);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

static u8 GradoCh02_ConfirmNo(struct MenuProc * menu, struct MenuItemProc * item)
{
    (void)menu;
    (void)item;
    GradoCh02_ConfirmPendingLegitimacy(FALSE);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6B | MENU_ACT_CLEAR;
}

static CONST_DATA struct MenuItemDef sGradoCh02LegitimacyMenuItems[] = {
    {
        .name = "",
        .nameMsgId = GRADO_MSG_CHOICE_CH02_LEGITIMACY_CENTRAL_LABEL,
        .helpMsgId = 0,
        .color = TEXT_COLOR_SYSTEM_WHITE,
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = GradoCh02_ChoiceSelectCentral,
    },
    {
        .name = "",
        .nameMsgId = GRADO_MSG_CHOICE_CH02_LEGITIMACY_COUNCIL_LABEL,
        .helpMsgId = 0,
        .color = TEXT_COLOR_SYSTEM_WHITE,
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = GradoCh02_ChoiceSelectCouncil,
    },
    {
        .name = "",
        .nameMsgId = GRADO_MSG_CHOICE_CH02_LEGITIMACY_LOCAL_LABEL,
        .helpMsgId = 0,
        .color = TEXT_COLOR_SYSTEM_WHITE,
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = GradoCh02_ChoiceSelectLocal,
    },
    MenuItemsEnd
};

static CONST_DATA struct MenuDef sGradoCh02LegitimacyMenuDef = {
    .rect = { 6, 4, 18, 0 },
    .style = 1,
    .menuItems = sGradoCh02LegitimacyMenuItems,
    .onBPress = GradoCh02_ChoiceBlockBPress,
};

static CONST_DATA struct MenuItemDef sGradoCh02ConfirmMenuItems[] = {
    {
        .name = "",
        .nameMsgId = GRADO_MSG_CHOICE_CONFIRM_YES,
        .helpMsgId = 0,
        .color = TEXT_COLOR_SYSTEM_WHITE,
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = GradoCh02_ConfirmYes,
    },
    {
        .name = "",
        .nameMsgId = GRADO_MSG_CHOICE_CONFIRM_NO,
        .helpMsgId = 0,
        .color = TEXT_COLOR_SYSTEM_WHITE,
        .isAvailable = MenuAlwaysEnabled,
        .onSelected = GradoCh02_ConfirmNo,
    },
    MenuItemsEnd
};

static CONST_DATA struct MenuDef sGradoCh02ConfirmMenuDef = {
    .rect = { 10, 6, 10, 0 },
    .style = 1,
    .menuItems = sGradoCh02ConfirmMenuItems,
    .onBPress = GradoCh02_ConfirmNo,
};

static void GradoCh02_EnsureDisplayVisible(void)
{
    SetDispEnable(1, 1, 1, 1, 1);
    SetBlendConfig(0, 0, 0, 0);
}

static void GradoCh02_StartLegitimacyChoiceMenu(ProcPtr proc)
{
    sGradoCh02PendingLegitimacy = GRADO_LEGITIMACY_UNSET;
    StartMenu(&sGradoCh02LegitimacyMenuDef, proc);
}

static void GradoCh02_StartLegitimacyConfirmMenu(ProcPtr proc)
{
    StartMenu(&sGradoCh02ConfirmMenuDef, proc);
}

static void GradoCh02_SlotCPendingLegitimacy(void)
{
    gEventSlots[EVT_SLOT_C] = sGradoCh02PendingLegitimacy;
}

static void GradoCh02_EnsureLegitimacyResolved(void)
{
    u16 leg = 0;

    if (GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &leg) != GRADO_STATE_VALUE_VALID
        || leg == GRADO_LEGITIMACY_UNSET)
    {
        GradoCh02_ApplyLegitimacyChoice(GRADO_LEGITIMACY_COUNCIL);
    }
    else
    {
        gEventSlots[EVT_SLOT_C] = leg;
    }
}

static void GradoCh02_SlotCDuesselActive(void)
{
    gEventSlots[EVT_SLOT_C] = GradoCh02_IsDuesselActive() ? 1 : 0;
}

CONST_DATA EventScr EventScr_GradoCh02_GameOverAmelia[] = {
    EVBIT_MODIFY(0x3)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_GAMEOVER_AMELIA_PART1)
    TEXTEND
    REMA
    ASMC(GradoCh02_SlotCDuesselActive)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_GAMEOVER_AMELIA_DUESSEL_PRESENT)
    TEXTEND
    REMA
LABEL(0x1)
    ENUT(EVFLAG_GAMEOVER)
    ENDA
};

static void GradoCh02_SlotCIngridAlive(void)
{
    gEventSlots[EVT_SLOT_C] = GradoCh02_IsIngridAlive() ? 1 : 0;
}

CONST_DATA EventScr EventScr_GradoCh02_RetreatDuessel[] = {
    EVBIT_MODIFY(0x3)
    ASMC(GradoCh02_SlotCIngridAlive)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_RETREAT_DUESSEL)
    TEXTEND
    REMA
    GOTO(0x2)
LABEL(0x1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_RETREAT_DUESSEL_INGRID_ABSENT)
    TEXTEND
    REMA
LABEL(0x2)
    ENDA
};

static void GradoCh02_SlotCLegitimacy(void)
{
    u16 leg = GRADO_LEGITIMACY_COUNCIL;

    if (GradoState_ReadSymbol(GRADO_STATE_LEGITIMACY, CHAPTER_L_2, &leg) != GRADO_STATE_VALUE_VALID
        || leg == GRADO_LEGITIMACY_UNSET)
        leg = GRADO_LEGITIMACY_COUNCIL;
    gEventSlots[EVT_SLOT_C] = leg;
}

static void GradoCh02_SlotCTurn4ShopAndR2(void)
{
    GradoCh02_TryOpenShopForTurn(4);
    GradoCh02_SpawnReinforceWave2(4);
}

static void GradoCh02_SlotCTurn5ShopAndR2(void)
{
    GradoCh02_TryOpenShopForTurn(5);
    GradoCh02_SpawnReinforceWave2(5);
}

static CONST_DATA EventScr EventScr_GradoCh02_Opening[] = {
    MUSC(SONG_LEGACY)
    ASMC(GradoCh02_InitOpeningUnits)
    REMOVEPORTRAITS
    BACG(GRADO_BG_COUNCIL_HALL)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_OPEN_01_PART1)
    TEXTEND
    REMA
    ASMC(GradoCh02_SlotCDuesselActive)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_OPEN_01_DUESSEL_ACTIVE)
    TEXTEND
    REMA
    GOTO(0x2)
LABEL(0x1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_OPEN_01_DUESSEL_RETIRED)
    TEXTEND
    REMA
LABEL(0x2)
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_OPEN_01_PART4)
    TEXTEND
    REMA
    ASMC(GradoCh02_ClaimOpeningStipend)
    BEQ(0x3, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_OPEN_STIPEND)
    TEXTEND
    REMA
    SVAL(EVT_SLOT_3, 1500)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x3)
    /* Invoke native FE8 preparation screen with 7 nonzero deployment slots, then
     * ensure enemies/NPCs and fade state are ready for Turn 1. */
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh02_InitOpeningUnits)
    FADU(16)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh02_Turn2RoderichAndChoice[] = {
    ASMC(GradoCh02_RecordRoderichSeenAndOmen)
    SVAL(EVT_SLOT_2, GRADO_CHAR_RODERICH)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_RODERICH)
    CUMO_CHAR(GRADO_CHAR_RODERICH)
    STAL(45)
    CURE
LABEL(0x30)
    ASMC(GradoCh02_SlotCDuesselActive)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_DUESSEL_ACTIVE)
    TEXTEND
    REMA
    GOTO(0x2)
LABEL(0x1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_DUESSEL_RETIRED)
    TEXTEND
    REMA
LABEL(0x2)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_PART3)
    TEXTEND
    REMA
    ASMC(GradoCh02_SlotCDuesselActive)
    BEQ(0x3, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_DUESSEL_ACTIVE_2)
    TEXTEND
    REMA
    GOTO(0x4)
LABEL(0x3)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_RODERICH_CHALLENGE_DUESSEL_RETIRED_2)
    TEXTEND
    REMA
LABEL(0x4)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_OMEN_OATH)
    TEXTEND
    REMA
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_PART1)
    TEXTEND
    REMA
    ASMC(GradoCh02_SlotCDuesselActive)
    BEQ(0x5, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_DUESSEL_ACTIVE)
    TEXTEND
    REMA
    GOTO(0x6)
LABEL(0x5)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_DUESSEL_RETIRED)
    TEXTEND
    REMA
LABEL(0x6)
    /* Place CHOICE-LEGITIMACY after skip boundary; restore display if START skipped
     * exposition, then lock no-skip (EVBIT_MODIFY(0x1)) across the entire choice,
     * confirmation text, and Yes/No confirm/back loop so START can never hide menus (4929602134). */
    EVBIT_MODIFY(0x1)
    EVBIT_F(2)
    CHECK_EVBIT(8)
    BEQ(0x21, EVT_SLOT_C, EVT_SLOT_0)
    FADU(16)
LABEL(0x21)
    ASMC(GradoCh02_EnsureDisplayVisible)
LABEL(0x20)
    ASMC(GradoCh02_StartLegitimacyChoiceMenu)
    ASMC(GradoCh02_SlotCPendingLegitimacy)
    SVAL(EVT_SLOT_1, GRADO_LEGITIMACY_CENTRAL)
    BNE(0x22, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_CHOICE_CH02_LEGITIMACY_CENTRAL_CONFIRM)
    TEXTEND
    REMA
    GOTO(0x24)
LABEL(0x22)
    SVAL(EVT_SLOT_1, GRADO_LEGITIMACY_LOCAL)
    BNE(0x23, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_CHOICE_CH02_LEGITIMACY_LOCAL_CONFIRM)
    TEXTEND
    REMA
    GOTO(0x24)
LABEL(0x23)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_CHOICE_CH02_LEGITIMACY_COUNCIL_CONFIRM)
    TEXTEND
    REMA
LABEL(0x24)
    ASMC(GradoCh02_StartLegitimacyConfirmMenu)
    BEQ(0x20, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh02_EnsureLegitimacyResolved)
    EVBIT_MODIFY(0x0)
    SVAL(EVT_SLOT_1, GRADO_LEGITIMACY_CENTRAL)
    BNE(0x10, EVT_SLOT_C, EVT_SLOT_1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_CENTRAL)
    TEXTEND
    REMA
    CAMERA(1, 10)
    CUMO_AT(1, 10)
    STAL(45)
    CURE
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_SHOP_OPEN_CENTRAL)
    TEXTEND
    REMA
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_UI_NOTICE_CH02_ARMORY_OPEN)
    TEXTEND
    REMA
    GOTO(0x12)
LABEL(0x10)
    SVAL(EVT_SLOT_1, GRADO_LEGITIMACY_LOCAL)
    BNE(0x11, EVT_SLOT_C, EVT_SLOT_1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_LOCAL)
    TEXTEND
    REMA
    ASMC(GradoCh02_SlotCDuesselActive)
    BEQ(0x15, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_LOCAL_DUESSEL_ACTIVE)
    TEXTEND
    REMA
    GOTO(0x12)
LABEL(0x15)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_LOCAL_DUESSEL_RETIRED)
    TEXTEND
    REMA
    GOTO(0x12)
LABEL(0x11)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_COUNCIL)
    TEXTEND
    REMA
    ASMC(GradoCh02_SlotCDuesselActive)
    BEQ(0x16, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_COUNCIL_DUESSEL_ACTIVE)
    TEXTEND
    REMA
    GOTO(0x12)
LABEL(0x16)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_CHOICE_LEGITIMACY_OUTCOME_COUNCIL_DUESSEL_RETIRED)
    TEXTEND
    REMA
LABEL(0x12)
    SVAL(EVT_SLOT_2, GRADO_CHAR_RODERICH)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x31, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_RODERICH)
    CUMO_CHAR(GRADO_CHAR_RODERICH)
    STAL(30)
    CURE
LABEL(0x31)
    ASMC(GradoCh02_SlotCDuesselActive)
    BEQ(0x13, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_RODERICH_WITHDRAW)
    TEXTEND
    REMA
    GOTO(0x14)
LABEL(0x13)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_RODERICH_WITHDRAW_NARRATION)
    TEXTEND
    REMA
LABEL(0x14)
    SVAL(EVT_SLOT_2, GRADO_CHAR_RODERICH)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x32, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA(10, 1)
    SVAL(EVT_SLOT_B, 0x0002000C)
    MOVE(0x10, CHAR_EVT_POSITION_AT_SLOTB, 8, 0)
    MOVE(0x10, GRADO_CHAR_RODERICH, 9, 0)
    SVAL(EVT_SLOT_B, 0x0002000E)
    MOVE(0x10, CHAR_EVT_POSITION_AT_SLOTB, 10, 0)
    ENUN
    STAL(16)
    DISA(GRADO_CHAR_RODERICH)
    DISA(GRADO_CHAR_CH02_RODERICH_GUARD)
    DISA(GRADO_CHAR_CH02_RODERICH_GUARD)
LABEL(0x32)
    ASMC(GradoCh02_WithdrawRoderichAndGuards)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh02_Turn3Reinforce[] = {
    ASMC(GradoCh02_SpawnReinforceWave1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh02_Turn4Events[] = {
    ASMC(GradoCh02_SlotCTurn4ShopAndR2)
    BEQ(0x0, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA(1, 10)
    CUMO_AT(1, 10)
    STAL(45)
    CURE
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_SHOP_OPEN_PART1)
    TEXTEND
    REMA
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_UI_NOTICE_CH02_ARMORY_OPEN)
    TEXTEND
    REMA
LABEL(0x0)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh02_Turn5Events[] = {
    ASMC(GradoCh02_SlotCTurn5ShopAndR2)
    BEQ(0x0, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA(1, 10)
    CUMO_AT(1, 10)
    STAL(45)
    CURE
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_SHOP_OPEN_LOCAL)
    TEXTEND
    REMA
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_UI_NOTICE_CH02_ARMORY_OPEN)
    TEXTEND
    REMA
LABEL(0x0)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh02_TalkOdoByDuessel[] = {
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_TALK_ODO_DUESSEL)
    TEXTEND
    REMA
    ASMC(GradoCh02_RecruitOdo)
    MURE(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_TALK_ODO_PART3)
    TEXTEND
    REMA
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh02_TalkOdoByAmelia[] = {
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_TALK_ODO_AMELIA)
    TEXTEND
    REMA
    ASMC(GradoCh02_RecruitOdo)
    MURE(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_TALK_ODO_PART3)
    TEXTEND
    REMA
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh02_TalkPerrinByAmelia[] = {
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_TALK_PERRIN_AMELIA)
    TEXTEND
    REMA
    ASMC(GradoCh02_RecruitPerrin)
    MURE(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_TALK_PERRIN_PART3)
    TEXTEND
    REMA
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh02_TalkPerrinByDuessel[] = {
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_TALK_PERRIN_DUESSEL)
    TEXTEND
    REMA
    ASMC(GradoCh02_RecruitPerrin)
    MURE(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_TALK_PERRIN_PART3)
    TEXTEND
    REMA
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh02_VisitCivic[] = {
    ASMC(GradoCh02_CanTriggerCivicArea)
    BEQ(0x2, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_VISIT_CIVIC)
    TEXTEND
    REMA
    ASMC(GradoCh02_ClaimCivicFunds)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
LABEL(0x2)
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh02_OpenChest[] = {
    ASMC(GradoCh02_SlotCActiveIsBlue)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_CHEST)
    TEXTEND
    REMA
LABEL(0x1)
    SVAL(EVT_SLOT_3, ITEM_BOOSTER_HP)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh02_Ending[] = {
    MUSC(SONG_COMRADES)
    ASMC(GradoCh02_RecordClear)
    FADI(16)
    REMOVEPORTRAITS
    BACG(GRADO_BG_COUNCIL_HALL)
    FADU(16)
    ASMC(GradoCh02_SlotCDuesselActive)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_KNOLL_DUESSEL_ACTIVE)
    TEXTEND
    REMA
    GOTO(0x2)
LABEL(0x1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_KNOLL_DUESSEL_RETIRED)
    TEXTEND
    REMA
LABEL(0x2)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_KNOLL_PART3)
    TEXTEND
    REMA
    MUSC(SONG_INTO_THE_SHADOW_OF_VICTORY)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_KNOLL_RECRUIT_NOTICE)
    TEXTEND
    REMA
    FADI(16)
    EvtTextStartType2
    BACG(GRADO_CG_COUNCIL_DECREE)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_01_PART1)
    TEXTEND
    REMA
    ASMC(GradoCh02_SlotCDuesselActive)
    BEQ(0x9, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_01_DUESSEL_ACTIVE)
    TEXTEND
    REMA
    GOTO(0xA)
LABEL(0x9)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_01_DUESSEL_RETIRED)
    TEXTEND
    REMA
LABEL(0xA)
    ASMC(GradoCh02_SlotCIngridAlive)
    BEQ(0x6, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh02_SlotCLegitimacy)
    SVAL(EVT_SLOT_1, GRADO_LEGITIMACY_CENTRAL)
    BNE(0x3, EVT_SLOT_C, EVT_SLOT_1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_01_INGRID_ALIVE_CENTRAL)
    TEXTEND
    REMA
    GOTO(0x5)
LABEL(0x3)
    SVAL(EVT_SLOT_1, GRADO_LEGITIMACY_LOCAL)
    BNE(0x4, EVT_SLOT_C, EVT_SLOT_1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_01_INGRID_ALIVE_LOCAL)
    TEXTEND
    REMA
    GOTO(0x5)
LABEL(0x4)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_01_INGRID_ALIVE_COUNCIL)
    TEXTEND
    REMA
    GOTO(0x5)
LABEL(0x6)
    ASMC(GradoCh02_SlotCLegitimacy)
    SVAL(EVT_SLOT_1, GRADO_LEGITIMACY_CENTRAL)
    BNE(0x7, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_01_INGRID_ABSENT_CENTRAL)
    TEXTEND
    REMA
    GOTO(0x5)
LABEL(0x7)
    SVAL(EVT_SLOT_1, GRADO_LEGITIMACY_LOCAL)
    BNE(0x8, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_01_INGRID_ABSENT_LOCAL)
    TEXTEND
    REMA
    GOTO(0x5)
LABEL(0x8)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_01_INGRID_ABSENT_COUNCIL)
    TEXTEND
    REMA
LABEL(0x5)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH02_END_01_PART10)
    TEXTEND
    REMA
    /* SCN-WM-CH02: post-CH-02 interlude introducing wyvern corps / Cormag and Local consequence. */
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_GRADO_CHAMBER)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_WM_CH02_PART1)
    TEXTEND
    REMA
    ASMC(GradoCh02_SlotCDuesselActive)
    BEQ(0xB, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_WM_CH02_DUESSEL_ACTIVE)
    TEXTEND
    REMA
    GOTO(0xC)
LABEL(0xB)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_WM_CH02_DUESSEL_RETIRED)
    TEXTEND
    REMA
LABEL(0xC)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_WM_CH02_PART4)
    TEXTEND
    REMA
    ASMC(GradoCh02_SlotCDuesselActive)
    BEQ(0xD, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_WM_CH02_DUESSEL_ACTIVE_2)
    TEXTEND
    REMA
    GOTO(0xE)
LABEL(0xD)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_WM_CH02_DUESSEL_RETIRED_2)
    TEXTEND
    REMA
LABEL(0xE)
    ASMC(GradoCh02_SlotCLegitimacy)
    SVAL(EVT_SLOT_1, GRADO_LEGITIMACY_LOCAL)
    BNE(0xF, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_WM_CH02_LOCAL)
    TEXTEND
    REMA
LABEL(0xF)
    FADI(16)
    CLEAN
    MNC2(CHAPTER_L_3)
    ENDA
};

static CONST_DATA EventListScr sGradoCh02TurnEvents[] = {
    TURN(0, EventScr_GradoCh02_Turn2RoderichAndChoice, 2, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh02_Turn3Reinforce, 3, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh02_Turn4Events, 4, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh02_Turn5Events, 5, 0, FACTION_BLUE)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh02CharEvents[] = {
    /* Both Duessel and Amelia can recruit Odo & Perrin (share one flag per recruit). */
    CHAR(EVFLAG_TMP(9), EventScr_GradoCh02_TalkOdoByDuessel, GRADO_CHAR_DUESSEL, GRADO_CHAR_ODO)
    CHAR(EVFLAG_TMP(9), EventScr_GradoCh02_TalkOdoByAmelia, GRADO_CHAR_AMELIA, GRADO_CHAR_ODO)
    CHAR(EVFLAG_TMP(10), EventScr_GradoCh02_TalkPerrinByAmelia, GRADO_CHAR_AMELIA, GRADO_CHAR_PERRIN)
    CHAR(EVFLAG_TMP(10), EventScr_GradoCh02_TalkPerrinByDuessel, GRADO_CHAR_DUESSEL, GRADO_CHAR_PERRIN)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh02LocationEvents[] = {
    Seize(14, 1)
    LOCA(EVFLAG_TMP(21), EventScr_GradoCh02_OpenChest, 14, 5, TILE_COMMAND_CHEST)
    Armory(sGradoCh02ArmoryItems, 1, 10)
    END_MAIN
};

static CONST_DATA EventScr EventScr_GradoCh02_PostAction[] = {
    ASMC(GradoCh02_CheckIngridStatus)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventListScr sGradoCh02MiscEvents[] = {
    /* Civic Hall east chamber (9,5)-(15,8): triggers once when any blue unit ends its action
     * inside the hall; GradoCh02_CanTriggerCivicArea re-arms EVFLAG_TMP(20) on non-blue actions. */
    AREA(EVFLAG_TMP(20), EventScr_GradoCh02_VisitCivic, 9, 5, 15, 8)
    AFEV(0, EventScr_GradoCh02_PostAction, 0)
    CauseGameOverIfLordDies
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh02EmptyEvents[] = {
    END_MAIN
};

static CONST_DATA u8 sGradoCh02EmptyTraps[] = {
    TRAP_NONE,
};

CONST_DATA struct ChapterEventGroup gGradoCh02Events = {
    .turnBasedEvents = sGradoCh02TurnEvents,
    .characterBasedEvents = sGradoCh02CharEvents,
    .locationBasedEvents = sGradoCh02LocationEvents,
    .miscBasedEvents = sGradoCh02MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh02EmptyEvents,
    .specialEventsWhenDestSelected = sGradoCh02EmptyEvents,
    .specialEventsAfterUnitMoved = sGradoCh02EmptyEvents,
    .tutorialEvents = NULL,
    .traps = sGradoCh02EmptyTraps,
    .extraTrapsInHard = sGradoCh02EmptyTraps,
    .playerUnitsInNormal = sGradoCh02PlayerDeploySlots,
    .playerUnitsInHard = sGradoCh02PlayerDeploySlots,
    .beginningSceneEvents = EventScr_GradoCh02_Opening,
    .endingSceneEvents = EventScr_GradoCh02_Ending,
};
