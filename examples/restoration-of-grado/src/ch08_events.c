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
#include "rng.h"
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

static EWRAM_DATA u16 sGradoCh08PendingSaltroad = GRADO_SALTROAD_UNSET;

/* Full 10-slot walkable deployment table for CH-08 prep screen (South-West Salt Road). */
static const struct UnitDefinition sGradoCh08PlayerDeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,        .allegiance = FACTION_ID_BLUE, .level = 9,  .xPosition = 6, .yPosition = 13, .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT,   .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 7, .yPosition = 13, .items = { ITEM_AXE_SILVER, ITEM_LANCE_STEEL } },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,         .allegiance = FACTION_ID_BLUE, .level = 7,  .xPosition = 6, .yPosition = 14, .items = { ITEM_STAFF_HEAL } },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,         .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 7, .yPosition = 14, .items = { ITEM_DARK_FLUX, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER,   .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 5, .yPosition = 14, .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_VERA,    .classIndex = CLASS_MAGE_F,         .allegiance = FACTION_ID_BLUE, .level = 7,  .xPosition = 4, .yPosition = 13, .items = { ITEM_ANIMA_FIRE, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_FALK,    .classIndex = CLASS_WYVERN_RIDER,   .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 4, .yPosition = 14, .items = { ITEM_LANCE_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_FRANZ,   .classIndex = CLASS_CAVALIER,       .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 6, .yPosition = 12, .items = { ITEM_LANCE_IRON, ITEM_SWORD_IRON } },
    { .charIndex = GRADO_CHAR_VANESSA, .classIndex = CLASS_PEGASUS_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 7, .yPosition = 12, .items = { ITEM_LANCE_SLIM, ITEM_LANCE_JAVELIN } },
    { .charIndex = GRADO_CHAR_NEIMI,   .classIndex = CLASS_ARCHER_F,       .allegiance = FACTION_ID_BLUE, .level = 7,  .xPosition = 8, .yPosition = 14, .items = { ITEM_BOW_IRON, ITEM_VULNERARY } },
    { 0 },
};

static const struct UnitDefinition sGradoCh08FallbackPlayer[] = {
    {
        .charIndex = GRADO_CHAR_AMELIA,
        .classIndex = CLASS_RECRUIT,
        .allegiance = FACTION_ID_BLUE,
        .level = 9,
        .xPosition = 6,
        .yPosition = 13,
        .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_DUESSEL,
        .classIndex = CLASS_GREAT_KNIGHT,
        .allegiance = FACTION_ID_BLUE,
        .level = 10,
        .xPosition = 7,
        .yPosition = 13,
        .items = { ITEM_AXE_SILVER, ITEM_LANCE_STEEL },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh08NpcUnits[] = {
    {
        .charIndex = GRADO_CHAR_HALRIC,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_GREEN,
        .level = 8,
        .xPosition = 10,
        .yPosition = 12,
        .items = { ITEM_AXE_IRON, ITEM_AXE_STEEL, ITEM_AXE_HANDAXE, ITEM_VULNERARY },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_CONVOY_WAGON,
        .classIndex = CLASS_TRANSPORTER_WAGON,
        .allegiance = FACTION_ID_GREEN,
        .level = 1,
        .xPosition = 8,
        .yPosition = 13,
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh08Enemies[] = {
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 8,
        .yPosition = 6,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_MERCENARY,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 11,
        .yPosition = 7,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_BRIGAND,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 12,
        .items = { ITEM_AXE_HANDAXE },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 17,
        .yPosition = 6,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_KRAHL,
        .classIndex = CLASS_WARRIOR,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .xPosition = 15,
        .yPosition = 6,
        .items = { ITEM_AXE_STEEL, ITEM_BOW_IRON },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 6,
        .yPosition = 5,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_SOLDIER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 5,
        .items = { ITEM_LANCE_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_MERCENARY,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 8,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_SHAMAN,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 19,
        .yPosition = 8,
        .items = { ITEM_DARK_FLUX },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 20,
        .yPosition = 10,
        .items = { ITEM_AXE_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 19,
        .yPosition = 4,
        .items = { ITEM_BOW_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_RED,
        .level = 10,
        .autolevel = TRUE,
        .xPosition = 11,
        .yPosition = 2,
        .items = { ITEM_SWORD_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_MYRMIDON,
        .allegiance = FACTION_ID_RED,
        .level = 10,
        .autolevel = TRUE,
        .xPosition = 20,
        .yPosition = 6,
        .items = { ITEM_SWORD_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh08HardExtra[] = {
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_RED,
        .level = 10,
        .autolevel = TRUE,
        .xPosition = 14,
        .yPosition = 2,
        .items = { ITEM_LANCE_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_MAGE,
        .allegiance = FACTION_ID_RED,
        .level = 10,
        .autolevel = TRUE,
        .xPosition = 19,
        .yPosition = 9,
        .items = { ITEM_ANIMA_THUNDER },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh08Reinforce[] = {
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_FIGHTER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 16,
        .yPosition = 3,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_CAVALIER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 15,
        .yPosition = 2,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH08_SALT_REBEL,
        .classIndex = CLASS_ARCHER,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .autolevel = TRUE,
        .xPosition = 17,
        .yPosition = 2,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh08MercJoin[] = {
    {
        .charIndex = GRADO_CHAR_GERIK,
        .classIndex = CLASS_MERCENARY,
        .allegiance = FACTION_ID_BLUE,
        .level = 10,
        .xPosition = 5,
        .yPosition = 12,
        .items = { ITEM_SWORD_STEEL, ITEM_SWORD_IRON, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_MARISA,
        .classIndex = CLASS_MYRMIDON_F,
        .allegiance = FACTION_ID_BLUE,
        .level = 5,
        .xPosition = 6,
        .yPosition = 11,
        .items = { ITEM_SWORD_KILLER, ITEM_SWORD_IRON, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_TETHYS,
        .classIndex = CLASS_DANCER,
        .allegiance = FACTION_ID_BLUE,
        .level = 1,
        .xPosition = 3,
        .yPosition = 13,
        .items = { ITEM_VULNERARY },
    },
    { 0 },
};

static const u16 sGradoCh08ArmoryItems[] = {
    ITEM_SWORD_IRON, ITEM_LANCE_IRON, ITEM_AXE_IRON,
    ITEM_SWORD_STEEL, ITEM_LANCE_STEEL, ITEM_AXE_STEEL, ITEM_BOW_STEEL,
    ITEM_LANCE_JAVELIN, ITEM_AXE_HANDAXE, 0
};

static void GradoCh08_InitOpeningBase(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh08FallbackPlayer);

    if (GetUnitFromCharId(GRADO_CHAR_HALRIC) == NULL)
        Grado_LoadUnitsSafe(sGradoCh08NpcUnits);

    if (GetUnitFromCharId(GRADO_CHAR_KRAHL) == NULL)
    {
        GradoM3_LoadEnemyUnits(sGradoCh08Enemies, GRADO_CHAPTER_CH08);
        if (Grado_IsHardMode())
            GradoM3_LoadEnemyUnits(sGradoCh08HardExtra, GRADO_CHAPTER_CH08);
    }

    GradoState_WriteSymbol(GRADO_FLAG_CH08_SHOP_OPEN, GRADO_CHAPTER_CH08, 1);
    gPlaySt.xCursor = 6;
    gPlaySt.yCursor = 13;
    SetCursorMapPosition(6, 13);
    Grado_RefreshMapUnits();
}

static void GradoCh08_FinalizeMercJoin(void)
{
    struct Unit * marisa;

    if (GetUnitFromCharId(GRADO_CHAR_GERIK) == NULL)
        Grado_LoadUnitsSafe(sGradoCh08MercJoin);

    marisa = GetUnitFromCharId(GRADO_CHAR_MARISA);
    if (UNIT_IS_VALID(marisa) && !(marisa->state & US_DEAD)
        && marisa->ranks[ITYPE_SWORD] < WPN_EXP_C)
        marisa->ranks[ITYPE_SWORD] = WPN_EXP_C;
}

void GradoCh08_InitOpeningState(void)
{
    GradoCh08_InitOpeningBase();
    GradoCh08_FinalizeMercJoin();
}

int GradoCh08_IsHalricAlive(void)
{
    struct Unit * halric = GetUnitFromCharId(GRADO_CHAR_HALRIC);

    return (halric != NULL && (halric->state & US_DEAD) == 0) ? TRUE : FALSE;
}

static void GradoCh08_SlotCHalricAlive(void)
{
    gEventSlots[EVT_SLOT_C] = GradoCh08_IsHalricAlive() ? 1 : 0;
}

void GradoCh08_RecruitHalric(void)
{
    struct Unit * halric = GetUnitFromCharId(GRADO_CHAR_HALRIC);

    if (halric != NULL && (halric->state & US_DEAD) == 0 && UNIT_FACTION(halric) != FACTION_BLUE)
    {
        UnitChangeFaction(halric, FACTION_BLUE);
        Grado_RefreshMapUnits();
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH08_HALRIC, GRADO_CHAPTER_CH08, 1);
}

enum {
    GRADO_CH08_VILLAGE_GOLD = 800,
    GRADO_CH08_CHEST_GOLD   = 1000,
    GRADO_CH08_TAXPOST_GOLD = 2000,
};

static int GradoCh08_ClaimVillageGoldCore(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH08_VILLAGE, GRADO_CHAPTER_CH08, &done)
        == GRADO_STATE_VALUE_VALID && done != 0)
        return 0;

    GradoState_WriteSymbol(GRADO_FLAG_CH08_VILLAGE, GRADO_CHAPTER_CH08, 1);
    return GRADO_CH08_VILLAGE_GOLD;
}

static void GradoCh08_ClaimVillageGold(void)
{
    int gold = GradoCh08_ClaimVillageGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh08_VisitVillage(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh08_ClaimVillageGoldCore();
}

static int GradoCh08_ClaimChestGoldCore(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH08_CHEST, GRADO_CHAPTER_CH08, &done)
        == GRADO_STATE_VALUE_VALID && done != 0)
        return 0;

    GradoState_WriteSymbol(GRADO_FLAG_CH08_CHEST, GRADO_CHAPTER_CH08, 1);
    return GRADO_CH08_CHEST_GOLD;
}

static void GradoCh08_ClaimChestGold(void)
{
    int gold = GradoCh08_ClaimChestGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh08_OpenChest(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh08_ClaimChestGoldCore();
}

static int GradoCh08_SeizeTaxPostCore(void)
{
    u16 done = 0;
    u16 cleared = 0;

    if ((GradoState_ReadSymbol(GRADO_FLAG_CH08_TAXPOST, GRADO_CHAPTER_CH08, &done)
            == GRADO_STATE_VALUE_VALID && done != 0)
        || (GradoState_ReadSymbol(GRADO_FLAG_CH08_CLEAR, GRADO_CHAPTER_CH08, &cleared)
            == GRADO_STATE_VALUE_VALID && cleared != 0))
        return 0;

    GradoState_WriteSymbol(GRADO_FLAG_CH08_TAXPOST, GRADO_CHAPTER_CH08, 1);
    return GRADO_CH08_TAXPOST_GOLD;
}

static void GradoCh08_SeizeTaxPostForEvent(void)
{
    int gold = GradoCh08_SeizeTaxPostCore();

    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh08_SeizeTaxPost(void)
{
    int gold = GradoCh08_SeizeTaxPostCore();

    gPlaySt.partyGoldAmount += (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh08_RecordOmenFlag(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH08_OMEN, GRADO_CHAPTER_CH08, 1);
}

/* Safe mid-combat defeat-event hook: records withdrawal & arms post-combat AFEV cleanup
 * WITHOUT calling ClearUnit so BattleApplyGameStateUpdates -> UnitCheckStatCaps keeps valid pClassData. */
void GradoCh08_MarkKrahlWithdrawing(void)
{
    SetFlag(EVFLAG_TMP(19));
    SetFlag(EVFLAG_TMP(24));
    GradoState_WriteSymbol(GRADO_FLAG_CH08_KRAHL_GONE, GRADO_CHAPTER_CH08, 1);
}

void GradoCh08_WithdrawKrahl(void)
{
    struct Unit * krahl = GetUnitFromCharId(GRADO_CHAR_KRAHL);

    if (krahl != NULL && !BattleEventEngineExists())
    {
        ClearUnit(krahl);
        Grado_RefreshMapUnits();
    }
    SetFlag(EVFLAG_TMP(19));
    ClearFlag(EVFLAG_TMP(24));
    GradoState_WriteSymbol(GRADO_FLAG_CH08_KRAHL_GONE, GRADO_CHAPTER_CH08, 1);
}

static int GradoCh08_IsKrahlActive(void)
{
    struct Unit * krahl;

    if (CheckFlag(EVFLAG_TMP(19)))
        return FALSE;

    krahl = GetUnitFromCharId(GRADO_CHAR_KRAHL);
    if (krahl == NULL || (krahl->state & (US_DEAD | US_NOT_DEPLOYED)) != 0 || krahl->curHP <= 0)
        return FALSE;

    return TRUE;
}

static int GradoCh08_CanSpawnReinforceWave(int turnNumber)
{
    if (turnNumber != 4 || CheckFlag(EVFLAG_TMP(22)) || !GradoCh08_IsKrahlActive())
        return FALSE;
    if (Grado_IsEasyMode())
        return FALSE;
    return TRUE;
}

static void GradoCh08_RecordReinforceWarn(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH08_WARN, GRADO_CHAPTER_CH08, 1);
}

static void GradoCh08_SlotCCanWarnTurn4(void)
{
    u16 warned = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH08_WARN, GRADO_CHAPTER_CH08, &warned)
            == GRADO_STATE_VALUE_VALID && warned != 0)
    {
        gEventSlots[EVT_SLOT_C] = 0;
        return;
    }

    gEventSlots[EVT_SLOT_C] = GradoCh08_CanSpawnReinforceWave(4) ? 1 : 0;
}

void GradoCh08_SpawnReinforceWave(int turnNumber)
{
    if (!GradoCh08_CanSpawnReinforceWave(turnNumber))
        return;

    if (GradoM3_LoadEnemyUnits(sGradoCh08Reinforce, GRADO_CHAPTER_CH08) <= 0)
        return;
    SetFlag(EVFLAG_TMP(22));
    GradoState_WriteSymbol(GRADO_FLAG_CH08_WARN, GRADO_CHAPTER_CH08, 1);
}

void GradoCh08_ApplySaltroadChoice(u16 choice)
{
    u16 existing = GRADO_SALTROAD_UNSET;

    if (GradoState_ReadSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, &existing)
        == GRADO_STATE_VALUE_VALID && existing != GRADO_SALTROAD_UNSET)
    {
        gEventSlots[EVT_SLOT_C] = existing;
        return;
    }

    if (choice < GRADO_SALTROAD_SUPPRESS || choice > GRADO_SALTROAD_AUTONOMY)
        choice = GRADO_SALTROAD_CONCEDE;

    GradoState_WriteSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, choice);
    gEventSlots[EVT_SLOT_C] = choice;
}

void GradoCh08_RecordClear(void)
{
    struct Unit * convoy = GetUnitFromCharId(GRADO_CHAR_CH08_CONVOY_WAGON);
    u16 choice = GRADO_SALTROAD_UNSET;

    if (!CheckFlag(EVFLAG_TMP(19)))
        GradoCh08_WithdrawKrahl();

    GradoCh08_SeizeTaxPost();

    if (convoy != NULL && !(convoy->state & US_DEAD))
        GradoState_WriteSymbol(GRADO_FLAG_CH08_CONVOY_SAFE, GRADO_CHAPTER_CH08, 1);

    if (GradoState_ReadSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, &choice)
        != GRADO_STATE_VALUE_VALID || choice == GRADO_SALTROAD_UNSET)
        GradoCh08_ApplySaltroadChoice(GRADO_SALTROAD_CONCEDE);

    GradoState_WriteSymbol(GRADO_FLAG_CH08_CLEAR, GRADO_CHAPTER_CH08, 1);
    /* Advance active world-map story node from NODE_RENVALL_08 to NODE_PORT_KIRIS (CHAPTER_E_9). */
    gGMData.nodes[NODE_RENVALL_08].state = GM_NODE_STATE_VALID;
    gGMData.nodes[NODE_PORT_KIRIS].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
    gGMData.units[0].location = NODE_PORT_KIRIS;
}

void GradoCh08_SelectPendingSaltroad(u16 choice)
{
    if (choice >= GRADO_SALTROAD_SUPPRESS && choice <= GRADO_SALTROAD_AUTONOMY)
        sGradoCh08PendingSaltroad = choice;
    else
        sGradoCh08PendingSaltroad = GRADO_SALTROAD_UNSET;
    gEventSlots[EVT_SLOT_C] = sGradoCh08PendingSaltroad;
}

u16 GradoCh08_GetPendingSaltroad(void)
{
    return sGradoCh08PendingSaltroad;
}

int GradoCh08_ConfirmPendingSaltroad(int confirmed)
{
    if (confirmed
        && sGradoCh08PendingSaltroad >= GRADO_SALTROAD_SUPPRESS
        && sGradoCh08PendingSaltroad <= GRADO_SALTROAD_AUTONOMY)
    {
        u16 chosen = sGradoCh08PendingSaltroad;
        sGradoCh08PendingSaltroad = GRADO_SALTROAD_UNSET;
        GradoCh08_ApplySaltroadChoice(chosen);
        gEventSlots[EVT_SLOT_C] = 1;
        return TRUE;
    }

    /* Cancellation leaves campaign state untouched and returns to the 3-way choice. */
    sGradoCh08PendingSaltroad = GRADO_SALTROAD_UNSET;
    gEventSlots[EVT_SLOT_C] = 0;
    return FALSE;
}

static u8 GradoCh08_SelectSuppress(struct MenuProc * m, struct MenuItemProc * it)
{
    (void)m;
    (void)it;
    GradoCh08_SelectPendingSaltroad(GRADO_SALTROAD_SUPPRESS);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

static u8 GradoCh08_SelectConcede(struct MenuProc * m, struct MenuItemProc * it)
{
    (void)m;
    (void)it;
    GradoCh08_SelectPendingSaltroad(GRADO_SALTROAD_CONCEDE);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

static u8 GradoCh08_SelectAutonomy(struct MenuProc * m, struct MenuItemProc * it)
{
    (void)m;
    (void)it;
    GradoCh08_SelectPendingSaltroad(GRADO_SALTROAD_AUTONOMY);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

static u8 GradoCh08_BlockB(struct MenuProc * m, struct MenuItemProc * it)
{
    (void)m;
    (void)it;
    return MENU_ACT_SND6B;
}

static u8 GradoCh08_ConfirmYes(struct MenuProc * m, struct MenuItemProc * it)
{
    (void)m;
    (void)it;
    GradoCh08_ConfirmPendingSaltroad(TRUE);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6A | MENU_ACT_CLEAR;
}

static u8 GradoCh08_ConfirmNo(struct MenuProc * m, struct MenuItemProc * it)
{
    (void)m;
    (void)it;
    GradoCh08_ConfirmPendingSaltroad(FALSE);
    return MENU_ACT_SKIPCURSOR | MENU_ACT_END | MENU_ACT_SND6B | MENU_ACT_CLEAR;
}

static CONST_DATA struct MenuItemDef sGradoCh08SaltroadMenuItems[] = {
    { "", GRADO_MSG_CHOICE_CH08_SALTROAD_SUPPRESS_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh08_SelectSuppress, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH08_SALTROAD_CONCEDE_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh08_SelectConcede, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH08_SALTROAD_AUTONOMY_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh08_SelectAutonomy, NULL, NULL, NULL },
    MenuItemsEnd
};

static CONST_DATA struct MenuDef sGradoCh08SaltroadMenuDef = {
    .rect = { 6, 4, 18, 0 },
    .style = 1,
    .menuItems = sGradoCh08SaltroadMenuItems,
    .onBPress = GradoCh08_BlockB,
};

static CONST_DATA struct MenuItemDef sGradoCh08ConfirmMenuItems[] = {
    { "", GRADO_MSG_CHOICE_CONFIRM_YES, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh08_ConfirmYes, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CONFIRM_NO, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh08_ConfirmNo, NULL, NULL, NULL },
    MenuItemsEnd
};

static CONST_DATA struct MenuDef sGradoCh08ConfirmMenuDef = {
    .rect = { 10, 6, 10, 0 },
    .style = 1,
    .menuItems = sGradoCh08ConfirmMenuItems,
    .onBPress = GradoCh08_ConfirmNo,
};

static void GradoCh08_EnsureDisplayVisible(void)
{
    SetDispEnable(1, 1, 1, 1, 1);
    SetBlendConfig(0, 0, 0, 0);
}

static void GradoCh08_StartSaltroadMenu(ProcPtr proc)
{
    sGradoCh08PendingSaltroad = GRADO_SALTROAD_UNSET;
    StartMenu(&sGradoCh08SaltroadMenuDef, proc);
}

static void GradoCh08_StartSaltroadConfirmMenu(ProcPtr proc)
{
    StartMenu(&sGradoCh08ConfirmMenuDef, proc);
}

static void GradoCh08_SlotCPendingSaltroad(void)
{
    gEventSlots[EVT_SLOT_C] = sGradoCh08PendingSaltroad;
}

static void GradoCh08_EnsureSaltroadResolved(void)
{
    u16 choice = GRADO_SALTROAD_UNSET;

    if (GradoState_ReadSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH08, &choice)
            != GRADO_STATE_VALUE_VALID
        || choice == GRADO_SALTROAD_UNSET)
    {
        GradoCh08_ApplySaltroadChoice(GRADO_SALTROAD_CONCEDE);
    }
    else
    {
        gEventSlots[EVT_SLOT_C] = choice;
    }
}

static void GradoCh08_SpawnT4(void) { GradoCh08_SpawnReinforceWave(4); }

/*
 * Authentic FE8 desert hidden-treasure discovery (matching Ch15 Scorched Sand's
 * EventScr_GiveTreasureToLuckyDog):
 *   - Only FACTION_BLUE non-Phantom active units can discover buried items.
 *   - Thief / Rogue (CA_THIEF) units find hidden sand treasures at 100%.
 *   - All other player units roll NextRN_100() < luck (Luck%).
 *   - On miss or non-player unit, ClearFlag(flag) re-arms the AREA trigger for future turns.
 */
int GradoCh08_TryFindDesertTreasure(u16 flag)
{
    int luck;

    if (gActiveUnit == NULL || UNIT_FACTION(gActiveUnit) != FACTION_BLUE
        || (gActiveUnit->state & US_DEAD) != 0 || gActiveUnit->curHP <= 0
        || gActiveUnit->pClassData == NULL
        || gActiveUnit->pClassData->number == CLASS_PHANTOM)
    {
        ClearFlag(flag);
        gEventSlots[EVT_SLOT_C] = 0;
        return FALSE;
    }

    luck = GetUnitLuck(gActiveUnit);
    if (luck < 0)
        luck = 0;

    if ((UNIT_CATTRIBUTES(gActiveUnit) & CA_THIEF) != 0
        || gActiveUnit->pClassData->number == CLASS_THIEF
        || gActiveUnit->pClassData->number == CLASS_ROGUE
        || NextRN_100() < luck)
    {
        gEventSlots[EVT_SLOT_C] = 1;
        return TRUE;
    }

    ClearFlag(flag);
    gEventSlots[EVT_SLOT_C] = 0;
    return FALSE;
}

static void GradoCh08_CheckDesertTreasure1(void) { GradoCh08_TryFindDesertTreasure(EVFLAG_TMP(26)); }
static void GradoCh08_CheckDesertTreasure2(void) { GradoCh08_TryFindDesertTreasure(EVFLAG_TMP(27)); }
static void GradoCh08_CheckDesertTreasure3(void) { GradoCh08_TryFindDesertTreasure(EVFLAG_TMP(28)); }
static void GradoCh08_CheckDesertTreasure4(void) { GradoCh08_TryFindDesertTreasure(EVFLAG_TMP(29)); }
static void GradoCh08_CheckDesertTreasure5(void) { GradoCh08_TryFindDesertTreasure(EVFLAG_TMP(30)); }

static CONST_DATA EventScr EventScr_GradoCh08_Opening[] = {
    MUSC(SONG_TENSION)
    ASMC(GradoCh08_InitOpeningBase)
    REMOVEPORTRAITS
    BACG(BG_STREAM)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_OPEN_01_NARRATION)
    TEXTEND
    REMA
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_OPEN_01_TALK)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    FADU(16)
    MUSS(SONG_COMRADES)
    STAL(33)
    LOAD1(0x0, sGradoCh08MercJoin)
    ENUN
    ASMC(GradoCh08_FinalizeMercJoin)
    SVAL(EVT_SLOT_2, GRADO_CHAR_GERIK)
    ASMC(Grado_SlotCIsUnitVisibleOnMap)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    CAMERA_CAHR(GRADO_CHAR_GERIK)
    CUMO_CHAR(GRADO_CHAR_GERIK)
    STAL(45)
    CURE
LABEL(0x30)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_JOIN_MERCS)
    TEXTEND
    REMA
    MURE(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_UI_NOTICE_CH08_JOIN_MERCS)
    TEXTEND
    REMA
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_OPEN_TREASURE_HINT)
    TEXTEND
    REMA
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh08_InitOpeningState)
    FADU(16)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh08_TalkHalric[] = {
    MUSS(SONG_COMRADES)
    STAL(33)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_TALK_HALRIC)
    TEXTEND
    REMA
    ASMC(GradoCh08_RecruitHalric)
    MURE(0x2)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh08_VisitVillage[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_VILLAGE)
    TEXTEND
    REMA
    ASMC(GradoCh08_ClaimVillageGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh08_OpenChest[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_CHEST)
    TEXTEND
    REMA
    ASMC(GradoCh08_ClaimChestGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

/* Non-lethal Krahl defeat event bound in gDefeatTalkList so Krahl always survives to CH-11!
 * Unit removal is deferred to post-combat AFEV so BattleApplyGameStateUpdates stays crash-free. */
CONST_DATA EventScr EventScr_GradoCh08_KrahlWithdraw[] = {
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_KRAHL_WITHDRAW)
    TEXTEND
    REMA
    ASMC(GradoCh08_MarkKrahlWithdrawing)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh08_CleanupKrahl[] = {
    ASMC(GradoCh08_WithdrawKrahl)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh08_Turn3[] = {
    ASMC(GradoCh08_RecordOmenFlag)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_OMEN_LEDGER)
    TEXTEND
    REMA
    ASMC(GradoCh08_SlotCCanWarnTurn4)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh08_RecordReinforceWarn)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_REINFORCE_WARN)
    TEXTEND
    REMA
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh08_Turn4[] = { ASMC(GradoCh08_SpawnT4) EVBIT_T(7) ENDA };

static CONST_DATA EventScr EventScr_GradoCh08_Ending[] = {
    MUSC(SONG_VICTORY)
    ASMC(GradoCh08_SeizeTaxPostForEvent)
    BEQ(0x10, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_TAXPOST)
    TEXTEND
    REMA
    SVAL(EVT_SLOT_3, GRADO_CH08_TAXPOST_GOLD)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
    SVAL(EVT_SLOT_3, ITEM_MASTERSEAL)
    GIVEITEMTO(GRADO_CHAR_AMELIA)
LABEL(0x10)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_TOWN)
    FADU(16)
    ASMC(GradoCh08_SlotCHalricAlive)
    BEQ(0x11, EVT_SLOT_C, EVT_SLOT_0)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_CHOICE_SALTROAD_PROMPT)
    TEXTEND
    REMA
    GOTO(0x12)
LABEL(0x11)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_CHOICE_SALTROAD_PROMPT_NO_HALRIC)
    TEXTEND
    REMA
LABEL(0x12)
    /* Place CHOICE-SALTROAD after skip boundary; restore display if START skipped
     * exposition, then lock no-skip (EVBIT_MODIFY(0x1)) across choice, confirm
     * prompt, and Yes/No confirm/back loop so START can never hide menus. */
    EVBIT_MODIFY(0x1)
    EVBIT_F(2)
    CHECK_EVBIT(8)
    BEQ(0x21, EVT_SLOT_C, EVT_SLOT_0)
    FADU(16)
LABEL(0x21)
    ASMC(GradoCh08_EnsureDisplayVisible)
LABEL(0x20)
    ASMC(GradoCh08_StartSaltroadMenu)
    ASMC(GradoCh08_SlotCPendingSaltroad)
    SVAL(EVT_SLOT_1, GRADO_SALTROAD_SUPPRESS)
    BNE(0x22, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_CHOICE_CH08_SALTROAD_SUPPRESS_CONFIRM)
    TEXTEND
    REMA
    GOTO(0x24)
LABEL(0x22)
    SVAL(EVT_SLOT_1, GRADO_SALTROAD_AUTONOMY)
    BNE(0x23, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_CHOICE_CH08_SALTROAD_AUTONOMY_CONFIRM)
    TEXTEND
    REMA
    GOTO(0x24)
LABEL(0x23)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_CHOICE_CH08_SALTROAD_CONCEDE_CONFIRM)
    TEXTEND
    REMA
LABEL(0x24)
    ASMC(GradoCh08_StartSaltroadConfirmMenu)
    BEQ(0x20, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh08_EnsureSaltroadResolved)
    EVBIT_MODIFY(0x0)
    SVAL(EVT_SLOT_1, GRADO_SALTROAD_SUPPRESS)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_CHOICE_SALTROAD_SUPPRESS)
    TEXTEND
    REMA
    GOTO(0x3)
LABEL(0x1)
    SVAL(EVT_SLOT_1, GRADO_SALTROAD_AUTONOMY)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_CHOICE_SALTROAD_AUTONOMY)
    TEXTEND
    REMA
    GOTO(0x3)
LABEL(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_CHOICE_SALTROAD_CONCEDE)
    TEXTEND
    REMA
LABEL(0x3)
    ASMC(GradoCh08_RecordClear)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH08_END_01)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    MNC2(CHAPTER_E_9)
    ENDA
};

static CONST_DATA EventListScr sGradoCh08TurnEvents[] = {
    TURN(0, EventScr_GradoCh08_Turn3, 3, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh08_Turn4, 4, 0, FACTION_RED)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh08CharEvents[] = {
    CHAR(EVFLAG_TMP(20), EventScr_GradoCh08_TalkHalric, 0, GRADO_CHAR_HALRIC)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh08LocationEvents[] = {
    Seize(15, 6)
    Village(EVFLAG_TMP(21), EventScr_GradoCh08_VisitVillage, 10, 12)
    House(EVFLAG_TMP(23), EventScr_GradoCh08_OpenChest, 18, 5)
    Armory(sGradoCh08ArmoryItems, 5, 13)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh08Empty[] = { END_MAIN };

static CONST_DATA EventScr EventScr_GradoCh08_DesertTreasure1[] = {
    ASMC(GradoCh08_CheckDesertTreasure1)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_3, ITEM_SWORD_KILLER)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh08_DesertTreasure2[] = {
    ASMC(GradoCh08_CheckDesertTreasure2)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_3, ITEM_BOOSTER_SPD)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh08_DesertTreasure3[] = {
    ASMC(GradoCh08_CheckDesertTreasure3)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_3, ITEM_ANIMA_ELFIRE)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh08_DesertTreasure4[] = {
    ASMC(GradoCh08_CheckDesertTreasure4)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_3, ITEM_BOOSTER_DEF)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh08_DesertTreasure5[] = {
    ASMC(GradoCh08_CheckDesertTreasure5)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_3, ITEM_STAFF_PHYSIC)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventListScr sGradoCh08MiscEvents[] = {
    AFEV(EVFLAG_TMP(25), EventScr_GradoCh08_CleanupKrahl, EVFLAG_TMP(24))
    AREA(EVFLAG_TMP(26), EventScr_GradoCh08_DesertTreasure1, 2, 0, 4, 4)
    AREA(EVFLAG_TMP(27), EventScr_GradoCh08_DesertTreasure2, 8, 3, 10, 4)
    AREA(EVFLAG_TMP(28), EventScr_GradoCh08_DesertTreasure3, 18, 0, 20, 4)
    AREA(EVFLAG_TMP(29), EventScr_GradoCh08_DesertTreasure4, 2, 7, 3, 9)
    AREA(EVFLAG_TMP(30), EventScr_GradoCh08_DesertTreasure5, 18, 13, 20, 15)
    CauseGameOverIfLordDies
    END_MAIN
};

static CONST_DATA u8 sGradoCh08Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh08Events = {
    .turnBasedEvents = sGradoCh08TurnEvents,
    .characterBasedEvents = sGradoCh08CharEvents,
    .locationBasedEvents = sGradoCh08LocationEvents,
    .miscBasedEvents = sGradoCh08MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh08Empty,
    .specialEventsWhenDestSelected = sGradoCh08Empty,
    .specialEventsAfterUnitMoved = sGradoCh08Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh08Traps,
    .extraTrapsInHard = sGradoCh08Traps,
    .playerUnitsInNormal = sGradoCh08PlayerDeploySlots,
    .playerUnitsInHard = sGradoCh08PlayerDeploySlots,
    .beginningSceneEvents = EventScr_GradoCh08_Opening,
    .endingSceneEvents = EventScr_GradoCh08_Ending,
};
