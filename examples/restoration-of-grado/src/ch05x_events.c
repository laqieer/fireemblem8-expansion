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
#include "../include/grado_visuals.h"

/* Full 9-slot walkable deployment table for CH-05X prep screen (West Study). */
static const struct UnitDefinition sGradoCh05xPlayerDeploySlots[] = {
    { .charIndex = GRADO_CHAR_AMELIA,  .classIndex = CLASS_RECRUIT,      .allegiance = FACTION_ID_BLUE, .level = 6, .xPosition = 2, .yPosition = 5, .items = { ITEM_LANCE_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_KNOLL,   .classIndex = CLASS_SHAMAN,       .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 2, .yPosition = 6, .items = { ITEM_DARK_FLUX, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_DUESSEL, .classIndex = CLASS_GREAT_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 1, .yPosition = 5, .items = { ITEM_LANCE_STEEL, ITEM_AXE_STEEL } },
    { .charIndex = GRADO_CHAR_NATASHA, .classIndex = CLASS_CLERIC,       .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 1, .yPosition = 6, .items = { ITEM_STAFF_HEAL } },
    { .charIndex = GRADO_CHAR_CORMAG,  .classIndex = CLASS_WYVERN_RIDER, .allegiance = FACTION_ID_BLUE, .level = 9, .xPosition = 3, .yPosition = 5, .items = { ITEM_LANCE_STEEL, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_VERA,    .classIndex = CLASS_MAGE_F,       .allegiance = FACTION_ID_BLUE, .level = 4, .xPosition = 3, .yPosition = 6, .items = { ITEM_ANIMA_FIRE, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_REVA,    .classIndex = CLASS_ARCHER_F,     .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 2, .yPosition = 7, .items = { ITEM_BOW_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_ODO,     .classIndex = CLASS_ARMOR_KNIGHT, .allegiance = FACTION_ID_BLUE, .level = 6, .xPosition = 1, .yPosition = 7, .items = { ITEM_LANCE_IRON, ITEM_VULNERARY } },
    { .charIndex = GRADO_CHAR_PERRIN,  .classIndex = CLASS_CAVALIER,     .allegiance = FACTION_ID_BLUE, .level = 5, .xPosition = 3, .yPosition = 7, .items = { ITEM_LANCE_IRON, ITEM_VULNERARY } },
    { 0 },
};

static const struct UnitDefinition sGradoCh05xFallbackPlayer[] = {
    {
        .charIndex = GRADO_CHAR_AMELIA,
        .classIndex = CLASS_RECRUIT,
        .allegiance = FACTION_ID_BLUE,
        .level = 6,
        .xPosition = 2,
        .yPosition = 5,
        .items = { ITEM_LANCE_IRON, ITEM_VULNERARY },
    },
    {
        .charIndex = GRADO_CHAR_KNOLL,
        .classIndex = CLASS_SHAMAN,
        .allegiance = FACTION_ID_BLUE,
        .level = 9,
        .xPosition = 2,
        .yPosition = 6,
        .items = { ITEM_DARK_FLUX, ITEM_VULNERARY },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh05xEnemies[] = {
    {
        .charIndex = GRADO_CHAR_CH05X_PHANTOM,
        .classIndex = CLASS_MOGALL,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .autolevel = TRUE,
        .xPosition = 5,
        .yPosition = 4,
        .items = { ITEM_MONSTER_EVILEYE },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05X_PHANTOM,
        .classIndex = CLASS_BONEWALKER,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .autolevel = TRUE,
        .xPosition = 8,
        .yPosition = 5,
        .items = { ITEM_SWORD_IRON },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05X_PHANTOM,
        .classIndex = CLASS_MOGALL,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 9,
        .yPosition = 7,
        .items = { ITEM_MONSTER_EVILEYE },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_BOSS_CH05X_ECHO,
        .classIndex = CLASS_SHAMAN,
        .allegiance = FACTION_ID_RED,
        .level = 9,
        .xPosition = 10,
        .yPosition = 2,
        .items = { ITEM_DARK_FLUX, ITEM_LIGHT_SHINE },
        .ai = { AI_A_03, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05X_PHANTOM,
        .classIndex = CLASS_REVENANT,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .autolevel = TRUE,
        .xPosition = 7,
        .yPosition = 2,
        .items = { ITEM_MONSTER_ROTTENCLW },
        .ai = { AI_A_00, AI_B_00, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05X_PHANTOM,
        .classIndex = CLASS_BONEWALKER,
        .allegiance = FACTION_ID_RED,
        .level = 7,
        .autolevel = TRUE,
        .xPosition = 9,
        .yPosition = 8,
        .items = { ITEM_LANCE_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05X_PHANTOM,
        .classIndex = CLASS_BONEWALKER_BOW,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 10,
        .yPosition = 5,
        .items = { ITEM_BOW_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05X_PHANTOM,
        .classIndex = CLASS_BAEL,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 4,
        .items = { ITEM_MONSTER_VENINCLW },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05X_PHANTOM,
        .classIndex = CLASS_TARVOS,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 6,
        .items = { ITEM_AXE_IRON },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05X_PHANTOM,
        .classIndex = CLASS_MOGALL,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 12,
        .yPosition = 8,
        .items = { ITEM_MONSTER_EVILEYE },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    { 0 },
};

static const struct UnitDefinition sGradoCh05xHardExtra[] = {
    {
        .charIndex = GRADO_CHAR_CH05X_PHANTOM,
        .classIndex = CLASS_BONEWALKER,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 5,
        .items = { ITEM_SWORD_STEEL },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    {
        .charIndex = GRADO_CHAR_CH05X_PHANTOM,
        .classIndex = CLASS_MOGALL,
        .allegiance = FACTION_ID_RED,
        .level = 8,
        .autolevel = TRUE,
        .xPosition = 13,
        .yPosition = 7,
        .items = { ITEM_MONSTER_EVILEYE },
        .ai = { AI_A_00, AI_B_03, 0, 0 },
    },
    { 0 },
};

void GradoCh05x_InitOpeningState(void)
{
    if (GetUnitFromCharId(GRADO_CHAR_AMELIA) == NULL)
        LoadUnits(sGradoCh05xFallbackPlayer);

    if (GetUnitFromCharId(GRADO_CHAR_BOSS_CH05X_ECHO) == NULL)
    {
        GradoM3_LoadEnemyUnits(sGradoCh05xEnemies, GRADO_CHAPTER_CH05X);
        if (Grado_IsHardMode())
            GradoM3_LoadEnemyUnits(sGradoCh05xHardExtra, GRADO_CHAPTER_CH05X);
    }

    gPlaySt.xCursor = 2;
    gPlaySt.yCursor = 5;
    SetCursorMapPosition(2, 5);
    Grado_RefreshMapUnits();
}

static void GradoCh05x_UpdateLettersAll(void)
{
    u16 letterA = 0;
    u16 letterB = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH05X_LETTER_A, GRADO_CHAPTER_CH05X, &letterA)
            == GRADO_STATE_VALUE_VALID && letterA != 0
        && GradoState_ReadSymbol(GRADO_FLAG_CH05X_LETTER_B, GRADO_CHAPTER_CH05X, &letterB)
            == GRADO_STATE_VALUE_VALID && letterB != 0
        && CheckFlag(EVFLAG_TMP(24)))
    {
        GradoState_WriteSymbol(GRADO_FLAG_CH05X_LETTERS_ALL, GRADO_CHAPTER_CH05X, 1);
    }
}

void GradoCh05x_ReadLetterA(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH05X_LETTER_A, GRADO_CHAPTER_CH05X, 1);
    GradoCh05x_UpdateLettersAll();
}

void GradoCh05x_ReadLetterB(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH05X_LETTER_B, GRADO_CHAPTER_CH05X, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH05X_PERSUADE, GRADO_CHAPTER_CH05X, 1);
    GradoCh05x_UpdateLettersAll();
}

void GradoCh05x_ReadFinalLetter(void)
{
    SetFlag(EVFLAG_TMP(24));
    GradoState_WriteSymbol(GRADO_FLAG_CH05X_WISH, GRADO_CHAPTER_CH05X, 1);
    GradoCh05x_UpdateLettersAll();
}

static int GradoCh05x_ClaimChestGoldCore(void)
{
    u16 done = 0;

    if (GradoState_ReadSymbol(GRADO_FLAG_CH05X_CHEST, GRADO_CHAPTER_CH05X, &done)
        == GRADO_STATE_VALUE_VALID && done != 0)
        return 0;

    GradoState_WriteSymbol(GRADO_FLAG_CH05X_CHEST, GRADO_CHAPTER_CH05X, 1);
    return 1000;
}

static void GradoCh05x_ClaimChestGold(void)
{
    int gold = GradoCh05x_ClaimChestGoldCore();

    gEventSlots[EVT_SLOT_3] = (u32)gold;
    gEventSlots[EVT_SLOT_C] = (gold > 0) ? 1u : 0u;
}

void GradoCh05x_OpenChest(void)
{
    gPlaySt.partyGoldAmount += (u32)GradoCh05x_ClaimChestGoldCore();
}

void GradoCh05x_RecordPersuadeOmen(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH05X_PERSUADE, GRADO_CHAPTER_CH05X, 1);
}

void GradoCh05x_RecordClear(void)
{
    GradoState_WriteSymbol(GRADO_FLAG_CH05X_CLEAR, GRADO_CHAPTER_CH05X, 1);
    GradoState_WriteSymbol(GRADO_FLAG_CH05X_WISH, GRADO_CHAPTER_CH05X, 1);
    /* Advance active world-map story node from NODE_SERAFEW to NODE_ADLAS_PLAINS (GRADO_CHAPTER_CH06). */
    gGMData.nodes[NODE_SERAFEW].state = GM_NODE_STATE_VALID;
    gGMData.nodes[NODE_ADLAS_PLAINS].state = GM_NODE_STATE_VALID | GM_NODE_STATE_CLEARED;
    gGMData.units[0].location = NODE_ADLAS_PLAINS;
}

static CONST_DATA EventScr EventScr_GradoCh05x_Opening[] = {
    MUSC(SONG_LYON_ORGAN_ARRANGEMENT)
    ASMC(GradoCh05x_InitOpeningState)
    REMOVEPORTRAITS
    BACG(GRADO_BG_LYON_LIBRARY)
    FADU(16)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05X_OPEN_01_NARRATION)
    TEXTEND
    REMA
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05X_OPEN_01_TALK)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    CALL(EventScr_CommonPrep)
    ASMC(GradoCh05x_InitOpeningState)
    FADU(16)
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh05x_LetterA[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05X_LETTER_A)
    TEXTEND
    REMA
    ASMC(GradoCh05x_ReadLetterA)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh05x_LetterB[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05X_LETTER_B)
    TEXTEND
    REMA
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05X_OMEN_PERSUADE)
    TEXTEND
    REMA
    ASMC(GradoCh05x_ReadLetterB)
    EVBIT_T(7)
    ENDA
};

static void GradoCh05x_CanActiveBlueReadDesk(void)
{
    gEventSlots[EVT_SLOT_C] = 0;
    if (gPlaySt.faction == FACTION_BLUE
        && gActiveUnit != NULL
        && gActiveUnit->pCharacterData != NULL
        && UNIT_FACTION(gActiveUnit) == FACTION_BLUE
        && (gActiveUnit->state & US_DEAD) == 0
        && !(gActiveUnit->pClassData != NULL && gActiveUnit->pClassData->number == CLASS_PHANTOM)
        && !CheckFlag(EVFLAG_TMP(22)))
    {
        SetFlag(EVFLAG_TMP(22));
        gEventSlots[EVT_SLOT_C] = 1;
    }
}

static CONST_DATA EventScr EventScr_GradoCh05x_FinalDesk[] = {
    ASMC(GradoCh05x_CanActiveBlueReadDesk)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05X_LETTERS_ALL)
    TEXTEND
    REMA
    ASMC(GradoCh05x_ReadFinalLetter)
    SVAL(EVT_SLOT_3, ITEM_BOOSTER_POW)
    GIVEITEMTO(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

CONST_DATA EventScr EventScr_GradoCh05x_OpenChest[] = {
    SVAL(EVT_SLOT_B, 0xFFFFFFFF)
    TUTORIALTEXTBOXSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05X_CHEST)
    TEXTEND
    REMA
    ASMC(GradoCh05x_ClaimChestGold)
    BEQ(0x1, EVT_SLOT_C, EVT_SLOT_0)
    GIVEITEMTOMAIN(CHAR_EVT_ACTIVE_UNIT)
LABEL(0x1)
    EVBIT_T(7)
    ENDA
};

static CONST_DATA EventScr EventScr_GradoCh05x_Ending[] = {
    MUSC(SONG_LOST_HEART)
    ASMC(GradoCh05x_RecordClear)
    FADI(16)
    EvtTextStartType2
    BACG(GRADO_CG_LYON_LETTERS)
    FADU(16)
    TEXTSTART
    TEXTSHOW(GRADO_MSG_SCN_CH05X_END_01)
    TEXTEND
    REMA
    FADI(16)
    CLEAN
    MNC2(GRADO_CHAPTER_CH06)
    ENDA
};

static CONST_DATA EventListScr sGradoCh05xEmpty[] = { END_MAIN };

static CONST_DATA EventListScr sGradoCh05xLocationEvents[] = {
    LOCA(EVFLAG_TMP(20), EventScr_GradoCh05x_LetterA, 3, 2, TILE_COMMAND_CHEST)
    House(EVFLAG_TMP(21), EventScr_GradoCh05x_LetterB, 7, 8)
    LOCA(EVFLAG_TMP(23), EventScr_GradoCh05x_OpenChest, 10, 9, TILE_COMMAND_CHEST)
    END_MAIN
};

static CONST_DATA EventListScr sGradoCh05xMiscEvents[] = {
    AREA(0, EventScr_GradoCh05x_FinalDesk, 11, 2, 11, 2)
    DefeatAll(EventScr_GradoCh05x_Ending)
    CauseGameOverIfLordDies
    END_MAIN
};

static CONST_DATA u8 sGradoCh05xTraps[] = { 0 };

CONST_DATA struct ChapterEventGroup gGradoCh05xEvents = {
    .turnBasedEvents = sGradoCh05xEmpty,
    .characterBasedEvents = sGradoCh05xEmpty,
    .locationBasedEvents = sGradoCh05xLocationEvents,
    .miscBasedEvents = sGradoCh05xMiscEvents,
    .specialEventsWhenUnitSelected = sGradoCh05xEmpty,
    .specialEventsWhenDestSelected = sGradoCh05xEmpty,
    .specialEventsAfterUnitMoved = sGradoCh05xEmpty,
    .tutorialEvents = NULL,
    .traps = sGradoCh05xTraps,
    .extraTrapsInHard = sGradoCh05xTraps,
    .playerUnitsInNormal = sGradoCh05xPlayerDeploySlots,
    .playerUnitsInHard = sGradoCh05xPlayerDeploySlots,
    .beginningSceneEvents = EventScr_GradoCh05x_Opening,
    .endingSceneEvents = EventScr_GradoCh05x_Ending,
};
