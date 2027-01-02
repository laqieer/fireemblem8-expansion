#include "global.h"

#include "bm.h"
#include "bmitem.h"
#include "bmunit.h"
#include "chapterdata.h"
#include "cp_common.h"
#include "event.h"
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
#include "EAstdlib.h"

#include "../include/grado_campaign_state.h"
#include "../include/grado_roster.h"
#include "../include/grado_visuals.h"

static const struct UnitDefinition sGradoCh18xDeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 12,  .yPosition = 8 },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 5,  .yPosition = 4 },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 18, .yPosition = 4 },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 5,  .yPosition = 12 },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 17, .xPosition = 18, .yPosition = 12 },
    { .charIndex = GRADO_CHAR_TANA,    .classIndex = CLASS_FALCON_KNIGHT,.allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 11,  .yPosition = 8 },
    { .charIndex = GRADO_CHAR_ELNA,    .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 14, .xPosition = 13, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_SALEH,   .classIndex = CLASS_SAGE,         .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 12,  .yPosition = 9 },
    { .charIndex = GRADO_CHAR_GERIK,   .classIndex = CLASS_MERCENARY,    .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 10,  .yPosition = 8 },
    { .charIndex = GRADO_CHAR_ARTUR,   .classIndex = CLASS_MONK,         .allegiance = FACTION_ID_BLUE, .level = 16, .xPosition = 11,  .yPosition = 7 },
    { 0 },
};

static const struct UnitDefinition sGradoCh18xFallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 12, .yPosition = 8, .items = { ITEM_LANCE_SILVER, ITEM_ELIXIR } },
    { 0 },
};

/* Non-human memory echoes only (timed convergence gaiden). */
static const struct UnitDefinition sGradoCh18xEnemies[] = {
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_PHANTOM,        .allegiance = FACTION_ID_RED, .level = 10, .autolevel = TRUE, .xPosition = 4,  .yPosition = 3,  .items = { ITEM_AXE_STEEL },       .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_MOGALL,         .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 19, .yPosition = 3,  .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_WIGHT,          .allegiance = FACTION_ID_RED, .level = 10, .autolevel = TRUE, .xPosition = 4,  .yPosition = 13, .items = { ITEM_SWORD_STEEL },     .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_GARGOYLE,       .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 19, .yPosition = 13, .items = { ITEM_LANCE_STEEL },     .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_PHANTOM,        .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 12, .yPosition = 2,  .items = { ITEM_AXE_KILLER },      .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_BONEWALKER,     .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 2,  .yPosition = 2,  .items = { ITEM_SWORD_STEEL },     .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_MOGALL,         .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 21, .yPosition = 2,  .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_BONEWALKER_BOW, .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 2,  .yPosition = 7,  .items = { ITEM_BOW_STEEL },       .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_BONEWALKER_BOW, .allegiance = FACTION_ID_RED, .level = 15, .autolevel = TRUE, .xPosition = 21, .yPosition = 7,  .items = { ITEM_BOW_STEEL },       .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_TARVOS,         .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 2,  .yPosition = 14, .items = { ITEM_AXE_STEEL },       .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_GARGOYLE,       .allegiance = FACTION_ID_RED, .level = 16, .autolevel = TRUE, .xPosition = 21, .yPosition = 14, .items = { ITEM_LANCE_STEEL },     .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_WIGHT,          .allegiance = FACTION_ID_RED, .level = 6,  .autolevel = TRUE, .xPosition = 7,  .yPosition = 15, .items = { ITEM_LANCE_STEEL },     .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_ARCH_MOGALL,    .allegiance = FACTION_ID_RED, .level = 6,  .autolevel = TRUE, .xPosition = 22, .yPosition = 15, .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

static const struct UnitDefinition sGradoCh18xHardExtra[] = {
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_WIGHT,          .allegiance = FACTION_ID_RED, .level = 7,  .autolevel = TRUE, .xPosition = 3,  .yPosition = 2,  .items = { ITEM_SWORD_STEEL },     .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_DEATHGOYLE,     .allegiance = FACTION_ID_RED, .level = 6,  .autolevel = TRUE, .xPosition = 22, .yPosition = 2,  .items = { ITEM_LANCE_STEEL },     .ai = { AI_A_00, AI_B_03, 0, 0 } },
    { 0 },
};

void GradoCh18x_EnforcePreRetreat(void)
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
        if (GradoState_ReadSymbol(kAxes[i].sym, GRADO_CHAPTER_CH18X, &retired) == GRADO_STATE_VALUE_VALID
            && retired != 0)
        {
            struct Unit * u = GetUnitFromCharId(kAxes[i].charId);
            if (u != NULL)
                u->state |= (US_DEAD | US_HIDDEN | US_NOT_DEPLOYED);
        }
    }
}

void GradoCh18x_InitOpeningState(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh18xFallbackPlayer);
    GradoCh18x_EnforcePreRetreat();
    if (GetUnitFromCharId(GRADO_CHAR_CH18X_ECHO) == NULL)
    {
        GradoM4_LoadEnemyUnits(sGradoCh18xEnemies, GRADO_CHAPTER_CH18X);
        if (Grado_IsHardMode())
            GradoM4_LoadEnemyUnits(sGradoCh18xHardExtra, GRADO_CHAPTER_CH18X);
    }

    gPlaySt.xCursor = 12;
    gPlaySt.yCursor = 8;
    SetCursorMapPosition(12, 8);
    Grado_RefreshMapUnits();
}

static void GradoCh18x_SyncMemoryCounter(void)
{
    static const enum GradoStateSymbol kResp[5] = {
        GRADO_FLAG_CH18X_RESPONSE_AMELIA,
        GRADO_FLAG_CH18X_RESPONSE_DUESSEL,
        GRADO_FLAG_CH18X_RESPONSE_KNOLL,
        GRADO_FLAG_CH18X_RESPONSE_CORMAG,
        GRADO_FLAG_CH18X_RESPONSE_NATASHA,
    };
    int i, total = 0;
    for (i = 0; i < 5; i++)
    {
        u16 v = 0;
        if (GradoState_ReadSymbol(kResp[i], GRADO_CHAPTER_CH18X, &v) == GRADO_STATE_VALUE_VALID && v != 0)
            total++;
    }
    GradoState_WriteSymbol(GRADO_FLAG_CH18X_MEMORY, GRADO_CHAPTER_CH18X, (u16)total);
}

int GradoCh18x_IsCompanionPresent(u8 charId, enum GradoStateSymbol retreatSym)
{
    u16 retired = 0;
    struct Unit * u;

    if (GradoState_ReadSymbol(retreatSym, GRADO_CHAPTER_CH18X, &retired) == GRADO_STATE_VALUE_VALID
        && retired != 0)
        return 0;
    u = GetUnitFromCharId(charId);
    if (u == NULL || UNIT_FACTION(u) != FACTION_BLUE)
        return 0;
    if ((u->state & (US_DEAD | US_NOT_DEPLOYED | US_UNAVAILABLE | US_HIDDEN)) != 0)
        return 0;
    return 1;
}

/* Pre-dialogue check: returns 0 to skip (non-blue or already collected),
 * 1 for active-character response, or 2 for authored absence-substitute dialogue. */
int GradoCh18x_PrepareResponse(int idx)
{
    static const enum GradoStateSymbol kResp[5] = {
        GRADO_FLAG_CH18X_RESPONSE_AMELIA,
        GRADO_FLAG_CH18X_RESPONSE_DUESSEL,
        GRADO_FLAG_CH18X_RESPONSE_KNOLL,
        GRADO_FLAG_CH18X_RESPONSE_CORMAG,
        GRADO_FLAG_CH18X_RESPONSE_NATASHA,
    };
    static const struct {
        u8 charId;
        enum GradoStateSymbol retreatSym;
    } kComp[5] = {
        { GRADO_CHAR_AMELIA,  GRADO_STATE_SYMBOL_COUNT },
        { GRADO_CHAR_DUESSEL, GRADO_STATE_RETREAT_DUESSEL },
        { GRADO_CHAR_KNOLL,   GRADO_STATE_RETREAT_KNOLL },
        { GRADO_CHAR_CORMAG,  GRADO_STATE_RETREAT_CORMAG },
        { GRADO_CHAR_NATASHA, GRADO_STATE_RETREAT_NATASHA },
    };
    u16 already = 0;
    int branch;

    gEventSlots[EVT_SLOT_C] = 0;
    if (idx < 0 || idx >= 5)
        return 0;
    if (gActiveUnit == NULL || UNIT_FACTION(gActiveUnit) != FACTION_BLUE)
        return 0;
    if (GradoState_ReadSymbol(kResp[idx], GRADO_CHAPTER_CH18X, &already) == GRADO_STATE_VALUE_VALID && already != 0)
        return 0;

    if (idx == 0)
        branch = 1;
    else
        branch = GradoCh18x_IsCompanionPresent(kComp[idx].charId, kComp[idx].retreatSym) ? 1 : 2;

    gEventSlots[EVT_SLOT_C] = (u32)branch;
    return branch;
}

/* Post-dialogue commit: marks response + phantom + memory counter AFTER branch text displays. */
void GradoCh18x_CommitResponse(int idx)
{
    static const enum GradoStateSymbol kResp[5] = {
        GRADO_FLAG_CH18X_RESPONSE_AMELIA,
        GRADO_FLAG_CH18X_RESPONSE_DUESSEL,
        GRADO_FLAG_CH18X_RESPONSE_KNOLL,
        GRADO_FLAG_CH18X_RESPONSE_CORMAG,
        GRADO_FLAG_CH18X_RESPONSE_NATASHA,
    };
    static const enum GradoStateSymbol kPh[5] = {
        GRADO_FLAG_CH18X_PHANTOM_S,
        GRADO_FLAG_CH18X_PHANTOM_NW,
        GRADO_FLAG_CH18X_PHANTOM_NE,
        GRADO_FLAG_CH18X_PHANTOM_SW,
        GRADO_FLAG_CH18X_PHANTOM_SE,
    };
    u16 already = 0;

    if (idx < 0 || idx >= 5)
        return;
    if (gActiveUnit == NULL || UNIT_FACTION(gActiveUnit) != FACTION_BLUE)
        return;
    if (GradoState_ReadSymbol(kResp[idx], GRADO_CHAPTER_CH18X, &already) == GRADO_STATE_VALUE_VALID && already != 0)
        return;
    GradoState_WriteSymbol(kResp[idx], GRADO_CHAPTER_CH18X, 1);
    GradoState_WriteSymbol(kPh[idx], GRADO_CHAPTER_CH18X, 1);
    GradoCh18x_SyncMemoryCounter();
}

void GradoCh18x_RecordResponse(int idx)
{
    if (GradoCh18x_PrepareResponse(idx) != 0)
        GradoCh18x_CommitResponse(idx);
}

static void GradoCh18x_CheckAllMemoriesCollected(void)
{
    u16 total = 0;
    gEventSlots[EVT_SLOT_C] =
        (GradoState_ReadSymbol(GRADO_FLAG_CH18X_MEMORY, GRADO_CHAPTER_CH18X, &total) == GRADO_STATE_VALUE_VALID
         && total >= 5) ? 1 : 0;
}

static int GradoCh18x_ClaimChestGoldCore(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH18X_CHEST, GRADO_CHAPTER_CH18X, &done) == GRADO_STATE_VALUE_VALID && done != 0)
        return 0;
    GradoState_WriteSymbol(GRADO_FLAG_CH18X_CHEST, GRADO_CHAPTER_CH18X, 1);
    return 1500;
}

static void GradoCh18x_ClaimChestGold(void)
{
    int gold = GradoCh18x_ClaimChestGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh18x_OpenChest(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh18x_ClaimChestGoldCore();
}

void GradoCh18x_RecordCollapseWarn(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH18X_COLLAPSE_WARN, GRADO_CHAPTER_CH18X, 1);
}

void GradoCh18x_RecordClear(void)
{
    u16 cleared = 0;
    GradoCh18x_SyncMemoryCounter();
    if (GradoState_ReadSymbol(GRADO_FLAG_CH18X_CLEAR, GRADO_CHAPTER_CH18X, &cleared) != GRADO_STATE_VALUE_VALID || cleared == 0)
        GradoState_WriteSymbol(GRADO_FLAG_CH18X_CLEAR, GRADO_CHAPTER_CH18X, 1);
}

static void GradoCh18x_Prep0(void)   { GradoCh18x_PrepareResponse(0); }
static void GradoCh18x_Prep1(void)   { GradoCh18x_PrepareResponse(1); }
static void GradoCh18x_Prep2(void)   { GradoCh18x_PrepareResponse(2); }
static void GradoCh18x_Prep3(void)   { GradoCh18x_PrepareResponse(3); }
static void GradoCh18x_Prep4(void)   { GradoCh18x_PrepareResponse(4); }
static void GradoCh18x_Commit0(void) { GradoCh18x_CommitResponse(0); }
static void GradoCh18x_Commit1(void) { GradoCh18x_CommitResponse(1); }
static void GradoCh18x_Commit2(void) { GradoCh18x_CommitResponse(2); }
static void GradoCh18x_Commit3(void) { GradoCh18x_CommitResponse(3); }
static void GradoCh18x_Commit4(void) { GradoCh18x_CommitResponse(4); }

static CONST_DATA EventScr EventScr_GradoCh18x_Opening[] = {
    MUSC(SONG_LYON)
    ASMC(GradoCh18x_InitOpeningState)
    REMOVEPORTRAITS
    BACG(GRADO_BG_PHANTOM_RIFT)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_OPEN_01_NARRATION) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_OPEN_01_TALK) TEXTEND REMA
    FADI(16)
    CLEAN
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh18x_InitOpeningState)
    FADU(16)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh18x_Ending[] = {
    MUSC(SONG_SORROW)
    ASMC(GradoCh18x_RecordClear)
    FADI(16)
    REMOVEPORTRAITS
    BACG(BG_BLACK_TEMPLE_OUTSIDE)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_END_01) TEXTEND REMA
    FADI(16)
    CLEAN
    MNC2(GRADO_CHAPTER_CHFINAL)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh18x_Mem0[] = {
    ASMC(GradoCh18x_Prep0) BEQ(0x9, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_AMELIA) TEXTEND REMA
    ASMC(GradoCh18x_Commit0)
    ASMC(GradoCh18x_CheckAllMemoriesCollected) BEQ(0x9, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh18x_Ending)
LABEL(0x9) EVBIT_T(7) ENDA
};
static CONST_DATA EventScr EventScr_GradoCh18x_Mem1[] = {
    ASMC(GradoCh18x_Prep1) BEQ(0x9, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_1, 1) BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_DUESSEL) TEXTEND REMA
    GOTO(0x3)
LABEL(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_DUESSEL_ABSENT) TEXTEND REMA
LABEL(0x3)
    ASMC(GradoCh18x_Commit1)
    ASMC(GradoCh18x_CheckAllMemoriesCollected) BEQ(0x9, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh18x_Ending)
LABEL(0x9) EVBIT_T(7) ENDA
};
static CONST_DATA EventScr EventScr_GradoCh18x_Mem2[] = {
    ASMC(GradoCh18x_Prep2) BEQ(0x9, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_1, 1) BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_KNOLL) TEXTEND REMA
    GOTO(0x3)
LABEL(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_KNOLL_ABSENT) TEXTEND REMA
LABEL(0x3)
    ASMC(GradoCh18x_Commit2)
    ASMC(GradoCh18x_CheckAllMemoriesCollected) BEQ(0x9, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh18x_Ending)
LABEL(0x9) EVBIT_T(7) ENDA
};
static CONST_DATA EventScr EventScr_GradoCh18x_Mem3[] = {
    ASMC(GradoCh18x_Prep3) BEQ(0x9, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_1, 1) BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_CORMAG) TEXTEND REMA
    GOTO(0x3)
LABEL(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_CORMAG_ABSENT) TEXTEND REMA
LABEL(0x3)
    ASMC(GradoCh18x_Commit3)
    ASMC(GradoCh18x_CheckAllMemoriesCollected) BEQ(0x9, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh18x_Ending)
LABEL(0x9) EVBIT_T(7) ENDA
};
static CONST_DATA EventScr EventScr_GradoCh18x_Mem4[] = {
    ASMC(GradoCh18x_Prep4) BEQ(0x9, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_1, 1) BNE(0x2, EVT_SLOT_C, EVT_SLOT_1)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_NATASHA) TEXTEND REMA
    GOTO(0x3)
LABEL(0x2)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_NATASHA_ABSENT) TEXTEND REMA
LABEL(0x3)
    ASMC(GradoCh18x_Commit4)
    ASMC(GradoCh18x_CheckAllMemoriesCollected) BEQ(0x9, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh18x_Ending)
LABEL(0x9) EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh18x_Chest[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF) TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_CHEST) TEXTEND REMA
    ASMC(GradoCh18x_ClaimChestGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    SVAL(EVT_SLOT_3, ITEM_ELIXIR)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh18x_Warn[] = { ASMC(GradoCh18x_RecordCollapseWarn) EVBIT_T(7) ENDA };

static CONST_DATA EventListScr sGradoCh18xTurnEvents[] = {
    TURN(0, EventScr_GradoCh18x_Warn, 6, 0, FACTION_BLUE)
    TURN(0, EventScr_GradoCh18x_Ending, 9, 0, FACTION_BLUE)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh18xEmpty[] = { END_MAIN };
static CONST_DATA EventListScr sGradoCh18xLocationEvents[] = {
    LOCA(EVFLAG_TMP(25), EventScr_GradoCh18x_Chest, 12, 14, TILE_COMMAND_CHEST)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh18xMiscEvents[] = {
    /* Repeatable AREA(0, ...) so enemy actions on memory tiles never consume one-shot triggers;
     * blue faction + per-memory recorded flag are enforced inside GradoCh18x_RecordResponse, and
     * early completion fires only after all 5 memories are collected (Turn 9 timed exit fallback). */
    AREA(0, EventScr_GradoCh18x_Mem0, 12,  2, 12,  2)
    AREA(0, EventScr_GradoCh18x_Mem1, 4,  3, 4,  3)
    AREA(0, EventScr_GradoCh18x_Mem2, 19, 3, 19, 3)
    AREA(0, EventScr_GradoCh18x_Mem3, 4,  13, 4,  13)
    AREA(0, EventScr_GradoCh18x_Mem4, 19, 13, 19, 13)
    CauseGameOverIfLordDies
    END_MAIN
};
static CONST_DATA u8 sGradoCh18xTraps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh18xEvents = {
    .turnBasedEvents = sGradoCh18xTurnEvents,
    .characterBasedEvents = sGradoCh18xEmpty,
    .locationBasedEvents = sGradoCh18xLocationEvents,
    .miscBasedEvents = sGradoCh18xMiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh18xEmpty,
    .specialEventsWhenDestSelected = sGradoCh18xEmpty,
    .specialEventsAfterUnitMoved = sGradoCh18xEmpty,
    .tutorialEvents = NULL,
    .traps = sGradoCh18xTraps,
    .extraTrapsInHard = sGradoCh18xTraps,
    .playerUnitsInNormal = sGradoCh18xDeploySlots,
    .playerUnitsInHard = sGradoCh18xDeploySlots,
    .beginningSceneEvents = EventScr_GradoCh18x_Opening,
    .endingSceneEvents = EventScr_GradoCh18x_Ending,
};
