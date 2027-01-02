#include "global.h"

#include "bm.h"
#include "bmitem.h"
#include "bmmenu.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "event.h"
#include "eventinfo.h"
#include "eventscript.h"
#include "uimenu.h"
#include "worldmap.h"
#include "constants/backgrounds.h"
#include "constants/chapters.h"
#include "constants/characters.h"
#include "constants/classes.h"
#include "constants/event-flags.h"
#include "constants/items.h"
#include "constants/msg.h"
#include "constants/songs.h"
#include "EAstdlib.h"

#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"

static EWRAM_DATA u16 sGradoCh13PendingWyvern = GRADO_WYVERN_UNSET;

static const struct UnitDefinition sGradoCh13DeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 3, .yPosition = 14 },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 4, .yPosition = 14 },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 13, .xPosition = 5, .yPosition = 14 },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 9, .yPosition = 14 },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 13, .xPosition = 3, .yPosition = 15 },
    { .charIndex = GRADO_CHAR_FALK,    .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 4, .yPosition = 15 },
    { .charIndex = GRADO_CHAR_ELNA,    .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 5, .yPosition = 15 },
    { .charIndex = GRADO_CHAR_SALEH,   .classIndex = CLASS_SAGE,         .allegiance = FACTION_ID_BLUE, .level = 4,  .xPosition = 9, .yPosition = 15 },
    { .charIndex = GRADO_CHAR_GERIK,   .classIndex = CLASS_MERCENARY,    .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 4, .yPosition = 13 },
    { .charIndex = GRADO_CHAR_ARTUR,   .classIndex = CLASS_MONK,         .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 2, .yPosition = 14 },
    { 0 },
};

static const struct UnitDefinition sGradoCh13FallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 3, .yPosition = 14, .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_CORMAG, .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 4, .yPosition = 14, .items = { ITEM_LANCE_KILLER, ITEM_VULNERARY } },
    { 0 },
};

static const struct UnitDefinition sGradoCh13TanaJoin[] = {
    { .charIndex = GRADO_CHAR_TANA, .classIndex = CLASS_FALCON_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 3, .xPosition = 2, .yPosition = 13, .items = { ITEM_LANCE_SILVER, ITEM_LANCE_JAVELIN, ITEM_ELIXIR } },
    { 0 },
};

static const struct UnitDefinition sGradoCh13Refugees[] = {
    { .charIndex = GRADO_CHAR_CH13_REFUGEE, .classIndex = CLASS_CIVILIAN_M1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 11,  .yPosition = 9, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH13_REFUGEE, .classIndex = CLASS_CIVILIAN_F1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 12,  .yPosition = 9, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH13_REFUGEE, .classIndex = CLASS_CIVILIAN_M2, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 13, .yPosition = 9, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh13Enemies[] = {
    { .charIndex = GRADO_CHAR_CH13_WYVERN_OLD, .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 11, .yPosition = 3,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH13_WYVERN_OLD, .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 13, .yPosition = 3,  .items = { ITEM_LANCE_JAVELIN }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH13_MONSTER,    .classIndex = CLASS_GARGOYLE,     .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 22, .yPosition = 2,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_BALDRIC,         .classIndex = CLASS_WYVERN_LORD,  .allegiance = FACTION_ID_RED, .level = 13, .xPosition = 20, .yPosition = 2, .itemDrop = TRUE, .items = { ITEM_LANCE_SPEAR, ITEM_ORIONSBOLT }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN, .classIndex = CLASS_SOLDIER,      .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 5,  .yPosition = 5,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN, .classIndex = CLASS_FIGHTER,      .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 4,  .yPosition = 7,  .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN, .classIndex = CLASS_ARCHER,       .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 6,  .yPosition = 3,  .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN, .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 3,  .yPosition = 3,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH13_MONSTER,    .classIndex = CLASS_BONEWALKER,   .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 19, .yPosition = 6,  .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH13_MONSTER,    .classIndex = CLASS_MOGALL,       .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 21, .yPosition = 7,  .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH13_MONSTER,    .classIndex = CLASS_TARVOS,       .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 21, .yPosition = 10, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN, .classIndex = CLASS_MAGE,         .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 18, .yPosition = 4,  .items = { ITEM_ANIMA_ELFIRE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH13_MONSTER,    .classIndex = CLASS_GARGOYLE,     .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 21, .yPosition = 4,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh13HardExtra[] = {
    { .charIndex = GRADO_CHAR_CH07_HARDLINE_WYVERN, .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 8,  .yPosition = 2, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH13_MONSTER,    .classIndex = CLASS_GARGOYLE,     .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 22, .yPosition = 3, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh13RuinSurge[] = {
    { .charIndex = GRADO_CHAR_CH13_MONSTER, .classIndex = CLASS_GARGOYLE, .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 18, .yPosition = 3, .items = { ITEM_LANCE_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH13_MONSTER, .classIndex = CLASS_MOGALL,   .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 19, .yPosition = 3, .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};

static void GradoCh13_InitOpeningBase(void)
{
    u16 ration = GRADO_RATION_UNSET;
    int i;

    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh13FallbackPlayer);
    if (GetUnitFromCharId(GRADO_CHAR_CH13_REFUGEE) == NULL)
    {
        Grado_LoadUnitsSafe(sGradoCh13Refugees);
        /* Prior STATE-RATION callback: FRONTIER/EVEN grants mountain refugees stronger vitality. */
        GradoState_ReadSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH13, &ration);
        for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH13_REFUGEE)
            {
                s8 hp = (ration == GRADO_RATION_FRONTIER) ? 24 : (ration == GRADO_RATION_EVEN ? 20 : 16);
                u->maxHP = hp;
                u->curHP = hp;
            }
        }
    }
    if (GetUnitFromCharId(GRADO_CHAR_BALDRIC) == NULL)
    {
        GradoM4_LoadEnemyUnits(sGradoCh13Enemies, GRADO_CHAPTER_CH13);
        if (Grado_IsHardMode())
            GradoM4_LoadEnemyUnits(sGradoCh13HardExtra, GRADO_CHAPTER_CH13);
    }
    /* Raise Baldric's CH-13 Wyvern Lord lance rank to B for his Spear without altering CH-03/CH-07. */
    {
        struct Unit * baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);
        if (UNIT_IS_VALID(baldric) && !(baldric->state & US_DEAD)
            && baldric->ranks[ITYPE_LANCE] < WPN_EXP_B)
            baldric->ranks[ITYPE_LANCE] = WPN_EXP_B;
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH13_BALDRIC_ACTIVE, GRADO_CHAPTER_CH13, 1);

    gPlaySt.xCursor = 3;
    gPlaySt.yCursor = 14;
    SetCursorMapPosition(3, 14);
    Grado_RefreshMapUnits();
}

static void GradoCh13_FinalizeTanaJoin(void)
{
    u16 tanaJoined = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH13_TANA_RETURN, GRADO_CHAPTER_CH13, &tanaJoined) != GRADO_STATE_VALUE_VALID || tanaJoined == 0)
    {
        struct Unit * tana;
        if (GetUnitFromCharId(GRADO_CHAR_TANA) == NULL)
            Grado_LoadUnitsSafe(sGradoCh13TanaJoin);
        tana = GetUnitFromCharId(GRADO_CHAR_TANA);
        if (UNIT_IS_VALID(tana) && !(tana->state & US_DEAD)
            && tana->ranks[ITYPE_LANCE] < WPN_EXP_A)
            tana->ranks[ITYPE_LANCE] = WPN_EXP_A;
        GradoState_WriteSymbol(GRADO_FLAG_CH13_TANA_RETURN, GRADO_CHAPTER_CH13, 1);
    }
}

void GradoCh13_InitOpeningState(void)
{
    GradoCh13_InitOpeningBase();
    GradoCh13_FinalizeTanaJoin();
}

/* Cormag persuades wavering old-guard wyverns (whole-squad faction flip to GREEN). */
void GradoCh13_PersuadeOldGuard(void)
{
    int i, flipped = 0;

    gEventSlots[EVT_SLOT_C] = 0;
    if (gActiveUnit == NULL || gActiveUnit->pCharacterData == NULL || gActiveUnit->pCharacterData->number != GRADO_CHAR_CORMAG)
    {
        ClearFlag(EVFLAG_TMP(20));
        return;
    }
    for (i = FACTION_RED + 1; i < FACTION_PURPLE; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD) && u->pCharacterData->number == GRADO_CHAR_CH13_WYVERN_OLD)
        {
            UnitChangeFaction(u, FACTION_GREEN);
            flipped++;
        }
    }
    if (flipped > 0)
        Grado_RefreshMapUnits();
    if (flipped > 2)
        flipped = 2;
    GradoState_WriteSymbol(GRADO_FLAG_CH13_GUARD, GRADO_CHAPTER_CH13, (u16)flipped);
    gEventSlots[EVT_SLOT_C] = (u32)flipped;
}

void GradoCh13_CheckSealRuin(void)
{
    u16 sealed = 0;
    gEventSlots[EVT_SLOT_C] = 0;
    if (GradoState_ReadSymbol(GRADO_FLAG_CH13_RUIN_SEALED, GRADO_CHAPTER_CH13, &sealed) == GRADO_STATE_VALUE_VALID && sealed != 0)
        return;
    if (gActiveUnit == NULL || UNIT_FACTION(gActiveUnit) != FACTION_BLUE)
        return;
    GradoState_WriteSymbol(GRADO_FLAG_CH13_RUIN_SEALED, GRADO_CHAPTER_CH13, 1);
    gEventSlots[EVT_SLOT_C] = 1;
}

void GradoCh13_ResetRuinFlagIfUnsealed(void)
{
    u16 sealed = 0;
    if (GradoState_ReadSymbol(GRADO_FLAG_CH13_RUIN_SEALED, GRADO_CHAPTER_CH13, &sealed) != GRADO_STATE_VALUE_VALID || sealed == 0)
        ClearFlag(EVFLAG_TMP(22));
}

void GradoCh13_SpawnFiniteSurge(int turnNumber)
{
    u16 sealed = 0;
    int flag = (turnNumber == 4) ? EVFLAG_TMP(24) : (turnNumber == 7 ? EVFLAG_TMP(25) : 0);

    if (flag == 0 || CheckFlag(flag))
        return;
    if (GradoState_ReadSymbol(GRADO_FLAG_CH13_RUIN_SEALED, GRADO_CHAPTER_CH13, &sealed) == GRADO_STATE_VALUE_VALID && sealed != 0)
        return;
    if (GradoM4_LoadEnemyUnits(sGradoCh13RuinSurge, GRADO_CHAPTER_CH13) <= 0)
        return;
    SetFlag(flag);
    GradoState_WriteSymbol(GRADO_FLAG_CH13_WARN, GRADO_CHAPTER_CH13, 1);
}

static int GradoCh13_ClaimVillageGoldCore(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH13_VILLAGE, GRADO_CHAPTER_CH13, &done) == GRADO_STATE_VALUE_VALID && done != 0)
        return 0;
    GradoState_WriteSymbol(GRADO_FLAG_CH13_VILLAGE, GRADO_CHAPTER_CH13, 1);
    return 1000;
}

static void GradoCh13_ClaimVillageGold(void)
{
    int gold = GradoCh13_ClaimVillageGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh13_VisitVillage(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh13_ClaimVillageGoldCore();
}

void GradoCh13_RecordOmen(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH13_OMEN, GRADO_CHAPTER_CH13, 1);
}

int GradoCh13_CountAliveRefugees(void)
{
    int i, count = 0;
    for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD) && u->pCharacterData->number == GRADO_CHAR_CH13_REFUGEE)
            count++;
    }
    return count > 3 ? 3 : count;
}

/* CHOICE-WYVERN: Cormag leads; if Cormag retired at-event, unset choice defaults to DISBAND_MIN;
 * once committed, later retirement NEVER rewrites the valid outcome. */
void GradoCh13_ApplyWyvernChoice(u16 choice)
{
    u16 existing = GRADO_WYVERN_UNSET;
    u16 cormagRet = 0;

    if (GradoState_ReadSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, &existing) == GRADO_STATE_VALUE_VALID
        && existing != GRADO_WYVERN_UNSET)
    {
        gEventSlots[EVT_SLOT_C] = existing;
        return;
    }

    GradoState_ReadSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH13, &cormagRet);
    if (cormagRet != 0)
        choice = GRADO_WYVERN_DISBAND;
    else if (choice < GRADO_WYVERN_SHIELD || choice > GRADO_WYVERN_DISBAND)
        choice = GRADO_WYVERN_DISBAND;

    GradoState_WriteSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, choice);
    gEventSlots[EVT_SLOT_C] = choice;
}

void GradoCh13_SelectPendingWyvern(u16 choice)
{
    sGradoCh13PendingWyvern = (choice >= GRADO_WYVERN_SHIELD && choice <= GRADO_WYVERN_DISBAND) ? choice : GRADO_WYVERN_UNSET;
    gEventSlots[EVT_SLOT_C] = sGradoCh13PendingWyvern;
}

int GradoCh13_ConfirmPendingWyvern(int confirmed)
{
    if (confirmed && sGradoCh13PendingWyvern >= GRADO_WYVERN_SHIELD && sGradoCh13PendingWyvern <= GRADO_WYVERN_DISBAND)
    {
        u16 c = sGradoCh13PendingWyvern;
        sGradoCh13PendingWyvern = GRADO_WYVERN_UNSET;
        GradoCh13_ApplyWyvernChoice(c);
        gEventSlots[EVT_SLOT_C] = 1;
        return TRUE;
    }
    sGradoCh13PendingWyvern = GRADO_WYVERN_UNSET;
    gEventSlots[EVT_SLOT_C] = 0;
    return FALSE;
}

static void GradoCh13_FallbackWyvernChoice(void)
{
    u16 existing = GRADO_WYVERN_UNSET;

    if (GradoState_ReadSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, &existing) != GRADO_STATE_VALUE_VALID
        || existing == GRADO_WYVERN_UNSET)
        GradoCh13_ApplyWyvernChoice(GRADO_WYVERN_DISBAND);
}

static int GradoCh13_RecordClearCore(int payGoldNow)
{
    u16 cleared = 0, existing = GRADO_WYVERN_UNSET;
    int gold = 0;
    struct Unit * baldric = GetUnitFromCharId(GRADO_CHAR_BALDRIC);

    if (baldric == NULL || (baldric->state & US_DEAD))
        GradoState_WriteSymbol(GRADO_FLAG_CH13_BALDRIC_DEAD, GRADO_CHAPTER_CH13, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH13_REFUGEE, GRADO_CHAPTER_CH13, (u16)GradoCh13_CountAliveRefugees());

    if (GradoState_ReadSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, &existing) != GRADO_STATE_VALUE_VALID
        || existing == GRADO_WYVERN_UNSET)
        GradoCh13_ApplyWyvernChoice(GRADO_WYVERN_DISBAND);

    if (GradoState_ReadSymbol(GRADO_FLAG_CH13_CLEAR, GRADO_CHAPTER_CH13, &cleared) != GRADO_STATE_VALUE_VALID || cleared == 0)
    {
        gold = 1000;
        if (payGoldNow)
            gPlaySt.partyGoldAmount += (u32)gold;
        GradoState_WriteSymbol(GRADO_FLAG_CH13_CLEAR, GRADO_CHAPTER_CH13, 1);
    }
    return gold;
}

static void GradoCh13_RecordClearForEvent(void)
{
    int gold = GradoCh13_RecordClearCore(FALSE);

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh13_RecordClear(void)
{
    (void)GradoCh13_RecordClearCore(TRUE);
}

static u8 GradoCh13_SelShield(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh13_SelectPendingWyvern(GRADO_WYVERN_SHIELD);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh13_SelArmy(struct MenuProc * m, struct MenuItemProc * it)    { (void)m; (void)it; GradoCh13_SelectPendingWyvern(GRADO_WYVERN_ARMY);    return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh13_SelDisband(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh13_SelectPendingWyvern(GRADO_WYVERN_DISBAND); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh13_BlockB(struct MenuProc * m, struct MenuItemProc * it)     { (void)m; (void)it; return MENU_ACT_SND6B; }
static u8 GradoCh13_ConfYes(struct MenuProc * m, struct MenuItemProc * it)    { (void)m; (void)it; GradoCh13_ConfirmPendingWyvern(TRUE);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh13_ConfNo(struct MenuProc * m, struct MenuItemProc * it)     { (void)m; (void)it; GradoCh13_ConfirmPendingWyvern(FALSE); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6B | MENU_ACT_END; }

static CONST_DATA struct MenuItemDef sGradoCh13WyvernItems[] = {
    { "", GRADO_MSG_CHOICE_CH13_WYVERN_SHIELD_LABEL,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh13_SelShield,  NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH13_WYVERN_ARMY_LABEL,    0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh13_SelArmy,    NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH13_WYVERN_DISBAND_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh13_SelDisband, NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh13WyvernMenuDef = { .rect = { 6, 4, 18, 0 }, .style = 1, .menuItems = sGradoCh13WyvernItems, .onBPress = GradoCh13_BlockB };

static CONST_DATA struct MenuItemDef sGradoCh13ConfirmItems[] = {
    { "", GRADO_MSG_CHOICE_CONFIRM_YES, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh13_ConfYes, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CONFIRM_NO,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh13_ConfNo,  NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh13ConfirmMenuDef = { .rect = { 10, 6, 10, 0 }, .style = 1, .menuItems = sGradoCh13ConfirmItems, .onBPress = GradoCh13_ConfNo };

static void GradoCh13_EnsureVisible(void) { SetDispEnable(1, 1, 1, 1, 1); SetBlendConfig(0, 0, 0, 0); }
static void GradoCh13_StartWyvernMenu(ProcPtr p) { sGradoCh13PendingWyvern = GRADO_WYVERN_UNSET; StartMenu(&sGradoCh13WyvernMenuDef, p); }
static void GradoCh13_StartConfirmMenu(ProcPtr p) { StartMenu(&sGradoCh13ConfirmMenuDef, p); }
static void GradoCh13_CheckCormagRetired(void)
{
    u16 ret = 0;
    GradoState_ReadSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH13, &ret);
    gEventSlots[EVT_SLOT_C] = ret;
}
static void GradoCh13_ReadPending(void) { gEventSlots[EVT_SLOT_C] = sGradoCh13PendingWyvern; }
static void GradoCh13_ReadCommitted(void) { u16 v = GRADO_WYVERN_DISBAND; GradoState_ReadSymbol(GRADO_STATE_WYVERN, GRADO_CHAPTER_CH13, &v); gEventSlots[EVT_SLOT_C] = v; }
static void GradoCh13_SurgeT4(void) { GradoCh13_SpawnFiniteSurge(4); }
static void GradoCh13_SurgeT7(void) { GradoCh13_SpawnFiniteSurge(7); }

static CONST_DATA EventScr EventScr_GradoCh13_Opening[] = {
    MUSC(SONG_INDIGNATION)
    ASMC(GradoCh13_InitOpeningBase)
    REMOVEPORTRAITS
    BACG(BG_PLAIN_2_FOG)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH13_OPEN_01_NARRATION) TEXTEND REMA
    FADI(16)
    CLEAN
    FADU(16)
    MUSC(SONG_COMRADES)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH13_TANA_JOIN) TEXTEND REMA
    LOAD1(0x0, sGradoCh13TanaJoin)
    ENUN
    ASMC(GradoCh13_FinalizeTanaJoin)
    SVAL(EVT_SLOT_2, GRADO_CHAR_TANA)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_TANA)
    CUMO_CHAR(GRADO_CHAR_TANA)
    STAL(45)
    CURE
LABEL(0x30)
    ASMC(GradoCh13_CheckCormagRetired)
    BNE(0x31, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH13_OPEN_01_TALK) TEXTEND REMA
LABEL(0x31)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH13_JOIN_TANA) TEXTEND REMA
    MUSC(SONG_INDIGNATION)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_UI_NOTICE_CH13_JOIN_TANA) TEXTEND REMA
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh13_InitOpeningState)
    FADU(16)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh13_TalkOldGuard[] = {
    ASMC(GradoCh13_PersuadeOldGuard)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH13_TALK_OLDGUARD) TEXTEND REMA
LABEL(0x1)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh13_SealRuin[] = {
    ASMC(GradoCh13_CheckSealRuin)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH13_SEAL_RUIN) TEXTEND REMA
LABEL(0x1)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh13_ResetRuin[] = { ASMC(GradoCh13_ResetRuinFlagIfUnsealed) EVBIT_T(7) ENDA };
static CONST_DATA EventScr EventScr_GradoCh13_Village[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH13_VILLAGE) TEXTEND REMA
    ASMC(GradoCh13_ClaimVillageGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7) ENDA
};
static CONST_DATA EventScr EventScr_GradoCh13_Turn3Omen[] = { ASMC(GradoCh13_RecordOmen) SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH13_OMEN) TEXTEND REMA EVBIT_T(7) ENDA };
static CONST_DATA EventScr EventScr_GradoCh13_Turn4Surge[] = { ASMC(GradoCh13_SurgeT4) EVBIT_T(7) ENDA };
static CONST_DATA EventScr EventScr_GradoCh13_Turn7Surge[] = { ASMC(GradoCh13_SurgeT7) EVBIT_T(7) ENDA };

static CONST_DATA EventScr EventScr_GradoCh13_Ending[] = {
    MUSC(SONG_VICTORY)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_FORT_SUNSET)
    FADU(16)
    ASMC(GradoCh13_CheckCormagRetired)
    BNE(0x20, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH13_CHOICE_WYVERN_PROMPT) TEXTEND REMA
    EVBIT_MODIFY(0x1)
    EVBIT_F(2)
    ASMC(GradoCh13_EnsureVisible)
    FADU(16)
LABEL(0x10)
    ASMC(GradoCh13_StartWyvernMenu)
    ASMC(GradoCh13_ReadPending)
    SVAL(EVT_SLOT_1, GRADO_WYVERN_SHIELD)
    BNE(0x11, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH13_CHOICE_WYVERN_SHIELD_CONFIRM) TEXTEND REMA
    GOTO(0x13)
LABEL(0x11)
    SVAL(EVT_SLOT_1, GRADO_WYVERN_ARMY)
    BNE(0x12, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH13_CHOICE_WYVERN_ARMY_CONFIRM) TEXTEND REMA
    GOTO(0x13)
LABEL(0x12)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH13_CHOICE_WYVERN_DISBAND_CONFIRM) TEXTEND REMA
LABEL(0x13)
    ASMC(GradoCh13_StartConfirmMenu)
    BEQ(0x10, EVT_SLOT_C, EVT_SLOT_0)
    EVBIT_MODIFY(0x0)
    GOTO(0x21)
LABEL(0x20)
    ASMC(GradoCh13_FallbackWyvernChoice)
LABEL(0x21)
    ASMC(GradoCh13_ReadCommitted)
    SVAL(EVT_SLOT_1, GRADO_WYVERN_SHIELD)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH13_CHOICE_WYVERN_SHIELD) TEXTEND REMA
    GOTO(0x3)
LABEL(0x1)
    SVAL(EVT_SLOT_1, GRADO_WYVERN_ARMY)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH13_CHOICE_WYVERN_ARMY) TEXTEND REMA
    GOTO(0x3)
LABEL(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH13_CHOICE_WYVERN_DISBAND) TEXTEND REMA
LABEL(0x3)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH13_END_01) TEXTEND REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh13_RecordClearForEvent)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x30)
    MNC2(GRADO_CHAPTER_CH14)
    ENDA
};

static CONST_DATA EventListScr sGradoCh13TurnEvents[] = {
    TURN(0, EventScr_GradoCh13_ResetRuin, 1, 255, FACTION_BLUE)
    TURN(0, EventScr_GradoCh13_Turn3Omen, 3, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh13_Turn4Surge, 4, 0, FACTION_RED)
    TURN(0, EventScr_GradoCh13_Turn7Surge, 7, 0, FACTION_RED)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh13CharEvents[] = {
    CHAR(EVFLAG_TMP(20), EventScr_GradoCh13_TalkOldGuard, GRADO_CHAR_CORMAG, GRADO_CHAR_CH13_WYVERN_OLD)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh13LocationEvents[] = {
    Village(EVFLAG_TMP(21), EventScr_GradoCh13_Village, 2, 2)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh13MiscEvents[] = {
    AREA(EVFLAG_TMP(22), EventScr_GradoCh13_SealRuin, 18, 3, 18, 3)
    DefeatAll(EventScr_GradoCh13_Ending)
    CauseGameOverIfLordDies
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh13Empty[] = { END_MAIN };
static CONST_DATA u8 sGradoCh13Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh13Events = {
    .turnBasedEvents = sGradoCh13TurnEvents,
    .characterBasedEvents = sGradoCh13CharEvents,
    .locationBasedEvents = sGradoCh13LocationEvents,
    .miscBasedEvents = sGradoCh13MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh13Empty,
    .specialEventsWhenDestSelected = sGradoCh13Empty,
    .specialEventsAfterUnitMoved = sGradoCh13Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh13Traps,
    .extraTrapsInHard = sGradoCh13Traps,
    .playerUnitsInNormal = sGradoCh13DeploySlots,
    .playerUnitsInHard = sGradoCh13DeploySlots,
    .beginningSceneEvents = EventScr_GradoCh13_Opening,
    .endingSceneEvents = EventScr_GradoCh13_Ending,
};
