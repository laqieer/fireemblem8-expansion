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

static const struct UnitDefinition sGradoCh18xDeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 9,  .yPosition = 6 },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 5,  .yPosition = 4 },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 18, .xPosition = 12, .yPosition = 4 },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 5,  .yPosition = 8 },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 17, .xPosition = 12, .yPosition = 8 },
    { .charIndex = GRADO_CHAR_TANA,    .classIndex = CLASS_FALCON_KNIGHT,.allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 8,  .yPosition = 6 },
    { .charIndex = GRADO_CHAR_ELNA,    .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 13, .xPosition = 10, .yPosition = 6 },
    { .charIndex = GRADO_CHAR_SALEH,   .classIndex = CLASS_SAGE,         .allegiance = FACTION_ID_BLUE, .level = 8,  .xPosition = 9,  .yPosition = 7 },
    { 0 },
};

static const struct UnitDefinition sGradoCh18xFallbackPlayer[] = {
    { .charIndex = GRADO_CHAR_AMELIA, .classIndex = CLASS_RECRUIT, .allegiance = FACTION_ID_BLUE, .level = 19, .xPosition = 9, .yPosition = 6, .items = { ITEM_LANCE_SILVER, ITEM_ELIXIR } },
    { 0 },
};

/* Non-human memory echoes only (timed convergence gaiden). */
static const struct UnitDefinition sGradoCh18xEnemies[] = {
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_PHANTOM,   .allegiance = FACTION_ID_RED, .level = 10, .autolevel = TRUE, .xPosition = 4,  .yPosition = 3, .items = { ITEM_AXE_STEEL },    .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_MOGALL,    .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 13, .yPosition = 3, .items = { ITEM_MONSTER_EVILEYE }, .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_WIGHT,     .allegiance = FACTION_ID_RED, .level = 10, .autolevel = TRUE, .xPosition = 4,  .yPosition = 9, .items = { ITEM_SWORD_STEEL },  .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_GARGOYLE,  .allegiance = FACTION_ID_RED, .level = 11, .autolevel = TRUE, .xPosition = 13, .yPosition = 9, .items = { ITEM_LANCE_STEEL },  .ai = { AI_A_00, AI_B_00, 0, 0 } },
    { .charIndex = GRADO_CHAR_CH18X_ECHO, .classIndex = CLASS_PHANTOM,   .allegiance = FACTION_ID_RED, .level = 12, .autolevel = TRUE, .xPosition = 9,  .yPosition = 2, .items = { ITEM_AXE_KILLER },   .ai = { AI_A_03, AI_B_03, 0, 0 } },
    { 0 },
};

void GradoCh18x_InitOpeningState(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh18xFallbackPlayer);
    if (GetUnitFromCharId(GRADO_CHAR_CH18X_ECHO) == NULL)
        GradoM4_LoadEnemyUnits(sGradoCh18xEnemies, GRADO_CHAPTER_CH18X);

    gPlaySt.xCursor = 9;
    gPlaySt.yCursor = 6;
    SetCursorMapPosition(9, 6);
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

void GradoCh18x_RecordResponse(int idx)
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

    gEventSlots[EVT_SLOT_C] = 0;
    if (idx < 0 || idx >= 5)
        return;
    if (gActiveUnit == NULL || UNIT_FACTION(gActiveUnit) != FACTION_BLUE)
        return;
    if (GradoState_ReadSymbol(kResp[idx], GRADO_CHAPTER_CH18X, &already) == GRADO_STATE_VALUE_VALID && already != 0)
        return;
    GradoState_WriteSymbol(kResp[idx], GRADO_CHAPTER_CH18X, 1);
    GradoState_WriteSymbol(kPh[idx], GRADO_CHAPTER_CH18X, 1);
    GradoCh18x_SyncMemoryCounter();
    gEventSlots[EVT_SLOT_C] = 1;
}

static void GradoCh18x_CheckAllMemoriesCollected(void)
{
    u16 total = 0;
    gEventSlots[EVT_SLOT_C] =
        (GradoState_ReadSymbol(GRADO_FLAG_CH18X_MEMORY, GRADO_CHAPTER_CH18X, &total) == GRADO_STATE_VALUE_VALID
         && total >= 5) ? 1 : 0;
}

void GradoCh18x_OpenChest(void)
{
    u16 done = 0;
    if (GradoState_ReadSymbol(GRADO_FLAG_CH18X_CHEST, GRADO_CHAPTER_CH18X, &done) == GRADO_STATE_VALUE_VALID && done != 0)
        return;
    gPlaySt.partyGoldAmount += 1500;
    GradoState_WriteSymbol(GRADO_FLAG_CH18X_CHEST, GRADO_CHAPTER_CH18X, 1);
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

static void GradoCh18x_Resp0(void) { GradoCh18x_RecordResponse(0); }
static void GradoCh18x_Resp1(void) { GradoCh18x_RecordResponse(1); }
static void GradoCh18x_Resp2(void) { GradoCh18x_RecordResponse(2); }
static void GradoCh18x_Resp3(void) { GradoCh18x_RecordResponse(3); }
static void GradoCh18x_Resp4(void) { GradoCh18x_RecordResponse(4); }

static CONST_DATA EventScr EventScr_GradoCh18x_Opening[] = {
    MUSC(SONG_SOLVE_THE_RIDDLE)
    ASMC(GradoCh18x_InitOpeningState)
    FADU(16)
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_OPEN_01_NARRATION) TEXTEND REMA
    TEXTSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_OPEN_01_TALK) TEXTEND REMA
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh18x_InitOpeningState)
    FADU(16)
    EVBIT_T(7) ENDA
};

static CONST_DATA EventScr EventScr_GradoCh18x_Ending[] = {
    MUSC(SONG_VICTORY)
    ASMC(GradoCh18x_RecordClear)
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_END_01) TEXTEND REMA
    MNC2(GRADO_CHAPTER_CHFINAL)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh18x_Mem0[] = {
    ASMC(GradoCh18x_Resp0) BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_AMELIA) TEXTEND REMA
    ASMC(GradoCh18x_CheckAllMemoriesCollected) BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh18x_Ending)
LABEL(0x1) EVBIT_T(7) ENDA
};
static CONST_DATA EventScr EventScr_GradoCh18x_Mem1[] = {
    ASMC(GradoCh18x_Resp1) BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_DUESSEL) TEXTEND REMA
    ASMC(GradoCh18x_CheckAllMemoriesCollected) BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh18x_Ending)
LABEL(0x1) EVBIT_T(7) ENDA
};
static CONST_DATA EventScr EventScr_GradoCh18x_Mem2[] = {
    ASMC(GradoCh18x_Resp2) BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_KNOLL) TEXTEND REMA
    ASMC(GradoCh18x_CheckAllMemoriesCollected) BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh18x_Ending)
LABEL(0x1) EVBIT_T(7) ENDA
};
static CONST_DATA EventScr EventScr_GradoCh18x_Mem3[] = {
    ASMC(GradoCh18x_Resp3) BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_CORMAG) TEXTEND REMA
    ASMC(GradoCh18x_CheckAllMemoriesCollected) BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh18x_Ending)
LABEL(0x1) EVBIT_T(7) ENDA
};
static CONST_DATA EventScr EventScr_GradoCh18x_Mem4[] = {
    ASMC(GradoCh18x_Resp4) BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_RESP_NATASHA) TEXTEND REMA
    ASMC(GradoCh18x_CheckAllMemoriesCollected) BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    CALL(EventScr_GradoCh18x_Ending)
LABEL(0x1) EVBIT_T(7) ENDA
};

CONST_DATA EventScr EventScr_GradoCh18x_Chest[] = {
    TUTORIALTEXTBOXSTART TEXTSHOW(GRADO_MSG_SCN_CH18X_CHEST) TEXTEND REMA
    ASMC(GradoCh18x_OpenChest)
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
    LOCA(EVFLAG_TMP(25), EventScr_GradoCh18x_Chest, 9, 10, TILE_COMMAND_CHEST)
    END_MAIN
};
static CONST_DATA EventListScr sGradoCh18xMiscEvents[] = {
    /* Repeatable AREA(0, ...) so enemy actions on memory tiles never consume one-shot triggers;
     * blue faction + per-memory recorded flag are enforced inside GradoCh18x_RecordResponse, and
     * early completion fires only after all 5 memories are collected (Turn 9 timed exit fallback). */
    AREA(0, EventScr_GradoCh18x_Mem0, 9,  2, 9,  2)
    AREA(0, EventScr_GradoCh18x_Mem1, 4,  3, 4,  3)
    AREA(0, EventScr_GradoCh18x_Mem2, 13, 3, 13, 3)
    AREA(0, EventScr_GradoCh18x_Mem3, 4,  9, 4,  9)
    AREA(0, EventScr_GradoCh18x_Mem4, 13, 9, 13, 9)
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
