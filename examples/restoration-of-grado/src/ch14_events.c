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

static EWRAM_DATA u16 sGradoCh14PendingVillage = GRADO_VILLAGE_UNSET;

static const struct UnitDefinition sGradoCh14DeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 15, .xPosition = 2, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_REVA,    .classIndex = CLASS_ARCHER_F,     .allegiance = FACTION_ID_BLUE, .level = 13, .xPosition = 3, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 2, .yPosition = 5 },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 13, .xPosition = 3, .yPosition = 5 },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 2, .yPosition = 9 },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 15, .xPosition = 3, .yPosition = 9 },
    { .charIndex = GRADO_CHAR_TANA,    .classIndex = CLASS_FALCON_KNIGHT,.allegiance = FACTION_ID_BLUE, .level = 4,  .xPosition = 4, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_SALEH,   .classIndex = CLASS_SAGE,         .allegiance = FACTION_ID_BLUE, .level = 5,  .xPosition = 4, .yPosition = 9 },
    { .charIndex = GRADO_CHAR_GERIK,   .classIndex = CLASS_MERCENARY,    .allegiance = FACTION_ID_BLUE, .level = 15, .xPosition = 1, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_ELNA,    .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 11, .xPosition = 1, .yPosition = 5 },
    { 0 },
};

static const struct UnitDefinition sGradoCh14FallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 15, .xPosition = 2, .yPosition = 8, .items = { ITEM_LANCE_SILVER, ITEM_VULNERARY } },
    { 0 },
};

static const struct UnitDefinition sGradoCh14Civilians[] = {
    { .charIndex = GRADO_CHAR_CH14_ELWIN,       .classIndex = CLASS_CIVILIAN_M1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 7,  .yPosition = 13, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_VILLAGE_REP, .classIndex = CLASS_CIVILIAN_F1, .allegiance = FACTION_ID_GREEN, .level = 1, .xPosition = 12,  .yPosition = 13, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh14Enemies[] = {
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_CAVALIER,     .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 19, .yPosition = 1, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_SWORDMASTER,  .allegiance = FACTION_ID_RED, .level = 4,  .autolevel = TRUE, .xPosition = 19, .yPosition = 3, .items = { ITEM_SWORD_KILLER }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_BOSS_CH14_VOSK,      .classIndex = CLASS_PALADIN,      .allegiance = FACTION_ID_RED, .level = 8,  .xPosition = 22, .yPosition = 2, .itemDrop = TRUE, .items = { ITEM_LANCE_SILVER, ITEM_SWORD_STEEL }, .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_SOLDIER,      .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 11, .yPosition = 6, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_FIGHTER,      .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 12, .yPosition = 4, .items = { ITEM_AXE_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_ARCHER,       .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 14, .yPosition = 3, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_MERCENARY,    .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 14, .yPosition = 7, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_MAGE,         .allegiance = FACTION_ID_RED, .level = 14, .autolevel = TRUE, .xPosition = 15, .yPosition = 5, .items = { ITEM_ANIMA_ELFIRE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_CAVALIER,     .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 16, .yPosition = 2, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_ARMOR_KNIGHT, .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 17, .yPosition = 6, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_MYRMIDON,     .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 19, .yPosition = 8, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_ARCHER,       .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 20, .yPosition = 6, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_HERO,         .allegiance = FACTION_ID_RED, .level = 3,  .autolevel = TRUE, .xPosition = 22, .yPosition = 6, .items = { ITEM_SWORD_SILVER }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_SNIPER,       .allegiance = FACTION_ID_RED, .level = 3,  .autolevel = TRUE, .xPosition = 21, .yPosition = 1, .items = { ITEM_BOW_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh14HardExtra[] = {
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_PALADIN,      .allegiance = FACTION_ID_RED, .level = 4,  .autolevel = TRUE, .xPosition = 17, .yPosition = 3, .items = { ITEM_LANCE_STEEL }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_SAGE,         .allegiance = FACTION_ID_RED, .level = 3,  .autolevel = TRUE, .xPosition = 23, .yPosition = 3, .items = { ITEM_ANIMA_ELFIRE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh14HostileExtra[] = {
    { .charIndex = GRADO_CHAR_CH14_RESTORATIONIST, .classIndex = CLASS_MYRMIDON, .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 22, .yPosition = 9, .items = { ITEM_SWORD_STEEL }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { 0 },
};

static const u16 sGradoCh14ArmoryItems[] = {
    ITEM_SWORD_STEEL, ITEM_LANCE_STEEL, ITEM_AXE_STEEL, ITEM_BOW_STEEL,
    ITEM_SWORD_KILLER, ITEM_LANCE_KILLER, ITEM_AXE_KILLER,
    ITEM_SWORD_SILVER, ITEM_LANCE_SILVER, ITEM_AXE_SILVER, 0
};

void GradoCh14_InitOpeningState(void)
{
    u16 salt = 0;

    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh14FallbackPlayer);
    if (GetUnitFromCharId(GRADO_CHAR_CH14_ELWIN) == NULL)
        Grado_LoadUnitsSafe(sGradoCh14Civilians);
    if (GetUnitFromCharId(GRADO_CHAR_BOSS_CH14_VOSK) == NULL)
    {
        GradoM4_LoadEnemyUnits(sGradoCh14Enemies, GRADO_CHAPTER_CH14);
        if (Grado_IsHardMode())
            GradoM4_LoadEnemyUnits(sGradoCh14HardExtra, GRADO_CHAPTER_CH14);
        /* Prior STATE-SALTROAD callback: harsh suppression increases restorationist hostility. */
        if (GradoState_ReadSymbol(GRADO_STATE_SALTROAD, GRADO_CHAPTER_CH14, &salt) == GRADO_STATE_VALUE_VALID
            && salt == GRADO_SALTROAD_SUPPRESS)
            GradoM4_LoadEnemyUnits(sGradoCh14HostileExtra, GRADO_CHAPTER_CH14);
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH14_SHOP_OPEN, GRADO_CHAPTER_CH14, 1);

    gPlaySt.xCursor = 2;
    gPlaySt.yCursor = 8;
    SetCursorMapPosition(2, 8);
    Grado_RefreshMapUnits();
}

static int GradoCh14_ClaimVillageGoldCore(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH14_VILLAGE, GRADO_CHAPTER_CH14, &done) == GRADO_STATE_VALUE_VALID && done != 0)
        return 0;
    GradoState_WriteSymbol(GRADO_FLAG_CH14_VILLAGE, GRADO_CHAPTER_CH14, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH14_FORGERY_NAMED, GRADO_CHAPTER_CH14, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH14_LUND_EXPOSED, GRADO_CHAPTER_CH14, 1);
    return 800;
}

static void GradoCh14_ClaimVillageGold(void)
{
    int gold = GradoCh14_ClaimVillageGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh14_VisitVillage(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh14_ClaimVillageGoldCore();
}

void GradoCh14_OpenChestOceanSeal(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH14_CHEST, GRADO_CHAPTER_CH14, 1);
}

void GradoCh14_ApplyVillageChoice(u16 choice)
{
    u16 existing = GRADO_VILLAGE_UNSET;
    if (GradoState_ReadSymbol(GRADO_STATE_VILLAGE, GRADO_CHAPTER_CH14, &existing) == GRADO_STATE_VALUE_VALID
        && existing != GRADO_VILLAGE_UNSET)
    {
        gEventSlots[EVT_SLOT_C] = existing;
        return;
    }
    if (choice < GRADO_VILLAGE_SELF || choice > GRADO_VILLAGE_MEDIATE)
        choice = GRADO_VILLAGE_MEDIATE;
    GradoState_WriteSymbol(GRADO_STATE_VILLAGE, GRADO_CHAPTER_CH14, choice);
    gEventSlots[EVT_SLOT_C] = choice;
}

void GradoCh14_SelectPendingVillage(u16 choice)
{
    sGradoCh14PendingVillage = (choice >= GRADO_VILLAGE_SELF && choice <= GRADO_VILLAGE_MEDIATE) ? choice : GRADO_VILLAGE_UNSET;
    gEventSlots[EVT_SLOT_C] = sGradoCh14PendingVillage;
}

int GradoCh14_ConfirmPendingVillage(int confirmed)
{
    if (confirmed && sGradoCh14PendingVillage >= GRADO_VILLAGE_SELF && sGradoCh14PendingVillage <= GRADO_VILLAGE_MEDIATE)
    {
        u16 c = sGradoCh14PendingVillage;
        sGradoCh14PendingVillage = GRADO_VILLAGE_UNSET;
        GradoCh14_ApplyVillageChoice(c);
        gEventSlots[EVT_SLOT_C] = 1;
        return TRUE;
    }
    sGradoCh14PendingVillage = GRADO_VILLAGE_UNSET;
    gEventSlots[EVT_SLOT_C] = 0;
    return FALSE;
}

static int GradoCh14_RecordClearCore(int payGoldNow)
{
    u16 existing = GRADO_VILLAGE_UNSET, cleared = 0;
    int gold = 0;
    struct Unit * elwin = GetUnitFromCharId(GRADO_CHAR_CH14_ELWIN);
    struct Unit * rep = GetUnitFromCharId(GRADO_CHAR_CH14_VILLAGE_REP);
    struct Unit * vosk = GetUnitFromCharId(GRADO_CHAR_BOSS_CH14_VOSK);

    if (elwin != NULL && !(elwin->state & US_DEAD))
        GradoState_WriteSymbol(GRADO_FLAG_CH14_ELWIN_SAVED, GRADO_CHAPTER_CH14, 1);
    if (rep != NULL && !(rep->state & US_DEAD))
        GradoState_WriteSymbol(GRADO_FLAG_CH14_REP_SAFE, GRADO_CHAPTER_CH14, 1);
    if (vosk == NULL || (vosk->state & US_DEAD))
        GradoState_WriteSymbol(GRADO_FLAG_CH14_VOSK_DEAD, GRADO_CHAPTER_CH14, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH14_OMEN, GRADO_CHAPTER_CH14, 1);

    if (GradoState_ReadSymbol(GRADO_STATE_VILLAGE, GRADO_CHAPTER_CH14, &existing) != GRADO_STATE_VALUE_VALID
        || existing == GRADO_VILLAGE_UNSET)
        GradoCh14_ApplyVillageChoice(GRADO_VILLAGE_MEDIATE);

    if (GradoState_ReadSymbol(GRADO_FLAG_CH14_CLEAR, GRADO_CHAPTER_CH14, &cleared) != GRADO_STATE_VALUE_VALID || cleared == 0)
    {
        gold = 1700;
        if (payGoldNow)
            gPlaySt.partyGoldAmount += (u32)gold;
        GradoState_WriteSymbol(GRADO_FLAG_CH14_CLEAR, GRADO_CHAPTER_CH14, 1);
    }
    return gold;
}

static void GradoCh14_RecordClearForEvent(void)
{
    int gold = GradoCh14_RecordClearCore(FALSE);

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh14_RecordClear(void)
{
    (void)GradoCh14_RecordClearCore(TRUE);
}

static u8 GradoCh14_SelSelf(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh14_SelectPendingVillage(GRADO_VILLAGE_SELF);     return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh14_SelGarr(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh14_SelectPendingVillage(GRADO_VILLAGE_GARRISON); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh14_SelMed(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh14_SelectPendingVillage(GRADO_VILLAGE_MEDIATE);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh14_BlockB(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; return MENU_ACT_SND6B; }
static u8 GradoCh14_ConfYes(struct MenuProc * m, struct MenuItemProc * it) { (void)m; (void)it; GradoCh14_ConfirmPendingVillage(TRUE);  return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6A | MENU_ACT_END; }
static u8 GradoCh14_ConfNo(struct MenuProc * m, struct MenuItemProc * it)  { (void)m; (void)it; GradoCh14_ConfirmPendingVillage(FALSE); return MENU_ACT_SKIPCURSOR | MENU_ACT_CLEAR | MENU_ACT_SND6B | MENU_ACT_END; }

static CONST_DATA struct MenuItemDef sGradoCh14VillageItems[] = {
    { "", GRADO_MSG_CHOICE_CH14_VILLAGE_SELF_LABEL,     0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh14_SelSelf, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH14_VILLAGE_GARRISON_LABEL, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh14_SelGarr, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CH14_VILLAGE_MEDIATE_LABEL,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh14_SelMed,  NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh14VillageMenuDef = { .rect = { 6, 4, 18, 0 }, .style = 1, .menuItems = sGradoCh14VillageItems, .onBPress = GradoCh14_BlockB };

static CONST_DATA struct MenuItemDef sGradoCh14ConfirmItems[] = {
    { "", GRADO_MSG_CHOICE_CONFIRM_YES, 0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh14_ConfYes, NULL, NULL, NULL },
    { "", GRADO_MSG_CHOICE_CONFIRM_NO,  0, TEXT_COLOR_SYSTEM_WHITE, 0, MenuAlwaysEnabled, NULL, GradoCh14_ConfNo,  NULL, NULL, NULL },
    MenuItemsEnd
};
static CONST_DATA struct MenuDef sGradoCh14ConfirmMenuDef = { .rect = { 10, 6, 10, 0 }, .style = 1, .menuItems = sGradoCh14ConfirmItems, .onBPress = GradoCh14_ConfNo };

static void GradoCh14_EnsureVisible(void) { SetDispEnable(1, 1, 1, 1, 1); SetBlendConfig(0, 0, 0, 0); }
static void GradoCh14_StartVillageMenu(ProcPtr p) { sGradoCh14PendingVillage = GRADO_VILLAGE_UNSET; StartMenu(&sGradoCh14VillageMenuDef, p); }
static void GradoCh14_StartConfirmMenu(ProcPtr p) { StartMenu(&sGradoCh14ConfirmMenuDef, p); }
static void GradoCh14_ReadPending(void) { gEventSlots[EVT_SLOT_C] = sGradoCh14PendingVillage; }
static void GradoCh14_ReadCommitted(void) { u16 v = GRADO_VILLAGE_MEDIATE; GradoState_ReadSymbol(GRADO_STATE_VILLAGE, GRADO_CHAPTER_CH14, &v); gEventSlots[EVT_SLOT_C] = v; }

static CONST_DATA EventScr EventScr_GradoCh14_Opening[] = {
    MUSC(SONG_LOST_HEART)
    ASMC(GradoCh14_InitOpeningState)
    REMOVEPORTRAITS
    BACG(BG_NORMAL_VILLAGE)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH14_OPEN_01_NARRATION) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH14_OPEN_01_TALK) TEXTEND REMA
    FADI(16)
    CLEAN
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh14_InitOpeningState)
    FADU(16)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh14_Village[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH14_VILLAGE) TEXTEND REMA
    ASMC(GradoCh14_ClaimVillageGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH14_EXPOSURE) TEXTEND REMA
    EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh14_ChestOceanSeal[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH14_CHEST) TEXTEND REMA
    ASMC(GradoCh14_OpenChestOceanSeal)
    SVAL(EVT_SLOT_3, ITEM_OCEANSEAL)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh14_Ending[] = {
    MUSC(SONG_VICTORY)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_VILLAGE_CLEAR)
    FADU(16)
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_PROMPT) TEXTEND REMA
    EVBIT_MODIFY(0x1)
    EVBIT_F(2)
    ASMC(GradoCh14_EnsureVisible)
    FADU(16)
LABEL(0x10)
    ASMC(GradoCh14_StartVillageMenu)
    ASMC(GradoCh14_ReadPending)
    SVAL(EVT_SLOT_1, GRADO_VILLAGE_SELF)
    BNE(0x11, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_SELF_CONFIRM) TEXTEND REMA
    GOTO(0x13)
LABEL(0x11)
    SVAL(EVT_SLOT_1, GRADO_VILLAGE_GARRISON)
    BNE(0x12, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_GARRISON_CONFIRM) TEXTEND REMA
    GOTO(0x13)
LABEL(0x12)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_MEDIATE_CONFIRM) TEXTEND REMA
LABEL(0x13)
    ASMC(GradoCh14_StartConfirmMenu)
    BEQ(0x10, EVT_SLOT_C, EVT_SLOT_0)
    EVBIT_MODIFY(0x0)
    ASMC(GradoCh14_ReadCommitted)
    SVAL(EVT_SLOT_1, GRADO_VILLAGE_SELF)
    BNE(0x1, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_SELF) TEXTEND REMA
    GOTO(0x3)
LABEL(0x1)
    SVAL(EVT_SLOT_1, GRADO_VILLAGE_GARRISON)
    BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_GARRISON) TEXTEND REMA
    GOTO(0x3)
LABEL(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH14_CHOICE_VILLAGE_MEDIATE) TEXTEND REMA
LABEL(0x3)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH14_END_01) TEXTEND REMA
    FADI(16)
    CLEAN
    EVBIT_F(2)
    FADU(16)
    ASMC(GradoCh14_RecordClearForEvent)
    BEQ(0x30, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(GRADO_CHAR_AMELIA)
LABEL(0x30)
    MNC2(GRADO_CHAPTER_CH15)
    ENDA
};

static CONST_DATA EventListScr sGradoCh14Empty[] = { END_MAIN };
static CONST_DATA EventListScr sGradoCh14LocationEvents[] = {
    Seize(22, 2)
    Village(EVFLAG_TMP(20), EventScr_GradoCh14_Village, 2, 15)
    Armory(sGradoCh14ArmoryItems, 5, 15)
    LOCA(EVFLAG_TMP(21), EventScr_GradoCh14_ChestOceanSeal, 21, 2, TILE_COMMAND_CHEST)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh14MiscEvents[] = {
    CauseGameOverIfLordDies
    END_MAIN
};
static CONST_DATA u8 sGradoCh14Traps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh14Events = {
    .turnBasedEvents = sGradoCh14Empty,
    .characterBasedEvents = sGradoCh14Empty,
    .locationBasedEvents = sGradoCh14LocationEvents,
    .miscBasedEvents = sGradoCh14MiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh14Empty,
    .specialEventsWhenDestSelected = sGradoCh14Empty,
    .specialEventsAfterUnitMoved = sGradoCh14Empty,
    .tutorialEvents = NULL,
    .traps = sGradoCh14Traps,
    .extraTrapsInHard = sGradoCh14Traps,
    .playerUnitsInNormal = sGradoCh14DeploySlots,
    .playerUnitsInHard = sGradoCh14DeploySlots,
    .beginningSceneEvents = EventScr_GradoCh14_Opening,
    .endingSceneEvents = EventScr_GradoCh14_Ending,
};
