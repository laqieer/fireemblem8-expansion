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
#include "../include/grado_visuals.h"

static EWRAM_DATA u16 sGradoCh11PendingRation = GRADO_RATION_UNSET;

static const struct UnitDefinition sGradoCh11DeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 2, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 2, .yPosition = 9 },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 1, .yPosition = 7 },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 1, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 1, .yPosition = 9 },
    { .charIndex = GRADO_CHAR_ELNA,    .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 10,  .xPosition = 1, .yPosition = 10 },
    { .charIndex = GRADO_CHAR_ARTUR,   .classIndex = CLASS_MONK,         .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 2, .yPosition = 7 },
    { .charIndex = GRADO_CHAR_FALK,    .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 2, .yPosition = 10 },
    { .charIndex = GRADO_CHAR_GERIK,   .classIndex = CLASS_MERCENARY,    .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 1, .yPosition = 6 },
    { .charIndex = GRADO_CHAR_VERA,    .classIndex = CLASS_MAGE_F,       .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 3, .yPosition = 8 },
    { 0 },
};

static const struct UnitDefinition sGradoCh11FallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 12, .xPosition = 2, .yPosition = 8, .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,  .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 2, .yPosition = 9, .items = { ITEM_STAFF_MEND, ITEM_STAFF_PHYSIC } },
    { 0 },
};

static const struct UnitDefinition sGradoCh11GrainWagons[] = {
    { .charIndex = GRADO_CHAR_CH11_GRAIN_WAGON, .classIndex = CLASS_TRANSPORTER_WAGON, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 4, .yPosition = 8, .ai = { AI_A_06, GRADO_AI_B_ESCORT_DEST, GRADO_AI_C_NO_RECOVERY, 0 } },
    { .charIndex = GRADO_CHAR_CH11_GRAIN_WAGON, .classIndex = CLASS_TRANSPORTER_WAGON, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 4, .yPosition = 9, .ai = { AI_A_06, GRADO_AI_B_ESCORT_DEST, GRADO_AI_C_NO_RECOVERY, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh11Enemies[] = {
    { .charIndex = GRADO_CHAR_CH11_RAIDER,  .classIndex = CLASS_BRIGAND,    .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 11, .yPosition = 3,  .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH01_MONSTER, .classIndex = CLASS_REVENANT,   .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 15, .yPosition = 13, .items = { ITEM_MONSTER_ROTTENCLW }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_KRAHL,        .classIndex = CLASS_WARRIOR,    .allegiance = FACTION_ID_RED, .level = 10, .xPosition = 14, .yPosition = 8, .itemDrop = TRUE, .items = { ITEM_AXE_STEEL, ITEM_BOW_LONGBOW, ITEM_KNIGHTCREST }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH11_RAIDER,  .classIndex = CLASS_FIGHTER,    .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 15, .yPosition = 5,  .items = { ITEM_AXE_IRON }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH11_RAIDER,  .classIndex = CLASS_ARCHER,     .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 16, .yPosition = 7,  .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH11_RAIDER,  .classIndex = CLASS_MERCENARY,  .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 16, .yPosition = 10, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH01_MONSTER, .classIndex = CLASS_BONEWALKER, .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 18, .yPosition = 4,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH01_MONSTER, .classIndex = CLASS_TARVOS,     .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 19, .yPosition = 12, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH11_RAIDER,  .classIndex = CLASS_CAVALIER,   .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 20, .yPosition = 6,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH11_RAIDER,  .classIndex = CLASS_MAGE,       .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 21, .yPosition = 9,  .items = { ITEM_ANIMA_FIRE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH01_MONSTER, .classIndex = CLASS_MOGALL,     .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 22, .yPosition = 4,  .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH11_RAIDER,  .classIndex = CLASS_SOLDIER,    .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 18, .yPosition = 7,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH11_RAIDER,  .classIndex = CLASS_ARCHER,     .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 22, .yPosition = 13, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh11HardExtra[] = {
    { .charIndex = GRADO_CHAR_CH11_RAIDER,  .classIndex = CLASS_CAVALIER,   .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 21, .yPosition = 7,  .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH11_RAIDER,  .classIndex = CLASS_SHAMAN,     .allegiance = FACTION_ID_RED, .level = 13, .autolevel = TRUE, .xPosition = 22, .yPosition = 11, .items = { ITEM_DARK_FLUX }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

/* Per DOC-CH11 SCN-CH11-MEDNET-APPLY: STRONG/BASE/WEAK medical network sets wagon HP 25/20/15. */
int GradoCh11_GetMedNetWagonHp(void)
{
    u16 med = GRADO_MEDNET_BASE;
    if (GradoState_ReadSymbol(GRADO_FLAG_CH09_MEDNET, GRADO_CHAPTER_CH11, &med) != GRADO_STATE_VALUE_VALID)
        med = GRADO_MEDNET_BASE;
    if (med == GRADO_MEDNET_STRONG)
        return 25;
    if (med == GRADO_MEDNET_WEAK)
        return 15;
    return 20;
}

void GradoCh11_InitOpeningState(void)
{
    int i, wagonHp;

    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh11FallbackPlayer);
    if (GetUnitFromCharId(GRADO_CHAR_CH11_GRAIN_WAGON) == NULL)
    {
        Grado_LoadUnitsSafe(sGradoCh11GrainWagons);
        wagonHp = GradoCh11_GetMedNetWagonHp();
        for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
        {
            struct Unit * u = GetUnit(i);
            if (UNIT_IS_VALID(u) && u->pCharacterData->number == GRADO_CHAR_CH11_GRAIN_WAGON)
            {
                u->maxHP = (s8)wagonHp;
                u->curHP = (s8)wagonHp;
            }
        }
    }
    if (GetUnitFromCharId(GRADO_CHAR_CH11_GRAIN_WAGON) != NULL)
        SetFlag(EVFLAG_TMP(25));
    if (GetUnitFromCharId(GRADO_CHAR_KRAHL) == NULL)
    {
        GradoM4_LoadEnemyUnits(sGradoCh11Enemies, GRADO_CHAPTER_CH11);
        if (Grado_IsHardMode())
            GradoM4_LoadEnemyUnits(sGradoCh11HardExtra, GRADO_CHAPTER_CH11);
    }

    gPlaySt.xCursor = 2;
    gPlaySt.yCursor = 8;
    SetCursorMapPosition(2, 8);
    Grado_RefreshMapUnits();
}

static int GradoCh11_ClaimPostPrepSubsidyCore(void)
{
    u16 renais = 0;

    if (!CheckFlag(EVFLAG_TMP(18))
        && GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH11, &renais) == GRADO_STATE_VALUE_VALID
        && renais == GRADO_RENAIS_FULL)
    {
        SetFlag(EVFLAG_TMP(18));
        return 1000;
    }
    return 0;
}

static void GradoCh11_ClaimPostPrepSubsidy(void)
{
    int gold = GradoCh11_ClaimPostPrepSubsidyCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

/* Per DOC-CH11: STATE-RENAIS == FULL grants +1,000G famine relief subsidy once,
 * paid strictly AFTER EventScr_CommonPrep returns so Prep save/reload cannot
 * double-pay even though normal saves omit EVFLAG_TMP(18). */
void __attribute__((used)) GradoCh11_PayPostPrepSubsidy(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh11_ClaimPostPrepSubsidyCore();
}

#define GRADO_CH11_DELIVERY_X1 23
#define GRADO_CH11_DELIVERY_Y1 7
#define GRADO_CH11_DELIVERY_X2 25
#define GRADO_CH11_DELIVERY_Y2 9

static int GradoCh11_IsInDeliveryZone(int x, int y)
{
    return (x >= GRADO_CH11_DELIVERY_X1 && x <= GRADO_CH11_DELIVERY_X2
         && y >= GRADO_CH11_DELIVERY_Y1 && y <= GRADO_CH11_DELIVERY_Y2) ? TRUE : FALSE;
}

/* True iff at least one grain wagon has already been delivered (EVFLAG_TMP(22) /
 * GRADO_FLAG_CH11_GRAIN_SAFE), is currently standing inside the delivery zone
 * (23,7)..(25,9), or is currently rescued by a living blue carrier inside that zone. */
int GradoCh11_IsGrainDelivered(void)
{
    u16 safe = 0;
    int i;

    if (CheckFlag(EVFLAG_TMP(22)))
        return TRUE;
    if (GradoState_ReadSymbol(GRADO_FLAG_CH11_GRAIN_SAFE, GRADO_CHAPTER_CH11, &safe)
        == GRADO_STATE_VALUE_VALID && safe != 0)
        return TRUE;

    for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u) || (u->state & US_DEAD) != 0)
            continue;
        if (u->pCharacterData->number != GRADO_CHAR_CH11_GRAIN_WAGON)
            continue;
        if ((u->state & US_RESCUED) != 0)
        {
            struct Unit * carrier = GetUnit(u->rescue);
            if (UNIT_IS_VALID(carrier)
                && (carrier->state & US_DEAD) == 0
                && UNIT_FACTION(carrier) == FACTION_BLUE
                && GradoCh11_IsInDeliveryZone(carrier->xPos, carrier->yPos))
                return TRUE;
        }
        else if (GradoCh11_IsInDeliveryZone(u->xPos, u->yPos))
        {
            return TRUE;
        }
    }
    return FALSE;
}

void GradoCh11_CheckGrainDelivered(void)
{
    if (GradoCh11_IsGrainDelivered())
    {
        SetFlag(EVFLAG_TMP(22));
        GradoState_WriteSymbol(GRADO_FLAG_CH11_GRAIN_SAFE, GRADO_CHAPTER_CH11, 1);
        gEventSlots[EVT_SLOT_C] = 1;
    }
    else
    {
        gEventSlots[EVT_SLOT_C] = 0;
    }
}

/*
 * Record an autonomous AI_ACTION_ESCAPE grain-wagon depot arrival from
 * providers/cp_perform.c::AiEscapeAction before GradoNative_AiEscapeAction
 * clears pCharacterData. Sets EVFLAG_TMP(22) + GRADO_FLAG_CH11_GRAIN_SAFE=1
 * immediately (so GradoCh11_IsConvoyLost never misfires); the independent
 * one-shot EVT_LIST_CMD_E(EVFLAG_TMP(27)) misc event then fires
 * UI-NOTICE-CH11-GRAIN-DELIVERED on post-action wait-event evaluation.
 */
int GradoCh11_RecordAutonomousWagonDelivery(void)
{
    int firstDelivery = !CheckFlag(EVFLAG_TMP(22));

    SetFlag(EVFLAG_TMP(22));
    GradoState_WriteSymbol(GRADO_FLAG_CH11_GRAIN_SAFE, GRADO_CHAPTER_CH11, 1);
    return firstDelivery;
}

static s8 GradoCh11_IsGrainDeliveredEventCond(struct EventInfo * info)
{
    (void)info;
    return GradoCh11_IsGrainDelivered() ? TRUE : FALSE;
}

int GradoCh11_IsConvoyLost(void)
{
    int i, aliveWagons = 0, deadWagons = 0;

    if (GradoCh11_IsGrainDelivered())
        return FALSE;

    for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
    {
        struct Unit * u = GetUnit(i);
        if (!UNIT_IS_VALID(u) || u->pCharacterData->number != GRADO_CHAR_CH11_GRAIN_WAGON)
            continue;
        if (u->state & US_DEAD)
            deadWagons++;
        else
            aliveWagons++;
    }

    if (aliveWagons == 0 && (deadWagons > 0 || CheckFlag(EVFLAG_TMP(25))))
        return TRUE;
    return FALSE;
}

void GradoCh11_CheckConvoyLoss(void)
{
    if (GradoCh11_IsConvoyLost())
    {
        ClearFlag(EVFLAG_WIN);
        SetFlag(EVFLAG_GAMEOVER);
        gEventSlots[EVT_SLOT_C] = 1;
    }
    else
    {
        gEventSlots[EVT_SLOT_C] = 0;
    }
}

void GradoCh11_ResetDeliveryAreaIfUndelivered(void)
{
    if (!GradoCh11_IsGrainDelivered())
        ClearFlag(EVFLAG_TMP(23));
}

static s8 GradoCh11_IsConvoyLostEventCond(struct EventInfo * info)
{
    (void)info;
    return GradoCh11_IsConvoyLost() ? 1 : 0;
}

void GradoCh11_RelievePeninsula(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH11_REGION_PENINSULA, GRADO_CHAPTER_CH11, 1);
}

void GradoCh11_RelieveSouth(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH11_REGION_SOUTH, GRADO_CHAPTER_CH11, 1);
}

void GradoCh11_RecordKrahlDead(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH11_KRAHL_DEAD, GRADO_CHAPTER_CH11, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH11_KRAHL_RAID, GRADO_CHAPTER_CH11, 1);
}

void GradoCh11_ApplyRationChoice(u16 choice)
{
    u16 existing = GRADO_RATION_UNSET;
    u16 natRet = 0;

    if (GradoState_ReadSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH11, &existing)
        == GRADO_STATE_VALUE_VALID && existing != GRADO_RATION_UNSET)
    {
        gEventSlots[EVT_SLOT_C] = existing;
        return;
    }

    GradoState_ReadSymbol(GRADO_STATE_RETREAT_NATASHA, GRADO_CHAPTER_CH11, &natRet);
    if (choice < GRADO_RATION_CAPITAL || choice > GRADO_RATION_EVEN)
        choice = (natRet != 0) ? GRADO_RATION_CAPITAL : GRADO_RATION_EVEN;

    GradoState_WriteSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH11, choice);
    gEventSlots[EVT_SLOT_C] = choice;
}

static int GradoCh11_RecordClearCore(int payGoldNow)
{
    u16 existing = GRADO_RATION_UNSET;
    int i, wagonsAlive = 0;
    int gold = 0;
    struct Unit * krahl = GetUnitFromCharId(GRADO_CHAR_KRAHL);

    if (krahl == NULL || (krahl->state & US_DEAD))
        GradoCh11_RecordKrahlDead();

    for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD) && u->pCharacterData->number == GRADO_CHAR_CH11_GRAIN_WAGON)
            wagonsAlive++;
    }
    if (GradoCh11_IsGrainDelivered() || wagonsAlive > 0)
        GradoState_WriteSymbol(GRADO_FLAG_CH11_GRAIN_SAFE, GRADO_CHAPTER_CH11, 1);

    GradoState_WriteSymbol(GRADO_FLAG_CH11_DEPOT, GRADO_CHAPTER_CH11, 1);
    if (GradoState_ReadSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH11, &existing)
        != GRADO_STATE_VALUE_VALID || existing == GRADO_RATION_UNSET)
        GradoCh11_ApplyRationChoice(GRADO_RATION_EVEN);
    {
        u16 cleared = 0;
        if (GradoState_ReadSymbol(GRADO_FLAG_CH11_CLEAR, GRADO_CHAPTER_CH11, &cleared)
            != GRADO_STATE_VALUE_VALID || cleared == 0)
        {
            gold = 2000;
            if (payGoldNow)
                gPlaySt.partyGoldAmount += (u32)gold;
            GradoState_WriteSymbol(GRADO_FLAG_CH11_CLEAR, GRADO_CHAPTER_CH11, 1);
        }
    }
    return gold;
}

static void GradoCh11_RecordClearForEvent(void)
{
    int gold = GradoCh11_RecordClearCore(FALSE);

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh11_RecordClear(void)
{
    (void)GradoCh11_RecordClearCore(TRUE);
}

void GradoCh11_SelectPendingRation(u16 choice)
{
    if (choice >= GRADO_RATION_CAPITAL && choice <= GRADO_RATION_EVEN)
        sGradoCh11PendingRation = choice;
    else
        sGradoCh11PendingRation = GRADO_RATION_UNSET;
    gEventSlots[EVT_SLOT_C] = sGradoCh11PendingRation;
}

int GradoCh11_ConfirmPendingRation(int confirmed)
{
    if (confirmed && sGradoCh11PendingRation >= GRADO_RATION_CAPITAL && sGradoCh11PendingRation <= GRADO_RATION_EVEN)
    {
        u16 chosen = sGradoCh11PendingRation;
        sGradoCh11PendingRation = GRADO_RATION_UNSET;
        GradoCh11_ApplyRationChoice(chosen);
        gEventSlots[EVT_SLOT_C] = 1;
        return TRUE;
    }
    sGradoCh11PendingRation = GRADO_RATION_UNSET;
    gEventSlots[EVT_SLOT_C] = 0;
    return FALSE;
}

static u8 GradoCh11_SelCap(struct MenuProc * m, struct MenuItemProc * it)   { (void)m; (void)it; GradoCh11_SelectPendingRation(GRADO_RATION_CAPITAL);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh11_SelFront(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh11_SelectPendingRation(GRADO_RATION_FRONTIER); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh11_SelEven(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh11_SelectPendingRation(GRADO_RATION_EVEN);     return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh11_BlockB(struct MenuProc * m, struct MenuItemProc * it)   { (void)m; (void)it; return MENU_ACT_SND6B; }
static u8 GradoCh11_ConfYes(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh11_ConfirmPendingRation(TRUE);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh11_ConfNo(struct MenuProc * m, struct MenuItemProc * it)   { (void)m; (void)it; GradoCh11_ConfirmPendingRation(FALSE); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6B | MENU_ACT_END; }

static CONST_DATA struct MenuItemDef sGradoCh11RationItems[] = {
    { "", GRADO_MSG_CHOICE_CH11_RATION_CAPITAL_LABEL,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh11_SelCap,   NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH11_RATION_FRONTIER_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh11_SelFront, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH11_RATION_EVEN_LABEL,     0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh11_SelEven,  NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh11RationMenuDef = { .rect = { 6, 4, 18, 0 }, .style = 1, .menuItems = sGradoCh11RationItems, .onBPress = GradoCh11_BlockB };

static CONST_DATA struct MenuItemDef sGradoCh11ConfirmItems[] = {
    { "", GRADO_MSG_CHOICE_CONFIRM_YES, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh11_ConfYes, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CONFIRM_NO,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh11_ConfNo,  NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh11ConfirmMenuDef = { .rect = { 10, 6, 10, 0 }, .style = 1, .menuItems = sGradoCh11ConfirmItems, .onBPress = GradoCh11_ConfNo };

static void GradoCh11_EnsureDisplayVisible(void) { SetDispEnable(1, 1, 1, 1, 1); SetBlendConfig(0, 0, 0, 0); }
static void GradoCh11_StartRationMenu(ProcPtr proc) { sGradoCh11PendingRation = GRADO_RATION_UNSET; StartMenu(&sGradoCh11RationMenuDef, proc); }
static void GradoCh11_StartConfirmMenu(ProcPtr proc) { StartMenu(&sGradoCh11ConfirmMenuDef, proc); }
static void GradoCh11_SlotCPendingRation(void) { gEventSlots[EVT_SLOT_C] = sGradoCh11PendingRation; }
static void GradoCh11_ReadCommittedRation(void)
{
    u16 cur = GRADO_RATION_EVEN;
    GradoState_ReadSymbol(GRADO_STATE_RATION, GRADO_CHAPTER_CH11, &cur);
    gEventSlots[EVT_SLOT_C] = cur;
}

static CONST_DATA EventScr EventScr_GradoCh11_Opening[] = {
    MUSC(SONG_GRIM_JOURNEY)
    ASMC(GradoCh11_InitOpeningState)
    REMOVEPORTRAITS
    BACG(GRADO_BG_WINTER_ROAD)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH11_OPEN_01_NARRATION) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH11_OPEN_01_TALK) TEXTEND REMA
    FADI(16)
    CLEAN
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh11_InitOpeningState)
    FADU(16)
    ASMC(GradoCh11_ClaimPostPrepSubsidy)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH11_RENAIS_SUBSIDY) TEXTEND REMA
    SVAL(EVT_SLOT_3, 1000)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x1)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh11_Peninsula[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH11_REGION_PENINSULA) TEXTEND REMA
    ASMC(GradoCh11_RelievePeninsula) EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh11_South[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH11_REGION_SOUTH) TEXTEND REMA
    ASMC(GradoCh11_RelieveSouth) EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh11_ResetDeliveryAreaIfUndelivered[] = {
    ASMC(GradoCh11_ResetDeliveryAreaIfUndelivered)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh11_CheckDeliveryZone[] = {
    ASMC(GradoCh11_CheckGrainDelivered)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh11_GrainDeliveredNotice[] = {
    ASMC(GradoCh11_CheckGrainDelivered)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_UI_NOTICE_CH11_GRAIN_DELIVERED) TEXTEND REMA
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh11_ConvoyLost[] = {
    ASMC(GradoCh11_CheckConvoyLoss)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GameOver)
LABEL(0x1)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh11_TrySeizeDepot[] = {
    ASMC(GradoCh11_CheckConvoyLoss)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GameOver)
    GOTO(0x3)
LABEL(0x1)
    ASMC(GradoCh11_CheckGrainDelivered)
    BEQ(0x2, EVT_SLOT_C, EVT_SLOT_0)
    ENUT(EVFLAG_WIN)
    GOTO(0x3)
LABEL(0x2)
    ENUF(EVFLAG_WIN)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH11_OPEN_01_TALK) TEXTEND REMA
LABEL(0x3)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh11_Ending[] = {
    ASMC(GradoCh11_CheckConvoyLoss)
    BEQ(0x16, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GameOver)
    GOTO(0x17)
LABEL(0x16)
    ASMC(GradoCh11_CheckGrainDelivered)
    BNE(0x14, EVT_SLOT_C, EVT_SLOT_0)
    ENUF(EVFLAG_WIN)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH11_OPEN_01_TALK) TEXTEND REMA
    GOTO(0x17)
LABEL(0x14)
    MUSC(SONG_VICTORY)
    FADI(16)
    REMOVEPORTRAITS
    BACG(GRADO_BG_WINTER_ROAD)
    FADU(16)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH11_CHOICE_RATION_PROMPT) TEXTEND REMA
    /* Lock no-skip (EVBIT_MODIFY(0x1)) across choice, confirmation text, and Yes/No loop (ch02 pattern). */
    EVBIT_MODIFY(0x1)
    EVBIT_F(2)
    CHECK_EVBIT(8)
    BEQ(0x11, EVT_SLOT_C, EVT_SLOT_0)
    FADU(16)
LABEL(0x11)
    ASMC(GradoCh11_EnsureDisplayVisible)
LABEL(0x10)
    ASMC(GradoCh11_StartRationMenu)
    ASMC(GradoCh11_SlotCPendingRation)
    SVAL(EVT_SLOT_1, GRADO_RATION_CAPITAL)
    BNE(0x12, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_CHOICE_CH11_RATION_CAPITAL_CONFIRM) TEXTEND REMA
    GOTO(0x13)
LABEL(0x12)
    SVAL(EVT_SLOT_1, GRADO_RATION_FRONTIER)
    BNE(0x15, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_CHOICE_CH11_RATION_FRONTIER_CONFIRM) TEXTEND REMA
    GOTO(0x13)
LABEL(0x15)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_CHOICE_CH11_RATION_EVEN_CONFIRM) TEXTEND REMA
LABEL(0x13)
    ASMC(GradoCh11_StartConfirmMenu)
    BEQ(0x10, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh11_ReadCommittedRation)
    EVBIT_MODIFY(0x0)
    SVAL(EVT_SLOT_1, GRADO_RATION_CAPITAL)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH11_CHOICE_RATION_CAPITAL) TEXTEND REMA
    GOTO(0x3)
LABEL(0x1)
    SVAL(EVT_SLOT_1, GRADO_RATION_FRONTIER)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH11_CHOICE_RATION_FRONTIER) TEXTEND REMA
    GOTO(0x3)
LABEL(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH11_CHOICE_RATION_EVEN) TEXTEND REMA
LABEL(0x3)
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh11_RecordClearForEvent)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x30)
    MNC2(GRADO_CHAPTER_CH12)
    GOTO(0x18)
LABEL(0x17)
    EVBIT_T(7)
LABEL(0x18)
    ENDA
};

static CONST_DATA EventListScr sGradoCh11TurnEvents[] = {
    TURN(0, EventScr_GradoCh11_ResetDeliveryAreaIfUndelivered, 1, 255, FACTION_BLUE)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh11Empty[] = { END_MAIN };
static CONST_DATA EventListScr sGradoCh11LocationEvents[] = {
    Seize_(0, EventScr_GradoCh11_TrySeizeDepot, 24, 8)
    House(EVFLAG_TMP(20), EventScr_GradoCh11_Peninsula, 2, 1)
    House(EVFLAG_TMP(21), EventScr_GradoCh11_South, 23, 15)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh11MiscEvents[] = {
    AREA(EVFLAG_TMP(23), EventScr_GradoCh11_CheckDeliveryZone,
         GRADO_CH11_DELIVERY_X1, GRADO_CH11_DELIVERY_Y1,
         GRADO_CH11_DELIVERY_X2, GRADO_CH11_DELIVERY_Y2)
    _EvtParams2(EVT_LIST_CMD_E, EVFLAG_TMP(27)),
    (EventListScr)EventScr_GradoCh11_GrainDeliveredNotice,
    (EventListScr)GradoCh11_IsGrainDeliveredEventCond,
    _EvtParams2(EVT_LIST_CMD_E, EVFLAG_TMP(24)),
    (EventListScr)EventScr_GradoCh11_ConvoyLost,
    (EventListScr)GradoCh11_IsConvoyLostEventCond,
    CauseGameOverIfLordDies
    END_MAIN
};
static CONST_DATA u8 sGradoCh11Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh11Events = {
    .turnBasedEvents = sGradoCh11TurnEvents,
    .characterBasedEvents = sGradoCh11Empty,
    .locationBasedEvents = sGradoCh11LocationEvents,
    .miscBasedEvents = sGradoCh11MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh11Empty,
    .specialEventsWhenDestSelected = sGradoCh11Empty,
    .specialEventsAfterUnitMoved = sGradoCh11Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh11Traps,
    .extraTrapsInHard = sGradoCh11Traps,
    .playerUnitsInNormal = sGradoCh11DeploySlots,
    .playerUnitsInHard = sGradoCh11DeploySlots,
    .beginningSceneEvents = EventScr_GradoCh11_Opening,
    .endingSceneEvents = EventScr_GradoCh11_Ending,
};
