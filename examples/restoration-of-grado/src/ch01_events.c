#include "global.h"

#include "bm.h"
#include "bmitem.h"
#include "bmmap.h"
#include "bmsave.h"
#include "bmtrap.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "EAstdlib.h"
#include "cp_common.h"
#include "event.h"
#include "eventcall.h"
#include "eventinfo.h"
#include "eventscript.h"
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

extern CONST_DATA EventListScr EventScr_CommonPrep[];

/*
 * CH-01: A Recruit Returns (DOC-CH01)
 *   - Map: 17x12 graphics/map/layout/grado/CH01.mar (Plains/Village tileset 1/0/2/3)
 *   - Victory: Rout all enemies (including Boss Garr at (15,4))
 *   - Prep screen enabled (6 deployment slots; Amelia forced, Duessel/Natasha optional)
 *   - Village 1 (5,4): 1,000G (GRADO_FLAG_CH01_V1)
 *   - Village 2 (11,7): 500G (GRADO_FLAG_CH01_V2); Amelia visiting recruits Reva (GRADO_FLAG_CH01_REVA)
 *   - X6 Residue soldier omen (GRADO_FLAG_CH01_OMEN), Turn 2 warning (GRADO_FLAG_CH01_WARN)
 *   - Easy/Normal/Hard R1 (Fort (16,3)) & R2 (East Hills (13,10)), Boss Garr aggro on damage or Turn 5
 */

int GradoCh01_IsDuesselActive(void)
{
    u16 retired = 0;
    struct Unit * u;

    if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_1, &retired)
        == GRADO_STATE_VALUE_VALID && retired != 0)
        return FALSE;
    u = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
    if (u == NULL || (u->state & (US_DEAD | US_NOT_DEPLOYED)) != 0)
        return FALSE;
    return TRUE;
}

int GradoCh01_IsNatashaActive(void)
{
    u16 retired = 0;
    struct Unit * u;

    if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_NATASHA, CHAPTER_L_1, &retired)
        == GRADO_STATE_VALUE_VALID && retired != 0)
        return FALSE;
    u = GetUnitFromCharId(GRADO_CHAR_NATASHA);
    if (u == NULL || (u->state & (US_DEAD | US_NOT_DEPLOYED)) != 0)
        return FALSE;
    return TRUE;
}

static const struct UnitDefinition sGradoCh01PlayerDeploySlots[] = {
    {
        .charIndex = GRADO_CHAR_AMELIA,
        .classIndex = CLASS_RECRUIT,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 2,
        .yPosition = 2,
        .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_DUESSEL,
        .classIndex = CLASS_GREAT_KNIGHT,
        .allegiance = FACTION_ID_BLUE,
        .level = 8,
        .xPosition = 2,
        .yPosition = 3,
        .items = { ITEM_SWORD_STEEL, ITEM_AXE_STEEL, ITEM_LANCE_SILVER, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_NATASHA,
        .classIndex = CLASS_CLERIC,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 2,
        .yPosition = 4,
        .items = { ITEM_STAFF_HEAL },
    },
    {
        .charIndex = GRADO_CHAR_REVA,
        .classIndex = CLASS_ARCHER_F,
        .allegiance = FACTION_ID_BLUE,
        .level = 2,
        .xPosition = 1,
        .yPosition = 2,
    },
    {
        .charIndex = GRADO_CHAR_ODO,
        .classIndex = CLASS_ARMOR_KNIGHT,
        .allegiance = FACTION_ID_BLUE,
        .level = 4,
        .xPosition = 1,
        .yPosition = 3,
    },
    {
        .charIndex = GRADO_CHAR_PERRIN,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_BLUE,
        .level = 3,
        .xPosition = 1,
        .yPosition = 4,
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh01InitialPlayerUnits[] = {
    {
        .charIndex = GRADO_CHAR_AMELIA,
        .classIndex = CLASS_RECRUIT,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 2,
        .yPosition = 2,
        .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_DUESSEL,
        .classIndex = CLASS_GREAT_KNIGHT,
        .allegiance = FACTION_ID_BLUE,
        .level = 8,
        .xPosition = 2,
        .yPosition = 3,
        .items = { ITEM_SWORD_STEEL, ITEM_AXE_STEEL, ITEM_LANCE_SILVER, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_NATASHA,
        .classIndex = CLASS_CLERIC,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 2,
        .yPosition = 4,
        .items = { ITEM_STAFF_HEAL },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh01RevaJoin[] = {
    {
        .charIndex = GRADO_CHAR_REVA,
        .classIndex = CLASS_ARCHER_F,
        .allegiance = FACTION_ID_BLUE,
        .level = 2,
        .xPosition = 11,
        .yPosition = 7,
        .items = { ITEM_BOW_IRON, ITEM_VULNERARY },
    },
    { 0 },
};

/* CH-01 Normal/Hard enemy formation (X1..X8 + Boss Garr). */
static const struct UnitDefinition sGradoCh01EnemiesNormal[] = {
    /* X1: Brigand Lv5 targeting Village 1 (5,4); waits Turn 1 so player & Amelia can contest both villages */
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .autolevel = TRUE,
        .xPosition = 11,
        .yPosition = 2,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_11, 0, 0 },
    },
    /* X2: Brigand Lv4 Hand Axe targeting Village 2 (11,7); waits Turn 1 so Amelia (4T) & Duessel (3T) can save Reva */
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 15,
        .yPosition = 1,
        .items = { ITEM_AXE_HANDAXE },
        .ai = { AI_A_00, AI_B_11, 0, 0 },
    },
    /* X3: Deserter Mercenary Lv5 (drops Iron Sword) */
    {
        .charIndex = GRADO_CHAR_CH01_DESERTER,
        .classIndex = CLASS_MERCENARY,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 3,
        .itemDrop = TRUE,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* X4: Deserter Myrmidon Lv4 */
    {
        .charIndex = GRADO_CHAR_CH01_DESERTER,
        .classIndex = CLASS_MYRMIDON,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 4,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* X5: Brigand Lv4 guarding east road */
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 5,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    /* X6: Residue Fighter Lv3 (Imperial Dream omen carrier) */
    {
        .charIndex = GRADO_CHAR_CH01_RESIDUE_SOLDIER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 5,
        .items = { ITEM_AXE_HANDAXE },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* X7: Revenant Lv3 */
    {
        .charIndex = GRADO_CHAR_CH01_MONSTER,
        .classIndex = CLASS_REVENANT,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 9,
        .items = { ITEM_MONSTER_ROTTENCLW },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* X8: Revenant Lv4 */
    {
        .charIndex = GRADO_CHAR_CH01_MONSTER,
        .classIndex = CLASS_REVENANT,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 3,
        .yPosition = 9,
        .items = { ITEM_MONSTER_ROTTENCLW },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* B: BOSS-CH01-GARR (Brigand Lv7, drops Vulnerary) */
    {
        .charIndex = GRADO_CHAR_BOSS_CH01_GARR,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .xPosition = 15,
        .yPosition = 4,
        .itemDrop = TRUE,
        .items = { ITEM_AXE_STEEL, ITEM_AXE_HANDAXE, ITEM_VULNERARY },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

/* Easy mode drops X4 Myrmidon and lowers Boss Garr to Lv6 without Hand Axe. */
static const struct UnitDefinition sGradoCh01EnemiesEasy[] = {
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 11,
        .yPosition = 2,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_11, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 15,
        .yPosition = 1,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_11, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_DESERTER,
        .classIndex = CLASS_MERCENARY,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 3,
        .itemDrop = TRUE,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 5,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_RESIDUE_SOLDIER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 1,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 5,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_MONSTER,
        .classIndex = CLASS_REVENANT,
        .allegiance = FACTION_ID_RED,
        .level = 1,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 9,
        .items = { ITEM_MONSTER_ROTTENCLW },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_MONSTER,
        .classIndex = CLASS_REVENANT,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 3,
        .yPosition = 9,
        .items = { ITEM_MONSTER_ROTTENCLW },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_BOSS_CH01_GARR,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 6,
        .xPosition = 15,
        .yPosition = 4,
        .itemDrop = TRUE,
        .items = { ITEM_AXE_STEEL, ITEM_VULNERARY },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh01HardExtraBrigand[] = {
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 3,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

/* Finite R1 reinforcements at Northeast Fort (16,3). */
static const struct UnitDefinition sGradoCh01R1Easy[] = {
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 16,
        .yPosition = 3,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh01R1Normal[] = {
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 16,
        .yPosition = 3,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 15,
        .yPosition = 3,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh01R1Hard[] = {
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .autolevel = TRUE,
        .xPosition = 16,
        .yPosition = 3,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .autolevel = TRUE,
        .xPosition = 15,
        .yPosition = 3,
        .items = { ITEM_AXE_HANDAXE },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_BRIGAND,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .autolevel = TRUE,
        .xPosition = 15,
        .yPosition = 2,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

/* Finite R2 reinforcements at East Hills (13,10). */
static const struct UnitDefinition sGradoCh01R2Normal[] = {
    {
        .charIndex = GRADO_CHAR_CH01_MONSTER,
        .classIndex = CLASS_REVENANT,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 10,
        .items = { ITEM_MONSTER_ROTTENCLW },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_MONSTER,
        .classIndex = CLASS_REVENANT,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 10,
        .items = { ITEM_MONSTER_ROTTENCLW },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh01R2Hard[] = {
    {
        .charIndex = GRADO_CHAR_CH01_MONSTER,
        .classIndex = CLASS_REVENANT,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 10,
        .items = { ITEM_MONSTER_ROTTENCLW },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_MONSTER,
        .classIndex = CLASS_REVENANT,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 10,
        .items = { ITEM_MONSTER_ROTTENCLW },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_MONSTER,
        .classIndex = CLASS_MOGALL,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 11,
        .yPosition = 10,
        .items = { ITEM_MONSTER_EVILEYE },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

void GradoCh01_EnforcePreRetreat(void)
{
    u16 retired = 0;

    if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_1, &retired)
        == GRADO_STATE_VALUE_VALID && retired != 0)
    {
        struct Unit * duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
        if (duessel != NULL)
            duessel->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    }

    retired = 0;
    if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_NATASHA, CHAPTER_L_1, &retired)
        == GRADO_STATE_VALUE_VALID && retired != 0)
    {
        struct Unit * natasha = GetUnitFromCharId(GRADO_CHAR_NATASHA);
        if (natasha != NULL)
            natasha->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
    }
}

void GradoCh01_InitOpeningState(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh01InitialPlayerUnits);

    GradoCh01_EnforcePreRetreat();

    if (GetUnitFromCharId(GRADO_CHAR_BOSS_CH01_GARR) == NULL)
    {
        Grado_LoadEnemyUnits(Grado_IsEasyMode() ? sGradoCh01EnemiesEasy : sGradoCh01EnemiesNormal);
        if (Grado_IsHardMode())
            Grado_LoadUnitsSafe(sGradoCh01HardExtraBrigand);
    }

    gPlaySt.xCursor = 2;
    gPlaySt.yCursor = 2;
    SetCursorMapPosition(2, 2);
    Grado_RefreshMapUnits();
}

static int GradoCh01_ClaimVillage1GoldCore(void)
{
    u16 paid = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH01_V1, CHAPTER_L_1, &paid)
        == GRADO_STATE_VALUE_VALID && paid != 0)
        return 0;

    GradoState_WriteSymbol(GRADO_FLAG_CH01_V1, CHAPTER_L_1, 1);
    return 1000;
}

static void GradoCh01_ClaimVillage1Gold(void)
{
    int gold = GradoCh01_ClaimVillage1GoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh01_VisitVillage1(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh01_ClaimVillage1GoldCore();
}

static int GradoCh01_ClaimVillage2GoldCore(void)
{
    u16 paid = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH01_V2, CHAPTER_L_1, &paid)
        == GRADO_STATE_VALUE_VALID && paid != 0)
        return 0;

    GradoState_WriteSymbol(GRADO_FLAG_CH01_V2, CHAPTER_L_1, 1);
    return 500;
}

static void GradoCh01_ClaimVillage2Gold(void)
{
    int gold = GradoCh01_ClaimVillage2GoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

static void GradoCh01_VisitVillage2Recruit(void)
{
    int isAmelia = (gActiveUnit != NULL
        && gActiveUnit->pCharacterData != NULL
        && gActiveUnit->pCharacterData->number == GRADO_CHAR_AMELIA);

    if (isAmelia)
    {
        if (GetUnitFromCharId(GRADO_CHAR_REVA) == NULL)
            Grado_LoadUnitsSafe(sGradoCh01RevaJoin);
        GradoState_WriteSymbol(GRADO_FLAG_CH01_REVA, CHAPTER_L_1, 1);
        gEventSlots[EVT_SLOT_C] = 1;
    }
    else
    {
        /* Keep Village 2 open for Amelia's unique recruitment if another ally visits first. */
        ClearFlag(EVFLAG_TMP(21));
        gEventSlots[EVT_SLOT_C] = 0;
    }
}

void GradoCh01_VisitVillage2(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh01_ClaimVillage2GoldCore();
    GradoCh01_VisitVillage2Recruit();
}

void GradoCh01_RecordOmenFlag(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH01_OMEN, CHAPTER_L_1, 1);
}

void GradoCh01_RecordReinforceWarn(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH01_WARN, CHAPTER_L_1, 1);
}

static int GradoCh01_GetFirstWaveTurn(void)
{
    return Grado_IsEasyMode() ? 4 : 3;
}

static int GradoCh01_CanSpawnWave1ForTurn(int turnNumber, int allowDirectZeroTurn)
{
    if (CheckFlag(EVFLAG_TMP(17)))
        return FALSE;
    if (allowDirectZeroTurn && turnNumber == 0 && !Grado_IsEasyMode())
        return TRUE;
    return (turnNumber >= GradoCh01_GetFirstWaveTurn()) ? TRUE : FALSE;
}

static void GradoCh01_SlotCCanWarnUpcomingReinforce(void)
{
    u16 warned = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH01_WARN, CHAPTER_L_1, &warned)
            == GRADO_STATE_VALUE_VALID && warned != 0)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    gEventSlots[EVT_SLOT_C] = GradoCh01_CanSpawnWave1ForTurn(gPlaySt.chapterTurnNumber + 1, FALSE) ? 1 : 0;
}

void GradoCh01_SwitchBossToAggro(void)
{
    struct Unit * boss = GetUnitFromCharId(GRADO_CHAR_BOSS_CH01_GARR);

    if (boss != NULL && (boss->state & (US_DEAD | US_NOT_DEPLOYED)) == 0 && boss->curHP > 0)
    {
        boss->ai1 = AI_A_00;
        boss->ai2 = AI_B_00;
        gEventSlots[EVT_SLOT_C] = 1;
    }
    else
    {
        gEventSlots[EVT_SLOT_C] = 0;
    }
    SetFlag(EVFLAG_TMP(15));
}

void GradoCh01_CheckBossDamagedAggro(void)
{
    struct Unit * boss;
    struct Unit * residue;

    if (!CheckFlag(EVFLAG_TMP(15)))
    {
        boss = GetUnitFromCharId(GRADO_CHAR_BOSS_CH01_GARR);
        if (boss != NULL && (boss->state & (US_DEAD | US_NOT_DEPLOYED)) == 0
            && boss->curHP > 0 && boss->curHP < boss->maxHP)
            GradoCh01_SwitchBossToAggro();
    }

    /* Trigger X6 Residue Omen once when any blue unit enters Manhattan distance <= 2 of X6. */
    if (!CheckFlag(EVFLAG_TMP(16))
        && gActiveUnit != NULL
        && UNIT_FACTION(gActiveUnit) == FACTION_BLUE)
    {
        residue = GetUnitFromCharId(GRADO_CHAR_CH01_RESIDUE_SOLDIER);
        if (residue != NULL && (residue->state & (US_DEAD | US_NOT_DEPLOYED)) == 0 && residue->curHP > 0)
        {
            int dx = gActiveUnit->xPos - residue->xPos;
            int dy = gActiveUnit->yPos - residue->yPos;
            if (dx < 0) dx = -dx;
            if (dy < 0) dy = -dy;
            if (dx + dy <= 2)
            {
                GradoCh01_RecordOmenFlag();
                SetFlag(EVFLAG_TMP(16));
                gEventSlots[EVT_SLOT_C] = 1;
                return;
            }
        }
    }
    gEventSlots[EVT_SLOT_C] = 0;
}

void GradoCh01_SpawnReinforceWave1(void)
{
    const struct UnitDefinition * defs;

    if (!GradoCh01_CanSpawnWave1ForTurn(gPlaySt.chapterTurnNumber, TRUE))
        return;

    if (Grado_IsEasyMode())
        defs = sGradoCh01R1Easy;
    else if (Grado_IsHardMode())
        defs = sGradoCh01R1Hard;
    else
        defs = sGradoCh01R1Normal;

    if (Grado_LoadUnitsSafe(defs) > 0)
        SetFlag(EVFLAG_TMP(17));
}

void GradoCh01_SpawnReinforceWave2(void)
{
    const struct UnitDefinition * defs;

    if (CheckFlag(EVFLAG_TMP(18)) || Grado_IsEasyMode())
        return;

    defs = Grado_IsHardMode() ? sGradoCh01R2Hard : sGradoCh01R2Normal;
    if (Grado_LoadUnitsSafe(defs) > 0)
        SetFlag(EVFLAG_TMP(18));
}

void GradoCh01_RecordClear(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH01_CLEAR, CHAPTER_L_1, 1);
    gGMData.nodes[NODE_BORDER_MULAN].state = GM_NODE_STATE_VALID;
    gGMData.nodes[NODE_CASTLE_FRELIA].state = GM_NODE_STATE_VALID;
    gGMData.nodes[NODE_IDE].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
    gGMData.units[0].location = NODE_IDE;
}

static void GradoCh01_SlotCDuesselActive(void)
{
    gEventSlots[EVT_SLOT_C] = GradoCh01_IsDuesselActive() ? 1 : 0;
}

static void GradoCh01_SlotCNatashaActive(void)
{
    gEventSlots[EVT_SLOT_C] = GradoCh01_IsNatashaActive() ? 1 : 0;
}

static CONST_DATA EventScr EventScr_GradoCh01_Opening[] = {
    MUSC(SONG_LOST_HEART)
    ASMC(GradoCh01_InitOpeningState)
    REMOVEPORTRAITS
    BACG(BG_VILLAGE_SUNSET)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_OPEN_01_NARRATION)
    TEXTEND
    REMA
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_OPEN_01_TALK)
    TEXTEND
    REMA
    ASMC(GradoCh01_SlotCDuesselActive)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_OPEN_01_DUESSEL_ACTIVE)
    TEXTEND
    REMA
LABEL(0x1)
    ASMC(GradoCh01_SlotCNatashaActive)
    BEQ(0x2, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_OPEN_01_NATASHA_ACTIVE)
    TEXTEND
    REMA
LABEL(0x2)
    FADI(16)
    CLEAN
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh01_InitOpeningState)
    FADU(16)
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh01_VisitV1[] = {
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_NORMAL_VILLAGE)
    FADU(16)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_VISIT_V1)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh01_ClaimVillage1Gold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh01_VisitV2[] = {
    ASMC(GradoCh01_VisitVillage2Recruit)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_NORMAL_VILLAGE)
    FADU(16)
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_TALK_REVA)
    TEXTEND
    REMA
    MURE(0x2)
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_UI_NOTICE_SCN_CH01_TALK_REVA)
    TEXTEND
    REMA
    GOTO(0x2)
LABEL(0x1)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_NORMAL_VILLAGE)
    FADU(16)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_VISIT_V2_OTHER)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
LABEL(0x2)
    ASMC(GradoCh01_ClaimVillage2Gold)
    BEQ(0x3, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x3)
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh01_VisitHouse[] = {
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_HOUSE)
    FADU(16)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_VISIT_HOUSE)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    SVAL(EVT_SLOT_3, ITEM_LANCE_JAVELIN)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh01_Turn2Warn[] = {
    ASMC(GradoCh01_SlotCCanWarnUpcomingReinforce)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh01_RecordReinforceWarn)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_REINFORCE_WARN)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh01_Turn3R1[] = {
    ASMC(GradoCh01_SpawnReinforceWave1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh01_Turn4R2[] = {
    ASMC(GradoCh01_SpawnReinforceWave1)
    ASMC(GradoCh01_SpawnReinforceWave2)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh01_Turn5BossAggro[] = {
    ASMC(GradoCh01_SwitchBossToAggro)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_2, GRADO_CHAR_BOSS_CH01_GARR)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_BOSS_CH01_GARR)
    CUMO_CHAR(GRADO_CHAR_BOSS_CH01_GARR)
    STAL(45)
    CURE
LABEL(0x30)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_BOSS_AGGRO)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh01_PostAction[] = {
    ASMC(GradoCh01_CheckBossDamagedAggro)
    BEQ(0x0, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_2, GRADO_CHAR_CH01_RESIDUE_SOLDIER)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_CH01_RESIDUE_SOLDIER)
    CUMO_CHAR(GRADO_CHAR_CH01_RESIDUE_SOLDIER)
    STAL(45)
    CURE
LABEL(0x30)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_OMEN_WISPER)
    TEXTEND
    REMA
LABEL(0x0)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh01_Ending[] = {
    MUSC(SONG_VICTORY)
    ASMC(GradoCh01_RecordClear)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_VILLAGE_CLEAR)
    FADU(16)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_END_01_PART1)
    TEXTEND
    REMA
    ASMC(GradoCh01_SlotCDuesselActive)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_END_01_DUESSEL_ACTIVE)
    TEXTEND
    REMA
    GOTO(0x2)
LABEL(0x1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH01_END_01_DUESSEL_RETIRED)
    TEXTEND
    REMA
LABEL(0x2)
    FADI(16)
    CLEAN
    MNC2(CHAPTER_L_2)
    ENDA
};

static CONST_DATA EventListScr sGradoCh01TurnEvents[] = {
    TURN(0, EventScr_GradoCh01_Turn2Warn, 2, 3, FACTION_BLUE)
    TURN(0, EventScr_GradoCh01_Turn3R1, 3, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh01_Turn4R2, 4, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh01_Turn5BossAggro, 5, 0, FACTION_RED)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh01CharacterEvents[] = {
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh01LocationEvents[] = {
    Village(EVFLAG_TMP(20), EventScr_GradoCh01_VisitV1, 5, 4)
    Village(EVFLAG_TMP(21), EventScr_GradoCh01_VisitV2, 11, 7)
    House(EVFLAG_TMP(22), EventScr_GradoCh01_VisitHouse, 8, 5)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh01MiscEvents[] = {
    DefeatAll(EventScr_GradoCh01_Ending)
    AFEV(0, EventScr_GradoCh01_PostAction, 0)
    CauseGameOverIfLordDies
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh01EmptyEvents[] = {
    END_MAIN
};

static CONST_DATA u8 sGradoCh01Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh01Events = {
    .turnBasedEvents = sGradoCh01TurnEvents,
    .characterBasedEvents = sGradoCh01CharacterEvents,
    .locationBasedEvents = sGradoCh01LocationEvents,
    .miscBasedEvents = sGradoCh01MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh01EmptyEvents,
    .specialEventsWhenDestSelected = sGradoCh01EmptyEvents,
    .specialEventsAfterUnitMoved = sGradoCh01EmptyEvents,
    .tutorialEvents = NULL,
    .traps = sGradoCh01Traps,
    .extraTrapsInHard = sGradoCh01Traps,
    .playerUnitsInNormal = sGradoCh01PlayerDeploySlots,
    .playerUnitsInHard = sGradoCh01PlayerDeploySlots,
    .playerUnitsChoice1InEncounter = NULL,
    .playerUnitsChoice2InEncounter = NULL,
    .playerUnitsChoice3InEncounter = NULL,
    .enemyUnitsChoice1InEncounter = NULL,
    .enemyUnitsChoice2InEncounter = NULL,
    .enemyUnitsChoice3InEncounter = NULL,
    .beginningSceneEvents = EventScr_GradoCh01_Opening,
    .endingSceneEvents = EventScr_GradoCh01_Ending,
};
