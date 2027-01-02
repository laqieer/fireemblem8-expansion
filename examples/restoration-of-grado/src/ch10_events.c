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

static EWRAM_DATA u16 sGradoCh10PendingTruth = GRADO_TRUTH_UNSET;

static const struct UnitDefinition sGradoCh10DeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 10,  .yPosition = 7 },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 9,  .yPosition = 2 },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 11,  .yPosition = 2 },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 9,  .xPosition = 10,  .yPosition = 3 },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 8,  .yPosition = 2 },
    { .charIndex = GRADO_CHAR_ELNA,    .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 9,  .xPosition = 12, .yPosition = 2 },
    { .charIndex = GRADO_CHAR_ARTUR,   .classIndex = CLASS_MONK,         .allegiance = FACTION_ID_BLUE, .level = 10, .xPosition = 9,  .yPosition = 3 },
    { .charIndex = GRADO_CHAR_ODO,     .classIndex = CLASS_ARMOR_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 9,  .xPosition = 11,  .yPosition = 3 },
    { .charIndex = GRADO_CHAR_GERIK,   .classIndex = CLASS_MERCENARY,    .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 8,  .yPosition = 3 },
    { 0 },
};

static const struct UnitDefinition sGradoCh10FallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 10, .yPosition = 7, .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_KNOLL,  .classIndex = CLASS_SHAMAN,  .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 9, .yPosition = 2, .items = { ITEM_DARK_FLUX, ITEM_VULNERARY } },
    { 0 },
};

static const struct UnitDefinition sGradoCh10Witnesses[] = {
    { .charIndex = GRADO_CHAR_CH10_WITNESS, .classIndex = CLASS_CIVILIAN_M1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 7,  .yPosition = 3, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_WITNESS, .classIndex = CLASS_CIVILIAN_F1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 13, .yPosition = 3, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_WITNESS, .classIndex = CLASS_CIVILIAN_M2, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 10,  .yPosition = 4, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh10Enemies[] = {
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_MYRMIDON,  .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 2,  .yPosition = 12, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_SHAMAN,    .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 16, .yPosition = 12, .items = { ITEM_DARK_FLUX }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_WEISS,         .classIndex = CLASS_DRUID,     .allegiance = FACTION_ID_RED, .level = 5,  .xPosition = 10, .yPosition = 13, .items = { ITEM_DARK_FLUX, ITEM_STAFF_SLEEP }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_MERCENARY, .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 4,  .yPosition = 12, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_SOLDIER,   .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 8,  .yPosition = 12, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_FIGHTER,   .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 12, .yPosition = 12, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_ARCHER,    .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 18, .yPosition = 12, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_MAGE,      .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 3,  .yPosition = 14, .items = { ITEM_ANIMA_FIRE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_SHAMAN,    .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 19, .yPosition = 14, .items = { ITEM_DARK_FLUX }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_MYRMIDON,  .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 8,  .yPosition = 14, .items = { ITEM_SWORD_IRON }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_MERCENARY, .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 12, .yPosition = 14, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_ARCHER,    .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 10, .yPosition = 14, .items = { ITEM_BOW_IRON }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh10HardExtra[] = {
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_MYRMIDON,  .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 5,  .yPosition = 14, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH10_ASSASSIN, .classIndex = CLASS_SHAMAN,    .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 16, .yPosition = 14, .items = { ITEM_DARK_FLUX }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

void GradoCh10_InitOpeningState(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh10FallbackPlayer);
    if (GetUnitFromCharId(GRADO_CHAR_CH10_WITNESS) == NULL)
        Grado_LoadUnitsSafe(sGradoCh10Witnesses);
    if (GetUnitFromCharId(GRADO_CHAR_WEISS) == NULL)
    {
        GradoM4_LoadEnemyUnits(sGradoCh10Enemies, GRADO_CHAPTER_CH10);
        if (Grado_IsHardMode())
            GradoM4_LoadEnemyUnits(sGradoCh10HardExtra, GRADO_CHAPTER_CH10);
    }
    gPlaySt.xCursor = 10;
    gPlaySt.yCursor = 7;
    SetCursorMapPosition(10, 7);
    Grado_RefreshMapUnits();
}

void GradoCh10_OpenChestRing(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH10_CHEST, GRADO_CHAPTER_CH10, 1);
}

static int GradoCh10_ClaimChestGoldCore(void)
{
    if (!CheckFlag(EVFLAG_TMP(26)))
    {
        SetFlag(EVFLAG_TMP(26));
        return 1500;
    }
    return 0;
}

static void GradoCh10_ClaimChestGold(void)
{
    int gold = GradoCh10_ClaimChestGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh10_OpenChestGold(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh10_ClaimChestGoldCore();
}

void GradoCh10_NamePhantom(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH10_PHANTOM_NAMED, GRADO_CHAPTER_CH10, 1);
}

/* Mark Weiss withdrawal during combat WITHOUT nulling pClassData; actual ClearUnit runs post-combat via AFEV. */
void GradoCh10_MarkWeissWithdraw(void)
{
    SetFlag(EVFLAG_TMP(19));
    GradoState_WriteSymbol(GRADO_FLAG_CH10_WEISS_GONE, GRADO_CHAPTER_CH10, 1);
}

void GradoCh10_WithdrawWeiss(void)
{
    struct Unit * w = GetUnitFromCharId(GRADO_CHAR_WEISS);
    if (w != NULL && !BattleEventEngineExists())
    {
        ClearUnit(w);
        Grado_RefreshMapUnits();
    }
    SetFlag(EVFLAG_TMP(19));
    GradoState_WriteSymbol(GRADO_FLAG_CH10_WEISS_GONE, GRADO_CHAPTER_CH10, 1);
}

int GradoCh10_CountAliveWitnesses(void)
{
    int i, count = 0;
    for (i = FACTION_GREEN + 1; i < FACTION_RED; i++)
    {
        struct Unit * u = GetUnit(i);
        if (UNIT_IS_VALID(u) && !(u->state & US_DEAD) && u->pCharacterData->number == GRADO_CHAR_CH10_WITNESS)
            count++;
    }
    return count;
}

/* Per DOC-CH10:
 *   - All 3 witnesses dead -> trial collapses, forces GRADO_TRUTH_SEALED (no Game Over / no soft-lock).
 *   - Knoll retired -> degrades unset choice to coarser SEALED default; preserves idempotency once written. */
void GradoCh10_ApplyTruthChoice(u16 choice)
{
    u16 existing = GRADO_TRUTH_UNSET;
    u16 knollRet = 0;
    int witnesses = GradoCh10_CountAliveWitnesses();

    if (GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, &existing)
        == GRADO_STATE_VALUE_VALID && existing != GRADO_TRUTH_UNSET)
    {
        gEventSlots[EVT_SLOT_C] = existing;
        return;
    }

    GradoState_ReadSymbol(GRADO_STATE_RETREAT_KNOLL, GRADO_CHAPTER_CH10, &knollRet);
    if (witnesses == 0)
        choice = GRADO_TRUTH_SEALED;
    else if (choice < GRADO_TRUTH_FULL || choice > GRADO_TRUTH_SEALED)
        choice = (knollRet != 0) ? GRADO_TRUTH_SEALED : GRADO_TRUTH_LIMITED;

    GradoState_WriteSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, choice);
    GradoState_WriteSymbol(GRADO_FLAG_CH10_WITNESS_SAFE, GRADO_CHAPTER_CH10, (u16)(witnesses > 3 ? 3 : witnesses));
    gEventSlots[EVT_SLOT_C] = choice;
}

static int GradoCh10_RecordClearCore(int payGoldNow)
{
    u16 existing = GRADO_TRUTH_UNSET;
    u16 alreadyClear = 0;
    int gold = 0;

    if (!CheckFlag(EVFLAG_TMP(19)))
        GradoCh10_WithdrawWeiss();
    if (GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, &existing)
        != GRADO_STATE_VALUE_VALID || existing == GRADO_TRUTH_UNSET)
        GradoCh10_ApplyTruthChoice(GRADO_TRUTH_LIMITED);
    if (GradoState_ReadSymbol(GRADO_FLAG_CH10_CLEAR, GRADO_CHAPTER_CH10, &alreadyClear)
        != GRADO_STATE_VALUE_VALID || alreadyClear == 0)
    {
        gold = 500;
        if (payGoldNow)
            gPlaySt.partyGoldAmount += (u32)gold;
        GradoState_WriteSymbol(GRADO_FLAG_CH10_CLEAR, GRADO_CHAPTER_CH10, 1);
    }
    return gold;
}

static void GradoCh10_RecordClearForEvent(void)
{
    int gold = GradoCh10_RecordClearCore(FALSE);

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh10_RecordClear(void)
{
    (void)GradoCh10_RecordClearCore(TRUE);
}

void GradoCh10_SelectPendingTruth(u16 choice)
{
    if (choice >= GRADO_TRUTH_FULL && choice <= GRADO_TRUTH_SEALED)
        sGradoCh10PendingTruth = choice;
    else
        sGradoCh10PendingTruth = GRADO_TRUTH_UNSET;
    gEventSlots[EVT_SLOT_C] = sGradoCh10PendingTruth;
}

int GradoCh10_ConfirmPendingTruth(int confirmed)
{
    if (confirmed && sGradoCh10PendingTruth >= GRADO_TRUTH_FULL && sGradoCh10PendingTruth <= GRADO_TRUTH_SEALED)
    {
        u16 chosen = sGradoCh10PendingTruth;
        sGradoCh10PendingTruth = GRADO_TRUTH_UNSET;
        GradoCh10_ApplyTruthChoice(chosen);
        gEventSlots[EVT_SLOT_C] = 1;
        return TRUE;
    }
    sGradoCh10PendingTruth = GRADO_TRUTH_UNSET;
    gEventSlots[EVT_SLOT_C] = 0;
    return FALSE;
}

static u8 GradoCh10_SelFull(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh10_SelectPendingTruth(GRADO_TRUTH_FULL);    return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh10_SelLim(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh10_SelectPendingTruth(GRADO_TRUTH_LIMITED); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh10_SelSeal(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh10_SelectPendingTruth(GRADO_TRUTH_SEALED);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh10_BlockB(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; return MENU_ACT_SND6B; }
static u8 GradoCh10_ConfYes(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh10_ConfirmPendingTruth(TRUE);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh10_ConfNo(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh10_ConfirmPendingTruth(FALSE); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6B | MENU_ACT_END; }

static CONST_DATA struct MenuItemDef sGradoCh10TruthItems[] = {
    { "", GRADO_MSG_CHOICE_CH10_TRUTH_FULL_LABEL,    0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh10_SelFull, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH10_TRUTH_LIMITED_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh10_SelLim,  NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH10_TRUTH_SEALED_LABEL,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh10_SelSeal, NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh10TruthMenuDef = { .rect = { 6, 4, 18, 0 }, .style = 1, .menuItems = sGradoCh10TruthItems, .onBPress = GradoCh10_BlockB };

static CONST_DATA struct MenuItemDef sGradoCh10ConfirmItems[] = {
    { "", GRADO_MSG_CHOICE_CONFIRM_YES, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh10_ConfYes, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CONFIRM_NO,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh10_ConfNo,  NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh10ConfirmMenuDef = { .rect = { 10, 6, 10, 0 }, .style = 1, .menuItems = sGradoCh10ConfirmItems, .onBPress = GradoCh10_ConfNo };

static void GradoCh10_EnsureDisplayVisible(void) { SetDispEnable(1, 1, 1, 1, 1); SetBlendConfig(0, 0, 0, 0); }
static void GradoCh10_StartTruthMenu(ProcPtr proc) { sGradoCh10PendingTruth = GRADO_TRUTH_UNSET; StartMenu(&sGradoCh10TruthMenuDef, proc); }
static void GradoCh10_StartConfirmMenu(ProcPtr proc) { StartMenu(&sGradoCh10ConfirmMenuDef, proc); }
static void GradoCh10_SlotCAliveWitnesses(void) { gEventSlots[EVT_SLOT_C] = (u32)GradoCh10_CountAliveWitnesses(); }
static void GradoCh10_SlotCPendingTruth(void) { gEventSlots[EVT_SLOT_C] = sGradoCh10PendingTruth; }
static void GradoCh10_ForceSealedCollapse(void) { GradoCh10_ApplyTruthChoice(GRADO_TRUTH_SEALED); }
static void GradoCh10_ReadCommittedTruth(void)
{
    u16 cur = GRADO_TRUTH_LIMITED;
    GradoState_ReadSymbol(GRADO_STATE_TRUTH, GRADO_CHAPTER_CH10, &cur);
    gEventSlots[EVT_SLOT_C] = cur;
}

static CONST_DATA EventScr EventScr_GradoCh10_Opening[] = {
    MUSC(SONG_SOLVE_THE_RIDDLE)
    ASMC(GradoCh10_InitOpeningState)
    REMOVEPORTRAITS
    BACG(GRADO_BG_COUNCIL_HALL)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH10_OPEN_01_NARRATION) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH10_OPEN_01_TALK) TEXTEND REMA
    FADI(16)
    CLEAN
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh10_InitOpeningState)
    FADU(16)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh10_ChestRing[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH10_CHEST_RING) TEXTEND REMA
    ASMC(GradoCh10_OpenChestRing)
    SVAL(EVT_SLOT_3, ITEM_GUIDINGRING)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh10_ChestGold[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH10_CHEST_GOLD) TEXTEND REMA
    ASMC(GradoCh10_ClaimChestGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh10_WeissWithdraw[] = {
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH10_WEISS_WITHDRAW) TEXTEND REMA
    ASMC(GradoCh10_MarkWeissWithdraw)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh10_CleanupWeiss[] = {
    ASMC(GradoCh10_WithdrawWeiss)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh10_Turn4Phantom[] = {
    ASMC(GradoCh10_NamePhantom)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH10_PHANTOM_NAMED) TEXTEND REMA
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh10_Ending[] = {
    MUSC(SONG_INTO_THE_SHADOW_OF_VICTORY)
    FADI(16)
    REMOVEPORTRAITS
    BACG(GRADO_BG_COUNCIL_HALL)
    FADU(16)
    ASMC(GradoCh10_SlotCAliveWitnesses)
    BNE(0x14, EVT_SLOT_C, EVT_SLOT_0)
    /* All 3 witnesses lost: skip the 3-way choice menu and explicitly commit forced SEALED. */
    EVBIT_MODIFY(0x1)
    EVBIT_F(2)
    CHECK_EVBIT(8)
    BEQ(0x16, EVT_SLOT_C, EVT_SLOT_0)
    FADU(16)
LABEL(0x16)
    ASMC(GradoCh10_EnsureDisplayVisible)
    ASMC(GradoCh10_ForceSealedCollapse)
    EVBIT_MODIFY(0x0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH10_CHOICE_TRUTH_SEALED) TEXTEND REMA
    GOTO(0x3)
LABEL(0x14)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH10_CHOICE_TRUTH_PROMPT) TEXTEND REMA
    /* Lock no-skip (EVBIT_MODIFY(0x1)) across choice, confirmation text, and Yes/No loop (ch02 pattern). */
    EVBIT_MODIFY(0x1)
    EVBIT_F(2)
    CHECK_EVBIT(8)
    BEQ(0x11, EVT_SLOT_C, EVT_SLOT_0)
    FADU(16)
LABEL(0x11)
    ASMC(GradoCh10_EnsureDisplayVisible)
LABEL(0x10)
    ASMC(GradoCh10_StartTruthMenu)
    ASMC(GradoCh10_SlotCPendingTruth)
    SVAL(EVT_SLOT_1, GRADO_TRUTH_FULL)
    BNE(0x12, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_CHOICE_CH10_TRUTH_FULL_CONFIRM) TEXTEND REMA
    GOTO(0x13)
LABEL(0x12)
    SVAL(EVT_SLOT_1, GRADO_TRUTH_SEALED)
    BNE(0x15, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_CHOICE_CH10_TRUTH_SEALED_CONFIRM) TEXTEND REMA
    GOTO(0x13)
LABEL(0x15)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_CHOICE_CH10_TRUTH_LIMITED_CONFIRM) TEXTEND REMA
LABEL(0x13)
    ASMC(GradoCh10_StartConfirmMenu)
    BEQ(0x10, EVT_SLOT_C, EVT_SLOT_0)
    ASMC(GradoCh10_ReadCommittedTruth)
    EVBIT_MODIFY(0x0)
    SVAL(EVT_SLOT_1, GRADO_TRUTH_FULL)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH10_CHOICE_TRUTH_FULL) TEXTEND REMA
    GOTO(0x3)
LABEL(0x1)
    SVAL(EVT_SLOT_1, GRADO_TRUTH_SEALED)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH10_CHOICE_TRUTH_SEALED) TEXTEND REMA
    GOTO(0x3)
LABEL(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH10_CHOICE_TRUTH_LIMITED) TEXTEND REMA
LABEL(0x3)
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh10_RecordClearForEvent)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x30)
    MNC2(GRADO_CHAPTER_CH11)
    ENDA
};

static CONST_DATA EventListScr sGradoCh10TurnEvents[] = {
    TURN(0, EventScr_GradoCh10_Turn4Phantom, 4, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh10_Ending, 10, 0, FACTION_BLUE)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh10Empty[] = { END_MAIN };
static CONST_DATA EventListScr sGradoCh10LocationEvents[] = {
    LOCA(EVFLAG_TMP(24), EventScr_GradoCh10_ChestRing, 2, 1, TILE_COMMAND_CHEST)
    LOCA(EVFLAG_TMP(25), EventScr_GradoCh10_ChestGold, 16, 1, TILE_COMMAND_CHEST)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh10MiscEvents[] = {
    AFEV(EVFLAG_TMP(27), EventScr_GradoCh10_CleanupWeiss, EVFLAG_TMP(19))
    DefeatAll(EventScr_GradoCh10_Ending)
    CauseGameOverIfLordDies
    END_MAIN
};
static CONST_DATA u8 sGradoCh10Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh10Events = {
    .turnBasedEvents = sGradoCh10TurnEvents,
    .characterBasedEvents = sGradoCh10Empty,
    .locationBasedEvents = sGradoCh10LocationEvents,
    .miscBasedEvents = sGradoCh10MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh10Empty,
    .specialEventsWhenDestSelected = sGradoCh10Empty,
    .specialEventsAfterUnitMoved = sGradoCh10Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh10Traps,
    .extraTrapsInHard = sGradoCh10Traps,
    .playerUnitsInNormal = sGradoCh10DeploySlots,
    .playerUnitsInHard = sGradoCh10DeploySlots,
    .beginningSceneEvents = EventScr_GradoCh10_Opening,
    .endingSceneEvents = EventScr_GradoCh10_Ending,
};
