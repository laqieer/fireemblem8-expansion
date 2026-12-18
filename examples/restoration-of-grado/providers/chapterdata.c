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

/* TileConfiguration1 metatile values (raw gBmMapBaseTiles = metatileIdx << 2). */
#define GRADO_TILE_VILLAGE_CLOSED  0x0080 /* idx 32  -> TERRAIN_VILLAGE_CLOSED */
#define GRADO_TILE_VILLAGE_RUINS   0x0DAC /* idx 875 -> TERRAIN_RUINS_REGULAR */
#define GRADO_TILE_CHEST_EMPTY     0x0004 /* idx 1   -> TERRAIN_CHEST_EMPTY */

static const struct MapChange sGradoEmptyMapChanges[] = {
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

static const u16 sGradoVillageClosed1x1[] = { GRADO_TILE_VILLAGE_CLOSED };
static const u16 sGradoVillageRuins1x2[] = { 0x0000, GRADO_TILE_VILLAGE_RUINS };
static const u16 sGradoChestEmpty1x1[] = { GRADO_TILE_CHEST_EMPTY };

/*
 * CH-01 (17x12) village map changes:
 *   Pillage 1x2 entries precede visit-closure 1x1 entries so GetMapChangeIdAt's
 *   last-match scan returns the ruins ID at (x, y-1) and the closure ID at (x, y),
 *   while 0x0000 in row 0 preserves the plains tile above each village.
 */
static const struct MapChange sGradoCh01MapChanges[] = {
    { .id = 0, .xOrigin = 5,  .yOrigin = 3, .xSize = 1, .ySize = 2, .data = sGradoVillageRuins1x2 },
    { .id = 1, .xOrigin = 11, .yOrigin = 6, .xSize = 1, .ySize = 2, .data = sGradoVillageRuins1x2 },
    { .id = 2, .xOrigin = 5,  .yOrigin = 4, .xSize = 1, .ySize = 1, .data = sGradoVillageClosed1x1 },
    { .id = 3, .xOrigin = 11, .yOrigin = 7, .xSize = 1, .ySize = 1, .data = sGradoVillageClosed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/*
 * CH-04 (18x13) village & chest map changes:
 *   Village (9,5): pillage ruins ID 0 at (9,4..5), visit closure ID 1 at (9,5).
 *   Chest (14,3): empty chest ID 2 at (14,3).
 */
static const struct MapChange sGradoCh04MapChanges[] = {
    { .id = 0, .xOrigin = 9,  .yOrigin = 4, .xSize = 1, .ySize = 2, .data = sGradoVillageRuins1x2 },
    { .id = 1, .xOrigin = 9,  .yOrigin = 5, .xSize = 1, .ySize = 1, .data = sGradoVillageClosed1x1 },
    { .id = 2, .xOrigin = 14, .yOrigin = 3, .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

static const struct MapChange sGradoCh05MapChanges[] = {
    { .id = 0, .xOrigin = 8,  .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = 1, .xOrigin = 13, .yOrigin = 1,  .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = 2, .xOrigin = 13, .yOrigin = 10, .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    /* Steward village (3,2): pillage 1x2 ruins precedes visit 1x1 closure (last-match lookup). */
    { .id = 3, .xOrigin = 3,  .yOrigin = 1,  .xSize = 1, .ySize = 2, .data = sGradoVillageRuins1x2 },
    { .id = 4, .xOrigin = 3,  .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoVillageClosed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

static const struct MapChange sGradoCh05xMapChanges[] = {
    { .id = 0, .xOrigin = 3,  .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = 1, .xOrigin = 10, .yOrigin = 9,  .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-06 north (5,2) and south (13,10) village pillage 1x2 + visit-closure 1x1 map changes. */
static const struct MapChange sGradoCh06MapChanges[] = {
    { .id = 0, .xOrigin = 5,  .yOrigin = 1,  .xSize = 1, .ySize = 2, .data = sGradoVillageRuins1x2 },
    { .id = 1, .xOrigin = 13, .yOrigin = 9,  .xSize = 1, .ySize = 2, .data = sGradoVillageRuins1x2 },
    { .id = 2, .xOrigin = 5,  .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoVillageClosed1x1 },
    { .id = 3, .xOrigin = 13, .yOrigin = 10, .xSize = 1, .ySize = 1, .data = sGradoVillageClosed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

static const struct MapChange sGradoCh08MapChanges[] = {
    { .id = 0, .xOrigin = 16, .yOrigin = 3,  .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    /* Village (8,10): pillage 1x2 ruins precedes visit 1x1 closure (last-match lookup). */
    { .id = 1, .xOrigin = 8,  .yOrigin = 9,  .xSize = 1, .ySize = 2, .data = sGradoVillageRuins1x2 },
    { .id = 2, .xOrigin = 8,  .yOrigin = 10, .xSize = 1, .ySize = 1, .data = sGradoVillageClosed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-09 (16x12) village (2,3) pillage 1x2 + visit-closure 1x1 map changes. */
static const struct MapChange sGradoCh09MapChanges[] = {
    { .id = 0, .xOrigin = 2, .yOrigin = 2, .xSize = 1, .ySize = 2, .data = sGradoVillageRuins1x2 },
    { .id = 1, .xOrigin = 2, .yOrigin = 3, .xSize = 1, .ySize = 1, .data = sGradoVillageClosed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

static const struct MapChange sGradoCh10MapChanges[] = {
    { .id = 0, .xOrigin = 2,  .yOrigin = 1, .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = 1, .xOrigin = 14, .yOrigin = 1, .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

static const struct MapChange sGradoCh12MapChanges[] = {
    { .id = 0, .xOrigin = 2,  .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = 1, .xOrigin = 15, .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = 2, .xOrigin = 15, .yOrigin = 10, .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-13 village (2,2) pillage 1x2 + visit-closure 1x1 map changes. */
static const struct MapChange sGradoCh13MapChanges[] = {
    { .id = 0, .xOrigin = 2, .yOrigin = 1, .xSize = 1, .ySize = 2, .data = sGradoVillageRuins1x2 },
    { .id = 1, .xOrigin = 2, .yOrigin = 2, .xSize = 1, .ySize = 1, .data = sGradoVillageClosed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-14 village (2,10) pillage 1x2 + visit-closure 1x1 and Ocean Seal chest (15,2). */
static const struct MapChange sGradoCh14MapChanges[] = {
    { .id = 0, .xOrigin = 2,  .yOrigin = 9,  .xSize = 1, .ySize = 2, .data = sGradoVillageRuins1x2 },
    { .id = 1, .xOrigin = 2,  .yOrigin = 10, .xSize = 1, .ySize = 1, .data = sGradoVillageClosed1x1 },
    { .id = 2, .xOrigin = 15, .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-15 Physic chest (14,2) open-chest map change. */
static const struct MapChange sGradoCh15MapChanges[] = {
    { .id = 0, .xOrigin = 14, .yOrigin = 2, .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-16 Southern Fissure aftershock map changes (TileConfiguration1 tileIdx 20 << 2 = 0x0050, TERRAIN_CLIFF):
 * Twin fissures tearing open flanking the central (y=6) road at (8..9, 5) and (8..9, 7) on Turn 4 quake,
 * plus vault chest (16,10) open-chest tile change. */
static const u16 sGradoCh16NorthFissureTiles[] = { 0x0050, 0x0050 };
static const u16 sGradoCh16SouthFissureTiles[] = { 0x0050, 0x0050 };

static const struct MapChange sGradoCh16MapChanges[] = {
    {
        .id = 0,
        .xOrigin = 8,
        .yOrigin = 5,
        .xSize = 2,
        .ySize = 1,
        .data = sGradoCh16NorthFissureTiles,
    },
    {
        .id = 1,
        .xOrigin = 8,
        .yOrigin = 7,
        .xSize = 2,
        .ySize = 1,
        .data = sGradoCh16SouthFissureTiles,
    },
    {
        .id = 2,
        .xOrigin = 16,
        .yOrigin = 10,
        .xSize = 1,
        .ySize = 1,
        .data = sGradoChestEmpty1x1,
    },
    {
        .id = -1,
        .xOrigin = 0,
        .yOrigin = 0,
        .xSize = 0,
        .ySize = 0,
        .data = NULL,
    },
};

/* CH-17 village (10,2) pillage 1x2 + visit-closure 1x1 and chests (3,2), (16,2), (16,11). */
static const struct MapChange sGradoCh17MapChanges[] = {
    { .id = 0, .xOrigin = 10, .yOrigin = 1,  .xSize = 1, .ySize = 2, .data = sGradoVillageRuins1x2 },
    { .id = 1, .xOrigin = 10, .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoVillageClosed1x1 },
    { .id = 2, .xOrigin = 3,  .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = 3, .xOrigin = 16, .yOrigin = 2,  .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = 4, .xOrigin = 16, .yOrigin = 11, .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-18 village (16,10) pillage 1x2 + visit-closure 1x1 map changes. */
static const struct MapChange sGradoCh18MapChanges[] = {
    { .id = 0, .xOrigin = 16, .yOrigin = 9,  .xSize = 1, .ySize = 2, .data = sGradoVillageRuins1x2 },
    { .id = 1, .xOrigin = 16, .yOrigin = 10, .xSize = 1, .ySize = 1, .data = sGradoVillageClosed1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

/* CH-18X chest (9,10) open-chest map change. */
static const struct MapChange sGradoCh18xMapChanges[] = {
    { .id = 0, .xOrigin = 9, .yOrigin = 10, .xSize = 1, .ySize = 1, .data = sGradoChestEmpty1x1 },
    { .id = -1, .xOrigin = 0, .yOrigin = 0, .xSize = 0, .ySize = 0, .data = NULL },
};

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

static const struct ROMChapterData sGradoCh01ChapterData = {
    .internalName = "GRADO_CH01",
    .map = {
        .obj1Id = 1,         /* ObjectType1 (Plains/Village) */
        .obj2Id = 0,
        .paletteId = 2,      /* MapPalette1 */
        .tileConfigId = 3,   /* TileConfiguration1 */
        .mainLayerId = 8,    /* Ch1Map -> graphics/map/layout/grado/CH01.bin.lz */
        .objAnimId = 5,
        .paletteAnimId = 0,
        .changeLayerId = 0,
    },
    .initialFogLevel = 0,
    .hasPrepScreen = TRUE,
    .chapTitleId = 1,
    .chapTitleIdInHectorStory = 1,
    .initialPosX = 2,
    .initialPosY = 2,
    .initialWeather = WEATHER_FINE,
    .battleTileSet = 0,
    .easyModeLevelMalus = 2,
    .difficultModeLevelBonus = 2,
    .normalModeLevelMalus = 0,
    .mapBgmIds = {
        [MAP_BGM_BLUE] = SONG_DISTANT_ROADS,
        [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN] = SONG_ADVANCE,
        [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS,
        [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN_HECTOR] = SONG_ADVANCE,
        [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF,
        [MAP_BGM_RED_ALT] = 0xFFFF,
        [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE,
        [MAP_BGM_PROLOGUE] = 0xFFFF,
        [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF,
    },
    .mapCrackedWallHeath = 50,
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_01,
    .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_01,
    .mapEventDataId = 10,
    .gmapEventId = 2,
    .prepScreenNumber = 1,
    .merchantPosX = 0xFF,
    .merchantPosXInHectorStory = 0xFF,
    .victorySongEnemyThreshold = 1,
    .fadeToBlack = 0,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_01,
    .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_01,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_ALL,
    .goalWindowEndTurnNumber = 0,
    .protectCharacterIndex = 0,
    .destPosX = 0xFF,
    .destPosY = 0,
};

static const struct ROMChapterData sGradoCh03ChapterData = {
    .internalName = "GRADO_CH03",
    .map = {
        .obj1Id = 1,         /* ObjectType1 (Plateau/Mountain/Forts) */
        .obj2Id = 0,
        .paletteId = 2,      /* MapPalette1 */
        .tileConfigId = 3,   /* TileConfiguration1 */
        .mainLayerId = 17,   /* Ch3Map -> graphics/map/layout/grado/CH03.bin.lz */
        .objAnimId = 5,
        .paletteAnimId = 0,
        .changeLayerId = 0,
    },
    .initialFogLevel = 0,
    .hasPrepScreen = TRUE,
    .chapTitleId = 3,
    .chapTitleIdInHectorStory = 3,
    .initialPosX = 8,
    .initialPosY = 9,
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
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_03,
    .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_03,
    .mapEventDataId = 20,
    .gmapEventId = 4,
    .prepScreenNumber = 3,
    .merchantPosX = 0xFF,
    .merchantPosXInHectorStory = 0xFF,
    .victorySongEnemyThreshold = 1,
    .fadeToBlack = 0,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_03,
    .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_03,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_ALL,
    .goalWindowEndTurnNumber = 0,
    .protectCharacterIndex = 0,
    .destPosX = 8,
    .destPosY = 2,
};

static const struct ROMChapterData sGradoCh04ChapterData = {
    .internalName = "GRADO_CH04",
    .map = {
        .obj1Id = 1,         /* ObjectType1 (Ruined Village/Chasm/Chest) */
        .obj2Id = 0,
        .paletteId = 2,      /* MapPalette1 */
        .tileConfigId = 3,   /* TileConfiguration1 */
        .mainLayerId = 21,   /* Ch4Map -> graphics/map/layout/grado/CH04.bin.lz */
        .objAnimId = 5,
        .paletteAnimId = 0,
        .changeLayerId = 0,
    },
    .initialFogLevel = 0,
    .hasPrepScreen = TRUE,
    .chapTitleId = 4,
    .chapTitleIdInHectorStory = 4,
    .initialPosX = 2,
    .initialPosY = 4,
    .initialWeather = WEATHER_FINE,
    .battleTileSet = 0,
    .easyModeLevelMalus = 2,
    .difficultModeLevelBonus = 2,
    .normalModeLevelMalus = 0,
    .mapBgmIds = {
        [MAP_BGM_BLUE] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN] = SONG_ADVANCE,
        [MAP_BGM_BLUE_HECTOR] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY,
        [MAP_BGM_GREEN_HECTOR] = SONG_ADVANCE,
        [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF,
        [MAP_BGM_RED_ALT] = 0xFFFF,
        [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE,
        [MAP_BGM_PROLOGUE] = 0xFFFF,
        [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF,
    },
    .mapCrackedWallHeath = 50,
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_04,
    .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_04,
    .mapEventDataId = 23,
    .gmapEventId = 5,
    .prepScreenNumber = 4,
    .merchantPosX = 0xFF,
    .merchantPosXInHectorStory = 0xFF,
    .victorySongEnemyThreshold = 0,
    .fadeToBlack = 0,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_04,
    .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_04,
    .goalWindowDataType = GOAL_TYPE_SPECIAL,
    .goalWindowEndTurnNumber = 0,
    .protectCharacterIndex = 0,
    .destPosX = 0,
    .destPosY = 4,
};

/* M3 chapters: CH-05 (slot 5 / Ch5XMap), CH-05X (slot 6 / Ch5Map), CH-06 (7), CH-07 (8), CH-08 (9). */
static const struct ROMChapterData sGradoCh05ChapterData = {
    .internalName = "GRADO_CH05",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 27, .objAnimId = 5, .changeLayerId = 29 },
    .hasPrepScreen = TRUE, .chapTitleId = 5, .chapTitleIdInHectorStory = 5,
    .initialPosX = 2, .initialPosY = 5, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_05, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_05,
    .mapEventDataId = 30, .gmapEventId = 6,
    .prepScreenNumber = 5, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_05, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_05,
    .goalWindowDataType = GOAL_TYPE_SEIZE, .destPosX = 15, .destPosY = 5,
};

static const struct ROMChapterData sGradoCh05xChapterData = {
    .internalName = "GRADO_CH05X",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 31, .objAnimId = 5, .changeLayerId = 32 },
    .hasPrepScreen = TRUE, .chapTitleId = 6, .chapTitleIdInHectorStory = 6,
    .initialPosX = 2, .initialPosY = 5, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_05X, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_05X,
    .mapEventDataId = 33, .gmapEventId = 7,
    .prepScreenNumber = 6, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_05X, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_05X,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_ALL,
};

static const struct ROMChapterData sGradoCh06ChapterData = {
    .internalName = "GRADO_CH06",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 34, .objAnimId = 5, .changeLayerId = 35 },
    .hasPrepScreen = TRUE, .chapTitleId = 7, .chapTitleIdInHectorStory = 7,
    .initialPosX = 2, .initialPosY = 6, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_06, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_06,
    .mapEventDataId = 36, .gmapEventId = 8,
    .prepScreenNumber = 7, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_06, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_06,
    .goalWindowDataType = GOAL_TYPE_SEIZE, .destPosX = 17, .destPosY = 6,
};

static const struct ROMChapterData sGradoCh07ChapterData = {
    .internalName = "GRADO_CH07",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 37, .objAnimId = 5, .changeLayerId = 38 },
    .hasPrepScreen = TRUE, .chapTitleId = 8, .chapTitleIdInHectorStory = 8,
    .initialPosX = 8, .initialPosY = 11, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_07, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_07,
    .mapEventDataId = 39, .gmapEventId = 9,
    .prepScreenNumber = 8, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_07, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_07,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_BOSS,
};

static const struct ROMChapterData sGradoCh08ChapterData = {
    .internalName = "GRADO_CH08",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 40, .objAnimId = 5, .changeLayerId = 41 },
    .hasPrepScreen = TRUE, .chapTitleId = 9, .chapTitleIdInHectorStory = 9,
    .initialPosX = 4, .initialPosY = 11, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_08, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_08,
    .mapEventDataId = 42, .gmapEventId = 10,
    .prepScreenNumber = 9, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_08, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_08,
    .goalWindowDataType = GOAL_TYPE_SEIZE, .destPosX = 13, .destPosY = 4,
};

static const struct ROMChapterData sGradoCh09ChapterData = {
    .internalName = "GRADO_CH09",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 43, .objAnimId = 5, .changeLayerId = 44 },
    .hasPrepScreen = TRUE, .chapTitleId = 10, .chapTitleIdInHectorStory = 10,
    .initialPosX = 7, .initialPosY = 8, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_09, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_09,
    .mapEventDataId = 45, .gmapEventId = 11,
    .prepScreenNumber = 10, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_09, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_09,
    .goalWindowDataType = GOAL_TYPE_DEFENSE, .goalWindowEndTurnNumber = 8,
};

static const struct ROMChapterData sGradoCh10ChapterData = {
    .internalName = "GRADO_CH10",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 49, .objAnimId = 5, .changeLayerId = 50 },
    .hasPrepScreen = TRUE, .chapTitleId = 11, .chapTitleIdInHectorStory = 11,
    .initialPosX = 8, .initialPosY = 5, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_10, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_10,
    .mapEventDataId = 51, .gmapEventId = 12,
    .prepScreenNumber = 11, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_10, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_10,
    .goalWindowDataType = GOAL_TYPE_DEFENSE, .goalWindowEndTurnNumber = 10,
};

static const struct ROMChapterData sGradoCh11ChapterData = {
    .internalName = "GRADO_CH11",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 53, .objAnimId = 5, .changeLayerId = 54 },
    .hasPrepScreen = TRUE, .chapTitleId = 12, .chapTitleIdInHectorStory = 12,
    .initialPosX = 2, .initialPosY = 6, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_11, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_11,
    .mapEventDataId = 55, .gmapEventId = 13,
    .prepScreenNumber = 12, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_11, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_11,
    .goalWindowDataType = GOAL_TYPE_SEIZE, .destPosX = 18, .destPosY = 6,
};

static const struct ROMChapterData sGradoCh12ChapterData = {
    .internalName = "GRADO_CH12",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 57, .objAnimId = 5, .changeLayerId = 58 },
    .hasPrepScreen = TRUE, .chapTitleId = 13, .chapTitleIdInHectorStory = 13,
    .initialPosX = 8, .initialPosY = 10, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_12, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_12,
    .mapEventDataId = 59, .gmapEventId = 14,
    .prepScreenNumber = 13, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_12, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_12,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_BOSS,
};

static const struct ROMChapterData sGradoCh13ChapterData = {
    .internalName = "GRADO_CH13",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 63, .objAnimId = 5, .changeLayerId = 64 },
    .hasPrepScreen = TRUE, .chapTitleId = 14, .chapTitleIdInHectorStory = 14,
    .initialPosX = 3, .initialPosY = 9, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_13, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_13,
    .mapEventDataId = 65, .gmapEventId = 15,
    .prepScreenNumber = 14, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_13, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_13,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_ALL,
};

static const struct ROMChapterData sGradoCh14ChapterData = {
    .internalName = "GRADO_CH14",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 69, .objAnimId = 5, .changeLayerId = 70 },
    .hasPrepScreen = TRUE, .chapTitleId = 15, .chapTitleIdInHectorStory = 15,
    .initialPosX = 2, .initialPosY = 6, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_14, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_14,
    .mapEventDataId = 71, .gmapEventId = 16,
    .prepScreenNumber = 15, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_14, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_14,
    .goalWindowDataType = GOAL_TYPE_SEIZE, .destPosX = 16, .destPosY = 2,
};

static const struct ROMChapterData sGradoCh15ChapterData = {
    .internalName = "GRADO_CH15",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 73, .objAnimId = 5, .changeLayerId = 74 },
    .hasPrepScreen = TRUE, .chapTitleId = 16, .chapTitleIdInHectorStory = 16,
    .initialPosX = 2, .initialPosY = 5, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_15, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_15,
    .mapEventDataId = 75, .gmapEventId = 17,
    .prepScreenNumber = 16, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_15, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_15,
    .goalWindowDataType = GOAL_TYPE_DEFENSE, .goalWindowEndTurnNumber = 9,
};

static const struct ROMChapterData sGradoCh16ChapterData = {
    .internalName = "GRADO_CH16",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 77, .objAnimId = 5, .changeLayerId = 78 },
    .hasPrepScreen = TRUE, .chapTitleId = 17, .chapTitleIdInHectorStory = 17,
    .initialPosX = 12, .initialPosY = 6, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_16, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_16,
    .mapEventDataId = 79, .gmapEventId = 18,
    .prepScreenNumber = 17, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_16, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_16,
    .goalWindowDataType = GOAL_TYPE_SPECIAL, .destPosX = 1, .destPosY = 6,
};

static const struct ROMChapterData sGradoCh17ChapterData = {
    .internalName = "GRADO_CH17",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 83, .objAnimId = 5, .changeLayerId = 84 },
    .hasPrepScreen = TRUE, .chapTitleId = 18, .chapTitleIdInHectorStory = 18,
    .initialPosX = 9, .initialPosY = 11, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_DISTANT_ROADS, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_17, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_17,
    .mapEventDataId = 86, .gmapEventId = 19,
    .prepScreenNumber = 18, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_17, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_17,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_ALL,
};

static const struct ROMChapterData sGradoCh18ChapterData = {
    .internalName = "GRADO_CH18",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 88, .objAnimId = 5, .changeLayerId = 89 },
    .hasPrepScreen = TRUE, .chapTitleId = 19, .chapTitleIdInHectorStory = 19,
    .initialPosX = 9, .initialPosY = 4, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_TRUTH_DESPAIR_AND_HOPE, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_TRUTH_DESPAIR_AND_HOPE, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_18, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_18,
    .mapEventDataId = 90, .gmapEventId = 20,
    .prepScreenNumber = 19, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_18, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_18,
    .goalWindowDataType = GOAL_TYPE_DEFENSE, .goalWindowEndTurnNumber = 10,
};

static const struct ROMChapterData sGradoCh18xChapterData = {
    .internalName = "GRADO_CH18X",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 92, .objAnimId = 5, .changeLayerId = 93 },
    .hasPrepScreen = TRUE, .chapTitleId = 20, .chapTitleIdInHectorStory = 20,
    .initialPosX = 9, .initialPosY = 6, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 2,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_18X, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_18X,
    .mapEventDataId = 94, .gmapEventId = 21,
    .prepScreenNumber = 20, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_18X, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_18X,
    .goalWindowDataType = GOAL_TYPE_DEFENSE, .goalWindowEndTurnNumber = 9,
};

static const struct ROMChapterData sGradoChFinalChapterData = {
    .internalName = "GRADO_CHFINAL",
    .map = { .obj1Id = 1, .paletteId = 2, .tileConfigId = 3, .mainLayerId = 98, .objAnimId = 5, .changeLayerId = 99 },
    .hasPrepScreen = TRUE, .chapTitleId = 21, .chapTitleIdInHectorStory = 21,
    .initialPosX = 9, .initialPosY = 12, .easyModeLevelMalus = 2, .difficultModeLevelBonus = 3,
    .mapBgmIds = { [MAP_BGM_BLUE] = SONG_RETURN_OF_THE_DEMON_KING, [MAP_BGM_RED] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_HECTOR] = SONG_RETURN_OF_THE_DEMON_KING, [MAP_BGM_RED_HECTOR] = SONG_SHADOW_OF_THE_ENEMY, [MAP_BGM_GREEN_HECTOR] = SONG_DISTANT_ROADS, [MAP_BGM_BLUE_GREEN_ALT] = 0xFFFF, [MAP_BGM_RED_ALT] = 0xFFFF, [MAP_BGM_PROLOGUE_LYN] = SONG_SOLVE_THE_RIDDLE, [MAP_BGM_PROLOGUE] = 0xFFFF, [MAP_BGM_PROLOGUE_HECTOR] = 0xFFFF },
    .chapTitleTextId = GRADO_MSG_UI_TITLE_CH_FINAL, .chapTitleTextIdInHectorStory = GRADO_MSG_UI_TITLE_CH_FINAL,
    .mapEventDataId = 100, .gmapEventId = 22,
    .prepScreenNumber = 21, .merchantPosX = 0xFF, .merchantPosXInHectorStory = 0xFF,
    .statusObjectiveTextId = GRADO_MSG_UI_OBJ_CH_FINAL, .goalWindowTextId = GRADO_MSG_UI_OBJ_CH_FINAL,
    .goalWindowDataType = GOAL_TYPE_DEFEAT_BOSS,
};

const struct ROMChapterData * GetROMChapterStruct(unsigned chIndex)
{
    if (chIndex == CHAPTER_L_PROLOGUE) return &sGradoCh00ChapterData;
    if (chIndex == CHAPTER_L_1)        return &sGradoCh01ChapterData;
    if (chIndex == CHAPTER_L_2)        return &sGradoCh02ChapterData;
    if (chIndex == CHAPTER_L_3)        return &sGradoCh03ChapterData;
    if (chIndex == CHAPTER_L_4)        return &sGradoCh04ChapterData;
    if (chIndex == GRADO_CHAPTER_CH05) return &sGradoCh05ChapterData;
    if (chIndex == GRADO_CHAPTER_CH05X)return &sGradoCh05xChapterData;
    if (chIndex == GRADO_CHAPTER_CH06) return &sGradoCh06ChapterData;
    if (chIndex == GRADO_CHAPTER_CH07) return &sGradoCh07ChapterData;
    if (chIndex == GRADO_CHAPTER_CH08) return &sGradoCh08ChapterData;
    if (chIndex == GRADO_CHAPTER_CH09) return &sGradoCh09ChapterData;
    if (chIndex == GRADO_CHAPTER_CH10) return &sGradoCh10ChapterData;
    if (chIndex == GRADO_CHAPTER_CH11) return &sGradoCh11ChapterData;
    if (chIndex == GRADO_CHAPTER_CH12) return &sGradoCh12ChapterData;
    if (chIndex == GRADO_CHAPTER_CH13) return &sGradoCh13ChapterData;
    if (chIndex == GRADO_CHAPTER_CH14) return &sGradoCh14ChapterData;
    if (chIndex == GRADO_CHAPTER_CH15) return &sGradoCh15ChapterData;
    if (chIndex == GRADO_CHAPTER_CH16) return &sGradoCh16ChapterData;
    if (chIndex == GRADO_CHAPTER_CH17) return &sGradoCh17ChapterData;
    if (chIndex == GRADO_CHAPTER_CH18) return &sGradoCh18ChapterData;
    if (chIndex == GRADO_CHAPTER_CH18X)return &sGradoCh18xChapterData;
    if (chIndex == GRADO_CHAPTER_CHFINAL) return &sGradoChFinalChapterData;
    return GradoNative_GetROMChapterStruct(chIndex);
}

const void * GetChapterMapChangesPointer(unsigned chIndex)
{
    if (chIndex == CHAPTER_L_1)
        return sGradoCh01MapChanges;
    if (chIndex == CHAPTER_L_4)
        return sGradoCh04MapChanges;
    if (chIndex == GRADO_CHAPTER_CH05)
        return sGradoCh05MapChanges;
    if (chIndex == GRADO_CHAPTER_CH05X)
        return sGradoCh05xMapChanges;
    if (chIndex == GRADO_CHAPTER_CH06)
        return sGradoCh06MapChanges;
    if (chIndex == GRADO_CHAPTER_CH08)
        return sGradoCh08MapChanges;
    if (chIndex == GRADO_CHAPTER_CH09)
        return sGradoCh09MapChanges;
    if (chIndex == GRADO_CHAPTER_CH10)
        return sGradoCh10MapChanges;
    if (chIndex == GRADO_CHAPTER_CH12)
        return sGradoCh12MapChanges;
    if (chIndex == GRADO_CHAPTER_CH13)
        return sGradoCh13MapChanges;
    if (chIndex == GRADO_CHAPTER_CH14)
        return sGradoCh14MapChanges;
    if (chIndex == GRADO_CHAPTER_CH15)
        return sGradoCh15MapChanges;
    if (chIndex == GRADO_CHAPTER_CH16)
        return sGradoCh16MapChanges;
    if (chIndex == GRADO_CHAPTER_CH17)
        return sGradoCh17MapChanges;
    if (chIndex == GRADO_CHAPTER_CH18)
        return sGradoCh18MapChanges;
    if (chIndex == GRADO_CHAPTER_CH18X)
        return sGradoCh18xMapChanges;
    if (chIndex <= GRADO_CHAPTER_CHFINAL)
        return sGradoEmptyMapChanges;
    return GradoNative_GetChapterMapChangesPointer(chIndex);
}

const struct ChapterEventGroup * GetChapterEventDataPointer(unsigned chIndex)
{
    if (chIndex == CHAPTER_L_PROLOGUE) return &gGradoCh00Events;
    if (chIndex == CHAPTER_L_1)        return &gGradoCh01Events;
    if (chIndex == CHAPTER_L_2)        return &gGradoCh02Events;
    if (chIndex == CHAPTER_L_3)        return &gGradoCh03Events;
    if (chIndex == CHAPTER_L_4)        return &gGradoCh04Events;
    if (chIndex == GRADO_CHAPTER_CH05) return &gGradoCh05Events;
    if (chIndex == GRADO_CHAPTER_CH05X)return &gGradoCh05xEvents;
    if (chIndex == GRADO_CHAPTER_CH06) return &gGradoCh06Events;
    if (chIndex == GRADO_CHAPTER_CH07) return &gGradoCh07Events;
    if (chIndex == GRADO_CHAPTER_CH08) return &gGradoCh08Events;
    if (chIndex == GRADO_CHAPTER_CH09) return &gGradoCh09Events;
    if (chIndex == GRADO_CHAPTER_CH10) return &gGradoCh10Events;
    if (chIndex == GRADO_CHAPTER_CH11) return &gGradoCh11Events;
    if (chIndex == GRADO_CHAPTER_CH12) return &gGradoCh12Events;
    if (chIndex == GRADO_CHAPTER_CH13) return &gGradoCh13Events;
    if (chIndex == GRADO_CHAPTER_CH14) return &gGradoCh14Events;
    if (chIndex == GRADO_CHAPTER_CH15) return &gGradoCh15Events;
    if (chIndex == GRADO_CHAPTER_CH16) return &gGradoCh16Events;
    if (chIndex == GRADO_CHAPTER_CH17) return &gGradoCh17Events;
    if (chIndex == GRADO_CHAPTER_CH18) return &gGradoCh18Events;
    if (chIndex == GRADO_CHAPTER_CH18X)return &gGradoCh18xEvents;
    if (chIndex == GRADO_CHAPTER_CHFINAL) return &gGradoChFinalEvents;
    return GradoNative_GetChapterEventDataPointer(chIndex);
}
