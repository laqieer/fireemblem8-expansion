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
#include "hardware.h"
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

static EWRAM_DATA u16 sGradoCh06PendingRenais = GRADO_RENAIS_UNSET;
static EWRAM_DATA u8 sGradoCh06RenaisGoldArmed = 0;

/* Full 10-slot walkable deployment table for CH-06 prep screen (West Frontier Road). */
static const struct UnitDefinition sGradoCh06PlayerDeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,        .allegiance = FACTION_ID_BLUE, .level = 7, .xPosition = 2, .yPosition = 8, .items = { ITEM_LANCE_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT,   .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 3, .yPosition = 8, .items = { ITEM_LANCE_STEEL, ITEM_AXE_STEEL } },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,         .allegiance = FACTION_ID_BLUE, .level = 6, .xPosition = 2, .yPosition = 7, .items = { ITEM_STAFF_HEAL } },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,         .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 2, .yPosition = 9, .items = { ITEM_DARK_FLUX, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER,   .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 1, .yPosition = 8, .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_FRANZ,   .classIndex = CLASS_CAVALIER,       .allegiance = FACTION_ID_BLUE, .level = 6, .xPosition = 3, .yPosition = 7, .items = { ITEM_LANCE_IRON, ITEM_SWORD_IRON } },
    { .charIndex = GRADO_CHAR_VANESSA, .classIndex = CLASS_PEGASUS_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 6, .xPosition = 3, .yPosition = 9, .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN } },
    { .charIndex = GRADO_CHAR_NEIMI,   .classIndex = CLASS_ARCHER_F,       .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 1, .yPosition = 7, .items = { ITEM_BOW_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_COLM,    .classIndex = CLASS_THIEF,          .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 1, .yPosition = 9, .items = { ITEM_SWORD_IRON, ITEM_LOCKPICK } },
    { .charIndex = GRADO_CHAR_VERA,    .classIndex = CLASS_MAGE_F,         .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 4, .yPosition = 8, .items = { ITEM_ANIMA_FIRE, ITEM_VULNERARY } },
    { 0 },
};

static const struct UnitDefinition sGradoCh06FallbackPlayer[] = {
    {
        .charIndex = GRADO_CHAR_AMELIA,
        .classIndex = CLASS_RECRUIT,
        .allegiance = FACTION_ID_BLUE,
        .level = 7,
        .xPosition = 2,
        .yPosition = 8,
        .items = { ITEM_LANCE_IRON, ITEM_VULNERARY },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh06EnvoysJoin[] = {
    {
        .charIndex = GRADO_CHAR_FRANZ,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_BLUE,
        .level = 6,
        .xPosition = 3,
        .yPosition = 7,
        .items = { ITEM_LANCE_IRON, ITEM_SWORD_IRON, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_VANESSA,
        .classIndex = CLASS_PEGASUS_KNIGHT,
        .allegiance = FACTION_ID_BLUE,
        .level = 6,
        .xPosition = 3,
        .yPosition = 9,
        .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_NEIMI,
        .classIndex = CLASS_ARCHER_F,
        .allegiance = FACTION_ID_BLUE,
        .level = 5,
        .xPosition = 1,
        .yPosition = 7,
        .items = { ITEM_BOW_IRON, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_COLM,
        .classIndex = CLASS_THIEF,
        .allegiance = FACTION_ID_BLUE,
        .level = 5,
        .xPosition = 1,
        .yPosition = 9,
        .items = { ITEM_SWORD_IRON, ITEM_LOCKPICK },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh06Enemies[] = {
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_MERCENARY,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 7,
        .yPosition = 7,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 8,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_MONSTER,
        .classIndex = CLASS_REVENANT,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 15,
        .yPosition = 8,
        .items = { ITEM_MONSTER_ROTTENCLW },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_BOSS_CH06_SELAS,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 11,
        .xPosition = 20,
        .yPosition = 8,
        .items = { ITEM_BOW_STEEL },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_SOLDIER,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 9,
        .yPosition = 5,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 10,
        .yPosition = 11,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 4,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_MAGE,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 11,
        .items = { ITEM_ANIMA_FIRE },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 16,
        .yPosition = 5,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH01_MONSTER,
        .classIndex = CLASS_BONEWALKER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 18,
        .yPosition = 12,
        .items = { ITEM_SWORD_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_MERCENARY,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 19,
        .yPosition = 6,
        .items = { ITEM_SWORD_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_ARMOR_KNIGHT,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 20,
        .yPosition = 11,
        .items = { ITEM_LANCE_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh06HardExtra[] = {
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 18,
        .yPosition = 4,
        .items = { ITEM_LANCE_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_SHAMAN,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 19,
        .yPosition = 12,
        .items = { ITEM_DARK_FLUX },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh06Reinforce[] = {
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 20,
        .yPosition = 2,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 19,
        .yPosition = 1,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH06_AMBUSHER,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 20,
        .yPosition = 3,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

static const u16 sGradoCh06VendorItems[] = {
    ITEM_ANIMA_FIRE, ITEM_LIGHT_LIGHTNING, ITEM_DARK_FLUX, ITEM_STAFF_HEAL,
    ITEM_VULNERARY, ITEM_DOORKEY, ITEM_CHESTKEY, 0
};

static void GradoCh06_InitOpeningBase(void)
{
    sGradoCh06RenaisGoldArmed = 0;
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh06FallbackPlayer);

    if (GetUnitFromCharId(GRADO_CHAR_BOSS_CH06_SELAS) == NULL)
    {
        GradoM3_LoadEnemyUnits(sGradoCh06Enemies, GRADO_CHAPTER_CH06);
        if (Grado_IsHardMode())
            GradoM3_LoadEnemyUnits(sGradoCh06HardExtra, GRADO_CHAPTER_CH06);
    }

    GradoState_WriteSymbol(GRADO_FLAG_CH06_SHOP_OPEN, GRADO_CHAPTER_CH06, 1);
    gPlaySt.xCursor = 2;
    gPlaySt.yCursor = 8;
    SetCursorMapPosition(2, 8);
    Grado_RefreshMapUnits();
}

static void GradoCh06_FinalizeEnvoysJoin(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_FRANZ) == NULL)
        Grado_LoadUnitsSafe(sGradoCh06EnvoysJoin);
}

void GradoCh06_InitOpeningState(void)
{
    GradoCh06_InitOpeningBase();
    GradoCh06_FinalizeEnvoysJoin();
}

static int GradoCh06_ClaimNorthVillageGoldCore(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH06_NORTH, GRADO_CHAPTER_CH06, &done)
        == GRADO_STATE_VALUE_VALID && done != 0)
        return 0;

    GradoState_WriteSymbol(GRADO_FLAG_CH06_NORTH, GRADO_CHAPTER_CH06, 1);
    return 1000;
}

static void GradoCh06_ClaimNorthVillageGold(void)
{
    int gold = GradoCh06_ClaimNorthVillageGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh06_VisitNorthVillage(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh06_ClaimNorthVillageGoldCore();
}

void GradoCh06_VisitSouthVillage(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH06_SOUTH, GRADO_CHAPTER_CH06, &done)
        == GRADO_STATE_VALUE_VALID && done != 0)
        return;

    GradoState_WriteSymbol(GRADO_FLAG_CH06_SOUTH, GRADO_CHAPTER_CH06, 1);
}

void GradoCh06_RecordOmenFlag(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH06_OMEN, GRADO_CHAPTER_CH06, 1);
}

static int GradoCh06_CanSpawnReinforceWave(int turnNumber)
{
    if (turnNumber != 4 || CheckFlag(EVFLAG_TMP(22)))
        return FALSE;
    if (Grado_IsEasyMode())
        return FALSE;
    return TRUE;
}

static void GradoCh06_RecordReinforceWarn(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH06_WARN, GRADO_CHAPTER_CH06, 1);
}

static void GradoCh06_SlotCCanWarnTurn4(void)
{
    u16 warned = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH06_WARN, GRADO_CHAPTER_CH06, &warned)
            == GRADO_STATE_VALUE_VALID && warned != 0)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    gEventSlots[EVT_SLOT_C] = GradoCh06_CanSpawnReinforceWave(4) ? 1 : 0;
}

void GradoCh06_SpawnReinforceWave(int turnNumber)
{
    if (!GradoCh06_CanSpawnReinforceWave(turnNumber))
        return;

    if (GradoM3_LoadEnemyUnits(sGradoCh06Reinforce, GRADO_CHAPTER_CH06) <= 0)
        return;
    SetFlag(EVFLAG_TMP(22));
    GradoState_WriteSymbol(GRADO_FLAG_CH06_WARN, GRADO_CHAPTER_CH06, 1);
}

static int GradoCh06_RenaisChoiceGoldAmount(u16 choice)
{
    if (choice == GRADO_RENAIS_FULL)
        return 2000;
    if (choice == GRADO_RENAIS_LIMITED)
        return 1000;
    return 0;
}

static void GradoCh06_ApplyRenaisChoiceCore(u16 choice, int payGoldNow)
{
    u16 existing = GRADO_RENAIS_UNSET;

    if (GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &existing)
        == GRADO_STATE_VALUE_VALID && existing != GRADO_RENAIS_UNSET)
    {
        gEventSlots[EVT_SLOT_C] = existing;
        return;
    }

    if (choice < GRADO_RENAIS_FULL || choice > GRADO_RENAIS_DECLINE)
        choice = GRADO_RENAIS_LIMITED;

    GradoState_WriteSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, choice);
    if (payGoldNow)
    {
        if (!CheckFlag(EVFLAG_TMP(29)))
        {
            gPlaySt.partyGoldAmount += (u32)GradoCh06_RenaisChoiceGoldAmount(choice);
            SetFlag(EVFLAG_TMP(29));
        }
        sGradoCh06RenaisGoldArmed = 0;
    }
    else
    {
        sGradoCh06RenaisGoldArmed = 1;
    }
    gEventSlots[EVT_SLOT_C] = choice;
}

void GradoCh06_ApplyRenaisChoice(u16 choice)
{
    GradoCh06_ApplyRenaisChoiceCore(choice, TRUE);
}

static void GradoCh06_ClaimRenaisChoiceGold(void)
{
    u16 choice = GRADO_RENAIS_UNSET;
    u16 cleared = 0;
    int gold = 0;

    if (sGradoCh06RenaisGoldArmed != 0
        && !CheckFlag(EVFLAG_TMP(29))
        && (GradoState_ReadSymbol(GRADO_FLAG_CH06_CLEAR, GRADO_CHAPTER_CH06, &cleared)
                != GRADO_STATE_VALUE_VALID || cleared == 0)
        && GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &choice)
            == GRADO_STATE_VALUE_VALID
        && choice >= GRADO_RENAIS_FULL && choice <= GRADO_RENAIS_DECLINE)
    {
        gold = GradoCh06_RenaisChoiceGoldAmount(choice);
        SetFlag(EVFLAG_TMP(29));
    }
    sGradoCh06RenaisGoldArmed = 0;
    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

static int GradoCh06_IsUnitAlive(u8 charId)
{
    struct Unit * unit = GetUnitFromCharId(charId);

    return (unit != NULL && (unit->state & US_DEAD) == 0) ? TRUE : FALSE;
}

int GradoCh06_IsFranzAlive(void)
{
    return GradoCh06_IsUnitAlive(GRADO_CHAR_FRANZ);
}

/* Per DOC-CH06 §E: FLAG-CH06-ENVOY-SAFE requires zero envoy escort losses
 * (all four Renais escort units — Franz, Vanessa, Neimi, and Colm — alive). */
int GradoCh06_AreEnvoysSafe(void)
{
    return (GradoCh06_IsUnitAlive(GRADO_CHAR_FRANZ)
        && GradoCh06_IsUnitAlive(GRADO_CHAR_VANESSA)
        && GradoCh06_IsUnitAlive(GRADO_CHAR_NEIMI)
        && GradoCh06_IsUnitAlive(GRADO_CHAR_COLM)) ? TRUE : FALSE;
}

static void GradoCh06_SlotCFranzAlive(void)
{
    gEventSlots[EVT_SLOT_C] = GradoCh06_IsFranzAlive() ? 1 : 0;
}

void GradoCh06_RecordClear(void)
{
    u16 choice = GRADO_RENAIS_UNSET;
    u16 cleared = 0;

    if (GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &choice)
        != GRADO_STATE_VALUE_VALID || choice == GRADO_RENAIS_UNSET)
        GradoCh06_ApplyRenaisChoice(GRADO_RENAIS_LIMITED);

    if (GradoState_ReadSymbol(GRADO_FLAG_CH06_CLEAR, GRADO_CHAPTER_CH06, &cleared)
        != GRADO_STATE_VALUE_VALID || cleared == 0)
    {
        GradoState_WriteSymbol(
            GRADO_FLAG_CH06_ENVOY_SAFE,
            GRADO_CHAPTER_CH06,
            GradoCh06_AreEnvoysSafe() ? 1 : 0);
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH06_CLEAR, GRADO_CHAPTER_CH06, 1);
    /* Advance active world-map story node from NODE_ADLAS_PLAINS to NODE_RENVALL_07 (GRADO_CHAPTER_CH07). */
    gGMData.nodes[NODE_ADLAS_PLAINS].state = GM_NODE_STATE_VALID;
    gGMData.nodes[NODE_RENVALL_07].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
    gGMData.units[0].location = NODE_RENVALL_07;
}

void GradoCh06_SelectPendingRenais(u16 choice)
{
    if (choice >= GRADO_RENAIS_FULL && choice <= GRADO_RENAIS_DECLINE)
        sGradoCh06PendingRenais = choice;
    else
        sGradoCh06PendingRenais = GRADO_RENAIS_UNSET;
    gEventSlots[EVT_SLOT_C] = sGradoCh06PendingRenais;
}

u16 GradoCh06_GetPendingRenais(void)
{
    return sGradoCh06PendingRenais;
}

static int GradoCh06_ConfirmPendingRenaisCore(int confirmed, int payGoldNow)
{
    if (confirmed
        && sGradoCh06PendingRenais >= GRADO_RENAIS_FULL
        && sGradoCh06PendingRenais <= GRADO_RENAIS_DECLINE)
    {
        u16 chosen = sGradoCh06PendingRenais;
        sGradoCh06PendingRenais = GRADO_RENAIS_UNSET;
        GradoCh06_ApplyRenaisChoiceCore(chosen, payGoldNow);
        gEventSlots[EVT_SLOT_C] = 1;
        return TRUE;
    }

    /* Cancellation leaves campaign state and party gold untouched and returns to the 3-way choice. */
    sGradoCh06PendingRenais = GRADO_RENAIS_UNSET;
    gEventSlots[EVT_SLOT_C] = 0;
    return FALSE;
}

int GradoCh06_ConfirmPendingRenais(int confirmed)
{
    return GradoCh06_ConfirmPendingRenaisCore(confirmed, TRUE);
}

static u8 GradoCh06_SelectFull(struct MenuProc * m, struct MenuItemProc * it)
{
    (void)m;
    (void)it;
    GradoCh06_SelectPendingRenais(GRADO_RENAIS_FULL);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

static u8 GradoCh06_SelectLimited(struct MenuProc * m, struct MenuItemProc * it)
{
    (void)m;
    (void)it;
    GradoCh06_SelectPendingRenais(GRADO_RENAIS_LIMITED);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

static u8 GradoCh06_SelectDecline(struct MenuProc * m, struct MenuItemProc * it)
{
    (void)m;
    (void)it;
    GradoCh06_SelectPendingRenais(GRADO_RENAIS_DECLINE);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

static u8 GradoCh06_BlockB(struct MenuProc * m, struct MenuItemProc * it)
{
    (void)m;
    (void)it;
    return MENU_ACT_SND6B;
}

static u8 GradoCh06_ConfirmYes(struct MenuProc * m, struct MenuItemProc * it)
{
    (void)m;
    (void)it;
    GradoCh06_ConfirmPendingRenaisCore(TRUE, FALSE);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

static u8 GradoCh06_ConfirmNo(struct MenuProc * m, struct MenuItemProc * it)
{
    (void)m;
    (void)it;
    GradoCh06_ConfirmPendingRenais(FALSE);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6B | MENU_ACT_CLEAR;
}

static CONST_DATA struct MenuItemDef sGradoCh06RenaisMenuItems[] = {
    { "", GRADO_MSG_CHOICE_CH06_RENAIS_FULL_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh06_SelectFull, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH06_RENAIS_LIMITED_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh06_SelectLimited, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH06_RENAIS_DECLINE_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh06_SelectDecline, NULL, NULL, NULL },
    MenuItemsEnd
};

static CONST_DATA struct MenuDef sGradoCh06RenaisMenuDef = {
    .rect = { 6, 4, 18, 0 },
    .style = 1,
    .menuItems = sGradoCh06RenaisMenuItems,
    .onBPress = GradoCh06_BlockB,
};

static CONST_DATA struct MenuItemDef sGradoCh06ConfirmMenuItems[] = {
    { "", GRADO_MSG_CHOICE_CONFIRM_YES, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh06_ConfirmYes, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CONFIRM_NO, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh06_ConfirmNo, NULL, NULL, NULL },
    MenuItemsEnd
};

static CONST_DATA struct MenuDef sGradoCh06ConfirmMenuDef = {
    .rect = { 10, 6, 10, 0 },
    .style = 1,
    .menuItems = sGradoCh06ConfirmMenuItems,
    .onBPress = GradoCh06_ConfirmNo,
};

static void GradoCh06_EnsureDisplayVisible(void)
{
    SetDispEnable(1, 1, 1, 1, 1);
    SetBlendConfig(0, 0, 0, 0);
}

static void GradoCh06_StartRenaisMenu(ProcPtr proc)
{
    sGradoCh06PendingRenais = GRADO_RENAIS_UNSET;
    StartMenu(&sGradoCh06RenaisMenuDef, proc);
}

static void GradoCh06_StartRenaisConfirmMenu(ProcPtr proc)
{
    StartMenu(&sGradoCh06ConfirmMenuDef, proc);
}

static void GradoCh06_SlotCPendingRenais(void)
{
    gEventSlots[EVT_SLOT_C] = sGradoCh06PendingRenais;
}

static void GradoCh06_EnsureRenaisResolved(void)
{
    u16 choice = GRADO_RENAIS_UNSET;

    if (GradoState_ReadSymbol(GRADO_STATE_RENAIS, GRADO_CHAPTER_CH06, &choice)
            != GRADO_STATE_VALUE_VALID
        || choice == GRADO_RENAIS_UNSET)
    {
        GradoCh06_ApplyRenaisChoiceCore(GRADO_RENAIS_LIMITED, FALSE);
    }
    else
    {
        gEventSlots[EVT_SLOT_C] = choice;
    }
}

static void GradoCh06_SpawnT4(void) { GradoCh06_SpawnReinforceWave(4); }

static CONST_DATA EventScr EventScr_GradoCh06_Opening[] = {
    MUSC(SONG_SOLVE_THE_RIDDLE)
    ASMC(GradoCh06_InitOpeningBase)
    REMOVEPORTRAITS
    BACG(BG_PLAIN_2)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_OPEN_01_NARRATION)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    FADU(16)
    MUSC(SONG_COMRADES)
    LOAD1(0x0, sGradoCh06EnvoysJoin)
    ENUN
    ASMC(GradoCh06_FinalizeEnvoysJoin)
    SVAL(EVT_SLOT_2, GRADO_CHAR_FRANZ)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_FRANZ)
    CUMO_CHAR(GRADO_CHAR_FRANZ)
    STAL(45)
    CURE
LABEL(0x30)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_OPEN_01_TALK)
    TEXTEND
    REMA
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_JOIN_ENVOYS)
    TEXTEND
    REMA
    MUSC(SONG_SOLVE_THE_RIDDLE)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_UI_NOTICE_CH06_JOIN_ENVOYS)
    TEXTEND
    REMA
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh06_InitOpeningState)
    FADU(16)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh06_VisitNorth[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_VILLAGE_NORTH)
    TEXTEND
    REMA
    ASMC(GradoCh06_ClaimNorthVillageGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh06_VisitSouth[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_VILLAGE_SOUTH)
    TEXTEND
    REMA
    ASMC(GradoCh06_VisitSouthVillage)
    SVAL(EVT_SLOT_3, ITEM_STAFF_MEND)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh06_Turn3[] = {
    ASMC(GradoCh06_RecordOmenFlag)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_OMEN_ECHO)
    TEXTEND
    REMA
    ASMC(GradoCh06_SlotCCanWarnTurn4)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh06_RecordReinforceWarn)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_REINFORCE_WARN)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh06_Turn4[] = { ASMC(GradoCh06_SpawnT4) EVBIT_T(7) ENDA };

static void GradoCh06_SlotCCormagActive(void)
{
    u16 retired = 0;
    struct Unit * cormag;

    if (GradoState_ReadSymbol(GRADO_STATE_RETREAT_CORMAG, GRADO_CHAPTER_CH06, &retired)
        == GRADO_STATE_VALUE_VALID && retired != 0)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    cormag = GetUnitFromCharId(GRADO_CHAR_CORMAG);
    if (cormag != NULL && (cormag->state & US_DEAD) != 0)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    gEventSlots[EVT_SLOT_C] = 1;
}

static CONST_DATA EventScr EventScr_GradoCh06_Ending[] = {
    MUSC(SONG_VICTORY)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_RENAIS_CHAMBER)
    FADU(16)
    ASMC(GradoCh06_SlotCFranzAlive)
    BEQ(0x10, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_CHOICE_RENAIS_PROMPT)
    TEXTEND
    REMA
    GOTO(0x11)
LABEL(0x10)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_CHOICE_RENAIS_PROMPT_NO_FRANZ)
    TEXTEND
    REMA
LABEL(0x11)
    /* Place CHOICE-RENAIS after skip boundary; restore display if START skipped
     * exposition, then lock no-skip (EVBIT_MODIFY(0x1)) across choice, confirm
     * prompt, and Yes/No confirm/back loop so START can never hide menus. */
    EVBIT_MODIFY(0x1)
    EVBIT_F(2)
    CHECK_EVBIT(8)
    BEQ(0x21, EVT_SLOT_C, EVT_SLOT_0)
    FADU(16)
LABEL(0x21)
    ASMC(GradoCh06_EnsureDisplayVisible)
LABEL(0x20)
    ASMC(GradoCh06_StartRenaisMenu)
    ASMC(GradoCh06_SlotCPendingRenais)
    SVAL(EVT_SLOT_1, GRADO_RENAIS_FULL)
    BNE(0x22, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_CHOICE_CH06_RENAIS_FULL_CONFIRM)
    TEXTEND
    REMA
    GOTO(0x24)
LABEL(0x22)
    SVAL(EVT_SLOT_1, GRADO_RENAIS_DECLINE)
    BNE(0x23, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_CHOICE_CH06_RENAIS_DECLINE_CONFIRM)
    TEXTEND
    REMA
    GOTO(0x24)
LABEL(0x23)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_CHOICE_CH06_RENAIS_LIMITED_CONFIRM)
    TEXTEND
    REMA
LABEL(0x24)
    ASMC(GradoCh06_StartRenaisConfirmMenu)
    BEQ(0x20, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh06_EnsureRenaisResolved)
    EVBIT_MODIFY(0x0)
    SVAL(EVT_SLOT_1, GRADO_RENAIS_FULL)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_CHOICE_RENAIS_FULL)
    TEXTEND
    REMA
    GOTO(0x3)
LABEL(0x1)
    SVAL(EVT_SLOT_1, GRADO_RENAIS_DECLINE)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_CHOICE_RENAIS_DECLINE)
    TEXTEND
    REMA
    GOTO(0x3)
LABEL(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_CHOICE_RENAIS_LIMITED)
    TEXTEND
    REMA
LABEL(0x3)
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh06_ClaimRenaisChoiceGold)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x30)
    ASMC(GradoCh06_RecordClear)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_PLAIN_1_SUNSET)
    FADU(16)
    ASMC(GradoCh06_SlotCCormagActive)
    BEQ(0x4, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH06_END_01)
    TEXTEND
    REMA
    GOTO(0x5)
LABEL(0x4)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH07_OPEN_01_NARRATION)
    TEXTEND
    REMA
LABEL(0x5)
    FADI(16)
    CLEAN
    MNC2(GRADO_CHAPTER_CH07)
    ENDA
};

static CONST_DATA EventListScr sGradoCh06TurnEvents[] = {
    TURN(0, EventScr_GradoCh06_Turn3, 3, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh06_Turn4, 4, 0, FACTION_RED)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh06Empty[] = { END_MAIN };

static CONST_DATA EventListScr sGradoCh06LocationEvents[] = {
    Seize(22, 8)
    Village(EVFLAG_TMP(20), EventScr_GradoCh06_VisitNorth, 5, 2)
    Village(EVFLAG_TMP(21), EventScr_GradoCh06_VisitSouth, 16, 14)
    Vendor(sGradoCh06VendorItems, 2, 2)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh06MiscEvents[] = {
    CauseGameOverIfLordDies
    END_MAIN
};

static CONST_DATA u8 sGradoCh06Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh06Events = {
    .turnBasedEvents = sGradoCh06TurnEvents,
    .characterBasedEvents = sGradoCh06Empty,
    .locationBasedEvents = sGradoCh06LocationEvents,
    .miscBasedEvents = sGradoCh06MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh06Empty,
    .specialEventsWhenDestSelected = sGradoCh06Empty,
    .specialEventsAfterUnitMoved = sGradoCh06Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh06Traps,
    .extraTrapsInHard = sGradoCh06Traps,
    .playerUnitsInNormal = sGradoCh06PlayerDeploySlots,
    .playerUnitsInHard = sGradoCh06PlayerDeploySlots,
    .beginningSceneEvents = EventScr_GradoCh06_Opening,
    .endingSceneEvents = EventScr_GradoCh06_Ending,
};
