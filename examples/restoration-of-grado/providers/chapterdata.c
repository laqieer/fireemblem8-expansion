#include "global.h"
#include "chapterdata.h"
#include "constants/chapters.h"
#include "constants/msg.h"
#include "constants/songs.h"
#include "../include/grado_roster.h"

#define GetROMChapterStruct GradoNative_GetROMChapterStruct
#define GetChapterMapChangesPointer GradoNative_GetChapterMapChangesPointer
#define GetChapterEventDataPointer GradoNative_GetChapterEventDataPointer
#include "../../../src/chapterdata.c"
#undef GetROMChapterStruct
#undef GetChapterMapChangesPointer
#undef GetChapterEventDataPointer

static const u8 sGradoEmptyMapChanges[] = { 0xFF, 0x00, 0x00, 0x00 };

static const struct ROMChapterData sGradoCh00ChapterData = {
    .internalName = "GRADO_CH00",
    .map = {
        .obj1Id = 60,        /* ObjectType5 (FE8 - Fort - 3c003d3e) */
        .obj2Id = 0,
        .paletteId = 61,     /* MapPalette7 */
        .tileConfigId = 62,  /* TileConfiguration5 */
        .mainLayerId = 4,    /* PrologueMap -> graphics/map/layout/grado/CH00.bin.lz */
        .objAnimId = 0,
        .paletteAnimId = 0,
        .changeLayerId = 0,
    },
    .initialFogLevel = 0,
    .hasPrepScreen = FALSE,
    .chapTitleId = 0,
    .chapTitleIdInHectorStory = 0,
    .initialPosX = 2,
    .initialPosY = 5,
    .initialWeather = WEATHER_FINE,
    .battleTileSet = 0,
    .easyModeLevelMalus = 2,
    .difficultModeLevelBonus = 2,
    .normalModeLevelMalus = 0,
    .mapBgmIds = {
        [MAP_BGM_BLUE] = SONG_DISTANT_ROADS,
        [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS,
        [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN_HECTOR] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_BLUE_GREEN_ALT] = SONG_DISTANT_ROADS,
        [MAP_BGM_RED_ALT] = 0xFFFF,
        [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE,
        [MAP_BGM_PROLOGUE] = 0xFFFF,
        [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF,
    },
    .mapCrackedWallHeath = 50,
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_00,
    .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_00,
    .mapEventDataId = 7,
    .gmapEventId = 1,
    .prepScreenNumber = 0,
    .merchantPosX = 0xFF,
    .merchantPosXInHectorStory = 0xFF,
    .victorySongEnemyThreshold = 1,
    .fadeToBlack = 1,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_00,
    .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_00,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_BOSS,
    .goalWindowEndTurnNumber = 0,
    .protectCharacterIndex = 0,
    .destPosX = 0xFF,
    .destPosY = 0,
};

static const struct ROMChapterData sGradoCh02ChapterData = {
    .internalName = "GRADO_CH02",
    .map = {
        .obj1Id = 60,        /* ObjectType5 (FE8 - Fort - 3c003d3e) */
        .obj2Id = 0,
        .paletteId = 61,     /* MapPalette7 */
        .tileConfigId = 62,  /* TileConfiguration5 */
        .mainLayerId = 11,   /* Ch2Map -> examples/restoration-of-grado/assets/maps/CH02.tmx */
        .objAnimId = 0,
        .paletteAnimId = 0,
        .changeLayerId = 0,
    },
    .initialFogLevel = 0,
    .hasPrepScreen = TRUE,
    .chapTitleId = 2,
    .chapTitleIdInHectorStory = 2,
    .initialPosX = 7,
    .initialPosY = 10,
    .initialWeather = WEATHER_FINE,
    .battleTileSet = 0,
    .easyModeLevelMalus = 2,
    .difficultModeLevelBonus = 2,
    .normalModeLevelMalus = 0,
    .mapBgmIds = {
        [MAP_BGM_BLUE] = SONG_TRUTH_DESPAIR_AND_HOPE,
        [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN] = SONG_ADVANCE,
        [MAP_BGM_BLUE_HECTOR] = SONG_TRUTH_DESPAIR_AND_HOPE,
        [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN_HECTOR] = SONG_ADVANCE,
        [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF,
        [MAP_BGM_RED_ALT] = 0xFFFF,
        [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE,
        [MAP_BGM_PROLOGUE] = 0xFFFF,
        [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF,
    },
    .mapCrackedWallHeath = 50,
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_02,
    .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_02,
    .mapEventDataId = 13,
    .gmapEventId = 3,
    .prepScreenNumber = 2,
    .merchantPosX = 0xFF,
    .merchantPosXInHectorStory = 0xFF,
    .victorySongEnemyThreshold = 1,
    .fadeToBlack = 0,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_02,
    .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_02,
    .goalWindowDataType = GOAL_TYPE_SEIZE,
    .goalWindowEndTurnNumber = 0,
    .protectCharacterIndex = 0,
    .destPosX = 14,
    .destPosY = 1,
};

const struct ROMChapterData * GetROMChapterStruct(unsigned chIndex)
{
    if (chIndex == CHAPTER_L_PROLOGUE)
        return &sGradoCh00ChapterData;
    if (chIndex == CHAPTER_L_2)
        return &sGradoCh02ChapterData;
    return GradoNative_GetROMChapterStruct(chIndex);
}

const void * GetChapterMapChangesPointer(unsigned chIndex)
{
    if (chIndex == CHAPTER_L_PROLOGUE || chIndex == CHAPTER_L_2)
        return sGradoEmptyMapChanges;
    return GradoNative_GetChapterMapChangesPointer(chIndex);
}

const struct ChapterEventGroup * GetChapterEventDataPointer(unsigned chIndex)
{
    if (chIndex == CHAPTER_L_PROLOGUE)
        return &gGradoCh00Events;
    if (chIndex == CHAPTER_L_2)
        return &gGradoCh02Events;
    return GradoNative_GetChapterEventDataPointer(chIndex);
}
