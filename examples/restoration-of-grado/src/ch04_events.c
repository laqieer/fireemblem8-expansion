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
 * CH-04: Village in Ashes (DOC-CH04)
 *   - Map: 18x13 graphics/map/layout/grado/CH04.mar (Ruined village tileset 1/0/2/3)
 *   - Victory: Escape — all deployed player units (including Amelia) exit via E (0,3)(0,4)(0,5)
 *   - 4 distinct named Civilians CIV-01..04 ((7,4),(11,4),(12,6),(8,8)):
 *       * Idempotent per-identity evacuation recorded in GRADO_FACT_CIV_01..04
 *       * GRADO_FLAG_CH04_EVAC_COUNT projects exact set cardinality 0..4
 *       * Rescued civilians count ONLY when their carrier actually exits via E
 *       * Rein (13,8) is recruited via Talk by any player unit and NEVER counted as a civilian
 *   - Village (9,5): +1,000G (GRADO_FLAG_CH04_VILLAGE)
 *   - Gratitude House (5,10): +200G (GRADO_FLAG_CH04_HOUSE)
 *   - Chest (14,3): +800G + Lockpick (GRADO_FLAG_CH04_CHEST; optional loot, never soft-locks)
 *   - Cellar (11,2) adjacency omen (GRADO_FLAG_CH04_OMEN)
 *   - Boss Hagen (9,1) switches to civilian-targeting AI on Turn 3 or proximity; kill is optional
 *   - Easy/Normal/Hard finite R1 (chasm (17,6), T3/T5/T7) & R2 (granary (9,0), T4)
 */

static const struct UnitDefinition sGradoCh04PlayerDeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 1, .xPosition = 2, .yPosition = 4, .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 8, .xPosition = 3, .yPosition = 4, .items = { ITEM_SWORD_STEEL, ITEM_AXE_STEEL, ITEM_LANCE_SILVER, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 2, .yPosition = 5, .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 1, .xPosition = 3, .yPosition = 5, .items = { ITEM_STAFF_HEAL } },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 2, .yPosition = 6, .items = { ITEM_DARK_FLUX, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_REVA,    .classIndex = CLASS_ARCHER_F,     .allegiance = FACTION_ID_BLUE, .level = 2, .xPosition = 3, .yPosition = 6, .items = { ITEM_BOW_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_ODO,     .classIndex = CLASS_ARMOR_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 4, .xPosition = 2, .yPosition = 7, .items = { ITEM_LANCE_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_PERRIN,  .classIndex = CLASS_CAVALIER,     .allegiance = FACTION_ID_BLUE, .level = 3, .xPosition = 3, .yPosition = 7, .items = { ITEM_LANCE_IRON, ITEM_VULNERARY } },
    { 0 },
};

static const struct UnitDefinition sGradoCh04FallbackParty[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 1, .xPosition = 2, .yPosition = 4, .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 8, .xPosition = 3, .yPosition = 4, .items = { ITEM_SWORD_STEEL, ITEM_AXE_STEEL, ITEM_LANCE_SILVER, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 2, .yPosition = 5, .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 1, .xPosition = 3, .yPosition = 5, .items = { ITEM_STAFF_HEAL } },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 2, .yPosition = 6, .items = { ITEM_DARK_FLUX, ITEM_VULNERARY } },
    { 0 },
};

/* 4 distinct named Civilians + Rein (Thief, green recruitable at (13,8)). */
static const struct UnitDefinition sGradoCh04NpcUnits[] = {
    { .charIndex = GRADO_CHAR_CH04_CIV_01, .classIndex = CLASS_CIVILIAN_F2, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 7,  .yPosition = 4, .ai = { AI_A_06, AI_B_0C, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CIV_02, .classIndex = CLASS_CIVILIAN_M2, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 11, .yPosition = 4, .ai = { AI_A_06, AI_B_0C, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CIV_03, .classIndex = CLASS_CIVILIAN_F2, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 12, .yPosition = 6, .ai = { AI_A_06, AI_B_0C, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CIV_04, .classIndex = CLASS_CIVILIAN_M2, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 8,  .yPosition = 8, .ai = { AI_A_06, AI_B_0C, 0, 0 } },
    { .charIndex = GRADO_CHAR_REIN,        .classIndex = CLASS_THIEF,       .allegiance = FACTION_ID_GREEN, .level = 3, .xPosition = 13, .yPosition = 8, .items = { ITEM_SWORD_IRON, ITEM_LOCKPICK }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh04EnemiesNormal[] = {
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP,   .classIndex = CLASS_FIGHTER,   .allegiance = FACTION_ID_RED, .level = 6, .autolevel = TRUE, .xPosition = 8,  .yPosition = 2,  .items = { ITEM_AXE_IRON }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP,   .classIndex = CLASS_MERCENARY, .allegiance = FACTION_ID_RED, .level = 6, .autolevel = TRUE, .xPosition = 10, .yPosition = 2,  .itemDrop = TRUE, .items = { ITEM_SWORD_IRON, ITEM_VULNERARY }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP,   .classIndex = CLASS_SOLDIER,   .allegiance = FACTION_ID_RED, .level = 5, .autolevel = TRUE, .xPosition = 8,  .yPosition = 1,  .items = { ITEM_LANCE_IRON }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER, .classIndex = CLASS_REVENANT,  .allegiance = FACTION_ID_RED, .level = 5, .autolevel = TRUE, .xPosition = 17, .yPosition = 3,  .items = { ITEM_MONSTER_ROTTENCLW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER, .classIndex = CLASS_REVENANT,  .allegiance = FACTION_ID_RED, .level = 6, .autolevel = TRUE, .xPosition = 17, .yPosition = 4,  .items = { ITEM_MONSTER_ROTTENCLW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER, .classIndex = CLASS_BAEL,      .allegiance = FACTION_ID_RED, .level = 6, .autolevel = TRUE, .xPosition = 17, .yPosition = 11, .items = { ITEM_MONSTER_SHARPCLAW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER, .classIndex = CLASS_MOGALL,    .allegiance = FACTION_ID_RED, .level = 5, .autolevel = TRUE, .xPosition = 17, .yPosition = 2,  .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP,   .classIndex = CLASS_ARCHER,    .allegiance = FACTION_ID_RED, .level = 6, .autolevel = TRUE, .xPosition = 10, .yPosition = 1,  .items = { ITEM_BOW_IRON }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_BOSS_CH04_HAGEN,    .classIndex = CLASS_FIGHTER,   .allegiance = FACTION_ID_RED, .level = 9, .xPosition = 9, .yPosition = 1, .itemDrop = TRUE, .items = { ITEM_AXE_STEEL, ITEM_AXE_HANDAXE, ITEM_VULNERARY }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh04EnemiesEasy[] = {
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP,   .classIndex = CLASS_FIGHTER,   .allegiance = FACTION_ID_RED, .level = 4, .autolevel = TRUE, .xPosition = 8,  .yPosition = 2,  .items = { ITEM_AXE_IRON }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP,   .classIndex = CLASS_MERCENARY, .allegiance = FACTION_ID_RED, .level = 4, .autolevel = TRUE, .xPosition = 10, .yPosition = 2,  .itemDrop = TRUE, .items = { ITEM_SWORD_IRON, ITEM_VULNERARY }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP,   .classIndex = CLASS_SOLDIER,   .allegiance = FACTION_ID_RED, .level = 3, .autolevel = TRUE, .xPosition = 8,  .yPosition = 1,  .items = { ITEM_LANCE_IRON }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER, .classIndex = CLASS_REVENANT,  .allegiance = FACTION_ID_RED, .level = 3, .autolevel = TRUE, .xPosition = 17, .yPosition = 3,  .items = { ITEM_MONSTER_ROTTENCLW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER, .classIndex = CLASS_REVENANT,  .allegiance = FACTION_ID_RED, .level = 4, .autolevel = TRUE, .xPosition = 17, .yPosition = 4,  .items = { ITEM_MONSTER_ROTTENCLW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER, .classIndex = CLASS_BAEL,      .allegiance = FACTION_ID_RED, .level = 4, .autolevel = TRUE, .xPosition = 17, .yPosition = 11, .items = { ITEM_MONSTER_SHARPCLAW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP,   .classIndex = CLASS_ARCHER,    .allegiance = FACTION_ID_RED, .level = 4, .autolevel = TRUE, .xPosition = 10, .yPosition = 1,  .items = { ITEM_BOW_IRON }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_BOSS_CH04_HAGEN,    .classIndex = CLASS_FIGHTER,   .allegiance = FACTION_ID_RED, .level = 8, .xPosition = 9, .yPosition = 1, .itemDrop = TRUE, .items = { ITEM_AXE_STEEL, ITEM_VULNERARY }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh04R1Normal[] = {
    { .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER, .classIndex = CLASS_REVENANT, .allegiance = FACTION_ID_RED, .level = 5, .autolevel = TRUE, .xPosition = 17, .yPosition = 6, .items = { ITEM_MONSTER_ROTTENCLW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER, .classIndex = CLASS_REVENANT, .allegiance = FACTION_ID_RED, .level = 5, .autolevel = TRUE, .xPosition = 17, .yPosition = 7, .items = { ITEM_MONSTER_ROTTENCLW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh04R1Hard[] = {
    { .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER, .classIndex = CLASS_REVENANT, .allegiance = FACTION_ID_RED, .level = 6, .autolevel = TRUE, .xPosition = 17, .yPosition = 6, .items = { ITEM_MONSTER_ROTTENCLW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER, .classIndex = CLASS_REVENANT, .allegiance = FACTION_ID_RED, .level = 6, .autolevel = TRUE, .xPosition = 17, .yPosition = 7, .items = { ITEM_MONSTER_ROTTENCLW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_CHASM_MONSTER, .classIndex = CLASS_GARGOYLE, .allegiance = FACTION_ID_RED, .level = 6, .autolevel = TRUE, .xPosition = 17, .yPosition = 5, .items = { ITEM_LANCE_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh04R2Normal[] = {
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP, .classIndex = CLASS_FIGHTER, .allegiance = FACTION_ID_RED, .level = 6, .autolevel = TRUE, .xPosition = 9, .yPosition = 0, .items = { ITEM_AXE_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP, .classIndex = CLASS_ARCHER,  .allegiance = FACTION_ID_RED, .level = 5, .autolevel = TRUE, .xPosition = 10, .yPosition = 0, .items = { ITEM_BOW_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh04R2Hard[] = {
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP, .classIndex = CLASS_FIGHTER,   .allegiance = FACTION_ID_RED, .level = 7, .autolevel = TRUE, .xPosition = 9,  .yPosition = 0, .items = { ITEM_AXE_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP, .classIndex = CLASS_ARCHER,    .allegiance = FACTION_ID_RED, .level = 6, .autolevel = TRUE, .xPosition = 10, .yPosition = 0, .items = { ITEM_BOW_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH04_GUARD_TROOP, .classIndex = CLASS_MERCENARY, .allegiance = FACTION_ID_RED, .level = 7, .autolevel = TRUE, .xPosition = 8,  .yPosition = 0, .items = { ITEM_SWORD_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};

void GradoCh04_EnforcePreRetreat(void)
{
    static const struct {
        u8 charId;
        enum GradoStateSymbol sym;
    } kAxes[4] = {
        { GRADO_CHAR_DUESSEL, GRADO_STATE_RETREAT_DUESSEL },
        { GRADO_CHAR_KNOLL,   GRADO_STATE_RETREAT_KNOLL },
        { GRADO_CHAR_CORMAG,  GRADO_STATE_RETREAT_CORMAG },
        { GRADO_CHAR_NATASHA, GRADO_STATE_RETREAT_NATASHA },
    };
    int i;

    for (i = 0; i < 4; i++)
    {
        u16 retired = 0;
        if (GradoState_ReadSymbol(kAxes[i].sym, CHAPTER_L_4, &retired)
            == GRADO_STATE_VALUE_VALID && retired != 0)
        {
            struct Unit * u = GetUnitFromCharId(kAxes[i].charId);
            if (u != NULL)
                u->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
        }
    }
}

void GradoCh04_InitOpeningState(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh04FallbackParty);

    GradoCh04_EnforcePreRetreat();

    if (GetUnitFromCharId(GRADO_CHAR_CH04_CIV_01) == NULL
        && GetUnitFromCharId(GRADO_CHAR_REIN) == NULL)
        LoadUnits(sGradoCh04NpcUnits);

    if (GetUnitFromCharId(GRADO_CHAR_BOSS_CH04_HAGEN) == NULL)
        Grado_LoadEnemyUnits(Grado_IsEasyMode() ? sGradoCh04EnemiesEasy : sGradoCh04EnemiesNormal);

    gPlaySt.xCursor = 2;
    gPlaySt.yCursor = 4;
    SetCursorMapPosition(2, 4);
    Grado_RefreshMapUnits();
}

void GradoCh04_RecruitRein(void)
{
    struct Unit * rein = GetUnitFromCharId(GRADO_CHAR_REIN);

    if (rein != NULL && UNIT_FACTION(rein) != FACTION_BLUE)
    {
        UnitChangeFaction(rein, FACTION_BLUE);
        Grado_RefreshMapUnits();
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH04_REIN, CHAPTER_L_4, 1);
}

enum {
    GRADO_CH04_VILLAGE_GOLD = 1000,
    GRADO_CH04_HOUSE_GOLD   = 200,
    GRADO_CH04_CHEST_GOLD   = 800,
};

static int GradoCh04_ClaimVillageGoldCore(void)
{
    u16 paid = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH04_VILLAGE, CHAPTER_L_4, &paid)
        == GRADO_STATE_VALUE_VALID && paid != 0)
        return 0;

    GradoState_WriteSymbol(GRADO_FLAG_CH04_VILLAGE, CHAPTER_L_4, 1);
    return GRADO_CH04_VILLAGE_GOLD;
}

static void GradoCh04_ClaimVillageGold(void)
{
    int gold = GradoCh04_ClaimVillageGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh04_VisitVillage(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh04_ClaimVillageGoldCore();
}

static int GradoCh04_ClaimHouseGoldCore(void)
{
    u16 paid = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH04_HOUSE, CHAPTER_L_4, &paid)
        == GRADO_STATE_VALUE_VALID && paid != 0)
        return 0;

    GradoState_WriteSymbol(GRADO_FLAG_CH04_HOUSE, CHAPTER_L_4, 1);
    return GRADO_CH04_HOUSE_GOLD;
}

static void GradoCh04_ClaimHouseGold(void)
{
    int gold = GradoCh04_ClaimHouseGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh04_VisitHouse(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh04_ClaimHouseGoldCore();
}

static int GradoCh04_ClaimChestCore(void)
{
    u16 opened = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH04_CHEST, CHAPTER_L_4, &opened)
        == GRADO_STATE_VALUE_VALID && opened != 0)
        return 0;

    GradoState_WriteSymbol(GRADO_FLAG_CH04_CHEST, CHAPTER_L_4, 1);
    return GRADO_CH04_CHEST_GOLD;
}

static void GradoCh04_OpenChestForEvent(void)
{
    int gold = GradoCh04_ClaimChestCore();

    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh04_OpenChest(void)
{
    int gold = GradoCh04_ClaimChestCore();

    gPlaySt.partyGoldAmount += (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh04_RecordOmenFlag(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH04_OMEN, CHAPTER_L_4, 1);
}

void GradoCh04_RecordReinforceWarn(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH04_WARN, CHAPTER_L_4, 1);
}

void GradoCh04_SwitchBossToAggro(void)
{
    struct Unit * boss = GetUnitFromCharId(GRADO_CHAR_BOSS_CH04_HAGEN);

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

void GradoCh04_CheckBossProximityAggro(void)
{
    int dx, dy;

    if (gActiveUnit == NULL || UNIT_FACTION(gActiveUnit) != FACTION_BLUE)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    if (!CheckFlag(EVFLAG_TMP(15)))
    {
        dx = gActiveUnit->xPos - 9;
        dy = gActiveUnit->yPos - 1;
        if (dx < 0) dx = -dx;
        if (dy < 0) dy = -dy;
        if (dx + dy <= 3)
            GradoCh04_SwitchBossToAggro();
    }

    /* Check adjacency to tainted cellar (11,2) for GRADO_FLAG_CH04_OMEN. */
    if (!CheckFlag(EVFLAG_TMP(16)))
    {
        dx = gActiveUnit->xPos - 11;
        dy = gActiveUnit->yPos - 2;
        if (dx < 0) dx = -dx;
        if (dy < 0) dy = -dy;
        if (dx + dy <= 1)
        {
            GradoCh04_RecordOmenFlag();
            SetFlag(EVFLAG_TMP(16));
            gEventSlots[EVT_SLOT_C] = 1;
            return;
        }
    }
    gEventSlots[EVT_SLOT_C] = 0;
}

/*
 * Idempotently record evacuation of one of the four named CH-04 civilians
 * (CIV-01..04). Rein and non-civilian PIDs are rejected (return 0).
 */
int GradoCh04_EvacuateCivilianByPid(u8 pid)
{
    enum GradoRescueFact factSym;
    u16 existing = 0;

    switch (pid)
    {
        case GRADO_CHAR_CH04_CIV_01: factSym = GRADO_RESCUE_CIV_01; break;
        case GRADO_CHAR_CH04_CIV_02: factSym = GRADO_RESCUE_CIV_02; break;
        case GRADO_CHAR_CH04_CIV_03: factSym = GRADO_RESCUE_CIV_03; break;
        case GRADO_CHAR_CH04_CIV_04: factSym = GRADO_RESCUE_CIV_04; break;
        default: return 0;
    }

    if (GradoState_ReadRescue(factSym, &existing)
        == GRADO_STATE_VALUE_VALID && existing != 0)
        return 0;

    GradoState_RecordRescue(factSym);
    return 1;
}

/*
 * Record an autonomous AI_ACTION_ESCAPE civilian evacuation and queue the
 * EVAC_SAFE tutorial notice via EVFLAG_TMP(29) so post-action AREA handling
 * displays it once even after GradoNative_AiEscapeAction clears
 * gActiveUnit->pCharacterData.
 */
int GradoCh04_RecordAutonomousCivilianEscape(u8 pid)
{
    if (!GradoCh04_EvacuateCivilianByPid(pid))
        return 0;

    SetFlag(EVFLAG_TMP(29));
    return 1;
}

int GradoCh04_CountRemainingBlueUnits(void)
{
    int i;
    int alive = 0;

    for (i = 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u))
            continue;
        if (u->state & (US_DEAD | US_NOT_DEPLOYED | US_BIT16))
            continue;
        alive++;
    }
    return alive;
}

/*
 * Handle a unit reaching an Escape tile E = (0,3)(0,4)(0,5):
 *   - Named civilian CIV-01..04: records evacuation fact & clears unit from map.
 *   - Player unit: if carrying a rescued civilian, records that civilian's evacuation
 *     fact & clears the rescued unit; then marks the player unit as safely escaped
 *     (US_HIDDEN | US_NOT_DEPLOYED | US_BIT16 — NOT US_DEAD!).
 * Returns 1 if an evacuation/escape occurred, 0 otherwise.
 */
int GradoCh04_ProcessEscapeTileUnit(struct Unit * unit)
{
    if (!UNIT_IS_VALID(unit))
        return 0;
    if (unit->xPos != 0 || unit->yPos < 3 || unit->yPos > 5)
        return 0;

    if (UNIT_FACTION(unit) == FACTION_GREEN)
    {
        if (GradoCh04_EvacuateCivilianByPid(unit->pCharacterData->number))
        {
            ClearUnit(unit);
            Grado_RefreshMapUnits();
            return 1;
        }
        return 0;
    }

    if (UNIT_FACTION(unit) == FACTION_BLUE)
    {
        if ((unit->state & US_RESCUING) != 0 && unit->rescue != 0)
        {
            struct Unit * rescued = GetUnit(unit->rescue);
            if (UNIT_IS_VALID(rescued))
            {
                if (UNIT_FACTION(rescued) == FACTION_GREEN)
                {
                    GradoCh04_EvacuateCivilianByPid(rescued->pCharacterData->number);
                    ClearUnit(rescued);
                }
                else if (UNIT_FACTION(rescued) == FACTION_BLUE)
                {
                    rescued->state &= ~US_RESCUED;
                    rescued->state |= (US_HIDDEN | US_NOT_DEPLOYED | US_BIT16);
                    rescued->rescue = 0;
                    if (rescued->pCharacterData != NULL
                        && rescued->pCharacterData->number == GRADO_CHAR_AMELIA)
                        SetFlag(EVFLAG_TMP(28));
                }
            }
            unit->state &= ~US_RESCUING;
            unit->rescue = 0;
        }

        unit->state |= (US_HIDDEN | US_NOT_DEPLOYED | US_BIT16);
        if (unit->pCharacterData != NULL
            && unit->pCharacterData->number == GRADO_CHAR_AMELIA)
            SetFlag(EVFLAG_TMP(28));
        Grado_RefreshMapUnits();
        return 1;
    }

    return 0;
}

int GradoCh04_IsEvacuationComplete(void)
{
    struct Unit * amelia;

    if (gPlaySt.chapterIndex != CHAPTER_L_4
        || GetBattleMapKind() == BATTLEMAP_KIND_SKIRMISH)
        return 0;

    if (CheckFlag(EVFLAG_GAMEOVER) || CheckFlag(EVFLAG_WIN))
        return 0;

    amelia = GetUnitFromCharId(GRADO_CHAR_AMELIA);
    if (amelia == NULL
        || (amelia->state & US_DEAD) != 0
        || (amelia->state & US_BIT16) == 0
        || !CheckFlag(EVFLAG_TMP(28)))
        return 0;

    return (GradoCh04_CountRemainingBlueUnits() == 0) ? 1 : 0;
}

static int GradoCh04_GetWave1FlagForTurn(int turnNumber)
{
    if (Grado_IsEasyMode())
        return (turnNumber == 4) ? EVFLAG_TMP(22) : 0;

    if (turnNumber == 3)
        return EVFLAG_TMP(22);
    if (turnNumber == 5)
        return EVFLAG_TMP(23);
    if (turnNumber == 7)
        return EVFLAG_TMP(24);
    return 0;
}

static int GradoCh04_CanSpawnReinforceWave1(int turnNumber)
{
    int flag = GradoCh04_GetWave1FlagForTurn(turnNumber);

    return (flag != 0 && !CheckFlag(flag)) ? TRUE : FALSE;
}

static void GradoCh04_SlotCCanWarnUpcomingReinforce(void)
{
    u16 warned = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH04_WARN, CHAPTER_L_4, &warned)
            == GRADO_STATE_VALUE_VALID && warned != 0)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    gEventSlots[EVT_SLOT_C] = GradoCh04_CanSpawnReinforceWave1(gPlaySt.chapterTurnNumber + 1) ? 1 : 0;
}

void GradoCh04_SpawnReinforceWave1(int turnNumber)
{
    int flag = GradoCh04_GetWave1FlagForTurn(turnNumber);

    if (!GradoCh04_CanSpawnReinforceWave1(turnNumber))
        return;

    if (Grado_LoadUnitsSafe(Grado_IsHardMode() ? sGradoCh04R1Hard : sGradoCh04R1Normal) > 0)
        SetFlag(flag);
}

void GradoCh04_SpawnReinforceWave2(void)
{
    if (Grado_IsEasyMode() || CheckFlag(EVFLAG_TMP(25)))
        return;

    if (Grado_LoadUnitsSafe(Grado_IsHardMode() ? sGradoCh04R2Hard : sGradoCh04R2Normal) > 0)
        SetFlag(EVFLAG_TMP(25));
}

void GradoCh04_RecordClear(void)
{
    int i;

    /* Restore escaped blue units to deployed roster for CH-05 carryover! */
    for (i = 1; i < FACTION_GREEN; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && (u->state & US_BIT16) != 0 && (u->state & US_DEAD) == 0)
            u->state &= ~(US_HIDDEN | US_NOT_DEPLOYED | US_BIT16);
    }

    SetFlag(EVFLAG_WIN);
    GradoState_WriteSymbol(GRADO_FLAG_CH04_CLEAR, CHAPTER_L_4, 1);
    gGMData.nodes[NODE_ZAHA_WOODS].state = GM_NODE_STATE_VALID;
    gGMData.nodes[NODE_SERAFEW].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
    gGMData.units[0].location = NODE_SERAFEW;
}

static void GradoCh04_SlotCEvacTier(void)
{
    u16 count = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &count)
        != GRADO_STATE_VALUE_VALID)
        count = 0;

    if (count >= 3)
        gEventSlots[EVT_SLOT_C] = 2;
    else if (count >= 1)
        gEventSlots[EVT_SLOT_C] = 1;
    else
        gEventSlots[EVT_SLOT_C] = 0;
}

/*
 * Slot C contract for EventScr_GradoCh04_EscapeTile:
 *   0 = no escape OR unladen/non-civilian blue escape while allies remain (no notice)
 *   1 = civilian evacuation count increased while allies remain (show EVAC_SAFE notice)
 *   2 = final player unit exited (trigger EventScr_GradoCh04_Ending)
 */
static void GradoCh04_HandleEscapeTileActive(void)
{
    u16 evacBefore = 0;
    u16 evacAfter = 0;
    int escaped;
    int pendingNotice = CheckFlag(EVFLAG_TMP(29)) ? 1 : 0;

    if (pendingNotice)
        ClearFlag(EVFLAG_TMP(29));

    if (GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &evacBefore)
        != GRADO_STATE_VALUE_VALID)
        evacBefore = 0;

    escaped = GradoCh04_ProcessEscapeTileUnit(gActiveUnit);

    if (GradoState_ReadSymbol(GRADO_FLAG_CH04_EVAC_COUNT, CHAPTER_L_4, &evacAfter)
        != GRADO_STATE_VALUE_VALID)
        evacAfter = evacBefore;

    if (escaped && GradoCh04_CountRemainingBlueUnits() == 0)
        gEventSlots[EVT_SLOT_C] = 2; /* All player units escaped -> trigger ending! */
    else if (evacAfter > evacBefore || pendingNotice)
        gEventSlots[EVT_SLOT_C] = 1; /* Civilian evacuated -> show notice! */
    else
        gEventSlots[EVT_SLOT_C] = 0; /* Unladen blue escape (allies remain) or no escape */
}

static void GradoCh04_SpawnT3(void) { GradoCh04_SpawnReinforceWave1(3); }
static void GradoCh04_SpawnT4(void) { GradoCh04_SpawnReinforceWave1(4); GradoCh04_SpawnReinforceWave2(); }
static void GradoCh04_SpawnT5(void) { GradoCh04_SpawnReinforceWave1(5); }
static void GradoCh04_SpawnT7(void) { GradoCh04_SpawnReinforceWave1(7); }

static CONST_DATA EventScr EventScr_GradoCh04_Opening[] = {
    MUSC(SONG_SORROW)
    ASMC(GradoCh04_InitOpeningState)
    REMOVEPORTRAITS
    BACG(BG_BURNING_CASTLE)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_OPEN_01_NARRATION)
    TEXTEND
    REMA
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_OPEN_01_TALK)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh04_InitOpeningState)
    FADU(16)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh04_TalkRein[] = {
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_TALK_REIN)
    TEXTEND
    REMA
    ASMC(GradoCh04_RecruitRein)
    MURE(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_UI_NOTICE_SCN_CH04_TALK_REIN)
    TEXTEND
    REMA
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh04_VisitVillage[] = {
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_NORMAL_VILLAGE)
    FADU(16)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_VISIT_VILLAGE)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh04_ClaimVillageGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh04_VisitHouse[] = {
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_HOUSE)
    FADU(16)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_VISIT_HOUSE)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh04_ClaimHouseGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh04_OpenChest[] = {
    ASMC(GradoCh04_OpenChestForEvent)
    BEQ(0x0, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_CHEST)
    TEXTEND
    REMA
    SVAL(EVT_SLOT_3, GRADO_CH04_CHEST_GOLD)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
    SVAL(EVT_SLOT_3, ITEM_LOCKPICK)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x0)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh04_Turn2Warn[] = {
    ASMC(GradoCh04_SlotCCanWarnUpcomingReinforce)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh04_RecordReinforceWarn)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_REINFORCE_WARN)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh04_Turn3BossAndR1[] = {
    ASMC(GradoCh04_SpawnT3)
    ASMC(GradoCh04_SwitchBossToAggro)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_2, GRADO_CHAR_BOSS_CH04_HAGEN)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_BOSS_CH04_HAGEN)
    CUMO_CHAR(GRADO_CHAR_BOSS_CH04_HAGEN)
    STAL(45)
    CURE
LABEL(0x30)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_BOSS_AGGRO)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh04_Turn4R2[] = { ASMC(GradoCh04_SpawnT4) EVBIT_T(7) ENDA };
static CONST_DATA EventScr EventScr_GradoCh04_Turn5R1[] = { ASMC(GradoCh04_SpawnT5) EVBIT_T(7) ENDA };
static CONST_DATA EventScr EventScr_GradoCh04_Turn7R1[] = { ASMC(GradoCh04_SpawnT7) EVBIT_T(7) ENDA };

static CONST_DATA EventScr EventScr_GradoCh04_Ending[] = {
    MUSC(SONG_INTO_THE_SHADOW_OF_VICTORY)
    ASMC(GradoCh04_RecordClear)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_PLAIN_1_SUNSET)
    FADU(16)
    ASMC(GradoCh04_SlotCEvacTier)
    SVAL(EVT_SLOT_1, 2)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_END_01_HIGH)
    TEXTEND
    REMA
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_END_01_REWARD_HIGH)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    SVAL(EVT_SLOT_3, ITEM_ELIXIR)
    GIVEITEMTO(GRADO_CHAR_AMELIA)
    GOTO(0x3)
LABEL(0x1)
    SVAL(EVT_SLOT_1, 1)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_END_01_MID)
    TEXTEND
    REMA
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_END_01_REWARD_MID)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    SVAL(EVT_SLOT_3, ITEM_VULNERARY)
    GIVEITEMTO(GRADO_CHAR_AMELIA)
    GOTO(0x3)
LABEL(0x2)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_END_01_ZERO)
    TEXTEND
    REMA
LABEL(0x3)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_PLAIN_2_NIGHT)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_END_01_CLOSE)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    MNC2(GRADO_CHAPTER_CH05)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh04_EscapeTile[] = {
    ASMC(GradoCh04_HandleEscapeTileActive)
    BEQ(0x0, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_1, 2)
    BEQ(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_EVAC_SAFE)
    TEXTEND
    REMA
    GOTO(0x0)
LABEL(0x2)
    CALL(EventScr_GradoCh04_Ending)
LABEL(0x0)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh04_PostAction[] = {
    ASMC(GradoCh04_CheckBossProximityAggro)
    BEQ(0x0, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH04_OMEN_CELLAR)
    TEXTEND
    REMA
LABEL(0x0)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventListScr sGradoCh04TurnEvents[] = {
    TURN(0, EventScr_GradoCh04_Turn2Warn, 2, 3, FACTION_BLUE)
    TURN(0, EventScr_GradoCh04_Turn3BossAndR1, 3, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh04_Turn4R2, 4, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh04_Turn5R1, 5, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh04_Turn7R1, 7, 0, FACTION_RED)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh04CharacterEvents[] = {
    CHAR(EVFLAG_TMP(20), EventScr_GradoCh04_TalkRein, 0, GRADO_CHAR_REIN)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh04LocationEvents[] = {
    Village(EVFLAG_TMP(21), EventScr_GradoCh04_VisitVillage, 9, 5)
    House(EVFLAG_TMP(26), EventScr_GradoCh04_VisitHouse, 5, 10)
    LOCA(EVFLAG_TMP(27), EventScr_GradoCh04_OpenChest, 14, 3, TILE_COMMAND_CHEST)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh04MiscEvents[] = {
    AREA(0, EventScr_GradoCh04_EscapeTile, 0, 3, 0, 5)
    AFEV(0, EventScr_GradoCh04_PostAction, 0)
    CauseGameOverIfLordDies
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh04EmptyEvents[] = {
    END_MAIN
};

static CONST_DATA u8 sGradoCh04Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh04Events = {
    .turnBasedEvents = sGradoCh04TurnEvents,
    .characterBasedEvents = sGradoCh04CharacterEvents,
    .locationBasedEvents = sGradoCh04LocationEvents,
    .miscBasedEvents = sGradoCh04MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh04EmptyEvents,
    .specialEventsWhenDestSelected = sGradoCh04EmptyEvents,
    .specialEventsAfterUnitMoved = sGradoCh04EmptyEvents,
    .tutorialEvents = NULL,
    .traps = sGradoCh04Traps,
    .extraTrapsInHard = sGradoCh04Traps,
    .playerUnitsInNormal = sGradoCh04PlayerDeploySlots,
    .playerUnitsInHard = sGradoCh04PlayerDeploySlots,
    .playerUnitsChoice1InEncounter = NULL,
    .playerUnitsChoice2InEncounter = NULL,
    .playerUnitsChoice3InEncounter = NULL,
    .enemyUnitsChoice1InEncounter = NULL,
    .enemyUnitsChoice2InEncounter = NULL,
    .enemyUnitsChoice3InEncounter = NULL,
    .beginningSceneEvents = EventScr_GradoCh04_Opening,
    .endingSceneEvents = EventScr_GradoCh04_Ending,
};
