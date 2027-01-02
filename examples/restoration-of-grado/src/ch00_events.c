#include "global.h"

#include "bm.h"
#include "bmitem.h"
#include "bmmap.h"
#include "bmsave.h"
#include "bmtrap.h"
#include "bmudisp.h"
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
#include "constants/terrains.h"
#include "constants/worldmap.h"
#ifdef MODERN
#include "expansion_custom_terrain.h"
#endif
#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_visuals.h"

/*
 * CH-00: Funeral of an Empire (DOC-CH00)
 *   - Map: 16x12 graphics/map/layout/grado/CH00.mar (Fort tileset 60/0/61/62)
 *   - No Prep screen; fixed 3-unit player squad (Amelia, Duessel, Natasha)
 *   - 1,500 Gold starting treasury; Amelia starts with Slim Lance + Javelin + Vulnerary,
 *     Duessel starts as a classic FE Jagen with Steel Sword chip + Steel Axe + Silver Lance + Vulnerary
 *   - Only Amelia's defeat triggers Game Over; Duessel & Natasha retire via #327 state
 *   - Cortege NPC loss degrades secondary reward (GRADO_FLAG_CH00_CORTEGE_LOST), no Game Over
 *   - Finite, difficulty-scaled reinforcements R1/R2 with Turn-2 fair warning
 */

int Grado_IsHardMode(void)
{
    return (gPlaySt.chapterStateBits & PLAY_FLAG_HARD) != 0;
}

int Grado_IsEasyMode(void)
{
    return ((gPlaySt.chapterStateBits & PLAY_FLAG_HARD) == 0
        && gPlaySt.config.controller == 0);
}

static void Grado_ApplyChapterDifficultyBonus(struct Unit * unit, const struct UnitDefinition * def)
{
    const struct ROMChapterData * chapterData;

    if (unit == NULL || def == NULL || unit->pCharacterData == NULL)
        return;

    if (def->allegiance != FACTION_ID_RED || unit->pCharacterData->number < 0x3C)
        return;

    chapterData = GetROMChapterStruct(gPlaySt.chapterIndex);
    if (chapterData == NULL)
        return;

    if (Grado_IsHardMode())
        UnitApplyBonusLevels(unit, chapterData->difficultModeLevelBonus);
    else if (Grado_IsEasyMode())
    {
        if (!def->autolevel)
        {
            /* Non-autoleveled bosses (especially recurring promoted villains whose
             * chapter level exceeds baseLevel, e.g. CH-13 Baldric / CH-16 Weiss /
             * CH-18 Roderich) carry authored fixed stats. Vanilla UnitAutolevelPenalty
             * would invoke UnitAutolevel() when level > baseLevel and BUFF them on
             * Easy! Clamp level across UnitApplyBonusLevels so autoleveling never
             * runs, then apply a direct bounded Easy stat malus when unchanged. */
            s8 savedLevel = unit->level;
            s8 beforePow = unit->pow;
            int malus = chapterData->easyModeLevelMalus;
            int statDrop = (malus >= 2) ? (malus / 2) : 1;

            if (unit->level > unit->pCharacterData->baseLevel)
                unit->level = unit->pCharacterData->baseLevel;
            UnitApplyBonusLevels(unit, -malus);
            unit->level = savedLevel;

            if (malus > 0 && unit->pow == beforePow)
            {
                if (unit->maxHP > malus + 8)
                {
                    unit->maxHP = (s8)(unit->maxHP - malus);
                    unit->curHP = unit->maxHP;
                }
                if (unit->pow > statDrop + 1) unit->pow = (s8)(unit->pow - statDrop);
                if (unit->skl > statDrop + 1) unit->skl = (s8)(unit->skl - statDrop);
                if (unit->spd > statDrop + 1) unit->spd = (s8)(unit->spd - statDrop);
                if (unit->def > statDrop)     unit->def = (s8)(unit->def - statDrop);
                if (unit->res > statDrop)     unit->res = (s8)(unit->res - statDrop);
            }
        }
        else
        {
            UnitApplyBonusLevels(unit, -chapterData->easyModeLevelMalus);
        }
    }
    else
        UnitApplyBonusLevels(unit, -chapterData->normalModeLevelMalus);
}

struct Unit * Grado_LoadUnitWithDifficulty(const struct UnitDefinition * def)
{
    struct Unit * unit;

    if (def == NULL || def->charIndex == 0)
        return NULL;

    unit = LoadUnit(def);
    if (unit != NULL)
        Grado_ApplyChapterDifficultyBonus(unit, def);
    return unit;
}

void Grado_RefreshMapUnits(void)
{
    RefreshEntityBmMaps();
    RefreshUnitSprites();
}

int Grado_IsUnitVisibleOnMap(u8 charId)
{
    struct Unit * unit = GetUnitFromCharId(charId);

    if (!UNIT_IS_VALID(unit))
        return FALSE;
    if ((unit->state & (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED | US_RESCUED | US_BIT9)) != 0)
        return FALSE;
    if (unit->curHP <= 0)
        return FALSE;
    if (unit->xPos < 0 || unit->yPos < 0
        || unit->xPos >= gBmMapSize.x || unit->yPos >= gBmMapSize.y)
        return FALSE;
    if (gBmMapUnit == NULL || gBmMapUnit[unit->yPos] == NULL)
        return FALSE;
    if (gBmMapUnit[unit->yPos][unit->xPos] != (u8)unit->index)
        return FALSE;
    if (unit->pMapSpriteHandle == NULL
        || (unit->pMapSpriteHandle->config & 0x80) != 0
        || unit->pMapSpriteHandle->xDisplay != unit->xPos * 16
        || unit->pMapSpriteHandle->yDisplay != unit->yPos * 16)
        return FALSE;

    return TRUE;
}

void Grado_SlotCIsUnitVisibleOnMap(void)
{
    gEventSlots[EVT_SLOT_C] = Grado_IsUnitVisibleOnMap((u8)gEventSlots[EVT_SLOT_2]) ? 1u : 0u;
}

int Grado_LoadEnemyUnits(const struct UnitDefinition * defs)
{
    int count = 0;

    if (defs == NULL)
        return 0;

    while (defs->charIndex != 0)
    {
        if (Grado_LoadUnitWithDifficulty(defs) != NULL)
            count++;
        defs++;
    }
    if (count > 0)
        Grado_RefreshMapUnits();
    return count;
}

int GradoCh00_IsDuesselActive(void)
{
    u16 retired = 0;
    struct Unit * duessel;

    if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_DUESSEL, CHAPTER_L_PROLOGUE, &retired)
        == GRADO_STATE_VALUE_VALID && retired != 0)
        return FALSE;

    duessel = GetUnitFromCharId(GRADO_CHAR_DUESSEL);
    if (duessel == NULL || (duessel->state & (US_DEAD | US_NOT_DEPLOYED)) != 0)
        return FALSE;

    return TRUE;
}

/* Fixed 3-unit CH-00 player squad on walkable West Memorial Chamber tiles. */
static const struct UnitDefinition sGradoCh00PlayerUnits[] = {
    {
        .charIndex = GRADO_CHAR_AMELIA,
        .classIndex = CLASS_RECRUIT,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 2,
        .yPosition = 5,
        .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_DUESSEL,
        .classIndex = CLASS_GREAT_KNIGHT,
        .allegiance = FACTION_ID_BLUE,
        .level = 8,
        .xPosition = 2,
        .yPosition = 4,
        .items = { ITEM_SWORD_STEEL, ITEM_AXE_STEEL, ITEM_LANCE_SILVER, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_NATASHA,
        .classIndex = CLASS_CLERIC,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 2,
        .yPosition = 6,
        .items = { ITEM_STAFF_HEAL },
    },
    { 0 },
};

/* Green funeral procession NPCs (protected secondary objective; loss never triggers Game Over). */
static const struct UnitDefinition sGradoCh00CortegeUnits[] = {
    {
        .charIndex = GRADO_CHAR_CORTEGE,
        .classIndex = CLASS_CIVILIAN_M2,
        .allegiance = FACTION_ID_GREEN,
        .level = 1,
        .xPosition = 1,
        .yPosition = 5,
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CORTEGE,
        .classIndex = CLASS_CIVILIAN_F2,
        .allegiance = FACTION_ID_GREEN,
        .level = 1,
        .xPosition = 1,
        .yPosition = 6,
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CORTEGE,
        .classIndex = CLASS_CIVILIAN_M2,
        .allegiance = FACTION_ID_GREEN,
        .level = 1,
        .xPosition = 3,
        .yPosition = 7,
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

/* CH-00 Enemy formation (Normal/Hard baseline: X1..X7 + BOSS-CH00-RAIDER). */
static const struct UnitDefinition sGradoCh00EnemyUnitsNormal[] = {
    /* X1: Flag Raider Fighter Lv 3 */
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 4,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* X2: Cortege Hunter Fighter Lv 3 */
    {
        .charIndex = GRADO_CHAR_CH00_CORTEGE_HUNTER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 10,
        .yPosition = 3,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* X3: Flag Raider Hand Axe Fighter Lv 2 */
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 5,
        .items = { ITEM_AXE_HANDAXE },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* X4: Flag Raider Fighter Lv 4 */
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 4,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 6,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* X5: Deserter Myrmidon Lv 3 */
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_MYRMIDON,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 6,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_0C, 0, 0 },
    },
    /* X6: Deserter Archer Lv 2 */
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 7,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    /* X7: Flag Raider Fighter Lv 2 */
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 4,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    /* B: BOSS-CH00-RAIDER (Fighter Lv 6, Guard AI -> switches to Active on Turn 4 or damage) */
    {
        .charIndex = GRADO_CHAR_BOSS_CH00_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 6,
        .xPosition = 14,
        .yPosition = 5,
        .itemDrop = TRUE,
        .items = { ITEM_AXE_IRON, ITEM_AXE_HANDAXE, ITEM_VULNERARY },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

/* Easy mode formation: removes X7, lowers Boss to Lv 5 without Hand Axe. */
static const struct UnitDefinition sGradoCh00EnemyUnitsEasy[] = {
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 1,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 4,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH00_CORTEGE_HUNTER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 1,
        .autolevel = TRUE,
        .xPosition = 10,
        .yPosition = 3,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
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
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 6,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_MYRMIDON,
        .allegiance = FACTION_ID_RED,
        .level = 1,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 6,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_0C, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 1,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 7,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_BOSS_CH00_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 5,
        .xPosition = 14,
        .yPosition = 5,
        .itemDrop = TRUE,
        .items = { ITEM_AXE_IRON, ITEM_VULNERARY },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

/* Finite Reinforcement Wave 1 (Northern Mausoleum Stairs (12,1)/(13,1)/(12,2)). */
static const struct UnitDefinition sGradoCh00Reinforce1Easy[] = {
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 1,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh00Reinforce1Normal[] = {
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 1,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 1,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh00Reinforce1Hard[] = {
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 1,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 1,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 2,
        .items = { ITEM_AXE_HANDAXE },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

/* Finite Reinforcement Wave 2 (East Hall south corridor (13,9)/(12,9)/(11,9)). */
static const struct UnitDefinition sGradoCh00Reinforce2Normal[] = {
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 9,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 9,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh00Reinforce2Hard[] = {
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 2,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 9,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 9,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH00_FLAG_RAIDER,
        .classIndex = CLASS_MYRMIDON,
        .allegiance = FACTION_ID_RED,
        .level = 3,
        .autolevel = TRUE,
        .xPosition = 11,
        .yPosition = 9,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

void GradoCh00_InitOpeningState(void)
{
    /* Anchor A: 1,500 Gold starting treasury; fixed 3-unit squad + Cortege NPCs + enemies. */
    gPlaySt.partyGoldAmount = 1500;
    GradoState_WriteSymbol(GRADO_FLAG_CH00_OPENED, CHAPTER_L_PROLOGUE, 1);

    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh00PlayerUnits);
    if (GetUnitFromCharId(GRADO_CHAR_CORTEGE) == NULL)
        LoadUnits(sGradoCh00CortegeUnits);
    if (GetUnitFromCharId(GRADO_CHAR_BOSS_CH00_RAIDER) == NULL)
    {
        Grado_LoadEnemyUnits(Grado_IsEasyMode()
            ? sGradoCh00EnemyUnitsEasy
            : sGradoCh00EnemyUnitsNormal);
    }

    gPlaySt.xCursor = 2;
    gPlaySt.yCursor = 5;
    SetCursorMapPosition(2, 5);
    Grado_RefreshMapUnits();
}

void GradoCh00_RecordOmenFlag(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH00_OMEN, CHAPTER_L_PROLOGUE, 1);
}

void GradoCh00_RecordReinforceWarn(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH00_WARN, CHAPTER_L_PROLOGUE, 1);
}

static int GradoCh00_IsRaiderActive(void)
{
    struct Unit * boss = GetUnitFromCharId(GRADO_CHAR_BOSS_CH00_RAIDER);

    return (boss != NULL && (boss->state & (US_DEAD | US_NOT_DEPLOYED)) == 0 && boss->curHP > 0)
        ? TRUE : FALSE;
}

static int GradoCh00_GetFirstWaveTurn(void)
{
    return Grado_IsEasyMode() ? 4 : 3;
}

static int GradoCh00_CanSpawnWave1ForTurn(int turnNumber, int allowDirectZeroTurn)
{
    if (CheckFlag(EVFLAG_TMP(11)))
        return FALSE;
    if (allowDirectZeroTurn && turnNumber == 0 && !Grado_IsEasyMode())
        return TRUE;
    return (turnNumber >= GradoCh00_GetFirstWaveTurn()) ? TRUE : FALSE;
}

static void GradoCh00_SlotCCanWarnUpcomingReinforce(void)
{
    u16 warned = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH00_WARN, CHAPTER_L_PROLOGUE, &warned)
            == GRADO_STATE_VALUE_VALID && warned != 0)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    gEventSlots[EVT_SLOT_C] = (GradoCh00_IsRaiderActive()
        && GradoCh00_CanSpawnWave1ForTurn(gPlaySt.chapterTurnNumber + 1, FALSE)) ? 1 : 0;
}

void GradoCh00_SwitchBossToAggro(void)
{
    struct Unit * boss = GetUnitFromCharId(GRADO_CHAR_BOSS_CH00_RAIDER);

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
    SetFlag(EVFLAG_TMP(10));
}

void GradoCh00_CheckBossDamagedAggro(void)
{
    struct Unit * boss;

    if (CheckFlag(EVFLAG_TMP(10)))
        return;

    boss = GetUnitFromCharId(GRADO_CHAR_BOSS_CH00_RAIDER);
    if (boss != NULL && (boss->state & US_DEAD) == 0 && boss->curHP < boss->maxHP)
        GradoCh00_SwitchBossToAggro();
}

void GradoCh00_CheckCortegeStatus(void)
{
    int i;
    int alive = 0;
    u16 alreadyLost = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH00_CORTEGE_LOST, CHAPTER_L_PROLOGUE, &alreadyLost)
        == GRADO_STATE_VALUE_VALID && alreadyLost != 0)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
    {
        struct Unit * unit = GetUnit(i);
        if (UNIT_IS_VALID(unit)
            && (unit->state & US_DEAD) == 0
            && unit->pCharacterData->number == GRADO_CHAR_CORTEGE)
        {
            alive++;
        }
    }

    if (alive == 0)
    {
        /* Cortege loss degrades secondary reward only; never triggers Game Over. */
        GradoState_WriteSymbol(GRADO_FLAG_CH00_CORTEGE_LOST, CHAPTER_L_PROLOGUE, 1);
        gEventSlots[EVT_SLOT_C] = 1;
    }
    else
    {
        gEventSlots[EVT_SLOT_C] = 0;
    }
}

static int Grado_IsTileOccupied(int x, int y)
{
    int i;

    /* Reserve the active visiting/acting unit's tile even while US_HIDDEN
     * (e.g., during ActionVisitAndSeize while the movement sprite hides the
     * visitor) so recruits never overlap the active unit on its village tile. */
    if (UNIT_IS_VALID(gActiveUnit)
        && (gActiveUnit->state & (US_DEAD | US_NOT_DEPLOYED | US_RESCUED | US_BIT16)) == 0
        && gActiveUnit->xPos == x && gActiveUnit->yPos == y)
        return TRUE;

    for (i = 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * unit = GetUnit(i);
        if (!UNIT_IS_VALID(unit))
            continue;
        if (unit->state & (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED | US_RESCUED))
            continue;
        if (unit->xPos == x && unit->yPos == y)
            return TRUE;
    }
    return FALSE;
}

static int Grado_IsTileWalkableForSpawn(int x, int y, u8 classId)
{
    u8 tid;
    const struct ClassData * cls;
    const s8 * movCost = NULL;

    if (x < 0 || y < 0 || x >= gBmMapSize.x || y >= gBmMapSize.y)
        return FALSE;
    if (gBmMapTerrain == NULL || gBmMapTerrain[y] == NULL)
        return TRUE;
    tid = gBmMapTerrain[y][x];
#ifdef MODERN
    if (tid >= EXPANSION_TERRAIN_MAX)
        return FALSE;
#else
    if (tid >= TERRAIN_COUNT)
        return FALSE;
#endif

    if (classId != 0)
    {
        cls = GetClassData(classId);
        if (cls != NULL)
        {
            int weatherIdx = 0;
            if (gPlaySt.chapterWeatherId == WEATHER_RAIN)
                weatherIdx = 1;
            else if (gPlaySt.chapterWeatherId == WEATHER_SNOW
                || gPlaySt.chapterWeatherId == WEATHER_SNOWSTORM)
                weatherIdx = 2;
            movCost = cls->pMovCostTable[weatherIdx];
            if (movCost == NULL)
                movCost = cls->pMovCostTable[0];
        }
    }

    if (movCost != NULL)
#ifdef MODERN
        return ExpansionTerrain_GetMoveCost(movCost, tid) > 0;
#else
        return movCost[tid] > 0;
#endif

#ifdef MODERN
    if (tid >= TERRAIN_COUNT)
        return ExpansionTerrain_GetMoveCost(TerrainTable_MovCost_CommonT1Normal, tid) > 0;
#endif

    switch (tid)
    {
        case TERRAIN_NONE:
        case TERRAIN_VILLAGE_CLOSED:
        case TERRAIN_THICKET:
        case TERRAIN_RIVER:
        case TERRAIN_PEAK:
        case TERRAIN_SEA:
        case TERRAIN_LAKE:
        case TERRAIN_FENCE_REGULAR:
        case TERRAIN_WALL_REGULAR:
        case TERRAIN_WALL_DAMAGED:
        case TERRAIN_DOOR:
        case TERRAIN_ROOF:
        case TERRAIN_CLIFF:
        case TERRAIN_VALLEY:
        case TERRAIN_FENCE_32:
        case TERRAIN_SNAG:
        case TERRAIN_SKY:
        case TERRAIN_DEEPS:
        case TERRAIN_WATER:
        case TERRAIN_BRACE:
        case TERRAIN_MAST:
        case TERRAIN_TILE_2C:
        case TERRAIN_TILE_2E:
        case TERRAIN_BONE:
        case TERRAIN_DARK:
            return FALSE;
        default:
            return TRUE;
    }
}

/* Occupancy-aware reinforcement loader (4929602076): places each unit on its
 * target tile if free, otherwise searches nearest walkable unoccupied tile
 * within Manhattan radius 1..4 using the spawning class's movement-cost table
 * so reinforcements never overwrite occupying units or land on impassable tiles. */
int Grado_LoadUnitsSafe(const struct UnitDefinition * defs)
{
    const struct UnitDefinition * d;
    int loaded = 0;

    if (defs == NULL)
        return 0;

    for (d = defs; d->charIndex != 0; d++)
    {
        struct UnitDefinition single;
        int tx = d->xPosition;
        int ty = d->yPosition;
        int found = FALSE;
        u8 classId = d->classIndex;

        if (classId == 0)
        {
            const struct CharacterData * cdata = GetCharacterData(d->charIndex);
            if (cdata != NULL)
                classId = cdata->defaultClass;
        }

        if (!Grado_IsTileOccupied(tx, ty) && Grado_IsTileWalkableForSpawn(tx, ty, classId))
        {
            found = TRUE;
        }
        else
        {
            int radius;
            for (radius = 1; radius <= 4 && !found; radius++)
            {
                int dx;
                for (dx = -radius; dx <= radius && !found; dx++)
                {
                    int rem = radius - (dx < 0 ? -dx : dx);
                    int s;
                    for (s = -1; s <= 1; s += 2)
                    {
                        int nx = tx + dx;
                        int ny = ty + s * rem;
                        if (Grado_IsTileWalkableForSpawn(nx, ny, classId) && !Grado_IsTileOccupied(nx, ny))
                        {
                            tx = nx;
                            ty = ny;
                            found = TRUE;
                            break;
                        }
                        if (rem == 0)
                            break;
                    }
                }
            }
        }

        if (!found)
            continue;

        single = *d;
        single.xPosition = tx;
        single.yPosition = ty;
        if (Grado_LoadUnitWithDifficulty(&single) != NULL)
            loaded++;
    }

    if (loaded > 0)
        Grado_RefreshMapUnits();
    return loaded;
}

void GradoCh00_SpawnReinforceWave1(void)
{
    const struct UnitDefinition * defs;

    if (!GradoCh00_CanSpawnWave1ForTurn(gPlaySt.chapterTurnNumber, TRUE))
        return;

    if (Grado_IsEasyMode())
        defs = sGradoCh00Reinforce1Easy;
    else if (Grado_IsHardMode())
        defs = sGradoCh00Reinforce1Hard;
    else
        defs = sGradoCh00Reinforce1Normal;

    if (Grado_LoadUnitsSafe(defs) > 0)
        SetFlag(EVFLAG_TMP(11));
}

void GradoCh00_SpawnReinforceWave2(void)
{
    const struct UnitDefinition * defs;

    if (CheckFlag(EVFLAG_TMP(12)) || Grado_IsEasyMode())
        return;

    defs = Grado_IsHardMode() ? sGradoCh00Reinforce2Hard : sGradoCh00Reinforce2Normal;
    if (Grado_LoadUnitsSafe(defs) > 0)
        SetFlag(EVFLAG_TMP(12));
}

void GradoCh00_RecordClear(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH00_CLEAR, CHAPTER_L_PROLOGUE, 1);
    GradoCh00_RecordOmenFlag();
    /* Advance active world-map story node from CH-00 to CH-01 (NODE_CASTLE_FRELIA). */
    gGMData.nodes[NODE_BORDER_MULAN].state = GM_NODE_STATE_VALID;
    gGMData.nodes[NODE_CASTLE_FRELIA].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
    gGMData.units[0].location = NODE_CASTLE_FRELIA;
}

static void GradoCh00_SlotCDuesselActive(void)
{
    gEventSlots[EVT_SLOT_C] = GradoCh00_IsDuesselActive() ? 1 : 0;
}

CONST_DATA EventScr EventScr_GradoCh00_GameOverAmelia[] = {
    EVBIT_MODIFY(0x3)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_GAMEOVER_AMELIA_PART1)
    TEXTEND
    REMA
    ASMC(GradoCh00_SlotCDuesselActive)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_GAMEOVER_AMELIA_DUESSEL_PRESENT)
    TEXTEND
    REMA
LABEL(0x1)
    ENUT(EVFLAG_GAMEOVER)
    ENDA
};

static void GradoCh00_SlotCCortegeSurvivors(void)
{
    int i;
    int alive = 0;

    for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
    {
        struct Unit * unit = GetUnit(i);
        if (UNIT_IS_VALID(unit)
            && (unit->state & US_DEAD) == 0
            && unit->pCharacterData->number == GRADO_CHAR_CORTEGE)
        {
            alive++;
        }
    }
    gEventSlots[EVT_SLOT_C] = (u32)alive;
}

static void GradoCh00_SlotCCortegeLost(void)
{
    u16 lost = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH00_CORTEGE_LOST, CHAPTER_L_PROLOGUE, &lost)
        == GRADO_STATE_VALUE_VALID && lost != 0)
        gEventSlots[EVT_SLOT_C] = 1;
    else
        gEventSlots[EVT_SLOT_C] = 0;
}

static CONST_DATA EventScr EventScr_GradoCh00_Opening[] = {
    MUSC(SONG_SORROW)
    ASMC(GradoCh00_InitOpeningState)
    EvtTextStartType2
    BACG(GRADO_CG_FUNERAL_OMEN)
    FADU(16)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_OPEN_01)
    TEXTEND
    MUSC(SONG_TENSION)
    TEXTCONT
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_OPEN_01_OBJECTIVE_NOTICE)
    TEXTEND
    REMA
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh00_Turn2Warn[] = {
    ASMC(GradoCh00_SlotCCanWarnUpcomingReinforce)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh00_RecordReinforceWarn)
    SVAL(EVT_SLOT_2, GRADO_CHAR_BOSS_CH00_RAIDER)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_BOSS_CH00_RAIDER)
    CUMO_CHAR(GRADO_CHAR_BOSS_CH00_RAIDER)
    STAL(45)
    CURE
LABEL(0x30)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_REINFORCE_WARN)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh00_Turn3Reinforce[] = {
    ASMC(GradoCh00_SpawnReinforceWave1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh00_Turn4AggroAndReinforce[] = {
    ASMC(GradoCh00_SpawnReinforceWave1)
    ASMC(GradoCh00_SpawnReinforceWave2)
    ASMC(GradoCh00_SwitchBossToAggro)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_2, GRADO_CHAR_BOSS_CH00_RAIDER)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_BOSS_CH00_RAIDER)
    CUMO_CHAR(GRADO_CHAR_BOSS_CH00_RAIDER)
    STAL(45)
    CURE
LABEL(0x30)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_BOSS_AGGRO)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static void GradoCh00_CanTriggerOmenAltar(void)
{
    u16 seen = 0;

    if (gPlaySt.faction != FACTION_BLUE
        || gActiveUnit == NULL
        || gActiveUnit->pCharacterData == NULL
        || UNIT_FACTION(gActiveUnit) != FACTION_BLUE
        || (gActiveUnit->state & US_DEAD) != 0
        || (gActiveUnit->pClassData != NULL && gActiveUnit->pClassData->number == CLASS_PHANTOM))
    {
        ClearFlag(EVFLAG_TMP(13));
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    if (GradoState_ReadSymbol(GRADO_FLAG_CH00_OMEN, CHAPTER_L_PROLOGUE, &seen)
        == GRADO_STATE_VALUE_VALID && seen != 0)
    {
        SetFlag(EVFLAG_TMP(13));
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    SetFlag(EVFLAG_TMP(13));
    gEventSlots[EVT_SLOT_C] = 1;
}

static CONST_DATA EventScr EventScr_GradoCh00_OmenAltar[] = {
    ASMC(GradoCh00_CanTriggerOmenAltar)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh00_RecordOmenFlag)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_OMEN_FLAG)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh00_PostActionChecks[] = {
    ASMC(GradoCh00_CheckBossDamagedAggro)
    ASMC(GradoCh00_CheckCortegeStatus)
    BEQ(0x0, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_CORTEGE_LOST_PART1)
    TEXTEND
    REMA
    ASMC(GradoCh00_SlotCDuesselActive)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_CORTEGE_LOST_DUESSEL_ACTIVE)
    TEXTEND
    REMA
    GOTO(0x0)
LABEL(0x1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_CORTEGE_LOST_DUESSEL_ABSENT)
    TEXTEND
    REMA
LABEL(0x0)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh00_Ending[] = {
    MUSC(SONG_INTO_THE_SHADOW_OF_VICTORY)
    ASMC(GradoCh00_RecordClear)
    FADI(16)
    REMOVEPORTRAITS
    BACG(GRADO_BG_IMPERIAL_TOMB)
    FADU(16)
    ASMC(GradoCh00_SlotCDuesselActive)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_END_01_DUESSEL_ACTIVE)
    TEXTEND
    REMA
    GOTO(0x2)
LABEL(0x1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_END_01_DUESSEL_ABSENT)
    TEXTEND
    REMA
LABEL(0x2)
    ASMC(GradoCh00_SlotCCortegeLost)
    BEQ(0x3, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_END_01_CORTEGE_LOST)
    TEXTEND
    REMA
    GOTO(0x6)
LABEL(0x3)
    /* Tiered Cortege survivor reward: all 3 intact -> Elixir; 1-2 intact -> Vulnerary. */
    ASMC(GradoCh00_SlotCCortegeSurvivors)
    BEQ(0x6, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_1, 3)
    BNE(0x7, EVT_SLOT_C, EVT_SLOT_1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_END_01_CORTEGE_INTACT)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    SVAL(EVT_SLOT_3, ITEM_ELIXIR)
    GIVEITEMTO(GRADO_CHAR_AMELIA)
    GOTO(0x6)
LABEL(0x7)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH00_END_01_CORTEGE_PARTIAL)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    SVAL(EVT_SLOT_3, ITEM_VULNERARY)
    GIVEITEMTO(GRADO_CHAR_AMELIA)
LABEL(0x6)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_PLAIN_1_SUNSET)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_WM_CH00_PART1)
    TEXTEND
    REMA
    ASMC(GradoCh00_SlotCDuesselActive)
    BEQ(0x4, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_WM_CH00_DUESSEL_ACTIVE)
    TEXTEND
    REMA
    GOTO(0x5)
LABEL(0x4)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_WM_CH00_DUESSEL_ABSENT)
    TEXTEND
    REMA
LABEL(0x5)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_WM_CH00_PART4)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    MNC2(CHAPTER_L_1)
    ENDA
};

static CONST_DATA EventListScr sGradoCh00TurnEvents[] = {
    TURN(0, EventScr_GradoCh00_Turn2Warn, 2, 3, FACTION_BLUE)
    TURN(0, EventScr_GradoCh00_Turn3Reinforce, 3, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh00_Turn4AggroAndReinforce, 4, 0, FACTION_RED)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh00CharEvents[] = {
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh00LocationEvents[] = {
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh00MiscEvents[] = {
    DefeatBoss(EventScr_GradoCh00_Ending)
    AREA(EVFLAG_TMP(13), EventScr_GradoCh00_OmenAltar, 3, 3, 5, 4)
    AFEV(0, EventScr_GradoCh00_PostActionChecks, 0)
    CauseGameOverIfLordDies
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh00EmptyEvents[] = {
    END_MAIN
};

static CONST_DATA u8 sGradoCh00EmptyTraps[] = {
    TRAP_NONE,
};

CONST_DATA struct ChapterEventGroup gGradoCh00Events = {
    .turnBasedEvents = sGradoCh00TurnEvents,
    .characterBasedEvents = sGradoCh00CharEvents,
    .locationBasedEvents = sGradoCh00LocationEvents,
    .miscBasedEvents = sGradoCh00MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh00EmptyEvents,
    .specialEventsWhenDestSelected = sGradoCh00EmptyEvents,
    .specialEventsAfterUnitMoved = sGradoCh00EmptyEvents,
    .tutorialEvents = NULL,
    .traps = sGradoCh00EmptyTraps,
    .extraTrapsInHard = sGradoCh00EmptyTraps,
    .playerUnitsInNormal = sGradoCh00PlayerUnits,
    .playerUnitsInHard = sGradoCh00PlayerUnits,
    .beginningSceneEvents = EventScr_GradoCh00_Opening,
    .endingSceneEvents = EventScr_GradoCh00_Ending,
};
